# The AFTS3 Book

Hands-on Jupyter notebooks that walk you through the ideas and code of Robert Carver's
*Advanced Futures Trading Strategies*, using the `afts3` Python package. You do not need
to be a programmer or a quant: each notebook explains the idea first, then lets you build
it yourself.

## Getting started

From the repository root:

```bash
uv sync
uv run jupyter lab
```

Then open any notebook in the `book/` folder.

## Notebook naming

Notebooks are flat in `book/` and named `PP_N_slug`, for example
`01_4_variable_volatility`. `PP` is the part, `N` the notebook within it, and the slug says
what it is about. Solutions live in `book/solutions/` as `PP_N_slug_solution`.

## How exercises and checks work

In the "Build it yourself" section an exercise cell sets an answer variable to `None`
with a `# TODO` comment. Replace `None` with your answer, then run the check cell below it:

- `✅ name correct` - you got it.
- `⏳ name not attempted yet` - you have not filled it in yet (the notebook still runs).
- an `AssertionError` - not quite; the message shows what you entered and, for a single number, whether it is too high or too low. It never shows the answer.

Stuck? Peek at the matching notebook in `book/solutions/`.

New words are defined where they first appear and collected in the [glossary](glossary.md).

## Running everything

```bash
uv run pytest --nbmake book book/solutions
```

## Editing notebooks

