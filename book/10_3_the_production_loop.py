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
# # 10.3 The production loop; how the hook asks AFTS3 for targets
#
# ## Where this comes from
#
# Notebook 10.1 moved AFTS3's *data* into pysystemtrade's layout and 10.2 compared the two systems' *answers*. This notebook is about what happens next if you want a broker to act on those answers: the **production loop** of pysystemtrade, a chain of small programs run in a fixed order, and the one place where AFTS3 plugs into it. AFTS3 does not send orders. It answers one question, "what positions do you want, and inside which band may they sit?", and writes the answer into a small file, the **targets file**. A piece of glue code in the author's fork of pysystemtrade, the **hook**, asks the question, checks the file, and only then hands the bands to pysystemtrade, which turns them into orders.
#
# There is no AFTS chapter behind this: the production slice is new in `afts3` (the plan calls it **P3**: pysystemtrade runs the production loop, AFTS3 supplies the targets). The notebook does not import pysystemtrade, and it does not talk to Interactive Brokers, to a database or to the sibling checkout. The hook is code in the fork's `afts3_bridge` package, which cannot be imported from here (it runs in pysystemtrade's own, older, Python environment); we describe it from its source and from the daily-cycle runbook, and re-write its checks as a few lines of illustration.
#
# | | |
# |---|---|
# | AFTS chapter | none (the buffer of Chapter 8 and the position sizing of Chapter 11 are what the targets are made of) |
# | Original file | none; the production slice is new in `afts3` |
# | `afts3` modules | `afts3.integrations.pysystemtrade.store` (`write_store`), `afts3.integrations.pysystemtrade.repository` (`PstParquetRepository`), `afts3.backtest.targets` (`latest_targets`, `InstrumentTarget`, `TargetPositions`: the call and the two records it returns and `write_targets` takes), `afts3.trading.buffering` (`buffer_band`), `afts3.integrations.pysystemtrade.targets_file` (`write_targets`, `read_targets`, `validate_targets`, `TARGETS_SCHEMA`), the command `afts3 pst positions` (`afts3.cli`) |
# | Recipe ids | none; the strategy is `examples/configs/pst_paper_trend_carry.yaml` |
# | Bug-log and parity entries | [PST-004](../docs/parity-log.md) (the business-day rule that gives pysystemtrade's latest price date), [NOTE-030](../docs/bug-log.md) (a NaN final vol with costs on) |
#
# **Educational only.** The notebook uses AFTS3's own public data, cut at a date long in the past. Nothing here says that the strategy works, and nothing here should be run on a real account: the book's advice is **paper trading first** (09.3), and 10.4 takes that up.

# %% [markdown]
# ## Why this matters
#
# 1. **A backtest ends at a result; a production system ends at an order.** Between the two sit processes that update prices, size the account, decide, and send. If you cannot say which process does which, you cannot tell which one broke when a number looks wrong.
# 2. **The hand-over is where silent errors live.** A number that is wrong but plausible (a position computed on yesterday's prices, for instance) is more dangerous than a crash. The checks the hook makes before it writes anything exist because each of them would otherwise be a way to trade on something that is not what you think it is.
# 3. **A file with a name and a schema is a contract.** AFTS3 and pysystemtrade run in different Python environments and never import each other. They exchange one JSON file. Knowing its fields, who writes each and who checks each, tells you what the system promises and what it leaves to you.
# 4. **Small accounts get small bands.** The band is made of whole contracts. How wide it is, and whether it contains zero, depends on the capital you give the sizing formula: a point that 01.5 made about minimum capital turns up again here, in the file.

# %% [markdown]
# ## Learning objectives
#
# - Put the production processes in their order, say what each one reads and writes, and which of them touches the broker.
# - Say which data live in Parquet files and which in MongoDB, and which of the two AFTS3 reads.
# - Run the command `afts3 pst positions` on a store, and read its output file **field by field**: who writes each field, and which check reads it.
# - Compute a **buffer band** by hand (half-width, edges, rounding) and see that capital scales it.
# - Explain why the hook refuses a targets file whose `price_date` is **not equal** to pysystemtrade's latest price date, and why the instrument set must match exactly.
# - Validate a hand-edited targets document, and say which edits `validate_targets` cannot see.
# - Say what the hook's freshness check compares (the last raw price stamp with a date from the clock), what it catches that the comparison with the store cannot, and what it still cannot see.
#
# ## Prerequisites
#
# - 01.5 (position sizing and minimum capital), 03.5 and 06.3 (buffering), 04.2 (trend and carry together), 10.1 (the pysystemtrade store and its Parquet files), 10.2 (how the two systems relate).

# %% [markdown]
# ## Intuition first
#
# ### A kitchen, a pass and a delivery driver
#
# Think of a restaurant that delivers. **The kitchen** (AFTS3) decides what to cook and writes an order slip: dish, quantity, an allowed range ("between two and four portions"). **The pass** (the hook) is the counter where the slip is checked before it goes anywhere: is this slip for today's menu, from our own kitchen, for dishes we actually serve, with sensible numbers? Only then does the slip go on **the rail** (the order stack), from which **the driver** (the stack handler) takes the food out the door, and sends back what really got delivered. At closing someone compares the slips with the deliveries (the reports).
#
# Three things follow from the picture.
#
# - The kitchen never talks to the driver. Everything it says is on the slip, so the slip has to say enough: which day's prices it was cooked from, which recipe card, which version of the kitchen, how big the restaurant was.
# - The pass is deliberately strict and a little dull. A slip that is a day old is refused even if every number on it is "reasonable": *reasonable* is exactly what a stale slip looks like.
# - The range, not the single quantity, is what travels. The driver does not chase the ideal number of portions; they deliver when the count falls **outside** the range. That range is the buffer of 03.5 and 06.3.
#
# ### The loop, in the order it must run
#
# pysystemtrade's production side is a set of separate programs (the plan and the runbook call them *processes*), each run by hand in this slice after the US close. Their **order is the point**: each one reads what the one before wrote.
#
# 1. **Prices.** Download the day's bars from the broker and merge them into stored contract prices.
# 2. **Multiple and adjusted prices.** Rebuild, from the contract prices, the table of held, carry and forward contract prices (10.1) and the back-adjusted series.
# 3. **Capital.** Read the account's value, then give each strategy its share. The sizing formula uses this number.
# 4. **Systems.** Run the strategy to get its target positions. For this slice the *hook* runs here and asks AFTS3.
# 5. **Orders.** Compare each instrument's actual position with its band, and create instrument-level orders that bring a position that is outside its band back to the nearer edge (a position inside its band gets no order). Nothing goes to the broker yet.
# 6. **Stack handler.** During market hours, turn those into contract orders, **send them to the broker**, and record fills.
# 7. **Reports.** Compare what the system holds with what the broker says, and (AFTS3's own report) the targets with the recorded positions. 10.4 does the second one.
#
# The **paper-account guard**, a check that the broker session belongs to a paper account, is run before the loop starts, again as the first thing the hook does, and again by the fork's **guarded entry point** (`python -m afts3_bridge.run_guarded <process>`) for each of the processes that write price stamps or create or send orders: the price update, the order generator's two programs and the stack handler. The entry point runs its checks in this order, and starts the process only if all pass: the **stamp zone** (read from the private configuration alone, before any connection; see section 5), the paper-account guard (on a data connection of its own, which it closes, releasing the broker client number) and, for the two order-generating processes only, the **band age** and then the **position check** (10.4). It then starts the process in the *same* Python process, so the process reads the same private configuration the checks read; a refusal prints `FAIL: ...`, exits with status one and starts nothing. The processes have no guard of their own, so the runbook never starts them directly (for the handler it also has you set the process status to Go before it starts). The price update, being guarded too, refuses until the owner has confirmed the paper-account rule, like every order process. The stack handler runs all day, so the fork's own handler, which the entry point starts, repeats the guard on its own connection: at its start, every few minutes while it is not paused, and before the end-of-process clean-up that cancels broker orders. A refusal stops it for the rest of the process; only the owner, following the runbook, starts it again (10.4). The notebook shows the rule as an illustration; its details and the daily reconciliation are 10.4.

