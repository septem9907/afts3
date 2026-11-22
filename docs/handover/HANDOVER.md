# AFTS3 — Handover

Date: 2026-11-23. Written by Claude Code (Opus 5.5) at the end of milestone M3, for the next agent.
Owner: septem9907. Repository: `/Users/septem9907/Documents/Projects/quantdev/afts3`.

Read this first, then the documents in §2. Everything here is also in git; this file is the map.

---

## 1. Where things stand

| Item | State |
|---|---|
| Branches | `main` = the original Carver code + CSVs exactly as received (commit `09e79fc`) and the intent (`318bcab`). **Never commit to `main`.** `develop` = all refactoring work. Nothing has been merged into `main` — the owner decides that. |
| Milestones | **M0 foundation ✅, M1 core pipeline (ch1–11) ✅, M2 portfolio construction ✅, M3 forecast rules ch12–24 + strategy allocation ch16 ✅.** M4–M7 not started (see §5). |
| Original files ported | 27 of 36 (`chapter1`–`chapter24`, `correlation_estimate`, `chapter4_handcrafting`, `chapter4_static_instrument_selection`). 9 remain — `chapter25*` (3 files), `chapter26`–`chapter30`, `tactic4` — listed under "Not yet ported" in `docs/chapter-map.md`. |
| Tests | 358 passed + 1 strict xfail (`uv run pytest -q`, ~20 s) — unit + traceability + integration; regression (golden masters) 27/27 (`uv run pytest -m regression -q`); whole book 67 notebooks + solutions execute (`uv run pytest --nbmake book book/solutions`, ~4 min); ruff/black/isort clean. One strict `xfail` (`test_all_files_ported`) flips to pass only when every original is ported (M7). |
| Book | Parts 0–IV complete (incl. 04.3) and Part V complete (05.1–05.11, with a Part V wrap-up table in 05.11); each notebook has a solution. Parts VI–IX remain. |
| Bug log | BUG-001…BUG-022, NOTE-001…NOTE-012, MIG-001 — see `docs/bug-log.md` (summary table at the top). |

## 2. Read in this order

1. `/Users/septem9907/Documents/Projects/quantdev/CONSTITUTION.md` and `AGENTS.md` (workspace rules) — then `afts3/AGENTS.md` (project rules; `afts3/CLAUDE.md` imports it).
2. `docs/intent/intent-afts3.md` — the owner's goals and decisions (rev 2, accepted).
3. `docs/spec/spec-afts3.md` — requirements and design. §5 now records the **M3 rule-registry contract** (decided 2026-11-22, see §4 below).
4. `docs/plan/plan-afts3.md` — roadmap of milestones M0–M7 and the per-file porting loop.
5. `docs/plan/plan-m0-foundation.md` … `plan-m3-forecasts.md` — the executed plans (templates for M4+). `plan-m3-forecasts.md` has the recipe table, the bug-log decisions and the **scale test** rule used for open-or-fix decisions.
6. `docs/bug-log.md`, `docs/chapter-map.md` — the two traceability documents the owner studies.
7. `book/README.md` — how the book works and its index.

## 3. How the work is done (keep doing it this way)

