# AFTS3 M5 — Hourly Event Simulator and Mean Reversion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** port `chapter26.py` and `chapter27.py` into `afts3`: an hourly event-driven simulator (market and limit orders, tick rounding, fills, P&L from trades), the fast mean-reversion strategy and its overlay variant, recipes `26` and `27` with golden-master regression tests, and book notebooks 07.1–07.3.

**Architecture:** the maths (equilibrium, price volatility, forecast, limit price, overlays) are pure functions in `afts3.forecasts.rules.mean_reversion`. `afts3.backtest.event` is a generic simulator (`orders`, `fills`, `simulator`: loop over bars, call an order function) plus one strategy module (`mean_reversion`) and `pnl`, which turns trades into returns with the existing `perc_returns_with_costs`. Daily inputs are stamped one day later, so a bar never sees its own day's row (BUG-028). Recipes are Python runners (spec §9.5): no YAML config.

**Tech Stack:** unchanged (Python ≥ 3.12, pandas ≥ 3.1, numpy, scipy, pydantic ≥ 2, pyarrow, matplotlib; jupytext + nbmake for the book).

**Spec:** [`docs/spec/spec-afts3.md`](../../spec/spec-afts3.md) (FR-06, FR-13, §3.2–3.4, §5, §8, §9, §10.2–10.3 Part VII, §13 C8); roadmap [`plan-afts3.md`](plan-afts3.md); handover [`HANDOVER.md`](../../handover/HANDOVER.md) §5.

