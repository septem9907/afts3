"""Helper for regression tests: load a golden-master fixture by recipe number."""

from collections.abc import Collection, Mapping
from pathlib import Path

import pandas as pd
from tools.golden.fixture_io import GoldenFixture, read_fixture

GOLDEN_ROOT = Path(__file__).resolve().parent / "fixtures" / "golden"


def load_golden(recipe: str) -> GoldenFixture:
    return read_fixture(GOLDEN_ROOT, str(recipe))


def assert_matches_golden(
    result,
    golden: GoldenFixture,
    skip_stats: Collection[str | tuple[str, str]] = frozenset(),
    unpriced_rows_ok: Mapping[str, pd.Index] | None = None,
    rtol: float = 1e-9,
    atol: float = 1e-9,
) -> None:
    """Assert a ``ChapterResult`` reproduces a golden master.

    Every golden output must exist in ``result.outputs`` and match on the
    golden's index (string columns compare exactly, numeric ones with
    ``rtol``/``atol``); every golden stat except ``skip_stats`` must match.
    ``atol`` is a floor for values near zero: the fixtures were generated on macOS
    (arm64), and Linux x86-64 (CI) differs by a few 1e-12 on near-zero forecasts and
    positions (recipes 7, 8, 23 and 29), above the earlier 1e-12 floor.
    ``unpriced_rows_ok`` maps an output name (a buffered position) to its instrument's
    price index. For those outputs a row is not compared only if its date is absent
    from the price index and the result is NaN there; a NaN on a priced date still
    fails. NOTE-011: the original buffers over the union of the forecast's and the
    average position's dates, so it holds a position on dates without a price (0
    before the first price) where the port, which buffers over the instrument's own
    dates, has NaN (chapters 18 and 19). The P&L outputs pin the holdings.
    """
    import numpy as np

    unpriced_rows_ok = unpriced_rows_ok or {}
    for name in golden.names():
        assert name in result.outputs, f"missing output {name!r}"
        actual, expected = result.outputs[name], golden.frame(name)
        if isinstance(actual, pd.Series):
            actual = actual.to_frame("value")
        assert list(expected.columns) == list(actual.columns) or (
            expected.shape[1] == 1 and actual.shape[1] == 1
        ), f"{name}: columns differ"
        missing = expected.index.difference(actual.index)
        assert missing.empty, (
            f"{name}: {len(missing)} golden dates missing from result, "
            f"e.g. {list(missing[:5])}"
        )
        extra = actual.loc[actual.index.difference(expected.index)]
        spurious = extra[extra.notna().any(axis=1)]
        assert spurious.empty, (
            f"{name}: {len(spurious)} non-NaN rows outside the golden index, "
            f"e.g. {spurious.head(5).to_dict()}"
        )
        actual = actual.reindex(expected.index)
        expected = expected.set_axis(actual.columns, axis=1)
        if name in unpriced_rows_ok:
            unpriced = ~actual.index.isin(unpriced_rows_ok[name])
            skip = actual.isna().to_numpy() & unpriced[:, None]
            actual = actual.where(~skip, expected)
        text = [
            c
            for c in expected.columns
            if not pd.api.types.is_numeric_dtype(expected[c])
        ]
        numeric = [c for c in expected.columns if c not in text]
        for column in text:
            assert actual[column].astype(object).tolist() == (
                expected[column].astype(object).tolist()
            ), f"{name}: column {column!r} differs"
        pd.testing.assert_frame_equal(
            actual[numeric].astype(float),
            expected[numeric].astype(float),
            check_freq=False,
            check_names=False,
            rtol=rtol,
            atol=atol,
            obj=name,
        )
    for group, stats in golden.stats.items():
        assert group in result.stats, f"missing stats group {group!r}"
        for key, expected_value in stats.items():
            if key in skip_stats or (group, key) in skip_stats:
                continue
            actual_value = result.stats[group][key]
            assert np.isclose(
                actual_value, expected_value, rtol=rtol, atol=atol, equal_nan=True
            ), f"{group}.{key}: {actual_value} != {expected_value}"
