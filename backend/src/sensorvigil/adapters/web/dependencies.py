"""FastAPI dependencies: access to the container and authentication."""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Depends, HTTPException, Path, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from sensorvigil.container import Container
from sensorvigil.domain.models import DEVICE_ID_PATTERN

_bearer = HTTPBearer(auto_error=False)
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


ContainerDep = Annotated[Container, Depends(get_container)]
DeviceId = Annotated[str, Path(pattern=DEVICE_ID_PATTERN, examples=["sensor-01"])]


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"})


def require_admin(container: ContainerDep, credentials: Credentials) -> None:
    expected = container.settings.admin_token
    if expected is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "admin API disabled: ADMIN_TOKEN is not set")
    if credentials is None or not hmac.compare_digest(
        credentials.credentials.encode(), expected.get_secret_value().encode()
    ):
        raise _unauthorized("admin token required")


def require_device(device_id: DeviceId, container: ContainerDep, credentials: Credentials) -> str:
    """Authenticate the device named in the path; returns its id."""
    if credentials is None:
        raise _unauthorized("device API key required")
    container.devices.authenticate(device_id, credentials.credentials)  # raises AuthenticationError
    return device_id


AdminOnly = Depends(require_admin)
AuthenticatedDevice = Annotated[str, Depends(require_device)]
