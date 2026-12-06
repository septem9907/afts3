import numpy as np
import pandas as pd
import pytest

from afts3.backtest import targets as targets_module
from afts3.backtest.engine import run_backtest
from afts3.backtest.targets import InstrumentTarget, TargetPositions, latest_targets
from afts3.config.models import StrategyConfig
from afts3.trading.buffering import buffer_band
from tests.fakes import FakeRepository

BASE = dict(
    name="t",
    capital=1e6,
    risk_target=0.2,
    idm=1.0,
    forecast_mode="rules",
    rules=[{"rule": "ewmac", "fast_span": 16}, {"rule": "ewmac", "fast_span": 32}],
    instruments={"AAA": {"weight": 0.5}, "BBB": {"weight": 0.5}},
)


class SameDates(FakeRepository):
    """BBB on AAA's dates, so both instruments end on the same day."""

    def daily_prices(self, code):
        frame = super().daily_prices(code)
        if code == "BBB":
            frame.index = super().daily_prices("AAA").index
        return frame


class LastNaN(SameDates):
    """BBB has no adjusted price on its last day."""

    def daily_prices(self, code):
        frame = super().daily_prices(code)
        if code == "BBB":
            frame.iloc[-1, frame.columns.get_loc("adjusted")] = np.nan
        return frame


class TrailingNoPrice(SameDates):
    """Both instruments' last row has no adjusted price but a current price."""

    def daily_prices(self, code):
        frame = super().daily_prices(code)
        frame.iloc[-1, frame.columns.get_loc("adjusted")] = np.nan
        return frame


class CarryPastPrices(SameDates):
    """Carry runs three business days past the last price (carry-only rows)."""

    def carry(self, code):
        base = super().carry(code)
        extra = pd.bdate_range(base.index[-1] + pd.offsets.BDay(1), periods=3)
        extra = pd.DatetimeIndex(extra.to_numpy(), name=base.index.name)
        return base.reindex(base.index.append(extra)).ffill()


class BearishNaNCurrent(SameDates):
    """AAA's last day: price down 80 (bearish trend) and no current price (vol NaN)."""

    def daily_prices(self, code):
        frame = super().daily_prices(code)
        if code == "AAA":
            frame.iloc[-1, frame.columns.get_loc("adjusted")] -= 80
            frame.iloc[-1, frame.columns.get_loc("current")] = np.nan
        return frame


def _config(**updates):
    return StrategyConfig(**{**BASE, **updates})


@pytest.fixture
def repo():
    return SameDates()


def test_latest_targets_optimal_is_last_position(repo):
    config = _config()
    result = run_backtest(config, repo)
    out = latest_targets(config, repo)
    assert isinstance(out, TargetPositions) and out.capital == 1e6
    assert set(out.targets) == {"AAA", "BBB"}
    for code, target in out.targets.items():
        assert isinstance(target, InstrumentTarget)
        prices = repo.daily_prices(code)["adjusted"]
        last = prices[np.isfinite(prices)].index[-1]
        assert target.price_date == last
        assert target.optimal == result.positions[code].loc[last]
        assert target.optimal != 0
        assert target.price == repo.daily_prices(code)["adjusted"].iloc[-1]


def test_latest_targets_buffering_band(repo):
    config = _config(
        position_management={"method": "buffering", "buffer_fraction": 0.2}
    )
    result = run_backtest(config, repo)
    out = latest_targets(config, repo)
    for code, target in out.targets.items():
        lower, upper = buffer_band(
            result.positions[code], result.average_positions[code], 0.2
        )
        assert target.lower == lower.iloc[-1] and target.upper == upper.iloc[-1]
        assert target.lower < target.upper
        assert target.lower <= round(target.optimal) <= target.upper


def test_latest_targets_none_band_is_optimal(repo):
    out = latest_targets(_config(), repo)
    for target in out.targets.values():
        assert target.lower == target.optimal == target.upper


def test_latest_targets_refuses_dynamic_optimisation(repo):
    config = _config(position_management={"method": "dynamic_optimisation"})
    with pytest.raises(ValueError, match="dynamic_optimisation"):
        latest_targets(config, repo)


def test_latest_targets_refuses_unequal_last_dates():
    repo = FakeRepository()  # BBB ends one business day after AAA
    a = repo.daily_prices("AAA").index[-1]
    b = repo.daily_prices("BBB").index[-1]
    assert a < b
    with pytest.raises(ValueError, match="AAA") as info:
        latest_targets(_config(), repo)
    assert str(a.date()) in str(info.value)
    assert str(b.date()) in str(info.value)


