"""The data gateway: the only part of Statsforge that holds the database credentials."""

import asyncio
import json
import logging
import os
import tempfile

from psycopg.conninfo import make_conninfo
from statsforge_hub.secretfiles import SecretError, SecretFiles
from statsforge_hub.settings import GATEWAY_PORT, load_settings
from tornado import web

from .access import AccessDenied, HubClient, find_target
from .database import Database, RequestError

log = logging.getLogger("statsforge.gateway")
CHUNK = 1 << 20


class Handler(web.RequestHandler):
    def initialize(self, settings, hub, database, max_bytes):
        self.statsforge, self.hub, self.database, self.max_bytes = settings, hub, database, max_bytes

    def check_xsrf_cookie(self):
        pass  # requests are authenticated by a header, never by a cookie

    async def allow(self, library, write=False):
        header = self.request.headers.get("Authorization", "")
        if not header.startswith("token "):
            raise AccessDenied(401, "Sign in through a Statsforge session.")
        caller = await self.hub.caller(header.removeprefix("token "))
        target = find_target(self.statsforge, caller, library)
        if write and not target.can_write:
            self.audit(caller, "write-refused", library=library)
            raise AccessDenied(403, "You can read this library but not change it.")
        return caller, target.schema

    def audit(self, caller, event, **details):
        log.info("audit %s", json.dumps({"event": event, "user": caller.username, "team": caller.team, **details}))

    async def run(self, function, *arguments):
        return await asyncio.get_running_loop().run_in_executor(None, function, *arguments)

    def write_error(self, status_code, **kwargs):
        error = kwargs.get("exc_info", (None, None))[1]
        known = isinstance(error, (AccessDenied, RequestError))
        self.set_status(error.status if known else status_code)
        self.finish({"message": str(error) if known else "The data gateway had a problem."})

    def log_exception(self, kind, value, trace):
        if not isinstance(value, (AccessDenied, RequestError)):
            super().log_exception(kind, value, trace)


class Tables(Handler):
    async def get(self, library):
        caller, schema = await self.allow(library)
        self.finish({"tables": await self.run(self.database.tables, caller, schema)})


@web.stream_request_body
class Table(Handler):
    """GET describes a table, POST reads it and PUT saves it."""

    async def prepare(self):
        self.body, self.received = None, 0
        if self.request.method == "PUT":
            # Check access before accepting any data.
            self.request.connection.set_max_body_size(self.max_bytes)
            library = self.path_args[0]
            self.access = await self.allow(library, write=True)
        self.body = tempfile.SpooledTemporaryFile(max_size=32 << 20)  # noqa: SIM115

    async def data_received(self, chunk):
        self.received += len(chunk)
        if self.received > (self.max_bytes if self.request.method == "PUT" else CHUNK):
            raise RequestError(413, "That is too much data for one request.")
        self.body.write(chunk)

    def on_finish(self):
        if self.body:
            self.body.close()

    async def get(self, library, table):
        caller, schema = await self.allow(library)
        self.finish({"columns": await self.run(self.database.describe, caller, schema, table)})

    async def post(self, library, table):
        caller, schema = await self.allow(library)
        self.body.seek(0)
        try:
            request = json.loads(self.body.read() or b"{}")
        except ValueError:
            raise RequestError(400, "The request isn't valid JSON.") from None
        with tempfile.SpooledTemporaryFile(max_size=32 << 20) as sink:
            rows = await self.run(self.database.read, caller, schema, table, request, sink, self.max_bytes)
            self.audit(caller, "read", library=library, table=table, rows=rows)
            self.set_header("Content-Type", "application/vnd.apache.arrow.stream")
            sink.seek(0)
            while chunk := sink.read(CHUNK):
                self.write(chunk)
                await self.flush()

    async def put(self, library, table):
        caller, schema = self.access
        mode = self.get_query_argument("mode", "create")
        if mode not in ("create", "append", "replace"):
            raise RequestError(400, "mode must be create, append or replace.")
        self.body.seek(0)
        rows = await self.run(self.database.write, caller, schema, table, mode, self.body)
        self.audit(caller, "write", library=library, table=table, mode=mode, rows=rows)
        self.finish({"rows": rows})


class Health(web.RequestHandler):
    def get(self):
        self.finish({"ok": True})


def make_app(settings, hub, database, max_bytes=2 << 30) -> web.Application:
    context = {"settings": settings, "hub": hub, "database": database, "max_bytes": max_bytes}
    return web.Application(
        [
            ("/health", Health),
            (r"/v1/libraries/([^/]+)/tables", Tables, context),
            (r"/v1/libraries/([^/]+)/tables/([^/]+)", Table, context),
        ]
    )


def addresses(options: dict, secrets: SecretFiles):
    """Functions that add the current password to the read and write addresses."""

    def with_password(url: str, name: str):
        if not url:
            return None
        secrets.get(name)  # stop now if it's missing, not when someone needs data
        return lambda: make_conninfo(url, password=secrets.get(name))

    if not options["database_read_url"]:
        raise SecretError("Set data.database_read_url in the settings file.")
    return (
        with_password(options["database_read_url"], "database-read-password"),
        with_password(options["database_write_url"], "database-write-password"),
    )


async def serve():
    settings, secrets = load_settings(os.environ["STATSFORGE_SETTINGS"]), SecretFiles.from_environment()
    options = settings.data
    database = Database(
        *addresses(options, secrets),
        max_connections=options.get("max_connections", 10),
        statement_seconds=options.get("statement_seconds", 300),
    )
    hub = HubClient(os.environ["STATSFORGE_HUB_API_URL"], secrets.get("gateway-token"))
    app = make_app(settings, hub, database, options.get("max_transfer_mb", 2048) << 20)
    app.listen(options.get("port", GATEWAY_PORT), address=options.get("listen", "127.0.0.1"))
    try:
        await asyncio.Event().wait()
    finally:
        database.close()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    try:
        asyncio.run(serve())
    except SecretError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
