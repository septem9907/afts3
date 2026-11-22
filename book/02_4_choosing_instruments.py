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
# # 02.4 Choosing instruments
#
# ## Where this comes from
#
# Chapter 4 of AFTS ends with a practical question: *which* instruments should a given
# account trade? Carver's `chapter4_static_instrument_selection.py` answers it with a
# **greedy algorithm**: start with the cheapest instrument you can afford, then keep adding
# the instrument that most improves the expected Sharpe ratio after costs, as long as
# every instrument can still hold enough contracts. In `afts3` this is
# `afts3.portfolio.selection`, and the recipe `4-selection` runs it with Carver's settings
# on the 16 instruments of 02.3.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 4 (static instrument selection) |
# | Original file | `legacy/afts_original/chapter4_static_instrument_selection.py` (`select_first_static_instrument`, `risk_adjusted_cost_for_instrument`, `minimum_capital_okay_for_instrument`, `calculate_SR_for_selected_instruments`, `choose_next_instrument`, `__main__`) |
# | `afts3` modules | `afts3.portfolio.selection` (`selection_universe`, `risk_adjusted_cost`, `minimum_capital_ok`, `portfolio_weights`, `portfolio_sharpe`, `select_first_instrument`, `choose_next_instrument`, `static_selection`), `afts3.risk.sizing.minimum_capital` |
# | Recipe id | `4-selection` |

# %% [markdown]
# ## Why this matters
#
# A retail account cannot hold every market: each instrument needs enough capital for a
# few contracts, and some instruments cost so much to trade that they eat their own
# returns. Choosing a sensible handful, for *your* capital, is one of the first real
# decisions you face.

# %% [markdown]
# ## Learning objectives
#
# - Explain the **small-account problem**: minimum capital grows as weights shrink.
# - Compute an instrument's yearly cost in Sharpe ratio units,
#   `sr_cost × (rolls + turnover)`.
# - Derive the expected portfolio Sharpe ratio from weights, costs and correlations, and
#   see that it equals IDM × the weighted average Sharpe ratio.
# - Follow the greedy algorithm and its stopping rule step by step.
# - Understand two bugs in the original: BUG-012 (variance instead of standard deviation)
#   and BUG-013 (order depending on Python's hash seed).
# - Run the selection for a \$500,000 account and explain what changes.
#
# ## Prerequisites
#
# - Notebook 01.5 (minimum capital: four contracts at your risk target).
# - Notebook 03.2 is helpful but not required (costs in Sharpe ratio units; this notebook
#   explains what it needs).
# - Notebooks 02.1 (IDM) and 02.3 (handcrafted weights).

# %% [markdown]
# ## Intuition first
#
# ### The inputs
#
# The selection needs, for each instrument, a few facts from the **instrument catalogue**:
# the multiplier, a price, an FX rate and a yearly volatility (to work out minimum
# capital), and the number of rolls per year and the cost of one trade in Sharpe ratio
# units, `sr_cost` (to work out costs). The price, FX rate and volatility are a single
# **snapshot** from Carver's configuration file. The file does not say which day; the EUR
# rate of about 0.98 dollars suggests late 2022. Correlations come from the example
# returns, as in 02.3.

# %%
import os
import subprocess
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import afts3
from afts3.chapters import run_recipe
from afts3.data.parquet import ParquetRepository
from afts3.portfolio.correlation import diversification_multiplier
from afts3.portfolio.handcrafting import handcraft_weights
from afts3.portfolio.selection import (
    MIN_CAPITAL_FAIL_SR,
    minimum_capital_ok,
    portfolio_sharpe,
    portfolio_weights,
    risk_adjusted_cost,
    select_first_instrument,
    selection_universe,
    static_selection,
)
from afts3.risk.sizing import minimum_capital

repo = ParquetRepository()
corr = repo.example_returns().corr()
catalogue = repo.catalogue()
universe, excluded = selection_universe([catalogue.get(c) for c in corr.columns], corr)
by_code = {ins.instrument_code: ins for ins in universe}
print(len(universe), "instruments in the universe; excluded:", excluded)

# Carver's settings, as in the recipe `4-selection`
SETTINGS = dict(
    capital=50_000_000,
    risk_target=0.2,
    approx_number_of_instruments=5,
    approx_idm=2.5,
    position_turnover=5,
    pre_cost_sr=0.4,
)

