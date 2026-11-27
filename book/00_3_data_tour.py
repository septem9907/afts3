# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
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
# # 00.3 A tour of the AFTS3 data
#
# ## Where this comes from
#
# Carver's example code shipped with a folder of CSV files. `afts3` converted them to
# Parquet files (a compact, typed table format) and collected the facts about each
# instrument into one catalogue. This notebook shows you around.
#
# | | |
# |---|---|
# | AFTS chapter | — (the data used throughout) |
# | Original file | the CSVs read by `legacy/afts_original/chapter*.py` (full originals are in the tag `originals`, e.g. `git show originals:sp500.csv`; `tests/fixtures/csv/` holds 30-row excerpts for tests) |
# | `afts3` modules | `afts3.data.parquet`, `afts3.instruments`, `afts3.timeseries` |
# | Recipe id | — |

# %% [markdown]
# ## Why this matters
#
# Every backtest is only as good as its data; knowing what is in the data, what is
# missing, and what each column means saves you from conclusions built on a
# misunderstanding.

# %% [markdown]
# ## Learning objectives
#
# - Find your way around the `data/` folder and load any series with `ParquetRepository`.
# - Read the instrument catalogue and look up an instrument's multiplier and currency.
# - Know the renames from Carver's original file names to the codes used here.
# - Understand the VIX contract series, the carry table and the FX rates.
# - Plot prices and spot missing data.
#
# ## Prerequisites
#
# - Notebook 00.2 (futures, multipliers, `adjusted` vs `current`).

# %% [markdown]
# ## Intuition first
#
# Think of the data as a small library with four shelves, plus a card index:
#
# | Folder | What it holds | One file per |
# |---|---|---|
# | `data/prices/daily/` | daily `adjusted` and `current` prices | instrument |
# | `data/prices/hourly/` | hourly prices (a few instruments only) | instrument |
# | `data/carry/` | prices of the current and next contract (for carry, Part IV) | instrument |
# | `data/fx/` | exchange rates: US dollars per unit of another currency | currency |
# | `data/instruments/catalogue.parquet` | the card index: facts about each instrument | (one table) |
#
# You never open these files by hand. The **repository** object knows where they are and
# returns pandas tables indexed by date. Let's ask it what is on each shelf.

# %%
import matplotlib.pyplot as plt
import pandas as pd

from afts3.data.parquet import ParquetRepository
from afts3.timeseries import align_to_index

repo = ParquetRepository()
print("data folder:", repo.root)
for kind in ["daily", "hourly", "carry", "fx"]:
    print(f"{kind:>6}:", repo.available(kind))

# %% [markdown]
# `available` lists the file names, which are lower-case. When you load a series you use
# the instrument **code**, for example `"SP500_micro"`; the repository finds the file
# `sp500_micro.parquet` for you.
#
# ### Renames from the original code
#
# Carver's scripts used short file names. `afts3` uses codes that match pysystemtrade,
# Carver's open-source trading system, so they are unambiguous:
#
# | Original name | Code here | What it is |
# |---|---|---|
# | `sp500` | `SP500_micro` | Micro E-mini S&P 500 (US stock index), multiplier 5 |
# | `eurostx` | `EUROSTX` | Euro Stoxx 50 (European stock index), priced in euros |
# | `us2`, `us5`, `us10` | `US2`, `US5`, `US10` | US Treasury bond futures (2, 5, 10 year) |
# | `gas` | `GAS_US` | US natural gas |
# | `vix1`, `vix2`, `vix3` | `VIX_C1`, `VIX_C2`, `VIX_C3` | VIX futures, 1st/2nd/3rd contract |
# | column `underlying` | column `current` | price of the contract currently held |
#
# ### The catalogue
#
# The catalogue is the card index. `to_frame()` shows it as a table; a few columns are
# enough for now (missing facts show as `NaN` or `<NA>`).

# %%
catalogue = repo.catalogue()
columns = ["instrument_code", "asset_class", "currency", "multiplier", "cost_per_contract"]
catalogue.to_frame()[columns]

# %% [markdown]
# It lists 21 instruments. Only nine price series (seven instruments, counting the three
# VIX series as one) are stored in `data/prices/`; the other instruments come from a configuration table Carver used to illustrate choosing
# instruments (notebook 02.4). Use `get` to look up one instrument; it returns an `Instrument`
# record whose fields you read with a dot:

# %%
us10 = catalogue.get("US10")
print(us10.instrument_code, us10.asset_class, us10.currency, us10.multiplier)
print("Interactive Brokers symbol:", us10.ib_symbol, "on", us10.ib_exchange)

