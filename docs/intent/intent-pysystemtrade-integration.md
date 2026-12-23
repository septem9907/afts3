# Intent: integrate pysystemtrade with AFTS3 — from backtest towards paper trading with Interactive Brokers

Author: septem9907 (originator / product owner), drafted with Claude Code.
Date: 2026-12-04. Status: **accepted (rev 2, 2026-12-04)**.
Stage: 1 · Plan (ANT-SDLC). Intent home: `afts3/docs/intent/`. Branch:
`feature/pysystemtrade-integration`.
Parent: `intent-afts3.md` §2.3 (future versions) and §9 (pysystemtrade compatibility path); spec
§13 C4.
Next artifact: `afts3/docs/spec/spec-pysystemtrade-integration.md` (requirements and design), then
`docs/plan/pysystemtrade-integration/plan-pysystemtrade-integration.md`.

Revision history:
- rev 1 (2026-12-04): first draft, from the parent intent, the v3.0 handover, a study of
  pysystemtrade's `develop` branch and a measurement of its pandas-3 compatibility (Appendix A).
- rev 2 (2026-12-04): the owner answered the open questions (D2–D11); Stage A reworked for local
  data only (D6); path P3 chosen (D3); "refactor pysystemtrade first?" answered (D12). Accepted by
  the owner, D12 included.

---

## 1. Problem

AFTS3 v3.0 is complete: an installable `afts3` package that reproduces every strategy of
*Advanced Futures Trading Strategies*, with 793 tests, 55 golden masters and a 46-notebook book. It
stops at the backtest. The parent intent names the next destination — Interactive Brokers (IB),
first a paper account, later live trading — and names pysystemtrade as the reference for everything
a backtest does not need: data pipelines, broker connectivity, order management, process control
and reporting. Notebook 09.3 tells me what pysystemtrade adds, but nothing in AFTS3 connects to it.

I want to start that integration now. What stands in the way (measured on 2026-12-04):

