"""A pysystemtrade system config pinned to an AFTS3 strategy config.

``pst_system_config`` sets every key whose value AFTS3 knows, so that nothing depends on
pysystemtrade's defaults (``sysdata/config/defaults.yaml``) for a value AFTS3 has. Where
pysystemtrade has a behaviour AFTS3 lacks, the key takes the value closest to AFTS3:
no estimation, no weight smoothing, no fill delay, no roll costs, no absolute vol
minimum, fixed capital. What cannot be configured away (volatility on price
differences, the long-run vol as an EWMA, renormalised instrument weights, the cost
deflator) is left for the parity log. The dict is plain JSON data: the driver
``tools/pst/run_case.py`` passes it to pysystemtrade's ``Config``.
"""

from __future__ import annotations

import math
from typing import Any

from afts3.config.models import RuleSpec, StrategyConfig
from afts3.forecasts.registry import get_rule
from afts3.forecasts.scaling import CARRY_SCALAR, EWMAC_SCALARS, get_fdm
from afts3.instruments import InstrumentCatalogue

SUPPORTED_RULES = ("ewmac", "carry")
"""The AFTS3 rules that have a pysystemtrade counterpart in ``pst_system_config``."""

EWMAC_FUNCTION = "systems.provided.rules.ewmac.ewmac"
CARRY_FUNCTION = "systems.provided.rules.carry.carry"
# data paths of systems/provided/futures_chapter15/futuresconfig.yaml at the pin
EWMAC_DATA = ["rawdata.get_daily_prices", "rawdata.daily_returns_volatility"]
CARRY_DATA = ["rawdata.raw_carry"]

FORECAST_CAP = 20.0
AVERAGE_ABSOLUTE_FORECAST = 10.0
NO_COST_CEILING_SR = 999  # pysystemtrade drops no rule below this annual SR cost
START_DATE = "1900-01-01"  # before any AFTS3 data: every row is used
_WEIGHT_TOLERANCE = 1e-9


def _rule_name(spec: RuleSpec) -> str:
    """pysystemtrade's variation name: ``ewmac{fast}_{4 fast}`` or ``carry{span}``."""
    if spec.rule == "ewmac":
        fast = int(_param(spec, "fast_span"))
        return f"ewmac{fast}_{4 * fast}"
    return f"carry{int(_param(spec, 'span'))}"


def _param(spec: RuleSpec, name: str) -> Any:
    """A rule parameter from the config, else the rule's registered default."""
    params = spec.params
    if name in params:
        return params[name]
    return get_rule(spec.rule).defaults[name]


def _trading_rule(spec: RuleSpec) -> dict[str, Any]:
    if spec.rule == "ewmac":
        fast = int(_param(spec, "fast_span"))
        return {
            "function": EWMAC_FUNCTION,
            "data": list(EWMAC_DATA),
            "other_args": {"Lfast": fast, "Lslow": 4 * fast},
        }
    span = int(_param(spec, "span"))
    return {
        "function": CARRY_FUNCTION,
        "data": list(CARRY_DATA),
        "other_args": {"smooth_days": (span - 1) / 2},
    }


def _forecast_scalar(spec: RuleSpec) -> float:
    if spec.rule == "ewmac":
        return float(EWMAC_SCALARS[int(_param(spec, "fast_span"))])
    return float(CARRY_SCALAR)


def _refuse_unsupported(config: StrategyConfig) -> None:
    if config.forecast_mode != "rules":
        raise ValueError(
            f"forecast_mode {config.forecast_mode!r} has no pysystemtrade parity "
            "config; only forecast_mode 'rules' with ewmac and carry is supported"
        )
    unsupported = sorted({r.rule for r in config.rules} - set(SUPPORTED_RULES))
    if unsupported:
        raise ValueError(
            f"rule(s) {unsupported} have no pysystemtrade parity config; supported "
            f"rules: {list(SUPPORTED_RULES)}"
        )
    if config.position_management.method == "dynamic_optimisation":
        raise ValueError(
            "position_management.method 'dynamic_optimisation' has no pysystemtrade "
            "parity config; use 'none' or 'buffering'"
        )
    if config.synthetic:
        raise ValueError(
            f"synthetic instrument(s) {sorted(config.synthetic)} have no "
            "pysystemtrade parity config (the export writes data codes only)"
        )


