# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.19.6
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %%
import sys

sys.path.insert(0, "..")

# %%
import _checks
import _helpers

_helpers.setup_plotting()

# %% [markdown]
# # 10.2 Two systems, one strategy: solutions
#
# Worked answers to the exercises in `10_2_two_systems_one_strategy`. Try them yourself first!

# %%
import json
import tempfile
from dataclasses import replace
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import display

import afts3
from afts3.analytics.returns import perc_returns
from afts3.backtest.engine import (
    build_universe,
    compute_forecasts,
    compute_positions,
    compute_returns,
    manage_positions,
    prepare_inputs,
    run_backtest,
)
from afts3.config.models import StrategyConfig
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.combine import combine_forecasts
from afts3.forecasts.rules.carry import annualised_carry, smoothed_carry
from afts3.forecasts.rules.trend import ewmac
from afts3.forecasts.scaling import CARRY_SCALAR, EWMAC_SCALARS, cap, get_fdm
from afts3.integrations.pysystemtrade.export import export_csv
from afts3.integrations.pysystemtrade.pst_config import pst_system_config
from afts3.risk.sizing import average_position
from afts3.risk.volatility import VolEstimate, blended_vol
from afts3.timeseries import align_to_index
from afts3.trading.costs import historic_costs

REPO_ROOT = Path(afts3.__file__).resolve().parents[2]
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "parity"
PARITY_LOG = REPO_ROOT / "docs" / "parity-log.md"
CASES = ("p1-ewmac", "p2-ch11")
HAVE = all((FIXTURES / case / "meta.json").exists() for case in CASES)
if not HAVE:
    print("the parity fixtures were not found in this checkout; every comparison below is skipped")

repo = ParquetRepository()
DEFAULT_RTOL, DEFAULT_ATOL = 1e-9, 1e-9  # the parity tests' default bound (tests/parity/tolerances.py)


def read_meta(case: str) -> dict:
    """The `meta.json` of a parity case: method and units of every stage, and both configs."""
    return json.loads((FIXTURES / case / "meta.json").read_text())


def pst_frame(case: str, code: str, stage: str) -> pd.DataFrame:
    """pysystemtrade's output of one stage for one instrument, read as a table of floats."""
    frame = pd.read_parquet(FIXTURES / case / code / f"{stage}.parquet").set_index("date")
    frame.index = pd.DatetimeIndex(frame.index).as_unit("ns")
    frame.index.name = None
    return frame.astype(float)


def pst(case: str, code: str, stage: str) -> pd.Series:
    """pysystemtrade's stage output as a series (the `pnl` stage has columns: use `pst_frame`)."""
    return pst_frame(case, code, stage)["value"]


def compare(a: pd.Series, b: pd.Series, rtol: float = DEFAULT_RTOL, atol: float = DEFAULT_ATOL) -> dict:
    """How AFTS3's series `a` compares with pysystemtrade's `b` on the dates both have.

    A pair of values passes when |a - b| <= atol + rtol * |b| (the rule of the parity tests).
    """
    dates = a.index.intersection(b.index)
    a, b = a.reindex(dates), b.reindex(dates)
    both = a.notna() & b.notna()
    diff = (a - b).abs()[both]
    rel = (diff / b.abs()[both]).replace([np.inf], np.nan)
    one_sided = a.isna() ^ b.isna()
    zero_against_nan = one_sided & (a.fillna(0.0) == 0.0) & (b.fillna(0.0) == 0.0)
    outside = diff > atol + rtol * b.abs()[both]
    return {
        "dates in both": len(dates),
        "compared": int(both.sum()),
        "outside the bound": int(outside.sum()),
        "NaN on one side": int(one_sided.sum()),
        "of which 0 against NaN": int(zero_against_nan.sum()),
        "largest absolute": float(diff.max()),
        "largest relative": float(rel.max()),
        "median relative": float(rel.median()),
        "worst date": rel.idxmax().date() if rel.notna().any() else None,
    }

# %%
RUNS = {}


class Run:
    """AFTS3's stages for one parity case, recomputed with the engine's public stage functions."""


