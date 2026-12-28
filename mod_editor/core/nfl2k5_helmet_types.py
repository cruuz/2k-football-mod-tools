"""The SpeedFlex as the modern helmet (beta 81).

Three added meshes in the distance model and the close-up body (nfl2k5_player_parts, beside hair, gear and the Guardian
Cap): the shell with the team's own helmet art, its bumpers, pads and chin cup, and a detail layer (vents, the flex panel,
strap, clip, screws) with one shared texture. A cave after the helmet's number step shows them, and hides the older modern
helmet, for every player who

* wears the modern helmet (roster record +0x0C bit 6),
* has helmet type 0 (+0x0F bits 5-7; type 1 keeps the older modern helmet), and
* wears no Guardian Cap (+0x53 bit 5): the cap was fitted over the older helmet and keeps it underneath.

When the shared texture, the team's art or the shell is missing, nothing changes and the player keeps the older helmet.
The cave writes only to the instance the game is building. Helmet numbers stay the game's own pieces: the shell is shaped
so that every number set lies on top of it.

The game sets the mirror strength of its own three shells before every drawing (day, night, hall, shade and the matte
switch). A second piece of code copies that value from the hidden older shell to the SpeedFlex, so both look alike.
"""
from __future__ import annotations

import base64
import json
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

from . import nfl2k5_guardian_cap_nxt as cap
from . import nfl2k5_hair_styles as hair
from . import nfl2k5_player_parts as parts

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "nfl2k5_helmet_types"
GEOMETRY_PATH, DETAIL_PATH = DATA / "geometry.json", DATA / "detail.png"
SCHEMA = "nfl2k5-helmet-types/1"
OWNER = "nfl2k5_helmet_types"
CODE_SIZE = 704
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
MODERN_OFFSET, MODERN_BIT, NO_HEAD_BIT = 0x0C, 0x40, 0x80
TYPE_OFFSET, TYPE_MASK = 0x0F, 0xE0
SHELL, GEAR, DETAIL, TEXTURE = "SFLX_shell", "SFLX_gear", "SFLX_detail", "sflx_detail"
MATERIALS = (SHELL, GEAR, DETAIL)                                    # in drawing order
OLDER = ("HI_HELMET_C", "LOGO_helmet_C", "HELMET_C_accessories")     # hidden while the SpeedFlex is shown
_GLOSS = {parts.FLAGS_FIELD: 0x80005900, 0x60: 0x205F0008, 0x70: 0x02060203}      # the shell's own reflection word; mirror 0.35 until the first refresh
LIKE = {hair.LO: {SHELL: "HI_HELMET_C", GEAR: "HELMET_C_accessories", DETAIL: "LOGO_helmet"},
        cap.BODY: dict.fromkeys(MATERIALS, "NECKROLL1")}
WORDS = {hair.LO: {}, cap.BODY: {SHELL: _GLOSS, GEAR: cap._OPAQUE, DETAIL: cap._DECAL}}
#: right after the helmet's number: mov eax, [esi+0xC]; test eax, eax
HOOK_VA, HOOK_RETAIL, RESUME_VA = 0x8F062, bytes.fromhex("8b460c85c0"), 0x8F067
SHOW_REFLECTION, REFLECTIONS = 0x8E430, 0xB65440
TABLES = 192
#: the two calls of the game's mirror refresh (player, factor), which returns with ret 8
REFRESH_VA, REFRESH_CALLS = 0x8FAD0, ((0x8FDDE, bytes.fromhex("e8edfcffff")), (0x8FE96, bytes.fromhex("e835fcffff")))
OLDER_SHELL_SLOT, CLOSE_SLOTS, MIRROR = 0xB65321, 0x7C, 9      # HI_HELMET_C's number in the distance model, the close-up head


class HelmetTypeError(ValueError):
    """Unsupported, foreign or incomplete installation."""


def require(condition: Any, message: str) -> None:
    if not condition:
        raise HelmetTypeError(message)


def available() -> bool:
    return GEOMETRY_PATH.is_file() and DETAIL_PATH.is_file()


# ------------------------------------------------------------------------------------------------ meshes and texture

@lru_cache(maxsize=1)
def pieces() -> Mapping[str, tuple[parts.Piece, ...]]:
    document = json.loads(GEOMETRY_PATH.read_text(encoding="utf-8"))
    require(document.get("schema") == SCHEMA, "the helmet geometry has another schema")
    return {key: tuple(parts.Piece(
        owner="helmets", material=name, like=LIKE[key][name],
        like_submesh="HI_HELMET_C" if key == hair.LO else None, records=base64.b64decode(rows[name]["records"]),
        strips=cap._split(rows[name]["strip"]), words=WORDS[key].get(name, {}),
        palette=tuple((s, e, tuple(map(tuple, w))) for s, e, w in document["palette"]) if key == cap.BODY else ())
        for name in MATERIALS) for key, rows in document["scenes"].items()}


#: 32 + 128 + six P8 sizes + palette, rounded up
RESOURCE_MEMORY = 89_088


def resources(_payload: bytes) -> list[bytes]:
    return [texture_span()]


