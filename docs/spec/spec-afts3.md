# Spec: AFTS3 v3.0 — requirements and design

Author: septem9907 (product owner), drafted with Claude Code.
Date: 2026-11-22. Status: **accepted (2026-11-22)**; amended during M1–M5 (notes inline).
Stage: 2 · Design (ANT-SDLC). Input: [`docs/intent/intent-afts3.md`](../intent/intent-afts3.md) rev 2 (accepted).
Next artifact: `docs/plan/afts3-v3.0/plan-afts3.md`.

This spec turns the accepted intent into requirements and a design that a build plan can be written
against. Section references like *I§2.4* point to the intent. Areas of concern are flagged in §13 —
please read those first.

---

## 1. Scope summary

v3.0 delivers, on branch `develop` of the `afts3` repository:

1. An installable package `afts3` (src layout, `uv`, Python ≥ 3.12, pandas 3.x) implementing every
   technique in the original code, organised by domain.
2. All data as Parquet behind a repository interface.
3. Config-driven backtests and one runnable recipe per original chapter/script.
4. Golden-master regression tests against the original code, a bug log, and a chapter map enforced by a
   test.
5. The AFTS3 Book: Jupyter notebooks in `book/`, executed in CI.

Out of scope (I§7): DuckDB, polars, live trading, broker connectivity, running pysystemtrade in the same
environment, new strategies.

## 2. Requirements

### 2.1 Functional

| ID | Requirement | Intent |
|---|---|---|
| FR-01 | Load daily adjusted and current prices, carry data, hourly prices, FX rates, the instrument catalogue and the example instrument returns from Parquet through one repository interface. | I§2.1, C3 |
| FR-02 | Provide a one-off converter from the original CSVs to the Parquet layout in §4, with schema validation. | C3 |
| FR-03 | Compute performance statistics: annualised mean, std, Sharpe, skew, lower/upper tail ratios, average and max drawdown, at natural/daily/weekly/monthly/yearly frequency. | ch1 |
| FR-04 | Estimate volatility: % or price-difference returns; EWMA (span 32) blended 70/30 with a 10-year average; annualised or daily; price-terms conversions. | ch3 |
| FR-05 | Size positions: fixed and variable risk, multi-instrument with weights, IDM and FX; minimum capital; turnover. | ch2–4 |
| FR-06 | Forecast rules: EWMAC (any speed), carry (any smoothing span), adjusted trend (double-V), vol-regime attenuation, spot trend, seasonally adjusted carry, normalised trend, asset-class trend, cross-sectional momentum, cross-sectional carry, breakout, value, acceleration, skew, trend filter (long-only and long/short), mean-reversion (hourly). | ch5–24, 26 |
| FR-07 | Forecast processing: scalars, capping at ±20, weighted combination, FDM (interpolated table), conversion to positions (`forecast × average position / 10`). | ch7–11 |
| FR-08 | Costs: cost per contract, vol-deflated historical costs, costs in SR units, P&L net of costs. | ch5, ch4 static selection |
| FR-09 | Buffering (no-trade zone) of positions. | ch8 |
| FR-10 | Portfolio construction: correlation/covariance estimation (weekly, exponentially weighted), handcrafted weights by clustering, greedy static instrument selection by risk-adjusted cost and expected SR, IDM from correlations. | ch4 extras, `correlation_estimate` |
| FR-11 | Dynamic optimisation with integer contracts: greedy search minimising tracking error; variant with cost penalty and tracking-error buffering. | ch25 (+ variants) |
| FR-12 | Dynamic allocation between strategies based on relative performance. | ch16 |
| FR-13 | Hourly event-driven simulation: market/limit orders, tick-size rounding, fills, P&L from trades; mean-reversion strategy and its overlay variant (trend sign, vol attenuation). Recipes `26` and `27` are runners (`afts3.chapters`), not YAML configs: the event simulator has its own inputs and result type (`EventResult`), not a `StrategyConfig`. | ch26–27 |
| FR-14 | Relative value: synthesise spread/triplet instruments from component instruments with ratios; calendar spreads. | ch28–30 |
| FR-15 | `tactic4` portfolio-risk example using the covariance estimates. The original script stops before any risk calculation (NOTE-018): the backtest matches it, the risk calculation (`afts3.portfolio.risk`) is ours and built on the original's covariance functions, not the book's published method. | tactic4 |
| FR-16 | A strategy config format (§6) and `afts3 backtest <config>`; `afts3 chapter <id>` runs the recipe for an original chapter/script; `afts3 data convert`; `afts3 chapters` lists recipes. | I§2.1, I§2.4 |
| FR-17 | Reports: stats table and equity/drawdown plots, available from Python and saved by the CLI to an output folder. | I§2.1 |
| FR-18 | Instrument catalogue with room for IB identifiers. | C11 |

### 2.2 Non-functional

