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

## chapter12.py

| original | new | change | notes |
|---|---|---|---|
| `calculate_position_dict_with_multiple_trend_forecast_applied_and_adjustment` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. BUG-003 (stale kwargs in `__main__`). |
| `calculate_position_with_multiple_trend_forecast_applied_and_adjustment` | `afts3.risk.sizing.position_from_forecast` | renamed |  |
| `calculate_combined_ewmac_forecast_and_adjustment` | `afts3.forecasts.combine.combine_forecasts` | generalised | Local FDM table is `FDM_TABLES["trend"]` (`fdm_table: trend`). NOTE-010. |
| `calculate_forecast_for_ewmac_and_adjustment` | `afts3.forecasts.rules.trend.adjusted_trend` | renamed | Registered rule `adjusted_trend`. |
| `double_v` | `afts3.forecasts.rules.trend.double_v` | renamed | NOTE-008. |
| `scale_and_cap` | `afts3.forecasts.rules.trend.scale_and_cap` | same |  |

## chapter13.py

| original | new | change | notes |
|---|---|---|---|
| `calculate_position_dict_with_forecast_and_vol_scalar_applied` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine. |
| `calculate_position_with_forecast_and_vol_scalar_applied` | `afts3.risk.sizing.position_from_forecast` | renamed |  |
| `calculate_combined_forecast_with_vol_scalar_applied` | `afts3.forecasts.combine.combine_forecasts` | generalised | Equal weights and the combined FDM (`fdm: auto`). |
| `calculate_forecast_with_vol_scalar_applied` | `afts3.config.models.RuleSpec` | replaced-by-config | Rule dispatch is the registry; `APPLY_VOL_REGIME_TO_*` globals become the choice of rule (`ewmac_vol_regime`, `carry_vol_regime`, or the plain rules). |
| `calculate_forecast_for_carry_with_optional_vol_scaling` | `afts3.forecasts.rules.regime.carry_vol_regime` | split | Regime off is the plain `carry` rule (scalar 30); regime on scales by 23. BUG-004. |
| `calculate_forecast_for_ewmac_with_optional_vol_scaling` | `afts3.forecasts.rules.regime.ewmac_vol_regime` | split | Regime off is the plain `ewmac` rule. Attenuation applied before the scalar. |
| `apply_vol_regime_to_forecast` | `afts3.forecasts.rules.regime.vol_attenuation` | replaced | The forecast is multiplied by the attenuation inside each rule. BUG-016. |
| `get_attenuation` | `afts3.forecasts.rules.regime.vol_attenuation` | renamed | BUG-016: input is the vol series. |
| `multiplier_function` | `afts3.forecasts.rules.regime.regime_multiplier` | generalised | Vectorised. |
| `calculate_normalised_vol` | `afts3.forecasts.rules.regime.normalised_vol` | renamed |  |
| `quantile_of_points_in_data_series` | `afts3.forecasts.rules.regime.expanding_quantile` | renamed | O(n log n), identical results. |

## chapter14.py

| original | new | change | notes |
|---|---|---|---|
| `calculate_synthetic_spot_dict` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine; the rule `spot_trend` builds the synthetic spot per instrument. |
| `calculate_synthetic_spot` | `afts3.forecasts.rules.prices.synthetic_spot` | renamed |  |
| `pd_series_of_diff_index_in_years` | `afts3.forecasts.rules.prices.synthetic_spot` | merged | Vectorised index diff in years. |
| `get_annual_intervals_from_series` | `afts3.forecasts.rules.prices.synthetic_spot` | merged |  |
| `SECONDS_IN_YEAR` | `afts3.forecasts.rules.prices.SECONDS_IN_YEAR` | same |  |

## chapter15.py

Recipe `15` (a runner, no backtest). The seasonal series live in the notional year 2001 as `Timestamp`s (the original used `datetime.date`).

| original | new | change | notes |
|---|---|---|---|
| `calculate_seasonally_adjusted_carry` | `afts3.forecasts.rules.carry.seasonally_adjusted_carry` | renamed | BUG-007 kept (default `lookahead=True`); new causal option `lookahead=False`. |
| `calculate_average_seasonal` | `afts3.forecasts.rules.carry.average_seasonal` | renamed | BUG-006 open: `ewm(com=5)` kept. |
| `CALENDAR_DAYS_IN_YEAR` | `afts3.forecasts.rules.carry._CALENDAR_DAYS_IN_YEAR` | renamed | Private constant. |
| `calculate_shifted_avg_seasonal` | `afts3.forecasts.rules.carry.shifted_average_seasonal` | renamed | `shift_days = int(365.25 / rolls_per_year)`. |
| `NOTIONAL_YEAR` | `afts3.forecasts.rules.carry.NOTIONAL_YEAR` | same | 2001, not a leap year. |
| `NEXT_NOTIONAL_YEAR` | `afts3.forecasts.rules.carry.shifted_average_seasonal` | merged | The second notional year is a second copy of the seasonal, stacked by `numpy.tile`. |
| `seasonal_matrix` | `afts3.forecasts.rules.carry._seasonal_matrix` | replaced | One vectorised pivot (day of the notional year by year) instead of a concat of per-year slices. |
| `shift_seasonal_series` | `afts3.forecasts.rules.carry.shifted_average_seasonal` | merged | Two stacked years, shifted, second year filled from the first (wrap). |
| `reindex_seasonal_component_to_index` | `afts3.forecasts.rules.carry.seasonal_component_on_index` | renamed | `Timestamp` index, forward-fill (29 February takes 28 February). |
| `unique_years_in_index` | `afts3.forecasts.rules.carry.seasonal_component_on_index` | merged | `sorted(set(index.year))`. |
| `produce_list_from_x_for_year` | `afts3.forecasts.rules.carry._seasonal_matrix` | merged | The per-year slice is a column of the pivot. |
| `set_year_to_notional_year` | `afts3.forecasts.rules.carry._notional_dates` | replaced | Builds `Timestamp`s, not `datetime.date` objects (MIG-001). |
| `change_index_day_to_notional_year` | `afts3.forecasts.rules.carry._notional_dates` | merged | Vectorised over the index. |
| `index_matches_year` | `afts3.forecasts.rules.carry._seasonal_matrix` | merged | Dropping 29 February is a boolean mask. |
| `_index_matches_no_leap_days` | `afts3.forecasts.rules.carry._seasonal_matrix` | merged | The year match is the pivot column; 29 February is masked out. |
| `years_in_index` | `afts3.forecasts.rules.carry.seasonal_component_on_index` | merged | `index.year`. |

