"""The mark that says "this folder is an unfinished build of Mod Studio, and nobody works on it any more" (beta 82).

A build is made in a hidden folder beside its target and gets its name at the end. A build that is ended in the middle
(power cut, Task Manager) leaves that folder behind: up to 7.6 GB nobody finds. The next build beside it removes it, but only
with this mark inside, not held by a running build, and with nothing in it that a build does not write."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
from typing import Callable

from mod_editor.core import platform_compat

MARK = ".apf2k8-mod-studio-unfinished.json"
SCHEMA = "apf2k8_mod_studio_unfinished_build/v1"
_NAME = re.compile(r"\..+\.building-[^.]+|\.apf-team-books-[^.]+|.+\.apf-replacing\d*")
_FLAGS = os.O_RDWR | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)


class UnfinishedMark:
    """Marks ``folder`` and holds the mark as long as the build runs."""

    def __init__(self, folder: Path) -> None:
        self.path = Path(folder) / MARK
        self._descriptor: int | None = os.open(self.path, _FLAGS | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            # Held before it says anything: another window's cleanup takes no empty mark for one of a killed build.
            platform_compat.exclusive_nonblocking_lock(self._descriptor)
            os.write(self._descriptor, (json.dumps({"schema": SCHEMA, "folder": Path(folder).name}) + "\n").encode("utf-8"))
        except OSError:                 # a drive without locks: without the mark nothing is ever cleaned up there
            self.remove()

    def remove(self) -> None:
        if self._descriptor is not None:
            try:
                os.ftruncate(self._descriptor, 0)       # an empty mark is none, should the file itself have to stay
            except OSError:
                pass
            os.close(self._descriptor)
            self._descriptor = None
            try:
                self.path.unlink(missing_ok=True)
            except OSError:             # a scanner reads it
                pass


def _is_abandoned(folder: Path) -> bool:
    """True only for a folder with our mark that no running build holds."""

    try:
        descriptor = os.open(folder / MARK, _FLAGS)
    except OSError:
        return False
    try:
        platform_compat.exclusive_nonblocking_lock(descriptor)
        os.lseek(descriptor, 0, os.SEEK_SET)
        document = json.loads(os.read(descriptor, 4096).decode("utf-8"))
        return document == {"schema": SCHEMA, "folder": folder.name}
    except (OSError, ValueError):       # held by a running build, no locks on this drive, or not our mark
        return False
    finally:
        os.close(descriptor)


def remove_abandoned(parent: Path, others: Callable[[Path], tuple[str, ...]], clear: Callable[[Path], None]) -> tuple[Path, ...]:
    """Remove what killed builds left in ``parent``. ``others`` names what a folder holds that no build writes; ``clear``
    deletes what a build writes and nothing else, so a file that appears meanwhile keeps its folder."""

    removed = []
    try:
        folders = [path for path in Path(parent).iterdir() if _NAME.fullmatch(path.name) and path.is_dir()
                   and not platform_compat.is_reparse_point(path)]
    except OSError:
        return ()
    for folder in folders:
        try:
            if not _is_abandoned(folder) or any(name != MARK for name in others(folder)):
                continue
            # The mark goes last: when something can't be removed now, the next build may try again.
            clear(folder)
            if any(path.name != MARK for path in folder.iterdir()):
                continue
            (folder / MARK).unlink()
            folder.rmdir()
            removed.append(folder)
        except OSError:
            continue
    return tuple(removed)
