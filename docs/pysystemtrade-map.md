# pysystemtrade map

This file relates AFTS3 concepts to the pysystemtrade modules, classes and configuration
keys they correspond to, at the pinned commit (`afts3.integrations.pysystemtrade.PINNED_COMMIT`).
Differences between the two are classified in [parity-log.md](parity-log.md).

There is one table per area, with the header `| AFTS3 | pysystemtrade | Notes |`:

- `AFTS3`: a class, function or concept of AFTS3.
- `pysystemtrade`: the counterpart, as a dotted path (`pkg.module.Name`, or `pkg.module.Class.method`), a file path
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
| `PstParquetRepository.carry` | `sysdata.parquet.parquet_multiple_prices.parquetFuturesMultiplePricesData` | six columns; missing contract ids are `""`; forward columns, see PST-003; read through `formats.daily_carry`, so a business day's `carry` follows pysystemtrade's mean of the annualised roll over the day, see PST-017 |
| `PstParquetRepository.fx_rate` | `sysdata.parquet.parquet_spotfx_prices.parquetFxPricesData` | identifier `EURUSD` |

## Writers

| AFTS3 | pysystemtrade | Notes |
|---|---|---|
| `afts3.integrations.pysystemtrade.store.write_store` | `sysdata.parquet.parquet_access.ParquetAccess` | writes the three collections as pysystemtrade's Parquet classes would |
| `write_store`, adjusted prices | `sysdata.parquet.parquet_adjusted_prices.parquetFuturesAdjustedPricesData` | |
| `write_store`, multiple prices | `sysdata.parquet.parquet_multiple_prices.parquetFuturesMultiplePricesData` | |
| `write_store`, spot FX | `sysdata.parquet.parquet_spotfx_prices.parquetFxPricesData` | |
| `afts3.integrations.pysystemtrade.reconcile.strategy_positions` | `sysdata.parquet.parquet_historic_strategy_positions.parquetStrategyPositionData` | reads `strategy_positions/<strategy> <code>.parquet` (identifier `instrumentStrategy.key`, one space), column `position`, naive local-time fill stamps kept as stamps; `reconcile` compares them with the targets files' bands, converting `created_utc` to naive time in a given zone (default the machine's) |
| `afts3.integrations.pysystemtrade.reconcile.reconcile`, no record | `sysdata.production.historic_strategy_positions.strategyPositionData.get_current_position_for_instrument_strategy_object` | an instrument with no strategy-position file, or an empty one, is position 0 there, and the order generator trades from it (`actual_positions.get(instrument_code, 0.0)`, `sysexecution/strategies/classic_buffered_positions.py`); `reconcile` reads it as 0 too, tests it against the band and marks the row `recorded` False |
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
| `afts3.integrations.pysystemtrade.formats.daily_multiple_prices` | `syscore.pandas.frequency.resample_prices_to_business_day_index` | `daily_index` for multiple prices, each contract kept with its price's stamp; `PRICE` rows equal pysystemtrade's (`PRICE.resample("1B").last()`); `CARRY` is the last valid value of the bin here, and the carry table reads it through `daily_carry` (next row); see also PST-001 and PST-004 |
| `afts3.integrations.pysystemtrade.formats.daily_carry` | `systems.rawdata.RawData.daily_annualised_roll`, `sysobjects.carry_data.rawCarryData.raw_futures_roll`, `sysobjects.carry_data.rawCarryData.roll_differentials`, `syscore.pandas.strategy_functions.apply_abs_min`, `syscore.pandas.pdutils.uniquets` | `daily_multiple_prices` with pysystemtrade's daily carry: the annualised roll on the raw stamps (a zero roll NaN, the contracts' distance raised to one day where shorter but not zero, equal stamps reduced to each series' last valid value), averaged per business day (`resample("1B").mean()`); on a day with two or more stamps `CARRY = PRICE − mean × d`, so `annualised_carry` returns the mean; NaN where the mean is not finite or the row's own contracts give no distance; a day with one stamp unchanged, see PST-017 |
| `afts3.integrations.pysystemtrade.formats.calendar_daily_index` | — | spot FX: one row per calendar day with a stamp (pysystemtrade resamples only daily prices to business days, so a Sunday FX stamp stays its own row), see PST-004 |

