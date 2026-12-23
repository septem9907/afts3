# AFTS3 M2 — Portfolio Construction Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** port the original portfolio-construction code — `correlation_estimate.py`, `chapter4_handcrafting.py`, `chapter4_static_instrument_selection.py` — into `afts3.portfolio`, add recipes and golden-master regression tests for them, map them in the chapter map and bug log, and write book Part II (02.1–02.4).

**Architecture:** pure functions over labelled pandas objects in `afts3.portfolio.{correlation,handcrafting,selection}` (correlation/covariance matrices are plain `pd.DataFrame`s with instrument labels on both axes — no matrix classes); recipes `correlation`, `4-handcrafting`, `4-selection` as Python runners in `afts3.chapters`; golden fixtures from the originals run in the legacy pandas-2 environment, as in M0/M1.

**Tech Stack:** as M1 (pandas ≥ 3.1, numpy, scipy — `scipy.cluster.hierarchy`, `scipy.spatial.distance` — pydantic, pyarrow).

**Spec:** [`docs/spec/spec-afts3.md`](../../spec/spec-afts3.md) (FR-10, §3.2, §8, §9, §10.3 Part II); roadmap [`plan-afts3.md`](plan-afts3.md); M1 plan [`plan-m1-core.md`](plan-m1-core.md) for conventions.

Date: 2026-11-23. Status: **executed — M2 complete (2026-11-22)**; see the git log `82e77d0..` and `docs/handover/HANDOVER.md`.

## Global Constraints