| ID | Requirement |
|---|---|
| NFR-01 | pandas ≥ 3.1, numpy, scipy, matplotlib, pyarrow, PyYAML, pydantic ≥ 2 are the only runtime dependencies. No polars/DuckDB/daft. |
| NFR-02 | No `FutureWarning`/`DeprecationWarning` from `afts3` code; pytest runs with `-W error::FutureWarning -W error::DeprecationWarning` scoped to `afts3`. |
| NFR-03 | Calculation code is pure functions or frozen dataclasses on pandas/numpy objects; I/O only in `afts3.data`, `afts3.reporting`, `afts3.cli`. |
| NFR-04 | Public functions have type hints and a docstring with an `AFTS:` reference line (§9). |
| NFR-05 | black/isort/ruff clean at 88 chars; `legacy/` excluded. |
| NFR-06 | Full unit + regression test run under 3 minutes on a laptop; notebooks run separately (`uv run pytest --nbmake book book/solutions`). |
| NFR-07 | GPL-3.0: `LICENSE` kept; every module derived from the original code carries the Carver copyright notice plus "Modified by septem9907 for AFTS3" (I C6). |
| NFR-08 | Matplotlib never selects a backend at import time. |

## 3. Architecture

### 3.1 Design principles

- **Organised by domain, not by chapter.** Each concept has exactly one home.
- **Functional core, thin shell.** Calculations are pure and easy to teach and test; the shell (data,
  config, CLI, reporting) is small.
- **Borrow pysystemtrade's ideas, not its surface.** Separate domain objects, a data abstraction and a
  staged pipeline — but no `sys*` naming, no production layers, no caching framework until a need is
  shown. Instrument codes and catalogue columns follow pysystemtrade so data can be exchanged later.
- **Explicit over clever.** A learner should be able to read a backtest top to bottom.

### 3.2 Repository layout

```
afts3/
├── pyproject.toml            # uv project, deps, tool config
├── README.md                 # what/why/how, quick start
├── AGENTS.md                 # durable agent guidance; CLAUDE.md imports it (Constitution §7)
├── LICENSE                   # GPL-3.0 (unchanged)
├── data/                     # Parquet data (layout §4), committed (CSVs total 8.6 MB; Parquet smaller)
├── src/afts3/
│   ├── __init__.py
│   ├── constants.py          # BUSINESS_DAYS_IN_YEAR=256, FORECAST_CAP=20, AVG_ABS_FORECAST=10 …
│   ├── timeseries.py         # align_to_index (added after the M0 review)
│   ├── data/
│   │   ├── repository.py     # MarketDataRepository protocol
│   │   ├── parquet.py        # ParquetRepository (default)
│   │   ├── schemas.py        # column/dtype definitions + validate()
│   │   └── convert.py        # CSV → Parquet (used by `afts3 data convert`)
│   ├── instruments.py        # Instrument dataclass, InstrumentCatalogue
│   ├── analytics/
│   │   ├── returns.py        # P&L → % returns, aggregation
│   │   └── stats.py          # calculate_stats, drawdown, tail ratios, frequencies
│   ├── risk/
│   │   ├── volatility.py     # VolEstimate, blended EWMA vol
│   │   ├── sizing.py         # positions from risk, min capital, IDM helpers
│   │   └── turnover.py
│   ├── forecasts/
│   │   ├── registry.py       # rule registry: name → callable + parameter schema
│   │   ├── scaling.py        # scalars, cap, FDM table/interpolation
│   │   ├── combine.py        # weighted combination → combined forecast
│   │   └── rules/
│   │       ├── trend.py      # ewmac, trend filter, adjusted trend (double V)
│   │       ├── carry.py      # annualised/vol-adjusted/smoothed carry, seasonal carry
│   │       ├── prices.py     # synthetic spot, normalised, asset-class, relative prices
│   │       ├── cross_sectional.py  # cross-sectional momentum and carry
│   │       ├── breakout.py, value.py, accel.py, skew.py
│   │       ├── regime.py     # vol-regime attenuation
│   │       └── mean_reversion.py   # hourly MR forecast, equilibrium, overlays
│   ├── portfolio/
│   │   ├── correlation.py    # weekly returns, EW correlation/covariance estimates
│   │   ├── handcrafting.py   # clustering + handcrafted weights
│   │   ├── selection.py      # static instrument selection
│   │   ├── risk.py           # expected portfolio risk from the covariances (tactic 4, ours)
│   │   └── allocation.py     # dynamic strategy weighting (ch16)
│   ├── trading/
│   │   ├── buffering.py      # no-trade zone
│   │   ├── costs.py          # cost per contract, deflated costs, SR costs
│   │   └── optimisation.py   # dynamic optimisation (greedy, costs, buffering)
│   ├── backtest/
│   │   ├── pnl.py            # vectorised daily P&L with costs and FX
│   │   ├── engine.py         # run_backtest(StrategyConfig, repo) → BacktestResult
│   │   ├── synthetic.py      # synthetic instruments (config `synthetic`): weighted sums of component prices and carry
│   │   └── event/            # hourly event-driven simulation
│   │       ├── orders.py     # Order, OrderType, ListOfOrders, Trade
│   │       ├── fills.py      # market/limit fill rules, tick size
│   │       ├── simulator.py  # loop over bars, apply strategy order function
│   │       ├── mean_reversion.py  # fast mean reversion: settings, order function, run
│   │       └── pnl.py        # trades frame, percentage returns from trades
│   ├── config/
│   │   └── models.py         # pydantic StrategyConfig etc. (§6)
│   ├── chapters.py           # recipe registry: chapter id → config path / runner
│   ├── book/                 # what the notebooks share: checks.py, helpers.py
│   ├── reporting/
│   │   ├── plots.py
│   │   └── report.py
│   └── cli.py                # argparse entry point `afts3`
├── examples/configs/         # ch01_buy_and_hold.yaml … ch30_calendar_vix.yaml, tactic4.yaml …
├── book/                     # notebooks (§10)
├── legacy/afts_original/     # read-only copy of the original .py files (no CSVs)
├── tests/
│   ├── unit/                 # one file per module
│   ├── regression/           # golden-master comparisons
│   ├── traceability/         # chapter-map completeness
│   ├── fixtures/golden/      # Parquet outputs captured from the original code
│   └── conftest.py
├── tools/
│   └── make_golden.py        # regenerates golden fixtures from the tag `originals` (§11.2)
└── docs/
    ├── intent/  spec/  plan/
    ├── architecture.md       # short, kept current; diagrams of §3.3
    ├── chapter-map.md        # §9
    └── bug-log.md            # §8
```

