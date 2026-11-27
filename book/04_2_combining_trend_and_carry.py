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
# # 04.2 Combining trend and carry
#
# ## Where this comes from
#
# Strategy 11 of AFTS: put the four carry rules of 04.1 and the three trend speeds of 03.6
# into one forecast. Carver's `chapter11.py` averages all seven forecasts with equal
# weights, multiplies by a **forecast diversification multiplier** looked up in a table
# for mixed rule sets, and caps at ±20. In `afts3` this is `combine_forecasts` with
# `get_fdm(7)` (the `combined` table), and the strategy is **recipe 11**.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 11 (Strategy 11: combined carry and trend) |
# | Original file | `legacy/afts_original/chapter11.py` (`calculate_combined_forecast`, `get_fdm`, `calculate_forecast`) |
# | `afts3` modules | `afts3.forecasts.combine.combine_forecasts`, `afts3.forecasts.scaling` (`get_fdm`, `FDM_TABLES`), `afts3.forecasts.registry.RuleInputs`, `afts3.backtest.engine.run_backtest` |
# | Recipe id | `11` (compared with `9` and `10`) |

# %% [markdown]
# ## Why this matters
#
# Trend and carry are different ideas that win and lose at different times. Combining
# rules that disagree is the cheapest risk reduction there is, but it does not guarantee a
# better backtest, and this notebook shows both sides honestly.

# %% [markdown]
# ## Learning objectives
#
# - Measure how correlated carry and trend forecasts are, and why that matters.
# - Choose **forecast weights** and see how the rule count tilts a combination.
# - Estimate the FDM for seven rules and compare it with Carver's table value 1.29.
# - Combine seven forecasts by hand and match recipe 11.
# - Compare recipes 9, 10 and 11 (and a fair trend-only benchmark) on Sharpe ratio,
#   drawdown and correlation of returns, and know when adding a strategy helps.
#
# ## Prerequisites
#
# - Notebook 03.6 (correlation, forecast weights, FDM).
# - Notebook 04.1 (carry forecasts, recipe 10).
# - Notebook 01.1 (Sharpe ratio, summed drawdowns).

# %% [markdown]
# ## Intuition first
#
# ### Two ideas, two opinions
#
# Trend asks "where has the price been going?". Carry asks "what would I earn if nothing
# changed?". Sometimes they agree (a market in a down-trend that is also in steep
# contango), often they do not. Let's look at the average carry forecast and the average
# trend forecast for natural gas.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.analytics.stats import calculate_drawdown, calculate_stats
from afts3.backtest.engine import run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.combine import combine_forecasts
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.carry import carry_forecast
from afts3.forecasts.rules.trend import ewmac_forecast
from afts3.forecasts.scaling import FDM_TABLES, get_fdm
from afts3.risk.volatility import blended_vol

repo = ParquetRepository()
CARRY_SPANS = [5, 20, 60, 120]
TREND_SPANS = [16, 32, 64]
RULES = [f"carry{s}" for s in CARRY_SPANS] + [f"ewmac{n}" for n in TREND_SPANS]


def rule_forecasts(code: str) -> pd.DataFrame:
    """The seven capped forecasts of recipe 11 for one instrument, one column each."""
    prices = repo.daily_prices(code)
    vol = blended_vol(prices["adjusted"], prices["current"])
    inputs = RuleInputs(prices["adjusted"], prices["current"], vol, repo.carry(code))
    columns = {f"carry{s}": carry_forecast(inputs, s) for s in CARRY_SPANS}
    columns.update({f"ewmac{n}": ewmac_forecast(inputs, n) for n in TREND_SPANS})
    return pd.DataFrame(columns)[RULES]


gas = rule_forecasts("GAS_US")
sp500 = rule_forecasts("SP500_micro")

