import numpy as np
import pandas as pd
import pytest

from afts3.config.models import RuleSpec
from afts3.forecasts.registry import RuleInputs, get_rule
from afts3.forecasts.rules.carry import (
    NOTIONAL_YEAR,
    annualised_carry,
    average_seasonal,
    contract_year_fraction,
    seasonal_carry,
    seasonal_component_on_index,
    seasonally_adjusted_carry,
    shifted_average_seasonal,
    smoothed_carry,
    vol_adjusted_carry,
)
from afts3.instruments import Instrument
from afts3.risk.volatility import VolEstimate


@pytest.fixture
def carry_frame_200():
    rng = np.random.default_rng(3)
    idx = pd.date_range("2020", periods=200, freq="B")
    price = pd.Series(100 + np.cumsum(rng.normal(0, 0.5, 200)), idx)
    carry = price + rng.normal(0.2, 0.1, 200)
    return pd.DataFrame(
        {
            "price": price,
            "carry": carry,
            "price_contract": pd.array([20200300] * 200, "Int64"),
            "carry_contract": pd.array([20200600] * 200, "Int64"),
        },
        index=idx,
    )


@pytest.fixture
def vol_200(carry_frame_200):
    price = carry_frame_200["price"]
    return VolEstimate(pd.Series(0.01, price.index), price, True, False)


def test_annualised_carry_hand_example():
    df = pd.DataFrame(
        {
            "price": [100.0],
            "carry": [101.0],
            "price_contract": pd.array([20200300], "Int64"),
            "carry_contract": pd.array([20200600], "Int64"),
        },
        index=pd.to_datetime(["2020-01-02"]),
    )
    assert annualised_carry(df).iloc[0] == pytest.approx(-4.0)


def test_contract_year_fraction():
    out = contract_year_fraction(pd.Series([19821200, 19830300]))
    assert out.tolist() == pytest.approx([1983.0, 1983.25])


def test_smoothed_carry_uses_span(carry_frame_200, vol_200):
    base = vol_adjusted_carry(carry_frame_200, vol_200)
    out = smoothed_carry(carry_frame_200, vol_200, span=20)
    pd.testing.assert_series_equal(out, base.ewm(span=20).mean(), check_names=False)
    assert out.iloc[-1] != pytest.approx(base.ewm(com=20).mean().iloc[-1])


def test_vol_adjusted_carry_on_union_calendar(carry_frame_200, vol_200):
    sparse = carry_frame_200.iloc[::2]
    out = vol_adjusted_carry(sparse, vol_200)
    assert out.index.equals(sparse.index.union(vol_200.current_price.index))


def _flat_carry_frame(carry_price: float) -> pd.DataFrame:
    idx = pd.date_range("2020", periods=10, freq="B")
    return pd.DataFrame(
        {
            "price": 100.0,
            "carry": carry_price,
            "price_contract": pd.array([20200300] * 10, "Int64"),
            "carry_contract": pd.array([20200600] * 10, "Int64"),
        },
        index=idx,
    )


def test_carry_forecast_scalar_30_and_cap_20():
    from afts3.forecasts.registry import RuleInputs
    from afts3.forecasts.rules.carry import carry_forecast

    def forecast(carry_price):
        df = _flat_carry_frame(carry_price)
        price = df["price"]
        # 10% annual vol on price 100: 10 points; carry 1 point a quarter: -4 a year
        vol = VolEstimate(pd.Series(0.1, price.index), price, True, True)
        return carry_forecast(RuleInputs(price, price, vol, df), span=5)

    assert forecast(101.0).tolist() == pytest.approx([-12.0] * 10)  # -0.4 * 30
    assert forecast(102.0).tolist() == pytest.approx([-20.0] * 10)  # -24 capped
    assert forecast(98.0).tolist() == pytest.approx([20.0] * 10)


def test_carry_forecast_needs_carry_data(vol_200):
    from afts3.forecasts.registry import RuleInputs
    from afts3.forecasts.rules.carry import carry_forecast

    price = vol_200.current_price
    with pytest.raises(ValueError, match="carry data"):
        carry_forecast(RuleInputs(price, price, vol_200), span=20)


