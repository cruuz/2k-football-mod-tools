"""CPU kicker range for games a person plays (executable patch, a small allocated helper, xemu-only).

EXPERIMENTAL / UNWITNESSED.  Rides with the kicking fixes (``kick_rules`` or ``kick_power``) and the CPU kick aim repair.

What the game did (retail ``default.xbe``; the beta 81 standard edition the same).
* A place kick's distance comes from two ``.rdata`` curve tables (meter fill -> yards at ``0x50B4F0``, kicker power ->
  factor at ``0x50B514``), read by the launch routine ``FUN_003147A0`` (power lookup ``call 0x1B0AE0`` at ``0x3148C2``)
  for every place kick, a person's and the CPU's alike, less a random 0 to 4 yards (``0x4F0F58``).  The kicking fixes
  scale those tables (a 70-yard ceiling for a 99 leg); a CPU kicker fills the meter to about 0.97, so Joshua Karty
  (power 79, accuracy 72) reaches about 58 yards less the random loss: from 54 yards he made 14 of 64, from 57 1 of 64
  (b81 evidence ``e16-kickers/played-native-nov19``).
* Whether the CPU tries a field goal at all is the range routine ``FUN_0018B120`` (the play-calling AI's fourth-down
  and end-of-half logic, 14 callers; it never feeds a kick): meter(1.0) x power(kicker) on the same tables, compared
  with the kick's distance.  The kicking fixes point its four table operands at retail copies (``cpu_fg_range`` retail),
  so the CPU attempts only within its retail range (Karty 54 yards).  NFL 2025: 55-59 yard tries are 8.5% of field
  goal attempts and are made 66.3%; 50-54 72.4%; 60+ 54.5%.

The patch, CPU only.  A person's kicks keep every byte of today's path: the helper multiplies nothing unless the
kicker's controller word is -1 (unassigned: the CPU kicks) AND his team's human flag ``[team+0x30]`` is clear (the same
test the aim routine's 1.5x case reads), so a person's own kicks, and a CPU-controlled kick by a person's team, are
unchanged.
* Launch (``0x3148C2``: ``call 0x1B0AE0`` -> ``call launch_power``): the live power factor times ``LAUNCH_UPLIFT`` for a
  CPU kicker of a CPU team.
* Decision (``0x18B1EE``: ``fmul [esp+8] ; fstp [esp+8]`` -> ``call decide`` + 3 nops): for a CPU team the routine's range
  becomes the live tables' full-meter range times ``DECIDE_FACTOR`` (the uplift less a margin for the meter fill and the
  random loss, so the CPU tries what it can reach), never more than ``CAP_YARDS``; a person's team keeps the retail-copy
  range byte for byte.

One allocation (``REQUESTS``, a late pool owner: it moves nobody) holds both helpers and their constants.  Retail
(``remove``) restores the two sites and empties the helper (the allocation stays, as for the other late owners).
"""
from __future__ import annotations

import hashlib
import struct
from typing import Mapping

OWNER = "nfl2k5_cpu_kick_range"
BUILD_CAPTION = "CPU kicker range (with the kicking fixes)"
HELP_TEXT = ("In games you play, a CPU club's kicker kicks about 2% farther, and the CPU's play calling reads the range "
             "its kicker really has with the kicking fixes. Your own kicks, and any kick by your team, are unchanged.")
CODE_SIZE = 192
LAUNCH_ENTRY, DECIDE_ENTRY = 0x00, 0x30
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)    # = nfl2k5_xbe_space.CPU_KICK_RANGE_REQUEST

