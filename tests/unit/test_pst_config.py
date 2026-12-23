"""A pysystemtrade config pinned to an AFTS3 strategy config (``pst_system_config``)."""

import json

import numpy as np
import pandas as pd
import pytest

from afts3.config.models import StrategyConfig, load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.scaling import CARRY_SCALAR, EWMAC_SCALARS, get_fdm
from afts3.integrations.pysystemtrade.pst_config import (
    pst_export_costs,
    pst_run_options,
    pst_system_config,
)
from tests.conftest import REPO_ROOT

CH11 = REPO_ROOT / "examples" / "configs" / "ch11_trend_and_carry.yaml"
P1 = REPO_ROOT / "tools" / "pst" / "cases" / "p1_ewmac.yaml"
ESTIMATE_SWITCHES = (
    "use_forecast_scale_estimates",
    "use_forecast_weight_estimates",
    "use_forecast_div_mult_estimates",
    "use_instrument_weight_estimates",
    "use_instrument_div_mult_estimates",
)


@pytest.fixture(scope="module")
def catalogue():
    return ParquetRepository().catalogue()


@pytest.fixture(scope="module")
def ch11():
    return load_config(CH11)


def _config(**changes) -> StrategyConfig:
    base = {
        "name": "t",
        "capital": 1_000_000,
        "risk_target": 0.2,
        "instruments": {"SP500_micro": {"weight": 1.0}},
        "rules": [{"rule": "ewmac", "fast_span": 16}],
        "fdm": 1.0,
    }
    base.update(changes)
    return StrategyConfig.model_validate(base)


def test_pst_config_p2(ch11, catalogue):
    pst = pst_system_config(ch11, catalogue)
    assert pst["forecast_scalars"]["ewmac16_64"] == EWMAC_SCALARS[16]
    assert pst["forecast_scalars"]["carry5"] == CARRY_SCALAR
    assert pst["forecast_div_multiplier"] == get_fdm(7, "combined")
    assert pst["buffer_method"] == "forecast"
    assert pst["buffer_size"] == 0.1
    assert pst["instrument_div_multiplier"] == 1.5
    assert pst["notional_trading_capital"] == 2_000_000
    assert pst["percentage_vol_target"] == 20.0
    for switch in ESTIMATE_SWITCHES:
        assert pst[switch] is False, switch
    assert pst["instrument_weights"] == {"SP500_micro": 0.5, "GAS_US": 0.5}
    names = ["carry5", "carry20", "carry60", "carry120"]
    names += ["ewmac16_64", "ewmac32_128", "ewmac64_256"]
    assert list(pst["trading_rules"]) == names
    assert pst["forecast_weights"] == pytest.approx({n: 1 / 7 for n in names})
    assert sum(pst["forecast_weights"].values()) == pytest.approx(1.0, abs=1e-15)
    assert pst["forecast_cap"] == 20.0
    assert pst["forecast_floor"] == -20.0
    assert pst["buffer_trade_to_edge"] is True


def test_pst_config_p1(catalogue):
    pst = pst_system_config(load_config(P1), catalogue)
    assert list(pst["trading_rules"]) == ["ewmac16_64"]
    assert pst["forecast_scalars"] == {"ewmac16_64": EWMAC_SCALARS[16]}
    assert pst["forecast_weights"] == {"ewmac16_64": 1.0}
    assert pst["forecast_div_multiplier"] == 1.0
    assert pst["instrument_weights"] == {"SP500_micro": 1.0}
    assert pst["instrument_div_multiplier"] == 1.0
    assert pst["notional_trading_capital"] == 1_000_000
    assert pst["percentage_vol_target"] == 20.0
    assert pst["buffer_method"] == "none"


def test_p1_case_is_the_brief_config():
    config = load_config(P1)
    assert config.capital == 1_000_000
    assert config.risk_target == 0.20
    assert config.idm == 1.0
    assert list(config.instruments) == ["SP500_micro"]
    assert config.instruments["SP500_micro"].weight == 1.0
    assert [(r.rule, r.params) for r in config.rules] == [("ewmac", {"fast_span": 16})]
    assert config.fdm == 1.0
    assert config.position_management.method == "none"
    assert config.costs_enabled is True