carry_avg = gas[RULES[:4]].mean(axis=1)
trend_avg = gas[RULES[4:]].mean(axis=1)
ax = carry_avg.loc["2016":"2022"].plot(label="average carry forecast")
trend_avg.loc["2016":"2022"].plot(ax=ax, label="average trend forecast")
ax.axhline(0, color="black", linewidth=0.8)
ax.set_title("GAS_US: carry and trend forecasts")
ax.set_ylabel("forecast")
ax.legend()
plt.show()
print(f"correlation of the two averages, gas:   {carry_avg.corr(trend_avg):.2f}")
print(
    "correlation of the two averages, S&P 500: "
    f"{sp500[RULES[:4]].mean(axis=1).corr(sp500[RULES[4:]].mean(axis=1)):.2f}"
)

# %% [markdown]
# For gas the two ideas are moderately related (about 0.46: a falling gas market is often
# also in contango). For the S&P 500 they are almost unrelated (about 0.07). In 03.6 the
# three trend speeds had correlations of about 0.6 to 0.9 with each other. Lower
# correlation means more diversification, and so a larger FDM.

# %% [markdown]
# ## The maths, explained
#
# ### Forecast weights
#
# With $K$ rules, forecasts $f_1, \dots, f_K$ and **forecast weights** $w_1, \dots, w_K$
# (shares that add up to 1), the combined forecast is
#
# $$F = \text{cap}_{\pm 20}\Big(\text{FDM} \times \sum_{k=1}^{K} w_k f_k\Big)$$
#
# exactly as in 03.6. Recipe 11 uses **equal weights**, $w_k = 1/7$ for each of the seven
# rules. Carver's code says so in a comment ("Assumes equal forecast weights"). Notice
# what that implies: carry has four rules and trend three, so carry gets $4/7 \approx 57\%$
# of the weight and trend $3/7 \approx 43\%$. The split between the two *ideas* is an
# accident of how many spans each happens to have. An alternative is to give each idea
# half and split it equally among its rules: $1/8$ for each carry rule and $1/6$ for each
# trend rule.
#
# ### The FDM for seven rules
#
# As in 03.6, with correlation matrix $\rho$ of the forecasts,
#
# $$\text{FDM} = \frac{1}{\sqrt{w^\top \rho\, w}} .$$
#
# Carver's `combined` table, meant for mixed sets of rules, gives 1.29 for seven rules
# (`get_fdm(7)`). Compare the carry-only table, which gives just 1.04 for four rules: the
# four carry spans are highly correlated with each other, so averaging them diversifies
# little. Adding three trend rules that are only loosely related to carry diversifies
# much more.

# %%
print("combined table:", FDM_TABLES["combined"])
print("get_fdm(7):", get_fdm(7), "| get_fdm(4, 'carry'):", get_fdm(4, "carry"))

# %% [markdown]
# ### When does adding a strategy help?
#
# Combining also happens at the level of returns. Suppose strategy A has Sharpe ratio
# $S_A$ and strategy B has $S_B$, both scaled to the same volatility $\sigma$, with
# correlation $\rho$ between their returns. Put a small share $w$ of capital into B and
# $1 - w$ into A. The mix has
#
# - mean return $(1 - w)\mu_A + w\mu_B$ (where $\mu = S\sigma$ is each average return),
# - variance $\sigma^2\big[(1-w)^2 + w^2 + 2w(1-w)\rho\big]$.
#
# Differentiate the mix's Sharpe ratio (mean divided by standard deviation) with respect
# to $w$ and set $w = 0$; after simplifying, the slope is
#
# $$\frac{d\,\text{Sharpe}}{dw}\Big|_{w=0} = S_B - \rho\, S_A .$$
#
# So **a little of B improves A if and only if $S_B > \rho\, S_A$**; we will call this
# the **marginal Sharpe rule**. A strategy with a
# lower Sharpe ratio than A can still help, if it is not too correlated with A. But "a
# little" matters: put too much into a weak strategy and the Sharpe ratio falls again.

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: carry against trend
#
# What is the correlation between the gas `carry20` and `ewmac32` forecasts (columns of
# `gas`)?

