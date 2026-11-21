# Intent: AFTS3 — a learnable systematic futures trading application and companion book

Author: septem9907 (originator / product owner), drafted with Claude Code.
Date: 2026-11-22. Status: **draft rev 2 — owner decisions incorporated, awaiting acceptance**.
Stage: 1 · Plan (ANT-SDLC). Intent home: `afts3/docs/intent/`.
Next artifact: `afts3/docs/spec/spec-afts3.md` (requirements and design), then `plan.md`.

Revision history:
- rev 1 (2026-11-22): first draft from codebase study.
- rev 2 (2026-11-22): owner answered the open questions (§10 → *Decisions*); added the bug-fix policy
  and bug log (§5, §8) and chapter traceability (§2.4).

---

## 1. Problem

I am a retail trader learning to build a systematic trading system. My learning material is
`afts3/`: the example code from Robert Carver's *Advanced Futures Trading Strategies* (AFTS),
36 Python scripts (~8,600 lines) plus 24 CSV data files. The code teaches a lot, but in its current
form it does not help me become a better trader or engineer:

1. **It is a pile of scripts, not an application.** Each `chapterN.py` imports functions from earlier
   chapters (`chapter11` depends on `chapter3/4/5/7/8/10`) and ends in a near-identical 50–100 line
   `__main__` block that hard-codes instruments, multipliers, costs, capital and rule specs as dicts.
   There is no package, no configuration, no tests, no README, and no version control.
2. **Concepts are organised by book chapter, not by domain.** Volatility estimation, position sizing,
   forecasting, costs, buffering and P&L accounting are spread across files and duplicated with small
   variations (e.g. `get_fdm` vs. inline FDM tables, three `calculate_position_dict_with_*` variants).
   It is hard to see that the whole book is one pipeline with swappable parts.
3. **It is fragile and partly broken.** Data is CSV read with a custom `pd_readcsv`; the code relies on
   pandas idioms that break or change meaning under pandas 3 (positional `series[-1]`,
   `reindex(method="ffill")` patterns, chained assignment under copy-on-write); `matplotlib.use("TkAgg")`
   is forced at import. Some scripts appear not to run as written (see §8, *Bugs in the original code*).
4. **My previous attempt (`afts2/`) did not solve this.** It ported chapters 1–11 and added a
   pysystemtrade-style skeleton (`objects/`, `sysdata/`, `systems/`, `brokers/`, `production/`), but:
   - the real logic still lives in chapter-shaped files (`examples/chapterN.py`) plus two overlapping
     helper modules (`examples/utils.py`, `examples/utils2.py`) with duplicated constants and functions;
   - the framework layers (strategies, backtesting engine, brokers, production processes) are mostly
     speculative scaffolding that the trading logic does not use;
   - too many technologies were introduced at once (pandas, polars, daft, Delta Lake, MinIO, DuckDB),
     and runtime dependencies are empty while everything sits in the dev group;
   - documentation has drifted from the code (README says `data/`, ARCHITECTURE says `afts2.data.sim`,
     code has `afts2.sysdata.sim`), and there are only 4 tests.
5. **I have no structured path to learn the material by doing.** Reading the book plus running scripts
   with `!python chapterN.py` (as `afts3/run.ipynb` does) shows numbers but not intuition. As an
   inexperienced retail trader I need guided, hands-on lessons that build from "what is a futures
   contract" to "how do I run a diversified trend + carry system with small capital".

## 2. Proposed outcome

Two deliverables that reinforce each other, plus a clear runway for future versions.

### 2.1 AFTS3 — a Python application project (this version, v3.0)

- An installable, `uv`-managed, `src/`-layout Python package `afts3` that implements **all** strategies
  and techniques in the current `afts3/` code (chapters 1–30, `tactic4`, handcrafting, static instrument
  selection, correlation estimation, dynamic optimisation, hourly mean-reversion simulation).
