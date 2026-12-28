import asyncio
import base64
import gzip
import json
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

pytest.importorskip("aiohttp")

import aiohttp
from statsforge_gateway.access import AccessDenied, Caller
from statsforge_gateway.packages import SharedSecrets, SourceError, follow, make_app, make_client
from statsforge_hub.settings import SettingsError, load_settings
from tornado import web
from tornado.httpserver import HTTPServer
from tornado.testing import bind_unused_port

ROOT = Path(__file__).parents[3]
FRAUD, CREDIT = "retail-banking/fraud-analytics", "commercial-banking/credit-risk"
SOURCES = """
[package_gateway]
url = "http://gateway:8083"

[package_sources.internal]
kind = "conda"
url = "{upstream}/conda/internal"
sign_in = "shared"

[package_sources.fraud-only]
kind = "conda"
url = "{upstream}/conda/fraud"
sign_in = "shared"
username = "robot"
teams = ["retail-banking/fraud-analytics"]

[package_sources.licensed]
kind = "conda"
url = "{upstream}/conda/licensed"
sign_in = "personal"

[package_sources.artifactory]
kind = "pypi"
url = "{upstream}/artifactory/api/pypi/python/simple"
sign_in = "shared"
username = "robot"

[package_sources.python]
kind = "pypi"
url = "{upstream}/pypi/python/simple"
sign_in = "shared"
files = ["{storage}/shared"]
"""


def settings_file(folder, extra):
    text = (ROOT / "statsforge.toml").read_text(encoding="utf-8").partition("# --- Packages")[0]
    text = text.replace("[hub]", f'[hub]\npacks_dir = "{(ROOT / "packs").as_posix()}"', 1)
    (folder / "statsforge.toml").write_text(text + extra, encoding="utf-8")
    return load_settings(folder / "statsforge.toml")


class Hub:
    callers = {"ana-token": Caller("ana", FRAUD, True), "ben-token": Caller("ben", CREDIT, True)}

    async def caller(self, token):
        if token not in self.callers:
            raise AccessDenied(401, "Your sign-in has expired.")
        return self.callers[token]


class Upstream(web.RequestHandler):
    def initialize(self, seen, storage):
        self.seen, self.storage = seen, storage

    def get(self, path):
        self.seen.append((path, self.request.headers.get("Authorization")))
        assert self.request.headers["X-JFrog-Download-Redirect-To"] == "None"
        if path == "conda/internal/noarch/moved.conda":
            return self.redirect(f"{self.storage}/shared/moved.conda")
        if path == "conda/internal/noarch/signed.conda":
            return self.redirect("/storage/a%2Bb?signature=x%2Fy%252Bz%3D&name=a+b")
        if path.startswith("storage/"):
            return self.finish(self.request.uri)
        if path == "artifactory/api/pypi/python/simple/torch/":
            # Artifactory's layout: links are relative to the repository, and + is encoded.
            self.set_header("Content-Type", "text/html")
            link = "../../packages/packages/ab/cd/torch-2.2.2%2Bcpu-cp314-none-any.whl#sha256=abc"
            return self.finish(f'<a href="{link}" rel="internal">torch-2.2.2+cpu-cp314-none-any.whl</a><br/>')
        if path == "conda/internal/noarch/refused.conda":
            raise web.HTTPError(401)
        if path == "pypi/python/simple/demo/":
            files = [
                {"filename": "demo-1.whl", "url": "../../packages/demo-1.whl#sha256=abc", "hashes": {"sha256": "abc"}},
                {"filename": "demo-2.whl", "url": f"{self.storage}/shared/demo-2.whl"},
                {"filename": "demo-3.whl", "url": f"{self.storage}/private/demo-3.whl"},
                {"filename": "demo-4.whl", "url": "../../../other/demo-4.whl"},
            ]
            self.set_header("Content-Type", "application/vnd.pypi.simple.v1+json")
            return self.finish(json.dumps({"name": "demo", "files": files}))
        if path == "pypi/python/simple/page/":
            self.set_header("Content-Type", "text/html")
            self.set_header("Content-Encoding", "gzip")
            link = "../../packages/page-1.whl#sha256=abc"
            other = f'<a href="{self.storage}/private/page-2.whl">page-2.whl</a>'
            first = f'<a href="{link}" data-requires-python="&gt;=3" onclick="x">page-1.whl</a>'
            return self.finish(gzip.compress(f"{first}{other}".encode()))
        return self.finish(f"contents of {path}")

    head = get


