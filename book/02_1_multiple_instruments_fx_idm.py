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
# # 02.1 Multiple instruments, FX and the IDM
#
# ## Where this comes from
#
# Strategy 4 of AFTS: instead of one instrument, hold a **portfolio** of several, each
# sized with the variable risk targeting of Part I. Carver's `chapter4.py` gives every
# instrument a share of the capital (its **instrument weight**), converts foreign prices
# with **FX rates**, and scales all positions up by an **instrument diversification
# multiplier** (IDM), fixed at `idm = 1.5` in the script. In `afts3` the same strategy is
# **recipe 4**, and the IDM formula from Carver's instrument-selection script is
# `diversification_multiplier`.
#
# | | |
# |---|---|
# | AFTS chapter | Chapter 4 (Strategy 4: buy and hold a portfolio with variable risk) |
# | Original file | `legacy/afts_original/chapter4.py` (`create_fx_series_given_adjusted_prices`, `calculate_position_series_given_variable_risk_for_dict`, `aggregate_returns`); `legacy/afts_original/chapter4_static_instrument_selection.py` (`calculate_idm`) |
# | `afts3` modules | `afts3.risk.sizing.average_position`, `afts3.timeseries.align_to_index`, `afts3.analytics.returns.aggregate_returns`, `afts3.portfolio.correlation.diversification_multiplier` |
# | Recipe id | `4` |

# %% [markdown]
# ## Why this matters
#
# One instrument is one bet. Spreading the same risk budget over several instruments that
# do not move in lockstep gives a smoother ride, but only if you size each piece correctly,
# convert foreign prices into your own currency, and scale up for the risk that
# diversification removes.

# %% [markdown]
# ## Learning objectives
#
# - Split an account into **sub-strategies**, one per instrument, each with an instrument
#   weight, and add their returns into an account return.
# - Convert a foreign-currency future (EUROSTX, priced in euros) into US dollars with an
#   FX rate aligned by `align_to_index`, and explain the date-stamp bug BUG-010.
# - Derive the IDM $= 1/\sqrt{w^\top \rho\, w}$ from the variance of a portfolio.
# - Estimate the IDM of `SP500_micro` + `US10` from data and compare it with recipe 4's
#   1.5, honestly.
# - Predict what happens to your risk when correlations change.
#
# ## Prerequisites
#
# - Notebook 01.5 (position sizing: $N = C\tau / (M\,p\,x\,\sigma)$, the average position).
# - Notebook 01.4 (the blended volatility estimate $\sigma$).
# - Notebook 01.1 (standard deviation and variance).

# %% [markdown]
# ## Intuition first
#
# ### One account, several sub-strategies
#
# Carver thinks of a portfolio as a set of **sub-strategies**, one per instrument. Each
# sub-strategy trades its own slice of the account, the capital $C$ times its instrument
# weight $w_i$ (weights add up to 1). Each one is sized exactly as in Part I, only with
# $w_i C$ instead of $C$. Its profit, divided by the *whole* capital $C$, is its
# contribution to the account; the account's return is simply the sum of the
# contributions.
#
# Recipe 4 does this with two instruments, `SP500_micro` (US stocks) and `US10` (US
# 10-year government bonds), half the capital each, and holds both all the time (buy and
# hold).

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from afts3.analytics.returns import aggregate_returns
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.portfolio.correlation import diversification_multiplier
from afts3.risk.volatility import blended_vol, percentage_returns
from afts3.timeseries import align_to_index

repo = ParquetRepository()
result4 = run_recipe("4")
contributions = pd.DataFrame(
    {
        "SP500_micro": result4.outputs["perc_return__sp500"],
        "US10": result4.outputs["perc_return__us10"],
    }
)
account = result4.outputs["perc_return_agg"]

ax = contributions.cumsum().plot(title="Recipe 4: cumulative returns (no compounding)")
account.cumsum().plot(ax=ax, label="account (sum)", color="black")
ax.set_ylabel("cumulative return")
ax.legend()
plt.show()

gap = (aggregate_returns(contributions) - account).abs().max()
print("largest difference between the sum of contributions and the account:", gap)

# %% [markdown]
# The black account line is the sum of the two coloured lines (`aggregate_returns` adds
# them up day by day). Notice how the account climbs more steadily than either part: bad
# years for stocks were often fine years for bonds, and the other way round. Its Sharpe
# ratio is about 0.75, against about 0.50 for stocks alone and 0.56 for bonds alone:

