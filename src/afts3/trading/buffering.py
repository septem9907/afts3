"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Position buffering, or no-trade zone (chapter 8).
"""  # noqa: E501

import numpy as np
import pandas as pd


def buffer_band(
    optimal: pd.Series, average_position: pd.Series, buffer_fraction: float = 0.10
) -> tuple[pd.Series, pd.Series]:
    """The no-trade band around the optimal position: ``(lower, upper)``.

    The band is optimal +/- |average_position| * buffer_fraction, with edges
    forward-filled and rounded to whole contracts. ``average_position`` is aligned
    to ``optimal.index`` (dates missing from it give a NaN band there, whose edges
    are then forward-filled). Edges are NaN until the first row where both the
    optimal position and the band are finite.

    AFTS: ch8 · original: chapter8.apply_buffering_to_positions
    PST: systems.buffering.calculate_buffers
    """
    band = average_position.reindex(optimal.index).abs() * buffer_fraction
    upper = (optimal + band).ffill().round()
    lower = (optimal - band).ffill().round()
    return lower, upper


def buffer_position(
    optimal: pd.Series, average_position: pd.Series, buffer_fraction: float = 0.10
) -> pd.Series:
    """Hold the position inside a band around the optimal position.

    The band is that of ``buffer_band``. The position starts at the
    first forward-filled optimal value (0 if NaN) and only moves when it leaves
    the band, in which case it is moved to the nearest band edge.

    AFTS: ch8 · original: chapter8.apply_buffering_to_positions
    """
    lower_edge, upper_edge = buffer_band(optimal, average_position, buffer_fraction)
    upper = upper_edge.to_numpy()
    lower = lower_edge.to_numpy()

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