@lru_cache(maxsize=1)
def texture_span() -> bytes:
    """The detail layer (alpha included), 256 x 256."""
    return cap._p8_span(TEXTURE, DETAIL_PATH, 256)


# ------------------------------------------------------------------------------------------------ executable

def code_for(code_va: int) -> bytes:
    """After the helmet's number: ebx = roster record, edi = the instance being built, [ebp+8] = model row (0 distance
    model, 1 close-up body, 2 close-up head), [ebp+0x10] and [ebp-0x14] = the two team texture selectors."""
    from .nfl2k5_draft_ai import _Asm
    word = lambda v: struct.pack("<I", v & 0xFFFFFFFF).hex()          # noqa: E731
    blob, at = bytearray(), {}
    for name in (*MATERIALS, *OLDER, TEXTURE):
        at[name] = code_va + CODE_SIZE - TABLES + len(blob)
        blob += (name + "\0").encode("utf-16le")
        blob += bytes(-len(blob) % 4)
    require(len(blob) <= TABLES, f"the helmet names need {len(blob)} bytes")
    a = _Asm(code_va)
    a.b("9c60fc")                                               # pushfd; pushad; cld
    a.b("85db"); a.j32("0f84", "done")                          # no record
    a.b("83fbff"); a.j32("0f84", "done")
    a.b("85ff"); a.j32("0f84", "done")                          # no instance
    a.b("837d0802"); a.j32("0f87", "done")
    a.b(f"8a430c24{MODERN_BIT | NO_HEAD_BIT:02x}3c{MODERN_BIT:02x}"); a.j32("0f85", "done")    # the modern helmet, on a head
    a.b(f"f643{TYPE_OFFSET:02x}{TYPE_MASK:02x}"); a.j32("0f85", "done")                          # another helmet type
    a.b(f"f643{cap.RECORD_OFFSET:02x}{cap.RECORD_BIT:02x}"); a.j32("0f85", "done")               # a Guardian Cap
    a.b("68" + word(at[TEXTURE]) + "31c9" + "ba" + word(cap.TXTR)); a.call(cap.FIND_RESOURCE)    # the detail texture
    a.b("85c0"); a.j32("0f84", "done")
    a.b("50")                                                   # [esp+8] detail texture
    a.b("8b4d10" "8b55ec" "8d0c4a" "8d0c49" "c1e105")           # ecx = ([ebp+0x10] * 2 + [ebp-0x14]) * 3 * 32
    a.b("ff348d" + word(REFLECTIONS))                           # [esp+4] the reflection
    a.b("a1" + word(cap.COLUMN_LO) + "837d0800"); a.j8("74", "column")
    a.b("a1" + word(cap.COLUMN_HI))
    a.label("column")
    a.b("01c8" "8b0485" + word(cap.TEAM_TEXTURES) + "85c0"); a.j32("0f84", "drop2")
    a.b("50")                                                   # [esp] the team's helmet art
    a.b("837d0802"); a.j8("74", "older")                        # the close-up head carries only the older helmet
    a.b("be" + word(at[SHELL]) + "8b0424"); a.j32("e8", "show")
    a.j32("0f82", "drop3")                                      # no shell: the older helmet stays
    a.b("be" + word(at[SHELL]) + "8b442404" + "b9" + word(SHOW_REFLECTION)); a.j32("e8", "bind")
    a.b("be" + word(at[GEAR]) + "8b0424"); a.j32("e8", "show")
    a.b("be" + word(at[DETAIL]) + "8b442408"); a.j32("e8", "show")
    a.label("older")
    for name in OLDER:
        a.b("be" + word(at[name])); a.j32("e8", "find")
        a.j8("72", "gone_" + name)
        a.b("834908" "01")                                      # or dword [ecx+8], 1: hidden
        a.label("gone_" + name)
    a.label("drop3"); a.b("58")
    a.label("drop2"); a.b("58" "58")
    a.label("done")
    a.b("619d" + HOOK_RETAIL.hex()); a.jmp_abs(RESUME_VA)
    # eax = texture, esi = the material's name: shown with it; carry set when the texture or the material is missing
    a.label("show")
    a.b("b9" + word(cap.SHOW_TEXTURE))
    a.label("bind")
    a.b("85c0"); a.j8("74", "absent")
    a.b("50" "51"); a.j32("e8", "find")
    a.j8("72", "none")
    a.b("89d0" "5a" "89f9" "ffd2" "f8c3")                       # eax = material, ecx = instance; the call takes the texture
    a.label("none"); a.b("58" "58")
    a.label("absent"); a.b("f9c3")
    # esi = a name: edx = the material's index, ecx = its record in the instance; carry set when it is not there
    a.label("find")
    a.b("8b571c")                                               # edx = the instance's material count
    a.label("next")
    a.b("4a"); a.j8("78", "absent")
    a.b("89d1" "c1e107" "034f20" "51" "8b09" "85c9"); a.j8("74", "skip")
    a.b("56")
    a.label("letter")
    a.b("668b01" "663b06"); a.j8("75", "differs")
    a.b("83c102" "83c602" "6685c0"); a.j8("75", "letter")
    a.b("5e" "59" "f8c3")
    a.label("differs"); a.b("5e")
    a.label("skip"); a.b("59"); a.j8("eb", "next")
    # instead of the game's mirror refresh: the refresh itself, then the older shell's value for the SpeedFlex
    a.label("refresh")
    a.b("ff742408" "ff742408"); a.call(REFRESH_VA)              # the same two arguments
    a.b("60fc" "8b542424" "8b422c")                             # edx = the player, eax = his record
    a.b("8b4a14" "89cf")                                        # distance model: one instance holds both shells
    a.b("f6401301" "0fb605" + word(OLDER_SHELL_SLOT)); a.j8("74", "model")
    a.b("8b4a1c" "8b7a18" "0fb605" + word(OLDER_SHELL_SLOT + CLOSE_SLOTS))     # close-up: from the head to the body
    a.label("model")
    a.b("85c9"); a.j8("74", "kept")
    a.b("85ff"); a.j8("74", "kept")
    a.b("3b411c"); a.j8("7d", "kept")
    a.b("c1e007" "034120" f"8a58{MIRROR:02x}")                   # bl = the value the game just set
    a.b("be" + word(at[SHELL])); a.j32("e8", "find"); a.j8("72", "kept")
    a.b(f"8859{MIRROR:02x}")
    a.label("kept"); a.b("61" "c20800")
    code = a.assemble()
    require(len(code) <= CODE_SIZE - TABLES, f"the helmet code is {len(code)} bytes")
    return bytes(code).ljust(CODE_SIZE - TABLES, b"\xcc") + bytes(blob).ljust(TABLES, b"\xcc")


