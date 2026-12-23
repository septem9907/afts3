"""Repeatable benchmark of the daily engine, on synthetic data.

Usage: ``uv run python tools/bench.py [case ...]`` (no argument lists the cases).

Each case builds a deterministic synthetic repository, then times the public
stages of ``afts3.backtest.engine`` once with ``time.perf_counter``: ``inputs``
(``prepare_inputs``), ``forecasts`` (``build_universe`` plus ``compute_forecasts``),
``positions`` (``compute_positions``), ``manage`` (``manage_positions``) and
``returns`` (``compute_returns``). ``total`` is the sum of those five. It is not the
time of ``run_backtest``, which also builds the result frames, aggregates the returns
and computes the statistics (about 20% more on the engine cases). A case with
dynamic optimisation also reports ``covariance``: ``covariance_matrices`` timed on
the same inputs after the run. That time is already inside ``manage``, so ``total``
does not add it. Building the repository is not timed. Timings are never asserted
in the tests; see ``docs/performance.md``.
"""

import argparse
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from afts3.backtest.engine import (
    build_universe,
    compute_forecasts,
    compute_positions,
    compute_returns,
    manage_positions,
    prepare_inputs,
)
from afts3.config.models import StrategyConfig
from afts3.data.repository import Kind, MarketDataRepository
from afts3.data.schemas import CATALOGUE
from afts3.instruments import InstrumentCatalogue
from afts3.portfolio.correlation import covariance_matrices

END_DATE = pd.Timestamp("2025-12-31")
TRADING_DAYS = 256
CLASSES = 4
CURRENCIES = ("USD", "EUR", "GBP")


class SyntheticRepository:
    """In-memory ``MarketDataRepository`` of random-walk futures.

    See ``synthetic_repository``.

    AFTS: new
    """

    def __init__(self, n: int, years: int, seed: int, classes: int) -> None:
        if n < 1:
            raise ValueError(f"n must be at least 1, got {n!r}")
        if classes < 1:
            raise ValueError(f"classes must be at least 1, got {classes!r}")
        if years < 1:
            raise ValueError(f"years must be at least 1, got {years!r}")
        days = pd.bdate_range(END_DATE - pd.DateOffset(years=years), END_DATE)
        index = pd.DatetimeIndex(days.to_numpy(), name="date").as_unit("ns")
        steps = np.arange(len(index)) / len(index)
        year_fraction = np.arange(len(index)) / TRADING_DAYS
        self._daily: dict[str, pd.DataFrame] = {}
        self._carry: dict[str, pd.DataFrame] = {}
        rows = []
        for i in range(n):
            code = f"SYN{i:03d}"
            rng = np.random.default_rng([seed, i])
            annual_vol = rng.uniform(0.08, 0.30)
            start_price = rng.uniform(50.0, 500.0)
            current = start_price * np.exp(
                np.cumsum(
                    rng.normal(0.0, annual_vol / np.sqrt(TRADING_DAYS), len(index))
                )
            )
            adjusted = current - 0.02 * start_price * steps
            self._daily[code] = pd.DataFrame(
                {"adjusted": adjusted, "current": current}, index=index
            )
            self._carry[code] = _carry_frame(
                index, current, rng.uniform(0, 2 * np.pi), year_fraction
            )
            notional = np.exp(rng.uniform(np.log(2_000), np.log(20_000)))
            rows.append(
                {
                    "instrument_code": code,
                    "asset_class": f"Class{i % classes:02d}",
                    "currency": CURRENCIES[i % len(CURRENCIES)],
                    "multiplier": float(max(1.0, round(notional / start_price))),
                    "cost_per_contract": float(rng.uniform(0.5, 5.0)),
                }
            )
        table = pd.DataFrame(rows)
        for column, dtype in CATALOGUE.columns.items():  # the rest is empty
            if column not in table:
                table[column] = pd.Series([None] * n, dtype=dtype)
        self._catalogue = table.astype(
            {c: t for c, t in CATALOGUE.columns.items() if t == "string"}
        )
        fx_rng = np.random.default_rng([seed, n])
        self._fx: dict[str, pd.Series] = {}
        for currency, level in (("EUR", 1.1), ("GBP", 1.3)):
            rate = level * np.exp(
                np.cumsum(fx_rng.normal(0.0, 0.08 / np.sqrt(TRADING_DAYS), len(index)))
            )
            self._fx[currency] = pd.Series(rate, index=index, name="rate")

    def daily_prices(self, code: str) -> pd.DataFrame:
        try:
            return self._daily[code].copy()
        except KeyError:
            raise KeyError(f"Unknown daily series {code!r}") from None

    def hourly_prices(self, code: str) -> pd.Series:
        daily = self.daily_prices(code)["current"].iloc[-3:]
        hours = pd.date_range(daily.index[0], periods=48, freq="h", name="datetime")
        return pd.Series(np.repeat(daily.to_numpy()[:2], 24), index=hours, name="price")

    def carry(self, code: str) -> pd.DataFrame:
        try:
            return self._carry[code].copy()
        except KeyError:
            raise KeyError(f"Unknown carry series {code!r}") from None

    def fx_rate(self, currency: str) -> pd.Series:
        if currency == "USD":
            return pd.Series(
                [1.0], index=pd.DatetimeIndex(["1900-01-01"], name="date"), name="rate"
            )
        try:
            return self._fx[currency].copy()
        except KeyError:
            raise KeyError(f"Unknown fx series {currency!r}") from None

    def catalogue(self) -> InstrumentCatalogue:
        return InstrumentCatalogue(self._catalogue)

    def example_returns(self) -> pd.DataFrame:
        index = pd.bdate_range("2020-01-01", periods=5, name="date")
        return pd.DataFrame({code: 0.0 for code in self._daily}, index=index)

    def available(self, kind: Kind) -> list[str]:
        if kind == "fx":
            return sorted(self._fx)
        return sorted(self._daily)


