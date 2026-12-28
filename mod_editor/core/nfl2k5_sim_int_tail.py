"""Simulated interceptions: the real roll's scale and a season-line feedback (b81 sim-int-tail, owner s47int_tail).

Stream items I40 ("too many interceptions in simulated seasons") and its tail: 15+ interception quarterbacks and
30-interception seasons. Rides with Simulated season realism (``nfl2k5_sim_realism``), like the simulated game outcomes.

Where a simulated interception is decided. The scheduled simulator resolves an incomplete pass at ``0x108CF4``:

    p = D * min(max(0.01, 0.085 - s), 0.085 - (0.01 * game INTs + 0.25 * f(field))) + h,   INT when rand < p

with ``D`` the defense factor in ``[esp+0x34]``, ``s`` the pass contest score in ``[esp+0x10]`` (the thrower's ratings
enter here) and ``h`` 0.3 on a desperation heave (``[esp+0x30]``), else 0. The game's draw is taken at ``0x108D7E`` and
compared at ``0x108D93``. The beta 81 ``0x102C83`` "interception" lever of ``nfl2k5_sim_realism`` is the FUMBLE contest
``0x102AD0`` (its callers are the run commit, the sack/scramble path and the completed-pass path; on the stored panels
forced fumbles track the dial, 435 / 402 / 354 / 319 a season at 1.35 / 1.25 / 1.10 / 1.0, while the interception rate
does not move), so it never shaped interceptions.

Where it runs. ``0x108D83`` sits in the scheduled simulator's pass handler (``0x108240``, entry 5 of the simulator's
play-handler table at ``0xA96930``, dispatched at ``0x105025`` on the simulator's play state ``[0xA971B8]``); played games
do not use it. The page also checks the game mode word ``[0xE5FF80]`` and changes nothing unless it is 4 (a franchise
game the CPU simulates), the same gate the simulated QB injury option's pass contest uses.

What this owner changes. The 8 bytes at ``0x108D83`` (``fld [esp+0x34] ; fmul [esp+0x10]``, the product ``D * q``) call
the page instead, which leaves ``D * q * SCALE`` (times ``DAMP`` when the thrower's season line is running hot) on the
x87 stack exactly where the game expects it; the heave term, the game's draw and every later byte are untouched.

* ``SCALE`` moves the league rate: the simulator throws about 35 passes a club-game against the NFL's 33, and its
  starters play whole seasons (15 a season over 550 attempts against about 9), so its team interceptions ran 15.0 a
  season against 12.9.
* The feedback is the season form of the game's own per-game rule (each interception already taken in a game lowers the
  next one's ceiling by 0.01): when the thrower's regular-season line already holds more than
  ``FEEDBACK_ALLOWANCE + FEEDBACK_RATE * attempts`` interceptions, his next interception chance is multiplied by ``DAMP``.
  A real club that sees its quarterback throwing one away every 25 passes calls safer passes; the stored panels show the
  15+ seasons were the clubs' intended starters (91 percent opening QB1, the backup rated lower in 90 percent), so the
  fix is the passer's rate, not who starts. Passers under the line are never touched.

Deterministic and save-safe. The page keeps no state and draws no random number: the only input besides the game's own
registers is the thrower's regular-season line, read through the game's stat getter ``0x14EE40`` (fields 6 and 10, with
the stat class ``[0xBD7F98]`` held at 0 for the read and restored, as the quarterback room does). That line lives in the
franchise save, so a mid-season save and load gives the feedback exactly the same input, and an older save (or a save
from a disc without this owner) carries nothing this owner needs. The page is code and read-only constants; nothing
writes into it.
"""
from __future__ import annotations

import hashlib
import struct
from typing import Mapping

from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = space.SIM_INT_TAIL_OWNER
CODE_VA = space.SIM_INT_TAIL_VA
CODE_SIZE = space.SIM_INT_TAIL_SIZE
REQUESTS = (space.SIM_INT_TAIL_REQUEST,)
BUILD_CAPTION = "Simulated interceptions: league rate and the bad-season cap (with Simulated season realism)"
HELP_TEXT = ("EXPERIMENTAL. In games the CPU simulates, interceptions move to the modern NFL rate, and a passer whose "
             "season is already running at more than about one interception every 36 throws gets fewer of the next "
             "ones, so 25 to 35 interception seasons become rare. Played games, ratings and saves are unchanged.")

REVISION = 1
SCALE = 0.88                 # league rate: D * q * SCALE
DAMP = 0.25                  # the hot passer's next interception chance is multiplied by this
FEEDBACK_ALLOWANCE = 2       # interceptions allowed beyond the rate line before the damp applies
FEEDBACK_RATE_PER_1000 = 28  # the rate line: 28 interceptions per 1,000 attempts (2.8 percent, a poor NFL starter)

