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
# # 10.2 Two systems, one strategy; how to read the parity log
#
# ## Where this comes from
#
# Notebook 10.1 moved AFTS3's *data* into pysystemtrade's layout. This notebook compares the two systems' *answers*. The AFTS3 × pysystemtrade integration includes a **parity harness**: one strategy is configured in AFTS3, an equivalent configuration is built for [pysystemtrade](https://github.com/pst-group/pysystemtrade) (`afts3.integrations.pysystemtrade.pst_config.pst_system_config`), pysystemtrade is run once at a pinned commit on AFTS3's exported data, and each stage of its output is committed as a **parity fixture** in `tests/fixtures/parity/`. AFTS3's tests then compare their own stage outputs with those fixtures, and every difference they find is written down, with a cause and a class, in the **parity log** (`docs/parity-log.md`). This notebook teaches you to read that log, and re-measures each Stage B entry (PST-005 onwards) from the fixtures and from AFTS3's own code.
#
# There is no AFTS chapter behind it: the comparison is new in `afts3`. The notebook does not import pysystemtrade, does not call the sibling checkout, Interactive Brokers or a database. pysystemtrade's numbers come only from the committed fixtures, which are read by path.
#
# | | |
# |---|---|
# | AFTS chapter | none (the stages compared are those of Chapters 3, 5, 7 to 11: volatility, costs, scaling and capping, buffering, combining forecasts, carry) |
# | Original file | none; the comparison is between `afts3` and pysystemtrade, not with the original scripts |
# | `afts3` modules | `afts3.backtest.engine` (the stage functions), `afts3.risk.volatility` (`blended_vol`), `afts3.risk.sizing`, `afts3.forecasts` (`combine_forecasts`, `smoothed_carry`, `ewmac`, `cap`), `afts3.trading.costs`, `afts3.integrations.pysystemtrade.pst_config` (`pst_system_config`), `afts3.integrations.pysystemtrade.export` (`export_csv`) |
# | Recipe ids | none |
# | Bug-log and parity entries | [PST-005](../docs/parity-log.md) onwards (every Stage B entry); [NOTE-001](../docs/bug-log.md) (the cost deflator looks ahead) |
#
# **Both systems are correct implementations of related but not identical choices.** A parity difference is not an error by itself, and the numbers below are on the book's public data, for a handful of instruments: they describe how two programs differ, they are not advice and they do not say that any strategy works.

# %% [markdown]
# ## Why this matters
#
# 1. **Two correct programs can disagree.** If you move a strategy from a backtest to a broker, you will meet a second system with its own conventions. Without a way to sort differences you either panic at every one or ignore them all.
# 2. **Most differences are neither mistakes nor noise.** They have a cause you can find, a size you can measure, and often a setting that removes them. The parity log records exactly that: cause, class, resolution and effect.
# 3. **A difference you cannot explain is the one that matters.** The class `bug` exists for it. Reading the log well means being able to say what a bug would look like, and to judge, from its recorded reasoning, whether an entry is one.
# 4. **Every number here is computed from files you can open.** You can change a setting in your own copy of a function and watch a difference appear or disappear.

# %% [markdown]
# ## Learning objectives
#
# - Say what a parity fixture is, and the three layers in which AFTS3 is compared with it: **end to end** (AFTS3's own data and stages), **stage-isolated** (AFTS3's stage function fed pysystemtrade's upstream output) and **chained** (AFTS3's engine run on pysystemtrade's price, vol and roll rule).
# - Read a tolerance, $|a-b| \le a_{tol} + r_{tol}\,|b|$, and measure a **relative difference**.
# - Take AFTS3's volatility apart into the four things that separate it from pysystemtrade's (PST-005, PST-006, PST-007, PST-016), and close the gap to rounding error by switching them one after another.
# - Tell a **convention** from a **design difference** and say what a **bug** would look like, using the Stage B entries (PST-005 onwards) as the examples.
# - Compute what a **vol floor** (a minimum for the volatility estimate) would do to a position, from the position-sizing formula.
#
# ## Prerequisites
#
# - 01.4 (blended volatility), 03.4 (scaling and capping), 03.5 and 06.3 (buffering and costs), 04.2 (combining forecasts), 10.1 (the data model and the parity entries PST-001 to PST-004).

# %% [markdown]
# ## Intuition first
#
# ### Two surveyors
#
# Two surveyors measure the same field. One walks it with a tape in metres and stops at fences; the other uses a laser in feet and measures from the corner post. Their numbers differ. Neither is wrong, and the difference has *kinds*:
#
# - Part of it is a **choice about the same thing**: metres or feet, rounding at the end or at every step. A conversion removes it. In the parity log this is a **convention**.
# - Part of it is that the two methods are **built differently**: one measures along the fence, the other from a point, so on a field with an odd corner they disagree there and nowhere else. No setting on either instrument removes it. This is a **design difference**.
# - And part of it might be that one of them **misread the dial**. That is a **bug**, and it has a signature: a result that breaks something the system itself promises, on inputs its own data model admits. It is the first thing to ask about, because a conversion that happens to reproduce a misread dial does not turn it into a choice.
#
# The log also has a class for "not looked at yet" (`open`), and a second column, the **resolution**, that says what was done: `configured away` (a setting or a conversion removes it), `tolerated` (it stays and its effect is measured), `fixed in AFTS3` (a test proves the fix) or `kept` (accepted as it is). The class says *what kind of difference it is*; the resolution says *what we did about it*. A convention can be tolerated or configured away; a design difference is usually tolerated or kept, because by definition no local change removes it.
#
# ### Three questions to ask of any difference, in this order
#
# The parity log applies one rule to every entry: ask the questions **in this order** and stop at the first yes. The order matters, because the same difference can pass a later question and still fail an earlier one.
#
# 1. **Does one side contradict itself, or an invariant it states itself, on inputs its own data model admits?** (The risk target, a cap of 20 on forecasts, a position proportional to its forecast, a volatility that leaves out a move the same system's P&L books.) If yes, it is a bug in that side, whatever else is true: a transformation that reproduces the behaviour (a price forward-filled before the vol is measured, say) does not make it a convention. PST-016 is the example.
# 2. **Otherwise, does the difference come from a local choice** (a parameter, an estimator, a conversion, or a treatment or representation of the data) **that, made the other way in one place, reproduces the other system's numbers?** (A different span, a different blend weight, resampling to another calendar, the way a data set happens to end.) It does not matter whether either system offers a setting for it: the notebook's ladder and the parity tests' stage-isolated checks show the switch. If yes, it is a convention. PST-009 is a convention of this kind: what causes it is how AFTS3's own data end, not a structure of either program.
# 3. **Otherwise, does the difference follow a structure that runs through a program**, such as a calendar every stage uses or a weighting scheme across instruments, **so that no local change reproduces it?** If it appears and vanishes with that structure, it is a design difference. PST-007 and PST-014 are the examples.
#
# If a difference has not been measured, or the decision has not been taken, the log keeps it as `open`.
#
# The rest of the notebook applies these questions to every Stage B entry. First the set-up: imports, the paths of the fixtures, and a few small helpers.

# %%
import json
import tempfile
from dataclasses import replace
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import display

import afts3
from afts3.analytics.returns import perc_returns
from afts3.backtest.engine import (
    build_universe,
    compute_forecasts,
    compute_positions,
    compute_returns,
    manage_positions,
    prepare_inputs,
    run_backtest,
)
from afts3.config.models import StrategyConfig
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.combine import combine_forecasts
from afts3.forecasts.rules.carry import annualised_carry, smoothed_carry
from afts3.forecasts.rules.trend import ewmac
from afts3.forecasts.scaling import CARRY_SCALAR, EWMAC_SCALARS, cap, get_fdm
from afts3.integrations.pysystemtrade.export import export_csv
from afts3.integrations.pysystemtrade.pst_config import pst_system_config
from afts3.risk.sizing import average_position
from afts3.risk.volatility import VolEstimate, blended_vol
from afts3.timeseries import align_to_index
from afts3.trading.costs import historic_costs

REPO_ROOT = Path(afts3.__file__).resolve().parents[2]
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "parity"
PARITY_LOG = REPO_ROOT / "docs" / "parity-log.md"
CASES = ("p1-ewmac", "p2-ch11")
HAVE = all((FIXTURES / case / "meta.json").exists() for case in CASES)
if not HAVE:
    print("the parity fixtures were not found in this checkout; every comparison below is skipped")

repo = ParquetRepository()
DEFAULT_RTOL, DEFAULT_ATOL = 1e-9, 1e-9  # the parity tests' default bound (tests/parity/tolerances.py)


def read_meta(case: str) -> dict:
    """The `meta.json` of a parity case: method and units of every stage, and both configs."""
    return json.loads((FIXTURES / case / "meta.json").read_text())


def pst_frame(case: str, code: str, stage: str) -> pd.DataFrame:
    """pysystemtrade's output of one stage for one instrument, read as a table of floats."""
    frame = pd.read_parquet(FIXTURES / case / code / f"{stage}.parquet").set_index("date")
    frame.index = pd.DatetimeIndex(frame.index).as_unit("ns")
    frame.index.name = None
    return frame.astype(float)


def pst(case: str, code: str, stage: str) -> pd.Series:
    """pysystemtrade's stage output as a series (the `pnl` stage has columns: use `pst_frame`)."""
    return pst_frame(case, code, stage)["value"]


def compare(a: pd.Series, b: pd.Series, rtol: float = DEFAULT_RTOL, atol: float = DEFAULT_ATOL) -> dict:
    """How AFTS3's series `a` compares with pysystemtrade's `b` on the dates both have.

    A pair of values passes when |a - b| <= atol + rtol * |b| (the rule of the parity tests).
    """
    dates = a.index.intersection(b.index)
    a, b = a.reindex(dates), b.reindex(dates)
    both = a.notna() & b.notna()
    diff = (a - b).abs()[both]
    rel = (diff / b.abs()[both]).replace([np.inf], np.nan)
    one_sided = a.isna() ^ b.isna()
    zero_against_nan = one_sided & (a.fillna(0.0) == 0.0) & (b.fillna(0.0) == 0.0)
    outside = diff > atol + rtol * b.abs()[both]
    return {
        "dates in both": len(dates),
        "compared": int(both.sum()),
        "outside the bound": int(outside.sum()),
        "NaN on one side": int(one_sided.sum()),
        "of which 0 against NaN": int(zero_against_nan.sum()),
        "largest absolute": float(diff.max()),
        "largest relative": float(rel.max()),
        "median relative": float(rel.median()),
        "worst date": rel.idxmax().date() if rel.notna().any() else None,
    }


# %% [markdown]
# ### The log as a file
#
# The summary table at the top of `docs/parity-log.md` lists every entry with its stage, class and resolution. We read it from the file instead of copying it, so that what you see is what the log says today.

# %%
def log_summary() -> pd.DataFrame:
    """The summary table of the parity log, one row per entry."""
    rows = []
    for line in PARITY_LOG.read_text().splitlines():
        if line.startswith("| PST-"):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return pd.DataFrame(rows, columns=["ID", "stage / case", "class", "resolution"]).set_index("ID")


