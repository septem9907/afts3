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
# # 10.4 Paper trading safely; the guard, the daily reconciliation, the failure modes and what a short history means
#
# ## Where this comes from
#
# Notebook 10.3 followed one day through the production loop: pysystemtrade updates its prices, a **hook** asks AFTS3 for the day's **targets file** (an optimal position and a no-trade band for each instrument), and pysystemtrade turns the bands into orders on an Interactive Brokers **paper account**. This last notebook of the book is about what keeps that loop from hurting you, and what it cannot tell you. It covers four things:
#
# 1. **The paper-account guard**: a check that refuses to write positions, or to start a process that writes price stamps or creates or sends orders, unless the broker session is on paper accounts only (and that the stack handler repeats while it runs), and that refuses *every* account until the owner has confirmed how the broker marks a paper account.
# 2. **Reconciliation**: putting the bands AFTS3 sent next to the positions pysystemtrade recorded, every day, and labelling each pair `inside`, `break` or `pending`; an instrument with no recorded position counts as a position of 0, as it does for pysystemtrade, and is marked as unrecorded.
# 3. **Failure modes**: some that the runbook and the code refuse (stale prices, a store with missing prices, a wrong strategy name, bands left over from an earlier session) and some that they do **not** refuse; the notebook says which is which.
# 4. **A short history**: the broker gives one to two years of prices for a contract, not decades. What that does to the slowest trend rule and to the ten-year volatility average, computed on AFTS3's own data.
#
# There is no AFTS chapter and no original file behind it: the integration is new in `afts3`. The runbook is `docs/runbooks/pst-daily-cycle.md` and the design is sections 6.7 and 6.8 of `docs/spec/spec-pysystemtrade-integration.md`. The notebook builds everything in a temporary folder from AFTS3's own files and from **synthetic** strategy positions planted for the exercises. It does not import pysystemtrade, and it does not talk to Interactive Brokers, to MongoDB or to the sibling checkout. The bridge code that runs inside pysystemtrade (`afts3_bridge`) lives in pysystemtrade's own environment (pandas 2) and cannot be imported here: where the notebook shows one of its rules as a small function, the function is **an illustration written for this book from the bridge's source and the runbook**, and says so.
#
# | | |
# |---|---|
# | AFTS chapter | none (chapter 8 gives the buffer band the files carry; chapters 3 and 7 give the volatility and the slow trend rule of the last section) |
# | Original file | none; the integration is new in `afts3` |
# | `afts3` modules | `afts3.integrations.pysystemtrade.reconcile` (`strategy_positions`, `reconcile`, `store_strategies`), `afts3.integrations.pysystemtrade.targets_file` (`write_targets`, `read_targets`), `afts3.integrations.pysystemtrade.store` (`write_store`), `afts3.integrations.pysystemtrade.repository` (`PstParquetRepository`), `afts3.backtest.targets` (`latest_targets`), `afts3.risk.volatility` (`blended_vol`), `afts3.forecasts.rules.trend` (`ewmac`), `afts3.cli` (`afts3 pst reconcile`) |
# | Recipe ids | none |
# | Bug-log and parity entries | [NOTE-030](../docs/bug-log.md) (a NaN final volatility with costs on), [PST-004](../docs/parity-log.md) (the business-day rule for days read from a store); spec concerns C1 (short history), C4 (recognising a paper account) and C9 (orders reach the broker even on paper) |
#
# **Nothing here is advice.** The numbers describe how a piece of software behaves on a few instruments' public files. They do not say that any strategy works, and nothing here is a recommendation to trade.

# %% [markdown]
# ## Why this matters
#
# 1. **A paper account is only paper while you are logged in to it.** The same software, with the same configuration, sends real orders if the Gateway session belongs to a live account. The guard exists because the program cannot see the difference unless it is told how to look.
# 2. **A wrong position becomes an order, even on paper.** The first cycles are run by hand and watched. Between those cycles the only things standing between a bad number and an order are a set of checks and a daily comparison. You need to know what each one catches *and what it does not*.
# 3. **A report that counts only "breaks" can say everything is fine.** The reconciliation has three statuses, and a count of the rows where nothing was recorded. If you read the headline count of one of them, you miss the others. The exercises ask you to find what the headline hides.
# 4. **Paper results are short.** A year or two of prices is too little for a slow rule to have settled and for the ten-year volatility average to mean ten years. The backtests of the earlier parts used decades; a paper account cannot be compared with them.

# %% [markdown]
# ## Learning objectives
#
# - Say what the **paper-account guard** checks, in which order, and why it refuses every account until the paper-account rule is confirmed; write the rule as a pure function on example ids.
# - Say which checks the fork's guarded entry point runs before a process, and in which order (stamp zone, paper-account guard, band age, position check); say what the stack handler's repeated guard does on a refusal, and what stays working at the broker.
# - Read a **reconciliation** table: the three statuses, why no record means a position of 0, the `recorded` column, the time rule behind `break` and `pending`, and the distance outside the band; find the rows a headline count hides.
# - Explain why declaring the wrong **time zone** for pysystemtrade's time stamps changes statuses.
# - Sort the failure modes into those the code **refuses** (nothing written) and those it cannot see.
# - Measure what a one-year or two-year history does to the **long-run volatility** average and to the slowest trend rule, and say why paper results do not compare with a long backtest.
#
# ## Prerequisites
#
# - 09.3 (paper trading, operations and the stale-data check), 10.1 (the data model, PST-004), 10.3 (the production loop and the targets file), 03.5 and 06.3 (the buffer band), 01.4 (blended volatility), 09.2 (the standard error of a Sharpe ratio).

# %% [markdown]
# ## Intuition first
#
# ### Two notebooks that must agree
#
# Think of a shop that keeps two notebooks. In the first, the owner writes the **plan**: "for each product, hold between this many and that many units". In the second, the stock clerk writes what is **on the shelf**. Every evening someone compares the two. For each product there are three possible findings:
#
# - **inside**: the shelf count is within the planned range. Nothing to do.
# - **break**: the shelf count is outside the range, *and, for the newest plan, the clerk has written something since the plan was made* (for an older plan an outside count is always a break: its day is over). Someone looked and the shelf is still wrong: find out why.
# - **pending**: the shelf count is outside the range, but the clerk has written nothing since the plan. An order is expected and has probably not been filled yet. Normal in the evening, a problem the next morning.
#
# And a product the clerk has **no entry** for at all? The clerk writes only when stock arrives or leaves, so no entry means none on the shelf: a count of zero, compared with the range like any other count. If the plan asks for some stock on the shelf, an empty shelf is outside the range (pending or a break); if the range includes zero, an empty shelf is inside. The evening report still marks such products, because a product with no entry at all can also mean the clerk writes it under another name.
#
# Notice that "outside the range" appears in two of the three. A report that counts only the word *break* counts only part of what is wrong.
#
# ### A door that stays locked until someone has looked at the label
#
# The paper-account guard works like a door that stays locked until the owner has looked at a label. The rule that says what a paper-account id looks like is an empty list when the software is shipped, and with an empty list every account is refused. Only the owner, after logging the Gateway in to the paper account and reading the form of the id with their own eyes, writes the form down. Why not ship a guess? Because a guess ("paper account ids start with such-and-such letters") has not been checked against this broker session, and a wrong belief means a live account is treated as paper. A refusal costs one evening; the other mistake costs real orders.
#
# ### A short history
#
# A trend rule that averages prices over a long window needs the window to have been *lived through*. A ten-year average needs ten years. The data a broker hands you in one go covers a year or two. The software still produces a number from the second day, because it averages whatever it has, but the number means something else: an average over a short window. The last section measures how different it is.

# %% [markdown]
# ### Set-up
#
# The imports, the paths, and the helpers used later. `afts3_run` runs an `afts3` command **inside this notebook** through the function the program itself calls (`afts3.cli.main`) and returns the exit code and what it printed.

# %%
import contextlib
import hashlib
import io
import json
import math
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import display

import afts3
from afts3.backtest.targets import latest_targets
from afts3.cli import main as afts3_main
from afts3.config.models import load_config
from afts3.constants import BUSINESS_DAYS_IN_YEAR
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.trend import ewmac
from afts3.forecasts.scaling import EWMAC_SCALARS, cap
from afts3.integrations.pysystemtrade import PINNED_COMMIT
from afts3.integrations.pysystemtrade.formats import STRATEGY_POSITIONS
from afts3.integrations.pysystemtrade.reconcile import reconcile, store_strategies, strategy_positions
from afts3.integrations.pysystemtrade.repository import PstParquetRepository
from afts3.integrations.pysystemtrade.store import write_store
from afts3.integrations.pysystemtrade.targets_file import read_targets, write_targets
from afts3.risk.volatility import blended_vol

REPO_ROOT = Path(afts3.__file__).resolve().parents[2]
CONFIG_PATH = REPO_ROOT / "examples" / "configs" / "pst_paper_trend_carry.yaml"
CONFIG = load_config(CONFIG_PATH)
CODES = list(CONFIG.instruments)
TMP = tempfile.TemporaryDirectory()  # deleted in the last cell
WORK = Path(TMP.name)
repo = ParquetRepository()
NY = ZoneInfo("America/New_York")  # the zone we declare for the planted time stamps
UTC_ZONE = ZoneInfo("UTC")


def afts3_run(*args: object) -> tuple[int, str, str]:
    """Run `afts3 <args>` in this process; return (exit code, what it printed, what it printed as errors)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = afts3_main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


def tidy(text: str) -> str:
    """Hide the temporary folder's name in a printed message."""
    return text.strip().replace(str(WORK), "<tmp>")


