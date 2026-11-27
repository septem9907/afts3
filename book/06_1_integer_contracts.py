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
# # 06.1 Why integer contracts break small portfolios
#
# ## Where this comes from
#
# Everything so far computed positions as fractions of a contract (a wanted position of 0.6
# contracts, say, or 1.6). A real account cannot do that. A futures contract is
# indivisible, so every position is a whole number, and when the account is small the
# difference between the fraction you want and the whole number you can hold is not a
# rounding detail. Chapter 25 starts from this problem. In the original script a comment says
# `## SET CAPITAL TO BE PITIFULLY SMALL SO OPTIMISATION HAS STUFF TO DO`: the small capital is
# chosen on purpose, to make the problem visible. This notebook measures the problem; 06.2
# then shows the chapter's answer, **dynamic optimisation**.
#
# | | |
# |---|---|
# | AFTS chapter | 25 (the problem that dynamic optimisation solves) |
# | Original file | `legacy/afts_original/chapter25.py` (`__main__`), with `chapter25objects_and_functions.py` (`weightPerContract`) |
# | `afts3` modules | `afts3.risk.sizing` (`weight_per_contract`, `minimum_capital`), `afts3.backtest.engine` (`round_positions`), `afts3.analytics.stats`, `afts3.chapters` |
# | Recipe id | `25` (`examples/configs/ch25_dynamic_optimisation.yaml`) |
# | Bug-log entries | [NOTE-004](../docs/bug-log.md) (P&L on unrounded positions, costs on rounded trades), [NOTE-017](../docs/bug-log.md) (unrounded and optimised returns cover different samples) |
#
# What the original does, read from the code: it builds the unrounded positions of four
# instruments (the S&P 500 micro, EUROSTX, US 10-year and US 2-year, a quarter of the
# portfolio each, capital 50 000, the same ewmac rules as before). The script comments on
# them with `## positions are generally less than one lot`, runs their returns, and then runs
# the optimiser on the same positions. It does **not** run a plain "round every position"
# version: that comparison is ours, added here. (One naming trap: the original's variable
# `perc_return_rounded_dict` holds the returns of the *optimised* positions, not of rounded ones.)

# %% [markdown]
# ## Why this matters
#
# Three reasons.
#
# 1. **Your account is probably small.** The book's numbers assume the position you want is a
#    fraction of a contract that costs a rounding error. With 50 000 in the account the
#    position you want is often *less than one contract*, and the rounding error is the
#    same size as the position.
# 2. **Rounding changes the portfolio, not just the size.** Rounding to zero removes an
#    instrument (and its diversification); rounding 0.6 up to 1 multiplies its risk by 1/0.6. We
#    measure both.
# 3. **Two traps in the comparison itself.** The original's P&L uses unrounded positions while
#    its costs use rounded ones (NOTE-004), and its unrounded and optimised returns start
#    in different years (NOTE-017). Both can make a table of Sharpe ratios mislead.

# %% [markdown]
# ## Learning objectives
#
# - Compute the **weight per contract** of an instrument, and the number of contracts a given
#   risk budget buys, by hand.
# - Measure how often a 50 000 portfolio's wanted position rounds to zero, and how that
#   changes with capital.
# - Explain what naive rounding does to the *risk* of each instrument and to the *number of
#   instruments held*.
# - Explain `round_positions` and NOTE-004: which part of the P&L sees rounding and which does not.
# - Explain NOTE-017 and compare Sharpe ratios on one common sample, with an honest idea of
#   how noisy they are.
#
# ## Prerequisites
#
# - 01.5 (position sizing, minimum capital, rounding error), 02.1 (FX and the IDM),
#   03.5 (buffering: the same "whole contracts" issue in a milder form), 04.2 (why a
#   Sharpe ratio from a few instruments is noisy).

# %% [markdown]
# ## Intuition first
#
# ### What one contract is worth, and what you may spend on it
#
# We load the four instruments of recipe 25 and look at one day. The engine's function
# `prepare_inputs` reads each instrument's prices, FX rate and volatility; the configuration
# gives the capital, the risk target and the weights.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.analytics.stats import calculate_stats
from afts3.backtest.engine import prepare_inputs, run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.risk.sizing import minimum_capital, weight_per_contract
from afts3.trading.costs import historic_costs