## correlation_estimate.py

First used by chapter 25 (recipe `correlation`).

| original | new | change | notes |
|---|---|---|---|
| `DATA_START` | `afts3.portfolio.correlation.DATA_START` | same | `2000-01-01` as a `pd.Timestamp`. |
| `stdevEstimate` | `afts3.portfolio.correlation.covariance_from_correlation` | replaced | The dict subclass becomes a `pd.Series` of volatilities indexed by asset name. |
| `genericMatrixEstimate` | `afts3.portfolio.correlation.covariance_from_correlation` | replaced | Labelled `pd.DataFrame` replaces the numpy-plus-column-list wrapper (`subset`, `as_df`, NaN padding via `.loc`/`reindex`). BUG-013 (`add_assets_with_nan_values` used `list(set(...))`). |
| `covarianceEstimate` | `afts3.portfolio.correlation.covariance_from_correlation` | replaced | Labelled `pd.DataFrame`. |
| `correlationEstimate` | `afts3.portfolio.correlation.correlation_at_date` | replaced | Labelled `pd.DataFrame`; assets without data are NaN rows and columns. `shrink_to_offdiag` is `shrink_correlation`. |
| `create_boring_corr_matrix` | `afts3.portfolio.correlation.shrink_correlation` | replaced | Constant off-diagonal target built inside `shrink_correlation`. |
| `boring_corr_matrix_values` | `afts3.portfolio.correlation.shrink_correlation` | replaced | See `create_boring_corr_matrix`. |
| `covarianceList` | `afts3.portfolio.correlation.CovarianceList` | renamed | Frozen-style dataclass of `matrices` and `fit_dates`; `most_recent_before` falls back to the first matrix. |
| `calculate_covariance_matrices` | `afts3.portfolio.correlation.covariance_matrices` | renamed | Used first by chapter 25 (recipe `correlation`). |
| `get_weekly_df_of_percentage_returns` | `afts3.portfolio.correlation.weekly_percentage_returns` | renamed | Weekly grid `resample("7D").last()` from `DATA_START`. |
| `calculate_weekly_percentage_returns` | `afts3.portfolio.correlation.weekly_percentage_returns` | merged | Per-instrument return folded into the frame builder. |
| `calculate_exponential_correlations` | `afts3.portfolio.correlation.exponential_correlations` | renamed | MIG-001: `ignore_na=True` passed to `.ewm(...)` only (pandas rejects it on `.corr`). |
| `calculate_covariance_matrix_at_date` | `afts3.portfolio.correlation.covariance_matrices` | merged | Per-date loop body. |
| `get_correlation_estimate_at_date` | `afts3.portfolio.correlation.correlation_at_date` | renamed | Uses rows strictly before the date. |
| `get_values_for_date_as_dict` | `afts3.portfolio.correlation.covariance_matrices` | merged | Volatility row before the date is read with `values_before`. |
| `get_row_of_series_before_date` | `afts3.timeseries.values_before` | replaced | Shared helper for a whole date index; NaN when nothing precedes the date. |
| `get_max_index_before_datetime` | `afts3.timeseries.values_before` | replaced | Index count before the date (`index < date`) instead of a hand-written max search. |
| `get_common_index` | `afts3.portfolio.correlation.common_index` | renamed | Union of the instruments' dates from `DATA_START`, used by the dynamic optimisation (NOTE-014). |
| `get_common_weekly_index` | `afts3.portfolio.correlation.weekly_index` | renamed |  |
| `calculate_covariance_given_correlation_and_stdev` | `afts3.portfolio.correlation.covariance_from_correlation` | renamed | BUG-013: no `list(set(...))`; matrix order follows the correlation columns. |
| `sigma_from_corr_and_std` | `afts3.portfolio.correlation.covariance_from_correlation` | merged | `diag(sigma) * corr * diag(sigma)`. |

## chapter4_handcrafting.py

Recipe `4-handcrafting`.

