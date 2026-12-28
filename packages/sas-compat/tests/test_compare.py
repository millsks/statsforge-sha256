import datetime as dt
import sys
from decimal import Decimal

import numpy as np
import pandas as pd
import pyreadstat
import pytest
from statsforge_sas import compare
from statsforge_sas.files import SasFile


def one(ours, sas, **options):
    return compare(pd.DataFrame({"X": ours}), pd.DataFrame({"x": sas}), **options)


@pytest.fixture
def codes(tmp_path, monkeypatch):
    """A stand-in for SAS files that hold .A in different places."""

    def make(name, values):
        path = tmp_path / f"{name}.sas7bdat"
        path.write_bytes(name.encode())
        frame = pd.DataFrame({"SCORE": [np.nan if value == "A" else value for value in values]}, dtype=float)
        marks = np.array(["A" if value == "A" else "" for value in values], dtype=object)
        made[path] = SasFile(frame, {}, {}, {"SCORE": marks})
        return path

    made = {}
    # The function hides the module of the same name, so find the module by its full name.
    monkeypatch.setattr(
        sys.modules["statsforge_sas.compare"], "read_sas_file", lambda path, special_missing: made[path]
    )
    return make


# --- What counts as equal ---------------------------------------------------


@pytest.mark.parametrize(
    ("ours", "sas"),
    [
        ([0.1 + 0.2, 1e9 / 3], [0.3, 333333333.3333333]),  # the last digits differ
        ([None, 1.0], [np.nan, 1.0]),
        (["a", None, "b"], ["a  ", "", "b"]),  # SAS pads text, and empty text is missing
        ([True, False], [1.0, 0.0]),
        ([Decimal("1.10")], [1.1]),
        (pd.Series([1, None], dtype="Int64"), [1.0, np.nan]),
        (pd.Series(["a", "b"], dtype="category"), ["a", "b"]),
        (pd.to_datetime(["2026-01-05", None]), [dt.date(2026, 1, 5), None]),
        ([dt.time(8, 30)], [dt.time(8, 30)]),
        (pd.to_timedelta(["8:30:00"]), [dt.time(8, 30)]),
        ([dt.date(9999, 12, 31), dt.date(1583, 1, 1)], [dt.date(9999, 12, 31), dt.date(1583, 1, 1)]),
    ],
)
def test_equal(ours, sas):
    assert one(ours, sas).matches


@pytest.mark.parametrize(
    ("ours", "sas"),
    [
        ([1.0000001], [1.0]),
        ([1234567890123], [1234567890124.0]),  # long account numbers have to be exact
        ([5e-9], [0.0]),
        ([np.nan], [0.0]),
        ([0.0], [np.nan]),
        ([np.inf], [1e308]),
        ([np.inf], [-np.inf]),
        (["A"], ["a"]),
        ([" a"], ["a"]),
        (["1"], [1.0]),
        ([dt.date(2026, 1, 5)], [dt.date(2026, 1, 6)]),
        ([dt.date(2026, 1, 5)], [24111.0]),
        (pd.to_datetime(["2026-01-05 00:00:01"]), [dt.date(2026, 1, 5)]),
    ],
)
def test_not_equal(ours, sas):
    result = one(ours, sas)
    assert not result.matches
    assert result.columns.loc[0, "result"] != "Matches"


def test_tolerance():
    assert one([0.125], [0.12], tolerance=0.005).matches  # exactly on the limit
    assert not one([0.1251], [0.12], tolerance=0.005).matches
    assert not one([1.0], [2.0], tolerances={"X": 0.5}).matches
    assert one([1.0], [2.0], tolerance=0, tolerances={"x": 1}).matches
    assert not one([0.1 + 0.2], [0.31], tolerance=0).matches
    assert one([dt.time(8, 0, 1)], [dt.time(8)], tolerances={"X": 1}).matches
    for bad in ({"tolerance": -1}, {"tolerance": float("nan")}, {"tolerances": {"Y": 1}}, {"ignore": ["Y"]}):
        with pytest.raises(ValueError):
            one([1.0], [1.0], **bad)
    with pytest.raises(ValueError, match="holds text"):
        one(["a"], ["a"], tolerances={"X": 1})


