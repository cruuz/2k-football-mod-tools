"""Majestic 13 executable owner: a slow animation clock for the stadium scenes and the game's open-roof light rule.

Fixed-address, same-length edits to six places of the retail executable. No caves, no allocation, no runtime globals.
Every site is pinned by its exact retail bytes, and by SHA-256 guards over the retail bytes around it (the guards sit
beside the sites, never on them, so they hold on a retail and on an applied image alike).

A. Animation (four sites in .text)
----------------------------------
The game already carries node animation for scenes, but never advances it for the stadium and cityscape scenes. The
per-frame update list calls the cloud-shadow update (0x9D580) once a frame; that call (0x64D86) is redirected to a
function nothing else calls (0x9E0C0, 32 bytes of retail code that no call, jump or pointer reaches). The new body
advances the stadium scene (the object at 0xB66284) with the true frame time, then the cityscape scene (the object at
0xA87B54) with the frame time divided by 16 (its loop becomes a 57.6 minute loop), and then jumps on to 0x9D580, so
the cloud update still runs exactly as before.

  0x9E0C0  mov ecx,[0xB66284]          ; the stadium scene
           call 0x9E102                ; advance it with the true frame time (esi holds the frame time here)
           test esi,esi
           jz   tail                   ; frame time 0 is not "divided": skip the slow scene
           mov ecx,[0xA87B54]          ; the cityscape scene
           call 0x2F0E5                ; the slow clock below
  tail:    jmp  0x9D580
  0x9E102  mov eax,esi                 ; entry A: true frame time
  0x9E104  test ecx,ecx                ; entry B: eax holds the frame time to use
           jz   done
           push eax
           call 0x2F030                ; advance the scene's clock and re-evaluate its channels
  done:    ret
  0x2F0E5  lea eax,[esi-0x02000000]    ; frame time / 16: four off the float's exponent
           jmp  0x9E104

A scene with no animation channels only has its clock advanced, so every other venue is untouched. The three code
sites are 11, 14 and 32 bytes of retail padding or dead code; the call site is five bytes (call 0x9D580 becomes call
0x9E0C0). It is written LAST when applying, and restored FIRST when reverting, so the list never calls into a half
written function.

B. The open-roof light rule: a third name, added in place (two routines in .text)
------------------------------------------------------------------------------------
The game has a rule keyed on the stadium ROW NAME: a roofed venue whose name matches gets one sun-cast player shadow
while its weather stays clamped by the roof. Two copies of the same test decide it: 0x63FB0 (the light selector's,
called from 0x641C5) and 0x9A1E0 (the shadow's, called from 0x9A223). Each reads the current row (0x77460 returns
[0xE5FE64]; the row's first word points at its name) and compares it with L"Texas Stadium", then L"Reliant Stadium",
through 0x30CF0 (case-insensitive exact UTF-16 compare; returns 1 on equal; keeps ebx and esi). Each routine is 55
bytes of code and 9 bytes of nop padding: 64 bytes.

The rule "add, don't replace": the Cowboys' row keeps the name Texas Stadium whenever the
AT&T Stadium model is off (every preset), so the rule must accept THREE names, never trade one for another:

  0x63FB0  push ebx
           call 0x77460
           mov  ebx,[eax]               ; the row's name
           mov  edx,0xE61964            ; L"Texas Stadium" (retail string, guarded)
           mov  ecx,ebx
           call 0x30CF0
           test eax,eax
           jne  done
           mov  edx,0xE61980            ; L"Reliant Stadium" (retail string, guarded)
           mov  ecx,ebx
           call 0x30CF0
           test eax,eax
           jne  done
           mov  edx,0x9A1E8             ; L"Majestic 13", kept in the shadow routine's freed bytes
           mov  ecx,ebx
           call 0x30CF0
  done:    pop  ebx
           ret                          ; 0 or 1 exactly, as retail returns
  0x9A1E0  jmp  0x63FB0                 ; the same test
  0x9A1E8  L"Majestic 13\0"

Both routines keep their entry; nothing outside them jumps into their middles. The name strings in .string_ are not
edited, so Texas Stadium and Reliant Stadium keep the rule on every option mix.

NOT EDITED (the Majestic 13 venue takes the rule as it stands): the rule's two light tables (0x4E75F0 and 0x4E7710,
0x120 bytes each, owned by nfl2k5_modern_color) and its two weather tests (0x61B00 and 0x61B30, three bytes each).
They are shared with Reliant Stadium; this module must never write them (see ``NOT_EDITED``).

With nfl2k5_stadium_sun in the build these two routines hold that module's code, which answers by stadium number, and its
table gives number 49 the same rule. The two rule sites are then its bytes, not this owner's: they count as this owner's
state only while that table entry is there, and apply and revert leave them alone.

C. Optional: the fifth franchise Super Bowl at Majestic 13 (one string in .string_)
----------------------------------------------------------------------------------
Off unless ``apply(..., franchise_super_bowl=True)``. In week 20 of a franchise season the game (0x1332B0) maps the
season index through a jump table to one of six UTF-16 asset codes, 8 bytes each from 0xE79528: index 0 ``s40``,
1 ``s42``, 2 ``s43``, 3 ``s41``, 4 ``s44``, 5 and later ``s45``, and plays the Super Bowl at the first stadium row with
that code. The code of index 4 (0xE79548, L"s44": with the 2026 season, Super Bowl LXV, the mark painted on Majestic
13's field) becomes L"s49", the venue's own code: one byte differs; the whole 8 bytes are this owner's when the switch
is on. With Super Bowl LXV hosted, nfl2k5_super_bowl_hosts (which runs first) has left ``h44`` there; the switch takes
its place. Indexes 1 to 3 belong to that step and are never read or written here; the neighbours ``s40``
(index 0) and ``s45`` (index 5) are guarded. The switch is independent of the six sites above in the bytes, but
``apply`` only sets it together with them (the code must name a venue that is on the disc).

Revert: ``revert`` restores the retail bytes, the call site first.
"""

