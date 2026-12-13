"""Rooms, zones and the grouped-light service they share."""

from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import Field

from hueify.clip.models.base import (
    HueEvent,
    HueRequest,
    HueResource,
    NamedMetadata,
    NamedResource,
    OwnedEvent,
    ResourceReference,
    ResourceType,
)
from hueify.clip.models.lights import (
    AlertState,
    ColorState,
    ColorTemperatureState,
    DimmingEventState,
    DimmingState,
    DynamicsState,
    LightStateMixin,
    OnState,
    SignalingState,
)


class GroupArchetype(StrEnum):
    LIVING_ROOM = "living_room"
    KITCHEN = "kitchen"
    DINING = "dining"
    BEDROOM = "bedroom"
    KIDS_BEDROOM = "kids_bedroom"
    BATHROOM = "bathroom"
    NURSERY = "nursery"
    RECREATION = "recreation"
    OFFICE = "office"
    GYM = "gym"
    HALLWAY = "hallway"
    TOILET = "toilet"
    FRONT_DOOR = "front_door"
    GARAGE = "garage"
    TERRACE = "terrace"
    GARDEN = "garden"
    DRIVEWAY = "driveway"
    CARPORT = "carport"
    HOME = "home"
    DOWNSTAIRS = "downstairs"
    UPSTAIRS = "upstairs"
    TOP_FLOOR = "top_floor"
    ATTIC = "attic"
    GUEST_ROOM = "guest_room"
    STAIRCASE = "staircase"
    LOUNGE = "lounge"
    MAN_CAVE = "man_cave"
    COMPUTER = "computer"
    STUDIO = "studio"
    MUSIC = "music"
    TV = "tv"
    READING = "reading"
    CLOSET = "closet"
    STORAGE = "storage"
    LAUNDRY_ROOM = "laundry_room"
    BALCONY = "balcony"
    PORCH = "porch"
    BARBECUE = "barbecue"
    POOL = "pool"
    OTHER = "other"


class GroupMetadata(NamedMetadata):
    archetype: GroupArchetype | str


class GroupMetadataUpdate(HueRequest):
    name: str | None = Field(default=None, min_length=1, max_length=32)
    archetype: GroupArchetype | str | None = None


class Group(NamedResource):
    metadata: GroupMetadata
    children: list[ResourceReference] = Field(default_factory=list)
    services: list[ResourceReference] = Field(default_factory=list)


class Room(Group):
    type: Literal[ResourceType.ROOM] = ResourceType.ROOM


class Zone(Group):
    type: Literal[ResourceType.ZONE] = ResourceType.ZONE


class GroupUpdate(HueRequest):
    metadata: GroupMetadataUpdate | GroupMetadata | None = None
    children: list[ResourceReference] | None = None


class GroupCreate(HueRequest):
    metadata: GroupMetadata
    children: list[ResourceReference] = Field(default_factory=list)


class GroupedLight(HueResource, LightStateMixin):
    """Aggregated light service a room, a zone or the home is controlled through."""

    id: UUID
    type: Literal[ResourceType.GROUPED_LIGHT] = ResourceType.GROUPED_LIGHT
    id_v1: str | None = None
    owner: ResourceReference | None = None
    on: OnState | None = None
    dimming: DimmingState | None = None
    color_temperature: ColorTemperatureState | None = None
    color: ColorState | None = None
    dynamics: DynamicsState | None = None
    alert: AlertState | None = None
    signaling: SignalingState | None = None


class GroupEvent(HueEvent):
    """A change to a room or zone."""

    type: Literal[ResourceType.ROOM, ResourceType.ZONE]
    metadata: GroupMetadataUpdate | None = None
    children: list[ResourceReference] | None = None
    services: list[ResourceReference] | None = None


class RoomEvent(GroupEvent):
    type: Literal[ResourceType.ROOM] = ResourceType.ROOM


class ZoneEvent(GroupEvent):
    type: Literal[ResourceType.ZONE] = ResourceType.ZONE


class GroupedLightEvent(OwnedEvent, LightStateMixin):
    type: Literal[ResourceType.GROUPED_LIGHT] = ResourceType.GROUPED_LIGHT
    on: OnState | None = None
    dimming: DimmingEventState | None = None
    color_temperature: ColorTemperatureState | None = None
    color: ColorState | None = None
    dynamics: DynamicsState | None = None
    alert: AlertState | None = None
    signaling: SignalingState | None = None