**Process (owner's ANT-SDLC):** intent → spec → plan → build → test → review, each stage a committed artifact. For each new milestone: write `docs/plan/plan-mN-<topic>.md` with the superpowers *writing-plans* skill (Global Constraints with exact values, Review Focus, tasks with Files / Interfaces / TDD steps), get the owner's OK, then execute.

**Execution (superpowers *subagent-driven-development*), as the owner set it up for M3:**
- The controller (Opus) orchestrates and owns quality; **Sonnet** subagents implement every task (code *and* book notebooks); **Haiku** subagents make the git commits (implementers never commit — they list their files, Haiku stages exactly those and commits with the given message).
- Per task: brief (skill's `task-brief` script) + shared rules files → implementer → Haiku commit → reviewer (Sonnet; Opus for architecture) on a diff package → fix rounds by the same implementer (resume it with `SendMessage`) → scoped re-review → next task. At the end: one Opus whole-branch review, one fix wave, docs, handover.
- Shared rules files that made dispatches short and consistent live in the (git-ignored) ledger folder while a milestone runs: `implementer-rules.md`, `reviewer-rules.md`, `book-rules.md` (with a "Lessons from earlier reviews" list — every M3 notebook was sent back at least once for tautological/guessable exercise checks, typed numbers, unsourced rationale or imprecise data-edge statements; start M4's book work from that list), `book-reviewer-rules.md`. Copies are kept in `docs/handover/m3-sdd-rules/` (their paths point at the deleted M3 workspace; adapt them for M4).
- Ledger at `.superpowers/sdd/<plan-name>/progress.md` (git-ignored; created with the skill's `sdd-workspace` script). Record every decision as `Ruling: <what> — <why> — <cost if wrong>` and report all rulings to the owner. The M3 workspace was deleted at close; its rulings are in §8.
- Review packages exclude golden fixtures, `.ipynb` and data (they bloat them); `.py` notebook sources are included.
- If a subagent dies on an API rate limit, its partial work stays on disk: resume the same agent with `SendMessage` once the limit resets (happened twice in M3).

**Per-original porting loop** (roadmap): golden fixture from the original → read the original, log suspected bugs **before** fixing → TDD the new functions (docstring `AFTS: chN · original: <file>.<fn>`) → recipe + regression test → chapter-map rows → notebooks + solutions → commit.

**Rules that bite:**
- Commit trailer on every commit: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (whatever model did the work — ruling M0-3).
- Never amend, squash, rebase, stash or force anything without the owner's explicit request (constitution).
- Fix a bug in the original only when its intent is clear; otherwise keep the behaviour and log it `open`. Every deviation cites a bug-log ID. M3 added a pre-registered **scale test** for "is this a scaling bug?" decisions (plan-m3 Global Constraints): mean |forecast| before any cap; a candidate fix is adopted only if it lies in [5, 20] for every instrument while the original is outside for at least one.
- **When you change a public API, run the whole book** (`uv run pytest --nbmake book book/solutions`): M3 Task 1 removed `register(needs_carry=...)` and notebook 04.1 stayed broken until a book task found it.
- GPL-3.0: every module derived from Carver's code starts with exactly `Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.`
- Data licence is unconfirmed (spec §13 C1): keep the repository private.

## 4. Architecture in one page

```
src/afts3/
  constants.py  timeseries.py (align_to_index)  instruments.py (Instrument, InstrumentCatalogue)
  data/         schemas.py, convert.py (CSV→Parquet), repository.py (Protocol), parquet.py (ParquetRepository)
  analytics/    stats.py, returns.py
  risk/         volatility.py (VolEstimate, blended_vol, fixed_vol), sizing.py, turnover.py
  forecasts/    registry.py (register(needs=...), RuleInputs, Universe, RuleEntry, RULE_NEEDS)
                scaling.py (EWMAC_SCALARS, CARRY_SCALAR, FDM_TABLES, cap, get_fdm), combine.py
                rules/ trend.py (ewmac, adjusted_trend, double_v), carry.py (carry, seasonal_carry + seasonal helpers),
                       prices.py (synthetic spot, normalised/asset-class/relative price, spot/normalised/asset-class trend,
                       universe_relative_price), cross_sectional.py (momentum, carry), regime.py (vol regime),
                       breakout.py, value.py, accel.py, skew.py
  trading/      costs.py, buffering.py
  portfolio/    correlation.py, handcrafting.py, selection.py, allocation.py (ch16)
  backtest/     pnl.py, engine.py (staged: prepare_inputs → build_universe → compute_forecasts → compute_positions
                → manage_positions → compute_returns; run_backtest composes them → BacktestResult)
  config/       models.py (StrategyConfig incl. asset_classes, load_config, with_updates)
  chapters.py   (RECIPES 1–24 + named, run_recipe, ChapterResult)   reporting/   cli.py (afts3 …)
examples/configs/ ch04…ch24 YAML recipes (ch16 = two leg configs used by the runner)
tools/           make_golden.py + golden/{harnesses,run_harness,fixture_io}.py
tests/           unit/ integration/ regression/ (test_recipes_ch01_11.py, _portfolio.py, _ch12_24.py) traceability/ fixtures/
legacy/afts_original/   read-only copy of the 36 original scripts
book/            notebooks (jupytext .py + .ipynb pairs), solutions/, _helpers.py, _checks.py, glossary.md
```

**Rule-registry contract (spec §5, M3 decision):**
1. A rule `rule(inputs: RuleInputs, **params) -> pd.Series` returns its per-rule forecast **as the original applies it before combination**: scaled, and capped at ±20 only where the original caps at rule level (breakout, value and cross_sectional_carry are uncapped).
2. Forecast scalars are `scalar: float | None = None` parameters (None → the book's value or table); `accel` requires `scalar`.
3. `needs ⊆ {"carry", "universe"}`; prices, vol and the instrument are always provided.
4. Universe rules get `inputs.code` and `inputs.universe` (`Universe.members`, `Universe.peers(code)`; asset classes from config `asset_classes`, else the catalogue).
5. A forecast on a different index than the instrument's working index is aligned with `align_to_index` (forward-fills interior NaNs); positions, buffering and P&L stay on each instrument's own index (NOTE-011).

Other facts: layering is enforced by `tests/traceability/test_layers.py`; golden masters are generated only by `uv run python tools/make_golden.py <ids…>` (variant ids `<id>@<BUG>[+<BUG>…]` = original with exactly those fixes); `tests/golden.py` has a narrow `unpriced_rows_ok` option (NOTE-011) and the shared "fixed output differs from original" check compares only where both are non-NaN.

## 5. What to do next

**M4 — dynamic optimisation (ch25 + costs/buffering variant) + tactic4; book Part VI.** Write `docs/plan/plan-m4-optimisation.md` first.
- Plug the optimiser into `afts3.backtest.engine.manage_positions(config, inputs, positions)`: it already receives every instrument's unrounded positions plus multiplier, FX, cost, vol and prices. Add a `position_management.method` value (e.g. `dynamic_optimisation`) rather than a new engine.
- Reuse `afts3.portfolio.correlation.covariance_matrices` (annualised fractional-return covariance, labels in input order, NaN rows/cols for assets without data — subset them out). Because `trading` may not import `portfolio`, have `backtest.engine` call `CovarianceList.most_recent_before(date)` and pass plain DataFrames to the optimiser.
- Reintroduce `get_common_index` (dropped in M2's chapter map with that note). Expect EUR data (EUROSTX): the BUG-010 harness helper `_apply_bug_010_workaround` / `_universe_setup` in `tools/golden/harnesses.py` already exists.
- Slow loops are accepted (spec §13 C8) but measure them; M3 kept the full unit + regression run at ~40 s.

**M5 — hourly event simulator (ch26–27; BUG-006's ch26 part is still open); M6 — relative value (ch28–30, BUG-008); M7 — finish** (README, `docs/architecture.md`, chapter map 100%, Part IX, glossary/index, CI). See the roadmap.

## 6. Gotchas learned the hard way

- `pytest --nbmake` on specific notebooks: use `*.ipynb` globs. A `*.py` glob makes pytest import the jupytext sources and hang on `plt.show()`.
- pytest turns `FutureWarning`/`DeprecationWarning`/pandas 4 warnings from `afts3` into errors.
- Never align with exact `reindex(index).ffill()` — use `align_to_index` (BUG-010).
- Carry data is on its own calendar (NOTE-002): carry computations run on carry ∪ price dates, as the original.
- Change configs with `StrategyConfig.with_updates(...)`, never `model_copy(update=...)`.
- Contract columns are nullable `Int64`; cast to `float64` before arithmetic.
- Originals that do not run on modern libraries need harness-side workarounds recorded in `meta.workarounds`; originals that read module globals defined only in `__main__` (ch13, ch20, ch22) get them set on the module by the harness.
- pandas 2 vs 3 can differ in the last digits for rolling statistics (recipe 24's `rolling().skew()` needs rtol 1e-7, documented).
- Book exercises: a check must not recompute the expression the prompt dictates, must not be a guessable True/False, and must not reveal the answer in its message; every number in prose must be computed in the notebook; separate "what the code does (measured)" from "a plausible reason" unless the original's own comments say why (grep the original first).
- Plans written by the controller contained slips (M1 arithmetic; M3 plan: the five EWMAC-family rules' interfaces omitted the `scalar` parameter that the plan's own decision required — fixed in the final wave). Implementers and reviewers were right to check the plan against the spec.
- The source data has quality problems worth teaching, not hiding: NOTE-003/006 (ETHANOL), NOTE-007, NOTE-012 (synthetic spot and NaN carry rows), different start dates within an asset class (relative prices sum to a constant, not zero, in levels).

## 7. Open decisions for the owner

1. Data licence / whether the repo may ever be public (spec §13 C1).
2. VIX modelled as one instrument `VIX` with series `VIX_C1..C3` (spec §13 C5) — confirmed implicitly by usage, never explicitly.
3. BUG-011 (`open`): recipe 1 divides day-t P&L by day-t notional — needs the book text to decide.
4. BUG-006 (`open`): intended smoothing for `ewm(5)` in ch15 (kept `com=5`) and ch26.
5. **New in M3, all `open` with evidence in the bug log — the book text would settle them:**
   - BUG-018: ch20 relative carry scales already-scaled, capped carry forecasts by 50 (forecasts saturate; the obvious fix failed the pre-registered scale test at 4.16 < 5 for the equities, so the original is kept).
   - BUG-021: ch17–19 normalised-price trend is divided by the instrument's price-point vol (forecast size depends on price level; mean |forecast| 135 to ~17 900 before the cap). Intended normaliser not evidenced.
   - BUG-022: ch23 has two acceleration rules with span 16 (8 was probably meant for the first).
6. BUG-007 is `kept` as a teaching example: `seasonal_carry` defaults to `lookahead=True` (the original's full-sample seasonal); `lookahead=False` is the causal option. Confirm the default.
7. When/if to merge `develop` into `main` (the owner's rule: `main` holds only the original code).
8. CI provider (spec §11.3; GitHub Actions planned in M7 once a remote exists).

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

## 9. Deferred minor findings worth knowing

Reviewed and judged safe to defer; revisit when the named milestone touches the code.

- **Book polish (M7):** 05.1 could reference `get_fdm(5, "trend")` instead of typing 1.19 and explain why an in-sample FDM estimate runs high; 05.9 Ex 2's answer is also visible in a printed table (instruction-only guard); 05.2's intent_corr check message is fine but terse; glossary sort convention for hyphenated terms (Forward-fill/Forward move, Risk-adjusted/Risk target) not stated; "Paper trade first" house phrase.
- **Code (when touched):** `regime_multiplier`'s NaN branch is unreachable through `vol_attenuation` (documented); timing tests use absolute wall-clock bounds (generous); `seasonally_adjusted_carry(lookahead=False)` returns sorted order for unsorted input; `_run_chapter15` repeats the `seasonal_carry` smoothing inline to expose intermediates; cross-sectional rules recompute peer transforms per instrument (O(N²), fine for N ≤ 4 — revisit for wide universes).
- **Tests that could be stronger:** a unit test with a late-starting class member (goldens 18/19 cover it); value's "scalar applied once" oracle reuses the rule's building blocks.
- **From M2, still open:** `cluster_in_two` and other public functions raise generic errors on <3 assets / empty input; report table cell formatting raises on bool/Timestamp values; broad `KeyError` catch in the CLI; `correlation_at_date` is quadratic over dates (M4: switch to `searchsorted` if called per day); `diversification_multiplier` returns NaN/≤0 for malformed matrices (guard if M4 estimates IDMs); harness monkeypatches are not restored (safe: one subprocess per id); `make_golden` assumes a local `main` branch; packaging: `CONFIG_DIR` and the data root resolve from the source checkout.
