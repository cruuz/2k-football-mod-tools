"""Offseason Front Office delegation restores the user's Auto Sign / Auto Sign and Cut flags (b81 I18). EXPERIMENTAL.

Retail's offseason Front Office delegation handler (``FUN_0024CE60``) asks the user whether the Front Office should
handle Re-signing (stage 2, ``0x24CEC4``/``0x24CED6``) or Free Agency (stage 3, ``0x24CF50``/``0x24CF62``). It sets
``[0xE60138]`` (Auto Sign) or ``[0xE6013C]`` (Auto Sign and Cut / Free Agency) to 1, or 0, and calls the stage advance
``0x2480B0`` -- but never saves or restores the previous value. Rookie Signings (stage 6, ``0x24D0B6``) does save and
restore ``[0xE60134]``. So one delegation in 2027 permanently left Auto Sign and Cut ON for the rest of 2027 and into
2028 (stream 12/2, 2:27:15; also the root cause of the CPU cutting and signing the user's players in I42).

This owner wraps the delegation branches in small caves that push the old flag, run the retail stage advance with
retail's value (1 for "let the Front Office handle it", 0 for "no"), and pop the old flag back before the common tail
``0x24D0F7``. The Re-signing "no" branch has its own cave (b81 FIX-FIRST, review I18): it shared the "yes" cave, which
stores ESI, and ESI is still 1 there (retail set it at 0x24CE65), so declining delegation auto-signed during the stage
advance. The Free Agency menu only opens while [0xE6013C] is 0 (0x24CEEC), so its "no" branch keeps retail's 0, which is
the value it found. No save layout changes.

b81 FIX-FIRST (review I12): the same late owner also keeps this league year's trades in the Transactions ledger. The
ledger writer's first instruction (0x2BFDF0) jumps to ``ledger`` (docs/mod_editor/nfl2k5_front_office_ledger.S, bytes
embedded below): when the oldest row is a trade of the current keep period, the rows up to the oldest non-trade row move
up one and that non-trade row is overwritten instead; other trades are overwritten as retail does. Review D5: the keep
period is the preseason, or the rest of the league year (regular season on), not the whole year, so a trade kept past
retail's 600 rows is always of the CPU trade owner's current phase and its ledger limit (3 trade groups per club per
phase) decides as with retail's ring. 16 bytes of RW state live in the owner's data allocation. The
SportsCenter news owner, which pins the retail writer 0x2BFDF0..0x2BFE62, recognises exactly this jump
(``ledger_site``) and judges the writer with retail's first instruction. The ring stays 600 rows; no save change.

b81 FIX-FIRST (review I07): the weekly auto-depth's first instruction (0x2BDCF0) jumps to ``depth``
(docs/mod_editor/nfl2k5_front_office_depth.S): on every computer-run club, a rank-locked starter and each rank-locked
teammate charted below him who is 3+ points better both lose their rank/side locks before the depth-lock owner's sort
runs, so the better man starts (D+ Gordon over B+ Achane, D Herman over B+ Larson). Clubs a person runs are skipped
(his depth chart choices stay); a lone lock with only unlocked teammates is untouched (a benched preference
survives). The depth-lock owner pins 0x2BDCF0..0x2BDDDF and recognises exactly this jump (``depth_site``).
A club a person runs gets the pass only while his Auto Update Depth Chart setting ([0xE60140]) is on, the setting
retail's weekly pass reads before it sorts a user's club (review D4: the reported case is the user's own Dolphins).

b81 FIX-FIRST (review D3, I06): an older save's IR man with no diagnosis is READ as diagnosed by the Injuries screen
(docs/mod_editor/nfl2k5_front_office_injuries.S): 0xE66F0's first 8 bytes jump to ``injury_seen`` and two of the screen's
``call 0xE66B0`` (status 0x13E4C3, duration 0x13E581) call ``injury_type``. Only a man who is injured, has no injury type and
is on injured reserve reads differently (the generic always-Out type the IR placement writes); nothing is written, so a
loaded save keeps every player byte. His injury's NAME is not made up: 0xE66D0 stays the game's own here, and the Injured
Reserve screen's owner makes it answer "Undisclosed" (``injury_sites``, which the guard below knows).
"""
from __future__ import annotations

import hashlib
import struct

