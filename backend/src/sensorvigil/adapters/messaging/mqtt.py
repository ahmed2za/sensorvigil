"""MQTT telemetry subscriber.

Topic:   devices/<device_id>/telemetry
Payload: {"ts": "<ISO-8601>", "metrics": {"temperature": 21.4, ...}}

The broker authenticates clients; this subscriber additionally drops
messages for devices that are not registered (see docs/adr/0002).
"""

from __future__ import annotations

import logging
import time
from typing import Any

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from pydantic import ValidationError

from sensorvigil.adapters.metrics import Metrics
from sensorvigil.adapters.web.schemas import TelemetryIn
from sensorvigil.domain.errors import DomainError
from sensorvigil.domain.models import is_valid_device_id
from sensorvigil.services.ingestion import IngestionService

log = logging.getLogger(__name__)

TRANSPORT = "mqtt"


def device_id_from_topic(topic: str) -> str | None:
    parts = topic.split("/")
    if len(parts) != 3 or parts[0] != "devices" or parts[2] != "telemetry":
        return None
    return parts[1] if is_valid_device_id(parts[1]) else None


class MqttTelemetrySubscriber:
    def __init__(
        self,
        ingestion: IngestionService,
        metrics: Metrics,
        *,
        host: str,
        port: int,
        topic: str,
    ) -> None:
        self._ingestion = ingestion
        self._metrics = metrics
        self._host = host
        self._port = port
        self._topic = topic
        self._client = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id="sensorvigil-backend",
        )
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)

    def start(self) -> None:
        # Non-blocking: the API boots even if the broker is not up yet,
        # and paho keeps reconnecting in the background.
        self._client.connect_async(self._host, self._port, keepalive=30)
        self._client.loop_start()
        log.info("mqtt connecting", extra={"host": self._host, "port": self._port})

    def stop(self) -> None:
        self._client.disconnect()
        self._client.loop_stop()

    def _on_connect(self, client: mqtt.Client, _userdata: Any, _flags: Any, reason_code: Any, _properties: Any) -> None:
        if reason_code.is_failure:
            log.warning("mqtt connect refused", extra={"reason": str(reason_code)})
            return
        # Subscribing on every connect also re-subscribes after reconnects.
        client.subscribe(self._topic, qos=1)
        log.info("mqtt subscribed", extra={"topic": self._topic})

    def _on_message(self, _client: mqtt.Client, _userdata: Any, message: mqtt.MQTTMessage) -> None:
        self.handle(message.topic, message.payload)

    def handle(self, topic: str, payload: bytes | bytearray) -> None:
        """Process one message. Never raises: an exception here would kill paho's network thread."""
        device_id = device_id_from_topic(topic)
        if device_id is None:
            self._reject("bad_topic", topic=topic)
            return
        started = time.perf_counter()
        try:
            telemetry = TelemetryIn.model_validate_json(payload).to_domain(device_id)
            result = self._ingestion.ingest(telemetry)
        except (ValidationError, DomainError) as exc:
            self._reject(type(exc).__name__, device_id=device_id, error=str(exc)[:200])
            return
        except Exception:
            self._reject("internal_error", device_id=device_id)
            log.exception("mqtt ingest failed", extra={"device_id": device_id})
            return
        self._metrics.ingest_seconds.labels(TRANSPORT).observe(time.perf_counter() - started)
        self._metrics.record_ingest(TRANSPORT, result)

    def _reject(self, reason: str, **context: str) -> None:
        self._metrics.record_rejected(TRANSPORT, reason)
        log.warning("mqtt message dropped", extra={"reason": reason, **context})
