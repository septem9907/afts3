# AFTS3 M1 — Core Pipeline (Chapters 1–11) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** implement the daily backtest pipeline (statistics, volatility, sizing, costs, P&L, buffering, trend and carry forecasts, combination), config-driven backtests, recipes for original chapters 1–11, the CLI and reports, and book Parts I, III and IV (04.1–04.2).

**Architecture:** pure functions over pandas in `analytics`, `risk`, `forecasts`, `trading`, `backtest.pnl`; `backtest.engine.run_backtest(config, repo)` composes them; `afts3.chapters` registers one recipe per original chapter (YAML configs for 4–11, Python runners for 1–3); results are checked against M0's golden-master fixtures.

**Tech Stack:** as M0.

**Spec:** [`docs/spec/spec-afts3.md`](../../spec/spec-afts3.md); roadmap [`plan-afts3.md`](plan-afts3.md); depends on [`plan-m0-foundation.md`](plan-m0-foundation.md) being complete.

## Global Constraints

- All M0 Global Constraints apply (branch `develop`, deps, formatting, GPL header, commit trailer).
- **Amended after the M0 final review (2026-11-22):**
  - FX and every other sparse series are aligned to a price index with `afts3.timeseries.align_to_index(series, index)` (exists since M0; union-then-ffill). Never an exact `reindex(index).ffill()` — `repo.fx_rate("USD")` is a single 1.0 dated 1900-01-01 and only aligns correctly through the helper.
  - `ParquetRepository` lives in `afts3.data.parquet`; the `MarketDataRepository` protocol in `afts3.data.repository`. Only `chapters` and `cli` (and tests/notebooks) may import `afts3.data.parquet`; `backtest.engine` takes the protocol.
  - Chapter-map `change` vocabulary: `same, renamed, merged, generalised, split, replaced, replaced-by-config, dropped`.
  - The docstring test also requires the `AFTS:` line on **public methods of public classes** (e.g. `VolEstimate.daily_price_terms`).
  - Carry data is on its own calendar (bug log NOTE-002): carry rows exist on dates with no price (US holidays) and SP500 carry ends three weeks before prices. The original computes carry on the union of carry and price dates; see Task 4 and Task 6 amendments.
  - Contract columns are nullable `Int64`; cast to `float64` at the boundary (`contract_year_fraction`).
- Every public function in `analytics`, `risk`, `forecasts`, `trading`, `backtest` has type hints and a docstring line `AFTS: chN · original: chapterN.<function>` (or `AFTS: new`) — enforced by M0's traceability test.
- pandas-3 rules of spec §7 (named `ewm` args, `.iloc`, no chained assignment, no `pd.Series` subclasses).
- Book constants (spec defaults): `BUSINESS_DAYS_IN_YEAR = 256`; vol EWMA `span=32`, long-run window `10 × 256` days with `min_periods=1`, blend `0.3 × long_run + 0.7 × ewma`; forecast cap `±20`; average |forecast| `10`; buffer fraction `0.10`; carry scalar `30`; EWMAC scalars `{64: 1.91, 32: 2.79, 16: 4.1, 8: 5.95, 4: 8.53, 2: 12.1}`; EWMAC slow span `4 × fast`, EWM `min_periods=2`; minimum capital uses `4` contracts.
- FDM tables (copied verbatim):
  - `trend`: `{1: 1.0, 2: 1.03, 3: 1.08, 4: 1.13, 5: 1.19, 6: 1.26}`
  - `carry`: `{1: 1.0, 2: 1.02, 3: 1.03, 4: 1.04}`
  - `combined` (linear interpolation, `fill_value=2.0` outside the table): `{1: 1.0, 2: 1.02, 3: 1.03, 4: 1.23, 5: 1.25, 6: 1.27, 7: 1.29, 8: 1.32, 9: 1.34, 10: 1.35, 11: 1.36, 12: 1.38, 13: 1.39, 14: 1.41, 15: 1.42, 16: 1.44, 17: 1.46, 18: 1.48, 19: 1.50, 20: 1.53, 21: 1.54, 22: 1.55, 25: 1.69, 30: 1.81, 35: 1.93, 40: 2.00}`
- Recipe parameters are copied from the `__main__` block of the corresponding `legacy/afts_original/chapterN.py`; costs and multipliers that differ from the catalogue are explicit overrides in the recipe.
- When a task fixes a bug-log entry, update its status/fix location/test in `docs/bug-log.md` in the same commit.

## Review Focus

- **Instruments on different calendars and currencies** (US10 and SP500_micro trade on different days; EUROSTX needs EUR FX): portfolio returns must use the union of dates, FX forward-filled to each instrument's dates, missing instrument days contributing 0 to the sum — Task 6 test `test_engine_union_calendar_and_fx`.
- **Leading NaNs** (vol undefined on the first day, carry missing for years): no exception; positions NaN until inputs exist; buffering starts from 0; portfolio return starts at the first date any instrument has a return — Task 6 test `test_engine_leading_nans`.
- **Zero or negative volatility** (a flat price stretch): sizing must give NaN, never ±inf — Task 2 test `test_zero_vol_gives_nan_position`.
- **Config mistakes** (unknown rule name, instrument not in catalogue, negative weight, `forecast_mode: rules` with no rules): `load_config` raises a `ValueError`/`ValidationError` naming the field and listing valid choices — Task 6 test `test_config_errors_are_helpful`.
- **Unknown recipe id** (`afts3 chapter 99`): exit code 2 and the list of valid ids — Task 8 test `test_unknown_chapter_id`.

---

### Task 1: Performance statistics and basic returns

**Files:**
- Create: `src/afts3/analytics/__init__.py`, `src/afts3/analytics/stats.py`, `src/afts3/analytics/returns.py`, `tests/unit/test_stats.py`, `tests/unit/test_returns.py`

