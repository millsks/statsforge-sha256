"""Write small SAS transport files with made-up data."""

from pathlib import Path

import pandas as pd
import pyreadstat

here = Path(__file__).parent / "libraries"
alerts = pd.DataFrame({"ALERT": [1.0, 2.0, 3.0], "AMOUNT": [120.5, 980.0, 43.25], "REGION": ["EAST", "WEST", "EAST"]})
accounts = pd.DataFrame({"ACCOUNT": [101.0, 102.0], "BALANCE": [2500.0, 910.75], "GRADE": ["A", "C"]})
for frame, name, labels in (
    (alerts, "fraud/alerts", ["Alert number", "Amount in dollars", "Region"]),
    (accounts, "risk/accounts", ["Account number", "Balance in dollars", "Risk grade"]),
):
    target = here / f"{name}.xpt"
    pyreadstat.write_xport(frame, str(target), column_labels=labels, table_name=target.stem.upper())
