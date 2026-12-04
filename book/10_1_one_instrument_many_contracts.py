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
# # 10.1 One instrument, many contracts; how pysystemtrade stores prices
#
# ## Where this comes from
#
# Parts I to IX gave every instrument **one price column** and a small **carry table**, and never asked where they came from. The production system the book keeps pointing at, [pysystemtrade](https://github.com/pst-group/pysystemtrade), keeps the same facts in a different shape: a store of Parquet files (or CSV files) with **adjusted prices**, **multiple prices** and **spot FX**. This notebook is the first of Part X, "From backtest to broker". It teaches that data model with the three instruments of the book, by writing AFTS3's own data into pysystemtrade's layout in a temporary folder and reading it back.
#
# There is no AFTS chapter behind it. The code is new in `afts3` and is the *bridge* between the two environments: files only (CSV, Parquet), never an import. The notebook does not import pysystemtrade, does not call the sibling checkout, Interactive Brokers or a database, and writes nothing into the repository: everything goes into a `tempfile.TemporaryDirectory()` that disappears when the cell ends.
#
# | | |
# |---|---|
# | AFTS chapter | none (Chapters 4 and 10 explain carry and the price and carry contracts the data rest on) |
# | Original file | none; the data are the book's CSV files read by `ParquetRepository` (00.3) |
# | `afts3` modules | `afts3.integrations.pysystemtrade.export` (`export_csv`), `afts3.integrations.pysystemtrade.store` (`write_store`), `afts3.integrations.pysystemtrade.repository` (`PstParquetRepository`), `afts3.data.parquet` (`ParquetRepository`) |
# | Recipe ids | none |
# | Bug-log and parity entries | [NOTE-002](../docs/bug-log.md) (the carry calendar differs from the price calendar; US10 carry is stamped a business day late), [PST-001](../docs/parity-log.md) (time stamps), [PST-002](../docs/parity-log.md) (one current price), [PST-003](../docs/parity-log.md) (forward columns) |
#
# Everything here describes data and file formats. It is not advice and it does not say that any strategy works.
#
# **What AFTS3 does not hold.** A pysystemtrade database also keeps **individual contract prices**: one price series for each delivery month of each instrument. AFTS3's data have none. They hold, for each instrument, a price for the contract being held and a price for one neighbouring contract (the carry table), and a back-adjusted series built from them elsewhere. So the notebook *explains* roll calendars and back-adjustment, and *measures* what the files let us measure; it does not rebuild either.

# %% [markdown]
# ## Why this matters
#
# 1. **A futures "price" is a chain of different contracts.** Every jump, gap or odd date in a backtest traces back to a roll. Knowing how the chain is stored lets you tell a roll from a real move.
# 2. **Two systems with different conventions can disagree without either being wrong.** Before you compare AFTS3 with pysystemtrade you must know which differences are conventions. This notebook measures them and names them (PST-001 to PST-003).
# 3. **Files are the safest bridge.** Two programs in two environments, one file format between them: you can open the files, count rows and see exactly what moved.
# 4. **The data model is most of the work.** Once prices, contracts and exchange rates sit in the right places, the rest of a production system reads them without asking questions.

# %% [markdown]
# ## Learning objectives
#
# - Say what an individual futures contract is, what a roll calendar does, and why AFTS3 explains but does not rebuild them.
# - Name the columns of pysystemtrade's multiple prices (priced, carry and forward contracts) and read AFTS3's carry table as the same thing.
# - Explain Panama back-adjustment and measure its signature in data: the gap between the adjusted and the current price changes only at rolls.
# - Write AFTS3's data as pysystemtrade CSV files and as a Parquet store, read the store back, and say exactly what comes back equal and what does not.
# - Explain the two conventions that make a store differ from AFTS3's own files (daily normalisation, PST-001; one current price, PST-002) and quote how far they reach, with numbers computed here.
#
# ## Prerequisites
#
# - 00.2 and 00.3 (back-adjusted price, the carry table and the repository), 04.1 (carry), 09.3 (why the data must be checked before anything trades).

