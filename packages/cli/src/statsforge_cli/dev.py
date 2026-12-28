"""Run all of Statsforge on one computer: PostgreSQL, a test IdP, the hub, its proxy and the data gateway."""

import asyncio
import contextlib
import os
import shutil
import signal
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlsplit

from . import devidp
from .localdb import HUB, READER, WRITER, LocalDatabase, secret
from .project import ProjectError

HUB_SECRETS = {"JUPYTERHUB_CRYPT_KEY", "STATSFORGE_OIDC_CLIENT_SECRET", "STATSFORGE_DB_URL"}
RELOADED = {"hub": ("statsforge_hub", "statsforge_spawners"), "gateway": ("statsforge_hub", "statsforge_gateway")}
RELOADED["packages"] = RELOADED["gateway"]


def say(message: str):
    print(f"[statsforge] {message}", flush=True)


class Project:
    def __init__(self, root: Path):
        from statsforge_hub.settings import (
            GATEWAY_PORT,
            HUB_PORT,
            PACKAGES_PORT,
            PROXY_API_PORT,
            SettingsError,
            load_settings,
        )

        self.root, self.run = root, root / ".dev" / "run"
        try:
            self.settings = load_settings(root / "statsforge.toml")
        except SettingsError as error:
            raise ProjectError(f"statsforge.toml: {error}") from None
        hub = self.settings.hub
        self.public_url = hub["public_url"].rstrip("/")
        self.idp_url = self.settings.oidc["authorize_url"].removesuffix("/authorize")
        self.hub_port = hub.get("internal_port", HUB_PORT)
        self.data_port = self.settings.data.get("port", GATEWAY_PORT)
        self.packages_port = self.settings.package_gateway.get("port", PACKAGES_PORT)
        self.database = LocalDatabase(root, self.settings.dev.get("database_port", 5433))
        # A developer can use another server instead by setting these addresses.
        self.own_database = bool(os.environ.get("STATSFORGE_DATABASE_READ_URL"))
        self.ports = {
            "the web page": urlsplit(self.public_url).port,
            "the proxy": hub.get("proxy_api_port", PROXY_API_PORT),
            "the hub": self.hub_port,
            "the data gateway": self.data_port,
            "the package gateway": self.packages_port,
            "the test sign-in": urlsplit(self.idp_url).port,
        }
        if not self.own_database:
            self.ports["PostgreSQL"] = self.database.port

    def prepare_database(self):
        teams = [team for organization in self.settings.organizations.values() for team in organization.teams.values()]
        schemas = {library["schema"] for team in teams for library in team.libraries.values() if "schema" in library}
        self.database.start()
        self.database.prepare(self.settings.hub["db_schema"], schemas, self.root / "examples" / "database")

    def processes(self) -> list:
        """Everything this copy of Statsforge started, found by its settings file or its home folder."""
        import psutil

        settings, homes = str(self.root / "statsforge.toml"), str(self.root / ".dev" / "sessions") + os.sep
        mine = {os.getpid(), *(parent.pid for parent in psutil.Process().parents())}
        found = []
        for process in psutil.process_iter():
            try:
                environment = process.environ()
            except psutil.Error, OSError:
                continue
            ours = environment.get("STATSFORGE_SETTINGS") == settings or environment.get("HOME", "").startswith(homes)
            if ours and process.pid not in mine:
                found.append(process)
        return found


def _free(port: int) -> bool:
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def setup(root: Path, all_packs: bool = False):
    project = Project(root)
    if project.processes():
        raise ProjectError("Statsforge is running. Run `pixi run stop`, then set up again.")
    packs = project.settings.packs.values()
    environments = [pack.environment for pack in packs if all_packs or pack.name == "data-science"]
    for environment in ["postgres17", *environments]:
        say(f"Installing {environment}")
        command = ["pixi", "install", "--locked", "--manifest-path", str(root / "pixi.toml"), "-e", environment]
        if subprocess.run(command).returncode:
            raise ProjectError(f"The {environment} environment didn't install. The message above says why.")
    if not project.own_database:
        say("Preparing PostgreSQL")
        try:
            project.prepare_database()
        finally:
            project.database.stop()
    say("Ready. Start everything with: pixi run dev")


def _main_process(project: Project):
    """The running `statsforge dev`, if there is one. It stops everything else in the right order."""
    import psutil

    try:
        process = psutil.Process(int((project.run / "dev.pid").read_text()))
        return process if "dev" in process.cmdline() and process.pid != os.getpid() else None
    except psutil.Error, OSError, ValueError:
        return None


def stop(root: Path) -> bool:
    import psutil

    project = Project(root)
    main = _main_process(project)
    if main:
        main.terminate()
        psutil.wait_procs([main], timeout=60)
    # Anything still here was left behind by a crash. The database goes last, because the others use it.
    left = [process for process in project.processes() if not process.name().startswith("postgres")]
    for process in left:
        with contextlib.suppress(psutil.Error):
            process.terminate()
    for process in psutil.wait_procs(left, timeout=10)[1]:
        process.kill()
    database = project.database.installed and project.database.running
    if database:
        project.database.stop()
    return bool(main or left or database)


def reset(root: Path):
    stop(root)
    shutil.rmtree(root / ".dev", ignore_errors=True)


