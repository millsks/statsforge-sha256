import sys
from pathlib import Path

import pytest
from statsforge_hub.dburl import with_password
from statsforge_hub.secretfiles import MOVED, SecretError, SecretFiles
from statsforge_hub.settings import SettingsError, load_settings

ROOT = Path(__file__).parents[3]


def test_a_changed_secret_is_read_again(tmp_path):
    secrets = SecretFiles(tmp_path)
    (tmp_path / "token").write_text("first\n")
    assert secrets.get("token") == "first"
    (tmp_path / "token").write_text(" spaces are kept \r\n")
    assert secrets.get("token") == " spaces are kept "
    (tmp_path / "keys").write_text("new\nold\n\n")
    assert secrets.lines("keys") == ["new", "old"]


def test_problems_name_the_file_but_not_the_secret(tmp_path):
    secrets = SecretFiles(tmp_path)
    with pytest.raises(SecretError, match="Expected a file at"):
        secrets.get("missing")
    (tmp_path / "empty").write_text("\n")
    with pytest.raises(SecretError, match="is empty"):
        secrets.get("empty")
    (tmp_path / "folder").mkdir()
    with pytest.raises(SecretError, match="can't be read"):
        secrets.get("folder")


@pytest.mark.parametrize("name", MOVED)
def test_old_variables_are_refused(monkeypatch, name):
    monkeypatch.setenv(name, "hunter2")
    with pytest.raises(SecretError, match=name) as error:
        SecretFiles.from_environment()
    assert "hunter2" not in str(error.value)


def settings_with(tmp_path, address):
    text = (ROOT / "statsforge.toml").read_text(encoding="utf-8")
    text = text.replace("postgresql://statsforge_read@127.0.0.1:5433/statsforge", address)
    (tmp_path / "statsforge.toml").write_text(text, encoding="utf-8")
    if not (tmp_path / "packs").exists():
        import shutil

        shutil.copytree(ROOT / "packs", tmp_path / "packs")
    return load_settings(tmp_path / "statsforge.toml")


def test_addresses_never_hold_a_password(tmp_path):
    good = "postgresql://reader@db.example.com/data?sslmode=require"
    assert settings_with(tmp_path, good).data["database_read_url"] == good
    for bad in (
        "postgresql://reader:hunter2@db.example.com/data",
        "postgresql://reader:@db.example.com/data",
        "postgresql://reader@db.example.com/data?password=hunter2",
        "postgresql://db.example.com/data",
        "mysql://reader@db.example.com/data",
        "sqlite:///data.sqlite",
    ):
        with pytest.raises(SettingsError, match="data.database_read_url") as error:
            settings_with(tmp_path, bad)
        assert "hunter2" not in str(error.value)


def test_the_hub_address_gets_the_password():
    url = with_password("postgresql://hub@db/data?sslmode=require", lambda: "p@ss/word")
    assert url == "postgresql+psycopg2://hub:p%40ss%2Fword@db/data?sslmode=require"
    assert with_password("sqlite:///x.sqlite", lambda: pytest.fail("not needed")) == "sqlite:///x.sqlite"


@pytest.mark.skipif(sys.platform == "win32", reason="needs the driver that only the hub uses")
def test_new_hub_connections_use_the_latest_password(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.exc import OperationalError

    current = ["first"]
    engine = create_engine(with_password("postgresql://hub@127.0.0.1:1/data", lambda: current[0]))
    used = []

    def connect(*arguments, **options):
        used.append(options["password"])
        raise engine.dialect.dbapi.OperationalError("stop here")

    monkeypatch.setattr(engine.dialect, "connect", connect)
    for password in ("first", "second"):
        current[0] = password
        with pytest.raises(OperationalError):
            engine.connect()
    assert used == ["first", "second"]
