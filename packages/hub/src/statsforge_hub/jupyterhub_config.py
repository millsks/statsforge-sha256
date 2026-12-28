"""JupyterHub configuration, driven by the file in STATSFORGE_SETTINGS."""

import os
from pathlib import Path

from statsforge_hub.auth import StatsforgeAuthenticator
from statsforge_hub.dburl import check_schema, in_schema, with_password
from statsforge_hub.hooks import make_apply_user_options, make_options_form, options_from_form
from statsforge_hub.secretfiles import SecretError, SecretFiles
from statsforge_hub.settings import HUB_PORT, PROXY_API_PORT, WEB_PORT, load_settings

c = get_config()  # noqa: F821

settings = load_settings(os.environ["STATSFORGE_SETTINGS"])
hub, oidc = settings.hub, settings.oidc

try:
    secrets = SecretFiles.from_environment()
    # Access rechecks need encrypted sign-in state. The first key encrypts, and the others still decrypt.
    c.CryptKeeper.keys = secrets.lines("crypt-keys")
    c.JupyterHub.cookie_secret = bytes.fromhex(secrets.get("cookie-secret"))
    c.ConfigurableHTTPProxy.auth_token = secrets.get("proxy-token")
    c.StatsforgeAuthenticator.client_secret = secrets.get("oidc-client-secret")
    gateway_token = secrets.get("gateway-token")
    if not hub["database_url"]:
        raise SecretError("Set hub.database_url in the settings file.")
    database_url = with_password(hub["database_url"], lambda: secrets.get("hub-database-password"))
except SecretError as error:
    raise SystemExit(str(error)) from None
except ValueError:
    raise SystemExit("The 'cookie-secret' secret isn't hexadecimal. Make one with `openssl rand -hex 32`.") from None
c.StatsforgeAuthenticator.read_client_secret = lambda: secrets.get("oidc-client-secret")

# Hub
c.JupyterHub.bind_url = hub.get("bind_url", f"http://:{WEB_PORT}")
internal_port = hub.get("internal_port", HUB_PORT)  # sessions talk to the hub here
c.JupyterHub.hub_port = internal_port
c.ConfigurableHTTPProxy.api_url = f"http://127.0.0.1:{hub.get('proxy_api_port', PROXY_API_PORT)}"
c.JupyterHub.db_url = in_schema(database_url, hub["db_schema"])
check_schema(c.JupyterHub.db_url, hub["db_schema"])
c.JupyterHub.allow_named_servers = True
c.JupyterHub.named_server_limit_per_user = hub.get("sessions_per_user", 4)
c.JupyterHub.cleanup_servers = hub.get("stop_sessions_on_exit", False)

# Sign-in
c.JupyterHub.authenticator_class = StatsforgeAuthenticator
c.StatsforgeAuthenticator.client_id = oidc["client_id"]
c.StatsforgeAuthenticator.oauth_callback_url = hub["public_url"].rstrip("/") + "/hub/oauth_callback"
c.StatsforgeAuthenticator.authorize_url = oidc["authorize_url"]
c.StatsforgeAuthenticator.token_url = oidc["token_url"]
c.StatsforgeAuthenticator.userdata_url = oidc["userinfo_url"]
c.StatsforgeAuthenticator.username_claim = oidc.get("username_claim", "sub")
c.StatsforgeAuthenticator.scope = oidc.get("scopes", ["openid", "profile"])
c.StatsforgeAuthenticator.entitlements_claim = oidc.get("entitlements_claim", "entitlements")
c.StatsforgeAuthenticator.entitlements = settings.entitlements
c.StatsforgeAuthenticator.login_service = oidc.get("title", "single sign-on")

# Access is rechecked on a timer and before each launch, and stale access is refused.
c.Authenticator.manage_groups = True
c.Authenticator.enable_auth_state = True
c.Authenticator.auth_refresh_age = hub.get("recheck_access_seconds", 300)
c.Authenticator.refresh_pre_spawn = True
c.Authenticator.auth_refresh_strict = True

# The data gateway asks the hub who is calling and which team their session belongs to.
c.JupyterHub.services = [{"name": "data-gateway", "api_token": gateway_token}]
c.JupyterHub.load_roles = [
    {"name": "data-gateway", "scopes": ["read:users:groups", "read:servers"], "services": ["data-gateway"]}
]

# Sessions
c.Spawner.options_form = make_options_form(settings)
c.Spawner.options_from_form = options_from_form
c.Spawner.apply_user_options = make_apply_user_options(settings)
c.Spawner.default_url = "/lab"

target = hub.get("spawner", "local")
if target == "local":
    from statsforge_spawners.local import LocalTeamSpawner

    if hub.get("allow_insecure_local_sessions") is not True:
        raise SystemExit("The local spawner has no isolation between teams. Use it for development only.")
    c.JupyterHub.spawner_class = LocalTeamSpawner
    c.LocalTeamSpawner.data_dir = str((settings.path.parent / hub.get("data_dir", ".dev")).resolve())
    c.LocalTeamSpawner.environments_dir = str(
        (settings.path.parent / hub.get("environments_dir", ".pixi/envs")).resolve()
    )
elif target == "kubernetes":
    from statsforge_spawners.kubernetes import TeamKubeSpawner

    c.JupyterHub.spawner_class = TeamKubeSpawner
    c.JupyterHub.hub_bind_url = f"http://:{internal_port}"
    c.JupyterHub.hub_connect_url = settings.kubernetes.get("hub_url", f"http://statsforge:{HUB_PORT}")
    c.ConfigurableHTTPProxy.should_start = False
    c.ConfigurableHTTPProxy.api_url = settings.kubernetes.get("proxy_api_url", f"http://127.0.0.1:{PROXY_API_PORT}")
else:
    raise SystemExit(f"Unknown spawner {target!r}. Use 'local' or 'kubernetes'.")

config_dir = Path(os.environ.get("STATSFORGE_RUN_DIR", "."))
c.ConfigurableHTTPProxy.pid_file = str(config_dir / "proxy.pid")