# %% [markdown]
# `selection_universe` keeps the instruments that have every fact the selection needs and
# a column in the correlation matrix; all 16 qualify. Carver's script sets a capital of
# \$50 million, a risk target $\tau$ of 20%, a pre-cost Sharpe ratio of 0.4 for every
# instrument, and a **turnover** (trades per year, in units of the average position, 01.5)
# of 5 for every instrument.
#
# ### The small-account problem
#
# From 01.5, an instrument with weight $w$ in a portfolio with diversification multiplier
# IDM needs at least
#
# $$C_{\min} = \frac{4\, M\, p\, x\, \sigma}{\tau \times \text{IDM} \times w}$$
#
# to hold four contracts on average ($M$ multiplier, $p$ price, $x$ FX rate, $\sigma$
# yearly volatility as a fraction of price). The smaller the weight, the more capital you
# need. Here is the requirement for each instrument held alone, at the script's starting
# guess for a portfolio of about five ($w = 1/5$, IDM = 2.5), and inside the full
# 16-instrument handcrafted portfolio of 02.3:

# %%
w16 = handcraft_weights(corr)
idm16 = diversification_multiplier(w16, corr)


def min_capital(code: str, idm: float, weight: float) -> float:
    ins = by_code[code]
    return minimum_capital(
        ins.multiplier,
        ins.snapshot_price,
        ins.snapshot_fx,
        ins.snapshot_ann_std,
        SETTINGS["risk_target"],
        idm=idm,
        weight=weight,
    )


capital_table = pd.DataFrame(
    {
        "alone ($000)": {c: min_capital(c, 1.0, 1.0) / 1e3 for c in by_code},
        "w=1/5, IDM 2.5 ($000)": {c: min_capital(c, 2.5, 0.2) / 1e3 for c in by_code},
        "weight in all 16": w16,
        f"all 16, IDM {idm16:.2f} ($000)": {
            c: min_capital(c, idm16, w16[c]) / 1e3 for c in by_code
        },
    }
).sort_values("alone ($000)")
capital_table.round(3)

# %% [markdown]
# Held alone, the requirements run from about \$49,000 (DAX) to about \$1.1 million
# (NASDAQ, a big contract with a multiplier of 20 on an index near 11,000). In the full
# handcrafted portfolio NASDAQ has a weight of only 1/64, and holding four contracts of it
# would need about **\$35 million**. That is the small-account problem: diversifying means
# smaller weights, and smaller weights mean more capital per instrument.
#
# ### Costs in Sharpe ratio units
#
# `sr_cost` is the cost of one trade as a fraction of one year's risk, so it is in the
# same units as a Sharpe ratio (03.2). An instrument trades for two reasons: the strategy
# itself (the turnover, here 5 a year) and the **rolls** from one contract to the next
# (00.2). The script's yearly cost is
#
# $$\text{cost}_i = \text{sr\_cost}_i \times (\text{rolls}_i + \text{turnover})$$
#
# and the instrument's expected Sharpe ratio after costs is $0.4 - \text{cost}_i$.

# %%
cost_table = pd.DataFrame(
    {
        "sr_cost": {c: ins.sr_cost for c, ins in by_code.items()},
        "rolls per year": {c: ins.rolls_per_year for c, ins in by_code.items()},
        "yearly cost (SR)": {
            c: risk_adjusted_cost(ins, SETTINGS["position_turnover"])
            for c, ins in by_code.items()
        },
    }
).sort_values("yearly cost (SR)")
cost_table["SR after costs"] = SETTINGS["pre_cost_sr"] - cost_table["yearly cost (SR)"]
cost_table.round(4)

