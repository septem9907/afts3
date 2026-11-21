"""Harnesses reproducing the `__main__` blocks of the original chapter scripts.

Each harness returns `(outputs, stats)`. The original modules are imported lazily
(inside the functions) because `run_harness.py` must first chdir into the worktree
of `main` and put it on `sys.path`.

BUG-002: original `chapter1.demeaned_remove_zeros` sets zeros to NaN in place on the
Series it is given. Every returns series is therefore stored in `outputs` first and
`calculate_stats` always receives a `.copy()`.
"""

from __future__ import annotations

import warnings
from collections.abc import Callable

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

WORKAROUNDS: dict[str, list[str]] = {
    "3": [
        "chapter3 __main__ references undefined `instrument_risk_ann_perc[-1]` "
        "(NameError); harness uses `instrument_risk.iloc[-1]`"
    ],
    "2": ["harness uses `current_price.iloc[-1]` for the original `current_price[-1]`"],
    "10@BUG-004": ["BUG-004 fix applied"],
    "11@BUG-004": ["BUG-004 fix applied"],
}


def _plain(series: pd.Series) -> pd.Series:
    """Strip Series subclasses (standardDeviation) and names."""
    return pd.Series(np.asarray(series, dtype=float), index=series.index)


def _stats(returns: pd.Series, **kwargs) -> dict:
    import chapter1

    result = chapter1.calculate_stats(returns.copy(), **kwargs)
    return {k: float(v) for k, v in result.items()}


# --------------------------------------------------------------------------- 1-3


def _sp500_single():
    import chapter1

    data = chapter1.pd_readcsv("sp500.csv").dropna()
    return data.adjusted, data.underlying, pd.Series(1, index=data.index)


def harness_1():
    import chapter1

    adjusted_price, current_price, fx_series = _sp500_single()
    multiplier = 5
    position = pd.Series(1, index=adjusted_price.index)
    capital_required = multiplier * current_price
    perc_return = chapter1.calculate_perc_returns(
        position_contracts_held=position,
        adjusted_price=adjusted_price,
        fx_series=fx_series,
        capital_required=capital_required,
        multiplier=multiplier,
    )
    outputs = {"perc_return": perc_return.copy()}
    stats = {"monthly": _stats(perc_return, at_frequency=chapter1.MONTH)}
    return outputs, stats


def harness_2():
    import chapter1
    import chapter2

    adjusted_price, current_price, fx_series = _sp500_single()
    multiplier = 5
    risk_target_tau = 0.2
    capital = 100000
    instrument_risk = chapter2.calculate_standard_deviation_for_risk_targeting(
        adjusted_price=adjusted_price, current_price=current_price
    )
    position = chapter2.calculate_position_series_given_fixed_risk(
        capital=capital,
        fx=fx_series,
        instrument_risk_ann_perc=instrument_risk,
        risk_target_tau=risk_target_tau,
        multiplier=multiplier,
        current_price=current_price,
    )
    perc_return = chapter1.calculate_perc_returns(
        position_contracts_held=position,
        adjusted_price=adjusted_price,
        fx_series=fx_series,
        capital_required=capital,
        multiplier=multiplier,
    )
    outputs = {"position": position.copy(), "perc_return": perc_return.copy()}
    min_cap = chapter2.calculate_minimum_capital(
        multiplier=multiplier,
        risk_target=risk_target_tau,
        fx=1,
        instrument_risk_ann_perc=instrument_risk,
        price=current_price.iloc[-1],
    )
    stats = {
        "daily": _stats(perc_return),
        "monthly": _stats(perc_return, at_frequency=chapter1.MONTH),
        "extra": {
            "instrument_risk": float(instrument_risk),
            "minimum_capital": float(min_cap),
        },
    }
    return outputs, stats


def harness_3():
    import chapter1
    import chapter2
    import chapter3

    adjusted_price, current_price, fx_series = _sp500_single()
    multiplier = 5
    risk_target_tau = 0.2
    capital = 100000
    instrument_risk = chapter3.standardDeviation(
        adjusted_price=adjusted_price,
        current_price=current_price,
        use_perc_returns=True,
        annualise_stdev=True,
    )
    position = chapter3.calculate_position_series_given_variable_risk(
        capital=capital,
        fx=fx_series,
        instrument_risk=instrument_risk,
        risk_target_tau=risk_target_tau,
        multiplier=multiplier,
    )
    perc_return = chapter1.calculate_perc_returns(
        position_contracts_held=position,
        adjusted_price=adjusted_price,
        fx_series=fx_series,
        capital_required=capital,
        multiplier=multiplier,
    )
    vol = _plain(instrument_risk)
    outputs = {
        "vol": vol,
        "position": position.copy(),
        "perc_return": perc_return.copy(),
    }
    min_cap = chapter2.calculate_minimum_capital(
        multiplier=multiplier,
        risk_target=risk_target_tau,
        fx=1,
        instrument_risk_ann_perc=vol.iloc[-1],
        price=current_price.iloc[-1],
    )
    turnover = chapter3.calculate_turnover(position, average_position=position)
    stats = {
        "daily": _stats(perc_return),
        "extra": {"minimum_capital": float(min_cap), "turnover": float(turnover)},
    }
    return outputs, stats


