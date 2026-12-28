import pytest
from statsforge_hub.claims import EntitlementRules, Membership


def test_reads_a_membership():
    found = EntitlementRules().parse(["statsforge:retail-banking:fraud-analytics:member"])
    assert found == {Membership("retail-banking", "fraud-analytics", "member")}
    assert found.pop().key == "retail-banking/fraud-analytics"


@pytest.mark.parametrize(
    "value",
    [
        None,
        42,
        {},
        [None, 3],
        "",
        "other:org:team:member",
        "statsforge:org:team",
        "statsforge:org:team:owner",
        "statsforge:org:team:member:extra",
        "statsforge:Org:team:member",
        "statsforge:org/x:team:member",
        "statsforge:..:team:member",
        "statsforge:a--b:team:member",
        "statsforge:org:team\n:member",
        "statsforge:" + "a" * 41 + ":team:member",
    ],
)
def test_ignores_anything_malformed(value):
    assert EntitlementRules().parse(value) == set()


FRAUD = Membership("retail-banking", "fraud-analytics", "reader")


@pytest.mark.parametrize(
    ("pattern", "value"),
    [
        ("sf/{team}@{organization}#{role}", "sf/fraud-analytics@retail-banking#reader"),
        ("APP_SF_{organization}_{team}_{role}", "APP_SF_retail-banking_fraud-analytics_reader"),
        ("cn=sf.{organization}.{team}.{role},ou=x", "cn=sf.retail-banking.fraud-analytics.reader,ou=x"),
    ],
)
def test_other_patterns(pattern, value):
    rules = EntitlementRules(pattern)
    assert rules.parse([value]) == {FRAUD}
    assert rules.parse([value + "x", "x" + value, value.upper(), "statsforge:a:b:member"]) == set()


@pytest.mark.parametrize(
    "pattern",
    [
        "sf-{organization}-{team}-{role}",
        "sf:{organization}{team}:{role}",
        "sf:{organization}:{team}",
        "sf:{organization}:{team}:{role}:{role}",
        "sf:{organization}:{team}:{owner}",
        "{organization}:{team}:{role}",
        "",
    ],
)
def test_ambiguous_patterns_are_refused(pattern):
    with pytest.raises(ValueError):
        EntitlementRules(pattern)


def test_listed_names():
    names = {"CN=APP-FRAUD-RO,OU=Groups": "retail-banking/fraud-analytics:reader"}
    for rules in (EntitlementRules(names=names), EntitlementRules("", names)):
        assert rules.parse(["CN=APP-FRAUD-RO,OU=Groups", "CN=APP-FRAUD,OU=Groups"]) == {FRAUD}
    for bad in ("retail-banking/fraud-analytics", "retail-banking:fraud:reader", "a/b:owner", "", None):
        with pytest.raises(ValueError):
            EntitlementRules(names={"x": bad})
