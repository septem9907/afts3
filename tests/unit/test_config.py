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


RULES_CFG = dict(BASE, rules=[{"rule": "ewmac", "fast_span": 16}])


@pytest.mark.parametrize(
    "changes, match",
    [
        ({"capital": 0}, "capital"),
        ({"idm": 0}, "idm"),
        ({"fdm": 0}, "fdm"),
        ({"vol": {"span": 0}}, "span"),
        ({"vol": {"long_run_years": 0}}, "long_run_years"),
        ({"vol": {"long_run_weight": 1.5}}, "long_run_weight"),
        ({"vol": {"long_run_weight": -0.1}}, "long_run_weight"),
        ({"position_management": {"buffer_fraction": -0.1}}, "buffer_fraction"),
        ({"instruments": {"US10": {"weight": 1, "multiplier": 0}}}, "multiplier"),
        (
            {"instruments": {"US10": {"weight": 1, "cost_per_contract": -1}}},
            "cost_per_contract",
        ),
        ({"rules": [{"rule": "ewmac", "fast_span": 16, "weight": -1}]}, "weight"),
    ],
)
def test_numeric_fields_constrained(changes, match):
    with pytest.raises(ValidationError, match=match):
        StrategyConfig(**{**RULES_CFG, **changes})


def test_zero_costs_and_buffer_allowed():
    cfg = StrategyConfig(
        **{
            **RULES_CFG,
            "instruments": {"US10": {"weight": 1, "cost_per_contract": 0}},
            "position_management": {"buffer_fraction": 0},
        }
    )
    assert cfg.instruments["US10"].cost_per_contract == 0


@pytest.mark.parametrize("risk_target", [20, 0, -0.1])
def test_risk_target_is_a_fraction(risk_target):
    with pytest.raises(ValidationError, match="risk_target is a fraction"):
        StrategyConfig(**{**RULES_CFG, "risk_target": risk_target})
    assert StrategyConfig(**{**RULES_CFG, "risk_target": 1}).risk_target == 1


def test_rule_param_choices_checked():
    with pytest.raises(ValidationError, match=r"fast_span.*\[2, 4, 8, 16, 32, 64\]"):
        RuleSpec(rule="ewmac", fast_span=12)


@pytest.mark.parametrize("value", ["16", 16.5, True])
def test_rule_param_types_checked(value):
    with pytest.raises(ValidationError, match=r"ewmac.*fast_span.*int"):
        RuleSpec(rule="ewmac", fast_span=value)
    with pytest.raises(ValidationError, match=r"carry.*span.*int"):
        RuleSpec(rule="carry", span=value)


def test_fdm_table_must_cover_rule_count():
    rules = [{"rule": "ewmac", "fast_span": s} for s in (2, 4, 8, 16, 32, 64, 64)]
    with pytest.raises(ValidationError, match=r"fdm_table 'trend'.*1, 2, 3, 4, 5, 6"):
        StrategyConfig(**{**BASE, "rules": rules, "fdm_table": "trend"})
    with pytest.raises(ValidationError, match="combined"):
        StrategyConfig(**{**BASE, "rules": rules, "fdm_table": "trend"})
    StrategyConfig(**{**BASE, "rules": rules, "fdm_table": "combined"})
    StrategyConfig(**{**BASE, "rules": rules, "fdm_table": "trend", "fdm": 1.2})
    carry = [{"rule": "carry", "span": s} for s in (5, 20, 60, 120, 240)]
    with pytest.raises(ValidationError, match=r"fdm_table 'carry'.*1, 2, 3, 4"):
        StrategyConfig(**{**BASE, "rules": carry, "fdm_table": "carry"})


def test_with_updates_merges_nested_sections():
    cfg = StrategyConfig(
        **RULES_CFG, position_management={"method": "buffering", "buffer_fraction": 0.2}
    )
    out = cfg.with_updates(position_management={"method": "none"}, costs_enabled=False)
    assert out.position_management.method == "none"
    assert out.position_management.buffer_fraction == 0.2
    assert not out.costs_enabled and cfg.costs_enabled
    assert out.rules == cfg.rules and out.instruments == cfg.instruments


def test_with_updates_replaces_lists_and_validates():
    cfg = StrategyConfig(**RULES_CFG)
    out = cfg.with_updates(rules=[{"rule": "carry", "span": 20}])
    assert [r.rule for r in out.rules] == ["carry"]
    assert out.rules[0].params == {"span": 20}
    with pytest.raises(ValidationError, match="risk_target"):
        cfg.with_updates(risk_target=20)
    with pytest.raises(ValidationError, match="fast_span"):
        cfg.with_updates(rules=[RuleSpec.model_construct(rule="ewmac", fast_span=12)])
    with pytest.raises(ValidationError):
        cfg.with_updates(position_management={"method": "sometimes"})


def test_asset_classes_override_unknown_instrument():
    with pytest.raises(ValueError, match="asset_classes.*ZZZ"):
        StrategyConfig(
            name="x",
            capital=1e6,
            risk_target=0.2,
            instruments={"AAA": {"weight": 1}},
            forecast_mode="none",
            asset_classes={"ZZZ": "Equity"},
        )


