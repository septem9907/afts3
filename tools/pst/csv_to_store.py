"""Copy CSV prices into a scratch Parquet store with pysystemtrade's own classes.

Usage: csv_to_store.py --csv DIR --store DIR --instruments A,B --fx EUR

Reads ``DIR/adjusted_prices_csv``, ``DIR/multiple_prices_csv`` and
``DIR/fx_prices_csv`` with ``csvFuturesAdjustedPricesData``,
``csvFuturesMultiplePricesData`` and ``csvFxPricesData`` and writes them with
``parquetFuturesAdjustedPricesData``, ``parquetFuturesMultiplePricesData`` and
``parquetFxPricesData`` over ``ParquetAccess(STORE)``. Prints
``{collection: [identifiers]}`` as JSON on the last line (pysystemtrade's log
precedes it). No private config, no MongoDB. Any
exception ends the process with exit code 1.

Runs in the pysystemtrade environment; imports nothing from afts3.
"""

import argparse
import json
import sys
from pathlib import Path

from sysdata.csv.csv_adjusted_prices import csvFuturesAdjustedPricesData
from sysdata.csv.csv_multiple_prices import csvFuturesMultiplePricesData
from sysdata.csv.csv_spot_fx import csvFxPricesData
from sysdata.parquet.parquet_access import ParquetAccess
from sysdata.parquet.parquet_adjusted_prices import (
    ADJPRICE_COLLECTION,
    parquetFuturesAdjustedPricesData,
)
from sysdata.parquet.parquet_multiple_prices import (
    MULTIPLE_COLLECTION,
    parquetFuturesMultiplePricesData,
)
from sysdata.parquet.parquet_spotfx_prices import (
    SPOTFX_COLLECTION,
    parquetFxPricesData,
)


def main(argv: list[str]) -> dict[str, list[str]]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True)
    parser.add_argument("--store", required=True)
    parser.add_argument("--instruments", required=True)
    parser.add_argument("--fx", default="")
    args = parser.parse_args(argv)

    csv_dir, store = Path(args.csv).resolve(), Path(args.store).resolve()
    instruments = [c for c in args.instruments.split(",") if c]
    fx_codes = [f"{c}USD" for c in args.fx.split(",") if c]

    access = ParquetAccess(str(store))
    csv_adjusted = csvFuturesAdjustedPricesData(str(csv_dir / "adjusted_prices_csv"))
    csv_multiple = csvFuturesMultiplePricesData(str(csv_dir / "multiple_prices_csv"))
    csv_fx = csvFxPricesData(str(csv_dir / "fx_prices_csv"))
    out_adjusted = parquetFuturesAdjustedPricesData(access)
    out_multiple = parquetFuturesMultiplePricesData(access)
    out_fx = parquetFxPricesData(access)

    for code in instruments:
        adjusted = csv_adjusted.get_adjusted_prices(code)
        multiple = csv_multiple.get_multiple_prices(code)
        if len(adjusted) == 0 or len(multiple) == 0:
            raise ValueError(f"{code}: no rows read from {csv_dir}")
        out_adjusted.add_adjusted_prices(code, adjusted, ignore_duplication=True)
        out_multiple.add_multiple_prices(code, multiple, ignore_duplication=True)
    for fx in fx_codes:
        prices = csv_fx.get_fx_prices(fx)
        if len(prices) == 0:
            raise ValueError(f"{fx}: no rows read from {csv_dir}")
        out_fx.add_fx_prices(fx, prices, ignore_duplication=True)

    return {
        ADJPRICE_COLLECTION: sorted(out_adjusted.get_list_of_instruments()),
        MULTIPLE_COLLECTION: sorted(out_multiple.get_list_of_instruments()),
        SPOTFX_COLLECTION: sorted(out_fx.get_list_of_fxcodes()),
    }


if __name__ == "__main__":
    try:
        result = main(sys.argv[1:])
    except Exception as exc:  # any failure is exit 1, with the reason on stderr
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(result))
