"""``afts3 pst positions`` on a store built from AFTS3's own data, and its run time."""

import time

import pandas as pd
import pytest

from afts3.backtest.targets import latest_targets
from afts3.cli import main
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.integrations.pysystemtrade.repository import PstParquetRepository
from afts3.integrations.pysystemtrade.store import write_store
from afts3.integrations.pysystemtrade.targets_file import read_targets, validate_targets

CODES = ["SP500_micro", "US10", "GAS_US"]
LAST_DATE = pd.Timestamp("2022-09-09")  # GAS_US ends here; the others end 2022-09-30
PIN = "e70f2c886ed9470f1f076f4021ae2bb7d66b7c31"

# Chapter 11's rules (carry 5/20/60/120, EWMAC 16/32/64), buffering 0.1, three
# instruments with equal weights. The paper-account config is a later task.
CONFIG = """\
name: positions_end_to_end
capital: 2_000_000
risk_target: 0.20
idm: 1.5
instruments:
  SP500_micro: {weight: 0.3333333333}
  US10: {weight: 0.3333333333}
  GAS_US: {weight: 0.3333333334}
rules:
  - {rule: carry, span: 5}
  - {rule: carry, span: 20}
  - {rule: carry, span: 60}
  - {rule: carry, span: 120}
  - {rule: ewmac, fast_span: 16}
  - {rule: ewmac, fast_span: 32}
  - {rule: ewmac, fast_span: 64}
fdm: auto
position_management: {method: buffering, buffer_fraction: 0.1}
"""


class TruncatedRepository:
    """AFTS3's repository with daily and carry tables cut at ``LAST_DATE``.

    In AFTS3's data SP500_micro and US10 end on 2022-09-30 and GAS_US on
    2022-09-09, so ``latest_targets`` would refuse them by design.
    """

    def __init__(self) -> None:
        self._full = ParquetRepository()

    def daily_prices(self, code):
        return self._full.daily_prices(code).loc[:LAST_DATE]

    def carry(self, code):
        return self._full.carry(code).loc[:LAST_DATE]

    def __getattr__(self, name):
        return getattr(self._full, name)


def test_positions_end_to_end_under_60s(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "afts3.integrations.pysystemtrade.runner.check_pin", lambda root: PIN
    )
    config = tmp_path / "config.yaml"
    config.write_text(CONFIG)
    store, out = tmp_path / "store", tmp_path / "targets.json"
    write_store(TruncatedRepository(), CODES, store)

    start = time.perf_counter()
    code = main(
        [
            "pst",
            "positions",
            str(config),
            "--store",
            str(store),
            "--capital",
            "1000000",
            "--out",
            str(out),
        ]
    )
    elapsed = time.perf_counter() - start
    print(f"pst positions: {elapsed:.1f} s")

    assert code == 0
    assert elapsed < 60
    doc = read_targets(out)
    validate_targets(doc)
    assert doc["capital"] == 1_000_000.0 and doc["pysystemtrade_commit"] == PIN
    assert set(doc["instruments"]) == set(CODES)

    # independent computation from the same store with the capital applied
    expected = latest_targets(
        load_config(config).with_updates(capital=1_000_000.0),
        PstParquetRepository(store),
    )
    assert expected.capital == 1_000_000.0 and set(expected.targets) == set(CODES)
    local = ParquetRepository()
    for code, want in expected.targets.items():
        got = doc["instruments"][code]
        assert got["price_date"] == want.price_date.strftime("%Y-%m-%d")
        assert got["price_date"] == "2022-09-09"
        for key in ("price", "optimal", "lower", "upper"):
            assert got[key] == pytest.approx(getattr(want, key), rel=1e-12, abs=1e-12)
        assert got["lower"] <= got["upper"]
        afts3_price = local.daily_prices(code)["adjusted"].loc[LAST_DATE]
        assert got["price"] == pytest.approx(afts3_price, rel=1e-12)
    assert any(entry["optimal"] != 0 for entry in doc["instruments"].values())


def test_positions_refuses_afts3_data_with_unequal_last_dates(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "afts3.integrations.pysystemtrade.runner.check_pin", lambda root: PIN
    )
    config = tmp_path / "config.yaml"
    config.write_text(CONFIG)
    store, out = tmp_path / "store", tmp_path / "targets.json"
    write_store(ParquetRepository(), CODES, store)
    argv = ["pst", "positions", str(config), "--store", str(store)]
    argv += ["--capital", "1000000", "--out", str(out)]
    assert main(argv) == 2
    assert not out.exists()
