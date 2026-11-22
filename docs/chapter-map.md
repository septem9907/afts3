# Chapter map

This file relates the refactored `afts3` package back to Robert Carver's original
"Advanced Futures Trading Strategies" example scripts in `legacy/afts_original/`.

For every original script that has been ported there is a `## <file>.py` section holding a
table with the header `| original | new | change | notes |`:

- `original`: a top-level function, class or constant in the original script.
- `new`: dotted path of the new location (e.g. `afts3.risk.vol.ewma_vol`), or `—` for `dropped`.
- `change`: one of `same`, `renamed`, `merged`, `generalised`, `split`, `replaced`, `replaced-by-config`, `dropped`.
  `dropped` requires an explanation in `notes`.
- `notes`: anything worth knowing, e.g. a bug-log ID.

A final `## Not yet ported` section lists scripts without a section yet. Every `*.py` file in
`legacy/afts_original/` appears exactly once (either as a section or in that list). The
`tests/traceability` tests enforce this, check that each section covers all top-level symbols
of its script, and that every `new` path imports.

## chapter1.py

| original | new | change | notes |
|---|---|---|---|
| `DEFAULT_DATE_FORMAT` | — | dropped | Dates are stored as real timestamps in parquet; there is no CSV date-format string to parse (BUG-010 normalises stamps at conversion). |
| `pd_readcsv` | `afts3.data.parquet.ParquetRepository.daily_prices` | replaced | CSV reading replaced by the repository; `hourly_prices`, `carry` and `fx_rate` cover the other CSVs. MIG-001, BUG-010. |
| `calculate_perc_returns` | `afts3.analytics.returns.perc_returns` | renamed | FX aligned with `align_to_index` instead of `reindex(method="ffill")` (BUG-010). |
| `Frequency` | `afts3.analytics.stats.Frequency` | same | Real `Enum` with members NATURAL, WEEK, MONTH, YEAR. |
| `NATURAL` | `afts3.analytics.stats.Frequency.NATURAL` | replaced | Module constant became an enum member. |
| `YEAR` | `afts3.analytics.stats.Frequency.YEAR` | replaced | Module constant became an enum member. |
| `MONTH` | `afts3.analytics.stats.Frequency.MONTH` | replaced | Module constant became an enum member. |
| `WEEK` | `afts3.analytics.stats.Frequency.WEEK` | replaced | Module constant became an enum member. |
| `calculate_stats` | `afts3.analytics.stats.calculate_stats` | same | BUG-001 fixed (lower quant ratio), MIG-001 resample aliases. |
| `BUSINESS_DAYS_IN_YEAR` | `afts3.constants.BUSINESS_DAYS_IN_YEAR` | same | 256. |
| `WEEKS_PER_YEAR` | `afts3.constants.WEEKS_PER_YEAR` | same | 52.25. |
| `MONTHS_PER_YEAR` | `afts3.constants.MONTHS_PER_YEAR` | same | 12. |
| `SECONDS_PER_YEAR` | `afts3.constants.SECONDS_PER_YEAR` | same | 365.25 days in seconds. |
| `PERIODS_PER_YEAR` | `afts3.analytics.stats.periods_per_year` | replaced | The lookup dict is private to `analytics.stats`; use `periods_per_year`. |
| `periods_per_year` | `afts3.analytics.stats.periods_per_year` | same |  |
| `years_in_data` | `afts3.analytics.stats.years_in_data` | same | MIG-001: `.iloc` for first/last index. |
| `sum_at_frequency` | `afts3.analytics.stats.sum_at_frequency` | same | MIG-001: resample alias `Y` becomes `YE`, `1M` becomes `ME`. |
| `ann_mean_given_frequency` | `afts3.analytics.stats.ann_mean` | renamed |  |
| `ann_std_given_frequency` | `afts3.analytics.stats.ann_std` | renamed |  |
| `calculate_drawdown` | `afts3.analytics.stats.calculate_drawdown` | same |  |
| `QUANT_PERCENTILE_EXTREME` | `afts3.analytics.stats.QUANT_PERCENTILE_EXTREME` | same | 0.01. |
| `QUANT_PERCENTILE_STD` | `afts3.analytics.stats.QUANT_PERCENTILE_STD` | same | 0.3. |
| `NORMAL_DISTR_RATIO` | `afts3.analytics.stats.NORMAL_DISTR_RATIO` | same |  |
| `calculate_quant_ratio_lower` | `afts3.analytics.stats.quant_ratio_lower` | renamed | Now actually used by `calculate_stats` (BUG-001). |
| `calculate_quant_ratio_upper` | `afts3.analytics.stats.quant_ratio_upper` | renamed |  |
| `demeaned_remove_zeros` | `afts3.analytics.stats._demeaned_remove_zeros` | renamed | Private helper that works on a copy (BUG-002). |

