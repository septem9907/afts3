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
# # 08.1 Cross-instrument spreads: solutions
#
# Worked answers to the exercises in `08_1_cross_instrument_spreads`. Try them yourself first!

# %%
import pandas as pd

from afts3.backtest.synthetic import synthetic_carry, synthetic_prices
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.carry import annualised_carry

repo = ParquetRepository()
prices = {code: repo.daily_prices(code) for code in ("US10", "US2")}

# %% [markdown]
# ### Exercise 1: the synthetic price and its carry, by hand
#
# Two invented futures, A (the base) and B, with the ratios $-1$ and $1.5$. A's contract held is June, its carry contract September (a quarter of a year later).
# Using the table below, set:
#
# - `price_last`: the synthetic price on the **last** date;
# - `carry_last`: the synthetic's annualised carry on the last date, in price points a year.

# %%
EX1_DATES = pd.to_datetime(["2024-03-04", "2024-03-05", "2024-03-06"])
EX1_PRICES = pd.DataFrame({"A": [110.0, 110.5, 111.5], "B": [100.0, 100.25, 100.75]}, index=EX1_DATES)
EX1_RATIOS = {"A": -1.0, "B": 1.5}
EX1_CARRY = {  # on the last date: price of the held contract, price of the carry contract
    "A": dict(price=111.5, carry=111.0, price_contract=20240600, carry_contract=20240900),
    "B": dict(price=100.75, carry=100.5),
}
# the synthetic price is the ratio-weighted sum of the prices: -1 x 111.5 + 1.5 x 100.75
price_last = sum(EX1_RATIOS[c] * EX1_PRICES[c].iloc[-1] for c in EX1_RATIOS)
# the carry columns are weighted the same way, then divided by the base's spacing (September minus June: a quarter of a year)
raw = sum(EX1_RATIOS[c] * (EX1_CARRY[c]["price"] - EX1_CARRY[c]["carry"]) for c in EX1_RATIOS)
carry_last = raw / 0.25
print(price_last, carry_last)

# %%
_pairs = list(EX1_RATIOS.items())
_lib_price = synthetic_prices(
    {c: EX1_PRICES[c] for c in EX1_PRICES}, {c: EX1_PRICES[c] for c in EX1_PRICES}, _pairs, code="toy"
)["adjusted"].iloc[-1]
_frames = {
    c: pd.DataFrame([EX1_CARRY[c]], index=EX1_DATES[-1:]).astype({k: "Int64" for k in EX1_CARRY[c] if k.endswith("contract")})
    for c in EX1_CARRY
}
# the library checks every leg's contract spacing (NOTE-028): give B the same contracts as A
_frames["B"] = _frames["B"].assign(price_contract=_frames["A"]["price_contract"], carry_contract=_frames["A"]["carry_contract"])
_lib_carry = annualised_carry(synthetic_carry(_frames, _pairs, EX1_DATES[-1:], code="toy")).iloc[0]
_checks.check_close(price_last, _lib_price, "price_last")
_checks.check_close(carry_last, _lib_carry, "carry_last")

# %% [markdown]
# ### Exercise 2: contracts per leg
#
# An invented triplet: the base `T10` (multiplier 1000) with ratio $-1$, `T2` (multiplier 2000) with ratio $3$ and `T5` (multiplier 500) with ratio $0.5$. The table gives three
# days' price changes in points. Set `contracts`, a dict with the number of contracts of each leg in **one** synthetic contract (negative for selling).
# The check compares the dollar change of your legs with the dollar change of the synthetic on each of the three days.

# %%
EX2_MULT = {"T10": 1000.0, "T2": 2000.0, "T5": 500.0}
EX2_RATIOS = {"T10": -1.0, "T2": 3.0, "T5": 0.5}
EX2_CHANGES = pd.DataFrame(
    {"T10": [0.50, -0.25, 0.125], "T2": [0.0625, 0.25, -0.125], "T5": [0.25, 0.0, 0.375]},
    index=pd.to_datetime(["2024-03-05", "2024-03-06", "2024-03-07"]),
)
# n_i = ratio_i x M_base / M_i
contracts = {c: EX2_RATIOS[c] * EX2_MULT["T10"] / EX2_MULT[c] for c in EX2_MULT}
print(contracts)

# %%
_synthetic_dollars = EX2_MULT["T10"] * (EX2_CHANGES * pd.Series(EX2_RATIOS)).sum(axis=1)
_legs_dollars = None if contracts is None else sum(contracts[c] * EX2_MULT[c] * EX2_CHANGES[c] for c in EX2_MULT)
_checks.check_close(None if _legs_dollars is None else _legs_dollars.to_numpy(), _synthetic_dollars.to_numpy(), "contracts per leg")

# %% [markdown]
# ### Exercise 3: dates lost
#
# Build a synthetic of US10 (ratio $-1$, the base) and US2 (ratio $2$) from the repository's back-adjusted prices, **by hand** (no library function). Set:
#
# - `n_dates`: the number of dates on which the synthetic has a price;
# - `dates_lost_vs_us10`: the number of dates on which US10 has a price but the synthetic does not.

# %%
us2_adjusted = repo.daily_prices("US2")["adjusted"]
us10_adjusted = prices["US10"]["adjusted"]
frame = pd.concat({"US10": us10_adjusted, "US2": us2_adjusted}, axis=1, sort=True)
by_hand = (frame * pd.Series({"US10": -1.0, "US2": 2.0})).sum(axis=1, skipna=False).dropna()
n_dates = len(by_hand)
dates_lost_vs_us10 = int(us10_adjusted.notna().sum()) - n_dates
print(n_dates, dates_lost_vs_us10)

# %%
_lib = synthetic_prices(
    {"US10": us10_adjusted, "US2": us2_adjusted}, {"US10": us10_adjusted, "US2": us2_adjusted}, [("US10", -1.0), ("US2", 2.0)], code="toy"
)
_checks.check_close(n_dates, len(_lib), "n_dates")
_checks.check_close(dates_lost_vs_us10, int(us10_adjusted.notna().sum()) - len(_lib), "dates_lost_vs_us10")