# %%
corr_carry_trend = None  # TODO: correlation between gas["carry20"] and gas["ewmac32"]

# %%
_checks.check_close(
    corr_carry_trend, gas.corr().loc["carry20", "ewmac32"], "corr_carry_trend"
)

# %% [markdown]
# ### Exercise 2: the FDM for seven rules
#
# Stack the gas and S&P 500 forecasts (`pd.concat([gas, sp500])`), take their 7 × 7
# correlation matrix and compute the FDM with equal weights $w_k = 1/7$.

# %%
fdm_seven = None  # TODO: 1 / sqrt(w @ rho @ w) for the stacked forecasts

# %%
_rho = pd.concat([gas, sp500]).corr().to_numpy()
_w = np.full(7, 1 / 7)
_checks.check_close(fdm_seven, 1 / np.sqrt(_w @ _rho @ _w), "fdm_seven")

# %%
_helpers.show_stats(
    {
        "GAS_US": {"FDM": 1 / np.sqrt(_w @ gas.corr().to_numpy() @ _w)},
        "SP500_micro": {"FDM": 1 / np.sqrt(_w @ sp500.corr().to_numpy() @ _w)},
        "both, pooled": {"FDM": 1 / np.sqrt(_w @ _rho @ _w)},
        "book table (7 rules)": {"FDM": get_fdm(7)},
    }
)

# %% [markdown]
# The pooled estimate, about 1.27, is close to the table's 1.29. The S&P 500 alone gives
# a larger value (about 1.39) because its carry and trend forecasts are almost
# uncorrelated; gas gives about 1.27. As in 03.6: estimated in sample, from only two
# instruments.
#
# ### Exercise 3: recipe 11's forecast by hand
#
# Build `my_gas_forecast`: the row-wise mean of the seven gas forecasts, times
# `get_fdm(7)`, capped at ±20.

# %%
my_gas_forecast = None  # TODO: (gas.mean(axis=1) * get_fdm(7)).clip(-20, 20)

# %%
result11 = run_recipe("11")
_checks.check_close(
    my_gas_forecast,
    result11.outputs["forecast__gas"].reindex(gas.index),
    "my_gas_forecast",
)

# %% [markdown]
# ### Exercise 4: weights by idea, not by rule
#
# Write `style_weights`, a list of seven weights in the order of `RULES` (four carry
# rules, then three trend rules) that gives carry and trend half each, split equally
# within each idea.

# %%
print(RULES)
style_weights = None  # TODO: a list of 7 weights, carry rules first

# %%
_checks.check_close(style_weights, [1 / 8] * 4 + [1 / 6] * 3, "style_weights")

# %% [markdown]
# ## The library way
#
# Recipe 11 is recipe 10's configuration with the three trend rules added and the
# default (`combined`) FDM table (`examples/configs/ch11_trend_and_carry.yaml`):
#
# ```yaml
# rules:
#   - {rule: carry, span: 5}
#   - {rule: carry, span: 20}
#   - {rule: carry, span: 60}
#   - {rule: carry, span: 120}
#   - {rule: ewmac, fast_span: 16}
#   - {rule: ewmac, fast_span: 32}
#   - {rule: ewmac, fast_span: 64}
# fdm: auto
# ```
#
# Each rule can also take a `weight` (give one to every rule or to none);
# `combine_forecasts(forecasts, weights, fdm)` then uses them.
#
# ### A fair comparison
#
# Recipe 9 (trend, 03.6) traded the S&P 500 and **US 10-year bonds**; recipes 10 and 11
# trade the S&P 500 and **gas**. Comparing their aggregates mixes up "which rules" with
# "which instruments". So we also run recipe 9's three trend rules on recipe 11's
# instruments, and recipe 11 with the style weights of exercise 4.

