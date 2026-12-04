"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Daily backtest engine: wires volatility, sizing, forecasts, position management
and P&L as the chapter 4 to 11 ``__main__`` blocks do.
"""  # noqa: E501

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from afts3.analytics.returns import aggregate_returns, perc_returns
from afts3.analytics.stats import calculate_stats
from afts3.backtest.pnl import perc_returns_with_costs
from afts3.backtest.synthetic import (
    synthetic_carry,
    synthetic_instrument,
    synthetic_prices,
)
from afts3.config.models import StrategyConfig, SyntheticSpec
from afts3.data.repository import MarketDataRepository
from afts3.forecasts.combine import combine_forecasts
from afts3.forecasts.registry import RuleInputs, Universe, get_rule
from afts3.forecasts.rules.trend import trend_filter_position
from afts3.forecasts.scaling import get_fdm
from afts3.instruments import Instrument, InstrumentCatalogue
from afts3.portfolio.correlation import common_index, covariance_matrices
from afts3.risk.sizing import average_position, position_from_forecast
from afts3.risk.volatility import VolEstimate, blended_vol
from afts3.timeseries import align_to_index
from afts3.trading.buffering import buffer_position
from afts3.trading.costs import deflated_cost_per_contract
from afts3.trading.optimisation import optimise_position_path


@dataclass
class BacktestResult:
    """Outputs of a backtest; frames have one column per instrument code.

    Each column lives on that instrument's own working index (price dates, or
    carry and price dates for carry rules); frames are their union. ``forecasts``
    is the exception: it keeps each rule's own index (for universe rules, for
    example, the union of the class members' dates); the other frames live on the
    working index. Under ``dynamic_optimisation`` the traded positions live on the
    common index instead: the union of all instruments' working indexes from
    2000-01-01 (NOTE-014), on which every instrument has a position. An
    instrument whose data ended keeps its last target to the end of that common
    index: it is held without P&L and still counted in the contract and holding
    counts.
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


@dataclass(frozen=True, eq=False)
class InstrumentInputs:
    """Everything the later stages need for one instrument (the only repository read).

    ``cost_per_contract`` is None when neither the config nor the catalogue
    gives one; ``compute_returns`` raises then, if costs are enabled.
    """

    code: str
    instrument: Instrument
    multiplier: float
    cost_per_contract: float | None
    adjusted: pd.Series
    current: pd.Series
    fx: pd.Series
    vol: VolEstimate
    carry: pd.DataFrame | None
    average_position: pd.Series


def _needs(config: StrategyConfig, need: str) -> bool:
    return config.forecast_mode == "rules" and any(
        need in get_rule(r.rule).needs for r in config.rules
    )


def _resolves(catalogue: InstrumentCatalogue, code: str) -> bool:
    try:
        catalogue.get(code)
    except KeyError:
        return False
    return True


def _carry(
    repo: MarketDataRepository,
    code: str,
    synthetic: SyntheticSpec | None,
    index: pd.Index,
) -> pd.DataFrame:
    if synthetic is None:
        return repo.carry(code)
    pairs = synthetic.pairs
    return synthetic_carry(
        {c: repo.carry(c) for c, _ in pairs}, pairs, index, code=code
    )


