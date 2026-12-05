# pysystemtrade map

This file relates AFTS3 concepts to the pysystemtrade modules, classes and configuration
keys they correspond to, at the pinned commit (`afts3.integrations.pysystemtrade.PINNED_COMMIT`).
Differences between the two are classified in [parity-log.md](parity-log.md).

There is one table per area, with the header `| AFTS3 | pysystemtrade | Notes |`:

- `AFTS3`: a class, function or concept of AFTS3.
- `pysystemtrade`: the counterpart, as a dotted path (`pkg.module.Name`), a file path
  (`path/file.ext`) or a configuration key (`path/file.yaml:key`), each in backticks.
  A dash means there is none.
- `Notes`: anything worth knowing, e.g. a parity-log ID.

Every `PST:` line in the docstrings of `src/afts3` must appear in the `pysystemtrade` column,
and every path there must exist at the pin. `tests/traceability/test_pysystemtrade_map.py`
enforces both; the second check needs the sibling (`AFTS3_PST_ROOT=../pysystemtrade uv run
pytest -m pysystemtrade`).

## Data access

| AFTS3 | pysystemtrade | Notes |
|---|---|---|
| `afts3.data.repository.MarketDataRepository` | `sysdata.sim.futures_sim_data.futuresSimData` | the interface the engine reads prices, carry, FX and costs through |
| `afts3.integrations.pysystemtrade.repository.PstParquetRepository` | `sysdata.parquet.parquet_access.ParquetAccess` | reads `<store>/<data_type>/<identifier>.parquet` |
| `PstParquetRepository.daily_prices` (adjusted) | `sysdata.parquet.parquet_adjusted_prices.parquetFuturesAdjustedPricesData` | column `price`; `current` is the multiple prices' `PRICE`, see PST-002 |
| `PstParquetRepository.carry` | `sysdata.parquet.parquet_multiple_prices.parquetFuturesMultiplePricesData` | six columns; missing contract ids are `""`; forward columns, see PST-003 |
| `PstParquetRepository.fx_rate` | `sysdata.parquet.parquet_spotfx_prices.parquetFxPricesData` | identifier `EURUSD` |

## Writers

| AFTS3 | pysystemtrade | Notes |
|---|---|---|
| `afts3.integrations.pysystemtrade.store.write_store` | `sysdata.parquet.parquet_access.ParquetAccess` | writes the three collections as pysystemtrade's Parquet classes would |
| `write_store`, adjusted prices | `sysdata.parquet.parquet_adjusted_prices.parquetFuturesAdjustedPricesData` | |
| `write_store`, multiple prices | `sysdata.parquet.parquet_multiple_prices.parquetFuturesMultiplePricesData` | |
| `write_store`, spot FX | `sysdata.parquet.parquet_spotfx_prices.parquetFxPricesData` | |
| `afts3.integrations.pysystemtrade.export.export_csv`, adjusted prices | `sysdata.csv.csv_adjusted_prices.csvFuturesAdjustedPricesData` | |
| `export_csv`, multiple prices | `sysdata.csv.csv_multiple_prices.csvFuturesMultiplePricesData` | index label `DATETIME` |
| `export_csv`, spot FX | `sysdata.csv.csv_spot_fx.csvFxPricesData` | |
| `tools/pst/csv_to_store.py`, adjusted prices | `sysdata.futures.adjusted_prices.futuresAdjustedPricesData` | `add_adjusted_prices` writes the frame the CSV class read; the round trip in `tests/integration/test_pst_roundtrip.py` |
| `tools/pst/csv_to_store.py`, multiple prices | `sysdata.futures.multiple_prices.futuresMultiplePricesData` | `add_multiple_prices` |
| `tools/pst/csv_to_store.py`, spot FX | `sysdata.fx.spotfx.fxPricesData` | `add_fx_prices` |
| `afts3.integrations.pysystemtrade.formats.int64_to_contracts` | `syscore.genutils.str_of_int` | `<NA>` becomes `""` |
| `afts3.integrations.pysystemtrade.formats.fx_identifier` | `sysdata.parquet.parquet_spotfx_prices.parquetFxPricesData` | `EUR` gives `EURUSD` |

## Time stamps

| AFTS3 | pysystemtrade | Notes |
|---|---|---|
| `afts3.integrations.pysystemtrade.formats.daily_index` | `syscore.pandas.frequency.resample_prices_to_business_day_index` | pysystemtrade's rule: one row per business day with a stamp (Saturday and Sunday stamps join the Friday before), each column's last valid value, midnight in `ns`; no row for a business day without a stamp, see PST-001 and PST-004 |
| `afts3.integrations.pysystemtrade.formats.daily_multiple_prices` | `syscore.pandas.frequency.resample_prices_to_business_day_index` | `daily_index` for multiple prices, each contract kept with its price's stamp; `PRICE` rows equal pysystemtrade's (`PRICE.resample("1B").last()`), `CARRY` is the last valid value of the bin where pysystemtrade averages the annualised roll per business day (`daily_annualised_roll`), a difference the parity tests classify; see PST-001 and PST-004 |
| `afts3.integrations.pysystemtrade.formats.calendar_daily_index` | — | spot FX: one row per calendar day with a stamp (pysystemtrade resamples only daily prices to business days, so a Sunday FX stamp stays its own row), see PST-004 |

## Instrument catalogue

| AFTS3 | pysystemtrade | Notes |
|---|---|---|
| catalogue `multiplier`, currency | `data/futures/csvconfig/instrumentconfig.csv` | `Pointsize`, `Currency` |
| catalogue `cost_per_contract` | `data/futures/csvconfig/spreadcosts.csv` | `SpreadCost` is `cost_per_contract / multiplier` in the export |

## Configuration

| AFTS3 | pysystemtrade | Notes |
|---|---|---|
| `buffer_position` band `\|average position\| × fraction` | `sysdata/config/defaults.yaml:buffer_method` | AFTS3's band is the `forecast` method; `buffer_size` is the fraction |
| buffer fraction | `sysdata/config/defaults.yaml:buffer_size` | |
