"""Connect the launch rules to JupyterHub's spawner hooks."""

import json
from html import escape

from jupyterhub import orm
from tornado import web

from .launch import LaunchDenied, available_teams, resolve_launch


def _groups(spawner):
    return [group.name for group in spawner.user.groups]


def _running_teams(spawner):
    """Teams of every other session that is running or starting."""
    others = spawner.db.query(orm.Spawner).filter(orm.Spawner.server_id.isnot(None))
    return [
        (other.user_options or {}).get("team")
        for other in others
        if other is not spawner.orm_spawner and (other.user_options or {}).get("team")
    ]


def make_options_form(settings):
    def options_form(spawner):
        teams = available_teams(settings, _groups(spawner))
        if not teams:
            return "<p>Your teams aren't set up yet. Ask a Statsforge administrator to add them.</p>"
        rows = []
        for index, team in enumerate(teams):
            organization = settings.organizations[team.organization]
            options = "".join(
                f'<option value="{escape(name)}">{escape(settings.packs[name].title)}</option>'
                for name in organization.packs
            )
            key = escape(team.key)
            rows.append(
                f'<div class="form-group mb-3"><label>'
                f'<input type="radio" name="team" value="{key}" {"checked" if index == 0 else ""}> '
                f"<strong>{escape(team.title)}</strong>, {escape(organization.title)}</label>"
                f'<select class="form-control" name="pack:{key}" '
                f'aria-label="Pack for {escape(team.title)}">{options}</select></div>'
            )
        return "<h2>Choose a team for this session</h2>" + "".join(rows)

    return options_form


def options_from_form(form):
    team = form.get("team", [""])[0]
    return {"team": team, "pack": form.get(f"pack:{team}", [""])[0]}


def make_apply_user_options(settings):
    # JupyterHub calls this for every start, including ones made through its API.
    def apply_user_options(spawner, user_options):
        try:
            launch = resolve_launch(
                settings,
                spawner.user.name,
                _groups(spawner),
                user_options or {},
                _running_teams(spawner),
            )
        except LaunchDenied as denied:
            spawner.log.warning("Launch denied for %s: %s", spawner.user.name, denied)
            error = web.HTTPError(403, str(denied))
            error.jupyterhub_message = str(denied)
            raise error from None
        audit = {
            "event": "session-start",
            "user": launch.username,
            "team": launch.team.key,
            "pack": f"{launch.pack.name}@{launch.pack.version}",
        }
        spawner.log.info("audit %s", json.dumps(audit))
        spawner.apply_launch(launch, settings)

    return apply_user_options
