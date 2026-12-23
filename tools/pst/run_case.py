"""Run a pysystemtrade System on exported CSV data and write every stage as a fixture.

Usage: run_case.py --csv DIR --config FILE.json --out DIR --instruments A,B
                   (--roundpositions | --no-roundpositions)
                   (--delayfill | --no-delayfill)

Builds ``systems.provided.futures_chapter15.basesystem.futures_system`` over
``csvFuturesSimData`` reading every class from DIR (the layout of AFTS3's
``export_csv``: ``adjusted_prices_csv``, ``multiple_prices_csv``, ``fx_prices_csv``
and ``csvconfig``) with ``Config(<the JSON>)``, and writes per instrument, through
``tools/golden/fixture_io.py`` (loaded by file path), the stages in ``STAGES``:
``OUT/<instrument>/<stage>.parquet`` plus ``stats.json`` and ``meta.json``.
``--roundpositions`` and ``--delayfill`` are the arguments of
``get_buffered_position`` and ``pandl_for_instrument``. No private config is read
(``PYSYS_PRIVATE_CONFIG_DIR`` points to an empty folder) and no MongoDB is used.
Prints ``{"instruments": {code: [stages]}, "stages": {...}, "versions": {...}}`` as
JSON on the last line (pysystemtrade's log may precede it). Every instrument's stages
are computed before anything is written: a stage that is empty or has no finite value,
a configured rule that pysystemtrade leaves out of the combination
(``check_forecast_weights``), or any other exception ends the process with exit code 1,
the reason on stderr and no file written.

Runs in the pysystemtrade environment; imports nothing from afts3.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import json
import math
import os
import platform
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pysystemtrade and pandas exist only in the sibling environment
    import pandas as pd
    from systems.basesystem import System

FIXTURE_IO = Path(__file__).resolve().parents[1] / "golden" / "fixture_io.py"

# Stage name -> the pysystemtrade method behind it and the units of its values.
# ``<rule>`` stands for each rule variation of the config (e.g. ``ewmac16_64``).
STAGES = {
    "vol": {
        "method": "systems.rawdata.RawData.daily_returns_volatility",
        "units": "price points per day: the standard deviation of daily differences "
        "of the adjusted price (business-day index)",
    },
    "forecast_raw_<rule>": {
        "method": "systems.forecasting.Rules.get_raw_forecast",
        "units": "forecast before the forecast scalar (ewmac: fast minus slow EWMA "
        "over vol; carry: smoothed raw carry, annualised roll over annualised vol)",
    },
    "forecast_<rule>": {
        "method": "systems.forecast_scale_cap.ForecastScaleCap.get_capped_forecast",
        "units": "forecast: raw times the forecast scalar, clipped to "
        "[forecast_floor, forecast_cap]; average absolute value 10",
    },
    "combined_forecast": {
        "method": "systems.forecast_combine.ForecastCombine.get_combined_forecast",
        "units": "forecast: weighted sum of the capped forecasts times the FDM, "
        "clipped to [forecast_floor, forecast_cap]",
    },
    "position": {
        "method": "systems.portfolio.Portfolios.get_notional_position",
        "units": "contracts, unrounded: subsystem position times instrument weight "
        "times IDM, before buffering",
    },
    "buffered_position": {
        "method": "systems.accounts.account_buffering_system."
        "accountBufferingSystemLevel.get_buffered_position",
        "units": "contracts held (whole contracts when roundpositions)",
    },
    "pnl": {
        "method": "systems.accounts.account_instruments.accountInstruments."
        "pandl_for_instrument",
        "units": "percent of notional_trading_capital per business day (1.0 = 1 %): "
        "columns gross, costs (negative), net = gross + costs (accountCurve.percent "
        "of the gross, costs and net curves)",
    },
}


def _fixture_io():
    spec = importlib.util.spec_from_file_location("fixture_io", FIXTURE_IO)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up here
    spec.loader.exec_module(module)
    return module


def _csv_paths(csv_dir: Path) -> dict:
    # pysystemtrade turns every "." of a path into a separator
    if "." in str(csv_dir):
        raise ValueError(
            f"--csv {csv_dir}: pysystemtrade cannot read a path containing '.'"
        )
    config_dir = str(csv_dir / "csvconfig")
    return {
        "csvFuturesAdjustedPricesData": str(csv_dir / "adjusted_prices_csv"),
        "csvFuturesMultiplePricesData": str(csv_dir / "multiple_prices_csv"),
        "csvFxPricesData": str(csv_dir / "fx_prices_csv"),
        "csvFuturesInstrumentData": config_dir,
        "csvSpreadCostData": config_dir,
        "csvRollParametersData": config_dir,  # no rollconfig.csv: no roll costs
    }


def _series(values, name: str, code: str):
    import pandas as pd

    if isinstance(values, pd.DataFrame):
        if values.shape[1] != 1:
            raise ValueError(f"{code} {name}: expected one column, got {values.shape}")
        values = values.iloc[:, 0]
    series = pd.Series(
        values.to_numpy(dtype=float), index=pd.DatetimeIndex(values.index)
    )
    _check(series, name, code)
    return series


def _check(values, name: str, code: str) -> None:
    finite = values.replace([math.inf, -math.inf], math.nan).notna().to_numpy()
    if len(values) == 0 or not finite.any():
        raise ValueError(f"{code} {name}: no finite value from pysystemtrade")


def _pnl(system, code: str, delayfill: bool, roundpositions: bool):
    import pandas as pd

    curve = system.accounts.pandl_for_instrument(
        code, delayfill=delayfill, roundpositions=roundpositions
    )
    frame = pd.DataFrame(
        {
            "gross": pd.Series(curve.gross.percent),
            "costs": pd.Series(curve.costs.percent),
            "net": pd.Series(curve.percent),
        }
    ).astype(float)
    frame.index = pd.DatetimeIndex(frame.index)
    _check(frame["net"], "pnl", code)
    return frame


def check_forecast_weights(weights: pd.DataFrame, rules: list, code: str) -> None:
    """Raise ``ValueError`` unless pysystemtrade combines every configured rule.

    ``weights`` is ``ForecastCombine.get_forecast_weights(code)``. pysystemtrade drops a
    rule whose annual SR cost is above ``forecast_post_ceiling_cost_SR`` or NaN
    (``systems/forecast_combine.py``, ``_cheap_trading_rules_generic``: ``rule_cost <=
    ceiling`` is False for NaN), and keeps the columns but zeroes every weight when no
    rule is cheap enough; either silently changes the combined forecast. A rule that
    never gets a positive weight is refused as well.

    AFTS: new
    """
    columns = sorted(weights.columns)
    if columns != sorted(rules):
        missing = sorted(set(rules) - set(columns))
        extra = sorted(set(columns) - set(rules))
        raise ValueError(
            f"{code}: pysystemtrade combines the rules {columns}, not the configured "
            f"{sorted(rules)} (left out: {missing}, extra: {extra}); a rule whose SR "
            "cost is above forecast_post_ceiling_cost_SR or NaN is dropped"
        )
    never = [rule for rule in sorted(rules) if not (weights[rule] > 0).any()]
    if never:
        raise ValueError(
            f"{code}: pysystemtrade never gives a positive forecast weight to "
            f"{never} (no rule cheap enough for forecast_post_ceiling_cost_SR?)"
        )


def stage_outputs(
    system: System, code: str, rules: list, delayfill: bool, rounded: bool
) -> dict[str, pd.Series | pd.DataFrame]:
    """Every stage of ``code``, keyed by its fixture name (``STAGES``).

    ``rules`` are the configured rule variations; ``delayfill`` and ``rounded`` are
    the arguments of ``pandl_for_instrument`` and ``get_buffered_position``. Raises
    ``ValueError`` for a stage without a finite value or a rule pysystemtrade leaves
    out of the combination (``check_forecast_weights``).

    AFTS: new
    """
    check_forecast_weights(system.combForecast.get_forecast_weights(code), rules, code)
    outputs = {
        "vol": _series(system.rawdata.daily_returns_volatility(code), "vol", code)
    }
    for rule in rules:
        raw = system.rules.get_raw_forecast(code, rule)
        outputs[f"forecast_raw_{rule}"] = _series(raw, f"forecast_raw_{rule}", code)
        capped = system.forecastScaleCap.get_capped_forecast(code, rule)
        outputs[f"forecast_{rule}"] = _series(capped, f"forecast_{rule}", code)
    combined = system.combForecast.get_combined_forecast(code)
    outputs["combined_forecast"] = _series(combined, "combined_forecast", code)
    position = system.portfolio.get_notional_position(code)
    outputs["position"] = _series(position, "position", code)
    buffered = system.accounts.get_buffered_position(code, roundpositions=rounded)
    outputs["buffered_position"] = _series(buffered, "buffered_position", code)
    outputs["pnl"] = _pnl(system, code, delayfill, rounded)
    return outputs


def _stats(outputs: dict) -> dict:
    stats = {}
    for name, values in outputs.items():
        column = values["net"] if name == "pnl" else values
        stats[name] = {"rows": len(column), "valid": int(column.notna().sum())}
    pnl = outputs["pnl"]
    stats["pnl"].update({f"sum_{c}": float(pnl[c].sum()) for c in pnl.columns})
    return stats


def main(argv: list) -> dict:
    """Run the case described by ``argv`` and write its fixtures; return the summary.

    Checks that ``--instruments`` are the config's ``instrument_weights`` and that
    ``--csv`` has no ``.``, builds the System, computes every instrument's stages
    (``stage_outputs``) and only then writes them through ``fixture_io``. The summary
    is ``{"instruments": {code: [stages]}, "stages": STAGES, "versions": {...}}``.

    AFTS: new
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--instruments", required=True)
    parser.add_argument(
        "--roundpositions", action=argparse.BooleanOptionalAction, required=True
    )
    parser.add_argument(
        "--delayfill", action=argparse.BooleanOptionalAction, required=True
    )
    args = parser.parse_args(argv)

    csv_dir, out = Path(args.csv).resolve(), Path(args.out).resolve()
    codes = [c for c in args.instruments.split(",") if c]
    config_dict = json.loads(Path(args.config).read_text())
    configured = sorted(config_dict["instrument_weights"])
    if sorted(codes) != configured:
        raise ValueError(
            f"--instruments {sorted(codes)} differ from the config's "
            f"instrument_weights {configured}"
        )
    paths = _csv_paths(csv_dir)
    fixture_io = _fixture_io()

    import pandas as pd
    from sysdata.config.configdata import Config
    from sysdata.sim.csv_futures_sim_data import csvFuturesSimData
    from systems.provided.futures_chapter15.basesystem import futures_system

    rules = list(config_dict["trading_rules"])
    system = futures_system(
        data=csvFuturesSimData(csv_data_paths=paths), config=Config(config_dict)
    )
    computed = {
        code: stage_outputs(system, code, rules, args.delayfill, args.roundpositions)
        for code in codes
    }  # every instrument before writing: a failure leaves no fixture behind
    written = {}
    for code, outputs in computed.items():
        meta = {
            "instrument": code,
            "stages": STAGES,
            "roundpositions": args.roundpositions,
            "delayfill": args.delayfill,
        }
        fixture_io.write_fixture(out, code, outputs, _stats(outputs), meta)
        written[code] = list(outputs)
    return {
        "instruments": written,
        "stages": STAGES,
        "versions": {"python": platform.python_version(), "pandas": pd.__version__},
    }


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as private_dir:
        os.environ["PYSYS_PRIVATE_CONFIG_DIR"] = private_dir  # no private config
        try:
            with contextlib.redirect_stdout(sys.stderr):  # keep stdout for the JSON
                result = main(sys.argv[1:])
        except Exception as exc:  # any failure is exit 1, with the reason on stderr
            print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
            sys.exit(1)
    print(json.dumps(result))