Edit the `.ipynb` files in Jupyter; there are no `.py` copies. Notebooks are committed **without outputs**, so
run them yourself to see the results, and clear them before you commit ("Restart Kernel and Clear Outputs of
All Cells", then save). A test refuses a notebook with outputs.

The answer checks and the plot style that every notebook imports are in the package, in `afts3.book`.

## Index

| # | Notebook | AFTS chapters | Original file(s) |
|---|----------|---------------|------------------|
| **Part 0** | **Before you start** | | |
| 00.1 | [How to use this book](00_1_how_to_use_this_book.ipynb) | — | — |
| 00.2 | [Futures 101](00_2_futures_101.ipynb) | — | original CSVs (full set in the tag `originals`; 30-row excerpts in `tests/fixtures/csv/`) |
| 00.3 | [A tour of the AFTS3 data](00_3_data_tour.ipynb) | — | original CSVs (full set in the tag `originals`; 30-row excerpts in `tests/fixtures/csv/`) |
| 00.4 | [Honest expectations](00_4_honest_expectations.ipynb) | — | — |
| **Part I** | **Measuring returns and risk** | | |
| 01.1 | [Returns and performance statistics](01_1_returns_and_statistics.ipynb) | 1 | `chapter1.py` |
| 01.2 | [Buy and hold a single contract](01_2_buy_and_hold_one_contract.ipynb) | 1 | `chapter1.py` |
| 01.3 | [Risk targeting with a fixed volatility](01_3_fixed_risk_targeting.ipynb) | 2 | `chapter2.py` |
| 01.4 | [Estimating volatility that changes](01_4_variable_volatility.ipynb) | 3 | `chapter3.py` |
| 01.5 | [Position sizing, minimum capital and turnover](01_5_position_sizing_and_minimum_capital.ipynb) | 2–3 | `chapter2.py`, `chapter3.py`, `chapter4.py` (`minimum_capital_for_sub_strategy`) |
| **Part II** | **Building a portfolio** | | |
| 02.1 | [Multiple instruments, FX and the IDM](02_1_multiple_instruments_fx_idm.ipynb) | 4 | `chapter4.py`, `chapter4_static_instrument_selection.py` (`calculate_idm`) |
| 02.2 | [Correlations and covariance estimation](02_2_correlation_and_covariance.ipynb) | 25 (estimation only) | `correlation_estimate.py` |
| 02.3 | [Handcrafting portfolio weights](02_3_handcrafting.ipynb) | 4 | `chapter4_handcrafting.py` |
| 02.4 | [Choosing instruments](02_4_choosing_instruments.ipynb) | 4 | `chapter4_static_instrument_selection.py` |
| **Part III** | **Trend following** | | |
| 03.1 | [Trend filter: long only](03_1_trend_filter_long_only.ipynb) | 5 | `chapter5.py` |
| 03.2 | [Trading costs and why they matter](03_2_trading_costs.ipynb) | 5 | `chapter5.py` |
| 03.3 | [Long and short trend](03_3_long_short_trend.ipynb) | 6 | `chapter6.py` |
| 03.4 | [Forecasts: scaling and capping](03_4_forecasts_scaling_capping.ipynb) | 7 | `chapter7.py` |
| 03.5 | [Buffering: trading less](03_5_buffering.ipynb) | 8 | `chapter8.py` |
| 03.6 | [Multiple trend speeds and the FDM](03_6_multiple_speeds_and_fdm.ipynb) | 9 | `chapter9.py` |
| **Part IV** | **Carry and combining strategies** | | |
| 04.1 | [Futures curves and carry](04_1_futures_curves_and_carry.ipynb) | 10 | `chapter10.py` |
| 04.2 | [Combining trend and carry](04_2_combining_trend_and_carry.ipynb) | 11 | `chapter11.py` (compared with `chapter9.py`, `chapter10.py`) |
| 04.3 | [Dynamically allocating between strategies](04_3_dynamically_allocating_between_strategies.ipynb) | 16 | `chapter16.py` |
| **Part V** | **Improving forecasts** | | |
| 05.1 | [Adjusted trend](05_1_adjusted_trend.ipynb) | 12 | `chapter12.py` |
| 05.2 | [Volatility regimes](05_2_volatility_regimes.ipynb) | 13 | `chapter13.py` |
| 05.3 | [Spot trend](05_3_spot_trend.ipynb) | 14 | `chapter14.py` (with `chapter11.py`'s EWMAC) |
| 05.4 | [Seasonal carry, and look-ahead bias](05_4_seasonal_carry.ipynb) | 15 | `chapter15.py` |
| 05.5 | [Normalised and asset-class trend](05_5_normalised_and_asset_class_trend.ipynb) | 17–18 | `chapter17.py`, `chapter18.py` (with `chapter11.py`'s EWMAC) |
| 05.6 | [Cross-sectional momentum](05_6_cross_sectional_momentum.ipynb) | 19 | `chapter19.py` (with `chapter11.py`'s EWMAC, `chapter17.py`, `chapter18.py`) |
| 05.7 | [Cross-sectional carry](05_7_cross_sectional_carry.ipynb) | 20 | `chapter20.py` (with `chapter10.py`'s carry forecast) |
| 05.8 | [Breakout](05_8_breakout.ipynb) | 21 | `chapter21.py` |
| 05.9 | [Value](05_9_value.ipynb) | 22 | `chapter22.py` (with `chapter19.py`'s relative price, `chapter20.py`'s runner) |
| 05.10 | [Acceleration](05_10_acceleration.ipynb) | 23 | `chapter23.py` (with `chapter7.py`'s scaled EWMAC, `chapter20.py`'s runner) |
| 05.11 | [Skew, and Part V wrap-up](05_11_skew.ipynb) | 24 | `chapter24.py` (with `chapter20.py`'s runner); the wrap-up runs recipes 12–24 |
| **Part VI** | **Trading with small capital** | | |
| 06.1 | [Why integer contracts break small portfolios](06_1_integer_contracts.ipynb) | 25 | `chapter25.py` (`__main__`), `chapter25objects_and_functions.py` (`weightPerContract`) |
| 06.2 | [Dynamic optimisation](06_2_dynamic_optimisation.ipynb) | 25 | `chapter25.py`, `chapter25objects_and_functions.py`, `correlation_estimate.py` |
| 06.3 | [Dynamic optimisation with costs and buffering](06_3_costs_and_buffering.ipynb) | 25 | `chapter25_with_costs_and_buffering.py`, `chapter25objects_and_functions.py` (`calculate_deflated_costs_dict`) |
| 06.4 | [Portfolio risk with covariances, and Part VI wrap-up](06_4_portfolio_risk.ipynb) | tactic 4 | `tactic4.py` (the risk calculation is ours, NOTE-018), `correlation_estimate.py` |
| **Part VII** | **Fast trading and execution** | | |
| 07.1 | [Hourly data, orders and fills](07_1_hourly_data_orders_fills.ipynb) | 26 | `chapter26.py` (`Order`, `fill_*`, `calculate_trades_for_instrument`) |
| 07.2 | [Fast mean reversion](07_2_fast_mean_reversion.ipynb) | 26 | `chapter26.py` |
| 07.3 | [Safer mean reversion with overlays, and Part VII wrap-up](07_3_mean_reversion_overlays.ipynb) | 27 | `chapter27.py` |
| **Part VIII** | **Relative value** | | |
| 08.1 | [Cross-instrument spreads](08_1_cross_instrument_spreads.ipynb) | 28 | `chapter28.py` (`transform_into_RV_prices`) |
| 08.2 | [Triplets](08_2_triplets.ipynb) | 29 | `chapter29.py` (uses `chapter28.transform_into_RV_prices`) |
| 08.3 | [Calendar spreads (VIX), and Part VIII wrap-up](08_3_calendar_spreads_vix.ipynb) | 30 | `chapter30.py` (uses `chapter28.transform_into_RV_prices`) |
| **Part IX** | **From backtest to real trading** | | |
| 09.1 | [Running AFTS3 as an application](09_1_running_afts3.ipynb) | — | the application layer is new (`afts3.cli`, `afts3.config`, `afts3.reporting`) |
| 09.2 | [Overfitting, look-ahead and how to trust a backtest](09_2_trusting_a_backtest.ipynb) | whole book | — (look-ahead cases of `chapter5.py`, `chapter15.py`, `chapter16.py`, `chapter25objects_and_functions.py`, `chapter26.py`) |
| 09.3 | [Paper trading and operations; what Interactive Brokers and pysystemtrade add, and the book wrap-up](09_3_paper_trading_and_operations.ipynb) | whole book | — (operations and checks are new in `afts3`; formulas of `chapter2.py` and `chapter8.py` reused) |
| **Part X** | **From backtest to broker** | | |
| 10.1 | [One instrument, many contracts; how pysystemtrade stores prices](10_1_one_instrument_many_contracts.ipynb) | — | — (the bridge `afts3.integrations.pysystemtrade` is new in `afts3`; data model of pysystemtrade, parity entries PST-001 to PST-004) |
| 10.2 | [Two systems, one strategy; how to read the parity log](10_2_two_systems_one_strategy.ipynb) | — | — (the comparison of `afts3` with pysystemtrade is new; parity entries PST-005 onwards, fixtures in `tests/fixtures/parity/`) |
| 10.3 | [The production loop; how the hook asks AFTS3 for targets](10_3_the_production_loop.ipynb) | — | — (the P3 production slice is new in `afts3`: `afts3.backtest.targets`, `afts3.integrations.pysystemtrade.targets_file`, `afts3 pst positions`; the paper config `examples/configs/pst_paper_trend_carry.yaml`) |
| 10.4 | [Paper trading safely; the guard, the daily reconciliation, the failure modes and what a short history means](10_4_paper_trading_safely.ipynb) | — | — (the reconciliation `afts3.integrations.pysystemtrade.reconcile` and `afts3 pst reconcile` are new in `afts3`; spec concerns C1, C4, C9; NOTE-030, PST-004) |