## Sibling checkout

| AFTS3 | pysystemtrade | Notes |
|---|---|---|
| `afts3.integrations.pysystemtrade.runner.check_pin` | `sysdata/config/defaults.yaml`, `systems/provided/futures_chapter15/futuresconfig.yaml`, `data/futures/csvconfig/instrumentconfig.csv`, `data/futures/csvconfig/spreadcosts.csv`, `data/futures/csvconfig/rollconfig.csv` | no counterpart function: runs before every driver and refuses a checkout off `PINNED_COMMIT` (other than the bridge branch) or with a tracked `*.py`, `*.yaml`, `*.yml` or `*.csv` file changed, staged or not, a deletion included; the files listed are configuration it protects, which changes parity runs (every key `pst_system_config` does not set) and production; the owner's other uncommitted files are accepted |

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

## Volatility

| AFTS3 | pysystemtrade | Notes |
|---|---|---|
| `afts3.risk.volatility.blended_vol` | `sysquant.estimators.vol.mixed_vol_calc` | the stage `vol`. In pysystemtrade's units (price differences, daily) AFTS3's estimator is fed pysystemtrade's daily price in check `vol.from_pst_price`; it differs in the long-run part, a rolling mean in AFTS3 and an EWMA in pysystemtrade (PST-006). End to end AFTS3 uses percentage returns (PST-005), and pysystemtrade's vol leaves out the move after a day without a price (PST-016) |
| `afts3.risk.volatility.daily_returns` | `systems.rawdata.RawData.daily_returns` | price differences of the adjusted price; pysystemtrade takes them on its business-day price, so a day without a price is a NaN difference there (PST-007, PST-016) |
| `afts3.risk.volatility.VolEstimate.daily_price_terms` | `systems.rawdata.RawData.daily_returns_volatility` | daily vol in price points: the stage compared as `vol`, see PST-005 |
| `afts3.risk.volatility.percentage_returns` | — | no counterpart: pysystemtrade has no percentage-return series in the vol it sizes with (price differences, PST-005), and no parity check compares it |

## Forecasts

| AFTS3 | pysystemtrade | Notes |
|---|---|---|
| `afts3.forecasts.rules.trend.ewmac` | `systems.provided.rules.ewmac.ewmac` | the difference of two EWMAs before the vol division; the span and vol differences are in the `ewmac`, function row under Configuration |
| `afts3.forecasts.rules.trend.ewmac` divided by `VolEstimate.daily_price_terms` | `systems.forecasting.Rules.get_raw_forecast` | the stage `forecast_raw_<rule>`, before the scalar. Same formula: check `forecast_raw_<rule>.from_pst_price_vol` equals pysystemtrade's at 1e-9 when AFTS3 is fed pysystemtrade's daily price and vol; end to end the stage is skipped, as it follows the vol (PST-005) |
| `afts3.forecasts.rules.trend.ewmac_forecast` | `systems.forecast_scale_cap.ForecastScaleCap.get_capped_forecast` | the registered rule: raw forecast times its scalar, capped; the stage `forecast_<rule>`. The parity tests check the scalar and cap on pysystemtrade's raw forecast (`forecast_<rule>.from_pst_raw`, equal at 1e-9); end to end the stage is skipped (PST-005) |
| `afts3.forecasts.rules.carry.annualised_carry` | `systems.rawdata.RawData.annualised_roll` | the annualised roll from the carry table. pysystemtrade sets a zero roll to NaN earlier, in `sysobjects.carry_data.rawCarryData.raw_futures_roll`, and averages per business day in `daily_annualised_roll` (PST-013); no parity check compares this step alone, only through the kept rolls (`pst_kept_rolls`) |
| `afts3.forecasts.rules.carry.vol_adjusted_carry` | `systems.rawdata.RawData.raw_carry` | annualised carry over annual price vol; AFTS3 forward-fills both and divides on the union of their dates, pysystemtrade on the business-day average of its rolls (PST-013) |
| `afts3.forecasts.rules.carry.smoothed_carry` | `systems.provided.rules.carry.carry` | the EWMA smoothing: AFTS3 `ewm(span=span)`, pysystemtrade `ewm(smooth_days)` with a centre of mass, so the config passes `(span - 1) / 2` (BUG-004). Same formula on pysystemtrade's rolls: check `forecast_raw_carry<span>.from_pst_vol_pst_rolls` equals pysystemtrade's at 1e-9; on AFTS3's whole carry table it does not (PST-013) |
| `afts3.forecasts.rules.carry.carry_forecast` | `systems.forecast_scale_cap.ForecastScaleCap.get_capped_forecast` | the registered rule: smoothed carry times its scalar, capped; the stage `forecast_<rule>`, checked as `forecast_<rule>.from_pst_raw` (equal at 1e-9) and skipped end to end (PST-005). The raw part is the `smoothed_carry` row |