def test_latest_targets_ignores_round_positions(repo):
    a = latest_targets(_config(round_positions=False), repo)
    b = latest_targets(_config(round_positions=True), repo)
    assert a == b
    assert any(t.optimal != round(t.optimal) for t in a.targets.values())


def test_latest_targets_refuses_nan_optimal(monkeypatch, repo):
    real = targets_module.compute_positions

    def nan_last(config, inputs, forecasts):
        positions = real(config, inputs, forecasts)
        positions["BBB"] = positions["BBB"].copy()
        positions["BBB"].iloc[-1] = np.nan
        return positions

    monkeypatch.setattr(targets_module, "compute_positions", nan_last)
    with pytest.raises(ValueError, match="BBB"):
        latest_targets(_config(), repo)


def test_latest_targets_refuses_inf_optimal(monkeypatch, repo):
    real = targets_module.compute_positions

    def inf_last(config, inputs, forecasts):
        positions = real(config, inputs, forecasts)
        positions["AAA"] = positions["AAA"].copy()
        positions["AAA"].iloc[-1] = np.inf
        return positions

    monkeypatch.setattr(targets_module, "compute_positions", inf_last)
    with pytest.raises(ValueError, match="AAA"):
        latest_targets(_config(), repo)


def test_latest_targets_refuses_nan_band(monkeypatch, repo):
    real = targets_module.buffer_band

    def nan_band(optimal, average_position, buffer_fraction=0.10):
        lower, upper = real(optimal, average_position, buffer_fraction)
        if average_position.equals(repo_average["BBB"]):
            upper = upper.copy()
            upper.iloc[-1] = np.nan
        return lower, upper

    repo_average = {
        c: v.average_position
        for c, v in targets_module.prepare_inputs(
            _config(position_management={"method": "buffering"}), repo
        ).items()
    }
    monkeypatch.setattr(targets_module, "buffer_band", nan_band)
    with pytest.raises(ValueError, match="BBB"):
        latest_targets(_config(position_management={"method": "buffering"}), repo)


def test_latest_targets_refuses_instrument_without_finite_last_price_date():
    """BBB's last finite price is a day before AAA's: refused, naming BBB."""
    with pytest.raises(ValueError, match="BBB"):
        latest_targets(_config(), LastNaN())


def test_latest_targets_takes_the_last_priced_row_not_the_last_row():
    repo = TrailingNoPrice()
    config = _config()
    result = run_backtest(config, repo)
    index = repo.daily_prices("AAA").index
    previous = index[-2]
    out = latest_targets(config, repo)
    for code, target in out.targets.items():
        assert target.price_date == previous
        assert target.optimal == result.positions[code].loc[previous]
        assert target.optimal != result.positions[code].loc[index[-1]]


def test_latest_targets_ignores_carry_rows_after_the_last_price():
    repo = CarryPastPrices()
    config = _config(rules=[{"rule": "carry", "span": 5}])
    result = run_backtest(config, repo)
    last = repo.daily_prices("AAA").index[-1]
    assert result.positions["AAA"].index[-1] > last
    out = latest_targets(config, repo)
    for code, target in out.targets.items():
        assert target.price_date == last
        assert target.optimal == result.positions[code].loc[last]
        assert np.isfinite(target.optimal)


def test_latest_targets_refuses_nan_average_position_under_buffering():
    """A bearish long-only trend gives optimal 0 although the average is NaN; the
    band would be the forward-filled edges of the day before."""
    config = _config(
        forecast_mode="trend_filter_long_only",
        rules=[],
        position_management={"method": "buffering"},
    )
    with pytest.raises(ValueError, match="AAA") as info:
        latest_targets(config, BearishNaNCurrent())
    assert "Average position" in str(info.value)
    assert str(SameDates().daily_prices("AAA").index[-1].date()) in str(info.value)
    # without buffering the optimal position (0) is a real answer
    out = latest_targets(
        config.with_updates(position_management={"method": "none"}), BearishNaNCurrent()
    )
    assert out.targets["AAA"].optimal == 0.0


def test_unequal_last_dates_error_names_every_instrument_and_date():
    repo = FakeRepository()
    with pytest.raises(ValueError) as info:
        latest_targets(_config(), repo)
    message = str(info.value)
    for code in ("AAA", "BBB"):
        assert f"{code!r}: {repo.daily_prices(code).index[-1].date()}" in message
