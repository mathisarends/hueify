"""Many resources: list them, read them together, or find one by name."""

from __future__ import annotations

import builtins
from abc import ABC, abstractmethod
from collections.abc import Sequence
from uuid import UUID

from hueify.clip import ClipClient, Endpoint, ResourceId
from hueify.clip import models as m
from hueify.errors import AmbiguousResourceError, ResourceNotFoundError
from hueify.handles.calls import results
from hueify.handles.handle import Handle
from hueify.handles.observable import Observable


class Selection[H: Handle, S](ABC):
    """Some resources of one type, such as the lights of a room."""

    def __init__(self, clip: ClipClient, handle: type[H]) -> None:
        self._clip = clip
        self._handle = handle

    @abstractmethod
    async def list(self) -> builtins.list[H]:
        """Find every resource of this selection, with its name."""

    @abstractmethod
    async def read_all(self) -> builtins.list[S]:
        """Read every state at once instead of one request per resource."""

    async def by_name(self, name: str) -> H:
        """Find exactly one resource, ignoring case and surrounding spaces."""
        handles = await self.list()
        return exact_match(name, handles, kind=self._handle.kind)


class Collection[H: Handle, S, E: m.HueEvent](Selection[H, S], Observable[E]):
    """All resources of one type."""

    def __init__(self, clip: ClipClient, handle: type[H]) -> None:
        Selection.__init__(self, clip, handle)
        Observable.__init__(self, clip.events, handle.kind, handle.event_model)

    def by_id(self, resource_id: ResourceId) -> H:
        """Address a known ID without a request. The next call checks that it exists."""
        return self._handle(self._clip, UUID(str(resource_id)))


class ModelCollection[
    H: Handle,
    R: m.NamedResource | m.Device | m.SmartScene,
    E: m.HueEvent,
](Collection[H, R, E]):
    """Resources whose CLIP model already is their state and carries their name."""

    def __init__(
        self, clip: ClipClient, handle: type[H], endpoint: Endpoint[R]
    ) -> None:
        super().__init__(clip, handle)
        self._endpoint = endpoint

    async def list(self) -> builtins.list[H]:
        resources = await self.read_all()
        return [self._handle(self._clip, item.id, item.name) for item in resources]

    async def read_all(self) -> builtins.list[R]:
        return await results(self._endpoint.list())


def exact_match[T: Handle | m.NamedResource](
    name: str,
    entries: Sequence[T],
    *,
    kind: m.ResourceType,
    advice: str = "Choose an ID",
) -> T:
    wanted = _normalized(name)
    matches = [entry for entry in entries if _normalized(entry.name) == wanted]
    if not matches:
        known = ", ".join(entry.name for entry in entries if entry.name)
        raise ResourceNotFoundError(
            f"No {kind} named {name!r}. Known names: {known or 'none'}"
        )
    if len(matches) > 1:
        ids = [entry.id for entry in matches]
        raise AmbiguousResourceError(
            f"Multiple {kind} resources named {name!r}. {advice}: "
            f"{', '.join(map(str, ids))}",
            candidates=ids,
        )
    return matches[0]


def _normalized(name: str | None) -> str | None:
    return None if name is None else name.strip().casefold()