if PARITY_LOG.exists():
    summary = log_summary()
    stage_b = summary.loc["PST-005":]
    display(stage_b)
    print("classes among the Stage B entries:", stage_b["class"].value_counts().to_dict())
    print("resolutions among the Stage B entries:", stage_b["resolution"].value_counts().to_dict())
    print("entries of the log classed as a bug:", int(summary["class"].str.startswith("bug").sum()))
else:
    print("docs/parity-log.md not found in this checkout; skipping the summary")

# %% [markdown]
# **Read the table.** Each row is one measured difference: where it shows (`stage / case`), what kind it is (`class`) and what was done (`resolution`). The two printed counts say how the Stage B entries split between the classes and the resolutions, and the last line counts the entries whose class starts with `bug`. Read that count as a finding about *these* cases, found by looking, not as a proof about others; the class of an entry reflects the reasoning recorded in it, and the owner confirms the classes. Later in the notebook we say what a bug entry would have to look like, and which entries to apply that test to.

# %% [markdown]
# ## The maths, explained
#
# ### How a comparison is judged
#
# For each stage the tests take the two series on the dates both have, and a pair of values $(a_t, b_t)$ (AFTS3's and pysystemtrade's) passes when
#
# $$|a_t - b_t| \;\le\; a_{tol} + r_{tol}\,|b_t|$$
#
# - $a_t$, $b_t$: the value of AFTS3 and of pysystemtrade on date $t$;
# - $a_{tol}$: an **absolute tolerance**, in the stage's own units (contracts, forecast points, percent of capital);
# - $r_{tol}$: a **relative tolerance**, a share of the pysystemtrade value;
# - the default is $10^{-9}$ for both: the two systems must agree to rounding. A wider bound is allowed only where a parity-log entry explains the difference, and the bound is the measured largest difference, rounded up (`tests/parity/tolerances.py`).
#
# The **relative difference** is $|a_t - b_t| / |b_t|$: a share of pysystemtrade's value (0.1 is ten percent). It is undefined where $b_t = 0$, so those dates are left out of its median and maximum.
#
# ### The three layers
#
# - **End to end.** AFTS3's engine runs on AFTS3's own data and each of its stages is compared with the same-named stage of pysystemtrade. A difference in an early stage (the volatility) carries into every later stage, so after the volatility *every* end-to-end comparison differs; the later stages' own formulas are hidden under that inherited difference.
# - **Stage-isolated.** AFTS3's stage function is fed **pysystemtrade's upstream output** instead of AFTS3's own (named `<stage>.from_<inputs>` in the tests). A formula difference then shows by itself, and an equal formula shows as equal even when the upstream stages differ.
# - **Chained.** AFTS3's engine stages (`compute_forecasts`, `compute_positions`, `manage_positions`) run in sequence on **pysystemtrade's price, vol and roll rule**. This checks the chain from the combined forecast to the buffered position (`pnl` is checked stage-isolated only, on pysystemtrade's buffered position and deflator): if the stage formulas and their wiring agree, the chained result equals pysystemtrade's except where a logged entry says otherwise. We run it in section 5.
#
# ### Volatility, in the two systems' words
#
# Let $A_t$ be the adjusted price and $P_t$ the current price on day $t$. AFTS3 follows the book (01.4):
#
# $$r_t = \frac{A_t - A_{t-1}}{P_{t-1}},\qquad \sigma^{fast}_t = \text{EWMA std of } r \text{ (span 32)},\qquad \bar\sigma_t = \text{mean of the last 2560 values of } \sigma^{fast},\qquad \sigma_t = 0.3\,\bar\sigma_t + 0.7\,\sigma^{fast}_t$$
#
# and converts to price points with today's price, $\sigma_t P_t$. pysystemtrade takes $r_t = A_t - A_{t-1}$ directly (price points, no division by a price), the same EWMA standard deviation of span 32, and replaces the *rolling mean* $\bar\sigma_t$ with an *EWMA* of the same history, with span 2560 (ten years of 256 business days), with the same weights 0.3 and 0.7. It also works on a **business-day index**: every Monday-to-Friday date, with a NaN price on a day without a price, where AFTS3 keeps each instrument's own price dates. There is a fourth thing, which is not a choice: pysystemtrade's price difference is NaN on a day without a price *and on the next day*, so the move across the gap never enters its estimate, while its own P&L forward-fills the price and books that move. Those are four things; each is an entry of the parity log, and the notebook switches them one after another.
#
# ### Position size, and where a floor would act
#
# Position size in contracts, for one instrument with its forecast $f_t$ (average absolute value 10):
#
# $$N_t \;=\; \frac{f_t}{10}\cdot\frac{K\,\tau\,\text{IDM}\,w}{M\,X_t\,\sigma_t\,16}$$
#
# - $K$: capital; $\tau$: the risk target as a yearly share of capital; IDM and $w$: the instrument diversification multiplier and the instrument weight (03.6, 02.1);
# - $M$: the contract multiplier (money per price point per contract); $X_t$: the FX rate to the base currency;
# - $\sigma_t$: the **daily** standard deviation of price changes, in price points (the fixtures' `vol`), and 16 is $\sqrt{256}$, which turns it into a yearly figure;
# - the whole thing is the *average position* (the position at an average forecast of 10, 01.5) times $f_t/10$.
#
# What it means for a trader: the position is inversely proportional to the volatility estimate. When the estimate is unusually small, the position is large. A **vol floor** is a minimum $F$ for the estimate, $\tilde\sigma_t = \max(\sigma_t, F)$: it stops the position from growing without limit in a flat market. pysystemtrade's `mixed_vol_calc` has such a minimum, `vol_abs_min`, and the parity config sets it to zero so that no flooring happens, as in AFTS3, which has none. We come back to it with a position in hand.

# %% [markdown]
# ## Build it yourself: reading the log entry by entry
#
# ### 1. What the fixtures hold
#
# `tests/fixtures/parity/<case>/` holds one folder per instrument with a Parquet file per pysystemtrade stage (`vol`, `forecast_raw_<rule>`, `forecast_<rule>`, `combined_forecast`, `position`, `buffered_position`, `pnl`), and a `meta.json` that records the method and the units of each stage, the pysystemtrade commit, and both configurations. There are two cases: `p1-ewmac` (one instrument, one trend rule, no buffering) and `p2-ch11` (two instruments, three trend rules and four carry rules, buffering on: the setup of notebook 04.2).

# %%
RUNS = {}


class Run:
    """AFTS3's stages for one parity case, recomputed with the engine's public stage functions."""


def run_afts3(case: str) -> Run:
    run = Run()
    run.config = StrategyConfig.model_validate(read_meta(case)["config"]["afts3"])
    run.inputs = prepare_inputs(run.config, repo)
    universe = build_universe(run.config, run.inputs)
    run.forecasts = compute_forecasts(run.config, run.inputs, universe)
    run.positions = compute_positions(run.config, run.inputs, run.forecasts)
    run.held = manage_positions(run.config, run.inputs, run.positions)
    run.returns = compute_returns(run.config, run.inputs, run.held)
    return run


if HAVE:
    RUNS = {case: run_afts3(case) for case in CASES}
    meta1 = read_meta("p1-ewmac")
    display(
        pd.DataFrame(
            {stage: {"pysystemtrade method": info["method"]} for stage, info in meta1["stages"].items()}
        ).T
    )
    print("vol units:", meta1["stages"]["vol"]["units"])
    print("pnl units:", meta1["stages"]["pnl"]["units"])
    print("pysystemtrade commit of the fixtures:", meta1["pysystemtrade_commit"])
    rows = {}
    for case in CASES:
        for code, item in RUNS[case].inputs.items():
            vol = pst(case, code, "vol")
            rows[(case, code)] = {
                "AFTS3 price rows": len(item.adjusted),
                "pysystemtrade rows": len(vol),
                "first": vol.index[0].date(),
                "last": vol.index[-1].date(),
            }
    display(pd.DataFrame(rows).T)

# %% [markdown]
# **Read the tables.** The first table is the map from a stage to the pysystemtrade method that produced it: every fixture is a stage output of the real program, not a re-implementation. The printed units matter: pysystemtrade's volatility is in *price points per day*, and its P&L in *percent of capital per day*, so AFTS3's numbers must be converted into the same units before anything is compared. The last table has the first visible difference between the systems: pysystemtrade has more rows than AFTS3 has price dates for every instrument. Section 3 explains the extra rows.
#
# **The case configs.** The fixture's `meta.json` carries AFTS3's own configuration (`StrategyConfig`), which we validated above to recompute AFTS3's side. Its pysystemtrade counterpart is built by `pst_system_config`, and we read that in the library-way section.

# %% [markdown]
# ### 2. One comparison, end to end: the volatility (PST-005)
#
# The volatility is the first stage and the one every later stage inherits. Here is the end-to-end comparison: AFTS3's `VolEstimate.daily_price_terms()` (price points per day) against pysystemtrade's `vol` fixture, with the statistics of `compare`.

# %%
HEADLINE = {}  # entry -> (what this notebook measured, value), filled as we go

if HAVE:
    rows = {}
    for case, code in [("p1-ewmac", "SP500_micro"), ("p2-ch11", "SP500_micro"), ("p2-ch11", "GAS_US")]:
        own = RUNS[case].inputs[code].vol.daily_price_terms()
        rows[(case, code)] = compare(own, pst(case, code, "vol"))
    display(pd.DataFrame(rows).T)
    HEADLINE["PST-005"] = ("largest relative difference of the vol, end to end (SP500_micro)", rows[("p1-ewmac", "SP500_micro")]["largest relative"])

    own = RUNS["p1-ewmac"].inputs["SP500_micro"].vol.daily_price_terms()
    relative = ((own - pst("p1-ewmac", "SP500_micro", "vol")).abs() / pst("p1-ewmac", "SP500_micro", "vol")).dropna()
    fig, ax = plt.subplots(figsize=(9, 3.6))
    relative.plot(ax=ax, linewidth=0.7)
    ax.set_ylabel("|AFTS3 - pysystemtrade| / pysystemtrade")
    ax.set_title("Relative difference of the volatility, SP500_micro (end to end)")
    plt.tight_layout()
    plt.show()

# %% [markdown]
# **What is measured.** On every compared date AFTS3's vol is outside the default bound: the `outside the bound` column equals the `compared` column. The median relative difference and the largest are printed; the largest falls on the date shown in `worst date`, which is the Friday after a US holiday, and the plot shows the same pattern as a set of isolated spikes over a baseline that does not go to zero. So there are at least two different things in this one difference: a *baseline* that is always there, and *spikes* at particular dates. The next section takes them apart.
#
# The same two numbers appear for SP500_micro in both cases, as they must: the vol stage does not depend on the rules or the buffering.

