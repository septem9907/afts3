"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Daily backtest engine: wires volatility, sizing, forecasts, position management
and P&L as the chapter 4 to 11 ``__main__`` blocks do.
"""  # noqa: E501

from dataclasses import dataclass

import numpy as np
import pandas as pd

from afts3.analytics.returns import aggregate_returns, perc_returns
from afts3.analytics.stats import calculate_stats
from afts3.backtest.pnl import perc_returns_with_costs
from afts3.config.models import StrategyConfig
from afts3.data.repository import MarketDataRepository
from afts3.forecasts.combine import combine_forecasts
from afts3.forecasts.registry import RuleInputs, get_rule
from afts3.forecasts.rules.trend import trend_filter_position
from afts3.forecasts.scaling import get_fdm
from afts3.instruments import Instrument
from afts3.risk.sizing import average_position, position_from_forecast
from afts3.risk.volatility import VolEstimate, blended_vol
from afts3.timeseries import align_to_index
from afts3.trading.buffering import buffer_position


@dataclass
class BacktestResult:
    """Outputs of a backtest; frames have one column per instrument code.

    Each column lives on that instrument's own working index (price dates, or
    carry and price dates for carry rules); frames are their union.
    """

    config: StrategyConfig
    vols: dict[str, VolEstimate]
    average_positions: pd.DataFrame
    forecasts: pd.DataFrame | None
    positions: pd.DataFrame
    traded_positions: pd.DataFrame
    instrument_returns: pd.DataFrame
    portfolio_returns: pd.Series
    stats: dict[str, dict[str, float]]


def _resolve(
    value: float | None, fallback: float | None, what: str, code: str
) -> float:
    chosen = value if value is not None else fallback
    if chosen is None:
        raise ValueError(f"No {what} for {code!r}: set it in the config instrument")
    return float(chosen)


def _forecast(
    config: StrategyConfig,
    inputs: RuleInputs,
) -> pd.Series:
    forecasts = []
    for spec in config.rules:
        entry = get_rule(spec.rule)
        forecasts.append(entry.func(inputs, **spec.params))
    fdm = (
        get_fdm(len(config.rules), config.fdm_table)
        if config.fdm == "auto"
        else config.fdm
    )
    weights = None
    if config.rules[0].weight is not None:
        weights = [float(r.weight) for r in config.rules]  # type: ignore[arg-type]
    return combine_forecasts(forecasts, weights, fdm)


def _hold_over_unpriced_rows(position: pd.Series, price_index: pd.Index) -> pd.Series:
    """Hold the last priced row's position on rows with no price (NOTE-005).

    With a carry rule the working index also has carry-only dates, where the
    average position (price dates only) and so the position are NaN. Holding
    the previous price date's position there keeps the next day's P&L and cost.
    """
    priced = position.index.isin(price_index)
    if priced.all():
        return position
    rows = np.where(priced, np.arange(len(position)), -1)
    last_priced = np.maximum.accumulate(rows)
    values = position.to_numpy(dtype="float64")[np.maximum(last_priced, 0)]
    return pd.Series(
        np.where(last_priced >= 0, values, np.nan),
        index=position.index,
        name=position.name,
    )


def _frame(columns: dict[str, pd.Series]) -> pd.DataFrame:
    return pd.concat(columns, axis=1, sort=True)


def run_backtest(config: StrategyConfig, repo: MarketDataRepository) -> BacktestResult:
    """Run a daily backtest of ``config`` on the data in ``repo``.

    Every per-instrument calculation runs on that instrument's own working
    index (its price dates, or the union of price and carry dates when a carry
    rule is used); result frames are assembled on the union of those indexes.

    AFTS: ch11 · original: chapter11.calculate_position_dict_with_forecast_applied
    (and the chapter4, chapter5, chapter8, chapter10 __main__ wiring)
    """
    catalogue = repo.catalogue()
    available = catalogue.codes()
    unknown = [c for c in config.instruments if c not in available]
    if unknown:
        raise ValueError(f"Unknown instrument(s) {unknown}; available: {available}")

    needs_carry = config.forecast_mode == "rules" and any(
        get_rule(r.rule).needs_carry for r in config.rules
    )
    vol_kwargs = config.vol.model_dump()

    vols: dict[str, VolEstimate] = {}
    averages: dict[str, pd.Series] = {}
    forecasts: dict[str, pd.Series] = {}
    positions: dict[str, pd.Series] = {}
    traded: dict[str, pd.Series] = {}
    returns: dict[str, pd.Series] = {}

    for code, spec in config.instruments.items():
        instrument: Instrument = catalogue.get(code)
        multiplier = _resolve(
            spec.multiplier, instrument.multiplier, "multiplier", code
        )
        prices = repo.daily_prices(code)
        adjusted, current = prices["adjusted"], prices["current"]
        if instrument.currency is None:
            raise ValueError(f"No currency for {code!r} in the instrument catalogue")
        fx = align_to_index(repo.fx_rate(instrument.currency), adjusted.index)

        vol = blended_vol(adjusted, current, **vol_kwargs)
        average = average_position(
            config.capital,
            config.risk_target,
            config.idm,
            spec.weight,
            fx,
            multiplier,
            vol,
        )

        if config.forecast_mode == "none":
            position = average
        elif config.forecast_mode == "rules":
            carry = repo.carry(code) if needs_carry else None
            forecast = _forecast(
                config, RuleInputs(adjusted, current, vol, carry, instrument)
            )
            forecasts[code] = forecast
            position = position_from_forecast(forecast, average)
        else:
            position = trend_filter_position(
                adjusted, average, config.forecast_mode == "trend_filter_long_short"
            )

        if config.position_management.method == "buffering":
            held = buffer_position(
                position, average, config.position_management.buffer_fraction
            )
        else:
            held = _hold_over_unpriced_rows(position, adjusted.index)

        if config.costs_enabled:
            cost = _resolve(
                spec.cost_per_contract,
                instrument.cost_per_contract,
                "cost_per_contract",
                code,
            )
            ret = perc_returns_with_costs(
                held, adjusted, fx, multiplier, config.capital, vol, cost
            )
        else:
            ret = perc_returns(held, adjusted, fx, multiplier, config.capital)

        vols[code], averages[code] = vol, average
        positions[code], traded[code], returns[code] = position, held, ret

    instrument_returns = _frame(returns)
    portfolio_returns = aggregate_returns(instrument_returns)
    stats = {code: calculate_stats(ret) for code, ret in returns.items()}
    stats["aggregate"] = calculate_stats(portfolio_returns)

    return BacktestResult(
        config=config,
        vols=vols,
        average_positions=_frame(averages),
        forecasts=_frame(forecasts) if forecasts else None,
        positions=_frame(positions),
        traded_positions=_frame(traded),
        instrument_returns=instrument_returns,
        portfolio_returns=portfolio_returns,
        stats=stats,
    )