from __future__ import annotations

import hashlib
import struct
from typing import Mapping

from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_majestic13_xbe"
SCHEMA = "nfl2k5_majestic13_xbe_receipt/v1"
REQUESTS = CAVES = RUNTIME_GLOBALS = ()
DEFAULT_ENABLED = False
BUILD_CAPTION = "Majestic 13 venue: slow scene animation and open-roof light rule"
HELP_TEXT = (
    "Same-length executable edits for the Majestic 13 venue. The stadium and cityscape scenes' own node animation is "
    "advanced once a frame (the cityscape on a 57.6 minute loop), and the game's open-roof light rule, keyed on the "
    "venue row name, also accepts the name Majestic 13 (Texas Stadium and Reliant Stadium keep it). Every other venue, the rule's "
    "light tables and its weather tests are untouched. Not needed unless the Majestic 13 venue is in the build."
)

NAME = "Majestic 13"
assert len(NAME) <= 13

# B. the open-roof rule's name test (docstring section B)
RULE_ROOM = 64
RULE_TEST_VA = 0x63FB0      # the light selector's copy (called from 0x641C5)
RULE_SHADOW_VA = 0x9A1E0    # the shadow's copy (called from 0x9A223)
ROW_GETTER_VA = 0x77460     # returns [0xE5FE64], the current stadium row
NAME_COMPARE_VA = 0x30CF0   # case-insensitive exact UTF-16 compare, 1 on equal
TEXAS_NAME_VA, RELIANT_NAME_VA = 0xE61964, 0xE61980     # the light test's own retail strings (read, never written)
MAJESTIC_NAME_VA = RULE_SHADOW_VA + 8
MAJESTIC_NAME = NAME.encode("utf-16le") + b"\0\0"
RULE_TEST_RETAIL = bytes.fromhex(
    "e8ab3401008b00ba6419e6008bc8e82dcdfcff85c07406b801000000c3"
    "e88e3401008b00ba8019e6008bc8e810cdfcfff7d81bc0f7d8c3" + "90" * 9)
