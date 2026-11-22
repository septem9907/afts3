import pytest

import afts3.forecasts  # noqa: F401
from afts3.forecasts.registry import get_rule, rule_names


def test_unknown_rule_lists_names():
    with pytest.raises(KeyError, match="ewmac"):
        get_rule("ewmacc")


def test_builtin_rules_registered():
    assert {"ewmac", "carry"} <= set(rule_names())
    e = get_rule("ewmac")
    assert e.params == ("fast_span",) and e.needs == frozenset()
    c = get_rule("carry")
    assert c.params == ("span",) and c.needs == {"carry"}


def test_required_and_defaults():
    e = get_rule("ewmac")
    assert e.required == () and e.defaults == {"fast_span": 64}
    c = get_rule("carry")
    assert c.required == ("span",) and c.defaults == {}


def test_duplicate_registration_raises():
    from afts3.forecasts import registry

    @registry.register("_dup_test")
    def rule_a(inputs):
        return inputs.adjusted_price

    try:
        with pytest.raises(ValueError, match="already registered"):

            @registry.register("_dup_test")
            def rule_b(inputs):
                return inputs.adjusted_price

    finally:
        registry._RULES.pop("_dup_test", None)
    assert "_dup_test" not in rule_names()


def test_rule_entry_records_choices_and_annotations():
    e = get_rule("ewmac")
    assert e.choices == {"fast_span": frozenset({2, 4, 8, 16, 32, 64})}
    assert e.annotations == {"fast_span": int}
    c = get_rule("carry")
    assert c.choices == {} and c.annotations == {"span": int}


def test_register_skips_var_args_and_checks_choice_names():
    from afts3.forecasts import registry

    @registry.register("_varargs_test", choices={"n": [1, 2]})
    def rule(inputs, n: int = 1, *args, **kwargs):
        return inputs.adjusted_price

    try:
        e = get_rule("_varargs_test")
        assert e.params == ("n",) and e.required == ()
        assert e.choices == {"n": frozenset({1, 2})}
    finally:
        registry._RULES.pop("_varargs_test", None)
    with pytest.raises(ValueError, match="nope"):

        @registry.register("_bad_choice_test", choices={"nope": [1]})
        def rule_b(inputs, n: int = 1):
            return inputs.adjusted_price

    assert "_bad_choice_test" not in rule_names()


def test_series_holding_dataclasses_compare_by_identity():
    from afts3.backtest.engine import InstrumentInputs
    from afts3.forecasts.registry import RuleEntry, RuleInputs, Universe
    from afts3.risk.volatility import VolEstimate

    for cls in (RuleEntry, RuleInputs, Universe, InstrumentInputs, VolEstimate):
        assert cls.__eq__ is object.__eq__, cls.__name__


def test_register_rejects_unknown_need():
    from afts3.forecasts import registry

    with pytest.raises(ValueError, match="hourly"):

        @registry.register("_bad_need_test", needs=("hourly",))
        def rule(inputs):
            return inputs.adjusted_price

    assert "_bad_need_test" not in rule_names()


def test_carry_rule_needs_carry():
    assert get_rule("carry").needs == {"carry"}
    assert get_rule("ewmac").needs == frozenset()


def test_universe_peers_in_member_order():
    from afts3.forecasts.registry import RuleInputs, Universe

    members = {c: RuleInputs(None, None, None) for c in "ABC"}  # type: ignore[arg-type]
    universe = Universe(members, {"A": "x", "B": "y", "C": "x"})
    assert universe.peers("C") == ["A", "C"]
    assert universe.peers("B") == ["B"]
