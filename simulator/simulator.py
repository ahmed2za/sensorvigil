"""Simulated IoT sensor fleet.

Each virtual sensor reports temperature, humidity and power draw. Signals
follow a slow daily-like cycle plus noise, and faults are injected on
purpose so the anomaly detector has something to find:

- spike: one wild reading (a sensor glitch)
- drift: a sustained level shift (a failing cooling fan)

On start the simulator registers its devices through the admin API (or
rotates their keys if they already exist), then streams telemetry over
MQTT or HTTP.

Usage:
    python simulator.py --transport mqtt --devices 6
    python simulator.py --transport http --api http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import random
import signal
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

log = logging.getLogger("simulator")

CYCLE_TICKS = 600  # one simulated "day" every 600 samples keeps the cycle visible in a demo


@dataclass
class FaultInjector:
    spike_rate: float
    drift_rate: float
    rng: random.Random
    _drift_left: int = 0
    _drift_offset: float = 0.0

    def apply(self, device_id: str, sample: dict[str, float]) -> dict[str, float]:
        if self._drift_left == 0 and self.rng.random() < self.drift_rate:
            self._drift_left = self.rng.randint(8, 20)
            self._drift_offset = self.rng.choice([-1, 1]) * self.rng.uniform(4, 8)
            log.info("%s: drift %+.1f C for %d samples", device_id, self._drift_offset, self._drift_left)
        if self._drift_left > 0:
            sample["temperature"] += self._drift_offset
            self._drift_left -= 1

        if self.rng.random() < self.spike_rate:
            metric = self.rng.choice(["temperature", "power"])
            log.info("%s: %s spike", device_id, metric)
            if metric == "temperature":
                sample["temperature"] += self.rng.choice([-1, 1]) * self.rng.uniform(8, 15)
            else:
                sample["power"] *= self.rng.uniform(2.5, 4.0)
        return sample


class VirtualSensor:
    """One device's signal model: base levels, daily cycle, noise and faults."""

    def __init__(self, device_id: str, rng: random.Random, faults: FaultInjector) -> None:
        self.device_id = device_id
        self._rng = rng
        self._faults = faults
        self._base_temp = rng.uniform(19, 26)
        self._base_humidity = rng.uniform(35, 60)
        self._base_power = rng.uniform(40, 120)
        self._phase = rng.uniform(0, 2 * math.pi)
        self._tick = 0

    def sample(self) -> dict[str, float]:
        self._tick += 1
        cycle = math.sin(2 * math.pi * self._tick / CYCLE_TICKS + self._phase)
        raw = {
            "temperature": self._base_temp + 2.0 * cycle + self._rng.gauss(0, 0.25),
            "humidity": self._base_humidity - 5.0 * cycle + self._rng.gauss(0, 0.8),
            "power": self._base_power + 15.0 * max(cycle, 0) + self._rng.gauss(0, 1.5),
        }
        s = self._faults.apply(self.device_id, raw)
        return {
            "temperature": round(s["temperature"], 2),
            "humidity": round(min(max(s["humidity"], 0.0), 100.0), 2),
            "power": round(max(s["power"], 0.0), 2),
        }


def build_fleet(count: int, *, seed: int | None, spike_rate: float, drift_rate: float) -> list[VirtualSensor]:
    master = random.Random(seed)  # noqa: S311 - simulation, not security
    fleet = []
    for i in range(count):
        rng = random.Random(master.random())  # noqa: S311
        fleet.append(VirtualSensor(f"sensor-{i + 1:02d}", rng, FaultInjector(spike_rate, drift_rate, rng)))
    return fleet


# ---------------------------------------------------------------- API access


class ApiClient:
    def __init__(self, base_url: str, admin_token: str | None = None) -> None:
        self._base = base_url.rstrip("/")
        self._admin_token = admin_token

    def provision(self, device_id: str) -> str:
        """Register the device, or rotate its key if it exists. Returns its API key."""
        try:
            body = self._post("/api/devices", {"id": device_id}, token=self._admin_token)
        except urllib.error.HTTPError as exc:
            if exc.code != 409:
                raise
            body = self._post(f"/api/devices/{device_id}/rotate-key", None, token=self._admin_token)
        return str(body["api_key"])

    def send(self, device_id: str, api_key: str, payload: Mapping[str, Any]) -> None:
        self._post(f"/api/devices/{device_id}/telemetry", payload, token=api_key)

    def _post(self, path: str, body: Mapping[str, Any] | None, *, token: str | None) -> dict[str, Any]:
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(  # noqa: S310 - URL comes from the operator's own config
            self._base + path, data=json.dumps(body or {}).encode(), headers=headers, method="POST"
        )
        with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
            result: dict[str, Any] = json.load(response)
            return result