SITE = 0x00108D83
SITE_RETAIL = bytes.fromhex("d9442434d84c2410")      # fld dword [esp+0x34] ; fmul dword [esp+0x10]
SITE_LEN = len(SITE_RETAIL)
SIM_MODE = 0x00E5FF80        # game mode word: 4 = the franchise scheduled-game simulator (nfl2k5_sim_realism.SIM_MODE)
FN_SEASON_STAT = 0x0014EE40  # ECX = player, EDX = field -> EAX (signed 16-bit, sign-extended); the regular-season class
STAT_CLASS = 0x00BD7F98      # 0 = regular season
FIELD_ATTEMPTS, FIELD_INTERCEPTIONS = 6, 10
# The interception roll's retail bytes around the site, by sha256. 0x108D8B..0x108D92 (I40's retired site, restored by
# nfl2k5_sim_realism.apply) is outside both spans, so a disc I40 built reads "retail" here, never foreign.
GUARDS = (
    ("roll_head", 0x00108CF4, SITE - 0x00108CF4, "22eef5c617cecfc938f13fbf3c93634dc4c93eee62ec3a3bfad727ec3fe66895"),
    ("roll_tail", 0x00108D93, 0x00108DA0 - 0x00108D93, "a872b8cacf35c5d2fa2b105f8f6f51a7614845df822028294081fa1212fd92e3"),
    ("stat_getter", FN_SEASON_STAT, 0x10, "5793a7ed0d1e410fc270486b106b06f6dacaf4fdd16beaac210bcf5a2fdb6b21"),
)

CONFIG_OFF = 0x100
CONFIG = struct.Struct("<4sIffii")
CONFIG_MAGIC = b"S47I"

_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, AttributeError)


class SimIntTailError(ValueError):
    """Unsupported executable, foreign or mixed installation."""


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise SimIntTailError(message)


def _u32(value: int) -> bytes:
    return struct.pack("<I", value & 0xFFFFFFFF)


def _rel(at_end: int, target: int) -> bytes:
    return struct.pack("<i", target - at_end)


def config_bytes(scale=None, damp=None, allowance=None, rate_per_1000=None) -> bytes:
    """The page's read-only constants block (page + 0x100)."""
    return CONFIG.pack(CONFIG_MAGIC, REVISION, SCALE if scale is None else scale, DAMP if damp is None else damp,
                       1000 * (FEEDBACK_ALLOWANCE if allowance is None else allowance),
                       FEEDBACK_RATE_PER_1000 if rate_per_1000 is None else rate_per_1000)


def code_for(code_va: int = CODE_VA, **constants) -> bytes:
    """The page: the thunk the site calls, then the constants block at +0x100, 0xCC after."""
    cfg = code_va + CONFIG_OFF
    scale, damp, allowance, rate = cfg + 8, cfg + 12, cfg + 16, cfg + 20
    out = bytearray()

    def emit(b):
        out.extend(b)

    def call(target):
        emit(b"\xe8" + _rel(code_va + len(out) + 5, target))

    # Franchise simulated games only (game mode 4, as the QB injury option's pass contest checks): any other mode gets
    # the retail product D * q, so no played game and no other mode's simulation ever changes.
    emit(b"\x83\x3d" + _u32(SIM_MODE) + b"\x04")            # cmp dword [mode],4
    emit(b"\x74\x09")                                       # je sim
    emit(b"\xd9\x44\x24\x38")                               # fld dword [esp+0x38]   D  (caller esp+0x34)
    emit(b"\xd8\x4c\x24\x14")                               # fmul dword [esp+0x14]  q  (caller esp+0x10)
    emit(b"\xc3")                                           # ret
    emit(b"\x60")                                           # sim: pushad
    emit(b"\x31\xf6")                                       # xor esi,esi            no damp
    emit(b"\x85\xed")                                       # test ebp,ebp           the thrower
    jz_no_line = len(out)
    emit(b"\x74\x00")                                       # jz no_line (patched)
    emit(b"\x8b\x3d" + _u32(STAT_CLASS))                    # mov edi,[class]
    emit(b"\x85\xff")                                       # test edi,edi
    emit(b"\x74\x0a")                                       # jz +10
    emit(b"\xc7\x05" + _u32(STAT_CLASS) + _u32(0))          # mov dword [class],0  (regular season)
    emit(b"\x8b\xcd")                                       # mov ecx,ebp
    emit(b"\xba" + _u32(FIELD_ATTEMPTS))                    # mov edx,6
    call(FN_SEASON_STAT)
    emit(b"\x8b\xd8")                                       # mov ebx,eax            attempts
    emit(b"\x8b\xcd")                                       # mov ecx,ebp
    emit(b"\xba" + _u32(FIELD_INTERCEPTIONS))               # mov edx,10
    call(FN_SEASON_STAT)                                    # eax = interceptions
    emit(b"\x85\xff")                                       # test edi,edi
    emit(b"\x74\x06")                                       # jz +6
    emit(b"\x89\x3d" + _u32(STAT_CLASS))                    # mov [class],edi      restore
    emit(b"\x69\xc0" + _u32(1000))                          # imul eax,eax,1000
    emit(b"\x0f\xaf\x1d" + _u32(rate))                      # imul ebx,[rate]
    emit(b"\x2b\xc3")                                       # sub eax,ebx
    emit(b"\x3b\x05" + _u32(allowance))                     # cmp eax,[allowance]
    emit(b"\x7e\x01")                                       # jle no_line
    emit(b"\x46")                                           # inc esi                damp
    out[jz_no_line + 1] = len(out) - (jz_no_line + 2)
    # no_line: D * q * scale (* damp) on top of the game's draw, as the replaced fld/fmul left it
    emit(b"\xd9\x44\x24\x58")                               # fld dword [esp+0x58]   D  (caller esp+0x34)
    emit(b"\xd8\x4c\x24\x34")                               # fmul dword [esp+0x34]  q  (caller esp+0x10)
    emit(b"\xd8\x0d" + _u32(scale))                         # fmul [scale]
    emit(b"\x85\xf6")                                       # test esi,esi
    emit(b"\x74\x06")                                       # jz done
    emit(b"\xd8\x0d" + _u32(damp))                          # fmul [damp]
    emit(b"\x61")                                           # done: popad
    emit(b"\xc3")                                           # ret
    _require(len(out) <= CONFIG_OFF, "the interception thunk overruns its constants block")
    page = bytes(out).ljust(CONFIG_OFF, b"\xcc") + config_bytes(**constants)
    return page.ljust(CODE_SIZE, b"\xcc")


