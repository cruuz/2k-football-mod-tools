"""EXPERIMENTAL / UNWITNESSED: the1wam's lineman rating adjustment for the game's own OVERALL.

the1wam's rule per position replaces the earlier single rule. It touches the overall only, neither gameplay nor
appearance:

    Tackle   360 lb and above: calculated as 295 lb
             350-359 lb: calculated as 335 lb
             330-349 lb: calculated as 325 lb
             306-329 lb: unchanged
             305 lb and below: calculated as 315 lb
    Guard    340 lb and above: calculated as 315 lb
             339 lb and below: calculated as 300 lb
    Center   310 lb and above: calculated as 290 lb
             309 lb and below: calculated as 295 lb

Checked against his own lists (PROVED OFFLINE, the game's routine under Unicorn): of his 77 listed linemen 74 read
exactly the overall he wrote down and three differ by one point.

Research: where the overall comes from
-------------------------------------
Retail ``default.xbe`` computes the displayed OVR in three routines. All addresses are Xbox
virtual addresses; the player record in memory is the 0x54-byte ROST record itself (position
at +0x35, weight at +0x2A stored as pounds minus 150, height at +0x2B in inches, the 28
rating bytes from +0x36).

``FUN_00246d90`` -> displayed integer::

    OVR = round(100 * FUN_00246d80(player))          ; fadd/fsub 0.5 then cvttss2si at 0x245960

``FUN_00246d80`` -> ``edx = [player+0x35]`` then ``FUN_00246d60``; ``FUN_00246d60`` looks the
position's rating profile up in the 17-entry pointer table at ``0x00AC4948`` (``mov ebx,
[edx*4+0xac4948]``) and tail-calls ``FUN_00246c00`` with it.

``FUN_00246c00`` -> the profile blend::

    profile = {float base, float span, int n, entry* rows}     ; rows are 4 bytes: w, lo, hi, attr
    avg     = SUM(w * (V(attr)*100 - lo) / (hi - lo)) / SUM(w)
    OVR01   = clamp01((avg - base) * 0.7 / span + 0.3)         ; 0.7 at 0x4EFE08, 0.3 at 0x4EFE0C

``FUN_00246a80`` -> one derived attribute ``V(attr)``, from the 15-entry descriptor table at
``0x00AC47C0`` (pairs of ``{int slots, descriptor*}``)::

    M  = (SUM(w_i * rating_i/100) - 0.25 * A * (1 - consistency/100)) / SUM(w_i)
    F  = G*s + (1 - s) when s >= 0, else G*s + 1               ; s and G are descriptor fields
    V  = F*M + 0.005 * max(0, height - Href) + 0.001 * max(0, (weight_raw + 150) - Wref)

The height coefficient 0.005 is at ``0x004EFE40`` and the weight coefficient 0.001 at
``0x004E63FC``; the reads are ``movzx eax,[ebx+0x2b]`` at ``0x00246B3F`` (height) and
``movzx edx,[ebx+0x2a]`` / ``add edx,0x96`` at ``0x00246B89`` (weight, +150).

So weight really does move the overall, and for the offensive line it is the only body term:

* ``C`` = 50% attribute 0 (lo 10, hi 74) + 50% attribute 1 (lo 10, hi 75), base 0.40 span 0.70
* ``G`` = 60% attribute 0 (10, 75) + 40% attribute 1 (10, 76)
* ``T`` = 40% attribute 0 (10, 78) + 60% attribute 1 (10, 80)
* attribute 0 = 0.1 agility + 0.4 strength + 0.5 run blocking, ``Href`` 1000, ``Wref`` 300
* attribute 1 = 0.05 speed + 0.15 agility + 0.3 strength + 0.5 pass blocking, ``Href`` 1000,
  ``Wref`` 290

``Href`` 1000 is larger than any legal height, so the height term is dead for C, G and T: an
offensive lineman's overall does not move with height at all. Weight above 300 (attribute 0)
and above 290 (attribute 1) adds 0.1 per pound to that attribute's 0-100 value, which is worth
roughly 0.15 OVR per pound once the profile divides by ``hi - lo`` and the base/span rescale
runs. A 72 strength / 68 run block / 66 pass block guard reads 69 at 294 lb, 72 at 317 lb and
73 at 326 lb; at 360 lb the same retail player reads 78.

The patch
---------
``FUN_00246c00`` has exactly one caller in the image, the ``call`` at ``0x00246D6E`` inside
``FUN_00246d60``, and every overall in the game goes through it. The patch retargets that one
call to an 89-byte wrapper in a dead cave. The wrapper, for the offensive line position codes
only, writes the substituted weight into the record, calls the retail routine unchanged, and
puts the real byte back before returning. A non-lineman takes a plain ``jmp`` to the retail
routine and no memory is read or written at all.

Nothing else reads the substituted value: collision physics, animation selection, commentary
and every other consumer of ``[player+0x2A]`` runs outside the window, which is what "only
the overall rating, not gameplay" asks for. The stored roster byte is never changed, so a
patched disc and a retail disc read each other's rosters unchanged.

Two pinned .text spans, no new data, no image growth. Unwitnessed in game.
"""