def test_pst_config_trading_rules_use_futuresconfig_data_paths(ch11, catalogue):
    rules = pst_system_config(ch11, catalogue)["trading_rules"]
    assert rules["ewmac32_128"] == {
        "function": "systems.provided.rules.ewmac.ewmac",
        "data": ["rawdata.get_daily_prices", "rawdata.daily_returns_volatility"],
        "other_args": {"Lfast": 32, "Lslow": 128},
    }
    assert rules["carry20"] == {
        "function": "systems.provided.rules.carry.carry",
        "data": ["rawdata.raw_carry"],
        "other_args": {"smooth_days": 9.5},
    }
    smooth = {
        n: r["other_args"]["smooth_days"] for n, r in rules.items() if "carry" in n
    }
    assert smooth == {"carry5": 2.0, "carry20": 9.5, "carry60": 29.5, "carry120": 59.5}


@pytest.mark.parametrize("span", [5, 20, 60, 120])
def test_carry_smooth_days_gives_afts3_span_decay(span):
    # pysystemtrade smooths with ewm(smooth_days) (a centre of mass), AFTS3 with
    # ewm(span=span) (BUG-004): smooth_days = (span - 1) / 2 is the same decay
    values = pd.Series(np.random.default_rng(span).normal(size=400))
    values.iloc[[3, 50, 51]] = np.nan
    smooth_days = (span - 1) / 2
    pd.testing.assert_series_equal(
        values.ewm(smooth_days).mean(), values.ewm(span=span).mean()
    )


def test_pst_config_volatility_calculation(catalogue):
    config = _config(
        vol={"span": 25, "long_run_years": 7, "long_run_weight": 0.4},
    )
    assert pst_system_config(config, catalogue)["volatility_calculation"] == {
        "func": "sysquant.estimators.vol.mixed_vol_calc",
        "name_returns_attr_in_rawdata": "daily_returns",
        "multiplier_to_get_daily_vol": 1.0,
        "days": 25,
        "min_periods": 0,
        "slow_vol_years": 7,
        "proportion_of_slow_vol": 0.4,
        "vol_abs_min": 0.0,
        "backfill": False,
    }


def test_pst_config_sets_every_switch_explicitly(catalogue):
    pst = pst_system_config(_config(), catalogue)
    assert pst["average_absolute_forecast"] == 10.0
    assert pst["forecast_weight_ewma_span"] == 1
    assert pst["instrument_weight_ewma_span"] == 1
    assert pst["forecast_post_ceiling_cost_SR"] == 999
    assert pst["base_currency"] == "USD"
    assert pst["capital_multiplier"] == {"func": "syscore.capital.fixed_capital"}
    assert pst["use_SR_costs"] is False
    assert pst["vol_normalise_currency_costs"] is True
    assert pst["multiply_roll_costs_by"] == 0.0
    assert pst["long_only_instruments"] == []
    assert pst["start_date"] == "1900-01-01"
    assert "risk_overlay" not in pst
    assert "forecast_mapping" not in pst
    for name in pst["trading_rules"].values():
        assert "forecast_scalar" not in name  # one source: forecast_scalars


def test_pst_config_is_plain_json(ch11, catalogue):
    pst = pst_system_config(ch11, catalogue)
    assert json.loads(json.dumps(pst, allow_nan=False)) == pst


def test_pst_config_explicit_weights_are_normalised(catalogue):
    config = _config(
        rules=[
            {"rule": "ewmac", "fast_span": 16, "weight": 3.0},
            {"rule": "ewmac", "fast_span": 64, "weight": 1.0},
        ],
    )
    pst = pst_system_config(config, catalogue)
    assert pst["forecast_weights"] == {"ewmac16_64": 0.75, "ewmac64_256": 0.25}


def test_pst_config_auto_fdm_uses_the_config_table(catalogue):
    config = _config(
        rules=[{"rule": "ewmac", "fast_span": s} for s in (8, 16, 32)],
        fdm="auto",
        fdm_table="trend",
    )
    assert pst_system_config(config, catalogue)["forecast_div_multiplier"] == 1.08


def test_pst_config_ewmac_default_fast_span(catalogue):
    pst = pst_system_config(_config(rules=[{"rule": "ewmac"}]), catalogue)
    assert pst["trading_rules"]["ewmac64_256"]["other_args"] == {
        "Lfast": 64,
        "Lslow": 256,
    }
    assert pst["forecast_scalars"] == {"ewmac64_256": EWMAC_SCALARS[64]}