def prepare_inputs(
    config: StrategyConfig, repo: MarketDataRepository
) -> dict[str, InstrumentInputs]:
    """Read prices, FX and carry and compute vol and average position.

    This is the only stage that reads the repository. Each instrument keeps its
    own calendar: nothing is aligned across instruments.

    AFTS: new
    """
    catalogue = repo.catalogue()
    available = catalogue.codes()
    shadowed = [c for c in config.synthetic if _resolves(catalogue, c)]
    if shadowed:
        raise ValueError(
            f"synthetic code(s) {shadowed} are also instrument catalogue codes "
            "or data series the catalogue resolves; choose another name"
        )
    for definition in config.synthetic.values():
        for component, _ in definition.pairs:
            catalogue.get(component)  # KeyError for an unknown component
    unknown = [
        c
        for c in config.instruments
        if c not in available and c not in config.synthetic
    ]
    if unknown:
        raise ValueError(
            f"Unknown instrument(s) {unknown}; available: {available}; "
            f"synthetic: {list(config.synthetic)}"
        )

    needs_carry = _needs(config, "carry")
    vol_kwargs = config.vol.model_dump()
    inputs: dict[str, InstrumentInputs] = {}
    for code, spec in config.instruments.items():
        synthetic = config.synthetic.get(code)
        if synthetic is None:
            instrument: Instrument = catalogue.get(code)
            prices = repo.daily_prices(code)
            adjusted, current = prices["adjusted"], prices["current"]
        else:
            pairs = synthetic.pairs
            instrument = synthetic_instrument(
                code,
                [(replace(catalogue.get(c), instrument_code=c), r) for c, r in pairs],
            )
            daily = {c: repo.daily_prices(c) for c, _ in pairs}
            start = None if synthetic.start is None else pd.Timestamp(synthetic.start)
            prices = synthetic_prices(
                {c: d["adjusted"] for c, d in daily.items()},
                {c: d["current"] for c, d in daily.items()},
                pairs,
                start,
                code=code,
            )
            adjusted, current = prices["adjusted"], prices["current"]
        multiplier = _resolve(
            spec.multiplier, instrument.multiplier, "multiplier", code
        )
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
        cost = (
            spec.cost_per_contract
            if spec.cost_per_contract is not None
            else instrument.cost_per_contract
        )
        inputs[code] = InstrumentInputs(
            code=code,
            instrument=instrument,
            multiplier=multiplier,
            cost_per_contract=cost,
            adjusted=adjusted,
            current=current,
            fx=fx,
            vol=vol,
            carry=(
                _carry(repo, code, synthetic, adjusted.index) if needs_carry else None
            ),
            average_position=average,
        )
    return inputs


def _rule_inputs(item: InstrumentInputs, universe: Universe | None) -> RuleInputs:
    return RuleInputs(
        item.adjusted,
        item.current,
        item.vol,
        item.carry,
        item.instrument,
        item.code,
        universe,
    )


def build_universe(
    config: StrategyConfig, inputs: dict[str, InstrumentInputs]
) -> Universe | None:
    """Collect every instrument's rule inputs and asset class, if a rule needs them.

    The asset class is ``config.asset_classes[code]`` if given, else the
    catalogue's. Returns None unless some rule needs ``"universe"``.

    AFTS: new
    """
    if not _needs(config, "universe"):
        return None
    classes: dict[str, str] = {}
    for code, item in inputs.items():
        if code in config.synthetic and code not in config.asset_classes:
            raise ValueError(
                f"No asset class for synthetic {code!r}: a universe rule would "
                "average it into its base's class; set "
                f"asset_classes: {{{code}: <class>}} in the config"
            )
        asset_class = config.asset_classes.get(code) or item.instrument.asset_class
        if not asset_class:
            raise ValueError(
                f"No asset class for {code!r}: a universe rule needs one; set it "
                f"under 'asset_classes' in the config or in the instrument catalogue"
            )
        classes[code] = asset_class
    members = {code: _rule_inputs(item, None) for code, item in inputs.items()}
    return Universe(members, classes)


def _combine(config: StrategyConfig, rule_inputs: RuleInputs) -> pd.Series:
    forecasts = []
    for spec in config.rules:
        entry = get_rule(spec.rule)
        forecasts.append(entry.func(rule_inputs, **spec.params))
    fdm = (
        get_fdm(len(config.rules), config.fdm_table)
        if config.fdm == "auto"
        else config.fdm
    )
    weights = None
    if config.rules[0].weight is not None:
        weights = [float(r.weight) for r in config.rules]  # type: ignore[arg-type]
    return combine_forecasts(forecasts, weights, fdm)


def compute_forecasts(
    config: StrategyConfig,
    inputs: dict[str, InstrumentInputs],
    universe: Universe | None,
) -> dict[str, pd.Series]:
    """Combined forecast per instrument; empty unless ``forecast_mode`` is rules.

    AFTS: new
    """
    if config.forecast_mode != "rules":
        return {}
    return {
        code: _combine(config, _rule_inputs(item, universe))
        for code, item in inputs.items()
    }