### 3.3 Dependency rules

```
constants ← instruments ← data
analytics, risk ← forecasts ← portfolio, trading ← config ← backtest ← chapters ← cli
(amended after the M1 review: `config` sits below `backtest` — the engine takes a `StrategyConfig`)
reporting depends on analytics only; nothing in the core imports reporting, cli or data.parquet.
timeseries (alignment helpers) depends only on pandas and may be imported by every layer.
book (answer checks and plot style of the notebooks) depends on nothing; only the notebooks import it.
log (logging set-up for the command line, stage durations) depends on nothing; backtest and cli use it.
```

Calculation modules receive data as arguments; only `backtest.engine`, `chapters`, `cli` and notebooks
talk to a repository. A unit test asserts these import rules (via `ast` scan) so the layering cannot erode.

### 3.4 Daily backtest pipeline

```
repository ──► prices, carry, fx, instrument
   │
   ▼
risk.volatility.VolEstimate ──► risk.sizing.average_position (capital, τ, weight, IDM, FX, multiplier)
   │
   ▼
forecasts.rules.* (per rule, per instrument) ──► scaling (scalar, cap) ──► combine (weights, FDM, cap)
   │
   ▼
position = combined_forecast × average_position / 10
   │
   ├──► trading.buffering (default)  or  trading.optimisation (dynamic, whole portfolio)
   ▼
backtest.pnl (price change × lagged position × multiplier × FX − deflated costs) / capital
   │
   ▼
analytics.stats ──► BacktestResult (positions, forecasts, returns per instrument, portfolio returns, stats)
```

Chapters that are not "forecast → position" pipelines get dedicated entry points that reuse the same
pieces: ch1–4 (no forecast; constant +1), ch16 (combine two `BacktestResult`s), ch25 (optimiser on top of
unrounded positions), ch26–27 (`backtest.event`), ch28–30 (`backtest.synthetic` creates a new instrument
then the normal pipeline runs).

## 4. Data design

### 4.1 Layout and schemas

All tables are Parquet (pyarrow engine, zstd compression). The time column is stored as a real column
(not the pandas index) named `date` (daily) or `datetime` (hourly), timezone-naive, nanosecond precision;
the repository returns pandas objects indexed by it.

| Path | Columns (dtype) | Source CSV |
|---|---|---|
| `data/prices/daily/{code}.parquet` | `date`, `adjusted` (float64), `current` (float64) | `{x}.csv` (`underlying` renamed `current`) |
| `data/prices/hourly/{code}.parquet` | `datetime`, `price` (float64) | `{x}_hourly.csv` |
| `data/carry/{code}.parquet` | `date`, `price` (float64), `carry` (float64, nullable), `price_contract` (Int64, YYYYMMDD), `carry_contract` (Int64) | `{x}_carry.csv` |
| `data/fx/{ccy}usd.parquet` | `date`, `rate` (float64; USD per unit of `ccy`) | `eur_fx.csv` → `eurusd.parquet` |
| `data/instruments/catalogue.parquet` | §4.2 | `instrument_config.csv` + values hard-coded in scripts |
| `data/returns/example_instrument_returns.parquet` | `date`, one float64 column per instrument code | `example_instrument_returns.csv` |

`{code}` is the lowercase file form of the instrument code (e.g. `sp500_micro`, `gas_us`), with a
contract-series suffix where one instrument has several series (`vix_c1`, `vix_c2`, `vix_c3`; see §13 C5).

