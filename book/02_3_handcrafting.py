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
# # 02.3 Handcrafting portfolio weights
#
# ## Where this comes from
#
# In 02.1 we split the capital 50/50 between two instruments. With 16 instruments, how
# much should each get? Carver's chapter 4 answers with **handcrafting**: group the
# instruments that move together, give each group an equal share, and repeat inside each
# group. His `chapter4_handcrafting.py` automates the grouping with **hierarchical
# clustering** of the correlation matrix. In `afts3` this is
# `afts3.portfolio.handcrafting`, and the recipe `4-handcrafting` runs it on the 16
# instruments of Carver's example returns file.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 4 (instrument weights by handcrafting) |
# | Original file | `legacy/afts_original/chapter4_handcrafting.py` (`cluster_correlation_matrix`, `arbitrary_split_for_asset_length`, `handcraftPortfolio.weights`) |
# | `afts3` modules | `afts3.portfolio.handcrafting` (`cluster_in_two`, `arbitrary_split`, `handcraft_weights`), `afts3.portfolio.correlation.diversification_multiplier` |
# | Recipe id | `4-handcrafting` |

# %% [markdown]
# ## Why this matters
#
# Instrument weights decide where your risk goes. Weights that look "optimal" on past data
# can be wildly wrong in the future; a simple rule you understand, that spreads risk over
# genuinely different groups of markets, is much harder to fool yourself with.

# %% [markdown]
# ## Learning objectives
#
# - Explain why Carver does not simply optimise weights on past data (**estimation
#   error**).
# - Measure how similar two instruments are by the **distance between their correlation
#   rows**, and merge groups with **complete linkage**.
# - Split a portfolio in two, give each half equal risk, and recurse to get weights.
# - Read the **trace** of splits for the 16 instruments and judge whether it makes sense.
# - Compute the weights of a 4-instrument portfolio by hand and check them with the
#   library.
# - Recognise when the clustering is arbitrary, and a silent failure in the original code
#   (BUG-014).
#
# ## Prerequisites
#
# - Notebook 02.1 (instrument weights, correlation, the IDM).
# - Notebook 02.2 (estimation noise in correlations).

# %% [markdown]
# ## Intuition first
#
# ### The data: 16 sub-strategies
#
# Carver ships a file of daily returns for 16 instruments (`example_returns()`). Each
# column is an instrument's **sub-strategy** return (02.1), so every column has been
# risk-targeted on its own. They are the raw material for the correlation matrix that
# drives this notebook and the next.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.cluster import hierarchy as sch
from scipy.spatial.distance import pdist, squareform

from afts3.chapters import run_recipe
from afts3.data.parquet import ParquetRepository
from afts3.portfolio.correlation import diversification_multiplier
from afts3.portfolio.handcrafting import (
    arbitrary_split,
    cluster_in_two,
    handcraft_weights,
)

repo = ParquetRepository()
returns = repo.example_returns()
corr = returns.corr()

catalogue = repo.catalogue()
_helpers.show_stats(
    {
        code: {
            "asset class": catalogue.get(code).asset_class,
            "first date": str(returns[code].first_valid_index().date()),
            "days": int(returns[code].count()),
        }
        for code in returns.columns
    }
)

# %% [markdown]
# Two things to notice before we use it:
#
# - **Different histories.** SILVER starts in 1970, BTP (Italian government bonds) only in
#   2010. `returns.corr()` uses, for each pair, only the days on which both have a value,
#   so each correlation in the matrix comes from a different period.
# - **One suspicious column.** ETHANOL has 507 days (out of 4,620) with returns above 50 in
#   absolute value, as large as about 66,000; no other column ever goes beyond 40. These
#   values are in Carver's original CSV too (it looks like a data error in the source).
#   They distort ETHANOL's correlations: without them its correlation with SOYBEAN would
#   be about 0.23 instead of 0.02. We test how much that matters for the weights in the
#   Experiment section.
#
# Here is the whole correlation matrix as a heat map (red: move together, blue: move
# opposite).