# %% [markdown]
# ## The maths, explained
#
# ### From a forecast to a band
#
# Notebook 03.5 and 06.3 gave the buffer. For one instrument on one day, let $N^{*}$ be the **optimal position** (the unrounded number of contracts the sizing formula asks for), $\bar N$ the **average position** (the position at an average forecast of ten, 01.5 and 03.4), and $f$ the buffer fraction from the config. The band is
#
# $$\text{width} = |\bar N|\, f,\qquad \text{lower} = \operatorname{round}(N^{*} - \text{width}),\qquad \text{upper} = \operatorname{round}(N^{*} + \text{width}).$$
#
# - $|\bar N|\,f$: a fixed share of the position you would hold at an average forecast. It does **not** shrink when the forecast does, so a weak forecast leaves a band that is wide compared with the position (this is what stops small changes from being traded).
# - $\operatorname{round}$: the edges are whole contracts, because a contract is the unit you can hold. A band can therefore have a lower edge and an upper edge on the *same* integer, and then the system will hold exactly that number.
# - what it means for a trader: you are **not** told to hold $N^{*}$. You are told to be anywhere between the edges, and to trade to the nearest edge only when you are outside.
#
# ### Capital enters through the sizing
#
# The optimal position is (01.5, 10.2)
#
# $$N^{*} = \frac{f_t}{10}\cdot\frac{K\,\tau\,\text{IDM}\,w}{M\,X\,\sigma\,16},\qquad \bar N = \frac{K\,\tau\,\text{IDM}\,w}{M\,X\,\sigma\,16}.$$
#
# - $K$: capital; $\tau$: the risk target; IDM and $w$: the diversification multiplier and the instrument weight; $M$ the contract multiplier; $X$ the FX rate; $\sigma$ the daily volatility in price points; $f_t$ the combined forecast (here $f_t$ is the forecast, not the buffer fraction).
# - Everything except $K$ is independent of capital, so **both $N^{*}$ and $\bar N$ are proportional to $K$**, and so is the half-width $|\bar N| f$. Double the capital and the numbers double *before* rounding; the integer edges then move by whole steps.
# - In production $K$ is not the config's placeholder: the hook passes pysystemtrade's **strategy capital**, and the command's `--capital` replaces the config's `capital`.
#
# ### Why "equal to the latest date", not "recent enough"
#
# The file carries, for every instrument, the date of the last price it was computed on, `price_date`. The hook compares it with the date of pysystemtrade's own last adjusted price, and the file's `price` with pysystemtrade's adjusted price of that day. The rule is **equality**. A file *older* than the store means the store moved on after AFTS3 read it; a file *newer* than the store means AFTS3 read something that pysystemtrade does not hold. In both cases the two systems are not looking at the same prices (and a price that differs on the same date means the store was edited after AFTS3 read it), and the bands would be sized on a market the order generator does not see.

# %% [markdown]
# ## Build it yourself: the loop in files and numbers
#
# First the set-up: imports, the strategy config and AFTS3's own repository. The config is the paper strategy of the integration plan: the chapter 11 rules with buffering on one equity future, one bond future and one energy future.

# %%
import contextlib
import copy
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path
from unittest import mock

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import display

import afts3
from afts3 import cli
from afts3.backtest.engine import (
    build_universe,
    compute_forecasts,
    compute_positions,
    prepare_inputs,
)
from afts3.backtest.targets import InstrumentTarget, TargetPositions, latest_targets
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.integrations.pysystemtrade import PINNED_COMMIT, runner
from afts3.integrations.pysystemtrade.repository import PstParquetRepository
from afts3.integrations.pysystemtrade.runner import PstError
from afts3.integrations.pysystemtrade.store import write_store
from afts3.integrations.pysystemtrade.targets_file import (
    TARGETS_SCHEMA,
    afts3_commit,
    read_targets,
    validate_targets,
    write_targets,
)
from afts3.trading.buffering import buffer_band

REPO_ROOT = Path(afts3.__file__).resolve().parents[2]
CONFIG_PATH = "examples/configs/pst_paper_trend_carry.yaml"  # relative to the AFTS3 checkout, as in production
config = load_config(REPO_ROOT / CONFIG_PATH)
CODES = list(config.instruments)
local = ParquetRepository()

WORK = tempfile.TemporaryDirectory(prefix="afts3_book_10_3_")  # everything below lives here and is deleted at exit
ROOT = Path(WORK.name)

print("strategy:", config.name)
print("instruments:", CODES)
print("config capital (a placeholder in production):", config.capital)
print("risk target:", config.risk_target, "| IDM:", config.idm, "| buffer fraction:", config.position_management.buffer_fraction)

# %% [markdown]
# ### 1. A store written from AFTS3's data, and why it is cut short
#
# `write_store` (10.1) writes AFTS3's data in pysystemtrade's Parquet layout. The command that produces targets reads such a store through `PstParquetRepository`. Production reads the store pysystemtrade keeps up to date; here we write one from the book's data.
#
# One thing about the book's data matters: the three instruments of the paper strategy **do not end on the same day**. `latest_targets` refuses to answer when they do not (the next cell shows the refusal), because a position for one instrument on Friday and for another on Thursday is not a position of the portfolio on one day. So the store we use is cut at the last date all three have. The cut is a property of this fixture, not a feature of the production system, where all three are updated every day.

# %%
last_dates = {code: local.daily_prices(code)["adjusted"].dropna().index[-1] for code in CODES}
display(pd.Series({c: d.date() for c, d in last_dates.items()}, name="last adjusted price in AFTS3's data"))
COMMON_END = min(last_dates.values())
print("common last date, used to cut the fixture:", COMMON_END.date(), COMMON_END.day_name())

full_store = ROOT / "store_full"
write_store(local, CODES, full_store, currencies=["EUR"])
try:
    latest_targets(config, PstParquetRepository(full_store, local=local))
except ValueError as exc:
    print("latest_targets on the uncut store refuses:")
    print("  ", exc)


# %%
class CutRepository:
    """AFTS3's local data cut at ``end``, so all instruments end on the same day."""

    def __init__(self, source, end):
        self._source, self._end = source, end

    def daily_prices(self, code):
        return self._source.daily_prices(code).loc[: self._end]

    def carry(self, code):
        return self._source.carry(code).loc[: self._end]

    def fx_rate(self, currency):
        return self._source.fx_rate(currency).loc[: self._end]

    def __getattr__(self, name):
        return getattr(self._source, name)


STORE = ROOT / "store"
written = write_store(CutRepository(local, COMMON_END), CODES, STORE, currencies=["EUR"])
repo = PstParquetRepository(STORE, local=local)
print("files written:")
for path in written:
    print("  ", path.relative_to(ROOT))

# %% [markdown]
# **What is measured.** The first table is the last day of each instrument in the book's data, and the printed refusal names the instruments and dates. The listing shows the store's collections (10.1): adjusted prices and multiple prices per instrument, and spot FX per currency. This is the same shape pysystemtrade's own price processes write.

# %% [markdown]
# ### 2. The processes, in order, and where their data live
#
# The table is the runbook's order (`docs/runbooks/pst-daily-cycle.md`), written as data. The module names are pysystemtrade's own; the last column says whether the process connects to the broker.

# %%
LOOP = pd.DataFrame(
    [
        ("prices", "sysproduction.update_historical_prices", "broker bars", "contract prices (Parquet)", "reads it (started through the guarded entry point, which runs the guard first)"),
        ("multiple and adjusted prices", "sysproduction.update_multiple_adjusted_prices", "contract prices", "multiple prices, adjusted prices (Parquet)", "no"),
        ("total capital", "sysproduction.update_total_capital", "broker account value", "capital (Parquet)", "reads it"),
        ("strategy capital", "sysproduction.update_strategy_capital", "total capital, weights in config", "capital per strategy (Parquet)", "no"),
        ("systems (the hook)", "sysproduction.update_system_backtests", "prices, strategy capital, AFTS3", "buffered optimal positions: lower, upper (Parquet)", "only the guard, which asks the session"),
        ("orders", "sysproduction.update_strategy_orders", "optimal positions, actual positions", "instrument orders on the stack (MongoDB)", "only the guard, through the guarded entry point"),
        ("stack handler", "sysproduction.run_stack_handler", "the stacks", "contract and broker orders, fills", "sends the orders (started through the guarded entry point, which runs the guard first and repeats it while it runs)"),
        ("reports", "interactive_diagnostics; afts3 pst reconcile", "positions, targets files", "reports (`afts3 pst reconcile` skips and names any `*.partial.json` file)", "the first compares with the broker, the second does not"),
    ],
    columns=["process", "module run by hand", "reads", "writes", "connects to the broker"],
)
LOOP.index = pd.RangeIndex(1, len(LOOP) + 1, name="order")
display(LOOP)
print("processes in the loop:", len(LOOP), "| of which never connect to the broker:", int((LOOP["connects to the broker"] == "no").sum()), "| connect only for the guard:", int(LOOP["connects to the broker"].str.startswith("only the guard").sum()))
print("the one that sends orders:", LOOP.index[LOOP["connects to the broker"].str.startswith("sends")].tolist(), LOOP.loc[LOOP["connects to the broker"].str.startswith("sends"), "process"].tolist())

# %% [markdown]
# **Read the table.** Each row writes what the next row reads, so the order cannot be changed. Look at the last column: no process but the stack handler sends anything to the broker. The hook ("systems") and the **order generator** ("orders") connect only for the guard, which asks the session which accounts it manages and sends nothing (the counts printed above), and the order generator writes only pysystemtrade's own records; the price and capital processes that connect to the broker only read. The guard is not a row of its own: the runbook runs it before the loop, the hook runs it as its first step, and the guarded entry point runs it before the price update and before the order processes (the two order-generator programs and the stack handler), which is why the price update's row also names the entry point. Two checks look at the **calendar**, because the comparisons with the store cannot. `latest_targets` compares the instruments with one another, and the hook's file checks compare the targets file with the store, which AFTS3 read too; a store that is stale for every instrument passes both (10.4 shows such a day). The first calendar check is the runbook's **freshness check** after the two price steps: a short script compares each instrument's last finite adjusted-price stamp with the New York session the owner types. The second is the hook's own **freshness check** against the clock, which section 5 writes out as an illustration. A third guards the step after the hook: a hook run that was refused writes no band, and the order generator would trade the previous session's bands, so the guarded entry point refuses to start the order generator when a band is older than the expected session's cutoff (the **band age**, 10.4). A fourth, after the band age and before the order process starts, reads pysystemtrade's own position records (the **position check**, 10.4). Nothing re-checks the orders themselves, which is why the runbook checks the instrument order stack before it lets the handler start: it is the last place to stop.
#
# **Where the data live.** pysystemtrade keeps its data in three kinds of place. The table below is copied from `sysproduction/data/production_data_objects.py` in the sibling checkout (which this notebook cannot import), the dictionary that says which class stores each kind of data.

