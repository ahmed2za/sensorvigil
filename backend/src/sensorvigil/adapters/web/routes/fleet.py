"""Fleet-wide views: anomalies, totals, live stream, health and metrics."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response, WebSocket

from sensorvigil.adapters.web.dependencies import ContainerDep
from sensorvigil.adapters.web.schemas import AnomalyOut, StatsOut
from sensorvigil.container import Container
from sensorvigil.domain.models import DEVICE_ID_PATTERN

router = APIRouter(tags=["fleet"])


@router.get("/api/anomalies")
def list_anomalies(
    container: ContainerDep,
    device_id: Annotated[str | None, Query(pattern=DEVICE_ID_PATTERN)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> list[AnomalyOut]:
    return [AnomalyOut.from_domain(a) for a in container.history.anomalies(device_id, limit)]


@router.get("/api/stats")
def stats(container: ContainerDep) -> StatsOut:
    return StatsOut.from_domain(container.history.stats())


@router.get("/api/health")
def health(container: ContainerDep) -> dict[str, bool | str]:
    return {"status": "ok", "mqtt": container.mqtt is not None}


@router.get("/metrics", include_in_schema=False)
def metrics(container: ContainerDep) -> Response:
    return Response(container.metrics.exposition(), media_type="text/plain; version=0.0.4")


@router.websocket("/ws")
async def live(websocket: WebSocket) -> None:
    container: Container = websocket.app.state.container
    await container.live.serve(websocket)