repo = ParquetRepository()
config = load_config(CONFIG_DIR / "ch25_dynamic_optimisation.yaml")
CODES = list(config.instruments)
inputs = prepare_inputs(config, repo)
print("instruments:", CODES)
print("capital:", config.capital, "| risk target:", config.risk_target, "| IDM:", config.idm)
print("instrument weights:", {c: config.instruments[c].weight for c in CODES})

# %% [markdown]
# Recipe 25 is a *dynamic optimisation* config. To see the problem we first want its plain
# relatives: the same positions left as fractions of a contract (`method: none`), and the same
# positions rounded to the nearest whole contract (`round_positions: true`; the switch is explained
# in "The library way" below). Both runs reuse the engine; they take a couple of seconds each.

# %%
plain = config.with_updates(position_management={"method": "none"})
unrounded = run_backtest(plain, repo)
rounded = run_backtest(plain.with_updates(round_positions=True), repo)
print(
    "unrounded positions:",
    unrounded.traded_positions.shape,
    "| first row:",
    unrounded.traded_positions.index[0].date(),
)

# %% [markdown]
# Now one day, `DAY`. The table below has one row per instrument; the columns are explained
# right after it.

# %%
DAY = pd.Timestamp("2019-06-14")


def last_before_or_on(series: pd.Series, day: pd.Timestamp) -> float:
    """The last value at or before ``day``."""
    return float(series.loc[:day].iloc[-1])


rows = {}
for c in CODES:
    item = inputs[c]
    price = last_before_or_on(item.current, DAY)
    fx = last_before_or_on(item.fx, DAY)
    ann_vol = last_before_or_on(item.vol.values, DAY)
    per_contract = float(weight_per_contract(price, fx, item.multiplier, config.capital))
    budget = config.risk_target * config.idm * config.instruments[c].weight
    rows[c] = {
        "contract value ($)": item.multiplier * price * fx,
        "weight per contract": per_contract,
        "annual vol": ann_vol,
        "annual risk of one contract (share of capital)": per_contract * ann_vol,
        "risk budget (share of capital)": budget,
        "contracts the budget buys": budget / (per_contract * ann_vol),
        "engine's average position": float(unrounded.average_positions[c].loc[DAY]),
        "capital for 4 contracts ($)": minimum_capital(
            item.multiplier,
            price,
            fx,
            ann_vol,
            config.risk_target,
            config.idm,
            config.instruments[c].weight,
        ),
    }
contract_table = pd.DataFrame(rows).T
contract_table.round(3)

# %% [markdown]
# How to read each column:
#
# - **contract value** is `multiplier × price × FX`: the notional value (00.2) of one contract in
#   dollars. For the bond futures it is above the whole 50 000 account (compare the column with
#   the capital).
# - **weight per contract** is that value divided by the capital. Futures are leveraged, so a
#   weight can exceed 1 (100% of capital): a weight per contract of 2 means one contract is worth
#   twice the account.
# - **annual risk of one contract** is the weight per contract times the annualised volatility: how
#   much of the account's value one contract swings by in a typical year (one standard
#   deviation).
# - **risk budget** is `risk target × IDM × instrument weight` (02.1): the share of capital this
#   instrument may put at risk when its forecast is average (10).
# - **contracts the budget buys** is the budget divided by the risk of one contract. It is the
#   *average position* of chapter 4: the position for an average forecast. The next column is the
#   engine's own average position; the two agree (checked in the next cell), so the
#   by-hand reading is right.
# - **capital for 4 contracts** applies 01.5's rule of thumb (hold at least four contracts) to
#   each instrument: compare it with the capital of the account.

# %%
print(
    "by hand equals the engine:",
    bool(
        np.allclose(
            contract_table["contracts the budget buys"],
            contract_table["engine's average position"],
        )
    ),
)
print("capital of the account:", config.capital)
print(
    "instruments with enough capital for four contracts:",
    int((contract_table["capital for 4 contracts ($)"] <= config.capital).sum()),
    "of",
    len(CODES),
)

# %% [markdown]
# So the position an *average* forecast asks for is a few contracts at most (the "contracts the
# budget buys" column), and the actual position is that number times the forecast over 10, so it
# moves up and down from there. With positions of that size, the question "how many whole
# contracts?" has a big effect on the answer. The last column and the print say the same
# thing in 01.5's terms: the capital in the account is below what four contracts would need.

