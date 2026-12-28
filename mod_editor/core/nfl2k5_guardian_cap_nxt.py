"""The Guardian Cap NXT 2.0, worn over whichever helmet a player owns (beta 81).

Added meshes in the distance model and the close-up body (nfl2k5_player_parts, so they sit beside hair styles, captain
patches and Modern helmets): the padded shell, matte, with the team's own helmet art; three versions of the stripe (running
through, cut at the seams, none on the brow pad); the name plates; a detail layer (seams, stitching, openings, clips,
stickers) with one shared texture; and the player's number for the two clubs that wear it on the cap. ``CLUBS`` says what
each club's cap looks like in 2026 photos. All hidden by default. A cave after the game's helmet binder shows them for

* players whose roster record +0x53 has bit 5 set (the same switch the older overlay used), and
* everyone on the field in the practice modes (mode 0..3) and in the 2-Minute Drill (nfl2k5_two_minute_drill), without
  touching a saved choice; in games only the players who wear one in real life. The mode word keeps its value after
  practice, so the size of the loaded player pool is asked too: 22 while a
  practice or a game is loaded, 1 for the menus' player pictures, which stay as they are.

The helmet stays drawn underneath. When the detail texture, the team's art or the shell is missing, nothing is shown
and the player keeps the normal helmet. The cave writes only to the instance the game is building.
"""
from __future__ import annotations

import base64
import json
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

from . import nfl2k5_hair_styles as hair
from . import nfl2k5_player_parts as parts

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "nfl2k5_guardian_cap_nxt"
GEOMETRY_PATH, DETAIL_PATH, RAMS_PATH = DATA / "geometry.json", DATA / "detail.png", DATA / "rams.png"
SCHEMA = "nfl2k5-guardian-cap-nxt/2"
OWNER = "nfl2k5_guardian_cap_nxt"
BUILD_KEY = "guardian_caps_2026"
BUILD_CAPTION = "Guardian Caps (experimental)"
HELP_TEXT = (
    "EXPERIMENTAL / UNWITNESSED. The padded Guardian Cap NXT 2.0 as its own, larger model over the helmet, in the team's "
    "colors and with its logo. Only players marked in the roster wear one: the 2026 roster marks players who wear it in "
    "games, and you can switch it for anyone on the Players page (Guardian cap). In practice every player on the field "
    "wears one. NEEDS HAIR STYLES: the caps go into the "
    "player models together with the hair, so turning Hair styles off turns this off too. 128 MB only.")
CODE_SIZE = 1024
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
RECORD_OFFSET, RECORD_BIT = 0x53, 0x20
SHELL, DETAIL, PLATE, TEXTURE = "GCAP_shell", "GCAP_detail", "GCAP_plate", "gcap_detail"
STRIPES = ("GCAP_s0", "GCAP_s1", "GCAP_s2")                         # through / cut at the seams / none on the brow pad
LOGOS = ("GCAP_l0", "GCAP_l1", "GCAP_l2")                           # the logo as most clubs have it / with a long foot / large
SIDE, BROW = ("GCAP_n0", "GCAP_n1"), ("GCAP_n2", "GCAP_n3")         # left and right digit: beside the logo / on the brow pad
MATERIALS = (SHELL, *LOGOS, *STRIPES, PLATE, DETAIL, *SIDE, *BROW)           # in drawing order
RAMS_TEXTURE = "gcap_rams"
#: what a club's cap shows (selector code of the club: flags); stripe version in bits 0-1, logo version in bits 5-6
SIDE_NUMBER, BROW_NUMBER, OWN_ART, LONG_LOGO, LARGE_LOGO = 0x04, 0x08, 0x10, 0x20, 0x40
CLUBS = {11: 1, 14: 1, 22: 1 | BROW_NUMBER, 24: SIDE_NUMBER, 23: OWN_ART,
         27: LONG_LOGO, 1: LONG_LOGO, 2: LARGE_LOGO}                # IND MIA PIT LAC LAR, TB ATL BAL
