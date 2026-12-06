"""AFTS3 against pysystemtrade, stage by stage (spec S§5.4, FR-I06).

The fixtures ``tests/fixtures/parity/<case>/<instrument>/<stage>.parquet`` hold
pysystemtrade's stage outputs for the parity cases, run on AFTS3's exported data
(``tools/make_pst_parity.py``). Three layers compare AFTS3 with them:

- **End to end** (``test_parity[case-stage-instrument]``): each stage recomputed with
  AFTS3's public API on AFTS3's own ``ParquetRepository`` (``afts3_stages``), in the
  fixture's units, compared on the dates both have. This is a smoke check: the vol
  is bounded only to about 65 % relative (PST-005, PST-016), AFTS3's
  percentage-return vol path is checked by the golden masters, not here, and every
  later stage is skipped because the vol already differs on every date.
- **Stage-isolated** (``test_stage_isolated[case-check-instrument]``): AFTS3's own
  stage function fed pysystemtrade's upstream output (a check named
  ``<stage>.from_<inputs>``), so that a formula difference shows even where the
  upstream stages already differ.
- **Chained** (``<stage>.chain_from_pst_price_vol``, run by ``test_stage_isolated``):
  the engine's ``compute_forecasts``, ``compute_positions`` and ``manage_positions``
  on pysystemtrade's daily price, vol and roll rule, with the engine's own average
  position (``prepare_inputs``) moved onto pysystemtrade's vol. It checks the
  chain from the combined forecast to the buffered position (the combined forecast is
  equal, the positions differ only on PST-014's and PST-009's date ranges); ``pnl`` is
  checked stage-isolated only, on pysystemtrade's buffered position and deflator.

A pair of values passes when ``|afts3 - pysystemtrade| <= atol + rtol *
|pysystemtrade|`` with ``DEFAULT`` (1e-9, 1e-9) unless a ``Tolerance`` of
``tolerances.TOLERANCES`` covers that instrument and date; ``SKIPPED`` checks are not
compared; a date where exactly one side is NaN fails unless ``NAN_EQUALS_ZERO`` pins it
(an exact 0 on the other side, on exactly the pinned number of dates). Every
tolerance, skip and NaN rule cites a ``PST-`` entry of ``docs/parity-log.md`` (guarded
below), and every tolerance's own worst date uses more than half of it.
"""

from __future__ import annotations

import functools
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
import pytest
from tools.golden.fixture_io import read_fixture
from tools.make_pst_parity import FIXTURES, PARITY_CASES, expected_stages

from afts3.analytics.returns import perc_returns
from afts3.backtest.engine import (
    InstrumentInputs,
    build_universe,
    compute_forecasts,
    compute_positions,
    compute_returns,
    manage_positions,
    prepare_inputs,
)
from afts3.config.models import RuleSpec, StrategyConfig, load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.combine import combine_forecasts
from afts3.forecasts.registry import RuleInputs, get_rule
from afts3.forecasts.rules.carry import annualised_carry, smoothed_carry
from afts3.forecasts.rules.trend import ewmac
from afts3.forecasts.scaling import CARRY_SCALAR, EWMAC_SCALARS, cap
from afts3.integrations.pysystemtrade import PINNED_COMMIT
from afts3.integrations.pysystemtrade.pst_config import pst_system_config
from afts3.risk.volatility import VolEstimate, blended_vol
from afts3.timeseries import align_to_index
from afts3.trading.costs import historic_costs
from tests.parity.tolerances import (
    DEFAULT,
    NAN_EQUALS_ZERO,
    SKIPPED,
    TOLERANCES,
    NanRule,
    Tolerance,
)
from tests.traceability.test_parity_log import PARITY_LOG, parity_entries

pytestmark = pytest.mark.parity

CASES = tuple(PARITY_CASES)
PNL_COLUMNS = {"pnl": "net", "pnl_gross": "gross", "pnl_costs": "costs"}
CHAIN = "chain_from_pst_price_vol"
_PST_ID = re.compile(r"PST-\d{3}")
_CITABLE = ("tolerated", "kept")  # resolutions under which a difference remains


# ------------------------------------------------------------------ fixtures


@functools.cache
def _meta(case: str) -> dict:
    return json.loads((FIXTURES / case / "meta.json").read_text())


@functools.cache
def _config(case: str) -> StrategyConfig:
    return load_config(PARITY_CASES[case])


def _instruments(case: str) -> list[str]:
    return list(_meta(case)["instruments"])


def _variations(case: str) -> list[tuple[RuleSpec, str]]:
    """Each configured rule with its pysystemtrade variation name (``meta.json``)."""
    return list(zip(_config(case).rules, _meta(case)["rules"], strict=True))


