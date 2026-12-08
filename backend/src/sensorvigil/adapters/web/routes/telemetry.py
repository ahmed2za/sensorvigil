"""Telemetry ingestion over HTTP, for devices that cannot speak MQTT."""

from __future__ import annotations

import time

from fastapi import APIRouter, status

from sensorvigil.adapters.web.dependencies import AuthenticatedDevice, ContainerDep
from sensorvigil.adapters.web.schemas import AnomalyOut, ErrorOut, IngestOut, TelemetryIn

router = APIRouter(prefix="/api/devices", tags=["telemetry"])

TRANSPORT = "http"


@router.post(
    "/{device_id}/telemetry",
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorOut}, 422: {"model": ErrorOut}},
)
def ingest(device_id: AuthenticatedDevice, body: TelemetryIn, container: ContainerDep) -> IngestOut:
    started = time.perf_counter()
    result = container.ingestion.ingest(body.to_domain(device_id))
    container.metrics.ingest_seconds.labels(TRANSPORT).observe(time.perf_counter() - started)
    container.metrics.record_ingest(TRANSPORT, result)
    return IngestOut(stored=result.stored, anomalies=[AnomalyOut.from_domain(a) for a in result.anomalies])
