"""Simulated-game outcomes R3 late-pool helper (beta 81): fixes the three sim-kickoff review defects (R3-1, R3-2, R3-3)
without modifying ``nfl2k5_sim_outcomes`` revision 4's packed 4 KiB page.

Rides with ``nfl2k5_sim_outcomes`` (under "Simulated season realism", ``sim_realism``).  Installed and upgraded in place
on every route that installs ``nfl2k5_sim_outcomes``, right after ``nfl2k5_cpu_long_fg`` so ``LATE_OWNERS`` order
matches every build and in-place route.  When modern kick rules are not installed (``[0xB63AB] == 0xD8``), every hook
preserves exact retail / pre-R3 behavior.

Defects fixed:
* **R3-1 (PAT kicked from the 2-yard line at end of half / OT)**: inside the general play selector ``0x106A30``, the OT
  field-goal shortcut (``0x106B7B``) and the end-of-half / end-of-game situation-1 field-goal shortcut (``0x106C23``) did
  not check ``[0xA971C0] == 4`` (try state).  When ``0x107874`` chose a two-point try and ``0x1078AB`` booked a two-point
  attempt, ``0x106A30`` returned 6 (kick), causing the simulator to kick a PAT from the 2-yard line without the PAT term.
  Both hooks skip their FG shortcut when kick rules are on and ``[0xA971C0] == 4`` (jumping to ``0x106BCF`` and
  ``0x106D44`` respectively), so a two-point decision always selects a run or pass play while normal FG attempts remain
  unchanged.
* **R3-2 (Kickoff touchback net yards record ``[esi+4]``)**: retail ``0x10755F..0x10757B`` always wrote 50 (or 60 for a
  free kick) into the kick record's net yards byte ``[esi+4]``.  When kick rules are on and ``S_FROM35 != 0``, the hook
  at ``0x107578`` computes ``int(S_KO_LINE + SIM_LINE_TO_GOAL - 100.0)`` (30 for a 35-to-35 touchback, 45 for a 35-to-20
  landing-zone roll touchback) using stack-local ``fistp`` (pure RX code, no pointer comparisons).
* **R3-3 (Onside kick state sync and ``ko_map`` floor clamp)**:
  - ``0x1072CB`` (immediately after ``nfl2k5_sim_outcomes.onside_entry`` at ``0x1072C0``): checks whether kick rules are
    on and ``onside_entry`` moved the onside kick to ``S_KO_LINE`` (``S_KO_LINE != 0`` and
    ``SIM_LINE_TO_GOAL == S_KO_LINE``), setting ``S_FROM35 = 1, S_TB_LINE = S_KR_TB`` when moved or
    ``S_FROM35 = 0, S_TB_LINE = 0`` otherwise, so an onside kick never inherits stale kickoff/free-kick state.
  - ``0x10A67E`` (immediately after ``nfl2k5_sim_outcomes.block_gain`` / ``ko_map`` at ``0x10A674``): when ``ko_map``
    just ran (``S_MAP == 0`` and ``S_TRUE_LINE != 0``), consumes ``S_TRUE_LINE`` (clearing it to 0) and clamps the mapped
    gain to at least ``S_TRUE_LINE - 99.0`` (own 1-yard line), preventing ``START_MAP`` extrapolation below its first
    knot from placing a return start inside the receiving team's end zone.

Allocation: one 288-byte read-only code block (appended last to ``nfl2k5_xbe_space.LATE_OWNERS``; moves no earlier
allocation and adds zero pool pages).  Pure x86 + P6 x87 only (no SSE/MMX).
"""
from __future__ import annotations

import hashlib
import struct
from typing import Mapping

from . import nfl2k5_sim_outcomes as outcomes

OWNER = "nfl2k5_sim_outcomes_r3"
BUILD_CAPTION = "Simulated game outcomes R3 kick-rules fixes (with Simulated season realism)"
HELP_TEXT = ("Fixes simulated two-point tries at the end of a half or overtime so they never kick a PAT from the 2, "
             "records accurate kickoff touchback net yards under modern kick rules, resets onside-kick tracking state, "
             "and clamps mapped kickoff return starts to at least the 1-yard line.")
CODE_SIZE = 288
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)

# Read-only float constants at the tail of the 288-byte code block.
C_100 = 0x118
C_99 = 0x11C

