import shutil
import socket
import sys
from pathlib import Path

import pytest
from statsforge_cli import dev, main
from statsforge_cli.localdb import HUB, READER, WRITER, LocalDatabase
from statsforge_cli.project import ProjectError

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="these commands don't run on Windows")

ROOT = Path(__file__).parents[3]


@pytest.fixture
def copy(tmp_path):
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
        settings.write_text(settings.read_text().replace(":5433/", f":{port}/"))
        project = dev.Project(copy)
        project.ports = {"PostgreSQL": project.ports["PostgreSQL"]}
        with pytest.raises(ProjectError, match=f"Port {port}, for PostgreSQL, is used by another program"):
            dev._check(project)


def test_your_own_database_is_used_when_set(copy):
    settings = copy / "statsforge.toml"
    elsewhere = settings.read_text().replace("127.0.0.1:5433", "db.example.com:5432")
    settings.write_text(elsewhere)
    with pytest.raises(ProjectError, match="start_database = false"):
        dev.Project(copy)
    settings.write_text(elsewhere.replace("start_database = true", "start_database = false"))
    project = dev.Project(copy)
    assert project.own_database and "PostgreSQL" not in project.ports
    assert dev.stop(copy) is False


def test_each_part_gets_only_its_own_secrets(copy):
    project = dev.Project(copy)
    project.prepare_secrets()
    for role in (HUB, READER, WRITER):
        project.database._password(role)
    folder = copy / ".dev" / "secrets"
    found = {part.name: {file.name for file in part.iterdir()} for part in folder.iterdir()}
    assert found == {
        "hub": {"crypt-keys", "cookie-secret", "proxy-token", "gateway-token", "oidc-client-secret"}
        | {"hub-database-password"},
        "gateway": {"gateway-token", "database-read-password", "database-write-password"},
        "packages": {"gateway-token"},
    }
    assert len({(folder / part / "gateway-token").read_text() for part in found}) == 1
    assert all(file.stat().st_mode & 0o077 == 0 for file in folder.rglob("*-*") if file.is_file())


def test_passwords_from_an_earlier_copy_are_kept(copy):
    old = copy / ".dev" / "run" / f"password_{READER}"
    old.parent.mkdir(parents=True)
    old.write_text("saved in my database tool\n")
    project = dev.Project(copy)
    project.prepare_secrets()
    assert project.database._password(READER) == "saved in my database tool" and not old.exists()


def test_passwords_are_private_and_stay_the_same(tmp_path):
    database = LocalDatabase(tmp_path, 5433)
    assert database._password(READER) == LocalDatabase(tmp_path, 5433)._password(READER)
    assert database._password(READER) != database._password(WRITER)
    for file in (tmp_path / ".dev" / "secrets" / "gateway").iterdir():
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


def test_stop_with_nothing_running(copy):
    assert dev.stop(copy) is False