# %% [markdown]
# ### 3. Taking the volatility apart (PST-005, PST-006, PST-007, PST-016)
#
# Four things separate the vol estimates, each an entry of the log:
#
# - **PST-005 (convention): the returns.** AFTS3 estimates the volatility of *percentage returns* and converts it to price points with today's price; pysystemtrade estimates the volatility of *price differences* directly. The log's reading of the cause: pysystemtrade has percentage returns too, but its vol must be in price points downstream (the trend rule divides by it, the sizing divides it by a price and multiplies it back), so a setting cannot swap its returns.
# - **PST-006 (convention): the long-run part.** A rolling mean of the last 2560 values in AFTS3, an EWMA with span 2560 in pysystemtrade.
# - **PST-007 (design difference): the index.** pysystemtrade's stages live on a business-day index; AFTS3 keeps each instrument's own price dates. On its own, this is a calendar with extra rows.
# - **PST-016 (the log's class for it is `bug in pysystemtrade`): the move after a gap.** On a business day without a price pysystemtrade's price is NaN, so its price difference is NaN there and on the next day, and the move across the gap never enters its vol; its P&L forward-fills the price and books that move. The class rests on an inconsistency *inside one system*, not on a difference between two (see section 8).
#
# To measure each, we need AFTS3's estimator with each choice switchable. This is a copy of the formulas of the maths section (a few lines); first we check that with all choices at AFTS3's values it reproduces the library's `blended_vol` exactly.

# %%
def vol_variant(adjusted, current, *, perc=True, longrun="rolling", bday="off", weight=0.3):
    """Blended daily vol in price points, with each of the three choices switchable.

    perc: percentage returns (AFTS3) or price differences (pysystemtrade);
    longrun: "rolling" mean of 2560 values (AFTS3) or "ewma" of span 2560 (pysystemtrade);
    bday: "off" (AFTS3's own dates), "filled" (a business-day index with the price forward-filled over a
        day without a price, as pysystemtrade's P&L uses it) or "nan" (the business-day index with a NaN
        price on such a day, as pysystemtrade's vol uses it);
    weight: the weight of the long-run part (0.3 in both systems).
    """
    if bday != "off":
        adjusted, current = adjusted.resample("1B").last(), current.resample("1B").last()
        if bday == "filled":
            adjusted, current = adjusted.ffill(), current.ffill()
    returns = adjusted.diff()
    if perc:
        returns = returns / current.shift(1)
    fast = returns.ewm(span=32).std()
    if longrun == "rolling":
        slow = fast.rolling(2560, min_periods=1).mean()
    else:
        slow = fast.ewm(span=2560).mean()
    blended = weight * slow + (1 - weight) * fast
    return blended * current if perc else blended


if HAVE:
    item = RUNS["p1-ewmac"].inputs["SP500_micro"]
    print(
        "the copy at AFTS3's choices against blended_vol, largest relative difference:",
        compare(vol_variant(item.adjusted, item.current), item.vol.daily_price_terms())["largest relative"],
    )
    print("a library call with only the returns switched, for reference: use_perc_returns=False")
    library_switched = blended_vol(item.adjusted, item.current, use_perc_returns=False).daily_price_terms()
    print(
        "the copy with perc=False against it, largest relative difference:",
        compare(vol_variant(item.adjusted, item.current, perc=False), library_switched)["largest relative"],
    )

# %% [markdown]
# **What is measured.** The copy reproduces `blended_vol` at AFTS3's choices, and with only the returns switched it reproduces `blended_vol(..., use_perc_returns=False)`, so `vol_variant` is the library's estimator with the switches exposed, not a different one. Now the two tables the log's entries rest on. *Only this switch*: one choice moved to pysystemtrade's, the other two left at AFTS3's. *Cumulative*: the switches added one after another. Each cell is the relative difference from pysystemtrade's `vol` on the dates both have.

# %%
VARIANTS_ONE = {
    "AFTS3 as it is": {},
    "only: price differences (PST-005)": {"perc": False},
    "only: business-day index, price filled (PST-007)": {"bday": "filled"},
    "only: EWMA long run (PST-006)": {"longrun": "ewma"},
}
VARIANTS_CUM = {
    "cumulative: + price differences (PST-005)": {"perc": False},
    "cumulative: + EWMA long run (PST-006)": {"perc": False, "longrun": "ewma"},
    "cumulative: + business-day index, price filled (PST-007)": {"perc": False, "longrun": "ewma", "bday": "filled"},
    "cumulative: + NaN price on a day without one (PST-016)": {"perc": False, "longrun": "ewma", "bday": "nan"},
}
LADDER_PAIRS = [("p1-ewmac", "SP500_micro"), ("p2-ch11", "GAS_US")]

if HAVE:
    table = {}
    for case, code in LADDER_PAIRS:
        item = RUNS[case].inputs[code]
        target = pst(case, code, "vol")
        for label, switches in {**VARIANTS_ONE, **VARIANTS_CUM}.items():
            result = compare(vol_variant(item.adjusted, item.current, **switches), target)
            table[(label, code)] = {"median": result["median relative"], "largest": result["largest relative"], "outside the bound": result["outside the bound"]}
    ladder = pd.DataFrame(
        {
            f"{code}: {stat}": {label: table[(label, code)][stat] for label in {**VARIANTS_ONE, **VARIANTS_CUM}}
            for _, code in LADDER_PAIRS
            for stat in ("median", "largest", "outside the bound")
        }
    )
    display(ladder)
    last = "cumulative: + NaN price on a day without one (PST-016)"
    filled = "cumulative: + business-day index, price filled (PST-007)"
    HEADLINE["PST-006"] = ("largest relative difference left after all four switches (SP500_micro)", table[(last, "SP500_micro")]["largest"])
    HEADLINE["PST-007"] = ("median relative difference with the index and a filled price (SP500_micro)", table[(filled, "SP500_micro")]["median"])
    HEADLINE["PST-016"] = ("largest relative difference of pysystemtrade's own estimator on a filled price (SP500_micro)", table[(filled, "SP500_micro")]["largest"])

# %% [markdown]
# **What is measured.** Read the `AFTS3 as it is` row first: it is the end-to-end difference of section 2. The `only` rows show that no single switch closes the gap, and the cumulative rows show how it closes: after the returns switch the median drops a lot (PST-005 is the baseline of the difference), the long-run switch and the filled business-day index change the median little and the largest values somewhat (PST-006, PST-007), and the last switch, leaving the price NaN on a day without one, brings both to the size of floating-point rounding: the `largest` of the last row is printed, and its `outside the bound` count is zero for both instruments. So these four things are the *whole* difference between the two volatility estimates on these data: there is no fifth thing in it. That is the strongest kind of evidence a log entry can have: switching its cause off reproduces the other system.
#
# The row before the last is also informative by itself: it is pysystemtrade's own estimator (price differences, EWMA long run) rebuilt on the price *as its P&L uses it*, forward-filled over the gaps. Its distance from pysystemtrade's actual `vol` is the size of PST-016 on its own: most dates are nearly equal and the largest values sit on the days after a gap.
#
# **Why the order of the table matters, and what it does not tell.** The entries' effects are not additive: the cumulative rows depend on the order of the switches, and the `only` rows depend on the other choices being left at AFTS3's values. What the table supports is the *set* of causes. It does not support an exact split of "how much each contributes".
#
# **One post-holiday move, in two places.** The worst date of section 2 is the Friday after a US holiday. AFTS3 has no row for the holiday itself, so its price change on the Friday spans two business days. pysystemtrade's price is NaN on the holiday, so its price difference is NaN on the holiday *and on the Friday*: that move never enters its volatility. Its P&L, however, forward-fills the price. The table puts the two side by side with pysystemtrade's own gross P&L from the fixture and a recomputation of it from the held position and the forward-filled price.

# %%
if HAVE:
    item = RUNS["p1-ewmac"].inputs["SP500_micro"]
    worst = pd.Timestamp(compare(item.vol.daily_price_terms(), pst("p1-ewmac", "SP500_micro", "vol"))["worst date"])
    days = pd.date_range(worst - pd.Timedelta(days=3), worst + pd.Timedelta(days=4), freq="B")
    business_price = item.adjusted.resample("1B").last()
    around = pd.DataFrame(
        {
            "price (AFTS3 dates)": item.adjusted.reindex(days),
            "price (business-day index)": business_price.reindex(days),
            "change, AFTS3": item.adjusted.diff().reindex(days),
            "change, pysystemtrade": business_price.diff().reindex(days),
            "vol, AFTS3": item.vol.daily_price_terms().reindex(days),
            "vol, pysystemtrade": pst("p1-ewmac", "SP500_micro", "vol").reindex(days),
        }
    )
    display(around.round(3))
    extra = {}
    for case in CASES:
        for code, it in RUNS[case].inputs.items():
            extra[(case, code)] = {
                "business days without an AFTS3 price": len(pst(case, code, "vol").index.difference(it.adjusted.index)),
                "AFTS3 dates not in pysystemtrade's index": len(it.adjusted.index.difference(pst(case, code, "vol").index)),
            }
    display(pd.DataFrame(extra).T)
    held_p1 = pst("p1-ewmac", "SP500_micro", "buffered_position")
    filled_price = business_price.ffill()
    booked = 100.0 * held_p1.shift(1) * filled_price.diff() * item.multiplier * align_to_index(item.fx, business_price.index) / RUNS["p1-ewmac"].config.capital
    move = pd.DataFrame(
        {
            "price change in the vol's input (NaN gap)": business_price.diff(),
            "price change in the P&L (forward-filled)": filled_price.diff(),
            "pysystemtrade gross P&L (% of capital)": pst_frame("p1-ewmac", "SP500_micro", "pnl")["gross"],
            "recomputed from the held position": booked,
        }
    ).reindex(days)
    display(move.round(4))

# %% [markdown]
# **What is measured.** The row of the holiday exists only in the business-day column (its AFTS3 price is NaN there, since AFTS3 has no such date), and the Friday's `change, pysystemtrade` is NaN while AFTS3's change is the whole two-day move. In the last table the same Friday has a NaN in the vol's input but a real move in the P&L's input, and the gross P&L that pysystemtrade booked is the one recomputed from the held position and the forward-filled price (the two columns agree): pysystemtrade earned the move and never measured it in its risk estimate. The second table counts the business days AFTS3 has no price on, and shows that every AFTS3 date is also a pysystemtrade date: the business-day index is a superset of AFTS3's dates.
#
# **Why PST-007 is a design difference, PST-005 and PST-006 conventions, and PST-016 the odd one out.** The reasoning, rather than the label, is what to take away. For the returns (PST-005) and the long-run part (PST-006) there is a *parameter-like choice* that both systems could have made either way: the cumulative table shows that changing the choice in AFTS3's own copy gives pysystemtrade's numbers. For the index (PST-007) pysystemtrade's whole pipeline is **built around** a business-day calendar: every stage is resampled to it, the EWMAs count a missing row as elapsed time, the system trades on those days too. AFTS3's pipeline is built around each instrument's own dates. No local change moves one calendar to the other, so the difference is structural, and the log keeps the difference (`kept`) and compares stage by stage on a common footing instead (pysystemtrade's business-day price fed to AFTS3's functions, `pst_daily_price` below). PST-016 is decided by the first question, before the others are reached, because the calendar is not in question: given pysystemtrade's own calendar, its vol and its P&L treat the same gap in two incompatible ways. That is the log's ground for its class; it is a statement about pysystemtrade compared with itself, which AFTS3's own data can show but which is not a choice that AFTS3 and pysystemtrade made differently. The ladder's filled-price row reproduces the move in pysystemtrade's vol, but a transformation that reproduces a bug does not make it a convention.