1. **The two code bases do not share one Python environment today.**

   | | AFTS3 (`develop`) | pysystemtrade (my fork's `develop`, `e70f2c8`) |
   |---|---|---|
   | Code | — | identical to upstream `pst-group/pysystemtrade` `develop` at `bbf5cf8` (2026-11-02) |
   | Python | ≥ 3.12 | ≥ 3.11 (upstream CI tests 3.11–3.14, with uv) |
   | pandas | ≥ 3.1 (copy-on-write rules, spec §7) | `>=2.3,<3` |
   | IB client | — | `ib_async>=2,<3` |
   | Storage | Parquet files behind `MarketDataRepository` | MongoDB for state, config and logs; Parquet (or legacy Arctic) for time series |
   | Size | 58 modules, ~6 900 lines in `src/afts3` | ~95 000 lines (`sysproduction` 21k, `systems` 18k, `sysdata` 12k, `sysexecution` 9k, `sysbrokers` 5.6k) |

   pysystemtrade excludes pandas 3, so it cannot be installed next to AFTS3. The obstacle may be
   small: under pandas 3, 111 of upstream's 113 tests pass, the two failures share a one-line cause,
   and a full chapter-15 backtest gives the same positions and P&L as under pandas 2.3. But the
   production code is almost untested, so its pandas-3 behaviour is unknown (Appendix A).
2. **pysystemtrade keeps moving.** Upstream made 186 commits in the 12 months to 2026-11-02 and
   changed 243 of its 589 Python files (41 %), in every package (`sysdata` 81 files, `sysproduction`
   32, `sysbrokers` 31, …). Whatever I add must keep absorbing that stream.
3. **Upstream sets rules for AI agents and contributions.** Its `AGENTS.md` forbids AI agents to
   create, edit or review pull requests, to push, or to run merges in the repository; its
   `CONTRIBUTING.md` asks for no issues or PRs from fully-automated tools, for every AI-assisted
   change to be personally reviewed, understood and tested by the submitter, for no AI-written PR
   text, and for AI use to be disclosed. AFTS3 must never depend on upstream accepting a change.
4. **The data conventions differ in small, dangerous ways.** pysystemtrade stamps daily prices at
   23:00 (e.g. `1982-09-14 23:00:00`), AFTS3 normalises daily stamps to midnight (BUG-010); its
   columns are upper case (`PRICE`, `CARRY_CONTRACT`, `FORWARD`); its costs are split across
   `instrumentconfig.csv` (`PerBlock`, `Percentage`, `PerTrade`) and `spreadcosts.csv`, where AFTS3
   has `commission`, `spread_ticks` and `cost_per_contract`. Silent misalignment is exactly the
   class of bug the v3.0 bug log is full of.
5. **The strategy semantics differ.** pysystemtrade can estimate forecast scalars, instrument
   weights, IDM and FDM from data and has its own defaults (vol estimation, vol floor, buffering);
   AFTS3 keeps the book's fixed values. Without a parity check I cannot say whether a strategy I
   researched in AFTS3 behaves the same when pysystemtrade runs it — and in production that
   difference is real money.
6. **Production needs data AFTS3 does not produce.** Trading needs daily price updates and
   contract-level prices for rolling, fetched from IB. pysystemtrade's pipeline produces them and
   stores them locally (multiple and adjusted prices in its Parquet store); AFTS3 has to read that
   local data, and to hand its own local data to pysystemtrade, without importing pysystemtrade.
7. **The afts2 lesson.** My previous attempt added too many technologies and speculative layers that
   the trading logic never used. This integration has to be incremental, each step delivering
   something I use, and it must not turn AFTS3 into a pysystemtrade clone.

## 2. Proposed outcome

**Principle: pysystemtrade is a neighbour, used as it is.** It runs as itself, from my fork's
`develop` in the sibling checkout `../pysystemtrade` (D5), in its own environment; AFTS3 integrates
with it across a file and process boundary. pysystemtrade is not refactored (D12): my fork stays
upstream's code plus additive pieces. The AFTS3 core (pandas 3, pure functions, the layering of
spec §3.3) does not change and never imports pysystemtrade. All market data stays local on this
Mac (D6). The work comes in stages A → B → C (D2); each ends with a usable result and a gate where
I can stop, change direction or continue.

### 2.1 Stage A — Local data bridge

- **Prerequisite:** the sibling checkout gets its own environment for its `develop` code (Python
  ≥ 3.11, pandas 2.3, `ib_async`). It has none today: the stale `.venv` built for release 1.8.2
  (Python 3.10.16, pandas 2.1.3) was removed on 2026-12-04.
- **AFTS3 → pysystemtrade:** an exporter that writes AFTS3's local data (adjusted prices, carry as
  multiple prices, FX, instrument and cost config) in pysystemtrade's formats, so pysystemtrade runs
  on exactly AFTS3's data (Stage B) and its local store can be seeded from it (Stage C).
- **pysystemtrade → AFTS3:** a read-only `MarketDataRepository` over pysystemtrade's local Parquet
  store (the `parquet_store` path of its private config), in an edge package (working name
  `afts3.integrations.pysystemtrade`) that reads files and never imports pysystemtrade. The
  repository contract tests (parametrised over implementations, spec §4.3) run against it.
- Timestamps, columns, contract ids and costs are mapped explicitly and tested. A **round trip**
  proves both directions: AFTS3 data → written into a pysystemtrade store by pysystemtrade's own
  code (in its environment) → read back by AFTS3 → identical to the original after the documented
  normalisation.
- No market data is taken from pysystemtrade's repository, and none is committed (D6).
- Result: both systems read the same local data, and AFTS3 can read whatever pysystemtrade's IB
  pipeline will store in Stage C.

### 2.2 Stage B — Parity harness ("a second oracle")

