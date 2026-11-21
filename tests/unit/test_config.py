import pytest
from pydantic import ValidationError

from afts3.config.models import RuleSpec, StrategyConfig, load_config

BASE = dict(name="x", capital=1e6, risk_target=0.2, instruments={"US10": {"weight": 1}})


def test_config_errors_are_helpful():
    with pytest.raises(ValidationError, match="ewmac"):
        StrategyConfig(**BASE, rules=[{"rule": "ewmacc", "fast_span": 16}])
    with pytest.raises(ValidationError, match="rules"):
        StrategyConfig(**BASE)
    with pytest.raises(ValidationError, match="weight"):
        StrategyConfig(
            **{**BASE, "instruments": {"US10": {"weight": -1}}}, forecast_mode="none"
        )


def test_rule_params_checked_against_registry():
    with pytest.raises(ValidationError, match="slow_span"):
        RuleSpec(rule="ewmac", fast_span=16, slow_span=64)
    with pytest.raises(ValidationError, match="span"):
        RuleSpec(rule="carry")
    spec = RuleSpec(rule="ewmac", weight=0.5, fast_span=16)
    assert spec.params == {"fast_span": 16} and spec.weight == 0.5


def test_rules_forbidden_unless_rules_mode():
    with pytest.raises(ValidationError, match="rules"):
        StrategyConfig(
            **BASE, forecast_mode="none", rules=[{"rule": "ewmac", "fast_span": 16}]
        )


def test_extra_keys_forbidden_and_defaults():
    with pytest.raises(ValidationError):
        StrategyConfig(**BASE, forecast_mode="none", bogus=1)
    cfg = StrategyConfig(**BASE, forecast_mode="none")
    assert cfg.fdm == "auto" and cfg.position_management.method == "none"
    assert cfg.vol.span == 32 and cfg.costs_enabled


def test_mixed_rule_weights_rejected():
    with pytest.raises(ValidationError, match="weight"):
        StrategyConfig(
            **BASE,
            rules=[
                {"rule": "ewmac", "fast_span": 16, "weight": 0.5},
                {"rule": "ewmac", "fast_span": 32},
            ],
        )


def test_load_config_yaml(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text(
        "name: t\ncapital: 1000000\nrisk_target: 0.2\nforecast_mode: rules\n"
        "instruments:\n  US10: {weight: 1.0}\n"
        "rules:\n  - {rule: ewmac, fast_span: 16}\n"
    )
    cfg = load_config(p)
    assert cfg.rules[0].params == {"fast_span": 16}


def test_load_config_invalid_yaml_is_value_error(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text("name: [unclosed\n")
    with pytest.raises(ValueError, match="invalid YAML"):
        load_config(p)
