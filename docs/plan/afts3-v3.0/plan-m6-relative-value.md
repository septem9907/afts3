# AFTS3 M6 — Relative Value (Synthetic Instruments) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** port `chapter28.py`, `chapter29.py` and `chapter30.py` into `afts3`: synthetic relative-value instruments (spreads, triplets, calendar spreads) built from component instruments with ratios, run through the existing chapter 11 pipeline; recipes `28`, `29`, `30` and `30-spread` with golden-master regression tests; book notebooks 08.1–08.3. With chapter 30 every original is ported.

**Architecture:** `afts3.backtest.synthetic` holds pure functions that turn component prices and carry into the synthetic instrument's adjusted price, current price, carry table and `Instrument` record. A new config section `synthetic` names each synthetic instrument and its components; `backtest.engine.prepare_inputs` (the only repository reader) reads the components and calls `backtest.synthetic`, so every later stage (forecasts, positions, buffering, P&L) runs unchanged. Recipes are YAML configs plus one small runner that also names the synthetic prices and carry as golden outputs.

**Tech Stack:** unchanged (Python ≥ 3.12, pandas ≥ 3.1, numpy, scipy, pydantic ≥ 2, pyarrow, matplotlib; jupytext + nbmake for the book).

**Spec:** [`docs/spec/spec-afts3.md`](../../spec/spec-afts3.md) (FR-14, §3.2 `backtest/synthetic.py`, §3.4, §6, §8 (BUG-008 row), §9, §10.3 Part VIII, §13 C5); roadmap [`plan-afts3.md`](plan-afts3.md); handover [`HANDOVER.md`](../../handover/HANDOVER.md) §5.

Date: 2026-11-26. Status: **approved by the owner (2026-11-26, "Approve, execute") and executed — M6 complete (2026-11-27)**; see the git log `80b0e72..` and `docs/handover/HANDOVER.md`. Reviews added to the plan: an explicit asset-class entry for a synthetic when a universe rule is used (it silently joined its base's class), the contract-spacing guard in `synthetic_carry` (legs with different spacing gave silently wrong carry) with a clear error for a missing contract date, NOTE-029 (rounding dust changes the quantile ratio of recipe 30; narrow skip in the golden compare), the NOTE-011 extension (synthetic positions stay on the synthetic's own dates), and the calendar adaptation of the golden compare for recipes 28–30 (port outputs reindexed onto the golden's index, only the buffered position's unpriced rows skipped).

## What the originals do (measured 2026-11-26 on the original code, pandas 2)

