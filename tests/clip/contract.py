"""The endpoint inventory of an independent specification, and matching payloads."""

import json
from pathlib import Path
from uuid import UUID

RESOURCE_ID = UUID(int=1)
OWNER_ID = UUID(int=2)

_FIXTURE = Path(__file__).parent / "fixtures/clip_v2_contract.json"
RESOURCES = json.loads(_FIXTURE.read_text(encoding="utf-8"))["resources"]
KINDS = [resource["resource_type"] for resource in RESOURCES]


def kinds_with(method: str) -> list[str]:
    return [
        resource["resource_type"]
        for resource in RESOURCES
        if method in {*resource["collection_methods"], *resource["item_methods"]}
    ]


def resource_payload(kind: str) -> dict:
    """The smallest snapshot of this type, with a field from newer firmware."""
    payload = {
        "id": str(RESOURCE_ID),
        "type": kind,
        "owner": {"rid": str(OWNER_ID), "rtype": "device"},
        "new_firmware_field": {"kept": True},
    }
    if kind == "light":
        payload.update(metadata={"name": "Desk"}, on={"on": True})
    elif kind in {"room", "zone"}:
        payload.update(metadata={"name": "Office", "archetype": "office"})
    elif kind in {"scene", "smart_scene"}:
        payload.update(
            metadata={"name": "Focus"}, group={"rid": str(OWNER_ID), "rtype": "room"}
        )
    elif kind == "entertainment_configuration":
        payload.update(metadata={"name": "TV"})
    return payload