OWNER = "nfl2k5_front_office_delegation"
CODE_SIZE = 832                     # b81 review D3/D4: 720 -> 832 for the Injuries readers
DATA_SIZE = 16
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", DATA_SIZE, 16))
BUILD_CAPTION = "Front Office fixes: delegation keeps Auto Sign flags, Transactions keep the year's trades (experimental)"
HELP_TEXT = ("Retail permanently turns Auto Sign / Auto Sign and Cut on (or off) when you let the Front Office handle "
             "Re-signing or Free Agency. This restores your previous setting after the stage advance. The Transactions "
             "list also keeps the preseason's trades through the preseason and every regular-season trade for the rest of "
             "the league year: older injury, cut and signing rows make room. 128 MB standard edition only: at 64 MB the "
             "original front office is kept.")
STAGE_ADVANCE = 0x002480B0
COMMON_TAIL = 0x0024D0F7
FA_LOOP = 0x0024CF71
FLAG_SIGN, FLAG_FA = 0x00E60138, 0x00E6013C
TEAM_BASE = 0x00E3C600
LEDGER_WRITER = 0x002BFDF0           # mov eax, [0xE3F06C]: the ledger writer's first instruction (5 bytes)
LEDGER_RESUME = 0x002BFDF5
LEDGER_RETAIL = bytes.fromhex("a16cf0e300")
LEDGER_DATA_PLACEHOLDER = 0x0BADDA7A
DEPTH_ENTRY = 0x002BDCF0             # sub esp, 0x24; push esi; xor esi, esi: the weekly auto-depth's first 6 bytes
DEPTH_RESUME = 0x002BDCF6
DEPTH_RETAIL = bytes.fromhex("83ec245633f6")
# docs/mod_editor/nfl2k5_front_office_depth.S, assembled by GNU as 2.42 like the ledger cave. Position independent.
DEPTH_CAVE = bytes.fromhex(
    "9c6081ec88000000b8e04b0c00ffd089c531db39eb0f8de200000083fb200f83d900000089d9b8504c0c00ffd089c789c1b830ec1300ffd0"
    "85c0740d833d4001e600000f84ae00000031c0b92200000089448cfce2fa31f60fb6871c01000039c673328b0cb785c97428f64152017422"
    "f641291c751c0fb6413583f8107713890c84506a015ab8806d2400ffd058d95c844446ebc331f60fb6871c01000039c673558b0cb785c974"
    "4bf64152017445f641291c743f0fb6413583f8107736833c8400743050516a015ab8806d2400ffd05958d9448444d805480f4f00d8d9dfe0"
    "ddd89e770f0fb64135806152fc8b1484806252fc46eba043e916ffffff81c488000000619d83ec245631f6")
# docs/mod_editor/nfl2k5_front_office_ledger.S, assembled by GNU as 2.42 (--32; objcopy -O binary -j .text). The test
# reassembles the source and compares. Position independent; the data address is patched at install.
LEDGER_CAVE = bytes.fromhex(
    "9c60bb7adaad0ba16cf0e3008b15b876e50001d2833da476e500077501423b430475283b13742a891331c9be70f0e3008b3e83e71f83ff07"
    "75014183c60c81fe900ce40072ea894b08eb068913836308003d580200000f83d00000008d34408b0cb570f0e30083e11f83f9070f85ad00"
    "0000837b08007408ff4b08e99f00000089c7b9570200004781ff58020000720231ff8d147f8b149570f0e30083e21f83fa077504e2e1eb77"
    "5789fa4f7905bf570200008d347f8d34b570f0e3008d14528d149570f0e3008b0e890a8b4e04894a048b4e08894a0839c775ce5f29c77906"
    "81c758020000be64f0e3008b1681fa58020000731f29c2790681c258020000741339fa770f8b164281fa58020000720231d2891683c60481"
    "fe6cf0e30072cc403d58020000720231c0894304619da16cf0e300")

# docs/mod_editor/nfl2k5_front_office_injuries.S, assembled by GNU as 2.42 like the others. Position independent.
# injury_seen is at +0, injury_type at +INJURY_TYPE_AT.
INJURY_CAVE = bytes.fromhex(
    "8b4120a900000040751485c0790ae8470000008b4120750668fa660e00c36813670e00c351b8b0660e00ffd05985c07528f6412380742266"
    "f74128ff037518e8160000007413b912000000ba14000000b870e21300ffe031c0c3515231d2b810712400ffd05a5985c0c3")
INJURY_TYPE_AT = 0x24
INJURY_SEEN = 0x000E66F0          # mov eax,[ecx+0x20]; test eax,0x40000000: the Injuries screen's injury line