# %%
_helpers.show_stats(
    {name: {"Sharpe ratio": s["sharpe_ratio"]} for name, s in result4.stats.items()}
)

# %% [markdown]
# ### Currencies: an instrument priced in euros
#
# Your account is in US dollars, but not every future is. **EUROSTX** (the Euro Stoxx 50
# equity index future, traded in Germany) is priced in euros: a one-point move is worth
# €10 per contract (its **multiplier**). To size it and to count its profits in dollars
# we need the **FX rate**, here the number of US dollars per euro.

# %%
catalogue = repo.catalogue()
eurostx = catalogue.get("EUROSTX")
print("EUROSTX:", eurostx.currency, "multiplier", eurostx.multiplier)

es_prices = repo.daily_prices("EUROSTX")
eur_fx = repo.fx_rate("EUR")
print(
    "EUROSTX prices from", es_prices.index[0].date(), "to", es_prices.index[-1].date()
)
print("EUR FX rates from", eur_fx.index[0].date(), "to", eur_fx.index[-1].date())

fig, axes = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
es_prices["current"].plot(ax=axes[0], title="EUROSTX price (euros)")
eur_fx.loc[es_prices.index[0] :].plot(ax=axes[1], title="EUR FX rate (US$ per euro)")
plt.tight_layout()
plt.show()

# %% [markdown]
# Two things need care.
#
# **1. Convert with the rate of the same day.** One contract's **notional value** in
# dollars is price × multiplier × FX rate, and a day's profit in dollars is
# contracts × price change × multiplier × FX rate. The FX rate also enters the position
# formula of Part I: $N = C \tau / (M\, p\, x\, \sigma)$, where $x$ is the FX rate.
#
# (Why not convert the whole notional value every day? With futures you only put down a
# deposit (the **margin**); you never pay the notional value. Your exposure to the euro
# itself is on the margin and on the profits and losses held in euros, which is far
# smaller than the notional. The `afts3` returns convert each day's profit at that day's
# rate.)
#
# **2. The FX dates and the price dates are not the same.** The FX file has rows on a few
# days when Eurex was shut, and it misses some days on which EUROSTX traded (data files
# have gaps).

# %%
fx_window = eur_fx.loc[es_prices.index[0] :]
print("EUROSTX days with no FX row:", len(es_prices.index.difference(eur_fx.index)))
print(
    "FX days with no EUROSTX price:", len(fx_window.index.difference(es_prices.index))
)

# %% [markdown]
# So a plain "look up the FX rate on each price date" would leave holes. The project's
# rule is to **align** sparse series with `align_to_index(series, index)`: each price date
# gets the *last known* FX rate at or before it (the usual **forward-fill**).

# %%
fx_aligned = align_to_index(eur_fx, es_prices.index)
print("missing FX values after alignment:", int(fx_aligned.isna().sum()))

last_date = es_prices.index[-1]
print(
    f"{last_date.date()}: price {es_prices['current'].iloc[-1]:.0f} EUR, "
    f"FX {fx_aligned.iloc[-1]:.4f} US$/EUR"
)

# %% [markdown]
# ### A real bug: the frozen euro (BUG-010)
#
# Carver's original `chapter4.py` aligned the FX rates with an *exact* lookup:
# `fx.reindex(price_dates).ffill()`. That only finds an FX row whose timestamp is
# *exactly* a price date (midnight). In the original `eur_fx.csv`, every row from
# 2019-10-24 on is stamped **23:00**, not midnight. The exact lookup found no match on
# any later day, and `ffill` copied the last match forward: the euro was frozen at about
# 1.11 dollars for three years while the real rate fell to about 0.98.
#
# The stored `afts3` data has midnight stamps (the conversion step normalises them, see
# `docs/bug-log.md`, BUG-010). Let's put the 23:00 stamps back on a copy to see the bug.

# %%
stamps = eur_fx.index.to_series()
late = stamps >= "2019-10-24"
fx_23h = eur_fx.copy()
fx_23h.index = pd.DatetimeIndex(
    np.where(late, stamps + pd.Timedelta(hours=23), stamps), name="date"
)

exact = fx_23h.reindex(es_prices.index).ffill()  # the original's way
aligned = align_to_index(fx_23h, es_prices.index)  # the afts3 way

since = "2019-09-01"
ax = fx_aligned.loc[since:].plot(label="true rate", color="black", linewidth=2.5)
exact.loc[since:].plot(ax=ax, label="exact reindex + ffill (original)")
aligned.loc[since:].plot(ax=ax, label="align_to_index", linestyle="--")
ax.set_title("EUR FX with 23:00 stamps")
ax.set_ylabel("US$ per euro")
ax.legend()
plt.show()

