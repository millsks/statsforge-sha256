"""Check a running copy, started the way the README says. CI runs `setup` and `dev`, then this."""

import json
import os
import subprocess
from pathlib import Path

import pytest

URL = os.environ.get("STATSFORGE_QUICKSTART_URL")
ROOT = Path(__file__).parents[1]
FRAUD, CREDIT = "retail-banking/fraud-analytics", "commercial-banking/credit-risk"

pytestmark = pytest.mark.skipif(not URL, reason="set STATSFORGE_QUICKSTART_URL to check a running copy")


def helpers():
    from importlib.util import module_from_spec, spec_from_file_location

    spec = spec_from_file_location("end_to_end", Path(__file__).with_name("test_end_to_end.py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("user", "team", "saves"),
    [("ana", FRAUD, True), ("ben", CREDIT, True), ("cam", CREDIT, True), ("fay", FRAUD, False)],
)
def test_the_example_notebook_runs_for(user, team, saves):
    steps = helpers()
    browser, _ = steps.sign_in(URL, user)
    base = steps.start(browser, URL, user, team)
    assert isinstance(base, str), base.text

    environment = steps.session_environment(ROOT, user, team)
    notebook = Path(environment["HOME"]) / "getting-started.ipynb"
    python = Path(environment["PATH"].split(":")[0]) / "python"
    command = [python, "-m", "nbconvert", "--to", "notebook", "--execute", "--stdout", notebook]
    done = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-3000:]
    printed = json.dumps(json.loads(done.stdout)["cells"][-1]["outputs"])
    assert ("Rows saved: 1" if saves else "Not saved: You can read this library") in printed


def test_people_without_a_team():
    steps = helpers()
    _, refused = steps.sign_in(URL, "dee")
    assert refused.status_code == 403
    browser, _ = steps.sign_in(URL, "eli")
    assert "set up yet" in browser.get(f"{URL}/hub/spawn", timeout=30).text
