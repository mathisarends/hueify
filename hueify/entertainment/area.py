"""Streaming areas share the same bridge session and retry subscriptions."""

from hueify.clip.models import (
    EntertainmentConfiguration,
    EntertainmentConfigurationEvent,
    ResourceType,
)
from hueify.entertainment.stream import DEFAULT_RATE, EntertainmentStream
from hueify.handles import Handle, single


class EntertainmentArea(Handle[EntertainmentConfigurationEvent]):
    kind = ResourceType.ENTERTAINMENT_CONFIGURATION
    event_model = EntertainmentConfigurationEvent

    async def read(self) -> EntertainmentConfiguration:
        areas = self._clip.entertainment
        return await single(areas.get(self.id))

    def stream(self, *, rate: int = DEFAULT_RATE) -> EntertainmentStream:
        """Create a session. Enter its async context to acquire the area."""
        areas = self._clip.entertainment
        return areas.stream(self.id, rate=rate)
