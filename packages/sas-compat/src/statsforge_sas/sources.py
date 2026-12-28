"""Package sources: what this team can use, and personal tokens for the ones that need them."""

import base64
import getpass
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit


class ProjectError(Exception):
    """A project couldn't be made. The message says why."""


def settings() -> dict:
    options = json.loads(os.environ.get("STATSFORGE_PROJECTS", "null"))
    if not options:
        raise ProjectError("Your organization has turned off projects. Ask an administrator for a pack instead.")
    return options


def _tokens_file() -> Path:
    return Path.home() / ".config" / "statsforge" / "tokens.json"


def _tokens() -> dict:
    try:
        return json.loads(_tokens_file().read_text())
    except OSError, ValueError:
        return {}


def _write_private(file: Path, content: dict):
    file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Written to one side first, so Pixi never reads half a file.
    handle, name = tempfile.mkstemp(dir=file.parent)  # only its owner can read it
    with os.fdopen(handle, "w") as stream:
        json.dump(content, stream)
    os.replace(name, file)


def write_credentials():
    """Give Pixi what it needs to sign in to the package gateway. JupyterLab runs this when it starts."""
    options = json.loads(os.environ.get("STATSFORGE_PROJECTS", "null")) or {}
    file, token = os.environ.get("RATTLER_AUTH_FILE"), os.environ.get("JUPYTERHUB_API_TOKEN")
    if not (options.get("gateway") and file and token):
        return
    needed = {name for name, source in options["sources"].items() if source["personal"]}
    personal = {name: saved for name, saved in _tokens().items() if name in needed}
    password = base64.urlsafe_b64encode(json.dumps(personal).encode()).decode() if personal else ""
    host = urlsplit(options["gateway"]).hostname
    _write_private(Path(file), {host: {"BasicHTTP": {"username": token, "password": password}}})


def needs_token(source: str) -> bool:
    return settings()["sources"][source]["personal"] and source not in _tokens()


def package_sources():
    """The package sources this team can use, and whether they need your own token."""
    import pandas as pd

    saved = _tokens()
    rows = [
        {
            "source": name,
            "kind": source["kind"],
            "token": ("saved" if name in saved else "needed") if source["personal"] else "not needed",
            "address": source["address"],
        }
        for name, source in sorted(settings().get("sources", {}).items())
    ]
    return pd.DataFrame(rows, columns=["source", "kind", "token", "address"])


def save_token(source: str, username: str = ""):
    """Save your own token for a source. It asks for the token, so the token never appears in the notebook."""
    known = settings().get("sources", {})
    if source not in known:
        raise ProjectError(f"No package source {source!r} for this team. See package_sources().")
    if not known[source]["personal"]:
        raise ProjectError(f"{source!r} doesn't need your own token.")
    token = getpass.getpass(f"Token for {source}: ").strip()
    if not token:
        raise ProjectError("No token was entered. Nothing changed.")
    _write_private(_tokens_file(), _tokens() | {source: {"token": token, "username": username}})
    write_credentials()


def remove_token(source: str):
    """Forget your token for a source."""
    _write_private(_tokens_file(), {name: saved for name, saved in _tokens().items() if name != source})
    write_credentials()
