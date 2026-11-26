# AFTS3 — Handover

Date: 2026-11-27. Written by Claude Code (Opus 5.5 controller with Sonnet 5.5 implementers and reviewers and Haiku committers) at the end of milestone M6, for the next agent.
Owner: septem9907. Repository: `/Users/septem9907/Documents/Projects/quantdev/afts3`.

Read this first, then the documents in §2. Everything here is also in git; this file is the map.

---

## 1. Where things stand

| Item | State |
|---|---|
| Branches | `main` = the original Carver code + CSVs exactly as received (commit `09e79fc`) and the intent (`318bcab`). **Never commit to `main`.** `develop` = all refactoring work. Nothing has been merged into `main` — the owner decides that. There is no git remote: work in this checkout or in a clone of it. |
| Milestones | **M0 foundation ✅, M1 core pipeline (ch1–11) ✅, M2 portfolio construction ✅, M3 forecast rules ch12–24 + strategy allocation ch16 ✅, M4 dynamic optimisation (ch25, costs/buffering variant) + tactic4 ✅, M5 hourly event simulator and mean reversion (ch26–27) ✅ (2026-11-26), M6 relative value / synthetic instruments (ch28–30) ✅ (2026-11-27).** Only M7 (finish) remains (see §5). |
| Original files ported | **36 of 36** (`docs/chapter-map.md` is at 100%; "Not yet ported" is empty; the strict `xfail` `test_all_files_ported` was removed in M6). |
| Tests | 741 passed (`uv run pytest -q`, about 45 s) — unit + traceability + integration + regression, no xfail left; regression (golden masters) 55/55 (`uv run pytest -m regression -q`, about 27 s); whole book 43 notebooks + 43 solutions + the template (87 items) execute (`uv run pytest --nbmake book book/solutions`: 87 passed in 5:26); ruff/black/isort clean at close. |
| Book | Parts 0–VIII complete (Part VIII = 08.1–08.3 with a wrap-up in 08.3); each notebook has a solution. Part IX remains. |
| Bug log | BUG-001…BUG-032, NOTE-001…NOTE-029, MIG-001 — see `docs/bug-log.md` (summary table at the top). |

## 2. Read in this order

1. `/Users/septem9907/Documents/Projects/quantdev/CONSTITUTION.md` and `AGENTS.md` (workspace rules) — then `afts3/AGENTS.md` (project rules; `afts3/CLAUDE.md` imports it).
2. `docs/intent/intent-afts3.md` — the owner's goals and decisions (rev 2, accepted).
3. `docs/spec/spec-afts3.md` — requirements and design. §5 records the **M3 rule-registry contract** (see §4 below); §3.2 and §6 describe `backtest/synthetic.py` and the `synthetic` config section (built in M6).
4. `docs/plan/plan-afts3.md` — roadmap of milestones M0–M7 and the per-file porting loop.
5. `docs/plan/plan-m0-foundation.md` … `plan-m6-relative-value.md` — the executed plans (templates for M7). `plan-m3-forecasts.md` has the recipe table and the **scale test**; `plan-m4-optimisation.md` has the optimiser design and the book task table; `plan-m5-fast.md` has what the ch26–27 originals do (measured before planning), the bug-log decision table and the simulator design; `plan-m6-relative-value.md` has the measured facts about ch28–30, the recipe table and the synthetic-instrument design.
6. `docs/bug-log.md`, `docs/chapter-map.md` — the two traceability documents the owner studies.
7. `book/README.md` — how the book works and its index.

## 3. How the work is done (keep doing it this way)

