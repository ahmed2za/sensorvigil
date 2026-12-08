"""Service tests run against in-memory fakes: no database, no framework."""

from datetime import UTC, datetime, timedelta

import pytest

from sensorvigil.domain.detection import RollingZScoreDetector
from sensorvigil.domain.errors import AuthenticationError, DeviceAlreadyExistsError, DeviceNotFoundError
from sensorvigil.domain.events import AnomalyDetected, TelemetryReceived
from sensorvigil.domain.models import Telemetry
from sensorvigil.services.devices import DeviceService
from sensorvigil.services.history import HistoryService
from sensorvigil.services.ingestion import IngestionService
from tests.fakes import FakeUnitOfWork, InMemoryStore, RecordingPublisher

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def store() -> InMemoryStore:
    return InMemoryStore()


@pytest.fixture
def devices(store: InMemoryStore) -> DeviceService:
    return DeviceService(lambda: FakeUnitOfWork(store), clock=lambda: T0)


@pytest.fixture
def publisher() -> RecordingPublisher:
    return RecordingPublisher()


@pytest.fixture
def ingestion(store: InMemoryStore, publisher: RecordingPublisher) -> IngestionService:
    detector = RollingZScoreDetector(window=30, min_samples=10)
    return IngestionService(lambda: FakeUnitOfWork(store), detector, publisher)


class TestDeviceService:
    def test_register_stores_only_the_hash(self, devices: DeviceService, store: InMemoryStore) -> None:
        issued = devices.register("s1")
        assert store.devices["s1"].api_key_hash != issued.api_key
        devices.authenticate("s1", issued.api_key)

    def test_register_twice_fails(self, devices: DeviceService) -> None:
        devices.register("s1")
        with pytest.raises(DeviceAlreadyExistsError):
            devices.register("s1")

    def test_rotation_invalidates_old_key(self, devices: DeviceService) -> None:
        old = devices.register("s1").api_key
        new = devices.rotate_key("s1").api_key
        devices.authenticate("s1", new)
        with pytest.raises(AuthenticationError):
            devices.authenticate("s1", old)

    def test_rotate_unknown_device(self, devices: DeviceService) -> None:
        with pytest.raises(DeviceNotFoundError):
            devices.rotate_key("ghost")

    def test_unknown_device_and_wrong_key_fail_alike(self, devices: DeviceService) -> None:
        key = devices.register("s1").api_key
        with pytest.raises(AuthenticationError) as unknown:
            devices.authenticate("ghost", key)
        with pytest.raises(AuthenticationError) as wrong:
            devices.authenticate("s1", "nope")
        assert str(unknown.value) == str(wrong.value)

    def test_now_uses_injected_clock(self, devices: DeviceService) -> None:
        assert devices.now() == T0


class TestIngestionService:
    def test_unregistered_device_is_refused(self, ingestion: IngestionService, store: InMemoryStore) -> None:
        with pytest.raises(DeviceNotFoundError):
            ingestion.ingest(Telemetry("ghost", T0, {"t": 1.0}))
        assert store.readings == []

    def test_stores_readings_and_publishes_after_commit(
        self, devices: DeviceService, ingestion: IngestionService, store: InMemoryStore, publisher: RecordingPublisher
    ) -> None:
        devices.register("s1")
        result = ingestion.ingest(Telemetry("s1", T0, {"temperature": 21.0, "humidity": 40.0}))
        assert result.stored == 2
        assert len(store.readings) == 2
        assert store.devices["s1"].last_seen == T0
        assert publisher.events == [TelemetryReceived(Telemetry("s1", T0, {"temperature": 21.0, "humidity": 40.0}))]

    def test_spike_becomes_a_stored_and_published_anomaly(
        self, devices: DeviceService, ingestion: IngestionService, publisher: RecordingPublisher
    ) -> None:
        devices.register("s1")
        for i in range(20):
            ingestion.ingest(Telemetry("s1", T0 + timedelta(seconds=i), {"t": 22.0 + (0.1 if i % 2 else -0.1)}))
        result = ingestion.ingest(Telemetry("s1", T0 + timedelta(seconds=30), {"t": 40.0}))
        assert len(result.anomalies) == 1
        assert result.anomalies[0].id is not None
        assert isinstance(publisher.events[-1], AnomalyDetected)

    def test_history_reports_stats(
        self, devices: DeviceService, ingestion: IngestionService, store: InMemoryStore
    ) -> None:
        devices.register("s1")
        ingestion.ingest(Telemetry("s1", T0, {"t": 1.0}))
        history = HistoryService(lambda: FakeUnitOfWork(store))
        stats = history.stats()
        assert (stats.devices, stats.readings, stats.anomalies) == (1, 1, 0)
        with pytest.raises(DeviceNotFoundError):
            history.readings("ghost", None, 10)
