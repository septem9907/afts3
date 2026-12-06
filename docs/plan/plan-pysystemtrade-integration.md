# AFTS3 × pysystemtrade integration — Implementation Plan (M8–M10)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Execute **one stage at a time**; each stage ends at an owner gate (a pull request into `develop`).

**Goal:** connect AFTS3 to pysystemtrade across a file and process boundary — a local data bridge (Stage A), a parity harness (Stage B) and the thinnest P3 production slice on the IB paper account (Stage C) — without changing the AFTS3 core or any v3.0 result, and without refactoring pysystemtrade.

**Architecture:** a new edge package `afts3.integrations.pysystemtrade` knows pysystemtrade's file formats, paths and processes; the core gains only two pure functions (`trading.buffering.buffer_band`, `backtest.targets.latest_targets`). pysystemtrade runs as itself in the sibling checkout `../pysystemtrade` with its own environment; AFTS3 runs small driver scripts there (`tools/pst/*.py`) as subprocesses and exchanges CSV, Parquet and JSON files only. In the fork, one additive package `afts3_bridge/` holds the `run_systems` hook.

**Tech Stack:** AFTS3 unchanged (Python ≥ 3.12, pandas ≥ 3.1, numpy, scipy, pydantic ≥ 2, pyarrow, pyyaml, matplotlib; uv, pytest, nbmake, ruff, black, isort). Sibling: pysystemtrade `develop` at the pin, Python 3.12, pandas 2.3, `ib_async`, MongoDB (Stage C), IB Gateway (paper).

**Spec:** [`docs/spec/spec-pysystemtrade-integration.md`](../spec/spec-pysystemtrade-integration.md) (accepted 2026-12-04; *S§n* below), from [`docs/intent/intent-pysystemtrade-integration.md`](../intent/intent-pysystemtrade-integration.md) rev 2 (*I§n*, decisions D1–D13). v3.0 spec: *V§n* (`docs/spec/spec-afts3.md`).

