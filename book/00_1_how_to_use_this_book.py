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
# # 00.1 How to use this book
#
# ## Where this comes from
#
# This is the front door of the AFTS3 book: how the notebooks work, how to run them, and
# a short refresher on the handful of pandas tools every later notebook uses.
#
# | | |
# |---|---|
# | AFTS chapter | — (before Chapter 1) |
# | Original file | — |
# | `afts3` modules | none yet (plain pandas) |
# | Recipe id | — |

# %% [markdown]
# ## Why this matters
#
# Systematic trading means writing your rules down as code and testing them on history
# before you risk money; this book teaches you to do that yourself instead of trusting a
# black box.

# %% [markdown]
# ## Learning objectives
#
# - Know what this book is (and is not), and how its notebooks are organised.
# - Run a notebook, do an exercise and read the result of a check.
# - Use five pandas tools that appear everywhere later: a `Series`, index alignment,
#   `shift`, `diff` and `ewm`.
#
# ## Prerequisites
#
# - You have run `uv sync` once in the repository folder (see `book/README.md`).
# - You can type a line of Python and press Shift+Enter. No trading or maths background is
#   needed.

# %% [markdown]
# ## Intuition first
#
# ### What this book is
#
# Robert Carver's book *Advanced Futures Trading Strategies* ("AFTS") describes a family of
# trading strategies for **futures** (contracts to buy or sell something later at a price
# agreed today; notebook 00.2 explains them properly). It came with example Python code.
# `afts3` is a tidied-up, tested version of that code, and this book walks you through the
# ideas one notebook at a time.
#
# It is **not** a trading signal service and nothing here is a recommendation. Every number
# you will see comes from historical data, and the past does not promise anything about the
# future. **This is not financial advice; paper trade anything you build before risking money**
# (paper trading means running your strategy with pretend money while watching real prices,
# so mistakes cost nothing).
#
# ### How a notebook is laid out
#
# Every notebook follows the same order, so you always know where you are:
#
# 1. **Where this comes from**: the AFTS chapter and the original code file.
# 2. **Why this matters**: one line on why a retail trader should care.
# 3. **Learning objectives and prerequisites**.
# 4. **Intuition first**: the idea in plain English, before any formula.
# 5. **The maths, explained**: formulas, with every symbol explained in words.
# 6. **Build it yourself**: exercises with instant checks.
# 7. **The library way**: the same thing done with one call to `afts3`.
# 8. **Experiment**: things to change and re-run.
# 9. **Pitfalls**: common mistakes.
# 10. **Recap, glossary and further reading**.
#
# ### How exercises and checks work
#
# An exercise cell sets an answer to `None` with a `# TODO` comment. You replace `None`
# with your answer and run the cell, then run the **check cell** underneath it. The check
# prints one of three things:
#
# - `✅ name correct`: well done.
# - `⏳ name not attempted yet`: you have not replaced `None` yet. The notebook still runs
#   to the end, so you can read ahead and come back.
# - a red `AssertionError`: not quite. The message shows what you entered and,
#   for a single number, whether it is too high or too low (never the answer). Fix the
#   answer and run both cells again.
#
# Stuck? Each exercise has a worked answer in `book/solutions/`, in a notebook with the
# same name plus `_solution`. Try first: you learn far more from a wrong attempt than from
# reading the answer.
#
# ### Running Jupyter
#
# From the repository folder, in a terminal:
#
# ```bash
# uv sync            # once: installs Python packages into a private environment
# uv run jupyter lab # opens Jupyter in your web browser
# ```
#
# In Jupyter, open the `book/` folder and double-click a notebook. Run a cell with
# **Shift+Enter**. Run cells from top to bottom: later cells use variables made by earlier
# ones. If things get confusing, use *Kernel → Restart Kernel and Run All Cells*.
#
# The notebooks are saved without their outputs (charts, tables). That is deliberate: you
# run them yourself and see fresh results.

# %% [markdown]
# ### A pandas refresher
#
# **pandas** is the Python library we use for tables of numbers. Its two main objects:
#
# - a **`Series`**: one column of numbers, each with a label. The labels are called the
#   **index**. For prices the index is usually dates.
# - a **`DataFrame`**: several Series side by side, sharing one index (a table).
#
# Run the next cell to make a small price Series for one week.

# %%
import pandas as pd

dates = pd.date_range("2024-01-01", periods=5, freq="B")  # "B" = business days
prices = pd.Series([100.0, 102.0, 101.0, 105.0, 107.0], index=dates, name="price")
prices

# %% [markdown]
# **Index alignment.** When you combine two Series, pandas matches them up **by label,
# not by position**. If a label exists in only one of them, the result for that label is
# `NaN` ("not a number", pandas' marker for a missing value). This protects you from
# accidentally adding Monday's number to Tuesday's.

# %%
other = pd.Series([1.0, 1.0, 1.0], index=dates[2:])  # only Wednesday to Friday
prices + other  # Monday and Tuesday become NaN: there is nothing to add them to

# %% [markdown]
# **`shift`** slides the values along the index. `prices.shift(1)` puts yesterday's price
# next to today's date. The first value becomes `NaN` because there is no "yesterday" for
# it.

# %%
pd.DataFrame({"today": prices, "yesterday": prices.shift(1)})

# %% [markdown]
# **`diff`** is "today minus yesterday" in one step, so `prices.diff()` is the same as
# `prices - prices.shift(1)`. For prices this is the daily **price change**.

# %%
prices.diff()

# %% [markdown]
# **`ewm`** stands for "exponentially weighted moving". `prices.ewm(span=3).mean()` is a
# kind of average that gives recent values more weight than old ones; `span` controls how
# quickly old values fade (bigger span, slower fade). Trading strategies use it constantly,
# for example to estimate how jumpy prices have been recently. The maths section below
# shows exactly how it is calculated.