# %% [markdown]
# ### 4. Forecasts: what agrees, and the two entries that remain (PST-008, PST-013)
#
# After the vol, every end-to-end stage is skipped by the tests (the difference is inherited), so the formulas of the forecast stages are compared stage-isolated. We need pysystemtrade's business-day price and a view of AFTS3's inputs that uses pysystemtrade's price and vol, the same device the tests use.

# %%
def pst_daily_price(adjusted: pd.Series) -> pd.Series:
    """pysystemtrade's daily price of an exported adjusted price: `resample("1B").last()` (PST-007)."""
    return adjusted.resample("1B").last()


def pst_view(case: str, code: str, vol: pd.Series | None = None):
    """AFTS3's inputs for `code` with pysystemtrade's daily price and (by default) its vol.

    The vol is a daily price-point `VolEstimate`; the average position is AFTS3's
    `average_position` on it, on the business-day index. Pass `vol` to use another series.
    """
    run, item = RUNS[case], RUNS[case].inputs[code]
    price = pst_daily_price(item.adjusted)
    vol_series = pst(case, code, "vol") if vol is None else vol
    estimate = VolEstimate(vol_series, price, use_perc_returns=False, annualised=False)
    fx = align_to_index(item.fx, price.index)
    weight = run.config.instruments[code].weight
    average = average_position(run.config.capital, run.config.risk_target, run.config.idm, weight, fx, item.multiplier, estimate)
    return replace(item, adjusted=price, current=price, fx=fx, vol=estimate, average_position=average)


def rule_scalar(variation: str) -> float:
    """The forecast scalar of a pysystemtrade variation name such as `ewmac16_64` or `carry5`."""
    if variation.startswith("ewmac"):
        return float(EWMAC_SCALARS[int(variation.removeprefix("ewmac").split("_")[0])])
    return float(CARRY_SCALAR)


if HAVE:
    rows = {}
    for case in CASES:
        for code in RUNS[case].inputs:
            view = pst_view(case, code)
            for name in read_meta(case)["rules"]:
                capped = cap(pst(case, code, f"forecast_raw_{name}") * rule_scalar(name))
                row = {"scalar and cap": compare(capped, pst(case, code, f"forecast_{name}"))["largest absolute"]}
                if name.startswith("ewmac"):
                    fast = int(name.removeprefix("ewmac").split("_")[0])
                    raw = ewmac(view.adjusted, fast, 4 * fast) / view.vol.daily_price_terms()
                    row["EWMAC from pysystemtrade's price and vol"] = compare(raw, pst(case, code, f"forecast_raw_{name}"))["largest absolute"]
                rows[(case, code, name)] = row
    agree = pd.DataFrame(rows).T
    display(agree)

# %% [markdown]
# **What is measured.** This is what *agreement* looks like. For every rule, instrument and case the forecast scalar and the cap of AFTS3 applied to pysystemtrade's raw forecast reproduce pysystemtrade's capped forecast to rounding (the first column), and AFTS3's EWMAC function fed pysystemtrade's business-day price and pysystemtrade's vol reproduces pysystemtrade's raw EWMAC forecast to rounding (the second column; carry rules have no entry there because carry is the subject of PST-013 below). These stages have no parity entry because there is no difference to log: the largest numbers in the table are rounding.
#
# **PST-008: the first two days.** A combined forecast is the weighted average of the capped forecasts, times the FDM, capped again (04.2). On the first two business days of an instrument there is no capped forecast at all, and the two systems write different things there.

# %%
def isolated_combined(case: str, code: str) -> pd.Series:
    """AFTS3's `combine_forecasts` on pysystemtrade's capped forecasts."""
    config = RUNS[case].config
    forecasts = [pst(case, code, f"forecast_{name}") for name in read_meta(case)["rules"]]
    weights = None
    if config.rules[0].weight is not None:
        weights = [float(rule.weight) for rule in config.rules]
    fdm = get_fdm(len(config.rules), config.fdm_table) if config.fdm == "auto" else float(config.fdm)
    return combine_forecasts(forecasts, weights, fdm)


if HAVE:
    rows = {}
    for case in CASES:
        for code in RUNS[case].inputs:
            result = compare(isolated_combined(case, code), pst(case, code, "combined_forecast"))
            rows[(case, code)] = {key: result[key] for key in ("dates in both", "outside the bound", "NaN on one side", "of which 0 against NaN", "largest absolute")}
    display(pd.DataFrame(rows).T)
    code = "SP500_micro"
    first_rows = pd.DataFrame(
        {"AFTS3 combine_forecasts": isolated_combined("p1-ewmac", code), "pysystemtrade": pst("p1-ewmac", code, "combined_forecast")}
    ).head(4)
    display(first_rows)
    HEADLINE["PST-008"] = ("dates with NaN against 0 in the combined forecast (SP500_micro, p1-ewmac)", int(rows[("p1-ewmac", "SP500_micro")]["of which 0 against NaN"]))

# %% [markdown]
# **What is measured.** On every date except the first rows, AFTS3's combination of pysystemtrade's forecasts equals pysystemtrade's combined forecast (`outside the bound` is zero, and the `largest absolute` is rounding). The rows that differ are the dates with a NaN on one side only, and all of them are a NaN against an exact 0 (the column `of which 0 against NaN` equals the one before it). The listing of the first rows shows the two conventions side by side: pysystemtrade sums the weighted forecasts and a sum of nothing is 0; AFTS3 averages the rules *present* on a row and gives NaN when none is. The log classes this as a convention and tolerates it, and the effect is nil: the volatility is NaN on those days too, so both positions are NaN or zero there anyway.
#
# **PST-013: carry, missing and zero rolls.** Carry is four of the seven rules of `p2-ch11`, and it is the one place where a forecast formula's *behaviour* differs. The carry table has rows without an annualised roll (the carry contract has no price) and rows with a zero roll. AFTS3 forward-fills the roll and the vol and divides; pysystemtrade leaves those rows out, turns a zero roll into NaN, and smooths over the gaps. The check below is done two ways. First AFTS3's `smoothed_carry` is fed pysystemtrade's vol and the **whole** carry table. Then it is fed the carry table **without the rows pysystemtrade drops** (a row with no annualised roll, and a row with a zero roll). If the formula is the same and only those rows differ, the second must be exact.

# %%
CARRY_SPANS = (5, 20, 60, 120)


def pst_kept_rolls(carry: pd.DataFrame) -> pd.DataFrame:
    """The carry table without the rows pysystemtrade leaves out: no annualised roll, or a zero roll."""
    annual = annualised_carry(carry)
    roll = carry["price"] - carry["carry"]
    return carry[annual.notna() & np.isfinite(annual) & (roll != 0)]


if HAVE:
    rows = {}
    for code in RUNS["p2-ch11"].inputs:
        item = RUNS["p2-ch11"].inputs[code]
        view = pst_view("p2-ch11", code)
        roll = annualised_carry(item.carry)
        kept = pst_kept_rolls(item.carry)
        counts = {"carry rows": len(roll), "rows with no annualised roll": int(roll.isna().sum()), "rows with a zero roll": int((roll == 0).sum()), "rows pysystemtrade drops": len(roll) - len(kept)}
        for span in CARRY_SPANS:
            target = pst("p2-ch11", code, f"forecast_raw_carry{span}")
            as_is = compare(smoothed_carry(item.carry, view.vol, span), target)
            filtered = compare(smoothed_carry(kept, view.vol, span), target)
            rows[(code, span)] = {**counts, "whole table: dates outside the bound": as_is["outside the bound"], "whole table: largest absolute": as_is["largest absolute"], "kept rows: dates compared": filtered["compared"], "kept rows: dates outside the bound": filtered["outside the bound"], "kept rows: largest absolute": filtered["largest absolute"]}
    carry_table = pd.DataFrame(rows).T
    display(carry_table)
    HEADLINE["PST-013"] = ("largest absolute difference of raw carry before the scalar, whole table (GAS_US)", float(carry_table.loc["GAS_US", "whole table: largest absolute"].max()))

# %% [markdown]
# **What is measured.** The first columns count, in the carry table, the rows without an annualised roll, the rows with a zero roll and the rows pysystemtrade drops: a large share of the table for both instruments (the log's reading of the cause: nearly all are rows where the carry contract has no price). On the whole table AFTS3's formula differs from pysystemtrade's on a large share of the dates, by a largest absolute difference (before the carry scalar, in raw units) that is far from rounding and bigger for GAS_US than for SP500_micro. Fed the kept rows only, the *same* AFTS3 function equals pysystemtrade's raw carry to rounding for every span and both instruments, with no date outside the bound. So the carry formula and its smoothing are the same, and what differs is **which rows count**: that is PST-013, and its effect is the whole-table difference above.
#
# **Which of the two is closer to the market?** The log does not settle it, and neither do we. A forward-filled roll repeats a stale value, and leaving the row out gives the last observed rolls more weight as time passes; both are defensible, which is what makes this a convention. What the log adds, after the scalar and the cap, is that the carry forecasts differ by more than a point on a share of the dates and change sign on some (PST-013), so on a carry-heavy configuration like `p2-ch11` this convention can matter even though the formula is the same. The smoothing decay is the same in both systems (the `smooth_days = (span - 1)/2` of BUG-004), which the exact result confirms.

# %% [markdown]
# ### 5. Sizing: a convention and a design difference (PST-009, PST-014)
#
# Position sizing, stage-isolated: AFTS3's `compute_positions` on pysystemtrade's combined forecast, with AFTS3's average position computed on pysystemtrade's vol. If the formulas agree, the positions must be equal.

# %%
def isolated_position(case: str, code: str, forecast: pd.Series | None = None, vol: pd.Series | None = None) -> pd.Series:
    """AFTS3's `compute_positions` on pysystemtrade's combined forecast and vol (or the ones given)."""
    combined = pst(case, code, "combined_forecast") if forecast is None else forecast
    view = pst_view(case, code, vol)
    return compute_positions(RUNS[case].config, {code: view}, {code: combined})[code]


if HAVE:
    rows, ratios = {}, {}
    for case in CASES:
        for code in RUNS[case].inputs:
            ours, theirs = isolated_position(case, code), pst(case, code, "position")
            result = compare(ours, theirs)
            ratio = (theirs / ours).replace([np.inf, -np.inf], np.nan).dropna()
            off = ratio[(ratio - 1).abs() > 1e-9]
            ratios[(case, code)] = ratio
            rows[(case, code)] = {
                "outside the bound": result["outside the bound"],
                "largest absolute (contracts)": result["largest absolute"],
                "dates where the ratio is not 1": len(off),
                "first": off.index.min().date() if len(off) else None,
                "last": off.index.max().date() if len(off) else None,
            }
    display(pd.DataFrame(rows).T)

