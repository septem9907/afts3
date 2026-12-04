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
import _checks
import _helpers

_helpers.setup_plotting()

# %% [markdown]
# # 09.3 Paper trading and operations; what Interactive Brokers and pysystemtrade add, and the book wrap-up
#
# ## Where this comes from
#
# A backtest ends with a table of positions, one row per day. A real account needs something else: **tomorrow's trades**, as whole contracts, from data you have checked, sent to a broker, and recorded. The distance between the two is not mathematics. It is plumbing, routine and a few habits, and it is a gap this notebook cannot measure: a backtest has no data about it. This notebook walks through the first part of the gap with code you can run (the trades, the capital, the checks on the data) and describes the rest in general terms.
#
# There is no AFTS chapter and no original file behind the operational part: `afts3` has no live trading in this version (the project's intent lists it as out of scope for v3.0). What the notebook uses is the package you already know: recipe 11, the minimum-capital formula of chapter 2, the buffering of chapter 8 and the data repository of 00.3.
# The second half of the notebook is the **wrap-up of the whole book**: the four things the book set out to teach, each mapped to the notebooks that teach it, each with one cell that computes something with `afts3`.
#
# | | |
# |---|---|
# | AFTS chapter | none for the operations; the wrap-up draws on the whole book (chapter 2 minimum capital, chapter 8 buffering, chapters 9 to 11 and 25) |
# | Original file | none (the checks and the trade list are new in `afts3`); `chapter2.py` (`calculate_minimum_capital`) and `chapter8.py` (`apply_buffering_to_positions`) for the formulas reused |
# | `afts3` modules | `afts3.data.parquet` (`ParquetRepository`), `afts3.chapters` (`run_recipe`, `CONFIG_DIR`), `afts3.backtest.engine` (`run_backtest`), `afts3.config.models` (`load_config`, `with_updates`), `afts3.risk.sizing` (`minimum_capital`, `position_variable_risk`), `afts3.risk.volatility` (`blended_vol`), `afts3.analytics.stats` |
# | Recipe ids | `11` (the worked example), `25` (the small-account recap) |
# | Bug-log entries | [NOTE-024](../docs/bug-log.md) (the daily S&P 500 and US10 data end earlier than the rest; the notebook computes the dates), [NOTE-014](../docs/bug-log.md) (dynamic-optimisation positions live on the union of all instruments' calendars, so there are rows after an instrument's data ends; the notebook prints what recipe 25 holds on them) |
#
# Everything here is a **description of this data and of a way of working**. It is not advice, it does not say that any strategy works, and nothing here talks to a broker. The "today" of the notebook is the last date in the data.

# %% [markdown]
# ## Why this matters
#
# 1. **The best backtest is worthless if you cannot place its trades.** A position of a fraction of a contract does not exist. A trade list built from a position table with gaps in it can be wrong in ways that look fine. We build the list, and we see how a gap (`NaN`) changes it.
# 2. **Data fails quietly.** A price file that stopped updating, a spike that is a typing error, a roll that did not happen: none of them raises an error in Python. The system carries on with yesterday's number. The checks in this notebook are what turns a quiet failure into a noisy one.
# 3. **Paper trading is the cheapest test there is.** A pretend account on live prices costs nothing and tests the one thing a backtest cannot: whether your whole routine works, day after day, without you improvising. It does **not** tell you whether the strategy is good (we compute why).
# 4. **You should know what you would be taking on.** A broker connection and a production system are real engineering. Knowing in general what they add lets you decide, with your eyes open, whether and when to go there.
# 5. **The book ends here, so it should say what you can now do.** The wrap-up checks, with code, that you can explain and implement the four things the book promised.

# %% [markdown]
# ## Learning objectives
#
# - Turn a table of buffered positions into tomorrow's trades, treating missing values correctly, and explain why trades are whole contracts.
# - Compute the capital a portfolio needs for its instruments to hold a sensible number of contracts.
# - Write three operational checks on a data repository: stale data, price spikes measured in vol units, and rolls (changes of contract date); say what each can and cannot tell you.
# - Say what paper trading can test and what it cannot, with a number.
# - Say in general terms what a broker connection and a production system add to a research package, and what the project's intent lists as future versions.
# - Map each learning outcome of the book to its notebooks and recompute one thing for each with `afts3`.
#
# ## Prerequisites
#
# - 01.5 (minimum capital), 03.5 (buffering), 04.2 (recipe 11), 06.1 and 06.2 (whole contracts and dynamic optimisation), 09.1 (running recipes and configs), 09.2 (look-ahead, standard errors and why paper trading comes first).

# %% [markdown]
# ## Intuition first
#
# ### A flight simulator, a training flight, a passenger flight
#
# - A **backtest** is a flight simulator. It is a good way to learn what an aircraft does. It cannot catch a flat tyre, a late fuel truck or a pilot who forgets a step.
# - **Paper trading** is a training flight with an instructor and no passengers. Everything is real except the consequences: real live data, a real daily routine, a pretend account.
# - **Live trading** carries passengers. Nobody should do it before the training flight has gone well for long enough.
#
# Before every real flight there is a **pre-flight checklist**: a short list of things to look at, each of which has once been the cause of a problem. The operational checks below are the checklist of a daily futures system: *is the data fresh, did anything move absurdly, did a contract change?*
#
# ### What one evening looks like
#
# For a system that trades once a day, the routine is a loop. Today's notebook does the first four steps on stored data; steps five and six are what a broker connection and a production system add.
#
# | Step | What happens | In this notebook |
# |---|---|---|
# | 1 | New prices arrive | the repository (stored files, here) |
# | 2 | **Check the data** | stale data, spikes, rolls |
# | 3 | Compute the wanted positions | the recipe's buffered positions |
# | 4 | **Compare** with what you hold; list the trades | tomorrow's trades |
# | 5 | Send the orders; record the fills | a broker connection (described) |
# | 6 | **Reconcile** (your records against the broker's) and report | a production system (described) |
#
# First the set-up: imports, the repository, and one run of recipe 11, the trend-and-carry strategy of 04.2 on the S&P 500 and natural gas. We reuse that one run throughout.

# %%
import time

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.analytics.stats import calculate_stats
from afts3.backtest.engine import run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.constants import BUSINESS_DAYS_IN_YEAR
from afts3.data.parquet import ParquetRepository
from afts3.risk.sizing import minimum_capital, position_variable_risk
from afts3.risk.volatility import blended_vol

T0 = time.perf_counter()
repo = ParquetRepository()
catalogue = repo.catalogue()
cfg11 = load_config(CONFIG_DIR / "ch11_trend_and_carry.yaml")
result11 = run_recipe("11")
outputs11 = result11.outputs
print("recipe 11 instruments and weights:", {code: spec.weight for code, spec in cfg11.instruments.items()})
print(f"capital {cfg11.capital:,.0f} | risk target {cfg11.risk_target} | IDM {cfg11.idm} | position management: {cfg11.position_management.method}")

