"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Strategy configuration: the settings the original chapter scripts hard-code in
their ``__main__`` blocks, as validated pydantic models.
"""  # noqa: E501

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from afts3.forecasts.registry import get_rule, rule_names


class RuleSpec(BaseModel):
    """A forecast rule with its parameters; extra keys are the rule parameters.

    AFTS: ch11 · original: chapter11.calculate_forecast (rule_spec entries)
    """

    model_config = ConfigDict(extra="allow")

    rule: str
    weight: float | None = None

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
        return self


class InstrumentSpec(BaseModel):
    """Per-instrument weight and optional catalogue overrides."""

    model_config = ConfigDict(extra="forbid")

    weight: float = Field(gt=0)
    cost_per_contract: float | None = None
    multiplier: float | None = None


class VolSpec(BaseModel):
    """Volatility estimator settings (book defaults)."""

    model_config = ConfigDict(extra="forbid")

    use_perc_returns: bool = True
    annualise: bool = True
    span: int = 32
    long_run_years: int = 10
    long_run_weight: float = 0.3


class PositionManagement(BaseModel):
    """Position management after forecasts: none or buffering (chapter 8)."""

    model_config = ConfigDict(extra="forbid")

    method: Literal["none", "buffering"] = "none"
    buffer_fraction: float = 0.10


class StrategyConfig(BaseModel):
    """Complete description of a backtest."""

    model_config = ConfigDict(extra="forbid")

    name: str
    afts_chapter: int | None = None
    original: str | None = None
    capital: float
    risk_target: float
    idm: float = 1.0
    instruments: dict[str, InstrumentSpec]
    forecast_mode: Literal[
        "none", "trend_filter_long_only", "trend_filter_long_short", "rules"
    ] = "rules"
    rules: list[RuleSpec] = Field(default_factory=list)
    fdm: float | Literal["auto"] = "auto"
    fdm_table: Literal["trend", "carry", "combined"] = "combined"
    position_management: PositionManagement = Field(default_factory=PositionManagement)
    costs_enabled: bool = True
    vol: VolSpec = Field(default_factory=VolSpec)

    @model_validator(mode="after")
    def _check_rules(self) -> "StrategyConfig":
        if self.forecast_mode == "rules" and not self.rules:
            raise ValueError("forecast_mode 'rules' needs a non-empty list of rules")
        if self.forecast_mode != "rules" and self.rules:
            raise ValueError(
                f"rules are only used with forecast_mode 'rules', "
                f"not {self.forecast_mode!r}"
            )
        weighted = [r.weight is not None for r in self.rules]
        if any(weighted) and not all(weighted):
            raise ValueError("give a weight to every rule or to none of them")
        return self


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
