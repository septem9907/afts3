"""The paper strategy config (spec section 6.2) loads, maps to IB and gives targets."""

import math
import os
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
NEW_YORK = "America/New_York"
SINGAPORE = "Asia/Singapore"


def _freshness_script(tmp_path):
    """The daily runbook's freshness-check script, written to a file."""
    marker = "<!-- freshness-check-script -->\n```python\n"
    text = DAILY.read_text()
    assert marker in text
    path = tmp_path / "check_fresh.py"
    path.write_text(text.split(marker, 1)[1].split("\n```", 1)[0] + "\n")
    return path


def _run_freshness_check(script, store, session, timezone):
    """The freshness check run on a machine whose local zone is ``timezone``."""
    return subprocess.run(
        [sys.executable, str(script), str(store), session],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "TZ": timezone},
    )


def test_daily_freshness_check_passes_on_the_expected_day_and_refuses_others(
    tmp_path, local
):
    # AFTS3's daily data, stamped at midnight of each date, read in New York
    write_store(Truncated(local, LAST_COMMON_DATE), CODES, tmp_path / "store")
    script = _freshness_script(tmp_path)
    ok = _run_freshness_check(script, tmp_path / "store", "2022-09-09", NEW_YORK)
    assert ok.returncode == 0 and "PASS" in ok.stdout, ok.stdout + ok.stderr
    late = _run_freshness_check(script, tmp_path / "store", "2022-09-12", NEW_YORK)
    assert late.returncode == 1 and "FAIL" in late.stdout
    assert late.stdout.count("expected a date from 2022-09-12") == 3
    weekend = _run_freshness_check(script, tmp_path / "store", "2022-09-10", NEW_YORK)
    assert weekend.returncode == 1 and "not Monday to Friday" in weekend.stdout


def test_daily_freshness_check_refuses_one_instrument_a_day_behind(tmp_path, local):
    class Behind(Truncated):
        def daily_prices(self, code):
            frame = super().daily_prices(code)
            return frame.iloc[:-1] if code == "US10" else frame

        def carry(self, code):
            frame = super().carry(code)
            return frame.iloc[:-1] if code == "US10" else frame

    write_store(Behind(local, LAST_COMMON_DATE), CODES, tmp_path / "store")
    done = _run_freshness_check(
        _freshness_script(tmp_path), tmp_path / "store", "2022-09-09", NEW_YORK
    )
    assert done.returncode == 1
    assert "US10: last stamp" in done.stdout
    assert "SP500_micro: last stamp" not in done.stdout


def _session_stamps(session, timezone, hourly=True):
    """pysystemtrade's stamps for one CME session's IB bars on a machine in
    ``timezone``: the daily bar at 23:00 of the session date, and hourly bars (each
    at its start) from 18:00 New York the evening before to 16:00, in local time with
    the zone stripped."""
    day = pd.Timestamp(session)
    stamps = [day + pd.Timedelta(hours=23)]
    if hourly:
        opens = (day - pd.Timedelta(days=1)).replace(hour=18).tz_localize(NEW_YORK)
        hours = pd.date_range(opens, periods=23, freq="h")
        stamps += list(hours.tz_convert(timezone).tz_localize(None))
    return stamps


def _write_stamped_store(store, last_session, timezone, hourly=True):
    """Adjusted prices for the sessions of two weeks up to ``last_session``, in
    pysystemtrade's layout (``futures_adjusted_prices/<CODE>.parquet``)."""
    sessions = pd.bdate_range(end=last_session, periods=10)
    stamps = sorted(
        {s for day in sessions for s in _session_stamps(day, timezone, hourly)}
    )
    folder = store / "futures_adjusted_prices"
    folder.mkdir(parents=True)
    for code in CODES:
        index = pd.DatetimeIndex(stamps, name="index")
        pd.DataFrame({"price": 100.0}, index=index).to_parquet(
            folder / f"{code}.parquet"
        )


@pytest.mark.parametrize(
    "session", ["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11"]
)
@pytest.mark.parametrize("timezone", [SINGAPORE, NEW_YORK])
def test_daily_freshness_check_follows_the_machine_s_stamps(
    tmp_path, session, timezone
):
    # East of New York a session's afternoon bars carry the next date: the store one
    # session stale has its last stamp on the session's date there, and still fails
    previous = (pd.Timestamp(session) - pd.offsets.BDay(1)).date().isoformat()
    script = _freshness_script(tmp_path)
    _write_stamped_store(tmp_path / "fresh", session, timezone)
    _write_stamped_store(tmp_path / "stale", previous, timezone)
    fresh = _run_freshness_check(script, tmp_path / "fresh", session, timezone)
    assert fresh.returncode == 0 and "PASS" in fresh.stdout, fresh.stdout + fresh.stderr
    stale = _run_freshness_check(script, tmp_path / "stale", session, timezone)
    assert stale.returncode == 1 and stale.stdout.count("last stamp") == 3
    if timezone == SINGAPORE and session != "2026-12-07":
        assert f"stamp {session} 05:00:00" in stale.stdout


def test_daily_freshness_check_refuses_a_daily_only_store_east_of_new_york(tmp_path):
    # A session's daily bar is stamped 23:00 of its date, a day before the date its
    # close carries in Singapore: refused, the loud way, never passed
    _write_stamped_store(tmp_path / "store", "2026-12-09", SINGAPORE, hourly=False)
    script = _freshness_script(tmp_path)
    east = _run_freshness_check(script, tmp_path / "store", "2026-12-09", SINGAPORE)
    assert (
        east.returncode == 1 and east.stdout.count("last stamp 2026-12-09 23:00") == 3
    )
    west = _run_freshness_check(script, tmp_path / "store", "2026-12-09", NEW_YORK)
    assert west.returncode == 0, west.stdout + west.stderr