# %%
BACKENDS = {  # data type -> storage class of pysystemtrade's production data layer
    "contract prices": "Parquet",
    "multiple prices": "Parquet",
    "adjusted prices": "Parquet",
    "spot FX prices": "Parquet",
    "capital": "Parquet",
    "optimal positions (the bands)": "Parquet",
    "strategy positions (recorded fills)": "Parquet",
    "contract positions": "Parquet",
    "historic spreads": "Parquet",
    "instrument configuration, roll parameters": "CSV",
    "sampled contracts": "MongoDB",
    "stored spread costs": "MongoDB",
    "instrument, contract and broker order stacks": "MongoDB",
    "historic orders (strategy, contract, broker)": "MongoDB",
    "roll state": "MongoDB",
    "process control": "MongoDB",
}
backends = pd.Series(BACKENDS, name="backend")
display(backends.to_frame())
print(backends.value_counts().to_dict())
print("collections in the store we wrote:", sorted(p.name for p in STORE.iterdir()))

# %% [markdown]
# **What is measured.** The printed counts say how many of the listed kinds sit in each backend. The prices **and the positions** (the bands the hook writes, and the fills pysystemtrade records) are Parquet files in the store; the **state of the running machinery**, the order stacks and the process control, is in MongoDB. AFTS3 reads the first and never touches the second: this is why a Parquet store written by `write_store` is enough for AFTS3's side of the work, and why no notebook of this book needs a database.
#
# One practical consequence: in the store we wrote above (the last line of the cell) there is no collection of strategy positions. pysystemtrade creates the folder the first time one of its processes reads it (the order generator does) and a file per instrument only when the stack handler records a fill; until then it reads every position as 0, and so does `afts3 pst reconcile`. 10.4 writes such files by hand for the reconciliation.

# %% [markdown]
# ### 3. The hook asks: `afts3 pst positions`
#
# Step four of the hook (numbered as in the module docstring of `run_system_afts3.py`, which is the source of truth; spec §6.6 lists fewer steps) runs, in the AFTS3 checkout and with the capital pysystemtrade holds for the strategy:
#
# ```
# uv run --project <afts3_root> afts3 pst positions <config> --store <store> --capital <capital> --out <file>
# ```
#
# The command first checks that the sibling pysystemtrade checkout is at the commit AFTS3 was tested against (the **pin**, `PINNED_COMMIT`). It then does what the next cells do, one step at a time: read the config and hash its bytes, take the capital from the command line, build a `PstParquetRepository` on the store, call `latest_targets`, and `write_targets` the result atomically (a failing run leaves no file). Any error prints `error: ...` and exits with status two.
#
# The pin check needs a sibling checkout, which a notebook must not need, so the helper below replaces *only that check* by a stub that returns the pinned commit (the tests of the command do the same). Everything else is the real command, called through `afts3.cli.main`. It runs with the AFTS3 checkout as its working directory, as the hook runs it, because the config path is relative to the checkout.

# %%
def commit_or_note() -> str:
    """The commit name the command writes: the checkout's HEAD, or a note outside a git checkout."""
    try:
        return afts3_commit()
    except PstError:
        return "not a git checkout"


def run_positions_command(store: Path, capital: float, out: Path) -> int:
    """`afts3 pst positions` through afts3.cli.main, with the pin check (which needs the sibling) stubbed."""
    argv = ["pst", "positions", CONFIG_PATH, "--store", str(store), "--capital", str(capital), "--out", str(out)]
    patches = [mock.patch.object(runner, "check_pin", lambda root: PINNED_COMMIT)]
    if commit_or_note() == "not a git checkout":  # an installed copy: the command cannot name a commit
        patches.append(mock.patch("afts3.integrations.pysystemtrade.targets_file.afts3_commit", lambda: "not a git checkout"))
    with contextlib.ExitStack() as stack:
        stack.enter_context(contextlib.chdir(REPO_ROOT))
        for patch in patches:
            stack.enter_context(patch)
        return cli.main(argv)


TARGETS_FILE = ROOT / "targets.json"
status = run_positions_command(STORE, 1_000_000, TARGETS_FILE)
print("exit status:", status)
print(TARGETS_FILE.read_text())
doc = read_targets(TARGETS_FILE)

# %% [markdown]
# ### The file, field by field
#
# The file is `afts3.targets/1`, a JSON document. The table lists each field with its value in the file just written, who computes it, and **who checks it**. The last two columns are read from the code: `validate_targets` in `afts3.integrations.pysystemtrade.targets_file` for AFTS3's check, and `afts3_bridge/targets.py` and `run_system_afts3.py` in the fork for the hook's.

# %%
sample = doc["instruments"][CODES[0]]
FIELDS = pd.DataFrame(
    [
        ("schema", doc["schema"], "the schema's name", "must be `afts3.targets/1`", "the same"),
        ("strategy_config", doc["strategy_config"], "the command line", "non-empty text", "not compared: the hook reads the config itself to list the instruments"),
        ("config_sha256", doc["config_sha256"][:16] + "...", "SHA-256 of the config file's bytes", "64 hex digits", "must **equal** the SHA-256 of the config file the hook itself read"),
        ("afts3_commit", doc["afts3_commit"][:12] + "...", "git HEAD of AFTS3, `-dirty` if the tree has changes", "non-empty text", "not compared: it is a record"),
        ("pysystemtrade_commit", doc["pysystemtrade_commit"][:12] + "...", "the pin check", "non-empty text", "not compared: it is a record"),
        ("created_utc", doc["created_utc"], "the clock, in UTC", "`YYYY-MM-DDTHH:MM:SSZ`", "must parse, has a time zone; names the kept copy"),
        ("capital", doc["capital"], "the command line", "a finite number", "must be positive and **equal** to the strategy capital it passed"),
        ("base_currency", doc["base_currency"], "fixed", "must be USD", "the same"),
        ("instruments", ", ".join(doc["instruments"]), "the config", "at least one", "must be **exactly** the strategy's instruments"),
        ("  price_date", sample["price_date"], "the last priced day", "`YYYY-MM-DD`", "must **equal** pysystemtrade's latest adjusted-price date"),
        ("  price", sample["price"], "the adjusted price that day", "a finite number", "must **equal**, within a tiny relative tolerance, pysystemtrade's latest daily adjusted price"),
        ("  optimal", round(sample["optimal"], 4), "the sizing", "a finite number", "finite only"),
        ("  lower, upper", f"{sample['lower']}, {sample['upper']}", "`buffer_band`", "finite, lower not above upper", "the same; written as the band"),
    ],
    columns=["field", f"value ({CODES[0]})", "written by", "AFTS3's `validate_targets`", "the hook"],
).set_index("field")
display(FIELDS)
RECORDS = ["strategy_config", "afts3_commit", "pysystemtrade_commit"]
print("top-level fields:", len(doc), "| of which records that the hook does not compare:", len(RECORDS))

# %% [markdown]
# **Read the table.** The first printed line below counts the top-level fields and the records among them. The **records** are `strategy_config` and the two commits: they say which config, which code and which pysystemtrade produced the file, so that when something looks wrong later you can find out *what* produced it. The hook keeps a copy of every file it accepts (an audit trail named after `created_utc`) and does not compare these three against anything. The fields it **does** compare are the ones that could make it trade on the wrong thing: the capital, the instrument set, each instrument's `price_date` **and** `price` (two files can agree on the date and differ in the price if the store was edited after AFTS3 read it, so the price is compared too), and `config_sha256`, which proves that the file was computed from the config the hook itself read the instruments from.
#
# The `-dirty` suffix on `afts3_commit` means that the AFTS3 checkout had an uncommitted or untracked file when the file was written, so the commit alone does not identify the code. The runbook asks for a clean tree for exactly this reason. In this notebook, run in your own working copy, it may well say `-dirty`.

# %% [markdown]
# ### 4. The band, by hand
#
# The next cell recomputes the band of the file from its ingredients: the optimal position, the average position that the sizing produced on the last day, and the buffer fraction. The average position is not in the file, so we take it from the engine's prepared inputs. Then `buffer_band` is applied by hand: half-width, unrounded edges, rounded edges.

# %%
inputs = prepare_inputs(config, repo)
fraction = config.position_management.buffer_fraction
rows = {}
for code in CODES:
    entry = doc["instruments"][code]
    average = float(inputs[code].average_position.loc[pd.Timestamp(entry["price_date"])])
    half = abs(average) * fraction
    rows[code] = {
        "optimal": entry["optimal"],
        "average position": average,
        "half-width": half,
        "lower, unrounded": entry["optimal"] - half,
        "upper, unrounded": entry["optimal"] + half,
        "lower (file)": entry["lower"],
        "upper (file)": entry["upper"],
    }
