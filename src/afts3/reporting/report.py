"""Write a Markdown report with stats table, plots and returns."""

from pathlib import Path
from typing import Protocol

import pandas as pd

from afts3.reporting.plots import plot_drawdown, plot_equity


class ReportResult(Protocol):
    """Anything with named ``outputs`` and ``stats`` (e.g. ``ChapterResult``)."""

    outputs: dict[str, pd.Series | pd.DataFrame]
    stats: dict[str, dict[str, float]]


def stats_table(stats: dict[str, dict[str, float]]) -> pd.DataFrame:
    """Rows are series, columns are statistic names."""
    return pd.DataFrame.from_dict(stats, orient="index")


def _markdown_table(frame: pd.DataFrame) -> str:
    header = ["series", *map(str, frame.columns)]
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for name, row in frame.iterrows():
        cells = ["" if pd.isna(v) else f"{v:.4g}" for v in row]
        lines.append("| " + " | ".join([str(name), *cells]) + " |")
    return "\n".join(lines)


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


def write_report(
    result: ReportResult,
    out_dir: Path,
    title: str,
    info: dict[str, str] | None = None,
) -> Path:
    """Write report.md, equity.png, drawdown.png, returns.parquet; return report.md.

    ``info`` is a mapping of label to text shown under the title.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    returns = returns_frame(result.outputs)
    main = returns["perc_return_agg"] if "perc_return_agg" in returns else None
    if main is None:
        main = returns.iloc[:, 0]
    plot_equity(returns if main.name != "perc_return_agg" else main).savefig(
        out_dir / "equity.png"
    )
    plot_drawdown(main).savefig(out_dir / "drawdown.png")
    returns.to_parquet(out_dir / "returns.parquet")
    lines = [f"# {title}", ""]
    lines += [f"- **{k}**: {v}" for k, v in (info or {}).items()]
    lines += ["", "## Statistics", "", _markdown_table(stats_table(result.stats))]
    lines += [
        "",
        "## Plots",
        "",
        "![Equity](equity.png)",
        "",
        "![Drawdown](drawdown.png)",
    ]
    path = out_dir / "report.md"
    path.write_text("\n".join(lines) + "\n")
    return path