| original | new | change | notes |
|---|---|---|---|
| `PRINT_TRACE` | `afts3.portfolio.handcrafting.handcraft_weights` | replaced | Module flag replaced by the `trace` argument (a list that collects each split). |
| `correlationEstimate` | `afts3.portfolio.handcrafting.cluster_in_two` | replaced | Replaced by a plain labelled `pd.DataFrame` (no wrapper class); `cluster_in_two` and `handcraft_weights` consume it directly. |
| `cluster_correlation_matrix` | `afts3.portfolio.handcrafting.cluster_in_two` | renamed | BUG-014. |
| `get_list_of_clusters_for_correlation_matrix` | `afts3.portfolio.handcrafting.cluster_in_two` | merged | BUG-014: `scipy.spatial.distance.pdist`, narrowed `except`. |
| `get_list_of_clusters_for_correlation_matrix_as_np` | `afts3.portfolio.handcrafting._cluster_ids` | renamed | Linkage `complete`, cutoff `L[N-2][2] - 1e-6`, `fcluster` by distance. |
| `cutoff_distance_to_guarantee_N_clusters` | `afts3.portfolio.handcrafting._cluster_ids` | merged | Inlined with `_CUTOFF_EPSILON`. |
| `arbitrary_split_of_correlation_matrix` | `afts3.portfolio.handcrafting.arbitrary_split` | merged | Alternating split of the column names. |
| `arbitrary_split_for_asset_length` | `afts3.portfolio.handcrafting.arbitrary_split` | renamed | Returns the two name lists directly. |
| `from_cluster_index_to_asset_names` | `afts3.portfolio.handcrafting.cluster_in_two` | merged | Names grouped by cluster id inside `cluster_in_two`. |
| `get_asset_names_for_cluster_index` | `afts3.portfolio.handcrafting.cluster_in_two` | merged |  |
| `portfolioWeights` | `afts3.portfolio.handcrafting.handcraft_weights` | replaced | `pd.Series` indexed by asset name. BUG-013 (`from_list_of_subportfolios` used `list(set(...))`). |
| `flatten_list` | — | dropped | Not needed: weights are concatenated as Series, so no name lists are flattened. |
| `one_over_n_weights_given_asset_names` | `afts3.portfolio.handcrafting.handcraft_weights` | merged | One or two assets get equal weights. |
| `handcraftPortfolio` | `afts3.portfolio.handcrafting.handcraft_weights` | replaced | Recursive function on a correlation `DataFrame` replaces the portfolio object. |
| `create_sub_portfolios_from_portfolio` | `afts3.portfolio.handcrafting.handcraft_weights` | merged | Recursion over the two clusters. |
| `create_sub_portfolios_given_clusters` | `afts3.portfolio.handcrafting.handcraft_weights` | merged | `corr.loc[group, group]` is the sub-portfolio. |
| `aggregate_risk_weights_over_sub_portfolios` | `afts3.portfolio.handcrafting.handcraft_weights` | merged | Each cluster gets half the risk; sub-weights are divided by the number of clusters and concatenated. |

## chapter4_static_instrument_selection.py

Recipe `4-selection`.

| original | new | change | notes |
|---|---|---|---|
| `select_first_static_instrument` | `afts3.portfolio.selection.select_first_instrument` | renamed | Deterministic as written (first minimum wins); the port keeps catalogue order for ties. |
| `minimum_capital_okay_for_instrument` | `afts3.portfolio.selection.minimum_capital_ok` | renamed |  |
| `lowest_risk_adjusted_cost_given_instrument_list` | `afts3.portfolio.selection.select_first_instrument` | merged | Lowest cost with first-index tie rule. |
| `get_min_index` | `afts3.portfolio.selection.select_first_instrument` | replaced | First-index-wins tie rule inside the selection functions. |
| `get_max_index` | `afts3.portfolio.selection.choose_next_instrument` | replaced | Deterministic as written (first maximum wins); the port keeps the first-index-wins rule. |
| `get_func_index` | `afts3.portfolio.selection.choose_next_instrument` | replaced | See `get_max_index`. |
| `risk_adjusted_cost_for_instrument` | `afts3.portfolio.selection.risk_adjusted_cost` | renamed |  |
| `calculate_SR_for_selected_instruments` | `afts3.portfolio.selection.portfolio_sharpe` | renamed | BUG-012. |
| `calculate_portfolio_weights` | `afts3.portfolio.selection.portfolio_weights` | renamed | Handcrafted weights of the selected instruments (1.0 for a single instrument), as a `pd.Series`. |
| `check_minimum_capital_ok` | `afts3.portfolio.selection.portfolio_sharpe` | merged | IDM + per-instrument minimum-capital loop; failure → `MIN_CAPITAL_FAIL_SR`. |
| `calculate_idm` | `afts3.portfolio.correlation.diversification_multiplier` | renamed | Shared with `afts3.portfolio.selection`. |
| `div_multiplier_from_np` | `afts3.portfolio.correlation.diversification_multiplier` | merged |  |
| `calculate_SR_of_portfolio` | `afts3.portfolio.selection.portfolio_sharpe` | merged | BUG-012. |
| `calculate_expected_mean_for_portfolio` | `afts3.portfolio.selection.portfolio_sharpe` | merged |  |
| `calculate_expected_mean_for_instrument_in_portfolio` | `afts3.portfolio.selection.portfolio_sharpe` | merged |  |
| `calculate_expected_std_for_portfolio` | `afts3.portfolio.selection.portfolio_sharpe` | replaced | BUG-012: original returned the variance; now `sqrt(w' corr w)`. |
| `variance_for_numpy` | `afts3.portfolio.selection.portfolio_sharpe` | replaced | BUG-012: its comment admits it returns variance, not standard deviation. |
| `choose_next_instrument` | `afts3.portfolio.selection.choose_next_instrument` | same | BUG-013: ties go to the first candidate. |
| `get_remaining_instruments` | `afts3.portfolio.selection.choose_next_instrument` | merged | BUG-013: deterministic order instead of `list(set(...))`. |

## chapter16.py

