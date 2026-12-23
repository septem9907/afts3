# AFTS3 M0 — Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a working `afts3` project skeleton on `develop`: tooling, legacy copy, golden-master tooling with fixtures for recipes 1–11, all data in Parquet with an instrument catalogue and repository, bug-log and chapter-map skeletons guarded by tests, and book infrastructure with Part 0 notebooks.

**Architecture:** `src/`-layout `uv` package; pure calculation modules come in M1. Data is Parquet under `data/`, read through `MarketDataRepository`. Golden masters are produced by running the *original* code from branch `main` in a separate pandas-2 environment and stored as Parquet fixtures.

**Tech Stack:** Python 3.12, uv (`uv_build`), pandas ≥ 3.1, pyarrow, numpy, scipy, matplotlib, PyYAML, pydantic ≥ 2; dev: pytest, pytest-cov, nbmake, jupyterlab, jupytext, black, isort, ruff.

**Spec:** [`docs/spec/spec-afts3.md`](../../spec/spec-afts3.md); roadmap [`plan-afts3.md`](plan-afts3.md).

## Global Constraints

- Work on branch `develop` in `/Users/septem9907/Documents/Projects/quantdev/afts3`; never commit to `main`.
- `requires-python = ">=3.12"`; runtime deps exactly: `pandas>=3.1`, `numpy`, `scipy`, `matplotlib`, `pyarrow`, `pyyaml`, `pydantic>=2` (NFR-01).
- black/isort/ruff at 88 chars; `legacy/` and `book/` `.py` pairs excluded from ruff/black/isort.
- No `matplotlib.use(...)` at import time anywhere in `src/` (NFR-08).
- Every module derived from original code starts with the GPL notice block (NFR-07):
  `Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.`
- Naming: `df_` prefix for DataFrames, `UPPER_CASE` constants, canonical instrument codes as in spec §4.2.
- Commit after every task with a conventional message ending in
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Commands are run from the repo root with `uv run …`.

## Review Focus

- **Running from another working directory** (e.g. a notebook in `book/`, or `uv run` from `tests/`): the repository must still find `data/` (default root relative to the package, `AFTS3_DATA` env override). Test in Task 5.
- **Unknown instrument or series code** (`repo.daily_prices("SP500")` when only `SP500_micro` exists): expect a `KeyError` that lists available codes, not a pyarrow "file not found". Test in Task 5.
- **Partial rows in source data** (NaN carry contracts, NaN prices in us5/vix, optional `FORWARD` column): conversion must keep NaNs as nulls with nullable `Int64` contracts, not drop rows or crash. Test in Task 4.
- **`make_golden.py` interrupted or legacy environment unavailable**: the temporary git worktree must be removed (`finally`) and the error must say which recipe failed. Test in Task 3.
- **Notebooks with stale outputs or missing pairs**: committed `.ipynb` must have no outputs and every `.ipynb` must have its jupytext `.py` twin. Test in Task 7.

---

### Task 1: Project scaffold and tooling

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `README.md` (replace empty original), `AGENTS.md`, `CLAUDE.md`, `src/afts3/__init__.py`, `src/afts3/constants.py`, `src/afts3/cli.py`, `tests/conftest.py`, `tests/unit/test_cli.py`, `tests/unit/test_constants.py`

**Interfaces:**
- Produces: `afts3.__version__ = "3.0.0.dev0"`; `afts3.constants` with `BUSINESS_DAYS_IN_YEAR = 256`, `ROOT_BDAYS_INYEAR = 16.0`, `WEEKS_PER_YEAR = 52.25`, `MONTHS_PER_YEAR = 12`, `SECONDS_PER_YEAR = 365.25 * 24 * 60 * 60`, `FORECAST_CAP = 20.0`, `AVG_ABS_FORECAST = 10.0`; `afts3.cli.main(argv: list[str] | None = None) -> int` built on `argparse` with sub-commands registered by later tasks via `add_subparsers`.

- [ ] **Step 1: Write failing tests**

