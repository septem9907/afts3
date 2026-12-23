# AFTS3 M4 — Dynamic Optimisation and Tactic 4 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** port `chapter25.py`, `chapter25_with_costs_and_buffering.py`, `chapter25objects_and_functions.py` and `tactic4.py` into `afts3`: an integer-contract portfolio optimiser plugged into the staged engine, portfolio-risk estimates, recipes `25`, `25-costs-buffering` and `tactic4` with golden-master regression tests, and book notebooks 06.1–06.4.

**Architecture:** a pure module `afts3.trading.optimisation` holds one greedy algorithm (cost penalty and tracking-error buffer are parameters, 0 = the plain chapter 25 version) and a day-by-day path function that receives plain series, DataFrames and a covariance lookup. `afts3.backtest.engine.manage_positions` wires it (it may import `portfolio.correlation`; `trading` may not). `afts3.portfolio.risk` turns held positions plus the same covariances into expected portfolio risk for tactic 4.

**Tech Stack:** unchanged (Python ≥ 3.12, pandas ≥ 3.1, numpy, scipy, pydantic ≥ 2, pyarrow, matplotlib; jupytext + nbmake for the book).

**Spec:** [`docs/spec/spec-afts3.md`](../../spec/spec-afts3.md) (FR-11, FR-15, §3.2–3.4, §6, §8, §9, §10.2–10.3 Part VI, §13 C2, C3, C8); intent [`docs/intent/intent-afts3.md`](../../intent/intent-afts3.md); roadmap [`plan-afts3.md`](plan-afts3.md); handover [`HANDOVER.md`](../../handover/HANDOVER.md) §5.

