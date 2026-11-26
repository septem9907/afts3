import math

import numpy as np
import pandas as pd
import pytest

from afts3.backtest.synthetic import (
    synthetic_carry,
    synthetic_instrument,
    synthetic_prices,
)
from afts3.instruments import Instrument


def _s(values, start="2020-01-01", days=None):
    idx = (
        pd.DatetimeIndex(days)
        if days is not None
        else pd.date_range(start, periods=len(values))
    )
    return pd.Series(values, index=idx, dtype=float)


COMP = [("US10", -1.0), ("US5", 1.5)]


def _legs():
    return (
        {"US10": _s([100, 101, 102]), "US5": _s([80, 80.5, 81])},
        {"US10": _s([100, 101, 102]), "US5": _s([80, 80.5, 81])},
    )


def test_prices_hand_value():
    adj, cur = _legs()
    out = synthetic_prices(adj, cur, COMP)
    assert list(out.columns) == ["adjusted", "current"]
    np.testing.assert_allclose(out["adjusted"], [20, 19.75, 19.5])
    np.testing.assert_allclose(out["current"], [20, 19.75, 19.5])


def test_prices_only_on_common_dates():
    adj, cur = _legs()
    adj["US5"] = adj["US5"].drop(adj["US5"].index[1])
    out = synthetic_prices(adj, cur, COMP)
    assert list(out.index) == [adj["US10"].index[0], adj["US10"].index[2]]
    np.testing.assert_allclose(out["adjusted"], [20, 19.5])


def test_interior_nan_drops_the_row():
    adj, cur = _legs()
    adj["US5"].iloc[1] = np.nan
    out = synthetic_prices(adj, cur, COMP)
    assert len(out) == 2
    assert not out["adjusted"].isna().any()


def test_start_cuts_adjusted_not_current():
    adj, cur = _legs()
    cur["US5"] = cur["US5"].drop(cur["US5"].index[1])  # current missing day 2
    start = adj["US10"].index[1]
    out = synthetic_prices(adj, cur, COMP, start=start)
    assert list(out.index) == list(adj["US10"].index[1:])
    # day 2 current row is incomplete: filled from day 1 (before start)
    assert out["current"].iloc[0] == pytest.approx(20.0)
    assert out["current"].iloc[1] == pytest.approx(19.5)


def test_negative_prices_allowed():
    adj = {"A": _s([1.0, 2.0, 1.5]), "B": _s([3.0, 3.5, 4.0])}
    out = synthetic_prices(adj, adj, [("A", -1.0), ("B", 1.0)])
    assert (out["adjusted"] < 0).sum() == 0
    out = synthetic_prices(adj, adj, [("B", -1.0), ("A", 1.0)])
    assert (out["adjusted"] < 0).all()


def _carry(price, carry, pc, cc, days=None):
    n = len(price)
    idx = (
        pd.DatetimeIndex(days)
        if days is not None
        else pd.date_range("2020-01-01", periods=n)
    )
    return pd.DataFrame(
        {
            "price": pd.Series(price, index=idx, dtype=float),
            "carry": pd.Series(carry, index=idx, dtype=float),
            "price_contract": pd.Series(pc, index=idx, dtype="Int64"),
            "carry_contract": pd.Series(cc, index=idx, dtype="Int64"),
        }
    )


def _carry_legs():
    return {
        "US10": _carry([100, 101], [101, 102], [202003, 202003], [202006, 202006]),
        "US5": _carry([80, 81], [80.4, 81.4], [202003, 202006], [202006, 202009]),
    }


def test_carry_hand_value():
    car = _carry_legs()
    index = car["US10"].index
    out = synthetic_carry(car, COMP, index)
    assert list(out.columns) == ["price", "carry", "price_contract", "carry_contract"]
    np.testing.assert_allclose(out["price"], [20, 20.5])
    np.testing.assert_allclose(out["carry"], [-101 + 120.6, -102 + 122.1])
    assert out["price_contract"].dtype == "Int64"
    assert out["carry_contract"].dtype == "Int64"
    assert list(out["price_contract"]) == [202003, 202003]
    assert list(out["carry_contract"]) == [202006, 202006]