RULE_SHADOW_RETAIL = bytes.fromhex(
    "e87bd2fdff8b00ba1463e6008bc8e8fd6af9ff85c07406b801000000c3"
    "e85ed2fdff8b00ba3063e6008bc8e8e06af9fff7d81bc0f7d8c3" + "90" * 9)


def _rel32(next_va: int, target: int) -> bytes:
    return struct.pack("<i", target - next_va)


def _rule_test() -> bytes:
    code = bytearray(b"\x53")                                                      # push ebx
    code += b"\xe8" + _rel32(RULE_TEST_VA + 6, ROW_GETTER_VA)                      # call 0x77460
    code += b"\x8b\x18"                                                            # mov ebx,[eax]
    exits = []
    for i, name_va in enumerate((TEXAS_NAME_VA, RELIANT_NAME_VA, MAJESTIC_NAME_VA)):
        code += b"\xba" + struct.pack("<I", name_va) + b"\x8b\xcb"                 # mov edx,name ; mov ecx,ebx
        code += b"\xe8" + _rel32(RULE_TEST_VA + len(code) + 5, NAME_COMPARE_VA)      # call 0x30CF0
        if i < 2:
            code += b"\x85\xc0\x75\x00"                                            # test eax,eax ; jne done
            exits.append(len(code) - 1)
    for at in exits:
        code[at] = len(code) - (at + 1)
    code += b"\x5b\xc3"                                                            # done: pop ebx ; ret
    return bytes(code) + b"\x90" * (RULE_ROOM - len(code))


def _rule_shadow() -> bytes:
    code = b"\xe9" + _rel32(RULE_SHADOW_VA + 5, RULE_TEST_VA) + b"\x90" * 3         # jmp 0x63FB0
    code += MAJESTIC_NAME
    return code + b"\x90" * (RULE_ROOM - len(code))


RULE_TEST_APPLIED, RULE_SHADOW_APPLIED = _rule_test(), _rule_shadow()
assert len(RULE_TEST_RETAIL) == len(RULE_SHADOW_RETAIL) == len(RULE_TEST_APPLIED) == len(RULE_SHADOW_APPLIED) == RULE_ROOM
assert RULE_SHADOW_APPLIED[8:8 + len(MAJESTIC_NAME)] == MAJESTIC_NAME

RULE_LABELS = ("majestic13_rule_test", "majestic13_rule_shadow")
SHADOW_BODY_VA = 0x9A220    # the shadow routine that calls the rule (guarded; nfl2k5_stadium_sun rewrites it)

CALL_VA = 0x64D86        # the per-frame update list's call to the cloud-shadow update
CLOUD_UPDATE_VA = 0x9D580
FUNCTION_VA = 0x9E0C0    # a function nothing calls
HELPER_VA = 0x9E102
HELPER_ENTRY_B_VA = 0x9E104
SLOW_CLOCK_VA = 0x2F0E5
CLOCK_VA = 0x2F030       # the retail scene clock advance (called, never edited)

# (label, va, retail bytes, applied bytes, section name), in WRITE order: the call site last.
SITES = (
    ("majestic13_slow_clock", SLOW_CLOCK_VA, bytes([0x90] * 11), bytes.fromhex("8d86000000fe" "e914f00600"), ".text"),
    ("majestic13_helper", HELPER_VA, bytes([0x90] * 14), bytes.fromhex("8bc6" "85c9" "7406" "50" "e8220ff9ff" "c3" "90"), ".text"),
    ("majestic13_function", FUNCTION_VA,
     bytes.fromhex("558beca1507ba80085c074108b0d547ba80085c974065de9540ff9ff5dc20400"),
     bytes.fromhex("8b0d8462b600" "e837000000" "85f6" "740b" "8b0d547ba800" "e80b10f9ff" "e9a1f4ffff" "90"), ".text"),
    ("majestic13_rule_test", RULE_TEST_VA, RULE_TEST_RETAIL, RULE_TEST_APPLIED, ".text"),
    ("majestic13_rule_shadow", RULE_SHADOW_VA, RULE_SHADOW_RETAIL, RULE_SHADOW_APPLIED, ".text"),   # after the routine it jumps to
    ("majestic13_call", CALL_VA, bytes.fromhex("e8f5870300"), bytes.fromhex("e835930300"), ".text"),
)
assert all(len(a) == len(b) for _l, _v, a, b, _s in SITES)
assert SITES[-1][0] == "majestic13_call"

