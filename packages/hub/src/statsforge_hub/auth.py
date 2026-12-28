"""OIDC sign-in where team membership comes only from IdP claims."""

import asyncio

from oauthenticator.generic import GenericOAuthenticator
from traitlets import Callable, Instance, Unicode

from .claims import EntitlementRules


class StatsforgeAuthenticator(GenericOAuthenticator):
    entitlements_claim = Unicode("entitlements", config=True, help="Claim that lists entitlements.")
    entitlements = Instance(EntitlementRules, args=(), config=True, help="How entitlements name team roles.")

    read_client_secret = Callable(config=True, help="Returns the client secret, read again for each sign-in.")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._stopping = set()

    async def get_user_groups(self, auth_state):
        claims = auth_state.get(self.user_auth_state_key) or {}
        found = self.entitlements.parse(claims.get(self.entitlements_claim))
        # Each team appears twice: once for belonging, and once with the role.
        return {name for item in found for name in (item.key, f"{item.key}:{item.role}")}

    async def check_allowed(self, username, auth_model):
        if auth_model is None:
            return True
        return bool(auth_model.get("groups"))

    async def authenticate(self, handler, data=None, **kwargs):
        self.client_secret = self.read_client_secret()
        return await super().authenticate(handler, data, **kwargs)

    async def refresh_user(self, user, handler=None, **kwargs):
        self.client_secret = self.read_client_secret()
        refreshed = await super().refresh_user(user, handler, **kwargs)
        if isinstance(refreshed, dict):
            self._stop_revoked_sessions(user, set(refreshed.get("groups") or ()))
        return refreshed

    def _stop_revoked_sessions(self, user, groups):
        for name, spawner in list(user.spawners.items()):
            team = (spawner.user_options or {}).get("team")
            if spawner.ready and team not in groups:
                self.log.warning("Stopping a session: %s no longer belongs to %s", user.name, team)
                task = asyncio.ensure_future(user.stop(name))
                self._stopping.add(task)
                task.add_done_callback(self._stopping.discard)
