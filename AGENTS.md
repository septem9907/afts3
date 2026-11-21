# AFTS3 agent guide

AFTS3 refactors Robert Carver's "Advanced Futures Trading Strategies" example code into an
installable package (`src/afts3`) plus a Jupyter book (`book/`). Docs: `docs/intent`,
`docs/spec/spec-afts3.md`, `docs/plan/plan-afts3.md`.

## Commands

```
uv sync                              # install runtime + dev dependencies
uv run pytest                        # unit, regression and integration tests
uv run pytest --nbmake book book/solutions  # execute the book notebooks and solutions
uv run ruff check src tests tools
uv run black --check src tests tools
uv run isort --check-only src tests tools
```

Python >=3.12, pandas >=3.1. Black, isort and ruff all use 88 columns. `legacy/` and `book/`
are excluded from linting. The original `chapterN.py` scripts live in
`legacy/afts_original/` (the full original CSVs are on branch `main`); do not edit them.

## Rules

- Layering: follow spec section 3.3 (`constants <- instruments <- data`, calculation modules
  take data as arguments, only `backtest.engine`, `chapters`, `cli` and notebooks touch a
  repository, nothing in the core imports `reporting`, `cli` or `data.parquet`). A unit test
  enforces this.
- pandas 3: follow the rules in spec section 7 (`.iloc` positional access, no chained
  assignment, named EWM params, no `matplotlib.use` at import time, no subclassing of
  Series/DataFrame).
- Porting workflow: for every original file, follow the loop in `docs/plan/plan-afts3.md`
  (golden master fixture, read original and log suspected bugs in the bug log, TDD new
  functions with an `AFTS:` docstring line, regression test, update the chapter map, write
  notebooks, commit on `develop`). Deviations from original behaviour must cite a bug ID.
- Licence: the code is GPL-3.0. The first lines of every module derived from original code
  must carry this notice (NFR-07), exactly:
  `Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.`
- FX and other sparse series are aligned to a price index with
  `afts3.timeseries.align_to_index`, never an exact `reindex(...).ffill()`.
- Work on `develop`; never commit to `main`.