**Interfaces:**
- Produces:
  - `class Frequency(Enum): NATURAL, WEEK, MONTH, YEAR`; resample rules `{YEAR: "YE", WEEK: "7D", MONTH: "ME"}` (MIG-001 replaces `"Y"`, `"1M"`).
  - `calculate_stats(perc_return: pd.Series, at_frequency: Frequency = Frequency.NATURAL) -> dict[str, float]` with keys `ann_mean, ann_std, sharpe_ratio, skew, avg_drawdown, max_drawdown, quant_ratio_lower, quant_ratio_upper` — never mutates its input.
  - `sum_at_frequency`, `periods_per_year(f) -> float`, `years_in_data(s) -> float`, `ann_mean(s, f)`, `ann_std(s, f)`, `calculate_drawdown(s) -> pd.Series`, `quant_ratio_lower(s) -> float`, `quant_ratio_upper(s) -> float` (quantiles 0.01/0.3 and 0.99/0.7 of demeaned non-zero values, divided by `norm.ppf(0.01) / norm.ppf(0.3)`).
  - `returns.perc_returns(position: pd.Series, adjusted_price: pd.Series, fx: pd.Series, multiplier: float, capital: float | pd.Series) -> pd.Series` = `diff(adjusted) × position.shift(1) × multiplier × align_to_index(fx, adjusted.index) / capital` (pandas aligns the operands on their union, exactly as the original; do not reindex `position` to the price index first).
  - `returns.aggregate_returns(df_returns: pd.DataFrame) -> pd.Series` = drop rows all-NaN, then row sum.

- [ ] **Step 1: Write failing tests**

```python
def test_drawdown_hand_example():
    r = pd.Series([0.1, -0.05, -0.05, 0.2], index=pd.date_range("2020", periods=4, freq="B"))
    assert calculate_drawdown(r).round(12).tolist() == [0.0, 0.05, 0.1, 0.0]

def test_quant_ratio_lower_uses_lower_tail():          # BUG-001
    rng = np.random.default_rng(0)
    r = pd.Series(np.concatenate([rng.normal(0, 0.01, 5000), [-0.2] * 60]),
                  index=pd.date_range("2000", periods=5060, freq="B"))
    s = calculate_stats(r)
    assert s["quant_ratio_lower"] > 1.5 > s["quant_ratio_upper"]

def test_stats_do_not_mutate_input():                  # BUG-002
    r = pd.Series([0.0, 0.01, 0.0, -0.02, 0.03], index=pd.date_range("2020", periods=5, freq="B"))
    before = r.copy()
    calculate_stats(r)
    pd.testing.assert_series_equal(r, before)

def test_monthly_stats_annualisation():
    idx = pd.date_range("2020-01-01", "2021-12-31", freq="B")
    r = pd.Series(0.001, index=idx)
    s = calculate_stats(r, Frequency.MONTH)
    monthly = r.resample("ME").sum()
    assert s["ann_mean"] == pytest.approx(monthly.mean() * 12)

def test_perc_returns_hand_example():
    idx = pd.date_range("2020", periods=3, freq="B")
    out = perc_returns(pd.Series([1.0, 1.0, 2.0], idx), pd.Series([100.0, 101.0, 103.0], idx),
                       pd.Series(1.0, idx), multiplier=5, capital=1000.0)
    assert np.isnan(out.iloc[0]) and out.iloc[1:].tolist() == pytest.approx([0.005, 0.01])

def test_aggregate_returns_union_dates():
    a = pd.Series([0.01, 0.02], index=pd.to_datetime(["2020-01-01", "2020-01-02"]))
    b = pd.Series([0.03], index=pd.to_datetime(["2020-01-03"]))
    agg = aggregate_returns(pd.concat({"a": a, "b": b}, axis=1))
    assert agg.tolist() == pytest.approx([0.01, 0.02, 0.03])
```

- [ ] **Step 2: Run** `uv run pytest tests/unit/test_stats.py tests/unit/test_returns.py -q` → FAIL.
- [ ] **Step 3: Implement** `stats.py`, `returns.py`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5:** bug log: BUG-001, BUG-002 → `fixed` with test names; MIG-001 lists the resample aliases. **Commit** `feat(analytics): add performance statistics and returns (fixes BUG-001, BUG-002)`.

### Task 2: Volatility, sizing and turnover

**Files:**
- Create: `src/afts3/risk/__init__.py`, `src/afts3/risk/volatility.py`, `src/afts3/risk/sizing.py`, `src/afts3/risk/turnover.py`, `tests/unit/test_volatility.py`, `tests/unit/test_sizing.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class VolEstimate: values: pd.Series; current_price: pd.Series; use_perc_returns: bool; annualised: bool` with `daily_price_terms() -> pd.Series` (÷16 if annualised; × current_price if %) and `annual_price_terms() -> pd.Series` (×16 if daily; × current_price if %).
  - `percentage_returns(adjusted_price, current_price) -> pd.Series` = `adjusted.diff() / current.shift(1)`; `daily_returns(adjusted_price) -> pd.Series`.
  - `fixed_vol(adjusted_price, current_price, lookback: int = 30) -> float` (annualised std of the last `lookback` % returns; ch2).
  - `blended_vol(adjusted_price, current_price, *, use_perc_returns=True, annualise=True, span=32, long_run_years=10, long_run_weight=0.3) -> VolEstimate` (ch3).
  - `position_fixed_risk(capital: float, risk_target: float, current_price: pd.Series, fx: pd.Series, multiplier: float, ann_vol: float) -> pd.Series`.
  - `position_variable_risk(capital: float, risk_target: float, fx: pd.Series, multiplier: float, vol: VolEstimate) -> pd.Series` = `capital × τ / (multiplier × fx × vol.daily_price_terms() × 16)`; result is NaN where the denominator ≤ 0 (`AFTS: new` guard).
  - `average_position(capital, risk_target, idm, weight, fx, multiplier, vol) -> pd.Series` = `position_variable_risk(capital × idm × weight, …)`.
  - `position_from_forecast(forecast: pd.Series, average_position: pd.Series) -> pd.Series` = `forecast × average_position / 10`.
  - `minimum_capital(multiplier, price, fx, ann_vol, risk_target, idm=1.0, weight=1.0, contracts=4) -> float` = `contracts × multiplier × price × fx × ann_vol / (risk_target × idm × weight)`.
  - `turnover.annual_turnover(position, average_position) -> float` = mean(|Δposition| / average_position.shift(1)) × 256.