# %% [markdown]
# **What is measured.** GAS_US is equal in both cases (the largest difference is rounding), so the sizing formula is the same. SP500_micro differs, in two different ways. In `p1-ewmac` it differs on a handful of dates at the very end of the sample. In `p2-ch11` it differs on a few thousand dates, which start at the instrument's first position. Each is a separate entry.
#
# **PST-009: after the multiple prices end.** pysystemtrade sizes a position from the multiple prices' `PRICE` as well as from the vol, joins the two with an inner join, and forward-fills the result onto the forecast's dates. When the multiple prices stop before the adjusted prices do, the last scalar is held. Do AFTS3's exported data do that? Compare the last date of each table.

# %%
if HAVE:
    item = RUNS["p1-ewmac"].inputs["SP500_micro"]
    carry_table_end = repo.carry("SP500_micro").index[-1]
    print("last date of the adjusted prices:", item.adjusted.index[-1].date(), "| last date of the carry table (the multiple prices):", carry_table_end.date())
    ratio = ratios[("p1-ewmac", "SP500_micro")]
    tail = ratio.loc[ratio.index > carry_table_end]
    print("dates after the carry table ends:", len(tail), "| ratio pysystemtrade / AFTS3 on them: from", round(float(tail.min()), 3), "to", round(float(tail.max()), 3))
    print("dates outside the bound before the carry table ends:", int(((ratio.loc[:carry_table_end] - 1).abs() > 1e-9).sum()))
    theirs = pst("p1-ewmac", "SP500_micro", "position")
    ours = isolated_position("p1-ewmac", "SP500_micro")
    HEADLINE["PST-009"] = ("largest position difference, contracts (SP500_micro, p1-ewmac)", float((theirs - ours).abs().max()))

# %% [markdown]
# **What is measured.** The multiple prices (the carry table) end earlier than the adjusted prices in AFTS3's data, and every date on which the sizing differs lies *after* the carry table ends: the count of differing dates before it is zero. In pysystemtrade's own data the adjusted prices are built from the multiple prices and end together, so the trigger does not arise there. The reasoning behind the class follows the order of the questions. The two systems size the same way (the equal dates show it); the difference comes from what each does at the *edge of its data*, and the log cites a `FIXME` comment next to the inner join in pysystemtrade's code. First question: does pysystemtrade contradict itself? Not on inputs its own data model admits, because there the adjusted prices are built from the multiple prices and end together, so the trigger does not arise; adjusted prices that outlast the multiple prices are outside that model. Second question: does a data representation cause it? Yes: AFTS3's data (the carry table ends before the daily prices, PST-002). Ending the export where the carry table ends would remove the difference, but the export must carry AFTS3's own data (the round trip), so it is not shortened. The log therefore classes it as a convention and tolerates it; what this notebook measures is its size: a small number of contracts on the last dates only. The owner confirms the classes of the log at the gate.
#
# **PST-014: instrument weights renormalised.** In `p2-ch11` SP500_micro's position is not equal to AFTS3's for a long stretch from the start. The ratio of pysystemtrade's position to AFTS3's, grouped by value:

# %%
if HAVE:
    case, code = "p2-ch11", "SP500_micro"
    ratio = ratios[(case, code)]
    groups = ratio.round(6).value_counts().sort_index()
    print("ratio pysystemtrade / AFTS3 by value (dates):", groups.to_dict())
    two = ratio[(ratio - ratio.max()).abs() < 1e-6]
    other_first = {c: pst(case, c, "position").first_valid_index().date() for c in RUNS[case].inputs}
    print("the dates with the largest ratio run from", two.index.min().date(), "to", two.index.max().date())
    print("first date with a pysystemtrade position, by instrument:", other_first)
    print("configured instrument weights:", {c: spec.weight for c, spec in RUNS[case].config.instruments.items()})
    fig, ax = plt.subplots(figsize=(9, 3.4))
    ratio.plot(ax=ax, linewidth=0.9)
    ax.set_ylabel("pysystemtrade / AFTS3")
    ax.set_title("SP500_micro position in p2-ch11: ratio of the two systems' positions")
    plt.tight_layout()
    plt.show()
    gap = (pst(case, code, "position") - isolated_position(case, code)).abs()
    HEADLINE["PST-014"] = ("largest position difference, contracts (SP500_micro, p2-ch11)", float(gap.max()))

# %% [markdown]
# **What is measured.** The ratio takes two values for almost every date: one on the stretch from the start of the sample, and one on all later dates (the odd values at the end are PST-009). The stretch with the larger ratio ends on the business day before the date on which GAS_US gets its first position, as the printed dates show, and the configured weights are equal. So pysystemtrade runs SP500_micro at a **higher weight than configured** until the second instrument starts, and at the configured weight afterwards. Its code zeroes the weight of an instrument that has no position and rescales the others to add up to one; AFTS3 applies the configured weight throughout, as the book does. No setting turns the rescaling off (the log notes that `instrument_weight_ewma_span: 1` only removes the smoothing).
#
# This is a design difference because the weight is not a free parameter here: both programs implement "the weights add up to one over the instruments you hold", but they disagree on *which instruments count as held on a date*. One answer is tied to the data (an instrument that has not started has no weight), the other to the configuration (the weight you wrote is the weight you get). The effect is large, because the position scales with the weight: over the stretch, SP500_micro is traded at a multiple of the intended risk (the ratio printed above).

# %% [markdown]
# **The chained check: the chain from the combined forecast to the buffered position.** Every end-to-end stage after the vol differs because the vol does, so the parity tests add a third layer. AFTS3's engine stages, `compute_forecasts`, `compute_positions` and `manage_positions`, are run in sequence on **pysystemtrade's daily price, its vol and its roll rule** (the carry table without the rows it drops, as in section 4). Nothing but those three inputs is pysystemtrade's; every formula and every join between stages is AFTS3's engine. If the stage formulas agree, the chained outputs must equal pysystemtrade's stage outputs except where a logged entry says otherwise.

# %%
def chained(case: str, code: str) -> dict[str, pd.Series]:
    """AFTS3's engine from forecasts to the buffered position on pysystemtrade's price, vol and rolls."""
    config, item = RUNS[case].config, RUNS[case].inputs[code]
    view = pst_view(case, code)
    if item.carry is not None:
        view = replace(view, carry=pst_kept_rolls(item.carry))
    inputs = {code: view}
    forecasts = compute_forecasts(config, inputs, build_universe(config, inputs))
    positions = compute_positions(config, inputs, forecasts)
    held = manage_positions(config, inputs, positions)
    return {"combined_forecast": forecasts[code], "position": positions[code], "buffered_position": held[code]}


if HAVE:
    rows = {}
    second_starts = pst("p2-ch11", "GAS_US", "position").first_valid_index()
    for case in CASES:
        for code in RUNS[case].inputs:
            carry_ends = repo.carry(code).index[-1]
            stretch_ends = second_starts if case == "p2-ch11" else pd.Timestamp.min
            result = chained(case, code)
            for stage, series in result.items():
                if stage == "buffered_position" and RUNS[case].config.position_management.method != "buffering":
                    continue
                theirs = pst(case, code, stage)
                comparison = compare(series, theirs)
                outside = (series - theirs).abs().reindex(series.index.intersection(theirs.index)) > DEFAULT_ATOL + DEFAULT_RTOL * theirs.abs().reindex(series.index.intersection(theirs.index))
                rows[(case, code, stage)] = {
                    "outside the bound": comparison["outside the bound"],
                    "NaN on one side (0 against NaN)": f'{comparison["NaN on one side"]} ({comparison["of which 0 against NaN"]})',
                    "largest absolute": comparison["largest absolute"],
                    "first date outside": outside[outside].index.min().date() if outside.any() else None,
                    "last date outside": outside[outside].index.max().date() if outside.any() else None,
                    "outside, between the two stretches": int(outside[(outside.index >= stretch_ends) & (outside.index <= carry_ends)].sum()),
                }
    chain_table = pd.DataFrame(rows).T
    display(chain_table)
    held_diff = chained("p2-ch11", "SP500_micro")["buffered_position"] - pst("p2-ch11", "SP500_micro", "buffered_position")
    between = held_diff[(held_diff.abs() > 1e-9) & (held_diff.index >= second_starts) & (held_diff.index <= repo.carry("SP500_micro").index[-1])]
    print("p2-ch11 SP500_micro buffered position, dates outside the bound between the two stretches:", len(between), "from", between.index.min().date(), "to", between.index.max().date(), "| the second instrument's first position:", second_starts.date())

# %% [markdown]
# **What is measured.** The combined forecast is equal on every date for every instrument and case, apart from the NaN-against-0 rows of PST-008 (the second column counts them and shows that all are 0 against NaN). The positions and buffered positions are equal for GAS_US. For SP500_micro they differ on the stretches of PST-014 (from the start to the day before GAS_US's first position, in `p2-ch11`) and PST-009 (the last dates after the carry table ends): the first and last dates outside the bound say where, and the last column counts the dates outside the bound *between* the two stretches (from the second instrument's first position to the end of the carry table), which is zero for every position, and for the buffered position of SP500_micro in `p2-ch11` is a short run of dates right after the second instrument starts (the printed line gives its first and last date). It is pysystemtrade's band that changes there, as its instrument weight for SP500_micro drops when the second instrument starts (PST-014); the log's wording is that the buffered position differs while the buffer catches up, and the run ends within the range PST-014 records. So, with the vol, the calendar and the roll rule given by pysystemtrade, AFTS3's engine reproduces pysystemtrade's forecasts and positions: *the later stages have no difference left that the log does not name.* That is a stronger statement than any stage-isolated check, because it also tests how the stages are joined.

# %% [markdown]
# ### 6. Costs and P&L: PST-010, PST-011, PST-012
#
# Both cost models look ahead (NOTE-001): each scales today's cost per contract back through history by a volatility over its *final* value. We take pysystemtrade's buffered position and charge it with AFTS3's cost function, once with AFTS3's own deflator (its vol, on pysystemtrade's vol fixture), once with pysystemtrade's. The fixture's costs are in percent of capital per day, so AFTS3's costs are multiplied by 100 and by the FX rate.

# %%
def pst_cost_deflator(price: pd.Series) -> pd.Series:
    """pysystemtrade's cost deflator for a business-day price (PST-010).

    The 180-row rolling standard deviation (at least 3 rows) of the forward-filled business-day
    price differences, forward-filled, over its final value.
    """
    daily = price.resample("1B").ffill().ffill()
    vol = daily.diff().rolling(180, min_periods=3).std().ffill()
    return vol / vol.iloc[-1]


