"""Unusual SAS files. Most were made by SAS itself; see data/README.md."""

import datetime as dt
import gzip
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat
import pytest
from statsforge_sas import DataError, compare, lib
from statsforge_sas.files import format_name, read_sas_file

DATA = Path(__file__).parent / "data"


@pytest.fixture
def sample(tmp_path):
    def unpack(name, saved_as=None, change=None):
        raw = gzip.decompress((DATA / f"{name}.gz").read_bytes())
        path = tmp_path / (saved_as or name)
        path.write_bytes(change(raw) if change else raw)
        return path

    return unpack


@pytest.fixture(autouse=True)
def no_surprise_warnings():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        yield


# --- Compression, deleted rows and versions ---------------------------------


def test_compressed_and_deleted_rows(sample):
    frame = read_sas_file(sample("compressed_deleted.sas7bdat")).frame
    assert frame["column4"].tolist() == [4, 8, 88]  # the deleted row stays deleted
    frame = read_sas_file(sample("compressed_binary.sas7bdat")).frame
    assert frame["mychar"].tolist() == list("abcde") and frame["mynum"].tolist() == [1.1, 1.2, -1000.3, -1.4, 1000.3]


def test_version_8_transport_file(sample):
    found = read_sas_file(sample("version8.xpt"))
    assert len(found.frame) == 19 and found.frame["dt"].iloc[4] == pd.Timestamp("1960-01-01")


# --- Dates and times --------------------------------------------------------


def test_every_date_format_gives_dates(sample):
    frame = read_sas_file(sample("monyy.sas7bdat")).frame
    assert frame["MONYY7"].iloc[0] == dt.date(1582, 1, 1)
    frame = read_sas_file(sample("dtdate.sas7bdat")).frame  # shows a date, but counts seconds
    assert frame["DTDATE9"].iloc[0] == pd.Timestamp("1582-01-01 00:00:00.001")


@pytest.mark.parametrize(
    ("sas_format", "name"),
    [("DATE9.", "DATE"), ("YYMMDDD10.", "YYMMDDD"), ("E8601DT26.6", "E8601DT"), ("b8601da.", "B8601DA"), (None, "")],
)
def test_format_names(sas_format, name):
    assert format_name(sas_format) == name


def written(tmp_path, sas_format, values):
    path = tmp_path / "written.xpt"
    pyreadstat.write_xport(pd.DataFrame({"V": values}), str(path), variable_format={"V": sas_format})
    return read_sas_file(path).frame["V"]


@pytest.mark.parametrize("sas_format", ["MONYY7.", "YEAR4.", "YYQ6.", "WORDDATE18.", "YYMMDDN8.", "JULIAN7."])
def test_dates_that_the_reader_leaves_as_numbers(tmp_path, sas_format):
    dates = written(tmp_path, sas_format, [0.0, 24111.0, np.nan, 24111.9])
    assert dates.iloc[[0, 1, 3]].tolist() == [dt.date(1960, 1, 1), dt.date(2026, 1, 5), dt.date(2026, 1, 5)]
    assert pd.isna(dates.iloc[2])


def test_times(tmp_path):
    assert written(tmp_path, "TIME8.", [0.0, 30600.5, np.nan]).iloc[:2].tolist() == [
        dt.time(0),
        dt.time(8, 30, 0, 500000),
    ]
    long = written(tmp_path, "TIME8.", [111111.0, np.nan, -60.0])  # 30:51:51 is a length of time
    assert long.iloc[0] == pd.Timedelta("30:51:51") and pd.isna(long.iloc[1]) and long.iloc[2] == pd.Timedelta("-60s")


def test_values_that_dont_fit_stay_numbers(tmp_path, sample):
    with pytest.warns(UserWarning, match=r"kept as numbers: V \(DATE9\.\)"):
        assert written(tmp_path, "DATE9.", [1e9, 1.0]).tolist() == [1e9, 1.0]
    with pytest.warns(UserWarning, match="TOD"):
        read_sas_file(sample("tod.sas7bdat"))


# --- Encodings --------------------------------------------------------------


@pytest.mark.parametrize("name", ["macromania", "vietnamese", "pc1381"])
def test_text_is_whole_in_unusual_encodings(sample, name):
    species = read_sas_file(sample(f"{name}.sas7bdat")).frame["Species"]
    assert set(species) == {"Iris-setosa", "Iris-versicolor", "Iris-virginica"}


def test_accents_are_decoded(sample):
    def accent(raw):
        return raw.replace(b"Iris-setosa", b"Iris-s\x8etosa")  # é in Mac encodings

    path = sample("macromania.sas7bdat", change=accent)
    assert read_sas_file(path).frame["Species"].iloc[0] == "Iris-sétosa"
    assert set(read_sas_file(path, columns=["SPECIES"]).frame) == {"Species"}
    with pytest.raises(DataError, match="pc1381.*UTF-8"):
        read_sas_file(sample("pc1381.sas7bdat", change=accent))