- [ ] **Step 1: Write failing tests**

```python
def test_position_variable_risk_hand_example():
    idx = pd.date_range("2020", periods=1, freq="B")
    vol = VolEstimate(pd.Series([0.16], idx), pd.Series([4000.0], idx), use_perc_returns=True, annualised=True)
    pos = position_variable_risk(100_000, 0.2, pd.Series([1.0], idx), 5, vol)
    assert pos.iloc[0] == pytest.approx(6.25)

def test_minimum_capital():
    assert minimum_capital(5, 4000, 1, 0.16, 0.2) == pytest.approx(16_000)
    assert minimum_capital(5, 4000, 1, 0.16, 0.2, idm=1.5, weight=0.5) == pytest.approx(21_333.333, rel=1e-6)

def test_blended_vol_formula():
    rng = np.random.default_rng(1)
    idx = pd.date_range("2000", periods=3000, freq="B")
    price = pd.Series(100 + rng.normal(0, 1, 3000).cumsum(), idx)
    v = blended_vol(price, price)
    ewma = percentage_returns(price, price).ewm(span=32).std() * 16
    expected = 0.3 * ewma.rolling(2560, min_periods=1).mean() + 0.7 * ewma
    pd.testing.assert_series_equal(v.values, expected, check_names=False)

def test_vol_price_terms_roundtrip():
    idx = pd.date_range("2020", periods=2, freq="B")
    v = VolEstimate(pd.Series([0.16, 0.32], idx), pd.Series([100.0, 50.0], idx), True, True)
    assert v.daily_price_terms().tolist() == pytest.approx([1.0, 1.0])
    assert v.annual_price_terms().tolist() == pytest.approx([16.0, 16.0])

def test_zero_vol_gives_nan_position():
    idx = pd.date_range("2020", periods=2, freq="B")
    vol = VolEstimate(pd.Series([0.0, 0.1], idx), pd.Series([100.0, 100.0], idx), True, True)
    pos = position_variable_risk(1e5, 0.2, pd.Series(1.0, idx), 5, vol)
    assert np.isnan(pos.iloc[0]) and np.isfinite(pos.iloc[1])
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(risk): add volatility estimates, position sizing and turnover`.

### Task 3: Costs and P&L with costs

**Files:**
- Create: `src/afts3/trading/__init__.py`, `src/afts3/trading/costs.py`, `src/afts3/backtest/__init__.py`, `src/afts3/backtest/pnl.py`, `tests/unit/test_costs.py`, `tests/unit/test_pnl.py`

**Interfaces:**
- Consumes: `VolEstimate` (Task 2), `perc_returns` (Task 1).
- Produces:
  - `costs.deflated_cost_per_contract(vol: VolEstimate, cost_per_contract: float) -> pd.Series` = `cost × daily_price_terms / daily_price_terms.iloc[-1]` (NOTE-001: deliberate use of the last value; docstring explains).
  - `costs.historic_costs(position: pd.Series, vol: VolEstimate, cost_per_contract: float) -> pd.Series` = `|Δ round(position)| × deflated cost (reindexed, ffilled)`.
  - `pnl.perc_returns_with_costs(position, adjusted_price, fx, multiplier, capital: float, vol: VolEstimate, cost_per_contract: float) -> pd.Series` = (price-point P&L × multiplier − historic costs) × fx / capital.

- [ ] **Step 1: Write failing tests**

```python
def test_deflated_costs_scale_with_vol():
    idx = pd.date_range("2020", periods=3, freq="B")
    v = VolEstimate(pd.Series([1.0, 2.0, 4.0], idx), pd.Series(1.0, idx), use_perc_returns=False, annualised=False)
    assert deflated_cost_per_contract(v, 8.0).tolist() == [2.0, 4.0, 8.0]

def test_historic_costs_use_rounded_trades():
    idx = pd.date_range("2020", periods=3, freq="B")
    v = VolEstimate(pd.Series(1.0, idx), pd.Series(1.0, idx), False, False)
    c = historic_costs(pd.Series([0.4, 1.6, 1.4], idx), v, 10.0)
    assert np.isnan(c.iloc[0]) and c.iloc[1:].tolist() == [20.0, 0.0]

def test_returns_with_costs_hand_example():
    idx = pd.date_range("2020", periods=3, freq="B")
    v = VolEstimate(pd.Series(1.0, idx), pd.Series(1.0, idx), False, False)
    out = perc_returns_with_costs(pd.Series([1.0, 1.0, 2.0], idx), pd.Series([100.0, 101.0, 103.0], idx),
                                  pd.Series(1.0, idx), 5, 1000.0, v, cost_per_contract=1.0)
    assert np.isnan(out.iloc[0]) and out.iloc[1:].tolist() == pytest.approx([0.005, 0.009])
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.
- [ ] **Step 5:** bug log NOTE-001 → `kept` (fix location `trading.costs.deflated_cost_per_contract`). **Commit** `feat(trading): add cost model and P&L with costs`.

### Task 4: Trend and carry forecasts, scaling, FDM, combination, registry

**Files:**
- Create: `src/afts3/forecasts/__init__.py`, `forecasts/registry.py`, `forecasts/scaling.py`, `forecasts/combine.py`, `forecasts/rules/__init__.py`, `forecasts/rules/trend.py`, `forecasts/rules/carry.py`, `tests/unit/test_trend.py`, `tests/unit/test_carry.py`, `tests/unit/test_scaling_combine.py`, `tests/unit/test_registry.py`

**Interfaces:**
- Consumes: `VolEstimate` (Task 2), `Instrument` (M0).
- Produces:
  - `registry.RuleInputs` frozen dataclass: `adjusted_price: pd.Series`, `current_price: pd.Series`, `vol: VolEstimate`, `carry: pd.DataFrame | None = None`, `instrument: Instrument | None = None`.
  - `registry.register(name: str, needs_carry: bool = False)` decorator for `func(inputs: RuleInputs, **params) -> pd.Series` returning the **scaled and capped** forecast; `registry.get_rule(name) -> RuleEntry` (`.func`, `.needs_carry`, `.params: tuple[str, ...]` from the signature); `registry.rule_names() -> list[str]`; unknown names raise `KeyError` listing `rule_names()`.
  - `scaling.EWMAC_SCALARS`, `scaling.CARRY_SCALAR = 30.0`, `scaling.FDM_TABLES: dict[str, dict[int, float]]`, `scaling.cap(forecast, limit=20.0)`, `scaling.get_fdm(rule_count: int, table: Literal["trend", "carry", "combined"] = "combined") -> float` (trend/carry: exact lookup, `KeyError` beyond table; combined: interpolation).
  - `combine.combine_forecasts(forecasts: list[pd.Series], weights: list[float] | None, fdm: float) -> pd.Series` = weighted mean across rules (equal when `None`; row-wise mean of a concat, as the original) × fdm, capped.
  - `trend.ewmac(adjusted_price, fast_span=16, slow_span=64) -> pd.Series`; `trend.ewmac_forecast(inputs, fast_span: int = 64) -> pd.Series` registered as `"ewmac"` (`ewmac(fast, 4×fast) / vol.daily_price_terms() × EWMAC_SCALARS[fast]`, capped); `trend.trend_filter_position(adjusted_price, average_position, long_short: bool) -> pd.Series` (zero, or sign-flip when `long_short`, where `ewmac(16, 64) < 0`).
  - `carry.contract_year_fraction(contracts: pd.Series) -> pd.Series` (cast to `float64` first, then exactly the original formula with true division: `x // 10000 + (x % 10000 / 100) / 12`; `YYYYMM00` → `year + month/12`); `carry.annualised_carry(df_carry) -> pd.Series` = `(price − carry) / (yf(carry_contract) − yf(price_contract))`; `carry.vol_adjusted_carry(df_carry, vol) -> pd.Series` = `annualised_carry.ffill() / vol.annual_price_terms().ffill()` — each operand forward-filled on its own calendar, then divided, so the result is on the union of carry and price dates (NOTE-002; matches the golden fixtures); `carry.smoothed_carry(df_carry, vol, span) -> pd.Series` using `ewm(span=span)` (**BUG-004 fix**); `carry.carry_forecast(inputs, span: int) -> pd.Series` registered as `"carry"` (`needs_carry=True`; smoothed × 30, capped).

