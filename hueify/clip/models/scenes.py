"""Scenes and scheduled smart scenes."""

from enum import StrEnum
from typing import Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from hueify.clip.models.base import (
    HueEvent,
    HueModel,
    HueRequest,
    HueResource,
    MetadataUpdate,
    Milliseconds,
    NamedMetadata,
    NamedResource,
    ResourceReference,
    ResourceType,
)
from hueify.clip.models.lights import (
    ColorState,
    ColorTemperatureState,
    DimmingState,
    EffectAction,
    EffectParameters,
    EffectsState,
    LightUpdate,
)


class SceneStatusValue(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    STATIC = "static"
    DYNAMIC_PALETTE = "dynamic_palette"


class SceneStatus(HueModel):
    active: SceneStatusValue | None = None
    last_recall: str | None = None


class SceneAction(StrEnum):
    ACTIVE = "active"
    DYNAMIC_PALETTE = "dynamic_palette"
    STATIC = "static"


class SceneActionTarget(HueModel):
    target: ResourceReference
    action: LightUpdate


class ImageResourceReference(HueModel):
    rid: UUID
    rtype: Literal[ResourceType.PUBLIC_IMAGE] = ResourceType.PUBLIC_IMAGE


class SceneMetadata(NamedMetadata):
    name: str = Field(min_length=1, max_length=32)
    image: ImageResourceReference | None = None
    appdata: str | None = Field(default=None, min_length=1, max_length=16)


class SceneMetadataUpdate(HueRequest):
    name: str | None = Field(default=None, min_length=1, max_length=32)
    image: ImageResourceReference | None = None
    appdata: str | None = Field(default=None, min_length=1, max_length=16)


class ColorPaletteEntry(HueModel):
    color: ColorState
    dimming: DimmingState | None = None


class DimmingPaletteEntry(HueModel):
    dimming: DimmingState


class ColorTemperaturePaletteEntry(HueModel):
    color_temperature: ColorTemperatureState
    dimming: DimmingState | None = None


class EffectsPaletteEntry(HueModel):
    effect: str | None = None
    effects: EffectsState | None = None


class EffectsV2PaletteEntry(HueModel):
    effect: str
    parameters: EffectParameters | None = None


class ScenePalette(HueModel):
    color: list[ColorPaletteEntry] = Field(default_factory=list)
    dimming: list[DimmingState] = Field(default_factory=list, max_length=1)
    color_temperature: list[ColorTemperaturePaletteEntry] = Field(default_factory=list)
    effects: list[EffectAction] = Field(default_factory=list, max_length=3)
    effects_v2: list[EffectsV2PaletteEntry] = Field(default_factory=list)


class Scene(NamedResource):
    type: Literal[ResourceType.SCENE] = ResourceType.SCENE
    metadata: SceneMetadata
    group: ResourceReference
    actions: list[SceneActionTarget] = Field(default_factory=list)
    palette: ScenePalette = Field(default_factory=ScenePalette)
    speed: float = Field(default=0.5, ge=0, le=1)
    auto_dynamic: bool = False
    status: SceneStatus | None = None
    id_v1: str | None = None


class SceneRecall(HueRequest):
    action: SceneAction = SceneAction.ACTIVE
    duration: Milliseconds | None = Field(default=None, ge=0)
    dimming: DimmingState | None = None


class SceneUpdate(HueRequest):
    metadata: SceneMetadataUpdate | SceneMetadata | None = None
    actions: list[SceneActionTarget] | None = None
    palette: ScenePalette | None = None
    speed: float | None = Field(default=None, ge=0, le=1)
    auto_dynamic: bool | None = None
    recall: SceneRecall | None = None


class SceneCreate(HueRequest):
    metadata: SceneMetadata
    group: ResourceReference
    actions: list[SceneActionTarget]
    palette: ScenePalette | None = None
    speed: float | None = Field(default=None, ge=0, le=1)
    auto_dynamic: bool | None = None

    @model_validator(mode="after")
    def validate_group(self) -> Self:
        if self.group.rtype not in {ResourceType.ROOM, ResourceType.ZONE}:
            raise ValueError("A scene belongs to a room or zone")
        if any(action.target.rtype != ResourceType.LIGHT for action in self.actions):
            raise ValueError("Scene actions target lights")
        return self


class SceneRecallRequest(HueRequest):
    recall: SceneRecall = Field(default_factory=SceneRecall)


type Weekday = Literal[
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"
]


class SmartSceneTime(HueModel):
    hour: int = Field(ge=0, le=23)
    minute: int = Field(ge=0, le=59)
    second: int = Field(default=0, ge=0, le=59)


class SmartSceneStartTime(HueModel):
    kind: Literal["time", "sunset"]
    time: SmartSceneTime | None = None

    @model_validator(mode="after")
    def validate_time(self) -> Self:
        if (self.kind == "time") != (self.time is not None):
            raise ValueError("Include time exactly when kind is 'time'")
        return self


class SmartSceneTimeslot(HueModel):
    start_time: SmartSceneStartTime
    target: ResourceReference


class SmartSceneDay(HueModel):
    timeslots: list[SmartSceneTimeslot]
    recurrence: list[Weekday]


class SmartSceneActiveTimeslot(HueModel):
    timeslot_id: int | None = None
    weekday: Weekday | None = None


class SmartScene(HueResource):
    type: Literal[ResourceType.SMART_SCENE] = ResourceType.SMART_SCENE
    metadata: MetadataUpdate
    group: ResourceReference
    week_timeslots: list[SmartSceneDay] = Field(default_factory=list)
    transition_duration: Milliseconds | None = Field(default=None, ge=0)
    active_timeslot: SmartSceneActiveTimeslot | None = None
    state: str | None = None

    @property
    def name(self) -> str | None:
        return self.metadata.name if self.metadata else None


class SmartSceneRecall(HueRequest):
    action: Literal["activate", "deactivate"]


class SmartSceneUpdate(HueRequest):
    metadata: MetadataUpdate | None = None
    week_timeslots: list[SmartSceneDay] | None = None
    transition_duration: Milliseconds | None = Field(default=None, ge=0)
    recall: SmartSceneRecall | None = None


class SmartSceneCreate(HueRequest):
    metadata: MetadataUpdate
    group: ResourceReference
    week_timeslots: list[SmartSceneDay]
    transition_duration: Milliseconds | None = Field(default=None, ge=0)
    recall: SmartSceneRecall | None = None

    @model_validator(mode="after")
    def validate_creation(self) -> Self:
        if self.metadata.name is None:
            raise ValueError("A smart scene needs a name")
        if self.group.rtype not in {ResourceType.ROOM, ResourceType.ZONE}:
            raise ValueError("A smart scene belongs to a room or zone")
        return self


class SceneEvent(HueEvent):
    type: Literal[ResourceType.SCENE] = ResourceType.SCENE
    metadata: SceneMetadataUpdate | None = None
    group: ResourceReference | None = None
    actions: list[SceneActionTarget] | None = None
    palette: ScenePalette | None = None
    speed: float | None = Field(default=None, ge=0, le=1)
    auto_dynamic: bool | None = None
    status: SceneStatus | None = None


class SmartSceneEvent(HueEvent):
    type: Literal[ResourceType.SMART_SCENE] = ResourceType.SMART_SCENE
    metadata: MetadataUpdate | None = None
    group: ResourceReference | None = None
    week_timeslots: list[SmartSceneDay] | None = None
    transition_duration: Milliseconds | None = Field(default=None, ge=0)
    active_timeslot: SmartSceneActiveTimeslot | None = None
    state: str | None = None

    @property
    def name(self) -> str | None:
        return self.metadata.name if self.metadata else None
