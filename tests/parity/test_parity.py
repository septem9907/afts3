"""AFTS3 against pysystemtrade, stage by stage (spec S§5.4, FR-I06).

The fixtures ``tests/fixtures/parity/<case>/<instrument>/<stage>.parquet`` hold
pysystemtrade's stage outputs for the parity cases, run on AFTS3's exported data
(``tools/make_pst_parity.py``). Two layers compare AFTS3 with them:

- **End to end** (``test_parity[case-stage-instrument]``): each stage recomputed with
  AFTS3's public API on AFTS3's own ``ParquetRepository`` (``afts3_stages``), in the
  fixture's units, compared on the dates both have.
- **Stage-isolated** (``test_stage_isolated[case-check-instrument]``): AFTS3's own
  stage function fed pysystemtrade's upstream output (a check named
  ``<stage>.from_<inputs>``), so that a formula difference shows even where the
  upstream stages already differ.

A pair of values passes when ``|afts3 - pysystemtrade| <= atol + rtol *
|pysystemtrade|`` with ``DEFAULT`` (1e-9, 1e-9) unless ``tolerances.TOLERANCES`` names
a wider bound; ``SKIPPED`` stages are not compared; a date where exactly one side is
NaN fails unless ``NAN_EQUALS_ZERO`` lets an exact 0 on the other side stand for it.
Every tolerance, skip and NaN rule cites a ``PST-`` entry of ``docs/parity-log.md``
(guarded below); every tolerance is used at least halfway by its worst date and covers
only instruments that differ beyond ``DEFAULT``.
"""

from __future__ import annotations

import functools
import json
import re
from collections.abc import Mapping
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
from afts3.forecasts.rules.carry import smoothed_carry
from afts3.forecasts.rules.trend import ewmac
from afts3.forecasts.scaling import CARRY_SCALAR, EWMAC_SCALARS, cap, get_fdm
from afts3.integrations.pysystemtrade import PINNED_COMMIT
from afts3.integrations.pysystemtrade.pst_config import pst_system_config
from afts3.risk.sizing import average_position
from afts3.risk.volatility import VolEstimate, blended_vol
from afts3.timeseries import align_to_index
from afts3.trading.costs import historic_costs
from tests.parity.tolerances import (
    DEFAULT,
    NAN_EQUALS_ZERO,
    SKIPPED,
    TOLERANCES,
    Tolerance,
)
from tests.traceability.test_parity_log import PARITY_LOG, parity_entries

pytestmark = pytest.mark.parity

CASES = tuple(PARITY_CASES)
PNL_COLUMNS = {"pnl": "net", "pnl_gross": "gross", "pnl_costs": "costs"}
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
    """AFTS3's inputs for ``code`` with pysystemtrade's daily price and vol.

    The vol is a price-difference, daily ``VolEstimate`` (pysystemtrade's units); the
    average position is AFTS3's ``average_position`` on it, on the business-day index.
    """
    config, item = _config(case), _afts3_run(case).inputs[code]
    price = pst_daily_price(item.adjusted)
    pst_vol = pst_stage(case, code, "vol")
    if not price.index.equals(pst_vol.index):
        raise ValueError(
            f"{case} {code}: the rebuilt daily price is not on vol's dates"
        )
    vol = VolEstimate(pst_vol, price, use_perc_returns=False, annualised=False)
    fx = align_to_index(item.fx, price.index)
    weight = config.instruments[code].weight
    average = average_position(
        config.capital, config.risk_target, config.idm, weight, fx, item.multiplier, vol
    )
    return replace(
        item, adjusted=price, current=price, fx=fx, vol=vol, average_position=average
    )


def _isolated_vol(case: str, code: str) -> pd.Series:
    price = _pst_view(case, code).adjusted
    # AFTS3's estimator in pysystemtrade's units: price differences, daily
    kwargs = _config(case).vol.model_dump() | {"use_perc_returns": False}
    vol = blended_vol(price, price, **(kwargs | {"annualise": False}))
    return vol.values  # noqa: PD011 (a VolEstimate, not a pandas ``.values``)


