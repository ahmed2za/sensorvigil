from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine

from sensorvigil.adapters.persistence.unit_of_work import create_db_engine
from sensorvigil.adapters.web.app import create_app
from sensorvigil.container import Container
from sensorvigil.settings import Settings

BACKEND_DIR = Path(__file__).resolve().parent.parent
ADMIN_TOKEN = "test-admin-token"


def migrate(engine: Engine, revision: str = "head", *, downgrade: bool = False) -> None:
    """Run the real Alembic migrations over an existing engine's connection."""
    config = Config(BACKEND_DIR / "alembic.ini")
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        (command.downgrade if downgrade else command.upgrade)(config, revision)


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    """A fresh SQLite database built by the real migrations."""
    engine = create_db_engine(f"sqlite:///{tmp_path / 'test.db'}")
    migrate(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="sqlite://",  # unused: tests inject the engine
        admin_token=SecretStr(ADMIN_TOKEN),
        anomaly_window=30,
        anomaly_min_samples=10,
    )


@pytest.fixture
def container(settings: Settings, engine: Engine) -> Container:
    return Container(settings, engine=engine)


@pytest.fixture
def client(settings: Settings, container: Container) -> Iterator[TestClient]:
    with TestClient(create_app(settings, container)) as c:
        yield c


@pytest.fixture
def admin() -> dict[str, str]:
    return {"Authorization": f"Bearer {ADMIN_TOKEN}"}


@pytest.fixture
def register(client: TestClient, admin: dict[str, str]) -> Callable[[str], dict[str, str]]:
    """Register a device and return headers carrying its API key."""

    def _register(device_id: str) -> dict[str, str]:
        res = client.post("/api/devices", json={"id": device_id}, headers=admin)
        assert res.status_code == 201, res.text
        return {"Authorization": f"Bearer {res.json()['api_key']}"}

    return _register
