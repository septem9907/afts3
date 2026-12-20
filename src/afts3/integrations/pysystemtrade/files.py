"""Write a text file whole or not at all.

pysystemtrade trades the targets file and the owner reads the reconcile report, so a
failure must leave neither half a file nor a trace of the attempt.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path


def write_text_atomic(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` as UTF-8, atomically.

    The text goes to a temporary file in the same folder (created if missing), is
    flushed to disk and renamed over ``path``, and the folder entry is flushed too
    (where the platform allows). Any error removes the temporary file and leaves
    ``path`` as it was, and removes the folder it created if that is still empty (a
    folder that existed before is never removed).

    AFTS: new
    """
    path = Path(path)
    created = _missing_folders(path.parent)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_name = str(path.parent / f".{path.name}.{uuid.uuid4().hex}.tmp")
    # mode 0o666 minus the umask, as a normal file write (mkstemp would give 0o600)
    try:
        descriptor = os.open(temp_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
        try:
            handle = os.fdopen(descriptor, "w", encoding="utf-8")
        except BaseException:
            os.close(descriptor)  # the handle would have owned it; nothing does now
            raise
        with handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        for folder in created:  # deepest first; only an empty one goes
            try:
                folder.rmdir()
            except OSError:
                break
        raise
    _fsync_folder(path.parent)


def _missing_folders(folder: Path) -> list[Path]:
    """The folders ``mkdir(parents=True)`` would create, deepest first."""
    missing = []
    for candidate in (folder, *folder.parents):
        if candidate.exists():
            break
        missing.append(candidate)
    return missing


def _fsync_folder(folder: Path) -> None:
    """Flush the folder entry of the renamed file (POSIX); skipped if it cannot open."""
    try:
        descriptor = os.open(folder, os.O_RDONLY)
    except OSError:
        return  # a platform that cannot open a directory
    try:
        os.fsync(descriptor)
    except OSError:
        pass  # the rename happened; a failed flush must not fail the write
    finally:
        os.close(descriptor)
