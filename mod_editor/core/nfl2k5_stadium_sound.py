"""Real stadium sounds by home club and moment (beta 81). EXPERIMENTAL / UNWITNESSED.

Real stadium sounds at the moments they belong to, for example the bell on third down, song openings and crowd chants.

How it works (static reading of the USA executable and its scripts):

* The game's scripts send a moment number (action 0xD4) at touchdowns, field goals, sacks, first downs, turnovers, the
  end of a quarter and so on. With the user's own stadium music off, the retail routine 0x13CA40 returns 0 and the same
  script entry goes on to a random stock instrumental (key 42000, 94 takes). With it on, the routine plays the user's
  clip and returns 2, which ends the entry.
* This owner points the action table's row (0xA901AC, 4 bytes of data) at its own routine. When the home club, or the
  shared set, has a clip for the moment, the clip streams through the same player and the entry ends. Without a clip the
  entry goes on as in retail. The user's own stadium music always wins: with it on, only the retail routine runs.
* At a touchdown the stadium announcer's short "Touchdown, <club>!" comes first and the clip follows when it has ended.
  The game's own long recording (the same call with music) gives way. The booth has its own player and is never touched.
* Third down with the visitors on offense, and the opening kickoff, have no retail moment. The new-down routine's tail
  jump (0x94A7A) calls this owner first. A third down plays once, not again after a penalty or a timeout. The game fades
  stadium sound itself when the offense is set (0x9F5E0, one second) and after the play (three seconds).
* The clips are new files appended to the disc's archive, one per club (``stsndNN.bin``, mono 22,050 Hz Xbox ADPCM, the
  song bank's format). No existing file, song or stock piece changes.
* Super Bowl and Pro Bowl use the shared set only.

One fixed page, 0x154F000: code and the clip table, never written. The 160 bytes of state are a separate data request.
"""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

from . import nfl2k5_stadium_sound_code as runtime
from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = space.STADIUM_SOUND_OWNER
STATE_OWNER = space.STADIUM_SOUND_STATE_OWNER
CODE_VA, CODE_SIZE = space.STADIUM_SOUND_VA, space.STADIUM_SOUND_SIZE
STATE_SIZE = space.STADIUM_SOUND_STATE_REQUEST[2]
REQUESTS = (space.STADIUM_SOUND_REQUEST, space.STADIUM_SOUND_STATE_REQUEST)
BUILD_CAPTION = "Real stadium sounds"

CONFIG_MAGIC, CONFIG_VERSION = 0x444E5353, 1
TABLE_AT, ROWS, CLIPS, CLIP_BYTES = 0x5C0, 33, 11, 6
TABLE_BYTES = ROWS * CLIPS * CLIP_BYTES
SHARED_ROW, TEXANS_ROW, TEXANS_ID = 32, 31, 37
BLOCK, BLOCK_SAMPLES, RATE = 36, 64, 22050
SECTOR = 2048
MOMENTS = ("TD", "FGP", "SCK", "1st", "2pt", "SFT", "FUM", "INT", "PKR", "INC", "LOP", "M2P", "MFP", "EOQ", "EOG", "STD",
           "2MN", "3RD", "KO")
EMPTY_CLIP = b"\xff" + bytes(CLIP_BYTES - 1)

ACTION_ROW, RETAIL_ACTION = 0xA901AC, 0x13CA40        # script action 0xD4's start routine
POLL_ROW, RETAIL_POLL = 0xA901B0, 0x13C870            # the same action's "still running?" routine
NEW_DOWN_SITE, RETAIL_NEW_DOWN = 0x94A7A, bytes.fromhex("e991f51200")   # jmp 0x1C4010
# Retail code the runtime calls or whose behaviour it relies on: anything else there is refused.
GUARDS = (("moment routine", 0x13CA40, 0xC9), ("stadium music player", 0x254EB0, 0x141), ("stop", 0x254E20, 0x44),
          ("finished callback", 0x254DD0, 0x26), ("request", 0x245420, 0x144), ("loudness", 0x13C880, 0x2D),
          ("fade", 0x13C250, 0x3B), ("set fade", 0x9F5E0, 0x32), ("new down head", 0x94A70, 0x0A),
          ("action row argument", 0xA901A8, 4),
          ("speak and wait", 0x13BD20, 0x190), ("club of a line", 0x67120, 0x120), ("lines by club", 0xA83D60, 0x58))
GUARD_SHA256 = "16e0293a468624c661900f871ba42069dcefe9af7464be8e84c8acf4cbdf74cd"

_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, AttributeError)


class StadiumSoundError(ValueError):
    """Unsupported executable, a foreign or mixed installation, or clips that do not fit."""


def _require(ok, message):
    if not ok:
        raise StadiumSoundError(message)


@dataclass(frozen=True)
class Clip:
    """One sound: the club row, the moment index and its ADPCM bytes (whole 36-byte blocks)."""
    row: int
    moment: int
    data: bytes
    lead: bool = False      # goes first at its moment in each game