# %% [markdown]
# `by_asset_class` groups instruments by **asset class** (the broad kind of market:
# equity indices, bonds, energy, metals and so on):

# %%
print("Bond:", catalogue.by_asset_class("Bond"))
print("Equity:", catalogue.by_asset_class("Equity"))

# %% [markdown]
# ### VIX: one instrument, three series
#
# The **VIX** is an index of how much volatility (jumpiness) traders expect in the S&P 500
# over the next month. There are VIX futures for many expiries. The data holds three
# series of the same instrument: `VIX_C1` follows the nearest contract, `VIX_C2` the next
# one, `VIX_C3` the one after that. They share one catalogue entry: asking for `VIX_C2`
# gives you `VIX`.

# %%
print(catalogue.get("VIX_C2").instrument_code, catalogue.get("VIX_C2").multiplier)
vix = pd.DataFrame(
    {code: repo.daily_prices(code)["current"] for code in ["VIX_C1", "VIX_C2", "VIX_C3"]}
)
ax = vix.loc["2020-01-01":"2020-12-31"].plot(title="VIX futures in 2020 (current price)")
ax.set_ylabel("VIX points")
plt.show()

# %% [markdown]
# Usually (on about three days in four in this data) the later contracts are priced
# higher: in calm times the market expects volatility to drift back up to normal. During
# the March 2020 crash the order flipped: the nearest contract shot above the others, and
# it stayed that way for weeks.
#
# ### Daily and hourly prices
#
# Daily prices are what most of the book uses. Hourly prices exist for `SP500_micro`,
# `US10` and `US2` and are a single `price` column:

# %%
hourly = repo.hourly_prices("SP500_micro")
daily = repo.daily_prices("SP500_micro")
print("hourly from", hourly.index[0], "to", hourly.index[-1], f"({len(hourly)} rows)")
ax = hourly.loc["2022-09-12":"2022-09-16"].plot(marker=".", label="hourly")
daily["current"].loc["2022-09-12":"2022-09-16"].plot(ax=ax, marker="o", label="daily")
ax.set_title("SP500_micro, one week: hourly vs daily")
ax.legend()
plt.show()

# %% [markdown]
# ### Carry tables
#
# The carry table holds, each day, the price of the contract we hold (`price`) and of a
# nearby contract (`carry`), plus which contracts they are (YYYYMMDD in
# `price_contract`, `carry_contract`). Some instruments also have a `forward` contract.
# The difference between the two prices is the basis of the **carry** strategy in Part IV.
# The `carry` column is missing on some days, and its history can start later than the
# table itself:

# %%
sp_carry = repo.carry("SP500_micro")
print("table starts:", sp_carry.index[0].date())
print("first carry value:", sp_carry["carry"].first_valid_index().date())
sp_carry.head(3)

# %% [markdown]
# ### FX rates
#
# `EUROSTX` is priced in euros, so its profits are in euros too. To compare it with US
# instruments we convert to dollars with `fx_rate("EUR")`: US dollars per euro, one value
# per day.

# %%
eur = repo.fx_rate("EUR")
ax = eur.plot(title="EUR/USD: US dollars per euro")
plt.show()

# %% [markdown]
# For USD instruments no conversion is needed; `fx_rate("USD")` returns a single 1.0 so
# that the same code works for every currency (you will see how in "The library way").

# %% [markdown]
# ## The maths, explained
#
# Only one formula is new. The notional value of one contract, **converted to US
# dollars**, is
#
# $$N^{\$}_t = p_t \times M \times x_t$$
#
# - $p_t$: the instrument's current price on day $t$, in its own currency.
# - $M$: the multiplier (currency per point).
# - $x_t$: the FX rate on day $t$, US dollars per unit of that currency (1 for USD).
#
# Example: Euro Stoxx at 3,500 points, multiplier 10 euros per point, and 1.05 dollars
# per euro gives 3,500 × 10 × 1.05 = \$36,750.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: when does the gas carry data start?
#
# Load the carry table for `GAS_US` and find the **first date on which the `carry` column
# has a value**. Answer with a date (a `pd.Timestamp`, or a string like `"2001-02-03"`).
# Careful: as you saw for `SP500_micro`, that is not always the first row of the table.
# Hint: a Series has a `first_valid_index()` method; `.dropna()` also works.

# %%
gas_first_carry = None  # TODO: first date where repo.carry("GAS_US")["carry"] is not NaN

# %%
_gas_carry = repo.carry("GAS_US")["carry"]
_checks.check_true(
    None
    if gas_first_carry is None
    else pd.Timestamp(gas_first_carry) == _gas_carry.index[_gas_carry.notna().argmax()],
    "gas_first_carry",
    "look for the first non-missing value in the carry column, not the first row",
)