- Run the same strategy in pysystemtrade (in its environment, as a subprocess) and in AFTS3, on
  AFTS3's local data exported in Stage A, and compare stage by stage: volatility, raw and scaled
  forecasts per rule (EWMAC, carry, …), combined forecast, position, buffered position, P&L and
  statistics.
- Fixtures are generated by a tool (like `tools/make_golden.py`), stored as Parquet with the
  pysystemtrade commit in their metadata, and never edited by hand.
- Every difference is classified in a **parity log** (`docs/parity-log.md`, IDs `PST-001…`):
  *convention* (e.g. timestamps, a default parameter), *design difference* (estimated vs fixed
  scalars), *bug in AFTS3*, *bug in pysystemtrade* or *open* — the discipline of the v3.0 bug log.
  Bugs in pysystemtrade stay in the log (D10).
- Result: I know, with evidence, which AFTS3 strategies pysystemtrade can run faithfully and how to
  configure it to do so — and I learn what a production system does differently from the book.

### 2.3 Stage C — The P3 production slice on the IB paper account

The production path is **P3, hybrid** (D3): pysystemtrade runs the data pipeline and execution;
AFTS3 computes the optimal positions. Stage C builds the thinnest end-to-end slice of it, on this
Mac (D7), against my IB paper account (D8):

1. pysystemtrade's daily processes update prices from IB for AFTS3's instruments into its local
   store (seeded from AFTS3's local data through Stage A; IB backfill of contract prices as needed).
2. AFTS3 reads that store (Stage A), runs a strategy config and writes its optimal positions to a
   file with a documented schema.
3. **The hook:** pysystemtrade's `run_systems` takes, per strategy, a class named in config
   (`process_configuration_methods/run_systems/<strategy>/object` in `control_config.yaml`,
   overridable in private config). A new class in my fork reads AFTS3's positions file instead of
   running a pysystemtrade backtest — an added module plus config, no edit to upstream code.
4. pysystemtrade's order generator and stack handler turn those positions into orders on the paper
   account, unchanged.
5. A reconciliation report compares AFTS3's intended positions with pysystemtrade's and IB's.

The result is recorded in an architecture decision record (`docs/adr/ADR-001-production-path.md`)
with the evidence. Options considered, for the record:

| Path | What it means | Why not chosen / role |
|---|---|---|
| P1 pysystemtrade is the whole engine | Strategies re-expressed as pysystemtrade configs; pysystemtrade computes positions too. | **Fallback** if the P3 slice fails: two strategy implementations to keep in parity, AFTS3-only rules to port. |
| P2 AFTS3-native production layer | Port the IB adapter, roll pipeline and order handling into AFTS3 under pandas 3. | Not pursued: re-implements the riskiest, most hardened parts. |
| **P3 hybrid (chosen)** | As above. | Reuses the hardened plumbing, keeps the strategy in AFTS3, boundary is a file contract. |

### 2.4 Stage D — Paper trading (a gate; may become its own intent)

The P3 slice runs daily against the paper account for several weeks, with the daily reconciliation
report: intended against actual positions, fills, costs and P&L. No live account is touched in
this intent.

### 2.5 Book and traceability

- A new **Part X — From backtest to broker** (D9), for an inexperienced retail trader:
  pysystemtrade's data model (individual contracts, roll calendars, multiple prices,
  back-adjustment, spot FX); reading the parity log (why two correct systems disagree); the
  production loop (prices → optimal positions → orders → fills → capital and accounting →
  reports); paper-trading operations and failure modes. Same template, exercises with hidden
  checks and separate solutions, executed in CI — on fixtures, never on a live IB connection.
- `docs/pysystemtrade-map.md`: AFTS3 concept ↔ pysystemtrade module, class or config key (e.g.
  `risk.volatility.blended_vol` ↔ `sysquant.estimators.vol.mixed_vol_calc`, used by
  `systems.rawdata`; `MarketDataRepository` ↔ `futuresSimData`), with a test that every referenced
  pysystemtrade path exists at the pinned commit. It plays the role the chapter map plays for the
  book.

