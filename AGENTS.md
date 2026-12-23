# AFTS3 agent guide

AFTS3 refactors Robert Carver's "Advanced Futures Trading Strategies" example code into an
installable package (`src/afts3`) plus a Jupyter book (`book/`). Docs: `docs/intent`,
`docs/spec/spec-afts3.md`, `docs/plan/afts3-v3.0/plan-afts3.md`; code layout and contracts on one page:
`docs/architecture.md`.

Current status, next steps and the working method: `docs/handover/HANDOVER.md` (read it first; it is the only
handover, keep it short and current). Plans: one folder per intent, `docs/plan/README.md`. Numbered decisions:
`docs/rulings.md`.

**Interactive Brokers (IB) is parked** until the owner's account is ready: leave its settings as the
placeholders they are, here and in `../pysystemtrade`. Set-up guide: `docs/runbooks/ib-setup.md`.

## Commands

```
uv sync                              # install runtime + dev dependencies
uv run pytest                        # unit, regression and integration tests
uv run pytest --nbmake book book/solutions  # execute the book notebooks and solutions
uv run ruff check src tests tools
uv run black --check src tests tools
uv run isort --check-only src tests tools
uv run mypy                          # types, for the packages listed under [tool.mypy] in pyproject.toml
uv run pytest -m regression -q       # golden-master regression only (all ported recipes, correlation,
                                     # 4-handcrafting, 4-selection; package `afts3.portfolio`)
AFTS3_PST_ROOT=../pysystemtrade uv run pytest -m pysystemtrade -q  # needs the sibling checkout
uv run pytest -m parity -q           # parity fixtures against pysystemtrade (no checkout needed)
uv run afts3 chapters                # list recipes; `afts3 chapter <id>` runs one
uv run afts3 backtest <config.yaml>  # run a strategy config, e.g. examples/configs/*.yaml
uv run python tools/make_golden.py <ids...>  # regenerate golden masters from the tag `originals`
AFTS3_PST_ROOT=../pysystemtrade uv run python tools/make_pst_parity.py <case...>  # regenerate parity fixtures (p1-ewmac, p2-ch11)
```

CI (`.github/workflows/ci.yml`) runs the lint, `uv run pytest -q` and book commands above;
`tests/traceability/test_repository_hygiene.py` keeps the file in step with this list.

Golden masters live in `tests/fixtures/golden/<id>/`; a variant id such as `10@BUG-004` is the
original with only that bug fixed (harnesses in `tools/golden/harnesses.py`). Never edit
fixtures by hand.

Python >=3.12, pandas >=3.1. Black, isort and ruff all use 88 columns. `legacy/` and `book/`
are excluded from linting. The original `chapterN.py` scripts live in
`legacy/afts_original/` (the full original CSVs are in the tag `originals`); do not edit them.

## Rules

- Layering: follow spec section 3.3 (`constants <- instruments <- data`, calculation modules
  take data as arguments, only `backtest.engine`, `chapters`, `cli`, notebooks and the `integrations` edge
  package (`export_csv`, `write_store`, `PstParquetRepository` read or implement repositories)
  touch a repository, nothing in the core imports `reporting`, `cli` or `data.parquet`). A unit test
  enforces this.
- Differences between AFTS3 and pysystemtrade go to `docs/parity-log.md` (`PST-NNN`), never
  to the bug log; map every `PST:` docstring line in `docs/pysystemtrade-map.md`.
- pandas 3: follow the rules in spec section 7 (`.iloc` positional access, no chained
  assignment, named EWM params, no `matplotlib.use` at import time, no subclassing of
  Series/DataFrame).
- Porting workflow: for every original file, follow the loop in `docs/plan/afts3-v3.0/plan-afts3.md`
  (golden master fixture, read original and log suspected bugs in the bug log, TDD new
  functions with an `AFTS:` docstring line, regression test, update the chapter map, write
  notebooks, commit). Deviations from original behaviour must cite a bug ID.
- Licence: the code is GPL-3.0. The first lines of every module derived from original code
  must carry this notice (NFR-07), exactly:
  `Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.`
