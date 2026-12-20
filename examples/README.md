# Examples

One file per use case. Each script runs standalone after you configure your
[bridge credentials](../README.md#get-started). Adjust the resource names in the body
of each script to match your Hue app.

| File | Use case |
| --- | --- |
| [basic_usage.py](basic_usage.py) | List lights, find one by name, switch it on |
| [lights_control.py](lights_control.py) | Absolute settings, relative steps and fades |
| [rooms_and_zones.py](rooms_and_zones.py) | Control whole rooms and zones, list their lights and scenes |
| [scenes.py](scenes.py) | Find and play scenes, dimmed or as a dynamic palette |
| [colors.py](colors.py) | Hex, color names, RGB channels, CIE xy and kelvin |
| [transitions.py](transitions.py) | Fade changes over time instead of jumping to them |
| [toggle_lights.py](toggle_lights.py) | Flip whatever state a light is in right now |
| [find_resources.py](find_resources.py) | Exact names, IDs, ambiguous and missing resources |
| [live_state.py](live_state.py) | Read a light and follow its changes without a gap |
| [server_sent_events.py](server_sent_events.py) | Run several consumers, observe the connection and start a light show with a button |
| [raw_api.py](raw_api.py) | Combine a typed CLIP v2 write with a raw JSON read |
| [resource_inventory.py](resource_inventory.py) | Discover all resource types and resolve owner references |
| [sensors_and_devices.py](sensors_and_devices.py) | Read devices, batteries, temperature and lux; listen to motion events |
| [entertainment_stream.py](entertainment_stream.py) | Stream frames to an entertainment area over UDP |

```bash
uv run examples/basic_usage.py
```
