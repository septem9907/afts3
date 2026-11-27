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
# # 02.4 Choosing instruments: solutions
#
# Worked answers to the exercises in `02_4_choosing_instruments`. Try them yourself first!

# %%
from pathlib import Path

import numpy as np
import pandas as pd

import afts3
from afts3.data.parquet import ParquetRepository
from afts3.portfolio.correlation import diversification_multiplier
from afts3.portfolio.selection import (
    minimum_capital_ok,
    portfolio_sharpe,
    portfolio_weights,
    risk_adjusted_cost,
    selection_universe,
    static_selection,
)
from afts3.risk.sizing import minimum_capital

repo = ParquetRepository()
corr = repo.example_returns().corr()
catalogue = repo.catalogue()
universe, excluded = selection_universe([catalogue.get(c) for c in corr.columns], corr)
by_code = {ins.instrument_code: ins for ins in universe}

SETTINGS = dict(
    capital=50_000_000,
    risk_target=0.2,
    approx_number_of_instruments=5,
    approx_idm=2.5,
    position_turnover=5,
    pre_cost_sr=0.4,
)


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


def net_sr(code: str) -> float:
    return SETTINGS["pre_cost_sr"] - risk_adjusted_cost(
        by_code[code], SETTINGS["position_turnover"]
    )


# %% [markdown]
# ## Exercise 1: BUND's yearly cost
#
# $0.00121 \times (4 + 5) \approx 0.0109$ Sharpe ratio units a year.

# %%
bund = by_code["BUND"]
bund_cost = bund.sr_cost * (bund.rolls_per_year + 5)
bund_cost

# %%
_checks.check_close(
    bund_cost,
    risk_adjusted_cost(by_code["BUND"], SETTINGS["position_turnover"]),
    "bund_cost",
)

# %% [markdown]
# ## Exercise 2: can a \$500,000 account start with NASDAQ?
#
# About \$2.27 million is needed, so no.

# %%
nasdaq_min_capital = min_capital("NASDAQ", idm=2.5, weight=0.2)
nasdaq_ok_500k = nasdaq_min_capital <= 500_000
nasdaq_min_capital, nasdaq_ok_500k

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
# ## Exercise 3: the Sharpe ratio of NASDAQ + BUND
#
# Net Sharpe ratios about 0.398 and 0.389, correlation about −0.11:
# $0.393 / \sqrt{0.5^2 + 0.5^2 + 2 \times 0.25 \times (-0.11)} \approx 0.59$.

# %%
w = np.array([0.5, 0.5])
rho = corr.loc[["NASDAQ", "BUND"], ["NASDAQ", "BUND"]].to_numpy()
mean = 0.5 * net_sr("NASDAQ") + 0.5 * net_sr("BUND")
sr_nasdaq_bund = mean / np.sqrt(w @ rho @ w)
sr_nasdaq_bund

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
# ## Exercise 4: reproduce the original's (buggy) number
#
# About 1.14: the correct 0.67 times the IDM of about 1.71.

# %%
GOLDEN = Path(afts3.__file__).resolve().parents[2] / "tests" / "fixtures" / "golden"
original = pd.read_parquet(GOLDEN / "4-selection" / "steps.parquet")

three = ["NASDAQ", "BUND", "SOYBEAN"]
w3 = portfolio_weights(three, corr)
mean3 = sum(w3[c] * net_sr(c) for c in three)
variance3 = w3.to_numpy() @ corr.loc[three, three].to_numpy() @ w3.to_numpy()
sr_bug = mean3 / variance3
sr_bug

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
# ## Exercise 5: a \$500,000 account
#
# CAC, BUND and VIX (expected SR about 0.64). The last step, "+ SOYBEAN" with the
# sentinel Sharpe ratio, only means that no fourth instrument passes the capital check.

# %%
steps_small = static_selection(universe, corr, **{**SETTINGS, "capital": 500_000})
chosen_small = list(steps_small[-2].selected)
for step in steps_small:
    print(f"{' + '.join(step.selected):40s} SR {step.sr:.3f}")
chosen_small

# %%
_steps_small = static_selection(universe, corr, **{**SETTINGS, "capital": 500_000})
_expected_small = list(_steps_small[-2].selected)
_checks.check_true(
    None if chosen_small is None else list(chosen_small) == _expected_small,
    "chosen_small",
    "take steps_small[-2].selected, the portfolio before the stopping rule fired",
)
