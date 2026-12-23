"""Logging for the ``afts3`` command: diagnostics on stderr, quiet by default.

Every other module only calls ``logging.getLogger(__name__)`` (and ``stage``); only
the command line calls ``configure``, so a notebook or a program that imports AFTS3
keeps its own logging.
"""

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def configure(verbose: bool) -> Iterator[None]:
    """Send AFTS3's log messages to stderr for the duration of the block.

    Warnings, and with ``verbose`` info too. Only the ``afts3`` logger is set up, and
    it is put back at the end, so a program that calls the command line in its own
    process keeps its logging.

    AFTS: new
    """
    logger = logging.getLogger("afts3")
    level, propagate = logger.level, logger.propagate
    handler = logging.StreamHandler()  # the current sys.stderr
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO if verbose else logging.WARNING)
    logger.propagate = False  # a handler of the caller would print it again
    try:
        yield
    finally:
        logger.removeHandler(handler)
        logger.setLevel(level)
        logger.propagate = propagate


@contextmanager
def stage(logger: logging.Logger, name: str) -> Iterator[None]:
    """Log how long the block took, at level info; nothing if it raises.

    AFTS: new
    """
    start = time.perf_counter()
    yield
    logger.info("%s: %.3f s", name, time.perf_counter() - start)