- Organised **by domain, not by chapter**: one place each for data access, instrument metadata,
  volatility/risk, position sizing, forecast rules, forecast combination, portfolio construction,
  costs, buffering/optimisation, P&L accounting, order/fill simulation, and performance analytics.
- **Config-driven backtests**: a single strategy definition (instruments, capital, risk target,
  rules, weights, costs) replaces the 30 duplicated `__main__` blocks. Each book chapter becomes a small
  example config/recipe, not a copy of the pipeline.
- **All data in Parquet** with a documented schema, behind a data-access interface so a DuckDB backend
  can be added later without touching strategy code.
- **pandas 3.x** throughout, written to be copy-on-write-safe and free of deprecated idioms.
- **Tests that prove behaviour**: unit tests for each building block, and regression ("golden master")
  tests that compare the refactored pipeline with results captured from the original scripts. Where a
  bug in the original is fixed, the regression test records the expected deviation and cites the bug's
  ID in the bug log (§8).
- A thin CLI (e.g. `afts3 backtest <config>`, `afts3 data convert`) and readable reports (stats table,
  equity curve, drawdown).

### 2.2 The AFTS3 Book — learn-by-doing Jupyter notebooks

A sequence of notebooks, written for an inexperienced retail trader, that teaches the concepts in the
codebase by having me build each piece first by hand in pandas, then use the `afts3` library version,
then experiment. Proposed organisation (to be refined in `spec.md`):

| Part | Notebooks (indicative) | Source in current code |
|---|---|---|
| 0. Before you start | How to use this book & set up the environment; futures 101 (contracts, multipliers, margin, expiry, rolling, back-adjusted vs. current price); a tour of the data; honest expectations, risk of ruin, and why this is not financial advice | data files, `instrument_config.csv` |
| I. Measuring returns and risk | Returns and performance statistics (Sharpe, skew, tail ratios, drawdown); buy & hold one contract; risk targeting with fixed vol; variable vol estimates; position sizing in contracts; minimum capital; turnover | ch1–3 |
| II. Building a portfolio | FX and multiple currencies; instrument weights and IDM; handcrafting (clustering correlations); choosing instruments with limited capital (risk-adjusted costs) | ch4, `chapter4_handcrafting`, `chapter4_static_instrument_selection` |
| III. Trend following | Trend filter (long only → long/short); forecasts, scaling and capping; trading costs and why they matter; buffering; multiple speeds and the FDM | ch5–9 |
| IV. Carry and combining strategies | Futures curves and carry; combining trend + carry; dynamic allocation between them | ch10–11, ch16 |
| V. Improving forecasts | Adjusted trend; vol regimes; spot trend; seasonal carry; normalised & asset-class trend; cross-sectional momentum and carry; breakout; value; acceleration; skew | ch12–15, ch17–24 |
| VI. Trading with small capital | Dynamic optimisation: integer positions, tracking error, costs and buffering; correlation/covariance estimation | ch25 (+ variants), `correlation_estimate`, `tactic4` |
| VII. Fast trading and execution | Hourly data; mean reversion with limit orders; order/fill simulation, tick size; safer mean reversion with overlays | ch26–27 |
| VIII. Relative value | Cross-instrument spreads; triplets/butterflies; calendar spreads (VIX term structure) | ch28–30 |
| IX. From backtest to real trading | Running AFTS3 as an application; avoiding overfitting and look-ahead bias; paper trading; operational risk; what pysystemtrade adds for production | whole package |

Each notebook follows the same template:
1. **Why this matters** (plain-language motivation, retail-trader framing).
2. **Learning objectives** and prerequisites (which earlier notebooks).
3. **Intuition first** — a picture or toy example before formulas.
4. **Build it yourself** — small code cells with `TODO` exercises and immediate `assert` checks.
5. **The library way** — the same result via the `afts3` API, linking concept to production code.
6. **Experiment** — "change this parameter and predict what happens" prompts.
7. **Pitfalls** — look-ahead bias, overfitting, ignoring costs, over-leverage, too-small capital.
8. **Recap, glossary terms, and further reading** (book chapter references).

