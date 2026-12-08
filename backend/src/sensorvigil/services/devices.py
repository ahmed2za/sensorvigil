"""Device registration, key rotation and authentication."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sensorvigil.domain.errors import AuthenticationError, ConflictError, DeviceAlreadyExistsError, DeviceNotFoundError
from sensorvigil.domain.models import Device
from sensorvigil.domain.ports import UnitOfWorkFactory
from sensorvigil.domain.security import generate_api_key, hash_api_key, verify_api_key

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class IssuedKey:
    """A freshly issued key. The plain key exists only in this object."""

    device_id: str
    api_key: str


class DeviceService:
    def __init__(self, uow_factory: UnitOfWorkFactory, clock: Clock = utc_now) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def register(self, device_id: str) -> IssuedKey:
        key = generate_api_key()
        with self._uow_factory() as uow:
            if uow.devices.get(device_id) is not None:
                raise DeviceAlreadyExistsError(device_id)
            uow.devices.add(Device(id=device_id, api_key_hash=hash_api_key(key), created_at=self._clock()))
            try:
                uow.commit()
            except ConflictError as exc:  # registered by a concurrent request after our check
                raise DeviceAlreadyExistsError(device_id) from exc
        return IssuedKey(device_id, key)

    def rotate_key(self, device_id: str) -> IssuedKey:
        key = generate_api_key()
        with self._uow_factory() as uow:
            if uow.devices.get(device_id) is None:
                raise DeviceNotFoundError(device_id)
            uow.devices.set_api_key_hash(device_id, hash_api_key(key))
            uow.commit()
        return IssuedKey(device_id, key)

    def authenticate(self, device_id: str, api_key: str) -> None:
        """Raise AuthenticationError unless `api_key` belongs to `device_id`.

        An unknown device and a wrong key fail the same way, so the
        response does not reveal which device ids exist.
        """
        with self._uow_factory() as uow:
            device = uow.devices.get(device_id)
        if device is None or not verify_api_key(api_key, device.api_key_hash):
            raise AuthenticationError("invalid device credentials")

    def list(self) -> Sequence[Device]:
        with self._uow_factory() as uow:
            return uow.devices.list()

    def now(self) -> datetime:
        return self._clock()
