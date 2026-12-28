"""Settings file and pack catalog. Both are checked when the hub starts."""

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from .claims import DEFAULT_PATTERN, EntitlementRules, is_slug

# docs/guides/processes-and-ports.md lists these, and a test keeps the two in step.
WEB_PORT, PROXY_API_PORT, HUB_PORT, GATEWAY_PORT, SESSION_PORT = 8000, 8001, 8081, 8082, 8888


class SettingsError(ValueError):
    pass


@dataclass(frozen=True)
class Team:
    organization: str
    name: str
    title: str
    max_sessions: int
    cpu_limit: float
    mem_limit: str
    libraries: dict = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.organization}/{self.name}"


@dataclass(frozen=True)
class Organization:
    name: str
    title: str
    max_sessions: int
    packs: tuple[str, ...]
    teams: dict[str, Team]
    projects: bool = True


@dataclass(frozen=True)
class Pack:
    name: str
    title: str
    version: str
    environment: str
    description: str = ""
    image: str = ""


@dataclass(frozen=True)
class Settings:
    path: Path
    hub: dict
    oidc: dict
    entitlements: EntitlementRules
    kubernetes: dict
    data: dict
    dev: dict
    projects: dict
    packs: dict[str, Pack]
    organizations: dict[str, Organization]

    def team(self, key: str) -> Team | None:
        organization, _, team = key.partition("/")
        found = self.organizations.get(organization)
        return found.teams.get(team) if found else None

    def projects_for(self, team: Team) -> dict | None:
        """Where this team's own Pixi projects get packages, or None if they are turned off."""
        organization = self.organizations.get(team.organization)
        return self.projects if self.projects and organization and organization.projects else None


def load_packs(directory: Path) -> dict[str, Pack]:
    packs = {}
    for manifest in sorted(directory.glob("*/pack.toml")):
        data = tomllib.loads(manifest.read_text())
        try:
            pack = Pack(**data)
        except TypeError as error:
            raise SettingsError(f"{manifest}: {error}") from None
        if not is_slug(pack.name) or pack.name != manifest.parent.name:
            raise SettingsError(f"{manifest}: name must be a slug that matches its folder")
        packs[pack.name] = pack
    return packs


def _positive(where: str, data: dict, key: str, default):
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise SettingsError(f"{where}: {key} must be a positive number")
    return value


def _library(where: str, library: dict, app_schema: str) -> dict:
    kind = library.get("kind")
    if kind == "sas":
        if not (library.get("path") or library.get("claim")):
            raise SettingsError(f"{where}: a SAS library needs a path or a claim")
    elif kind == "postgres":
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", str(library.get("schema", ""))):
            raise SettingsError(f"{where}: a database library needs a schema name")
        if library["schema"].lower().startswith("pg_") or library["schema"].lower() == "information_schema":
            raise SettingsError(f"{where}: system schemas can't be shared")
        # The roles that serve teams may be able to reach the hub's own tables, so this has to be refused here.
        if library["schema"].lower() == app_schema.lower():
            raise SettingsError(f"{where}: {app_schema!r} holds the hub's own tables and can't be a library")
        if set(library) - {"kind", "schema", "access"} or library.get("access", "write") not in ("read", "write"):
            raise SettingsError(f"{where}: a database library takes a schema and access = 'read' or 'write'")
    else:
        raise SettingsError(f"{where}: kind must be 'sas' or 'postgres'")
    return library


def _projects(data: dict) -> dict:
    if set(data) - {"enabled", "channels", "pypi_index"}:
        raise SettingsError("projects: use only enabled, channels and pypi_index")
    if data.get("enabled", True) is not True:
        return {}
    channels = data.get("channels", ["conda-forge"])
    index = data.get("pypi_index", "https://pypi.org/simple")
    if not isinstance(channels, list) or not channels or not all(isinstance(item, str) and item for item in channels):
        raise SettingsError("projects.channels: list at least one conda channel")
    if not isinstance(index, str) or not index.startswith(("https://", "http://")):
        raise SettingsError("projects.pypi_index: use a full address, such as https://pypi.org/simple")
    # Everyone can read these, in their session and in each project's files.
    if any(urlsplit(address).username or urlsplit(address).password for address in (*channels, index)):
        raise SettingsError("projects: don't put a user name, password or token in an address")
    return {"channels": channels, "pypi_index": index}


def load_settings(path: str | Path) -> Settings:
    path = Path(path).resolve()
    data = tomllib.loads(path.read_text())
    hub = {"db_schema": "statsforge", **data.get("hub", {})}
    app_schema = hub["db_schema"]
    if not isinstance(app_schema, str) or not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", app_schema):
        raise SettingsError("hub.db_schema: use lowercase letters, numbers and underscores")
    catalog = load_packs(path.parent / hub.get("packs_dir", "packs"))

    enabled = data.get("platform", {}).get("packs", [])
    for name in enabled:
        if name not in catalog:
            raise SettingsError(f"platform.packs: no pack called {name!r}")

    organizations = {}
    for org_name, org in data.get("organizations", {}).items():
        where = f"organizations.{org_name}"
        if not is_slug(org_name):
            raise SettingsError(f"{where}: not a valid name")
        packs = tuple(org.get("packs", []))
        for name in packs:
            if name not in enabled:
                raise SettingsError(f"{where}: pack {name!r} is not enabled in platform.packs")
        teams = {}
        for team_name, team in org.get("teams", {}).items():
            here = f"{where}.teams.{team_name}"
            if not is_slug(team_name):
                raise SettingsError(f"{here}: not a valid name")
            teams[team_name] = Team(
                organization=org_name,
                name=team_name,
                title=team.get("title", team_name),
                max_sessions=_positive(here, team, "max_sessions", 5),
                cpu_limit=_positive(here, team, "cpu_limit", 2),
                mem_limit=team.get("mem_limit", "4G"),
                libraries={
                    name: _library(f"{here}.libraries.{name}", library, app_schema)
                    for name, library in team.get("libraries", {}).items()
                },
            )
        organizations[org_name] = Organization(
            name=org_name,
            title=org.get("title", org_name),
            max_sessions=_positive(where, org, "max_sessions", 20),
            packs=packs,
            teams=teams,
            projects=org.get("projects", True) is True,
        )

    oidc = data.get("oidc", {})
    try:
        entitlements = EntitlementRules(
            oidc.get("entitlements_pattern", DEFAULT_PATTERN), oidc.get("entitlement_names", {})
        )
    except (ValueError, AttributeError) as error:
        raise SettingsError(f"oidc: {error}") from None
    for membership in entitlements.named:
        known = organizations.get(membership.organization)
        if not known or membership.team not in known.teams:
            raise SettingsError(f"oidc.entitlement_names: no team called {membership.key!r}")

    return Settings(
        path=path,
        hub=hub,
        oidc=oidc,
        entitlements=entitlements,
        kubernetes=data.get("kubernetes", {}),
        data=data.get("data", {}),
        dev=data.get("dev", {}),
        projects=_projects(data.get("projects", {})),
        packs={name: catalog[name] for name in enabled},
        organizations=organizations,
    )