# %% [markdown]
# Most instruments cost between 0.002 and 0.09 Sharpe ratio units a year, a small dent in
# 0.4. Two do not:
#
# - **MILKWET** costs about 3.2 a year (an `sr_cost` of 0.187, and 12 rolls a year).
# - **ETHANOL** costs about 244 a year, because its `sr_cost` of 14.38 is more than 75
#   times larger than any other in the file (the next largest is MILKWET's 0.187). That looks like an error in the source data (it is
#   logged as NOTE-003 in `docs/bug-log.md`). The algorithm will never pick it voluntarily,
#   but watch what happens when it is the *only* instrument left (Experiment section).
#
# An honest caveat: 03.2 pointed out that a roll is two trades (close the old contract,
# open the new one). The formula counts each roll once, so if `sr_cost` is the cost of a
# single trade, the roll part is understated by half. The script does not say which is
# meant; treat these costs as rough.
#
# ### Why more instruments raise the Sharpe ratio
#
# If every instrument has the same Sharpe ratio, a portfolio of several that do not move
# in lockstep has a *higher* Sharpe ratio than any one of them: the returns add up, but
# the risks partly cancel. Costs pull the other way, and so does minimum capital. The
# selection balances the three.
#
# ### The greedy algorithm
#
# 1. **First instrument.** Among the instruments that pass the minimum-capital test with
#    the rough guesses $w = 1/5$ and IDM = 2.5, take the one with the lowest yearly cost.
# 2. **Next instrument.** Try adding each remaining instrument in turn. For each candidate
#    portfolio, compute the handcrafted weights (02.3) and the IDM, check that *every*
#    member still passes minimum capital at its real weight, and compute the expected
#    Sharpe ratio. A portfolio that fails the capital check gets the Sharpe ratio
#    `MIN_CAPITAL_FAIL_SR` $= -999{,}999{,}999{,}999$, a **sentinel value** meaning "not
#    allowed". Add the candidate with the best Sharpe ratio.
# 3. **Stopping rule.** Keep going while the new Sharpe ratio is above 90% of the best seen
#    so far. The addition that breaks the rule is recorded, but the answer is the
#    portfolio *before* it.
#
# "Greedy" means each step takes the best move available and never revisits earlier
# choices. It is quick and easy to follow, but not guaranteed to find the best possible
# set. Note also that the rule does not stop at the peak: it keeps adding instruments
# while the Sharpe ratio stays within 10% of the best. Given how uncertain these estimates
# are (02.3), a slightly lower *estimated* Sharpe ratio with more instruments is a
# reasonable trade, since it depends less on any one market.

# %% [markdown]
# ## The maths, explained
#
# ### Expected portfolio Sharpe ratio
#
# Measure each sub-strategy's return in units of its own risk. Because it is risk
# targeted, its standard deviation is 1 in those units, and its expected return is its
# Sharpe ratio after costs, $S_i = S_{\text{pre}} - \text{cost}_i$ (with $S_{\text{pre}} =
# 0.4$ for all). For weights $w_i$ and correlation matrix $\rho$:
#
# - expected portfolio return: $\mu_p = \sum_i w_i\, S_i$;
# - portfolio standard deviation: $\sigma_p = \sqrt{w^\top \rho\, w}$ (02.1);
# - expected portfolio Sharpe ratio:
#
# $$S_p = \frac{\mu_p}{\sigma_p} = \frac{\sum_i w_i S_i}{\sqrt{w^\top \rho\, w}}
#   = \text{IDM} \times \sum_i w_i S_i$$
#
# since $\text{IDM} = 1/\sqrt{w^\top \rho\, w}$. A neat reading: **the portfolio Sharpe
# ratio is the weighted average Sharpe ratio, scaled up by the IDM.** One instrument with
# no costs gives 0.4; sixteen at the handcrafted weights, ignoring costs, would give
# $0.4 \times 2.08 \approx 0.83$.
#
# ### The same pre-cost Sharpe ratio for everyone
#
# Assuming every instrument has $S_{\text{pre}} = 0.4$ is the same humility as in 02.3:
# we cannot tell in advance which markets will do better, so the selection only
# distinguishes instruments by things we *can* estimate: costs, contract sizes and
# correlations.
#
# ### BUG-012: dividing by the variance
#
# The original computed $\sigma_p$ with a helper commented "returns the variance (NOT
# standard deviation)" and then forgot the square root, so its Sharpe ratio was
#
# $$S_p^{\text{bug}} = \frac{\mu_p}{w^\top \rho\, w} = \frac{\mu_p}{\sigma_p^2}
#   = S_p \times \text{IDM}$$
#
# The bug multiplies the correct Sharpe ratio by the IDM: diversification is rewarded
# **twice**. With a single instrument $\sigma_p = 1$ and nothing changes, but every
# diversified portfolio looks much better than it is, so the search runs longer and
# favours instruments that raise the IDM.
#
# ### The stopping rule in symbols
#
# After adding instrument number $k$, with $S^{(k)}$ the new Sharpe ratio and
# $S^{\max}_k = \max(S^{(1)}, \dots, S^{(k)})$, the search continues if
# $S^{(k)} > 0.9\, S^{\max}_k$ and stops otherwise.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: BUND's yearly cost
#
# BUND has `sr_cost` 0.00121 and 4 rolls a year. With a turnover of 5, what is its yearly
# cost in Sharpe ratio units? Use `by_code["BUND"].sr_cost` and
# `by_code["BUND"].rolls_per_year`.

