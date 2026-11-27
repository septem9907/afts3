"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Strategy configuration: the settings the original chapter scripts hard-code in
their ``__main__`` blocks, as validated pydantic models.
"""  # noqa: E501

import datetime
import math
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from afts3.forecasts.registry import RuleEntry, get_rule, rule_names
from afts3.forecasts.scaling import FDM_TABLES

PositiveFloat = Annotated[float, Field(gt=0)]


class RuleSpec(BaseModel):
    """A forecast rule with its parameters; extra keys are the rule parameters.

    AFTS: ch11 · original: chapter11.calculate_forecast (rule_spec entries)
    """

    model_config = ConfigDict(extra="allow")

    rule: str
    weight: float | None = Field(default=None, ge=0)

    @property
    def params(self) -> dict[str, object]:
        """Rule parameters (every extra key)."""
        return dict(self.model_extra or {})

    @model_validator(mode="after")
    def _check_against_registry(self) -> "RuleSpec":
        if self.rule not in rule_names():
            raise ValueError(f"Unknown rule {self.rule!r}; valid rules: {rule_names()}")
        entry = get_rule(self.rule)
        given = set(self.params)
        unknown = sorted(given - set(entry.params))
        if unknown:
            raise ValueError(
                f"Rule {self.rule!r} has no parameter(s) {unknown}; "
                f"valid parameters: {list(entry.params)}"
            )
        missing = [p for p in entry.required if p not in given]
        if missing:
            raise ValueError(f"Rule {self.rule!r} needs parameter(s) {missing}")
        for param, value in self.params.items():
            _check_param_value(self.rule, entry, param, value)
        return self


def _check_param_value(rule: str, entry: RuleEntry, param: str, value: object) -> None:
    """Check a rule parameter against its type hint (strictly) and its choices."""
    annotation = entry.annotations.get(param)
    if annotation is not None:
        try:
            TypeAdapter(annotation).validate_python(value, strict=True)
        except ValidationError:
            name = getattr(annotation, "__name__", str(annotation))
            raise ValueError(
                f"Rule {rule!r} parameter {param!r} must be of type {name}, "
                f"got {value!r} ({type(value).__name__})"
            ) from None
    allowed = entry.choices.get(param)
    if allowed is not None and value not in allowed:
        raise ValueError(
            f"Rule {rule!r} parameter {param!r} must be one of "
            f"{sorted(allowed)}, got {value!r}"
        )


class InstrumentSpec(BaseModel):
    """Per-instrument weight and optional catalogue overrides."""

    model_config = ConfigDict(extra="forbid")

    weight: float = Field(gt=0)
    cost_per_contract: Annotated[float, Field(ge=0)] | None = None
    multiplier: PositiveFloat | None = None


class ComponentSpec(BaseModel):
    """One leg of a synthetic instrument: a data code and its price ratio.

    AFTS: ch28 · original: chapter28.transform_into_RV_prices (``ratio_list``)
    """

    model_config = ConfigDict(extra="forbid")

    code: str
    ratio: float

    @field_validator("ratio")
    @classmethod
    def _check_ratio(cls, value: float) -> float:
        if not math.isfinite(value) or value == 0:
            raise ValueError(f"ratio must be finite and non-zero, got {value!r}")
        return value


class SyntheticSpec(BaseModel):
    """A synthetic instrument: a weighted sum of component prices (base first).

    Ratios are in price points; the synthetic takes the base's multiplier and
    currency (NOTE-027). ``start`` cuts the adjusted price (NOTE-028).

    AFTS: ch28 · original: chapter28.transform_into_RV_prices
    """

    model_config = ConfigDict(extra="forbid")

    components: list[ComponentSpec] = Field(min_length=2)
    start: datetime.date | None = None

    @property
    def pairs(self) -> list[tuple[str, float]]:
        """``(code, ratio)`` pairs, base first."""
        return [(c.code, c.ratio) for c in self.components]

    @model_validator(mode="after")
    def _check_unique(self) -> "SyntheticSpec":
        codes = [c.code for c in self.components]
        repeated = sorted({c for c in codes if codes.count(c) > 1})
        if repeated:
            raise ValueError(f"components repeat code(s) {repeated}")
        return self


class VolSpec(BaseModel):
    """Volatility estimator settings (book defaults)."""

    model_config = ConfigDict(extra="forbid")

    use_perc_returns: bool = True
    annualise: bool = True
    span: int = Field(default=32, gt=0)
    long_run_years: int = Field(default=10, gt=0)
    long_run_weight: float = Field(default=0.3, ge=0, le=1)


class PositionManagement(BaseModel):
    """Position management after forecasts.

    ``buffering`` is chapter 8 (``buffer_fraction``); ``dynamic_optimisation`` is
    chapter 25 (``cost_multiplier`` and ``tracking_error_buffer``). The optimiser's
    cost penalty stays on when ``costs_enabled`` is false: that switches off only
    the costs charged in P&L.
    """

    model_config = ConfigDict(extra="forbid")

    method: Literal["none", "buffering", "dynamic_optimisation"] = "none"
    buffer_fraction: float = Field(default=0.10, ge=0)
    cost_multiplier: float = Field(default=0.0, ge=0)
    tracking_error_buffer: float = Field(default=0.0, ge=0)


class StrategyConfig(BaseModel):
    """Complete description of a backtest."""

    model_config = ConfigDict(extra="forbid")

    name: str
    afts_chapter: int | None = None
    original: str | None = None
    capital: PositiveFloat
    risk_target: float
    idm: PositiveFloat = 1.0
    instruments: dict[str, InstrumentSpec]
    forecast_mode: Literal[
        "none", "trend_filter_long_only", "trend_filter_long_short", "rules"
    ] = "rules"
    rules: list[RuleSpec] = Field(default_factory=list)
    fdm: PositiveFloat | Literal["auto"] = "auto"
    fdm_table: Literal["trend", "carry", "combined"] = "combined"
    position_management: PositionManagement = Field(default_factory=PositionManagement)
    costs_enabled: bool = True
    round_positions: bool = False
    asset_classes: dict[str, str] = Field(default_factory=dict)
    vol: VolSpec = Field(default_factory=VolSpec)
    synthetic: dict[str, SyntheticSpec] = Field(default_factory=dict)

    @field_validator("risk_target")
    @classmethod
    def _check_risk_target(cls, value: float) -> float:
        if not 0 < value <= 1:
            raise ValueError(
                f"risk_target is a fraction, e.g. 0.2 for 20%; got {value}"
            )
        return value

    @model_validator(mode="after")
    def _check_rules(self) -> "StrategyConfig":
        if self.forecast_mode == "rules" and not self.rules:
            raise ValueError("forecast_mode 'rules' needs a non-empty list of rules")
        if self.forecast_mode != "rules" and self.rules:
            raise ValueError(
                f"rules are only used with forecast_mode 'rules', "
                f"not {self.forecast_mode!r}"
            )
        unknown = sorted(set(self.asset_classes) - set(self.instruments))
        if unknown:
            raise ValueError(
                f"asset_classes names instrument(s) {unknown} that are not in "
                f"instruments; configured: {sorted(self.instruments)}"
            )
        weighted = [r.weight is not None for r in self.rules]
        if any(weighted) and not all(weighted):
            raise ValueError("give a weight to every rule or to none of them")
        if self.rules and self.fdm == "auto" and self.fdm_table != "combined":
            counts = sorted(FDM_TABLES[self.fdm_table])
            if len(self.rules) not in counts:
                raise ValueError(
                    f"fdm_table {self.fdm_table!r} has no entry for "
                    f"{len(self.rules)} rules (supported counts: "
                    f"{', '.join(map(str, counts))}); use fdm_table: combined "
                    f"or set an explicit fdm"
                )
        if self.position_management.method == "dynamic_optimisation":
            self._check_optimiser()
        self._check_synthetic()
        return self

    def _check_synthetic(self) -> None:
        for code, spec in self.synthetic.items():
            nested = sorted(c.code for c in spec.components if c.code in self.synthetic)
            if nested:
                raise ValueError(
                    f"synthetic {code!r} uses synthetic {nested!r} as a component; "
                    "components must be data codes"
                )
        used = sorted(set(self.instruments) & set(self.synthetic))
        if used and self.vol.use_perc_returns:
            raise ValueError(
                f"synthetic instrument(s) {used} (BUG-032): set "
                "vol.use_perc_returns: false; their price can be at or below zero, "
                "so percentage-return volatility is meaningless"
            )

    def _check_optimiser(self) -> None:
        used = sorted(set(self.instruments) & set(self.synthetic))
        if used:
            raise ValueError(
                f"position_management.method 'dynamic_optimisation' cannot be "
                f"combined with synthetic instrument(s) {used}: the optimiser "
                "needs percentage-return volatility, which a synthetic price "
                "that can be at or below zero cannot have (BUG-032)"
            )
        if len(self.instruments) < 2:
            raise ValueError(
                "position_management.method 'dynamic_optimisation' needs at least "
                "two instruments: an instrument needs two correlations to count "
                "as having data (NOTE-016)"
            )
        for name in ("use_perc_returns", "annualise"):
            if not getattr(self.vol, name):
                raise ValueError(
                    f"position_management.method 'dynamic_optimisation' needs "
                    f"vol.{name}: true (the covariance is of annualised "
                    f"percentage returns)"
                )

    def with_updates(self, **changes: Any) -> "StrategyConfig":
        """Return a validated copy of this config with ``changes`` applied.

        Nested sections are merged key by key, lists (such as ``rules``) are
        replaced, and the result is validated again, so a bad value raises
        ``ValidationError``. Unlike ``model_copy(update=...)``, which skips
        validation and replaces whole sections, this is safe for experiments::

            gross = config.with_updates(costs_enabled=False)
            unbuffered = config.with_updates(position_management={"method": "none"})

        Merging cannot remove a key (e.g. an instrument); for that, edit
        ``config.model_dump()`` and pass it to ``StrategyConfig.model_validate``.

        AFTS: new
        """
        merged = _deep_merge(self.model_dump(), _plain(changes))
        return StrategyConfig.model_validate(merged)


def _plain(value: Any) -> Any:
    """Turn models (also inside dicts and lists) into plain data for validation."""
    if isinstance(value, BaseModel):
        return value.model_dump()
    if isinstance(value, Mapping):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(v) for v in value]
    return value


def _deep_merge(base: dict[str, Any], changes: Mapping[str, Any]) -> dict[str, Any]:
    """Merge ``changes`` into ``base``: dicts recursively, everything else replaced."""
    merged = dict(base)
    for key, value in changes.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_config(path: Path) -> StrategyConfig:
    """Load and validate a YAML strategy configuration.

    AFTS: new
    """
    with Path(path).open() as handle:
        try:
            data = yaml.safe_load(handle)
        except yaml.YAMLError as exc:
            raise ValueError(f"invalid YAML in {path}: {exc}") from exc
    return StrategyConfig.model_validate(data)
