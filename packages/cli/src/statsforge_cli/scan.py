"""Read a folder of SAS programs and report what they use. Nothing is run or sent anywhere.

Reports hold only names: files, PROCs, macros, library engines and formats. Text in quotes,
inline data, comments and passwords are removed before anything is counted.
"""

import csv
import io
import re
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

EASY, MODERATE, HARD = "Easy", "Moderate", "Hard"
ORDER = {EASY: 0, MODERATE: 1, HARD: 2}

EASY_PROCS = set(
    "append compare contents copy datasets delete export format freq import means print printto rank "
    "sort sql stdize summary transpose".split()
)
HARD_PROCS = set(
    "access appsrv authlib calis cas connect cport cimport ds2 explode fcmp fslist gmap groovy iml java "
    "javainfo lua model nlin nlmixed optgraph optmodel options proto scaproc scl soap stp "
    "template upload download".split()
)

# Words that follow a percent sign but aren't someone's macro.
MACRO_WORDS = set(
    "abort bquote by cmpres copy datatyp display do else end eval global goto if inc include index input label "
    "left length let list local lowcase macro mend nrbquote nrquote nrstr put qcmpres qleft qlowcase qscan "
    "qsubstr qsysfunc qtrim quote qupcase return run scan str substr superq symdel symexist symglobl symlocal "
    "syscall sysevalf sysexec sysfunc sysget syslput sysmacdelete sysmacexec sysmacexist sysmexecdepth "
    "sysmexecname sysmstoreclear sysprod sysrc sysrput then to trim unquote until upcase verify while window".split()
)

# Library engines: SAS's own files and exchange formats, then connections to other systems.
FILE_ENGINES = {
    **dict.fromkeys(("base", "v6", "v7", "v8", "v9", "spde"), "SAS files"),
    **dict.fromkeys(("xport", "cport", "xmlv2", "xml", "xml92", "json", "xlsx", "excel", "pcfiles", "cvp"), None),
}
SYSTEM_ENGINES = {
    "oracle": "Oracle", "teradata": "Teradata", "db2": "Db2", "sqlsvr": "SQL Server", "odbc": "ODBC",
    "oledb": "OLE DB", "snow": "Snowflake", "sasiosnf": "Snowflake", "hadoop": "Hadoop", "impala": "Impala",
    "spark": "Spark", "postgres": "PostgreSQL", "mysql": "MySQL", "redshift": "Redshift", "bigquery": "BigQuery",
    "netezza": "Netezza", "greenplm": "Greenplum", "sapiq": "SAP IQ", "sybase": "Sybase", "saphana": "SAP HANA",
    "vertica": "Vertica", "cas": "SAS Viya (CAS)", "sasioca": "SAS Viya (CAS)",
    "meta": "SAS metadata", "remote": "Another SAS server",
}  # fmt: skip
SPECIAL_FILES = {
    "email": ("Sends email", MODERATE),
    "ftp": ("Moves files with FTP", MODERATE),
    "sftp": ("Moves files with SFTP", MODERATE),
    "url": ("Reads a web address", MODERATE),
    "pipe": ("Runs shell commands", HARD),
}
DESTINATIONS = {
    "pdf": "PDF", "excel": "Excel", "tagsets": "Excel or other tagsets", "rtf": "Word (RTF)", "word": "Word",
    "powerpoint": "PowerPoint", "html": "HTML", "html5": "HTML", "csv": "CSV", "csvall": "CSV", "epub": "EPUB",
}  # fmt: skip