# --- Rows and columns -------------------------------------------------------


def test_key_ignores_order_and_finds_missing_rows():
    sas = pd.DataFrame({"REGION": ["EAST", "WEST", None], "N": [1.0, 2.0, 3.0]})
    ours = pd.DataFrame({"n": [3, 1, 9], "region": [None, "EAST ", "NORTH"]})
    result = compare(ours, sas, key="Region")
    assert not result.matches
    assert result.columns.loc[0, "compared"] == 2 and result.columns.loc[0, "result"] == "Matches"
    assert result.only_statsforge["REGION"].tolist() == ["NORTH"] and result.only_sas["REGION"].tolist() == ["WEST"]
    assert any("different order" in note for note in result.notes)
    assert compare(sas.iloc[::-1], sas, key="region").matches
    assert not compare(sas.iloc[::-1], sas).matches


def test_differences_name_the_right_row():
    sas = pd.DataFrame({"ID": [3, 1, 2], "V": [30.0, 10.0, 20.0]})
    ours = pd.DataFrame({"ID": [1, 2, 3], "V": [10.0, 25.0, 30.0]})
    assert compare(ours, sas, key="ID").differences.to_dict("records") == [
        {"ID": 2, "column": "V", "statsforge": 25.0, "sas": 20.0, "difference": 5.0}
    ]


def test_repeated_or_mismatched_keys_stop():
    table = pd.DataFrame({"ID": [1, 1], "V": [1.0, 2.0]})
    with pytest.raises(ValueError, match="doesn't identify one row"):
        compare(table, table, key="ID")
    with pytest.raises(ValueError, match="both tables"):
        compare(table, table, key="OTHER")
    with pytest.raises(TypeError, match="numbers in Statsforge and text in SAS"):
        compare(table.iloc[:1], table.iloc[:1].assign(ID="1"), key="ID")


def test_missing_extra_and_ignored_columns():
    sas = pd.DataFrame({"A": [1.0], "_FREQ_": [4.0]})
    ours = pd.DataFrame({"a": [1.0], "more": [1]})
    result = compare(ours, sas)
    assert not result.matches and "Missing from Statsforge" in result.columns["result"].tolist()
    result = compare(ours, sas, ignore="_freq_")
    assert result.matches and any("more" in note for note in result.notes)
    assert result.settings["Columns ignored"] == "_freq_"


def test_nothing_to_compare_never_matches():
    empty = pd.DataFrame({"X": pd.Series(dtype=float)})
    assert not compare(empty, empty).matches
    assert not compare(empty, pd.DataFrame({"X": [1.0]})).matches
    assert not one([1.0, 2.0], [1.0]).matches
    with pytest.raises(ValueError, match="no columns"):
        compare(pd.DataFrame({"A": [1]}), pd.DataFrame({"B": [1]}))


def test_unclear_tables_stop():
    with pytest.raises(ValueError, match="two columns"):
        compare(pd.DataFrame([[1, 2]], columns=["a", "A"]), pd.DataFrame({"A": [1]}))
    with pytest.raises(TypeError, match="mixes kinds"):
        one([1, "a"], [1.0, 2.0])
    with pytest.raises(TypeError, match="time zone"):
        one(pd.to_datetime(["2026-01-05"]).tz_localize("UTC"), [dt.date(2026, 1, 5)])
    with pytest.raises(TypeError, match="Give a table"):
        compare([1], [1])


# --- Files and special missing values ---------------------------------------


