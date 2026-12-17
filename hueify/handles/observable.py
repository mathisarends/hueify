from typing import Literal
from uuid import UUID

from hueify.clip import EventStream, Watch
from hueify.clip.models import HueEvent, ResourceType


class Observable[E: HueEvent]:
    def __init__(
        self,
        events: EventStream,
        kind: ResourceType | Literal["*"],
        model: type[E],
        *,
        resource_id: UUID | None = None,
    ) -> None:
        self._events = events
        self._event_kind = kind
        self._event_model = model
        self._event_source = resource_id

    def watch(self) -> Watch[E]:
        return self._events.watch(
            self._event_kind, self._event_model, resource_id=self._event_source
        )