# %% [markdown]
# ## The maths, explained
#
# Three small formulas carry the notebook. Each is explained symbol by symbol and used below.
#
# ### A trade is a change of position
#
# $$q_t = N_t - N_{t-1}$$
#
# - $N_t$: the position held after the decision on day $t$, in contracts (negative is short).
# - $q_t$: the trade needed on day $t$ to get there from yesterday's position: contracts bought (positive) or sold (negative).
#
# Python's `diff()` computes exactly this, but a table with gaps needs one extra step first: a missing value must be read as "not held" before the difference is taken (below).
#
# ### Minimum capital of a portfolio
#
# A strategy sized to a risk target needs a certain account size before whole contracts stop hurting. 01.5 derived the minimum capital from the position formula and Carver's rule of at least four contracts, and the package computes it with `minimum_capital`.
# In a portfolio each instrument gets only a share of the capital, so the formula takes the portfolio's multiplier and the instrument's weight:
#
# $$C_{\min} = \frac{N\, M\, p\, x\, \sigma}{\tau \cdot \text{IDM} \cdot w}$$
#
# - $N$: the number of contracts you want to be able to hold, four (Carver's rule of thumb);
# - $M$, $p$, $x$: the contract's multiplier, its latest price and the exchange rate to your account currency, so $M p x$ is the money value of one contract;
# - $\sigma$: the instrument's latest yearly volatility as a fraction (the blended estimate of 01.4), so $M p x \sigma$ is how many dollars **one contract** typically moves in a year;
# - $\tau$: your risk target (a fraction of capital per year);
# - IDM and $w$: the instrument diversification multiplier and the instrument's weight (02.1): the instrument's share of the risk budget is $\tau \cdot \text{IDM} \cdot w$.
#
# Read it as: *the capital at which the instrument's share of the risk budget buys $N$ contracts' worth of yearly risk.* A **lower** risk target, a **smaller** weight or a **more volatile** contract each push the minimum up.
#
# ### A move in vol units
#
# $$z_t = \frac{P_t - P_{t-1}}{\sigma_{t-1}}$$
#
# - $P_t$: the back-adjusted price on day $t$ (00.2); its change is the real profit or loss of one contract;
# - $\sigma_{t-1}$: yesterday's daily volatility in price points (the blended estimate of 01.4; the **previous** day's, so that a spike cannot hide itself by raising the estimate);
# - $z_t$: how many "usual days" the move was worth. A reading of one is a move of the usual size; a reading of five is five times the usual daily size.
#
# The standard error of a Sharpe ratio, used in the paper-trading section, is the formula of 09.2.

# %% [markdown]
# ## Build it yourself
#
# The next sections are hands-on: tomorrow's trades and minimum capital (exercises 1 and 2), then three checks on the repository (exercise 3), then paper trading. Each shows the code, then reads the output.

# %% [markdown]
# ## From a backtest to tomorrow's trades
#
# ### The positions you hold
#
# Recipe 11 returns, for each instrument, the **optimal position** (the position the forecast asks for, a fractional number of contracts) and the **buffered position** (what a buffered account holds: the optimal position kept inside a no-trade band, rounded to whole contracts, 03.5).
# We put the two side by side for the last few rows. For the S&P 500 and gas the rows are on one shared date index, so a row can exist with no value in it.

# %%
held = pd.DataFrame({"SP500_micro": outputs11["buffered_position__sp500"], "GAS_US": outputs11["buffered_position__gas"]})
optimal = pd.DataFrame({"SP500_micro": outputs11["position__sp500"], "GAS_US": outputs11["position__gas"]})
print("last row of the table:", held.index[-1].date(), "| last row with a value, per column:", {c: str(held[c].last_valid_index().date()) for c in held})
print("rows without a value (NaN), per column:", held.isna().sum().to_dict())
pd.concat({"optimal": optimal, "held (buffered)": held}, axis=1).tail(6).round(2)

# %% [markdown]
# **Read the table.** The S&P 500 has a position on every row; its held position is a whole number and sits close to the optimal one without matching it (the buffer keeps it inside a band and moves it only when it leaves the band). Gas has **no value** on the last rows: its data ended earlier than the S&P 500's
# (we check the dates properly below). The row exists because the table is built on the union of the instruments' dates, but there is nothing in it.
#
# ### From positions to trades
#
# A **trade** is the change in position from one day to the next ($q_t = N_t - N_{t-1}$, above). A table with gaps needs one extra step before `diff()`. A missing value must be read as **"not held"** before the difference is taken: the position starts at zero before the instrument's first row, and after its last row we have to decide what we hold. The book's lesson since 06.3 is `ffill().fillna(0)`: carry the last known position forward, and read what is still empty (before the first value) as zero.
# We show what goes wrong without it.

# %%
plain_diff = held.diff()
filled = held.ffill().fillna(0)
trades = filled.diff().fillna(filled)  # the first row's trade is the position itself
comparison = pd.DataFrame(
    {
        "last row, plain diff": plain_diff.iloc[-1],
        "days 'traded' by the plain diff (!= 0)": (plain_diff != 0).sum(),
        "position held after the last row, ffill().fillna(0)": filled.iloc[-1],
    }
)
comparison.T

# %% [markdown]
# **What is measured.** For gas, the plain `diff()` gives `NaN` on the last row (no number to act on) and, counted over the whole history, it calls every empty row a trade, because `NaN != 0` is true: the plain count is far above the number of days on which gas's position can really have changed (exercise 1 asks you for that number).
# For the S&P 500 the plain count includes the first row, where `diff()` has nothing to subtract.
#
# **But read the gas column honestly.** `ffill()` carries gas's last position forward, so the trade on gas's empty last row is zero. That is a *convention*, not knowledge: zero here means "no data, so no change", and from a trader's seat "no trade needed" and "no data" look the same. The routine must therefore run the data checks **before** it
# trusts a trade list. That is why they come next.
#
# ### Whole contracts
#
# A broker accepts whole contracts, so every trade is a whole number. Two ways to get there differ more than they look.
#
# 1. **Round the position, then take differences.** The held position is always a whole number and always within half a contract of the wanted one. (This is what the buffered positions above do: the band edges are rounded.)
# 2. **Round each day's trade.** A trade of a third of a contract rounds to zero every day, and the position never moves. Errors accumulate.
#
# We compare the two on the unbuffered S&P 500 position of the same configuration (buffering switched off with `with_updates`).

# %%
unbuffered = run_backtest(cfg11.with_updates(position_management={"method": "none"}), repo)
ideal = unbuffered.positions["SP500_micro"].dropna()
way1 = ideal.round()  # the position held, rounded
way2 = ideal.diff().fillna(ideal).round().cumsum()  # the position you reach if each trade is rounded
print(f"the unbuffered S&P 500 position is fractional: {not np.allclose(ideal, ideal.round())} | largest absolute position {ideal.abs().max():.0f} contracts")
print(f"way 1, round the position: largest gap to the wanted position {(way1 - ideal).abs().max():.2f} contracts")
print(f"way 2, round each trade: largest gap to the wanted position {(way2 - ideal).abs().max():.2f} contracts")
print(f"held positions of recipe 11 (buffered) are all whole numbers: {bool(np.allclose(held.dropna(), held.dropna().round()))}")
print(
    f"contracts traded over the history, S&P 500: unbuffered and rounded {way1.diff().abs().sum():,.0f} | buffered (recipe 11) {held['SP500_micro'].diff().abs().sum():,.0f}"
)

