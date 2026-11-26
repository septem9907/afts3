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
# # 09.1 Running AFTS3 as an application
#
# ## Where this comes from
#
# Every notebook so far called the package from inside Python: `run_recipe("11")`, `run_backtest(config, repo)`, `calculate_stats(returns)`. The original book scripts were run the other way round: you opened
# `chapter11.py` and ran it, and its `__main__` block printed some numbers. `afts3` keeps both ways of working. This notebook is about the second one: **the package as an application** you run from a terminal,
# which reads a settings file, runs a backtest and writes a report you can open, compare and keep.
#
# There is no AFTS chapter behind this notebook, and no original file: the command line, the strategy configuration and the report are new in `afts3` (they carry the line `AFTS: new` in their docstrings).
# What they wrap is everything you have met: the pipeline of 04.2 (volatility, forecasts, positions, buffering, costs) and the statistics of 01.1.
#
# | | |
# |---|---|
# | AFTS chapter | none (the application layer of `afts3`) |
# | Original file | none; the original's `__main__` blocks are what the recipes of `afts3.chapters` reproduce |
# | `afts3` modules | `afts3.cli` (`main`), `afts3.chapters` (`RECIPES`, `recipe_ids`, `run_recipe`, `backtest_as_chapter_result`), `afts3.config.models` (`StrategyConfig`, `load_config`, `with_updates`), `afts3.reporting` (`write_report`, `stats_table`, `returns_frame`, `format_cell`, `plot_equity`, `plot_drawdown`), `afts3.backtest.engine.run_backtest` |
# | Recipe ids | every one: the notebook counts them and sorts them into configs and runners |
# | Bug-log entries | [BUG-032](../docs/bug-log.md) (the configuration refuses percentage-return volatility for a synthetic price: the refusal is our worked example of a validation error) |
#
# The commands below are run **from inside this notebook**, through the same function the `afts3` program calls (`afts3.cli.main`), into a temporary folder that is deleted at the end. In a terminal you would type the same words
# after `uv run afts3`; for example `uv run afts3 chapters`.

# %% [markdown]
# ## Why this matters
#
# 1. **A strategy that lives in a file can be reviewed, compared and repeated.** A backtest built by editing a notebook cell leaves no record of which numbers produced which result. A configuration file holds every setting
#    in one place; two files can be compared line by line, and a report can quote the file it came from.
# 2. **A report is the thing you keep.** When you come back in six months you will not remember the notebook, but you can reread a report: it has the sample, the statistics, the charts and the settings together.
# 3. **Knowing what the tool can and cannot do saves hours.** Some recipes are a configuration you can edit; some are small programs. You will see which, and why.
# 4. **Mistakes in settings are cheap when the tool refuses them early.** A risk target typed as `20` instead of `0.20` should stop with a clear message, not run a backtest with twenty times the risk. We provoke some of these errors on purpose and learn to read them.

# %% [markdown]
# ## Learning objectives
#
# - Run `afts3 chapters`, `afts3 chapter <id> --out DIR` and `afts3 backtest <config> --out DIR`, read the exit code, and find your way around the report each one writes.
# - Read a strategy configuration field by field, load it with `load_config`, and make a validated variant with `with_updates`.
# - Read a validation error and say which field it names and why.
# - Say which recipes are a configuration and which are a Python runner, and give the reason for each runner.
# - Write a report from Python with `write_report`, and read statistics back from `returns.parquet`.
# - Change the risk target and say what that does to the realised volatility, and why the result is not *exactly* proportional.
#
# ## Prerequisites
#
# - 00.1 (how to use this book), 01.1 (the statistics table), 04.2 (the pipeline that a configuration drives).

# %% [markdown]
# ## Intuition first
#
# Think of a restaurant. The **recipe card** says what goes in and how much; the **kitchen** follows it; the **plate** is what you taste. In `afts3`:
#
# | Restaurant | `afts3` | Where it lives |
# |---|---|---|
# | recipe card | **configuration**: a short YAML file (a text format of `key: value` lines and lists) | `examples/configs/*.yaml` |
# | kitchen | the backtest engine, `run_backtest(config, repo)` | `afts3.backtest.engine` |
# | plate | **report**: a Markdown file with the statistics, two charts and the returns | `report.md` and its neighbours |
# | menu | the list of **recipes** (one per original chapter script) | `afts3.chapters.RECIPES` |
#
# And the program you type commands into is the waiter: three commands, one for each question you can ask.
#
# | Command | Question it answers |
# |---|---|
# | `afts3 chapters` | What can I run? |
# | `afts3 chapter <id> --out DIR` | Run the book's recipe `<id>` and write its report into `DIR`. |
# | `afts3 backtest <config.yaml> --out DIR` | Run **my own** configuration file and write its report into `DIR`. |
#
# A program tells the shell how it went through its **exit code**: `0` means success, anything else means failure. The `afts3` program uses `2` for a mistake in what you asked (an unknown recipe, a bad setting, a missing file).
# We will see both. First the set-up: a helper that runs a command in-process and gives back the exit code and what it printed, and a temporary folder for everything we write.