Recipe `16` (a runner: two backtests, one per leg, then the allocation). The script has no top-level function, class or constant: its `__main__` is the recipe runner `afts3.chapters._run_chapter16`, with the legs configured in `examples/configs/ch16_trend_leg.yaml` and `ch16_carry_leg.yaml` and the allocation in `afts3.portfolio.allocation` (`allocation_weight`, `allocate_between_strategies`; BUG-004, BUG-005, BUG-020 fixed, NOTE-009 kept), hence the empty table.

| original | new | change | notes |
|---|---|---|---|

## chapter17.py

Recipe `17`. BUG-021 open: the EWMAC of the normalised price is divided by the price-point vol, as in the original.

| original | new | change | notes |
|---|---|---|---|
| `calculate_normalised_price_dict` | `afts3.backtest.engine.run_backtest` | merged | Dict loops live in the engine; the rule `normalised_trend` builds the normalised price per instrument. |
| `calculate_normalised_price` | `afts3.forecasts.rules.prices.normalised_price` | renamed | BUG-021. |

## chapter18.py

Recipe `18` (BUG-010 FX workaround in the golden harness). The asset class of each instrument comes from the catalogue (or the config's `asset_classes`), equal to the original's hard-coded groupings.

| original | new | change | notes |
|---|---|---|---|
| `calculate_asset_class_price_dict` | `afts3.backtest.engine.run_backtest` | merged | The rule `asset_class_trend` builds the class price per instrument from the universe. |
| `calculate_asset_prices_for_instrument` | `afts3.forecasts.rules.prices.asset_class_trend` | merged |  |
| `get_asset_class_for_instrument` | `afts3.forecasts.registry.Universe.peers` | replaced | Asset classes come from the catalogue instead of a hard-coded dict. |
| `get_normalised_price_for_asset_class` | `afts3.forecasts.rules.prices.asset_class_price` | renamed | The class includes the instrument itself. |

## chapter19.py

Recipe `19` (BUG-010 FX workaround in the golden harness). A one-member asset class has a relative price of zero, hence NaN.

| original | new | change | notes |
|---|---|---|---|
| `calculate_relative_price_dict` | `afts3.forecasts.rules.cross_sectional.cross_sectional_momentum` | merged | The rule builds the relative price per instrument from the universe; the engine holds the dict loop. |
| `relative_price_for_instrument` | `afts3.forecasts.rules.prices.relative_price` | renamed | Class price aligned with `align_to_index` instead of `reindex(...).ffill()`. |

## chapter20.py

Recipe `20` (BUG-010 FX workaround and the `asset_class_groupings` module global in the golden harness). The rule dict's `span` is forwarded to the class median (the original's median helpers drop it and default to 90, an identity at the recipe's span 90). BUG-018 stays open: the original scaling is kept. The four `calculate_*` runner functions are replaced by the rule registry and the staged engine; BUG-017 (the runner never forwards `scalar`) is logged here because this file owns the runner.

| original | new | change | notes |
|---|---|---|---|
| `calculate_position_dict_with_forecast_from_function_applied` | `afts3.backtest.engine.run_backtest` | replaced | Dict loops live in the engine. |
| `calculate_position_with_forecast_applied_from_function` | `afts3.backtest.engine.run_backtest` | replaced | Position from the combined forecast: `compute_positions`. |
| `calculate_combined_forecast_from_functions` | `afts3.backtest.engine.run_backtest` | replaced | Equal weights, FDM and cap in `combine_forecasts`. |
| `calculate_forecast_from_function` | `afts3.forecasts.registry.register` | replaced | The registry calls each rule with its parameters; the scalar is a rule parameter (BUG-017). |
| `relative_carry` | `afts3.forecasts.rules.cross_sectional.cross_sectional_carry` | renamed | BUG-004 fixed through `carry_forecast`; BUG-018 open. |
| `median_carry_for_instrument_in_asset_class` | `afts3.forecasts.rules.cross_sectional.median_class_carry` | merged | The asset class comes from the universe, not a global dict. |
| `median_carry_for_asset_class` | `afts3.forecasts.rules.cross_sectional.median_class_carry` | renamed | `span` forwarded. |

## chapter21.py

Recipe `21` (SP500 and US10; no EUROSTX, so no BUG-010 workaround). The runner's scalar multiplication moves into the rule (`scalar=None` takes `BREAKOUT_SCALARS`); breakout is unaffected by BUG-017. No rule-level cap, as in the original.

| original | new | change | notes |
|---|---|---|---|
| `breakout` | `afts3.forecasts.rules.breakout.breakout` | renamed | Registered rule; takes `RuleInputs`; `scalar` is a parameter (BUG-017). |
| `calculate_forecast_for_breakout` | `afts3.forecasts.rules.breakout.breakout_raw` | split | `breakout_raw` is the smoothed channel position; the rule applies the scalar. |

## chapter22.py

Recipe `22` (BUG-010 FX workaround and the `asset_class_groupings` module global in the golden harness; compared with the `22@BUG-017+BUG-019` golden). The rule builds its relative price from the universe like `cross_sectional_momentum`, through `universe_relative_price` (shared with `cross_sectional_momentum`). `scalar=None` takes 7.27 (BUG-017: applied once, inside); BUG-019 fixed (`span=smooth`). No rule-level cap, as in the original.

| original | new | change | notes |
|---|---|---|---|
| `value` | `afts3.forecasts.rules.value.value` | renamed | Registered rule; takes `RuleInputs`; the original recomputes the whole universe's relative prices per call, the port computes the instrument's own (same values). |
| `calculate_forecast_for_value` | `afts3.forecasts.rules.value.value_raw` | split | `value_raw` is the smoothed, unscaled value signal (BUG-019); the rule applies the scalar. |

## chapter23.py

Recipe `23` (BUG-010 FX workaround in the golden harness; compared with the `23@BUG-017` golden). `scalar` is a required rule parameter (BUG-017: applied once, inside). Only the 7.27 default scalar causes BUG-017: the original's `fast_span` default differs between `accel` (32) and `calculate_forecast_for_accel` (64) but plays no role. BUG-022 (two rules with `fast_span=16`) stays open and is kept in the config.

| original | new | change | notes |
|---|---|---|---|
| `accel` | `afts3.forecasts.rules.accel.accel` | renamed | Registered rule; `fast_span` and `scalar` have no defaults (the original's 7.27 default caused BUG-017; its 32 default plays no role). |
| `calculate_forecast_for_accel` | `afts3.forecasts.rules.accel.accel` | merged | The uncapped scaled EWMAC is computed inline from `ewmac`. |

## chapter24.py

Recipe `24` (BUG-010 FX workaround in the golden harness; compared with the `24@BUG-017` golden). `scalar=None` takes `SKEW_SCALARS` (BUG-017: applied once, inside). The current price is `RuleInputs.current_price`.

| original | new | change | notes |
|---|---|---|---|
| `skew` | `afts3.forecasts.rules.skew.skew` | renamed | Registered rule; `scalar` is a parameter (BUG-017). |
| `calculate_forecast_for_skew` | `afts3.forecasts.rules.skew.skew_raw` | split | `skew_raw` is the smoothed negative skew; the rule scales and caps. |

## chapter25.py

Recipe `25` (BUG-010 FX workaround and the `ignore_na` workaround in the golden harness). Config `examples/configs/ch25_dynamic_optimisation.yaml`; the recipe also runs the unrounded positions (`position_management: none`) for comparison (NOTE-017). The `__main__` block is `afts3.chapters._run_chapter25`.

| original | new | change | notes |
|---|---|---|---|
| `dynamically_optimise_positions` | `afts3.trading.optimisation.optimise_position_path` | replaced | Takes labelled series instead of dicts and no `algo_to_use` function: cost multiplier and buffer are arguments. NOTE-013 (data strictly before each date), NOTE-014 (common index). The engine wires it in `afts3.backtest.engine.manage_positions`. |
| `optimisation_for_single_period` | `afts3.trading.optimisation.optimise_positions` | merged | One date's optimisation; the three single-period wrappers are one function. |
| `optimisation_for_single_period_with_valid_assets_only` | `afts3.trading.optimisation.optimise_positions` | merged | Assets without data are dropped inside `optimise_positions`; BUG-023, BUG-025. |
| `optimisation_of_weight_for_single_period_with_valid_assets_only` | `afts3.trading.optimisation.optimise_positions` | merged | See above. |
| `greedy_algo_across_integer_values` | `afts3.trading.optimisation.greedy_weights` | renamed | Starts from zero weights, steps one contract at a time towards the optimum; first asset wins ties. |
| `evaluate_tracking_error` | `afts3.trading.optimisation.tracking_error` | merged | Weights and covariance as numpy arrays. |
| `evaluate_tracking_error_for_weights` | `afts3.trading.optimisation.tracking_error` | merged | Rounding-noise tolerance on the variance. |
| `find_best_proposed_solution` | `afts3.trading.optimisation.greedy_weights` | merged | One-contract step per asset in the direction of the optimal position (BUG-024). |

## chapter25objects_and_functions.py

Used by recipes `25` and `25-costs-buffering`. The dict classes become labelled pandas Series and numpy arrays.

| original | new | change | notes |
|---|---|---|---|
| `genericValuesPerContract` | `afts3.trading.optimisation.optimise_positions` | replaced | Dict subclass replaced by a `pd.Series` labelled by instrument code (its `allzeros`, `all_one_value` and `from_weights_and_keys` constructors are `pd.Series(0.0, index=...)`). BUG-013: no `list(set(...))`. |
| `positionContracts` | `afts3.trading.optimisation.optimise_positions` | replaced | A `pd.Series` of contracts: the `previous` argument and the returned positions; `with_selected_assets_only` and `with_fill_for_missing_assets` are label selection and `reindex` inside it. |
| `dict_with_selected_assets_only` | `afts3.trading.optimisation.optimise_positions` | replaced | Label selection on Series and arrays. |
| `dataForOptimisation` | `afts3.trading.optimisation.optimise_position_path` | replaced | The function's arguments (`optimal`, `prices`, `fx`, `unit_costs`, `multipliers`, `covariance_before`, `capital`). |
| `dataForSinglePeriod` | `afts3.trading.optimisation.optimise_positions` | replaced | The arguments of one date's optimisation. |
| `weightPerContract` | `afts3.risk.sizing.weight_per_contract` | renamed | `multiplier x price x fx / capital`; negative for a negative price (BUG-024). |
| `notionalExposurePerContract` | `afts3.risk.sizing.weight_per_contract` | merged | Same quantity before dividing by capital. |
| `positionWeights` | `afts3.trading.optimisation.optimise_positions` | replaced | Positions times weight per contract, as arrays. |
| `costsAsWeights` | `afts3.trading.optimisation.OptimisationInputs` | replaced | Field `cost_per_weight`. |
| `position_contracts_from_position_weights` | `afts3.trading.optimisation.optimise_positions` | replaced | Weights divided by weight per contract. |
| `multiplied_dict` | `afts3.trading.optimisation.optimise_positions` | replaced | numpy/pandas arithmetic replaces the key-matched dict helpers. |
| `divided_dict` | `afts3.trading.optimisation.optimise_positions` | replaced | See `multiplied_dict`. |
| `divide_dict_by_float_dict` | `afts3.trading.optimisation.optimise_positions` | replaced | See `multiplied_dict`. |
| `dataForSinglePeriodWithWeights` | `afts3.trading.optimisation.OptimisationInputs` | replaced | Weights of one date, as arrays. |
| `dataForSinglePeriodWithWeightsAsNp` | `afts3.trading.optimisation.OptimisationInputs` | renamed | Frozen dataclass of arrays in one fixed order (config order, BUG-013); BUG-024: `direction` is the sign of the optimal position. |
| `zero_np_weights_given_direction_as_np` | `afts3.trading.optimisation.greedy_weights` | replaced | The search starts from `np.zeros`. |
| `get_data_for_dynamic_optimisation` | `afts3.backtest.engine.manage_positions` | replaced | The engine gathers prices, FX, costs and covariances (`afts3.portfolio.correlation.covariance_matrices`, `common_index`) for `dynamic_optimisation`. |
| `calculate_deflated_costs_dict` | `afts3.backtest.engine.manage_positions` | replaced | The private `_unit_cost` and `_optimise` build each instrument's cost per contract deflated by the final vol, times FX; zero when `cost_multiplier` is 0. NOTE-001, NOTE-015 (the look-ahead reaches trading decisions). |
| `calculated_deflated_costs_base_currency` | `afts3.backtest.engine.manage_positions` | replaced | Private `_unit_cost`: deflated cost times FX, with FX aligned by `align_to_index` (BUG-010) instead of `reindex(...).ffill()`; zero when `cost_multiplier` is 0. |
| `get_data_for_relevant_date` | `afts3.timeseries.values_before` | replaced | Each input read as the last known value strictly before the date; NOTE-013, BUG-025 (NaNs dropped first). |
| `which_assets_have_data` | `afts3.trading.optimisation.optimise_positions` | merged | An asset has data when its optimal position (BUG-023), price and FX (finite and non-zero) and unit cost are finite and its covariance diagonal is finite; config order (BUG-013); BUG-025. NOTE-016. |
| `which_assets_without_data` | `afts3.trading.optimisation.optimise_positions` | merged | Complement of the above, in config order (BUG-013). |
| `keys_with_data_in_dict` | `afts3.trading.optimisation.optimise_positions` | merged | Finite-value check on arrays; BUG-025. |
| `data_for_single_period_with_valid_assets_only` | `afts3.trading.optimisation.optimise_positions` | merged | Selecting the assets with data. |
| `get_initial_positions` | `afts3.trading.optimisation.optimise_position_path` | replaced | The path starts from zero positions. |
| `from_df_to_dict_of_series` | `afts3.backtest.engine.manage_positions` | replaced | The engine returns a dict of series from the path's frame. |

## chapter25_with_costs_and_buffering.py

Recipe `25-costs-buffering`: `position_management` `cost_multiplier: 50`, `tracking_error_buffer: 0.01` (`examples/configs/ch25_costs_and_buffering.yaml`).

| original | new | change | notes |
|---|---|---|---|
| `greedy_algo_across_integer_values_with_costs_and_buffering` | `afts3.trading.optimisation.buffered_weights` | merged | Greedy search with cost penalty, then buffering; the composition (greedy, then buffer) lives in the private `_optimise_arrays`. |
| `calculate_optimised_weights_with_buffering` | `afts3.trading.optimisation.buffered_weights` | renamed | Keeps the previous portfolio when its tracking error is within the buffer. |
| `calculate_adjustment_factor_given_tracking_error` | `afts3.trading.optimisation.buffer_adjustment_factor` | generalised | The hard-coded buffer 0.01 became the `buffer` argument (`tracking_error_buffer`). |
| `adjust_weights_with_factor` | `afts3.trading.optimisation.buffered_weights` | merged | Moves the previous weights towards the optimum by the factor. |
| `calculate_adjusting_trades_rounding_in_contract_space` | `afts3.trading.optimisation.buffered_weights` | merged | Rounds the adjusting trades to whole contracts. |
| `greedy_algo_across_integer_values_with_costs` | `afts3.trading.optimisation.greedy_weights` | generalised | `cost_multiplier` adds the cost penalty. |
| `evaluate_with_costs_and_buffering` | `afts3.trading.optimisation.greedy_weights` | merged | Tracking error plus cost penalty is the private `_objective`. |
| `calculate_cost_penalty` | `afts3.trading.optimisation.cost_penalty` | generalised | The hard-coded multiplier 50.0 became `cost_multiplier`. Sum of absolute trades from the previous portfolio times unit costs. |
| `find_best_proposed_solution_with_costs_and_buffering` | `afts3.trading.optimisation.greedy_weights` | merged | BUG-024. |

## chapter26.py

Recipe `26` (a runner: `afts3.chapters._run_chapter26` on `_mean_reversion_result`, SP500_micro as the original's `__main__`). The original's other instruments (US10, US2) are kept as settings in `afts3.chapters.MEAN_REVERSION_SETTINGS`. BUG-028 fixed in every row that reads a daily series: daily values count as known from the next midnight (`afts3.timeseries.known_next_day`); BUG-030 and BUG-031 fixed in the order logic. The cost deflation keeps the unshifted vol (NOTE-001).

| original | new | change | notes |
|---|---|---|---|
| `FORECAST_SCALAR` | `afts3.forecasts.rules.mean_reversion.MR_SCALAR` | renamed | 9.3. |
| `AVG_ABS_FORECAST` | `afts3.constants.AVG_ABS_FORECAST` | same | 10. |
| `get_data_dict_with_hourly_adjusted` | `afts3.data.parquet.ParquetRepository.hourly_prices` | replaced | CSV reading replaced by the repository: hourly prices, daily prices and FX are separate calls (BUG-027, MIG-001: the hourly prices are a Series). |
| `generate_pandl_across_instruments_for_hourly_data` | `afts3.chapters._mean_reversion_result` | merged | The dict loop over instruments lives in the recipe runner, which runs one instrument. |
| `calculate_pandl_series_for_instrument` | `afts3.backtest.event.mean_reversion.run_mean_reversion` | renamed | Returns an `EventResult` (trades, position, returns and the hourly series). |
| `generate_list_of_mr_trades_for_instrument` | `afts3.backtest.event.mean_reversion.run_mean_reversion` | merged | Equilibrium and price vol on the hourly index, then the simulator. |
| `OrderType` | `afts3.backtest.event.orders.OrderType` | same | `Enum` with MARKET and LIMIT (values `"market"`, `"limit"`). |
| `Order` | `afts3.backtest.event.orders.Order` | same | Frozen; a limit order needs a finite price, `qty` an integer (BUG-031). |
| `ListOfOrders` | `afts3.backtest.event.orders.ListOfOrders` | same |  |
| `true_if_order_is_market_or_order_is_not_of_sign` | `afts3.backtest.event.orders.ListOfOrders.drop_signed_limit_orders` | merged | The predicate is the filter of `drop_signed_limit_orders`. |
| `calculate_trades_for_instrument` | `afts3.backtest.event.simulator.simulate_trades` | renamed | The daily lookups are done once for all bars (`values_before`); NaN bars are skipped; sorted, unique stamps required (BUG-031, NOTE-020 kept). |
| `required_orders_for_mr_system` | `afts3.backtest.event.mean_reversion.mr_orders` | renamed | No order from a non-finite input or a non-positive price vol or average position (BUG-031). NOTE-025 kept. |
| `calculate_orders_given_forecast_and_positions` | `afts3.backtest.event.mean_reversion.mr_orders` | merged | Limits that coincide after rounding are not posted (BUG-030); the limit pair is a private helper shared with the overlays. |
| `mr_forecast_unclipped` | `afts3.forecasts.rules.mean_reversion.mr_forecast` | renamed | Also works on series. |
| `optimal_position_given_unclipped_forecast` | `afts3.forecasts.rules.mean_reversion.optimal_position` | renamed |  |
| `get_limit_price_given_resulting_position_with_tick_size_applied` | `afts3.backtest.event.fills.round_to_tick` | split | `limit_price` (unrounded) then `round_to_tick`; a bad tick is a `ValueError`. |
| `get_limit_price_given_resulting_position` | `afts3.forecasts.rules.mean_reversion.limit_price` | renamed | Optional attenuation (chapter 27). |
| `generate_mr_forecast_series_for_instrument` | `afts3.forecasts.rules.mean_reversion.mr_forecast_series` | renamed |  |
| `calculate_equilibrium` | `afts3.forecasts.rules.mean_reversion.equilibrium` | renamed | BUG-028 fixed (`known_next_day`); `align_to_index` instead of `reindex(method="ffill")`; BUG-006 open (`com=5` kept). |
| `calculate_sigma_p` | `afts3.forecasts.rules.mean_reversion.price_vol` | renamed | BUG-028 fixed; takes a `VolEstimate`. |
| `Trade` | `afts3.backtest.event.orders.Trade` | same | The field `current_price` is called `price`. |
| `not_filled` | — | dropped | An unused sentinel object. |
| `fill_list_of_orders` | `afts3.backtest.event.fills.fill_orders` | renamed | Two fills raise `ValueError` naming the date and prices (BUG-030 prevents them). |
| `fill_order` | `afts3.backtest.event.fills.fill_order` | same |  |
| `fill_market_order` | `afts3.backtest.event.fills.fill_market_order` | same | NOTE-022 kept: the whole spread is paid. |
| `fill_limit_order` | `afts3.backtest.event.fills.fill_limit_order` | same | NOTE-023 kept; a NaN limit cannot exist (BUG-031). |
| `calculate_perc_returns_from_trade_list` | `afts3.backtest.event.pnl.perc_returns_from_trades` | renamed | `trades_frame` builds the frame; costs from `afts3.backtest.pnl.perc_returns_with_costs`, deflated by the unshifted final vol (NOTE-001, NOTE-021 kept); a missing, zero, negative or infinite final vol is a `ValueError`. |

## chapter27.py

Recipe `27` (a runner: `afts3.chapters._run_chapter27`, the same `_mean_reversion_result` as recipe `26` with `run_mean_reversion(inputs, overlays=True)`; SP500_micro as the original's `__main__`). The trend sign (capped EWMAC(16, 64) forecast) and the volatility attenuation count as known from the next midnight, like the other daily inputs (BUG-028, `afts3.timeseries.known_next_day`); an order that would leave a position against the trend is not posted (BUG-029); coinciding limits are not posted (BUG-030, checked after the trend filter so that a single remaining limit is posted); `current_prices=` / `current_price=` arguments do not exist in the port (BUG-003).

| original | new | change | notes |
|---|---|---|---|
| `build_ewmac_storage_dict` | `afts3.backtest.event.mean_reversion.run_mean_reversion` | merged | The dict over instruments is the recipe runner's single instrument; the trend forecast is `ewmac_forecast` with `fast_span=16` and lands in `EventResult.trend_forecast` (BUG-003: no `current_price=` argument). |
| `build_vol_attenuation_dict` | `afts3.backtest.event.mean_reversion.run_mean_reversion` | merged | `vol_attenuation` of the vol series (BUG-016) lands in `EventResult.attenuation`. |
| `required_orders_for_mr_system_with_overlays` | `afts3.backtest.event.mean_reversion.mr_orders_with_overlays` | renamed | Reads `trend_sign` and `attenuation` from the bar; no order from a NaN sign or a non-finite or non-positive attenuation (position held); the overlay itself is `afts3.forecasts.rules.mean_reversion.apply_overlays`. NOTE-025 kept. |
| `calculate_orders_given_forecast_and_positions_and_overlay` | `afts3.backtest.event.mean_reversion.mr_orders_with_overlays` | merged | Closes a position not of the trend's sign (a zero sign closes any position, and from flat posts nothing); the sizing and limit pair are the private helpers shared with `mr_orders`; orders ending against the trend are dropped (BUG-029); coinciding limits are not posted (BUG-030). |
| `current_ewmac_sign` | `afts3.backtest.event.mean_reversion.run_mean_reversion` | replaced | The sign series is looked up once for all bars through the simulator (`values_before` on `known_next_day`, BUG-028: the original reads the row on its own date). |
| `current_vol_atten` | `afts3.backtest.event.mean_reversion.run_mean_reversion` | replaced | As `current_ewmac_sign`, for the attenuation (BUG-028). |
| `get_limit_price_given_resulting_position_with_tick_size_applied_for_overlay` | `afts3.backtest.event.fills.round_to_tick` | split | `limit_price` with `attenuation` (unrounded), then `round_to_tick`. |
| `get_limit_price_given_resulting_position_with_overlay` | `afts3.forecasts.rules.mean_reversion.limit_price` | merged | The `attenuation` argument (default 1.0) of the chapter 26 function. |

## tactic4.py

Recipe `tactic4` (a runner: the chapter 11 backtest of SP500 and US10, plus portfolio risk). The script has no top-level function, class or constant: its `__main__` is the recipe runner `afts3.chapters._run_tactic4`, with the backtest configured in `examples/configs/tactic4.yaml` (BUG-004 fixed) and the added risk calculation in `afts3.portfolio.risk` (`position_weights`, `portfolio_risk`), hence the empty table. NOTE-018: the original imports the covariance functions and stops before any risk calculation; the risk calculation is ours (`AFTS: new`), built on those covariance functions, not the book's published method.

| original | new | change | notes |
|---|---|---|---|

## Reverse index (new module to chapters)

Which original files each new module serves, for going from the new code back to the book. Not a per-file section; `tests/traceability/test_chapter_map.py` checks it against the per-file sections.

| new module | original files |
|---|---|
| `afts3.analytics.returns` | chapter1, chapter4 |
| `afts3.analytics.stats` | chapter1 |
| `afts3.backtest.engine` | chapter4, chapter5, chapter6, chapter7, chapter8, chapter9, chapter10, chapter11, chapter12, chapter13, chapter14, chapter17, chapter18, chapter20, chapter25objects_and_functions |
| `afts3.backtest.event.fills` | chapter26, chapter27 |
| `afts3.backtest.event.mean_reversion` | chapter26, chapter27 |
| `afts3.backtest.event.orders` | chapter26 |
| `afts3.backtest.event.pnl` | chapter26 |
| `afts3.backtest.event.simulator` | chapter26 |
| `afts3.backtest.pnl` | chapter5 |
| `afts3.chapters` | chapter26 |
| `afts3.config.models` | chapter4, chapter10, chapter13 |
| `afts3.constants` | chapter1, chapter26 |
| `afts3.data.parquet` | chapter1, chapter4, chapter10, chapter26 |
| `afts3.forecasts.combine` | chapter9, chapter10, chapter11, chapter12, chapter13 |
| `afts3.forecasts.registry` | chapter11, chapter18, chapter20 |
| `afts3.forecasts.rules.accel` | chapter23 |
| `afts3.forecasts.rules.breakout` | chapter21 |
| `afts3.forecasts.rules.carry` | chapter10, chapter15 |
| `afts3.forecasts.rules.cross_sectional` | chapter19, chapter20 |
| `afts3.forecasts.rules.mean_reversion` | chapter26, chapter27 |
| `afts3.forecasts.rules.prices` | chapter14, chapter17, chapter18, chapter19 |
| `afts3.forecasts.rules.regime` | chapter13 |
| `afts3.forecasts.rules.skew` | chapter24 |
| `afts3.forecasts.rules.trend` | chapter5, chapter6, chapter7, chapter12 |
| `afts3.forecasts.rules.value` | chapter22 |
| `afts3.forecasts.scaling` | chapter11 |
| `afts3.instruments` | chapter4 |
| `afts3.portfolio.correlation` | chapter4_static_instrument_selection, correlation_estimate |
| `afts3.portfolio.handcrafting` | chapter4_handcrafting |
| `afts3.portfolio.selection` | chapter4_static_instrument_selection |
| `afts3.risk.sizing` | chapter2, chapter3, chapter4, chapter7, chapter9, chapter10, chapter11, chapter12, chapter13, chapter25objects_and_functions |
| `afts3.risk.turnover` | chapter3 |
| `afts3.risk.volatility` | chapter2, chapter3 |
| `afts3.timeseries` | chapter4, chapter25objects_and_functions, correlation_estimate |
| `afts3.trading.buffering` | chapter8 |
| `afts3.trading.costs` | chapter5 |
| `afts3.trading.optimisation` | chapter25, chapter25_with_costs_and_buffering, chapter25objects_and_functions |

## Not yet ported

- chapter28.py
- chapter29.py
- chapter30.py
