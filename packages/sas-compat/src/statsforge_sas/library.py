import json
import os
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pyreadstat

_READERS = {".sas7bdat": pyreadstat.read_sas7bdat, ".xpt": pyreadstat.read_xport}


@dataclass(frozen=True)
class Dataset:
    name: str
    path: Path
    catalog: Path | None = None

    def _read(self, **options):
        if self.path.suffix.lower() == ".parquet":
            raise TypeError("Parquet is read with pandas")
        # SAS format catalogs turn coded values into their labels.
        if self.catalog and self.path.suffix.lower() == ".sas7bdat":
            options["catalog_file"] = str(self.catalog)
        return _READERS[self.path.suffix.lower()](str(self.path), **options)

    def head(self, rows: int = 5) -> pd.DataFrame:
        if self.path.suffix.lower() == ".parquet":
            return pd.read_parquet(self.path).head(rows)
        return self._read(row_limit=rows)[0]

    def read(self, columns: list[str] | None = None) -> pd.DataFrame:
        if self.path.suffix.lower() == ".parquet":
            return pd.read_parquet(self.path, columns=columns)
        return self._read(**({"usecols": columns} if columns else {}))[0]

    @property
    def labels(self) -> dict[str, str | None]:
        """Column names and their SAS labels."""
        if self.path.suffix.lower() == ".parquet":
            return {name: None for name in self.head(0).columns}
        return dict(self._read(metadataonly=True)[1].column_names_to_labels)


class Library:
    """A read-only folder of datasets. Names ignore case, as in SAS."""

    def __init__(self, name: str, path: str | Path):
        self.name, self.path = name, Path(path)

    def _files(self) -> dict[str, Path]:
        found: dict[str, Path] = {}
        for file in sorted(self.path.iterdir()):
            if file.suffix.lower() in {*_READERS, ".parquet"}:
                key = file.stem.lower()
                if key in found:
                    raise ValueError(f"{found[key].name} and {file.name} share the name {key!r}")
                found[key] = file
        return found

    def __iter__(self):
        return iter(self._files())

    def __getitem__(self, name: str) -> Dataset:
        files = self._files()
        if name.lower() not in files:
            raise KeyError(f"No dataset {name!r} in library {self.name!r}. Found: {', '.join(files) or 'none'}")
        catalog = next((f for f in self.path.iterdir() if f.name.lower() == "formats.sas7bcat"), None)
        return Dataset(name.lower(), files[name.lower()], catalog)

    def __repr__(self):
        return f"Library({self.name!r}: {', '.join(self) or 'empty'})"


def libraries() -> list[str]:
    """Names of the libraries this session's team can use."""
    return sorted(json.loads(os.environ.get("STATSFORGE_LIBRARIES", "{}")))


def lib(name: str):
    configured = json.loads(os.environ.get("STATSFORGE_LIBRARIES", "{}"))
    if name not in configured:
        raise KeyError(f"No library {name!r} for this team. Found: {', '.join(sorted(configured)) or 'none'}")
    settings = configured[name]
    if settings["kind"] == "postgres":
        from .database import DatabaseLibrary

        return DatabaseLibrary(name)
    if settings["kind"] == "sas":
        return Library(name, settings["path"])
    raise NotImplementedError(f"Library kind {settings['kind']!r} isn't supported.")
