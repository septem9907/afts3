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
