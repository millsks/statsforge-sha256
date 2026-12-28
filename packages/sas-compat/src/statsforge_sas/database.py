"""Database tables as named libraries, through the Statsforge data gateway.

The gateway checks your team on every request. No database password exists in a session.
"""

import os
import tempfile
from dataclasses import dataclass
from urllib.parse import quote

import pandas as pd
import pyarrow as pa
import requests


class DataError(Exception):
    """The gateway refused or couldn't do something. The message says why."""


class DatabaseLibrary:
    def __init__(self, name: str):
        self.name = name

    def _call(self, method: str, table: str | None = None, **options):
        base = os.environ.get("STATSFORGE_DATA_URL")
        if not base:
            raise DataError("No data gateway is configured for this session.")
        url = f"{base}/v1/libraries/{quote(self.name, safe='')}/tables"
        if table is not None:
            url += f"/{quote(table, safe='')}"
        headers = {"Authorization": f"token {os.environ.get('JUPYTERHUB_API_TOKEN', '')}"}
        try:
            response = requests.request(method, url, headers=headers, timeout=(10, 900), **options)
        except requests.ConnectionError:
            raise DataError("The data gateway isn't answering.") from None
        if not response.ok:
            try:
                message = response.json()["message"]
            except ValueError, KeyError:
                message = f"The data gateway answered {response.status_code}."
            raise (KeyError if response.status_code == 404 else DataError)(message)
        return response

    def __iter__(self):
        return iter(self._call("GET").json()["tables"])

    def __getitem__(self, name: str) -> DatabaseTable:
        return DatabaseTable(name, self)

    def __setitem__(self, name: str, frame: pd.DataFrame):
        self[name].save(frame)

    def __repr__(self):
        return f"DatabaseLibrary({self.name!r})"


@dataclass(frozen=True)
class DatabaseTable:
    name: str
    library: DatabaseLibrary

    def head(self, rows: int = 5) -> pd.DataFrame:
        return self.read(limit=rows)

    def read(self, columns: list[str] | None = None, where: list[tuple] | None = None, limit: int | None = None):
        """Read rows. The database applies the filters, such as ``where=[("region", "=", "EAST")]``."""
        request = {"columns": columns, "where": [list(item) for item in where or []], "limit": limit}
        with self.library._call("POST", self.name, json=request, stream=True) as response:
            response.raw.decode_content = True
            return pa.ipc.open_stream(response.raw).read_all().to_pandas()

    def save(self, frame: pd.DataFrame, mode: str = "create") -> int:
        """Save rows and return how many. ``mode`` is create, append or replace."""
        table = pa.Table.from_pandas(frame, preserve_index=False)
        with tempfile.TemporaryFile() as body:
            with pa.ipc.new_stream(body, table.schema) as writer:
                writer.write_table(table, max_chunksize=20_000)
            body.seek(0)
            return self.library._call("PUT", self.name, params={"mode": mode}, data=body).json()["rows"]

    @property
    def labels(self) -> dict[str, str | None]:
        """Column names and their database comments."""
        return {column["name"]: column["label"] for column in self.library._call("GET", self.name).json()["columns"]}
