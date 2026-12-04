import pytest

from afts3.cli import main


@pytest.mark.pysystemtrade
def test_pst_check_against_sibling():
    assert main(["pst", "check"]) == 0
