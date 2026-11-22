"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Static instrument selection (chapter 4).
"""  # noqa: E501

from dataclasses import dataclass

import numpy as np
import pandas as pd

from afts3.instruments import Instrument
from afts3.portfolio.correlation import diversification_multiplier
from afts3.portfolio.handcrafting import handcraft_weights
from afts3.risk.sizing import minimum_capital

MIN_CAPITAL_FAIL_SR: float = -999999999999.0

_REQUIRED = (
    "multiplier",
    "snapshot_price",
    "snapshot_fx",
    "snapshot_ann_std",
    "sr_cost",
    "rolls_per_year",
)


def selection_universe(
    instruments: list[Instrument], corr: pd.DataFrame
) -> tuple[list[Instrument], list[str]]:
    """Keep instruments with every needed field and a ``corr`` column.

    Input order is preserved; returns ``(kept, excluded_codes)``.

    AFTS: ch4 · original: chapter4_static_instrument_selection.__main__
    """
    columns = set(corr.columns)
    kept: list[Instrument] = []
    excluded: list[str] = []
    for ins in instruments:
        complete = all(getattr(ins, f) is not None for f in _REQUIRED)
        if complete and ins.instrument_code in columns:
            kept.append(ins)
        else:
            excluded.append(ins.instrument_code)
    return kept, excluded


def risk_adjusted_cost(instrument: Instrument, position_turnover: float) -> float:
    """Cost in Sharpe-ratio units: ``sr_cost * (rolls_per_year + turnover)``.

    AFTS: ch4 · original: chapter4_static_instrument_selection.risk_adjusted_cost_for_instrument
    """  # noqa: E501
    if instrument.sr_cost is None or instrument.rolls_per_year is None:
        raise ValueError(
            f"{instrument.instrument_code}: sr_cost and rolls_per_year are required"
        )
    return instrument.sr_cost * (instrument.rolls_per_year + position_turnover)


def _needed_capital(
    instrument: Instrument, risk_target: float, idm: float, weight: float
) -> float:
    fields = (
        instrument.multiplier,
        instrument.snapshot_price,
        instrument.snapshot_fx,
        instrument.snapshot_ann_std,
    )
    if any(f is None for f in fields):
        raise ValueError(
            f"{instrument.instrument_code}: multiplier, snapshot_price, "
            "snapshot_fx and snapshot_ann_std are required"
        )
    multiplier, price, fx, ann_std = fields
    return minimum_capital(
        multiplier,  # type: ignore[arg-type]
        price,  # type: ignore[arg-type]
        fx,  # type: ignore[arg-type]
        ann_std,  # type: ignore[arg-type]
        risk_target,
        idm=idm,
        weight=weight,
    )


def minimum_capital_ok(
    instrument: Instrument,
    capital: float,
    risk_target: float,
    idm: float,
    weight: float,
) -> bool:
    """Whether ``capital`` covers four contracts at the given IDM and weight.

    AFTS: ch4 · original: chapter4_static_instrument_selection.minimum_capital_okay_for_instrument
    """  # noqa: E501
    needed = _needed_capital(instrument, risk_target, idm, weight)
    return needed <= capital


def select_first_instrument(
    universe: list[Instrument],
    *,
    approx_number_of_instruments: int,
    approx_idm: float,
    capital: float,
    risk_target: float,
    position_turnover: float,
) -> str:
    """Cheapest risk-adjusted cost among instruments passing minimum capital.

    Ties go to the first instrument in ``universe`` order.

    AFTS: ch4 · original: chapter4_static_instrument_selection.select_first_static_instrument
    """  # noqa: E501
    weight = 1.0 / approx_number_of_instruments
    ok = [
        i
        for i in universe
        if minimum_capital_ok(i, capital, risk_target, approx_idm, weight)
    ]
    if not ok:
        smallest = min(
            (_needed_capital(i, risk_target, approx_idm, weight) for i in universe),
            default=None,
        )
        hint = (
            "the universe is empty"
            if smallest is None
            else f"the smallest capital that lets one instrument pass is "
            f"{smallest:,.0f}"
        )
        raise ValueError(
            f"no instrument passes the minimum capital test at capital "
            f"{capital:,.0f}: {hint}"
        )
    costs = [risk_adjusted_cost(i, position_turnover) for i in ok]
    return ok[int(np.argmin(costs))].instrument_code


def portfolio_weights(selected: list[str], corr: pd.DataFrame) -> pd.Series:
    """Handcrafted weights of the selected instruments (1.0 for a single one).

    AFTS: ch4 · original: chapter4_static_instrument_selection.calculate_portfolio_weights
    """  # noqa: E501
    if len(selected) == 1:
        return pd.Series([1.0], index=selected, dtype=float)
    return handcraft_weights(corr.loc[selected, selected])


def portfolio_sharpe(
    selected: list[str],
    universe: list[Instrument],
    corr: pd.DataFrame,
    *,
    pre_cost_sr: float,
    position_turnover: float,
    capital: float,
    risk_target: float,
) -> float:
    """Expected Sharpe ratio of the selected portfolio net of costs.

    Returns ``MIN_CAPITAL_FAIL_SR`` when any instrument fails the minimum
    capital test at the portfolio's IDM and weight.

    BUG-012: the original divided the mean by the variance ``w' corr w``; this
    port divides by its square root, the standard deviation.

    AFTS: ch4 · original: chapter4_static_instrument_selection.calculate_SR_for_selected_instruments
    """  # noqa: E501
    by_code = {i.instrument_code: i for i in universe}
    weights = portfolio_weights(selected, corr)
    idm = diversification_multiplier(weights, corr)
    for code in selected:
        if not minimum_capital_ok(
            by_code[code], capital, risk_target, idm, float(weights[code])
        ):
            return MIN_CAPITAL_FAIL_SR
    mean = sum(
        float(weights[code])
        * (pre_cost_sr - risk_adjusted_cost(by_code[code], position_turnover))
        for code in selected
    )
    w = weights.to_numpy(dtype=float)
    c = corr.loc[selected, selected].to_numpy(dtype=float)
    return float(mean / np.sqrt(w @ c @ w))


def choose_next_instrument(
    selected: list[str],
    universe: list[Instrument],
    corr: pd.DataFrame,
    *,
    pre_cost_sr: float,
    position_turnover: float,
    capital: float,
    risk_target: float,
) -> str:
    """Add the instrument giving the best portfolio Sharpe ratio.

    BUG-013: candidates keep ``universe`` order and ties go to the first, where
    the original iterated a ``set`` (hash-seed dependent order).

    AFTS: ch4 · original: chapter4_static_instrument_selection.choose_next_instrument
    """  # noqa: E501
    chosen = set(selected)
    candidates = [
        i.instrument_code for i in universe if i.instrument_code not in chosen
    ]
    if not candidates:
        raise ValueError("every instrument in the universe is already selected")
    srs = [
        portfolio_sharpe(
            [*selected, code],
            universe,
            corr,
            pre_cost_sr=pre_cost_sr,
            position_turnover=position_turnover,
            capital=capital,
            risk_target=risk_target,
        )
        for code in candidates
    ]
    return candidates[int(np.argmax(srs))]


@dataclass(frozen=True)
class SelectionStep:
    """One recorded state of the greedy selection.

    AFTS: ch4 · original: chapter4_static_instrument_selection.__main__
    """

    selected: tuple[str, ...]
    sr: float


def static_selection(
    universe: list[Instrument],
    corr: pd.DataFrame,
    *,
    capital: float,
    risk_target: float,
    approx_number_of_instruments: int,
    approx_idm: float,
    position_turnover: float,
    pre_cost_sr: float,
    stop_fraction: float = 0.9,
) -> list[SelectionStep]:
    """Greedy static selection, stopping once SR falls to ``stop_fraction`` of max.

    The step that breaks the rule is recorded last, as the original appends
    the candidate before testing it. Selection also stops, recording the final
    state, when every instrument has been chosen (BUG-015). Raises
    ``ValueError`` when no instrument passes the minimum capital test (BUG-015).

    AFTS: ch4 · original: chapter4_static_instrument_selection.__main__
    """
    kw = dict(
        pre_cost_sr=pre_cost_sr,
        position_turnover=position_turnover,
        capital=capital,
        risk_target=risk_target,
    )
    selected = [
        select_first_instrument(
            universe,
            approx_number_of_instruments=approx_number_of_instruments,
            approx_idm=approx_idm,
            capital=capital,
            risk_target=risk_target,
            position_turnover=position_turnover,
        )
    ]
    current = portfolio_sharpe(selected, universe, corr, **kw)
    best = current
    steps: list[SelectionStep] = []
    while current > best * stop_fraction:
        steps.append(SelectionStep(tuple(selected), current))
        if len(selected) >= len({i.instrument_code for i in universe}):
            return steps
        selected.append(choose_next_instrument(selected, universe, corr, **kw))
        current = portfolio_sharpe(selected, universe, corr, **kw)
        if current > best:
            best = current
    steps.append(SelectionStep(tuple(selected), current))
    return steps
