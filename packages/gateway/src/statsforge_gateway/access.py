"""Decide which tables a request may touch. Every answer comes from the hub, live.

The gateway holds the only database credential, so this check is what keeps teams apart.
"""

import asyncio
import hashlib
import json
import time
from dataclasses import dataclass
from urllib.parse import quote

from statsforge_hub.claims import WRITER_ROLES
from statsforge_hub.settings import Settings
from tornado.httpclient import AsyncHTTPClient, HTTPClientError, HTTPRequest

SERVER_SCOPE = "access:servers!server="


class AccessDenied(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Caller:
    username: str
    team: str
    can_write: bool


@dataclass(frozen=True)
class Target:
    schema: str
    can_write: bool


def decide(identity: dict, user: dict) -> Caller:
    """Turn the hub's two answers into a caller, or refuse.

    ``identity`` describes the token that was presented. ``user`` is the hub's current record.
    """
    servers = {scope.removeprefix(SERVER_SCOPE) for scope in identity.get("scopes", []) if "access:servers" in scope}
    username = identity.get("name")
    if identity.get("kind") != "user" or len(servers) != 1 or user.get("name") != username:
        raise AccessDenied(403, "Only a Statsforge session can use team data.")
    owner, _, server_name = servers.pop().partition("/")
    if owner != username:
        raise AccessDenied(403, "Only a Statsforge session can use team data.")

    server = (user.get("servers") or {}).get(server_name)
    if not server or server.get("stopped") or not (server.get("ready") or server.get("pending") == "spawn"):
        raise AccessDenied(403, "This session isn't running.")
    team = (server.get("user_options") or {}).get("team")
    groups = set(user.get("groups") or [])
    if not isinstance(team, str) or team not in groups:
        raise AccessDenied(403, "You no longer have access to this team.")
    return Caller(username, team, any(f"{team}:{role}" in groups for role in WRITER_ROLES))


def find_target(settings: Settings, caller: Caller, library: str) -> Target:
    team = settings.team(caller.team)
    found = team.libraries.get(library) if team else None
    if not found or found["kind"] != "postgres":
        raise AccessDenied(404, f"No database library {library!r} for this team.")
    return Target(found["schema"], caller.can_write and found.get("access", "write") == "write")


class HubClient:
    def __init__(self, api_url: str, token: str, cache_seconds: float = 10):
        self.api_url, self._token, self.cache_seconds = api_url.rstrip("/"), token, cache_seconds
        self._cache: dict[bytes, tuple[float, Caller]] = {}
        self._asking: dict[bytes, asyncio.Task] = {}

    async def _get(self, path: str, token: str) -> dict:
        request = HTTPRequest(
            f"{self.api_url}{path}", headers={"Authorization": f"token {token}"}, request_timeout=20, connect_timeout=5
        )
        response = await AsyncHTTPClient().fetch(request)
        return json.loads(response.body)

    async def caller(self, token: str) -> Caller:
        key, now = hashlib.sha256(token.encode()).digest(), time.monotonic()
        self._cache = {k: v for k, v in self._cache.items() if v[0] > now}
        if key in self._cache:
            return self._cache[key][1]
        # Pixi sends many requests at once, so those that arrive together share one answer.
        if key not in self._asking:
            self._asking[key] = asyncio.ensure_future(self._ask(token))
            self._asking[key].add_done_callback(lambda task: self._asking.pop(key, None))
        caller = await asyncio.shield(self._asking[key])
        self._cache[key] = (time.monotonic() + self.cache_seconds, caller)
        return caller

    async def _ask(self, token: str) -> Caller:
        try:
            # Asking with the session's own token also makes the hub recheck claims when they are due.
            identity = await self._get("/user", token)
        except HTTPClientError as error:
            if error.code in (401, 403):
                raise AccessDenied(401, "Your sign-in has expired. Open the hub, then start again.") from None
            raise AccessDenied(503, "The hub isn't answering. Try again shortly.") from None
        except OSError:
            raise AccessDenied(503, "The hub isn't answering. Try again shortly.") from None
        try:
            user = await self._get(f"/users/{quote(str(identity.get('name')), safe='')}", self._token)
        except HTTPClientError, OSError:
            raise AccessDenied(503, "The hub isn't answering. Try again shortly.") from None
        return decide(identity, user)