# Fixed state addresses inside nfl2k5_sim_outcomes's pure-data state page (0x153D000).
# PREVIOUS_SIM_STATE_VA (0x1534F38) is recognized for in-place upgrade from rev 4 / preview 9ae8a19c9.
SIM_STATE_VA = outcomes.STATE_VA
PREVIOUS_SIM_STATE_VA = outcomes.PLACEHOLDER_VA + outcomes.STATE_OFF
VA_TB_LINE = SIM_STATE_VA + outcomes.S_TB_LINE
VA_KO_LINE = SIM_STATE_VA + outcomes.S_KO_LINE
VA_KR_TB = SIM_STATE_VA + outcomes.S_KR_TB
VA_FROM35 = SIM_STATE_VA + outcomes.S_FROM35
VA_MAP = SIM_STATE_VA + outcomes.S_MAP
VA_TRUE_LINE = SIM_STATE_VA + outcomes.S_TRUE_LINE

# Retail hook sites (all 6 bytes each; verified clean against cave reservations manifest).
OT_FG_SITE = 0x00106B7B
OT_FG_RETAIL = bytes.fromhex("d9050072a900")            # fld dword ptr [0xa97200]
OT_FG_SKIP = 0x00106BCF                                 # mov eax, dword ptr [esi + 0x314]

EOH_FG_SITE = 0x00106C23
EOH_FG_RETAIL = bytes.fromhex("8b9688000000")           # mov edx, dword ptr [esi + 0x88]
EOH_FG_SKIP = 0x00106D44                                # cmp ebp, 3 (default play selector)

TB_NET_SITE = 0x00107578
TB_NET_RETAIL = bytes.fromhex("8bc75f884e04")           # mov eax, edi ; pop edi ; mov byte ptr [esi+4], cl

ONSIDE_SYNC_SITE = 0x001072CB
ONSIDE_SYNC_RETAIL = bytes.fromhex("8b0d1072a900")      # mov ecx, dword ptr [0xa97210]

MAP_CLAMP_SITE = 0x0010A67E
MAP_CLAMP_RETAIL = bytes.fromhex("d81d80414e00")        # fcomp dword ptr [0x4e4180]

# Adjacent retail guard bytes (unchanged across retail and all beta 81 builds).
GUARDS = (
    (0x00106B81, bytes.fromhex("d81d70694e00")),        # fcomp dword ptr [0x4e6970] (20.0)
    (0x00106BCF, bytes.fromhex("8b8614030000")),        # mov eax, dword ptr [esi + 0x314]
    (0x00106C1C, bytes.fromhex("ff248dc4711000")),      # jmp dword ptr [ecx*4 + 0x1071c4]
    (0x00106D44, bytes.fromhex("83fd037e21")),          # cmp ebp, 3 ; jle 0x106d6a
    (0x0010757E, bytes.fromhex("5e5b59c3")),            # pop esi ; pop ebx ; pop ecx ; ret
    (0x001072D1, bytes.fromhex("8b410448")),            # mov eax, dword ptr [ecx + 4] ; dec eax
    (0x0010A684, bytes.fromhex("dfe0f6c441")),          # fnstsw ax ; test ah, 0x41
)


class SimOutcomesR3Error(ValueError):
    """The executable's simulated-outcomes R3 bytes are foreign or mixed."""


_ERRORS = (SimOutcomesR3Error, ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError)


def _require(condition, message: str) -> None:
    if not condition:
        raise SimOutcomesR3Error(message)


def _u32(value: int) -> str:
    return struct.pack("<I", value & 0xFFFFFFFF).hex()


def _f32(value: float) -> bytes:
    return struct.pack("<f", value)


def _rel_jmp6(at: int, target: int) -> bytes:
    return b"\xe9" + struct.pack("<i", target - (at + 5)) + b"\x90"


