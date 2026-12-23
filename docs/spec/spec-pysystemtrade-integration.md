# Spec: AFTS3 × pysystemtrade integration — requirements and design

Author: septem9907 (product owner), drafted with Claude Code.
Date: 2026-12-04. Status: **accepted (2026-12-04); amended 2026-12-04 at plan approval** (§4.2,
§5.2, §15: owner decisions 2–4 of `docs/plan/pysystemtrade-integration/plan-pysystemtrade-integration.md`); amended
at the Stage A gate (§4.2, §4.3, §7) to the implemented daily rule; amended at the M8 gate
(§4.2, §4.4, §7: pysystemtrade's business-day rule for prices, the pin accepts the bridge branch);
amended at the M9 gate (§4.2, §4.4, §7: carry follows pysystemtrade's per-business-day mean of the
annualised roll, the pin also refuses modified tracked `*.yaml`, `*.yml` and `*.csv` files);
amended 2026-12-09 (owner decision, plan Task 29): §4.4, the pin check accepts the fork's root `.gitignore` and a deleted root `CLAUDE.md`;
amended in Stage C (§6.3: `update_sampled_contracts` runs after the multiple prices exist, the
scripts are called as functions, `pst-bootstrap.md`; §6.6 and §13 C3: the report entry point is
`python -m afts3_bridge.report`, `strategy_report` is left out of `run_reports` for this strategy;
§6.6: the audit copy of the targets file precedes the position writes, and the hook's added refusals (extra optimal positions, price, config hash), exclusive audit copy and `max_executions: 1`; §6.7: the rule is the
constant `PAPER_ACCOUNT_PREFIXES`, empty until the owner confirms the Gateway's id form);
amended 2026-12-07 (owner decisions, plan Task 18): §6.6 step 5 and §13 C9, the hook's freshness check;
amended in Task 18 fix round 1 (Ruling 70): the check compares each instrument's last raw
adjusted-price stamp with the date the session's cutoff carries in the machine's local zone;
amended in Task 20 (Ruling 67): §6.7, the order processes start through the guarded entry point
`python -m afts3_bridge.run_guarded <process>`, which runs the guard in the same Python process;
the guard runs once, at the start;
amended in the fix wave after the whole-change review of Tasks 18–22 (Ruling 72): §6.6 step 5
states the freshness check's limits and a warning on every run while the override is above 0;
§6.7 names the unguarded order menus of `interactive_order_stack`;
amended in Task 25 (Rulings 78–79): §6.7, the guarded entry point refuses to start
`update_strategy_orders` or `run_strategy_order_generator` while an AFTS3 band is older than its
session's cutoff (the band-age check, after the guard and before the process);
amended in Task 25 fix round 1 (Rulings 84–86): §6.7, a `run_systems` object is resolved as
`run_systems` resolves it (the hook or a subclass is checked, an object that does not resolve to a
class refuses), a band dated after the time now refuses, and the check guards the launch of
`run_strategy_order_generator`, not its trade;
amended in Task 26 (Rulings 75, 78, 79, 81): §6.6 step 5 and §6.7, one stamp zone: the private-config
key `price_stamp_timezone` (an IANA name, required, no default) names the zone every pysystemtrade
process on this machine stamps prices in; the hook refuses when the process's local zone has another
UTC offset at the time now or at 00:00 UTC of any day 400 days either side (before AFTS3 runs;
Ruling 87) or at an instrument's last price stamp, and the guarded entry point checks it first,
before the guard and over the same days, for every process it starts, now including the price
update `update_historical_prices`;
amended in Task 27 (Rulings 76, 78, 89–92): §6.7, the stack handler repeats the guard on its own
connection: first, every N minutes while not paused (N, the guard method's frequency in the private
control config, 0 to 60) and right before each method that runs on completion (the end-of-day
clean-up that cancels broker orders); it starts only under process-control GO; a refusal stops it
sending for the rest of the process (every stack-handler method refuses, the clean-up included),
sets process control to STOP before the next method, ends the process and makes the guarded entry
point exit non-zero; the guard runs once, at the start, only for the other processes;
amended in the final fix wave after the whole-change review of Tasks 23a–28 (Ruling 95): §6.7 names
`interactive_order_stack` menu 42 (the end-of-day process, which cancels broker orders) among the
unguarded menus and `interactive_manual_check_historical_prices` among the unguarded stamp writers;
§6.6 step 5 states that pysystemtrade stores `datetime.fromtimestamp` stamps, with the residual of
a zone whose standard offset changes; §13 C9 names the band-age check, the stamp zone and the
handler's repeated guard;
amended 2026-12-20 (owner request, plan Task 30): §6.7 and §13 C9, the guarded entry point refuses
to start `update_strategy_orders` or `run_strategy_order_generator` while a recorded position file is
damaged, or ends in a row after which the next fill could not be recorded, or while the strategy and
contract positions disagree (the position check, after the band-age check and before the process);
amended 2026-12-24 (enhancement plan, Tasks 12 and 13): FR-I04 and §4.4, `afts3 pst check` compares
the main packages with a recorded environment; §6.6 step 5, the zone of a scheduled job without `TZ`;
§6.7, the repeated hour among the reasons for a band after the time now.
Stage: 2 · Design (ANT-SDLC). Input:
[`docs/intent/intent-pysystemtrade-integration.md`](../intent/intent-pysystemtrade-integration.md)
rev 2 (accepted). Branch: `feature/pysystemtrade-integration`.
Next artifact: `docs/plan/pysystemtrade-integration/plan-pysystemtrade-integration.md` (one section per stage).

This spec turns the accepted intent into requirements and a design a build plan can be written
against. *I§n* points to the intent, *D1–D12* to its decisions (§9 there), *S§n* to the v3.0 spec
(`docs/spec/spec-afts3.md`). **Areas of concern are in §13 — please read those first**, then the
calls Claude made on the owner's behalf (§14).

Decision taken while writing this spec:

| # | Question | Decision |
|---|---|---|
| D13 | Where pysystemtrade's production price history comes from, given that AFTS3's local data ends in 2022 (daily SP500 and US10 2022-09-30, GAS_US 2022-09-09, the rest 2022-11-03) and IB serves expired futures only for two years after expiry | **IB only, a fresh start** (owner, 2026-12-04): pysystemtrade's IB seeding builds about one to two years of history; AFTS3's 2022 data serves Stages A–B and is not joined to it. |

The intent's questions for the spec (I§10) are answered in: seeding the store → §6.3 (D13);
instruments and capital → §6.2 and §13 C8; scheduling on macOS → §6.8 and §13 C6 (by hand in Stage
C, scheduled in Stage D); targets file schema and timing → §6.5 and §6.6 (the hook calls AFTS3 when
`run_systems` runs, so there is no separate timing to coordinate).

---

## 1. Scope summary

On branch `feature/pysystemtrade-integration`, merged into `develop` by pull request at each stage
gate (D11):

1. **Stage A — Local data bridge.** AFTS3 writes its local data in pysystemtrade's file formats
   and reads pysystemtrade's local Parquet store through its `MarketDataRepository` protocol; a
   round trip proves the two directions agree.
2. **Stage B — Parity harness.** The same strategies run in both systems on AFTS3's data; every
   stage of the pipeline is compared; each difference is classified in a parity log.
3. **Stage C — The P3 production slice.** On this Mac (D7), against the IB paper account (D8):
   pysystemtrade's price history is built from IB only (D13), pysystemtrade updates prices daily,
   a new `run_systems` class in my fork asks AFTS3 for target positions, and pysystemtrade's order
   generator and stack handler trade them on the paper account. An ADR records the outcome.
4. **Part X** of the book, written alongside the stages (D9).

Stage D (weeks of daily paper trading, I§2.4) is a gate after this spec; its scheduling and
monitoring get their own intent or plan.

Out of scope (I§7): live accounts; refactoring pysystemtrade (D12); market data from
pysystemtrade's repository (D6); widening the universe; upstream issues or pull requests (D4,
D10); `dynamic_optimisation` strategies in production (§6.4); DuckDB, polars, containers.

## 2. Requirements

### 2.1 Functional

| ID | Requirement | Stage | Intent |
|---|---|---|---|
| FR-I01 | Export AFTS3 local data for chosen instruments in pysystemtrade's CSV layout: adjusted prices, multiple prices, spot FX, and instrument and spread-cost config rows (§4.1). | A | I§2.1 |
| FR-I02 | Read pysystemtrade's local Parquet store through `MarketDataRepository` (`PstParquetRepository`), with the mappings of §4.2. | A | I§2.1 |
| FR-I03 | Round trip: AFTS3 data → written into a scratch pysystemtrade store by pysystemtrade's own code → read back by AFTS3 → equal to the original after the documented normalisation (§4.3). | A | I§2.1 |
| FR-I04 | `afts3 pst check`: report the sibling checkout's location, its commit against the pinned commit, whether its environment imports pysystemtrade, and whether its main packages have the recorded versions (a difference is a warning; amended 2026-12-24). | A | C5 |
| FR-I05 | Parity harness: a tool runs a parity case in pysystemtrade (subprocess, its environment) on exported AFTS3 data and stores its stage outputs as fixtures (§5.3). | B | I§2.2 |
| FR-I06 | Parity tests compare AFTS3's stage outputs with the fixtures; every tolerance or skip cites a parity-log ID (§5.4). | B | I§2.2 |
| FR-I07 | Parity log `docs/parity-log.md` with a guard test, in the format of §5.5. | B | I§2.2 |
| FR-I08 | Target positions: from the latest data, AFTS3 computes per instrument the optimal position and its buffer band, for methods `none` and `buffering` (§6.4). | C | I§2.3 |
| FR-I09 | `afts3 pst positions <config> --store <path> --capital <x> --out <file>` writes the target-positions file (§6.5). | C | I§2.3 |
| FR-I10 | In my fork, on a topic branch: a `run_systems` class `runSystemAFTS3` that calls FR-I09 and writes pysystemtrade buffered optimal positions (§6.6). | C | I§2.3 |
| FR-I11 | Bootstrap runbook: build pysystemtrade's store for the paper instruments from IB only, with pysystemtrade's own tools (§6.3). | C | D13 |
| FR-I12 | Paper-account guard: nothing in this work writes optimal positions or starts order processes unless the connected IB account is a paper account (§6.7). | C | C9 |
| FR-I13 | Reconciliation report: AFTS3's intended band against pysystemtrade's recorded strategy positions, per instrument and day (§6.8). | C | I§2.4 |
| FR-I14 | `docs/adr/ADR-001-production-path.md` with the Stage C evidence (§6.9). | C | I§2.3 |
| FR-I15 | `docs/pysystemtrade-map.md`: AFTS3 concept ↔ pysystemtrade module, class or config key, with a test that every referenced path exists at the pinned commit (§9). | A–C | I§2.5 |
| FR-I16 | Book Part X notebooks (§10). | A–C | D9 |

### 2.2 Non-functional

| ID | Requirement |
|---|---|
| NFR-I01 | AFTS3's runtime dependencies stay exactly those of S§2.2 NFR-01: no pysystemtrade, `ib_async`, `pymongo` or other new package. |
| NFR-I02 | Layering: a new edge package `afts3.integrations`; no core package imports it (§3.4); `tests/traceability/test_layers.py` enforces it. |
| NFR-I03 | CI needs no IB, no MongoDB and no sibling checkout. Tests that need the checkout carry the marker `pysystemtrade` and skip when `AFTS3_PST_ROOT` is unset; when it is set and the checkout is neither at the pinned commit nor on a bridge branch descending from it (§4.4) they fail (§11). |
| NFR-I04 | The two environments exchange **files only** (CSV, Parquet, JSON) — never pickles or imported objects. |
| NFR-I05 | No secret in either repository: IB host, port, client id and account id live in pysystemtrade's git-ignored `private/` config; AFTS3 never reads them. |
| NFR-I06 | Warning-free under pandas 3 as S§2.2 NFR-02; Parquet written by pysystemtrade (pandas 2.3, `coerce_timestamps="us"`) is read without warnings. |
| NFR-I07 | Public functions in `afts3` keep the docstring rule (`AFTS: new` for code with no original); where a pysystemtrade counterpart exists, a second line `PST: <module.path>` names it (feeds FR-I15). |
| NFR-I08 | GPL-3.0. Code copied or adapted from pysystemtrade starts with exactly `Derived from pysystemtrade (https://github.com/pst-group/pysystemtrade), GPL-3.0. Modified by septem9907 for AFTS3.` Format writers and readers written from pysystemtrade's documented formats are not derived code. |
| NFR-I09 | `afts3 pst positions` finishes in under 60 s for up to five instruments on this Mac (it runs inside pysystemtrade's `run_systems` window). |
| NFR-I10 | v3.0 is unchanged: 793 tests, 55 golden masters and the 93 book items stay green; no recipe result changes. |

## 3. Architecture

### 3.1 Design principles

- **pysystemtrade is a neighbour, used as it is** (I§2, D12). AFTS3 talks to it through files and
  subprocesses. In my fork, only additive files change.
- **Data flows one way per stage.** Stage A–B: AFTS3 data → pysystemtrade. Stage C: IB →
  pysystemtrade's store → AFTS3 → target-positions file → pysystemtrade → IB paper account.
- **The core stays pure.** New calculation code (target positions, buffer band) lives in the
  existing core packages and knows nothing about pysystemtrade; everything that knows pysystemtrade
  formats, paths or processes lives in `afts3.integrations` or in the fork.
- **Fail loudly, write nothing.** Any mismatch (stale prices, wrong commit, unknown instrument,
  non-paper account) stops the step before anything is written to pysystemtrade.

### 3.2 Components and boundaries

```
 this Mac
 ┌──────────────────────── afts3/ (pandas 3) ───────────────────────┐
 │ core: backtest.targets, trading.buffering.buffer_band             │
 │ edge: integrations.pysystemtrade (export, PstParquetRepository,   │
 │       targets file, pin check, pst runner)   cli: `afts3 pst …`   │
 │ tools/pst/: drivers executed by pysystemtrade's Python            │
 └───────────┬───────────────────────▲──────────────────┬────────────┘
   CSV export│(A, B)        Parquet  │read (A, C)       │targets JSON (C)
             ▼                       │                  ▼
 ┌──────────────────── ../pysystemtrade/ (pandas 2.3) ──────────────┐
 │ fork develop + additive package afts3_bridge/ (runSystemAFTS3)   │
 │ Parquet store (prices, positions) · MongoDB (contracts, stacks)  │
 └──────────────────────────────┬────────────────────────────────────┘
                                │ ib_async
                         IB Gateway (paper)
```

### 3.3 Repository layout changes

AFTS3 (new or changed):

```
src/afts3/
├── backtest/targets.py              # latest_targets(config, repo) -> TargetPositions (core)
├── trading/buffering.py             # + buffer_band(); buffer_position() uses it (no result change)
├── integrations/__init__.py
├── integrations/pysystemtrade/
│   ├── __init__.py                  # PINNED_COMMIT, pst_root()
│   ├── formats.py                   # column names, collections, timestamp rules (§4)
│   ├── export.py                    # FR-I01
│   ├── repository.py                # PstParquetRepository (FR-I02)
│   ├── targets_file.py              # schema, write/read/validate (§6.5)
│   ├── runner.py                    # run a driver in the sibling environment; pin check
│   └── reconcile.py                 # FR-I13
└── cli.py                           # + `afts3 pst check|export|positions|reconcile`
tools/pst/                           # drivers run by pysystemtrade's Python (§4.3, §5.3)
tools/make_pst_parity.py             # FR-I05
tests/unit/integrations/…            # format, mapping, targets-file, CLI tests (no checkout needed)
tests/integration/test_pst_roundtrip.py   # marker pysystemtrade
tests/parity/                        # FR-I06 (marker parity; runs from fixtures in CI)
tests/fixtures/parity/<case>/        # never edited by hand
examples/configs/pst_paper_trend_carry.yaml   # the Stage C strategy (§6.2)
docs/parity-log.md · docs/pysystemtrade-map.md · docs/adr/ADR-001-production-path.md
docs/runbooks/pst-bootstrap.md · docs/runbooks/pst-daily-cycle.md
book/10_*.py / .ipynb + solutions
```

My fork (`../pysystemtrade`, topic branch `feature-afts3-bridge`, merged into `develop` by me):

```
afts3_bridge/                        # new top-level package: never touched by upstream
├── __init__.py
├── run_system_afts3.py              # runSystemAFTS3 (FR-I10), NFR-I08 notice
├── report.py                        # minimal strategy report for the AFTS3 strategy (§13 C3)
├── examples/private_config.yaml.example        # no secrets, placeholders only
├── examples/private_control_config.yaml.example
└── tests/test_run_system_afts3.py   # characterisation tests (no IB, no MongoDB)
AFTS3-PATCHES.md                     # every change of mine in the fork
```

### 3.4 Dependency rules

```
integrations ← cli          (cli may import integrations; nothing else may)
integrations → constants, timeseries, instruments, data (incl. data.parquet), config, backtest, trading
backtest.targets → the existing backtest/trading/config imports only (no integrations)
```

In `tests/traceability/test_layers.py`: `ALLOWED` gains `"integrations": _ALL | {"config"}`
(every core package plus `config`; not `chapters`, `reporting` or `cli`), `PARQUET_USERS` gains
`"integrations"`, and no other layer's set gains `integrations`. The rule "nothing in the core
imports `data.parquet`" is unchanged (`integrations` is not core). A mutation check shows the test
fails when a core module imports `afts3.integrations`.

## 4. Stage A — local data bridge

### 4.1 Export (AFTS3 → pysystemtrade CSV)

`afts3 pst export --instruments SP500_micro,US10,GAS_US --to <dir>` (default instruments: those
of a `--config`). Layout and columns follow pysystemtrade's repository CSVs:

| File | Columns | From AFTS3 |
|---|---|---|
| `adjusted_prices_csv/{CODE}.csv` | `DATETIME,price` | daily `adjusted` |
| `multiple_prices_csv/{CODE}.csv` | `DATETIME,CARRY,CARRY_CONTRACT,PRICE,PRICE_CONTRACT,FORWARD,FORWARD_CONTRACT` | carry table: `carry`, `carry_contract`, `price`, `price_contract`, `forward`, `forward_contract` (empty where AFTS3 has no forward) |
| `fx_prices_csv/{CCY}USD.csv` | `DATETIME,PRICE` | `fx/{ccy}usd` |
| `csvconfig/instrumentconfig.csv` | `Instrument,Description,Pointsize,Currency,AssetClass,PerBlock,Percentage,PerTrade,Region` | catalogue: `multiplier`→`Pointsize`, `asset_class`, `region`, `currency`; `PerBlock`, `Percentage`, `PerTrade` all `0` |
| `csvconfig/spreadcosts.csv` | `Instrument,SpreadCost` | `cost_per_contract / multiplier` |

**Costs.** pysystemtrade charges per contract traded `SpreadCost × Pointsize` plus a commission
(the largest of `PerBlock`, `PerTrade` and `Percentage`). AFTS3's catalogue holds only a total
`cost_per_contract` for these instruments (its `commission` and `spread_ticks` are empty), so the
whole cost goes into `SpreadCost` and the commissions are zero: pysystemtrade's cost per contract
then equals AFTS3's by construction. An instrument without `cost_per_contract` (catalogue or
config) is refused.

Rules: `DATETIME` is the AFTS3 date at 00:00 (AFTS3's own stamp; no invented time of day);
contract ids are written as 8-digit `YYYYMMDD` strings (AFTS3 holds `Int64` `YYYYMM00`, the same
ids); rows are AFTS3's rows (carry keeps its own calendar, S NOTE-002). Instruments with several
series (`VIX_C1..C3`) and synthetic instruments are refused with a clear error. Exported files are
local working files under `outputs/` or a temp dir, git-ignored (D6).

### 4.2 Read (pysystemtrade Parquet store → AFTS3)

Store layout (pysystemtrade `ParquetAccess`): `<store>/<collection>/<identifier>.parquet`, written
with the time index in the file.

| AFTS3 method | Collection / identifier | Mapping |
|---|---|---|
| `daily_prices(code)` | `futures_adjusted_prices/{CODE}` (`price`) and `futures_multiple_prices/{CODE}` (`PRICE`) | `adjusted` = `price`, `current` = `PRICE`; rows are the adjusted prices' dates, `current` NaN where the multiple prices have no row |
| `carry(code)` | `futures_multiple_prices/{CODE}` | `PRICE`→`price`, `CARRY`→`carry`, `FORWARD`→`forward`, `*_CONTRACT` strings → `Int64`; on a business day with two or more stamps `carry` is set so that AFTS3's annualised carry is pysystemtrade's mean of the annualised roll over the day (`formats.daily_carry`, PST-017) |
| `fx_rate(ccy)` | `spotfx_prices/{CCY}USD` (`price`) | `rate` = `price`; USD as in `ParquetRepository` |
| `catalogue()`, `example_returns()` | — | delegated to AFTS3's local `ParquetRepository` (costs and metadata stay AFTS3's) |
| `hourly_prices(code)` | — | `KeyError` with a message: not offered by this repository |
| `available(kind)` | directory listing | `daily`/`carry`: instruments with both collections; `fx`: currencies; `hourly`: `[]` |

**Timestamps (the BUG-010 class of error):** adjusted and multiple prices are normalised to one row
per **business day** that has a stamp, as pysystemtrade does (`resample("1B").last()`,
`syscore.pandas.frequency.resample_prices_to_business_day_index`): a Saturday or Sunday stamp
belongs to the Friday before, each column holds its **last valid value** of the bin (a column is NaN
only when it has no valid value there), midnight stamp (`formats.daily_index`). A business day with
no stamp gives no row (pysystemtrade makes a NaN row; PST-004), so one-stamp-per-weekday data are
unchanged. pysystemtrade's production stores can hold intraday stamps (IB closes, merged daily and
hourly bars). A contract column takes its value from the stamp of its price's last valid value
(`formats.daily_multiple_prices`). Of two equal stamps the later one wins. **Carry follows
pysystemtrade's daily carry** (`formats.daily_carry`): pysystemtrade computes the annualised roll on
the raw stamps and averages it per business day (`systems.rawdata.RawData.daily_annualised_roll`,
`resample("1B").mean()`), so on a business day with two or more stamps the carry table's `carry` is
`price − mean × d` (`d` the distance of the row's own contracts in years), which makes AFTS3's
`annualised_carry` return that mean; it is NaN where the mean is not finite or `d` is zero or
missing. A day with one stamp keeps its `CARRY`, so one-stamp-per-day data still round-trip exactly
(PST-017). **Spot FX is the exception**: pysystemtrade resamples only daily prices, so FX keeps
one row per calendar day with a stamp (`formats.calendar_daily_index`; a Sunday FX stamp stays its
own row). The rule is logged as
convention `PST-001` and `PST-004`. Tz-aware indexes are refused (`align_to_index` already raises on
mixed zones).

The repository validates every frame against the S§4.1 schemas (index names `date`) before
returning it. The contract tests in `tests/unit/test_repository_contract.py` gain a `"pst"` entry
in `CASES`: a fixture store written by the test in pysystemtrade's layout from AFTS3's own data (no
checkout needed; the existing hourly test skips because `available("hourly")` is empty).

### 4.3 Round trip (FR-I03)

`tests/integration/test_pst_roundtrip.py` (marker `pysystemtrade`):

1. export three instruments (SP500_micro, US10, GAS_US) and EUR FX to a temp dir (§4.1);
2. run the driver `tools/pst/csv_to_store.py` with the sibling's Python: it reads the CSVs with
   pysystemtrade's own CSV classes and writes them with its own Parquet classes into a temp store
   (`ParquetAccess(<temp>)`; no private config, no MongoDB);
3. read the temp store with `PstParquetRepository`;
4. assert equality with AFTS3's own `ParquetRepository` for every column and row, within 1e-12,
   after normalisation; any unavoidable difference gets a `PST-` entry before it gets a tolerance.

### 4.4 Sibling checkout and pin

- Location: `AFTS3_PST_ROOT`, default `../pysystemtrade` relative to the AFTS3 checkout (D5).
- Environment (owner action, once): `uv venv --python 3.12` and
  `uv pip install -e ".[parquet,dev]"` inside the checkout (no lock file is written into the fork).
  The versions in which the bridge tests passed are recorded in AFTS3, `tools/pst/environment-tested.txt`;
  `afts3 pst check` compares pandas, numpy, pyarrow, `ib_async` and pymongo with them (amended 2026-12-24).
- `afts3.integrations.pysystemtrade.PINNED_COMMIT` holds the commit AFTS3 was verified against;
  `runner.py` compares it with `git -C <root> rev-parse HEAD` before every driver call. HEAD may be
  the pin, or a descendant of it whose `git diff --name-status --no-renames -z <pin> HEAD` lists only paths under
  `afts3_bridge/`, `AFTS3-PATCHES.md`, the root `.gitignore` (added or modified) and the root
  `CLAUDE.md` with status `D` (the fork's bridge branch and the owner's housekeeping commit of
  2026-12-09: neither file is pysystemtrade code); anything else, a modified or re-added `CLAUDE.md`
  and a nested `.gitignore` included, stops with HEAD, the pin and the
  offending paths in the message, and so does a tracked `*.py`, `*.yaml`, `*.yml` or `*.csv` file
  with a staged or unstaged change, a deletion included (`git status --porcelain`): pysystemtrade's
  defaults, system configs and `csvconfig` files change parity runs and production. The owner's
  other uncommitted files (untracked files of any kind included) are accepted. Moving the pin is a
  commit in AFTS3 after the parity tests pass (I§5.5); the steps are in `docs/runbooks/pst-move-pin.md`.
- Drivers run as `<root>/.venv/bin/python <afts3>/tools/pst/<driver>.py <args>`; arguments and
  results are files and exit codes.

## 5. Stage B — parity harness

### 5.1 Parity cases

| Case | Strategy | Why |
|---|---|---|
| `p1-ewmac` | SP500_micro, one rule EWMAC 16/64, no buffering, fixed capital | isolates volatility, one forecast, scaling and sizing |
| `p2-ch11` | `examples/configs/ch11_trend_and_carry.yaml` (SP500_micro, GAS_US; carry 5/20/60/120, EWMAC 16/32/64; FDM; buffering 0.1) | the book's trend + carry system, the reference of I§6 |

### 5.2 Configuring pysystemtrade like AFTS3

The driver builds a pysystemtrade `System` with `csvFuturesSimData(csv_data_paths=…)` on the
exported files and a config that pins pysystemtrade to AFTS3's fixed values: forecast scalars from
`afts3.forecasts.scaling` (no estimation), fixed forecast weights and FDM equal to AFTS3's, fixed
instrument weights and IDM, AFTS3's capital and risk target, cap ±20, buffering with
pysystemtrade's `forecast` buffer method (buffer = fraction × average position, AFTS3's band; its
`position` method sizes the buffer from the optimal position instead) and fraction 0.1. Where pysystemtrade has no switch to match AFTS3 (e.g. its volatility estimator's
defaults, its carry smoothing), the difference is measured and logged, not hidden. The mapping of
every config key is a table in `docs/pysystemtrade-map.md`.