## chapter2.py

Recipe 2's `monthly` stats are computed at monthly frequency on purpose: the original passes `MONTH` to `print`, not to `calculate_stats`, so its second printed stats line is really daily.

| original | new | change | notes |
|---|---|---|---|
| `calculate_standard_deviation_for_risk_targeting` | `afts3.risk.volatility.fixed_vol` | renamed | Annualised std of the last 30 percentage returns. |
| `calculate_position_series_given_fixed_risk` | `afts3.risk.sizing.position_fixed_risk` | renamed |  |
| `calculate_minimum_capital` | `afts3.risk.sizing.minimum_capital` | merged | Merged with chapter4.minimum_capital_for_sub_strategy (idm and weight default to 1). |

## chapter3.py

| original | new | change | notes |
|---|---|---|---|
| `calculate_variable_standard_deviation_for_risk_targeting` | `afts3.risk.volatility.blended_vol` | renamed | Span 32 EWMA blended 0.3 long-run / 0.7 EWMA; returns a `VolEstimate`. |
| `calculate_percentage_returns` | `afts3.risk.volatility.percentage_returns` | renamed |  |
| `calculate_daily_returns` | `afts3.risk.volatility.daily_returns` | renamed |  |
| `standardDeviation` | `afts3.risk.volatility.VolEstimate` | replaced | `pd.Series` subclass replaced by a frozen dataclass (spec section 5, MIG-001). |
| `calculate_position_series_given_variable_risk` | `afts3.risk.sizing.position_variable_risk` | renamed |  |
| `calculate_turnover` | `afts3.risk.turnover.annual_turnover` | renamed | BUG-009 (undefined `instrument_risk_ann_perc` in `__main__`) fixed in the recipe 3 runner. |

## chapter4.py

| original | new | change | notes |
|---|---|---|---|
| `INSTRUMENT_LIST` | `afts3.config.models.StrategyConfig` | replaced-by-config | Instruments are the `instruments` mapping of the strategy YAML (examples/configs/ch04_portfolio_buy_and_hold.yaml). |
| `get_data_dict` | `afts3.data.parquet.ParquetRepository.daily_prices` | replaced | One call per instrument instead of a dict of dataframes. |
| `fx_dict` | `afts3.instruments.Instrument` | replaced-by-config | Currency is a catalogue attribute of each instrument, not a script dict. |
| `create_fx_series_given_adjusted_prices_dict` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `create_fx_series_given_adjusted_prices` | `afts3.timeseries.align_to_index` | replaced | `reindex(...).ffill()` replaced by `align_to_index` (BUG-010, MIG-001). |
| `get_fx_prices` | `afts3.data.parquet.ParquetRepository.fx_rate` | replaced | USD returns a 1.0 placeholder. |
| `calculate_variable_standard_deviation_for_risk_targeting_from_dict` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `calculate_position_series_given_variable_risk_for_dict` | `afts3.backtest.engine.run_backtest` | merged | Per-instrument maths is `afts3.risk.sizing.average_position`. |
| `calculate_perc_returns_for_dict` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `aggregate_returns` | `afts3.analytics.returns.aggregate_returns` | merged | Takes a DataFrame of instrument returns (the engine builds it); absorbs `perc_returns_to_df`'s `dropna(how="all")`. |
| `perc_returns_to_df` | `afts3.backtest.engine.BacktestResult` | replaced | Frame is `BacktestResult.instrument_returns`, assembled with `pd.concat(..., sort=True)` (MIG-001). |
| `minimum_capital_for_sub_strategy` | `afts3.risk.sizing.minimum_capital` | merged | Merged with chapter2.calculate_minimum_capital. |