def _assemble(code_va: int, state_va: int | None = None) -> tuple[bytes, dict[str, int]]:
    from .nfl2k5_draft_ai import _Asm
    st = SIM_STATE_VA if state_va is None else state_va
    va_tb_line = st + outcomes.S_TB_LINE
    va_ko_line = st + outcomes.S_KO_LINE
    va_kr_tb = st + outcomes.S_KR_TB
    va_from35 = st + outcomes.S_FROM35
    va_map = st + outcomes.S_MAP
    va_true_line = st + outcomes.S_TRUE_LINE
    a = _Asm(code_va)

    # 1. R3-1(a): OT FG shortcut guard at 0x106B7B
    a.label("ot_fg")
    a.b("803d" + _u32(outcomes.KR_TOUCHBACK_SITE) + "d8")   # cmp byte [0xB63AB], 0xD8
    a.j8("74", "ot_retail")
    a.b("833d" + _u32(outcomes.SIM_KIND) + "04")            # cmp dword [0xA971C0], 4 (try state)
    a.j8("75", "ot_retail")
    a.jmp_abs(OT_FG_SKIP)
    a.label("ot_retail")
    a.b(OT_FG_RETAIL.hex())                                 # fld dword [0xA97200]
    a.jmp_abs(OT_FG_SITE + len(OT_FG_RETAIL))

    # 2. R3-1(b): End-of-half / end-of-game FG shortcut guard at 0x106C23
    a.label("eoh_fg")
    a.b("803d" + _u32(outcomes.KR_TOUCHBACK_SITE) + "d8")   # cmp byte [0xB63AB], 0xD8
    a.j8("74", "eoh_retail")
    a.b("833d" + _u32(outcomes.SIM_KIND) + "04")            # cmp dword [0xA971C0], 4 (try state)
    a.j8("75", "eoh_retail")
    a.jmp_abs(EOH_FG_SKIP)
    a.label("eoh_retail")
    a.b(EOH_FG_RETAIL.hex())                                # mov edx, dword [esi + 0x88]
    a.jmp_abs(EOH_FG_SITE + len(EOH_FG_RETAIL))

    # 3. R3-2: Kickoff touchback net yards record [esi+4] at 0x107578
    a.label("tb_net")
    a.b("803d" + _u32(outcomes.KR_TOUCHBACK_SITE) + "d8")   # cmp byte [0xB63AB], 0xD8
    a.j8("74", "tb_retail")
    a.b("833d" + _u32(va_from35) + "00")                    # cmp dword [S_FROM35], 0
    a.j8("74", "tb_retail")
    a.b("d905" + _u32(va_ko_line))                          # fld dword [S_KO_LINE]
    a.b("d805" + _u32(outcomes.SIM_LINE_TO_GOAL))           # fadd dword [SIM_LINE_TO_GOAL]
    a.b("d825" + _u32(code_va + C_100))                     # fsub dword [100.0]
    a.b("83ec04")                                           # sub esp, 4
    a.b("db1c24")                                           # fistp dword [esp]
    a.b("58")                                               # pop eax
    a.b("88c1")                                             # mov cl, al
    a.label("tb_retail")
    a.b(TB_NET_RETAIL.hex())                                # mov eax, edi ; pop edi ; mov [esi+4], cl
    a.jmp_abs(TB_NET_SITE + len(TB_NET_RETAIL))

    # 4. R3-3(a): Onside kick S_FROM35 / S_TB_LINE sync at 0x1072CB
    a.label("onside_sync")
    a.b("803d" + _u32(outcomes.KR_TOUCHBACK_SITE) + "d8")   # cmp byte [0xB63AB], 0xD8
    a.j8("74", "os_not_moved")
    a.b("8b0d" + _u32(va_ko_line))                          # mov ecx, dword [S_KO_LINE]
    a.b("85c9")                                             # test ecx, ecx
    a.j8("74", "os_not_moved")
    a.b("3b0d" + _u32(outcomes.SIM_LINE_TO_GOAL))           # cmp ecx, dword [SIM_LINE_TO_GOAL]
    a.j8("75", "os_not_moved")
    a.b("c705" + _u32(va_from35) + _u32(1))                 # mov dword [S_FROM35], 1
    a.b("8b0d" + _u32(va_kr_tb))                            # mov ecx, dword [S_KR_TB]
    a.b("890d" + _u32(va_tb_line))                          # mov dword [S_TB_LINE], ecx
    a.j8("eb", "os_done")
    a.label("os_not_moved")
    a.b("c705" + _u32(va_from35) + _u32(0))                 # mov dword [S_FROM35], 0
    a.b("c705" + _u32(va_tb_line) + _u32(0))                # mov dword [S_TB_LINE], 0
    a.label("os_done")
    a.b(ONSIDE_SYNC_RETAIL.hex())                           # mov ecx, dword [0xA97210]
    a.jmp_abs(ONSIDE_SYNC_SITE + len(ONSIDE_SYNC_RETAIL))

    # 5. R3-3(b): ko_map START_MAP floor clamp (>= own 1-yard line) at 0x10A67E
    a.label("map_clamp")
    a.b("833d" + _u32(va_map) + "00")                       # cmp dword [S_MAP], 0 (ko_map cleared it)
    a.j8("75", "mc_done")
    a.b("833d" + _u32(va_true_line) + "00")                 # cmp dword [S_TRUE_LINE], 0
    a.j8("74", "mc_done")
    a.b("d905" + _u32(va_true_line))                        # fld dword [S_TRUE_LINE]
    a.b("c705" + _u32(va_true_line) + _u32(0))              # mov dword [S_TRUE_LINE], 0 (consume)
    a.b("d825" + _u32(code_va + C_99))                      # fsub dword [99.0]  (min_gain = true_line - 99)
    a.b("dbf1")                                             # fcomi st(0), st(1)  (min_gain vs gain)
    a.j8("76", "mc_pop")                                    # jbe: min_gain <= gain (already >= own 1)
    a.b("d9542410")                                         # fst dword [esp + 0x10]
    a.b("ddd9")                                             # fstp st(1)  (replace st1 with min_gain and pop)
    a.j8("eb", "mc_done")
    a.label("mc_pop")
    a.b("ddd8")                                             # fstp st(0)  (pop min_gain, keep gain)
    a.label("mc_done")
    a.b(MAP_CLAMP_RETAIL.hex())                             # fcomp dword [0x4E4180]
    a.jmp_abs(MAP_CLAMP_SITE + len(MAP_CLAMP_RETAIL))

    body = a.assemble()
    _require(len(body) <= C_100, f"sim_outcomes_r3 helper overflows constants ({len(body)} > {C_100})")
    blob = bytearray(b"\xcc" * CODE_SIZE)
    blob[:len(body)] = body
    blob[C_100:C_100 + 4] = _f32(100.0)
    blob[C_99:C_99 + 4] = _f32(99.0)
    return bytes(blob), dict(a.labels)