Date: 2026-11-24. Status: **approved by the owner (2026-11-24) and executed — M4 complete (2026-11-25)**; see the git log `0b25565..` and `docs/handover/HANDOVER.md`. Reviews added to the plan: BUG-025 (interior NaN price, FX or optimal position read as "no data"), BUG-026 (one NaN pair correlation spread through the covariance matrix) and NOTE-019 (the port rounds the original's float dust to whole contracts, so Tasks 3–4 skip `quant_ratio_upper` of aggregate, sp500 and us2 in the golden compare of `25-costs-buffering`, with a dust-free test instead).

## What the originals do (measured 2026-11-24 on the original code, pandas 2, 4 instruments, $50 000)

| Run | Sample | Sharpe | Note |
|---|---|---|---|
| Unrounded positions | 1982–2022 | 0.5205 | as the original compares it |
| Unrounded positions | 2000–2022 | 0.5527 | same sample as the optimiser |
| Naively rounded positions | 1982–2022 / 2000–2022 | 0.5085 / 0.5639 | |
| Dynamic optimisation (`chapter25.py`) | 2000–2022 | 0.5688 | 2 717 contracts traded |
| … with costs and buffering | 2000–2022 | 0.5840 | 1 939 contracts traded |

The original takes 6–7 s per optimisation; results do not depend on `PYTHONHASHSEED` (0 and 1 give identical positions). These are evidence for the bug log, not numbers to type into notebooks.

## Global Constraints

- Branch `develop`; never commit to `main`. Commit trailer exactly `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never amend, squash, rebase, stash or force.
- Runtime deps unchanged (NFR-01). black/isort/ruff at 88 columns on `src tests tools`; `uv run pytest -q` and `uv run pytest -m regression -q` green after every task; full unit + regression run under 3 minutes (NFR-06).
- Every module derived from original code starts with exactly: `Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.`
- Every public function/method has type hints and a docstring line `AFTS: ch25 · original: <file>.<function>` (or `AFTS: new`); tactic 4: `AFTS: tactic4 · original: tactic4 (__main__)`.
- Layering (`tests/traceability/test_layers.py`, unchanged): `trading` imports only `constants`, `analytics`, `risk`, `forecasts`, `instruments`, `timeseries` — never `portfolio`; `portfolio` never imports `trading` or `backtest`; only `backtest.engine`, `chapters`, `cli` and notebooks touch a repository.
- pandas-3 rules (spec §7). Configs: `config.with_updates(...)`. `align_to_index` for sparse alignment, never `reindex(...).ffill()`.
- Golden fixtures come only from `uv run python tools/make_golden.py <ids…>`; never edited by hand; existing fixtures are not regenerated; every new id joins `ALL_RECIPES`. New ids: `25`, `25-costs-buffering`, `tactic4`, `tactic4@BUG-004`.
- **Recipe settings** (verbatim from each `__main__`; costs and multipliers come from the catalogue unless listed):

  | Recipe | Instruments (weights) | Capital | IDM | Rules (equal weights) | FDM | Position management |
  |---|---|---|---|---|---|---|
  | `25` | SP500_micro, EUROSTX, US10, US2 (0.25 each) | 50 000 | 2 | `ewmac` 16, 32, 64 | combined (3 → 1.03) | `dynamic_optimisation` |
  | `25-costs-buffering` | as `25` | 50 000 | 2 | as `25` | combined | `dynamic_optimisation`, `cost_multiplier: 50`, `tracking_error_buffer: 0.01` |
  | `tactic4` | SP500_micro, US10 (0.5 each); US10 `cost_per_contract: 5` | 2 000 000 | 1.5 | `carry` 5, 20, 60, 120; `ewmac` 16, 32, 64 | combined (7 → 1.29) | `buffering` 0.1 |

  All: `risk_target: 0.2`, costs on.
- **Harness workarounds** (record in `meta.workarounds`): BUG-010 FX patch for `25*`; `_apply_ignore_na_workaround` for `25*`. `tactic4` needs none; `tactic4@BUG-004` patches the carry smoothing as `11@BUG-004` does.
- **Bug-log decisions** (log each in `docs/bug-log.md`, summary row and detailed entry, *before* the code that resolves it):

  | ID | Location | Finding | Resolution |
  |---|---|---|---|
  | BUG-004 (extend) | `tactic4.py` through `chapter11` | `ewm(span)` = `com` | fixed (port uses `span=`) |
  | BUG-010 (extend) | `chapter25*.py` | EUROSTX FX | harness workaround cited |
  | BUG-013 (extend) | `chapter25objects_and_functions.py` `which_assets_have_data`, `which_assets_without_data` | asset order from `list(set(...))` | fixed (config order); no effect (seeds 0 and 1 identical) |
  | BUG-023 | `chapter25objects_and_functions.py` `which_assets_have_data` | a missing optimal position is not checked: one NaN makes the whole objective NaN, every comparison False, and **all** instruments go to zero that day | fixed: that instrument counts as without data. No effect on the recipes (NaN optimal positions occur only in warm-up, before a covariance exists) |
  | BUG-024 | `chapter25objects_and_functions.py` `direction_as_np`; `chapter25.find_best_proposed_solution` | direction is the sign of the optimal *weight* and is multiplied by the weight per contract; with a negative price both are negative, so each step moves away from the optimum and the position is always 0 | fixed: direction is the sign of the optimal *position*. No effect (no negative prices in the data) |
  | NOTE-013 | `correlation_estimate.get_row_of_series_before_date` via `get_data_for_relevant_date`; `chapter5.py:117` | the position labelled day *t* uses only data before *t*, and P&L lags positions one more day, so a decision waits one day longer than in every other recipe | kept (conservative, no look-ahead). Undoing the lag: Sharpe 0.5688 → 0.5839 (plain), 0.5840 → 0.5954 (costs and buffering) |
  | NOTE-014 | `chapter25.dynamically_optimise_positions` (`common_index`); `chapter5.calculate_perc_returns_with_costs` | positions live on the union of all calendars, so some trades fall on dates when that instrument has no price (43 of 2 717 contracts plain, 34 of 1 939 with costs); P&L there is NaN, so those trades' costs are never charged (about $86 and $46 over the sample) | kept |
  | NOTE-015 | `chapter25objects_and_functions.calculate_deflated_costs_dict` (NOTE-001) | the cost penalty uses costs deflated by the **final** vol, so in the cost variant the look-ahead reaches trading decisions: ending the data in 2012 changes earlier positions (SP500 on 463, US10 on 124, US2 on 380 of 3 389 days). The plain optimiser is causal (0 changes) | kept (book method); tested and taught |
  | NOTE-016 | `correlation_estimate.genericMatrixEstimate.assets_with_missing_data` | an asset needs two correlations to count as having data, so a one-instrument portfolio would never hold anything | kept; config validation requires two instruments |
  | NOTE-017 | `chapter25.py` `__main__`; `correlation_estimate.DATA_START` | unrounded returns start in 1982, optimised ones in 2000, so their Sharpe ratios are not comparable as printed (table above) | kept; the book compares on the common sample |
  | NOTE-018 | `tactic4.py` imports | imports the covariance functions and never calls them: the script ends after the chapter 11 backtest, so the intended risk calculation is not in the code | completed as `AFTS: new` (`afts3.portfolio.risk`), described as ours, not as the book's method |

## Review Focus

- **An instrument whose optimal position is NaN while its price, FX, cost and covariance exist** (late start, forecast gap): it is held at 0, the others are still optimised — Task 2 `test_nan_optimal_only_affects_its_instrument`.
- **Negative or zero current price** (crude oil, 2020): a negative price still allows the right-signed position; a zero price means "without data" (position 0), never NaN/inf — Task 2 `test_negative_price_keeps_direction`, `test_zero_price_is_without_data`.
- **Rules that need carry**: unrounded positions are NaN on carry-only dates; the optimiser must use the last priced row, not liquidate on the day after — Task 3 `test_optimiser_with_carry_rule_holds_over_carry_only_dates`.
- **Config that cannot work** (one instrument; vol not annualised or not in percentage terms; negative `cost_multiplier`/`tracking_error_buffer`; a missing cost while `cost_multiplier > 0`; all data before 2000): a `ValueError` naming the setting, not an all-zero backtest — Task 3 `test_dynamic_optimisation_config_errors`, `test_no_dates_after_start`.
- **Tiny negative tracking-error variance from rounding** (gap near zero, near-singular covariance): treated as 0 above −1e-12, `ValueError` below — Task 2 `test_tracking_error_rounding_tolerance`.

---

### Task 1: Golden masters and bug-log evidence

**Files:**
- Modify: `tools/golden/harnesses.py`, `tools/make_golden.py`, `docs/bug-log.md`, `tests/unit/test_make_golden.py` (only if it pins the id list)
- Create (generated): `tests/fixtures/golden/25/`, `25-costs-buffering/`, `tactic4/`, `tactic4@BUG-004/`

**Interfaces:**
- Produces: harness outputs — `25` and `25-costs-buffering`: `_Setup.collect(position=unrounded, returns=optimised returns, forecast=combined forecast)` names, plus `optimised_position__<code>`, `perc_return_unrounded__<code>`, `perc_return_unrounded_agg` and stats group `unrounded` (stats of `perc_return_unrounded_agg`). `position__<code>` is the unrounded position; `perc_return__<code>`/`perc_return_agg` are the optimised ones. Codes: `sp500`, `eurostx`, `us10`, `us2`. `tactic4`: the same outputs as harness `11` (`buffered_position__<code>` etc.), codes `sp500`, `us10`.

- [ ] **Step 1: Read** `legacy/afts_original/chapter25.py`, `chapter25objects_and_functions.py`, `chapter25_with_costs_and_buffering.py`, `tactic4.py` and the existing harnesses 11 and 18.
- [ ] **Step 2: Harnesses** — one `_dynamic_recipe(algo)` shared by `25` and `25-costs-buffering` (`FOUR_CODE` settings with capital 50 000, IDM 2; call the original `chapter25.dynamically_optimise_positions`); `harness_tactic4` (share harness 11's body, do not copy it); `tactic4@BUG-004` with the existing `_with_bug_004_fix`. Entries in `HARNESSES`, `WORKAROUNDS`, `ALL_RECIPES`.
- [ ] **Step 3: Run** `uv run python tools/make_golden.py 25 25-costs-buffering tactic4 tactic4@BUG-004` → four fixture folders; `git status` shows no existing fixture changed. Check: stats `aggregate.sharpe_ratio` ≈ 0.5688 (`25`), 0.5840 (`25-costs-buffering`), `unrounded` ≈ 0.5205.
- [ ] **Step 4: Bug log** — every row of the decisions table: BUG-023, BUG-024, NOTE-013…NOTE-018, extensions of BUG-004, BUG-010, BUG-013, and a cross-reference from NOTE-001 to NOTE-015. "Fix location" of entries resolved later names the module/test this plan gives; verify line numbers against the files. Re-measure NOTE-014's dollar figures and NOTE-015's day counts with a scratch script on the original (not committed) and use the measured values.
- [ ] **Step 5: Run** `uv run pytest -q` and linters → PASS. **Step 6: Commit** `test(golden): chapter 25 and tactic 4 golden masters; bug log BUG-023/024, NOTE-013..018`.

### Task 2: The optimiser

**Files:**
- Create: `src/afts3/trading/optimisation.py`, `tests/unit/test_optimisation.py`
- Modify: `src/afts3/timeseries.py` (`values_before`), `src/afts3/risk/sizing.py` (`weight_per_contract`), `src/afts3/portfolio/correlation.py` (use `values_before` in `covariance_matrices` instead of `_value_before`; add `common_index`), `tests/unit/test_timeseries.py`, `tests/unit/test_sizing.py`, `tests/unit/test_correlation.py`

**Interfaces (exact):**
- `afts3.timeseries.values_before(series: pd.Series, dates: pd.DatetimeIndex) -> pd.Series` — value of the last row **strictly before** each date, as stored (a NaN row gives NaN, unlike `align_to_index`); NaN where none; `searchsorted`-based; requires a monotonic index. Original: `correlation_estimate.get_row_of_series_before_date`.
- `afts3.portfolio.correlation.common_index(series: Mapping[str, pd.Series], start: pd.Timestamp = DATA_START) -> pd.DatetimeIndex` — sorted union of the indexes from `start` inclusive. Original: `correlation_estimate.get_common_index`.
- `afts3.risk.sizing.weight_per_contract(price, fx, multiplier: float, capital: float)` with `price`, `fx`: `pd.Series | float`, returns the same kind: `multiplier × price × fx / capital`. Original: `chapter25objects_and_functions.weightPerContract` (and `notionalExposurePerContract`).
- `afts3.trading.optimisation`:
  - `@dataclass(frozen=True, eq=False) class OptimisationInputs: optimal_weights, previous_weights, weight_per_contract, direction, cost_per_weight: np.ndarray; covariance: np.ndarray` — one date, assets with data only, one asset order. `direction` = sign of the optimal position (BUG-024); `cost_per_weight` = base-currency cost per contract / capital / weight per contract.
  - `tracking_error(weights: np.ndarray, other: np.ndarray, covariance: np.ndarray) -> float` — `sqrt(gap' Σ gap)`; variance in [−1e-12, 0) → 0.0, below → `ValueError`.
  - `cost_penalty(weights: np.ndarray, inputs: OptimisationInputs, cost_multiplier: float) -> float` — `cost_multiplier × Σ|(weights − previous) × cost_per_weight|`.
  - `greedy_weights(inputs: OptimisationInputs, cost_multiplier: float = 0.0) -> np.ndarray` — from zero weights, repeatedly add the single one-contract step (`weight_per_contract[i] × direction[i]`) that lowers `tracking_error + cost_penalty` most (strictly; first asset wins ties); stop when none does.
  - `buffer_adjustment_factor(tracking_error: float, buffer: float) -> float` — 0 if `tracking_error <= 0`, else `max((te − buffer) / te, 0)`.
  - `buffered_weights(optimised: np.ndarray, inputs: OptimisationInputs, buffer: float) -> np.ndarray` — tracking error of previous vs *optimised* weights; factor 0 → previous weights; else previous + trades scaled by the factor and rounded to whole contracts (`np.round`).
  - `optimise_positions(optimal, previous, price, fx, multiplier, unit_cost: pd.Series, covariance: pd.DataFrame, capital: float, cost_multiplier: float = 0.0, tracking_error_buffer: float = 0.0) -> pd.Series` — one date, all Series indexed by instrument in config order; `unit_cost` in base currency. An instrument has data when optimal, price (non-zero), fx and unit cost are non-NaN and its covariance diagonal is non-NaN; those without data get 0; if none has data, return `previous` unchanged. Result in whole contracts (`np.round(weights / weight_per_contract)`, removing the original's 1e-14 dust; normalise −0.0 to 0.0).
  - `optimise_position_path(optimal, prices, fx, unit_costs: Mapping[str, pd.Series], multipliers: Mapping[str, float], dates: pd.DatetimeIndex, covariance_before: Callable[[pd.Timestamp], pd.DataFrame], capital: float, cost_multiplier: float = 0.0, tracking_error_buffer: float = 0.0) -> pd.DataFrame` — index `dates`, columns in `optimal` order; inputs read with `values_before` (NOTE-013); starts from zero positions and feeds each day's result to the next.
- With both parameters 0 the result equals the plain chapter 25 algorithm; with 50 / 0.01 it equals the variant.

- [ ] **Step 1: Write failing tests** —
  - `test_values_before_is_strict_and_keeps_nan` (index Mon, Tue, Wed values 1, NaN, 3; dates Mon, Tue, Wed, Thu → NaN, 1, NaN, 3).
  - `test_common_index_union_from_start`; `test_weight_per_contract_hand_value` (4000, fx 1, 5, 50 000 → 0.4).
  - `test_tracking_error_hand_value` (gap [0.1, 0], cov diag(0.04, 0.01) → 0.02); `test_tracking_error_rounding_tolerance` (a covariance giving variance −1e-14 → 0.0; −1e-6 → `ValueError`).
  - `test_greedy_rounds_single_asset` (wpc 0.1, cov 0.04: optimal 0.24 → 0.2; 0.26 → 0.3; −0.24 → −0.2).
  - `test_greedy_uses_correlated_substitute` (A wpc 0.5 optimal 0.2; B wpc 0.05 optimal 0.05; vol 0.2 each, correlation 0.95 → contracts A 0, B 5, whereas rounding gives 0 and 1).
  - `test_greedy_stops_at_single_step_optimum` (seeded random 4-asset problem: no single further one-contract step in an asset's direction improves the result; the search is not guaranteed to beat naive rounding, so do not assert that).
  - `test_cost_penalty_hand_value` (trade 0.1, cost per weight 0.001, multiplier 50 → 0.005); `test_costs_prevent_marginal_trade` (wpc 0.1, vol 0.2, previous 0.2, optimal 0.26, cost per weight 0.001: multiplier 0 → 0.3, multiplier 50 → 0.2).
  - `test_buffer_adjustment_factor` ((0.02, 0.01) → 0.5; (0.01, 0.01) → 0; (0, 0.01) → 0; (0.02, 0) → 1).
  - `test_buffered_weights_hand_value` (cov 0.01, wpc 0.1, previous 0, optimised 0.3, buffer 0.01 → 0.2); `test_small_tracking_error_keeps_previous`; `test_zero_buffer_is_no_buffering`.
  - `test_nan_optimal_only_affects_its_instrument`, `test_negative_price_keeps_direction`, `test_zero_price_is_without_data`, `test_no_data_keeps_previous`, `test_missing_covariance_gives_zero` (Review Focus).
  - `test_path_uses_only_earlier_data` (a jump in `optimal` on date d first changes the position on the next date; changing values on or after d leaves positions up to and including d unchanged); `test_path_positions_are_whole_contracts`; `test_path_feeds_previous_positions` (with a large buffer the first non-zero position is kept).
- [ ] **Step 2: Run** `uv run pytest tests/unit/test_optimisation.py tests/unit/test_timeseries.py tests/unit/test_sizing.py tests/unit/test_correlation.py -q` → FAIL.
- [ ] **Step 3: Implement.** Plain loops over assets (spec C8), numpy arrays inside, labels only at the boundary. Update bug-log "Fix location" lines for BUG-023/024 if names differ.
- [ ] **Step 4: Run** `uv run pytest -q && uv run pytest -m regression -q` → PASS (goldens, including `correlation`, unchanged). **Step 5: Commit** `feat(trading): dynamic optimisation with costs and tracking-error buffering (ch25, fixes BUG-023, BUG-024)`.

### Task 3: Engine and configuration

**Files:**
- Modify: `src/afts3/config/models.py`, `src/afts3/backtest/engine.py`, `tests/unit/test_config.py`, `tests/unit/test_engine.py`, `docs/spec/spec-afts3.md` (§6 example list of `position_management` methods, `round_positions`, §13 C3 status), `AGENTS.md` (one line on position-management methods)

**Interfaces:**
- Consumes: Task 2; `covariance_matrices(...).most_recent_before`, `deflated_cost_per_contract`, `align_to_index`, `_hold_over_unpriced_rows`.
- Produces: `PositionManagement.method: Literal["none", "buffering", "dynamic_optimisation"]`, `PositionManagement.cost_multiplier: float = 0.0` (≥ 0), `PositionManagement.tracking_error_buffer: float = 0.0` (≥ 0), `StrategyConfig.round_positions: bool = False`. `manage_positions` returns, for `dynamic_optimisation`, each instrument's optimised position on the common index (union of all instruments' positions from `DATA_START`; NOTE-014); with `round_positions` every method's positions are rounded (`Series.round()`) after management. Recipes 4–24 unchanged.
- Wiring: optimal = `positions` after `_hold_over_unpriced_rows`; prices = `item.current`; unit cost = `deflated_cost_per_contract(vol, cost) × fx`. When the instrument has no cost: 0 if `cost_multiplier == 0`, else `ValueError` naming `cost_per_contract`. `costs_enabled: false` switches off P&L costs only, not the penalty.
- Validation in `StrategyConfig`: `dynamic_optimisation` needs ≥ 2 instruments (NOTE-016) and `vol.use_perc_returns` and `vol.annualise` true; messages name `position_management`/`vol`. `manage_positions` raises `ValueError` naming the 2000-01-01 start if the common index is empty.

- [ ] **Step 1: Write failing tests** — `test_dynamic_optimisation_config_errors` (parametrised per Review Focus line 4); `test_round_positions_rounds_every_method` (none, buffering); `test_round_positions_default_keeps_results`; `test_dynamic_optimisation_positions_are_whole_and_on_union` (fake repo: integer values, index = union of both calendars, first date 0); `test_optimiser_with_carry_rule_holds_over_carry_only_dates` (fake repo subclass whose carry table has a date with no price; the position on the next date equals the run without that carry date); `test_plain_optimiser_is_causal` (truncate the fake repo's data at a date: earlier positions identical with `cost_multiplier=0`); `test_cost_penalty_sees_final_vol` (NOTE-015: with `cost_multiplier` large and a late vol jump in the untruncated data, some earlier position differs — pins the documented look-ahead); `test_missing_cost_with_penalty`; `test_no_dates_after_start`; `test_stages_compose_to_run_backtest` extended to this method.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement**; keep `manage_positions` short (private `_optimise` helper); update the docstrings of `BacktestResult` (traded positions on the common index under optimisation) and `manage_positions`.
- [ ] **Step 4: Run** `uv run pytest -q && uv run pytest -m regression -q` → PASS. **Step 5: Docs** (spec, AGENTS.md). **Step 6: Commit** `feat(engine): dynamic_optimisation position management and round_positions`.

### Task 4: Recipes 25 and 25-costs-buffering

**Files:**
- Create: `examples/configs/ch25_dynamic_optimisation.yaml`, `examples/configs/ch25_costs_and_buffering.yaml`, `tests/regression/test_recipes_ch25.py`
- Modify: `src/afts3/chapters.py`, `tests/unit/test_chapters.py`, `tests/integration/test_cli_smoke.py` (only if it lists ids), `docs/chapter-map.md`, `docs/bug-log.md`

**Interfaces:**
- Produces: recipes `"25"` (`original_files=("chapter25.py", "chapter25objects_and_functions.py")`) and `"25-costs-buffering"` (`("chapter25_with_costs_and_buffering.py",)`), runners built on one helper `_run_dynamic(config_name)`: `_chapter_result` outputs with `optimised_position__<short>` for the optimised positions, plus `perc_return_unrounded__<short>`, `perc_return_unrounded_agg` and stats group `unrounded` from the same config with `position_management={"method": "none"}`. `ChapterResult.backtest` is the optimised backtest. Title "Dynamic optimisation" / "Dynamic optimisation with costs and buffering".

- [ ] **Step 1: Failing tests** — regression `test_recipe_matches_original[25]`, `[25-costs-buffering]` against the goldens (`SKIP = {"quant_ratio_lower"}`, BUG-001, as `test_recipes_ch12_24.py`; default `rtol=1e-9`; optimised positions compared with `atol` default — integers); `test_costs_and_buffering_trade_less` (total contracts traded in the variant < plain, computed from outputs); `test_recipe_ids_include_m4`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** configs, helper, recipes. If a golden disagrees, report BLOCKED with dates and values; do not loosen tolerances.
- [ ] **Step 4: Run** `uv run pytest -q && uv run pytest -m regression -q` → PASS; time `uv run afts3 chapter 25` (report it; target < 10 s) and the full unit + regression run (< 3 min).
- [ ] **Step 5: Chapter map** — sections for the three files, a row for every top-level `def`/`class` (dataclasses and dict classes map mostly `replaced` by `OptimisationInputs`, pandas Series or the path function; `get_common_index` in `correlation_estimate.py` changes from `dropped` to `afts3.portfolio.correlation.common_index`); remove the three from "Not yet ported". **Step 6: Commit** `feat(chapters): recipes 25 and 25-costs-buffering with golden regression tests`.

### Task 5: Tactic 4 — portfolio risk

**Files:**
- Create: `src/afts3/portfolio/risk.py`, `examples/configs/tactic4.yaml`, `tests/unit/test_portfolio_risk.py`
- Modify: `src/afts3/chapters.py`, `tests/regression/test_recipes_ch25.py`, `docs/chapter-map.md`, `docs/bug-log.md` (NOTE-018, BUG-004), `docs/spec/spec-afts3.md` (FR-15 note: the original stops before the risk calculation)

**Interfaces:**
- Consumes: `weight_per_contract` (Task 2), `CovarianceList`, `align_to_index`.
- Produces: `afts3.portfolio.risk.position_weights(positions: Mapping[str, pd.Series], prices: Mapping[str, pd.Series], fx: Mapping[str, pd.Series], multipliers: Mapping[str, float], capital: float) -> pd.DataFrame` (notional exposure / capital, on the union of the price dates, positions/prices/FX aligned with `align_to_index`, columns in `positions` order); `afts3.portfolio.risk.portfolio_risk(weights: pd.DataFrame, covariances: CovarianceList) -> pd.Series` — annualised expected std of the portfolio return as a fraction of capital, `sqrt(w' Σ w)`, with Σ the matrix fitted strictly before each date; zero or NaN weights are left out, but a **non-zero** weight without covariance gives NaN that day; a day with no non-zero weight gives 0.0. Both `AFTS: new` citing NOTE-018.
- Recipe `"tactic4"` (`afts_chapter=None`, `original_files=("tactic4.py",)`, title "Portfolio risk from covariances"): outputs of the `tactic4.yaml` backtest plus `portfolio_risk`; stats as the backtest plus `extra: {mean_portfolio_risk, max_portfolio_risk}`.

- [ ] **Step 1: Failing tests** — `test_position_weights_hand_value`; `test_portfolio_risk_two_assets` (weights 0.5, 0.5, vol 0.2, 0.1, correlation 0 → sqrt(0.01 + 0.0025) = 0.1118…; correlation 1 → 0.15; long/short at correlation 1 → 0.05); `test_unknown_covariance_for_held_asset_is_nan`; `test_flat_portfolio_has_zero_risk`; `test_risk_uses_covariance_before_date`; regression: `tactic4` matches `tactic4@BUG-004` and differs from `tactic4` in `forecast__sp500`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement**, config, recipe, chapter map (`tactic4.py` has no `def`; map `__main__` as chapter 16 does), remove from "Not yet ported".
- [ ] **Step 4: Run** `uv run pytest -q && uv run pytest -m regression -q` → PASS. **Step 5: Commit** `feat(portfolio): expected portfolio risk and recipe tactic4`.

### Tasks 6–7: Book Part VI

Two notebooks each (jupytext `.py` + `.ipynb`) with solutions, per spec §10.2 and the book rules. Every number in prose is computed in the notebook; Sharpe comparisons use the **common sample** (NOTE-017) and say how noisy they are. A notebook runs recipe 25 at most once (about 10 s); experiments use a shortened sample or a toy problem; whole notebook < 60 s. Each task also updates `book/README.md` (Part VI header and index rows), `book/glossary.md`, the previous notebook's "Next" pointer. Verify: `uv run pytest --nbmake book/06_*.ipynb book/solutions/06_*.ipynb` and `uv run pytest tests/unit/test_book_hygiene.py -q`. Commit `docs(book): add notebooks <a>-<b>`.

| Task | Notebooks | Must cover (and exercise) |
|---|---|---|
| 6 | 06.1 Why integer contracts break small portfolios; 06.2 Dynamic optimisation | 06.1: the $50 000 portfolio, positions below one contract, what rounding does to risk and to diversification, `round_positions` and NOTE-004, the sample trap (NOTE-017); exercises: contract count and weight per contract by hand; share of days an instrument rounds to zero. 06.2: weights, covariance, tracking error in plain English, the greedy search step by step on a two-asset toy, the substitute effect, the one-day lag (NOTE-013), trades on closed markets (NOTE-014), BUG-023/024 as lessons about silent failure; exercises: one tracking error; one greedy step; find the greedy solution of a toy and compare with brute force |
| 7 | 06.3 Dynamic optimisation with costs and buffering; 06.4 Portfolio risk with covariances | 06.3: cost penalty (why a multiplier, what units), tracking-error buffer, trades saved vs plain, the cost look-ahead reaching decisions (NOTE-015) shown by truncating the data, sensitivity to both parameters on a short sample; exercises: cost penalty; adjustment factor. 06.4: position weights and leverage, portfolio risk from covariances, why it is not the sum of risks, risk through time vs the 20% target, what a correlation shock does, honest scope (NOTE-018: the original stops early; this is a risk *measurement*, not a recommendation); exercises: two-asset risk by hand at correlations 0 and 1; find the day of highest expected risk. Part VI wrap-up: table of unrounded, rounded, plain and cost-aware runs on one sample (computed) |

### Task 8: Close M4

**Files:** `docs/plan/afts3-v3.0/plan-afts3.md` (M4 complete), this plan's status line, `docs/handover/HANDOVER.md` (state, rulings, next step M5), `docs/handover/m4-sdd-rules/` (replaces `m3-sdd-rules/`, with new lessons), `AGENTS.md` (regression list), any parked findings.

- [ ] **Step 1:** parked fixes, each with a test. **Step 2:** docs. **Step 3: Run** `uv run pytest -q && uv run pytest -m regression -q && uv run pytest --nbmake book book/solutions` and the three linters → green. **Step 4: Commit** `docs: close M4`.
