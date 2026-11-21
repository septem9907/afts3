"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Recipes: each original chapter script (chapters 1 to 11) as a runnable recipe.
Chapters 1 to 3 are small Python runners replicating the ``__main__`` blocks of
the originals; chapters 4 to 11 are YAML strategy configurations run through the
backtest engine. Outputs carry the names of the golden masters under
``tests/fixtures/golden``.
"""  # noqa: E501

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from afts3.analytics.returns import perc_returns
from afts3.analytics.stats import Frequency, calculate_stats
from afts3.backtest.engine import BacktestResult, run_backtest
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.data.repository import MarketDataRepository
from afts3.risk.sizing import (
    minimum_capital,
    position_fixed_risk,
    position_variable_risk,
)
from afts3.risk.turnover import annual_turnover
from afts3.risk.volatility import blended_vol, fixed_vol

CONFIG_DIR = Path(__file__).resolve().parents[2] / "examples" / "configs"
ORIGINAL_CODES = {"SP500_micro": "sp500", "US10": "us10", "GAS_US": "gas"}

_SINGLE_CODE = "SP500_micro"
_SINGLE_MULTIPLIER = 5
_SINGLE_CAPITAL = 100_000
_SINGLE_TAU = 0.2


@dataclass
class ChapterResult:
    """Outputs and statistics of a recipe, named as in the golden masters."""

    outputs: dict[str, pd.Series | pd.DataFrame]
    stats: dict[str, dict[str, float]]
    backtest: BacktestResult | None = None


@dataclass(frozen=True)
class Recipe:
    """A chapter recipe: a YAML ``config`` or a Python ``runner``."""

    id: str
    title: str
    afts_chapter: int | None
    original_files: tuple[str, ...]
    config: Path | None = None
    runner: Callable[[MarketDataRepository], ChapterResult] | None = None


def _single_instrument(
    repo: MarketDataRepository,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    data = repo.daily_prices(_SINGLE_CODE).dropna()
    return data["adjusted"], data["current"], pd.Series(1.0, index=data.index)


def _run_chapter1(repo: MarketDataRepository) -> ChapterResult:
    """One contract of SP500_micro, capital = multiplier x current price.

    AFTS: ch1 · original: chapter1 (``__main__``)
    """
    adjusted, current, fx = _single_instrument(repo)
    position = pd.Series(1, index=adjusted.index)
    ret = perc_returns(
        position, adjusted, fx, _SINGLE_MULTIPLIER, _SINGLE_MULTIPLIER * current
    )
    return ChapterResult(
        outputs={"perc_return": ret},
        stats={"monthly": calculate_stats(ret, Frequency.MONTH)},
    )


def _run_chapter2(repo: MarketDataRepository) -> ChapterResult:
    """Fixed-risk sizing of SP500_micro with the latest 30-day vol.

    AFTS: ch2 · original: chapter2 (``__main__``)
    """
    adjusted, current, fx = _single_instrument(repo)
    ann_vol = fixed_vol(adjusted, current)
    position = position_fixed_risk(
        _SINGLE_CAPITAL, _SINGLE_TAU, current, fx, _SINGLE_MULTIPLIER, ann_vol
    )
    ret = perc_returns(position, adjusted, fx, _SINGLE_MULTIPLIER, _SINGLE_CAPITAL)
    min_cap = minimum_capital(
        _SINGLE_MULTIPLIER, float(current.iloc[-1]), 1.0, ann_vol, _SINGLE_TAU
    )
    return ChapterResult(
        outputs={"position": position, "perc_return": ret},
        stats={
            "daily": calculate_stats(ret),
            "monthly": calculate_stats(ret, Frequency.MONTH),
            "extra": {"instrument_risk": ann_vol, "minimum_capital": min_cap},
        },
    )


def _run_chapter3(repo: MarketDataRepository) -> ChapterResult:
    """Variable-risk sizing of SP500_micro with the blended vol estimate.

    The original ``__main__`` crashes (BUG-009, undefined
    ``instrument_risk_ann_perc``); this runner uses the latest vol estimate.

    AFTS: ch3 · original: chapter3 (``__main__``)
    """
    adjusted, current, fx = _single_instrument(repo)
    vol = blended_vol(adjusted, current)
    position = position_variable_risk(
        _SINGLE_CAPITAL, _SINGLE_TAU, fx, _SINGLE_MULTIPLIER, vol
    )
    ret = perc_returns(position, adjusted, fx, _SINGLE_MULTIPLIER, _SINGLE_CAPITAL)
    min_cap = minimum_capital(
        _SINGLE_MULTIPLIER,
        float(current.iloc[-1]),
        1.0,
        float(vol.values.iloc[-1]),  # noqa: PD011
        _SINGLE_TAU,
    )
    return ChapterResult(
        outputs={
            "vol": vol.values,  # noqa: PD011
            "position": position,
            "perc_return": ret,
        },
        stats={
            "daily": calculate_stats(ret),
            "extra": {
                "minimum_capital": min_cap,
                "turnover": annual_turnover(position, average_position=position),
            },
        },
    )


def _chapter_result(result: BacktestResult) -> ChapterResult:
    """Name the outputs of a backtest as in the golden masters."""
    config = result.config
    buffered = config.position_management.method == "buffering"
    outputs: dict[str, pd.Series | pd.DataFrame] = {}
    stats: dict[str, dict[str, float]] = {}
    for code in config.instruments:
        short = ORIGINAL_CODES.get(code, code)
        outputs[f"vol__{short}"] = result.vols[code].values  # noqa: PD011
        outputs[f"average_position__{short}"] = result.average_positions[code]
        outputs[f"position__{short}"] = result.positions[code]
        if buffered:
            outputs[f"buffered_position__{short}"] = result.traded_positions[code]
        if result.forecasts is not None:
            outputs[f"forecast__{short}"] = result.forecasts[code]
        outputs[f"perc_return__{short}"] = result.instrument_returns[code]
        stats[short] = result.stats[code]
    outputs["perc_return_agg"] = result.portfolio_returns
    stats["aggregate"] = result.stats["aggregate"]
    return ChapterResult(outputs=outputs, stats=stats, backtest=result)


def _config_recipe(
    recipe_id: str, title: str, chapter: int, config_name: str
) -> Recipe:
    return Recipe(
        id=recipe_id,
        title=title,
        afts_chapter=chapter,
        original_files=(f"chapter{chapter}.py",),
        config=CONFIG_DIR / config_name,
    )


_CONFIGS = [
    ("4", "Portfolio buy and hold", "ch04_portfolio_buy_and_hold"),
    ("5", "Long-only trend filter", "ch05_trend_filter_long_only"),
    ("6", "Long-short trend filter", "ch06_trend_filter_long_short"),
    ("7", "Trend forecast", "ch07_trend_forecast"),
    ("8", "Fast trend with buffering", "ch08_fast_trend_buffering"),
    ("9", "Multiple trend rules", "ch09_multiple_trend"),
    ("10", "Carry", "ch10_carry"),
    ("11", "Trend and carry", "ch11_trend_and_carry"),
]

_RUNNERS = [
    ("1", "Buy and hold one contract", _run_chapter1),
    ("2", "Fixed risk position sizing", _run_chapter2),
    ("3", "Variable risk position sizing", _run_chapter3),
]

RECIPES: dict[str, Recipe] = {
    rid: Recipe(rid, title, int(rid), (f"chapter{rid}.py",), None, runner)
    for rid, title, runner in _RUNNERS
}
RECIPES.update(
    {
        rid: _config_recipe(rid, title, int(rid), f"{name}.yaml")
        for rid, title, name in _CONFIGS
    }
)


def run_recipe(
    recipe_id: str, repo: MarketDataRepository | None = None
) -> ChapterResult:
    """Run the recipe for an original chapter and return its named outputs.

    AFTS: new — wraps the ``__main__`` blocks of chapter1 to chapter11.
    """
    try:
        recipe = RECIPES[str(recipe_id)]
    except KeyError:
        raise KeyError(
            f"Unknown recipe {recipe_id!r}; available: {sorted(RECIPES, key=int)}"
        ) from None
    repo = repo if repo is not None else ParquetRepository()
    if recipe.runner is not None:
        return recipe.runner(repo)
    assert recipe.config is not None
    return _chapter_result(run_backtest(load_config(recipe.config), repo))


def backtest_as_chapter_result(result: BacktestResult) -> ChapterResult:
    """Adapt a ``BacktestResult`` to a ``ChapterResult`` for reporting.

    AFTS: new
    """
    outputs: dict[str, pd.Series | pd.DataFrame] = {
        f"perc_return__{code}": result.instrument_returns[code]
        for code in result.instrument_returns.columns
    }
    outputs["perc_return_agg"] = result.portfolio_returns
    return ChapterResult(outputs=outputs, stats=result.stats, backtest=result)