@functools.cache
def pst_stage(case: str, code: str, stage: str) -> pd.Series:
    """pysystemtrade's output of ``stage`` (``pnl``: the net column) for ``code``.

    ``pnl_gross`` and ``pnl_costs`` are the other two columns of the ``pnl`` file.

    AFTS: new
    """
    fixture = read_fixture(FIXTURES / case, code)
    if stage in PNL_COLUMNS:
        series = fixture.frame("pnl")[PNL_COLUMNS[stage]]
    else:
        series = fixture.series(stage)
    return series.set_axis(pd.DatetimeIndex(series.index).as_unit("ns")).astype(float)


def _params(spec: RuleSpec) -> dict:
    return {**get_rule(spec.rule).defaults, **spec.params}


def _scalar(spec: RuleSpec) -> float:
    """The forecast scalar the registered rule applies (``afts3.forecasts.scaling``)."""
    if spec.rule == "ewmac":
        return EWMAC_SCALARS[_params(spec)["fast_span"]]
    return CARRY_SCALAR


def _spec(case: str, name: str) -> RuleSpec:
    return {n: spec for spec, n in _variations(case)}[name]


# ------------------------------------------------------- AFTS3, end to end


@dataclass(frozen=True, eq=False)
class _Run:
    config: StrategyConfig
    inputs: dict[str, InstrumentInputs]
    stages: dict[tuple[str, str], pd.Series]  # (stage, instrument) -> series


def _raw_forecast(spec: RuleSpec, rule_inputs: RuleInputs) -> pd.Series:
    """The rule's forecast before its scalar and cap, as the registered rule has it."""
    params = _params(spec)
    if spec.rule == "ewmac":
        fast = params["fast_span"]
        raw = ewmac(rule_inputs.adjusted_price, fast, 4 * fast)
        return raw / rule_inputs.vol.daily_price_terms()
    return smoothed_carry(rule_inputs.carry, rule_inputs.vol, params["span"])


@functools.cache
def _afts3_run(case: str) -> _Run:
    config = _config(case)
    inputs = prepare_inputs(config, ParquetRepository())
    universe = build_universe(config, inputs)
    forecasts = compute_forecasts(config, inputs, universe)
    positions = compute_positions(config, inputs, forecasts)
    held = manage_positions(config, inputs, positions)
    returns = compute_returns(config, inputs, held)
    stages: dict[tuple[str, str], pd.Series] = {}
    for code, item in inputs.items():
        rule_inputs = RuleInputs(
            item.adjusted,
            item.current,
            item.vol,
            item.carry,
            item.instrument,
            code,
            universe,
        )
        stages["vol", code] = item.vol.daily_price_terms()
        for spec, name in _variations(case):
            stages[f"forecast_raw_{name}", code] = _raw_forecast(spec, rule_inputs)
            rule = get_rule(spec.rule)
            stages[f"forecast_{name}", code] = rule.func(rule_inputs, **spec.params)
        stages["combined_forecast", code] = forecasts[code]
        stages["position", code] = positions[code]
        stages["buffered_position", code] = held[code]
        stages["pnl", code] = 100.0 * returns[code]  # percent of capital
    return _Run(config, inputs, stages)


def afts3_stages(case: str) -> dict[str, pd.DataFrame]:
    """AFTS3's stages of a parity case in the fixture's units, a column per instrument.

    Recomputed with the public API on AFTS3's own ``ParquetRepository``:
    ``prepare_inputs``, ``build_universe``, ``compute_forecasts``,
    ``compute_positions``, ``manage_positions`` and ``compute_returns``. ``vol`` is
    ``VolEstimate.daily_price_terms`` (price points per day); ``forecast_<rule>`` is
    ``get_rule(name).func`` on ``RuleInputs``, and ``forecast_raw_<rule>`` its input
    before the scalar and cap (``ewmac`` over the daily price vol, ``smoothed_carry``);
    ``pnl`` is ``compute_returns`` times 100 (percent of capital, the ``net`` column).
    Each instrument keeps its own dates; the frame is their union.

    AFTS: new
    """
    run = _afts3_run(case)
    names = dict.fromkeys(stage for stage, _ in run.stages)
    return {
        stage: pd.concat(
            {code: run.stages[stage, code] for code in run.inputs}, axis=1, sort=True
        )
        for stage in names
    }


# ------------------------------------------- AFTS3 fed pysystemtrade's inputs


def pst_daily_price(adjusted: pd.Series) -> pd.Series:
    """pysystemtrade's daily price of an exported adjusted price series.

    ``resample("1B").last()``: ``sysdata.sim.sim_data.simData`` reads daily prices
    through ``syscore.pandas.frequency.resample_prices_to_business_day_index``; a
    business day without a price is a NaN row (PST-007).

    AFTS: new
    PST: syscore.pandas.frequency.resample_prices_to_business_day_index
    """
    return adjusted.resample("1B").last()