# %% [markdown]
# ## The maths, explained
#
# ### From a wanted position to whole contracts
#
# Write $M$ for the multiplier, $P$ the price, $F$ the FX rate (units of base currency per unit
# of the instrument's currency) and $K$ the capital.
#
# $$ m = \frac{M \, P \, F}{K} \qquad n = \frac{w}{m} \qquad r = \operatorname{round}(n) $$
#
# - $m$ is the **weight per contract**: the share of capital one contract is worth.
# - $w$ is the **weight** you want: the position's value as a share of capital. $n = w/m$ is the
#   same thing in contracts, which is what the engine's positions are (they are *contracts*, as
#   in every earlier notebook).
# - $r$ is the whole number of contracts you can hold if you round to the nearest. This is **naive
#   rounding**. (`pandas` and `numpy` round a tie such as 0.5 to the nearest *even* number, so 0.5
#   rounds to 0 and 1.5 to 2; the cell below shows it.)
#
# Rounding leaves a gap of at most half a contract, $|r - n| \le 0.5$. In weight terms the gap is
# $(r - n)\,m$. Half a contract of an instrument with $m = 2$ is a gap of one whole account.
#
# ### What the gap does to risk
#
# The risk of a position in one instrument is the number of contracts times the risk of one
# contract. The risk of one contract does not change with rounding, so
#
# $$ \frac{\text{risk after rounding}}{\text{risk you wanted}} = \frac{|r|}{|n|} . $$
#
# - $n = 0.4$ gives $r = 0$: the ratio is 0. The instrument is gone, and with it whatever
#   diversification it brought.
# - $n = 0.6$ gives $r = 1$: the ratio is $1/0.6$, about 1.7. The instrument carries
#   two thirds more risk than intended.
# - $n = 3.4$ gives $r = 3$: the ratio is 0.88. The same half-contract matters little.
#
# The ratio does not depend on the capital except through $n$. Capital 10 times larger
# makes every $n$ 10 times larger, and the worst-case ratio shrinks from "anything between 0 and
# 2" to "within 10% of 1" for any position of at least five contracts. That is why this is a
# *small account* problem.

# %%
print("pandas rounds ties to even:", pd.Series([0.5, 1.5, 2.5]).round().tolist())

# %% [markdown]
# ## How often is the wanted position below one contract?
#
# From 2000 on (the sample the optimiser of 06.2 uses; see NOTE-017 below) we look at the
# unrounded positions of the plain run. A position is "below one contract" when its size is
# less than 1, and "rounds to zero" when it is less than 0.5 (or exactly 0.5, see the tie rule).

# %%
START = pd.Timestamp("2000-01-01")
rows = {}
for c in CODES:
    p = unrounded.traded_positions[c].loc[START:].dropna()
    rows[c] = {
        "first day": p.index[0].date(),
        "days": len(p),
        "median |position|": p.abs().median(),
        "share of days below 1 contract": (p.abs() < 1).mean(),
        "share of days that round to 0": (p.round() == 0).mean(),
    }
pd.DataFrame(rows).T.round(3)

# %% [markdown]
# The instruments differ a great deal, as the contract table predicted: look at which one needs
# the most days rounded to nothing and which the fewest. (EUROSTX only starts later; its
# "days" are those since then.) Here is how the positions of two of them look next to their
# rounded versions:

# %%
fig, axes = plt.subplots(2, 1, sharex=True, figsize=(9, 6))
window = slice("2016", "2022")
for ax, c in zip(axes, ["EUROSTX", "US10"]):
    ax.plot(unrounded.traded_positions[c].loc[window], label="wanted (unrounded)")
    ax.step(
        rounded.traded_positions[c].loc[window].index,
        rounded.traded_positions[c].loc[window],
        where="post",
        label="rounded",
    )
    ax.axhline(0, color="grey", linewidth=0.8)
    ax.set_title(c)
    ax.set_ylabel("contracts")
axes[0].legend()
plt.show()