# %%
import contextlib
import io
import tempfile
from pathlib import Path

import matplotlib.image as mpimg
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml
from pydantic import ValidationError

import afts3
from afts3.analytics.stats import calculate_stats
from afts3.backtest.engine import run_backtest
from afts3.chapters import CONFIG_DIR, RECIPES, backtest_as_chapter_result, recipe_ids, run_recipe
from afts3.cli import main
from afts3.config.models import StrategyConfig, load_config
from afts3.constants import BUSINESS_DAYS_IN_YEAR
from afts3.data.parquet import ParquetRepository
from afts3.reporting import format_cell, plot_equity, returns_frame, stats_table, write_report

TMP = tempfile.TemporaryDirectory()  # deleted in the last cell
WORK = Path(TMP.name)
repo = ParquetRepository()


def run_cli(*args: object) -> tuple[int, str, str]:
    """Run `afts3 <args>` in this process; return (exit code, what it printed, what it printed as errors)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


def tidy(text: str) -> str:
    """Hide the random name of the temporary folder in printed output."""
    return text.replace(str(WORK), "<tmp>")


print("afts3 version:", afts3.__version__, "| business days in a year (the package's constant):", BUSINESS_DAYS_IN_YEAR)

# %% [markdown]
# ### Command 1: what can I run?

# %%
code, out, err = run_cli("chapters")
print("exit code:", code)
print(out)
listed = len(out.splitlines()) - 1  # the first line is the header
print(f"rows listed: {listed} | recipes in afts3.chapters.RECIPES: {len(RECIPES)}")
assert listed == len(RECIPES) == len(recipe_ids())

# %% [markdown]
# **Read the output.** Each row is a recipe: its `id`, its title, the AFTS chapter it comes from and the original files it reproduces. The ids are mostly chapter numbers; the recipes added for one chapter's variants carry a suffix
# (`4-handcrafting`, `25-costs-buffering`, `30-spread`) and the ones that belong to no single chapter have a name (`correlation`, `tactic4`). The order is by chapter number, then by suffix, named ones last.
#
# A command that is asked something it cannot do says so and returns the exit code `2`. Asking for a recipe that does not exist:

# %%
code, out, err = run_cli("chapter", "nope", "--out", WORK / "nope")
print("exit code:", code)
print("printed to the normal output:", repr(out))
print("printed as an error:", err[:130] + " ...")

# %% [markdown]
# ### Command 2: run a recipe and write its report
#
# Recipe `11` is the trend-and-carry strategy of 04.2. We run it into a folder of our own. The command prints one line, the path of the report it wrote, and exits with `0`.

# %%
out11 = WORK / "chapter-11"
code, out, err = run_cli("chapter", "11", "--out", out11)
print("exit code:", code, "|", tidy(out).strip())
print("files written:", {p.name: p.stat().st_size for p in sorted(out11.iterdir())})

# %% [markdown]
# Four files: the **report** itself (`report.md`, plain text with Markdown formatting), two charts (`equity.png`, `drawdown.png`) and `returns.parquet`, the daily returns the statistics were computed from (the compact file format of 00.3).
# We read the report as text. It is long, because it also tabulates the intermediate series; so we print its **headings** first, then everything above the `Outputs` section.

# %%
report11 = (out11 / "report.md").read_text()
headings = [line for line in report11.splitlines() if line.startswith("#")]
print("headings of the report:")
print("\n".join("  " + h for h in headings))
print("\n--- the report up to its Outputs section ---\n")
print(report11.split("## Outputs")[0])

# %% [markdown]
# **Read the report from the top.**
#
# - The **title and the lines under it** say which recipe this is: its id, title, AFTS chapter and the original files. (In `afts3 backtest` the line says which config file ran instead.)
# - **Sample** is the period of the main return series, the portfolio's `perc_return_agg`: its first and last date and how many days have a finite return. A statistic without its sample is half a statistic: a Sharpe ratio of ten years and one of forty years are not equally believable (09.2).
# - **Statistics** has one row per instrument and one for the **aggregate** portfolio, with the columns of 01.1: annualised mean and standard deviation, Sharpe ratio, skew, average and maximum drawdown, and the two tail ratios.
#   The numbers are printed to four significant digits.
# - **Plots** points at the two charts. We look at them next.
# - **Outputs** holds every other series the recipe produced (volatility, average position, position, forecast, ...) as a table of its **last** rows (the note under each table says how many there are). It is a way to
#   inspect the pipeline without opening Python. We list the sub-headings and one table.
# - **Config** (last) is the YAML text of the configuration the recipe ran. A report therefore carries its own settings.

# %%
outputs_part = report11.split("## Outputs")[1]
sub_headings = [line[4:] for line in outputs_part.splitlines() if line.startswith("### ")]
print("series in the Outputs section:", sub_headings)
first_table = outputs_part.split("### ")[1].splitlines()
print("\nthe first of them, as written:")
print("\n".join(first_table[:8]), "\n...")
print("\n".join(first_table[-3:]))

# %%
fig, axes = plt.subplots(2, 1, figsize=(9, 6), gridspec_kw={"height_ratios": [4, 3]})
for ax, name in zip(axes, ("equity.png", "drawdown.png")):
    ax.imshow(mpimg.imread(out11 / name))
    ax.axis("off")
plt.tight_layout()
plt.show()

# %% [markdown]
# The two charts the command wrote: the **cumulative sum** of the daily returns (a fixed-capital equity curve, 01.1) and the **drawdown** below it, drawn as a negative area. Both are plain pictures, ready to paste into notes.
#
# Not every recipe has returns. Recipe `15` (the seasonal carry of 05.4) computes a forecast and runs **no backtest**; its report has no Sample, no Plots and no `returns.parquet` (its Statistics section is there but says *none*, because there is no return series to describe), and
# a section the others do not have: **Other results**, a short table of summary numbers a result may carry next to its series.

# %%
out15 = WORK / "chapter-15"
code, out, err = run_cli("chapter", "15", "--out", out15)
report15 = (out15 / "report.md").read_text()
print("exit code:", code, "| files written:", sorted(p.name for p in out15.iterdir()))
print("headings:", [line for line in report15.splitlines() if line.startswith("#") and not line.startswith("###")])
print("\n" + report15.split("## Outputs")[0].split("## Other results")[1])

# %% [markdown]
# ### Command 3: run my own configuration
#
# `afts3 backtest` takes a config **file** instead of a recipe id. We give it the very file that recipe 11 uses (`examples/configs/ch11_trend_and_carry.yaml`). Its report has the same top parts, but it is written for a
# configuration rather than for a book chapter, so it differs in three ways that we can check mechanically: which sections it has, how it names the rows, and whether it carries the intermediate series.

# %%
config_path = CONFIG_DIR / "ch11_trend_and_carry.yaml"
out_bt = WORK / "backtest-11"
code, out, err = run_cli("backtest", config_path, "--out", out_bt)
report_bt = (out_bt / "report.md").read_text()
print("exit code:", code, "|", tidy(out).strip())


def sections(text: str) -> list[str]:
    """The `## ` headings of a report."""
    return [line[3:] for line in text.splitlines() if line.startswith("## ")]


table = pd.DataFrame(
    {name: {s: (s in sections(text)) for s in ("Sample", "Statistics", "Other results", "Plots", "Outputs", "Config")} for name, text in
     {"chapter 11": report11, "chapter 15": report15, "backtest of the same config": report_bt}.items()}
)
print(table.to_string())
print("\nfirst lines under the title of the backtest report:\n" + "\n".join(report_bt.splitlines()[:3]).replace(str(config_path.parent), "<examples/configs>"))
print("\nrows of the Statistics table, chapter 11 report:", [l.split("|")[1].strip() for l in report11.splitlines() if l.startswith("| ") and "sharpe" not in l][:3])
print("rows of the Statistics table, backtest report:  ", [l.split("|")[1].strip() for l in report_bt.splitlines() if l.startswith("| ") and "sharpe" not in l][:3])

# the two runs are the same computation: compare the daily returns each wrote
returns_chapter = pd.read_parquet(out11 / "returns.parquet")
returns_backtest = pd.read_parquet(out_bt / "returns.parquet")
pd.testing.assert_series_equal(returns_chapter["perc_return_agg"], returns_backtest["perc_return_agg"])
print("\ncolumns of returns.parquet, chapter 11:", list(returns_chapter.columns))
print("columns of returns.parquet, backtest:  ", list(returns_backtest.columns))
print("the aggregate daily returns of the two runs are identical: asserted")

# %% [markdown]
# **Read the table and the lists.** Both reports run the same configuration and produce **identical** aggregate returns (asserted). They differ in presentation: the recipe's report names the instruments by the **original's short codes**
# (`sp500`, `gas`, the names the golden masters use) and adds the Outputs section; the backtest report names rows by the **codes in the config** (`SP500_micro`, `GAS_US`) and stops at the Statistics, the Plots and the Config. For a recipe that is not a config (15, in the table)
# there is no Config section at all, because there is no YAML file behind it.

# %% [markdown]
# ## The maths, explained
#
# There is little algebra in an application, but there is one piece you should be able to do by hand: **rebuild the Statistics table from `returns.parquet`**. The report says what it computed and from what; you can check it.
# With $r_1,\dots,r_n$ the daily returns (fractions of capital), $\bar r$ their mean, $s$ their sample standard deviation and $N$ the number of business days in a year (the package's constant, printed above):
#
# $$\text{ann\_mean}=N\,\bar r,\qquad \text{ann\_std}=\sqrt{N}\,s,\qquad \text{Sharpe ratio}=\frac{\text{ann\_mean}}{\text{ann\_std}}.$$
#
# In words: a year has $N$ trading days, so the mean daily return times $N$ is the average yearly return. Daily returns are treated as independent, so their variance adds up over days: a year's variance is $N$ times a day's,
# and its standard deviation is $\sqrt{N}$ times a day's (01.1). The Sharpe ratio divides what you earned by the risk you took to earn it. We do it on the aggregate column and compare with the report's row.

# %%
agg = returns_chapter["perc_return_agg"].dropna()
mine = {
    "ann_mean": agg.mean() * BUSINESS_DAYS_IN_YEAR,
    "ann_std": agg.std() * np.sqrt(BUSINESS_DAYS_IN_YEAR),
}
mine["sharpe_ratio"] = mine["ann_mean"] / mine["ann_std"]
header = [c.strip() for c in next(l for l in report11.splitlines() if l.startswith("| series")).strip("|").split("|")]
row = [c.strip() for c in next(l for l in report11.splitlines() if l.startswith("| aggregate")).strip("|").split("|")]
in_report = dict(zip(header, row))
compare = pd.DataFrame(
    {"rebuilt from returns.parquet": mine, "printed in report.md": {k: float(in_report[k]) for k in mine}}
)
compare["relative gap"] = (compare.iloc[:, 0] - compare.iloc[:, 1]).abs() / compare.iloc[:, 1].abs()
print("days with a return:", len(agg))
print(compare.to_string())
assert (compare["relative gap"] < 1e-3).all()  # four significant digits are printed
print("\nrebuilt values agree with the report to its printed precision: asserted")

# %% [markdown]
# **Read the comparison.** The gap is at most the rounding of four significant digits. The point is not the arithmetic but the habit: **no number in a report should be a mystery**. Every statistic comes from a file you can open and a formula you can write.

# %% [markdown]
# ## Build it yourself
#
# Three exercises. One sorts the recipes into configs and runners, one writes a configuration and predicts what it does, one reads a statistic from the file a report wrote. They sit in the sections they belong to (the anatomy of a configuration, which the second needs, comes first in the next section), in the order of their numbers.

# %% [markdown]
# ## The library way
#
# ### Anatomy of a configuration
#
# Here is the file again, exactly as it is on disk.

# %%
config_text = config_path.read_text()
print(config_text)

# %% [markdown]
# Every line is a **setting**, and every setting is something you met in an earlier notebook:
#
# | Key | Meaning | Where |
# |---|---|---|
# | `name`, `afts_chapter`, `original` | labels: what to call this run, which chapter and file it reproduces; no effect on the numbers | |
# | `capital` | account size in the base currency; the denominator of every percentage return | 01.3 |
# | `risk_target` | yearly standard deviation you aim for, **as a fraction** (`0.20` is twenty percent) | 01.3 |
# | `idm` | instrument diversification multiplier: scales positions up because a portfolio is less risky than its parts | 02.1 |
# | `instruments` | the markets and the **weight** of each (the share of risk it gets); each may override its `cost_per_contract` or `multiplier` | 02.1, 03.2 |
# | `rules` | the forecast rules and their parameters, equally weighted unless each has a `weight` | 03.4, 04.2 |
# | `fdm` | forecast diversification multiplier: `auto` looks it up from the number of rules | 03.6 |
# | `position_management` | what happens to the position after the forecast: nothing, buffering (here, with a band of a given fraction), or dynamic optimisation | 03.5, 06.2 |
#
# The file does not mention everything. Whatever it leaves out takes a **default**, and a loaded configuration has every field. We load it and list the fields the file did not set.

# %%
config = load_config(config_path)
in_file = set(yaml.safe_load(config_text))
defaults = {name: value for name, value in config.model_dump().items() if name not in in_file}
print(type(config).__name__, "with", len(config.model_dump()), "fields, of which the file sets", len(in_file))
print("\nfields that took their default:")
for name, value in defaults.items():
    print(f"  {name}: {value}")

# %% [markdown]
# Among the defaults: `forecast_mode` is `rules` (the forecasts come from the list of rules; the other modes are the trend filters of 03.1 and 03.3), `costs_enabled` is on (the P&L pays trading costs, 03.2), `round_positions` is off
# (positions are fractions of a contract, 01.5), and `vol` holds the volatility estimator of 01.4 (a span, and the share of a long-run average). `synthetic` is empty: no instrument here is a spread (Part VIII).
#
# ### `load_config` and `with_updates`
#
# `load_config(path)` reads the YAML and **validates** it: the result is a `StrategyConfig`, which is a pydantic model (a Python class that checks its own fields). Nothing is run yet.
# To try a variation without editing the file, `config.with_updates(...)` returns a **new, validated copy** and leaves the original alone. Its merge rule is short:
#
# - a **nested section** (`position_management`, `vol`, `instruments`) is merged key by key, so you name only what changes;
# - a **list** (`rules`) is replaced as a whole;
# - everything is **validated again**, so a bad value is refused at once.

# %%
no_costs = config.with_updates(costs_enabled=False)
wider = config.with_updates(position_management={"buffer_fraction": 0.20})
fewer_rules = config.with_updates(rules=[{"rule": "ewmac", "fast_span": 16}], fdm=1.0)
print("original untouched:", config.costs_enabled, config.position_management.buffer_fraction, len(config.rules))
print("costs off:", no_costs.costs_enabled)
print("nested merge, only the buffer changed:", wider.position_management)
print("list replaced:", len(fewer_rules.rules), "rule instead of", len(config.rules))

# %% [markdown]
# `with_updates` gives you a Python object. To run it from the terminal you need a **file**: dump it to YAML and write it. The dump contains *every* field with its default (the loaded config has them all), so the file is longer than the one we
# started from, but it loads back to an identical configuration, which we check.

# %%
variant_path = WORK / "ch11_no_costs.yaml"
variant = config.with_updates(name="ch11_no_costs", costs_enabled=False)
variant_path.write_text(yaml.safe_dump(variant.model_dump(mode="json"), sort_keys=False))
assert load_config(variant_path) == variant
print("written and loaded back identical: asserted | lines in the file:", len(variant_path.read_text().splitlines()))
code, out, err = run_cli("backtest", variant_path, "--out", WORK / "backtest-no-costs")
print("exit code:", code)
sharpe_net = calculate_stats(pd.read_parquet(out_bt / "returns.parquet")["perc_return_agg"].dropna())["sharpe_ratio"]
sharpe_gross = calculate_stats(pd.read_parquet(WORK / "backtest-no-costs" / "returns.parquet")["perc_return_agg"].dropna())["sharpe_ratio"]
print(f"Sharpe ratio with costs: {sharpe_net:.3f} | without: {sharpe_gross:.3f} (read from the two returns.parquet files)")

# %% [markdown]
# ### Reading a validation error
#
# A configuration is checked **when it is loaded**, field by field, and every message names the field. Four mistakes, each provoked on purpose. We print the error without pydantic's last line (a link to its documentation).


# %%
def show_error(label: str, make) -> None:
    """Call `make()`, which must fail validation, and print the error without the documentation link."""
    try:
        make()
    except ValidationError as error:
        lines = [line for line in str(error).splitlines() if "errors.pydantic.dev" not in line]
        print(f"--- {label}\n" + "\n".join(lines)[:520] + "\n")
    else:
        raise AssertionError(f"{label}: expected a validation error")


show_error("a risk target typed as a percentage", lambda: config.with_updates(risk_target=20))
show_error("a misspelt key", lambda: config.with_updates(risk_targt=0.10))
show_error("a rule parameter that does not exist as a choice", lambda: config.with_updates(rules=[{"rule": "ewmac", "fast_span": 20}]))
show_error(
    "BUG-032: percentage volatility on a synthetic price",
    lambda: load_config(CONFIG_DIR / "ch30_calendar_vix_spread.yaml").with_updates(vol={"use_perc_returns": True}),
)

# %% [markdown]
# **How to read one.** The first line says how many errors and in which model (`StrategyConfig`). Then, for each error, the **path of the field** (`risk_target`, `risk_targt`, `rules.0`: the first rule), the **message** in plain words and, in brackets,
# the error's `type` and the value that was refused. The messages are written to tell you the fix: a risk target "is a fraction"; an unknown key is "not permitted" (the model refuses unknown keys, so a typo cannot silently do nothing);
# the rule parameter lists the allowed choices; and the last one, the guard from [BUG-032](../docs/bug-log.md) (08.3), has no field path because it is about a *combination* of settings: a synthetic instrument whose price can be at or below zero cannot have a percentage-return volatility.
#
# The same errors reach you through the command line, as one line starting `error:` and the exit code `2`, with no traceback. We write a config with the first mistake and run it.

# %%
bad_path = WORK / "bad_risk_target.yaml"
bad_path.write_text(config_text.replace("risk_target: 0.20", "risk_target: 20"))
code, out, err = run_cli("backtest", bad_path, "--out", WORK / "never-written")
print("exit code:", code, "| normal output:", repr(out))
print("\n".join(tidy(err).splitlines()[:3]))
print("a report folder was created:", (WORK / "never-written").exists())

# %% [markdown]
# ### Which recipes are configs, and which are runners?
#
# Every recipe is a `Recipe` object with a `config` (a YAML file) **or** a `runner` (a Python function), never both. Try the exercise below before you run the next cells, which print the answer to its first part.

# %% [markdown]
# ### Exercise 1: sort the recipes
#
# Before we print the table: from `RECIPES` and the YAML files themselves, set
#
# - `runner_ids`: the list of the ids of the recipes that are runners, in the order `recipe_ids()` gives;
# - `most_rules`: the largest number of **rules** listed in the YAML file of any config recipe (read the files; the `rules:` list of each).

# %%
runner_ids = None  # TODO: list of the ids of the runner recipes, in recipe_ids() order
most_rules = None  # TODO: the largest length of the `rules:` list over the config recipes' YAML files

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
# Now the table, and the reasons.

# %%
kinds = pd.DataFrame(
    {
        "id": rid,
        "title": RECIPES[rid].title,
        "kind": "config" if RECIPES[rid].config is not None else "runner",
        "file or function": RECIPES[rid].config.name if RECIPES[rid].config is not None else RECIPES[rid].runner.__name__,
    }
    for rid in recipe_ids()
).set_index("id")
assert all((RECIPES[rid].config is None) != (RECIPES[rid].runner is None) for rid in RECIPES)  # exactly one of the two
print(kinds["kind"].value_counts().to_string())
print()
print(kinds[kinds["kind"] == "runner"][["title", "file or function"]].to_string())

# %% [markdown]
# **Why is a recipe a runner?** A config describes one run of the daily engine (`run_backtest`). A recipe that is not a single run of that engine needs a few lines of Python around it. The reasons, read from the code and its docstrings, fall into four groups
# (we type them here as a table and then check that the table covers the runners exactly):
#
# | Group | Recipes | Why a runner |
# |---|---|---|
# | one contract, fixed capital | `1`, `2`, `3` | the first chapters size a single contract of one instrument, before there is a configuration to speak of |
# | not a backtest | `4-handcrafting`, `4-selection`, `correlation`, `15` | they compute weights, an instrument choice, covariance matrices or a forecast, not a series of returns of a portfolio (`15` runs no backtest in the original either) |
# | a config plus something | `16`, `25`, `25-costs-buffering`, `28`, `29`, `30`, `30-spread`, `tactic4` | one or more YAML files drive the engine, and the runner adds what the report needs: the allocation between two configs (`16`), an unrounded comparison run (`25`), the synthetic price and carry series (`28` to `30-spread`), the portfolio risk (`tactic4`) |
# | not the daily engine | `26`, `27` | fast mean reversion runs on hourly bars through an event simulator (Part VII), not on daily positions |

# %%
RUNNER_GROUPS = {
    "one contract, fixed capital": ["1", "2", "3"],
    "not a backtest": ["4-handcrafting", "4-selection", "correlation", "15"],
    "a config plus something": ["16", "25", "25-costs-buffering", "28", "29", "30", "30-spread", "tactic4"],
    "not the daily engine": ["26", "27"],
}
covered = sorted(rid for ids in RUNNER_GROUPS.values() for rid in ids)
assert covered == sorted(kinds.index[kinds["kind"] == "runner"]), "the table above must cover exactly the runners"
yaml_files = sorted(p.name for p in CONFIG_DIR.glob("*.yaml"))
behind_a_recipe = sorted(RECIPES[rid].config.name for rid in RECIPES if RECIPES[rid].config is not None)
print("runner groups cover exactly the runner recipes: asserted")
print("YAML files in examples/configs:", len(yaml_files), "| used directly by a config recipe:", len(behind_a_recipe))
print("not used directly by one:", [f for f in yaml_files if f not in behind_a_recipe])
for name in yaml_files:
    load_config(CONFIG_DIR / name)  # raises if one is invalid
print("every file in the folder loads and validates: asserted")

# %% [markdown]
# **So what can `afts3 backtest` run?** Every YAML file in `examples/configs/`, including the ones that no config recipe points at (the two legs of recipe 16, the two files of recipe 25, the synthetic spreads, `tactic4`). What `afts3 backtest` does **not** give
# you is what a runner adds: for those, use `afts3 chapter <id>`. The reports differ accordingly, as the Outputs section of recipes 28 to 30-spread (the synthetic price) showed in Part VIII.
#
# ### A report from Python
#
# The command line is a thin layer over three calls you can make yourself: run something, turn it into a result with `outputs` and `stats`, and `write_report(result, out_dir, title, info, config_text)`.
# For a config, `backtest_as_chapter_result` makes the result, exactly as `afts3 backtest` does. Here is the gross variant of recipe 11, with a title and an info line of our own.

# %%
gross_run = run_backtest(variant, repo)
gross_result = backtest_as_chapter_result(gross_run)
out_py = WORK / "from-python"
path = write_report(
    gross_result,
    out_py,
    "Recipe 11 without costs",
    {"Why": "the same config with costs_enabled false", "Capital": f"{config.capital:,.0f}"},
    yaml.safe_dump(variant.model_dump(mode="json"), sort_keys=False),
)
print("wrote", tidy(str(path)))
print("\n".join(path.read_text().splitlines()[:22]))

# %% [markdown]
# The `info` dictionary becomes the bullet lines under the title (each value is formatted with `format_cell`, below); `config_text` becomes the Config section. The pieces `write_report` uses are public too:
# `stats_table` turns the nested statistics into a table, `returns_frame` collects the `perc_return*` outputs into one DataFrame, and `plot_equity` and `plot_drawdown` return matplotlib figures you can show or save.

# %%
print(stats_table(gross_result.stats).round(3).to_string())
print("\ncolumns of returns_frame:", list(returns_frame(gross_result.outputs).columns))
plot_equity(gross_run.portfolio_returns.rename("recipe 11, no costs"))

# %% [markdown]
# **`format_cell`** decides how every table cell prints, so a report never fails on an odd value. Missing values become empty, floats get four significant digits, timestamps print as dates (with the time of day only when it is not midnight, as for hourly data),
# and a `|` is escaped so it cannot break a Markdown table.

# %%
examples = [None, float("nan"), 0.0123456, 1234.5678, 7, True, pd.Timestamp("2022-09-30"), pd.Timestamp("2022-11-03 20:00"), "a|b"]
pd.DataFrame({"value": [repr(v) for v in examples], "printed as": [format_cell(v) for v in examples]})

# %% [markdown]
# ## Experiment
#
# **An experiment, not a recommendation.** What does the **risk target** do? We run recipe 11's configuration at several risk targets and read the realised numbers. After the exercises we return to what the numbers say about the tolerance of exercise 1.

# %%
sweep = {}
for target in (0.05, 0.10, 0.20, 0.30):
    stats = run_backtest(config.with_updates(risk_target=target), repo).stats["aggregate"]
    sweep[target] = {
        "ann_mean": stats["ann_mean"],
        "ann_std": stats["ann_std"],
        "Sharpe ratio": stats["sharpe_ratio"],
        "max_drawdown": stats["max_drawdown"],
    }
sweep = pd.DataFrame(sweep).T
sweep.index.name = "risk_target"
sweep["ann_std / risk_target"] = sweep["ann_std"] / sweep.index.to_series()
sweep.round(4)

# %% [markdown]
# **What is measured.** The realised standard deviation follows the risk target closely (the last column is nearly constant), the mean return follows it too, and the **Sharpe ratio hardly moves**: the risk target is the dial of the **size** of the bet, not of its quality.
# The maximum drawdown grows with it, and at the largest target it is above one: a loss of more than all the capital is possible in this table because the books keep the capital **fixed** and add up daily returns (a drawdown is a sum of losses of a fraction of the starting capital, not of what is left).
# The realised standard deviation is **above** the risk target at every target, by about the same factor (the last column: about 1.09 each time). That is a systematic excess, not noise, and it is not specific to this config:
# the same kind of excess shows in the Part VIII recipes (08.3) and the bug log records it as unexplained. One plausible reason is that the volatility estimate lags and misses fast changes; **this notebook did not investigate it**.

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
# **Predict first, then run the next cell:** it runs both backtests and prints the measured ratio, above the checks. The checks accept a prediction that is within `TOLERANCE` of the measurement; the Experiment section after the exercises explains why a tolerance is needed at all and why this size.

# %%
half_config = None  # TODO: a copy of `config` with half the risk target
predicted_std_ratio = None  # TODO: your prediction of the ratio of the two realised standard deviations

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
worst_return = None  # TODO: the smallest daily value of perc_return_agg in returns.parquet
worst_date = None  # TODO: the date it happened, as "YYYY-MM-DD"

# %%
_recipe_returns = run_recipe("11").outputs["perc_return_agg"].dropna()
_checks.check_close(worst_return, float(_recipe_returns.min()), "worst_return")
_checks.check_true(
    None if worst_date is None else str(worst_date)[:10] == str(_recipe_returns.idxmin().date()),
    "worst_date",
    "the date is the index of the row where the minimum sits",
)

# %% [markdown]
# ## Experiment, continued: why the ratio is not exactly one half
#
# The measured ratio of exercise 2 is close to one half but not equal to it, and the checks needed a tolerance. Two things in the pipeline are not proportional to the risk target. We find them by switching them off one at a time (a **controlled** comparison:
# each row changes only what its label says).
#
# - **Buffering rounds.** The no-trade band around the optimal position has edges rounded to whole contracts (03.5). Halving the target halves the unrounded edges, but rounding a halved number is not half of rounding the whole one.
# - **Costs use rounded trades.** The P&L charges costs on trades rounded to whole contracts (NOTE-004), so costs do not halve exactly either.

# %%
variants = {
    "as in the recipe (buffered, costs on)": config,
    "buffered, costs off": config.with_updates(costs_enabled=False),
    "unbuffered, costs on": config.with_updates(position_management={"method": "none"}),
    "unbuffered, costs off": config.with_updates(position_management={"method": "none"}, costs_enabled=False),
}
rows = {}
for label, cfg in variants.items():
    full = run_backtest(cfg, repo).stats["aggregate"]["ann_std"]
    half = run_backtest(cfg.with_updates(risk_target=config.risk_target / 2), repo).stats["aggregate"]["ann_std"]
    rows[label] = {"std ratio": half / full, "distance from one half": abs(half / full - 0.5)}
departures = pd.DataFrame(rows).T
print(departures.to_string(float_format=lambda x: f"{x:.2e}" if x < 0.001 else f"{x:.5f}"))
print(f"\ntolerance of the exercise: {TOLERANCE} | largest distance above: {departures['distance from one half'].max():.1e}")
assert departures["distance from one half"].max() < TOLERANCE / 10

# %% [markdown]
# **What is measured.** With neither buffering nor costs the ratio is one half to within floating-point error: positions are exactly proportional to the risk target, so returns are too. Switching **costs** on moves it by a very small amount;
# switching **buffering** on moves it by more (the band edges are rounded), and the full recipe is the sum of the two. The largest distance in the table is far below the tolerance of the exercise: the tolerance is set well *above* the measured departure (the assertion in the cell requires at least ten times),
# so that it forgives the rounding but still fails a wrong prediction (the ratio of the *variances*, or no change at all, is nowhere near).
# The practical lesson: **scaling the risk target scales the whole result**, and the small remainder is rounding in whole contracts. With a small account (06.1) the rounding is much larger.

# %% [markdown]
# ## Pitfalls
#
# - **A risk target is a fraction.** Twenty percent is `0.20`, not `20`. The configuration refuses the second, but a number such as `2` would be refused only because it is above one; read your own file.
# - **A typo in a key is an error, not a silent default.** That is deliberate (a misspelt key must not run with the default), and it is why the model refuses unknown keys.
# - **`with_updates` merges nested sections and replaces lists.** To change one rule you must give the whole `rules` list; to change one instrument's weight you name only that instrument. It cannot *remove* a key such as an instrument.
# - **A recipe report is not a backtest report.** They show the same numbers with different row names and sections (the table above). Do not compare them cell by cell.
# - **A report folder is overwritten.** Running into an existing `--out` replaces `report.md`, and removes stale charts if the new run has no returns; keep reports you want to compare in different folders.
# - **A report is only as good as its sample.** Read the Sample section before the Statistics: a Sharpe ratio is an estimate with an error that depends on the number of years (09.2).
# - **Not financial advice.** A report that prints a Sharpe ratio describes what the rules did to this history. Paper trade anything you build before risking money.

# %% [markdown]
# ## Recap
#
# - **`afts3 chapters`** lists the recipes; **`afts3 chapter <id> --out DIR`** runs one and writes a **report**; **`afts3 backtest <config.yaml> --out DIR`** runs your own **config**. A command that fails returns the **exit code** `2`; success is `0`.
# - A **report** has a title and info lines, a **Sample**, a **Statistics** table, **Other results** (when the result has them), **Plots**, **Outputs** (the other series, last rows only) and **Config**; the folder also holds `returns.parquet`, from which the statistics can be rebuilt.
# - A **config** is a **YAML** file validated by `StrategyConfig` when it is loaded; fields left out take defaults; `with_updates` returns a validated copy (nested sections merged, lists replaced); a **validation error** names the field and says what to do.
# - A recipe is a **config** or a **runner**; runners exist for one-contract demos, tools that are not backtests, a config plus an extra computation, and the hourly event simulator.
# - `write_report` is the same writer from Python; `format_cell` makes any value printable in a table.
# - The risk target scales the positions, hence the returns: the realised standard deviation follows it almost exactly, and the remainder is rounding in the buffer and in the costs.
#
# ## Glossary terms
#
# - **CLI (command-line interface)**, **Config (strategy configuration)**, **Exit code**, **Report**, **Runner (recipe)**, **Validation error**, **YAML** (new terms).
# - **Recipe**, **Sharpe ratio**, **Back-adjusted price** (existing terms).
#
# ## Further reading
#
# - `docs/architecture.md`: the layers and the daily pipeline behind the commands.
# - `README.md` at the repository root: installation and the same three commands.
# - Previous: [08.3](08_3_calendar_spreads_vix.ipynb), *Calendar spreads (VIX), and the Part VIII wrap-up*.
# - Next: [09.2](09_2_trusting_a_backtest.ipynb), *Overfitting, look-ahead and how to trust a backtest*.

# %%
TMP.cleanup()
print("temporary folder removed:", not WORK.exists())
