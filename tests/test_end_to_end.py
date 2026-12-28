"""Run the real hub, proxy, test IdP and sessions, and try to cross team boundaries."""

import json
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import psutil
import psycopg
import pytest
import requests
from psycopg.conninfo import conninfo_to_dict

ROOT = Path(__file__).parents[1]
FRAUD, CREDIT = "retail-banking/fraud-analytics", "commercial-banking/credit-risk"
PACK = "data-science"

pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or not (ROOT / ".pixi/envs" / PACK / "bin/jupyterhub-singleuser").exists(),
    reason=f"needs Linux or macOS, and `pixi install -e {PACK}`",
)


@pytest.fixture(scope="module")
def site(tmp_path_factory, postgres):
    folder = tmp_path_factory.mktemp("site")
    for name in ("packs", "examples", ".pixi", "pixi.toml"):
        (folder / name).symlink_to(ROOT / name)
    settings = (ROOT / "statsforge.toml").read_text()
    settings = settings.replace(":8000", ":18000").replace(":8090", ":18090")
    settings = settings.replace(":8082", ":18082").replace("port = 8082", "port = 18082")
    fast = "recheck_access_seconds = 1\ninternal_port = 18081\nproxy_api_port = 18001"
    settings = settings.replace("recheck_access_seconds = 300", fast)
    # Use the test server the way someone with their own database would.
    settings = settings.replace("start_database = true", "start_database = false")
    passwords = {
        "statsforge_hub": (postgres[1], "hub/hub-database-password"),
        "statsforge_read": (postgres[0], "gateway/database-read-password"),
        "statsforge_write": (postgres[1], "gateway/database-write-password"),
    }
    for role, (address, file) in passwords.items():
        parts = conninfo_to_dict(address)
        server = f"postgresql://{parts['user']}@{parts['host']}:{parts['port']}/{parts['dbname']}"
        settings = settings.replace(f"postgresql://{role}@127.0.0.1:5433/statsforge", server)
        path = folder / ".dev" / "secrets" / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(parts["password"] + "\n")
    (folder / "statsforge.toml").write_text(settings)

    log = (folder / "log.txt").open("w")
    command = [sys.executable, "-c", "from statsforge_cli.main import main; raise SystemExit(main(['dev']))"]
    process = subprocess.Popen(command, cwd=folder, stdout=log, stderr=log)
    url = "http://127.0.0.1:18000"
    try:
        for _ in range(120):
            try:
                if requests.get(f"{url}/hub/health", timeout=2).ok:
                    break
            except requests.ConnectionError:
                pass
            time.sleep(0.5)
        else:
            pytest.fail((folder / "log.txt").read_text()[-3000:])
        yield url, folder
    finally:
        process.send_signal(signal.SIGTERM)
        try:
            process.wait(60)
        except subprocess.TimeoutExpired:
            process.kill()
        print((folder / "log.txt").read_text()[-3000:])


def sign_in(url, user):
    browser = requests.Session()
    page = browser.get(f"{url}/hub/oauth_login", timeout=30)
    return browser, browser.get(page.url + f"&user={user}", timeout=30)


def start(browser, url, user, team, name="", pack=PACK):
    path = f"{url}/hub/spawn/{user}" + (f"/{name}" if name else "")
    browser.get(path, timeout=30)
    form = {"team": team, f"pack:{team}": pack, "_xsrf": xsrf(browser, "/hub/")}
    response = browser.post(path, data=form, timeout=90, allow_redirects=False)
    if response.status_code != 302:
        return response
    base = f"{url}/user/{user}/" + (f"{name}/" if name else "")
    for _ in range(120):
        response = browser.get(base + "api/status", timeout=30)
        if response.ok and "application/json" in response.headers.get("Content-Type", ""):
            return base
        # The first visit to a session signs in to it through the hub.
        browser.get(base + "lab", timeout=30)
        time.sleep(0.5)
    raise AssertionError(f"The session never became ready: {response.status_code}")


def xsrf(browser, path):
    return next(cookie.value for cookie in browser.cookies if cookie.name == "_xsrf" and cookie.path == path)