# name, effort, where it counts ("data", "sql" or "any"), pattern
FEATURES = [
    ("Match-merges", MODERATE, "data", r"^merge\b"),
    ("Updates a table in place", MODERATE, "data", r"^(?:update|modify)\s"),
    (
        "Values kept from row to row",
        MODERATE,
        "data",
        r"^retain\b|(?:^|\bthen\s+|^else\s+)[a-z_]\w*(?:[\[{(][^\]})]*[\]})])?\s*\+",
    ),
    ("Values from earlier rows (LAG, DIF)", MODERATE, "data", r"\b(?:lag|dif)\d*\s*\("),
    ("First and last rows in a group", MODERATE, "data", r"\b(?:first|last)\.[a-z_&]"),
    ("Arrays", MODERATE, "data", r"^array\b"),
    ("Hash lookups", MODERATE, "data", r"\b(?:declare|dcl)\s+(?:hash|hiter)\b|\b_new_\s+h(?:ash|iter)\b"),
    ("Reads raw text files", MODERATE, "data", r"^infile\s+(?!(?:data)?(?:lines|cards)4?\b)"),
    ("Writes files row by row", MODERATE, "data", r"^file\s+(?!(?:log|print)\b)"),
    ("Jumps (GOTO, LINK)", MODERATE, "data", r"\b(?:go\s*to|link)\s+[a-z_]\w*\s*$"),
    ("Direct row access (POINT=, KEY=)", MODERATE, "data", r"^(?:set|modify)\b.*\b(?:point|key)\s*="),
    ("Special missing values", EASY, "any", r"(?:=|\bin\s*\(|\beq\b|<|>|\breturn\s*\()\s*\.[a-z_]\b(?!\w)"),
    ("Date intervals (INTCK, INTNX)", EASY, "any", r"\bint(?:ck|nx)\s*[(,]"),
    ("Text patterns (PRX)", EASY, "any", r"\bprx\w+\s*[(,]"),
    ("Code written by code (CALL EXECUTE)", HARD, "any", r"\bcall\s+execute\s*\(|\bdosubl\s*[(,]"),
    ("Values passed to macros (SYMPUT)", MODERATE, "any", r"\bcall\s+symputx?\s*\("),
    (
        "SQL written for another database",
        MODERATE,
        "sql",
        r"\bconnection\s+to\b|^connect\s+(?:to|using)\b|^execute\s*\(",
    ),
    ("SQL values passed to macros (INTO)", MODERATE, "sql", r"\binto\s*:"),
    ("SAS's own catalog tables", MODERATE, "any", r"\bdictionary\s*\.\s*[a-z]|\bsashelp\s*\.\s*v[a-z]"),
    ("Runs shell commands", HARD, "any", r"^x\s*'|^%?sysexec\b|^systask\s+command\b|\bcall\s+system\s*\(|%sysexec\b"),
    ("Runs on another SAS server", HARD, "any", r"^(?:rsubmit|signon)\b"),
    ("Loads other programs (%INCLUDE)", MODERATE, "any", r"%inc(?:lude)?\b"),
    ("Macros", MODERATE, "any", r"%macro\b"),
    ("Macro loops", MODERATE, "any", r"%do\s+(?:%while|%until|[a-z_&])"),
    ("Macro variables with built names (&&)", MODERATE, "any", r"&&"),
    ("Tables opened inside macros", HARD, "any", r"%q?sysfunc\s*\(\s*(?:open|fetch|fetchobs|getvar[cn])\s*\("),
    ("ODS Graphics charts", EASY, "any", r"^ods\s+graphics\b(?!\s*(?:off|/\s*off))"),
    ("Results saved as tables (ODS OUTPUT)", MODERATE, "any", r"^ods\s+output\b"),
]  # fmt: skip
FEATURES = [(name, effort, where, re.compile(pattern, re.S)) for name, effort, where, pattern in FEATURES]
EFFORTS = {name: effort for name, effort, _, _ in FEATURES} | dict(SPECIAL_FILES.values())

SPECIAL = re.compile(r"/\*|%['\"]|['\"]|;")
STRINGS = {"'": re.compile(r"'[^']*(?:''[^']*)*'"), '"': re.compile(r'"[^"]*(?:""[^"]*)*"')}
INLINE_DATA = re.compile(r"^(?:data)?(?:lines|cards)(4?)$|^parmcards(4?)$")
FORMAT_NAME = r"(?<!&)(\$?[a-z_]\w*?)\d*\.\d*"
PASSWORD = re.compile(
    r"""\b(?:password|passwd|pass|pwd|pw)\s*=\s*(?!["']?\s*[&%])["']?[^\s"'&;),*]"""
    r"""|%let\s+\w*(?:password|passwd|pwd|pass\b)\w*\s*=\s*[^\s;&%]""",
    re.I,
)


@dataclass
class Program:
    name: str
    lines: int = 0
    procs: Counter = field(default_factory=Counter)
    data_steps: int = 0
    features: set = field(default_factory=set)
    macros_defined: set = field(default_factory=set)
    macros_called: set = field(default_factory=set)
    engines: set = field(default_factory=set)
    formats: set = field(default_factory=set)
    own_formats: set = field(default_factory=set)
    outputs: set = field(default_factory=set)
    passwords: list = field(default_factory=list)  # line numbers only
    warnings: list = field(default_factory=list)
    reasons: dict = field(default_factory=dict)  # reason -> effort
    effort: str = EASY


