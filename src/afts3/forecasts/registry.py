"""Registry of forecast rules (AFTS: new)."""

import inspect
import typing
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field

import pandas as pd

from afts3.instruments import Instrument
from afts3.risk.volatility import VolEstimate

RULE_NEEDS: frozenset[str] = frozenset({"carry", "universe"})


@dataclass(frozen=True, eq=False)
class Universe:
    """Every configured instrument's inputs and asset class, for cross-sectional rules.

    ``members`` holds each instrument's :class:`RuleInputs` (with ``universe``
    unset, so there is no recursion); ``asset_classes`` maps each code to its
    class (config override, else the catalogue).
    """

    members: Mapping[str, "RuleInputs"]
    asset_classes: Mapping[str, str]
    _store: dict[tuple, pd.Series] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )

    def once(self, key: tuple, compute: Callable[[], pd.Series]) -> pd.Series:
        """Return the value stored under ``key``, computing and storing it first time.

        The store belongs to this Universe, so it lives as long as one run and no
        value is shared between runs. If ``compute`` raises, nothing is stored. Each
        caller gets a shallow copy: with pandas copy-on-write, writing into it (or
        through ``to_numpy``, which is then read-only) never changes the stored
        value or another caller's Series. Start each key with a fixed name for its
        kind, so kinds never collide.

        AFTS: new
        """
        try:
            return self._store[key].copy(deep=False)
        except KeyError:
            pass
        value = compute()
        self._store[key] = value
        return value.copy(deep=False)

    def peers(self, code: str) -> list[str]:
        """Codes sharing ``code``'s asset class, in member order, including ``code``.

        AFTS: new
        """
        wanted = self.asset_classes[code]
        return [c for c in self.members if self.asset_classes[c] == wanted]


@dataclass(frozen=True, eq=False)
class RuleInputs:
    """Data a forecast rule may use.

    ``carry`` is set only for rules that need it; ``code`` and ``universe``
    identify the instrument and (for rules that need it) all its peers.
    """

    adjusted_price: pd.Series
    current_price: pd.Series
    vol: VolEstimate
    carry: pd.DataFrame | None = None
    instrument: Instrument | None = None
    code: str | None = None
    universe: Universe | None = None


@dataclass(frozen=True, eq=False)
class RuleEntry:
    """A registered rule: function, data needs and parameter metadata.

    ``choices`` maps a parameter to its allowed values (only for parameters
    registered with choices); ``annotations`` maps a parameter to its type hint
    (only for annotated parameters). Configs are checked against both.
    """

    func: Callable[..., pd.Series]
    needs: frozenset[str]
    params: tuple[str, ...]
    required: tuple[str, ...]
    defaults: dict[str, object]
    choices: Mapping[str, frozenset] = field(default_factory=dict)
    annotations: Mapping[str, type] = field(default_factory=dict)


_RULES: dict[str, RuleEntry] = {}


_VAR_KINDS = (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)


def register(
    name: str,
    needs: Collection[str] = (),
    choices: Mapping[str, Collection] | None = None,
) -> Callable[[Callable[..., pd.Series]], Callable[..., pd.Series]]:
    """Register a rule ``func(inputs, **params)`` returning its per-rule forecast.

    ``needs`` lists the extra data the rule requires, a subset of
    ``RULE_NEEDS`` (``"carry"``, ``"universe"``).

    Parameters are read from the signature (``*args``/``**kwargs`` are
    ignored); ``choices`` optionally restricts a parameter to a set of values,
    e.g. ``choices={"fast_span": EWMAC_SCALARS}`` for spans with a scalar.

    AFTS: new
    """

    wanted = frozenset(needs)
    bad = sorted(wanted - RULE_NEEDS)
    if bad:
        raise ValueError(
            f"rule {name!r}: unknown need(s) {bad}; valid needs: {sorted(RULE_NEEDS)}"
        )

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
            func, wanted, params, required, defaults, allowed, annotations
        )
        return func

    return decorator


def _unregister(name: str) -> None:
    """Remove a rule (for tests that register temporary rules).

    AFTS: new
    """
    _RULES.pop(name, None)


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