# %% [markdown]
# ## The maths, explained
#
# ### The band test
#
# For one instrument and one targets file, AFTS3 sends a **lower** edge $L$ and an **upper** edge $U$ (in contracts, with $L \le U$). pysystemtrade's position is $p$: the position it recorded, or $p = 0$ when it has recorded none, which is how pysystemtrade itself reads an instrument without a record (and its order generator trades from that 0). The test is exact, with no tolerance:
#
# $$\text{inside}\iff L \le p \le U, \qquad g = \max(L - p,\; p - U,\; 0)$$
#
# - $L$, $U$: the band's edges: the no-trade zone around the optimal position (03.5);
# - $p$: the position pysystemtrade recorded, in whole contracts, or 0 with no record;
# - $g$: the **gap**, how many contracts $p$ is outside the band: zero when inside, the distance to the nearer edge otherwise.
#
# What it means for a trader: a position exactly on an edge is inside. You do not trade to the optimal position, only to the band's edge, so a position at the edge is where a correct system stops.
#
# ### Which position, and when: the time rule
#
# A position is recorded with a time stamp, and it is stamped only when a fill *changes* it. A day without a trade leaves no stamp on that day. A targets file carries the instant it was made, $c$ (`created_utc`, in UTC). For a file that is **not** the newest, the position compared with its band is the last one stamped before the *next* file's instant. For the **newest** file it is the latest position, whatever its stamp. If there is no such position, the position is 0 and has no stamp, which counts as "not after $c$". A row outside its band is then split by one question: **is the stamp of the compared position after $c$?**
#
# $$\text{outside and } s > c \Rightarrow \text{break}, \qquad \text{outside, newest file and } s \le c \Rightarrow \text{pending}, \qquad \text{outside, older file} \Rightarrow \text{break}$$
#
# - $s$: the time stamp of the position that was compared;
# - $c$: the instant of the targets file, converted to the clock of the stamps.
#
# That conversion is the catch. pysystemtrade stamps positions with the **local, naive** time of the machine that ran it (no zone is stored). The file's instant is in UTC. To compare them, `reconcile` converts $c$ to the zone you declare (`tz`); by default, the zone of the machine you run `reconcile` on. A wrong zone moves $c$ by hours, and every status that depends on "is this stamp after $c$?" can change. Older files are affected too, because *their* window ends at the next file's instant.
#
# ### Two ingredients that need a long history
#
# The blended volatility of 01.4 is $\sigma_t = 0.3\,\bar\sigma_t + 0.7\,\sigma^{fast}_t$, where $\sigma^{fast}_t$ is an exponentially weighted standard deviation of daily returns and $\bar\sigma_t$ is the mean of the last 2560 values of $\sigma^{fast}$ (ten years of 256 business days). With fewer than 2560 values the mean is taken over **the values there are**: the code allows a window with a single value (`min_periods=1`). So the weight 0.3 is always spent, but on a window as long as the history.
#
# The slowest rule of the paper strategy is EWMAC with fast span 64 and slow span 256 (03.4): the difference of two exponentially weighted averages of the price, divided by the daily price volatility and multiplied by the scalar. Its slow average needs about a year of prices to settle; the code starts it from the second price (`min_periods=2`).
#
# How noisy a Sharpe ratio estimated on $Y$ years is (09.2):
#
# $$\text{SE}(\widehat{\text{SR}}) \approx \sqrt{\frac{1+\widehat{\text{SR}}^{\,2}/2}{Y}}$$
#
# - $\widehat{\text{SR}}$: the estimated yearly Sharpe ratio; $Y$: the number of years of data. The error shrinks with the square root of the length, so a short sample is far noisier than the decades of the book's backtests.

# %% [markdown]
# ## Build it yourself: the guard, the reconciliation, the failures
#
# ### 1. The paper-account guard, as a pure function (an illustration)
#
# What the bridge does, from its source (`afts3_bridge/paper_guard.py`) and the runbook: it asks the **Gateway session itself** which accounts it manages, and refuses unless every one of them is a paper account and the account named in pysystemtrade's private config is among them. The rule that says "paper" is a constant, `PAPER_ACCOUNT_PREFIXES`, **an empty tuple until the owner confirms the id form** (the runbook's section on confirming the rule). The runbook runs the guard by hand first and the hook runs it again as its first step. Four processes are started through the fork's guarded entry point, `python -m afts3_bridge.run_guarded <process>`: the price update (`update_historical_prices`, which writes the price stamps), the two order-generating processes (`update_strategy_orders` and `run_strategy_order_generator`) and the stack handler (`run_stack_handler`). For each it runs its checks **in this order** and starts the process only if all of them pass: first the **stamp zone** (the private config's required `price_stamp_timezone` must match the zone this process runs in, 10.3; read from the config alone, before any connection), then the paper-account guard (on a data connection of its own, closed afterwards, which releases the broker client number), then, for the two order-generating processes only, the **band age** (the illustration in 5b) and, after it, the **position check** (the text after 5b). It then runs the process in the *same* Python process, so the process reads the same private configuration as the checks did. A refusal prints `FAIL: ...`, exits with status one and starts nothing; the runbook's step 3 pass line reads `PASS: the local time zone matches price_stamp_timezone <your zone> and the Gateway session is on paper accounts only; starting update_historical_prices`. Because the price update is guarded too, it **refuses until the owner has confirmed the paper-account rule**, exactly as every order process does: no cycle runs before that.
#
# **The stack handler repeats the guard.** It runs all day and sends and cancels orders, so a check at its start is not enough. The entry point starts the fork's own handler (`afts3_bridge.guarded_stack_handler`): pysystemtrade's handler with one more method first, the guard, on the handler's own connection. It starts only when the process-control status is Go; it runs the guard before any other method, then every N minutes while the process is not paused (N is set in the private control config, 0 to 60), and again right before the end-of-process clean-up, which cancels broker orders. On a refusal (an error in the guard counts as one) every method of the handler refuses for the rest of the process, the clean-up included; the guard sets the status to STOP, so the process ends at once and pysystemtrade will not restart it while STOP is set; the refusal is logged as critical and the run exits non-zero. **Orders already working at IB stay working**: after a refusal the handler no longer touches the account. The runbook's "After a guard refusal" gives the resume, in order: read the reason (on `not a paper account`, log the Gateway out first); check that the handler has ended; look at the orders still working in the Gateway and cancel there any not wanted; compare the order stacks with the Gateway; fix the cause and get a passing first check (step 1); only then set the status back to Go and start again through the entry point. **What it still leaves open:** the guard runs between methods, not inside one, so a session change is seen up to N minutes plus the longest method later; it does not run while the owner has the process paused, until the clean-up; and it reads the account list the connection holds, whether a Gateway restart or re-login is seen is unmeasured (the runbook's checklist item 16), so the runbook still repeats its first check after any restart. pysystemtrade's interactive order tool (`interactive_order_stack`) is not guarded either: some of its menus create orders or send them to the broker, and its end-of-day menu (42) cancels broker orders through its own connection, so the runbook uses only its view menu and its two menus that delete orders from the stack (40 and 41), never 42; an order to cancel is cancelled in the Gateway. The reasons, in the order the bridge tests them: the rule is malformed; no `broker_account` is configured; the session reports no accounts; the configured account is not among the session's; the rule is empty (unconfirmed); an account does not match the rule.
#
# The function below re-implements that order **for illustration only**. It is not the bridge's code and it is not imported from it. The ids are invented (`sim-1001`, `live-9001`): they do not have the form of any broker's ids, and the rule `("sim-",)` is a made-up example. **The real rule is unconfirmed**: the expected form is to be confirmed by the owner with the Gateway logged in to the paper account, and until then the real guard refuses every account.

# %%
def illustration_paper_guard(configured, managed, prefixes) -> str | None:
    """Why trading must not go ahead, or None. An illustration of the bridge's rule order, on made-up ids."""
    if not (isinstance(prefixes, tuple) and all(isinstance(p, str) and p for p in prefixes)):
        return "the rule is malformed: it must be a tuple of non-empty strings"
    if not configured:
        return "no account is configured"
    if len(managed) == 0:
        return "the session reports no accounts"
    if configured not in managed:
        return "the configured account is not among the session's accounts"
    if len(prefixes) == 0:
        return "the rule is unconfirmed: every account is refused"
    not_paper = [a for a in managed if not any(a.startswith(p) for p in prefixes)]
    if not_paper:
        return f"{len(not_paper)} account(s) of the session are not paper by the rule"
    return None


cases = {
    "paper session, rule confirmed": ("sim-1001", ["sim-1001"], ("sim-",)),
    "the same session, rule still empty": ("sim-1001", ["sim-1001"], ()),
    "a live account in the session": ("live-9001", ["live-9001"], ("sim-",)),
    "paper account configured, live one also managed": ("sim-1001", ["sim-1001", "live-9001"], ("sim-",)),
    "rule written as a string, not a tuple": ("sim-1001", ["sim-1001"], "sim-"),
}
guard_table = pd.DataFrame(
    {name: {"refused because": illustration_paper_guard(*args) or "(passes)"} for name, args in cases.items()}
).T
display(guard_table)

# %% [markdown]
# **Read the table.** Only the first row passes, and only because the invented rule is in place. The second row is the shipped state of the real guard: the same session, with an empty rule, is refused. The fourth row matters: the guard looks at **every** account the session manages, not only the one you configured, because a Gateway session that manages a live account next to a paper one is not a paper session. The last row is a trap the runbook names: a rule written as a string instead of a one-element tuple.
#
# Why is the string a trap? Python walks a string **letter by letter**. The next cell shows what a careless version of the rule would accept.

# %%
def careless(account: str, rule) -> bool:
    """A deliberately careless rule check: does the id start with any element of `rule`?"""
    return any(account.startswith(p) for p in rule)


for account in ("sunny-1", "live-9001", "imitation-7"):
    print(f"{account:12s} rule as the string 'sim-': {careless(account, 'sim-')!s:5s}  rule as the tuple ('sim-',): {careless(account, ('sim-',))}")

# %% [markdown]
# **What is measured.** Written as a string, the rule accepts an id that merely *starts with one of its letters*, whatever the account is. That is why the bridge refuses a malformed rule outright instead of trying to read it, and why the runbook says to write the constant with a trailing comma. The real constant's form is for the owner to confirm with the Gateway; this notebook never states it as known.

# %% [markdown]
# ### Exercise 1: what the first idea misses
#
# A newcomer's first version of the guard is the check below: "the configured account starts with a paper prefix". Eight planted Gateway sessions follow, with the made-up rule `("sim-",)`.
#
# 1. Set `fooled` to the sorted list of session numbers that this first version **accepts and the guard of this section refuses**.
# 2. Set `n_accepted` to how many of the eight sessions the guard accepts.

