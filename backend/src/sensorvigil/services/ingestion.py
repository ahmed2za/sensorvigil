"""Telemetry ingestion: store, detect, announce.

Every transport (HTTP, MQTT) hands its messages to `IngestionService`, so
they all behave the same way and the logic is tested once.
"""

from __future__ import annotations

from dataclasses import dataclass

from sensorvigil.domain.detection import AnomalyDetector
from sensorvigil.domain.errors import DeviceNotFoundError
from sensorvigil.domain.events import AnomalyDetected, EventPublisher, TelemetryReceived
from sensorvigil.domain.models import Anomaly, Telemetry
from sensorvigil.domain.ports import UnitOfWorkFactory

SCORE_DECIMALS = 3


@dataclass(frozen=True, slots=True)
class IngestResult:
    stored: int
    anomalies: tuple[Anomaly, ...]


class IngestionService:
    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        detector: AnomalyDetector,
        publisher: EventPublisher,
    ) -> None:
        self._uow_factory = uow_factory
        self._detector = detector
        self._publisher = publisher

    def ingest(self, telemetry: Telemetry) -> IngestResult:
        anomalies: list[Anomaly] = []
        with self._uow_factory() as uow:
            if uow.devices.get(telemetry.device_id) is None:
                raise DeviceNotFoundError(telemetry.device_id)
            uow.devices.mark_seen(telemetry.device_id, telemetry.ts)
            uow.readings.add_many(telemetry.device_id, telemetry.ts, telemetry.metrics)
            for metric, value in telemetry.metrics.items():
                verdict = self._detector.observe((telemetry.device_id, metric), value)
                if verdict.is_anomaly:
                    candidate = Anomaly(
                        device_id=telemetry.device_id,
                        metric=metric,
                        value=value,
                        score=round(verdict.score, SCORE_DECIMALS),
                        ts=telemetry.ts,
                    )
                    anomalies.append(uow.anomalies.add(candidate))
            uow.commit()

        # Publish only after the commit: listeners never see data that was rolled back.
        self._publisher.publish(TelemetryReceived(telemetry))
        for anomaly in anomalies:
            self._publisher.publish(AnomalyDetected(anomaly))
        return IngestResult(stored=len(telemetry.metrics), anomalies=tuple(anomalies))