def split(code: str):
    """Return statements as (line, text) and warnings. Quoted text becomes '' and comments vanish."""
    starts = [0, *(match.end() for match in re.finditer("\n", code))]
    statements, warnings = [], []
    position, parts, begun = 0, [], None

    def line(at):
        return bisect_right(starts, at)

    while position < len(code):
        if not "".join(parts).strip():
            blank = re.compile(r"\s*").match(code, position).end()
            parts, position = [], blank
            begun = line(position)
            if code.startswith(("*", "%*"), position):
                end = code.find(";", position)
                position = len(code) if end < 0 else end + 1
                continue
        found = SPECIAL.search(code, position)
        if not found:
            parts.append(code[position:])
            break
        parts.append(code[position : found.start()])
        mark, position = found.group(), found.end()
        if mark == "/*":
            end = code.find("*/", position)
            parts.append(" ")
            if end < 0:
                warnings.append(f"Comment opened on line {line(found.start())} is never closed")
            position = len(code) if end < 0 else end + 2
        elif mark == ";":
            text = " ".join("".join(parts).split()).lower()
            statements.append((begun, text))
            parts = []
            if data := INLINE_DATA.match(text):
                stop = r"^;;;;" if any(data.groups()) else r"^[^\n]*;"
                end = re.compile(stop, re.M).search(code, code.find("\n", position) + 1 or len(code))
                position = end.end() if end else len(code)
        elif len(mark) == 1:
            whole = STRINGS[mark].match(code, found.start())
            if not whole:
                warnings.append(f"Quote opened on line {line(found.start())} is never closed")
                continue
            if whole.group().count("\n") > 20:
                warnings.append(f"Quote opened on line {line(found.start())} runs for more than 20 lines")
            parts.append("''")
            position = whole.end()
    if rest := " ".join("".join(parts).split()).lower():
        statements.append((begun, rest))
    return statements, warnings


def _after_macros(text: str) -> str:
    """Drop conditions and macro calls that come before a statement, such as ``%if x %then proc print``."""
    while True:
        if text.startswith("%if") and "%then" in text:
            text = text.split("%then", 1)[1].lstrip()
        elif text.startswith("%else"):
            text = text[5:].lstrip()
        elif (call := re.match(r"%([a-z_]\w*)\s*", text)) and call.group(1) not in MACRO_WORDS:
            rest = text[call.end() :]
            if rest.startswith("("):
                depth, at = 1, 1
                while depth and at < len(rest):
                    depth += (rest[at] == "(") - (rest[at] == ")")
                    at += 1
                rest = rest[at:].lstrip()
            if not rest:
                return text
            text = rest
        else:
            return text


def scan_code(name: str, code: str) -> Program:
    """Find what one program uses."""
    program = Program(name, lines=len(code.splitlines()))
    program.passwords = sorted({code.count("\n", 0, match.start()) + 1 for match in PASSWORD.finditer(code)})
    statements, program.warnings = split(code)
    step = ""
    for _, whole in statements:
        text = _after_macros(whole)
        if started := re.match(r"proc\s+(&|[a-z]\w*)", text):
            step = started.group(1)
            if step == "&":
                program.features.add("PROC chosen by a macro variable")
            else:
                program.procs[step] += 1
        elif re.match(r"data\b(?!\s*[=.])", text):
            step = "data"
            program.data_steps += 1
        elif text == "quit":
            step = ""

        for feature, _, where, pattern in FEATURES:
            if where in ("any", step) and (pattern.search(text) or (where == "any" and pattern.search(whole))):
                program.features.add(feature)
        program.macros_defined.update(re.findall(r"%macro\s+([a-z_]\w*)", whole))
        program.macros_called.update(set(re.findall(r"%([a-z_]\w*)\b(?!\s*:)", whole)) - MACRO_WORDS)
        _connections(program, text)
        _formats(program, text, step)
    return program


def _connections(program: Program, text: str):
    if library := re.match(r"libname\s+[\w&.]+\s+(.*)", text):
        engine = re.match(r"[a-z]\w*", library.group(1))
        word = engine.group() if engine else "base"
        if word in SYSTEM_ENGINES:
            program.engines.add(SYSTEM_ENGINES[word])
        elif word in FILE_ENGINES:
            program.engines.add(FILE_ENGINES[word] or word.upper())
        elif word not in ("clear", "list"):
            program.engines.add("Other")
    if remote := re.match(r"connect\s+to\s+([a-z]\w*)", text):
        program.engines.add(SYSTEM_ENGINES.get(remote.group(1), "Other"))
    if special := re.match(r"filename\s+[\w&.]+\s+([a-z]+)", text):
        if special.group(1) in SPECIAL_FILES:
            program.features.add(SPECIAL_FILES[special.group(1)][0])
    if output := re.match(r"ods\s+([a-z]\w*)(?!.*\bclose\b)", text):
        if output.group(1) in DESTINATIONS:
            program.outputs.add(DESTINATIONS[output.group(1)])
    if re.match(r"proc\s+export\b", text):
        program.outputs.add("PROC EXPORT")


