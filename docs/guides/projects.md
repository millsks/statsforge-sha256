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

## For administrators

Set where new projects get packages in `statsforge.toml`:

```toml
[projects]
channels = ["https://conda.example.com/conda-forge"]
pypi_index = "https://pypi.example.com/simple"
```

The defaults are conda-forge and PyPI. PyPI access is needed even for projects with only conda packages, because installing the Statsforge library downloads its build tool.

| To | Set |
| --- | --- |
| Turn projects off everywhere | `enabled = false` in `[projects]` |
| Turn projects off for one organization | `projects = false` in that organization |

Know the limits:

- **These settings don't block other sources.** People can edit their own project files. Only network rules can stop that, and [issue 34](https://github.com/millsks/statsforge/issues/34) tracks them. Turning projects off hides the kernel and stops `new_project`, but someone determined can still run Pixi.
- **Channels that need a sign-in aren't supported yet.** Addresses can't contain a password or token, because everyone can read them.
- **Not tried on a cluster.** Projects hold tens of thousands of small files, which may be slow on network storage.
- **Python 3.14 or later is required**, because the Statsforge library needs it.