# %% [markdown]
# **What is measured.** Rounding the position keeps the gap below one contract; rounding the trades lets it grow to many contracts, which is an account that no longer holds what the strategy asked for. The last line repeats the point of 03.5 and 06.3 in contracts: buffering trades far fewer of them.
# In a live account the *whole-contract* step is also where small accounts hurt: 06.1 and 06.2 showed that rounding position by position can remove an instrument or distort the risk, and that is what dynamic optimisation addresses. We return to it in the wrap-up.

# %% [markdown]
# ### Exercise 1: trades, with gaps
#
# 1. A toy position table with gaps, `toy`, is below. Each column is an instrument, each row a day, and the position of an instrument before its first value and after its last value is not known to the table. Set `toy_traded` to the **total number of contracts traded** (sum of absolute trades, all rows, both columns), reading a gap as "not held" before the first value and as "unchanged" after the last. Work it out by hand on the printed table first.
# 2. Set `trades_tomorrow` to a Series indexed by the instrument codes of `held`: the trade that takes yesterday's holdings (the second-last row of `held`) to the last row of `held`, for each instrument.
# 3. Set `gas_trade_days` to the number of days on which `GAS_US` was traded over its whole history: days on which its held position differs from the position of the day before (the position is zero before the first value).

# %%
toy = pd.DataFrame({"A": [np.nan, 2.0, 2.0, 5.0, np.nan], "B": [1.0, 1.0, np.nan, -3.0, -3.0]})
print(toy)

# %%
toy_traded = None  # TODO: total contracts traded over the toy table
trades_tomorrow = None  # TODO: Series with the index of held.columns
gas_trade_days = None  # TODO: number of days on which GAS_US was traded

# %%
_toy_held = toy.ffill().fillna(0.0).to_numpy()  # gap = not held before the first value, unchanged after the last
_checks.check_close(toy_traded, np.abs(np.diff(_toy_held, axis=0, prepend=0.0)).sum(), "toy_traded")
_tomorrow = pd.Series({c: 0.0 if pd.isna(held[c].iloc[-1]) else held[c].iloc[-1] - held[c].iloc[-2] for c in held.columns})
_checks.check_close(None if trades_tomorrow is None else trades_tomorrow.reindex(held.columns).to_numpy(), _tomorrow.to_numpy(), "trades_tomorrow")
_gas = held["GAS_US"].dropna()
_checks.check_close(gas_trade_days, int((_gas.diff().dropna() != 0).sum() + (_gas.iloc[0] != 0)), "gas_trade_days")

# %% [markdown]
# ## Minimum capital
#
# The formula is the one of the maths section: the capital at which the instrument's share of the risk budget buys the wanted number of contracts (`minimum_capital`, 01.5).
# We compute it for each instrument of recipe 11 from its latest data.

# %%
def latest_inputs(code: str) -> dict[str, float | str]:
    """Latest multiplier, price, yearly volatility and currency of an instrument (from its own last row)."""
    prices = repo.daily_prices(code).dropna()
    vol = blended_vol(prices["adjusted"], prices["current"]).values.iloc[-1]
    item = catalogue.get(code)
    return {"last date": str(prices.index[-1].date()), "currency": item.currency, "multiplier": item.multiplier, "price": float(prices["current"].iloc[-1]), "yearly vol": float(vol)}


capital_rows = {}
for code, spec in cfg11.instruments.items():
    row = latest_inputs(code)
    row["weight"] = spec.weight
    row["minimum capital"] = minimum_capital(row["multiplier"], row["price"], 1.0, row["yearly vol"], cfg11.risk_target, cfg11.idm, spec.weight)
    capital_rows[code] = row
capital_table = pd.DataFrame(capital_rows).T
print(f"configured capital: {cfg11.capital:,.0f} | the fx rate is 1 because the currency column reads USD for every instrument: {set(capital_table['currency']) == {'USD'}}")
capital_table

# %% [markdown]
# **Read the table.** The two instruments need very different amounts although they have the same weight: what matters is the money moved by one contract against the volatility, as in 01.5. The configured capital is compared with the **largest** of the two minimums below, because a
# portfolio is only as workable as its hardest instrument.

# %%
largest_minimum = float(capital_table["minimum capital"].max())
print(f"largest minimum capital in the portfolio: {largest_minimum:,.0f} (instrument {capital_table['minimum capital'].astype(float).idxmax()}) | configured capital divided by it: {cfg11.capital / largest_minimum:.2f}")

# %% [markdown]
# **What it means.** A ratio above one means that, on the latest data, every instrument has room for at least the four contracts the rule asks for. A ratio below one means at least one instrument would be held in fewer, and the rounding rules of 06.1 apply. Either way the number is **not** a safe-account size: it knows nothing about losses,
# margin or how long a drawdown lasts. It is the point below which the sizing formula stops being a good description of what you hold.

# %% [markdown]
# ### Exercise 2: the capital a portfolio needs
#
# Both answers use `cfg11`, the latest price, the latest `blended_vol` value and the catalogue multiplier of each instrument (the currency is US dollars, so the exchange rate is 1); write the formula yourself, using `repo.daily_prices(code).dropna()` as in the cell above.
#
# - `needed_capital_ten`: the smallest capital at which **every** instrument can hold **ten** contracts, with the configuration's risk target, IDM and weights.
# - `needed_capital_no_idm`: the same for **four** contracts, but for an account that does **not** use the diversification multiplier (IDM of one, the weights unchanged).

# %%
needed_capital_ten = None  # TODO: capital for ten contracts of every instrument
needed_capital_no_idm = None  # TODO: capital for four contracts, IDM = 1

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
# ## Operational checks on the repository
#
# The data repository is where steps 1 and 2 of the evening routine meet. We write three checks that read it through the same `ParquetRepository` the recipes use. Each check gives you a **number or a table to look at**; none of them decides for you.
#
# ### Check 1: stale data
#
# **Stale data** is data that has stopped arriving: a series whose last date is well before the latest date seen anywhere. "Well before" has to be measured against the **other data**, not against the calendar: in this stored data set every series is old by today's date, so
# we ask how far each one is behind the newest. We count **business days** (Monday to Friday; this ignores exchange holidays, so a gap of a day or two is not a signal). The table has one row per instrument and one column per table: daily prices, the carry table (04.1), and the hourly prices that only some instruments have (07.1; the printout below counts them).

# %%
def last_dates() -> pd.DataFrame:
    """Last date with data, per instrument and per table (daily prices, carry, hourly prices)."""
    rows = {}
    hourly = repo.available("hourly")
    for code in repo.available("daily"):
        rows[code] = {
            "daily price": repo.daily_prices(code)["adjusted"].dropna().index[-1],
            "carry table": repo.carry(code).dropna().index[-1],
            "hourly price": repo.hourly_prices(code).dropna().index[-1].normalize() if code in hourly else pd.NaT,
        }
    return pd.DataFrame(rows).T.astype("datetime64[ns]")


def business_days_between(earlier: pd.Timestamp, later: pd.Timestamp) -> int:
    """Monday-to-Friday days from `earlier` (not counted) to `later` (counted); holidays are not known."""
    return int(np.busday_count(earlier.date(), later.date()))