def _formats(program: Program, text: str, step: str):
    if step == "format" and (own := re.match(r"(value|invalue|picture)\s+(\$?[a-z_]\w*)", text)):
        program.own_formats.add(own.group(2))
        if own.group(1) == "picture":
            program.features.add("Picture formats")
        return
    if re.match(r"(?:format|informat|attrib)\s", text) or (step == "data" and re.match(r"input\s", text)):
        program.formats.update(re.findall(rf"(?<![\w.&]){FORMAT_NAME}(?!\w)", text))
    program.formats.update(re.findall(rf"\b(?:in)?format\s*=\s*{FORMAT_NAME}(?!\w)", text))
    program.formats.update(re.findall(rf"\b(?:put|input)[cn]?\s*\([^()]*,\s*{FORMAT_NAME}\s*\)", text))


def rate(program: Program, known_macros: set):
    """Decide the effort. The hardest thing a program uses sets it, and each reason is kept."""
    reasons = {}
    for proc in program.procs:
        if proc in HARD_PROCS:
            reasons[f"PROC {proc.upper()}"] = HARD
        elif proc not in EASY_PROCS:
            reasons[f"PROC {proc.upper()}"] = MODERATE
    for feature in program.features:
        effort = {"PROC chosen by a macro variable": HARD, "Picture formats": MODERATE}.get(feature)
        reasons[feature] = effort or EFFORTS[feature]
    for system in program.engines & {*SYSTEM_ENGINES.values(), "Other"}:
        reasons["Connects to another system" if system == "Other" else f"Connects to {system}"] = MODERATE
    if program.outputs - {"PROC EXPORT", "CSV"}:
        reasons["Formatted reports (ODS)"] = MODERATE
    if program.macros_called - known_macros:
        reasons["Macros that aren't in this folder"] = MODERATE
    if program.lines > 1000:
        reasons["More than 1,000 lines"] = MODERATE
    if program.warnings:
        reasons["Parts that couldn't be read"] = MODERATE
    program.reasons = dict(sorted(reasons.items(), key=lambda item: (-ORDER[item[1]], item[0])))
    program.effort = max(reasons.values(), key=ORDER.get, default=EASY)


def read(file: Path) -> str:
    raw = file.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16", errors="replace")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("latin-1")  # accepts every byte
    return text.replace("\r\n", "\n").replace("\r", "\n")


@dataclass
class Scan:
    programs: list
    unread: list  # .sas files that couldn't be opened
    projects: int  # Enterprise Guide files, which hold programs this can't see

    def missing_macros(self) -> set:
        defined = set().union(*(program.macros_defined for program in self.programs))
        return set().union(*(program.macros_called for program in self.programs)) - defined

    def by_effort(self) -> Counter:
        return Counter(program.effort for program in self.programs)


def scan_folder(folder: Path) -> Scan:
    programs, unread, projects = [], [], 0
    files = [folder] if folder.is_file() else sorted(folder.rglob("*"))
    for file in files:
        if file.suffix.lower() == ".egp":
            projects += 1
        if file.suffix.lower() != ".sas" or not file.is_file():
            continue
        name = file.name if folder.is_file() else file.relative_to(folder).as_posix()
        try:
            programs.append(scan_code(name, read(file)))
        except OSError:
            unread.append(name)
    known = set().union(*(program.macros_defined for program in programs))
    for program in programs:
        rate(program, known)
    return Scan(programs, unread, projects)


def _count(programs, pick) -> list:
    """How many programs use each thing, most common first."""
    counts = Counter(item for program in programs for item in pick(program))
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def _table(headings, rows) -> list:
    clean = [[str(cell).replace("|", "\\|") for cell in row] for row in rows]
    return ["| " + " | ".join(row) + " |" for row in (headings, ["---"] * len(headings), *clean)] + [""]