## chapter5.py

| original | new | change | notes |
|---|---|---|---|
| `calculate_position_dict_with_trend_filter_applied` | `afts3.backtest.engine.run_backtest` | merged | `forecast_mode: trend_filter_long_only`. |
| `calculate_position_with_trend_filter_applied` | `afts3.forecasts.rules.trend.trend_filter_position` | generalised | Long-only or long-short selected by a flag (also chapter6). |
| `ewmac` | `afts3.forecasts.rules.trend.ewmac` | same |  |
| `calculate_perc_returns_for_dict_with_costs` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `calculate_perc_returns_with_costs` | `afts3.backtest.pnl.perc_returns_with_costs` | renamed |  |
| `calculate_costs_deflated_for_vol` | `afts3.trading.costs.historic_costs` | renamed |  |
| `calculate_deflated_costs` | `afts3.trading.costs.deflated_cost_per_contract` | renamed | NOTE-001 kept (costs deflated by final vol). |

## chapter6.py

| original | new | change | notes |
|---|---|---|---|
| `calculate_position_dict_with_symmetric_trend_filter_applied` | `afts3.backtest.engine.run_backtest` | merged | `forecast_mode: trend_filter_long_short`. |
| `calculate_position_with_symmetric_trend_filter_applied` | `afts3.forecasts.rules.trend.trend_filter_position` | generalised | `long_short=True`. |
| `long_only_returns` | `afts3.backtest.engine.run_backtest` | merged | Buy-and-hold of the average position with costs: the ch04 config (examples/configs/ch04_portfolio_buy_and_hold.yaml) with `costs_enabled: true`, as notebook 03.3 runs it. |

## chapter7.py

| original | new | change | notes |
|---|---|---|---|
| `calculate_position_dict_with_trend_forecast_applied` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `calculate_position_with_trend_forecast_applied` | `afts3.risk.sizing.position_from_forecast` | renamed |  |
| `calculate_forecast_for_ewmac` | `afts3.forecasts.rules.trend.ewmac_forecast` | renamed | Capping is `afts3.forecasts.scaling.cap`. |
| `calculate_scaled_forecast_for_ewmac` | `afts3.forecasts.rules.trend.ewmac_forecast` | merged | Scalars in `afts3.forecasts.scaling.EWMAC_SCALARS`. |
| `calculate_risk_adjusted_forecast_for_ewmac` | `afts3.forecasts.rules.trend.ewmac_forecast` | merged |  |

## chapter8.py

| original | new | change | notes |
|---|---|---|---|
| `apply_buffering_to_position_dict` | `afts3.backtest.engine.run_backtest` | merged | `position_management: buffering` in the config. |
| `apply_buffering_to_positions` | `afts3.trading.buffering.buffer_position` | renamed | MIG-001: positional `[0]` and `[idx]` replaced by `.iloc` and numpy arrays. |
| `apply_buffer` | `afts3.trading.buffering.buffer_position` | merged |  |
| `apply_buffer_single_period` | `afts3.trading.buffering._clamp_to_band` | renamed |  |

## chapter9.py

| original | new | change | notes |
|---|---|---|---|
| `calculate_position_dict_with_multiple_trend_forecast_applied` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `calculate_position_with_multiple_trend_forecast_applied` | `afts3.risk.sizing.position_from_forecast` | merged |  |
| `calculate_combined_ewmac_forecast` | `afts3.forecasts.combine.combine_forecasts` | generalised | Equal weights and the trend FDM table by default; any rule mix. |

