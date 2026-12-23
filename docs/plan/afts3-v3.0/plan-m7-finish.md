# AFTS3 M7 — Finish Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** close AFTS3 v3.0: every success criterion of the intent (I§6) and the spec's definition of done (§11.3) met and evidenced — traceability guards, a CI workflow, reporting polish, an up-to-date README and `docs/architecture.md`, book Part IX (09.1–09.3), glossary and index, and the deferred minor items of the handover.

**Architecture:** no new trading code and no change of results. Guards are tests (`tests/traceability/`); the CI workflow runs the same `uv run` commands as `AGENTS.md`; reporting changes stay inside `afts3.reporting`, `afts3.cli` and `chapters.recipe_ids`; Part IX notebooks use only the public API (`afts3.cli.main`, `load_config`, `run_backtest`, `run_recipe`, `afts3.reporting`).

**Tech Stack:** unchanged (Python ≥ 3.12, pandas ≥ 3.1, numpy, scipy, pydantic ≥ 2, pyarrow, matplotlib; jupytext + nbmake; GitHub Actions YAML for CI).

**Spec:** [`docs/spec/spec-afts3.md`](../../spec/spec-afts3.md) (§3.2 `docs/architecture.md`, §10 the book and Part IX, §11.3 definition of done, §12 tooling, FR-16, FR-17); intent I§6 success criteria; roadmap [`plan-afts3.md`](plan-afts3.md) row M7; handover [`HANDOVER.md`](../../handover/HANDOVER.md) §5, §7, §9.

Date: 2026-11-27. Status: **executed 2026-11-27 (approved by the owner, "Approve, execute"; Haiku local commits on `develop` authorised for M7; owner decisions 1 amend the spec, 2 hide the expected value, 3 amend the spec, 4 write the workflow). The reviews added to the plan as written: the bug-log guard now parses the Fix location of every `fixed` entry and checks that it names an existing test function, and the CI guard checks each documented command against a step's own `run` line (deleting the test job turns it red); the report went through polish rounds (odd cells such as NaT, None and pd.NA, the sample line, the Other results and Outputs sections); the README and architecture guards read the recipe table and the package map instead of finding a prose mention; `check_close` hides the expected value, arrays included (no largest-difference hint); the final Opus whole-branch review found that a clean clone and CI have no local `main` (`test_legacy_copy_matches_main` and `test_worktree_removed_on_failure` failed), fixed by `resolve_originals_ref` (`refs/heads/main`, else `refs/remotes/origin/main`) in `tools/make_golden.py`; and the book exercises of Part IX were reworked so that a naive answer (a printed table, a constant, a guess) fails the check. The close-out, the I§6 audit and the handover are in `docs/handover/HANDOVER.md`.**

## What exists (measured 2026-11-27 on `develop` at `1376a52`)

