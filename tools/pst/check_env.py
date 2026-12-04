"""Print the sibling environment's Python, pandas and sysdata location as JSON.

Runs in the pysystemtrade environment; imports nothing from afts3.
"""

import json
import platform

import pandas
import sysdata.parquet.parquet_access as parquet_access

print(
    json.dumps(
        {
            "python": platform.python_version(),
            "pandas": pandas.__version__,
            "sysdata": str(parquet_access.__file__),
        }
    )
)