# ---- calibration levers (nflverse 2025 by distance band; b81 sim-kickoff STATUS / REVIEW_ME) -------------------------
# Fitted (b81 sim-kickoff sc3/): the native E16 kick panel (Rams CPU Karty, the CPU aim repair on, 32 seeds a distance)
# gives his makes by distance under each uplift (1.00: 26/32 to 50 yd, 52: 23, 54: 12, 56: 5; 1.02: 52: 26, 54: 21, 55: 12;
# 1.04: 54: 25, 56: 13, 58: 6); a model of the 32 club kickers (standard roster ratings on kick_rules' 70-yard tables,
# scaled to Karty's native range) with those reach curves then picks the levers against nflverse 2025: fourth-down field
# goal (vs punt) share 50-54 98%, 55-59 44%, 60-64 3%, 65+ none; makes 50-54 72.4%, 55-59 66.3%, 60+ 54.5%. The model
# gives shares 97% / 52% / 6% / 0 and makes 77% / 71% / 75% (it keeps the aim's make rate flat with distance, so its
# long makes are high). Real routine on the captured game: Karty's range 53.8 -> 54.5 yards.
LAUNCH_UPLIFT = 1.02        # CPU kicker of a CPU team: the power factor x this
DECIDE_FACTOR = 0.95        # CPU team: the decision range = the live full-meter range x this (a margin for the meter's
                            # ~0.97 fill and the random 0-4 yard loss, so the CPU tries what it can reach)
CAP_YARDS = 60.0            # CPU team: never decide on a longer try than this (a real-world range)
YARD_CM = 91.44

# ---- executable facts (retail; the beta 81 standard edition the same) --------------------------------------------------
INTERP = 0x001B0AE0                 # table interpolation: ecx = pairs, edx = count, [esp+4] = x; ret 4
FG_METER_COUNT, FG_METER_PAIRS = 0x0050B4F0, 0x0050B4F4
FG_POWER_COUNT, FG_POWER_PAIRS = 0x0050B514, 0x0050B518
LAUNCH_SITE = 0x003148C2            # FUN_003147A0: call 0x1B0AE0 (the power factor); esi = the kicker actor
LAUNCH_RETAIL = b"\xe8" + struct.pack("<i", INTERP - (LAUNCH_SITE + 5))
RANGE_SITE = 0x0018B1EE             # FUN_0018B120: fmul [esp+8] ; fstp [esp+8]  (edi = the team)
RANGE_RETAIL = bytes.fromhex("d84c2408d95c2408")
ACTOR_CONTROLLER, ACTOR_TEAM, TEAM_HUMAN = 0x0C, 0x38, 0x30
# Guard bytes that must stay as written (the routine around each site; the range routine's four table operands may be
# retail or kick_rules' copies, so they are not guarded).
GUARDS = ((0x003148A2, bytes.fromhex("e8")), (0x003148AF, bytes.fromhex("8b1514b55000")),
          (0x003148BA, bytes.fromhex("b918b55000d91c24")), (0x003148C7, bytes.fromhex("d95c242c")),
          (0x003148CB, bytes.fromhex("8b15f0b45000")), (0x0018B125, bytes.fromhex("8bf9")),
          (0x0018B1DC, bytes.fromhex("d80d586c4e00d86c2414d91c24")), (0x0018B1F6, bytes.fromhex("d9442408")),
          (0x0018B1FB, bytes.fromhex("d8257ca35000")))


class CpuKickRangeError(ValueError):
    """The executable's CPU kick range bytes are not the retail or the patched bytes."""


def _require(condition, message):
    if not condition:
        raise CpuKickRangeError(message)


_ERRORS = (CpuKickRangeError, ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError)


def _f32(value: float) -> bytes:
    return struct.pack("<f", value)


def _rel(at: int, target: int) -> bytes:
    return struct.pack("<i", target - (at + 5))


