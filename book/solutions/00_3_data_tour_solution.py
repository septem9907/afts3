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
# # 00.3 A tour of the AFTS3 data: solutions
#
# Worked answers to the exercises in `00_3_data_tour`. Try them yourself first!

# %%
import pandas as pd

from afts3.data.repository import ParquetRepository

repo = ParquetRepository()
catalogue = repo.catalogue()

# %% [markdown]
# ## Exercise 1: when does the gas carry data start?
#
# `first_valid_index()` returns the label of the first non-missing value. For `GAS_US`
# the carry column happens to have a value on the very first row, 26 July 1990 (unlike
# `SP500_micro`, whose carry column starts almost three months after its table). Using
# `first_valid_index()` rather than `.index[0]` gives the right answer in both cases.

# %%
gas_first_carry = repo.carry("GAS_US")["carry"].first_valid_index()
gas_first_carry

# %%
_gas_carry = repo.carry("GAS_US")["carry"]
_checks.check_true(
    None
    if gas_first_carry is None
    else pd.Timestamp(gas_first_carry) == _gas_carry.index[_gas_carry.notna().argmax()],
    "gas_first_carry",
    "look for the first non-missing value in the carry column, not the first row",
)

# %% [markdown]
# ## Exercise 2: which instruments are priced in euros?
#
# Loop over every code in the catalogue and keep those whose `currency` is `"EUR"`. Five
# instruments qualify: two European government bonds (`BTP`, Italy; `BUND`, Germany) and
# three European stock indices (`CAC`, `DAX`, `EUROSTX`). Only `EUROSTX` has stored prices.

# %%
eur_codes = [code for code in catalogue.codes() if catalogue.get(code).currency == "EUR"]
eur_codes

# %%
_frame = catalogue.to_frame()
_checks.check_true(
    None
    if eur_codes is None
    else sorted(eur_codes)
    == sorted(_frame.loc[_frame["currency"] == "EUR", "instrument_code"]),
    "eur_codes",
    "check every code in catalogue.codes(), not only those with stored prices",
)
