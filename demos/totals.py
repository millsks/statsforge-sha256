"""Made-up tables for the comparison recording. No SAS program made these."""

import os
import tempfile

import numpy as np
import pandas as pd
import pyreadstat
from statsforge_sas import compare  # noqa: F401  (the recording uses it)

pd.set_option("display.width", 80)
os.chdir(tempfile.mkdtemp())  # so the recording shows short names and leaves nothing behind

amounts = pd.DataFrame(
    {
        "REGION": np.repeat(["EAST", "NORTH", "SOUTH", "WEST"], 24),
        "AMOUNT": [50 + (row * 37 + row * row * 13) % 900 + (row % 4) / 4 for row in range(96)],
    }
)
groups = amounts.groupby("REGION")["AMOUNT"]
totals = groups.agg(N="count", MEAN="mean", P25=lambda values: values.quantile(0.25)).reset_index()
# The same numbers, except that SAS works out percentiles another way.
sas = totals.assign(P25=[np.quantile(values, 0.25, method="averaged_inverted_cdf") for _, values in groups])
pyreadstat.write_xport(sas, "sas_totals.xpt", table_name="TOTALS")