err_exact = (exact / fx_aligned - 1).loc["2019-10-25":].abs().max()
err_aligned = (aligned / fx_aligned - 1).abs().max()
print(f"largest error, exact reindex:  {err_exact:.1%}")
print(f"largest error, align_to_index: {err_aligned:.1%}")

# %% [markdown]
# With the exact lookup the euro is stuck at 1.1133 (the last midnight stamp) and the
# error reaches about 16%: EUROSTX positions and profits would be off by that much.
# `align_to_index` uses the last rate *at or before* each date, so with 23:00 stamps it
# is at worst one day late (an error of about 2% on the worst day). Normalising the stamps
# to midnight removes even that. Moral: timestamps are data too; check them.
#
# ### Why diversify, and what it does to risk
#
# Suppose each sub-strategy is sized for its slice: with weight $w = 0.5$ and risk target
# $\tau = 20\%$, each contributes a risk of $0.5 \times 20\% = 10\%$ of the account.
#
# - If the two always moved in lockstep (**correlation** $+1$), their risks would simply
#   add: $10\% + 10\% = 20\%$. Exactly on target.
# - If they were unrelated (correlation 0), good and bad days partly cancel. The account's
#   risk would be only $\sqrt{10\%^2 + 10\%^2} \approx 14.1\%$, well below the 20% we
#   wanted.
#
# **Diversification** lowers risk. That is good news, but if you have planned for 20% and
# take 14%, you are leaving return on the table. The fix is to scale *every* position up
# by the same factor, the **IDM**, so that the account is back on target. In the
# uncorrelated example that factor is $20 / 14.1 \approx 1.41$.

# %% [markdown]
# ## The maths, explained
#
# ### Correlation
#
# The **correlation** $\rho_{ij}$ of two return series $i$ and $j$ measures how closely
# they move together, from $-1$ (always opposite) through $0$ (no linear relationship) to
# $+1$ (perfect lockstep). With several series we collect all pairs in a **correlation
# matrix** $\rho$, with ones on the diagonal (every series is perfectly correlated with
# itself). In pandas: `returns.corr()`.
#
# ### The risk of a sum
#
# Let $r_i$ be the return contribution of sub-strategy $i$ and $R = \sum_i r_i$ the
# account return. For any two random quantities, the variance (standard deviation
# squared) of their sum is
#
# $$\operatorname{var}(r_1 + r_2) = \sigma_1^2 + \sigma_2^2 + 2\rho_{12}\,\sigma_1 \sigma_2$$
#
# where $\sigma_i$ is the standard deviation of $r_i$. With many sub-strategies this
# becomes a double sum over every pair, including each with itself:
#
# $$\operatorname{var}(R) = \sum_i \sum_j \rho_{ij}\, \sigma_i \sigma_j$$
#
# ### Each sub-strategy's risk
#
# Sub-strategy $i$ is risk-targeted on capital $w_i C$, so its *money* risk is
# $\tau\, w_i C$, and as a fraction of the whole account its risk is
# $\sigma_i = w_i \tau$. Put this into the double sum:
#
# $$\operatorname{var}(R) = \sum_i \sum_j \rho_{ij}\, w_i w_j\, \tau^2
#   = \tau^2\; w^\top \rho\, w$$
#
# $w^\top \rho\, w$ is just the matrix way of writing $\sum_i \sum_j w_i w_j \rho_{ij}$
# ($w$ is the column of weights; in numpy, `w @ rho @ w`). So the account's risk is
#
# $$\sigma_R = \tau \sqrt{w^\top \rho\, w}$$
#
# which is below $\tau$ unless every correlation is 1 (then $w^\top \rho w =
# (\sum_i w_i)^2 = 1$).
#
# ### The IDM
#
# Multiplying every position by a constant multiplies $\sigma_R$ by the same constant. To
# bring the risk back to $\tau$, multiply by
#
# $$\text{IDM} = \frac{1}{\sqrt{w^\top \rho\, w}}$$
#
# Each instrument's position becomes
#
# $$N_i = \frac{C \times \text{IDM} \times w_i \times \tau}{M_i \times p_i \times x_i
#   \times \sigma_i^{\%}}$$
#
# with $M_i$ the multiplier, $p_i$ the price, $x_i$ the FX rate and $\sigma_i^{\%}$ the
# instrument's yearly volatility as a fraction of its price (Part I). In `afts3` this is
# `average_position(capital, risk_target, idm, weight, fx, multiplier, vol)`.
#
# ### Two instruments, equal weights
#
# With $w = (\tfrac12, \tfrac12)$: $w^\top \rho w = \tfrac14(1 + 1 + 2\rho) =
# \tfrac{1+\rho}{2}$, so
#
# $$\text{IDM} = \sqrt{\frac{2}{1 + \rho}}$$
#
# The lower the correlation, the bigger the IDM:

