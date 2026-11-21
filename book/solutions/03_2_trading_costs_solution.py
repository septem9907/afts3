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
import sys

sys.path.insert(0, "..")

# %%
import _checks
import _helpers

_helpers.setup_plotting()

# %% [markdown]
# # 03.2 Trading costs and why they matter: solutions
#
# Worked answers to the exercises in `03_2_trading_costs`. Try them yourself first!

# %%
from afts3.backtest.engine import run_backtest
from afts3.chapters import CONFIG_DIR, run_recipe
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.trading.costs import deflated_cost_per_contract, historic_costs

repo = ParquetRepository()
sp500 = repo.catalogue().get("SP500_micro")

# %% [markdown]
# ## Exercise 1: cost per contract
#
# Half of one tick in dollars, $0.5 \times 0.25 \times 5 = 0.625$, plus \$0.25
# commission: \$0.875.

# %%
cost_per_contract = 0.5 * 1 * sp500.tick_size * sp500.multiplier + 0.25
cost_per_contract

# %%
_checks.check_close(cost_per_contract, sp500.cost_per_contract, "cost_per_contract")

# %% [markdown]
# ## Exercise 2: the risk-adjusted cost of a trade
#
# About 0.00024 Sharpe ratio units per trade.

# %%
result5 = run_recipe("5")
vol = result5.backtest.vols["SP500_micro"]

# %%
sr_cost_per_trade = 0.875 / (sp500.multiplier * vol.annual_price_terms().iloc[-1])
sr_cost_per_trade

# %%
_checks.check_close(
    sr_cost_per_trade,
    0.875 / (vol.annual_price_terms().iloc[-1] * sp500.multiplier),
    "sr_cost_per_trade",
)

# %% [markdown]
# ## Exercise 3: costs through history

# %%
daily_vol = vol.daily_price_terms()
my_deflated_cost = 0.875 * daily_vol / daily_vol.iloc[-1]
my_deflated_cost.tail()

# %%
_checks.check_close(
    my_deflated_cost, deflated_cost_per_contract(vol, 0.875), "my_deflated_cost"
)

# %% [markdown]
# ## Exercise 4: the daily costs of recipe 5

# %%
prices = repo.daily_prices("SP500_micro")
position = result5.backtest.traded_positions["SP500_micro"].reindex(prices.index)

# %%
contracts_traded = position.round().diff().abs()
my_costs = contracts_traded * my_deflated_cost
my_costs.sum()

# %%
_checks.check_close(my_costs, historic_costs(position, vol, 0.875), "my_costs")

# %% [markdown]
# ## Exercise 5: the cost drag of recipe 5
#
# About 0.0009, that is 0.09% a year.

# %%
config5 = load_config(CONFIG_DIR / "ch05_trend_filter_long_only.yaml")
gross5 = run_backtest(config5.model_copy(update={"costs_enabled": False}), repo)

# %%
cost_drag = gross5.stats["aggregate"]["ann_mean"] - result5.stats["aggregate"]["ann_mean"]
cost_drag

# %%
_gross = gross5.stats["aggregate"]["ann_mean"]
_checks.check_close(
    cost_drag, _gross - run_recipe("5").stats["aggregate"]["ann_mean"], "cost_drag"
)
