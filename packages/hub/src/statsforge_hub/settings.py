"""Settings file and pack catalog. Both are checked when the hub starts."""

import re
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from .claims import DEFAULT_PATTERN, EntitlementRules, is_slug

# docs/guides/processes-and-ports.md lists these, and a test keeps the two in step.
WEB_PORT, PROXY_API_PORT, HUB_PORT, GATEWAY_PORT, PACKAGES_PORT, SESSION_PORT = 8000, 8001, 8081, 8082, 8083, 8888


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
class Source:
    """A package repository that sessions reach through the package gateway."""

    name: str
    kind: str  # conda or pypi
    url: str
    sign_in: str = "none"  # none, shared (the gateway's account) or personal (each person's token)
    username: str = ""
    teams: tuple[str, ...] = ()  # organizations or teams that may use it; empty means everyone
    files: tuple[str, ...] = ()  # other addresses a Python index keeps its files at

    def open_to(self, team: str) -> bool:
        return not self.teams or team in self.teams or team.partition("/")[0] in self.teams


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
    package_gateway: dict
    sources: dict[str, Source]
    packs: dict[str, Pack]
    organizations: dict[str, Organization]

    def team(self, key: str) -> Team | None:
        organization, _, team = key.partition("/")
        found = self.organizations.get(organization)
        return found.teams.get(team) if found else None

    def projects_for(self, team: Team) -> dict | None:
        """Where this team's own Pixi projects get packages, or None if they are turned off."""
        organization = self.organizations.get(team.organization)
        if not self.projects or not organization or not organization.projects:
            return None
        sources = {
            source.name: {
                "kind": source.kind,
                "address": self.address(source),
                "personal": source.sign_in == "personal",
            }
            for source in self.sources.values()
            if source.open_to(team.key)
        }

        def resolve(entry):
            return sources[entry]["address"] if entry in sources else entry

        return {
            "channels": [resolve(entry) for entry in self.projects["channels"]],
            "pypi_index": resolve(self.projects["pypi_index"]),
            "sources": sources,
            "gateway": self.package_gateway.get("url", "") if sources else "",
        }

    def address(self, source: Source) -> str:
        """Where sessions find this source. Lock files keep these addresses, so they shouldn't change."""
        base = f"{self.package_gateway['url'].rstrip('/')}/{source.kind}/{source.name}"
        return base if source.kind == "conda" else f"{base}/simple"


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


def _database_address(where: str, value) -> str:
    """A database address without its password, because many people can read the settings file."""
    if value is None:
        return ""
    parts = urlsplit(value) if isinstance(value, str) else None
    if parts and parts.scheme == "sqlite" and where == "hub.database_url":
        return value
    if not parts or parts.scheme != "postgresql" or not parts.hostname or not parts.username:
        raise SettingsError(f"{where}: use an address such as postgresql://user@db.example.com:5432/statsforge")
    if parts.password is not None or "password" in dict(parse_qsl(parts.query, keep_blank_values=True)):
        raise SettingsError(f"{where}: take the password out, and put it in a file. See docs/guides/secrets.md")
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


def _web_address(where: str, value, secret: bool = False) -> str:
    parts = urlsplit(value) if isinstance(value, str) else None
    if not parts or parts.scheme not in ("http", "https") or not parts.hostname or parts.query or parts.fragment:
        raise SettingsError(f"{where}: use a full address, such as https://packages.example.com/python/simple")
    if parts.username or parts.password:
        raise SettingsError(f"{where}: don't put a user name, password or token in an address")
    if secret and parts.scheme != "https" and parts.hostname not in ("127.0.0.1", "localhost"):
        raise SettingsError(f"{where}: a source with a sign-in needs https")
    return value.rstrip("/")


def _sources(data: dict, organizations: dict) -> dict[str, Source]:
    known = {*organizations, *(team.key for org in organizations.values() for team in org.teams.values())}
    sources = {}
    for name, options in data.items():
        where = f"package_sources.{name}"
        if not is_slug(name):
            raise SettingsError(f"{where}: not a valid name")
        try:
            source = Source(name=name, **options)
        except TypeError as error:
            raise SettingsError(f"{where}: {error}") from None
        if source.kind not in ("conda", "pypi") or source.sign_in not in ("none", "shared", "personal"):
            raise SettingsError(f"{where}: kind is conda or pypi, and sign_in is none, shared or personal")
        if not isinstance(source.teams, list | tuple) or not isinstance(source.files, list | tuple):
            raise SettingsError(f"{where}: teams and files are lists")
        if "teams" in options and not source.teams:
            raise SettingsError(f"{where}: list at least one team, or leave teams out to allow everyone")
        for team in source.teams:
            if team not in known:
                raise SettingsError(f"{where}: no organization or team called {team!r}")
        signed_in = source.sign_in != "none"
        url = _web_address(where, source.url, signed_in)
        files = tuple(_web_address(where, address) + "/" for address in source.files)
        sources[name] = replace(source, url=url, teams=tuple(source.teams), files=files)
    return sources


def _projects(data: dict, sources: dict[str, Source]) -> dict:
    if set(data) - {"enabled", "channels", "pypi_index"}:
        raise SettingsError("projects: use only enabled, channels and pypi_index")
    if data.get("enabled", True) is not True:
        return {}
    channels = data.get("channels", ["conda-forge"])
    index = data.get("pypi_index", "https://pypi.org/simple")
    if not isinstance(channels, list) or not channels or not all(isinstance(item, str) and item for item in channels):
        raise SettingsError("projects.channels: list at least one conda channel")
    # Everyone can read these addresses, in their session and in each project's files.
    for channel in channels:
        if "://" in channel:
            _web_address("projects.channels", channel)
    if index not in sources:
        _web_address("projects.pypi_index", index)
    # New projects start with these, so they have to work for every team.
    for kind, entries in (("conda", channels), ("pypi", [index])):
        for source in (sources[entry] for entry in entries if entry in sources):
            if source.kind != kind or source.teams or source.sign_in == "personal":
                raise SettingsError(f"projects: {source.name!r} must be a {kind} source that every team can use")
    return {"channels": channels, "pypi_index": index}


def load_settings(path: str | Path) -> Settings:
    path = Path(path).resolve()
    data = tomllib.loads(path.read_text())
    hub = {"db_schema": "statsforge", **data.get("hub", {})}
    app_schema = hub["db_schema"]
    if not isinstance(app_schema, str) or not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", app_schema):
        raise SettingsError("hub.db_schema: use lowercase letters, numbers and underscores")
    gateway = dict(data.get("data", {}))
    hub["database_url"] = _database_address("hub.database_url", hub.get("database_url"))
    for name in ("database_read_url", "database_write_url"):
        gateway[name] = _database_address(f"data.{name}", gateway.get(name))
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

    package_gateway = data.get("package_gateway", {})
    sources = _sources(data.get("package_sources", {}), organizations)
    if sources:
        _web_address("package_gateway.url", package_gateway.get("url"))

    return Settings(
        path=path,
        hub=hub,
        oidc=oidc,
        entitlements=entitlements,
        kubernetes=data.get("kubernetes", {}),
        data=gateway,
        dev=data.get("dev", {}),
        projects=_projects(data.get("projects", {}), sources),
        package_gateway=package_gateway,
        sources=sources,
        packs={name: catalog[name] for name in enabled},
        organizations=organizations,
    )