# %%
bund_cost = None  # TODO: sr_cost x (rolls_per_year + turnover)

# %%
_checks.check_close(
    bund_cost,
    risk_adjusted_cost(by_code["BUND"], SETTINGS["position_turnover"]),
    "bund_cost",
)

# %% [markdown]
# ### Exercise 2: can a \$500,000 account start with NASDAQ?
#
# NASDAQ is the cheapest instrument to trade, so with \$50 million it is the first pick.
# Compute its minimum capital at the starting guesses ($w = 1/5$, IDM = 2.5, $\tau = 0.2$)
# with `min_capital` defined above, then say whether \$500,000 is enough (`True` or
# `False`).

# %%
nasdaq_min_capital = None  # TODO: min_capital("NASDAQ", idm=2.5, weight=0.2)
nasdaq_ok_500k = None  # TODO: True or False

# %%
_nasdaq = by_code["NASDAQ"]
_checks.check_close(
    nasdaq_min_capital,
    minimum_capital(
        _nasdaq.multiplier,
        _nasdaq.snapshot_price,
        _nasdaq.snapshot_fx,
        _nasdaq.snapshot_ann_std,
        0.2,
        idm=2.5,
        weight=0.2,
    ),
    "nasdaq_min_capital",
)
_checks.check_true(
    None
    if nasdaq_ok_500k is None
    else nasdaq_ok_500k == minimum_capital_ok(_nasdaq, 500_000, 0.2, 2.5, 0.2),
    "nasdaq_ok_500k",
    "compare the minimum capital with 500,000",
)

# %% [markdown]
# About \$2.27 million, so no.
#
# ### Exercise 3: the Sharpe ratio of NASDAQ + BUND
#
# Two instruments always split 50/50 under handcrafting. Compute the expected Sharpe ratio
# of the portfolio NASDAQ + BUND with the formula above: the weighted average of the two
# Sharpe ratios after costs, divided by $\sqrt{w^\top \rho\, w}$. Their correlation is
# `corr.loc["NASDAQ", "BUND"]` (about −0.11).

# %%
sr_nasdaq_bund = None  # TODO: (0.5*S_nasdaq + 0.5*S_bund) / sqrt(w' rho w)

# %%
_checks.check_close(
    sr_nasdaq_bund,
    portfolio_sharpe(
        ["NASDAQ", "BUND"],
        universe,
        corr,
        pre_cost_sr=0.4,
        position_turnover=5,
        capital=50_000_000,
        risk_target=0.2,
    ),
    "sr_nasdaq_bund",
)

# %% [markdown]
# About 0.59, up from about 0.40 for NASDAQ alone: the second instrument adds roughly half
# as much again.
#
# ### Exercise 4: reproduce the original's (buggy) number
#
# The original script's golden master (its output, saved by this project) is stored in
# `tests/fixtures/golden/4-selection/steps.parquet`. Its third row is the portfolio NASDAQ,
# BUND, SOYBEAN. Recompute the original's Sharpe ratio for it, dividing the expected
# return by the **variance** $w^\top \rho\, w$ instead of the standard deviation. The
# handcrafted weights are given.

# %%
# the repository's golden-master folder, found from where afts3 is installed
GOLDEN = Path(afts3.__file__).resolve().parents[2] / "tests" / "fixtures" / "golden"
original = pd.read_parquet(GOLDEN / "4-selection" / "steps.parquet")
fixed = pd.read_parquet(GOLDEN / "4-selection@BUG-012" / "steps.parquet")