from __future__ import annotations

import struct
from typing import Mapping

from . import nfl2k5_rdata_sites as rdata

# --- the research, pinned for the report and for the tests (never written) -------------------
OVERALL_DISPLAY_VA = 0x00246D90      # round(100 * overall)
OVERALL_ENTRY_VA = 0x00246D80        # overall(player): edx = [player+0x35]
OVERALL_DISPATCH_VA = 0x00246D60     # profile lookup + the only call to the blend
OVERALL_BLEND_VA = 0x00246C00        # the per-profile weighted blend
ATTRIBUTE_VA = 0x00246A80            # one derived attribute, where height and weight enter
POSITION_PROFILE_TABLE_VA = 0x00AC4948
ATTRIBUTE_TABLE_VA = 0x00AC47C0
HEIGHT_READ_VA = 0x00246B3F          # movzx eax, byte ptr [ebx+0x2b]
WEIGHT_READ_VA = 0x00246B89          # movzx edx, byte ptr [ebx+0x2a] ; add edx, 0x96
HEIGHT_COEFFICIENT_VA = 0x004EFE40   # 0.005 per inch over Href
WEIGHT_COEFFICIENT_VA = 0x004E63FC   # 0.001 per pound over Wref
HEIGHT_COEFFICIENT = 0.005
WEIGHT_COEFFICIENT = 0.001
# (attribute, Href inches, Wref pounds) for the two attributes an offensive line profile uses.
LINE_ATTRIBUTE_REFERENCES = ((0, 1000.0, 300.0), (1, 1000.0, 290.0))

# --- the record fields the wrapper touches ---------------------------------------------------
WEIGHT_FIELD = 0x2A                  # pounds - 150
POSITION_FIELD = 0x35
WEIGHT_BIAS = 150

# --- the1wam's rule --------------------------------------------------------------------------
LINE_POSITION_CODES = (12, 13, 14)   # C, G, T
C, G, T = LINE_POSITION_CODES
# Per position: descending (lower bound, calculated as), then the weight every lighter man is calculated as. A tackle has
# a light band of his own: 305 lb and below. The 306-329 lb tackle keeps his real weight.
UPPER_BANDS = {C: ((310, 290),), G: ((340, 315),), T: ((360, 295), (350, 335), (330, 325))}
LIGHT_READS_LB = {C: 295, G: 300, T: 315}
LIGHT_THROUGH_LB = {C: 309, G: 339, T: 305}


class LinemanRatingError(ValueError):
    """The executable does not carry the retail overall dispatch or the retail cave."""


