"""Reports: stats tables, equity and drawdown plots."""

from afts3.reporting.plots import plot_drawdown, plot_equity
from afts3.reporting.report import (
    format_cell,
    returns_frame,
    stats_table,
    write_report,
)

__all__ = [
    "write_report",
    "stats_table",
    "returns_frame",
    "format_cell",
    "plot_equity",
    "plot_drawdown",
]
