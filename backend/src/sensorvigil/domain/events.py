"""Events the ingestion service announces to the outside world."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from sensorvigil.domain.models import Anomaly, Telemetry


@dataclass(frozen=True, slots=True)
class TelemetryReceived:
    telemetry: Telemetry

    def to_dict(self) -> dict[str, Any]:
        t = self.telemetry
        return {"type": "telemetry", "device_id": t.device_id, "ts": t.ts.isoformat(), "metrics": dict(t.metrics)}


@dataclass(frozen=True, slots=True)
class AnomalyDetected:
    anomaly: Anomaly

    def to_dict(self) -> dict[str, Any]:
        a = self.anomaly
        return {
            "type": "anomaly",
            "id": a.id,
            "device_id": a.device_id,
            "metric": a.metric,
            "value": a.value,
            "score": a.score,
            "ts": a.ts.isoformat(),
        }


DomainEvent = TelemetryReceived | AnomalyDetected


class EventPublisher(Protocol):
    def publish(self, event: DomainEvent) -> None: ...