# %% [markdown]
# The rounded line is a staircase around the wanted one. Where the wanted line stays between -0.5
# and 0.5 the staircase sits on zero and the instrument is simply not held. Where it hovers around
# 0.5 or 1.5 the staircase jumps between two levels.
#
# ### Capital changes everything
#
# The position the engine computes is proportional to the capital (the average position of chapter 4
# is capital times a share, over the risk of one contract). So the position at another capital is
# the 50 000 position times the ratio of capitals. We check that claim against a real run at ten
# times the capital, then use it to see how the share of days rounding to zero falls.

# %%
bigger = run_backtest(plain.with_updates(capital=10 * config.capital), repo)
both = unrounded.traded_positions.dropna().index.intersection(
    bigger.traded_positions.dropna().index
)
print(
    "ten times the capital gives ten times the positions:",
    bool(np.allclose(bigger.traded_positions.loc[both], 10 * unrounded.traded_positions.loc[both])),
)

rows = {}
for capital in [50_000, 500_000, 5_000_000, 50_000_000]:
    k = capital / config.capital
    rows[capital] = {
        c: (k * unrounded.traded_positions[c].loc[START:].dropna()).round().eq(0).mean()
        for c in CODES
    }
pd.DataFrame(rows).T.rename_axis("capital").round(3)

# %% [markdown]
# The share of days with nothing held shrinks fast as the capital grows. For the account in this
# book it is large for some instruments; at a capital of a few million it has almost gone.
# The same instruments, the same rules: only the size of the account changed.

# %% [markdown]
# ## What naive rounding does to risk and to diversification
#
# ### One day
#
# On `DAY`, the position we wanted, the whole contracts after rounding, and the ratio of risks
# from the maths section:

# %%
day_table = pd.DataFrame(
    {
        "wanted (contracts)": unrounded.traded_positions.loc[DAY],
        "rounded": rounded.traded_positions.loc[DAY],
    }
)
day_table["risk after / risk wanted"] = (
    day_table["rounded"].abs() / day_table["wanted (contracts)"].abs()
)
day_table.round(3)

# %% [markdown]
# Some instruments end up with more risk than intended and some with less, and all in a way
# the forecasts never asked for. What is the picture over the whole history?
#
# ### The whole sample
#
# For each instrument and each day with a wanted position, the ratio $|r|/|n|$:

# %%
rows = {}
for c in CODES:
    p = unrounded.traded_positions[c].loc[START:].dropna()
    p = p[p.abs() > 1e-9]
    ratio = p.round().abs() / p.abs()
    rows[c] = {
        "days": len(p),
        "median ratio": ratio.median(),
        "share of days at 0 (instrument gone)": (ratio == 0).mean(),
        "share of days above 1.5": (ratio > 1.5).mean(),
        "largest ratio": ratio.max(),
    }
pd.DataFrame(rows).T.round(3)

# %% [markdown]
# Two things to take from the table. First, the ratio is exactly 0 on a large share of days for some
# instruments, so they cannot contribute to the portfolio on those days. Second, on other days the
# ratio is well above 1: the instrument carries much more risk than the forecast asked for. The
# median ratio hides both, because the two effects pull in opposite directions.
#
# ### How many instruments are held?
#
# Diversification needs several instruments held at once. On the days when all four have a
# wanted position, how many does rounding leave in the portfolio?

# %%
common_days = unrounded.traded_positions.loc[START:].dropna(how="any")
held_wanted = (common_days.abs() > 1e-9).sum(axis=1)
held_rounded = (rounded.traded_positions.loc[common_days.index] != 0).sum(axis=1)
held_rounded.value_counts().sort_index().rename("days").rename_axis(
    "instruments held after rounding"
).to_frame()

# %%
print("days with all four instruments:", len(common_days), "| first:", common_days.index[0].date())
print("instruments wanted on every one of those days:", int(held_wanted.min()))
print("average number held after rounding:", round(float(held_rounded.mean()), 3))

