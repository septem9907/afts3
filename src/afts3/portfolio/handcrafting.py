"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Handcrafted portfolio weights by recursive clustering (chapter 4).
"""  # noqa: E501

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import pdist

_CUTOFF_EPSILON = 0.000001


class _TooManyClustersError(Exception):
    """Clustering produced more than two clusters."""


def arbitrary_split(names: list[str]) -> list[list[str]]:
    """Split names alternately into two lists (cluster ids ``(i % 2) + 1``).

    AFTS: ch4 · original: chapter4_handcrafting.arbitrary_split_for_asset_length
    """
    return [list(names[0::2]), list(names[1::2])]


def _cluster_ids(values: np.ndarray) -> list[int]:
    d = pdist(values)
    linked = linkage(d, method="complete")
    cutoff = linked[len(values) - 2][2] - _CUTOFF_EPSILON
    ids = [int(i) for i in fcluster(linked, cutoff, "distance")]
    if max(ids) > 2:
        raise _TooManyClustersError
    return ids


def cluster_in_two(corr: pd.DataFrame) -> list[list[str]]:
    """Cluster a correlation matrix into two groups of asset names.

    Uses complete-linkage clustering on the Euclidean distance between
    correlation-matrix rows. Falls back to ``arbitrary_split`` when more than
    two clusters result or scipy raises ``ValueError`` (e.g. NaN/inf input).
    Cluster ids are taken ascending; names keep ``corr.columns`` order.

    BUG-014: the original called ``sch.distance.pdist``, which modern scipy no
    longer exposes, inside a bare ``except:`` that silently fell back to the
    arbitrary split (so equal weights). This port uses
    ``scipy.spatial.distance.pdist`` and catches only the expected errors.

    AFTS: ch4 · original: chapter4_handcrafting.cluster_correlation_matrix
    """
    names = [str(c) for c in corr.columns]
    try:
        ids = _cluster_ids(corr.to_numpy(dtype=float))
    except (ValueError, _TooManyClustersError):
        return arbitrary_split(names)
    return [
        [n for n, i in zip(names, ids, strict=True) if i == k] for k in sorted(set(ids))
    ]


def handcraft_weights(
    corr: pd.DataFrame, trace: list[list[list[str]]] | None = None
) -> pd.Series:
    """Handcrafted weights: recursive two-way clustering, half to each side.

    One or two assets get equal weights. Each split is appended to ``trace``
    (depth-first: the split, then the first, then the second sub-portfolio).

    AFTS: ch4 · original: chapter4_handcrafting.handcraftPortfolio.weights
    """
    names = list(corr.columns)
    if len(names) <= 2:
        return pd.Series(1.0 / len(names), index=names, dtype=float)
    clusters = cluster_in_two(corr)
    if trace is not None:
        trace.append(clusters)
    parts = [
        handcraft_weights(corr.loc[group, group], trace=trace) / len(clusters)
        for group in clusters
    ]
    return pd.concat(parts).reindex(names)
