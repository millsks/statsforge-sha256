"""Create, build and enable packs by editing the project's own files."""

import re
import subprocess
import tomllib
from pathlib import Path

import tomlkit

NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
RESERVED = {"default", "app", "hub", "gateway", "windows", "postgres17", "session", "dev", "py314", "py315"}


class ProjectError(Exception):
    pass


def find_root(start: Path | None = None) -> Path:
    start = (start or Path.cwd()).resolve()
    for folder in (start, *start.parents):
        if (folder / "pixi.toml").exists() and (folder / "statsforge.toml").exists():
            return folder
    raise ProjectError("Run this inside a Statsforge project (a folder with pixi.toml and statsforge.toml).")


def new_pack(root: Path, name: str, dependencies: list[str]) -> Path:
    if not NAME.fullmatch(name) or len(name) > 40:
        raise ProjectError("Use lowercase letters, numbers and single hyphens, up to 40 characters.")
    manifest = tomlkit.parse((root / "pixi.toml").read_text())
    folder = root / "packs" / name
    if name in RESERVED or folder.exists() or name in manifest["environments"] or name in manifest["feature"]:
        raise ProjectError(f"{name!r} is already in use.")

    wanted = tomlkit.table()
    for spec in dependencies:
        package, separator, version = spec.partition("=")
        wanted[package.strip()] = version.strip() if separator else "*"
    manifest["feature"][name] = {"dependencies": wanted}
    environment = tomlkit.inline_table()
    environment["features"] = ["py314", "session", name]
    manifest["environments"][name] = environment
    (root / "pixi.toml").write_text(tomlkit.dumps(manifest))

    folder.mkdir(parents=True)
    pack = {
        "name": name,
        "title": name.replace("-", " ").capitalize(),
        "version": "0.1.0",
        "environment": name,
        "description": "",
        "image": "",
    }
    (folder / "pack.toml").write_text(tomlkit.dumps(pack))
    return folder


def read_pack(root: Path, name: str) -> dict:
    file = root / "packs" / name / "pack.toml"
    if not NAME.fullmatch(name) or not file.exists():
        raise ProjectError(f"No pack called {name!r}. Create it with `statsforge foundry new {name}`.")
    return tomllib.loads(file.read_text())


def build_pack(root: Path, name: str):
    """Lock and install the environment, then prove a session can start in it."""
    environment = read_pack(root, name)["environment"]
    manifest = ["--manifest-path", str(root / "pixi.toml")]
    check = "import jupyterhub, jupyterlab, statsforge_sas"
    for command in (
        ["pixi", "install", *manifest, "-e", environment],
        ["pixi", "run", *manifest, "-e", environment, "python", "-c", check],
    ):
        if subprocess.run(command).returncode:
            raise ProjectError(f"The {name} pack didn't build.")


def add_pack(root: Path, name: str, organization: str | None):
    """Enable a pack for the platform, and optionally for one organization."""
    read_pack(root, name)
    file = root / "statsforge.toml"
    settings = tomlkit.parse(file.read_text())
    lists = [settings.setdefault("platform", tomlkit.table()).setdefault("packs", [])]
    if organization:
        if organization not in settings.get("organizations", {}):
            raise ProjectError(f"No organization called {organization!r} in statsforge.toml.")
        lists.append(settings["organizations"][organization].setdefault("packs", []))
    for packs in lists:
        if name not in packs:
            packs.append(name)
    file.write_text(tomlkit.dumps(settings))


def list_packs(root: Path) -> list[tuple[str, str, bool]]:
    enabled = tomllib.loads((root / "statsforge.toml").read_text()).get("platform", {}).get("packs", [])
    names = sorted(file.parent.name for file in root.glob("packs/*/pack.toml"))
    return [(name, read_pack(root, name)["version"], name in enabled) for name in names]
