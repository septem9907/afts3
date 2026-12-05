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

## Configuration (`pst_system_config`)

One row per key of `afts3.integrations.pysystemtrade.pst_config.pst_system_config`, plus the run options and export choices of the parity harness.

| AFTS3 | pysystemtrade | Notes |
|---|---|---|
| `afts3.integrations.pysystemtrade.pst_config.pst_system_config` | `sysdata.config.configdata.Config` | the dict the driver passes to `Config`; every key below is set, so no value AFTS3 has comes from pysystemtrade's defaults (no private config is read) |
| all data (`start_date`) | `sysdata.sim.sim_data.simData` | `start_date: 1900-01-01`, before any AFTS3 data (`_resolve_start_date`) |
| base currency USD (`fx_rate` converts to USD) | `sysdata/config/defaults.yaml:base_currency` | `USD` |
| `capital` | `sysdata/config/defaults.yaml:notional_trading_capital` |  |
| `risk_target` | `sysdata/config/defaults.yaml:percentage_vol_target` | `100 × risk_target` |
| fixed capital | `sysdata/config/defaults.yaml:capital_multiplier` | `func: syscore.capital.fixed_capital` |
| fixed capital, function | `syscore.capital.fixed_capital` |  |
| `afts3.risk.volatility.blended_vol` | `sysdata/config/defaults.yaml:volatility_calculation` | `func: sysquant.estimators.vol.mixed_vol_calc`; price differences, not AFTS3's percentage returns, and the long-run part is an EWMA, not a rolling mean |
| `blended_vol`, estimator | `sysquant.estimators.vol.mixed_vol_calc` | `backfill: False` (no back-filled first vol, as in AFTS3) |
| returns of `blended_vol` | `sysdata/config/defaults.yaml:name_returns_attr_in_rawdata` | `daily_returns` (price differences of the adjusted price); pysystemtrade's vol must be in price units |
| vol in daily units | `sysdata/config/defaults.yaml:multiplier_to_get_daily_vol` | `1.0` |
| `vol.span` | `sysdata/config/defaults.yaml:days` |  |
| `ewm(span).std()` without `min_periods` | `sysdata/config/defaults.yaml:min_periods` | `0`, pandas' default, as AFTS3 |
| `vol.long_run_years` | `sysdata/config/defaults.yaml:slow_vol_years` |  |
| `vol.long_run_weight` | `sysdata/config/defaults.yaml:proportion_of_slow_vol` |  |
| no vol minimum | `sysdata/config/defaults.yaml:vol_abs_min` | `0.0`: no absolute minimum |
| rule `ewmac` (`fast_span`) | `systems/provided/futures_chapter15/futuresconfig.yaml:ewmac16_64` | variation `ewmac{fast}_{4 fast}`: `systems.provided.rules.ewmac.ewmac`, `Lfast` and `Lslow`, data `rawdata.get_daily_prices`, `rawdata.daily_returns_volatility` |
| rule `ewmac`, function | `systems.provided.rules.ewmac.ewmac` | EWMAs with `min_periods=1` (AFTS3: 2), divided by the forward-filled vol |
| rule `carry` (`span`) | `systems/provided/futures_chapter15/futuresconfig.yaml:carry` | variation `carry{span}`: `systems.provided.rules.carry.carry`, data `rawdata.raw_carry`, `smooth_days = (span − 1) / 2` |
| rule `carry`, function | `systems.provided.rules.carry.carry` | `raw_carry.ewm(smooth_days)` is a centre of mass; `(span − 1) / 2` gives the decay of AFTS3's `ewm(span=span)` (BUG-004) |
| the rules of the config | `systems/provided/futures_chapter15/futuresconfig.yaml:trading_rules` | one entry per AFTS3 rule; two rules with one variation name are refused |
| fixed forecast scalars | `sysdata/config/defaults.yaml:use_forecast_scale_estimates` | `False` |
| `EWMAC_SCALARS`, `CARRY_SCALAR` | `systems.forecast_scale_cap.ForecastScaleCap` | `forecast_scalars[variation]`, read by `_get_forecast_scalar_fixed` when the rule has no `forecast_scalar` |
| `FORECAST_CAP` | `sysdata/config/defaults.yaml:forecast_cap` | `20.0` |
| `-FORECAST_CAP` | `systems.forecast_scale_cap.ForecastScaleCap` | `forecast_floor: -20.0` (`get_forecast_floor`) |
| average absolute forecast 10 | `sysdata/config/defaults.yaml:average_absolute_forecast` | `10.0` |
| fixed forecast weights | `sysdata/config/defaults.yaml:use_forecast_weight_estimates` | `False` |
| rule `weight`s, else equal | `systems/provided/futures_chapter15/futuresconfig.yaml:forecast_weights` | normalised to sum to 1; pysystemtrade renormalises over the forecasts present, as AFTS3 |
| weights without smoothing | `sysdata/config/defaults.yaml:forecast_weight_ewma_span` | `1`: no smoothing |
| no rule dropped for cost | `sysdata/config/defaults.yaml:forecast_post_ceiling_cost_SR` | `999` |
| fixed FDM | `sysdata/config/defaults.yaml:use_forecast_div_mult_estimates` | `False` |
| `fdm` (`get_fdm(n_rules, fdm_table)` under `fdm: auto`) | `sysdata/config/defaults.yaml:forecast_div_multiplier` |  |
| fixed instrument weights | `sysdata/config/defaults.yaml:use_instrument_weight_estimates` | `False` |
| instrument `weight`s | `systems/provided/futures_chapter15/futuresconfig.yaml:instrument_weights` | must sum to 1 (pysystemtrade normalises them; AFTS3 does not); renormalised over the instruments with a position |
| weights without smoothing | `sysdata/config/defaults.yaml:instrument_weight_ewma_span` | `1`: no smoothing |
| fixed IDM | `sysdata/config/defaults.yaml:use_instrument_div_mult_estimates` | `False` |
| `idm` | `sysdata/config/defaults.yaml:instrument_div_multiplier` |  |
| no long-only instrument | `sysdata/config/defaults.yaml:long_only_instruments` | `[]` |
| `buffer_position` band `\|average position\| × fraction` | `sysdata/config/defaults.yaml:buffer_method` | `buffering` is the `forecast` method (F1); `none` is `none` |
| `position_management.buffer_fraction` | `sysdata/config/defaults.yaml:buffer_size` |  |
| move to the band's nearest edge | `sysdata/config/defaults.yaml:buffer_trade_to_edge` | `True` |
| cash costs per contract | `sysdata/config/defaults.yaml:use_SR_costs` | `False` |
| costs deflated by vol (NOTE-001) | `sysdata/config/defaults.yaml:vol_normalise_currency_costs` | `True`; pysystemtrade's deflator is a 180-day price-difference std over its final value |
| no roll costs | `sysdata/config/defaults.yaml:multiply_roll_costs_by` | `0.0`; the export has no `rollconfig.csv`, so `rolls_per_year` is 0 as well |
| `cost_per_contract` of the config | `data/futures/csvconfig/spreadcosts.csv` | `pst_export_costs(config)` passed to `export_csv(costs=...)`; zero for every instrument with `costs_enabled: false` |
| `afts3.integrations.pysystemtrade.pst_config.pst_run_options` | `systems.accounts.account_instruments.accountInstruments` | `delayfill: False`; `roundpositions` true under buffering or `round_positions` |
| `export_csv(skip_rows_without_contracts=True)` | `sysobjects.carry_data.rawCarryData` | pysystemtrade's carry reads contract ids as floats and fails on `""`; the rows left out hold no price or carry |