# %% [markdown]
# On every one of these days the forecasts want all four instruments, and the table shows how
# many days rounding leaves with fewer. A portfolio of four instruments with an IDM of 2
# (02.1) is built on the assumption that the four are all there; with one or two missing, the
# portfolio is less diversified than that assumption, and the IDM no longer matches it.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: contracts and weight per contract, by hand
#
# On `DAY` the cell below hands you the price, FX rate, multiplier, capital, annualised
# volatility and risk budget of two instruments. Work out, with the formulas above and 01.5's
# position sizing:
#
# - `wpc_eurostx`: the weight per contract of EUROSTX.
# - `avg_us10`: the average position, in contracts, of US10 (the risk budget divided by the
#   annual risk of one contract, which is its weight per contract times its volatility).
# - `budget_multiple_us10`: how many risk budgets one contract of US10 uses (the annual risk of
#   one contract divided by the risk budget). Before running: is it above or below 1, and
#   what does that say about holding exactly one contract?

# %%
hand = {}
for c in ["EUROSTX", "US10"]:
    item = inputs[c]
    hand[c] = {
        "price": last_before_or_on(item.current, DAY),
        "fx": last_before_or_on(item.fx, DAY),
        "multiplier": item.multiplier,
        "ann_vol": last_before_or_on(item.vol.values, DAY),
        "risk_budget": config.risk_target * config.idm * config.instruments[c].weight,
    }
capital = config.capital
print(pd.DataFrame(hand).T)

# %%
wpc_eurostx = None  # TODO: multiplier * price * fx / capital, for EUROSTX
avg_us10 = None  # TODO: risk_budget / (weight per contract * ann_vol), for US10
budget_multiple_us10 = None  # TODO: (weight per contract * ann_vol) / risk_budget, for US10

# %%
_checks.check_close(
    wpc_eurostx,
    float(
        weight_per_contract(
            inputs["EUROSTX"].current.loc[DAY],
            inputs["EUROSTX"].fx.loc[:DAY].iloc[-1],
            inputs["EUROSTX"].multiplier,
            config.capital,
        )
    ),
    "wpc_eurostx",
)
_checks.check_close(avg_us10, float(unrounded.average_positions["US10"].loc[DAY]), "avg_us10")
_checks.check_close(
    budget_multiple_us10,
    1 / float(unrounded.average_positions["US10"].loc[DAY]),
    "budget_multiple_us10",
)

# %% [markdown]
# ### Exercise 2: the share of days that round to zero
#
# For EUROSTX and for US10, set `zero_eurostx` and `zero_us10` to the share of days from `START`
# on, among the days with a wanted position (the not-missing rows of
# `unrounded.traded_positions[code]`), on which the position rounds to 0. Use only
# `unrounded.traded_positions` and rounding. Before running: which one is larger, and is the
# larger one above or below one half?

# %%
zero_eurostx = None  # TODO: share of days with round(position) == 0, EUROSTX, from START
zero_us10 = None  # TODO: the same for US10


# %%
def _engine_zero_share(code: str) -> float:
    wanted = unrounded.traded_positions[code].loc[START:].dropna()
    return float((rounded.traded_positions[code].loc[wanted.index] == 0).mean())


_checks.check_close(zero_eurostx, _engine_zero_share("EUROSTX"), "zero_eurostx")
_checks.check_close(zero_us10, _engine_zero_share("US10"), "zero_us10")

# %% [markdown]
# (The check compares your number with the share of zero positions in the engine's own rounded
# run, which was produced by a different code path.)

# %% [markdown]
# ## The library way
#
# ### `round_positions`
#
# `StrategyConfig.round_positions` is a switch of the backtest engine. After the positions have
# been managed (buffered, optimised or left alone) it rounds each position to the nearest whole
# contract. The rounded run above is the same config with the switch on:
# `plain.with_updates(round_positions=True)`. Under dynamic optimisation the positions are
# already whole numbers, so the switch changes nothing there.
#
# We check the switch against plain rounding of the unrounded positions:

# %%
same = unrounded.traded_positions.round().fillna(0).equals(rounded.traded_positions.fillna(0))
print("round_positions equals rounding the unrounded positions:", same)

# %% [markdown]
# ### NOTE-004: P&L on the positions, costs on rounded trades
#
# The engine computes a day's P&L from the positions it is given. The cost of trading is computed
# from the *rounded* positions' trades (when costs are on), because only whole contracts can be
# traded (the original does the same in `chapter5.calculate_costs_deflated_for_vol`; NOTE-004). The
# two runs differ only in what the P&L sees: the unrounded run earns the return of the fractional
# position, the rounded run that of the whole contracts. Their costs are the same, which we can
# check directly: we feed both runs' held positions to the cost function `historic_costs` (which
# rounds its input before differencing, so it shows that the costs of the two position sets agree;
# the engine's returns use the same function):

