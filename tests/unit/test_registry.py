import pytest

import afts3.forecasts  # noqa: F401
from afts3.forecasts.registry import get_rule, rule_names


def test_unknown_rule_lists_names():
    with pytest.raises(KeyError, match="ewmac"):
        get_rule("ewmacc")


def test_builtin_rules_registered():
    assert {"ewmac", "carry"} <= set(rule_names())
    e = get_rule("ewmac")
    assert e.params == ("fast_span",) and not e.needs_carry
    c = get_rule("carry")
    assert c.params == ("span",) and c.needs_carry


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