- Branch `develop`; never commit to `main`. Commit trailer exactly `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Runtime deps unchanged (pandas ≥ 3.1, numpy, scipy, matplotlib, pyarrow, pyyaml, pydantic ≥ 2). black/isort/ruff 88 cols on `src tests tools`.
- Every module derived from original code starts with exactly: `Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.`
- Every public function and public method in `afts3.portfolio` has type hints and a docstring line `AFTS: chN · original: <file>.<function>` (the docstring test also covers `portfolio`); use `ch4` for the two chapter-4 files and `AFTS: ch25 · original: correlation_estimate.<fn>` for the correlation module (first used by chapter 25).
- Layering: `portfolio` may import `constants`, `instruments`, `analytics`, `risk`, `forecasts`, `timeseries` only. `chapters` may import `portfolio`. Nothing in `portfolio` reads data — callers pass prices, returns, catalogue rows.
- pandas-3 rules (spec §7): `.iloc`, named `ewm` args, no chained assignment, `align_to_index` for sparse alignment, no Series subclasses.
- **Deterministic ordering** (BUG-013): wherever the original iterates a `set` of names, the port uses the input order (catalogue/column order) and breaks ties by first position.
- Exact values from the originals (copy verbatim):
  - Correlation: `DATA_START = 2000-01-01`; weekly grid `pd.concat(prices).resample("7D").last()` then `[DATA_START:]`; EWM correlations `span=25, min_periods=3, ignore_na=True`, pairwise; correlation at a date uses only correlation rows with date **strictly before** it; shrink towards off-diagonal `0.0` with shrinkage `0.5`; covariance = `diag(σ) · ρ · diag(σ)` with σ the annualised % vol row strictly before the date; assets without data get NaN rows/columns; "most recent covariance before date" falls back to the first matrix when none precedes.
  - Handcrafting: distance = `scipy.spatial.distance.pdist(corr_values)` (Euclidean between correlation rows); `scipy.cluster.hierarchy.linkage(d, method="complete")`; cutoff `L[N-2][2] - 0.000001`; `fcluster(L, cutoff, "distance")`; more than 2 clusters (or a clustering error) → arbitrary split `[(i % 2) + 1 for i in range(N)]`; ≤ 2 assets → equal weights; otherwise equal risk to each of the two clusters, recursively.
  - Selection: `capital = 50_000_000`, `risk_target = 0.2`, `approx_number_of_instruments = 5`, `approx_IDM = 2.5`, `position_turnover = 5`, `pre_cost_SR = 0.4`, stop when `SR <= 0.9 × max SR achieved` (the original appends the candidate that breaks the rule before stopping — reproduce exactly); risk-adjusted cost = `sr_cost × (rolls_per_year + position_turnover)`; minimum capital uses 4 contracts with the catalogue snapshot `multiplier`, `snapshot_price`, `snapshot_fx`, `snapshot_ann_std`; minimum-capital failure SR sentinel `-999999999999.0`; IDM = `1 / sqrt(wᵀ ρ w)` (1.0 for a single instrument).
- Bugs fixed in this milestone (log them in `docs/bug-log.md` with the owning task):
  - **BUG-012** — `chapter4_static_instrument_selection.calculate_expected_std_for_portfolio` returns `wᵀρw` (variance; its helper is even commented "returns the variance (NOT standard deviation)"), so portfolio SR = mean / variance. Fixed: SR = mean / sqrt(wᵀρw).
  - **BUG-013** — `list(set(...))` ordering in `get_remaining_instruments`, `portfolioWeights.from_list_of_subportfolios` and `calculate_covariance_given_correlation_and_stdev` makes candidate order / matrix column order depend on Python's string hash seed; ties then pick different instruments run to run. Fixed: deterministic input order.
  - **MIG-001 (append)** — `ExponentialMovingWindow.corr(..., ignore_na=True)` is rejected by pandas 3 (`ignore_na` belongs to `.ewm(...)`, where the original also passes it).

## Review Focus

- **Instruments with no catalogue snapshot** (the five series-only rows `SP500_micro`, `EUROSTX`, `US2`, `US5`, `GAS_US` lack `sr_cost`/snapshots): selection must restrict itself to instruments that have every field it needs and say which were excluded — test in Task 4 `test_selection_universe_excludes_incomplete_rows`.
- **Correlation matrices with NaN** (an instrument with too little history at early dates): covariance at a date must give NaN rows/columns for that instrument and finite values for the rest, never raise — test in Task 2 `test_covariance_nan_for_asset_without_data`.
- **Degenerate inputs to handcrafting** (1 asset; 2 assets; perfectly correlated assets; an all-NaN row): weights always sum to 1 and are finite — test in Task 3 `test_handcraft_degenerate_inputs`.
- **Non-return chapter outputs in reports** (`afts3 chapter 4-handcrafting` has weights, not returns): the report must still be written (tables, no plots) instead of crashing — test in Task 5 `test_report_without_returns`.
- **Selection ties** (several candidates scoring the same SR, e.g. all failing minimum capital): first in catalogue order wins, documented — test in Task 4 `test_ties_pick_first_in_catalogue_order`.

---

### Task 1: Golden harnesses for correlation, handcrafting and selection

**Files:**
- Modify: `tools/golden/harnesses.py`, `tools/make_golden.py` (and `tools/golden/run_harness.py` if needed)
- Create (generated): `tests/fixtures/golden/correlation/`, `tests/fixtures/golden/4-handcrafting/`, `tests/fixtures/golden/4-selection/`, `tests/fixtures/golden/4-selection@BUG-012/`
- Test: `tests/unit/test_make_golden.py` (extend)

**Interfaces:**
- Produces fixtures (names are the contract for Task 5):
  - `correlation` (original `correlation_estimate.calculate_covariance_matrices` on the chapter-25 universe `sp500, eurostx, us10, us2`, with `std_dev_dict` from `chapter4.calculate_variable_standard_deviation_for_risk_targeting_from_dict` and prices from `chapter10.get_data_dict_with_carry(["sp500","eurostx","us10","us2"])`): outputs `weekly_returns` (DataFrame, columns = original codes) and `covariance_flat` (DataFrame indexed by fit date; one column per unordered pair `"<a>__<b>"` with `a <= b` alphabetically, including the diagonal; values from `covarianceList.cov_list[i]` looked up by label so the original's set-ordered columns don't matter); stats `extra: {n_fit_dates}`.
  - `4-handcrafting` (original `__main__`): outputs `weights` (Series indexed by instrument, sorted by name) and `splits` (DataFrame indexed `0..k-1` with string columns `first`, `second` = `"|".join(cluster)` in the order the original prints them; capture by temporarily setting `chapter4_handcrafting.PRINT_TRACE = True` and parsing, or by monkeypatching `cluster_correlation_matrix` to record its return value — record, don't parse, if possible).
  - `4-selection` (original `__main__` loop, recorded instead of printed): outputs `steps` (DataFrame indexed `0..n-1`, columns `selected` = `"|".join(list)` and `sr` = float) including the final appended step; stats `extra: {n_steps}`.
  - `4-selection@BUG-012`: same, with `calculate_expected_std_for_portfolio` monkeypatched to return `sqrt(variance)`; `meta.workarounds = ["BUG-012 fix applied"]`.
- Determinism: `make_golden` runs the legacy subprocess with `PYTHONHASHSEED=0`; record `"PYTHONHASHSEED=0 (BUG-013)"` in `meta.workarounds` for `4-selection*` and `4-handcrafting`. If the original fails under pandas 2 (e.g. the `ewm(...).corr(ignore_na=True)` call), apply the minimal harness-side workaround and record it.

- [ ] **Step 1: Write failing test** `test_legacy_env_sets_hash_seed` — `run_in_legacy_env` (or its command builder) passes `PYTHONHASHSEED=0` in the subprocess environment (inspect the env dict it builds; don't run uv).
- [ ] **Step 2: Run** `uv run pytest tests/unit/test_make_golden.py -q` → FAIL.
- [ ] **Step 3: Implement** the env change and the three harnesses (+ variant), reproducing each original `__main__` exactly (read `legacy/afts_original/chapter4_handcrafting.py`, `chapter4_static_instrument_selection.py`, `correlation_estimate.py`, `chapter25.py` for the universe set-up).
- [ ] **Step 4: Generate** `uv run python tools/make_golden.py correlation 4-handcrafting 4-selection 4-selection@BUG-012` → four folders; spot-check: handcrafting weights sum to 1.0 and match the weights printed in the original's trailing docstring (e.g. `US10 0.125`, `CAC 0.015625`); selection `steps` start with one instrument and SRs are finite or the sentinel.
- [ ] **Step 5: Run** `uv run pytest -q` → PASS (existing fixtures unchanged: `git diff --stat -- tests/fixtures/golden/[0-9]*` empty).
- [ ] **Step 6: Commit** `test: add golden masters for correlation, handcrafting and static selection`.

### Task 2: Correlation and covariance estimation

**Files:**
- Create: `src/afts3/portfolio/__init__.py`, `src/afts3/portfolio/correlation.py`, `tests/unit/test_correlation.py`

**Interfaces:**
- Consumes: `afts3.risk.volatility.VolEstimate`; `afts3.timeseries.align_to_index`.
- Produces:
  - `DATA_START: pd.Timestamp = pd.Timestamp("2000-01-01")`
  - `weekly_index(prices: dict[str, pd.Series], start: pd.Timestamp = DATA_START) -> pd.DatetimeIndex`
  - `weekly_percentage_returns(adjusted: dict[str, pd.Series], current: dict[str, pd.Series], start: pd.Timestamp = DATA_START) -> pd.DataFrame` (per instrument: align adjusted/current to the weekly index, `diff / current.shift(1)`; columns in input order)
  - `exponential_correlations(weekly_returns: pd.DataFrame, span: int = 25, min_periods: int = 3) -> pd.DataFrame` (pairwise, MultiIndex `(date, asset)`)
  - `correlation_at_date(exp_corr: pd.DataFrame, date: pd.Timestamp, columns: list[str]) -> pd.DataFrame` (rows strictly before `date`; all-NaN matrix if none)
  - `shrink_correlation(corr: pd.DataFrame, offdiag: float = 0.0, shrinkage: float = 0.5) -> pd.DataFrame` (`shrinkage × prior + (1 − shrinkage) × corr`; shrinkage 1 → prior, 0 → corr)
  - `covariance_from_correlation(corr: pd.DataFrame, stdev: pd.Series) -> pd.DataFrame` (assets missing in either input → NaN row/col; label order = `corr.columns`)
  - `@dataclass(frozen=True, eq=False) class CovarianceList: matrices: list[pd.DataFrame]; fit_dates: pd.DatetimeIndex` with `most_recent_before(date) -> pd.DataFrame` (first matrix if none precedes)
  - `covariance_matrices(adjusted: dict[str, pd.Series], current: dict[str, pd.Series], vols: dict[str, VolEstimate]) -> CovarianceList` (σ = `vol.values` row strictly before each fit date; shrink 0.5 to 0 as the original)
  - `diversification_multiplier(weights: pd.Series, corr: pd.DataFrame) -> float` (`1/sqrt(wᵀρw)` on `weights.index`; 1.0 for one asset) — `AFTS: ch4 · original: chapter4_static_instrument_selection.calculate_idm`

- [ ] **Step 1: Write failing tests**

```python
def test_diversification_multiplier_hand_values():
    w = pd.Series([0.5, 0.5], index=["A", "B"])
    eye = pd.DataFrame([[1.0, 0.0], [0.0, 1.0]], index=["A", "B"], columns=["A", "B"])
    half = pd.DataFrame([[1.0, 0.5], [0.5, 1.0]], index=["A", "B"], columns=["A", "B"])
    assert diversification_multiplier(w, eye) == pytest.approx(2 ** 0.5)
    assert diversification_multiplier(w, half) == pytest.approx(1 / 0.75 ** 0.5)
    assert diversification_multiplier(pd.Series([1.0], index=["A"]), eye.loc[["A"], ["A"]]) == 1.0

