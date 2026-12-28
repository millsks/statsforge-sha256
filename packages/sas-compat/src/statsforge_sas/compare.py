"""Compare a table with SAS output, value by value, and keep a report as evidence.

>>> from statsforge_sas import compare
>>> result = compare(totals, "totals.sas7bdat", key="REGION")
>>> result.matches
>>> result.report("totals-check.html")
"""

import hashlib
import html
import platform
from dataclasses import dataclass, field
from datetime import UTC, datetime, time
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat

from .library import Dataset

# Two calculations of the same number can differ in their last digits, because computers round
# as they go. One part in a billion allows for that and nothing else.
RELATIVE = 1e-9
ABSOLUTE = 1e-12
KEPT = 1000  # differences stored for each column
SHOWN = 50  # differences in a report
KINDS = {"number": "numbers", "text": "text", "date": "dates", "time": "times"}


@dataclass
class _Source:
    frame: pd.DataFrame
    codes: dict = field(default_factory=dict)  # column -> special missing codes, such as "A" for .A
    description: str = "A table in memory"
    reads_codes: bool = False
    note: str = ""


@dataclass
class Comparison:
    """The result. ``matches`` is True only when every SAS column and row was found and agrees."""

    matches: bool
    columns: pd.DataFrame  # one row for each column
    differences: pd.DataFrame  # the first 1,000 for each column
    only_statsforge: pd.DataFrame  # rows, by key or number
    only_sas: pd.DataFrame
    notes: list
    settings: dict

    def __repr__(self):
        checked, different = int(self.columns["compared"].sum()), int(self.columns["different"].sum())
        lines = ["Matches SAS" if self.matches else "Doesn't match SAS"]
        lines.append(f"{checked:,} values compared in {len(self.columns)} columns, {different:,} different")
        for name, rows in (("Statsforge", self.only_statsforge), ("SAS", self.only_sas)):
            if len(rows):
                lines.append(f"{len(rows):,} rows only in {name}")
        for row in self.columns[self.columns["result"] != "Matches"].itertuples():
            cause = f" Possible cause: {row.possible_cause}" if row.possible_cause else ""
            lines.append(f"- {row.column}: {row.result}.{cause}")
        return "\n".join([*lines, *(f"Note: {note}" for note in self.notes)])

    def _repr_html_(self):
        return _html(self._blocks(values=True))

    def report(self, path, title: str = "Comparison with SAS", values: bool = True) -> Path:
        """Save a report as .html or .md. Use ``values=False`` to leave the data itself out."""
        path = Path(path)
        blocks = self._blocks(values)
        if path.suffix.lower() == ".html":
            text = (
                f'<!doctype html><html lang="en"><meta charset="utf-8"><title>{html.escape(title)}</title>'
                "<style>body{font:16px/1.5 system-ui,sans-serif;color:#1c2830;max-width:1000px;margin:40px auto;"
                "padding:0 20px}table{border-collapse:collapse;margin:12px 0}th,td{border:1px solid #d5d8d6;"
                "padding:6px 10px;text-align:left}th{background:#f5f4f0}div{overflow-x:auto}</style>"
                f"<h1>{html.escape(title)}</h1>{_html(blocks)}</html>\n"
            )
        elif path.suffix.lower() == ".md":
            text = f"# {_plain(title)}\n\n{_markdown(blocks)}"
        else:
            raise ValueError("The report's name has to end in .html or .md.")
        path.write_text(text, encoding="utf-8")
        return path

    def _blocks(self, values: bool) -> list:
        blocks = [("text", "Result: " + ("matches SAS" if self.matches else "doesn't match SAS"))]
        checked, different = int(self.columns["compared"].sum()), int(self.columns["different"].sum())
        blocks.append(("text", f"{checked:,} values compared in {len(self.columns)} columns, {different:,} different."))
        blocks += [("heading", "What was compared"), ("table", ["Setting", "Value"], list(self.settings.items()))]
        blocks += [("heading", "Columns")]
        shown = self.columns.drop(columns=[] if values else ["largest_difference"])
        blocks.append(("table", [name.replace("_", " ").capitalize() for name in shown], shown.to_numpy().tolist()))
        if self.notes:
            blocks += [("heading", "Notes"), ("list", self.notes)]
        if not values:
            blocks.append(("text", "Values and keys were left out of this report."))
        elif len(self.differences):
            blocks.append(("heading", "Differences"))
            if different > SHOWN:
                blocks.append(("text", f"The first {min(SHOWN, len(self.differences))} of {different:,}."))
            rows = self.differences.head(SHOWN).to_numpy(object).tolist()
            rows = [[*row[:-1], "" if pd.isna(row[-1]) else f"{row[-1]:.6g}"] for row in rows]
            blocks.append(("table", list(self.differences), rows))
        for name, rows in (("Statsforge", self.only_statsforge), ("SAS", self.only_sas)):
            if len(rows):
                blocks += [("heading", f"Rows only in {name}"), ("text", f"{len(rows):,} rows.")]
                if values:
                    blocks.append(("table", list(rows), rows.head(SHOWN).to_numpy().tolist()))
        return blocks