- [ ] **Step 1: Write failing tests**

```python
def test_ewmac_zero_for_flat_price():
    idx = pd.date_range("2020", periods=100, freq="B")
    assert ewmac(pd.Series(100.0, idx)).abs().max() == 0.0

def test_ewmac_forecast_scaled_and_capped():
    idx = pd.date_range("2020", periods=400, freq="B")
    price = pd.Series(np.linspace(100, 300, 400), idx)
    vol = VolEstimate(pd.Series(0.01, idx), price, True, False)          # daily % vol 1%
    f = ewmac_forecast(RuleInputs(price, price, vol), fast_span=16)
    raw = ewmac(price, 16, 64) / vol.daily_price_terms() * 4.1
    pd.testing.assert_series_equal(f, raw.clip(-20, 20), check_names=False)

def test_trend_filter_long_short_flips_sign():
    idx = pd.date_range("2020", periods=300, freq="B")
    price, avg = pd.Series(np.linspace(300, 100, 300), idx), pd.Series(10.0, idx)
    assert (trend_filter_position(price, avg, long_short=False).iloc[100:] == 0).all()
    assert (trend_filter_position(price, avg, long_short=True).iloc[100:] == -10).all()

def test_annualised_carry_hand_example():
    df = pd.DataFrame({"price": [100.0], "carry": [101.0], "price_contract": pd.array([20200300], "Int64"),
                       "carry_contract": pd.array([20200600], "Int64")}, index=pd.to_datetime(["2020-01-02"]))
    assert annualised_carry(df).iloc[0] == pytest.approx(-4.0)

def test_contract_year_fraction():
    assert contract_year_fraction(pd.Series([19821200, 19830300])).tolist() == pytest.approx([1983.0, 1983.25])

def test_smoothed_carry_uses_span(carry_frame_200, vol_200):        # BUG-004; fixtures: 200 rows, noisy carry
    base = vol_adjusted_carry(carry_frame_200, vol_200)
    out = smoothed_carry(carry_frame_200, vol_200, span=20)
    pd.testing.assert_series_equal(out, base.ewm(span=20).mean(), check_names=False)
    assert out.iloc[-1] != pytest.approx(base.ewm(com=20).mean().iloc[-1])

def test_fdm_tables():
    assert get_fdm(3, "trend") == 1.08 and get_fdm(4, "carry") == 1.04
    assert get_fdm(23) == pytest.approx(1.55 + (1.69 - 1.55) / 3)
    assert get_fdm(50) == 2.0

def test_combine_caps_after_fdm():
    idx = pd.date_range("2020", periods=1, freq="B")
    out = combine_forecasts([pd.Series([19.0], idx), pd.Series([20.0], idx)], None, fdm=1.5)
    assert out.iloc[0] == 20.0

def test_unknown_rule_lists_names():
    with pytest.raises(KeyError, match="ewmac"):
        get_rule("ewmacc")
```

`carry_frame_200` / `vol_200` fixtures (in the test module): seed 3; `price = 100 + cumsum(normal(0, 0.5))`, `carry = price + normal(0.2, 0.1)`, contracts constant `20200300` / `20200600`; `vol = VolEstimate(pd.Series(0.01, idx), price, True, False)`.

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.
- [ ] **Step 5:** bug log BUG-004 → `fixed` for `chapter10.py:166` (chapter15 part remains `candidate`, M3). **Commit** `feat(forecasts): add EWMAC, trend filter, carry, scaling, FDM and combination (fixes BUG-004 ch10)`.

### Task 5: Buffering

**Files:**
- Create: `src/afts3/trading/buffering.py`, `tests/unit/test_buffering.py`

**Interfaces:**
- Produces: `buffer_position(optimal: pd.Series, average_position: pd.Series, buffer_fraction: float = 0.10) -> pd.Series` — band = `optimal ± |average_position| × fraction`, band edges ffilled then rounded; start value = first ffilled optimal value (0 if NaN); each step clamps the previous position into `[lower, upper]` (unchanged when the band is NaN).

