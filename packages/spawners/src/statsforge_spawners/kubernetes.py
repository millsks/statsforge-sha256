"""Kubernetes spawner. All sessions share one namespace, so each pod gets only its team's access."""

import json

from kubespawner import KubeSpawner
from statsforge_hub.settings import SESSION_PORT

from . import session_arguments

LABEL = "statsforge.dev"


def pod_settings(launch, options: dict, data_url: str = "", projects: dict | None = None) -> dict:
    """KubeSpawner settings for one session. Kept free of side effects so it can be tested."""
    team = launch.team
    if not launch.pack.image:
        raise ValueError(f"Pack {launch.pack.name!r} has no image")

    volumes = [
        {"name": "home", "persistentVolumeClaim": {"claimName": f"home-{launch.user_slug}"}},
        {"name": "team", "persistentVolumeClaim": {"claimName": f"team-{launch.team_slug}"}},
    ]
    mounts = [
        {"name": "home", "mountPath": "/work/home"},
        {"name": "team", "mountPath": "/work/team", "readOnly": not launch.can_write},
    ]
    libraries = {}
    for index, (name, library) in enumerate(sorted(team.libraries.items())):
        if library["kind"] == "postgres":
            libraries[name] = library
            continue
        path = f"/libraries/{name}"
        volumes.append(
            {
                "name": f"library-{index}",
                "persistentVolumeClaim": {"claimName": library["claim"], "readOnly": True},
            }
        )
        mounts.append({"name": f"library-{index}", "mountPath": path, "readOnly": True})
        libraries[name] = {"kind": library["kind"], "path": path}

    return {
        "image": launch.pack.image,
        "cmd": ["jupyterhub-singleuser"],
        "args": session_arguments(projects),
        "notebook_dir": "/work",
        "port": SESSION_PORT,
        "cpu_limit": team.cpu_limit,
        "mem_limit": team.mem_limit,
        "extra_labels": {
            f"{LABEL}/component": "session",
            f"{LABEL}/organization": team.organization,
            f"{LABEL}/team": team.name,
        },
        "pvc_name": f"home-{launch.user_slug}",
        "storage_pvc_ensure": True,
        "storage_class": options.get("home_storage_class", ""),
        "storage_capacity": options.get("home_size", "10Gi"),
        "storage_access_modes": ["ReadWriteMany"],
        "volumes": volumes,
        "volume_mounts": mounts,
        "environment": {
            "HOME": "/work/home",
            "STATSFORGE_TEAM": team.key,
            "STATSFORGE_PACK": launch.pack.name,
            # KubeSpawner formats environment values as templates, so JSON braces are doubled.
            "STATSFORGE_LIBRARIES": json.dumps(libraries).replace("{", "{{").replace("}", "}}"),
            "STATSFORGE_DATA_URL": data_url,
            "STATSFORGE_PROJECTS": json.dumps(projects).replace("{", "{{").replace("}", "}}"),
            # Local disk, so downloads don't fill the home folder.
            "PIXI_CACHE_DIR": "/tmp/pixi-cache",  # noqa: S108
            # Holds this session's own token, so it stays in the pod.
            "RATTLER_AUTH_FILE": "/tmp/statsforge/pixi.json",  # noqa: S108
        },
        "extra_container_config": {"envFrom": [{"secretRef": {"name": f"team-{launch.team_slug}", "optional": True}}]},
        "service_account": None,
        "automount_service_account_token": False,
        "allow_privilege_escalation": False,
    }


class TeamKubeSpawner(KubeSpawner):
    # The volume is chosen on every launch and never restored from an earlier session.
    remember_pvc_name = False

    def apply_launch(self, launch, settings):
        projects = settings.projects_for(launch.team)
        for name, value in pod_settings(launch, settings.kubernetes, settings.data.get("url", ""), projects).items():
            setattr(self, name, value)
