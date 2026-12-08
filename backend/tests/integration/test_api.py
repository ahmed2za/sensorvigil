from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from sensorvigil.adapters.persistence.unit_of_work import SqlDeviceRepository

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
Register = Callable[[str], dict[str, str]]


def send(
    client: TestClient, device: str, headers: dict[str, str], metrics: dict[str, float], ts: datetime | None = None
):  # type: ignore[no-untyped-def]
    body: dict[str, object] = {"metrics": metrics}
    if ts is not None:
        body["ts"] = ts.isoformat()
    return client.post(f"/api/devices/{device}/telemetry", json=body, headers=headers)


class TestDeviceRegistry:
    def test_registration_requires_admin(self, client: TestClient) -> None:
        assert client.post("/api/devices", json={"id": "s1"}).status_code == 401
        bad = {"Authorization": "Bearer wrong"}
        assert client.post("/api/devices", json={"id": "s1"}, headers=bad).status_code == 401

    def test_register_and_list(self, client: TestClient, register: Register) -> None:
        register("s1")
        devices = client.get("/api/devices").json()
        assert [(d["id"], d["online"], d["last_seen"]) for d in devices] == [("s1", False, None)]

    def test_duplicate_registration_conflicts(
        self, client: TestClient, admin: dict[str, str], register: Register
    ) -> None:
        register("s1")
        assert client.post("/api/devices", json={"id": "s1"}, headers=admin).status_code == 409

    def test_invalid_device_id(self, client: TestClient, admin: dict[str, str]) -> None:
        assert client.post("/api/devices", json={"id": "bad id"}, headers=admin).status_code == 422

    def test_key_rotation(self, client: TestClient, admin: dict[str, str], register: Register) -> None:
        old = register("s1")
        res = client.post("/api/devices/s1/rotate-key", headers=admin)
        new = {"Authorization": f"Bearer {res.json()['api_key']}"}
        assert send(client, "s1", old, {"t": 1.0}).status_code == 401
        assert send(client, "s1", new, {"t": 1.0}).status_code == 201
        assert client.post("/api/devices/ghost/rotate-key", headers=admin).status_code == 404

    def test_admin_api_disabled_without_token(self, client: TestClient) -> None:
        container = client.app.state.container  # type: ignore[attr-defined]
        container.settings = container.settings.model_copy(update={"admin_token": None})
        assert client.post("/api/devices", json={"id": "s1"}).status_code == 503


class TestTelemetry:
    def test_requires_the_devices_own_key(self, client: TestClient, register: Register) -> None:
        s1, s2 = register("s1"), register("s2")
        assert send(client, "s1", {}, {"t": 1.0}).status_code == 401
        assert send(client, "s1", s2, {"t": 1.0}).status_code == 401
        res = send(client, "s1", s1, {"t": 1.0})
        assert res.status_code == 201
        assert res.json() == {"stored": 1, "anomalies": []}

    def test_live_device_is_online(self, client: TestClient, register: Register) -> None:
        send(client, "s1", register("s1"), {"t": 1.0})
        assert client.get("/api/devices").json()[0]["online"] is True

    def test_readings_oldest_first_filter_and_limit(self, client: TestClient, register: Register) -> None:
        key = register("s1")
        for i in range(5):
            send(client, "s1", key, {"temperature": 20.0 + i, "humidity": 50.0}, T0 + timedelta(seconds=i))
        temps = client.get("/api/devices/s1/readings", params={"metric": "temperature", "limit": 2}).json()
        assert [r["value"] for r in temps] == [23.0, 24.0]
        assert len(client.get("/api/devices/s1/readings").json()) == 10
        assert client.get("/api/devices/ghost/readings").status_code == 404

    def test_out_of_order_message_keeps_last_seen(self, client: TestClient, register: Register) -> None:
        key = register("s1")
        send(client, "s1", key, {"t": 1.0}, T0 + timedelta(minutes=5))
        send(client, "s1", key, {"t": 1.0}, T0)
        last_seen = datetime.fromisoformat(client.get("/api/devices").json()[0]["last_seen"])
        assert last_seen == T0 + timedelta(minutes=5)

    def test_spike_flows_to_anomalies_stats_and_metrics(self, client: TestClient, register: Register) -> None:
        key = register("s1")
        for i in range(20):
            send(client, "s1", key, {"temperature": 22.0 + (0.1 if i % 2 else -0.1)}, T0 + timedelta(seconds=i))
        res = send(client, "s1", key, {"temperature": 40.0}, T0 + timedelta(seconds=30)).json()
        assert [a["metric"] for a in res["anomalies"]] == ["temperature"]
        assert client.get("/api/anomalies", params={"device_id": "s1"}).json()[0]["value"] == 40.0
        assert client.get("/api/anomalies", params={"device_id": "other"}).json() == []
        assert client.get("/api/stats").json() == {"devices": 1, "readings": 21, "anomalies": 1}
        metrics = client.get("/metrics").text
        assert 'sensorvigil_readings_ingested_total{transport="http"} 21.0' in metrics
        assert 'sensorvigil_anomalies_detected_total{metric="temperature"} 1.0' in metrics

    def test_validation(self, client: TestClient, register: Register) -> None:
        key = register("s1")
        assert send(client, "s1", key, {}).status_code == 422
        assert send(client, "s1", key, {"Bad Name": 1.0}).status_code == 422
        assert send(client, "s1", key, {"t": "hot"}).status_code == 422  # type: ignore[dict-item]
        naive = client.post(
            "/api/devices/s1/telemetry", json={"ts": "2026-12-01T12:00:00", "metrics": {"t": 1}}, headers=key
        )
        assert naive.status_code == 422
        assert client.get("/api/devices/s1/readings", params={"limit": 0}).status_code == 422


def test_websocket_streams_events(client: TestClient, register: Register) -> None:
    key = register("s1")
    with client.websocket_connect("/ws") as ws:
        send(client, "s1", key, {"t": 21.0}, T0)
        event = ws.receive_json()
    assert event == {"type": "telemetry", "device_id": "s1", "ts": T0.isoformat(), "metrics": {"t": 21.0}}


def test_health(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok", "mqtt": False}


def test_timestamps_from_the_future_are_refused(client: TestClient, register: Register) -> None:
    key = register("s1")
    assert send(client, "s1", key, {"t": 1.0}, datetime.now(UTC) + timedelta(hours=1)).status_code == 422
    assert send(client, "s1", key, {"t": 1.0}, datetime.now(UTC) + timedelta(minutes=1)).status_code == 201


def test_concurrent_registration_conflicts_instead_of_crashing(
    client: TestClient, admin: dict[str, str], register: Register, monkeypatch: pytest.MonkeyPatch
) -> None:
    register("s1")
    # Simulate the race: the existence check misses a row another request just wrote.
    monkeypatch.setattr(SqlDeviceRepository, "get", lambda _self, _id: None)
    assert client.post("/api/devices", json={"id": "s1"}, headers=admin).status_code == 409