def test_member_gets_a_working_session(site):
    url, folder = site
    browser, home = sign_in(url, "ana")
    assert "Fraud Analytics" in browser.get(f"{url}/hub/spawn", timeout=30).text
    assert "Credit Risk" not in browser.get(f"{url}/hub/spawn", timeout=30).text
    base = start(browser, url, "ana", FRAUD)
    assert isinstance(base, str), base.text
    names = {item["name"] for item in browser.get(base + "api/contents/", timeout=30).json()["content"]}
    assert names == {"home", "team"}

    # JupyterLab doesn't contact outside sites for news or updates.
    news = browser.get(base + "lab/api/news", timeout=30)
    update = browser.get(base + "lab/api/update", timeout=30)
    assert (news.json()["news"], update.json()["notification"]) == ([], None)

    assert set(json.loads(session_environment(folder, "ana", FRAUD)["STATSFORGE_LIBRARIES"])) == {"fraud", "warehouse"}
    code = "from statsforge_sas import lib; print(lib('fraud')['alerts'].read()['AMOUNT'].sum())"
    assert run_in_session(folder, "ana", FRAUD, code) == "1143.75"

    # Another signed-in user can't open it.
    other, _ = sign_in(url, "ben")
    for path in ("api/contents/", "lab"):
        response = other.get(base + path, timeout=30)
        assert response.status_code in (403, 404), (path, response.status_code)


def session_environment(folder, user, team):
    home = str(folder / ".dev/sessions" / user / team.replace("/", "--") / "home")
    for process in psutil.process_iter():
        try:
            environment = process.environ()
        except psutil.Error, OSError:
            continue
        if environment.get("HOME") == home:
            return environment
    raise AssertionError("No session process found")


def run_in_session(folder, user, team, code, **extra):
    """Run code the way a notebook in this session would, with exactly the environment it was given."""
    environment = {**session_environment(folder, user, team), **extra}
    python = Path(environment["PATH"].split(":")[0]) / "python"
    result = subprocess.run([python, "-c", code], env=environment, capture_output=True, text=True)
    return result.stdout.strip() or result.stderr.strip().splitlines()[-1]


SHOW = "from statsforge_sas import lib; w = lib('warehouse'); print(list(w))"
SAVE = """
import pandas as pd
from statsforge_sas import lib
print(lib("warehouse")["made"].save(pd.DataFrame({"n": [1]})))
"""


def test_claims_decide_database_access(site):
    url, folder = site
    ana, _ = sign_in(url, "ana")
    start(ana, url, "ana", FRAUD)
    ben, _ = sign_in(url, "ben")
    start(ben, url, "ben", CREDIT)
    fay, _ = sign_in(url, "fay")
    start(fay, url, "fay", FRAUD)

    # The same library name leads each team to its own schema.
    assert "Alerts" in run_in_session(folder, "ana", FRAUD, SHOW)
    assert run_in_session(folder, "ben", CREDIT, SHOW) == "['accounts']"

    # Members save, readers don't, and the reader sees what the member saved.
    assert run_in_session(folder, "ana", FRAUD, SAVE) == "1"
    assert "made" in run_in_session(folder, "fay", FRAUD, SHOW)
    assert "read this library but not change it" in run_in_session(folder, "fay", FRAUD, SAVE)
    assert "made" not in run_in_session(folder, "ben", CREDIT, SHOW)

    # Claiming another team in the environment changes nothing, and no password is there to find.
    fake = {"STATSFORGE_TEAM": CREDIT, "JUPYTERHUB_USER": "ben", "JUPYTERHUB_SERVER_NAME": "x"}
    assert "Alerts" in run_in_session(folder, "ana", FRAUD, SHOW, **fake)
    given = json.dumps(session_environment(folder, "ana", FRAUD))
    assert "sf_read" not in given and "sf_write" not in given and "DATABASE" not in given

    # A personal token isn't a session.
    referer = {"Referer": f"{url}/hub/home"}
    parameters = {"_xsrf": xsrf(ana, "/hub/")}
    made = ana.post(f"{url}/hub/api/users/ana/tokens", params=parameters, headers=referer, json={}, timeout=30)
    refused = run_in_session(folder, "ana", FRAUD, SHOW, JUPYTERHUB_API_TOKEN=made.json()["token"])
    assert "Only a Statsforge session" in refused
    assert "expired" in run_in_session(folder, "ana", FRAUD, SHOW, JUPYTERHUB_API_TOKEN="nonsense")