## 3. What I want to learn from this

- **pysystemtrade's architecture**: data blobs and sim data, `System` and its stages with caching,
  config defaults and overrides, the production processes and their order (prices → multiple and
  adjusted prices → systems → order generator → stack handler), the MongoDB/Parquet split, logging.
- **Futures data engineering**: individual contract prices, roll calendars and roll parameters,
  multiple prices, Panama back-adjustment, spot FX, data-quality checks (spikes, gaps, stale data).
- **Broker integration**: IB Gateway/TWS (and IBC), client ids, contract resolution (symbol,
  exchange, multiplier, price magnifier), market-data permissions and costs, pacing limits, trading
  hours, paper vs live accounts.
- **Execution and accounting**: instrument → contract → broker order stacks, execution algos,
  partial fills, position reconciliation, locks and overrides, capital and P&L accounting.
- **Operations**: scheduling and process control, backups, monitoring and reports, what to do when
  a step fails at 3 a.m.
- **Engineering**: integrating code with incompatible dependency sets (environments, process and
  file boundaries, contract tests), parity testing two implementations, following a moving upstream
  from a fork without diverging, ADRs.

## 4. Affected users and systems

- **Me** — as learner (Part X), researcher (parity) and future operator (paper trading).
- **`afts3/`** (public GitHub repository, CI on `develop`; this work on
  `feature/pysystemtrade-integration`) — a new edge package, CLI commands, tools, docs (parity log,
  pysystemtrade map, ADR) and Part X. The core packages and every v3.0 result stay unchanged.
- **`pysystemtrade/`** — my fork `septem9907/pysystemtrade`, branch `develop` (D1), checked out as
  the sibling folder `../pysystemtrade` (D5). It follows upstream `develop` through GitHub's "sync
  fork" merges; today its code is upstream's, with no changes of my own (my old `CLAUDE.md` was
  removed as outdated on 2026-12-04). It has no environment yet (§2.1). Additions AFTS3 needs (the P3 hook class, configuration, tests) go on local topic
  branches (`feature-<n>-…`, `bug-<n>-…`) off `develop`, as upstream does. AI agents working there
  follow upstream's `AGENTS.md`: they read, edit and test on local topic branches; pushes, merges
  and fork syncs are mine. The checkout's uncommitted state (a `.gitignore` edit,
  `check-top.ipynb`) is mine and is left alone.
- **IB** — my paper account, with the market-data subscriptions the instruments need (D8).
- **This Mac** (D7) — runs MongoDB, IB Gateway and pysystemtrade's processes for Stages C–D.
  pysystemtrade's production scripts and crontab assume Linux (`sysproduction/linux`), so scheduling
  on macOS is part of Stage C.
- **Data** — local only (D6): AFTS3's own Parquet data, and pysystemtrade's local store filled
  from AFTS3's data and from IB.

## 5. Constraints

1. **Process**: CONSTITUTION and ANT-SDLC — this intent → spec → plan → build/test → review, each a
   committed artifact. Each stage of §2 gets its own plan and an owner gate.
2. **Version control in AFTS3** (D11): all work on `feature/pysystemtrade-integration`, cut from
   `develop`, merged into `develop` by pull request at each stage gate (CI green, reviewed,
   owner-approved); `develop` is merged into the branch when needed; no rebase, force-push or amend
   of shared history; the tag `originals` untouched.
3. **The AFTS3 core never imports pysystemtrade**, and installing AFTS3 never requires it. AFTS3
   stays Python ≥ 3.12 and pandas ≥ 3.1 with its current runtime dependencies; pysystemtrade runs in
   its own environment in the sibling checkout. The integration package sits at the edge (like
   `data.parquet` and `cli`), and `tests/traceability/test_layers.py` is extended to enforce this.
4. **No regressions**: the 793 tests, 55 golden masters, lint and the 93 book items stay green; v3.0
   recipe results do not change.