def compare(statsforge, sas, key=None, tolerance=None, tolerances=None, ignore=()) -> Comparison:
    """Compare a Statsforge table with a SAS dataset.

    Each side is a table, a SAS or Parquet file, or a dataset from ``lib()``.

    key: column or columns that identify a row. Without it, rows are compared in order.
    tolerance: largest difference to accept in any number. The default allows only for the way
        computers round: one part in a billion, and whole numbers have to be equal.
    tolerances: the same for single columns, such as ``{"MEAN": 0.005}``. For dates and times, in seconds.
    ignore: columns to leave out, such as ``["_TYPE_", "_FREQ_"]``.
    """
    ours, theirs = _load(statsforge), _load(sas)
    ignored = {name.lower() for name in _names(ignore)}
    keys = [name.lower() for name in _names(key)]
    limits = {name.lower(): limit for name, limit in (tolerances or {}).items()}
    left, right = _by_name(ours.frame, "Statsforge"), _by_name(theirs.frame, "SAS")
    for name in keys:
        if name not in left or name not in right:
            raise ValueError(f"The key {name!r} has to be in both tables.")
    if unknown := (set(limits) | ignored) - set(left) - set(right):
        raise ValueError(f"No column called {', '.join(sorted(unknown))}.")
    if any(limit is not None and not limit >= 0 for limit in (tolerance, *limits.values())):
        raise ValueError("A tolerance can't be negative.")

    notes = [source.note for source in (ours, theirs) if source.note]
    shared = [name for name in right if name in left and name not in ignored and name not in keys]
    missing = [right[name] for name in right if name not in left and name not in ignored]
    extra = [left[name] for name in left if name not in right and name not in ignored]
    if not shared:
        raise ValueError("The tables have no columns to compare.")
    if extra:
        notes.append(f"Columns only in Statsforge, not compared: {', '.join(map(str, extra))}")

    at_left, at_right, only_left, only_right, labels = _match_rows(ours.frame, theirs.frame, left, right, keys, notes)
    rows, details = [], []
    for name in shared:
        row, detail = _column(
            ours, theirs, left[name], right[name], at_left, at_right, limits.get(name, tolerance), name in limits, notes
        )
        rows.append(row)
        if detail is not None:
            found, one, two, gap = detail
            found = found[:KEPT]
            table = labels(found)
            table["column"], table["statsforge"], table["sas"] = right[name], one[:KEPT], two[:KEPT]
            table["difference"] = gap[:KEPT]
            details.append(table.astype(object))
    for name in missing:
        rows.append([name, 0, 0, "Missing from Statsforge", "", "", ""])
    if not len(at_left):
        notes.append("No rows could be compared.")
    columns = pd.DataFrame(
        rows,
        columns=["column", "compared", "different", "result", "largest_difference", "accepted", "possible_cause"],
    )
    differences = (
        pd.concat(details, ignore_index=True)
        if details
        else pd.DataFrame(columns=[*(keys or ["row"]), "column", "statsforge", "sas", "difference"])
    )
    matches = bool(
        len(at_left) and not len(only_left) and not len(only_right) and (columns["result"] == "Matches").all()
    )
    if not matches and not keys and len(ours.frame) == len(theirs.frame):
        notes.append("Rows were compared in order. If the order can differ, give a key that identifies each row.")
    settings = {
        "Statsforge": f"{ours.description}, {len(ours.frame):,} rows",
        "SAS": f"{theirs.description}, {len(theirs.frame):,} rows",
        "Rows matched by": ", ".join(str(right[name]) for name in keys) or "Their order",
        "Default tolerance": _accepted(tolerance),
        "Columns ignored": ", ".join(sorted(ignored)) or "None",
        "Compared on": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "Software": f"Python {platform.python_version()}, pandas {pd.__version__}, pyreadstat {pyreadstat.__version__}",
    }
    return Comparison(matches, columns, differences, only_left, only_right, notes, settings)