# %% [markdown]
# ## Intuition first
#
# ### A train timetable
#
# A futures **contract** is a train with a fixed departure date: the S&P 500 contract that expires in December is a different train from the one that expires in March, and each has its own price on the same day. You cannot ride one train forever, so a trader who wants constant exposure steps off the old train a few days before it leaves and onto the next. That step is a **roll**.
#
# - A **roll calendar** is the timetable of those steps: for each instrument, the dates on which you move from one contract to the next.
# - **Individual contract prices** are the price histories of each train. pysystemtrade stores them, builds the roll calendar from them, and stitches one long series.
# - **Multiple prices** are what pysystemtrade keeps from the stitching: for every day the price of the contract being held, the price of a neighbouring contract used for carry, and a third price for a further contract, each with its contract id.
# - **Back-adjustment** shifts the old trains' prices so that the stitched series has no jump at a roll. The result is the series a backtest uses for profit and loss.
#
# ### Why two prices per day
#
# On the roll day the old and the new contract have different prices because their delivery dates differ. If you glued the raw prices together, the series would jump by that difference although nobody made or lost a cent. Back-adjustment adds a constant to everything before the roll to remove the jump. The constant is the **gap** between the adjusted price and the current (raw) price; a series stitched this way carries a different gap in every period between two rolls. That is the one fact the notebook measures: **the gap changes on roll days, and on no other day.**
#
# First the set-up: imports, the repository, and the three instruments of the book.

# %%
import tempfile
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.data.parquet import ParquetRepository
from afts3.integrations.pysystemtrade.export import export_csv
from afts3.integrations.pysystemtrade.repository import PstParquetRepository
from afts3.integrations.pysystemtrade.store import write_store

repo = ParquetRepository()
catalogue = repo.catalogue()
CODES = ["SP500_micro", "US10", "GAS_US"]
daily = {code: repo.daily_prices(code) for code in CODES}
carry = {code: repo.carry(code) for code in CODES}
summary = pd.DataFrame(
    {
        "first daily date": {c: daily[c].index[0].date() for c in CODES},
        "last daily date": {c: daily[c].index[-1].date() for c in CODES},
        "daily rows": {c: len(daily[c]) for c in CODES},
        "carry rows": {c: len(carry[c]) for c in CODES},
        "carry columns": {c: ", ".join(carry[c].columns) for c in CODES},
    }
)
summary

# %% [markdown]
# **Read the table.** Each instrument has two tables: `daily` (`adjusted` and `current`, one row per trading day) and `carry` (`price`, `carry` and their contract ids, one row per date on which the *carry* data exist). The carry table has more rows than the daily table (NOTE-002: it also has dates on which the price is missing, mostly holidays). US10's carry table has two more columns, `forward` and `forward_contract`: that is the "third price" of the intuition.

# %% [markdown]
# ## The maths, explained
#
# ### A contract id is a date
#
# AFTS3 and pysystemtrade both name a contract by the year and month of its delivery, written as eight digits `YYYYMM00`: `20221200` is the December 2022 contract (the last two digits are a day field that these files leave at zero). The distance between two contracts in months is
#
# $$d = 12\,(Y_B - Y_A) + (M_B - M_A)$$
#
# - $Y$ and $M$: the year and the month taken out of the id;
# - $d$: how many months contract $B$ is *later* than contract $A$ (negative if earlier). The carry rule of 04.1 divides a price gap by this distance (in years) to get an annualised carry.
#
# ### Panama back-adjustment and the gap
#
# Let $P_t$ be the **current price** on day $t$ (the price of the contract held that day) and $A_t$ the **adjusted price**. Define the **gap**
#
# $$G_t = A_t - P_t$$
#
# - Between two rolls the contract does not change, so the adjusted price moves exactly as the current price does: $A_t - A_{t-1} = P_t - P_{t-1}$, and therefore $G_t = G_{t-1}$.
# - On a roll day $t$ the held contract changes. $A$ is built so that its change that day is the move of the *new* contract, with the new contract's own price on the previous day; the gap therefore takes a step $J_t = G_t - G_{t-1}$. One reading of that step, for a carry contract that is **later** than the held contract: $J_t$ is the held contract's price minus the carry contract's price on the day before the roll (the old contract against the new one it is about to be replaced by). We test that reading below.
# - The method adds the steps backwards from the end, so the gap is zero on the last day and the adjusted price equals the current price there. Further back, the adjusted price drifts away from the raw one by the sum of the steps since. That is why adjusted prices from long ago can be negative or tiny and why profit and loss is computed from *changes* in the adjusted price, never from its level (00.2).
#
# What it means for a trader: the gap is bookkeeping, not a trade. It changes only on roll days, it is exact (a difference of two floats), and a data fault such as a missing roll shows up as a gap that moves on an ordinary day.

