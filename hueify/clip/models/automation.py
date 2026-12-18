from typing import Any, Literal
from uuid import UUID

from pydantic import (
    AliasChoices,
    AliasPath,
    ConfigDict,
    Field,
    JsonValue,
    TypeAdapter,
    field_validator,
)

from hueify.clip.models.base import (
    EnabledRequest,
    HueEvent,
    HueRequest,
    HueResource,
    MetadataUpdate,
    NamedServiceMixin,
    ResourceReference,
    ResourceType,
)

_JSON_SERIALIZER = TypeAdapter(Any)


class BehaviorScript(HueResource, NamedServiceMixin):
    type: Literal[ResourceType.BEHAVIOR_SCRIPT] = ResourceType.BEHAVIOR_SCRIPT
    description: str | None = None
    configuration_schema: dict[str, JsonValue] | None = None
    trigger_schema: dict[str, JsonValue] | None = None
    state_schema: dict[str, JsonValue] | None = None
    version: str | None = None
    metadata: MetadataUpdate | None = None


class BehaviorDependee(ResourceReference):
    model_config = ConfigDict(from_attributes=True)

    rid: UUID = Field(validation_alias=AliasChoices("rid", AliasPath("target", "rid")))
    rtype: ResourceType = Field(
        validation_alias=AliasChoices("rtype", AliasPath("target", "rtype"))
    )
    target: ResourceReference | None = None
    level: str | None = None


class BehaviorInstance(HueResource, NamedServiceMixin):
    type: Literal[ResourceType.BEHAVIOR_INSTANCE] = ResourceType.BEHAVIOR_INSTANCE
    script_id: UUID | None = None
    enabled: bool | None = None
    state: dict[str, JsonValue] | None = None
    configuration: dict[str, JsonValue] | None = None
    dependees: list[BehaviorDependee] = Field(default_factory=list)
    status: str | None = None
    last_error: str | None = None
    metadata: MetadataUpdate | None = None


class BehaviorInstanceUpdate(EnabledRequest):
    configuration: dict[str, JsonValue] | None = None
    metadata: MetadataUpdate | None = None

    @field_validator("configuration", mode="before")
    @classmethod
    def _write_ids_as_json(cls, configuration: object) -> object:
        return _JSON_SERIALIZER.dump_python(configuration, mode="json")


class GeofenceClient(HueResource):
    type: Literal[ResourceType.GEOFENCE_CLIENT] = ResourceType.GEOFENCE_CLIENT
    name: str | None = None
    is_at_home: bool | None = None


class GeofenceClientUpdate(HueRequest):
    name: str | None = None
    is_at_home: bool | None = None


class Geolocation(HueResource):
    type: Literal[ResourceType.GEOLOCATION] = ResourceType.GEOLOCATION
    is_configured: bool | None = None


class BehaviorScriptEvent(HueEvent, NamedServiceMixin):
    type: Literal[ResourceType.BEHAVIOR_SCRIPT] = ResourceType.BEHAVIOR_SCRIPT
    description: str | None = None
    configuration_schema: dict[str, JsonValue] | None = None
    trigger_schema: dict[str, JsonValue] | None = None
    state_schema: dict[str, JsonValue] | None = None
    version: str | None = None
    metadata: MetadataUpdate | None = None


class BehaviorInstanceEvent(HueEvent, NamedServiceMixin):
    type: Literal[ResourceType.BEHAVIOR_INSTANCE] = ResourceType.BEHAVIOR_INSTANCE
    script_id: UUID | None = None
    enabled: bool | None = None
    state: dict[str, JsonValue] | None = None
    configuration: dict[str, JsonValue] | None = None
    dependees: list[BehaviorDependee] | None = None
    status: str | None = None
    last_error: str | None = None
    metadata: MetadataUpdate | None = None


class GeofenceClientEvent(HueEvent):
    type: Literal[ResourceType.GEOFENCE_CLIENT] = ResourceType.GEOFENCE_CLIENT
    name: str | None = None
    is_at_home: bool | None = None


class GeolocationEvent(HueEvent):
    type: Literal[ResourceType.GEOLOCATION] = ResourceType.GEOLOCATION
    is_configured: bool | None = None