def _working_index(item: InstrumentInputs) -> pd.Index:
    """Price dates, plus carry dates when carry data is loaded."""
    if item.carry is None:
        return item.adjusted.index
    return item.adjusted.index.union(item.carry.index)


def compute_positions(
    config: StrategyConfig,
    inputs: dict[str, InstrumentInputs],
    forecasts: dict[str, pd.Series],
) -> dict[str, pd.Series]:
    """Position per instrument: forecast-scaled average position, or a trend filter.

    A forecast on a different index than the instrument's working index is
    aligned onto it with ``align_to_index``, which also forward-fills interior
    NaNs; a forecast already on the working index is used as is.

    AFTS: new
    """
    positions: dict[str, pd.Series] = {}
    for code, item in inputs.items():
        average = item.average_position
        if config.forecast_mode == "none":
            positions[code] = average
        elif config.forecast_mode == "rules":
            forecast = forecasts[code]
            working = _working_index(item)
            if not forecast.index.equals(working):
                forecast = align_to_index(forecast, working)
            positions[code] = position_from_forecast(forecast, average)
        else:
            positions[code] = trend_filter_position(
                item.adjusted,
                average,
                config.forecast_mode == "trend_filter_long_short",
            )
    return positions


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


def _unit_cost(code: str, item: InstrumentInputs, cost_multiplier: float) -> pd.Series:
    """Cost per contract in base currency on the price index (zero without a penalty).

    With ``cost_multiplier`` 0 costs play no role, so they are zero and a NaN
    final vol cannot switch the instrument off. A penalty needs a cost, and the
    deflated cost needs a finite final vol.
    """
    if cost_multiplier == 0:
        return pd.Series(0.0, index=item.current.index)
    if item.cost_per_contract is None:
        raise ValueError(
            f"No cost_per_contract for {code!r}: position_management."
            f"cost_multiplier is {cost_multiplier}, so the optimiser needs a "
            f"cost; set it in the config instrument"
        )
    cost = deflated_cost_per_contract(item.vol, item.cost_per_contract) * item.fx
    if not np.isfinite(cost.to_numpy()).any():
        raise ValueError(
            f"No finite cost for {code!r}: position_management.cost_multiplier "
            f"is {cost_multiplier}, but its cost_per_contract deflated by the "
            f"final vol is missing (is the last price or vol NaN?)"
        )
    return cost


def _optimise(
    config: StrategyConfig,
    inputs: dict[str, InstrumentInputs],
    positions: dict[str, pd.Series],
) -> dict[str, pd.Series]:
    """Chapter 25 dynamic optimisation of whole-number positions, all at once.

    Each input is read as its last known value strictly before the date
    (BUG-025: NaNs are dropped, so a gap holds the instrument instead of
    switching it off, as carry-only rows do too, NOTE-005); the dates are the
    union of the positions' indexes.
    """
    management = config.position_management
    unit_costs = {
        code: _unit_cost(code, item, management.cost_multiplier)
        for code, item in inputs.items()
    }
    covariances = covariance_matrices(
        {code: item.adjusted for code, item in inputs.items()},
        {code: item.current for code, item in inputs.items()},
        {code: item.vol for code, item in inputs.items()},
    )
    dates = common_index(positions)
    if dates.empty or not covariances.matrices:
        raise ValueError(
            "dynamic_optimisation has no dates: it starts on 2000-01-01 and needs "
            "a weekly covariance grid from then on, but no instrument has enough "
            "data after that date"
        )
    path = optimise_position_path(
        optimal={code: p.dropna() for code, p in positions.items()},
        prices={code: item.current.dropna() for code, item in inputs.items()},
        fx={code: item.fx.dropna() for code, item in inputs.items()},
        unit_costs={code: cost.dropna() for code, cost in unit_costs.items()},
        multipliers={code: item.multiplier for code, item in inputs.items()},
        dates=dates,
        covariance_before=covariances.most_recent_before,
        capital=config.capital,
        cost_multiplier=management.cost_multiplier,
        tracking_error_buffer=management.tracking_error_buffer,
    )
    return {code: path[code] for code in inputs}


