"""Write a Markdown report with stats table, plots and returns."""

from pathlib import Path
from typing import Protocol

import numpy as np
import pandas as pd

from afts3.reporting.plots import plot_drawdown, plot_equity

MAX_TABLE_COLUMNS = 20
MAX_TABLE_ROWS = 50


class ReportResult(Protocol):
    """Anything with named ``outputs`` and ``stats`` (e.g. ``ChapterResult``)."""

    outputs: dict[str, pd.Series | pd.DataFrame]
    stats: dict[str, dict[str, float]]


def stats_table(stats: dict[str, dict[str, float]]) -> pd.DataFrame:
    """Rows are series, columns are statistic names."""
    return pd.DataFrame.from_dict(stats, orient="index")


def format_cell(value: object) -> str:
    """Readable Markdown table cell for any value.

    Missing values (``None``, NaN, ``NaT``) are empty, bools print ``True`` or
    ``False``, integers as they are, floats with four significant digits,
    timestamps as ``YYYY-MM-DD`` (``YYYY-MM-DD HH:MM`` when not at midnight);
    anything else is ``str(value)``. ``|`` is escaped.

    AFTS: new
    """
    if value is None or value is pd.NaT:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return str(bool(value))
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        return "" if np.isnan(value) else f"{float(value):.4g}"
    if isinstance(value, pd.Timestamp):
        midnight = value == value.normalize()
        return value.strftime("%Y-%m-%d" if midnight else "%Y-%m-%d %H:%M")
    if not isinstance(value, str):
        missing = pd.isna(value)
        if isinstance(missing, (bool, np.bool_)) and missing:
            return ""
    return str(value).replace("|", "\\|")


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(cells) + " |" for cells in rows]
    return "\n".join(lines)


def _markdown_table(frame: pd.DataFrame) -> str:
    header = ["series", *(format_cell(c) for c in frame.columns)]
    rows = [
        [format_cell(name), *(format_cell(v) for v in row)]
        for name, row in frame.iterrows()
    ]
    return _table(header, rows)


def _output_table(value: pd.Series | pd.DataFrame) -> str | None:
    """Markdown table of an output: Series as two columns, wide frames skipped."""
    if isinstance(value, pd.Series):
        value = value.to_frame("value")
    if value.shape[1] > MAX_TABLE_COLUMNS:
        return None
    latest = isinstance(value.index, pd.DatetimeIndex)
    head = value.tail(MAX_TABLE_ROWS) if latest else value.head(MAX_TABLE_ROWS)
    header = [
        format_cell(head.index.name) or "index",
        *(format_cell(c) for c in head.columns),
    ]
    rows = [
        [format_cell(label), *(format_cell(v) for v in row)]
        for label, row in head.iterrows()
    ]
    text = _table(header, rows)
    if len(value) > len(head):
        which = "last" if latest else "first"
        text += f"\n\n*{which} {len(head)} of {len(value)} rows*"
    return text


def returns_frame(outputs: dict[str, pd.Series | pd.DataFrame]) -> pd.DataFrame:
    """The ``perc_return*`` outputs as one DataFrame (one column each)."""
    cols = {k: v for k, v in outputs.items() if k.startswith("perc_return")}
    if not cols:
        raise ValueError("result has no perc_return outputs")
    parts = []
    for key, value in cols.items():
        if isinstance(value, pd.DataFrame):
            parts.append(value.add_prefix(f"{key}__"))
        else:
            parts.append(value.rename(key))
    return pd.concat(parts, axis=1)


def _sample_line(main: pd.Series) -> str:
    numbers = pd.to_numeric(main, errors="coerce").to_numpy(
        dtype=float, na_value=np.nan
    )
    finite = main[np.isfinite(numbers)]
    if finite.empty:
        return f"- **Series**: {main.name}\n- **Finite values**: 0"
    return (
        f"- **Series**: {main.name}\n"
        f"- **First date**: {format_cell(finite.index[0])}\n"
        f"- **Last date**: {format_cell(finite.index[-1])}\n"
        f"- **Finite values**: {len(finite)}"
    )


def write_report(
    result: ReportResult,
    out_dir: Path,
    title: str,
    info: dict[str, str] | None = None,
    config_text: str | None = None,
) -> Path:
    """Write report.md (plus plots and returns.parquet when there are returns).

    ``info`` is a mapping of label to text shown under the title. Sections:
    info, Sample (period of the main return series), Statistics, Other results
    (the ``extra`` statistics group), Plots, Outputs (every output that is not
    a ``perc_return*`` series, as tables) and Config (``config_text``, shown
    as YAML). A result without returns gets no plots or returns file, and
    stale ones from an earlier run in ``out_dir`` are deleted.

    AFTS: new
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    has_returns = any(k.startswith("perc_return") for k in result.outputs)
    lines = [f"# {title}", ""]
    lines += [f"- **{k}**: {format_cell(v)}" for k, v in (info or {}).items()]
    stats = {k: v for k, v in result.stats.items() if k != "extra"}
    extra = result.stats.get("extra")
    if has_returns:
        returns = returns_frame(result.outputs)
        main = returns["perc_return_agg"] if "perc_return_agg" in returns else None
        if main is None:
            main = returns.iloc[:, 0]
        lines += ["", "## Sample", "", _sample_line(main)]
    lines += ["", "## Statistics", ""]
    lines += [_markdown_table(stats_table(stats)) if stats else "*none*"]
    if extra:
        rows = [[format_cell(k), format_cell(v)] for k, v in extra.items()]
        lines += ["", "## Other results", "", _table(["statistic", "value"], rows)]
    if has_returns:
        plot_equity(returns if main.name != "perc_return_agg" else main).savefig(
            out_dir / "equity.png"
        )
        plot_drawdown(main).savefig(out_dir / "drawdown.png")
        returns.to_parquet(out_dir / "returns.parquet")
        lines += [
            "",
            "## Plots",
            "",
            "![Equity](equity.png)",
            "",
            "![Drawdown](drawdown.png)",
        ]
    else:
        for stale in ("equity.png", "drawdown.png", "returns.parquet"):
            (out_dir / stale).unlink(missing_ok=True)
    others = {
        k: v for k, v in result.outputs.items() if not k.startswith("perc_return")
    }
    if others:
        lines += ["", "## Outputs"]
        for name, value in others.items():
            table = _output_table(value)
            lines += ["", f"### {name}", ""]
            if table is None:
                lines += ["*too many columns to show*"]
            elif value.empty:
                lines += [table, "", "*empty*"]
            else:
                lines += [table]
    if config_text is not None:
        lines += ["", "## Config", "", "```yaml", config_text.rstrip("\n"), "```"]
    path = out_dir / "report.md"
    path.write_text("\n".join(lines) + "\n")
    return path
