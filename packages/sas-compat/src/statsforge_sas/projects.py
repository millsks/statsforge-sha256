"""Personal and shared Pixi projects, for packages that aren't in the pack."""

import json
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

BASICS = ("ipykernel", "pandas", "pyarrow", "pyreadstat", "requests")
KERNEL = {"display_name": "Python (Pixi)", "language": "python", "name": "pixi-kernel-python3"}
NOTEBOOK = [
    (
        "markdown",
        "# {name}\n\nThis notebook runs in the project's own environment, described by `pixi.toml` in this folder.",
    ),
    ("code", "from statsforge_sas import lib, libraries\n\nlibraries()"),
    (
        "markdown",
        "## Add a package\n\nRun one of these in a cell, then restart the kernel:\n\n"
        "- `!pixi add polars` for a conda package\n- `!pixi add --pypi cowsay` for a PyPI package",
    ),
]


class ProjectError(Exception):
    """A project couldn't be made. The message says why."""


def _pixi(folder: Path, *arguments):
    # Whatever Pixi environment started this process must not be mistaken for the new project.
    environment = {name: value for name, value in os.environ.items() if not name.startswith(("PIXI_PROJECT", "CONDA_"))}
    done = subprocess.run(
        ["pixi", *arguments], cwd=folder, env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    if done.returncode:
        raise ProjectError(f"Pixi couldn't finish `pixi {' '.join(arguments)}`:\n{done.stdout.strip()}")


def _manifest(name: str, options: dict) -> str:
    system = {"Darwin": "osx", "Windows": "win"}.get(platform.system(), "linux")
    machine = {"arm64": "arm64" if system == "osx" else "aarch64", "aarch64": "aarch64"}.get(platform.machine(), "64")
    python = ".".join(platform.python_version_tuple()[:2])
    lines = ["[workspace]", f"name = {json.dumps(name)}", f"channels = {json.dumps(options['channels'])}"]
    lines += [f'platforms = ["{system}-{machine}"]', "", "[dependencies]", f'python = "{python}.*"']
    lines += [f'{package} = "*"' for package in BASICS]
    lines += ["", "[pypi-options]", f"index-url = {json.dumps(options['pypi_index'])}", "", "[pypi-dependencies]"]
    source = Path(__file__).parents[2]
    if (source / "pyproject.toml").exists():
        lines += ["# The installed copy, so it always matches the data gateway.", "[pypi-dependencies.statsforge-sas]"]
        lines += [f"path = {json.dumps(str(source))}", "editable = true"]
    return "\n".join(lines) + "\n"


def _notebook(name: str) -> str:
    cells = []
    for index, (kind, text) in enumerate(NOTEBOOK):
        cell = {"id": f"start-{index}", "cell_type": kind, "metadata": {}, "source": text.replace("{name}", name)}
        cells.append(cell | ({"execution_count": None, "outputs": []} if kind == "code" else {}))
    notebook = {"cells": cells, "metadata": {"kernelspec": KERNEL}, "nbformat": 4, "nbformat_minor": 5}
    return json.dumps(notebook, indent=1)


def new_project(name: str, packages=(), pypi=(), shared: bool = False) -> Path:
    """Make a Pixi project with its own packages, and a notebook that runs in it.

    >>> new_project("churn", packages=["polars"], pypi=["cowsay"])

    It goes in the `projects` folder of your home, or of your team's folder with `shared=True`.
    """
    options = json.loads(os.environ.get("STATSFORGE_PROJECTS", "null"))
    if not options:
        raise ProjectError("Your organization has turned off projects. Ask an administrator for a pack instead.")
    if not re.fullmatch(r"[a-z0-9]([a-z0-9_-]{0,62}[a-z0-9])?", name):
        raise ProjectError("Use lowercase letters, numbers and dashes in the name, such as churn-model.")
    if isinstance(packages, str) or isinstance(pypi, str):
        raise ProjectError('Give packages as a list, such as ["polars"].')
    if any(str(item).startswith("-") for item in (*packages, *pypi)):
        raise ProjectError("A package name can't start with a dash.")

    home = Path.home()
    folder = (home.parent / "team" if shared else home) / "projects" / name
    try:
        folder.parent.mkdir(parents=True, exist_ok=True)
        folder.mkdir()
    except FileExistsError:
        raise ProjectError(f"{folder} already exists. Open it, or choose another name.") from None
    except OSError as error:
        raise ProjectError(f"{folder} can't be created: {error.strerror}.") from None
    try:
        (folder / "pixi.toml").write_text(_manifest(name, options))
        (folder / "start.ipynb").write_text(_notebook(name))
        (folder / ".gitignore").write_text(".pixi\n")
        print("Installing. The first project can take a few minutes.")
        if packages:
            _pixi(folder, "add", "--no-install", *packages)
        if pypi:
            _pixi(folder, "add", "--no-install", "--pypi", *pypi)
        _pixi(folder, "install")
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    print(f"Ready. Open {folder.relative_to(home.parent) / 'start.ipynb'}")
    return folder
