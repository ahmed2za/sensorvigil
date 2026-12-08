import json

import pytest

from sensorvigil.adapters.messaging.mqtt import MqttTelemetrySubscriber, device_id_from_topic
from sensorvigil.container import Container


@pytest.mark.parametrize(
    ("topic", "expected"),
    [
        ("devices/sensor-01/telemetry", "sensor-01"),
        ("devices/sensor-01/status", None),
        ("devices//telemetry", None),
        ("other/sensor-01/telemetry", None),
        ("devices/a/b/telemetry", None),
        ("devices/bad id/telemetry", None),
    ],
)
def test_device_id_from_topic(topic: str, expected: str | None) -> None:
    assert device_id_from_topic(topic) == expected


@pytest.fixture
def subscriber(container: Container) -> MqttTelemetrySubscriber:
    container.devices.register("s1")
    return MqttTelemetrySubscriber(container.ingestion, container.metrics, host="localhost", port=1883, topic="#")


def rejected(container: Container, reason: str) -> float:
    value = container.metrics.registry.get_sample_value(
        "sensorvigil_messages_rejected_total", {"transport": "mqtt", "reason": reason}
    )
    return value or 0.0


def test_valid_message_is_stored(subscriber: MqttTelemetrySubscriber, container: Container) -> None:
    subscriber.handle("devices/s1/telemetry", json.dumps({"metrics": {"t": 21.0}}).encode())
    assert container.history.stats().readings == 1


@pytest.mark.parametrize(
    ("topic", "payload", "reason"),
    [
        ("devices/s1/status", b"{}", "bad_topic"),
        ("devices/s1/telemetry", b"not json", "ValidationError"),
        ("devices/s1/telemetry", b'{"metrics": {"T": 1}}', "InvalidTelemetryError"),
        ("devices/ghost/telemetry", b'{"metrics": {"t": 1}}', "DeviceNotFoundError"),
    ],
)
def test_bad_messages_are_dropped_and_counted(
    subscriber: MqttTelemetrySubscriber, container: Container, topic: str, payload: bytes, reason: str
) -> None:
    subscriber.handle(topic, payload)
    assert container.history.stats().readings == 0
    assert rejected(container, reason) == 1


def test_unexpected_errors_never_escape(
    subscriber: MqttTelemetrySubscriber, container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_: object) -> None:
        raise RuntimeError("db down")

    monkeypatch.setattr(container.ingestion, "ingest", boom)
    subscriber.handle("devices/s1/telemetry", b'{"metrics": {"t": 1}}')
    assert rejected(container, "internal_error") == 1
