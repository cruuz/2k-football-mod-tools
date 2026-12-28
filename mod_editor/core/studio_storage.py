"""What the Studio keeps on the drive so that the next build is faster, how much it is, and its removal.

Everything here is made from the person's own disc and can be made again. Projects, exported art, finished discs and
downloads are somewhere else and never touched. Only names the Studio itself gives are counted or removed.
"""

from __future__ import annotations

import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from . import platform_compat
from .nfl2k5_source_cache import default_cache_root

GAME_FILES = re.compile(r"[0-9a-f]{64}")                          # one folder for each different disc that was opened
CUT_OFF_READING = re.compile(r"\.[0-9a-f]{12}\.indexing-[A-Za-z0-9_]+")  # reading a disc that was cut off
FINISHED_PARTS = ("late-steps", "project-stage", "modern-colour-refits")
# Beside the new disc: a build's folder (mod_build.STAGE_PREFIX), and the unfinished disc of an installation with its copies
# (modpack_files). Both have a random name, so they never stop the next try; they only take space.
CUT_OFF_FOLDER = re.compile(r"\.studio-build-[A-Za-z0-9_]+|\.2k5-copies-[A-Za-z0-9_]+")
CUT_OFF_DISC = re.compile(r"\.2k5-[a-z0-9_]{8}\.part")


@dataclass(frozen=True)
class Kept:
    paths: tuple[Path, ...]
    size: int


def _real_folder(path: Path) -> bool:
    try:
        info = path.lstat()
    except OSError:
        return False
    return stat.S_ISDIR(info.st_mode) and not getattr(info, "st_reparse_tag", 0)


def _real_file(path: Path) -> bool:
    try:
        return stat.S_ISREG(path.lstat().st_mode)
    except OSError:
        return False


def _size(path: Path) -> int:
    if _real_file(path):
        return path.lstat().st_size
    total, pending = 0, [path]
    while pending:
        try:
            with os.scandir(pending.pop()) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            pending.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def _named(folder: Path, wanted, kind=_real_folder) -> tuple[Path, ...]:
    try:
        return tuple(sorted(path for path in folder.iterdir() if wanted(path.name) and kind(path)))
    except OSError:
        return ()


def kept_files(root: Path | None = None, *, leave: Path | None = None) -> Kept:
    """The kept files, without the folder ``leave`` (the disc that is open now)."""
    root = default_cache_root() if root is None else Path(root)
    paths = tuple(path for path in _named(root, lambda name: name in FINISHED_PARTS or GAME_FILES.fullmatch(name)
                                          or CUT_OFF_READING.fullmatch(name)) if leave is None or path != Path(leave))
    return Kept(paths, sum(map(_size, paths)))


def cut_off_builds(folders) -> Kept:
    """What builds and installations that were cut off (a crash, a power cut) left beside the discs they were making."""
    paths = tuple(dict.fromkeys(path for folder in folders for path in _named(Path(folder), CUT_OFF_FOLDER.fullmatch)
                                + _named(Path(folder), CUT_OFF_DISC.fullmatch, _real_file)))
    return Kept(paths, sum(map(_size, paths)))


ASKED = "old-discs-kept.json"                                      # in the cache folder: discs the person chose to keep


def _asked(root: Path) -> set[str]:
    try:
        names = json.loads((root / ASKED).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {name for name in names if isinstance(name, str)} if isinstance(names, list) else set()


def old_discs(opened: str, root: Path | None = None) -> Kept:
    """The game files of other discs than ``opened`` the person was not asked about yet."""
    root = default_cache_root() if root is None else Path(root)
    asked = _asked(root)
    paths = _named(root, lambda name: GAME_FILES.fullmatch(name) and name != opened and name not in asked)
    return Kept(paths, sum(map(_size, paths)))


def keep_old_discs(kept: Kept) -> None:
    """Remember the answer, so that the question comes once for each disc. Names that are gone are forgotten."""
    for root in {path.parent for path in kept.paths}:
        names = _asked(root) | {path.name for path in kept.paths}
        try:
            (root / ASKED).write_text(json.dumps(sorted(name for name in names if (root / name).is_dir())) + "\n",
                                      encoding="utf-8", newline="\n")
        except OSError:
            pass


def _out_of_use(path: Path) -> Path:
    """Give a disc's folder a name no page looks for before its files go, so that opening that disc again meanwhile starts
    a new one. Cut off here, the rest is found again as CUT_OFF_READING."""
    for number in range(100):
        other = path.with_name(f".{path.name[:12]}.indexing-removed{number}")
        if not other.exists():
            path.rename(other)
            return other
    return path


def remove(kept: Kept) -> int:
    """Remove them; returns how many could not be removed completely."""
    left = 0
    for path in kept.paths:
        if GAME_FILES.fullmatch(path.name) and _real_folder(path):
            try:
                path = _out_of_use(path)
            except OSError:              # in use (Windows)
                left += 1
                continue
        if _real_folder(path):
            platform_compat.remove_private_tree(path, ignore_errors=True)
        elif _real_file(path):
            try:
                path.unlink()
            except OSError:
                pass
        left += path.exists()
    return left