def run_afts3(case: str) -> Run:
    run = Run()
    run.config = StrategyConfig.model_validate(read_meta(case)["config"]["afts3"])
    run.inputs = prepare_inputs(run.config, repo)
    universe = build_universe(run.config, run.inputs)
    run.forecasts = compute_forecasts(run.config, run.inputs, universe)
    run.positions = compute_positions(run.config, run.inputs, run.forecasts)
    run.held = manage_positions(run.config, run.inputs, run.positions)
    run.returns = compute_returns(run.config, run.inputs, run.held)
    return run


if HAVE:
    RUNS = {case: run_afts3(case) for case in CASES}

# %%
def vol_variant(adjusted, current, *, perc=True, longrun="rolling", bday="off", weight=0.3):
    """Blended daily vol in price points, with each of the three choices switchable.

    perc: percentage returns (AFTS3) or price differences (pysystemtrade);
    longrun: "rolling" mean of 2560 values (AFTS3) or "ewma" of span 2560 (pysystemtrade);
    bday: "off" (AFTS3's own dates), "filled" (a business-day index with the price forward-filled over a
        day without a price, as pysystemtrade's P&L uses it) or "nan" (the business-day index with a NaN
        price on such a day, as pysystemtrade's vol uses it);
    weight: the weight of the long-run part (0.3 in both systems).
    """
    if bday != "off":
        adjusted, current = adjusted.resample("1B").last(), current.resample("1B").last()
        if bday == "filled":
            adjusted, current = adjusted.ffill(), current.ffill()
    returns = adjusted.diff()
    if perc:
        returns = returns / current.shift(1)
    fast = returns.ewm(span=32).std()
    if longrun == "rolling":
        slow = fast.rolling(2560, min_periods=1).mean()
    else:
        slow = fast.ewm(span=2560).mean()
    blended = weight * slow + (1 - weight) * fast
    return blended * current if perc else blended

# %%
def pst_daily_price(adjusted: pd.Series) -> pd.Series:
    """pysystemtrade's daily price of an exported adjusted price: `resample("1B").last()` (PST-007)."""
    return adjusted.resample("1B").last()


def pst_view(case: str, code: str, vol: pd.Series | None = None):
    """AFTS3's inputs for `code` with pysystemtrade's daily price and (by default) its vol.

    The vol is a daily price-point `VolEstimate`; the average position is AFTS3's
    `average_position` on it, on the business-day index. Pass `vol` to use another series.
    """
    run, item = RUNS[case], RUNS[case].inputs[code]
    price = pst_daily_price(item.adjusted)
    vol_series = pst(case, code, "vol") if vol is None else vol
    estimate = VolEstimate(vol_series, price, use_perc_returns=False, annualised=False)
    fx = align_to_index(item.fx, price.index)
    weight = run.config.instruments[code].weight
    average = average_position(run.config.capital, run.config.risk_target, run.config.idm, weight, fx, item.multiplier, estimate)
    return replace(item, adjusted=price, current=price, fx=fx, vol=estimate, average_position=average)


def rule_scalar(variation: str) -> float:
    """The forecast scalar of a pysystemtrade variation name such as `ewmac16_64` or `carry5`."""
    if variation.startswith("ewmac"):
        return float(EWMAC_SCALARS[int(variation.removeprefix("ewmac").split("_")[0])])
    return float(CARRY_SCALAR)

# %%
def isolated_position(case: str, code: str, forecast: pd.Series | None = None, vol: pd.Series | None = None) -> pd.Series:
    """AFTS3's `compute_positions` on pysystemtrade's combined forecast and vol (or the ones given)."""
    combined = pst(case, code, "combined_forecast") if forecast is None else forecast
    view = pst_view(case, code, vol)
    return compute_positions(RUNS[case].config, {code: view}, {code: combined})[code]