def pst_kept_rolls(carry: pd.DataFrame | None) -> pd.DataFrame | None:
    """AFTS3's carry table without the rows whose roll pysystemtrade does not use.

    pysystemtrade leaves a roll out where it has no annualised value (no price, no
    carry price, no contract, or equal contracts) and where it is zero
    (``rawCarryData.raw_futures_roll`` sets a zero roll to NaN), and its smoothing
    passes over those rows; AFTS3 forward-fills them (PST-013). Removing the rows
    from AFTS3's input makes them NaN in ``vol_adjusted_carry`` too.

    AFTS: new
    PST: sysobjects.carry_data.rawCarryData
    """
    if carry is None:
        return None
    annual = annualised_carry(carry)
    roll = carry["price"] - carry["carry"]
    return carry[annual.notna() & np.isfinite(annual) & (roll != 0)]


def pst_cost_deflator(price: pd.Series) -> pd.Series:
    """pysystemtrade's cost deflator for a business-day price (PST-010).

    The 180-row rolling standard deviation (at least 3 rows) of the forward-filled
    business-day price differences, forward-filled, over its final value.

    AFTS: new
    PST: syscore.pandas.strategy_functions.calculate_cost_deflator
    """
    daily = price.resample("1B").ffill().ffill()
    vol = daily.diff().rolling(180, min_periods=3).std().ffill()
    return vol / vol.iloc[-1]


@functools.cache
def _pst_view(case: str, code: str) -> InstrumentInputs:
    """The engine's inputs for ``code`` with pysystemtrade's price, vol and rolls.

    The vol is a price-difference, daily ``VolEstimate`` (pysystemtrade's units); the
    carry table keeps only pysystemtrade's rolls (``pst_kept_rolls``). The average
    position is the engine's own (``prepare_inputs``) moved onto pysystemtrade's vol:
    times AFTS3's vol in price points it is the vol-free part (capital × IDM ×
    weight × risk target over multiplier × FX × 16), which is forward-filled onto the
    business days and divided by pysystemtrade's vol.
    """
    item = _afts3_run(case).inputs[code]
    price = pst_daily_price(item.adjusted)
    pst_vol = pst_stage(case, code, "vol")
    if not price.index.equals(pst_vol.index):
        raise ValueError(
            f"{case} {code}: the rebuilt daily price is not on vol's dates"
        )
    vol = VolEstimate(pst_vol, price, use_perc_returns=False, annualised=False)
    vol_free = item.average_position * item.vol.daily_price_terms()
    average = align_to_index(vol_free, price.index) / pst_vol
    return replace(
        item,
        adjusted=price,
        current=price,
        fx=align_to_index(item.fx, price.index),
        vol=vol,
        carry=pst_kept_rolls(item.carry),
        average_position=average,
    )


def _isolated_vol(case: str, code: str) -> pd.Series:
    price = _pst_view(case, code).adjusted
    # AFTS3's estimator in pysystemtrade's units: price differences, daily
    kwargs = _config(case).vol.model_dump() | {"use_perc_returns": False}
    vol = blended_vol(price, price, **(kwargs | {"annualise": False}))
    return vol.values  # noqa: PD011 (a VolEstimate, not a pandas ``.values``)


def _isolated_raw(case: str, code: str, name: str, source: str) -> pd.Series:
    view = _pst_view(case, code)
    if source == "from_pst_vol":  # AFTS3's whole carry table (PST-013)
        view = replace(view, carry=_afts3_run(case).inputs[code].carry)
    rule_inputs = RuleInputs(view.adjusted, view.current, view.vol, view.carry)
    return _raw_forecast(_spec(case, name), rule_inputs)


def _isolated_capped(case: str, code: str, name: str) -> pd.Series:
    raw = pst_stage(case, code, f"forecast_raw_{name}")
    return cap(raw * _scalar(_spec(case, name)))


def _isolated_combined(case: str, code: str) -> pd.Series:
    # the formula alone: pysystemtrade's capped forecasts with the weights and FDM it
    # was given; the engine's own choice of them is the chained check's
    pst = _meta(case)["config"]["pysystemtrade"]
    names = [name for _, name in _variations(case)]
    forecasts = [pst_stage(case, code, f"forecast_{name}") for name in names]
    weights = [float(pst["forecast_weights"][name]) for name in names]
    return combine_forecasts(forecasts, weights, float(pst["forecast_div_multiplier"]))


def _isolated_position(case: str, code: str) -> pd.Series:
    combined = {code: pst_stage(case, code, "combined_forecast")}
    return compute_positions(_config(case), {code: _pst_view(case, code)}, combined)[
        code
    ]


def _isolated_buffered(case: str, code: str) -> pd.Series:
    position = {code: pst_stage(case, code, "position")}
    return manage_positions(_config(case), {code: _pst_view(case, code)}, position)[
        code
    ]


