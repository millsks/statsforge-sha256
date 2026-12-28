"""The ``statsforge`` command."""

import argparse
import asyncio
import os
import secrets
import signal
import sys
import tomllib
from importlib.resources import files
from pathlib import Path

from . import project

HUB_SECRETS = {"JUPYTERHUB_CRYPT_KEY", "STATSFORGE_OIDC_CLIENT_SECRET", "STATSFORGE_DB_URL"}


def _secret(path: Path) -> str:
    if not path.exists():
        path.touch(mode=0o600)
        path.write_text(secrets.token_hex(32))
    return path.read_text()


async def _dev(root: Path):
    from . import devidp

    run = root / ".dev" / "run"
    run.mkdir(parents=True, exist_ok=True)
    settings = tomllib.loads((root / "statsforge.toml").read_text())
    public_url = settings["hub"]["public_url"].rstrip("/")
    idp_url = settings["oidc"]["authorize_url"].removesuffix("/authorize")
    server = devidp.serve(idp_url, f"{public_url}/hub/oauth_callback", root / ".dev" / "users.json")

    env = {
        **os.environ,
        "STATSFORGE_SETTINGS": str(root / "statsforge.toml"),
        "STATSFORGE_RUN_DIR": str(run),
        "STATSFORGE_DB_URL": os.environ.get("STATSFORGE_DB_URL") or f"sqlite:///{run / 'jupyterhub.sqlite'}",
        "STATSFORGE_OIDC_CLIENT_SECRET": devidp.CLIENT_SECRET,
        "STATSFORGE_DATA_API_TOKEN": _secret(run / "data_token"),
        "JUPYTERHUB_CRYPT_KEY": _secret(run / "crypt_key"),
    }
    # Each part gets only the secrets it needs: the hub never sees the database, or the gateway the IdP.
    hub_env = {name: value for name, value in env.items() if not name.startswith("STATSFORGE_DATABASE_")}
    gateway_env = {name: value for name, value in env.items() if name not in HUB_SECRETS}
    gateway_env["STATSFORGE_HUB_API_URL"] = f"http://127.0.0.1:{settings['hub'].get('internal_port', 8081)}/hub/api"

    config = str(files("statsforge_hub") / "jupyterhub_config.py")
    hub = await asyncio.create_subprocess_exec(sys.executable, "-m", "jupyterhub", "-f", config, env=hub_env, cwd=run)
    gateway = None
    if env.get("STATSFORGE_DATABASE_READ_URL"):
        command = (sys.executable, "-m", "statsforge_gateway.server")
        gateway = await asyncio.create_subprocess_exec(*command, env=gateway_env, cwd=run)
    else:
        print("Set STATSFORGE_DATABASE_READ_URL to use database libraries.", flush=True)
    loop = asyncio.get_running_loop()
    for name in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(name, lambda: hub.returncode is None and hub.terminate())
    print(f"\nStatsforge is starting at {public_url}. Press Ctrl+C to stop.\n", flush=True)
    code = await hub.wait()
    if gateway and gateway.returncode is None:
        gateway.terminate()
        await gateway.wait()
    server.stop()
    return max(code, 0)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="statsforge")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("dev", help="run the hub on this machine with a test IdP")

    foundry = commands.add_parser("foundry", help="create and build packs").add_subparsers(dest="action", required=True)
    new = foundry.add_parser("new", help="create a pack")
    new.add_argument("name")
    new.add_argument("dependencies", nargs="*", help="packages to include, such as xgboost or 'polars=1.*'")
    foundry.add_parser("build", help="lock, install and check a pack").add_argument("name")

    pack = commands.add_parser("pack", help="manage finished packs").add_subparsers(dest="action", required=True)
    pack.add_parser("list", help="show packs and whether they are enabled")
    add = pack.add_parser("add", help="enable a pack")
    add.add_argument("name")
    add.add_argument("--org", help="also allow it for this organization")

    args = parser.parse_args(argv)
    try:
        root = project.find_root()
        if args.command == "dev" and sys.platform == "win32":
            raise project.ProjectError("The hub doesn't run on Windows. Use WSL 2; see docs/guides/development.md.")
        if args.command == "dev":
            return asyncio.run(_dev(root))
        if args.command == "foundry" and args.action == "new":
            folder = project.new_pack(root, args.name, args.dependencies)
            print(f"Created {folder.relative_to(root)}. Next: statsforge foundry build {args.name}")
        elif args.command == "foundry":
            project.build_pack(root, args.name)
            print(f"Built {args.name}. Next: statsforge pack add {args.name} --org <organization>")
        elif args.action == "list":
            for name, version, enabled in project.list_packs(root):
                print(f"{name:24} {version:10} {'enabled' if enabled else 'not enabled'}")
        else:
            project.add_pack(root, args.name, args.org)
            print(f"Enabled {args.name}. Restart the hub to apply it.")
    except project.ProjectError as error:
        print(f"statsforge: {error}", file=sys.stderr)
        return 1
    return 0
