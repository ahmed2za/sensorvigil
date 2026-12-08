"""Core entities. Plain immutable dataclasses with no framework imports."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from types import MappingProxyType

from sensorvigil.domain.errors import InvalidTelemetryError

DEVICE_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"
METRIC_PATTERN = r"^[a-z][a-z0-9_]{0,31}$"
MAX_METRICS_PER_MESSAGE = 16

_DEVICE_ID = re.compile(DEVICE_ID_PATTERN)
_METRIC = re.compile(METRIC_PATTERN)


def is_valid_device_id(value: str) -> bool:
    return _DEVICE_ID.fullmatch(value) is not None


@dataclass(frozen=True, slots=True)
class Device:
    id: str
    api_key_hash: str
    created_at: datetime
    last_seen: datetime | None = None

    def is_online(self, now: datetime, window: timedelta) -> bool:
        return self.last_seen is not None and now - self.last_seen <= window


@dataclass(frozen=True, slots=True)
class Telemetry:
    """One message from one device: several metrics sampled at one instant."""

    device_id: str
    ts: datetime
    metrics: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not is_valid_device_id(self.device_id):
            raise InvalidTelemetryError(f"invalid device id: {self.device_id!r}")
        if self.ts.tzinfo is None:
            raise InvalidTelemetryError("timestamp must be timezone-aware")
        if not 1 <= len(self.metrics) <= MAX_METRICS_PER_MESSAGE:
            raise InvalidTelemetryError(f"a message carries 1 to {MAX_METRICS_PER_MESSAGE} metrics")
        for name, value in self.metrics.items():
            if _METRIC.fullmatch(name) is None:
                raise InvalidTelemetryError(f"invalid metric name: {name!r}")
            if not math.isfinite(value):
                raise InvalidTelemetryError(f"metric {name!r} must be a finite number")
        # Freeze the mapping too, so the whole object is truly immutable.
        object.__setattr__(self, "metrics", MappingProxyType(dict(self.metrics)))


@dataclass(frozen=True, slots=True)
class Reading:
    metric: str
    value: float
    ts: datetime


@dataclass(frozen=True, slots=True)
class Anomaly:
    device_id: str
    metric: str
    value: float
    score: float
    ts: datetime
    id: int | None = None  # assigned by the repository


@dataclass(frozen=True, slots=True)
class FleetStats:
    devices: int
    readings: int
    anomalies: int
