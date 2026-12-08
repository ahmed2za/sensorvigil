"""SQLAlchemy implementations of the persistence ports."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from types import TracebackType
from typing import Any, Self, cast

from sqlalchemy import CursorResult, Engine, create_engine, delete, event, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from sensorvigil.adapters.persistence.tables import AnomalyRow, DeviceRow, ReadingRow
from sensorvigil.domain.errors import ConflictError
from sensorvigil.domain.models import Anomaly, Device, Reading


def create_db_engine(url: str) -> Engine:
    if not url.startswith("sqlite"):
        return create_engine(url, pool_pre_ping=True)

    # SQLite: MQTT and HTTP threads share connections, and foreign keys
    # are off unless every connection turns them on.
    engine = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection: Any, _record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


class SqlDeviceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, device_id: str) -> Device | None:
        row = self._session.get(DeviceRow, device_id)
        return _to_device(row) if row else None

    def add(self, device: Device) -> None:
        self._session.add(
            DeviceRow(
                id=device.id,
                api_key_hash=device.api_key_hash,
                created_at=device.created_at,
                last_seen=device.last_seen,
            )
        )

    def set_api_key_hash(self, device_id: str, api_key_hash: str) -> None:
        self._session.execute(update(DeviceRow).where(DeviceRow.id == device_id).values(api_key_hash=api_key_hash))

    def mark_seen(self, device_id: str, ts: datetime) -> None:
        # One conditional UPDATE: correct even when two messages race.
        self._session.execute(
            update(DeviceRow)
            .where(DeviceRow.id == device_id)
            .where((DeviceRow.last_seen.is_(None)) | (DeviceRow.last_seen < ts))
            .values(last_seen=ts)
        )

    def list(self) -> Sequence[Device]:
        rows = self._session.scalars(select(DeviceRow).order_by(DeviceRow.id))
        return [_to_device(r) for r in rows]

    def count(self) -> int:
        return self._session.scalar(select(func.count()).select_from(DeviceRow)) or 0


class SqlReadingRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_many(self, device_id: str, ts: datetime, metrics: Mapping[str, float]) -> None:
        self._session.add_all(
            ReadingRow(device_id=device_id, metric=metric, value=value, ts=ts) for metric, value in metrics.items()
        )

    def recent(self, device_id: str, metric: str | None, limit: int) -> Sequence[Reading]:
        query = select(ReadingRow).where(ReadingRow.device_id == device_id)
        if metric is not None:
            query = query.where(ReadingRow.metric == metric)
        rows = self._session.scalars(query.order_by(ReadingRow.ts.desc(), ReadingRow.id.desc()).limit(limit)).all()
        return [Reading(metric=r.metric, value=r.value, ts=r.ts) for r in reversed(rows)]

    def count(self) -> int:
        return self._session.scalar(select(func.count()).select_from(ReadingRow)) or 0

    def delete_older_than(self, cutoff: datetime) -> int:
        return _rowcount(self._session.execute(delete(ReadingRow).where(ReadingRow.ts < cutoff)))


class SqlAnomalyRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, anomaly: Anomaly) -> Anomaly:
        row = AnomalyRow(
            device_id=anomaly.device_id,
            metric=anomaly.metric,
            value=anomaly.value,
            score=anomaly.score,
            ts=anomaly.ts,
        )
        self._session.add(row)
        self._session.flush()  # assigns the id
        return _to_anomaly(row)

    def recent(self, device_id: str | None, limit: int) -> Sequence[Anomaly]:
        query = select(AnomalyRow)
        if device_id is not None:
            query = query.where(AnomalyRow.device_id == device_id)
        rows = self._session.scalars(query.order_by(AnomalyRow.ts.desc(), AnomalyRow.id.desc()).limit(limit))
        return [_to_anomaly(r) for r in rows]

    def count(self) -> int:
        return self._session.scalar(select(func.count()).select_from(AnomalyRow)) or 0

    def delete_older_than(self, cutoff: datetime) -> int:
        return _rowcount(self._session.execute(delete(AnomalyRow).where(AnomalyRow.ts < cutoff)))


class SqlUnitOfWork:
    """One database transaction exposing the three repositories."""

    devices: SqlDeviceRepository
    readings: SqlReadingRepository
    anomalies: SqlAnomalyRepository

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._session: Session | None = None

    def __enter__(self) -> Self:
        session = self._session = self._session_factory()
        self.devices = SqlDeviceRepository(session)
        self.readings = SqlReadingRepository(session)
        self.anomalies = SqlAnomalyRepository(session)
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        assert self._session is not None
        try:
            self._session.rollback()  # no-op after commit(); undoes anything uncommitted
        finally:
            self._session.close()
            self._session = None

    def commit(self) -> None:
        assert self._session is not None, "commit() outside of `with`"
        try:
            self._session.commit()
        except IntegrityError as exc:
            raise ConflictError(str(exc.orig)) from exc


class SqlUnitOfWorkFactory:
    def __init__(self, engine: Engine) -> None:
        self._session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    def __call__(self) -> SqlUnitOfWork:
        return SqlUnitOfWork(self._session_factory)


def _to_device(row: DeviceRow) -> Device:
    return Device(id=row.id, api_key_hash=row.api_key_hash, created_at=row.created_at, last_seen=row.last_seen)


def _to_anomaly(row: AnomalyRow) -> Anomaly:
    return Anomaly(id=row.id, device_id=row.device_id, metric=row.metric, value=row.value, score=row.score, ts=row.ts)


def _rowcount(result: Any) -> int:
    # DML statements return a CursorResult; Session.execute is typed for the general case.
    return cast(CursorResult[Any], result).rowcount