# %%
fig, ax = plt.subplots(figsize=(8, 7))
image = ax.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1)
ax.set_xticks(range(len(corr)), corr.columns, rotation=90)
ax.set_yticks(range(len(corr)), corr.columns)
ax.grid(False)
fig.colorbar(image, ax=ax, shrink=0.8, label="correlation")
ax.set_title("Correlations of the 16 example sub-strategies")
plt.show()

# %% [markdown]
# Most of the matrix is pale: these sub-strategies are mostly close to uncorrelated. A few
# blocks stand out: the bonds BUND, US10 and EDOLLAR (US short-term interest rates)
# together, the equity indices CAC, DAX and NASDAQ together with VIX, GOLD with SILVER,
# and SOYBEAN with CORN. (VIX moving *with* the equity indices may surprise you: these are
# strategy returns, not plain price changes, so do not read too much into signs here.)
#
# ### Why not just optimise?
#
# The textbook way to choose weights is **mean-variance optimisation**: given each
# instrument's expected Sharpe ratio and the correlation matrix, find the weights with the
# best portfolio Sharpe ratio. It is exact *if* you know the inputs. You do not. Take the
# three bonds, assume each sub-strategy has the same risk, and give them all an expected
# Sharpe ratio of 0.3. Then nudge US10's by 0.05 either way:

# %%
bonds = ["BUND", "US10", "EDOLLAR"]
rho_bonds = corr.loc[bonds, bonds].to_numpy()


def optimal_weights(sharpe_ratios):
    """Mean-variance weights for equal-risk assets: rho^-1 times SR, scaled to sum 1."""
    raw = np.linalg.solve(rho_bonds, np.array(sharpe_ratios))
    return raw / raw.sum()


_helpers.show_stats(
    {
        f"SR of US10 = {sr_us10}": dict(zip(bonds, optimal_weights([0.3, sr_us10, 0.3])))
        for sr_us10 in [0.25, 0.30, 0.35]
    }
)

# %% [markdown]
# A change of 0.05 in one Sharpe ratio moves US10's weight from 21% to 68%, or to
# *minus* 29% (a short position). How well can you know a Sharpe ratio? A standard
# approximation (Lo, 2002) for the standard error of a Sharpe ratio $S$ measured over $T$
# years of independent returns is $\sqrt{(1 + S^2/2)/T}$:

# %%
for years in [10, 20, 30]:
    print(f"{years} years of data: SR 0.3 +/- {np.sqrt((1 + 0.3**2 / 2) / years):.2f}")

# %% [markdown]
# Even with 30 years of data, a Sharpe ratio of 0.3 is uncertain by about ±0.19, four
# times the nudge that turned the weights upside down. That is **estimation error**: the
# optimiser treats noise as information and bets on it. Highly correlated instruments
# (US10 and EDOLLAR: 0.85) make it worse, because the optimiser can go long one and short
# the other to exploit a tiny difference that is probably not real.
#
# ### Handcrafting: equal shares for groups
#
# Carver's alternative ignores expected returns completely (assume every instrument is as
# good as any other) and uses only the correlations, which are estimated much more
# reliably than Sharpe ratios. The recipe:
#
# 1. Split the instruments into two groups, so that instruments that move together end up
#    in the same group.
# 2. Give each group half of the weight.
# 3. Repeat inside each group until a group has one or two instruments; a pair splits its
#    weight equally.
#
# Because every sub-strategy is risk-targeted, an equal *weight* means an equal *risk*
# share. Ten equity indices that all move together then share one half of the risk,
# instead of taking ten sixteenths of it as equal weights would.
#
# ### Who is similar to whom?
#
# How do we decide which instruments "move together"? Carver describes each instrument by
# its whole **row** of the correlation matrix: its correlations with every instrument.
# Two instruments are similar if they relate to *everybody* in a similar way. US10 and
# EDOLLAR, for example, are both clearly correlated with BUND (about 0.55) and relate to
# the equity indices in much the same way (about −0.15 with CAC, +0.1 with DAX), so their
# rows are close. GOLD's row looks nothing like theirs.

# %%
corr.loc[["US10", "EDOLLAR", "GOLD"]].round(2)

