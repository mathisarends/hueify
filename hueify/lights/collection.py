"""All lights of a bridge, or just the members of one group."""

from __future__ import annotations

import builtins
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import aclosing

from hueify.clip import ClipClient
from hueify.clip import models as m
from hueify.handles import Collection, Selection, exact_match, results
from hueify.lights.light import Light
from hueify.lights.state import LightState


class Lights(Collection[Light, LightState, m.LightEvent]):
    """All lights of the bridge."""

    def __init__(self, clip: ClipClient) -> None:
        super().__init__(clip, Light)

    async def list(self) -> builtins.list[Light]:
        lights = await results(self._clip.lights.list())
        return _bind(self._clip, lights)

    async def read_all(self) -> builtins.list[LightState]:
        lights = await results(self._clip.lights.list())
        return [LightState.from_light(light) for light in lights]

    async def by_name(self, name: str, *, room: str | None = None) -> Light:
        """Find exactly one light. Pass a room if the name repeats between rooms."""
        if room is None:
            return await super().by_name(name)
        rooms = await results(self._clip.rooms.list())
        group = exact_match(room, rooms, kind=m.ResourceType.ROOM)
        lights = await results(self._clip.lights.list())
        members = _bind(self._clip, _members(group, lights))
        return exact_match(name, members, kind=m.ResourceType.LIGHT)


class GroupLights(Selection[Light, LightState]):
    """The lights of one room or zone."""

    def __init__(
        self, clip: ClipClient, read_group: Callable[[], Awaitable[m.Group]]
    ) -> None:
        super().__init__(clip, Light)
        self._read_group = read_group

    async def list(self) -> builtins.list[Light]:
        lights = await self._fetch()
        return _bind(self._clip, lights)

    async def read_all(self) -> builtins.list[LightState]:
        lights = await self._fetch()
        return [LightState.from_light(light) for light in lights]

    async def watch(self) -> AsyncGenerator[m.LightEvent]:
        """Iterate over the changes of every light that is a member right now."""
        lights = await self._fetch()
        members = {light.id for light in lights}
        changes = self._clip.events.watch(m.ResourceType.LIGHT, m.LightEvent)
        async with aclosing(changes):
            async for event in changes:
                if event.id in members:
                    yield event

    async def _fetch(self) -> builtins.list[m.Light]:
        group = await self._read_group()
        lights = await results(self._clip.lights.list())
        return _members(group, lights)


def _members(group: m.Group, lights: Sequence[m.Light]) -> list[m.Light]:
    """A room lists the devices that own its lights, a zone the lights themselves."""
    children = {child.rid for child in group.children}
    return [
        light for light in lights if light.id in children or light.owner.rid in children
    ]


def _bind(clip: ClipClient, lights: Sequence[m.Light]) -> list[Light]:
    return [Light(clip, light.id, light.name) for light in lights]