def test_contract_year_fraction_nullable_int_with_missing():
    contracts = pd.Series(pd.array([19821200, pd.NA, 19830300], dtype="Int64"))
    out = contract_year_fraction(contracts)
    assert out.dtype == "float64"
    assert out.iloc[0] == pytest.approx(1983.0) and np.isnan(out.iloc[1])
    assert out.iloc[2] == pytest.approx(1983.25)


def _synthetic_seasonal_carry(years: int = 10, seed: int = 5) -> pd.Series:
    """Sine of the day of year plus noise on business days (the known pattern)."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2010-01-01", periods=int(years * 261), freq="B")
    pattern = np.sin(2 * np.pi * idx.day_of_year / 365)
    return pd.Series(pattern + rng.normal(0, 0.3, len(idx)), idx)


def test_average_seasonal_recovers_known_pattern():
    seasonal = average_seasonal(_synthetic_seasonal_carry())
    assert len(seasonal) == 365
    assert seasonal.index[0] == pd.Timestamp(NOTIONAL_YEAR, 1, 1)
    assert isinstance(seasonal.index, pd.DatetimeIndex)
    truth = np.sin(2 * np.pi * seasonal.index.day_of_year / 365)
    assert np.corrcoef(seasonal.to_numpy(), truth)[0, 1] > 0.9


def test_shift_wraps_year():
    days = pd.date_range(f"{NOTIONAL_YEAR}-01-01", periods=365, freq="D")
    seasonal = pd.Series(np.arange(365.0), days)
    shifted = shifted_average_seasonal(seasonal, rolls_per_year=4)  # int(365.25/4)=91
    assert shifted.index.equals(days)
    assert shifted.iloc[100] == seasonal.iloc[9]  # shifted forward by 91 days
    assert shifted.iloc[0] == seasonal.iloc[365 - 91]  # wraps from the year end
    assert shifted.iloc[90] == seasonal.iloc[364]


def test_component_on_index_is_ffilled_and_covers_leap_day():
    days = pd.date_range(f"{NOTIONAL_YEAR}-01-01", periods=365, freq="D")
    seasonal = pd.Series(np.arange(365.0), days)
    index = pd.DatetimeIndex(["2004-02-28", "2004-02-29", "2004-03-01", "2005-01-01"])
    out = seasonal_component_on_index(seasonal, index)
    assert out.index.equals(index)
    assert out.iloc[0] == out.iloc[1] == seasonal.loc[f"{NOTIONAL_YEAR}-02-28"]
    assert out.iloc[2] == seasonal.loc[f"{NOTIONAL_YEAR}-03-01"]
    assert out.iloc[3] == 0.0


def test_no_lookahead_option_is_causal():
    carry = _synthetic_seasonal_carry()
    changed = carry.copy()
    cutoff = pd.Timestamp("2018-01-01")
    changed.loc[changed.index >= cutoff] += 5.0
    before = carry.index < cutoff
    mid = pd.Timestamp("2017-06-01")
    mid_changed = carry.copy()
    mid_changed.loc[mid_changed.index >= mid] += 5.0

    causal = seasonally_adjusted_carry(carry, 4, lookahead=False)
    causal_changed = seasonally_adjusted_carry(changed, 4, lookahead=False)
    pd.testing.assert_series_equal(causal[before], causal_changed[before])
    assert causal[before].notna().any()
    # a leak of year Y's own data into year Y would show up inside 2017
    causal_mid = seasonally_adjusted_carry(mid_changed, 4, lookahead=False)
    early_2017 = (carry.index >= "2017-01-01") & (carry.index < mid)
    assert causal[early_2017].notna().all()
    pd.testing.assert_series_equal(
        causal[carry.index < mid], causal_mid[carry.index < mid]
    )
    assert early_2017.any()
    assert not np.allclose(causal[~before], causal_changed[~before])

    full = seasonally_adjusted_carry(carry, 4)
    full_changed = seasonally_adjusted_carry(changed, 4)
    assert not np.allclose(full[before].dropna(), full_changed[before].dropna())


def test_no_lookahead_is_nan_until_a_full_prior_year_exists():
    carry = _synthetic_seasonal_carry()
    causal = seasonally_adjusted_carry(carry, 4, lookahead=False)
    assert causal.index.equals(carry.index)
    # 2010 has no history, 2011 has no complete detrended year
    assert causal[causal.index.year <= 2011].isna().all()
    assert causal[causal.index.year >= 2012].notna().all()


def _reference_adjustment(carry: pd.Series, rolls_per_year: float) -> pd.Series:
    """The original formula day by day from a seasonal dict (no helpers)."""
    seasonal = average_seasonal(carry)
    shift = int(365.25 / rolls_per_year)
    values = seasonal.to_numpy()
    by_day = {(d.month, d.day): v for d, v in zip(seasonal.index, values, strict=True)}
    shifted_by_day = {
        (d.month, d.day): values[(i - shift) % len(values)]
        for i, d in enumerate(seasonal.index)
    }

    def lookup(table, d):
        while (d.month, d.day) not in table:  # 29 February: previous day
            d = d - pd.Timedelta(days=1)
        return table[(d.month, d.day)]

    return pd.Series(
        [v - lookup(by_day, d) + lookup(shifted_by_day, d) for d, v in carry.items()],
        carry.index,
    )


def test_lookahead_default_is_the_full_sample_adjustment():
    carry = _synthetic_seasonal_carry()
    pd.testing.assert_series_equal(
        seasonally_adjusted_carry(carry, 4), _reference_adjustment(carry, 4)
    )


def test_lookahead_keeps_partial_result_on_short_history():
    carry = _synthetic_seasonal_carry(years=1.5)
    out = seasonally_adjusted_carry(carry, 4)
    assert out.notna().any()  # not all-NaN, unlike the causal variant
    assert out.isna().any()  # NaN where the seasonal is NaN (original behaviour)
    pd.testing.assert_series_equal(out, _reference_adjustment(carry, 4))
    assert seasonally_adjusted_carry(carry, 4, lookahead=False).isna().all()


def test_adjusted_carry_rejects_empty_series():
    empty = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    for lookahead in (True, False):
        with pytest.raises(ValueError, match="non-empty"):
            seasonally_adjusted_carry(empty, 4, lookahead=lookahead)


def _rule_inputs(carry_frame, vol, rolls_per_year):
    price = carry_frame["price"]
    return RuleInputs(
        price,
        price,
        vol,
        carry_frame,
        Instrument(instrument_code="X", rolls_per_year=rolls_per_year),
        "X",
    )


def test_seasonal_carry_needs_rolls_per_year(carry_frame_200, vol_200):
    inputs = _rule_inputs(carry_frame_200, vol_200, None)
    with pytest.raises(ValueError, match="rolls_per_year"):
        seasonal_carry(inputs)
    no_instrument = RuleInputs(
        inputs.adjusted_price, inputs.current_price, vol_200, carry_frame_200
    )
    with pytest.raises(ValueError, match="rolls_per_year"):
        seasonal_carry(no_instrument)


def test_seasonal_carry_uses_catalogue_rolls_and_explicit_override(
    carry_frame_200, vol_200
):
    catalogue = seasonal_carry(_rule_inputs(carry_frame_200, vol_200, 4.0))
    explicit = seasonal_carry(_rule_inputs(carry_frame_200, vol_200, None), 20, 4)
    pd.testing.assert_series_equal(catalogue, explicit)


def test_seasonal_carry_uses_span():
    carry = _synthetic_seasonal_carry()
    frame_vol = VolEstimate(pd.Series(0.01, carry.index), carry, True, False)
    adjusted = seasonally_adjusted_carry(
        vol_adjusted_carry(_carry_frame_for(carry), frame_vol), 4
    )
    inputs = _rule_inputs(_carry_frame_for(carry), frame_vol, 4.0)
    out = seasonal_carry(inputs, span=20)
    expected = (adjusted.ewm(span=20).mean() * 30).clip(-20, 20)
    pd.testing.assert_series_equal(out, expected, check_names=False)


def _carry_frame_for(price: pd.Series) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "price": price,
            "carry": price - 0.1,
            "price_contract": pd.array([20200300] * len(price), "Int64"),
            "carry_contract": pd.array([20200600] * len(price), "Int64"),
        },
        index=price.index,
    )


@pytest.mark.parametrize("rolls", [4, 4.0])
def test_rule_spec_accepts_a_numeric_rolls_per_year(rolls):
    spec = RuleSpec(rule="seasonal_carry", span=20, rolls_per_year=rolls)
    assert spec.params["rolls_per_year"] == rolls
    assert "rolls_per_year" in get_rule("seasonal_carry").params
    with pytest.raises(ValueError, match="rolls_per_year"):
        RuleSpec(rule="seasonal_carry", rolls_per_year="4")