# %% [markdown]
# ### Clustering, step by step
#
# **Hierarchical clustering** starts with every instrument in a group of its own, then
# repeatedly merges the two closest groups until everything is in one group. The order of
# merges is shown by a **dendrogram**: the height at which two branches join is the
# distance at which their groups were merged. Cutting the tree just below the top join
# leaves two groups.

# %%
linked = sch.linkage(pdist(corr.to_numpy()), method="complete")
fig, ax = plt.subplots(figsize=(9, 4.5))
sch.dendrogram(linked, labels=list(corr.columns), ax=ax, leaf_rotation=90)
ax.set_ylabel("distance at merge")
ax.set_title("Complete-linkage clustering of the correlation rows")
ax.grid(False)
plt.show()

# %% [markdown]
# US10 and EDOLLAR merge first (distance about 0.22) and BUND joins them at about 0.72.
# The other thirteen instruments only come together at about 1.68, and the two branches
# meet at the top at about 2.21. Cutting below that top join gives a group of three bonds
# against a group of thirteen.

# %% [markdown]
# ## The maths, explained
#
# ### The distance between two correlation rows
#
# Write $\rho_{ik}$ for the correlation of instruments $i$ and $k$, and $n$ for the number
# of instruments. The distance between instruments $i$ and $j$ is the ordinary
# (Euclidean, "ruler") distance between their rows:
#
# $$d_{ij} = \sqrt{\sum_{k=1}^{n} (\rho_{ik} - \rho_{jk})^2}$$
#
# The sum runs over *every* instrument $k$, including $i$ and $j$ themselves (where one
# row has the 1 of the diagonal). Identical rows give $d = 0$. In scipy,
# `pdist(corr.to_numpy())` computes all pairwise distances at once (it treats each row as
# a point).
#
# ### Complete linkage
#
# Once groups contain several instruments, we need a distance between *groups*. **Complete
# linkage** uses the largest distance between any member of one group and any member of
# the other:
#
# $$D(A, B) = \max_{i \in A,\; j \in B} d_{ij}$$
#
# So two groups count as close only if *all* their members are close: a cautious rule that
# avoids chaining together instruments that are only similar to a neighbour of a
# neighbour. At each step the two groups with the smallest $D$ are merged.
#
# ### Cutting into two
#
# With $n$ instruments there are $n - 1$ merges. Stopping just before the last one leaves
# exactly two groups. The code does this by asking scipy's `fcluster` for the groups that
# are still apart at a distance a hair (0.000001) below the last merge height. If several
# merges happen at that same height (possible when distances tie exactly), this can leave
# three or more groups; then the code gives up on clustering and uses an
# **arbitrary split** instead: alternate instruments in column order go to group 1 and
# group 2.
#
# ### From splits to weights
#
# Each time an instrument's group is split, its share halves. A final pair shares
# equally. So an instrument that sits $s$ splits deep and ends in a group of $m$ (1 or 2)
# instruments gets
#
# $$w_i = \left(\tfrac12\right)^{s} \times \frac{1}{m}$$
#
# The weights always add up to 1, because each split hands on exactly the weight it was
# given. Note that the recursion **re-clusters** each group using only the correlations
# *within* that group (the rows get shorter), so the lower branches of the dendrogram
# above are a guide, not necessarily the exact splits.
#
# ### A note on the IDM
#
# The weights feed the IDM of 02.1, $1/\sqrt{w^\top \rho\, w}$. Handcrafting does *not*
# try to maximise it: it aims for risk spread over different groups, not for the largest
# possible diversification number on this particular matrix.

# %% [markdown]
# ## Build it yourself
#
# We use four instruments: the three bonds and GOLD. Look at their correlations first.

# %%
four = ["BUND", "US10", "EDOLLAR", "GOLD"]
corr4 = corr.loc[four, four]
corr4.round(3)

# %% [markdown]
# ### Exercise 1: distance between two rows
#
# Compute the distance $d$ between the rows of US10 and EDOLLAR *in this 4 × 4 matrix*
# (four terms under the square root). Hint: `corr4.loc["US10"] - corr4.loc["EDOLLAR"]`,
# then `np.sqrt(((...) ** 2).sum())`.

# %%
d_us10_edollar = None  # TODO: Euclidean distance between the two rows of corr4

