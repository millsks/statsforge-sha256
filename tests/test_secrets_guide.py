"""Each container gets only its own secrets, and the guide lists them all."""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

ROOT = Path(__file__).parents[1]
GUIDE = (ROOT / "docs" / "guides" / "secrets.md").read_text(encoding="utf-8")
FILES = {
    "hub": {"hub-database-password", "oidc-client-secret", "crypt-keys", "cookie-secret", "proxy-token"}
    | {"gateway-token"},
    "gateway": {"database-read-password", "database-write-password", "gateway-token"},
    "packages": {"gateway-token"},
}


def pod():
    manifest = (ROOT / "deploy" / "k8s" / "app.yaml").read_text(encoding="utf-8")
    return next(yaml.safe_load_all(manifest))["spec"]["template"]["spec"]


def test_each_container_mounts_only_its_own():
    volumes = {volume["name"]: volume for volume in pod()["volumes"]}
    mounted = {}
    for container in pod()["containers"]:
        names = [mount["name"] for mount in container["volumeMounts"] if mount["name"].endswith("-secrets")]
        mounted[container["name"]] = {
            source["secret"]["name"]
            for name in names
            for source in volumes[name].get("projected", {}).get("sources", [])
        }
        assert all(mount.get("readOnly") for mount in container["volumeMounts"] if mount["name"] in names)
    assert mounted == {
        "proxy": set(),
        "hub": {"statsforge-hub", "statsforge-internal"},
        "gateway": {"statsforge-data", "statsforge-internal"},
        "packages": {"statsforge-internal"},
    }
    # The shared Secret has two values, so each container has to name the ones it gets.
    for name, expected in (("gateway-secrets", {"gateway-token"}), ("packages-secrets", {"gateway-token"})):
        shared = [s["secret"] for s in volumes[name]["projected"]["sources"] if "items" in s["secret"]]
        assert {item["key"] for secret in shared for item in secret["items"]} == expected


def test_only_the_proxy_has_a_secret_in_its_environment():
    from_environment = {
        container["name"]: [entry["name"] for entry in container.get("env", []) if "valueFrom" in entry]
        for container in pod()["containers"]
    }
    assert from_environment == {"proxy": ["CONFIGPROXY_AUTH_TOKEN"], "hub": [], "gateway": [], "packages": []}
    assert not any("envFrom" in container for container in pod()["containers"])


def test_the_guide_lists_every_file():
    listed = {}
    table = GUIDE.split("## The files")[1].split("\n## ")[0]
    for name, parts in re.findall(r"^\| `([a-z-]+)` \| ([^|`]+) \|", table, re.M):
        for part in parts.lower().split(","):
            listed.setdefault(part.strip().removeprefix("the ").removesuffix(" gateway"), set()).add(name)
    assert listed == {"hub": FILES["hub"], "data": FILES["gateway"], "package": FILES["packages"]}