def costs_percent(case: str, code: str, deflator_vol: VolEstimate) -> pd.Series:
    """AFTS3's costs of pysystemtrade's buffered position, in percent of capital per day."""
    item = RUNS[case].inputs[code]
    held = pst(case, code, "buffered_position")
    costs = historic_costs(held, deflator_vol, item.cost_per_contract)
    return -100.0 * costs * align_to_index(item.fx, costs.index) / RUNS[case].config.capital


if HAVE:
    rows = {}
    for case in CASES:
        for code in RUNS[case].inputs:
            view = pst_view(case, code)
            price = view.adjusted
            theirs = pst_frame(case, code, "pnl")["costs"]
            ours = costs_percent(case, code, view.vol)
            own_deflator = view.vol.daily_price_terms()
            own_deflator = own_deflator / own_deflator.iloc[-1]
            ratio = (own_deflator / pst_cost_deflator(price)).dropna()
            swapped = costs_percent(case, code, VolEstimate(pst_cost_deflator(price), price, False, False))
            result_own, result_swapped = compare(ours, theirs), compare(swapped, theirs)
            rows[(case, code)] = {
                "AFTS3 deflator: largest difference": result_own["largest absolute"],
                "total, AFTS3": ours.sum(),
                "total, pysystemtrade": theirs.sum(),
                "deflator ratio: min": ratio.min(),
                "median": ratio.median(),
                "max": ratio.max(),
                "pst deflator: largest difference": result_swapped["largest absolute"],
                "pst deflator: dates outside the bound": result_swapped["outside the bound"],
                "total, AFTS3 with pst deflator": swapped.sum(),
            }
    cost_table = pd.DataFrame(rows).T
    display(cost_table)
    HEADLINE["PST-010"] = ("extra cost of AFTS3's deflator over pysystemtrade's, share of the total (GAS_US)", float(cost_table.loc[("p2-ch11", "GAS_US"), "total, AFTS3"] / cost_table.loc[("p2-ch11", "GAS_US"), "total, pysystemtrade"] - 1))

# %% [markdown]
# **PST-010 (convention).** Read the table column by column. AFTS3's costs differ from pysystemtrade's on pysystemtrade's own positions, and AFTS3 charges more in total for every row (the totals are negative, so the more negative is the larger cost). The deflator ratio columns show why: AFTS3's deflator is above pysystemtrade's on some dates and below it on others, with a median above one. Swapping AFTS3's deflator for pysystemtrade's (the `pst deflator` columns) closes the gap exactly for `p2-ch11` (rounding, zero dates outside the bound), so *that deflator is the whole cause there*. It is a convention because both are valid deflators of the same kind: both scale a cost per contract by a volatility measured over the final value, AFTS3's with its blended vol, pysystemtrade's with a 180-row rolling standard deviation of its business-day price differences. The cost per traded contract itself is the same in both.
#
# **PST-011 (convention).** For `p1-ewmac` the swapped deflator does *not* close the gap: the `p1-ewmac` row of the last columns still shows differences on most dates, though very small. That run has no buffering and keeps unrounded positions, and pysystemtrade then charges every tiny change of the position while AFTS3 charges only the changes of the *rounded* position. The count of days with a trade shows it:

# %%
if HAVE:
    held = pst("p1-ewmac", "SP500_micro", "buffered_position")
    pysystemtrade_trades = int((held.diff().abs() > 1e-12).sum())
    afts3_trades = int((held.round().diff().abs() > 0).sum())
    print("days with a change of the position: pysystemtrade (unrounded):", pysystemtrade_trades, "| AFTS3 (rounded):", afts3_trades)
    both = pst("p2-ch11", "GAS_US", "buffered_position")
    print("in p2-ch11, which rounds, GAS_US:", int((both.diff().abs() > 1e-12).sum()), "against", int((both.round().diff().abs() > 0).sum()))
    r_swapped = cost_table.loc[("p1-ewmac", "SP500_micro")]
    HEADLINE["PST-011"] = ("total cost, share by which AFTS3's rounded charge differs (SP500_micro, p1-ewmac)", float(r_swapped["total, AFTS3 with pst deflator"] / r_swapped["total, pysystemtrade"] - 1))

# %% [markdown]
# **What is measured.** In `p1-ewmac` pysystemtrade trades on more days than AFTS3's rounded position changes; in `p2-ch11`, where both round, the two counts are equal. So the remaining difference of `p1-ewmac` is a question of *what is charged*, not of any estimate. It is small (the headline in the summary table below shows the share of the total), and it is a convention because charging unrounded trades is a consequence of choosing not to round, which the parity config does on purpose so that the gross P&L matches AFTS3's (the `roundpositions: false` of the case's run options).
#
# **PST-012 (convention): where nothing is booked.** pysystemtrade books 0 where AFTS3 has NaN: before the first position, and on business days without a price. For costs it is the other way round. Here is the gross P&L, AFTS3's return formula on pysystemtrade's buffered position, against pysystemtrade's gross P&L:

# %%
if HAVE:
    rows = {}
    for case in CASES:
        for code in RUNS[case].inputs:
            item, config = RUNS[case].inputs[code], RUNS[case].config
            held = pst(case, code, "buffered_position")
            gross = 100.0 * perc_returns(held, item.adjusted, item.fx, item.multiplier, config.capital)
            result = compare(gross, pst_frame(case, code, "pnl")["gross"])
            theirs_costs = pst_frame(case, code, "pnl")["costs"]
            zero_cost = compare(costs_percent(case, code, pst_view(case, code).vol), theirs_costs)
            rows[(case, code)] = {
                "gross: outside the bound": result["outside the bound"],
                "gross: largest absolute": result["largest absolute"],
                "gross: NaN on one side": result["NaN on one side"],
                "gross: of which 0 against NaN": result["of which 0 against NaN"],
                "costs: NaN on one side": zero_cost["NaN on one side"],
            }
    gross_table = pd.DataFrame(rows).T
    display(gross_table)
    HEADLINE["PST-012"] = ("dates with gross P&L NaN against 0 (SP500_micro, p1-ewmac)", int(gross_table.loc[("p1-ewmac", "SP500_micro"), "gross: of which 0 against NaN"]))

# %% [markdown]
# **What is measured.** On every date where both have a value, AFTS3's gross P&L equals pysystemtrade's (`outside the bound` is zero, and the largest difference is rounding), so the return formula is the same. The dates that differ are all NaN on one side, and every one is a NaN against an exact 0 (the last two gross columns are equal): pysystemtrade turns a NaN return into 0 and sums per business day, AFTS3 leaves the return NaN and its aggregation skips it. The costs column shows the mirror case, in `p2-ch11` only, where pysystemtrade's costs are NaN before its first trade. None of this changes a total; it changes a *row count*, so a statistic computed per row (a mean, a Sharpe ratio) also counts pysystemtrade's zero days.

# %% [markdown]
# ### 7. The export, configured away (PST-015)
#
# One entry is not a difference of results but of a file. AFTS3's carry tables have rows without contract ids (dates on which the carry data has no price, mostly exchange holidays). Exported as they are, pysystemtrade's CSV reader turns each missing contract into an empty string and its carry stage fails converting the string to a number, so the run stops. The export therefore leaves those rows out (`skip_rows_without_contracts=True`) and refuses a row that holds a price but no contract. Count the rows, and check the export.

# %%
if HAVE:
    rows = {}
    with tempfile.TemporaryDirectory() as tmp:
        codes = ["SP500_micro", "GAS_US", "US10"]
        export_csv(repo, codes, Path(tmp) / "keep", currencies=())
        export_csv(repo, codes, Path(tmp) / "skip", currencies=(), skip_rows_without_contracts=True)
        for code in codes:
            table = repo.carry(code)
            no_contract = table["price_contract"].isna() | table["carry_contract"].isna()
            kept = pd.read_csv(Path(tmp) / "keep" / "multiple_prices_csv" / f"{code}.csv")
            skipped = pd.read_csv(Path(tmp) / "skip" / "multiple_prices_csv" / f"{code}.csv")
            rows[code] = {
                "carry rows": len(table),
                "rows without a contract id": int(no_contract.sum()),
                "of them with a price or a carry value": int((no_contract & (table["price"].notna() | table["carry"].notna())).sum()),
                "rows in the default export": len(kept),
                "rows in the skipping export": len(skipped),
            }
    export_table = pd.DataFrame(rows).T
    display(export_table)
    HEADLINE["PST-015"] = ("carry rows without a contract id (SP500_micro)", int(export_table.loc["SP500_micro", "rows without a contract id"]))

# %% [markdown]
# **What is measured.** Two instruments have a few hundred rows without a contract id and one has very few. None of those rows holds a price or a carry value (the third column is zero), which is why leaving them out loses nothing: the default export keeps every row, the skipping export drops exactly the counted ones. The class is a convention (the schemas allow a missing contract on a row that has no price; pysystemtrade's reader cannot parse one) and the resolution is `configured away`: nothing remains to tolerate.

# %% [markdown]
# ### 8. The whole log, and what a bug would look like
#
# Here is the log's summary next to one number this notebook measured for each entry (collected in `HEADLINE` as we went). The numbers are in the entry's own units, named in the second column.

# %%
if HAVE and PARITY_LOG.exists():
    headline_table = pd.DataFrame(
        {
            "class": stage_b["class"],
            "resolution": stage_b["resolution"],
            "what was measured here": {key: value[0] for key, value in HEADLINE.items()},
            "value": {key: value[1] for key, value in HEADLINE.items()},
        }
    ).reindex(stage_b.index)
    display(headline_table)

# %% [markdown]
# **What is measured.** Entries PST-005, PST-006 and PST-016 are parts of the vol difference, with PST-007 (the calendar) beside them; PST-008, PST-012 and PST-015 have effects that are NaN against zero or a row count and no change in a result; PST-009, PST-010, PST-011, PST-013 and PST-014 are the ones that change a number a trader would read (a position, a cost, a carry forecast). The `value` column cannot be compared across rows, because the units differ.
#
# **What a bug would look like.** Most entries above were explained by something a person *could have chosen differently* (a returns definition, a blend, a calendar, an edge, a deflator, a rounding, a roll rule), and for most of them the notebook switched the cause in AFTS3's own code, or fed AFTS3 pysystemtrade's rows, and reproduced pysystemtrade's numbers. A bug is a different kind of finding, and there are two ways to find one. The first is a difference *between* the systems that no choice explains. The second, and the one the log's bug class in this version rests on, is an **inconsistency inside one system**: the same program treats the same thing in two incompatible ways. Its marks would be:
#
# - no setting, transformation or structure of the data reproduces the other system, *or* the system disagrees with itself on the same quantity (its vol leaves out a move that its own P&L books);
# - an invariant the system *states itself* is broken: a position that is not proportional to its forecast, a forecast outside the cap, a realised-looking risk that is a multiple of the target, a sign flipped, a series that moves a day too early (look-ahead);
# - the difference is the same size on every date, or grows with something unrelated to a choice (such as the number of rows).
#
# The log distinguishes `bug in AFTS3` (fixed, with a test that names the fix) from `bug in pysystemtrade` (kept in the log: the sibling checkout is never changed, and the entry says whether it was reported upstream), and an entry that is not yet understood stays `open`. PST-016 is the case to study. Its evidence is the table of section 3: pysystemtrade's vol takes a NaN price difference on the day after a gap, so the move never enters the estimate, while the same system's P&L forward-fills the price and books the move (the recomputed P&L matched the fixture). Nothing in AFTS3 is needed to see it, and removing it from pysystemtrade's own estimator (the filled-price row of the ladder) changes pysystemtrade's vol; it is a statement about pysystemtrade compared with itself. It is therefore not a difference *of choice* between two correct systems, which is how the notebook describes the other entries. The owner confirms the classes of the log at the gate; the reasoning above, not the label, is what to carry away. What the notebook can say honestly is that for these cases and these stages every difference has been traced to a cause, not that either system is free of other faults.

