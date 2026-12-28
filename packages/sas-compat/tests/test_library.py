import json

import pandas as pd
import pyreadstat
import pytest
from statsforge_sas import lib, libraries


@pytest.fixture
def risk(tmp_path, monkeypatch):
    frame = pd.DataFrame({"ACCOUNT": [1.0, 2.0, 3.0], "GRADE": ["A", "B", "C"]})
    pyreadstat.write_xport(frame, str(tmp_path / "ACCOUNTS.xpt"), column_labels=["Account number", "Grade"])
    frame.to_parquet(tmp_path / "copy.parquet")
    (tmp_path / "notes.txt").write_text("ignored")
    monkeypatch.setenv(
        "STATSFORGE_LIBRARIES",
        json.dumps({"risk": {"kind": "sas", "path": str(tmp_path)}, "warehouse": {"kind": "oracle"}}),
    )
    return lib("risk")


def test_names_ignore_case(risk):
    assert list(risk) == ["accounts", "copy"]
    assert risk["Accounts"].path == risk["ACCOUNTS"].path


@pytest.mark.parametrize("name", ["accounts", "copy"])
def test_reads_data(risk, name):
    assert risk[name].read()["ACCOUNT"].tolist() == [1, 2, 3]
    assert len(risk[name].head(2)) == 2
    assert list(risk[name].read(columns=["GRADE"]).columns) == ["GRADE"]


def test_labels(risk):
    assert risk["accounts"].labels == {"ACCOUNT": "Account number", "GRADE": "Grade"}


def test_helpful_errors(risk):
    assert libraries() == ["risk", "warehouse"]
    for bad in ("../secret", "missing"):
        with pytest.raises(KeyError, match="No dataset"):
            risk[bad]
    with pytest.raises(KeyError, match="No library"):
        lib("fraud")
    with pytest.raises(NotImplementedError):
        lib("warehouse")
