"""Print the sibling environment's Python, pandas and sysdata location as JSON.

Each argument is a package name; ``packages`` gives its installed version, or null.
Runs in the pysystemtrade environment; imports nothing from afts3.
"""

import json
import platform
import sys
from importlib import metadata

import pandas
import sysdata.parquet.parquet_access as parquet_access


def installed_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


print(
    json.dumps(
        {
            "python": platform.python_version(),
            "pandas": pandas.__version__,
            "packages": {name: installed_version(name) for name in sys.argv[1:]},
            "sysdata": str(parquet_access.__file__),
        }
    )
)
