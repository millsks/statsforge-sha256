import copy
from pathlib import Path

import pytest
from statsforge_gateway.access import AccessDenied, Caller, decide, find_target
from statsforge_hub.settings import load_settings

FRAUD, CREDIT = "retail-banking/fraud-analytics", "commercial-banking/credit-risk"
IDENTITY = {"kind": "user", "name": "ana", "scopes": ["access:servers!server=ana/", "users:activity!user=ana"]}
USER = {
    "name": "ana",
    "groups": [FRAUD, f"{FRAUD}:member"],
    "servers": {"": {"ready": True, "stopped": False, "pending": None, "user_options": {"team": FRAUD}}},
}


def changed(source, **changes):
    result = copy.deepcopy(source)
    result.update(changes)
    return result


def server(**changes):
    return changed(USER, servers={"": changed(USER["servers"][""], **changes)})


def test_a_running_session_is_accepted():
    assert decide(IDENTITY, USER) == Caller("ana", FRAUD, True)


def test_readers_cannot_write():
    assert decide(IDENTITY, changed(USER, groups=[FRAUD, f"{FRAUD}:reader"])).can_write is False
    # A writer role somewhere else doesn't count.
    assert decide(IDENTITY, changed(USER, groups=[FRAUD, f"{CREDIT}:member"])).can_write is False


@pytest.mark.parametrize(
    ("identity", "user"),
    [
        (changed(IDENTITY, kind="service"), USER),
        (changed(IDENTITY, scopes=[]), USER),
        (changed(IDENTITY, scopes=["access:servers!user=ana"]), USER),
        (changed(IDENTITY, scopes=["access:servers"]), USER),
        (changed(IDENTITY, scopes=[*IDENTITY["scopes"], "access:servers!server=ana/other"]), USER),
        (changed(IDENTITY, scopes=["access:servers!server=ben/"]), USER),
        (changed(IDENTITY, scopes=["access:servers!server=ana/missing"]), USER),
        (IDENTITY, changed(USER, name="ben")),
        (IDENTITY, changed(USER, groups=[])),
        (IDENTITY, changed(USER, groups=[CREDIT, f"{FRAUD}:member"])),
        (IDENTITY, changed(USER, servers=None)),
        (IDENTITY, server(stopped=True)),
        (IDENTITY, server(ready=False, pending="stop")),
        (IDENTITY, server(user_options={"team": CREDIT})),
        (IDENTITY, server(user_options=None)),
        (IDENTITY, server(user_options={"team": ["x"]})),
        ({}, {}),
    ],
)
def test_anything_else_is_refused(identity, user):
    with pytest.raises(AccessDenied):
        decide(identity, user)


def test_libraries_belong_to_teams():
    settings = load_settings(Path(__file__).parents[3] / "statsforge.toml")
    assert find_target(settings, Caller("ana", FRAUD, True), "warehouse").schema == "fraud"
    assert find_target(settings, Caller("ben", CREDIT, False), "warehouse").schema == "credit"
    assert find_target(settings, Caller("ben", CREDIT, False), "warehouse").can_write is False
    for name in ("fraud", "missing", "credit", ""):
        with pytest.raises(AccessDenied):
            find_target(settings, Caller("ana", FRAUD, True), name)
