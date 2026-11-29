# Releasing Hueify

## Configure Trusted Publishing

In the [GitHub environment settings](https://github.com/mathisarends/hueify/settings/environments),
configure `pypi` to allow deployments from tags matching `v*` only.

A maintainer of the existing `hueify` project adds a GitHub publisher under
[PyPI → hueify → Publishing](https://pypi.org/manage/project/hueify/settings/publishing/).
GitHub Actions uses OpenID Connect to obtain a short-lived credential for each
publish job.

| PyPI field | Value |
| --- | --- |
| Owner | `mathisarends` |
| Repository name | `hueify` |
| Workflow name | `release.yml` |
| Environment name | `pypi` |

## Prepare and publish a release

1. Open a release preparation PR that sets a new version in `pyproject.toml`,
   refreshes `uv.lock` with `uv lock`, and updates `CHANGELOG.md`. Choose a version
   newer than the latest [PyPI release](https://pypi.org/project/hueify/).
2. After merging, run **Actions → Release → Run workflow** on `main` to run CI,
   build the wheel and source archive, and inspect the verified artifacts.
   A manual run stops after saving the distributions and their checksums.
3. Publish a GitHub release with the matching `v<version>` tag on the final
   `main` commit. The workflow validates the source and version, runs CI, builds
   the distributions, and publishes them to PyPI with attestations. It then
   attaches the same files and `SHA256SUMS` to the GitHub release.
4. Confirm the workflow succeeded and the new version is listed on PyPI.

If only the GitHub asset upload fails, rerun the failed job to reuse the
published distributions. If PyPI accepted some files before an error, inspect
the release on PyPI and use the original workflow artifacts for any missing
files. PyPI rejects uploads that reuse a published filename.
