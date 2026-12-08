"""Persistence interfaces the services depend on.

A Unit of Work groups the repositories of one transaction: everything done
inside `with uow:` is committed together by `uow.commit()` or rolled back
when the block exits without it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from types import TracebackType
from typing import Protocol, Self

from sensorvigil.domain.models import Anomaly, Device, Reading


class DeviceRepository(Protocol):
    def get(self, device_id: str) -> Device | None: ...
    def add(self, device: Device) -> None: ...
    def set_api_key_hash(self, device_id: str, api_key_hash: str) -> None: ...
    def mark_seen(self, device_id: str, ts: datetime) -> None:
        """Move last_seen forward to `ts`; never backwards."""
        ...

    def list(self) -> Sequence[Device]: ...
    def count(self) -> int: ...


class ReadingRepository(Protocol):
    def add_many(self, device_id: str, ts: datetime, metrics: Mapping[str, float]) -> None: ...
    def recent(self, device_id: str, metric: str | None, limit: int) -> Sequence[Reading]:
        """Most recent readings, returned oldest first."""
        ...

    def count(self) -> int: ...
    def delete_older_than(self, cutoff: datetime) -> int: ...


class AnomalyRepository(Protocol):
    def add(self, anomaly: Anomaly) -> Anomaly:
        """Store and return the anomaly with its id."""
        ...

    def recent(self, device_id: str | None, limit: int) -> Sequence[Anomaly]:
        """Most recent anomalies, newest first."""
        ...

    def count(self) -> int: ...
    def delete_older_than(self, cutoff: datetime) -> int: ...


class UnitOfWork(Protocol):
    # Read-only properties: an implementation may expose more specific repository types.
    @property
    def devices(self) -> DeviceRepository: ...
    @property
    def readings(self) -> ReadingRepository: ...
    @property
    def anomalies(self) -> AnomalyRepository: ...

    def __enter__(self) -> Self: ...
    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None: ...
    def commit(self) -> None: ...


UnitOfWorkFactory = Callable[[], UnitOfWork]