three = ["NASDAQ", "BUND", "SOYBEAN"]
w3 = portfolio_weights(three, corr)
print(w3.to_dict())
print("original's SR for this portfolio:", original.loc[2, "sr"].round(4))

# %%
sr_bug = None  # TODO: sum(w_i * (0.4 - cost_i)) / (w @ rho @ w)

# %%
_checks.check_close(sr_bug, original.loc[2, "sr"], "sr_bug")
_checks.check_true(
    None
    if sr_bug is None
    else np.isclose(
        sr_bug,
        portfolio_sharpe(
            three,
            universe,
            corr,
            pre_cost_sr=0.4,
            position_turnover=5,
            capital=50_000_000,
            risk_target=0.2,
        )
        * diversification_multiplier(w3, corr),
    ),
    "the bug multiplies the SR by the IDM",
    "the buggy SR should equal the correct SR times the IDM",
)

# %% [markdown]
# About 1.14 instead of the correct 0.67: the IDM of this portfolio is about 1.71.
#
# ### Exercise 5: a \$500,000 account
#
# Run `static_selection` with the same settings but a capital of \$500,000 (hint:
# `{**SETTINGS, "capital": 500_000}`). Then write down the portfolio it chooses: the
# instruments of the **last step that passed the stopping rule**, which is the
# second-to-last entry (`steps_small[-2].selected`), as a list.

# %%
steps_small = None  # TODO: static_selection(universe, corr, **...)
chosen_small = None  # TODO: the list of instruments in steps_small[-2].selected

# %%
_steps_small = static_selection(universe, corr, **{**SETTINGS, "capital": 500_000})
_expected_small = list(_steps_small[-2].selected)
_checks.check_true(
    None if chosen_small is None else list(chosen_small) == _expected_small,
    "chosen_small",
    "take steps_small[-2].selected, the portfolio before the stopping rule fired",
)
if steps_small is not None:
    for step in steps_small:
        print(f"{' + '.join(step.selected):40s} SR {step.sr:.3f}")

# %% [markdown]
# What changes, compared with \$50 million?
#
# - **A different first pick.** NASDAQ fails minimum capital (Exercise 2), and so do BTP,
#   BUND, COPPER, GOLD, NOK and SOYBEAN at the starting guesses. CAC is the cheapest
#   instrument that passes.
# - **A much smaller portfolio.** BUND and then VIX are added. After that *every*
#   candidate fails the capital check: adding a fourth instrument would shrink some
#   member's weight (and the IDM would not rise enough to compensate) so far that it
#   could no longer hold four contracts. All candidates get the sentinel value, `argmax`
#   simply returns the first one in universe order (SOYBEAN), and the sentinel Sharpe
#   ratio stops the search. That last line names an instrument, but it means "nothing
#   fits".
# - **A lower expected Sharpe ratio**: about 0.64 with three instruments, against about
#   0.90 for the \$50 million answer. Small accounts pay for being small.

# %% [markdown]
# ## The library way
#
# `static_selection(universe, corr, *, capital, risk_target, approx_number_of_instruments,
# approx_idm, position_turnover, pre_cost_sr, stop_fraction=0.9)` returns a list of
# `SelectionStep(selected, sr)`, one per recorded state, the last being the addition that
# broke the stopping rule. The recipe `4-selection` runs it with `SETTINGS`:

# %%
result = run_recipe("4-selection")
steps = result.outputs["steps"]
library_steps = static_selection(universe, corr, **SETTINGS)
same = [("|".join(s.selected), s.sr) for s in library_steps] == list(
    zip(steps["selected"], steps["sr"])
)
print("recipe and static_selection agree:", same)
steps.assign(added=steps["selected"].str.split("|").str[-1])[["added", "sr"]]

# %%
n_instruments = steps["selected"].str.count(r"\|") + 1
best = steps["sr"].cummax()
fig, ax = plt.subplots()
ax.plot(n_instruments, steps["sr"], marker="o", label="expected SR after costs")
ax.plot(n_instruments, 0.9 * best, linestyle="--", color="grey", label="0.9 × best so far")
ax.set_xlabel("number of instruments")
ax.set_ylabel("Sharpe ratio")
ax.set_title("Greedy selection with $50 million")
ax.legend()
plt.show()