## chapter10.py

| original | new | change | notes |
|---|---|---|---|
| `INSTRUMENT_LIST` | `afts3.config.models.StrategyConfig` | replaced-by-config | examples/configs/ch10_carry.yaml. |
| `get_data_dict_with_carry` | `afts3.data.parquet.ParquetRepository.carry` | replaced | Carry is a separate repository call; the engine unions carry and price dates (NOTE-002). |
| `calculate_position_dict_with_multiple_carry_forecast_applied` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `calculate_position_with_multiple_carry_forecast_applied` | `afts3.risk.sizing.position_from_forecast` | merged |  |
| `calculate_combined_carry_forecast` | `afts3.forecasts.combine.combine_forecasts` | merged | Carry FDM table (`get_fdm(n, "carry")`). |
| `calculate_forecast_for_carry` | `afts3.forecasts.rules.carry.carry_forecast` | renamed |  |
| `calculate_smoothed_carry` | `afts3.forecasts.rules.carry.smoothed_carry` | renamed | Takes a `VolEstimate` instead of a `standardDeviation`; BUG-004 fixed: `ewm(span=span)`. |
| `calculate_vol_adjusted_carry` | `afts3.forecasts.rules.carry.vol_adjusted_carry` | renamed |  |
| `calculate_annualised_carry` | `afts3.forecasts.rules.carry.annualised_carry` | renamed |  |
| `_total_year_frac_from_contract_series` | `afts3.forecasts.rules.carry.contract_year_fraction` | renamed |  |
| `_year_from_contract_series` | `afts3.forecasts.rules.carry.contract_year_fraction` | merged |  |
| `_month_as_year_frac_from_contract_series` | `afts3.forecasts.rules.carry.contract_year_fraction` | merged |  |
| `_month_from_contract_series` | `afts3.forecasts.rules.carry.contract_year_fraction` | merged |  |

## chapter11.py

| original | new | change | notes |
|---|---|---|---|
| `calculate_position_dict_with_forecast_applied` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `calculate_position_with_forecast_applied` | `afts3.risk.sizing.position_from_forecast` | renamed |  |
| `calculate_combined_forecast` | `afts3.forecasts.combine.combine_forecasts` | generalised | Optional explicit weights, renormalised over the rules present. |
| `FDM_LIST` | `afts3.forecasts.scaling.FDM_TABLES` | renamed | The combined table, beside the trend and carry tables. |
| `fdm_x` | `afts3.forecasts.scaling.get_fdm` | merged | Interpolation knots read from `FDM_TABLES`. |
| `fdm_y` | `afts3.forecasts.scaling.get_fdm` | merged |  |
| `f_interp` | `afts3.forecasts.scaling.get_fdm` | replaced | scipy `interp1d` replaced by `numpy.interp` (fill 2.0 outside the range). |
| `get_fdm` | `afts3.forecasts.scaling.get_fdm` | generalised | Takes a table name (trend, carry, combined). |
| `calculate_forecast` | `afts3.forecasts.registry.get_rule` | replaced | Rule dict dispatch replaced by a registry; rules are `rule_spec` entries (`afts3.config.models.RuleSpec`). |

## Not yet ported` section lists scripts without a section yet. Every `*.py` file in
`legacy/afts_original/` appears exactly once (either as a section or in that list). The
`tests/traceability` tests enforce this, check that each section covers all top-level symbols
of its script, and that every `new` path imports.

## chapter1.py