# %% [markdown]
# ## Build it yourself: the data model in files
#
# ### 1. Write the files
#
# `export_csv(repo, codes, dest)` writes pysystemtrade's CSV layout; `write_store(repo, codes, store, currencies)` writes its Parquet store. Both take any `MarketDataRepository`, so they work from AFTS3's files. We pass `currencies=("EUR",)` so that a spot FX file is written too: every instrument of the book is quoted in dollars, which needs no conversion, so the euro is the only FX series in the data. The folder is temporary.

# %%
TMP = tempfile.TemporaryDirectory()
root = Path(TMP.name)
csv_dir, store_dir = root / "csv", root / "store"
csv_files = export_csv(repo, CODES, csv_dir, currencies=("EUR",))
store_files = write_store(repo, CODES, store_dir, currencies=("EUR",))
print("CSV files:")
for p in sorted(csv_files):
    print("  ", p.relative_to(csv_dir))
print("Parquet store files:")
for p in sorted(store_files):
    print("  ", p.relative_to(store_dir))

# %% [markdown]
# **Read the listing.** Three things are stored per instrument, and one per currency: `adjusted_prices` (one column of prices), `multiple_prices` (priced, carry and forward contracts) and, for FX, `spot_fx` (named `EURUSD`: the price of one euro in dollars). The CSV folder also holds `csvconfig`: `instrumentconfig.csv` (multiplier, currency, asset class) and `spreadcosts.csv`. `SpreadCost` is the catalogue's `cost_per_contract` divided by the multiplier, so that pysystemtrade's cost per contract equals AFTS3's cost; the table below recomputes it.

# %%
config = pd.read_csv(csv_dir / "csvconfig" / "instrumentconfig.csv").set_index("Instrument")
spread = pd.read_csv(csv_dir / "csvconfig" / "spreadcosts.csv").set_index("Instrument")
check = pd.DataFrame(
    {
        "Pointsize": config["Pointsize"],
        "SpreadCost": spread["SpreadCost"],
        "cost_per_contract (catalogue)": {c: catalogue.get(c).cost_per_contract for c in CODES},
    }
)
check["SpreadCost x Pointsize"] = check["SpreadCost"] * check["Pointsize"]
assert np.allclose(check["SpreadCost x Pointsize"], check["cost_per_contract (catalogue)"], rtol=1e-12)
check

# %% [markdown]
# ### 2. Read the multiple prices
#
# Here are GAS_US's multiple prices as written in the CSV, around a date where the carry table has no price. Contract ids are read as text, as they sit in the file: a missing contract is an **empty string**, not a number (this is pysystemtrade's way; the reader maps it back to a missing `Int64`).

# %%
multiple_csv = pd.read_csv(csv_dir / "multiple_prices_csv" / "GAS_US.csv", index_col="DATETIME", parse_dates=True, dtype={"CARRY_CONTRACT": str, "PRICE_CONTRACT": str, "FORWARD_CONTRACT": str}, keep_default_na=False, na_values={"PRICE": [""], "CARRY": [""], "FORWARD": [""]})
no_price = multiple_csv["PRICE"].isna()
first_gap = int(np.flatnonzero(no_price.to_numpy())[0])
multiple_csv.iloc[first_gap - 2 : first_gap + 3]

# %% [markdown]
# **What is measured.** The six columns are `CARRY`, `CARRY_CONTRACT`, `PRICE`, `PRICE_CONTRACT`, `FORWARD` and `FORWARD_CONTRACT`; AFTS3's `carry` table is the same data under lower-case names, with `price` for `PRICE`. GAS_US has no forward contract, so `FORWARD` is empty and `FORWARD_CONTRACT` is `""` throughout (PST-003). On the dates where the price is missing, the row exists but the price and its contract are empty.
#
# Next, how far apart the contracts are, from the contract ids alone (the formula of the maths section).