@functools.cache
def _chain(case: str, code: str) -> dict[str, pd.Series]:
    """The engine from combined forecast to buffered position on ``_pst_view``."""
    config, inputs = _config(case), {code: _pst_view(case, code)}
    forecasts = compute_forecasts(config, inputs, build_universe(config, inputs))
    positions = compute_positions(config, inputs, forecasts)
    held = manage_positions(config, inputs, positions)
    return {
        "combined_forecast": forecasts[code],
        "position": positions[code],
        "buffered_position": held[code],
    }


def _isolated_gross(case: str, code: str) -> pd.Series:
    # AFTS3's own adjusted price: its differences over AFTS3's dates are the moves
    # pysystemtrade books after forward-filling its business-day price
    # (systems/accounts/pandl_calculators/pandl_calculation.py, calculate_pandl)
    item = _afts3_run(case).inputs[code]
    held = pst_stage(case, code, "buffered_position")
    returns = perc_returns(
        held, item.adjusted, item.fx, item.multiplier, _config(case).capital
    )
    return 100.0 * returns


def _pst_deflator_vol(case: str, code: str) -> VolEstimate:
    """pysystemtrade's cost deflator as a ``VolEstimate``: AFTS3's cost functions
    divide it by its final value, which is 1 already."""
    price = _pst_view(case, code).adjusted
    return VolEstimate(pst_cost_deflator(price), price, False, False)


def _costs(case: str, code: str, vol: VolEstimate) -> pd.Series:
    item = _afts3_run(case).inputs[code]
    held = pst_stage(case, code, "buffered_position")
    costs = historic_costs(held, vol, item.cost_per_contract)
    fx = align_to_index(item.fx, costs.index)
    return -100.0 * costs * fx / _config(case).capital


def _isolated_costs(case: str, code: str) -> pd.Series:
    return _costs(case, code, _pst_view(case, code).vol)


def _isolated_costs_pst_deflator(case: str, code: str) -> pd.Series:
    # pysystemtrade's deflator in place of AFTS3's (PST-010): what remains is the
    # trade AFTS3 charges (PST-011)
    return _costs(case, code, _pst_deflator_vol(case, code))


def _isolated_net(case: str, code: str) -> pd.Series:
    # the engine's compute_returns with pysystemtrade's deflator (PST-010), so that
    # its costs are compared at the default tolerance (p1: PST-011). AFTS3 books a
    # return only on a date with a price; pysystemtrade also trades on business days
    # without one and books the cost there (PST-007), which the costs checks compare
    item = _afts3_run(case).inputs[code]
    view = replace(
        _pst_view(case, code),
        adjusted=item.adjusted,
        current=item.current,
        fx=item.fx,
        vol=_pst_deflator_vol(case, code),
    )
    held = {code: pst_stage(case, code, "buffered_position")}
    returns = compute_returns(_config(case), {code: view}, held)[code]
    return 100.0 * returns.reindex(item.adjusted.index)


def isolated_checks(case: str) -> list[str]:
    """Names ``<stage>.from_<inputs>`` and ``<stage>.chain_from_pst_price_vol``.

    ``pst_price`` is pysystemtrade's daily price (``pst_daily_price``), ``pst_vol`` its
    vol stage, ``pst_rolls`` the carry rows it uses (``pst_kept_rolls``), and
    ``pst_deflator`` its cost deflator (``pst_cost_deflator``); the other inputs are
    the pysystemtrade stages named. AFTS3's own data supplies what pysystemtrade has
    no stage for (carry table, FX, multiplier, cost, the engine's average position).

    AFTS: new
    """
    checks = ["vol.from_pst_price"]
    for spec, name in _variations(case):
        if spec.rule == "ewmac":
            checks.append(f"forecast_raw_{name}.from_pst_price_vol")
        else:
            checks.append(f"forecast_raw_{name}.from_pst_vol_pst_rolls")
            checks.append(f"forecast_raw_{name}.from_pst_vol")
    checks += [f"forecast_{name}.from_pst_raw" for _, name in _variations(case)]
    checks += ["combined_forecast.from_pst_forecasts", "position.from_pst_combined_vol"]
    if _config(case).position_management.method == "buffering":
        checks.append("buffered_position.from_pst_position_vol")
    checks += [f"{stage}.{CHAIN}" for stage in _chain_stages()]
    checks += [
        "pnl_gross.from_pst_buffered",
        "pnl_costs.from_pst_buffered_vol",
        "pnl_costs.from_pst_buffered_pst_deflator",
        "pnl.from_pst_buffered_pst_deflator",
    ]
    return checks


def _chain_stages() -> tuple[str, ...]:
    return ("combined_forecast", "position", "buffered_position")


