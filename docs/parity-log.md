# Parity log

This log records every difference between AFTS3 and pysystemtrade that the bridge
(`afts3.integrations.pysystemtrade`) meets, and what was done about it. Differences between
the two systems go here, never in `docs/bug-log.md`, which covers only the original AFTS
example scripts.

- IDs: `PST-NNN`, numbered in order of discovery.
- Class (`**Class:**`): `convention` (the two systems made different, equally valid choices),
  `design difference` (the structure differs), `bug in AFTS3`, `bug in pysystemtrade`,
  `open` (not yet classified).
- Resolution (`**Resolution:**`, which starts with one of these words and may add detail):
  `configured away` (a setting or a conversion removes it), `tolerated` (it remains and its
  effect is measured), `fixed in AFTS3` (the text names the test that proves the fix in
  backticks), `kept` (accepted as it is).
- The summary table and the entries must agree on ID, stage / case, class and resolution;
  `tests/traceability/test_parity_log.py` enforces this, the valid values, and that every
  `fixed in AFTS3` entry names an existing test.

### Entry template

```
### PST-NNN - <title>
**Stage / case:** stage and case where it shows
**Symptom:** what differs, with numbers
**Cause:** why
**Class:** convention | design difference | bug in AFTS3 | bug in pysystemtrade | open
**Resolution:** configured away | tolerated | fixed in AFTS3 | kept  (+ detail)
**Effect:** what it does to results
```

## Summary

| ID | Stage / case | Class | Resolution |
|---|---|---|---|
| PST-001 | Stage A, reading a pysystemtrade store | convention | configured away |
| PST-002 | Stage A, daily `current` price | convention | tolerated |
| PST-003 | Stage A, exporting forward columns | convention | configured away |
| PST-004 | Stage A, reading days from a store with intraday stamps | convention | configured away |
| PST-005 | `vol`, `p1-ewmac` and `p2-ch11` | convention | tolerated |
| PST-006 | `vol`, `p1-ewmac` and `p2-ch11` | convention | tolerated |
| PST-007 | every stage, `p1-ewmac` and `p2-ch11` | design difference | kept |
| PST-008 | `combined_forecast`, `p1-ewmac` and `p2-ch11` | convention | tolerated |
| PST-009 | `position`, `p1-ewmac` and `p2-ch11` (SP500_micro) | design difference | tolerated |
| PST-010 | `pnl` (costs), `p1-ewmac` and `p2-ch11` | convention | tolerated |
| PST-011 | `pnl` (costs), `p1-ewmac` | convention | tolerated |
| PST-012 | `pnl`, `p1-ewmac` and `p2-ch11` | convention | tolerated |
| PST-013 | `forecast_raw_carry<span>`, `p2-ch11` | convention | tolerated |
| PST-014 | `position` and `buffered_position`, `p2-ch11` | design difference | tolerated |
| PST-015 | export of multiple prices, `p1-ewmac` and `p2-ch11` | convention | configured away |

## Entries

