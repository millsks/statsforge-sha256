"""Read secrets from files: one folder for each process, and one file for each secret.

A file can change while the process runs, isn't passed on to child processes, and doesn't show
up in the environment that crash reports and debugging tools print.
"""

import os
from pathlib import Path

DEFAULT_FOLDER = "/etc/statsforge-secrets"

# Where these used to be. Leaving one set would mean a secret in the environment that does nothing.
MOVED = {
    "STATSFORGE_DB_URL": "hub.database_url in the settings file, and a file called hub-database-password",
    "STATSFORGE_OIDC_CLIENT_SECRET": "a file called oidc-client-secret",
    "STATSFORGE_DATA_API_TOKEN": "a file called gateway-token",
    "STATSFORGE_DATABASE_READ_URL": "data.database_read_url in the settings file, and a file called "
    "database-read-password",
    "STATSFORGE_DATABASE_WRITE_URL": "data.database_write_url in the settings file, and a file called "
    "database-write-password",
    "JUPYTERHUB_CRYPT_KEY": "a file called crypt-keys",
    "JPY_COOKIE_SECRET": "a file called cookie-secret",
}


class SecretError(Exception):
    pass


class SecretFiles:
    def __init__(self, folder: str | Path):
        self.folder = Path(folder)

    @classmethod
    def from_environment(cls) -> SecretFiles:
        for name, place in MOVED.items():
            if os.environ.get(name):
                raise SecretError(f"{name} is no longer used. Remove it, and use {place}. See docs/guides/secrets.md.")
        return cls(os.environ.get("STATSFORGE_SECRETS", DEFAULT_FOLDER))

    def get(self, name: str) -> str:
        """The secret as it is now. Call this each time it's needed, so a changed one is picked up."""
        path = self.folder / name
        try:
            value = path.read_text(encoding="utf-8").strip("\r\n")
        except FileNotFoundError:
            raise SecretError(f"There is no {name!r} secret. Expected a file at {path}.") from None
        except OSError as error:
            raise SecretError(f"The {name!r} secret at {path} can't be read: {error.strerror}.") from None
        if not value.strip():
            raise SecretError(f"The {name!r} secret at {path} is empty.")
        return value

    def lines(self, name: str) -> list[str]:
        """A secret that can have several values during a change, one on each line, newest first."""
        return [line.strip() for line in self.get(name).splitlines() if line.strip()]
