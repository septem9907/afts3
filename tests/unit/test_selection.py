import numpy as np
import pandas as pd
import pytest

from afts3.instruments import Instrument
from afts3.portfolio.selection import (
    MIN_CAPITAL_FAIL_SR,
    SelectionStep,
    choose_next_instrument,
    minimum_capital_ok,
    portfolio_sharpe,
    risk_adjusted_cost,
    select_first_instrument,
    selection_universe,
    static_selection,
)


def _inst(code, multiplier=1.0, price=100.0, std=0.1, sr_cost=0.002, rolls=4.0):
    return Instrument(
        instrument_code=code,
        multiplier=multiplier,
        snapshot_price=price,
        snapshot_fx=1.0,
        snapshot_ann_std=std,
        sr_cost=sr_cost,
        rolls_per_year=rolls,
    )


def _eye(names):
    return pd.DataFrame(np.eye(len(names)), index=names, columns=names)


KW = dict(pre_cost_sr=0.4, position_turnover=5, capital=1e12, risk_target=0.2)


def test_risk_adjusted_cost():
    got = risk_adjusted_cost(_inst("A", sr_cost=0.002, rolls=4), position_turnover=5)
    assert got == pytest.approx(0.018)


def test_minimum_capital_ok_boundary():
    i = _inst("A", multiplier=5, price=4000, std=0.16)
    assert not minimum_capital_ok(
        i, capital=100_000, risk_target=0.2, idm=2.5, weight=0.2
    )
    assert minimum_capital_ok(i, capital=200_000, risk_target=0.2, idm=2.5, weight=0.2)


def test_portfolio_sharpe_uses_standard_deviation():  # BUG-012
    a, b = _inst("A"), _inst("B")
    sr = portfolio_sharpe(["A", "B"], [a, b], _eye(["A", "B"]), **KW)
    assert sr == pytest.approx(0.382 / 0.5**0.5)


def test_sentinel_when_minimum_capital_fails():
    a = _inst("A")
    kw = dict(KW, capital=1.0)
    assert portfolio_sharpe(["A"], [a], _eye(["A"]), **kw) == MIN_CAPITAL_FAIL_SR


def test_ties_pick_first_in_catalogue_order():  # BUG-013
    u = [_inst(c) for c in "ABC"]
    assert choose_next_instrument(["A"], u, _eye(list("ABC")), **KW) == "B"
    first = select_first_instrument(
        u,
        approx_number_of_instruments=5,
        approx_idm=2.5,
        capital=1e12,
        risk_target=0.2,
        position_turnover=5,
    )
    assert first == "A"


def test_selection_universe_excludes_incomplete_rows():
    a, b, c = _inst("A"), _inst("B", sr_cost=None), _inst("C")
    kept, excluded = selection_universe([a, b, c], _eye(["A", "B"]))
    assert [i.instrument_code for i in kept] == ["A"]
    assert excluded == ["B", "C"]


def test_static_selection_stops_after_rule_breaks():
    u = [_inst("A"), _inst("B"), _inst("C", sr_cost=0.05), _inst("D")]
    corr = _eye(list("ABCD"))
    steps = static_selection(
        u,
        corr,
        capital=1e12,
        risk_target=0.2,
        approx_number_of_instruments=5,
        approx_idm=2.5,
        position_turnover=5,
        pre_cost_sr=0.4,
    )
    assert isinstance(steps[0], SelectionStep)
    assert steps[0].selected == ("A",)
    assert "C" in steps[-1].selected
    srs = [s.sr for s in steps]
    assert srs[:-1] == sorted(srs[:-1]) and len(set(srs[:-1])) == len(srs[:-1])
    assert srs[-1] <= 0.9 * max(srs)


def _sel_kw(**over):
    kw = dict(
        capital=1e12,
        risk_target=0.2,
        approx_number_of_instruments=5,
        approx_idm=2.5,
        position_turnover=5,
        pre_cost_sr=0.4,
    )
    kw.update(over)
    return kw


def test_first_instrument_clear_error_when_capital_too_small():  # BUG-015
    u = [_inst("A", multiplier=5, price=4000, std=0.16)]
    with pytest.raises(ValueError, match=r"50,000.*128,000"):
        select_first_instrument(
            u,
            approx_number_of_instruments=5,
            approx_idm=2.5,
            capital=50_000,
            risk_target=0.2,
            position_turnover=5,
        )


def test_selection_stops_when_every_instrument_chosen():  # BUG-015
    u = [_inst("A"), _inst("B")]
    steps = static_selection(u, _eye(["A", "B"]), stop_fraction=0.0, **_sel_kw())
    assert steps[-1].selected == ("A", "B")
    assert len(steps) == 2


def test_choose_next_instrument_raises_when_none_left():
    u = [_inst("A")]
    with pytest.raises(ValueError, match="already selected"):
        choose_next_instrument(["A"], u, _eye(["A"]), **KW)


def test_missing_fields_raise_value_error():
    with pytest.raises(ValueError, match="sr_cost"):
        risk_adjusted_cost(_inst("A", sr_cost=None), 5)
    bad = Instrument(instrument_code="X")
    with pytest.raises(ValueError, match="multiplier"):
        minimum_capital_ok(bad, 1e9, 0.2, 2.5, 0.2)
