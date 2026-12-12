"""Light state, updates, effects and events."""

from enum import StrEnum
from typing import Literal

from pydantic import Field, field_validator

from hueify.clip.models.base import (
    HueModel,
    HueRequest,
    IdentifyAction,
    Milliseconds,
    NamedMetadata,
    NamedResource,
    OwnedEvent,
    ResourceReference,
    ResourceType,
)


class OnState(HueModel):
    on: bool


class DimmingState(HueModel):
    brightness: float = Field(ge=0, le=100)
    min_dim_level: float | None = Field(default=None, ge=0, le=100)


class DimmingEventState(HueModel):
    brightness: float | None = Field(default=None, ge=0, le=100)
    min_dim_level: float | None = Field(default=None, ge=0, le=100)


class DimmingDeltaAction(StrEnum):
    UP = "up"
    DOWN = "down"
    STOP = "stop"


class DimmingDelta(HueModel):
    action: DimmingDeltaAction
    brightness_delta: float | None = Field(default=None, ge=0, le=100)


class ColorTemperatureSchema(HueModel):
    mirek_minimum: int = Field(ge=50, le=1000)
    mirek_maximum: int = Field(ge=50, le=1000)


class ColorTemperatureState(HueModel):
    mirek: int | None = Field(default=None, ge=50, le=1000)
    mirek_valid: bool | None = None
    mirek_schema: ColorTemperatureSchema | None = None


class ColorTemperatureDelta(HueModel):
    action: DimmingDeltaAction
    mirek_delta: int | None = Field(default=None, ge=0, le=347)