# %%
pd.DataFrame({"price": prices, "ewm span=3": prices.ewm(span=3, adjust=False).mean()})

# %% [markdown]
# ## The maths, explained
#
# Write $p_t$ for the price on day $t$ (the small $t$ just counts days: $t=1$ is the first
# day, $t=2$ the second, and so on).
#
# **Price change** (`diff`):
#
# $$\Delta p_t = p_t - p_{t-1}$$
#
# $\Delta p_t$ ("delta p") is the change on day $t$: today's price minus yesterday's price
# $p_{t-1}$. There is no change on day 1 because there is no day 0.
#
# **Exponentially weighted moving average** (`ewm(span=s, adjust=False).mean()`):
#
# $$m_1 = p_1, \qquad m_t = \alpha\, p_t + (1-\alpha)\, m_{t-1}, \qquad
#   \alpha = \frac{2}{s + 1}$$
#
# In words: the average $m_t$ starts at the first price. Each new day it moves a fraction
# $\alpha$ ("alpha") of the way towards today's price and keeps the rest, $1-\alpha$, of
# yesterday's average. With span $s=3$, $\alpha = 2/4 = 0.5$: each day the average moves
# halfway towards the latest price. The weight on a price $k$ days old is proportional to
# $(1-\alpha)^k$, which shrinks fast; that is the "exponential" in the name.
#
# (`adjust=False` asks pandas to use exactly this recursion. With the default
# `adjust=True` the early values are computed slightly differently; after a few spans the
# two agree. We always name EWM parameters such as `span=` explicitly so the code says
# what it means.)

# %% [markdown]
# ## Build it yourself
#
# ### Exercise 1: daily price changes
#
# Using `prices` from above, make a Series `changes` of daily price changes **without**
# using `.diff()`: use `shift` and a subtraction instead.

# %%
changes = None  # TODO: replace None with today's price minus yesterday's (use .shift)

# %%
_checks.check_close(changes, prices.diff(), "changes")

# %% [markdown]
# ### Exercise 2: an exponentially weighted average by hand
#
# Use the recursion from the maths section with span $s=3$ (so $\alpha=0.5$) on the five
# prices 100, 102, 101, 105, 107. What is the last value, $m_5$? Work it out with plain
# arithmetic (pencil or Python), then type the number.
#
# Hint: $m_1 = 100$, $m_2 = 0.5 \times 102 + 0.5 \times 100 = 101$. Keep going.

# %%
ewm_last = None  # TODO: replace None with m_5, the last value of the average

# %%
_checks.check_close(ewm_last, prices.ewm(span=3, adjust=False).mean().iloc[-1], "ewm_last")

# %% [markdown]
# ## The library way
#
# This notebook uses only pandas, which *is* the library here: `prices.diff()` and
# `prices.ewm(span=3, adjust=False).mean()` do in one call what you did by hand. From
# notebook 00.2 on, you will load real market data with the `afts3` package:
#
# ```python
# from afts3.data.parquet import ParquetRepository
# repo = ParquetRepository()
# repo.daily_prices("SP500_micro")
# ```

# %% [markdown]
# ## Experiment
#
# - Change `span=3` to `span=1` and to `span=10` in the `ewm` table cell. Which one
#   follows the price most closely? Why? (Hint: compute $\alpha$ for each.)
# - Make `other` cover different dates (for example `index=dates[:2]`) and re-run
#   `prices + other`. Where do the `NaN`s appear now?
# - Try `prices.shift(-1)`. What does a negative shift do, and why would using it in a
#   trading rule be cheating? (It looks into the future.)

# %% [markdown]
# ## Pitfalls
#
# - **Running cells out of order.** A variable may hold a value from an older run. When in
#   doubt, restart the kernel and run all cells.
# - **Forgetting the first `NaN`.** `diff` and `shift(1)` always leave the first value
#   missing. pandas skips `NaN` in sums and means, which is usually what you want, but be
#   aware it is there.
# - **Mixing up position and label.** `prices.iloc[-1]` means "the last value by
#   position"; `prices.loc["2024-01-05"]` means "the value labelled 5 January 2024". This
#   book uses `.iloc` for positions and `.loc` for labels.
# - **Looking ahead.** Any calculation that uses tomorrow's data to decide today's trade
#   (such as `shift(-1)`) makes a backtest look far better than reality.

# %% [markdown]
# ## Recap
#
# - Each notebook goes intuition → maths → build it yourself → library way → experiment.
# - Replace `None` in an exercise, then run its check: ✅ correct, ⏳ not attempted, or an
#   error that shows what you entered and whether it is too high or too low.
# - A pandas `Series` is numbers with labels (an index); arithmetic aligns by label.
# - `shift(1)` gives yesterday's value, `diff()` gives today minus yesterday, and
#   `ewm(span=...)` gives an average that favours recent values.
# - Nothing in this book is financial advice; paper trade anything you build before risking
#   money.
#
# ## Glossary terms
#
# - **Futures**: a contract to buy or sell something later at a price agreed today.
# - **Paper trading**: running a strategy with pretend money on live prices.
# - **Series / DataFrame / index**: a labelled column / a table / the labels.
# - **`NaN`**: pandas' marker for a missing value.
# - **Price change** $\Delta p_t$: today's price minus yesterday's.
# - **EWMA** (exponentially weighted moving average): an average whose weights fade
#   geometrically with age; $\alpha = 2/(\text{span}+1)$.
#
# ## Further reading
#
# - Robert Carver, *Advanced Futures Trading Strategies* (2023), Introduction.
# - The pandas "10 minutes to pandas" guide in the pandas documentation.
# - Next: notebook 00.2, *Futures 101*.