`chapter28.py` defines one function, `transform_into_RV_prices`; its `__main__`, `chapter29.py` and `chapter30.py` (no functions of their own) build a synthetic instrument with it and run the chapter 11 pipeline on it: blended vol on **price differences** (`use_perc_returns=False`), carry 5/20/60/120 and EWMAC 16/32/64 with equal weights and the combined FDM, buffering, costs. All daily data; no hourly data. **All three scripts run as written** (no harness workaround needed): 5.8 s, 1.5 s, 1.5 s for the whole scripts (chapter 30 runs two backtests and keeps only the second's returns in `perc_return_dict`).

Net is the sum of daily returns on capital $2 000 000 (1.00 = 100%); SR = mean / std × 16 of daily returns; "ann std" = realised std × 16 (risk target 0.10); |fc| = mean absolute combined forecast; trades = days the buffered position changes.

| Run | Returns from | As written: net / SR / ann std / \|fc\| / trades | BUG-004 fixed | BUG-004 and BUG-032 fixed |
|---|---|---|---|---|
| ch28 −US10 + 1.5 US5 | 1989-06-02 (8 386 days) | −0.849 / −0.22 / 0.116 / 9.44 / 4 182 | −0.672 / −0.17 / 0.121 / 10.01 / 4 195 | — |
| ch29 −US5 + 1.5 US2 + 0.25 US10 | 2000-03-06 (5 681) | 0.606 / 0.23 / 0.117 / 9.82 / 3 076 | 0.509 / 0.19 / 0.120 / 10.23 / 3 178 | — |
| ch30 VIX123 −C2 + 0.5 C1 + 0.5 C3, from 2008 | 2008-01-04 (3 783) | 0.561 / 0.31 / 0.123 / 10.23 / 2 196 | 0.411 / 0.21 / 0.133 / 10.41 / 2 427 | — |
| ch30 VIX12 −C2 + C1 | 2006-11-15 (4 067) | 12.099 / 0.28 / **2.763** / 9.46 / 2 425 | 13.461 / 0.27 / 3.126 / 9.56 / 2 539 | 0.836 / 0.33 / 0.158 / 13.74 / 2 382 |

(BUG-032 alone on VIX12: 0.780 / 0.29 / 0.168 / 13.88 / 2 173.) Data facts, measured on the CSVs of `main`:

- **Calendars:** a synthetic price exists only where every component has a price (`sum(skipna=False)` then `dropna`). ch28: 8 390 common dates of a 10 428-date union (US5 starts later than US10); ch29: 5 685 of 10 428 (US2 starts in 2000); the three VIX series share all 4 169 dates. No duplicate dates.
- **Prices cross zero:** current price ≤ 0 on 2 579 of 3 785 VIX123 rows and 3 168 of 4 069 VIX12 rows (minimum −3.10); bond spreads stay positive (minimum 48.1 and 73.9).
- **Carry:** the synthetic carry row needs every component's `PRICE` and `CARRY` and the **base** (first) component's contract dates; incomplete rows are dropped and the last complete row is carried forward onto the price dates. Each component's carry spans the same distance as the base's (bonds 3 months, `CARRY_CONTRACT − PRICE_CONTRACT` = 300 or 9 100; VIX 1 month, carry contract the month *before*: −100 or −8 900), so dividing the summed raw carry by the base's spacing is consistent for these recipes. The base's price contract differs from another component's on 19 days (US10/US5) and 104 days (US5/US2): roll timing.
- **Multiplier and FX:** the base's (`multipliers[instrument_code_b]`, `chapter28.py:119-120`): US10 1000, US5 1000, `vix2` 1000. `edollar3` (BUG-008) is never read.
- The mean |forecast| lies in [5, 20] in every run (the pre-registered scale test of plan-m3 has nothing to decide).

## Global Constraints

- Branch `develop`; never commit to `main`. Commit trailer exactly `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never amend, squash, rebase, stash or force.
- Runtime deps unchanged (NFR-01). black/isort/ruff at 88 columns on `src tests tools`; `uv run pytest -q` and `uv run pytest -m regression -q` green after every task; full unit + regression run under 3 minutes (NFR-06).
- Every module derived from original code starts with exactly: `Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.`
- Every public function/method has type hints and a docstring line `AFTS: ch28 · original: chapter28.<function>` (or `AFTS: new`).
- Layering (`tests/traceability/test_layers.py`, unchanged): `backtest.synthetic` receives plain series, frames and `Instrument`s; only `backtest.engine`, `chapters`, `cli` and notebooks touch a repository. `config` may not import `backtest`.
- pandas-3 rules (spec §7); sparse alignment with `align_to_index`, never `reindex(...).ffill()`.
- Golden fixtures come only from `uv run python tools/make_golden.py <ids…>`; never edited by hand; existing fixtures are not regenerated; every new id joins `ALL_RECIPES`. New ids: `28`, `28@BUG-004`, `29`, `29@BUG-004`, `30`, `30@BUG-004`, `30-spread`, `30-spread@BUG-004+BUG-032`.
- **Recipe settings** (verbatim from the `__main__` blocks; components listed base first, ratios in price units):

  | Recipe | Config | Synthetic code | Components : ratio | Start | Cost per contract |
  |---|---|---|---|---|---|
  | `28` | `ch28_relative_value_bonds.yaml` | `US10_US5` | US10 −1, US5 1.5 | — | 19.75 |
  | `29` | `ch29_triplet_bonds.yaml` | `US5_US2_US10` | US5 −1, US2 1.5, US10 0.25 | — | 30 |
  | `30` | `ch30_calendar_vix.yaml` | `VIX123` | VIX_C2 −1, VIX_C1 0.5, VIX_C3 0.5 | 2008-01-01 | 30 |
  | `30-spread` | `ch30_calendar_vix_spread.yaml` | `VIX12` | VIX_C2 −1, VIX_C1 1 | — | 30 |

  All: capital 2 000 000, risk target 0.10, IDM 1.0, weight 1.0, `vol: {use_perc_returns: false}` (BUG-032 for `30-spread`), rules carry span 5/20/60/120 and EWMAC fast span 16/32/64, `fdm: auto` (combined table), buffering 0.1, costs on, carry smoothing with `span=` (BUG-004 fixed, as every port recipe). Multiplier and currency come from the base component's catalogue record (US10, US5: 1000; VIX: 1000; all USD).
- **Harness labels:** the harness passes the port's synthetic code as `rv_instrument_name` (a label only; the originals' names contain `/`, which cannot be a fixture file name). Record this in `meta.workarounds`.
- **Bug-log decisions** (log each in `docs/bug-log.md`, summary row and detailed entry, *before* the code that resolves it; verify every line number with `grep -n`):

  | ID | Location | Finding | Resolution |
  |---|---|---|---|
  | BUG-004 (extend) | `chapter10.py:166` reached from `chapter28.py`, `chapter29.py`, `chapter30.py` through `chapter11.calculate_position_dict_with_forecast_applied` | `ewm(span)` smooths carry with `com` | fixed (ch28–30). Effects in the table above |
  | BUG-008 (correct and resolve) | `chapter30.py:48`; `chapter28.py:119` | `edollar3` instead of `vix3` is a typo, but `transform_into_RV_prices` reads only the base's multiplier (`vix2` in both runs), so `vix3` is never looked up; the entry's "would fail with `KeyError`" is wrong | fixed, no effect on results: the port reads every multiplier from the catalogue (`VIX_C1..C3` resolve to `VIX`, 1000) |
  | BUG-032 (new) | `chapter30.py:148-151` | the VIX12 spread's vol is estimated from percentage returns (the default), although its price is ≤ 0 on 3 168 of 4 069 days: realised vol 2.76 a year against a 0.10 target. Intent is clear: `chapter28.py:164` passes `use_perc_returns=False, ## otherwise will cause problems`, and so do `chapter29.py:76` and the same script's triplet (`chapter30.py:78`) | fixed: a config with a synthetic instrument must set `vol.use_perc_returns: false` (`ValueError` citing BUG-032). Net 13.461 → 0.836, ann std 3.126 → 0.158 (both with BUG-004 fixed) |
  | NOTE-027 (new) | `chapter28.py:36-52, 119-120`; `chapter28.py:141-142`; `chapter29.py:52-54` | ratios are in price points and the synthetic contract takes the base's multiplier, so one synthetic contract is `ratio × M_base / M_i` contracts of component *i* (ch29: 1.5 × 1000 / 2000 = 0.75 US2 contracts); ch28's name `1.5us10_us5` puts the 1.5 on US10, the ratio list puts it on US5 | kept; the port names synthetics by their components, base first |
  | NOTE-028 (new) | `chapter28.py:54-60, 64-70, 72-106` | dates and carry: a synthetic price only on dates where every component has one (ch28 8 390 of 10 428 dates); the carry row needs every component plus the base's contracts and is carried forward when incomplete; annualised with the base's contract spacing, valid because every component has the same spacing here; the current price is not cut at `start_date` (only aligned) | kept |

## Review Focus

- **Components on different calendars or with interior NaN** (US2 starts in 2000; a missing day in one leg): the synthetic price exists only where every component has a finite price that day; a component is never forward-filled into the sum — Task 2 `test_prices_only_on_common_dates`, `test_interior_nan_drops_the_row`.
- **A synthetic price at or below zero** (every VIX spread): allowed; a config combining a synthetic instrument with percentage-return vol raises `ValueError` naming BUG-032; legs that cancel exactly (constant synthetic price, zero vol, infinite positions) raise `ValueError` — Task 2 `test_constant_synthetic_price_raises`, Task 3 `test_synthetic_requires_price_vol`.
- **Malformed definitions:** fewer than two components, a repeated component, a zero or non-finite ratio, a synthetic code equal to a catalogue code or used as a component, components in different currencies, an unknown component: a `ValueError`/`KeyError` naming the code, never a silent result — Task 2 `test_mixed_currencies_raise`, Task 3 `test_config_rejects_bad_synthetic`, `test_synthetic_code_shadowing_catalogue_raises`.
- **No overlap** (no common date, or none after `start`): `ValueError` naming the synthetic code and each component's first and last date — Task 2 `test_no_common_dates_raises`.
- **Non-finite or incomplete inputs:** ±inf in a component's price or carry raises `ValueError` naming the component and the date; NaN carry rows are dropped and the last complete row carried forward (as the original); dates before the first complete carry row give NaN carry and NaN carry forecasts, never 0 — Task 2 `test_infinite_value_raises`, `test_carry_forward_fills_incomplete_rows`, `test_carry_before_first_complete_row_is_nan`.

---

### Task 1: Golden masters and bug-log evidence

**Files:**
- Modify: `tools/golden/harnesses.py`, `tools/make_golden.py`, `docs/bug-log.md`, `tests/unit/test_make_golden.py` (only if it pins the id list)
- Create (generated): `tests/fixtures/golden/28/`, `28@BUG-004/`, `29/`, `29@BUG-004/`, `30/`, `30@BUG-004/`, `30-spread/`, `30-spread@BUG-004+BUG-032/`

**Interfaces:**
- Produces, for synthetic code `X` (the recipe table's code): `adjusted__X`, `current__X` (the synthetic prices), `carry__X` (DataFrame, the original's carry frame with columns renamed `price`, `carry`, `price_contract`, `carry_contract`, in that order), `vol__X` (std values, price units), `average_position__X`, `position__X`, `buffered_position__X`, `forecast__X` (`chapter11.calculate_combined_forecast`), `perc_return__X`, `perc_return_agg`; stats groups `X` and `aggregate` (`_stats`).

- [ ] **Step 1: Read** `legacy/afts_original/chapter28.py`, `chapter29.py`, `chapter30.py`, the chapter 11 harness (`_buffered_carry_recipe`, `_Setup`) and `_apply_bug_004_fix`.
- [ ] **Step 2: Harness** — one `_relative_value(case: str, bug_032: bool = False)` that calls `chapter10.get_data_dict_with_carry`, `chapter28.transform_into_RV_prices` and the chapter 4/5/8/11 functions exactly as the `__main__` blocks do (not a rewrite); cases keyed by recipe id with the table's codes, ratios, start, multipliers dict (chapter 30's verbatim, `edollar3` included), costs and `use_perc_returns` (`False` except `30-spread`, which passes nothing unless `bug_032`). Variants wrap with `_with_bug_004_fix`.
- [ ] **Step 3: Run** `uv run python tools/make_golden.py 28 28@BUG-004 29 29@BUG-004 30 30@BUG-004 30-spread 30-spread@BUG-004+BUG-032` → eight folders; `git status` shows no existing fixture changed. Check the sums of `perc_return__X`: −0.849, −0.672, 0.606, 0.509, 0.561, 0.411, 12.099, 0.836 (±0.001); a difference is reported, not adjusted.
- [ ] **Step 4: Bug log** — every row of the decisions table; "Fix location" names this plan's module and test; status `confirmed` until the fix lands (Tasks 3–4 switch to `fixed`). Re-measure each number with a scratch script on the original (not committed) and write the measured value and how it was measured.
- [ ] **Step 5: Run** `uv run pytest -q` and linters → PASS. **Step 6: Commit** `test(golden): chapter 28-30 golden masters; bug log BUG-008, BUG-032, NOTE-027, NOTE-028`.

