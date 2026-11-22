import numpy as np
import pandas as pd
import pytest

from afts3.portfolio.handcrafting import (
    arbitrary_split,
    cluster_in_two,
    handcraft_weights,
)


def _corr(names, pairs):  # helper: identity plus given off-diagonals
    c = pd.DataFrame(np.eye(len(names)), index=names, columns=names)
    for (a, b), v in pairs.items():
        c.loc[a, b] = c.loc[b, a] = v
    return c


def test_two_assets_equal_weights():
    w = handcraft_weights(_corr(["A", "B"], {("A", "B"): 0.9}))
    assert w.to_dict() == {"A": 0.5, "B": 0.5}


def test_pair_plus_singleton():
    w = handcraft_weights(_corr(["A", "B", "C"], {("A", "B"): 0.9}))
    assert w.to_dict() == pytest.approx({"A": 0.25, "B": 0.25, "C": 0.5})


def test_two_pairs():
    c = _corr(list("ABCD"), {("A", "B"): 0.9, ("C", "D"): 0.9})
    assert handcraft_weights(c).to_dict() == pytest.approx(dict.fromkeys("ABCD", 0.25))


def test_arbitrary_split_three():
    assert arbitrary_split(["a", "b", "c"]) == [["a", "c"], ["b"]]


def test_trace_records_splits():
    trace = []
    c = _corr(list("ABCD"), {("A", "B"): 0.9, ("C", "D"): 0.9})
    handcraft_weights(c, trace=trace)
    assert trace[0] in ([["A", "B"], ["C", "D"]], [["C", "D"], ["A", "B"]])


def test_handcraft_degenerate_inputs():
    assert handcraft_weights(_corr(["A"], {})).to_dict() == {"A": 1.0}
    perfect = _corr(list("ABC"), {("A", "B"): 1.0, ("A", "C"): 1.0, ("B", "C"): 1.0})
    w = handcraft_weights(perfect)
    assert w.sum() == pytest.approx(1.0) and np.isfinite(w).all()


def test_cluster_in_two_nan_falls_back_to_arbitrary():
    c = _corr(list("ABC"), {("A", "B"): np.nan})
    assert cluster_in_two(c) == [["A", "C"], ["B"]]
