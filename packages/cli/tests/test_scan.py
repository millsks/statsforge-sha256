import csv
import re
from pathlib import Path

import pytest
from statsforge import scan
from statsforge.main import main

EXAMPLES = Path(__file__).parents[3] / "examples" / "sas-programs"


def look(code):
    program = scan.scan_code("test.sas", code)
    scan.rate(program, program.macros_defined)
    return program


def test_examples_get_the_effort_their_readme_expects():
    rows = re.findall(r"^\| \[`(\S+)`\].*\| (\w+) \|$", (EXAMPLES / "README.md").read_text(encoding="utf-8"), re.M)
    found = scan.scan_folder(EXAMPLES)
    assert {program.name: program.effort for program in found.programs} == dict(rows)
    assert not found.missing_macros() and not any(program.warnings for program in found.programs)


def test_comments_quotes_and_inline_data_are_not_code():
    program = look("""
        * proc reg data=a; /* proc iml; */ %* proc fcmp;
        title 'proc glm; run;'; title2 "it's proc mixed;";
        data a;
          input name $ amount;
          datalines;
proc iml 3
%secret_macro 4
;
        data b; infile datalines4 dlm=','; input x $;
          datalines4;
a;b proc ds2;
;;;;
        PROC   Print data=b; run;
    """)
    assert dict(program.procs) == {"print": 1}
    assert program.data_steps == 2
    assert not program.macros_called and program.effort == scan.EASY


def test_steps_after_macro_conditions_and_calls_are_found():
    program = look("""
        %macro report(x);
          %if &x = 1 %then proc freq data=a; %else proc means data=a;; run;
          %setup(a, (b)) proc print; run;
          %do i = 1 %to 3; proc &kind data=a&i; run; %end;
          %finished:
        %mend report;
        %report(1)
    """)
    assert set(program.procs) == {"freq", "means", "print"}
    assert program.macros_called == {"setup", "report"}
    assert program.reasons["PROC chosen by a macro variable"] == scan.HARD
    assert program.reasons["Macros that aren't in this folder"] == scan.MODERATE


@pytest.mark.parametrize(
    ("statement", "reason"),
    [
        ("merge a b;", "Match-merges"),
        ("retain total;", "Values kept from row to row"),
        ("if x then total + amount;", "Values kept from row to row"),
        ("y = lag2(x);", "Values from earlier rows (LAG, DIF)"),
        ("if last.id;", "First and last rows in a group"),
        ("array q{4} q1-q4;", "Arrays"),
        ("declare hash h();", "Hash lookups"),
        ("infile 'in.txt';", "Reads raw text files"),
        ("call execute('proc print; run;');", "Code written by code (CALL EXECUTE)"),
        ("call symputx('n', n);", "Values passed to macros (SYMPUT)"),
    ],
)
def test_data_step_features(statement, reason):
    assert reason in look(f"data a; set b; {statement} run;").reasons
    assert reason not in look("data a; set b; total = amount + 1; file log; run;").reasons


def test_connections_formats_and_outputs():
    program = look("""
        libname a 'C:\\data'; libname wh teradata server=x; libname a clear;
        filename out email 'a@example.com'; x 'rm old.txt';
        proc format; value $area 'E' = 'East'; run;
        data b; set a.c; format day yymmdd10. cost dollar12.2 area $area.; code = put(day, date9.); run;
        ods excel file='x.xlsx'; proc print; run; ods excel close;
        proc sql; connect to oracle (path=x); quit;
    """)
    assert program.engines == {"SAS files", "Teradata", "Oracle"}
    assert program.formats == {"yymmdd", "dollar", "$area", "date"}
    assert program.own_formats == {"$area"} and program.outputs == {"Excel"}
    assert {"Sends email", "Runs shell commands", "Connects to Oracle"} <= set(program.reasons)


def test_reports_leave_out_passwords_paths_and_data(tmp_path):
    (tmp_path / "a.sas").write_text(
        "libname wh oracle user=pat password='hunter2' path='PRODDB';\n"
        "%let db_password = hunter3;\n"
        "proc print; where name = 'Jane Doe'; run; /* call Jane on 555-0100 */\n"
        "%include '/secret/server/x.sas';\n"
        "data a; input who $; datalines;\nJaneRow\n;\n"
        "%let other_password = &safe; proc sql; connect to odbc (pwd=&safe); quit;\n",
        encoding="utf-8",
    )
    found = scan.scan_folder(tmp_path)
    assert found.programs[0].passwords == [1, 2]
    for text in (scan.markdown(found), scan.table(found), scan.summary(found)):
        for secret in ("hunter", "Jane", "PRODDB", "555", "secret/server", "pat "):
            assert secret not in text
    found.programs[0].name = "a|b.sas"  # Windows doesn't allow this name, but Linux does
    assert "a\\|b.sas" in scan.markdown(found)


def test_unusual_files_are_reported_not_fatal(tmp_path):
    (tmp_path / "old.SAS").write_bytes("* caf\xe9;\r\nproc print; run;\r\n".encode("latin-1"))
    (tmp_path / "wide.sas").write_bytes("proc means; run;".encode("utf-16"))
    (tmp_path / "open.sas").write_text("title 'oops;\nproc freq; run;\n")
    (tmp_path / "comment.sas").write_text("proc sort; run; /* oops")
    (tmp_path / "empty.sas").write_text("")
    (tmp_path / "=sum.sas").write_text("run;")
    (tmp_path / "project.egp").write_bytes(b"PK")
    found = scan.scan_folder(tmp_path)
    programs = {program.name: program for program in found.programs}
    assert set(programs["old.SAS"].procs) == {"print"} and set(programs["wide.sas"].procs) == {"means"}
    assert set(programs["open.sas"].procs) == {"freq"}  # the rest of the file still counts
    assert "line 1" in programs["open.sas"].warnings[0] and programs["comment.sas"].warnings
    assert found.projects == 1 and "1 Enterprise Guide" in scan.markdown(found)
    assert "\n'=sum.sas," in scan.table(found)


def test_commands_that_need_the_repository_say_so(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["pack", "list"]) == 1
    assert "statsforge.toml" in capsys.readouterr().err


def test_command(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)  # works outside a Statsforge project
    assert main(["scan", str(EXAMPLES), "--report", "scan.csv"]) == 0
    with open("scan.csv", newline="", encoding="utf-8") as file:
        assert len(list(csv.DictReader(file))) == 9
    assert main(["scan", str(EXAMPLES), "--report", "scan.md"]) == 0
    assert "EXAMPLE-NOT-REAL" not in Path("scan.md").read_text(encoding="utf-8")
    assert "Hard" in capsys.readouterr().out
    assert main(["scan", str(EXAMPLES), "--report", "scan.pdf"]) == 1
    assert main(["scan", "missing"]) == 1
    (tmp_path / "none").mkdir()
    assert main(["scan", "none"]) == 1
