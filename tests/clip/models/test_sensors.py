from uuid import UUID

import pytest

from hueify.clip import models as m

RESOURCE_ID = UUID(int=1)


def test_sensor_reports_prefer_current_reports_and_ignore_invalid_legacy_values() -> (
    None
):
    motion = m.Motion(
        id=RESOURCE_ID,
        motion=m.MotionState(
            motion=False,
            motion_valid=False,
            motion_report=m.MotionReport(motion=True, changed="2026-10-04T12:00:00Z"),
        ),
    )
    assert motion.detected is True
    assert m.MotionState(motion=True, motion_valid=False).detected is None
    temperature = m.Temperature(
        id=RESOURCE_ID,
        temperature=m.TemperatureState(
            temperature=0,
            temperature_valid=False,
            temperature_report=m.TemperatureReport(temperature=23.5),
        ),
    )
    assert temperature.celsius == 23.5
    assert (
        m.Temperature(
            id=RESOURCE_ID,
            temperature=m.TemperatureState(temperature=0, temperature_valid=False),
        ).celsius
        is None
    )
    light = m.LightLevel(
        id=RESOURCE_ID,
        light=m.LightLevelState(
            light_level=1,
            light_level_valid=False,
            light_level_report=m.LightLevelReport(light_level=20001),
        ),
    )
    assert light.lux == pytest.approx(100)
    assert m.LightLevelState(light_level=1, light_level_valid=False).lux is None


@pytest.mark.parametrize(
    "event, field, expected",
    [
        (m.MotionEvent(id=RESOURCE_ID, motion={"motion": True}), "detected", True),
        (
            m.TemperatureEvent(id=RESOURCE_ID, temperature={"temperature": 21.5}),
            "celsius",
            21.5,
        ),
        (m.LightLevelEvent(id=RESOURCE_ID, light={"light_level": 20001}), "lux", 100),
    ],
)
def test_partial_sensor_events_keep_the_snapshot_accessors(
    event: m.HueEvent, field: str, expected: float | bool
) -> None:
    assert getattr(event, field) == pytest.approx(expected)