table_dates = last_dates()
LATEST = table_dates[["daily price", "carry table"]].max().max()
behind = table_dates.apply(lambda col: col.map(lambda d: np.nan if pd.isna(d) else business_days_between(d, LATEST)))
print(f"latest date in the daily-price and carry tables: {LATEST.date()}\n")
print("last date per instrument and table:")
print(table_dates.apply(lambda col: col.dt.strftime("%Y-%m-%d")).fillna("-").to_string())
print("\nbusiness days behind that latest date:")
print(behind.fillna(-1).astype(int).replace(-1, "-").to_string())

# %% [markdown]
# **Read the two tables.** Most instruments end on the latest date in both tables. A few do not, and the check finds them without any special knowledge of the data. The next cell says the main facts plainly.

# %%
ends = table_dates["daily price"]
print(f"daily SP500_micro ends {ends['sp500_micro'].date()} and daily US10 ends {ends['us10'].date()}; daily US2 ends {ends['us2'].date()}, and the {int(table_dates['hourly price'].notna().sum())} instruments that have hourly series have them end {table_dates['hourly price'].dropna().max().date()} at the latest.")
print(f"daily series that end before the latest date: {int((table_dates['daily price'] < LATEST).sum())} of {len(table_dates)}")
print(f"{business_days_between(ends['sp500_micro'], LATEST)} business days separate the daily S&P 500 from the latest date, and {business_days_between(ends['gas_us'], LATEST)} separate daily gas, which ends earlier than both.")
print(f"the carry table of SP500_micro ends {table_dates.loc['sp500_micro', 'carry table'].date()}, {business_days_between(table_dates.loc['sp500_micro', 'carry table'], ends['sp500_micro'])} business days before its own daily prices.")
fig, ax = plt.subplots(figsize=(8, 3.2))
behind[["daily price", "carry table"]].plot.barh(ax=ax)
ax.set_xlabel("business days behind the latest date")
ax.set_title("How stale is each series?")
plt.show()

# %% [markdown]
# **What this is.** The daily S&P 500 and US10 series end on the same date, earlier than the rest: that is [NOTE-024](../docs/bug-log.md) in the bug log, and the first sentence above computes it. Gas ends earlier still, and the carry table of the S&P 500 ends before its own prices (those two facts are not in NOTE-024, which lists the price tables; the check found them).
# For the book this is a property of a stored snapshot: it is why recipes 26 and 27 show a frozen last stretch (NOTE-024), and why a result that depends on the last months rests on fewer instruments than the first months did (the count printed above is the number of daily series that stop early).
#
# **In a live system** the same table is a daily alarm: if an instrument's last date falls behind, **do not trade it on that day's numbers**. What to do instead (skip, flatten, use another source) is a decision you make *in advance*, in writing, so that you do not decide it in a hurry. The limit you choose is a judgement: a series that is a day late for a holiday is normal; one that is weeks late is not.
# What the check **cannot** tell you: a series that keeps updating with the same stale value (a price that repeats) has a fresh last date and passes.
#
# ### Exercise 3: write a stale-data check
#
# Suppose the snapshot had been taken earlier, on `AS_OF`: the newest date you know is `AS_OF`, and a series that ends **after** it is simply up to date (zero business days behind). Using `table_dates` (last date per instrument and table) and the same business-day rule, set:
#
# - `lag_us10`: the number of business days by which the **daily-price** series of `us10` is behind `AS_OF`;
# - `stale_codes`: a function `stale_codes(as_of, limit, column)` that returns the sorted list of the repository's instrument names whose series in `column` (`"daily price"` or `"carry table"`) is more than `limit` business days behind `as_of`. It is checked at several settings of the three arguments, so it must work for any of them.

# %%
AS_OF = pd.Timestamp("2022-10-21")
lag_us10 = None  # TODO: business days behind AS_OF for the daily US10 series
stale_codes = None  # TODO: def stale_codes(as_of, limit, column): sorted names more than `limit` business days behind `as_of`

# %%
def _lag(last: pd.Timestamp, as_of: pd.Timestamp) -> int:
    return max(len(pd.bdate_range(last, as_of)) - 1, 0)


_checks.check_close(lag_us10, _lag(table_dates.loc["us10", "daily price"], AS_OF), "lag_us10")
_settings = [
    (pd.Timestamp("2022-10-21"), 10, "daily price"),
    (pd.Timestamp("2022-10-14"), 10, "daily price"),
    (pd.Timestamp("2022-10-21"), 20, "carry table"),
    (pd.Timestamp("2022-09-20"), 5, "daily price"),
]
_expected = [sorted(c for c in table_dates.index if _lag(table_dates.loc[c, col], d) > n) for d, n, col in _settings]
_checks.check_true(
    None if stale_codes is None else all(sorted(stale_codes(d, n, col)) == want for (d, n, col), want in zip(_settings, _expected)),
    "stale_codes",
    "check every setting: the date you measure against, the limit and the column all change the answer",
)

# %% [markdown]
# ### Check 2: price spikes, in vol units
#
# A **price spike** is a daily move far larger than the instrument's usual. We do not measure "large" in dollars (a move that is large in gas is small in the S&P 500) but in **vol units**: the day's change of the back-adjusted price divided by the previous day's volatility, in the same price points. This is the same vol of 01.4 (the blended estimate), taken from the **previous** day so that
# the spike does not hide itself by raising today's estimate. A reading of one means "a move of the usual size"; a reading of five means five times the usual daily size.
#
# The formula $z_t$ is in the maths section above.
#
# We count the days above `SPIKE_LIMIT` for every instrument and list the largest move of each.

# %%
SPIKE_LIMIT = 5.0


def roll_dates(code: str) -> pd.DatetimeIndex:
    """Dates on which the price-contract date in the carry table changes."""
    contract = repo.carry(code)["price_contract"].astype(float).dropna()
    return contract.index[contract.ne(contract.shift()) & contract.shift().notna()]


def moves_in_vol_units(code: str, price_column: str = "adjusted") -> pd.Series:
    """Daily change of a price column divided by the previous day's volatility in price points."""
    prices = repo.daily_prices(code).dropna()
    vol_points = blended_vol(prices["adjusted"], prices["current"]).daily_price_terms()
    return (prices[price_column].diff() / vol_points.shift(1)).dropna()


spike_rows = {}
for code in repo.available("daily"):
    z = moves_in_vol_units(code)
    biggest = z.abs().idxmax()
    spike_rows[code] = {"days": len(z), "days above the limit": int((z.abs() > SPIKE_LIMIT).sum()), "largest move date": str(biggest.date()), "largest move (vol units)": z[biggest]}
spike_table = pd.DataFrame(spike_rows).T
spike_table["days above the limit"] = spike_table["days above the limit"].astype(int)
spike_table["largest move (vol units)"] = spike_table["largest move (vol units)"].astype(float).round(1)
spike_table