def _names(value) -> list:
    return [] if value is None else [value] if isinstance(value, str) else list(value)


def _by_name(frame, side) -> dict:
    """SAS ignores case in names, so match on lowercase."""
    names = {}
    for name in frame.columns:
        if str(name).lower() in names:
            raise ValueError(f"The {side} table has two columns called {name!r}. Capital letters don't count.")
        names[str(name).lower()] = name
    return names


def _load(source) -> _Source:
    if isinstance(source, Dataset):
        source = source.path
    if isinstance(source, str | Path):
        path = Path(source)
        with path.open("rb") as file:
            description = f"{path.name} (SHA-256 {hashlib.file_digest(file, 'sha256').hexdigest()})"
        suffix = path.suffix.lower()
        if suffix == ".parquet":
            return _Source(pd.read_parquet(path), description=description)
        if suffix == ".xpt":
            note = f"{path.name} is a transport file, so special missing values such as .A look like ordinary ones."
            return _Source(pyreadstat.read_xport(str(path))[0], description=description, note=note)
        if suffix != ".sas7bdat":
            raise ValueError("Files have to end in .sas7bdat, .xpt or .parquet.")
        frame, about = pyreadstat.read_sas7bdat(str(path), user_missing=True)
        codes = {}
        for name in about.missing_user_values:
            # These arrive as letters among the numbers. Numbers and dates are never text here.
            special = frame[name].map(lambda value: isinstance(value, str)).to_numpy(bool)
            codes[name] = np.where(special, frame[name].astype(object), "")
            rest = frame[name].astype(object).mask(special, None)
            frame[name] = pd.Series(rest.tolist(), dtype=object, index=frame.index).infer_objects()
        return _Source(frame, codes, description, reads_codes=True)
    if hasattr(source, "to_pandas"):  # Polars and Arrow tables
        source = source.to_pandas()
    elif not isinstance(source, pd.DataFrame) and hasattr(source, "read"):  # a table from lib()
        source = source.read()
    if not isinstance(source, pd.DataFrame):
        raise TypeError("Give a table, a file or a dataset from lib().")
    return _Source(source)