@lru_cache(maxsize=4)
def refresh_entry(code_va: int) -> int:
    start = bytes.fromhex("ff742408ff742408e8")
    code = code_for(code_va)
    require(code.count(start) == 1, "the mirror refresh has no single start")
    return code_va + code.index(start)


def sites(code_va: int) -> list[tuple[str, int, bytes, bytes]]:
    return [("helmet type after the helmet's number", HOOK_VA, HOOK_RETAIL,
             b"\xe9" + struct.pack("<i", code_va - HOOK_VA - 5))] + [
        ("helmet mirror refresh", va, before, b"\xe8" + struct.pack("<i", refresh_entry(code_va) - va - 5))
        for va, before in REFRESH_CALLS]


def _space():
    from . import nfl2k5_xbe_space as space
    return space


def allocation(payload: bytes) -> dict | None:
    space = _space()
    if space.status(payload) != "applied":
        return None
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    if not rows:
        return None
    require(len(rows) == 1 and (rows[0]["kind"], rows[0]["size"]) == ("code", CODE_SIZE), "foreign helmet type allocation")
    return rows[0]


def _state(payload: bytes) -> tuple[str, dict | None]:
    from . import nfl2k5_rdata_sites as rdata
    from .nfl2k5_cave_oracle import XbeImage
    require(_space().status(payload) != "foreign", "foreign executable layout")
    found = allocation(payload)
    if found is None or (code := XbeImage(payload).read(found["va"], CODE_SIZE)) == b"\xcc" * CODE_SIZE:
        require(rdata.status(payload, sites(0x14DA000)) == "retail", "the code after the helmet's number is already changed")
        return "retail", found
    require(code == code_for(found["va"]), "foreign helmet type code")
    require(rdata.status(payload, sites(found["va"])) == "applied", "mixed helmet type hook")
    return "applied", found


def status(payload: bytes) -> str:
    try:
        return _state(payload)[0]
    except (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError):
        return "foreign"


code_status = status


def reservations(payload: bytes) -> list[dict]:
    found = allocation(payload)
    rows = [r for r in _space().reservations(payload) if r["owner"] == OWNER]
    return rows + [dict(owner=OWNER, start=hex(va), end=hex(va + len(before)), size=len(before),
                        basis="pinned live " + label + "; not a cave")
                   for label, va, before, _after in sites(found["va"] if found else 0x14DA000)]


def apply(payload: bytes) -> tuple[bytes, dict[str, Any]]:
    """Install the code (the last allocator owner) and its hook. Idempotent."""
    from . import nfl2k5_rdata_sites as rdata
    space = _space()
    state, found = _state(payload)
    if state == "applied":
        return payload, {"owner": OWNER, "already_applied": True, "changed_bytes": 0}
    result = payload
    if found is None:
        result, _ = (space.apply(result, REQUESTS, scaleout=True) if space.status(result) == "retail"
                     else space.extend_scaleout(result, REQUESTS))
        found = allocation(result)
    require(found is not None, "no room was reserved for the helmet types")
    result, installed = space.install_code(result, OWNER, code_for(found["va"]))
    result, hook = rdata.apply(result, sites(found["va"]), OWNER)
    require(status(result) == "applied", "the helmet types did not read back from the executable")
    return result, {"owner": OWNER, "already_applied": False, "code_va": hex(found["va"]), "code_install": installed, **hook}


install_code = apply
