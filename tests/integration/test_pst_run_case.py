"""``tools/pst/run_case.py`` in the sibling: every config key reaches pysystemtrade."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
from tools.golden.fixture_io import read_fixture

from afts3.config.models import StrategyConfig
from afts3.forecasts.scaling import CARRY_SCALAR, EWMAC_SCALARS, get_fdm
from afts3.integrations.pysystemtrade.export import export_csv
from afts3.integrations.pysystemtrade.pst_config import (
    pst_export_costs,
    pst_run_options,
    pst_system_config,
)
from afts3.integrations.pysystemtrade.runner import PstError, run_driver
from tests.fakes import FakeRepository

pytestmark = pytest.mark.pysystemtrade

CONFIG = StrategyConfig.model_validate(
    {
        "name": "driver_check",
        "capital": 500_000,
        "risk_target": 0.25,
        "idm": 1.0,
        "instruments": {"AAA": {"weight": 1.0}},
        "rules": [{"rule": "ewmac", "fast_span": 16}, {"rule": "carry", "span": 5}],
        "fdm": "auto",
        "position_management": {"method": "buffering", "buffer_fraction": 0.1},
        "vol": {"span": 20, "long_run_years": 1, "long_run_weight": 0.4},
    }
)
STAGES = [
    "vol",
    "forecast_raw_ewmac16_64",
    "forecast_ewmac16_64",
    "forecast_raw_carry5",
    "forecast_carry5",
    "combined_forecast",
    "position",
    "buffered_position",
    "pnl",
]


def _args(csv_dir, config_file, out, options):
    return [
        "--csv",
        str(csv_dir),
        "--config",
        str(config_file),
        "--out",
        str(out),
        "--instruments",
        "AAA",
        "--roundpositions" if options["roundpositions"] else "--no-roundpositions",
        "--delayfill" if options["delayfill"] else "--no-delayfill",
    ]


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    repo = FakeRepository()
    base = tmp_path_factory.mktemp("run_case")
    csv_dir, out, config_file = base / "csv", base / "out", base / "config.json"
    export_csv(repo, ["AAA"], csv_dir, costs=pst_export_costs(CONFIG))
    config_file.write_text(json.dumps(pst_system_config(CONFIG, repo.catalogue())))
    stdout = run_driver(
        "run_case.py", _args(csv_dir, config_file, out, pst_run_options(CONFIG))
    )
    summary = json.loads(stdout.strip().splitlines()[-1])
    adjusted = repo.daily_prices("AAA")["adjusted"]
    return summary, read_fixture(out, "AAA"), adjusted


def test_driver_writes_every_stage(run):
    summary, fixture, _ = run
    assert summary["instruments"] == {"AAA": STAGES}
    assert sorted(fixture.names()) == sorted(STAGES)
    assert set(summary["stages"]) == {
        "vol",
        "forecast_raw_<rule>",
        "forecast_<rule>",
        "combined_forecast",
        "position",
        "buffered_position",
        "pnl",
    }
    assert fixture.meta["roundpositions"] is True
    assert fixture.meta["delayfill"] is False


def test_vol_uses_the_configured_estimator(run):
    # mixed_vol_calc with days 20, min_periods 0, slow vol over 1 year (an EWMA),
    # weight 0.4 and no absolute minimum, on business-day price differences
    _, fixture, adjusted = run
    returns = adjusted.resample("1B").last().diff()
    fast = returns.ewm(span=20, min_periods=0).std()
    expected = 0.4 * fast.ewm(span=256).mean() + 0.6 * fast
    got = fixture.series("vol")
    pd.testing.assert_series_equal(
        got, expected.reindex(got.index), check_names=False, check_freq=False
    )


def test_forecasts_use_afts3_scalars_cap_weights_and_fdm(run):
    _, fixture, _ = run
    ewmac = fixture.series("forecast_ewmac16_64")
    carry = fixture.series("forecast_carry5")
    raw_ewmac = fixture.series("forecast_raw_ewmac16_64")
    raw_carry = fixture.series("forecast_raw_carry5")
    pd.testing.assert_series_equal(ewmac, (raw_ewmac * EWMAC_SCALARS[16]).clip(-20, 20))
    pd.testing.assert_series_equal(carry, (raw_carry * CARRY_SCALAR).clip(-20, 20))
    assert np.abs(raw_ewmac * EWMAC_SCALARS[16]).max() > 20.0  # the cap acts
    both = pd.concat([ewmac, carry], axis=1).ffill().dropna()
    expected = (both.mean(axis=1) * get_fdm(2)).clip(-20, 20)
    combined = fixture.series("combined_forecast").reindex(both.index)
    pd.testing.assert_series_equal(combined, expected, check_names=False)


def test_carry_smooth_days_reach_pysystemtrade(run):
    # the fake's carry: price - carry = 1 over 0.25 years (202003 to 202006), so
    # the raw carry is 4 / (16 vol), smoothed with ewm(com=smooth_days = 2.0)
    _, fixture, _ = run
    vol = fixture.series("vol")
    expected = (4.0 / (vol * 16.0)).ewm(com=2.0).mean()
    got = fixture.series("forecast_raw_carry5")
    pd.testing.assert_series_equal(got, expected, check_names=False, rtol=1e-12)


def test_buffering_gives_whole_contracts_and_pnl_adds_up(run):
    _, fixture, _ = run
    buffered = fixture.series("buffered_position").dropna()
    assert (buffered == buffered.round()).all()
    assert buffered.abs().max() > 0
    pnl = fixture.frame("pnl")
    assert list(pnl.columns) == ["gross", "costs", "net"]
    pd.testing.assert_series_equal(
        pnl["net"], pnl["gross"].add(pnl["costs"], fill_value=0), check_names=False
    )
    assert (pnl["costs"].dropna() <= 0).all()


def test_driver_refuses_instruments_not_in_config(tmp_path):
    repo = FakeRepository()
    export_csv(repo, ["AAA"], tmp_path / "csv")
    config_file = tmp_path / "config.json"
    config_file.write_text(json.dumps(pst_system_config(CONFIG, repo.catalogue())))
    args = _args(
        tmp_path / "csv", config_file, tmp_path / "out", pst_run_options(CONFIG)
    )
    args[args.index("AAA")] = "AAA,BBB"
    with pytest.raises(PstError, match="instrument_weights"):
        run_driver("run_case.py", args)
    assert not (tmp_path / "out").exists()


def _run_with(tmp_path, change: dict):
    """Run the driver with ``change`` merged into the pysystemtrade config."""
    repo = FakeRepository()
    export_csv(repo, ["AAA"], tmp_path / "csv", costs=pst_export_costs(CONFIG))
    config = pst_system_config(CONFIG, repo.catalogue()) | change
    config_file = tmp_path / "config.json"
    config_file.write_text(json.dumps(config))
    args = _args(
        tmp_path / "csv", config_file, tmp_path / "out", pst_run_options(CONFIG)
    )
    return run_driver("run_case.py", args)


def test_driver_refuses_a_rule_pysystemtrade_leaves_out(tmp_path):
    # weights for one rule only: pysystemtrade combines just that rule, as it does
    # for a rule whose SR cost is above the ceiling or NaN
    with pytest.raises(PstError, match=r"AAA.*carry5"):
        _run_with(tmp_path, {"forecast_weights": {"ewmac16_64": 1.0}})
    assert not (tmp_path / "out").exists()


def test_driver_refuses_when_no_rule_is_cheap_enough(tmp_path):
    # a negative ceiling: every rule is too expensive and every weight becomes 0
    with pytest.raises(PstError, match=r"AAA.*never"):
        _run_with(tmp_path, {"forecast_post_ceiling_cost_SR": -1.0})
    assert not (tmp_path / "out").exists()


def test_driver_writes_nothing_when_a_later_instrument_fails(tmp_path):
    # AAA combines both rules, BBB only one: the run fails on BBB and AAA's stages,
    # computed first, are not written either
    config = CONFIG.with_updates(
        instruments={"AAA": {"weight": 0.5}, "BBB": {"weight": 0.5}}
    )
    repo = FakeRepository()
    export_csv(repo, ["AAA", "BBB"], tmp_path / "csv", costs=pst_export_costs(config))
    pst = pst_system_config(config, repo.catalogue())
    weights = pst["forecast_weights"]
    pst["forecast_weights"] = {"AAA": weights, "BBB": {"ewmac16_64": 1.0}}
    config_file = tmp_path / "config.json"
    config_file.write_text(json.dumps(pst))
    args = _args(
        tmp_path / "csv", config_file, tmp_path / "out", pst_run_options(config)
    )
    args[args.index("AAA")] = "AAA,BBB"
    with pytest.raises(PstError, match=r"BBB.*carry5"):
        run_driver("run_case.py", args)
    assert not (tmp_path / "out").exists()