def _plain_values(series: pd.Series, side: str):
    """Return (kind, values). Dates and times become seconds, and every missing value becomes NaN or None."""
    if isinstance(series.dtype, pd.CategoricalDtype):
        series = series.astype(series.cat.categories.dtype)
    dtype = series.dtype
    if series.isna().all():
        return "empty", np.full(len(series), np.nan)
    if isinstance(dtype, pd.DatetimeTZDtype):
        raise TypeError(f"{series.name!r} in the {side} table has a time zone. Remove it first, because SAS has none.")
    if pd.api.types.is_bool_dtype(dtype) or pd.api.types.is_numeric_dtype(dtype):
        return "number", series.to_numpy(dtype=float, na_value=np.nan)
    if pd.api.types.is_datetime64_dtype(dtype):
        return "date", _seconds(series)
    if pd.api.types.is_timedelta64_dtype(dtype):
        return "time", series.dt.total_seconds().to_numpy(float)
    present = series[series.notna()]
    types = {type(value) for value in present.unique()}
    if all(issubclass(kind, str) for kind in types):
        text = series.astype(object).where(series.notna(), "").str.rstrip(" ")
        return "text", text.where(text != "", None).to_numpy(object)
    if all(issubclass(kind, int | float | Decimal | np.number | np.bool_) for kind in types):
        return "number", np.array([np.nan if pd.isna(value) else float(value) for value in series])
    if all(issubclass(kind, time) for kind in types):
        return "time", np.array([np.nan if pd.isna(value) else _time(value) for value in series])
    if all(hasattr(kind, "year") for kind in types):
        return "date", _seconds(pd.Series(series.tolist()).astype("datetime64[us]"))
    raise TypeError(f"{series.name!r} in the {side} table mixes kinds of values, so it can't be compared.")


def _seconds(series) -> np.ndarray:
    """Seconds since 1970, with fractions kept exactly to a microsecond for any likely date."""
    numbers = series.astype("datetime64[us]").to_numpy()
    return np.where(np.isnat(numbers), np.nan, numbers.astype("int64") / 1e6)


def _time(value) -> float:
    return value.hour * 3600 + value.minute * 60 + value.second + value.microsecond / 1e6


def _match_rows(ours, theirs, left, right, keys, notes):
    """Pair up the rows. Returns positions on both sides, leftover rows, and a function that labels rows."""
    if not keys:
        shared = min(len(ours), len(theirs))
        if len(ours) != len(theirs):
            notes.append("The tables have different numbers of rows, and no key was given, so rows may be misaligned.")
        rest = [pd.DataFrame({"row": np.arange(shared, len(frame)) + 1}) for frame in (ours, theirs)]
        position = np.arange(shared)
        return position, position, *rest, lambda found: pd.DataFrame({"row": found + 1})

    sides = []
    kinds = {}
    for frame, names, side in ((ours, left, "Statsforge"), (theirs, right, "SAS")):
        table = {}
        for name in keys:
            kind, values = _plain_values(frame[names[name]].reset_index(drop=True), side)
            if kinds.setdefault(name, kind) != kind and "empty" not in (kinds[name], kind):
                raise TypeError(f"The key {name!r} holds {KINDS[kinds[name]]} in Statsforge and {KINDS[kind]} in SAS.")
            table[name] = pd.Series(values, dtype=object if kind == "text" else float)
        table = pd.DataFrame(table)
        if repeated := int(table.duplicated().sum()):
            raise ValueError(
                f"The key {', '.join(keys)} doesn't identify one row: {repeated:,} rows in the {side} table repeat "
                "an earlier one. Add another column to the key."
            )
        sides.append(table.assign(**{f"at {side}": np.arange(len(table))}))
    both = sides[0].merge(sides[1], on=keys, how="outer")
    one, two = both["at Statsforge"], both["at SAS"]
    paired = both[one.notna() & two.notna()].sort_values("at SAS")
    at_left, at_right = paired["at Statsforge"].to_numpy(int), paired["at SAS"].to_numpy(int)
    if (np.diff(at_left) < 0).any():
        notes.append("The rows are in a different order. That was ignored, because a key was given.")

    def named(frame, names, positions):
        table = frame[[names[name] for name in keys]].iloc[positions].reset_index(drop=True)
        return table.set_axis([str(right[name]) for name in keys], axis=1)

    only_left = named(ours, left, np.sort(one[two.isna()].to_numpy(int)))
    only_right = named(theirs, right, np.sort(two[one.isna()].to_numpy(int)))
    return at_left, at_right, only_left, only_right, lambda found: named(theirs, right, at_right[found])


