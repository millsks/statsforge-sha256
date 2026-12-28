import io

import pandas as pd
import pyarrow as pa
import pytest
from statsforge_gateway.access import Caller
from statsforge_gateway.database import Database, RequestError

ANA = Caller("ana", "retail-banking/fraud-analytics", True)


@pytest.fixture(scope="module")
def database(postgres):
    found = Database(*postgres)
    yield found
    found.close()


def read(database, table, schema="fraud", max_bytes=1 << 30, **request):
    sink = io.BytesIO()
    rows = database.read(ANA, schema, table, request, sink, max_bytes)
    sink.seek(0)
    frame = pa.ipc.open_stream(sink).read_all().to_pandas()
    assert len(frame) == rows
    return frame


def save(database, table, frame, mode="create", schema="fraud"):
    data = pa.Table.from_pandas(frame, preserve_index=False)
    body = io.BytesIO()
    with pa.ipc.new_stream(body, data.schema) as writer:
        writer.write_table(data)
    body.seek(0)
    return database.write(ANA, schema, table, mode, body)


def test_reads_and_filters(database):
    assert database.tables(ANA, "fraud")[0] == "Alerts"
    frame = read(database, "alerts")
    assert frame["amount"].sum() == 1143.75
    assert frame["extra"][0] == '{"a": 1}'
    assert str(frame["seen"].dt.tz) == "UTC"
    assert read(database, "ALERTS", columns=["id"], where=[["region", "=", "EAST"]])["id"].tolist() == [1, 3]
    assert read(database, "alerts", where=[["region", "=", None]])["id"].tolist() == [2]
    assert read(database, "alerts", where=[["id", "in", [1, 2]], ["amount", ">", 500]])["id"].tolist() == [2]
    assert len(read(database, "alerts", limit=1)) == 1
    assert len(read(database, "alerts", limit=0)) == 0
    assert database.describe(ANA, "fraud", "alerts")[1]["label"] == "Amount in dollars"


@pytest.mark.parametrize(
    "request_",
    [
        {"columns": ['id" FROM credit.accounts --']},
        {"columns": ["id, (SELECT 1)"]},
        {"columns": "id"},
        {"where": [["id = 1 OR 1", "=", 1]]},
        {"where": [["id", "= 1 OR 1 =", 1]]},
        {"where": [["id", "=", {"x": 1}]]},
        {"where": [["id"]]},
        {"limit": "1; DROP TABLE x"},
        {"limit": -1},
        {"sql": "SELECT 1"},
        [],
    ],
)
def test_requests_cannot_carry_sql(database, request_):
    with pytest.raises(RequestError) as error:
        database.read(ANA, "fraud", "alerts", request_, io.BytesIO(), 1 << 30)
    assert error.value.status == 400


BAD_TABLES = [
    "credit.accounts",
    'x" ; DROP SCHEMA credit; --',
    "pg_class",
    "accounts",
    "",
    "../x",
]


@pytest.mark.parametrize("table", BAD_TABLES)
def test_only_this_schemas_tables_exist(database, table):
    with pytest.raises(RequestError) as error:
        read(database, table)
    assert error.value.status == 404


def test_filter_values_stay_values(database):
    assert len(read(database, "alerts", where=[["region", "=", "EAST' OR '1'='1"]])) == 0


def test_saves_and_reads_back(database):
    frame = pd.DataFrame(
        {
            "Name": ['Ünï, "q"\n\t\\N', None, "x"],
            "n": [1, 2, 3],
            "score": [1.5, None, -2],
            "ok": [True, False, True],
            "day": pd.to_datetime(["2026-01-01", None, "2026-03-01"]),
            "grade": pd.Categorical(["A", "B", "A"]),
        }
    )
    assert save(database, "results", frame) == 3
    back = read(database, "results")
    assert back["Name"].tolist()[0] == frame["Name"][0]
    assert back["Name"].isna().tolist() == back["score"].isna().tolist() == [False, True, False]
    assert back["grade"].tolist() == ["A", "B", "A"]
    assert back["day"].dt.month.dropna().tolist() == [1, 3]

    with pytest.raises(RequestError, match="already exists"):
        save(database, "results", frame)
    assert save(database, "results", frame, "append") == 3
    assert len(read(database, "results")) == 6
    assert save(database, "results", frame[["n"]], "replace") == 3
    assert list(read(database, "results").columns) == ["n"]


def test_a_failed_save_changes_nothing(database):
    save(database, "stable", pd.DataFrame({"n": [1]}))
    for frame, mode in (
        (pd.DataFrame({"other": [1]}), "append"),
        (pd.DataFrame({"n": ["not a number"]}), "append"),
        (pd.DataFrame({"n": [[1, 2]]}), "replace"),
    ):
        with pytest.raises(RequestError):
            save(database, "stable", frame, mode)
    assert read(database, "stable")["n"].tolist() == [1]


@pytest.mark.parametrize("name", ["Upper", "a b", 'x"; DROP TABLE y', "credit.x", "1x", "", "a" * 64])
def test_new_table_names_are_plain(database, name):
    with pytest.raises(RequestError):
        save(database, name, pd.DataFrame({"n": [1]}))


def test_large_results_stop(database):
    with pytest.raises(RequestError) as error:
        read(database, "alerts", max_bytes=10)
    assert error.value.status == 413


def test_each_role_does_only_its_own_job(database, postgres):
    with database._transaction(ANA, write=False) as connection:
        user, name = connection.execute("SELECT current_user, current_setting('application_name')").fetchone()
    assert user == "sf_read" and name == "statsforge retail-banking/fraud-analytics ana"
    with database._transaction(ANA, write=True) as connection:
        assert connection.execute("SELECT current_user").fetchone() == ("sf_write",)

    read_only = Database(postgres[0])
    with pytest.raises(RequestError, match="only read"):
        save(read_only, "nope", pd.DataFrame({"n": [1]}))
    read_only.close()
    # Even given the wrong address, the read role can't save.
    wrong = Database(postgres[0], postgres[0])
    with pytest.raises(RequestError):
        save(wrong, "nope", pd.DataFrame({"n": [1]}))
    wrong.close()
