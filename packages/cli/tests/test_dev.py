import shutil
import socket
import sys
from pathlib import Path

import pytest

pytest.importorskip("jupyterhub", reason="the hub doesn't run on Windows")

from statsforge_cli import dev, main  # noqa: E402
from statsforge_cli.localdb import READER, WRITER, LocalDatabase  # noqa: E402
from statsforge_cli.project import ProjectError  # noqa: E402

ROOT = Path(__file__).parents[3]


@pytest.fixture
def copy(tmp_path, monkeypatch):
    monkeypatch.delenv("STATSFORGE_DATABASE_READ_URL", raising=False)
    shutil.copy(ROOT / "statsforge.toml", tmp_path)
    (tmp_path / "pixi.toml").touch()
    shutil.copytree(ROOT / "packs", tmp_path / "packs")
    return tmp_path


def installed(root):
    for file in ("data-science/bin/jupyterhub-singleuser", "postgres17/bin/initdb"):
        path = root / ".pixi" / "envs" / file
        path.parent.mkdir(parents=True)
        path.touch()


def test_missing_setup_says_what_to_run(copy):
    with pytest.raises(ProjectError, match="pixi run setup"):
        dev.dev(copy)


def test_a_busy_port_is_named(copy):
    installed(copy)
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        port = other.getsockname()[1]
        settings = copy / "statsforge.toml"
        settings.write_text(settings.read_text().replace("database_port = 5433", f"database_port = {port}"))
        project = dev.Project(copy)
        project.ports = {"PostgreSQL": project.ports["PostgreSQL"]}
        with pytest.raises(ProjectError, match=f"Port {port}, for PostgreSQL, is used by another program"):
            dev._check(project)


def test_your_own_database_is_used_when_set(copy, monkeypatch):
    monkeypatch.setenv("STATSFORGE_DATABASE_READ_URL", "postgresql://elsewhere/data")
    project = dev.Project(copy)
    assert project.own_database
    assert "PostgreSQL" not in project.ports


def test_passwords_are_private_and_stay_the_same(tmp_path):
    database = LocalDatabase(tmp_path, 5433)
    assert database.url(READER) == LocalDatabase(tmp_path, 5433).url(READER)
    assert database.url(READER).split(":")[2] != database.url(WRITER).split(":")[2]
    for file in (tmp_path / ".dev" / "run").iterdir():
        assert file.stat().st_mode & 0o077 == 0


def test_reset_asks_first(copy, monkeypatch, capsys):
    kept = copy / ".dev" / "keep"
    kept.mkdir(parents=True)
    monkeypatch.chdir(copy)
    monkeypatch.setattr("builtins.input", lambda question: "")
    assert main.main(["reset"]) == 1
    assert kept.exists()
    assert main.main(["reset", "--yes"]) == 0
    assert not (copy / ".dev").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="needs signals")
def test_stop_with_nothing_running(copy):
    assert dev.stop(copy) is False
