"""Real Pixi, the package gateway and a private conda channel that needs a password."""

import asyncio
import base64
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import tomllib
from pathlib import Path

import pytest

pytest.importorskip("aiohttp")

from statsforge_gateway.access import Caller
from statsforge_gateway.packages import SharedSecrets, make_app, make_client
from statsforge_hub.settings import load_settings
from statsforge_sas import projects, sources
from tornado import web
from tornado.httpserver import HTTPServer
from tornado.netutil import bind_sockets

ROOT = Path(__file__).parents[1]
FRAUD, CREDIT = "retail-banking/fraud-analytics", "commercial-banking/credit-risk"
SETTINGS = """
[package_gateway]
url = "{gateway}"
[package_sources.team-models]
kind = "conda"
url = "{upstream}/team-models"
sign_in = "shared"
username = "robot"
teams = ["retail-banking/fraud-analytics"]
[package_sources.licensed]
kind = "conda"
url = "{upstream}/licensed"
sign_in = "personal"
[projects]
channels = ["conda-forge"]
"""
PASSWORDS = {"team-models": "robot:shared-secret", "licensed": "ana:personal-secret"}
pytestmark = pytest.mark.skipif(not shutil.which("pixi"), reason="needs Pixi")


def package(name: str) -> bytes:
    """A tiny conda package with one text file."""
    text = f"from {name}".encode()
    record = {"_path": f"share/{name}.txt", "path_type": "hardlink", "sha256": hashlib.sha256(text).hexdigest()}
    index = {"name": name, "version": "1.0", "build": "0", "build_number": 0, "depends": [], "subdir": "noarch"}
    files = {
        "info/index.json": json.dumps(index).encode(),
        "info/paths.json": json.dumps({"paths": [record | {"size_in_bytes": len(text)}], "paths_version": 1}).encode(),
        f"share/{name}.txt": text,
    }
    result = io.BytesIO()
    with tarfile.open(fileobj=result, mode="w:bz2") as archive:
        for path, content in files.items():
            entry = tarfile.TarInfo(path)
            entry.size = len(content)
            archive.addfile(entry, io.BytesIO(content))
    return result.getvalue()


class PrivateChannel(web.RequestHandler):
    def get(self, channel, subdir, file):
        expected = "Basic " + base64.b64encode(PASSWORDS[channel].encode()).decode()
        if self.request.headers.get("Authorization") != expected:
            raise web.HTTPError(401)
        name = f"{channel}-tool"
        content = package(name)
        if file == "repodata.json":
            record = {"name": name, "version": "1.0", "build": "0", "build_number": 0, "depends": []}
            record |= {"subdir": "noarch", "sha256": hashlib.sha256(content).hexdigest(), "size": len(content)}
            packages = {f"{name}-1.0-0.tar.bz2": record} if subdir == "noarch" else {}
            self.finish({"info": {"subdir": subdir}, "packages": packages, "packages.conda": {}})
        elif file == f"{name}-1.0-0.tar.bz2" and subdir == "noarch":
            self.finish(content)
        else:
            raise web.HTTPError(404)

    head = get


class Hub:
    async def caller(self, token):
        return Caller("ana", token, True)  # in this test, the session token names its team


@pytest.mark.skipif(sys.platform == "win32", reason="sessions don't run on Windows")
def test_pixi_installs_from_private_channels(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setenv("RATTLER_AUTH_FILE", str(tmp_path / "pixi.json"))
    monkeypatch.setenv("PIXI_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(sources.getpass, "getpass", lambda prompt: "personal-secret")

    async def install(settings, name, team, source):
        """What new_project does, without Python, so nothing has to be downloaded from the internet."""
        options = settings.projects_for(settings.team(team))
        folder = tmp_path / name
        folder.mkdir()
        platform = tomllib.loads(projects._manifest(name, options, []))["workspace"]["platforms"][0]
        address = f"{settings.package_gateway['url']}/conda/{source}"
        (folder / "pixi.toml").write_text(
            f'[workspace]\nname = "{name}"\nchannels = ["{address}"]\nplatforms = ["{platform}"]\n'
            f'[dependencies]\n{source}-tool = "*"\n'
        )
        monkeypatch.setenv("STATSFORGE_PROJECTS", json.dumps(options))
        monkeypatch.setenv("JUPYTERHUB_API_TOKEN", team)
        sources.write_credentials()
        await asyncio.to_thread(projects._pixi, folder, "install")
        return (folder / f".pixi/envs/default/share/{source}-tool.txt").read_text(), folder

    async def scenario():
        sockets = [bind_sockets(0, "127.0.0.1") for _ in range(2)]
        upstream, gateway = (f"http://127.0.0.1:{found[0].getsockname()[1]}" for found in sockets)
        text = (ROOT / "statsforge.toml").read_text(encoding="utf-8").partition("# --- Packages")[0]
        text = text.replace("[hub]", f'[hub]\npacks_dir = "{(ROOT / "packs").as_posix()}"', 1)
        (tmp_path / "statsforge.toml").write_text(text + SETTINGS.format(upstream=upstream, gateway=gateway))
        settings = load_settings(tmp_path / "statsforge.toml")
        (tmp_path / "secrets").mkdir()
        (tmp_path / "secrets" / "team-models").write_text("shared-secret")

        async with make_client() as client:
            channel = web.Application([(r"/([a-z-]+)/([a-z0-9-]+)/(.+)", PrivateChannel)])
            application = make_app(settings, Hub(), SharedSecrets(tmp_path / "secrets"), client)
            for app, found in zip((channel, application), sockets, strict=True):
                HTTPServer(app).add_sockets(found)

            # The shared account, for the team that may use it.
            content, folder = await install(settings, "shared", FRAUD, "team-models")
            assert content == "from team-models-tool"
            for file in (folder / "pixi.lock", tmp_path / "pixi.json"):
                assert "shared-secret" not in file.read_text()

            # Another team is refused, even with the right address.
            with pytest.raises(sources.ProjectError, match="404"):
                await install(settings, "refused", CREDIT, "team-models")

            # A personal token, before and after saving it.
            with pytest.raises(sources.ProjectError, match="403"):
                await install(settings, "early", FRAUD, "licensed")
            sources.save_token("licensed", username="ana")
            content, folder = await install(settings, "personal", FRAUD, "licensed")
            assert content == "from licensed-tool"
            assert "personal-secret" not in (folder / "pixi.lock").read_text()

    (tmp_path / "home").mkdir()
    asyncio.run(scenario())
    assert os.stat(tmp_path / "pixi.json").st_mode & 0o077 == 0
