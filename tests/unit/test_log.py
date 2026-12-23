"""The command line's logging: stderr only, quiet by default, stage durations."""

import contextlib
import logging
import re

import pytest

from afts3.log import configure, stage

LOGGER = logging.getLogger("afts3.some.module")


def test_configure_is_quiet_by_default_but_shows_warnings(capsys):
    with configure(verbose=False):
        LOGGER.info("a detail")
        LOGGER.warning("a problem")
    out, err = capsys.readouterr()
    assert out == ""
    assert "a problem" in err and "a detail" not in err


def test_configure_verbose_logs_info_to_stderr_with_the_module(capsys):
    with configure(verbose=True):
        LOGGER.info("a detail")
    assert capsys.readouterr() == ("", "INFO afts3.some.module: a detail\n")


def test_configure_prints_once_beside_the_callers_own_handler(capsys):
    root = logging.getLogger()
    own = logging.StreamHandler()
    root.addHandler(own)
    try:
        with configure(verbose=True):
            LOGGER.info("a detail")
    finally:
        root.removeHandler(own)
    assert capsys.readouterr().err.count("a detail") == 1


@pytest.mark.parametrize("fails", [False, True])
def test_configure_puts_the_logger_back(fails):
    logger, root = logging.getLogger("afts3"), logging.getLogger()

    def state():
        found = [logger.level, list(logger.handlers), logger.propagate]
        return found + [root.level, list(root.handlers)]

    logger.setLevel(logging.DEBUG)  # the caller's own choice
    try:
        before = state()
        with contextlib.suppress(RuntimeError), configure(verbose=True):
            assert state() != before
            assert not LOGGER.isEnabledFor(logging.DEBUG)
            if fails:
                raise RuntimeError
        assert state() == before
        assert LOGGER.isEnabledFor(logging.DEBUG)  # logging caches the answer
    finally:
        logger.setLevel(logging.NOTSET)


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