### 5.3 Harness and fixtures

`uv run python tools/make_pst_parity.py <case…>`: exports the case's instruments, runs
`tools/pst/run_case.py` in the sibling environment, and writes
`tests/fixtures/parity/<case>/` — one Parquet file per stage and instrument (`vol`,
`forecast_<rule>` raw and capped, `combined_forecast`, `position`, `buffered_position`,
`pnl`), plus `meta.json` (case, pysystemtrade commit, AFTS3 commit and `afts3_dirty` (whether the AFTS3 tree had uncommitted changes), `created_utc`, instruments, rules, `config` with the AFTS3 and pysystemtrade configs and `run_options`, `export_rules`, `stages` (the method and units of each stage), `driver_versions`). Fixtures
are never edited by hand, like golden masters.

### 5.4 Parity tests

`tests/parity/test_parity.py`, parametrised by case, with its tolerances in
`tests/parity/tolerances.py` (marker `parity`, part of the default run, reading fixtures only):
recompute each stage with AFTS3 on its own data and compare on common dates. Default tolerance
rtol 1e-9, atol 1e-9 (as `tests/golden.py`); every wider tolerance or skipped stage names a `PST-`
entry, and a guard test fails if a tolerance has no entry. Besides this end-to-end layer, a
stage-isolated layer feeds AFTS3's own stage functions pysystemtrade's upstream stage, and a chained
check runs the engine from the forecasts to the buffered position on pysystemtrade's price, vol
and roll rule; the chained check covers the chain from the combined forecast to the buffered position, and `pnl` is checked stage-isolated only (on pysystemtrade's buffered position and deflator).

### 5.5 Parity log format

`docs/parity-log.md`: a summary table, then one entry per difference:

| Field | Content |
|---|---|
| ID | `PST-001`, … |
| Stage / case | e.g. `vol`, `p2-ch11` |
| Symptom | what differs, with measured numbers |
| Cause | the code on each side (`afts3.…`, `sysquant.…`) |
| Class | *convention* · *design difference* · *bug in AFTS3* · *bug in pysystemtrade* · *open*, chosen by one ordered rule: a *bug* if the system contradicts itself or an invariant it states on inputs its own data model admits (even if a transformation reproduces it); else a *convention* if a local choice (a parameter, an estimator, a conversion, a treatment or representation of the data) made the other way in one place reproduces the other system's numbers, whether or not either offers a setting; else a *design difference* if it follows a structure that runs through a program (a calendar, a weighting scheme), so no local change reproduces it; *open* while unmeasured or undecided (the log carries the full text) |
| Resolution | configured away · tolerated (bound) · fixed in AFTS3 (with test) · kept (D10: pysystemtrade bugs stay here) |
| Effect | on positions and P&L |

A guard test checks the summary against the entries and that every *fixed in AFTS3* names an
existing test (the bug-log guard pattern).

## 6. Stage C — the P3 slice on the paper account

### 6.1 Environment on this Mac (D7)

MongoDB (Homebrew `mongodb-community`, local only, default port), IB Gateway logged in to the paper
account (D8), the sibling environment of §4.4, and pysystemtrade's private config:
`parquet_store`, IB connection (host `127.0.0.1`, the Gateway's paper port, a client id), base
currency `USD`, the strategy entries of §6.6. Templates live in the fork under
`afts3_bridge/examples/` without values; the real files stay in the git-ignored `private/`.

### 6.2 Paper instruments and strategy

`examples/configs/pst_paper_trend_carry.yaml`: chapter 11's rules and buffering on **SP500_micro
(MES), US10 (ZN) and GAS_US (NG)** — one equity, one bond, one energy future, all USD, all with IB
identifiers in the catalogue. Instrument weights 1/3 each; the IDM for three instruments from the
book (the builder cites the value and source in the config comment). `capital` in the file is a
placeholder: in production the hook passes pysystemtrade's strategy capital (§6.6).

### 6.3 Bootstrap from IB only (FR-I11, D13)

A runbook, `docs/runbooks/pst-bootstrap.md`, with pysystemtrade's own scripts, per instrument:

1. instrument and roll configuration: pysystemtrade's `instrumentconfig.csv`, `rollconfig.csv`
   and spread costs from its repository (configuration, not market data; §13 C11);
2. seed contract prices from IB (`sysinit/futures/seed_price_data_from_IB.py`: active contracts
   and those expired in the last two years);
3. build a roll calendar from those prices (`rollcalendars_from_db_prices_to_csv`, written to a
   local folder outside both repositories) and check it by eye;
4. build multiple prices (`multipleprices_from_db_prices_and_csv_calendars_to_db`) and adjusted
   prices (`adjustedprices_from_db_multiple_to_db`);
5. sample the contracts into MongoDB (`update_sampled_contracts`), which at the pin takes its
   instruments and furthest-out contract from the multiple prices and so cannot run first
   (amended in Stage C);
6. spot FX from IB (`update_fx_prices`) — EUR is not needed by the three paper instruments but is
   loaded for later use.

The result is about one to two years of daily history per instrument. AFTS3's volatility uses the
history there is (its 10-year average has `min_periods=1`); the slowest rules (EWMAC 64/256,
carry 120) need most of a year before their forecasts mean much. Exit check: `afts3 pst check`
plus a `PstParquetRepository` read of all three instruments with no gap longer than five business
days in the last year.

### 6.4 Target positions (FR-I08, core)

`afts3.backtest.targets.latest_targets(config, repo) -> TargetPositions` runs the engine stages
up to `compute_positions` on the repository's data and returns, for each instrument, the last
priced date, that day's price, the **optimal** (unrounded) position, and the band:

- `buffering`: `lower, upper = buffer_band(optimal, average_position, buffer_fraction)` at the last
  date — the same rounded band edges `buffer_position` uses (extracted, no result change);
- `none`: `lower = upper = optimal`;
- `dynamic_optimisation`: refused (`ValueError`): it needs the broker's actual positions as an
  input, which this slice does not pass to AFTS3 (§13 C7).

`round_positions` is ignored for targets (pysystemtrade rounds trades). A strategy whose instruments
do not all have a price on the latest common date fails with the instruments and dates named.

### 6.5 Target-positions file (FR-I09)

`afts3 pst positions <config> --store <path> --capital <x> --out <file>` writes JSON:

```json
{
  "schema": "afts3.targets/1",
  "strategy_config": "examples/configs/pst_paper_trend_carry.yaml",
  "config_sha256": "…",
  "afts3_commit": "…",
  "pysystemtrade_commit": "…",
  "created_utc": "2026-12-05T21:05:12Z",
  "capital": 1000000.0,
  "base_currency": "USD",
  "instruments": {
    "SP500_micro": {"price_date": "2026-12-04", "price": 6050.25,
                    "optimal": 3.4, "lower": 3.0, "upper": 4.0}
  }
}
```

`price` is the **adjusted** price on `price_date`, which is what `runSystemClassic` passes to
pysystemtrade as the reference price. `targets_file.py` owns the schema (write, read, validate).
The command checks the pin first (§4.4); exit code non-zero and no file on any error. `--capital`
overrides the config's `capital`; base currency must be `USD`.

### 6.6 The hook in my fork (FR-I10)

`afts3_bridge.run_system_afts3.runSystemAFTS3(data, strategy_name, afts3_config_filename,
afts3_root)`, configured per strategy in private control config:

```yaml
process_configuration_methods:
  run_systems:
    afts3_trend_carry:
      object: afts3_bridge.run_system_afts3.runSystemAFTS3
      afts3_config_filename: examples/configs/pst_paper_trend_carry.yaml
      afts3_root: /Users/septem9907/Documents/Projects/quantdev/afts3
      max_executions: 1
  run_strategy_order_generator:
    afts3_trend_carry:
      object: sysexecution.strategies.classic_buffered_positions.orderGeneratorForBufferedPositions
      max_executions: 1
```

`run_backtest()` (the name pysystemtrade calls):

1. paper-account guard (§6.7);
2. strategy capital and base currency, as `runSystemClassic._get_currency_and_capital` does; base
   currency other than USD stops;
3. refuse, before anything is written, when pysystemtrade holds an optimal position for this
   strategy for an instrument no longer in the AFTS3 config (the order generator would keep
   trading its last band);
4. run `uv run --project <afts3_root> afts3 pst positions …` with the store path from config, the
   capital, a temp output file and a timeout; a non-zero exit logs `critical` and stops;
5. validate the file: schema, the strategy's instruments exactly, `lower ≤ upper`, each
   `price_date` equal to the latest date of pysystemtrade's adjusted prices for that instrument
   (a file older or newer than the store → stop), each `price` equal to that day's adjusted price
   (relative tolerance 1e-9), the capital passed, and `config_sha256` equal to the SHA-256 of the
   configured AFTS3 config file. These checks compare the file with the store, which AFTS3 read
   too: they catch a store that changed between AFTS3's read and the hook's, not a store that is
   stale everywhere (prices not updated, or a NaN-only last day for every instrument). For that
   the hook then checks the store against the wall clock (amended 2026-12-07, plan Task 18, and
   in fix round 1, Ruling 70):
   - the expected session S is the date in `price_date_timezone` (default `America/New_York`)
     if it is Monday to Friday and `price_date_cutoff` (default `"17:00"`, the end of the CME
     Globex day of MES, ZN and NG, after which that session's daily bar is complete) has passed,
     otherwise the last Monday to Friday before it;
   - the expected stamp date is the calendar date of S's cutoff in the stamp zone, the process's
     local zone, which the bridge reads as `dateutil.tz.tzlocal()` (`stamp_zone()`, the call
     pysystemtrade's IB client converts IB's times with) and which the private-config key
     `price_stamp_timezone` must match (the stamp-zone check below). pysystemtrade stamps IB's
     hourly bars in that zone with the zone stripped: it converts each bar's time with
     `tz.tzlocal()` and stores `datetime.fromtimestamp` of it (`syscore/dateutils.py:660-663`),
     which takes the C library's local offset at that instant, whereas `tzlocal()` applies the
     current year's standard and daylight-saving offsets to every instant (amended in the final
     fix wave, Ruling 95; the residual is under "One stamp zone" below). Daily bars are stamped
     at 23:00 of the session date;
   - for each instrument, the hook takes the last finite **raw** adjusted-price stamp, before any
     business-day binning, and stops the run when its calendar date is more than
     `max_price_age_business_days` (default `0`) business days (`numpy.busday_count`) before the
     expected stamp date, with a `critical` naming each instrument's last stamp, the expected
     stamp date, S, the time zone, the cutoff and the stamp zone. A later stamp passes.

   **One stamp zone** (amended in Task 26). pysystemtrade stamps IB's hourly bars in the local
   zone of the process that writes them, so a price update and a hook run in different zones (a
   shell or a job whose `TZ` names another zone or is empty, which means UTC, or a Mac that has
   travelled) date the same bar differently. A launchd or cron job without `TZ` takes the Mac's
   zone, not UTC (corrected 2026-12-24; measured on the MongoDB service, which launchd starts).
   With the hook west of the price update, the expected stamp date is earlier than the dates the
   bars carry, and a store one session stale passes silently; east of it, a fresh store is refused
   (loud). So the private config's `price_stamp_timezone` (an IANA name such as `Asia/Singapore`,
   the machine's own zone; required, no default) names the zone every pysystemtrade process on this
   machine runs in, and the hook refuses (critical, nothing written) when the key is missing,
   empty, not a known zone or unreadable, or when its UTC offset differs from the process's local
   zone: at the time now and at 00:00 UTC of every day from 400 days before to 400 days after it
   (`targets.stamp_zone_check_instants`, Ruling 87), checked with the freshness keys before AFTS3
   runs, so a zone with the key's offset today but other daylight-saving rules (`America/Panama`
   for `America/New_York` in December) is refused whatever the season; and again at each
   instrument's last adjusted-price stamp read in `price_stamp_timezone`, before the stamps are
   compared with the expected stamp date, so a stamp from the other side of a daylight-saving
   change is checked at its own offset. Only offsets are compared: two zones with the same offset
   at an instant stamp a bar of that instant alike. A refusal names the first instant that
   differs, both offsets, and how many of the instants checked differ. The price update starts
   through the guarded entry point, which checks the zone first (§6.7); the bootstrap's seeding has
   no entry point and keeps a runbook check of the shell's zone, and the manual price check after a
   spike (`interactive_manual_check_historical_prices`) runs in the shell where step 3 has just
   passed (§6.7). Residual (amended in the final fix wave, Ruling 95): the stamps pysystemtrade
   stores take the C library's offset at each instant (`datetime.fromtimestamp`), the bridge's
   stamp zone `tzlocal()` the current year's offsets, so in a zone whose standard offset changes
   within the 400 days either side of the time now the check can refuse a correct configuration
   (under the right key and `TZ`: a refusal, never a pass). Measured on 2026-12-09 at every hour
   from 400 days before to 400 days after (19 201 instants): `tzlocal()`, `fromtimestamp` and the
   IANA zone agree everywhere for `Asia/Singapore`, `America/New_York`, `Europe/London` and
   `Asia/Almaty` (whose 2024 change is outside that window).

   Why the raw stamp: on a machine 8 h or more ahead of New York (this Mac, Singapore: 12–13 h)
   a session's afternoon bars carry the next local date, so `price_date` (the business-day bin)
   can be the day after the New York session (Monday to Thursday). That is pysystemtrade's own
   binning, not changed here, and a check of `price_date` against S would pass a store one
   session stale; the raw stamp's date against the expected stamp date has no such hole.
   Limits, at the 17:00 New York cutoff (amended in the fix wave, Ruling 72; the critical states
   them too): the check compares dates only, so a run during the session, or after a session cut
   short, can pass (update prices and run after the close); a machine 7 h to under 8 h ahead of
   New York refuses a fresh store, its last hourly bar (16:00 New York) still carrying the
   session date there while the cutoff carries the next; and a store of daily bars only is
   refused on a machine 7 h or more ahead of New York, even when up to date (its last stamp is
   23:00 of the session date). Both refusals are the loud direction. No holiday calendar: on an
   exchange holiday there is no new bar, so the hook refuses until the next session's bar is in
   the store (there is nothing new to trade).
   `max_price_age_business_days: 1` is the owner's override for one run after a missed cycle,
   set back to `0` after it; an accepted age above 0 is logged as a warning naming the
   instruments and their ages, and while the key is above 0 every run logs a warning naming its
   value, so an override left in place shows on fresh days too (amended in the fix wave,
   Ruling 72). The three keys are entries of the strategy's control config,
   checked before AFTS3 runs. The daily runbook's freshness check, the same rule against the New
   York session the owner types, stays as the earlier check, before capital and systems (amended
   in Stage C);
6. keep the targets file next to pysystemtrade's backtest files (audit trail), created exclusively
   (an existing file is never replaced) and renamed `…_afts3_targets.partial.json` if a later
   step fails, before any write (amended in Stage C);
7. for each instrument write `bufferedOptimalPositions(date=now, lower_position, upper_position,
   reference_price=<file price>, reference_contract=<priced contract id>)` through
   `dataOptimalPositions`, as `updated_buffered_positions` does; no pysystemtrade backtest
   pickle is stored (§13 C3). The hook closes its own `dataBlob` (and the IB connection the guard
   opened) after each run, so `max_executions` stays 1.

Strategy list entry (`strategy_list.afts3_trend_carry`) uses `afts3_bridge.report.report_afts3`
as `reporting_code` and no `load_backtests`. pysystemtrade's own strategy report stops on a
strategy without a stored backtest (`IndexError` in `get_most_recent_backtest`, uncaught), so
`strategy_report` is left out of `run_reports` for this strategy and the AFTS3 report is printed
with `python -m afts3_bridge.report <strategy_name>` (amended in Stage C). Characterisation tests in `afts3_bridge/tests/`
exercise steps 2–7 with pysystemtrade's objects and fake data (no IB, no MongoDB) and run with
pysystemtrade's own pytest in the sibling environment.

### 6.7 Paper-account guard (FR-I12)

pysystemtrade takes the account id from its private config (`broker_account`) and passes it to
`ib.connect`; it does not check what kind of account it is. So, before writing optimal positions,
and as the first step of the daily-cycle runbook before the order generator or stack handler, the
bridge asks the **Gateway session itself** which accounts it manages (`ib_async`
`IB.managedAccounts()`) and refuses unless the configured `broker_account` is among them and every
managed account is a paper account. The rule is the constant `PAPER_ACCOUNT_PREFIXES` in `afts3_bridge/paper_guard.py`, empty (every id
refused) until the owner confirms the Gateway's id form (amended in Stage C). How IB marks a paper account is verified in the first Stage C
task (IB paper account ids start with `DU` for individual accounts — to confirm with the Gateway;
§13 C4). The check also refuses when no account can be read. The first daily cycle is run by hand,
watched by me (I§5.9).

The scheduled and runbook processes that create or send orders (`update_strategy_orders`,
`run_strategy_order_generator`, `run_stack_handler`) have no guard of their own: each builds its own `dataBlob` and connects with the
`ib_port` and `broker_account` it reads, and pysystemtrade falls back to IB's live port 4001 when it
cannot find its private config. A separate check in the same shell cannot see what the process then
reads. So they are started through the bridge's guarded entry point
`python -m afts3_bridge.run_guarded <process>` (amended in Task 20; the daily-cycle runbook's steps
9 and 10 start `update_strategy_orders` and `run_stack_handler` this way, and, amended in Task 26,
step 3 starts the price update `update_historical_prices`, the process that writes the price
stamps). It runs the guard on its own
`dataBlob` and closes it, which releases the guard's IB client id. Only on a pass does it call the
pysystemtrade process function, in the same Python process, so the process reads its private config
from where the guard read it. A refusal, `--help`, a usage error or an unknown process exits 1 and
starts nothing. For the price update and the two order-generating processes the guard runs once,
at the start.

**The stack handler** (amended in Task 27) runs all day, through Gateway restarts and re-logins,
and sends the orders and cancellations, so it repeats the guard. `run_guarded run_stack_handler`
starts `afts3_bridge.guarded_stack_handler.run_stack_handler`: pysystemtrade's stack-handler
process, whose timer list is upstream's (`get_list_of_timer_functions_for_stack_handler()`, in its
order) after one more method, `afts3_paper_guard`, first. The guard runs on the stack handler's own
`dataBlob`, the IB connection orders and cancellations go through:

- on the first pass, before any other method;
- then every N minutes while the process is not paused. N is the method's `frequency` under
  `process_configuration_methods: run_stack_handler: afts3_paper_guard` in the private control
  config, with `max_executions: -1`; the bridge's example sets N = 5. pysystemtrade's PAUSE skips
  the guard like every other method;
- and immediately before each method that runs on completion only (`safe_stack_removal` at the
  pin), as the control config marks them. pysystemtrade runs these when the process ends, at its
  stop time or on STOP, whatever its status; `safe_stack_removal` cancels every unfilled broker
  order through the session.

The handler refuses to start (critical, nothing started, no IB connection opened) unless
`run_stack_handler`'s process-control status is GO: under PAUSE no guard would run before the
clean-up's own. It also refuses unless the entry repeats the guard, with N from 0 to 60 (a method
missing from the control config would run once).

A refusal (any exception from the guard counts) stops sending for the rest of the process: every
stack-handler method refuses, the clean-up included. The guard sets process control to STOP before
the next method runs. pysystemtrade checks STOP before each method, so the process ends at once,
and it refuses a later start while STOP is set (PAUSE would neither end the process nor block a
start). The refusal is logged as critical (`run_stack_handler stopped sending: …`), and the handler
raises when the process returns, so the guarded entry point exits non-zero. A later pass does not
resume: the owner follows the daily-cycle runbook, step 11, sets the process back to Go and starts
it again through the guarded entry point.

