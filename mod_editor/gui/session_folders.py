"""Temporary folders that live as long as one Studio window, and the removal of those a stopped Studio left behind.

A normal close, Quit and an error all remove them. A crash, the task manager or a power cut cannot, so the next start
does. Each folder holds a lock file with the process number of its Studio (QLockFile; the same on Windows, macOS and
Linux): a folder is removed only when that process is gone, so a second open Studio keeps its files.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import tempfile
import time
import weakref
from pathlib import Path

from PyQt5.QtCore import QLockFile

PREFIXES = ("2k5-texture-masters-", "2k5-fitted-", "2k5-crib-fitted-", "2k5-saves-")
LOCK = "in-use.lock"
UNLOCKED_AGE = 2 * 24 * 3600        # a folder of an older Studio has no lock file: only after two days without a change
_OURS = re.compile("(?:%s)[a-z0-9_]{8}" % "|".join(map(re.escape, PREFIXES)))


def _lock(folder: Path) -> QLockFile:
    lock = QLockFile(str(folder / LOCK))
    lock.setStaleLockTime(0)        # held for a whole session: only a dead process makes it stale, never its age
    return lock


def _remove(folder: str, lock: QLockFile) -> None:
    lock.unlock()                   # Windows does not delete an open file
    shutil.rmtree(folder, ignore_errors=True)


def session_folder(owner: object, prefix: str) -> tuple[Path, weakref.finalize]:
    """A new private folder, removed with ``owner``, at the end of the program, or by calling the returned finalizer."""
    if prefix not in PREFIXES:
        raise ValueError(prefix)
    folder = Path(tempfile.mkdtemp(prefix=prefix))
    lock = _lock(folder)
    lock.tryLock(0)
    return folder, weakref.finalize(owner, _remove, str(folder), lock)


def remove_abandoned(root: Path | None = None, *, now: float | None = None) -> list[Path]:
    """Delete the folders of Studios that no longer run. Never raises; anything unclear stays."""
    root = Path(tempfile.gettempdir()) if root is None else Path(root)
    now = time.time() if now is None else now
    removed = []
    try:
        candidates = [path for path in root.iterdir() if _OURS.fullmatch(path.name)]
    except OSError:
        return removed
    for folder in candidates:
        try:
            info = folder.lstat()
            if not stat.S_ISDIR(info.st_mode):      # a link is not ours to follow
                continue
            if (folder / LOCK).exists():
                lock = _lock(folder)
                if not lock.tryLock(0):             # its Studio is open, or the folder belongs to someone else
                    continue
                lock.unlock()
            elif now - info.st_mtime < UNLOCKED_AGE:
                continue
            shutil.rmtree(folder, ignore_errors=True)
            if not folder.exists():
                removed.append(folder)
        except OSError:
            continue
    return removed


def _its_studio_runs(folder: Path) -> bool:
    """Whether the process named in the folder's lock file still runs. Asked with a copy of that file: taking the lock
    itself would delete it, and without it ``remove_abandoned`` could not tell that the folder is abandoned."""
    with tempfile.TemporaryDirectory(prefix="2k5-lock-") as holder:
        shutil.copyfile(folder / LOCK, Path(holder) / LOCK)
        probe = _lock(Path(holder))
        free = probe.tryLock(0)
        if free:
            probe.unlock()
    return not free


def another_studio_is_open(root: Path | None = None) -> bool:
    """Whether a Studio in another process holds a folder here (one of this process does not count). Changes nothing."""
    root = Path(tempfile.gettempdir()) if root is None else Path(root)
    try:
        folders = [folder for folder in root.iterdir() if _OURS.fullmatch(folder.name)]
    except OSError:
        return False
    for folder in folders:
        try:
            known, process, _host, _name = _lock(folder).getLockInfo()
            if known and process != os.getpid() and _its_studio_runs(folder):
                return True
        except OSError:
            continue
    return False
