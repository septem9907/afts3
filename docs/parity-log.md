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

## Entries

### PST-001 - time stamps
**Stage / case:** Stage A, reading a pysystemtrade store
**Symptom:** pysystemtrade's Parquet files carry `datetime64[us]` stamps (written with `coerce_timestamps="us"`), and IB-built prices can hold several stamps in one day (a daily close merged with hourly bars, or a 23:00 stamp). AFTS3's tables need one row per day at midnight in `datetime64[ns]` (`validate`), so a plain read fails or leaves duplicate days.
**Cause:** the two systems keep different time resolutions: pysystemtrade keeps whatever time stamp the data source gave, AFTS3 keeps daily midnight stamps.
**Class:** convention
**Resolution:** configured away by `afts3.integrations.pysystemtrade.formats.daily_index`: stable sort, then one row per calendar day that has a stamp, holding each column's last valid value of that day (NaN only when the column has no valid value that day), stamped at midnight in `ns`, index named `date`; a tz-aware or non-datetime index raises `ValueError`. For multiple prices, `formats.daily_multiple_prices` takes each contract from the stamp of its price's last valid value (from the day's last stamp when that price has none). A day with a single stamp is unchanged. Open point: this matches pysystemtrade's own daily view (last valid value per column), except that a weekend stamp keeps its own calendar day here, while pysystemtrade's business-day resample folds it into the Friday before.
**Effect:** none on daily data with one stamp per day; on several stamps per day each column takes its last valid value.

### PST-002 - one current price
**Stage / case:** Stage A, daily `current` price
**Symptom:** pysystemtrade holds one current price per day (the multiple prices' `PRICE`); AFTS3's data has two, the daily `current` and the carry table's `price`. They differ in the data AFTS3 ships: for US10 the daily `current` equals the carry `price` on 305 of 10 096 dates, for SP500_micro on 10 172 of 10 173 (2022-09-09 differs by 1.0), for GAS_US on all 8 071. Read back from a pysystemtrade store, `daily_prices(code).current` therefore differs from AFTS3's own for US10 on almost every date and for SP500_micro from 2022-09-09.
**Cause:** the carry calendar differs from the price calendar and US10 carry is stamped one business day late (NOTE-002 in `docs/bug-log.md`); `PstParquetRepository.daily_prices` takes `current` from `PRICE` on the adjusted prices' dates (`daily_index`).
**Class:** convention
**Resolution:** tolerated; the bridge follows pysystemtrade's model, so `current` is `PRICE` and nothing is written to the store that pysystemtrade would not hold.
**Effect:** measured in the round trip by `tests/integration/test_pst_roundtrip.py`; the numbers are not yet entered here.

### PST-003 - forward columns in an export
**Stage / case:** Stage A, exporting forward columns
**Symptom:** AFTS3's carry table may hold the optional columns `forward` and `forward_contract`; an export and a store written by AFTS3 hold `FORWARD` as NaN and `FORWARD_CONTRACT` as `""` when the repository has none, and AFTS3 reads a store whose forward columns are all empty as a carry table without them.
**Cause:** pysystemtrade's multiple prices always have the six columns, AFTS3's carry schema has two optional ones.
**Class:** convention
**Resolution:** configured away: `write_store` and `export_csv` write the empty forward columns, and `PstParquetRepository.carry` drops them again when both are empty.
**Effect:** none; the carry table read back equals the one written.