# %%
cost_rows = {}
for c in CODES:
    kwargs = dict(vol=inputs[c].vol, cost_per_contract=inputs[c].cost_per_contract)
    cost_unrounded = historic_costs(unrounded.traded_positions[c], **kwargs).fillna(0)
    cost_rounded = historic_costs(rounded.traded_positions[c], **kwargs).fillna(0)
    cost_rows[c] = {
        "total cost, unrounded run": cost_unrounded.sum(),
        "total cost, rounded run": cost_rounded.sum(),
        "identical every day": bool(np.allclose(cost_unrounded, cost_rounded)),
    }
pd.DataFrame(cost_rows).T

# %% [markdown]
# Costs are identical, so any difference between the two runs' returns comes from the P&L of
# the held positions. NOTE-004 matters when you read the original's "unrounded" result: it is
# the return of a position nobody could hold, with the costs of one that could be. A small account
# would see the rounded run's P&L, not the unrounded one's.
#
# ### Comparing the runs, and the sample trap (NOTE-017)
#
# We also need the optimiser's returns (recipe 25, about 3 seconds; 06.2 explains how it works). The
# recipe reports the *unrounded* Sharpe ratio over its whole sample (from 1982) and the *optimised*
# one from 2000, because the optimiser's dates start at `DATA_START` (2000-01-01). Put next to each
# other these two numbers are not comparable (NOTE-017). The table shows each run on its own sample
# and on one common sample, the days on which the optimised run has a return.

# %%
recipe = run_recipe("25")
optimised_held = recipe.backtest.traded_positions
print(
    "recipe 25 holds whole numbers of contracts already:",
    bool((optimised_held == optimised_held.round()).all().all()),
)
optimised_returns = recipe.outputs["perc_return_agg"]
common = optimised_returns.dropna().index
runs = {
    "unrounded": unrounded.portfolio_returns,
    "naively rounded": rounded.portfolio_returns,
    "dynamic optimisation (recipe 25)": optimised_returns,
}
rows = {}
for name, returns in runs.items():
    own = returns.dropna()
    on_common = returns.reindex(common)
    stats = calculate_stats(on_common.dropna())
    rows[name] = {
        "first day": own.index[0].date(),
        "Sharpe, own sample": calculate_stats(own)["sharpe_ratio"],
        "Sharpe, common sample": stats["sharpe_ratio"],
        "annual std, common sample": stats["ann_std"],
    }
sharpe_table = pd.DataFrame(rows).T
print("common sample:", common[0].date(), "to", common[-1].date(), "|", len(common), "days")
print(
    "the recipe's own stats: unrounded",
    round(recipe.stats["unrounded"]["sharpe_ratio"], 4),
    ", optimised",
    round(recipe.stats["aggregate"]["sharpe_ratio"], 4),
)
sharpe_table.round(4)

# %% [markdown]
# Read the table in this order.
#
# - The recipe's own two numbers (the print above the table) are the ones the original script
#   puts side by side. They come from different samples. The unrounded run on its own
#   sample (first column of Sharpe ratios) is exactly the recipe's unrounded number.
# - On the common sample (second Sharpe column) the unrounded run changes: part of its history is
#   gone. The print below the table gives the size of that change; it is the sample effect.
# - How much do these Sharpe ratios mean? A rough standard error of a Sharpe ratio estimated from
#   $T$ years of independent daily returns is $\sqrt{(1 + S^2/2)/T}$ (a textbook approximation;
#   04.2). Here it is:

# %%
years = len(common) / 256
for name in runs:
    sr = float(sharpe_table.loc[name, "Sharpe, common sample"])
    print(
        f"{name}: Sharpe {sr:.3f}, rough standard error "
        f"{np.sqrt((1 + sr**2 / 2) / years):.3f} ({years:.1f} years)"
    )
gap = float(
    sharpe_table["Sharpe, common sample"].max() - sharpe_table["Sharpe, common sample"].min()
)
effect = float(
    sharpe_table.loc["unrounded", "Sharpe, common sample"]
    - sharpe_table.loc["unrounded", "Sharpe, own sample"]
)
print("largest gap between two runs on the common sample:", round(gap, 3))
print(
    "change of the unrounded run's Sharpe ratio from its own sample to the common sample:",
    round(effect, 3),
)