Solutions live separately (e.g. `book/solutions/`) so I can try first. All notebooks must run top to
bottom against the packaged Parquet data, and are executed in CI so the book never drifts from the code.

The book lives **inside the `afts3` repository** (`afts3/book/`). It is written in clear English
throughout; it **may include mathematical derivations**, but every formula is also explained in plain
words (what each symbol means, why the step is taken, and what it implies for a trader), so the maths
supports the explanation rather than replacing it.

### 2.3 Future versions (direction, not scope of v3.0)

- **v3.1+ DuckDB** as the backing store/query engine for prices, carry, instrument metadata and backtest
  results (Parquet remains the interchange format; DuckDB can query Parquet in place).
- **Polars** for heavy data processing where it clearly beats pandas, introduced behind the same
  interfaces, not as a parallel code path.
- **pysystemtrade integration**: use it as the reference for production concerns (data pipelines,
  broker connectivity via IB, order stacks, process control, reporting), via adapters/export rather than
  importing it into the core (see constraints on pandas versions).
- **Interactive Brokers** is the intended broker for the production phase. Later versions add live data
  ingestion, paper trading on an IB paper account, then live trading and monitoring.
- **More instruments**: v3.0 uses the instruments already in the data (see §4); a later version should
  widen the universe (more price and carry histories) so the portfolio chapters can be run realistically.

### 2.4 Traceability: relating the new code to the original chapters

The new code is organised by domain, so `chapter10.py` no longer exists as a file. I still need to be
able to go from "I am reading chapter 10 of the book / the original `chapter10.py`" to "this is where it
lives now", and back. Proposed mechanisms (the spec picks the final set):

1. **Original code kept, read-only.** Branch `main` preserves the original scripts unchanged. On
   `develop` a copy lives in `legacy/afts_original/` (excluded from the package, linting and formatting)
   so it can be read side by side and used to regenerate golden-master fixtures.
2. **Chapter map** — `docs/chapter-map.md`, one table per original file listing every original function
   or class → its new location (`afts3.module.function`), plus a note when it was merged, renamed,
   generalised, split or dropped (with the reason). Also the reverse view: per new module, which
   chapters it serves.
3. **A test that keeps the map complete.** A test parses every `def`/`class` in `legacy/afts_original/`
   and fails if any is missing from the chapter map, and fails if a mapped target does not import.
   The map cannot silently go stale.
4. **References in the code itself.** Each public function's docstring carries a short reference line,
   e.g. `AFTS: ch10 · original: chapter10.calculate_smoothed_carry`, so searching the codebase for
   `ch10` or the original function name finds the new implementation.
5. **One runnable recipe per chapter.** `examples/configs/ch01_*.yaml … ch30_*.yaml` (plus `tactic4`,
   handcrafting, instrument selection) reproduce what each original `__main__` block did, runnable with
   `afts3 chapter 10` or `afts3 backtest examples/configs/ch10_carry.yaml`, with a short comment on what
   the chapter demonstrates.
6. **Book cross-links.** Every notebook starts with a "Where this comes from" box: AFTS chapter(s),
   original file(s), new modules used, and the chapter recipe; the book also has a chapter → notebook
   index.

## 3. What I want to learn from this (knowledge, skills, techniques)

The codebase covers these — the application and the book should make each explicit:

- **Futures mechanics**: multipliers, tick sizes, FX conversion, back-adjusted vs. current prices, roll
  calendars, price vs. carry contracts, contract-date arithmetic.
- **Risk and sizing**: percentage vs. price-point volatility, EWMA vol blended with long-run vol,
  annualisation (256 business days), risk target τ, position = f(capital, τ, weight, IDM, vol, price,
  multiplier, FX), minimum capital, turnover.
- **Performance analysis**: annualised mean/std, Sharpe ratio, skew, lower/upper tail ratios,
  drawdowns, frequency-aware statistics.