| original | new | change | notes |
|---|---|---|---|
| `DEFAULT_DATE_FORMAT` | — | dropped | Dates are stored as real timestamps in parquet; there is no CSV date-format string to parse (BUG-010 normalises stamps at conversion). |
| `pd_readcsv` | `afts3.data.parquet.ParquetRepository.daily_prices` | replaced | CSV reading replaced by the repository; `hourly_prices`, `carry` and `fx_rate` cover the other CSVs. MIG-001, BUG-010. |
| `calculate_perc_returns` | `afts3.analytics.returns.perc_returns` | renamed | FX aligned with `align_to_index` instead of `reindex(method="ffill")` (BUG-010). |
| `Frequency` | `afts3.analytics.stats.Frequency` | same | Real `Enum` with members NATURAL, WEEK, MONTH, YEAR. |
| `NATURAL` | `afts3.analytics.stats.Frequency.NATURAL` | replaced | Module constant became an enum member. |
| `YEAR` | `afts3.analytics.stats.Frequency.YEAR` | replaced | Module constant became an enum member. |
| `MONTH` | `afts3.analytics.stats.Frequency.MONTH` | replaced | Module constant became an enum member. |
| `WEEK` | `afts3.analytics.stats.Frequency.WEEK` | replaced | Module constant became an enum member. |
| `calculate_stats` | `afts3.analytics.stats.calculate_stats` | same | BUG-001 fixed (lower quant ratio), MIG-001 resample aliases. |
| `BUSINESS_DAYS_IN_YEAR` | `afts3.constants.BUSINESS_DAYS_IN_YEAR` | same | 256. |
| `WEEKS_PER_YEAR` | `afts3.constants.WEEKS_PER_YEAR` | same | 52.25. |
| `MONTHS_PER_YEAR` | `afts3.constants.MONTHS_PER_YEAR` | same | 12. |
| `SECONDS_PER_YEAR` | `afts3.constants.SECONDS_PER_YEAR` | same | 365.25 days in seconds. |
| `PERIODS_PER_YEAR` | `afts3.analytics.stats.periods_per_year` | replaced | The lookup dict is private to `analytics.stats`; use `periods_per_year`. |
| `periods_per_year` | `afts3.analytics.stats.periods_per_year` | same |  |
| `years_in_data` | `afts3.analytics.stats.years_in_data` | same | MIG-001: `.iloc` for first/last index. |
| `sum_at_frequency` | `afts3.analytics.stats.sum_at_frequency` | same | MIG-001: resample alias `Y` becomes `YE`, `1M` becomes `ME`. |
| `ann_mean_given_frequency` | `afts3.analytics.stats.ann_mean` | renamed |  |
| `ann_std_given_frequency` | `afts3.analytics.stats.ann_std` | renamed |  |
| `calculate_drawdown` | `afts3.analytics.stats.calculate_drawdown` | same |  |
| `QUANT_PERCENTILE_EXTREME` | `afts3.analytics.stats.QUANT_PERCENTILE_EXTREME` | same | 0.01. |
| `QUANT_PERCENTILE_STD` | `afts3.analytics.stats.QUANT_PERCENTILE_STD` | same | 0.3. |
| `NORMAL_DISTR_RATIO` | `afts3.analytics.stats.NORMAL_DISTR_RATIO` | same |  |
| `calculate_quant_ratio_lower` | `afts3.analytics.stats.quant_ratio_lower` | renamed | Now actually used by `calculate_stats` (BUG-001). |
| `calculate_quant_ratio_upper` | `afts3.analytics.stats.quant_ratio_upper` | renamed |  |
| `demeaned_remove_zeros` | `afts3.analytics.stats._demeaned_remove_zeros` | renamed | Private helper that works on a copy (BUG-002). |

## chapter2.py

Recipe 2's `monthly` stats are computed at monthly frequency on purpose: the original passes `MONTH` to `print`, not to `calculate_stats`, so its second printed stats line is really daily.

| original | new | change | notes |
|---|---|---|---|
| `calculate_standard_deviation_for_risk_targeting` | `afts3.risk.volatility.fixed_vol` | renamed | Annualised std of the last 30 percentage returns. |
| `calculate_position_series_given_fixed_risk` | `afts3.risk.sizing.position_fixed_risk` | renamed |  |
| `calculate_minimum_capital` | `afts3.risk.sizing.minimum_capital` | merged | Merged with chapter4.minimum_capital_for_sub_strategy (idm and weight default to 1). |