def row_for(identity: int) -> int:
    """The clip row of a team record's identity number (+0x118)."""
    return identity if 0 <= identity < 31 else TEXANS_ROW if identity == TEXANS_ID else SHARED_ROW


def file_name(row: int) -> str:
    return f"stsnd{row:02d}.bin"


def layout(clips: Iterable[Clip]) -> tuple[bytes, dict[int, bytes]]:
    """(the clip table, {row: the club's file}): clips back to back in the order given, each file padded to a sector."""
    rows: dict[int, list[Clip]] = {}
    for clip in clips:
        _require(0 <= clip.row < ROWS and 0 <= clip.moment < len(MOMENTS), "a clip names an unknown club or moment")
        _require(len(clip.data) > 0 and len(clip.data) % BLOCK == 0, "a clip is not whole ADPCM blocks")
        rows.setdefault(clip.row, []).append(clip)
    table = bytearray(EMPTY_CLIP * (ROWS * CLIPS))
    files = {}
    for row, items in sorted(rows.items()):
        _require(len(items) <= CLIPS, f"club {row} has {len(items)} clips; {CLIPS} fit")
        at, body = 0, bytearray()
        for index, clip in enumerate(items):
            count = len(clip.data) // BLOCK
            _require(at + count <= 0xFFFF, f"club {row}'s sounds are too long")
            struct.pack_into("<BBHH", table, (row * CLIPS + index) * CLIP_BYTES, clip.moment, int(clip.lead), at, count)
            body += clip.data
            at += count
        files[row] = bytes(body) + bytes(-len(body) % SECTOR)
    return bytes(table), files