- FX and other sparse series are aligned to a price index with
  `afts3.timeseries.align_to_index`, never an exact `reindex(...).ffill()`.
- Forecast rules: a function `rule(inputs: RuleInputs, **params) -> pd.Series` in
  `src/afts3/forecasts/rules/`, decorated with
  `@register("name", needs=("carry",), choices={"param": allowed_values})` (`needs` is a
  subset of `RULE_NEEDS`: `carry`, `universe`). It returns its scaled forecast, capped at
  +-20 where the original caps at rule level; a forecast scalar is a `scalar` parameter.
  Type-hinted parameters, an `AFTS:` docstring line; import it in
  `forecasts/rules/__init__.py`. `RuleSpec` validates config parameters against the
  signature, hints and choices. The engine is staged (`prepare_inputs`, `build_universe`,
  `compute_forecasts`, `compute_positions`, `manage_positions`, `compute_returns`).
  Position management is `none`, `buffering` (per instrument, working index) or
  `dynamic_optimisation` (whole portfolio, common index); `round_positions` rounds any.
- Configs: change a `StrategyConfig` with `config.with_updates(...)` (deep merge plus
  re-validation), never `model_copy(update=...)`, which skips validation.
- Event simulator (`backtest/event`, ch26-27): `simulate_trades` calls an order function per
  hourly bar; daily inputs reach it through `known_next_day` (known from the next midnight,
  BUG-028); a bar with a non-finite input posts no order. Recipes `26` and `27` (the overlays:
  `mr_orders_with_overlays`, `run_mean_reversion(overlays=True)`) are runners in
  `afts3.chapters`, not configs. `forecasts/rules/mean_reversion.py` is deliberately not a
  registered rule: its functions serve the event simulator, not the daily engine.
- Synthetic instruments (ch28-30): config section `synthetic` (components base first, price-point ratios);
  `prepare_inputs` builds them with `afts3.backtest.synthetic`. A config using one must set
  `vol.use_perc_returns: false` (BUG-032: its price can be at or below zero; it applies to every instrument of that config) and give
  `cost_per_contract` on the instrument entry (no catalogue costs). With a universe rule it also needs its own
  `asset_classes` entry (a synthetic does not join its base's class), and every leg needs the same contract
  spacing (`synthetic_carry` raises otherwise and when a leg's contract date is missing, NOTE-028).
- Edge package `afts3.integrations` (`pysystemtrade/`): may import the core, `config` and
  `data.parquet`; nothing but `cli` imports it. `src/afts3` never imports pysystemtrade, and
  the files exchanged between the environments are CSV, Parquet or JSON. `PINNED_COMMIT` is
  the pysystemtrade commit the bridge is tested against; the checkout may be at it or on a
  bridge branch descending from it (only `afts3_bridge/`, `AFTS3-PATCHES.md`, the root `.gitignore`
  added or modified and the root `CLAUDE.md` deleted differ; no other path, a nested `.gitignore` or a
  modified `CLAUDE.md` included; no modified
  tracked `.py`, `.yaml`, `.yml` or `.csv` file, staged or not, a deletion included).
- Sibling environment: `../pysystemtrade` runs in its own pandas 2 environment
  (`uv venv --python 3.12 && uv pip install -e ".[parquet,dev]"` there). It is read-only
  for AFTS3 work; tests that need it carry `@pytest.mark.pysystemtrade` and run with
  `AFTS3_PST_ROOT` set.
- Fork rule: changes to pysystemtrade itself go only on a topic branch of the fork, as
  additive files, committed by the owner; an agent never pushes, merges or opens a pull
  request there.
- Speed: `uv run python tools/bench.py <case...>` times the daily engine on synthetic data (no case lists
  them); record before and after figures in `docs/performance.md`. Never assert a benchmark timing in a test.
- Book: `book/` holds notebooks only (`.ipynb`, no `.py` copies), committed without outputs. The answer checks and the
  plot style they import are in `afts3.book`, which nothing else in the package imports.
- Work on `feature/enhancements-20261224`. `develop` and `main` receive work only by an owner-approved merge; the
  original code is the tag `originals`.