# %%
def first_idea(configured, managed, prefixes) -> bool:
    """The newcomer's guard: does the configured account start with a paper prefix?"""
    return bool(configured) and any(configured.startswith(p) for p in prefixes)


RULE = ("sim-",)
SESSIONS = [
    ("sim-1001", ["sim-1001"]),
    ("sim-1002", ["sim-1002", "live-9001"]),
    ("live-9002", ["live-9002"]),
    ("sim-1003", []),
    ("sim-1004", ["sim-2000"]),
    (None, ["sim-1005"]),
    ("sim-1006", ["sim-1006", "sim-1007"]),
    ("SIM-1008", ["SIM-1008"]),
]
display(
    pd.DataFrame(
        {"configured": [s[0] for s in SESSIONS], "managed by the session": [", ".join(s[1]) or "(none)" for s in SESSIONS]}
    ).rename_axis("session")
)

# %%
fooled = None  # TODO: sorted list of session numbers accepted by first_idea but refused by the guard
n_accepted = None  # TODO: how many sessions the guard accepts

# %%
# hidden reference by another route: the conditions written out as set logic, not the function above
_accepts = []
for _configured, _managed in SESSIONS:
    _ok = bool(_configured) and _configured in _managed and len(_managed) > 0 and all(a.startswith("sim-") for a in _managed)
    _accepts.append(_ok)
_first = [first_idea(c, m, RULE) for c, m in SESSIONS]
_fooled = [i for i in range(len(SESSIONS)) if _first[i] and not _accepts[i]]
_checks.check_true(
    None if fooled is None else sorted(fooled) == _fooled,
    "fooled",
    "apply every test of the guard to each session, then compare with the one test of the first idea",
)
_checks.check_close(n_accepted, sum(_accepts), "n_accepted")

# %% [markdown]
# ### 2. The fixtures: three days of real targets, from AFTS3's own data
#
# To reconcile we need targets files and recorded positions. The **targets** are real: we write AFTS3's data in pysystemtrade's store layout (`write_store`, 10.1), read it back through `PstParquetRepository` and ask `latest_targets` for the strategy's bands, on three consecutive business days. The strategy is the paper strategy's configuration, `examples/configs/pst_paper_trend_carry.yaml`.
#
# One practical point first. `latest_targets` refuses a store whose instruments end on different days (we meet this refusal again below). AFTS3's three paper instruments do not end on the same day, so each store below is cut to a common last date.

# %%
last_dates = {c: repo.daily_prices(c).index[-1].date() for c in CODES}
print("last daily price date in AFTS3's files:", last_dates)
print("the common last date used below:", min(last_dates.values()))


class UpTo:
    """AFTS3's repository with every table cut at `end` (and optionally started at `start`), for `write_store`."""

    def __init__(self, base, end, start=None):
        self.base, self.end, self.start = base, pd.Timestamp(end), None if start is None else pd.Timestamp(start)

    def _cut(self, table):
        table = table.loc[: self.end]
        return table if self.start is None else table.loc[self.start :]

    def daily_prices(self, code):
        return self._cut(self.base.daily_prices(code))

    def carry(self, code):
        return self._cut(self.base.carry(code))

    def fx_rate(self, currency):
        return self._cut(self.base.fx_rate(currency))

    def catalogue(self):
        return self.base.catalogue()


def store_up_to(end, name, start=None) -> Path:
    """Write the paper instruments' store (data up to `end`) under WORK/name and return its folder."""
    folder = WORK / name
    write_store(UpTo(repo, end, start), CODES, folder)
    return folder


DAYS = ["2022-09-07", "2022-09-08", "2022-09-09"]
CONFIG_SHA = hashlib.sha256(CONFIG_PATH.read_bytes()).hexdigest()
bands = {}
targets_dir = WORK / "targets"
for day in DAYS:
    found = latest_targets(CONFIG, PstParquetRepository(store_up_to(day, f"store_{day}")))
    created = datetime.fromisoformat(f"{day}T21:05:00+00:00")  # the evening in New York, after the US close
    write_targets(
        targets_dir / f"{created:%Y%m%d_%H%M%S}_afts3_targets.json",
        found,
        strategy_config="examples/configs/pst_paper_trend_carry.yaml",
        config_sha256=CONFIG_SHA,
        afts3_commit="example-not-a-commit",
        pysystemtrade_commit=PINNED_COMMIT,
        created_utc=created,
    )
    bands[day] = {c: (t.lower, t.upper, t.optimal) for c, t in found.targets.items()}
band_table = pd.DataFrame(
    {(day, edge): {c: bands[day][c][k] for c in CODES} for day in DAYS for k, edge in enumerate(("lower", "upper", "optimal"))}
)
display(band_table.round(2))
files = sorted(targets_dir.glob("*.json"))
print("targets files:", [p.name for p in files])
print("their instants (UTC) and the same instants on the New York clock:")
for p in files:
    stamp = read_targets(p)["created_utc"]
    instant = pd.Timestamp(stamp.replace("Z", "")).tz_localize("UTC")
    print("  ", stamp, "=", instant.tz_convert(NY).strftime("%Y-%m-%d %H:%M"), "in New York")

# %% [markdown]
# **Read the table.** One row per instrument, three column groups, one for each day's file. Each file has the band's two edges and the optimal position (in contracts; the edges are whole contracts, the optimal is not); the band moves a little from day to day. The `created_utc` of each file, printed under the table, is the instant `reconcile` compares positions against.
#
# The **positions** are not real: nothing has been traded. We plant them, in pysystemtrade's shape. pysystemtrade's `parquetStrategyPositionData` keeps one file per strategy and instrument, named by the identifier `"<strategy> <instrument>"` (one space), with one integer column `position` and an unnamed time index of the stamps of the fills. `strategy_positions` reads exactly that shape, and `store_strategies` lists what a store holds. The helper below writes it.

# %%
STRATEGY = "afts3_trend_carry"


def write_positions(store: Path, strategy: str, history: dict) -> Path:
    """Write pysystemtrade-shaped position files: `{strategy} {code}.parquet`, int64 `position`, unnamed naive index."""
    folder = store / STRATEGY_POSITIONS
    folder.mkdir(parents=True, exist_ok=True)
    for code, entries in history.items():
        frame = pd.DataFrame({"position": [p for _, p in entries]}, index=pd.DatetimeIndex([t for t, _ in entries]))
        frame["position"] = frame["position"].astype("int64")
        frame.index.name = None
        frame.to_parquet(folder / f"{strategy} {code}.parquet")
    return folder


def local(day: str, clock: str) -> pd.Timestamp:
    """A naive stamp in the machine's local time (here: New York), as pysystemtrade writes it."""
    return pd.Timestamp(f"{day} {clock}")


# Planted positions, set 1. Each entry is (stamp, position after the fill).
SET1 = {
    "SP500_micro": [(local("2022-09-07", "17:30"), -9), (local("2022-09-08", "17:30"), -9), (local("2022-09-09", "17:20"), -5)],
    "US10": [(local("2022-09-07", "17:30"), -10), (local("2022-09-08", "17:30"), -10)],
    "GAS_US": [(local("2022-09-08", "17:30"), -2), (local("2022-09-09", "17:25"), 0)],
}
store1 = WORK / "store_set1"
write_positions(store1, STRATEGY, SET1)
print("strategies in the store:", store_strategies(store1))
raw = strategy_positions(store1, STRATEGY, CODES)
for code, series in raw.items():
    print(f"{code}: {len(series)} recorded positions, dtype {series.dtype}, last stamp {series.index[-1]}")

# %% [markdown]
# **Read the output.** `strategy_positions` returns each instrument's positions as a float series on naive stamps; the files hold integers and `reconcile` treats them as numbers. Nothing has been grouped into days: the stamps are kept as they are, because the time rule needs them.
#
# ### 3. Label the pairs: `reconcile`
#
# `reconcile(targets, positions, tz=...)` takes the parsed targets files and the positions, and returns one row per file and instrument. We pass the zone of the planted stamps **explicitly**: left out, it would use the zone of the machine running the notebook, and the table below would depend on where you run it. We add the gap $g$ of the maths section as a column.

# %%
docs = [read_targets(p) for p in files]
frame1 = reconcile(docs, raw, tz=NY)
frame1.insert(6, "gap", np.maximum(frame1["lower"] - frame1["position"], frame1["position"] - frame1["upper"]).clip(lower=0))
display(frame1)
print("statuses:", frame1["status"].value_counts().to_dict())

# the planted truth, written down before looking: a mismatch here would mean the plan is wrong, not the library
PLANTED1 = {
    ("2022-09-07", "SP500_micro"): "inside", ("2022-09-07", "US10"): "inside", ("2022-09-07", "GAS_US"): "inside",
    ("2022-09-08", "SP500_micro"): "inside", ("2022-09-08", "US10"): "inside", ("2022-09-08", "GAS_US"): "break",
    ("2022-09-09", "SP500_micro"): "break", ("2022-09-09", "US10"): "pending", ("2022-09-09", "GAS_US"): "inside",
}
UNRECORDED1 = {("2022-09-07", "GAS_US")}  # no GAS_US position is stamped before the second file
labelled = {(r.created_utc[:10], r.instrument): r.status for r in frame1.itertuples()}
assert labelled == PLANTED1, "the labels differ from the planted plan"
assert {(r.created_utc[:10], r.instrument) for r in frame1.itertuples() if not r.recorded} == UNRECORDED1
print("every row carries the status it was planted with; rows with no record:", sorted(UNRECORDED1))

# %% [markdown]
# **Read the table.** Every status appears. Four of the rows are worth reading slowly.
#
# - **`inside` on an edge.** US10's position sits exactly on the upper edge of the second file's band and is inside it: the test is `lower <= position <= upper`.
# - **No record, read as 0.** GAS_US has no position stamped before the second file. pysystemtrade reads an instrument with no record as a position of 0, and so does `reconcile`: the row shows position 0, `recorded` False, and is tested against its band like any other row. Its band holds 0, so the row is `inside`. With a band that excludes 0, the same row would be a `break` (an older file) or `pending` (the newest): an order that never filled is not hidden. Exercise 2 has such an instrument.
# - **`break` on an *older* file.** GAS_US's position before the next file was outside the second file's band. For a file that is not the newest, an outside position is always a `break`: its day is over and nothing is expected to change it.
# - **`break` versus `pending` on the newest file.** SP500_micro's last position was stamped *after* the newest file and is still outside its band: a `break`. US10's last position was stamped before the newest file and is outside: `pending`, an order is expected.
#
# The plot shows the same table as bands and positions in time: each band is drawn over the span in which its file is the one in force.

