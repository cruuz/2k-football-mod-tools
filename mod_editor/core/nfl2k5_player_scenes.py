"""beta 81: everything that goes into the shared player models (outer 3), written to the disc in ONE pass.

Hair styles, the captain patches and the pieces of ``nfl2k5_player_parts`` (hair, equipment, guardian cap) all grow the
same resource. Written one after another, each of them would write a whole new copy of pack 0 to the end of the
image; ``apply_to_image`` builds the finished resource in memory and writes it once. The later steps of the build
(captain patches, the piece owners' code) then find their part in place and write only their executable code.

An owner of pieces is a module named in ``OWNER_MODULES`` with
  ``available()``          True when its data files are there;
  ``pieces()``             {scene key: [Piece]};
  ``resources(payload)``   its textures (whole TXTR spans); ``payload`` is outer 3 before the pieces;
  ``RESOURCE_MEMORY``      (optional) the bytes those textures take, for the memory model; or ``resource_memory()``.
An owner that cuts its pieces from the user's own disc has ``pieces_for(payload)`` instead of ``pieces()``, and
``PIECE_MEMORY`` (the most its pieces take), because the memory model runs without a disc.
An owner with its own code has ``OWNER`` (its name in ``nfl2k5_xbe_space.LATE_OWNERS``), ``install_code(xbe)`` returning
(new xbe, receipt) and ``code_status(xbe)``; ``with_code`` lists them in the order they are installed.
An owner whose module does not exist or that says it is not available is left out: the build goes on, its players keep
the look they had, and the receipt names it. An owner that is there but damaged stops the build.
"""
from __future__ import annotations

import importlib
import os
import struct
from pathlib import Path
from typing import Any, Iterable

from . import nfl2k5_captain_patch as captain
from . import nfl2k5_hair_styles as hair
from . import nfl2k5_player_parts as parts

LABEL = "Player models: hair, captain patches and added gear"
#: (module, what it brings), in the fixed order of ``nfl2k5_player_parts.OWNERS``
OWNER_MODULES = (
    ("nfl2k5_hair_pieces", "new hair models"),
    ("nfl2k5_equipment_pieces", "new player equipment"),
    ("nfl2k5_guardian_cap_nxt", "guardian cap"),
    ("nfl2k5_helmet_types", "new helmet types"),
    ("nfl2k5_super_bowl_patch", "Super Bowl patches"),
)
#: parts that go in only with their own build option: {module: BuildPlan field}
OPTIONS = {"nfl2k5_guardian_cap_nxt": "guardian_caps_2026", "nfl2k5_super_bowl_patch": "super_bowl_patches"}
#: more than this from the player models, or unused space in the finished disc, is a mistake (a pack written twice)
MAX_DISC_GROWTH = 50_000_000
DEFAULT_RESOURCE_MEMORY = 256 * 1024


class PlayerScenesError(ValueError):
    """The combined player models could not be built or written; the disc is left as it was."""


def require(value: object, message: str) -> None:
    if not value:
        raise PlayerScenesError(message)


def owners(names: Iterable[tuple[str, str]] | None = None) -> tuple[list[Any], list[str]]:
    """(the owners' modules that can be used, what is left out)."""
    found, missing = [], []
    for name, label in OWNER_MODULES if names is None else names:
        full = f"{__package__}.{name}"
        try:
            module = importlib.import_module(full)
        except ModuleNotFoundError as exc:
            if exc.name != full:             # the part is there, something it needs is not: say so
                raise
            module = None
        if module is not None and module.available():
            found.append(module)
        else:
            missing.append(label)
    return found, missing


def chosen(on: Any) -> tuple[tuple[str, str], ...]:
    """The rows of ``OWNER_MODULES`` without an option, or whose option ``on(field)`` says is on."""
    return tuple(row for row in OWNER_MODULES if row[0] not in OPTIONS or on(OPTIONS[row[0]]))


