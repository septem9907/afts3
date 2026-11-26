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
# # 09.3 Paper trading and operations: solutions
#
# Worked answers to the exercises in `09_3_paper_trading_and_operations`. Try them yourself first!

# %%
import numpy as np
import pandas as pd

from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.risk.sizing import minimum_capital
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
catalogue = repo.catalogue()
cfg11 = load_config(CONFIG_DIR / "ch11_trend_and_carry.yaml")
outputs11 = run_recipe("11").outputs
held = pd.DataFrame({"SP500_micro": outputs11["buffered_position__sp500"], "GAS_US": outputs11["buffered_position__gas"]})

# the last dates of the notebook's stale-data table (daily prices and carry tables)
table_dates = pd.DataFrame(
    {
        code: {
            "daily price": repo.daily_prices(code)["adjusted"].dropna().index[-1],
            "carry table": repo.carry(code).dropna().index[-1],
        }
        for code in repo.available("daily")
    }
).T.astype("datetime64[ns]")
LATEST = table_dates.max().max()

# %% [markdown]
# ### Exercise 1: trades, with gaps
#
# 1. `toy_traded`: the total number of contracts traded over the toy table, a gap read as "not held" before the first value and as "unchanged" after the last.
# 2. `trades_tomorrow`: the trade from the second-last to the last row of `held`, per instrument.

# %%
toy = pd.DataFrame({"A": [np.nan, 2.0, 2.0, 5.0, np.nan], "B": [1.0, 1.0, np.nan, -3.0, -3.0]})
toy_filled = toy.ffill().fillna(0)
toy_trades = toy_filled.diff().fillna(toy_filled)
toy_traded = float(toy_trades.abs().sum().sum())
held_filled = held.ffill().fillna(0)
trades_tomorrow = held_filled.diff().iloc[-1]
print(toy_traded)
print(trades_tomorrow.to_dict(), "| gas reads zero because its last row has no value, not because it was checked")

# %%
_checks.check_close(toy_traded, 10.0, "toy_traded")
_tomorrow = pd.Series({c: 0.0 if pd.isna(held[c].iloc[-1]) else held[c].iloc[-1] - held[c].iloc[-2] for c in held.columns})
_checks.check_close(None if trades_tomorrow is None else trades_tomorrow.reindex(held.columns).to_numpy(), _tomorrow.to_numpy(), "trades_tomorrow")

# %% [markdown]
# ### Exercise 2: the capital a portfolio needs
#
# `needed_capital` is the smallest capital at which every instrument of `cfg11` can hold four contracts at its latest data; `binding_code` is the instrument that sets it.

# %%
minimums = {}
for code, spec in cfg11.instruments.items():
    prices = repo.daily_prices(code).dropna()
    sigma = blended_vol(prices["adjusted"], prices["current"]).values.iloc[-1]
    # 4 M p x sigma / (tau IDM w), with x = 1 (US dollars)
    minimums[code] = 4 * catalogue.get(code).multiplier * prices["current"].iloc[-1] * 1.0 * sigma / (cfg11.risk_target * cfg11.idm * spec.weight)
needed_capital = max(minimums.values())
binding_code = max(minimums, key=minimums.get)
print({k: round(v) for k, v in minimums.items()}, "->", round(needed_capital), binding_code)

# %%
_each = {}
for _code, _spec in cfg11.instruments.items():
    _p = repo.daily_prices(_code).dropna()
    _v = blended_vol(_p["adjusted"], _p["current"]).values.iloc[-1]
    _each[_code] = minimum_capital(catalogue.get(_code).multiplier, _p["current"].iloc[-1], 1.0, _v, cfg11.risk_target, cfg11.idm, _spec.weight)
_checks.check_close(needed_capital, max(_each.values()), "needed_capital")
_checks.check_true(None if binding_code is None else binding_code == max(_each, key=_each.get), "binding_code", "the portfolio is only as workable as its hardest instrument")

# %% [markdown]
# ### Exercise 3: write a stale-data check
#
# `lag_gas` and `stale_codes`, measured against `LATEST` (the newest last date of any table), in business days.

# %%
LIMIT_BDAYS = 30


def bdays_behind(code: str) -> int:
    """Monday-to-Friday days between the series' last daily-price date and LATEST."""
    return int(np.busday_count(table_dates.loc[code, "daily price"].date(), LATEST.date()))


lag_gas = bdays_behind("gas_us")
stale_codes = sorted(code for code in table_dates.index if bdays_behind(code) > LIMIT_BDAYS)
print(lag_gas, stale_codes, "| with no limit the list would be", sorted(c for c in table_dates.index if bdays_behind(c) > 0))

# %%
_last = table_dates["daily price"]
_lags = {code: len(pd.bdate_range(_last[code], LATEST)) - 1 for code in _last.index}
_checks.check_close(lag_gas, _lags["gas_us"], "lag_gas")
_checks.check_true(None if stale_codes is None else sorted(stale_codes) == sorted(c for c, n in _lags.items() if n > LIMIT_BDAYS), "stale_codes", "measure against LATEST, not today's date, and use the daily-price column only")