# C. the optional franchise site: the season-index-4 venue code (see the module docstring)
FRANCHISE_VA = 0xE79548
FRANCHISE_RETAIL_CODE, FRANCHISE_CODE = "s44", "s49"
#: what nfl2k5_super_bowl_hosts leaves here when Super Bowl LXV has its own host row; the switch may replace it
FRANCHISE_HOST_CODE = "h44"
FRANCHISE_SITE = ("majestic13_franchise_super_bowl", FRANCHISE_VA, FRANCHISE_RETAIL_CODE.encode("utf-16le") + b"\0\0",
                  FRANCHISE_CODE.encode("utf-16le") + b"\0\0", ".string_")
assert len(FRANCHISE_SITE[2]) == len(FRANCHISE_SITE[3]) == 8
#: how the switch was checked (carried in the receipt): not in a running franchise
FRANCHISE_EVIDENCE = (
    "WITNESSED OFFLINE: the game's own site pick (the function at 0x1332B0) run in the Unicorn emulator on the patched "
    "executable and the roster's stadium rows returns row 48, Majestic 13, for season index 4 and the retail or host "
    "rows for every other index (tools/b82/majestic13_site_pick.py, tests/mod_editor/test_b82_majestic13_site_pick.py). "
    "Not seen in a running franchise."
)
# the venue codes of season index 0 (before it; three hosts' codes lie between) and of index 5 (right after it)
FRANCHISE_GUARDS = ((0xE79528, "s40".encode("utf-16le") + b"\0\0"), (0xE79550, "s45".encode("utf-16le") + b"\0\0"))

# The rule's light tables and weather tests: shared with Reliant Stadium, owned elsewhere, never written here.
NOT_EDITED = (
    ("rule_light_day", 0x4E75F0, 0x120),
    ("rule_light_afternoon", 0x4E7710, 0x120),
    ("rule_weather_test_rain", 0x61B00, 3),
    ("rule_weather_test_snow", 0x61B30, 3),
)