- Tests: 741 passed (`uv run pytest -q`, about 45 s); regression 55/55; book 87 items (43 notebooks, 43 solutions, the template) in 5:26. Linters clean.
- **All 36 recipe ids run through the CLI** (`uv run afts3 chapter <id> --out …`, exit 0): about 1.9 s each, 25 and 25-costs-buffering 4.7 s, tactic4 4.0 s, correlation 3.8 s. 32 write `report.md` + `equity.png` + `drawdown.png` + `returns.parquet`; 15, 4-handcrafting, 4-selection and correlation (no returns) write output tables.
- **Report defects seen in those runs:** datetime cells print `2022-08-26 00:00:00`; a Series output takes its `name` as column header (recipe 15's `average_seasonal` shows a column `2022`); the `extra` stats group (15, 4-selection, tactic4) is a sparse extra row of the statistics table (tactic4: two columns empty for three rows); a result with returns hides its other outputs (tactic4's position weights and portfolio risk); the report does not state the sample period or, for `afts3 backtest`, the config it ran; `afts3 chapters` truncates "Dynamic optimisation with costs and b..." (title width 40) and lists `25-costs-buffering` and `30-spread` after `30` instead of after `25` and `30`. Deferred (handover §9, M2): table cells raise on bool/Timestamp values in some paths.
- `README.md` is stale: its recipe list stops at chapter 11 ("all 14 recipes"), its rule example uses `needs_carry=True` (removed in M3; now `needs=("carry",)`) and says a rule returns "a capped forecast" (contract: capped only where the original caps; `scalar` parameter).
- Missing: `docs/architecture.md` (spec §3.2), `.github/workflows/ci.yml` (spec §11.3), book Part IX, `nbstripout` (spec §12 lists it; not in `pyproject.toml`), a `notebook` pytest marker (spec §10.1/§11.1/§12 say `uv run pytest -m notebook`; the book has always run with `uv run pytest --nbmake book book/solutions`, the M0 acceptance command).
- **I§6 audit:**

  | Criterion | Evidence now | Gap → task |
  |---|---|---|
  | `uv sync && uv run pytest` green on a clean checkout; recipes reproduce the originals except logged deviations | green in this checkout; 55 regression tests | clean-clone run not done → Task 8 |
  | Bug log lists every bug; every *fixed* entry links to a test | `test_bug_log_entries_have_valid_status`, summary/entries match | **not enforced; 6 `fixed` entries name no test function** (BUG-004, 005, 009, 013, 014, 020) → Task 1 |
  | Chapter map covers every original function (test); every chapter has a runnable recipe | `test_ported_sections_cover_all_symbols`, `test_ported_files_have_recipes`, 36/36 | none |
  | No CSV; all data from Parquet via one interface | 0 tracked `.csv` outside `tests/fixtures/csv/` | **no guard test** → Task 1 |
  | Warning-free on pandas 3 | `filterwarnings = error::FutureWarning:afts3, error::DeprecationWarning:afts3` | none |
  | Any chapter's strategy runs from a config in one command | every recipe: `afts3 chapter <id>`; 28 YAML configs: `afts3 backtest`. Runners without their own config: 1–3 (single-contract demos before configs exist), 15 (the original runs no backtest), 16 (two configs + allocation), 26–27 (spec FR-13), correlation, 4-handcrafting, 4-selection (portfolio tools) | documented in 09.1 and README → Tasks 4–5 |
  | Every notebook executes in CI; exercises with checks; separate solutions | executes locally; hygiene test | **no CI workflow; Part IX missing** → Tasks 1, 5, 6 |
  | Learning outcome (explain and implement sizing, trend + carry, costs and buffering, dynamic optimisation) | Parts I–VIII | book wrap-up maps each outcome to its notebooks → Task 6 |

## Global Constraints

- Branch `develop`; never commit to `main`. Commit trailer exactly `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never amend, squash, rebase, stash or force.
- Runtime deps unchanged (NFR-01); no new dev dependency unless the owner chooses `nbstripout` (Owner decisions, 1). black/isort/ruff at 88 columns on `src tests tools`; `uv run pytest -q` and `uv run pytest -m regression -q` green after every task; unit + regression under 3 minutes (NFR-06).
- **No change of results:** no golden fixture is added or regenerated; regression stays 55/55 with unchanged tolerances and skips; any change to a recipe's outputs or stats is reported BLOCKED.
- Every new public function has type hints and an `AFTS: new` docstring line; modules derived from original code keep the GPL notice (none are created in M7).
- Layering (`tests/traceability/test_layers.py`) unchanged: nothing in the core imports `reporting` or `cli`.
- Book: new notebooks `book/09_1_running_afts3.py`, `book/09_2_trusting_a_backtest.py`, `book/09_3_paper_trading_and_operations.py` (+ `.ipynb`, + `book/solutions/…_solution`), spec §10.2 template, each executes in < 60 s; every number in prose is computed; no advice; claims about Interactive Brokers and pysystemtrade stay general (what kind of thing they provide) and tell the reader to check their current documentation — no prices, product names, API calls or URLs other than `https://github.com/robcarver17/pysystemtrade`.
- `docs/bug-log.md` has one owner at a time (Task 1, then Task 3).
- Owner decisions of handover §7 not settled at approval stay as they are and are listed as open in the closing handover.

