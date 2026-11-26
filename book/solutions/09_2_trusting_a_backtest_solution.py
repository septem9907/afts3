# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.19.6
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %%
import sys

sys.path.insert(0, "..")

# %%
import _checks
import _helpers

_helpers.setup_plotting()

# %% [markdown]
# # 09.2 Overfitting, look-ahead and how to trust a backtest: solutions
#
# Worked answers to the exercises in `09_2_trusting_a_backtest`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.analytics.stats import calculate_stats
from afts3.chapters import run_recipe
from afts3.constants import BUSINESS_DAYS_IN_YEAR
from afts3.data.parquet import ParquetRepository
from afts3.risk.volatility import blended_vol

N_DAYS = BUSINESS_DAYS_IN_YEAR
repo = ParquetRepository()


def sharpe(returns: pd.Series) -> float:
    return float(calculate_stats(returns.dropna())["sharpe_ratio"])


def sharpe_se(returns: pd.Series, n_boot: int = 500, seed: int = 1) -> dict[str, float]:
    """Sharpe ratio, its standard error (formula, daily variant, bootstrap) and the years of data."""
    r = returns.dropna()
    years = len(r) / N_DAYS
    sr = sharpe(r)
    rng = np.random.default_rng(seed)
    draws = r.to_numpy()[rng.integers(0, len(r), size=(n_boot, len(r)))]
    boot = draws.mean(axis=1) / draws.std(axis=1, ddof=1) * np.sqrt(N_DAYS)
    return {
        "years": years,
        "Sharpe ratio": sr,
        "SE (formula)": float(np.sqrt((1 + sr**2 / 2) / years)),
        "SE (daily variant)": float(np.sqrt((1 + sr**2 / (2 * N_DAYS)) / years)),
        "SE (bootstrap)": float(boot.std()),
    }


# the simulation of the notebook (same settings and seed)
N_STRATEGIES, YEARS_SIM, GOOD, SEED = 1000, 10, 0.5, 2024
DAILY_STD = 0.01


