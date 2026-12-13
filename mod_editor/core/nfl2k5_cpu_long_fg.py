"""CPU long field goals for games a person plays: the CPU's fourth-down field-goal choice (executable patch, a small
allocated helper, xemu-only).  b81 sim kickoff SC3b (coordinator ruling Mon 11/30), on top of the CPU kicker range
(``nfl2k5_cpu_kick_range``, SC3), whose range-routine site this owner takes over.

EXPERIMENTAL / UNWITNESSED.  Rides with the kicking fixes, the CPU kick aim repair and the CPU kicker range.

What the game does (retail ``default.xbe``; the beta 81 standard edition the same).
* ``FUN_0018B120`` (14 callers in retail, all play calling) returns a kicker's range LESS 17 yards (``0x50A37C`` =
  1554.48 cm), a line-of-scrimmage range.  On fourth down the native field-goal test ``0x20AF80`` kicks iff the line of
  scrimmage is within that range plus ``adj`` = clamp((1 - u) x -5 yd, -5 yd, 0), ``u`` the club's urgency
  ``[[team+0xC]+0xC4]`` (0 when calm, toward 1 when the clock presses); so a calm CPU club kicks only to ``range - 5``
  yards.  With SC3's ranges (Borregales 54.5, Aubrey 60, Loop 51.6) that 5-yard urgency margin is why CPU clubs still
  punted from 50 to 58 yards.  NFL 2023-2025, fourth down, field goal or punt, 4+ to go, quarters 1-4 outside the last
  two minutes: 50-54 yards 95.2% kicks, 55-59 36.9%, 60-64 1.5%, 65+ none; the last two minutes of the first half
  100 / 52.9 / 16.7%.
* The field-goal test's body and the play-call dispatcher are hashed by ``nfl2k5_cpu_money_downs`` and
  ``nfl2k5_cpu_clock2``; this owner touches neither.

The patch, CPU clubs only (``[team+0x30]`` clear, the test SC3 reads): at ``0x18B1EE`` (the range routine's store,
taken over cleanly from retail or from SC3) the helper computes SC3's range (the live tables' full-meter range x
``DECIDE_FACTOR``, never more than ``CAP_YARDS``) and, by the routine's caller (its return address at ``[esp+0x44]``):
* the field-goal test (``0x20AF9F``) on FOURTH DOWN: ``range - adj + mu``, so the test's own ``+ adj`` cancels and a
  CPU club kicks iff kick distance <= ``range + mu``;
* the dispatcher's own range compare (``0x20B2A6``, no ``adj``, when present): ``range + mu``;
* every other caller, and the field-goal test before fourth down: SC3's range, as before.
``mu`` is ``MU_END_HALF`` in the second quarter with two minutes or less left in the half, else ``MU_NORMAL`` (the
fourth quarter's last two minutes are the ``cpu_money_downs`` / ``cpu_clock2`` late rules', which decide before this
test).  A person's club keeps the retail tail byte for byte (identity).

One allocation (``REQUESTS``, a late pool owner appended after ``nfl2k5_cpu_kick_range``: it moves nobody) holds the
helper and its constants.  Retail (``remove``) restores ``0x18B1EE`` to SC3's range helper if SC3 is applied, or to the
retail bytes otherwise, and empties this helper (the allocation stays, as for the other late owners).
"""
from __future__ import annotations

import hashlib
import struct
from typing import Mapping

OWNER = "nfl2k5_cpu_long_fg"
BUILD_CAPTION = "CPU long field goals (with the kicking fixes)"
HELP_TEXT = ("In games you play, CPU clubs try long field goals about as often as NFL clubs: from 50 to 54 yards almost "
             "always, from 55 to 59 about a third of the time when their kicker can reach it, from 60 rarely. Your own "
             "play calls, and any call for your team, are unchanged.")
CODE_SIZE = 320
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)     # = nfl2k5_xbe_space.CPU_LONG_FG_REQUEST

# ---- levers: SC3's range (unchanged) and the fourth-down shift (fit against nflverse 2023-2025 FG / (FG + punt) on
# fourth down with 4+ to go, the 32 club starting kickers; deterministic rule kick iff d <= R + mu) --------------------
DECIDE_FACTOR = 0.95
CAP_YARDS = 60.0
MU_NORMAL = -0.1            # yards: kick iff d <= R - 0.1 (50-54 91.9%, 55-59 41.9%, 60-64 0 vs NFL 95.2/36.9/1.5)
MU_END_HALF = 1.5           # the last two minutes of the first half (99.4 / 56.2 / 13.1 vs NFL 100 / 52.9 / 16.7)
YARD_CM = 91.44
END_HALF_SECONDS = 120.0

