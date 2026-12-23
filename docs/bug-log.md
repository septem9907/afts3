# Bug log

## How to use this log

This log records defects, suspicious behaviour and deliberate quirks found in Robert Carver's
original AFTS example scripts (`legacy/afts_original/`), and what the refactored `afts3` package
does about each. Line numbers refer to the files in `legacy/afts_original/`, which are read-only.

- IDs: `BUG-nnn` (defect or suspected defect), `NOTE-nnn` (deliberate behaviour worth recording),
  `MIG-nnn` (pandas-3 migration items, which change code but not intended results).
- Resolution status: `candidate` (suspected, not yet verified or decided), `confirmed` (verified
  against book text or logic), `fixed` (fixed in `afts3`, with a test), `kept` (original behaviour
  retained on purpose), `deviation (port design)` (the port deliberately differs from the original, with
  the results unchanged), `open` (needs a decision). Pandas-3 items are additionally tagged `MIG`.
- A fix is only claimed with a regression test named under "Fix location". Where a fix changes
  results, a variant golden-master fixture `<recipe>@<ID>` (e.g. `10@BUG-004`) is generated with
  only that fix applied to the original, and the "Effect on results" field says by how much.
- Do not add findings without evidence (book text, code comment or clear logic).

### Entry template

```
### <ID> - <title>
**Location:** original file:line, AFTS chapter
**Symptom:** what goes wrong
**Intended behaviour:** what was meant, with evidence (book text, code comment, logic)
**Root cause:** why it happens
**Resolution:** candidate | confirmed | fixed | kept | open  (+ MIG for pandas-3 items)
**Fix location:** new module/function and the test proving it
**Effect on results:** none | description / magnitude
```

## Summary

| ID | File | One-line | Status |
|---|---|---|---|
| BUG-001 | chapter1.py:88 | `quant_ratio_lower` computed with the upper-ratio function | fixed |
| BUG-002 | chapter1.py:190 | `demeaned_remove_zeros` mutates its input | fixed |
| BUG-003 | chapter12.py:182, 195, 212; chapter27.py:48, 263 | `current_prices=` / `current_prices_dict=` / `current_price=` passed to functions that have no such parameter | fixed |
| BUG-004 | chapter10.py:166 (used by chapter13.py:33 import, :147 call; chapter16 through chapter11; chapter20 through `calculate_forecast_for_carry`; tactic4.py through chapter11; chapter28.py, chapter29.py, chapter30.py through chapter11), chapter15.py:221 | `ewm(span)` passes span as `com` | fixed (ch10, ch13, ch15, ch16, ch20, tactic 4, ch28-30) |
| BUG-005 | chapter16.py:150 | `ewm(30)` passes 30 as `com`, not span | fixed |
| BUG-006 | chapter15.py:62, chapter26.py:471 | `ewm(5)` passes 5 as `com`, not span | open (ch15 and ch26: `com=5` kept) |
| BUG-007 | chapter15.py:53-64, 99-112 | seasonal adjustment uses full-sample (forward-looking) average | kept (causal option `lookahead=False`) |
| BUG-008 | chapter30.py:48, chapter28.py:119 | multipliers dict has key `edollar3` but instruments are `vix1/2/3`; harmless as written, because only the base's multiplier (`vix2`) is read | fixed (no effect on results) |
| BUG-009 | chapter3.py:222 | `instrument_risk_ann_perc` is never defined (`NameError`) | fixed |
| BUG-010 | eur_fx.csv, chapter4.py:87, chapter1.py `pd_readcsv` (chapter25.py and chapter25_with_costs_and_buffering.py `__main__` through `get_data_dict_with_carry`) | EUR FX stamped 23:00 from 2019-10-24 freezes EURUSD under exact reindex | fixed |
| BUG-011 | chapter1.py:206 | recipe 1 divides day-t P&L by day-t notional instead of day t-1 | open |
| BUG-012 | chapter4_static_instrument_selection.py:255 | portfolio SR divides by variance, not standard deviation | fixed |
| BUG-013 | chapter4_static_instrument_selection.py:294, chapter4_handcrafting.py, correlation_estimate.py, chapter25objects_and_functions.py:383-395, 398-404 | `list(set(...))` ordering depends on the string hash seed | fixed |
| BUG-014 | chapter4_handcrafting.py:76-94 | `sch.distance.pdist` fails on modern scipy, bare `except` returns equal weights | fixed |
| BUG-015 | chapter4_static_instrument_selection.py:21-45, 268-290, 349 | selection crashes with opaque errors when no instrument passes minimum capital or every instrument is chosen | fixed |
| BUG-016 | chapter13.py:193 | `get_attenuation(scaled_forecast)`: the vol regime is measured on the forecast, not on volatility | fixed |
| BUG-017 | chapter20.py:131-142 (runner) | `calculate_forecast_from_function` pops `scalar` and never forwards it, so rules with a default scalar scale twice (chapters 22-24) | fixed (effects: chapters 22, 23 and 24 below) |
| BUG-018 | chapter20.py:145-167 | relative carry multiplies the difference of two already x30-scaled, +-20-capped carry forecasts by 50 | open (fix fails the scale test; original kept) |
| BUG-019 | chapter22.py:77 | `forecast.ewm(smooth, min_periods=1)`: the positional `smooth` is `com`, not `span` (siblings chapter 21 and 24 use `span=`) | fixed |
| BUG-020 | chapter16.py:143-155 | allocation weight of day t is applied to day t's returns (same-day look-ahead) | fixed |
| BUG-021 | chapter17.py:58-65 (-> chapter18, chapter19) | EWMAC of a normalised price (units of 100 x daily vol) divided by the instrument's price-point vol: forecast size depends on the price level | open |
| BUG-022 | chapter23.py:127-128 | two acceleration rules with `fast_span=16` (scalars 1.87 and 1.90; 8 was probably meant) | open (original kept) |
| BUG-023 | chapter25objects_and_functions.py:383-395 (`which_assets_have_data`) | a missing optimal position is not checked: one NaN makes the objective NaN and every instrument goes to zero that day | fixed |
| BUG-024 | chapter25objects_and_functions.py:246 (`direction_as_np`), chapter25.py:239-245 (`find_best_proposed_solution`), chapter25_with_costs_and_buffering.py:194-200 | direction is the sign of the optimal weight and is multiplied by the weight per contract: with a negative price each step moves away from the optimum | fixed |
| BUG-025 | chapter25objects_and_functions.py:370-395 (`which_assets_have_data`, `keys_with_data_in_dict`), correlation_estimate.py:320-332 (`get_row_of_series_before_date`) | an interior NaN price, FX or optimal position makes the optimiser treat the instrument as without data for that day: position 0, then bought back (round trips and costs) | fixed |
| BUG-026 | correlation_estimate.py:351-367, 377-378 (`calculate_covariance_given_correlation_and_stdev`, `sigma_from_corr_and_std`), reached through `chapter25.py` (`optimisation_for_single_period`) | `diag(sigma) @ corr @ diag(sigma)` lets one NaN pair correlation (after an instrument ends, forward-filled prices make its weekly returns exactly 0 over the newcomer's sample, so the pair has zero variance and a NaN correlation) spread to the whole matrix, diagonals included: the optimiser finds no asset with data and repeats its previous positions to the end of the sample | fixed |
| BUG-027 | chapter26.py:47 (`pd_readcsv` from chapter1.py:28, :26), used by chapter27.py | dates parsed with `%Y-%m-%d`: every `*_hourly.csv` raises `ValueError`, so neither script runs | fixed |
| BUG-028 | chapter26.py:467-490 (`calculate_equilibrium`, `calculate_sigma_p`), :295-297; chapter27.py:180-190 | daily rows are stamped at midnight but hold a price from later that day, at a time of day that varies (NOTE-026), so every hourly bar of day t uses information not yet known: look-ahead | fixed (chapters 26 and 27) |
| BUG-029 | chapter27.py:112-176 | with the forecast zeroed (trend and mean reversion disagree) limit orders are still posted on both sides, so positions open against the trend and are closed by a market order on the next bar | fixed |
| BUG-030 | chapter26.py:350-393, :514-536; chapter27.py:143-176 | buy and sell limits that round to the same price coincide; when the next price is at that level both fill and `fill_list_of_orders` raises "Impossible..." (us2 overlay) | fixed |
| BUG-031 | chapter26.py:585-597 (`fill_limit_order`), :364 | a NaN limit price fills at NaN; a NaN forecast dies in `int(np.round(nan))` | fixed |
| BUG-032 | chapter30.py:148-151 | the VIX12 spread's vol is estimated from percentage returns (the default) although its price is at or below zero on 3 168 of 4 069 days: realised vol 2.76 a year against a 0.10 target | fixed |
| NOTE-001 | chapter5.py:177-178, chapter26.py:600-628 | costs deflated by final vol (look-ahead, deliberate; reaches trading decisions in chapter 25, NOTE-015) | kept |
| NOTE-002 | chapter10.py:173-180, `*_carry.csv` | carry calendar differs from price calendar; US10 carry stamped a day late | kept |
| NOTE-003 | `instrument_config.csv` | ETHANOL `SR_cost` = 14.38 is an outlier | kept |
| NOTE-004 | chapter1.py:51, chapter5.py (costs) | P&L uses unrounded positions, costs use rounded trades | kept |
| NOTE-005 | `afts3.backtest.engine` (no original) | unbuffered carry dropped the P&L of the price day after each carry-only date | fixed |
| NOTE-006 | `example_instrument_returns`, ETHANOL column | 507 of 4620 non-NaN days have a return beyond 50 in percent units | kept |
| NOTE-007 | correlation_estimate.py (weekly grid) | weekly covariance grid outruns the SP500_micro and US10 prices | kept |
| NOTE-008 | chapter12.py:130-145 | `double_v` leaves a forecast of exactly +20 at 20 (and maps -20 to 0) | kept |
| NOTE-009 | chapter16.py:152-155 | leg weights 0.6·w and 0.4·(1−w) do not sum to 1 | kept |
| NOTE-010 | chapter12.py:97 | chapter 12's local FDM table equals the book's trend table (6 rules give 1.26, not the combined 1.27) | kept |
| NOTE-011 | chapter8.py:58-100 via chapter18/19 `__main__`; chapter28.py:119-120 (recipes 28-30) | buffering runs over the union of the class price's and the average position's dates, holding a position (0 before the first price) where the instrument has no price (also recipes 28-30, on the base's calendar) | deviation (port design) |
| NOTE-012 | chapter14.py:56 (`calculate_synthetic_spot`) | elapsed time is measured between neighbouring carry rows: an interval ending on a NaN-carry row is dropped from the cumulative carry, a row absent from the carry table is spanned by the next row | kept |
| NOTE-013 | correlation_estimate.py:320-332 (`get_row_of_series_before_date`) via `get_data_for_relevant_date`; chapter5.py:119-120 | the position labelled day t uses only data before t and P&L lags positions one more day, so a decision waits one day longer than in every other recipe | kept |
| NOTE-014 | chapter25.py:62-65 (`common_index`), chapter25objects_and_functions.py:281; chapter5.py (`calculate_perc_returns_with_costs`) | positions live on the union of all calendars: some trades fall on dates with no price for that instrument, and their costs are never charged | kept |
| NOTE-015 | chapter25objects_and_functions.py:307-341 (`calculate_deflated_costs_dict`), chapter5.py:177-178 | the cost penalty uses costs deflated by the final vol, so in the cost variant the look-ahead (NOTE-001) reaches trading decisions | kept |
| NOTE-016 | correlation_estimate.py:82-84 (`assets_with_missing_data`) | an asset needs two correlations to count as having data, so a one-instrument portfolio never holds anything | kept |
| NOTE-017 | chapter25.py `__main__`, correlation_estimate.py:8 (`DATA_START`) | unrounded returns start in 1982, optimised ones in 2000: the printed Sharpe ratios are not comparable | kept |
| NOTE-018 | tactic4.py:33-36 (imports) | imports the covariance functions and never calls them: the intended risk calculation is not in the code; the port adds one of its own (`AFTS: new`), not the book's method | deviation (port design) |
| NOTE-019 | chapter25.py:176-190 (`evaluate_tracking_error_for_weights`), chapter25objects_and_functions.py:383-395 | the port tolerates a rounding-size negative variance, rounds the original's float dust to whole contracts (which changes `quant_ratio_upper` of aggregate, sp500 and us2 in 25-costs-buffering: the original's ~1e-19 dust returns are not exact zeros) and rejects non-finite inputs instead of silently returning zero positions | deviation (port design) |
| NOTE-020 | chapter26.py:271-313 | at bar t the "current" price is the previous bar's; orders are filled at the next iteration at price t but stamped with the bar after | kept |
| NOTE-021 | chapter26.py:600-628 | P&L exists only on trade dates, marked at trade prices; the first trade's commission is never charged; percentages of fixed capital | kept |
| NOTE-022 | chapter26.py:562-582 | market orders pay the whole bid-ask spread, not half of it | kept (conservative) |
| NOTE-023 | chapter26.py:585-597 | a limit order already beyond the market when posted fills at its limit, worse than the market price; in the unfiltered chapter 27 run (BUG-029) this is most of the loss | kept (conservative) |
| NOTE-024 | `data/prices/daily`, `data/prices/hourly` | daily SP500_micro and US10 data end 2022-09-30, hourly 2022-11-03; hourly data is sparse before 2018-03 | kept |
| NOTE-025 | chapter26.py:342-345 | limits are dropped beyond +-20 only for the current forecast, so a fill can take the position one contract past the cap | kept |
| NOTE-026 | `data/prices/daily`, `data/prices/hourly` | the time of day a daily price represents is not constant and differs by instrument: the last hourly price of the day in 2021-22 for all three and for us10 also in 2018-19 (hour 23); in between early morning (sp500 2019-20, us2 2019) or another hour | kept |
| NOTE-027 | chapter28.py:52-56, 119-120, 141-142; chapter29.py:52-54 | ratios are in price points and the synthetic contract takes the base's multiplier, so one synthetic contract is `ratio x M_base / M_i` contracts of component i; chapter 28's name `1.5us10_us5` puts the 1.5 on US10, its ratio list on US5 | kept |
| NOTE-028 | chapter28.py:52-60, 62-70, 72-106 | a synthetic price exists only on dates where every component has one; the carry row needs every component and the base's contracts and is carried forward when incomplete (the port refuses legs whose contract spacing differs from the base's); the current price is not cut at `start_date` | kept |
| NOTE-029 | `chapter1.py:183-192` quantile ratio on the recipe 30 returns | the quantile ratio drops exact zeros; on flat days the original and the port both leave rounding dust (below 1e-14) on different days, so `quant_ratio_upper` differs for recipes 30 and 30-spread | deviation (port design) |
| NOTE-030 | `chapter5.py:171-181` (final vol at :177, used by `chapter5.py:158`) and `chapter5.py:108-143`, `compute_returns` | with costs on and a NaN last price the final vol is NaN, every deflated cost and every return of that instrument is NaN, and `aggregate_returns` drops it without an error; the port raises `ValueError` naming the instrument | fixed |
| MIG-001 | various | pandas-3 migration group | candidate |

## Entries

### BUG-001 - quant_ratio_lower uses the upper ratio
**Location:** `chapter1.py:88` (inside `calculate_stats`, lines 75-100); AFTS chapter 1. The correct
helper `calculate_quant_ratio_lower` exists at line 176 and is never called.
**Symptom:** The reported `quant_ratio_lower` is identical to `quant_ratio_upper`.
**Intended behaviour:** Lower-tail quantile ratio. Evidence: a dedicated `calculate_quant_ratio_lower`
function is defined and the result key is named `quant_ratio_lower`.
**Root cause:** Copy/paste: line 88 calls `calculate_quant_ratio_upper`.
**Resolution:** fixed
**Fix location:** `afts3.analytics.stats.calculate_stats` (calls `quant_ratio_lower`). Test: `test_quant_ratio_lower_uses_lower_tail`.
**Effect on results:** Reported `quant_ratio_lower` changes. The golden fixtures capture the
original's buggy `quant_ratio_lower` (equal to the upper ratio), so the golden-master regression
tests skip that one statistic (`skip_stats={"quant_ratio_lower"}` in
`tests/regression/test_recipes_ch01_11.py`); every other statistic must match.