# %% [markdown]
# ### Exercise 1: classify a planted difference
#
# Three pairs of series are built below. In each pair, **A is pysystemtrade's fixture** and **B is what an AFTS3 build produced**. They are planted for the exercise, all three on `p2-ch11`'s case (so both sides ran with that case's capital and risk target: a difference in those is not what you are looking for). The way each B was made is not stated, and the pairs are listed in an order you cannot read it from. For each pair, find out what kind of difference it is with the three questions of the intuition section, and answer with one of the log's classes: `"convention"`, `"design difference"`, `"bug in AFTS3"` or `"bug in pysystemtrade"`.
#
# Some tools you have built: `vol_variant` (take `weight` as its switch for the long-run weight), `compare`, `pst` and `pst_frame`, `RUNS` for AFTS3's configs and inputs, and the fixtures' first position dates by instrument. For a position series, the yearly risk it implies at an average forecast (10) is $\text{position}\times 10/\text{forecast}\times M\,X\,\sigma\,16/K$, in the notation of the maths section, with the fixtures' combined forecast and vol.
#
# 1. Set `class_1`, `class_2` and `class_3` to the class of each pair.
# 2. Set `ratio_range_1`, `ratio_range_2` and `ratio_range_3` to the list `[smallest, largest]` of B / A over the dates on which both exist and A is not zero.
# 3. Exactly one pair is a volatility stage. Set `blend_weight` to the weight of the long-run part, a multiple of 0.05, for which `vol_variant(..., perc=False, longrun="ewma", bday="nan", weight=...)` reproduces that pair's B to rounding.

# %%
def plant_pairs(seed: int = 2026):
    """Three planted (label, A, B) pairs, in an order and with parameters drawn from the seed."""
    rng = np.random.default_rng(seed)
    kinds = [str(k) for k in rng.permutation(["blend", "renorm", "units"])]
    blend = float(rng.choice([0.45, 0.55, 0.65]))
    early = float(rng.choice([0.4, 0.6, 0.7]))
    units = float(rng.choice([4.0, 16.0]))
    position = pst("p2-ch11", "SP500_micro", "position")
    switch = pst("p2-ch11", "GAS_US", "position").first_valid_index()
    gas = RUNS["p2-ch11"].inputs["GAS_US"]
    made = {
        "blend": (
            "vol, GAS_US, p2-ch11",
            pst("p2-ch11", "GAS_US", "vol"),
            vol_variant(gas.adjusted, gas.current, perc=False, longrun="ewma", bday="nan", weight=blend),
        ),
        "renorm": ("position, SP500_micro, p2-ch11", position, position.where(position.index >= switch, position * early)),
        "units": ("position, GAS_US, p2-ch11", pst("p2-ch11", "GAS_US", "position"), pst("p2-ch11", "GAS_US", "position") * units),
    }
    return [made[kind] for kind in kinds], {"kinds": kinds, "blend": blend, "early": early, "units": units}


if HAVE:
    PAIRS, _planted = plant_pairs()
    for k, (label, a, b) in enumerate(PAIRS, start=1):
        print(f"pair {k}: stage {label}; A has {a.notna().sum()} values from {a.first_valid_index().date()}; B has {b.notna().sum()} values")

# %%
class_1 = None  # TODO: the log's class of pair 1
class_2 = None  # TODO: the log's class of pair 2
class_3 = None  # TODO: the log's class of pair 3
ratio_range_1 = None  # TODO: [smallest, largest] of B / A where both exist and A is not zero, pair 1
ratio_range_2 = None  # TODO: the same for pair 2
ratio_range_3 = None  # TODO: the same for pair 3
blend_weight = None  # TODO: the long-run weight that reproduces the volatility pair's B

# %%
# hidden reference by another route: the planted parameters are the truth (class by construction, ratios from the series)
if HAVE:
    _expected_class = {"blend": "convention", "renorm": "design difference", "units": "bug in AFTS3"}
    _ratios = []
    for _label, _a, _b in PAIRS:
        _both = _a.notna() & _b.notna() & (_a != 0)
        _r = (_b / _a)[_both]
        _ratios.append([float(_r.min()), float(_r.max())])
    _answers = [class_1, class_2, class_3]
    for _k, _kind in enumerate(_planted["kinds"], start=1):
        _checks.check_true(
            None if _answers[_k - 1] is None else _answers[_k - 1] == _expected_class[_kind],
            f"class_{_k}",
            "ask the three questions of the intuition section in their order: a broken invariant, a local choice, or a structure tied to a date?",
        )
        _checks.check_close([ratio_range_1, ratio_range_2, ratio_range_3][_k - 1], _ratios[_k - 1], f"ratio_range_{_k}")
    _checks.check_close(blend_weight, _planted["blend"], "blend_weight")

# %% [markdown]
# ### 9. A vol floor that the parity config switches off
#
# The last difference we look at is one that the parity config removes by setting a number to zero, which is why it has no log entry: a **vol floor**. pysystemtrade's `mixed_vol_calc` (`sysquant/estimators/vol.py` at the pin) ends with `apply_min_vol`, which replaces every estimate below `vol_abs_min` by `vol_abs_min`, in price points per day, the unit of the fixtures' `vol`. Its default, in `sysdata/config/defaults.yaml`, is a tiny number; the parity config sets it to zero. Here are the keys that AFTS3 puts in the volatility part of the pysystemtrade config, and a check that the fixture was made with exactly this config.

# %%
if HAVE:
    config = RUNS["p1-ewmac"].config
    built = pst_system_config(config, repo.catalogue())
    print("volatility_calculation built by pst_system_config:")
    for key, value in built["volatility_calculation"].items():
        print(f"  {key}: {value}")
    print("the fixture's config is the one AFTS3 builds now:", built == read_meta("p1-ewmac")["config"]["pysystemtrade"])

# %% [markdown]
# **What is measured.** The listing is the whole volatility configuration: the function, the span (`days`), the long-run weight and years, the returns used, and `vol_abs_min`. Compare each with the maths section: the span and the two blend numbers are AFTS3's, `min_periods` is pandas' default, and `vol_abs_min` is zero, so the volatility the fixtures hold has *no floor*. The last line is the guard that the fixtures are not stale.
#
# **How little a tiny floor does.** pysystemtrade's own default (`PST_DEFAULT_VOL_ABS_MIN`, read from `defaults.yaml` at the pin) is so far below any volatility in these data that it would never act. Count the dates on which it would:

# %%
PST_DEFAULT_VOL_ABS_MIN = 1e-10  # sysdata/config/defaults.yaml at the pin (vol_abs_min)
if HAVE:
    vol1 = pst("p1-ewmac", "SP500_micro", "vol").dropna()
    print("SP500_micro vol rows:", len(vol1), "| smallest vol (price points per day):", round(float(vol1.min()), 3), "| rows below pysystemtrade's default floor:", int((vol1 < PST_DEFAULT_VOL_ABS_MIN).sum()))

# %% [markdown]
# **What is measured.** The smallest vol is far above the default floor and no row is below it, so with pysystemtrade's default the vol would be unchanged on these data: the parity config's zero is a matter of principle (nothing in AFTS3 corresponds to a floor), not of results. A floor that *matters* has to be a meaningful size in price points, and it acts only on the quiet dates. What it does to a position is Exercise 2.

# %% [markdown]
# ### Exercise 2: what a floored vol does to a position
#
# For SP500_micro in `p1-ewmac`, take pysystemtrade's `vol` as `ex_vol` (price points per day), its raw EWMAC forecast (before the scalar) as `ex_raw`, its position as `ex_pos` and the dates `EX_DATES`. A floor of `FLOOR` price points per day is applied: $\tilde\sigma_t=\max(\sigma_t, F)$.
#
# `sizing` holds what the position formula needs (capital, risk target, IDM, instrument weight, multiplier, and the FX rate on the vol's dates). First check, on the *unfloored* vol, that your formula reproduces `ex_pos` (yours to make, not graded, and expect a difference only on the last dates, PST-009); then:
#
# 1. Set `pos_sizing_only` to the position on `EX_DATES` when the floored vol is used **only in the position-sizing formula**, the forecast kept as it is (pysystemtrade's `combined_forecast`, `ex_forecast`).
# 2. Set `pos_both` to the position on `EX_DATES` when the floored vol is used **also in the trend rule**: the raw forecast is a price difference *divided by the vol*, so a floored vol changes it. Rebuild the forecast with the scalar of the rule (4.1, as in `p1-ewmac`'s config) and the cap of ±20, then size it with the floored vol.
# 3. Set `n_floor_binds` to the number of dates on which the floor is **above** the vol (over all dates where the vol exists).

# %%
FLOOR = 3.0  # price points per day: an input of the exercise
EX_DATES = pd.DatetimeIndex(["1983-01-17", "1985-12-10", "1991-01-03", "2000-01-04"])
if HAVE:
    ex_item = RUNS["p1-ewmac"].inputs["SP500_micro"]
    ex_vol = pst("p1-ewmac", "SP500_micro", "vol")
    ex_raw = pst("p1-ewmac", "SP500_micro", "forecast_raw_ewmac16_64")
    ex_forecast = pst("p1-ewmac", "SP500_micro", "combined_forecast")
    ex_pos = pst("p1-ewmac", "SP500_micro", "position")
    sizing = {
        "capital": RUNS["p1-ewmac"].config.capital,
        "risk_target": RUNS["p1-ewmac"].config.risk_target,
        "idm": RUNS["p1-ewmac"].config.idm,
        "weight": RUNS["p1-ewmac"].config.instruments["SP500_micro"].weight,
        "multiplier": ex_item.multiplier,
        "fx": align_to_index(ex_item.fx, ex_vol.index),
    }
    print("exercise dates:", [d.date() for d in EX_DATES])
    print(pd.DataFrame({"vol": ex_vol.loc[EX_DATES], "forecast": ex_forecast.loc[EX_DATES], "position": ex_pos.loc[EX_DATES]}).round(3))

# %%
pos_sizing_only = None  # TODO: position on EX_DATES, floored vol in the sizing only (a Series on EX_DATES)
pos_both = None  # TODO: position on EX_DATES, floored vol in the rule and in the sizing
n_floor_binds = None  # TODO: dates where the floor is above the vol

