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
# # 03.2 Trading costs and why they matter
#
# ## Where this comes from
#
# Strategy 5 of AFTS is the first strategy in the book that pays for its trades. Carver's
# `chapter5.py` charges a cost for every contract traded, scaled back through history in
# line with volatility. In `afts3` the cost model is `afts3.trading.costs` and the
# after-cost returns come from `afts3.backtest.pnl.perc_returns_with_costs`; recipes 5 to
# 11 all use them.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 5 (trading costs) |
# | Original file | `legacy/afts_original/chapter5.py` (`calculate_perc_returns_with_costs`, `calculate_costs_deflated_for_vol`, `calculate_deflated_costs`) |
# | `afts3` modules | `afts3.trading.costs` (`deflated_cost_per_contract`, `historic_costs`), `afts3.backtest.pnl.perc_returns_with_costs` |
# | Recipe id | `5` (and every later recipe) |

# %% [markdown]
# ## Why this matters
#
# Costs are the one part of a backtest you can be sure of: the future return of a rule is
# uncertain, but you will certainly pay every commission and spread. A strategy that looks
# good before costs and trades too much can lose money after them.

# %% [markdown]
# ## Learning objectives
#
# - Build the **cost per contract** of a trade from the bid-ask spread and the commission.
# - Express a cost in **risk-adjusted** units (Sharpe ratio units) and see why that is
#   the right yardstick.
# - Derive how the yearly **cost drag** follows from turnover, and check it on recipe 5.
# - Explain how Carver scales today's cost back through history, and why dividing by the
#   last volatility value is a deliberate **look-ahead** (bug log NOTE-001).
# - Compute the cost drag of recipe 5 as gross minus net average return.
#
# ## Prerequisites
#
# - Notebook 00.4 (commission, bid-ask spread, round trip).
# - Notebook 01.4 (`blended_vol` and `VolEstimate.daily_price_terms`).
# - Notebook 01.5 (turnover) and 03.1 (recipe 5).

# %% [markdown]
# ## Intuition first
#
# ### What one trade costs
#
# At any moment a futures market shows two prices: the **bid** (the best price someone
# will buy at, so the price *you* can sell at) and the **ask** or **offer** (the price you
# can buy at). The gap between them is the **bid-ask spread**, and halfway between them is
# the **mid price**, a fair estimate of what the contract is "worth". If you buy at the ask
# you pay half a spread above mid; if you sell at the bid you receive half a spread below
# mid. So each trade costs about **half the spread**, plus the broker's **commission**.
#
# For the micro E-mini S&P 500 (`SP500_micro`):
#
# - The smallest possible price step, the **tick size**, is 0.25 index points. In a busy
#   market the spread is usually one tick.
# - One index point is worth \$5 (the multiplier), so one tick is worth
#   $0.25 \times 5 = \$1.25$ and half a spread is \$0.625.
# - Add a commission of \$0.25 per contract (an assumption; real commissions depend on the
#   broker) and you get \$0.875 per contract per trade: the figure Carver uses.
#
# ### Why dollars are the wrong yardstick
#
# Is \$0.875 a lot? It depends on how much risk one contract carries. Today one
# `SP500_micro` contract moves about \$3,600 in a typical year; \$0.875 is a tiny fraction
# of that. Carver therefore measures costs **in units of risk**: the cost of a trade
# divided by the yearly dollar risk of one contract. The result is in Sharpe ratio units,
# directly comparable with the return per unit of risk you hope to earn.
#
# ### What did a trade cost in 1990?
#
# We only know today's cost. In 1990 the S&P 500 was around 360, ten times lower, so a
# contract was much smaller and a tick was worth far more of it. Carver assumes the cost
# of a trade is **proportional to the instrument's daily volatility in price points**, so
# the cost per unit of risk stays the same through history. To scale today's cost back he
# divides by **the last** volatility value in the data. That last value was not known in
# 1990: it is future information, a deliberate look-ahead that the bug log records as
# NOTE-001. We look at what it does below.