# %%
for rho in [1.0, 0.75, 0.5, 0.25, 0.0, -0.25, -0.5]:
    print(f"correlation {rho:+.2f}  ->  IDM {np.sqrt(2 / (1 + rho)):.3f}")

# %% [markdown]
# Recipe 4's IDM of 1.5 corresponds to a correlation of $2/1.5^2 - 1 \approx -0.11$.
#
# Two honest remarks before we use real data:
#
# - The derivation assumes each sub-strategy really has risk $w_i \tau$, which risk
#   targeting only achieves on average (Part I).
# - Strictly, $\rho$ is the correlation of the *sub-strategy returns*. For buy and hold,
#   these are the instruments' percentage returns scaled by a slowly changing position, so
#   the two correlations are almost the same (we check this below).

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: one EUROSTX contract in dollars
#
# What was the notional value, in US dollars, of one EUROSTX contract on the last date of
# the data? Use `es_prices["current"]`, the multiplier `eurostx.multiplier` and the
# aligned FX rate `fx_aligned` (all on the same last date).

# %%
notional_usd = None  # TODO: last price x multiplier x last aligned FX rate

# %%
_checks.check_close(
    notional_usd,
    es_prices["current"].iloc[-1] * eurostx.multiplier * fx_aligned.iloc[-1],
    "notional_usd",
)

# %% [markdown]
# ### Exercise 2: recipe 4's US10 position by hand
#
# Recipe 4 uses capital $C$ = \$1,000,000, $\tau = 0.2$, IDM 1.5 and weight 0.5 for each
# instrument (see the config below). `US10` is priced in dollars, so $x = 1$. Compute the
# average position (in contracts) of `US10` on its last date with the formula above. The
# yearly volatility $\sigma^{\%}$ is the last value of `us10_vol.values`, the price the
# last `us10["current"]`, and the multiplier is `catalogue.get("US10").multiplier`.

# %%
config4 = load_config(CONFIG_DIR / "ch04_portfolio_buy_and_hold.yaml")
print("capital", config4.capital, "| tau", config4.risk_target, "| IDM", config4.idm)
print("weights", {code: spec.weight for code, spec in config4.instruments.items()})

us10 = repo.daily_prices("US10")
us10_vol = blended_vol(us10["adjusted"], us10["current"])

# %%
us10_position = None  # TODO: C * IDM * w * tau / (M * p * x * sigma) on the last date

# %%
_checks.check_close(
    us10_position,
    result4.outputs["average_position__us10"].dropna().iloc[-1],
    "us10_position",
)

# %% [markdown]
# About 16 contracts. Without the IDM it would be about 10.7: diversification lets each
# instrument carry a bigger position than its weight alone would allow.
#
# ### Exercise 3: how correlated are stocks and bonds?
#
# `daily` holds the daily percentage returns of the two instruments (one column each).
# What is their correlation over the whole history? Hint: `daily.corr()` gives the matrix
# (pandas uses only the days on which both have a return).

# %%
daily = pd.DataFrame(
    {
        code: percentage_returns(prices["adjusted"], prices["current"])
        for code, prices in {
            "SP500_micro": repo.daily_prices("SP500_micro"),
            "US10": us10,
        }.items()
    }
)

# %%
rho_daily = None  # TODO: correlation between daily["SP500_micro"] and daily["US10"]

# %%
_checks.check_close(rho_daily, daily.corr().loc["SP500_micro", "US10"], "rho_daily")

# %% [markdown]
# ### Exercise 4: the IDM from data
#
# With weights 50/50, compute the IDM from `rho_daily`, either with the two-instrument
# formula $\sqrt{2/(1+\rho)}$ or with the general $1/\sqrt{w^\top \rho\, w}$.

# %%
idm_estimate = None  # TODO: the IDM for 50/50 weights and correlation rho_daily

# %%
weights = pd.Series({"SP500_micro": 0.5, "US10": 0.5})
_checks.check_close(
    idm_estimate, diversification_multiplier(weights, daily.corr()), "idm_estimate"
)

