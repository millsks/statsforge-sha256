# Example SAS programs

Made-up SAS programs that show the kinds of work teams do in SAS. They give Statsforge something to scan, convert and compare with. Statsforge doesn't run them.

| Program | What it does | SAS features | Expected effort to convert |
| --- | --- | --- | --- |
| [`00_make_data.sas`](00_make_data.sas) | Makes the customers and transactions | DATA step loops, special missing values, labels | Easy |
| [`01_monthly_summary.sas`](01_monthly_summary.sas) | Totals each month and lists the largest transactions | PROC MEANS, SORT, PRINT | Easy |
| [`02_region_frequencies.sas`](02_region_frequencies.sas) | Counts customers by region and type | PROC FREQ, chi-square | Easy |
| [`03_customer_totals.sas`](03_customer_totals.sas) | Joins customers to transactions | PROC SQL | Easy |
| [`04_running_balance.sas`](04_running_balance.sas) | Follows each balance through the year | MERGE, RETAIN, LAG, arrays, first and last rows | Moderate |
| [`05_formatted_report.sas`](05_formatted_report.sas) | Makes a PDF and an Excel report | PROC FORMAT, REPORT, TABULATE, ODS | Moderate |
| [`06_risk_models.sas`](06_risk_models.sas) | Fits two models and checks one | PROC REG, UNIVARIATE, LOGISTIC, ODS Graphics | Moderate |
| [`07_macro_batch.sas`](07_macro_batch.sas) | Repeats a report for each region | Macros, code written by code, hash objects | Hard |
| [`08_nightly_load.sas`](08_nightly_load.sas) | Loads a file into a warehouse and sends an email | Oracle, pass-through SQL, pipes, shell commands | Hard |

The effort is a judgment, not a measurement. The [scanner](../../docs/guides/scan-sas-programs.md) should reach the same one, and a test checks that it does.

## Not yet run in SAS

These programs were written without a copy of SAS, so they may contain mistakes. There is no saved SAS output to compare with yet. A result that was only calculated in Python doesn't show that Statsforge matches SAS.

To run them, start a SAS session, run `00_make_data.sas`, and then run any program from 01 to 07 in the same session. Program 08 is only for reading. Its server, folders, address and password don't exist.

## Keep them safe to share

Use only made-up people, data, servers and passwords. Don't add a program from an employer or a customer, even with the names changed.