# ---- executable facts ---------------------------------------------------------------------------------------------
INTERP = 0x001B0AE0
FG_METER_COUNT, FG_METER_PAIRS = 0x0050B4F0, 0x0050B4F4
FG_POWER_COUNT, FG_POWER_PAIRS = 0x0050B514, 0x0050B518
RANGE_SITE = 0x0018B1EE                     # FUN_0018B120: fmul [esp+8] ; fstp [esp+8]  (edi = the team)
RANGE_RETAIL = bytes.fromhex("d84c2408d95c2408")
CALLER_FG_TEST = 0x0020AF9F                  # 0x20AF9A call 0x18B120, in the field-goal test 0x20AF80
CALLER_DISPATCH = 0x0020B2A6                 # 0x20B2A1 call 0x18B120, in the play-call dispatcher 0x20B180
RET_OFFSET = 0x44                            # FUN_0018B120's return address, seen from the helper
DOWN_STATE = 0x00E602EC                      # [[0xE602EC]+4] = the down
CLOCK_STATE = 0x00E6028C                     # [[0xE6028C]+0x10] = quarter clock (read by HALF_TIME)
PERIOD = 0x00E602C4                          # 1..4, 5 overtime
HALF_TIME = 0x00205F80                       # st0 = seconds left in the half
TEAM_SIDE, SIDE_URGENCY, TEAM_HUMAN = 0x0C, 0xC4, 0x30
ADJ_CM = 457.2                               # the field-goal test's urgency margin, 5 yards

# Guard bytes common to retail and every beta 81 build (FUN_0018B120, FG_TEST call/urgency read, HALF_TIME entry).
GUARDS = (
    (0x0018B125, bytes.fromhex("8bf9")),
    (0x0018B1DC, bytes.fromhex("d80d586c4e00d86c2414d91c24")),
    (0x0018B1F6, bytes.fromhex("d9442408")),
    (0x0018B1FB, bytes.fromhex("d8257ca35000")),
    (0x0020AF9A, bytes.fromhex("e88101f8ff")),
    (0x0020AFB7, bytes.fromhex("8b460cd980c4000000")),
    (0x00205F80, bytes.fromhex("51a18c02e600")),
)

C_DECIDE, C_CAP, C_02, C_ONE, C_ADJ, C_END, C_MU_N, C_MU_E = (0x120 + 4 * i for i in range(8))


class CpuLongFgError(ValueError):
    """The executable's CPU long field goal bytes are not retail, SC3 or this owner's patched bytes."""


def _require(condition, message):
    if not condition:
        raise CpuLongFgError(message)


_ERRORS = (CpuLongFgError, ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError)


def _f32(value: float) -> bytes:
    return struct.pack("<f", value)


