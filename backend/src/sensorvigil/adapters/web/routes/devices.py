"""Device registry: registration and key rotation (admin), listing and history (public)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, status

from sensorvigil.adapters.web.dependencies import AdminOnly, ContainerDep, DeviceId
from sensorvigil.adapters.web.schemas import DeviceOut, DeviceRegistration, ErrorOut, IssuedKeyOut, ReadingOut
from sensorvigil.domain.models import METRIC_PATTERN

router = APIRouter(prefix="/api/devices", tags=["devices"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    dependencies=[AdminOnly],
    responses={409: {"model": ErrorOut}},
)
def register_device(body: DeviceRegistration, container: ContainerDep) -> IssuedKeyOut:
    issued = container.devices.register(body.id)
    return IssuedKeyOut(device_id=issued.device_id, api_key=issued.api_key)


@router.post("/{device_id}/rotate-key", dependencies=[AdminOnly], responses={404: {"model": ErrorOut}})
def rotate_key(device_id: DeviceId, container: ContainerDep) -> IssuedKeyOut:
    issued = container.devices.rotate_key(device_id)
    return IssuedKeyOut(device_id=issued.device_id, api_key=issued.api_key)


@router.get("")
def list_devices(container: ContainerDep) -> list[DeviceOut]:
    now = container.devices.now()
    return [
        DeviceOut.from_domain(d, online=d.is_online(now, container.online_window)) for d in container.devices.list()
    ]


@router.get("/{device_id}/readings", responses={404: {"model": ErrorOut}})
def list_readings(
    device_id: DeviceId,
    container: ContainerDep,
    metric: Annotated[str | None, Query(pattern=METRIC_PATTERN)] = None,
    limit: Annotated[int, Query(ge=1, le=2000)] = 200,
) -> list[ReadingOut]:
    return [ReadingOut.from_domain(r) for r in container.history.readings(device_id, metric, limit)]