## chapter3.py

| original | new | change | notes |
|---|---|---|---|
| `calculate_variable_standard_deviation_for_risk_targeting` | `afts3.risk.volatility.blended_vol` | renamed | Span 32 EWMA blended 0.3 long-run / 0.7 EWMA; returns a `VolEstimate`. |
| `calculate_percentage_returns` | `afts3.risk.volatility.percentage_returns` | renamed |  |
| `calculate_daily_returns` | `afts3.risk.volatility.daily_returns` | renamed |  |
| `standardDeviation` | `afts3.risk.volatility.VolEstimate` | replaced | `pd.Series` subclass replaced by a frozen dataclass (spec section 5, MIG-001). |
| `calculate_position_series_given_variable_risk` | `afts3.risk.sizing.position_variable_risk` | renamed |  |
| `calculate_turnover` | `afts3.risk.turnover.annual_turnover` | renamed | BUG-009 (undefined `instrument_risk_ann_perc` in `__main__`) fixed in the recipe 3 runner. |

## chapter4.py

| original | new | change | notes |
|---|---|---|---|
| `INSTRUMENT_LIST` | `afts3.config.models.StrategyConfig` | replaced-by-config | Instruments are the `instruments` mapping of the strategy YAML (examples/configs/ch04_portfolio_buy_and_hold.yaml). |
| `get_data_dict` | `afts3.data.parquet.ParquetRepository.daily_prices` | replaced | One call per instrument instead of a dict of dataframes. |
| `fx_dict` | `afts3.instruments.Instrument` | replaced-by-config | Currency is a catalogue attribute of each instrument, not a script dict. |
| `create_fx_series_given_adjusted_prices_dict` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `create_fx_series_given_adjusted_prices` | `afts3.timeseries.align_to_index` | replaced | `reindex(...).ffill()` replaced by `align_to_index` (BUG-010, MIG-001). |
| `get_fx_prices` | `afts3.data.parquet.ParquetRepository.fx_rate` | replaced | USD returns a 1.0 placeholder. |
| `calculate_variable_standard_deviation_for_risk_targeting_from_dict` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `calculate_position_series_given_variable_risk_for_dict` | `afts3.backtest.engine.run_backtest` | merged | Per-instrument maths is `afts3.risk.sizing.average_position`. |
| `calculate_perc_returns_for_dict` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `aggregate_returns` | `afts3.analytics.returns.aggregate_returns` | merged | Takes a DataFrame of instrument returns (the engine builds it); absorbs `perc_returns_to_df`'s `dropna(how="all")`. |
| `perc_returns_to_df` | `afts3.backtest.engine.BacktestResult` | replaced | Frame is `BacktestResult.instrument_returns`, assembled with `pd.concat(..., sort=True)` (MIG-001). |
| `minimum_capital_for_sub_strategy` | `afts3.risk.sizing.minimum_capital` | merged | Merged with chapter2.calculate_minimum_capital. |

## chapter5.py

| original | new | change | notes |
|---|---|---|---|
| `calculate_position_dict_with_trend_filter_applied` | `afts3.backtest.engine.run_backtest` | merged | `forecast_mode: trend_filter_long_only`. |
| `calculate_position_with_trend_filter_applied` | `afts3.forecasts.rules.trend.trend_filter_position` | generalised | Long-only or long-short selected by a flag (also chapter6). |
| `ewmac` | `afts3.forecasts.rules.trend.ewmac` | same |  |
| `calculate_perc_returns_for_dict_with_costs` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `calculate_perc_returns_with_costs` | `afts3.backtest.pnl.perc_returns_with_costs` | renamed |  |
| `calculate_costs_deflated_for_vol` | `afts3.trading.costs.historic_costs` | renamed |  |
| `calculate_deflated_costs` | `afts3.trading.costs.deflated_cost_per_contract` | renamed | NOTE-001 kept (costs deflated by final vol). |

