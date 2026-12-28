"""Build the statsforge package, then install it somewhere empty and use it.

Run it with ``pixi run -e release package``. The release workflow passes the tag, which has to match.
"""

import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import venv
import zipfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
PACKAGE, DIST = ROOT / "packages" / "cli", ROOT / "dist"


def run(*command, **options) -> str:
    done = subprocess.run([*map(str, command)], capture_output=True, text=True, **options)
    if done.returncode:
        sys.exit(f"{' '.join(map(str, command))}\n{done.stdout}{done.stderr}")
    return done.stdout


def check_version(tag: str | None) -> str:
    version = tomllib.loads((PACKAGE / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    if tag and tag != f"v{version}":
        sys.exit(f"The tag is {tag}, but the package is version {version}.")
    if tag and not re.search(rf"^## {re.escape(version)} ", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M):
        sys.exit(f"CHANGELOG.md has no entry for {version}.")
    return version


def check_contents(version: str) -> list[Path]:
    wheel, source = DIST / f"statsforge-{version}-py3-none-any.whl", DIST / f"statsforge-{version}.tar.gz"
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
    assert any(name.endswith("licenses/LICENSE") for name in names), "the wheel has no license"
    assert all(name.startswith(("statsforge/", "statsforge-")) for name in names), names
    with tarfile.open(source) as archive:
        folders = {name.split("/")[1] for name in archive.getnames() if "/" in name}
    assert folders == {"src", "README.md", "LICENSE", "PKG-INFO", "pyproject.toml", ".gitignore"}, folders
    assert (PACKAGE / "LICENSE").read_bytes() == (ROOT / "LICENSE").read_bytes(), "the licenses differ"
    return [wheel, source]


def try_it(file: Path, version: str):
    """Install one file in an empty environment, and scan the examples from another folder."""
    with tempfile.TemporaryDirectory() as folder:
        venv.create(folder, with_pip=True)
        programs = Path(folder) / ("Scripts" if sys.platform == "win32" else "bin")
        run(programs / "python", "-m", "pip", "install", "--quiet", file)
        statsforge = programs / "statsforge"
        assert version in run(statsforge, "--version", cwd=folder)
        found = run(statsforge, "scan", ROOT / "examples" / "sas-programs", "--report", "scan.md", cwd=folder)
        assert re.search(r"Easy +4\s+Moderate +3\s+Hard +2", found), found
        assert "# SAS program scan" in (Path(folder) / "scan.md").read_text(encoding="utf-8")
    print(f"{file.name} works on Python {sys.version.split()[0]}")


def main():
    version = check_version(sys.argv[1] if len(sys.argv) > 1 else None)
    shutil.rmtree(DIST, ignore_errors=True)
    run(sys.executable, "-m", "hatchling", "build", "-d", DIST, cwd=PACKAGE)
    files = check_contents(version)
    run(sys.executable, "-m", "twine", "check", "--strict", *files)
    for file in files:
        try_it(file, version)


if __name__ == "__main__":
    main()
