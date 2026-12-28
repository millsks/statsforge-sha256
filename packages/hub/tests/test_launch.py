from pathlib import Path

import pytest
from statsforge_hub.launch import LaunchDenied, available_teams, resolve_launch, safe_name
from statsforge_hub.settings import SettingsError, load_settings

ROOT = Path(__file__).parents[3]
FRAUD, CREDIT = "retail-banking/fraud-analytics", "commercial-banking/credit-risk"


@pytest.fixture
def settings():
    return load_settings(ROOT / "statsforge.toml")


def launch(settings, groups, team, pack="data-science", running=()):
    return resolve_launch(settings, "ana", groups, {"team": team, "pack": pack}, running)


def test_member_gets_their_own_team(settings):
    result = launch(settings, [FRAUD], FRAUD)
    assert result.team.key == FRAUD
    assert set(result.team.libraries) == {"fraud", "warehouse"}
    assert result.can_write is False
    assert launch(settings, [FRAUD, FRAUD + ":reader"], FRAUD).can_write is False
    assert launch(settings, [FRAUD, FRAUD + ":member"], FRAUD).can_write is True
    assert launch(settings, [FRAUD, CREDIT + ":member"], FRAUD).can_write is False
    # Someone with both roles gets the higher one.
    assert launch(settings, [FRAUD, FRAUD + ":reader", FRAUD + ":member"], FRAUD).can_write is True


@pytest.mark.parametrize("team", [CREDIT, "", None, "retail-banking", FRAUD + "/", ["x"], "../" + FRAUD])
def test_any_other_team_is_refused(settings, team):
    with pytest.raises(LaunchDenied):
        launch(settings, [FRAUD], team)


def test_team_without_settings_waits_for_an_administrator(settings):
    assert available_teams(settings, ["retail-banking/new-team"]) == []
    with pytest.raises(LaunchDenied):
        launch(settings, ["retail-banking/new-team"], "retail-banking/new-team")


@pytest.mark.parametrize("pack", ["data-engineering", "nope", "", None, ["data-science"]])
def test_pack_must_be_allowed_for_the_organization(settings, pack):
    with pytest.raises(LaunchDenied):
        launch(settings, [FRAUD], FRAUD, pack)


def test_session_limits(settings):
    launch(settings, [FRAUD], FRAUD, running=[FRAUD] * 4 + [CREDIT] * 30)
    with pytest.raises(LaunchDenied, match="Fraud Analytics"):
        launch(settings, [FRAUD], FRAUD, running=[FRAUD] * 5)
    with pytest.raises(LaunchDenied, match="Retail Banking"):
        launch(settings, [FRAUD], FRAUD, running=["retail-banking/another"] * 20)


def test_safe_names_never_collide():
    names = ["ana", "Ana", "ana@x.com", "ana-x.com", "ana-x-com", "../ana", "..", "", "a--b", "a-b", "é", "a" * 41]
    slugs = [safe_name(name) for name in names]
    assert len(set(slugs)) == len(names)
    assert all(set(slug) <= set("abcdefghijklmnopqrstuvwxyz0123456789-") and slug for slug in slugs)
    assert safe_name(safe_name("Ana")) != safe_name("Ana")


@pytest.mark.parametrize(
    "text",
    [
        '[platform]\npacks = ["missing"]',
        '[organizations."Bad Name"]',
        '[organizations.a]\npacks = ["data-science"]',
        "[organizations.a.teams.b]\nmax_sessions = 0",
        '[oidc]\nentitlements_pattern = "sf-{organization}-{team}-{role}"',
        '[oidc.entitlement_names]\nx = "retail-banking/no-such-team:member"',
        '[organizations.a.teams.b]\nlibraries.x = { kind = "sas" }',
        '[organizations.a.teams.b]\nlibraries.x = { kind = "postgres" }',
        '[organizations.a.teams.b]\nlibraries.x = { kind = "postgres", schema = "statsforge" }',
        '[organizations.a.teams.b]\nlibraries.x = { kind = "postgres", schema = "Statsforge" }',
        '[organizations.a.teams.b]\nlibraries.x = { kind = "postgres", schema = "x", url = "secret" }',
        '[organizations.a.teams.b]\nlibraries.x = { kind = "postgres", schema = "x", access = "all" }',
        '[organizations.a.teams.b]\nlibraries.x = { kind = "postgres", schema = "pg_catalog" }',
    ],
)
def test_bad_settings_stop_the_hub(tmp_path, text):
    (tmp_path / "statsforge.toml").write_text(f'{text}\n[hub]\npacks_dir = "{(ROOT / "packs").as_posix()}"')
    with pytest.raises(SettingsError):
        load_settings(tmp_path / "statsforge.toml")


@pytest.mark.parametrize(
    "text",
    [
        "[projects]\nchannels = []",
        '[projects]\npypi_index = "pypi"',
        '[projects]\nchannels = ["https://user:secret@conda.example.com/x"]',
        '[projects]\nchanels = ["conda-forge"]',
    ],
)
def test_bad_project_sources_stop_the_hub(tmp_path, text):
    (tmp_path / "statsforge.toml").write_text(f'{text}\n[hub]\npacks_dir = "{(ROOT / "packs").as_posix()}"')
    with pytest.raises(SettingsError, match="projects"):
        load_settings(tmp_path / "statsforge.toml")


def test_an_organization_can_turn_projects_off(tmp_path):
    text = (ROOT / "statsforge.toml").read_text(encoding="utf-8")
    text = text.replace('title = "Retail Banking"', 'title = "Retail Banking"\nprojects = false')
    text = text.replace("[hub]", f'[hub]\npacks_dir = "{(ROOT / "packs").as_posix()}"')
    (tmp_path / "statsforge.toml").write_text(text, encoding="utf-8")
    settings = load_settings(tmp_path / "statsforge.toml")
    assert settings.projects_for(settings.team(FRAUD)) is None
    assert settings.projects_for(settings.team(CREDIT))["channels"] == ["http://127.0.0.1:8083/conda/conda-forge"]