# %%
def plant_pairs(seed: int = 2026):
    """Three planted (label, A, B) pairs, in an order and with parameters drawn from the seed."""
    rng = np.random.default_rng(seed)
    kinds = [str(k) for k in rng.permutation(["blend", "renorm", "units"])]
    blend = float(rng.choice([0.45, 0.55, 0.65]))
    early = float(rng.choice([0.4, 0.6, 0.7]))
    units = float(rng.choice([4.0, 16.0]))
    position = pst("p2-ch11", "SP500_micro", "position")
    switch = pst("p2-ch11", "GAS_US", "position").first_valid_index()
    gas = RUNS["p2-ch11"].inputs["GAS_US"]
    made = {
        "blend": (
            "vol, GAS_US, p2-ch11",
            pst("p2-ch11", "GAS_US", "vol"),
            vol_variant(gas.adjusted, gas.current, perc=False, longrun="ewma", bday="nan", weight=blend),
        ),
        "renorm": ("position, SP500_micro, p2-ch11", position, position.where(position.index >= switch, position * early)),
        "units": ("position, GAS_US, p2-ch11", pst("p2-ch11", "GAS_US", "position"), pst("p2-ch11", "GAS_US", "position") * units),
    }
    return [made[kind] for kind in kinds], {"kinds": kinds, "blend": blend, "early": early, "units": units}


if HAVE:
    PAIRS, _planted = plant_pairs()

# %% [markdown]
# ### Exercise 1: classify a planted difference
#
# Three pairs of series are built below. In each pair, **A is pysystemtrade's fixture** and **B is what an AFTS3 build produced**. They are planted for the exercise, all three on `p2-ch11`'s case (so both sides ran with that case's capital and risk target: a difference in those is not what you are looking for). The way each B was made is not stated, and the pairs are listed in an order you cannot read it from. For each pair, find out what kind of difference it is with the three questions of the intuition section, and answer with one of the log's classes: `"convention"`, `"design difference"`, `"bug in AFTS3"` or `"bug in pysystemtrade"`.
#
# Some tools you have built: `vol_variant` (take `weight` as its switch for the long-run weight), `compare`, `pst` and `pst_frame`, `RUNS` for AFTS3's configs and inputs, and the fixtures' first position dates by instrument. For a position series, the yearly risk it implies at an average forecast (10) is $\text{position}\times 10/\text{forecast}\times M\,X\,\sigma\,16/K$, in the notation of the maths section, with the fixtures' combined forecast and vol.
#
# 1. Set `class_1`, `class_2` and `class_3` to the class of each pair.
# 2. Set `ratio_range_1`, `ratio_range_2` and `ratio_range_3` to the list `[smallest, largest]` of B / A over the dates on which both exist and A is not zero.
# 3. Exactly one pair is a volatility stage. Set `blend_weight` to the weight of the long-run part, a multiple of 0.05, for which `vol_variant(..., perc=False, longrun="ewma", bday="nan", weight=...)` reproduces that pair's B to rounding.

# %%
if HAVE:
    for k, (label, a, b) in enumerate(PAIRS, start=1):
        both = a.notna() & b.notna() & (a != 0)
        ratio = (b / a)[both]
        values = ratio.round(6).value_counts()
        changes = ratio.round(6).diff().abs().gt(1e-6)
        print(f"pair {k} ({label}): distinct ratio values {len(values)}; smallest and largest ratio {ratio.min():.6g}, {ratio.max():.6g}; switches at {[d.date() for d in ratio.index[changes.to_numpy()]][:3]}")
        if label.startswith("position"):
            code = label.split(", ")[1]
            item, cfg = RUNS["p2-ch11"].inputs[code], RUNS["p2-ch11"].config
            forecast, vol = pst("p2-ch11", code, "combined_forecast"), pst("p2-ch11", code, "vol")
            fx = align_to_index(item.fx, vol.index)
            for name, series in (("A", a), ("B", b)):
                average = (series / (forecast / 10)).where(forecast.abs() > 1e-9)
                risk = average * item.multiplier * fx * vol * 16 / cfg.capital
                print(f"   {name}: implied yearly risk at forecast 10, median {risk.median():.4g} (risk target {cfg.risk_target}, IDM {cfg.idm}, weight {cfg.instruments[code].weight})")
    print("GAS_US's first position in p2-ch11:", pst("p2-ch11", "GAS_US", "position").first_valid_index().date())

