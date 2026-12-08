"""Domain errors. The web layer maps each one to an HTTP status."""


class DomainError(Exception):
    """Base class for errors the application expects and handles."""


class InvalidTelemetryError(DomainError):
    pass


class DeviceNotFoundError(DomainError):
    def __init__(self, device_id: str) -> None:
        super().__init__(f"device {device_id!r} is not registered")
        self.device_id = device_id


class DeviceAlreadyExistsError(DomainError):
    def __init__(self, device_id: str) -> None:
        super().__init__(f"device {device_id!r} is already registered")
        self.device_id = device_id


class AuthenticationError(DomainError):
    pass


class ConflictError(DomainError):
    """A write collided with data stored concurrently (a unique constraint fired)."""