def site_bytes(code_va: int = CODE_VA) -> bytes:
    return b"\xe8" + _rel(SITE + 5, code_va) + b"\x90" * (SITE_LEN - 5)


def sites(code_va: int = CODE_VA) -> list[tuple[str, int, bytes, bytes]]:
    return [("int_roll", SITE, SITE_RETAIL, site_bytes(code_va))]


def allocations(payload: bytes) -> dict[str, dict]:
    if space.status(payload) != "applied":
        return {}
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    if not rows:
        return {}
    _require(len(rows) == 1 and rows[0]["kind"] == "code" and rows[0]["va"] == CODE_VA and rows[0]["size"] == CODE_SIZE,
             "foreign simulated interception allocation")
    return {"code": rows[0]}


def guard_digest(image: XbeImage, va: int, size: int) -> str:
    return hashlib.sha256(image.read(va, size)).hexdigest()


def _check_guards(image: XbeImage) -> None:
    for name, va, size, digest in GUARDS:
        _require(guard_digest(image, va, size) == digest, f"foreign simulated interception roll: {name} ({va:#x})")


def _recognize(payload: bytes) -> tuple[str, dict | None]:
    _require(space.status(payload) != "foreign", "foreign XBE geometry, owner seal or section digest")
    image = XbeImage(payload)
    _check_guards(image)
    found = allocations(payload)
    if not found:
        _require(image.read(SITE, SITE_LEN) == SITE_RETAIL, "the simulated interception roll is not retail")
        return "retail", None
    code_va = found["code"]["va"]
    blob = image.read(code_va, CODE_SIZE)
    if blob == b"\xcc" * CODE_SIZE:
        _require(image.read(SITE, SITE_LEN) == SITE_RETAIL, "the simulated interception roll is not retail")
        return "retail", found
    site = image.read(SITE, SITE_LEN)
    _require(site == site_bytes(code_va), "the simulated interception roll is foreign")
    if blob == code_for(code_va):
        return "applied", found
    for name, constants in PREVIOUS_REVISIONS.items():
        if blob == code_for(code_va, **constants):
            return "previous", dict(found, revision=name)
    _require(False, "foreign simulated interception page")
    return "foreign", None


# Earlier revisions' constants (none shipped yet). A retuned constant makes a new revision: freeze the old values here so
# a disc built with them reads "previous" and is updated in place.
PREVIOUS_REVISIONS: dict[str, dict] = {}


def status(payload: bytes) -> str:
    try:
        return _recognize(payload)[0]
    except _ERRORS:
        return "foreign"


def read_settings(payload: bytes) -> dict:
    state, found = _recognize(payload)
    out = {"status": state, "owner": OWNER}
    if found and state in ("applied", "previous"):
        magic, revision, scale, damp, allowance, rate = CONFIG.unpack_from(
            XbeImage(payload).read(found["code"]["va"] + CONFIG_OFF, CONFIG.size))
        out.update(revision=revision, scale=round(scale, 6), damp=round(damp, 6), allowance=allowance // 1000,
                   rate_per_1000=rate)
    return out