# %% [markdown]
# ## The maths, explained
#
# ### Cost per contract
#
# $$c = \tfrac12 \times \text{spread in ticks} \times \text{tick size} \times M
#   + \text{commission}$$
#
# - $M$: the multiplier (dollars per index point).
# - For `SP500_micro`: $\tfrac12 \times 1 \times 0.25 \times 5 + 0.25 = 0.875$.
#
# ### Risk-adjusted cost per trade
#
# One contract's yearly risk in dollars is $M \times p_t \times \sigma_t$ ($p_t$ the
# current price, $\sigma_t$ the yearly percentage volatility; notebook 01.3). Dividing:
#
# $$\text{SR cost per trade}_t = \frac{c_t}{M \times p_t \times \sigma_t}$$
#
# ### Deflating costs back through history
#
# Write $s_t$ for the **daily** volatility in price points, $s_t = p_t \sigma_t / 16$
# (`vol.daily_price_terms()`), and $T$ for the last day of the data. Carver's cost on day
# $t$ is
#
# $$c_t = c \times \frac{s_t}{s_T}$$
#
# Plug this into the SR cost: $s_t$ cancels (because $M p_t \sigma_t = 16 M s_t$) and
#
# $$\text{SR cost per trade}_t = \frac{c}{16\, M\, s_T}$$
#
# is **the same number every day**: today's risk-adjusted cost, applied to all of history.
# That is the whole idea of the deflation.
#
# ### From costs to a yearly drag
#
# Each day the account pays $|\Delta N_t| \times c_t$ (contracts traded times cost per
# contract; the position is **rounded** to whole contracts first, because you cannot trade
# a fraction of a contract). Divide by capital $C$ to get a percentage. Now use the average
# position $A_t$: in recipe 5 it is sized so that holding it would give a yearly risk of
# $\tau \times \text{IDM} \times w = 0.2 \times 1.5 \times 0.5 = 0.15$ of capital, that is
# $A_t \times M p_t \sigma_t = 0.15\, C$, or $A_t / C = 0.15 / (M p_t \sigma_t)$.
# Multiply and divide the day's cost by $A_t$:
#
# $$\frac{|\Delta N_t|\, c_t}{C} = \frac{|\Delta N_t|}{A_t} \times \frac{A_t}{C}
#   \times c_t = \frac{|\Delta N_t|}{A_t} \times 0.15 \times
#   \underbrace{\frac{c_t}{M p_t \sigma_t}}_{\text{SR cost per trade}}$$
#
# Add up over a year: $\sum |\Delta N_t| / A_t$ is the **turnover** of notebook 01.5. So
#
# $$\text{yearly cost drag} \approx \text{turnover} \times 0.15 \times
#   \text{SR cost per trade}$$
#
# - "Drag" is the amount by which costs lower the average yearly return.
# - Dividing the drag by the strategy's volatility gives it in Sharpe ratio units.
# - Futures must also be **rolled** (notebook 00.2): each roll is two trades of the whole
#   position. Carver's chapter 5 code leaves roll costs out ("doesn't include roll costs"),
#   and so does `afts3`; we estimate them in the Experiment section.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: cost per contract
#
# Using the tick size and multiplier from the catalogue, a spread of one tick and a
# commission of \$0.25, compute the cost of trading one `SP500_micro` contract.

# %%
import matplotlib.pyplot as plt
import pandas as pd

from afts3.backtest.engine import run_backtest
from afts3.backtest.pnl import perc_returns_with_costs
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.risk.turnover import annual_turnover
from afts3.trading.costs import deflated_cost_per_contract, historic_costs

repo = ParquetRepository()
sp500 = repo.catalogue().get("SP500_micro")
print("tick size:", sp500.tick_size, " multiplier:", sp500.multiplier)

# %%
cost_per_contract = None  # TODO: half the spread in dollars plus the commission

# %%
_checks.check_close(cost_per_contract, sp500.cost_per_contract, "cost_per_contract")

# %% [markdown]
# ### Exercise 2: the risk-adjusted cost of a trade
#
# Recipe 5 keeps its volatility estimate for each instrument in
# `result5.backtest.vols`. `vol.annual_price_terms()` is $p_t \times \sigma_t$, the yearly
# volatility in price points. Compute the SR cost per trade of `SP500_micro` on the
# **last** day of the data, with $c = 0.875$.

# %%
result5 = run_recipe("5")
vol = result5.backtest.vols["SP500_micro"]
print(f"last price: {vol.current_price.iloc[-1]}, last vol: {vol.values.iloc[-1]:.1%}")

# %%
sr_cost_per_trade = None  # TODO: 0.875 / (M * last yearly volatility in price points)

# %%
_checks.check_close(
    sr_cost_per_trade,
    0.875 / (vol.annual_price_terms().iloc[-1] * sp500.multiplier),
    "sr_cost_per_trade",
)

# %% [markdown]
# About 0.00024: one trade costs about a four-thousandth of a year's risk. Small, but
# strategies make many trades.
#
# ### Exercise 3: costs through history
#
# Build `my_deflated_cost`, Carver's cost per contract on every day: $0.875 \times
# s_t / s_T$, where $s_t$ is `vol.daily_price_terms()` and $s_T$ its last value
# (`.iloc[-1]`).