band_table = pd.DataFrame(rows).T
display(band_table)
by_hand_lower = (band_table["lower, unrounded"]).round()
by_hand_upper = (band_table["upper, unrounded"]).round()
print("rounded edges equal the file's:", bool((by_hand_lower == band_table["lower (file)"]).all() and (by_hand_upper == band_table["upper (file)"]).all()))
smallest = band_table["average position"].abs().idxmin()
print("smallest average position:", smallest, "| half-width:", round(band_table.loc[smallest, "half-width"], 3), "| band:", band_table.loc[smallest, "lower (file)"], "to", band_table.loc[smallest, "upper (file)"])
print("round(optimal) inside the band for every instrument:", bool(((band_table["optimal"].round() >= band_table["lower (file)"]) & (band_table["optimal"].round() <= band_table["upper (file)"])).all()))

# %% [markdown]
# **What is measured.** The rounded edges computed from the three ingredients equal the file's, so the file's band is the formula of the maths section and nothing else. The unrounded edges are the optimal position plus and minus the half-width; each integer edge lies within half a contract of its unrounded edge, so after rounding a band can be narrower or wider than twice the half-width. The optimal position itself usually sits inside the band, but need not: it is the *rounded* optimal position that is always between the integer edges.
#
# Now the instrument with the smallest average position (the printed line). Its half-width is a fraction of a contract, and its band is as narrow as the table shows. That is the minimum-capital point of 01.5, in the file.
#
# ### Exercise 1: the band at another capital
#
# The file above was sized on the config's placeholder capital. The paper account holds a different amount, and the hook passes **that** amount. Using the table above, the sizing formula of the maths section and the buffer fraction, work out by hand the band for two cases, each at its own capital:
#
# 1. `US10` at a capital of `1_800_000`: set `us10_band` to `[lower, upper]`.
# 2. `GAS_US` at a capital of `4_000_000`: set `gas_band` to `[lower, upper]`.
#
# The edges are the integers the file would hold. Do not call `latest_targets` to get them: do it from the printed numbers. The check below does call it.

# %%
us10_band = None  # TODO: [lower, upper] for US10 at a capital of 1_800_000
gas_band = None  # TODO: [lower, upper] for GAS_US at a capital of 4_000_000

# %%
# hidden reference by another route: the library, at those capitals
_check_cases = {"US10": 1_800_000, "GAS_US": 4_000_000}
_reference = {}
for _code, _capital in _check_cases.items():
    _t = latest_targets(config.with_updates(capital=_capital), repo).targets[_code]
    _reference[_code] = [_t.lower, _t.upper]
_checks.check_close(us10_band, _reference["US10"], "us10_band")
_checks.check_close(gas_band, _reference["GAS_US"], "gas_band")

# %% [markdown]
# ### 5. Before anything is written: the checks the hook makes
#
# The hook (`afts3_bridge.run_system_afts3.runSystemAFTS3`, in the fork) runs these steps in this order, and **writes nothing to pysystemtrade's position data until every one has passed**:
#
# 1. the **paper-account guard**;
# 2. the strategy capital and base currency (USD only), then the timeout, the freshness settings and the **stamp zone** (the first of its two checks, below);
# 3. the AFTS3 config's instrument list, and a refusal if pysystemtrade **still holds an optimal position (a band) for this strategy on an instrument that is no longer in that list**: the order generator trades every instrument it holds a band for, so an old band would stay live;
# 4. the command of section 3, with a timeout, into a temporary file; a non-zero exit stops it;
# 5. the **file checks** against pysystemtrade's own data: schema, exactly the strategy's instruments, finite numbers with $\text{lower} \le \text{upper}$, each `price_date` equal to the latest date of pysystemtrade's adjusted prices for that instrument, each `price` equal to the adjusted price of that day, the file's capital equal to the capital it passed, and `config_sha256` equal to the SHA-256 of the config file;
# 6. the **stamp zone** again, at each instrument's last stamp, and then the **freshness check** against the clock: each instrument's last finite adjusted-price *stamp* (as stored, not the business-day date) is compared with the stamp date the expected New York session should have; the cell after the file checks below writes the rule out;
# 7. a **copy of the file is kept** next to pysystemtrade's backtest files (the audit trail);
# 8. only then, one `bufferedOptimalPositions` (lower, upper, reference price, priced contract) per instrument is written.
#
# A failure at any step is logged as critical and raised; the log line says which instruments, if any, had been written before the failure. Because step 8 is last and the checks before it write nothing, "I could not check it" and "nothing was written to pysystemtrade's position data" mean the same thing (step 7 does write the audit copy: if a failure follows it, the copy is renamed `*_afts3_targets.partial.json`, so that neither the AFTS3 report nor `afts3 pst reconcile` treats it as the strategy's band: `reconcile` skips such files and names them). The hook also closes its own data connection at the end of every run, which is why its `max_executions` stays one.
#
# #### The guard, as an illustration
#
# pysystemtrade passes the account name to the broker connection and never checks what kind of account it is. The fork's guard asks the broker *session* which accounts it manages and refuses unless every one is a paper account. The rule that says what a paper account id looks like is a constant, `PAPER_ACCOUNT_PREFIXES`, which is **empty until the owner confirms the form the broker uses**; an empty rule refuses every id. The function below is a small illustration of that logic written for this notebook; the ids are **invented** and say nothing about the real form.

# %%
def guard_problem(configured, managed, prefixes):
    """Why trading must not go ahead, or None (an illustration of the fork's paper_guard)."""
    if not isinstance(prefixes, tuple) or not all(isinstance(p, str) and p for p in prefixes):
        return f"the rule is malformed: {prefixes!r} must be a tuple of non-empty strings"
    if not configured:
        return "no configured account"
    if not managed:
        return "the session reports no accounts"
    if configured not in managed:
        return "the configured account is not among the session's accounts"
    if not prefixes:
        return "the rule is unconfirmed (no prefixes): every id is refused"
    live = [a for a in managed if not any(a.startswith(p) for p in prefixes)]
    return f"not a paper account by the rule: {live}" if live else None


# invented ids: PAPER-... stands for "an id of the paper form", TRADE-... for any other
cases = {
    "rule empty (the shipped state)": ("PAPER-1", ["PAPER-1"], ()),
    "rule set, paper only": ("PAPER-1", ["PAPER-1"], ("PAPER",)),
    "rule set, one other id in the session": ("PAPER-1", ["PAPER-1", "TRADE-9"], ("PAPER",)),
    "rule written as a string by mistake": ("PAPER-1", ["PAPER-1"], "PAPER"),
}
display(pd.Series({name: guard_problem(*args) or "passes" for name, args in cases.items()}, name="guard says"))

# %% [markdown]
# **What is measured.** With an empty rule nothing passes, which is the shipped state until the owner has looked at the real Gateway; a session that manages **one** account that is not a paper account stops everything, even when the configured account is a paper one; and a rule written as a string instead of a tuple is refused as malformed (the real guard does this because `"PAPER"` would be read letter by letter and accept any id starting with one of those letters). 10.4 comes back to the guard and to why it is a refusal by default.
#
# #### The file checks, as an illustration
#
# The fork's file checks are in `afts3_bridge/targets.py`. The function below re-writes the checks that depend on pysystemtrade's data (the instrument set, the price date, the price, the capital and the config hash) so that we can run them on the fixture; the check of step 3 (a band outside the config) needs the records of a running system and is not re-written. The hook takes pysystemtrade's latest date and price with pysystemtrade's own resampler to business days; this notebook re-writes that for the fixture: the last finite adjusted price, with a weekend stamp counted for the Friday before it (the day rule of PST-004). The schema and number checks are `validate_targets`' job, which section 6 uses.

# %%
def latest_adjusted(store: Path, code: str) -> tuple:
    """(date, price) of the last finite adjusted price in a store, a weekend stamp counted for the Friday."""
    prices = pd.read_parquet(store / "futures_adjusted_prices" / f"{code}.parquet")["price"].astype(float)
    prices = prices[np.isfinite(prices.to_numpy())]
    last = prices.index[-1]
    return last - pd.Timedelta(days=max(last.weekday() - 4, 0)), float(prices.iloc[-1])


def hook_problems(doc: dict, strategy_instruments: list, latest: dict, capital: float, config_sha256: str) -> list:
    """Problems the hook would refuse the file for (an illustration of the checks of step 5)."""
    problems = []
    in_file = set(doc["instruments"])
    missing = sorted(set(strategy_instruments) - in_file)
    extra = sorted(in_file - set(strategy_instruments))
    if missing:
        problems.append(f"instruments missing from the file: {', '.join(missing)}")
    if extra:
        problems.append(f"instruments not in the strategy config: {', '.join(extra)}")
    for code in sorted(set(strategy_instruments) & in_file):
        entry = doc["instruments"][code]
        store_date, store_price = latest[code][0].date().isoformat(), latest[code][1]
        if entry["price_date"] != store_date:
            problems.append(f"{code}: price_date {entry['price_date']} is not the latest adjusted-price date {store_date}")
        if not math.isclose(entry["price"], store_price, rel_tol=1e-9, abs_tol=0.0):
            problems.append(f"{code}: price {entry['price']} is not the adjusted price {store_price} on that day")
    if doc["capital"] != float(capital):
        problems.append("the file's capital is not the strategy capital")
    if doc["config_sha256"] != config_sha256:
        problems.append("config_sha256 is not the SHA-256 of the AFTS3 config")
    return problems