def isolated_pair(case: str, check: str, code: str) -> tuple[pd.Series, pd.Series]:
    """(AFTS3, pysystemtrade) series of a stage-isolated or chained check.

    AFTS: new
    """
    stage, source = check.split(".")
    expected = pst_stage(case, code, stage)
    if source == CHAIN:
        return _chain(case, code)[stage], expected
    if stage == "vol":
        return _isolated_vol(case, code), expected
    if stage.startswith("forecast_raw_"):
        name = stage.removeprefix("forecast_raw_")
        return _isolated_raw(case, code, name, source), expected
    if stage.startswith("forecast_"):
        return _isolated_capped(case, code, stage.removeprefix("forecast_")), expected
    if stage == "pnl_costs":
        if source == "from_pst_buffered_pst_deflator":
            return _isolated_costs_pst_deflator(case, code), expected
        return _isolated_costs(case, code), expected
    computed: dict[str, Callable[[str, str], pd.Series]] = {
        "combined_forecast": _isolated_combined,
        "position": _isolated_position,
        "buffered_position": _isolated_buffered,
        "pnl_gross": _isolated_gross,
        "pnl": _isolated_net,
    }
    return computed[stage](case, code), expected


def end_to_end_pair(case: str, stage: str, code: str) -> tuple[pd.Series, pd.Series]:
    """(AFTS3, pysystemtrade) series of an end-to-end stage.

    AFTS: new
    """
    return _afts3_run(case).stages[stage, code], pst_stage(case, code, stage)


def _pair(case: str, check: str, code: str) -> tuple[pd.Series, pd.Series]:
    if "." in check:
        return isolated_pair(case, check, code)
    return end_to_end_pair(case, check, code)


# ---------------------------------------------------------------- comparison

Bounds = tuple[np.ndarray, np.ndarray, np.ndarray]  # rtol, atol, tolerance index


def _default_bounds(dates: pd.DatetimeIndex) -> Bounds:
    n = len(dates)
    return np.full(n, DEFAULT[0]), np.full(n, DEFAULT[1]), np.full(n, -1)


def bounds_of(case: str, check: str, code: str) -> Callable[[pd.DatetimeIndex], Bounds]:
    """Per-date (rtol, atol, index of the covering tolerance or -1) for a check.

    A date that no tolerance of ``code`` covers keeps ``DEFAULT``; two tolerances
    covering one date raise ``ValueError``.

    AFTS: new
    """
    tolerances = TOLERANCES.get((case, check), ())

    def bounds(dates: pd.DatetimeIndex) -> Bounds:
        rtol, atol, owner = _default_bounds(dates)
        for index, tolerance in enumerate(tolerances):
            if tolerance.instrument != code:
                continue
            covered = np.ones(len(dates), dtype=bool)
            if tolerance.start is not None:
                covered &= dates >= pd.Timestamp(tolerance.start)
            if tolerance.end is not None:
                covered &= dates <= pd.Timestamp(tolerance.end)
            if (owner[covered] >= 0).any():
                raise ValueError(f"{case} {check} {code}: tolerances overlap")
            rtol[covered], atol[covered], owner[covered] = (
                tolerance.rtol,
                tolerance.atol,
                index,
            )
        return rtol, atol, owner

    return bounds


@dataclass(frozen=True)
class Comparison:
    """How two series compare on the dates both have.

    ``common`` counts dates in both indexes; ``compared`` those where both values
    are not NaN; ``nan_as_zero`` dates where one side is NaN and the other exactly 0;
    ``nan_other`` dates where one side is NaN and the other a value other than 0.
    ``usage`` is the largest ``|a - b| / (atol + rtol * |b|)`` over the compared dates
    (above 1 fails), at ``worst``; ``usage_by_tolerance`` the same over each covering
    tolerance's own dates (index into the check's tolerances); ``max_abs`` the largest
    absolute difference.
    """

    rows: int
    common: int
    compared: int
    nan_as_zero: int
    nan_other: int
    first_nan_other: str | None
    max_abs: float
    usage: float
    worst: str | None
    usage_by_tolerance: tuple[tuple[int, float], ...]


def compare(
    actual: pd.Series,
    expected: pd.Series,
    bounds: Callable[[pd.DatetimeIndex], Bounds] = _default_bounds,
) -> Comparison:
    """Compare ``actual`` (AFTS3) with ``expected`` (pysystemtrade) on common dates.

    AFTS: new
    """
    dates = actual.index.intersection(expected.index)
    a = actual.reindex(dates).to_numpy(dtype=float)
    b = expected.reindex(dates).to_numpy(dtype=float)
    a_nan, b_nan = np.isnan(a), np.isnan(b)
    one_sided = a_nan ^ b_nan
    zero = one_sided & (np.where(a_nan, b, a) == 0)
    other = one_sided & ~zero
    both = ~a_nan & ~b_nan
    rtol, atol, owner = (x[both] for x in bounds(dates))
    diff = np.abs(a[both] - b[both])
    bound = atol + rtol * np.abs(b[both])
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(diff == 0, 0.0, diff / bound)
    worst = int(np.argmax(ratio)) if ratio.size else None
    by_tolerance = tuple(
        (int(i), float(ratio[owner == i].max())) for i in np.unique(owner[owner >= 0])
    )
    return Comparison(
        rows=len(expected),
        common=len(dates),
        compared=int(both.sum()),
        nan_as_zero=int(zero.sum()),
        nan_other=int(other.sum()),
        first_nan_other=str(dates[other][0].date()) if other.any() else None,
        max_abs=float(diff.max()) if diff.size else 0.0,
        usage=float(ratio.max()) if ratio.size else 0.0,
        worst=None if worst is None else str(dates[both][worst].date()),
        usage_by_tolerance=by_tolerance,
    )