KIT_NAMES_VA = 0xB30710                                             # L"11h0.iff": home, +0x20 away
#: matte: the reflection word of the accessories, not the shell's 0x8000FF00; the detail layer copies the helmet decal.
#: The close-up body has no such materials: the neck roll's record with the words the distance model's ones differ by.
BODY = parts.HI_BODY
_OPAQUE, _DECAL = {0x60: 0x205F0008, 0x70: 0x02060203}, {0x70: 0x02060203}
_DIGIT = {0x50: 0x133, 0x70: 0x02060203}
_KIND = {name: "digit" if name in SIDE + BROW else "decal" if name == DETAIL else "opaque" for name in MATERIALS}
LIKE = {hair.LO: {"opaque": "HELMET_C_accessories", "decal": "LOGO_helmet", "digit": "NUMBER_helmet_A_L"},
        BODY: dict.fromkeys(("opaque", "decal", "digit"), "NECKROLL1")}
WORDS = {hair.LO: {}, BODY: {"opaque": _OPAQUE, "decal": _DECAL, "digit": _DIGIT}}
HOOK_VA, HOOK_RETAIL, RESUME_VA = 0x8F02E, bytes.fromhex("8b55ec8bc2"), 0x8F033
SHOW_TEXTURE, SHOW_DIGIT, FIND_RESOURCE, TXTR = 0x8E3F0, 0x8E8D0, 0x449E0, 0x52545854
DIGITS_VA = 0xA86C04                             # helmet digits: [(10 + digit) * 3 + side], as 0x8E910 reads them
TEAM_TEXTURES, COLUMN_LO, COLUMN_HI = 0xB65428, 0x4EF3A4, 0x4EF3A0    # helmet C's column of the team texture table
MODE_VA = 0xE5FF80
DRILL_VA = 0xE6014C                                       # 2 or 3 = the 2-Minute Drill (3: a new series is due), 0 or 1 in the game
POOL_VA = 0xB65274                                        # player instances loaded: 22 on a field, 1 in the menus
MAX_STRIP = 4000
TABLES = 336                                     # the clubs' flags and the names, at the end of the code
#: P8 with six sizes, as the game's own helmet02 carries them: side -> (palette offset, format word)
#: side: (place of the palette behind the pixels of all six sizes, format word). The graphics chip reads palettes at multiples
#: of 64 only: 87,360 is one, 21,840 is not, so the small texture has 48 empty bytes in front of its palette.
FORMATS = {256: (87360, 0x08860B29), 128: (21888, 0x07760B29)}


class GuardianCapError(ValueError):
    """Unsupported, foreign or incomplete installation."""


def require(condition: Any, message: str) -> None:
    if not condition:
        raise GuardianCapError(message)


def available() -> bool:
    return GEOMETRY_PATH.is_file() and DETAIL_PATH.is_file() and RAMS_PATH.is_file()


# ------------------------------------------------------------------------------------------------ meshes and texture

def _split(strip: list[int]) -> tuple[tuple[int, ...], ...]:
    """Pieces short enough for one draw batch; each starts on an even step, so no triangle turns over."""
    out, at = [], 0
    while len(strip) - at > MAX_STRIP:
        out.append(tuple(strip[at:at + MAX_STRIP]))
        at += MAX_STRIP - 2
    return (*out, tuple(strip[at:]))


@lru_cache(maxsize=1)
def pieces() -> Mapping[str, tuple[parts.Piece, ...]]:
    document = json.loads(GEOMETRY_PATH.read_text(encoding="utf-8"))
    require(document.get("schema") == SCHEMA, "the guardian cap geometry has another schema")
    out = {}
    for key, rows in document["scenes"].items():
        out[key] = tuple(parts.Piece(
            owner="helmets", material=name, like=LIKE[key][_KIND[name]],
            like_submesh="HI_HELMET_C" if key == hair.LO else None, records=base64.b64decode(rows[name]["records"]),
            strips=_split(rows[name]["strip"]), words=WORDS[key].get(_KIND[name], {}),
            palette=tuple((s, e, tuple(map(tuple, w))) for s, e, w in document["palette"]) if key == BODY else ())
            for name in MATERIALS)
    return out


#: both textures: 32 + 128 + six P8 sizes + palette each, rounded up (nfl2k5_player_scenes.memory_estimate)
RESOURCE_MEMORY = 89_088 + 23_552


def resources(_payload: bytes) -> list[bytes]:
    """This owner's textures for the shared step (``nfl2k5_player_scenes``)."""
    return [texture_span(), rams_span()]


@lru_cache(maxsize=1)
def texture_span() -> bytes:
    """The detail layer (alpha included), 256 x 256."""
    return _p8_span(TEXTURE, DETAIL_PATH, 256)


