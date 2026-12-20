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
[house policy](https://github.com/mathisarends/smelt/tree/v0.30.0/policies) from the
development dependencies; Hueify defines its layers, public imports and test layout itself.
The import policy keeps `cryptography` behind the DTLS adapter and out of the
startup imports of `hueify` and `hueify.onboarding`.

Python files carry no comments and no module docstrings. Only Protocols and abstract
methods keep docstrings. Say the rest in names, types and tests, and document
user-facing behavior in the [guides](guides). Tool directives such as `# ty: ignore[...]`
stay. Record a deliberate exception to a rule as an `ignore` entry with a reason in
`smelt.yml`. Every active Smelt rule fails the checks; none is advisory.

Functions and models name their fields; JSON whose keys the bridge decides is
`dict[str, JsonValue]`. Tests wait for an event or a frame, or replace the clock. They
neither sleep for a fixed time nor assert how long something took. A loop that yields until
a state changes runs inside `asyncio.timeout`. Name test cases made of lists or dictionaries
with `pytest.param(..., id=...)`.

Put new constants with a literal value at the top of the module, below the imports and the
logger. The module logger is called `logger`.

When a numeric factor appears in three calculations across multiple functions in a
module, check whether they share a conversion. If so, name the factor or extract the
conversion. Give a lookup table with three or more entries a name when its result
feeds a larger expression. When a function ends by choosing between two calls, use
`if` and `else`. Guard clauses can still return early.

| Task | Command |
| --- | --- |
| See where each rule comes from | `uv run --locked smelt config show --sources` |
| Read what a rule expects and how Hueify sets it | `uv run --locked smelt explain <rule>` |
| Find rules that apply here but are off | `uv run --locked smelt rules --unconfigured` |
| Inspect unresolved dynamic imports | `uv run --locked smelt check --show-coverage --format json` |
| Install the matching agent skill | `uv run --locked smelt skill install` |

To upgrade Smelt:

1. Change the `smelt-cli` pin and the `house-policy` Git tag together in `pyproject.toml`.
2. Run `uv lock` and `uv sync --locked --extra entertainment`. CI and the staged hook use the lockfile.
3. Follow the [Smelt upgrade guide](https://github.com/mathisarends/smelt/blob/v0.30.0/docs/upgrading.md)
   for configuration, suppression and schema changes required by the target release,
   and raise the schema URL at the top of `smelt.yml`.
4. Compare the options of the house policy with the `rules` in `smelt.yml`. A local entry
   replaces the inherited one, so a bare severity drops its options. Then try the rules from
   `smelt rules --unconfigured` with `smelt check --select <rule> --show-hints`.
5. Run `uv run --locked smelt skill install --force` and the full checks above.

## Releases

See [releasing Hueify](releasing.md).