def _carry_frame(
    index: pd.DatetimeIndex,
    price: np.ndarray,
    phase: float,
    year_fraction: np.ndarray,
) -> pd.DataFrame:
    """Carry rows: a quarterly price contract, the next one as carry contract."""
    quarter_month = ((index.month - 1) // 3 + 1) * 3
    price_contract = index.year * 10_000 + quarter_month * 100
    next_year = index.year + (quarter_month == 12)
    next_month = np.where(quarter_month == 12, 3, quarter_month + 3)
    carry_contract = next_year * 10_000 + next_month * 100
    spread = 0.03 * price * np.sin(2 * np.pi * year_fraction / 4 + phase)
    return pd.DataFrame(
        {
            "price": price,
            "carry": price - spread,
            "price_contract": pd.array(price_contract, dtype="Int64"),
            "carry_contract": pd.array(carry_contract, dtype="Int64"),
        },
        index=index,
    )


def synthetic_repository(
    n: int, years: int = 25, seed: int = 1, classes: int = CLASSES
) -> MarketDataRepository:
    """A deterministic repository of ``n`` random-walk futures, ``years`` of daily data.

    Codes are ``SYN000`` onwards; business days end on 2025-12-31. Each instrument
    has its own volatility, start price, multiplier (a contract worth about 2,000 to
    20,000 in its own currency at the start), cost per contract, carry and currency
    (USD, EUR or GBP in turn); ``classes`` asset classes (``Class00``, ...) share the
    instruments in turn (instrument ``i`` is in class ``i % classes``). The same
    arguments give identical frames. It reads no files.

    AFTS: new
    """
    return SyntheticRepository(n, years, seed, classes)


@dataclass(frozen=True)
class Case:
    """One benchmark case: its data size, rules and position management.

    ``rules`` are the config's rule entries; ``management`` is the config's
    ``position_management`` section; the catalogue has ``classes`` asset classes
    of equal or nearly equal size, and the config takes them from it.

    AFTS: new
    """

    name: str
    instruments: int
    rules: tuple[Mapping[str, object], ...]
    management: Mapping[str, object]
    capital: float
    years: int = 25
    classes: int = CLASSES


ORDINARY_RULES: tuple[Mapping[str, object], ...] = (
    *({"rule": "ewmac", "fast_span": s} for s in (2, 4, 8, 16, 32, 64)),
    {"rule": "carry", "span": 60},
)
CLASS_RULES: tuple[Mapping[str, object], ...] = (
    *({"rule": "asset_class_trend", "fast_span": s} for s in (16, 32, 64)),
    *({"rule": "cross_sectional_momentum", "fast_span": s} for s in (32, 64)),
    {"rule": "cross_sectional_carry", "span": 90},
)
DYNOPT_RULES: tuple[Mapping[str, object], ...] = tuple(
    {"rule": "ewmac", "fast_span": s} for s in (16, 32, 64)
)
BUFFERING: Mapping[str, object] = {"method": "buffering", "buffer_fraction": 0.1}
DYNOPT: Mapping[str, object] = {
    "method": "dynamic_optimisation",
    "cost_multiplier": 50,
    "tracking_error_buffer": 0.01,
}


def _cases() -> dict[str, Case]:
    specs = [
        ("engine", 10, ORDINARY_RULES, BUFFERING, 10_000_000),
        ("engine", 40, ORDINARY_RULES, BUFFERING, 10_000_000),
        ("engine", 100, ORDINARY_RULES, BUFFERING, 10_000_000),
        ("class-rules", 40, CLASS_RULES, BUFFERING, 10_000_000),
        ("class-rules", 100, CLASS_RULES, BUFFERING, 10_000_000),
        ("dynopt", 10, DYNOPT_RULES, DYNOPT, 1_000_000),
        ("dynopt", 40, DYNOPT_RULES, DYNOPT, 1_000_000),
    ]
    cases = {}
    for kind, n, rules, management, capital in specs:
        name = f"{kind}-{n}"
        cases[name] = Case(name, n, rules, management, float(capital))
    return cases


CASES: dict[str, Case] = _cases()


def build_case(case: Case) -> tuple[StrategyConfig, MarketDataRepository]:
    """The config and the synthetic repository of ``case`` (not timed).

    AFTS: new
    """
    repo = synthetic_repository(case.instruments, case.years, classes=case.classes)
    catalogue = repo.catalogue()
    codes = repo.available("daily")
    config = StrategyConfig.model_validate(
        {
            "name": case.name,
            "capital": case.capital,
            "risk_target": 0.20,
            "idm": 2.0,
            "instruments": {c: {"weight": 1 / len(codes)} for c in codes},
            "rules": [dict(rule) for rule in case.rules],
            "fdm": "auto",
            "position_management": dict(case.management),
            "asset_classes": {c: catalogue.get(c).asset_class for c in codes},
        }
    )
    return config, repo


def _timed[T](function: Callable[..., T], *args: object) -> tuple[T, float]:
    start = time.perf_counter()
    value = function(*args)
    return value, time.perf_counter() - start


def run_stages(
    config: StrategyConfig, repo: MarketDataRepository
) -> tuple[dict[str, float], dict[str, pd.Series], dict[str, pd.Series]]:
    """Run the engine's public stages once each; return timings, positions, returns.

    The stages are those ``run_backtest`` composes, called in its order, so the
    positions and returns equal its ``traded_positions`` and ``instrument_returns``
    (a unit test checks this). Under ``dynamic_optimisation`` the timings also
    hold ``covariance``, see the module docstring.

    AFTS: new
    """
    inputs, t_inputs = _timed(prepare_inputs, config, repo)
    start = time.perf_counter()
    universe = build_universe(config, inputs)
    forecasts = compute_forecasts(config, inputs, universe)
    t_forecasts = time.perf_counter() - start
    positions, t_positions = _timed(compute_positions, config, inputs, forecasts)
    held, t_manage = _timed(manage_positions, config, inputs, positions)
    returns, t_returns = _timed(compute_returns, config, inputs, held)
    timings = {
        "inputs": t_inputs,
        "forecasts": t_forecasts,
        "positions": t_positions,
        "manage": t_manage,
        "returns": t_returns,
    }
    timings["total"] = sum(timings.values())
    if config.position_management.method == "dynamic_optimisation":
        _, timings["covariance"] = _timed(
            covariance_matrices,
            {code: item.adjusted for code, item in inputs.items()},
            {code: item.current for code, item in inputs.items()},
            {code: item.vol for code, item in inputs.items()},
        )
    return timings, held, returns


def time_case(case: Case) -> dict[str, float]:
    """Stage name to seconds for ``case``, plus ``total`` (and ``covariance``).

    AFTS: new
    """
    config, repo = build_case(case)
    return run_stages(config, repo)[0]


def run_case(name: str) -> dict[str, float]:
    """Time the case ``name`` of ``CASES``; ``KeyError`` lists the cases if unknown.

    AFTS: new
    """
    try:
        case = CASES[name]
    except KeyError:
        raise KeyError(f"Unknown case {name!r}; cases: {', '.join(CASES)}") from None
    return time_case(case)


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: print one line per named case, or list the cases.

    AFTS: new
    """
    parser = argparse.ArgumentParser(description="Benchmark the daily engine.")
    parser.add_argument("cases", nargs="*", help="case names; none lists the cases")
    args = parser.parse_args(argv)
    if not args.cases:
        for case in CASES.values():
            print(f"{case.name}  {case.instruments} instruments, {case.years} years")
        return 0
    unknown = [name for name in args.cases if name not in CASES]
    if unknown:
        print(
            f"bench: unknown case(s) {unknown}; cases: {', '.join(CASES)}",
            file=sys.stderr,
        )
        return 2
    for name in args.cases:
        timings = run_case(name)
        stages = " ".join(f"{k}={v:.3f}" for k, v in timings.items())
        print(f"{name}  {stages}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
