# AFTS3 M3 — Forecast Rules and Strategy Allocation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** port `chapter12.py` … `chapter24.py` into `afts3`: settle the rule-registry contract, stage the backtest engine so cross-sectional rules (and M4's whole-portfolio optimiser) fit, add every chapter 12–24 rule and the chapter 16 strategy allocation, add recipes `12`–`24` with golden-master regression tests, map all 13 files in the chapter map and bug log, and write book notebooks 04.3 and 05.1–05.11.

**Architecture:** rules stay functions `rule(inputs: RuleInputs, **params) -> pd.Series` in `afts3.forecasts.rules`, now declaring `needs` (`carry`, `universe`); `RuleInputs` gains the instrument `code` and an optional `Universe` (every instrument's inputs plus asset classes). `run_backtest` becomes a composition of public stage functions (inputs → universe → forecasts → positions → position management → returns) with unchanged results for recipes 4–11. Chapter 15 (analysis, no portfolio) and chapter 16 (allocation over two backtests) are Python runners; every other chapter is a YAML config.

**Tech Stack:** as M1/M2 (Python ≥ 3.12, pandas ≥ 3.1, numpy, scipy, pydantic ≥ 2, pyarrow, matplotlib; jupytext + nbmake for the book).

**Spec:** [`docs/spec/spec-afts3.md`](../../spec/spec-afts3.md) (FR-06, FR-07, FR-12, §3.2 rule modules and `portfolio/allocation.py`, §3.4, §5 status note, §6, §8, §9, §10.3 Parts IV–V); intent [`docs/intent/intent-afts3.md`](../../intent/intent-afts3.md) (§5 constraint 7, §8); roadmap [`plan-afts3.md`](plan-afts3.md); conventions from [`plan-m1-core.md`](plan-m1-core.md) and [`plan-m2-portfolio.md`](plan-m2-portfolio.md).

Date: 2026-11-22. Status: **approved by the owner (2026-11-22) and executed — M3 complete (2026-11-23)**; see the git log `9877d13..` and `docs/handover/HANDOVER.md`. Final review added a `scalar` parameter to the five EWMAC-family rules whose interfaces below omit it (spec §5 decision 2).

## Decision: rule-registry contract and staged engine (spec §5 status note)

Decided here, implemented in Task 1, binding on every later task and on M4:

1. **A rule returns its per-rule forecast exactly as the original applies it before combination**: scaled by its forecast scalar, and capped at ±20 only if the original caps at rule level (ch12, ch13, ch23, ch24, carry, ewmac do; breakout and value do not). *Why not raw forecasts plus a central scalar step (the spec §5 sketch):* the originals put rule-specific steps between scaling and capping (ch12 double-V and ×1.25 rescale, ch13 regime attenuation before the scalar, ch23 acceleration of an already-scaled forecast), so a central "raw × scalar → cap" step cannot reproduce them without per-rule hooks. The unscaled building blocks stay public functions (`ewmac`, `breakout_raw`, …) for notebooks.
2. **Scalars are parameters.** Every new rule with a forecast scalar exposes `scalar: float | None = None` (None → the book value, or a per-parameter table); `accel` takes a required `scalar` because the original gives two rules with the same span different scalars. Existing `ewmac`/`carry` signatures are unchanged.
3. **`needs`** replaces `needs_carry`: `register(name, needs=("carry", "universe"), choices=...)` with `needs ⊆ {"carry", "universe"}`. Adjusted price, current price, vol and the instrument are always provided.
4. **Universe.** `RuleInputs` gains `code: str | None = None` and `universe: Universe | None = None`. A `Universe` holds every configured instrument's `RuleInputs` (with `universe=None` inside, no recursion) and an asset class per instrument: from the config's `asset_classes` override, else the catalogue's `asset_class`. Rules needing `universe` derive cross-sectional series themselves (simple, explicit; N ≤ 4 in the recipes).
5. **Staged engine** (all public in `afts3.backtest.engine`, `run_backtest` composes them): `prepare_inputs` (the only stage reading the repository) → `build_universe` → `compute_forecasts` → `compute_positions` → `manage_positions` (whole-portfolio; buffering per instrument today, M4's optimiser plugs in here and receives every instrument's positions at once) → `compute_returns`.

## Global Constraints

- Branch `develop`; never commit to `main`. Commit trailer exactly `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never amend, squash or rebase.
- Runtime deps unchanged (NFR-01). black/isort/ruff at 88 columns on `src tests tools`; `uv run pytest -q` and `uv run pytest -m regression -q` green after every task; full unit + regression run under 3 minutes (NFR-06).
- Every module derived from original code starts with exactly: `Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.`
- Every public function/method has type hints and a docstring line `AFTS: chN · original: <file>.<function>` (or `AFTS: new`).
- Layering (spec §3.3, `tests/traceability/test_layers.py`): `forecasts` imports only `constants`, `instruments`, `analytics`, `risk`, `timeseries`; `portfolio.allocation` must not import `backtest`; only `backtest.engine`, `chapters`, `cli` and notebooks touch a repository.
- pandas-3 rules (spec §7): `.iloc`; named `ewm` parameters (`ewm(com=5)` where the original's positional value is kept on purpose); no chained assignment; `align_to_index` for sparse alignment; no Series subclasses.
- Configs: `config.with_updates(...)`, never `model_copy(update=...)`.
- Porting loop per original (roadmap): golden fixture from the original → read the original, log suspected bugs **before** fixing → TDD → recipe + regression test → chapter-map rows (move the file out of "Not yet ported") → commit. Deviations cite a bug ID. Golden fixtures are generated by `uv run python tools/make_golden.py <ids…>`, never edited by hand; every new id is added to `make_golden --all`.
- Golden ids: `12` … `24`, plus variants `<id>@<BUG>[+<BUG>…]` = the original with exactly the listed fixes (monkeypatched in `tools/golden/harnesses.py`, recorded in `meta.workarounds`). Original short codes in output names: `sp500`, `gas`, `us10`, `us2`, `eurostx`.
- **Harness workarounds** (record each in `meta.workarounds`): BUG-003 — ch12 `__main__` drops the stale `current_prices=`/`current_prices_dict=` kwargs at `chapter12.py:182, 195, 212`; BUG-010 — `eur_fx.csv` dates normalised to midnight (last row per day) before the original aligns them, for every recipe holding EUROSTX; module globals the originals read but define only in `__main__` are set on the module before calling (`chapter13.APPLY_VOL_REGIME_TO_EWMAC = True`, `chapter13.APPLY_VOL_REGIME_TO_CARRY = False`, `chapter20.asset_class_groupings` / `chapter22.asset_class_groupings = dict(bonds=["us2", "us10"], stocks=["sp500", "eurostx"])`). A BUG-004 variant must patch `calculate_smoothed_carry` in every module namespace that imported it (`from chapter10 import …`).
- **Recipe settings** (copy verbatim from each original `__main__`; costs/multipliers come from the catalogue unless they differ):

  | Recipe | Instruments (weights) | Capital | IDM | Rules (equal weights) | FDM |
  |---|---|---|---|---|---|
  | 12 | SP500_micro, US10 (0.5 each); US10 `cost_per_contract: 5` | 1 000 000 | 1.5 | `adjusted_trend` fast_span 2, 4, 8, 16, 32, 64 | `fdm_table: trend` (6 → 1.26) |
  | 13 | SP500_micro, GAS_US (0.5) | 2 000 000 | 1.5 | `carry` span 60; `ewmac_vol_regime` 16, 32, 64 | combined (4 → 1.23) |
  | 14 | SP500_micro, GAS_US (0.5) | 2 000 000 | 1.5 | `spot_trend` 16, 32, 64 | combined (1.03) |
  | 16 | SP500_micro, GAS_US (0.5), two legs | 2 000 000 | 1.5 | trend leg `ewmac` 16, 32, 64; carry leg `carry` 5, 20, 60, 120 | combined |
  | 17 | SP500_micro, GAS_US (0.5) | 2 000 000 | 1.5 | `normalised_trend` 16, 32, 64 | combined |
  | 18 | SP500_micro, EUROSTX, US10, US2 (0.25) | 2 000 000 | 2 | `asset_class_trend` 16, 32, 64 | combined |
  | 19 | as 18 | 2 000 000 | 2 | `cross_sectional_momentum` 16, 32, 64 | combined |
  | 20 | as 18 | 2 000 000 | 2 | `cross_sectional_carry` span 90 | combined (1 → 1.0) |
  | 21 | SP500_micro, US10 (0.5) | 2 000 000 | 1.3 | `breakout` horizon 10, 20, 40, 80, 160, 320 | combined (6 → 1.27) |
  | 22 | as 18 | 2 000 000 | 2 | `value` horizon_years 5 | combined |
  | 23 | as 18 | 2 000 000 | 2 | `accel` (fast_span, scalar) = (16, 1.87), (16, 1.90), (32, 1.98), (64, 2.05) | combined (4 → 1.23) |
  | 24 | as 18 | 2 000 000 | 2 | `skew` horizon 60, 120, 240 | combined (3 → 1.03) |

  All: `risk_target: 0.2`, buffering 0.1, costs on. Asset classes: catalogue (`SP500_micro`, `EUROSTX` → Equity; `US2`, `US10` → Bond), equal to the original's `stocks`/`bonds` groups. Recipe 15 and 16 are runners (Tasks 4, 5).
- **Bug-log decisions** (log each entry in `docs/bug-log.md` in the task that owns the code, with location, evidence and effect on results — Sharpe original vs port):

  | ID | Location | Finding | Resolution |
  |---|---|---|---|
  | BUG-003 (extend) | `chapter12.py:182, 195, 212` | three stale kwargs → `TypeError` | fixed (harness workaround; no effect on results) |
  | BUG-004 (extend) | ch13/16/20 via `chapter10.calculate_smoothed_carry`; `chapter15.py:221` | `ewm(span)` = `com` | fixed everywhere (port uses `span=`) |
  | BUG-005 | `chapter16.py:150` | `ewm(30)` = com 30; the comment says span 30 | fixed |
  | BUG-006 | `chapter15.py:62` | `ewm(5)` | stays **open**: port keeps `ewm(com=5)` |
  | BUG-007 | `chapter15.py:53-64, 99-112` | full-sample seasonal (look-ahead) | **kept** as a teaching example (default `lookahead=True`) plus a causal option `lookahead=False` |
  | BUG-016 | `chapter13.py:193` | `get_attenuation(scaled_forecast)`: the regime is measured on the forecast, not on vol (`stdev_ann_perc` parameter unused) | fixed: attenuation from vol |
  | BUG-017 | `chapter20.py:131-142` (runner) | runner pops `scalar` and never forwards it: `value`, `accel`, `skew` scale with their default internally and again by the rule dict's scalar | fixed: the rule's scalar is applied once, inside the rule (breakout unaffected) |
  | BUG-018 | `chapter20.py:145-167` | relative carry multiplies the already ×30-scaled, ±20-capped carry forecasts by 50 | decided by the **scale test** below: fixed (50 × difference of smoothed vol-adjusted carry, then cap) if it passes, else **open** and kept |
  | BUG-019 | `chapter22.py:77` | `ewm(smooth, …)` = com 32 (sibling rules ch21/24 use `span=`) | fixed: `span=smooth` |
  | BUG-020 | `chapter16.py:143-155` | allocation weight of day *t* uses day *t*'s returns (same-day look-ahead) | fixed: weight lagged one day |
  | BUG-021 | `chapter17.py:58-65` (→ ch18, ch19) | EWMAC on a normalised price (units of 100 × daily vol) is divided by the instrument's **price-point** vol, so forecast size depends on price level | **open** (intended normaliser not evidenced); behaviour kept; scale-test numbers recorded |
  | BUG-022 | `chapter23.py:127-128` | two rules with `fast_span=16` (scalars 1.87, 1.90 — likely 8 meant) | **open**, kept |
  | NOTE-008 | `chapter12.py:126-146` | `double_v` leaves exactly +20 at 20 (−20 maps to 0) | kept |
  | NOTE-009 | `chapter16.py:152-155` | leg weights 0.6·w and 0.4·(1−w) do not sum to 1 | kept |
  | NOTE-010 | `chapter12.py:97` | local FDM table equals the book's trend table (6 rules → 1.26, not the combined 1.27) | kept (`fdm_table: trend`) |

  **Scale test** (BUG-018, BUG-021 evidence; numbers go in the bug-log entry): per instrument, the mean absolute value of the rule's forecast *before any cap* over its non-NaN dates, original vs candidate. The book's scalars target 10. A candidate fix is adopted only if it lies in [5, 20] for every instrument while the original lies outside it for at least one; otherwise the original is kept and the entry stays `open`.

## Review Focus

- **Instrument without an asset class** (a catalogue row with a null `asset_class` — none today, but the column is nullable and future instruments may lack it — and no `asset_classes` override) used with a `universe` rule: the backtest must raise a `ValueError` naming the instrument and the `asset_classes` config key, not a `KeyError` deep in a rule — test in Task 1 `test_universe_rule_needs_asset_class`.
- **A universe rule with a one-instrument asset class** (e.g. `GAS_US` alone in OilGas): cross-sectional forecasts are all zero/NaN by construction; the run must complete and the forecast must be NaN or 0 (as the original's zero → NaN rule gives), never raise — test in Task 6 `test_cross_sectional_single_member_class`.
- **Rules whose forecast index differs from the price index** (synthetic spot on carry ∪ price dates; class prices on the union of members' dates): positions, buffering and P&L stay on each instrument's working index and the portfolio return has no spurious NaN rows — test in Task 1 `test_forecast_on_foreign_index_is_aligned` (engine contract) and pinned per chapter by the goldens.
- **Rule parameter validation for new rules** (`breakout` horizon not in the scalar table without an explicit `scalar`; `accel` without `scalar`; `seasonal_carry` without `rolls_per_year` on an instrument whose catalogue value is null): config validation or the rule raises a message naming the parameter — tests in Tasks 4 and 8.
- **Long series in the vol-regime quantile** (≈ 12 000 daily rows): the expanding quantile must be O(n log n) and match the original's quadratic loop exactly, including NaN handling — test in Task 3 `test_expanding_quantile_matches_loop` and a timing bound `test_vol_regime_runs_fast` (< 2 s on 12 000 rows).

---

### Task 1: Registry contract and staged engine

**Files:**
- Modify: `src/afts3/forecasts/registry.py`, `src/afts3/forecasts/rules/carry.py` (`needs=("carry",)`), `src/afts3/backtest/engine.py`, `src/afts3/config/models.py` (`asset_classes`), `AGENTS.md` (forecast-rules rule text), `docs/spec/spec-afts3.md` §5 (replace the status note with the decision above, dated), `docs/plan/afts3-v3.0/plan-afts3.md` (status line)
- Test: `tests/unit/test_registry.py`, `tests/unit/test_engine.py`, `tests/unit/test_config.py`

**Interfaces:**
- Produces (exact):
  - `RULE_NEEDS: frozenset[str] = frozenset({"carry", "universe"})`
  - `@dataclass(frozen=True, eq=False) class Universe: members: Mapping[str, RuleInputs]; asset_classes: Mapping[str, str]` with `peers(code: str) -> list[str]` (codes sharing `code`'s class, in `members` order, including `code`)
  - `RuleInputs(adjusted_price, current_price, vol, carry=None, instrument=None, code: str | None = None, universe: Universe | None = None)` (existing positional order kept)
  - `register(name: str, needs: Collection[str] = (), choices: Mapping[str, Collection] | None = None)`; unknown need → `ValueError`; `RuleEntry.needs: frozenset[str]` (field `needs_carry` removed)
  - `StrategyConfig.asset_classes: dict[str, str] = {}` (keys must be configured instruments, else `ValueError`)
  - `afts3.backtest.engine`: `@dataclass(frozen=True, eq=False) class InstrumentInputs: code: str; instrument: Instrument; multiplier: float; cost_per_contract: float | None; adjusted: pd.Series; current: pd.Series; fx: pd.Series; vol: VolEstimate; carry: pd.DataFrame | None; average_position: pd.Series`; `prepare_inputs(config, repo) -> dict[str, InstrumentInputs]`; `build_universe(config, inputs) -> Universe | None` (None unless a rule needs `universe`); `compute_forecasts(config, inputs, universe) -> dict[str, pd.Series]` (empty unless `forecast_mode == "rules"`); `compute_positions(config, inputs, forecasts) -> dict[str, pd.Series]`; `manage_positions(config, inputs, positions) -> dict[str, pd.Series]`; `compute_returns(config, inputs, held) -> dict[str, pd.Series]`; `run_backtest` unchanged in signature and `BacktestResult`.
- Forecast alignment rule (engine contract): before `position_from_forecast`, a forecast is aligned to the instrument's working index (price dates, or price ∪ carry dates with a carry rule) with `align_to_index`; Tasks 2–9 rely on it and adjust only if a golden proves the original differs (then document the deviation in the test).

- [ ] **Step 1: Write failing tests** — `test_register_rejects_unknown_need` (`needs=("hourly",)` → `ValueError`); `test_carry_rule_needs_carry` (`get_rule("carry").needs == {"carry"}`, `get_rule("ewmac").needs == frozenset()`); `test_universe_peers_in_member_order` (members `A, B, C` classes `x, y, x` → `peers("C") == ["A", "C"]`); `test_universe_rule_receives_universe` (register a test-only rule `needs=("universe",)` under a unique name in the test module that returns `pd.Series(len(inputs.universe.peers(inputs.code)), index=inputs.adjusted_price.index)`; run it through `run_backtest` on the fake repo with two instruments of one class → forecast column all 2.0 before capping); `test_universe_rule_needs_asset_class` (instrument with null `asset_class` and no override → `ValueError` mentioning `asset_classes`); `test_asset_classes_override_unknown_instrument` (config validation error); `test_stages_compose_to_run_backtest` (on the fake repo, calling the five stages in order reproduces `run_backtest`'s positions and portfolio returns exactly); `test_forecast_on_foreign_index_is_aligned` (test rule returning a forecast on a superset index → positions only on the price index, no NaN in portfolio returns after warm-up).
- [ ] **Step 2: Run** `uv run pytest tests/unit/test_registry.py tests/unit/test_engine.py tests/unit/test_config.py -q` → FAIL.
- [ ] **Step 3: Implement.** Refactor `run_backtest` into the stages without changing arithmetic order (goldens 4–11 are the safety net). Test-only rules must not leak into `rule_names()` for other tests (register under a `_test_` prefix and remove from `_RULES` in a fixture, or give the registry a private `_unregister` used only by tests).
- [ ] **Step 4: Run** `uv run pytest -q && uv run pytest -m regression -q` → PASS (all 14 goldens unchanged).
- [ ] **Step 5: Docs.** AGENTS.md forecast-rules bullet: `@register("name", needs=("carry",), choices=...)`, rule returns its scaled (and, as the original does, capped) per-rule forecast, `scalar` parameters. Spec §5: replace the status note with the five decisions above. 
- [ ] **Step 6: Commit** `refactor(engine): stage the backtest and add rule needs and a universe (M3 registry contract)`.

### Task 2: Chapters 12 and 14 — adjusted trend and spot trend

**Files:**
- Create: `src/afts3/forecasts/rules/prices.py` (synthetic spot; Task 6 adds more transforms), `examples/configs/ch12_adjusted_trend.yaml`, `examples/configs/ch14_spot_trend.yaml`, `tests/unit/test_prices.py`, `tests/regression/test_recipes_ch12_24.py`
- Modify: `src/afts3/forecasts/rules/trend.py`, `src/afts3/forecasts/rules/__init__.py`, `src/afts3/chapters.py`, `tools/golden/harnesses.py`, `tools/make_golden.py`, `tests/unit/test_trend.py`, `docs/bug-log.md`, `docs/chapter-map.md`

**Interfaces:**
- Produces: in `trend.py` — `double_v(forecast: pd.Series) -> pd.Series`, `scale_and_cap(forecast: pd.Series) -> pd.Series` (×1.25, clip ±18.75), `@register("adjusted_trend", choices={"fast_span": EWMAC_SCALARS.keys()}) adjusted_trend(inputs, fast_span: int = 64, scalar: float | None = None)` (span 2 → `double_v`; 4 and 64 → `scale_and_cap`; others → cap ±20); in `prices.py` — `synthetic_spot(adjusted_price: pd.Series, carry: pd.DataFrame) -> pd.Series`, `@register("spot_trend", needs=("carry",), choices=…) spot_trend(inputs, fast_span: int = 64)` (EWMAC forecast of the synthetic spot, risk-adjusted by the instrument's own daily price vol, as ch7). Regression module `tests/regression/test_recipes_ch12_24.py` with `RECIPES_MATCHING_ORIGINAL` and `RECIPES_WITH_FIX` dicts that Tasks 3–9 extend.

- [ ] **Step 1: Goldens.** Harnesses `12` (BUG-003 workaround; outputs as recipes 4–11 plus `stats["us10"]` from the original's printed `calculate_stats`) and `14` (outputs as recipes 4–11; the synthetic spot is pinned through `forecast__<code>` and the unit tests). `uv run python tools/make_golden.py 12 14`.
- [ ] **Step 2: Bug log** — extend BUG-003; add NOTE-008, NOTE-010.
- [ ] **Step 3: Failing tests** — `test_double_v_hand_values` (inputs `[-25, -15, -5, 0, 5, 15, 20, 25]` → `[0, -10, -10, 0, 10, 10, 20, 0]`, per the original's piecewise rule incl. NOTE-008); `test_scale_and_cap` (`[10, 16, -20]` → `[12.5, 18.75, -18.75]`); `test_adjusted_trend_dispatch_by_span`; `test_synthetic_spot_hand_values` (two carry dates one year apart, annualised carry 2 → spot = adjusted − 2 on the second date; NaN where carry is NaN, as the original); `test_spot_trend_needs_carry`.
- [ ] **Step 4: Implement**, configs (table above), recipes `12`, `14` in `_CONFIGS`; regression tests (12 and 14 match the original).
- [ ] **Step 5: Run** `uv run pytest -q && uv run pytest -m regression -q` → PASS.
- [ ] **Step 6: Chapter map** rows for every `def` in `chapter12.py`, `chapter14.py`. **Step 7: Commit** `feat(forecasts): adjusted trend (ch12) and spot trend (ch14) with recipes`.

### Task 3: Chapter 13 — volatility regime

**Files:**
- Create: `src/afts3/forecasts/rules/regime.py`, `examples/configs/ch13_vol_regime.yaml`, `tests/unit/test_regime.py`
- Modify: `rules/__init__.py`, `chapters.py`, harnesses, `make_golden.py`, `test_recipes_ch12_24.py`, bug log, chapter map

**Interfaces:**
- Produces: `normalised_vol(vol: pd.Series, window: int = 2500, min_periods: int = 10) -> pd.Series`; `expanding_quantile(values: pd.Series) -> pd.Series` (row *i*: count of earlier rows `< value_i`, divided by `i + 1`; NaN rows → 0 count as the original); `regime_multiplier(quantile: pd.Series) -> pd.Series` (`2 − 1.5 q`; NaN → 1.0); `vol_attenuation(vol: pd.Series, smooth_span: int = 10) -> pd.Series`; `@register("ewmac_vol_regime", choices=…) ewmac_vol_regime(inputs, fast_span: int = 64)` (attenuation applied to the risk-adjusted EWMAC *before* the scalar, then cap); `@register("carry_vol_regime", needs=("carry",)) carry_vol_regime(inputs, span: int, scalar: float | None = None)` (scalar 23 with the regime — not used by the recipe, ported for completeness).

- [ ] **Step 1: Goldens** `13` (globals set as in Global Constraints) and `13@BUG-004+BUG-016`.
- [ ] **Step 2: Bug log** BUG-016 (with evidence: unused `stdev_ann_perc`, docstrings), extend BUG-004.
- [ ] **Step 3: Failing tests** — `test_expanding_quantile_matches_loop` (random series of 500 with 20 NaNs, seed 3, vs a reference copy of the original loop written in the test); `test_vol_regime_runs_fast` (12 000 rows < 2 s); `test_regime_multiplier_bounds` (q 0 → 2, q 1 → 0.5, NaN → 1); `test_attenuation_uses_vol` (BUG-016: attenuation depends only on the vol series — same vol, different prices → same attenuation).
- [ ] **Step 4: Implement** (vectorise the quantile, e.g. a sorted running array with `bisect`/`np.searchsorted`; exact equality with the loop). Config + recipe `13`; regression test: matches `13@BUG-004+BUG-016` and differs from `13` in `forecast__gas`.
- [ ] **Step 5: Run** full tests + regression → PASS. **Step 6: Chapter map.** **Step 7: Commit** `feat(forecasts): volatility-regime attenuation (ch13, fixes BUG-016)`.

### Task 4: Chapter 15 — seasonally adjusted carry

**Files:**
- Modify: `src/afts3/forecasts/rules/carry.py`, `src/afts3/chapters.py` (runner `_run_chapter15`), harnesses, `make_golden.py`, `test_recipes_ch12_24.py`, `tests/unit/test_carry.py`, bug log, chapter map

**Interfaces:**
- Produces in `carry.py`: `NOTIONAL_YEAR = 2001`; `average_seasonal(vol_adjusted_carry: pd.Series) -> pd.Series` (365-day detrend on the calendar-day resample, per-year matrix on notional-year `Timestamp`s — not `datetime.date` — averaged across years with `ewm(com=5)` (BUG-006 open), last row); `shifted_average_seasonal(seasonal: pd.Series, rolls_per_year: float) -> pd.Series` (shift `int(365.25 / rolls_per_year)` days, wrapping); `seasonal_component_on_index(seasonal: pd.Series, index: pd.DatetimeIndex) -> pd.Series`; `seasonally_adjusted_carry(vol_adjusted_carry: pd.Series, rolls_per_year: float, lookahead: bool = True) -> pd.Series` (`lookahead=False`: the seasonal for calendar year Y uses only data before 1 January of Y; NaN until one full prior year exists); `@register("seasonal_carry", needs=("carry",)) seasonal_carry(inputs, span: int = 20, rolls_per_year: float | None = None, lookahead: bool = True, scalar: float | None = None)` (smoothed with `span=` — BUG-004 — ×30, cap; `rolls_per_year` None → catalogue value, else `ValueError` naming the parameter).
- Runner `15`: EUROSTX, `rolls_per_year = 4`; outputs `vol_adjusted_carry`, `average_seasonal`, `shifted_average_seasonal`, `seasonally_adjusted_carry`, `capped_carry`; no stats beyond `extra: {n_days}`.

- [ ] **Step 1: Goldens** `15` and `15@BUG-004` (store the notional-year index as Timestamps; if `reindex(method="ffill")` on `datetime.date` fails under the legacy pandas, apply the minimal harness fix, record it, and append the case to MIG-001).
- [ ] **Step 2: Bug log** — extend BUG-004 (ch15:221), update BUG-006 (decision: open, com kept), BUG-007 (→ kept, causal option, test name).
- [ ] **Step 3: Failing tests** — `test_average_seasonal_recovers_known_pattern` (synthetic carry = sine of day-of-year + noise over 10 years → recovered shape correlates > 0.9); `test_shift_wraps_year`; `test_no_lookahead_option_is_causal` (changing data after 1 Jan of year Y leaves the adjusted series before Y unchanged with `lookahead=False`, and changes it with `True`); `test_seasonal_carry_needs_rolls_per_year`.
- [ ] **Step 4: Implement**, runner, recipe `15` (Recipe with runner, original `chapter15.py`); regression: matches `15@BUG-004`.
- [ ] **Step 5: Run** → PASS. **Step 6: Chapter map** (every `def` incl. the date helpers; `set_year_to_notional_year` etc. may map `merged` into `average_seasonal` with a note). **Step 7: Commit** `feat(forecasts): seasonally adjusted carry (ch15, BUG-007 kept with a causal option)`.

### Task 5: Chapter 16 — strategy allocation

**Files:**
- Create: `src/afts3/portfolio/allocation.py`, `examples/configs/ch16_trend_leg.yaml`, `examples/configs/ch16_carry_leg.yaml`, `tests/unit/test_allocation.py`
- Modify: `chapters.py` (runner `_run_chapter16`), harnesses, `make_golden.py`, `test_recipes_ch12_24.py`, bug log, chapter map

**Interfaces:**
- Produces: `allocation_weight(returns_a: pd.Series, returns_b: pd.Series, risk_target: float, window: int = 256, smooth_span: int = 30, lag: int = 1) -> pd.Series` (`clip(0.5 + (a − b).rolling(window).sum() / risk_target / 2, 0, 1).ewm(span=smooth_span).mean().shift(lag)`; `lag=0` reproduces BUG-020's timing); `allocate_between_strategies(returns_a: pd.Series, returns_b: pd.Series, weight: pd.Series, start_a: float = 0.6, start_b: float = 0.4) -> pd.Series` (`a·start_a·w + b·start_b·(1−w)`, NOTE-009). `AFTS: ch16 · original: chapter16 (__main__)`.
- Runner `16`: runs both leg configs with `run_backtest`; outputs `perc_return_agg_trend`, `perc_return_agg_carry`, `allocation_weight`, `perc_return_allocated`; stats for each leg and the allocated portfolio.

- [ ] **Step 1: Goldens** `16` and `16@BUG-004+BUG-005+BUG-020` (capture the original's `perc_return_aggregated_ewmac/carry`, `smoothed_weighting`, `weighted_portfolio` under the names above).
- [ ] **Step 2: Bug log** BUG-005 (→ fixed), BUG-020, NOTE-009, extend BUG-004.
- [ ] **Step 3: Failing tests** — `test_weight_half_when_equal_returns`; `test_weight_clipped_to_unit_interval`; `test_weight_is_lagged` (a jump in `a` on day t moves the weight first on day t+1 with `lag=1`, on day t with `lag=0`); `test_allocation_hand_values` (w = 0.5, a = 0.01, b = 0.02 → 0.6·0.5·0.01 + 0.4·0.5·0.02 = 0.007).
- [ ] **Step 4: Implement**, leg configs, runner, recipe `16`; regression: matches the fixed variant; differs from `16`.
- [ ] **Step 5: Run** → PASS. **Step 6: Chapter map** (the file has no `def`; map its `__main__` to the runner as the other recipes do). **Step 7: Commit** `feat(portfolio): dynamic strategy allocation (ch16, fixes BUG-005, BUG-020)`.

### Task 6: Chapters 17, 18, 19 — normalised, asset-class and cross-sectional trend

**Files:**
- Create: `src/afts3/forecasts/rules/cross_sectional.py`, `examples/configs/ch17_normalised_trend.yaml`, `ch18_asset_class_trend.yaml`, `ch19_cross_sectional_momentum.yaml`, `tests/unit/test_cross_sectional.py`
- Modify: `rules/prices.py`, `rules/__init__.py`, `chapters.py` (`ORIGINAL_CODES` gains `"EUROSTX": "eurostx", "US2": "us2"`), harnesses (shared BUG-010 FX helper), `make_golden.py`, `test_recipes_ch12_24.py`, `tests/unit/test_prices.py`, bug log, chapter map

**Interfaces:**
- Produces in `prices.py`: `normalised_price(adjusted_price: pd.Series, vol: VolEstimate) -> pd.Series` (`100 × diff / daily price vol`, NaN → 0, cumsum); `asset_class_price(normalised_prices: Mapping[str, pd.Series]) -> pd.Series` (concat, ffill, diff, row mean skipping NaN, cumsum); `relative_price(normalised: pd.Series, class_price: pd.Series) -> pd.Series` (normalised − class price aligned with `align_to_index`; exact zeros → NaN); `@register("normalised_trend") normalised_trend(inputs, fast_span: int = 64)`; `@register("asset_class_trend", needs=("universe",)) asset_class_trend(inputs, fast_span: int = 64)`. In `cross_sectional.py`: `@register("cross_sectional_momentum", needs=("universe",)) cross_sectional_momentum(inputs, fast_span: int = 64)`. All three: EWMAC forecast of the transformed series divided by the instrument's daily **price** vol (BUG-021 open), EWMAC scalars, cap.

- [ ] **Step 1: Goldens** `17`, `18`, `19` (BUG-010 FX workaround for 18, 19).
- [ ] **Step 2: Scale test** for BUG-021 on the three recipes (original only; record numbers); bug-log entry `open`.
- [ ] **Step 3: Failing tests** — `test_normalised_price_hand_values`; `test_asset_class_price_two_members` (mean of normalised returns; a member missing a day contributes 0 after ffill, as the original); `test_relative_prices_antisymmetric_for_two_members`; `test_cross_sectional_single_member_class` (Review Focus).
- [ ] **Step 4: Implement**, configs, recipes; regression: all three match the original.
- [ ] **Step 5: Run** → PASS. **Step 6: Chapter map.** **Step 7: Commit** `feat(forecasts): normalised, asset-class and cross-sectional trend (ch17-19)`.

### Task 7: Chapter 20 — cross-sectional carry

**Files:**
- Modify: `rules/cross_sectional.py`, `chapters.py`, harnesses, `make_golden.py`, `test_recipes_ch12_24.py`, `test_cross_sectional.py`, bug log, chapter map; Create: `examples/configs/ch20_cross_sectional_carry.yaml`

**Interfaces:**
- Produces: `median_class_carry(universe: Universe, code: str, span: int) -> pd.Series`; `@register("cross_sectional_carry", needs=("carry", "universe")) cross_sectional_carry(inputs, span: int = 90, scalar: float | None = None)` (default scalar 50; span forwarded to the median — the original's dropped `span` is an identity at 90, note it in the chapter map). The behaviour (original vs BUG-018 fix) follows the scale test.

- [ ] **Step 1: Goldens** `20`, `20@BUG-004`, `20@BUG-004+BUG-018`.
- [ ] **Step 2: Scale test** for BUG-018 → decision; bug-log entries BUG-017 (runner; logged here because `chapter20.py` owns the runner, effects filled in by Tasks 8–9), BUG-018, extend BUG-004.
- [ ] **Step 3: Failing tests** — `test_cross_sectional_carry_two_members_antisymmetric`; `test_median_class_carry_uses_span`; a test pinning the chosen BUG-018 behaviour on hand values.
- [ ] **Step 4: Implement**, config, recipe; regression against the chosen fixture (and differs from `20`).
- [ ] **Step 5: Run** → PASS. **Step 6: Chapter map** (the runner functions `calculate_*_from_function*` map to `replaced` by the registry/engine). **Step 7: Commit** `feat(forecasts): cross-sectional carry (ch20)`.

### Task 8: Chapters 21, 23, 24 — breakout, acceleration, skew

**Files:**
- Create: `rules/breakout.py`, `rules/accel.py`, `rules/skew.py`, `examples/configs/ch21_breakout.yaml`, `ch23_acceleration.yaml`, `ch24_skew.yaml`, `tests/unit/test_breakout_accel_skew.py`
- Modify: `rules/__init__.py`, `chapters.py`, harnesses, `make_golden.py`, `test_recipes_ch12_24.py`, bug log, chapter map

**Interfaces:**
- Produces: `BREAKOUT_SCALARS = {10: 0.6, 20: 0.67, 40: 0.7, 80: 0.73, 160: 0.74, 320: 0.74}`; `breakout_raw(adjusted_price: pd.Series, horizon: int) -> pd.Series` (`40 × (p − mid) / (max − min)`, rolling `min_periods=1`, then `ewm(span=ceil(horizon / 4))`); `@register("breakout") breakout(inputs, horizon: int = 10, scalar: float | None = None)` (scalar None → table, `ValueError` if horizon not in it; **no rule-level cap**). `@register("accel", choices={"fast_span": EWMAC_SCALARS.keys()}) accel(inputs, fast_span: int, scalar: float)` (uncapped scaled EWMAC minus its value `fast_span` rows earlier, × scalar, cap). `SKEW_SCALARS = {60: 33.3, 120: 37.2, 240: 39.2}`; `skew_raw(adjusted_price, current_price, horizon) -> pd.Series` (`−(diff / current.shift(1)).rolling(horizon).skew()`, `ewm(span=int(horizon / 4), min_periods=1)`); `@register("skew") skew(inputs, horizon: int = 60, scalar: float | None = None)` (cap).

- [ ] **Step 1: Goldens** `21`, `23`, `23@BUG-017`, `24`, `24@BUG-017`.
- [ ] **Step 2: Bug log** — BUG-017 effects for ch23/24, BUG-022.
- [ ] **Step 3: Failing tests** — `test_breakout_at_channel_top_is_plus_20_before_smoothing`; `test_breakout_flat_price_nan_not_inf`; `test_breakout_unknown_horizon_needs_scalar`; `test_accel_hand_values`; `test_accel_requires_scalar` (config validation); `test_skew_sign` (positively skewed returns → negative forecast); `test_scalar_applied_once` (BUG-017: `skew(inputs, horizon=60)` equals `cap(33.3 × skew_raw)`).
- [ ] **Step 4: Implement**, configs, recipes; regression: 21 matches the original; 23, 24 match `@BUG-017` and differ from the originals.
- [ ] **Step 5: Run** → PASS. **Step 6: Chapter map.** **Step 7: Commit** `feat(forecasts): breakout, acceleration and skew (ch21, ch23, ch24, fixes BUG-017)`.

### Task 9: Chapter 22 — value

**Files:**
- Create: `rules/value.py`, `examples/configs/ch22_value.yaml`, `tests/unit/test_value.py`
- Modify: `rules/__init__.py`, `chapters.py`, harnesses, `make_golden.py`, `test_recipes_ch12_24.py`, bug log, chapter map

**Interfaces:**
- Consumes: `normalised_price`, `asset_class_price`, `relative_price` (Task 6).
- Produces: `value_raw(relative_price: pd.Series, horizon_years: int, smooth: int = 32) -> pd.Series` (`−(rp − rp.shift(256 × years)) / (256 × years)`, `ewm(span=smooth, min_periods=1)` — BUG-019); `@register("value", needs=("universe",)) value(inputs, horizon_years: int = 5, smooth: int = 32, scalar: float | None = None)` (default 7.27, applied once — BUG-017; no rule-level cap).

- [ ] **Step 1: Goldens** `22`, `22@BUG-017+BUG-019`. **Step 2: Bug log** BUG-019, BUG-017 effect for ch22.
- [ ] **Step 3: Failing tests** — `test_value_negative_after_outperformance`; `test_value_smoothing_uses_span`; `test_value_scalar_applied_once`.
- [ ] **Step 4: Implement**, config, recipe; regression matches the fixed variant, differs from `22`.
- [ ] **Step 5: Run** → PASS (and `afts3 chapters` lists `12`–`24`). **Step 6: Chapter map**: "Not yet ported" no longer lists `chapter12`–`chapter24`. **Step 7: Commit** `feat(forecasts): value (ch22, fixes BUG-019)`.

### Tasks 10–15: Book notebooks 04.3 and Part V

Each task writes two notebooks (jupytext `.py` + `.ipynb`) and their solutions in `book/` and `book/solutions/`, following spec §10.2 and the style of `book/04_2_combining_trend_and_carry.py` (Where this comes from · Why this matters · Objectives · Intuition · Maths explained · Build it yourself with `TODO` + `check_*` from `book/_checks.py` · The library way · Experiment · Pitfalls · Recap/glossary/further reading). Audience: an inexperienced retail trader; every term defined on first use; 30–60 minutes each; no financial advice; every number quoted is computed in the notebook, not typed. Each task also updates `book/README.md` (index), `book/glossary.md`, and the previous notebook's "Next" pointer. Verify: `uv run pytest --nbmake book/<nn>*.ipynb book/solutions/<nn>*.ipynb` → PASS (use `*.ipynb` globs). Commit `docs(book): add notebooks <a>-<b>`.

| Task | Notebooks | Must cover (and exercise) |
|---|---|---|
| 10 | 04.3 Dynamically allocating between strategies (ch16); 05.1 Adjusted trend (ch12) | 04.3: relative performance, clipping and smoothing a weight, why the weight must be lagged (BUG-020, show both), legs not summing to 1 (NOTE-009); exercise: compute the allocation weight by hand for one year. 05.1: why the fastest trend misbehaves at extremes, double-V and the ×1.25 rescale, FDM trend table (NOTE-010); exercise: implement `double_v` |
| 11 | 05.2 Volatility regimes (ch13); 05.3 Spot trend (ch14) | 05.2: normalised vol, expanding quantile (no look-ahead), attenuation, BUG-016 as a lesson in testing intent; exercise: the quantile on a toy series. 05.3: carry vs spot return, building synthetic spot; exercise: synthetic spot for two carry dates |
| 12 | 05.4 Seasonal carry — and look-ahead bias (ch15); 05.5 Normalised and asset-class trend (ch17–18) | 05.4: seasonal carry, the look-ahead (BUG-007), compare `lookahead=True/False`, BUG-006 open; 05.5: normalising by vol, class prices, BUG-021's scale question with the recorded numbers; exercises: causal seasonal for one year; class price for two instruments |
| 13 | 05.6 Cross-sectional momentum (ch19); 05.7 Cross-sectional carry (ch20) | relative prices, two-member antisymmetry, why cross-sectional bets hedge the market; relative carry and BUG-018's decision with the scale test; exercises: relative price by hand; median class carry |
| 14 | 05.8 Breakout (ch21); 05.9 Value (ch22) | channel position, smoothing, uncapped rules; long-horizon mean reversion, BUG-017/019; exercises: breakout for one horizon; value outperformance |
| 15 | 05.10 Acceleration (ch23); 05.11 Skew (ch24) | change in trend, BUG-022 (open) as a lesson; skew as a risk premium, rolling skew noise; exercises: accel from a scaled EWMAC; rolling skew sign; Part V wrap-up comparing recipes 12–24 Sharpe ratios net of costs (computed) |

### Task 16: Close M3

**Files:** `docs/plan/afts3-v3.0/plan-afts3.md` (status: M3 complete), this plan's status line, `docs/handover/HANDOVER.md` (state, rulings, next step M4), `src/afts3/cli.py` (`afts3 chapters` truncates or wraps titles longer than the column — test `test_chapters_long_titles_do_not_overflow` in `tests/unit/test_cli.py`). The project README is M7's.

- [ ] **Step 1:** failing CLI test → fix → PASS. **Step 2:** docs. **Step 3: Run** `uv run pytest -q && uv run pytest -m regression -q && uv run pytest --nbmake book book/solutions` and the three linters → all green. **Step 4: Commit** `docs: close M3`.