# -------------------------------------------------------------------------- 4-11

TWO_CODE = dict(
    multipliers=dict(sp500=5, us10=1000),
    capital=1000000,
    weights=dict(sp500=0.5, us10=0.5),
    costs=dict(sp500=0.875, us10=5),
)
CARRY = dict(
    multipliers=dict(sp500=5, gas=10000),
    capital=2000000,
    weights=dict(sp500=0.5, gas=0.5),
    costs=dict(sp500=0.875, gas=15.3),
)
RISK_TARGET_TAU = 0.2
IDM = 1.5


class _Setup:
    """Common set-up shared by the original `__main__` blocks of chapters 4-11."""

    def __init__(self, cfg: dict, with_carry: bool = False):
        import chapter4

        self.cfg = cfg
        if with_carry:
            import chapter10

            adj, cur, self.carry = chapter10.get_data_dict_with_carry()
        else:
            adj, cur = chapter4.get_data_dict()
            self.carry = None
        self.adjusted, self.current = adj, cur
        self.fx = chapter4.create_fx_series_given_adjusted_prices_dict(adj)
        self.std_dev = (
            chapter4.calculate_variable_standard_deviation_for_risk_targeting_from_dict(
                adjusted_prices=adj, current_prices=cur
            )
        )
        self.average_position = (
            chapter4.calculate_position_series_given_variable_risk_for_dict(
                capital=cfg["capital"],
                risk_target_tau=RISK_TARGET_TAU,
                idm=IDM,
                weights=cfg["weights"],
                std_dev_dict=self.std_dev,
                fx_series_dict=self.fx,
                multipliers=cfg["multipliers"],
            )
        )
        self.codes = list(adj.keys())

    def returns_with_costs(self, positions: dict) -> dict:
        import chapter5

        return chapter5.calculate_perc_returns_for_dict_with_costs(
            position_contracts_dict=positions,
            fx_series=self.fx,
            multipliers=self.cfg["multipliers"],
            capital=self.cfg["capital"],
            adjusted_prices=self.adjusted,
            cost_per_contract_dict=self.cfg["costs"],
            std_dev_dict=self.std_dev,
        )

    def collect(
        self,
        position: dict,
        returns: dict,
        buffered: dict | None = None,
        forecast: dict | None = None,
    ):
        import chapter4

        outputs, stats = {}, {}
        agg = chapter4.aggregate_returns(returns)
        for code in self.codes:
            outputs[f"vol__{code}"] = _plain(self.std_dev[code])
            outputs[f"average_position__{code}"] = self.average_position[code].copy()
            outputs[f"position__{code}"] = position[code].copy()
            if buffered is not None:
                outputs[f"buffered_position__{code}"] = buffered[code].copy()
            if forecast is not None:
                outputs[f"forecast__{code}"] = forecast[code].copy()
            outputs[f"perc_return__{code}"] = returns[code].copy()
        outputs["perc_return_agg"] = agg.copy()
        # all outputs saved above; stats get copies (BUG-002)
        for code in self.codes:
            stats[code] = _stats(returns[code])
        stats["aggregate"] = _stats(agg)
        return outputs, stats


def harness_4():
    import chapter4

    s = _Setup(TWO_CODE)
    returns = chapter4.calculate_perc_returns_for_dict(
        position_contracts_dict=s.average_position,
        fx_series=s.fx,
        multipliers=TWO_CODE["multipliers"],
        capital=TWO_CODE["capital"],
        adjusted_prices=s.adjusted,
    )
    return s.collect(position=s.average_position, returns=returns)


def harness_5():
    import chapter5

    s = _Setup(TWO_CODE)
    position = chapter5.calculate_position_dict_with_trend_filter_applied(
        adjusted_prices_dict=s.adjusted,
        average_position_contracts_dict=s.average_position,
    )
    return s.collect(position=position, returns=s.returns_with_costs(position))


def harness_6():
    import chapter6

    s = _Setup(TWO_CODE)
    position = chapter6.calculate_position_dict_with_symmetric_trend_filter_applied(
        adjusted_prices_dict=s.adjusted,
        average_position_contracts_dict=s.average_position,
    )
    return s.collect(position=position, returns=s.returns_with_costs(position))


def _ewmac_forecasts(s: _Setup, fast_span: int) -> dict:
    import chapter7

    return {
        code: chapter7.calculate_forecast_for_ewmac(
            adjusted_price=s.adjusted[code],
            stdev_ann_perc=s.std_dev[code],
            fast_span=fast_span,
        )
        for code in s.codes
    }


def harness_7():
    import chapter7

    s = _Setup(TWO_CODE)
    position = chapter7.calculate_position_dict_with_trend_forecast_applied(
        adjusted_prices_dict=s.adjusted,
        average_position_contracts_dict=s.average_position,
        std_dev_dict=s.std_dev,
        fast_span=64,
    )
    return s.collect(
        position=position,
        returns=s.returns_with_costs(position),
        forecast=_ewmac_forecasts(s, 64),
    )


