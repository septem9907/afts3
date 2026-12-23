import json

import pytest

from afts3.cli import main
from afts3.integrations.pysystemtrade.environment import COMPARED_PACKAGES
from afts3.integrations.pysystemtrade.runner import run_driver


@pytest.mark.pysystemtrade
def test_pst_check_against_sibling(capsys):
    assert main(["pst", "check"]) == 0
    last = capsys.readouterr().out.splitlines()[-1]
    assert last == "environment: as tested" or last.startswith("warning: ")


@pytest.mark.pysystemtrade
def test_the_driver_reports_every_compared_package():
    info = json.loads(run_driver("check_env.py", [*COMPARED_PACKAGES, "no-such-pkg"]))
    packages = info["packages"]
    assert packages.pop("no-such-pkg") is None
    assert set(packages) == set(COMPARED_PACKAGES)
    assert all(isinstance(version, str) for version in packages.values())
