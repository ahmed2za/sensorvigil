from datetime import UTC, datetime, timedelta

import pytest

from sensorvigil.domain.errors import InvalidTelemetryError
from sensorvigil.domain.models import Device, Telemetry

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def test_telemetry_is_deeply_immutable() -> None:
    source = {"temperature": 21.0}
    t = Telemetry("s1", NOW, source)
    source["temperature"] = 99.0
    assert t.metrics["temperature"] == 21.0
    with pytest.raises(TypeError):
        t.metrics["temperature"] = 1.0  # type: ignore[index]


@pytest.mark.parametrize(
    ("device_id", "ts", "metrics"),
    [
        ("bad id", NOW, {"t": 1.0}),
        ("s1", NOW.replace(tzinfo=None), {"t": 1.0}),
        ("s1", NOW, {}),
        ("s1", NOW, {f"m{i}": 1.0 for i in range(17)}),
        ("s1", NOW, {"Temp": 1.0}),
        ("s1", NOW, {"t": float("nan")}),
        ("s1", NOW, {"t": float("inf")}),
    ],
)
def test_invalid_telemetry_is_rejected(device_id: str, ts: datetime, metrics: dict[str, float]) -> None:
    with pytest.raises(InvalidTelemetryError):
        Telemetry(device_id, ts, metrics)


def test_device_online_window() -> None:
    window = timedelta(seconds=30)
    assert not Device("s1", "h", NOW).is_online(NOW, window)
    assert Device("s1", "h", NOW, last_seen=NOW - timedelta(seconds=10)).is_online(NOW, window)
    assert not Device("s1", "h", NOW, last_seen=NOW - timedelta(seconds=31)).is_online(NOW, window)