## Scaling and combination

| AFTS3 | pysystemtrade | Notes |
|---|---|---|
| `afts3.forecasts.scaling.cap` | `systems.forecast_scale_cap.ForecastScaleCap.get_capped_forecast` | scalar times raw forecast, clipped to plus and minus 20. Same formula: check `forecast_<rule>.from_pst_raw` equals pysystemtrade's at 1e-9 |
| `afts3.forecasts.scaling.EWMAC_SCALARS` | `systems.forecast_scale_cap.ForecastScaleCap.get_forecast_scalar` | fixed scalars in both (`use_forecast_scale_estimates: False`); the scaled forecast is `get_scaled_forecast`; same values, see the check above |
| `afts3.forecasts.scaling.get_fdm` | `systems.forecast_combine.ForecastCombine.get_forecast_diversification_multiplier` | AFTS3 looks the multiplier up by rule count; the parity config gives pysystemtrade the same number as a fixed FDM, so no estimate enters |
| `afts3.forecasts.combine.combine_forecasts` | `systems.forecast_combine.ForecastCombine.get_combined_forecast` | the stage `combined_forecast`: weighted mean times FDM, capped. Same formula: check `combined_forecast.from_pst_forecasts` equals pysystemtrade's at 1e-9, except on an instrument's first two days where no rule has a forecast, 0 in pysystemtrade and NaN in AFTS3 (PST-008) |
| `afts3.forecasts.combine.combine_forecasts` weights | `systems.forecast_combine.ForecastCombine._fix_weights_to_forecasts` | AFTS3 renormalises the weights over the rules present on a row; pysystemtrade adjusts the weights for missing forecasts in this method (via `fix_weights_vs_position_or_forecast`). No parity check compares it: the parity weights are all equal and every rule has a forecast |
| `afts3.backtest.engine.compute_forecasts` | `systems.forecast_combine.ForecastCombine.get_combined_forecast` | rules, scalar, cap and combination for each instrument; chained check `combined_forecast.chain_from_pst_price_vol` (PST-008 on the same two days) |

## Sizing and buffering

