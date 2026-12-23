# AFTS3 architecture

A one-page map of the code as it is. Requirements and rationale are in
`docs/spec/spec-afts3.md` (section 3); the contracts below are the ones the code and
tests enforce. Paths are relative to `src/afts3/`.

## Layers

Each package may import only the packages listed here (and itself). The authority is the
table in `tests/traceability/test_layers.py`, which scans every import.

```
constants     (nothing)
log           (nothing)
book          (nothing)
timeseries    constants
instruments   constants, timeseries
data          constants, instruments, timeseries
analytics     constants, timeseries
risk          constants, analytics, timeseries
forecasts     constants, instruments, analytics, risk, timeseries
portfolio     constants, instruments, analytics, risk, forecasts, timeseries
trading       constants, instruments, analytics, risk, forecasts, timeseries
config        constants, instruments, forecasts, trading, timeseries
reporting     constants, analytics, timeseries
backtest      every package above except reporting (config and log included)
chapters      every package above (backtest, config and reporting included)
integrations  every package above except reporting and chapters (config included)
cli           anything
```

Calculation modules receive data as arguments. Only `backtest.engine`, `chapters`, `cli`,
the notebooks and the `integrations` edge package (`export_csv`, `write_store` and
`PstParquetRepository` read or implement repositories) touch a repository. Nothing in the core imports `reporting`, `cli` or
`data.parquet`. `tests/traceability/test_layers.py` scans imports to enforce this.

`integrations` is an edge package: it may import the core and `data.parquet` (with
`chapters` and `cli`, it is one of the three users of `data.parquet`), and nothing but
`cli` imports it. `integrations/pysystemtrade` talks to the sibling pysystemtrade checkout
through files only; AFTS3 never imports pysystemtrade, which runs in its own pandas 2
environment. `PINNED_COMMIT` is the pysystemtrade commit it was tested against, and
`pst_root()` finds the checkout (`AFTS3_PST_ROOT`, else `pysystemtrade` next to this
repository). Tests that need the checkout carry `@pytest.mark.pysystemtrade` and are
skipped unless `AFTS3_PST_ROOT` is set.

## Package map

```
log.py            logging for the command line: configure, stage
constants.py      shared numbers (business days, forecast cap, ...)
instruments.py    Instrument, InstrumentCatalogue
timeseries.py     align_to_index, values_before, known_next_day
data/             schemas.py, convert.py (CSV to Parquet), repository.py (the Protocol),
                  parquet.py (ParquetRepository)
analytics/        stats.py, returns.py
risk/             volatility.py (VolEstimate), sizing.py, turnover.py
forecasts/        registry.py (register, RuleInputs, RuleEntry), scaling.py, combine.py,
                  rules/ (trend, carry, prices, cross_sectional, regime, breakout, value,
                  accel, skew; mean_reversion is plain functions, not a registered rule)
trading/          costs.py, buffering.py, optimisation.py (pure functions)
portfolio/        correlation.py, handcrafting.py, selection.py, allocation.py, risk.py
config/           models.py (StrategyConfig, load_config, with_updates)
backtest/         engine.py, pnl.py, synthetic.py, targets.py, event/ (hourly simulator)
chapters.py       RECIPES, recipe_ids, run_recipe, ChapterResult
reporting/        report.py (write_report), plots.py
book/             checks.py (check_close, check_true), helpers.py (plot style, tables): what
                  the notebooks share; nothing in the package imports it
integrations/     pysystemtrade/ (PINNED_COMMIT, pst_root; the bridge to the sibling checkout):
                  runner.py runs the sibling's Python and checks the pin; environment.py
                  compares its packages with the recorded ones; formats.py store
                  names and the daily-day rule; store.py write_store (Parquet store);
                  repository.py PstParquetRepository (reads a store); export.py export_csv
                  (pysystemtrade's CSV layout); pst_config.py pst_system_config (a
                  pysystemtrade config with a strategy config's values, for parity);
                  targets_file.py the targets file afts3.targets/1; reconcile.py
                  run_reconciliation (the report of afts3 pst reconcile); files.py
                  write_text_atomic (the one file writer)
cli.py            the afts3 command
```

## Daily pipeline

`backtest.engine.run_backtest(config, repo)` composes these stages and returns a
`BacktestResult` (positions, forecasts, returns per instrument, portfolio returns, stats):

```
prepare_inputs --> build_universe --> compute_forecasts --> compute_positions
      |                                                           |
 (the only repository read)                                       v
                                       manage_positions --> compute_returns
```

- `prepare_inputs` reads prices, carry, FX and the instrument for each configured code,
  and builds synthetic instruments.
- `build_universe` collects every instrument's rule inputs and asset classes for
  cross-sectional rules.
- `compute_forecasts` runs each configured rule, then combines with weights, FDM and cap.
- `compute_positions` turns the combined forecast into an unrounded position from
  volatility-targeted sizing.
- `manage_positions(config, inputs, positions)` applies `none`, `buffering` or
  `dynamic_optimisation`; `round_positions` rounds the result of any method.
