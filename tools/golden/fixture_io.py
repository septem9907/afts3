"""Read and write golden-master fixtures (pandas-only; works on pandas 2 and 3)."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

SERIES_COLUMN = "value"
INDEX_COLUMN = "date"


def _clean(obj):
    """Make nested stats JSON-safe: numpy -> float, NaN/inf -> None."""
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, bool) or obj is None or isinstance(obj, str):
        return obj
    try:
        value = float(obj)
    except (TypeError, ValueError):
        return str(obj)
    return value if math.isfinite(value) else None


def _restore(obj):
    """Inverse of `_clean` for reading: None -> NaN inside stats values."""
    if isinstance(obj, dict):
        return {k: _restore(v) for k, v in obj.items()}
    if obj is None:
        return float("nan")
    return obj


def write_fixture(
    out_dir: Path,
    recipe: str,
    outputs: dict[str, pd.Series | pd.DataFrame],
    stats: dict[str, dict[str, float]],
    meta: dict,
) -> None:
    folder = Path(out_dir) / recipe
    folder.mkdir(parents=True, exist_ok=True)
    for name, obj in outputs.items():
        if isinstance(obj, pd.Series):
            frame = obj.to_frame(SERIES_COLUMN)
        else:
            frame = obj.copy()
        frame.index.name = INDEX_COLUMN
        frame.reset_index().to_parquet(folder / f"{name}.parquet", index=False)
    (folder / "stats.json").write_text(
        json.dumps(_clean(stats), indent=2, sort_keys=True) + "\n"
    )
    (folder / "meta.json").write_text(
        json.dumps(_clean_meta(meta), indent=2, sort_keys=True) + "\n"
    )


def _clean_meta(meta: dict) -> dict:
    return json.loads(json.dumps(meta, default=str))


@dataclass
class GoldenFixture:
    folder: Path
    stats: dict = field(default_factory=dict)
    meta: dict = field(default_factory=dict)

    def names(self) -> list[str]:
        return sorted(p.stem for p in self.folder.glob("*.parquet"))

    def _read(self, name: str) -> pd.DataFrame:
        frame = pd.read_parquet(self.folder / f"{name}.parquet")
        frame = frame.set_index(INDEX_COLUMN)
        frame.index.name = None
        return frame

    def frame(self, name: str) -> pd.DataFrame:
        return self._read(name)

    def series(self, name: str) -> pd.Series:
        series = self._read(name)[SERIES_COLUMN]
        series.name = None
        return series


def read_fixture(root: Path, recipe: str) -> GoldenFixture:
    folder = Path(root) / recipe
    stats = _restore(json.loads((folder / "stats.json").read_text()))
    meta = json.loads((folder / "meta.json").read_text())
    return GoldenFixture(folder=folder, stats=stats, meta=meta)