@lru_cache(maxsize=1)
def rams_span() -> bytes:
    """The Rams' cap, blue with yellow panels, in the cap's own layout, 128 x 128."""
    return _p8_span(RAMS_TEXTURE, RAMS_PATH, 128)


def _p8_span(name: str, path: Path, side: int) -> bytes:
    """An uncompressed P8 resource with six sizes and one palette for all of them."""
    from PIL import Image
    tx = hair._tool("nfl_txtr")
    image = Image.open(path).convert("RGBA")
    require(image.size == (side, side), f"{name} must be {side} x {side}")
    levels = [image]
    for _ in range(5):
        last = levels[-1].convert("RGBa")                      # weighted by alpha, so black edges do not spread
        levels.append(last.resize((last.width // 2, last.height // 2), Image.BOX).convert("RGBA"))

    def key(p):
        r, g, b, a = p
        a = min(255, round(a / 8.5) * 8.5)
        if a == 0:
            return 0, 0, 0, 0
        if max(r, g, b) - min(r, g, b) < 6:                    # cloth and seams: grey; faint texels need fewer levels
            step = 17 if a > 200 else 51 if a > 60 else 85
            return (int(min(255, round(r / step) * step)),) * 3 + (int(round(a)),)
        return tuple(int(min(255, round(c / 36.4) * 36.4)) for c in (r, g, b)) + (255 if a > 127 else 128,)
    exact = {p for level in levels for p in level.getdata()}
    if len(exact) <= 256:
        key = tuple
    colours = sorted({key(p) for p in exact})
    require(len(colours) <= 256, f"{name} needs {len(colours)} colours")
    index = {c: i for i, c in enumerate(colours)}
    video = b"".join(tx.swizzle_2d(bytes(index[key(p)] for p in level.getdata()), level.width, level.height, 1)
                     for level in levels)
    palette_at, format_word = FORMATS[side]
    require(0 <= palette_at - len(video) < 64 and palette_at % 64 == 0, f"{name}: the sizes changed")
    video = video.ljust(palette_at, b"\0")
    palette = bytearray(1024)
    for i, (r, g, b, a) in enumerate(colours):
        palette[4 * i:4 * i + 4] = bytes((b, g, r, a))
    video += bytes(palette)
    system = bytearray(128)
    system[0x0C:0x10] = b"TXTR"
    raw_name = (name + "\0").encode("utf-16le")
    system[32:32 + len(raw_name)] = raw_name
    descriptor = (32 + len(raw_name) + 3) & ~3
    struct.pack_into("<i", system, 0x10, 32 - 0x10 + 1)
    struct.pack_into("<i", system, 0x14, descriptor - 0x14 + 1)
    struct.pack_into("<5I", system, descriptor, 0, 0, palette_at, format_word, 0)
    body = bytes(system) + video
    span = struct.pack("<4s7I", b"TXTR", len(body), 128, len(body) - 128, 0, 0, 0, 0) + body
    chunk = tx.parse_chunks(span)[0]
    info = tx.parse_texture(tx.decode_chunk(span, chunk)[0], chunk)
    require((info.name, info.format_name, info.width, info.height, info.mip_levels) == (name, "P8", side, side, 6),
            f"{name} does not read back")
    return span


def _drawn(key: str, decoded: bytes) -> dict[str, tuple[bytes, list[list[int]]]]:
    """{material name: (its vertex records, its strips counted from its own first vertex)} for this cap's meshes."""
    topology = hair._tool("nfl_scne_gltf")
    lay = hair.layout(key, decoded)
    out = {}
    for row in lay.submesh_rows:
        if row["name"] not in MATERIALS:
            continue
        strips = [list(b) for _mode, b in topology.decode_batches(decoded, row["command"], row["words"])]
        first, last = min(map(min, strips)), max(map(max, strips))
        records = b"".join(bytes(decoded[at + v * stride:at + (v + 1) * stride])
                           for v in range(first, last + 1) for at, stride in lay.streams)
        out[row["name"]] = (records, [[i - first for i in s] for s in strips])
    return out


def resource_status(payload: bytes) -> str:
    """retail (no part of the cap) / applied (both models and the texture, exactly) / foreign, for outer 3. Pieces of
    other owners beside it do not matter."""
    try:
        scenes = {key: _drawn(key, parts.scene(payload, key)) for key in pieces()}
        spans = [hair._chunk_span(payload, c) for c in hair._chunks(payload) if c.kind == "TXTR"]
        art = [s for s in spans if hair._tool("nfl_txtr").parse_chunks(s, allow_trailing=True) and _name(s) in (TEXTURE, RAMS_TEXTURE)]
    except (ValueError, IndexError, KeyError, struct.error):
        return "foreign"
    if not art and not any(scenes.values()):
        return "retail"
    want = {key: {p.material: (p.records, [list(s) for s in p.strips]) for p in rows} for key, rows in pieces().items()}
    return "applied" if scenes == want and sorted(art) == sorted(resources(b"")) else "foreign"


def image_status(path: Path | str) -> str:
    """retail / applied / foreign for a disc image: the models, the texture and the code together."""
    from . import mod_build
    from .nfl2k5_player_scenes import read_outer3
    states = {status(mod_build._xbe_bytes(Path(path))), resource_status(read_outer3(path))}
    return states.pop() if len(states) == 1 else "foreign"


def wearers(path: Path | str) -> list[str]:
    """The players of the image's main roster who wear the cap (read only)."""
    from . import nfl2k5_roster_records as rr
    resource = hair.main_roster(path)
    document = rr.RosterDocument(resource[rr.RESOURCE_HEADER_SIZE:], base=0, source="image",
                                 resource_header=resource[:rr.RESOURCE_HEADER_SIZE])
    return [f"{p.first} {p.last}" for p in document.players if p.record.guardian_cap]


def _name(span: bytes) -> str:
    tx = hair._tool("nfl_txtr")
    chunk = tx.parse_chunks(span, allow_trailing=True)[0]
    return tx.parse_texture(tx.decode_chunk(span, chunk)[0], chunk).name


# ------------------------------------------------------------------------------------------------ executable

def club_table() -> bytes:
    return bytes(CLUBS.get(code, 0) for code in range(40))


def code_for(code_va: int, everyone_practice: bool = True) -> bytes:
    """After the helmet binder: ebx = roster record, edi = the instance being built, [ebp+8] = model row, [ebp+0x10] and
    [ebp-0x14] = the two team texture selectors the binder was given (the second is home 0 / away 1)."""
    require(type(everyone_practice) is bool, "caps for everyone in practice must be on or off")
    from .nfl2k5_draft_ai import _Asm
    word = lambda v: struct.pack("<I", v & 0xFFFFFFFF).hex()          # noqa: E731
    blob, at = bytearray(club_table()), {}
    for name in (*STRIPES, *SIDE, *BROW, *LOGOS, SHELL, DETAIL, PLATE, TEXTURE, RAMS_TEXTURE):    # the first ten: 16 bytes each
        at[name] = code_va + CODE_SIZE - TABLES + len(blob)
        blob += (name + "\0").encode("utf-16le")
        blob += bytes(-len(blob) % 4)
    require(len(blob) <= TABLES and at[STRIPES[2]] - at[STRIPES[0]] == 32 and at[SIDE[1]] - at[SIDE[0]] == 16
            and at[LOGOS[2]] - at[LOGOS[0]] == 32,
            "the guardian cap names moved")
    a = _Asm(code_va)
    a.b("9c60fc")                                               # pushfd; pushad; cld
    a.b("85db"); a.j32("0f84", "done")                          # no record
    a.b("83fbff"); a.j32("0f84", "done")
    a.b("85ff"); a.j32("0f84", "done")                          # no instance
    a.b("837d0801"); a.j32("0f87", "done")                      # row 0 (lo_body) or 1 (hi_body) only
    a.b("f6430c80"); a.j32("0f85", "done")                      # the "no head" bit
    a.b(f"f643{RECORD_OFFSET:02x}{RECORD_BIT:02x}")             # test byte [ebx+0x53], 0x20
    a.j8("75", "wear")
    if everyone_practice:
        a.b("833d" + word(POOL_VA) + "01"); a.j32("0f86", "done")   # cmp dword [pool], 1; jbe done (a menu picture)
        a.b("833d" + word(MODE_VA) + "03"); a.j8("76", "wear")      # cmp dword [mode], 3; jbe wear
        a.b("833d" + word(MODE_VA) + "08"); a.j32("0f85", "done")   # the 2-Minute Drill: a situation (8) that a practice
        a.b("833d" + word(DRILL_VA) + "02"); a.j32("0f82", "done")  # screen armed (nfl2k5_two_minute_drill)
    else:
        a.j32("e9", "done")
    a.label("wear")
    a.b("68" + word(at[TEXTURE]) + "31c9" + "ba" + word(TXTR)); a.call(FIND_RESOURCE)     # the detail texture
    a.b("85c0"); a.j32("0f84", "done")
    a.b("50")                                                   # [esp+0xC] detail texture
    # helmet C's art of this team, whichever helmet the player owns (the cap's layout is helmet C's)
    a.b("8b4d10" "8b55ec" "8d0c4a" "8d0c49" "c1e105")           # ecx = ([ebp+0x10] * 2 + [ebp-0x14]) * 3 * 32
    a.b("a1" + word(COLUMN_LO) + "837d0800"); a.j8("74", "column")
    a.b("a1" + word(COLUMN_HI))
    a.label("column")
    a.b("01c8" "8b0485" + word(TEAM_TEXTURES) + "85c0"); a.j32("0f84", "drop1")
    a.b("50")                                                   # [esp+8] the team's helmet art
    # the club from the kit's file name, two digits; anything else counts as a club without marks of its own
    a.b("8b55ec" "83e201" "c1e205" "81c2" + word(KIT_NAMES_VA))  # edx = the kit's name
    a.b("0fb702" "83e830" "83f803"); a.j8("77", "plain")        # the first digit, 0-3
    a.b("0fb74a02" "83e930" "83f909"); a.j8("77", "plain")
    a.b("8d0480" "8d0441")                                      # eax = first * 10 + second
    a.b("0fb680" + word(at[STRIPES[0]] - 40)); a.j8("eb", "club")
    a.label("plain"); a.b("31c0")
    a.label("club")
    a.b("50")                                                   # [esp+4] the club's flags
    a.b("ff742404")                                             # [esp] the art of shell and stripe
    a.b(f"a8{OWN_ART:02x}"); a.j8("74", "art")
    a.b("817a0630002e00"); a.j8("75", "art")                    # only the first kit wears that helmet: L"0."
    a.b("68" + word(at[RAMS_TEXTURE]) + "31c9" + "ba" + word(TXTR)); a.call(FIND_RESOURCE)
    a.b("85c0"); a.j8("74", "art")
    a.b("890424")
    a.label("art")
    a.b("be" + word(at[SHELL]) + "8b0424"); a.j32("e8", "show")
    a.j32("0f82", "drop4")                                      # no shell: the normal helmet
    a.b("8b742404" "83e660" "d1ee" "81c6" + word(at[LOGOS[0]]) + "8b0424"); a.j32("e8", "show")   # bits 5-6: 16 bytes each
    a.b("8b742404" "83e603" "c1e604" "81c6" + word(at[STRIPES[0]]) + "8b0424"); a.j32("e8", "show")
    a.b("be" + word(at[PLATE]) + "8b442408"); a.j32("e8", "show")
    a.b("be" + word(at[DETAIL]) + "8b44240c"); a.j32("e8", "show")
    # the number, two digits as on the photos; [esp+4] keeps the flags
    a.b("be" + word(at[SIDE[0]]) + f"f6442404{SIDE_NUMBER:02x}"); a.j8("75", "number")
    a.b("be" + word(at[BROW[0]]) + f"f6442404{BROW_NUMBER:02x}"); a.j32("0f84", "drop4")
    a.label("number")
    a.b("8b4320" "c1e803" "83e07f" "83f80a"); a.j32("0f82", "drop4")      # eax = the jersey number
    a.b("83f863"); a.j32("0f87", "drop4")
    a.b("d40a" "0fb6cc" "0fb6c0" "50")                          # aam: ecx = tens, [esp] = ones
    a.b("89c8"); a.j32("e8", "digit")
    a.b("58" "83c610"); a.j32("e8", "digit")
    a.label("drop4"); a.b("83c408")
    a.b("58")
    a.label("drop1"); a.b("58")
    a.label("done")
    a.b("619d" + HOOK_RETAIL.hex()); a.jmp_abs(RESUME_VA)
    # eax = a digit, esi = the material's name
    a.label("digit")
    a.b("8d44401e" "0345ec" "8b0485" + word(DIGITS_VA))         # eax = [(10 + digit) * 3 + side]
    a.b("b9" + word(SHOW_DIGIT)); a.j8("eb", "bind")
    # eax = texture, esi = the material's name: shown with it; carry set when the texture or the material is missing
    a.label("show")
    a.b("b9" + word(SHOW_TEXTURE))
    a.label("bind")
    a.b("85c0"); a.j8("74", "absent")
    a.b("50" "51" "8b571c")                                     # texture, call; edx = the instance's material count
    a.label("next")
    a.b("4a"); a.j8("78", "none")
    a.b("89d1" "c1e107" "034f20" "8b09" "85c9"); a.j8("74", "next")       # ecx = the name of material edx
    a.b("56")
    a.label("letter")
    a.b("668b01" "663b06"); a.j8("75", "differs")
    a.b("83c102" "83c602" "6685c0"); a.j8("75", "letter")
    a.b("5e" "89d0" "5a" "89f9" "ffd2" "f8c3")                  # eax = material, ecx = instance; the call takes the texture
    a.label("differs")
    a.b("5e"); a.j8("eb", "next")
    a.label("none"); a.b("58" "58")
    a.label("absent"); a.b("f9c3")
    code = a.assemble()
    require(len(code) <= CODE_SIZE - TABLES, f"the guardian cap code is {len(code)} bytes")
    return bytes(code).ljust(CODE_SIZE - TABLES, b"\xcc") + bytes(blob).ljust(TABLES, b"\xcc")


def sites(code_va: int) -> list[tuple[str, int, bytes, bytes]]:
    return [("guardian cap after the helmet binder", HOOK_VA, HOOK_RETAIL,
             b"\xe9" + struct.pack("<i", code_va - HOOK_VA - 5))]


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
    require(len(rows) == 1 and (rows[0]["kind"], rows[0]["size"]) == ("code", CODE_SIZE), "foreign guardian cap allocation")
    return rows[0]


def _state(payload: bytes) -> tuple[str, dict | None, bool | None]:
    from . import nfl2k5_rdata_sites as rdata
    from .nfl2k5_cave_oracle import XbeImage
    require(_space().status(payload) != "foreign", "foreign executable layout")
    found = allocation(payload)
    if found is None or (code := XbeImage(payload).read(found["va"], CODE_SIZE)) == b"\xcc" * CODE_SIZE:
        require(rdata.status(payload, sites(0x14DA000)) == "retail", "the helmet binder's return is already changed")
        return "retail", found, None
    for practice in (True, False):
        if code == code_for(found["va"], practice):
            require(rdata.status(payload, sites(found["va"])) == "applied", "mixed guardian cap hook")
            return "applied", found, practice
    raise GuardianCapError("foreign guardian cap code")


def status(payload: bytes) -> str:
    try:
        return _state(payload)[0]
    except (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError):
        return "foreign"


def install_code(payload: bytes) -> tuple[bytes, dict[str, Any]]:
    """The build's call (``nfl2k5_player_scenes``): caps for the players who wear one, and for everyone in practice."""
    return apply(payload, everyone_practice=True)


code_status = status


def reservations(payload: bytes) -> list[dict]:
    found = allocation(payload)
    rows = [r for r in _space().reservations(payload) if r["owner"] == OWNER]
    return rows + [dict(owner=OWNER, start=hex(va), end=hex(va + len(before)), size=len(before),
                        basis="pinned live " + label + "; not a cave")
                   for label, va, before, _after in sites(found["va"] if found else 0x14DA000)]


def apply(payload: bytes, *, everyone_practice: bool = True) -> tuple[bytes, dict[str, Any]]:
    """Install the code (the last allocator owner) and its hook. Idempotent; another practice choice needs a rebuild."""
    from . import nfl2k5_rdata_sites as rdata
    space = _space()
    state, found, practice = _state(payload)
    if state == "applied":
        require(practice == everyone_practice, "the guardian cap is installed with the other practice choice")
        return payload, {"owner": OWNER, "already_applied": True, "changed_bytes": 0}
    result = payload
    if found is None:
        result, _ = (space.apply(result, REQUESTS, scaleout=True) if space.status(result) == "retail"
                     else space.extend_scaleout(result, REQUESTS))
        found = allocation(result)
    require(found is not None, "no room was reserved for the guardian cap")
    result, installed = space.install_code(result, OWNER, code_for(found["va"], everyone_practice))
    result, hook = rdata.apply(result, sites(found["va"]), OWNER)
    require(status(result) == "applied", "the guardian cap did not read back from the executable")
    return result, {"owner": OWNER, "already_applied": False, "code_va": hex(found["va"]), "code_install": installed,
                    "everyone_practice": everyone_practice, **hook}