def code_for(va: int, *, uplift: float = LAUNCH_UPLIFT, decide: float = DECIDE_FACTOR,
             cap_yards: float = CAP_YARDS) -> bytes:
    """The helper at ``va`` (source of truth: this function; layout: launch_power at +0, decide at +0x30, constants at
    +0xA0: uplift, decide, cap (cm), 0.2)."""
    from .nfl2k5_draft_ai import _Asm
    _require(1.0 <= uplift <= 1.25 and 0.80 <= decide <= 1.25 and 50.0 <= cap_yards <= 70.0, "CPU kick range levers")
    c_uplift, c_decide, c_cap, c_02 = va + 0xA0, va + 0xA4, va + 0xA8, va + 0xAC

    def u32(v):
        return struct.pack("<I", v).hex()
    # launch_power (va + 0): in place of `call 0x1B0AE0` at 0x3148C2; [esp+4] = power'; ecx/edx = the live power table;
    # esi = the kicker actor
    a = _Asm(va + LAUNCH_ENTRY)
    a.b("ff742404")                                     # push dword [esp+4]
    a.call(INTERP)                                      # st0 = the live power factor (pops its argument)
    a.b("8b460c")                                       # mov eax, [esi+0xC]  (the controller word's address)
    a.b("85c0"); a.j8("74", "done")                     # test eax, eax ; jz done
    a.b("8338ff"); a.j8("75", "done")                   # cmp dword [eax], -1 ; jne done  (a person kicks)
    a.b("8b4638")                                       # mov eax, [esi+0x38]  (his team)
    a.b("85c0"); a.j8("74", "done")                     # test eax, eax ; jz done
    a.b("83783000"); a.j8("75", "done")                 # cmp dword [eax+0x30], 0 ; jne done  (a person's team)
    a.b("d80d" + u32(c_uplift))                         # fmul dword [uplift]
    a.label("done")
    a.b("c20400")                                       # ret 4
    launch = a.assemble()
    # decide (va + 0x30): in place of `fmul [esp+8] ; fstp [esp+8]` at 0x18B1EE; st0 = the retail-copy power factor; the
    # caller's [esp+8] (meter at a full fill), [esp+0xC] (B) and [esp+0x10] (A, power' = A - 0.2 x (1 - B)) are
    # [esp+0xC], [esp+0x10] and [esp+0x14] here; edi = the team
    d = _Asm(va + DECIDE_ENTRY)
    d.b("837f3000"); d.j8("75", "human")                # cmp dword [edi+0x30], 0 ; jne human  (a person's team)
    d.b("ddd8")                                         # fstp st(0)
    d.b("d9e8")                                         # fld1
    d.b("d8642410")                                     # fsub dword [esp+0x10]  (1 - B)
    d.b("d80d" + u32(c_02))                             # fmul dword [0.2]
    d.b("d86c2414")                                     # fsubr dword [esp+0x14]  (power' = A - 0.2 x (1 - B))
    d.b("50" "d91c24")                                  # push eax ; fstp dword [esp]
    d.b("8b15" + u32(FG_POWER_COUNT) + "b9" + u32(FG_POWER_PAIRS))
    d.call(INTERP)                                      # the live power factor
    d.b("680000803f")                                   # push 1.0
    d.b("8b15" + u32(FG_METER_COUNT) + "b9" + u32(FG_METER_PAIRS))
    d.call(INTERP)                                      # the live meter at a full fill (cm)
    d.b("dec9")                                         # fmulp: the full-meter range
    d.b("d80d" + u32(c_decide))                         # fmul dword [decide]
    d.b("d905" + u32(c_cap))                            # fld dword [cap]: cap, range
    d.b("dbf1"); d.j8("72", "use_cap")                  # fcomi st, st(1) ; jb use_cap  (cap < range)
    d.b("ddd8"); d.j8("eb", "store")                    # fstp st(0): the range ; jmp store
    d.label("use_cap")
    d.b("ddd9")                                         # fstp st(1): the cap
    d.label("store")
    d.b("d95c240c" "c3")                                # fstp dword [esp+0xC] (the caller's [esp+8]) ; ret
    d.label("human")
    d.b("d84c240c" "d95c240c" "c3")                     # retail: fmul [esp+8] ; fstp [esp+8] (here +4) ; ret
    decide_code = d.assemble()
    _require(len(launch) <= DECIDE_ENTRY and DECIDE_ENTRY + len(decide_code) <= 0xA0, "CPU kick range helper overruns")
    out = launch.ljust(DECIDE_ENTRY, b"\xcc") + decide_code
    out = out.ljust(0xA0, b"\xcc") + _f32(uplift) + _f32(decide) + _f32(cap_yards * YARD_CM) + _f32(0.2)
    _require(len(out) <= CODE_SIZE, "CPU kick range helper exceeds its allocation")
    return out.ljust(CODE_SIZE, b"\xcc")