def test_shrink_correlation():
    c = pd.DataFrame([[1.0, 0.6], [0.6, 1.0]], index=list("AB"), columns=list("AB"))
    s = shrink_correlation(c, offdiag=0.0, shrinkage=0.5)
    assert s.loc["A", "B"] == pytest.approx(0.3) and s.loc["A", "A"] == 1.0

def test_covariance_from_correlation_hand_values():
    c = pd.DataFrame([[1.0, 0.5], [0.5, 1.0]], index=list("AB"), columns=list("AB"))
    cov = covariance_from_correlation(c, pd.Series({"A": 0.1, "B": 0.2}))
    assert cov.loc["A", "A"] == pytest.approx(0.01) and cov.loc["A", "B"] == pytest.approx(0.01)
    assert cov.loc["B", "B"] == pytest.approx(0.04)

def test_covariance_nan_for_asset_without_data():
    c = pd.DataFrame(np.eye(3), index=list("ABC"), columns=list("ABC"))
    cov = covariance_from_correlation(c, pd.Series({"A": 0.1, "B": np.nan, "C": 0.2}))
    assert cov.loc["B"].isna().all() and cov["B"].isna().all()
    assert np.isfinite(cov.loc[["A", "C"], ["A", "C"]].to_numpy()).all()

def test_correlation_at_date_uses_strictly_earlier_rows(): ...
def test_most_recent_before_falls_back_to_first(): ...
def test_weekly_returns_columns_in_input_order(): ...
```

Fill the three `...` tests: (a) build weekly returns for two random-walk series (seed 5, 300 weeks), compute `exponential_correlations`, pick a fit date `d`; `correlation_at_date(exp, d, cols)` equals the block for the last date `< d` and differs from the block at `d`; (b) `CovarianceList([m0, m1], DatetimeIndex([t0, t1])).most_recent_before(t0 - 1 day) is m0` and `most_recent_before(t1 + 1 day) is m1`; (c) dict with keys `["Z", "A"]` → columns `["Z", "A"]`.

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(portfolio): add correlation and covariance estimation`.