# %%
result9, result10 = run_recipe("9"), run_recipe("10")
config11 = load_config(CONFIG_DIR / "ch11_trend_and_carry.yaml")
trend_rules = [r for r in config11.rules if r.rule == "ewmac"]
trend_only = run_backtest(
    config11.with_updates(name="trend_sp500_gas", rules=trend_rules, fdm_table="trend"),
    repo,
)
weighted_rules = [
    {**r.model_dump(), "weight": w}
    for r, w in zip(config11.rules, [1 / 8] * 4 + [1 / 6] * 3)
]
style11 = run_backtest(config11.with_updates(rules=weighted_rules), repo)

returns = pd.DataFrame(
    {
        "9: trend, SP500 + US10": result9.outputs["perc_return_agg"],
        "10: carry": result10.outputs["perc_return_agg"],
        "trend only, SP500 + GAS": trend_only.portfolio_returns,
        "11: trend + carry": result11.outputs["perc_return_agg"],
        "11, weights by idea": style11.portfolio_returns,
    }
)
_helpers.show_stats({name: calculate_stats(r.dropna()) for name, r in returns.items()})

# %% [markdown]
# (The rows match each backtest's own `stats["aggregate"]`.) And the correlations of
# daily returns:

# %%
returns.corr().round(2)

# %% [markdown]
# ### Exercise 5: should carry be added to trend?
#
# Using the rule from the maths section, with A = "trend only, SP500 + GAS" and B = "10:
# carry": compute `rho_ab`, the correlation of their daily returns (a value in the table
# above), and `carry_helps`, whether $S_B > \rho\, S_A$ holds (`True` or `False`). The
# Sharpe ratios are `trend_only.stats["aggregate"]["sharpe_ratio"]` and
# `result10.stats["aggregate"]["sharpe_ratio"]`.

# %%
rho_ab = None  # TODO: correlation of trend_only.portfolio_returns and recipe 10's returns
carry_helps = None  # TODO: True or False: S_B > rho_ab * S_A ?

# %%
_rho_ab = returns["trend only, SP500 + GAS"].corr(returns["10: carry"])
_s_a = trend_only.stats["aggregate"]["sharpe_ratio"]
_s_b = result10.stats["aggregate"]["sharpe_ratio"]
_checks.check_close(rho_ab, _rho_ab, "rho_ab")
_checks.check_true(
    None if carry_helps is None else carry_helps == bool(_s_b > _rho_ab * _s_a),
    "carry_helps",
    "compare S_B with rho_ab times S_A",
)

# %% [markdown]
# Now let us test the rule by mixing the two return series in different proportions:

# %%
pair = returns[["trend only, SP500 + GAS", "10: carry"]].dropna()
mix_sharpe = {
    f"{w:.0%} carry": calculate_stats((1 - w) * pair.iloc[:, 0] + w * pair.iloc[:, 1])[
        "sharpe_ratio"
    ]
    for w in [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]
}
pd.Series(mix_sharpe, name="Sharpe ratio").round(3)

# %% [markdown]
# Carry passes the test ($0.167 > 0.31 \times 0.4175 \approx 0.13$), and a 10% share of
# carry does nudge the Sharpe ratio up, very slightly (from 0.4175 to 0.4194). By 20% it is back
# below the trend-only value, and at 50% it is about 0.36. The two return series have
# somewhat different volatilities, so the rule is only approximate here, but the lesson
# holds: a weak strategy helps only in small doses.
#
# ### Drawdowns

# %%
fig, ax = plt.subplots()
for name in ["10: carry", "trend only, SP500 + GAS", "11: trend + carry"]:
    calculate_drawdown(returns[name].dropna()).plot(ax=ax, label=name)
ax.set_title("Drawdown of summed daily returns")
ax.set_ylabel("drawdown")
ax.legend()
plt.show()