- **Forecasting**: EWMAC trend, carry (annualised, vol-adjusted, smoothed), breakout, value,
  acceleration, skew, normalised/asset-class/relative prices, seasonal adjustment, synthetic spot,
  vol-regime attenuation, forecast scaling (target average |forecast| = 10), capping at ±20, forecast
  combination and the forecast diversification multiplier (FDM).
- **Portfolio construction**: instrument weights, IDM, hierarchical-clustering handcrafting, greedy
  instrument selection by risk-adjusted cost and expected Sharpe, correlation/covariance estimation on
  weekly returns with exponential weighting.
- **Trading costs and execution**: cost per contract (spread + commission), costs in Sharpe-ratio
  units, vol-deflated historical costs, rolling costs, buffering/no-trade zones, dynamic optimisation
  with integer contracts and cost penalties, limit vs. market orders, fill simulation.
- **Relative value**: spread/triplet construction with ratios, calendar spreads.
- **Research hygiene**: look-ahead bias (e.g. the seasonal adjustment in ch15 is explicitly
  forward-looking), overfitting, out-of-sample thinking, survivorship of instruments.
- **Engineering skills**: packaging with `uv`, domain-driven module design, pure functions over
  pandas, configuration over code, Parquet data management, testing numerical code (golden masters,
  property tests), git branching, CI, reproducible notebooks.

## 4. Affected users and systems

- **Me** — as learner (the book), as researcher (backtests via config/notebooks) and as future operator
  (paper/live trading in later versions).
- **`afts3/`** — becomes a git repository; `main` preserves the original code, `develop` carries the
  refactor. AFTS3 is **independent of `afts2`** — no imports, shared code or shared environment.
- **`afts2/`** — not changed and not depended on. Its lessons (e.g. the forecast "magic number 10"
  scaling bug found in its history) may inform v3.
- **`pysystemtrade/`** (my fork) — reference for architecture and future production integration; not
  modified in v3.0.
- **Data** — the 24 CSV files (daily adjusted/current prices, carry contracts, hourly prices, FX,
  instrument config, example returns) become Parquet. The universe for v3.0 is what these files hold:
  price/carry histories for sp500, eurostx, us2, us5, us10, gas, vix1–3 (hourly for sp500, us2, us10;
  EUR FX), and metadata plus return histories for the 16 instruments in `instrument_config.csv` /
  `example_instrument_returns.csv` (used for handcrafting and instrument selection).

## 5. Constraints

1. **Process**: follow `CONSTITUTION.md` and the ANT-SDLC flow — this `intent.md` → `spec.md` →
   `plan.md` → build/test → review. Each stage's artifact is committed.
2. **Version control**: initialise git in `afts3/`; the first commit on branch `main` is the original
   code exactly as it is today (the SDLC documents under `docs/` follow in their own commit, so the
   original snapshot stays clean); create `develop` from it and do all refactoring there. Never rewrite
   `main`'s original history.
3. **Data format**: replace every CSV with Parquet in this version. No CSV remains on the runtime path
   (a one-off conversion script may read the original CSVs).
4. **Libraries in v3.0**: pandas **3.x** (with numpy/scipy/matplotlib as needed). **Do not** add polars or
   DuckDB in v3.0; design seams so they can be added later.
5. **Python & tooling**: Python ≥ 3.12, `uv`, black/isort/ruff (88 chars), pytest — consistent with
   `afts2` conventions (`df_` prefixes, lowercase instrument codes, `UPPER_CASE` constants).
6. **License**: the original code is **GPL-3.0** (Robert Carver, 2022) and pysystemtrade is GPL-3.0.
   AFTS3 and the book's code must stay GPL-3.0-compatible, keep the copyright notice, and state that the
   code has been modified.
7. **Correctness over cleverness, and fix real bugs**: refactored results must match the original scripts
   on the same data, except where a bug is fixed. Fix a bug only when the intended behaviour is
   understood (from the book's description, the code's comments and the surrounding logic); when intent
   is unclear, keep the original behaviour and record it in the bug log as *open* rather than guess.
   Every fix is recorded in the bug log (§8) and covered by a test.
