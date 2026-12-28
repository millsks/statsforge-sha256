import psycopg
import pytest

pytest.importorskip("jupyterhub.app", reason="the hub doesn't run on Windows", exc_type=ImportError)

from sqlalchemy import create_engine, text
from statsforge_hub.dburl import HubDatabaseError, check_schema, in_schema


def test_other_databases_are_left_alone():
    assert in_schema("sqlite:///x.sqlite", "statsforge") == "sqlite:///x.sqlite"
    check_schema("sqlite:///x.sqlite", "statsforge")


def test_existing_options_are_refused():
    with pytest.raises(HubDatabaseError):
        in_schema("postgresql://h/db?options=-csearch_path%3Dother", "statsforge")


def test_connections_use_the_schema(hub_database_url):
    url = in_schema(hub_database_url, "statsforge")
    check_schema(url, "statsforge")
    engine = create_engine(url)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT current_schema()")).scalar() == "statsforge"
    engine.dispose()


def test_a_missing_schema_stops_the_hub(hub_database_url, postgres_server):
    with pytest.raises(HubDatabaseError, match="nowhere"):
        check_schema(in_schema(hub_database_url, "nowhere"), "nowhere")
    with psycopg.connect(postgres_server, autocommit=True) as connection:
        connection.execute("DROP SCHEMA IF EXISTS locked; CREATE SCHEMA locked")
    with pytest.raises(HubDatabaseError, match="locked"):
        check_schema(in_schema(hub_database_url, "locked"), "locked")