# %% [markdown]
# About 1.42, a bit below recipe 4's 1.5. The full-history correlation is almost exactly
# zero (about −0.01), so the IDM is close to $\sqrt 2$.
#
# ### Exercise 5: how much risk does recipe 4 really take?
#
# If the true IDM is `idm_estimate` but recipe 4 uses 1.5, every position is
# $1.5 / \text{IDM}$ times too big, and the account's risk is $\tau \times 1.5 /
# \text{IDM}$. Compute that expected yearly risk (as a fraction, e.g. 0.2 for 20%).

# %%
expected_risk = None  # TODO: tau * 1.5 / idm_estimate

# %%
_idm_full = diversification_multiplier(weights, daily.corr())
_checks.check_close(
    expected_risk, config4.risk_target * config4.idm / _idm_full, "expected_risk"
)

# %%
_helpers.show_stats(
    {name: {"realised yearly risk": s["ann_std"]} for name, s in result4.stats.items()}
)

# %% [markdown]
# The prediction (about 21.1%) is very close to the account's realised risk (about
# 21.05%). Each sub-strategy realised about 15%, which is $\tau \times \text{IDM} \times
# w = 0.2 \times 1.5 \times 0.5$, as planned. Do not over-read the near-perfect match:
# the correlation was measured on the same history (in hindsight), and the next exercise
# shows that the full-history number hides two very different eras.
#
# ### Exercise 6: what if the correlation rises?
#
# Before 2000 US stocks and bonds tended to move *together*: their daily correlation from
# 1982 to 1999 was about +0.3. Compute the IDM for a correlation of 0.3 (`idm_high`) and
# the risk recipe 4 would then take with its fixed IDM of 1.5 (`risk_high`).

# %%
idm_high = None  # TODO: IDM for 50/50 weights and correlation 0.3
risk_high = None  # TODO: tau * 1.5 / idm_high

# %%
_corr_high = pd.DataFrame(
    [[1.0, 0.3], [0.3, 1.0]], index=weights.index, columns=weights.index
)
_idm_high = diversification_multiplier(weights, _corr_high)
_checks.check_close(idm_high, _idm_high, "idm_high")
_checks.check_close(
    risk_high, config4.risk_target * config4.idm / _idm_high, "risk_high"
)
_checks.check_true(
    None if idm_high is None else idm_high < _idm_full,
    "higher correlation gives a lower IDM",
    "with more correlated instruments there is less diversification to make up for",
)

# %% [markdown]
# Now look at what really happened in the two eras:

# %%
periods = {"1982-1999": ("1982", "1999"), "2000-2022": ("2000", "2022")}
rows = {}
for name, (start, end) in periods.items():
    rho = daily.loc[start:end].corr().loc["SP500_micro", "US10"]
    idm = diversification_multiplier(weights, daily.loc[start:end].corr())
    rows[name] = {
        "correlation": rho,
        "IDM": idm,
        "predicted risk with IDM 1.5": config4.risk_target * config4.idm / idm,
        "realised risk": account.loc[start:end].std() * 16,
    }
_helpers.show_stats(rows)

# %% [markdown]
# The prediction works in both eras: about 24% realised risk before 2000, when stocks and
# bonds moved together, and about 18% after, when they mostly moved in opposite
# directions (×16 turns a daily standard deviation into a yearly one, as in Part I). The
# full-history 21% is an average of the two. A fixed IDM is only as good as the
# correlation you assume, and correlations change. Notebook 02.2 estimates them from the
# past, week by week.

# %% [markdown]
# ## The library way
#
# `diversification_multiplier(weights, corr)` takes a Series of weights and a correlation
# matrix (DataFrame) and returns $1/\sqrt{w^\top \rho\, w}$ (1.0 for a single
# instrument). In a strategy configuration the IDM is just a number, together with the
# weights; recipe 4's `examples/configs/ch04_portfolio_buy_and_hold.yaml` reads:
#
# ```yaml
# capital: 1_000_000
# risk_target: 0.20
# idm: 1.5
# instruments:
#   SP500_micro: {weight: 0.5}
#   US10: {weight: 0.5, cost_per_contract: 5}
# forecast_mode: none
# costs_enabled: false
# ```
#
# The backtest engine looks up each instrument's currency in the catalogue, aligns its FX
# rate with `align_to_index`, and sizes it with `average_position`. To see FX in action,
# add EUROSTX with `with_updates` (a validated copy of a config) and three equal weights.

# %%
from afts3.backtest.engine import run_backtest

