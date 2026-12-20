"""Latest target positions and buffer bands, for a trading system to act on.

The positions a strategy wants on the last day of its data, computed with the
engine's public stages, so they equal the last row of a backtest's ``positions``.
"""

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

from afts3.backtest.engine import (
    build_universe,
    compute_forecasts,
    compute_positions,
    prepare_inputs,
)
from afts3.config.models import StrategyConfig
from afts3.data.repository import MarketDataRepository
from afts3.log import stage
from afts3.trading.buffering import buffer_band

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class InstrumentTarget:
    """One instrument's target on ``price_date``.

    ``optimal`` is the unmanaged position; ``lower`` and ``upper`` are the
    no-trade band (both equal ``optimal`` when position management is ``none``).
    ``price`` is the back-adjusted price on ``price_date``.
    """

    price_date: pd.Timestamp
    price: float
    optimal: float
    lower: float
    upper: float


@dataclass(frozen=True)
class TargetPositions:
    """Targets per instrument code, and the capital they were sized on."""

    capital: float
    targets: dict[str, InstrumentTarget]


def _finite(value: float) -> bool:
    return bool(np.isfinite(value))


def _at(series: pd.Series, date: pd.Timestamp) -> float:
    """The value on ``date``; NaN if the date is missing."""
    if date not in series.index:
        return float("nan")
    return float(series.loc[date])


def latest_targets(
    config: StrategyConfig, repo: MarketDataRepository
) -> TargetPositions:
    """Each instrument's optimal position and buffer band on the latest price date.

    Runs ``prepare_inputs``, ``build_universe``, ``compute_forecasts`` and
    ``compute_positions``. The latest date is the latest last finite adjusted
    price over the instruments, and every instrument's must equal it. With
    ``buffering`` the band is ``buffer_band`` on that date; with ``none``,
    ``lower = upper = optimal``. ``dynamic_optimisation`` is refused (it needs
    the broker's actual positions as an input, S§13 C7), and ``round_positions``
    is ignored. Raises ``ValueError`` for instruments with different last dates,
    a non-finite optimal position, a non-finite average position under
    ``buffering`` (``buffer_band`` would forward-fill the edges of an earlier date),
    or a non-finite lower or upper edge. Logs each stage's duration at level info.

    AFTS: new
    PST: sysproduction.strategy_code.run_system_classic.runSystemClassic
    """
    method = config.position_management.method
    if method == "dynamic_optimisation":
        raise ValueError(
            "latest_targets does not support position_management.method "
            "'dynamic_optimisation': it needs the broker's actual positions as an "
            "input (S§13 C7)"
        )
    with stage(logger, "prepare_inputs"):
        inputs = prepare_inputs(config, repo)
    if not inputs:
        raise ValueError("latest_targets needs at least one instrument")

    last_dates: dict[str, pd.Timestamp] = {}
    for code, item in inputs.items():
        finite = item.adjusted[np.isfinite(item.adjusted.to_numpy(dtype=float))]
        if finite.empty:
            raise ValueError(f"No finite adjusted price for {code!r}")
        last_dates[code] = finite.index[-1]
    latest = max(last_dates.values())
    if any(d != latest for d in last_dates.values()):
        detail = ", ".join(f"{c!r}: {d.date()}" for c, d in last_dates.items())
        raise ValueError(
            f"Instruments' last finite adjusted price dates differ (latest "
            f"{latest.date()}); every instrument must end on the same date: {detail}"
        )

    with stage(logger, "build_universe"):
        universe = build_universe(config, inputs)
    with stage(logger, "compute_forecasts"):
        forecasts = compute_forecasts(config, inputs, universe)
    with stage(logger, "compute_positions"):
        positions = compute_positions(config, inputs, forecasts)

    targets: dict[str, InstrumentTarget] = {}
    for code, item in inputs.items():
        optimal = _at(positions[code], latest)
        if not _finite(optimal):
            raise ValueError(
                f"Optimal position for {code!r} on {latest.date()} is not finite: "
                f"{optimal} (is the current price or vol NaN on that date?)"
            )
        if method == "buffering":
            average = _at(item.average_position, latest)
            if not _finite(average):
                raise ValueError(
                    f"Average position for {code!r} on {latest.date()} is not "
                    f"finite: {average}; its buffer band would be the edges of an "
                    f"earlier date (is the current price or vol NaN on that date?)"
                )
            lower_edge, upper_edge = buffer_band(
                positions[code],
                item.average_position,
                config.position_management.buffer_fraction,
            )
            lower, upper = _at(lower_edge, latest), _at(upper_edge, latest)
            if not (_finite(lower) and _finite(upper)):
                raise ValueError(
                    f"Buffer band for {code!r} on {latest.date()} is not finite: "
                    f"lower {lower}, upper {upper} (is the current price or vol NaN "
                    f"on that date?)"
                )
        else:
            lower = upper = optimal
        targets[code] = InstrumentTarget(
            price_date=latest,
            price=_at(item.adjusted, latest),
            optimal=optimal,
            lower=lower,
            upper=upper,
        )
    return TargetPositions(capital=config.capital, targets=targets)