# %% [markdown]
# ### Exercise 2: which instruments are priced in euros?
#
# Make a list `eur_codes` of every instrument code **in the catalogue** whose currency is
# `"EUR"`. Hint: loop over `catalogue.codes()` and check `catalogue.get(code).currency`,
# or filter `catalogue.to_frame()`.

# %%
eur_codes = None  # TODO: list of catalogue codes with currency "EUR"

# %%
_frame = catalogue.to_frame()
_checks.check_true(
    None
    if eur_codes is None
    else sorted(eur_codes)
    == sorted(_frame.loc[_frame["currency"] == "EUR", "instrument_code"]),
    "eur_codes",
    "check every code in catalogue.codes(), not only those with stored prices",
)

# %% [markdown]
# ## The library way
#
# Converting a price series to dollars works the same way for every currency. FX rates
# are not stored on exactly the same days as prices, so we use `align_to_index`: each price
# day gets the most recent rate known at or before that day. For USD the single 1.0 is
# carried forward to every date. (The original EUR file stamped many rows at 23:00 rather
# than midnight, which would have frozen the rate under an exact join; the converter now
# normalises those stamps to midnight, see BUG-010 in the bug log.)

# %%
def notional_usd(code: str) -> pd.Series:
    """Notional value of one contract in US dollars, every day."""
    instrument = catalogue.get(code)
    current = repo.daily_prices(code)["current"]
    fx = align_to_index(repo.fx_rate(instrument.currency), current.index)
    return current * instrument.multiplier * fx


_helpers.show_stats(
    {code: {"last notional (USD)": notional_usd(code).iloc[-1]} for code in
     ["SP500_micro", "EUROSTX", "US10", "GAS_US"]}
)

# %% [markdown]
# ## Experiment
#
# - Plot `repo.daily_prices("GAS_US")` for the whole history. Natural gas is famous for
#   wild swings: can you spot them?
# - Compare `repo.carry("US10")["price"]` with `repo.daily_prices("US10")["current"]` on a
#   few dates. Are they the same series?
# - Plot `VIX_C1` and `VIX_C2` for 2008. Did the curve flip there too?
# - Count the missing values in each carry table with `.isna().sum()`. Which instrument has
#   the most gaps in its `carry` column?

# %% [markdown]
# ## Pitfalls
#
# - **Assuming every series covers the same dates.** `EUROSTX` starts in 2014,
#   `SP500_micro` in 1982. Always check the first and last date before comparing.
# - **Assuming the first row has data.** Carry tables contain missing values (holidays,
#   gaps); use `first_valid_index()` or `dropna()`.
# - **Using codes that do not exist.** The old names (`sp500`, `gas`, `vix1`) are gone. The
#   repository raises a `KeyError` that lists the available codes.
# - **Forgetting currency.** A EUROSTX profit of 100 is 100 euros, not dollars.
# - **Exact date matching for FX.** Joining FX on identical timestamps leaves gaps (or
#   all-NaN for USD); use `align_to_index`, which forward-fills from the last known rate.

# %% [markdown]
# ## Recap
#
# - `ParquetRepository()` loads everything: `daily_prices`, `hourly_prices`, `carry`,
#   `fx_rate`, `catalogue`; `available(kind)` lists what is stored.
# - The catalogue holds 21 instruments with multiplier, currency, asset class, costs and
#   broker symbols; `get(code)` returns one `Instrument`.
# - Codes follow pysystemtrade: `SP500_micro`, `GAS_US`, `VIX_C1..C3`; `underlying` is now
#   `current`.
# - Convert to dollars with price × multiplier × FX, reindexing FX with forward-fill.
#
# ## Glossary terms
#
# - **Parquet**: a compact, typed file format for tables.
# - **Repository**: the object that loads data files for you.
# - **Instrument catalogue**: the table of facts about each instrument.
# - **Asset class**: broad market type (equity, bond, energy...).
# - **VIX**: index of expected S&P 500 volatility; VIX futures trade on it.
# - **Carry table**: prices of the held and a nearby contract, used for carry (Part IV).
# - **FX rate**: price of one currency in another (here, USD per unit).
# - **Forward-fill**: fill a missing value with the last known one.
#
# ## Further reading
#
# - pysystemtrade, Carver's open-source trading system (on GitHub): its instrument
#   configuration is where the codes and catalogue columns used here come from.
# - `docs/spec/spec-afts3.md` section 4 (the data layout in technical detail).
# - Next: notebook 00.4, *Honest expectations*.