### Task 3: Handcrafted portfolio weights

**Files:**
- Create: `src/afts3/portfolio/handcrafting.py`, `tests/unit/test_handcrafting.py`

**Interfaces:**
- Produces:
  - `cluster_in_two(corr: pd.DataFrame) -> list[list[str]]` (scipy linkage as in Global Constraints; fallback `arbitrary_split`; cluster ids sorted ascending, names in `corr.columns` order within each cluster)
  - `arbitrary_split(names: list[str]) -> list[list[str]]` (`[(i % 2) + 1 for i in range(N)]` → two lists)
  - `handcraft_weights(corr: pd.DataFrame, trace: list[list[list[str]]] | None = None) -> pd.Series` (index = `corr.columns` order; sums to 1; appends each split to `trace` when given, depth-first in the original's order: split, then first sub-portfolio, then second)
- The original's bare `except:` around clustering becomes `except (ValueError, _TooManyClusters)` (scipy raises `ValueError` on bad input) — log as a note under BUG-013's entry or a separate line in the chapter map; do not swallow unrelated exceptions.

- [ ] **Step 1: Write failing tests**

```python
def _corr(names, pairs):  # helper: identity plus given off-diagonals
    c = pd.DataFrame(np.eye(len(names)), index=names, columns=names)
    for (a, b), v in pairs.items():
        c.loc[a, b] = c.loc[b, a] = v
    return c

def test_two_assets_equal_weights():
    w = handcraft_weights(_corr(["A", "B"], {("A", "B"): 0.9}))
    assert w.to_dict() == {"A": 0.5, "B": 0.5}

def test_pair_plus_singleton():
    w = handcraft_weights(_corr(["A", "B", "C"], {("A", "B"): 0.9}))
    assert w.to_dict() == pytest.approx({"A": 0.25, "B": 0.25, "C": 0.5})

def test_two_pairs():
    c = _corr(list("ABCD"), {("A", "B"): 0.9, ("C", "D"): 0.9})
    assert handcraft_weights(c).to_dict() == pytest.approx(dict.fromkeys("ABCD", 0.25))

def test_arbitrary_split_three():
    assert arbitrary_split(["a", "b", "c"]) == [["a", "c"], ["b"]]

def test_trace_records_splits():
    trace = []
    handcraft_weights(_corr(list("ABCD"), {("A", "B"): 0.9, ("C", "D"): 0.9}), trace=trace)
    assert trace[0] in ([["A", "B"], ["C", "D"]], [["C", "D"], ["A", "B"]])

def test_handcraft_degenerate_inputs():
    assert handcraft_weights(_corr(["A"], {})).to_dict() == {"A": 1.0}
    perfect = _corr(list("ABC"), {("A", "B"): 1.0, ("A", "C"): 1.0, ("B", "C"): 1.0})
    w = handcraft_weights(perfect)
    assert w.sum() == pytest.approx(1.0) and np.isfinite(w).all()
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS; also check `handcraft_weights(repo.example_returns().corr())` sums to 1 (ad hoc, in the report).
- [ ] **Step 5: Commit** `feat(portfolio): add handcrafted portfolio weights`.

### Task 4: Static instrument selection

**Files:**
- Create: `src/afts3/portfolio/selection.py`, `tests/unit/test_selection.py`

**Interfaces:**
- Consumes: `Instrument` (`multiplier`, `snapshot_price`, `snapshot_fx`, `snapshot_ann_std`, `sr_cost`, `rolls_per_year`), `afts3.risk.sizing.minimum_capital`, `handcraft_weights`, `diversification_multiplier`.
- Produces:
  - `MIN_CAPITAL_FAIL_SR: float = -999999999999.0`
  - `selection_universe(instruments: list[Instrument], corr: pd.DataFrame) -> tuple[list[Instrument], list[str]]` (keeps instruments with all needed fields and a `corr` column, in input order; returns `(kept, excluded_codes)`)
  - `risk_adjusted_cost(instrument: Instrument, position_turnover: float) -> float`
  - `minimum_capital_ok(instrument: Instrument, capital: float, risk_target: float, idm: float, weight: float) -> bool`
  - `select_first_instrument(universe: list[Instrument], *, approx_number_of_instruments: int, approx_idm: float, capital: float, risk_target: float, position_turnover: float) -> str` (cheapest risk-adjusted cost among instruments passing minimum capital at weight `1/approx_number_of_instruments`; ties → first)
  - `portfolio_weights(selected: list[str], corr: pd.DataFrame) -> pd.Series` (one asset → 1.0; else `handcraft_weights(corr.loc[selected, selected])`)
  - `portfolio_sharpe(selected: list[str], universe: list[Instrument], corr: pd.DataFrame, *, pre_cost_sr: float, position_turnover: float, capital: float, risk_target: float) -> float` (sentinel when any instrument fails minimum capital at the portfolio's IDM and weight; else `Σ wᵢ (pre_cost_sr − costᵢ) / sqrt(wᵀρw)` — **BUG-012 fix**)
  - `choose_next_instrument(selected: list[str], universe: list[Instrument], corr: pd.DataFrame, **kw) -> str` (candidates = universe order minus `selected`; best SR, ties → first)
  - `@dataclass(frozen=True) class SelectionStep: selected: tuple[str, ...]; sr: float`
  - `static_selection(universe: list[Instrument], corr: pd.DataFrame, *, capital: float, risk_target: float, approx_number_of_instruments: int, approx_idm: float, position_turnover: float, pre_cost_sr: float, stop_fraction: float = 0.9) -> list[SelectionStep]` — reproduces the original loop exactly: start with the first instrument; while `current_sr > max_sr × stop_fraction`: record step, add the next instrument, recompute, update max; finally record the last state (so the list ends with the step that broke the rule, as the harness records it — match Task 1's `steps` fixture semantics exactly).

- [ ] **Step 1: Write failing tests** (instruments built with `Instrument(instrument_code=..., multiplier=..., snapshot_price=..., snapshot_fx=1.0, snapshot_ann_std=..., sr_cost=..., rolls_per_year=...)`)

```python
def test_risk_adjusted_cost():
    assert risk_adjusted_cost(_inst("A", sr_cost=0.002, rolls=4), position_turnover=5) == pytest.approx(0.018)

def test_minimum_capital_ok_boundary():
    i = _inst("A", multiplier=5, price=4000, std=0.16)
    # 4 × 5 × 4000 × 1 × 0.16 / (0.2 × 2.5 × 0.2) = 128 000
    assert not minimum_capital_ok(i, capital=100_000, risk_target=0.2, idm=2.5, weight=0.2)
    assert minimum_capital_ok(i, capital=200_000, risk_target=0.2, idm=2.5, weight=0.2)

def test_portfolio_sharpe_uses_standard_deviation():          # BUG-012
    a, b = _inst("A", sr_cost=0.002, rolls=4), _inst("B", sr_cost=0.002, rolls=4)
    corr = pd.DataFrame(np.eye(2), index=["A", "B"], columns=["A", "B"])
    sr = portfolio_sharpe(["A", "B"], [a, b], corr, pre_cost_sr=0.4, position_turnover=5,
                          capital=1e12, risk_target=0.2)
    assert sr == pytest.approx(0.382 / 0.5 ** 0.5)               # not 0.382 / 0.5

def test_sentinel_when_minimum_capital_fails(): ...
def test_ties_pick_first_in_catalogue_order(): ...
def test_selection_universe_excludes_incomplete_rows(): ...
def test_static_selection_stops_after_rule_breaks(): ...
```

Fill the four `...` tests: (a) capital 1.0 → `portfolio_sharpe(...) == MIN_CAPITAL_FAIL_SR`; (b) three identical instruments with identity correlation → `choose_next_instrument(["A"], ...)` returns `"B"` (first remaining in input order); (c) an instrument with `sr_cost=None` and one missing from `corr` are excluded and named; (d) on a 4-instrument synthetic universe where adding the 3rd instrument lowers SR below 0.9 × max (make instrument C very costly), `static_selection` returns steps whose last element contains C and whose earlier SRs are increasing.

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(portfolio): add static instrument selection (fixes BUG-012, BUG-013)`.

### Task 5: Recipes, regression tests and reports without returns

**Files:**
- Modify: `src/afts3/chapters.py`, `src/afts3/reporting/report.py`, `tests/unit/test_chapters.py`, `tests/integration/test_cli_smoke.py`
- Create: `tests/regression/test_recipes_portfolio.py`

**Interfaces:**
- Consumes: Tasks 1–4; `ParquetRepository.example_returns()`, `.catalogue()`, `.daily_prices()`; `blended_vol`.
- Produces recipes in `RECIPES` (runners, `config=None`):
  - `"correlation"` — title "Correlation and covariance estimation", `afts_chapter=25`, `original_files=("correlation_estimate.py",)`; universe `SP500_micro, EUROSTX, US10, US2` (original codes `sp500, eurostx, us10, us2`); vols with `blended_vol` defaults; outputs `weekly_returns`, `covariance_flat` (same layout as the fixture, original codes), stats `extra.n_fit_dates`.
  - `"4-handcrafting"` — `afts_chapter=4`, `original_files=("chapter4_handcrafting.py",)`; corr = `example_returns().corr()`; outputs `weights` (sorted by name), `splits`.
  - `"4-selection"` — `afts_chapter=4`, `original_files=("chapter4_static_instrument_selection.py",)`; universe = `selection_universe(catalogue instruments in example_returns column order, corr)`; parameters from Global Constraints; outputs `steps` (`selected` joined with `"|"`, `sr`), stats `extra.n_steps`.
- `write_report` handles results without return series: no plots; `report.md` contains each output as a Markdown table (Series → two columns; DataFrames with ≤ 20 columns, first 50 rows); `returns.parquet` omitted.

- [ ] **Step 1: Write failing tests**

```python
@pytest.mark.regression
def test_correlation_matches_original():
    assert_matches_golden(run_recipe("correlation"), load_golden("correlation"))

@pytest.mark.regression
def test_handcrafting_matches_original():
    result, golden = run_recipe("4-handcrafting"), load_golden("4-handcrafting")
    assert_matches_golden(result, golden)

@pytest.mark.regression
def test_selection_matches_fixed_original():                       # BUG-012 + BUG-013
    result = run_recipe("4-selection")
    assert_matches_golden(result, load_golden("4-selection@BUG-012"))
    original = load_golden("4-selection").frame("steps")["sr"].to_numpy()
    fixed = result.outputs["steps"]["sr"].to_numpy()
    assert len(original) != len(fixed) or not np.allclose(original, fixed)  # the fix changes SRs

@pytest.mark.integration
def test_report_without_returns(tmp_path):
    assert main(["chapter", "4-handcrafting", "--out", str(tmp_path)]) == 0
    text = (tmp_path / "report.md").read_text()
    assert "US10" in text and not (tmp_path / "equity.png").exists()
```

`assert_matches_golden` must compare string columns (`selected`, `first`, `second`) by equality — extend it if it only handles numeric columns (keep its index rules). If a regression mismatch remains after checking parameters, localise it (weekly index → returns → EWM correlations → shrink → covariance; or selection step by step) and report; never loosen tolerances silently. If the selection order differs from the fixture only because of an SR tie, record the tie in the report and in BUG-013's entry rather than forcing the original's hash-order pick.

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** recipes and report change. **Step 4: Run** `uv run pytest -m regression -q` (14/14) and `uv run pytest -q` → PASS; `uv run afts3 chapters` lists the three new ids.
- [ ] **Step 5: Commit** `feat(chapters): add portfolio-construction recipes with golden-master regression tests`.

### Task 6: Chapter map and bug log for the three files

**Files:**
- Modify: `docs/chapter-map.md`, `docs/bug-log.md`

- [ ] **Step 1:** Add sections `## correlation_estimate.py`, `## chapter4_handcrafting.py`, `## chapter4_static_instrument_selection.py` mapping every top-level `def`/`class` (matrix classes → `replaced` by labelled DataFrames + functions; `portfolioWeights` → `replaced` by `pd.Series`; `get_min_index`/`get_max_index`/`get_func_index` → `replaced` (pandas `idxmax`/first-index tie rule) or `dropped` with a note; `PRINT_TRACE` → `replaced` by the `trace` argument). Remove them from "Not yet ported"; update the reverse index.
- [ ] **Step 2:** Bug log: BUG-012 and BUG-013 → `fixed` with fix locations, tests and "Effect on results" (selection steps/SRs original vs fixed from the two fixtures); append the `ewm.corr(ignore_na=…)` migration to MIG-001; record the narrowed `except` in BUG-013's notes (or a NOTE entry if you prefer a separate one).
- [ ] **Step 3: Run** `uv run pytest tests/traceability -q` → PASS (strict xfail remains).
- [ ] **Step 4: Commit** `docs: map portfolio-construction originals and log BUG-012, BUG-013`.

### Task 7: Book Part II — notebooks 02.1 and 02.2

**Files:**
- Create: `book/02_1_multiple_instruments_fx_idm`, `book/02_2_correlation_and_covariance` (each `.py` + `.ipynb`) and solutions; Modify: `book/README.md`, `book/glossary.md`, the "Next" pointer of `book/01_5_*` (→ 02.1) and wherever Part I/III refer to "Part II (coming later)".

**Interfaces:**
- Consumes: `run_recipe("4")` (ch4 portfolio buy-and-hold), `diversification_multiplier`, `weekly_percentage_returns`, `exponential_correlations`, `shrink_correlation`, `covariance_from_correlation`, `run_recipe("correlation")`, `ParquetRepository`.

Content (spec §10.2 template, Part III style, every data claim verified):
- 02.1: several instruments in one account, currencies and FX conversion (EUROSTX in EUR, `align_to_index`, BUG-010 date stamps), instrument weights, the IDM — derive `1/sqrt(wᵀρw)` from portfolio variance; exercise: IDM for SP500_micro + US10 at 50/50 from their daily-return correlation, compared with recipe 4's `idm: 1.5`, and what changes if the correlation rises.
- 02.2: why weekly returns (asynchronous closes), EWM correlation (span 25) and its noise, shrinkage towards zero (why it stabilises), covariance from vol and correlation; exercise: compute the last shrunk correlation between SP500_micro and US10 by hand and match the recipe; pitfall: correlations jump in crises.

- [ ] **Step 1:** Write notebooks + solutions. **Step 2: Run** `uv run pytest --nbmake book/02_1* book/02_2* book/solutions/02_1* book/solutions/02_2*` → PASS. **Step 3:** index, glossary, pointers. **Step 4: Commit** `docs(book): add Part II notebooks 02.1-02.2`.

### Task 8: Book Part II — notebooks 02.3 and 02.4

**Files:**
- Create: `book/02_3_handcrafting`, `book/02_4_choosing_instruments` (+ solutions); Modify: `book/README.md`, `book/glossary.md`, "Next" pointers (02.4 → 03.1).

**Interfaces:**
- Consumes: `cluster_in_two`, `handcraft_weights` (with `trace`), `run_recipe("4-handcrafting")`, `selection_universe`, `risk_adjusted_cost`, `minimum_capital_ok`, `portfolio_sharpe`, `static_selection`, `run_recipe("4-selection")`.

Content:
- 02.3: why not optimise weights (estimation error), hierarchical clustering intuition (distance between correlation rows, complete linkage), splitting in two and giving equal risk, reading the trace of splits on the 16 instruments; exercise: weights for a 4-instrument subset by hand and via the library; pitfall: arbitrary splits when clusters are unclear.
- 02.4: the small-account problem, risk-adjusted cost in SR units (`sr_cost × (rolls + turnover)`), minimum capital with IDM and weights, the greedy algorithm and its stopping rule, BUG-012 (variance vs standard deviation — show the two SR paths) and BUG-013 (ordering); exercise: run the selection with capital 500 000 and explain what changes; note NOTE-003 (ETHANOL `sr_cost` outlier). Honest framing: in-sample, one correlation estimate, costs from a snapshot.

- [ ] **Step 1:** Write notebooks + solutions. **Step 2: Run** `uv run pytest --nbmake book book/solutions` (whole book) → PASS. **Step 3:** index, glossary, pointers. **Step 4: Commit** `docs(book): add Part II notebooks 02.3-02.4`.

---

## Milestone exit

- [ ] `uv run pytest -q`, `uv run pytest -m regression -q` (14/14), `uv run pytest --nbmake book book/solutions`, ruff/black/isort all pass; golden fixtures for recipes 1–11 unchanged.
- [ ] Whole-branch review (superpowers:requesting-code-review), one fix wave, then the M3 plan (whose first task is the rule-registry/engine decision).

## Self-review notes

- Spec coverage: FR-10 (correlation, handcrafting, selection, IDM) Tasks 2–4; §9 traceability Task 6 + recipes Task 5; §10.3 Part II Tasks 7–8; §8 bug log Tasks 4, 6.
- Deviation from the roadmap: M2 adds a third recipe, `correlation`, so that `correlation_estimate.py` (a library with no `__main__`) can be ported and traced now — the traceability test requires a recipe for every ported file, and Part II teaches covariance estimation. M4 (`25`, `tactic4`) will reuse the module and fixture.