def table_rows(table: bytes) -> dict[int, list[tuple[int, int, int]]]:
    """{row: [(moment, first block, blocks)]} of a clip table; refuses a malformed one."""
    _require(len(table) == TABLE_BYTES, "clip table size")
    out: dict[int, list[tuple[int, int, int]]] = {}
    for index in range(ROWS * CLIPS):
        raw = table[index * CLIP_BYTES:(index + 1) * CLIP_BYTES]
        if raw == EMPTY_CLIP:
            continue
        moment, flags, start, count = struct.unpack("<BBHH", raw)
        _require(moment < len(MOMENTS) and flags in (0, 1) and count > 0 and start + count <= 0xFFFF, "foreign clip table")
        out.setdefault(index // CLIPS, []).append((moment, start, count))
    return out


def labels() -> dict[str, int]:
    return {name: CODE_VA + offset for name, offset in runtime.LABELS.items()}


def code_for(table: bytes, state_va: int) -> bytes:
    """The code page: the relocated runtime, the clip table at TABLE_AT, int3 elsewhere."""
    out = bytearray(runtime.CODE)
    for offset, kind, symbol, value in runtime.RELOCATIONS:
        _require(symbol == "code", "unexpected stadium sound relocation")
        target = CODE_VA + value + struct.unpack_from("<i", out, offset)[0]
        if kind == 2:
            target -= CODE_VA + offset
        struct.pack_into("<I", out, offset, target & 0xFFFFFFFF)
    struct.pack_into("<4I", out, runtime.LABELS["ss_config"], CONFIG_MAGIC, CONFIG_VERSION, state_va, CODE_VA + TABLE_AT)
    _require(len(out) <= TABLE_AT and len(table) == TABLE_BYTES and TABLE_AT + TABLE_BYTES <= CODE_SIZE,
             "the stadium sound page overflows")
    return (bytes(out).ljust(TABLE_AT, b"\xcc") + table).ljust(CODE_SIZE, b"\xcc")


def sites() -> list[tuple[str, int, bytes, bytes]]:
    """(label, va, retail bytes, patched bytes)."""
    entry = labels()
    return [("moment action", ACTION_ROW, struct.pack("<I", RETAIL_ACTION), struct.pack("<I", entry["ss_moment"])),
            ("moment poll", POLL_ROW, struct.pack("<I", RETAIL_POLL), struct.pack("<I", entry["ss_moment_poll"])),
            ("new down", NEW_DOWN_SITE, RETAIL_NEW_DOWN,
             b"\xe9" + struct.pack("<i", entry["ss_new_down_stub"] - NEW_DOWN_SITE - 5))]


def guard_digest(image: XbeImage) -> str:
    digest = hashlib.sha256()
    for _name, va, size in GUARDS:
        digest.update(image.read(va, size))
    return digest.hexdigest()


def allocations(payload: bytes) -> dict[str, dict]:
    if space.status(payload) != "applied":
        return {}
    rows = {r["owner"]: r for r in space.layout(payload)["allocations"] if r["owner"] in (OWNER, STATE_OWNER)}
    if not rows:
        return {}
    _require(set(rows) == {OWNER, STATE_OWNER}
             and (rows[OWNER]["kind"], rows[OWNER]["va"], rows[OWNER]["size"]) == ("code", CODE_VA, CODE_SIZE)
             and (rows[STATE_OWNER]["kind"], rows[STATE_OWNER]["size"]) == ("data", STATE_SIZE),
             "foreign stadium sound allocation")
    # the state is written while the game runs: it may not share a page with code (xemu's self-modifying code checks)
    state = rows[STATE_OWNER]["va"]
    pages = range(state & -space.PAGE, state + STATE_SIZE, space.PAGE)
    _require(not any(r["kind"] == "code" and r["va"] < page + space.PAGE and r["va"] + r["size"] > page
                     for r in space.layout(payload)["allocations"] for page in pages),
             "the stadium sound state would share a page with code")
    return rows


def _recognize(payload: bytes) -> tuple[str, bytes | None]:
    _require(space.status(payload) != "foreign", "foreign XBE geometry, owner seal or section digest")
    image = XbeImage(payload)
    _require(guard_digest(image) == GUARD_SHA256, "the stadium music code is not the game's own")
    found = allocations(payload)
    here = [image.read(va, len(before)) for _label, va, before, _after in sites()]
    retail = all(raw == site[2] for raw, site in zip(here, sites()))
    page = image.read(CODE_VA, CODE_SIZE) if found else b"\xcc" * CODE_SIZE
    if page == b"\xcc" * CODE_SIZE:
        _require(retail, "a stadium sound site is not retail")
        return "retail", None
    table = page[TABLE_AT:TABLE_AT + TABLE_BYTES]
    table_rows(table)
    _require(page == code_for(table, found[STATE_OWNER]["va"])
             and image.read(found[STATE_OWNER]["va"], STATE_SIZE) == bytes(STATE_SIZE)
             and all(raw == site[3] for raw, site in zip(here, sites())), "foreign stadium sound installation")
    return "applied", table


def status(payload: bytes) -> str:
    """'retail', 'applied' or 'foreign'."""
    try:
        return _recognize(payload)[0]
    except _ERRORS:
        return "foreign"


def installed_table(payload: bytes) -> bytes | None:
    return _recognize(payload)[1]


def reservations(payload: bytes | None = None) -> list[dict]:
    rows = [r for r in space.reservations(payload) if r["owner"] in (OWNER, STATE_OWNER)] if payload is not None else []
    return rows + [dict(owner=OWNER, start=hex(va), end=hex(va + len(before)), size=len(before),
                        basis="pinned live " + label + "; not a cave") for label, va, before, _after in sites()]


def apply(payload: bytes, table: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Install the runtime with ``table`` (``layout``). The same table again is a no-op; another one is refused."""
    try:
        state, installed = _recognize(payload)
    except _ERRORS as exc:
        raise StadiumSoundError(f"foreign or mixed stadium sound input: {exc}") from exc
    common = dict(owner=OWNER, experimental=True, code_va=hex(CODE_VA),
                  code_bytes=len(runtime.CODE), clips=sum(map(len, table_rows(table).values())))
    if state == "applied":
        _require(installed == table, "other stadium sounds are already installed")
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    before = payload
    if space.status(payload) == "retail":
        payload, allocation = space.apply(payload, REQUESTS, scaleout=True)
    else:
        _require(space.is_scaleout(payload), "stadium sounds need the scale-out allocator")
        present = {(r["owner"], r["kind"]) for r in space.layout(payload)["allocations"]}
        missing = [r for r in REQUESTS if r[:2] not in present]
        payload, allocation = space.extend_scaleout(payload, missing) if missing else (payload, {})
    found = allocations(payload)
    _require(bool(found), "the stadium sound page was not reserved")
    payload, _ = space.install_code(payload, OWNER, code_for(table, found[STATE_OWNER]["va"]))
    image, buf = XbeImage(payload), bytearray(payload)
    touched = []
    for label, va, old, new in sites():
        at = image.offset(va, len(old))
        _require(bytes(buf[at:at + len(old)]) == old, f"stadium sound site {label} ({va:#x}) is not retail")
        buf[at:at + len(old)] = new
        touched.append(va)
    for section in _sections(buf):
        if any(section.virtual_address <= va < section.virtual_address + section.raw_size for va in touched):
            buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    _require(status(result) == "applied" and space.status(result) == "applied", "stadium sound read-back failed")
    return result, dict(common, status="applied", before_sha256=hashlib.sha256(before).hexdigest(),
                        after_sha256=hashlib.sha256(result).hexdigest(), file_growth=len(result) - len(before),
                        changed_bytes=space.count_differing_bytes(before, result), allocation=allocation,
                        edits=[dict(label=n, va=hex(v), before=o.hex(), after=w.hex()) for n, v, o, w in sites()])


def appended_files(files: Mapping[int, bytes]) -> Sequence[tuple[str, bytes]]:
    """The new archive files for ``nfl2k5_historic_styles.rewrite_archive``."""
    return [(file_name(row), data) for row, data in sorted(files.items())]