# %%
fig, axes = plt.subplots(len(CODES), 1, figsize=(9, 7), sharex=True)
created_local = [pd.Timestamp(d["created_utc"].replace("Z", "")).tz_localize("UTC").tz_convert(NY).tz_localize(None) for d in docs]
edges = created_local + [created_local[-1] + pd.Timedelta(hours=18)]
for ax, code in zip(axes, CODES, strict=True):
    rows_of = frame1[frame1["instrument"] == code]
    for k, row in enumerate(rows_of.itertuples()):
        ax.fill_between([edges[k], edges[k + 1]], row.lower, row.upper, alpha=0.25, color="tab:blue")
        ax.plot([edges[k], edges[k + 1]], [row.optimal, row.optimal], color="tab:blue", lw=1, ls=":")
        ax.annotate(row.status, (edges[k], row.upper), textcoords="offset points", xytext=(4, 4), fontsize=8)
    ax.step([t for t, _ in SET1[code]], [p for _, p in SET1[code]], where="post", color="black", marker="o", label="recorded position")
    ax.set_ylabel(code)
axes[0].legend(loc="upper left")
axes[0].set_title("planted positions against the bands in force (shaded: lower to upper; dotted: optimal)")
plt.tight_layout()
plt.show()

# %% [markdown]
# **What the plot shows.** The shaded blocks are the three files, side by side in time. Black is the recorded position; before GAS_US's first fill there is no black line at all, which `reconcile` reads as 0. A black step inside the shade at the end of its block is `inside`. The block for each file starts at the instant the file was made, so a fill drawn *inside* a block was made after that file: that is what separates a `break` from a `pending` on the newest file.

# %% [markdown]
# ### 4. The same table through the command line
#
# `afts3 pst reconcile` does the same, reading the positions from the store and every `*.json` in a folder of targets files, and writes a Markdown report. Exit code 0 and `wrote …` mean a report was produced, **even when it shows breaks**; exit code 2 means no report. The report ends with a count line.

# %%
report1 = WORK / "reconcile_set1.md"
code_, out_, err_ = afts3_run(
    "pst", "reconcile", "--store", store1, "--targets", targets_dir, "--strategy", STRATEGY, "--out", report1, "--timezone", "America/New_York"
)
print("exit code:", code_, "| printed:", tidy(out_), "| errors:", err_.strip() or "(none)")
print()
print(tidy(report1.read_text()))

# %% [markdown]
# **Read the report.** The count line gives breaks first, then pending and inside, out of all the rows, and then `no record`: how many rows have position 0 because pysystemtrade recorded nothing (the `recorded` column says which). The table is the one above, without the gap. A real run uses the folder where the hook keeps its targets files and pysystemtrade's own store; the runbook has the command.

# %% [markdown]
# ### Exercise 2: the rows the headline hides
#
# A second day-end report, **set 2**, uses the same three targets files and different planted positions; the clean-up of the day has already run, so every `pending` row is a problem (an order was not created or not filled). It is labelled the same way.
#
# 1. Set `n_outside` to the number of rows whose position (as `reconcile` reads it) is **outside its band**, whatever the row's status says.
# 2. Set `worst_row` to the pair `(created_utc, instrument)` of the row that is outside its band by the **most contracts** (the largest gap $g$).
# 3. Set `worst_gap` to that gap.

# %%
SET2 = {
    "SP500_micro": [(local("2022-09-07", "17:30"), -9), (local("2022-09-08", "17:30"), -14)],
    "GAS_US": [(local("2022-09-08", "17:30"), 1)],
}  # US10's orders never filled: pysystemtrade has no record of it at all
store2 = WORK / "store_set2"
write_positions(store2, STRATEGY, SET2)
raw2 = strategy_positions(store2, STRATEGY, CODES, missing_ok=True)
frame2 = reconcile(docs, raw2, tz=NY)
display(frame2)
headline2 = {s: int((frame2["status"] == s).sum()) for s in ("break", "pending", "inside")}
print("headline of the report:", headline2, "| no record:", int((~frame2["recorded"]).sum()))

# %%
n_outside = None  # TODO: rows whose position is outside the band, any status
worst_row = None  # TODO: (created_utc, instrument) of the row with the largest gap
worst_gap = None  # TODO: that gap, in contracts

# %%
# hidden reference by another route: gaps from the band edges and positions, then the largest
_g = np.maximum(frame2["lower"] - frame2["position"], frame2["position"] - frame2["upper"]).clip(lower=0)
_outside = int((_g > 0).sum())
_idx = _g.idxmax()
_expected_row = (frame2.loc[_idx, "created_utc"], frame2.loc[_idx, "instrument"])
assert _outside == 5 and _expected_row == ("2022-09-09T21:05:00Z", "US10") and _g.max() == 11  # the planted plan
assert not frame2.loc[_idx, "recorded"] and int((~frame2["recorded"]).sum()) == 4  # the worst row has no record
_checks.check_close(n_outside, _outside, "n_outside")
_checks.check_true(
    None if worst_row is None else tuple(worst_row) == _expected_row,
    "worst_row",
    "a row can be outside its band without being labelled a break, and a row with no record has a position too; compute every gap before choosing",
)
_checks.check_close(worst_gap, float(_g.max()), "worst_gap")

# %% [markdown]
# ### Exercise 3: the same stamps, another zone
#
# pysystemtrade's stamps carry no zone. In set 1 the stamps are New York clock times, which is what we declared. Suppose someone ran `reconcile` for set 1 and declared the stamps to be in **UTC** instead (`tz=ZoneInfo("UTC")`): the files' instants are then compared with the stamps as if both were on the UTC clock.
#
# 1. Set `n_flipped` to the number of rows of set 1 whose **status** changes between the two declarations.
# 2. Set `counts_utc` to a dict `{"break": ..., "pending": ..., "inside": ...}` with the number of rows of set 1 that carry each status under the UTC declaration.

# %%
n_flipped = None  # TODO: rows whose status differs between tz=New York and tz=UTC
counts_utc = None  # TODO: {"break": n, "pending": n, "inside": n} under tz=UTC

# %%
# hidden reference by another route: re-label with the other zone and compare row by row
_utc = reconcile(docs, raw, tz=UTC_ZONE)
_flips = int((_utc["status"].to_numpy() != frame1["status"].to_numpy()).sum())
_checks.check_close(n_flipped, _flips, "n_flipped")
_checks.check_true(
    None if counts_utc is None else {k: int(v) for k, v in dict(counts_utc).items()} == {s: int((_utc["status"] == s).sum()) for s in ("break", "pending", "inside")},
    "counts_utc",
    "re-label the rows under the other declaration and count each status",
)

# %% [markdown]
# ### 5. Failure modes: what is refused, and what is not
#
# The runbook (its steps on prices, the systems run and the reconciliation) names several ways the daily cycle can go wrong. We reproduce each on a small store. The first ones are refused by AFTS3's own code, which we call for real. Where the refusal is the **bridge's**, which cannot be imported here, the notebook shows an illustration of the rule, labelled as such, and says what the code does.
#
# #### 5a. Stale prices: one instrument not updated
#
# The store holds the three instruments; two have prices after the date GAS_US ends on (a download that failed for the third). `latest_targets` refuses a store whose instruments' last prices fall on different days and names them. The command that writes the targets (`afts3 pst positions`) turns any such refusal into exit code 2 and **no file** (by its code; the notebook does not run it, because it first checks the sibling checkout).

# %%
mixed_end = store_up_to("2022-09-12", "store_mixed")  # GAS_US has no price after its last date
try:
    latest_targets(CONFIG, PstParquetRepository(mixed_end))
except ValueError as exc:
    print("latest_targets refuses:", exc)

# %% [markdown]
# **What is measured.** The refusal names every instrument and its last date. This is the AFTS3 half of the stale-price stop. The other half is in the hook inside pysystemtrade: before any position is written it compares each instrument's `price_date` in the targets file with the date of pysystemtrade's own latest daily adjusted price and refuses a difference, and also refuses a price that is not pysystemtrade's adjusted price on that day, a `config_sha256` that is not the digest of the config file it read, a missing or an extra instrument, a non-finite number, a capital that is not the one it passed, and (before it runs AFTS3, after the paper-account guard, the capital, the timeout, the stamp-zone check and the config read) an instrument for which pysystemtrade still holds a band but which the config no longer lists; everything that can fail is checked before the **first** write. These are all comparisons of the file with the store AFTS3 read. After them the hook makes one more check, against the clock (5b). The function below is an illustration of the comparisons with the store (not the bridge's code), on made-up files.

# %%
def illustration_hook_problems(file, config_codes, pst_latest, held_by_pst, file_sha, config_sha) -> list:
    """Problems the hook's checks would report before any write. An illustration, not the bridge's code.

    `file` and `pst_latest` map a code to (date, adjusted price); `held_by_pst` lists the instruments for which
    pysystemtrade stores an optimal position of this strategy; the two sha values are SHA-256 digests of the config.
    """
    problems = []
    outside = sorted(set(held_by_pst) - set(config_codes))
    if outside:
        problems.append(f"pysystemtrade holds optimal positions for instruments not in the config: {', '.join(outside)}")
    missing = sorted(set(config_codes) - set(file))
    extra = sorted(set(file) - set(config_codes))
    if missing:
        problems.append(f"instruments missing from the file: {', '.join(missing)}")
    if extra:
        problems.append(f"instruments not in the strategy config: {', '.join(extra)}")
    for code in sorted(set(config_codes) & set(file)):
        (file_date, file_price), (pst_date, pst_price) = file[code], pst_latest[code]
        if file_date != pst_date:
            problems.append(f"{code}: price_date {file_date} is not pysystemtrade's latest {pst_date}")
        elif not math.isclose(file_price, pst_price, rel_tol=1e-9):
            problems.append(f"{code}: price {file_price} is not pysystemtrade's adjusted price {pst_price} on {file_date}")
    if file_sha != config_sha:
        problems.append("config_sha256 of the file is not the SHA-256 of the config file")
    return problems


