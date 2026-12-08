"""Composition root: the one place where concrete classes are wired together."""

from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import Engine

from sensorvigil.adapters.messaging.mqtt import MqttTelemetrySubscriber
from sensorvigil.adapters.metrics import Metrics
from sensorvigil.adapters.persistence.unit_of_work import SqlUnitOfWorkFactory, create_db_engine
from sensorvigil.adapters.web.live import LiveBroadcaster
from sensorvigil.domain.detection import RollingZScoreDetector
from sensorvigil.services.devices import DeviceService
from sensorvigil.services.history import HistoryService
from sensorvigil.services.ingestion import IngestionService
from sensorvigil.settings import Settings

log = logging.getLogger(__name__)


class Container:
    def __init__(self, settings: Settings, engine: Engine | None = None) -> None:
        self.settings = settings
        self.engine = engine or create_db_engine(settings.database_url)
        self.metrics = Metrics()
        self.live = LiveBroadcaster(self.metrics)
        self.online_window = timedelta(seconds=settings.online_window_seconds)
        self.retention = timedelta(days=settings.retention_days)

        uow_factory = SqlUnitOfWorkFactory(self.engine)
        detector = RollingZScoreDetector(
            window=settings.anomaly_window,
            min_samples=settings.anomaly_min_samples,
            z_threshold=settings.anomaly_z_threshold,
        )
        self.devices = DeviceService(uow_factory)
        self.history = HistoryService(uow_factory)
        self.ingestion = IngestionService(uow_factory, detector, self.live)

        self.mqtt: MqttTelemetrySubscriber | None = None
        if settings.mqtt_enabled:
            self.mqtt = MqttTelemetrySubscriber(
                self.ingestion,
                self.metrics,
                host=settings.mqtt_host,
                port=settings.mqtt_port,
                topic=settings.mqtt_topic,
            )

    def start(self) -> None:
        if self.mqtt is not None:
            self.mqtt.start()

    def prune_expired(self) -> int:
        """Delete data older than the retention period. Run periodically by the web app."""
        removed = self.history.prune(self.devices.now() - self.retention)
        log.info("pruned expired data", extra={"rows": removed})
        return removed

    def stop(self) -> None:
        if self.mqtt is not None:
            self.mqtt.stop()
        self.engine.dispose()
