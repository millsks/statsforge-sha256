# Compare results with SAS

Before you retire a SAS program, show that its replacement gives the same answer. `compare` checks a table against SAS output, value by value, and saves a report that a reviewer can keep.

You don't need SAS to run it. You need one dataset that the SAS program made.

## Run a comparison

In SAS, save the program's result as a dataset, not only as a printed report. For example, `proc means` can write one with an `output` statement. Then, in a notebook:

```python
from statsforge_sas import compare

result = compare(totals, "totals.sas7bdat", key="REGION")
result
```

`totals` is your table from Python. Either side can be a pandas or Polars table, a `.sas7bdat`, `.xpt` or `.parquet` file, or a dataset from `lib()`.

| Option | What it does |
| --- | --- |
| `key="REGION"` or `key=["ID", "MONTH"]` | Matches rows by these columns, so their order doesn't matter. Without it, rows are compared in order. |
| `tolerance=0.005` | Accepts a difference up to this size in every number, date and time |
| `tolerances={"MEAN": 0.005}` | Accepts it in one column |
| `ignore=["_TYPE_", "_FREQ_"]` | Leaves columns out. The report lists them. |

`result.matches` is `True` only if every SAS row and column was found and agrees. `result.differences` is a table of the first 1,000 differences in each column.

## Keep the evidence

```python
result.report("totals-check.html")
```

The report says what was compared, with which settings and software, and when. For files, it includes a SHA-256 fingerprint, which shows later that nobody changed the file. Use a name ending in `.md` for Markdown.

**Reports contain data.** They show up to 50 differences, with their keys. Use `result.report("check.html", values=False)` to leave values and keys out.

## What counts as the same

| Data | Rule |
| --- | --- |
| Whole numbers | Must be equal, so long account numbers can't pass by being close |
| Other numbers | Within one part in a billion. Computers round as they calculate, so the last digits can differ even when both answers are right. |
| Text | Must be equal, including capital letters. Spaces at the end don't count, because SAS adds them. |
| Dates and times | Must be equal. A tolerance is in seconds. |
| Missing values | Missing matches only missing. Empty text counts as missing, as in SAS. |
| Column names | Capital letters don't count, as in SAS |
| Formats | Ignored. The stored values are compared, not how SAS displays them. |

SAS also has special missing values, `.A` to `.Z` and `._`. Two `.sas7bdat` files are compared on those too. Python tables have only one kind of missing value, so the report says when that difference is lost. Transport files (`.xpt`) are read without it.

Set a tolerance only when you can explain it, such as a SAS result that was rounded to two decimals.

## Common reasons for differences

The report suggests a possible cause when it recognizes a pattern. Always confirm it.

| Topic | SAS | Python | To match SAS |
| --- | --- | --- | --- |
| Percentiles | Averages two values or takes the next one (`PCTLDEF=5`) | pandas and NumPy draw a line between two values | `np.quantile(x, p, method="averaged_inverted_cdf")`, without missing values |
| Sum of only missing values | Missing | pandas gives 0 | `.sum(min_count=1)` |
| Standard deviation | Divides by n - 1 | pandas does too, but NumPy divides by n | `np.std(x, ddof=1)` |
| Rounding halves | `ROUND` goes away from zero: 2.5 becomes 3 | `round` goes to the even number: 2.5 becomes 2 | Use `decimal` with `ROUND_HALF_UP` |
| Missing values in comparisons | Less than every number, so `score < 600` includes them | Never less than, so they're left out | Test for missing values first |
| Sorting | Missing values come first | pandas puts them last | `sort_values(..., na_position="first")` |
| Missing groups | `PROC MEANS` leaves them out, and `PROC SQL` keeps them | pandas leaves them out | `groupby(..., dropna=False)` to keep them |
| Dates as numbers | Days since January 1, 1960 | Days since January 1, 1970 | Add or take away 3,653 days |
| Percentages | `PROC FREQ` gives 0 to 100 | Often 0 to 1 | Multiply by 100 |
| Logistic models | `PROC LOGISTIC` predicts the lower outcome unless told otherwise | Usually predicts 1 | Use `event='1'` in SAS, or switch the signs |
| Model constant | `PROC REG` adds one | statsmodels doesn't, unless you use a formula | `sm.add_constant(x)` |