prices_end = {c: float(repo.daily_prices(c)["adjusted"].loc["2022-09-09"]) for c in CODES}
prices_before = {c: float(repo.daily_prices(c)["adjusted"].loc["2022-09-08"]) for c in CODES}
pst_now = {c: ("2022-09-09", prices_end[c]) for c in CODES}
pst_yesterday = {c: ("2022-09-08", prices_before[c]) for c in CODES}
without_gas = [c for c in CODES if c != "GAS_US"]
sha = CONFIG_SHA
scenarios = {
    "everything agrees": (pst_now, CODES, pst_now, CODES, sha, sha),
    "file made before one instrument was updated": ({**pst_now, "US10": pst_yesterday["US10"]}, CODES, pst_now, CODES, sha, sha),
    "same date, but pysystemtrade's price was revised": (pst_now, CODES, {**pst_now, "US10": ("2022-09-09", prices_end["US10"] + 0.5)}, CODES, sha, sha),
    "file made from another version of the config": (pst_now, CODES, pst_now, CODES, "0" * 64, sha),
    "config dropped GAS_US, file still has it": (pst_now, without_gas, pst_now, CODES, sha, sha),
    "config dropped GAS_US, file made after, band still held": ({c: pst_now[c] for c in without_gas}, without_gas, pst_now, CODES, sha, sha),
    "config dropped GAS_US, band retired first": ({c: pst_now[c] for c in without_gas}, without_gas, pst_now, without_gas, sha, sha),
    "nothing updated anywhere": (pst_yesterday, CODES, pst_yesterday, CODES, sha, sha),
}
for name, args in scenarios.items():
    problems = illustration_hook_problems(*args)
    print(f"{name:55s} -> {problems if problems else 'these comparisons refuse nothing'}")

# %% [markdown]
# **Read the output, row by row.** The second row is the stale-file stop: a file whose date is not pysystemtrade's latest is refused. The third is a file with the right date whose price is not the adjusted price pysystemtrade holds for that day (a late revision, or a store that changed under the file). The fourth is a file whose `config_sha256` is not the digest of the config file the hook read, so it was not computed from this config. The fifth is refused because the file names an instrument the config no longer lists. The sixth is the one to read slowly: the config and the file agree, but pysystemtrade still holds an optimal-position entry for GAS_US, and its order generator trades every instrument with an entry for the strategy, however old (`get_optimal_positions` in `sysexecution/strategies/classic_buffered_positions.py`, read at the pinned commit). The hook therefore refuses **before it writes anything**; the runbook's section "Retiring an instrument" is the owner's procedure (close the position while the instrument is still in the config, then take it out of the config and retire the entry by hand in one sitting; it says why there is no menu for it, and why no cycle may run in between), and the alternative is to put the instrument back in the config. The seventh row, with the entry retired first, passes these comparisons. Only the last row is a day that **none of them** refuses:
#
# - *Nothing was updated anywhere* (last row). The file and pysystemtrade agree with each other, so no comparison with the store sees that both are a day old. This is the case the stale-data check of 09.3, the runbook's freshness check (a short script the owner runs after the price steps, before anything else, with the New York session typed in) and the hook's own freshness check against the clock are for. Section 5b writes the hook's check out and runs it.
# - What `afts3 pst reconcile` adds is a different report: a position the strategy holds in an instrument that **no targets file names** appears in a footer, which we see in 5c.

# %% [markdown]
# #### 5b. A last business day with only missing prices
#
# The runbook (its section on what a NaN last day does) says a NaN last day for one instrument is refused by the AFTS3 command, and a NaN last day for every instrument is not refused by it or by the hook's comparisons with the store; the hook's **freshness check** refuses it after the cutoff. Three versions are possible, and they behave differently. We build each by adding one business day to a store that ends on its common last date (the day is printed below).
#
# - **A.** GAS_US has a NaN adjusted price on the new day while the other two have a price.
# - **B.** All three have an adjusted price on the new day, but GAS_US has a NaN *current* price (the price of the contract held, which the position sizing divides by).
# - **C.** All three have only NaN on the new day.

# %%
NEW_DAY = pd.Timestamp("2022-09-12")
print("the added business day:", NEW_DAY.date(), NEW_DAY.day_name())


def add_day(folder: Path, code: str, adjusted_nan: bool, price_nan: bool) -> None:
    """Append one business day (a copy of the last row) to a store's files for `code`, with NaN where asked."""
    path_a = folder / "futures_adjusted_prices" / f"{code}.parquet"
    path_m = folder / "futures_multiple_prices" / f"{code}.parquet"
    adjusted, multiple = pd.read_parquet(path_a), pd.read_parquet(path_m)
    row_a, row_m = adjusted.iloc[-1:].copy(), multiple.iloc[-1:].copy()
    row_a.index, row_m.index = [NEW_DAY], [NEW_DAY]
    row_a.index.name = row_m.index.name = adjusted.index.name
    if adjusted_nan:
        row_a["price"] = np.nan
    if price_nan:
        row_m["PRICE"] = np.nan
    pd.concat([adjusted, row_a]).to_parquet(path_a)
    pd.concat([multiple, row_m]).to_parquet(path_m)


def outcome(folder: Path) -> str:
    try:
        found = latest_targets(CONFIG, PstParquetRepository(folder))
    except ValueError as exc:
        return f"REFUSED: {exc}"
    return "targets written for the price date(s) " + ", ".join(sorted({f"{t.price_date.date()}" for t in found.targets.values()}))


version_a = store_up_to("2022-09-09", "store_nan_a")
version_b = store_up_to("2022-09-09", "store_nan_b")
version_c = store_up_to("2022-09-09", "store_nan_c")
for code in CODES:
    add_day(version_a, code, adjusted_nan=(code == "GAS_US"), price_nan=(code == "GAS_US"))
    add_day(version_b, code, adjusted_nan=False, price_nan=(code == "GAS_US"))
    add_day(version_c, code, adjusted_nan=True, price_nan=True)
for name, folder in (("A: one instrument NaN on the new day", version_a), ("B: one current price NaN", version_b), ("C: all three NaN on the new day", version_c)):
    print(f"{name}\n   {outcome(folder)}\n")

# %% [markdown]
# **What is measured.** A and B are refused, by different tests and with the instrument named: in A the last finite prices fall on different days; in B the position cannot be sized because a current price is missing. In **C neither AFTS3 nor the comparisons of 5a refuse anything**: the NaN-only day is simply not a priced day, so the latest day with a price, the same for all three, is the one the targets are made for. The file records the `price_date` it used, and the hook compares it with pysystemtrade's latest finite adjusted price, which is the same earlier day, so the date check agrees, and the price check passes too, because the file's price is the price on that earlier day. What does see it is the clock: the hook's freshness check, and the runbook's script before it. If an instrument's last price is not the day you expect, re-run the price steps and do not go on until every instrument has the day you wanted. The next cell shows what the file itself says.

# %%
found_c = latest_targets(CONFIG, PstParquetRepository(version_c))
print("price_date in each instrument's target:", {c: str(t.price_date.date()) for c, t in found_c.targets.items()})
print("last row of the store, by instrument:", {c: str(PstParquetRepository(version_c).daily_prices(c).index[-1].date()) for c in CODES})

# %% [markdown]
# **Read the output.** The store's last row is the new day, and the targets are for the day before. The mismatch is visible in the file's `price_date`, and the next cell shows the check that acts on it. The same NaN problem is NOTE-030 in the backtest engine (not in `latest_targets`): with costs on, an AFTS3 backtest on a store whose last *current* price is NaN raises an error naming the instrument instead of silently dropping it (the bug log has the full account).
#
# #### The hook's freshness check on version C (an illustration)
#
# The hook's last check before it writes (the fork's `expected_session_date`, `expected_stamp_date` and `check_price_stamps_fresh` in `afts3_bridge/targets.py`; the function below is an illustration written for this book, not that code) takes, per instrument, the calendar date of the last finite adjusted-price **stamp** as stored, and compares it with an **expected stamp date** from the clock. The expected session is the last Monday-to-Friday day whose 17:00 New York cutoff has passed (`price_date_timezone`, `price_date_cutoff`; no holiday calendar); the expected stamp date is the date of that cutoff on the machine's clock (pysystemtrade stamps Interactive Brokers' hourly bars in the local time of the process that writes them, the one **stamp zone** `price_stamp_timezone` names (10.3), so on a machine 8 h or more ahead of New York, such as the owner's in Singapore, the afternoon bars of a session carry the next date; 10.3 prints the offsets). The hook refuses when `numpy.busday_count(last stamp date, expected stamp date)` is above `max_price_age_business_days` (default 0; a later stamp passes). The cell gives the clock and the machine's zone explicitly, and uses version C's stamps: its adjusted-price files end on the new day with NaN, so the last *finite* stamp is the day before.

# %%
def illustration_stamp_age(last_stamp, now, stamp_zone, timezone="America/New_York", cutoff="17:00") -> tuple:
    """(expected session, expected stamp date, age in business days) at `now`; an illustration of the hook's rule."""
    local = now.tz_convert(timezone)
    session = pd.Timestamp(local.date())
    if local.day_of_week >= 5 or local.strftime("%H:%M") < cutoff:
        session -= pd.offsets.BDay(1)  # the last Monday-to-Friday day before
    expected = pd.Timestamp(f"{session.date()} {cutoff}", tz=timezone).tz_convert(stamp_zone).date()
    return session.date(), expected, int(np.busday_count(last_stamp.date(), expected))


finite_stamp = {}
for code in CODES:
    adjusted_c = pd.read_parquet(version_c / "futures_adjusted_prices" / f"{code}.parquet")["price"].astype(float)
    finite_stamp[code] = adjusted_c[np.isfinite(adjusted_c.to_numpy())].index.max()