# %% [markdown]
# **Reading the diagnostics.** The vol pair's ratio takes a different value on nearly every date, and a blend weight reproduces B exactly (searched in the answer cell): a different choice of the same parameter, a **convention**. The position pair whose ratio takes two values, switching on the date of GAS_US's first position, is tied to a structure of the data (an instrument that starts later) that runs through the weighting, so no local change reproduces it: a **design difference**, the pattern of PST-014. The position pair whose ratio is one value on every date implies a yearly risk that is a multiple of A's, which matches the configured risk target, IDM and weight; the case's capital and risk target are shared, so no setting explains it and it breaks the invariant the sizing formula states: a **bug in AFTS3** (A is the fixture, so it is not pysystemtrade's).

# %%
def _ratio_range(a, b):
    both = a.notna() & b.notna() & (a != 0)
    r = (b / a)[both]
    return [float(r.min()), float(r.max())]


def _classify(label, a, b):
    both = a.notna() & b.notna() & (a != 0)
    ratio = (b / a)[both].round(6)
    if label.startswith("vol"):
        return "convention"  # many ratio values; a blend weight reproduces it
    if ratio.nunique() == 1:
        return "bug in AFTS3"  # one value on every date: implied risk a multiple of the target
    return "design difference"  # two values, switching on a structure of the data


if HAVE:
    class_1, class_2, class_3 = (_classify(*pair) for pair in PAIRS)
    ratio_range_1, ratio_range_2, ratio_range_3 = (_ratio_range(a, b) for _, a, b in PAIRS)
    _vol_pair = next(pair for pair in PAIRS if pair[0].startswith("vol"))
    _gas = RUNS["p2-ch11"].inputs["GAS_US"]
    blend_weight = next(
        float(w)
        for w in np.arange(0.0, 1.0001, 0.05)
        if compare(vol_variant(_gas.adjusted, _gas.current, perc=False, longrun="ewma", bday="nan", weight=w), _vol_pair[2])["outside the bound"] == 0
    )
else:
    class_1 = class_2 = class_3 = ratio_range_1 = ratio_range_2 = ratio_range_3 = blend_weight = None

# %%
# hidden reference by another route: the planted parameters are the truth (class by construction, ratios from the series)
if HAVE:
    _expected_class = {"blend": "convention", "renorm": "design difference", "units": "bug in AFTS3"}
    _ratios = []
    for _label, _a, _b in PAIRS:
        _both = _a.notna() & _b.notna() & (_a != 0)
        _r = (_b / _a)[_both]
        _ratios.append([float(_r.min()), float(_r.max())])
    _answers = [class_1, class_2, class_3]
    for _k, _kind in enumerate(_planted["kinds"], start=1):
        _checks.check_true(
            None if _answers[_k - 1] is None else _answers[_k - 1] == _expected_class[_kind],
            f"class_{_k}",
            "ask the three questions of the intuition section in their order: a broken invariant, a local choice, or a structure tied to a date?",
        )
        _checks.check_close([ratio_range_1, ratio_range_2, ratio_range_3][_k - 1], _ratios[_k - 1], f"ratio_range_{_k}")
    _checks.check_close(blend_weight, _planted["blend"], "blend_weight")

# %% [markdown]
# ### Exercise 2: what a floored vol does to a position
#
# For SP500_micro in `p1-ewmac`, take pysystemtrade's `vol` as `ex_vol` (price points per day), its raw EWMAC forecast (before the scalar) as `ex_raw`, its position as `ex_pos` and the dates `EX_DATES`. A floor of `FLOOR` price points per day is applied: $\tilde\sigma_t=\max(\sigma_t, F)$.
#
# `sizing` holds what the position formula needs (capital, risk target, IDM, instrument weight, multiplier, and the FX rate on the vol's dates). First check, on the *unfloored* vol, that your formula reproduces `ex_pos` (yours to make, not graded, and expect a difference only on the last dates, PST-009); then:
#
# 1. Set `pos_sizing_only` to the position on `EX_DATES` when the floored vol is used **only in the position-sizing formula**, the forecast kept as it is (pysystemtrade's `combined_forecast`, `ex_forecast`).
# 2. Set `pos_both` to the position on `EX_DATES` when the floored vol is used **also in the trend rule**: the raw forecast is a price difference *divided by the vol*, so a floored vol changes it. Rebuild the forecast with the scalar of the rule (4.1, as in `p1-ewmac`'s config) and the cap of ±20, then size it with the floored vol.
# 3. Set `n_floor_binds` to the number of dates on which the floor is **above** the vol (over all dates where the vol exists).

