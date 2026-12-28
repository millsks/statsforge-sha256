# Statsforge

Find out what your SAS programs use, and how hard each one looks to convert to Python.

```
pip install statsforge
statsforge scan path/to/programs --report scan.md
```

The scanner reads `.sas` files without running them. It works on your computer, needs no copy of SAS, and sends nothing over the network. The report shows:

- PROCs, DATA step features, macros, formats, libraries and outputs, with how many programs use each
- whether each program looks easy, moderate or hard to convert, and why
- macros that programs call but the folder doesn't define
- programs that may contain a password, by file and line, without showing it

Use a report name that ends in `.csv` for one row per program. Reports hold names of files, macros and formats, but not data values, comments, titles or passwords. Read the [guide](https://github.com/millsks/statsforge/blob/main/docs/guides/scan-sas-programs.md) before you share one.

The effort is a guide for planning, not a time estimate.

## The rest of Statsforge

Statsforge is becoming an open platform for teams moving from SAS to Python, built on JupyterHub and JupyterLab. That part isn't in this package yet, and isn't ready for real data. To try it, [run it from the repository](https://github.com/millsks/statsforge#run-it).

The other commands, such as `statsforge dev`, work only inside a copy of the repository.

## License

[Apache 2.0](https://github.com/millsks/statsforge/blob/main/LICENSE). SAS is a registered trademark of SAS Institute Inc. This project isn't affiliated with or endorsed by SAS Institute.