def _column(ours, theirs, left, right, at_left, at_right, limit, own_limit, notes):
    """Compare one column. Returns its summary row, and the details when something differs."""
    kind, one = _plain_values(ours.frame[left], "Statsforge")
    other, two = _plain_values(theirs.frame[right], "SAS")
    count = len(at_left)
    if "empty" not in (kind, other) and kind != other:
        cause = f"Statsforge has {KINDS[kind]} and SAS has {KINDS[other]}"
        return [right, count, count, "Different kinds of data", "", "", cause], None
    kind = other if kind == "empty" else kind
    one, two = one[at_left], two[at_right]
    gone_one, gone_two = pd.isna(one), pd.isna(two)
    both = ~gone_one & ~gone_two
    same = gone_one & gone_two
    gap = np.full(count, np.nan)
    accepted = "Exact"
    if kind in ("number", "date", "time"):
        a, b = one[both].astype(float), two[both].astype(float)
        with np.errstate(invalid="ignore"):
            gap[both] = a - b
            apart, size = np.abs(a - b), np.maximum(np.abs(a), np.abs(b))
            if limit is not None:
                # The tiny extra keeps 0.125 and 0.12 within 0.005 despite how computers store them.
                close = apart <= limit + size * 1e-14
                accepted = _accepted(limit) + (" seconds" if kind != "number" else "")
            elif kind == "number":
                close = apart <= np.maximum(size * RELATIVE, ABSOLUTE)
                close &= ~((a == np.floor(a)) & (b == np.floor(b)))  # account numbers and counts must be equal
                accepted = _accepted(None)
            else:
                close = apart <= 1e-6
            same[both] = close | (a == b)
        if kind == "number" and limit is None and size.size and pd.api.types.is_integer_dtype(ours.frame[left].dtype):
            if size.max() > 2**53:
                notes.append(f"{right} has whole numbers too long for SAS, which keeps about 15 digits.")
    elif kind == "text":
        if own_limit:
            raise ValueError(f"{right!r} holds text, so it can't have a tolerance.")
        same[both] = one[both] == two[both]

    _special_missing(ours, theirs, left, right, at_left, at_right, same, notes)
    found = np.flatnonzero(~same)
    largest = np.nanmax(np.abs(gap)) if kind != "text" and both.any() else np.nan
    largest = "" if np.isnan(largest) else f"{largest:.6g}"
    if not len(found):
        return [right, count, 0, "Matches", largest, accepted, ""], None
    cause = _possible_cause(kind, str(right), one, two, gap, found, gone_one, gone_two)
    share = f"{len(found):,} of {count:,} values differ"
    shown = [
        ours.frame[left].iloc[at_left[found[:KEPT]]].astype(object).tolist(),
        theirs.frame[right].iloc[at_right[found[:KEPT]]].astype(object).tolist(),
    ]
    for side, name, positions, values in ((ours, left, at_left, shown[0]), (theirs, right, at_right, shown[1])):
        if name in side.codes:
            for place, code in enumerate(side.codes[name][positions[found[:KEPT]]]):
                if code:
                    values[place] = f".{code}"
    return [right, count, len(found), share, largest, accepted, cause], (found, *shown, gap[found])


def _special_missing(ours, theirs, left, right, at_left, at_right, same, notes):
    """SAS has 28 kinds of missing value. Compare them when both sides have them, and say so when one doesn't."""
    one, two = ours.codes.get(left), theirs.codes.get(right)
    if ours.reads_codes and theirs.reads_codes:
        blank = np.full(len(same), "", dtype=object)
        same &= (one[at_left] if one is not None else blank) == (two[at_right] if two is not None else blank)
    elif two is not None and (used := sorted({code for code in two[at_right] if code})):
        notes.append(
            f"{right} has special missing values in SAS ({', '.join('.' + code for code in used)}). "
            "Statsforge has one kind of missing value, so the difference between them is lost."
        )


