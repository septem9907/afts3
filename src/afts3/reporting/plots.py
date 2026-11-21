"""Equity and drawdown plots drawn on bare ``Figure`` objects (no pyplot)."""

import pandas as pd
from matplotlib.figure import Figure

from afts3.analytics.stats import calculate_drawdown


def plot_equity(returns: pd.Series | pd.DataFrame) -> Figure:
    """Plot the cumulative sum of percentage returns."""
    fig = Figure(figsize=(10, 4))
    ax = fig.subplots()
    equity = returns.fillna(0.0).cumsum()
    if isinstance(equity, pd.Series):
        equity = equity.to_frame(equity.name if equity.name else "returns")
    for column in equity.columns:
        ax.plot(equity.index, equity[column], label=str(column))
    ax.set_title("Cumulative return")
    ax.set_ylabel("cumulative % return")
    ax.grid(True, alpha=0.3)
    if len(equity.columns) > 1:
        ax.legend()
    return fig


def plot_drawdown(returns: pd.Series) -> Figure:
    """Plot the drawdown of a return series (as a negative area)."""
    fig = Figure(figsize=(10, 3))
    ax = fig.subplots()
    drawdown = -calculate_drawdown(returns.fillna(0.0))
    ax.fill_between(drawdown.index, drawdown, 0.0, color="tab:red", alpha=0.5)
    ax.set_title("Drawdown")
    ax.set_ylabel("% return below peak")
    ax.grid(True, alpha=0.3)
    return fig