8. **Audience**: the book assumes an inexperienced retail trader — define every term on first use, prefer
   intuition before formulas, keep each notebook to roughly one sitting (30–60 minutes).
9. **No financial advice**: the book and app are educational; they must not present results as
   recommendations, and should emphasise paper trading before risking real money.
10. **Keep it lean**: no speculative layers (brokers, production processes, order management) in v3.0
    beyond clearly marked interfaces; build them when a later version needs them.
11. **IB-ready metadata**: the instrument catalogue should have room for Interactive Brokers identifiers
    (symbol, exchange, currency, multiplier as IB reports it), following pysystemtrade's conventions where
    practical, so the later production phase does not need a data-model rewrite. Filling these in is
    optional in v3.0.

## 6. Success criteria

- `uv sync && uv run pytest` passes on a clean checkout of `develop`; every strategy in the original
  code is reproducible through the package, and regression tests match the original outputs (within
  float tolerance) except where a bug-log entry explains the deviation.
- `docs/bug-log.md` lists every bug found, with its status, and every *fixed* entry links to a test.
- `docs/chapter-map.md` covers every function and class in the original code (enforced by a test), and
  every chapter has a runnable recipe.
- No CSV files remain; all data loads from Parquet through one data-access interface.
- Runs warning-free on pandas 3.x (no `FutureWarning`/`DeprecationWarning` from our code).
- Any book chapter's strategy can be run from a config file in one command, with no copy-pasted pipeline.
- Every notebook executes top to bottom in CI; each has exercises with checks and a separate solution.
- After working through the book I can explain, and implement from scratch, risk-targeted position
  sizing, a trend + carry forecast, costs and buffering, and why small accounts need dynamic optimisation.

## 7. Out of scope for v3.0

- DuckDB, polars, Delta Lake, daft, MinIO.
- Live/paper trading, broker connectivity, scheduling, production monitoring.
- Running pysystemtrade inside the AFTS3 environment.
- New strategies beyond those in the current code (ideas can go into later intents).
- Re-deriving parameters (forecast scalars, FDM tables, cost figures) — keep the book's values, but make
  them configuration rather than magic numbers.

## 8. Bugs in the original code and the bug log

The original code may contain bugs. Policy (see constraint 7): fix a bug when its intended behaviour is
understood, and record **every** finding — fixed or not — in `afts3/docs/bug-log.md` so I can refer to
it while studying. Proposed entry format:

| Field | Content |
|---|---|
| ID | `BUG-001`, `BUG-002`, … (referenced from code comments, tests and the chapter map) |
| Location | original file and line, e.g. `chapter10.py:166`, and the AFTS chapter |
| Symptom | what goes wrong (error, wrong number, look-ahead, silent misbehaviour) |
| Intended behaviour | what the code is trying to do, and the evidence (book text, comment, logic) |
| Root cause | why it happens |
| Resolution | *fixed* / *kept as-is (teaching example)* / *open — intent unclear* / *pandas-3 migration* |
| Fix location | new module/function, and the test that proves the fix |
| Effect on results | how outputs differ from the original (e.g. Sharpe before/after), or "none" |

Pure pandas-3 migrations (e.g. `series[-1]` → `.iloc[-1]`) are not bugs in the original; record them
once as a group rather than one entry per line. Book notebooks link to relevant entries where a bug is
instructive (e.g. look-ahead bias).

Candidates already observed (to confirm and log as the first entries):

- `chapter12.py` calls `calculate_position_series_given_variable_risk_for_dict(..., current_prices=...)`,
  but the function (in `chapter4.py`) has no `current_prices` parameter → `TypeError` as written.
- `ewm(span)` / `ewm(30)` pass the value positionally, which pandas treats as `com`, not `span`
  (`chapter10.py:166`, `chapter15.py:221`, `chapter16.py:150` — the comment in ch16 says "span=30").
  Intended behaviour is a span, so fix and log (check the other positional `ewm(...)` calls too).
