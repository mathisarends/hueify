# Working on Hueify

Use the development dependencies in the lockfile. Run `uv sync --locked --extra entertainment`
to include the DTLS tests.

- If the Smelt skill is missing, run `uv run --locked smelt skill install`.
  The generated copy in `.agents/skills/smelt/` stays local to this checkout.
- Inherit the shared rules from `pkg:house_policy/base.yml`. Keep the CLI,
  policy tag, schema and skill on the same release. Inspect inherited rules
  with `uv run --locked smelt config show --sources`.
- Before editing Python, run `uv run --locked smelt context <path>... --guide`.
  Import other Hueify packages through their public exports and mirror the
  source path under `tests/`.
- Run `uv run --locked smelt check --changed --fail-on warning --format concise`
  and the relevant tests. Use `--base origin/main` to review the branch.
  After changing policy, run `uv run --locked` with each of `ruff check .`,
  `ruff format --check .`, `smelt check --fail-on warning`, `ty check` and
  `--extra entertainment pytest`.
- Record user-visible changes under Unreleased in the changelog. Include
  migration instructions for incompatible changes.