def sites(code_va: int) -> list[tuple[str, int, bytes, bytes]]:
    """(label, va, retail bytes, patched bytes)."""
    return [("launch_power", LAUNCH_SITE, LAUNCH_RETAIL, b"\xe8" + _rel(LAUNCH_SITE, code_va + LAUNCH_ENTRY)),
            ("decision_range", RANGE_SITE, RANGE_RETAIL,
             b"\xe8" + _rel(RANGE_SITE, code_va + DECIDE_ENTRY) + b"\x90" * 3)]


def _rows(payload):
    from . import nfl2k5_xbe_space as space
    if space.status(payload) == "retail":
        return {}
    return {r["kind"]: r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER}


def allocations(payload):
    rows = _rows(payload)
    _require(set(rows) == {"code"} and rows["code"]["size"] == CODE_SIZE, "missing or foreign CPU kick range allocation")
    return rows


def _levers(blob: bytes) -> dict | None:
    """The levers of an installed helper (None if it is not one this module writes)."""
    uplift, decide, cap_cm = struct.unpack_from("<3f", blob, 0xA0)
    return {"launch_uplift": round(uplift, 6), "decide_factor": round(decide, 6), "cap_yards": round(cap_cm / YARD_CM, 4)}


def _long_fg_range_site(payload: bytes) -> bytes | None:
    """b81 sim kickoff (SC3b): if nfl2k5_cpu_long_fg is validly installed, return its expected RANGE_SITE patch."""
    from . import nfl2k5_cpu_long_fg as long_fg
    return long_fg._installed_site(payload)


def _recognize(payload):
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    for va, want in GUARDS:
        _require(image.read(va, len(want)) == want, f"foreign CPU kick range prerequisite at {va:#x}")
    rows = _rows(payload)
    code_va = rows["code"]["va"] if rows else None
    if rows:
        allocations(payload)
    got = {label: image.read(va, len(retail)) for label, va, retail, _after in sites(code_va or 0)}
    long_fg_site = _long_fg_range_site(payload)
    range_delegated = long_fg_site is not None and got["decision_range"] == long_fg_site
    retail = got["launch_power"] == LAUNCH_RETAIL and (got["decision_range"] == RANGE_RETAIL or range_delegated)
    if retail:
        if rows:
            _require(image.read(code_va, CODE_SIZE) == b"\xcc" * CODE_SIZE, "foreign CPU kick range helper")
        return "retail", None
    _require(rows, "CPU kick range sites changed without the allocation")
    blob = image.read(code_va, CODE_SIZE)
    levers = _levers(blob)
    _require(blob == code_for(code_va, uplift=levers["launch_uplift"], decide=levers["decide_factor"],
                              cap_yards=levers["cap_yards"]), "foreign CPU kick range helper")
    expected = {label: after for label, _va, _r, after in sites(code_va)}
    _require(got["launch_power"] == expected["launch_power"]
             and (got["decision_range"] == expected["decision_range"] or range_delegated),
             "mixed CPU kick range sites")
    return "applied", levers


def status(payload: bytes) -> str:
    """retail / applied / foreign."""
    try:
        return _recognize(payload)[0]
    except _ERRORS:
        return "foreign"


def read_settings(payload: bytes) -> dict:
    try:
        state, levers = _recognize(payload)
    except _ERRORS:
        return {"status": "foreign"}
    return {"status": state, **(levers or {})}


def _write_sites(payload: bytes, rows) -> bytes:
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _label, va, before, after in rows:
        off = image.offset(va, len(before))
        _require(bytes(buf[off:off + len(before)]) == before, f"CPU kick range site {va:#x} is not as expected")
        buf[off:off + len(after)] = after
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    return bytes(buf)