print("the last finite stamp of version C, by instrument:", {c: str(s.date()) for c, s in finite_stamp.items()})
clocks = {
    "Monday 10:00 New York (before the cutoff)": pd.Timestamp("2022-09-12 10:00", tz="America/New_York"),
    "Monday 18:00 New York (after the cutoff)": pd.Timestamp("2022-09-12 18:00", tz="America/New_York"),
}
for name, now in clocks.items():
    results = {c: illustration_stamp_age(s, now, "America/New_York") for c, s in finite_stamp.items()}
    ages = {c: r[2] for c, r in results.items()}
    session, expected, _ = next(iter(results.values()))
    verdict = "refused, nothing written" if max(ages.values()) > 0 else "passes"
    print(f"{name}: expected session {session}, expected stamp date {expected}, ages in business days {ages} -> {verdict}")

# %% [markdown]
# **What is measured.** Before Monday's cutoff the expected session is still Friday's, and version C's last finite stamp is Friday's, so the check passes: nothing is wrong *yet*. After the cutoff the expected session is Monday's, the age of every instrument is one business day (the printed ages), and the hook refuses, with nothing written; the runbook's override, `max_price_age_business_days` of one for a single run, would let it through with a warning. So the day that nothing refused before the hook had this check is now refused, after the cutoff. **What it does not see:** it compares dates only, so a run during the session, or after a session cut short, can pass (update prices and run after the close); there is no holiday calendar (on an exchange holiday it refuses until the next session's bar arrives). Two limits fail loudly instead: a machine 7 h to under 8 h ahead of New York refuses even a fresh store, and a store of daily bars only is refused on a machine 7 h or more ahead (10.3 prints the offsets). A person reading the dates is still part of the check.

# %% [markdown]
# #### The band age, as an illustration
#
# The hook is only half of the day's chain. A hook run that is refused, or not run, writes no band, and the order generator trades each instrument's **last** band however old: step 9 of the runbook would trade yesterday's bands without any comparison seeing it. So, for the two order-generating processes, the guarded entry point runs a **band-age check** after the paper-account guard and before the process (the fork's `afts3_bridge/band_age.py`). For each strategy whose `run_systems` entry runs the AFTS3 hook, every instrument's band must be dated **at or after the cutoff of the expected session** (the session of the hook's freshness check above, 17:00 New York by default) and **not after the time now**. A missing band, a band with no usable date, an entry that cannot be read, and an entry whose `object` does not resolve to a class (a mistyped name) each refuse too; the refusal reads `FAIL: Band-age check refused: ...`, with nothing started. There is no override: a band is never edited. The bands carry the machine's local time without a zone, so the cutoff and the time now are read in the stamp zone. The function below is an illustration of the dated rule only, written for this book and not the bridge's code; the clock and the zone are given explicitly, the band times are invented, and the Singapore zone is the owner's machine.

# %%
from datetime import datetime, time, timedelta


def illustration_band_problem(band_date, now: datetime, stamp_zone: str, timezone: str = "America/New_York", cutoff: str = "17:00"):
    """Why the order generator must not start, or None (an illustration of the bridge's band-age rule)."""
    local = now.astimezone(ZoneInfo(timezone))
    hour, minute = (int(part) for part in cutoff.split(":"))
    session = local.date()
    if not (local.weekday() < 5 and local.time() >= time(hour, minute)):
        session -= timedelta(days=1)
        while session.weekday() >= 5:
            session -= timedelta(days=1)
    cutoff_in_zone = datetime.combine(session, time(hour, minute), tzinfo=ZoneInfo(timezone)).astimezone(ZoneInfo(stamp_zone)).replace(tzinfo=None)
    now_in_zone = now.astimezone(ZoneInfo(stamp_zone)).replace(tzinfo=None)
    if band_date is None:
        return "has no band"
    if band_date < cutoff_in_zone:
        return f"band dated {band_date}, before the cutoff {cutoff_in_zone} of session {session}"
    if band_date > now_in_zone:
        return f"band dated {band_date}, after the time now {now_in_zone}"
    return None


SGT_ZONE = "Asia/Singapore"
monday_after_cutoff = datetime(2022, 9, 12, 18, 30, tzinfo=NY)  # Tuesday 06:30 in Singapore
monday_before_cutoff = datetime(2022, 9, 12, 10, 0, tzinfo=NY)
saturday_noon = datetime(2022, 9, 10, 12, 0, tzinfo=NY)
monday_band = datetime(2022, 9, 13, 6, 10)  # written after Monday's cutoff, Singapore time
friday_band = datetime(2022, 9, 10, 6, 10)  # written after Friday's cutoff, Singapore time
band_cases = {
    "Monday 18:30 NY, band of Monday's step 7": (monday_band, monday_after_cutoff, "accepted"),
    "Monday 18:30 NY, step 7 refused: Friday's band": (friday_band, monday_after_cutoff, "refused"),
    "Monday 18:30 NY, band dated after the time now": (datetime(2022, 9, 13, 7, 0), monday_after_cutoff, "refused"),
    "Monday 18:30 NY, no band at all": (None, monday_after_cutoff, "refused"),
    "Monday 10:00 NY (before the cutoff), Friday's band": (friday_band, monday_before_cutoff, "accepted"),
    "Saturday noon NY (weekend), Friday's band": (friday_band, saturday_noon, "accepted"),
}
band_rows = {}
for name, (band, now, expected_verdict) in band_cases.items():
    problem = illustration_band_problem(band, now, SGT_ZONE)
    band_rows[name] = {"order generator": "refused" if problem else "starts", "reason": problem or "", "hand verdict": expected_verdict}
display(pd.DataFrame(band_rows).T)
# the verdicts are written by hand in the case table (the session of each clock follows from the calendar), not computed by the function
assert all((row["order generator"] == "refused") == (row["hand verdict"] == "refused") for row in band_rows.values())
print("the same Friday band, accepted before Monday's cutoff and refused after it:", band_rows["Monday 10:00 NY (before the cutoff), Friday's band"]["order generator"], "then", band_rows["Monday 18:30 NY, step 7 refused: Friday's band"]["order generator"])

# %% [markdown]
# **What is measured.** A band written after Monday's cutoff passes on Monday evening; the same Friday band that passed on Monday morning (the expected session is still Friday's) is refused after the cutoff, which is the case of a step 7 that did not run or was refused: the last line prints both verdicts. A band dated after the time now is refused (the machine's clock was set back, or its zone moved west, since the band was written, so its date cannot be trusted), and so is an instrument with no band. A run before the cutoff or on a weekend accepts the previous session's band: that is the rule, and it is not a flaw. **What it does not check.** The check runs when the process *starts*. `update_strategy_orders` trades at once, but the scheduled `run_strategy_order_generator` waits for its start time (20:10 machine-local by default) and trades the bands it finds then, so it is started only after the hook has written this session's bands and inside its start window; a check at trade time is a later item. The check also says nothing about whether the bands are *right*, only how old they are. The `max_price_age_business_days` override of the hook is for the prices only: it lets the hook write this session's bands, which then pass here.

# %% [markdown]
# #### The position check, and what it cannot see
#
# After the band-age check, and before the order process starts, the guarded entry point makes one more check, on pysystemtrade's own records of what it holds. Every recorded position file must open and end in a whole number of contracts, dated not after now, and for each instrument the strategy positions and the contract positions must add up to the same number. **Why it is there.** The order generator trades the difference between the band and the position pysystemtrade has recorded, and pysystemtrade reads a position file it cannot open (cut short by a crash or a full disk) as a position of 0. The orders would then come on top of the position you hold. The parity log has the entry, PST-019. The refusal reads `FAIL: Position check refused: ...`, with nothing started and no order created. There is no override, and a position file is never edited, moved or deleted to make the check pass.
#
# **What it cannot see.** It compares pysystemtrade's two records with *each other*, not with the broker. A fill that is missing from both records leaves them in agreement, so the check passes (PST-020). Only the Gateway shows such a fill: the `Break for ...` line of the runbook's step 10, or the reconcile report of step 12, which is the report this notebook builds. So a passing position check is not a statement that pysystemtrade's positions are right. It is the statement that its two records agree and can be read.
#
# **If it refuses.** The runbook's "On a refused position check" has the steps; they are not repeated here. In short: go no further with the cycle; if the stack handler is running, **pause** it and never stop it (stopping it runs a clean-up that rewrites position files); keep the file; compare with the Gateway; ask.

# %% [markdown]
# #### 5c. A wrong strategy name, the first cycle, a mixed folder and an instrument nobody names
#
# `afts3 pst reconcile` refuses a strategy name for which the store holds no position file while it holds files of other strategies, and names those: a mistyped name must not read as every position 0. A store with no position file at all, as before the first fill, is not refused: every row is then read as 0 with no record. It also refuses a targets folder that mixes configs, and *reports* (does not refuse) a position the strategy holds in an instrument that no targets file names. We reproduce the four.

# %%
code_, out_, err_ = afts3_run("pst", "reconcile", "--store", store1, "--targets", targets_dir, "--strategy", "afts3_trend_carrry", "--out", WORK / "typo.md")
print("wrong strategy name -> exit code", code_, "|", tidy(err_), "| report written:", (WORK / "typo.md").exists())

# the first cycle: the first targets file, and a store in which pysystemtrade has recorded no fill yet
first_dir, first_store = WORK / "targets_first", WORK / "store_first"
first_dir.mkdir()
(first_dir / files[0].name).write_text(files[0].read_text())
(first_store / STRATEGY_POSITIONS).mkdir(parents=True)  # pysystemtrade creates the folder when it first reads it
code_, out_, err_ = afts3_run("pst", "reconcile", "--store", first_store, "--targets", first_dir, "--strategy", STRATEGY, "--out", WORK / "first.md", "--timezone", "America/New_York")
print("no fill recorded yet -> exit code", code_, "(a report is written); its count line and rows:")
print("\n".join(line for line in (WORK / "first.md").read_text().splitlines() if line.startswith(("Breaks", "| 2022"))))

# a folder in which one file comes from another strategy config
mixed_dir = WORK / "targets_mixed"
mixed_dir.mkdir()
for p in files:
    (mixed_dir / p.name).write_text(p.read_text())
