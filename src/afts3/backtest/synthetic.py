"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Synthetic relative-value instruments (spreads and triplets): weighted sums of the
components' prices and carry, as ``chapter28.transform_into_RV_prices`` builds them.
Pure functions: plain series, frames and ``Instrument`` records, no repository.
"""  # noqa: E501

import math
from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd

from afts3.forecasts.rules.carry import contract_year_fraction
from afts3.instruments import Instrument
from afts3.timeseries import align_to_index

_CARRY_COLUMNS = ("price", "carry")
_CONTRACT_COLUMNS = ("price_contract", "carry_contract")


def _check_definition(code: str, codes: Sequence[str], ratios: Sequence[float]) -> None:
    if len(codes) < 2:
        raise ValueError(
            f"synthetic {code!r} needs at least two components, got {len(codes)}"
        )
    repeated = sorted({c for c in codes if list(codes).count(c) > 1})
    if repeated:
        raise ValueError(f"synthetic {code!r} repeats component(s) {repeated}")
    for c, r in zip(codes, ratios, strict=True):
        if not math.isfinite(r) or r == 0:
            raise ValueError(
                f"synthetic {code!r}: ratio of {c!r} must be finite and non-zero, "
                f"got {r!r}"
            )


def _split(
    code: str, components: Sequence[tuple[str, object]]
) -> tuple[list[str], list[float]]:
    ratios = []
    for name, ratio in components:
        try:
            ratios.append(float(ratio))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            raise ValueError(
                f"synthetic {code!r}: ratio of {name!r} must be a number, "
                f"got {ratio!r}"
            ) from None
    return [name for name, _ in components], ratios


def _check_index(code: str, name: str, index: pd.Index, what: str) -> None:
    if not index.is_unique or not index.is_monotonic_increasing:
        raise ValueError(
            f"synthetic {code!r}: {what} of {name!r} must have a sorted, "
            "duplicate-free index"
        )


def _check_finite(code: str, name: str, series: pd.Series, what: str) -> None:
    bad = np.isinf(series.to_numpy(dtype=float, na_value=np.nan))
    if bad.any():
        date = series.index[int(np.argmax(bad))]
        raise ValueError(
            f"synthetic {code!r}: {what} of {name!r} is infinite on {date}"
        )


def _fetch(
    code: str, mapping: Mapping[str, object], name: str, what: str
) -> pd.Series | pd.DataFrame:
    if name not in mapping:
        raise ValueError(f"synthetic {code!r}: component {name!r} has no {what}")
    return mapping[name]  # type: ignore[return-value]


def _weighted_sum(legs: Sequence[pd.Series], ratios: Sequence[float]) -> pd.Series:
    """Sum of ratio x leg on the union of dates; NaN where any leg is missing."""
    frame = pd.concat(
        [s * r for s, r in zip(legs, ratios, strict=True)], axis=1, sort=True
    )
    return frame.sum(axis=1, skipna=False).dropna()


def _span(s: pd.Series) -> str:
    s = s.dropna()
    return f"{s.index[0]}..{s.index[-1]}" if len(s) else "no data"


def synthetic_prices(
    adjusted: Mapping[str, pd.Series],
    current: Mapping[str, pd.Series],
    components: Sequence[tuple[str, float]],
    start: pd.Timestamp | None = None,
    *,
    code: str = "synthetic",
) -> pd.DataFrame:
    """Weighted sum of component prices as columns ``adjusted`` and ``current``.

    ``components`` are ``(code, ratio)`` pairs, base first; ratios are in price
    points. ``adjusted`` is the sum of ratio x adjusted price from ``start`` on,
    kept only on dates where every component has a price (no component is
    forward-filled into the sum). ``current`` is the same sum over all dates (it
    is not cut at ``start``), incomplete dates dropped, then aligned onto the
    adjusted index with a forward fill. Prices at or below zero are allowed.
    ``ValueError`` (naming ``code`` and the component or date) for fewer than two
    components, a repeated code, a zero or non-finite ratio, a component missing
    from the mappings, an unsorted or duplicated index, an infinite price, no
    common date, only one common date, a constant adjusted price (legs that
    cancel to within rounding), or a current price with no common date at all
    (all-NaN current).

    AFTS: ch28 · original: chapter28.transform_into_RV_prices
    """
    codes, ratios = _split(code, components)
    _check_definition(code, codes, ratios)
    adj_full, adj_legs, cur_legs = [], [], []
    for name in codes:
        adj = _fetch(code, adjusted, name, "adjusted price")
        cur = _fetch(code, current, name, "current price")
        for s, what in ((adj, "adjusted price"), (cur, "current price")):
            _check_index(code, name, s.index, what)
            _check_finite(code, name, s, what)
        adj_full.append(adj)
        adj_legs.append(adj if start is None else adj.loc[start:])
        cur_legs.append(cur)
    new_adj = _weighted_sum(adj_legs, ratios)
    if new_adj.empty:
        spans = "; ".join(
            f"{n}: {_span(s)}" for n, s in zip(codes, adj_full, strict=True)
        )
        where = "" if start is None else f"start {start}; "
        raise ValueError(
            f"synthetic {code!r}: components have no common date with a price "
            f"({where}{spans})"
        )
    if len(new_adj) < 2:
        raise ValueError(
            f"synthetic {code!r}: only one common date ({new_adj.index[0]}); "
            "at least two are needed to price and estimate volatility"
        )
    scale = max(
        abs(r) * float(np.abs(leg.loc[new_adj.index]).max())
        for r, leg in zip(ratios, adj_legs, strict=True)
    )
    if np.ptp(new_adj.to_numpy()) <= 1e-9 * scale:
        raise ValueError(
            f"synthetic {code!r}: adjusted price is constant ({new_adj.iloc[0]}); "
            "the legs cancel"
        )
    new_cur = align_to_index(_weighted_sum(cur_legs, ratios), new_adj.index)
    if new_cur.isna().all():
        spans = "; ".join(
            f"{n}: {_span(s)}" for n, s in zip(codes, cur_legs, strict=True)
        )
        raise ValueError(
            f"synthetic {code!r}: components have no common date with a current "
            f"price ({spans})"
        )
    return pd.DataFrame({"adjusted": new_adj, "current": new_cur})


def _spacing(frame: pd.DataFrame, rows: pd.Index) -> pd.Series:
    """Years from the price contract to the carry contract on ``rows``."""
    f = frame.reindex(rows)
    return contract_year_fraction(f["carry_contract"]) - contract_year_fraction(
        f["price_contract"]
    )


def _check_same_spacing(
    code: str,
    codes: Sequence[str],
    frames: Sequence[pd.DataFrame],
    rows: pd.Index,
) -> None:
    """Raise if a leg's contract spacing differs from the base's on a complete row.

    The summed ``price - carry`` is annualised once with the base's spacing
    (NOTE-028), which is right only when every leg has that spacing. A leg
    without a contract date on such a row raises a separate, explicit error.
    """
    base = _spacing(frames[0], rows)
    for name, frame in zip(codes[1:], frames[1:], strict=True):
        leg = _spacing(frame, rows)
        if leg.isna().any():
            first = rows[leg.isna().to_numpy()][0]
            raise ValueError(
                f"synthetic {code!r}: contract date of {name!r} is missing on "
                f"{str(first)[:10]}, a row where every leg has a price and a "
                "carry; every leg needs both contract dates on such a row "
                "(NOTE-028)"
            )
        differs = ~np.isclose(leg, base, rtol=0, atol=1e-9)
        if differs.any():
            first = rows[differs][0]
            raise ValueError(
                f"synthetic {code!r}: contract spacing of {name!r} differs from "
                f"the base {codes[0]!r} on {str(first)[:10]} "
                f"({leg.loc[first]:.4f} against {base.loc[first]:.4f} years); "
                "the summed carry is annualised with the base's spacing, so every "
                "leg needs the same spacing (NOTE-028)"
            )


def synthetic_carry(
    carry: Mapping[str, pd.DataFrame],
    components: Sequence[tuple[str, float]],
    index: pd.Index,
    *,
    code: str = "synthetic",
) -> pd.DataFrame:
    """Weighted sum of component carry frames, aligned onto ``index``.

    Columns ``price`` and ``carry`` are the sums of ratio x each component's
    column; ``price_contract`` and ``carry_contract`` (``Int64``) are the base's
    (first component's). A row exists on the union of the components' carry dates
    only if every component has ``price`` and ``carry`` and the base has both
    contracts; incomplete rows are dropped and the last complete row is carried
    forward onto ``index`` (NaN / ``<NA>`` before the first complete row).
    ``ValueError`` as for ``synthetic_prices`` (no complete row, an infinite
    price or carry, an unsorted or duplicated ``index`` or carry index), and when
    a leg's contract spacing (years from price to carry contract) differs from the
    base's on a complete row, because the summed carry is annualised once with the
    base's spacing (NOTE-028), or has no contract date on a complete row. Every
    leg therefore needs both contract columns, filled on every complete row.

    AFTS: ch28 · original: chapter28.transform_into_RV_prices
    """
    codes, ratios = _split(code, components)
    _check_definition(code, codes, ratios)
    if not index.is_unique or not index.is_monotonic_increasing:
        raise ValueError(
            f"synthetic {code!r}: carry target index must be sorted and "
            "duplicate-free"
        )
    frames = []
    for name in codes:
        df = _fetch(code, carry, name, "carry data")
        _check_index(code, name, df.index, "carry")
        needed = list(_CARRY_COLUMNS) + list(_CONTRACT_COLUMNS)
        for col in needed:
            if col not in df.columns:
                raise ValueError(
                    f"synthetic {code!r}: carry of {name!r} lacks column {col!r}"
                )
        for col in _CARRY_COLUMNS:
            _check_finite(code, name, df[col], f"carry column {col!r}")
        frames.append(df)
    base = frames[0]
    out = pd.DataFrame(
        {
            col: pd.concat(
                [f[col] * r for f, r in zip(frames, ratios, strict=True)],
                axis=1,
                sort=True,
            ).sum(axis=1, skipna=False)
            for col in _CARRY_COLUMNS
        }
    )
    for col in _CONTRACT_COLUMNS:
        try:
            contract = base[col].astype("Int64")
        except (TypeError, ValueError, OverflowError):
            raise ValueError(
                f"synthetic {code!r}: {col!r} of {codes[0]!r} must hold integer "
                "contract dates"
            ) from None
        out[col] = contract.reindex(out.index)
    out = out.dropna()
    if out.empty:
        spans = "; ".join(
            f"{n}: {_span(f['price'] + f['carry'])}"
            for n, f in zip(codes, frames, strict=True)
        )
        raise ValueError(
            f"synthetic {code!r}: components have no common carry row ({spans})"
        )
    _check_same_spacing(code, codes, frames, out.index)
    return pd.DataFrame({col: align_to_index(out[col], index) for col in out.columns})


def synthetic_instrument(
    code: str, components: Sequence[tuple[Instrument, float]]
) -> Instrument:
    """Instrument record of a synthetic: the base's metadata, no costs.

    Takes ``asset_class``, ``region``, ``currency``, ``multiplier`` and
    ``rolls_per_year`` from the base (first) component; ``description`` lists the
    ratios (``"Synthetic: -1 x US10 + 1.5 x US5"``). Every other field is
    ``None``: a base contract's costs, tick and snapshot do not describe the
    synthetic, so costs must come from the config. Ratios are price points and
    the synthetic contract has the base's multiplier, so one synthetic contract
    is ``ratio x M_base / M_i`` contracts of component i (chapter 29: 1.5 US2
    ratio is 0.75 US2 contracts). ``ValueError`` for a malformed definition or
    components with different or missing currencies.

    AFTS: ch28 · original: chapter28.transform_into_RV_prices (multiplier and
    currency of the base, ``chapter28.py:119-120``); NOTE-027
    """
    codes, ratios = _split(code, [(i.instrument_code, r) for i, r in components])
    _check_definition(code, codes, ratios)
    currencies = {i.currency for i, _ in components}
    if None in currencies or len(currencies) != 1:
        raise ValueError(
            f"synthetic {code!r}: components need one common, known currency, got "
            + ", ".join(f"{i.instrument_code}={i.currency}" for i, _ in components)
        )
    base = components[0][0]
    description = "Synthetic: " + " + ".join(
        f"{r:g} x {c}" for c, r in zip(codes, ratios, strict=True)
    )
    return Instrument(
        instrument_code=code,
        description=description,
        asset_class=base.asset_class,
        region=base.region,
        currency=base.currency,
        multiplier=base.multiplier,
        rolls_per_year=base.rolls_per_year,
    )