def substituted_weight(position: int, weight: int) -> int:
    """The weight the patched overall reads, in pounds. Non-linemen keep their own weight."""

    if int(position) not in LINE_POSITION_CODES:
        return int(weight)
    position, weight = int(position), int(weight)
    for lower, effective in UPPER_BANDS[position]:
        if weight >= lower:
            return effective
    return LIGHT_READS_LB[position] if weight <= LIGHT_THROUGH_LB[position] else weight


def substituted_weight_raw(position: int, weight_raw: int) -> int:
    """The same rule on the stored byte (pounds minus 150), which is what the cave compares."""

    return substituted_weight(position, int(weight_raw) + WEIGHT_BIAS) - WEIGHT_BIAS


# --- the two patched spans -------------------------------------------------------------------
# FUN_00246d60 as shipped. The whole routine is pinned so the profile table address and the
# calling convention are checked with the call target; only the call's rel32 moves.
HOOK_VA = OVERALL_DISPATCH_VA
RETAIL_HOOK = bytes.fromhex("8b442404538b1c954849ac005051e88dfeffff5bc20400")
HOOK_CALL_OFFSET = 0x0E              # the `call rel32` inside RETAIL_HOOK
assert RETAIL_HOOK[HOOK_CALL_OFFSET] == 0xE8 and len(RETAIL_HOOK) == 0x17

# 0x1D2400..0x1D2460: six 16-byte-aligned `mov eax,[eax+imm8]; ret` accessor stubs that no
# call, jump or dword anywhere in the image reaches (scan 2026-09-22: every E8/E9 rel32 in
# every section and every dword at every file offset). They sit inside a 464-byte dead run
# from 0x1D23C1 (the `ret 0xc` of FUN_001d2390 ends at 0x1D23C1) to 0x1D2591, and the cave
# reservation manifest claims none of it.
CAVE_VA = 0x001D2400
CAVE_SIZE = 0x60
RETAIL_CAVE = bytes.fromhex(
    "8b400cc3" "909090909090909090909090"       # mov eax,[eax+0x0c] ; ret ; alignment padding
    "8b4014c3" "909090909090909090909090"       # mov eax,[eax+0x14] ; ret ; alignment padding
    "8b4014c3" "909090909090909090909090"       # mov eax,[eax+0x14] ; ret ; alignment padding
    "8b4014c3" "909090909090909090909090"       # mov eax,[eax+0x14] ; ret ; alignment padding
    "8b4014c3" "909090909090909090909090"       # mov eax,[eax+0x14] ; ret ; alignment padding
    "8b4010c3" "909090909090909090909090"       # mov eax,[eax+0x10] ; ret ; alignment padding
)
assert len(RETAIL_CAVE) == CAVE_SIZE


def _rel32(source_end: int, target: int) -> bytes:
    return struct.pack("<i", target - source_end)