# label, site, the retail bytes displaced. A label names the cave entry the site jumps (or, with a fifth
# field 0xE8, calls) to.
HOOKS = (
    ("resigning_yes", 0x0024CEC4, "8bcd89353801e600e8dfb1ffff", "sign"),
    ("resigning_no", 0x0024CED6, "8bcdc7053801e60000000000e8c9b1ffff", "sign_no"),
    # merge round 3 (witness 12/10, the Retirement Period stall): only the 6-byte flag store. Retail branches to
    # 0x24CF56 (mov ecx,ebp; call 0x2480B0: the stage advance) from the Retirement Period case (0x24CE58, "Allow
    # retirements of all exiting veterans") and from 0x24CFD2; the 13-byte hook NOPed that block, so those choices
    # never advanced the stage. The cave still stores, advances and restores; 0x24CF56..0x24CF5C stay retail.
    ("free_agency_yes", 0x0024CF50, "89353c01e600", "fa"),
    ("free_agency_no_set", 0x0024CF62, "c7053c01e60000000000", "fa_set0"),
    ("free_agency_no_restore", 0x0024CF91, "8bcde818b1ffff", "fa_restore"),
    ("ledger_writer", LEDGER_WRITER, LEDGER_RETAIL.hex(), "ledger"),
    ("depth_entry", DEPTH_ENTRY, DEPTH_RETAIL.hex(), "depth"),
    ("injury_evaluated", INJURY_SEEN, "8b4120a900000040", "injury_seen"),
    ("injury_status", 0x0013E4C3, "e8e881faff", "injury_type", 0xE8),     # call 0xE66B0
    ("injury_duration", 0x0013E581, "e82a81faff", "injury_type", 0xE8),   # call 0xE66B0
)
GUARDS = ((0x0024CEB0, 0x00F0, "3a2750cf7813846d53cdefdea4d9fcf04cb1c8dcb9e5c41185b5cb27cdfc5740"),
          (0x002BFDF0, 0x0073, "478f3d0a472078f333ab503f12d7733659d8a678385a41759072d9744c04dd0a"),  # the ledger writer
          # the Injuries screen's diagnosis lookup, name and injury line (0xE66B0..0xE6728)
          (0x000E66B0, 0x0079, "6960c7952abce8c04c046bf7ab30cedb39b86fe13b6152f6e8076b30226f7fc4"),
          # its status and duration lines (0x13E4C0..0x13E5B0, the status jump table included)
          (0x0013E4C0, 0x00F1, "dc0f9b7e3e62d7eef75d19804b4c5f62c69fe25d70a863d42c381001b8f2ebb9"),
          # the diagnosis table lookup the generic type goes through (0x13E260, 0x13E270)
          (0x0013E260, 0x0040, "4750b3615c670532bb56a2ac9af406fb672b3a9d5e27414a395e45311a361d9d"))
# The weekly auto-depth entry is pinned by nfl2k5_depth_locks (its sort frame 0x2BDCF0..0x2BDDDF, with its own sites);
# this owner checks only its six displaced bytes there (HOOKS) and the depth-lock owner checks the rest.
_ERRORS = (ValueError, TypeError, KeyError, IndexError, struct.error, OverflowError, AttributeError)


class FrontOfficeDelegationError(ValueError):
    """Unsupported executable, foreign or mixed installation, or no room for the owner."""


def _require(condition, message):
    if not condition:
        raise FrontOfficeDelegationError(message)


def _push_pop(flag):
    return b"\xff\x35" + struct.pack("<I", flag), b"\x8f\x05" + struct.pack("<I", flag)


def _ledger_cave(data_va):
    at = LEDGER_CAVE.index(struct.pack("<I", LEDGER_DATA_PLACEHOLDER))
    return LEDGER_CAVE[:at] + struct.pack("<I", data_va) + LEDGER_CAVE[at + 4:]


