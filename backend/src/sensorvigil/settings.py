"""Configuration from environment variables (and an optional .env file)."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", frozen=True)

    database_url: str = "sqlite:///./sensorvigil.db"
    admin_token: SecretStr | None = None
    log_level: str = "INFO"
    log_json: bool = True

    mqtt_enabled: bool = False
    mqtt_host: str = "localhost"
    mqtt_port: int = Field(default=1883, ge=1, le=65535)
    mqtt_topic: str = "devices/+/telemetry"

    anomaly_window: int = Field(default=60, ge=2)
    anomaly_min_samples: int = Field(default=20, ge=2)
    anomaly_z_threshold: float = Field(default=3.5, gt=0)

    online_window_seconds: int = Field(default=30, ge=1)
    retention_days: int = Field(default=7, ge=1)
    frontend_dist: Path | None = None
