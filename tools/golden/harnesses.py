"""Harnesses reproducing the `__main__` blocks of the original chapter scripts.

Each harness returns `(outputs, stats)`. The original modules are imported lazily
(inside the functions) because `run_harness.py` must first chdir into the worktree
of the tag `originals` and put it on `sys.path`.

BUG-002: original `chapter1.demeaned_remove_zeros` sets zeros to NaN in place on the
Series it is given. Every returns series is therefore stored in `outputs` first and
`calculate_stats` always receives a `.copy()`.
"""

from __future__ import annotations

import sys
import warnings
from collections.abc import Callable

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

# BUG-014: the text below is recorded verbatim in the fixtures' meta.workarounds.
SCIPY_DISTANCE = (
    "`scipy.cluster.hierarchy.distance` no longer exists, so the original's bare "
    "`except` silently falls back to the arbitrary split; harness restores "
    "`sch.distance = scipy.spatial.distance`"
)

BUG_010_FX = (
    "BUG-010: `eur_fx.csv` dates normalised to midnight (last row per day) before "
    "the original aligns them (the original cannot parse the 23:00 rows under "
    "pandas 2); `chapter4.get_fx_prices` is patched, the original's alignment in "
    "`create_fx_series_given_adjusted_prices` is unchanged"
)

IGNORE_NA = (
    "pandas rejects `ewm(...).corr(..., ignore_na=True)`; harness drops the "
    "`ignore_na` kwarg from `.corr` (ewm itself still gets ignore_na=True)"
)

CH20_GLOBAL = (
    "module global chapter20 reads but defines only in its `__main__` is set on the "
    "module: `asset_class_groupings = dict(bonds=['us2', 'us10'], "
    "stocks=['sp500', 'eurostx'])`"
)

BUG_017_FIX = (
    "BUG-017 fix applied (`chapter20.calculate_forecast_from_function` forwards the "
    "rule dict's `scalar` into the rule function and does not multiply again)"
)

CH22_GLOBAL = CH20_GLOBAL.replace("chapter20", "chapter22")

BUG_019_FIX = (
    "BUG-019 fix applied (`chapter22.calculate_forecast_for_value` smooths with "
    "`ewm(span=smooth, min_periods=1)` instead of the positional `com`)"
)

RV_LABEL = (
    "the originals' synthetic names (`1.5us10_us5`, `1.5US2/US5/0.25US10`) contain "
    "`/` or are not the port's codes, and a name with `/` cannot be a fixture file "
    "name: the harness passes the port's synthetic code (`US10_US5`, `US5_US2_US10`, "
    "`VIX123`, `VIX12`) as `rv_instrument_name` (a label only)"
)

BUG_004_RV = (
    "BUG-004 fix applied (chapter10.calculate_smoothed_carry is patched; chapter11 "
    "reads it from chapter10's module globals)"
)

BUG_032_FIX = (
    "BUG-032 fix applied (`use_perc_returns=False` for the VIX12 vol, as "
    "`chapter30.py:78` passes for the triplet)"
)

