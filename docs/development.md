# Development

Use uv 0.13.6 or later; update an older one with `uv self update`.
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
uv run --locked ty check
uv run --locked --extra entertainment pytest
```

To run the staged checks before every commit, install the hook once with
`uv run --locked pre-commit install`.

## Smelt

[Smelt](../smelt.yml) checks architecture, source conventions and test quality. It inherits the
[house policy](https://github.com/mathisarends/smelt/tree/v0.26.0/policies) from the
development dependencies; Hueify defines its layers, public imports and test layout itself.
The import policy keeps `cryptography` behind the DTLS adapter and out of the
startup imports of `hueify` and `hueify.onboarding`.

Python files carry no comments and no module docstrings. Only Protocols and abstract
methods keep docstrings. Say the rest in names, types and tests, and document
user-facing behavior in the [guides](guides). Tool directives such as `# ty: ignore[...]`
stay. Record a deliberate exception to a rule as an `ignore` entry with a reason in
`smelt.yml`. Every active Smelt rule fails the checks; none is advisory.

| Task | Command |
| --- | --- |
| See where each rule comes from | `uv run --locked smelt config show --sources` |
| Inspect unresolved dynamic imports | `uv run --locked smelt check --show-coverage --format json` |
| Install the matching agent skill and offline reference | `uv run --locked smelt skill install` |

To upgrade Smelt:

1. Change the `smelt-cli` pin and the `house-policy` Git tag together in `pyproject.toml`.
2. Run `uv lock` and `uv sync --locked --extra entertainment`. CI and the staged hook use the lockfile.
3. Follow the [Smelt upgrade guide](https://github.com/mathisarends/smelt/blob/v0.26.0/docs/upgrading.md)
   for configuration, suppression and schema changes required by the target release,
   and raise the schema URL at the top of `smelt.yml`.
4. Run `uv run --locked smelt skill install --force` and the full checks above.

## Releases

See [releasing Hueify](releasing.md).
