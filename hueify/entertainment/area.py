from hueify.clip import ClipClient, Endpoint
from hueify.clip import models as m
from hueify.entertainment.stream import DEFAULT_RATE, EntertainmentStream
from hueify.handles import ModelCollection, ModelHandle


class EntertainmentArea(
    ModelHandle[m.EntertainmentConfiguration, m.EntertainmentConfigurationEvent]
):
    kind = m.ResourceType.ENTERTAINMENT_CONFIGURATION
    event_model = m.EntertainmentConfigurationEvent

    def stream(self, *, rate: int = DEFAULT_RATE) -> EntertainmentStream:
        return EntertainmentStream(self._clip, self.id, rate=rate)

    @property
    def _endpoint(self) -> Endpoint[m.EntertainmentConfiguration]:
        return self._clip.entertainment


class EntertainmentAreas(
    ModelCollection[
        EntertainmentArea,
        m.EntertainmentConfiguration,
        m.EntertainmentConfigurationEvent,
    ]
):
    def __init__(self, clip: ClipClient) -> None:
        super().__init__(clip, EntertainmentArea, clip.entertainment)
