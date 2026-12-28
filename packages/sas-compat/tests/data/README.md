# Test files made by SAS

pyreadstat can't write SAS datasets, so these come from open-source projects. They hold sample or generated data, and are compressed with gzip.

| File | What it tests | From | License |
| --- | --- | --- | --- |
| `compressed_deleted` | Compressed (`COMPRESS=CHAR`), with deleted rows | [Parso](https://github.com/epam/parso) | Apache 2.0 |
| `monyy`, `dtdate`, `long_times`, `tod` | Date and time formats | Parso | Apache 2.0 |
| `macromania`, `vietnamese`, `pc1381` | Text encodings | Parso | Apache 2.0 |
| `compressed_binary` | Compressed (`COMPRESS=BINARY`) | [pyreadstat](https://github.com/Roche/pyreadstat) | Apache 2.0 |
| `version8.xpt` | A version 8 transport file | pyreadstat | Apache 2.0 |
| `special_missing`, `utf8`, `survey`, `formats` | Special missing values and format catalogs | [haven](https://github.com/tidyverse/haven) | MIT, below |

The Apache license is in the repository's `LICENSE`.

## haven's license

MIT License

Copyright (c) 2023 haven authors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