def cave_code(cave_va: int = CAVE_VA) -> bytes:
    """The wrapper, assembled at ``cave_va``.

    ``FUN_00246d60`` reaches it with ``ecx`` = the player, ``ebx`` = the rating profile,
    ``edx`` = the position the profile was chosen with, and the blend's two arguments already
    pushed (``[esp+4]`` player, ``[esp+8]`` the injury-mode flag). It must return the blend's
    float on the FPU stack and pop those two arguments, exactly like ``FUN_00246c00``.

        sub edx,12 ; cmp edx,2 ; ja .plain      ; C=12, G=13, T=14 and nothing else
        mov al,[ecx+0x2a]                       ; the real stored weight byte (flags kept)
        je .tackle
        test edx,edx ; jne .guard
      .center: mov dl,140 ; cmp al,160 ; jae .store   ; 310+ -> 290
        mov dl,145 ; jmp .store                       ; <=309 -> 295
      .guard: mov dl,165 ; cmp al,190 ; jae .store    ; 340+ -> 315
        mov dl,150 ; jmp .store                       ; <=339 -> 300
      .tackle: mov dl,145 ; cmp al,210 ; jae .store   ; 360+ -> 295
        mov dl,185 ; cmp al,200 ; jae .store          ; 350-359 -> 335
        mov dl,175 ; cmp al,180 ; jae .store          ; 330-349 -> 325
        cmp al,155 ; ja .plain                        ; 306-329: retail, no write
        mov dl,165                                    ; <=305 -> 315
      .store: push ecx ; push eax              ; save player and real weight
        mov [ecx+0x2a],dl                       ; the substitution, live only over the call
        push [esp+0x10] ; push ecx              ; the blend's own two arguments, unchanged
        call FUN_00246c00
        pop eax ; pop ecx ; mov [ecx+0x2a],al   ; the real byte back, byte for byte
        ret 8
      .plain:
        jmp FUN_00246c00                        ; not a lineman: retail, with nothing touched
    """

    body = bytearray()
    jumps: list[tuple[int, str]] = []                                 # (offset of a rel8, label)
    labels: dict[str, int] = {}

    def jump(opcode: int, label: str) -> None:
        body.extend((opcode, 0))
        jumps.append((len(body) - 1, label))

    def bands(position: int) -> None:
        for lower, effective in UPPER_BANDS[position]:
            body.extend((0xB2, effective - WEIGHT_BIAS))              # mov dl, effective byte
            body.extend((0x3C, lower - WEIGHT_BIAS))                  # cmp al, lower byte
            jump(0x73, "store")                                       # jae .store

    body += bytes.fromhex("83ea0c" "83fa02")                          # sub edx, 12 ; cmp edx, 2
    jump(0x77, "plain")                                               # ja .plain
    body += bytes((0x8A, 0x41, WEIGHT_FIELD))                         # mov al, [ecx+0x2a]
    jump(0x74, "tackle")                                              # je .tackle
    body += bytes.fromhex("85d2")                                     # test edx, edx
    jump(0x75, "guard")                                               # jne .guard
    for position, label in ((C, "center"), (G, "guard")):
        labels[label] = len(body)
        bands(position)
        body += bytes((0xB2, LIGHT_READS_LB[position] - WEIGHT_BIAS))
        jump(0xEB, "store")                                           # jmp .store
    labels["tackle"] = len(body)
    bands(T)
    body += bytes((0x3C, LIGHT_THROUGH_LB[T] - WEIGHT_BIAS))
    jump(0x77, "plain")                                               # ja .plain
    body += bytes((0xB2, LIGHT_READS_LB[T] - WEIGHT_BIAS))
    labels["store"] = len(body)
    body += b"\x51\x50"                                               # push ecx ; push eax
    body += bytes((0x88, 0x51, WEIGHT_FIELD))                         # mov [ecx+0x2a], dl
    body += bytes.fromhex("ff742410")                                 # push dword [esp+0x10]
    body += b"\x51"                                                   # push ecx
    body += b"\xe8" + _rel32(cave_va + len(body) + 5, OVERALL_BLEND_VA)
    body += b"\x58\x59"                                               # pop eax ; pop ecx
    body += bytes((0x88, 0x41, WEIGHT_FIELD))                         # mov [ecx+0x2a], al
    body += bytes.fromhex("c20800")                                   # ret 8
    labels["plain"] = len(body)
    body += b"\xe9" + _rel32(cave_va + len(body) + 5, OVERALL_BLEND_VA)
    for at, label in jumps:
        body[at] = labels[label] - (at + 1)
    if len(body) > CAVE_SIZE:
        raise LinemanRatingError(f"lineman-rating cave is {len(body)} bytes, over {CAVE_SIZE}")
    return bytes(body)


def cave_bytes(cave_va: int = CAVE_VA) -> bytes:
    code = cave_code(cave_va)
    return code + b"\xcc" * (CAVE_SIZE - len(code))


def patched_hook(cave_va: int = CAVE_VA) -> bytes:
    """The retail routine with its one call retargeted at the cave; four bytes move."""

    out = bytearray(RETAIL_HOOK)
    end = HOOK_VA + HOOK_CALL_OFFSET + 5
    out[HOOK_CALL_OFFSET + 1: HOOK_CALL_OFFSET + 5] = _rel32(end, cave_va)
    return bytes(out)