# %%
my_deflated_cost = None  # TODO: 0.875 * daily price vol / its last value

# %%
_checks.check_close(
    my_deflated_cost, deflated_cost_per_contract(vol, 0.875), "my_deflated_cost"
)

# %%
ax = deflated_cost_per_contract(vol, 0.875).plot(logy=True)
ax.set_title("SP500_micro: deflated cost per contract (log scale)")
ax.set_ylabel("US dollars per contract")
plt.show()

# %% [markdown]
# In the 1980s a trade cost a few cents per micro contract in this model; the cost then
# rises with the index level and jumps whenever volatility spikes (1987, 2008, 2020).
#
# ### Exercise 4: the daily costs of recipe 5
#
# Build `my_costs`, the dollar cost paid each day for `SP500_micro` in recipe 5: round the
# position to whole contracts, take the absolute day-to-day change (contracts traded) and
# multiply by your deflated cost.

# %%
prices = repo.daily_prices("SP500_micro")
position = result5.backtest.traded_positions["SP500_micro"].reindex(prices.index)

# %%
my_costs = None  # TODO: |change in rounded position| * deflated cost per contract

# %%
_checks.check_close(my_costs, historic_costs(position, vol, 0.875), "my_costs")

# %% [markdown]
# ### Exercise 5: the cost drag of recipe 5
#
# Below we run recipe 5's configuration again with `costs_enabled=False` (the **gross**
# result, before costs). Compute the yearly cost drag of the whole portfolio: the gross
# average yearly return minus recipe 5's **net** (after-cost) average yearly return, both
# from the `"aggregate"` statistics (`ann_mean`).

# %%
config5 = load_config(CONFIG_DIR / "ch05_trend_filter_long_only.yaml")
gross5 = run_backtest(config5.with_updates(costs_enabled=False), repo)
print("gross ann_mean:", gross5.stats["aggregate"]["ann_mean"])
print("net ann_mean:  ", result5.stats["aggregate"]["ann_mean"])

# %%
cost_drag = None  # TODO: gross minus net aggregate ann_mean

# %%
_gross = gross5.stats["aggregate"]["ann_mean"]
_checks.check_close(
    cost_drag, _gross - run_recipe("5").stats["aggregate"]["ann_mean"], "cost_drag"
)

# %% [markdown]
# About 0.09% a year, less than a hundredth of the 13% gross return. A slow long-only
# filter on two cheap markets barely notices its costs. That will not stay true as the
# rules get faster (notebook 03.5).

# %% [markdown]
# ## The library way
#
# `perc_returns_with_costs(position, adjusted, fx, multiplier, capital, vol, cost)` does
# all of the above for one instrument: gross P&L from the position held yesterday, minus
# `historic_costs`, converted to the base currency and divided by capital. The engine uses
# it whenever `costs_enabled` is true (the default).

# %%
fx = pd.Series(1.0, index=prices.index)
net_sp = perc_returns_with_costs(
    position, prices["adjusted"], fx, sp500.multiplier, 1_000_000, vol, 0.875
)
recipe_sp = result5.outputs["perc_return__sp500"].reindex(prices.index)
print("largest difference from recipe 5:", (net_sp - recipe_sp).abs().max())

# %% [markdown]
# Let's test the drag formula from the maths section on each instrument. (Recipe 5 uses
# \$5 per contract for `US10`, as Carver's `chapter5.py` does.)

# %%
rows = {}
for code, short, cost in [("SP500_micro", "sp500", 0.875), ("US10", "us10", 5.0)]:
    v = result5.backtest.vols[code]
    multiplier = repo.catalogue().get(code).multiplier
    sr_cost = cost / (v.annual_price_terms().iloc[-1] * multiplier)
    turnover = annual_turnover(
        result5.backtest.traded_positions[code].dropna(),
        result5.backtest.average_positions[code].dropna(),
    )
    rows[code] = {
        "SR cost per trade": sr_cost,
        "turnover": turnover,
        "predicted drag": turnover * 0.15 * sr_cost,
        "measured drag": gross5.stats[code]["ann_mean"]
        - result5.stats[short]["ann_mean"],
    }
pd.DataFrame.from_dict(rows, orient="index").round(6)

# %% [markdown]
# The prediction lands within a few percent of the measured drag (the small gap comes from
# rounding and from the turnover formula dividing by yesterday's average position). So the
# cost of a strategy is, to a good approximation, **cost per trade in risk units ×
# turnover**: halve either and you halve the drag.
#
# ### The look-ahead, made visible (NOTE-001)
#
# Pretend we had run this backtest at the end of 2019, with data up to then. The cost in
# 1990 would be scaled by the volatility on 31 December 2019 instead of 30 September 2022:

# %%
daily_vol = vol.daily_price_terms().dropna()
anchor_2022 = 0.875 * daily_vol / daily_vol.iloc[-1]
upto_2019 = daily_vol.loc[:"2019-12-31"]
anchor_2019 = 0.875 * upto_2019 / upto_2019.iloc[-1]
print(f"1990 cost, anchored on 2022-09-30: ${anchor_2022.loc['1990-01-02']:.3f}")
print(f"1990 cost, anchored on 2019-12-31: ${anchor_2019.loc['1990-01-02']:.3f}")

# %% [markdown]
# The same day in 1990 gets a cost about 2.5 times higher, only because the final day of
# the data changed (2022 was much more volatile, in price points, than the end of 2019).
# The look-ahead does not use future *returns* to make trading decisions, so it cannot
# make the rule look clever; it only sets the **level** of past costs, and it amounts to
# assuming that today's risk-adjusted cost applied in every year.
#
# One option that avoids future information is to choose the risk-adjusted cost **up
# front** (for example a cautious guess, before seeing the backtest) and set
# $c_t = \text{SR cost} \times M \times p_t \sigma_t$. It gives exactly Carver's numbers
# when the SR cost you pick equals today's:

# %%
def costs_from_sr(v, sr_cost: float, multiplier: float) -> pd.Series:
    """Cost per contract through history for a fixed risk-adjusted cost per trade."""
    return sr_cost * multiplier * v.annual_price_terms()


todays_sr_cost = 0.875 / (vol.annual_price_terms().iloc[-1] * 5)
same = costs_from_sr(vol, todays_sr_cost, 5)
carver = deflated_cost_per_contract(vol, 0.875)
print("largest difference from Carver's costs:", (same - carver).abs().max())

# %% [markdown]
# ## Experiment
#
# - The catalogue's `cost_per_contract` for `US10` is 9.5, not the 5 used in recipe 5. Run
#   recipe 5 with `instruments` updated to use 9.5 (hint: build the config from a dict with
#   `StrategyConfig.model_validate`, or edit a copy of the YAML) and compare the drag.
# - Multiply every cost by 10 (a very expensive broker, or an illiquid market). Does the
#   long-only filter survive?
# - **Roll costs.** Both instruments roll about 4 times a year, two trades each time.
#   Estimate the extra drag for `SP500_micro` as
#   `sr_cost * 2 * 4 * 0.15 * fraction_of_time_held` (about 0.7 for the long-only filter).
#   How does it compare with the trading drag in the table above?
# - Compute the SR cost per trade with a **constant** \$0.875 instead of the deflated
#   cost, over the whole history (`0.875 / (vol.annual_price_terms() * 5)`). How much does
#   it vary? This is what deflation is designed to remove.

# %% [markdown]
# ## Pitfalls
#
# - **Ignoring costs** makes fast strategies look far better than they are.
# - **Underestimating costs.** The model here leaves out roll costs, **slippage** (paying
#   more than the quoted spread when markets move or your order is large) and exchange
#   fees. Real costs are higher.
# - **Gross P&L on fractions, costs on whole contracts.** `perc_returns_with_costs` earns
#   the price change on the *unrounded* position but pays costs on the *rounded* one. With
#   large positions the difference is negligible; with one or two contracts it is not
#   (Part VI looks at trading small accounts).
# - **The deflation look-ahead** (NOTE-001): it sets the level of historical costs from
#   the last day of the data. Treat old cost numbers as an assumption, not a measurement.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - Cost per contract = half the spread (in dollars) + commission; \$0.875 for
#   `SP500_micro`.
# - Measure costs in risk units: SR cost per trade = $c / (M\, p\, \sigma)$.
# - Carver scales today's cost back in proportion to daily price volatility, which keeps
#   the SR cost constant; dividing by the last value is a deliberate look-ahead
#   (NOTE-001).
# - Yearly drag ≈ turnover × risk of the average position × SR cost per trade; for
#   recipe 5 it is only about 0.09% a year.
#
# ## Glossary terms
#
# - **Bid, ask (offer), mid price**, **tick size**.
# - **Cost per contract**, **risk-adjusted (SR) cost**, **cost drag**.
# - **Cost deflation**, **gross / net returns**, **slippage**.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 5 (trading costs).
# - `docs/bug-log.md`, entry NOTE-001; `docs/spec/spec-afts3.md`, section 13 (C2).
# - Next: notebook 03.3, *Long and short trend*.