# SHA-256 over retail bytes beside the sites (never on them): padding neighbours, the retail callees, the call
# site's neighbours, the rule routines' neighbours and callees, and the two retail names the rule test reads.
GUARDS = (
    (0x2F0B5, 48, "0cf963170bbab7f63e9e717de366c51c276c6b7166921d0d5dbe6f827fe11191"),
    (0x2F0F0, 16, "e867514718c971e48a8cb4f83ea51cba87f3c0b571e6fbd4fe6c99085585f078"),
    (0x9E0A0, 32, "616922966b8ade883546e8b78a0977ed77e2b0278f1c9631b9be3de8b41ee580"),
    (0x9E0E0, 34, "b3e31b79a80f323554d7a7016dce0877b4121adf697cfa4dbf63cd45871c40c5"),
    (0x9E110, 16, "9942e4a02ef422e489165c22a2ad1b3ff85e930761f5f4a216d07da59d54b111"),
    (0x64D60, 38, "8eeb9cd42143f6f106649da24802b1c38cd3098bb64ff57856ddb779ee60efdb"),
    (0x64D8B, 40, "1dbb06ac1f7b9615708b8c60273837c5475d4b0aca1a82eed02e52053e2fef60"),
    (0x2F030, 48, "2112f30394d159f41bc6e7e5cbc4ac11f4350e328f65c01e4b123f017f10e3bb"),
    (0x9D580, 48, "8bab9d28daf07487ee1e4ef645517003f885adb5da3f1ae413f2b4130e18130c"),
    (0x63FA0, 16, "40073e10090b8a80399750b3f6c917c81e6fedeab45863673b6b5f74720bef10"),
    (0x63FF0, 16, "5f02b5adabe19add9d3c969540649815c4ddf0f6cc2b2faa96c58ff0334cbaa4"),
    (0x9A1D0, 16, "322ca86d7a697bc277fa8cfe03eefb37688809035c58e4ac550f7e595d1f1443"),
    (0x9A220, 16, "3a614a4fcad33fd7615d0d51bcec748cc95a1a0b5c843a3c2c86e7ba2d61f83f"),
    (0x77460, 6, "7c9e7af1a2a6b9ffe466ebe498282729f78a2b390c2b4c55957b09fb8570a3c5"),
    (0x30CF0, 0x49, "e0fa07c12dbb43326a2cd20d8b61250dfd8362640ecd23cd47362b2e5037ce53"),
    (0xE61964, 28, "302fb09b2140ac77637621feedd8abdd571a66adda7dcc857ef8f512bceb0961"),   # L"Texas Stadium"
    (0xE61980, 32, "0c8cca43ee4831862a161287f3517656b6dfadded1bc1c10935e66508980bc15"),  # L"Reliant Stadium"
)
# The dead function in full, as retail holds it (also the SITES retail bytes; kept as a digest for the pin).
FUNCTION_RETAIL_SHA256 = "4548dca167844d44128b5b4559c7ecdb8febecd541ffc121f0d0a9bfd0257433"
assert hashlib.sha256(SITES[2][2]).hexdigest() == FUNCTION_RETAIL_SHA256


class Majestic13Error(ValueError):
    """The Majestic 13 executable edits cannot be applied to this executable."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise Majestic13Error(message)


def own_sites(payload: bytes) -> tuple:
    """SITES without the two rule routines while nfl2k5_stadium_sun's code is in them."""
    from . import nfl2k5_stadium_sun as sun
    return tuple(s for s in SITES if s[0] not in RULE_LABELS) if sun.installed(payload) else SITES


def _site_states(payload: bytes) -> dict[str, str]:
    """'retail' / 'applied' / 'foreign' for every site; raises Majestic13Error when the guards or sections differ."""
    from . import nfl2k5_stadium_sun as sun
    try:
        image = XbeImage(payload)
        by_number = sun.installed(payload)
        for va, size, digest in GUARDS:
            if by_number and va == SHADOW_BODY_VA:                  # that module's own span, checked by its status
                continue
            if hashlib.sha256(image.read(va, size)).hexdigest() != digest:
                raise Majestic13Error(f"Majestic 13: bytes beside the site at {va:#x} changed; rebuild from a supported base")
        states = {}
        for label, va, retail, applied, section in SITES:
            found = image.read(va, len(retail))
            if image.section(va, len(retail)).name != section:
                raise Majestic13Error(f"Majestic 13: {label} is not in section {section}")
            states[label] = "retail" if found == retail else "applied" if found == applied else "foreign"
        if by_number:
            own = {state for label, state in states.items() if label not in RULE_LABELS}
            ok = len(own) == 1 and sun.sun_status(payload) == "applied" and (sun.serves_majestic(payload) or own == {"retail"})
            states.update(dict.fromkeys(RULE_LABELS, own.pop() if ok else "foreign"))
        return states
    except Majestic13Error:
        raise
    except Exception as exc:  # a malformed or reduced image: OracleError, struct.error, IndexError ...
        raise Majestic13Error(f"Majestic 13: executable not readable ({exc})") from exc


def site_states(payload: bytes) -> dict[str, str]:
    try:
        return _site_states(payload)
    except Majestic13Error:
        return {label: "foreign" for label, *_rest in SITES}