def _f32_round(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def _rel(at: int, target: int) -> bytes:
    return struct.pack("<i", target - (at + 5))


def code_for(va: int, *, decide: float = DECIDE_FACTOR, cap_yards: float = CAP_YARDS, mu_normal: float = MU_NORMAL,
             mu_end_half: float = MU_END_HALF) -> bytes:
    """The helper at ``va``: decide at +0, constants at +0x120 (decide, cap cm, 0.2, 1.0, 457.2, 120, mu normal cm,
    mu end of half cm). Uses x86 + P6 x87 only (no SSE/SSE2/MMX; no signed pointer comparisons)."""
    from .nfl2k5_draft_ai import _Asm
    _require(0.80 <= decide <= 1.25 and 50.0 <= cap_yards <= 70.0 and -5.0 <= mu_normal <= 5.0
             and -5.0 <= mu_end_half <= 8.0, "CPU long field goal levers")

    def u32(v):
        return struct.pack("<I", v).hex()

    def c(off):
        return u32(va + off)

    d = _Asm(va)
    # caller's [esp+8] (meter), [esp+0xC] (B), [esp+0x10] (A) are [esp+0xC], [esp+0x10], [esp+0x14] here; edi = the team
    d.b("837f3000"); d.j32("0f85", "human")                 # cmp dword [edi+0x30], 0 ; jne human  (a person's club)
    d.b("ddd8")                                             # fstp st(0)
    d.b("d9e8")                                             # fld1
    d.b("d8642410")                                         # fsub dword [esp+0x10]  (1 - B)
    d.b("d80d" + c(C_02))                                   # fmul dword [0.2]
    d.b("d86c2414")                                         # fsubr dword [esp+0x14]  (A - 0.2 x (1 - B))
    d.b("50" "d91c24")                                      # push eax ; fstp dword [esp]
    d.b("8b15" + u32(FG_POWER_COUNT) + "b9" + u32(FG_POWER_PAIRS))
    d.call(INTERP)                                          # the live power factor
    d.b("680000803f")                                       # push 1.0
    d.b("8b15" + u32(FG_METER_COUNT) + "b9" + u32(FG_METER_PAIRS))
    d.call(INTERP)                                          # the live meter at a full fill (cm)
    d.b("dec9")                                             # fmulp
    d.b("d80d" + c(C_DECIDE))                               # fmul dword [decide]
    d.b("d905" + c(C_CAP))                                  # fld dword [cap]: cap, range
    d.b("dbf1"); d.j8("72", "use_cap")                      # fcomi st, st(1) ; jb use_cap
    d.b("ddd8"); d.j8("eb", "have")                         # fstp st(0) ; jmp have
    d.label("use_cap")
    d.b("ddd9")                                             # fstp st(1): the cap
    d.label("have")                                         # st0 = SC3's range (cm)
    d.b("8b442444")                                         # mov eax, [esp+0x44]  (FUN_0018B120's caller)
    d.b("3d" + u32(CALLER_FG_TEST)); d.j8("74", "fg_test")
    d.b("3d" + u32(CALLER_DISPATCH)); d.j8("74", "shift")
    d.j32("e9", "store")                                    # any other caller: SC3's range
    d.label("fg_test")
    d.b("a1" + u32(DOWN_STATE))                             # mov eax, [0xE602EC]
    d.b("85c0"); d.j8("74", "store")                        # test eax, eax ; jz store
    d.b("83780404"); d.j8("75", "store")                    # cmp dword [eax+4], 4 ; jne store  (not fourth down)
    d.b("8b470c")                                           # mov eax, [edi+0xC]
    d.b("85c0"); d.j8("74", "shift")                        # test eax, eax ; jz shift
    d.b("d980" + u32(SIDE_URGENCY))                         # fld dword [eax+0xC4]: u, R
    d.b("d82d" + c(C_ONE))                                  # fsubr dword [1.0]: 1 - u
    d.b("d80d" + c(C_ADJ))                                  # fmul dword [457.2]: -adj before the clamp
    d.b("d905" + c(C_ADJ))                                  # fld 457.2: 457.2, x, R
    d.b("dbf1"); d.j8("72", "hi")                           # fcomi st, st(1) ; jb hi  (457.2 < x)
    d.b("ddd8"); d.j8("eb", "lo")                           # fstp st(0) ; jmp lo
    d.label("hi")
    d.b("ddd9")                                             # fstp st(1): x = 457.2
    d.label("lo")
    d.b("d9ee")                                             # fldz: 0, x, R
    d.b("dbf1"); d.j8("76", "lo_keep")                      # fcomi st, st(1) ; jbe lo_keep  (0 <= x)
    d.b("ddd9"); d.j8("eb", "add_adj")                      # fstp st(1): x = 0 ; jmp add_adj
    d.label("lo_keep")
    d.b("ddd8")                                             # fstp st(0)
    d.label("add_adj")
    d.b("dec1")                                             # faddp: R - adj
    d.label("shift")
    d.b("833d" + u32(PERIOD) + "02"); d.j8("75", "mu_n")    # cmp dword [period], 2 ; jne mu_n
    d.b("833d" + u32(CLOCK_STATE) + "00"); d.j8("74", "mu_n")  # cmp dword [clock], 0 ; je mu_n
    d.call(HALF_TIME)                                       # st0 = seconds left in the half
    d.b("d81d" + c(C_END))                                  # fcomp dword [120.0]
    d.b("dfe0" "f6c441"); d.j8("74", "mu_n")                # fnstsw ax ; test ah, 0x41 ; jz mu_n  (> 120 s)
    d.b("d805" + c(C_MU_E)); d.j8("eb", "store")            # fadd dword [mu end of half] ; jmp store
    d.label("mu_n")
    d.b("d805" + c(C_MU_N))                                 # fadd dword [mu normal]
    d.label("store")
    d.b("d95c240c" "c3")                                    # fstp dword [esp+0xC] (the caller's [esp+8]) ; ret
    d.label("human")
    d.b("d84c240c" "d95c240c" "c3")                         # retail: fmul [esp+8] ; fstp [esp+8] (here +4) ; ret
    code = d.assemble()
    _require(len(code) <= C_DECIDE, "CPU long field goal helper overruns its constants")
    consts = b"".join(_f32(v) for v in (decide, cap_yards * YARD_CM, 0.2, 1.0, ADJ_CM, END_HALF_SECONDS,
                                         mu_normal * YARD_CM, mu_end_half * YARD_CM))
    out = code.ljust(C_DECIDE, b"\xcc") + consts
    _require(len(out) <= CODE_SIZE, "CPU long field goal helper exceeds its allocation")
    return out.ljust(CODE_SIZE, b"\xcc")


def site(code_va: int) -> tuple[str, int, bytes, bytes]:
    return ("decision_range", RANGE_SITE, RANGE_RETAIL, b"\xe8" + _rel(RANGE_SITE, code_va) + b"\x90" * 3)


def sites(code_va: int) -> list[tuple[str, int, bytes, bytes]]:
    return [site(code_va)]


def _rows(payload):
    from . import nfl2k5_xbe_space as space
    if space.status(payload) == "retail":
        return {}
    return {r["kind"]: r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER}


def allocations(payload):
    rows = _rows(payload)
    _require(set(rows) == {"code"} and rows["code"]["size"] == CODE_SIZE,
             "missing or foreign CPU long field goal allocation")
    return rows


def _levers(blob: bytes) -> dict:
    decide, cap_cm, _c02, _cone, _cadj, _cend, mu_n_cm, mu_e_cm = struct.unpack_from("<8f", blob, C_DECIDE)
    return {
        "decide_factor": round(decide, 6),
        "cap_yards": round(cap_cm / YARD_CM, 4),
        "mu_normal": round(mu_n_cm / YARD_CM, 4),
        "mu_end_half": round(mu_e_cm / YARD_CM, 4),
    }


def _installed_site(payload: bytes) -> bytes | None:
    """Return this owner's expected 8-byte RANGE_SITE patch iff its allocation holds valid helper bytes."""
    try:
        from .nfl2k5_cave_oracle import XbeImage
        rows = _rows(payload)
        if not rows:
            return None
        allocations(payload)
        code_va = rows["code"]["va"]
        blob = XbeImage(payload).read(code_va, CODE_SIZE)
        if blob == b"\xcc" * CODE_SIZE:
            return None
        levers = _levers(blob)
        if blob != code_for(code_va, decide=levers["decide_factor"], cap_yards=levers["cap_yards"],
                            mu_normal=levers["mu_normal"], mu_end_half=levers["mu_end_half"]):
            return None
        return site(code_va)[3]
    except _ERRORS:
        return None


def _sc3_range_site(payload: bytes) -> bytes | None:
    """If nfl2k5_cpu_kick_range (SC3) is installed on LAUNCH_SITE with a valid helper, return its RANGE_SITE patch."""
    try:
        from . import nfl2k5_cpu_kick_range as ck
        from .nfl2k5_cave_oracle import XbeImage
        rows = ck._rows(payload)
        if not rows:
            return None
        ck.allocations(payload)
        sc3_va = rows["code"]["va"]
        image = XbeImage(payload)
        launch_site = ck.sites(sc3_va)[0]
        if image.read(launch_site[1], len(launch_site[3])) != launch_site[3]:
            return None
        blob = image.read(sc3_va, ck.CODE_SIZE)
        levers = ck._levers(blob)
        if blob != ck.code_for(sc3_va, uplift=levers["launch_uplift"], decide=levers["decide_factor"],
                               cap_yards=levers["cap_yards"]):
            return None
        return ck.sites(sc3_va)[1][3]
    except Exception:
        return None


def _recognize(payload: bytes):
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    for va, want in GUARDS:
        _require(image.read(va, len(want)) == want, f"foreign CPU long field goal prerequisite at {va:#x}")
    rows = _rows(payload)
    code_va = rows["code"]["va"] if rows else None
    if rows:
        allocations(payload)
    got = image.read(RANGE_SITE, len(RANGE_RETAIL))
    sc3_site = _sc3_range_site(payload)
    if got == RANGE_RETAIL or (sc3_site is not None and got == sc3_site):
        if rows:
            _require(image.read(code_va, CODE_SIZE) == b"\xcc" * CODE_SIZE, "foreign CPU long field goal helper")
        return "retail", None
    _require(rows, "CPU long field goal site changed without the allocation")
    blob = image.read(code_va, CODE_SIZE)
    levers = _levers(blob)
    _require(blob == code_for(code_va, decide=levers["decide_factor"], cap_yards=levers["cap_yards"],
                              mu_normal=levers["mu_normal"], mu_end_half=levers["mu_end_half"]),
             "foreign CPU long field goal helper")
    _require(got == site(code_va)[3], "foreign CPU long field goal site")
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


def _write_site(payload: bytes, before_bytes: bytes, after_bytes: bytes) -> bytes:
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    buf = bytearray(payload)
    off = image.offset(RANGE_SITE, len(before_bytes))
    _require(bytes(buf[off:off + len(before_bytes)]) == before_bytes,
             f"CPU long field goal site {RANGE_SITE:#x} is not as expected")
    buf[off:off + len(after_bytes)] = after_bytes
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    return bytes(buf)


def apply(payload: bytes, *, decide: float = DECIDE_FACTOR, cap_yards: float = CAP_YARDS,
          mu_normal: float = MU_NORMAL, mu_end_half: float = MU_END_HALF) -> tuple[bytes, Mapping[str, object]]:
    """Install (allocating the helper as a late pool owner when the image lacks it, taking over RANGE_SITE cleanly from
    retail or SC3), replay an identical install, or re-set levers of an installed helper. Refuses foreign bytes."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    try:
        state, levers = _recognize(payload)
    except _ERRORS as exc:
        raise CpuLongFgError(f"foreign or mixed CPU long field goal input: {exc}") from exc
    wanted = {
        "decide_factor": round(float(_f32_round(decide)), 6),
        "cap_yards": round(float(_f32_round(cap_yards * YARD_CM)) / YARD_CM, 4),
        "mu_normal": round(float(_f32_round(mu_normal * YARD_CM)) / YARD_CM, 4),
        "mu_end_half": round(float(_f32_round(mu_end_half * YARD_CM)) / YARD_CM, 4),
    }
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False)
    if state == "applied" and levers == wanted:
        return payload, dict(common, status="already_applied", changed_bytes=0, **levers)
    before = payload
    allocation_receipt = {}
    if not _rows(payload):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            _require(space.is_scaleout(payload), "CPU long field goals need the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    code_va = allocations(payload)["code"]["va"]
    image = XbeImage(payload)
    previous = image.read(code_va, CODE_SIZE)
    payload, _ = space.install_code(
        payload, OWNER,
        code_for(code_va, decide=decide, cap_yards=cap_yards, mu_normal=mu_normal, mu_end_half=mu_end_half),
        previous=None if previous == b"\xcc" * CODE_SIZE else previous,
    )
    if state == "retail":
        cur_site = XbeImage(payload).read(RANGE_SITE, len(RANGE_RETAIL))
        payload = _write_site(payload, cur_site, site(code_va)[3])
    result = payload
    _require(status(result) == "applied" and space.status(result) == "applied",
             "CPU long field goal postcondition failed")
    return result, dict(common, **read_settings(result), from_state=state,
                        before_sha256=hashlib.sha256(before).hexdigest(),
                        after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result) + abs(len(result) - len(before)),
                        allocation=allocation_receipt, code_va=hex(code_va),
                        sites=[hex(RANGE_SITE)],
                        reservations=[r for r in space.reservations(result) if r["owner"] == OWNER])


def remove(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Restore RANGE_SITE to SC3's range helper if SC3 is applied, or to retail otherwise; empty this helper."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    state, _levers = _recognize(payload)
    if state == "retail":
        return payload, {"owner": OWNER, "status": "retail", "changed_bytes": 0}
    before = payload
    code_va = allocations(payload)["code"]["va"]
    restore_to = _sc3_range_site(payload) or RANGE_RETAIL
    payload = _write_site(payload, site(code_va)[3], restore_to)
    payload, _ = space.install_code(payload, OWNER, b"\xcc" * CODE_SIZE,
                                    previous=XbeImage(payload).read(code_va, CODE_SIZE))
    _require(status(payload) == "retail", "CPU long field goal removal failed")
    return payload, {"owner": OWNER, "status": "retail",
                     "changed_bytes": space.count_differing_bytes(before, payload)}


__all__ = ["OWNER", "BUILD_CAPTION", "HELP_TEXT", "CODE_SIZE", "REQUESTS", "DECIDE_FACTOR", "CAP_YARDS",
           "MU_NORMAL", "MU_END_HALF", "RANGE_SITE", "RANGE_RETAIL", "CALLER_FG_TEST", "CALLER_DISPATCH",
           "RET_OFFSET", "CpuLongFgError", "code_for", "site", "sites", "status", "read_settings", "apply", "remove"]
