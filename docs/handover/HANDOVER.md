# AFTS3 — Handover

Date: 2026-11-22. Written by Claude Code (Opus 5.5) at the end of milestone M2, for the next agent.
Owner: septem9907. Repository: `/Users/septem9907/Documents/Projects/quantdev/afts3`.

Read this first, then the documents in §2. Everything here is also in git; this file is the map.

---

## 1. Where things stand

| Item | State |
|---|---|
| Branches | `main` = the original Carver code + CSVs exactly as received (commit `09e79fc`) and the intent (`318bcab`). **Never commit to `main`.** `develop` = all refactoring work. Nothing has been merged into `main` — the owner decides that. |
| Milestones | **M0 foundation ✅, M1 core pipeline (ch1–11) ✅, M2 portfolio construction ✅.** M3–M7 not started (see §5). |
| Original files ported | 14 of 36 (`chapter1`–`chapter11`, `correlation_estimate`, `chapter4_handcrafting`, `chapter4_static_instrument_selection`). 22 remain — listed under "Not yet ported" in `docs/chapter-map.md`. |
| Tests | 249 passed + 1 strict xfail (`uv run pytest -q`) — unit + traceability + integration; regression (golden masters) 14/14; whole book 43 notebooks execute; ruff/black/isort clean. One strict `xfail` (`test_all_files_ported`) flips to pass only when every original is ported (M7). |
| Book | Parts 0, I, II, III, IV (04.1–04.2) written, each notebook with a solution; 04.3 and Parts V–IX remain. |
| Bug log | BUG-001…BUG-015, NOTE-001…NOTE-007, MIG-001 — see `docs/bug-log.md` (summary table at the top). |

## 2. Read in this order

1. `/Users/septem9907/Documents/Projects/quantdev/CONSTITUTION.md` and `AGENTS.md` (workspace rules) — then `afts3/AGENTS.md` (project rules; `afts3/CLAUDE.md` imports it).
2. `docs/intent/intent-afts3.md` — the owner's goals and decisions (rev 2, accepted).
3. `docs/spec/spec-afts3.md` — requirements and design (accepted; amended after M0, M1 reviews — §3.3 layering, §5 status note on the rule registry, §6 config, §7 pandas rules, §13 concerns).
4. `docs/plan/plan-afts3.md` — roadmap of milestones M0–M7 and the per-file porting loop.
5. `docs/plan/plan-m0-foundation.md`, `plan-m1-core.md`, `plan-m2-portfolio.md` — the executed plans (good templates for M3+).
6. `docs/bug-log.md`, `docs/chapter-map.md` — the two traceability documents the owner studies.
7. `book/README.md` — how the book works.

## 3. How the work is done (keep doing it this way)