PATCHED_HOOK = patched_hook()
PATCHED_CAVE = cave_bytes()
CODE_BYTES = len(cave_code())

# Beta 76 to beta 80 (and the beta 81 previews) carried the one rule of 09-23 for C, G and T in 0x40 bytes of the same
# cave. An executable with it reads "legacy": ours, older. apply() updates it in place, revert() takes it out.
LEGACY_CAVE_SIZE = 0x40
LEGACY_CAVE = bytes.fromhex(
    "83ea0c83fa0277328a412ab28f3cc87312b29d3cbe730cb2b13cb473063c9b7719b2a7515088512aff742410"
    "51e8ce470700585988412ac20800e9c1470700cc") + RETAIL_CAVE[LEGACY_CAVE_SIZE:]
assert len(LEGACY_CAVE) == CAVE_SIZE

# Only the call target moves at the hook, and the retail call really did point at the blend.
assert PATCHED_HOOK[:HOOK_CALL_OFFSET + 1] == RETAIL_HOOK[:HOOK_CALL_OFFSET + 1]
assert PATCHED_HOOK[HOOK_CALL_OFFSET + 5:] == RETAIL_HOOK[HOOK_CALL_OFFSET + 5:]
assert (HOOK_VA + HOOK_CALL_OFFSET + 5
        + struct.unpack_from("<i", RETAIL_HOOK, HOOK_CALL_OFFSET + 1)[0]) == OVERALL_BLEND_VA
assert (HOOK_VA + HOOK_CALL_OFFSET + 5
        + struct.unpack_from("<i", PATCHED_HOOK, HOOK_CALL_OFFSET + 1)[0]) == CAVE_VA

UI_LABEL = "the1wam lineman rating adjustment"
HELP_TEXT = ("Retail: the game's own OVERALL adds 0.1 rating point per pound over 300 lb (run "
             "blocking) and over 290 lb (pass blocking), so a heavier lineman reads higher for "
             "nothing but his weight. Patch: while the overall of an offensive lineman is being computed, his "
             "weight follows the1wam's 12-22 rule (2026). Tackles: 360 lb or more counts as 295 lb; 350-359 lb "
             "as 335 lb; 330-349 lb as 325 lb; 306-329 lb stays unchanged; 305 lb or less as 315 lb. Guards: "
             "340 lb or more counts as 315 lb; 339 lb or less as 300 lb. Centers: 310 lb or more counts as "
             "290 lb; 309 lb or less as 295 lb. Only the overall changes: the stored weight, blocking, "
             "collisions, animation, body size and commentary all keep the real number, and the roster file is "
             "untouched. A disc with the earlier rule is updated in place. EXPERIMENTAL / UNWITNESSED.")
BUILD_CAPTION = "the1wam lineman rating adjustment"


def sites() -> list[tuple[str, int, bytes, bytes]]:
    return [("overall_dispatch", HOOK_VA, RETAIL_HOOK, PATCHED_HOOK),
            ("lineman_weight_cave", CAVE_VA, RETAIL_CAVE, PATCHED_CAVE)]


def legacy_sites() -> list[tuple[str, int, bytes, bytes]]:
    """The same two spans as the 09-23 revision left them (the dispatch bytes are this revision's too)."""

    return [("overall_dispatch", HOOK_VA, RETAIL_HOOK, PATCHED_HOOK),
            ("lineman_weight_cave", CAVE_VA, RETAIL_CAVE, LEGACY_CAVE)]


def revert_sites(state: str = "applied") -> list[tuple[str, int, bytes, bytes]]:
    """The exact inverse: patched (or, for "legacy", 09-23) bytes back to retail, same two spans."""

    source = legacy_sites() if state == "legacy" else sites()
    return [(label, va, after, before) for label, va, before, after in source]


