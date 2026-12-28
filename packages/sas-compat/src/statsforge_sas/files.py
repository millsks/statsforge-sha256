"""Read SAS files, including unusual ones, and explain the ones that can't be read.

pyreadstat does the reading. This adds what it leaves out: dates in every SAS date format, text in
more encodings, labels only when they're complete, and errors that say what to do.
"""

import re
import warnings
from dataclasses import dataclass, field
from datetime import date, time
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat

from .database import DataError

DATASET, TRANSPORT = ".sas7bdat", ".xpt"
SIGNATURE = bytes.fromhex("000000000000000000000000c2ea8160b31411cfbd92080009c7318c181f1011")

# Files that belong to SAS but hold no data this can read.
OTHER_FILES = {
    ".sas7bvew": "a SAS view, which is a stored query. In SAS, save its result as a dataset",
    ".cpt": "a PROC CPORT file. In SAS, unpack it with PROC CIMPORT and save the datasets",
    ".sd2": "a SAS version 6 dataset. In SAS, copy it to a current library",
    ".ssd01": "a SAS version 6 dataset. In SAS, copy it to a current library",
    ".sd7": "a SAS dataset with a short file name. Rename it to end in .sas7bdat",
}

# SAS stores these as numbers. The format says what the number counts. Widths are removed first.
_SEPARATED = ("", "B", "C", "D", "N", "P", "S")
_DAYS = {
    *"DATE DAY DOWNAME JULDAY JULIAN MONNAME MONTH MONYY NENGO PDJULG PDJULI QTR QTRR WEEKDATE WEEKDATX".split(),
    *"WEEKDAY WEEKU WEEKV WEEKW WORDDATE WORDDATX YEAR YYMON B8601DA E8601DA IS8601DA NLDATE".split(),
    *(f"{name}{mark}" for name in ("DDMMYY", "MMDDYY", "YYMMDD", "MMYY", "YYMM", "YYQ") for mark in _SEPARATED),
    *(f"YYQ{mark}R" if mark else "YYQR" for mark in _SEPARATED),
}
_DATETIMES = set(
    "DATETIME DATEAMPM DTDATE DTMONYY DTWKDATX DTYEAR DTYYQC MDYAMPM NLDATM IS8601DT "
    "B8601DN B8601DT B8601DX B8601DZ B8601LX E8601DN E8601DT E8601DX E8601DZ E8601LX".split()
)
_TIMES = set("TIME TIMEAMPM HHMM HOUR MMSS TOD NLTIME IS8601TM B8601TM E8601TM".split())

# Python dates run from year 1 to 9999. These are seconds from the start of 1960, where SAS begins.
_FIRST = (date.min - date(1960, 1, 1)).days * 86400
_LAST = ((date.max - date(1960, 1, 1)).days + 1) * 86400

# Encodings that pyreadstat gets wrong or can't open everywhere: the code in the file, the name SAS
# uses, and Python's name. With no Python name, only plain English letters can be read.
_ENCODINGS = {
    68: ("wvietnamese", "cp1258"),
    69: ("macroman", "mac_roman"),
    70: ("macarabic", "mac_arabic"),
    71: ("machebrew", None),
    72: ("macgreek", "mac_greek"),
    73: ("macthai", None),
    75: ("macturkish", "mac_turkish"),
    76: ("macukraine", "mac_cyrillic"),
    128: ("pc1381", None),
    137: ("pc942", None),
    163: ("maciceland", "mac_iceland"),
    245: ("maccroatian", "mac_croatian"),
    247: ("macromania", "mac_romanian"),
}


@dataclass
class SasFile:
    frame: pd.DataFrame
    labels: dict  # column -> description
    formats: dict  # column -> SAS format, such as "DATE9."
    codes: dict = field(default_factory=dict)  # column -> special missing values, such as "A" for .A