**Process (owner's ANT-SDLC):** intent → spec → plan → build → test → review, each stage a committed artifact. For each new milestone: write `docs/plan/plan-mN-<topic>.md` (use the superpowers *writing-plans* skill; the existing plans are the model: Global Constraints with exact values, Review Focus, tasks with Files / Interfaces / TDD steps / commit), get the owner's OK, then execute.

**Execution (superpowers *subagent-driven-development*):** the owner chose this method.
- One implementer subagent per task (sonnet for code; opus for book notebooks — writing quality matters), then one reviewer subagent (spec compliance + quality; sonnet; opus for engine/architecture tasks). Important findings → fix round with the same implementer → scoped re-review (haiku is fine for small fixes).
- After all tasks: one whole-branch review on opus, one fix wave, one scoped re-review. Then update the roadmap and close the milestone.
- Keep a ledger at `.superpowers/sdd/<plan-name>/progress.md` (git-ignored; create it with the skill's `sdd-workspace` script). Record every decision as `Ruling: <what> — <why> — <cost if wrong>` and report all rulings to the owner at the end. Delete the workspace when the milestone closes.
- Give subagents briefs as files (the skill's `task-brief` script) and review diffs as files (`review-package`; exclude fixtures/`.ipynb`/data from packages — they bloat them).
- If a subagent dies on an API rate limit, its partial work stays on disk: resume the same agent with `SendMessage` once the limit resets rather than starting over.

**Per-original porting loop** (roadmap §"Every milestone…"): golden fixture from the original → read the original, log suspected bugs → TDD the new functions (docstring line `AFTS: chN · original: <file>.<fn>`) → recipe + regression test → chapter-map rows → notebooks + solutions → commit.

**Rules that bite:**
- Commit trailer on every commit: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Never amend, squash, rebase or force anything without the owner's explicit request (constitution). Two cosmetic leftovers exist because of this (commit `92a6b33` is not runnable alone; `b027be2` credits Haiku).
- Fix a bug in the original only when its intent is clear; otherwise keep the behaviour and log it `open`. Every deviation from the original cites a bug-log ID.
- GPL-3.0: every module derived from Carver's code starts with exactly `Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.`
- Data licence is unconfirmed (spec §13 C1): keep the repository private.

## 4. Architecture in one page

```
src/afts3/
  constants.py  timeseries.py (align_to_index)  instruments.py (Instrument, InstrumentCatalogue)
  data/         schemas.py (strict validate), convert.py (CSV→Parquet), repository.py (Protocol), parquet.py (ParquetRepository)
  analytics/    stats.py (calculate_stats, Frequency), returns.py (perc_returns, price_point_pnl, aggregate_returns)
  risk/         volatility.py (VolEstimate, blended_vol, fixed_vol), sizing.py, turnover.py
  forecasts/    registry.py (@register, RuleInputs, RuleEntry), scaling.py (scalars, FDM tables), combine.py, rules/{trend,carry}.py
  trading/      costs.py, buffering.py
  portfolio/    correlation.py (covariance, IDM), handcrafting.py, selection.py
  backtest/     pnl.py, engine.py (run_backtest → BacktestResult)
  config/       models.py (StrategyConfig, load_config, with_updates)
  chapters.py   (RECIPES, run_recipe, ChapterResult)   reporting/   cli.py (afts3 …)
data/            Parquet (prices daily/hourly, carry, fx, instruments/catalogue, returns)
examples/configs/ch04…ch11 YAML recipes
tools/           make_golden.py + golden/{harnesses,run_harness,fixture_io}.py
tests/           unit/ integration/ regression/ traceability/ fixtures/{golden,csv}/
legacy/afts_original/   read-only copy of the 36 original scripts
book/            notebooks (jupytext .py + .ipynb pairs), solutions/, _helpers.py, _checks.py, glossary.md
```

- **Layering** is enforced by `tests/traceability/test_layers.py` (spec §3.3 as amended: `config` sits below `backtest`; only `chapters`/`cli` import `afts3.data.parquet`; every layer may import `timeseries`; `trading` may NOT import `portfolio`).
- **Golden masters:** `uv run python tools/make_golden.py <ids…>` runs the ORIGINAL code from a temporary worktree of `main` in a pandas-2 environment (`PYTHONHASHSEED=0`) and writes `tests/fixtures/golden/<id>/`. Variant ids like `10@BUG-004` apply exactly one bug fix via a monkeypatch. Never hand-edit fixtures.
- **Commands:** `uv sync`; `uv run pytest -q`; `uv run pytest -m regression -q`; `uv run pytest --nbmake book book/solutions`; `uv run ruff check src tests tools`; `uv run black --check src tests tools`; `uv run isort --check-only src tests tools`; `uv run afts3 chapters | chapter <id> | backtest <config.yaml>`.

## 5. What to do next

**M3 — forecast rules ch12–24 + strategy allocation ch16** (roadmap row M3). Write `docs/plan/plan-m3-forecasts.md` first. Its **first task must decide the rule-registry contract and stage the engine** (spec §5 status note; M1 whole-branch review "Important 5"): rules should return raw forecasts with a scalar, declare `needs` (carry, universe, asset class…), and the engine should run in stages (per-instrument inputs → forecasts with a universe → positions → whole-portfolio position management → P&L) so that cross-sectional rules (ch19/20), asset-class rules (ch18) and M4's dynamic optimisation fit. Goldens 4–11 are the safety net for the refactor.
Known items to handle in M3 (from the bug log): BUG-003 (ch12 bad kwarg), BUG-004 ch15 part, BUG-005 (ch16 `ewm(30)`), BUG-006 (ch15/ch26 `ewm(5)` — check the book's intended span), BUG-007 (ch15 look-ahead; proposed kept as a teaching example + a non-look-ahead option), and a candidate not yet logged: `chapter22.py:77` `forecast.ewm(smooth, min_periods=1)` (positional → `com`).

**M4 — dynamic optimisation (ch25 + costs/buffering variant) + tactic4.** Reuse `afts3.portfolio.correlation.covariance_matrices` (contract: annualised fractional-return covariance, labels in input order, NaN rows/cols for assets without data — subset them out). Because `trading` may not import `portfolio`, have `backtest.engine` call `CovarianceList.most_recent_before(date)` and pass plain DataFrames to the optimiser. Reintroduce `get_common_index` (dropped in M2's chapter map with that note). Expect EUR data (EUROSTX): BUG-010 harness workaround needed for goldens.

**M5 — hourly event simulator (ch26–27); M6 — relative value (ch28–30, BUG-008); M7 — finish** (README, `docs/architecture.md`, chapter map 100%, Part IX, glossary/index, CI). See the roadmap.

## 6. Gotchas learned the hard way

- `pytest --nbmake` on specific notebooks: use `*.ipynb` globs. A `*.py` glob makes pytest import the jupytext sources and hang on `plt.show()`.
- pytest turns `FutureWarning`/`DeprecationWarning`/pandas 4 warnings from `afts3` into errors: e.g. `pd.concat` of differently-indexed series needs `sort=True`.
- Never align with exact `reindex(index).ffill()` — use `align_to_index` (the USD FX placeholder is a single 1.0 dated 1900-01-01; EUR FX had 23:00 stamps, BUG-010).
- Carry data is on its own calendar (NOTE-002): carry computations run on carry ∪ price dates exactly as the original; this is what the goldens expect.
- Change configs with `StrategyConfig.with_updates(...)`, never `model_copy(update=...)` (skips validation).
- Contract columns are nullable `Int64`; cast to `float64` before arithmetic.
- Originals that do not run on modern libraries need harness-side workarounds recorded in `meta.workarounds` (e.g. `sch.distance` → `scipy.spatial.distance`, `ewm(...).corr(ignore_na=True)`).
- Plans written by the controller have contained arithmetic slips (minimum capital, a rounding fixture); implementers were right to trust the original formula — keep verifying hand values.
- The source data has quality problems worth teaching, not hiding: NOTE-003/006 (ETHANOL), NOTE-007 (weekly grid past last price), a 2018–2020 SP500/EUROSTX lead-lag.

## 7. Open decisions for the owner

1. Data licence / whether the repo may ever be public (spec §13 C1).
2. VIX modelled as one instrument `VIX` with series `VIX_C1..C3` (spec §13 C5) — confirmed implicitly by usage, never explicitly.
3. BUG-011 (`open`): recipe 1 divides day-t P&L by day-t notional (Sharpe 0.31 vs 0.58 with t−1) — needs the book text to decide.
4. BUG-006 (`open`): intended smoothing for `ewm(5)` in ch15/ch26.
5. When/if to merge `develop` into `main` (the owner's rule: `main` holds only the original code).
6. CI provider (spec §11.3; GitHub Actions planned in M7 once a remote exists).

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

## 9. Deferred minor findings worth knowing

Reviewed and judged safe to defer; revisit when the named milestone touches the code.

- **Before/at M3:** `cluster_in_two` and other public functions raise generic errors on <3 assets / empty input; report table cell formatting raises on bool/Timestamp values (fix when a recipe outputs such a column); `afts3 chapters` title column overflows for long titles; broad `KeyError` catch in the CLI can hide programming bugs; `VolEstimate`/`RuleEntry` hold Series/dicts (use `eq=False`, already applied in M1).
- **At M4:** `correlation_at_date`/`_value_before` are quadratic over dates (6 s for 50 instruments over 23 years — fine; switch to `searchsorted` if called per day or on wide universes); `diversification_multiplier` returns NaN/≤0 for malformed matrices (guard if dynamic optimisation estimates IDMs).
- **Golden tooling:** harness monkeypatches are not restored (safe because `generate()` runs each recipe in its own subprocess; a manual multi-id `run_harness` call could contaminate); `make_golden` assumes a local `main` branch (matters once CI exists); the env test checks only `PYTHONHASHSEED`.
- **Tests that could be stronger:** exact minimum-capital boundary; `static_selection` on a correlated synthetic universe; a test that non-`ValueError` exceptions propagate from clustering; thin stats tests (goldens cover real data).
- **Book polish:** 02.2 shrinkage heuristic wording, toy-model assumption order, an Exercise 3 cross-reference; a few long lines and mildly opinionated sentences in Parts III/IV; "Paper trade first" stock line.
- **Packaging (M7):** `CONFIG_DIR` and the data root resolve from the source checkout, not an installed wheel.