class ColorXY(HueModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


class ColorGamut(HueModel):
    red: ColorXY | None = None
    green: ColorXY | None = None
    blue: ColorXY | None = None


class GamutType(StrEnum):
    A = "A"
    B = "B"
    C = "C"
    OTHER = "other"


class ColorState(HueModel):
    xy: ColorXY | None = None
    gamut: ColorGamut | None = None
    gamut_type: GamutType | None = None


class GradientPoint(HueModel):
    color: ColorState


class GradientState(HueModel):
    points: list[GradientPoint] = Field(default_factory=list)
    mode: str | None = None
    points_capable: int | None = None
    mode_values: list[str] | None = None
    pixel_count: int | None = None


class GradientUpdate(HueRequest):
    points: list[GradientPoint] | None = Field(default=None, min_length=2, max_length=5)
    mode: str | None = None


class GradientEventState(HueModel):
    points: list[GradientPoint] | None = None
    mode: str | None = None
    points_capable: int | None = None
    mode_values: list[str] | None = None
    pixel_count: int | None = None


class EffectsState(HueModel):
    effect: str | None = None
    status: str | None = None
    status_values: list[str] | None = None
    effect_values: list[str] | None = None


class EffectParameters(HueModel):
    color: ColorState | None = None
    color_temperature: ColorTemperatureState | None = None
    speed: float | None = Field(default=None, ge=0, le=1)


class EffectAction(HueModel):
    effect: str
    parameters: EffectParameters | None = None


class EffectActionState(HueModel):
    """An action reported by the bridge, which may contain only capabilities."""

    effect: str | None = None
    effect_values: list[str] | None = None
    parameters: EffectParameters | None = None


class EffectStatus(EffectActionState):
    """The current effect state reported by the bridge."""


class EffectsV2State(HueModel):
    action: EffectActionState | None = None
    status: EffectStatus | None = None

    @field_validator("action", mode="before")
    @classmethod
    def _read_action(cls, action: object) -> object:
        if isinstance(action, EffectAction):
            return action.model_dump(exclude_unset=True)
        return action


class EffectsV2Update(HueRequest):
    action: EffectAction


type PowerupPreset = Literal["safety", "powerfail", "last_on_state", "custom"]


class PowerupState(HueModel):
    preset: PowerupPreset
    configured: bool | None = None
    on: HueModel | None = None
    dimming: HueModel | None = None
    color: HueModel | None = None


class PowerupEventState(HueModel):
    preset: PowerupPreset | None = None
    configured: bool | None = None
    on: HueModel | None = None
    dimming: HueModel | None = None
    color: HueModel | None = None


class TimedEffectsState(HueModel):
    effect: str | None = None
    duration: Milliseconds | None = Field(default=None, ge=0, le=21600000)
    status: str | None = None
    status_values: list[str] | None = None
    effect_values: list[str] | None = None


class DynamicsState(HueModel):
    status: str | None = None
    status_values: list[str] | None = None
    speed: float | None = Field(default=None, ge=0, le=1)
    speed_valid: bool | None = None
    duration: Milliseconds | None = Field(default=None, ge=0)


class AlertState(HueModel):
    action: str | None = None
    action_values: list[str] | None = None


type SignalName = Literal["no_signal", "on_off", "on_off_color", "alternating"]


class SignalingState(HueModel):
    signal: str | None = None
    duration: Milliseconds | None = Field(default=None, ge=0, le=65534000)
    color: list[ColorState] | None = Field(default=None, min_length=1, max_length=2)
    colors: list[ColorState | ColorXY] | None = None
    status: str | None = None
    signal_values: list[str] | None = None
    estimated_end: int | None = None


class SignalingUpdate(HueRequest):
    signal: SignalName
    duration: Milliseconds | None = Field(default=None, ge=0, le=65534000)
    color: list[ColorState] | None = Field(default=None, min_length=1, max_length=2)


class LightArchetype(StrEnum):
    UNKNOWN_ARCHETYPE = "unknown_archetype"
    CLASSIC_BULB = "classic_bulb"
    SULTAN_BULB = "sultan_bulb"
    FLOOD_BULB = "flood_bulb"
    SPOT_BULB = "spot_bulb"
    CANDLE_BULB = "candle_bulb"
    LUSTER_BULB = "luster_bulb"
    PENDANT_ROUND = "pendant_round"
    PENDANT_LONG = "pendant_long"
    CEILING_ROUND = "ceiling_round"
    CEILING_SQUARE = "ceiling_square"
    FLOOR_SHADE = "floor_shade"
    FLOOR_LANTERN = "floor_lantern"
    TABLE_SHADE = "table_shade"
    RECESSED_CEILING = "recessed_ceiling"
    RECESSED_FLOOR = "recessed_floor"
    SINGLE_SPOT = "single_spot"
    DOUBLE_SPOT = "double_spot"
    TABLE_WASH = "table_wash"
    WALL_LANTERN = "wall_lantern"
    WALL_SHADE = "wall_shade"
    FLEXIBLE_LAMP = "flexible_lamp"
    GROUND_SPOT = "ground_spot"
    WALL_SPOT = "wall_spot"
    PLUG = "plug"
    HUE_GO = "hue_go"
    HUE_LIGHTSTRIP = "hue_lightstrip"
    HUE_IRIS = "hue_iris"
    HUE_BLOOM = "hue_bloom"
    BOLLARD = "bollard"
    WALL_WASHER = "wall_washer"
    HUE_PLAY = "hue_play"
    VINTAGE_BULB = "vintage_bulb"
    VINTAGE_CANDLE_BULB = "vintage_candle_bulb"
    ELLIPSE_BULB = "ellipse_bulb"
    TRIANGLE_BULB = "triangle_bulb"
    SMALL_GLOBE_BULB = "small_globe_bulb"
    LARGE_GLOBE_BULB = "large_globe_bulb"
    EDISON_BULB = "edison_bulb"
    CHRISTMAS_TREE = "christmas_tree"
    STRING_LIGHT = "string_light"
    HUE_CENTRIS = "hue_centris"
    HUE_LIGHTSTRIP_TV = "hue_lightstrip_tv"
    HUE_LIGHTSTRIP_PC = "hue_lightstrip_pc"
    HUE_TUBE = "hue_tube"
    HUE_SIGNE = "hue_signe"
    PENDANT_SPOT = "pendant_spot"
    CEILING_HORIZONTAL = "ceiling_horizontal"
    CEILING_TUBE = "ceiling_tube"
    UP_AND_DOWN = "up_and_down"
    UP_AND_DOWN_UP = "up_and_down_up"
    UP_AND_DOWN_DOWN = "up_and_down_down"
    HUE_FLOODLIGHT_CAMERA = "hue_floodlight_camera"
    TWILIGHT = "twilight"
    TWILIGHT_FRONT = "twilight_front"
    TWILIGHT_BACK = "twilight_back"
    HUE_PLAY_WALLWASHER = "hue_play_wallwasher"
    HUE_OMNIGLOW = "hue_omniglow"
    HUE_NEON = "hue_neon"
    STRING_GLOBE = "string_globe"
    STRING_PERMANENT = "string_permanent"


class LightMetadata(NamedMetadata):
    archetype: LightArchetype | str | None = None
    function: str | None = None
    fixed_mired: int | None = None


class LightMetadataUpdate(HueRequest):
    name: str | None = None
    archetype: LightArchetype | str | None = None
    function: str | None = None


class LightStateMixin:
    """Flattened accessors for resources whose state lives in optional sub-models.

    Mixed into pydantic models alongside BaseModel; declares no fields of its
    own, so it never conflicts with the fields it reads off ``self``.
    """

    on: OnState | None
    dimming: DimmingState | DimmingEventState | None
    color_temperature: ColorTemperatureState | None
    color: ColorState | None

    @property
    def is_on(self) -> bool | None:
        return self.on.on if self.on else None

    @property
    def brightness(self) -> float | None:
        return self.dimming.brightness if self.dimming else None

    @property
    def mirek(self) -> int | None:
        return self.color_temperature.mirek if self.color_temperature else None

    @property
    def xy(self) -> ColorXY | None:
        return self.color.xy if self.color else None


class Light(NamedResource, LightStateMixin):
    type: Literal[ResourceType.LIGHT] = ResourceType.LIGHT
    id_v1: str | None = None
    owner: ResourceReference
    metadata: LightMetadata
    on: OnState
    dimming: DimmingState | None = None
    color_temperature: ColorTemperatureState | None = None
    color: ColorState | None = None
    gradient: GradientState | None = None
    effects: EffectsState | None = None
    effects_v2: EffectsV2State | None = None
    timed_effects: TimedEffectsState | None = None
    dynamics: DynamicsState | None = None
    alert: AlertState | None = None
    signaling: SignalingState | None = None
    powerup: PowerupState | None = None
    identify: HueModel | None = None
    service_id: int | None = None
    mode: str | None = None


class LightUpdate(HueRequest, LightStateMixin):
    metadata: LightMetadataUpdate | None = None
    identify: IdentifyAction | None = None
    on: OnState | None = None
    dimming: DimmingState | None = None
    dimming_delta: DimmingDelta | None = None
    color_temperature: ColorTemperatureState | None = None
    color_temperature_delta: ColorTemperatureDelta | None = None
    color: ColorState | None = None
    gradient: GradientUpdate | None = None
    effects: EffectsState | None = None
    effects_v2: EffectsV2Update | None = None
    timed_effects: TimedEffectsState | None = None
    dynamics: DynamicsState | None = None
    alert: AlertState | None = None
    signaling: SignalingUpdate | None = None
    powerup: PowerupState | None = None
    mode: str | None = None


class LightEvent(OwnedEvent, LightStateMixin):
    type: Literal[ResourceType.LIGHT] = ResourceType.LIGHT
    metadata: LightMetadataUpdate | None = None
    on: OnState | None = None
    dimming: DimmingEventState | None = None
    dimming_delta: DimmingDelta | None = None
    color_temperature: ColorTemperatureState | None = None
    color_temperature_delta: ColorTemperatureDelta | None = None
    color: ColorState | None = None
    gradient: GradientEventState | None = None
    effects: EffectsState | None = None
    effects_v2: EffectsV2State | None = None
    timed_effects: TimedEffectsState | None = None
    dynamics: DynamicsState | None = None
    alert: AlertState | None = None
    signaling: SignalingState | None = None
    powerup: PowerupEventState | None = None
    identify: HueModel | None = None
    service_id: int | None = None
    mode: str | None = None