## chapter6.py

| original | new | change | notes |
|---|---|---|---|
| `calculate_position_dict_with_symmetric_trend_filter_applied` | `afts3.backtest.engine.run_backtest` | merged | `forecast_mode: trend_filter_long_short`. |
| `calculate_position_with_symmetric_trend_filter_applied` | `afts3.forecasts.rules.trend.trend_filter_position` | generalised | `long_short=True`. |
| `long_only_returns` | `afts3.backtest.engine.run_backtest` | merged | Buy-and-hold of the average position with costs: the ch04 config (examples/configs/ch04_portfolio_buy_and_hold.yaml) with `costs_enabled: true`, as notebook 03.3 runs it. |

## chapter7.py

| original | new | change | notes |
|---|---|---|---|
| `calculate_position_dict_with_trend_forecast_applied` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `calculate_position_with_trend_forecast_applied` | `afts3.risk.sizing.position_from_forecast` | renamed |  |
| `calculate_forecast_for_ewmac` | `afts3.forecasts.rules.trend.ewmac_forecast` | renamed | Capping is `afts3.forecasts.scaling.cap`. |
| `calculate_scaled_forecast_for_ewmac` | `afts3.forecasts.rules.trend.ewmac_forecast` | merged | Scalars in `afts3.forecasts.scaling.EWMAC_SCALARS`. |
| `calculate_risk_adjusted_forecast_for_ewmac` | `afts3.forecasts.rules.trend.ewmac_forecast` | merged |  |

## chapter8.py

| original | new | change | notes |
|---|---|---|---|
| `apply_buffering_to_position_dict` | `afts3.backtest.engine.run_backtest` | merged | `position_management: buffering` in the config. |
| `apply_buffering_to_positions` | `afts3.trading.buffering.buffer_position` | renamed | MIG-001: positional `[0]` and `[idx]` replaced by `.iloc` and numpy arrays. |
| `apply_buffer` | `afts3.trading.buffering.buffer_position` | merged |  |
| `apply_buffer_single_period` | `afts3.trading.buffering._clamp_to_band` | renamed |  |

## chapter9.py

| original | new | change | notes |
|---|---|---|---|
| `calculate_position_dict_with_multiple_trend_forecast_applied` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `calculate_position_with_multiple_trend_forecast_applied` | `afts3.risk.sizing.position_from_forecast` | merged |  |
| `calculate_combined_ewmac_forecast` | `afts3.forecasts.combine.combine_forecasts` | generalised | Equal weights and the trend FDM table by default; any rule mix. |

## chapter10.py

| original | new | change | notes |
|---|---|---|---|
| `INSTRUMENT_LIST` | `afts3.config.models.StrategyConfig` | replaced-by-config | examples/configs/ch10_carry.yaml. |
| `get_data_dict_with_carry` | `afts3.data.parquet.ParquetRepository.carry` | replaced | Carry is a separate repository call; the engine unions carry and price dates (NOTE-002). |
| `calculate_position_dict_with_multiple_carry_forecast_applied` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `calculate_position_with_multiple_carry_forecast_applied` | `afts3.risk.sizing.position_from_forecast` | merged |  |
| `calculate_combined_carry_forecast` | `afts3.forecasts.combine.combine_forecasts` | merged | Carry FDM table (`get_fdm(n, "carry")`). |
| `calculate_forecast_for_carry` | `afts3.forecasts.rules.carry.carry_forecast` | renamed |  |
| `calculate_smoothed_carry` | `afts3.forecasts.rules.carry.smoothed_carry` | renamed | Takes a `VolEstimate` instead of a `standardDeviation`; BUG-004 fixed: `ewm(span=span)`. |
| `calculate_vol_adjusted_carry` | `afts3.forecasts.rules.carry.vol_adjusted_carry` | renamed |  |
| `calculate_annualised_carry` | `afts3.forecasts.rules.carry.annualised_carry` | renamed |  |
| `_total_year_frac_from_contract_series` | `afts3.forecasts.rules.carry.contract_year_fraction` | renamed |  |
| `_year_from_contract_series` | `afts3.forecasts.rules.carry.contract_year_fraction` | merged |  |
| `_month_as_year_frac_from_contract_series` | `afts3.forecasts.rules.carry.contract_year_fraction` | merged |  |
| `_month_from_contract_series` | `afts3.forecasts.rules.carry.contract_year_fraction` | merged |  |