### 4.2 Instrument catalogue

Columns mirror pysystemtrade's `instrumentconfig.csv` plus IB fields from its `ib_config_futures.csv`:

| Column | Meaning |
|---|---|
| `instrument_code` | canonical code, pysystemtrade-aligned (see mapping) |
| `description`, `asset_class`, `region`, `currency` | metadata (`asset_class` used by ch18/20) |
| `multiplier` | point value |
| `tick_size` | minimum price increment |
| `commission`, `spread_ticks`, `cost_per_contract` | cost inputs (cost per contract in instrument currency) |
| `rolls_per_year`, `sr_cost` | from `instrument_config.csv` |
| `snapshot_price`, `snapshot_fx`, `snapshot_ann_std` | the config snapshot used by instrument selection |
| `ib_symbol`, `ib_exchange`, `ib_currency`, `ib_multiplier`, `ib_price_magnifier` | nullable; filled where known |

Code mapping for the daily/hourly/carry series (multipliers verified against pysystemtrade):

| Original | Canonical | Multiplier | IB (from pysystemtrade) |
|---|---|---|---|
| `sp500` | `SP500_micro` | 5 | MES / CME |
| `eurostx` | `EUROSTX` | 10 | ESTX50 / EUREX |
| `us2`, `us5`, `us10` | `US2`, `US5`, `US10` | 2000, 1000, 1000 | ZT, ZF, ZN / CBOT |
| `gas` | `GAS_US` | 10000 | NG / NYMEX |
| `vix1`, `vix2`, `vix3` | `VIX` series `VIX_C1/C2/C3` (see §13 C5) | 1000 | VIX / CFE |

The 16 instruments of `instrument_config.csv` already use pysystemtrade codes.

### 4.3 Repository interface

```python
class MarketDataRepository(Protocol):
    def daily_prices(self, code: str) -> pd.DataFrame: ...        # adjusted, current
    def hourly_prices(self, code: str) -> pd.Series: ...
    def carry(self, code: str) -> pd.DataFrame: ...
    def fx_rate(self, currency: str) -> pd.Series: ...            # 1.0 series for USD
    def catalogue(self) -> InstrumentCatalogue: ...
    def example_returns(self) -> pd.DataFrame: ...
    def available(self, kind: str) -> list[str]: ...
```

`ParquetRepository(root: Path = <repo>/data)` implements it. A future `DuckDBRepository` implements the
same protocol; the repository contract tests are parametrised over implementations so the same tests
will run against both.

## 5. Domain model

- `Instrument` (frozen dataclass): fields of §4.2.
- `VolEstimate` (frozen dataclass): `values: pd.Series`, `use_perc_returns: bool`, `annualised: bool`,
  `current_price: pd.Series`; methods `daily_price_terms()`, `annual_price_terms()`. Replaces the
  original `standardDeviation(pd.Series)` subclass, whose extra attributes are lost through pandas
  operations and copy-on-write (fragile under pandas 3).
- `RuleSpec` (pydantic): `rule: str` + parameters, e.g. `{rule: ewmac, fast_span: 16}`; validated against
  the registry's parameter schema.
- `ForecastRule` (registry entry): `name`, `func(inputs: RuleInputs, **params) -> pd.Series` (its
  scaled per-rule forecast), a `scalar` parameter where the rule has a forecast scalar (e.g. the EWMAC
  table), `needs` (subset of `carry`, `universe`; prices, vol and instrument are always provided).
  *Decided in M3 Task 1, 2026-11-22:* (1) a rule returns its per-rule forecast as the original applies it before
  combination (scaled, and capped at +-20 where the original caps at rule level), not a raw forecast with a
  central scalar step, because the originals put rule-specific steps between scaling and capping; (2) forecast
  scalars are rule parameters (`scalar: float | None = None`); (3) `needs` (subset of `carry`, `universe`)
  replaces `needs_carry`; (4) `RuleInputs` gains `code` and `universe`, a `Universe` of every instrument's
  inputs and asset class (config `asset_classes` override, else catalogue) with `peers(code)`; (5) the engine is
  staged and public: `prepare_inputs`, `build_universe`, `compute_forecasts`, `compute_positions`,
  `manage_positions` (whole-portfolio: `buffering` or `none` per instrument, or `dynamic_optimisation` for all instruments together on the common index, plus `round_positions`), `compute_returns`.
- `RuleInputs`: per-instrument bundle (prices, carry, vol, instrument, plus universe-level data for
  cross-sectional rules).
- `StrategyConfig` (§6), `BacktestResult` (dataclass): `positions`, `forecasts`, `instrument_returns`,
  `portfolio_returns`, `stats`, `config`.
- Event simulation: `OrderType` (enum: MARKET, LIMIT), `Order`, `ListOfOrders`, `Trade` — kept close to
  the original ch26 types because they teach well.

## 6. Configuration

YAML files validated by pydantic. Example (equivalent of original ch11):