CONFIG_BYTES = (REPO_ROOT / CONFIG_PATH).read_bytes()
CONFIG_SHA256 = hashlib.sha256(CONFIG_BYTES).hexdigest()
store_latest = {code: latest_adjusted(STORE, code) for code in CODES}
refusals = lambda d, capital=1_000_000, sha=CONFIG_SHA256: hook_problems(d, CODES, store_latest, capital, sha)
print("a fresh file against the store it was made from:", refusals(doc) or "no problem")
dropped = copy.deepcopy(doc)
dropped["instruments"].pop(CODES[-1])
print("a file that lacks an instrument:", refusals(dropped))
print("the right file with a different capital passed:", refusals(doc, capital=900_000))
repriced = copy.deepcopy(doc)
repriced["instruments"][CODES[0]]["price"] += 0.25
print("the same date, a price one tick away:", refusals(repriced))
print("a file made from another config:", refusals(doc, sha=hashlib.sha256(CONFIG_BYTES + b" ").hexdigest()))

# %% [markdown]
# #### The freshness check, as an illustration
#
# The checks above all compare the file with the store that AFTS3 itself read, so a store that is stale for **every** instrument passes them. The hook therefore adds a check against the clock (step 6 of the list; the fork's code is `expected_session_date`, `expected_stamp_date` and `check_price_stamps_fresh` in `afts3_bridge/targets.py`, and `last_price_stamp` in `run_system_afts3.py`; the function below is an illustration written for this book, not that code). Three settings of the strategy's entry in the private control config drive it: `price_date_timezone` (`"America/New_York"`), `price_date_cutoff` (`"17:00"`, quoted, because YAML reads an unquoted `17:00` as a number) and `max_price_age_business_days` (`0`).
#
# 1. The **expected session** is the last Monday-to-Friday day whose 17:00 New York cutoff has passed at the time `now`. There is no holiday calendar.
# 2. The **expected stamp date** is the calendar date, **on this machine's clock**, of that cutoff. pysystemtrade stamps the hourly bars of Interactive Brokers in the local time of the process that writes them (the stamp zone, below) and a daily bar at 23:00 of its session date, so on a machine 8 h or more ahead of New York (the owner's, in Singapore, is 12–13 h ahead; the table of offsets further down prints both) a session's afternoon bars carry the *next* local date.
# 3. Per instrument the hook takes the date of the last finite adjusted-price **stamp**, as stored, and counts the Monday-to-Friday days from it up to the expected stamp date with `numpy.busday_count`. It refuses when that count is above `max_price_age_business_days`; a later stamp passes. An accepted age above zero is logged as a warning, and so is every run while `max_price_age_business_days` is above zero.
#
# The stamps are the stored ones, not the business-day bins of `price_date`. On such a machine the bin of the last bar can be the day *after* the New York session, which is pysystemtrade's own binning; comparing a bin with the session date would let a store one session stale pass. The cell below runs the illustration on hand-written stamps (the fixture's own prices are daily stamps at midnight, not Interactive Brokers bars) with `now`, the zones and the cutoff given explicitly, so that the answer does not depend on when or where the notebook is run.

# %%
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


def illustration_expected_session(now: datetime, timezone: str = "America/New_York", cutoff: str = "17:00") -> date:
    """The last Monday-to-Friday day whose cutoff has passed at `now` (an illustration of the fork's rule)."""
    local = now.astimezone(ZoneInfo(timezone))
    hour, minute = (int(part) for part in cutoff.split(":"))
    if local.weekday() < 5 and local.time() >= time(hour, minute):
        return local.date()
    day = local.date() - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def illustration_freshness(last_stamps: dict, now: datetime, stamp_zone: str, timezone: str = "America/New_York", cutoff: str = "17:00", max_age: int = 0):
    """(expected session, expected stamp date, age per instrument in business days, refusals): an illustration."""
    session = illustration_expected_session(now, timezone, cutoff)
    hour, minute = (int(part) for part in cutoff.split(":"))
    expected = datetime.combine(session, time(hour, minute), tzinfo=ZoneInfo(timezone)).astimezone(ZoneInfo(stamp_zone)).date()
    ages = {code: int(np.busday_count(stamp.date(), expected)) for code, stamp in last_stamps.items()}
    refusals = [f"{code}: last stamp {last_stamps[code]} is {age} business day(s) before {expected}" for code, age in ages.items() if age > max_age]
    return session, expected, ages, refusals


def stamps(*values: str) -> dict:
    return dict(zip(CODES, (pd.Timestamp(v) for v in values)))


NYC, SGT = "America/New_York", "Asia/Singapore"
friday_evening = datetime(2022, 9, 9, 18, 0, tzinfo=ZoneInfo(NYC))
monday_morning = datetime(2022, 9, 12, 9, 0, tzinfo=ZoneInfo(NYC))
monday_evening = datetime(2022, 9, 12, 18, 0, tzinfo=ZoneInfo(NYC))
fresh_newyork = stamps("2022-09-09 23:00", "2022-09-09 23:00", "2022-09-09 23:00")
one_behind = stamps("2022-09-09 23:00", "2022-09-09 23:00", "2022-09-08 23:00")
afternoon_bars_sgt = stamps("2022-09-10 04:00", "2022-09-10 04:00", "2022-09-10 04:00")  # Friday's 16:00 New York bar, stamped in Singapore time
thursday_bars_sgt = stamps("2022-09-09 04:00", "2022-09-09 04:00", "2022-09-09 04:00")  # Thursday's 16:00 bar: a session behind
daily_only_sgt = stamps("2022-09-09 23:00", "2022-09-09 23:00", "2022-09-09 23:00")  # daily bars: 23:00 of the session date
checks_run = {
    "New York machine, Friday 18:00, stamps of Friday": (fresh_newyork, friday_evening, NYC, 0),
    "New York machine, Monday 09:00 (before the cutoff)": (fresh_newyork, monday_morning, NYC, 0),
    "New York machine, Monday 18:00, nothing updated": (fresh_newyork, monday_evening, NYC, 0),
    "the same, with max_price_age_business_days = 1": (fresh_newyork, monday_evening, NYC, 1),
    "New York machine, Friday 18:00, one instrument a day behind": (one_behind, friday_evening, NYC, 0),
    "Singapore machine, Friday 18:00 New York, Friday's bars": (afternoon_bars_sgt, friday_evening, SGT, 0),
    "Singapore machine, the same, Thursday's bars": (thursday_bars_sgt, friday_evening, SGT, 0),
    "Singapore machine, the same, daily bars only": (daily_only_sgt, friday_evening, SGT, 0),
}
rows = {}
for name, (last, when, zone, allowed) in checks_run.items():
    session, expected, ages, found = illustration_freshness(last, when, zone, max_age=allowed)
    rows[name] = {"session": str(session), "expected stamp date": str(expected), "ages": list(ages.values()), "hook says": "refuses" if found else ("passes with a warning" if any(ages.values()) and max(ages.values()) > 0 else "passes")}
display(pd.DataFrame(rows).T)
print("the refusal text of the second last row:", illustration_freshness(thursday_bars_sgt, friday_evening, SGT)[3][0])

# %% [markdown]
# **What is measured.** In the first two rows the stamps reach the expected stamp date and the check passes, and a run on Monday morning still expects Friday's session because Monday's cutoff has not passed. The third row is the case the earlier checks could not see: the store was not updated at all, so every instrument is a session stale and the hook refuses every one. The fourth row shows the override the runbook allows after a missed cycle, `max_price_age_business_days` of one: the store passes, but an accepted age above zero is logged as a warning. The fifth names the one instrument that is behind. The last three rows are for a machine in Singapore: Friday's afternoon bars, stamped Saturday morning by the machine's clock, reach the expected stamp date (a Saturday), the same store a session earlier does not, and a store with **only daily bars** does not either, because its 23:00 stamp of the session date is a day before the date the close carries on that clock. The last one is a refusal of a fresh store, in the loud direction; the runbook says the price update (it fetches hourly bars too) should keep it from arising.
#
# Where the limits fall depends on how far the machine's clock is ahead of New York. The cell below runs the same illustration for whole-hour offsets on that Friday (New York is then at UTC−4), with a fresh store (the 16:00 New York hourly bar, stamped in the machine's time, and the 23:00 daily bar) and a store of daily bars only.

# %%
def zone_ahead_of_new_york(hours: int) -> str:
    """A fixed-offset zone `hours` ahead of New York on 2022-09-09 (UTC-4); `Etc/GMT` names count the other way."""
    return f"Etc/GMT{4 - hours:+d}"