odd = json.loads(files[0].read_text())
odd["strategy_config"] = "another_config.yaml"
odd["created_utc"] = "2022-09-06T21:05:00Z"
(mixed_dir / "20220906_210500_afts3_targets.json").write_text(json.dumps(odd, indent=2))
code_, out_, err_ = afts3_run("pst", "reconcile", "--store", store1, "--targets", mixed_dir, "--strategy", STRATEGY, "--out", WORK / "mixed.md")
print("mixed configs -> exit code", code_, "|", tidy(err_))

# an instrument the config dropped: the files name two instruments, the strategy still holds the third
two_dir = WORK / "targets_two"
two_dir.mkdir()
for p in files:
    doc = json.loads(p.read_text())
    doc["instruments"] = {c: v for c, v in doc["instruments"].items() if c != "GAS_US"}
    (two_dir / p.name).write_text(json.dumps(doc, indent=2))
store3 = WORK / "store_dropped"
write_positions(store3, STRATEGY, {**SET1, "GAS_US": [(local("2022-09-08", "17:30"), -2)]})
code_, out_, err_ = afts3_run("pst", "reconcile", "--store", store3, "--targets", two_dir, "--strategy", STRATEGY, "--out", WORK / "dropped.md", "--timezone", "America/New_York")
print("an instrument no file names -> exit code", code_, "(a report is written); its last lines:")
print("\n".join((WORK / "dropped.md").read_text().splitlines()[-3:]))

# %% [markdown]
# **Read the output.** The typo is refused with the names the store does hold, and no report is written. The first cycle's report is written: nothing is recorded, every position is 0, the instruments whose band excludes 0 are `pending` (their orders are expected) and the count line says how many rows have no record. The mixed folder is refused, with the files listed per config: the targets of two different strategies must not be read as one history. In the third case the report is written, with a footer line `Held with no targets file:` naming the instrument and the position still held. That line is `reconcile`'s job, after the hook's: a position held in an instrument no targets file names. (The hook itself refuses an instrument dropped from the config while pysystemtrade still holds its band, 5a.) A footer is easy to miss, which is why the reconciliation is something you **read** every day rather than a check that fails by itself.

# %% [markdown]
# ## What one to two years of history does
#
# The broker's history for a contract is short, so a store built from it starts a year or two before the day you trade. Two ingredients of the strategy need long windows (the maths section): the **long-run volatility** average, meant to be ten years, and the **slowest trend rule**, whose slow average takes about a year to settle. We cannot download IB data here, so we do the next best thing on AFTS3's own files: cut each instrument's history to its **last one year and two years of rows** (ending on the common last date) and compare, on that last date, with the same computation on the **full** history.
#
# The helper computes, for one instrument and one history, the blended volatility with its parts, and the slowest rule's forecast: scaled and capped EWMAC with fast span 64 and slow span 256, divided by the daily price volatility.

# %%
END = pd.Timestamp("2022-09-09")
LONG_RUN_DAYS = BUSINESS_DAYS_IN_YEAR * 10  # the ten-year window of the blend, in business days


def history_pieces(code: str, days: int | None) -> pd.DataFrame:
    """Vol parts and the 64/256 forecast for `code`, on its last `days` rows up to END (all rows if None)."""
    daily = repo.daily_prices(code).loc[:END]
    if days is not None:
        daily = daily.iloc[-days:]
    vol = blended_vol(daily["adjusted"], daily["current"], use_perc_returns=True)
    returns = daily["adjusted"].diff() / daily["current"].shift(1)
    fast_vol = returns.ewm(span=32).std() * 16
    long_run = fast_vol.rolling(LONG_RUN_DAYS, min_periods=1).mean()
    forecast = cap(ewmac(daily["adjusted"], 64, 256) / vol.daily_price_terms() * EWMAC_SCALARS[64])
    return pd.DataFrame({"vol": vol.values, "fast": fast_vol, "long_run": long_run, "forecast_64": forecast})


YEAR, TWO_YEARS = BUSINESS_DAYS_IN_YEAR, 2 * BUSINESS_DAYS_IN_YEAR
FULL = {code: history_pieces(code, None) for code in CODES}
rows = {}
for code in CODES:
    full = FULL[code].loc[END]
    for label, days in (("one year", YEAR), ("two years", TWO_YEARS)):
        short = history_pieces(code, days).loc[END]
        rows[(code, label)] = {
            "history rows": days,
            "share of the ten-year window filled": days / LONG_RUN_DAYS,
            "fast vol, short / full": short["fast"] / full["fast"],
            "long-run vol, short / full": short["long_run"] / full["long_run"],
            "blended vol, short / full": short["vol"] / full["vol"],
            "forecast 64/256, short": short["forecast_64"],
            "forecast 64/256, full": full["forecast_64"],
        }
short_table = pd.DataFrame(rows).T
short_table.index.names = ["instrument", "history"]
short_table["history rows"] = short_table["history rows"].astype(int)
display(short_table.round(3))
print("rows in the full histories:", {c: len(FULL[c]) for c in CODES})

# %% [markdown]
# **Read the table.** One column at a time.
#
# - *Share of the ten-year window filled*: with a year or two of rows only a small part of the window exists. The average is taken over what there is.
# - *Fast vol, short / full*: one on the last date. The exponentially weighted part forgets old data quickly, so a short history reproduces it: the short history does not change the fast part.
# - *Long-run vol, short / full*: not one. The "ten-year" average is an average over one or two years, and it differs from the real one by how much calmer or wilder the last year or two were than the history before them. Look at whether the ratios are above or below one: the direction is a property of this sample, not a rule.
# - *Blended vol, short / full*: the blend spends a weight of 0.3 on the long-run part, so the blended vol inherits a share of that difference. A position is proportional to one over the volatility, so a different vol means a different position size on the same forecast.
# - *Forecast 64/256*: the slowest rule, from the short history and from the full one. The two columns differ, for each instrument by a different amount. Part of the difference is the vol (it divides the rule) and part is the slow average, which has had little time to settle; this table does not separate the two.
#
# The strategy's optimal positions from the real engine, on stores that start one and two years before the last day, and on the full history:

# %%
stores = {
    "full history": store_up_to("2022-09-09", "store_hist_full"),
    "two years": store_up_to("2022-09-09", "store_hist_two", start="2020-09-10"),
    "one year": store_up_to("2022-09-09", "store_hist_one", start="2021-09-10"),
}
position_table = pd.DataFrame(
    {label: {c: t.optimal for c, t in latest_targets(CONFIG, PstParquetRepository(folder)).targets.items()} for label, folder in stores.items()}
)
display(position_table.round(2))
print("price rows per instrument in the one-year store:", {c: len(PstParquetRepository(stores["one year"]).daily_prices(c)) for c in CODES})

# %% [markdown]
# **Read the table.** (The one-year store holds a calendar year of dates, a few rows fewer than the year of business-day rows used by `history_pieces`; the row count is printed above.) The strategy's optimal positions on the same last day change when the history is cut: the sizes move, and the table shows by how much for each instrument. The point is not which column is "right"; the full history is longer, not truth. The point is that a paper account started from one or two years of prices is a different system from the backtests of the earlier parts, with the same code and the same configuration. Spec concern C1 says it in a sentence: *paper results are not comparable with the long backtests*.
#
# One more reason, from statistics rather than from the rules: a Sharpe ratio estimated on a year or two is noisy. The next cell computes the standard error of 09.2 for a one-year, a two-year and a full-length sample, at two assumed Sharpe ratios.

# %%
years_full = len(repo.daily_prices(CODES[0])) / BUSINESS_DAYS_IN_YEAR
samples = {"one year": 1, "two years": 2, f"{years_full:.0f} years (the length of {CODES[0]}'s file)": years_full}
se = pd.DataFrame({f"assumed Sharpe ratio {sr}": {label: float(np.sqrt((1 + sr**2 / 2) / y)) for label, y in samples.items()} for sr in (0.0, 0.5)})
display(se.round(3))

# %% [markdown]
# **Read the table.** With a year of data the standard error is larger than the assumed Sharpe ratio of 0.5 in the table; two years leave it large. A paper period of weeks or months says almost nothing about whether a strategy works. What it *can* test is the plumbing: that orders are created, sent, filled and reconciled. That is what Stage C of the integration plan (the first supervised cycles on the paper account) is for.

# %% [markdown]
# ### Exercise 4: what an eighteen-month history changes
#
# Use `history_pieces` (or your own code from `blended_vol` and `ewmac`) on the three instruments, with **the last eighteen months of rows** (`EIGHTEEN_MONTHS`, defined below, rows ending on `END`) against the **full** history, on the last date `END`.
#
# 1. Set `gas_vol_ratio` to GAS_US's blended volatility (daily price terms) with the eighteen-month history divided by the same with the full history.
# 2. Set `biggest_gap_code` to the instrument whose slowest forecast (64/256, scaled, capped) differs most, in absolute forecast points, between the eighteen-month and the full history, and `biggest_gap` to that difference.

# %%
EIGHTEEN_MONTHS = 3 * BUSINESS_DAYS_IN_YEAR // 2  # rows
gas_vol_ratio = None  # TODO: GAS_US blended vol, eighteen months / full history, at END
biggest_gap_code = None  # TODO: the instrument whose 64/256 forecast changes most
biggest_gap = None  # TODO: that absolute difference in forecast points

# %%
# hidden reference by another route: the blend written out with pandas, not through blended_vol
def _reference(code, days):
    d = repo.daily_prices(code).loc[:END]
    d = d.iloc[-days:] if days else d
    fast = (d["adjusted"].diff() / d["current"].shift(1)).ewm(span=32).std() * 16
    daily_vol = (0.3 * fast.rolling(2560, min_periods=1).mean() + 0.7 * fast) / 16 * d["current"]
    raw = d["adjusted"].ewm(span=64, min_periods=2).mean() - d["adjusted"].ewm(span=256, min_periods=2).mean()
    return float(daily_vol.loc[END]), float((raw / daily_vol * 1.91).clip(-20, 20).loc[END])