WORKAROUNDS: dict[str, list[str]] = {
    "3": [
        "chapter3 __main__ references undefined `instrument_risk_ann_perc[-1]` "
        "(NameError); harness uses `instrument_risk.iloc[-1]`"
    ],
    "2": ["harness uses `current_price.iloc[-1]` for the original `current_price[-1]`"],
    "12": [
        "BUG-003: chapter12 __main__ passes stale price kwargs the functions no "
        "longer accept (TypeError): `current_prices=` at chapter12.py:182 and "
        "`current_prices_dict=` at chapter12.py:195 and 212; harness drops them"
    ],
    "13": [
        "module globals chapter13 reads but defines only in `__main__` are set on the "
        "module: `APPLY_VOL_REGIME_TO_EWMAC = True`, "
        "`APPLY_VOL_REGIME_TO_CARRY = False`"
    ],
    "13@BUG-004+BUG-016": [
        "module globals chapter13 reads but defines only in `__main__` are set on the "
        "module: `APPLY_VOL_REGIME_TO_EWMAC = True`, "
        "`APPLY_VOL_REGIME_TO_CARRY = False`",
        "BUG-004 fix applied (chapter10.calculate_smoothed_carry is patched; "
        "chapter13 imports it by name, so its namespace is patched too)",
        "BUG-016 fix applied (`get_attenuation(stdev_ann_perc)`)",
    ],
    "17": [],
    "18": [BUG_010_FX],
    "19": [BUG_010_FX],
    "20": [BUG_010_FX, CH20_GLOBAL],
    "20@BUG-004": [
        BUG_010_FX,
        CH20_GLOBAL,
        "BUG-004 fix applied (chapter10.calculate_smoothed_carry is patched; "
        "chapter20 imports calculate_forecast_for_carry, which reads it from "
        "chapter10's module globals)",
    ],
    "20@BUG-004+BUG-018": [
        BUG_010_FX,
        CH20_GLOBAL,
        "BUG-004 fix applied (chapter10.calculate_smoothed_carry is patched; "
        "chapter20 imports calculate_forecast_for_carry, which reads it from "
        "chapter10's module globals)",
        "BUG-018 fix applied (`relative_carry` differences the smoothed "
        "vol-adjusted carry against its class median; the runner's x50 and the "
        "combined cap at +-20 follow unchanged; `span` forwarded to the median)",
    ],
    "21": [],
    "22": [BUG_010_FX, CH22_GLOBAL],
    "22@BUG-017+BUG-019": [BUG_010_FX, CH22_GLOBAL, BUG_017_FIX, BUG_019_FIX],
    "23": [BUG_010_FX],
    "23@BUG-017": [BUG_010_FX, BUG_017_FIX],
    "24": [BUG_010_FX],
    "24@BUG-017": [BUG_010_FX, BUG_017_FIX],
    "15": [],
    "15@BUG-004": [
        "BUG-004 fix applied (the inline `ewm(span)` of chapter15 `__main__` becomes "
        "`ewm(span=span)`; the harness reproduces `__main__`)"
    ],
    "16": [
        "chapter16 has no functions: the harness reproduces its `__main__` (trend "
        "leg, carry leg, allocation); the dead `rolling(...).mean()` line, which the "
        "original overwrites, is omitted"
    ],
    "16@BUG-004+BUG-005+BUG-020": [
        "chapter16 has no functions: the harness reproduces its `__main__` (the dead "
        "`rolling(...).mean()` line, which the original overwrites, is omitted)",
        "BUG-004 fix applied (chapter10.calculate_smoothed_carry is patched; "
        "chapter11 imports calculate_forecast_for_carry, which reads it from "
        "chapter10's module globals)",
        "BUG-005 fix applied (`ewm(span=30)`)",
        "BUG-020 fix applied (smoothed weighting lagged one day with `.shift(1)`)",
    ],
    "10@BUG-004": ["BUG-004 fix applied"],
    "11@BUG-004": ["BUG-004 fix applied"],
    "25": [BUG_010_FX, IGNORE_NA],
    "25-costs-buffering": [BUG_010_FX, IGNORE_NA],
    "tactic4": [],
    "tactic4@BUG-004": ["BUG-004 fix applied"],
    "correlation": [IGNORE_NA],
    "28": [RV_LABEL],
    "28@BUG-004": [RV_LABEL, BUG_004_RV],
    "29": [RV_LABEL],
    "29@BUG-004": [RV_LABEL, BUG_004_RV],
    "30": [RV_LABEL],
    "30@BUG-004": [RV_LABEL, BUG_004_RV],
    "30-spread": [RV_LABEL],
    "30-spread@BUG-004+BUG-032": [RV_LABEL, BUG_004_RV, BUG_032_FIX],
    "4-handcrafting": ["PYTHONHASHSEED=0 (BUG-013)", SCIPY_DISTANCE],
    "4-selection": ["PYTHONHASHSEED=0 (BUG-013)", SCIPY_DISTANCE],
    "4-selection@BUG-012": [
        "PYTHONHASHSEED=0 (BUG-013)",
        SCIPY_DISTANCE,
        "BUG-012 fix applied",
    ],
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
FOUR_CODE = dict(
    multipliers=dict(sp500=5, eurostx=10, us10=1000, us2=2000),
    capital=2000000,
    weights=dict(sp500=0.25, eurostx=0.25, us10=0.25, us2=0.25),
    costs=dict(sp500=0.875, eurostx=6.8, us10=9.5, us2=5.5),
)
ASSET_CLASS_GROUPINGS = dict(bonds=["us2", "us10"], stocks=["sp500", "eurostx"])
RISK_TARGET_TAU = 0.2
IDM = 1.5


class _Setup:
    """Common set-up shared by the original `__main__` blocks of chapters 4-11."""

    def __init__(
        self, cfg: dict, with_carry: bool = False, idm: float = IDM, codes=None
    ):
        import chapter4

        self.cfg = cfg
        if with_carry:
            import chapter10

            adj, cur, self.carry = chapter10.get_data_dict_with_carry(codes)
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
                idm=idm,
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


def _buffered_carry_recipe(cfg: dict, codes=None):
    """Chapter 11 ``__main__`` (carry + EWMAC, buffering, costs); 11 and tactic 4."""
    import chapter8
    import chapter11

    s = _Setup(cfg, with_carry=True, codes=codes)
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


def harness_11():
    return _buffered_carry_recipe(CARRY)


TACTIC4 = dict(
    multipliers=dict(sp500=5, us10=1000),
    capital=2000000,
    weights=dict(sp500=0.5, us10=0.5),
    costs=dict(sp500=0.875, us10=5),
)


def harness_tactic4():
    """`tactic4.py` `__main__`: chapter 11 recipe on sp500 and us10 (us10 cost 5)."""
    return _buffered_carry_recipe(TACTIC4, codes=["sp500", "us10"])


def harness_12():
    import chapter8
    import chapter12

    s = _Setup(TWO_CODE)
    fast_spans = [2, 4, 8, 16, 32, 64]
    position = chapter12.calculate_position_dict_with_multiple_trend_forecast_applied_and_adjustment(  # noqa: E501
        adjusted_prices_dict=s.adjusted,
        average_position_contracts_dict=s.average_position,
        std_dev_dict=s.std_dev,
        fast_spans=fast_spans,
    )
    forecast = {
        code: chapter12.calculate_combined_ewmac_forecast_and_adjustment(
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
    # the original prints calculate_stats(perc_return_dict["us10"]): stats["us10"]
    return s.collect(
        position=position,
        returns=s.returns_with_costs(buffered),
        buffered=buffered,
        forecast=forecast,
    )


def harness_14():
    import chapter8
    import chapter11
    import chapter14

    s = _Setup(CARRY, with_carry=True)
    synthetic = chapter14.calculate_synthetic_spot_dict(
        s.adjusted, carry_prices_dict=s.carry
    )
    rule_spec = [dict(function="ewmac", fast_span=f) for f in (16, 32, 64)]
    position = chapter11.calculate_position_dict_with_forecast_applied(
        adjusted_prices_dict=synthetic,
        carry_prices_dict=s.carry,
        std_dev_dict=s.std_dev,
        average_position_contracts_dict=s.average_position,
        rule_spec=rule_spec,
    )
    forecast = {
        code: chapter11.calculate_combined_forecast(
            adjusted_price=synthetic[code],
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


def _apply_bug_010_workaround() -> None:
    """Normalise ``eur_fx.csv`` dates to midnight (last row per day) before alignment.

    BUG-010: from 2019-10-24 the EUR rows are stamped 23:00, so the original's exact
    ``reindex(...).ffill()`` finds no FX row and ``pd_readcsv`` cannot parse them
    under pandas >= 2. The patched ``get_fx_prices`` mirrors ``afts3.data.convert``;
    the original's alignment in ``create_fx_series_given_adjusted_prices`` is
    unchanged. Reusable by every recipe holding EUROSTX (18-20, 22-24).
    """
    import chapter4

    def get_fx_prices(currency: str) -> pd.Series:
        raw = pd.read_csv(f"{currency}_fx.csv")
        stamps = pd.to_datetime(raw["index"], format="mixed").dt.normalize()
        series = pd.Series(raw["price"].to_numpy(), index=pd.DatetimeIndex(stamps))
        return series[~series.index.duplicated(keep="last")]

    chapter4.get_fx_prices = get_fx_prices


def _universe_setup() -> _Setup:
    """The four-instrument set-up of the chapter 18-24 ``__main__`` blocks."""
    _apply_bug_010_workaround()
    return _Setup(
        FOUR_CODE,
        with_carry=True,
        idm=2,
        codes=["sp500", "eurostx", "us10", "us2"],
    )


def _forecast_recipe(s: _Setup, prices: dict):
    """Chapter 17-19 tail: EWMAC 16/32/64 on ``prices``, buffering, costs."""
    import chapter8
    import chapter11

    rule_spec = [dict(function="ewmac", fast_span=f) for f in (16, 32, 64)]
    position = chapter11.calculate_position_dict_with_forecast_applied(
        adjusted_prices_dict=prices,
        carry_prices_dict=s.carry,
        std_dev_dict=s.std_dev,
        average_position_contracts_dict=s.average_position,
        rule_spec=rule_spec,
    )
    forecast = {
        code: chapter11.calculate_combined_forecast(
            adjusted_price=prices[code],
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


def harness_17():
    import chapter17

    s = _Setup(CARRY, with_carry=True)
    prices = chapter17.calculate_normalised_price_dict(
        adjusted_prices_dict=s.adjusted, std_dev_dict=s.std_dev
    )
    return _forecast_recipe(s, prices)


def harness_18():
    import chapter17
    import chapter18

    s = _universe_setup()
    normalised = chapter17.calculate_normalised_price_dict(
        adjusted_prices_dict=s.adjusted, std_dev_dict=s.std_dev
    )
    prices = chapter18.calculate_asset_class_price_dict(
        normalised_price_dict=normalised,
        asset_class_groupings=ASSET_CLASS_GROUPINGS,
    )
    return _forecast_recipe(s, prices)


def harness_19():
    import chapter19

    s = _universe_setup()
    prices = chapter19.calculate_relative_price_dict(
        adjusted_prices_dict=s.adjusted,
        std_dev_dict=s.std_dev,
        asset_class_groupings=ASSET_CLASS_GROUPINGS,
    )
    return _forecast_recipe(s, prices)


def _chapter20_setup() -> tuple[_Setup, list]:
    """Chapter 20 set-up: the four-instrument universe and the rule list."""
    import chapter20

    # module global chapter20 reads but defines only in its __main__
    chapter20.asset_class_groupings = ASSET_CLASS_GROUPINGS
    s = _universe_setup()
    rules = [dict(function=chapter20.relative_carry, span=90, scalar=50)]
    return s, rules


def _apply_bug_018_fix() -> None:
    """Monkeypatch chapter20.relative_carry to difference the smoothed carry.

    BUG-018: the original differences two forecasts that are already x30 scaled and
    capped at +-20 and the runner then multiplies by 50. The patched function
    returns own smoothed vol-adjusted carry minus the class median of the same
    (zeros -> NaN as in the original); the runner's x50 and the combined cap at
    +-20 then give 50 x difference, capped. The span is forwarded to the median.
    """
    import chapter10
    import chapter18
    import chapter20

    def median_smoothed(instrument_code, std_dev_dict, carry_prices_dict, span):
        asset_class = chapter18.get_asset_class_for_instrument(
            instrument_code, asset_class_groupings=chapter20.asset_class_groupings
        )
        members = chapter20.asset_class_groupings[asset_class]
        smoothed = [
            chapter10.calculate_smoothed_carry(
                stdev_ann_perc=std_dev_dict[code],
                carry_price=carry_prices_dict[code],
                span=span,
            )
            for code in members
        ]
        return pd.concat(smoothed, axis=1).median(axis=1)

    def relative_carry(
        instrument_code, adjusted_prices_dict, std_dev_dict, carry_prices_dict, span=90
    ):
        smoothed = chapter10.calculate_smoothed_carry(
            stdev_ann_perc=std_dev_dict[instrument_code],
            carry_price=carry_prices_dict[instrument_code],
            span=span,
        )
        median = median_smoothed(instrument_code, std_dev_dict, carry_prices_dict, span)
        relative = smoothed - median.reindex(smoothed.index).ffill()
        relative[relative == 0] = np.nan
        return relative

    chapter20.relative_carry = relative_carry


def _runner_recipe(s: _Setup, rules: list):
    """Tail of the chapter 20-24 ``__main__`` blocks: the chapter20 rule runner."""
    import chapter8
    import chapter20

    position = chapter20.calculate_position_dict_with_forecast_from_function_applied(
        adjusted_prices_dict=s.adjusted,
        carry_prices_dict=s.carry,
        std_dev_dict=s.std_dev,
        average_position_contracts_dict=s.average_position,
        list_of_rules=rules,
    )
    forecast = {
        code: chapter20.calculate_combined_forecast_from_functions(
            instrument_code=code,
            adjusted_prices_dict=s.adjusted,
            std_dev_dict=s.std_dev,
            carry_prices_dict=s.carry,
            list_of_rules=rules,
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


def harness_20():
    s, rules = _chapter20_setup()
    return _runner_recipe(s, rules)


def harness_20_bug_018():
    _apply_bug_018_fix()
    return harness_20()


def harness_13():
    import chapter8
    import chapter13

    # module globals read by chapter13 but defined only in its __main__
    chapter13.APPLY_VOL_REGIME_TO_EWMAC = True
    chapter13.APPLY_VOL_REGIME_TO_CARRY = False

    s = _Setup(CARRY, with_carry=True)
    rule_spec = [
        dict(function="carry", span=60),
        dict(function="ewmac", fast_span=16),
        dict(function="ewmac", fast_span=32),
        dict(function="ewmac", fast_span=64),
    ]
    position = chapter13.calculate_position_dict_with_forecast_and_vol_scalar_applied(
        adjusted_prices_dict=s.adjusted,
        carry_prices_dict=s.carry,
        std_dev_dict=s.std_dev,
        average_position_contracts_dict=s.average_position,
        rule_spec=rule_spec,
    )
    forecast = {
        code: chapter13.calculate_combined_forecast_with_vol_scalar_applied(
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


def _notional_year_timestamps(series: pd.Series) -> pd.Series:
    """Series indexed by 2001 `datetime.date` objects -> DatetimeIndex of Timestamps."""
    out = _plain(series)
    out.index = pd.DatetimeIndex([pd.Timestamp(d) for d in series.index])
    return out


def harness_15(ewm_span_fixed: bool = False):
    import chapter10
    import chapter15
    from chapter4 import (
        calculate_variable_standard_deviation_for_risk_targeting_from_dict,
    )

    adjusted_prices_dict, current_prices_dict, carry_prices_dict = (
        chapter10.get_data_dict_with_carry(["eurostx"])
    )
    std_dev_dict = calculate_variable_standard_deviation_for_risk_targeting_from_dict(
        adjusted_prices=adjusted_prices_dict, current_prices=current_prices_dict
    )
    stdev_ann_perc = std_dev_dict["eurostx"]
    carry_price = carry_prices_dict["eurostx"]
    rolls_per_year = 4

    original_raw_carry = chapter10.calculate_vol_adjusted_carry(
        stdev_ann_perc=stdev_ann_perc, carry_price=carry_price
    )
    seasonally_adj_carry = chapter15.calculate_seasonally_adjusted_carry(
        original_raw_carry=original_raw_carry, rolls_per_year=rolls_per_year
    )
    # intermediates of the same calculation, for the golden outputs
    average_seasonal = chapter15.calculate_average_seasonal(original_raw_carry)
    shifted = chapter15.calculate_shifted_avg_seasonal(
        average_seasonal=average_seasonal, rolls_per_year=rolls_per_year
    )

    span = 20  ## for example
    if ewm_span_fixed:
        smooth_carry = seasonally_adj_carry.ewm(span=span).mean()  # BUG-004 fixed
    else:
        smooth_carry = seasonally_adj_carry.ewm(span).mean()  # BUG-004: com=span
    scaled_carry = smooth_carry * 30
    capped_carry = scaled_carry.clip(-20, 20)

    outputs = {
        "vol_adjusted_carry": _plain(original_raw_carry),
        "average_seasonal": _notional_year_timestamps(average_seasonal),
        "shifted_average_seasonal": _notional_year_timestamps(shifted),
        "seasonally_adjusted_carry": _plain(seasonally_adj_carry),
        "capped_carry": _plain(capped_carry),
    }
    stats = {"extra": {"n_days": float(len(original_raw_carry))}}
    return outputs, stats


def harness_16(fixed: bool = False):
    """Chapter 16 `__main__`: trend and carry legs, then dynamic allocation.

    ``fixed`` applies BUG-005 (``ewm(span=30)``) and BUG-020 (weight lagged one
    day); the BUG-004 fix is patched in by ``_with_bug_004_fix``.
    """
    import chapter4
    import chapter8
    import chapter11
    from chapter1 import BUSINESS_DAYS_IN_YEAR

    s = _Setup(CARRY, with_carry=True)

    def leg(rule_spec: list) -> pd.Series:
        position = chapter11.calculate_position_dict_with_forecast_applied(
            adjusted_prices_dict=s.adjusted,
            carry_prices_dict=s.carry,
            std_dev_dict=s.std_dev,
            average_position_contracts_dict=s.average_position,
            rule_spec=rule_spec,
        )
        buffered = chapter8.apply_buffering_to_position_dict(
            position_contracts_dict=position,
            average_position_contracts_dict=s.average_position,
        )
        return chapter4.aggregate_returns(s.returns_with_costs(buffered))

    ewmac = leg([dict(function="ewmac", fast_span=f) for f in (16, 32, 64)])
    carry = leg([dict(function="carry", span=n) for n in (5, 20, 60, 120)])

    relative_performance = ewmac - carry
    rolling_12_month = (
        relative_performance.rolling(BUSINESS_DAYS_IN_YEAR).sum() / RISK_TARGET_TAU
    )
    raw_weighting = 0.5 + rolling_12_month / 2
    clipped_weighting = raw_weighting.clip(lower=0, upper=1)
    if fixed:
        smoothed_weighting = clipped_weighting.ewm(span=30).mean().shift(1)
    else:
        smoothed_weighting = clipped_weighting.ewm(30).mean()  # BUG-005, BUG-020
    weighted_portfolio = ewmac * 0.6 * smoothed_weighting + carry * 0.4 * (
        1 - smoothed_weighting
    )

    outputs = {
        "perc_return_agg_trend": ewmac.copy(),
        "perc_return_agg_carry": carry.copy(),
        "allocation_weight": smoothed_weighting.copy(),
        "perc_return_allocated": weighted_portfolio.copy(),
    }
    stats = {
        "trend": _stats(ewmac),
        "carry": _stats(carry),
        "allocated": _stats(weighted_portfolio),
    }
    return outputs, stats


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

    original = chapter10.calculate_smoothed_carry
    chapter10.calculate_smoothed_carry = calculate_smoothed_carry
    # modules that did `from chapter10 import calculate_smoothed_carry` earlier
    for module in list(sys.modules.values()):
        if getattr(module, "calculate_smoothed_carry", None) is original:
            module.calculate_smoothed_carry = calculate_smoothed_carry


def _apply_bug_016_fix() -> None:
    """Monkeypatch chapter13.apply_vol_regime_to_forecast to measure vol, not forecast.

    BUG-016: the original calls ``get_attenuation(scaled_forecast)`` and ignores
    its ``stdev_ann_perc`` argument.
    """
    import chapter13

    def apply_vol_regime_to_forecast(scaled_forecast, stdev_ann_perc):
        smoothed_vol_attenuation = chapter13.get_attenuation(stdev_ann_perc)
        return scaled_forecast * smoothed_vol_attenuation

    chapter13.apply_vol_regime_to_forecast = apply_vol_regime_to_forecast


def _with_bug_004_fix(harness: Callable[[], tuple[dict, dict]]):
    def run() -> tuple[dict, dict]:
        _apply_bug_004_fix()
        return harness()

    return run


def _with_bug_016_fix(harness: Callable[[], tuple[dict, dict]]):
    def run() -> tuple[dict, dict]:
        import chapter13  # noqa: F401  (loaded after the BUG-004 patch is applied)

        _apply_bug_016_fix()
        return harness()

    return run


# ------------------------------------------------- 21, 23, 24 (breakout, accel, skew)


def harness_21():
    import chapter21

    cfg = dict(
        multipliers=dict(sp500=5, us10=1000),
        capital=2000000,
        weights=dict(sp500=0.5, us10=0.5),
        costs=dict(sp500=0.875, us10=9.5),
    )
    s = _Setup(cfg, with_carry=True, idm=1.3, codes=["sp500", "us10"])
    rules = [
        dict(function=chapter21.breakout, scalar=0.6, horizon=10),
        dict(function=chapter21.breakout, scalar=0.67, horizon=20),
        dict(function=chapter21.breakout, scalar=0.7, horizon=40),
        dict(function=chapter21.breakout, scalar=0.73, horizon=80),
        dict(function=chapter21.breakout, scalar=0.74, horizon=160),
        dict(function=chapter21.breakout, scalar=0.74, horizon=320),
    ]
    return _runner_recipe(s, rules)


def harness_22():
    import chapter22

    # module global chapter22 reads but defines only in its __main__
    chapter22.asset_class_groupings = ASSET_CLASS_GROUPINGS
    s = _universe_setup()
    rules = [dict(function=chapter22.value, horizon_years=5, scalar=7.27)]
    return _runner_recipe(s, rules)


def _apply_bug_019_fix() -> None:
    """Monkeypatch chapter22.calculate_forecast_for_value to smooth with ``span``.

    BUG-019: the original's ``ewm(smooth, ...)`` passes ``smooth`` as ``com``; the
    sibling rules (chapters 21, 24) use ``span``. Everything else is unchanged.
    """
    import chapter22
    from chapter1 import BUSINESS_DAYS_IN_YEAR

    def calculate_forecast_for_value(
        relative_price, horizon_years, smooth=32, scalar=7.27
    ):
        horizon_days = BUSINESS_DAYS_IN_YEAR * horizon_years
        outperformance = (relative_price - relative_price.shift(horizon_days)) / (
            horizon_days
        )
        forecast = -outperformance
        return forecast.ewm(span=smooth, min_periods=1).mean() * scalar

    chapter22.calculate_forecast_for_value = calculate_forecast_for_value


def harness_22_fixed():
    _apply_bug_017_fix()
    _apply_bug_019_fix()
    return harness_22()


def harness_23():
    import chapter23

    s = _universe_setup()
    rules = [
        dict(function=chapter23.accel, fast_span=16, scalar=1.87),
        dict(function=chapter23.accel, fast_span=16, scalar=1.90),
        dict(function=chapter23.accel, fast_span=32, scalar=1.98),
        dict(function=chapter23.accel, fast_span=64, scalar=2.05),
    ]
    return _runner_recipe(s, rules)


def harness_24():
    import chapter24

    s = _universe_setup()
    rules = [
        dict(function=chapter24.skew, horizon=60, scalar=33.3),
        dict(function=chapter24.skew, horizon=120, scalar=37.2),
        dict(function=chapter24.skew, horizon=240, scalar=39.2),
    ]
    return _runner_recipe(s, rules)


def _apply_bug_017_fix() -> None:
    """Monkeypatch the chapter20 runner to forward the rule's scalar into the rule.

    BUG-017: the original pops ``scalar`` from the rule dict, never passes it on and
    multiplies the rule's result by it, so rules with a default scalar (accel 7.27,
    skew 33.3) scale twice. The patched runner forwards ``scalar`` to the rule
    function and does not multiply again (breakout's result is unchanged).
    """
    from copy import copy

    import chapter20

    def calculate_forecast_from_function(
        instrument_code, adjusted_prices_dict, std_dev_dict, carry_prices_dict, rule
    ):
        rule_copy = copy(rule)
        rule_function = rule_copy.pop("function")
        return rule_function(
            instrument_code=instrument_code,
            adjusted_prices_dict=adjusted_prices_dict,
            std_dev_dict=std_dev_dict,
            carry_prices_dict=carry_prices_dict,
            **rule_copy,
        )

    original = chapter20.calculate_forecast_from_function
    chapter20.calculate_forecast_from_function = calculate_forecast_from_function
    for module in list(sys.modules.values()):
        if getattr(module, "calculate_forecast_from_function", None) is original:
            module.calculate_forecast_from_function = calculate_forecast_from_function


def _with_bug_017_fix(harness: Callable[[], tuple[dict, dict]]):
    def run() -> tuple[dict, dict]:
        _apply_bug_017_fix()
        return harness()

    return run


# ------------------------------------------------------- correlation, chapter 4 (M2)

CORRELATION_CODES = ["sp500", "eurostx", "us10", "us2"]


def _apply_ignore_na_workaround() -> None:
    """Drop the rejected ``ignore_na`` kwarg from ``ewm(...).corr`` (MIG-001)."""
    import correlation_estimate

    def calculate_exponential_correlations(weekly_df_of_percentage_returns):
        return weekly_df_of_percentage_returns.ewm(
            span=25, min_periods=3, ignore_na=True
        ).corr(pairwise=True)

    correlation_estimate.calculate_exponential_correlations = (
        calculate_exponential_correlations
    )


def harness_correlation():
    import chapter4
    import chapter10
    import correlation_estimate

    _apply_ignore_na_workaround()
    adjusted, current, _carry = chapter10.get_data_dict_with_carry(CORRELATION_CODES)
    std_dev = (
        chapter4.calculate_variable_standard_deviation_for_risk_targeting_from_dict(
            adjusted_prices=adjusted, current_prices=current
        )
    )
    weekly = correlation_estimate.get_weekly_df_of_percentage_returns(
        adjusted_prices_dict=adjusted, current_prices_dict=current
    )
    cov_list = correlation_estimate.calculate_covariance_matrices(
        adjusted_prices_dict=adjusted,
        std_dev_dict=std_dev,
        current_prices_dict=current,
    )
    names = sorted(adjusted.keys())
    pairs = [(a, b) for i, a in enumerate(names) for b in names[i:]]
    frames = [c.as_df() for c in cov_list.cov_list]
    flat = pd.DataFrame(
        {f"{a}__{b}": [float(f.loc[a, b]) for f in frames] for a, b in pairs},
        index=pd.DatetimeIndex(cov_list.fit_dates),
    )
    outputs = {
        "weekly_returns": weekly[list(adjusted.keys())].copy(),
        "covariance_flat": flat,
    }
    return outputs, {"extra": {"n_fit_dates": len(cov_list.fit_dates)}}


def _apply_scipy_distance_workaround() -> None:
    """Restore ``sch.distance`` so the original clusters (BUG-014)."""
    import chapter4_handcrafting as hc
    from scipy.spatial import distance

    hc.sch.distance = distance


def harness_4_handcrafting():
    import chapter1
    import chapter4_handcrafting as hc

    _apply_scipy_distance_workaround()

    splits: list = []
    original = hc.cluster_correlation_matrix

    def recording(corr_matrix, cluster_size=2):
        result = original(corr_matrix, cluster_size=cluster_size)
        splits.append(result)
        return result

    hc.cluster_correlation_matrix = recording
    all_returns = chapter1.pd_readcsv("example_instrument_returns.csv")
    corr_matrix = hc.correlationEstimate(all_returns.corr())
    weights = hc.handcraftPortfolio(corr_matrix).weights()
    series = pd.Series(dict(weights), dtype=float).sort_index()
    rows = [("|".join(c[0]), "|".join(c[1])) for c in splits]
    frame = pd.DataFrame(rows, columns=["first", "second"])
    return {"weights": series, "splits": frame}, {"extra": {"n_splits": len(rows)}}


def _selection_steps() -> pd.DataFrame:
    import chapter1
    import chapter4_static_instrument_selection as sel
    from chapter4_handcrafting import correlationEstimate

    _apply_scipy_distance_workaround()
    all_returns = chapter1.pd_readcsv("example_instrument_returns.csv")
    correlation_matrix = correlationEstimate(all_returns.corr())
    instrument_config = pd.read_csv("instrument_config.csv", index_col="instrument")

    capital = 50000000
    risk_target = 0.2
    approx_number_of_instruments = 5
    approx_idm = 2.5
    position_turnover = 5
    pre_cost_sr = 0.4

    common = dict(
        correlation_matrix=correlation_matrix,
        pre_cost_SR=pre_cost_sr,
        instrument_config=instrument_config,
        position_turnover=position_turnover,
        capital=capital,
        risk_target=risk_target,
    )
    selected = [
        sel.select_first_static_instrument(
            instrument_config=instrument_config,
            position_turnover=position_turnover,
            capital=capital,
            risk_target=risk_target,
            approx_IDM=approx_idm,
            approx_number_of_instruments=approx_number_of_instruments,
        )
    ]
    current_sr = sel.calculate_SR_for_selected_instruments(selected, **common)
    max_sr = current_sr
    steps = []
    while current_sr > (max_sr * 0.9):
        steps.append(("|".join(selected), float(current_sr)))  # original prints here
        selected.append(sel.choose_next_instrument(selected, **common))
        current_sr = sel.calculate_SR_for_selected_instruments(selected, **common)
        if current_sr > max_sr:
            max_sr = current_sr
    steps.append(("|".join(selected), float(current_sr)))  # final state
    return pd.DataFrame(steps, columns=["selected", "sr"])


def harness_4_selection():
    steps = _selection_steps()
    return {"steps": steps}, {"extra": {"n_steps": len(steps)}}


def _apply_bug_012_fix() -> None:
    """BUG-012: the original returns a variance; take its square root."""
    import chapter4_static_instrument_selection as sel

    original = sel.calculate_expected_std_for_portfolio

    def calculate_expected_std_for_portfolio(portfolio_weights, correlation_matrix):
        return float(np.sqrt(original(portfolio_weights, correlation_matrix)))

    sel.calculate_expected_std_for_portfolio = calculate_expected_std_for_portfolio


def _with_bug_012_fix(harness: Callable[[], tuple[dict, dict]]):
    def run() -> tuple[dict, dict]:
        _apply_bug_012_fix()
        return harness()

    return run


# ------------------------------------------------------------ chapter 25 (M4)

DYNAMIC_CODE = dict(FOUR_CODE, capital=50000)


def _dynamic_recipe(algo: str):
    """Chapter 25 ``__main__`` (plain and costs-and-buffering variants).

    ``algo`` is ``"plain"`` (`chapter25.greedy_algo_across_integer_values`) or
    ``"costs-buffering"`` (the `chapter25_with_costs_and_buffering` algorithm).
    """
    import chapter4
    import chapter11
    import chapter25

    _apply_ignore_na_workaround()
    _apply_bug_010_workaround()
    cfg = DYNAMIC_CODE
    s = _Setup(cfg, with_carry=True, idm=2, codes=["sp500", "eurostx", "us10", "us2"])
    rule_spec = [dict(function="ewmac", fast_span=f) for f in (16, 32, 64)]
    unrounded = chapter11.calculate_position_dict_with_forecast_applied(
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
    unrounded_returns = s.returns_with_costs(unrounded)
    if algo == "plain":
        algo_to_use = chapter25.greedy_algo_across_integer_values
    else:
        import chapter25_with_costs_and_buffering as with_costs

        algo_to_use = (
            with_costs.greedy_algo_across_integer_values_with_costs_and_buffering
        )
    optimised = chapter25.dynamically_optimise_positions(
        capital=cfg["capital"],
        current_prices_dict=s.current,
        cost_per_contract_dict=cfg["costs"],
        adjusted_prices_dict=s.adjusted,
        fx_series_dict=s.fx,
        multipliers=cfg["multipliers"],
        unrounded_position_contracts_dict=unrounded,
        std_dev_dict=s.std_dev,
        algo_to_use=algo_to_use,
    )
    optimised_returns = s.returns_with_costs(optimised)
    outputs, stats = s.collect(
        position=unrounded, returns=optimised_returns, forecast=forecast
    )
    unrounded_agg = chapter4.aggregate_returns(unrounded_returns)
    for code in s.codes:
        outputs[f"optimised_position__{code}"] = optimised[code].copy()
        outputs[f"perc_return_unrounded__{code}"] = unrounded_returns[code].copy()
    outputs["perc_return_unrounded_agg"] = unrounded_agg.copy()
    stats["unrounded"] = _stats(unrounded_agg)
    return outputs, stats


def harness_25():
    return _dynamic_recipe("plain")


def harness_25_costs_buffering():
    return _dynamic_recipe("costs-buffering")


# ---------------------------------------------------------- chapters 26-27 (M5)

BUG_027_READ = (
    "BUG-027: hourly CSVs are read with `%Y-%m-%d %H:%M:%S` (`chapter26.pd_readcsv` "
    "is patched; every `*_hourly.csv` raises ValueError with the original's "
    "`%Y-%m-%d`)"
)
MIG_001_SQUEEZE = (
    "MIG-001: the hourly DataFrame is squeezed to a Series (`float()` of a "
    "one-element array fails under numpy >= 2)"
)
BUG_003_CH27 = (
    "BUG-003: `chapter27.py` `__main__` passes `current_prices=` to "
    "`calculate_position_series_given_variable_risk_for_dict` (chapter27.py:263) "
    "and `current_price=` to `calculate_forecast_for_ewmac` (chapter27.py:48); "
    "neither function has that parameter (TypeError); harness drops both"
)
CH27_GLOBALS = (
    "module globals chapter27 reads but defines only in `__main__` are set on the "
    "module: `ewmac_dict` and `atten_dict`"
)
BUG_028_FIX = (
    "BUG-028 fix applied: daily series count as known from the next calendar day "
    "(`chapter26.calculate_equilibrium` and `calculate_sigma_p` are patched in "
    "chapter26, which reads them, so that the daily series is stamped one calendar "
    "day later before the original reindex; the average position, `ewmac_dict` and "
    "`atten_dict` are passed one calendar day later; cost deflation keeps the "
    "unshifted vol)"
)
BUG_029_FIX = (
    "BUG-029 fix applied: `chapter27.calculate_orders_given_forecast_and_positions_"
    "and_overlay` is wrapped (patched in chapter27, which reads it) to drop limit "
    "orders with `position + qty != 0` and `sign(position + qty) != ewmac_sign`"
)

WORKAROUNDS.update(
    {
        "26": [BUG_027_READ, MIG_001_SQUEEZE],
        "26@BUG-028": [BUG_027_READ, MIG_001_SQUEEZE, BUG_028_FIX],
        "27": [BUG_027_READ, MIG_001_SQUEEZE, BUG_003_CH27, CH27_GLOBALS],
        "27@BUG-028": [
            BUG_027_READ,
            MIG_001_SQUEEZE,
            BUG_003_CH27,
            CH27_GLOBALS,
            BUG_028_FIX,
        ],
        "27@BUG-028+BUG-029": [
            BUG_027_READ,
            MIG_001_SQUEEZE,
            BUG_003_CH27,
            CH27_GLOBALS,
            BUG_028_FIX,
            BUG_029_FIX,
        ],
    }
)

MR_CODE = dict(
    code="sp500",
    multiplier=5,
    weight=0.5,
    commission=0.6,
    spread=0.25,
    tick=0.25,
    capital=100000,
    risk_target=0.2,
    idm=1.4,
)


def _stamp_next_day(series: pd.Series) -> pd.Series:
    """BUG-028: the same values stamped one calendar day later (a plain Series)."""
    return pd.Series(
        np.asarray(series, dtype=float), index=series.index + pd.Timedelta(days=1)
    )


def _apply_bug_028_fix() -> None:
    """Daily values count as known from the next midnight (BUG-028).

    `generate_list_of_mr_trades_for_instrument` reads `calculate_equilibrium` and
    `calculate_sigma_p` from chapter26's globals, so they are patched there; each
    patch calls the original function on daily series stamped one day later.
    """
    import chapter26

    original_equilibrium = chapter26.calculate_equilibrium
    original_sigma_p = chapter26.calculate_sigma_p

    def calculate_equilibrium(adjusted_daily_prices, adjusted_hourly_prices):
        return original_equilibrium(
            adjusted_daily_prices=_stamp_next_day(adjusted_daily_prices),
            adjusted_hourly_prices=adjusted_hourly_prices,
        )

    def calculate_sigma_p(current_daily_prices, adjusted_hourly_prices, daily_stdev):
        return original_sigma_p(
            current_daily_prices=_stamp_next_day(current_daily_prices),
            adjusted_hourly_prices=adjusted_hourly_prices,
            daily_stdev=_stamp_next_day(daily_stdev),
        )

    chapter26.calculate_equilibrium = calculate_equilibrium
    chapter26.calculate_sigma_p = calculate_sigma_p


def _apply_bug_029_fix() -> None:
    """Do not post limit orders whose position is against the trend (BUG-029)."""
    import chapter26
    import chapter27

    original = chapter27.calculate_orders_given_forecast_and_positions_and_overlay

    def calculate_orders(**kwargs):
        orders = original(**kwargs)
        position = kwargs["current_position"]
        trend = kwargs["ewmac_sign"]

        def posted(order) -> bool:
            if order.order_type == chapter26.OrderType.MARKET:
                return True
            resulting = position + order.qty
            return resulting == 0 or np.sign(resulting) == trend

        return chapter26.ListOfOrders([order for order in orders if posted(order)])

    chapter27.calculate_orders_given_forecast_and_positions_and_overlay = (
        calculate_orders
    )


def _mean_reversion(overlays: bool, causal: bool, trend_filtered: bool):
    """Chapter 26 (and, with ``overlays``, chapter 27) ``__main__`` for sp500.

    The harness calls the original functions; the loop is never re-implemented.
    ``causal`` applies BUG-028, ``trend_filtered`` BUG-029 (see the workarounds).

    The patches replace module globals of the originals and are never undone: each
    id runs in its own process (`make_golden.generate` calls the runner once per id).
    """
    if trend_filtered and not overlays:
        raise ValueError("trend_filtered (BUG-029) needs overlays (chapter 27)")
    import chapter1
    import chapter4
    import chapter7
    import chapter13
    import chapter26

    cfg = MR_CODE
    code = cfg["code"]

    original_read = chapter1.pd_readcsv

    def read_csv(filename, date_format=None, date_index_name="index"):
        if filename.endswith("_hourly.csv"):
            return original_read(
                filename,
                date_format="%Y-%m-%d %H:%M:%S",
                date_index_name=date_index_name,
            )
        return original_read(filename)

    chapter26.pd_readcsv = read_csv
    if causal:
        _apply_bug_028_fix()

    hourly, daily, current = chapter26.get_data_dict_with_hourly_adjusted([code])
    hourly = {key: frame.squeeze() for key, frame in hourly.items()}
    fx = chapter4.create_fx_series_given_adjusted_prices_dict(daily)
    std_dev = chapter4.calculate_variable_standard_deviation_for_risk_targeting_from_dict(  # noqa: E501
        adjusted_prices=daily, current_prices=current
    )
    average_position = chapter4.calculate_position_series_given_variable_risk_for_dict(
        capital=cfg["capital"],
        risk_target_tau=cfg["risk_target"],
        idm=cfg["idm"],
        weights={code: cfg["weight"]},
        std_dev_dict=std_dev,
        fx_series_dict=fx,
        multipliers={code: cfg["multiplier"]},
    )

    trend_forecast = attenuation = None
    if overlays:
        import chapter27

        trend_forecast = chapter7.calculate_forecast_for_ewmac(
            adjusted_price=daily[code],
            stdev_ann_perc=std_dev[code],
            fast_span=16,
        )
        attenuation = chapter13.get_attenuation(std_dev[code])
        if causal:
            chapter27.ewmac_dict = {code: _stamp_next_day(trend_forecast)}
            chapter27.atten_dict = {code: _stamp_next_day(attenuation)}
        else:
            chapter27.ewmac_dict = {code: trend_forecast}
            chapter27.atten_dict = {code: attenuation}
        if trend_filtered:
            _apply_bug_029_fix()
        trade_function = chapter27.required_orders_for_mr_system_with_overlays
    else:
        trade_function = chapter26.required_orders_for_mr_system

    average_position_seen = average_position[code]
    if causal:
        average_position_seen = _stamp_next_day(average_position_seen)

    equilibrium = chapter26.calculate_equilibrium(
        adjusted_daily_prices=daily[code], adjusted_hourly_prices=hourly[code]
    )
    price_vol = chapter26.calculate_sigma_p(
        current_daily_prices=current[code],
        adjusted_hourly_prices=hourly[code],
        daily_stdev=std_dev[code],
    )
    forecast = chapter26.generate_mr_forecast_series_for_instrument(
        daily_equilibrium_hourly=equilibrium,
        adjusted_hourly_prices=hourly[code],
        hourly_stdev_prices=price_vol,
    )
    trades = chapter26.generate_list_of_mr_trades_for_instrument(
        adjusted_daily_prices=daily[code],
        current_daily_prices=current[code],
        adjusted_hourly_prices=hourly[code],
        daily_stdev=std_dev[code],
        average_position_daily=average_position_seen,
        tick_size=cfg["tick"],
        bid_ask_spread=cfg["spread"],
        trade_calculation_function=trade_function,
        instrument_code=code,
    )
    perc_return = chapter26.calculate_perc_returns_from_trade_list(
        list_of_trades=trades,
        capital=cfg["capital"],
        fx_series=fx[code],
        commission_per_contract=cfg["commission"],
        current_price_series=current[code],
        multiplier=cfg["multiplier"],
        daily_stdev=std_dev[code],
    )

    fill_dates = pd.DatetimeIndex([trade.fill_date for trade in trades])
    quantity = pd.Series([float(trade.qty) for trade in trades], index=fill_dates)
    outputs = {
        f"equilibrium__{code}": _plain(equilibrium),
        f"price_vol__{code}": _plain(price_vol),
        f"forecast__{code}": _plain(forecast),
        f"average_position__{code}": _plain(average_position[code]),
        f"trade_qty__{code}": quantity,
        f"trade_price__{code}": pd.Series(
            [float(trade.current_price) for trade in trades], index=fill_dates
        ),
        f"position__{code}": quantity.cumsum(),
        f"perc_return__{code}": _plain(perc_return),
    }
    if overlays:
        outputs[f"trend_forecast__{code}"] = _plain(trend_forecast)
        outputs[f"attenuation__{code}"] = _plain(attenuation)
    stats = {"monthly": _stats(perc_return, at_frequency=chapter1.MONTH)}
    return outputs, stats


# ------------------------------------------------ 28-30 (relative-value synthetics)

_MULTIPLIERS_30 = dict(vix1=1000, vix2=1000, edollar3=1000)  # chapter30.py:48 verbatim

# recipe id -> dict with keys data (data codes), multipliers, components (order,
# base first), ratios, code (synthetic code), cost (per contract), start (date or
# None) and vol (the original's vol kwargs)
RV_CASES = {
    "28": dict(
        data=["us5", "us10"],
        multipliers=dict(us5=1000, us10=1000),
        components=["us10", "us5"],
        ratios=[-1, 1.5],
        code="US10_US5",
        cost=19.75,
        start=None,
        vol=dict(use_perc_returns=False),
    ),
    "29": dict(
        data=["us2", "us5", "us10"],
        multipliers=dict(us5=1000, us10=1000, us2=2000),
        components=["us5", "us2", "us10"],
        ratios=[-1, 1.5, 0.25],
        code="US5_US2_US10",
        cost=30,
        start=None,
        vol=dict(use_perc_returns=False),
    ),
    "30": dict(
        data=["vix1", "vix2", "vix3"],
        multipliers=_MULTIPLIERS_30,
        components=["vix2", "vix1", "vix3"],
        ratios=[-1, 0.5, 0.5],
        code="VIX123",
        cost=30,
        start="2008-01-01",
        vol=dict(use_perc_returns=False),
    ),
    "30-spread": dict(
        data=["vix1", "vix2", "vix3"],
        multipliers=_MULTIPLIERS_30,
        components=["vix2", "vix1"],
        ratios=[-1, 1],
        code="VIX12",
        cost=30,
        start=None,
        vol=dict(),  # chapter30.py:148-151 passes nothing (BUG-032)
    ),
}


def _relative_value(case: str, bug_032: bool = False):
    """`chapter28`-`chapter30` `__main__`: a synthetic instrument through chapter 11."""
    import datetime

    import chapter4
    import chapter5
    import chapter8
    import chapter10
    import chapter11
    from chapter28 import transform_into_RV_prices

    c = RV_CASES[case]
    code = c["code"]
    capital = 2000000
    adjusted, current, carry = chapter10.get_data_dict_with_carry(
        instrument_list=c["data"]
    )
    fx = chapter4.create_fx_series_given_adjusted_prices_dict(adjusted)
    start = datetime.datetime.fromisoformat(c["start"]) if c["start"] else None
    new = transform_into_RV_prices(
        adjusted_prices_dict=adjusted,
        carry_prices_dict=carry,
        multipliers=c["multipliers"],
        fx_series_dict=fx,
        current_prices_dict=current,
        instrument_code_list=c["components"],
        ratio_list=c["ratios"],
        rv_instrument_name=code,
        start_date=start,
    )
    vol_kwargs = dict(use_perc_returns=False) if bug_032 else c["vol"]
    vol_fn = chapter4.calculate_variable_standard_deviation_for_risk_targeting_from_dict
    std_dev = vol_fn(
        adjusted_prices=new["adjusted_prices_dict"],
        current_prices=new["current_prices_dict"],
        **vol_kwargs,
    )
    average_position = chapter4.calculate_position_series_given_variable_risk_for_dict(
        capital=capital,
        risk_target_tau=0.1,
        idm=1.0,
        weights={code: 1.0},
        std_dev_dict=std_dev,
        fx_series_dict=new["fx_series_dict"],
        multipliers=new["multipliers"],
    )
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
        adjusted_prices_dict=new["adjusted_prices_dict"],
        carry_prices_dict=new["carry_prices_dict"],
        std_dev_dict=std_dev,
        average_position_contracts_dict=average_position,
        rule_spec=rule_spec,
    )
    forecast = chapter11.calculate_combined_forecast(
        adjusted_price=new["adjusted_prices_dict"][code],
        stdev_ann_perc=std_dev[code],
        carry_price=new["carry_prices_dict"][code],
        rule_spec=rule_spec,
    )
    buffered = chapter8.apply_buffering_to_position_dict(
        position_contracts_dict=position,
        average_position_contracts_dict=average_position,
    )
    returns = chapter5.calculate_perc_returns_for_dict_with_costs(
        position_contracts_dict=buffered,
        fx_series=new["fx_series_dict"],
        multipliers=new["multipliers"],
        capital=capital,
        adjusted_prices=new["adjusted_prices_dict"],
        cost_per_contract_dict={code: c["cost"]},
        std_dev_dict=std_dev,
    )
    agg = chapter4.aggregate_returns(returns)
    carry_frame = new["carry_prices_dict"][code].copy()
    carry_frame.columns = ["price", "carry", "price_contract", "carry_contract"]
    outputs = {
        f"adjusted__{code}": _plain(new["adjusted_prices_dict"][code]),
        f"current__{code}": _plain(new["current_prices_dict"][code]),
        f"carry__{code}": carry_frame,
        f"vol__{code}": _plain(std_dev[code]),
        f"average_position__{code}": average_position[code].copy(),
        f"position__{code}": position[code].copy(),
        f"buffered_position__{code}": buffered[code].copy(),
        f"forecast__{code}": forecast.copy(),
        f"perc_return__{code}": returns[code].copy(),
        "perc_return_agg": agg.copy(),
    }
    # all outputs saved above; stats get copies (BUG-002)
    stats = {code: _stats(returns[code]), "aggregate": _stats(agg)}
    return outputs, stats


HARNESSES: dict[str, Callable[[], tuple[dict, dict]]] = {
    str(i): globals()[f"harness_{i}"] for i in range(1, 12)
}
HARNESSES["12"] = harness_12
HARNESSES["13"] = harness_13
HARNESSES["17"] = harness_17
HARNESSES["18"] = harness_18
HARNESSES["19"] = harness_19
HARNESSES["20"] = harness_20
HARNESSES["14"] = harness_14
HARNESSES["15"] = harness_15
HARNESSES["15@BUG-004"] = lambda: harness_15(ewm_span_fixed=True)
HARNESSES["16"] = harness_16
HARNESSES["16@BUG-004+BUG-005+BUG-020"] = _with_bug_004_fix(
    lambda: harness_16(fixed=True)
)
HARNESSES["10@BUG-004"] = _with_bug_004_fix(harness_10)
HARNESSES["11@BUG-004"] = _with_bug_004_fix(harness_11)
HARNESSES["13@BUG-004+BUG-016"] = _with_bug_004_fix(_with_bug_016_fix(harness_13))
HARNESSES["correlation"] = harness_correlation
HARNESSES["4-handcrafting"] = harness_4_handcrafting
HARNESSES["4-selection"] = harness_4_selection
HARNESSES["4-selection@BUG-012"] = _with_bug_012_fix(harness_4_selection)
HARNESSES["20@BUG-004"] = _with_bug_004_fix(harness_20)
HARNESSES["20@BUG-004+BUG-018"] = _with_bug_004_fix(harness_20_bug_018)
HARNESSES["21"] = harness_21
HARNESSES["23"] = harness_23
HARNESSES["24"] = harness_24
HARNESSES["23@BUG-017"] = _with_bug_017_fix(harness_23)
HARNESSES["24@BUG-017"] = _with_bug_017_fix(harness_24)
HARNESSES["22"] = harness_22
HARNESSES["22@BUG-017+BUG-019"] = harness_22_fixed
HARNESSES["25"] = harness_25
HARNESSES["25-costs-buffering"] = harness_25_costs_buffering
HARNESSES["tactic4"] = harness_tactic4
HARNESSES["tactic4@BUG-004"] = _with_bug_004_fix(harness_tactic4)
HARNESSES["26"] = lambda: _mean_reversion(False, False, False)
HARNESSES["26@BUG-028"] = lambda: _mean_reversion(False, True, False)
HARNESSES["27"] = lambda: _mean_reversion(True, False, False)
HARNESSES["27@BUG-028"] = lambda: _mean_reversion(True, True, False)
HARNESSES["27@BUG-028+BUG-029"] = lambda: _mean_reversion(True, True, True)
HARNESSES["28"] = lambda: _relative_value("28")
HARNESSES["28@BUG-004"] = _with_bug_004_fix(lambda: _relative_value("28"))
HARNESSES["29"] = lambda: _relative_value("29")
HARNESSES["29@BUG-004"] = _with_bug_004_fix(lambda: _relative_value("29"))
HARNESSES["30"] = lambda: _relative_value("30")
HARNESSES["30@BUG-004"] = _with_bug_004_fix(lambda: _relative_value("30"))
HARNESSES["30-spread"] = lambda: _relative_value("30-spread")
HARNESSES["30-spread@BUG-004+BUG-032"] = _with_bug_004_fix(
    lambda: _relative_value("30-spread", bug_032=True)
)