friday = date(2022, 9, 9)
by_offset = {}
for hours in range(15):
    zone = zone_ahead_of_new_york(hours)
    last_hourly = datetime.combine(friday, time(16, 0), tzinfo=ZoneInfo(NYC)).astimezone(ZoneInfo(zone)).replace(tzinfo=None)  # the 16:00 New York bar, stamped there
    daily = datetime.combine(friday, time(23, 0))  # a daily bar: 23:00 of the session date
    fresh_store = stamps(*[str(max(last_hourly, daily))] * len(CODES))
    daily_store = stamps(*[str(daily)] * len(CODES))
    _, expected, _, fresh_found = illustration_freshness(fresh_store, friday_evening, zone)
    by_offset[hours] = {
        "16:00 bar stamped": str(last_hourly),
        "expected stamp date": str(expected),
        "fresh store": "refuses" if fresh_found else "passes",
        "daily bars only": "refuses" if illustration_freshness(daily_store, friday_evening, zone)[3] else "passes",
    }
OFFSETS = pd.DataFrame(by_offset).T.rename_axis("hours ahead of New York")
display(OFFSETS)
print("hours ahead where the 17:00 close carries the next date:", OFFSETS.index[OFFSETS["expected stamp date"] > str(friday)].tolist())
print("hours ahead where the 16:00 bar carries the next date:", OFFSETS.index[OFFSETS["16:00 bar stamped"].str[:10] > str(friday)].tolist())
print("hours ahead where a fresh store is refused:", OFFSETS.index[OFFSETS["fresh store"] == "refuses"].tolist())
print("hours ahead where a daily-only store is refused:", OFFSETS.index[OFFSETS["daily bars only"] == "refuses"].tolist())
singapore_ahead = {day: (datetime.combine(day, time(12), tzinfo=ZoneInfo(SGT)).utcoffset() - datetime.combine(day, time(12), tzinfo=ZoneInfo(NYC)).utcoffset()) / timedelta(hours=1) for day in (friday, date(2022, 12, 9))}
print("Singapore, hours ahead of New York:", {str(day): ahead for day, ahead in singapore_ahead.items()})

# %% [markdown]
# **Read the offsets.** The 17:00 close carries the next date from 7 hours ahead, the 16:00 bar only from 8 (the printed lists; the table steps in whole hours, and a 16:00 bar falls before local midnight on any clock less than 8 hours ahead). So a store of daily bars only is refused on a machine 7 h or more ahead of New York, a machine 7 h to under 8 h ahead refuses even a fresh store, and from 8 h ahead the afternoon bars carry the next local date and a fresh store passes. The owner's Singapore machine is 12 h ahead in the New York summer and 13 h in its winter (the last line). Both refusals are loud: nothing is written, and a person reads the critical.
#
# **What it does not check.** The comparison is on dates only: a run during the session, or after a session cut short, can pass (the stamps already carry the date but the day is not finished), so the runbook updates prices and runs the cycle after the close. The check also does not replace reading the first cycles by eye.

# %% [markdown]
# #### One stamp zone, as an illustration
#
# Both checks above read stamps and dates in *a* zone, so they are only right if every pysystemtrade process of the cycle runs in the **same** one. pysystemtrade strips the zone from a stamp when it writes it, so the file cannot say which zone it was written in: if the price update ran on Singapore time and the hook ran in a scheduled job on UTC, the hook would date the same bar differently, and a store one session stale can pass the freshness check without a word. The fork therefore requires one more private-config key, `price_stamp_timezone` (an IANA zone name, the machine's own zone, no default). The guarded entry point checks it first, from the configuration alone, before any connection; the hook checks it before it runs AFTS3 and again at each instrument's last stamp. A check that compared only today's offsets would let through a zone that has the same offset today and different daylight-saving rules, so the fork compares the UTC offsets at the time now and at 00:00 UTC of every day from 400 days before to 400 days after it (spec 6.6 step 5, 6.7). The function below is an illustration of that rule, written for this book, not the bridge's code; the zones and `now` are given explicitly.

# %%
def illustration_zone_offsets(process_zone: str, configured_zone: str, now: datetime, days: int = 400) -> tuple:
    """(instants checked, instants where the two UTC offsets differ, the first of them): an illustration of the stamp-zone rule."""
    midnights = [datetime(now.year, now.month, now.day, tzinfo=ZoneInfo("UTC")) + timedelta(days=k) for k in range(-days, days + 1)]
    instants = [now] + midnights
    differ = [t for t in instants if t.astimezone(ZoneInfo(process_zone)).utcoffset() != t.astimezone(ZoneInfo(configured_zone)).utcoffset()]
    return len(instants), len(differ), (differ[0] if differ else None)


zone_now = datetime(2022, 12, 9, 12, 0, tzinfo=ZoneInfo("UTC"))
zone_cases = {
    "Singapore process, key Asia/Singapore": (SGT, SGT),
    "UTC process, key Asia/Singapore": ("UTC", SGT),
    "America/Panama process, key America/New_York": ("America/Panama", NYC),
}
zone_rows = {}
for name, (process_zone, configured_zone) in zone_cases.items():
    checked, differ, first = illustration_zone_offsets(process_zone, configured_zone, zone_now)
    same_today = zone_now.astimezone(ZoneInfo(process_zone)).utcoffset() == zone_now.astimezone(ZoneInfo(configured_zone)).utcoffset()
    zone_rows[name] = {"same offset today": same_today, "instants checked": checked, "instants that differ": differ, "first that differs": None if first is None else first.strftime("%Y-%m-%d %H:%M UTC"), "verdict": "passes" if differ == 0 else "refused"}
display(pd.DataFrame(zone_rows).T)
# independent facts: Panama has no daylight saving and New York has, so in December they agree and in New York's summer they do not
assert zone_rows["America/Panama process, key America/New_York"]["same offset today"] and zone_rows["America/Panama process, key America/New_York"]["verdict"] == "refused"
assert zone_rows["Singapore process, key Asia/Singapore"]["verdict"] == "passes" and zone_rows["UTC process, key Asia/Singapore"]["verdict"] == "refused"

# %% [markdown]
# **What is measured.** The same zone passes. UTC against Singapore is refused at once, at the time now, because the offsets differ all year. The last row is the case that motivates the 400-day window: Panama and New York have the same offset on this December day (the column), so a check of today's offset alone would pass, but the offsets differ on the instants in the New York summer, and the count printed shows how many of the instants checked. The refusal reads `Stamp-zone check refused: ...` and nothing starts. **What it does not catch:** a zone that differs from the key only for a few hours around a daylight-saving change, between the midnights checked (Singapore has no daylight saving, so for the owner's machine it does not arise). The runbook's rule is the practical one: in every shell of the cycle `echo "TZ=[${TZ-unset}]"` prints `TZ=[unset]` or the configured name (`TZ=[]`, a `TZ` set but empty, means UTC), a scheduled job gets `TZ=<name>` explicitly, and the key is never changed to make a refused process pass.

# %% [markdown]
# #### What a stale file looks like, and what stops it
#
# Two ordinary ways to get a stale file: the store moves on after the file was written (the price processes of steps one and two were run again), or one instrument's last row is missing (a holiday, a failed download, a last row whose price is NaN: NOTE-030 is what happens later in a costs-on backtest when it is not stopped). We make the second one: a store in which one instrument ends a day before the others, and run the same command on it.

# %%
behind = ROOT / "store_behind"
late_day = COMMON_END - pd.offsets.BDay(1)
write_store(CutRepository(local, COMMON_END), CODES[:-1], behind, currencies=["EUR"])
write_store(CutRepository(local, late_day), CODES[-1:], behind, currencies=[])
behind_file = ROOT / "behind.json"
status = run_positions_command(behind, 1_000_000, behind_file)
print("exit status:", status, "| file written:", behind_file.exists())

# %% [markdown]
# **What is measured.** The command exits with status two and **writes no file**, and the message (printed on the error stream above) names the instruments and their last dates. That is the first of two nets: AFTS3 itself refuses a store whose instruments do not end together. The second net is the hook's comparison with pysystemtrade's latest dates and prices, which also catches a store that was updated *after* the file. Both refuse; neither tries to guess.
#
# ### Exercise 2: why a stale file is refused
#
# Now a case where the store and the file disagree in different ways. `STORE_MIXED` is a pysystemtrade store in which the three instruments were updated to **different** days (a price process that did not run for some of them). A copy of the targets file, made on another occasion, is checked against it. Its prices and its config hash are set to be right, so only the dates can be at fault. Look at the **store**, not at the file, to find the latest adjusted-price date of each instrument, and apply the rule of the hook.
#
# 1. Set `refused` to the sorted list of the instrument codes the hook would refuse.
# 2. Set `days_off` to a list with, for each refused instrument in that order, the number of **weekdays** (Monday to Friday) from the earlier of the two dates up to, but not including, the later: the file's `price_date` and the store's latest date.

# %%
STORE_MIXED = ROOT / "store_mixed"
# each instrument's last day in the store, and the date in the file, are drawn (business days before the common last date), not typed: find them by running code
_rng = np.random.default_rng(16)
_store_lag, _file_lag = _rng.integers(0, 7, size=3), _rng.integers(0, 7, size=3)
for code, lag in zip(CODES, _store_lag):
    write_store(CutRepository(local, COMMON_END - pd.offsets.BDay(int(lag))), [code], STORE_MIXED, currencies=[])