- [ ] **Step 1: Write failing tests**

```python
def test_buffer_hand_example():
    idx = pd.date_range("2020", periods=4, freq="B")
    out = buffer_position(pd.Series([0.0, 3.4, 3.6, 2.0], idx), pd.Series(10.0, idx))
    assert out.tolist() == [0.0, 2.0, 3.0, 3.0]

def test_buffer_starts_at_zero_when_first_value_nan():
    idx = pd.date_range("2020", periods=3, freq="B")
    out = buffer_position(pd.Series([np.nan, 5.0, 5.0], idx), pd.Series(10.0, idx))
    assert out.tolist() == [0.0, 4.0, 4.0]

def test_buffered_position_within_band():
    idx = pd.date_range("2020", periods=500, freq="B")
    optimal = pd.Series(np.random.default_rng(2).normal(0, 1, 500).cumsum(), idx)
    out = buffer_position(optimal, pd.Series(10.0, idx))
    upper, lower = (optimal + 1.0).round(), (optimal - 1.0).round()
    assert ((out >= lower) & (out <= upper)).iloc[1:].all()
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** (a plain loop over numpy arrays, as the original). **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(trading): add position buffering`.

### Task 6: Strategy config and backtest engine

**Files:**
- Create: `src/afts3/config/__init__.py`, `src/afts3/config/models.py`, `src/afts3/backtest/engine.py`, `tests/unit/test_config.py`, `tests/unit/test_engine.py`, `tests/fakes.py` (in-memory `FakeRepository` implementing `MarketDataRepository`)

**Interfaces:**
- Consumes: Tasks 1–5; `MarketDataRepository`, `InstrumentCatalogue` (M0).
- Produces:
  - Pydantic models (`extra="forbid"` except `RuleSpec`):
    - `RuleSpec(rule: str, weight: float | None = None, **params)` (`extra="allow"`; `.params -> dict`); validator: `rule in rule_names()` and params ⊆ the rule's parameters.
    - `InstrumentSpec(weight: float = Field(gt=0), cost_per_contract: float | None = None, multiplier: float | None = None)`.
    - `VolSpec(use_perc_returns: bool = True, annualise: bool = True, span: int = 32, long_run_years: int = 10, long_run_weight: float = 0.3)`.
    - `PositionManagement(method: Literal["none", "buffering"] = "none", buffer_fraction: float = 0.10)`.
    - `StrategyConfig(name: str, afts_chapter: int | None = None, original: str | None = None, capital: float, risk_target: float, idm: float = 1.0, instruments: dict[str, InstrumentSpec], forecast_mode: Literal["none", "trend_filter_long_only", "trend_filter_long_short", "rules"] = "rules", rules: list[RuleSpec] = [], fdm: float | Literal["auto"] = "auto", fdm_table: Literal["trend", "carry", "combined"] = "combined", position_management: PositionManagement = PositionManagement(), costs_enabled: bool = True, vol: VolSpec = VolSpec())`; validator: `rules` non-empty iff `forecast_mode == "rules"`.
    - `load_config(path: Path) -> StrategyConfig` (YAML).
  - `engine.BacktestResult` dataclass: `config`, `vols: dict[str, VolEstimate]`, `average_positions: pd.DataFrame`, `forecasts: pd.DataFrame | None`, `positions: pd.DataFrame` (before buffering), `traded_positions: pd.DataFrame` (after position management), `instrument_returns: pd.DataFrame`, `portfolio_returns: pd.Series`, `stats: dict[str, dict[str, float]]` (per instrument + `"aggregate"`, natural frequency). Columns are instrument codes.
  - `engine.run_backtest(config: StrategyConfig, repo: MarketDataRepository) -> BacktestResult`; checks every instrument exists in `repo.catalogue()` (`ValueError` listing available codes); multiplier/cost from catalogue unless overridden; FX = `align_to_index(repo.fx_rate(instrument.currency), price_index)`; no `dropna` on prices; carry loaded only when a rule `needs_carry`. **Every per-instrument calculation (vol, sizing, forecasts, buffering, returns) runs on that instrument's own working index and never on another instrument's dates.** The working index is whatever the original's pandas alignment produces for that instrument: the price index, or — when a carry rule is used — the union of the price and carry indexes. It arises naturally when carry-based series (on the carry calendar) are combined with price-based series; do not force everything onto the price index, and do not reindex positions before computing returns. The golden fixtures for recipes 10–11 are on this union (e.g. 10 449 rows for `sp500` vs 10 188 price dates). Result frames are assembled afterwards on the union of all instruments' indexes; shifting or differencing a column of that cross-instrument frame would mix calendars.
  - Repository contract tests (`tests/unit/test_repository_contract.py`) are parametrised over `ParquetRepository` and `FakeRepository`: index names (`date`/`datetime`), column names, dtypes, the USD FX placeholder aligned with `align_to_index`, and `KeyError` on unknown codes.

- [ ] **Step 1: Write failing tests**