def wait_for_api(api: str, timeout: float = 60.0) -> None:
    deadline = time.monotonic() + timeout
    while True:
        try:
            with urllib.request.urlopen(f"{api.rstrip('/')}/api/health", timeout=2):  # noqa: S310
                return
        except OSError:
            if time.monotonic() > deadline:
                raise
            time.sleep(1)


# ---------------------------------------------------------------- transports


class Transport(Protocol):
    def send(self, device_id: str, payload: Mapping[str, Any]) -> None: ...
    def close(self) -> None: ...


class HttpTransport:
    def __init__(self, client: ApiClient, keys: Mapping[str, str]) -> None:
        self._client = client
        self._keys = keys

    def send(self, device_id: str, payload: Mapping[str, Any]) -> None:
        try:
            self._client.send(device_id, self._keys[device_id], payload)
        except OSError as exc:
            log.warning("POST for %s failed: %s", device_id, exc)

    def close(self) -> None:
        pass


class MqttTransport:
    def __init__(self, host: str, port: int) -> None:
        import paho.mqtt.client as mqtt
        from paho.mqtt.enums import CallbackAPIVersion

        self._client = mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2, client_id="sensorvigil-sim")
        self._client.connect_async(host, port, keepalive=30)
        self._client.loop_start()

    def send(self, device_id: str, payload: Mapping[str, Any]) -> None:
        self._client.publish(f"devices/{device_id}/telemetry", json.dumps(payload), qos=1)

    def close(self) -> None:
        self._client.loop_stop()
        self._client.disconnect()


# ---------------------------------------------------------------- runner


class FleetSimulator:
    def __init__(self, fleet: list[VirtualSensor], transport: Transport, interval: float) -> None:
        self._fleet = fleet
        self._transport = transport
        self._interval = interval
        self._stopped = False

    def stop(self, *_: object) -> None:
        self._stopped = True

    def run(self, rounds: int = 0) -> int:
        sent = 0
        try:
            while not self._stopped and (rounds == 0 or sent < rounds):
                ts = datetime.now(UTC).isoformat()
                for sensor in self._fleet:
                    self._transport.send(sensor.device_id, {"ts": ts, "metrics": sensor.sample()})
                sent += 1
                time.sleep(self._interval)
        finally:
            self._transport.close()
        return sent


def parse_args(argv: list[str]) -> argparse.Namespace:
    env = os.environ.get
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--transport", choices=["mqtt", "http"], default=env("SIM_TRANSPORT", "mqtt"))
    p.add_argument("--api", default=env("API_URL", "http://127.0.0.1:8000"), help="backend base URL")
    p.add_argument("--admin-token", default=env("ADMIN_TOKEN"), help="registers the simulated devices")
    p.add_argument("--mqtt-host", default=env("MQTT_HOST", "127.0.0.1"))
    p.add_argument("--mqtt-port", type=int, default=int(env("MQTT_PORT", "1883")))
    p.add_argument("--devices", type=int, default=int(env("SIM_DEVICES", "5")))
    p.add_argument("--interval", type=float, default=float(env("SIM_INTERVAL", "1.0")), help="seconds per round")
    p.add_argument("--spike-rate", type=float, default=float(env("SIM_SPIKE_RATE", "0.01")))
    p.add_argument("--drift-rate", type=float, default=float(env("SIM_DRIFT_RATE", "0.002")))
    p.add_argument("--rounds", type=int, default=0, help="stop after N rounds (0 = forever)")
    p.add_argument("--seed", type=int, default=None)
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not args.admin_token:
        log.error("an admin token is needed to register devices (--admin-token or ADMIN_TOKEN)")
        return 2

    fleet = build_fleet(args.devices, seed=args.seed, spike_rate=args.spike_rate, drift_rate=args.drift_rate)
    wait_for_api(args.api)
    client = ApiClient(args.api, args.admin_token)
    keys = {sensor.device_id: client.provision(sensor.device_id) for sensor in fleet}
    log.info("provisioned %d devices", len(keys))

    transport: Transport = (
        HttpTransport(client, keys) if args.transport == "http" else MqttTransport(args.mqtt_host, args.mqtt_port)
    )
    simulator = FleetSimulator(fleet, transport, args.interval)
    signal.signal(signal.SIGINT, simulator.stop)
    signal.signal(signal.SIGTERM, simulator.stop)
    log.info("streaming %d devices over %s every %.1fs", len(fleet), args.transport, args.interval)
    log.info("sent %d rounds", simulator.run(args.rounds))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