def code_for(code_va: int) -> bytes:
    """The 256-byte RX helper block for ``code_va``."""
    return _assemble(code_va)[0]


def labels() -> dict[str, int]:
    """Entry offsets within the 256-byte code block (address-independent)."""
    return _assemble(0x14F1C80)[1]


def sites(code_va: int) -> list[tuple[str, int, bytes, bytes]]:
    lab = labels()
    return [
        ("r3_ot_fg_guard", OT_FG_SITE, OT_FG_RETAIL, _rel_jmp6(OT_FG_SITE, code_va + lab["ot_fg"])),
        ("r3_eoh_fg_guard", EOH_FG_SITE, EOH_FG_RETAIL, _rel_jmp6(EOH_FG_SITE, code_va + lab["eoh_fg"])),
        ("r3_tb_net_record", TB_NET_SITE, TB_NET_RETAIL, _rel_jmp6(TB_NET_SITE, code_va + lab["tb_net"])),
        ("r3_onside_sync", ONSIDE_SYNC_SITE, ONSIDE_SYNC_RETAIL,
         _rel_jmp6(ONSIDE_SYNC_SITE, code_va + lab["onside_sync"])),
        ("r3_ko_map_clamp", MAP_CLAMP_SITE, MAP_CLAMP_RETAIL, _rel_jmp6(MAP_CLAMP_SITE, code_va + lab["map_clamp"])),
    ]


def _rows(payload: bytes) -> dict[str, dict]:
    from . import nfl2k5_xbe_space as space
    if not space.is_scaleout(payload) or space.status(payload) != "applied":
        return {}
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    if not rows:
        return {}
    _require(len(rows) == 1 and rows[0]["kind"] == "code"
             and rows[0]["size"] == CODE_SIZE and rows[0]["align"] == 16,
             "foreign sim_outcomes_r3 allocation")
    return {"code": rows[0]}


def allocations(payload: bytes) -> dict[str, dict]:
    rows = _rows(payload)
    _require(rows, "sim_outcomes_r3 allocation missing")
    return rows


def _recognize(payload: bytes) -> tuple[str, dict[str, dict] | None]:
    from . import nfl2k5_rdata_sites as rdata, nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    _require(space.status(payload) != "foreign", "foreign XBE geometry, owner seal or section digest")
    image = XbeImage(payload)
    for va, want in GUARDS:
        _require(image.read(va, len(want)) == want, f"foreign sim_outcomes_r3 prerequisite at {va:#x}")
    rows = _rows(payload)
    if not rows:
        _require(rdata.status(payload, sites(0)) == "retail",
                 "a sim_outcomes_r3 site changed without its allocation")
        return "retail", None
    code_va = rows["code"]["va"]
    c_sec = image.section(code_va, CODE_SIZE)
    _require(c_sec is not None and (c_sec.flags & 4), "sim_outcomes_r3 code is not in an executable section")
    blob = image.read(code_va, CODE_SIZE)
    site_state = rdata.status(payload, sites(code_va))
    if blob == b"\xcc" * CODE_SIZE:
        _require(site_state == "retail", "mixed sim_outcomes_r3 sites with an empty helper")
        return "retail", rows
    _require(site_state == "applied", "mixed sim_outcomes_r3 sites and helper")
    if blob == code_for(code_va):
        return "applied", rows
    if blob == _assemble(code_va, PREVIOUS_SIM_STATE_VA)[0]:
        return "previous", rows
    _require(False, "foreign sim_outcomes_r3 helper bytes")
    return "applied", rows