def test_carry_forward_fills_incomplete_rows():
    days = pd.date_range("2020-01-01", periods=3)
    car = {
        "US10": _carry([100, 101, 102], [101, 102, 103], [1, 1, 1], [2, 2, 2]),
        "US5": _carry([80, 81, 82], [81, np.nan, 83], [1, 1, 1], [2, 2, 2]),
    }
    out = synthetic_carry(car, COMP, days)
    assert out["carry"].iloc[1] == pytest.approx(out["carry"].iloc[0])
    assert out["price"].iloc[1] == pytest.approx(out["price"].iloc[0])
    assert out["carry"].iloc[2] == pytest.approx(-103 + 124.5)


def test_carry_before_first_complete_row_is_nan():
    days = pd.date_range("2020-01-01", periods=3)
    car = {
        "US10": _carry([100, 101, 102], [101, 102, 103], [1, 1, 1], [2, 2, 2]),
        "US5": _carry([80, 81, 82], [np.nan, 81.5, 83], [1, 1, 1], [2, 2, 2]),
    }
    out = synthetic_carry(car, COMP, days)
    assert out["carry"].iloc[:1].isna().all()
    assert out["price"].iloc[:1].isna().all()
    assert out["price_contract"].iloc[:1].isna().all()
    assert out["price_contract"].dtype == "Int64"
    assert out["carry"].iloc[1] == pytest.approx(-102 + 122.25)


def test_carry_on_union_of_carry_dates_then_aligned():
    d10 = pd.to_datetime(["2020-01-01", "2020-01-03", "2020-01-05"])
    d5 = pd.to_datetime(["2020-01-03", "2020-01-05", "2020-01-07"])
    car = {
        "US10": _carry([100, 101, 102], [101, 102, 103], [1, 1, 1], [2, 2, 2], d10),
        "US5": _carry([80, 81, 82], [81, 82, 83], [1, 1, 1], [2, 2, 2], d5),
    }
    # carry dates 01-03 and 01-05 are not on the price index: they feed the next
    # price date; 01-01 and 01-07 are incomplete rows, dropped, then carried over
    index = pd.to_datetime(["2020-01-02", "2020-01-04", "2020-01-06", "2020-01-08"])
    out = synthetic_carry(car, COMP, index)
    assert out["carry"].iloc[:1].isna().all()
    np.testing.assert_allclose(out["carry"].iloc[1], -102 + 1.5 * 81)
    np.testing.assert_allclose(out["carry"].iloc[2], -103 + 1.5 * 82)
    np.testing.assert_allclose(out["carry"].iloc[3], -103 + 1.5 * 82)


def test_carry_with_no_common_row_raises():
    car = {
        "US10": _carry([100], [101], [1], [2], ["2020-01-01"]),
        "US5": _carry([80], [81], [1], [2], ["2021-01-01"]),
    }
    with pytest.raises(ValueError, match="RV1.*no common carry row.*US5.*2021-01-01"):
        synthetic_carry(car, COMP, pd.date_range("2020-01-01", periods=3), code="RV1")


def test_carry_malformed_contract_or_ratio_raises_value_error():
    car = _carry_legs()
    car["US10"]["price_contract"] = pd.Series(
        [202003.5, 202003.0], index=car["US10"].index
    )
    with pytest.raises(ValueError, match="price_contract.*US10"):
        synthetic_carry(car, COMP, car["US10"].index)
    car = _carry_legs()
    car["US10"]["carry_contract"] = pd.Series([np.inf, 1.0], index=car["US10"].index)
    with pytest.raises(ValueError, match="carry_contract.*US10"):
        synthetic_carry(car, COMP, car["US10"].index)
    with pytest.raises(ValueError, match="US5"):
        synthetic_carry(
            _carry_legs(), [("US10", -1.0), ("US5", None)], car["US10"].index
        )


