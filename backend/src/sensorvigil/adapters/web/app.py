"""FastAPI application factory."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from sensorvigil.adapters.web.routes import devices, fleet, telemetry
from sensorvigil.container import Container
from sensorvigil.domain.errors import (
    AuthenticationError,
    ConflictError,
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DomainError,
    InvalidTelemetryError,
)
from sensorvigil.logging_config import configure_logging
from sensorvigil.settings import Settings

_STATUS_BY_ERROR: dict[type[DomainError], int] = {
    DeviceNotFoundError: status.HTTP_404_NOT_FOUND,
    DeviceAlreadyExistsError: status.HTTP_409_CONFLICT,
    ConflictError: status.HTTP_409_CONFLICT,
    AuthenticationError: status.HTTP_401_UNAUTHORIZED,
    InvalidTelemetryError: status.HTTP_422_UNPROCESSABLE_CONTENT,
}


def create_app(settings: Settings | None = None, container: Container | None = None) -> FastAPI:
    settings = settings or Settings()
    container = container or Container(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        container.live.bind(asyncio.get_running_loop())
        container.start()
        pruning = asyncio.create_task(_prune_periodically(container))
        try:
            yield
        finally:
            pruning.cancel()
            container.stop()

    app = FastAPI(
        title="SensorVigil",
        version="2.0.0",
        summary="Real-time IoT telemetry with streaming anomaly detection.",
        lifespan=lifespan,
    )
    app.state.container = container

    @app.exception_handler(DomainError)
    async def domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        code = _STATUS_BY_ERROR.get(type(exc), status.HTTP_400_BAD_REQUEST)
        headers = {"WWW-Authenticate": "Bearer"} if code == status.HTTP_401_UNAUTHORIZED else None
        return JSONResponse({"detail": str(exc)}, status_code=code, headers=headers)

    app.include_router(devices.router)
    app.include_router(telemetry.router)
    app.include_router(fleet.router)

    # The built dashboard, when present, is served from the same origin.
    if settings.frontend_dist is not None and settings.frontend_dist.is_dir():
        app.mount("/", StaticFiles(directory=settings.frontend_dist, html=True), name="dashboard")
    return app


PRUNE_INTERVAL_SECONDS = 3600


async def _prune_periodically(container: Container) -> None:
    while True:
        try:
            await asyncio.to_thread(container.prune_expired)
        except Exception:  # a failed run must not stop future runs
            logging.getLogger(__name__).exception("pruning failed")
        await asyncio.sleep(PRUNE_INTERVAL_SECONDS)


def build() -> FastAPI:
    """Entry point for uvicorn: `uvicorn --factory sensorvigil.adapters.web.app:build`."""
    settings = Settings()
    configure_logging(settings.log_level, json_output=settings.log_json)
    return create_app(settings)