# %% [markdown]
# **Read the table.** Every instrument has some days above the limit, and the largest moves have dates you can look up. If a bell curve described returns, days this far out would almost never occur; real returns have **fat tails** (00.4), so a handful of flags in a long history is normal, and some of them may be real events (the dates are there to look up; the notebook has not checked any).
# So the check cannot say *error* or *event*. What it does is **make a person look**: before a trade is sent, if the latest day is a flag, look at the price (another source, the news) and decide. The sensible routine is to check every flag of the **latest day**, and to read the history of flags once to learn what your instruments' real outliers look like.
#
# A second use is to see why the check runs on the **back-adjusted** price. On a roll date the price of the contract you hold jumps to the next contract's price; the back-adjusted price removes that jump (00.2). We test it on gas, whose roll dates we can read from the carry table (check 3 below), counting the flagged days of both columns.

# %%
gas_roll_days = roll_dates("gas_us")
z_adjusted, z_current = moves_in_vol_units("gas_us", "adjusted"), moves_in_vol_units("gas_us", "current")
flag_adjusted, flag_current = z_adjusted.abs() > SPIKE_LIMIT, z_current.abs() > SPIKE_LIMIT
print(f"gas: roll days {len(gas_roll_days)}")
print(f"days above the limit, back-adjusted price: {int(flag_adjusted.sum())} (on a roll day: {int(flag_adjusted.reindex(gas_roll_days).fillna(False).sum())})")
print(f"days above the limit, price of the held contract: {int(flag_current.sum())} (on a roll day: {int(flag_current.reindex(gas_roll_days).fillna(False).sum())})")

# %% [markdown]
# **What is measured.** On the price of the held contract the flags pile up on roll days: those are jumps between two contracts, not moves anybody could have earned. On the back-adjusted price they largely disappear. The lesson for a checking routine is to check the series the strategy actually trades on (the back-adjusted one), and to keep roll days in view when you read a flag.
#
# ### Check 3: rolls
#
# A futures contract expires, so a position has to be moved to the next contract: a **roll** (00.2). The carry table (04.1) records which contract each day's price comes from, as a contract date written `YYYYMM00`. A **change of that date** is a roll. We count them, and
# measure the days between them. A roll that has not happened when it should means that you are about to hold a contract that is nearly expired; a roll that happens twice in a short time means that something is wrong with the data.

# %%
roll_rows = {}
for code in repo.available("carry"):
    rolls = roll_dates(code)
    gaps = pd.Series(rolls[1:] - rolls[:-1]).dt.days
    years = (rolls[-1] - rolls[0]).days / 365.25
    roll_rows[code] = {"rolls": len(rolls), "per year": (len(rolls) - 1) / years, "median days between": float(gaps.median()), "longest gap (days)": int(gaps.max()), "last roll": str(rolls[-1].date())}
roll_table = pd.DataFrame(roll_rows).T
roll_table["rolls"] = roll_table["rolls"].astype(int)
roll_table["longest gap (days)"] = roll_table["longest gap (days)"].astype(int)
roll_table["per year"] = roll_table["per year"].astype(float).round(1)
roll_table

# %% [markdown]
# **Read the table.** (The function `roll_dates` is defined in the spike cell above, because gas's roll dates are used there.) Each instrument has a rhythm that comes from how often its contracts expire, and the "per year" and "median days between" columns show it. What to check in a live system is a **departure from the instrument's own rhythm**: the longest gap far above the median means that a roll was missed or the data stalled; a roll earlier than the last one by only a few days means a flapping
# contract date. The check cannot tell you *which* contract to hold, and it does not reveal a roll whose date is wrong by a week. (The last roll of each series is also a useful line for tomorrow's trade list: **on a roll date the list in general needs two orders per position**, selling the old contract and buying the next.)
# We also ask how long each series has gone since its last roll, at the end of its own carry table.

# %%
last_roll = pd.Series({code: pd.Timestamp(row["last roll"]) for code, row in roll_rows.items()})
carry_end = table_dates.loc[last_roll.index, "carry table"]
since_last_roll = pd.DataFrame(
    {
        "calendar days from the last roll to the end of the carry table": [(carry_end[c] - last_roll[c]).days for c in last_roll.index],
        "longest gap between rolls in the history": [roll_rows[c]["longest gap (days)"] for c in last_roll.index],
    },
    index=last_roll.index,
)
since_last_roll["longer than any earlier gap"] = since_last_roll.iloc[:, 0] > since_last_roll.iloc[:, 1]
since_last_roll

# %% [markdown]
# **What is measured.** For each series the time since its last roll, at the end of its own carry table, is compared with the longest gap its history has ever had between rolls; the last column says whether it is already longer. A series that has gone longer than it ever has without a roll is the one to look at.
# The three checks together are the daily checklist: **is the data fresh, did anything jump, did the contract change?**

# %% [markdown]
# ## Paper trading
#
# **Paper trading** is running the whole routine on live prices with a pretend account: every evening you fetch the data, run the checks, compute the trades, and **record** what you would have done, and what the next day's prices say would have happened. (Brokers commonly offer a simulated account for this purpose; check what your own broker offers in its current documentation.) A backtest cannot test any of this:
#
# - whether the data arrives, on time, in the shape the code expects (check 1);
# - whether your checks fire when they should (checks 2 and 3);
# - whether your trade list matches the position table, day after day, including the roll days;
# - whether the fills you assume (the spread and commission of 03.2) are close to what a simulated account would charge;
# - whether **you** follow the routine, including on the days you do not want to.
#
# What paper trading **cannot** do is tell you whether the strategy is good. We can put a number on that: the standard error of a Sharpe ratio (09.2), at the Sharpe ratio of recipe 11's own backtest, for paper-trading periods of different lengths.

# %%
returns11 = result11.backtest.portfolio_returns.dropna()
sr11 = float(calculate_stats(returns11)["sharpe_ratio"])
years11 = len(returns11) / BUSINESS_DAYS_IN_YEAR
se_by_period = pd.DataFrame({"standard error of the Sharpe ratio": {f"{y:.2f} years of live data": float(np.sqrt((1 + sr11**2 / 2) / y)) for y in (0.25, 1, 5, years11)}})
se_by_period["Sharpe ratio of recipe 11's backtest"] = sr11
se_by_period["Sharpe ratio / standard error"] = sr11 / se_by_period["standard error of the Sharpe ratio"]
years_needed11 = 4 * (1 + sr11**2 / 2) / sr11**2  # years at which the ratio above reaches two
print(f"recipe 11 backtest: Sharpe ratio {sr11:.3f} over {years11:.1f} years ({len(returns11)} days)")
print(f"years of data until the Sharpe ratio of this size is two standard errors from zero: {years_needed11:.0f}")
se_by_period.round(3)

# %% [markdown]
# **What is measured.** The standard error for a quarter of a year of live data is several times the Sharpe ratio itself: three months of paper trading can neither confirm nor reject a strategy. Even the whole backtest's length leaves the ratio only about two standard errors from zero (the last column), and the years printed above are what it takes for a ratio of this size to reach two.
# Paper trading is therefore a test of **your operations**, not of the strategy's edge, and the right length for it is *long enough to see every kind of day*: a roll, a holiday, a data failure, a day of large moves. That says nothing about when to start trading with money, and this notebook gives no view on it.
#
# Two further habits come with it. **Write down in advance** what would make you stop (a drawdown limit, a data failure). **Keep the paper trading log** next to the backtest's own, so you can compare the live fills and trade list against what the backtest said for the same days: the difference is information.

