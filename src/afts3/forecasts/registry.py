"""Registry of forecast rules (AFTS: new)."""

import inspect
from collections.abc import Callable
from dataclasses import dataclass

import pandas as pd

from afts3.instruments import Instrument
from afts3.risk.volatility import VolEstimate


@dataclass(frozen=True)
class RuleInputs:
    """Data a forecast rule may use."""

    adjusted_price: pd.Series
    current_price: pd.Series
    vol: VolEstimate
    carry: pd.DataFrame | None = None
    instrument: Instrument | None = None


@dataclass(frozen=True)
class RuleEntry:
    """A registered rule: function, carry requirement and parameter names."""

    func: Callable[..., pd.Series]
    needs_carry: bool
    params: tuple[str, ...]
    required: tuple[str, ...]
    defaults: dict[str, object]


_RULES: dict[str, RuleEntry] = {}


def register(
    name: str, needs_carry: bool = False
) -> Callable[[Callable[..., pd.Series]], Callable[..., pd.Series]]:
    """Register a rule ``func(inputs, **params)`` returning a capped forecast.

    AFTS: new
    """

    def decorator(func: Callable[..., pd.Series]) -> Callable[..., pd.Series]:
        if name in _RULES:
            raise ValueError(f"rule {name!r} already registered")
        sig = inspect.signature(func).parameters
        params = tuple(p for p in sig if p != "inputs")
        empty = inspect.Parameter.empty
        required = tuple(p for p in params if sig[p].default is empty)
        defaults = {p: sig[p].default for p in params if sig[p].default is not empty}
        _RULES[name] = RuleEntry(func, needs_carry, params, required, defaults)
        return func

    return decorator


def rule_names() -> list[str]:
    """Names of all registered rules, sorted.

    AFTS: new
    """
    return sorted(_RULES)


def get_rule(name: str) -> RuleEntry:
    """Look up a rule; unknown names raise ``KeyError`` listing known rules.

    AFTS: ch11 · original: chapter11.calculate_forecast
    """
    try:
        return _RULES[name]
    except KeyError:
        raise KeyError(
            f"Rule {name!r} not recognised; known rules: {rule_names()}"
        ) from None
