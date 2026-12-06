"""The paper strategy config (spec section 6.2) loads, maps to IB and gives targets."""

import math
import subprocess
import sys

import pandas as pd
import pytest

from afts3.backtest.targets import latest_targets
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.integrations.pysystemtrade.repository import PstParquetRepository
from afts3.integrations.pysystemtrade.store import write_store
from tests.conftest import REPO_ROOT

PAPER = REPO_ROOT / "examples" / "configs" / "pst_paper_trend_carry.yaml"
CH11 = REPO_ROOT / "examples" / "configs" / "ch11_trend_and_carry.yaml"
CODES = ["SP500_micro", "US10", "GAS_US"]
LAST_COMMON_DATE = pd.Timestamp("2022-09-09")  # GAS_US's last date; the others run on


class Truncated:
    """AFTS3's local data cut at ``end``, so all three instruments end together."""

    def __init__(self, local, end):
        self._local, self._end = local, end

    def daily_prices(self, code):
        return self._local.daily_prices(code).loc[: self._end]

    def carry(self, code):
        return self._local.carry(code).loc[: self._end]

    def fx_rate(self, currency):
        return self._local.fx_rate(currency).loc[: self._end]

    def __getattr__(self, name):
        return getattr(self._local, name)


@pytest.fixture(scope="module")
def local():
    return ParquetRepository()


def test_paper_config_loads():
    config = load_config(PAPER)
    ch11 = load_config(CH11)
    assert list(config.instruments) == CODES
    weights = [spec.weight for spec in config.instruments.values()]
    assert weights == [pytest.approx(1 / 3, abs=1e-15)] * 3
    assert sum(weights) == pytest.approx(1.0, abs=1e-12)
    assert config.idm == 1.48
    assert config.risk_target == ch11.risk_target == 0.20
    assert config.rules == ch11.rules and len(config.rules) == 7
    assert config.fdm == ch11.fdm == "auto"
    assert config.position_management.method == "buffering"
    assert config.position_management.buffer_fraction == 0.1
    assert config.forecast_mode == "rules" and config.costs_enabled is True
    assert config.capital > 0


def test_paper_config_instruments_have_ib_ids(local):
    catalogue = local.catalogue()
    for code in load_config(PAPER).instruments:
        instrument = catalogue.get(code)
        assert instrument.ib_symbol and instrument.ib_symbol.strip(), code
        assert instrument.ib_exchange and instrument.ib_exchange.strip(), code


def test_paper_config_targets_smoke(tmp_path, local):
    config = load_config(PAPER)
    cut = Truncated(local, LAST_COMMON_DATE)
    write_store(cut, CODES, tmp_path / "store", currencies=["EUR"])
    repo = PstParquetRepository(tmp_path / "store", local=local)
    out = latest_targets(config, repo)
    assert set(out.targets) == set(CODES)
    assert out.capital == config.capital
    for code, target in out.targets.items():
        assert target.price_date == LAST_COMMON_DATE, code
        for value in (target.price, target.optimal, target.lower, target.upper):
            assert math.isfinite(value), code
        assert target.lower <= target.upper, code
        assert target.lower <= round(target.optimal) <= target.upper, code


BOOTSTRAP = REPO_ROOT / "docs" / "runbooks" / "pst-bootstrap.md"


def _exit_check_script(tmp_path):
    """The runbook's gap-check script, written to a file."""
    text = BOOTSTRAP.read_text()
    marker = "<!-- exit-check-script -->\n```python\n"
    assert marker in text
    body = text.split(marker, 1)[1].split("\n```", 1)[0]
    path = tmp_path / "check_store_gaps.py"
    path.write_text(body + "\n")
    return path


def _run_exit_check(script, store, as_of):
    return subprocess.run(
        [sys.executable, str(script), str(store), as_of],
        capture_output=True,
        text=True,
        check=False,
    )


def test_bootstrap_exit_check_script_passes_on_a_complete_store(tmp_path, local):
    cut = Truncated(local, LAST_COMMON_DATE)
    write_store(cut, CODES, tmp_path / "store")
    done = _run_exit_check(
        _exit_check_script(tmp_path), tmp_path / "store", "2022-09-09"
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert "PASS" in done.stdout and "SP500_micro" in done.stdout


def test_bootstrap_exit_check_script_refuses_a_gap_and_a_stale_store(tmp_path, local):
    class Gapped(Truncated):
        def daily_prices(self, code):
            frame = super().daily_prices(code)
            if code == "US10":  # drop 15 business days in the middle of the last year
                end = frame.index[-1]
                hole = frame.loc[end - pd.Timedelta(days=200) :].index[:15]
                frame = frame.drop(hole)
            return frame

    write_store(Gapped(local, LAST_COMMON_DATE), CODES, tmp_path / "gap")
    script = _exit_check_script(tmp_path)
    done = _run_exit_check(script, tmp_path / "gap", "2022-09-09")
    assert done.returncode == 1 and "FAIL" in done.stdout
    assert "US10" in done.stdout and "SP500_micro:" not in done.stdout.split("FAIL")[1]

    write_store(Truncated(local, LAST_COMMON_DATE), CODES, tmp_path / "ok")
    stale = _run_exit_check(
        script, tmp_path / "ok", "2022-10-31"
    )  # last price 7 weeks old
    assert stale.returncode == 1 and "business days" in stale.stdout


DAILY = REPO_ROOT / "docs" / "runbooks" / "pst-daily-cycle.md"


def _freshness_script(tmp_path):
    """The daily runbook's freshness-check script, written to a file."""
    marker = "<!-- freshness-check-script -->\n```python\n"
    text = DAILY.read_text()
    assert marker in text
    path = tmp_path / "check_fresh.py"
    path.write_text(text.split(marker, 1)[1].split("\n```", 1)[0] + "\n")
    return path


def test_daily_freshness_check_passes_on_the_expected_day_and_refuses_others(
    tmp_path, local
):
    write_store(Truncated(local, LAST_COMMON_DATE), CODES, tmp_path / "store")
    script = _freshness_script(tmp_path)
    ok = _run_exit_check(script, tmp_path / "store", "2022-09-09")
    assert ok.returncode == 0 and "PASS" in ok.stdout, ok.stdout + ok.stderr
    late = _run_exit_check(script, tmp_path / "store", "2022-09-12")
    assert late.returncode == 1 and late.stdout.count("expected 2022-09-12") == 3


def test_daily_freshness_check_refuses_one_instrument_a_day_behind(tmp_path, local):
    class Behind(Truncated):
        def daily_prices(self, code):
            frame = super().daily_prices(code)
            return frame.iloc[:-1] if code == "US10" else frame

        def carry(self, code):
            frame = super().carry(code)
            return frame.iloc[:-1] if code == "US10" else frame

    write_store(Behind(local, LAST_COMMON_DATE), CODES, tmp_path / "store")
    done = _run_exit_check(
        _freshness_script(tmp_path), tmp_path / "store", "2022-09-09"
    )
    assert done.returncode == 1
    assert (
        "US10: last price" in done.stdout
        and "SP500_micro: last price" not in done.stdout
    )