# %% [markdown]
# ## What Interactive Brokers and pysystemtrade add
#
# **Everything below is general.** Neither is described in detail here, because details change: check the current documentation of each before you rely on any statement about it.
#
# ### A broker connection (Interactive Brokers)
#
# `afts3` computes positions from files. To trade you need a **broker**: a firm that holds your account, executes your orders on the exchanges and charges you commission. Interactive Brokers is the broker named by the project's intent as the intended one for a later production phase. In general terms, a broker's programming interface adds what the research package does not have:
#
# - **market data** arriving during the day, instead of files;
# - **an account**: what you hold, what cash you have, margin, and the fills of your orders;
# - **order entry**: sending an order, changing it, cancelling it, and learning whether it was filled, partly filled or rejected;
# - **a simulated (paper) account**, where the broker offers one.
#
# The catalogue of `afts3` already has optional columns for broker identifiers (a symbol, an exchange, a currency, a multiplier), "so the later production phase does not need a data-model rewrite" (the intent). Filling them in is optional in this version and nothing uses them yet, so blanks (the currency column below) are expected. We print them for the two instruments of recipe 11.

# %%
broker_columns = ["ib_symbol", "ib_exchange", "ib_currency", "ib_multiplier"]
pd.DataFrame({code: {col: getattr(catalogue.get(code), col) for col in broker_columns} for code in cfg11.instruments}).T

# %% [markdown]
# ### A production system (pysystemtrade)
#
# [pysystemtrade](https://github.com/robcarver17/pysystemtrade) is an open-source Python project that the intent names as the **reference for production concerns**, "via adapters/export rather than importing it into the core". We say what kind of thing a production system holds, in the words of the intent: **data pipelines, broker connectivity, order stacks, process control and reporting**. In plain terms:
#
# | Concern | The question it answers | What `afts3` has today |
# |---|---|---|
# | **Data pipeline** | Where do today's prices come from, who checks them, where are they stored? | stored Parquet files and the checks above |
# | **Broker connectivity** | How do positions and orders get to and from the broker? | nothing (described above) |
# | **Order handling** (an "order stack") | Which orders are waiting, which are filled, which have to be cancelled, and what happens if one half of a roll fills and the other does not? | the simulated orders and fills of 07.1 on stored hourly data |
# | **Process control** | What runs when, what runs again if it fails, and who is told? | nothing: you run the notebook or the command |
# | **Reporting** | What did the system do today, and how does it compare with the plan? | `afts3.reporting` reports (09.1) |
#
# It is also a reminder that the research package and a production system have different jobs: the first is built to be **understood**, the second to **keep running and to fail safely**. Reading the project's repository (and the documentation it points to) is the way to learn what each concern takes, and no statement here replaces that.
#
# ### What the intent says comes later
#
# The project's intent (`docs/intent/intent-afts3.md`, section 2.3) lists **directions, not promises**: DuckDB as a query engine for prices, carry, instrument data and backtest results (with Parquet kept as the interchange format); polars for heavy data processing where it clearly beats pandas, behind the same interfaces; adapters and exports to pysystemtrade for production concerns;
# live data ingestion and **paper trading on a broker's paper account**, then live trading and monitoring, with Interactive Brokers as the intended broker; and a wider set of instruments, so that the portfolio notebooks can be run realistically. None of them is in this version.

# %% [markdown]
# ## The wrap-up of the whole book
#
# The intent states what the book is for: *after working through it, you can **explain, and implement from scratch, risk-targeted position sizing, a trend + carry forecast, costs and buffering, and why small accounts need dynamic optimisation**.* That is four outcomes. The table says which notebooks teach each, and the four cells after it recompute one thing for each with `afts3`, from scratch.
#
# | Outcome | Notebooks that teach it |
# |---|---|
# | **1. Risk-targeted position sizing** | 01.3 (fixed risk), 01.4 (variable volatility), 01.5 (sizing, minimum capital, turnover), 02.1 (several instruments, FX and the IDM), 09.3 (minimum capital in a portfolio) |
# | **2. A trend and carry forecast** | 03.1 (trend filter), 03.3 (long and short), 03.4 (forecasts: scaling and capping), 03.6 (several speeds and the FDM), 04.1 (carry), 04.2 (trend and carry together); 05.1 to 05.11 (other forecast ideas) |
# | **3. Costs and buffering** | 03.2 (costs), 03.5 (buffering), 02.4 (costs in Sharpe-ratio units when choosing instruments), 06.3 (costs and buffering with dynamic optimisation) |
# | **4. Why small accounts need dynamic optimisation** | 06.1 (integer contracts break small portfolios), 06.2 (dynamic optimisation), 06.3 (with costs and buffering), 06.4 (portfolio risk) |
#
# Around those four sit the notebooks that tell you how far to trust them: Part 0 (futures, the data, honest expectations), Part VII (fast trading and execution on hourly data), Part VIII (relative value), and Part IX (running the package, look-ahead and the standard error, and this notebook).
# Where a notebook has a "Build it yourself" section, that is where you implement the idea from scratch. Each cell below uses the package for the computation and says what it is for.
#
# ### Outcome 1: risk-targeted position sizing
#
# The idea: choose the number of contracts so that **the yearly risk of the position equals a fraction of your capital**. A test that you understand it is to run the formula forwards and then backwards. Forwards: from capital, risk target, price, multiplier and volatility to a number of contracts. Backwards: from the number of contracts to the risk, which must return the target.

# %%
CAPITAL_RECAP, TARGET_RECAP = 100_000, 0.20
sp = repo.daily_prices("SP500_micro").dropna()
sp_vol = blended_vol(sp["adjusted"], sp["current"])
sp_multiplier = catalogue.get("SP500_micro").multiplier
sp_position = position_variable_risk(CAPITAL_RECAP, TARGET_RECAP, pd.Series(1.0, index=sp.index), sp_multiplier, sp_vol)
n_ideal = float(sp_position.iloc[-1])
risk_of = lambda contracts: contracts * sp_multiplier * float(sp["current"].iloc[-1]) * float(sp_vol.values.iloc[-1]) / CAPITAL_RECAP  # noqa: E731
print(f"capital {CAPITAL_RECAP:,}, risk target {TARGET_RECAP}, latest date {sp.index[-1].date()}")
assert abs(risk_of(n_ideal) - TARGET_RECAP) < 1e-9  # the formula inverted returns the target
print(f"ideal position {n_ideal:.2f} contracts -> yearly risk as a fraction of capital {risk_of(n_ideal):.3f} (equal to the target; asserted)")
print(f"whole contracts {round(n_ideal)} -> yearly risk {risk_of(round(n_ideal)):.3f}")

# %% [markdown]
# The first risk line reproduces the target (the formula inverted), and the second shows what rounding to whole contracts does to it: the gap between the two is the **rounding error** of 01.5, which is why outcome 4 exists.
#
# ### Outcome 2: a trend and carry forecast
#
# The idea: a **forecast** is a number between minus twenty and plus twenty that says how strongly to be long or short; trend and carry are two ways to make one, and a combination of the two should be less noisy than either (the forecast diversification multiplier of 03.6 and 04.2 is the machinery for that).
# We run the three versions of recipe 11's configuration with `with_updates`: trend rules only, carry rules only, and both. We print their Sharpe ratios **with their standard errors**, and the correlation of the trend-only and carry-only returns.

