"""A private PostgreSQL 17 for development. Pixi installs it, and its data stays in .dev/postgres."""

import os
import secrets
import shutil
import subprocess
from pathlib import Path

from .project import ProjectError

HUB, READER, WRITER = "statsforge_hub", "statsforge_read", "statsforge_write"
# Each part of Statsforge has its own folder. Nothing that runs has the administrator's password.
PASSWORD_FILES = {
    "postgres": "run/password_postgres",
    HUB: "secrets/hub/hub-database-password",
    READER: "secrets/gateway/database-read-password",
    WRITER: "secrets/gateway/database-write-password",
}


def secret(path: Path) -> str:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(mode=0o600)
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip("\r\n")  # as everything that reads these files does


class LocalDatabase:
    def __init__(self, root: Path, port: int):
        self.root, self.port = root, port
        self.bin = root / ".pixi" / "envs" / "postgres17" / "bin"
        self.data = root / ".dev" / "postgres"
        self.log = root / ".dev" / "run" / "postgres.log"

    @property
    def installed(self) -> bool:
        return (self.bin / "initdb").exists()

    def _password(self, role: str) -> str:
        return secret(self.root / ".dev" / PASSWORD_FILES[role])

    @staticmethod
    def url(role: str, port: int) -> str:
        return f"postgresql://{role}@127.0.0.1:{port}/statsforge"

    def _run(self, *command, **options):
        environment = {**os.environ, "LC_ALL": "C", "STATSFORGE_SETTINGS": str(self.root / "statsforge.toml")}
        return subprocess.run(command, env=environment, text=True, **options)

    def _control(self, *arguments):
        # pg_ctl leaves the server holding its output, so that has to go somewhere other than a pipe.
        control = (self.bin / "pg_ctl", "-D", self.data, "-w", "-l", self.log)
        return self._run(*control, *arguments, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode

    @property
    def running(self) -> bool:
        return self.data.exists() and self._control("status") == 0

    def start(self):
        if os.geteuid() == 0:
            raise ProjectError("PostgreSQL won't run as root. Use a normal user account.")
        if not self.installed:
            raise ProjectError("PostgreSQL isn't installed. Run `pixi run setup` first.")
        self.log.parent.mkdir(parents=True, exist_ok=True)
        if not (self.data / "PG_VERSION").exists():
            shutil.rmtree(self.data, ignore_errors=True)  # left by a setup that was interrupted
            self._password("postgres")
            made = self._run(
                *(self.bin / "initdb", "-D", self.data, "-U", "postgres", "-E", "UTF8", "--locale=C"),
                *("-A", "scram-sha-256", f"--pwfile={self.root / '.dev/run/password_postgres'}"),
                capture_output=True,
            )
            if made.returncode:
                shutil.rmtree(self.data, ignore_errors=True)
                raise ProjectError(f"PostgreSQL couldn't be set up:\n{made.stderr.strip()}")
        if not self.running:
            options = f"-p {self.port} -c listen_addresses=127.0.0.1 -c unix_socket_directories=''"
            if self._control("-o", options, "start"):
                raise ProjectError(f"PostgreSQL didn't start. See {self.log.relative_to(self.root)}.")

    def stop(self):
        if self.running:
            self._control("-m", "fast", "stop")

    def prepare(self, app_schema: str, team_schemas: set[str], examples: Path):
        """Create the roles, schemas and grants. It is safe to repeat, and picks up new teams."""
        import psycopg
        from psycopg.sql import SQL, Identifier, Literal

        address = {"host": "127.0.0.1", "port": self.port, "user": "postgres", "password": self._password("postgres")}
        with psycopg.connect(**address, dbname="postgres", autocommit=True) as connection:
            if not connection.execute("SELECT 1 FROM pg_database WHERE datname = 'statsforge'").fetchone():
                connection.execute("CREATE DATABASE statsforge")
            for role in (HUB, READER, WRITER):
                exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [role]).fetchone()
                verb = SQL("ALTER" if exists else "CREATE")
                password = Literal(self._password(role))
                connection.execute(SQL("{} ROLE {} LOGIN PASSWORD {}").format(verb, Identifier(role), password))

        with psycopg.connect(**address, dbname="statsforge") as connection:

            def run(statement, schema):
                names = {"schema": Identifier(schema), "hub": Identifier(HUB)}
                names |= {"reader": Identifier(READER), "writer": Identifier(WRITER)}
                connection.execute(SQL(statement).format(**names))

            run("CREATE SCHEMA IF NOT EXISTS {schema}", app_schema)
            run("GRANT USAGE, CREATE ON SCHEMA {schema} TO {hub}", app_schema)
            for schema in sorted(team_schemas):
                run("CREATE SCHEMA IF NOT EXISTS {schema}", schema)
            # Example tables are added once, so changes made while developing are kept.
            for file in sorted(examples.glob("*.sql")):
                known = connection.execute("SELECT 1 FROM pg_namespace WHERE nspname = %s", [file.stem]).fetchone()
                filled = connection.execute("SELECT 1 FROM pg_tables WHERE schemaname = %s", [file.stem]).fetchone()
                if known and not filled:
                    connection.execute(file.read_text())
            for schema in sorted(team_schemas):
                run("GRANT USAGE ON SCHEMA {schema} TO {reader}", schema)
                run("GRANT USAGE, CREATE ON SCHEMA {schema} TO {writer}", schema)
                run("GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO {reader}", schema)
                run("GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA {schema} TO {writer}", schema)
                run(
                    "ALTER DEFAULT PRIVILEGES FOR ROLE {writer} IN SCHEMA {schema} GRANT SELECT ON TABLES TO {reader}",
                    schema,
                )