def test_files(tmp_path):
    frame = pd.DataFrame({"N": [1.5, np.nan], "T": ["a", ""]})
    pyreadstat.write_xport(frame, str(tmp_path / "out.xpt"))
    frame.to_parquet(tmp_path / "ours.parquet")
    result = compare(tmp_path / "ours.parquet", str(tmp_path / "out.xpt"))
    assert result.matches
    assert "out.xpt (SHA-256 " in result.settings["SAS"]
    assert any("transport file" in note for note in result.notes)
    (tmp_path / "out.csv").write_text("N,T")
    with pytest.raises(ValueError, match="have to end in"):
        compare(frame, tmp_path / "out.csv")


def test_special_missing_values(codes):
    sas, same, plain = codes("sas", [1.0, "A", None]), codes("same", [1.0, "A", None]), codes("p", [1.0, None, None])
    result = compare(pd.DataFrame({"score": [1.0, None, None]}), sas)
    assert result.matches and any(".A" in note and "lost" in note for note in result.notes)
    assert compare(same, sas).matches
    result = compare(plain, sas)
    assert not result.matches and result.differences.loc[0, "sas"] == ".A"


# --- Likely causes ----------------------------------------------------------


@pytest.mark.parametrize(
    ("ours", "sas", "cause"),
    [
        ([1.234, 5.678], [1.23, 5.68], "rounded to 2 decimal"),
        ([0.25, 0.5], [25.0, 50.0], "percentages"),
        ([0.0, 0.0], [np.nan, np.nan], "sum of nothing"),
        ([-1.5, 2.25], [1.5, -2.25], "signs are opposite"),
        ([3.0, 6.0], [1.0, 2.0], "3 times"),
        (["ABC"], ["abc"], "capital letters"),
        ([dt.date(1970, 1, 1), dt.date(1970, 1, 2)], [dt.date(1960, 1, 1), dt.date(1960, 1, 2)], "from 1960"),
        ([1.1, 9.7], [2.3, 4.4], ""),
    ],
)
def test_possible_causes(ours, sas, cause):
    found = one(ours, sas).columns.loc[0, "possible_cause"]
    assert cause in found and bool(cause) == bool(found)


def test_documented_percentile_method():
    """The guide says which NumPy method follows the definition SAS uses by default (PCTLDEF=5)."""
    values = [1.0, 2.0, 3.0, 4.0]
    assert np.quantile(values, 0.25, method="averaged_inverted_cdf") == 1.5  # n * p is whole, so average two
    assert np.quantile(values, 0.30, method="averaged_inverted_cdf") == 2.0  # otherwise take the next one
    found = compare(pd.DataFrame({"P25": [1.75]}), pd.DataFrame({"P25": [1.5]}))
    assert "percentiles" in found.columns.loc[0, "possible_cause"]


# --- Reports ----------------------------------------------------------------


def test_reports(tmp_path):
    sas = pd.DataFrame({"NAME": ["<b>Ann|</b>", "Bo"], "V": [1.0, 2.0]})
    ours = pd.DataFrame({"NAME": ["<b>Ann|</b>", "Cy"], "V": [18.25, 2.0]})
    result = compare(ours, sas, key="NAME")
    page = result.report(tmp_path / "check.html", title="A & B").read_text(encoding="utf-8")
    assert "A &amp; B" in page and "&lt;b&gt;Ann|" in page and "<b>Ann" not in page
    text = result.report(tmp_path / "check.md").read_text(encoding="utf-8")
    assert "doesn't match SAS" in text and "\\<b\\>Ann\\|" in text and "Rows only in SAS" in text
    for name in ("short.html", "short.md"):
        short = result.report(tmp_path / name, values=False).read_text(encoding="utf-8")
        assert not any(value in short for value in ("Ann", "Bo", "Cy", "18.25", "17.25"))
        assert "1 of 1 values differ" in short
    with pytest.raises(ValueError, match="html or .md"):
        result.report(tmp_path / "check.pdf")
    assert "Doesn't match SAS" in repr(result) and "<table>" in result._repr_html_()


def test_many_differences_are_counted_but_not_all_kept():
    result = one(np.arange(5000) + 0.5, np.arange(5000.0))
    assert result.columns.loc[0, "different"] == 5000 and len(result.differences) == 1000
