"""The ports guide has to match the settings, the code and the Kubernetes manifests."""

import re
import sys
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

from statsforge_hub import settings as defaults  # noqa: E402

ROOT = Path(__file__).parents[1]
GUIDE = (ROOT / "docs" / "guides" / "processes-and-ports.md").read_text(encoding="utf-8")
PORTS = {name: int(port) for port, name in re.findall(r"^\| (\d+) \| ([^|]+?) \|", GUIDE, re.MULTILINE)}


def manifests(name):
    return list(yaml.safe_load_all((ROOT / "deploy" / "k8s" / name).read_text(encoding="utf-8")))


def test_the_defaults_in_the_code():
    assert (PORTS["Web"], PORTS["Proxy control"]) == (defaults.WEB_PORT, defaults.PROXY_API_PORT)
    assert (PORTS["Hub"], PORTS["Data gateway"]) == (defaults.HUB_PORT, defaults.GATEWAY_PORT)
    assert PORTS["Package gateway"] == defaults.PACKAGES_PORT
    assert PORTS["Session"] == defaults.SESSION_PORT


@pytest.mark.skipif(sys.platform == "win32", reason="local commands don't run on Windows")
def test_the_local_settings(monkeypatch):
    from statsforge_cli.dev import Project

    monkeypatch.delenv("STATSFORGE_DATABASE_READ_URL", raising=False)
    assert set(Project(ROOT).ports.values()) == set(PORTS.values()) - {PORTS["Session"]}


def test_the_application_pod_and_service():
    deployment, service = manifests("app.yaml")
    containers = {container["name"]: container for container in deployment["spec"]["template"]["spec"]["containers"]}
    listening = {port["name"]: port["containerPort"] for item in containers.values() for port in item["ports"]}
    assert listening == {
        "web": PORTS["Web"],
        "hub": PORTS["Hub"],
        "data": PORTS["Data gateway"],
        "packages": PORTS["Package gateway"],
    }
    assert f"--port={PORTS['Web']}" in containers["proxy"]["command"]
    assert f"--api-port={PORTS['Proxy control']}" in containers["proxy"]["command"]
    assert "--api-ip=127.0.0.1" in containers["proxy"]["command"]
    assert {port["name"]: port["port"] for port in service["spec"]["ports"]} == {
        "web": 80,
        "hub": PORTS["Hub"],
        "data": PORTS["Data gateway"],
        "packages": PORTS["Package gateway"],
    }


def test_the_network_policies():
    policies = {policy["metadata"]["name"]: policy["spec"]["ingress"] for policy in manifests("network-policies.yaml")}
    allowed = {name: [[port["port"] for port in rule["ports"]] for rule in rules] for name, rules in policies.items()}
    assert allowed == {
        "sessions": [[PORTS["Session"]]],
        "app": [[PORTS["Web"]], [PORTS["Hub"], PORTS["Data gateway"], PORTS["Package gateway"]]],
    }
    assert "from" not in policies["app"][0]  # the web port is the only one open to everyone
    assert all("from" in rule for rule in (policies["app"][1], policies["sessions"][0]))