# %% [markdown]
# Honest reading for these two instruments:
#
# - **Carry alone** (recipe 10) is the weakest: Sharpe ratio about 0.17, maximum summed
#   drawdown about 1.24 (124% of capital, summed; notebook 01.1).
# - **Trend alone** on the same instruments does best: Sharpe ratio about 0.42, maximum
#   drawdown about 0.53.
# - **Trend and carry** (recipe 11) lands in between: about 0.37, maximum drawdown about
#   0.73. Combining *forecasts* did not beat trend alone here.
# - Recipe 11 behaves mostly like carry: its returns correlate about 0.87 with recipe 10
#   and about 0.73 with trend only. Carry has 4 of the 7 weights, and the gas carry
#   forecasts are large (04.1: average size about 14 and often capped), so carry
#   dominates the combined forecast.
# - Giving each idea half the weight raises the Sharpe ratio to about 0.40, still below
#   trend alone. Do not pick weights from this table, though: choosing the weights that
#   look best afterwards is overfitting (00.4).
# - Recipe 9 is on different instruments (bonds instead of gas). Its returns correlate
#   about 0.51 with "trend only", with which it shares the S&P 500 trend part, and hardly
#   at all with carry (about −0.06).
# - Carver's case for combining rests on many instruments and decades. Two instruments,
#   one of which (the S&P 500) lost money from carry, are a small and unlucky sample for
#   carry: before 2009 the S&P 500 carry forecast was mostly negative, so recipe 10 was
#   mostly short through a long bull market (04.1). Diversification promises protection
#   from picking the wrong idea, not the best result (03.6).

# %% [markdown]
# ## Experiment
#
# - Repeat the comparison for each instrument separately: `result11.stats["gas"]` and
#   `result11.stats["sp500"]` against `trend_only.stats["GAS_US"]` and
#   `trend_only.stats["SP500_micro"]`. Where does carry help, and where does it hurt?
# - Try other weights, for example 25% carry and 75% trend, via `weight` in each rule.
#   Then remind yourself why choosing weights on the same data you test on is overfitting.
# - Compute the FDM for the style weights with $1/\sqrt{w^\top \rho w}$, using
#   `np.array(style_weights)` and the pooled correlation matrix. Is the table value 1.29
#   still a good choice?
# - Split the history into 1982–2002 and 2003–2022 and compare the Sharpe ratios of
#   recipe 10, trend only and recipe 11 in each half. Is the ranking stable?

# %% [markdown]
# ## Pitfalls
#
# - **Weights by rule count.** Equal weights per rule silently give more weight to the
#   idea with more variations. Decide the split between ideas first.
# - **Comparing backtests on different instruments.** Recipe 9 against recipe 11 compares
#   instruments as much as rules; build a fair benchmark.
# - **Picking the winner afterwards.** Any weight that looks best in a backtest is in
#   sample. Small differences in Sharpe ratio (0.37 against 0.40) are well within noise.
# - **Forgetting the FDM, or using the wrong table.** Seven mixed rules need the
#   `combined` table (1.29), not the carry table or the trend table.
# - **Expecting diversification to raise returns.** It mostly lowers the risk of a bad
#   choice; on a given history the combination can trail its best part.
# - **Not financial advice.** Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - Carry and trend forecasts are only loosely correlated (gas about 0.46, S&P 500 about
#   0.07), so combining them diversifies more than combining trend speeds.
# - Recipe 11 averages seven forecasts with equal weights (carry 4/7, trend 3/7), applies
#   the combined-table FDM 1.29 and caps at ±20; the pooled estimate from our data is
#   about 1.27.
# - A small share of strategy B improves strategy A when $S_B > \rho\, S_A$.
# - On these two instruments trend alone (Sharpe about 0.42) beat trend and carry (about
#   0.37), which beat carry alone (about 0.17). Diversification is protection, not a
#   promise.
#
# ## Glossary terms
#
# - **Forecast weights** (by rule and by idea), **combined FDM table**.
# - **Marginal Sharpe rule** ($S_B > \rho S_A$), **diversification**.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 11 (Strategy 11).
# - Robert Carver, *Systematic Trading* (2015), on forecast weights.
# - Next: 04.3, *Dynamically allocating between strategies*, then Part V, *Improving
#   forecasts*, which starts with 05.1, *Adjusted trend*.