@functools.cache
def _comparison(case: str, check: str, code: str) -> Comparison:
    actual, expected = _pair(case, check, code)
    return compare(actual, expected, bounds_of(case, check, code))


def _pinned_nan_as_zero(case: str, check: str, code: str) -> int:
    rule = NAN_EQUALS_ZERO.get((case, check))
    return 0 if rule is None else rule.counts.get(code, 0)


def _assert_parity(case: str, check: str, code: str) -> None:
    result = _comparison(case, check, code)
    cited = [
        t.pst_id for t in TOLERANCES.get((case, check), ()) if t.instrument == code
    ]
    where = f"{case} {check} {code} (tolerances: {cited or 'default'})"
    # not vacuous: most of pysystemtrade's rows are compared
    assert result.common >= 0.9 * result.rows, f"{where}: {result}"
    assert result.compared >= 0.9 * result.common, f"{where}: {result}"
    assert result.nan_other == 0, (
        f"{where}: {result.nan_other} dates with NaN on one side and a value other "
        f"than 0 on the other, first {result.first_nan_other}"
    )
    pinned = _pinned_nan_as_zero(case, check, code)
    assert (
        result.nan_as_zero == pinned
    ), f"{where}: {result.nan_as_zero} dates with NaN against 0, {pinned} pinned"
    assert result.usage <= 1.0, (
        f"{where}: largest difference {result.max_abs:.6g}; on {result.worst} the "
        f"difference is {result.usage:.4g} times the bound"
    )


# --------------------------------------------------------------------- tests

ALL_END_TO_END = [
    (case, stage, code)
    for case in CASES
    for code in _instruments(case)
    for stage in expected_stages(_meta(case)["rules"])
]
# a skipped stage differs on nearly every date (PST-005): it is not parametrised, and
# `test_skipped_check_still_differs` keeps it honest
END_TO_END = [p for p in ALL_END_TO_END if p[:2] not in SKIPPED]
ISOLATED = [
    (case, check, code)
    for case in CASES
    for code in _instruments(case)
    for check in isolated_checks(case)
]


def _id(params: tuple[str, str, str]) -> str:
    return "-".join(params)


@pytest.mark.parametrize(
    ("case", "stage", "code"), END_TO_END, ids=[_id(p) for p in END_TO_END]
)
def test_parity(case, stage, code):
    _assert_parity(case, stage, code)


@pytest.mark.parametrize(
    ("case", "check", "code"), ISOLATED, ids=[_id(p) for p in ISOLATED]
)
def test_stage_isolated(case, check, code):
    _assert_parity(case, check, code)


@pytest.mark.parametrize("case", CASES)
def test_fixtures_come_from_the_case_configs(case):
    # a stale fixture (config, pysystemtrade config or pin changed since it was
    # generated) fails here: regenerate it with tools/make_pst_parity.py
    meta, config = _meta(case), _config(case)
    assert meta["pysystemtrade_commit"] == PINNED_COMMIT
    assert meta["config"]["afts3"] == config.model_dump(mode="json")
    catalogue = ParquetRepository().catalogue()
    assert meta["config"]["pysystemtrade"] == pst_system_config(config, catalogue)
    assert meta["instruments"] == list(config.instruments)


@pytest.mark.parametrize("case", CASES)
def test_raw_forecast_is_the_rules_input(case):
    # forecast_raw_<rule> is what the registered rule scales and caps
    run = _afts3_run(case)
    for code in run.inputs:
        for spec, name in _variations(case):
            raw = run.stages[f"forecast_raw_{name}", code]
            capped = run.stages[f"forecast_{name}", code]
            pd.testing.assert_series_equal(
                cap(raw * _scalar(spec)), capped, check_names=False, rtol=1e-12
            )


@pytest.mark.parametrize("case", CASES)
def test_afts3_stages_frames(case):
    frames = afts3_stages(case)
    assert set(frames) == set(expected_stages(_meta(case)["rules"]))
    for frame in frames.values():
        assert list(frame.columns) == _instruments(case)
        assert frame.notna().any().all()