chosen = steps["selected"].iloc[-2].split("|")
print(f"chosen ({len(chosen)} instruments, SR {steps['sr'].iloc[-2]:.3f}):", chosen)
print(f"best SR {steps['sr'].max():.3f} with {n_instruments[steps['sr'].idxmax()]} instruments")

# %% [markdown]
# With \$50 million the expected Sharpe ratio climbs from about 0.40 (NASDAQ alone) to a
# peak of about 0.953 with nine instruments, then drifts down slowly. The stopping rule
# fires when EDOLLAR, the 14th, drops it to about 0.78, below $0.9 \times 0.953 \approx
# 0.858$. The answer is the 13 instruments before it (SR about 0.90). EDOLLAR hurts for
# two reasons: it is one of the more expensive instruments, and adding it re-shapes the
# handcrafted weights: BUND, US10 and EDOLLAR become their own half of the portfolio (as
# in 02.3), so half the risk sits in three correlated bonds and the IDM drops from about
# 2.37 to about 2.06.

# %%
thirteen = chosen
fourteen = steps["selected"].iloc[-1].split("|")
for label, sel in [("13 instruments", thirteen), ("plus EDOLLAR", fourteen)]:
    w = portfolio_weights(sel, corr)
    print(
        f"{label}: IDM {diversification_multiplier(w, corr):.2f}, "
        f"weight in BUND+US10+EDOLLAR {w.reindex(['BUND', 'US10', 'EDOLLAR']).sum():.0%}"
    )

# %% [markdown]
# ### BUG-012: two paths
#
# Now compare the original's path (with the bug) and the fixed one, both saved as golden
# masters:

# %%
paths = pd.DataFrame(
    {
        "original: added": original["selected"].str.split("|").str[-1],
        "original: SR": original["sr"],
        "fixed: added": fixed["selected"].str.split("|").str[-1],
        "fixed: SR": fixed["sr"],
    }
)
paths

# %%
fig, ax = plt.subplots()
for name, frame in [("original (BUG-012)", original), ("fixed", fixed)]:
    ax.plot(frame["selected"].str.count(r"\|") + 1, frame["sr"], marker="o", label=name)
ax.set_xlabel("number of instruments")
ax.set_ylabel("expected Sharpe ratio")
ax.set_title("The same greedy search, with and without the bug")
ax.legend()
plt.show()

# %% [markdown]
# The original's Sharpe ratio climbs to an implausible 2.375 with 11 instruments (an
# expected Sharpe ratio above 2 for a portfolio like this would be extraordinary). The
# fixed search peaks at 0.953 with nine. The first four choices agree (NASDAQ, BUND,
# SOYBEAN, SILVER); at the fifth (row 4 of the table) the original takes CAC and the
# fixed search COPPER, and from there the paths differ. Look at the candidates at that
# step under both formulas:

# %%
first_four = ["NASDAQ", "BUND", "SOYBEAN", "SILVER"]
kw = dict(pre_cost_sr=0.4, position_turnover=5, capital=50_000_000, risk_target=0.2)
rows = {}
for code in [c for c in by_code if c not in first_four]:
    candidate = first_four + [code]
    sr = portfolio_sharpe(candidate, universe, corr, **kw)
    idm = diversification_multiplier(portfolio_weights(candidate, corr), corr)
    rows[code] = {"fixed SR": sr, "IDM": idm, "original SR (= SR × IDM)": sr * idm}
step4 = pd.DataFrame(rows).T.sort_values("fixed SR", ascending=False)
step4.round(4).head(7)

# %% [markdown]
# Two lessons hide in this table:
#
# - **The bug changes the ranking.** Multiplying by the IDM favours candidates that raise
#   it (CAC: 2.146 against COPPER's 2.136), so the original picks CAC.
# - **The top candidates are nearly tied anyway.** With the correct formula COPPER, CAC
#   and BTP all give about 0.830–0.831. A difference in the third decimal of an
#   *estimated* Sharpe ratio means nothing: any of the three is an equally good pick, and
#   a slightly different correlation estimate would change the order. Read the selection
#   as "one reasonable set", not "the best set".
#
# Let's confirm that the bug explains the whole original path. Here is the greedy search
# written out in a few lines, run once with the correct Sharpe ratio and once with the
# buggy one:


