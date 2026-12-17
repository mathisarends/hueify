from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:
    from hueify.clip.models import HueApiError


class HueifyError(Exception):
    pass


class BridgeError(HueifyError):
    def __init__(self, errors: Iterable[HueApiError]) -> None:
        self.errors = tuple(errors)
        super().__init__("; ".join(error.description for error in self.errors))


class ResourceNotFoundError(HueifyError):
    pass


class AmbiguousResourceError(HueifyError):
    def __init__(self, message: str, *, candidates: Iterable[UUID] = ()) -> None:
        self.candidates = tuple(candidates)
        super().__init__(message)


class AuthenticationError(HueifyError):
    pass


class BridgeConnectionError(HueifyError):
    pass


class UnsupportedCapabilityError(HueifyError):
    pass


class PartialFailureError(BridgeError):
    def __init__(self, errors: Iterable[HueApiError], data: Iterable[object]) -> None:
        self.data = tuple(data)
        super().__init__(errors)


class EventOverflowError(HueifyError):
    pass


class MissingCredentialsError(HueifyError):
    pass


class StreamAuthenticationError(AuthenticationError):
    pass


class MissingDependencyError(HueifyError):
    pass


class EntertainmentError(HueifyError):
    pass


class EntertainmentAuthenticationError(EntertainmentError):
    pass
