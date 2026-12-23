"""Contract every ``MarketDataRepository`` implementation must satisfy."""

import pandas as pd
import pytest

from afts3.data.parquet import ParquetRepository
from afts3.integrations.pysystemtrade.repository import PstParquetRepository
from afts3.integrations.pysystemtrade.store import write_store
from afts3.timeseries import align_to_index
from tests.fakes import FakeRepository

CASES = {
    "parquet": (ParquetRepository, "SP500_micro", "SP500_micro", "EUR"),
    "fake": (FakeRepository, "AAA", "AAA", "EUR"),
    "pst": (PstParquetRepository, "SP500_micro", "SP500_micro", "EUR"),
}


@pytest.fixture(scope="session")
def pst_store(tmp_path_factory):
    store = tmp_path_factory.mktemp("pst_store")
    write_store(ParquetRepository(), ["SP500_micro"], store, ["EUR"])
    return store


@pytest.fixture(params=list(CASES))
def case(request, pst_store):
    factory, daily, carry, fx = CASES[request.param]
    if request.param == "parquet":
        repo = factory()
        carry = repo.available("carry")[0]
        carry = {s.lower(): s for s in repo.catalogue().codes()}.get(carry, carry)
        return repo, daily, carry, fx
    if request.param == "pst":
        return factory(pst_store), daily, carry, fx
    return factory(), daily, carry, fx


def test_daily_prices_contract(case):
    repo, daily, _, _ = case
    df = repo.daily_prices(daily)
    assert df.index.name == "date"
    assert list(df.columns) == ["adjusted", "current"]
    assert (df.dtypes == "float64").all()


def test_carry_contract(case):
    repo, _, carry, _ = case
    df = repo.carry(carry)
    assert df.index.name == "date"
    assert {"price", "carry", "price_contract", "carry_contract"} <= set(df.columns)
    assert df["price"].dtype == "float64" and df["carry"].dtype == "float64"


def test_fx_contract(case):
    repo, daily, _, fx = case
    idx = repo.daily_prices(daily).index
    usd = align_to_index(repo.fx_rate("USD"), idx)
    assert (usd == 1.0).all() and len(usd) == len(idx)
    rate = repo.fx_rate(fx)
    assert rate.index.name == "date" and rate.dtype == "float64"


def test_hourly_index_name(case):
    repo, daily, _, _ = case
    if not repo.available("hourly"):
        pytest.skip("no hourly data")
    code = repo.available("hourly")[0]
    assert repo.hourly_prices(code).index.name == "datetime"


def test_unknown_code_raises_key_error(case):
    repo, _, _, _ = case
    for call in (repo.daily_prices, repo.carry, repo.fx_rate):
        with pytest.raises(KeyError):
            call("NOPE_NOT_REAL")
    assert isinstance(repo.daily_prices(case[1]), pd.DataFrame)