_gaps = {c: abs(_reference(c, EIGHTEEN_MONTHS)[1] - _reference(c, None)[1]) for c in CODES}
_best = max(_gaps, key=_gaps.get)
_checks.check_close(gas_vol_ratio, _reference("GAS_US", EIGHTEEN_MONTHS)[0] / _reference("GAS_US", None)[0], "gas_vol_ratio")
_checks.check_true(
    None if biggest_gap_code is None else biggest_gap_code == _best,
    "biggest_gap_code",
    "the instrument whose volatility changes most is not necessarily the one whose forecast changes most: compute the forecasts",
)
_checks.check_close(biggest_gap, _gaps[_best], "biggest_gap")

# %% [markdown]
# ## The library way: the commands you would type
#
# Everything above ran through functions. The program has the same commands, and the runbook uses them in this order after the day's orders have run:
#
# ```
# afts3 pst positions examples/configs/pst_paper_trend_carry.yaml --store STORE --capital CAPITAL --out FILE
# afts3 pst reconcile --store STORE --targets FOLDER --strategy afts3_trend_carry --out REPORT.md
# ```
#
# The first is run by the hook, inside pysystemtrade's cycle (10.3); the second is run by you in the AFTS3 checkout. Nothing in this notebook ran the bridge or the real guard, which belong to pysystemtrade's environment: its own tests (`afts3_bridge/tests`, run by explicit path) and the runbook's first step are where the real guard is exercised, by the owner, with the Gateway.

# %% [markdown]
# ## Experiment: how long a history is long enough?
#
# For history lengths from a quarter of a year of rows up to the ten-year window, compute for each instrument the blended volatility and the slowest forecast on the last date against the full history. Where does the difference settle?

# %%
lengths = [BUSINESS_DAYS_IN_YEAR // 4, BUSINESS_DAYS_IN_YEAR // 2, YEAR, TWO_YEARS, 4 * YEAR, 6 * YEAR, LONG_RUN_DAYS]
vol_ratio = pd.DataFrame(index=lengths, columns=CODES, dtype=float)
forecast_gap = pd.DataFrame(index=lengths, columns=CODES, dtype=float)
for code in CODES:
    full = FULL[code].loc[END]
    for n in lengths:
        short = history_pieces(code, n).loc[END]
        vol_ratio.loc[n, code] = short["vol"] / full["vol"]
        forecast_gap.loc[n, code] = abs(short["forecast_64"] - full["forecast_64"])
vol_ratio.index.name = forecast_gap.index.name = "history rows"
fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
vol_ratio.plot(ax=axes[0], marker="o")
axes[0].axhline(1.0, color="grey", lw=0.8)
axes[0].set_title("blended vol: short history / full history")
forecast_gap.plot(ax=axes[1], marker="o")
axes[1].set_title("|forecast 64/256, short - full|")
for ax in axes:
    ax.set_xscale("log")
plt.tight_layout()
plt.show()
display(pd.concat({"vol ratio": vol_ratio, "forecast gap": forecast_gap}, axis=1).round(3))

# %% [markdown]
# **What is measured.** At the longest length the ten-year window is exactly full, so the long-run part is the same as with the full history and the vol ratio is one to rounding and the forecast gap is close to zero: that row is a check, not a finding. Before it, the path is not smooth and not the same for the three instruments, and it is one date's value for one sample: do not read a threshold ("after this many years it is fine") from it. What it supports is the plain statement of spec concern C1: with a year or two of IB history, expect the slowest rule and the ten-year average to be different numbers from the ones the backtests used.

# %% [markdown]
# ## Paper before real money
#
# This is the end of the book, so the last words are about order, not about technique.
#
# - **Paper first, and for long enough to have seen the failures.** The runbook's first cycles are run by hand and watched by the owner, step by step. Stage D of the integration plan (weeks of paper trading, after the supervised cycles) comes after that. Nothing in the book is a signal that the next step is real money.
# - **Reconcile every day, and read the whole table.** A count of `break` alone is not the day's result: look at pending, the rows with no record, the gap in contracts and the footer.
# - **A refusal is the system working.** The guard that refuses every account until the id form is confirmed, the hook that writes nothing when a date is stale, the entry point that will not start the order generator on yesterday's bands, the stack handler that stops itself and sends nothing more when its repeated guard refuses, and the report that exits with an error for a mistyped name are all the same kind of thing: a stop with a reason. After a guard refusal the orders already working at the broker stay working until the owner has looked at them. Never edit or bypass one to make a cycle pass.
# - **Know what is not covered.** A day on which every price is missing, and a store that is stale everywhere, pass AFTS3 and the comparisons of the file with the store; they are refused by the hook's freshness check against the clock (after the 17:00 New York cutoff) and by the runbook's script before it. Both compare dates only: a session cut short, or a run during the session, passes, and there is no holiday calendar. The band-age check, like the position check, is made when the order generator starts, not when it trades. A person reading the evidence is still the check. An instrument dropped from the config is refused by the hook, and the runbook's section "Retiring an instrument" is the way to do it.
# - **A paper account is a simulation.** It tests whether orders are created, sent, filled and recorded. Its results over weeks are too short to say whether a strategy has an edge (the standard errors above), and a simulated fill is not evidence of what a real fill would cost.
#
# The book ends here. It was written to teach how a systematic trading strategy is built, measured and operated, in the order a careful person would learn it. It gives no recommendation. Whether to trade real money is a decision for the person whose money it is, with advice from someone licensed to give it if needed.

# %% [markdown]
# ## Pitfalls
#
# - **Counting only `break`.** Pending, the rows with no record and the footer line are part of the day's result. The exercises plant rows that the headline hides.
# - **Declaring the wrong zone.** The stamps are naive local times of the machine that ran pysystemtrade. A wrong zone moves every file's instant and can change several rows, in both directions, even when the count of breaks stays the same.
# - **Reading `pending` as fine at the end of the day.** An order is expected; if it is still pending after the clean-up, it was not created or not filled.
# - **Believing the guard watches all day because it repeats.** The stack handler's guard runs between its methods and not while the owner has the process paused; a session change is seen up to the interval plus the longest method later, and a refusal does not cancel the orders already working at the broker.
# - **Believing a guard from a guess.** The expected paper-account id form is not confirmed until the owner has checked it with the Gateway; an example in a notebook is an example. Account ids stay out of files, issues and commits.
# - **Treating a NaN-only day as a refusal by AFTS3.** Only some versions are refused by the checks that compare the file with the store. A day on which every instrument is missing looks to those checks like a day that has not happened yet; only the freshness check against the clock refuses it, and only after the cutoff.
# - **Reading "no record" as "nothing to check".** pysystemtrade reads no record as a position of 0 and trades from it; `reconcile` does the same. An unrecorded row whose band excludes 0 is an order that has not filled, and an unrecorded row for an instrument you know has traded points to a wrong strategy name or instrument code.
# - **Dropping an instrument from the config of a running strategy.** The hook refuses to run while pysystemtrade holds a band for it, and nothing in pysystemtrade removes the band for you: follow "Retiring an instrument" in the runbook (close the position while the instrument is still in the config, then take it out of the config and retire the entry together), or put the instrument back.
# - **Comparing a paper year with a decades-long backtest.** Same code, different windows: the long-run vol and the slow rules mean something else on a short history.
# - **Reading any of it as advice.**

# %% [markdown]
# ## Recap
#
# - The **paper-account guard** asks the Gateway session which accounts it manages and refuses unless the configured account is among them and every one is a paper account; it refuses **every** account until the owner confirms the **paper-account rule**, and a rule written as a string instead of a tuple is refused as malformed. The guarded entry point checks the **stamp zone**, then the guard, then (for the order generator) the **band age** and the **position check**, before it starts a process; the price update is guarded too and refuses until the rule is confirmed. The stack handler repeats the guard while it runs; on a refusal it stops itself (process control STOP), sends nothing more and exits non-zero, and orders already working at the broker stay working.
# - **Reconciliation** labels each targets file and instrument as `inside`, `break` or `pending`. A row is tested against its band; for an older file an outside position is a break; for the newest file it is a break only when a position newer than the file exists, otherwise pending. No record is a position of 0, as pysystemtrade reads it: such rows are tested like the others, marked `recorded` False and counted as `no record`.
# - The comparison is of **instants**: pysystemtrade's naive local stamps against the file's UTC instant, in the zone you declare; a wrong zone changes statuses.
# - A count line with few breaks can hide rows that are outside their band as `pending`, some of them with no record at all; read the **gap** and the whole table.
# - **Refused, nothing written**: a store whose instruments end on different days, a missing current price, a stale or mismatched targets file, a store older than the clock allows, an order generator whose bands are older than the expected session's cutoff (refused at its start), a recorded position file that cannot be read, is not a whole number of contracts or is dated after now, or strategy positions that do not add up to the contract positions (the position check, refused at the same point), a wrong strategy name, a mixed folder, an instrument dropped from the config while pysystemtrade still holds its band (the hook refuses before it writes anything), a price that is not pysystemtrade's, a targets file made from another config. **Not refused**: a fill missing from both of pysystemtrade's position records (the position check compares the two records with each other, not with the broker); a session cut short or a run during the session (the check compares dates only); a position held in an instrument no file names is only reported, in the footer of `reconcile`.
# - With one to two years of history the **long-run volatility** is an average over the history there is and the **slowest trend rule** has not settled; positions differ from the full-history ones, and a Sharpe ratio over so short a sample has a standard error larger than the assumed ratios of the printed table.
# - Paper before real money; reconcile every day; nothing here is advice.
#
# ## Glossary terms
#
# - **Band age**, **Gap (outside the band)**, **Paper-account rule**, **Position check**, **Reconciliation status**, **Strategy position** (new terms).
# - **Blended volatility**, **Buffer (no-trade zone)**, **Paper-account guard**, **Paper trading**, **Reconciliation**, **Stale data** (existing terms).
#
# ## Further reading
#
# - `docs/runbooks/pst-daily-cycle.md` (the guard, the steps, the failure tables and the evidence list), `docs/spec/spec-pysystemtrade-integration.md` sections 6.7, 6.8 and 13 (C1, C4, C9), and the docstring of `afts3.integrations.pysystemtrade.reconcile` (the time rule and the statuses).
# - `docs/bug-log.md` NOTE-030 and `docs/parity-log.md` PST-004.
# - Previous: [10.3](10_3_the_production_loop.ipynb), *The production loop*. This is the last notebook of the book.

# %%
TMP.cleanup()