# %%
_dist4 = pd.DataFrame(squareform(pdist(corr4.to_numpy())), index=four, columns=four)
_checks.check_close(d_us10_edollar, _dist4.loc["US10", "EDOLLAR"], "d_us10_edollar")

# %% [markdown]
# Here are all the distances. US10 and EDOLLAR are by far the closest pair, so they are
# merged first.

# %%
_dist4.round(3)

# %% [markdown]
# ### Exercise 2: complete linkage
#
# After US10 and EDOLLAR are merged into one group, what is the complete-linkage distance
# between that group and BUND? Use the distance table above.

# %%
d_group_bund = None  # TODO: the larger of d(US10, BUND) and d(EDOLLAR, BUND)

# %%
_linked4 = sch.linkage(pdist(corr4.to_numpy()), method="complete")
_checks.check_close(d_group_bund, _linked4[1, 2], "d_group_bund")

# %% [markdown]
# About 0.70, far below GOLD's distance to any bond (at least 1.57), so the second merge
# adds BUND to the US pair, and GOLD joins last.
#
# ### Exercise 3: the handcrafted weights by hand
#
# Cutting before the last merge splits {BUND, US10, EDOLLAR} from {GOLD}. Each side gets
# half. Inside the three bonds, the next split is {US10, EDOLLAR} against {BUND}. Write
# down the four weights.

# %%
weights4 = None  # TODO: a dict like {"BUND": ..., "US10": ..., "EDOLLAR": ..., "GOLD": ...}

# %%
_hc4 = handcraft_weights(corr4)
_checks.check_close(
    None if weights4 is None else pd.Series(weights4).reindex(four),
    _hc4.reindex(four),
    "weights4",
)

# %% [markdown]
# GOLD gets 50% on its own, BUND 25%, and US10 and EDOLLAR 12.5% each. Equal weights
# would put 75% of the risk into three bonds that move together.
#
# ### Exercise 4: which is more diversified?
#
# Compute the IDM of your handcrafted weights and of equal weights (25% each) with
# `diversification_multiplier(weights, corr4)` (weights as a pandas Series). Which is
# larger?

# %%
idm_handcrafted = None  # TODO: diversification_multiplier of the handcrafted weights
idm_equal = None  # TODO: diversification_multiplier of four weights of 0.25

# %%
_checks.check_close(
    idm_handcrafted, diversification_multiplier(_hc4, corr4), "idm_handcrafted"
)
_checks.check_close(
    idm_equal,
    diversification_multiplier(pd.Series(0.25, index=four), corr4),
    "idm_equal",
)
_checks.check_true(
    None if idm_handcrafted is None or idm_equal is None else idm_handcrafted > idm_equal,
    "handcrafting diversifies more here",
    "equal weights put three quarters of the risk into correlated bonds",
)

# %% [markdown]
# About 1.48 against 1.41: here handcrafting diversifies better, because it refuses to
# pile weight on the bond cluster. Hold that thought: on the full 16 instruments the
# comparison comes out the other way.

# %% [markdown]
# ## The library way
#
# - `cluster_in_two(corr)` returns the two groups (lists of names, in column order).
# - `arbitrary_split(names)` is the fallback: alternate names into two lists.
# - `handcraft_weights(corr, trace=None)` returns the weights as a Series; pass an empty
#   list as `trace` and every split is appended to it, depth first (a split, then
#   everything inside its first group, then its second group).
#
# The recipe `4-handcrafting` runs this on all 16 instruments and returns the weights and
# a table of splits (names joined by `|`).

# %%
result = run_recipe("4-handcrafting")
weights = result.outputs["weights"]
splits = result.outputs["splits"]
splits

# %% [markdown]
# Read the trace from the top (row numbers as shown on the left):
#
# - **Row 0: bonds against the rest.** {BUND, US10, EDOLLAR} get half the portfolio; the
#   other 13 instruments share the other half.
# - **Row 1:** inside the bonds, the US pair splits from BUND: BUND 25%, US10 and EDOLLAR
#   12.5% each.
# - **Row 2:** the 13 split into a "risk" group {BTP, CAC, DAX, NASDAQ, VIX} and a
#   commodities-and-FX group of eight. BTP lands with the equities: in this data it is
#   slightly positively correlated with them (0.18 with CAC) and almost unrelated to the
#   other bonds.
# - **Rows 3 to 5** peel the risk group apart one instrument at a time (BTP, then DAX,
#   then VIX), leaving CAC and NASDAQ with only 1/64 each.
# - **Rows 6 to 8** split the eight into metals-and-NOK and agriculture-and-ethanol, then
#   into pairs of 1/32 each.