@pytest.mark.parametrize("case", CASES)
def test_pst_view_keeps_the_engines_average_position(case):
    # moved onto pysystemtrade's vol, the engine's average position is unchanged
    # where the two vols agree: on AFTS3's own vol it gives back prepare_inputs'
    for code in _instruments(case):
        item = _afts3_run(case).inputs[code]
        view = _pst_view(case, code)
        vol_free = view.average_position * view.vol.daily_price_terms()
        back = align_to_index(vol_free, item.adjusted.index) / (
            item.vol.daily_price_terms()
        )
        pd.testing.assert_series_equal(
            back, item.average_position, check_names=False, rtol=1e-12
        )


# ------------------------------------------------------------------- guards

Rule = Tolerance | tuple[Tolerance, ...] | NanRule | str


def _cited(rule: Rule) -> list[str]:
    if isinstance(rule, tuple):
        return [t.pst_id for t in rule]
    if isinstance(rule, Tolerance | NanRule):
        return [rule.pst_id]
    return [rule]


def uncited(rules: Mapping[tuple[str, str], Rule], text: str) -> list[str]:
    """Rules whose ``PST-`` id is not a tolerated or kept entry of the parity log.

    ``rules`` maps a ``(case, check)`` key to tolerances, a ``NanRule`` or a ``PST-``
    id; ``text`` is the parity log.

    AFTS: new
    """
    entries = parity_entries(text)
    problems = []
    for key, rule in rules.items():
        for pst_id in _cited(rule):
            if not _PST_ID.fullmatch(str(pst_id)):
                problems.append(f"{key}: {pst_id!r} is not a PST-NNN id")
            elif pst_id not in entries:
                problems.append(f"{key}: {pst_id} is not an entry of the parity log")
            elif not entries[pst_id].get("Resolution", "").startswith(_CITABLE):
                problems.append(f"{key}: {pst_id} is not tolerated or kept")
    return problems


def all_checks() -> set[tuple[str, str]]:
    """Every ``(case, check)`` the parity tests run, end to end and isolated.

    AFTS: new
    """
    keys = {(case, stage) for case, stage, _ in ALL_END_TO_END}
    return keys | {(case, check) for case, check, _ in ISOLATED}


def test_every_tolerance_cites_a_parity_entry():
    text = PARITY_LOG.read_text()
    assert TOLERANCES and NAN_EQUALS_ZERO
    assert uncited(TOLERANCES, text) == []
    assert uncited(NAN_EQUALS_ZERO, text) == []


def test_every_skip_cites_a_parity_entry():
    assert SKIPPED
    assert uncited(SKIPPED, PARITY_LOG.read_text()) == []


def test_tolerance_guard_detects_unknown_id():
    text = PARITY_LOG.read_text()
    tolerance_key, skip_key = next(iter(TOLERANCES)), next(iter(SKIPPED))
    first, *rest = TOLERANCES[tolerance_key]
    unknown = {
        **TOLERANCES,
        tolerance_key: (replace(first, pst_id="PST-999"), *rest),
    }
    assert uncited(unknown, text) == [
        f"{tolerance_key}: PST-999 is not an entry of the parity log"
    ]
    assert uncited({**SKIPPED, skip_key: "PST-999"}, text) == [
        f"{skip_key}: PST-999 is not an entry of the parity log"
    ]
    nan_key = next(iter(NAN_EQUALS_ZERO))
    assert uncited({nan_key: NanRule("PST-999", {})}, text) == [
        f"{nan_key}: PST-999 is not an entry of the parity log"
    ]
    assert uncited({skip_key: "PST-5"}, text) == [
        f"{skip_key}: 'PST-5' is not a PST-NNN id"
    ]
    configured_away = {skip_key: "PST-001"}  # its resolution is "configured away"
    assert uncited(configured_away, text) == [
        f"{skip_key}: PST-001 is not tolerated or kept"
    ]


def test_tolerance_keys_name_checks():
    known = all_checks()
    for rules in (TOLERANCES, SKIPPED, NAN_EQUALS_ZERO):
        assert set(rules) <= known, sorted(set(rules) - known)
    assert not set(TOLERANCES) & set(SKIPPED)
    for key, tolerances in TOLERANCES.items():
        assert tolerances, key
        for tolerance in tolerances:
            assert tolerance.instrument in _instruments(key[0]), (key, tolerance)
            assert (tolerance.rtol, tolerance.atol) != DEFAULT, (key, tolerance)
            if tolerance.start is not None and tolerance.end is not None:
                assert tolerance.start <= tolerance.end, (key, tolerance)
        for code in _instruments(key[0]):  # raises if two tolerances overlap
            bounds_of(*key, code)(pd.bdate_range("1980-01-01", "2030-12-31"))
    for key, rule in NAN_EQUALS_ZERO.items():
        assert set(rule.counts) <= set(_instruments(key[0])), key
        assert all(count > 0 for count in rule.counts.values()), key