### Task 2: Synthetic instruments (pure functions)

**Files:**
- Create: `src/afts3/backtest/synthetic.py`, `tests/unit/test_synthetic.py`

**Interfaces (exact):** `components: Sequence[tuple[str, float]]` is `(code, ratio)` pairs, base first, everywhere below.
- `synthetic_prices(adjusted: Mapping[str, pd.Series], current: Mapping[str, pd.Series], components, start: pd.Timestamp | None = None) -> pd.DataFrame` — columns `adjusted`, `current`. `adjusted` = Σ ratio × adjusted from `start`, a date kept only where every component is finite; `current` = Σ ratio × current over all dates (not cut at `start`), incomplete dates dropped, then `align_to_index` onto `adjusted`'s index. Original `chapter28.transform_into_RV_prices` (prices part).
- `synthetic_carry(carry: Mapping[str, pd.DataFrame], components, index: pd.Index) -> pd.DataFrame` — columns `price`, `carry` (Σ ratio × each component's column), `price_contract`, `carry_contract` (the base's, `Int64`), on the union of the components' carry dates; incomplete rows dropped; `align_to_index` onto `index`. Original `transform_into_RV_prices` (carry part).
- `synthetic_instrument(code: str, components: Sequence[tuple[Instrument, float]]) -> Instrument` — the base's `asset_class`, `region`, `currency`, `multiplier`, `rolls_per_year`; `description` `"Synthetic: -1 x US10 + 1.5 x US5"` (ratios with `:g`); every other field `None` (a base contract's costs, tick and snapshot do not describe the synthetic, so costs must come from the config). `AFTS: ch28` citing `chapter28.py:119-120` and NOTE-027.
- All three raise `ValueError` (message names the synthetic code or component and, for data, the date) for: fewer than two components, a repeated code, a zero or non-finite ratio, a component missing from the mappings, an unsorted or duplicated index, ±inf in a used column, no common date (message lists each component's first and last date), a constant synthetic adjusted price, components with different or missing currencies.

- [ ] **Step 1: Write failing tests** — `test_prices_hand_value` (US10 [100, 101, 102], US5 [80, 80.5, 81] with −1, 1.5 → [20, 19.75, 19.5]; current likewise); `test_prices_only_on_common_dates` (second leg missing day 2 → day 2 absent, no forward fill); `test_interior_nan_drops_the_row`; `test_start_cuts_adjusted_not_current` (current's last value before `start` fills the first adjusted date if the current row of that date is missing); `test_negative_prices_allowed`; `test_carry_hand_value` (two legs, contract columns from the base, `Int64`); `test_carry_forward_fills_incomplete_rows`; `test_carry_before_first_complete_row_is_nan`; `test_carry_on_union_of_carry_dates_then_aligned` (a carry date absent from the price index still feeds the next price date); `test_instrument_from_base` (multiplier 1000, currency, asset class, `cost_per_contract is None`, description); `test_mixed_currencies_raise`; `test_no_common_dates_raises`; `test_constant_synthetic_price_raises`; `test_infinite_value_raises`; `test_bad_components_raise` (parametrised: one component, repeated code, ratio 0, NaN, inf, missing code); `test_unsorted_or_duplicate_index_raises`.
- [ ] **Step 2: Run** `uv run pytest tests/unit/test_synthetic.py -q` → FAIL. **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run pytest -q` → PASS, linters. **Step 5: Commit** `feat(backtest): synthetic relative-value instruments (ch28)`.

### Task 3: Config, engine and recipes 28–29

**Files:**
- Modify: `src/afts3/config/models.py`, `src/afts3/backtest/engine.py`, `src/afts3/chapters.py`, `tests/unit/test_config.py`, `tests/unit/test_engine.py`, `tests/unit/test_chapters.py`, `docs/chapter-map.md`, `docs/bug-log.md`, `docs/spec/spec-afts3.md` (§3.2 note, §6 the `synthetic` section), `AGENTS.md` (one line)
- Create: `examples/configs/ch28_relative_value_bonds.yaml`, `examples/configs/ch29_triplet_bonds.yaml`, `tests/regression/test_recipes_ch28_30.py`

**Interfaces (exact):**
- `config/models.py`: `class ComponentSpec(BaseModel)`: `code: str`, `ratio: float` (finite, ≠ 0); `class SyntheticSpec(BaseModel)`: `components: list[ComponentSpec]` (≥ 2, unique codes), `start: datetime.date | None = None`, property `pairs -> list[tuple[str, float]]`; `StrategyConfig.synthetic: dict[str, SyntheticSpec] = {}`. Validator: a synthetic code used as a component raises; if any key of `instruments` is in `synthetic` and `vol.use_perc_returns` is true, `ValueError` mentioning BUG-032 and `use_perc_returns: false`. All `extra="forbid"`.
- `engine.prepare_inputs`: for `code in config.synthetic` read each component's `daily_prices` (and `carry` when needed) from the repository and build `adjusted`, `current`, `carry` and the `Instrument` with `backtest.synthetic`; FX from the synthetic instrument's currency; everything after this point unchanged. A synthetic code that is also a catalogue code raises `ValueError`; component codes are resolved with `catalogue.get` (so `VIX_C2` → `VIX`). The unknown-instrument message lists synthetic codes too.
- `chapters.py`: `_run_synthetic(config_name: str, repo) -> ChapterResult` — `run_backtest` plus `prepare_inputs` for the synthetic outputs (`adjusted__X`, `current__X`, `carry__X`); otherwise `_chapter_result`'s names. Recipes `"28"` "Relative value: bond spread" (`("chapter28.py",)`), `"29"` "Relative value: bond triplet" (`("chapter29.py", "chapter28.py")`).
- YAML per the recipe table, with a `synthetic:` block, e.g. `US10_US5: {components: [{code: US10, ratio: -1}, {code: US5, ratio: 1.5}]}`.

- [ ] **Step 1: Failing tests** — config: `test_synthetic_parses` (pairs base first, start date); `test_config_rejects_bad_synthetic` (parametrised: one component, repeated code, ratio 0/NaN/inf, nested synthetic, extra key); `test_synthetic_requires_price_vol`. Engine (in-memory repository built in the test): `test_synthetic_inputs_match_pure_functions`; `test_synthetic_code_shadowing_catalogue_raises`; `test_vix_series_components_resolve` (`VIX_C1` and `VIX_C2` → multiplier 1000); `test_synthetic_without_cost_raises_when_costs_enabled`; `test_existing_recipes_unchanged` is covered by the regression suite. Regression: `test_recipe_matches_fixed_original[28|29]` against `28@BUG-004`, `29@BUG-004` (`SKIP = {"quant_ratio_lower"}`, default tolerances) and `test_recipe_differs_from_original[28|29]` (`forecast__X` differs from `28`, `29`); `test_recipe_ids_include_28_29`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** A golden mismatch is reported BLOCKED with dates and values; no tolerance changes.
- [ ] **Step 4: Run** `uv run pytest -q && uv run pytest -m regression -q` → PASS; `uv run afts3 chapter 28` writes a report. **Step 5: Chapter map** — sections `chapter28.py` (`transform_into_RV_prices` → the three functions of `afts3.backtest.synthetic` and `prepare_inputs`) and `chapter29.py` (no top-level symbols; `__main__` = recipe `29`, as the `tactic4.py` section), removed from "Not yet ported"; reverse-index rows. BUG-004 entry updated. **Step 6: Commit** `feat(backtest): synthetic instruments in configs and the engine; recipes 28 and 29 (ch28-29)`.

### Task 4: VIX calendar spreads, recipes 30 and 30-spread

**Files:**
- Modify: `src/afts3/chapters.py`, `tests/regression/test_recipes_ch28_30.py`, `tests/unit/test_chapters.py`, `tests/traceability/test_chapter_map.py` (remove the strict `xfail` of `test_all_files_ported`: chapter 30 is the last original), `docs/chapter-map.md`, `docs/bug-log.md`, `docs/spec/spec-afts3.md` (§8 BUG-008 row, §13 C5 confirmed by use)
- Create: `examples/configs/ch30_calendar_vix.yaml`, `examples/configs/ch30_calendar_vix_spread.yaml`

**Interfaces:** recipes `"30"` "Calendar spread triplet: VIX" and `"30-spread"` "Calendar spread: VIX", both `("chapter30.py", "chapter28.py")`, through `_run_synthetic`.

- [ ] **Step 1: Failing tests** — regression `test_recipe_matches_fixed_original[30|30-spread]` against `30@BUG-004` and `30-spread@BUG-004+BUG-032`; `test_recipe_differs_from_original[30|30-spread]`; `test_vix12_realised_vol_near_target` (annualised std of `perc_return__VIX12` < 0.25, where the original as written gives 2.76: BUG-032); `test_vix_multiplier_from_catalogue` (BUG-008: the synthetic's multiplier is 1000 without any hand-typed dict); `test_all_files_ported` passes.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** `uv run pytest -q && uv run pytest -m regression -q` → PASS. **Step 5: Chapter map** section `chapter30.py` (no top-level symbols; `__main__` = recipes `30` and `30-spread`; the docstring's "Chapter twenty nine" noted); "Not yet ported" becomes empty. BUG-008 and BUG-032 → `fixed`. **Step 6: Commit** `feat(chapters): VIX calendar spread recipes 30 and 30-spread (ch30, fixes BUG-008, BUG-032)`.

### Tasks 5–6: Book Part VIII

Notebooks (jupytext `.py` + `.ipynb`) with solutions, per spec §10.2 and the book rules; each < 60 s. Every number in prose is computed. ch28 loses money (SR about −0.17); say so plainly; separate measured facts from plausible reasons; no advice; the originals do not say how their ratios were chosen, so the notebooks do not invent a method. Each task updates `book/README.md` (Part VIII header and rows), `book/glossary.md`, the previous notebook's "Next" pointer. Verify: `uv run pytest --nbmake book/08_*.ipynb book/solutions/08_*.ipynb` and `uv run pytest tests/unit/test_book_hygiene.py -q`. Commit `docs(book): add notebook(s) <…>`.

| Task | Notebooks | Must cover (and exercise) |
|---|---|---|
| 5 | 08.1 Cross-instrument spreads (`08_1_cross_instrument_spreads`); 08.2 Triplets (`08_2_triplets`) | 08.1: what a relative-value instrument is; the synthetic price Σ ratio × price, ratios in price units and contracts per leg (NOTE-027, including the name mismatch), only common dates (NOTE-028, dates lost), carry of a spread and the base's contract spacing, why price-difference vol (preview of BUG-032), recipe 28 against its legs traded outright with the same rules (computed, common sample), costs; exercises: synthetic price and carry by hand, contracts per leg, dates lost. 08.2: a butterfly of three bonds, dates lost to the youngest leg (US2), correlation of the triplet with its legs, recipe 29 results and costs, sensitivity of the result to one ratio (the notebook's own config change, labelled as an experiment, not a recommendation); exercises: build the triplet, check a ratio's effect on its vol |
| 6 | 08.3 Calendar spreads (VIX) (`08_3_calendar_spreads_vix`), with the Part VIII wrap-up | the VIX term structure and contango (share of days C2 > C1, computed), prices at or below zero, BUG-032 shown both ways with the pure functions (`blended_vol` on percentage and on price differences, the resulting average positions and realised vol: 2.76 against about 0.16), BUG-008 as a harmless typo, VIX123 from 2008 and VIX12, results with honest noise caveats; Part VIII wrap-up table computed (four recipes: SR, realised vol against the target, trades, costs); exercises: spot the unusable vol estimate, compute a calendar spread's carry, count days ≤ 0 |

### Task 7: Close M6

**Files:** `docs/plan/afts3-v3.0/plan-afts3.md` (M6 complete), this plan's status line, `docs/handover/HANDOVER.md` (state, rulings, next step M7), `docs/handover/m6-sdd-rules/` (replaces `m5-sdd-rules/`, new lessons), `AGENTS.md`, any parked findings.

- [ ] **Step 1:** parked fixes, each with a test. **Step 2:** docs. **Step 3: Run** `uv run pytest -q && uv run pytest -m regression -q && uv run pytest --nbmake book book/solutions` and the three linters → green. **Step 4: Commit** `docs: close M6`.

## Execution notes (controller)

- Reviewers: **Opus** for Tasks 2 and 3 (a synthetic price built from stale or mismatched rows is a silent error) and the whole-branch review; **Sonnet** for Tasks 1, 4 and the book; **Haiku** for scoped re-reviews. Sonnet implementers, Haiku committers with explicit file lists.
- Tasks 2 and 1 touch disjoint files and may run in parallel; Task 5 may start once Task 4 is committed; a review may run beside the next writer when their files are disjoint. `docs/bug-log.md` has one owner at a time.
