"""Registry of forecast rules (AFTS: new)."""

import inspect
import typing
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field

import pandas as pd

from afts3.instruments import Instrument
from afts3.risk.volatility import VolEstimate


@dataclass(frozen=True, eq=False)
class RuleInputs:
    """Data a forecast rule may use."""

    adjusted_price: pd.Series
    current_price: pd.Series
    vol: VolEstimate
    carry: pd.DataFrame | None = None
    instrument: Instrument | None = None


@dataclass(frozen=True, eq=False)
class RuleEntry:
    """A registered rule: function, carry requirement and parameter metadata.

    ``choices`` maps a parameter to its allowed values (only for parameters
    registered with choices); ``annotations`` maps a parameter to its type hint
    (only for annotated parameters). Configs are checked against both.
    """

    func: Callable[..., pd.Series]
    needs_carry: bool
    params: tuple[str, ...]
    required: tuple[str, ...]
    defaults: dict[str, object]
    choices: Mapping[str, frozenset] = field(default_factory=dict)
    annotations: Mapping[str, type] = field(default_factory=dict)


_RULES: dict[str, RuleEntry] = {}


_VAR_KINDS = (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)


def register(
    name: str,
    needs_carry: bool = False,
    choices: Mapping[str, Collection] | None = None,
) -> Callable[[Callable[..., pd.Series]], Callable[..., pd.Series]]:
    """Register a rule ``func(inputs, **params)`` returning a capped forecast.

    Parameters are read from the signature (``*args``/``**kwargs`` are
    ignored); ``choices`` optionally restricts a parameter to a set of values,
    e.g. ``choices={"fast_span": EWMAC_SCALARS}`` for spans with a scalar.

    AFTS: new
    """

    def decorator(func: Callable[..., pd.Series]) -> Callable[..., pd.Series]:
        if name in _RULES:
            raise ValueError(f"rule {name!r} already registered")
        sig = inspect.signature(func).parameters
        params = tuple(
            p for p in sig if p != "inputs" and sig[p].kind not in _VAR_KINDS
        )
        unknown = sorted(set(choices or {}) - set(params))
        if unknown:
            raise ValueError(
                f"rule {name!r}: choices given for unknown parameter(s) {unknown}"
            )
        empty = inspect.Parameter.empty
        required = tuple(p for p in params if sig[p].default is empty)
        defaults = {p: sig[p].default for p in params if sig[p].default is not empty}
        hints = typing.get_type_hints(func)
        annotations = {p: hints[p] for p in params if p in hints}
        allowed = {p: frozenset(values) for p, values in (choices or {}).items()}
        _RULES[name] = RuleEntry(
            func, needs_carry, params, required, defaults, allowed, annotations
        )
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