TWO = {"US10": {"weight": 0.5}, "US2": {"weight": 0.5}}
OPTIMISED = dict(RULES_CFG, instruments=TWO)


def test_dynamic_optimisation_defaults_and_fields():
    cfg = StrategyConfig(
        **OPTIMISED,
        position_management={
            "method": "dynamic_optimisation",
            "cost_multiplier": 50,
            "tracking_error_buffer": 0.01,
        },
        round_positions=True,
    )
    pm = cfg.position_management
    assert (pm.cost_multiplier, pm.tracking_error_buffer) == (50, 0.01)
    plain = StrategyConfig(**OPTIMISED)
    assert plain.position_management.cost_multiplier == 0
    assert plain.position_management.tracking_error_buffer == 0
    assert plain.round_positions is False


@pytest.mark.parametrize(
    "changes, match",
    [
        ({"instruments": {"US10": {"weight": 1}}}, "position_management.*two"),
        ({"vol": {"use_perc_returns": False}}, "vol.use_perc_returns"),
        ({"vol": {"annualise": False}}, "vol.annualise"),
        ({"position_management": {"cost_multiplier": -1}}, "cost_multiplier"),
        (
            {"position_management": {"tracking_error_buffer": -0.01}},
            "tracking_error_buffer",
        ),
    ],
)
def test_dynamic_optimisation_config_errors(changes, match):
    management = {
        "method": "dynamic_optimisation",
        **changes.get("position_management", {}),
    }
    others = {k: v for k, v in changes.items() if k != "position_management"}
    with pytest.raises(ValidationError, match=match):
        StrategyConfig(**{**OPTIMISED, **others, "position_management": management})


def test_optimiser_settings_are_free_for_other_methods():
    cfg = StrategyConfig(
        **{**RULES_CFG, "vol": {"annualise": False}},
        position_management={"method": "buffering"},
    )
    assert cfg.position_management.method == "buffering"


SYNTH = dict(
    name="rv",
    capital=1e6,
    risk_target=0.1,
    forecast_mode="none",
    instruments={"US10_US5": {"weight": 1}},
    vol={"use_perc_returns": False},
)


def test_synthetic_parses():
    from datetime import date

    cfg = StrategyConfig(
        **SYNTH,
        synthetic={
            "US10_US5": {
                "components": [
                    {"code": "US10", "ratio": -1},
                    {"code": "US5", "ratio": 1.5},
                ],
                "start": "2008-01-01",
            }
        },
    )
    spec = cfg.synthetic["US10_US5"]
    assert spec.pairs == [("US10", -1.0), ("US5", 1.5)]
    assert spec.start == date(2008, 1, 1)
    assert StrategyConfig(**BASE, forecast_mode="none").synthetic == {}


def _comp(*pairs):
    return [{"code": c, "ratio": r} for c, r in pairs]


@pytest.mark.parametrize(
    "synthetic, match",
    [
        ({"S": {"components": _comp(("US10", 1))}}, "components"),
        ({"S": {"components": _comp(("US10", 1), ("US10", 2))}}, "US10"),
        ({"S": {"components": _comp(("US10", 0), ("US5", 1))}}, "ratio"),
        ({"S": {"components": _comp(("US10", float("nan")), ("US5", 1))}}, "ratio"),
        ({"S": {"components": _comp(("US10", float("inf")), ("US5", 1))}}, "ratio"),
        (
            {
                "S": {"components": _comp(("US10", 1), ("US5", 1))},
                "T": {"components": _comp(("S", 1), ("US2", 1))},
            },
            "'S'",
        ),
        ({"S": {"components": _comp(("US10", 1), ("US5", 1)), "extra": 1}}, "extra"),
    ],
)
def test_config_rejects_bad_synthetic(synthetic, match):
    with pytest.raises(ValidationError, match=match):
        StrategyConfig(
            **{**SYNTH, "instruments": {"S": {"weight": 1}}}, synthetic=synthetic
        )


def test_synthetic_requires_price_vol():
    synthetic = {"US10_US5": {"components": _comp(("US10", -1), ("US5", 1.5))}}
    for vol in ({}, {"use_perc_returns": True}):
        with pytest.raises(ValidationError, match="BUG-032.*use_perc_returns: false"):
            StrategyConfig(**{**SYNTH, "vol": vol}, synthetic=synthetic)
    # an ordinary instrument next to an unused definition is not constrained
    StrategyConfig(
        **{**SYNTH, "vol": {}, "instruments": {"US10": {"weight": 1}}},
        synthetic=synthetic,
    )


def test_dynamic_optimisation_cannot_combine_with_a_synthetic():
    # M7: one message, not a vol rule that then contradicts BUG-032
    synthetic = {"US10_US5": {"components": _comp(("US10", -1), ("US5", 1.5))}}
    with pytest.raises(ValidationError, match="dynamic_optimisation.*synthetic"):
        StrategyConfig(
            **{
                **SYNTH,
                "instruments": {"US10_US5": {"weight": 0.5}, "US2": {"weight": 0.5}},
                "position_management": {"method": "dynamic_optimisation"},
            },
            synthetic=synthetic,
        )