def _possible_cause(kind, name, one, two, gap, found, gone_one, gone_two) -> str:
    """Recognize common reasons. These are hints, and a person has to confirm them."""
    a, b, gone_a, gone_b = one[found], two[found], gone_one[found], gone_two[found]
    if gone_a.all():
        return "Every one of these values is missing in Statsforge"
    if gone_b.all():
        if kind == "number" and (a.astype(float) == 0).all():
            return "SAS returns missing for the sum of nothing but missing values, and pandas returns 0"
        return "Every one of these values is missing in SAS"
    if (gone_a | gone_b).any():
        return ""
    if kind == "text":
        if all(x.strip().lower() == y.strip().lower() for x, y in zip(a, b, strict=True)):
            return "Only capital letters or leading spaces differ"
        return ""
    a, b, apart = a.astype(float), b.astype(float), gap[found]
    if kind == "date":
        days = apart / 86400
        if np.allclose(days, days[0]) and abs(abs(days[0]) - 3653) < 1e-6:
            return "Dates are 3,653 days apart: SAS counts days from 1960, and Python from 1970"
        return f"Every difference is {days[0]:g} days" if len(found) > 1 and np.allclose(days, days[0]) else ""
    if kind == "time":
        return ""
    for digits in range(7):
        if np.array_equal(np.round(two[~gone_two].astype(float), digits), two[~gone_two].astype(float)):
            if (np.abs(apart) <= 0.5 * 10.0**-digits * (1 + 1e-9)).all():
                return f"The SAS values are rounded to {digits} decimal places"
            break
    short = name.lower().lstrip("_")
    if short in ("median", "q1", "q3", "qrange") or short.lstrip("p").isdigit() and short.startswith("p"):
        return "SAS and pandas work out percentiles differently"
    if len(found) > 1 and (b != 0).all() and np.allclose(a / b, a[0] / b[0], rtol=1e-6):
        ratio = a[0] / b[0]
        if np.isclose(ratio, 0.01):
            return "SAS has percentages, and Statsforge has fractions"
        if np.isclose(ratio, -1):
            return "The signs are opposite. For a model, check which outcome each one predicts"
        return f"Every Statsforge value is {ratio:.6g} times the SAS value"
    if any(word in short for word in ("std", "stddev", "variance")) or short == "var":
        if (a < b).all():
            return "SAS divides by n - 1 by default, and NumPy divides by n"
    return ""


def _accepted(limit) -> str:
    return "One part in a billion; whole numbers exact" if limit is None else f"{limit:g}"


def _cell(value) -> str:
    if value is None or value is pd.NaT or (isinstance(value, float) and np.isnan(value)):
        return "(missing)"
    if isinstance(value, float):
        return repr(float(value))
    return str(value)


def _plain(text) -> str:
    """Text that Markdown shows as it is."""
    text = " ".join(str(text).split())
    return "".join("\\" + letter if letter in "\\`*_{}[]<>|#" else letter for letter in text)


def _markdown(blocks) -> str:
    out = []
    for kind, *content in blocks:
        if kind == "heading":
            out += [f"## {content[0]}", ""]
        elif kind == "text":
            out += [_plain(content[0]), ""]
        elif kind == "list":
            out += [f"- {_plain(item)}" for item in content[0]] + [""]
        else:
            headings, rows = content
            out.append("| " + " | ".join(_plain(heading) for heading in headings) + " |")
            out.append("| " + " | ".join("---" for _ in headings) + " |")
            out += ["| " + " | ".join(_plain(_cell(value)) for value in row) + " |" for row in rows] + [""]
    return "\n".join(out)


def _html(blocks) -> str:
    out = []
    for kind, *content in blocks:
        if kind == "heading":
            out.append(f"<h2>{html.escape(content[0])}</h2>")
        elif kind == "text":
            out.append(f"<p>{html.escape(content[0])}</p>")
        elif kind == "list":
            out.append("<ul>" + "".join(f"<li>{html.escape(item)}</li>" for item in content[0]) + "</ul>")
        else:
            headings, rows = content
            head = "".join(f"<th>{html.escape(str(heading))}</th>" for heading in headings)
            body = "".join(
                "<tr>" + "".join(f"<td>{html.escape(_cell(value))}</td>" for value in row) + "</tr>" for row in rows
            )
            out.append(f"<div><table><tr>{head}</tr>{body}</table></div>")
    return "".join(out)