def read_sas_file(
    path, columns=None, rows=0, encoding=None, special_missing=False, catalog=None, names_only=False
) -> SasFile:
    """Read a .sas7bdat or .xpt file. ``rows=0`` means all of them."""
    path = Path(path)
    transport = path.suffix.lower() == TRANSPORT
    stored = _check(path, transport)
    ours = None if encoding or transport else _ENCODINGS.get(stored)
    options = {
        "metadataonly": names_only,
        "row_limit": rows,
        "disable_datetime_conversion": True,
        "encoding": "ISO-8859-1" if ours else encoding,  # keeps every byte, to decode here
    }
    if columns is not None:
        options["usecols"] = _find_columns(path, columns, encoding, ours)
    if special_missing and not transport:
        options["user_missing"] = True
    frame, about = _call(path, transport, options)
    labels, formats = dict(about.column_names_to_labels), dict(about.original_variable_types)
    if ours:
        frame, labels = _decode(path, frame, labels, *ours)
        formats = dict(zip(frame.columns, formats.values(), strict=True))
    result = SasFile(frame, labels, formats)
    if options.get("user_missing"):
        for name in about.missing_user_values:
            _separate_codes(result, name)
    if not names_only:
        left = [name for name in frame.columns if not _convert_dates(result, name)]
        if left:
            warnings.warn(
                f"These columns in {path.name} hold values that don't fit their date or time format, so they were "
                f"kept as numbers: {', '.join(f'{name} ({result.formats[name]})' for name in left)}",
                stacklevel=3,
            )
        if catalog:
            _apply_catalog(path, result, Path(catalog), about.file_encoding)
    return result


def _check(path: Path, transport: bool) -> int:
    """Look at the first bytes, so that a wrong file gets a clear message. Returns the encoding's code."""
    with path.open("rb") as file:
        start = file.read(400)
    if start.startswith(b"**COMPRESSED**") or b"LIB CONTROL" in start[:200]:
        raise DataError(f"{path.name} is {OTHER_FILES['.cpt']}.")
    if transport:
        if not start.startswith(b"HEADER RECORD*******LIB"):
            raise DataError(f"{path.name} isn't a SAS transport file, or it's damaged.")
        if path.stat().st_size % 80:  # every record is 80 bytes, and nothing else shows that rows are gone
            raise DataError(f"{path.name} was cut short, so rows may be missing. Copy it again.")
        return 0
    if len(start) < 288 or start[:32] != SIGNATURE:
        raise DataError(f"{path.name} isn't a SAS dataset, or it's damaged. Copy it again and check its size.")
    return start[70]


def _call(path: Path, transport: bool, options: dict):
    reader = pyreadstat.read_xport if transport else pyreadstat.read_sas7bdat
    try:
        return reader(str(path), **options)
    except (pyreadstat.ReadstatError, UnicodeError) as error:
        reason = str(error)
        if isinstance(error, UnicodeError) or "byte sequence" in reason or "convert string" in reason:
            raise DataError(
                f"The text in {path.name} doesn't match the encoding the file says it uses. "
                'Give the right one, such as read(encoding="utf-8") or read(encoding="windows-1252").'
            ) from error
        if "character set" in reason:
            raise DataError(
                f"{path.name} uses a text encoding that can't be read here. In SAS, save a copy as UTF-8, "
                "with the dataset option encoding='utf-8'."
            ) from error
        if "allocate memory" in reason:
            raise DataError(f"{path.name} has no columns, or it's damaged.") from error
        raise DataError(
            f"{path.name} can't be read. It may be encrypted, damaged or cut short. Open it in SAS. If it opens "
            "there, save a copy without encryption."
        ) from error


def _find_columns(path, wanted, encoding, ours) -> list:
    """Names ignore case, as in SAS."""
    known = read_sas_file(path, encoding=encoding, names_only=True).frame.columns
    by_name = {name.lower(): name for name in known}
    if missing := [name for name in wanted if name.lower() not in by_name]:
        raise KeyError(f"No column {', '.join(missing)} in {path.name}. Found: {', '.join(known)}")
    found = [by_name[name.lower()] for name in wanted]
    # The reader matches names before they're decoded.
    return [name.encode(ours[1] or "ascii").decode("latin-1") for name in found] if ours else found


def _decode(path, frame, labels, name, codec):
    def text(value):
        if not isinstance(value, str) or value.isascii():
            return value
        if codec is None:
            raise DataError(
                f"{path.name} uses the {name} encoding, and only its plain English letters can be read here. "
                "In SAS, save a copy as UTF-8, with the dataset option encoding='utf-8'."
            )
        try:
            return value.encode("latin-1").decode(codec)
        except UnicodeError as error:
            raise DataError(f"The text in {path.name} doesn't match the encoding the file says it uses.") from error

    for column in frame.columns:
        if not pd.api.types.is_numeric_dtype(frame[column].dtype):
            frame[column] = frame[column].map(text)
    names = [text(column) for column in frame.columns]
    return frame.set_axis(names, axis=1), {text(key): text(value) for key, value in labels.items()}


