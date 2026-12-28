import shutil
import tomllib
from pathlib import Path

import pytest
from statsforge_cli.project import ProjectError, add_pack, list_packs, new_pack
from statsforge_hub.settings import load_settings

ROOT = Path(__file__).parents[3]


@pytest.fixture
def root(tmp_path):
    for name in ("pixi.toml", "statsforge.toml"):
        shutil.copy(ROOT / name, tmp_path)
    shutil.copytree(ROOT / "packs", tmp_path / "packs")
    return tmp_path


def test_new_pack_then_enable_it(root):
    new_pack(root, "risk-modeling", ["xgboost", "polars=1.*"])
    manifest = tomllib.loads((root / "pixi.toml").read_text())
    assert manifest["feature"]["risk-modeling"]["dependencies"] == {"xgboost": "*", "polars": "1.*"}
    assert manifest["environments"]["risk-modeling"]["features"] == ["py314", "session", "risk-modeling"]

    add_pack(root, "risk-modeling", "commercial-banking")
    settings = load_settings(root / "statsforge.toml")
    assert "risk-modeling" in settings.organizations["commercial-banking"].packs
    assert "risk-modeling" not in settings.organizations["retail-banking"].packs
    assert ("risk-modeling", "0.1.0", True) in list_packs(root)
    assert "# Development settings" in (root / "statsforge.toml").read_text()


@pytest.mark.parametrize("name", ["hub", "data-science", "Bad", "../x", "a--b", ""])
def test_rejects_unusable_names(root, name):
    before = (root / "pixi.toml").read_text()
    with pytest.raises(ProjectError):
        new_pack(root, name, [])
    assert (root / "pixi.toml").read_text() == before


def test_unknown_names(root):
    with pytest.raises(ProjectError):
        add_pack(root, "missing", None)
    with pytest.raises(ProjectError):
        add_pack(root, "data-science", "missing")
