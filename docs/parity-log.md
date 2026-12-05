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

## Entries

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
