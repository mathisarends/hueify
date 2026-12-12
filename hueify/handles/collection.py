"""Local resource references and exact, scoped name lookup."""

from __future__ import annotations

import builtins
from abc import ABC, abstractmethod
from dataclasses import dataclass
from uuid import UUID

from hueify.clip import models as m
from hueify.errors import AmbiguousResourceError, ResourceNotFoundError
from hueify.handles.calls import results
from hueify.handles.observable import Observable
from hueify.hueify import Hueify
from hueify.resources import ResourceId, ResourceNamespace


@dataclass(frozen=True, slots=True)
class Reference:
    id: UUID
    name: str | None = None
    grouped_light_id: UUID | None = None


class Handle[E: m.HueEvent](Observable[E]):
    """A stable ID and optional discovery metadata, never a cache of live state."""

    kind: m.ResourceType
    event_model: type[E]

    def __init__(self, clip: Hueify, reference: Reference) -> None:
        super().__init__(
            clip.events, self.kind, self.event_model, resource_id=reference.id
        )
        self._clip = clip
        self._reference = reference

    @property
    def id(self) -> UUID:
        return self._reference.id

    @property
    def name(self) -> str | None:
        return self._reference.name


class Selection[S, H: Handle](ABC):
    """A whole collection or just the members of one group."""

    def __init__(self, clip: Hueify, handle: type[H]) -> None:
        self._clip = clip
        self._handle = handle

    @abstractmethod
    async def read_all(self) -> builtins.list[S]:
        """Read all snapshots in this selection without per-item requests."""

    async def list(self) -> builtins.list[H]:
        """Discover handles together, preserving their known names."""
        refs = await self._discover()
        return [self._handle(self._clip, ref) for ref in refs]

    async def by_name(self, name: str) -> H:
        """Resolve exactly one name after trimming and case folding."""
        refs = await self._discover()
        match = exact_match(name, refs, kind=self._handle.kind)
        return self._handle(self._clip, match)

    @abstractmethod
    async def _discover(self) -> builtins.list[Reference]:
        """Extract discovery metadata, resolving owners together when needed."""


class Collection[S, H: Handle, E: m.HueEvent](Selection[S, H], Observable[E]):
    def __init__(self, clip: Hueify, handle: type[H]) -> None:
        Selection.__init__(self, clip, handle)
        Observable.__init__(self, clip.events, handle.kind, handle.event_model)

    def by_id(self, resource_id: ResourceId) -> H:
        """Bind a known ID locally. Existence is checked by the next bridge call."""
        return self._handle(self._clip, Reference(UUID(str(resource_id))))


class NativeCollection[R: m.HueResource, H: Handle, E: m.HueEvent](Collection[R, H, E]):
    """Resources that already expose their useful state in a single CLIP model."""

    def __init__(
        self, clip: Hueify, handle: type[H], namespace: ResourceNamespace[R]
    ) -> None:
        super().__init__(clip, handle)
        self._namespace = namespace

    async def read_all(self) -> list[R]:
        return await results(self._namespace.list())

    async def _discover(self) -> list[Reference]:
        snapshots = await self.read_all()
        return [Reference(item.id, getattr(item, "name", None)) for item in snapshots]


def exact_match[T: Reference | m.Room](
    name: str, entries: list[T], *, kind: m.ResourceType
) -> T:
    wanted = name.strip().casefold()
    matches = [
        entry
        for entry in entries
        if entry.name and entry.name.strip().casefold() == wanted
    ]
    if not matches:
        known = ", ".join(entry.name for entry in entries if entry.name)
        raise ResourceNotFoundError(
            f"No {kind} named {name!r}. Known names: {known or 'none'}"
        )
    if len(matches) > 1:
        ids = [entry.id for entry in matches]
        raise AmbiguousResourceError(
            f"Multiple {kind} resources named {name!r}. Choose an ID from {ids}.",
            candidates=ids,
        )
    return matches[0]