def _isolated_raw(case: str, code: str, name: str) -> pd.Series:
    view = _pst_view(case, code)
    rule_inputs = RuleInputs(view.adjusted, view.current, view.vol, view.carry)
    return _raw_forecast(_spec(case, name), rule_inputs)


def _isolated_capped(case: str, code: str, name: str) -> pd.Series:
    raw = pst_stage(case, code, f"forecast_raw_{name}")
    return cap(raw * _scalar(_spec(case, name)))


def _isolated_combined(case: str, code: str) -> pd.Series:
    config = _config(case)
    forecasts = [pst_stage(case, code, f"forecast_{n}") for _, n in _variations(case)]
    weights = None
    if config.rules[0].weight is not None:
        weights = [float(r.weight) for r in config.rules]  # type: ignore[arg-type]
    fdm = (
        get_fdm(len(config.rules), config.fdm_table)
        if config.fdm == "auto"
        else float(config.fdm)
    )
    return combine_forecasts(forecasts, weights, fdm)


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
    price = _pst_view(case, code).adjusted
    deflator = VolEstimate(pst_cost_deflator(price), price, False, False)
    return _costs(case, code, deflator)


def _isolated_net(case: str, code: str) -> pd.Series:
    # AFTS3 books a return only on a date with a price; pysystemtrade also trades on
    # business days without one and books the cost there (PST-007), which the
    # costs checks compare
    item = _afts3_run(case).inputs[code]
    view = replace(
        _pst_view(case, code), adjusted=item.adjusted, current=item.current, fx=item.fx
    )
    held = {code: pst_stage(case, code, "buffered_position")}
    returns = compute_returns(_config(case), {code: view}, held)[code]
    return 100.0 * returns.reindex(item.adjusted.index)


def isolated_checks(case: str) -> list[str]:
    """Names ``<stage>.from_<inputs>`` of the stage-isolated checks of a case.

    ``pst_price`` is pysystemtrade's daily price (``pst_daily_price``), ``pst_vol`` its
    vol stage; the other inputs are the pysystemtrade stages named. AFTS3's own data
    supplies what pysystemtrade has no stage for (carry table, FX, multiplier, cost).

    AFTS: new
    """
    checks = ["vol.from_pst_price"]
    for spec, name in _variations(case):
        source = "from_pst_price_vol" if spec.rule == "ewmac" else "from_pst_vol"
        checks.append(f"forecast_raw_{name}.{source}")
    checks += [f"forecast_{name}.from_pst_raw" for _, name in _variations(case)]
    checks += ["combined_forecast.from_pst_forecasts", "position.from_pst_combined_vol"]
    if _config(case).position_management.method == "buffering":
        checks.append("buffered_position.from_pst_position_vol")
    checks += [
        "pnl_gross.from_pst_buffered",
        "pnl_costs.from_pst_buffered_vol",
        "pnl_costs.from_pst_buffered_pst_deflator",
        "pnl.from_pst_buffered_vol",
    ]
    return checks


def isolated_pair(case: str, check: str, code: str) -> tuple[pd.Series, pd.Series]:
    """(AFTS3, pysystemtrade) series of a stage-isolated check.

    AFTS: new
    """
    stage, source = check.split(".")
    expected = pst_stage(case, code, stage)
    if stage == "vol":
        return _isolated_vol(case, code), expected
    if stage.startswith("forecast_raw_"):
        return _isolated_raw(case, code, stage.removeprefix("forecast_raw_")), expected
    if stage.startswith("forecast_"):
        return _isolated_capped(case, code, stage.removeprefix("forecast_")), expected
    computed = {
        "combined_forecast": _isolated_combined,
        "position": _isolated_position,
        "buffered_position": _isolated_buffered,
        "pnl_gross": _isolated_gross,
        "pnl": _isolated_net,
    }
    if stage == "pnl_costs":
        if source == "from_pst_buffered_pst_deflator":
            return _isolated_costs_pst_deflator(case, code), expected
        return _isolated_costs(case, code), expected
    return computed[stage](case, code), expected


