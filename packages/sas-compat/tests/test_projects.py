import json
import tomllib

import pytest
from statsforge_sas import ProjectError, new_project, projects

OPTIONS = {"channels": ["https://conda.example.com/internal"], "pypi_index": "https://pypi.example.com/simple"}


@pytest.fixture
def home(tmp_path, monkeypatch):
    (tmp_path / "home").mkdir()
    (tmp_path / "team").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("STATSFORGE_PROJECTS", json.dumps(OPTIONS))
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