| AFTS3 | pysystemtrade | Notes |
|---|---|---|
| `afts3.risk.sizing.average_position` | `systems.positionsizing.PositionSizing.get_average_position_at_subsystem_level` | contracts for the target risk at average forecast. AFTS3 folds capital, IDM and instrument weight into the numerator; pysystemtrade applies the weight and IDM later in `systems.portfolio.Portfolios.get_notional_position_before_risk_scaling` |
| `afts3.risk.sizing.position_from_forecast` | `systems.positionsizing.PositionSizing.get_subsystem_position` | average position times forecast over 10. After pysystemtrade's multiple prices end its vol scalar stops (PST-009) |
| `afts3.backtest.engine.compute_positions` | `systems.portfolio.Portfolios.get_notional_position` | the stage `position`: unrounded contracts with instrument weight and IDM. Same formula in `position.from_pst_combined_vol` except SP500_micro's last 15 days (PST-009) and while one instrument has a position (pysystemtrade renormalises the instrument weights, PST-014) |
| `afts3.risk.sizing.average_position`, instrument `weight` | `systems.portfolio.Portfolios.get_instrument_weights` | AFTS3 keeps the configured weight for every date; pysystemtrade zeroes an instrument without a position and renormalises (PST-014) |
| `afts3.risk.sizing.average_position`, `idm` | `systems.portfolio.Portfolios.get_instrument_diversification_multiplier` | fixed IDM in both (`use_instrument_div_mult_estimates: False`), the same number |
| `afts3.trading.buffering.buffer_position` | `systems.accounts.account_buffering_system.accountBufferingSystemLevel.get_buffered_position` | the stage `buffered_position`: a band of the average position times a fraction, moving to the nearest edge. pysystemtrade's forecast-method buffer uses the renormalised weight (PST-014) and its buffer is `systems.buffering.get_forecast_method_buffer`; the check `buffered_position.from_pst_position_vol` is exact apart from PST-009 and PST-014 |
| `afts3.trading.buffering.buffer_band` | `systems.buffering.calculate_buffers` | the two edges of the band (lower, upper): `\|average position\| × fraction` around the optimal position, forward-filled and rounded to whole contracts; `buffer_position` clamps to them. pysystemtrade's `calculate_buffers` returns one half-width series by its configured `buffer_method` (`forecast`, `position` or `none`; PST-014) and `systems.buffering.apply_buffers_to_position` forms the edges as `position.ffill() ± buffer.ffill()` without rounding (`systems/buffering.py:25-32`); production takes the last row (`.iloc[-1]`). AFTS3 forward-fills the sum and rounds the edges to whole contracts, and sends those rounded edges (spec §6.4); no parity-log entry covers this rounding or forward-fill order |
| `afts3.backtest.targets.latest_targets` | `sysproduction.strategy_code.run_system_classic.runSystemClassic` | each instrument's latest optimal position and band, from the engine's stages up to `compute_positions`; the file the bridge writes is what pysystemtrade's production hook trades from. `runSystemClassic` runs the system and writes its optimal positions and buffers for the production strategy; AFTS3 refuses instruments whose last finite adjusted price dates differ |
| `afts3.backtest.engine.manage_positions` | `systems.accounts.account_buffering_system.accountBufferingSystemLevel.get_buffered_position` | buffering or none, then rounding to whole contracts with `round_positions`; pysystemtrade rounds in the same call (`roundpositions`); chained check `buffered_position.chain_from_pst_price_vol` (PST-009, PST-014) |

## Returns and costs

| AFTS3 | pysystemtrade | Notes |
|---|---|---|
| `afts3.analytics.returns.perc_returns` | `systems.accounts.pandl_calculators.pandl_calculation.pandlCalculation.percentage_pandl` | gross return of yesterday's position as percent of capital (AFTS3 as a fraction, times 100 in the check). Same formula: check `pnl_gross.from_pst_buffered` equals pysystemtrade's at 1e-9 except where pysystemtrade books 0 and AFTS3 NaN (PST-012) |
| `afts3.backtest.engine.compute_returns` | `systems.accounts.account_instruments.accountInstruments.pandl_for_instrument` | the stage `pnl` (gross, costs, net); pysystemtrade runs on business days, AFTS3 books returns only on dates with a price (PST-007, PST-012). Check `pnl.from_pst_buffered_pst_deflator` with pysystemtrade's deflator |
| `afts3.trading.costs.deflated_cost_per_contract` | `systems.accounts.pandl_calculators.pandl_cash_costs.pandlCalculationWithCashCostsAndFills.normalise_costs_in_instrument_currency` | today's cost deflated back in time by vol over its final value (NOTE-001): AFTS3 with its blended vol in price points, pysystemtrade with a 180-day standard deviation of price differences (PST-010) |
| `afts3.trading.costs.deflated_cost_per_contract` deflator | `syscore.pandas.strategy_functions.calculate_cost_deflator` | the deflator alone, see PST-010; rebuilt in the parity tests as `pst_cost_deflator` |
| `afts3.trading.costs.historic_costs` | `systems.accounts.pandl_calculators.pandl_cash_costs.pandlCalculationWithCashCostsAndFills.costs_pandl_in_instrument_currency` | cost of the trades of the rounded position. AFTS3 charges rounded trades where pysystemtrade, without rounding (`p1-ewmac`), charges unrounded ones (PST-011). Check `pnl_costs.from_pst_buffered_pst_deflator` |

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

## Production processes