- `chapter15.py` seasonal adjustment is explicitly forward-looking (comment in code) — keep as a teaching
  example of look-ahead bias, and offer a non-look-ahead variant.
- `chapter30.py` builds `multipliers` with a key `edollar3` alongside `vix1`/`vix2`; looks like a typo
  for `vix3` (to verify).
- Positional indexing like `series[-1]` on date-indexed Series is used widely (e.g. `chapter4.py`
  `__main__`) and is not valid in pandas 3 — must become `.iloc[-1]`.
- `matplotlib.use("TkAgg")` at import time in every chapter breaks headless runs and notebooks.

## 9. Ideas worth considering (for the spec)

- **Domain layout instead of a pysystemtrade clone.** Borrow pysystemtrade's ideas (separate domain
  objects, data abstraction, staged pipeline with caching) but not its `sys*` naming or full
  production surface. A possible shape: `afts3/{data, instruments, risk, forecasts, portfolio, costs,
  execution, backtest, analytics, config, cli}` plus `book/` and `examples/configs/`.
- **Functional core, thin shell.** Keep calculations as pure, typed functions on pandas objects (easy to
  test and to teach in notebooks); keep I/O, config and CLI at the edges.
- **Forecast rule registry.** Rules (`ewmac`, `carry`, `breakout`, `value`, `accel`, `skew`, ...) register
  by name with their parameters, so configs replace the `if rule["function"] == ...` chains.
- **One instrument catalogue.** Multipliers, currency, tick size, cost per contract, rolls per year and
  asset class in one Parquet/YAML table instead of dicts repeated in every script.
- **Golden-master first.** Before refactoring, run every original script on `main` and store key outputs
  (positions, returns, stats) as Parquet fixtures; refactor against them.
- **Data repository protocol** (`get_adjusted_prices`, `get_current_prices`, `get_carry`, `get_fx`,
  `get_hourly_prices`, `get_instrument_config`) with a Parquet implementation now and a DuckDB
  implementation later — same tests run against both.
- **pysystemtrade compatibility path.** pysystemtrade pins `pandas==2.1.3`, which conflicts with pandas 3,
  so integrate via (a) mirrored data formats/instrument codes so data can be exchanged, (b) a separate
  environment or service boundary, or (c) porting selected modules (its IB layer in `sysbrokers/IB` is
  the most relevant). Decide in a later intent.
- **Book tooling.** Consider `nbmake`/`nbval` for CI execution, `jupytext` to keep notebooks diff-friendly
  in git, and a shared `book/_helpers.py` for plotting so notebooks stay focused on concepts.
- **Retail-trader realism.** Use realistic retail capital levels in the book (e.g. $50k–$250k), show
  micro contracts and minimum-capital limits early, and make costs visible in every backtest.
- **Glossary and concept map** generated from the notebooks, linking each term to the module that
  implements it.

## 10. Decisions (owner answers to rev 1 open questions)

| # | Question | Decision |
|---|---|---|
| 1 | Where does the intent live? | `afts3/docs/intent/` (this file). |
| 2 | Book-faithful numbers or bug fixes? | **Fix bugs** whose intended behaviour is understood; log every finding in `docs/bug-log.md` (§8). |
| 3 | Language and depth of the book | English, explained clearly; mathematical derivations are welcome, always with a plain-English explanation. |
| 4 | Where does the book live? | Inside the `afts3` repository (`afts3/book/`). |
| 5 | What happens to `afts2`? | Nothing — it is left unchanged; AFTS3 is fully independent of it. |
| 6 | Production broker | Interactive Brokers (later phase); v3.0 metadata leaves room for IB identifiers (constraint 11). |
| 7 | Instrument universe | The 16 instruments (plus the existing price/carry/hourly series) are enough for v3.0; more instruments in a future version. |

## 11. Open questions

1. Keeping a read-only copy of the original code in `legacy/afts_original/` on `develop` (§2.4, item 1)
   duplicates what branch `main` already holds, but makes side-by-side reading and golden-master
   generation easy. Proposed: keep it. Confirm or reject in the spec review.
