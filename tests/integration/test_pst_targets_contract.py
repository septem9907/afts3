"""The targets file AFTS3 writes against pysystemtrade's own checker, and back.

``write_targets`` and the fork's ``afts3_bridge.targets`` each hold their own copy of
the rules. A file from the writer must pass the bridge's checker; a file damaged in one
field must be refused by AFTS3's reader and validator and by the bridge, each message
naming that field.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest

from afts3.backtest.targets import InstrumentTarget, TargetPositions
from afts3.integrations.pysystemtrade.runner import run_driver
from afts3.integrations.pysystemtrade.targets_file import (
    read_targets,
    validate_targets,
    write_targets,
)

pytestmark = pytest.mark.pysystemtrade

CODES = ["AAA", "BBB"]
PRICE_DATE = "2026-12-18"
DATES = json.dumps({code: PRICE_DATE for code in CODES})
SHA = "a" * 64


def _targets() -> TargetPositions:
    return TargetPositions(
        capital=500_000.0,
        targets={
            code: InstrumentTarget(
                price_date=pd.Timestamp(PRICE_DATE),
                price=4500.25 + index,
                optimal=3.4,
                lower=2.9,
                upper=3.9,
            )
            for index, code in enumerate(CODES)
        },
    )


@pytest.fixture(scope="module")
def good(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("targets") / "good.json"
    write_targets(
        path,
        _targets(),
        strategy_config="examples/configs/x.yaml",
        config_sha256=SHA,
        afts3_commit="0" * 40,
        pysystemtrade_commit="1" * 40,
        created_utc=datetime(2026, 12, 19, 8, 30, tzinfo=UTC),
    )
    return path


def _bridge(path: Path) -> dict:
    out = run_driver(
        "validate_targets.py",
        ["--file", str(path), "--instruments", ",".join(CODES), "--dates", DATES],
    )
    lines = out.strip().splitlines()
    assert len(lines) == 1, out
    return json.loads(lines[-1])


def _damage(good: Path, tmp_path: Path, change) -> tuple[Path, str]:
    """A copy of the good file with one change; ``change`` edits the parsed document."""
    doc = json.loads(good.read_text())
    change(doc)
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(doc, indent=2))  # allow_nan: writes the token NaN
    assert path.read_text() != good.read_text(), "the change was not applied"
    return path, path.read_text()


def _set(code: str, field: str, value: object):
    def change(doc: dict) -> None:
        doc["instruments"][code][field] = value

    return change


def _swap_bounds(doc: dict) -> None:
    entry = doc["instruments"]["AAA"]
    entry["lower"], entry["upper"] = entry["upper"], entry["lower"]


def _top(key: str, value: object):
    def change(doc: dict) -> None:
        doc[key] = value

    return change


def _drop(key: str):
    def change(doc: dict) -> None:
        del doc[key]

    return change


# name, edit, the field both messages must name
CASES = {
    "wrong_schema_id": (_top("schema", "afts3.targets/2"), "schema"),
    "missing_key": (_drop("capital"), "capital"),
    "lower_above_upper": (_swap_bounds, "lower"),
    "nan_price": (_set("AAA", "price", float("nan")), "price"),
    "boolean_for_number": (_set("AAA", "optimal", True), "optimal"),
    "price_date_not_iso": (_set("AAA", "price_date", "18/12/2026"), "price_date"),
    "base_currency_not_usd": (_top("base_currency", "EUR"), "base_currency"),
    "no_instruments": (_top("instruments", {}), "instruments"),
}


def test_bridge_accepts_the_file_write_targets_wrote(good):
    verdict = _bridge(good)
    assert verdict == {"ok": True, "problem": None}


def test_bridge_refuses_a_file_whose_price_date_is_not_the_latest(good, tmp_path):
    """The driver reports a refusal as ``ok: false``, so the cases below can fail."""
    path, _ = _damage(good, tmp_path, _set("AAA", "price_date", "2026-12-17"))
    verdict = _bridge(path)
    assert verdict["ok"] is False
    assert "AAA" in verdict["problem"] and "price_date" in verdict["problem"]


@pytest.mark.parametrize("case", sorted(CASES))
def test_both_sides_refuse_the_damaged_file_naming_the_field(good, tmp_path, case):
    change, field = CASES[case]
    path, text = _damage(good, tmp_path, change)
    if case == "nan_price":
        assert "NaN" in text  # the token itself, not a quoted string

    # AFTS3: the reader, then the validator on the parsed document
    try:
        doc = read_targets(path)
        validate_targets(doc)
    except ValueError as exc:
        afts3_problem = str(exc)
    else:
        pytest.fail(f"AFTS3 accepted the {case} file")
    if case == "nan_price":
        # the reader refuses the token without naming the field; the validator, given
        # the parsed document, names it
        assert "NaN" in afts3_problem
        with pytest.raises(ValueError, match=field):
            validate_targets(json.loads(text))
    else:
        assert field in afts3_problem, afts3_problem

    # the bridge, on the same bytes
    verdict = _bridge(path)
    assert verdict["ok"] is False, f"the bridge accepted the {case} file"
    assert field in verdict["problem"], verdict["problem"]
