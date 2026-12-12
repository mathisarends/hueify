# Development

Install the tools and the optional dependencies for the full test suite:

```bash
uv sync --locked --extra entertainment
```

The tests use simulated bridges and local sockets. You need no Hue hardware or keys.

## Run the checks

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked smelt check --fail-on warning
uv run --locked ty check hueify/client.py hueify/devices.py hueify/entertainment/area.py hueify/groups.py hueify/handles hueify/lights hueify/scenes.py hueify/sensors.py examples tests/handles tests/lights tests/test_client.py tests/test_devices.py tests/test_groups.py tests/test_scenes.py
uv run --locked --extra entertainment pytest
```

To run the staged checks before every commit, install the hook once with
`uv run --locked pre-commit install`.

## Smelt

[Smelt](../smelt.yml) checks architecture and test quality. It inherits the
[house policy](https://github.com/mathisarends/smelt/tree/v0.24.0/policies) from the
development dependencies; Hueify defines its layers, public imports and test layout itself.

| Task | Command |
| --- | --- |
| See where each rule comes from | `uv run --locked smelt config show --sources` |
| Install the matching agent skill and offline reference | `uv run --locked smelt skill install` |

To upgrade Smelt:

1. Change the `smelt-cli` pin and the `house-policy` Git tag together in `pyproject.toml`.
2. Update the schema URL in `smelt.yml`.
3. Run `uv lock` and `uv run --locked smelt skill install --force`.

## Releases

See [releasing Hueify](releasing.md).
