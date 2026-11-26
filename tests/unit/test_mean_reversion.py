import numpy as np
import pandas as pd
import pytest

from afts3.constants import FORECAST_CAP
from afts3.forecasts.rules.mean_reversion import (
    apply_overlays,
    equilibrium,
    limit_price,
    mr_forecast,
    mr_forecast_series,
    optimal_position,
    price_vol,
)
from afts3.risk.volatility import VolEstimate


def _daily(values, start="2020-01-01"):
    return pd.Series(
        values, index=pd.date_range(start, periods=len(values), freq="D"), dtype=float
    )


def test_equilibrium_hand_value():
    daily = _daily([100.0, 112.0])
    hourly = pd.DatetimeIndex(
        ["2020-01-02 12:00", "2020-01-03 00:00", "2020-01-03 12:00"]
    )
    out = equilibrium(daily, hourly, com=5)
    expected = 100 + 12 * 1 / (1 + 5 / 6)
    assert expected == pytest.approx(106.5454545)
    assert out.iloc[0] == pytest.approx(100.0)  # day 1 value, known from day 2
    assert out.iloc[1] == pytest.approx(expected)  # day 2 value, known from day 3
    assert out.iloc[2] == pytest.approx(expected)


def test_equilibrium_ignores_same_day_price():
    # business days Wed 01-01 .. Mon 01-06: Friday 01-03 is day t, Monday follows
    days = pd.bdate_range("2020-01-01", periods=4)
    base = pd.Series([100.0, 101.0, 102.0, 103.0], index=days)
    changed = base.copy()
    changed.iloc[2] = 150.0  # day t = Friday 2020-01-03
    hourly = pd.date_range("2020-01-01 00:00", "2020-01-08 23:00", freq="h")
    a, b = equilibrium(base, hourly), equilibrium(changed, hourly)
    through_t = hourly < pd.Timestamp("2020-01-04")
    pd.testing.assert_series_equal(a[through_t], b[through_t])
    # the weekend bars (Sat, Sun, Mon before the next row) see the new value
    assert (a[~through_t] != b[~through_t])[: 24 * 3].all()


def test_equilibrium_nan_gap_keeps_last_value():
    daily = _daily([100.0, 110.0, np.nan, np.nan, 120.0])
    hourly = pd.DatetimeIndex(
        ["2020-01-03 12:00", "2020-01-04 12:00", "2020-01-05 12:00"]
    )
    out = equilibrium(daily, hourly)
    assert out.notna().all()
    assert out.iloc[1] == pytest.approx(out.iloc[0])  # NaN day: value of day 2 kept
    assert out.iloc[2] == pytest.approx(out.iloc[0])


def test_price_vol_hand_value():
    index = pd.date_range("2020-01-01", periods=2, freq="D")
    vol = VolEstimate(
        values=pd.Series(0.16, index=index),
        current_price=pd.Series(400.0, index=index),
        use_perc_returns=True,
        annualised=True,
    )
    hourly = pd.DatetimeIndex(
        ["2020-01-01 12:00", "2020-01-02 00:00", "2020-01-02 12:00"]
    )
    out = price_vol(vol, hourly)
    assert np.isnan(out.iloc[0])  # nothing known on the day itself
    assert out.iloc[1] == pytest.approx(4.0)
    assert out.iloc[2] == pytest.approx(4.0)


def test_mr_forecast_hand_value():
    # (100 - 98) / 4 * 9.3 = 4.65
    assert mr_forecast(98.0, 100.0, 4.0) == pytest.approx(4.65)
    idx = pd.date_range("2020-01-01", periods=2, freq="h")
    out = mr_forecast(
        pd.Series([98.0, 102.0], index=idx),
        pd.Series(100.0, index=idx),
        pd.Series(4.0, index=idx),
    )
    assert isinstance(out, pd.Series)
    assert out.tolist() == pytest.approx([4.65, -4.65])


def test_mr_forecast_series_caps():
    idx = pd.date_range("2020-01-01", periods=3, freq="h")
    out = mr_forecast_series(
        pd.Series([50.0, 98.0, 150.0], index=idx),
        pd.Series(100.0, index=idx),
        pd.Series(4.0, index=idx),
    )
    assert out.tolist() == pytest.approx([FORECAST_CAP, 4.65, -FORECAST_CAP])


@pytest.mark.parametrize("attenuation", [1.0, 0.5])
def test_limit_price_inverts_optimal_position(attenuation):
    eq, vol, avg = 100.0, 4.0, 2.0
    for n in range(-3, 4):
        price = limit_price(n, eq, vol, avg, attenuation=attenuation)
        forecast = mr_forecast(price, eq, vol) * attenuation
        assert optimal_position(forecast, avg) == pytest.approx(n)
        if attenuation == 1.0:
            assert optimal_position(mr_forecast(price, eq, vol), avg) == pytest.approx(
                n
            )


def test_limit_price_hand_value():
    assert limit_price(1, 100.0, 4.0, 2.0) == pytest.approx(100 - 40 / 18.6)


def test_optimal_position_clips():
    assert optimal_position(35.0, 2.0) == pytest.approx(4.0)
    assert optimal_position(-35.0, 2.0) == pytest.approx(-4.0)


@pytest.mark.parametrize(
    "forecast, trend, attenuation, expected",
    [
        (6.0, 1.0, 0.5, 3.0),
        (6.0, -1.0, 0.5, 0.0),
        (0.0, 1.0, 1.0, 0.0),
        (6.0, 0.0, 1.0, 0.0),
        (6.0, np.nan, 1.0, 0.0),
    ],
)
def test_apply_overlays(forecast, trend, attenuation, expected):
    assert apply_overlays(forecast, trend, attenuation) == pytest.approx(expected)


def test_equilibrium_default_com_is_five_not_span_five():
    daily = _daily([100.0, 112.0])
    hourly = pd.DatetimeIndex(["2020-01-03 12:00"])
    com5 = 100 + 12 / (1 + 5 / 6)
    span5 = 100 + 12 / (1 + 2 / 4)  # span 5 -> alpha 1/3 -> weights 1, 2/3
    assert equilibrium(daily, hourly).iloc[0] == pytest.approx(com5)
    assert equilibrium(daily, hourly).iloc[0] != pytest.approx(span5)
    assert equilibrium(daily, hourly, com=5.0).iloc[0] == pytest.approx(com5)


def test_mr_forecast_scalar_argument():
    assert mr_forecast(98.0, 100.0, 4.0, scalar=5.0) == pytest.approx(2.5)
    assert mr_forecast(98.0, 100.0, 4.0) == pytest.approx(4.65)


def test_mr_forecast_series_scalar_argument():
    idx = pd.date_range("2020-01-01", periods=2, freq="h")
    out = mr_forecast_series(
        pd.Series([98.0, 50.0], index=idx),
        pd.Series(100.0, index=idx),
        pd.Series(4.0, index=idx),
        scalar=5.0,
    )
    assert out.tolist() == pytest.approx([2.5, FORECAST_CAP])


def test_limit_price_scalar_argument():
    # 100 - 1 * 10 * 4 / (5 * 2) = 96
    assert limit_price(1, 100.0, 4.0, 2.0, scalar=5.0) == pytest.approx(96.0)
    assert limit_price(
        1, 100.0, 4.0, 2.0, attenuation=0.5, scalar=5.0
    ) == pytest.approx(92.0)
