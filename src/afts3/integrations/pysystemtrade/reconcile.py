"""Reconcile the bands AFTS3 sent with the positions pysystemtrade recorded.

``afts3 pst positions`` writes a targets file (``afts3.targets/1``) with an optimal
position and a buffer band per instrument; pysystemtrade trades it and records the
strategy position in its Parquet store. ``reconcile`` puts the two side by side, per
targets file and instrument, and flags a position outside its band as a ``break``.

No record. pysystemtrade reads an instrument with no strategy-position record (no
file, or an empty one) as position 0, and its order generator trades from that 0
(``strategyPositionData.get_current_position_for_instrument_strategy_object`` and
``actual_positions.get(instrument_code, 0.0)`` in
``sysexecution/strategies/classic_buffered_positions.py``, at the pin). ``reconcile``
does the same: such a row has position 0, is tested against its band like any other
and is marked ``recorded`` False, so that a mistyped identifier stays visible.

Time rule. pysystemtrade stamps a position with ``datetime.datetime.now()``: a naive
timestamp in the local time of the machine that ran it, the time of the fill or the
update (not a business day). A targets file stamps ``created_utc`` in UTC. Every
comparison is of instants: ``created_utc`` is converted to naive time in ``tz`` (an
explicit time zone, default the machine's local zone) and compared with the raw
stamps. A position stamped at exactly the instant of a file is not newer than that
file and belongs to the file before the next one. A local clock change (daylight
saving) can shift an hour; give the zone the trading machine ran in.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, tzinfo
from pathlib import Path
from typing import Any, cast
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd

from afts3.integrations.pysystemtrade.formats import (
    STRATEGY_POSITIONS,
    MissingDataError,
)
from afts3.integrations.pysystemtrade.targets_file import (
    read_targets,
    validate_targets,
)

POSITION_COLUMN = "position"
STATUSES = ("inside", "break", "pending")
COLUMNS = [
    "created_utc",
    "instrument",
    "lower",
    "upper",
    "optimal",
    "position",
    "recorded",
    "status",
]
_FORBIDDEN = (" ", "/")  # pysystemtrade's key is "<strategy> <code>" and splits on them


def _check_name(value: str, what: str) -> None:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(
            f"{what} must be a non-empty name without edge spaces: {value!r}"
        )
    if any(c in value for c in _FORBIDDEN):
        raise ValueError(
            f"{what} {value!r} holds a space or '/', which pysystemtrade's "
            "strategy-position key '<strategy> <instrument>' cannot carry"
        )


def strategy_positions(
    store: Path,
    strategy: str,
    codes: Sequence[str],
    *,
    missing_ok: bool = False,
) -> dict[str, pd.Series]:
    """Read ``strategy_positions/<strategy> <code>.parquet`` for each code.

    The identifier is pysystemtrade's ``instrumentStrategy.key`` (one space); the
    file has one column ``position`` and a naive time index of fill stamps, which
    are kept as stamps (no business-day binning). Returns each code's positions as a
    float64 series on ``datetime64[ns]`` stamps. ``KeyError`` names the missing
    collection or file; with ``missing_ok`` a code without a file is left out of the
    result (the collection folder must still exist), so ``reconcile`` reads it as
    position 0 with no record, as pysystemtrade does. ``ValueError`` for a name that
    breaks the identifier or a file without a ``position`` column or a time index.

    AFTS: new
    PST: sysdata.parquet.parquet_historic_strategy_positions.parquetStrategyPositionData
    """
    _check_name(strategy, "strategy")
    for code in codes:
        _check_name(code, "instrument")
    folder = Path(store) / STRATEGY_POSITIONS
    if not folder.is_dir():
        raise MissingDataError(
            f"{folder}: the store has no {STRATEGY_POSITIONS} collection"
        )
    out: dict[str, pd.Series] = {}
    for code in codes:
        path = folder / f"{strategy} {code}.parquet"
        if not path.is_file():
            if missing_ok:
                continue
            raise MissingDataError(
                f"{path}: no recorded position for {strategy} {code}"
            )
        frame = pd.read_parquet(path)
        if POSITION_COLUMN not in frame.columns:
            raise ValueError(
                f"{path}: no {POSITION_COLUMN!r} column "
                f"(columns: {list(frame.columns)})"
            )
        series = frame[POSITION_COLUMN].astype("float64")
        series.name = POSITION_COLUMN
        out[code] = _checked_series(series, f"{strategy} {code}")
    return out


def _checked_series(series: pd.Series, name: str) -> pd.Series:
    """``series`` sorted by naive ``datetime64[ns]`` stamp; ``ValueError`` naming it."""
    index = series.index
    if not isinstance(index, pd.DatetimeIndex):
        raise ValueError(
            f"{name}: positions need a DatetimeIndex, got {type(index).__name__}"
        )
    if index.tz is not None:
        raise ValueError(
            f"{name}: positions need naive stamps, got time zone {index.tz}"
        )
    if index.isna().any():
        raise ValueError(f"{name}: a position has a missing time stamp")
    values = series.astype("float64")
    if not values.map(math.isfinite).all():
        raise ValueError(f"{name}: a recorded position is NaN or infinite")
    out = values.copy()
    out.index = index.astype("datetime64[ns]")
    return out.sort_index(kind="stable")


_NO_RECORD = pd.Series([], index=pd.DatetimeIndex([]), dtype="float64")


def _local_naive(created_utc: str, tz: tzinfo | None) -> pd.Timestamp:
    """``created_utc`` (``YYYY-MM-DDTHH:MM:SSZ``) as naive time in ``tz``."""
    instant = datetime.strptime(created_utc, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    return pd.Timestamp(instant.astimezone(tz).replace(tzinfo=None))


def reconcile(
    targets: Sequence[Mapping[str, object]],
    positions: Mapping[str, pd.Series],
    *,
    tz: tzinfo | None = None,
) -> pd.DataFrame:
    """One row per targets file and instrument: the band, the position, the status.

    ``targets`` are parsed ``afts3.targets/1`` documents (each is validated; two with
    the same ``created_utc`` are refused); ``positions`` maps an instrument code to
    its recorded positions (naive stamps, see the module's time rule; ``tz`` is the
    zone those stamps are in, default the machine's local zone). Rows are ordered by
    ``created_utc`` then as the file lists the instruments. ``position`` is the last
    recorded position stamped before the next file's ``created_utc``; for the
    newest file, the latest position, whatever its stamp (pysystemtrade stamps a
    position only when a fill changes it, so a day without a trade leaves none
    newer than the file). With no such record (no series, an empty one, or nothing
    before the next file) ``position`` is 0, as pysystemtrade reads it, and
    ``recorded`` is False; otherwise ``recorded`` is True. Every row is tested
    against its band (exact float comparison): ``inside`` when
    ``lower <= position <= upper``; outside the band, ``break``, except for the
    newest file when no position is newer than the file (none recorded counts as
    none newer): that is ``pending``, an order is expected. A NaN or infinite
    recorded position is a ``ValueError`` naming the instrument, never a status.

    AFTS: new
    """
    docs = list(targets)
    for doc in docs:
        validate_targets(doc)
    stamps = [str(doc["created_utc"]) for doc in docs]
    if len(set(stamps)) != len(stamps):
        dup = next(s for s in stamps if stamps.count(s) > 1)
        raise ValueError(f"two targets files share created_utc {dup}")
    series = {code: _checked_series(s, code) for code, s in positions.items()}
    order = sorted(range(len(docs)), key=lambda i: stamps[i])
    created = [_local_naive(stamps[i], tz) for i in order]
    rows: list[dict[str, Any]] = []
    for rank, i in enumerate(order):
        newest = rank == len(order) - 1
        instruments = cast("Mapping[str, Mapping[str, float]]", docs[i]["instruments"])
        for code, band in instruments.items():
            history = series.get(code, _NO_RECORD)
            known = history if newest else history[history.index < created[rank + 1]]
            recorded = len(known) > 0
            # no record is position 0, as pysystemtrade reads it
            position = float(known.iloc[-1]) if recorded else 0.0
            lower, upper = float(band["lower"]), float(band["upper"])
            if lower <= position <= upper:
                status = "inside"
            elif newest and (not recorded or known.index[-1] <= created[rank]):
                status = "pending"  # an order is expected
            else:
                status = "break"
            rows.append(
                {
                    "created_utc": stamps[i],
                    "instrument": code,
                    "lower": lower,
                    "upper": upper,
                    "optimal": float(band["optimal"]),
                    "position": position,
                    "recorded": recorded,
                    "status": status,
                }
            )
    return pd.DataFrame(rows, columns=COLUMNS)


def _cell(value: object) -> str:
    if isinstance(value, float):
        return "none" if math.isnan(value) else f"{value:.10g}"
    return str(value).replace("|", "\\|")


def store_strategies(store: Path) -> dict[str, list[str]]:
    """Each strategy with a position file in the store and its instrument codes.

    Read from the identifiers ``<strategy> <code>`` in ``strategy_positions/``;
    ``KeyError`` when the store has no such collection.

    AFTS: new
    PST: sysdata.parquet.parquet_historic_strategy_positions.parquetStrategyPositionData
    """
    folder = Path(store) / STRATEGY_POSITIONS
    if not folder.is_dir():
        raise MissingDataError(
            f"{folder}: the store has no {STRATEGY_POSITIONS} collection"
        )
    found: dict[str, list[str]] = {}
    for path in sorted(folder.glob("*.parquet")):
        strategy, _, code = path.stem.rpartition(" ")
        if strategy:
            found.setdefault(strategy, []).append(code)
    return found


def report_markdown(
    frame: pd.DataFrame,
    strategy: str,
    *,
    time_zone: str,
    held_unlisted: Mapping[str, float] | None = None,
    skipped_partial: Sequence[str] = (),
) -> str:
    """The reconciliation as a Markdown table, the zone used and a one-line count.

    The count line gives breaks first, then pending and inside out of all rows, then
    ``no record``: the rows whose position 0 is pysystemtrade's reading of no
    record (``recorded`` False), which also flags a mistyped identifier. A footer
    ``Held with no targets file:`` lists ``held_unlisted`` (instrument and its
    latest non-zero position) when given; ``skipped_partial`` names the
    ``*.partial.json`` files (failed hook runs) left out of the table.

    AFTS: new
    """
    counts = frame["status"].value_counts()
    unrecorded = int((~frame["recorded"].astype(bool)).sum())
    summary = (
        f"Breaks: {counts.get('break', 0)} | pending: {counts.get('pending', 0)} | "
        f"inside: {counts.get('inside', 0)} (of {len(frame)} rows) | "
        f"no record: {unrecorded}"
    )
    lines = [
        f"# Reconciliation: {_cell(strategy)}",
        "",
        summary,
        "",
        f"Time zone of pysystemtrade's time stamps: {_cell(time_zone)}",
        "",
        "| " + " | ".join(COLUMNS) + " |",
        "|" + "|".join("---" for _ in COLUMNS) + "|",
    ]
    for record in frame.itertuples(index=False):
        lines.append("| " + " | ".join(_cell(v) for v in record) + " |")
    if held_unlisted:
        held = ", ".join(f"{_cell(c)} {_cell(v)}" for c, v in held_unlisted.items())
        lines += ["", f"Held with no targets file: {held}"]
    if skipped_partial:
        names = ", ".join(_cell(n) for n in skipped_partial)
        lines += ["", f"Skipped partial targets files (failed hook runs): {names}"]
    return "\n".join(lines) + "\n"


def run_reconciliation(
    store: Path, targets: Path, strategy: str, timezone: str | None
) -> str:
    """The Markdown report of ``afts3 pst reconcile``; nothing is written.

    Reads every targets ``*.json`` file in the folder ``targets`` (a failed hook run's
    ``*.partial.json`` copy is skipped and named in the report) and the strategy's
    recorded positions in ``store``. ``timezone`` is the IANA zone of pysystemtrade's
    time stamps, ``None`` for this machine's. ``ValueError`` for an unknown zone, an
    invalid targets file, a folder without one or with more than one strategy config,
    and a strategy the store does not know while it knows others;
    ``MissingDataError`` for a store without strategy positions.

    AFTS: new
    """
    tz = None if timezone is None else _zone(timezone)
    docs, skipped = _read_targets_folder(Path(targets))
    codes = sorted({code for doc in docs for code in doc["instruments"]})
    present = store_strategies(store)
    if present and strategy not in present:
        # a mistyped strategy must not read as every position 0; a store with
        # no strategy position at all (the first cycle) is not refused
        raise ValueError(
            f"the store holds strategy positions for {', '.join(sorted(present))} "
            f"but none for strategy {strategy!r}; check --strategy"
        )
    positions = strategy_positions(store, strategy, codes, missing_ok=True)
    frame = reconcile(docs, positions, tz=tz)
    listed = set(codes)
    held_codes = [c for c in present.get(strategy, []) if c not in listed]
    latest = strategy_positions(store, strategy, held_codes)
    held = {
        code: float(series.iloc[-1])
        for code, series in latest.items()
        if len(series) and series.iloc[-1] != 0
    }
    zone = timezone or f"machine local ({datetime.now().astimezone().tzname()})"
    return report_markdown(
        frame, strategy, time_zone=zone, held_unlisted=held, skipped_partial=skipped
    )


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:  # OSError: "America"
        raise ValueError(
            f"unknown time zone {name!r}; give an IANA name such as America/New_York"
        ) from exc


def _read_targets_folder(folder: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """The valid targets documents of one config, and the partial files skipped."""
    docs = []
    files_by_config: dict[str, list[str]] = {}
    skipped = []
    for path in sorted(folder.glob("*.json")):
        if path.name.endswith(".partial.json"):  # a failed hook run's copy
            skipped.append(path.name)
            continue
        try:
            doc = read_targets(path)
            validate_targets(doc)
        except ValueError as exc:
            raise ValueError(f"{path}: {exc}") from exc
        docs.append(doc)
        files_by_config.setdefault(doc["strategy_config"], []).append(path.name)
    if not docs:
        note = f" (skipped partial files: {', '.join(skipped)})" if skipped else ""
        raise ValueError(f"{folder} holds no targets *.json file{note}")
    if len(files_by_config) > 1:
        mixed = "; ".join(
            f"{config!r}: {', '.join(names)}"
            for config, names in sorted(files_by_config.items())
        )
        raise ValueError(
            f"{folder} mixes strategy configs ({mixed}); use one folder per config"
        )
    return docs, skipped
