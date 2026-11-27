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
import sys

sys.path.insert(0, "..")

# %%
import _checks
import _helpers

_helpers.setup_plotting()

# %% [markdown]
# # 06.1 Why integer contracts break small portfolios: solutions
#
# Worked answers to the exercises in `06_1_integer_contracts`. Try them yourself first!

# %%
import pandas as pd

from afts3.backtest.engine import prepare_inputs, run_backtest
from afts3.chapters import CONFIG_DIR
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.risk.sizing import weight_per_contract

repo = ParquetRepository()
config = load_config(CONFIG_DIR / "ch25_dynamic_optimisation.yaml")
inputs = prepare_inputs(config, repo)
plain = config.with_updates(position_management={"method": "none"})
unrounded = run_backtest(plain, repo)
rounded = run_backtest(plain.with_updates(round_positions=True), repo)
DAY = pd.Timestamp("2019-06-14")
START = pd.Timestamp("2000-01-01")


def last_before_or_on(series: pd.Series, day: pd.Timestamp) -> float:
    """The last value at or before ``day``."""
    return float(series.loc[:day].iloc[-1])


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

# %% [markdown]
# ### Exercise 1: contracts and weight per contract, by hand

# %%
e, u = hand["EUROSTX"], hand["US10"]
wpc_eurostx = e["multiplier"] * e["price"] * e["fx"] / capital
wpc_us10 = u["multiplier"] * u["price"] * u["fx"] / capital
avg_us10 = u["risk_budget"] / (wpc_us10 * u["ann_vol"])
budget_multiple_us10 = (wpc_us10 * u["ann_vol"]) / u["risk_budget"]
print(wpc_eurostx, avg_us10, budget_multiple_us10)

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
# One US10 contract uses slightly more than one risk budget (the multiple is just above 1 if
# the average position is below 1), so holding exactly one contract overshoots the budget.

# %% [markdown]
# ### Exercise 2: the share of days that round to zero


# %%
def share_zero(code: str) -> float:
    wanted = unrounded.traded_positions[code].loc[START:].dropna()
    return float((wanted.round() == 0).mean())


zero_eurostx = share_zero("EUROSTX")
zero_us10 = share_zero("US10")
print(zero_eurostx, zero_us10)


# %%
def _engine_zero_share(code: str) -> float:
    wanted = unrounded.traded_positions[code].loc[START:].dropna()
    return float((rounded.traded_positions[code].loc[wanted.index] == 0).mean())


_checks.check_close(zero_eurostx, _engine_zero_share("EUROSTX"), "zero_eurostx")
_checks.check_close(zero_us10, _engine_zero_share("US10"), "zero_us10")
