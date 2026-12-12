"""One resource, addressed by its ID."""

from abc import ABC, abstractmethod
from uuid import UUID

from hueify.clip import ClipClient, Endpoint
from hueify.clip.models import HueEvent, HueResource, ResourceType
from hueify.handles.calls import single
from hueify.handles.observable import Observable


class Handle[E: HueEvent](Observable[E]):
    """A stable ID and the name it was found under, never cached state.

    Two handles are equal if they address the same resource.
    """

    kind: ResourceType
    event_model: type[E]

    def __init__(
        self, clip: ClipClient, resource_id: UUID, name: str | None = None
    ) -> None:
        super().__init__(
            clip.events, self.kind, self.event_model, resource_id=resource_id
        )
        self._clip = clip
        self._id = resource_id
        self._name = name

    def __repr__(self) -> str:
        return f"{type(self).__name__}(id={str(self.id)!r}, name={self.name!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Handle):
            return NotImplemented
        return (self.kind, self.id) == (other.kind, other.id)

    def __hash__(self) -> int:
        return hash((self.kind, self.id))

    @property
    def id(self) -> UUID:
        return self._id

    @property
    def name(self) -> str | None:
        """The name at lookup time, or ``None`` if the handle came from an ID."""
        return self._name


class ModelHandle[R: HueResource, E: HueEvent](Handle[E], ABC):
    """A resource whose CLIP model already is its state."""

    @property
    @abstractmethod
    def _endpoint(self) -> Endpoint[R]:
        """The endpoint that serves this resource type."""

    async def read(self) -> R:
        """Fetch the current state from the bridge."""
        return await single(self._endpoint.get(self.id))
