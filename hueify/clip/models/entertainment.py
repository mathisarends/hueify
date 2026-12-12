"""Entertainment areas and the services they stream to."""

from enum import StrEnum
from typing import Literal

from pydantic import Field

from hueify.clip.models.base import (
    HueEvent,
    HueModel,
    HueRequest,
    MetadataUpdate,
    NamedMetadata,
    NamedResource,
    OwnedEvent,
    OwnedResource,
    ResourceReference,
    ResourceType,
)


class EntertainmentConfigurationType(StrEnum):
    SCREEN = "screen"
    MONITOR = "monitor"
    MUSIC = "music"
    THREE_D_SPACE = "3dspace"
    OTHER = "other"


class StreamingStatus(StrEnum):
    INACTIVE = "inactive"
    ACTIVE = "active"


class EntertainmentPosition(HueModel):
    """Where a channel sits in the room, as a -1 to 1 cube around the viewer."""

    x: float = Field(ge=-1, le=1)
    y: float = Field(ge=-1, le=1)
    z: float = Field(ge=-1, le=1)


class EntertainmentChannelMember(HueModel):
    service: ResourceReference
    index: int


class EntertainmentChannel(HueModel):
    """One addressable slot of a streaming frame, and the segments it drives."""

    channel_id: int = Field(ge=0, le=255)
    position: EntertainmentPosition
    members: list[EntertainmentChannelMember] = Field(default_factory=list)


class EntertainmentServiceLocation(HueModel):
    service: ResourceReference
    position: EntertainmentPosition | None = None
    positions: list[EntertainmentPosition] = Field(default_factory=list)
    equalization_factor: float | None = None


class EntertainmentLocations(HueModel):
    service_locations: list[EntertainmentServiceLocation] = Field(default_factory=list)


class StreamProxyMode(StrEnum):
    AUTO = "auto"
    MANUAL = "manual"


class StreamProxy(HueModel):
    """The light the bridge routes the stream through."""

    mode: StreamProxyMode | str | None = None
    node: ResourceReference | None = None


class EntertainmentConfiguration(NamedResource):
    """An entertainment area: the channels a streaming session can address."""

    type: Literal[ResourceType.ENTERTAINMENT_CONFIGURATION] = (
        ResourceType.ENTERTAINMENT_CONFIGURATION
    )
    id_v1: str | None = None
    configuration_type: EntertainmentConfigurationType | str | None = None
    status: StreamingStatus | str | None = None
    active_streamer: ResourceReference | None = None
    stream_proxy: StreamProxy | None = None
    channels: list[EntertainmentChannel] = Field(default_factory=list)
    locations: EntertainmentLocations | None = None
    light_services: list[ResourceReference] = Field(default_factory=list)

    @property
    def is_streaming(self) -> bool:
        return self.status == StreamingStatus.ACTIVE


class StreamAction(StrEnum):
    START = "start"
    STOP = "stop"


class EntertainmentConfigurationUpdate(HueRequest):
    action: StreamAction | None = None
    metadata: NamedMetadata | None = None
    configuration_type: EntertainmentConfigurationType | None = None
    stream_proxy: StreamProxy | None = None


class EntertainmentSegment(HueModel):
    start: int
    length: int


class EntertainmentSegments(HueModel):
    configurable: bool | None = None
    max_segments: int | None = None
    segments: list[EntertainmentSegment] = Field(default_factory=list)


class Entertainment(OwnedResource):
    type: Literal[ResourceType.ENTERTAINMENT] = ResourceType.ENTERTAINMENT
    renderer: bool | None = None
    proxy: bool | None = None
    max_streams: int | None = None
    segments: EntertainmentSegments | None = None


class EntertainmentConfigurationEvent(HueEvent):
    """Partial area state, including streaming status and ownership changes."""

    type: Literal[ResourceType.ENTERTAINMENT_CONFIGURATION] = (
        ResourceType.ENTERTAINMENT_CONFIGURATION
    )
    metadata: MetadataUpdate | None = None
    configuration_type: EntertainmentConfigurationType | None = None
    status: StreamingStatus | str | None = None
    active_streamer: ResourceReference | None = None
    channels: list[EntertainmentChannel] | None = None
    locations: EntertainmentLocations | None = None
    stream_proxy: StreamProxy | None = None

    @property
    def is_streaming(self) -> bool | None:
        return (
            self.status == StreamingStatus.ACTIVE if self.status is not None else None
        )


class EntertainmentEvent(OwnedEvent):
    type: Literal[ResourceType.ENTERTAINMENT] = ResourceType.ENTERTAINMENT
    renderer: bool | None = None
    proxy: bool | None = None
    max_streams: int | None = None
    segments: EntertainmentSegments | None = None
