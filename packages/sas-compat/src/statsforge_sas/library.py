import json
import os
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .database import DataError
from .files import DATASET, OTHER_FILES, TRANSPORT, read_sas_file


@dataclass(frozen=True)
class Dataset:
    name: str
    path: Path
    catalog: Path | None = None

    def _read(self, labels: bool, **options) -> pd.DataFrame:
        catalog = self.catalog if labels and self.path.suffix.lower() == DATASET else None
        return read_sas_file(self.path, catalog=catalog, **options).frame

    def head(self, rows: int = 5, labels: bool = True, encoding: str | None = None) -> pd.DataFrame:
        if self.path.suffix.lower() == ".parquet":
            return pd.read_parquet(self.path).head(rows)
        if rows < 1:
            return self._read(labels, encoding=encoding, rows=1).head(0)
        return self._read(labels, encoding=encoding, rows=rows)

    def read(self, columns: list[str] | None = None, labels: bool = True, encoding: str | None = None) -> pd.DataFrame:
        """Read the data.

        labels: replace coded values with their labels from the library's format catalog.
            Use False for the stored values.
        encoding: the text's real encoding, for a file that is marked with the wrong one.
        """
        if self.path.suffix.lower() == ".parquet":
            return pd.read_parquet(self.path, columns=columns)
        return self._read(labels, encoding=encoding, columns=columns)

    @property
    def labels(self) -> dict[str, str | None]:
        """Column names and their SAS labels."""
        if self.path.suffix.lower() == ".parquet":
            return {name: None for name in self.head(0).columns}
        return read_sas_file(self.path, names_only=True).labels


class Library:
    """A read-only folder of datasets. Names ignore case, as in SAS."""

    def __init__(self, name: str, path: str | Path):
        self.name, self.path = name, Path(path)

    def _files(self) -> dict[str, Path]:
        found: dict[str, Path] = {}
        for file in sorted(self.path.iterdir()):
            if file.suffix.lower() in {DATASET, TRANSPORT, ".parquet"}:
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
            for file in self.path.iterdir():
                if file.stem.lower() == name.lower() and file.suffix.lower() in OTHER_FILES:
                    raise DataError(f"{file.name} is {OTHER_FILES[file.suffix.lower()]}.")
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