def status(payload: bytes) -> str:
    """retail / applied / foreign."""
    try:
        return _recognize(bytes(payload))[0]
    except _ERRORS:
        return "foreign"


def read_settings(payload: bytes) -> dict:
    try:
        state, rows = _recognize(bytes(payload))
    except _ERRORS:
        return {"status": "foreign"}
    out = {"status": state}
    if rows is not None:
        out["code_va"] = hex(rows["code"]["va"])
    return out


def reservations(payload: bytes) -> list[dict]:
    from . import nfl2k5_xbe_space as space
    rows = [r for r in space.reservations(payload) if r["owner"] == OWNER]
    return rows + [dict(owner=OWNER, start=hex(va), end=hex(va + len(retail)), size=len(retail),
                        basis=f"pinned live site ({label}); not a cave")
                   for label, va, retail, _after in sites(0)]


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Install the R3 late-pool helper and its 5 live sites (allocating code as a late owner if needed).
    Idempotent. Refuses foreign bytes."""
    from . import nfl2k5_rdata_sites as rdata, nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    _require(space.SIM_OUTCOMES_VA == outcomes.PLACEHOLDER_VA, "the outcomes page address changed")
    try:
        state, rows = _recognize(bytes(payload))
    except _ERRORS as exc:
        raise SimOutcomesR3Error(f"foreign or mixed sim_outcomes_r3 input: {exc}") from exc
    common = {"owner": OWNER, "label": BUILD_CAPTION, "experimental": True, "runtime_witnessed": False}
    if state == "applied":
        return payload, {**common, "status": "applied", "already_applied": True, "changed_bytes": 0,
                         "code_va": hex(rows["code"]["va"])}
    before = payload
    if rows is None:
        if space.status(payload) == "retail":
            payload, _ = space.apply(payload, REQUESTS, scaleout=True)
        else:
            _require(space.is_scaleout(payload), "sim_outcomes_r3 needs the scale-out allocator")
            payload, _ = space.extend_scaleout(payload, REQUESTS)
        rows = allocations(payload)
    code_va = rows["code"]["va"]
    previous = XbeImage(payload).read(code_va, CODE_SIZE)
    payload, _ = space.install_code(
        payload, OWNER, code_for(code_va),
        previous=None if previous == b"\xcc" * CODE_SIZE else previous,
    )
    if state != "previous":
        payload, _ = rdata.apply(payload, sites(code_va), OWNER)
    _require(status(payload) == "applied" and space.status(payload) == "applied",
             "sim_outcomes_r3 postcondition failed")
    return payload, {**common, "status": "applied", "already_applied": False, "from": state,
                     "code_va": hex(code_va),
                     "sites": [hex(va) for _l, va, _r, _a in sites(code_va)],
                     "changed_bytes": space.count_differing_bytes(before, payload) + abs(len(payload) - len(before)),
                     "before_sha256": hashlib.sha256(before).hexdigest(),
                     "after_sha256": hashlib.sha256(payload).hexdigest()}


def remove(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Restore all 5 sites to their retail bytes and empty the helper (allocation stays, as for other late owners)."""
    from . import nfl2k5_rdata_sites as rdata, nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    state, rows = _recognize(bytes(payload))
    if state == "retail":
        return payload, {"owner": OWNER, "status": "retail", "already_retail": True, "changed_bytes": 0}
    before = payload
    code_va = rows["code"]["va"]
    back = [(label, va, after, retail) for label, va, retail, after in sites(code_va)]
    payload, _ = rdata.apply(payload, back, OWNER + " removal")
    payload, _ = space.install_code(
        payload, OWNER, b"\xcc" * CODE_SIZE,
        previous=XbeImage(payload).read(code_va, CODE_SIZE),
    )
    _require(status(payload) == "retail", "sim_outcomes_r3 removal failed")
    return payload, {"owner": OWNER, "status": "retail", "already_retail": False,
                     "changed_bytes": space.count_differing_bytes(before, payload)}


__all__ = [
    "OWNER", "BUILD_CAPTION", "HELP_TEXT", "CODE_SIZE", "REQUESTS",
    "C_100", "C_99",
    "OT_FG_SITE", "EOH_FG_SITE", "TB_NET_SITE", "ONSIDE_SYNC_SITE", "MAP_CLAMP_SITE",
    "SimOutcomesR3Error", "code_for", "labels", "sites", "allocations",
    "status", "read_settings", "reservations", "apply", "remove",
]
