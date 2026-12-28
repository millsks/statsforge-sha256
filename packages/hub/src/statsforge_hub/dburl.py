"""Keep the hub's tables in their own schema, so it can share one database with team data."""

from collections.abc import Callable

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine, make_url


class HubDatabaseError(Exception):
    pass


def in_schema(url: str, schema: str) -> str:
    """Point a PostgreSQL address at one schema. Other databases are returned unchanged."""
    parsed = make_url(url)
    if parsed.get_backend_name() != "postgresql":
        return url
    if "options" in parsed.query:
        raise HubDatabaseError("Remove options from hub.database_url. Use db_schema in the settings file instead.")
    # It has to be part of the address, because JupyterHub's own upgrades reuse only that.
    parsed = parsed.update_query_dict({"options": f"-csearch_path={schema}"})
    return parsed.render_as_string(hide_password=False)


def with_password(url: str, password: Callable[[], str]) -> str:
    """Add the password to a PostgreSQL address, and use the latest one for every later connection."""
    parsed = make_url(url)
    if parsed.get_backend_name() != "postgresql":
        return url

    @event.listens_for(Engine, "do_connect")
    def use_latest(dialect, record, arguments, options):
        if dialect.name == "postgresql":
            options["password"] = password()

    # JupyterHub's own upgrades run in another process that sees only the address.
    parsed = parsed.set(drivername="postgresql+psycopg2", password=password())
    return parsed.render_as_string(hide_password=False)


def check_schema(url: str, schema: str):
    """Stop early with a clear message, instead of a long error about missing tables."""
    if make_url(url).get_backend_name() != "postgresql":
        return
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            allowed = connection.execute(
                text(
                    "SELECT has_schema_privilege(n.oid, 'USAGE') AND has_schema_privilege(n.oid, 'CREATE') "
                    "FROM pg_namespace n WHERE n.nspname = :schema"
                ),
                {"schema": schema},
            ).scalar()
    finally:
        engine.dispose()
    if not allowed:
        raise HubDatabaseError(f"The hub's role needs USAGE and CREATE on an existing schema called {schema!r}.")