@asynccontextmanager
async def running(folder):
    seen, stored, servers, addresses = [], [], [], []
    for _ in range(3):
        socket, port = bind_unused_port()
        servers.append(socket)
        addresses.append(f"http://127.0.0.1:{port}")
    upstream, storage, gateway = addresses
    settings = settings_file(folder, SOURCES.format(upstream=upstream, storage=storage))
    secrets = folder / "secrets"
    secrets.mkdir()
    for name in ("internal", "fraud-only", "python", "artifactory"):
        (secrets / name).write_text(f"{name}-secret\n")
    async with make_client() as client, aiohttp.ClientSession(trust_env=False) as browser:
        apps = [
            web.Application([(r"/(.*)", Upstream, {"seen": seen, "storage": storage})]),
            web.Application([(r"/(.*)", Upstream, {"seen": stored, "storage": storage})]),
            make_app(settings, Hub(), SharedSecrets(secrets), client),
        ]
        running_servers = [HTTPServer(app) for app in apps]
        for server, socket in zip(running_servers, servers, strict=True):
            server.add_socket(socket)

        async def get(path, token="ana-token", personal=None, method="GET"):  # noqa: S107
            password = base64.urlsafe_b64encode(json.dumps(personal).encode()).decode() if personal else ""
            headers = {"Authorization": basic(token, password)} if token else {}
            address = aiohttp.client.URL(gateway + path, encoded=True)
            async with browser.request(method, address, headers=headers) as answer:
                return answer.status, (await answer.read()).decode()

        get.seen, get.stored, get.secrets = seen, stored, secrets
        yield get
        for server in running_servers:
            server.stop()


def check(folder, scenario):
    async def go():
        async with running(folder) as get:
            await scenario(get)

    asyncio.run(go())


def basic(username, password):
    return "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()