## Parity harness

`tools/make_pst_parity.py` writes `tests/fixtures/parity/<case>/<instrument>/<stage>.parquet`; each case's `meta.json` repeats the method and units of every stage.

| AFTS3 | pysystemtrade | Notes |
|---|---|---|
| `tools/make_pst_parity.py` | `systems.provided.futures_chapter15.basesystem.futures_system` | the System `tools/pst/run_case.py` builds, over `sysdata.sim.csv_futures_sim_data.csvFuturesSimData` on the export |
| `tools/pst/run_case.py`, data | `sysdata.sim.csv_futures_sim_data.csvFuturesSimData` | every CSV class reads the export (`csv_data_paths`); a path with `.` is refused |
| stage `vol` | `systems.rawdata.RawData` | `daily_returns_volatility`: price points per day (std of business-day price differences) |
| stage `forecast_raw_<rule>` | `systems.forecasting.Rules` | `get_raw_forecast`: before the forecast scalar |
| stage `forecast_<rule>` | `systems.forecast_scale_cap.ForecastScaleCap` | `get_capped_forecast`: scaled and capped |
| stage `combined_forecast` | `systems.forecast_combine.ForecastCombine` | `get_combined_forecast`: weighted, times the FDM, capped |
| stage `position` | `systems.portfolio.Portfolios` | `get_notional_position`: contracts, unrounded, with instrument weight and IDM |
| stage `buffered_position` | `systems.accounts.account_buffering_system.accountBufferingSystemLevel` | `get_buffered_position(roundpositions=...)`: contracts |
| stage `pnl` | `systems.accounts.account_instruments.accountInstruments` | `pandl_for_instrument(delayfill=False, roundpositions=...)`: `gross`, `costs`, `net` as percent of capital per business day (`accountCurve.percent`) |
| `tests/parity/test_parity.py`, `pst_daily_price` | `syscore.pandas.frequency.resample_prices_to_business_day_index` | pysystemtrade's daily price of the export, rebuilt for the stage-isolated checks (`resample("1B").last()`, PST-007) |
| `tests/parity/test_parity.py`, `pst_kept_rolls` | `sysobjects.carry_data.rawCarryData` | the carry rows whose roll pysystemtrade uses (no zero roll, `raw_futures_roll`; no missing annualised roll), rebuilt for the exact carry check (PST-013) |
| `tests/parity/test_parity.py`, `pst_cost_deflator` | `syscore.pandas.strategy_functions.calculate_cost_deflator` | pysystemtrade's cost deflator, rebuilt to isolate the cost difference (PST-010, PST-011) |
| `tools/pst/run_case.py`, `check_forecast_weights` | `systems.forecast_combine.ForecastCombine` | `get_forecast_weights` must hold every configured rule with a positive weight: a rule above `forecast_post_ceiling_cost_SR` or with a NaN SR cost is dropped |