5. **Pinned and reproducible**: AFTS3 records the pysystemtrade commit it was verified against;
   tools that call pysystemtrade check that the sibling checkout is at that commit (and say so when
   it is not); every parity fixture records the commit. Moving the pin is a deliberate change, made
   after the parity tests pass on the new commit.
6. **CI never needs IB, MongoDB or the sibling checkout.** Anything that needs them is marked and
   skipped in CI; parity fixtures are generated offline, like the golden masters.
7. **Licence**: both projects are GPL-3.0. Modules derived from pysystemtrade carry a notice in the
   spirit of NFR-07 (exact text fixed in the spec, e.g. `Derived from pysystemtrade by Robert Carver,
   GPL-3.0. Modified by septem9907 for AFTS3.`).
8. **Local data only** (D6): no market data is taken from pysystemtrade's repository; data produced
   for or by pysystemtrade (exports, its store, IB data) stays on this Mac, git-ignored, and is
   never committed to a public repository.
9. **Money safety**: no live trading and no order on a live account in this intent. Code that can
   send orders refuses to run against anything but a paper account, and the first paper orders are
   sent under my supervision. IB credentials, account ids, hosts and ports live in git-ignored
   private config, never in a public repository.
10. **pysystemtrade is used as it is** (D12): no restructuring, renaming or rewrite of upstream
    code in my fork; my changes are additive (new modules, configuration, tests) and listed in a
    short `AFTS3-PATCHES.md` in the fork.
11. **Upstream's rules are respected** (§1 item 3): no agent-made issue, pull request, review, push
    or merge in pysystemtrade. No contribution upstream is planned (D4, D10).
12. **Keep it lean**: no layer is built before a stage needs it; no new storage engine in AFTS3
    (MongoDB stays on the pysystemtrade side; DuckDB and polars remain a separate intent).
13. **Education, not advice**: Part X keeps the no-financial-advice stance and puts paper trading
    before real money.

## 6. Success criteria

- **Stage A**: the sibling checkout runs `develop` in its own environment; the round trip (AFTS3 →
  pysystemtrade store → AFTS3) reproduces AFTS3's data for every instrument it holds; the read-only
  repository passes the contract tests; an AFTS3 backtest on data read from the pysystemtrade store
  equals the same backtest on AFTS3's own files; the mapping rules (timestamps, contracts, costs)
  are covered by tests.
- **Stage B**: for a reference strategy (proposed: chapter 11 trend + carry on AFTS3's instruments,
  plus one with buffering), AFTS3 and pysystemtrade agree within documented tolerances at every
  compared stage, or each difference has a classified parity-log entry.
- **Stage C**: on the paper account, one daily cycle runs end to end for AFTS3's instruments —
  pysystemtrade's price update, AFTS3's positions, the hook, pysystemtrade's orders and fills, the
  reconciliation report — and ADR-001 is committed with the evidence and accepted by me.
- **Stage D** (if reached): N weeks (I set N) of daily paper runs with no unexplained position
  break.
- Throughout: `uv run pytest`, lint and the book stay green; CI is green on every pull request into
  `develop`; the Part X notebooks execute in CI.
- I can explain pysystemtrade's data flow and production loop and say, for any AFTS3 strategy,
  whether and how pysystemtrade can run it.

## 7. Out of scope

- Live trading, or any order on a live account.
- Refactoring pysystemtrade (D12), porting it into AFTS3 (P2), or committing straight to the fork's
  `develop` or `master`.
- Market data from pysystemtrade's repository (D6), and widening the universe beyond AFTS3's
  instruments (a later intent, from IB data).
- Any issue or pull request upstream, including pandas-3 support (D4, D10).
- DuckDB, polars, cloud deployment and containers for production (may come with Stage D's own
  intent).
- New strategies beyond those already in AFTS3.

## 8. Ideas worth considering (for the spec)