The scripts the runbooks (`docs/runbooks/pst-bootstrap.md`, `pst-daily-cycle.md`) run in the pysystemtrade checkout, and the classes the hook replaces or feeds. The AFTS3 column names the runbook step or the bridge object; the bridge package `afts3_bridge/` is in the owner's fork, not in AFTS3.

| AFTS3 | pysystemtrade | Notes |
|---|---|---|
| bootstrap, contract prices from IB | `sysinit/futures/seed_price_data_from_IB.py` | asks `Instrument code? <return to abort>`; one year of daily and one month of hourly bars per contract |
| bootstrap, roll calendars | `sysinit/futures/rollcalendars_from_db_prices_to_csv.py` | called as `build_and_write_roll_calendar(code, output_datapath=...)`: the script's own `__main__` writes to `/home/rob/` |
| bootstrap, multiple prices | `sysinit/futures/multipleprices_from_db_prices_and_csv_calendars_to_db.py` | called as `process_multiple_prices_single_instrument(code, csv_roll_data_path=...)` |
| bootstrap, adjusted prices | `sysinit/futures/adjustedprices_from_db_multiple_to_db.py` | called with `ADD_TO_CSV=False`: the `__main__` also writes a tracked CSV folder |
| bootstrap, spread costs | `sysinit/futures/repocsv_spread_costs.py` | CSV to MongoDB, one prompt (`Check when adding new instruments?`) |
| bootstrap and daily, sampled contracts | `sysproduction/update_sampled_contracts.py` | takes its instruments from the multiple prices, so it runs after them |
| daily step 3, prices through `afts3_bridge.run_guarded` | `sysproduction/update_historical_prices.py` | started as `python -m afts3_bridge.run_guarded update_historical_prices` (the stamp zone, then the paper-account guard); only contracts marked as sampling; stamps IB's hourly bars in the process's local zone |
| daily step 4, multiple and adjusted prices | `sysproduction/update_multiple_adjusted_prices.py` | logs a failure as `critical` and exits normally |
| bootstrap step 8, FX | `sysproduction/update_fx_prices.py` | every pair in `sysbrokers/IB/config/ib_config_spot_FX.csv` |
| daily step 5, total capital | `sysproduction/update_total_capital.py` | the first run creates the capital record (critical log, expected) |
| daily step 6, strategy capital | `sysproduction/update_strategy_capital.py` | `strategy_capital_allocation` of the private config |
| daily step 7, `update_system_backtests` | `sysproduction/update_system_backtests.py` | menu `Which strategy?`; calls `run_backtest` of the object configured under `run_systems` |
| `afts3_bridge.run_system_afts3.runSystemAFTS3` | `sysproduction.strategy_code.run_system_classic.runSystemClassic` | the hook takes its place in private control config: same `run_backtest` entry point and the same capital and base-currency inputs; AFTS3 supplies the bands (`afts3 pst positions`) and the hook writes `bufferedOptimalPositions` as `updated_buffered_positions` does; no backtest is stored (spec §13 C3) |
| `afts3_bridge.run_guarded.main` | `sysproduction.update_historical_prices.update_historical_prices`, `sysproduction.update_strategy_orders.update_strategy_orders`, `sysproduction.run_strategy_order_generator.run_strategy_order_generator`, `sysdata.config.production_config.get_production_config` | `python -m afts3_bridge.run_guarded <process>` (`GUARDED_PROCESSES`: the price update, which writes the price stamps, and the scheduled and runbook processes that create or send orders; `run_stack_handler` starts the bridge's `afts3_bridge.guarded_stack_handler.run_stack_handler`, row below; pysystemtrade's interactive tools are not guarded). Its checks, in order: the stamp zone (`price_stamp_timezone` from `get_production_config`, the config alone, no connection), the paper-account guard on its own `dataBlob`, and, for `update_strategy_orders` and `run_strategy_order_generator` only, the band age (`afts3_bridge.band_age.stale_band_problem`, row below) and then the positions (`afts3_bridge.position_integrity.position_integrity_problem`, row below), each on its own `dataBlob` closed before the next step; on a pass the process function, resolved with `syscore.objects.resolve_function`, runs in the same Python process and reads its private config from where the checks read it; a refusal, `--help`, a usage error, an unknown process or a path that resolves to no function exits 1 and starts nothing; the checks run once, at the start, and the bridge's stack handler repeats the guard itself (spec §6.7) |
| daily step 9, `update_strategy_orders` through `afts3_bridge.run_guarded` | `sysproduction/update_strategy_orders.py` | started as `python -m afts3_bridge.run_guarded update_strategy_orders` (the stamp zone, the paper-account guard, the band age: refused while an AFTS3 band is older than its session's cutoff, then the positions: refused while a recorded position file is damaged or the strategy and contract positions disagree); menu `Which strategy?`; instrument orders on the stack, nothing sent to IB |
| `afts3_bridge.band_age.stale_band_problem` | `sysproduction.data.control_process.get_list_of_strategies_for_process`, `sysproduction.data.control_process.get_strategy_class_object_config`, `syscore.objects.resolve_function`, `sysproduction.data.optimal_positions.dataOptimalPositions`, `sysobjects.production.optimal_positions.bufferedOptimalPositions` | the band-age check `run_guarded` runs after the guard for `update_strategy_orders` and `run_strategy_order_generator`: for each strategy whose `run_systems` `object` resolves, as `run_systems` resolves it, to `runSystemAFTS3` or a subclass, the band of every instrument of its AFTS3 config and of every other instrument it holds a band for must be a `bufferedOptimalPositions` dated at or after the cutoff of the hook's expected session and not after the time now, both read in the stamp zone; an object that does not resolve to a class, an order-generator strategy without a `run_systems` entry and anything it cannot read refuse; it checks the launch, not the trade (spec §6.7) |
| `afts3_bridge.position_integrity.position_integrity_problem` | `sysproduction.data.positions.diagPositions`, `sysdata.parquet.parquet_access.ParquetAccess`, `sysdata.parquet.parquet_historic_strategy_positions.parquetStrategyPositionData`, `sysdata.parquet.parquet_historic_contract_positions.parquetContractPositionData` | the position check `run_guarded` runs after the band age for `update_strategy_orders` and `run_strategy_order_generator`: every strategy and contract position file is read with `ParquetAccess`, not with the two position classes, which read a damaged file as a position of 0 (PST-019); each must have a name those classes read back, only the column `position`, and a last row that is a whole number of contracts, dated after the others and not after the time now in the stamp zone; then `get_list_of_breaks_between_contract_and_strategy_positions` must find no instrument whose two sums differ; anything it cannot read refuses, and no file at all passes (first cycle); a fill missing from both records passes (PST-020) and shows only against the Gateway; it checks the launch, not the trade (spec §6.7) |
| strategy order generator | `sysexecution.strategies.classic_buffered_positions.orderGeneratorForBufferedPositions` | unchanged: trades the actual position into the band the hook wrote |
| daily step 10, stack handler through `afts3_bridge.run_guarded` | `sysproduction/run_stack_handler.py` | started as `python -m afts3_bridge.run_guarded run_stack_handler`, which runs the stamp zone and the guard, then the bridge's `afts3_bridge.guarded_stack_handler.run_stack_handler` (row below); sends orders to IB; runs `00:01` to `19:45` local time by default (`syscontrol/control_config.yaml`) |
| `afts3_bridge.guarded_stack_handler.run_stack_handler` | `sysproduction.run_stack_handler.run_stack_handler`, `sysproduction.run_stack_handler.get_list_of_timer_functions_for_stack_handler`, `syscontrol.run_process.processToRun` | derived from `sysproduction/run_stack_handler.py` (notice): upstream's process and timer list, in upstream's order, after one more method, `afts3_paper_guard`, first; the guard runs on the stack handler's own `dataBlob` on the first pass, every N minutes while not paused (`frequency` 0 to 60 and `max_executions: -1` under `process_configuration_methods: run_stack_handler: afts3_paper_guard`) and right before each method that runs on completion only (`safe_stack_removal`); it starts only under process-control GO; a refusal refuses every later method, the clean-up included, sets STOP, logs a critical and makes the process raise `GuardedStackHandlerError` (spec §6.7) |
| stack handler class | `sysexecution.stack_handler.stack_handler.stackHandler` | the timer methods run by `run_stack_handler` |
