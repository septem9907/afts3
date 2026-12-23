"""AFTS3 data through pysystemtrade's own CSV and Parquet classes and back."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest

from afts3.backtest.engine import (
    build_universe,
    compute_forecasts,
    compute_positions,
    compute_returns,
    manage_positions,
    prepare_inputs,
    run_backtest,
)
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.integrations.pysystemtrade.export import export_csv
from afts3.integrations.pysystemtrade.repository import PstParquetRepository
from afts3.integrations.pysystemtrade.runner import run_driver
from afts3.integrations.pysystemtrade.store import write_store
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.pysystemtrade

CODES = ["SP500_micro", "US10", "GAS_US"]
CONFIG = REPO_ROOT / "examples" / "configs" / "ch11_trend_and_carry.yaml"
EXPECTED_CURRENT_DIFFERENCES = {"SP500_micro": 16, "US10": 9791, "GAS_US": 0}


@pytest.fixture(scope="module")
def local():
    return ParquetRepository()


@pytest.fixture(scope="module")
def driver_store(tmp_path_factory, local):
    base = tmp_path_factory.mktemp("roundtrip")
    csv_dir, store = base / "csv", base / "store"
    export_csv(local, CODES, csv_dir, currencies=["EUR"], costs=None)
    out = run_driver(
        "csv_to_store.py",
        [
            "--csv",
            str(csv_dir),
            "--store",
            str(store),
            "--instruments",
            ",".join(CODES),
            "--fx",
            "EUR",
        ],
    )
    written = json.loads(out.strip().splitlines()[-1])  # the log precedes it
    assert sorted(written["futures_adjusted_prices"]) == sorted(CODES)
    assert sorted(written["futures_multiple_prices"]) == sorted(CODES)
    assert written["spotfx_prices"] == ["EURUSD"]
    return store


@pytest.fixture(scope="module")
def pst(driver_store, local):
    return PstParquetRepository(driver_store, local=local)


@pytest.mark.parametrize("code", CODES)
def test_roundtrip_adjusted_and_fx_exact(pst, local, code):
    got = pst.daily_prices(code)["adjusted"]
    want = local.daily_prices(code)["adjusted"]
    pd.testing.assert_index_equal(got.index, want.index)
    pd.testing.assert_series_equal(
        got, want, check_names=False, check_exact=False, atol=1e-12, rtol=0
    )
    for currency in ("EUR",):
        pd.testing.assert_series_equal(
            pst.fx_rate(currency),
            local.fx_rate(currency),
            check_exact=False,
            atol=1e-12,
            rtol=0,
        )


@pytest.mark.parametrize("code", CODES)
def test_roundtrip_carry_exact(pst, local, code):
    got, want = pst.carry(code), local.carry(code)
    assert list(got.columns) == list(want.columns)
    pd.testing.assert_index_equal(got.index, want.index)
    pd.testing.assert_frame_equal(
        got, want, check_exact=False, atol=1e-12, rtol=0, check_dtype=True
    )
    for name in want.columns:
        if name.endswith("_contract"):
            assert got[name].dtype == "Int64"
            assert got[name].equals(want[name])
    if code == "US10":
        assert "forward" in got.columns
        assert got["forward"].notna().any()


@pytest.mark.parametrize("code", CODES)
def test_roundtrip_current_is_exported_price(pst, local, code, capsys):
    got = pst.daily_prices(code)["current"]
    daily = local.daily_prices(code)["current"]
    carry_price = local.carry(code)["price"]
    both = got.index.intersection(carry_price.index)
    pd.testing.assert_series_equal(
        got.loc[both],
        carry_price.loc[both],
        check_names=False,
        check_exact=False,
        atol=1e-12,
        rtol=0,
    )
    missing = got.index.difference(carry_price.index)
    assert got.loc[missing].isna().all()
    if code == "SP500_micro":
        assert len(missing) == 15
    close = ((got - daily).abs() <= 1e-12) & got.notna() & daily.notna()
    same = close | (got.isna() & daily.isna())
    with capsys.disabled():
        print(f"\n{code}: current differs on {int((~same).sum())} of {len(got)} dates")
    assert int((~same).sum()) == EXPECTED_CURRENT_DIFFERENCES[code]


def _layout(path: Path):
    frame = pd.read_parquet(path)
    return frame, pq.read_schema(path)


@pytest.mark.parametrize("code", CODES)
def test_store_layout_matches_write_store(driver_store, local, tmp_path, code):
    ours = tmp_path / "ours"
    write_store(local, CODES, ours, currencies=["EUR"])
    files = [
        f"{folder}/{name}.parquet"
        for folder, name in (
            ("futures_adjusted_prices", code),
            ("futures_multiple_prices", code),
            ("spotfx_prices", "EURUSD"),
        )
    ]
    for rel in files:
        want, want_schema = _layout(driver_store / rel)
        got, got_schema = _layout(ours / rel)
        assert list(got.columns) == list(want.columns), rel
        assert got.dtypes.to_dict() == want.dtypes.to_dict(), rel
        assert got.index.name == want.index.name, rel
        assert got.index.dtype == want.index.dtype, rel
        pd.testing.assert_frame_equal(got, want, check_exact=False, atol=1e-12, rtol=0)
        assert got_schema.equals(want_schema, check_metadata=False), rel
        got_meta, want_meta = got_schema.pandas_metadata, want_schema.pandas_metadata
        for meta in (got_meta, want_meta):  # library versions differ
            meta.pop("creator"), meta.pop("pandas_version")
        assert got_meta == want_meta, rel


def _first_input_difference(pst, local, codes) -> pd.Timestamp:
    """First date on which any of ``codes`` has different inputs on the two sides."""
    firsts = []
    for code in codes:
        a, b = pst.daily_prices(code), local.daily_prices(code)
        dates = a.index.union(b.index)
        a, b = a.reindex(dates), b.reindex(dates)
        bad = ~(((a - b).abs() <= 1e-12) | (a.isna() & b.isna())).all(axis=1)
        if bad.any():
            firsts.append(bad.idxmax())
    assert firsts, "the two repositories hold the same daily inputs"
    return min(firsts)


def _equal(got: pd.Series, want: pd.Series, rtol: float = 0) -> None:
    pd.testing.assert_series_equal(
        got, want, check_names=False, check_exact=False, atol=1e-12, rtol=rtol
    )


def _stages(config, repo):
    """Inputs, positions and traded positions from the public stages (no returns)."""
    inputs = prepare_inputs(config, repo)
    universe = build_universe(config, inputs)
    forecasts = compute_forecasts(config, inputs, universe)
    positions = compute_positions(config, inputs, forecasts)
    held = manage_positions(config, inputs, positions)
    return inputs, positions, held


def test_backtest_on_store_equals_backtest_on_files(pst, local):
    """Costs on: GAS_US everywhere, SP500_micro positions before the first difference.

    SP500_micro's returns are not compared with costs on: the store's last `current`
    is NaN, so the last volatility is NaN and NOTE-001 deflates every day's cost by
    it (see PST-002); `compute_returns` raises for it (NOTE-030), so positions come
    from the public stages and returns from `compute_returns` with GAS_US's inputs
    only. The costs-off test below covers SP500_micro's returns.
    """
    config = load_config(CONFIG)
    store_in, store_pos, store_held = _stages(config, pst)
    files_in, files_pos, files_held = _stages(config, local)
    store_ret = compute_returns(
        config, {"GAS_US": store_in["GAS_US"]}, {"GAS_US": store_held["GAS_US"]}
    )
    files_ret = compute_returns(
        config, {"GAS_US": files_in["GAS_US"]}, {"GAS_US": files_held["GAS_US"]}
    )

    first = _first_input_difference(pst, local, ["SP500_micro", "GAS_US"])
    assert first == pd.Timestamp("2022-09-09")
    before = first - pd.Timedelta(days=1)
    # positions reach hundreds of contracts: the CSV reader's last-digit noise
    # (1 ulp, 1e-16 relative) needs a relative term of 1e-12 there
    for got, want in ((store_pos, files_pos), (store_held, files_held)):
        pd.testing.assert_index_equal(got["GAS_US"].index, want["GAS_US"].index)
        _equal(got["GAS_US"], want["GAS_US"], 1e-12)  # every date
        pd.testing.assert_index_equal(
            got["SP500_micro"].index, want["SP500_micro"].index
        )
        _equal(got["SP500_micro"].loc[:before], want["SP500_micro"].loc[:before], 1e-12)
    pd.testing.assert_index_equal(store_ret["GAS_US"].index, files_ret["GAS_US"].index)
    _equal(store_ret["GAS_US"], files_ret["GAS_US"])  # every date


def test_backtest_without_costs_on_store_equals_files_before_first_difference(
    pst, local
):
    config = load_config(CONFIG).with_updates(costs_enabled=False)
    on_store, on_files = run_backtest(config, pst), run_backtest(config, local)
    before = pd.Timestamp("2022-09-09") - pd.Timedelta(days=1)
    _equal(
        on_store.instrument_returns.loc[:before, "SP500_micro"],
        on_files.instrument_returns.loc[:before, "SP500_micro"],
    )
    _equal(
        on_store.portfolio_returns.loc[:before],
        on_files.portfolio_returns.loc[:before],
    )


def test_costs_on_store_backtest_raises_for_sp500_micro(pst, local):
    """The store's `current` is NaN on SP500_micro's last 15 dates (PST-002).

    The last volatility is NaN and NOTE-001 deflates every cost by it, so the engine
    raises (NOTE-030) instead of returning an all-NaN instrument that
    `aggregate_returns` would drop. The same config on AFTS3's files runs.
    """
    config = load_config(CONFIG)
    with pytest.raises(ValueError, match="No finite cost for 'SP500_micro'"):
        run_backtest(config, pst)
    on_files = run_backtest(config, local)
    assert int(on_files.instrument_returns["SP500_micro"].isna().sum()) == 263
