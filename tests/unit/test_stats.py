import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from afts3.analytics.stats import (
    NORMAL_DISTR_RATIO,
    Frequency,
    calculate_drawdown,
    calculate_stats,
    periods_per_year,
)


def test_drawdown_hand_example():
    r = pd.Series(
        [0.1, -0.05, -0.05, 0.2], index=pd.date_range("2020", periods=4, freq="B")
    )
    assert calculate_drawdown(r).round(12).tolist() == [0.0, 0.05, 0.1, 0.0]


def test_quant_ratio_lower_uses_lower_tail():  # BUG-001
    rng = np.random.default_rng(0)
    r = pd.Series(
        np.concatenate([rng.normal(0, 0.01, 5000), [-0.2] * 60]),
        index=pd.date_range("2000", periods=5060, freq="B"),
    )
    s = calculate_stats(r)
    assert s["quant_ratio_lower"] > 1.5 > s["quant_ratio_upper"]


def test_stats_do_not_mutate_input():  # BUG-002
    r = pd.Series(
        [0.0, 0.01, 0.0, -0.02, 0.03], index=pd.date_range("2020", periods=5, freq="B")
    )
    before = r.copy()
    calculate_stats(r)
    pd.testing.assert_series_equal(r, before)


def test_monthly_stats_annualisation():
    idx = pd.date_range("2020-01-01", "2021-12-31", freq="B")
    r = pd.Series(0.001, index=idx)
    s = calculate_stats(r, Frequency.MONTH)
    monthly = r.resample("ME").sum()
    assert s["ann_mean"] == pytest.approx(monthly.mean() * 12)


def test_periods_per_year():
    assert periods_per_year(Frequency.NATURAL) == 256
    assert periods_per_year(Frequency.YEAR) == 1
    assert periods_per_year(Frequency.MONTH) == 12
    assert periods_per_year(Frequency.WEEK) == 52.25


def test_normal_distribution_ratio_is_the_known_constant():
    assert NORMAL_DISTR_RATIO == pytest.approx(4.436204423270714, rel=0, abs=1e-12)


def test_importing_the_targets_module_does_not_load_scipy():
    code = (
        "import sys, afts3.backtest.targets; "
        "print([m for m in sys.modules if m.split('.')[0] == 'scipy'][:3])"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], check=True, capture_output=True, text=True
    )
    assert done.stdout.strip() == "[]"