def franchise_status(payload: bytes) -> str:
    """'retail' (switch off: season index 4 plays at s44, or at the hosts step's own row h44), 'applied' (at s49, Majestic 13) or 'foreign' (another code there, or
    the neighbouring codes of index 0 and 5 are not retail's)."""
    label, va, retail, applied, section = FRANCHISE_SITE
    try:
        image = XbeImage(payload)
        if image.section(va, len(retail)).name != section:
            return "foreign"
        if any(image.read(at, len(data)) != data for at, data in FRANCHISE_GUARDS):
            return "foreign"
        found = image.read(va, len(retail))
    except Exception:  # noqa: BLE001 - a malformed or reduced image
        return "foreign"
    hosted = FRANCHISE_HOST_CODE.encode("utf-16le") + b"\0\0"
    return "retail" if found in (retail, hosted) else "applied" if found == applied else "foreign"


def status(payload: bytes) -> str:
    """'retail' (all six sites retail), 'applied' (all six applied), otherwise 'foreign' (a partial or other state)."""
    try:
        states = set(_site_states(payload).values())
    except Majestic13Error:
        return "foreign"
    return states.pop() if len(states) == 1 and states <= {"retail", "applied"} else "foreign"


def verify(payload: bytes, *, enabled: bool = True, franchise_super_bowl: bool | None = None) -> dict[str, object]:
    """Raise unless the six sites are in the requested state; with ``franchise_super_bowl`` True or False, also unless
    the franchise site is (None: not checked)."""
    if type(enabled) is not bool or status(payload) != ("applied" if enabled else "retail"):
        raise Majestic13Error("Majestic 13 executable edits do not match the requested state")
    franchise = franchise_status(payload)
    if franchise_super_bowl is not None and franchise != ("applied" if franchise_super_bowl else "retail"):
        raise Majestic13Error("Majestic 13's franchise Super Bowl code does not match the requested state")
    return dict(state="applied" if enabled else "retail", enabled=enabled, name=NAME, franchise_super_bowl=franchise,
                sites=[dict(label=label, va=hex(va), size=len(retail)) for label, va, retail, _a, _s in SITES])


def _write_franchise(payload: bytes, target: str) -> bytes:
    """The franchise site set to ``target`` ('applied' or 'retail'), its section re-pinned. Refuses a foreign site."""
    label, va, retail, applied, _section = FRANCHISE_SITE
    state = franchise_status(payload)
    _require(state != "foreign", f"Majestic 13: the franchise venue code at {va:#x} is not retail's or this owner's")
    data = applied if target == "applied" else retail
    if state == target:
        return payload
    image = XbeImage(payload)
    buf = bytearray(payload)
    at = image.offset(va, len(data))
    buf[at:at + len(data)] = data
    header = image.section(va, len(data)).header
    for section in _sections(payload):
        if section.header_offset == header:
            buf[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(buf), section)
    result = bytes(buf)
    _require(franchise_status(result) == target, "Majestic 13: the franchise venue code read back differently")
    return result


def _write(payload: bytes, target: str) -> tuple[bytes, list[int]]:
    """Write every site to its ``target`` ('applied' or 'retail') after checking all of them; re-pin touched sections."""
    states = _site_states(payload)
    _require("foreign" not in states.values(), f"Majestic 13 sites are foreign ({states}); refusing to patch")
    _require(len(set(states.values())) == 1, f"Majestic 13 sites are partly applied ({states}); refusing to patch")
    image = XbeImage(payload)
    buf = bytearray(payload)
    order = own_sites(payload)
    order = order if target == "applied" else tuple(reversed(order))      # call site last on apply, first on revert
    touched: set[int] = set()
    for _label, va, retail, applied, _section in order:
        data = applied if target == "applied" else retail
        at = image.offset(va, len(data))
        if bytes(buf[at:at + len(data)]) != data:
            buf[at:at + len(data)] = data
            touched.add(image.section(va, len(data)).header)
    # Only the sections that changed are re-pinned; the other owners' digests stay verbatim.
    for section in _sections(payload):
        if section.header_offset in touched:
            buf[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(buf), section)
    return bytes(buf), sorted(touched)