## Owner decisions (settled at approval, 2026-11-27)

1. **`nbstripout`:** owner chose **amend the spec** (§10.1, §12): outputs are kept out by `test_notebooks_have_no_outputs` and `jupytext --sync`, which never writes outputs; no git filter in `.git/config`. Alternative: add it to the dev group and document `uv run nbstripout --install`.
2. **`check_close` reveals the expected value on failure:** owner chose **hide it**: a failing check prints what was entered and, for numbers, whether it is too high or too low, never the expected value; Task 7 changes `book/_checks.py` and the hygiene test (and any notebook text that promises the expected value, e.g. `book/README.md`).
3. **`notebook` marker:** **amend the spec** to the command in use (`uv run pytest --nbmake book book/solutions`), which CI runs.
4. **CI:** write `.github/workflows/ci.yml` now (spec §11.3); it cannot run until a GitHub remote exists, so Task 1 pins it with a test and the same commands run locally.

## Review Focus

- **A traceability guard that passes vacuously** (a regex that matches nothing, a test-name lookup that always succeeds): each new guard has a companion test that feeds it a bad input and expects the failure — Task 1 `test_fixed_entry_check_detects_missing_test`, `test_csv_guard_detects_a_csv`; Task 4 `test_readme_check_detects_missing_recipe`.
- **Report values of unusual types** (bool, `Timestamp` with and without time of day, `NaT`, `None`, strings with `|`, integers, an all-NaN return series, an empty DataFrame output): a readable cell, never an exception — Task 2 `test_format_cell` (parametrised), `test_report_all_nan_returns`, `test_report_empty_output`.
- **Hourly results** (recipes 26–27): timestamps keep their time of day (`2022-11-03 20:00`); daily ones print `YYYY-MM-DD` — Task 2 `test_format_cell[hourly]`, `test_report_sample_period_hourly`.
- **Re-running into an existing `--out` folder:** files are overwritten, no stale chart from an earlier run with returns survives a run without — Task 2 `test_rerun_overwrites_report`.
- **The CI workflow drifting from the documented commands** (a renamed command in `AGENTS.md` not mirrored in CI): Task 1 `test_ci_runs_the_documented_commands` reads both files.

---

### Task 1: Traceability guards, CI workflow, tooling spec