def test_the_gateway_adds_the_shared_account(tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")

    async def scenario(get):
        assert await get("/conda/internal/noarch/a-1-0.conda") == (200, "contents of conda/internal/noarch/a-1-0.conda")
        assert get.seen.pop() == ("conda/internal/noarch/a-1-0.conda", "Bearer internal-secret")
        assert (await get("/conda/fraud-only/noarch/repodata.json"))[0] == 200
        assert get.seen.pop()[1] == basic("robot", "fraud-only-secret")

        # A changed secret is used right away.
        (get.secrets / "internal").write_text("rotated")
        await get("/conda/internal/noarch/a-1-0.conda", method="HEAD")
        assert get.seen.pop()[1] == "Bearer rotated"
        (get.secrets / "internal").unlink()
        assert (await get("/conda/internal/noarch/a-1-0.conda"))[0] == 502
        assert not get.seen

    check(tmp_path, scenario)


def test_who_may_use_a_source(tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")

    async def scenario(get):
        path = "/conda/fraud-only/noarch/repodata.json"
        assert (await get(path, token="ben-token"))[0] == 404
        assert (await get("/conda/internal/noarch/repodata.json", token="ben-token"))[0] == 200
        assert (await get(path, token="wrong"))[0] == 401
        assert (await get(path, token=None))[0] == 401
        assert (await get("/pypi/internal/simple/demo/"))[0] == 404
        assert (await get("/conda/missing/noarch/repodata.json"))[0] == 404
        assert len(get.seen) == 1

    check(tmp_path, scenario)


def test_personal_tokens_go_only_to_their_own_source(tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")

    async def scenario(get):
        path = "/conda/licensed/noarch/repodata.json"
        status, message = await get(path)
        assert status == 403
        assert "save_token('licensed')" in message
        tokens = {"licensed": {"token": "mine", "username": "ana"}}
        assert (await get(path, personal=tokens))[0] == 200
        assert get.seen.pop()[1] == basic("ana", "mine")
        await get("/conda/internal/noarch/repodata.json", personal=tokens | {"internal": {"token": "mine"}})
        assert get.seen.pop()[1] == "Bearer internal-secret"
        assert (await get(path, personal={"licensed": {"token": "a\r\nX-Evil: 1"}}))[0] == 403
        assert not get.seen

    check(tmp_path, scenario)


@pytest.mark.parametrize(
    "path",
    [
        "/conda/internal/../licensed/x.conda",
        "/conda/internal/%2e%2e/licensed/x.conda",
        "/conda/internal/noarch/..%2f..%2flicensed/x",
        "/conda/internal/noarch/%252e%252e/x",
        "/conda/internal/noarch//x",
        "/conda/internal/noarch/a%0d%0ab",
        "/pypi/python/files/-/../../other/x.whl",
        "/pypi/python/files/example.com/x.whl",
        "/pypi/python/simple/../../other/",
        "/pypi/python/simple/demo/extra/x",
    ],
)
def test_addresses_cannot_leave_the_source(tmp_path, monkeypatch, path):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")

    async def scenario(get):
        assert (await get(path))[0] == 404
        assert not get.seen

    check(tmp_path, scenario)


def test_redirects_never_carry_the_credential_elsewhere(tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")

    async def scenario(get):
        # The other server isn't https, so the gateway doesn't follow at all.
        assert (await get("/conda/internal/noarch/moved.conda"))[0] == 502
        assert not get.stored
        status, message = await get("/conda/internal/noarch/refused.conda")
        assert status == 502
        assert "Tell an administrator" in message

    check(tmp_path, scenario)


def test_signed_addresses_are_not_changed(tmp_path, monkeypatch):
    """Storage services check a signature over the exact address, so re-encoding any of it breaks downloads."""
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")

    async def scenario(get):
        answer = await get("/conda/internal/noarch/signed.conda")
        assert answer == (200, "/storage/a%2Bb?signature=x%2Fy%252Bz%3D&name=a+b")

    check(tmp_path, scenario)


def test_artifactory_python_repository(tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")

    async def scenario(get):
        page = (await get("/pypi/artifactory/simple/torch/"))[1]
        path = "/pypi/artifactory/files/-/packages/packages/ab/cd/torch-2.2.2%2Bcpu-cp314-none-any.whl"
        assert f'href="http://gateway:8083{path}#sha256=abc"' in page
        get.seen.clear()
        assert (await get(path))[0] == 200
        found = "artifactory/api/pypi/python/packages/packages/ab/cd/torch-2.2.2+cpu-cp314-none-any.whl"
        assert get.seen == [(found, basic("robot", "artifactory-secret"))]

    check(tmp_path, scenario)


def test_where_a_credential_may_follow():
    start = "https://repo.example.com/conda/x.conda"
    assert follow(start, "/other/x.conda", "secret") == ("https://repo.example.com/other/x.conda", "secret")
    assert follow(start, "https://storage.example.com/x", "secret") == ("https://storage.example.com/x", None)
    assert follow(start, "https://repo.example.com:8443/x", "secret")[1] is None
    with pytest.raises(SourceError):
        follow(start, "http://repo.example.com/x", "secret")


def test_python_files_come_through_the_gateway(tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")

    async def scenario(get):
        files = json.loads((await get("/pypi/python/simple/demo/"))[1])["files"]
        assert [file["filename"] for file in files] == ["demo-1.whl", "demo-2.whl"]
        assert files[0]["url"] == "http://gateway:8083/pypi/python/files/-/packages/demo-1.whl#sha256=abc"
        get.seen.clear()
        for file in files:
            path = file["url"].removeprefix("http://gateway:8083").partition("#")[0]
            assert (await get(path))[0] == 200
        assert get.seen == [("pypi/python/packages/demo-1.whl", "Bearer python-secret")]
        assert get.stored == [("shared/demo-2.whl", None)]  # another server never gets the credential
        host = path.split("/")[4]
        assert (await get(f"/pypi/python/files/{host}/private/demo-3.whl"))[0] == 404

        page = (await get("/pypi/python/simple/page/"))[1]
        assert "files/-/packages/page-1.whl#sha256=abc" in page
        assert 'data-requires-python="&gt;=3"' in page
        assert "page-2" not in page
        assert "onclick" not in page

    check(tmp_path, scenario)


@pytest.mark.parametrize(
    "options",
    [
        'kind = "npm"\nurl = "https://x.example.com"',
        'kind = "conda"\nurl = "https://user:secret@x.example.com"',
        'kind = "conda"\nurl = "http://x.example.com"\nsign_in = "shared"',
        'kind = "conda"\nurl = "https://x.example.com"\nteams = ["no-such-team"]',
        'kind = "conda"\nurl = "https://x.example.com"\nteams = []',
        'kind = "conda"\nurl = "https://x.example.com"\npassword = "secret"',
    ],
)
def test_bad_sources_stop_the_hub(tmp_path, options):
    with pytest.raises(SettingsError, match="package_sources"):
        settings_file(tmp_path, f'[package_gateway]\nurl = "http://x"\n[package_sources.bad]\n{options}\n')