# %%
def sharpe_fixed(selected):
    return portfolio_sharpe(selected, universe, corr, **kw)


def sharpe_bug(selected):
    sr = sharpe_fixed(selected)
    if sr == MIN_CAPITAL_FAIL_SR:
        return sr
    return sr * diversification_multiplier(portfolio_weights(selected, corr), corr)


def greedy(sharpe, stop_fraction=0.9):
    selected = [
        select_first_instrument(
            universe,
            approx_number_of_instruments=5,
            approx_idm=2.5,
            capital=50_000_000,
            risk_target=0.2,
            position_turnover=5,
        )
    ]
    current = best = sharpe(selected)
    path = [("|".join(selected), current)]
    while current > best * stop_fraction:
        candidates = [c for c in by_code if c not in selected]
        scores = [sharpe(selected + [c]) for c in candidates]
        selected = selected + [candidates[int(np.argmax(scores))]]
        current = sharpe(selected)
        best = max(best, current)
        path.append(("|".join(selected), current))
    return pd.DataFrame(path, columns=["selected", "sr"])


for name, sharpe, golden in [
    ("fixed", sharpe_fixed, fixed),
    ("buggy", sharpe_bug, original),
]:
    replay = greedy(sharpe)
    match = replay["selected"].tolist() == golden["selected"].tolist() and np.allclose(
        replay["sr"], golden["sr"]
    )
    print(f"{name} replay matches its golden master: {match}")

# %% [markdown]
# Both paths are reproduced exactly: the missing square root is the whole story.
#
# ### BUG-013: an order that changes from run to run
#
# To list the remaining candidates, the original wrote
# `list(set(all_instruments).difference(set(selected_instruments)))`. A Python `set` has
# no fixed order: for strings it depends on a random **hash seed** chosen when Python
# starts (the `PYTHONHASHSEED` environment variable fixes it). The same line can list the
# same names in a different order in three runs:

# %%
code = "print(list({'NASDAQ', 'BUND', 'SOYBEAN', 'SILVER', 'CAC', 'COPPER'}))"
for seed in ["0", "1", "2"]:
    run = subprocess.run(
        [sys.executable, "-c", code],
        env={**os.environ, "PYTHONHASHSEED": seed},
        capture_output=True,
        text=True,
        check=True,
    )
    print(f"PYTHONHASHSEED={seed}: {run.stdout.strip()}")

# %% [markdown]
# Order matters whenever two candidates tie: `argmax` returns the *first* of equal
# values. With the original, an exact tie would be resolved differently from run to run,
# and so would the "first candidate" picked when everything fails the capital check
# (Exercise 5). `afts3` keeps the universe order (the catalogue order) and gives ties to
# the first. On this data, with the golden masters generated under `PYTHONHASHSEED=0`, no
# exact ties occurred, so the results are the same; but the near-ties above show how
# little it would take.

# %% [markdown]
# ## Experiment
#
# How does the answer depend on capital? Each row is the portfolio chosen (the last step
# that passed the stopping rule) and the step that stopped the search:

# %%
sweep = {}
for capital in [50_000_000, 5_000_000, 1_000_000, 500_000, 250_000, 100_000]:
    run_steps = static_selection(universe, corr, **{**SETTINGS, "capital": capital})
    answer = run_steps[-2] if len(run_steps) > 1 else run_steps[-1]
    stop = run_steps[-1]
    if stop.sr == MIN_CAPITAL_FAIL_SR:
        stopped_by = "nothing fits (sentinel)"
    else:
        stopped_by = f"adding {stop.selected[-1]} (SR {stop.sr:.3f})"
    sweep[f"${capital:,}"] = {
        "instruments": len(answer.selected),
        "expected SR": round(answer.sr, 3),
        "chosen": ", ".join(answer.selected),
        "stopped by": stopped_by,
    }
pd.DataFrame(sweep).T