def status(payload: bytes) -> str:
    """retail | applied | legacy (the 09-23 rule, updated in place) | foreign."""

    state = rdata.status(payload, sites())
    return "legacy" if state == "foreign" and rdata.status(payload, legacy_sites()) == "applied" else state


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    upgraded = status(payload) == "legacy"
    try:
        source = rdata.apply(payload, revert_sites("legacy"), "lineman-rating update")[0] if upgraded else payload
        patched, receipt = rdata.apply(source, sites(), "lineman-rating")
    except rdata.RdataSiteError as exc:
        raise LinemanRatingError(str(exc)) from exc
    if upgraded:
        receipt = {**receipt, "upgraded_from": "legacy",
                   "changed_bytes": sum(a != b for a, b in zip(payload, patched))}
    return patched, {**receipt, "experimental": True, "witnessed": False, "label": UI_LABEL,
                     "rule": {name: [*(f">= {lower} lb reads as {effective} lb" for lower, effective in UPPER_BANDS[code]),
                                     f"<= {LIGHT_THROUGH_LB[code]} lb reads as {LIGHT_READS_LB[code]} lb"]
                              for name, code in (("C", C), ("G", G), ("T", T))},
                     "scope": "the overall rating only; no gameplay reader of the weight changes",
                     "overall_dispatch": f"0x{HOOK_VA:x}", "overall_blend": f"0x{OVERALL_BLEND_VA:x}",
                     "attribute_routine": f"0x{ATTRIBUTE_VA:x}",
                     "weight_read": f"0x{WEIGHT_READ_VA:x}", "height_read": f"0x{HEIGHT_READ_VA:x}",
                     "cave": f"0x{CAVE_VA:x}..0x{CAVE_VA + CAVE_SIZE:x}", "cave_code_bytes": CODE_BYTES}


def revert(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Put the retail dispatch and the retail dead stubs back byte for byte."""

    state = status(payload)
    if state == "retail":
        return bytes(payload), {"already_applied": True, "edits": [], "changed_bytes": 0}
    try:
        reverted, receipt = rdata.apply(payload, revert_sites(state), "lineman-rating revert")
    except rdata.RdataSiteError as exc:
        raise LinemanRatingError(str(exc)) from exc
    if status(reverted) != "retail":
        raise LinemanRatingError("lineman-rating revert did not restore the retail dispatch")
    return reverted, {**receipt, "reverted": True}


__all__ = ["ATTRIBUTE_TABLE_VA", "ATTRIBUTE_VA", "BUILD_CAPTION", "CAVE_SIZE", "CAVE_VA",
           "CODE_BYTES", "HEIGHT_COEFFICIENT", "HEIGHT_COEFFICIENT_VA", "HEIGHT_READ_VA", "HELP_TEXT",
           "HOOK_CALL_OFFSET", "HOOK_VA", "LEGACY_CAVE", "LIGHT_READS_LB", "LIGHT_THROUGH_LB",
           "LINE_ATTRIBUTE_REFERENCES", "LINE_POSITION_CODES", "LinemanRatingError",
           "OVERALL_BLEND_VA", "OVERALL_DISPATCH_VA", "OVERALL_DISPLAY_VA", "OVERALL_ENTRY_VA",
           "PATCHED_CAVE", "PATCHED_HOOK", "POSITION_FIELD", "POSITION_PROFILE_TABLE_VA",
           "RETAIL_CAVE", "RETAIL_HOOK", "UI_LABEL", "UPPER_BANDS", "WEIGHT_BIAS", "WEIGHT_COEFFICIENT",
           "WEIGHT_COEFFICIENT_VA", "WEIGHT_FIELD", "WEIGHT_READ_VA", "apply", "cave_bytes",
           "cave_code", "legacy_sites", "patched_hook", "revert", "revert_sites", "sites", "status",
           "substituted_weight", "substituted_weight_raw"]