```yaml
name: ch11_trend_and_carry
afts_chapter: 11
original: chapter11.py
capital: 2_000_000
risk_target: 0.20
idm: 1.5
instruments:
  SP500_micro: {weight: 0.5}
  GAS_US:      {weight: 0.5}  # costs/multipliers from the catalogue; override per instrument
rules:                       # equal forecast weights when `weight` omitted
  - {rule: carry, span: 5}
  - {rule: carry, span: 20}
  - {rule: carry, span: 60}
  - {rule: carry, span: 120}
  - {rule: ewmac, fast_span: 16}
  - {rule: ewmac, fast_span: 32}
  - {rule: ewmac, fast_span: 64}
fdm: auto                    # interpolated from table by rule count, or a number
position_management: {method: buffering, buffer_fraction: 0.1}
# other methods: {method: none}; {method: dynamic_optimisation, cost_multiplier: 50,
#   tracking_error_buffer: 0.01} (ch25; needs >= 2 instruments and the default vol: annualised,
#   percentage returns; positions live on the common index from 2000-01-01;
#   `costs_enabled: false` switches off the P&L costs, not the optimiser's penalty)
round_positions: false       # true: round every method's held positions to whole contracts (C3)
vol: {use_perc_returns: true, span: 32, long_run_weight: 0.3}
synthetic:                   # optional: relative-value instruments (ch28-30), see below
  US10_US5:
    components:              # base first; ratios in price points, never zero
      - {code: US10, ratio: -1}
      - {code: US5, ratio: 1.5}
    start: 2008-01-01        # optional: the adjusted price starts here
```