# %% [markdown]
# The sample effect is larger than the gap between the three runs on the common sample, and
# that gap is far smaller than one standard error. This one history of four
# instruments cannot tell the three apart by Sharpe ratio. (The three runs also share their
# forecasts, so a lot of their returns are shared; the uncertainty about their *difference* is
# smaller than this, but we have not measured it.) Use the table to see the sample trap, not to
# pick a winner. The "annual std" column shows all three above the 0.20 risk target, so that is
# not something rounding introduces; 06.4 looks at portfolio risk.
#
# One more number belongs to this comparison: contracts traded. Counting the contracts bought
# and sold from 2000 on:

# %%
traded = {
    "naively rounded": rounded.traded_positions.loc[START:]
    .ffill()
    .fillna(0)
    .diff()
    .abs()
    .sum()
    .sum(),
    "dynamic optimisation (recipe 25)": recipe.backtest.traded_positions.ffill()
    .fillna(0)
    .diff()
    .abs()
    .sum()
    .sum(),
}
print({k: int(v) for k, v in traded.items()})

# %% [markdown]
# (Rows with no position, such as before an instrument starts, count as holding 0, and an
# unpriced row keeps the last position, so no entry trade is missed and no round trip is invented.)
# Compare the two counts: they are the contracts bought and sold, and each trade costs money
# (03.2). 06.2 looks at how the optimiser trades.

# %% [markdown]
# ## Experiment
#
# - Change the capital in `plain.with_updates(capital=...)` to 200 000 or 1 000 000 and re-run
#   the share-of-zero and risk-ratio tables. Which instrument stops rounding to zero first?
# - Look at the table of contract values and risks: if you could add a fifth instrument to a 50 000
#   account, what would you want its weight per contract to be? (Try the micro contracts
#   in `afts3.instruments`.)
# - Replace nearest rounding by "round toward zero" (`np.trunc`) in your own copy of the risk-ratio
#   table. What happens to the share of days at ratio 0 and to the largest ratio?
# - Plot the ratio $|r|/|n|$ for US10 through time. In which years is the instrument most
#   often gone?

# %% [markdown]
# ## Pitfalls
#
# - **Positions are contracts, weights are shares of capital.** Futures are leveraged: a weight
#   per contract above 1 is normal.
# - **Rounding is not neutral.** It removes some instruments and inflates others, differently each
#   day.
# - **A table of Sharpe ratios on different samples proves nothing** (NOTE-017). Put the runs on
#   the same days, and say how noisy the numbers are.
# - **An unrounded result is not an account result** (NOTE-004). Its P&L is that of fractions you
#   cannot hold; its costs are those of whole contracts.
# - **Capital matters through the number of contracts.** A conclusion drawn at 50 000 need not hold
#   at 5 million, and the reverse.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - The **weight per contract** is `multiplier × price × FX / capital`; it can exceed 1, and
#   for the bond futures here it does. A position in contracts times its weight per contract
#   is its weight.
# - With 50 000 the wanted position of an instrument often **rounds to zero**, and for some
#   instruments it does so on a large share of days; the share falls quickly as capital grows.
# - **Naive rounding** changes the risk of an instrument by the ratio of the whole number to the
#   wanted number: 0 when it rounds to zero, up to 2 just above one half. It also leaves
#   fewer instruments held than the portfolio was designed for.
# - **`round_positions`** makes the engine hold whole contracts; **NOTE-004**: costs are always
#   charged on rounded trades, so the unrounded and rounded runs differ only in P&L.
# - **NOTE-017**: the unrounded and optimised returns start in different years; compare Sharpe
#   ratios on the **common sample**, and remember one history of four instruments is noisy.
#
# ## Glossary terms
#
# - **Weight per contract**, **Naive rounding**, **Common sample**, **Risk budget (of an
#   instrument)**.
# - **Rounding error**, **Notional value**, **Minimum capital** (existing terms).
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 25 (the problem of small
#   accounts).
# - Previous: 05.11, *Skew, and Part V wrap-up*.
# - Next: 06.2, *Dynamic optimisation*.