# %%
def contract_months(ids: pd.Series) -> pd.Series:
    """Delivery month of a YYYYMM00 id as a count of months (missing ids stay missing)."""
    ids = ids.dropna().astype("int64")
    return (ids // 10_000) * 12 + (ids // 100) % 100


def months_between(table: pd.DataFrame, later: str, earlier: str) -> pd.Series:
    return (contract_months(table[later]) - contract_months(table[earlier])).dropna()


months_apart = pd.DataFrame({code: months_between(carry[code], "carry_contract", "price_contract").value_counts() for code in CODES}).fillna(0).astype(int).sort_index()
months_apart.index.name = "months the carry contract is later (rows)"
months_apart

# %% [markdown]
# **Read the table.** For the two financial futures the carry contract is always the *next* quarterly contract after the one held, so the carry contract is later than the price contract. For GAS_US the carry contract is the one **before** the held contract (an earlier month), and on a few rows it is the same month. The next section counts the rolls the data hold and sets them beside the catalogue's `rolls_per_year`.

# %% [markdown]
# ### 3. Roll dates, from the contract ids
#
# A roll calendar says on which day a position moves from one contract to the next. AFTS3 holds no contract prices, so it cannot rebuild the calendar (pysystemtrade builds it from the contracts' own prices and a rule per instrument). What the data *do* let us do is read the rolls the data *already contain*: a roll row is a **daily row whose price contract differs from that of the daily row before**. A date at which the price is missing has no contract, and we skip it rather than compare with it.

# %%
def roll_rows(code: str) -> pd.DatetimeIndex:
    """Daily rows of `code` whose price contract differs from the previous daily row's."""
    contract = carry[code]["price_contract"].reindex(daily[code].index).dropna()
    changed = contract.diff().iloc[1:] != 0
    return contract.index[1:][changed.to_numpy()]


rolls = {code: roll_rows(code) for code in CODES}
rhythm = pd.DataFrame(
    {
        "roll rows": {c: len(rolls[c]) for c in CODES},
        "median rolls per full year": {c: float(pd.Series(1, index=rolls[c]).groupby(rolls[c].year).sum().loc[1995:2021].median()) for c in CODES},
        "catalogue rolls_per_year": {c: catalogue.get(c).rolls_per_year for c in CODES},
        "first roll": {c: rolls[c][0].date() for c in CODES},
        "last roll": {c: rolls[c][-1].date() for c in CODES},
    }
)
rhythm

# %% [markdown]
# **Read the table.** The two financial futures show the same median, which fits one roll per delivery quarter; natural gas shows a larger one. The "full years" column uses 1995 to 2021 so that the partly covered first and last years do not drag the median. The catalogue's own `rolls_per_year` is filled for US10 only (an empty value prints as `None` or `NaN`). These are counts of the contract changes in the data, not a statement about when a trader *should* roll.

# %% [markdown]
# ### 4. Panama back-adjustment: the gap changes only at rolls
#
# We compute the gap $G_t$ of the maths section for each instrument, find the days on which it changes, and ask how many of those days are roll rows. "Changes" is a change larger than $10^{-9}$ in absolute value: the gap is a difference of two floating-point numbers, so exact zero is too strict. Then the same count with the roll one row later and one row earlier, to see how a calendar mismatch would show.

# %%
TOL = 1e-9


def gap_of(code: str) -> pd.Series:
    return daily[code]["adjusted"] - daily[code]["current"]


def gap_change_days(code: str) -> pd.DatetimeIndex:
    step = gap_of(code).diff()
    return step.index[(step.abs() > TOL).to_numpy()]


rows = {}
for code in CODES:
    index = daily[code].index
    changes = gap_change_days(code)
    position = pd.Series(np.arange(len(index)), index=index)
    roll_pos = set(position.loc[rolls[code]])
    change_pos = position.loc[changes]
    rows[code] = {
        "gap changes": len(changes),
        "on a roll row": int(sum(p in roll_pos for p in change_pos)),
        "one row before a roll row": int(sum((p + 1) in roll_pos for p in change_pos)),
        "one row after a roll row": int(sum((p - 1) in roll_pos for p in change_pos)),
        "within one row of a roll row": int(sum((p in roll_pos) or (p + 1) in roll_pos or (p - 1) in roll_pos for p in change_pos)),
    }
gap_table = pd.DataFrame(rows).T.astype(int)
gap_table["gap on the last row"] = {code: float(gap_of(code).iloc[-1]) for code in CODES}
gap_table

# %% [markdown]
# **What is measured.** For SP500 every gap change is on a roll row, and for GAS_US all but a few are (the others are one row after a roll row, as the table shows); the gap on the last row is zero for all three instruments: the adjusted price ends on the current price, as the maths section said. For US10 *none* of the gap changes is on a roll row: they all fall **one row before** the roll row the carry table shows. That is NOTE-002 seen from the other side: US10's carry table is stamped one business day late, so its contract changes show a day after the price series changed contract. The two tables disagree on the *stamp*; the adjusted prices follow the daily table's calendar. Section 5 shows what the late stamp does to the carry table's `price`.
#
# Here is the gap of GAS_US over time, as a staircase: flat between rolls, a step on a roll row.

# %%
gas_gap = gap_of("GAS_US")
fig, axes = plt.subplots(2, 1, figsize=(9, 5.4), sharex=True)
daily["GAS_US"]["adjusted"].plot(ax=axes[0], label="adjusted")
daily["GAS_US"]["current"].plot(ax=axes[0], label="current")
axes[0].set_ylabel("price")
axes[0].legend()
gas_gap.plot(ax=axes[1], color="C3")
axes[1].set_ylabel("gap = adjusted - current")
axes[1].set_xlabel("date")
plt.tight_layout()
plt.show()

# %% [markdown]
# **Read the plot.** The two prices drift apart as we go back in time, and the lower panel is that distance: a staircase that is zero at the right-hand end. The steps are the roll rows' steps $J_t$. Their sizes depend on the term structure of the day: some are positive and some negative. A table of the sizes follows, and a test of the reading of $J_t$ from the maths section.

# %%
jump = gas_gap.diff()
gas_steps = jump.loc[rolls["GAS_US"]]
print(f"GAS_US roll rows: {len(gas_steps)} | positive steps: {int((gas_steps > TOL).sum())} | negative steps: {int((gas_steps < -TOL).sum())} | rolls with no step: {int((gas_steps.abs() <= TOL).sum())}")
print(f"the largest step in absolute size: {gas_steps.loc[gas_steps.abs().idxmax()]:.3f} on {gas_steps.abs().idxmax().date()} (the price on that day: {daily['GAS_US']['current'].loc[gas_steps.abs().idxmax()]:.3f})")
print(f"smallest nonzero step: {gas_steps[gas_steps.abs() > TOL].abs().min():.3f}")

# %% [markdown]
# **Reading $J_t$ as a spread.** For SP500 the carry contract is later than the held one, so the reading of the maths section can be tested with the files we have: the step on a roll row should equal the held contract's price minus the carry contract's price on the row before. (The carry table's `price` is the held contract's price on the dates where both exist; its `carry` column is the neighbour's.)

# %%
sp_rolls = rolls["SP500_micro"]
sp_gap_steps = gap_of("SP500_micro").diff().loc[sp_rolls]
sp_prev = daily["SP500_micro"]["current"].shift(1).loc[sp_rolls] - carry["SP500_micro"]["carry"].reindex(daily["SP500_micro"].index).shift(1).loc[sp_rolls]
agree = (sp_gap_steps - sp_prev).abs() < 1e-6
print(f"SP500 roll rows where the step equals (held price - carry price) of the row before, within 1e-6: {int(agree.sum())} of {len(agree)} ({agree.mean():.3f})")
print(f"the correlation of the two over all roll rows: {sp_gap_steps.corr(sp_prev):.4f}")
mismatch = pd.DataFrame({"step": sp_gap_steps, "spread the day before": sp_prev})[~agree]
print(f"the {len(mismatch)} roll rows that do not agree: first on {mismatch.index[0].date()}, last on {mismatch.index[-1].date()}; absolute differences from {(mismatch.iloc[:, 0] - mismatch.iloc[:, 1]).abs().min():.3f} to {(mismatch.iloc[:, 0] - mismatch.iloc[:, 1]).abs().max():.3f}")
print(mismatch.round(3).to_string())

# %% [markdown]
# **What is measured.** Most roll steps equal the spread to the next contract on the day before, to within a millionth. The roll rows that do not agree are listed above; the printed range gives how far they are from the spread and the printed dates say where in the sample they sit. The relation is **not exact on every row**; we have not found out why for each one, and the data do not contain what we would need to check it (the individual contract prices). Read it as evidence that the steps are roll spreads, not as a proof.

# %% [markdown]
# ### Exercise 1: count the rolls in the carry table
#
# The **carry table** of GAS_US (`carry["GAS_US"]`, the table's own dates, not the daily table's) holds the contract id of the price in `price_contract`. Some of its rows have no price, and therefore no contract.
#
# 1. A roll is a contract change between a row and the *previous known* contract id. Count the rolls in each calendar year of the carry table, dated by the row on which the new contract first appears.
# 2. Set `gas_rolls` to the total number of rolls in the table, `busiest_year` to the year with the most rolls, and `busiest_year_rolls` to how many rolls that year had.

# %%
gas_rolls = None  # TODO: the total number of GAS_US rolls in the carry table
busiest_year = None  # TODO: the calendar year with the most GAS_US rolls
busiest_year_rolls = None  # TODO: its number of rolls

# %%
_ids = carry["GAS_US"]["price_contract"].dropna().astype("int64")
_starts = _ids.index[1:][(_ids.to_numpy()[1:] != _ids.to_numpy()[:-1])]
_per_year = pd.Series(_starts.year).value_counts()
_checks.check_close(gas_rolls, len(_starts), "gas_rolls")
_checks.check_close(busiest_year, int(_per_year.idxmax()), "busiest_year")
_checks.check_close(busiest_year_rolls, int(_per_year.max()), "busiest_year_rolls")

# %% [markdown]
# ### Exercise 2: the gap on a roll row
#
# `roll_rows("GAS_US")` is the list of GAS_US's roll rows (daily rows whose contract differs from the row before's). On each of them take the step of the gap, $J_t = G_t - G_{t-1}$, with $G = $ adjusted $-$ current.
#
# 1. Set `biggest_step` to the step of the **largest absolute size** (keep its sign).
# 2. Set `flat_rolls` to the number of roll rows on which the gap did **not** change.

# %%
biggest_step = None  # TODO: the signed step with the largest absolute value on a roll row
flat_rolls = None  # TODO: roll rows on which the gap does not change

# %%
_g = daily["GAS_US"]["adjusted"].to_numpy() - daily["GAS_US"]["current"].to_numpy()
_where = daily["GAS_US"].index.get_indexer(roll_rows("GAS_US"))
_steps = _g[_where] - _g[_where - 1]
_checks.check_close(biggest_step, _steps[np.abs(_steps).argmax()], "biggest_step")
_checks.check_close(flat_rolls, int(np.isclose(_steps, 0.0, atol=1e-9).sum()), "flat_rolls")

# %% [markdown]
# ## The library way: read the store back
#
# `PstParquetRepository(store, local=repo)` is a `MarketDataRepository` over the store: `daily_prices`, `carry` and `fx_rate` read the Parquet files; `catalogue` and `example_returns` come from `local`. The engine takes it wherever it takes `ParquetRepository`. First what sits in a file, then what the repository returns.

# %%
raw = pd.read_parquet(store_dir / "futures_multiple_prices" / "GAS_US.parquet")
print("index name:", raw.index.name, "| index dtype:", raw.index.dtype)
print("contract column dtype:", raw["PRICE_CONTRACT"].dtype, "| a missing contract in the file is", repr(raw.loc[raw["PRICE"].isna(), "PRICE_CONTRACT"].iloc[0]))
pst = PstParquetRepository(store_dir, local=repo)
back = pst.daily_prices("GAS_US")
print("repository index dtype:", back.index.dtype, "| index name:", back.index.name)
print("the store holds:", {kind: pst.available(kind) for kind in ("daily", "carry", "fx")})

# %% [markdown]
# **What is measured (PST-001).** The files keep time stamps in microseconds (`datetime64[us]`), the index is named `index`, and a missing contract id is an empty string. AFTS3's tables want midnight stamps in nanoseconds, an index named `date`, and `Int64` contract ids with `<NA>` for missing ones. The repository converts, one row per calendar day with the last valid value of each column. Here every day has one stamp, so nothing changes; an IB-built store can hold several stamps per day, and then only the last valid value of each column is kept.
#
# Now the round trip: what comes back equal to the original, and what does not.

# %%
rows = {}
for code in CODES:
    adjusted_equal = bool(daily[code]["adjusted"].equals(pst.daily_prices(code)["adjusted"]))
    carry_equal = bool(carry[code].equals(pst.carry(code)))
    current_back = pst.daily_prices(code)["current"]
    current_differs = ((current_back - daily[code]["current"]).abs().fillna(np.inf) > 1e-12)
    rows[code] = {
        "adjusted equal": adjusted_equal,
        "carry table equal": carry_equal,
        "carry columns": ", ".join(pst.carry(code).columns),
        "daily rows": len(current_back),
        "`current` differs": int(current_differs.sum()),
    }
fx_equal = bool(repo.fx_rate("EUR").equals(pst.fx_rate("EUR")))
print("EUR spot FX equal after the round trip:", fx_equal)
roundtrip = pd.DataFrame(rows).T
roundtrip

# %% [markdown]
# **What is measured.** The adjusted prices, the carry tables and the FX series come back equal for all three instruments. The `carry columns` column shows PST-003: SP500 and GAS_US have no forward columns in AFTS3's data, the store holds them empty, and the reader drops them again; US10 keeps its forward columns. What does **not** come back is the daily `current` price: it differs on thousands of US10 dates, on a handful of SP500 dates and on no GAS_US date. That is PST-002, next.

# %% [markdown]
# ### 5. Two conventions: one current price, and what normalising the days does
#
# **PST-002.** pysystemtrade keeps one current price per day, the multiple prices' `PRICE`. AFTS3's data have two: the daily table's `current` and the carry table's `price`, which can differ. The store holds only the second, so reading `daily_prices(code).current` from the store gives the carry price on the adjusted prices' dates. The table below counts, for each instrument, the dates present in both tables and how often the two prices agree (both present, and equal within $10^{-9}$).

# %%
rows = {}
for code in CODES:
    both = daily[code][["current"]].join(carry[code]["price"].rename("carry price"), how="inner")
    equal = ((both["current"] - both["carry price"]).abs() <= TOL)
    rows[code] = {
        "dates in both tables": len(both),
        "prices equal": int(equal.sum()),
        "carry price missing": int(both["carry price"].isna().sum()),
        "dates only in the daily table": len(daily[code].index.difference(carry[code].index)),
        "carry-only dates (NaN price)": int(carry[code]["price"].reindex(carry[code].index.difference(daily[code].index)).isna().sum()),
    }
price_table = pd.DataFrame(rows).T
sp_both = daily["SP500_micro"][["current"]].join(carry["SP500_micro"]["price"], how="inner")
sp_off = sp_both.index[((sp_both["current"] - sp_both["price"]).abs() > TOL).to_numpy()]
print("SP500 dates in both tables where the prices differ:", [(d.date(), round(float(sp_both.loc[d, "current"] - sp_both.loc[d, "price"]), 6)) for d in sp_off], "| last carry date:", carry["SP500_micro"].index[-1].date())
price_table

# %% [markdown]
# **What is measured.** GAS_US's two prices agree on every common date and SP500's on all but one (the printed date, the last day of the carry table, where the data differ by the printed amount), but US10's agree on only a small share of dates. NOTE-002 says why: US10's carry table is stamped one business day late, so its `price` on a date is the price of the day before. Exercise 3 asks you to count that.
#
# **What the convention costs.** The parity log (PST-002) records the effect of reading `current` from the store rather than from the files: US10's one-instrument backtest changes position on most dates, and an SP500 run loses all of its costs-on returns because its last `current` values are missing (the daily table has rows after the carry data end). Those figures come from scratch runs and the integration test and are not recomputed here. The decision is that AFTS3 follows pysystemtrade's model: there is one current price, the `PRICE`, and it is what a store holds. The rows of the daily table are the adjusted prices' dates; `current` is `PRICE` on those dates and missing where `PRICE` has no row.

# %% [markdown]
# ### Exercise 3: where US10's two prices disagree
#
# `daily["US10"]` and `carry["US10"]` are US10's two tables. Use only the dates present in **both** tables.
#
# 1. Set `n_agree` to the number of those dates on which both prices exist and are equal within $10^{-9}$.
# 2. NOTE-002 says the carry table's `price` is the previous day's. Set `n_late` to the number of those dates on which the carry table's `price` equals the daily table's `current` of the **previous row of the daily table** (within $10^{-9}$).

# %%
n_agree = None  # TODO: dates in both tables where the two prices agree
n_late = None  # TODO: dates where the carry price equals the previous daily row's current

# %%
_d, _c = daily["US10"]["current"].to_numpy(), carry["US10"]["price"].reindex(daily["US10"].index).to_numpy()
_checks.check_close(n_agree, int(np.sum(np.abs(_d - _c) <= 1e-9)), "n_agree")
_checks.check_close(n_late, int(np.sum(np.abs(_d[:-1] - _c[1:]) <= 1e-9)), "n_late")

# %% [markdown]
# ## Experiment: does the late stamp reach the gap?
#
# If US10's carry table is one day late, the contract changes it shows should sit one row *after* the days on which the daily table's gap moves. We check it directly: for each gap change, is the contract on the next row different from the contract on this one?

# %%
us_gap_days = gap_change_days("US10")
position = pd.Series(np.arange(len(daily["US10"])), index=daily["US10"].index)
contract_on_daily = carry["US10"]["price_contract"].reindex(daily["US10"].index)
rows = []
for day in us_gap_days:
    i = int(position.loc[day])
    if i + 1 < len(contract_on_daily):
        rows.append(contract_on_daily.iloc[i + 1] != contract_on_daily.iloc[i])
rows = pd.Series(rows)
print(f"US10 gap changes: {len(us_gap_days)} | followed by a contract change on the next row: {int(rows.sum())} of {len(rows)}")
roll_pos_us = position.loc[rolls["US10"]].to_numpy()
unmatched = [i for i in roll_pos_us if i == 0 or abs(gap_of("US10").diff().iloc[i - 1]) <= TOL]
print(f"US10 roll rows with no gap change on the row before: {len(unmatched)}; the gap steps on those rows' previous rows: {[round(float(gap_of('US10').diff().iloc[i - 1]), 6) for i in unmatched if i > 0]}")

# %% [markdown]
# **What is measured.** Every gap change that has a next row is followed by a contract change on that row, so the late stamp is a one-row shift of the whole contract column, not a few bad dates. The roll rows without a gap change before them are listed above with the gap step on the row before (zero or none): rolls at which the gap did not move, as for GAS_US. This is a statement about how the data are *stamped*, not about how prices were made.

# %% [markdown]
# ## Pitfalls
#
# - **Counting contract changes with `diff()` on a column that has missing values.** A missing contract id makes the difference missing, and the comparison skips it: the count falls short without an error (Exercise 1).
# - **Testing a floating-point gap with `== 0`.** The gap is a difference of floats, so a flat stretch can differ from zero by rounding. Use a tolerance.
# - **Reading adjusted-price levels as prices.** The gap is zero at the end and large far back; only changes in the adjusted price are profits.
# - **Comparing two series on different calendars.** The carry table has dates the daily table does not (NOTE-002); join on the dates you mean, and say which.
# - **Treating the late US10 stamp as a one-day price lag.** It is a stamp on the contract and price columns of the carry table; the adjusted prices follow the daily table's calendar.
# - **Assuming a read of a store equals the files.** Everything round-trips except the convention in PST-002; an exact comparison of `current` fails for US10 by construction.
# - **Believing this notebook rebuilds a roll calendar.** It does not; without individual contract prices it only reads the rolls the data already contain.
# - **Reading anything here as advice.** The numbers describe three instruments' data files.

# %% [markdown]
# ## Recap
#
# - A futures price series is a chain of **individual contracts**; a **roll calendar** says when to step from one to the next. AFTS3 holds no individual contract prices, so it cannot rebuild either; pysystemtrade builds both from them.
# - **Multiple prices** hold, for each day, the price of the held contract, of a **carry** contract and of a **forward** contract, each with its contract id (a `YYYYMM00` **contract id**, whose distance in months is $12\,\Delta Y + \Delta M$). AFTS3's carry table is the same data in lower case, with the forward columns optional (PST-003).
# - **Panama back-adjustment** keeps a gap between adjusted and current prices that is constant between rolls, changes on roll rows, and is zero at the end; for SP500 a roll step is mostly the spread between the held and carry contracts the day before. For US10 the roll rows of the carry table fall one row after the gap changes (NOTE-002).
# - `export_csv` and `write_store` write AFTS3's data in pysystemtrade's layout; `PstParquetRepository` reads a store back. Adjusted prices, carry tables and FX come back equal; time stamps are normalised to one row per day at midnight (PST-001), and `current` is the multiple prices' `PRICE`, which differs from AFTS3's daily `current` where the two tables' prices differ (PST-002).
# - Nothing here is advice, and nothing here talks to a broker.
#
# ## Glossary terms
#
# - **Back-adjustment gap**, **Contract id**, **Individual contract**, **Multiple prices**, **Panama back-adjustment**, **pysystemtrade store**, **Roll calendar**, **Spot FX** (new terms).
# - **Back-adjusted price** (`adjusted`), **Carry contract**, **Carry table**, **Current price** (`current`), **Parquet**, **Price contract**, **Repository**, **Roll** (existing terms).
#
# ## Further reading
#
# - The [pysystemtrade](https://github.com/pst-group/pysystemtrade) repository and its documentation for its data model, roll calendars and back-adjustment; `docs/pysystemtrade-map.md` for how each AFTS3 piece corresponds to a pysystemtrade module.
# - `docs/parity-log.md` (PST-001, PST-002, PST-003) and `docs/bug-log.md` (NOTE-002).
# - Previous: [09.3](09_3_paper_trading_and_operations.ipynb), *Paper trading and operations; what Interactive Brokers and pysystemtrade add, and the book wrap-up*.
# - Next: the next notebook of Part X (not written yet).

# %%
TMP.cleanup()
