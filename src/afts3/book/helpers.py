"""Small helpers shared by the book notebooks (plot style and stat tables)."""

from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd


def setup_plotting() -> None:
    """Apply a clean, readable matplotlib style (rcParams only, no backend change)."""
    plt.rcParams.update(
        {
            "figure.figsize": (9, 4.5),
            "figure.dpi": 100,
            "axes.grid": True,
            "grid.alpha": 0.3,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.titlesize": 13,
            "axes.labelsize": 11,
            "legend.frameon": False,
            "lines.linewidth": 1.4,
        }
    )


def show_stats(stats: dict[str, float] | dict[str, dict]) -> pd.DataFrame:
    """Return a formatted table of statistics.

    A flat ``{name: value}`` dict gives one row; a nested
    ``{row: {name: value}}`` dict gives one row per key.
    """
    if stats and all(isinstance(v, dict) for v in stats.values()):
        df = pd.DataFrame.from_dict(stats, orient="index")
    else:
        df = pd.DataFrame([stats], index=["value"])
    return df.round(4)
