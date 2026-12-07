"""The target-positions file ``afts3.targets/1``: schema, write, read, validate.

pysystemtrade's production hook runs ``afts3 pst positions``, validates this file and
trades it, so a file is only ever written whole and valid: a failing write leaves
no file and no temporary file. The file names the code and the data that produced it.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import uuid
from collections.abc import Mapping
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from afts3.backtest.targets import TargetPositions
from afts3.integrations.pysystemtrade import _REPO_ROOT
from afts3.integrations.pysystemtrade.runner import PstError

TARGETS_SCHEMA = "afts3.targets/1"
BASE_CURRENCY = "USD"

_TOP_KEYS = (
    "schema",
    "strategy_config",
    "config_sha256",
    "afts3_commit",
    "pysystemtrade_commit",
    "created_utc",
    "capital",
    "base_currency",
    "instruments",
)
_STRING_KEYS = ("strategy_config", "afts3_commit", "pysystemtrade_commit")
_INSTRUMENT_NUMBERS = ("price", "optimal", "lower", "upper")
_GIT_LOCATION_VARIABLES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


def afts3_commit(root: Path | None = None) -> str:
    """HEAD of the AFTS3 checkout, suffixed ``-dirty`` when the tree has changes.

    Changes are any line of ``git status --porcelain``, untracked files included.
    Raises ``PstError`` unless ``root`` (default: this repository) is the top level
    of a git checkout, so an installed copy never writes an unknown commit.

    AFTS: new
    """
    root = Path(_REPO_ROOT if root is None else root).resolve()

    # a caller's GIT_DIR, GIT_WORK_TREE or GIT_INDEX_FILE would point git elsewhere
    env = {k: v for k, v in os.environ.items() if k not in _GIT_LOCATION_VARIABLES}

    def git(*args: str) -> str:
        try:
            done = subprocess.run(
                ["git", "--no-optional-locks", *args],
                cwd=root,
                capture_output=True,
                text=True,
                check=True,
                env=env,
            )
        except (OSError, subprocess.CalledProcessError) as exc:
            raise PstError(
                f"AFTS3 at {root} is not a git checkout, so the targets file cannot "
                f"name its commit: {exc}"
            ) from exc
        return done.stdout.strip()

    top = git("rev-parse", "--show-toplevel")
    if Path(top).resolve() != root:
        raise PstError(
            f"AFTS3 at {root} is not the top of a git checkout (git says {top}), "
            "so the targets file cannot name its commit"
        )
    head = git("rev-parse", "HEAD")
    return head + "-dirty" if git("status", "--porcelain") else head


def _utc_stamp(created_utc: datetime) -> str:
    if created_utc.tzinfo is None or created_utc.utcoffset() is None:
        raise ValueError("created_utc must be timezone-aware")
    return created_utc.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _float(value: object, name: str) -> float:
    """``value`` as a float; a bool or non-number is a ``ValueError`` naming it.

    Python and numpy integers and floats are numbers (``numpy.bool_`` is not).
    """
    if isinstance(value, bool) or not isinstance(
        value, int | float | np.integer | np.floating
    ):
        raise ValueError(f"{name} must be a number, got {value!r}")
    try:
        return float(value)
    except OverflowError:
        raise ValueError(f"{name} is too large for a float: {value!r}") from None


def _day(value: object, name: str) -> str:
    """``value`` as ``YYYY-MM-DD``: a ``pd.Timestamp`` or a plain ``date``.

    A ``datetime.datetime`` that is not a ``pd.Timestamp`` is refused (its time of
    day would be dropped silently).
    """
    if isinstance(value, pd.Timestamp):
        if pd.isna(value):
            raise ValueError(f"{name} must be a date, got {value!r}")
        return value.strftime("%Y-%m-%d")
    if isinstance(value, date) and not isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    raise ValueError(f"{name} must be a date, got {value!r}")


def _document(
    targets: TargetPositions,
    strategy_config: str,
    config_sha256: str,
    afts3_commit: str,
    pysystemtrade_commit: str,
    created_utc: datetime,
) -> dict[str, Any]:
    return {
        "schema": TARGETS_SCHEMA,
        "strategy_config": strategy_config,
        "config_sha256": config_sha256,
        "afts3_commit": afts3_commit,
        "pysystemtrade_commit": pysystemtrade_commit,
        "created_utc": _utc_stamp(created_utc),
        "capital": _float(targets.capital, "capital"),
        "base_currency": BASE_CURRENCY,
        "instruments": {
            code: {
                "price_date": _day(target.price_date, f"{code}: price_date"),
                "price": _float(target.price, f"{code}: price"),
                "optimal": _float(target.optimal, f"{code}: optimal"),
                "lower": _float(target.lower, f"{code}: lower"),
                "upper": _float(target.upper, f"{code}: upper"),
            }
            for code, target in targets.targets.items()
        },
    }


def write_targets(
    path: Path,
    targets: TargetPositions,
    *,
    strategy_config: str,
    config_sha256: str,
    afts3_commit: str,
    pysystemtrade_commit: str,
    created_utc: datetime,
) -> None:
    """Write the S§6.5 JSON to ``path``, atomically.

    The document is built and validated (``validate_targets``) and serialised with
    ``allow_nan=False`` before any file is created; it goes to a temporary file in
    the same folder (created if missing), is flushed to disk and renamed over
    ``path``, and the folder entry is flushed too (where the platform allows). Any
    error removes the temporary file and leaves ``path`` as it was, and removes the
    folder it created if that is still empty
    (a folder that existed before is never removed).
    ``created_utc`` must be timezone-aware; it is written in UTC to the second.

    AFTS: new
    """
    path = Path(path)
    doc = _document(
        targets,
        strategy_config,
        config_sha256,
        afts3_commit,
        pysystemtrade_commit,
        created_utc,
    )
    validate_targets(doc)
    text = json.dumps(doc, indent=2, allow_nan=False) + "\n"
    created = _missing_folders(path.parent)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_name = str(path.parent / f".{path.name}.{uuid.uuid4().hex}.tmp")
    # mode 0o666 minus the umask, as a normal file write (mkstemp would give 0o600)
    try:
        descriptor = os.open(temp_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
        try:
            handle = os.fdopen(descriptor, "w", encoding="utf-8")
        except BaseException:
            os.close(descriptor)  # the handle would have owned it; nothing does now
            raise
        with handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        for folder in created:  # deepest first; only an empty one goes
            try:
                folder.rmdir()
            except OSError:
                break
        raise
    _fsync_folder(path.parent)


def _missing_folders(folder: Path) -> list[Path]:
    """The folders ``mkdir(parents=True)`` would create, deepest first."""
    missing = []
    for candidate in (folder, *folder.parents):
        if candidate.exists():
            break
        missing.append(candidate)
    return missing


def _fsync_folder(folder: Path) -> None:
    """Flush the folder entry of the renamed file (POSIX); skipped if it cannot open."""
    try:
        descriptor = os.open(folder, os.O_RDONLY)
    except OSError:
        return  # a platform that cannot open a directory
    try:
        os.fsync(descriptor)
    except OSError:
        pass  # the rename happened; a failed flush must not fail the write
    finally:
        os.close(descriptor)


def _refuse_constant(name: str) -> object:
    raise ValueError(f"the file holds the non-finite number {name}")


def read_targets(path: Path) -> dict[str, Any]:
    """Read a targets file as a dict; ``ValueError`` on bad JSON, NaN or infinity.

    The content is not validated: call ``validate_targets``.

    AFTS: new
    """
    try:
        doc = json.loads(
            Path(path).read_text(encoding="utf-8"), parse_constant=_refuse_constant
        )
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(doc, dict):
        raise ValueError(f"{path}: the top level must be a mapping")
    return doc


def _number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"{name} must be a number, got {value!r}")
    try:
        finite = math.isfinite(value)
        number = float(value)
    except OverflowError:
        raise ValueError(f"{name} is too large for a float") from None
    if not finite:
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a non-empty string, got {value!r}")
    return value


def validate_targets(doc: Mapping[str, object]) -> None:
    """Raise ``ValueError`` naming the field unless ``doc`` is a valid targets file.

    Checks: the schema id; every required key; non-empty strings; ``config_sha256`` is
    64 lowercase hex digits; ``created_utc`` is ``YYYY-MM-DDTHH:MM:SSZ``;
    ``base_currency`` is ``"USD"``; ``capital`` finite; at least one instrument;
    per instrument an ISO ``price_date`` (``YYYY-MM-DD``), finite ``price``,
    ``optimal``, ``lower``, ``upper`` and ``lower <= upper``.

    AFTS: new
    """
    if not isinstance(doc, Mapping):
        raise ValueError(
            f"the targets file must be a mapping, got {type(doc).__name__}"
        )
    for key in _TOP_KEYS:
        if key not in doc:
            raise ValueError(f"missing key {key!r}")
    if doc["schema"] != TARGETS_SCHEMA:
        raise ValueError(f"schema must be {TARGETS_SCHEMA!r}, got {doc['schema']!r}")
    for key in _STRING_KEYS:
        _text(doc[key], key)
    sha = _text(doc["config_sha256"], "config_sha256")
    if not _SHA256.fullmatch(sha):
        raise ValueError(f"config_sha256 must be 64 hex digits, got {sha!r}")
    stamp = _text(doc["created_utc"], "created_utc")
    try:
        if not _STAMP.fullmatch(stamp):
            raise ValueError(stamp)
        datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise ValueError(
            f"created_utc must be UTC like 2026-12-05T21:05:12Z, got {stamp!r}"
        ) from None
    _number(doc["capital"], "capital")
    if doc["base_currency"] != BASE_CURRENCY:
        raise ValueError(
            f"base_currency must be {BASE_CURRENCY!r}, got {doc['base_currency']!r}"
        )
    instruments = doc["instruments"]
    if not isinstance(instruments, Mapping) or not instruments:
        raise ValueError("instruments must be a non-empty mapping")
    for code, entry in instruments.items():
        where = f"instruments[{code!r}]"
        if not isinstance(entry, Mapping):
            raise ValueError(f"{where} must be a mapping, got {entry!r}")
        for key in ("price_date", *_INSTRUMENT_NUMBERS):
            if key not in entry:
                raise ValueError(f"{where}: missing field {key!r}")
        day = entry["price_date"]
        try:
            if not isinstance(day, str) or not _DATE.fullmatch(day):
                raise ValueError(day)
            date.fromisoformat(day)
        except ValueError:
            raise ValueError(
                f"{where}: price_date must be YYYY-MM-DD, got {day!r}"
            ) from None
        values = {
            key: _number(entry[key], f"{where}: {key}") for key in _INSTRUMENT_NUMBERS
        }
        if values["lower"] > values["upper"]:
            raise ValueError(
                f"{where}: lower {values['lower']} is above upper {values['upper']}"
            )
