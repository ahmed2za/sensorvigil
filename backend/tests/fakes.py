"""In-memory implementations of the persistence ports, for fast unit tests."""

from __future__ import annotations

import itertools
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from types import TracebackType
from typing import Self

from sensorvigil.domain.events import DomainEvent
from sensorvigil.domain.models import Anomaly, Device, Reading


class InMemoryStore:
    def __init__(self) -> None:
        self.devices: dict[str, Device] = {}
        self.readings: list[tuple[str, Reading]] = []
        self.anomalies: list[Anomaly] = []
        self.ids = itertools.count(1)


class FakeDevices:
    def __init__(self, store: InMemoryStore) -> None:
        self._s = store

    def get(self, device_id: str) -> Device | None:
        return self._s.devices.get(device_id)

    def add(self, device: Device) -> None:
        self._s.devices[device.id] = device

    def set_api_key_hash(self, device_id: str, api_key_hash: str) -> None:
        self._s.devices[device_id] = replace(self._s.devices[device_id], api_key_hash=api_key_hash)

    def mark_seen(self, device_id: str, ts: datetime) -> None:
        d = self._s.devices[device_id]
        if d.last_seen is None or ts > d.last_seen:
            self._s.devices[device_id] = replace(d, last_seen=ts)

    def list(self) -> Sequence[Device]:
        return sorted(self._s.devices.values(), key=lambda d: d.id)

    def count(self) -> int:
        return len(self._s.devices)


class FakeReadings:
    def __init__(self, store: InMemoryStore) -> None:
        self._s = store

    def add_many(self, device_id: str, ts: datetime, metrics: Mapping[str, float]) -> None:
        self._s.readings.extend((device_id, Reading(m, v, ts)) for m, v in metrics.items())

    def recent(self, device_id: str, metric: str | None, limit: int) -> Sequence[Reading]:
        rows = [r for d, r in self._s.readings if d == device_id and metric in (None, r.metric)]
        return rows[-limit:]

    def count(self) -> int:
        return len(self._s.readings)

    def delete_older_than(self, cutoff: datetime) -> int:
        kept = [(d, r) for d, r in self._s.readings if r.ts >= cutoff]
        removed, self._s.readings = len(self._s.readings) - len(kept), kept
        return removed


class FakeAnomalies:
    def __init__(self, store: InMemoryStore) -> None:
        self._s = store

    def add(self, anomaly: Anomaly) -> Anomaly:
        stored = replace(anomaly, id=next(self._s.ids))
        self._s.anomalies.append(stored)
        return stored

    def recent(self, device_id: str | None, limit: int) -> Sequence[Anomaly]:
        rows = [a for a in reversed(self._s.anomalies) if device_id in (None, a.device_id)]
        return rows[:limit]

    def count(self) -> int:
        return len(self._s.anomalies)

    def delete_older_than(self, cutoff: datetime) -> int:
        kept = [a for a in self._s.anomalies if a.ts >= cutoff]
        removed, self._s.anomalies = len(self._s.anomalies) - len(kept), kept
        return removed


class FakeUnitOfWork:
    """Commits by keeping changes; without commit() it restores a snapshot."""

    def __init__(self, store: InMemoryStore) -> None:
        self._store = store
        self.devices = FakeDevices(store)
        self.readings = FakeReadings(store)
        self.anomalies = FakeAnomalies(store)
        self.committed = False

    def __enter__(self) -> Self:
        self._snapshot = (dict(self._store.devices), list(self._store.readings), list(self._store.anomalies))
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        if not self.committed:
            self._store.devices, self._store.readings, self._store.anomalies = self._snapshot

    def commit(self) -> None:
        self.committed = True


class RecordingPublisher:
    def __init__(self) -> None:
        self.events: list[DomainEvent] = []

    def publish(self, event: DomainEvent) -> None:
        self.events.append(event)
