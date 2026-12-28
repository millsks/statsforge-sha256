import asyncio
import dataclasses
import json
from types import SimpleNamespace

import pytest

pytest.importorskip("kubespawner", reason="the spawners don't run on Windows")

from statsforge_hub.launch import Launch
from statsforge_hub.settings import Pack, Team
from statsforge_spawners.kubernetes import TeamKubeSpawner, pod_settings

PROJECTS = {"channels": ["conda-forge"], "pypi_index": "https://pypi.org/simple"}


def make(org="retail-banking", team="fraud-analytics", user="ana"):
    libraries = {"fraud": {"kind": "sas", "claim": "sas-fraud"}}
    pack = Pack("data-science", "Data science", "0.1.0", "data-science", image="example.test/data-science:0.1.0")
    return Launch(user, Team(org, team, team, 5, 2, "4G", libraries), pack)


def claims(launch):
    return {volume["persistentVolumeClaim"]["claimName"] for volume in pod_settings(launch, {})["volumes"]}


def test_only_this_teams_volumes_are_mounted():
    assert claims(make()) == {"home-ana", "team-retail-banking--fraud-analytics", "sas-fraud"}


def test_similar_team_names_do_not_share_a_volume():
    first, second = claims(make("a-b", "c")), claims(make("a", "b-c"))
    assert first & second == {"home-ana", "sas-fraud"}


def test_the_pod_kubespawner_builds(monkeypatch):
    monkeypatch.setattr("kubespawner.spawner.load_config", lambda **_: None)
    monkeypatch.setattr("kubespawner.spawner.shared_client", lambda *_: None)
    spawner = TeamKubeSpawner(_mock=True, namespace="statsforge")
    spawner.user = SimpleNamespace(name="ana", id=1, url="/user/ana/", escaped_name="ana")
    spawner.apply_launch(make(), SimpleNamespace(kubernetes={}, data={}, projects_for=lambda team: PROJECTS))
    pod = asyncio.run(spawner.get_pod_manifest()).to_dict()

    spec, container = pod["spec"], pod["spec"]["containers"][0]
    assert spec["automount_service_account_token"] is False
    assert container["security_context"]["allowPrivilegeEscalation"] is False
    assert pod["metadata"]["labels"]["statsforge.dev/team"] == "fraud-analytics"
    environment = {item["name"]: item["value"] for item in container["env"]}
    assert json.loads(environment["STATSFORGE_LIBRARIES"]) == {"fraud": {"kind": "sas", "path": "/libraries/fraud"}}
    assert json.loads(environment["STATSFORGE_PROJECTS"]) == PROJECTS
    mounts = {mount["mount_path"]: mount.get("read_only") for mount in container["volume_mounts"]}
    assert mounts["/libraries/fraud"] is True


def test_database_libraries_go_through_the_gateway():
    launch = make()
    database = {"kind": "postgres", "schema": "fraud"}
    launch = dataclasses.replace(launch, team=dataclasses.replace(launch.team, libraries={"warehouse": database}))
    settings = pod_settings(launch, {}, "http://statsforge:8082")
    assert settings["environment"]["STATSFORGE_DATA_URL"] == "http://statsforge:8082"
    assert len(settings["volumes"]) == 2


def test_readers_get_a_read_only_team_folder():
    def team_mount(launch):
        return next(mount for mount in pod_settings(launch, {})["volume_mounts"] if mount["name"] == "team")

    assert team_mount(make())["readOnly"] is True
    assert team_mount(dataclasses.replace(make(), can_write=True))["readOnly"] is False


def test_a_pack_needs_an_image():
    launch = make()
    launch = dataclasses.replace(launch, pack=dataclasses.replace(launch.pack, image=""))
    try:
        pod_settings(launch, {})
    except ValueError as error:
        assert "no image" in str(error)
    else:
        raise AssertionError("expected an error")


def test_turning_projects_off_leaves_only_the_packs_python():
    only_python = "--KernelSpecManager.allowed_kernelspecs=python3"
    assert only_python in pod_settings(make(), {})["args"]
    assert only_python not in pod_settings(make(), {}, projects=PROJECTS)["args"]