- **Calling pysystemtrade**: the sibling checkout's own uv environment (`uv sync` with the extras
  it needs, e.g. `parquet`, `dev`), invoked from AFTS3 tools as a subprocess (`uv run --project
  ../pysystemtrade …`); the location from an environment variable (e.g. `AFTS3_PST_ROOT`, default
  `../pysystemtrade`).
- **The boundary protocol**: files first (Parquet plus a JSON manifest naming the commit, config
  and inputs), subprocess calls second, no service or RPC until a stage needs one. The positions
  file of Stage C is the main contract: instrument code, date, optimal position, strategy name.
- **Reuse the v3.0 machinery**: `tools/golden` fixture I/O and metadata for parity fixtures;
  `tests/golden.py` comparison helpers; the bug-log guard pattern for the parity log; the
  repository contract tests for the new repository.
- **Codes already line up**: AFTS3's canonical codes and catalogue columns were chosen to mirror
  pysystemtrade (spec §4.2: `SP500_micro`, `US10`, `VIX` …), and the multiple-prices layout (price,
  carry and forward with contract ids) matches AFTS3's carry schema with its optional `forward`
  columns.
- **Characterisation tests in the fork** for the production path P3 relies on (the hook class, the
  order generator given a set of optimal positions): additive files that never conflict with
  upstream, and an early warning when an upstream sync changes behaviour I depend on.
- **Reconciliation report** in `afts3.reporting`: intended against actual positions and P&L.
- **Following upstream from the fork**: sync my fork's `develop` regularly (GitHub "sync fork" or
  an `upstream` remote; merge, never rebase); because my changes are additive, syncs rarely
  conflict; AFTS3 moves its pin only after its parity tests pass.
- **Retail realism**: micro contracts, market-data subscription costs and minimum capital shown
  before any paper trading starts.

## 9. Decisions

| # | Question | Decision |
|---|---|---|
| D1 | Which pysystemtrade to build on | My fork's `develop` branch, kept in step with upstream `develop`; the fork's `master` (1.8.2) is not used (owner, 2026-12-04). |
| D2 | Order of priorities | Stages **A → B → C**: data bridge, then parity, then the production slice (owner). |
| D3 | Production path | **P3, hybrid**: pysystemtrade for data pipeline and execution, AFTS3 for optimal positions (owner). P1 is the fallback. |
| D4 | pandas-3 support upstream | **Not during Stages A–C; revisit after ADR-001.** P3 with a separate environment does not need it; upstream's contribution policy would make it substantial personal work; Appendix A keeps the option open (decided by Claude at the owner's request, 2026-12-04). |
| D5 | Where pysystemtrade lives | The **sibling checkout** `../pysystemtrade` (owner). |
| D6 | Data | **Local data only**; no market data from pysystemtrade's repository (owner). Read as: AFTS3's own local data, exported to pysystemtrade where needed, plus pysystemtrade's local store filled from that data and from IB; nothing committed. |
| D7 | Infrastructure | MongoDB, IB Gateway and pysystemtrade's processes run on **this Mac** (owner). |
| D8 | IB account | A paper account and the needed market-data subscriptions are available (owner). |
| D9 | Book | A new **Part X** (owner). |
| D10 | Bugs found in pysystemtrade | Kept in the **parity log** only; not reported upstream (owner). |
| D11 | Branch in AFTS3 | `feature/pysystemtrade-integration` (owner); created from `develop` on 2026-12-04. |
| D12 | Refactor pysystemtrade before integrating? | **No** (proposed by Claude, accepted by the owner, 2026-12-04). Use the fork as it is, with additive changes only. Upstream changed 41 % of its Python files in 12 months, so a refactor would conflict with most upstream syncs and turn the fork into a hard fork without upstream's fixes; the production code it would touch is almost untested; P3 needs no refactor (the hook is a config-loaded class); and it would delay Stages A–C without producing anything I use. |

## 10. Questions for the spec