def _separate_codes(result: SasFile, name: str):
    """Special missing values arrive as letters among the numbers."""
    values = result.frame[name].astype(object)
    special = values.map(lambda value: isinstance(value, str)).to_numpy(bool)
    result.codes[name] = np.where(special, values, "")
    result.frame[name] = pd.to_numeric(values.mask(special, None)).astype(float)


def format_name(sas_format) -> str:
    """``DATE9.`` becomes ``DATE``. Names never end in a digit, so what follows is the width."""
    return re.sub(r"\d*\.?\d*$", "", (sas_format or "").upper())


def _convert_dates(result: SasFile, name: str) -> bool:
    """Turn a column's numbers into dates or times. Returns False if its format says to, but they don't fit."""
    kind = format_name(result.formats.get(name))
    values = result.frame[name]
    if kind not in _DAYS | _DATETIMES | _TIMES or not pd.api.types.is_numeric_dtype(values.dtype):
        return True
    numbers = values.to_numpy(float)
    blank = np.isnan(numbers)
    if kind in _TIMES:
        if ((numbers >= 0) & (numbers < 86400) | blank).all():
            result.frame[name] = pd.Series(
                [None if gone else _time(value) for value, gone in zip(numbers, blank, strict=True)],
                dtype=object,
                index=values.index,
            )
        elif kind == "TOD":  # shows the time from a date and time, so the number could be either
            return False
        else:  # a length of time, such as 30 hours
            result.frame[name] = _count(numbers, blank)
        return True
    seconds = numbers if kind in _DATETIMES else np.floor(numbers) * 86400
    if not ((seconds >= _FIRST) & (seconds < _LAST) | blank).all():
        return False
    moments = pd.Series(np.datetime64("1960-01-01", "us") + _count(seconds, blank), index=values.index)
    if kind in _DAYS:
        moments = moments.dt.date.astype(object).where(~blank, None)
    result.frame[name] = moments
    return True


def _count(seconds, blank) -> np.ndarray:
    whole = np.round(np.where(blank, 0, seconds) * 1e6).astype("int64").astype("m8[us]")
    whole[blank] = np.timedelta64("NaT", "us")
    return whole


def _time(seconds: float) -> time:
    micro = min(round(seconds * 1e6), 86_400_000_000 - 1)
    whole, micro = divmod(micro, 1_000_000)
    return time(whole // 3600, whole // 60 % 60, whole % 60, micro)


def _apply_catalog(path: Path, result: SasFile, catalog: Path, encoding):
    """Replace stored values with their labels, but only in columns where every value has one.

    The reader keeps only the first value of a range such as 600 - 720, so a partly labeled
    column would mix labels with numbers.
    """
    wanted = {name: format_name(kind) for name, kind in result.formats.items() if format_name(kind)}
    formats = None
    for attempt in dict.fromkeys((None, encoding, "UTF-8")):
        try:
            found = pyreadstat.read_sas7bcat(str(catalog), encoding=attempt)[1].value_labels
            formats = {format_name(name): labels for name, labels in found.items()}
            break
        except pyreadstat.ReadstatError, UnicodeError:
            continue
    if formats is None:
        warnings.warn(f"{catalog.name} can't be read, so {path.name} shows stored values, not labels.", stacklevel=4)
        return
    partial = []
    for name, kind in wanted.items():
        labels = formats.get(kind)
        if not labels or name not in result.frame:
            continue
        values = result.frame[name]
        present = set(values.dropna().unique()) - {""}
        if not present:
            continue
        if present <= set(labels):
            result.frame[name] = values.map({value: labels[value] for value in present}).astype("category")
        else:
            partial.append(f"{name} ({kind}.)")
    if partial:
        warnings.warn(
            f"These columns in {path.name} show stored values, because {catalog.name} doesn't have a label for "
            f"every value: {', '.join(partial)}. Formats with ranges can't be read yet.",
            stacklevel=4,
        )
