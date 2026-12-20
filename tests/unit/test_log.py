"""The command line's logging: stderr only, quiet by default, stage durations."""

import logging
import re

import pytest

from afts3.log import configure, stage

LOGGER = logging.getLogger("afts3.some.module")


@pytest.fixture(autouse=True)
def restore_the_afts3_logger():
    logger = logging.getLogger("afts3")
    handlers, level = list(logger.handlers), logger.level
    yield
    logger.handlers[:] = handlers
    logger.setLevel(level)


def test_configure_is_quiet_by_default_but_shows_warnings(capsys):
    configure(verbose=False)
    LOGGER.info("a detail")
    LOGGER.warning("a problem")
    out, err = capsys.readouterr()
    assert out == ""
    assert "a problem" in err and "a detail" not in err


def test_configure_verbose_logs_info_to_stderr_with_the_module(capsys):
    configure(verbose=True)
    LOGGER.info("a detail")
    out, err = capsys.readouterr()
    assert out == ""
    assert "a detail" in err and "afts3.some.module" in err


def test_configure_twice_prints_each_message_once(capsys):
    configure(verbose=True)
    configure(verbose=True)
    LOGGER.info("a detail")
    assert capsys.readouterr().err.count("a detail") == 1


def test_configure_leaves_other_libraries_alone(capsys):
    root = logging.getLogger()
    before = (root.level, list(root.handlers))
    configure(verbose=True)
    assert (root.level, list(root.handlers)) == before


def test_stage_logs_its_name_and_duration(caplog):
    caplog.set_level(logging.INFO, logger="afts3")
    with stage(LOGGER, "forecasts"):
        assert caplog.messages == []  # logged at the end
    [message] = caplog.messages
    assert re.fullmatch(r"forecasts: \d+\.\d{3} s", message)


def test_stage_lets_an_error_through_without_a_duration(caplog):
    caplog.set_level(logging.INFO, logger="afts3")
    with pytest.raises(KeyError, match="x"):
        with stage(LOGGER, "forecasts"):
            raise KeyError("x")
    assert caplog.messages == []