def harness_8():
    import chapter7
    import chapter8

    s = _Setup(TWO_CODE)
    position = chapter7.calculate_position_dict_with_trend_forecast_applied(
        adjusted_prices_dict=s.adjusted,
        average_position_contracts_dict=s.average_position,
        std_dev_dict=s.std_dev,
        fast_span=16,
    )
    buffered = chapter8.apply_buffering_to_position_dict(
        position_contracts_dict=position,
        average_position_contracts_dict=s.average_position,
    )
    return s.collect(
        position=position,
        returns=s.returns_with_costs(buffered),
        buffered=buffered,
        forecast=_ewmac_forecasts(s, 16),
    )


def harness_9():
    import chapter8
    import chapter9

    s = _Setup(TWO_CODE)
    fast_spans = [16, 32, 64]
    position = chapter9.calculate_position_dict_with_multiple_trend_forecast_applied(
        adjusted_prices_dict=s.adjusted,
        average_position_contracts_dict=s.average_position,
        std_dev_dict=s.std_dev,
        fast_spans=fast_spans,
    )
    forecast = {
        code: chapter9.calculate_combined_ewmac_forecast(
            adjusted_price=s.adjusted[code],
            stdev_ann_perc=s.std_dev[code],
            fast_spans=fast_spans,
        )
        for code in s.codes
    }
    buffered = chapter8.apply_buffering_to_position_dict(
        position_contracts_dict=position,
        average_position_contracts_dict=s.average_position,
    )
    return s.collect(
        position=position,
        returns=s.returns_with_costs(buffered),
        buffered=buffered,
        forecast=forecast,
    )


def harness_10():
    import chapter8
    import chapter10

    s = _Setup(CARRY, with_carry=True)
    carry_spans = [5, 20, 60, 120]
    position = chapter10.calculate_position_dict_with_multiple_carry_forecast_applied(
        adjusted_prices_dict=s.adjusted,
        carry_prices_dict=s.carry,
        std_dev_dict=s.std_dev,
        average_position_contracts_dict=s.average_position,
        carry_spans=carry_spans,
    )
    forecast = {
        code: chapter10.calculate_combined_carry_forecast(
            stdev_ann_perc=s.std_dev[code],
            carry_price=s.carry[code],
            carry_spans=carry_spans,
        )
        for code in s.codes
    }
    buffered = chapter8.apply_buffering_to_position_dict(
        position_contracts_dict=position,
        average_position_contracts_dict=s.average_position,
    )
    return s.collect(
        position=position,
        returns=s.returns_with_costs(buffered),
        buffered=buffered,
        forecast=forecast,
    )


def harness_11():
    import chapter8
    import chapter11

    s = _Setup(CARRY, with_carry=True)
    rule_spec = [
        dict(function="carry", span=5),
        dict(function="carry", span=20),
        dict(function="carry", span=60),
        dict(function="carry", span=120),
        dict(function="ewmac", fast_span=16),
        dict(function="ewmac", fast_span=32),
        dict(function="ewmac", fast_span=64),
    ]
    position = chapter11.calculate_position_dict_with_forecast_applied(
        adjusted_prices_dict=s.adjusted,
        carry_prices_dict=s.carry,
        std_dev_dict=s.std_dev,
        average_position_contracts_dict=s.average_position,
        rule_spec=rule_spec,
    )
    forecast = {
        code: chapter11.calculate_combined_forecast(
            adjusted_price=s.adjusted[code],
            stdev_ann_perc=s.std_dev[code],
            carry_price=s.carry[code],
            rule_spec=rule_spec,
        )
        for code in s.codes
    }
    buffered = chapter8.apply_buffering_to_position_dict(
        position_contracts_dict=position,
        average_position_contracts_dict=s.average_position,
    )
    return s.collect(
        position=position,
        returns=s.returns_with_costs(buffered),
        buffered=buffered,
        forecast=forecast,
    )


def _apply_bug_004_fix() -> None:
    """Monkeypatch chapter10.calculate_smoothed_carry to use ``ewm(span=span)``.

    BUG-004: the original calls ``ewm(span)`` which passes span as ``com``. The
    patched function is the original logic with only the keyword added.
    """
    import chapter10

    def calculate_smoothed_carry(stdev_ann_perc, carry_price, span):
        risk_adj_carry = chapter10.calculate_vol_adjusted_carry(
            stdev_ann_perc=stdev_ann_perc, carry_price=carry_price
        )
        return risk_adj_carry.ewm(span=span).mean()

    chapter10.calculate_smoothed_carry = calculate_smoothed_carry


def _with_bug_004_fix(harness: Callable[[], tuple[dict, dict]]):
    def run() -> tuple[dict, dict]:
        _apply_bug_004_fix()
        return harness()

    return run


HARNESSES: dict[str, Callable[[], tuple[dict, dict]]] = {
    str(i): globals()[f"harness_{i}"] for i in range(1, 12)
}
HARNESSES["10@BUG-004"] = _with_bug_004_fix(harness_10)
HARNESSES["11@BUG-004"] = _with_bug_004_fix(harness_11)
