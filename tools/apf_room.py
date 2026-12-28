"""Give a rebuilt texture package a larger place in the game's archive.

Every package sits in a fixed span, and retail packed its own art into those
spans to within a few hundred bytes. New art can need more. Instead of refusing
it or dropping detail, ``move_entries`` appends the larger package to the last
volume and points its directory row there. The game finds packages by filename
hash and reads the offset and size from that row, so nothing else has to change.
The old span stays in place, byte for byte, and every other row is untouched.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import replace
import hashlib
import os
from pathlib import Path
import struct
import sys

# The shipped Windows runtime does not add a script's own folder to sys.path.
_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

import apf_inner  # noqa: E402
import apf_outer  # noqa: E402


_MOVING: ContextVar[bool] = ContextVar("apf_texture_packages_may_move", default=False)


@contextmanager
def moving(allowed: bool = True):
    """Let the texture writers return a package larger than its span.

    Only a caller that finishes with ``move_entries`` may turn this on. The
    copied-volume command line tools leave it off and still refuse.
    """
    token = _MOVING.set(allowed)
    try:
        yield
    finally:
        _MOVING.reset(token)


def allowed() -> bool:
    return _MOVING.get()


class RoomError(ValueError):
    """A package cannot be packed or moved safely."""


def place(active: bytes, entry: apf_outer.Entry, *, alignment: int = 2048):
    """Pad a rebuilt package to its span, or to a larger one when moving is allowed.

    Returns (padded bytes, the entry to reparse them with), or None when the
    package does not fit and moving is off.
    """
    if len(active) <= entry.size:
        return active + bytes(entry.size - len(active)), entry
    if not allowed():
        return None
    padded = active + bytes(-len(active) % alignment)
    return padded, replace(entry, size=len(padded), size_blocks=len(padded) // alignment)


def valid_size(size: int, span: int, *, alignment: int = 2048) -> bool:
    """Exactly the package's span, or a larger whole-block size while moving is on."""
    return size == span or (allowed() and size > span and size % alignment == 0)


def _digest(path: Path, skip=(), end: int | None = None) -> str:
    sha, cursor = hashlib.sha256(), 0
    end = path.stat().st_size if end is None else end
    with path.open("rb") as stream:
        for start, stop in (*sorted(skip), (end, end)):
            stream.seek(cursor)
            while cursor < start:
                data = stream.read(min(8 << 20, start - cursor))
                if not data:
                    raise RoomError(f"{path.name} is shorter than its directory says")
                sha.update(data)
                cursor += len(data)
            cursor = stop
    return sha.hexdigest()


def move_entries(index_path: Path, packages: dict[int, bytes], *, raw: frozenset = frozenset()) -> dict[str, object]:
    """Append packages (keyed by filename hash) to the last volume of a PRIVATE copy.

    Only the last volume's declared size and the moved packages' own directory
    rows change in the index. Names in ``raw`` are not IFF packages (the Team
    Select logo cache payload). Everything is read back and compared before the
    receipt is returned.
    """
    index_path = Path(index_path)
    before = apf_outer.parse_archive(index_path)
    rows = {entry.name_id: entry for entry in before.entries}
    if len(rows) != len(before.entries):
        raise RoomError("the archive directory has duplicate names")
    unknown = sorted(set(packages) - set(rows))
    if unknown:
        raise RoomError(f"the archive has no package named 0x{unknown[0]:08x}")
    if not packages:
        return {"moved": [], "appended_bytes": 0}
    unit = before.alignment
    for name_id, data in packages.items():
        if not data or len(data) % unit or len(data) <= rows[name_id].size:
            raise RoomError("only a larger, whole-block package can be moved")
    last = before.packs[-1]
    size_field = apf_outer.FIXED_HEADER_SIZE + (len(before.packs) - 1) * apf_outer.PACK_DESCRIPTOR_SIZE
    position, plan = before.virtual_size, []
    for name_id in sorted(packages):
        entry = rows[name_id]
        plan.append((name_id, entry, position))
        position += len(packages[name_id])
    if position // unit > 0xFFFFFFFF:
        raise RoomError("the archive would outgrow its directory fields")
    skips = [(size_field, size_field + 4)] + [
        (before.table_start + entry.table_index * apf_outer.ENTRY_RECORD_SIZE + 4,
         before.table_start + entry.table_index * apf_outer.ENTRY_RECORD_SIZE + 12) for _, entry, _ in plan]
    index_before = _digest(index_path, skips)
    last_before = _digest(last.path)

    with last.path.open("r+b") as stream:
        stream.seek(0, os.SEEK_END)
        if stream.tell() != last.declared_size:
            raise RoomError(f"{last.name} changed size")
        for name_id, _entry, _offset in plan:
            stream.write(packages[name_id])
        stream.flush()
        os.fsync(stream.fileno())
    with index_path.open("r+b") as stream:
        stream.seek(size_field)
        stream.write(struct.pack(">I", last.size_blocks + (position - before.virtual_size) // unit))
        for name_id, entry, offset in plan:
            stream.seek(before.table_start + entry.table_index * apf_outer.ENTRY_RECORD_SIZE + 4)
            stream.write(struct.pack(">II", offset // unit, len(packages[name_id]) // unit))
        stream.flush()
        os.fsync(stream.fileno())

    after = apf_outer.parse_archive(index_path)
    if _digest(index_path, skips) != index_before:
        raise RoomError("the index changed outside the moved packages' directory rows")
    if _digest(last.path, end=last.declared_size) != last_before:
        raise RoomError(f"{last.name} changed below its old end")
    receipt = []
    with apf_inner.ArchiveReader(after) as reader:
        for old, new in zip(before.entries, after.entries):
            if old.name_id not in packages:
                if (old.name_id, old.offset_blocks, old.size_blocks) != (new.name_id, new.offset_blocks, new.size_blocks):
                    raise RoomError("another package's directory row changed")
                continue
            data = packages[old.name_id]
            if new.name_id != old.name_id or reader.read(new, 0, new.size) != data:
                raise RoomError("a moved package does not read back")
            if old.name_id not in raw and apf_inner.parse_iff(reader, new).warnings:
                raise RoomError("a moved package is not a valid VC-IFF")
            receipt.append({
                "name_id": old.name_id, "outer_index": new.table_index, "volume": new.segments[0].pack_name,
                "size_before": old.size, "size_after": new.size,
                "virtual_offset_before": old.virtual_offset, "virtual_offset_after": new.virtual_offset,
                "sha256": hashlib.sha256(data).hexdigest(),
            })
    return {"moved": receipt, "appended_bytes": position - before.virtual_size, "volume": last.name,
            "index_identical_outside_directory_rows": True, "volume_identical_below_old_end": True,
            "read_back_exact": True}