## chapter11.py

| original | new | change | notes |
|---|---|---|---|
| `calculate_position_dict_with_forecast_applied` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `calculate_position_with_forecast_applied` | `afts3.risk.sizing.position_from_forecast` | renamed |  |
| `calculate_combined_forecast` | `afts3.forecasts.combine.combine_forecasts` | generalised | Optional explicit weights, renormalised over the rules present. |
| `FDM_LIST` | `afts3.forecasts.scaling.FDM_TABLES` | renamed | The combined table, beside the trend and carry tables. |
| `fdm_x` | `afts3.forecasts.scaling.get_fdm` | merged | Interpolation knots read from `FDM_TABLES`. |
| `fdm_y` | `afts3.forecasts.scaling.get_fdm` | merged |  |
| `f_interp` | `afts3.forecasts.scaling.get_fdm` | replaced | scipy `interp1d` replaced by `numpy.interp` (fill 2.0 outside the range). |
| `get_fdm` | `afts3.forecasts.scaling.get_fdm` | generalised | Takes a table name (trend, carry, combined). |
| `calculate_forecast` | `afts3.forecasts.registry.get_rule` | replaced | Rule dict dispatch replaced by a registry; rules are `rule_spec` entries (`afts3.config.models.RuleSpec`). |

## Reverse index (new module to chapters)

Which original files each new module serves, for going from the new code back to the book. Not a per-file section; `tests/traceability/test_chapter_map.py` checks it against the per-file sections.

| new module | original files |
|---|---|
| `afts3.analytics.returns` | chapter1, chapter4 |
| `afts3.analytics.stats` | chapter1 |
| `afts3.backtest.engine` | chapter4, chapter5, chapter6, chapter7, chapter8, chapter9, chapter10, chapter11 |
| `afts3.backtest.pnl` | chapter5 |
| `afts3.config.models` | chapter4, chapter10 |
| `afts3.constants` | chapter1 |
| `afts3.data.parquet` | chapter1, chapter4, chapter10 |
| `afts3.forecasts.combine` | chapter9, chapter10, chapter11 |
| `afts3.forecasts.registry` | chapter11 |
| `afts3.forecasts.rules.carry` | chapter10 |
| `afts3.forecasts.rules.trend` | chapter5, chapter6, chapter7 |
| `afts3.forecasts.scaling` | chapter11 |
| `afts3.instruments` | chapter4 |
| `afts3.risk.sizing` | chapter2, chapter3, chapter4, chapter7, chapter9, chapter10, chapter11 |
| `afts3.risk.turnover` | chapter3 |
| `afts3.risk.volatility` | chapter2, chapter3 |
| `afts3.timeseries` | chapter4 |
| `afts3.trading.buffering` | chapter8 |
| `afts3.trading.costs` | chapter5 |

## Not yet ported

- chapter12.py
- chapter13.py
- chapter14.py
- chapter15.py
- chapter16.py
- chapter17.py
- chapter18.py
- chapter19.py
- chapter20.py
- chapter21.py
- chapter22.py
- chapter23.py
- chapter24.py
- chapter25.py
- chapter25_with_costs_and_buffering.py
- chapter25objects_and_functions.py
- chapter26.py
- chapter27.py
- chapter28.py
- chapter29.py
- chapter30.py
- chapter4_handcrafting.py
- chapter4_static_instrument_selection.py
- correlation_estimate.py
- tactic4.py
