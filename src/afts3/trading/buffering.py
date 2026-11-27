"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Position buffering, or no-trade zone (chapter 8).
"""  # noqa: E501

import numpy as np
import pandas as pd


def buffer_position(
    optimal: pd.Series, average_position: pd.Series, buffer_fraction: float = 0.10
) -> pd.Series:
    """Hold the position inside a band around the optimal position.

    The band is optimal +/- |average_position| * buffer_fraction, with edges
    forward-filled and rounded to whole contracts. The position starts at the
    first forward-filled optimal value (0 if NaN) and only moves when it leaves
    the band, in which case it is moved to the nearest band edge.
    ``average_position`` is aligned to ``optimal.index`` (dates missing from it
    give a NaN band there, whose edges are then forward-filled).

    AFTS: ch8 · original: chapter8.apply_buffering_to_positions
    """
    band = average_position.reindex(optimal.index).abs() * buffer_fraction
    upper = (optimal + band).ffill().round().to_numpy()
    lower = (optimal - band).ffill().round().to_numpy()

    first = optimal.ffill().iloc[0]
    current = 0.0 if np.isnan(first) else float(first)

    values = np.empty(len(optimal), dtype=float)
    values[0] = current
    for i in range(1, len(values)):
        current = _clamp_to_band(current, upper[i], lower[i])
        values[i] = current

    return pd.Series(values, index=optimal.index)


def _clamp_to_band(last: float, top: float, bot: float) -> float:
    """Clamp the previous position into [bot, top]; NaN edges leave it unchanged."""
    if last > top:
        return top
    if last < bot:
        return bot
    return last