def test_wrong_encoding_can_be_corrected(sample):
    def mislabel(raw):  # says UTF-8, holds Windows text
        raw = bytearray(raw.replace(b"Iris-setosa", b"Iris-s\xe9tosa"))
        raw[70] = 20
        return bytes(raw)

    path = sample("vietnamese.sas7bdat", change=mislabel)
    with pytest.raises(DataError, match="encoding="):
        read_sas_file(path)
    assert read_sas_file(path, encoding="windows-1252").frame["Species"].iloc[0] == "Iris-sétosa"


# --- Format catalogs --------------------------------------------------------


@pytest.fixture
def survey(tmp_path, sample, monkeypatch):
    sample("survey.sas7bdat"), sample("formats.sas7bcat")
    monkeypatch.setenv("STATSFORGE_LIBRARIES", json.dumps({"s": {"kind": "sas", "path": str(tmp_path)}}))
    return lib("s")["survey"]


def test_labels_replace_codes(survey):
    frame = survey.read()
    assert frame["workshop"].tolist()[:2] == ["R", "SAS"] and frame["gender"].tolist()[4] == "Male"
    assert pd.isna(frame["gender"].iloc[3])
    assert survey.read(labels=False)["workshop"].tolist()[:2] == [1.0, 2.0]
    assert survey.head(2)["workshop"].tolist() == ["R", "SAS"] and len(survey.head(0)) == 0


def test_incomplete_labels_are_not_mixed_with_numbers(survey, monkeypatch):
    """The reader keeps one value from a range, so some rows would get a label and others wouldn't."""
    real = pyreadstat.read_sas7bcat

    def first_value_only(*args, **options):
        frame, about = real(*args, **options)
        about.value_labels["WORKSHOP."].pop(2.0)
        return frame, about

    monkeypatch.setattr(pyreadstat, "read_sas7bcat", first_value_only)
    with pytest.warns(UserWarning, match=r"workshop \(WORKSHOP\.\)"):
        frame = survey.read()
    assert frame["workshop"].tolist()[:2] == [1.0, 2.0] and frame["gender"].iloc[4] == "Male"


def test_unreadable_catalog_doesnt_block_the_data(survey, tmp_path):
    (tmp_path / "formats.sas7bcat").write_bytes(b"damaged")
    with pytest.warns(UserWarning, match="stored values, not labels"):
        assert survey.read()["workshop"].iloc[0] == 1.0


# --- Special missing values -------------------------------------------------


def test_special_missing_values(sample):
    path = sample("special_missing.sas7bdat")
    found = read_sas_file(path, special_missing=True)
    assert found.codes["x"].tolist() == ["", "", "", "", "", "A", "H", "Z"]
    assert found.frame["x"].isna().tolist() == [False] * 5 + [True] * 3
    assert compare(path, path).matches
    result = compare(read_sas_file(path).frame, path)
    assert result.matches and any(".A, .H, .Z" in note for note in result.notes)


# --- Files that can't be read -----------------------------------------------


def test_columns_ignore_case_and_missing_ones_are_named(survey):
    assert list(survey.read(columns=["ID", "Q1"])) == ["id", "q1"]
    with pytest.raises(KeyError, match="No column age"):
        survey.read(columns=["age"])


def test_clear_messages(sample, tmp_path):
    cases = {
        "text.sas7bdat": (b"a,b\n1,2\n" * 100, "isn't a SAS dataset"),
        "empty.sas7bdat": (b"", "isn't a SAS dataset"),
        "text.xpt": (b"a,b\n" * 100, "isn't a SAS transport file"),
        "cport.xpt": (b"**COMPRESSED** **COMPRESSED** ", "PROC CIMPORT"),
    }
    for name, (content, message) in cases.items():
        (tmp_path / name).write_bytes(content)
        with pytest.raises(DataError, match=message):
            read_sas_file(tmp_path / name)
    with pytest.raises(DataError, match="encrypted, damaged or cut short"):
        read_sas_file(sample("compressed_deleted.sas7bdat", change=lambda raw: raw[:5000]))
    with pytest.raises(DataError, match="cut short"):
        read_sas_file(sample("version8.xpt", change=lambda raw: raw[:-30]))


def test_other_sas_files_are_explained(survey, tmp_path):
    (tmp_path / "Totals.sas7bvew").write_bytes(b"")
    with pytest.raises(DataError, match="SAS view"):
        lib("s")["totals"]
