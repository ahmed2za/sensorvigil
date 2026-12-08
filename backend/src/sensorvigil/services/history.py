"""Read-side queries for the dashboard."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from sensorvigil.domain.errors import DeviceNotFoundError
from sensorvigil.domain.models import Anomaly, FleetStats, Reading
from sensorvigil.domain.ports import UnitOfWorkFactory


class HistoryService:
    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    def readings(self, device_id: str, metric: str | None, limit: int) -> Sequence[Reading]:
        with self._uow_factory() as uow:
            if uow.devices.get(device_id) is None:
                raise DeviceNotFoundError(device_id)
            return uow.readings.recent(device_id, metric, limit)

    def anomalies(self, device_id: str | None, limit: int) -> Sequence[Anomaly]:
        with self._uow_factory() as uow:
            return uow.anomalies.recent(device_id, limit)

    def stats(self) -> FleetStats:
        with self._uow_factory() as uow:
            return FleetStats(
                devices=uow.devices.count(),
                readings=uow.readings.count(),
                anomalies=uow.anomalies.count(),
            )

    def prune(self, older_than: datetime) -> int:
        """Delete readings and anomalies recorded before `older_than`; returns rows removed."""
        with self._uow_factory() as uow:
            removed = uow.readings.delete_older_than(older_than) + uow.anomalies.delete_older_than(older_than)
            uow.commit()
        return removed