Author: septem9907 (owner), drafted with Claude Code. Date: 2026-12-04. Stage 3 · Build (ANT-SDLC, plan mode play). Branch: `feature/pysystemtrade-integration`. Status: **accepted 2026-12-04** (owner: "Yes, proceed" — the six Owner decisions as recommended, subagent-driven execution; Haiku local commits authorised for M8). **Stage A (M8) complete 2026-12-05** (Tasks 1–7, whole-stage review and one fix wave; gate evidence and open owner decisions in `docs/handover/HANDOVER.md` §0); owner decisions 7–11 settled at the M8 gate (2026-12-05); the owner pushes and opens pull requests. **Stage B (M9) complete 2026-12-05** (Tasks 7b–10, whole-stage review and one fix wave; gate evidence and the owner's open questions in `docs/handover/HANDOVER.md` §0); Stage C (M10) next, starting with Task 11; the owner pushes and opens pull requests. M9 gate settled 2026-12-06 (owner decisions 12–18); M10 starts with Task 11a.

## How this plan works (ANT-SDLC)

- The accepted spec started this plan; the owner's acceptance of this plan starts the build. A stage is a milestone: **M8 = Stage A, M9 = Stage B, M10 = Stage C** (S§15). Each ends with its proof (the gate table below), a whole-stage review and a pull request into `develop` that the owner approves (D11).
- The four things a plan.md must say: *files that change* — each task's **Files**; *order of work* — task order and the milestone table; *risks* — §Risks; *proof* — each task's tests and each gate.
- **Stage A is planned to the step.** Stages B and C are planned to the task (files, interfaces, tests); their first step re-measures what they depend on and updates this file in the same commit — a later stage's details rest on facts the earlier stage establishes (the v3.0 roadmap lesson). Whenever implementation departs from this plan, the plan is updated in the same commit (ANT-SDLC Build step 7).

## What exists (measured 2026-12-04)

**AFTS3** (branch `feature/pysystemtrade-integration` at `396ebe4`, cut from `develop`): v3.0 complete — 793 tests, 55 golden masters, 93 book items in the clean clone of 2026-11-27 (handover §1; Task 1 re-runs them as the baseline). `origin` is the public GitHub repository `septem9907/afts3` with CI on `develop` (`.github/workflows/ci.yml`: lint, `uv run pytest -q`, book); **the handover's "there is no git remote" is out of date** — Task 7 corrects it.

- `MarketDataRepository` (`src/afts3/data/repository.py`): `daily_prices`, `hourly_prices`, `carry`, `fx_rate`, `catalogue`, `example_returns`, `available(kind)`. `ParquetRepository.available` returns lower-case file stems (`sp500_micro`); the contract test maps them back with the catalogue.
- Schemas (`data/schemas.py`): `DAILY_PRICES` (`adjusted`, `current`), `CARRY` (`price`, `carry`, `price_contract`, `carry_contract` as `Int64`; optional `forward`, `forward_contract`), `FX` (`rate`); time column `date`, **`datetime64[ns]`, midnight, unique, increasing** (`validate`).
- `trading/buffering.py::buffer_position`: band = `|average_position| × buffer_fraction`, edges `(optimal ± band).ffill().round()`, move to the nearest edge.
- Engine stages (`backtest/engine.py`): `prepare_inputs` → `build_universe` → `compute_forecasts` → `compute_positions` → `manage_positions` → `compute_returns`; `run_backtest` composes them. `InstrumentInputs` holds `adjusted`, `current`, `fx`, `vol`, `carry`, `average_position`.
- Layering (`tests/traceability/test_layers.py`): `ALLOWED`, `PARQUET_USERS = {"chapters", "cli"}`, `cli` may import anything. `tests/traceability/test_docs.py::test_architecture_names_every_package` requires every `src/afts3/` package in `docs/architecture.md`. `test_repository_hygiene.py::test_ci_runs_the_documented_commands` treats only `uv run pytest`, `uv run pytest --nbmake …` and the three linters in `AGENTS.md` as CI commands (a documented `uv run pytest -m pysystemtrade` is not one).
- Test files live flat in `tests/unit/` (no packages; basenames must be unique). `tools/golden/fixture_io.py` (`write_fixture`, `read_fixture`) is pandas-only and works under pandas 2 and 3.

**AFTS3 data** (the three instruments of the spec, plus EUR):

| | daily rows (first–last) | carry rows (last) | daily ∩ carry | daily `current` = carry `price` | carry-only dates (NaN price) | daily-only dates |
|---|---|---|---|---|---|---|
| SP500_micro | 10 188 (1982-09-14 – 2022-09-30) | 10 434 (2022-09-09) | 10 173 | 10 172 (2022-09-09 differs by 1.0) | 261 (261) | 15 (2022-09-12 – 2022-09-30) |
| US10 | 10 096 (1982-08-30 – 2022-09-30) | 10 484 (2022-11-03) | 10 096 | **305** (carry stamped one business day late, NOTE-002) | 388 (78) | 0 |
| GAS_US | 8 071 (1990-07-26 – 2022-09-09) | 8 382 (2022-09-09) | 8 071 | 8 071 | 311 (311) | 0 |

EURUSD: 6 013 rows, 1999-09-06 – 2022-11-03. Contract ids are `Int64` `YYYYMM00` (e.g. `20221200`). Catalogue: all USD; `multiplier` 5 / 1 000 / 10 000; `cost_per_contract` 0.875 / 9.5 / 15.3; `commission`, `spread_ticks`, `description`, `region` empty; IB ids MES/CME, ZN/CBOT, NG/NYMEX.

**pysystemtrade** (sibling `../pysystemtrade`, branch `develop` at `e70f2c886ed9470f1f076f4021ae2bb7d66b7c31`, read 2026-12-04):

- **No `.venv`** (stale `build/` and `pysystemtrade.egg-info/` remain). The owner's uncommitted state: modified `.gitignore`, staged deletion of `CLAUDE.md`, untracked `check-top.ipynb` — never touched.
- `sysdata/parquet/parquet_access.py::ParquetAccess`: `<store>/<data_type>/<identifier>.parquet`, written with `to_parquet(coerce_timestamps="us", allow_truncated_timestamps=True)`; the price objects name their index `"index"`. Collections: `futures_adjusted_prices` (column `price`), `futures_multiple_prices` (`PRICE`, `CARRY`, `FORWARD` as float; `*_CONTRACT` as `str`, a missing contract is `""` via `syscore.genutils.str_of_int`), `spotfx_prices` (column `price`, identifier `EURUSD`), `strategy_positions`, `optimal_positions`.
- CSV classes: `csvFuturesAdjustedPricesData`, `csvFuturesMultiplePricesData` (index label `DATETIME`, contracts through `str_of_int`), `csvFxPricesData` (`DATETIME`, `PRICE`); writers `add_adjusted_prices`, `add_multiple_prices`, `add_fx_prices`. Sim data: `sysdata/sim/csv_futures_sim_data.py::csvFuturesSimData`.
- The hook: `syscontrol/strategy_tools.py` pops `object`, `max_executions`, `frequency` from the strategy's `process_configuration_methods/run_systems/<strategy>` entry and calls `object(data, strategy_name, **other_args)`, then the method `run_backtest`. `runSystemClassic` (`sysproduction/strategy_code/run_system_classic.py`) gets capital from `dataCapital.get_current_capital_for_strategy`, base currency from `dataCurrency.get_base_currency`, and writes `bufferedOptimalPositions` with `reference_price = rawdata.get_daily_prices(code).iloc[-1]` (adjusted) and `dataContracts.get_priced_contract_id`. `sysproduction/update_system_backtests.py` asks "Which strategy?" interactively.
- `pyproject.toml`: `[tool.setuptools.packages] find = {}` — packages are discovered at install time, so a new top-level package is importable from an editable install only after re-installing (Task 13).
- Config defaults (`sysdata/config/defaults.yaml`): `volatility_calculation` = `mixed_vol_calc` on `daily_returns` (price differences), `days: 35`, `slow_vol_years: 10`, `proportion_of_slow_vol: 0.3`; `buffer_method: forecast`, `buffer_size: 0.10`, `buffer_trade_to_edge: True`; `use_*_estimates: False`.
- pysystemtrade's own config rows for SP500_micro, US10 and GAS_US exist in `data/futures/csvconfig/{instrumentconfig,spreadcosts,rollconfig}.csv` (used in Stage C, S§13 C11).

## Findings since the spec

Each is fixed in the task named; the spec was amended at plan approval (S§4.2, §5.2, §15; Owner decisions 2–4).

- **F1 — buffer method.** S§5.2 says "buffering by position". In pysystemtrade `buffer_method: position` sizes the buffer as `|optimal position| × buffer_size` (`systems/buffering.py::get_position_method_buffer`); AFTS3's buffer, `|average position| × fraction`, is pysystemtrade's **`forecast`** method (`_calculate_forecast_buffer_method`: buffer size × vol scalar × instrument weight × IDM). Task 8 maps buffering to `buffer_method: forecast`.
- **F2 — one current price.** pysystemtrade has one current price per day (multiple prices' `PRICE`); AFTS3's data has two, the daily `current` and the carry table's `price`, which differ (table above). Read back from a pysystemtrade store, `daily_prices().current` therefore differs from AFTS3's own for US10 on almost every date and for SP500_micro from 2022-09-09. → Owner decision 1; parity-log `PST-002`.
- **F3 — daily index.** S§4.2 says `adjusted` and `current` are "outer-joined on dates". On exported data that adds the carry-only dates (261 / 388 / 311) to the daily table with a NaN adjusted price, which AFTS3's daily tables never have and which would enter the working index of configs without carry. In an IB-built store both collections share one calendar, so the choice only matters for Stage A–B data. → Owner decision 2.
- **F4 — timestamp unit.** Under pandas 3 a file written with `coerce_timestamps="us"` reads as `datetime64[us]`; AFTS3's `validate` demands `datetime64[ns]`. The reader converts (Task 3; `PST-001`, Review Focus 1).
- **F5 — missing contracts are `""`.** Not NaN: the reader maps `""` to `<NA>` (Task 3, Review Focus 2).

## Owner decisions (settled at approval, 2026-12-04: all six as recommended)

1. **One current price (F2).** **Recommended A:** the bridge follows pysystemtrade's model — `current` is multiple prices' `PRICE`. The round trip asserts exactness for what the store holds (adjusted prices, the carry table, FX) and checks `current` against the exported `PRICE`; the I§6 Stage A criterion "a backtest on the store equals the same backtest on AFTS3's files" is asserted for `ch11_trend_and_carry` (SP500_micro, GAS_US): GAS_US on every date, SP500_micro and the aggregate before 2022-09-09; the US10 effect is measured (positions, Sharpe) and logged in `PST-002`. *B:* write AFTS3's daily `current` into `PRICE` — breaks the carry rule, whose `price − carry` comes from the same column. *C:* an AFTS3-only side file in the store — the store would no longer be pysystemtrade's (against D12). Neither is recommended.
2. **Daily index (F3).** **Recommended:** `daily_prices` rows are the adjusted prices' dates; `current` is `PRICE` on those dates, NaN where the multiple prices have no row. Amend S§4.2 ("outer-joined on dates" → "on the adjusted prices' dates").
3. **Buffer method (F1).** Amend S§5.2 to `buffer_method: forecast`.
4. **One plan file.** S§15 foresees `plan-m8-…`, `plan-m9-…`, `plan-m10-…`; the intent and the owner's request name this one file. **Recommended:** this file for all three stages (gates, reviews and pull requests unchanged); amend S§15.
5. **Commits.** **Recommended:** Haiku committers make local commits on `feature/pysystemtrade-integration` (explicit file lists; no push, amend, rebase, stash or force), authorised for M8 now and asked again at M9 and M10 (v3.0 practice). In the fork, agents edit and test on `feature-afts3-bridge` and **the owner commits** (upstream's CONTRIBUTING asks for personal review of every AI-assisted change; I§4). Alternative: Haiku local commits there too.
6. **Who runs what in Stage C.** **Recommended:** every step that connects to IB or creates or sends orders (bootstrap downloads, the price update, `update_strategy_orders`, the stack handler) is started by the owner; agents write the runbooks, check outputs and record evidence (I§5.9).

## Owner decisions at the M8 gate (settled 2026-12-05; implemented by Task 7b)

7. **Day rule for IB-built stores (PST-004): follow pysystemtrade's rule** (`syscore.pandas.frequency.resample_prices_to_business_day_index` = `resample("1B").last()`): business-day bins; a Saturday or Sunday stamp counts for the preceding Friday; each column's last valid value per business day; a contract from its price's stamp; a business day whose stamps are all NaN is a NaN row. Controller's reading (ruling 10), confirmed by the owner on 2026-12-05: no row for a business day with no stamp at all (pysystemtrade makes a NaN row), so one-stamp-per-weekday data round-trip exactly and every returned row equals pysystemtrade's daily view.
8. **Pin semantics (as suggested):** `check_pin` accepts HEAD = pin, or HEAD descending from the pin whose `git diff --name-only <pin> HEAD` touches only `afts3_bridge/` and `AFTS3-PATCHES.md`; it refuses a change to a tracked `*.py` file in `git status --porcelain`; the owner's non-`.py` uncommitted files in the sibling stay acceptable.
9. **Engine (as recommended):** `compute_returns` raises `ValueError` naming the instrument when costs are on and its cost deflated by the final vol has no finite value (as `engine._unit_cost` does); bug-log NOTE-030; no recipe result changes.
10. **Book URL:** `https://github.com/pst-group/pysystemtrade` everywhere (09.3 changes).
11. **Commits:** Haiku local commits on the feature branch authorised for M9 (confirm again at M10); the fork's commits stay the owner's. The owner pushes and opens pull requests; agents never do.

**Owner actions** (not decisions): create the sibling environment before Task 2's integration test (`cd ../pysystemtrade && uv venv --python 3.12 && uv pip install -e ".[parquet,dev]"`, S§4.4); approve push and pull request at each gate; in Stage C install MongoDB (`brew install mongodb-community`, local only), log IB Gateway in to the paper account, check market-data subscriptions, give the IDM for three instruments from the book (Task 16), re-install the sibling after Task 13 adds `afts3_bridge/`, commit and merge in the fork, run the first supervised cycles.

## Owner decisions at the M9 gate (settled 2026-12-06; 15 and 16 implemented by Task 11a)

12. **Gate proof: "OK".** End to end only the vol is compared (bound about 65 %); the later stages are proven by the stage-isolated layer and the chained layer (combined forecast → buffered position; P&L stage-isolated).
13. **PST-016's class: delegated to the controller, decided: one ordered rule for every entry.** Checked in this order: (1) `bug in AFTS3` / `bug in pysystemtrade`: the system contradicts itself or an invariant it states, on inputs its own data model admits, whatever else is true (a transformation that reproduces it does not make it a convention); (2) `convention`: otherwise, the difference comes from a local choice (a parameter, an estimator, a conversion, or a treatment or representation of the data) that, made the other way in one place, reproduces the other system's numbers, whether or not either system offers a setting for it; (3) `design difference`: otherwise, the difference follows a structure that runs through a program (a calendar every stage uses, a weighting scheme across instruments), so no local change reproduces it; (4) `open`: while the difference is unmeasured or the decision is not taken. PST-016 stays `bug in pysystemtrade` (resolution `kept`): pysystemtrade's P&L (`systems/accounts/pandl_calculators/pandl_calculation.py:227`) and cost deflator (`syscore/pandas/strategy_functions.py:176-177`) carry the price across a NaN business day, while its vol (`systems/rawdata.py:126`), which sizes positions against the risk target, omits that move; NaN business days are part of pysystemtrade's own data model.
14. **PST-009's class: delegated to the controller, decided: `convention`, resolution `tolerated`, the export unchanged.** Rule (1) does not apply (adjusted prices outlasting the multiple prices is outside pysystemtrade's data model: there they are built from the multiple prices and end with them); rule (2) applies: a data representation causes it, AFTS3's data (daily prices to 2022-09-30, carry table to 2022-09-09, PST-002). Ending the export there would remove it, but the export must carry AFTS3's own data (the round trip), so it is not shortened.
15. **`check_pin`: "Yes".** Besides modified tracked `*.py` files it also refuses modified tracked `*.yaml`, `*.yml` and `*.csv` files (staged or unstaged) in `git status --porcelain`; the owner's other uncommitted files in the sibling (`.gitignore`, the staged deletion of `CLAUDE.md`, untracked `check-top.ipynb`) stay acceptable. Reason: pysystemtrade's `sysdata/config/defaults.yaml`, `systems/provided/futures_chapter15/futuresconfig.yaml` and `data/futures/csvconfig/*.csv` change parity runs (every key `pst_system_config` does not set) and Stage C's production behaviour. Implemented by Task 11a.
16. **Carry from IB-built stores (PST-017): "Follow pysystemtrade".** The bridge follows pysystemtrade's per-business-day mean of the annualised roll computed on the raw stamps (`systems/rawdata.py:572-596`, `daily_annualised_roll`: `resample("1B").mean()`), not the last valid CARRY per business day. Implemented by Task 11a before anything relies on carry from a store.
17. **Commit `134afcf`'s "Claude Haiku 5.5" trailer: "OK"** (not amended).
18. **The GAS_US data observation and the PST-013 / PST-014 reading: "OK"** (no change): 23 carry rows with price contract = carry contract, AFTS3's annualised carry 0/0 = NaN.

**Still to ask:** M10's local-commit authorisation is not given yet; confirm again at M10 (decision 11) before the first commit.

## Global Constraints

- AFTS3 work on `feature/pysystemtrade-integration`; `develop` merged into it when needed; never `main`; tag `originals` untouched. Never amend, squash, rebase, stash or force. Push and pull requests only with the owner's go-ahead at a gate. Commit trailer exactly `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **NFR-I01:** `[project] dependencies` stay exactly `pandas>=3.1, numpy, scipy, matplotlib, pyarrow, pyyaml, pydantic>=2`; the dev group unchanged. `pyproject.toml` gains only the markers `parity` and `pysystemtrade`.
- **NFR-I02 layering:** `ALLOWED["integrations"] = _ALL | {"config"}`; `PARQUET_USERS = {"chapters", "cli", "integrations"}`; no other layer's set gains `integrations`. `backtest.targets` imports only what `backtest` already may.
- **NFR-I03:** CI needs no IB, MongoDB or sibling. Tests needing the sibling carry `@pytest.mark.pysystemtrade` and skip when `AFTS3_PST_ROOT` is unset; with it set and the checkout not at `PINNED_COMMIT` they fail.
- **NFR-I04:** files only between the environments (CSV, Parquet, JSON); drivers import nothing from `afts3` (a driver may load `tools/golden/fixture_io.py` by file path).
- **NFR-I05:** no host, port, client id or account id in either repository; AFTS3 never reads pysystemtrade's private config (the hook passes the store path as `--store`).
- **NFR-I06:** warning-free under pandas 3 (`filterwarnings = error::FutureWarning:afts3, error::DeprecationWarning:afts3`); V§7 pandas rules (`.iloc`, no chained assignment, named EWM params, no Series/DataFrame subclasses).
- **NFR-I07:** every public function has type hints and an `AFTS: new` docstring line; where a pysystemtrade counterpart exists, a second line `PST: <dotted.path>` that also appears in `docs/pysystemtrade-map.md`.
- **NFR-I08:** code copied or adapted from pysystemtrade starts with exactly `Derived from pysystemtrade (https://github.com/pst-group/pysystemtrade), GPL-3.0. Modified by septem9907 for AFTS3.` Writers and readers written from pysystemtrade's formats are not derived code.
- **NFR-I09:** `afts3 pst positions` finishes in under 60 s for up to five instruments.
- **NFR-I10:** no golden fixture added or regenerated; `uv run pytest -m regression -q` stays 55/55 with unchanged tolerances; v3.0 book items keep passing. Any change that moves a recipe result is reported **BLOCKED** to the owner, even when parity shows an AFTS3 bug.
- **Data (D6, I§5.8):** no market data from pysystemtrade's repository; exports, stores and IB data live under `outputs/`, a temp dir or outside both repositories, never committed. Parity fixtures (model outputs on AFTS3's public data) are committed like golden masters (S§13 C2).
- **Fork (D12, I§5.10–11):** additive files only, on topic branch `feature-afts3-bridge` off the pin; listed in `AFTS3-PATCHES.md`; no push, merge, pull request, issue or review by an agent.
- **Money (I§5.9):** no live account; nothing writes optimal positions or starts order processes unless the paper-account guard passes; the first cycles are supervised.
- **When the CLI or any public API changes, run the whole book** (`uv run pytest --nbmake book book/solutions`; notebook 09.1 runs the CLI).

## Review Focus

1. **Timestamps from pysystemtrade's Parquet** — `datetime64[us]` under pandas 3, 23:00 stamps, several stamps in one day (IB closes merged with hourly bars). Expected: prices (adjusted, multiple prices) in business-day bins as `resample("1B").last()` (a Saturday or Sunday stamp counts for the Friday before; each column's last valid value; a contract from its price's stamp; a business day whose stamps are all NaN is a NaN row; no row for a business day with no stamp); spot FX one row per calendar day with a stamp (`calendar_daily_index`); midnight in `ns`, no warning. Tests: `test_read_normalises_us_unit_and_intraday_stamps`, `test_daily_index_skips_nan_at_last_stamp`, `test_daily_multiple_prices_pairs_contract_with_price`, `test_daily_index_folds_weekend_into_friday`, `test_daily_index_matches_pysystemtrade_resample`, `test_daily_multiple_prices_folds_weekend_with_contracts`, `test_calendar_daily_index_keeps_a_sunday_stamp_as_its_own_row`.
2. **Missing contract ids** written as `""` (or `"nan"` by an older writer). Expected: `<NA>` in `Int64`; a malformed id raises naming the value, never a silent NaN float. Tests: Task 3 `test_contracts_to_int64`, `test_contracts_to_int64_rejects_bad_value`.
3. **A partial store** — adjusted prices without multiple prices, a missing FX file, an empty collection folder. Expected: `KeyError` naming collection, identifier and what is available; `available("daily")` lists only instruments with both collections. Tests: Task 3 `test_partial_store_raises_key_error`, `test_available_requires_both_collections`.
4. **Stale or mismatched targets in production** — AFTS3's last price date older than pysystemtrade's latest adjusted price, instruments ending on different dates, an instrument missing from or extra in the file. Expected: nothing written to pysystemtrade, a `critical` log, a non-zero exit. Tests: Task 11 `test_latest_targets_refuses_unequal_last_dates`; Task 13 `test_hook_refuses_stale_targets`, `test_hook_refuses_instrument_mismatch`.
5. **The sibling at the wrong commit or without its environment** — a tool silently runs another pysystemtrade. Expected: stop before running anything, both commits (or the missing interpreter and the commands to create it) in the message, no file written. Tests: Task 2 `test_runner_refuses_other_commit`, `test_runner_reports_missing_venv`; Task 12 `test_positions_checks_pin_first`.

## Risks

- **Riskiest step: Stage C's hook** — a wrong band becomes a real order on the paper account (S§13 C9). Mitigations: paper guard as the hook's first step (Task 14), stale-price and instrument checks (Task 13), the owner starts every order process (Owner decision 6), a reconciliation every day (Task 15).
- **Silent semantic mismatch in Stage B** — pysystemtrade defaults that AFTS3 lacks (vol on price differences rather than percentage returns, vol floor, carry smoothing, rounding of band edges, its cost model against NOTE-001's deflated costs). Mitigations: `pst_system_config` sets every key explicitly (Task 8), `p1-ewmac` (one rule) before `p2-ch11`, every difference classified before any tolerance (Task 9).
- **What could break v3.0:** `buffer_band` extraction (recipes 8 onward; proof: regression 55/55), the layering and CLI edits (proof: full suite and the whole book), the architecture guard (Task 1 updates `docs/architecture.md`).
- **Editable install misses `afts3_bridge`** (`find = {}`): re-install after Task 13 and import it from outside the checkout.
- **Upstream sync changes what the hook uses** (S§13 C5): characterisation tests in the fork run before moving the pin.
- **IB bootstrap** — pacing limits, missing permissions, only two years of expired contracts (D13, S§13 C1): the runbook's exit check catches gaps before any cycle.
- **Options not chosen:** importing pysystemtrade into a pandas-2 AFTS3 environment (violates NFR-I01/I04); a store writer hidden in `tests/` (the book needs one, so `write_store` is public and the round trip proves it matches pysystemtrade's writer); test packages under `tests/unit/integrations/` as S§3.3 sketches (the suite uses flat, uniquely named files, so `tests/unit/test_pst_*.py`); the outer join and options B/C above.

## Milestones and gates

| M | Stage | Tasks | Proof at the gate | Book |
|---|---|---|---|---|
| M8 | A — local data bridge | 1–7 | baseline counts unchanged; `-m pysystemtrade` round trip green locally; contract tests pass for `pst`; backtest equality per Owner decision 1, narrowed by NOTE-001 (SP500_micro positions before 2022-09-09; its returns only with costs off — see PST-002); parity log and map guards green | 10.1 |
| M9 | B — parity harness (plus the M8-gate decisions) | 7b, 8–10 | fixtures for `p1-ewmac`, `p2-ch11` committed with their commits in `meta.json`; every stage equal within 1e-9 or covered by a classified `PST-` entry | 10.2 |
| M10 | C — P3 slice (starting with the M9-gate decisions) | 11a, 11–17 | one supervised daily cycle end to end on the paper account; reconciliation with no unexplained break; fork tests green; ADR-001 accepted | 10.3, 10.4 |

Every gate also runs: `uv run pytest -q`, `uv run pytest -m regression -q` (55/55), `uv run pytest --nbmake book book/solutions`, the three linters, `AFTS3_PST_ROOT=../pysystemtrade uv run pytest -m pysystemtrade -q`; a clean-clone check (`git clone` the branch into the scratchpad, `uv sync`, the documented commands); an Opus whole-stage review; `docs/handover/HANDOVER.md` and this plan's status line updated; then, with the owner's go-ahead, push and a pull request into `develop` (CI green, owner approves and merges).

---

## Stage A — M8: local data bridge

### Task 1: Scaffold — `afts3.integrations`, layering, markers, pin

**Files:**
- Create: `src/afts3/integrations/__init__.py`, `src/afts3/integrations/pysystemtrade/__init__.py`, `tests/unit/test_pst_pin.py`, `tests/integration/test_pst_marker.py`
- Modify: `tests/traceability/test_layers.py`, `tests/conftest.py`, `pyproject.toml` (markers), `docs/architecture.md` (package map, layer diagram, an "Integrations" paragraph), `AGENTS.md` (Commands: `AFTS3_PST_ROOT=../pysystemtrade uv run pytest -m pysystemtrade -q  # needs the sibling checkout`, `uv run pytest -m parity -q`; Rules: the edge package, the sibling environment, the fork rule)

**Interfaces:**
- Produces: `PINNED_COMMIT: str = "e70f2c886ed9470f1f076f4021ae2bb7d66b7c31"`; `pst_root(env: Mapping[str, str] | None = None) -> Path` — `AFTS3_PST_ROOT` (expanded, resolved) if set, else `<afts3 repo>/../pysystemtrade` resolved; no existence check. In `tests/conftest.py`: `pst_skip_reason(env: Mapping[str, str]) -> str | None` and a `pytest_collection_modifyitems` hook that skips `pysystemtrade`-marked items when it returns a reason.
- Markers: `"parity: AFTS3 against committed pysystemtrade parity fixtures (no checkout needed)"`, `"pysystemtrade: needs the sibling checkout; skipped unless AFTS3_PST_ROOT is set"`.

- [ ] **Step 1: Baseline.** Run `uv run pytest -q`, `uv run pytest -m regression -q` and the linters; record the counts (expected 793 / 55) in the workspace ledger.
- [ ] **Step 2: Failing tests.** In `test_layers.py`: `test_integrations_layer_rules` — `violations_for` gives 1 for each of `("afts3.backtest.engine", "afts3.integrations.pysystemtrade")`, `("afts3.data.parquet", "afts3.integrations.pysystemtrade.repository")`, `("afts3.integrations.pysystemtrade.x", "afts3.reporting.report")`, `("afts3.integrations.pysystemtrade.x", "afts3.chapters")`, and 0 for `("afts3.integrations.pysystemtrade.repository", "afts3.data.parquet")`, `("afts3.integrations.pysystemtrade.x", "afts3.config.models")`, `("afts3.cli", "afts3.integrations.pysystemtrade")`; `test_no_core_layer_may_import_integrations` — `"integrations"` is in no `ALLOWED[layer]` for `layer != "integrations"`. `test_pst_pin.py`: `test_pinned_commit_is_full_sha` (`re.fullmatch("[0-9a-f]{40}", PINNED_COMMIT)`), `test_pst_root_from_env`, `test_pst_root_default_is_sibling`, `test_pst_skip_reason` (unset → a reason naming `AFTS3_PST_ROOT`; set → `None`). `test_pst_marker.py`: one `@pytest.mark.pysystemtrade` test asserting `os.environ["AFTS3_PST_ROOT"]`.
- [ ] **Step 3: Run** `uv run pytest tests/traceability/test_layers.py tests/unit/test_pst_pin.py tests/integration/test_pst_marker.py -q` → FAIL (import errors, unknown layer).
- [ ] **Step 4: Implement** the two packages (docstrings only plus the two names), the layering sets, markers, the conftest hook, the docs.
- [ ] **Step 5: Mutation evidence.** In a scratch edit add `import afts3.integrations` to `src/afts3/risk/sizing.py` → `test_import_layers` FAILS; revert.
- [ ] **Step 6: Run** the full suite and linters → PASS; `test_pst_marker.py` is reported skipped without `AFTS3_PST_ROOT`.
- [ ] **Step 7: Commit** `feat(integrations): add the afts3.integrations edge package, layering rules, markers and the pysystemtrade pin`.

### Task 2: Runner, pin check and `afts3 pst check` (FR-I04)

**Files:**
- Create: `src/afts3/integrations/pysystemtrade/runner.py`, `tools/pst/check_env.py`, `tests/unit/test_pst_runner.py`, `tests/integration/test_pst_sibling.py`
- Modify: `src/afts3/cli.py` (sub-parser `pst` with `check`; `PstError` joins the caught errors → `error: …`, exit 2), `tests/unit/test_cli.py`

**Interfaces:**
- Consumes: `PINNED_COMMIT`, `pst_root` (Task 1).
- Produces: `class PstError(RuntimeError)`; `GitFn = Callable[[Path, Sequence[str]], str]`; `run_git(root: Path, args: Sequence[str]) -> str` (stdout stripped; `PstError` on failure); `TOOLS_PST: Path` (`<repo>/tools/pst`); `check_pin(root: Path, git: GitFn = run_git) -> str` (returns HEAD; raises `PstError` — missing root: "no pysystemtrade checkout at {root}; set AFTS3_PST_ROOT"; other commit: "pysystemtrade at {root} is at {head}; AFTS3 is pinned to {PINNED_COMMIT}. Check out the pinned commit, or move the pin after the parity tests pass (I§5.5)."); `sibling_python(root: Path) -> Path` (`root/.venv/bin/python`; missing → `PstError` quoting `uv venv --python 3.12` and `uv pip install -e ".[parquet,dev]"`); `run_driver(name: str, args: Sequence[str], *, root: Path | None = None, timeout: float = 1800.0, git: GitFn = run_git, run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> str` — pin check, then `[python, TOOLS_PST / name, *args]` with `cwd=root`, text capture; non-zero exit → `PstError` with the driver name, exit code and the last 20 stderr lines; timeout → `PstError`; returns stdout.
- `tools/pst/check_env.py` imports `sysdata.parquet.parquet_access` and prints JSON `{"python": …, "pandas": …, "sysdata": <package path>}`.
- `afts3 pst check` prints `root`, `commit` (with `pinned: yes`), `python`, `pandas`; exit 0, else `error: …` and exit 2.

- [ ] **Step 1: Failing tests** (fakes for `git` and `run`; no subprocess): `test_check_pin_accepts_pinned_commit`; `test_runner_refuses_other_commit` (both shas in the message; `run` never called); `test_runner_reports_missing_root`; `test_runner_reports_missing_venv` (message contains `uv venv --python 3.12`); `test_run_driver_command_line` (argv `[root/.venv/bin/python, TOOLS_PST/"x.py", "a"]`, `cwd == root`); `test_run_driver_nonzero_exit_raises_with_stderr_tail` (30 stderr lines → message holds lines 11–30 only); `test_run_driver_timeout`; `test_cli_pst_check_ok`, `test_cli_pst_check_wrong_commit_exits_2`. Integration (`pysystemtrade`): `test_pst_check_against_sibling` — `main(["pst", "check"]) == 0`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** unit tests, linters → PASS; with the owner's sibling environment in place, `AFTS3_PST_ROOT=../pysystemtrade uv run pytest tests/integration/test_pst_sibling.py -q` → PASS (otherwise record it as pending the owner action).
- [ ] **Step 5: Commit** `feat(integrations): run drivers in the sibling pysystemtrade environment with a pin check; afts3 pst check`.

### Task 3: Store formats, `write_store` and `PstParquetRepository` (FR-I02)

**Files:**
- Create: `src/afts3/integrations/pysystemtrade/formats.py`, `store.py`, `repository.py`; `tests/unit/test_pst_formats.py`, `tests/unit/test_pst_repository.py`
- Modify: `tests/unit/test_repository_contract.py` (`CASES["pst"]`)

**Interfaces:**
- `formats.py`: `ADJUSTED_PRICES = "futures_adjusted_prices"`, `MULTIPLE_PRICES = "futures_multiple_prices"`, `SPOT_FX = "spotfx_prices"`, `STRATEGY_POSITIONS = "strategy_positions"`, `STORE_INDEX_NAME = "index"`, `MULTIPLE_COLUMNS = ("CARRY", "CARRY_CONTRACT", "PRICE", "PRICE_CONTRACT", "FORWARD", "FORWARD_CONTRACT")` (S§4.1's CSV order; readers select by name, and Task 6 aligns `write_store`'s column order with what pysystemtrade's writer produces if it differs), `CARRY_COLUMNS: dict[str, str]` (`PRICE`→`price`, … `FORWARD_CONTRACT`→`forward_contract`); `daily_index(data: pd.DataFrame | pd.Series) -> same type` — tz-aware index → `ValueError`; sort by time (stable); convert to `datetime64[ns]`; one row per calendar day that has a stamp, holding **each column's last valid value of that day** (NaN only when the column has no valid value that day; S§4.2 "latest known value"); stamp it at midnight; index name `date` (`PST-001`); `daily_multiple_prices(frame: pd.DataFrame) -> pd.DataFrame` — `daily_index` for multiple prices, except that each contract column takes its value from the stamp of its price's last valid value (`PRICE_CONTRACT` with `PRICE`, `CARRY_CONTRACT` with `CARRY`, `FORWARD_CONTRACT` with `FORWARD`), or from the day's last stamp when that price has no valid value; a day with one stamp is returned unchanged; `contracts_to_int64(values: pd.Series) -> pd.Series` (`Int64`; `""`, `"nan"`, `None`, NaN → `<NA>`; exactly 8 digits else `ValueError` naming the value); `int64_to_contracts(values: pd.Series) -> pd.Series` (`<NA>` → `""`, else `f"{v:08d}"`); `fx_identifier(currency: str) -> str` (`"EUR"` → `"EURUSD"`).
- `store.py`: `write_store(repo: MarketDataRepository, codes: Sequence[str], store: Path, currencies: Sequence[str] = ()) -> list[Path]` — writes with pandas exactly what pysystemtrade's Parquet classes write from the exported CSVs (Task 6 proves it): `futures_adjusted_prices/{CODE}` (`price`), `futures_multiple_prices/{CODE}` (the six columns; prices float64; contracts `str`, `""` when missing; `FORWARD` NaN and `FORWARD_CONTRACT` `""` when AFTS3 has no forward), `spotfx_prices/{CCY}USD` (`price`); index named `"index"`; `to_parquet(coerce_timestamps="us", allow_truncated_timestamps=True)`. Docstring lines `AFTS: new` and `PST: sysdata.parquet.parquet_access.ParquetAccess`.
- `repository.py`: `class PstParquetRepository` implementing `MarketDataRepository`: `__init__(self, store: Path | str, local: MarketDataRepository | None = None)` (store must be a directory, else `FileNotFoundError`; `local` defaults to a `ParquetRepository()` built on first use). `daily_prices(code)`: rows = `daily_index` of the adjusted prices; `adjusted` = `price`; `current` = `daily_index(multiple)["PRICE"]` reindexed onto those rows (Owner decisions 1–2). `carry(code)`: `daily_index(multiple)`, renamed, contracts through `contracts_to_int64`; `forward`/`forward_contract` dropped when every `FORWARD` is NaN and every `FORWARD_CONTRACT` missing (`PST-003`). `fx_rate(ccy)`: USD as `ParquetRepository` (one 1.0 on 1900-01-01); else `spotfx_prices/{CCY}USD` `price` → `daily_index`, name `rate`. `hourly_prices(code)`: `KeyError("PstParquetRepository offers no hourly prices")`. `available(kind)`: `daily`/`carry` → sorted codes present in both price collections; `fx` → currencies; `hourly` → `[]`. `catalogue()`, `example_returns()` → `local`. Every frame passes `validate` (`DAILY_PRICES`, `CARRY`, `FX`) before it is returned. A missing file → `KeyError` naming collection, identifier and the available identifiers.

- [ ] **Step 1: Failing tests** (stores built in `tmp_path` with `write_store` from `FakeRepository`, or hand-written frames for odd layouts): `test_daily_index_keeps_last_observation_per_day` (stamps 2026-12-03 15:00, 2026-12-03 23:00, 2026-12-04 23:00 → two rows at midnight, the first holding the 23:00 value); `test_daily_index_converts_us_unit_to_ns`; `test_daily_index_refuses_tz_aware`; `test_contracts_to_int64` (parametrised `"20221200"`→20221200, `""`, `"nan"`, `None`, `nan` → `<NA>`); `test_contracts_to_int64_rejects_bad_value` (`"2022120"`); `test_int64_to_contracts_round_trip`; `test_write_store_layout` (paths, index name `"index"`, contracts as strings with `""` for missing); **`test_read_normalises_us_unit_and_intraday_stamps`**; **`test_partial_store_raises_key_error`** (multiple prices missing → message names `futures_multiple_prices` and the code; FX missing → names `EURUSD`); **`test_available_requires_both_collections`**; `test_current_on_adjusted_dates` (multiple prices with one extra and one missing date → rows are the adjusted dates, `current` NaN on the missing one); `test_forward_dropped_only_when_absent` (with forward → six columns; without → exactly AFTS3's four); `test_hourly_not_offered`; `test_catalogue_delegated`. Contract test: `CASES["pst"]` = a session-scoped store written by `write_store(ParquetRepository(), ["SP500_micro"], <tmp>, ["EUR"])`, codes `("SP500_micro", "SP500_micro", "EUR")`.
- [ ] **Step 2: Run** `uv run pytest tests/unit/test_pst_formats.py tests/unit/test_pst_repository.py tests/unit/test_repository_contract.py -q` → FAIL. **Step 3: Implement.**
- [ ] **Step 4: Run** → PASS (the hourly contract test skips for `pst`); full suite and linters → PASS, no warnings.
- [ ] **Step 5: Commit** `feat(integrations): read pysystemtrade's Parquet store as a MarketDataRepository; write_store for tests and the book`.

### Task 4: Export to pysystemtrade's CSV layout (FR-I01) and `afts3 pst export`

**Files:**
- Create: `src/afts3/integrations/pysystemtrade/export.py`, `tests/unit/test_pst_export.py`
- Modify: `src/afts3/cli.py` (`pst export`), `tests/unit/test_cli.py`

**Interfaces:**
- Consumes: `formats.int64_to_contracts`, `formats.fx_identifier`, `formats.MULTIPLE_COLUMNS` (Task 3).
- Produces: `export_csv(repo: MarketDataRepository, codes: Sequence[str], dest: Path, *, currencies: Sequence[str] = (), costs: Mapping[str, float] | None = None) -> list[Path]` writing S§4.1's five layouts under `dest`: `adjusted_prices_csv/{CODE}.csv` (`DATETIME,price`), `multiple_prices_csv/{CODE}.csv` (`DATETIME,CARRY,CARRY_CONTRACT,PRICE,PRICE_CONTRACT,FORWARD,FORWARD_CONTRACT`), `fx_prices_csv/{CCY}USD.csv` (`DATETIME,PRICE`), `csvconfig/instrumentconfig.csv` (`Instrument,Description,Pointsize,Currency,AssetClass,PerBlock,Percentage,PerTrade,Region`; `Pointsize` = `multiplier`, empty `Description`/`Region` written as empty fields, `PerBlock` = `Percentage` = `PerTrade` = 0), `csvconfig/spreadcosts.csv` (`Instrument,SpreadCost`; `SpreadCost = cost_per_contract / multiplier`, `costs` overriding the catalogue). `DATETIME` formatted `%Y-%m-%d %H:%M:%S` at 00:00:00; floats at full precision (pandas' default shortest round-trip repr); rows are AFTS3's rows. Currencies = the instruments' non-USD currencies ∪ `currencies`. Refusals (`ValueError`, naming the instrument): no cost from config or catalogue; several series (`VIX` → `VIX_C1..C3`). `PST:` lines name the three CSV classes.
- `afts3 pst export (--instruments A,B | --config FILE) --to DIR [--fx EUR,…]`: with `--config`, its instruments and their `cost_per_contract`; a code in the config's `synthetic` section is refused. Prints the number of files written.

- [ ] **Step 1: Failing tests** (real data through `ParquetRepository` unless noted): `test_export_writes_the_five_layouts` (exact header lines); `test_datetime_at_midnight` (first SP500_micro adjusted line starts `1982-09-14 00:00:00,`); `test_contract_ids_are_8_digit_strings` (last SP500_micro multiple row: `PRICE_CONTRACT` `20221200`, `CARRY_CONTRACT` `20230300`; a missing contract is an empty field); `test_rows_are_afts3_rows` (adjusted / multiple rows: SP500_micro 10 188 / 10 434, US10 10 096 / 10 484, GAS_US 8 071 / 8 382); `test_forward_empty_without_forward` (SP500_micro empty, US10 filled); `test_spread_cost_carries_the_whole_cost` (`SpreadCost × Pointsize` = 0.875, 9.5, 15.3 within 1e-12); `test_config_cost_overrides_catalogue`; `test_refuses_instrument_without_cost` (`FakeRepository`); `test_refuses_multi_series_instrument` (`VIX`); `test_export_values_round_trip_through_pandas` (CSV read back equals AFTS3's values exactly); `test_cli_pst_export` and `test_cli_pst_export_refuses_synthetic` (`examples/configs/ch30_calendar_vix.yaml`).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** the new tests, full suite, linters → PASS.
- [ ] **Step 5: Commit** `feat(integrations): export AFTS3 data in pysystemtrade's CSV layout; afts3 pst export`.

### Task 5: Traceability — parity log, pysystemtrade map, guards (FR-I07 format, FR-I15 skeleton)

**Files:**
- Create: `docs/parity-log.md`, `docs/pysystemtrade-map.md`, `tests/traceability/test_parity_log.py`, `tests/traceability/test_pysystemtrade_map.py`
- Modify: `README.md` (documentation links), `AGENTS.md` (one line: differences between AFTS3 and pysystemtrade go to the parity log, never the bug log)

**Interfaces:**
- Parity log (S§5.5): a summary table `| ID | Stage / case | Class | Resolution |`, then `### PST-NNN - <title>` entries with the fields `**Stage / case:**`, `**Symptom:**`, `**Cause:**`, `**Class:**`, `**Resolution:**`, `**Effect:**`. Class ∈ {`convention`, `design difference`, `bug in AFTS3`, `bug in pysystemtrade`, `open`}; Resolution ∈ {`configured away`, `tolerated`, `fixed in AFTS3`, `kept`}. Initial entries: **PST-001** timestamps (Task 3's `daily_index` rule; class convention, resolution configured away), **PST-002** one current price (F2; this plan's measurements as Symptom, Cause NOTE-002 and `daily_index`/`PRICE`, class convention, resolution tolerated; Effect filled by Task 6), **PST-003** forward columns absent from an export (class convention, configured away).
- Helpers in the test modules: `parity_entries(text: str) -> dict[str, dict[str, str]]`; `pst_paths(map_text: str) -> list[str]` — every backticked path in a table column headed `pysystemtrade`: `pkg.module.Name`, `path/file.ext`, `path/file.yaml:key`.
- Map: one table per area (S§9); Stage A rows: `MarketDataRepository` ↔ `sysdata.sim.futures_sim_data.futuresSimData`; `PstParquetRepository` ↔ `sysdata.parquet.parquet_access.ParquetAccess` and the three price classes; `write_store`, `export_csv` ↔ the CSV and Parquet classes; `daily_index` ↔ `PST-001`; catalogue costs ↔ `data/futures/csvconfig/instrumentconfig.csv`, `data/futures/csvconfig/spreadcosts.csv`.

- [ ] **Step 1: Failing tests:** `test_parity_summary_matches_entries`, `test_parity_entries_have_valid_class_and_resolution`, `test_fixed_parity_entries_name_existing_tests` (each *fixed in AFTS3* names a `def test_…` in `tests/**/*.py`), each with a companion on synthetic text that must fail (`…_detects_…`); `test_pst_docstring_lines_are_in_map` (every `PST:` line in `src/afts3` appears in the map) and `test_docstring_check_detects_missing`; `test_map_paths_exist_at_pin` (marker `pysystemtrade`: for `a.b.Name`, `a/b.py` or `a/b/__init__.py` exists at `PINNED_COMMIT` — `git -C <root> cat-file -e <pin>:<path>` — and `git grep -E "^(class|def) Name\b" <pin> -- <path>` finds it; a plain file exists; `file.yaml:key` has `^\s*key:`) and `test_map_path_check_detects_missing` (fake git).
- [ ] **Step 2: Run** → FAIL. **Step 3: Write** the two documents. **Step 4: Run** `uv run pytest tests/traceability -q` and, with `AFTS3_PST_ROOT`, `-m pysystemtrade` → PASS. Mutation evidence: delete a summary row; misspell a map path → the guards fail.
- [ ] **Step 5: Commit** `docs: parity log and pysystemtrade map with guards`.

### Task 6: Round trip through pysystemtrade's own code (FR-I03)

**Files:**
- Create: `tools/pst/csv_to_store.py`, `tests/integration/test_pst_roundtrip.py`
- Modify: `docs/parity-log.md` (PST-002 Effect), `docs/pysystemtrade-map.md`

**Interfaces:**
- Consumes: `export_csv` (Task 4), `run_driver` (Task 2), `PstParquetRepository`, `write_store` (Task 3).
- `tools/pst/csv_to_store.py --csv DIR --store DIR --instruments A,B --fx EUR`: reads with `csvFuturesAdjustedPricesData`, `csvFuturesMultiplePricesData`, `csvFxPricesData` (datapaths `DIR/adjusted_prices_csv` etc.; constructor argument names checked at the pin), writes with `parquetFuturesAdjustedPricesData`, `parquetFuturesMultiplePricesData`, `parquetFxPricesData` over `ParquetAccess(store)`; no private config, no MongoDB. Prints `{collection: [identifiers]}` as JSON; any exception → exit 1.

- [ ] **Step 1: Failing tests** (all `@pytest.mark.pysystemtrade`; a module fixture exports SP500_micro, US10, GAS_US and EUR to `tmp_path`, runs the driver, opens `PstParquetRepository`): `test_roundtrip_adjusted_and_fx_exact` (same index; `atol=1e-12`, `rtol=0`); `test_roundtrip_carry_exact` (same rows, columns and dtypes, `Int64` contracts equal, US10 keeps its forward); `test_roundtrip_current_is_exported_price` (`current` equals AFTS3's carry `price` on daily dates with a carry row, NaN on SP500_micro's 15 daily-only dates; the count of dates where it differs from AFTS3's daily `current` is printed and matches PST-002); `test_store_layout_matches_write_store` (each file of the driver's store and of `write_store`'s: same columns, dtypes after `pd.read_parquet`, index name and dtype, equal values — this keeps CI's store fixture honest); `test_backtest_on_store_equals_backtest_on_files` (`ch11_trend_and_carry` on both repositories: GAS_US positions, traded positions and returns equal on every date; SP500_micro positions and traded positions equal on dates before the first date where the inputs differ, which the test computes and asserts is 2022-09-09; with `costs_enabled: false`, SP500_micro and aggregate returns equal before that date too. With costs on they cannot be: NOTE-001 deflates every day's cost by the final vol, and the store's last 15 SP500_micro rows have no current price, so the final vol and every cost are NaN, a loss that `test_costs_on_store_backtest_loses_sp500_micro_returns` pins (measured 2026-12-05; recorded in PST-002; the engine's silent NaN is an open owner decision in the handover)).
- [ ] **Step 2: Run** with `AFTS3_PST_ROOT=../pysystemtrade` → FAIL (driver missing). **Step 3: Implement** the driver.
- [ ] **Step 4: Run** → PASS. A difference not explained by PST-001 to PST-003 (for example rows pysystemtrade's writer drops) stops the task: open a `PST-` entry with measured numbers before any assertion is adapted (S§4.3). Measure, in a scratch script, the US10 effect (a one-instrument EWMAC 16 config on both repositories: largest position difference, Sharpe on each) and SP500_micro's 2022-09-09 – 2022-09-30 differences; write them into PST-002's Effect.
- [ ] **Step 5: Commit** `test(integrations): round trip AFTS3 data through pysystemtrade's CSV and Parquet classes`.

### Task 7: Book 10.1 and the Stage A gate

**Files:** `book/10_1_one_instrument_many_contracts.py` (+ `.ipynb`, + `book/solutions/10_1_one_instrument_many_contracts_solution.py` and `.ipynb`), `book/README.md` (Part X header and row), `book/glossary.md`, `book/09_3_paper_trading_and_operations.py` ("Next" pointer), `docs/handover/HANDOVER.md`, this plan's status line.

- [ ] **Step 1: Notebook 10.1** (V§10.2 template; style model `book/08_3_calendar_spreads_vix.py`; public API only: `export_csv`, `write_store`, `PstParquetRepository`, `ParquetRepository`, into a temporary folder): pysystemtrade's data model — individual contracts (explained; AFTS3 holds none), roll calendars, multiple prices (priced, carry and forward contracts), Panama back-adjustment (the gap `adjusted − current` changes only at rolls — measured 2026-12-04: SP500_micro 159 of 159 changes fall on contract-change dates, GAS_US 287 of 290 and all 290 within a day; US10's fall a day off, NOTE-002; the notebook computes these, never types them), spot FX; the two conventions with computed numbers (PST-001, PST-002 with NOTE-002). Exercises with hidden checks: count the rolls of GAS_US from `PRICE_CONTRACT` changes; compute the back-adjustment gap on a roll date; find the dates where US10's two prices disagree. Every number in prose is computed; no advice; no URL beyond the pysystemtrade repository.
- [ ] **Step 2: Verify** `uv run pytest --nbmake book/10_1_*.ipynb book/solutions/10_1_*.ipynb` and `uv run pytest tests/unit/test_book_hygiene.py -q` → PASS; the reviewer tries naive answers (a printed value, a constant).
- [ ] **Step 3: Gate** — the gate commands of the milestone table; clean-clone check; Opus whole-stage review and one fix wave; handover: an "Integration" section (state, commands, the pin, rulings) and the remote corrected; plan status. Commit `docs: close Stage A (M8)`. Ask the owner to approve push and the pull request into `develop`.

---

## Stage B — M9: parity harness

### Task 7b: Owner decisions of the M8 gate (first task of M9)

**Files:**
- Modify: `src/afts3/integrations/pysystemtrade/formats.py` (`daily_index`, `daily_multiple_prices`), `src/afts3/integrations/pysystemtrade/runner.py` (`check_pin`), `src/afts3/backtest/engine.py` (`compute_returns`); `tests/unit/test_pst_formats.py`, `tests/unit/test_pst_runner.py`, `tests/unit/test_engine.py`, `tests/integration/test_pst_roundtrip.py`; `docs/parity-log.md` (PST-001, PST-002, PST-004), `docs/bug-log.md` (NOTE-030: summary row and entry), `docs/pysystemtrade-map.md`, `docs/spec/spec-pysystemtrade-integration.md` (§4.2, §4.4, §7), `AGENTS.md` (the pin sentence), `book/09_3_paper_trading_and_operations.py` and `.ipynb` (URL), `book/10_1_one_instrument_many_contracts.py` and `.ipynb` (the PST-004 sentence), this plan.

**Interfaces:**
- `daily_index(data)` and `daily_multiple_prices(frame)` (signatures unchanged): bins are business days as in `resample("1B")` — a Saturday or Sunday stamp belongs to the preceding Friday; per column the last valid value in the bin (contracts from their price's stamp, else from the bin's last stamp); a bin with at least one stamp gives a row (NaN where a column has no valid value); a business day with no stamp gives no row; index at midnight, `datetime64[ns]`, named `date`. Weekday data with one stamp per day come back unchanged (the round trip stays exact).
- `check_pin(root: Path, git: GitFn = run_git) -> str` (signature unchanged; returns HEAD): accepts HEAD = `PINNED_COMMIT`; else requires `git merge-base --is-ancestor <pin> HEAD` to succeed and every path of `git diff --name-only <pin> HEAD` to be under `afts3_bridge/` or equal `AFTS3-PATCHES.md`; then refuses when `git status --porcelain` lists a tracked path ending `.py` with a staged or unstaged change. Each refusal is a `PstError` naming HEAD, the pin and the offending paths.
- `compute_returns(config, inputs, held)` (signature unchanged): with `config.costs_enabled`, if `deflated_cost_per_contract(item.vol, cost)` has no finite value for an instrument → `ValueError` naming it, worded like `_unit_cost` ("No finite cost for {code!r}: its cost_per_contract deflated by the final vol is missing (is the last price or vol NaN?)").

- [ ] **Step 1: Stage refresh.** If the owner has merged a Stage A pull request into `develop`, merge `develop` into the branch (no rebase); re-run the gate commands (full suite, regression, `-m pysystemtrade`, whole book, linters) and record the counts in the ledger.
- [ ] **Step 2: Failing tests:** `test_daily_index_folds_weekend_into_friday` (Fri 23:00 = 1.0, Sun 23:00 = 3.0, Mon 23:00 = 4.0 → rows Fri = 3.0, Mon = 4.0, no weekend rows); `test_daily_index_matches_pysystemtrade_resample` (a synthetic IB-shaped frame — hourly stamps, a Sunday 23:00 bar, a weekday whose stamps are all NaN, a weekday with no stamp — every row AFTS3 returns equals `frame.resample("1B").last()` on that day, the NaN-only weekday is a NaN row, and the stampless weekday has no row); `test_daily_multiple_prices_folds_weekend_with_contracts`; `test_check_pin_accepts_bridge_descendant`, `test_check_pin_refuses_descendant_touching_upstream_files`, `test_check_pin_refuses_modified_tracked_py`, `test_check_pin_accepts_non_py_changes` (fake git); `test_compute_returns_raises_on_nan_final_vol` (a `FakeRepository` variant whose last price is NaN → `ValueError` naming the code); `test_costs_on_store_backtest_loses_sp500_micro_returns` becomes `test_costs_on_store_backtest_raises_for_sp500_micro` (marker `pysystemtrade`; `ValueError` naming SP500_micro). Existing single-stamp and round-trip tests stay as they are.
- [ ] **Step 3: Run** → FAIL. **Step 4: Implement.**
- [ ] **Step 5: Documents:** PST-004 → class `convention`, resolution `configured away` (pysystemtrade's rule; the stampless-business-day difference stated); PST-001 and PST-002 follow; NOTE-030 (port design: the original returns NaN silently; fixed; names the engine test); spec §4.2 and §7 (day rule), §4.4 (pin rule); map row for `daily_index`/`daily_multiple_prices` (counterpart `resample_prices_to_business_day_index`); `AGENTS.md` pin sentence; 09.3's two links → `https://github.com/pst-group/pysystemtrade`; 10.1's PST-004 sentence.
- [ ] **Step 6: Run** the full suite, `uv run pytest -m regression -q` (55 passed — no recipe result changes), `AFTS3_PST_ROOT=../pysystemtrade uv run pytest -m pysystemtrade -q`, the whole book (public API and engine changed), linters → PASS; Opus review (engine and reader: silent-error class). **Step 7: Commit** (Haiku, explicit file list) `feat: owner decisions of the M8 gate — pysystemtrade's day rule, pin accepts the bridge branch, costs on a NaN final vol raise`.

### Task 8: Parity configuration and harness (FR-I05)

**Files:**
- Create: `src/afts3/integrations/pysystemtrade/pst_config.py`, `tools/pst/run_case.py`, `tools/make_pst_parity.py`, `tools/pst/cases/p1_ewmac.yaml`, `tests/unit/test_pst_config.py`, `tests/unit/test_make_pst_parity.py`, `tests/integration/test_pst_run_case.py`; generated `tests/fixtures/parity/p1-ewmac/`, `tests/fixtures/parity/p2-ch11/`
- Modify: this plan (Step 1); `src/afts3/integrations/pysystemtrade/export.py` (`skip_rows_without_contracts`) and `tests/unit/test_pst_export.py`; `tests/traceability/test_pysystemtrade_map.py` (a `PST:` docstring line must be exactly one dotted path; YAML keys matched with `[ \t]*`, which git's regex on macOS understands); `docs/pysystemtrade-map.md` (a row per config key and per stage); `docs/architecture.md`; `AGENTS.md` (the generation command)

**Interfaces:**
- `pst_system_config(config: StrategyConfig, catalogue: InstrumentCatalogue) -> dict` — a pysystemtrade config pinning everything to AFTS3's values: `use_forecast_scale_estimates`, `use_forecast_weight_estimates`, `use_forecast_div_mult_estimates`, `use_instrument_weight_estimates`, `use_instrument_div_mult_estimates` all `False`; `forecast_scalars` from `afts3.forecasts.scaling` (`EWMAC_SCALARS[fast_span]`, `CARRY_SCALAR`); `forecast_weights` (config weights, else equal); `forecast_div_multiplier` (`get_fdm(n_rules, config.fdm_table)` when `fdm: auto`); `instrument_weights`; `instrument_div_multiplier = config.idm`; `notional_trading_capital = config.capital`; `percentage_vol_target = 100 × config.risk_target`; `forecast_cap: 20.0`; `buffer_method: forecast` (F1) and `buffer_size = buffer_fraction` for buffering, else `none`; `buffer_trade_to_edge: True`; `volatility_calculation` (`days = vol.span`, `slow_vol_years = vol.long_run_years`, `proportion_of_slow_vol = vol.long_run_weight`); `trading_rules` named `ewmac{fast}_{4·fast}` (`systems.provided.rules.ewmac.ewmac`, `Lfast`, `Lslow`) and `carry{span}` (`systems.provided.rules.carry.carry`, `smooth_days`), with data paths taken from `systems/provided/futures_chapter15/futuresconfig.yaml` at the pin (ruling 13: ewmac `rawdata.get_daily_prices`, `rawdata.daily_returns_volatility`; carry `rawdata.raw_carry`); `smooth_days = (span − 1) / 2` (ruling 14: pysystemtrade's `raw_carry.ewm(smooth_days)` is a centre of mass, AFTS3's `smoothed_carry` uses `ewm(span=span)`, BUG-004). Every other key with an AFTS3 value is set explicitly too (vol estimator keys, `forecast_floor`, `average_absolute_forecast`, weight smoothing spans `1`, fixed capital, cash costs deflated by vol, no roll costs, no long-only instrument, `start_date`); a config `multiplier` differing from the catalogue's (the export writes the catalogue's) and instrument weights not summing to 1 (pysystemtrade normalises them) → `ValueError`. `pst_export_costs(config) -> dict[str, float]` passes a config `cost_per_contract` to `export_csv(costs=...)` (zero for every instrument with costs off); `pst_run_options(config) -> {"delayfill": False, "roundpositions": bool}` (rounded under buffering or `round_positions`). A rule other than `ewmac` or `carry`, `dynamic_optimisation` or a synthetic → `ValueError`. Each key gets a map row.
- `tools/pst/run_case.py --csv DIR --config FILE.json --out DIR --instruments A,B (--roundpositions|--no-roundpositions) (--delayfill|--no-delayfill)` (`systems.provided.futures_chapter15.basesystem.futures_system`; no private config; JSON summary on the last stdout line): a pysystemtrade `System` over `csvFuturesSimData` on the export; writes per instrument, through `fixture_io.write_fixture` loaded by file path, the stages of S§5.3 (`vol`, `forecast_raw_<rule>`, `forecast_<rule>`, `combined_forecast`, `position`, `buffered_position`, `pnl`); the pysystemtrade method behind each stage is checked at the pin and gets a map row.
- `tools/make_pst_parity.py <case…>`: `PARITY_CASES = {"p1-ewmac": tools/pst/cases/p1_ewmac.yaml, "p2-ch11": examples/configs/ch11_trend_and_carry.yaml}`; `p1_ewmac.yaml` = `capital: 1_000_000`, `risk_target: 0.20`, `idm: 1.0`, `instruments: {SP500_micro: {weight: 1.0}}`, `rules: [{rule: ewmac, fast_span: 16}]` (slow span 64), `fdm: 1.0`, `position_management: {method: none}`, costs on (the default); per case: export to a temp dir, write the `pst_system_config` JSON, `run_driver("run_case.py", …)`, write `meta.json` (`case`, `pysystemtrade_commit`, `afts3_commit`, `afts3_dirty`, `config` with the AFTS3 config, the pysystemtrade config and the run options, `export_rules`, `stages` with each stage's pysystemtrade method and units, `created_utc`); writes nothing when the export or the driver fails. The export uses `export_csv(..., skip_rows_without_contracts=True)`: pysystemtrade's carry (`sysobjects.carry_data.rawCarryData`) reads contract ids as floats and fails on `""`, and AFTS3's carry tables have rows without contracts (holidays: 239 SP500_micro, 280 GAS_US, 1 US10), which hold no price or carry. `p1_ewmac.yaml` also needs `name: p1_ewmac`. Fixture layout: `tests/fixtures/parity/<case>/<instrument>/<stage>.parquet` (+ `stats.json`, `meta.json`), case `meta.json`.

- [x] **Step 1: Re-read** Tasks 8–10 against the code as Task 7b left it and update this plan in the same commit if anything moved (the stage refresh and the M9 commit authorisation were done at Task 7b and the M8 gate).
- [x] **Step 2: Failing tests:** `test_pst_config_p2` (for `ch11_trend_and_carry`: `forecast_scalars["ewmac16_64"] == EWMAC_SCALARS[16]`, `forecast_scalars["carry5"] == CARRY_SCALAR`, `forecast_div_multiplier == get_fdm(7, "combined")`, `buffer_method == "forecast"`, `buffer_size == 0.1`, `instrument_div_multiplier == 1.5`, `notional_trading_capital == 2_000_000`, `percentage_vol_target == 20.0`, every `use_*_estimates` is `False`); `test_pst_config_refuses_unsupported` (breakout rule; `dynamic_optimisation`); `test_make_pst_parity_calls_driver` (fake runner: driver `run_case.py`, the export folder, the JSON); `test_make_pst_parity_meta`; `test_make_pst_parity_writes_nothing_on_failure`; `test_make_pst_parity_unknown_case`.
- [x] **Step 3: Run** → FAIL. **Step 4: Implement.** **Step 5: Run** → PASS. Generate: `AFTS3_PST_ROOT=../pysystemtrade uv run python tools/make_pst_parity.py p1-ewmac p2-ch11`; check `meta.json` names `e70f2c8…`.
- [ ] **Step 6: Commit** `feat(parity): pysystemtrade config from an AFTS3 strategy; parity driver and fixtures for p1-ewmac and p2-ch11`.

### Task 9: Parity tests and classified differences (FR-I06, FR-I07)

**Files:**
- Create: `tests/parity/test_parity.py`, `tests/parity/tolerances.py`
- Modify: `docs/parity-log.md`; AFTS3 source only for a *bug in AFTS3* that moves no recipe result (otherwise BLOCKED, NFR-I10)

**Interfaces:**
- `tolerances.py`: `Tolerance(rtol: float, atol: float, pst_id: str)` (frozen dataclass); `DEFAULT = (1e-9, 1e-9)`; `TOLERANCES: dict[tuple[str, str], Tolerance]` keyed by `(case, stage)`; `SKIPPED: dict[tuple[str, str], str]` (stage → PST id).
- `test_parity.py` (`pytestmark = pytest.mark.parity`): `afts3_stages(case: str) -> dict[str, pd.DataFrame]` recomputed with the public API on AFTS3's own `ParquetRepository` (`prepare_inputs`; per rule `get_rule(name)` on `RuleInputs` for raw and capped forecasts; `compute_forecasts`, `compute_positions`, `manage_positions`, `compute_returns`), each stage on the fixture's units; `test_parity[case-stage-instrument]` compares on common dates.

*Corrections (Task 9, controller rulings 17–18, 20–22, fix round 1):* one file `tests/parity/test_parity.py` for both cases (S§5.4 amended). Three layers: end to end (`test_parity[case-stage-instrument]`, a smoke check: only the vol is compared), stage-isolated (`test_stage_isolated[case-check-instrument]`, a check `<stage>.from_<inputs>` feeds AFTS3's own stage function pysystemtrade's upstream stage) and chained (`<stage>.chain_from_pst_price_vol`: the engine's `compute_forecasts` → `compute_positions` → `manage_positions` on pysystemtrade's price, vol and roll rule). `tolerances.py`: `TOLERANCES: dict[tuple[str, str], tuple[Tolerance, ...]]`, where `Tolerance(rtol, atol, pst_id, instrument, start=None, end=None)` covers one instrument and optionally a date range (other instruments and dates keep `DEFAULT`); `NAN_EQUALS_ZERO: dict[tuple[str, str], NanRule]` pins the NaN-against-0 dates per instrument. Extra guards: every key names a check, each tolerance's own worst date uses more than half of it, a skipped check still differs. Entries PST-005 to PST-016; no difference was configurable on pysystemtrade's side and none is a bug in AFTS3, so no AFTS3 source changed. Also: `tools/pst/run_case.py` refuses a rule pysystemtrade leaves out of the combination (`check_forecast_weights`) and writes nothing until every instrument is computed; `tools/make_pst_parity.py` has `SKIP_ROWS_WITHOUT_CONTRACTS`; test `tests/unit/test_pst_case_driver.py`.

- [x] **Step 1: Failing guards:** `test_every_tolerance_cites_a_parity_entry`, `test_every_skip_cites_a_parity_entry`, `test_tolerance_guard_detects_unknown_id` (mutation evidence).
- [x] **Step 2: Run** the parity tests → expect failures; for each, find the cause in both code bases (`afts3.…` against `sysquant.…`/`systems.…`), open a `PST-` entry with measured numbers and a class, and only then configure it away (Task 8), fix it in AFTS3 (with a test) or add a tolerance or skip citing it. Start with `p1-ewmac` stage by stage (`vol` first).
- [x] **Step 3: Run** `uv run pytest -m parity -q`, the full suite, regression 55/55 → PASS.
- [ ] **Step 4: Commit** `test(parity): AFTS3 against pysystemtrade stage by stage; parity log entries`.

### Task 10: Map for the strategy pipeline, book 10.2, Stage B gate

**Files:** `docs/pysystemtrade-map.md` (tables: volatility, forecasts, scaling and combination, sizing and buffering; the config-key table — one row per `pst_system_config` key — and the parity-harness stage table were added in Task 8), `book/10_2_two_systems_one_strategy.py` (+ `.ipynb`, + solution), `book/README.md`, `book/glossary.md`, `docs/handover/HANDOVER.md`, this plan's status line.

- [ ] **Step 1: Map rows**; `-m pysystemtrade` map test → PASS.
- [ ] **Step 2: Notebook 10.2** — reading the parity log: why two correct systems disagree, each class shown with a computed comparison from the parity fixtures (read by path with a printed skip when missing, the 07.3 pattern); exercises: classify a planted difference, compute the effect of a vol-floor difference on a position.
- [ ] **Step 3: Gate** as Task 7 Step 3; commit `docs: close Stage B (M9)`; ask for push and the pull request.

---

## Stage C — M10: the P3 slice on the paper account

### Task 11a: Owner decisions of the M9 gate (first task of M10)

**Files:**
- Modify: `src/afts3/integrations/pysystemtrade/runner.py` (`check_pin`), `tests/unit/test_pst_runner.py`, `src/afts3/integrations/pysystemtrade/formats.py` and/or `src/afts3/integrations/pysystemtrade/repository.py` (carry), `tests/unit/test_pst_formats.py`, `tests/unit/test_pst_repository.py`, `docs/parity-log.md` (PST-017 → configured away), `docs/pysystemtrade-map.md`, `docs/spec/spec-pysystemtrade-integration.md` (§4.2, §4.4, §7), `AGENTS.md` (the pin sentence), this plan.

**Interfaces:**
- `check_pin(root: Path, git: GitFn = run_git) -> str` (signature unchanged): refuses modified tracked `*.py`, `*.yaml`, `*.yml` and `*.csv` files (staged or unstaged) in `git status --porcelain`, with the offending paths named; every other rule of Task 7b stays. The owner's other uncommitted files stay acceptable.
- The carry read from a store follows pysystemtrade's per-business-day mean of the annualised roll on the raw stamps. **Step 1 is a design step:** re-measure how AFTS3's carry rule consumes the daily carry table (`afts3.forecasts.rules.carry.annualised_carry`, `smoothed_carry`) and choose how the bridge delivers pysystemtrade's daily mean without changing the AFTS3 core beyond what Global Constraints allow (the core gains only `buffer_band` and `latest_targets`). If every option needs a core change (for example an optional annualised-roll column in the CARRY schema), stop and ask the owner with the options and their costs. One-stamp-per-day data must still round-trip exactly (the mean of one value is that value), so the Stage A round trip and the parity fixtures stay unchanged.

- [x] **Step 1: Design** (above): a ruling in the ledger, or an owner question with the options and their costs. Ruling 30: no core change and no schema change; the edge package's new `formats.daily_carry` (used by `PstParquetRepository.carry`) computes pysystemtrade's annualised roll on the raw stamps and its per-business-day mean, and on a day with two or more stamps sets `CARRY = PRICE − mean × d` (`d` from the row's own contracts), so that AFTS3's `annualised_carry` returns pysystemtrade's mean; a day with one stamp keeps its `CARRY`, and where the mean is not finite or `d` is zero or missing the carry is NaN (the residual in PST-017).
- [ ] **Step 2: Failing tests:** `test_check_pin_refuses_modified_tracked_yaml`, `test_check_pin_refuses_modified_tracked_csv`, `test_check_pin_accepts_owner_non_config_changes`, and a real-git test (`tmp_path`); a carry test on a synthetic IB-shaped frame (several stamps per business day with different contracts, and a weekend stamp) whose AFTS3 annualised carry equals `annroll.resample("1B").mean()` computed as pysystemtrade does.
- [ ] **Step 3: Run** → FAIL. **Step 4: Implement.**
- [ ] **Step 5: Documents:** PST-017 → resolution `configured away` (with the test that proves it); spec §4.2, §4.4 and §7; the map rows for the carry read and `check_pin`; the `AGENTS.md` pin sentence; this plan.
- [ ] **Step 6: Run** the full suite, `uv run pytest -m regression -q` (55/55), `uv run pytest -m parity -q`, `AFTS3_PST_ROOT=../pysystemtrade uv run pytest -m pysystemtrade -q`, the whole book, the linters → PASS; Opus review (reader: silent-error class).
- [ ] **Step 7: Commit** (Haiku, explicit file list), once the owner has re-authorised M10 commits (decision 11).

### Task 11: `buffer_band` and `latest_targets` (FR-I08, core)

**Files:**
- Create: `src/afts3/backtest/targets.py`, `tests/unit/test_targets.py`
- Modify: `src/afts3/trading/buffering.py`, `tests/unit/test_buffering.py`, this plan (Step 1)

**Interfaces:**
- `buffer_band(optimal: pd.Series, average_position: pd.Series, buffer_fraction: float = 0.10) -> tuple[pd.Series, pd.Series]` — `(lower, upper)`, exactly the two edge series `buffer_position` builds today (aligned, forward-filled, rounded); `buffer_position` calls it. Keeps the NFR-07 notice; `AFTS: ch8 · original: chapter8.apply_buffering_to_positions`; `PST: systems.buffering.calculate_buffers`.
- `@dataclass(frozen=True) InstrumentTarget(price_date: pd.Timestamp, price: float, optimal: float, lower: float, upper: float)`; `@dataclass(frozen=True) TargetPositions(capital: float, targets: dict[str, InstrumentTarget])`; `latest_targets(config: StrategyConfig, repo: MarketDataRepository) -> TargetPositions` — runs `prepare_inputs` → `build_universe` → `compute_forecasts` → `compute_positions`; the latest date is the latest last finite adjusted price over the instruments, and every instrument's must equal it (else `ValueError` naming each instrument and its date); `price` = adjusted on that date; `optimal` = that date's position (non-finite → `ValueError`); `buffering` → that date's `buffer_band`; `none` → `lower = upper = optimal`; `dynamic_optimisation` → `ValueError` (S§13 C7); `round_positions` ignored.

- [ ] **Step 1: Stage refresh** as Task 8 Step 1 (Owner decision 5 for M10).
- [ ] **Step 2: Failing tests:** `test_buffer_band_edges` (hand-computed edges on a five-row series, including a NaN average position forward-filled); `test_buffer_position_unchanged` (existing tests stay); `test_latest_targets_optimal_is_last_position` (equals `run_backtest(config, repo).positions` on the last date, `FakeRepository`); `test_latest_targets_buffering_band`; `test_latest_targets_none_band_is_optimal`; `test_latest_targets_refuses_dynamic_optimisation`; **`test_latest_targets_refuses_unequal_last_dates`**; `test_latest_targets_ignores_round_positions`; `test_latest_targets_refuses_nan_optimal`.
- [ ] **Step 3: Run** → FAIL. **Step 4: Implement.** **Step 5: Run** the new tests, the full suite and **regression 55/55** → PASS (the proof that the extraction changes no result).
- [ ] **Step 6: Commit** `feat(backtest): latest target positions and buffer bands (buffer_band extracted, no result change)`.

### Task 12: Targets file and `afts3 pst positions` (FR-I09, NFR-I09)

**Files:**
- Create: `src/afts3/integrations/pysystemtrade/targets_file.py`, `tests/unit/test_pst_targets_file.py`, `tests/integration/test_pst_positions.py`
- Modify: `src/afts3/cli.py` (`pst positions`), `tests/unit/test_cli.py`

**Interfaces:**
- `TARGETS_SCHEMA = "afts3.targets/1"`; `write_targets(path: Path, targets: TargetPositions, *, strategy_config: str, config_sha256: str, afts3_commit: str, pysystemtrade_commit: str, created_utc: datetime) -> None` (S§6.5 JSON; written to a temp file in the same folder, then renamed); `read_targets(path: Path) -> dict`; `validate_targets(doc: Mapping[str, object]) -> None` (`ValueError` naming the field: schema id, required keys, `base_currency == "USD"`, ISO dates, finite numbers, `lower ≤ upper`).
- `afts3 pst positions <config> --store PATH --capital X --out FILE`: `check_pin` first; `config.with_updates({"capital": X})`; `latest_targets(config, PstParquetRepository(store))`; `afts3_commit` = HEAD of the AFTS3 checkout, suffixed `-dirty` when the tree has changes; exit 2 and no file on any error.

- [ ] **Step 1: Failing tests:** `test_targets_round_trip` (write → read → validate; the S§6.5 keys); `test_validate_targets_rejects` (parametrised: wrong schema, `lower > upper`, NaN, non-USD, missing instrument field); `test_write_is_atomic` (a failing write leaves no file); **`test_positions_checks_pin_first`** (wrong commit → exit 2, no file, the repository never opened); `test_positions_capital_override`; `test_positions_no_file_on_error` (unequal last dates); integration `test_positions_end_to_end_under_60s` (`write_store` of the three paper instruments from AFTS3 data, `main([...])`, elapsed < 60 s, file validates).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS; run the whole book (CLI changed).
- [ ] **Step 5: Commit** `feat(integrations): targets file schema and afts3 pst positions`.

### Task 13: The hook in the fork — `afts3_bridge.runSystemAFTS3` (FR-I10)

**Files** (in `../pysystemtrade`, topic branch `feature-afts3-bridge` off the pin; the owner commits — Owner decision 5):
- Create: `afts3_bridge/__init__.py`, `afts3_bridge/run_system_afts3.py`, `afts3_bridge/targets.py`, `afts3_bridge/report.py`, `afts3_bridge/examples/private_config.yaml.example`, `afts3_bridge/examples/private_control_config.yaml.example` (S§6.6 entries, placeholders only), `afts3_bridge/tests/test_run_system_afts3.py`, `AFTS3-PATCHES.md`

**Interfaces:**
- `targets.py`: `class AFTS3TargetsError(Exception)`; `targets_command(afts3_root: str, config: str, store: str, capital: float, out: str) -> list[str]` = `["uv", "run", "--project", afts3_root, "afts3", "pst", "positions", config, "--store", store, "--capital", repr(capital), "--out", out]`; `validate_targets_for_strategy(doc: dict, instruments: list[str], latest_price_dates: dict[str, datetime.date]) -> None` (schema `afts3.targets/1`; instrument set equal to the AFTS3 config's `instruments` keys; `lower ≤ upper`; each `price_date` equals pysystemtrade's latest adjusted-price date for that instrument).
- `run_system_afts3.py`: `class runSystemAFTS3: __init__(self, data: dataBlob, strategy_name: str, afts3_config_filename: str, afts3_root: str, timeout_seconds: float = 120.0)`; `run_backtest(self) -> None` = S§6.6 steps 1–6: `require_paper_account` (Task 14); capital and base currency as `runSystemClassic._get_currency_and_capital` (non-USD → stop); run `targets_command` with the store from `data.config.get_element("parquet_store")` and a temp output; validate (latest dates from `diagPrices(data).get_adjusted_prices(code)`); write `bufferedOptimalPositions(date=now, lower_position, upper_position, reference_price=<file price>, reference_contract=dataContracts(data).get_priced_contract_id(code))` through `dataOptimalPositions.update_optimal_position_for_instrument_strategy` for each instrument, only after every instrument validated; copy the targets file into the strategy's backtest directory. Any failure: `data.log.critical`, raise, write nothing. Not derived code (written against pysystemtrade's API), so no NFR-I08 notice unless lines are copied from `run_system_classic.py`.
- `report.py`: `report_afts3(data, strategy_name: str) -> str` — the latest targets file and band per instrument (S§13 C3).

- [ ] **Step 1: Failing characterisation tests** (pysystemtrade's pytest in the sibling environment; fake `dataBlob`, capital, currency, contracts and optimal-positions objects; no IB, no MongoDB): `test_targets_command`; `test_hook_writes_buffered_positions` (fake AFTS3 output file → one `bufferedOptimalPositions` per instrument with the file's band, price and the priced contract); **`test_hook_refuses_stale_targets`**; **`test_hook_refuses_instrument_mismatch`**; `test_hook_refuses_non_usd_base`; `test_hook_stops_on_afts3_failure` (non-zero exit → nothing written); `test_hook_writes_nothing_if_one_instrument_invalid`; `test_hook_calls_paper_guard_first`.
- [ ] **Step 2: Run** `cd ../pysystemtrade && .venv/bin/python -m pytest afts3_bridge/tests -q` → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS; also upstream's suite (`.venv/bin/python -m pytest -q`) unchanged.
- [ ] **Step 5: Owner:** re-install the editable sibling (`uv pip install -e ".[parquet,dev]"`); check the import from outside the checkout (`cd "$(mktemp -d)" && <sibling>/.venv/bin/python -c "import afts3_bridge"`); review and commit on `feature-afts3-bridge`; `AFTS3-PATCHES.md` lists the commit and reason.

### Task 14: Paper-account guard (FR-I12, S§13 C4)

**Files:** fork `afts3_bridge/paper_guard.py`, `afts3_bridge/check_paper_account.py`, `afts3_bridge/tests/test_paper_guard.py`; AFTS3 `docs/runbooks/pst-daily-cycle.md` (step 1).

**Interfaces:**
- `is_paper_account(account_id: str) -> bool` — the rule confirmed in Step 1; until then it returns `False` for every id (refuse when unsure).
- `paper_account_problem(configured: str | None, managed: Sequence[str]) -> str | None` — a reason when `managed` is empty, `configured` is missing or not in `managed`, or any managed account is not a paper account; `None` otherwise.
- `require_paper_account(data: dataBlob) -> None` — reads `broker_account` from config and the Gateway session's `managedAccounts()` through pysystemtrade's IB connection (the object behind `sysbrokers/IB/ib_static_data.py`'s `ibconnection`, checked at the pin); raises with the reason.
- `check_paper_account.py [--show]`: exit 0 when the guard passes, 1 otherwise; `--show` prints the managed ids.

- [ ] **Step 1: IB fact (owner runs it):** with the Gateway logged in to the paper account, `check_paper_account.py --show`; record the observed id form (expected `DU…` for an individual paper account) in this plan and ADR-001; set `is_paper_account` to that rule.
- [ ] **Step 2: Failing tests:** `test_guard_accepts_paper`, `test_guard_refuses_live_like_id`, `test_guard_refuses_configured_not_managed`, `test_guard_refuses_no_accounts`, `test_guard_refuses_mixed_accounts`, `test_guard_refuses_missing_config`. **Step 3: Implement.** **Step 4: Run** → PASS. **Step 5: Owner** reviews and commits; `AFTS3-PATCHES.md` updated.

### Task 15: Reconciliation report (FR-I13)

**Files:** `src/afts3/integrations/pysystemtrade/reconcile.py`, `src/afts3/cli.py` (`pst reconcile`), `tests/unit/test_pst_reconcile.py`, `tests/unit/test_cli.py`.

**Interfaces:**
- `strategy_positions(store: Path, strategy: str, codes: Sequence[str]) -> dict[str, pd.Series]` — reads `strategy_positions/<identifier>` (identifier format checked at the pin in `sysdata/parquet/parquet_historic_strategy_positions.py`); `KeyError` naming what is missing.
- `reconcile(targets: Sequence[Mapping[str, object]], positions: Mapping[str, pd.Series]) -> pd.DataFrame` — one row per targets file and instrument: `created_utc`, `instrument`, `lower`, `upper`, `optimal`, `position` (the last recorded position before the next targets file's `created_utc`; for the newest file the latest position; every row is tested against its band, and for the newest file `status = pending` only when that position is outside the band and none is newer than the file — Ruling 49), `status` ∈ {`inside`, `break`, `missing`, `pending`}.
- `afts3 pst reconcile --store PATH --targets DIR --strategy NAME --out FILE.md` (a Markdown table plus a one-line count of breaks).

- [ ] **Step 1: Failing tests:** `test_reconcile_inside_band`, `test_reconcile_break_above_and_below`, `test_reconcile_missing_position`, `test_reconcile_uses_last_position_before_next_targets`, `test_reconcile_pending_for_newest`, `test_reconcile_newest_file_in_band_without_a_newer_fill_is_inside`, `test_reconcile_newest_file_outside_band_with_a_newer_fill_is_a_break`, `test_cli_pst_reconcile`, `test_cli_pst_reconcile_names_the_strategies_when_none_has_a_position`, `test_cli_pst_reconcile_lists_held_instruments_no_targets_file_names`, `test_cli_pst_reconcile_refuses_mixed_strategy_configs` (Rulings 49 and 50). **Step 2–4:** run → FAIL, implement, run → PASS; whole book (CLI changed). **Step 5: Commit** `feat(integrations): reconcile AFTS3 targets with pysystemtrade's strategy positions`.

### Task 16: Paper config and runbooks (FR-I11; S§6.1–6.3, §6.8)

**Files:** `examples/configs/pst_paper_trend_carry.yaml`, `tests/unit/test_paper_config.py`, `docs/runbooks/pst-bootstrap.md`, `docs/runbooks/pst-daily-cycle.md`, `docs/pysystemtrade-map.md` (production processes).

- [ ] **Step 1: Config:** chapter 11's seven rules and `buffering 0.1` on SP500_micro, US10, GAS_US, weights 1/3; `idm` = the book's value for three instruments, given by the owner and cited in a comment (never guessed); `capital` a placeholder with a comment (the hook passes pysystemtrade's capital, S§13 C8). Tests: `test_paper_config_loads`, `test_paper_config_instruments_have_ib_ids` (catalogue `ib_symbol`, `ib_exchange` non-empty), `test_paper_config_targets_smoke` (`latest_targets` on a `write_store` of AFTS3 data).
- [ ] **Step 2: Bootstrap runbook** (S§6.3; each command checked at the pin, with its interactive prompts and expected output): environment (MongoDB as a Homebrew service on localhost, Gateway paper port, private config from the templates, `PYSYS_PRIVATE_CONFIG_DIR` if used); pysystemtrade's instrument, roll and spread-cost config; `update_sampled_contracts`; `sysinit/futures/seed_price_data_from_IB.py`; `rollcalendars_from_db_prices_to_csv` into a folder outside both repositories, checked by eye; `multipleprices_from_db_prices_and_csv_calendars_to_db`; `adjustedprices_from_db_multiple_to_db`; `update_fx_prices`. Exit check: `afts3 pst check` and a `PstParquetRepository` read of the three instruments with no gap over five business days in the last year (a short script in the runbook).
- [ ] **Step 3: Daily-cycle runbook** (S§6.8): paper guard; `update_historical_prices`; `update_multiple_adjusted_prices`; `update_total_capital`, `update_strategy_capital`; `update_system_backtests` (choose `afts3_trend_carry` → the hook); `update_strategy_orders`; the stack handler in market hours; `afts3 pst reconcile`. Each step names who starts it (Owner decision 6), what to check and what to do when it fails.
- [ ] **Step 4: Run** the config tests and linters → PASS. **Step 5: Commit** `docs: paper strategy config, bootstrap and daily-cycle runbooks`.

### Task 17: First supervised cycles, ADR-001, book 10.3–10.4, Stage C gate (FR-I14, FR-I16)

**Files:** `docs/adr/ADR-001-production-path.md`, `book/10_3_the_production_loop.py`, `book/10_4_paper_trading_safely.py` (+ `.ipynb`, + solutions), `book/README.md`, `book/glossary.md`, `docs/pysystemtrade-map.md`, `docs/handover/HANDOVER.md`, this plan's status line.

- [ ] **Step 1: Bootstrap** (owner runs, agent records): the runbook to its exit check.
- [ ] **Step 2: First daily cycle** by hand, watched by the owner: every command, output file, order and fill recorded; `afts3 pst reconcile` with no unexplained break; failures fixed through this plan's tasks (tests first) and re-run.
- [ ] **Step 3: ADR-001** (S§6.9): context, decision P3, the evidence of Step 2, the paper-account rule of Task 14, consequences, when P1 would replace it; owner accepts.
- [ ] **Step 4: Notebooks** — 10.3 the production loop (processes, stores, the hook, the targets file; fixtures from `write_store` and `latest_targets` on AFTS3 data); 10.4 paper trading (the guard, reconciliation on synthetic positions with planted breaks, failure modes, what one to two years of history means for slow rules and the long-run vol, S§13 C1). No notebook connects to IB, MongoDB or the sibling.
- [ ] **Step 5: Gate** as Task 7 Step 3, plus the fork's `afts3_bridge/tests` green and `AFTS3-PATCHES.md` current; commit `docs: close Stage C (M10)`; ask for push and the pull request; the owner merges `feature-afts3-bridge` into the fork's `develop`. Stage D (weeks of paper trading) starts from its own intent or plan (S§1).

---

## Requirement coverage

| Spec | Task |
|---|---|
| FR-I01 export | 4 |
| FR-I02 `PstParquetRepository` | 3 |
| FR-I03 round trip | 6 |
| FR-I04 `afts3 pst check` | 2 |
| FR-I05 parity harness | 8 |
| FR-I06 parity tests | 9 |
| FR-I07 parity log and guard | 5, 9 |
| FR-I08 target positions | 11 |
| FR-I09 `afts3 pst positions` | 12 |
| FR-I10 `runSystemAFTS3` | 13 |
| FR-I11 bootstrap runbook | 16, 17 |
| FR-I12 paper-account guard | 14 |
| FR-I13 reconciliation | 15 |
| FR-I14 ADR-001 | 17 |
| FR-I15 pysystemtrade map | 5, 6, 8, 10, 16, 17 |
| FR-I16 Part X | 7, 10, 17 |
| NFR-I01–I10 | Global Constraints; I02 Task 1; I03 Tasks 1–2; I06 Task 3; I09 Task 12; I10 every gate |

## Execution notes (controller)

- Subagent-driven, as M3–M7: Sonnet implementers (code and notebooks), Haiku committers with explicit file lists (Owner decision 5), reviewers on review packages (`docs/handover/sdd-rules/review-package.sh`). **Opus** reviews the tasks where errors are silent — 3 (repository), 6 (round trip), 9 (parity), 11 (targets), 13 (hook), 14 (guard) — and each whole stage; Sonnet the others and the book; Haiku scoped re-reviews. Every new guard needs mutation evidence; book reviewers execute notebooks in scratch copies and try naive answers.
- Workspace: copy `docs/handover/sdd-rules/` into the plan's git-ignored workspace; `context.md` = this plan from "What exists" to the end of "Milestones and gates" (`awk '/^## What exists/{f=1} /^## Stage A/{f=0} f' docs/plan/plan-pysystemtrade-integration.md`); `book-rules.md`'s "Milestone additions" = Part X's APIs (`export_csv`, `write_store`, `PstParquetRepository`, `latest_targets`, `reconcile`) and PST IDs.
- Order: Stage A 1 → 2 → 3 → 4 → 5 → 6 → 7 (5 may run beside 4: disjoint files except `AGENTS.md`, which 5 edits after 4's commit). Stage B 7b → 8 → 9 → 10. Stage C 11a → 11 → 12, then 13 + 14 (fork) beside 15 (AFTS3), then 16 → 17. Run focused tests while a book writer works; the full suite at gates (the book-hygiene test scans every notebook).
- Rulings go into the ledger as `Ruling: <what> — <why> — <cost if wrong>` and are reported to the owner at each gate. Calls made in this plan: flat test files (`tests/unit/test_pst_*.py`); `write_store` public; the driver is `csv_to_store.py` (not `write_store.py`, to avoid two meanings); `PST-003` drops absent forward columns; `afts3_commit` gets `-dirty`; the targets file is written atomically; the hook writes nothing unless every instrument validates.