Limits that remain:

- The guard runs between methods, not inside one. A session change is seen up to N minutes plus
  the longest method later (the default order algo manages each order for up to ten minutes and may
  modify or cancel it meanwhile).
- While the owner has the process paused, no method runs and the guard does not run until the
  clean-up's own guard run.
- The guard reads the account list `ib_async` holds for the connection. ib_async clears it when it
  processes the connection's close, so a Gateway restart or re-login is expected to be refused
  ("reports no accounts"). No run has shown yet whether the guard sees that before another method
  fails on the closed connection (runbook checklist item 16), and an account change that kept the
  connection open would not be seen.
- Orders already working at IB when the guard refuses stay working.
- If the STOP write fails, the latch still holds, but the refused process runs on, sending nothing,
  until its stop time or the owner's STOP, and keeps its IB connection.
- A message from a guard that could not run carries the exception's text, as paper_guard's own
  readers do.

The runbook still runs the standalone check after any Gateway restart or re-login.
pysystemtrade's interactive tools are not guarded: in `interactive_order_stack` menus 12 (create
and try to execute IB broker orders) and 16 (cash FX trade) send orders to IB, 15 (manual trade)
creates orders for execution, and 42 under menu 4 ("End of day process (cancel orders, mark all
orders as complete, delete orders)") cancels the unfilled broker orders of pysystemtrade's stack
through the tool's own connection (`stackHandler.safe_stack_removal`, after a `Y` to `Are you
sure?`). So the runbook uses only its menu 0 (View) and, under menu 4 (Delete and clean), only 40
and 41, which delete orders from the stack in MongoDB and send nothing to IB; never 42: an order
to cancel is cancelled in the Gateway (amended in the fix wave, Ruling 72; menu 42 named in the
final fix wave, Ruling 95).

**Stamp zone** (amended in Task 26). Before the guard, for every process it starts, the guarded
entry point checks the stamp zone (§6.6 step 5) from the configuration alone: it reads
`price_stamp_timezone` from the config the process reads (`get_production_config`, the object
`dataBlob.config` returns; no `dataBlob`, no connection) and refuses when the key is missing,
empty or not a known zone, when the config cannot be read, or when its UTC offset differs from the
process's local zone at the time now or at 00:00 UTC of any day 400 days either side (Ruling 87):
`FAIL: Stamp-zone check refused: …`, logged as critical,
exit 1, nothing started and no guard connection opened. So the order is stamp zone → paper-account
guard → band age, then positions (the two order-generating processes) → process, and the PASS line
names the zone (`PASS: the local time zone matches price_stamp_timezone <zone> and the Gateway
session is on paper accounts only; starting <process>`; for the two order-generating processes it
names their two checks too). The price update runs the paper-account guard too (not the band age or
the positions): while `PAPER_ACCOUNT_PREFIXES` is empty the guarded price update refuses, like every
order process, until the owner confirms the rule. Residuals: the zone is checked once, at the start;
a local zone that differs from `price_stamp_timezone` only for hours around a daylight-saving
change, between the midnights checked, passes (the hook's check at the last stamps tests the
hook's own zone at those instants, not the zone a stamp was written in); the
bootstrap's `seed_price_data_from_IB(instrument_code)` has no entry point (its module prompts for
the code), so the bootstrap runbook checks the shell's zone before seeding;
`interactive_manual_check_historical_prices`, the tool the price update names after a spike,
downloads from IB and writes stamps (`update_historical_prices_for_instrument`) with neither the
zone check nor the guard, so the daily-cycle runbook runs it only in the shell where step 3 has
just passed, or with `TZ=<price_stamp_timezone>` (the hook's check at the last stamps tests the
hook's zone, not this writer's); pysystemtrade's scheduled price process
`run_daily_prices_updates` (`sysproduction/run_daily_price_updates.py`, Stage D) is not guarded.

**Band age** (amended in Task 25). The order generator trades each instrument's last band, however
old, and a hook run that is refused or not run (daily-cycle step 7) writes no band: step 9 would
trade the previous session's bands. So for `update_strategy_orders` and
`run_strategy_order_generator`, after the guard passes and before the process is resolved, the
guarded entry point runs the band-age check (`afts3_bridge/band_age.py`) on a `dataBlob` of its
own, closed before the process starts; `run_stack_handler`, which sends only the orders already
on the stack, is not checked. For each strategy whose `run_systems` entry (pysystemtrade's control
config, the private one included) has an `object` that resolves, as `run_systems` resolves it
(`resolve_function`), to `afts3_bridge.run_system_afts3.runSystemAFTS3` or a subclass, the band
of every instrument of its AFTS3 config, and of every other instrument the strategy holds a band
for, must be a `bufferedOptimalPositions` whose `date` (naive machine-local time, as the hook
writes it) is at or after the cutoff of the expected session and not after the time now: the
session of the hook's freshness check (§6.6 step 5; the entry's `price_date_timezone` and
`price_date_cutoff`, the hook's or the subclass's defaults), both read in the stamp zone
(`run_system_afts3.stamp_zone`, the one definition the hook uses too). A band before the cutoff,
a band after the time now (a clock set back, a stamp zone moved west, or the hour a clock change
repeats), an instrument without a
band, a band that is not buffered or has no usable date, an entry or AFTS3 config that cannot be
read, a `run_systems` object that does not resolve to a class (a mistyped name or module:
`run_systems` cannot run it, so it writes no band, and the check cannot tell whether it is an
AFTS3 strategy), and a strategy in `run_strategy_order_generator` without a `run_systems` entry
each refuse: `FAIL: Band-age check refused: …` naming the strategy, the instruments, the band
dates and the cutoff (or the object), logged as critical, exit 1, nothing started. A strategy
whose `object` resolves to another class is not checked. Residual: the check guards the launch,
not the trade. `update_strategy_orders` (step 9) trades at once, but `run_strategy_order_generator`
waits for its start time (`processToRun`, 20:10 machine-local by default,
`syscontrol/control_config.yaml:9`) and then trades the bands it finds; a launch before the
session's cutoff accepts the previous session's bands, and a step 7 refused before the trade is
not seen. So `run_strategy_order_generator` is started only after step 7 has written this
session's bands, inside its start window; a check at trade time is a Stage D item. There is no
override: after a missed cycle, the one-run
`max_price_age_business_days` override is for the hook's prices only, and the bands it lets the
hook write pass this check. The check reads the configuration pysystemtrade reads; an unparseable
private control config is read by pysystemtrade as absent, which lists no strategy for either
process, so nothing is checked and the order generator has nothing to trade.

**Positions** (added 2026-12-20, plan Task 30). The order generator trades the difference between a
band and the recorded strategy position, and pysystemtrade can take a wrong position for a right one
without an error: it reads a position file it cannot open as a position of 0 (PST-019), and it loses
a fill stamped before the last recorded one, from one record or from both (PST-020). So for
`update_strategy_orders` and `run_strategy_order_generator`, after the band-age check passes and
before the process is resolved, the guarded entry point runs the position check
(`afts3_bridge/position_integrity.py`) on a `dataBlob` of its own, closed before the process starts.
It makes two checks, in this order:

1. Every file of the `strategy_positions` and `contract_positions` collections, its instrument
   traded or not, read without the classes that turn an error into 0. It must have a name
   pysystemtrade reads back as that file (it lists a file under its name up to the first dot, and
   makes the name again from the strategy and instrument, or the contract), open, hold only the
   column `position`, have at least one row, and end in a row dated after all the others whose value
   is a whole number of contracts (not NaN, an infinity, a bool, text or a fraction). That row's date
   must have no time zone and not be after the time now, read in the stamp zone with the hook's clock
   as the band-age check reads it: pysystemtrade records a fill only with a naive local stamp later
   than the last one, so until then every fill would be lost. The rows above the last are not judged,
   as the order generator does not read them. A last row of 0 (a closed instrument, a rolled
   contract) passes.
2. Only when every file is good, as the sums count a damaged file as 0: pysystemtrade's own
   comparison (`diagPositions.get_list_of_breaks_between_contract_and_strategy_positions`) finds no
   instrument whose strategy positions and contract positions have different sums.

Anything else refuses, an error while checking included: `FAIL: Position check refused: …` naming
each file by its key and folder, or each instrument with both sums, logged as critical, exit 1,
nothing started. The reason says what to do: run no further step of the cycle, set a running stack
handler to Pause and not to STOP, keep every position file as it is, compare the positions with the
Gateway's, and ask (runbook step 9). Pause, because on STOP, and at its stop time, pysystemtrade's
handler runs `safe_stack_removal`, which processes the waiting fills into the records
(`sysexecution/stack_handler/stack_handler.py:23-47`). Measured with pysystemtrade's own code, on a
position of 1 with a fill of 3 waiting: with the last row after the time now the clean-up raises, both
records stay at 1 and the check passes after the hour, while Pause and then Go after that time records
4 in both; with the strategy file damaged the clean-up replaces it by a readable file that holds only
3. There is no override. No position file at
all passes, as on the first cycle, and the PASS line then says `there is no position file yet (first
cycle)`, so that lost position folders do not read like a good check.

Residuals:

- The check compares pysystemtrade's two records with each other, not with the Gateway, so **an error
  both records share passes**. The ordinary lost fill is one (PST-020): a fill of a contract whose
  own last stamp is later raises in the contract's record, which is updated first, and ends the stack
  handler before the strategy's record is tried, so neither has the fill. The check refuses while the
  clock is behind that stamp and passes after it. Such a fill shows only against the Gateway: in the
  stack handler's `Break for …`, which locks the instrument (runbook step 10), or in the reconcile
  report (step 12). Two errors that cancel in one sum pass too.
- It guards the launch, not the trade, as the band-age check does: a file damaged after
  `run_strategy_order_generator` was started is not seen (a check at trade time is a Stage D item).
- A roll traded leg by leg disagrees after its first leg. If the second leg is not filled before the
  stack handler's end-of-day clean-up, pysystemtrade does not create it again
  (`sysexecution/stack_handler/roll_orders.py:34-40, 94-98`), and the refusal stays until the
  position is corrected by hand.
- A stack handler that is still running can cause a refusal that is gone a moment later: it writes
  the contract's record just before the strategy's, and writes the files in place. The runbook sets
  it to Pause and runs the step again.
- The stack handler, whose rolls read the contract positions, is not checked.

### 6.8 Daily cycle and reconciliation (FR-I13)

`docs/runbooks/pst-daily-cycle.md`, run by hand after the US close (scheduling is Stage D):
prices (`update_historical_prices`), multiple and adjusted prices
(`update_multiple_adjusted_prices`), capital (`update_total_capital`, `update_strategy_capital`),
systems (`update_system_backtests` → the hook), orders (`update_strategy_orders`), then the stack
handler during market hours. `afts3 pst reconcile --store <path> --targets <dir> --strategy <name>`
reads the targets files and pysystemtrade's recorded strategy positions from the store and writes
a report: per instrument and day, the band, the position, and whether the position is outside the
band (a *break*). An instrument with no recorded position is position 0, as pysystemtrade itself
reads it, and is tested against its band like any other; the report marks such rows and counts
them (amended in Stage C). pysystemtrade's own reconcile report covers pysystemtrade against IB.

### 6.9 ADR-001 (FR-I14)

`docs/adr/ADR-001-production-path.md`: context (the intent), decision (P3), the evidence of the
first supervised cycles (commands run, files produced, orders and fills on the paper account,
reconciliation result, what failed and how it was fixed), consequences, and when P1 would replace
it.

## 7. Data rules (summary)

| Rule | Where |
|---|---|
| No market data from pysystemtrade's repository; its CSV data are never read by AFTS3 (D6). | §4, §6.3 |
| Exports, the pysystemtrade store and IB data stay local, git-ignored, never committed (I§5.8). | §4.1, §6 |
| Parity fixtures (model outputs on AFTS3's own, already public data) are committed like golden masters (§13 C2). | §5.3 |
| One row per business day that has a stamp (Saturday and Sunday stamps join the Friday before), each column's last valid value of the bin (a contract from its price's stamp), midnight stamp, at every read of prices from pysystemtrade; the carry table's `carry` follows pysystemtrade's per-business-day mean of the annualised roll on days with two or more stamps (`PST-017`); spot FX one row per calendar day with a stamp (`PST-001`, `PST-004`). | §4.2 |
| Contract ids: 8-digit `YYYYMMDD`, day `00` kept, `Int64` in AFTS3, string in pysystemtrade. | §4.1, §4.2 |
| Costs and instrument metadata always from AFTS3's catalogue. | §4.2 |

## 8. Parity and bug logs

The parity log (§5.5) is separate from `docs/bug-log.md`: the bug log records bugs in Carver's
original code; the parity log records differences between AFTS3 and pysystemtrade. A bug found in
AFTS3 through parity gets a bug-log-style fix with a test and is cross-referenced from its `PST-`
entry.

## 9. Traceability

- `docs/pysystemtrade-map.md`: tables per area (data model, volatility, forecasts, scaling and
  combination, sizing and buffering, production processes, config keys). A test parses every
  `pysystemtrade` path (`module.Class`, `module.function`, `file.yaml:key`) and checks it exists at
  `PINNED_COMMIT` with `git -C <root> cat-file -e` / `git grep` (marker `pysystemtrade`); a
  second, CI-safe test checks every `PST:` docstring line appears in the map.
- `AFTS3-PATCHES.md` in the fork lists each change of mine with its commit and reason.

## 10. Book — Part X: From backtest to broker

| # | Notebook | Stage | Uses |
|---|---|---|---|
| 10.1 | One instrument, many contracts: contract prices, roll calendars, multiple prices, back-adjustment, spot FX — in pysystemtrade's model | A | exported AFTS3 data; a small store fixture |
| 10.2 | Two systems, one strategy: reading the parity log; why correct systems disagree | B | parity fixtures |
| 10.3 | The production loop: processes, stores, the hook and the targets file | C | targets-file and store fixtures |
| 10.4 | Paper trading: safety, reconciliation, failure modes, what short history means | C | reconciliation fixtures |

S§10 template, hidden-value checks, separate solutions, executed in CI on fixtures only; no
notebook connects to IB, MongoDB or the sibling checkout. `book/README.md` and the glossary grow
with them.

## 11. Testing and verification

| Layer | What | Runs in CI |
|---|---|---|
| unit | formats, mappings, export writers, `PstParquetRepository` on a fixture store, targets file, `buffer_band`, `latest_targets`, CLI argument handling | yes |
| repository contract | the S§4.3 contract tests parametrised with `PstParquetRepository` | yes |
| parity (`-m parity`) | AFTS3 against committed parity fixtures | yes |
| integration (`-m pysystemtrade`) | round trip, map paths at the pin, driver calls | no (needs `AFTS3_PST_ROOT`) |
| fork | `afts3_bridge/tests/` with pysystemtrade's pytest | no (fork) |
| manual | bootstrap and daily-cycle runbooks on the paper account | no |

New markers `parity` and `pysystemtrade` are registered in `pyproject.toml`; AGENTS.md and CI
list the commands (the CI guard keeps them in step). Mutation evidence for every new guard (the
v3.0 practice).

**Definition of done per stage:** its FRs met; tests green including `-m pysystemtrade` locally;
v3.0 unchanged (NFR-I10); docs and the map updated; its notebooks executing; a pull request into
`develop` with CI green, reviewed, approved by me.

## 12. Tooling

- AFTS3: as v3.0 (`uv`, ruff, black, isort, pytest, nbmake).
- Sibling: its own `.venv` (§4.4); pysystemtrade's tests run with its pytest.
- Agents in the fork follow upstream's `AGENTS.md` (I§5.11): local topic branch only; I merge into
  `develop` and push.

## 13. Areas of concern (owner review needed)

| # | Concern | Recommendation |
|---|---|---|
| C1 | **Short history (D13).** IB gives about one to two years per instrument. Slow rules and the long-run volatility average are weak for months; paper results are not comparable with the 40-year backtests. | Accept for Stage C (its goal is the plumbing); Part X 10.4 explains it; a data vendor remains an option for a later intent. |
| C2 | **Committing parity fixtures.** They are pysystemtrade outputs, but computed on AFTS3's own data that is already public, like golden masters. | Commit them (§7); market data itself is never committed. Confirm this reading of D6. |
| C3 | **No pysystemtrade backtest for the AFTS3 strategy.** pysystemtrade's strategy report and interactive backtest tools need a stored `System`; the hook has none. | Minimal `report_afts3` (targets file and band per instrument), printed with `python -m afts3_bridge.report <strategy_name>`; the full pysystemtrade strategy report is unavailable for this strategy and `strategy_report` is left out of `run_reports` (amended in Stage C). |
| C4 | **Recognising a paper account.** The `DU` prefix is IB's convention for paper accounts as far as I know; unverified here. | First Stage C task: confirm with the Gateway and record it; the guard refuses when unsure. |
| C5 | **Upstream syncs can break the hook.** It uses `dataCapital`, `dataCurrency`, `dataContracts`, `dataOptimalPositions`, `bufferedOptimalPositions`. | Characterisation tests in `afts3_bridge/tests/`; run them before moving the pin. |
| C6 | **macOS.** pysystemtrade's scripts and crontab assume Linux. | Stage C runs the one-shot `update_*` scripts by hand; scheduling (launchd or cron) is Stage D. |
| C7 | **Dynamic optimisation (ch25) cannot run in this slice.** It needs actual broker positions as an input. | Refused by `latest_targets`; a later intent can pass current positions to AFTS3. |
| C8 | **Capital.** pysystemtrade's strategy capital comes from the paper account's value and strategy weights, not from the AFTS3 config. | The hook passes it with `--capital`; the config's `capital` is a placeholder for production. |
| C9 | **Orders reach IB.** Even on paper, a wrong position is a real order. | Guard (§6.7), with the guarded entry point's stamp-zone check before it and band-age check after it, and the guard repeated inside the stack handler (§6.7, amended in Tasks 25–27); the position check after the band age, which refuses orders from a damaged position file or from strategy and contract positions that disagree, but does not see a fill missing from both records (§6.7, PST-020, Task 30); the hook's checks of the targets file against the store (§6.6), which catch a store that changed under the file but not one stale everywhere; the hook's freshness check against the wall clock (§6.6 step 5): each instrument's last raw adjusted-price stamp against the date the expected session's cutoff carries in the machine's zone, which refuses a store stale everywhere after the cutoff, with the limits §6.6 step 5 states (amended 2026-12-07, plan Task 18, and in fix round 1, Ruling 70; limits amended in the fix wave, Ruling 72); the runbook's freshness check, the same rule against the New York session the owner types, the earlier check before capital and systems (amended in Stage C); first cycles supervised; reconciliation every day. |
| C10 | **Natural gas is a large contract** (NG, 10 000 MMBtu). | Fine with a paper account's capital; for real money it would be replaced by a smaller contract. Owner may swap it. |
| C11 | **pysystemtrade's configuration files** (instrument, roll and spread-cost config) come from its repository. | Treated as configuration, not market data, so allowed under D6. Confirm. |

## 14. Calls made by Claude (for the owner to check)

1. Two parity cases, `p1-ewmac` and `p2-ch11` (§5.1).
2. Paper instruments SP500_micro, US10, GAS_US with equal weights (§6.2).
3. The hook *pulls* targets by calling AFTS3 inside `run_systems`, so AFTS3 never works on stale
   prices and needs no schedule of its own (§6.6).
4. JSON for the targets file (small, readable, auditable) (§6.5).
5. `DATETIME` written at 00:00; reads keep the last observation per day (§4.1, §4.2).
6. The pin is a constant in code (`PINNED_COMMIT`), checked before every driver call (§4.4).
7. The fork's code lives in a new top-level package `afts3_bridge/` on topic branch
   `feature-afts3-bridge` (no upstream issue number exists for it) (§3.3).
8. Stage C runs by hand; scheduling and monitoring belong to Stage D (§6.8).
9. `round_positions` ignored for targets; `dynamic_optimisation` refused (§6.4).

## 15. Milestones (input to the plans)

| M | Content | Book |
|---|---|---|
| M8 — Stage A | sibling environment; `integrations` package, layering; export; `PstParquetRepository` and contract tests; round trip; `afts3 pst check/export`; map skeleton; AGENTS.md and CI markers | 10.1 |
| M9 — Stage B | parity drivers and harness; cases `p1-ewmac`, `p2-ch11`; parity tests and log with guard; map tables for the strategy pipeline | 10.2 |
| M10 — Stage C | `buffer_band`, `latest_targets`, targets file, `afts3 pst positions/reconcile`; fork `afts3_bridge` with tests; paper-account guard; bootstrap and daily-cycle runbooks; first supervised cycles; ADR-001 | 10.3, 10.4 |

The three milestones are planned in one file, `docs/plan/pysystemtrade-integration/plan-pysystemtrade-integration.md`, a
section per stage, approved by the owner; each milestone ends with a pull request into `develop`.