# %%
trend_rules = [{"rule": "ewmac", "fast_span": s} for s in (16, 32, 64)]
carry_rules = [{"rule": "carry", "span": s} for s in (5, 20, 60, 120)]
variants = {"trend only": trend_rules, "carry only": carry_rules, "trend and carry (recipe 11)": trend_rules + carry_rules}
runs = {name: run_backtest(cfg11.with_updates(rules=rules), repo) for name, rules in variants.items()}
rows = {}
for name, run in runs.items():
    r = run.portfolio_returns.dropna()
    sr = float(calculate_stats(r)["sharpe_ratio"])
    rows[name] = {"Sharpe ratio": sr, "approx. standard error": float(np.sqrt((1 + sr**2 / 2) / (len(r) / BUSINESS_DAYS_IN_YEAR))), "realised yearly std": float(calculate_stats(r)["ann_std"]), "rules": len(variants[name])}
pairwise = pd.concat([runs["trend only"].portfolio_returns, runs["carry only"].portfolio_returns], axis=1, keys=["trend", "carry"]).dropna().corr().iloc[0, 1]
print(f"correlation of the daily returns of trend only and carry only: {pairwise:.3f}")
outcome2 = pd.DataFrame(rows).T
se_recipe11 = float(outcome2.loc["trend and carry (recipe 11)", "approx. standard error"])
print(f"largest difference between two of the three Sharpe ratios {outcome2['Sharpe ratio'].max() - outcome2['Sharpe ratio'].min():.3f} | largest standard error in the table {outcome2['approx. standard error'].max():.3f}")
outcome2.round(3)

# %% [markdown]
# **What is measured.** The correlation of the two single-idea returns is well below one, so the two ideas are not the same bet in two coats (which is the reason to combine). Look at the Sharpe ratios **against their standard errors**: the largest difference between two of them (printed above) is a small multiple of one standard error, so on this
# two-instrument history the table does not show that the combination is better. It shows the machinery working, not that it pays (09.2).
#
# ### Outcome 3: costs and buffering
#
# The idea: every trade costs money, so a strategy that trades less keeps more of what it earns, and **buffering** trades less by holding the position inside a band (03.5). We run recipe 11's configuration with and without buffering, and with costs switched off and on (`costs_enabled`), and compare gross with net.

# %%
def contracts_traded(run) -> float:
    positions = run.traded_positions.ffill().fillna(0)
    return float(positions.diff().fillna(positions).abs().sum().sum())


rows = {}
for label, management in {"buffered (recipe 11)": {"method": "buffering", "buffer_fraction": 0.1}, "no buffer": {"method": "none"}}.items():
    net = run_backtest(cfg11.with_updates(position_management=management), repo)
    gross = run_backtest(cfg11.with_updates(position_management=management, costs_enabled=False), repo)
    sr_net, sr_gross = (float(calculate_stats(x.portfolio_returns.dropna())["sharpe_ratio"]) for x in (net, gross))
    rows[label] = {"contracts traded": contracts_traded(net), "Sharpe ratio, gross": sr_gross, "Sharpe ratio, net": sr_net, "cost drag (gross minus net)": sr_gross - sr_net}
outcome3 = pd.DataFrame(rows).T
print(f"difference between the two cost drags {outcome3.iloc[1, 3] - outcome3.iloc[0, 3]:.4f} | approx. standard error of recipe 11's Sharpe ratio (outcome 2 table) {se_recipe11:.3f}")
outcome3.round(3)

# %% [markdown]
# **What is measured.** Without a buffer the account trades more contracts and pays a larger gap between gross and net: the "cost drag" column is the Sharpe ratio lost to costs. Buffering reduces it without removing it. Two cautions from 03.2 and 06.3: the costs here are the catalogue's per-contract figures, and
# real costs depend on size, on time of day and on your broker. A cost figure from a backtest is an assumption to be checked in paper trading. Note the size of the effect: the difference between the two cost drags (printed above) is far smaller than the standard error of a Sharpe ratio on this history, so these backtests cannot rank the two settings by Sharpe ratio; the reduction in contracts traded is the clearer measure.
#
# ### Outcome 4: why small accounts need dynamic optimisation
#
# The idea: with a small account, rounding every instrument to the nearest whole contract on its own can leave a portfolio whose risk and shape differ from the one you wanted, and **dynamic optimisation** looks, every day, for the whole-contract portfolio closest to the wanted one (06.2). Recipe 25 is a four-instrument account of modest size. We take its last date on which every instrument has a position, and compare the wanted fractional positions
# with the positions you would hold by rounding each one on its own, and with the positions the optimiser chose.

# %%
run25 = run_recipe("25").backtest
last_full = run25.positions.dropna().index[-1]
small = pd.DataFrame({"wanted (fractional)": run25.positions.loc[last_full], "rounded on its own": run25.positions.loc[last_full].round(), "dynamic optimisation": run25.traded_positions.loc[last_full]})
small["rounding changes the position by (share of wanted)"] = (small["rounded on its own"] - small["wanted (fractional)"]) / small["wanted (fractional)"].abs()
print(f"recipe 25: capital {run25.config.capital:,.0f}, instruments {list(run25.config.instruments)}, date {last_full.date()}")
print(f"instruments for which the wanted position is below one contract in size: {int((small['wanted (fractional)'].abs() < 1).sum())}")
print(f"instruments whose rounded position differs from the optimiser's: {int((small['rounded on its own'] != small['dynamic optimisation']).sum())}")
ended = [c for c in run25.positions.columns if run25.positions[c].isna().iloc[-1]]
print(f"on the last row of the table ({run25.positions.index[-1].date()}) the wanted positions of {ended} are empty, while the held positions are:")
print(run25.traded_positions[ended].tail(2).to_string())
small.round(2)

# %% [markdown]
# **What is measured.** At this size the wanted positions are a handful of contracts at most, so rounding each instrument alone changes some of them by a large share of what was wanted (the last column); the optimiser, which chooses all four together to stay close to the **whole** portfolio, ends up with positions that differ from the independently rounded ones in the number of instruments printed above.
# This is one date: 06.1 to 06.4 measure the difference over the whole history and with costs. **A caution**: the printout above shows that, on the last row, the instruments whose data has ended have no wanted position but still have a held one (the optimiser's positions live on the union of all calendars, which is what [NOTE-014](../docs/bug-log.md) describes; the bug log says nothing more about the held values, this is what the printout shows). That is why this cell takes the last date where all four have a position. It is the same lesson as check 1, from the other side.
#
# ### Honest limits of the whole book
#
# - **Every Sharpe ratio in the book comes from a few instruments and a few decades of one history.** The standard errors printed in this notebook (outcome 2) and in 09.2 are the size of the noise; in the outcome 2 table the largest difference between two Sharpe ratios is only a small multiple of one standard error.
# - **Look-ahead and multiple testing make a backtest look better than live trading will** (09.2). The package removes the look-ahead it knows about; it cannot count your tries.
# - **The data stop where they stop.** Some of the daily series stop before the others (the count printed in check 1), so the last months of the stored data rest on fewer instruments.
# - **The reproductions keep the original's quirks where the bug log says so**, and the bug log is the place to look when a number surprises you.
# - **Nothing here is financial advice.** The book teaches how a systematic strategy is built and tested. Whether to run one with money, which, and with how much, are decisions for you, after paper trading.