def _build(code_va=0, data_va=0):
    """The caves; returns (bytes, label offsets). Every path is balanced on the stack."""
    from .nfl2k5_draft_ai import _Asm
    a = _Asm(code_va)
    push_sign, pop_sign = _push_pop(FLAG_SIGN)
    push_fa, pop_fa = _push_pop(FLAG_FA)

    a.label("sign")
    a.b(push_sign.hex())                                   # push dword [0xE60138]
    a.b("8935" + struct.pack("<I", FLAG_SIGN).hex())       # mov [0xE60138], esi
    a.b("8bcd")                                            # mov ecx, ebp
    a.call(STAGE_ADVANCE)
    a.b(pop_sign.hex())                                    # pop dword [0xE60138]
    a.jmp_abs(COMMON_TAIL)

    a.label("sign_no")
    a.b(push_sign.hex())                                   # push dword [0xE60138]
    a.b("c705" + struct.pack("<I", FLAG_SIGN).hex() + "00000000")  # mov dword [0xE60138], 0 (retail's "no")
    a.b("8bcd")                                            # mov ecx, ebp
    a.call(STAGE_ADVANCE)
    a.b(pop_sign.hex())                                    # pop dword [0xE60138]
    a.jmp_abs(COMMON_TAIL)

    a.label("fa")
    a.b(push_fa.hex())                                     # push dword [0xE6013C]
    a.b("8935" + struct.pack("<I", FLAG_FA).hex())         # mov [0xE6013C], esi
    a.b("8bcd")                                            # mov ecx, ebp
    a.call(STAGE_ADVANCE)
    a.b(pop_fa.hex())                                      # pop dword [0xE6013C]
    a.jmp_abs(COMMON_TAIL)

    a.label("fa_set0")
    a.b("c705" + struct.pack("<I", FLAG_FA).hex() + "00000000")  # mov dword [0xE6013C], 0
    a.b("be" + struct.pack("<I", TEAM_BASE).hex())         # mov esi, 0xE3C600 (displaced by the site)
    a.jmp_abs(FA_LOOP)

    a.label("fa_restore")
    # The user declined delegation, so the retail 0 is the intended setting; no old value to restore.
    a.b("8bcd")                                            # mov ecx, ebp
    a.call(STAGE_ADVANCE)
    a.jmp_abs(COMMON_TAIL)

    a.label("ledger")
    a.b(_ledger_cave(data_va).hex())                       # docs/mod_editor/nfl2k5_front_office_ledger.S
    a.jmp_abs(LEDGER_RESUME)

    a.label("depth")
    a.b(DEPTH_CAVE.hex())                                  # docs/mod_editor/nfl2k5_front_office_depth.S
    a.jmp_abs(DEPTH_RESUME)

    a.label("injury_seen")                                 # docs/mod_editor/nfl2k5_front_office_injuries.S
    a.b(INJURY_CAVE[:INJURY_TYPE_AT].hex())
    a.label("injury_type")
    a.b(INJURY_CAVE[INJURY_TYPE_AT:].hex())
    return a.assemble(), a.labels


def code_for(code_va=0, data_va=0):
    body, _labels = _build(code_va, data_va)
    _require(len(body) <= CODE_SIZE, "Front Office delegation cave exceeds its allocation")
    return body.ljust(CODE_SIZE, b"\xcc")


def _cave_jump(va, target, size, label, opcode=0xE9):
    _require(size >= 5, f"{label}: site too small")
    return (bytes([opcode]) + struct.pack("<i", target - va - 5)).ljust(size, b"\x90")


def sites(code_va=0):
    _body, labels = _build(0)
    out = []
    for name, va, before, label, *opcode in HOOKS:
        old = bytes.fromhex(before)
        out.append((name, va, old, _cave_jump(va, code_va + labels[label], len(old), name, *opcode)))
    return out


def allocations(payload):
    """{"code": row, "data": row} of an installed owner (both, exactly as REQUESTS asks)."""
    from . import nfl2k5_xbe_space as space
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    by = {r["kind"]: r for r in rows}
    _require(len(rows) == 2 and set(by) == {"code", "data"}
             and (by["code"]["size"], by["code"]["align"]) == (CODE_SIZE, 16)
             and (by["data"]["size"], by["data"]["align"]) == (DATA_SIZE, 16),
             "Missing or foreign Front Office delegation allocation")
    return by


def allocation(payload):
    return allocations(payload)["code"]


def _site(payload, va, retail, label):
    from . import nfl2k5_xbe_space as space
    try:
        if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
            return None
        code_va = allocation(payload)["va"]
    except _ERRORS:
        return None
    _body, labels = _build(0)
    return va, retail, _cave_jump(va, code_va + labels[label], len(retail), label)


def depth_site(payload):
    """(va, retail bytes, installed bytes) of the weekly auto-depth entry jump when this owner has an allocation, else
    None. The depth-lock owner's frame check over 0x2BDCF0 uses it to judge the frame with retail's first bytes."""
    return _site(payload, DEPTH_ENTRY, DEPTH_RETAIL, "depth")