How the Stage B entries (PST-005 to PST-015) were measured: `tests/parity/test_parity.py`
compares AFTS3 with the parity fixtures (`tests/fixtures/parity/<case>/`, pysystemtrade
at the pinned commit on AFTS3's exported data) in two layers. *End to end*: each stage
recomputed by AFTS3's engine on its own data. *Stage-isolated*: AFTS3's own stage
function fed pysystemtrade's upstream stage, in checks named `<stage>.from_<inputs>`
(`pst_price` is pysystemtrade's daily price, the exported adjusted price resampled to
business days as pysystemtrade does; `pst_vol` its `vol` stage). A count of *common
dates* counts dates present in both series; *compared dates* those where both have a
value. A relative difference is |AFTS3 − pysystemtrade| / |pysystemtrade|; P&L and costs
are in percent of capital per day, the fixture's unit. The figures marked *scratch* come
from one-off runs of the same functions with one cause switched (not committed). Line
numbers in pysystemtrade are at the pinned commit; tolerances, skips and NaN rules are in
`tests/parity/tolerances.py`.

### PST-001 - time stamps
**Stage / case:** Stage A, reading a pysystemtrade store
**Symptom:** pysystemtrade's Parquet files carry `datetime64[us]` stamps (written with `coerce_timestamps="us"`), and IB-built prices can hold several stamps in one day (a daily close merged with hourly bars, or a 23:00 stamp). AFTS3's tables need one row per day at midnight in `datetime64[ns]` (`validate`), so a plain read fails or leaves duplicate days.
**Cause:** the two systems keep different time resolutions: pysystemtrade keeps whatever time stamp the data source gave, AFTS3 keeps daily midnight stamps.
**Class:** convention
**Resolution:** configured away by `afts3.integrations.pysystemtrade.formats.daily_index` (prices) and `formats.calendar_daily_index` (spot FX): stable sort, then the rule of PST-004, each column's last valid value of the bin (NaN only when the column has no valid value there), stamped at midnight in `ns`, index named `date`; a tz-aware or non-datetime index raises `ValueError`. For multiple prices, `formats.daily_multiple_prices` takes each contract from the stamp of its price's last valid value (from the bin's last stamp when that price has none). A bin with a single stamp is unchanged. Weekend stamps and days whose stamps are all NaN follow pysystemtrade's business-day rule for prices; see PST-004.
**Effect:** none on daily data with one stamp per day; on several stamps per day each column takes its last valid value. Weekend stamps and NaN-only days on a store built from IB data: PST-004 (pysystemtrade's business-day rule for prices, calendar days for spot FX).

### PST-002 - one current price
**Stage / case:** Stage A, daily `current` price
**Symptom:** pysystemtrade holds one current price per day (the multiple prices' `PRICE`); AFTS3's data has two, the daily `current` and the carry table's `price`. They differ in the data AFTS3 ships: for US10 the daily `current` equals the carry `price` on 305 of 10 096 dates, for SP500_micro on 10 172 of 10 173 (2022-09-09 differs by 1.0), for GAS_US on all 8 071. Read back from a pysystemtrade store, `daily_prices(code).current` therefore differs from AFTS3's own for US10 on almost every date and for SP500_micro from 2022-09-09.
**Cause:** the carry calendar differs from the price calendar and US10 carry is stamped one business day late (NOTE-002 in `docs/bug-log.md`); `PstParquetRepository.daily_prices` takes `current` from `PRICE` on the adjusted prices' dates (`daily_index`).
**Class:** convention
**Resolution:** tolerated; the bridge follows pysystemtrade's model, so `current` is `PRICE` and nothing is written to the store that pysystemtrade would not hold.
**Effect:** measured in `tests/integration/test_pst_roundtrip.py` (store written by pysystemtrade's own classes from the export) and in two scratch runs on the same store (not committed). Counting rule used for every "differs" below: a date counts when the two values differ by more than 1e-12 absolute, or when exactly one side is NaN. `current`, store against AFTS3's daily `current`: SP500_micro 16 of 10 188 dates (the 15 daily-only dates, 2022-09-12 to 2022-09-30, are NaN, and 2022-09-09 differs by 1.0), US10 9 791 of 10 096, GAS_US 0 of 8 071. US10, one-instrument config (capital 1 000 000, risk target 0.2, weight 1.0, `ewmac` `fast_span` 16, no position management, costs on), run through `run_backtest` on the store and on AFTS3's files: positions differ on 10 094 of 10 096 dates (1982-09-01 to 2022-09-30); of these 10 023 are two values that differ and 71 have a NaN on one side only; the largest absolute difference between two values is 31.66 contracts (the mean absolute position on AFTS3's files is 27.1); the Sharpe ratio is 0.462 on the store and 0.447 on the files. SP500_micro in the `ch11_trend_and_carry` run, 2022-09-09 to 2022-09-30: the position differs on 2022-09-09 (by 0.0114 contracts) and is NaN on the 15 daily-only dates; the traded (buffered) position differs from 2022-09-16 and by 37 contracts on 2022-09-30. The NaN `current` on SP500_micro's last 15 dates makes its last volatility NaN, and the cost model divides every historic unit cost by the last volatility (NOTE-001), so with costs on, `compute_returns` now raises `ValueError` naming SP500_micro (NOTE-030, test `test_costs_on_store_backtest_raises_for_sp500_micro`); before that fix SP500_micro's returns read from the store were NaN on all 10 449 dates of the result frame (AFTS3's files: 263 NaN, the start-up dates). `aggregate_returns` dropped that instrument, so the aggregate read from the store was a different series (figures measured before NOTE-030): it has 8 069 dates (1990-07-30 to 2022-09-09, GAS_US only) against 10 199 on the files (1982-09-16 to 2022-09-30). Before 2022-09-09 the files' aggregate has 10 183 dates and the store's 8 068, so 2 115 dates (1982-09-16 to 2020-11-26) are missing from the store's aggregate; on the 8 068 common dates it differs on 7 992 (largest absolute difference 0.049). With `costs_enabled: false` the indexes before 2022-09-09 are equal (10 184 dates for the aggregate, 10 433 for SP500_micro) and the largest absolute differences are 4.1e-16 for SP500_micro (1985-10-04) and 4.0e-15 for the aggregate (1991-05-23, from GAS_US, which differs by the same amount; 112 dates differ by more than 1e-15). GAS_US positions, traded positions and returns agree on every date either way. The tests are `test_backtest_on_store_equals_backtest_on_files` (costs on), `test_backtest_without_costs_on_store_equals_files_before_first_difference` and `test_costs_on_store_backtest_raises_for_sp500_micro`; the costs-on test takes positions from the public stages and GAS_US's returns from `compute_returns` with GAS_US's inputs only. Figures come from `run_backtest` on `PstParquetRepository` and on AFTS3's `ParquetRepository`, compared date by date.

### PST-003 - forward columns in an export
**Stage / case:** Stage A, exporting forward columns
**Symptom:** AFTS3's carry table may hold the optional columns `forward` and `forward_contract`; an export and a store written by AFTS3 hold `FORWARD` as NaN and `FORWARD_CONTRACT` as `""` when the repository has none, and AFTS3 reads a store whose forward columns are all empty as a carry table without them.
**Cause:** pysystemtrade's multiple prices always have the six columns, AFTS3's carry schema has two optional ones.
**Class:** convention
**Resolution:** configured away: `write_store` and `export_csv` write the empty forward columns, and `PstParquetRepository.carry` drops them again when both are empty.
**Effect:** none; the carry table read back equals the one written.

### PST-004 - days read from a store with intraday stamps
**Stage / case:** Stage A, reading days from a store with intraday stamps
**Symptom:** two differences (found in the first reader, now removed) between the calendar-day `formats.daily_index` and pysystemtrade's own daily view of the same prices, both on a store with intraday stamps (one built from IB data). (1) `daily_index` keeps every calendar day that has a stamp, so a Sunday-evening session stamp becomes its own Sunday row. pysystemtrade's daily view, `syscore.pandas.frequency.resample_prices_to_business_day_index` (`x.resample("1B").last()`), folds a weekend stamp into the Friday before. A synthetic example: stamps Friday 23:00 (100), Sunday 23:00 (101) and Monday 23:00 (102) give the rows Friday 100, Sunday 101, Monday 102 here, and Friday 101, Monday 102 there. AFTS3's own daily data have no weekend rows. (2) A day whose stamps are all NaN becomes a row with NaN `adjusted` and NaN `current`; AFTS3's own daily tables never contain such a row.
**Cause:** the first reader (before the owner's decision) grouped by the calendar day of each stamp and kept every group; pysystemtrade resamples to business days, which drops the weekend as a row of its own and keeps the Friday bin's last value.
**Class:** convention
**Resolution:** configured away (pysystemtrade's rule). The owner decided on 2026-12-05 to follow it, and `formats.daily_index` (adjusted prices) and `formats.daily_multiple_prices` (multiple prices) implement it: business-day bins as in `resample("1B").last()` (a Saturday or Sunday stamp counts for the Friday before; each column's last valid value per business day; a contract from its price's stamp; a business day whose stamps are all NaN is a NaN row). One difference from pysystemtrade stays by decision: no row is made for a business day with no stamp at all (pysystemtrade makes a NaN row), so one-stamp-per-weekday data round-trip exactly and every row of the adjusted prices and of `PRICE` equals pysystemtrade's row of that day (its `daily_denominator_price` is `PRICE.resample("1B").last()`, `systems/rawdata.py:722` at the pin). Carry is different: pysystemtrade computes the annualised roll on the raw stamps and averages it per business day (`daily_annualised_roll`, `annroll.resample("1B").mean()`, `systems/rawdata.py:596`), while the bridge takes the last valid `CARRY` of the bin; the parity tests classify that difference. Spot FX is the exception: pysystemtrade resamples only daily prices to business days (`sysdata/sim/sim_data.py`, `_get_daily_prices_for_directional_instrument`) and returns spot FX on its own stamps, so `PstParquetRepository.fx_rate` uses `formats.calendar_daily_index` (one row per calendar day with a stamp, a Sunday stamp stays its own row). Folding FX would use a Sunday rate on the Friday before; AFTS3's EURUSD has 5 Sunday rows (2016-03-13, 03-20, 03-27, 04-03, 04-17) and its round trip stays exact.
**Effect:** none on the Stage A exports (one midnight stamp per weekday, so there is no weekend row and no NaN-only day). On an IB-built store every row of the adjusted prices and of `PRICE` now equals pysystemtrade's row of that day (carry is averaged per business day there and last-valid here, see the resolution) (tests `test_daily_index_matches_pysystemtrade_resample`, `test_daily_index_folds_weekend_into_friday`, `test_daily_multiple_prices_folds_weekend_with_contracts`). The calendar-day reader would have added weekend rows (not measured on real IB data); the direction is known: extra weekend rows are extra days with a small or zero price change, which lowers the measured daily-change volatility, and a lower volatility raises the volatility-targeted positions; a NaN-only row has no price change at all.

### PST-005 - volatility of percentage returns
**Stage / case:** `vol`, `p1-ewmac` and `p2-ch11`
**Symptom:** End to end, AFTS3's vol (`VolEstimate.daily_price_terms`, price points per day) differs from pysystemtrade's `vol` on every compared date: SP500_micro on all 10 186 compared of 10 188 common dates (the same in both cases), largest relative difference 0.649 (2021-11-26), median 0.115; GAS_US on all 8 069 compared of 8 071 common, largest 0.591 (2001-01-09), median 0.106. This entry is the returns definition, the largest part on most dates: switching only AFTS3's estimator from percentage returns to price differences (AFTS3's dates and rolling long-run mean kept; scratch, `blended_vol(..., use_perc_returns=False)` against AFTS3's vol) changes it by a median 11.6 % (largest 43 %, 2017-11-08) for SP500_micro and 13.2 % (largest 60 %, 2006-08-25) for GAS_US. PST-006 (long-run mean) and PST-007 (business-day index) make up the rest; the largest end-to-end differences fall on the day after a holiday (2021-11-26 is the Friday after Thanksgiving), which is PST-007.
**Cause:** AFTS3 estimates the vol of percentage returns (`src/afts3/risk/volatility.py:93`, the price difference over the previous `current`), blends it with its long-run mean and converts it to price points with today's current price (`volatility.py:31`), as the book does (`chapter3.calculate_variable_standard_deviation_for_risk_targeting`). pysystemtrade estimates the vol of price differences directly (`systems/rawdata.py:126`, `instrdailyprice.diff()`, into `sysquant.estimators.vol.mixed_vol_calc`), so its long-run part averages past price-point vols, which follow the price level of their time. pysystemtrade has percentage returns (`get_daily_percentage_returns`, `systems/rawdata.py:222`), but its vol must be in price points downstream (the EWMAC divides by it; sizing divides it by the price, `rawdata.py:268`), so `name_returns_attr_in_rawdata` cannot switch it.
**Class:** convention
**Resolution:** tolerated (bound: end to end within 0.65 relative, `TOLERANCES` for `vol` in both cases; the bound covers PST-006 and PST-007, which act on the same estimate). Every later stage inherits the difference on nearly every date, so it is skipped end to end (`SKIPPED`, citing this entry) and compared stage-isolated.
**Effect:** End to end, all differences together (the skipped stages, measured with the same comparison): SP500_micro's position in `p1-ewmac` differs on all 10 186 compared dates, by up to 1 015 contracts (1995-09-13), median relative 0.19. Sharpe ratio of the daily net P&L (mean over standard deviation times 16, each system's own rows): `p1-ewmac` SP500_micro AFTS3 0.008, pysystemtrade 0.041 (net P&L summed over 1982–2022: 6.2 % and 40.0 % of capital); `p2-ch11` SP500_micro 0.096 and 0.009 (34.9 % and 5.1 %, mostly PST-014), GAS_US 0.410 and 0.444 (287.0 % and 307.4 %), both instruments summed per date 0.371 and 0.332.

### PST-006 - long-run volatility: rolling mean against EWMA
**Stage / case:** `vol`, `p1-ewmac` and `p2-ch11`
**Symptom:** AFTS3's estimator in pysystemtrade's units (price differences, daily), fed pysystemtrade's daily price (check `vol.from_pst_price`), differs from pysystemtrade's vol on all compared dates but the first: SP500_micro 10 446 of 10 447, largest relative difference 0.118 (2006-11-23), median 0.021; GAS_US 8 379 of 8 380, largest 0.149 (2013-09-20), median 0.033. With the rolling mean replaced by `ewm(span=2560).mean()` (scratch) the estimator gives pysystemtrade's vol to 5e-14, so this is the only formula difference left in the vol. On AFTS3's own inputs (percentage returns, its dates) the switch alone changes the vol by a median 2.2 % (largest 13.6 %, 2017-11-14) for SP500_micro and 1.2 % (largest 3.3 %, 2001-05-04) for GAS_US (scratch).
**Cause:** AFTS3's long-run vol is a rolling mean over 2 560 rows with `min_periods=1` (`src/afts3/risk/volatility.py:101`, the book's ten-year average); pysystemtrade's is an EWMA, `vol.ewm(span=slow_vol_years * 256).mean()` (`sysquant/estimators/vol.py:171`). Both blend it with weight 0.3 and use an EWMA standard deviation with span 32 and `min_periods` 0 (`vol.py:188`). No pysystemtrade vol function has a rolling long-run mean; `slow_vol_years` only sets the EWMA's span.
**Class:** convention
**Resolution:** tolerated (bound: relative 0.12 in `p1-ewmac`, 0.15 in `p2-ch11` on `vol.from_pst_price`).
**Effect:** part of PST-005's end-to-end difference, the smaller part on most dates.

### PST-007 - business-day index
**Stage / case:** every stage, `p1-ewmac` and `p2-ch11`
**Symptom:** pysystemtrade's stages live on a business-day index: SP500_micro 10 449 rows (1982-09-14 to 2022-09-30) against AFTS3's 10 188 price dates, GAS_US 8 382 against 8 071. The extra rows are business days without a price (261 and 311, mostly exchange holidays): the end-to-end comparisons do not reach them, as they are not in AFTS3's index (`p1-ewmac`) or have no price there (`p2-ch11`, whose working index adds the carry dates, which are exactly these days). Three effects. (1) Vol: the price is NaN on such a day, so the next day's price difference is NaN too and that move never enters pysystemtrade's vol (250 moves for SP500_micro, 272 for GAS_US); with AFTS3's estimator on price differences, the business-day index alone changes the vol by a median 0.6 % (largest 49 %, 2021-11-26) for SP500_micro and 1.2 % (largest 37 %, 2018-09-19) for GAS_US (scratch). (2) EWMAs: those rows count as elapsed time in pysystemtrade's EWMAs; EWMAC on AFTS3's own dates over pysystemtrade's vol differs from pysystemtrade's raw forecast by a median 2.2 % for SP500_micro (`ewmac16_64`, largest 0.97 before the scalar of 4.1, 2014-08-08) and 3.6 % to 3.8 % for GAS_US (scratch), while the stage-isolated EWMAC, fed the business-day price, is equal (largest difference 4.5e-13). (3) Positions: pysystemtrade sizes and trades on those days too; its buffered position changes on all 261 of them for SP500_micro in `p1-ewmac` (unrounded), on 10 for SP500_micro and 3 for GAS_US in `p2-ch11`, with a cost and a zero gross P&L booked there, and the next day's P&L is earned on the holiday's position.
**Cause:** pysystemtrade resamples every daily price to business days (`sysdata/sim/sim_data.py:126` through `syscore/pandas/frequency.py:180`, `resample("1B").last()`), takes plain differences for the vol (`systems/rawdata.py:126`) and forward-fills the price for the P&L (`systems/accounts/pandl_calculators/pandl_calculation.py:227`); AFTS3 keeps each instrument's own trading dates (`afts3.backtest.engine._working_index`) and books returns only on dates with a price.
**Class:** design difference
**Resolution:** kept. The stage-isolated checks feed AFTS3 the business-day price (`pst_daily_price`) or compare AFTS3's returns on its own price dates (`pnl.from_pst_buffered_vol`); P&L rows without a price are PST-012.
**Effect:** part of PST-005's end-to-end vol difference (its largest values), plus the EWMA and holiday-trade effects above. In pysystemtrade's own data (prices on nearly every business day) there are few such rows; on AFTS3's exported data every exchange holiday is one.

### PST-008 - combined forecast where no rule has a forecast
**Stage / case:** `combined_forecast`, `p1-ewmac` and `p2-ch11`
**Symptom:** On an instrument's first two business days (SP500_micro 1982-09-14 and 1982-09-15, GAS_US 1990-07-26 and 1990-07-27) no capped forecast exists: pysystemtrade's combined forecast is 0 there, AFTS3's `combine_forecasts` gives NaN. On every other date `combine_forecasts` fed pysystemtrade's capped forecasts equals pysystemtrade's combined forecast (check `combined_forecast.from_pst_forecasts`, largest difference 1.1e-14).
**Cause:** pysystemtrade sets the forward-filled forecasts of a row without any forecast to 0 so that its weights are kept (`syscore/pandas/strategy_functions.py:228`) and sums the weighted forecasts with `sum(axis=1)`, which is 0 for a row of NaN (`systems/forecast_combine.py:146`); AFTS3 averages the rules present on a row and gives NaN when none is (`src/afts3/forecasts/combine.py:23`, the book's `chapter11.calculate_combined_forecast`).
**Class:** convention
**Resolution:** tolerated (`NAN_EQUALS_ZERO` on `combined_forecast.from_pst_forecasts`: a NaN against an exact 0 passes).
**Effect:** none: the vol is NaN on those days too, so both positions are NaN.

### PST-009 - sizing after the multiple prices end
**Stage / case:** `position`, `p1-ewmac` and `p2-ch11` (SP500_micro)
**Symptom:** AFTS3's `compute_positions` on pysystemtrade's combined forecast, with AFTS3's average position on pysystemtrade's vol (check `position.from_pst_combined_vol`), equals pysystemtrade's position except on SP500_micro's last 15 business days, 2022-09-12 to 2022-09-30, where pysystemtrade's is 0.996 to 1.250 times AFTS3's: largest difference 4.92 contracts in `p1-ewmac` (2022-09-29) and 5.81 in `p2-ch11` (2022-09-13), largest relative difference 0.200 (2022-09-13), against pysystemtrade positions of −78 to −5 and −64 to −29 contracts on those days. GAS_US is equal (largest difference 8.5e-14). In `p2-ch11` the buffered position (check `buffered_position.from_pst_position_vol`) differs on 12 of the 15 days, through the buffer width.
**Cause:** pysystemtrade's vol scalar uses the multiple prices' `PRICE` (`systems/rawdata.py:722`), joined to the vol with `join="inner"` (`systems/positionsizing.py:284`, under a FIXME), and forward-fills the scalar onto the forecast's dates (`positionsizing.py:126`). AFTS3's multiple prices (its carry table) end on 2022-09-09 while its adjusted prices run to 2022-09-30, so pysystemtrade holds the 2022-09-09 vol scalar for 15 days. Elsewhere the price cancels (`rawdata.py:268` divides the vol by it, `positionsizing.py:323` multiplies it back), as in AFTS3, which sizes from the vol in price points (`src/afts3/risk/sizing.py:42`). In pysystemtrade's own data the adjusted prices are built from the multiple prices and end together.
**Class:** design difference
**Resolution:** tolerated (bound: relative 0.21 on `position.from_pst_combined_vol` in `p1-ewmac`; in `p2-ch11` within PST-014's bound).
**Effect:** SP500_micro's position on its last 15 days only (at most 5.8 contracts); its P&L and, through NOTE-001, its cost deflator follow.

### PST-010 - cost deflator
**Stage / case:** `pnl` (costs), `p1-ewmac` and `p2-ch11`
**Symptom:** AFTS3's costs of pysystemtrade's buffered position (`historic_costs` with pysystemtrade's vol, check `pnl_costs.from_pst_buffered_vol`) differ on nearly every day with a trade: largest difference 0.0078 % of capital (SP500_micro, 1989-10-13) in `p1-ewmac` and 0.0089 % (GAS_US, 1990-07-30) in `p2-ch11`. Summed over the history AFTS3 charges −3.354 % of capital against pysystemtrade's −2.821 % (`p1-ewmac` SP500_micro), −0.569 % against −0.473 % (`p2-ch11` SP500_micro) and −1.642 % against −1.211 % (GAS_US). AFTS3's deflator on pysystemtrade's vol is 0.42 to 2.70 times pysystemtrade's (median 1.23) for SP500_micro and 0.54 to 3.38 (median 1.41) for GAS_US. With pysystemtrade's deflator in AFTS3's cost function (`pst_cost_deflator`, check `pnl_costs.from_pst_buffered_pst_deflator`) the `p2-ch11` costs are equal (largest difference 1.2e-17) and the `p1-ewmac` costs differ only by PST-011. The net P&L (check `pnl.from_pst_buffered_vol`, AFTS3's `compute_returns` on its price dates) differs by the same amounts.
**Cause:** both scale today's cost per contract back in time by a vol over its final value, so both look ahead (NOTE-001 in `docs/bug-log.md`). AFTS3 uses its blended vol in price points (`src/afts3/trading/costs.py:25`, the book's `chapter5.calculate_deflated_costs`); pysystemtrade a 180-row rolling standard deviation of its forward-filled business-day price differences (`syscore/pandas/strategy_functions.py:164-172`, applied with `vol_normalise_currency_costs: True`; false turns deflation off, which AFTS3 never does). The cost per traded contract is the same (`SpreadCost` × `Pointsize` = `cost_per_contract`).
**Class:** convention
**Resolution:** tolerated (bound: 0.0079 % of capital per day in `p1-ewmac` and 0.0089 % in `p2-ch11`, absolute, on `pnl_costs.from_pst_buffered_vol` and `pnl.from_pst_buffered_vol`).
**Effect:** on pysystemtrade's positions AFTS3's deflator charges 19 % (`p1-ewmac` SP500_micro), 20 % (`p2-ch11` SP500_micro) and 36 % (GAS_US) more cost over the history. As both deflators divide by their final value, a difference in the last rows changes every day's cost.

### PST-011 - costs of unrounded positions
**Stage / case:** `pnl` (costs), `p1-ewmac`
**Symptom:** `p1-ewmac` has no buffering and runs with `roundpositions=False`, so pysystemtrade holds unrounded positions and charges every change of them, while AFTS3 charges the changes of the rounded position. With pysystemtrade's deflator in AFTS3's cost function (check `pnl_costs.from_pst_buffered_pst_deflator`) the costs differ on 10 440 of 10 446 compared dates, by at most 7.6e-5 % of capital (2020-10-12): pysystemtrade trades on 10 446 days, AFTS3's rounded position changes on 10 019; the totals are −2.8211 % and −2.8201 % of capital. In `p2-ch11` both round (equal costs).
**Cause:** AFTS3 rounds the position before differencing it (`src/afts3/trading/costs.py:36`, the book's `chapter5.calculate_costs_deflated_for_vol`) but earns its P&L on the unrounded position; pysystemtrade's `roundpositions` rounds the position for both (`systems/accounts/pandl_calculators/pandl_calculation.py:157`) and its trades are that position's differences (`sysobjects/fills.py:98`). `pst_run_options` keeps it false so that the gross P&L matches AFTS3's.
**Class:** convention
**Resolution:** tolerated (bound: 7.7e-5 % of capital per day, absolute, on `pnl_costs.from_pst_buffered_pst_deflator` in `p1-ewmac`).
**Effect:** 0.035 % of the total cost (−2.8201 % against −2.8211 % of capital over 1982–2022). pysystemtrade warns that unrounded positions overstate fixed costs.

### PST-012 - P&L where nothing is booked
**Stage / case:** `pnl`, `p1-ewmac` and `p2-ch11`
**Symptom:** pysystemtrade books 0 where AFTS3 has NaN: the gross P&L before the first position and on business days without a price (check `pnl_gross.from_pst_buffered`: 264 dates for SP500_micro in `p1-ewmac`, 262 in `p2-ch11`, 312 for GAS_US; on all other dates the gross P&L is equal, largest difference 3.5e-13 % of capital), and the net P&L before the first position (`pnl.from_pst_buffered_vol`: 3, 2 and 2 dates). Costs the other way round: pysystemtrade's cost is NaN before its first trade, where AFTS3 charges 0 for a zero trade (`p2-ch11` SP500_micro: 17 dates on `pnl_costs.from_pst_buffered_vol`, 16 on `pnl_costs.from_pst_buffered_pst_deflator`; GAS_US 1 on the latter).
**Cause:** pysystemtrade sets a NaN return to 0 (`systems/accounts/pandl_calculators/pandl_calculation.py:233`) and sums the P&L per business day (`pandl_calculation.py:73`); its cost curve starts at the first fill (`sysobjects/fills.py:98` drops a NaN trade) and `net = gross.add(costs, fill_value=0)` (`systems/accounts/pandl_calculators/pandl_generic_costs.py:106`). AFTS3 leaves a return NaN where the position or the price is missing (`src/afts3/analytics/returns.py:19`, `src/afts3/backtest/pnl.py:34`), and `aggregate_returns` skips it.
**Class:** convention
**Resolution:** tolerated (`NAN_EQUALS_ZERO` on the P&L checks named above: a NaN against an exact 0 passes).
**Effect:** none on sums; a statistic computed per row also counts pysystemtrade's zero days.

### PST-013 - carry: missing and zero rolls
**Stage / case:** `forecast_raw_carry<span>`, `p2-ch11`
**Symptom:** AFTS3's `smoothed_carry` on its carry table (the exported multiple prices) and pysystemtrade's vol (checks `forecast_raw_carry<span>.from_pst_vol`) differs from pysystemtrade's raw carry on most compared dates: SP500_micro on 8 402, 9 727, 10 281 and 10 384 of 10 393 (spans 5, 20, 60, 120), largest difference before the scalar 0.27 to 0.30; GAS_US on 8 106 to 8 370 of 8 380, largest 3.98 (span 5, 1990-11-27), 3.63, 1.93 and 1.54. After the scalar (30) and the cap, GAS_US's carry forecasts differ by more than one forecast point on 1 383 to 2 586 of 8 380 dates and have opposite signs (both beyond ±1) on 72 to 196; SP500_micro's differ by up to 8.9 points, by more than one point on 896 to 1 391 dates, never in sign. The scalar and cap are the same (`forecast_<rule>.from_pst_raw` is equal). Two causes; removing both from a copy of AFTS3's formula reproduces pysystemtrade's raw carry to 8.4e-15 (scratch). (1) A row without an annualised roll (4 103 of SP500_micro's 10 434 carry rows and 2 285 of GAS_US's 8 382, nearly all because the carry contract has no price) is forward-filled by AFTS3 and left out by pysystemtrade; with only this cause left the largest difference is 0.27 to 0.30 (SP500_micro) and 1.54 to 3.98 (GAS_US). (2) A zero roll (carry price equal to price, 45 and 48 rows) is 0 in AFTS3 and NaN in pysystemtrade; alone it gives at most 0.048 and 0.244.
**Cause:** AFTS3 divides the forward-filled annualised carry by the forward-filled annual vol on the union of their dates and smooths with `ewm(span=span)` (`src/afts3/forecasts/rules/carry.py:40` and `:48`, the book's `chapter10.calculate_vol_adjusted_carry`). pysystemtrade sets a zero roll to NaN (`sysobjects/carry_data.py:37`), averages the annualised roll per business day (`systems/rawdata.py:596`), divides it by 16 times its vol without filling (`rawdata.py:617`), and `raw_carry.ewm(smooth_days)` (`systems/provided/rules/carry.py:21`) passes over the NaN rows. The smoothing decay is the same (`smooth_days = (span − 1)/2`, BUG-004); no setting fills or keeps the rolls.
**Class:** convention
**Resolution:** tolerated (bound: 4.0, 3.7, 2.0 and 1.6 before the scalar, absolute, on `forecast_raw_carry5`, `20`, `60` and `120.from_pst_vol` in `p2-ch11`, set by GAS_US).
**Effect:** carry is four of the seven rules of `p2-ch11`, so the combined forecast and position follow; on GAS_US, whose carry contract often has no price, the carry forecasts change sign on up to 196 days. Which is closer to the market is not settled here: a forward-filled roll is a stale value repeated, an omitted one gives the last observed rolls more weight as time passes.

### PST-014 - instrument weights renormalised over instruments with a position
**Stage / case:** `position` and `buffered_position`, `p2-ch11`
**Symptom:** AFTS3's position on pysystemtrade's combined forecast and vol (check `position.from_pst_combined_vol`) is exactly half of pysystemtrade's on SP500_micro's 2 052 business days from 1982-09-16 to 1990-07-27 (largest difference 4 967 contracts, 1984-06-08) and equal from 1990-07-30, the day of GAS_US's first position (except PST-009's last 15 days). AFTS3's buffering of pysystemtrade's position (check `buffered_position.from_pst_position_vol`) differs on 2 040 of those days, by up to 338 contracts (1984-02-02), as its band is half as wide. GAS_US is equal on both checks.
**Cause:** pysystemtrade zeroes the weight of an instrument without a position and renormalises the others to sum to 1 (`syscore/pandas/strategy_functions.py:238` through `systems/portfolio.py:464`, then `weights_sum_to_one` at `portfolio.py:441`): SP500_micro's weight is 1.0 until GAS_US has a position, then 0.5. Its forecast-method buffer uses that weight (`systems/buffering.py:168`). AFTS3 applies the configured weight 0.5 throughout (`src/afts3/risk/sizing.py:62`), as the book does. No setting turns the renormalisation off (`instrument_weight_ewma_span: 1` only removes the smoothing).
**Class:** design difference
**Resolution:** tolerated (bound: relative 0.51 on `position.from_pst_combined_vol` and 340 contracts, absolute, on `buffered_position.from_pst_position_vol` in `p2-ch11`).
**Effect:** pysystemtrade runs SP500_micro at twice the configured risk until GAS_US starts: its gross P&L for SP500_micro is −74.0 % of capital up to 1990-07-27 and +79.6 % afterwards (5.6 % in all), so the early losses count about twice. Halving the early part (scratch, ignoring the buffer's path) gives about 42.6 %, against AFTS3's 34.9 % net: this is most of the end-to-end difference in SP500_micro's P&L in `p2-ch11` (PST-005's effect).

### PST-015 - rows without contract ids in an export
**Stage / case:** export of multiple prices, `p1-ewmac` and `p2-ch11`
**Symptom:** AFTS3's carry tables have rows without contract ids: 239 for SP500_micro, 280 for GAS_US (1 for US10, in no case); every one has NaN price and NaN carry. Exported as they are, pysystemtrade's CSV reader turns each missing contract into `""`, and its carry stage fails converting that to a number, so the `p2-ch11` run stops.
**Cause:** pysystemtrade's multiple prices hold a price and a carry contract on every row; its CSV reader turns a missing contract into `""` (`syscore.genutils.str_of_int`), which `sysobjects/carry_data.py:44` (`carry_contract.astype(float)`) cannot parse. AFTS3's carry schema allows `<NA>` contracts on rows without prices.
**Class:** convention
**Resolution:** configured away: `tools/make_pst_parity.py` exports with `export_csv(..., skip_rows_without_contracts=True)` (its constant `SKIP_ROWS_WITHOUT_CONTRACTS`, also recorded in `meta.json`), which leaves those rows out and raises `ValueError` for a row with a price or carry but no contract (`test_skip_rows_without_contracts`, `test_skip_rows_without_contracts_refuses_a_priced_row`, `test_make_pst_parity_exports_without_rows_lacking_contracts`).
**Effect:** none: the rows hold no value, and pysystemtrade's business-day views turn those days into NaN rows anyway (PST-007), where AFTS3's annualised carry is NaN too.
