# Changelog

This covers the `statsforge` package. The platform hasn't been released yet.

## 0.1.0 (December 28, 2026)

The first release holds the SAS program scanner.

- `statsforge scan <folder>` reports the PROCs, DATA step features, macros, formats, libraries and outputs that SAS programs use
- Each program is rated easy, moderate or hard to convert, with reasons
- Reports can be saved as Markdown or CSV, and leave out data values, comments and passwords
- Works on Python 3.11 and later, on Linux, macOS and Windows