def reservations(payload: bytes | None = None) -> list[dict]:
    rows = [r for r in space.reservations(payload) if r["owner"] == OWNER] if payload is not None else []
    return rows + [dict(owner=OWNER, start=hex(SITE), end=hex(SITE + SITE_LEN), size=SITE_LEN,
                        basis="pinned live int_roll; not a cave")]


def _reserve(payload: bytes) -> tuple[bytes, dict]:
    if space.status(payload) == "retail":
        return space.apply(payload, REQUESTS, scaleout=True)
    _require(space.is_scaleout(payload), "simulated interceptions need the scale-out allocator")
    existing = {(r["owner"], r["kind"]) for r in space.layout(payload)["allocations"]}
    missing = [r for r in REQUESTS if r[:2] not in existing]
    return space.extend_scaleout(payload, missing) if missing else (payload, {})


def _write_sites(payload: bytes, edits) -> bytes:
    image = XbeImage(payload)
    buf = bytearray(payload)
    touched = set()
    for _label, va, old, new in edits:
        off = image.offset(va, len(old))
        buf[off:off + len(old)] = new
        touched.add(va)
    for section in _sections(buf):
        if any(section.virtual_address <= va < section.virtual_address + section.raw_size for va in touched):
            buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    return bytes(buf)


def apply(payload: bytes, **constants) -> tuple[bytes, Mapping[str, object]]:
    """Install the current revision, update a previous one in place, or replay an identical installation.
    ``constants`` (scale, damp, allowance, rate_per_1000) exist for calibration probes only; the Studio passes none."""
    try:
        state, found = _recognize(payload)
    except _ERRORS as exc:
        raise SimIntTailError(f"foreign/mixed simulated interception input: {exc}") from exc
    common = dict(owner=OWNER, revision=REVISION, code_va=hex(CODE_VA), site=hex(SITE),
                  scale=SCALE, damp=DAMP, allowance=FEEDBACK_ALLOWANCE, rate_per_1000=FEEDBACK_RATE_PER_1000)
    if constants:
        common.update(probe_constants=dict(constants))
    if state == "applied" and not constants:
        return payload, dict(common, status="already_applied", already_applied=True, changed_bytes=0, edits=[])
    before = payload
    previous_page = None
    if state in ("applied", "previous"):
        previous_page = XbeImage(payload).read(found["code"]["va"], CODE_SIZE)
        alloc_receipt = {}
    else:
        payload, alloc_receipt = _reserve(payload)
        found = allocations(payload)
    code_va = found["code"]["va"]
    page = code_for(code_va, **constants)
    payload, _ = space.install_code(payload, OWNER, page, previous=previous_page)
    image = XbeImage(payload)
    edits = []
    for label, va, old, new in sites(code_va):
        now = image.read(va, len(old))
        _require(now in (old, new), f"simulated interception site {label} ({va:#x}) is not retail")
        edits.append((label, va, now, new))
    result = _write_sites(payload, edits)
    expected = "applied" if not constants else None
    if expected:
        _require(status(result) == "applied" and space.status(result) == "applied",
                 "simulated interception postcondition failed")
    return result, dict(
        common, status="applied", already_applied=False, upgraded_from=state if state == "previous" else None,
        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
        changed_bytes=space.count_differing_bytes(before, result), file_growth=len(result) - len(before),
        allocation=alloc_receipt,
        edits=[dict(label=lbl, va=hex(va), before=old.hex(), after=new.hex()) for lbl, va, old, new in edits],
        reservations=reservations(result))


def remove(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Restore the site to retail and fill the page with 0xCC (the reservation stays)."""
    state, found = _recognize(payload)
    if state == "retail":
        return payload, dict(owner=OWNER, status="retail", changed_bytes=0)
    code_va = found["code"]["va"]
    payload2, _ = space.install_code(payload, OWNER, b"\xcc" * CODE_SIZE,
                                     previous=XbeImage(payload).read(code_va, CODE_SIZE))
    result = _write_sites(payload2, [(label, va, new, old) for label, va, old, new in sites(code_va)])
    _require(status(result) == "retail", "simulated interception removal postcondition failed")
    return result, dict(owner=OWNER, status="retail", changed_bytes=space.count_differing_bytes(payload, result))


__all__ = ["OWNER", "CODE_VA", "CODE_SIZE", "REQUESTS", "BUILD_CAPTION", "HELP_TEXT", "REVISION", "SCALE", "DAMP",
           "FEEDBACK_ALLOWANCE", "FEEDBACK_RATE_PER_1000", "SITE", "SITE_RETAIL", "GUARDS", "SimIntTailError",
           "code_for", "config_bytes", "site_bytes", "sites", "allocations", "status", "read_settings", "reservations",
           "apply", "remove", "PREVIOUS_REVISIONS"]