third = 1 / 3
config3 = config4.with_updates(
    idm=1.5,
    instruments={
        "SP500_micro": {"weight": third},
        "US10": {"weight": third},
        "EUROSTX": {"weight": third},
    },
)
result3 = run_backtest(config3, repo)

es_vol = result3.vols["EUROSTX"].values
by_hand = (
    config3.capital
    * config3.idm
    * third
    * config3.risk_target
    / (eurostx.multiplier * es_prices["current"] * fx_aligned * es_vol)
)
engine = result3.average_positions["EUROSTX"].dropna()
print("EUROSTX average position on the last date:", round(engine.iloc[-1], 2))
print("largest gap to the formula by hand:", (by_hand - engine).abs().max())

# %% [markdown]
# The engine's EUROSTX position matches the formula with the FX rate included. Beware of
# one thing in this experiment: EUROSTX data only starts in 2014, so before that the
# account holds just two of its three slices and takes much less risk than planned. (The
# IDM of 1.5 is also only a guess here; try estimating it from the three instruments'
# correlations since 2014.)

# %% [markdown]
# ## Experiment
#
# - Change the weights to 70% stocks / 30% bonds and compute the IDM with
#   `diversification_multiplier`. Is it bigger or smaller than at 50/50?
# - Compute `daily.corr()` decade by decade (`daily.loc["1990":"1999"]`, ...). How much
#   does the IDM move around?
# - Recompute the IDM with the correlation of the *sub-strategy* returns in
#   `contributions` instead of the price returns in `daily`. Is it different?
# - Add `US2` (two-year US bonds) as a third instrument. US2 and US10 are highly
#   correlated: how much does a third instrument raise the IDM?
# - In the three-instrument backtest, compare `calculate_stats` (from
#   `afts3.analytics.stats`) on `result3.portfolio_returns.loc["2015":]` with the whole
#   history.

# %% [markdown]
# ## Pitfalls
#
# - **Hindsight.** Our IDM of 1.42 used correlations from the whole history, which you
#   could not have known in 1982. Notebook 02.2 shows how to estimate them from the past
#   only.
# - **Correlations change.** Stocks and bonds went from about +0.3 before 2000 to about
#   −0.3 after, which moved the "right" IDM from about 1.24 to about 1.67. Correlations
#   also tend to jump in crises (02.2).
# - **A big IDM means big leverage.** Low or negative correlations give large IDMs, and so
#   large positions. If the correlation then rises, risk overshoots, as in Exercise 6.
#   Carver recommends capping the IDM (at 2.5 in his books; his instrument-selection
#   script, notebook 02.4, also assumes 2.5); an in-sample estimate is a guide, not a
#   fact.
# - **FX direction and dates.** The repository's rates are *US dollars per unit of
#   foreign currency*; using the inverse would be badly wrong. Align FX with
#   `align_to_index`, never with an exact `reindex(...).ffill()` (BUG-010).
# - **Instruments with different histories.** Before an instrument's data starts, its
#   slice of the account sits idle and the account takes less risk than planned.
# - **Not financial advice.** Paper trade first.

# %% [markdown]
# ## Recap
#
# - A portfolio is a set of sub-strategies: each gets weight $w_i$ of the capital and is
#   risk-targeted on it; the account return is the sum of their contributions.
# - Foreign-currency instruments need an FX rate on every price date: notional and
#   profit in dollars = (price or price change) × multiplier × FX. Align it with
#   `align_to_index`; exact lookups froze the euro in the original code (BUG-010).
# - Diversification lowers risk below the target: $\sigma_R = \tau\sqrt{w^\top\rho w}$.
#   The IDM $= 1/\sqrt{w^\top \rho\, w}$ scales all positions back up.
# - For `SP500_micro` + `US10` at 50/50 the full-history IDM is about 1.42 (recipe 4
#   uses 1.5), but it was about 1.24 before 2000 and about 1.67 after; the account's risk
#   followed the correlation.
#
# ## Glossary terms
#
# - **Sub-strategy**, **instrument weight**, **portfolio**.
# - **FX rate**, **notional value**, **align to an index**.
# - **Correlation**, **correlation matrix**, **diversification**.
# - **Instrument diversification multiplier (IDM)**.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies*, Chapter 4 (Strategy 4).
# - Robert Carver, *Systematic Trading* (2015), on instrument weights and diversification
#   multipliers.
# - `docs/bug-log.md`, entry BUG-010 (the frozen EUR FX rate).
# - Next: notebook 02.2, *Correlations and covariance estimation*.