def markdown(scan: Scan) -> str:
    programs, efforts = scan.programs, scan.by_effort()
    steps = Counter()
    for program in programs:
        steps.update(program.procs)
    out = ["# SAS program scan", ""]
    out += [f"{len(programs):,} programs, {sum(program.lines for program in programs):,} lines.", ""]
    out += _table(["Effort to convert", "Programs"], [(effort, efforts[effort]) for effort in ORDER])
    out += [
        "The hardest thing a program uses sets its effort. This is a guide for planning, not a time estimate.",
        "",
        "## Check first",
        "",
    ]
    checks = [
        f"**Possible password:** `{program.name}`, line {', '.join(map(str, program.passwords))}"
        for program in programs
        if program.passwords
    ]
    checks += [f"**{warning}:** `{program.name}`" for program in programs for warning in program.warnings]
    checks += [f"**Couldn't be opened:** `{name}`" for name in scan.unread]
    if scan.projects:
        checks.append(f"**Not scanned:** {scan.projects} Enterprise Guide projects (`.egp`), which can hold programs")
    if missing := sorted(scan.missing_macros()):
        checks.append("**Macros that aren't in this folder:** " + ", ".join(f"`%{name}`" for name in missing))
    out += [f"- {check}" for check in checks] or ["Nothing found."]

    out += ["", "## PROCs", ""]
    out += _table(
        ["PROC", "Programs", "Times used", "Effort"],
        [
            (proc.upper(), used, steps[proc], EASY if proc in EASY_PROCS else HARD if proc in HARD_PROCS else MODERATE)
            for proc, used in _count(programs, lambda program: program.procs)
        ],
    )
    out += ["## DATA steps, macros and other features", ""]
    everything = {reason: effort for program in programs for reason, effort in program.reasons.items()}
    rows = [("DATA steps", sum(1 for program in programs if program.data_steps), EASY)]
    rows += [
        (reason, used, everything[reason])
        for reason, used in _count(programs, lambda program: program.reasons)
        if not reason.startswith(("PROC ", "Connects to ")) or reason == "PROC chosen by a macro variable"
    ]
    out += _table(["Feature", "Programs", "Effort"], rows)
    for title, pick in (
        ("Libraries and connections", lambda program: program.engines),
        ("Outputs", lambda program: program.outputs),
        ("Formats the programs define", lambda program: {name.upper() for name in program.own_formats}),
        ("Formats the programs use", lambda program: {name.upper() for name in program.formats}),
        ("Macros the programs define", lambda program: {f"%{name}" for name in program.macros_defined}),
    ):
        out += [f"## {title}", ""]
        rows = _count(programs, pick)
        out += _table(["Name", "Programs"], rows) if rows else ["None found.", ""]
    out += ["## Programs", ""]
    out += _table(
        ["Program", "Lines", "Effort", "Why"],
        [
            (f"`{program.name}`", program.lines, program.effort, "; ".join(_why(program)) or "Common steps only")
            for program in sorted(programs, key=lambda program: (ORDER[program.effort], program.name))
        ],
    )
    return "\n".join(out).rstrip() + "\n"


def _why(program: Program) -> list:
    return [reason for reason, effort in program.reasons.items() if effort != EASY]


def table(scan: Scan) -> str:
    """One row for each program, for a spreadsheet."""
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(["program", "lines", "effort", "why", "procs", "data_steps", "possible_password_lines"])
    for program in scan.programs:
        name = f"'{program.name}" if program.name[0] in "=+-@" else program.name  # never a formula
        writer.writerow(
            [
                name,
                program.lines,
                program.effort,
                "; ".join(_why(program)),
                " ".join(sorted(proc.upper() for proc in program.procs)),
                program.data_steps,
                " ".join(map(str, program.passwords)),
            ]
        )
    return text.getvalue()


def summary(scan: Scan) -> str:
    efforts = scan.by_effort()
    out = [f"Scanned {len(scan.programs):,} programs.", ""]
    out += [f"  {effort:10}{efforts[effort]:>6,}" for effort in ORDER]
    if procs := _count(scan.programs, lambda program: program.procs)[:8]:
        out += ["", "Most used PROCs: " + ", ".join(f"{proc.upper()} ({used})" for proc, used in procs)]
    if missing := scan.missing_macros():
        out.append(f"Macros that aren't in this folder: {len(missing)}")
    if found := sum(1 for program in scan.programs if program.passwords):
        out.append(f"Programs that may contain a password: {found}")
    if problems := len(scan.unread) + sum(1 for program in scan.programs if program.warnings):
        out.append(f"Programs that couldn't be fully read: {problems}")
    if scan.projects:
        out.append(f"Enterprise Guide projects not scanned: {scan.projects}")
    return "\n".join(out)