# %% [markdown]
# ## Experiment
#
# **An experiment, not a recommendation.** The minimum capital above says where the sizing formula stops describing what you hold. What does falling below it do to a backtest? We run recipe 11's configuration without buffering (so that rounding is the only difference) at several multiples of the largest minimum capital, once with fractional positions and once with positions rounded to whole contracts (`round_positions`), and compare the two. One history, one configuration: a description of this case.

# %%
no_buffer = cfg11.with_updates(position_management={"method": "none"})
sweep = {}
for share in (0.05, 0.1, 0.25, 0.5, 1.0, 2.0):
    capital = share * largest_minimum
    free = run_backtest(no_buffer.with_updates(capital=capital), repo)
    whole = run_backtest(no_buffer.with_updates(capital=capital, round_positions=True), repo)
    stats_free, stats_whole = (calculate_stats(x.portfolio_returns.dropna()) for x in (free, whole))
    sweep[f"{share:g} x the largest minimum"] = {
        "capital": capital,
        "Sharpe ratio, fractional": stats_free["sharpe_ratio"],
        "Sharpe ratio, whole contracts": stats_whole["sharpe_ratio"],
        "yearly std, fractional": stats_free["ann_std"],
        "yearly std, whole contracts": stats_whole["ann_std"],
    }
sweep_table = pd.DataFrame(sweep).T
print(f"range of the fractional Sharpe ratios over the capitals: {sweep_table['Sharpe ratio, fractional'].max() - sweep_table['Sharpe ratio, fractional'].min():.4f} (returns are fractions of capital; only the fixed per-contract costs depend a little on it)")
sweep_table.round(3)

# %% [markdown]
# **What is measured.** Only the smallest capital shows a clearly different result with whole contracts: its Sharpe ratio is well below the fractional one and its realised volatility is above it. From the next rows up the two columns are close, the whole-contract Sharpe ratio is sometimes above the fractional one and sometimes below, and the gaps are far smaller than the standard error of a Sharpe ratio on this history (outcome 2 table). So on this one configuration, rounding costs little unless the account is very small, and the result does not switch at the minimum capital: that figure is a rule of thumb for how many contracts you hold, not a cliff edge. What the experiment does not show is how a different portfolio, or the optimiser of 06.2, would do at these sizes; 06.1 and 06.2 take that up.

# %% [markdown]
# ## The library way: what the package gives you, and what it does not
#
# - **Data and positions** come from `ParquetRepository` and from `run_recipe` / `run_backtest`.
# - **`minimum_capital`** and **`position_variable_risk`** are the sizing formulas; `with_updates` turns a configuration into a variant without editing a file (09.1).
# - **It does not send orders.** `afts3` ends at the trade list. There is no broker connection, no scheduler and no monitoring in this version, and the notebook has not claimed otherwise.
# - **It does not make decisions for you.** Each check prints something to look at; deciding what to do about a flag is yours.

# %% [markdown]
# ## Pitfalls
#
# - **Reading a missing value as "no change".** After `ffill()` a missing instrument looks the same as a quiet one. Run the data checks **before** the trade list, and keep the "no data" case visible.
# - **A plain `diff()` on a table with gaps.** It returns `NaN` for the trade you need and counts every gap as a trade. Fill, then difference.
# - **Rounding the trade instead of the position.** The errors add up (the figures above).
# - **Measuring staleness against today's date.** In a stored data set everything is old. Measure against the newest series, in business days, and remember that holidays make a day or two of lag normal.
# - **Treating a spike flag as an error.** A flag, such as the largest S&P 500 one printed above, is a reason to look at a date; the check cannot say whether it is an event or a mistake. Flags are for a person to read.
# - **Treating "paper trading went well" as proof.** Three months cannot show an edge (the standard errors above). It shows that your routine runs.
# - **Skipping the written plan.** What you will do when the data are stale, when a flag fires, when a roll is missed: decide when calm.
# - **Quoting a minimum capital as a safe account size.** It is where the sizing formula starts to describe what you hold, not a statement about risk of ruin.
# - **Relying on this notebook's description of a broker or pysystemtrade.** It is general by design. Read their current documentation.

# %% [markdown]
# ## Recap
#
# - A backtest ends with positions; an account needs **tomorrow's trades** in whole contracts. Take the difference of positions after `ffill().fillna(0)`, round **positions** not trades, and remember that a filled gap means "no data", not "no change".
# - **Minimum capital** for a portfolio is $4Mpx\sigma/(\tau\cdot\text{IDM}\cdot w)$ at its hardest instrument; it is the point where the sizing formula starts to describe what you hold, not a safe account size.
# - Three **operational checks** on a data repository: **stale data** (business days behind the newest series; daily SP500 and US10 end earlier than the rest, NOTE-024), **price spikes** in vol units (a flag asks a person to look; real outliers exist), and **rolls** (the contract date changes; check the rhythm).
# - **Paper trading** tests your routine, not the strategy's edge: the standard error of a Sharpe ratio over months of live data is several times the ratio.
# - A **broker connection** adds data, account, order entry and a simulated account; a **production system** (pysystemtrade is the intent's reference) adds data pipelines, broker connectivity, order handling, process control and reporting. Both are described in general terms here; check their current documentation. The intent lists DuckDB, polars, pysystemtrade adapters and a broker connection as future directions.
# - The book's four outcomes: sizing (01.x, 02.1), trend and carry (03.x, 04.x), costs and buffering (03.2, 03.5, 06.3), small accounts and dynamic optimisation (06.x). Every Sharpe ratio is noisy; look-ahead and multiple testing flatter backtests; paper trade anything you build before risking money. Not financial advice.
#
# ## Glossary terms
#
# - **Operational risk**, **Price spike**, **Production system**, **Reconciliation**, **Stale data**, **Tomorrow's trades**, **Vol units** (new terms).
# - **Paper trading**, **Minimum capital**, **Roll**, **Rounding error**, **Back-adjusted price** (`adjusted`), **Dynamic optimisation**, **Buffer (no-trade zone)**, **Fat tails**, **Standard error (of the Sharpe ratio)** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, chapters 2 and 8 for the formulas reused here; the project's [pysystemtrade](https://github.com/robcarver17/pysystemtrade) repository and its documentation for production concerns, and your broker's current documentation for anything about accounts, data or orders.
# - `docs/intent/intent-afts3.md`, sections 2.3 (future versions) and 6 (success criteria); `docs/bug-log.md` for every deviation from the original.
# - Previous: [09.2](09_2_trusting_a_backtest.ipynb), *Overfitting, look-ahead and how to trust a backtest*.
# - Next: [10.1](10_1_one_instrument_many_contracts.ipynb), *One instrument, many contracts; how pysystemtrade stores prices* (Part X, the bridge to pysystemtrade). To stay inside the book, go back to the [index](README.md), pick any notebook, and rerun its experiment on a change of your own.

# %%
print(f"notebook run time: {time.perf_counter() - T0:.1f} s")