```python
def test_config_errors_are_helpful(tmp_path):
    with pytest.raises(ValidationError, match="ewmac"):            # lists valid rule names
        StrategyConfig(name="x", capital=1e6, risk_target=0.2, instruments={"US10": {"weight": 1}},
                       rules=[{"rule": "ewmacc", "fast_span": 16}])
    with pytest.raises(ValidationError, match="rules"):
        StrategyConfig(name="x", capital=1e6, risk_target=0.2, instruments={"US10": {"weight": 1}})
    with pytest.raises(ValidationError, match="weight"):
        StrategyConfig(name="x", capital=1e6, risk_target=0.2, instruments={"US10": {"weight": -1}},
                       forecast_mode="none")

def test_unknown_instrument(fake_repo):
    cfg = StrategyConfig(name="x", capital=1e6, risk_target=0.2, instruments={"NOPE": {"weight": 1}}, forecast_mode="none")
    with pytest.raises(ValueError, match="available"):
        run_backtest(cfg, fake_repo)

NONE_CFG = dict(name="t", capital=1e6, risk_target=0.2, idm=1.0, forecast_mode="none",
                instruments={"AAA": {"weight": 0.5}, "BBB": {"weight": 0.5}})

def test_engine_none_mode_positions_equal_average(fake_repo):
    r = run_backtest(StrategyConfig(**NONE_CFG), fake_repo)
    pd.testing.assert_frame_equal(r.traded_positions, r.average_positions)

def test_engine_union_calendar_and_fx(fake_repo):
    r = run_backtest(StrategyConfig(**NONE_CFG, costs_enabled=False), fake_repo)
    rets = r.instrument_returns
    assert r.portfolio_returns.index.equals(rets.dropna(how="all").index)
    only_a = rets["AAA"].notna() & rets["BBB"].isna()
    assert only_a.any()
    pd.testing.assert_series_equal(r.portfolio_returns[only_a], rets["AAA"][only_a], check_names=False)
    b = fake_repo.daily_prices("BBB")
    expected_b = perc_returns(r.traded_positions["BBB"].reindex(b.index), b["adjusted"],
                              fake_repo.fx_rate("EUR").reindex(b.index).ffill(), 5, 1e6)
    pd.testing.assert_series_equal(rets["BBB"].dropna(), expected_b.dropna(), check_names=False)

def test_engine_leading_nans(fake_repo):
    r = run_backtest(StrategyConfig(**NONE_CFG), fake_repo)
    assert r.positions.iloc[0].isna().all()
    assert not r.portfolio_returns.isna().any()

def test_costs_disabled_equals_gross(fake_repo):
    r = run_backtest(StrategyConfig(**NONE_CFG, costs_enabled=False), fake_repo)
    a = fake_repo.daily_prices("AAA")
    gross = perc_returns(r.traded_positions["AAA"].reindex(a.index), a["adjusted"], pd.Series(1.0, a.index), 10, 1e6)
    pd.testing.assert_series_equal(r.instrument_returns["AAA"].dropna(), gross.dropna(), check_names=False)
```

`FakeRepository` (in `tests/fakes.py`, fixture `fake_repo` in `tests/conftest.py`): `AAA` (USD, multiplier 10) on 300 business days from 2020-01-01; `BBB` (EUR, multiplier 5) on the same days shifted by one business day; random-walk prices (seed 4), `current == adjusted`; EUR rate series = 1.1 on every other `BBB` date; a catalogue with these two rows. Note `capital` passed to `perc_returns` is the **full** capital (weights enter through the average position).

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** `models.py`, `engine.py`, `tests/fakes.py`. **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(backtest): add strategy config and backtest engine`.

### Task 7: Chapter recipes 1–11 and regression tests

**Files:**
- Create: `src/afts3/chapters.py`, `examples/configs/ch04_portfolio_buy_and_hold.yaml`, `ch05_trend_filter_long_only.yaml`, `ch06_trend_filter_long_short.yaml`, `ch07_trend_forecast.yaml`, `ch08_fast_trend_buffering.yaml`, `ch09_multiple_trend.yaml`, `ch10_carry.yaml`, `ch11_trend_and_carry.yaml`, `tests/regression/test_recipes_ch01_11.py`, `tests/unit/test_chapters.py`
- Modify: `tools/golden/harnesses.py` (add variant `10@BUG-004`, `11@BUG-004`), `tests/fixtures/golden/` (generated), `tests/traceability/test_chapter_map.py` (add `test_ported_files_have_recipes`)

**Interfaces:**
- Consumes: Tasks 1–6; `load_golden` (M0).
- Produces:
  - `chapters.ChapterResult` dataclass: `outputs: dict[str, pd.Series | pd.DataFrame]`, `stats: dict[str, dict[str, float]]`, `backtest: BacktestResult | None`.
  - `chapters.Recipe` dataclass: `id: str`, `title: str`, `afts_chapter: int | None`, `original_files: tuple[str, ...]`, `config: Path | None`, `runner: Callable[[MarketDataRepository], ChapterResult] | None`.
  - `chapters.RECIPES: dict[str, Recipe]` with ids `"1"`–`"11"`; `chapters.run_recipe(recipe_id: str, repo: MarketDataRepository | None = None) -> ChapterResult` (`KeyError` listing ids).
  - Runners for 1–3 (on `SP500_micro`, prices `dropna()` as the originals): 1 = one contract, capital = multiplier × current price, stats `"monthly"`; 2 = `fixed_vol` sizing, capital 100 000, τ 0.2, stats `"daily"`, `"monthly"`, `"extra": {instrument_risk, minimum_capital}`; 3 = `blended_vol` sizing, same capital/τ, stats `"daily"`, `"extra": {minimum_capital, turnover}` with `turnover = annual_turnover(position, average_position=position)` (as the original `chapter3.py` `__main__`). Output names = the golden names of M0 Task 3 (recipe 8 additionally has `forecast__<orig>`).
  - Recipes 4–11: YAML configs; `ChapterResult.outputs` derived from `BacktestResult` with the golden naming (`vol__<orig>`, `average_position__<orig>`, `position__<orig>`, `buffered_position__<orig>`, `forecast__<orig>`, `perc_return__<orig>`, `perc_return_agg`) via `ORIGINAL_CODES = {"SP500_micro": "sp500", "US10": "us10", "GAS_US": "gas"}`; `ChapterResult.stats` keys are renamed the same way (`"sp500"`, `"us10"`, `"gas"`, `"aggregate"`). `position__<orig>` = `BacktestResult.positions`, `buffered_position__<orig>` = `traded_positions` (recipes with buffering only).
  - Config specifics: 4 `forecast_mode: none`, `costs_enabled: false`, instruments `SP500_micro`, `US10` weights 0.5, `idm 1.5`, capital 1 000 000; 5/6 trend filter modes; 7 `rules: [{rule: ewmac, fast_span: 64}]`, `fdm: 1.0`; 8 `[{rule: ewmac, fast_span: 16}]`, `fdm: 1.0`, buffering; 9 spans 16/32/64, `fdm_table: trend`, buffering; 10 carry spans 5/20/60/120, `fdm_table: carry`, `GAS_US` + `SP500_micro`, capital 2 000 000; 11 the spec §6 example. `US10` cost override `5` in 5–9; `SP500_micro` 0.875, `GAS_US` 15.3 (catalogue defaults).

- [ ] **Step 1: Write failing tests**

```python
RECIPES_MATCHING_ORIGINAL = ["1", "2", "3", "4", "5", "6", "7", "8", "9"]
RECIPES_WITH_FIX = {"10": "10@BUG-004", "11": "11@BUG-004"}