`synthetic` defines instruments that are weighted sums of other series, built by `afts3.backtest.engine.prepare_inputs`
with the pure functions of `afts3.backtest.synthetic` and used under `instruments` like any other code. The synthetic
takes the base (first) component's multiplier, currency and asset class; it has no catalogue costs, so
`cost_per_contract` must be set on its `instruments` entry unless `costs_enabled: false`. A component is a data
code (`US10`, or a series such as `VIX_C2`, which resolves to the catalogue's `VIX`) and cannot itself be
synthetic; a synthetic code must not be a catalogue code. A synthetic's price can be at or below zero, so a config that
uses one must set `vol.use_perc_returns: false` (BUG-032; the setting is global, so ordinary instruments in the same config also move to price-difference volatility) and cannot use `dynamic_optimisation`. `synthetic_carry` annualises the summed carry with the base's contract spacing, so it raises a `ValueError` when a leg's spacing (in years, from the contract dates) differs from the base's on a complete row (NOTE-028). A universe rule (asset-class or cross-sectional) needs an explicit `asset_classes` entry for the synthetic, so that it does not join its base's class.

Defaults equal the book's values; overrides make experiments in notebooks one-liners with
`cfg.with_updates(...)` (deep-merge then full re-validation; `model_copy(update=...)` skips validation and
must not be used). Values are validated: e.g. `risk_target` is a fraction in (0, 1], rule parameters are
type-checked and checked against allowed values (EWMAC spans with a published scalar), and `fdm: auto`
must be covered by the chosen `fdm_table`. Costs, multipliers and instrument metadata come from the catalogue
unless overridden.

## 7. pandas 3 migration rules

Applied everywhere and checked by tests/linting:

1. Positional access via `.iloc` (`s.iloc[-1]`), never `s[-1]` on a date index.
2. No chained assignment; write `s = s.where(...)` or `df.loc[mask, col] = ...` (copy-on-write).
3. Sparse series (FX, carry-derived values) are aligned to a target index with
   `afts3.timeseries.align_to_index(series, index)` (union, forward-fill, then select the target dates).
   Never an exact `reindex(index).ffill()`, which drops values stamped off the target dates (amended
   after the M0 review; see BUG-010).
4. Always name EWM parameters: `ewm(span=...)`, `ewm(com=...)`.
5. No subclassing `pd.Series`/`pd.DataFrame` for domain types.
6. String columns rely on the pandas 3 default string dtype; instrument codes are not used as numeric.
7. No `matplotlib.use(...)` at import time.

## 8. Bug log

`docs/bug-log.md`, format as in I§8. Workflow during build:

1. Before porting a chapter, run its golden-master harness on the original code (§11.2) and read the
   chapter's original source.
2. Any suspected defect gets an entry *before* it is fixed, with evidence for the intended behaviour.
3. A fix lands with a unit test that fails on the original behaviour and passes on the fix, plus an
   updated golden-master expectation that cites the bug ID.
4. Uncertain cases stay *open*, behaviour unchanged.

Initial entries to confirm (from intent and design study):

| Candidate | Evidence | Proposed resolution |
|---|---|---|
| `chapter12.py` passes `current_prices=` to a function without that parameter | signature in `chapter4.py:122` | fix (drop argument) |
| `ewm(span)` positional → `com` in `chapter10.py:166`, `chapter15.py:221` | the function and parameter are named `span` | fix to `ewm(span=span)` |
| `ewm(30)` in `chapter16.py:150` | comment states "EWMA span=30" | fix to `span=30` |
| `ewm(5)` in `chapter15.py:62` and `chapter26.py:471` | unnamed parameter; check the book's stated smoothing | confirm against book; fix or mark open |
| Seasonal adjustment in `chapter15.py` is forward-looking | comment in code | keep as teaching example; add `lookahead=False` variant |
| `chapter30.py` multipliers contain `edollar3` alongside `vix1`, `vix2` | instruments used are vix1–3 | confirmed by running: harmless typo, because only the base's multiplier is read; fixed (no effect on results): the port reads every multiplier from the catalogue (`VIX_C1..C3` resolve to `VIX`, 1000) |

Pandas-3 migrations are logged once as a group entry (`MIG-001`), not as bugs.

## 9. Traceability (I§2.4)

1. **`legacy/afts_original/`**: copy of the 36 original `.py` files from the tag `originals` (the originals are the annotated tag `originals`, created 2026-11-27 when v3.0 was merged into `main`; no CSVs; ignored by
   package, lint and format). Header `README.md` says it is read-only and not runnable from here.
2. **`docs/chapter-map.md`**: per original file, a table `original symbol | new location | change` where
   change ∈ {same, renamed, merged, generalised, split, replaced, replaced-by-config, dropped (reason)}; plus a
   reverse index per new module. The map is a Markdown file with a fixed table format so a test can
   parse it.
3. **`tests/traceability/test_chapter_map.py`**: parses all top-level `def`/`class` in
   `legacy/afts_original/*.py` (via `ast`), requires each to appear in the map, and imports every new
   location to ensure it exists. Also checks every original file has a recipe in `afts3.chapters`.
4. **Docstring reference line**: `AFTS: ch10 · original: chapter10.calculate_smoothed_carry`. A test
   checks every public function in `afts3.forecasts`, `risk`, `trading`, `portfolio`, `backtest` has one
   (or `AFTS: new` for code with no original counterpart).
5. **Recipes**: `examples/configs/chNN_<topic>.yaml` (or a Python runner in `afts3.chapters` for chapters
   that are not config-shaped, e.g. handcrafting, ch26). `afts3 chapter 10` runs it; `afts3 chapters`
   lists ids, titles and original files. Recipe ids: `1`–`30`, `4-handcrafting`,
   `4-selection`, `25-costs-buffering`, `tactic4`.
6. **Book**: each notebook opens with a "Where this comes from" box; `book/README.md` has the chapter →
   notebook index.

## 10. The AFTS3 Book

### 10.1 Format and tooling

- Notebooks stored as `.ipynb` only (amended 2026-12-24, owner decision: the paired jupytext `.py` files are gone).
  They are committed without outputs, so git diffs stay readable and you run them yourself.
  `test_notebooks_have_no_outputs` and `test_book_holds_no_python_files` enforce this; there is no
  git filter and `nbstripout` is not a dependency.
- Executed in CI and locally with `uv run pytest --nbmake book book/solutions` (via `nbmake`), using the packaged data.
- Shared helpers in `afts3.book.helpers` (plot styling, small display utilities) — no trading logic there;
  trading logic always comes from `afts3` or is written in the notebook as an exercise.
- Exercises: `TODO` cells followed by an `check_*()` assertion cell from `afts3.book.checks` so feedback is
  immediate. Reference solutions in `book/solutions/` (same numbering), also executed in CI.
- Each notebook: 30–60 minutes; English; maths derivations allowed with plain-English explanation of every
  symbol and step (I§2.2).

### 10.2 Notebook template

1. *Where this comes from* (AFTS chapter, original file, `afts3` modules, recipe id).
2. Why this matters (retail-trader framing). 3. Learning objectives and prerequisites.
4. Intuition first. 5. The maths, explained. 6. Build it yourself (exercises + checks).
7. The library way (`afts3`). 8. Experiment. 9. Pitfalls. 10. Recap, glossary terms, further reading.

### 10.3 Table of contents

| # | Notebook | Chapters / source |
|---|---|---|
| **Part 0 — Before you start** | | |
| 00.1 | How to use this book; environment; Jupyter and pandas refresher | — |
| 00.2 | Futures 101: contracts, multipliers, margin, expiry, rolling, back-adjustment | data |
| 00.3 | A tour of the AFTS3 data and the instrument catalogue | data |
| 00.4 | Honest expectations: risk, leverage, ruin, costs; not financial advice | — |
| **Part I — Measuring returns and risk** | | |
| 01.1 | Returns and performance statistics (Sharpe, skew, tails, drawdown) | ch1 |
| 01.2 | Buy and hold a single contract | ch1 |
| 01.3 | Risk targeting with a fixed volatility | ch2 |
| 01.4 | Estimating volatility that changes | ch3 |
| 01.5 | Position sizing, minimum capital and turnover | ch2–3 |
| **Part II — Building a portfolio** | | |
| 02.1 | Multiple instruments, FX and the IDM | ch4 |
| 02.2 | Correlations and covariance estimation | `correlation_estimate` |
| 02.3 | Handcrafting portfolio weights | `chapter4_handcrafting` |
| 02.4 | Choosing instruments with limited capital | `chapter4_static_instrument_selection` |
| **Part III — Trend following** | | |
| 03.1 | Trend filter: long only | ch5 |
| 03.2 | Trading costs and why they matter | ch5 |
| 03.3 | Long and short trend | ch6 |
| 03.4 | Forecasts: scaling and capping | ch7 |
| 03.5 | Buffering: trading less | ch8 |
| 03.6 | Multiple trend speeds and the FDM | ch9 |
| **Part IV — Carry and combining strategies** | | |
| 04.1 | Futures curves and carry | ch10 |
| 04.2 | Combining trend and carry | ch11 |
| 04.3 | Dynamically allocating between strategies | ch16 |
| **Part V — Improving forecasts** | | |
| 05.1 | Adjusted trend | ch12 |
| 05.2 | Volatility regimes | ch13 |
| 05.3 | Spot trend | ch14 |
| 05.4 | Seasonal carry — and look-ahead bias | ch15 |
| 05.5 | Normalised and asset-class trend | ch17–18 |
| 05.6 | Cross-sectional momentum | ch19 |
| 05.7 | Cross-sectional carry | ch20 |
| 05.8 | Breakout | ch21 |
| 05.9 | Value | ch22 |
| 05.10 | Acceleration | ch23 |
| 05.11 | Skew | ch24 |
| **Part VI — Trading with small capital** | | |
| 06.1 | Why integer contracts break small portfolios | ch25 |
| 06.2 | Dynamic optimisation | ch25 |
| 06.3 | Dynamic optimisation with costs and buffering | ch25 variants |
| 06.4 | Portfolio risk with covariances | tactic4 |
| **Part VII — Fast trading and execution** | | |
| 07.1 | Hourly data, orders and fills | ch26 |
| 07.2 | Fast mean reversion | ch26 |
| 07.3 | Safer mean reversion with overlays | ch27 |
| **Part VIII — Relative value** | | |
| 08.1 | Cross-instrument spreads | ch28 |
| 08.2 | Triplets | ch29 |
| 08.3 | Calendar spreads (VIX) | ch30 |
| **Part IX — From backtest to real trading** | | |
| 09.1 | Running AFTS3 as an application (configs, CLI, reports) | package |
| 09.2 | Overfitting, look-ahead and how to trust a backtest | whole book |
| 09.3 | Paper trading and operations; what Interactive Brokers and pysystemtrade add | future |

46 notebooks; plus `book/glossary.md` and `book/README.md` (index, chapter map).

## 11. Testing and verification

### 11.1 Test layers

| Layer | What | Marker |
|---|---|---|
| Unit | each function: hand-computed small cases, edge cases (NaNs, gaps, zero vol), invariants (e.g. position scales linearly with capital; capped forecasts within ±20; buffered position stays within band) | `unit` |
| Repository contract | schemas, index monotonic, dtypes, round-trip of converter | `unit` |
| Regression (golden master) | each recipe's positions, returns and stats vs. fixtures from the original code | `regression` |
| Traceability | chapter map completeness, docstring references, import-layer rules | `unit` |
| Notebooks | every notebook and solution executes (`uv run pytest --nbmake book book/solutions`) | none (a path-based run) |
| CLI smoke | `afts3 chapters`, `afts3 chapter 1`, `afts3 backtest examples/configs/ch11_*.yaml` | `integration` |

### 11.2 Golden masters

- `tools/make_golden.py` creates a temporary `git worktree` of the tag `originals` (the original code and CSVs, tagged 2026-11-27 when v3.0 was merged into `main`; no fallback to `main`) and runs, in a **legacy
  environment** (`uv run --python 3.12 --with "pandas>=2.2,<3" --with scipy --with matplotlib`), a small
  harness per original script that imports its functions, reproduces its `__main__` parameters, and saves
  key outputs (positions, forecasts, per-instrument and portfolio returns, stats) to
  `tests/fixtures/golden/<recipe>.parquet` plus a JSON of stats. `matplotlib.use` is stubbed before import.
- Scripts that fail as written (e.g. ch12) get the minimal harness-side workaround, recorded against their
  bug ID.
- Regression tests compare with `rtol=1e-9` and an absolute floor `atol=1e-9` for values near zero by
  default (looser, documented per test where pandas-version numerics differ). The fixtures come from
  macOS arm64; Linux x86-64 (CI) differs by a few 1e-12 on near-zero values. Where a bug fix changes results, the test asserts the *new* values against a
  re-generated fixture flagged `fixed=BUG-00X` and also asserts the original fixture differs only in the
  columns the bug explains.

### 11.3 Definition of done for v3.0

All success criteria in I§6, plus: CI workflow (`.github/workflows/ci.yml`: jobs `lint`, `test` (unit and regression)
and `book` (notebooks); `test_ci_runs_the_documented_commands` pins it to `AGENTS.md`) green — run locally with `uv run` until a GitHub remote exists.

## 12. Tooling

- `pyproject.toml`: `uv_build` backend; script entry `afts3 = "afts3.cli:main"`.
- Runtime deps: NFR-01. Dev group: pytest, pytest-cov, nbmake, jupyterlab, black,
  isort, ruff, mypy, pandas-stubs (the last two since 2026-12-20, owner decision 5 of
  `docs/plan/afts3-enhancement/plan-20261220.md`). mypy checks the packages listed in `pyproject.toml`; a
  package joins the list once it is clean, and none leaves it.
- pytest markers: `unit`, `regression`, `integration`. Notebooks are not a marker: the default run covers `tests`, and
  `uv run pytest --nbmake book book/solutions` executes the book.
- `AGENTS.md` in the repo (with `CLAUDE.md` importing it) records commands, conventions, layering rules,
  the bug-log and chapter-map workflow.

## 13. Areas of concern (owner review needed)

| # | Concern | Recommendation |
|---|---|---|
| C1 | **Data licence/provenance.** The CSVs came from the AFTS code site. The code is GPL-3.0 but the data's terms are not stated. Committing Parquet copies is fine for a private repo; publishing could be an issue. | Keep the repo private until confirmed; note in README. **Status: resolved by the owner, 2026-12-01: repository made public.** The upstream [AFTS-CODE](https://gitfront.io/r/user-4000052/iTvUZwEUN2Ta/AFTS-CODE/) publishes the CSVs with the code under one GPL-3.0 `LICENSE` and no separate data terms; the README records this provenance. |
| C2 | **Look-ahead in cost deflation.** Historical costs are scaled by `vol_t / vol_last` (uses the final value). This is the book's deliberate method (costs assumed proportional to vol), not a bug, but it is future information. | Keep as default, explain in notebook 03.2, offer a non-look-ahead option; log as *kept as-is* entry. |
| C3 | **Fractional vs. rounded positions.** Before buffering is introduced (ch2–7), P&L uses unrounded positions while costs use rounded trades; from ch8 the buffer rounds positions to whole contracts. Faithful to the original, but inconsistent for a small-capital learner. | Keep for regression parity; add `round_positions: bool` (default false) and discuss in 06.1. **Status: done (M4):** `round_positions` rounds every method's held positions after management; the default keeps the original's behaviour. |
| C4 | **pysystemtrade incompatibility.** It pins pandas 2.1.3. | Out of scope; only data/code alignment (§4.2) now. |
| C5 | **VIX series.** `vix1/2/3` are first/second/third contract series of one instrument, not separate instruments. | Model as instrument `VIX` with series `C1..C3` in file names (`vix_c1.parquet` …); confirm. **Status: confirmed by use:** recipes `30` and `30-spread` read `VIX_C1..C3`, which resolve to the catalogue's `VIX` (multiplier 1000). |
| C6 | **Golden masters depend on an older pandas.** Numerics can differ slightly between pandas 2.x and 3.x. | Tolerances per test, documented; fixtures generated once and committed. |
| C7 | **Book size.** 46 notebooks is large. | Write them alongside each build milestone (§14), not at the end. |
| C8 | **Slow Python loops** in dynamic optimisation and the hourly simulator. | Accept for v3.0 (correctness first); measure; vectorise later if needed. |
| C9 | **Renaming `underlying` → `current`** and original lowercase codes → canonical codes. | Accept; the chapter map and notebook 00.3 document the renames. |
| C10 | **Legacy copy duplicates the tag `originals`** (intent open question). | Keep `legacy/afts_original/` for side-by-side reading and the traceability test. |

## 14. Milestones (input to plan.md)

| M | Content | Book notebooks written in the same milestone |
|---|---|---|
| M0 | Project scaffold, tooling, `AGENTS.md`, data converter + Parquet data, repository, catalogue, legacy copy, golden-master tooling and fixtures for all recipes, empty bug log and chapter map, CI | 00.1–00.4 |
| M1 | analytics, risk, sizing, costs, pnl, buffering, EWMAC/carry, scaling/combination, engine, config, CLI; recipes ch1–11 | Parts I, III, IV (except 04.3) |
| M2 | correlation, handcrafting, selection; recipes 4-handcrafting, 4-selection | Part II |
| M3 | rules ch12–24, allocation (ch16); recipes ch12–24 | Part V, 04.3 |
| M4 | dynamic optimisation (ch25 + variant), tactic4 | Part VI |
| M5 | event simulator, mean reversion (ch26–27) | Part VII |
| M6 | synthetic instruments (ch28–30) | Part VIII |
| M7 | reporting polish, README, docs/architecture.md, chapter map completion | Part IX, glossary, index |

Each milestone ends with: tests green, chapter-map entries for its originals, bug-log entries, recipes
runnable, notebooks executing.