def _checked_instruments(
    config: StrategyConfig, catalogue: InstrumentCatalogue
) -> dict[str, float]:
    """Instrument weights; refuse values that would not reach pysystemtrade."""
    for code, spec in config.instruments.items():
        instrument = catalogue.get(code)  # KeyError naming an unknown code
        if spec.multiplier is not None and spec.multiplier != instrument.multiplier:
            raise ValueError(
                f"{code}: the config sets multiplier {spec.multiplier:g} but the "
                f"export writes the catalogue's {instrument.multiplier!r} as "
                "pysystemtrade's Pointsize; remove the override or change the "
                "catalogue"
            )
    weights = {code: float(spec.weight) for code, spec in config.instruments.items()}
    total = sum(weights.values())
    if not math.isclose(total, 1.0, rel_tol=0, abs_tol=_WEIGHT_TOLERANCE):
        raise ValueError(
            f"instrument weights sum to {total:g}: pysystemtrade normalises them to "
            "sum to 1 and AFTS3 does not, so positions would differ; make the "
            "weights sum to 1 and scale idm instead"
        )
    return weights


def _forecast_weights(config: StrategyConfig, names: list[str]) -> dict[str, float]:
    if config.rules[0].weight is None:
        return {name: 1.0 / len(names) for name in names}
    raw = [float(r.weight) for r in config.rules]  # type: ignore[arg-type]
    total = sum(raw)
    if not total > 0:
        raise ValueError(
            f"forecast weights sum to {total:g}: at least one rule needs a "
            "positive weight"
        )
    return {name: w / total for name, w in zip(names, raw, strict=True)}


