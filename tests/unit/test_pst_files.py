"""The one file writer of the bridge: whole files only, nothing left by a failure."""

import os
from pathlib import Path

import pytest

from afts3.integrations.pysystemtrade.files import write_text_atomic

TEXT = "one\n\u00e9\n"  # not ASCII: the file is UTF-8 on every machine


def _write(path: Path) -> None:
    write_text_atomic(path, TEXT)


def test_write_creates_the_folder_and_leaves_only_the_file(tmp_path):
    path = tmp_path / "new" / "t.txt"
    _write(path)
    assert path.read_bytes() == TEXT.encode("utf-8")
    assert list(path.parent.iterdir()) == [path]


def test_failed_write_leaves_the_old_file(tmp_path, monkeypatch):
    path = tmp_path / "t.txt"
    path.write_text("yesterday")
    _fail_replace(monkeypatch)
    with pytest.raises(OSError, match="disk gone"):
        _write(path)
    assert path.read_text() == "yesterday"
    assert list(tmp_path.iterdir()) == [path]


def test_written_file_has_the_mode_of_a_normal_write(tmp_path):
    old = os.umask(0o022)
    try:
        plain = tmp_path / "plain.txt"
        plain.write_text("x")
        path = tmp_path / "t.txt"
        _write(path)
    finally:
        os.umask(old)
    assert path.stat().st_mode & 0o777 == plain.stat().st_mode & 0o777 == 0o644


def test_write_fsyncs_the_directory_after_the_rename(tmp_path, monkeypatch):
    calls: list[str] = []
    real_replace, real_fsync, real_open = os.replace, os.fsync, os.open
    directories: set[int] = set()

    def replace(src, dst):
        calls.append("replace")
        real_replace(src, dst)

    def open_(path, flags, *args, **kwargs):
        fd = real_open(path, flags, *args, **kwargs)
        if Path(path) == tmp_path:
            directories.add(fd)
        return fd

    def fsync(fd):
        calls.append("fsync-dir" if fd in directories else "fsync-file")
        real_fsync(fd)

    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(os, "open", open_)
    monkeypatch.setattr(os, "fsync", fsync)
    _write(tmp_path / "t.txt")
    assert calls == ["fsync-file", "replace", "fsync-dir"]


def test_write_succeeds_where_a_directory_cannot_be_opened(tmp_path, monkeypatch):
    real_open = os.open

    def open_(path, flags, *args, **kwargs):
        if Path(path) == tmp_path:
            raise PermissionError("cannot open a directory here")
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", open_)
    _write(tmp_path / "t.txt")
    assert (tmp_path / "t.txt").read_text() == TEXT


def _fail_replace(monkeypatch):
    def boom(src, dst):
        raise OSError("disk gone")

    monkeypatch.setattr(os, "replace", boom)


def test_failed_write_removes_the_folder_it_created(tmp_path, monkeypatch):
    _fail_replace(monkeypatch)
    out = tmp_path / "new" / "deeper" / "t.txt"
    with pytest.raises(OSError, match="disk gone"):
        _write(out)
    assert not (tmp_path / "new").exists()
    assert tmp_path.exists()


def test_failed_write_keeps_a_folder_that_existed(tmp_path, monkeypatch):
    _fail_replace(monkeypatch)
    (tmp_path / "old").mkdir()
    with pytest.raises(OSError, match="disk gone"):
        _write(tmp_path / "old" / "t.txt")
    assert (tmp_path / "old").is_dir()
    assert list((tmp_path / "old").iterdir()) == []


def test_failed_write_keeps_a_created_folder_that_is_not_empty(tmp_path, monkeypatch):
    _fail_replace(monkeypatch)
    real_open = os.open

    def open_(path, flags, *args, **kwargs):
        fd = real_open(path, flags, *args, **kwargs)
        if str(path).endswith(".tmp"):  # someone else drops a file into the folder
            (Path(path).parent / "other.txt").write_text("x")
        return fd

    monkeypatch.setattr(os, "open", open_)
    with pytest.raises(OSError, match="disk gone"):
        _write(tmp_path / "new" / "t.txt")
    assert [p.name for p in (tmp_path / "new").iterdir()] == ["other.txt"]


def test_write_succeeds_when_the_directory_fsync_fails(tmp_path, monkeypatch):
    real_fsync, real_open = os.fsync, os.open
    directories: set[int] = set()

    def open_(path, flags, *args, **kwargs):
        fd = real_open(path, flags, *args, **kwargs)
        if Path(path) == tmp_path:
            directories.add(fd)
        return fd

    def fsync(fd):
        if fd in directories:
            raise OSError("cannot flush a directory here")
        real_fsync(fd)

    monkeypatch.setattr(os, "open", open_)
    monkeypatch.setattr(os, "fsync", fsync)
    _write(tmp_path / "t.txt")
    assert directories  # the flush was attempted
    assert (tmp_path / "t.txt").read_text() == TEXT
    assert [p.name for p in tmp_path.iterdir()] == ["t.txt"]


def test_failed_temp_file_open_removes_the_folder_it_created(tmp_path, monkeypatch):
    real_open = os.open

    def open_(path, flags, *args, **kwargs):
        if str(path).endswith(".tmp"):
            raise OSError("read-only file system")
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", open_)
    with pytest.raises(OSError, match="read-only"):
        _write(tmp_path / "new" / "t.txt")
    assert not (tmp_path / "new").exists()


def test_failed_fdopen_closes_the_temp_file_descriptor(tmp_path, monkeypatch):
    real_open = os.open
    opened: list[int] = []

    def open_(path, flags, *args, **kwargs):
        fd = real_open(path, flags, *args, **kwargs)
        if str(path).endswith(".tmp"):
            opened.append(fd)
        return fd

    def fdopen(fd, *args, **kwargs):
        raise OSError("cannot wrap the descriptor")

    monkeypatch.setattr(os, "open", open_)
    monkeypatch.setattr(os, "fdopen", fdopen)
    try:
        with pytest.raises(OSError, match="cannot wrap"):
            _write(tmp_path / "new" / "t.txt")
        [fd] = opened
        with pytest.raises(OSError):  # closed: the descriptor is not leaked
            os.fstat(fd)
        assert not (tmp_path / "new").exists()  # temp file and folder removed
    finally:
        for fd in opened:  # a leaked descriptor must not outlive the test
            try:
                os.close(fd)
            except OSError:
                pass