def apply(payload: bytes, *, uplift: float = LAUNCH_UPLIFT, decide: float = DECIDE_FACTOR,
          cap_yards: float = CAP_YARDS) -> tuple[bytes, Mapping[str, object]]:
    """Install (allocating the helper as a late pool owner when the image lacks it), or replay an identical install, or
    re-set the levers of an installed helper. Refuses foreign bytes."""
    from . import nfl2k5_xbe_space as space
    try:
        state, levers = _recognize(payload)
    except _ERRORS as exc:
        raise CpuKickRangeError(f"foreign or mixed CPU kick range input: {exc}") from exc
    wanted = {"launch_uplift": round(float(_f32_round(uplift)), 6), "decide_factor": round(float(_f32_round(decide)), 6),
              "cap_yards": round(float(_f32_round(cap_yards * YARD_CM)) / YARD_CM, 4)}
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False)
    if state == "applied" and levers == wanted:
        return payload, dict(common, status="already_applied", changed_bytes=0, **levers)
    before = payload
    allocation_receipt = {}
    if not _rows(payload):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            _require(space.is_scaleout(payload), "the CPU kick range needs the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    code_va = allocations(payload)["code"]["va"]
    from .nfl2k5_cave_oracle import XbeImage
    previous = XbeImage(payload).read(code_va, CODE_SIZE)
    payload, _ = space.install_code(payload, OWNER, code_for(code_va, uplift=uplift, decide=decide, cap_yards=cap_yards),
                                    previous=None if previous == b"\xcc" * CODE_SIZE else previous)
    if state == "retail":
        long_fg_site = _long_fg_range_site(payload)
        cur_range = XbeImage(payload).read(RANGE_SITE, len(RANGE_RETAIL))
        to_write = [(label, va, retail, after) for label, va, retail, after in sites(code_va)
                    if not (label == "decision_range" and long_fg_site is not None and cur_range == long_fg_site)]
        payload = _write_sites(payload, to_write)
    result = payload
    _require(status(result) == "applied" and space.status(result) == "applied", "CPU kick range postcondition failed")
    return result, dict(common, **read_settings(result), from_state=state,
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result) + abs(len(result) - len(before)),
                        allocation=allocation_receipt, code_va=hex(code_va),
                        sites=[hex(va) for _label, va, _r, _a in sites(code_va)],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


def _f32_round(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def remove(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Retail: both sites back to their retail bytes and the helper back to its int3 fill (the allocation stays)."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    state, _levers = _recognize(payload)
    if state == "retail":
        return payload, {"owner": OWNER, "status": "retail", "changed_bytes": 0}
    before = payload
    code_va = allocations(payload)["code"]["va"]
    long_fg_site = _long_fg_range_site(payload)
    cur_range = XbeImage(payload).read(RANGE_SITE, len(RANGE_RETAIL))
    to_restore = [(label, va, after, retail) for label, va, retail, after in sites(code_va)
                  if not (label == "decision_range" and long_fg_site is not None and cur_range == long_fg_site)]
    payload = _write_sites(payload, to_restore)
    payload, _ = space.install_code(payload, OWNER, b"\xcc" * CODE_SIZE,
                                    previous=XbeImage(payload).read(code_va, CODE_SIZE))
    _require(status(payload) == "retail", "CPU kick range removal failed")
    return payload, {"owner": OWNER, "status": "retail", "changed_bytes": space.count_differing_bytes(before, payload)}


__all__ = ["OWNER", "BUILD_CAPTION", "HELP_TEXT", "CODE_SIZE", "REQUESTS", "LAUNCH_UPLIFT", "DECIDE_FACTOR", "CAP_YARDS",
           "LAUNCH_SITE", "RANGE_SITE", "CpuKickRangeError", "code_for", "sites", "status", "read_settings", "apply",
           "remove"]