# %%
ax = weights.sort_values().plot(kind="barh", title="Handcrafted weights, 16 instruments")
ax.axvline(1 / 16, color="black", linestyle="--", label="equal weight (1/16)")
ax.set_xlabel("instrument weight")
ax.legend()
plt.show()

our_trace = []
ours = handcraft_weights(corr, trace=our_trace)
print(f"sum of the weights: {weights.sum():.6f}")
print("number of splits in our trace:", len(our_trace))
print("largest gap to the recipe:", (ours.reindex(weights.index) - weights).abs().max())

# %%
equal = pd.Series(1 / 16, index=corr.columns)
print(f"IDM, handcrafted weights: {diversification_multiplier(weights, corr):.2f}")
print(f"IDM, equal weights:       {diversification_multiplier(equal, corr):.2f}")
print(f"weight in BUND+US10+EDOLLAR: {weights[bonds].sum():.0%}")

# %% [markdown]
# On the full set, handcrafting puts **half** the portfolio into three correlated bonds,
# and its IDM (about 2.08) is *lower* than that of equal weights (about 2.97). Is that a
# flaw? It is a consequence of the rule's one judgement: "the two groups at the top split
# deserve equal risk". The data says the bonds are the most distinct block, so they become
# one half. Whether three bonds should carry as much risk as thirteen other markets is a
# question the algorithm cannot answer for you. Carver's code applies the rule
# mechanically; when you apply it yourself, look at the trace and ask whether each split
# is a real difference or an accident of this sample.
#
# ### A silent failure: BUG-014
#
# The original code computed the distances with `sch.distance.pdist`, reaching scipy's
# distance module through `scipy.cluster.hierarchy`. Modern scipy no longer exposes it
# there:

# %%
print("scipy.cluster.hierarchy has 'distance':", hasattr(sch, "distance"))

# %% [markdown]
# On its own that would just be an error message. But the original wrapped the call in a
# **bare `except:`**, which catches *every* error, and fell back to the arbitrary split.
# Here is the same pattern, recursing like `handcraft_weights`:


# %%
def original_style_groups(c: pd.DataFrame) -> list[list[str]]:
    try:
        sch.distance.pdist(c.to_numpy())  # AttributeError on modern scipy
        return cluster_in_two(c)  # what old scipy versions would have reached
    except:  # noqa: E722 - the original's bare except hides the AttributeError
        return arbitrary_split(list(c.columns))


def original_style_weights(c: pd.DataFrame) -> pd.Series:
    names = list(c.columns)
    if len(names) <= 2:
        return pd.Series(1 / len(names), index=names)
    groups = original_style_groups(c)
    return pd.concat([original_style_weights(c.loc[g, g]) / 2 for g in groups])


silent = original_style_weights(corr)
print("distinct weights from the original on modern scipy:", sorted(set(silent.round(6))))

# %% [markdown]
# Every instrument gets 0.0625: plain equal weights, with no warning. The output *looks*
# like a sensible answer (it adds up to 1, nothing crashes), which is exactly why nobody
# notices. `afts3` imports `pdist` from `scipy.spatial.distance` and catches only the two
# errors the fallback is meant for (`ValueError` from scipy, and "more than two
# clusters"). Lesson for your own code: never catch every error; a crash you can see is
# far better than a wrong answer you cannot.

