# AFTS3 — Handover

Date: 2026-11-25. Written by Claude Code (Opus 5.5 controller, drafted with Sonnet 5.5) at the end of milestone M4, for the next agent.
Owner: septem9907. Repository: `/Users/septem9907/Documents/Projects/quantdev/afts3`.

Read this first, then the documents in §2. Everything here is also in git; this file is the map.

---

## 1. Where things stand

| Item | State |
|---|---|
| Branches | `main` = the original Carver code + CSVs exactly as received (commit `09e79fc`) and the intent (`318bcab`). **Never commit to `main`.** `develop` = all refactoring work. Nothing has been merged into `main` — the owner decides that. There is no git remote: work in this checkout or in a clone of it. |
| Milestones | **M0 foundation ✅, M1 core pipeline (ch1–11) ✅, M2 portfolio construction ✅, M3 forecast rules ch12–24 + strategy allocation ch16 ✅, M4 dynamic optimisation (ch25, costs/buffering variant) + tactic4 ✅ (2026-11-25).** M5–M7 not started (see §5). |
| Original files ported | 31 of 36 (all but `chapter26`–`chapter30`, listed under "Not yet ported" in `docs/chapter-map.md`). |
| Tests | 461 passed + 1 strict xfail (`uv run pytest -q`, ~45 s) — unit + traceability + integration + regression; regression (golden masters) 36/36 (`uv run pytest -m regression -q`, ~25 s); whole book 37 notebooks + 37 solutions + the template (75 items) execute (`uv run pytest --nbmake book book/solutions`); ruff/black/isort clean at close; the whole book run took 4:45 on the final tree. One strict `xfail` (`test_all_files_ported`) flips to pass only when every original is ported (M7). |
| Book | Parts 0–VI complete (Part VI = 06.1–06.4 with a wrap-up table in 06.4); each notebook has a solution. Parts VII–IX remain. |
| Bug log | BUG-001…BUG-026, NOTE-001…NOTE-019, MIG-001 — see `docs/bug-log.md` (summary table at the top). |

## 2. Read in this order

1. `/Users/septem9907/Documents/Projects/quantdev/CONSTITUTION.md` and `AGENTS.md` (workspace rules) — then `afts3/AGENTS.md` (project rules; `afts3/CLAUDE.md` imports it).
2. `docs/intent/intent-afts3.md` — the owner's goals and decisions (rev 2, accepted).
3. `docs/spec/spec-afts3.md` — requirements and design. §5 records the **M3 rule-registry contract** (see §4 below); §3.2 and §5 describe the event simulator M5 builds.
4. `docs/plan/plan-afts3.md` — roadmap of milestones M0–M7 and the per-file porting loop.
5. `docs/plan/plan-m0-foundation.md` … `plan-m4-optimisation.md` — the executed plans (templates for M5+). `plan-m3-forecasts.md` has the recipe table and the **scale test**; `plan-m4-optimisation.md` has what the originals do (measured), the optimiser design and the book task table.
6. `docs/bug-log.md`, `docs/chapter-map.md` — the two traceability documents the owner studies.
7. `book/README.md` — how the book works and its index.

## 3. How the work is done (keep doing it this way)