**Process (owner's ANT-SDLC):** intent → spec → plan → build → test → review, each stage a committed artifact. For each new milestone: write `docs/plan/plan-mN-<topic>.md` with the superpowers *writing-plans* skill (Global Constraints with exact values, Review Focus, tasks with Files / Interfaces / TDD steps), get the owner's OK, then execute.

**Execution (superpowers *subagent-driven-development*), as the owner set it up for M3, M4, M5 and M6:**
- The controller (Opus) orchestrates and owns quality; **Sonnet** subagents implement every task (code *and* book notebooks); **Haiku** subagents make the git commits (implementers never commit — they list their files, Haiku stages exactly those and commits with the given message). In M4 the owner authorised Haiku local commits after the auto-mode classifier denied one subagent commit; in M5 the owner's request and the plan approval (2026-11-26) authorised them again, and for M6 the plan approval ("Approve, execute", 2026-11-26) did (local `add`/`commit` on `develop` only; no push, amend, stash or `main`). If a commit is denied, ask the owner; never work around it. **Each approval covered one milestone:** ask the owner again for M7.
- Per task: brief (skill's `task-brief` script) + shared rules files → implementer → Haiku commit → reviewer on a diff package → fix rounds by the same implementer (resume it with `SendMessage`) → scoped re-review → next task. At the end: one Opus whole-branch review, one fix wave, docs, handover.
- Reviewer choice that worked in M4, M5 and M6 (in M6 Opus found both Important code findings, the synthetic's inherited asset class and its inherited contract spacing, which the Sonnet implementer and the pure-function tests had passed): **Opus** for the engine task, the simulator and strategy tasks and the whole-branch review. In M4 they found BUG-025 (liquidates and rebuys over a data gap) and BUG-026 (freezes the portfolio); in M5 the simulator review found the silent fill (a NaN or infinite price or limit, BUG-031) and the strategy review the silent-zero P&L (a bad final daily price or FX rate), all of which Sonnet reviews of the pure functions had passed. **Sonnet** for book reviewers and for the first review of pure functions; **Haiku** for small scoped re-reviews.
- **The controller's own data check beats the plan.** In M5 the plan said the daily price was "the last price of the day"; the controller's check of the data in the Task 1 review showed that its time of day varies by year and instrument (NOTE-026), so the claim was corrected and BUG-028's wording changed. Measure the originals before planning and re-measure what the plan claims.
- **Parallelism that worked in M5:** a review runs in parallel with the next writer when their files are disjoint (code review with a book task; the final fix re-review with the docs writer), and commits use explicit file lists. Bug-log edits are the one shared file: let one agent at a time own it.
- When RED evidence is missing (tests and code written in one pass), require **mutation evidence** in the fix round: break the code, show the test fails. Run mutations under a timeout (`perl -e 'alarm 60; exec @ARGV' …`) and leave no background shells: an infinite-loop mutation left an orphan pytest in M4 that had to be killed.
- Book reviewers **execute the notebooks in scratch copies** (not only read them). A reviewer and the next task's writer can run in parallel when their files are disjoint (M3 and M4 both did; commit with explicit file lists).
- Shared rules files that made dispatches short and consistent: `implementer-rules.md`, `reviewer-rules.md`, `book-rules.md`, `book-reviewer-rules.md`, each with a "Lessons" section from the M3–M6 reviews, plus `review-package.sh`. They are in `docs/handover/m6-sdd-rules/`; its `README.md` says how to copy them into the new milestone's workspace (`<WS>`) and how to extract `context.md` from the plan.
- Ledger `progress.md` in the plan's git-ignored workspace folder ( created with the skill's `sdd-workspace` script). Record every decision as `Ruling: <what> — <why> — <cost if wrong>` and report all rulings to the owner. The M6 workspace is deleted at close; its rulings are in §8.
- Review packages exclude golden fixtures, `.ipynb` and data (they bloat them); `.py` notebook sources are included.
- If a subagent dies on an API rate limit, its partial work stays on disk: resume the same agent with `SendMessage` once the limit resets (M3 twice; M4 during the Task 7 re-review and the Opus final review; M5 twice: the Task 1 implementer died on an OAuth 401 and the Task 6 reviewer on a rate limit, and both were resumed with `SendMessage` and finished their work; M6 once: the Opus final reviewer hit the 5-hour limit mid-run and continued after the reset).
- **M6 process lessons:** (1) *Do not forbid an implementer to touch a file that a later step must change.* The implementer of the integration step was told not to edit `synthetic.py` while its review ran and blocked on a two-word fix (`sort=True`); lift the restriction as soon as the review closes and say so in the dispatch. (2) *Parallel book writers with shared files:* the second writer leaves README, glossary and "Next"-pointer edits in a "Pending shared edits" section of its report and applies them after the first writer's review closes (worked in M6). (3) The final review can start while a book fix round runs, if the reviewer is told which findings are under fix and the fix gets its own scoped re-review. (4) *Re-measure every count a bug-log entry states, in the re-review:* two NOTE counts were wrong (NOTE-029's dust counts and mechanism; NOTE-011's "384 before the start" was 296 + 88 holidays) and NOTE-028 mixed dates present in every table with dates with a finite price on every leg (8 390 against 8 388); say what a count counts. (5) Book notebooks read golden fixtures as parquet by path with a printed skip when missing (the 07.3 pattern); never `sys.path` plus `tools` imports. (6) A residual minor found by the last re-review (a missing contract date reading as a spacing mismatch) was parked into the close-out as a fix with a test rather than a second fix wave.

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
  constants.py  timeseries.py (align_to_index, values_before, known_next_day)  instruments.py (Instrument, InstrumentCatalogue)
  data/         schemas.py, convert.py (CSV→Parquet), repository.py (Protocol), parquet.py (ParquetRepository)
  analytics/    stats.py, returns.py
  risk/         volatility.py (VolEstimate, blended_vol, fixed_vol), sizing.py (incl. weight_per_contract), turnover.py
  forecasts/    registry.py (register(needs=...), RuleInputs, Universe, RuleEntry, RULE_NEEDS)
                scaling.py (EWMAC_SCALARS, CARRY_SCALAR, FDM_TABLES, cap, get_fdm), combine.py
                rules/ trend.py, carry.py, prices.py, cross_sectional.py, regime.py, breakout.py, value.py, accel.py, skew.py
                       mean_reversion.py (pure maths of ch26–27; NOT a registered rule)
  trading/      costs.py, buffering.py, optimisation.py (pure: OptimisationInputs, tracking_error, cost_penalty, greedy_weights,
                buffer_adjustment_factor, buffered_weights, optimise_positions, optimise_position_path)
  portfolio/    correlation.py (+ common_index), handcrafting.py, selection.py, allocation.py (ch16), risk.py (position_weights, portfolio_risk)
  backtest/     pnl.py, engine.py (staged: prepare_inputs → build_universe → compute_forecasts → compute_positions
                → manage_positions → compute_returns; run_backtest composes them → BacktestResult)
                synthetic.py (ch28–30: synthetic_prices, synthetic_carry, synthetic_instrument; pure, see the M6 contract below)
                event/ (hourly simulator, ch26–27): orders.py (OrderType, Order, ListOfOrders, Trade), fills.py (round_to_tick, fill_*),
                       simulator.py (Bar, simulate_trades), mean_reversion.py (settings, prepare_mean_reversion, mr_orders,
                       mr_orders_with_overlays, run_mean_reversion), pnl.py (trades_frame, perc_returns_from_trades)
  config/       models.py (StrategyConfig incl. asset_classes, round_positions and synthetic (SyntheticSpec, ComponentSpec), PositionManagement, load_config, with_updates)
  chapters.py   (RECIPES 1–30 + named, run_recipe, ChapterResult; 26 and 27 are runners, MEAN_REVERSION_SETTINGS; 28, 29, 30 and 30-spread are configs run by `_run_synthetic`, which also names the synthetic prices and carry as outputs)   reporting/   cli.py (afts3 …)
examples/configs/ ch04…ch30 YAML recipes (26 and 27 have none: Python runners, spec §9.5) (ch16 = two leg configs; ch25_dynamic_optimisation, ch25_costs_and_buffering, tactic4; ch28_relative_value_bonds, ch29_triplet_bonds, ch30_calendar_vix, ch30_calendar_vix_spread)
tools/           make_golden.py + golden/{harnesses,run_harness,fixture_io}.py
tests/           unit/ integration/ regression/ (test_recipes_ch01_11.py, _portfolio.py, _ch12_24.py, _ch25.py, _ch26_27.py, _ch28_30.py) traceability/ fixtures/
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

**M5 event-simulator contract (`afts3.backtest.event`, spec §3.2):**
1. `simulate_trades(hourly_price, values, order_function, spread)` walks the hourly stamps from the second on. The order function receives a `Bar(date, price, position, values)`; the price and every entry of `values` are the last row **strictly before** the bar's stamp (`timeseries.values_before`), so a bar never sees its own row.
2. Orders posted on one bar are tried on the next price: market orders pay the whole spread (NOTE-022), limit orders fill at their limit when the next price is beyond it (NOTE-023), and an unfilled limit lasts one bar. **One fill per bar**: `fill_orders` takes the first order that fills, and two orders that both fill raise ("Impossible…", the original's check). The fill is stamped with the bar at which it happens, one bar after the price it used (NOTE-020; only the stamp is late).
3. A NaN price skips the bar (nothing filled, the order function is not called, pending orders stay); an infinite price raises `ValueError` naming the date, as does an order function that does not return a list of `Order`. A limit order needs a finite price (BUG-031). The index must be sorted and unique, `spread` finite and not negative; fewer than two bars give `[]`.
4. **Daily inputs reach the loop through `known_next_day`** (BUG-028): each daily value is re-stamped 24 hours later, so it counts as known from the next midnight, valid whatever the time of day the daily price stands for (NOTE-026). Equilibrium and price vol are aligned to the hourly index and read at the previous hourly stamp, so the first bar of each day sees the daily row before the latest known one (2 174 of 21 093 SP500 bars); average position, trend sign and attenuation are read directly. Faithful to the original, conservative, no look-ahead.
5. A bar whose inputs are not all finite posts no order. Coinciding or crossing limits after tick rounding are not posted (BUG-030, checked after the ±20 and trend filters); with the forecast zeroed no limit orders are posted (BUG-029, overlay variant only). A NaN trend forecast keeps the last known sign where the original would close the position.
6. P&L from trades (`pnl.perc_returns_from_trades`) exists only on trade dates, marked at trade prices, as a percentage of fixed capital, reusing `perc_returns_with_costs` (NOTE-021); recipes use monthly statistics only. Recipes `26` and `27` run SP500_micro as the originals' `__main__`; US10 and US2 are in `chapters.MEAN_REVERSION_SETTINGS` for experiments. Run time about 0.4 s per recipe for the loop, a few seconds with data loading.
7. `forecasts/rules/mean_reversion.py` holds `equilibrium`, `price_vol`, `mr_forecast`, `optimal_position`, `limit_price` and `apply_overlays` as plain functions. It is **deliberately not registered** (`@register`): the daily engine cannot run it, the event simulator does. Layering is unchanged: `backtest.event` receives plain series.

**M6 synthetic-instrument contract (`afts3.backtest.synthetic`, config section `synthetic`, spec §3.2 and §6):**
1. Config `synthetic: {CODE: {components: [[code, ratio], ...]}}`, **base component first**; ratios are **price points** (the synthetic price is the ratio-weighted sum of the components' adjusted prices), so one synthetic contract is `ratio × M_base / M_i` contracts of component i (NOTE-027). `prepare_inputs` (the only repository reader) reads the components and calls `synthetic_prices`, `synthetic_carry` and `synthetic_instrument`; every later stage runs unchanged.
2. **Price-difference vol is required config-wide:** a config with a synthetic must set `vol.use_perc_returns: false` (BUG-032: the price can be at or below zero, so percentage vol is meaningless). The setting applies to every instrument of the config, so the ordinary instruments of a mixed config move to price-difference vol too (SP500_micro alone: Sharpe -0.009 and annualised std 0.056 with percentage vol, 0.022 and 0.065 with price differences).
3. **Explicit cost:** `cost_per_contract` on the instrument entry; a synthetic has no catalogue costs (`synthetic_instrument` leaves tick, snapshot and costs `None`).
4. **Explicit asset class under universe rules:** a synthetic does not join its base's asset class. A config using a universe rule must give the synthetic its own `asset_classes` entry, otherwise the engine raises.
5. **Equal contract spacing:** `synthetic_carry` annualises the summed `price − carry` once with the base's spacing, so on every complete carry row (every leg has a price and a carry) each leg's spacing (years from price contract to carry contract, `contract_year_fraction`, so −100 and −8 900 raw are both one month) must equal the base's, else `ValueError` naming synthetic, leg and first date; a missing contract date of a non-base leg on a complete row raises a separate error naming the missing date (NOTE-028). **Stricter than the original**, which annualises silently.
6. **Outputs on the synthetic's own dates:** the original sized positions on the base's calendar (0 before the synthetic starts, held over dates without a synthetic price); the port does not reproduce that (NOTE-011 extension). `tests/regression/test_recipes_ch28_30.py` adapts the golden compare narrowly: it asserts the port has no dates beyond the golden's, reindexes onto the golden's index and uses `unpriced_rows_ok` for the buffered position only.
7. Component Instruments reach the engine with `instrument_code` = the component code (VIX_C1, VIX_C2 and VIX_C3 resolve to the one VIX instrument, spec §13 C5). A constant (or rounding-dust) synthetic price raises (relative tolerance); `pd.concat(axis=1)` uses `sort=True`.
8. NOTE-029: `quant_ratio_upper` of recipes 30 and 30-spread differs from the golden by float dust on flat days (skipped narrowly in the compare, covered by a dust-free test, as NOTE-019).

Other facts: layering is enforced by `tests/traceability/test_layers.py`; golden masters are generated only by `uv run python tools/make_golden.py <id…>` (variant ids `<id>@<BUG>[+<BUG>…]` = original with exactly those fixes); `tests/golden.py` has a narrow `unpriced_rows_ok` option (NOTE-011) and the shared "fixed output differs from original" check compares only where both are non-NaN. Recipe 25-costs-buffering skips `quant_ratio_upper` for aggregate, sp500 and us2 in the golden compare (NOTE-019).

## 5. What to do next

**M7 — finish.** Write `docs/plan/plan-m7-finish.md` first (the roadmap row names this file), then get the owner's approval, and ask again for the Haiku local-commit authorisation (§3). Scope (roadmap): README (its recipe list still stops at chapter 11), `docs/architecture.md`, book Part IX, glossary and index, a CI workflow (GitHub Actions, once a remote exists; spec §11.3), reporting polish, and the deferred items of §9 plus the open decisions of §7 that the owner settles. The chapter map is already at 100% (36 of 36 originals) and the strict `xfail` was removed in M6; M7 does not repeat that.
- Check the spec for what Part IX and the success criteria (I§6) require before planning; measure and re-measure as in M5 and M6 (a count in a document must say what it counts).
- Carried over: `nbstripout` is listed in spec §12 but not installed (add it or amend the spec); `book/_checks.check_close` prints the expected value on failure (owner decision, §7); notebook polish items in §9.
- The M6 lessons carry over (§3, §6): a derived object inherits attributes silently, never reproduce an original's output quirk in the port's outputs, Opus reviewers for silent-error tasks, mutation evidence if RED is missing, and the book says plainly when a strategy loses.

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
- **M5:** the time of day a daily price represents varies (NOTE-026): SP500 is the 17:00 price in 2014–16, 22:00 in 2018, 04:00 in 2019 and 07:00 in 2020, and the 21:00 (last) price of the day in 2021–22; US10 is 23:00 in 2018–19 and 21:00 in 2021–22 (table in NOTE-026). Never write "the daily price is the last price of the day".
- **M5:** the first bar of a day sees an older equilibrium than later bars (equilibrium and price vol are read at the previous hourly stamp, 2 174 of 21 093 SP500 bars). Not a bug, but a test that compares the first bar with later bars of the same day will be surprised.
- **M5:** golden-harness patches are module-global: a patch applied to an original module stays for the whole process, so each id runs in its own process and must not depend on another's state. Variant ids (`27@BUG-028+BUG-029`) set their fixes in the harness only.
- **M5:** `book/_checks.check_close` prints the expected value on failure (by design; the hygiene test pins it), so a failing check reveals the answer to a learner. Owner decision in §7.
- **M5:** hourly data is sparse before 2018-03 (a few prices a day) and ends 2022-11-03; daily SP500 and US10 end 2022-09-30 (NOTE-024), so the equilibrium freezes for the last month. Shares and counts that include dates after the daily file ends are diluted: compare only dates with a daily price.
- **M5:** the simulator's loss exceeds 100% of capital because returns are on fixed capital (NOTE-021); every version of the strategy loses on this data, with and without the fixes. Do not look for a version that wins.
- `quant_ratio_*` statistics are sensitive to float dust: the original's ~1e-19 returns are not exact zeros (NOTE-019). Round to whole contracts or skip such a statistic in a golden compare, with a dust-free test.
- Optimised positions are on the common index; compare them with unrounded or rounded positions only after `reindex` to one index, and compare Sharpe ratios and risk on a **common sample** (NOTE-017: the unrounded run starts in 1982, the optimised in 2000).
- `covariance_from_correlation` is elementwise (BUG-026); never write `np.diag(s) @ m @ np.diag(s)` with NaN in `m`, one NaN spreads to the whole matrix.
- `nbstripout` is not installed, although spec §12 lists it in the dev group (it is not in `pyproject.toml`): notebook outputs are checked by `grep` and the book-hygiene test, not stripped automatically. Add it or amend the spec in M7.
- Book exercises: a check must not recompute the expression the prompt dictates, must not be a guessable True/False, and must not reveal the answer in its message; every number in prose must be computed in the notebook; separate "what the code does (measured)" from "a plausible reason" unless the original's own comments say why (grep the original first).
- **M6:** a synthetic price can be at or below zero (VIX12 on 3 168 of 4 069 days, VIX123 on 2 579 of 3 785), so percentage returns and percentage vol are meaningless for it (BUG-032); it is a price difference, `use_perc_returns: false`, for the whole config.
- **M6:** every leg of a synthetic needs both contract columns and equal contract spacing (bonds, SP500 and EUROSTX +3 months; VIX −1 month, raw −100 or −8 900 across a year end; GAS_US varies row to row). Compare spacings in year fractions, never raw YYYYMMDD differences.
- **M6:** carried-forward carry is common in a synthetic: only 6 770 of the 8 388 synthetic dates of recipe 28 and 3 439 of the 5 683 of recipe 29 have a complete carry row of their own (longest gaps 101 and 121 calendar days; VIX12 3 961 of 4 069, gap 11). NOTE-028: "present in every table" (8 390 / 5 685 / 4 169) is not "a finite price on every leg" (8 388 / 5 683 / 4 069).
- **M6:** floating-point dust: legs that cancel give differences of 1e-14 instead of 0, so an exact `== 0` or constant-price check needs a relative tolerance, and `quant_ratio_*` statistics differ from the original by the number of dust days (NOTE-029). `pd.concat(axis=1)` needs `sort=True` when the indexes differ (the Pandas4Warning is an error here).
- **M6:** the realised vol of every Part VIII recipe runs 1.2–1.6× the 0.10 target, in the original too (VIX12 with BUG-032 fixed: 0.158); measured, not explained. Recipe 28 loses money (Sharpe -0.17 with BUG-004 fixed); the other recipes' Sharpe ratios are small and noisy.
- Plans written by the controller contained slips (M1 arithmetic; M3 interfaces omitting `scalar`). Implementers and reviewers were right to check the plan against the spec.
- The source data has quality problems worth teaching, not hiding: NOTE-003/006 (ETHANOL), NOTE-007, NOTE-012 (synthetic spot and NaN carry rows), different start dates within an asset class (relative prices sum to a constant, not zero, in levels), an instrument that ends before another starts (BUG-026).

## 7. Open decisions for the owner

1. Data licence / whether the repo may ever be public (spec §13 C1).
2. VIX modelled as one instrument `VIX` with series `VIX_C1..C3` (spec §13 C5) — confirmed implicitly by usage, never explicitly.
3. BUG-011 (`open`): recipe 1 divides day-t P&L by day-t notional — needs the book text to decide.
4. BUG-006 (`open`): intended smoothing for `ewm(5)` in ch15 and ch26. **Decided in M5 on evidence, kept `com=5` in both**: with the scalar 9.3 the mean uncapped |forecast| is 11.0 / 10.0 / 10.2 (sp500 / us10 / us2) for `com=5` against 6.6 / 6.0 / 6.2 for `span=5`, so 9.3 and the average absolute forecast of 10 fit `com=5` (the scale test cannot separate them: both lie in [5, 20]). Still `open`: the book text would settle it.
5. From M3, all `open` with evidence in the bug log — the book text would settle them:
   - BUG-018: ch20 relative carry scales already-scaled, capped carry forecasts by 50 (the obvious fix failed the pre-registered scale test at 4.16 < 5 for the equities, so the original is kept).
   - BUG-021: ch17–19 normalised-price trend is divided by the instrument's price-point vol (forecast size depends on price level). Intended normaliser not evidenced.
   - BUG-022: ch23 has two acceleration rules with span 16 (8 was probably meant for the first).
6. BUG-007 is `kept` as a teaching example: `seasonal_carry` defaults to `lookahead=True`; `lookahead=False` is the causal option. Confirm the default.
7. **New in M4:**
   - NOTE-015 (`kept`): the optimiser's cost penalty uses costs deflated by the final vol, so in the cost variant look-ahead reaches trading decisions. Keep it, or offer a causal option as BUG-007 does?
   - NOTE-018 (`deviation (port design)`): the risk calculation of tactic 4 is the port's own, because the original stops before any. Replace it if the book's method is available.
   - `StrategyConfig.round_positions` defaults to `False`: should recipes that teach small capital (and the engine default) round to whole contracts?
8. **New in M5:**
   - NOTE-022 (`kept`, conservative): market orders pay the whole bid-ask spread, not half of it (sp500 recipe 26: 0.14 of capital in total). NOTE-023 (`kept`, conservative): a limit order already beyond the market when posted fills at its limit, worse than the market price (803 of sp500's fills as written; 0.26 of capital; Sharpe -1.03 to -0.82 at the market price). In the unfiltered chapter 27 run (BUG-029) these marketable fills are most of the loss. Keep both as the original has them, or offer a realistic fill option (half spread, fill at the market price) as BUG-007 offers a causal option?
   - NOTE-024 (`kept`): daily SP500 and US10 end 2022-09-30, hourly data 2022-11-03, so the equilibrium freezes for the last month (65 trades for sp500 as written). Truncate the hourly data at the end of the daily data, or keep the extra month?
   - `book/_checks.check_close` prints "expected <value>" on failure (by design, pinned by the hygiene test), so a failing check reveals the answer. Keep it or print only the difference?
   - Every version of the ch26/27 strategy loses money on this data, with and without the fixes (BUG-028 makes it slightly worse; BUG-029's fix removes most of the loss). The book says so; confirm that no "winning" version should be searched for.
9. **New in M6:**
   - The contract-spacing guard is **stricter than the original**: `synthetic_carry` raises when a leg's contract spacing differs from the base's, where the original annualises with the base's spacing silently (no recipe is affected: 0 differing rows). Keep the guard, or offer a per-leg annualisation so that a bond and a VIX leg can be paired?
   - Price-difference vol is **forced config-wide** for a config with a synthetic (BUG-032), which also moves ordinary instruments of a mixed config to price-difference vol. Keep, or allow a per-instrument vol method?
   - The realised vol of every Part VIII recipe runs 1.2–1.6× the 0.10 target in the original too (VIX12 with BUG-032 fixed: 0.158); unexplained (measured only). Worth an investigation, or accept?
   - NOTE-029 (`deviation (port design)`): `quant_ratio_upper` of recipes 30 and 30-spread differs from the golden by float dust on flat days (3.4908 against 3.4648 for VIX123) and is skipped narrowly in the golden compare. Keep the skip, or round the synthetic price so that flat days are exact zeros?
   - Recipe 28 (US10/US5 spread) loses money on this data (Sharpe -0.17 with BUG-004 fixed, -0.22 as written); the book says so. Confirm that no "winning" ratio should be searched for (the originals hard-code their ratios without saying how they were chosen).
10. When/if to merge `develop` into `main` (the owner's rule: `main` holds only the original code).
11. CI provider (spec §11.3; GitHub Actions planned in M7 once a remote exists).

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

**M5 (hourly event simulator and mean reversion, ch26–27)** — every `Ruling:` line of the ledger, in order.
54. The plan's heading "Tasks 6–7" is one brief; the dispatch names the row (a template slip) — none.
55. The `chapter27.py` stale keyword argument is at line 263 (the plan said 254, the implementer 262; `grep -n` confirms 263); the plan and the bug log were corrected — a wrong line reference.
56. The Task 1 review's minor findings went into the same fix pass (the bug log is the owner's study document, so wording matters) — none.
57. BUG-028 stays `fixed` as "known from the next midnight", which is causal for any time of day, and its wording was corrected; NOTE-026 records that the daily price's time of day varies (the plan overclaimed "last price of the day") — if wrong, in 2018–2020 the fix is more conservative than needed.
58. Re-review leftovers are not contradictions: sp500's 15–17 is inside "15–18 for all three", and plan rows state the planned resolution — none.
59. The time-zone guard goes into `align_to_index` (the shared helper), because its users rely on the same causality — callers with mixed time zones now get an error.
60. The BUG-030 coinciding-limits check runs after the ±20 cap filter (and, in the overlay variant, after the trend filter), so a single remaining limit is still posted as in the original; the plan text was silent — none on recipes.
61. FX must be finite and > 0 where not NaN, checked in `prepare_mean_reversion` (`ValueError`) — stricter than the original for malformed inputs, because a silent zero is the failure class of BUG-023.
62. The final fix wave covers the final review's Important findings 1–2 and Minors 1–8 (all documentation or test-parser items); the remaining items stay deferred to M7 (§9) — small polish items wait one milestone.

Process decision of the owner, 2026-11-26: Haiku agents may make the M5 local commits on `develop` (the request and the plan approval, "Approve, execute"; no push, amend, stash or `main`). No worktree, as in M0–M4 (owner's convention). Ask again for M6.

**M6 (relative value, synthetic instruments, ch28–30)** — every `Ruling:` line of the ledger, in order.
63. The strict `xfail` of `test_all_files_ported` is removed in M6, not M7: chapter 30 is the last original, and a strict `xfail` would fail once the test passes — M7 loses one item it would otherwise do.
64. Implementers run sequentially even where files are disjoint; a review may overlap the next implementer — avoids lint and test interference on a shared tree — some wall-clock.
65. The line ranges of NOTE-027/028 as corrected by the first implementer (52-56; 52-60, 62-70) win over the plan text (verified with `grep`) — none.
66. `synthetic_prices` and `synthetic_carry` get a keyword-only `code=` so that errors name the synthetic — one extra parameter.
67. The Opus review's minors of the synthetic module (M1–M5, M7–M9) go into the same fix round as its one Important finding (the constant-price check by exact equality): the module is new and the next step builds on it — a slightly longer round.
68. The integration implementer may edit `synthetic.py` and `test_synthetic.py` once the module's review has closed, to add `sort=True` and a unit test: the fix belongs to the integration — if the warning hid another behaviour, the Opus review would catch it.
69. Component Instruments are passed with `instrument_code` = the component code (VIX_C1 and VIX_C2 both resolve to VIX): kept, reviewed and accepted. The provisional reindexing of position and return outputs onto the base price calendar (presentation only, to match the goldens) was superseded by ruling 70 — none.
70. `_run_synthetic` does not reproduce the original's buffering quirk (0 before the start, held over base dates without a synthetic price) in the port's outputs; outputs stay on the synthetic's own index and the regression test adapts the golden compare (reindex the result onto the golden index; `unpriced_rows_ok` for the buffered position only) — the NOTE-011 precedent (ruling 34) — if wrong, one more NOTE-011-style deviation instead of identical outputs.
71. The Opus review's Important finding (a synthetic silently joined its base's asset class in universe rules) is fixed by requiring an explicit `asset_classes` entry for a synthetic when a universe rule is used: a spread is not a member of its base class, explicit beats guessing — users of universe rules must add one config line.
72. The same review's minors (M2–M8) go into the same round: cheap, and the next step builds on these files.
73. NOTE-029 is accepted as `deviation (port design)` with a narrow `SKIP_PER_RECIPE` (statistic and group) and the dust-free test, the same treatment as NOTE-019 (ruling 49): all series match — a learner comparing that statistic meets the note.
74. The NOTE-028 count gap is the intersection of the tables' date indexes (8 390 / 5 685) against the rows with a finite price on every leg (8 388 / 5 683); the wording is fixed in the final wave and the book reviewer was told the cause — none.
75. The writer of 08.3 runs in parallel with the review of 08.2 but leaves the README, glossary and 08.2's "Next" pointer to a follow-up after that review closes — avoids two writers on shared files — one extra resume.
76. The final review starts before the 08.3 fix round closes: the code is final and the fix diff gets its own scoped re-review — if the final reviewer misses something in the 08.3 fix, only the scoped re-review covers it.
77. A contract-spacing guard is added to `synthetic_carry` (per complete row, in year fractions, `ValueError` naming leg and date) rather than deferred: a user config would otherwise get silently wrong carry; recipes unaffected — a valid exotic pairing now needs equal spacing.
78. The residual minor of the last re-review (a missing contract date of a non-base leg on a complete row read as "spacing differs (nan …)"; the missing-column and missing-date errors were absent from NOTE-028) is fixed in the close-out with a test (a clear message and a clause in NOTE-028) instead of a second fix wave — it never triggers on the repository data.

Process decision of the owner, 2026-11-26: Haiku agents may make the M6 local commits on `develop` (the request and the plan approval, "Approve, execute"; no push, amend, stash or `main`). No worktree, as in M0–M5 (owner's convention). Ask again for M7.

## 9. Deferred minor findings worth knowing

Reviewed and judged safe to defer; revisit when the named milestone touches the code.

- **From the M6 final-review triage:** no Important item is open and no M6 minor is left open; the base component's `multiplier` being `None` is covered by `tests/unit/test_engine.py::test_synthetic_base_without_multiplier_raises` (the engine raises, a config `multiplier` fixes it).
- **From the M5 final-review triage (M7):** a unit test for BUG-028 with `overlays=True`; a comment on the redundant `trend == 0` / MARKET clause in `mr_orders_with_overlays`; the BUG-028 entry's US2 Sharpe ratio rounding (-1.44 in the entry, -1.43 measured); a reason for (or replacement of) the `abs().max() < 1.0` bound in the Task 5 test; `test_bad_index_raises_even_with_fewer_than_two_bars` is misnamed (it uses two bars); `check_close` reveals the expected value (owner decision, §7). The simulator is a Python loop (about 0.4 s for 21 000 bars), fine for ch26–27.
- **Book polish (M7):** 05.1 could reference `get_fdm(5, "trend")` instead of typing 1.19 and explain why an in-sample FDM estimate runs high; 05.9 Ex 2's answer is also visible in a printed table (instruction-only guard); 05.2's intent_corr check message is fine but terse; glossary sort convention for hyphenated terms not stated; "Paper trade first" house phrase; Part VI notebooks (06.1–06.4) had their polish items fixed in review rounds, but a read-through for length and long lines is still worth doing.
- **Code (when touched):** `regime_multiplier`'s NaN branch is unreachable through `vol_attenuation` (documented); timing tests use absolute wall-clock bounds (generous); `seasonally_adjusted_carry(lookahead=False)` returns sorted order for unsorted input; `_run_chapter15` repeats the `seasonal_carry` smoothing inline; cross-sectional rules recompute peer transforms per instrument (O(N²), fine for N ≤ 4); `optimise_position_path` is a pure Python loop over dates (speed: revisit if M5/M6 or a wide universe need it).
- **Tests that could be stronger:** a unit test with a late-starting class member (goldens 18/19 cover it); value's "scalar applied once" oracle reuses the rule's building blocks; `/ per_contract` in the optimiser is covered by one test.
- **From M2, still open:** `cluster_in_two` and other public functions raise generic errors on <3 assets / empty input; report table cell formatting raises on bool/Timestamp values; broad `KeyError` catch in the CLI; `correlation_at_date` runs per fit date (M4 used `searchsorted` for the vol lookup only; the correlation lookup is fine at the current sizes); `diversification_multiplier` returns NaN/≤0 for malformed matrices (guard if an IDM is ever estimated); harness monkeypatches are not restored (safe: one subprocess per id); `make_golden` assumes a local `main` branch; packaging: `CONFIG_DIR` and the data root resolve from the source checkout.