# %% [markdown]
# ## Experiment
#
# - Run `handcraft_weights` on `corr.loc[four + ["SILVER"], four + ["SILVER"]]`. Where
#   does SILVER go, and what happens to GOLD's weight?
# - Remove the ETHANOL outliers and recompute the trace:
#   `clean = returns.copy(); clean.loc[clean["ETHANOL"].abs() > 50, "ETHANOL"] = np.nan`,
#   then `handcraft_weights(clean.corr(), trace=t)`. (ETHANOL moves next to SOYBEAN and
#   CORN, and the weights change by at most 1/32.)
# - Group by asset class instead (`catalogue.get(code).asset_class`): give each class an
#   equal share and split it equally inside. Compare the IDM with the handcrafted one.
# - Compute the correlation from March 2010 onwards only (`returns.loc["2010-03":].corr()`,
#   when every instrument has data). Does the trace change?
# - Try `method="single"` or `"average"` in `sch.linkage` and draw the dendrogram again.

# %% [markdown]
# ## Pitfalls
#
# ### Arbitrary splits when clusters are unclear
#
# If the instruments are all roughly unrelated, there is no real structure to find, yet
# the rule still hands one of them 50%. With exactly zero correlations the distances tie,
# clustering returns more than two groups, and the code falls back to alternating names,
# so *column order* decides who stands alone:

# %%
names = ["A", "B", "C"]
identity = pd.DataFrame(np.eye(3), index=names, columns=names)
print(handcraft_weights(identity).to_dict())
reordered = identity.loc[["B", "C", "A"], ["B", "C", "A"]]
print(handcraft_weights(reordered).to_dict())

# %% [markdown]
# With real, nearly-zero correlations the choice is made by noise instead. For SOYBEAN,
# NOK and COPPER (pairwise correlations between about 0.05 and 0.10), the first and the
# second half of their shared history disagree on who stands alone, and so on who gets
# half of this little portfolio:

# %%
trio = returns[["SOYBEAN", "NOK", "COPPER"]].dropna()
half = len(trio) // 2
for label, part in [("first half", trio.iloc[:half]), ("second half", trio.iloc[half:])]:
    print(f"{label}: {cluster_in_two(part.corr())}")

# %% [markdown]
# When the structure is this weak, any split is as defensible as another; equal weights
# would be just as reasonable.
#
# ### Other pitfalls
#
# - **One correlation estimate, in hindsight.** These weights come from a single
#   full-history correlation matrix, with each pair measured over its own period. 02.2
#   showed how much correlations wander; a different sample can give a different trace.
# - **Unbalanced top split.** The rule gives equal risk to the two top groups however many
#   instruments they hold (here 3 against 13). Always read the trace.
# - **Not all sub-strategies have the same risk.** The rule assumes they do (risk
#   targeting only achieves it on average). In this file the yearly standard deviations
#   (daily ones × 16, in the file's units) range from about 13 (NOK) to about 39
#   (MILKWET), ETHANOL aside.
# - **Swallowed errors.** A bare `except:` turned a crash into plausible-looking equal
#   weights (BUG-014).
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - Optimised weights swing wildly with tiny changes in expected Sharpe ratios that we
#   cannot estimate anywhere near that precisely (estimation error).
# - Handcrafting uses only correlations: split into two groups of similar instruments,
#   give each half the weight, recurse; a pair shares equally.
# - Similarity is the Euclidean distance between correlation rows; groups are merged by
#   complete linkage (the largest member-to-member distance).
# - On the 16 example instruments the top split is three bonds against the rest, so BUND,
#   US10 and EDOLLAR carry half the weight and the IDM is about 2.08 (equal weights: about
#   2.97).
# - When there is no clear structure, splits are arbitrary (column order or noise).
# - The original silently returned equal weights on modern scipy because of a bare
#   `except:` (BUG-014).
#
# ## Glossary terms
#
# - **Handcrafting**, **mean-variance optimisation**, **estimation error**.
# - **Hierarchical clustering**, **correlation distance**, **complete linkage**,
#   **dendrogram**, **arbitrary split**.
# - **Trace (of splits)**, **silent failure (bare `except`)**.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 4 (handcrafting).
# - Robert Carver, *Systematic Trading* (2015), on handcrafting and why not to trust
#   optimisers.
# - Andrew Lo, "The Statistics of Sharpe Ratios", *Financial Analysts Journal* (2002).
# - `docs/bug-log.md`, entry BUG-014.
# - Next: notebook 02.4, *Choosing instruments*.