**Files:**
- Modify: `tests/traceability/test_chapter_map.py` (bug-log guards next to the existing ones), `docs/bug-log.md` (Fix location of BUG-004, 005, 009, 013, 014, 020), `docs/spec/spec-afts3.md` (§10.1, §11.1, §11.3, §12 per Owner decisions 1, 3), `AGENTS.md` (one line: CI file)
- Create: `tests/traceability/test_repository_hygiene.py`, `.github/workflows/ci.yml`; a unit test for any of the six bugs that has none (check first: BUG-009 recipe 3's final vol, BUG-014 `cluster_in_two` with `pdist`)

**Interfaces:**
- `fixed_entry_tests(bug_log_text: str) -> dict[str, set[str]]` (in the test module): for each entry whose `**Resolution:**` is `fixed`, the test-function names in backticks in its `**Fix location:**` field — `` `test_x` ``, `` `test_x[28]` `` or `` `tests/…/f.py::test_x` ``; a file name `` `test_x.py` `` is not a test name.
- Workflow jobs `lint` (`uv run ruff check src tests tools`, `uv run black --check src tests tools`, `uv run isort --check-only src tests tools`), `test` (`uv run pytest -q`), `book` (`uv run pytest --nbmake book book/solutions`); `ubuntu-latest`, Python 3.12, `astral-sh/setup-uv` with a pinned major version, `uv sync --locked`; triggers `push` and `pull_request` on `develop`.

- [ ] **Step 1: Failing tests** — `test_fixed_bug_entries_name_existing_tests` (every `fixed` entry names ≥ 1 test function and each is a `def test_…` in `tests/**/*.py`); `test_fixed_entry_check_detects_missing_test` (synthetic log: an entry without a test and one naming `test_nowhere` are both reported; a file name alone does not count); `test_no_csv_outside_fixtures` (`git ls-files '*.csv'` ⊆ `tests/fixtures/csv/`) and `test_csv_guard_detects_a_csv` (the helper on a list containing `data/x.csv`); `test_ci_runs_the_documented_commands` (parse `ci.yml` with PyYAML; every lint, test and book command of `AGENTS.md`'s Commands block appears in some step's `run`).
- [ ] **Step 2: Run** `uv run pytest tests/traceability -q` → the bug-log test FAILS naming the six entries; the CI test FAILS (no file).
- [ ] **Step 3: Implement** — fill the six Fix locations with the tests that prove each fix (the regression `test_recipe_matches_fixed_original[...]` ids exist for BUG-004/005/020; `test_ties_pick_first_in_catalogue_order` for BUG-013; write a unit test where none exists, with mutation evidence); write `ci.yml`; amend the spec.
- [ ] **Step 4: Run** `uv run pytest -q`, `uv run pytest -m regression -q`, linters → PASS. Run the three CI job commands locally as listed. **Step 5: Commit** `test(traceability): fixed bug entries must name tests; CSV guard; CI workflow`.

### Task 2: Reporting and CLI polish

**Files:**
- Modify: `src/afts3/reporting/report.py`, `src/afts3/reporting/__init__.py`, `src/afts3/cli.py`, `src/afts3/chapters.py` (`recipe_ids` only), `tests/unit/test_report.py`, `tests/unit/test_cli.py`, `tests/unit/test_chapters.py`, `tests/integration/test_cli_smoke.py`

**Interfaces:**
- `format_cell(value: object) -> str` — `None`/NaN/`NaT` → `""`; bool → `True`/`False`; int → `str`; float → `f"{v:.4g}"`; `Timestamp` at midnight → `YYYY-MM-DD`, else `YYYY-MM-DD HH:MM`; str with `|` escaped. Used for every cell and index label of both tables.
- `write_report(result, out_dir, title, info=None, config_text: str | None = None) -> Path` — new sections, in order: info list; **Sample** (first and last date and number of finite values of the main return series, when there are returns); **Statistics** (the stats table without the `extra` group); **Other results** (the `extra` group as a two-column table, when present); **Plots**; **Outputs** (every non-return output as a table, also when there are returns: tactic4's weights and risk appear); **Config** (`config_text` in a ```` ```yaml ```` block, when given). Series tables use the column header `value`. Re-running deletes `equity.png`, `drawdown.png` and `returns.parquet` left by an earlier run when the new result has no returns.
- `afts3 backtest` passes the config file's text; `afts3 chapter <id>` passes the recipe's config text when `recipe.config` is set.
- `afts3.reporting` exports `write_report`, `stats_table`, `returns_frame`, `format_cell`, `plot_equity`, `plot_drawdown` (`__all__`).
- `recipe_ids()` order: by leading integer, then suffix, named recipes without a leading integer last (`…, 4, 4-handcrafting, 4-selection, 5, …, 25, 25-costs-buffering, 26, …, 30, 30-spread, correlation, tactic4`). `MAX_TITLE_WIDTH = 48`.

- [ ] **Step 1: Failing tests** — `test_format_cell` (parametrised: None, NaN, NaT, True, 3, 0.123456 → `0.1235`, `Timestamp("2022-08-26")` → `2022-08-26`, hourly `Timestamp("2022-11-03 20:00")` → `2022-11-03 20:00`, `"a|b"` → `a\|b`); `test_report_sample_period` and `test_report_sample_period_hourly`; `test_extra_stats_in_other_results`; `test_outputs_shown_with_returns`; `test_series_header_is_value`; `test_report_all_nan_returns` (no exception; sample says 0 finite values); `test_report_empty_output`; `test_rerun_overwrites_report`; `test_backtest_report_embeds_config` (smoke); `test_recipe_ids_natural_order`; `test_chapters_titles_not_truncated` (every current title ≤ 48 is printed whole).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** The CLI's broad `KeyError` catch stays (unknown instruments raise `KeyError` from the catalogue); record that in the handover.
- [ ] **Step 4: Run** `uv run pytest -q`, regression, linters → PASS; run `uv run afts3 chapter 15`, `26`, `tactic4` and `uv run afts3 backtest examples/configs/ch11_trend_and_carry.yaml` into a scratch folder and paste the first 30 lines of each report in the report-back. Run the whole book (public API touched: `recipe_ids` order). **Step 5: Commit** `feat(reporting): readable cells, sample period, other results and outputs, config in reports; natural recipe order`.

### Task 3: Deferred minor code items (handover §9)

**Files:**
- Modify: `tests/unit/test_event_mean_reversion.py`, `tests/unit/test_event_simulator.py`, `src/afts3/backtest/event/mean_reversion.py` (comment only), `tests/regression/test_recipes_ch26_27.py`, `tools/make_golden.py`, `tests/unit/test_make_golden.py`, `docs/bug-log.md` (BUG-028 US2 Sharpe)

- [ ] **Step 1:** `test_bug_028_overlays_midnight_bar_sees_values_from_two_days_before` — with `overlays=True`, the order function on the first bar of a day sees the daily values of the previous day (mirror of the existing non-overlay test). Mutation evidence: remove `known_next_day` in the overlay path → the test fails.
- [ ] **Step 2:** comment on the redundant `trend == 0` / MARKET clause in `mr_orders_with_overlays` (why it cannot change the result); no behaviour change.
- [ ] **Step 3:** re-measure BUG-028's US2 Sharpe (the entry says -1.44, the M5 triage measured -1.43) with a scratch script; write the measured value and how it was measured.
- [ ] **Step 4:** the `abs().max() < 1.0` bound at `tests/regression/test_recipes_ch26_27.py:128` gets a comment with its reason (a single trade cannot lose 100% of capital at these sizes: print the measured maximum) or a tighter bound derived from the data.
- [ ] **Step 5:** rename `test_bad_index_raises_even_with_fewer_than_two_bars` to what it tests (two bars).
- [ ] **Step 6:** `make_golden` fails with a clear message when no local `main` branch exists (`git rev-parse --verify main`), tested with a fake `_git`.
- [ ] **Step 7: Run** `uv run pytest -q`, regression, linters → PASS. **Step 8: Commit** `test: deferred M5 minor items; make_golden checks for main`.

### Task 4: README and architecture

**Files:**
- Modify: `README.md`, `AGENTS.md` (link to `docs/architecture.md`)
- Create: `docs/architecture.md`, `tests/traceability/test_docs.py`

**Interfaces:** `test_docs.py`: `test_readme_lists_every_recipe` (each id of `recipe_ids()` appears in backticks in `README.md`), `test_readme_check_detects_missing_recipe`, `test_architecture_names_every_package` (every subpackage of `src/afts3/` and the top-level modules `chapters`, `cli`, `timeseries`, `instruments`, `constants` appear in `docs/architecture.md`), `test_readme_rule_example_registers` (the README's rule example, extracted from its first ```` ```python ```` block under "Adding a forecast rule", executes and registers its rule name; the test restores the registry's previous contents afterwards).

- [ ] **Step 1: Failing tests.** **Step 2: Run** → FAIL.
- [ ] **Step 3: README** — what AFTS3 is; quick start; CLI with the full recipe table (id, title, AFTS chapter, config or runner; generated once from `RECIPES`, not by hand); configs and `with_updates`; reports (what `--out` contains); adding a rule per the M3 contract (`needs=`, scaled forecast, cap only where the original caps, `scalar` parameter) as a runnable example; tests and golden masters without hard-coded counts; CI; the book; documentation links (architecture, bug log, chapter map, handover); limitations (runs from the source checkout: `CONFIG_DIR` and the data root resolve there; not financial advice); licence and data provenance (keep private, C1).
- [ ] **Step 4: `docs/architecture.md`** (short, spec §3.2) — the layer diagram of spec §3.3 (plain text, readable without a renderer); the package map; the daily pipeline stages (`prepare_inputs` → `build_universe` → `compute_forecasts` → `compute_positions` → `manage_positions` → `compute_returns`); the rule-registry, optimisation, event-simulator and synthetic-instrument contracts condensed from handover §4; data layout and the repository interface; test layers and golden masters; where to add a rule, a recipe, a config.
- [ ] **Step 5: Run** `uv run pytest -q`, linters → PASS. **Step 6: Commit** `docs: README for v3.0 and docs/architecture.md, with doc guards`.

### Tasks 5–6: Book Part IX

Per spec §10.2 and the book rules; style model `book/08_3_calendar_spreads_vix.py` and its solution. Each task updates `book/README.md` (Part IX header and rows), `book/glossary.md` and the previous notebook's "Next" pointer. Verify `uv run pytest --nbmake book/09_*.ipynb book/solutions/09_*.ipynb` and `uv run pytest tests/unit/test_book_hygiene.py -q`. Commit `docs(book): add notebook(s) <…>`.

| Task | Notebooks | Must cover (and exercise) |
|---|---|---|
| 5 | 09.1 Running AFTS3 as an application (`09_1_running_afts3`); 09.2 Overfitting, look-ahead and how to trust a backtest (`09_2_trusting_a_backtest`) | 09.1: the three commands (`afts3 chapters`, `chapter <id> --out`, `backtest <config> --out`) run in-notebook through `afts3.cli.main([...])` into a temporary folder, and what the report holds (Task 2's sections); anatomy of a `StrategyConfig` (read `ch11_trend_and_carry.yaml`), `load_config`, `with_updates`, a validation error shown and explained; which recipes are configs and which are runners (computed from `RECIPES`) and why; a report from Python (`write_report`); exercises: write a config that halves the risk target and predict the realised std ratio (check the measured ratio is near 0.5), read a statistic from `returns.parquet`, list the runner recipes. 09.2: an inventory of look-ahead met in the book, each shown with code — BUG-007 (`seasonal_carry` `lookahead=True` against `False`), spec C2 / cost deflation by the final vol, NOTE-015 (optimiser cost penalty), BUG-020 (same-day weight), BUG-028 (daily values known the next day); the standard error of a Sharpe ratio (formula explained; computed for recipes 11 and 28); multiple testing: the Part V wrap-up's thirteen rules, and a seeded simulation of N zero-edge strategies counting how many look good by chance; an in-sample choice judged out of sample (choose the best EWMAC speed on the first half of one instrument's history, report it on the second half; labelled an experiment); exercises: compute a Sharpe standard error, find a planted one-day look-ahead by shifting, count lucky strategies in the simulation |
| 6 | 09.3 Paper trading and operations; what Interactive Brokers and pysystemtrade add (`09_3_paper_trading_and_operations`), with the whole-book wrap-up; finish `book/glossary.md` (state its sort convention for hyphenated terms) and `book/README.md` (drop "_Rows are added here as notebooks are written._") | from backtest to orders: tomorrow's trades from the last buffered positions (`ffill().fillna(0)` before `diff`), rounding to whole contracts, minimum capital (01.5); operational checks computed on the repository: stale data (last date per instrument, how many days before the latest), price spikes in vol units, rolls (changes of contract date) — the data ends 2022-09-30 for daily SP500 and US10 (NOTE-024), say so; paper trading as the step before risking money; what a broker connection (IB) and a production system (pysystemtrade: data pipelines, order handling, process control, reporting) add, in general terms, and the intent's future versions (DuckDB, polars, IB); wrap-up: the four learning outcomes of I§6, each mapped to the notebooks that teach it, with one recap cell per outcome that computes something with `afts3`; exercises: write a stale-data check, compute tomorrow's trades, compute the capital a portfolio needs |

### Task 7: Book polish (handover §9)

**Files:** `book/05_1_adjusted_trend.py`, `book/05_2_volatility_regimes.py`, `book/05_9_value.py`, `book/06_1…06_4` (read-through), their solutions and `.ipynb` pairs; `book/_checks.py`, `tests/unit/test_book_hygiene.py`, `book/README.md` (Owner decision 2).

- [ ] **Step 1:** 05.1 uses `get_fdm(5, "trend")` instead of the typed 1.19 and explains, with a computed comparison, why an in-sample FDM estimate runs high. **Step 2:** 05.9 Exercise 2's answer no longer visible in a printed table before the exercise. **Step 3:** 05.2's `intent_corr` check message says what to compare. **Step 4:** "Paper trade first" phrased consistently where it appears (`grep -rn "aper trad" book`). **Step 5:** read-through of 06.1–06.4 for length and lines over 100 characters; fix what is found. **Step 6:** `check_close` (and `check_true` if it reveals anything) per Owner decision 2: test first (`test_check_close_hides_expected`: a wrong answer prints the entered value and "too high"/"too low", the expected value does not appear in the output); grep every notebook for prose that tells the learner the message shows the expected value.
- [ ] **Step 7: Run** `uv run pytest --nbmake book book/solutions` and the hygiene test → PASS. **Step 8: Commit** `docs(book): polish items from the M3-M6 reviews`.

### Task 8: Close v3.0

**Files:** `docs/plan/afts3-v3.0/plan-afts3.md` (M7 complete, status), this plan's status line, `docs/handover/HANDOVER.md` (v3.0 state, M7 rulings, the I§6 audit with evidence, open owner decisions, what a v3.1 would start with), `docs/handover/sdd-rules/` lessons (renamed from `m6-sdd-rules/`), any parked findings.

- [ ] **Step 1:** parked fixes, each with a test. The handover §9 items not handled in Tasks 2, 3 and 7 (the "Code (when touched)", "Tests that could be stronger" and M2 lists: untouched code) stay listed as deferred for v3.1. **Step 2:** clean-checkout check: `git clone` the repository into the scratchpad, `uv sync && uv run pytest -q && uv run pytest --nbmake book book/solutions` there; record the result. **Step 3:** the I§6 audit table with the command and result for each criterion. **Step 4: Run** the three CI job commands → green. **Step 5: Commit** `docs: close M7 and v3.0`.

## Execution notes (controller)

- Sonnet implementers (code and notebooks), Haiku committers with explicit file lists, once the owner authorises local commits for M7. Reviewers: **Sonnet** for Tasks 1–4 (mutation evidence required for each new guard: break the input, show the test fail), the book tasks and Task 7 (executing the notebooks in scratch copies); **Haiku** for scoped re-reviews; **Opus** for the whole-branch review before Task 8.
- Order: 1 → 2 → 3 → 4 → 5 → 6 → 7 → final review → 8. Implementers run one at a time; a review may run beside the next implementer when their files are disjoint (Task 1's review beside Task 2; Task 5's review beside Task 6's writer, with README, glossary and "Next" edits left as "Pending shared edits").
- Workspace and rules: copy `docs/handover/sdd-rules/` (then `m6-sdd-rules/`) into the plan's git-ignored workspace; `context.md` = this plan from "What exists" to the end of "Review Focus"; replace `book-rules.md`'s "Milestone additions" with Part IX's APIs (`afts3.cli.main`, `afts3.reporting`, `load_config`, `with_updates`, `run_recipe`) and the bug-log IDs above.
