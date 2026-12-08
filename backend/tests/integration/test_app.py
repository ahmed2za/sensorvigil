from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from sensorvigil.adapters.web.app import build, create_app
from sensorvigil.container import Container
from sensorvigil.domain.models import Telemetry
from sensorvigil.settings import Settings


def test_serves_built_dashboard_when_present(tmp_path: Path, settings: Settings, container: Container) -> None:
    (tmp_path / "index.html").write_text("<h1>SensorVigil</h1>")
    app = create_app(settings.model_copy(update={"frontend_dist": tmp_path}), container)
    with TestClient(app) as client:
        assert "SensorVigil" in client.get("/").text
        assert client.get("/api/health").status_code == 200


def test_build_reads_environment(monkeypatch, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'x.db'}")
    monkeypatch.setenv("LOG_JSON", "false")
    app = build()
    assert app.title == "SensorVigil"
    app.state.container.stop()


def test_container_starts_and_stops_mqtt(settings: Settings, container: Container, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    calls: list[str] = []
    with_mqtt = Container(settings.model_copy(update={"mqtt_enabled": True}), engine=container.engine)
    assert with_mqtt.mqtt is not None
    monkeypatch.setattr(with_mqtt.mqtt, "start", lambda: calls.append("start"))
    monkeypatch.setattr(with_mqtt.mqtt, "stop", lambda: calls.append("stop"))
    with_mqtt.start()
    with_mqtt.stop()
    assert calls == ["start", "stop"]


def test_prune_expired_keeps_only_recent_data(container: Container) -> None:
    container.devices.register("s1")
    now = datetime.now(UTC)
    container.ingestion.ingest(Telemetry("s1", now - timedelta(days=30), {"t": 1.0, "h": 2.0}))
    container.ingestion.ingest(Telemetry("s1", now, {"t": 1.0}))
    assert container.prune_expired() == 2
    assert container.history.stats().readings == 1