1. **Seeding pysystemtrade's store**: P3 needs individual contract prices for rolling; AFTS3 holds
   adjusted prices and carry/price contract pairs only. How much comes from AFTS3's local data and
   how much from an IB backfill?
2. **Which instruments and how much capital** for the paper slice (micro contracts, minimum
   capital per instrument)?
3. **Scheduling on macOS**: launchd, cron or pysystemtrade's own process control, in place of its
   Linux scripts?
4. **Positions file schema and timing**: when AFTS3 must have written positions for
   pysystemtrade's `run_systems` and order generator to pick them up, and what happens when it has
   not.

---

## Appendix A. pandas-3 compatibility of pysystemtrade (measured 2026-12-04)

**What was measured.** Upstream `develop` at `bbf5cf8`, the same code as my fork's `develop`
(`e70f2c8`), extracted into a scratch folder. Two environments, identical (Python 3.12.11, numpy
2.5.5, scipy 1.18.1, upstream's extras `dev`, `parquet`, `flask`) except pandas 2.3.3 against
pandas 3.1.2 (forced with a uv override past the `pandas<3` pin).

**Upstream's test suite** (`pytest --runslow`, upstream's own test paths, doctests included):

| | pandas 2.3.3 | pandas 3.1.2 |
|---|---|---|
| passed | 113 | 111 |
| failed | 0 | 2 |
| skipped | 30 | 30 |
| expected failures (`xfail`) | 3 | 3 |

- Both failures (`systems/tests/test_mp_optimise_over_time.py::test_mp_optimisation` and
  `::test_pickling`) have one cause: `returnsForOptimisation.__reduce__` in `sysquant/returns.py`
  copies pandas' private attribute `_is_copy`, which pandas 3 removed with copy-on-write. Deleting
  that line makes both tests pass under both pandas versions.
- The 30 skipped tests only run on Windows; the 3 expected failures are file-utility tests upstream
  marks `xfail` ("Cannot work with old or new implementation").
- pandas 3 reports four distinct `Pandas4Warning` sites: three `inplace=` uses
  (`csv_roll_parameters.py`, `csv_instrument_data.py`, `optimise_over_time.py`) and one `infer_freq`
  return type (`syscore/pandas/frequency.py`). They matter for pandas 4, not 3.

**A full backtest compared value by value.** The chapter-15 example system
(`systems.provided.futures_chapter15.basesystem.futures_system`: 6 instruments, 7 rules, upstream's
bundled CSV data). 85 series per environment: prices, volatility, the capped forecast per rule, the
combined forecast, subsystem, notional and buffered positions, instrument and portfolio P&L.

- 79 series are identical within 1e-12; the other 6 (EWMAC forecasts, values within ±20) differ by
  at most 1.1e-11 — floating-point rounding. Positions and P&L are identical.
- pandas 3 parses the dates at microsecond rather than nanosecond resolution: the same instants in
  a different unit. Harmless here, but any data boundary should test for it.

**Limits.**
- 94 of the 146 collected tests cover `syscore`. The production code — `sysproduction`,
  `sysexecution`, `syscontrol` and the Parquet and MongoDB stores, about 30 000 lines — has almost
  no tests and was not exercised.
- 17 classes subclass `pd.Series` or `pd.DataFrame` (adjusted and multiple prices, account curves,
  roll calendars …). pandas 3 discourages the pattern and AFTS3 forbids it (spec §7); the one
  failure came from such a class.
- Only one example system was compared; estimated systems (forecast scalars and weights fitted
  from data) were run by the tests but not compared value by value.

**Reproduce.** Extract the commit (`git archive <commit>` into an empty folder); create two uv
virtual environments with Python 3.12; in each, `uv pip install -e ".[dev,parquet,flask]"`, adding
`--override` with a file containing `pandas>=3` for the second; run `pytest --runslow` from the
extracted folder in each; run the chapter-15 system in each, save the series as plain arrays, and
compare them with a tolerance of 1e-12.
