# Working on Hueify

Run `uv sync --locked --extra entertainment` to include the DTLS tests. Start
every command below with `uv run --locked`.

- If the Smelt skill is missing, run `smelt skill install`.
- Never edit `.smelt/style.yml`, the managed House Style. Put deviations in
  `smelt.yml` and Ruff settings in `.smelt/ruff.toml` or `pyproject.toml`.
- After upgrading `smelt-cli`, run `smelt style sync` and `smelt skill install`.
- Before editing Python, run `smelt context <path>... --guide`. Import other
  Hueify packages through their public exports and mirror the source path under `tests/`.
- While working, run `smelt check --changed --format concise` and the relevant
  tests. Add `--base origin/main` to review the branch.
- Before pushing, run `smelt style sync --check --active`, `ruff check`,
  `ruff format --check`, `smelt check`, `ty check` and `--extra entertainment pytest`.
- Record user-visible changes under Unreleased in the changelog, with migration
  instructions for incompatible ones.
