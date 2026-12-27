# Working on Hueify

Use the development dependencies in the lockfile. Run `uv sync --locked --extra entertainment`
to include the DTLS tests.

- If the Smelt skill is missing, run `uv run --locked smelt skill install`.
  The generated copy in `.agents/skills/smelt/` stays local to this checkout.
- `.smelt/base.yml` is a managed copy of the Smelt Policy. Never edit it. Put
  deviations in `smelt.yml`. Hueify's Ruff settings are in `.smelt/ruff.toml`
  and `pyproject.toml`.
  After upgrading `smelt-cli`, run `uv run --locked smelt policy sync` and
  `uv run --locked smelt skill install`. Find redundant settings with
  `uv run --locked smelt policy show`.
- Before editing Python, run `uv run --locked smelt context <path>... --guide`.
  Import other Hueify packages through their public exports and mirror the
  source path under `tests/`.
- Run `uv run --locked smelt check --changed --format concise` and the relevant
  tests. Use `--base origin/main` to review the branch. Before pushing, run
  `uv run --locked` with each of `smelt policy check --active`, `ruff check`,
  `ruff format --check`, `smelt check`, `ty check` and
  `--extra entertainment pytest`.
- Record user-visible changes under Unreleased in the changelog. Include
  migration instructions for incompatible changes.
