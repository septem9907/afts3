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
# # 09.1 Running AFTS3 as an application: solutions
#
# Worked answers to the exercises in `09_1_running_afts3`. Try them yourself first!

# %%
import contextlib
import io
import tempfile
from pathlib import Path

import pandas as pd
import yaml

from afts3.backtest.engine import run_backtest
from afts3.chapters import CONFIG_DIR, RECIPES, recipe_ids, run_recipe
from afts3.cli import main
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository

TMP = tempfile.TemporaryDirectory()
WORK = Path(TMP.name)
repo = ParquetRepository()
config = load_config(CONFIG_DIR / "ch11_trend_and_carry.yaml")
out11 = WORK / "chapter-11"
with contextlib.redirect_stdout(io.StringIO()):
    assert main(["chapter", "11", "--out", str(out11)]) == 0

# %% [markdown]
# ### Exercise 1: sort the recipes
#
# Before we print the table: from `RECIPES` and the YAML files themselves, set
#
# - `runner_ids`: the list of the ids of the recipes that are runners, in the order `recipe_ids()` gives;
# - `most_rules`: the largest number of **rules** listed in the YAML file of any config recipe (read the files; the `rules:` list of each).

# %%
runner_ids = [rid for rid in recipe_ids() if RECIPES[rid].config is None]
most_rules = max(len(yaml.safe_load(RECIPES[rid].config.read_text()).get("rules", [])) for rid in RECIPES if RECIPES[rid].config is not None)
print(runner_ids, most_rules)

# %%
_expected_runners = [rid for rid in recipe_ids() if RECIPES[rid].runner is not None]
_raw_rules = [len(yaml.safe_load(RECIPES[rid].config.read_text()).get("rules", [])) for rid in RECIPES if RECIPES[rid].config is not None]
_checks.check_true(
    None if runner_ids is None else list(runner_ids) == _expected_runners,
    "runner_ids",
    "a recipe has either a YAML config or a Python function; which attribute is empty for the ones you want?",
)
_checks.check_close(most_rules, max(_raw_rules), "most_rules")

# %% [markdown]
# ### Exercise 2: halve the risk target
#
# Write a configuration identical to `config` (recipe 11's) except that its **risk target is half** of it, and **predict** the ratio
#
# $$\frac{\text{realised annualised standard deviation of the new config's aggregate returns}}{\text{the same for the original}}.$$
#
# Set:
#
# - `half_config`: the new `StrategyConfig` (a validated copy, made with the tool of this section);
# - `predicted_std_ratio`: your prediction of the ratio, **before** you look at the measurement the next cell prints.
#
# **Predict first, then run the next cell:** it runs both backtests and prints the measured ratio, above the checks. The checks accept a prediction that is within `TOLERANCE` of the measurement.

# %%
# with_updates merges and re-validates; positions are proportional to the risk target, so are returns
half_config = config.with_updates(risk_target=config.risk_target / 2)
predicted_std_ratio = 0.5  # std scales with the size of the positions (not the variance: that would be a quarter)

# %%
TOLERANCE = 0.01
base_std = run_backtest(config, repo).stats["aggregate"]["ann_std"]
if half_config is not None:
    half_std = run_backtest(half_config, repo).stats["aggregate"]["ann_std"]
    measured_std_ratio = half_std / base_std
    print(f"realised std: original {base_std:.4f}, new {half_std:.4f} | measured ratio {measured_std_ratio:.4f} | tolerance {TOLERANCE}")
else:
    measured_std_ratio = None
    print("half_config not written yet; nothing to measure")

# %%
_others_unchanged = None
if half_config is not None:
    _others_unchanged = {k: v for k, v in half_config.model_dump().items() if k != "risk_target"} == {
        k: v for k, v in config.model_dump().items() if k != "risk_target"
    }
_checks.check_true(
    None if half_config is None else bool(_others_unchanged and half_config.risk_target < config.risk_target),
    "half_config",
    "only the risk target may differ from the original, and it must be lower",
)
_checks.check_true(
    None if predicted_std_ratio is None or measured_std_ratio is None else abs(predicted_std_ratio - measured_std_ratio) < TOLERANCE,
    "predicted_std_ratio",
    "compare your number with the measured ratio printed above, and ask what changes in the size of the positions",
)

# %% [markdown]
# ### Exercise 3: read a statistic from `returns.parquet`
#
# The folder `out11` holds the files `afts3 chapter 11` wrote. Read **its** `returns.parquet` (not a fresh backtest) and find the **worst day** of the aggregate portfolio. Set:
#
# - `worst_return`: the worst daily return in the `perc_return_agg` column, as a fraction of capital;
# - `worst_date`: its date, as a text `"YYYY-MM-DD"`.

# %%
agg = pd.read_parquet(out11 / "returns.parquet")["perc_return_agg"].dropna()
worst_return = float(agg.min())
worst_date = str(agg.idxmin().date())
print(worst_date, worst_return)

# %%
_recipe_returns = run_recipe("11").outputs["perc_return_agg"].dropna()
_checks.check_close(worst_return, float(_recipe_returns.min()), "worst_return")
_checks.check_true(
    None if worst_date is None else str(worst_date)[:10] == str(_recipe_returns.idxmin().date()),
    "worst_date",
    "the date is the index of the row where the minimum sits",
)

# %%
TMP.cleanup()
