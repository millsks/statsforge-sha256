"""Turn identity provider entitlements into team memberships.

By default an entitlement looks like ``statsforge:retail-banking:fraud-analytics:member``.
A site can change that pattern, or list its own names one by one. Every pattern starts with
a prefix that only Statsforge uses. Anything malformed is ignored, so a mistake in the IdP
can only remove access.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass

# "reader" can look at a team's shared data. "member" and "admin" can also change it.
ROLES = ("reader", "member", "admin")
WRITER_ROLES = ("member", "admin")

# No doubled hyphens: "--" separates organization from team in resource names,
# so allowing it here would let two different teams share one volume name.
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def is_slug(value: object) -> bool:
    return isinstance(value, str) and len(value) <= 40 and _SLUG.fullmatch(value) is not None


@dataclass(frozen=True, order=True)
class Membership:
    organization: str
    team: str
    role: str

    @property
    def key(self) -> str:
        return f"{self.organization}/{self.team}"


DEFAULT_PATTERN = "statsforge:{organization}:{team}:{role}"
_FIELDS = ("organization", "team", "role")


def _compile(pattern: str) -> re.Pattern:
    pieces = re.split(r"\{(\w+)\}", pattern)
    literals, fields = pieces[::2], pieces[1::2]
    if sorted(fields) != sorted(_FIELDS):
        raise ValueError("the pattern needs {organization}, {team} and {role}, each once")
    if not literals[0]:
        raise ValueError("the pattern must start with fixed text, so other applications' entitlements don't match")
    for between in literals[1:-1]:
        # With "-" between names, a-b-c could mean team c in a-b, or team b-c in a.
        if not re.search(r"[^A-Za-z0-9-]", between):
            raise ValueError("separate names with a character they can't contain, such as : or _")
    expression = re.escape(literals[0])
    for field, literal in zip(fields, literals[1:], strict=True):
        expression += f"(?P<{field}>[a-z0-9-]+){re.escape(literal)}"
    return re.compile(expression)


def parse_membership(value: object) -> Membership | None:
    """Read ``organization/team:role``, the form used in the settings file."""
    team, _, role = value.partition(":") if isinstance(value, str) else ("", "", "")
    organization, _, name = team.partition("/")
    if is_slug(organization) and is_slug(name) and role in ROLES:
        return Membership(organization, name, role)
    return None


class EntitlementRules:
    """How this site's IdP names team roles: one pattern, plus exact names that don't fit it."""

    def __init__(self, pattern: str = DEFAULT_PATTERN, names: dict[str, str] | None = None):
        self._pattern = _compile(pattern) if pattern else None
        self._names = {}
        for name, target in (names or {}).items():
            membership = parse_membership(target)
            if membership is None:
                raise ValueError(f"{name!r} must point to organization/team:role, with role {', '.join(ROLES)}")
            self._names[name] = membership
        if not self._pattern and not self._names:
            raise ValueError("set a pattern, or list entitlement names")

    @property
    def named(self) -> set[Membership]:
        return set(self._names.values())

    def _read(self, value: object) -> Membership | None:
        if not isinstance(value, str):
            return None
        if value in self._names:
            return self._names[value]
        match = self._pattern.fullmatch(value) if self._pattern else None
        return parse_membership("{organization}/{team}:{role}".format(**match.groupdict())) if match else None

    def parse(self, values: object) -> set[Membership]:
        if isinstance(values, str):
            values = [values]
        if not isinstance(values, Iterable) or isinstance(values, (bytes, dict)):
            return set()
        return {membership for value in values if (membership := self._read(value))}