def test_no_process_has_a_secret_in_its_environment(site):
    """The proxy's own token is the one exception, because the proxy can't read a file."""
    _, folder = site
    files = {file for file in (folder / ".dev" / "secrets").rglob("*") if file.is_file()}
    secrets = {file.read_text().strip(): file.name for file in files}
    checked = 0
    for process in psutil.process_iter():
        try:
            environment, command = process.environ(), " ".join(process.cmdline())
        except psutil.Error, OSError:
            continue
        if environment.get("STATSFORGE_SETTINGS") != str(folder / "statsforge.toml"):
            continue
        checked += 1
        allowed = {"proxy-token"} if "configurable-http-proxy" in command else set()
        found = {
            name for value in (*environment.values(), command) for secret, name in secrets.items() if secret in value
        }
        assert found <= allowed, (command, found)
    assert checked >= 4  # the hub, its proxy and both gateways


def test_hub_tables_stay_in_the_app_schema(site, postgres, postgres_server):
    url, _ = site
    sign_in(url, "ana")
    with psycopg.connect(postgres_server) as connection:
        rows = connection.execute("SELECT schemaname FROM pg_tables WHERE tablename IN ('users', 'spawners')")
        assert {schema for (schema,) in rows} == {"statsforge"}
        assert connection.execute("SELECT count(*) FROM statsforge.users WHERE name = 'ana'").fetchone() == (1,)
    # The role that serves every read can't see them, whatever the gateway is asked to do.
    with psycopg.connect(postgres[0]) as connection, pytest.raises(psycopg.errors.InsufficientPrivilege):
        connection.execute("SELECT * FROM statsforge.users")


def test_a_forged_team_is_refused(site):
    url, _ = site
    browser, _ = sign_in(url, "ana")
    response = start(browser, url, "ana", CREDIT, name="forged")
    assert response.status_code == 403
    assert "have access to that team" in response.text

    # The same request through the API, which skips the form.
    response = browser.post(
        f"{url}/hub/api/users/ana/servers/forged",
        params={"_xsrf": xsrf(browser, "/hub/")},
        json={"team": CREDIT, "pack": PACK},
        headers={"Referer": f"{url}/hub/home"},
        timeout=30,
    )
    assert response.status_code == 403
    assert "have access to that team" in response.json()["message"]
    model = browser.get(f"{url}/hub/api/users/ana", headers={"Referer": f"{url}/hub/home"}, timeout=30).json()
    assert "forged" not in {name for name, server in model["servers"].items() if server["ready"]}


def test_no_entitlement_means_no_access(site):
    url, _ = site
    _, response = sign_in(url, "dee")
    assert response.status_code == 403


def test_a_team_that_is_not_set_up_waits(site):
    url, _ = site
    browser, _ = sign_in(url, "eli")
    page = browser.get(f"{url}/hub/spawn", timeout=30).text
    assert re.search("teams aren.{1,8}t set up yet", page)


def test_removing_a_role_stops_the_session(site):
    url, folder = site
    browser, _ = sign_in(url, "cam")
    credit = start(browser, url, "cam", CREDIT, name="credit")
    fraud = start(browser, url, "cam", FRAUD, name="fraud")
    assert isinstance(credit, str) and isinstance(fraud, str)

    given = session_environment(folder, "cam", CREDIT)
    gateway = f"{given['STATSFORGE_DATA_URL']}/v1/libraries/warehouse/tables"
    headers = {"Authorization": f"token {given['JUPYTERHUB_API_TOKEN']}"}
    assert requests.get(gateway, headers=headers, timeout=30).json() == {"tables": ["accounts"]}

    file = folder / ".dev" / "users.json"
    users = json.loads(file.read_text())
    users["cam"] = [grant for grant in users["cam"] if "credit-risk" not in grant]
    file.write_text(json.dumps(users))

    # The session is idle and nobody visits the hub. Using data is enough to trigger the recheck.
    time.sleep(12)
    requests.get(gateway, headers=headers, timeout=30)
    assert requests.get(gateway, headers=headers, timeout=30).status_code in (401, 403)

    for _ in range(40):
        time.sleep(1.1)
        model = browser.get(f"{url}/hub/api/users/cam", headers={"Referer": f"{url}/hub/home"}, timeout=30).json()
        running = {name for name, server in model["servers"].items() if server["ready"]}
        if running == {"fraud"}:
            break
    assert running == {"fraud"}
    assert start(browser, url, "cam", CREDIT, name="again").status_code == 403