def pst_system_config(
    config: StrategyConfig, catalogue: InstrumentCatalogue
) -> dict[str, Any]:
    """A pysystemtrade system config with AFTS3's values for ``config``.

    Supports ``forecast_mode: rules`` with the rules ``ewmac`` (variation
    ``ewmac{fast}_{4 fast}``, ``systems.provided.rules.ewmac.ewmac`` with ``Lfast``
    and ``Lslow``) and ``carry`` (``carry{span}``,
    ``systems.provided.rules.carry.carry``), on the data paths of
    ``systems/provided/futures_chapter15/futuresconfig.yaml`` at the pin. Carry's
    ``smooth_days`` is ``(span - 1) / 2``: pysystemtrade smooths with
    ``raw_carry.ewm(smooth_days)``, a centre of mass, and AFTS3's ``smoothed_carry``
    with ``ewm(span=span)`` (BUG-004); the two give the same decay. Forecast scalars
    come from ``afts3.forecasts.scaling``; forecast weights are the config's,
    normalised to sum to 1, or equal; the FDM is ``get_fdm(n_rules, fdm_table)``
    under ``fdm: auto``. Buffering maps to ``buffer_method: forecast`` (AFTS3's band
    is ``|average position| × fraction``), ``none`` to ``buffer_method: none``.

    Raises ``ValueError`` for another rule, another ``forecast_mode``,
    ``dynamic_optimisation``, a synthetic instrument, a config ``multiplier`` that
    differs from the catalogue's (the export writes the catalogue's), instrument
    weights that do not sum to 1 (pysystemtrade would normalise them), two rules
    with the same variation name, or forecast weights summing to zero; an unknown
    instrument raises the catalogue's ``KeyError``. A config ``cost_per_contract``
    reaches pysystemtrade through ``export_csv(costs=pst_export_costs(config))``.

    AFTS: new
    PST: sysdata.config.configdata.Config
    """
    _refuse_unsupported(config)
    instrument_weights = _checked_instruments(config, catalogue)
    names = [_rule_name(spec) for spec in config.rules]
    repeated = sorted({n for n in names if names.count(n) > 1})
    if repeated:
        raise ValueError(f"rules repeat the variation name(s) {repeated}")
    fdm = (
        get_fdm(len(config.rules), config.fdm_table)
        if config.fdm == "auto"
        else float(config.fdm)
    )
    management = config.position_management
    vol = config.vol
    return {
        "start_date": START_DATE,
        "base_currency": "USD",
        "notional_trading_capital": float(config.capital),
        "percentage_vol_target": 100.0 * config.risk_target,
        "capital_multiplier": {"func": "syscore.capital.fixed_capital"},
        "volatility_calculation": {
            "func": "sysquant.estimators.vol.mixed_vol_calc",
            "name_returns_attr_in_rawdata": "daily_returns",
            "multiplier_to_get_daily_vol": 1.0,
            "days": vol.span,
            "min_periods": 0,
            "slow_vol_years": vol.long_run_years,
            "proportion_of_slow_vol": vol.long_run_weight,
            "vol_abs_min": 0.0,
            "backfill": False,
        },
        "trading_rules": {
            name: _trading_rule(spec)
            for name, spec in zip(names, config.rules, strict=True)
        },
        "use_forecast_scale_estimates": False,
        "forecast_scalars": {
            name: _forecast_scalar(spec)
            for name, spec in zip(names, config.rules, strict=True)
        },
        "forecast_cap": FORECAST_CAP,
        "forecast_floor": -FORECAST_CAP,
        "average_absolute_forecast": AVERAGE_ABSOLUTE_FORECAST,
        "use_forecast_weight_estimates": False,
        "forecast_weights": _forecast_weights(config, names),
        "forecast_weight_ewma_span": 1,
        "forecast_post_ceiling_cost_SR": NO_COST_CEILING_SR,
        "use_forecast_div_mult_estimates": False,
        "forecast_div_multiplier": fdm,
        "use_instrument_weight_estimates": False,
        "instrument_weights": instrument_weights,
        "instrument_weight_ewma_span": 1,
        "use_instrument_div_mult_estimates": False,
        "instrument_div_multiplier": float(config.idm),
        "long_only_instruments": [],
        "buffer_method": "forecast" if management.method == "buffering" else "none",
        "buffer_size": float(management.buffer_fraction),
        "buffer_trade_to_edge": True,
        "use_SR_costs": False,
        "vol_normalise_currency_costs": True,
        "multiply_roll_costs_by": 0.0,
    }


def pst_export_costs(config: StrategyConfig) -> dict[str, float]:
    """The ``costs`` to pass to ``export_csv`` for ``config``.

    The config's ``cost_per_contract`` overrides (the catalogue's costs need none);
    with ``costs_enabled: false`` a zero cost for every instrument, so pysystemtrade
    charges none either.

    AFTS: new
    """
    if not config.costs_enabled:
        return {code: 0.0 for code in config.instruments}
    return {
        code: float(spec.cost_per_contract)
        for code, spec in config.instruments.items()
        if spec.cost_per_contract is not None
    }


def pst_run_options(config: StrategyConfig) -> dict[str, bool]:
    """Arguments for pysystemtrade's ``get_buffered_position`` and P&L methods.

    ``delayfill`` is False: AFTS3 holds yesterday's position over today's price
    change, with no fill delay. ``roundpositions`` is True under buffering (AFTS3
    rounds the band's edges, so its buffered positions are whole contracts) or
    with ``round_positions``, else False (AFTS3 earns P&L on unrounded positions).

    AFTS: new
    PST: systems.accounts.account_instruments.accountInstruments
    """
    rounded = config.position_management.method == "buffering" or config.round_positions
    return {"delayfill": False, "roundpositions": bool(rounded)}
