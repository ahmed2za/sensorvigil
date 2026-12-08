"""HTTP request and response bodies. Domain objects never leak into JSON directly."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from sensorvigil.domain.errors import InvalidTelemetryError
from sensorvigil.domain.models import (
    DEVICE_ID_PATTERN,
    MAX_METRICS_PER_MESSAGE,
    Anomaly,
    Device,
    FleetStats,
    Reading,
    Telemetry,
)

MAX_CLOCK_SKEW = timedelta(minutes=5)


class TelemetryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ts: AwareDatetime | None = Field(default=None, description="Sample time; server time when omitted")
    metrics: dict[str, float] = Field(min_length=1, max_length=MAX_METRICS_PER_MESSAGE)

    def to_domain(self, device_id: str) -> Telemetry:
        """Raises InvalidTelemetryError for values the domain refuses (bad names, NaN, future time)."""
        now = datetime.now(UTC)
        ts = self.ts.astimezone(UTC) if self.ts else now
        # A device with an unset clock could otherwise stay "online" forever.
        if ts > now + MAX_CLOCK_SKEW:
            raise InvalidTelemetryError(f"timestamp {ts.isoformat()} is in the future")
        return Telemetry(device_id=device_id, ts=ts, metrics=self.metrics)


class DeviceRegistration(BaseModel):
    id: str = Field(pattern=DEVICE_ID_PATTERN, examples=["sensor-01"])


class IssuedKeyOut(BaseModel):
    device_id: str
    api_key: str = Field(description="Shown once. Store it on the device; the server keeps only a hash.")


class DeviceOut(BaseModel):
    id: str
    created_at: datetime
    last_seen: datetime | None
    online: bool

    @classmethod
    def from_domain(cls, device: Device, *, online: bool) -> DeviceOut:
        return cls(id=device.id, created_at=device.created_at, last_seen=device.last_seen, online=online)


class ReadingOut(BaseModel):
    metric: str
    value: float
    ts: datetime

    @classmethod
    def from_domain(cls, reading: Reading) -> ReadingOut:
        return cls(metric=reading.metric, value=reading.value, ts=reading.ts)


class AnomalyOut(BaseModel):
    id: int
    device_id: str
    metric: str
    value: float
    score: float
    ts: datetime

    @classmethod
    def from_domain(cls, anomaly: Anomaly) -> AnomalyOut:
        assert anomaly.id is not None, "anomaly must be stored before it is returned"
        return cls(
            id=anomaly.id,
            device_id=anomaly.device_id,
            metric=anomaly.metric,
            value=anomaly.value,
            score=anomaly.score,
            ts=anomaly.ts,
        )


class IngestOut(BaseModel):
    stored: int
    anomalies: list[AnomalyOut]


class StatsOut(BaseModel):
    devices: int
    readings: int
    anomalies: int

    @classmethod
    def from_domain(cls, stats: FleetStats) -> StatsOut:
        return cls(devices=stats.devices, readings=stats.readings, anomalies=stats.anomalies)


class ErrorOut(BaseModel):
    detail: str
