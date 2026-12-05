import numpy as np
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
        positions = result.positions[code].dropna()
        assert target.price_date == positions.index[-1]
        assert target.optimal == positions.iloc[-1]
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