def _ins(code, **kw):
    base = dict(
        asset_class="Bond",
        region="US",
        currency="USD",
        multiplier=1000.0,
        rolls_per_year=4.0,
        cost_per_contract=7.0,
        tick_size=0.01,
        snapshot_price=100.0,
    )
    base.update(kw)
    return Instrument(instrument_code=code, **base)


def test_instrument_from_base():
    out = synthetic_instrument(
        "US10_US5", [(_ins("US10"), -1.0), (_ins("US5", multiplier=500.0), 1.5)]
    )
    assert out.instrument_code == "US10_US5"
    assert out.multiplier == 1000.0
    assert out.currency == "USD"
    assert out.asset_class == "Bond"
    assert out.region == "US"
    assert out.rolls_per_year == 4.0
    assert out.cost_per_contract is None
    assert out.tick_size is None
    assert out.snapshot_price is None
    assert out.description == "Synthetic: -1 x US10 + 1.5 x US5"


def test_mixed_currencies_raise():
    with pytest.raises(ValueError, match="currenc"):
        synthetic_instrument("X", [(_ins("A"), -1.0), (_ins("B", currency="EUR"), 1.0)])
    with pytest.raises(ValueError, match="currenc"):
        synthetic_instrument("X", [(_ins("A"), -1.0), (_ins("B", currency=None), 1.0)])


def test_no_common_dates_raises():
    adj = {
        "A": _s([1.0, 2.0], "2020-01-01"),
        "B": _s([1.0, 2.0], "2021-01-01"),
    }
    with pytest.raises(ValueError, match="RV1") as e:
        synthetic_prices(adj, adj, [("A", -1.0), ("B", 1.0)], code="RV1")
    msg = str(e.value)
    assert "A" in msg and "2020-01-01" in msg and "2021-01-02" in msg


def test_constant_synthetic_price_raises():
    adj = {"A": _s([1.0, 2.0, 3.0]), "B": _s([2.0, 4.0, 6.0])}
    with pytest.raises(ValueError, match="RV1.*constant"):
        synthetic_prices(adj, adj, [("A", -2.0), ("B", 1.0)], code="RV1")
    # legs that cancel only up to rounding (measured: ~1e-16 residue)
    adj = {"A": _s([1.1, 2.2, 3.3, 4.4]), "B": _s([1.65, 3.3, 4.95, 6.6])}
    with pytest.raises(ValueError, match="RV1.*constant"):
        synthetic_prices(adj, adj, [("A", -1.5), ("B", 1.0)], code="RV1")
    # a constant stretch inside a varying series is fine
    adj = {"A": _s([1.0, 1.0, 2.0]), "B": _s([1.0, 1.0, 1.0])}
    synthetic_prices(adj, adj, [("A", -1.0), ("B", 1.0)])


@pytest.mark.parametrize("bad", [np.inf, -np.inf])
def test_infinite_value_raises(bad):
    adj, cur = _legs()
    adj["US5"].iloc[1] = bad
    with pytest.raises(ValueError, match="US5.*2020-01-02"):
        synthetic_prices(adj, cur, COMP)
    adj, cur = _legs()
    cur["US10"].iloc[2] = bad
    with pytest.raises(ValueError, match="US10.*2020-01-03"):
        synthetic_prices(adj, cur, COMP)
    car = _carry_legs()
    car["US5"].loc[car["US5"].index[1], "carry"] = bad
    with pytest.raises(ValueError, match="US5.*2020-01-02"):
        synthetic_carry(car, COMP, car["US5"].index)