def _modified(packages) -> float:
    folders = [Path(str(files(package))) for package in packages]
    return max(file.stat().st_mtime for folder in folders for file in folder.rglob("*.py"))


async def _healthy(url: str, process) -> bool:
    def ask():
        try:
            with urllib.request.urlopen(url, timeout=2) as answer:  # noqa: S310
                return answer.status == 200
        except urllib.error.URLError, OSError:
            return False

    for _ in range(120):
        if process.returncode is not None:
            return False
        if await asyncio.to_thread(ask):
            return True
        await asyncio.sleep(0.5)
    return False


def _check(project: Project):
    if project.processes():
        raise ProjectError("Statsforge is already running, or part of it was left behind. Run `pixi run stop` first.")
    environments = project.root / ".pixi" / "envs"
    if not (environments / "data-science" / "bin" / "jupyterhub-singleuser").exists():
        raise ProjectError("This copy isn't set up yet. Run `pixi run setup` first.")
    if not project.own_database and not project.database.installed:
        raise ProjectError("PostgreSQL isn't installed. Run `pixi run setup` first.")
    for name, port in project.ports.items():
        if not _free(port):
            raise ProjectError(
                f"Port {port}, for {name}, is used by another program. Stop that program, or change the port in "
                "statsforge.toml."
            )


async def _serve(project: Project, reload: bool) -> int:
    run = project.run
    env = {
        **os.environ,
        "STATSFORGE_SETTINGS": str(project.root / "statsforge.toml"),
        "STATSFORGE_RUN_DIR": str(run),
        "STATSFORGE_OIDC_CLIENT_SECRET": devidp.CLIENT_SECRET,
        "STATSFORGE_DATA_API_TOKEN": secret(run / "data_token"),
        "JUPYTERHUB_CRYPT_KEY": secret(run / "crypt_key"),
    }
    if project.own_database:
        env.setdefault("STATSFORGE_DB_URL", f"sqlite:///{run / 'jupyterhub.sqlite'}")
    else:
        say("Starting PostgreSQL")
        project.prepare_database()
        env["STATSFORGE_DB_URL"] = project.database.url(HUB, "+psycopg2")
        env["STATSFORGE_DATABASE_READ_URL"] = project.database.url(READER)
        env["STATSFORGE_DATABASE_WRITE_URL"] = project.database.url(WRITER)

    # Each part gets only the secrets it needs: the hub never sees team data, or the gateway the IdP.
    hub_env = {name: value for name, value in env.items() if not name.startswith("STATSFORGE_DATABASE_")}
    gateway_env = {name: value for name, value in env.items() if name not in HUB_SECRETS}
    gateway_env["STATSFORGE_HUB_API_URL"] = f"http://127.0.0.1:{project.hub_port}/hub/api"
    packages_env = {name: value for name, value in gateway_env.items() if "DATABASE" not in name}
    packages_env["STATSFORGE_SOURCE_SECRETS"] = str(project.root / ".dev" / "secrets" / "sources")
    config = str(files("statsforge_hub") / "jupyterhub_config.py")
    commands = {
        "hub": ((sys.executable, "-m", "jupyterhub", "-f", config), hub_env, f"{project.public_url}/hub/health"),
        "gateway": (
            (sys.executable, "-m", "statsforge_gateway.server"),
            gateway_env,
            f"http://127.0.0.1:{project.data_port}/health",
        ),
        "packages": (
            (sys.executable, "-m", "statsforge_gateway.packages"),
            packages_env,
            f"http://127.0.0.1:{project.packages_port}/health",
        ),
    }

    async def start(name):
        command, environment, _ = commands[name]
        return await asyncio.create_subprocess_exec(*command, env=environment, cwd=run)

    async def end(process):
        if process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), 30)
            except TimeoutError:
                process.kill()
                await process.wait()

    stopping = asyncio.Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(name, stopping.set)

    idp = devidp.serve(project.idp_url, f"{project.public_url}/hub/oauth_callback", project.root / ".dev/users.json")
    running = {name: await start(name) for name in commands}
    changed = {name: _modified(RELOADED[name]) for name in commands}
    try:
        healthy = [await _healthy(commands[name][2], running[name]) for name in commands]
        if not stopping.is_set() and all(healthy):
            say(f"Ready at {project.public_url}. Press Ctrl+C to stop.")
        while not stopping.is_set():
            for name, process in running.items():
                if process.returncode is not None:
                    say(f"The {name} stopped with code {process.returncode}. The messages above say why.")
                    return process.returncode or 1
                if reload and (latest := _modified(RELOADED[name])) != changed[name]:
                    say(f"Code changed. Restarting the {name}")
                    changed[name] = latest
                    await end(process)
                    running[name] = await start(name)
            try:
                await asyncio.wait_for(stopping.wait(), 1)
            except TimeoutError:
                continue
        return 0
    finally:
        say("Stopping")
        for process in reversed(running.values()):
            await end(process)
        idp.stop()


def dev(root: Path, reload: bool = False) -> int:
    project = Project(root)
    _check(project)
    project.run.mkdir(parents=True, exist_ok=True)
    (project.run / "dev.pid").write_text(str(os.getpid()))
    try:
        return asyncio.run(_serve(project, reload))
    finally:
        if not project.own_database:
            project.database.stop()
        (project.run / "dev.pid").unlink(missing_ok=True)