def simulate_sharpes(n: int, years: float, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    returns = rng.normal(0.0, DAILY_STD, size=(n, int(years * N_DAYS)))
    return returns.mean(axis=1) / returns.std(axis=1, ddof=1) * np.sqrt(N_DAYS)


sharpes = simulate_sharpes(N_STRATEGIES, YEARS_SIM, SEED)
se_zero = 1 / np.sqrt(YEARS_SIM)

# the planted forecast of exercise 2 (the black box)
sp500 = repo.daily_prices("SP500_micro").dropna()
price = sp500["adjusted"]
vol_price = blended_vol(price, sp500["current"]).daily_price_terms()
change_over_vol = price.diff() / vol_price.shift(1)


def planted_forecast(price: pd.Series, vol_price: pd.Series) -> pd.Series:
    """Someone else's trend forecast (defined here so the notebook runs; do not read it, test it)."""
    fast = price.shift(-2).ewm(span=16, min_periods=2).mean()
    slow = price.ewm(span=64, min_periods=2).mean()
    return ((fast - slow) / vol_price * 4.1).clip(-20, 20)


forecast = planted_forecast(price, vol_price)

# %% [markdown]
# ### Exercise 1: how long until a Sharpe ratio is believable?
#
# Take recipe 10 (carry on its own, 04.1): `returns10` below. Compute, **by hand**:
#
# - `sr10`: its yearly Sharpe ratio, from the mean and standard deviation of the daily returns;
# - `se10`: its standard error by the formula above (with $Y$ the years of data);
# - `years_needed`: how many years of data a strategy **with this same Sharpe ratio** would need for the Sharpe ratio to be two standard errors from zero.

# %%
returns10 = run_recipe("10").backtest.portfolio_returns.dropna()
years = len(returns10) / N_DAYS
sr10 = returns10.mean() * N_DAYS / (returns10.std() * np.sqrt(N_DAYS))
se10 = np.sqrt((1 + sr10**2 / 2) / years)
# SR = 2 * sqrt((1 + SR^2/2) / Y)  =>  Y = 4 (1 + SR^2/2) / SR^2
years_needed = 4 * (1 + sr10**2 / 2) / sr10**2
print(f"Sharpe ratio {sr10:.3f} over {years:.1f} years: standard error {se10:.3f}; years needed {years_needed:.0f}")

# %%
_boot = sharpe_se(returns10)
_checks.check_close(sr10, sharpe(returns10), "sr10")
_checks.check_true(
    None if se10 is None else abs(se10 / _boot["SE (bootstrap)"] - 1) < 0.2,
    "se10",
    "an independent bootstrap of the same returns gives an error of nearly this size; check the years of data and the square root",
)
_grid = np.arange(1, 1000.0, 0.01)
_needed = _grid[np.argmax(abs(_boot["Sharpe ratio"]) / np.sqrt((1 + _boot["Sharpe ratio"] ** 2 / 2) / _grid) >= 2)]
_checks.check_close(None if years_needed is None else round(years_needed, 1), round(float(_needed), 1), "years_needed")

# %% [markdown]
# ### Exercise 2: find a planted look-ahead by shifting
#
# Below is `planted_forecast`, a trend forecast for the S&P 500 (an EWMAC like 03.4's) that **someone else wrote**. It contains look-ahead of a whole number of days. Treat it as a black box: **do not read its body**; find the leak with the shift test.
# The profit series to use is `forecast.shift(1 + d) * change_over_vol`, where `change_over_vol` is the day's price change divided by the previous day's volatility in price points, and `d` is the number of **extra** days of delay (zero is the honest alignment the engine uses:
# yesterday's forecast, today's change). Set:
#
# - `sr_leaky`: the yearly Sharpe ratio of that profit series with `d = 0`;
# - `sr_delayed`: the same with `d = 1`;
# - `lead_days`: how many days ahead the forecast peeks, i.e. the smallest `d` for which the Sharpe ratio has dropped to the level of the larger delays (try `d` from zero to four).

# %%
def profit_sharpe(d: int) -> float:
    profit = (forecast.shift(1 + d) * change_over_vol).dropna()
    return float(profit.mean() / profit.std() * np.sqrt(N_DAYS))


by_delay = {d: profit_sharpe(d) for d in range(5)}
print({d: round(v, 3) for d, v in by_delay.items()})
sr_leaky, sr_delayed = by_delay[0], by_delay[1]
# delays 0 and 1 are still leaky, delay 2 removes it and later delays change little: the forecast peeks two days ahead
lead_days = next(d for d in range(1, 5) if by_delay[d] < 0.5 * by_delay[0])

# %%
def _profit_sharpe(delay: int) -> float:
    joined = pd.concat([forecast.shift(1 + delay), change_over_vol], axis=1, keys=["f", "c"]).dropna()
    daily = joined["f"] * joined["c"]
    return float(daily.mean() / daily.std(ddof=1) * np.sqrt(N_DAYS))


_by_delay = [_profit_sharpe(d) for d in range(5)]
_leak = next(d for d in range(1, 5) if _by_delay[d] < 0.5 * _by_delay[0])  # first delay at which at least half of the Sharpe ratio is gone
_checks.check_close(sr_leaky, _by_delay[0], "sr_leaky")
_checks.check_close(sr_delayed, _by_delay[1], "sr_delayed")
_checks.check_close(lead_days, _leak, "lead_days")

# %% [markdown]
# ### Exercise 3: count the extreme ones
#
# Use `sharpes` from the simulation above (a thousand zero-edge strategies of `YEARS_SIM` years) and the threshold `GOOD`. Set:
#
# - `n_extreme`: how many strategies have a Sharpe ratio **beyond `GOOD` in either direction** (above `GOOD` or below minus `GOOD`);
# - `typical_best_of_13`: split the first 988 strategies, in order, into 76 groups of 13 (as if each group were a Part V of thirteen tries), take the best Sharpe ratio in each group, and report the **median** of those 76 bests.

# %%
n_extreme = int((np.abs(sharpes) > GOOD).sum())
groups = sharpes[:988].reshape(76, 13)  # one row per group of thirteen tries
typical_best_of_13 = float(np.median(groups.max(axis=1)))
print(n_extreme, round(typical_best_of_13, 3), "| one try would give a typical value near zero")

# %%
_sorted = np.sort(sharpes)
_checks.check_close(n_extreme, (len(_sorted) - np.searchsorted(_sorted, GOOD, side="right")) + np.searchsorted(_sorted, -GOOD, side="left"), "n_extreme")
_reference = np.median(np.random.default_rng(12345).normal(0.0, se_zero, size=(20000, 13)).max(axis=1))
_checks.check_true(
    None if typical_best_of_13 is None else abs(typical_best_of_13 / _reference - 1) < 0.2,
    "typical_best_of_13",
    "the best of thirteen is a maximum, taken inside each group, before the median across groups",
)