def manage_positions(
    config: StrategyConfig,
    inputs: dict[str, InstrumentInputs],
    positions: dict[str, pd.Series],
) -> dict[str, pd.Series]:
    """Positions actually held, given all instruments' positions at once.

    ``buffering`` and ``none`` manage each instrument on its own (buffering, or
    holding over unpriced rows), on its working index. ``dynamic_optimisation``
    optimises whole-number positions for all instruments together and returns
    them on the common index (NOTE-014). With ``round_positions`` every method's
    positions are then rounded to whole contracts.

    AFTS: new
    """
    if config.position_management.method == "dynamic_optimisation":
        held = _optimise(config, inputs, positions)
    else:
        held = {}
        for code, item in inputs.items():
            position = positions[code]
            if config.position_management.method == "buffering":
                held[code] = buffer_position(
                    position,
                    item.average_position,
                    config.position_management.buffer_fraction,
                )
            else:
                held[code] = _hold_over_unpriced_rows(position, item.adjusted.index)
    if config.round_positions:
        held = {code: position.round() for code, position in held.items()}
    return held


def compute_returns(
    config: StrategyConfig,
    inputs: dict[str, InstrumentInputs],
    held: dict[str, pd.Series],
) -> dict[str, pd.Series]:
    """Percentage returns per instrument, net of costs if enabled.

    With costs on, an instrument whose cost deflated by the final vol has no finite
    value raises ``ValueError`` naming it: NOTE-001 deflates every day's cost by the
    last vol, so a NaN last price would turn all its returns NaN, and
    ``aggregate_returns`` would drop the instrument silently (NOTE-030).

    AFTS: new
    """
    returns: dict[str, pd.Series] = {}
    for code, item in inputs.items():
        if config.costs_enabled:
            cost = _resolve(item.cost_per_contract, None, "cost_per_contract", code)
            deflated = deflated_cost_per_contract(item.vol, cost)
            if not np.isfinite(deflated.to_numpy()).any():
                raise ValueError(
                    f"No finite cost for {code!r}: its cost_per_contract deflated "
                    f"by the final vol is missing (is the last price or vol NaN?)"
                )
            returns[code] = perc_returns_with_costs(
                held[code],
                item.adjusted,
                item.fx,
                item.multiplier,
                config.capital,
                item.vol,
                cost,
            )
        else:
            returns[code] = perc_returns(
                held[code], item.adjusted, item.fx, item.multiplier, config.capital
            )
    return returns


def run_backtest(config: StrategyConfig, repo: MarketDataRepository) -> BacktestResult:
    """Run a daily backtest of ``config`` on the data in ``repo``.

    Composes the public stages: ``prepare_inputs`` (the only repository read),
    ``build_universe``, ``compute_forecasts``, ``compute_positions``,
    ``manage_positions`` and ``compute_returns``. Every per-instrument
    calculation runs on that instrument's own working index (its price dates,
    or the union of price and carry dates when a carry rule is used); result
    frames are assembled on the union of those indexes (``dynamic_optimisation``
    holds all instruments on the common index).

    AFTS: ch11 · original: chapter11.calculate_position_dict_with_forecast_applied
    (and the chapter4, chapter5, chapter8, chapter10 __main__ wiring)
    """
    inputs = prepare_inputs(config, repo)
    universe = build_universe(config, inputs)
    forecasts = compute_forecasts(config, inputs, universe)
    positions = compute_positions(config, inputs, forecasts)
    held = manage_positions(config, inputs, positions)
    returns = compute_returns(config, inputs, held)

    instrument_returns = _frame(returns)
    portfolio_returns = aggregate_returns(instrument_returns)
    stats = {code: calculate_stats(ret) for code, ret in returns.items()}
    stats["aggregate"] = calculate_stats(portfolio_returns)

    return BacktestResult(
        config=config,
        vols={code: item.vol for code, item in inputs.items()},
        average_positions=_frame({c: i.average_position for c, i in inputs.items()}),
        forecasts=_frame(forecasts) if forecasts else None,
        positions=_frame(positions),
        traded_positions=_frame(held),
        instrument_returns=instrument_returns,
        portfolio_returns=portfolio_returns,
        stats=stats,
    )