@pytest.mark.parametrize(
    "components, match",
    [
        ([("US10", -1.0)], "at least two"),
        ([("US10", -1.0), ("US10", 1.0)], "repeats"),
        ([("US10", -1.0), ("US5", 0.0)], "US5.*finite and non-zero"),
        ([("US10", -1.0), ("US5", math.nan)], "US5.*finite and non-zero"),
        ([("US10", -1.0), ("US5", math.inf)], "US5.*finite and non-zero"),
        ([("US10", -1.0), ("US5", None)], "ratio of .US5."),
        ([("US10", -1.0), ("NOPE", 1.0)], "NOPE"),
    ],
)
def test_bad_components_raise(components, match):
    adj, cur = _legs()
    with pytest.raises(ValueError, match=match):
        synthetic_prices(adj, cur, components)
    car = _carry_legs()
    with pytest.raises(ValueError, match=match):
        synthetic_carry(car, components, car["US10"].index)
    if components[-1][0] != "NOPE":
        with pytest.raises(ValueError, match=match):
            synthetic_instrument("X", [(_ins(c), r) for c, r in components])


def test_unsorted_or_duplicate_index_raises():
    adj, cur = _legs()
    bad = adj["US5"].iloc[[1, 0, 2]]
    with pytest.raises(ValueError, match="US5"):
        synthetic_prices({**adj, "US5": bad}, cur, COMP)
    dup = pd.concat([adj["US5"], adj["US5"].iloc[:1]]).sort_index()
    with pytest.raises(ValueError, match="US5"):
        synthetic_prices(adj, {**cur, "US5": dup}, COMP)
    car = _carry_legs()
    car["US5"] = car["US5"].iloc[[1, 0]]
    with pytest.raises(ValueError, match="US5"):
        synthetic_carry(car, COMP, car["US10"].index)
    with pytest.raises(ValueError, match="index"):
        synthetic_carry(_carry_legs(), COMP, car["US10"].index[::-1])


def test_single_common_row_raises_with_own_message():
    adj = {"A": _s([1.0, 2.0]), "B": _s([3.0], "2020-01-02")}
    with pytest.raises(ValueError, match="RV1.*only one common date"):
        synthetic_prices(adj, adj, [("A", -1.0), ("B", 1.0)], code="RV1")


def test_current_prices_without_common_date_raise():
    adj, cur = _legs()
    cur["US5"] = _s([80.0, 81.0], "2021-01-01")
    with pytest.raises(ValueError, match="RV1.*current"):
        synthetic_prices(adj, cur, COMP, code="RV1")


def test_start_after_all_data_reports_uncut_spans():
    adj, cur = _legs()
    with pytest.raises(
        ValueError, match="RV1.*2021-01-01.*US10.*2020-01-01.*2020-01-03"
    ):
        synthetic_prices(adj, cur, COMP, start=pd.Timestamp("2021-01-01"), code="RV1")


def _later_base_prices():
    # the base (first component) starts two days after the other leg
    base = _s([100, 101, 102], days=pd.date_range("2020-01-03", periods=3))
    other = _s([80, 80.5, 81, 81.5, 82], start="2020-01-01")
    return {"US10": base, "US5": other}


def test_base_starting_later_gives_sorted_index_and_same_sum():
    legs = _later_base_prices()
    out = synthetic_prices(legs, legs, COMP)
    assert out.index.is_monotonic_increasing
    assert list(out.index) == list(pd.date_range("2020-01-03", periods=3))
    np.testing.assert_allclose(out["adjusted"], [21.5, 21.25, 21.0])


def test_carry_with_base_starting_later_is_sorted_and_unchanged():
    def frame(start, price, periods):
        idx = pd.date_range(start, periods=periods)
        return pd.DataFrame(
            {
                "price": price + np.arange(periods, dtype=float),
                "carry": price - 1 + np.arange(periods, dtype=float),
                "price_contract": pd.array([202003] * periods, dtype="Int64"),
                "carry_contract": pd.array([202006] * periods, dtype="Int64"),
            },
            index=idx,
        )

    car = {"US10": frame("2020-01-03", 100, 3), "US5": frame("2020-01-01", 80, 5)}
    index = pd.date_range("2020-01-01", periods=5)
    out = synthetic_carry(car, COMP, index)
    assert out.index.is_monotonic_increasing
    assert out["price"].iloc[:2].isna().all()
    np.testing.assert_allclose(
        out["price"].iloc[2:], [-100 + 1.5 * 82, -101 + 1.5 * 83, -102 + 1.5 * 84]
    )


