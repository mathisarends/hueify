from uuid import UUID

import pytest

from hueify import Hue


@pytest.mark.asyncio
async def test_device_controls(hue: Hue, wire) -> None:
    wire.send({"id": str(UUID(int=2)), "type": "device", "metadata": {"name": "Desk"}})
    device = await hue.devices.by_name("Desk")
    wire.send()
    await device.rename("Workbench")
    wire.send()
    await device.identify()

    assert wire.paths == ["device", f"device/{device.id}", f"device/{device.id}"]
    assert wire.written == [
        {"metadata": {"name": "Workbench"}},
        {"identify": {"action": "identify"}},
    ]
