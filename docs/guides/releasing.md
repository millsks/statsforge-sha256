# Releasing

Pushing a version tag publishes the `statsforge` package to PyPI. For now it holds the SAS program scanner. The rest of the platform isn't published.

## Set up once

Someone with a PyPI account and admin access to the repository does this.

1. On GitHub, open **Settings**, then **Environments**, and create one called `pypi`. Add yourself as a required reviewer, so nothing is published until you approve it. Under deployment branches and tags, allow only tags that match `v*`.
2. On PyPI, open [Publishing](https://pypi.org/manage/account/publishing/) and add a pending publisher for GitHub:

   | Field | Value |
   | --- | --- |
   | PyPI project name | `statsforge` |
   | Owner | `millsks` |
   | Repository name | `statsforge` |
   | Workflow name | `release.yml` |
   | Environment name | `pypi` |

GitHub proves to PyPI which workflow is asking, so there is no password or token to store. A pending publisher doesn't hold the name. The first release does.

## Release a version

1. Set `version` in `packages/cli/pyproject.toml`, and add the date to its entry in `CHANGELOG.md`.
2. Run `pixi run -e release package`. It builds the package, installs it in an empty environment and scans the examples.
3. Merge that in a pull request.
4. Tag the merged commit and push the tag:

   ```
   git switch main && git pull
   git tag v0.1.0
   git push origin v0.1.0
   ```

5. On GitHub, open the Release run and approve it.

The workflow stops if the tag, the version and the changelog don't match. **PyPI never lets a version be replaced.** If one is wrong, yank it there and release the next number.

## conda-forge

The first version needs a recipe in [staged-recipes](https://conda-forge.org/docs/maintainer/adding_pkgs), which downloads the source file from PyPI. After that, conda-forge's bot opens a pull request for each new version.