# %%
FLOOR = 3.0  # price points per day: an input of the exercise
EX_DATES = pd.DatetimeIndex(["1983-01-17", "1985-12-10", "1991-01-03", "2000-01-04"])
if HAVE:
    ex_item = RUNS["p1-ewmac"].inputs["SP500_micro"]
    ex_vol = pst("p1-ewmac", "SP500_micro", "vol")
    ex_raw = pst("p1-ewmac", "SP500_micro", "forecast_raw_ewmac16_64")
    ex_forecast = pst("p1-ewmac", "SP500_micro", "combined_forecast")
    ex_pos = pst("p1-ewmac", "SP500_micro", "position")
    sizing = {
        "capital": RUNS["p1-ewmac"].config.capital,
        "risk_target": RUNS["p1-ewmac"].config.risk_target,
        "idm": RUNS["p1-ewmac"].config.idm,
        "weight": RUNS["p1-ewmac"].config.instruments["SP500_micro"].weight,
        "multiplier": ex_item.multiplier,
        "fx": align_to_index(ex_item.fx, ex_vol.index),
    }

# %%
if HAVE:
    def size(forecast, vol):
        return forecast / 10 * sizing["capital"] * sizing["risk_target"] * sizing["idm"] * sizing["weight"] / (sizing["multiplier"] * sizing["fx"] * vol * 16)

    print("formula on the unfloored vol against ex_pos, largest relative difference:", compare(size(ex_forecast, ex_vol), ex_pos)["largest relative"])
    floored_vol = np.maximum(ex_vol, FLOOR)
    pos_sizing_only = size(ex_forecast, floored_vol).loc[EX_DATES]
    rule_forecast = (ex_raw * 4.1 * ex_vol / floored_vol).clip(-20, 20)
    pos_both = size(rule_forecast, floored_vol).loc[EX_DATES]
    n_floor_binds = int((ex_vol.dropna() < FLOOR).sum())
    print(pd.DataFrame({"unfloored": ex_pos.loc[EX_DATES], "sizing only": pos_sizing_only, "rule and sizing": pos_both}).round(2))
    print("dates where the floor binds:", n_floor_binds)
else:
    pos_sizing_only = pos_both = n_floor_binds = None

# %%
# hidden reference by another route: scale the fixture's own position (position is proportional to forecast / vol), no sizing formula
if HAVE:
    _floored = pd.Series(np.maximum(ex_vol.to_numpy(), FLOOR), index=ex_vol.index)
    _vol_ratio = (ex_vol / _floored).loc[EX_DATES]
    _sizing_only = ex_pos.loc[EX_DATES] * _vol_ratio
    _rule_forecast = cap(ex_raw * rule_scalar("ewmac16_64") * ex_vol / _floored).loc[EX_DATES]
    _both = ex_pos.loc[EX_DATES] * (_rule_forecast / ex_forecast.loc[EX_DATES]) * _vol_ratio
    _checks.check_close(None if pos_sizing_only is None else np.asarray(pos_sizing_only, dtype=float), _sizing_only.to_numpy(), "pos_sizing_only")
    _checks.check_close(None if pos_both is None else np.asarray(pos_both, dtype=float), _both.to_numpy(), "pos_both")
    _checks.check_close(n_floor_binds, int((ex_vol.dropna() < FLOOR).sum()), "n_floor_binds")
    _checks.check_true(
        None
        if pos_sizing_only is None
        else bool(np.allclose(np.asarray(pos_sizing_only, dtype=float) / ex_pos.loc[EX_DATES].to_numpy(), _vol_ratio.to_numpy(), rtol=1e-9)),
        "floored positions scale with the inverse of the vol ratio",
        "with the forecast kept, the position is proportional to one over the vol it is sized with",
    )