### BUG-002 - demeaned_remove_zeros mutates its input
**Location:** `chapter1.py:190-192`; AFTS chapter 1.
**Symptom:** `x[x == 0] = np.nan` writes NaN into the caller's series.
**Intended behaviour:** Return a demeaned copy with zeros treated as missing; the name and the
return statement suggest a pure function.
**Root cause:** In-place assignment on the argument (also unsafe under pandas-3 copy-on-write).
**Resolution:** fixed
**Fix location:** `afts3.analytics.stats` (`_demeaned_remove_zeros` works on a copy; used by `quant_ratio_lower`/`quant_ratio_upper`). Test: `test_stats_do_not_mutate_input`.
**Effect on results:** The return value is unchanged, but the original's in-place mutation does
change aggregate statistics when `calculate_stats` is called before `aggregate_returns` on the same
data (e.g. the original chapter7 printout): zeros in the per-instrument returns become NaN, which
`aggregate_returns` then treats as missing. The port's returns and positions are unaffected, and
`calculate_stats` no longer alters its input.

### BUG-003 - unexpected `current_prices` keyword
**Location:** `chapter12.py:182` (`calculate_position_series_given_variable_risk_for_dict(..., current_prices=...)`),
`chapter12.py:195` (`calculate_position_dict_with_multiple_trend_forecast_applied_and_adjustment(...,
current_prices_dict=...)`) and `chapter12.py:212` (`calculate_perc_returns_for_dict_with_costs(...,
current_prices_dict=...)`), all in `__main__`; the callees are defined in `chapter4.py:122-130`, `chapter12.py:41-47`
and `chapter5.py`, and have no such parameter; AFTS chapter 12.
**Symptom:** `TypeError: unexpected keyword argument` when the script is run as written (first at line 182, and the
other two are hit once that is removed).
**Intended behaviour:** Run the chapter 12 recipe; the arguments are not needed by the callees.
**Root cause:** Signature drift between chapters 4, 5 and 12.
**Resolution:** fixed
**Fix location:** the `12` golden harness (`tools/golden/harnesses.py`, `meta.workarounds`) drops the three kwargs;
`afts3.chapters` recipe `12` (`examples/configs/ch12_adjusted_trend.yaml`) needs no such argument. Test:
`tests/regression/test_recipes_ch12_24.py::test_recipe_matches_original[12]`.
**Effect on results:** None; the script fails before producing results, and the harness with the kwargs removed is the
reference.

**Extension (chapter 27):** `chapter27.py:263` (`calculate_position_series_given_variable_risk_for_dict(..., current_prices=...)`) and `chapter27.py:48` (`calculate_forecast_for_ewmac(..., current_price=...)` in `build_ewmac_storage_dict`) pass arguments the callees (`chapter4.py`, `chapter7.py:79`) do not have: `TypeError` when `chapter27.py` is run as written. Resolution fixed: the port has no such argument; the `27` goldens' harness drops both (`meta.workarounds`). Effect on results: none.

