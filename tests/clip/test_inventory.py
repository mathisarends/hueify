import pytest

from hueify import Hue
from hueify.clip import models as m
from tests.clip.contract import KINDS, RESOURCE_ID, resource_payload


@pytest.mark.asyncio
async def test_the_inventory_types_every_resource_it_knows(hue: Hue, wire) -> None:
    wire.send(*(resource_payload(kind) for kind in [*KINDS, "future_sensor"]))

    result = await hue.clip.resources.list()

    *known, future = result.data
    assert wire.paths == [""]
    assert [resource.type for resource in known] == KINDS
    assert m.HueResource not in {type(resource) for resource in known}
    assert type(future) is m.HueResource
    assert future.model_extra is not None
    assert future.model_extra["new_firmware_field"] == {"kept": True}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kind", "model"), [("motion", m.Motion), ("future_sensor", m.HueResource)]
)
async def test_a_reference_leads_to_its_resource(
    hue: Hue, wire, kind: str, model: type[m.HueResource]
) -> None:
    wire.send(resource_payload(kind), error="warning")
    reference = m.ResourceReference.model_validate({"rid": RESOURCE_ID, "rtype": kind})

    result = await hue.clip.resources.get(reference)

    assert wire.paths == [f"{kind}/{RESOURCE_ID}"]
    assert type(result.data[0]) is model
    assert result.errors[0].description == "warning"
