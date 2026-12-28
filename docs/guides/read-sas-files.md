# Read SAS files

An administrator connects each team's SAS folder as a [library](../../README.md#run-it). Then anyone on the team can open its files by name:

```python
from statsforge_sas import lib

accounts = lib("risk")["accounts"].read()
```

Names ignore capital letters, as in SAS. Files are only read, never changed.

| Option | What it does |
| --- | --- |
| `columns=["ID", "BALANCE"]` | Reads only these columns, which is faster for wide files |
| `labels=False` | Keeps stored values instead of their labels |
| `encoding="windows-1252"` | Reads text correctly when the file is marked with the wrong encoding |

Use `.head()` for the first few rows, and `.labels` for the column descriptions.

## What can be read

| Kind of file | Supported |
| --- | --- |
| Datasets (`.sas7bdat`) from SAS 7 and later, on Windows or Unix | Yes |
| Transport files (`.xpt`), versions 5 and 8 | Yes |
| Compressed datasets, with `COMPRESS=CHAR` or `COMPRESS=BINARY` | Yes |
| Datasets with deleted rows | Yes. Deleted rows stay deleted. |
| Text in UTF-8, Windows, ISO, Mac and most Asian encodings | Yes |
| Text in Mac Hebrew, Mac Thai, `pc942` or `pc1381` | Only plain English letters |
| Format catalogs (`formats.sas7bcat`) that list single values | Yes |
| Format catalogs with ranges, such as `600 - 720` | Not yet. Stored values are shown, with a warning. |
| Encrypted datasets | No. Save a copy without encryption. |
| Views, `PROC CPORT` files and version 6 datasets | No. The message says how to convert them. |

There was no encrypted file to test with, so its message may be less clear than the others.

## Dates and times

SAS stores dates as numbers, and a format says how to show them. Any SAS date format becomes a date here, even one that shows only part of it. A column with `MONYY7.` shows `JAN2026` in SAS and holds a full date.

| SAS format | What you get |
| --- | --- |
| Dates, such as `DATE9.` and `MONYY7.` | Dates |
| Dates with times, such as `DATETIME20.` and `DTDATE9.` | Dates with times |
| Times, such as `TIME8.` | Times of day. If any value is negative or 24 hours or more, the whole column becomes lengths of time. |

If a column's numbers can't be dates, they stay as numbers and you see a warning.

## Labels

If the folder has a `formats.sas7bcat` file, coded values are replaced with their labels, such as `1` with `Male`. This happens only when every value in the column has a label. Otherwise the column keeps its stored values, so labels and numbers are never mixed.

## Missing values

Special missing values, `.A` to `.Z` and `._`, become ordinary missing values. [Comparing with SAS](compare-with-sas.md) tells you when that happens.

## If a file can't be read

The message says what to do. Two problems need extra care:

- **A transport file that was cut short.** These files don't say how many rows they have. Most damaged copies are caught, but not all, so check the row count of an important file.
- **Wrong letters in names or places.** The file may be marked with the wrong encoding. Try `encoding="windows-1252"` or `encoding="utf-8"`.

## How this was tested

Over 200 public SAS files were read with two separate programs, and the values were compared. Every difference was explained. Small examples of each kind are in `packages/sas-compat/tests/data`, and run with the other tests.