- `compute_returns` gives P&L from price changes, lagged positions, FX and costs. With costs on and no finite deflated cost for an instrument (a NaN final vol, NOTE-030) it raises `ValueError` naming the instrument instead of returning NaN returns.

Positions live on each instrument's own working index (price dates, or price and carry
dates when carry is loaded); `dynamic_optimisation` positions live on the common index
of all instruments (`portfolio.correlation.common_index`).

## Contracts

**Rule registry** (`forecasts/registry.py`).
- A rule is `rule(inputs: RuleInputs, **params) -> pd.Series`, registered with
  `@register(name, needs=(), choices=None)`; `needs` is a subset of `RULE_NEEDS`
  (`carry`, `universe`). Prices, volatility and the instrument are always provided.
- It returns the forecast as the original applies it before combination: scaled, capped at
  +-20 only where the original caps. A forecast scalar is `scalar: float | None = None`.
- Universe rules get `inputs.code` and `inputs.universe` (`Universe.peers(code)`). Work that
  several instruments or rules share goes through `Universe.once(key, compute)`, which
  computes it once per run; start the key with a name for the kind of value.
- `RuleSpec` in `config/models.py` validates config parameters against the signature,
  type hints and `choices`.

**Optimisation** (`trading/optimisation.py`, `position_management.method =
dynamic_optimisation`). The module is pure; the engine passes series and a covariance
lookup (`trading` does not import `portfolio.correlation`). Every input is read
strictly before the date (`timeseries.values_before`); a missing pair correlation is 0; a
direct NaN pair in the pure functions raises `ValueError`.

**Event simulator** (`backtest/event`, chapters 26 and 27). `simulate_trades` walks hourly
bars and calls an order function with a `Bar`; prices and inputs are the last row strictly
before the bar. Daily inputs arrive through `known_next_day`, so they count as known from
the next midnight. A bar with a non-finite input posts no order; one fill per bar. Recipes
`26` and `27` are runners.

**Synthetic instruments** (`backtest/synthetic.py`, config section `synthetic`).
Components are listed base first with price-point ratios. A config using one must set
`vol.use_perc_returns: false`, give `cost_per_contract`, and, with universe rules, its own
`asset_classes` entry; legs need equal contract spacing or `synthetic_carry` raises.

Numbered decisions behind these (BUG-nnn, NOTE-nnn) are in `docs/bug-log.md`; more detail on each
contract is in `docs/rulings.md`, part 3.

## Data

All data is Parquet (zstd), read through the `MarketDataRepository` Protocol in
`data/repository.py`; `ParquetRepository` (`data/parquet.py`) implements it.

```
data/prices/daily/{code}.parquet     date, adjusted, current
data/prices/hourly/{code}.parquet    datetime, price
data/carry/{code}.parquet            date, price, carry, price_contract, carry_contract,
                                     and optional forward, forward_contract
data/fx/{ccy}usd.parquet             date, rate
data/instruments/catalogue.parquet   instrument catalogue
```

Methods: `daily_prices`, `hourly_prices`, `carry`, `fx_rate`, `catalogue`,
`example_returns`, `available`. The root is the `root` argument, else `AFTS3_DATA`, else
`data/` in the checkout. No CSV is tracked outside `tests/fixtures/csv/`;
`afts3 data convert` builds Parquet from the original CSVs.

## Tests

```
tests/unit/          unit tests by source module
tests/integration/   CLI smoke test
tests/regression/    every recipe against golden masters (pytest -m regression)
tests/traceability/  layering, chapter map, docstrings, repository hygiene, these docs
tests/parity/        AFTS3 against the parity fixtures: end to end, stage-isolated, chained
                     (pytest -m parity; tolerances.py cites docs/parity-log.md)
tests/fixtures/      golden/<id>/ (never edited by hand; tools/make_golden.py), csv/,
                     parity/<case>/<instrument>/ (pysystemtrade's stages, never edited by
                     hand; tools/make_pst_parity.py runs tools/pst/run_case.py in the sibling)
book/                notebooks executed with pytest --nbmake book book/solutions
```

Golden masters come from running the original scripts (`legacy/afts_original/`, tag
`originals`) under pandas 2 through `tools/golden/harnesses.py`; a variant id
`<id>@<BUG>` is the original with only that bug fixed.

## Where to add things

- **A rule:** a function with `@register` in a module under `forecasts/rules/`, imported in
  `forecasts/rules/__init__.py`; `AFTS:` docstring line; unit test. README has an example.
- **A config:** a YAML file in `examples/configs/` (fields of `StrategyConfig`); run it
  with `afts3 backtest`.
- **A recipe:** a `_CONFIGS` entry in `chapters.py` for a config, or a runner function
  registered in `RECIPES`; a regression test and golden master under
  `tests/regression/`; a row in `docs/chapter-map.md`; the README table lists it
  (`test_docs.py` checks).
- **A layer rule or import:** check `tests/traceability/test_layers.py` first.