**Process (owner's ANT-SDLC):** intent → spec → plan → build → test → review, each stage a committed artifact. For each new milestone: write `docs/plan/plan-mN-<topic>.md` with the superpowers *writing-plans* skill (Global Constraints with exact values, Review Focus, tasks with Files / Interfaces / TDD steps), get the owner's OK, then execute.

**Execution (superpowers *subagent-driven-development*), as the owner set it up for M3 and M4:**
- The controller (Opus) orchestrates and owns quality; **Sonnet** subagents implement every task (code *and* book notebooks); **Haiku** subagents make the git commits (implementers never commit — they list their files, Haiku stages exactly those and commits with the given message). In M4 the owner explicitly authorised Haiku local commits after the auto-mode classifier denied one subagent commit: if a commit is denied, ask the owner; never work around it. **That approval covered M4 only:** ask the owner before the first M5 commit.
- Per task: brief (skill's `task-brief` script) + shared rules files → implementer → Haiku commit → reviewer on a diff package → fix rounds by the same implementer (resume it with `SendMessage`) → scoped re-review → next task. At the end: one Opus whole-branch review, one fix wave, docs, handover.
- Reviewer choice that worked in M4: **Opus** for the engine task and the whole-branch review (both found inherited silent bugs — BUG-025 liquidates and rebuys over a data gap; BUG-026 freezes the portfolio — that Sonnet reviews of the pure functions had passed); **Sonnet** for book reviewers; **Haiku** for small scoped re-reviews.
- When RED evidence is missing (tests and code written in one pass), require **mutation evidence** in the fix round: break the code, show the test fails. Run mutations under a timeout (`perl -e 'alarm 60; exec @ARGV' …`) and leave no background shells: an infinite-loop mutation left an orphan pytest in M4 that had to be killed.
- Book reviewers **execute the notebooks in scratch copies** (not only read them). A reviewer and the next task's writer can run in parallel when their files are disjoint (M3 and M4 both did; commit with explicit file lists).
- Shared rules files that made dispatches short and consistent: `implementer-rules.md`, `reviewer-rules.md`, `book-rules.md`, `book-reviewer-rules.md`, each with a "Lessons" section from the M3–M4 reviews, plus `review-package.sh`. They are in `docs/handover/m4-sdd-rules/`; its `README.md` says how to copy them into the new milestone's workspace (`<WS>`) and how to extract `context.md` from the plan.
- Ledger at `.superpowers/sdd/<plan-name>/progress.md` (git-ignored; created with the skill's `sdd-workspace` script). Record every decision as `Ruling: <what> — <why> — <cost if wrong>` and report all rulings to the owner. The M4 workspace is deleted at close; its rulings are in §8.
- Review packages exclude golden fixtures, `.ipynb` and data (they bloat them); `.py` notebook sources are included.
- If a subagent dies on an API rate limit, its partial work stays on disk: resume the same agent with `SendMessage` once the limit resets (M3 twice; M4 during the Task 7 re-review and the Opus final review).

**Per-original porting loop** (roadmap): golden fixture from the original → read the original, log suspected bugs **before** fixing → TDD the new functions (docstring `AFTS: chN · original: <file>.<fn>`) → recipe + regression test → chapter-map rows → notebooks + solutions → commit.

**Rules that bite:**
- Commit trailer on every commit: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (whatever model did the work — ruling M0-3).
- Never amend, squash, rebase, stash or force anything without the owner's explicit request (constitution).
- Fix a bug in the original only when its intent is clear; otherwise keep the behaviour and log it `open`. Every deviation cites a bug-log ID. The pre-registered **scale test** (plan-m3 Global Constraints) decides "is this a scaling bug?": mean |forecast| before any cap; a candidate fix is adopted only if it lies in [5, 20] for every instrument while the original is outside for at least one.
- **When you change a public API, run the whole book** (`uv run pytest --nbmake book book/solutions`): M3 Task 1 removed `register(needs_carry=...)` and notebook 04.1 stayed broken until a book task found it.
- GPL-3.0: every module derived from Carver's code starts with exactly `Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.`
- Data licence is unconfirmed (spec §13 C1): keep the repository private.

## 4. Architecture in one page

```
src/afts3/
  constants.py  timeseries.py (align_to_index, values_before)  instruments.py (Instrument, InstrumentCatalogue)
  data/         schemas.py, convert.py (CSV→Parquet), repository.py (Protocol), parquet.py (ParquetRepository)
  analytics/    stats.py, returns.py
  risk/         volatility.py (VolEstimate, blended_vol, fixed_vol), sizing.py (incl. weight_per_contract), turnover.py
  forecasts/    registry.py (register(needs=...), RuleInputs, Universe, RuleEntry, RULE_NEEDS)
                scaling.py (EWMAC_SCALARS, CARRY_SCALAR, FDM_TABLES, cap, get_fdm), combine.py
                rules/ trend.py, carry.py, prices.py, cross_sectional.py, regime.py, breakout.py, value.py, accel.py, skew.py
  trading/      costs.py, buffering.py, optimisation.py (pure: OptimisationInputs, tracking_error, cost_penalty, greedy_weights,
                buffer_adjustment_factor, buffered_weights, optimise_positions, optimise_position_path)
  portfolio/    correlation.py (+ common_index), handcrafting.py, selection.py, allocation.py (ch16), risk.py (position_weights, portfolio_risk)
  backtest/     pnl.py, engine.py (staged: prepare_inputs → build_universe → compute_forecasts → compute_positions
                → manage_positions → compute_returns; run_backtest composes them → BacktestResult)
  config/       models.py (StrategyConfig incl. asset_classes and round_positions, PositionManagement, load_config, with_updates)
  chapters.py   (RECIPES 1–25 + named, run_recipe, ChapterResult)   reporting/   cli.py (afts3 …)
examples/configs/ ch04…ch25 YAML recipes (ch16 = two leg configs; ch25_dynamic_optimisation, ch25_costs_and_buffering, tactic4)
tools/           make_golden.py + golden/{harnesses,run_harness,fixture_io}.py
tests/           unit/ integration/ regression/ (test_recipes_ch01_11.py, _portfolio.py, _ch12_24.py, _ch25.py) traceability/ fixtures/
legacy/afts_original/   read-only copy of the 36 original scripts
book/            notebooks (jupytext .py + .ipynb pairs), solutions/, _helpers.py, _checks.py, glossary.md
```

**Rule-registry contract (spec §5, M3 decision):**
1. A rule `rule(inputs: RuleInputs, **params) -> pd.Series` returns its per-rule forecast **as the original applies it before combination**: scaled, and capped at ±20 only where the original caps at rule level (breakout, value and cross_sectional_carry are uncapped).
2. Forecast scalars are `scalar: float | None = None` parameters (None → the book's value or table); `accel` requires `scalar`.
3. `needs ⊆ {"carry", "universe"}`; prices, vol and the instrument are always provided.
4. Universe rules get `inputs.code` and `inputs.universe` (`Universe.members`, `Universe.peers(code)`; asset classes from config `asset_classes`, else the catalogue).
5. A forecast on a different index than the instrument's working index is aligned with `align_to_index` (forward-fills interior NaNs); positions, buffering and P&L stay on each instrument's own index (NOTE-011).

**M4 optimisation contract:**
1. `position_management.method = "dynamic_optimisation"` (fields `cost_multiplier`, `tracking_error_buffer`, both 0 = the plain chapter 25 greedy search) runs the engine's `_optimise` inside `manage_positions`; `StrategyConfig.round_positions` rounds any method's output to whole contracts. The pure module `trading.optimisation` receives plain series/DataFrames and a covariance lookup; only `backtest.engine` imports `portfolio.correlation` (`trading` may not).
2. Positions under the optimiser live on the **common index** of all instruments (`portfolio.correlation.common_index`), not on each instrument's own calendar (NOTE-014); contrast NOTE-011 above.
3. Data rules of the optimiser: every input is read **strictly before** the date (`timeseries.values_before`); NaNs are dropped per input (BUG-025: interior gaps keep the last known value); a missing pair correlation between two assets with data is 0 (BUG-026); a direct NaN pair in the pure functions raises `ValueError`; non-finite optimal/price/FX/cost means "without data"; unit costs are zero when `cost_multiplier` is 0.
4. Recipes `25` (plain), `25-costs-buffering` and `tactic4` (chapter 11 backtest of SP500 and US10 plus `portfolio.risk`: position weights and expected portfolio risk from the same covariances; the risk calculation is the port's own, NOTE-018).

Other facts: layering is enforced by `tests/traceability/test_layers.py`; golden masters are generated only by `uv run python tools/make_golden.py <id…>` (variant ids `<id>@<BUG>[+<BUG>…]` = original with exactly those fixes); `tests/golden.py` has a narrow `unpriced_rows_ok` option (NOTE-011) and the shared "fixed output differs from original" check compares only where both are non-NaN. Recipe 25-costs-buffering skips `quant_ratio_upper` for aggregate, sp500 and us2 in the golden compare (NOTE-019).

## 5. What to do next

**M5 — hourly event simulator (ch26–27); book Part VII.** Write `docs/plan/plan-m5-fast.md` first (the roadmap row names this file).
- Scope from the roadmap and spec: FR-13 (market/limit orders, tick-size rounding, fills, P&L from trades; mean-reversion strategy and its overlay variant with trend sign and vol attenuation), the mean-reversion forecast of FR-06 (ch26). Spec §3.2 puts the simulator in `backtest/event` (`orders.py`: `OrderType`, `Order`, `ListOfOrders`, `Trade`) and the forecast in `forecasts/rules/mean_reversion.py`; spec §5 says the event types are kept close to the original. Read spec §3.2, §5 and §10.3 Part VII before planning.
- Originals: `chapter26.py`, `chapter27.py` (ch27 builds overlays on the ch26 strategy). Both `__main__` blocks run **sp500 only**, although their dicts list three instruments: capital 100 000, IDM 1.4, weight 0.5, commission 0.6, spread and tick 0.25. Hourly prices: `repo.hourly_prices(code)` for `SP500_micro`, `US10` and `US2` (2013-10 to 2022-11, stamps such as 20:00, no NaNs or duplicates); daily prices are stamped at midnight and SP500/US10 end on 2022-09-30.
- **The originals do not run as written** (checked 2026-11-26, Python 3.12, pandas 2.3; log these before porting):
  1. `pd_readcsv` parses dates with `%Y-%m-%d`, so every `*_hourly.csv` raises `ValueError` (ch26 and ch27). Harness workaround, as for BUG-010.
  2. With that patched, `chapter26.py:274` raises `TypeError`: `float()` of a one-element array (the hourly prices are a DataFrame), under current numpy. With numpy < 2 it runs in about 21 s. Prefer a harness-side fix (squeeze the hourly prices) over pinning numpy for all goldens.
  3. `chapter27.py:257` passes `current_prices=` to a function without that parameter (the class of BUG-003), and `chapter27.py:48` passes `current_price=` to `calculate_forecast_for_ewmac`, which has none. I stopped there; more may follow.
- **Suspected look-ahead in ch26 (and ch27), not yet proven:** `calculate_equilibrium` and `calculate_sigma_p` forward-fill daily series, stamped at midnight, onto the same day's hourly bars, and `average_position_daily`, the EWMAC and the attenuation are read strictly before the bar, which also includes that day's midnight row. The daily price looks like an end-of-day value: for `SP500_micro` the median gap between the daily price and that day's last hourly price is 3.19, against 7.00 to the first (US10 0.023 against 0.125; US2 0.004 against 0.017). If so, orders during day *t* use day *t*'s close. Test it (lag the daily series one day and compare) before deciding the bug-log status.
- **Fill timing to check:** `calculate_trades_for_instrument` reads the price strictly before `relevant_date` (the previous bar) and stamps the fill `relevant_date`.
- Reuse: `timeseries.values_before` (the original's `get_row_of_series_before_date`), `regime.vol_attenuation` (ch27 passes a vol series to `get_attenuation`, so BUG-016 does not affect it), `trend` EWMAC, `trading.costs`.
- **BUG-006's chapter 26 part is still open** (`chapter26.py:471`, `ewm(5)` passes 5 as `com`; ch15's `com=5` was kept): log suspected bugs before fixing and decide it in the plan, with evidence.
- Goldens first (per-original loop): generate the fixtures for the ch26/27 recipes from `main` before writing code.
- Slow Python loops are accepted (spec §13 C8): measure the simulator's run time and say it in the plan; M4's greedy optimiser took about 5 s per recipe.
- The M4 lessons carry over: read the plan against the spec, log before fixing, mutation evidence if RED is missing, ask the reviewer to try malformed and NaN-containing inputs (both M4 silent bugs were found that way).

**M6 — relative value (ch28–30, BUG-008); M7 — finish** (README, whose recipe list still stops at chapter 11, `docs/architecture.md`, chapter map 100%, Part IX, glossary/index, CI). See the roadmap.

## 6. Gotchas learned the hard way

- `pytest --nbmake` on specific notebooks: use `*.ipynb` globs. A `*.py` glob makes pytest import the jupytext sources and hang on `plt.show()`.
- pytest turns `FutureWarning`/`DeprecationWarning`/pandas 4 warnings from `afts3` into errors.
- Never align with exact `reindex(index).ffill()` — use `align_to_index` (BUG-010).
- Carry data is on its own calendar (NOTE-002): carry computations run on carry ∪ price dates, as the original.
- Change configs with `StrategyConfig.with_updates(...)`, never `model_copy(update=...)`.
- Contract columns are nullable `Int64`; cast to `float64` before arithmetic.
- Originals that do not run on modern libraries need harness-side workarounds recorded in `meta.workarounds`; originals that read module globals defined only in `__main__` (ch13, ch20, ch22) get them set on the module by the harness.
- pandas 2 vs 3 can differ in the last digits for rolling statistics (recipe 24's `rolling().skew()` needs rtol 1e-7, documented).
- Greedy optimiser run time grows with the number of contracts (steps) and with the number of instruments; test with few instruments and a short sample, and measure before widening.
- `quant_ratio_*` statistics are sensitive to float dust: the original's ~1e-19 returns are not exact zeros (NOTE-019). Round to whole contracts or skip such a statistic in a golden compare, with a dust-free test.
- Optimised positions are on the common index; compare them with unrounded or rounded positions only after `reindex` to one index, and compare Sharpe ratios and risk on a **common sample** (NOTE-017: the unrounded run starts in 1982, the optimised in 2000).
- `covariance_from_correlation` is elementwise (BUG-026); never write `np.diag(s) @ m @ np.diag(s)` with NaN in `m`, one NaN spreads to the whole matrix.
- `nbstripout` is not installed, although spec §12 lists it in the dev group (it is not in `pyproject.toml`): notebook outputs are checked by `grep` and the book-hygiene test, not stripped automatically. Add it or amend the spec in M7.
- Book exercises: a check must not recompute the expression the prompt dictates, must not be a guessable True/False, and must not reveal the answer in its message; every number in prose must be computed in the notebook; separate "what the code does (measured)" from "a plausible reason" unless the original's own comments say why (grep the original first).
- Plans written by the controller contained slips (M1 arithmetic; M3 interfaces omitting `scalar`). Implementers and reviewers were right to check the plan against the spec.
- The source data has quality problems worth teaching, not hiding: NOTE-003/006 (ETHANOL), NOTE-007, NOTE-012 (synthetic spot and NaN carry rows), different start dates within an asset class (relative prices sum to a constant, not zero, in levels), an instrument that ends before another starts (BUG-026).

## 7. Open decisions for the owner

1. Data licence / whether the repo may ever be public (spec §13 C1).
2. VIX modelled as one instrument `VIX` with series `VIX_C1..C3` (spec §13 C5) — confirmed implicitly by usage, never explicitly.
3. BUG-011 (`open`): recipe 1 divides day-t P&L by day-t notional — needs the book text to decide.
4. BUG-006 (`open`): intended smoothing for `ewm(5)` in ch15 (kept `com=5`) and ch26 (M5 decides).
5. From M3, all `open` with evidence in the bug log — the book text would settle them:
   - BUG-018: ch20 relative carry scales already-scaled, capped carry forecasts by 50 (the obvious fix failed the pre-registered scale test at 4.16 < 5 for the equities, so the original is kept).
   - BUG-021: ch17–19 normalised-price trend is divided by the instrument's price-point vol (forecast size depends on price level). Intended normaliser not evidenced.
   - BUG-022: ch23 has two acceleration rules with span 16 (8 was probably meant for the first).
6. BUG-007 is `kept` as a teaching example: `seasonal_carry` defaults to `lookahead=True`; `lookahead=False` is the causal option. Confirm the default.
7. **New in M4:**
   - NOTE-015 (`kept`): the optimiser's cost penalty uses costs deflated by the final vol, so in the cost variant look-ahead reaches trading decisions. Keep it, or offer a causal option as BUG-007 does?
   - NOTE-018 (`deviation (port design)`): the risk calculation of tactic 4 is the port's own, because the original stops before any. Replace it if the book's method is available.
   - `StrategyConfig.round_positions` defaults to `False`: should recipes that teach small capital (and the engine default) round to whole contracts?
8. When/if to merge `develop` into `main` (the owner's rule: `main` holds only the original code).
9. CI provider (spec §11.3; GitHub Actions planned in M7 once a remote exists).

## 8. Decisions made on the owner's behalf (rulings)

Each line: decision — cost if it is wrong. All were reported to the owner when made.

**M0 (foundation)**
1. Work directly on `develop` (no extra worktree) — none.
2. Carry schema keeps optional `forward`/`forward_contract` columns — two unused columns.
3. Commit trailer always "Claude Opus 5.5" whatever model did the work — cosmetic.
4. Kept extra solutions for 00.1/00.4 — two small files.
5. One alignment helper `afts3.timeseries.align_to_index` (union, forward-fill, select) — one module to move.
6. `date` stamps normalised to midnight in the converter (BUG-010) — EUR results differ from a frozen-FX run of the original.
7. Carry data kept as-is; carry computed on carry ∪ price dates (NOTE-002) — regression would show any mismatch.
8. Chapter-map vocabulary gained `replaced` — one word.
9. `ParquetRepository` in `afts3.data.parquet` (spec §3.2) — import churn.

**M1 (core pipeline)**
10. Plan amendments made by the controller as plan edits — none.
11. Engine tests build expected FX with `align_to_index` — none.
12. Version-import layer fix only if needed — a red test, visible.
13. Plan arithmetic slips corrected (minimum capital 64 000; rounding fixture 1.4 → 1.7) — none; the original formula wins.
14. No squashing/amending (constitution) — one non-bisectable commit (`92a6b33`), one Haiku trailer (`b027be2`).
15. `config` sits below `backtest`; engine takes `StrategyConfig` — layer-table edit.
16. BUG-011 kept and logged `open` — recipe 1 statistics understated but documented.
17. `risk_target` constrained to (0, 1] — a >100% target needs a code change.
18. Rule parameters validated from annotations + registry `choices` — small registry change before M3.
19. `StrategyConfig.with_updates` replaces `model_copy(update=…)` — one helper.
20. Unbuffered carry holds the last position over carry-only dates (NOTE-005) — slightly different from dropping those days.
21. Registry/engine redesign deferred to M3's first task — M2 code might need small rework.

**M2 (portfolio construction)**
22. Extra recipe `correlation` so `correlation_estimate.py` can be ported and traced now — one more recipe.
23. `get_common_index` mapped `dropped` with a note to reintroduce it in M4 — M4 must add it.
24. A Task 8 Important (IDM wording) folded into the final fix wave instead of its own round — none.
25. `static_selection` stops when no candidates remain; `select_first_instrument` raises a clear `ValueError` (BUG-015) — learners see an error message instead of a numpy traceback.
26. `covariance_matrices` requires annualised percentage-return vols — callers with price-unit vols must convert.
27. `make_golden --all` covers the M2 ids and all variant ids — longer `--all` run.

**M3 (forecast rules ch12–24, allocation ch16)**
28. Registry contract: rules return scaled per-rule forecasts (capped only where the original caps), scalars as parameters, `needs` ⊆ {carry, universe}, a `Universe` of all instruments, staged engine (spec §5 decision; owner approved the plan) — a central scalar/cap step would need a rewrite of every rule.
29. Bug resolutions per the approved plan: fixed BUG-005 (ch16 `ewm(30)` → span), BUG-016 (ch13 regime measured on vol), BUG-017 (ch20 runner scales twice), BUG-019 (ch22 `ewm(smooth)` → span), BUG-020 (ch16 weight lagged one day); BUG-007 kept with a causal option; BUG-018/021/022 decided by evidence and left `open` — results of recipes 13, 15, 16, 20, 22–24 differ from the originals as logged (Sharpe before/after in the bug log).
30. Plan executed on `develop` without a worktree, as M0–M2 — none.
31. `rolls_per_year` accepts a number (int or float) in configs — one annotation.
32. Vol-regime quantile uses bisect/insort (exact, 0.13 s for 48k rows) instead of a Fenwick tree — readability over asymptotics; very long series (≫100k rows) would be slower.
33. `seasonal_carry(lookahead=False)` is NaN until the first 1 January after a complete notional year of detrended data (2–3 years) — stricter than "one prior year"; documented.
34. Universe recipes: buffered positions exist only on each instrument's own price dates (the original also holds them on other class members' dates); forecasts, positions, returns and stats identical — logged NOTE-011 ("deviation (port design)"); the golden compare skips only those unpriced rows.
35. Recipe 24 regression tolerance rtol 1e-7 (pandas 2 vs 3 rolling skew) — documented per spec §11.2.
36. Notebook 04.1's `register(needs_carry=...)` fixed inside a book task when found — none.
37. Some reviews ran in parallel with the next writer on disjoint files, committed with explicit file lists — none observed.
38. Final wave: `scalar` parameter added to `spot_trend`, `normalised_trend`, `asset_class_trend`, `cross_sectional_momentum`, `ewmac_vol_regime` (spec §5 decision binding over the plan's interfaces) — five signature additions, goldens unchanged.
39. Fixture provenance (`meta.json` workaround text) regenerated with `make_golden` after correcting the harness strings; only `meta.json` files changed — none (provenance text only; fixtures 12, 13@BUG-004+BUG-016, 16@BUG-004+BUG-005+BUG-020, 20@BUG-004, 20@BUG-004+BUG-018).
40. Task 1 review minors fixed in an extra polish round; other review minors parked and fixed together in Task 16 — none.

**M4 (dynamic optimisation, ch25 and tactic 4)**
41. No extra worktree (owner's convention, as 1 and 30) — none.
42. Sonnet implementers and Haiku committers for every task (owner instruction) — none.
43. In Task 1 BUG-023/024 are logged `confirmed` with the planned fix location; Task 2 switches them to `fixed` once tests exist, so no fix is claimed before it lands — none.
44. `optimise_positions` treats a NaN unit cost as "no data", as the original does (`has_costs`); the engine passes 0 when there is no cost and `cost_multiplier` is 0 — none.
45. No tolerance change in Task 4: the float dust (2.3e-14) is below the helper's atol (1e-12), so a golden mismatch would show loudly — a silent mismatch would be a test-helper change.
46. Non-finite optimal position, price, FX or cost counts as "without data"; a bad capital, multiplier, previous position, label set or off-diagonal covariance raises `ValueError` — stricter than the original for malformed inputs, because a silent liquidation is BUG-023's failure class.
47. An interior NaN price, FX or optimal position is fixed as BUG-025: the engine reads the last known value (`dropna`), as chapter 8 forward-fills; recipes are unaffected — an instrument with a long interior gap keeps its last target, like one whose data has ended.
48. `cost_multiplier` 0 gives zero unit costs always (costs play no role) — drops the original's `has_costs` condition in that case; no effect on the recipes.
49. `quant_ratio_upper` is skipped in the golden compare of `25-costs-buffering` (aggregate, sp500, us2), with a dust-free test instead (NOTE-019): the port is right, the original's ~1e-19 dust returns are not exact zeros — a learner comparing statistics meets the note.
50. Book 06.2: `ffill().fillna(0)` before `diff` when counting trades; plain `fillna(0)` would invent trades on unpriced rows — none.
51. A missing correlation between two assets that both have data is the shrinkage prior 0 (BUG-026): the author's own prior, the portfolio stays tradeable, all goldens unchanged — a pair with real but unmeasured correlation is treated as uncorrelated for its first weeks.
52. The engine path no longer reaches the NaN off-diagonal `ValueError` (a consequence of 51); the pure functions keep it — none.
53. `portfolio_risk` gives NaN for a held position before the first covariance fit (never the later matrix) and raises for an infinite weight, an empty covariance list or a variance below −1e-12 — stricter than `most_recent_before`'s fallback, which the optimiser keeps as the original has it.

Process decision of the owner, 2026-11-25: Haiku agents may make the M4 commits on `develop` (local `add`/`commit` only; no push, amend, stash or `main`). The auto-mode permission classifier had denied one subagent commit; the controller asked the owner and did not work around it.

## 9. Deferred minor findings worth knowing

Reviewed and judged safe to defer; revisit when the named milestone touches the code.

- **Book polish (M7):** 05.1 could reference `get_fdm(5, "trend")` instead of typing 1.19 and explain why an in-sample FDM estimate runs high; 05.9 Ex 2's answer is also visible in a printed table (instruction-only guard); 05.2's intent_corr check message is fine but terse; glossary sort convention for hyphenated terms not stated; "Paper trade first" house phrase; Part VI notebooks (06.1–06.4) had their polish items fixed in review rounds, but a read-through for length and long lines is still worth doing.
- **Code (when touched):** `regime_multiplier`'s NaN branch is unreachable through `vol_attenuation` (documented); timing tests use absolute wall-clock bounds (generous); `seasonally_adjusted_carry(lookahead=False)` returns sorted order for unsorted input; `_run_chapter15` repeats the `seasonal_carry` smoothing inline; cross-sectional rules recompute peer transforms per instrument (O(N²), fine for N ≤ 4); `optimise_position_path` is a pure Python loop over dates (speed: revisit if M5/M6 or a wide universe need it).
- **Tests that could be stronger:** a unit test with a late-starting class member (goldens 18/19 cover it); value's "scalar applied once" oracle reuses the rule's building blocks; `/ per_contract` in the optimiser is covered by one test.
- **From M2, still open:** `cluster_in_two` and other public functions raise generic errors on <3 assets / empty input; report table cell formatting raises on bool/Timestamp values; broad `KeyError` catch in the CLI; `correlation_at_date` runs per fit date (M4 used `searchsorted` for the vol lookup only; the correlation lookup is fine at the current sizes); `diversification_multiplier` returns NaN/≤0 for malformed matrices (guard if an IDM is ever estimated); harness monkeypatches are not restored (safe: one subprocess per id); `make_golden` assumes a local `main` branch; packaging: `CONFIG_DIR` and the data root resolve from the source checkout.
