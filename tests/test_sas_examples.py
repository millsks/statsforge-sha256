"""The example SAS programs are listed, and hold no real passwords or addresses."""

import re
from pathlib import Path

import pytest

FOLDER = Path(__file__).parents[1] / "examples" / "sas-programs"
PROGRAMS = sorted(FOLDER.glob("*.sas"))


def test_readme_lists_every_program():
    listed = re.findall(r"^\| \[`(\S+\.sas)`\]", (FOLDER / "README.md").read_text(encoding="utf-8"), re.M)
    assert listed == [program.name for program in PROGRAMS]


@pytest.mark.parametrize("program", PROGRAMS, ids=lambda program: program.name)
def test_program_is_safe_and_complete(program):
    code = program.read_text(encoding="ascii")
    assert set(re.findall(r"password\s*=\s*(\S+)", code, re.I)) <= {"'EXAMPLE-NOT-REAL'"}
    assert set(re.findall(r"@([\w.-]+)", code)) <= {"example.com"}

    plain = re.sub(r"/\*.*?\*/|'[^']*'|\"[^\"]*\"", " ", code, flags=re.S).lower()
    assert len(re.findall(r"%macro\b", plain)) == len(re.findall(r"%mend\b", plain))
    blocks = len(re.findall(r"\bdo\b", plain)) + len(re.findall(r"\bselect\s*\(\s*mod", plain))
    assert blocks == len(re.findall(r"%?\bend\s*;", plain))
    assert plain.count("(") == plain.count(")")
