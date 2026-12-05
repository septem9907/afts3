"""``tools/pst/run_case.py`` checks that need no sibling (it imports pandas lazily)."""

from types import SimpleNamespace

import pandas as pd
import pytest
from tools.pst import run_case

RULES = ["carry5", "ewmac16_64"]
INDEX = pd.bdate_range("2020-01-01", periods=4)


def _weights(columns: dict[str, list[float]]) -> pd.DataFrame:
    return pd.DataFrame(columns, index=INDEX)


def test_check_forecast_weights_accepts_every_configured_rule():
    weights = _weights(
        {"carry5": [0.0, 0.5, 0.5, 0.5], "ewmac16_64": [1, 0.5, 0.5, 0.5]}
    )
    run_case.check_forecast_weights(weights, RULES, "AAA")  # no error


def test_check_forecast_weights_refuses_a_dropped_rule():
    # pysystemtrade drops a rule whose SR cost is above forecast_post_ceiling_cost_SR
    # or NaN (rule_cost <= ceiling is False): its column is missing
    weights = _weights({"ewmac16_64": [1.0, 1.0, 1.0, 1.0]})
    with pytest.raises(ValueError, match=r"AAA.*carry5"):
        run_case.check_forecast_weights(weights, RULES, "AAA")


def test_check_forecast_weights_refuses_an_extra_rule():
    weights = _weights({r: [0.5] * 4 for r in [*RULES, "breakout10"]})
    with pytest.raises(ValueError, match=r"AAA.*breakout10"):
        run_case.check_forecast_weights(weights, RULES, "AAA")


def test_check_forecast_weights_refuses_a_rule_never_weighted():
    # no rule cheap enough: pysystemtrade keeps the columns and sets every weight to 0
    weights = _weights({"carry5": [0.0] * 4, "ewmac16_64": [0.0, 0.0, float("nan"), 0]})
    with pytest.raises(ValueError, match=r"AAA.*never.*carry5.*ewmac16_64"):
        run_case.check_forecast_weights(weights, RULES, "AAA")


def test_stage_outputs_and_main_are_documented():
    for function in (run_case.stage_outputs, run_case.main):
        assert function.__doc__ and "AFTS: new" in function.__doc__
    hints = run_case.stage_outputs.__annotations__
    assert {"system", "code", "rules", "delayfill", "rounded", "return"} <= set(hints)


def test_stage_outputs_checks_the_weights_first():
    # a System whose combination left a rule out: refused before any stage is read
    weights = _weights({"ewmac16_64": [1.0] * 4})
    system = SimpleNamespace(
        combForecast=SimpleNamespace(get_forecast_weights=lambda code: weights)
    )
    with pytest.raises(ValueError, match=r"AAA.*carry5"):
        run_case.stage_outputs(system, "AAA", RULES, False, True)
