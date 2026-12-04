"""Runs only with the sibling checkout; the `pysystemtrade` marker skips it."""

import os

import pytest


@pytest.mark.pysystemtrade
def test_marker_runs_only_with_pst_root():
    assert os.environ["AFTS3_PST_ROOT"]