def end_to_end_pair(case: str, stage: str, code: str) -> tuple[pd.Series, pd.Series]:
    """(AFTS3, pysystemtrade) series of an end-to-end stage.

    AFTS: new
    """
    return _afts3_run(case).stages[stage, code], pst_stage(case, code, stage)


# ---------------------------------------------------------------- comparison


@dataclass(frozen=True)
class Comparison:
    """How two series compare on the dates both have.

    ``common`` counts dates in both indexes; ``compared`` those where both values
    are not NaN; ``nan_as_zero`` dates where one side is NaN and the other exactly 0;
    ``nan_mismatch`` the other dates where exactly one side is NaN (``nan_as_zero``
    dates count here too unless the rule allows them). ``usage`` is the largest
    ``|a - b| / (atol + rtol * |b|)`` over the compared dates (above 1 fails), at
    ``worst``; ``max_abs`` the largest absolute difference.
    """

    rows: int
    common: int
    compared: int
    nan_as_zero: int
    nan_mismatch: int
    first_mismatch: str | None
    max_abs: float
    usage: float
    worst: str | None


def compare(
    actual: pd.Series,
    expected: pd.Series,
    rtol: float,
    atol: float,
    nan_equals_zero: bool = False,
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
    allowed = zero if nan_equals_zero else np.zeros_like(zero)
    mismatch = one_sided & ~allowed
    both = ~a_nan & ~b_nan
    diff = np.abs(a[both] - b[both])
    bound = atol + rtol * np.abs(b[both])
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(diff == 0, 0.0, diff / bound)
    worst = int(np.argmax(ratio)) if ratio.size else None
    return Comparison(
        rows=len(expected),
        common=len(dates),
        compared=int(both.sum()),
        nan_as_zero=int(zero.sum()),
        nan_mismatch=int(mismatch.sum()),
        first_mismatch=str(dates[mismatch][0].date()) if mismatch.any() else None,
        max_abs=float(diff.max()) if diff.size else 0.0,
        usage=float(ratio.max()) if ratio.size else 0.0,
        worst=None if worst is None else str(dates[both][worst].date()),
    )


def _applies(case: str, check: str, code: str) -> Tolerance | None:
    """The tolerance of a check for one instrument, or None for ``DEFAULT``."""
    tolerance = TOLERANCES.get((case, check))
    if tolerance is None or (
        tolerance.instruments and code not in tolerance.instruments
    ):
        return None
    return tolerance


def _tolerance(case: str, check: str, code: str) -> tuple[float, float]:
    tolerance = _applies(case, check, code)
    return DEFAULT if tolerance is None else (tolerance.rtol, tolerance.atol)


@functools.cache
def _comparison(case: str, check: str, code: str) -> Comparison:
    actual, expected = _pair(case, check, code)
    rtol, atol = _tolerance(case, check, code)
    return compare(actual, expected, rtol, atol, (case, check) in NAN_EQUALS_ZERO)


def _assert_parity(case: str, check: str, code: str) -> None:
    result = _comparison(case, check, code)
    rtol, atol = _tolerance(case, check, code)
    tolerance = _applies(case, check, code)
    cited = "none" if tolerance is None else tolerance.pst_id
    where = f"{case} {check} {code} (rtol {rtol:g}, atol {atol:g}, entry {cited})"
    # not vacuous: most of pysystemtrade's rows are compared
    assert result.common >= 0.9 * result.rows, f"{where}: {result}"
    assert result.compared >= 0.9 * result.common, f"{where}: {result}"
    assert result.nan_mismatch == 0, (
        f"{where}: {result.nan_mismatch} dates with NaN on one side only, first "
        f"{result.first_mismatch}"
    )
    assert result.usage <= 1.0, (
        f"{where}: largest difference {result.max_abs:.6g} on {result.worst} is "
        f"{result.usage:.4g} times the tolerance"
    )


# --------------------------------------------------------------------- tests

END_TO_END = [
    (case, stage, code)
    for case in CASES
    for code in _instruments(case)
    for stage in expected_stages(_meta(case)["rules"])
]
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
    if (case, stage) in SKIPPED:
        pytest.skip(f"{SKIPPED[case, stage]}: compared stage-isolated instead")
    _assert_parity(case, stage, code)


@pytest.mark.parametrize(
    ("case", "check", "code"), ISOLATED, ids=[_id(p) for p in ISOLATED]
)
def test_stage_isolated(case, check, code):
    if (case, check) in SKIPPED:
        pytest.skip(SKIPPED[case, check])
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


# ------------------------------------------------------------------- guards


def uncited(rules: Mapping[tuple[str, str], Tolerance | str], text: str) -> list[str]:
    """Rules whose ``PST-`` id is not a tolerated or kept entry of the parity log.

    ``rules`` maps a ``(case, check)`` key to a ``Tolerance`` or a ``PST-`` id;
    ``text`` is the parity log.

    AFTS: new
    """
    entries = parity_entries(text)
    problems = []
    for key, rule in rules.items():
        pst_id = rule.pst_id if isinstance(rule, Tolerance) else rule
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
    keys = {(case, stage) for case, stage, _ in END_TO_END}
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
    unknown = {**TOLERANCES, tolerance_key: Tolerance(1.0, 1.0, "PST-999")}
    assert uncited(unknown, text) == [
        f"{tolerance_key}: PST-999 is not an entry of the parity log"
    ]
    assert uncited({**SKIPPED, skip_key: "PST-999"}, text) == [
        f"{skip_key}: PST-999 is not an entry of the parity log"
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
    for key, tolerance in TOLERANCES.items():
        assert (tolerance.rtol, tolerance.atol) != DEFAULT, key
        assert tolerance.rtol >= DEFAULT[0] or tolerance.atol >= DEFAULT[1], key
        assert set(tolerance.instruments) <= set(_instruments(key[0])), key


@pytest.mark.parametrize("key", sorted(TOLERANCES), ids="-".join)
def test_tolerance_is_not_wider_than_needed(key):
    # the worst date of the check (over the instruments it covers) uses at least
    # half of it
    case, check = key
    codes = TOLERANCES[key].instruments or _instruments(case)
    usage = max(_comparison(case, check, code).usage for code in codes)
    assert 0.5 < usage <= 1.0, f"{key}: worst date uses {usage:.3g} of the tolerance"


def _pair(case: str, check: str, code: str) -> tuple[pd.Series, pd.Series]:
    if "." in check:
        return isolated_pair(case, check, code)
    return end_to_end_pair(case, check, code)


@pytest.mark.parametrize("key", sorted(TOLERANCES), ids="-".join)
def test_tolerance_covers_only_instruments_that_need_it(key):
    # an instrument equal within the default tolerance must keep it: list the others
    # in Tolerance.instruments
    case, check = key
    codes = TOLERANCES[key].instruments or _instruments(case)
    equal = [c for c in codes if compare(*_pair(case, check, c), *DEFAULT).usage <= 1]
    assert equal == [], f"{key} need not cover {equal}"


@pytest.mark.parametrize("key", sorted(NAN_EQUALS_ZERO), ids="-".join)
def test_nan_equals_zero_rule_is_used(key):
    case, check = key
    used = sum(_comparison(case, check, c).nan_as_zero for c in _instruments(case))
    assert used > 0, f"{key}: no date has NaN against 0; remove the rule"


@pytest.mark.parametrize("key", sorted(SKIPPED), ids="-".join)
def test_skipped_check_still_differs(key):
    # a skip that the default tolerance would pass is stale
    case, check = key
    pairs = (_pair(case, check, code) for code in _instruments(case))
    usage = max(compare(a, b, *DEFAULT).usage for a, b in pairs)
    assert usage > 1.0, f"{key} is equal within the default tolerance; remove the skip"
