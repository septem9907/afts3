"""Logging for the ``afts3`` command: diagnostics on stderr, quiet by default.

Every other module only calls ``logging.getLogger(__name__)`` (and ``stage``); only
the command line calls ``configure``, so a notebook or a program that imports AFTS3
keeps its own logging.
"""

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager

_HANDLER_NAME = "afts3-cli"


def configure(verbose: bool) -> None:
    """Send AFTS3's log messages to stderr: warnings, and with ``verbose`` info too.

    Only the ``afts3`` logger is set up. A second call replaces the first one's
    handler.

    AFTS: new
    """
    logger = logging.getLogger("afts3")
    for old in [h for h in logger.handlers if h.name == _HANDLER_NAME]:
        logger.removeHandler(old)
    handler = logging.StreamHandler()  # the current sys.stderr
    handler.set_name(_HANDLER_NAME)
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO if verbose else logging.WARNING)


@contextmanager
def stage(logger: logging.Logger, name: str) -> Iterator[None]:
    """Log how long the block took, at level info; nothing if it raises.

    AFTS: new
    """
    start = time.perf_counter()
    yield
    logger.info("%s: %.3f s", name, time.perf_counter() - start)