@pytest.mark.parametrize(
    ("changes", "match"),
    [
        ({"rules": [{"rule": "breakout", "horizon": 20}]}, "breakout"),
        (
            {
                "instruments": {
                    "SP500_micro": {"weight": 0.5},
                    "GAS_US": {"weight": 0.5},
                },
                "position_management": {"method": "dynamic_optimisation"},
            },
            "dynamic_optimisation",
        ),
        (
            {
                "instruments": {"BOND_RV": {"weight": 1.0, "cost_per_contract": 1.0}},
                "synthetic": {
                    "BOND_RV": {
                        "components": [
                            {"code": "US10", "ratio": 1.0},
                            {"code": "US5", "ratio": -1.0},
                        ]
                    }
                },
                "vol": {"use_perc_returns": False},
            },
            "synthetic",
        ),
        ({"forecast_mode": "none", "rules": []}, "forecast_mode"),
    ],
    ids=["breakout", "dynamic_optimisation", "synthetic", "forecast_mode"],
)
def test_pst_config_refuses_unsupported(catalogue, changes, match):
    with pytest.raises(ValueError, match=match):
        pst_system_config(_config(**changes), catalogue)


def test_pst_config_refuses_duplicate_rule_names(catalogue):
    config = _config(rules=[{"rule": "carry", "span": 5}, {"rule": "carry", "span": 5}])
    with pytest.raises(ValueError, match="carry5"):
        pst_system_config(config, catalogue)


def test_pst_config_refuses_zero_forecast_weights(catalogue):
    config = _config(rules=[{"rule": "ewmac", "fast_span": 16, "weight": 0.0}])
    with pytest.raises(ValueError, match="forecast weights"):
        pst_system_config(config, catalogue)


def test_pst_config_refuses_overridden_multiplier(catalogue):
    # the export writes the catalogue's multiplier (Pointsize): an override would
    # not reach pysystemtrade, so the config is refused
    config = _config(instruments={"SP500_micro": {"weight": 1.0, "multiplier": 50.0}})
    with pytest.raises(ValueError, match=r"SP500_micro.*multiplier"):
        pst_system_config(config, catalogue)


def test_pst_config_accepts_multiplier_equal_to_catalogue(catalogue):
    same = catalogue.get("SP500_micro").multiplier
    config = _config(instruments={"SP500_micro": {"weight": 1.0, "multiplier": same}})
    assert pst_system_config(config, catalogue)["instrument_weights"] == {
        "SP500_micro": 1.0
    }


def test_pst_config_refuses_instrument_weights_not_summing_to_one(catalogue):
    # pysystemtrade normalises instrument weights to sum to 1; AFTS3 does not
    config = _config(
        instruments={"SP500_micro": {"weight": 0.5}, "GAS_US": {"weight": 0.3}}
    )
    with pytest.raises(ValueError, match="instrument weights sum to 0.8"):
        pst_system_config(config, catalogue)


def test_pst_config_refuses_unknown_instrument(catalogue):
    config = _config(instruments={"NOPE": {"weight": 1.0}})
    with pytest.raises(KeyError, match="NOPE"):
        pst_system_config(config, catalogue)


def test_pst_export_costs_passes_config_overrides():
    config = _config(
        instruments={
            "SP500_micro": {"weight": 0.5, "cost_per_contract": 1.25},
            "GAS_US": {"weight": 0.5},
        }
    )
    assert pst_export_costs(config) == {"SP500_micro": 1.25}


def test_pst_export_costs_are_zero_when_costs_are_off():
    config = _config(
        instruments={
            "SP500_micro": {"weight": 0.5, "cost_per_contract": 1.25},
            "GAS_US": {"weight": 0.5},
        },
        costs_enabled=False,
    )
    assert pst_export_costs(config) == {"SP500_micro": 0.0, "GAS_US": 0.0}


@pytest.mark.parametrize(
    ("changes", "rounded"),
    [
        ({}, False),
        ({"round_positions": True}, True),
        ({"position_management": {"method": "buffering"}}, True),
    ],
)
def test_pst_run_options(changes, rounded):
    assert pst_run_options(_config(**changes)) == {
        "delayfill": False,
        "roundpositions": rounded,
    }
