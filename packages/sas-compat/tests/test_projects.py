import base64
import json
import os
import tomllib

import pytest
from statsforge_sas import ProjectError, new_project, package_sources, projects, remove_token, save_token, sources

GATEWAY = "http://gateway:8083"
OPTIONS = {
    "channels": [f"{GATEWAY}/conda/internal"],
    "pypi_index": f"{GATEWAY}/pypi/python/simple",
    "gateway": GATEWAY,
    "sources": {
        "internal": {"kind": "conda", "address": f"{GATEWAY}/conda/internal", "personal": False},
        "licensed": {"kind": "conda", "address": f"{GATEWAY}/conda/licensed", "personal": True},
        "models": {"kind": "pypi", "address": f"{GATEWAY}/pypi/models/simple", "personal": False},
    },
}


@pytest.fixture
def home(tmp_path, monkeypatch):
    (tmp_path / "home").mkdir()
    (tmp_path / "team").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("STATSFORGE_PROJECTS", json.dumps(OPTIONS))
    monkeypatch.setenv("RATTLER_AUTH_FILE", str(tmp_path / "run" / "pixi.json"))
    monkeypatch.setenv("JUPYTERHUB_API_TOKEN", "session-token")
    return tmp_path / "home"


@pytest.fixture
def commands(monkeypatch):
    run = []
    monkeypatch.setattr(projects, "_pixi", lambda folder, *arguments: run.append(arguments))
    return run


def test_a_project_uses_the_approved_sources(home, commands):
    folder = new_project("churn", packages=["polars"], pypi=["cowsay"])
    manifest = tomllib.loads((folder / "pixi.toml").read_text())
    assert folder == home / "projects" / "churn"
    assert manifest["workspace"]["channels"] == OPTIONS["channels"]
    assert manifest["pypi-options"]["index-url"] == OPTIONS["pypi_index"]
    assert manifest["workspace"]["conda-pypi-map"][OPTIONS["channels"][0]]["same-name-heuristic"] is True
    assert "ipykernel" in manifest["dependencies"]
    assert manifest["pypi-dependencies"]["statsforge-sas"]["editable"] is True
    assert json.loads((folder / "start.ipynb").read_text())["metadata"]["kernelspec"]["name"] == "pixi-kernel-python3"
    assert [command[-1] for command in commands] == ["polars", "cowsay", "install"]


def test_a_shared_project_goes_in_the_team_folder(home, commands):
    assert new_project("churn", shared=True) == home.parent / "team" / "projects" / "churn"


def test_a_failed_install_leaves_nothing_behind(home, monkeypatch):
    def fail(folder, *arguments):
        raise ProjectError("No such package")

    monkeypatch.setattr(projects, "_pixi", fail)
    with pytest.raises(ProjectError, match="No such package"):
        new_project("churn")
    assert not (home / "projects" / "churn").exists()


def test_an_existing_project_is_never_changed(home, commands):
    folder = new_project("churn")
    (folder / "mine.txt").touch()
    with pytest.raises(ProjectError, match="already exists"):
        new_project("churn")
    assert (folder / "mine.txt").exists()


@pytest.mark.parametrize("name", ["../team", "a/b", "", "Churn", "-x", "x\n"])
def test_unsafe_names_are_refused(home, commands, name):
    with pytest.raises(ProjectError, match="lowercase"):
        new_project(name)


def test_options_cannot_be_passed_as_packages(home, commands):
    with pytest.raises(ProjectError, match="dash"):
        new_project("churn", packages=["--manifest-path=/elsewhere"])


def test_projects_can_be_turned_off(home, commands, monkeypatch):
    monkeypatch.setenv("STATSFORGE_PROJECTS", "null")
    with pytest.raises(ProjectError, match="turned off"):
        new_project("churn")


def test_extra_sources_come_first(home, commands, monkeypatch):
    with pytest.raises(ProjectError, match="Save your token first"):
        new_project("churn", sources=["licensed"])
    monkeypatch.setattr(sources.getpass, "getpass", lambda prompt: "secret")
    save_token("licensed")
    manifest = tomllib.loads((new_project("churn", sources=["licensed", "models"]) / "pixi.toml").read_text())
    assert manifest["workspace"]["channels"] == [f"{GATEWAY}/conda/licensed", f"{GATEWAY}/conda/internal"]
    assert manifest["pypi-options"]["extra-index-urls"] == [f"{GATEWAY}/pypi/models/simple"]
    with pytest.raises(ProjectError, match="No package source 'other'"):
        new_project("next", sources=["other"])


def test_personal_tokens(home, monkeypatch):
    def pixi():
        entry = json.loads((home.parent / "run" / "pixi.json").read_text())["gateway"]["BasicHTTP"]
        password = entry["password"]
        return entry["username"], json.loads(base64.urlsafe_b64decode(password)) if password else {}

    monkeypatch.setattr(sources.getpass, "getpass", lambda prompt: " secret \n")
    save_token("licensed", username="ana")
    assert pixi() == ("session-token", {"licensed": {"token": "secret", "username": "ana"}})
    assert dict(package_sources()[["source", "token"]].values) == {
        "internal": "not needed",
        "licensed": "saved",
        "models": "not needed",
    }
    if os.name != "nt":
        for file in (home / ".config" / "statsforge" / "tokens.json", home.parent / "run" / "pixi.json"):
            assert file.stat().st_mode & 0o077 == 0
    with pytest.raises(ProjectError, match="doesn't need"):
        save_token("internal")
    remove_token("licensed")
    assert pixi() == ("session-token", {})