stale_doc = copy.deepcopy(doc)
for code, lag in zip(CODES, _file_lag):
    stale_doc["instruments"][code]["price_date"] = (COMMON_END - pd.offsets.BDay(int(lag))).date().isoformat()
    stale_doc["instruments"][code]["price"] = latest_adjusted(STORE_MIXED, code)[1]
print("price_date in the file:", {code: entry["price_date"] for code, entry in stale_doc["instruments"].items()})

# %%
refused = None  # TODO: sorted list of the instrument codes the hook refuses
days_off = None  # TODO: weekdays between the two dates, one number per refused instrument, in that order

# %%
# hidden reference by another route: the repository's own last priced day on the mixed store, and numpy's weekday count
_mixed_repo = PstParquetRepository(STORE_MIXED, local=local)
_latest = {c: _mixed_repo.daily_prices(c)["adjusted"].dropna().index[-1] for c in CODES}
_refused = sorted(c for c in CODES if stale_doc["instruments"][c]["price_date"] != _latest[c].date().isoformat())
_off = []
for _c in _refused:
    _a, _b = sorted([np.datetime64(stale_doc["instruments"][_c]["price_date"]), np.datetime64(_latest[_c].date())])
    _off.append(int(np.busday_count(_a, _b)))
_checks.check_true(
    None if refused is None else list(refused) == _refused,
    "refused",
    "compare each instrument's date with the mixed store's own latest date, one by one",
)
_checks.check_close(days_off, _off, "days_off")

# %% [markdown]
# ### 6. Validating a hand-edited targets document
#
# First the other side: how a file comes to be. `write_targets` builds the document, validates it, and only then writes it, atomically (a temporary file in the same folder, renamed over the final name). An invalid document therefore leaves **no file**. The cell below writes one valid file and one with a band the wrong way round, and lists the folder.

# %%
good = TargetPositions(capital=doc["capital"], targets={c: InstrumentTarget(pd.Timestamp(e["price_date"]), e["price"], e["optimal"], e["lower"], e["upper"]) for c, e in doc["instruments"].items()})
bad = TargetPositions(capital=good.capital, targets={**good.targets, CODES[1]: InstrumentTarget(pd.Timestamp(doc["instruments"][CODES[1]]["price_date"]), 1.0, -12.0, -11.0, -13.0)})
atomic = ROOT / "atomic"
common = dict(strategy_config=CONFIG_PATH, config_sha256=CONFIG_SHA256, afts3_commit="example", pysystemtrade_commit=PINNED_COMMIT, created_utc=pd.Timestamp("2022-09-09 21:00", tz="UTC").to_pydatetime())
write_targets(atomic / "good.json", good, **common)
try:
    write_targets(atomic / "bad.json", bad, **common)
except ValueError as exc:
    print("write_targets refuses:", exc)
print("files in the folder:", sorted(p.name for p in atomic.iterdir()))
print("the file written carries the schema name:", read_targets(atomic / "good.json")["schema"] == TARGETS_SCHEMA)

# %% [markdown]
# **What is measured.** The bad document raises before anything is created, so the folder holds only the good file; this is why the hook can trust that a file which exists is a whole one. Now the same files seen from the other end, after someone has edited one by hand.
#
#
# Sooner or later someone opens a targets file in an editor, to see a number or to "fix" one. The file then goes through `read_targets` (JSON, and no `NaN` or infinity allowed) and `validate_targets` (the schema), which names the **first** field it does not like. The exercise gives you such a file, as text, with several edits. Run the validator, fix what it names, run it again, and so on, until it passes. Then ask whether passing means the file is right.

# %%
def received_text() -> str:
    """The targets file as someone sent it back after editing it by hand."""
    edited = copy.deepcopy(doc)
    edited["schema"] = "afts3.targets/2"
    edited["instruments"]["US10"]["lower"], edited["instruments"]["US10"]["upper"] = (
        edited["instruments"]["US10"]["upper"],
        edited["instruments"]["US10"]["lower"],
    )
    edited["instruments"]["GAS_US"]["price"] = str(edited["instruments"]["GAS_US"]["price"])
    edited["instruments"]["SP500_micro"]["optimal"] = -edited["instruments"]["SP500_micro"]["optimal"]
    return json.dumps(edited, indent=2)


RECEIVED = ROOT / "received.json"
RECEIVED.write_text(received_text())
received = read_targets(RECEIVED)
try:
    validate_targets(received)
    print("passes")
except ValueError as exc:
    print("first complaint:", exc)

# %% [markdown]
# **Your task.** Work on a copy (`copy.deepcopy(received)`), repair what the validator names, one complaint at a time, and run it again each time.
#
# 1. Set `n_complaints` to the number of complaints you had to repair before `validate_targets` returned without raising.
# 2. The repaired file passes. One field still does not belong in it. For that instrument, set `optimal_gap` to the number of contracts by which the optimal position, **rounded to whole contracts**, lies outside the band: the rounded optimal position minus the upper edge if it is above the band, the lower edge minus the rounded optimal position if it is below. (Compare the band with the optimal position the way the table of section 4 did.)

# %%
n_complaints = None  # TODO: how many complaints had to be repaired
optimal_gap = None  # TODO: contracts by which the rounded optimal position lies outside the band

# %%
# hidden reference by another route: replay the planted edits against the real file
_original = read_targets(TARGETS_FILE)
_rounds = int(received["schema"] != _original["schema"])
_rounds += int(received["instruments"]["US10"]["lower"] > received["instruments"]["US10"]["upper"])
_rounds += int(not isinstance(received["instruments"]["GAS_US"]["price"], (int, float)))
_entry = received["instruments"]["SP500_micro"]
_rounded = round(_entry["optimal"])
_gap = _rounded - _entry["upper"] if _rounded > _entry["upper"] else _entry["lower"] - _rounded
_checks.check_close(n_complaints, _rounds, "n_complaints")
_checks.check_close(optimal_gap, _gap, "optimal_gap")

# %% [markdown]
# **What the exercise shows.** A schema check finds a field that is the wrong *kind* (a text where a number should be, an edge the wrong way round, a name it does not know). It cannot find a field that is the right kind and the wrong *value*: a sign flipped on the optimal position is a perfectly good number. The hook adds the checks that depend on the world (the instrument set, the date, the price, the capital, the config hash), and still cannot know that an optimal position of the opposite sign does not belong with this band. What stops that is the rule of section 4 (the rounded optimal position is always between the integer edges of a file AFTS3 wrote) and, more than anything, *not editing the file by hand*: the hook copies the file it was given, the command writes it atomically, and the record fields name what produced it.
#
# ### 7. The config hash: a fingerprint the hook compares
#
# `config_sha256` is the SHA-256 of the config file's bytes, taken by the command from the file it was given. It is a fingerprint: any change to the file, even a space, gives a different 64-digit number. The hook takes the SHA-256 of the config file it read the instruments from (`afts3_root` and the config name in its own configuration) and requires the same number in the file. The next cell recomputes the hash, shows what a one-character change does, and runs the hook-side comparison on a file whose config differs.

# %%
print("recomputed equals the file's:", hashlib.sha256(CONFIG_BYTES).hexdigest() == doc["config_sha256"])
changed = CONFIG_BYTES.replace(b"idm: 1.48", b"idm: 1.49")
print("the edited copy differs from the config in bytes:", changed != CONFIG_BYTES)
print("a one-character change in the config gives the same hash:", hashlib.sha256(changed).hexdigest() == doc["config_sha256"])
print("the two hashes share this many leading hex digits:", len(os.path.commonprefix([hashlib.sha256(changed).hexdigest(), doc["config_sha256"]])))
print("hook-side comparison, file made from the edited config:", refusals(doc, sha=hashlib.sha256(changed).hexdigest()))

# %% [markdown]
# **What is measured.** The recomputed hash equals the one in the file, a changed config gives a different one, the number of leading digits the two share is the printed count (a fingerprint has no neighbours: a close config does not give a close hash), and the hook-side comparison refuses the file made from the edited config. What the comparison proves is narrow: the file was computed from the config whose instruments the hook read. It does not protect against a config that was changed *before* both sides read it, and it is not a hash of the prices. What ties the file to the market data is the pair `price_date` and `price` of section 5: the date says which day, and the price must equal pysystemtrade's adjusted price on that day, which is what catches a store that was edited after AFTS3 read it. It does not compare the optimal position or the band: those are AFTS3's answer, and the audit trail keeps them for the review.

# %% [markdown]
# ## The library way: the same numbers in one call
#
# `latest_targets(config, repo)` is the call under the command. It runs the engine's stages up to `compute_positions` on the repository, and returns for each instrument the last priced day, the adjusted price, the optimal position and the band (`buffer_band` at the last date, as `buffer_position` uses it). A strategy whose instruments do not all have a price on the latest common date fails with the instruments and dates named, as section 3 showed. `position_management.method: none` gives `lower = upper = optimal`, and `dynamic_optimisation` is refused (it needs the broker's actual positions as an input).
#
# We check three things against the stage functions of the engine, and plot the band over the last year of the data.

