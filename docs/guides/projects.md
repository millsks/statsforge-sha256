# Projects

A project is a folder with its own packages. Use one when you need something that isn't in your pack. The pack itself never changes.

## Make a project

In any notebook:

```python
from statsforge_sas import new_project

new_project("churn", packages=["polars"], pypi=["cowsay"])
```

`packages` come from conda channels and `pypi` from a Python package index. Both are optional. The first project takes a few minutes, because everything has to download.

This makes `home/projects/churn`. Open `start.ipynb` there. It uses the **Python (Pixi)** kernel, which runs in the project instead of the pack.

| File | Purpose |
| --- | --- |
| `pixi.toml` | The packages you asked for |
| `pixi.lock` | The exact versions installed |
| `start.ipynb` | A first notebook |
| `.pixi` | The installed packages. You can delete it, and Pixi installs it again. |

`lib()` works as usual, with the same access as the rest of your session.

## Add a package later

Run one of these in a cell of a project notebook, then restart the kernel:

```
!pixi add polars
!pixi add --pypi cowsay
```

Any notebook you make inside the folder can use the same kernel.

## Share a project

```python
new_project("churn", shared=True)
```

This puts it in `team/projects`, for everyone in the team. Readers can't change the team folder, so they need to copy a project to their home folder first.

To recreate a project somewhere else, copy the folder without `.pixi`. The lock file gives everyone the same versions.

## When to ask for a pack

Ask an administrator for a [pack](packs.md) when many people need the same packages. A project takes about 800 MB, because each one has its own Python and pandas.

## Use another package source

Your team may have sources beyond the usual ones. To see them:

```python
from statsforge_sas import package_sources, save_token

package_sources()
```

If the `token` column says `needed`, get a token from that repository, then save it once. You type it into a prompt, so it doesn't end up in the notebook:

```python
save_token("licensed", username="ana")
```

Leave out `username` if the repository uses only a token. `remove_token("licensed")` forgets it.

Then name the source when you make a project:

```python
new_project("churn", packages=["special-solver"], sources=["licensed"])
```

To add a source to a project you already have, copy its address from `package_sources()` into `channels` in `pixi.toml`, or into `extra-index-urls` for a Python index.

## For administrators

[Package sources](package-sources.md) covers private channels, passwords and which teams can use them.

| To | Set |
| --- | --- |
| Turn projects off everywhere | `enabled = false` in `[projects]` |
| Turn projects off for one organization | `projects = false` in that organization |

Know the limits:

- **Settings alone don't block other sources.** People can edit their own project files. Only network rules can stop that, and [issue 34](https://github.com/millsks/statsforge/issues/34) tracks them. Turning projects off hides the kernel and stops `new_project`, but someone determined can still run Pixi.
- **Pixi shows only an error number** when a source refuses a request. 403 usually means a missing or expired token, and 404 a source your team can't use.
- **Not tried on a cluster.** Projects hold tens of thousands of small files, which may be slow on network storage.
- **Python 3.14 or later is required**, because the Statsforge library needs it.