def _pieces(owner: Any, payload: bytes) -> dict[str, Iterable[parts.Piece]]:
    return owner.pieces_for(payload) if hasattr(owner, "pieces_for") else owner.pieces()


def with_code(using: Iterable[Any]) -> list[Any]:
    from . import nfl2k5_xbe_space as space
    return sorted((m for m in using if hasattr(m, "install_code")), key=lambda m: space.LATE_OWNERS.index(m.OWNER))


#: (bytes per point in the file, copies per game).  The game's pool of players (0x90D30) copies the first vertex stream
#: (10 bytes per point) and 128 bytes per material for each player object, worn or not: 22 near heads, 3 of each body.
#: Measured in a running game on 12/22: calculated 2,008,384 bytes beyond the files, read 2,008,704.
COPIES = {"o3c115": (16, 22), "o3c114": (24, 3), "o3c113": (24, 3)}


def memory_estimate(using: Iterable[Any] | None = None, *, in_game: bool = True) -> int:
    """About how much main memory the pieces and their textures take, counted from their data without a disc: never
    less than the real growth of the files (a test compares the two), plus the copies made for a game.  An owner with
    ``pieces_for`` states its whole cost, copies included, in PIECE_MEMORY."""
    total = 0
    for owner in owners()[0] if using is None else using:
        for key, rows in () if hasattr(owner, "pieces_for") else owner.pieces().items():
            stride, copies = COPIES[key]
            total += sum(len(p.records) + 2 * sum(map(len, p.strips)) + 1024 for p in rows)
            total += sum(8 + len(moves) for p in rows for moves in p.shape.values())
            if in_game:
                total += sum(copies * (10 * (len(p.records) // stride) + 128) for p in rows)
        textures = getattr(owner, "resource_memory", None)     # an owner that counts its textures from its own data
        total += getattr(owner, "PIECE_MEMORY", 0)
        total += textures() if textures else getattr(owner, "RESOURCE_MEMORY", DEFAULT_RESOURCE_MEMORY)
    return total


def compose(payload: bytes, using: Iterable[Any] = (), *, captains: bool = True, decals: bool = False,
            models_too: bool = True) -> tuple[bytes, dict[str, Any]]:
    """Outer 3 with hair styles, the captain patches (if wanted) and every owner's pieces. Repeating it changes nothing.
    ``decals`` (b82): both bodies get the straight number decals of ``nfl2k5_number_kerning``, which the kits' number measurements
    need. ``models_too=False``: only those, for a build without hair styles; everything else stays as it lies."""
    using = tuple(using)
    if not models_too:
        after = parts.straight_collection(payload)
        return after, {"size_before": len(payload), "size_after": len(after), "number_decals": "straight"}
    base = parts.strip_collection(payload)
    if captains and captain.has_captain_collection(base) and hair.collection_status(base) == "previous":
        base = captain.strip_collection(base)          # a disc with older hair: the patch stands on it, so it comes off first and goes on again below
    grown, hair_receipt = hair.compile_collection(base)
    receipt: dict[str, Any] = {"size_before": len(payload), "hair_styles": hair_receipt["status"]}
    if captains:
        grown, captain_receipt = captain.compile_collection(grown)
        receipt["captain_patches"] = captain_receipt["status"]
    if using:
        pieces: dict[str, list[parts.Piece]] = {}
        for owner in using:
            for key, rows in _pieces(owner, grown).items():
                pieces.setdefault(key, []).extend(rows)
        resources = [span for owner in using for span in owner.resources(grown)]
        grown, piece_receipt = parts.compile_collection(grown, pieces, resources, decals=decals)
        receipt["pieces"] = piece_receipt
    elif decals:
        grown = parts.straight_collection(grown)
    if decals:
        receipt["number_decals"] = "straight"
    receipt["size_after"] = len(grown)
    return grown, receipt


def read_outer3(path: Path | str) -> bytes:
    with hair._archive().Disc(Path(path).resolve(), descriptors=()) as disc:
        return hair._outer3(disc)[1]


def apply_to_image(path: Path | str, using: Iterable[Any] = (), *, captains: bool = True, decals: bool = False,
                   models_too: bool = True) -> dict[str, Any]:
    """Build step on a disposable output image: one new pack 0 at the end of the image, whatever the number of owners.
    The space of the old pack is given back by the compaction that ends every build."""
    from . import nfl2k5_resource_growth as growth
    from . import platform_compat as io
    archive = hair._archive()
    path = Path(path).resolve()
    with archive.Disc(path, descriptors=()) as disc:
        identity = archive.identity(path)
        entry, before = hair._outer3(disc)
        after, receipt = compose(before, using, captains=captains, decals=decals, models_too=models_too)
        receipt["label"] = LABEL
        if after == before:
            return {**receipt, "status": "already_applied", "image_growth": 0}
        pack = disc.pack_extents["0"]
        read_pack = lambda n, at: disc.read(n, pack.byte_offset + at)  # noqa: E731
        plan = growth.plan_pack0(read_pack, pack.size, hair.OUTER, hair.OUTER_ID, after, padding_bytes=(0, 0x9F))
        require(plan.start == entry.virtual_offset, "the common collection is not in pack 0")
        receipt["disc_growth"] = plan.size_after - pack.size
        require(receipt["disc_growth"] <= MAX_DISC_GROWTH,
                f"the player models would make the disc {receipt['disc_growth'] / 1e6:.0f} MB larger "
                f"(at most {MAX_DISC_GROWTH / 1e6:.0f} MB is expected)")
        old_size, node = disc.image_size, disc.nodes["0"][0]
        old_node = struct.pack("<II", pack.sector, pack.size)
        require(archive.identity(path) == identity, "the image changed before the player models were written")
        with path.open("r+b") as writer:
            fd = writer.fileno()
            try:
                offset = archive.align_up(old_size)
                require(io.pwrite(fd, bytes(offset - old_size), old_size) == offset - old_size, "short write")
                receipt["pack_transport"] = growth.write_pack0(fd, read_pack, plan, offset)
                new_node = struct.pack("<II", (offset - pack.base_offset) // 2048, plan.size_after)
                require(io.pwrite(fd, new_node, node) == 8, "short node write")
                os.fsync(fd)
                require(read_outer3(path) == after, "the player models did not read back from the image")
            except Exception:
                io.pwrite(fd, old_node, node)
                os.ftruncate(fd, old_size)
                os.fsync(fd)
                raise
            receipt["image_growth"] = os.fstat(fd).st_size - old_size
    receipt["status"] = "applied"
    return receipt


def unused_bytes(path: Path | str) -> int:
    """Space in the image that no file of its directory covers (an old copy of a pack, for example)."""
    from . import xdvdfs_compact as compact
    with Path(path).open("rb", buffering=0) as stream:
        layout = compact.read_layout(stream)
    end = unused = 0
    for entry in sorted((e for e in layout.entries.values() if not e.attributes & 0x10), key=lambda e: e.byte_offset):
        unused += max(0, entry.byte_offset - end)
        end = max(end, compact.align(entry.byte_offset + entry.size))
    return unused + max(0, layout.size - end)


def verify_final(path: Path | str, using: Iterable[Any] = (), *, captains: bool = True, decals: bool = False) -> dict[str, Any]:
    """The finished, compacted disc still carries exactly these player models and no large unused space."""
    payload = read_outer3(path)
    expected, _receipt = compose(payload, using, captains=captains, decals=decals)
    require(expected == payload, "the player models did not survive the final passes")
    unused = unused_bytes(path)
    require(unused <= MAX_DISC_GROWTH, f"the finished disc has {unused / 1e6:.0f} MB of unused space: a pack was left "
                                       "behind by a later step or the compaction did not run")
    return {"status": "applied", "unused_bytes": unused}