# %%
# hidden reference by another route: scale the fixture's own position (position is proportional to forecast / vol), no sizing formula
if HAVE:
    _floored = pd.Series(np.maximum(ex_vol.to_numpy(), FLOOR), index=ex_vol.index)
    _vol_ratio = (ex_vol / _floored).loc[EX_DATES]
    _sizing_only = ex_pos.loc[EX_DATES] * _vol_ratio
    _rule_forecast = cap(ex_raw * rule_scalar("ewmac16_64") * ex_vol / _floored).loc[EX_DATES]
    _both = ex_pos.loc[EX_DATES] * (_rule_forecast / ex_forecast.loc[EX_DATES]) * _vol_ratio
    _checks.check_close(None if pos_sizing_only is None else np.asarray(pos_sizing_only, dtype=float), _sizing_only.to_numpy(), "pos_sizing_only")
    _checks.check_close(None if pos_both is None else np.asarray(pos_both, dtype=float), _both.to_numpy(), "pos_both")
    _checks.check_close(n_floor_binds, int((ex_vol.dropna() < FLOOR).sum()), "n_floor_binds")
    _checks.check_true(
        None
        if pos_sizing_only is None
        else bool(np.allclose(np.asarray(pos_sizing_only, dtype=float) / ex_pos.loc[EX_DATES].to_numpy(), _vol_ratio.to_numpy(), rtol=1e-9)),
        "floored positions scale with the inverse of the vol ratio",
        "with the forecast kept, the position is proportional to one over the vol it is sized with",
    )

# %% [markdown]
# ## The library way: one call, the same numbers
#
# Everything above used the engine's stage functions. `run_backtest(config, repo)` composes the same stages, and the stage functions are what the parity tests call, so the staged run we compared must equal it. A last check on the case configs: AFTS3's side of the fixtures is a plain `StrategyConfig`, and `pst_system_config` is the one function that turns it into pysystemtrade's side.

# %%
if HAVE:
    for case in CASES:
        result = run_backtest(RUNS[case].config, repo)
        same = all(
            result.traded_positions[code].dropna().equals(RUNS[case].held[code].reindex(result.traded_positions.index).dropna())
            for code in RUNS[case].inputs
        )
        print(case, "| run_backtest traded positions equal the staged run's:", same, "| rules:", [r.rule for r in RUNS[case].config.rules])
    p2_config = pst_system_config(RUNS["p2-ch11"].config, repo.catalogue())
    print("p2-ch11 config built by pst_system_config equals the fixture's:", p2_config == read_meta("p2-ch11")["config"]["pysystemtrade"])
    print("number of top-level keys that pst_system_config sets:", len(p2_config))

# %% [markdown]
# **What is measured.** The traded positions of `run_backtest` equal those of the staged run for both cases, and the config built now is the config the fixtures were made with, for both cases. Nothing in the comparison depends on a private copy of AFTS3's pipeline.

# %% [markdown]
# ## Experiment: how big does a floor have to be?
#
# The exercise used one floor. Here are several, on the same SP500_micro position: for each floor, on how many dates does it bind, how much smaller is the position on average on those dates when the floor acts in the sizing only, and when it acts in the rule too (with the forecast cap in play)? The floors are in price points per day.

# %%
if HAVE:
    rows = {}
    base = ex_pos.dropna()
    for floor in (0.5, 1.0, 2.0, 3.0, 5.0, 8.0):
        floored = pd.Series(np.maximum(ex_vol.to_numpy(), floor), index=ex_vol.index)
        sizing_only = isolated_position("p1-ewmac", "SP500_micro", vol=floored)
        rule = cap(ex_raw * rule_scalar("ewmac16_64") * ex_vol / floored)
        both = isolated_position("p1-ewmac", "SP500_micro", forecast=combine_forecasts([rule], None, 1.0), vol=floored)
        binds = (ex_vol.dropna() < floor)
        rows[floor] = {
            "share of dates where it binds": float(binds.mean()),
            "mean |position| cut, sizing only": float((1 - sizing_only.abs()[binds[binds].index] / base.abs()[binds[binds].index]).mean()) if binds.any() else 0.0,
            "mean |position| cut, rule and sizing": float((1 - both.abs()[binds[binds].index] / base.abs()[binds[binds].index]).mean()) if binds.any() else 0.0,
        }
    experiment = pd.DataFrame(rows).T
    experiment.index.name = "floor (price points per day)"
    display(experiment)
    floored = pd.Series(np.maximum(ex_vol.to_numpy(), FLOOR), index=ex_vol.index)
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ex_pos.loc["1983-01-01":"1987-12-31"].abs().plot(ax=ax, label="pysystemtrade, no floor")
    isolated_position("p1-ewmac", "SP500_micro", vol=floored).loc["1983-01-01":"1987-12-31"].abs().plot(ax=ax, label="floor in the sizing only")
    ax.set_ylabel("|position| (contracts)")
    ax.legend()
    ax.set_title(f"SP500_micro: what a floor of {FLOOR:g} price points would do (1983 to 1987)")
    plt.tight_layout()
    plt.show()

# %% [markdown]
# **What is measured.** A floor binds on more dates the larger it is, and the cut to the position on the dates where it binds grows with the floor. With the floor acting in the rule as well, the cut is larger than with sizing alone: the forecast is divided by the vol, so a floored vol shrinks the forecast, and then the position is sized with a floored vol again. The two effects multiply except where the forecast cap held the unfloored forecast down, which is why the dates in Exercise 2 include one in the cap's range. The plot shows where the floor acts: the quiet years, where the unfloored position is largest. The reading for a trader is the one the position formula gives: a vol floor is a cap on position size in quiet markets, and pysystemtrade's parity config has none, as AFTS3 has none.

# %% [markdown]
# ## Pitfalls
#
# - **Reading a difference as an error.** Every Stage B entry is a cause, a size and a class, and a bug class is the exception that needs its own evidence. A difference needs a cause before it needs a fix.
# - **Reading a class as the size.** A convention can be large (the carry rolls) or small (the sizing at the edge of the data, PST-009). The class says what *kind* of difference it is, not how much it matters.
# - **Comparing without the same units and dates.** The fixtures are in pysystemtrade's units (price points per day, percent of capital per day) on its business-day index; AFTS3's stages must be converted and compared on the dates both have.
# - **Judging a later stage on an earlier stage's difference.** After the vol, every end-to-end comparison differs; compare stage by stage with the upstream stage fed in (the stage-isolated layer).
# - **Adding the switches of a ladder.** The effects of PST-005, PST-006, PST-007 and PST-016 depend on the order of switching; the table supports the set of causes, not an exact split.
# - **Counting dates over different indexes.** A share over a business-day index includes days AFTS3 has no price on; count only the dates where both have a value.
# - **Treating NaN and 0 as equal without saying so.** pysystemtrade's 0 stands for AFTS3's NaN in several entries (PST-008, PST-012); a statistic per row sees the difference.
# - **Reading a label as the whole argument.** For every class, read the reasoning the log gives for it (PST-007, PST-009 and PST-016 are the entries where it is least obvious): what is built differently, whether a setting reaches it, whether it arises in pysystemtrade's own data, whether it is an inconsistency inside one system, and ask the three questions in their order. The owner confirms the classes at the gate.
# - **Reading any of it as advice.** These are two programs' numbers on a few instruments' public files; paper trading comes before any money (notebook 09.3).

# %% [markdown]
# ## Recap
#
# - The **parity log** records every difference between AFTS3 and pysystemtrade with its cause, class, resolution and effect; the **parity fixtures** are pysystemtrade's stage outputs at a pinned commit, and AFTS3 is compared with them **end to end**, **stage-isolated** and **chained** (AFTS3's engine run on pysystemtrade's price, vol and roll rule).
# - A **tolerance** is $|a-b| \le a_{tol} + r_{tol}|b|$; the default is rounding, and a wider bound is allowed only where an entry explains the difference. A **relative difference** is the share of pysystemtrade's value.
# - AFTS3's volatility differs from pysystemtrade's through four things, and switching them one after another in a copy of the estimator reproduces pysystemtrade's vol to rounding: the returns (PST-005), the long-run part (PST-006), the business-day index (PST-007) and a NaN price difference on the day after a gap (PST-016), which pysystemtrade's own P&L does not share.
# - The log classes every difference by asking three questions in order (a broken invariant, then a local choice, then a structure). A **convention** is a difference from a local choice (a parameter, an estimator, a conversion, a treatment or representation of the data) that, made the other way in one place, reproduces the other system's numbers (including how AFTS3's own data end, PST-009); a **design difference** is one that follows a structure running through a program, so no local change reproduces it (the business-day index, the renormalised instrument weights); a bug breaks an invariant the system states itself, and a bug class rests on that kind of evidence: PST-016 is classed as a bug in pysystemtrade because its vol and its P&L treat the same gap in incompatible ways, not because it differs from AFTS3.
# - The formulas of the scalar, the cap, the EWMAC rule, the sizing and the gross P&L agree to rounding; the chained check reproduces its forecasts and positions apart from PST-014 and PST-009; the entries that remain are the combination at the start (PST-008), carry (PST-013, exact on the rows pysystemtrade keeps), costs (PST-010, PST-011), unbooked rows (PST-012) and the export (PST-015).
# - A **vol floor** replaces a volatility estimate below it by the floor; position is inversely proportional to the vol, so a floor cuts the position in quiet markets, more if it acts in the rule as well; the parity config has none.
# - Nothing here is advice, and nothing here talks to a broker.
#
# ## Glossary terms
#
# - **Business-day index**, **Chained check**, **Convention (parity class)**, **Design difference (parity class)**, **End-to-end check**, **Parity fixture**, **Parity log**, **Relative difference**, **Stage-isolated check**, **Tolerance (parity)**, **Vol floor** (new terms).
# - **Annualised carry**, **Blended volatility**, **Buffer (no-trade zone)**, **Cost deflation**, **EWMA** (exponentially weighted moving average), **Forecast cap (capping)**, **Forecast scalar**, **Instrument weight**, **pysystemtrade store** (existing terms).
#
# ## Further reading
#
# - `docs/parity-log.md` (the entries PST-005 onwards, with their causes, the line numbers in pysystemtrade at the pin and the scratch measurements), `tests/parity/test_parity.py` and `tests/parity/tolerances.py` (how each difference is measured and bounded) and `docs/pysystemtrade-map.md` (how each AFTS3 piece corresponds to a pysystemtrade module and config key).
# - The [pysystemtrade](https://github.com/pst-group/pysystemtrade) documentation for its stages (raw data, forecasts, scaling, combination, position sizing, buffering, accounts).
# - Previous: [10.1](10_1_one_instrument_many_contracts.ipynb), *One instrument, many contracts; how pysystemtrade stores prices*.
# - Next: [10.3](10_3_the_production_loop.ipynb), *The production loop; how the hook asks AFTS3 for targets*.
