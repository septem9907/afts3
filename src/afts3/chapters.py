"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Recipes: each original chapter script (chapters 1 to 30) as a runnable recipe.
Chapters 1 to 3, 15, 16 and the portfolio recipes are small Python runners replicating
the ``__main__`` blocks of the originals; chapters 4 to 14 and 17 to 24 are YAML
strategy configurations run through the backtest engine. Recipes ``25`` and
``25-costs-buffering`` (chapter 25, dynamic optimisation) and ``tactic4`` (chapter 11
backtest plus portfolio risk) are runners
(``_run_chapter25``, ``_run_chapter25_costs``, both on ``_run_dynamic``) that run the
YAML configuration and an unrounded comparison run. Recipe ``26`` (fast mean reversion
on the hourly event simulator, ``_run_chapter26`` on ``_mean_reversion_result``) is a
runner too, as is recipe ``27`` (the same strategy with the trend and volatility
overlays, ``_run_chapter27``). Outputs carry the names of the
golden masters under ``tests/fixtures/golden``.
"""  # noqa: E501

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from afts3.analytics.returns import perc_returns
from afts3.analytics.stats import Frequency, calculate_stats
from afts3.backtest.engine import BacktestResult, prepare_inputs, run_backtest
from afts3.backtest.event.mean_reversion import (
    EventResult,
    MeanReversionInputs,
    MeanReversionSettings,
    prepare_mean_reversion,
    run_mean_reversion,
)
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.data.repository import MarketDataRepository
from afts3.forecasts.rules.carry import (
    average_seasonal,
    seasonally_adjusted_carry,
    shifted_average_seasonal,
    vol_adjusted_carry,
)
from afts3.forecasts.scaling import CARRY_SCALAR, cap
from afts3.portfolio.allocation import allocate_between_strategies, allocation_weight
from afts3.portfolio.correlation import (
    covariance_matrices,
    weekly_percentage_returns,
)
from afts3.portfolio.handcrafting import handcraft_weights
from afts3.portfolio.risk import portfolio_risk, position_weights
from afts3.portfolio.selection import selection_universe, static_selection
from afts3.risk.sizing import (
    minimum_capital,
    position_fixed_risk,
    position_variable_risk,
)
from afts3.risk.turnover import annual_turnover
from afts3.risk.volatility import blended_vol, fixed_vol

CONFIG_DIR = Path(__file__).resolve().parents[2] / "examples" / "configs"
ORIGINAL_CODES = {
    "SP500_micro": "sp500",
    "US10": "us10",
    "GAS_US": "gas",
    "EUROSTX": "eurostx",
    "US2": "us2",
}
_CORRELATION_CODES = {
    "SP500_micro": "sp500",
    "EUROSTX": "eurostx",
    "US10": "us10",
    "US2": "us2",
}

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


def _run_correlation(repo: MarketDataRepository) -> ChapterResult:
    """Weekly returns and shrunk exponential covariance matrices of four assets.

    AFTS: ch25 · original: correlation_estimate (``__main__``)
    """
    adjusted, current, vols = {}, {}, {}
    for code in _CORRELATION_CODES:
        data = repo.daily_prices(code).dropna()
        adjusted[code], current[code] = data["adjusted"], data["current"]
        vols[code] = blended_vol(adjusted[code], current[code])
    cov = covariance_matrices(adjusted, current, vols)
    weekly = weekly_percentage_returns(adjusted, current)
    names = list(_CORRELATION_CODES.values())
    weekly.columns = names
    pairs = sorted((a, b) for a in names for b in names if a <= b)
    flat = pd.DataFrame(
        {
            f"{a}__{b}": [m.loc[_code(a), _code(b)] for m in cov.matrices]
            for a, b in pairs
        },
        index=cov.fit_dates,
    )
    return ChapterResult(
        outputs={"weekly_returns": weekly, "covariance_flat": flat},
        stats={"extra": {"n_fit_dates": len(cov.fit_dates)}},
    )


def _run_chapter15(repo: MarketDataRepository) -> ChapterResult:
    """Seasonally adjusted EUROSTX carry (4 rolls a year), smoothed, scaled, capped.

    Look-ahead as in the original (BUG-007 kept); smoothing with ``span=``
    (BUG-004 fixed), seasonal smoothing ``com=5`` (BUG-006 open). The
    seasonal outputs are indexed by the days of the notional year 2001.

    AFTS: ch15 · original: chapter15 (``__main__``)
    """
    prices = repo.daily_prices("EUROSTX")
    vol = blended_vol(prices["adjusted"], prices["current"])
    raw_carry = vol_adjusted_carry(repo.carry("EUROSTX"), vol)
    rolls_per_year, span = 4, 20
    seasonal = average_seasonal(raw_carry)
    adjusted = seasonally_adjusted_carry(raw_carry, rolls_per_year)
    capped = cap(adjusted.ewm(span=span).mean() * CARRY_SCALAR)
    return ChapterResult(
        outputs={
            "vol_adjusted_carry": raw_carry,
            "average_seasonal": seasonal,
            "shifted_average_seasonal": shifted_average_seasonal(
                seasonal, rolls_per_year
            ),
            "seasonally_adjusted_carry": adjusted,
            "capped_carry": capped,
        },
        stats={"extra": {"n_days": float(len(raw_carry))}},
    )


def _run_chapter16(repo: MarketDataRepository) -> ChapterResult:
    """Trend and carry legs allocated by their relative performance.

    Each leg is a buffered, cost-charged backtest of both instruments; the
    allocation weight is smoothed with ``span=30`` (BUG-005 fixed) and lagged one
    day (BUG-020 fixed); the carry smoothing uses ``span=`` (BUG-004 fixed).

    AFTS: ch16 · original: chapter16 (``__main__``)
    """
    trend = run_backtest(load_config(CONFIG_DIR / "ch16_trend_leg.yaml"), repo)
    carry = run_backtest(load_config(CONFIG_DIR / "ch16_carry_leg.yaml"), repo)
    weight = allocation_weight(
        trend.portfolio_returns, carry.portfolio_returns, trend.config.risk_target
    )
    allocated = allocate_between_strategies(
        trend.portfolio_returns, carry.portfolio_returns, weight
    )
    return ChapterResult(
        outputs={
            "perc_return_agg_trend": trend.portfolio_returns,
            "perc_return_agg_carry": carry.portfolio_returns,
            "allocation_weight": weight,
            "perc_return_allocated": allocated,
        },
        stats={
            "trend": trend.stats["aggregate"],
            "carry": carry.stats["aggregate"],
            "allocated": calculate_stats(allocated),
        },
    )


def _run_tactic4(repo: MarketDataRepository) -> ChapterResult:
    """The chapter 11 trend and carry backtest of SP500 and US10, plus portfolio risk.

    The original script stops after the backtest (NOTE-018); the added output
    ``portfolio_risk`` is ours (``AFTS: new``): the annualised expected standard
    deviation of the buffered positions' return, as a fraction of capital, from the
    covariances of the chapter 25 estimator. The carry smoothing uses ``span=``
    (BUG-004 fixed).

    AFTS: tactic4 · original: tactic4 (``__main__``)
    """
    config = load_config(CONFIG_DIR / "tactic4.yaml")
    result = run_backtest(config, repo)
    inputs = prepare_inputs(config, repo)
    covariances = covariance_matrices(
        {code: item.adjusted for code, item in inputs.items()},
        {code: item.current for code, item in inputs.items()},
        {code: item.vol for code, item in inputs.items()},
    )
    weights = position_weights(
        {code: result.traded_positions[code] for code in inputs},
        {code: item.current for code, item in inputs.items()},
        {code: item.fx for code, item in inputs.items()},
        {code: item.multiplier for code, item in inputs.items()},
        config.capital,
    )
    risk = portfolio_risk(weights, covariances)
    chapter = _chapter_result(result)
    outputs = dict(chapter.outputs)
    outputs["portfolio_risk"] = risk
    stats = dict(chapter.stats)
    stats["extra"] = {
        "mean_portfolio_risk": float(risk.mean()),
        "max_portfolio_risk": float(risk.max()),
    }
    return ChapterResult(outputs=outputs, stats=stats, backtest=result)


MEAN_REVERSION_SETTINGS: dict[str, MeanReversionSettings] = {
    "SP500_micro": MeanReversionSettings(
        multiplier=5, commission=0.6, spread=0.25, tick_size=0.25, weight=0.5
    ),
    "US10": MeanReversionSettings(
        multiplier=1000, commission=1.51, spread=1 / 64, tick_size=1 / 64, weight=0.5
    ),
    "US2": MeanReversionSettings(
        multiplier=2000,
        commission=1.51,
        spread=(1 / 8) * (1 / 32),
        tick_size=(1 / 8) * (1 / 32),
        weight=0.3333,
    ),
}
"""Settings of the chapter 26 and 27 ``__main__`` blocks; recipes run SP500_micro."""
_MEAN_REVERSION_CODE = "SP500_micro"


def _mean_reversion_result(
    repo: MarketDataRepository,
    code: str,
    simulate: Callable[[MeanReversionInputs], EventResult] = run_mean_reversion,
) -> ChapterResult:
    """Simulate a mean-reversion strategy on one instrument and name the outputs.

    ``simulate`` runs the strategy (chapter 26 by default); the outputs carry the
    names of the golden masters, the statistics are monthly (NOTE-021).

    AFTS: ch26 · original: chapter26 (``__main__``)
    """
    instrument = repo.catalogue().get(code)
    if instrument.currency is None:
        raise ValueError(f"No currency for {code!r} in the instrument catalogue")
    inputs = prepare_mean_reversion(
        repo.daily_prices(code),
        repo.hourly_prices(code),
        repo.fx_rate(instrument.currency),
        MEAN_REVERSION_SETTINGS[code],
    )
    result = simulate(inputs)
    short = ORIGINAL_CODES[code]
    outputs: dict[str, pd.Series | pd.DataFrame] = {
        f"equilibrium__{short}": result.equilibrium,
        f"price_vol__{short}": result.price_vol,
        f"forecast__{short}": result.forecast,
        f"average_position__{short}": inputs.average_position,
        f"trade_qty__{short}": result.trades["qty"],
        f"trade_price__{short}": result.trades["price"],
        f"position__{short}": result.position,
        f"perc_return__{short}": result.perc_return,
    }
    if result.trend_forecast is not None:
        outputs[f"trend_forecast__{short}"] = result.trend_forecast
    if result.attenuation is not None:
        outputs[f"attenuation__{short}"] = result.attenuation
    return ChapterResult(
        outputs=outputs,
        stats={"monthly": calculate_stats(result.perc_return, Frequency.MONTH)},
    )


def _run_chapter26(repo: MarketDataRepository) -> ChapterResult:
    """Fast mean reversion of SP500_micro on the hourly event simulator.

    Daily values count as known from the next midnight (BUG-028 fixed).

    AFTS: ch26 · original: chapter26 (``__main__``)
    """
    return _mean_reversion_result(repo, _MEAN_REVERSION_CODE)


def _run_chapter27(repo: MarketDataRepository) -> ChapterResult:
    """Fast mean reversion with trend and vol overlays on SP500_micro.

    Daily values, the trend sign and the attenuation count as known from the next
    midnight (BUG-028); no order opposes the trend (BUG-029).

    AFTS: ch27 · original: chapter27 (``__main__``)
    """
    return _mean_reversion_result(
        repo,
        _MEAN_REVERSION_CODE,
        simulate=lambda inputs: run_mean_reversion(inputs, overlays=True),
    )


def _code(short: str) -> str:
    return next(c for c, s in _CORRELATION_CODES.items() if s == short)


def _run_handcrafting(repo: MarketDataRepository) -> ChapterResult:
    """Handcrafted weights for the example returns' instruments.

    AFTS: ch4 · original: chapter4_handcrafting (``__main__``)
    """
    corr = repo.example_returns().corr()
    trace: list[list[list[str]]] = []
    weights = handcraft_weights(corr, trace=trace).sort_index()
    splits = pd.DataFrame(
        [["|".join(first), "|".join(second)] for first, second in trace],
        columns=["first", "second"],
    )
    return ChapterResult(
        outputs={"weights": weights, "splits": splits},
        stats={"extra": {"n_splits": len(trace)}},
    )


def _run_selection(repo: MarketDataRepository) -> ChapterResult:
    """Static instrument selection (BUG-012 and BUG-013 fixed).

    AFTS: ch4 · original: chapter4_static_instrument_selection (``__main__``)
    """
    corr = repo.example_returns().corr()
    catalogue = repo.catalogue()
    known = set(catalogue.codes())
    instruments = [catalogue.get(c) for c in corr.columns if c in known]
    universe, excluded = selection_universe(instruments, corr)
    steps = static_selection(
        universe,
        corr,
        capital=50_000_000,
        risk_target=0.2,
        approx_number_of_instruments=5,
        approx_idm=2.5,
        position_turnover=5,
        pre_cost_sr=0.4,
    )
    frame = pd.DataFrame(
        {
            "selected": ["|".join(s.selected) for s in steps],
            "sr": [s.sr for s in steps],
        }
    )
    return ChapterResult(
        outputs={"steps": frame, "excluded": pd.DataFrame({"code": excluded})},
        stats={"extra": {"n_steps": len(steps), "n_excluded": len(excluded)}},
    )


def _chapter_result(result: BacktestResult) -> ChapterResult:
    """Name the outputs of a backtest as in the golden masters."""
    config = result.config
    buffered = config.position_management.method == "buffering"
    optimised = config.position_management.method == "dynamic_optimisation"
    outputs: dict[str, pd.Series | pd.DataFrame] = {}
    stats: dict[str, dict[str, float]] = {}
    for code in config.instruments:
        short = ORIGINAL_CODES.get(code, code)
        outputs[f"vol__{short}"] = result.vols[code].values  # noqa: PD011
        outputs[f"average_position__{short}"] = result.average_positions[code]
        outputs[f"position__{short}"] = result.positions[code]
        if buffered:
            outputs[f"buffered_position__{short}"] = result.traded_positions[code]
        if optimised:
            outputs[f"optimised_position__{short}"] = result.traded_positions[code]
        if result.forecasts is not None:
            outputs[f"forecast__{short}"] = result.forecasts[code]
        outputs[f"perc_return__{short}"] = result.instrument_returns[code]
        stats[short] = result.stats[code]
    outputs["perc_return_agg"] = result.portfolio_returns
    stats["aggregate"] = result.stats["aggregate"]
    return ChapterResult(outputs=outputs, stats=stats, backtest=result)


def _run_synthetic(config_name: str, repo: MarketDataRepository) -> ChapterResult:
    """A backtest of synthetic instruments, with their built price and carry.

    Adds ``adjusted__X``, ``current__X`` and ``carry__X`` (the synthetic's own
    series, from ``prepare_inputs``) to the usual outputs. Every output stays on the
    synthetic's own dates (NOTE-011, NOTE-028: the original shows positions on the
    base component's calendar instead).

    AFTS: ch28 · original: chapter28 (``__main__``)
    """
    config = load_config(CONFIG_DIR / config_name)
    result = _chapter_result(run_backtest(config, repo))
    # a second read and vol estimate, for the built series only: a few seconds
    inputs = prepare_inputs(config, repo)
    outputs = dict(result.outputs)
    for code in config.synthetic:
        item = inputs[code]
        outputs[f"adjusted__{code}"] = item.adjusted
        outputs[f"current__{code}"] = item.current
        if item.carry is not None:
            outputs[f"carry__{code}"] = item.carry
    return ChapterResult(outputs=outputs, stats=result.stats, backtest=result.backtest)


def _run_chapter28(repo: MarketDataRepository) -> ChapterResult:
    """Relative value: the US10 and US5 spread through the chapter 11 pipeline.

    AFTS: ch28 · original: chapter28 (``__main__``)
    """
    return _run_synthetic("ch28_relative_value_bonds.yaml", repo)


def _run_chapter29(repo: MarketDataRepository) -> ChapterResult:
    """Relative value: the US5, US2 and US10 triplet.

    AFTS: ch29 · original: chapter29 (``__main__``)
    """
    return _run_synthetic("ch29_triplet_bonds.yaml", repo)


def _run_chapter30(repo: MarketDataRepository) -> ChapterResult:
    """Calendar spread triplet: the VIX second series against the first and third.

    AFTS: ch30 · original: chapter30 (``__main__``, triplet)
    """
    return _run_synthetic("ch30_calendar_vix.yaml", repo)


def _run_chapter30_spread(repo: MarketDataRepository) -> ChapterResult:
    """Calendar spread: the VIX second series against the first (BUG-032 fixed).

    AFTS: ch30 · original: chapter30 (``__main__``, spread)
    """
    return _run_synthetic("ch30_calendar_vix_spread.yaml", repo)


def _run_dynamic(config_name: str, repo: MarketDataRepository) -> ChapterResult:
    """Dynamically optimised positions and the unrounded comparison run.

    The second run uses the same config with ``position_management`` ``none``
    (the original's unrounded positions, from 1982; NOTE-017: the optimised
    returns start in 2000, so the two are not comparable as printed).

    AFTS: ch25 · original: chapter25 (``__main__``)
    """
    config = load_config(CONFIG_DIR / config_name)
    optimised = _chapter_result(run_backtest(config, repo))
    unrounded = run_backtest(
        config.with_updates(position_management={"method": "none"}), repo
    )
    outputs = dict(optimised.outputs)
    for code in config.instruments:
        short = ORIGINAL_CODES.get(code, code)
        outputs[f"perc_return_unrounded__{short}"] = unrounded.instrument_returns[code]
    outputs["perc_return_unrounded_agg"] = unrounded.portfolio_returns
    stats = dict(optimised.stats)
    stats["unrounded"] = unrounded.stats["aggregate"]
    return ChapterResult(outputs=outputs, stats=stats, backtest=optimised.backtest)


def _run_chapter25(repo: MarketDataRepository) -> ChapterResult:
    """Dynamic optimisation of the four-instrument trend portfolio.

    AFTS: ch25 · original: chapter25 (``__main__``)
    """
    return _run_dynamic("ch25_dynamic_optimisation.yaml", repo)


def _run_chapter25_costs(repo: MarketDataRepository) -> ChapterResult:
    """Dynamic optimisation with a cost penalty and a tracking-error buffer.

    AFTS: ch25 · original: chapter25_with_costs_and_buffering (``__main__``)
    """
    return _run_dynamic("ch25_costs_and_buffering.yaml", repo)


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
    ("12", "Adjusted trend", "ch12_adjusted_trend"),
    ("13", "Volatility regime", "ch13_vol_regime"),
    ("14", "Spot trend", "ch14_spot_trend"),
    ("17", "Normalised trend", "ch17_normalised_trend"),
    ("18", "Asset class trend", "ch18_asset_class_trend"),
    ("19", "Cross-sectional momentum", "ch19_cross_sectional_momentum"),
    ("20", "Cross-sectional carry", "ch20_cross_sectional_carry"),
    ("21", "Breakout", "ch21_breakout"),
    ("22", "Value", "ch22_value"),
    ("23", "Acceleration", "ch23_acceleration"),
    ("24", "Skew", "ch24_skew"),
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
        "correlation": Recipe(
            "correlation",
            "Correlation and covariance estimation",
            25,
            ("correlation_estimate.py",),
            None,
            _run_correlation,
        ),
        "4-handcrafting": Recipe(
            "4-handcrafting",
            "Handcrafted portfolio weights",
            4,
            ("chapter4_handcrafting.py",),
            None,
            _run_handcrafting,
        ),
        "4-selection": Recipe(
            "4-selection",
            "Static instrument selection",
            4,
            ("chapter4_static_instrument_selection.py",),
            None,
            _run_selection,
        ),
    }
)
RECIPES["15"] = Recipe(
    "15",
    "Seasonally adjusted carry",
    15,
    ("chapter15.py",),
    None,
    _run_chapter15,
)
RECIPES["16"] = Recipe(
    "16",
    "Dynamic strategy allocation",
    16,
    ("chapter16.py",),
    None,
    _run_chapter16,
)
RECIPES["25"] = Recipe(
    "25",
    "Dynamic optimisation",
    25,
    ("chapter25.py", "chapter25objects_and_functions.py"),
    None,
    _run_chapter25,
)
RECIPES["25-costs-buffering"] = Recipe(
    "25-costs-buffering",
    "Dynamic optimisation with costs and buffering",
    25,
    ("chapter25_with_costs_and_buffering.py",),
    None,
    _run_chapter25_costs,
)
RECIPES["26"] = Recipe(
    "26",
    "Fast mean reversion",
    26,
    ("chapter26.py",),
    None,
    _run_chapter26,
)
RECIPES["27"] = Recipe(
    "27",
    "Fast mean reversion with overlays",
    27,
    ("chapter27.py",),
    None,
    _run_chapter27,
)
RECIPES["28"] = Recipe(
    "28",
    "Relative value: bond spread",
    28,
    ("chapter28.py",),
    None,
    _run_chapter28,
)
RECIPES["29"] = Recipe(
    "29",
    "Relative value: bond triplet",
    29,
    ("chapter29.py", "chapter28.py"),
    None,
    _run_chapter29,
)
RECIPES["30"] = Recipe(
    "30",
    "Calendar spread triplet: VIX",
    30,
    ("chapter30.py", "chapter28.py"),
    None,
    _run_chapter30,
)
RECIPES["30-spread"] = Recipe(
    "30-spread",
    "Calendar spread: VIX",
    30,
    ("chapter30.py", "chapter28.py"),
    None,
    _run_chapter30_spread,
)
RECIPES["tactic4"] = Recipe(
    "tactic4",
    "Portfolio risk from covariances",
    None,
    ("tactic4.py",),
    None,
    _run_tactic4,
)
RECIPES.update(
    {
        rid: _config_recipe(rid, title, int(rid), f"{name}.yaml")
        for rid, title, name in _CONFIGS
    }
)


def recipe_ids() -> list[str]:
    """Recipe ids by leading integer, then suffix; named recipes come last.

    ``4``, ``4-handcrafting``, ``4-selection``, ``5``, ..., ``25``,
    ``25-costs-buffering``, ``26``, ..., ``30``, ``30-spread``, ``correlation``,
    ``tactic4``.

    AFTS: new
    """

    def key(recipe_id: str) -> tuple[bool, int, str]:
        match = re.match(r"\d+", recipe_id)
        if match is None:
            return (True, 0, recipe_id)
        return (False, int(match.group()), recipe_id[match.end() :])

    return sorted(RECIPES, key=key)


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
            f"Unknown recipe {recipe_id!r}; available: {recipe_ids()}"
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