def ledger_site(payload):
    """(va, retail bytes, installed bytes) of the ledger writer's jump when this owner has an allocation, else None.
    The SportsCenter news owner's guard over 0x2BFDF0 uses it to judge the writer with retail's first instruction."""
    from . import nfl2k5_xbe_space as space
    try:
        if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
            return None
        code_va = allocation(payload)["va"]
    except _ERRORS:
        return None
    _body, labels = _build(0)
    return LEDGER_WRITER, LEDGER_RETAIL, _cave_jump(LEDGER_WRITER, code_va + labels["ledger"], 5, "ledger_writer")


def _recognize(payload):
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_cave_oracle import XbeImage
    image = XbeImage(payload)
    present = any(r["owner"] == OWNER for r in space.layout(payload)["allocations"])
    rows = allocations(payload) if present else None
    owned = rows["code"] if rows else None
    edits = sites(owned["va"] if owned else 0)
    states = set()
    for _name, va, before, after in edits:
        raw = image.read(va, len(before))
        states.add("retail" if raw == before else "applied" if owned and raw == after else "foreign")
    if owned:
        raw = image.read(owned["va"], CODE_SIZE)
        states.add("retail" if raw == b"\xcc" * CODE_SIZE else
                   "applied" if raw == code_for(owned["va"], rows["data"]["va"]) else "foreign")
    _require(states in ({"retail"}, {"applied"}), "Foreign or mixed Front Office delegation site/code")
    from .nfl2k5_injured_reserve_screen import injury_sites
    for va, size, digest in GUARDS:
        content = bytearray(image.read(va, size))
        for _name, at, before, _after in edits:
            if va <= at and at + len(before) <= va + size:
                content[at - va:at - va + len(before)] = before
        for _name, at, before, after in injury_sites(payload):
            if va <= at and at + len(before) <= va + size and content[at - va:at - va + len(after)] == after:
                content[at - va:at - va + len(before)] = before
        _require(hashlib.sha256(content).hexdigest() == digest,
                 f"Foreign Front Office delegation prerequisite at {va:#x}")
    return next(iter(states))


def status(payload):
    try:
        return _recognize(payload)
    except _ERRORS:
        return "foreign"


def apply(payload):
    """Install the owner (idempotent). Returns (payload, receipt)."""
    from . import nfl2k5_xbe_space as space
    from .nfl2k5_bump_strength import _sections, section_digest
    from .nfl2k5_cave_oracle import XbeImage
    before = payload
    state = status(payload)
    if state == "applied":
        return payload, dict(status="already_applied", before_sha256=hashlib.sha256(before).hexdigest(),
                             after_sha256=hashlib.sha256(payload).hexdigest(), changed_bytes=0, edits=[])
    _require(state == "retail", "Front Office delegation source is foreign")
    allocation_receipt = {}
    if not any(r["owner"] == OWNER for r in space.layout(payload)["allocations"]):
        if space.status(payload) == "retail":
            payload, allocation_receipt = space.apply(payload, REQUESTS, scaleout=True)
        else:
            _require(space.is_scaleout(payload), "Front Office delegation needs the scale-out allocator")
            payload, allocation_receipt = space.extend_scaleout(payload, REQUESTS)
    rows = allocations(payload)
    code_va = rows["code"]["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va, rows["data"]["va"]))
    edits = sites(code_va)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for name, va, old, new in edits:
        off = image.offset(va, len(old))
        _require(bytes(buf[off:off + len(old)]) == old, f"Front Office delegation site {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    _require(_recognize(result) == "applied" and space.status(result) == "applied",
             "Front Office delegation postcondition failed")
    return result, dict(status="applied", code_va=hex(code_va),
                        before_sha256=hashlib.sha256(before).hexdigest(),
                        after_sha256=hashlib.sha256(result).hexdigest(),
                        changed_bytes=space.count_differing_bytes(before, result),
                        file_growth=len(result) - len(before), allocation=allocation_receipt,
                        edits=[dict(label=name, va=hex(va), before=old.hex(), after=new.hex())
                               for name, va, old, new in edits])


__all__ = ["OWNER", "REQUESTS", "CODE_SIZE", "DATA_SIZE", "HOOKS", "GUARDS", "FLAG_SIGN", "FLAG_FA", "LEDGER_WRITER",
           "LEDGER_CAVE", "DEPTH_ENTRY", "DEPTH_CAVE", "INJURY_CAVE", "code_for", "sites", "allocation", "allocations", "ledger_site",
           "depth_site", "status", "apply",
           "FrontOfficeDelegationError"]