@pytest.mark.regression
@pytest.mark.parametrize("rid", RECIPES_MATCHING_ORIGINAL)
def test_recipe_matches_original(rid):
    assert_matches_golden(run_recipe(rid), load_golden(rid), skip_stats={"quant_ratio_lower"})   # BUG-001

@pytest.mark.regression
@pytest.mark.parametrize("rid,fixed", RECIPES_WITH_FIX.items())
def test_recipe_matches_fixed_original(rid, fixed):
    result = run_recipe(rid)
    assert_matches_golden(result, load_golden(fixed), skip_stats={"quant_ratio_lower"})
    assert not np.allclose(result.outputs["forecast__gas"].dropna(),
                           load_golden(rid).series("forecast__gas").dropna())      # the fix changes results

def test_unknown_recipe_id():
    with pytest.raises(KeyError, match="'11'"):
        run_recipe("99")
```

`assert_matches_golden(result, golden, skip_stats, rtol=1e-9, atol=1e-12)` (in `tests/golden.py`): every golden output name exists in `result.outputs` and matches on the golden's index (`check_freq=False`, `check_names=False`); every golden stat except `skip_stats` matches.

- [ ] **Step 2:** add harness variants: `10@BUG-004` and `11@BUG-004` run the original recipe with `chapter10.calculate_smoothed_carry` monkeypatched to `ewm(span=span)`; `meta.workarounds = ["BUG-004 fix applied"]`. Run `uv run python tools/make_golden.py 10@BUG-004 11@BUG-004`.
- [ ] **Step 3: Run** regression tests → FAIL (no recipes).
- [ ] **Step 4: Implement** `chapters.py` and the YAML configs.
- [ ] **Step 5: Run** `uv run pytest -m regression -q` → PASS. If a recipe differs beyond tolerance, compare intermediate outputs in order (vol → average position → forecast → position → returns) to localise; a genuine original defect becomes a bug-log entry and a harness variant, never a loosened tolerance without a note in the test.
- [ ] **Step 6: Commit** `feat(chapters): add recipes for chapters 1-11 with golden-master regression tests`.

### Task 8: CLI and reporting

**Files:**
- Create: `src/afts3/reporting/__init__.py`, `reporting/plots.py`, `reporting/report.py`, `tests/integration/test_cli_smoke.py`
- Modify: `src/afts3/cli.py`

**Interfaces:**
- Consumes: `run_recipe`, `RECIPES`, `run_backtest`, `load_config`, `ParquetRepository`.
- Produces:
  - `report.stats_table(stats: dict[str, dict[str, float]]) -> pd.DataFrame` (rows = series, columns = stat names).
  - `plots.plot_equity(returns: pd.Series | pd.DataFrame) -> matplotlib.figure.Figure` (cumulative sum of % returns), `plots.plot_drawdown(returns: pd.Series) -> Figure`.
  - `report.write_report(result: ChapterResult, out_dir: Path, title: str) -> Path` writes `report.md` (title, config/recipe, stats table as Markdown), `equity.png`, `drawdown.png`, `returns.parquet`; returns the `report.md` path. Uses `matplotlib.figure.Figure` directly (no pyplot backend selection).
  - CLI: `afts3 chapters` (table: id, title, AFTS chapter, original files); `afts3 chapter <id> [--out DIR]` (default `outputs/chapter-<id>/`); `afts3 backtest <config.yaml> [--out DIR]`; exit codes 0 success, 2 user error (unknown id/config error, message on stderr).

- [ ] **Step 1: Write failing tests**

```python
@pytest.mark.integration
def test_chapters_lists_ids(capsys):
    assert main(["chapters"]) == 0
    out = capsys.readouterr().out
    assert all(f" {i} " in out for i in ["1", "4", "11"]) and "chapter11.py" in out

@pytest.mark.integration
def test_chapter_writes_report(tmp_path):
    assert main(["chapter", "11", "--out", str(tmp_path)]) == 0
    assert {"report.md", "equity.png", "drawdown.png", "returns.parquet"} <= {p.name for p in tmp_path.iterdir()}
    assert "sharpe_ratio" in (tmp_path / "report.md").read_text()

@pytest.mark.integration
def test_backtest_from_config(tmp_path):
    assert main(["backtest", "examples/configs/ch09_multiple_trend.yaml", "--out", str(tmp_path)]) == 0

@pytest.mark.integration
def test_unknown_chapter_id(capsys):
    assert main(["chapter", "99"]) == 2
    assert "valid ids" in capsys.readouterr().err
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** `uv run pytest -m integration -q` → PASS; manual check `uv run afts3 chapter 11` creates `outputs/chapter-11/report.md`.
- [ ] **Step 5: Commit** `feat(cli): add chapters, chapter and backtest commands with reports`.

### Task 9: Chapter map and bug log for chapter1–chapter11

**Files:**
- Modify: `docs/chapter-map.md`, `docs/bug-log.md`

**Interfaces:**
- Consumes: M0 chapter-map format and tests; all M1 modules.