def _spaced(days, pc, cc, price=100.0):
    n = len(days)
    idx = pd.DatetimeIndex(days)
    return pd.DataFrame(
        {
            "price": pd.Series([price] * n, index=idx, dtype=float),
            "carry": pd.Series([price - 1] * n, index=idx, dtype=float),
            "price_contract": pd.Series(pc, index=idx, dtype="Int64"),
            "carry_contract": pd.Series(cc, index=idx, dtype="Int64"),
        }
    )


def test_carry_legs_with_different_spacing_raise_naming_leg_and_date():
    days = pd.date_range("2020-01-01", periods=3)
    car = {
        "US10": _spaced(days, [20200300] * 3, [20200600] * 3),
        "VIX": _spaced(days, [20200300] * 3, [20200200] * 3),
    }
    with pytest.raises(ValueError, match=r"'VIX'.*2020-01-01") as exc:
        synthetic_carry(car, [("US10", -1.0), ("VIX", 0.1)], days, code="US10_VIX")
    assert "US10_VIX" in str(exc.value)


def test_carry_first_differing_date_is_reported():
    days = pd.date_range("2020-01-01", periods=3)
    car = {
        "A": _spaced(days, [20200300] * 3, [20200600] * 3),
        "B": _spaced(days, [20200300] * 3, [20200600, 20200600, 20200900]),
    }
    with pytest.raises(ValueError, match=r"'B'.*2020-01-03"):
        synthetic_carry(car, [("A", -1.0), ("B", 1.0)], days)


def test_carry_same_spacing_on_different_contracts_does_not_raise():
    days = pd.date_range("2020-01-01", periods=2)
    car = {
        "A": _spaced(days, [20200300, 20200600], [20200600, 20200900]),
        "B": _spaced(days, [20200900, 20201200], [20201200, 20210300]),
    }
    out = synthetic_carry(car, [("A", -1.0), ("B", 1.0)], days)
    assert len(out) == 2


def test_carry_year_end_one_month_spacing_does_not_raise():
    # raw differences -100 and -8900 are both one month earlier
    days = pd.date_range("2020-01-01", periods=2)
    car = {
        "A": _spaced(days, [20200300, 20210100], [20200200, 20201200]),
        "B": _spaced(days, [20200400, 20200500], [20200300, 20200400]),
    }
    out = synthetic_carry(car, [("A", -1.0), ("B", 1.0)], days)
    assert len(out) == 2


def test_carry_spacing_checked_only_on_complete_rows():
    days = pd.date_range("2020-01-01", periods=3)
    b = _spaced(days, [20200300] * 3, [20200600, 20200900, 20200600])
    b.loc[days[1], "carry"] = np.nan  # incomplete row is dropped, not compared
    car = {"A": _spaced(days, [20200300] * 3, [20200600] * 3), "B": b}
    out = synthetic_carry(car, [("A", -1.0), ("B", 1.0)], days)
    assert len(out) == 3


def test_carry_missing_contract_date_of_non_base_leg_is_named_not_spacing():
    days = pd.date_range("2020-01-01", periods=3)
    b = _spaced(days, [20200300] * 3, [20200600] * 3)
    b.loc[days[1], "carry_contract"] = pd.NA  # complete row: prices and carry finite
    car = {"A": _spaced(days, [20200300] * 3, [20200600] * 3), "B": b}
    with pytest.raises(ValueError, match=r"contract date.*missing") as exc:
        synthetic_carry(car, [("A", -1.0), ("B", 1.0)], days, code="A_B")
    msg = str(exc.value)
    assert "A_B" in msg and "'B'" in msg and "2020-01-02" in msg
    assert "spacing" not in msg.split("missing")[0]