RANGE_SLACK_ROWS = 1
# a buffered position holds its value until the band is crossed, so the first date
# that differs sits a few rows after the start of its range. Each range has its own
# measured need, (case, check, index of the tolerance) -> rows (the instrument is the
# tolerance's own, SP500_micro); the others keep `RANGE_SLACK_ROWS`
BUFFERED_START_SLACK_ROWS: dict[tuple[str, str, int], int] = {
    ("p2-ch11", "buffered_position.chain_from_pst_price_vol", 0): 17,
    ("p2-ch11", "buffered_position.chain_from_pst_price_vol", 1): 3,
    ("p2-ch11", "buffered_position.from_pst_position_vol", 0): 10,
    ("p2-ch11", "buffered_position.from_pst_position_vol", 1): 2,
}

TOLERANCE_IDS = [
    (key, index)
    for key, tolerances in sorted(TOLERANCES.items())
    for index in range(len(tolerances))
]


@pytest.mark.parametrize(
    ("key", "index"),
    TOLERANCE_IDS,
    ids=[f"{'-'.join(k)}-{TOLERANCES[k][i].instrument}-{i}" for k, i in TOLERANCE_IDS],
)
def test_tolerance_is_not_wider_than_needed(key, index):
    # each tolerance's own worst date (its instrument, its range) uses more than
    # half of it
    tolerance = TOLERANCES[key][index]
    usage = dict(_comparison(*key, tolerance.instrument).usage_by_tolerance)
    used = usage.get(index, 0.0)
    assert 0.5 < used <= 1.0, f"{key} {tolerance}: worst date uses {used:.3g} of it"


def _failing_dates(case: str, check: str, code: str) -> pd.DatetimeIndex:
    """Dates where AFTS3 and pysystemtrade differ by more than ``DEFAULT`` allows."""
    actual, expected = _pair(case, check, code)
    dates = actual.index.intersection(expected.index)
    a = actual.reindex(dates).to_numpy(dtype=float)
    b = expected.reindex(dates).to_numpy(dtype=float)
    with np.errstate(invalid="ignore"):
        fails = np.abs(a - b) > DEFAULT[1] + DEFAULT[0] * np.abs(b)
    return dates[fails & ~np.isnan(a) & ~np.isnan(b)]


@pytest.mark.parametrize(
    ("key", "index"),
    TOLERANCE_IDS,
    ids=[f"{'-'.join(k)}-{TOLERANCES[k][i].instrument}-{i}" for k, i in TOLERANCE_IDS],
)
def test_tolerance_range_is_not_wider_than_needed(key, index):
    # a ranged tolerance's first and last dates that fail the default bound (on its
    # instrument and check, inside its range) sit at the ends of the range, within
    # `RANGE_SLACK_ROWS` row of the compared dates (a buffered position's start has
    # more): the worst-date test above cannot see a range that starts too early or
    # ends too late
    tolerance = TOLERANCES[key][index]
    ends = [tolerance.start, tolerance.end]
    if ends == [None, None]:
        return
    failing = _failing_dates(*key, tolerance.instrument)
    dates = _pair(*key, tolerance.instrument)[0].index
    if tolerance.start is not None:
        failing = failing[failing >= pd.Timestamp(tolerance.start)]
    if tolerance.end is not None:
        failing = failing[failing <= pd.Timestamp(tolerance.end)]
    assert len(failing), f"{key} {tolerance}: no date in the range fails the default"
    if tolerance.start is not None:
        gap = dates.searchsorted(failing[0]) - dates.searchsorted(
            pd.Timestamp(tolerance.start)
        )
        slack = BUFFERED_START_SLACK_ROWS.get((*key, index), RANGE_SLACK_ROWS)
        assert gap <= slack, (
            f"{key} {tolerance}: first failing date {failing[0].date()} is {gap} "
            "rows after the start of the range"
        )
    if tolerance.end is not None:
        gap = dates.searchsorted(
            pd.Timestamp(tolerance.end), side="right"
        ) - dates.searchsorted(failing[-1], side="right")
        assert gap <= RANGE_SLACK_ROWS, (
            f"{key} {tolerance}: last failing date {failing[-1].date()} is {gap} "
            "rows before the end of the range"
        )


def test_buffered_start_slack_names_existing_ranges_with_a_start():
    # a per-range slack that names no tolerance, or one without a start, is stale
    for case, check, index in BUFFERED_START_SLACK_ROWS:
        assert (case, check) in TOLERANCES, (case, check)
        assert TOLERANCES[case, check][index].start is not None, (case, check, index)
    assert all(rows > RANGE_SLACK_ROWS for rows in BUFFERED_START_SLACK_ROWS.values())


@pytest.mark.parametrize("key", sorted(SKIPPED), ids="-".join)
def test_skipped_check_still_differs(key):
    # a skip that the default tolerance would pass is stale
    case, check = key
    pairs = (_pair(case, check, code) for code in _instruments(case))
    usage = max(compare(a, b).usage for a, b in pairs)
    assert usage > 1.0, f"{key} is equal within the default tolerance; remove the skip"