### BUG-004 - ewm(span) treated as centre of mass
**Location:** `chapter10.py:166` (`smooth_carry = risk_adj_carry.ewm(span).mean()`; chapter13 imports it at `chapter13.py:33` and calls it at `:147`; `tactic4.py` reaches it through `chapter11.calculate_position_dict_with_forecast_applied` with carry spans 5, 20, 60, 120), `chapter15.py:221`
(`ewm(span)`, span = 20); `chapter28.py`, `chapter29.py` and `chapter30.py` reach `chapter10.py:166` through `chapter11.calculate_position_dict_with_forecast_applied` (carry spans 5, 20, 60, 120); AFTS chapters 10, 15 and 28-30, tactic 4.
**Symptom:** The first positional argument of `Series.ewm` is `com`, so the effective span is `2*span + 1`.
**Intended behaviour:** Smooth carry with the span given (the variable is named `span`).
**Root cause:** Missing `span=` keyword.
**Resolution:** fixed (chapter10.py:166, chapter13 through the same function, and chapter15.py:221); chapters 28, 29 and 30 reach the same line and are fixed (the port's `carry` rule is used unchanged on the synthetic instrument)
**Fix location:** `afts3.forecasts.rules.carry.smoothed_carry` (chapter 10); chapter 13's `carry` rule uses it unchanged. The `13@BUG-004+BUG-016` harness patches `calculate_smoothed_carry` in every module namespace that imported it (chapter13 does `from chapter10 import calculate_smoothed_carry`). Chapter 16's two legs call the same function through chapter11's `calculate_forecast`, so the `16@BUG-004+BUG-005+BUG-020` harness applies the same patch (`_with_bug_004_fix`); the port's `carry` rule is used unchanged by the carry leg. Chapter 20's `relative_carry` and its median helpers reach it through `chapter10.calculate_forecast_for_carry`; the `20@BUG-004` harness applies the same patch (`_with_bug_004_fix`) and the port's `cross_sectional_carry` builds on the fixed `carry_forecast`. Chapter 15's smoothing is inline in its `__main__` (`seasonally_adj_carry.ewm(span)`, span = 20), so there is no function to patch: the `15@BUG-004` harness reproduces `__main__` with `ewm(span=span)`; the port's `seasonal_carry` rule uses `span=`. Tests: `test_smoothed_carry_uses_span` (`tests/unit/test_carry.py`), `test_seasonal_carry_uses_span` (chapter 15's inline smoothing) and `test_recipe_matches_fixed_original[10-10@BUG-004]` (regression, recipes 10 and 11, with `[11-11@BUG-004]`).
**Test:** `test_smoothed_carry_uses_span`, `test_seasonal_carry_uses_span`; chapters 28, 29 and 30: `test_recipe_matches_fixed_original[28|29|30|30-spread]` and `test_recipe_differs_from_original[28|29|30|30-spread]` (`tests/regression/test_recipes_ch28_30.py`)
**Effect on results:** The original's positional `ewm(span)` is `com=span`, an effective span of
`2*span + 1`, so its carry smoothing is about twice as slow as intended; fixed results differ. Aggregate Sharpe ratio, original (`tests/fixtures/golden/10`) vs fixed
(`10@BUG-004`): recipe 10 (carry) 0.1774 vs 0.1671; recipe 11 (trend and carry) 0.3699 vs 0.3707.
Annualised mean 4.05% vs 3.82% (recipe 10) and 8.06% vs 8.08% (recipe 11). Aggregate maximum
drawdown for recipe 10: 1.595 vs 1.241. The port matches the `@BUG-004` fixtures. Recipe 13 inherits the same effect inside
its carry rule; its combined effect with BUG-016 is given under BUG-016. Recipe 16's carry leg (SP500 and GAS, rules carry 5/20/60/120, aggregate) with the fix, original (`tests/fixtures/golden/16`) vs fixed (`16@BUG-004+BUG-005+BUG-020`): Sharpe ratio 0.1696 vs 0.1704, maximum drawdown 1.776 vs 1.299; the trend leg is unaffected. Recipe 15 has no backtest, so no Sharpe ratio: the effect is on the forecast. EUROSTX `capped_carry`, original (`tests/fixtures/golden/15`) vs fixed (`15@BUG-004`): mean absolute forecast 6.464 vs 6.521, correlation of the two series 0.9636. Recipe 20 (cross-sectional carry, aggregate of SP500, EUROSTX, US10, US2), original (`tests/fixtures/golden/20`) vs fixed (`20@BUG-004`, BUG-018 left open): Sharpe ratio -0.2558 vs -0.2277 (US10 0.1183 vs 0.0576, US2 -0.3695 vs -0.2440, EUROSTX 0.2676 vs 0.2040, SP500 -0.2258 vs -0.2027); the port matches `20@BUG-004`. Tactic 4 (SP500 and US10, carry 5/20/60/120 plus EWMAC 16/32/64, buffering 0.1, capital 2 000 000), original (`tests/fixtures/golden/tactic4`) vs fixed (`tactic4@BUG-004`, applied with `_with_bug_004_fix`): aggregate Sharpe ratio 0.5681 vs 0.5579 (SP500 0.0970 vs 0.0961, US10 0.5837 vs 0.5719). The port's `carry` rule uses `span=`, so the tactic 4 recipe (`tests/regression/test_recipes_ch25.py`) matches `tactic4@BUG-004`. Chapters 28-30 (a synthetic instrument, carry 5/20/60/120 plus EWMAC 16/32/64, buffering 0.1, costs, capital 2 000 000; each harness runs the original `__main__` with only `calculate_smoothed_carry` patched, `_with_bug_004_fix`): sum of the daily returns of `perc_return__X` in the original (`tests/fixtures/golden/<id>`) vs fixed (`<id>@BUG-004`), with Sharpe ratio (mean / std x 16), annualised std (target 0.10), mean absolute forecast and trade days: chapter 28 (`US10_US5`) -0.849 vs -0.672, SR -0.22 vs -0.17, std 0.116 vs 0.121, |forecast| 9.44 vs 10.01, trades 4 182 vs 4 195; chapter 29 (`US5_US2_US10`) 0.606 vs 0.509, SR 0.23 vs 0.19, std 0.117 vs 0.120, |forecast| 9.82 vs 10.23, trades 3 076 vs 3 178; chapter 30 triplet (`VIX123`) 0.561 vs 0.411, SR 0.31 vs 0.21, std 0.123 vs 0.133, |forecast| 10.23 vs 10.41, trades 2 196 vs 2 427; chapter 30 spread (`VIX12`, vol as written, BUG-032 open) 12.099 vs 13.461, SR 0.28 vs 0.27, std 2.763 vs 3.126, |forecast| 9.46 vs 9.56, trades 2 425 vs 2 539. Measured from the fixtures and, independently, by a scratch script running the original on a worktree of the tag `originals` under pandas 2 (not committed); the port matches the `@BUG-004` fixtures for recipes 28 to 30 (the spread's fixture, `30-spread@BUG-004+BUG-032`, also carries BUG-032).

### BUG-005 - ewm(30) in weighting smoothing
**Location:** `chapter16.py:150` (`clipped_weighting.ewm(30).mean()`); AFTS chapter 16.
**Symptom:** 30 is passed as `com`, i.e. span 61.
**Intended behaviour:** A 30-period span: the comment above it (`chapter16.py:147`) reads `# W t = EWMA span=30 (min(1, max(0, 0.5 + RP t ÷ 2)))`.
**Root cause:** Missing `span=` keyword.
**Resolution:** fixed
**Fix location:** `afts3.portfolio.allocation.allocation_weight` (`smooth_span=30`, `ewm(span=smooth_span)`). The `16@BUG-004+BUG-005+BUG-020` harness reproduces `__main__` with `ewm(span=30)`. Tests: `test_weight_smoothing_uses_span` (`tests/unit/test_allocation.py`) and `test_recipe_matches_fixed_original[16-16@BUG-004+BUG-005+BUG-020]` (regression).
**Test:** `test_weight_smoothing_uses_span` (`tests/unit/test_allocation.py`); recipe 16 matches the fixed golden.
**Effect on results:** Weights react about twice as fast as the original's. The effect is bundled with BUG-004 and BUG-020 in the recipe-16 numbers given under BUG-020.

### BUG-006 - ewm(5) in seasonal and equilibrium calculations
**Location:** `chapter15.py:62` (`...ewm(5).mean().iloc[-1]`), `chapter26.py:471`
(`adjusted_daily_prices.ewm(5).mean()`); AFTS chapters 15 and 26.
**Symptom:** 5 is passed as `com` (span 11).
**Intended behaviour:** Unclear; no comment or book evidence has been checked yet.
**Root cause:** Missing `span=` keyword, or an intended `com` of 5.
**Resolution:** open (chapter 15: `ewm(com=5)` kept, written with the keyword so that the behaviour is explicit; chapter 26: `com=5` kept, see below)
**Fix location:** `afts3.forecasts.rules.carry.average_seasonal` (`ewm(com=5)`).
**Effect on results:** None (the port keeps the original's smoothing across years: com 5 is a span of 11 years, so with the 8 or 9 years of EUROSTX data it is close to a plain, slightly recency-weighted average).

**Chapter 26 (`chapter26.py:471`, `calculate_equilibrium`):** `adjusted_daily_prices.ewm(5)` is `com=5` (span 11) as written; `span=5` may have been meant. Scale test (pre-registered): the mean uncapped absolute forecast of the equilibrium rule, with the scalar 9.3 against the target average of 10 (`AVG_ABS_FORECAST`). Measured on the original's data (scratch replica of the original loop, mean of `|equilibrium - price| / price_vol * 9.3` over every hourly bar; as the original reads it, daily rows on their own date): `com=5` 11.0 / 10.0 / 10.2 (sp500 / us10 / us2), `span=5` 6.6 / 6.0 / 6.2, so 9.3 fits `com=5` and 10. With BUG-028 fixed: `com=5` 13.2 / 12.0 / 12.3 (series stamped one calendar day later), against `span=5` 9.4 / 8.5 / 8.9 (lagged by one daily row rather than one calendar day, so approximate; the `com=5` numbers are the same under both lags to one decimal). All from a replica of the loop that reproduces the sp500 goldens exactly. All lie in [5, 20], so the pre-registered test does not adopt the change. pysystemtrade has no mean-reversion system on its develop branch to compare with. Decision: open, `com=5` kept (`com` is a parameter of `afts3.forecasts.rules.mean_reversion.equilibrium`, `afts3.forecasts.rules.mean_reversion`). Run on the original with `span=5` instead (replica, no BUG-028 fix): sp500 net -0.145 (SR -0.15) against -1.279 (SR -1.03) for `com=5`, so the conclusion does not rest on this choice.

### BUG-007 - forward-looking seasonal adjustment
**Location:** `chapter15.py:53-64` (`calculate_average_seasonal`) and `chapter15.py:99-112`
(`shift_seasonal_series`); AFTS chapter 15.
**Symptom:** The average seasonal component is estimated over the full sample and applied to the
whole history, so it uses future information.
**Intended behaviour:** An illustrative seasonal adjustment recipe for the book; the chapter
demonstrates the method rather than a tradeable backtest.
**Root cause:** Design of the teaching example.
**Resolution:** kept (as a teaching example, with a note in the notebook), plus a causal option
**Fix location:** `afts3.forecasts.rules.carry.seasonally_adjusted_carry` and the `seasonal_carry` rule: the default `lookahead=True` reproduces the original (recipe 15 matches the golden); `lookahead=False` estimates the seasonal for calendar year Y only from data before 1 January of Y (NaN until the history holds a complete notional year of detrended observations; the causal series starts at the first 1 January after a complete notional year of detrended data, i.e. after 2 to 3 years of data: a 365-day detrend, then 365 complete days; `lookahead=True` has no such mask, as in the original).
**Test:** `test_no_lookahead_option_is_causal`
**Effect on results:** Backtests using the default carry have look-ahead; use `lookahead=False` for anything tradeable.

### BUG-008 - edollar3 key in multipliers
**Location:** `chapter30.py:48` (`multipliers = dict(vix1=1000, vix2=1000, edollar3=1000)`); read at `chapter28.py:119` (`multipliers[instrument_code_b]`); AFTS chapter 30.
**Symptom:** The script loads `vix1`, `vix2`, `vix3`, but the multipliers dict has an `edollar3` key and no `vix3`.
**Intended behaviour:** A multiplier for each of the VIX instruments loaded just above (`chapter30.py:46`).
**Root cause:** Leftover key from a different instrument set. It does no harm: `transform_into_RV_prices` reads only the base component's multiplier (`chapter28.py:119`, `multipliers[instrument_code_b]`), and the base is `vix2` in both runs (`chapter30.py:53` and `:127`), so `vix3` is never looked up and the script runs as written (golden ids `30` and `30-spread`, harness `_relative_value`, which passes the dict verbatim).
**Resolution:** fixed (typo, no effect on results: the port reads every multiplier from the catalogue)
**Fix location:** the port reads every multiplier from the catalogue (`VIX_C1`..`VIX_C3` resolve to `VIX`, multiplier 1000), `afts3.backtest.engine.prepare_inputs` and `afts3.backtest.synthetic`; test `test_vix_multiplier_from_catalogue` in `tests/regression/test_recipes_ch28_30.py` (the synthetic's multiplier is 1000, read from the catalogue; recipe 30 runs from `examples/configs/ch30_calendar_vix.yaml`).
**Effect on results:** None. An earlier version of this entry said that looking up `vix3` would fail with `KeyError`; that is wrong, the lookup never happens. Measured: the original runs to the end with the dict as written, and the multiplier used is 1000.

### BUG-009 - undefined instrument_risk_ann_perc
**Location:** `chapter3.py:222` (`__main__`, `instrument_risk_ann_perc=instrument_risk_ann_perc[-1]`); AFTS chapter 3.
**Symptom:** `NameError`: `instrument_risk_ann_perc` is never defined in the script.
**Intended behaviour:** Pass the latest annualised vol estimate, i.e. `instrument_risk.iloc[-1]`.
**Root cause:** Variable renamed or never defined.
**Resolution:** fixed
**Fix location:** `afts3.chapters` recipe 3 runner (`_run_chapter3`, uses `vol.values.iloc[-1]`); the
golden-master harness uses the same workaround (recorded in `tests/fixtures/golden/3/meta.json`). Test: `test_recipe_matches_original[3]` (the golden's `minimum_capital` uses the latest vol).
**Test:** `test_recipe_matches_original[3]`
**Effect on results:** None; the original fails before printing the minimum capital.

### BUG-010 - EUR FX stamped 23:00 freezes EURUSD
**Location:** `eur_fx.csv` data + `chapter4.py:87` alignment (`reindex(adjusted.index).ffill()`) + `chapter1.py` `pd_readcsv(format="%Y-%m-%d")`.
**Symptom:** From 2019-10-24 every EUR FX row is stamped 23:00 (787 rows to 2022-11-03; 2019-10-24 has both 00:00 and 23:00). The original's exact reindex therefore finds no FX row on any trading date and freezes EURUSD at 1.1101 from 2019-10-25 to 2022-11-03 (the true rate fell to about 0.98, roughly a 12% error in EUROSTX sizing and P&L) under pandas 1.x. Under pandas >= 2, `pd_readcsv` cannot even parse `eur_fx.csv` ("unconverted data remains").
**Intended behaviour:** Daily FX on each trading date.
**Root cause:** Late same-day snapshot stamps in the source file (Mon-Fri only) combined with an exact-match reindex.
**Resolution:** fixed
**Fix location:** `afts3.data.convert` (normalises `date` stamps to midnight, keeping the last row per day), `afts3.data.schemas.validate` (rejects non-midnight `date` values), `afts3.timeseries.align_to_index` (forward-fill from the last known value). Tests: `test_fx_late_stamps_floored_to_date_keep_last`, `test_stored_eur_fx_dates_are_all_midnight`, `test_validate_rejects_non_midnight_date_column`, `test_eur_fx_aligned_to_eurostx_dates`.
**Effect on results:** EUR-denominated results (EUROSTX; chapter 25 recipes) differ from any frozen-FX run of the original; future EUR golden masters need a harness workaround citing BUG-010 (first used by goldens 18 and 19: `tools/golden/harnesses.py::_apply_bug_010_workaround`, shared by every recipe holding EUROSTX). The chapter 25 `__main__` blocks (`chapter25.py` and `chapter25_with_costs_and_buffering.py`, four instruments including EUROSTX through `get_data_dict_with_carry` and `create_fx_series_given_adjusted_prices_dict`) are affected in the same way: goldens `25` and `25-costs-buffering` use the workaround and cite it in `meta.workarounds`.

### BUG-011 - recipe 1 return uses same-day notional as capital
**Location:** `chapter1.py:206` (`__main__`: `capital_required = multiplier * current_price`, then
passed to `calculate_perc_returns`, which divides at line 57); AFTS chapter 1.
**Symptom:** The day-t P&L (earned on the position held from day t-1) is divided by the day-t
notional value of the contract instead of the day t-1 notional, i.e. by the capital at the *end* of
the day rather than the capital at risk. Returns are understated, and losses exaggerated (on Black
Monday -28.6% becomes about -40%).
**Intended behaviour:** Unclear without the book text: a percentage return is normally P&L over the
previous day's capital (`capital_required.shift(1)`), but the script may be deliberately simple.
With t-1 notional, recipe 1's monthly Sharpe ratio is 0.58 instead of 0.31 and the annualised mean
8.66% instead of 4.98%.
**Root cause:** Capital series not lagged.
**Resolution:** open
**Fix location:** n/a. Behaviour is kept (recipe 1 runner and `afts3.analytics.returns.perc_returns`
with `capital=multiplier * current_price`) for golden-master parity until the book text is checked.
**Evidence:** notebook `book/01_2_buy_and_hold_one_contract.ipynb` (the volatility-drag derivation and
Exercise 4 measure the difference).
**Effect on results:** Recipe 1 understates the buy-and-hold return (see above); no other recipe
uses this capital definition.

### BUG-012 - portfolio Sharpe ratio divides by variance
**Location:** `chapter4_static_instrument_selection.py:255` (`calculate_expected_std_for_portfolio`, `variance_for_numpy` at line 263); AFTS chapter 4.
**Symptom:** `calculate_expected_std_for_portfolio` returns `variance_for_numpy(...)`, which is `w' corr w`, so the portfolio SR is mean / variance rather than mean / standard deviation. The SR is inflated whenever the variance is below 1 (diversified portfolios) and the selection stops later and picks different instruments.
**Intended behaviour:** The function name says standard deviation, and the helper is commented "returns the variance (NOT standard deviation)", i.e. the caller was meant to take the square root.
**Root cause:** Missing `sqrt` on the variance.
**Resolution:** fixed
**Fix location:** `afts3.portfolio.selection.portfolio_sharpe` divides by `sqrt(w' corr w)`. Tests: `test_portfolio_sharpe_uses_standard_deviation` (`tests/unit/test_selection.py`) and the regression `test_selection_matches_fixed_original` (`tests/regression/test_recipes_portfolio.py`, fixture `4-selection@BUG-012`).
**Effect on results:** Large. Original (`4-selection`): 13 steps, final selection NASDAQ, BUND, SOYBEAN, SILVER, CAC, COPPER, GOLD, EDOLLAR, BTP, NOK, VIX, CORN, DAX; SR rises to a peak of 2.375 at 11 instruments. Fixed (`4-selection@BUG-012`): 14 steps, final selection NASDAQ, BUND, SOYBEAN, SILVER, COPPER, BTP, CORN, GOLD, DAX, VIX, NOK, CAC, US10, EDOLLAR; SR peaks at 0.953 at 9 instruments. Each list includes the last candidate appended by the stopping rule. The fix also changes the choice order from step 4 (CAC chosen fifth in the original, COPPER in the fixed run).

### BUG-013 - set ordering makes selection and matrices hash-seed dependent
**Location:** `chapter4_static_instrument_selection.py:294` (`get_remaining_instruments`), `chapter4_handcrafting.py` (`portfolioWeights.from_list_of_subportfolios`), `correlation_estimate.py` (`calculate_covariance_given_correlation_and_stdev`, `genericMatrixEstimate.add_assets_with_nan_values`); AFTS chapters 4 and 25.
**Symptom:** Candidate and column order come from `list(set(...))` of strings, which varies with the string hash seed (`PYTHONHASHSEED`). Ties between instruments (equal SR) then resolve to a different instrument from run to run.
**Intended behaviour:** Reproducible results; ties resolved by a stable rule.
**Root cause:** Iterating a `set` of strings.
**Resolution:** fixed
**Fix location:** Input (catalogue / column) order is kept and ties go to the first position. The only set ordering in the selection script is `get_remaining_instruments` (`select_first_static_instrument` and `get_max_index` are deterministic): `afts3.portfolio.selection.choose_next_instrument`, `afts3.portfolio.correlation.covariance_from_correlation`, `afts3.portfolio.handcrafting.handcraft_weights`. The golden masters were generated with `PYTHONHASHSEED=0`. Covered by the golden-master regression tests in `tests/regression/test_recipes_portfolio.py`. Test: `test_ties_pick_first_in_catalogue_order` (`tests/unit/test_selection.py`).
**Chapter 25 extension:** `chapter25objects_and_functions.py:383-395` (`which_assets_have_data`, `list(set(has_fx).intersection(...))`) and `:398-404` (`which_assets_without_data`, `list(set(assets).difference(...))`) return the instruments in set order, and the optimiser's arrays take that order. `afts3.trading.optimisation` keeps config (catalogue) order throughout, with the first asset winning ties in the greedy search: `optimise_positions` and `optimise_position_path` take the instruments in the order of the series they are given (the config order), and `test_greedy_first_asset_wins_ties` (`tests/unit/test_optimisation.py`) shows the tie rule of `greedy_weights` (strict `<`, first asset first). Covered by the chapter 25 recipe regression tests (`tests/regression/test_recipes_ch25.py`, Task 4); the summary status stays `fixed` and the chapter 25 part is in place (M4 Task 2).
**Effect on results:** None observed with `PYTHONHASHSEED=0` (no SR ties on the real data; weights and covariances are compared by label, so column order does not matter). Chapter 25, measured on the original: seeds 0 and 1 give identical optimised positions (0 differences in every instrument, plain and with costs and buffering), so the set order has no effect on the recipes.

### BUG-014 - handcrafting clustering silently falls back to equal weights
**Location:** `chapter4_handcrafting.py:76-86` (bare `except:` at line 84 in `get_list_of_clusters_for_correlation_matrix`) and line 94 (`sch.distance.pdist` in `get_list_of_clusters_for_correlation_matrix_as_np`); AFTS chapter 4.
**Symptom:** `get_list_of_clusters_for_correlation_matrix_as_np` calls `sch.distance.pdist` (`scipy.cluster.hierarchy.distance`), which modern scipy no longer exposes. The caller wraps it in a bare `except:` that falls back to the arbitrary split, so on current scipy the original never clusters and returns equal weights (0.0625 for each of 16 instruments).
**Intended behaviour:** Cluster by correlation distance as in the book; the fallback is only for failures to produce two clusters. Fixed weights match the original docstring (e.g. US10 0.125, CAC 0.015625).
**Root cause:** Removed scipy attribute hidden by a bare `except:`.
**Resolution:** fixed
**Fix location:** `afts3.portfolio.handcrafting.cluster_in_two` uses `scipy.spatial.distance.pdist` and catches only `(ValueError, _TooManyClustersError)`. The golden harness restores `sch.distance = scipy.spatial.distance` to run the original (recorded in the fixture `meta.workarounds`). Covered by the `4-handcrafting` golden master. Tests: `test_trace_records_splits` (`tests/unit/test_handcrafting.py`: the first split groups the correlated pairs; the fallback would give another split) and `test_handcrafting_matches_original` (regression).
**Effect on results:** With the bug the weights are uniform; the fixed weights are the documented handcrafted ones.

### BUG-015 - static selection crashes when no instrument fits or none are left
**Location:** `chapter4_static_instrument_selection.py:21-45` (`select_first_static_instrument` via `get_min_index`) and `:268-290` (`choose_next_instrument` via `get_max_index`), loop at line 349; AFTS chapter 4.
**Symptom:** With a capital too small for any instrument (for example `capital=50_000` on the real universe) the list of instruments passing the minimum-capital test is empty and the original dies with `argmin of empty sequence` / `min() arg is an empty sequence`. If every instrument has already been chosen while the stopping rule has not fired, the candidate list is empty and it dies with `argmax of empty sequence`.
**Intended behaviour:** Say what is wrong (capital too small, with the smallest capital that would work) and stop gracefully when the universe is exhausted.
**Root cause:** No check for an empty candidate list.
**Resolution:** fixed
**Fix location:** `afts3.portfolio.selection.select_first_instrument` raises `ValueError` naming the capital and the smallest capital that lets one instrument pass (at weight `1/approx_n` and `approx_idm`); `static_selection` stops and records the final state when no candidates remain; `choose_next_instrument` raises `ValueError` if called with none left. The input checks in `selection.py` are `ValueError`s, not `assert`s. Tests: `test_first_instrument_clear_error_when_capital_too_small`, `test_selection_stops_when_every_instrument_chosen`, `test_choose_next_instrument_raises_when_none_left`, `test_missing_fields_raise_value_error` (`tests/unit/test_selection.py`).
**Effect on results:** None for the recipe (default inputs never hit either case). The `4-selection` recipe now also reports `stats.extra.n_excluded` and an `excluded` output listing instruments left out for missing fields or no correlation column.

### BUG-016 - vol regime measured on the forecast instead of on volatility
**Location:** `chapter13.py:193` (`smoothed_vol_attenuation = get_attenuation(scaled_forecast)` in `apply_vol_regime_to_forecast`); AFTS chapter 13.
**Symptom:** `apply_vol_regime_to_forecast(scaled_forecast, stdev_ann_perc)` never uses its `stdev_ann_perc` argument. It passes the forecast to `get_attenuation`, so the "normalised vol" is the forecast divided by its 2500-day rolling mean and the attenuation is the expanding quantile of that ratio. A forecast crosses zero, so the ratio is unbounded and meaningless as a volatility regime.
**Intended behaviour:** Attenuate the forecast when current volatility is high relative to its history (`get_attenuation(stdev_ann_perc: standardDeviation)`, `calculate_normalised_vol(stdev_ann_perc)`, and the chapter's text on volatility regimes). Evidence: the unused parameter, the parameter names and the docstring types of the callees all say the input is a volatility series.
**Root cause:** Wrong variable passed (`scaled_forecast` instead of `stdev_ann_perc`).
**Resolution:** fixed
**Fix location:** `afts3.forecasts.rules.regime.vol_attenuation(vol)` takes only the vol series (`inputs.vol.values`, the annualised percentage vol); `ewmac_vol_regime` and `carry_vol_regime` use it. Test: `test_attenuation_uses_vol` (`tests/unit/test_regime.py`); recipe 13 matches the `13@BUG-004+BUG-016` golden and differs from `13` in `forecast__gas`.
**Effect on results:** Fixed results differ. Aggregate Sharpe ratio, original (`tests/fixtures/golden/13`) vs port (`13@BUG-004+BUG-016`, which also carries the BUG-004 fix for the carry rule): 0.4333 vs 0.4770 (SP500 0.1638 vs 0.2433, GAS 0.4729 vs 0.4679).

### BUG-017 - the chapter 20 runner never forwards the rule's scalar
**Location:** `chapter20.py:131-142` (`calculate_forecast_from_function`); AFTS chapter 20 (the runner is reused by chapters 22, 23 and 24).
**Symptom:** The runner pops `scalar` from the rule dict, calls `rule_function(...)` with the remaining arguments and multiplies the result by `scalar`. A rule function that has its own scalar parameter (`value`, `accel`, `skew`) never receives it, so it scales with its default internally and the runner scales again by the dict's value. `breakout` has no internal scalar and is unaffected; `relative_carry` (chapter 20) has no scalar parameter, so the runner's x50 is its only scaling.
**Intended behaviour:** A forecast scaled once, by the scalar the rule dict names (the dict names the scalar next to each rule's parameters, e.g. `dict(function=relative_carry, span=90, scalar=50)`).
**Root cause:** `rule_copy.pop("scalar")` removes the key before `**rule_args` is built.
**Resolution:** fixed: in the port each rule takes `scalar: float | None = None` and applies it once, inside the rule. Chapter 20's `cross_sectional_carry(inputs, span=90, scalar=None)` is the first (default 50; the runner's x50 is that scalar).
**Fix location:** the rule registry and engine replace the runner (`calculate_forecast_from_function` maps to `replaced`); every rule carries the scalar as a parameter and applies it once: `afts3.forecasts.rules.accel.accel(inputs, fast_span, scalar)` (required `scalar`), `afts3.forecasts.rules.skew.skew(inputs, horizon, scalar=None)` (None takes `SKEW_SCALARS`), `afts3.forecasts.rules.breakout.breakout` (None takes `BREAKOUT_SCALARS`; unaffected); `afts3.forecasts.rules.value.value(inputs, horizon_years, smooth, scalar=None)` (None takes 7.27) for chapter 22. Tests (`tests/unit/test_breakout_accel_skew.py`): `test_scalar_applied_once`, `test_accel_scalar_applied_once`, `test_accel_requires_scalar`; recipes 23 and 24 match the `23@BUG-017` and `24@BUG-017` goldens (the original with `chapter20.calculate_forecast_from_function` patched to forward the scalar and not multiply again) and differ from `23` and `24` in `forecast__us10`. `test_value_scalar_applied_once` (`tests/unit/test_value.py`) pins the value rule's scalar. Chapter 20 needs no such test: `relative_carry` has no internal scalar.
**Effect on results:** none for chapter 20 (`relative_carry` has no internal scalar) and chapter 21 (recipe 21 matches the original; aggregate Sharpe ratio 0.3552). Chapter 23 (`accel` default 7.27 inside, capped at +-20, then x1.87/1.90/1.98/2.05): aggregate Sharpe ratio, original (`tests/fixtures/golden/23`) vs port (`23@BUG-017`) 0.0794 vs 0.0722 (SP500 -0.1284 vs -0.1975, EUROSTX -0.4531 vs -0.5012, US10 0.3710 vs 0.4120, US2 0.0527 vs 0.0825). Mean absolute per-rule forecast before the combined cap, original vs fixed, SP500 / EUROSTX / US10 / US2: (16, 1.87) 31.54 vs 9.33 / 32.01 vs 10.07 / 32.25 vs 10.22 / 31.07 vs 9.21; (16, 1.90) 32.05 vs 9.44 / 32.52 vs 10.19 / 32.77 vs 10.34 / 31.57 vs 9.32; (32, 1.98) 32.72 vs 9.31 / 33.09 vs 9.93 / 33.88 vs 10.31 / 32.54 vs 9.57; (64, 2.05) 33.90 vs 9.34 / 34.11 vs 10.07 / 34.33 vs 10.18 / 33.80 vs 10.09. The original rules sit at about 3 times the book's target of 10, the fixed ones at about 10. Chapter 24 (`skew` default 33.3 inside, capped at +-20, then x33.3/37.2/39.2): aggregate Sharpe ratio, original (`tests/fixtures/golden/24`) vs port (`24@BUG-017`) 0.4022 vs 0.3087 (SP500 0.3715 vs 0.3658, EUROSTX 0.1163 vs 0.0138, US10 0.1849 vs 0.1483, US2 0.3401 vs 0.1634). Mean absolute per-rule forecast, original vs fixed, SP500 / EUROSTX / US10 / US2: horizon 60 375.87 vs 11.29 / 417.60 vs 12.54 / 331.60 vs 9.96 / 418.91 vs 12.58; horizon 120 411.61 vs 11.78 / 464.47 vs 13.02 / 332.44 vs 9.65 / 430.69 vs 12.30; horizon 240 436.16 vs 12.15 / 543.24 vs 14.65 / 312.82 vs 8.88 / 404.02 vs 11.38. The original skew rule is saturated at +-20 times its dict scalar on most days, so it is a sign signal; the fixed forecast sits at about 10. Chapter 22 (`value` default 7.27 inside, no rule-level cap, then x7.27 again, combined cap at +-20; `22` and `22@BUG-017+BUG-019`, the second also carries BUG-019): aggregate Sharpe ratio, original vs port 0.0317 vs 0.0099 (SP500 -0.1437 vs -0.1332, EUROSTX 0.2281 vs 0.2305, US10 0.0389 vs 0.0902, US2 0.0111 vs -0.0622); BUG-017 alone (the port with BUG-019 undone) gives 0.0159, so BUG-019 alone moves it by -0.0060. Mean absolute rule forecast before the combined cap, original vs fixed, SP500 / EUROSTX / US10 / US2: 86.98 vs 11.96 / 86.47 vs 11.86 / 32.81 vs 4.56 / 33.72 vs 4.67 (the original is about 7.3 times the fixed one; the equity rules sit near the book's target of 10, the bond rules a little under it).

### BUG-018 - relative carry scales a difference of capped forecasts by 50
**Location:** `chapter20.py:145-167` (`relative_carry`; median helpers at `:170-205`), recipe 20 `list_of_rules = [dict(function=relative_carry, span=90, scalar=50)]` at the `__main__` block; AFTS chapter 20.
**Symptom:** `relative_carry` starts from `calculate_forecast_for_carry`, which already multiplies the smoothed vol-adjusted carry by 30 and caps it at +-20, subtracts the class median of the same capped forecasts, and the runner multiplies the difference (range +-40) by 50 again. The pre-cap forecast has a mean absolute value of 125-175 and the combined forecast is capped at +-20, so it is saturated for most dates. The median helpers also drop the rule's `span` (their default of 90 equals the recipe's, so no effect here).
**Intended behaviour:** Unclear. The book's forecast scalars target an average absolute forecast of 10. The candidate fix is 50 x (own smoothed vol-adjusted carry - class median of the smoothed vol-adjusted carry), capped at +-20 (exact zeros -> NaN kept).
**Root cause:** The scalar 50 is applied on top of a forecast that is already scaled and capped.
**Resolution:** open: the original behaviour is kept. The candidate fails the scale test (m3 decision rule: adopt only if the mean absolute pre-cap forecast lies in [5, 20] for every instrument while the original lies outside it for at least one): the fix gives 4.16 for SP500 and EUROSTX, below 5.
**Scale test** (mean absolute rule forecast before any cap over non-NaN dates; both columns with BUG-004 fixed, from the `20@BUG-004` and `20@BUG-004+BUG-018` set-ups):

| instrument | original (non-NaN dates) | candidate fix (non-NaN dates) |
|---|---|---|
| SP500 | 124.68 (2230) | 4.16 (2230) |
| EUROSTX | 124.68 (2230) | 4.16 (2230) |
| US10 | 175.08 (5087) | 10.31 (5874) |
| US2 | 175.08 (5087) | 10.31 (5874) |

(Two-member classes: the median is the mean, so the two members of a class are exact opposites.) The bond count differs (5087 vs 5874) because on 787 days both bond carry forecasts sit at the same +-20 cap in the original, so their difference is exactly 0 and becomes NaN; the candidate's forecasts are not capped before the difference, so they differ on those days. The original is outside [5, 20] everywhere; the candidate is outside it for the two equity instruments, so it is not adopted.
**Fix location:** none. `afts3.forecasts.rules.cross_sectional.cross_sectional_carry` keeps the original behaviour (own `carry_forecast` minus `median_class_carry`, zeros -> NaN, x50, no rule-level cap; the combined forecast is capped by the engine), with `span` forwarded to the median. Test: `test_cross_sectional_carry_pins_bug_018_behaviour_on_hand_values`. Recipe 20 matches `20@BUG-004` and differs from `20` in `forecast__us10`.
**Effect on results:** Aggregate Sharpe ratio: original (`tests/fixtures/golden/20`) -0.2558; BUG-004 only (`20@BUG-004`, the port) -0.2277; BUG-004 and the BUG-018 candidate (`20@BUG-004+BUG-018`) -0.2516 (EUROSTX 0.1442, SP500 -0.1140, US10 -0.2000, US2 0.0617).

### BUG-019 - value smooths with a centre of mass instead of a span
**Location:** `chapter22.py:77` (`calculate_forecast_for_value`); AFTS chapter 22.
**Symptom:** `forecast.ewm(smooth, min_periods=1).mean()` passes `smooth=32` as the first positional argument of `ewm`, which is `com`, so the smoothing has span 65, not 32. The sibling rules (`chapter21.py`, `chapter24.py`) pass `span=`.
**Intended behaviour:** An EWM with span `smooth`.
**Root cause:** Positional argument to `ewm` (same pattern as BUG-004 and BUG-005).
**Resolution:** fixed
**Fix location:** `afts3.forecasts.rules.value.value_raw(relative_price, horizon_years, smooth=32)` uses `ewm(span=smooth, min_periods=1)`. Test: `test_value_smoothing_uses_span` (`tests/unit/test_value.py`); recipe 22 matches `22@BUG-017+BUG-019` and differs from `22` in `forecast__us10`.
**Effect on results:** Small. Aggregate Sharpe ratio with BUG-017 fixed, BUG-019 not (the port with `ewm(com=32)`) 0.0159 vs both fixed (`22@BUG-017+BUG-019`, the port) 0.0099; the original (both bugs) is 0.0317, see BUG-017. The mean absolute rule forecast barely changes (SP500 11.96 with `com`, 11.96 with `span`; US10 4.51 vs 4.56).

### BUG-020 - allocation weight uses the same day's returns
**Location:** `chapter16.py:143-155`; AFTS chapter 16.
**Symptom:** The weight of day t is built from rolling relative performance that includes day t's returns (the trailing window ends on day t, and the EWMA includes day t), and is then multiplied by day t's returns: a same-day look-ahead that favours whichever leg did well that day.
**Intended behaviour:** A weight known at the close of day t-1 is applied to day t's returns.
**Root cause:** The smoothed weighting is not lagged before it multiplies the returns.
**Resolution:** fixed
**Fix location:** `afts3.portfolio.allocation.allocation_weight(..., lag=1)` shifts the smoothed weight by one day; `lag=0` reproduces the original's timing. The `16@BUG-004+BUG-005+BUG-020` harness adds `.shift(1)`. Tests: `test_weight_is_lagged` (`tests/unit/test_allocation.py`) and `test_recipe_matches_fixed_original[16-16@BUG-004+BUG-005+BUG-020]` (regression).
**Test:** `test_weight_is_lagged` (`tests/unit/test_allocation.py`); recipe 16 matches the fixed golden and differs from `16` in `perc_return_allocated`.
**Effect on results:** Fixed results differ and the apparent skill disappears. Sharpe ratio of the allocated portfolio, original (`tests/fixtures/golden/16`) vs port (`16@BUG-004+BUG-005+BUG-020`, which carries BUG-004, BUG-005 and BUG-020 together): 0.3261 vs 0.2663; annualised mean 3.73% vs 3.05%; maximum drawdown 0.337 vs 0.362. The legs themselves: trend 0.4089 (both), carry 0.1696 vs 0.1704 (BUG-004 only). BUG-020 alone, on the port with BUG-004 and BUG-005 fixed (`lag=0` vs `lag=1`): Sharpe ratio 0.2919 (`lag=0`) vs 0.2663 (`lag=1`), annualised mean 3.35% vs 3.05%, maximum drawdown 0.348 vs 0.362.

### BUG-021 - EWMAC of a normalised price is divided by the price-point vol
**Location:** `chapter17.py:58-65` (`calculate_normalised_price`), reused by `chapter18.get_normalised_price_for_asset_class` and `chapter19.relative_price_for_instrument`; the forecast comes from `chapter11.calculate_forecast_for_ewmac`, which divides by `stdev_ann_perc.daily_risk_price_terms()`.
**Symptom:** The normalised, asset-class and relative prices are cumulated `100 x return / daily price vol`, so they are in units of 100 daily vols. The EWMAC of such a price is then divided again by the instrument's daily vol in price points, which is the right normaliser only for an EWMAC of the raw price. The forecast size therefore depends on the price level (and the price-vol ratio) of the instrument: EUROSTX is near the intended scale, while US2, US10 and GAS_US are two to three orders of magnitude too large and sit at the cap on most days.
**Intended behaviour:** Not evidenced. The normalised price already removes volatility, so the divisor was probably meant to be dropped or replaced by a scale free of the price level; the book text was not checked.
**Root cause:** The chapter 17 price is passed through the unchanged chapter 11 forecast function.
**Resolution:** open
**Fix location:** n/a. Behaviour is kept (`afts3.forecasts.rules.prices`: `normalised_trend`, `asset_class_trend`; `afts3.forecasts.rules.cross_sectional.cross_sectional_momentum`) for golden-master parity (recipes 17 to 19 match the original).
**Scale test (M3):** mean absolute forecast before any cap over the non-NaN dates, per instrument, for EWMAC 16, 32 and 64 (chapter 7 scalars), behaviour as ported; the book's scalars target 10. For reference, the plain EWMAC of the adjusted price with the same scalars averages SP500_micro 8.52, EUROSTX 7.34, US10 9.32, US2 11.00.

| recipe | instrument | 16 | 32 | 64 | average |
|---|---|---|---|---|---|
| 17 normalised | SP500_micro | 132.67 | 134.25 | 137.22 | 134.71 |
| 17 normalised | GAS_US | 17373.63 | 17745.40 | 18456.48 | 17858.50 |
| 18 asset class | SP500_micro | 131.61 | 132.98 | 135.50 | 133.36 |
| 18 asset class | EUROSTX | 21.67 | 23.04 | 24.95 | 23.22 |
| 18 asset class | US10 | 2208.93 | 2315.65 | 2454.62 | 2326.40 |
| 18 asset class | US2 | 10827.26 | 11482.65 | 13071.21 | 11793.70 |
| 19 relative | SP500_micro | 13.46 | 12.31 | 12.04 | 12.60 |
| 19 relative | EUROSTX | 8.31 | 7.74 | 8.00 | 8.02 |
| 19 relative | US10 | 590.95 | 659.56 | 720.69 | 657.07 |
| 19 relative | US2 | 3382.97 | 3686.37 | 3862.87 | 3644.07 |

Share of days the final combined forecast sits at +-20 (non-NaN days): recipe 17 SP500_micro 61.8%, GAS_US 72.8%; recipe 18 SP500_micro 60.0%, EUROSTX 34.6%, US10 73.8%, US2 74.1%; recipe 19 SP500_micro 10.8%, EUROSTX 4.4%, US10 74.4%, US2 75.6%. No candidate fix was evaluated (the intended normaliser is not evidenced), so the original stays.
**Effect on results:** Recipes 17 to 19 reproduce the original. Sharpe ratio of the aggregate (golden): recipe 17 0.4382, recipe 18 0.5323, recipe 19 0.3343. Positions are close to binary (+-20) for the large-price instruments, so these results say little about normalised or relative trend as such.

### BUG-022 - two acceleration rules with the same fast span
**Location:** `chapter23.py:127-128` (the `list_of_rules` in `__main__`); AFTS chapter 23.
**Symptom:** The rule list has `dict(function=accel, fast_span=16, scalar=1.87)` and `dict(function=accel, fast_span=16, scalar=1.90)`: the same span twice with scalars that differ only slightly, while no rule uses span 8. The book's acceleration scalars are listed for spans 8, 16, 32 and 64, so the first of the pair was probably meant to be `fast_span=8`.
**Intended behaviour:** Not evidenced (the book text was not checked): four distinct spans, most likely 8, 16, 32 and 64.
**Root cause:** Probably a typo in the example's rule list.
**Resolution:** open: the original rule list is kept in `examples/configs/ch23_acceleration.yaml` (with a comment) so that recipe 23 reproduces the original; the rule's `fast_span` choices include 8 should a user want the distinct set.
**Fix location:** none.
**Effect on results:** none (kept). The duplicate gives the (16) acceleration twice the weight of the others in the equal-weight average.

### BUG-023 - a missing optimal position makes every instrument go to zero
**Location:** `chapter25objects_and_functions.py:383-395` (`which_assets_have_data`); used by `chapter25.optimisation_for_single_period`; AFTS chapter 25.
**Symptom:** The function checks covariance, price, FX and cost, but not the instrument's unrounded optimal position. If one instrument has a NaN optimal position while the others are fine, the NaN enters the weight vector, the tracking error and so the objective is NaN, every comparison `new < current` is False, the greedy search stops at its zero starting weights and **all** instruments are set to zero that day.
**Intended behaviour:** An instrument without the data to be optimised is treated as without data (position 0) while the others are still optimised, as the original does for a missing price, FX, cost or covariance.
**Root cause:** The optimal position is missing from the list of data checks.
**Resolution:** fixed
**Fix location:** `afts3.trading.optimisation.optimise_positions` (the data check in `_optimise_arrays`) counts an instrument with a NaN optimal position as without data. Tests: `test_nan_optimal_only_affects_its_instrument` (the others are optimised as if the instrument were absent) and `test_no_data_keeps_previous` in `tests/unit/test_optimisation.py`.
**Effect on results:** None on the recipes: NaN optimal positions occur only in the warm-up, before a covariance exists, when no instrument has data anyway.

### BUG-024 - the search direction is the sign of the weight, then multiplied by the weight per contract
**Location:** `chapter25objects_and_functions.py:246` (`direction_as_np = np.sign(unrounded_optimal_position_weights_as_np)`), `chapter25.py:239-245` and `chapter25_with_costs_and_buffering.py:194-200` (`incremented_solution[i] + per_contract_value[i] * direction[i]`); weight per contract at `chapter25objects_and_functions.py:85-111` (multiplier x FX x price / capital); AFTS chapter 25.
**Symptom:** The direction is the sign of the optimal *weight* and the step is `weight_per_contract * direction`. With a negative price (crude oil, April 2020) both the weight and the weight per contract are negative, so the signs cancel and each one-contract step moves away from the optimum: the search never improves and the position is always 0.
**Intended behaviour:** Step one contract towards the optimal position: direction is the sign of the optimal *position* (contracts), and the step in weight terms is its weight per contract.
**Root cause:** The sign is taken from the weight, which already carries the sign of the price.
**Resolution:** fixed
**Fix location:** `afts3.trading.optimisation.OptimisationInputs.direction` (sign of the optimal position, set in `_optimise_arrays`) and `greedy_weights` (step = weight per contract × direction). Test `test_negative_price_keeps_direction` in `tests/unit/test_optimisation.py`.
**Effect on results:** None: the data holds no negative prices, so both signs agree.

### BUG-025 - an interior gap in an instrument's data liquidates it for a day
**Location:** `chapter25objects_and_functions.py:370-395` (`which_assets_have_data`, `keys_with_data_in_dict`) reading each date's row through `correlation_estimate.get_row_of_series_before_date` (lines 320-332); AFTS chapter 25.
**Symptom:** The optimiser reads the last row strictly before the date and counts an instrument as without data when that row's price, FX, cost or optimal position is NaN. A NaN in the middle of an instrument's history (US5 has 205 NaN prices since 2000) therefore sets its position to 0 for that day, and the next day it is bought back: round trips that cost money and move the portfolio. Measured on the port before the fix (US5 and US10, 0.5 each, ewmac 16/32/64, IDM 1.5, FDM 1.03, costs off): 157 one-day liquidations (a 0 between two equal non-zero positions) with capital 50 000 (244 of 1 405 US5 contracts traded are the round trips) and 36 with capital 1 000 000 (2 050 of 23 439).
**Intended behaviour:** "Without data" means an instrument that has not started yet. The chapter 8 buffering forward-fills over gaps (the position is held), so a gap does not mean the instrument cannot be held.
**Root cause:** The strict "before" lookup returns the NaN itself instead of the last known value.
**Resolution:** fixed
**Fix location:** `afts3.backtest.engine._optimise` passes optimal positions, prices, FX and unit costs without their NaNs, so each is read as the last known value strictly before the date (`values_before` and `afts3.trading.optimisation` are unchanged; BUG-023 still covers a NaN that reaches them). With `cost_multiplier` 0 the unit costs are zero, so a NaN last price cannot switch an instrument off; with a penalty a cost series with no finite value is a `ValueError`. Tests: `test_interior_nan_price_does_not_liquidate`, `test_nan_last_price_without_penalty_still_trades`, `test_nan_costs_with_penalty_raise` in `tests/unit/test_engine.py`.
**Effect on results:** None on recipes 25 and 25-costs-buffering (no NaN prices in their four instruments). On US5 + US10 (0.5 each, ewmac 16/32/64, IDM 1.5, FDM 1.03, costs off; US5 has 205 NaN prices), one-day liquidations fall from 157 to 11 and US5 contracts traded from 1 405 to 769 with capital 50 000, and from 36 to 0 and from 23 439 to 10 577 with 1 000 000. The 11 that remain are not gap effects (no NaN price within three rows): the optimum is a fractional 0.5 to 1.2 contracts and the greedy search flips between 0 and 1 for a day.

### BUG-026 - one missing pair correlation freezes the whole portfolio
**Location:** `correlation_estimate.py:351-367, 377-378` (`calculate_covariance_given_correlation_and_stdev`, `sigma_from_corr_and_std`: `np.diag(s) @ sub @ np.diag(s)`), used by `chapter25.optimisation_for_single_period`; AFTS chapter 25.
**Symptom:** Prices are forward-filled past an instrument's last date, so its weekly returns are exactly 0 over the sample of an instrument that starts later; the exponentially weighted correlation of that pair is NaN. In the matrix product 0 x NaN is NaN, so the one NaN pair spreads to every row and column, diagonals included. The optimiser then finds no instrument with data and repeats the previous positions to the end of the sample. Measured on the port before the fix (real data, capital 50 000, recipe 25 settings, five instruments SP500_micro, EUROSTX, US10, US2 and GAS_US at 0.2 each): with GAS_US cut at the end of 2003, 2010 or February 2014, or US2 cut at the end of 2010, no position changes after 2014-05 through 2022, EUROSTX is never held (0 days) and the Sharpe ratio is still reported (0.449 with GAS_US cut in 2003, 0.460 in 2010, 0.495 in February 2014, 0.511 with US2 cut in 2010).
**Intended behaviour:** An instrument that ended must not freeze the others. The author's own shrinkage step (correlation_estimate.py:274) explains the prior: "We have to do this because we sometimes get slightly non PSD matrices", towards a matrix with off-diagonal 0. A pair with real but unmeasured correlation between two instruments that both have data is treated as uncorrelated (the shrinkage prior, off-diagonal 0, so covariance 0); a NaN on the diagonal (no data for that instrument) stays NaN.
**Root cause:** The covariance is built with matrix products, which mix NaN across entries.
**Resolution:** fixed
**Fix location:** `afts3.portfolio.correlation.covariance_from_correlation` computes elementwise (`sub * np.outer(s, s)`), so a NaN stays in its own entry, and sets a NaN pair between two assets that have data to 0. `afts3.portfolio.correlation.covariance_matrices`, which the engine calls, applies the same rule to all weeks at once. Tests: `test_covariance_keeps_a_nan_pair_local`, `test_covariance_matrices_match_the_per_date_functions`, `test_portfolio_risk_with_a_missing_pair` (in `tests/unit/test_portfolio_risk.py`) and `test_instrument_that_ended_does_not_freeze_the_others` in `tests/unit/test_engine.py`.
**Effect on results:** None on recipes 25, 25-costs-buffering, tactic4 and `correlation`: all goldens are unchanged. After the fix the same four runs change positions on 633, 633, 637 and 460 days after 2014-05 (0 before) and hold EUROSTX on 844, 844, 845 and 846 days (0 before); Sharpe ratios 0.474, 0.483, 0.513 and 0.390 (0.449, 0.460, 0.495, 0.511 before; one noisy sample each, not an improvement claim).

### BUG-027 - hourly CSVs cannot be parsed
**Location:** `chapter26.py:47` (`pd_readcsv("%s_hourly.csv" ...)`, imported at `chapter26.py:26`), `pd_readcsv` at `chapter1.py:28` with `DEFAULT_DATE_FORMAT = "%Y-%m-%d"` (`chapter1.py:26`); `chapter27.py` reads through `chapter26.get_data_dict_with_hourly_adjusted`; AFTS chapters 26 and 27.
**Symptom:** `ValueError` (the stamps are `YYYY-MM-DD HH:MM:SS`): neither script runs as written.
**Intended behaviour:** Read the hourly prices with their time of day.
**Root cause:** The default date format of `pd_readcsv` is the daily one; pandas 1 parsed the longer strings leniently.
**Resolution:** fixed (the port reads Parquet)
**Fix location:** `afts3.data.parquet.ParquetRepository.hourly_prices`, tested by `tests/unit/test_repository.py::test_hourly_prices_keep_the_time_of_day` (SP500_micro starts 2013-10-15 20:00:00 and ends 2022-11-03 20:00:00, stamps are unique and sorted, with more than one hour of day) and `test_hourly_and_carry_and_returns` (a Series on a `datetime` index). The `26` and `27` golden harnesses read the CSVs with `%Y-%m-%d %H:%M:%S` (`meta.workarounds`).
**Effect on results:** None; the script fails before producing results.

### BUG-028 - daily values are used on their own date by the hourly bars
**Location:** `chapter26.py:467-490` (`calculate_equilibrium`, `calculate_sigma_p`: daily series reindexed onto the hourly index with `method="ffill"`), `chapter26.py:295-297` (lookup of the average position); `chapter27.py:180-190` (`current_ewmac_sign`, `current_vol_atten`); AFTS chapters 26 and 27.
**Symptom:** Daily rows are stamped at midnight but hold a price from later that day, at a time of day that varies by year and instrument (NOTE-026), so every hourly bar of day t sees day t's daily price, volatility, average position, EWMAC and attenuation before they exist: look-ahead of up to a day. How large it is depends on the year: in 2021-22 the daily price is the last hourly price of the day (sp500: equal on 97.6% and 95.7% of days, median gap 0.0), so the whole day is looked ahead; in 2019-20 the daily sp500 price is an early-morning price (best-matching hour 04:00 and 07:00; its daily change correlates 0.46 and 0.61 with the previous day's last-hourly change and 0.41 and 0.32 with the same day's), so the look-ahead is smaller than in 2021-22; 2018 is ambiguous (the nearest hour is 22:00, but the change also correlates 0.48 with the previous day's last-hourly change against 0.53 with the same day's, so the daily price may mix sources); before 2018 the daily price matches no hourly price exactly (sp500 median gap to the best-matching hour 2.9 to 5.1 index points for 2013-17, e.g. 3.1 in 2014 and 3.9 in 2016, with that hour at 15:00-17:00; the table is in NOTE-026). The finding does not depend on the time of day: a daily value stamped at midnight of day t is a price from later on day t, and the bars before it cannot know it. The consequence is measured by the lagged result below (net -1.279 becomes -2.081): the original is flattered by information from the future.
**Intended behaviour:** The code reads everything strictly before the bar (`get_row_of_series_before_date`), so a daily value should only count once its day is over: known from the next midnight. That is causal whatever the time of day, and more conservative than necessary where the daily price is an early-morning price (sp500 2019-20), because the information of that day's later hours is not used until the next day.
**Root cause:** Daily stamps at 00:00 are earlier than the price they carry.
**Resolution:** fixed for chapters 26 and 27: the equilibrium, the price vol and the average position of the strategy, and the overlay's trend sign and attenuation, all through `known_next_day` (on the NaN-dropped daily series, so the last known value is used; a NaN trend forecast therefore keeps the last known sign, where the original would compare the NaN sign with the position and close it with a market order)
**Fix location:** `afts3.timeseries.known_next_day` used by `afts3.forecasts.rules.mean_reversion.equilibrium` and `price_vol` and by the strategy for the average position, trend sign and attenuation; tests `test_known_next_day_weekend_uses_friday`, `test_known_next_day_shifts_stamps_not_values` and `test_equilibrium_ignores_same_day_price` (`tests/unit/test_timeseries.py`, `tests/unit/test_mean_reversion.py`) and `test_changing_a_day_does_not_change_that_days_orders` (`tests/unit/test_event_mean_reversion.py`; the strategy applies `known_next_day` to the average position in `run_mean_reversion`, and `tests/regression/test_recipes_ch26_27.py::test_recipe_26_matches_fixed_original` reproduces the 8 721 trades of `26@BUG-028` exactly). Variant goldens `26@BUG-028`, `27@BUG-028`, `27@BUG-028+BUG-029` stamp the series one calendar day later (the daily average position, EWMAC, attenuation and both patched functions; cost deflation keeps the unshifted vol).
**Effect on results:** sp500 recipe 26 (golden, original with fixed capital 100 000): 9 371 trades, net -1.279, monthly SR -1.03 becomes 8 721 trades, net -2.081, SR -1.55 (us10: -2.466 / -1.82 becomes -3.199 / -2.06; us2: -1.412 / -1.28 becomes -1.867 / -1.43, with the series stamped one calendar day later as in the variant goldens (the US2 Sharpe is the monthly `sharpe_ratio` of `perc_return`, -1.4348, re-measured with the package's `run_mean_reversion` on the US2 data and the US2 settings of `MEAN_REVERSION_SETTINGS`, 7 770 trades, net -1.867 as the replica; an earlier version of this entry said -1.44); us10 and us2 come from a scratch replica of the original loop that reproduces the sp500 goldens exactly, trade counts and P&L). Recipe 27: 16 480 trades, net -11.553, SR -2.14 becomes 16 230, -14.247, -2.23 (goldens `27`, `27@BUG-028`). The fix removes a look-ahead that flattered the strategy.

### BUG-029 - the overlay posts limit orders against the trend
**Location:** `chapter27.py:112-176` (`calculate_orders_given_forecast_and_positions_and_overlay`); AFTS chapter 27.
**Symptom:** With the forecast zeroed (mean reversion disagrees with the EWMAC sign) the function still posts a buy and a sell limit around the current position, so positions are opened against the trend; the next bar the position is "not of the trend's sign" and the function closes it with a market order. Measured on sp500 with the replica (counting the market orders posted by the first branch, which close a position against the trend): 6 620 closing market orders against 16 230 trades with BUG-028 fixed (net -14.247, SR -2.23), and 6 686 against 16 480 trades as written (net -11.553, SR -2.14).
**Intended behaviour:** The overlay is meant to trade mean reversion only in the trend's direction: the same function closes any position against the trend at its start.
**Root cause:** The limit orders are not filtered by the direction of the position they would create.
**Resolution:** fixed: an order whose resulting position would be opposite to the trend sign is not posted (a resulting position of 0 is always allowed)
**Fix location:** `afts3.backtest.event.mean_reversion.mr_orders_with_overlays` drops orders whose resulting position is opposite to the trend (a resulting position of 0 is allowed); tests `test_overlay_never_posts_order_against_trend` (`tests/unit/test_event_mean_reversion.py`) and `test_overlay_positions_never_oppose_lagged_trend` (`tests/regression/test_recipes_ch26_27.py`, full SP500_micro run: 3 129 trades, as the golden `27@BUG-028+BUG-029`). The variant golden `27@BUG-028+BUG-029` drops limit orders with `position + qty != 0` and `sign(position + qty) != ewmac_sign`.
**Effect on results:** sp500: 16 230 trades, net -14.247, SR -2.23 becomes 3 129 trades, net -0.586, SR -0.61 (both with BUG-028 fixed, the series stamped one calendar day later; us10 -26.489 / -2.56 becomes -0.742 / -1.05 and us2 -12.399 / -2.30 becomes -0.604 / -0.88, from the replica, which reproduces the sp500 goldens exactly; the replica posts no orders on bars with coinciding limits (BUG-030) so that us2 runs). The strategy still loses money. The -14.247 is not only the cost of the churn: in the unfiltered run 6 583 marketable limit fills paid 13.50 of capital beyond the price tested (NOTE-023, chapter 27 paragraph), and with those fills at the price tested the net is -0.748; the filter is still right by intent (it removes orders the overlay never meant to post), and its measured gain is smaller than the headline suggests.

### BUG-030 - coinciding limits crash the simulator
**Location:** `chapter26.py:350-393` (`calculate_orders_given_forecast_and_positions`: buy and sell limits rounded to the tick), `chapter26.py:514-536` (`fill_list_of_orders` raises "Impossible for multiple trades to be filled at a given level!"), `chapter27.py:143-176`; AFTS chapters 26 and 27.
**Symptom:** When the tick is coarse against the spacing between position levels (us2: tick 1/256 against a level spacing of 0.014 price points on average, less with the overlay attenuation), the buy and sell limits round to the same price (coinciding limits). When the next hourly price is at that level both fill and the original raises (us2 with overlays, 2020-10-12 18:00, both limits at 108.93359375). Replica count of bars with coinciding limits: 314 for us2 as written in chapter 27, 363 and 369 with BUG-028 and BUG-028+BUG-029 fixed; 0 for sp500 and us10. Book 07.3 counts 356 such bars on us2 and, of them, 37 where the next price sits on the level and both would fill; the 356 differs from the replica's 369 because the two runs follow different paths (the notebook runs the package's strategy, which skips the coinciding pairs, and asks at each bar what the original's rules would post; the replica follows the original's own positions up to its first crash point and counts differently), so positions and levels differ.
**Intended behaviour:** At most one fill per bar; two orders at one level are an error of the order logic, not a state to reach.
**Root cause:** No check after rounding.
**Resolution:** fixed
**Fix location:** `afts3.backtest.event.mean_reversion.mr_orders` drops a buy and a sell limit that coincide or cross after rounding. The check runs after the +-20 forecast filter (and, in chapter 27, after the trend filter), so a single remaining limit is still posted, as in the original; tests `test_coinciding_limits_are_not_posted` and `test_single_limit_left_by_the_cap_is_posted_even_if_pair_coincides` (`tests/unit/test_event_mean_reversion.py`); the same check in `afts3.backtest.event.mean_reversion.mr_orders_with_overlays`, tested by `test_overlay_pair_that_coincides_is_not_posted` (`tests/unit/test_event_mean_reversion.py`) and `test_us2_overlay_runs` (`tests/regression/test_recipes_ch26_27.py`). Golden `26@BUG-028` still reproduced exactly with this order of checks (8 721 trades).
**Effect on results:** None on the recipes (sp500 has no such bar); us2 chapter 27 runs instead of raising.

### BUG-031 - a NaN limit price or forecast is not an error
**Location:** `chapter26.py:585-597` (`fill_limit_order`: `current_price > limit_price` and `<` are False for a NaN limit), `chapter26.py:364` (`int(np.round(nan))`); AFTS chapter 26.
**Symptom:** A NaN limit price compares False both ways, so the order fills at NaN; a NaN forecast raises `ValueError: cannot convert float NaN to integer` with a message unrelated to the cause.
**Intended behaviour:** An order is placed only from valid inputs; a bar with a missing equilibrium, vol or average position posts nothing and the position is held. Every daily input (equilibrium, price vol, average position, trend sign, attenuation) carries its last known value over NaN rows (`align_to_index`, or `dropna` before `known_next_day`); nothing is posted only before the first value. The original would crash on a NaN average position (the NaN forecast above) and close the position on a NaN trend sign.
**Root cause:** No input checks.
**Resolution:** fixed (order side in `afts3.backtest.event.orders` and `afts3.backtest.event.simulator`; strategy side in `afts3.backtest.event.mean_reversion`)
**Fix location:** `afts3.backtest.event.orders.Order` (`ValueError` for a limit order without a finite price; tests `test_limit_order_needs_finite_price`, `test_order_qty_must_be_integer`), `afts3.backtest.event.simulator.simulate_trades` (a NaN hourly price skips the bar, `test_nan_price_keeps_pending_orders`), `afts3.backtest.event.mean_reversion.mr_orders` (no orders from a non-finite input, a non-positive price vol or a non-positive average position; tests `test_no_orders_without_valid_inputs_non_finite` and `test_no_orders_without_valid_inputs_non_positive` in `tests/unit/test_event_mean_reversion.py`).
**Effect on results:** None on the recipes.

### BUG-032 - the VIX12 spread's vol is estimated from percentage returns
**Location:** `chapter30.py:148-151` (the spread's `calculate_variable_standard_deviation_for_risk_targeting_from_dict(...)` passes no `use_perc_returns`, so the default `True` of `chapter4.py:100` applies); AFTS chapter 30.
**Symptom:** The synthetic price VIX12 (-1 x VIX_C2 + 1 x VIX_C1) is at or below zero on 3 168 of its 4 069 days (minimum -3.10), so a percentage return (price change divided by a price near or below zero) is meaningless and the vol estimate is unusable. Position sizes follow it: the realised annualised std of the returns is 2.763 against the 0.10 target (net 12.099, Sharpe 0.28).
**Intended behaviour:** Vol from price differences, as everywhere else for a synthetic price: `chapter28.py:164` passes `use_perc_returns=False,  ## otherwise will cause problems`, so does `chapter29.py:76`, and so does the triplet of the same script (`chapter30.py:78`). The spread block lost the argument.
**Root cause:** Missing argument (copy of the block without the line).
**Resolution:** fixed (a config with a synthetic instrument must set `vol.use_perc_returns: false`, otherwise a `ValueError` cites BUG-032; `examples/configs/ch30_calendar_vix_spread.yaml` sets it)
**Fix location:** `afts3.config.models` (validator of `StrategyConfig`, `synthetic` with `vol.use_perc_returns`); tests `test_synthetic_requires_price_vol` (`tests/unit/test_config.py`) and `test_vix12_realised_vol_near_target` (annualised std of `perc_return__VIX12` below 0.25, against 2.763 for the original as written); recipe `30-spread` against `30-spread@BUG-004+BUG-032` in `tests/regression/test_recipes_ch28_30.py`.
**Effect on results:** VIX12, net sum of daily returns (capital 2 000 000), Sharpe, annualised std, mean |forecast|, trade days; each measured on the original under pandas 2 (the fixtures `30-spread` and `30-spread@BUG-004+BUG-032`, and a scratch script for the other two rows, not committed): as written 12.099 / 0.28 / 2.763 / 9.46 / 2 425; BUG-032 only 0.780 / 0.29 / 0.168 / 13.88 / 2 173; BUG-004 only 13.461 / 0.27 / 3.126 / 9.56 / 2 539; both fixed 0.836 / 0.33 / 0.158 / 13.74 / 2 382. The mean |forecast| lies in [5, 20] in all four runs. The fixed realised vol of 0.158 is above the 0.10 target; that was measured, not explained, and no reason is claimed here (the vol estimate, the buffering and the equal-weight forecast combination all stand between the target and the realised figure, and none was isolated).

### NOTE-001 - costs deflated by final volatility
**Location:** `chapter5.py:177-178` (`final_stdev = stdev_daily_price[-1]`, `cost_deflator = stdev_daily_price / final_stdev`); AFTS chapter 5.
**Symptom:** Historical costs are scaled by `vol_t / vol_last`, using the final value (future information).
**Intended behaviour:** Deliberate: the book assumes costs proportional to volatility. Not a bug.
**Root cause:** Method choice. See spec section 13, C2.
**Resolution:** kept
**Fix location:** `afts3.trading.costs.deflated_cost_per_contract`, behaviour kept; covered by `tests/unit/test_costs.py::test_deflated_costs_scale_with_vol`.
**Effect on results:** None by default. In chapter 25 the same deflation feeds the optimiser's cost penalty and so changes trading decisions, not only reported costs: see NOTE-015.

**Chapter 26 (`chapter26.py:600-628`, `calculate_perc_returns_from_trade_list`):** the same `calculate_perc_returns_with_costs` is used on the trades, so the commission of each fill is deflated by `vol_t / vol_last`. Kept; the golden harness leaves the unshifted vol object for the deflation also in the BUG-028 variants (the vol is a `standardDeviation` Series subclass, which must not be replaced).

### NOTE-002 - carry calendar differs from price calendar
**Location:** `*_carry.csv` vs `*.csv` data; `chapter10.py:173-180` (`ann_carry.ffill() / ann_price_vol.ffill()`); AFTS chapter 10.
**Symptom:** SP500 carry has 261 dates that are not in the daily prices and GAS_US has 311 (mostly US holidays, where the price is NaN). US10 carry `price` equals the previous trading day's daily `current` on 9676 of 10096 overlapping days (stamped one business day late). SP500 carry ends 2022-09-09 while daily prices end 2022-09-30.
**Intended behaviour:** Not stated; the data is passed through unchanged because golden masters depend on it.
**Root cause:** Source data, not a code defect.
**Resolution:** kept
**Fix location:** none (data unchanged). The original computes carry forecasts on the union of the carry and price dates, forward-filling both; the port must reproduce that.
**Effect on results:** None, if the port reproduces the union-then-ffill behaviour.

### NOTE-003 - ETHANOL sr_cost outlier
**Location:** `instrument_config.csv` (`SR_cost` column, ETHANOL row); AFTS chapter 5/Part II instrument selection.
**Symptom:** ETHANOL `sr_cost` = 14.38 (every other instrument with a value is at most about 0.19).
**Intended behaviour:** Unknown; looks like an outlier or a unit error in the source data.
**Root cause:** Source data.
**Resolution:** kept
**Fix location:** none; passed through unchanged. Flag for Part II instrument selection.
**Effect on results:** None yet; any cost-based instrument selection would treat ETHANOL as extremely expensive.

### NOTE-004 - P&L on unrounded positions, costs on rounded trades
**Location:** `chapter1.py:51` (`calculate_perc_returns`, P&L of `position_contracts_held`) and
`chapter5.py` (`calculate_costs_deflated_for_vol` rounds the position before differencing); AFTS
chapters 1 and 5.
**Symptom:** P&L is computed on fractional (unrounded) positions, while trading costs are charged on
trades of the rounded position. A real account can only hold whole contracts.
**Intended behaviour:** Deliberate simplification in the original: fractional positions give a
smoother P&L that is closer to what a large account would earn. See spec section 13, C3.
**Root cause:** Method choice.
**Resolution:** kept
**Fix location:** behaviour kept in `afts3.backtest.pnl.perc_returns_with_costs` and
`afts3.analytics.returns.perc_returns` (unrounded P&L) and `afts3.trading.costs.historic_costs`
(rounded trades); covered by the golden-master regression tests and
`tests/unit/test_costs.py::test_historic_costs_use_rounded_trades`. A `round_positions` option is
planned.
**Effect on results:** None (faithful to the original). Small accounts holding a few contracts
would see different P&L if positions were rounded.

### NOTE-005 - unbuffered carry positions on carry-only dates
**Location:** `afts3.backtest.engine.run_backtest` (no original counterpart); AFTS chapters 10 and 11.
**Symptom:** With a carry rule and `position_management: {method: none}`, the position is NaN on
carry-only dates (the working index is the union of carry and price dates, NOTE-002, but the
average position exists on price dates only). On the next price date `position.shift(1)` is NaN, so
that day's P&L and trading cost were NaN and counted as zero in the portfolio sum. Recipe 10's
config with `method: none` lost 249 of 10 132 SP500_micro and 272 of 8 068 GAS_US daily returns
after the first position (aggregate annualised mean 2.44%).
**Intended behaviour:** Every price date after the first position has a return. The originals
always buffer when carry is used (chapters 10 and 11), and buffering holds the position across
carry-only dates, so there is no original unbuffered reference; the buffered path loses only one
day, as the original does.
**Root cause:** Positions are not carried over the carry-only rows of the working index.
**Resolution:** fixed
**Fix location:** `afts3.backtest.engine._hold_over_unpriced_rows`, used only in the unbuffered
path: on rows without a price the last price date's position is held. The buffered path (and the
recipe 10/11 golden masters) is unchanged. Tests: `test_unbuffered_carry_holds_position_over_carry_only_dates`,
`test_buffered_carry_result_unchanged` (`tests/unit/test_engine.py`, using
`tests.fakes.CarryCalendarRepository`).
**Effect on results:** Unbuffered carry configs only: recipe 10's config with `method: none` now
has no missing returns (aggregate annualised mean 3.63% instead of 2.44%). No recipe or golden
master is affected.

### NOTE-006 - ETHANOL returns in `example_instrument_returns` are in percent units
**Location:** `example_instrument_returns` data file, ETHANOL column; inputs of `chapter4_handcrafting.py` and `chapter4_static_instrument_selection.py`.
**Symptom:** 507 of 4620 non-NaN days have an absolute return above 50 (percent units; the worst is -66 062 on 2021-12-10). The ETHANOL/SOYBEAN correlation is 0.019 on the raw column and 0.232 once cleaned. Handcrafted weights change by at most 1/32 when cleaned. Both `4-handcrafting` and `4-selection` use the column. The risk-adjusted cost counts a roll once (`sr_cost * (rolls_per_year + turnover)`), which is faithful to the original.
**Intended behaviour:** Not stated; the data is passed through unchanged because golden masters depend on it.
**Root cause:** Source data, not a code defect.
**Resolution:** kept
**Fix location:** none (data unchanged, kept for fidelity).
**Effect on results:** Small: weights move by at most 1/32 against a cleaned series.

### NOTE-007 - weekly covariance grid runs past the end of some price series
**Location:** `correlation_estimate.py` (weekly grid and covariance fit); AFTS chapter 25.
**Symptom:** The weekly grid runs to 2022-10-31, while SP500_micro and US10 prices end 2022-09-30 (EUROSTX and US2 end 2022-11-03). The last 4 weekly returns of the first two are exactly 0 and their sigma is frozen for those dates.
**Intended behaviour:** Not stated; faithful to the original.
**Root cause:** The grid spans the union of all price calendars and the prices are forward-filled.
**Resolution:** kept
**Fix location:** none (`afts3.portfolio.correlation.weekly_index` and `weekly_percentage_returns` reproduce it).
**Effect on results:** Negligible: four weeks at the end of the sample.

### NOTE-008 - double_v leaves +20 at 20 and maps -20 to 0
**Location:** `chapter12.py:130-145` (`double_v`, used for the span-2 rule); AFTS chapter 12.
**Symptom:** The masks are `> 20 -> 0`, `< -20 -> 0`, `[-20, -10) -> -2f - 40`, `[-10, 10) -> 2f`, `[10, 20) -> -2f + 40`.
A forecast of exactly +20 matches no mask and stays 20 (a V-shape would give 0), while exactly -20 maps to 0.
**Intended behaviour:** A double-V: forecasts beyond +-20 are zeroed, so +20 would be expected to map to 0 like -20.
**Root cause:** Half-open intervals at the upper edge.
**Resolution:** kept
**Fix location:** `afts3.forecasts.rules.trend.double_v` reproduces it; test `test_double_v_hand_values`.
**Effect on results:** Negligible: a continuous forecast is exactly +20 with probability ~0.

### NOTE-009 - allocation leg weights do not sum to one
**Location:** `chapter16.py:152-155` (`ewmac * 0.6 * w + carry * 0.4 * (1 - w)`); AFTS chapter 16.
**Symptom:** The two leg weights are 0.6·w and 0.4·(1−w), which sum to 0.6·w + 0.4·(1−w) = 0.4 + 0.2·w, so they lie in [0.4, 0.6] and never sum to 1 (at w = 0.5 they sum to 0.5; at w = 1 to 0.6 and at w = 0 to 0.4), so the portfolio's risk varies with the weight.
**Intended behaviour:** Starting weights of 0.6 and 0.4, tilted by the performance signal.
**Root cause:** Not a defect in the arithmetic: the starting weights are multiplied by w and 1−w rather than renormalised.
**Resolution:** kept
**Fix location:** `afts3.portfolio.allocation.allocate_between_strategies` reproduces it; tests `test_allocation_hand_values` and `test_leg_weights_never_sum_to_one`.
**Effect on results:** None (the port uses the same formula).

### NOTE-010 - chapter 12 FDM table is the trend table
**Location:** `chapter12.py:97` (`FDM_DICT = {1: 1.0, 2: 1.03, 3: 1.08, 4: 1.13, 5: 1.19, 6: 1.26}`); AFTS chapter 12.
**Symptom:** Six trend rules get a diversification multiplier of 1.26, whereas the combined table used from chapter 11
on gives 1.27 for six rules.
**Intended behaviour:** The book's trend-only table.
**Root cause:** Not a defect: the table is local to chapter 12 and equals `afts3.forecasts.scaling.FDM_TABLES["trend"]`.
**Resolution:** kept
**Fix location:** `examples/configs/ch12_adjusted_trend.yaml` sets `fdm_table: trend`.
**Effect on results:** None (the port uses the same table).

### NOTE-011 - original buffers positions on dates without a price
**Location:** `chapter8.apply_buffering_to_positions` as used by `chapter18.py` and `chapter19.py` `__main__` (and any later universe recipe); `chapter28.py:120` (the base's FX series, hence the base's price calendar) for recipes 28-30.
**Symptom:** The forecast lives on the union of the class members' dates, so the position (forecast x average position) and its buffering run over that union: the buffered position is held on dates where the instrument has no price, and is 0 before its first price (EUROSTX before 2014, US2 before 1982-09). Recipes 28-30: positions are sized with the base component's FX series, so `average_position`, `position`, `perc_return` and `buffered_position` live on the base's price calendar, which is longer than the synthetic's (NOTE-028).
**Intended behaviour:** Not stated; a side effect of the class price's wider index.
**Root cause:** Index mismatch between the forecast and the instrument's prices; the original multiplies and buffers on whatever index results.
**Resolution:** deviation (port design)
**Fix location:** n/a. The engine works on each instrument's own price index (Review Focus: no spurious rows), so `buffered_position` is NaN on unpriced dates. The regression tests skip only rows that are NaN and absent from the instrument's price index (`unpriced_rows_ok`, `tests/golden.py`); for recipes 28-30 (`tests/regression/test_recipes_ch28_30.py`) the port's outputs are first reindexed onto the golden's index, after asserting that they have no dates outside it.
**Effect on results:** None on forecast, position, returns or stats (identical to the golden); only `buffered_position` differs, and only on unpriced dates. Recipes 28-30: the port keeps every output on the synthetic's dates; the golden has NaN on the base-only dates for `average_position`, `position` and `perc_return`, and 0 (before the synthetic starts) or the last value (afterwards) for `buffered_position`. Recipe 30 has base-only dates too: the golden's 4 169 dates against the port's 3 785 (`VIX123`) and 4 069 (`VIX12`); the port has none outside the golden. `VIX123`: 384 base-only dates, of which 296 are before its `start` (2008-01-01) and 88 are later dates (2008-01-01, 2008-01-21, 2008-02-18, ... up to 2022-09-05); `VIX12`: 100 dates (2006-11-23 to 2022-09-05), 12 before 2008 and 88 from 2008. The later dates are ones where the base `VIX_C2` has no adjusted price (all 100 of VIX12's; mostly holidays; `VIX_C1` is also missing on 97 of them), so no synthetic price exists. Measured by a scratch script (not committed): golden `buffered_position__X` index minus the port's `adjusted__X` index, split at 2008-01-01, against the NaN or absent entries of `ParquetRepository().daily_prices(code).adjusted`.

### NOTE-012 - synthetic spot drops intervals ending on NaN carry rows
**Location:** `chapter14.calculate_synthetic_spot` (`chapter14.py:56`); AFTS chapter 14.
**Symptom:** The elapsed time (in years) is measured between neighbouring rows of the carry table. The interval ending on a row whose carry is NaN is dropped from the cumulative carry, which permanently offsets all later synthetic spot values. A row absent from the carry table is spanned by the next row's interval, so its carry is subtracted.
**Intended behaviour:** Not stated; the cumulative carry would be expected to cover every elapsed interval.
**Root cause:** Side effect of differencing and cumulating over the carry table's own rows.
**Resolution:** kept
**Fix location:** n/a. `afts3.forecasts.rules.prices.synthetic_spot` reproduces it.
**Effect on results:** None versus the original.

### NOTE-013 - the optimiser reads data strictly before each date
**Location:** `correlation_estimate.get_row_of_series_before_date` (lines 320-332) via `get_values_for_date_as_dict` and `chapter25objects_and_functions.get_data_for_relevant_date`; P&L lag at `chapter5.py:119-120`; AFTS chapter 25.
**Symptom:** The position labelled day t is computed from prices, FX, costs and optimal positions of the last row strictly before t, and `calculate_perc_returns_with_costs` then earns it from t+1 (`position_contracts_held.shift(1)`). A decision therefore waits one day longer than in every other recipe.
**Intended behaviour:** No look-ahead; the extra day is a conservative side effect.
**Root cause:** Strict "before" lookup combined with the usual one-day P&L lag.
**Resolution:** kept (conservative, no look-ahead)
**Fix location:** n/a. `afts3.timeseries.values_before` and `afts3.trading.optimisation.optimise_position_path` reproduce it (tests `test_values_before_is_strict_and_keeps_nan`, `test_path_uses_only_earlier_data`).
**Effect on results:** Measured on the original (2000-2022): undoing the lag (positions of day t earn from day t) raises the aggregate Sharpe ratio from 0.5688 to 0.5839 (plain) and from 0.5840 to 0.5954 (costs and buffering).

### NOTE-014 - positions on the union of all calendars
**Location:** `chapter25.dynamically_optimise_positions` (`common_index`, `chapter25objects_and_functions.py:281`, `correlation_estimate.get_common_index`); `chapter5.calculate_perc_returns_with_costs` (`chapter5.py:119-133`: costs are reindexed with ffill onto the union of the price and position dates, and P&L is NaN where there is no price); AFTS chapter 25.
**Symptom:** The optimised positions live on the union of all instruments' calendars from `DATA_START`, so some trades fall on dates when that instrument has no price. P&L there is NaN, so the cost on that date is dropped (never charged). The move over an unpriced row is earned by the position of the last unpriced row, so after a single unpriced row the extra lag of NOTE-013 disappears; after two or more in a row the position uses other instruments' data from after the instrument's last price date, a small look-ahead (one contract in total trades there in recipe 25, none in 25-costs-buffering). Same in the original. For portfolios whose calendars differ much more than in the recipes, the uncharged cost could be larger than there.
**Intended behaviour:** Not stated; a side effect of the common index.
**Root cause:** Index mismatch between the optimiser's dates and each instrument's prices.
**Resolution:** kept
**Fix location:** n/a. `manage_positions` returns the optimised positions on the common index (M4 Task 3).
**Effect on results:** Measured on the original: 43 of 2 717 contracts traded (plain; SP500 32, US10 11) and 34 of 1 939 (costs and buffering; SP500 27, US10 7) fall on unpriced dates; the costs never charged are about $86 and $46 over the sample. Unpriced rows on the common index (measured from goldens 25 and 25-costs-buffering): SP500 147 = 123 between its first and last price date (106 single rows, and 7 runs of two or more holding 17 rows) + 24 after its data ends on 2022-09-30; US10 232 = 208 interior (192 single, 7 runs holding 16 rows) + 24 after its end; EUROSTX 3 701 and US2 41, all before their first price (position 0 there). Contracts traded on the second or later row of an interior run: 1 (SP500, plain), 0 with costs and buffering. Of the 32 SP500 trades on unpriced dates in the plain run, 29 are interior and 3 fall after its data ends (27 = 26 + 1 in the variant); US10's 11 and 7 are all interior.

### NOTE-015 - the cost penalty uses costs deflated by the final volatility
**Location:** `chapter25objects_and_functions.py:307-341` (`calculate_deflated_costs_dict`, `calculated_deflated_costs_base_currency`) through `chapter5.calculate_deflated_costs` (`chapter5.py:177-178`, NOTE-001); AFTS chapter 25.
**Symptom:** The cost per contract on date t is `cost x vol_t / vol_final`, so the optimiser's cost penalty, and hence the trades it decides, depend on volatility after t. In the cost variant the look-ahead of NOTE-001 reaches trading decisions. The plain optimiser has no cost term and is causal.
**Intended behaviour:** The book's method of costs proportional to volatility; the look-ahead is deliberate.
**Root cause:** See NOTE-001.
**Resolution:** kept (book method; tested and taught)
**Fix location:** n/a. `test_cost_penalty_sees_final_vol` and `test_plain_optimiser_is_causal` in `tests/unit/test_engine.py` pin it (M4 Task 3).
**Effect on results:** Measured on the original, ending the data at 2012-12-31: with costs and buffering earlier positions change on 463 (SP500), 124 (US10) and 380 (US2) of 3 389 days; the plain optimiser changes on 0.

### NOTE-016 - an asset needs two correlations to count as having data
**Location:** `correlation_estimate.genericMatrixEstimate.assets_with_missing_data` (lines 82-84); AFTS chapter 25.
**Symptom:** An asset counts as missing unless its covariance row has at least two non-NaN entries (itself and another asset), so a one-instrument portfolio would never hold anything.
**Intended behaviour:** Not stated; a side effect of counting the diagonal.
**Root cause:** The test `(~isna).sum() < 2` includes the diagonal.
**Resolution:** kept
**Fix location:** n/a. `StrategyConfig` validation requires at least two instruments for `dynamic_optimisation` (M4 Task 3, `test_dynamic_optimisation_config_errors`).
**Effect on results:** None on the recipes (four instruments; two for tactic 4, which does not optimise).

### NOTE-017 - unrounded and optimised returns cover different samples
**Location:** `chapter25.py` `__main__`, `correlation_estimate.DATA_START` (line 8, 2000-01-01); AFTS chapter 25.
**Symptom:** The unrounded positions' returns start in 1982 while the optimised ones start in 2000 (the common index begins at `DATA_START`), so the Sharpe ratios the script computes are not comparable.
**Intended behaviour:** The book compares the two on the common sample.
**Root cause:** Different start dates.
**Resolution:** kept
**Fix location:** n/a. The `25` golden stores both series (`perc_return_unrounded_agg` and `perc_return_agg`); the book compares them from 2000.
**Effect on results:** Measured on the original: unrounded 0.5205 (1982-2022) and 0.5527 (2000-2022); naive rounding 0.5085 and 0.5639; dynamic optimisation 0.5688 and, with costs and buffering, 0.5840 (both 2000-2022).

### NOTE-018 - tactic 4 stops before the risk calculation
**Location:** `tactic4.py:33-36` (imports `calculate_covariance_matrices`, `calculate_covariance_matrix_at_date`); AFTS tactic 4.
**Symptom:** The covariance functions are imported and never called: the script ends after the chapter 11 backtest (buffered positions and returns), so the portfolio risk calculation the imports suggest is not in the code.
**Intended behaviour:** Tactic 4 calls for monitoring portfolio risk with the covariance matrix; the code does not do it.
**Root cause:** Unfinished example.
**Resolution:** deviation (port design)
**Fix location:** `afts3.portfolio.risk` (`position_weights`, `portfolio_risk`), called by the recipe runner `afts3.chapters._run_tactic4`; marked `AFTS: new` and described as ours, not as the book's method: the original has no risk calculation, so the port's is built on the original's covariance functions (`covariance_matrices`, `CovarianceList.most_recent_before`) and is the expected annualised standard deviation `sqrt(w' Σ w)` of the held positions' notional weights, with Σ fitted strictly before each date. It is NaN where a held instrument has no covariance (before 2000, `DATA_START`).
**Effect on results:** None on the original's outputs (the golden `tactic4` is the chapter 11 backtest, and the recipe's backtest outputs match `tactic4@BUG-004`). The added output `portfolio_risk` has no golden: on the recipe run it averages 0.192 (maximum 0.397) from 2000, against a risk target of 0.2.

### NOTE-019 - input checks, variance tolerance and whole-contract rounding in the optimiser
**Location:** `chapter25.py` (`evaluate_tracking_error_for_weights`: `if track_error_var < 0: raise Exception`), `chapter25objects_and_functions.py:383-395` (`which_assets_have_data`, `keys_with_data_in_dict` checks only `np.isnan`), `dynamically_optimise_positions` (contracts are `weights / weight_per_contract`); AFTS chapter 25.
**Symptom:** (1) A variance of -1e-17 from rounding raises; (2) the contracts are weights divided by the weight per contract, so the original returns 3.0000000000000004 (golden dust up to 2.3e-14) and feeds it to the next day; (3) an infinite price or a NaN off-diagonal covariance makes the objective NaN, every comparison False, and the instruments silently go to zero (the engine path no longer produces a NaN off-diagonal between assets with data: BUG-026; direct calls of the pure functions still raise).
**Intended behaviour:** Whole contracts; rounding noise is not an error; a missing or non-finite input is either "no data" for that instrument or an error naming it, never a silent liquidation.
**Root cause:** Method and robustness choices of the example code.
**Resolution:** deviation (port design)
**Fix location:** `afts3.trading.optimisation`: `tracking_error` (tolerance -1e-12, `ValueError` below it or when not finite), `_optimise_arrays` (finite checks, `np.round(...) + 0.0`), `_check_settings` and `_check_labels` (`ValueError` naming capital, multiplier, `cost_multiplier`, `tracking_error_buffer`, a missing instrument). Tests: `test_tracking_error_rounding_tolerance`, `test_result_is_whole_contracts_without_float_dust`, `test_path_has_no_float_dust_and_no_negative_zero`, `test_nan_off_diagonal_covariance_is_an_error`, `test_infinite_price_is_without_data_others_still_optimised`, `test_settings_that_cannot_work_raise`, `test_missing_label_raises`.
**Effect on results:** Positions and every return series match the goldens (positions exactly, returns within 4e-15). One statistic differs: `quant_ratio_upper` in `25-costs-buffering`, aggregate 2.0057 in the golden and 1.9862 in the port (sp500 2.4947 vs 2.0887, us2 2.7575 vs 2.4555). The original's dust positions (about 1e-14 contracts) give returns of about 1e-19 on flat days, which `demeaned_remove_zeros` does not treat as zero (33 extra days in the aggregate), while the port's exact whole contracts give exact zeros; with the golden's values below 1e-15 set to zero its ratios equal the port's. No other stat differs (recipe `25` and the unrounded group match; `quant_ratio_lower` is BUG-001). `test_recipe_matches_original[25-costs-buffering]` in `tests/regression/test_recipes_ch25.py` therefore skips that stat for this recipe (`SKIP_PER_RECIPE`), and `test_quant_ratio_matches_golden_without_rounding_dust` checks the ratios of the aggregate and every instrument against the dust-free golden.

### NOTE-020 - the bar's orders are stamped one bar late
**Location:** `chapter26.py:271-313` (`calculate_trades_for_instrument`); AFTS chapter 26.
**Symptom:** At bar t the "current" price is the previous bar's (`get_row_of_series_before_date`); orders decided on it are filled at the next iteration at price t (the previous bar's price relative to that iteration) but the fill carries the stamp of the bar after. The last bar is never used.
**Intended behaviour:** Orders decided on one price and tested against the next.
**Root cause:** Method choice; only the stamp is late (month buckets of the statistics and the cost deflator).
**Resolution:** kept
**Fix location:** `afts3.backtest.event.simulator.simulate_trades`, same convention, documented in its docstring.
**Effect on results:** None. A consequence worth knowing (BUG-028): the equilibrium and the price vol are aligned to the hourly index and read at the previous hourly stamp, so the first bar of each day sees the daily row before the latest known one (2 182 of 21 093 SP500 bars, counted as bars whose seen value differs from the latest value known strictly before them); the average position, trend sign and attenuation are read directly. This is faithful to the original, conservative, and has no look-ahead.

### NOTE-021 - P&L exists only on trade dates
**Location:** `chapter26.py:600-628` (`calculate_perc_returns_from_trade_list` into `chapter5.calculate_perc_returns_with_costs`); AFTS chapter 26.
**Symptom:** Returns are computed on the series of trades, marked at the trade prices: the first trade's commission is never charged (NaN), the position after the last trade is never marked, and `Natural` statistics would treat a trade as a business day. Percentages are of fixed capital, so losses can exceed 100%.
**Intended behaviour:** None stated; the script only builds the series.
**Root cause:** Simplification of the example.
**Resolution:** kept; monthly statistics only (the goldens store `stats["monthly"]`); taught
**Fix location:** `afts3.backtest.event.pnl.perc_returns_from_trades`.
**Effect on results:** None; sp500 recipe 26 loses 1.279 of its capital (golden `26`).

### NOTE-022 - market orders pay the whole spread
**Location:** `chapter26.py:562-582` (`fill_market_order`); AFTS chapter 26.
**Symptom:** A market order is filled at the hourly price plus (buy) or minus (sell) the whole bid-ask spread, not half of it.
**Intended behaviour:** Conservative cost of crossing the spread.
**Root cause:** Method choice.
**Resolution:** kept (conservative)
**Fix location:** `afts3.backtest.event.fills.fill_market_order`.
**Effect on results:** sp500 recipe 26: 0.14 of capital in total (replica, 3 140 market fills); SR -1.03 without the spread -0.91.

### NOTE-023 - a limit already beyond the market fills at its limit
**Location:** `chapter26.py:585-597` (`fill_limit_order`); AFTS chapter 26.
**Symptom:** A limit order that was already beyond the market when posted fills at its limit, worse than the market price. Limits are also tested once per bar against the hourly price, so intra-bar touches are missed.
**Intended behaviour:** Conservative fills.
**Root cause:** Method choice.
**Resolution:** kept (conservative)
**Fix location:** `afts3.backtest.event.fills.fill_limit_order`.
**Effect on results:** sp500 recipe 26 as written: 803 of the fills are marketable at posting, costing 0.258 of capital; SR -1.03 becomes -0.82 if they filled at the market price (replica).

**Chapter 27 (`chapter27.py:112-176`):** the effect is much larger in the run without the BUG-029 filter. Measured by the what-if of book 07.3 (`marketable_what_if`, run on SP500_micro with BUG-028 fixed: every limit fill at or beyond the price the order was decided on is repriced at the price tested): in the unfiltered run 6 583 of the 16 230 trades are marketable limit fills and paid 13.50 of capital beyond the price tested; with them at the price tested the net is -0.748 instead of -14.247. The filtered recipe 27 has 223 such fills paying 0.080, and its net moves from -0.586 to -0.506; recipe 26 has 740 paying 0.229 (-2.081 becomes -1.852). The what-if reprices every marketable fill, so it is not a clean split between the fill rule and the churn. Kept: the BUG-029 filter is right by intent, but about 13.50 of the 14.247 of the unfiltered loss is this fill rule, not the market orders that close positions.

### NOTE-024 - the data end and are sparse
**Location:** `data/prices/daily`, `data/prices/hourly`; AFTS chapters 26 and 27.
**Symptom:** SP500_micro and US10 daily data end on 2022-09-30 and the hourly data on 2022-11-03: the equilibrium freezes for the last month (65 trades for sp500 recipe 26 as written, 66 with BUG-028 fixed, 123 for recipe 27). The hourly data is sparse in the first years, so fills are tested only a few times a day: median prices per day (measured) sp500 3 before 2018-03-12 and 18 after (2018-2020: 19, 2021-22: 8); us10 4 before and 8 after, but its jump comes in 2019 (22 prices a day) and it is back to 8 from 2020; us2 4 before and 8 after (2018-2019: 19, from 2020: 8). us2 daily data run to 2022-11-03, the end of the hourly data.
**Intended behaviour:** n/a.
**Root cause:** The data files.
**Resolution:** kept
**Fix location:** n/a.
**Effect on results:** Measured with the replica: sp500 BUG-028 variant ending 2022-09-30 gives net -2.140 against -2.081 on the full sample.

### NOTE-025 - the cap applies to the current forecast only
**Location:** `chapter26.py:342-345` (`required_orders_for_mr_system`), `chapter27.py:105-108`; AFTS chapters 26 and 27.
**Symptom:** Limits are dropped beyond +-20 only for the forecast at the time of posting, so a limit filled later can take the position one contract past the cap.
**Intended behaviour:** Positions within the capped forecast's range.
**Root cause:** Method choice.
**Resolution:** kept
**Fix location:** `afts3.backtest.event.mean_reversion.mr_orders` (same rule).
**Effect on results:** counting a limit fill that increases the absolute position to more than 2 x (the average position the bar saw) + 0.5 (twice the average position is the position at the +-20 cap): 34 fills for sp500 recipe 26 as written and 37 with BUG-028 fixed (replica that reproduces the golden exactly; recomputed for this entry).

### NOTE-026 - the time of day of the daily price varies
**Location:** `data/prices/daily`, `data/prices/hourly` (SP500_micro, US10, US2); AFTS chapters 26 and 27.
**Symptom:** For each instrument and year, the hour of day whose hourly price is closest to the same date's daily price (median absolute gap over days, hours with at least 30 days), and the correlation of the daily price change with the change of the same day's last hourly price and with the previous day's:

| Year | sp500 hour (gap) same / prev | us10 hour (gap) same / prev | us2 hour (gap) same / prev |
|---|---|---|---|
| 2014 | 17 (3.1) 0.68 / -0.03 | 18 (0.055) 0.75 / -0.11 | 17 (0.008) 0.78 / -0.05 |
| 2016 | 17 (3.9) 0.68 / -0.05 | 17 (0.070) 0.84 / 0.02 | 17 (0.012) 0.78 / 0.02 |
| 2018 | 22 (4.0) 0.53 / 0.48 | 23 (0.0) 0.75 / -0.07 | 19 (0.010) 0.50 / 0.38 |
| 2019 | 04 (2.5) 0.41 / 0.46 | 23 (0.0) 0.66 / 0.29 | 04 (0.010) 0.44 / 0.45 |
| 2020 | 07 (5.5) 0.32 / 0.61 | 21 (0.031) 0.54 / 0.27 | 19 (0.004) 0.48 / 0.43 |
| 2021 | 21 (0.0) 1.00 / -0.08 | 21 (0.0) 0.99 / -0.02 | 21 (0.0) 0.96 / -0.09 |
| 2022 | 21 (0.0) 1.00 / 0.03 | 21 (0.0) 0.99 / 0.01 | 21 (0.0) 1.00 / 0.07 |

(2013, 2015 and 2017 are in line with 2014 and 2016: best hour 15-18. Hour of day as stamped in the files; the hourly feed has only one to five prices a day before 2018, so the earlier hours are weak evidence.) Measured with `chapter1.pd_readcsv`-read data as in the goldens, scratch script, last price per instrument hour and day.
**Intended behaviour:** n/a (data property).
**Root cause:** The daily file and the hourly file come from different sources and sampling times; the daily price is the last hourly price of the day in 2021-22 (all three instruments) and for us10 also in 2018-19 (hour 23:00, gap 0.0); otherwise it is some other time (an early-morning price for sp500 in 2019-20, a late hour or a mix of sources for sp500 in 2018).
**Resolution:** kept
**Fix location:** n/a. It shapes BUG-028: the look-ahead of the original is smaller for sp500 in 2019-20 (an early-morning price) than in 2021-22 (the last hourly price of the day); 2018 is ambiguous, and the fix (known from the next midnight) is the same causal rule for every year.
**Effect on results:** None by itself; it is why the BUG-028 fix is conservative in some years (sp500 2019-20).

### NOTE-027 - ratios are price points, the synthetic contract has the base's multiplier
**Location:** `chapter28.py:52-56` (adjusted prices weighted by `ratio_list`), `chapter28.py:119-120` (multiplier and FX of the base), `chapter28.py:141-142` and `chapter29.py:52-54` (ratios and names); AFTS chapters 28 and 29.
**Symptom:** The ratios multiply prices, and the synthetic instrument takes the base component's multiplier, so one synthetic contract is `ratio x M_base / M_i` contracts of component i. Chapter 29: US5 (base, 1000), US2 (2000), US10 (1000), ratios -1, 1.5, 0.25: one synthetic contract is -1 US5, +0.75 US2 (1.5 x 1000 / 2000) and +0.25 US10. Chapter 28 names its synthetic `1.5us10_us5` (`chapter28.py:142`), which puts the 1.5 on US10, while the ratio list `[-1, 1.5]` for `["us10", "us5"]` puts it on US5.
**Intended behaviour:** Not stated; the book describes ratios in price units.
**Root cause:** Method choice; the name is a slip.
**Resolution:** kept (the port names synthetics by their components, base first: `US10_US5`, `US5_US2_US10`)
**Fix location:** `afts3.backtest.synthetic.synthetic_instrument` (docstring and description list the ratios), used by `afts3.backtest.engine.prepare_inputs` for each `synthetic` config entry; tests `test_instrument_from_base` in `tests/unit/test_synthetic.py` and `test_synthetic_inputs_match_pure_functions` in `tests/unit/test_engine.py`.
**Effect on results:** None. Multipliers (US10 1000, US5 1000, US2 2000) are those of the `multipliers` dicts of the scripts (`chapter28.py:136`, `chapter29.py:48`).

### NOTE-028 - dates and carry of a synthetic instrument
**Location:** `chapter28.py:52-60` (adjusted price: `sum(skipna=False)`, `dropna`), `chapter28.py:62-70` (current price), `chapter28.py:72-106` (carry); AFTS chapters 28-30.
**Symptom:** A synthetic price exists only on dates where every component has a price: chapter 28 has 8 390 dates present in both components' tables of a union of 10 428 (US5 starts after US10), of which 8 388 have a finite price on both legs and so carry a synthetic price; chapter 29 has 5 685 dates present in every table and 5 683 with a synthetic price; the three VIX series are present on all 4 169 dates but a leg's price is NaN on 100 of them, so VIX12 and VIX123 have prices on 4 069 (the first number counts dates in the tables' indexes, the second dates with a finite price on every leg; the synthetic's index is the second); there are no duplicate dates. The synthetic carry row needs every component's `PRICE` and `CARRY` and the base's contract dates; an incomplete row is dropped and the last complete row is carried forward onto the price dates (`chapter28.py:105-106`). Carried-forward carry is common: only 6 770 of the 8 388 synthetic dates of chapter 28 and 3 439 of the 5 683 of chapter 29 have a complete carry row of their own (VIX12: 3 961 of 4 069), and the longest gap between two complete rows is 101 calendar days in chapter 28, 121 in chapter 29 and 11 for VIX12. The summed carry is annualised with the base's contract spacing, which is valid here because every component of the four recipes has the same spacing (bonds 3 months, `CARRY_CONTRACT - PRICE_CONTRACT` = 300 or 9 100; VIX one month, the carry contract the month before: -100 or -8 900). The base's price contract differs from another component's on 19 of 8 721 rows (US10 / US5) and 104 of 5 915 (US5 / US2), counted over the rows of the two carry tables where both components have a price contract (`ParquetRepository().carry(...)`, column `price_contract`), not over price dates: roll timing. Other data does not have equal spacing: VIX is one month earlier against +3 months for the bonds, SP500 and EUROSTX, and GAS_US varies from row to row, so the port checks it. The current price is not cut at `start_date` (only the adjusted price is, `chapter28.py:54`); it is aligned to the adjusted price's dates with a forward fill (`chapter28.py:70`).
**Intended behaviour:** n/a (method).
**Root cause:** Method choice.
**Resolution:** kept
**Fix location:** `afts3.backtest.synthetic`, built from the config's `synthetic` section by `afts3.backtest.engine.prepare_inputs`. Where the original would silently mis-annualise, `synthetic_carry` raises a `ValueError` naming the synthetic, the leg and the first complete row where a leg's spacing (years from price to carry contract, as `contract_year_fraction` computes it, so -100 and -8 900 raw both mean one month) differs from the base's; roll days may differ, spacing may not. Every leg needs both contract columns: a missing column raises, and so does a missing contract date of a non-base leg on a complete row (a row where every leg has a price and a carry), with a message naming the synthetic, the leg and the date and saying the contract date is missing, not a spacing mismatch (test `test_carry_missing_contract_date_of_non_base_leg_is_named_not_spacing`); the recipe outputs are unchanged (tests `test_carry_legs_with_different_spacing_raise_naming_leg_and_date`, `test_carry_same_spacing_on_different_contracts_does_not_raise`, `test_carry_year_end_one_month_spacing_does_not_raise`; test `test_synthetic_inputs_match_pure_functions`; tests `test_prices_only_on_common_dates`, `test_carry_forward_fills_incomplete_rows`, `test_carry_before_first_complete_row_is_nan`). The original sizes positions with the base's FX series, so its `average_position`, `position`, `perc_return` and `buffered_position` outputs live on the base's price calendar (NaN before the synthetic starts; the buffered position is 0 there and held over base dates without a synthetic price). The port keeps synthetic positions on the synthetic's own dates; this is NOTE-011's deviation (port design), which applies to recipes 28-30: the golden compare in `tests/regression/test_recipes_ch28_30.py` reindexes the port outputs onto the golden's index and skips only the buffered position's rows on dates without a synthetic price (`unpriced_rows_ok`).
**Effect on results:** None on the four recipes (0 rows with a differing spacing; the guard only stops configs the original never ran). Measured on the CSVs read by `chapter10.get_data_dict_with_carry` under pandas 2 (scratch script, not committed): index unions and intersections, carry-row counts and contract-spacing counts as quoted; the finite-price, own-carry-row and gap numbers were re-measured with a scratch script on `ParquetRepository` (`daily_prices(...)["adjusted"]`, `carry(...)`: complete row = finite price and carry on every leg and the base's two contracts, gap = largest difference between consecutive complete-row dates); prices of the synthetic cross zero for VIX123 (2 579 of 3 785 rows, minimum -2.325) and VIX12 (3 168 of 4 069, minimum -3.10), while the bond spreads stay positive (minimum 48.1 for US10_US5, 73.9 for US5_US2_US10).

### NOTE-029 - rounding dust on flat days changes the quantile ratio of recipe 30
**Location:** `chapter1.py:183-192` (`calculate_quant_ratio_upper` after `demeaned_remove_zeros`) applied to the returns of `chapter30.py`; AFTS chapter 30.
**Symptom:** The quantile ratio drops exact zeros. On days where the synthetic price does not move, the day-to-day difference of the synthetic adjusted price is not always exactly zero but float residue (218 days of `VIX123` and 154 of `VIX12` with a difference between 0 and 1e-12, at most 6e-14), so the return is dust instead of 0. The original and the port both have dust days, but differ in how many flat days end up as exact zeros. Series `perc_return__X`, values with absolute value below 1e-12: `VIX123` 100 days on both sides, of which the golden has 29 exact zeros and 71 dust values, the port 37 and 63 (61 dust in both, 10 dust in the golden against an exact 0 in the port, 2 the other way, 27 zero in both); `VIX12` 120 days on both sides, golden 53 zeros and 67 dust, port 64 and 56 (54 dust in both, 13 and 2 the other way, 51 zero in both). The two ratios therefore count different days. Same symptom as NOTE-019, a different cause (there, dust positions of the optimiser): not merged.
**Intended behaviour:** Flat days count as zero in both.
**Root cause:** Floating-point residue in the difference of the synthetic price (a sum of three or two ratio-weighted legs). Why the original and the port leave different numbers of exact zeros was not isolated (measured, not explained).
**Resolution:** deviation (port design)
**Fix location:** none in `src`. `tests/regression/test_recipes_ch28_30.py` skips only `quant_ratio_upper` of the instrument and the aggregate for `30` and `30-spread` (`SKIP_PER_RECIPE`) and covers them with `test_quant_ratio_matches_golden_without_dust`: with values below 1e-12 set to zero on both sides the ratios agree to 1e-9, and the port's reported statistic equals its own series' ratio.
**Effect on results:** `quant_ratio_upper`, golden against port: `VIX123` and its aggregate 3.4908 against 3.4648 (3.2624 on both with the dust removed); `VIX12` and its aggregate 2.1113 against 2.1034 (2.0804 on both). Every return series, position and other statistic matches. Measured by scratch scripts (not committed) on the fixtures `30@BUG-004` and `30-spread@BUG-004+BUG-032` and the recipe runs: counts of non-NaN `perc_return__X` values and of the first difference of `adjusted__X`, thresholds as stated.

### NOTE-030 - a NaN final vol made a whole instrument's returns NaN without an error
**Location:** `chapter5.py:171-181` (`calculate_deflated_costs`: `final_stdev = stdev_daily_price[-1]` at :177, the deflator at :178, NOTE-001), called by `chapter5.py:146-168` (`calculate_costs_deflated_for_vol`, call at :158) and used by `chapter5.py:108-143` (`calculate_perc_returns_with_costs`); AFTS chapter 5 and every recipe with costs on.
**Symptom:** If an instrument's last price (or vol) is NaN, the last vol is NaN, so every deflated cost per contract and every cost-adjusted return of that instrument is NaN, on all dates. The original returns the NaN series silently, and the portfolio aggregation (`aggregate_returns` here, the NaN-skipping sum in the original) drops the instrument, so the portfolio is a plausible series of the other instruments. Seen on a store read from pysystemtrade, where the daily `current` price is NaN on SP500_micro's last 15 dates (PST-002): the store's SP500_micro returns were NaN on all 10 449 dates and the aggregate lost 2 115 dates before 2022-09-09.
**Intended behaviour:** A missing cost must be an error, not a missing instrument (the same rule as `engine._unit_cost` for the optimiser).
**Root cause:** Port design: the original has no check; the NaN follows from NOTE-001's whole-sample deflation by the final vol.
**Resolution:** fixed
**Fix location:** `afts3.backtest.engine.compute_returns`: with `costs_enabled`, an instrument whose `deflated_cost_per_contract(vol, cost)` has no finite value raises `ValueError` naming it; test `test_compute_returns_raises_on_nan_final_vol` in `tests/unit/test_engine.py` (and `test_costs_on_store_backtest_raises_for_sp500_micro`, marker `pysystemtrade`). With costs off nothing is deflated and nothing raises.
**Effect on results:** None on the 55 recipes (regression 55 of 55 unchanged): none of them has a NaN final vol; the guard only stops runs the original would have continued with a dropped instrument.

### MIG-001 - pandas-3 migrations (group)
**Location:** throughout `legacy/afts_original/`.
**Symptom:** Patterns that break or change meaning under pandas 3.
**Intended behaviour:** Same numerical results as the original.
**Root cause:** pandas API changes (positional `[]` fallback removed, offset aliases renamed,
copy-on-write).
**Resolution:** candidate (MIG); migrations made so far (chapters 1 to 11, M1; portfolio files, M2), the rest to be applied
while porting each file:
- done: positional `series[-1]` / `series[0]` becomes `.iloc[-1]` / `.iloc[0]` (`afts3.analytics.stats.years_in_data`, `afts3.trading.buffering.buffer_position`, recipe runners);
- done: resample aliases `"Y"` / `"1M"` become `"YE"` / `"ME"` (`afts3.analytics.stats`, test `test_monthly_stats_annualisation`);
- done: unnamed `ewm(x)` becomes `ewm(span=...)` in `afts3.forecasts.rules.carry.smoothed_carry` (BUG-004); the other `ewm` calls in chapters 1 to 11 were already named. BUG-005 and BUG-006 are still to be decided;
- done (chapter 26, `chapter26.py:274`): `float()` of a one-element array raised `TypeError` under numpy >= 2 because the hourly data is a one-column DataFrame; the port's hourly prices are a Series (`ParquetRepository.hourly_prices`) and the golden harness squeezes the frame;
- done: `pd.Series` subclass `standardDeviation` replaced by the frozen dataclass `afts3.risk.volatility.VolEstimate`;
- done: exact `reindex(...).ffill()` and `reindex(method="ffill")` of FX and cost series replaced by `afts3.timeseries.align_to_index` (see BUG-010);
- done: frames of per-instrument series built with `pd.concat(..., sort=True)` (`afts3.backtest.engine`) so column and index order is deterministic;
- done: no chained assignment (copies are made explicitly, e.g. `trend_filter_position`, `_demeaned_remove_zeros`);
- done: `ExponentialMovingWindow.corr(..., ignore_na=True)` is rejected by pandas (`ignore_na` belongs to `.ewm(...)`); the golden harness drops it from `.corr`, the port passes it to `.ewm` only (`afts3.portfolio.correlation.exponential_correlations`);
- done (chapter 15): `reindex(method="ffill")` on `datetime.date` index items becomes `Timestamp`s throughout the seasonal helpers (`afts3.forecasts.rules.carry`); the legacy pandas-2 environment accepted the `datetime.date` reindex, so the golden needed no harness workaround;
- open: the same review for chapters 12 to 30 and the remaining scripts.
**Fix location:** per ported module, covered by its golden-master test.
**Effect on results:** None intended.