Date: 2026-11-26. Status: **approved by the owner (2026-11-26) and executed — M5 complete (2026-11-26)**; see the git log `211de39..` and `docs/handover/HANDOVER.md`. Reviews added to the plan: NOTE-026 (the time of day of a daily price varies, so the plan's "last price of the day" was an overclaim), the coincidence check of BUG-030 after the cap filter, validation of the final vol and the FX series, the time-zone guard in `align_to_index` (mixed zones raised no error and looked ahead) and NOTE-023 for chapter 27 (marketable limit fills explain most of the unfiltered loss).

## What the originals do (measured 2026-11-26 on the original code, pandas 2, capital $100 000)

Neither script runs as written (BUG-027, BUG-003, MIG-001). With harness-side workarounds only, `chapter26.py` takes 4.5 s for SP500_micro. Net return is the sum of returns on fixed capital (1.00 = 100% of capital); Sharpe ratio from monthly returns.

| Run | SP500_micro trades | Net | SR | US10 net / SR | US2 net / SR |
|---|---|---|---|---|---|
| ch26 as written | 9 371 | −1.279 | −1.03 | −2.466 / −1.82 | −1.412 / −1.28 |
| ch26, BUG-028 fixed | 8 721 | −2.081 | −1.55 | −3.199 / −2.06 | −1.867 / −1.44 |
| ch27 as written | 16 480 | −11.553 | −2.14 | −21.179 / −2.62 | crashes (BUG-030) |
| ch27, BUG-028 fixed | 16 230 | −14.247 | −2.23 | −26.489 / −2.56 | crashes (BUG-030) |
| ch27, BUG-028 and BUG-029 fixed | 3 129 | −0.586 | −0.61 | −0.742 / −1.05 | −0.604 / −0.88 (and BUG-030) |

**Every version loses money on this data**, with and without the fixes. Likely contributors, to be presented as such: fills are tested only against hourly prices, so a limit order fills only when the market is still beyond it at the next price; before March 2018 there are only a few prices per day. The numbers are evidence for the bug log, not numbers to type into notebooks. A scratch replica of the original loop with the series pre-aligned reproduced it exactly (9 371 and 16 480 trades, same P&L) and is far faster than the original's per-bar boolean index lookups; the port measures its own run time (target < 3 s per recipe).

## Global Constraints

- Branch `develop`; never commit to `main`. Commit trailer exactly `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never amend, squash, rebase, stash or force.
- Runtime deps unchanged (NFR-01). black/isort/ruff at 88 columns on `src tests tools`; `uv run pytest -q` and `uv run pytest -m regression -q` green after every task; full unit + regression run under 3 minutes (NFR-06).
- Every module derived from original code starts with exactly: `Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.`
- Every public function/method has type hints and a docstring line `AFTS: ch26 · original: chapter26.<function>` (ch27 likewise; or `AFTS: new`).
- Layering (`tests/traceability/test_layers.py`, unchanged): `forecasts` never imports `trading`, `backtest` or `data`; only `backtest.engine`, `chapters`, `cli` and notebooks touch a repository, so `backtest.event` receives plain series and frames.
- pandas-3 rules (spec §7): named `ewm` parameters, `align_to_index` for sparse alignment, never `reindex(...).ffill()`.
- Golden fixtures come only from `uv run python tools/make_golden.py <ids…>`; never edited by hand; existing fixtures are not regenerated; every new id joins `ALL_RECIPES`. New ids: `26`, `26@BUG-028`, `27`, `27@BUG-028`, `27@BUG-028+BUG-029`.
- **Recipe settings** (verbatim from both `__main__` blocks; the originals run `sp500` only and the recipes do the same; the other rows are in their dicts and the port keeps them for experiments):

  | Code | Multiplier | Weight | Commission | Spread | Tick size |
  |---|---|---|---|---|---|
  | SP500_micro | 5 | 0.5 | 0.6 | 0.25 | 0.25 |
  | US10 | 1000 | 0.5 | 1.51 | 1/64 | 1/64 |
  | US2 | 2000 | 0.3333 | 1.51 | (1/8) × (1/32) | (1/8) × (1/32) |

  All: capital 100 000, risk target 0.2, IDM 1.4, default blended vol. `FORECAST_SCALAR` 9.3, `AVG_ABS_FORECAST` 10, cap ±20. Overlay (`27`): sign of the capped EWMAC(16, 64) forecast and `vol_attenuation` of the vol series.
- **Harness workarounds** (record in `meta.workarounds`): `26*` and `27*` — hourly CSVs read with `%Y-%m-%d %H:%M:%S` (BUG-027), hourly DataFrame squeezed to a Series (MIG-001). `27*` — `current_prices=` and `current_price=` kwargs dropped (BUG-003), `ewmac_dict` and `atten_dict` set on the module (globals defined only in `__main__`).
- **Bug-log decisions** (log each in `docs/bug-log.md`, summary row and detailed entry, *before* the code that resolves it; verify every line number with `grep -n`):

  | ID | Location | Finding | Resolution |
  |---|---|---|---|
  | BUG-003 (extend) | `chapter27.py:263` (argument of `calculate_position_series_given_variable_risk_for_dict`), `chapter27.py:48` (`calculate_forecast_for_ewmac`) | `current_prices=` / `current_price=` passed to functions without that parameter: `TypeError` | fixed (port has no such argument; harness drops them) |
  | BUG-006 (extend) | `chapter26.py:471` | `ewm(5)`: `com` 5 (span 11) or span 5? Mean uncapped \|forecast\| with the scalar 9.3, as the original reads its data: `com=5` 11.0 / 10.0 / 10.2 (sp500 / us10 / us2), `span=5` 6.6 / 6.0 / 6.2, so 9.3 fits `com=5` and 10. With BUG-028 fixed: 13.2 / 12.0 / 12.3 against (daily row lagged one day) 9.4 / 8.5 / 8.9. All lie in [5, 20], so the pre-registered scale test does not adopt the change. pysystemtrade has no mean-reversion system on its develop branch to compare with | open, `com=5` kept (`com` is a parameter of `equilibrium`) |
  | BUG-027 | `chapter26.py:47` (`pd_readcsv`, `chapter1.py`), used by `chapter27.py` | dates parsed with `%Y-%m-%d`: every `*_hourly.csv` raises `ValueError`, so neither script runs | fixed (the port reads Parquet); harness workaround |
  | BUG-028 | `chapter26.py:467-490` (`calculate_equilibrium`, `calculate_sigma_p`), `:295-297` (lookup of the average position); `chapter27.py:180-190` | daily rows are stamped at midnight but hold a price from *later that day*, at a time of day that changes over the sample (NOTE-026: e.g. sp500 about 17:00 in 2016, 04:00 in 2019, the last hourly price in 2021–22), so hourly bars of day *t* use a price, vol, average position, EWMAC and attenuation that were not known yet: look-ahead. Counting a daily row as known from the next midnight is causal whatever its time of day. Intent is clear: the code reads everything strictly *before* the bar | fixed: daily values count as known from the next midnight (`known_next_day`). sp500 recipe 26: net −1.279 → −2.081, SR −1.03 → −1.55 |
  | BUG-029 | `chapter27.py:112-176` | with the forecast zeroed (trend and mean reversion disagree) limit orders are still posted on both sides, so the strategy opens positions **against** the trend and closes them with a market order on the next bar (sp500: 6 686 such closing market orders against 16 480 trades): the "safer" strategy loses 11.6 times its capital. Intent is clear: the same function closes any position against the trend | fixed: an order whose resulting position would be opposite to the trend sign is not posted. sp500: net −14.247 → −0.586 (both with BUG-028 fixed) |
  | BUG-030 | `chapter26.py:350-393`, `:514-536`; `chapter27.py:143-176` | when the tick is coarse against the spacing of the levels, the buy and sell limit round to the same price, both fill and `fill_list_of_orders` raises "Impossible…" (us2 overlay, 2020-10-12 18:00, both at 108.93359375; 314 such bars in all) | fixed: limits that coincide or cross after rounding are not posted. No effect on the recipes (0 such bars for sp500) |
  | BUG-031 | `chapter26.py:585-597` (`fill_limit_order`), `:364` | a NaN limit price compares False both ways, so the order fills at NaN; a NaN forecast dies in `int(np.round(nan))` with an unrelated message | fixed: a limit order needs a finite price (`ValueError`), and a bar with a non-finite input posts no orders. No effect on the recipes |
  | NOTE-001 (extend) | `chapter26.py:600-630` | commission deflated by the final vol | kept |
  | NOTE-020 | `chapter26.py:271-310` | at bar *t* the "current" price is the previous bar's; orders decided on it are filled at the next iteration at price *t* but stamped with the bar after. Only the stamp is late (month buckets, cost deflator); the last bar is never used | kept |
  | NOTE-021 | `chapter26.py:600-630` | P&L exists only on trade dates, marked at trade prices: the first trade's commission is never charged (NaN), the position after the last trade is never marked, `Natural` statistics treat a trade as a business day; percentages are of fixed capital, so losses can exceed 100% | kept; monthly statistics only; taught |
  | NOTE-022 | `chapter26.py:562-582` | market orders pay the whole bid-ask spread from the hourly price, not half of it (sp500 recipe 26: 0.14 of capital in total) | kept (conservative) |
  | NOTE-023 | `chapter26.py:585-597` | a limit order already beyond the market when posted fills at its limit, worse than the market price (as written, 803 of sp500's fills; 0.26 of capital; SR −1.03 → −0.82 if filled at the market price). Limits are tested once per bar against the hourly price, so intra-bar touches are missed | kept (conservative) |
  | NOTE-024 | `data/prices/daily` | SP500_micro and US10 daily data end on 2022-09-30, hourly data on 2022-11-03: the equilibrium freezes for the last month (65 trades for sp500 as written). Before 2018-03 hourly data is sparse (median few prices per day) | kept |
  | NOTE-025 | `chapter26.py:342-345` | limits are dropped beyond ±20 only for the *current* forecast, so a fill can take the position one contract past the cap (34 fills for sp500 as written) | kept |
  | NOTE-026 | `data/prices/daily`, `data/prices/hourly` | the time of day a daily price represents is not constant and differs by instrument (found in the Task 1 review; table in the bug log) | kept (data) ; the look-ahead of BUG-028 is therefore smaller in 2018–2020 for sp500 than in 2021–22 |
  | MIG-001 (extend) | `chapter26.py:274` | `float()` of a one-element array (`TypeError` under numpy ≥ 2.x) | done: hourly prices are a Series |

## Review Focus

- **A daily row used on its own date** (weekend bars, the first bar after midnight, a Sunday evening session): never; Sunday's bars use Friday's row — Task 2 `test_known_next_day_*`, Task 4 `test_changing_a_day_does_not_change_that_days_orders`.
- **A non-finite or non-positive input** (warm-up, data gap, zero vol, negative current price giving a negative price vol, zero average position): that bar posts no limit order with a non-finite price and no order from a non-finite forecast; the position is held; nothing fills at NaN — Task 3 `test_limit_order_needs_finite_price`, Task 4 `test_no_orders_without_valid_inputs`.
- **Hourly prices with NaN rows, duplicates or unsorted stamps**: a NaN bar is skipped and pending orders wait for the next price; duplicates or unsorted stamps raise `ValueError` — Task 3.
- **Nothing to trade** (fewer than two bars, no overlap with daily data, no fill at all): empty trades and returns with the right index types, no exception — Tasks 3 and 4.
- **A tick coarser than the level spacing**: no posted limits, the market-order rule still works — Task 4 `test_coinciding_limits_are_not_posted`.

---

### Task 1: Golden masters and bug-log evidence

**Files:**
- Modify: `tools/golden/harnesses.py`, `tools/make_golden.py`, `docs/bug-log.md`, `tests/unit/test_make_golden.py` (only if it pins the id list)
- Create (generated): `tests/fixtures/golden/26/`, `26@BUG-028/`, `27/`, `27@BUG-028/`, `27@BUG-028+BUG-029/`

**Interfaces:**
- Produces harness outputs, code `sp500`: `equilibrium__sp500`, `price_vol__sp500` (hourly, `calculate_equilibrium` / `calculate_sigma_p`), `forecast__sp500` (`generate_mr_forecast_series_for_instrument`), `average_position__sp500` (daily, never shifted), `trade_qty__sp500`, `trade_price__sp500`, `position__sp500` (cumulative quantity), `perc_return__sp500` (all four on fill dates); `27*` add `trend_forecast__sp500` and `attenuation__sp500` (daily, never shifted). Stats group `monthly` (`calculate_stats(..., MONTH)` of `perc_return__sp500`).

- [ ] **Step 1: Read** `legacy/afts_original/chapter26.py`, `chapter27.py`, `chapter13.py` (`get_attenuation`), `correlation_estimate.get_row_of_series_before_date`, and the chapter 25 harness.
- [ ] **Step 2: Harnesses** — one `_mean_reversion(overlays: bool, causal: bool, trend_filtered: bool)` calling the original functions (never a rewrite of the loop). `causal` (BUG-028): patch `chapter26.calculate_equilibrium` and `calculate_sigma_p` so that the daily series is stamped one calendar day later before the original reindex, and pass the average position, `ewmac_dict` and `atten_dict` one calendar day later; cost deflation keeps the unshifted vol. `trend_filtered` (BUG-029): wrap `chapter27.calculate_orders_given_forecast_and_positions_and_overlay` to drop limit orders with `position + qty != 0` and `sign(position + qty) != ewmac_sign`.
- [ ] **Step 3: Run** `uv run python tools/make_golden.py 26 26@BUG-028 27 27@BUG-028 27@BUG-028+BUG-029` → five folders; `git status` shows no existing fixture changed. Check trades: 9 371, 8 721, 16 480, 16 230, 3 129 and sums of `perc_return__sp500` −1.279, −2.081, −11.553, −14.247, −0.586 (±0.001); a difference is reported, not adjusted.
- [ ] **Step 4: Bug log** — every row of the decisions table; "Fix location" of entries resolved later names this plan's module and test. Status `confirmed` until the fix lands (Tasks 2–5 switch to `fixed`). Re-measure each number with a scratch script on the original (not committed) and write the measured value and how it was measured.
- [ ] **Step 5: Run** `uv run pytest -q` and linters → PASS. **Step 6: Commit** `test(golden): chapter 26 and 27 golden masters; bug log BUG-027..031, NOTE-020..025`.

### Task 2: Mean-reversion maths

**Files:**
- Create: `src/afts3/forecasts/rules/mean_reversion.py`, `tests/unit/test_mean_reversion.py`
- Modify: `src/afts3/timeseries.py`, `tests/unit/test_timeseries.py`, `docs/bug-log.md`

**Interfaces (exact):**
- `afts3.timeseries.known_next_day(daily: pd.Series) -> pd.Series` — same values, every stamp one calendar day later (a value for day *t* is known from midnight of *t + 1*). `AFTS: new` citing BUG-028.
- `afts3.forecasts.rules.mean_reversion` (not registered: it is an hourly rule, not a daily pipeline rule; say so in the module docstring):
  - `MR_SCALAR = 9.3`, `EQUILIBRIUM_COM = 5.0`
  - `equilibrium(adjusted_daily: pd.Series, hourly_index: pd.DatetimeIndex, com: float = EQUILIBRIUM_COM) -> pd.Series` — `ewm(com=com).mean()`, `known_next_day`, `align_to_index`. Original `chapter26.calculate_equilibrium`.
  - `price_vol(vol: VolEstimate, hourly_index: pd.DatetimeIndex) -> pd.Series` — `vol.daily_price_terms()`, `known_next_day`, `align_to_index`. Original `calculate_sigma_p`.
  - `mr_forecast(price, equilibrium, price_vol, scalar: float = MR_SCALAR)` with `pd.Series | float` arguments, returns the same kind, uncapped. Original `mr_forecast_unclipped`.
  - `mr_forecast_series(hourly_price: pd.Series, equilibrium: pd.Series, price_vol: pd.Series, scalar: float = MR_SCALAR) -> pd.Series` — capped at ±20. Original `generate_mr_forecast_series_for_instrument`.
  - `optimal_position(forecast: float, average_position: float) -> float` — clip to ±20, × average position / 10. Original `optimal_position_given_unclipped_forecast`.
  - `limit_price(contracts: int, equilibrium: float, price_vol: float, average_position: float, attenuation: float = 1.0, scalar: float = MR_SCALAR) -> float` — the price at which the unclipped optimal position equals `contracts`: `equilibrium − contracts × 10 × price_vol / (scalar × attenuation × average_position)`; unrounded. Originals `get_limit_price_given_resulting_position` and `…_with_overlay`.
  - `apply_overlays(forecast: float, trend_sign: float, attenuation: float) -> float` — 0 if `np.sign(forecast) != trend_sign`, then × attenuation. Original: inline in `chapter27.required_orders_for_mr_system_with_overlays`.

- [ ] **Step 1: Write failing tests** — `test_known_next_day_shifts_stamps_not_values`; `test_known_next_day_weekend_uses_friday` (daily Thu, Fri, Mon; hourly Sun 22:00 and Mon 10:00 → both Friday's value; Tue 01:00 → Monday's); `test_equilibrium_hand_value` (prices 100, 112 with `com=5` → day 2 value 100 + 12 × 1/(1 + 5/6) = 106.5454…, first visible on day 3); `test_equilibrium_ignores_same_day_price` (changing day *t*'s price leaves every bar stamped on day ≤ *t* unchanged); `test_price_vol_hand_value` (annualised 0.16, price 400 → 4.0 from the next day); `test_mr_forecast_hand_value` (price 98, equilibrium 100, vol 4 → 4.65; Series in, Series out); `test_mr_forecast_series_caps`; `test_limit_price_inverts_optimal_position` (for contracts −3…3: `optimal_position(mr_forecast(limit_price(n, …), …), avg) == n` within the cap, with attenuation 1; and × attenuation 0.5 applied to the forecast); `test_limit_price_hand_value` (E 100, vol 4, avg 2, contracts 1 → 100 − 40/18.6); `test_apply_overlays` ((+6, +1, 0.5) → 3; (+6, −1, 0.5) → 0; (0, +1, 1) → 0; (6, 0, 1) → 0; (6, nan, 1) → 0); `test_equilibrium_nan_gap_keeps_last_value`.
- [ ] **Step 2: Run** `uv run pytest tests/unit/test_mean_reversion.py tests/unit/test_timeseries.py -q` → FAIL. **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run pytest -q` → PASS, linters. **Step 5: Commit** `feat(forecasts): hourly mean-reversion forecast, limit price and overlays (ch26-27, BUG-028)`.

### Task 3: Orders, fills and the simulator

**Files:**
- Create: `src/afts3/backtest/event/__init__.py`, `orders.py`, `fills.py`, `simulator.py`; `tests/unit/test_event_orders.py`, `tests/unit/test_event_simulator.py`
- Modify: `docs/bug-log.md` (BUG-031)

**Interfaces (exact):**
- `orders.py`: `class OrderType(Enum): MARKET, LIMIT`; `@dataclass(frozen=True) class Order: order_type: OrderType; qty: int; limit_price: float = nan` with properties `is_buy`, `is_sell`; `ValueError` for a LIMIT order without a finite `limit_price` or a non-integer `qty` (numpy integers accepted); `class ListOfOrders(list)` with `drop_buy_limits()`, `drop_sell_limits()`, `drop_signed_limit_orders(order_sign: int)` → new `ListOfOrders`, market orders always kept; `@dataclass(frozen=True) class Trade: qty: int; fill_date: pd.Timestamp; price: float` with `filled`, `unfilled` (`qty == 0`). (`price` is the original's `current_price`.)
- `fills.py`: `round_to_tick(price: float, tick_size: float) -> float` (`np.round(price / tick) × tick`); `fill_market_order(order, price, fill_date, spread) -> Trade` (buy at price + spread, sell at price − spread, NOTE-022); `fill_limit_order(order, price, fill_date) -> Trade` (buy fills if price ≤ limit, sell if price ≥ limit, always at the limit, NOTE-023); `fill_order(order, price, fill_date, spread)`; `fill_orders(orders: ListOfOrders, price, fill_date, spread) -> Trade` — at most one fill, `ValueError` naming the date and prices otherwise.
- `simulator.py`: `@dataclass(frozen=True) class Bar: date: pd.Timestamp; price: float; position: int; values: Mapping[str, float]`; `OrderFunction = Callable[[Bar], ListOfOrders]`; `simulate_trades(hourly_price: pd.Series, values: Mapping[str, pd.Series], order_function: OrderFunction, spread: float) -> list[Trade]` — for each stamp from the second on: price and every value are read strictly before the stamp (`values_before`, once per series, not per bar); NaN price → skip the bar, pending orders stay; fill pending orders at that price, stamped with the bar (NOTE-020); update the position; replace pending orders by `order_function(Bar(...))`. `ValueError` for an unsorted or duplicated hourly index or a negative/non-finite spread; fewer than two bars → `[]`.

- [ ] **Step 1: Write failing tests** — orders: `test_is_buy_is_sell`, `test_drop_buy_limits_keeps_markets_and_sells` (and sells), `test_limit_order_needs_finite_price`, `test_order_qty_must_be_integer`, `test_trade_filled`. Fills: `test_round_to_tick` ((100.13, 0.25) → 100.25; (100.12, 0.25) → 100.0); `test_market_order_pays_spread` (buy 2 at 100, spread 0.25 → 100.25; sell → 99.75); `test_limit_buy_fills_at_limit` (limit 99.5: price 99.0 → fill 99.5; price 99.5 → fill; price 99.75 → none) and the sell mirror; `test_fill_orders_rejects_two_fills`; `test_fill_orders_none_filled`. Simulator (toy order functions): `test_decision_fills_on_next_price` (prices 100, 101, 102, 103; buy 1 market on the first call only, spread 0 → one trade: price 101, stamped with the third bar); `test_position_is_passed_back`; `test_values_are_read_strictly_before`; `test_nan_price_keeps_pending_orders`; `test_unfilled_limit_lasts_one_bar`; `test_unsorted_or_duplicate_index_raises`; `test_fewer_than_two_bars_is_empty`; `test_bad_spread_raises`; `test_simulator_is_causal` (changing prices from bar *k* on leaves every trade stamped ≤ bar *k* unchanged).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** `uv run pytest -q` → PASS, linters. **Step 5: Commit** `feat(backtest): hourly event simulator - orders, fills, loop (ch26, BUG-031)`.

### Task 4: Mean-reversion strategy, P&L and recipe 26

**Files:**
- Create: `src/afts3/backtest/event/mean_reversion.py`, `src/afts3/backtest/event/pnl.py`, `tests/unit/test_event_mean_reversion.py`, `tests/regression/test_recipes_ch26_27.py`
- Modify: `src/afts3/chapters.py` (runner, docstring), `tests/unit/test_chapters.py`, `tests/integration/test_cli_smoke.py` (only if it lists ids), `docs/chapter-map.md`, `docs/bug-log.md`, `docs/spec/spec-afts3.md` (§3.2 layout: `event/mean_reversion.py`, `event/pnl.py`; FR-13 note: recipes are runners), `AGENTS.md` (one line on the event simulator)

**Interfaces (exact):**
- `event/mean_reversion.py`:
  - `@dataclass(frozen=True) class MeanReversionSettings: multiplier: float; commission: float; spread: float; tick_size: float; weight: float = 0.5; capital: float = 100_000; risk_target: float = 0.2; idm: float = 1.4` — `ValueError` naming the field unless multiplier, tick_size, weight, capital, risk_target, idm are finite and > 0 and commission, spread finite and ≥ 0.
  - `@dataclass(frozen=True, eq=False) class MeanReversionInputs: hourly_price, adjusted, current, fx, average_position: pd.Series; vol: VolEstimate; settings: MeanReversionSettings`.
  - `prepare_mean_reversion(daily: pd.DataFrame, hourly: pd.Series, fx: pd.Series, settings: MeanReversionSettings) -> MeanReversionInputs` — `blended_vol`, `average_position`, FX with `align_to_index`.
  - `mr_orders(bar: Bar, tick_size: float) -> ListOfOrders` — reads `bar.values["equilibrium"]`, `["price_vol"]`, `["average_position"]`; `int(np.round(optimal − position))`; beyond ±1 one market order; otherwise buy limit for `position + 1` and sell limit for `position − 1`, rounded to the tick; nothing when an input is non-finite, or `price_vol ≤ 0` or `average_position ≤ 0`; no limits when buy ≥ sell after rounding (BUG-030); forecast < −20 drops sell limits, > 20 buy limits. Originals `required_orders_for_mr_system`, `calculate_orders_given_forecast_and_positions`.
  - `@dataclass(frozen=True, eq=False) class EventResult: trades: pd.DataFrame; position: pd.Series; perc_return: pd.Series; equilibrium: pd.Series; price_vol: pd.Series; forecast: pd.Series; trend_forecast: pd.Series | None = None; attenuation: pd.Series | None = None` (`trend_forecast`, `attenuation` daily, unshifted).
  - `run_mean_reversion(inputs: MeanReversionInputs) -> EventResult` — values passed to the simulator: equilibrium, price_vol, `known_next_day(average_position.dropna())`.
- `event/pnl.py`: `trades_frame(trades: list[Trade]) -> pd.DataFrame` (index fill date, columns `qty` int64, `price` float64; empty list → empty frame with a `DatetimeIndex`); `perc_returns_from_trades(trades: pd.DataFrame, fx: pd.Series, multiplier: float, capital: float, vol: VolEstimate, commission: float) -> pd.Series` — position = cumulative quantity, price = trade prices, `perc_returns_with_costs` (NOTE-021); empty → empty float Series.
- `chapters.py`: `MEAN_REVERSION_SETTINGS: dict[str, MeanReversionSettings]` (the table in Global Constraints); `_mean_reversion_result(repo, code, …) -> ChapterResult` shared by both recipes, outputs named as Task 1's goldens, stats `{"monthly": calculate_stats(perc_return, Frequency.MONTH)}`; recipe `"26"`, title "Fast mean reversion", `original_files=("chapter26.py",)`.

- [ ] **Step 1: Failing tests** — `test_settings_validation` (parametrised per field: 0, −1, NaN, inf); `test_mr_orders_two_limits_hand_value` (position 0, price = E = 100, vol 4, avg 2, tick 0.25: buy 97.75, sell 102.25); `test_mr_orders_market_when_two_away` (price 92 → forecast 18.6, optimal 3.72 → market +4; position 3 → limits for 4 and 2); `test_forecast_beyond_cap_drops_limits` (position at the cap: only the reducing limit stays, both signs); `test_coinciding_limits_are_not_posted` (tick 10 → empty list; with a two-contract gap still a market order); `test_no_orders_without_valid_inputs` (each input NaN, ±inf, price_vol 0 and −1, average_position 0); `test_run_holds_position_over_missing_daily_values`; `test_changing_a_day_does_not_change_that_days_orders` (change daily row *t*: every trade stamped on or before the first bar after day *t* … compare trades with stamp < midnight of *t + 1*); `test_perc_returns_hand_value` (buy 2 at 100, sell 2 at 101, multiplier 5, capital 1 000, fx 1, commission 0 → second return 0.01; first NaN; with commission 0.5 and constant vol the second is 0.01 − 0.001); `test_no_trades_gives_empty_result`; `test_hourly_before_daily_gives_no_trades`; regression: `test_recipe_26_matches_fixed_original` against `26@BUG-028` (`SKIP = {"quant_ratio_lower"}`, default tolerances) and differs from `26` in `equilibrium__sp500` and in the number of trades; `test_recipe_ids_include_26`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** A golden mismatch is reported BLOCKED with dates and values; no tolerance changes.
- [ ] **Step 4: Run** `uv run pytest -q && uv run pytest -m regression -q` → PASS; time `uv run afts3 chapter 26` (report it; target < 3 s of simulation). **Step 5: Chapter map** — a row for every top-level `def`/`class` of `chapter26.py`, removed from "Not yet ported"; reverse index rows. **Step 6: Commit** `feat(backtest): fast mean reversion and recipe 26 (ch26, fixes BUG-028, BUG-030)`.

### Task 5: Overlays and recipe 27

**Files:**
- Modify: `src/afts3/backtest/event/mean_reversion.py`, `src/afts3/chapters.py`, `tests/unit/test_event_mean_reversion.py`, `tests/regression/test_recipes_ch26_27.py`, `tests/unit/test_chapters.py`, `docs/chapter-map.md`, `docs/bug-log.md`

**Interfaces:**
- Produces: `mr_orders_with_overlays(bar: Bar, tick_size: float) -> ListOfOrders` — also reads `["trend_sign"]`, `["attenuation"]`; order of rules: inputs valid (including a finite trend sign and attenuation > 0), else no orders; a position not of the trend's sign → one market order closing it; otherwise `apply_overlays` on the forecast, the same order logic as `mr_orders` with the attenuated limit price (one private helper shared by both functions), orders whose resulting position is opposite to the trend are dropped (BUG-029; a resulting position of 0 is always allowed). Originals `required_orders_for_mr_system_with_overlays`, `calculate_orders_given_forecast_and_positions_and_overlay`.
- `run_mean_reversion(inputs, overlays: bool = False)`; with overlays it fills `trend_forecast` (`ewmac_forecast` with `fast_span=16`) and `attenuation` (`vol_attenuation(vol.values)`), and passes `known_next_day` of their sign / value.
- Recipe `"27"`, title "Fast mean reversion with overlays", `original_files=("chapter27.py",)`.

- [ ] **Step 1: Failing tests** — `test_overlay_closes_position_against_trend` (position +2, sign −1 → market −2; position −1, sign +1 → market +1); `test_overlay_never_posts_order_against_trend` (position 0, sign +1 → only a buy limit; sign −1 → only a sell limit; position +1, sign +1 → buy and the sell to 0); `test_overlay_zero_forecast_when_signs_differ` (position +4, sign +1, price above equilibrium → market −4); `test_attenuation_widens_limits` (attenuation 0.5 doubles the distance from equilibrium, hand value); `test_attenuation_one_and_agreeing_trend_equals_plain` (`mr_orders` result for a position and a forecast of the trend's sign, minus dropped orders); `test_overlay_no_orders_without_valid_inputs` (NaN sign, NaN / 0 attenuation); `test_overlay_positions_never_oppose_lagged_trend` (full SP500_micro run: after each fill the position is 0 or has the sign of the trend the order saw); `test_us2_overlay_runs` (BUG-030: the US2 settings complete; both full runs live in the regression file); regression: `test_recipe_27_matches_fixed_original` against `27@BUG-028+BUG-029`; differs from `27@BUG-028` (BUG-029) and `27` in the number of trades.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** `uv run pytest -q && uv run pytest -m regression -q` → PASS. **Step 5: Chapter map** for `chapter27.py`. **Step 6: Commit** `feat(backtest): mean reversion with trend and volatility overlays, recipe 27 (ch27, fixes BUG-029)`.

### Tasks 6–7: Book Part VII

Notebooks (jupytext `.py` + `.ipynb`) with solutions, per spec §10.2 and the book rules; each < 60 s. Every number in prose is computed. The strategy loses money on this data in every version: say so plainly, separate measured facts from plausible reasons, no advice. Each task updates `book/README.md` (Part VII header and rows), `book/glossary.md`, the previous notebook's "Next" pointer. Verify: `uv run pytest --nbmake book/07_*.ipynb book/solutions/07_*.ipynb` and `uv run pytest tests/unit/test_book_hygiene.py -q`. Commit `docs(book): add notebook(s) <…>`.

| Task | Notebooks | Must cover (and exercise) |
|---|---|---|
| 6 | 07.1 Hourly data, orders and fills (`07_1_hourly_data_orders_fills`); 07.2 Fast mean reversion (`07_2_fast_mean_reversion`) | 07.1: hourly data and its gaps (prices per day by year), what a daily price is (its time of day changes over the sample and by instrument, measured: NOTE-026), market and limit orders, bid-ask spread, tick size, the fill rules and what they leave out (NOTE-020, NOTE-022, NOTE-023), the event loop on a five-bar toy with a toy order function, why an event loop instead of a vectorised backtest, BUG-031 (a NaN that fills); exercises: fill a list of orders by hand, round to the tick, cost of crossing the spread in dollars and percent of capital, trace the toy. 07.2: equilibrium, price vol, forecast, scalar and why 9.3 (measured mean \|forecast\|, BUG-006 open), solving for the limit price, the two-limit ladder and when a market order is used, BUG-028 as *the* look-ahead lesson (run it both ways through `simulate_trades` with unlagged values built in the notebook), results and costs split, P&L on trade dates and losses beyond 100% of fixed capital (NOTE-021), stale daily data (NOTE-024); exercises: forecast and limit price by hand, position from a price, spot which of two daily alignments looks ahead |
| 7 | 07.3 Safer mean reversion with overlays (`07_3_mean_reversion_overlays`), with the Part VII wrap-up | trend sign and volatility attenuation (recap 05.2), the attenuated limit price, BUG-029 (what the original posts when the forecast is zero, the churn, its cost, shown with an order function written in the notebook), BUG-030 (tick coarser than the ladder, US2), recipe 26 against 27 on the same sample (trades, contracts, spread paid, net, monthly SR) with honest noise caveats, which overlay does what (each alone, in the notebook's own copy); wrap-up table of Part VII computed; exercises: which orders survive the trend filter, attenuated limit by hand, count the opposing-trend round trips |

### Task 8: Close M5

**Files:** `docs/plan/afts3-v3.0/plan-afts3.md` (M5 complete), this plan's status line, `docs/handover/HANDOVER.md` (state, rulings, next step M6), `docs/handover/m5-sdd-rules/` (replaces `m4-sdd-rules/`, new lessons), `AGENTS.md`, any parked findings.

- [ ] **Step 1:** parked fixes, each with a test. **Step 2:** docs. **Step 3: Run** `uv run pytest -q && uv run pytest -m regression -q && uv run pytest --nbmake book book/solutions` and the three linters → green. **Step 4: Commit** `docs: close M5`.
