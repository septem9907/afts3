"""Golden-master regression tests: chapters 26 and 27 (hourly event simulation).

Recipe ``27`` (the overlays) matches the original with BUG-028 and BUG-029 fixed
(``27@BUG-028+BUG-029``, 3 129 trades) and differs from ``27@BUG-028`` (16 230
trades) and from the original as written (16 480).

Recipe ``26`` (fast mean reversion) matches the original with only BUG-028 fixed
(``26@BUG-028``: daily values count as known from the next midnight) and differs
from the original as written. Every golden output matches, trade by trade
(8 721 trades), at the default tolerances.
"""

from functools import cache

import numpy as np
import pandas as pd
import pytest

from afts3.backtest.event.mean_reversion import (
    prepare_mean_reversion,
    run_mean_reversion,
)
from afts3.chapters import (
    MEAN_REVERSION_SETTINGS,
    ChapterResult,
    recipe_ids,
    run_recipe,
)
from afts3.data.parquet import ParquetRepository
from afts3.timeseries import known_next_day, values_before
from tests.golden import assert_matches_golden, load_golden

SKIP = {"quant_ratio_lower"}  # BUG-001: the original reports the upper ratio


@cache
def _run(rid: str) -> ChapterResult:
    return run_recipe(rid)


@pytest.mark.regression
def test_recipe_26_matches_fixed_original():
    # BUG-028 (daily rows used on their own date), BUG-030 and BUG-031 have no
    # effect on the trades of sp500 beyond BUG-028
    result = _run("26")
    assert_matches_golden(result, load_golden("26@BUG-028"), skip_stats=SKIP)
    assert len(result.outputs["trade_qty__sp500"]) == 8721


@pytest.mark.regression
def test_recipe_26_differs_from_original_as_written():
    result = _run("26")
    original = load_golden("26")
    as_written = original.series("equilibrium__sp500")
    ported = result.outputs["equilibrium__sp500"].reindex(as_written.index)
    both = ported.notna() & as_written.notna()
    assert not np.allclose(ported[both], as_written[both])
    assert len(result.outputs["trade_qty__sp500"]) != len(
        original.series("trade_qty__sp500")
    )


@pytest.mark.regression
def test_recipe_ids_include_26():
    assert "26" in recipe_ids()


@pytest.mark.regression
def test_recipe_27_matches_fixed_original():
    result = _run("27")
    assert_matches_golden(result, load_golden("27@BUG-028+BUG-029"), skip_stats=SKIP)
    assert len(result.outputs["trade_qty__sp500"]) == 3129


@pytest.mark.regression
def test_recipe_27_differs_from_the_other_originals():
    # BUG-029: 3 129 trades against 16 230 (BUG-028 only); BUG-028: 16 480 as written
    trades = len(_run("27").outputs["trade_qty__sp500"])
    assert trades == 3129
    assert trades != len(load_golden("27@BUG-028").series("trade_qty__sp500"))
    assert trades != len(load_golden("27").series("trade_qty__sp500"))


@pytest.mark.regression
def test_recipe_ids_include_27():
    assert "27" in recipe_ids()


def _overlay_run(code: str):
    repo = ParquetRepository()
    instrument = repo.catalogue().get(code)
    inputs = prepare_mean_reversion(
        repo.daily_prices(code),
        repo.hourly_prices(code),
        repo.fx_rate(instrument.currency),
        MEAN_REVERSION_SETTINGS[code],
    )
    return inputs, run_mean_reversion(inputs, overlays=True)


def _positions_oppose_the_trend(inputs, result) -> int:
    """Count fills after which the position opposes the trend the order saw."""
    sign = known_next_day(np.sign(result.trend_forecast).dropna())
    index = pd.DatetimeIndex(inputs.hourly_price.dropna().index)
    seen = values_before(sign, index)
    bad = 0
    for date, position in result.position.items():
        # the order was posted at the last priced bar before the fill
        poster = index[index.searchsorted(date, side="left") - 1]
        if position != 0 and np.sign(position) != seen.loc[poster]:
            bad += 1
    return bad


@pytest.mark.regression
def test_overlay_positions_never_oppose_lagged_trend():
    inputs, result = _overlay_run("SP500_micro")
    assert len(result.trades) == 3129
    assert (result.position != 0).sum() > 1000
    assert _positions_oppose_the_trend(inputs, result) == 0


@pytest.mark.regression
def test_us2_overlay_runs():
    # BUG-030: coinciding limits made the original raise on US2
    inputs, result = _overlay_run("US2")
    assert len(result.trades) > 100
    # A sanity bound, not a golden: no single trade can lose or gain all of the
    # capital at these sizes (measured maximum 0.066 of capital on US2, 0.123 on
    # SP500_micro). A NaN or a unit error in a fill price would break it.
    assert result.perc_return.dropna().abs().max() < 1.0
    assert _positions_oppose_the_trend(inputs, result) == 0
