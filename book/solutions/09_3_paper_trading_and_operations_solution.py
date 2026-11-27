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

# %% [markdown]
# ### Exercise 1: trades, with gaps
#
# `toy_traded` (total contracts traded over the toy table), `trades_tomorrow` (second-last to last row of `held`) and `gas_trade_days` (days on which GAS_US was traded).

# %%
toy = pd.DataFrame({"A": [np.nan, 2.0, 2.0, 5.0, np.nan], "B": [1.0, 1.0, np.nan, -3.0, -3.0]})
toy_filled = toy.ffill().fillna(0)
toy_trades = toy_filled.diff().fillna(toy_filled)
toy_traded = float(toy_trades.abs().sum().sum())
held_filled = held.ffill().fillna(0)
held_trades = held_filled.diff().fillna(held_filled)
trades_tomorrow = held_trades.iloc[-1]
gas_trade_days = int((held_trades["GAS_US"] != 0).sum())
print(toy_traded, trades_tomorrow.to_dict(), gas_trade_days)
print("the plain diff would have counted", int((held["GAS_US"].diff() != 0).sum()), "days for gas, because NaN != 0")

# %%
_checks.check_close(toy_traded, 10.0, "toy_traded")
_tomorrow = pd.Series({c: 0.0 if pd.isna(held[c].iloc[-1]) else held[c].iloc[-1] - held[c].iloc[-2] for c in held.columns})
_checks.check_close(None if trades_tomorrow is None else trades_tomorrow.reindex(held.columns).to_numpy(), _tomorrow.to_numpy(), "trades_tomorrow")
_gas = held["GAS_US"].dropna()
_checks.check_close(gas_trade_days, int((_gas.diff().dropna() != 0).sum() + (_gas.iloc[0] != 0)), "gas_trade_days")

# %% [markdown]
# ### Exercise 2: the capital a portfolio needs
#
# `needed_capital_ten` (ten contracts of every instrument) and `needed_capital_no_idm` (four contracts, IDM of one).

# %%
def capital_for(contracts: int, idm: float) -> float:
    """The largest, over the instruments of cfg11, of N M p x sigma / (tau IDM w), with x = 1 (US dollars)."""
    needs = []
    for code, spec in cfg11.instruments.items():
        prices = repo.daily_prices(code).dropna()
        sigma = blended_vol(prices["adjusted"], prices["current"]).values.iloc[-1]
        needs.append(contracts * catalogue.get(code).multiplier * prices["current"].iloc[-1] * sigma / (cfg11.risk_target * idm * spec.weight))
    return float(max(needs))


needed_capital_ten = capital_for(10, cfg11.idm)
needed_capital_no_idm = capital_for(4, 1.0)
print(round(needed_capital_ten), round(needed_capital_no_idm))

# %%
_ten, _no_idm = [], []
for _code, _spec in cfg11.instruments.items():
    _p = repo.daily_prices(_code).dropna()
    _v = blended_vol(_p["adjusted"], _p["current"]).values.iloc[-1]
    _args = (catalogue.get(_code).multiplier, _p["current"].iloc[-1], 1.0, _v, cfg11.risk_target)
    _ten.append(minimum_capital(*_args, cfg11.idm, _spec.weight, contracts=10))
    _no_idm.append(minimum_capital(*_args, 1.0, _spec.weight))
_checks.check_close(needed_capital_ten, max(_ten), "needed_capital_ten")
_checks.check_close(needed_capital_no_idm, max(_no_idm), "needed_capital_no_idm")

# %% [markdown]
# ### Exercise 3: write a stale-data check
#
# `lag_us10` and `stale_carry_codes`, measured against `AS_OF` in business days; a series that ends after `AS_OF` is not behind.

# %%
AS_OF = pd.Timestamp("2022-10-21")
LIMIT_BDAYS = 10


def bdays_behind(last: pd.Timestamp) -> int:
    """Monday-to-Friday days between a series' last date and AS_OF, never below zero."""
    return max(int(np.busday_count(last.date(), AS_OF.date())), 0)


lag_us10 = bdays_behind(table_dates.loc["us10", "daily price"])
stale_carry_codes = sorted(code for code in table_dates.index if bdays_behind(table_dates.loc[code, "carry table"]) > LIMIT_BDAYS)
print(lag_us10, stale_carry_codes, "| the daily-price column would give", sorted(c for c in table_dates.index if bdays_behind(table_dates.loc[c, "daily price"]) > LIMIT_BDAYS))

# %%
_carry = table_dates["carry table"]
_behind = {code: max(len(pd.bdate_range(_carry[code], AS_OF)) - 1, 0) for code in _carry.index}
_checks.check_close(lag_us10, len(pd.bdate_range(table_dates.loc["us10", "daily price"], AS_OF)) - 1, "lag_us10")
_checks.check_true(None if stale_carry_codes is None else sorted(stale_carry_codes) == sorted(c for c, n in _behind.items() if n > LIMIT_BDAYS), "stale_carry_codes", "use the carry column and AS_OF")