# %%
targets = latest_targets(config.with_updates(capital=doc["capital"]), repo)
universe = build_universe(config, inputs)
forecasts = compute_forecasts(config, inputs, universe)
positions = compute_positions(config, inputs, forecasts)
same_file = all(
    abs(getattr(targets.targets[c], k) - doc["instruments"][c][k]) == 0 for c in CODES for k in ("optimal", "lower", "upper", "price")
)
same_row = all(targets.targets[c].optimal == float(positions[c].loc[targets.targets[c].price_date]) for c in CODES)
edges = {c: buffer_band(positions[c], inputs[c].average_position, fraction) for c in CODES}
same_band = all(
    (targets.targets[c].lower, targets.targets[c].upper)
    == (float(edges[c][0].loc[targets.targets[c].price_date]), float(edges[c][1].loc[targets.targets[c].price_date]))
    for c in CODES
)
_checks.check_true(same_file, "the call equals the command's file", "the file is the call's output")
_checks.check_true(same_row, "the optimal position equals the last row of compute_positions", "the call runs the stages")
_checks.check_true(same_band, "the band equals buffer_band's last row", "the call applies buffer_band")
print("what this proves: the command, the call and the stage functions agree on this fixture;")
print("it does not prove the numbers are right, only that they are the same everywhere.")

code = "US10"
window = positions[code].loc[: targets.targets[code].price_date].iloc[-250:]
fig, ax = plt.subplots(figsize=(9, 3.8))
ax.fill_between(window.index, edges[code][0].reindex(window.index), edges[code][1].reindex(window.index), alpha=0.25, label="the band (lower to upper)")
ax.plot(window.index, window.to_numpy(), linewidth=1.0, label="optimal position")
ax.scatter([targets.targets[code].price_date], [targets.targets[code].optimal], color="black", zorder=3, label="the file's row")
ax.set_ylabel("contracts")
ax.set_title(f"{code}: the optimal position and its band, last year of the fixture")
ax.legend()
plt.tight_layout()
plt.show()

# %% [markdown]
# **What is measured.** The three checks pass, so the command, the call and the engine's own stages agree on the fixture. They agree because they are the same computation; the check proves the plumbing (the file carries the call's numbers, and the call is the last row of the stages), not that the strategy is right. The plot shows the thing the hook hands over: not a line to chase, but a **band that moves with the forecast** and is rounded to integers; the black dot is the one row of the file. The order generator trades only when the position is outside the band.

# %% [markdown]
# ## Experiment: what capital does to the file
#
# The capital in production is whatever pysystemtrade holds for the strategy, and a paper account usually starts large (the runbook's step on capital says to read the value before the systems step). Run the command's call at a range of capitals and look at what the file would say.

# %%
capitals = [100_000, 250_000, 600_000, 1_000_000, 2_500_000, 10_000_000]
rows = []
for capital in capitals:
    result = latest_targets(config.with_updates(capital=capital), repo)
    for code, t in result.targets.items():
        rows.append({"capital": capital, "instrument": code, "optimal": t.optimal, "lower": t.lower, "upper": t.upper, "band width": t.upper - t.lower})
sweep = pd.DataFrame(rows)
display(sweep.pivot(index="capital", columns="instrument", values=["optimal", "lower", "upper", "band width"]).round(2))
zero_width = sweep[sweep["band width"] == 0]
print("widest band in the table, in contracts:", float(sweep["band width"].max()))
print("capital and instrument where the band has no width:", list(zip(zero_width["capital"], zero_width["instrument"])))
ratio = sweep.groupby("instrument").apply(lambda g: (g["optimal"] / g["capital"]).round(9).nunique(), include_groups=False)
print("distinct values of optimal / capital per instrument (rounded to 9 places):", ratio.to_dict())

# %% [markdown]
# **What is measured.** The optimal position grows in proportion to capital (the last line prints how many different ratios of optimal position to capital each instrument has, to nine places: one means exactly proportional); the band is made of integers, so at the low capitals it has zero width at least once (the list above) and the widest band is the one printed. A band with no width means "hold exactly this number": at the smallest capitals the strategy asks for a handful of contracts, and a contract of the equity or bond future is a large amount of risk for that account. This table does not say which capital is right; it says that **the capital passed to the command is a decision with consequences**, and that the first number to look at in the report after a cycle is the size of the positions.

# %% [markdown]
# ## Pitfalls
#
# - **Running the processes out of order.** Each one reads what the previous one wrote. A systems run before the price update computes bands on yesterday's market. The hook's file checks do not refuse it, because AFTS3 and the hook read the same store and the file's dates agree with pysystemtrade's; what refuses it is the hook's freshness check against the clock (after the 17:00 New York cutoff, with the default of zero business days allowed), and the runbook's script, run earlier, with the session you type. Both compare dates only, so a run during the session, or a session cut short, passes. A refused hook run is not the end of the danger either: it writes no band, and the order generator would trade the previous session's, which is what the guarded entry point's band-age check refuses (10.4).
# - **Running two processes in two zones.** The stamps carry no zone, so a price update on one clock and a hook on another date the same bar differently. `price_stamp_timezone` and the checks against it exist for this; the book's own offsets above show how much a few hours of difference can change.
# - **Thinking "older" is the only stale.** The hook's rule is equality of dates. A file *newer* than the store is refused too.
# - **Counting calendar days when a weekend is in between.** The distance in the exercise is in weekdays; a Friday file checked on Monday is one weekday old, not three days.
# - **Trusting a record as a check.** `strategy_config`, `afts3_commit` and `pysystemtrade_commit` say what produced the file, and nothing compares them. `config_sha256` is compared, but it only proves which config the file came from, not that the config is right.
# - **Reading a valid file as a right one.** A schema, and the hook's comparisons with the store, accept a sign flipped on the optimal position. Do not edit targets files by hand, and read the numbers of the first cycles against the capital and the risk target.
# - **Forgetting the capital is an input.** The same strategy at a different capital is a different file, and at a small capital some bands have no width.
# - **Believing the guard because it exists.** It refuses every account until its rule is confirmed against the real broker session, and the notebook's ids are invented. 10.4 is about that.
# - **Reading any of it as advice.** This is a description of a machine, run here on public data cut at a past date. Paper trading comes before any money (09.3).

# %% [markdown]
# ## Recap
#
# - The **production loop** is a fixed chain of programs: prices, multiple and adjusted prices, capital, systems (the **hook**), orders, the **stack handler** and reports. Each reads what the one before wrote; only the stack handler sends orders to the broker.
# - Prices, capital and positions, including the bands the hook writes, are Parquet files; the machinery's state (order stacks, process control) is in MongoDB. AFTS3 reads the first and not the second.
# - The hook asks AFTS3 for targets with `afts3 pst positions`, which writes the **targets file** `afts3.targets/1`: records of what produced it, the capital, and for each instrument a `price_date`, the adjusted price, the optimal position and the **buffer band**.
# - The band is $\operatorname{round}(N^{*} \pm |\bar N| f)$; both $N^{*}$ and $\bar N$ are proportional to capital, so the band at another capital is a rescaling followed by rounding.
# - The hook writes nothing to pysystemtrade's position data until the **paper-account guard**, the capital, the **instrument set** (and the absence of a band for an instrument dropped from the config), each `price_date` and `price` (equal to pysystemtrade's latest), `config_sha256` and the **freshness check** (each instrument's last raw adjusted-price stamp against the expected stamp date from the clock, by the number of business days allowed) have passed, and keeps a copy of the file it used (renamed `.partial` if a failure follows). A file whose date differs in either direction is refused. The **stamp zone** is checked first (by the guarded entry point, for every process it starts, before any connection) and again by the hook, which requires the private-config key `price_stamp_timezone`.
# - `validate_targets` finds wrong kinds of field, not wrong values; the hook adds comparisons with the store and the config, and still cannot tell a flipped sign from a right one. `config_sha256` is a fingerprint of the config, not of the prices.
# - The guarded entry point checks, in order, the **stamp zone**, the paper-account guard and, for the order generator, the **band age** and the **position check**; the stack handler it starts repeats the guard while it runs.
# - Nothing here is advice, and nothing here talks to a broker.
#
# ## Glossary terms
#
# - **Audit trail**, **Buffer band**, **Hook (`run_systems`)**, **Order stack**, **Paper-account guard**, **Pin (pinned commit)**, **Production loop**, **Stack handler**, **Stamp zone**, **Strategy capital**, **Targets file** (new terms).
# - **Average position**, **Buffer (no-trade zone)**, **Optimal position**, **pysystemtrade store** (existing terms).
#
# ## Further reading
#
# - `docs/spec/spec-pysystemtrade-integration.md` sections 6.4 to 6.8 (target positions, the file, the hook, the guard, the daily cycle; where its step list is shorter than the hook's, the hook's module docstring is the source of truth) and `docs/runbooks/pst-daily-cycle.md` (every command, its prompt, how to check it and how it fails).
# - `src/afts3/integrations/pysystemtrade/targets_file.py` and `src/afts3/backtest/targets.py` for the file and the call; in the fork, `afts3_bridge/run_system_afts3.py` and `afts3_bridge/targets.py` for the hook.
# - Previous: [10.2](10_2_two_systems_one_strategy.ipynb), *Two systems, one strategy; how to read the parity log*.
# - Next: [10.4](10_4_paper_trading_safely.ipynb), *Paper trading safely*.