def _receipt(payload: bytes, result: bytes, touched: list[int], state: str) -> Mapping[str, object]:
    changed = sum(1 for a, b in zip(payload, result) if a != b)
    franchise = franchise_status(result)
    edits = [dict(label=label, va=hex(va), size=len(retail)) for label, va, retail, _a, _s in own_sites(result)]
    out = {"schema": SCHEMA, "owner": OWNER, "state": state, "already_applied": result == payload and state == "applied",
           "changed_bytes": changed, "name": NAME, "sections_repinned": touched, "franchise_super_bowl": franchise,
           "edits": edits}
    if franchise == "applied":      # the whole 8-byte code is this owner's while the switch is on
        edits.append(dict(label=FRANCHISE_SITE[0], va=hex(FRANCHISE_VA), size=len(FRANCHISE_SITE[2])))
        out["franchise_super_bowl_evidence"] = FRANCHISE_EVIDENCE
    return out


def apply(payload: bytes, *, franchise_super_bowl: bool = False) -> tuple[bytes, Mapping[str, object]]:
    """Write all six sites (the call site last) and re-pin the .text section digest. Idempotent on an
    applied image; refuses a foreign or partly applied one with Majestic13Error and writes nothing.

    ``franchise_super_bowl``: also point the fifth franchise Super Bowl's venue code at s49 (docstring section C).
    False leaves that code as it is (retail's on a fresh build); it is never put back here, ``revert`` does that."""
    _require(type(franchise_super_bowl) is bool, "franchise_super_bowl must be True or False")
    state = status(payload)
    _require(state in ("retail", "applied"), f"Majestic 13 sites are {state}; refusing to patch")
    if franchise_super_bowl:
        _require(franchise_status(payload) != "foreign",
                 f"Majestic 13: the franchise venue code at {FRANCHISE_VA:#x} is not retail's or this owner's")
    result, touched = (payload, []) if state == "applied" else _write(payload, "applied")
    _require(status(result) == "applied", "Majestic 13 post-apply verification failed")
    if franchise_super_bowl:
        result = _write_franchise(result, "applied")
        _require(status(result) == "applied", "Majestic 13 post-apply verification failed")
    return result, _receipt(payload, result, touched, "applied")


def revert(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Restore the retail bytes (the call site first) and re-pin the touched sections. Idempotent on a retail image."""
    state = status(payload)
    _require(state in ("retail", "applied"), f"Majestic 13 sites are {state}; refusing to revert")
    franchise = franchise_status(payload)
    _require(franchise != "foreign" or state == "retail",
             f"Majestic 13: the franchise venue code at {FRANCHISE_VA:#x} is not retail's or this owner's")
    result = _write_franchise(payload, "retail") if franchise == "applied" else payload
    if state == "retail":
        return result, _receipt(payload, result, [], "retail")
    result, touched = _write(result, "retail")
    _require(status(result) == "retail", "Majestic 13 post-revert verification failed")
    return result, _receipt(payload, result, touched, "retail")


def reservations(payload: bytes) -> list[dict[str, object]]:
    """The six sites' spans on an applied image, and the franchise venue code's when that switch is on."""
    verify(payload)
    rows = [dict(owner=OWNER, start=hex(va), end=hex(va + len(retail)), size=len(retail),
                 basis="one pinned same-length rewrite of retail padding, a dead function, one call or a rule routine kept at its entry; no runtime space")
            for _label, va, retail, _applied, _section in own_sites(payload)]
    if franchise_status(payload) == "applied":
        _label, va, retail, _applied, _section = FRANCHISE_SITE
        rows.append(dict(owner=OWNER, start=hex(va), end=hex(va + len(retail)), size=len(retail),
                         basis="the fifth franchise Super Bowl's venue code, one pinned same-length string; no runtime space"))
    return rows


__all__ = [
    "BUILD_CAPTION", "FRANCHISE_EVIDENCE", "FRANCHISE_SITE", "FRANCHISE_VA", "GUARDS", "HELP_TEXT", "Majestic13Error", "NAME", "NOT_EDITED",
    "OWNER", "SITES", "apply", "franchise_status", "reservations", "revert", "site_states", "status", "verify",
]