# %% [markdown]
# - From \$50 million down to \$5 million the answer shrinks from 13 to 9 instruments.
#   (The \$5 million answer even has the higher expected Sharpe ratio, 0.947 against
#   0.903: the stopping rule lets the larger account keep adding past the peak. Small
#   accounts do not do better.) At \$5 million the only remaining candidates that pass
#   the capital check are MILKWET and ETHANOL, whose yearly costs (about 3.2 and 244) are
#   far above the pre-cost Sharpe ratio of 0.4. Adding the less bad one, MILKWET, stops
#   the search.
# - At \$100,000 only DAX passes as a first instrument. The only second instrument that
#   passes the capital check is ETHANOL, whose outlying `sr_cost` (NOTE-003) gives the
#   pair an expected Sharpe ratio of about −173. The search stops and the answer is DAX
#   alone. If ETHANOL's cost really were that high, that is right; if it is a data
#   error, the algorithm cannot know.
#
# More things to try:
#
# - Change `pre_cost_sr` to 0.2 or 0.8, or `position_turnover` to 20. Which instruments
#   drop out when costs matter more?
# - Change `stop_fraction` to 0.99 or 0.5.
# - Give ETHANOL a typical cost (`dataclasses.replace(by_code["ETHANOL"], sr_cost=0.003)`
#   replaces it in a copy; rebuild `universe` with it) and rerun the \$100,000 case.
# - Use the correlation from March 2010 onwards only. Does the \$50 million answer change?

# %% [markdown]
# ## Pitfalls
#
# How much to trust this selection, honestly:
#
# - **In-sample, one correlation estimate.** One full-history correlation matrix, each pair
#   over its own period (02.3), feeds both the weights and the Sharpe ratios. 02.2 showed
#   how much correlations wander.
# - **Costs and contract sizes from one snapshot.** Prices, volatilities and costs change;
#   a minimum-capital test that passes today may fail next year.
# - **Assumed, not estimated, returns.** Every instrument gets the same pre-cost Sharpe
#   ratio (0.4) and the same turnover (5). The absolute numbers (0.95 and so on) are
#   products of those assumptions, not forecasts.
# - **Near ties.** Choices are often decided by the third decimal of an estimate. Do not
#   read meaning into the exact order.
# - **Roll costs** may be understated by half (each roll is two trades, counted once).
# - **Read the last step carefully.** It is the addition that *broke* the stopping rule;
#   when it shows the sentinel Sharpe ratio, it only means no candidate fitted.
# - **Data errors propagate.** ETHANOL's cost (NOTE-003) and its odd returns (02.3) come
#   straight from the source files.
# - **A missing square root** (BUG-012) turned a Sharpe ratio of 0.95 into 2.4 and changed
#   the choices. An implausibly good number is a reason to check the code, not to
#   celebrate.
# - **Not financial advice.** Paper trade first.

# %% [markdown]
# ## Recap
#
# - Minimum capital grows as weights shrink: four NASDAQ contracts at a 1/64 weight need
#   about \$35 million.
# - Yearly cost in Sharpe ratio units is `sr_cost × (rolls + turnover)`; most instruments
#   cost under 0.1, MILKWET about 3.2 and ETHANOL (a data outlier) about 244.
# - Expected portfolio Sharpe ratio = IDM × the weighted average Sharpe ratio after costs.
# - The greedy search starts with the cheapest affordable instrument, adds the best
#   candidate each step (re-handcrafting the weights and re-checking minimum capital), and
#   stops when the Sharpe ratio falls to 90% of the best.
# - With \$50 million: 13 instruments, expected SR about 0.90 (peak 0.953 with nine). With
#   \$500,000: CAC, BUND and VIX, about 0.64.
# - BUG-012 multiplied the Sharpe ratio by the IDM (peak 2.375 with 11 instruments);
#   BUG-013 made the candidate order depend on the hash seed.
#
# ## Glossary terms
#
# - **Small-account problem**, **snapshot**.
# - **Yearly cost in SR units**, **pre-cost Sharpe ratio**.
# - **Greedy algorithm**, **static instrument selection**, **stopping rule**, **sentinel
#   value**.
# - **Hash seed** (`PYTHONHASHSEED`).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 4 (choosing instruments).
# - `docs/bug-log.md`, entries BUG-012, BUG-013 and NOTE-003.
# - Next: Part III, *Trend following*, starting with notebook 03.1, *Trend filter: long
#   only*.