```python
# tests/unit/test_cli.py
from afts3 import __version__
from afts3.cli import main

def test_version_flag(capsys):
    assert main(["--version"]) == 0
    assert __version__ in capsys.readouterr().out

# tests/unit/test_constants.py
from afts3 import constants as c

def test_root_days_matches_business_days():
    assert c.ROOT_BDAYS_INYEAR == c.BUSINESS_DAYS_IN_YEAR ** 0.5
```

- [ ] **Step 2: Run** `uv run pytest tests/unit -q` → FAIL (no project / module).
- [ ] **Step 3: Create `pyproject.toml`**: name `afts3`, `uv_build` backend, `[project.scripts] afts3 = "afts3.cli:main"`, deps from Global Constraints, `[dependency-groups] dev` list from Tech Stack; `[tool.pytest.ini_options]` with `testpaths = ["tests"]`, markers `unit`, `regression`, `integration`; `filterwarnings = ["error::FutureWarning:afts3", "error::DeprecationWarning:afts3"]`; ruff/black/isort sections with `extend-exclude = ["legacy", "book"]`. `.gitignore`: `.venv/`, `__pycache__/`, `.ipynb_checkpoints/`, `outputs/`, `.pytest_cache/`, `.coverage`.
- [ ] **Step 4: Implement** `constants.py`, `__init__.py`, `cli.py` (`main` returns exit code; `--version` prints `afts3 <version>`).
- [ ] **Step 5: Write `AGENTS.md`** (commands: `uv sync`, `uv run pytest`, `uv run pytest --nbmake book`, lint commands; layering rules spec §3.3; bug-log and chapter-map workflow roadmap steps 1–7; pandas-3 rules spec §7; GPL header rule) and `CLAUDE.md` containing `@AGENTS.md`. `README.md`: what AFTS3 is, quick start, links to docs and book, GPL + data-provenance note (spec §13 C1).
- [ ] **Step 6: Run** `uv sync && uv run pytest -q && uv run afts3 --version` → tests PASS, prints `afts3 3.0.0.dev0`.
- [ ] **Step 7: Commit** `chore: scaffold afts3 package and tooling`.

### Task 2: Legacy copy of the original code

**Files:**
- Move (git mv): all 36 original `*.py` and `run.ipynb` from repo root → `legacy/afts_original/`
- Create: `legacy/afts_original/README.md`, `tests/unit/test_legacy_copy.py`

**Interfaces:**
- Produces: `LEGACY_DIR = Path("legacy/afts_original")` constant in `tests/conftest.py` (fixture `legacy_dir`), used by traceability tests (Task 6).

- [ ] **Step 1: Write failing test**

```python
def test_legacy_copy_matches_main(legacy_dir):
    import subprocess
    names = subprocess.run(["git", "ls-tree", "--name-only", "main"], capture_output=True, text=True, check=True).stdout.split()
    originals = sorted(n for n in names if n.endswith(".py"))
    assert len(originals) == 36
    for name in originals:
        main_text = subprocess.run(["git", "show", f"main:{name}"], capture_output=True, text=True, check=True).stdout
        assert (legacy_dir / name).read_text() == main_text
```

- [ ] **Step 2: Run** → FAIL (files still at root).
- [ ] **Step 3:** `git mv *.py run.ipynb legacy/afts_original/`; write README ("read-only copy of branch `main`; not importable or runnable from here; regenerate golden masters with `tools/make_golden.py`").
- [ ] **Step 4: Run** `uv run pytest tests/unit/test_legacy_copy.py -q` and `uv run ruff check .` → PASS, ruff ignores `legacy/`.
- [ ] **Step 5: Commit** `chore: move original scripts to legacy/afts_original`.

### Task 3: Golden-master tooling and fixtures for recipes 1–11

**Files:**
- Create: `tools/golden/fixture_io.py`, `tools/golden/harnesses.py`, `tools/golden/run_harness.py`, `tools/make_golden.py`, `tests/golden.py`, `tests/unit/test_fixture_io.py`, `tests/unit/test_make_golden.py`, `tests/fixtures/golden/<recipe>/…` (generated)

