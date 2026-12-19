from uuid import UUID

import pytest
from pydantic import ValidationError

from hueify.clip import models as m


def test_a_behavior_configuration_takes_ids_and_types_from_the_models() -> None:
    room = m.ResourceReference(rid=UUID(int=5), rtype=m.ResourceType.ROOM)

    request = m.BehaviorInstanceUpdate.model_validate(
        {
            "configuration": {
                "where": [{"group": {"rid": room.rid, "rtype": room.rtype}}],
                "when": room,
            }
        }
    )

    written = {"rid": str(UUID(int=5)), "rtype": "room"}
    assert request.configuration == {"where": [{"group": written}], "when": written}


def test_a_behavior_configuration_without_a_json_form_is_refused() -> None:
    with pytest.raises(ValidationError, match="configuration"):
        m.BehaviorInstanceUpdate.model_validate({"configuration": {"run": object()}})