- [ ] **Step 1:** For each of `chapter1.py` … `chapter11.py`, add a section mapping **every** top-level `def`/`class` (e.g. `chapter3.standardDeviation → afts3.risk.volatility.VolEstimate | replaced | pd.Series subclass replaced by frozen dataclass (spec §5)`; `chapter4.get_data_dict → afts3.data.parquet.ParquetRepository.daily_prices | replaced | …`; `chapter4.calculate_perc_returns_for_dict → afts3.backtest.engine.run_backtest | merged | dict loops live in the engine`; `chapter10._month_from_contract_series → afts3.forecasts.rules.carry.contract_year_fraction | merged`). Remove those files from "Not yet ported". Add a reverse index for the new modules.
- [ ] **Step 2: Run** `uv run pytest tests/traceability -q` → PASS (1 strict xfail remains).
- [ ] **Step 2b:** Make `tests/traceability/chapter_map.py` raise `ValueError` (naming the file section and row) on a malformed table row inside a ported section, with a unit test.
- [ ] **Step 3:** Bug log: confirm statuses (BUG-001, -002 fixed; BUG-004 fixed for ch10; BUG-009 fixed in the recipe-3 runner; NOTE-001 kept; MIG-001 updated with the migrations actually made in M1). Correct BUG-002's "Effect on results": the original's in-place mutation does change aggregate stats when `calculate_stats` is called before `aggregate_returns` (e.g. the original chapter7 printout). Document in the chapter map that recipe 2's `monthly` stats are computed at monthly frequency deliberately (the original passes `MONTH` to `print`, not to `calculate_stats`). Fill "Effect on results" for BUG-004 with recipe 10/11 Sharpe before/after from the two fixtures' `stats.json`.
- [ ] **Step 4: Commit** `docs: map chapters 1-11 and update bug log`.

### Task 10: Book Part I — Measuring returns and risk

**Files:**
- Create: `book/01_1_returns_and_statistics`, `01_2_buy_and_hold_one_contract`, `01_3_fixed_risk_targeting`, `01_4_variable_volatility`, `01_5_position_sizing_and_minimum_capital` (each `.py` + `.ipynb`) and solutions; Modify: `book/README.md`, `book/glossary.md` (create if absent)

**Interfaces:**
- Consumes: `afts3.analytics.stats`, `afts3.risk.*`, `afts3.chapters.run_recipe` (`"1"`, `"2"`, `"3"`), `ParquetRepository`; `_checks`, `_helpers`.

Each notebook follows the spec §10.2 template, with exercises checked against the library:
- 01.1: % returns, annualising (√256), Sharpe, skew, tail ratios (why fat tails matter), drawdowns; exercise: compute Sharpe and max drawdown by hand for `SP500_micro` buy-and-hold monthly returns → `check_close` vs `calculate_stats`.
- 01.2: holding one contract, notional capital, why monthly stats; exercise: reproduce recipe 1's monthly Sharpe.
- 01.3: risk target τ, the formula `N = capital × τ / (multiplier × price × FX × σ)` derived in words; exercise: position for capital 100 000, τ 0.2 on the last date → vs `position_fixed_risk`.
- 01.4: why vol changes; EWMA (span 32) and blending with the 10-year average (derivation of EWMA weights); exercise: implement `blended_vol` with pandas and match the library.
- 01.5: minimum capital (derive the 4-contract rule), turnover; exercise: minimum capital for `SP500_micro` and `US10` with τ 0.2; discuss micro contracts for retail accounts.

- [ ] **Step 1:** Write notebooks and solutions (jupytext `.py` → `.ipynb`). **Step 2: Run** `uv run pytest --nbmake book/01_* book/solutions/01_*` → PASS. **Step 3:** update book index and glossary terms. **Step 4: Commit** `docs(book): add Part I notebooks`.

### Task 11: Book Part III — Trend following

**Files:**
- Create: `book/03_1_trend_filter_long_only`, `03_2_trading_costs`, `03_3_long_short_trend`, `03_4_forecasts_scaling_capping`, `03_5_buffering`, `03_6_multiple_speeds_and_fdm` (+ solutions); Modify: `book/README.md`, `book/glossary.md`

**Interfaces:**
- Consumes: `afts3.forecasts.*`, `afts3.trading.*`, `run_recipe("5")`…`("9")`, `load_config`, `run_backtest`.

- 03.1: moving averages, EWMAC 16/64, long-only filter; exercise: count days the filter is long for `SP500_micro`.
- 03.2: spread + commission, cost per contract, costs in SR units, vol-deflated history and its look-ahead (NOTE-001); exercise: annual cost drag of recipe 5 = gross − net mean return.
- 03.3: shorting futures; long/short filter; compare recipe 5 vs 6 stats.
- 03.4: forecast = risk-adjusted EWMAC × scalar, why average |forecast| = 10, capping at 20; exercise: estimate a forecast scalar from data (mean |raw forecast|) and compare with 4.1 for span 16.
- 03.5: trading less with a no-trade zone; exercise: implement `buffer_position` loop and match; compare turnover with/without buffering (recipe 8 vs a config copy with `method: none`).
- 03.6: diversifying across speeds, correlation of forecasts, FDM derivation `1/sqrt(wᵀρw)`; exercise: compute the FDM for spans 16/32/64 from the forecast correlation matrix and compare with the table value 1.08.

- [ ] **Step 1:** Write notebooks and solutions. **Step 2: Run** `uv run pytest --nbmake book/03_* book/solutions/03_*` → PASS. **Step 3:** index + glossary. **Step 4: Commit** `docs(book): add Part III notebooks`.

### Task 12: Book Part IV (04.1–04.2) — Carry and combining

**Files:**
- Create: `book/04_1_futures_curves_and_carry`, `04_2_combining_trend_and_carry` (+ solutions); Modify: `book/README.md`, `book/glossary.md`

**Interfaces:**
- Consumes: `afts3.forecasts.rules.carry`, `run_recipe("10")`, `run_recipe("11")`.

- 04.1: contango/backwardation, price vs carry contract, annualising carry (derive the year-fraction formula), vol-adjusting, smoothing (and BUG-004: what `span` vs `com` means — show both curves); exercise: annualised carry for `GAS_US` on a chosen date by hand.
- 04.2: combining rule forecasts, forecast weights, FDM from the combined table; compare recipe 11 with 9 and 10 (Sharpe, drawdown, correlation of returns).

- [ ] **Step 1:** Write notebooks and solutions. **Step 2: Run** `uv run pytest --nbmake book/04_* book/solutions/04_*` → PASS. **Step 3:** index + glossary. **Step 4: Commit** `docs(book): add Part IV carry notebooks`.

---

## Milestone exit

- [ ] `uv run pytest -q` (unit + traceability), `uv run pytest -m regression -q`, `uv run pytest -m integration -q`, `uv run pytest --nbmake book book/solutions` all pass; `uv run ruff check src tests` clean.
- [ ] Whole-branch review (superpowers:requesting-code-review) before starting M2's plan.