**Interfaces:**
- Produces (pandas-only, must run under pandas 2 *and* 3):
  - `fixture_io.write_fixture(out_dir: Path, recipe: str, outputs: dict[str, pd.Series | pd.DataFrame], stats: dict[str, dict[str, float]], meta: dict) -> None` — each output to `<out_dir>/<recipe>/<name>.parquet` (Series stored as a one-column frame `value`, index stored as column `date`), `stats.json`, `meta.json` (`pandas_version`, `main_sha`, `generated`, `workarounds: list[str]`).
  - `fixture_io.read_fixture(root: Path, recipe: str) -> GoldenFixture` with `.series(name) -> pd.Series`, `.frame(name) -> pd.DataFrame`, `.stats: dict`, `.meta: dict`, `.names() -> list[str]`.
  - `harnesses.HARNESSES: dict[str, Callable[[], tuple[dict, dict]]]` keyed `"1"`…`"11"`, each returning `(outputs, stats)`.
  - `tests/golden.py`: `load_golden(recipe: str) -> GoldenFixture` (root `tests/fixtures/golden`).
- Output names per recipe (later regression tests rely on these):
  - `1`: `perc_return`; stats `monthly`.
  - `2`: `position`, `perc_return`; stats `daily`, `monthly`, and `extra` = `{instrument_risk, minimum_capital}`.
  - `3`: `vol`, `position`, `perc_return`; stats `daily`, `extra.minimum_capital`.
  - `4`–`11`: `vol__<code>`, `average_position__<code>`, `position__<code>` (pre-buffer), `buffered_position__<code>` (ch8–11), `forecast__<code>` (ch7, ch9–11, via the original forecast function with the recipe's parameters), `perc_return__<code>`, `perc_return_agg`; stats per code and `aggregate`. `<code>` = original lowercase code (`sp500`, `us10`, `gas`).

- [ ] **Step 1: Write failing tests**

```python
# tests/unit/test_fixture_io.py
def test_roundtrip(tmp_path):
    idx = pd.date_range("2020-01-01", periods=3, freq="B")
    s = pd.Series([1.0, float("nan"), 3.0], index=idx)
    df = pd.DataFrame({"a": [1.0, 2.0, 3.0]}, index=idx)
    write_fixture(tmp_path, "x", {"s": s, "df": df}, {"daily": {"sharpe_ratio": 0.5}}, {"workarounds": []})
    fx = read_fixture(tmp_path, "x")
    pd.testing.assert_series_equal(fx.series("s"), s, check_names=False, check_freq=False)
    pd.testing.assert_frame_equal(fx.frame("df"), df, check_freq=False)
    assert fx.stats["daily"]["sharpe_ratio"] == 0.5
    assert sorted(fx.names()) == ["df", "s"]

# tests/unit/test_make_golden.py
def test_worktree_removed_on_failure(tmp_path):
    seen = {}
    def failing_runner(worktree: Path, recipes: list[str], out_dir: Path) -> None:
        seen["worktree"] = worktree
        assert (worktree / "chapter1.py").exists()        # it really is a checkout of main
        raise RuntimeError("boom")
    with pytest.raises(GoldenError, match="recipe '1'"):
        make_golden.generate(["1"], out_dir=tmp_path, runner=failing_runner)
    assert not seen["worktree"].exists()
    listed = subprocess.run(["git", "worktree", "list"], capture_output=True, text=True).stdout
    assert str(seen["worktree"]) not in listed
```

- [ ] **Step 2: Run** `uv run pytest tests/unit/test_fixture_io.py tests/unit/test_make_golden.py -q` → FAIL.
- [ ] **Step 3: Implement `fixture_io.py`.**
- [ ] **Step 4: Implement `tools/make_golden.py`**: `generate(recipes: list[str], out_dir: Path, runner=run_in_legacy_env) -> None` creates `git worktree add --detach <tmp>/afts3-golden-<uuid> main`, calls `runner(worktree, recipes, out_dir)`, removes the worktree with `git worktree remove --force` in `finally`, wraps failures in `GoldenError(f"recipe '{r}' failed: …")`. `run_in_legacy_env` executes
  `uv run --no-project --python 3.12 --with "pandas>=2.2,<3" --with scipy --with matplotlib --with pyarrow python tools/golden/run_harness.py --source <worktree> --out <out_dir> <recipes…>`. CLI: `python tools/make_golden.py [recipes…] [--all]`.
- [ ] **Step 5: Implement `run_harness.py`**: sets `MPLBACKEND=Agg`, replaces `matplotlib.use` with a no-op *before* importing originals, `os.chdir(source)`, `sys.path.insert(0, source)`, runs `HARNESSES[r]()`, writes with `fixture_io`.
- [ ] **Step 6: Implement `harnesses.py` for recipes 1–11** by reproducing each original `__main__` (parameters copied from `legacy/afts_original/chapterN.py`). **Save every returns Series before calling `calculate_stats`, and pass `calculate_stats` a `.copy()`** (original `demeaned_remove_zeros` mutates its input — BUG-002). Record any workaround string in `meta["workarounds"]`.
- [ ] **Step 7: Run** `uv run python tools/make_golden.py 1 2 3 4 5 6 7 8 9 10 11` → creates 11 fixture folders; `uv run pytest -q` → PASS. Spot-check: `stats.json` for recipe 1 contains a finite `monthly.sharpe_ratio`.
- [ ] **Step 8: Commit** `test: add golden-master tooling and fixtures for recipes 1-11`.

### Task 4: Parquet schemas, converter and catalogue

**Files:**
- Create: `src/afts3/data/__init__.py`, `src/afts3/data/schemas.py`, `src/afts3/data/convert.py`, `tests/fixtures/csv/` (first 30 rows of `sp500.csv`, `sp500_carry.csv`, `us10_carry.csv`, `us5.csv`, `eur_fx.csv`, `sp500_hourly.csv`, `example_instrument_returns.csv`, and full `instrument_config.csv`), `tests/unit/test_schemas.py`, `tests/unit/test_convert.py`, `data/**` (generated)
- Modify: `src/afts3/cli.py` (add `data convert`)
- Delete (git rm): the 24 root-level CSV files, after verification

**Interfaces:**
- Produces:
  - `schemas.TableSchema(name: str, time_column: str | None, columns: dict[str, str], optional: frozenset[str] = frozenset())` (dtype strings: `"float64"`, `"Int64"`, `"string"`, `"datetime64[ns]"`).
  - Schemas `DAILY_PRICES` (`date`; `adjusted`, `current`), `HOURLY_PRICES` (`datetime`; `price`), `CARRY` (`date`; `price`, `carry`, `price_contract: Int64`, `carry_contract: Int64`, optional `forward`), `FX` (`date`; `rate`), `CATALOGUE` (no time column; columns spec §4.2), `EXAMPLE_RETURNS` (`date`; float columns, any names).
  - `schemas.validate(df: pd.DataFrame, schema: TableSchema) -> None` raising `SchemaError` on missing column, wrong dtype, null/duplicate/non-increasing time column.
  - `convert.SERIES_MAP: dict[str, str]` original stem → canonical series code: `sp500→SP500_micro`, `eurostx→EUROSTX`, `us2→US2`, `us5→US5`, `us10→US10`, `gas→GAS_US`, `vix1→VIX_C1`, `vix2→VIX_C2`, `vix3→VIX_C3`.
  - `convert.convert_all(source: Path, dest: Path) -> list[Path]`, `convert.build_catalogue(instrument_config_csv: Path) -> pd.DataFrame`.
  - File layout spec §4.1; file stem = `code.lower()` (`sp500_micro.parquet`, `vix_c1.parquet`, `eurusd.parquet`).
  - CLI: `afts3 data convert --source <dir> --dest <dir>`.
- Catalogue rows: the 16 codes of `instrument_config.csv` plus `SP500_micro`, `EUROSTX`, `US2`, `US5`, `GAS_US` (US10 and VIX merge with their config rows). Static values in `convert.py`:

| code | currency | asset_class | multiplier | tick_size | cost_per_contract | ib_symbol / exchange / multiplier |
|---|---|---|---|---|---|---|
| SP500_micro | USD | Equity | 5 | 0.25 | 0.875 | MES / CME / 5 |
| EUROSTX | EUR | Equity | 10 | — | 6.8 | ESTX50 / EUREX / 10 |
| US2 | USD | Bond | 2000 | 1/256 | 5.5 | ZT / CBOT / 2000 |
| US5 | USD | Bond | 1000 | — | — | ZF / CBOT / 1000 |
| US10 | USD | Bond | 1000 | 1/64 | 9.5 | ZN / CBOT / 1000 |
| GAS_US | USD | OilGas | 10000 | — | 15.3 | NG / NYMEX / 10000 |
| VIX | USD | Vol | 1000 | — | — | VIX / CFE / 1000 |

  Asset class for the other config codes: SOYBEAN, MILKWET, CORN → Ags; BTP, BUND, EDOLLAR → Bond; CAC, DAX, NASDAQ → Equity; NOK → FX; GOLD, SILVER, COPPER → Metals; ETHANOL → OilGas. Currency EUR for BTP, BUND, CAC, DAX; else USD. Config columns map to `multiplier`, `snapshot_price`, `snapshot_fx`, `snapshot_ann_std`, `rolls_per_year`, `sr_cost`. Unknown values are null.

- [ ] **Step 1: Write failing tests**

```python
def test_carry_keeps_partial_rows(tmp_path):
    convert_all(CSV_FIXTURES, tmp_path)
    df = pd.read_parquet(tmp_path / "carry" / "us10.parquet")
    validate(df, CARRY)
    assert str(df["price_contract"].dtype) == "Int64"
    assert "forward" in df.columns            # us10 has FORWARD
    assert len(df) == 30                      # no rows dropped
    assert df["carry"].isna().any()

def test_daily_renames_underlying_and_handles_column_order(tmp_path):
    convert_all(CSV_FIXTURES, tmp_path)
    df = pd.read_parquet(tmp_path / "prices" / "daily" / "us5.parquet")   # us5.csv has underlying first
    assert list(df.columns) == ["date", "adjusted", "current"]

def test_validate_rejects_unsorted_time():
    df = pd.DataFrame({"date": pd.to_datetime(["2020-01-02", "2020-01-01"]), "rate": [1.0, 1.1]})
    with pytest.raises(SchemaError, match="increasing"):
        validate(df, FX)

def test_catalogue_contains_series_and_config_codes():
    cat = build_catalogue(CSV_FIXTURES / "instrument_config.csv")
    validate(cat, CATALOGUE)
    assert cat["instrument_code"].is_unique and len(cat) == 21
    row = cat.set_index("instrument_code").loc["US10"]
    assert row["multiplier"] == 1000 and row["ib_symbol"] == "ZN" and row["sr_cost"] > 0
```

- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement `schemas.py`, `convert.py`** (parse times with `format="ISO8601"`; lowercase column names; `underlying→current`, `price→rate` for FX; contracts via `.astype("Int64")`), CLI sub-command.
- [ ] **Step 4: Run** unit tests → PASS.
- [ ] **Step 5: Convert the real data**: `uv run afts3 data convert --source . --dest data` then verify every value against its CSV with a one-off script in the scratchpad (not committed): for each file, `np.allclose(parquet, csv, equal_nan=True)` and equal row counts. Expected: all 24 match.
- [ ] **Step 6:** `git rm *.csv` at repo root; `uv run pytest -q` → PASS.
- [ ] **Step 7: Commit** `feat(data): convert CSV data to Parquet with schemas and instrument catalogue`.

### Task 5: Instruments and repository

**Files:**
- Create: `src/afts3/instruments.py`, `src/afts3/data/repository.py`, `src/afts3/data/parquet.py`, `tests/unit/test_instruments.py`, `tests/unit/test_repository.py`

**Interfaces:**
- Consumes: Task 4 layout and schemas.
- Produces:
  - `Instrument` frozen dataclass with every catalogue column (nullable numerics as `float | None`, strings as `str | None`).
  - `InstrumentCatalogue(df: pd.DataFrame)`: `get(code: str) -> Instrument` (series codes `VIX_C1` resolve to `VIX` by stripping a trailing `_C<digits>`), `codes() -> list[str]`, `by_asset_class(asset_class: str) -> list[str]`, `to_frame() -> pd.DataFrame`.
  - `MarketDataRepository` Protocol (spec §4.3): `daily_prices(code) -> pd.DataFrame` (index `date`, cols `adjusted`, `current`), `hourly_prices(code) -> pd.Series`, `carry(code) -> pd.DataFrame` (index `date`), `fx_rate(currency) -> pd.Series`, `catalogue() -> InstrumentCatalogue`, `example_returns() -> pd.DataFrame`, `available(kind: Literal["daily", "hourly", "carry", "fx"]) -> list[str]`.
  - `ParquetRepository(root: Path | None = None)`: root = `root` or env `AFTS3_DATA` or `<repo>/data` (resolved from `Path(__file__).resolve().parents[3]`). `fx_rate("USD")` returns `pd.Series([1.0], index=pd.DatetimeIndex(["1900-01-01"]))` so callers can always `reindex(...).ffill()`. Unknown codes raise `KeyError("Unknown daily series 'SP500'; available: [...]")`.

- [ ] **Step 1: Write failing tests**

```python
def test_daily_prices_shape():
    df = ParquetRepository().daily_prices("SP500_micro")
    assert list(df.columns) == ["adjusted", "current"] and df.index.is_monotonic_increasing
    assert df.index[0] == pd.Timestamp("1982-09-14")

def test_unknown_code_lists_available():
    with pytest.raises(KeyError, match="available: .*SP500_micro"):
        ParquetRepository().daily_prices("SP500")

def test_root_from_env_and_other_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert ParquetRepository().available("daily")          # default root independent of cwd
    monkeypatch.setenv("AFTS3_DATA", str(tmp_path))
    assert ParquetRepository().available("daily") == []

def test_usd_fx_is_constant_one():
    idx = pd.date_range("2000-01-03", periods=3, freq="B")
    assert align_to_index(ParquetRepository().fx_rate("USD"), idx).eq(1.0).all()   # amended after M0 review

def test_catalogue_resolves_series_codes():
    cat = ParquetRepository().catalogue()
    assert cat.get("VIX_C2").instrument_code == "VIX"
    assert cat.get("SP500_micro").multiplier == 5
    assert set(cat.by_asset_class("Bond")) >= {"US2", "US5", "US10", "BTP", "BUND", "EDOLLAR"}
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(data): add instrument catalogue and Parquet repository`.

### Task 6: Bug log, chapter map and traceability tests

**Files:**
- Create: `docs/bug-log.md`, `docs/chapter-map.md`, `tests/traceability/__init__.py`, `tests/traceability/chapter_map.py`, `tests/traceability/test_chapter_map.py`, `tests/traceability/test_layers.py`, `tests/traceability/test_docstrings.py`

**Interfaces:**
- Produces:
  - `docs/chapter-map.md` format: one `## <original file>` section per ported file containing a table with header `| original | new | change | notes |`; `change ∈ {same, renamed, merged, generalised, split, replaced-by-config, dropped}`; `new` is a dotted path or `—` (only for `dropped`, which requires notes). A final section `## Not yet ported` with one bullet per file (`- chapter12.py`). Initially all 36 files are under "Not yet ported".
  - `chapter_map.parse(path: Path) -> ChapterMap` with `.sections: dict[str, list[Row]]`, `.not_yet_ported: list[str]`; `Row(original, new, change, notes)`.
  - `docs/bug-log.md`: entry format of intent §8 (ID, location, symptom, intended behaviour, evidence, root cause, resolution, fix location, effect on results); statuses `candidate | confirmed | fixed | kept | open`.
  - Layer table in `test_layers.py` (spec §3.3). A module's layer is its first package under `afts3`
    (`afts3.forecasts.rules.trend` → `forecasts`; top-level modules by name). Allowed `afts3.*` imports:

| layer | may import |
|---|---|
| `constants` | — |
| `instruments` | constants |
| `data` | constants, instruments |
| `analytics` | constants |
| `risk` | constants, analytics |
| `forecasts` | constants, instruments, analytics, risk |
| `portfolio` | constants, instruments, analytics, risk, forecasts |
| `trading` | constants, analytics, risk, forecasts, instruments |
| `reporting` | constants, analytics |
| `backtest` | constants, instruments, data, analytics, risk, forecasts, portfolio, trading |
| `config` | constants, instruments, forecasts, trading, backtest |
| `chapters` | all of the above + config, reporting |
| `cli` | any |

    Imports within the same layer are always allowed.

- [ ] **Step 1: Write the tests**

```python
def test_every_original_file_listed_once(legacy_dir):
    cmap = parse(CHAPTER_MAP)
    listed = list(cmap.sections) + cmap.not_yet_ported
    assert sorted(listed) == sorted(p.name for p in legacy_dir.glob("*.py"))

def test_ported_sections_cover_all_symbols(legacy_dir):
    for fname, rows in parse(CHAPTER_MAP).sections.items():
        assert {r.original for r in rows} == top_level_symbols(legacy_dir / fname)

def test_new_locations_import():
    for rows in parse(CHAPTER_MAP).sections.values():
        for r in rows:
            if r.change == "dropped":
                assert r.new == "—" and r.notes
            else:
                resolve_dotted(r.new)          # importlib + getattr chain

@pytest.mark.xfail(strict=True, reason="all originals are ported in M7")
def test_all_files_ported():
    assert parse(CHAPTER_MAP).not_yet_ported == []

def test_import_layers():
    violations = [
        f"{mod} ({layer}) imports {target} ({target_layer})"
        for mod, layer, target, target_layer in afts3_imports(SRC)   # ast.Import/ImportFrom of afts3.*
        if target_layer != layer and target_layer not in ALLOWED[layer]
    ]
    assert violations == []

AFTS_LINE = re.compile(r"^\s*AFTS: (new|ch\d+.*)$", re.M)

def test_public_functions_have_afts_reference():
    missing = [
        f"{mod}.{fn.name}"
        for mod, fn in public_functions(SRC, packages=("analytics", "risk", "forecasts", "portfolio", "trading", "backtest"))
        if not AFTS_LINE.search(ast.get_docstring(fn) or "")
    ]
    assert missing == []
```

- [ ] **Step 2: Run** → FAIL (docs missing).
- [ ] **Step 3: Write `docs/chapter-map.md`** (intro explaining how to use it + "Not yet ported" list of 36 files) and `docs/bug-log.md` with initial entries, all status `candidate` except where noted: BUG-001 `chapter1.py` quant_ratio_lower uses upper; BUG-002 `chapter1.py` `demeaned_remove_zeros` mutates input; BUG-003 `chapter12.py` `current_prices=` kwarg; BUG-004 `ewm(span)` as `com` in `chapter10.py:166`, `chapter15.py:221`; BUG-005 `ewm(30)` in `chapter16.py:150`; BUG-006 `ewm(5)` in `chapter15.py:62`, `chapter26.py:471` (`open`); BUG-007 `chapter15.py` forward-looking seasonal adjustment (proposed `kept`, teaching example); BUG-008 `chapter30.py` `edollar3` key; NOTE-001 cost deflation by final vol (proposed `kept`, spec §13 C2); MIG-001 pandas-3 migrations (group). Implement `chapter_map.py` helpers.
- [ ] **Step 4: Run** `uv run pytest tests/traceability -q` → PASS with 1 xfailed.
- [ ] **Step 5: Commit** `docs: add bug log, chapter map and traceability tests`.

### Task 7: Book infrastructure

**Files:**
- Create: `book/README.md`, `book/jupytext.toml`, `book/_helpers.py`, `book/_checks.py`, `book/_template.py` (+ paired `_template.ipynb`), `book/solutions/README.md`, `tests/unit/test_book_hygiene.py`

**Interfaces:**
- Produces:
  - Notebook naming: flat in `book/`, `PP_N_slug.ipynb` + `PP_N_slug.py` (jupytext `py:percent`), e.g. `01_4_variable_volatility`. Solutions: `book/solutions/PP_N_slug_solution.ipynb` (+ `.py`), first code cell `import sys; sys.path.insert(0, "..")`.
  - `_helpers.setup_plotting() -> None`, `_helpers.show_stats(stats: dict[str, float] | dict[str, dict]) -> pd.DataFrame` (formatted table).
  - `_checks.check_close(actual, expected, name: str, rtol: float = 1e-6) -> None` (prints `✅ <name> correct`; when `actual is None` prints `⏳ <name> not attempted yet` and returns, so unsolved notebooks still run; otherwise raises `AssertionError` with a hint showing both values), `_checks.check_true(condition: bool | None, name: str, hint: str) -> None` (same `None` rule). Exercise cells assign `None` to the answer variable.
  - Template cells (markdown headings) exactly per spec §10.2, with the "Where this comes from" box as a markdown table (AFTS chapter, original file, `afts3` modules, recipe id).
  - Notebook run command: `uv run pytest --nbmake book book/solutions` (documented in `AGENTS.md` and `book/README.md`).

- [ ] **Step 1: Write failing tests**

```python
def test_notebooks_have_no_outputs():
    for nb in BOOK.rglob("*.ipynb"):
        cells = json.loads(nb.read_text())["cells"]
        assert all(not c.get("outputs") for c in cells if c["cell_type"] == "code"), nb

def test_every_notebook_has_py_pair():
    for nb in BOOK.rglob("*.ipynb"):
        if ".ipynb_checkpoints" not in nb.parts:
            assert nb.with_suffix(".py").exists(), nb

def test_check_close_messages(capsys):
    check_close(1.0, 1.0, "x"); assert "✅ x" in capsys.readouterr().out
    with pytest.raises(AssertionError, match="expected 2.0"):
        check_close(1.0, 2.0, "x")
    check_close(None, 2.0, "y"); assert "⏳ y not attempted yet" in capsys.readouterr().out
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** files; create the template with `uv run jupytext --to ipynb book/_template.py`. **Step 4: Run** tests and `uv run pytest --nbmake book/_template.ipynb` → PASS.
- [ ] **Step 5: Commit** `docs(book): add notebook infrastructure and template`.

### Task 8: Part 0 notebooks

**Files:**
- Create: `book/00_1_how_to_use_this_book.{py,ipynb}`, `book/00_2_futures_101.{py,ipynb}`, `book/00_3_data_tour.{py,ipynb}`, `book/00_4_honest_expectations.{py,ipynb}`, matching solutions for 00.2 and 00.3; Modify: `book/README.md` (index rows for Part 0)

**Interfaces:**
- Consumes: `ParquetRepository`, `InstrumentCatalogue` (Task 5); `_helpers`, `_checks` (Task 7).

Content requirements (from spec §10): plain English for an inexperienced retail trader; template sections; 30–60 minutes each.
- 00.1: what the book is, how notebooks/exercises/checks/solutions work, running Jupyter with `uv run jupyter lab`, a short pandas refresher (Series, index alignment, `shift`, `diff`, `ewm`) with two checked exercises.
- 00.2: futures contract, multiplier (notional = price × multiplier), margin vs. notional exposure, expiry and rolling, back-adjusted vs. current price — exercises: compute notional value of one `SP500_micro` contract on the last date; compute the P&L of holding one contract for a month using `adjusted` (and explain why `current` would be wrong across a roll).
- 00.3: tour of `data/` and the catalogue (codes, renames from original names, VIX contract series, FX), plotting prices; exercise: find the first date with carry data for `GAS_US`; which catalogue instruments are in EUR.
- 00.4: leverage, volatility of a leveraged account, risk of ruin intuition, costs, overfitting preview, "this is not financial advice; paper trade first".

- [ ] **Step 1:** Write each notebook as a jupytext `.py`; generate `.ipynb` with `uv run jupytext --to ipynb`.
- [ ] **Step 2: Run** `uv run pytest --nbmake book/00_*.ipynb book/solutions/00_*.ipynb` → PASS (unsolved notebooks print `⏳ … not attempted yet`; solutions print only `✅`).
- [ ] **Step 3: Run** `uv run pytest -q` → PASS (hygiene tests).
- [ ] **Step 4: Commit** `docs(book): add Part 0 notebooks`.

---

## Self-review notes

- Spec coverage for M0: §3.2 layout (Tasks 1, 2, 4–7), §4 data (4, 5), §8 bug log (6), §9 traceability items 1–3 and 6 skeleton (2, 6, 7), §10.1 tooling (7), §11.2 golden masters (3), §12 tooling (1). Item 4 (docstring test) is in place and becomes meaningful in M1; item 5 (recipes) is M1.
- Deviation: spec §10.1/§11.1 say notebooks run via `pytest -m notebook`; nbmake items are not marker-selectable, so the command is `uv run pytest --nbmake book book/solutions`, and `testpaths = ["tests"]` keeps them out of the default run.
