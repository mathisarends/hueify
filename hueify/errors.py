from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:
    from hueify.models import HueApiError


class HueError(Exception):
    """A failure reported by the Hue SDK."""


class HueifyError(HueError):
    """Base class for errors raised by hueify itself rather than by httpx2."""


class BridgeError(HueifyError):
    """The bridge returned API errors; the original payloads are in ``errors``."""

    def __init__(self, errors: Iterable[HueApiError]) -> None:
        self.errors = tuple(errors)
        super().__init__("; ".join(error.description for error in self.errors))


class ResourceNotFoundError(HueifyError):
    """A resource addressed by ID or name does not exist on the bridge."""


class AmbiguousResourceError(HueifyError):
    """A name matches several resources; choose a specific ID or group."""

    def __init__(self, message: str, *, candidates: Iterable[UUID] = ()) -> None:
        self.candidates = tuple(candidates)
        super().__init__(message)


class AuthenticationError(HueifyError):
    """The bridge rejected the application key."""


class BridgeConnectionError(HueifyError):
    """A transport failure prevented the bridge request from completing."""


class UnsupportedCapabilityError(HueifyError):
    """The target does not offer the requested feature."""


class PartialFailureError(BridgeError):
    """The bridge returned both successful results and errors."""

    def __init__(self, errors: Iterable[HueApiError], data: Iterable[object]) -> None:
        self.data = tuple(data)
        super().__init__(errors)


class EventOverflowError(HueifyError):
    """A watch consumer fell behind its bounded buffer and must resynchronize."""


class MissingCredentialsError(HueifyError):
    """No bridge IP and application key could be resolved for this client."""


class StreamAuthenticationError(AuthenticationError):
    """The bridge rejected the application key, so reconnecting cannot help."""


class MissingDependencyError(HueifyError):
    """A feature was used that needs an optional dependency of hueify."""


class EntertainmentError(HueifyError):
    """Streaming to an entertainment area failed."""


class EntertainmentAuthenticationError(EntertainmentError):
    """The bridge rejected the client key, so retrying cannot help."""
