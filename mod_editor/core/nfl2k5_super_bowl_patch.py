"""The Super Bowl logo on the jersey (beta 81): both clubs wear that game's own patch, and only in that game.

The logo is the revealed one, unchanged. A club whose captain's patch or crest stands in its place moves that patch, as
the real clubs do.

* Each body model gets four small shapes on the chest (``PIECES``), hidden until this module's code shows one: the logo
  on the wearer's left or right, and a second place for the captain's C. They bend with the jersey and grow with the
  four body types, like the C itself.
* The logo sits on the wearer's left and the C stays on the right (Patriots, Super Bowl LX). Where the kit has a crest on
  the left (``CRESTS``), the logo takes the right side and the C moves up (Chiefs, Super Bowl LVIII: above the crest).
* When: a franchise game the game itself calls the Super Bowl (0x133A30, the test its stadium choice uses), its number
  from the calendar's first year (LXI in the first season of the 2026 calendar, XXXIX with the original one); and the Anniversary moments that are Super Bowls in which the patch was worn
  (``MOMENTS``). In every other game nothing is shown.
* The pictures are the official logos, or the worn patch where a photo shows it was drawn differently (source and hash
  of each in logos.json, side per club from club and league photos), made ready by
  ``tools/nfl2k5_super_bowl_patch_generate.py``. A Super Bowl without a picture has no patch.
* No white or coloured edge is added: on the real patches the rim round the logo is clear plastic and the jersey shows
  through (Chiefs LVIII, https://kshb.com/sports/football/chiefs/chiefs-reveal-jersey-look-for-super-bowl-lviii-against-san-francisco-49ers;
  Eagles LIX, https://www.philadelphiaeagles.com/photos/first-look-super-bowl-lix-patch-on-eagles-uniform).
"""
from __future__ import annotations

import base64
import hashlib
import json
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import nfl2k5_hair_styles as hair
from . import nfl2k5_player_parts as parts

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_super_bowl_patch"
GEOMETRY_PATH, LOGOS_PATH = DATA_DIR / "geometry.json", DATA_DIR / "logos.json"
LOGOS_PICTURE = LOGOS_PATH.with_suffix(".png")      # the pixels; logos.json says which and from where
GEOMETRY_SCHEMA, LOGOS_SCHEMA = "nfl2k5_super_bowl_patch/geometry/v1", "nfl2k5_super_bowl_patch/logos/v1"

OWNER = "nfl2k5_super_bowl_patch"
BUILD_KEY = "super_bowl_patches"
BUILD_CAPTION = "Super Bowl patches on the jerseys"
HELP_TEXT = (
    "In a Super Bowl both teams wear that game's logo on the chest, as in real life: the real Super Bowl LXI logo in your "
    "first MyNFL season, SOFTDRINK designs for LXII to LXX because the NFL has not shown those logos yet, and the real "
    "patch in the NFL Moments Super Bowls where it was worn. Captains keep their C; where a team "
    "crest is in the way, the logo and the C move the way real teams move them. No other game shows a patch. Needs Hair "
    "styles and 128 MB.")
CODE_SIZE = 768
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
NAMES_SIZE = 112

KEYS = (parts.LO_BODY, parts.HI_BODY)
LOGO_LEFT, LOGO_RIGHT, C_LEFT, C_RIGHT = PIECES = ("SB_logo_l", "SB_logo_r", "SB_c_left", "SB_c_right")
CAPTAIN = "CAPTAIN_patch"
SIZES = (128, 64, 32, 16)
EDGE = 4                                    # clear pixels round the logo: the smaller sizes never bleed
TEXTURE = "sb_%02d"                         # by number: sb_61
#: flags of the number on the chest (blended, retail 0x80000000) at full brightness, as the captain's C has them
MATERIAL_FLAGS = 0xFFFF0000

FIRST_SEASON = 61                           # the 2026 calendar's first season ends with Super Bowl LXI
LAST = 99
NO_NUMERALS = 71                            # from LXXI on: the league's own Super Bowl mark without numerals
YEAR_VA = 0x247AC7                          # the year in "add eax, 2004", the game's own franchise year (0x247AC0)
RIGHT, C_ABOVE = 0x80, 0x40                 # the logo on the right; the C then above the crest (else above the logo)
#: (club, kit style) with a crest on the wearer's left chest, measured on the 160 kits of 2026: what moves where
CRESTS = {
    (3, 8): RIGHT | C_ABOVE,                # Bills, Rivalries
    (5, 4): RIGHT,                          # Bears, GSH
    (10, 5): RIGHT,                         # Packers
    (11, 4): RIGHT | C_ABOVE,               # Colts, the blue C
    (13, 0): RIGHT | C_ABOVE,               # Chiefs, home and road
    (19, 6): RIGHT | C_ABOVE,
    (22, 0): RIGHT,                         # Steelers, home and road
    (22, 5): RIGHT,
    (26, 0): RIGHT, (26, 4): RIGHT,         # Seahawks: SEAHAWKS on the left stripe, the logo on the right one (LX)
}
#: Anniversary moment (its row, 0 to 50) -> the Super Bowl whose patch both teams wore; HOME_RIGHT or AWAY_RIGHT: that
#: team wore it on the right because of another patch.  XXV was the first game with one, then XXXII and every one since
#: (https://www.espn.com/nfl/story/_/id/14700104); XXIII had none.
HOME_RIGHT, AWAY_RIGHT = 0x80, 0x40
MOMENTS = {
    14: 25, 20: 32, 21: 34, 22: 36, 26: 42, 33: 38, 34: 44, 41: 49, 29: 51, 44: 52, 45: 54, 49: 58,
    27: 43 | AWAY_RIGHT,                    # Steelers: their crest is on the left
    28: 46 | HOME_RIGHT,                    # Patriots: the patch for Myra Kraft
    39: 47 | AWAY_RIGHT,                    # Ravens: the patch for Art Modell
    47: 56 | AWAY_RIGHT,                    # Rams
}

HOOK_VA, HOOK_RETAIL, RESUME_VA = 0x8F5EC, bytes.fromhex("8b55085651"), 0x8F5F1
MODE, SITUATION, MOMENT, SEASON = 0xE5FF80, 0xE6014C, 0xBF1858, 0xE576B8
IS_SUPER_BOWL, KIT_NAME = 0x133A30, 0xB30710
SHOW_TEXTURE, FIND_RESOURCE, TXTR = 0x8E3F0, 0x449E0, 0x52545854
ROMAN = (("XC", 90), ("L", 50), ("XL", 40), ("X", 10), ("IX", 9), ("V", 5), ("IV", 4), ("I", 1))


class SuperBowlPatchError(ValueError):
    """Unsupported, foreign or incomplete installation."""


def require(condition: Any, message: str) -> None:
    if not condition:
        raise SuperBowlPatchError(message)


def numerals(value: int) -> str:
    out = ""
    for text, worth in ROMAN:
        while value >= worth:
            out, value = out + text, value - worth
    return out


def number(text: str) -> int:
    found = [n for n in range(1, LAST + 1) if numerals(n) == text]
    require(found, f"{text} is not the number of a Super Bowl")
    return found[0]


# ------------------------------------------------------------------------------------------------ data

@lru_cache(maxsize=4)
def _json(path: str, _mtime: int, schema: str) -> dict[str, Any]:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    require(doc.get("schema") == schema, f"{Path(path).name} of the Super Bowl patches has another schema")
    return doc


def _load(path: Path, schema: str) -> dict[str, Any]:
    return _json(str(path), path.stat().st_mtime_ns, schema)


@lru_cache(maxsize=2)
def _logos(path: str, _mtime: int, _picture_mtime: int) -> dict[int, tuple[bytes, list[bytes]]]:
    from PIL import Image

    doc = _load(Path(path), LOGOS_SCHEMA)
    names = list(doc["logos"])
    require(tuple(doc["sizes"]) == SIZES, "the logos of the Super Bowl patches have other sizes")
    with Image.open(LOGOS_PICTURE) as image:
        require(image.mode == "RGBA" and image.size == (SIZES[0] * len(names), sum(SIZES)), "the Super Bowl logo sheet is damaged")
        sheet = image.copy()
    require(hashlib.sha256(sheet.tobytes()).hexdigest() == doc["picture_sha256"], "the Super Bowl logo sheet changed")
    out = {}
    for column, name in enumerate(names):
        raw, top = [], 0
        for side in SIZES:
            raw.append(sheet.crop((column * SIZES[0], top, column * SIZES[0] + side, top + side)).tobytes())
            top += side
        dots = [[level[at:at + 4] for at in range(0, len(level), 4)] for level in raw]
        colours = sorted({dot for level in dots for dot in level})
        require(len(colours) <= 256 and colours[0] == bytes(4), f"the logo {name} has too many colours or no clear edge")
        index = {dot: n for n, dot in enumerate(colours)}
        out[number(name)] = (b"".join(colours).ljust(1024, b"\0"), [bytes(index[dot] for dot in level) for level in dots])
    return out


def logos() -> dict[int, tuple[bytes, list[bytes]]]:
    """{number: (256 RGBA colours, the pixels of every size)}, from logos.png: a column per logo, its sizes one under
    the other."""
    return _logos(str(LOGOS_PATH), LOGOS_PATH.stat().st_mtime_ns, LOGOS_PICTURE.stat().st_mtime_ns)


def available() -> bool:
    """Its files are there, the logo of the first franchise Super Bowl included."""
    return all(p.is_file() for p in (GEOMETRY_PATH, LOGOS_PATH, LOGOS_PICTURE)) and FIRST_SEASON in logos()


def pieces() -> dict[str, list[parts.Piece]]:
    out = {}
    for key, shapes in _load(GEOMETRY_PATH, GEOMETRY_SCHEMA)["scenes"].items():
        require(key in KEYS and tuple(shapes) == PIECES, "the shapes of the Super Bowl patches are not complete")
        out[key] = [parts.Piece("super_bowl", name, "NUMBER_L", base64.b64decode(s["records_b64"]),
                                tuple(map(tuple, s["strips"])), like_submesh="UNIF_jersey",
                                words={parts.FLAGS_FIELD: MATERIAL_FLAGS},
                                shape={n: base64.b64decode(b) for n, b in s["shape"].items()})
                    for name, s in shapes.items()]
    return out


def _texture(name: str, colours: bytes, pixels: list[bytes]) -> bytes:
    tx = hair._tool("nfl_txtr")
    video = b"".join(tx.swizzle_2d(p, s, s, 1) for p, s in zip(pixels, SIZES))
    video = video.ljust((len(video) + 127) & ~127, b"\0")
    palette_at = len(video)
    video += b"".join(bytes((b, g, r, a)) for r, g, b, a in zip(*[iter(colours)] * 4))
    system = bytearray(128)
    system[0x0C:0x10] = b"TXTR"
    text = (name + "\0").encode("utf-16le")
    system[32:32 + len(text)] = text
    descriptor = (32 + len(text) + 3) & ~3
    struct.pack_into("<i", system, 0x10, 32 - 0x10 + 1)
    struct.pack_into("<i", system, 0x14, descriptor - 0x14 + 1)
    log = SIZES[0].bit_length() - 1
    struct.pack_into("<5I", system, descriptor, 0, 0, palette_at, 0x0B29 | len(SIZES) << 16 | log << 20 | log << 24, 0)
    body = bytes(system) + video
    span = struct.pack("<4s7I", b"TXTR", len(body), 128, len(body) - 128, 0, 0, 0, 0) + body
    chunk = tx.parse_chunks(span)[0]
    info = tx.parse_texture(tx.decode_chunk(span, chunk)[0], chunk)
    require((info.name, info.format_name, info.width, info.height, info.mip_levels)
            == (name, "P8", SIZES[0], SIZES[0], len(SIZES)), f"the logo {name} does not read back")
    return span


def wanted() -> list[int]:
    """The Super Bowls a game can reach: the franchise's from LXI on, and those of the Anniversary."""
    return [n for n in sorted(logos()) if n >= FIRST_SEASON or n in {v & 0x3F for v in MOMENTS.values()}]


def resources(_payload: bytes = b"") -> list[bytes]:
    have = logos()
    return [_texture(TEXTURE % n, *have[n]) for n in wanted()]


def resource_memory() -> int:
    return sum(map(len, resources()))


# ------------------------------------------------------------------------------------------------ executable

def code_for(code_va: int) -> bytes:
    """After the captain's C: ebx = roster record, edi = the instance being built, [ebp-0x14] = the side (0 home,
    1 away). A model without the shapes (the head) is left alone."""
    from .nfl2k5_draft_ai import _Asm
    word = lambda v: struct.pack("<I", v & 0xFFFFFFFF).hex()          # noqa: E731
    names, blob = {}, bytearray()
    for name in (*PIECES, CAPTAIN):
        names[name] = code_va + CODE_SIZE - NAMES_SIZE + len(blob)
        blob += (name + "\0").encode("utf-16le")
    require(len(blob) <= NAMES_SIZE, "the names of the Super Bowl shapes are too long")
    moments = bytes(MOMENTS.get(row, 0) for row in range(51))
    crests = b"".join(bytes((club, style, flags)) for (club, style), flags in sorted(CRESTS.items())) + b"\xff"
    tables = moments + crests
    tables_at = CODE_SIZE - NAMES_SIZE - len(tables)
    a = _Asm(code_va)
    a.b("9c60fc" "31db")                                        # pushfd; pushad; cld; bl = what moves on this kit
    a.b("a1" + word(MODE) + "83f808"); a.j8("74", "moment")
    a.b("83e805" "83f802"); a.j32("0f87", "done")               # league games only (5, 6, 7)
    a.call(IS_SUPER_BOWL)
    a.b("85c0"); a.j32("0f84", "done")
    a.b("a1" + word(SEASON) + "83f83f"); a.j32("0f87", "done")
    # the year as the executable has it (2004, or 2026 with the new calendar) + the season; Super Bowl I: season 1966
    a.b("0305" + word(YEAR_VA) + "2d" + word(1965) + f"83f8{NO_NUMERALS:02x}"); a.j8("76", "game")
    a.b("b8" + word(NO_NUMERALS)); a.j8("eb", "game")
    a.label("moment")
    a.b("833d" + word(SITUATION) + "00"); a.j32("0f85", "done")  # Situation is mode 8 too
    a.b("a1" + word(MOMENT) + "83f833"); a.j32("0f83", "done")
    a.b("0fb680" + word(code_va + tables_at))                   # movzx eax, byte [eax + moments]
    a.b("8b4dec" "83e101" "88c3" "d2e3" "80e380" "243f"); a.j32("0f84", "done")     # bl = this side's bit; al = number
    a.label("game")                                             # eax = the Super Bowl's number: its picture, L"sb_61"
    a.b("d40a" "0fb6c8" "83c130" "51")                          # aam; push the last digit and the end of the name
    a.b("0fb6cc" "83c130" "c1e110" "83c95f" "51")               # '_' and the first digit
    a.b("6873006200")                                           # 'sb'
    a.b("89e0" "50" "31c9" "ba" + word(TXTR)); a.call(FIND_RESOURCE)
    a.b("83c40c" "85c0"); a.j32("0f84", "done")                 # no picture: no patch
    a.b("89c6")                                                 # esi = the picture
    # the kit this side wears, L"13h0.iff": club and style -> bl, what moves
    a.b("8b4dec" "83e101" "c1e105" "81c1" + word(KIT_NAME))
    a.b("0fb701" "83e830" "6bc00a" "0fb65102" "8d4410d0")       # al = club
    a.b("88c2")
    a.b("0fb74106" "83e830" "0fb74908" "83e930" "83f909")       # eax = style, one or two digits
    a.j8("77", "one_digit"); a.b("6bc00a" "01c8"); a.label("one_digit")
    a.b("88d1" "88c5")                                          # cl = club, ch = style
    a.b("ba" + word(code_va + tables_at + len(moments)))
    a.label("crest")
    a.b("803aff"); a.j8("74", "side")
    a.b("66390a"); a.j8("74", "crested")
    a.b("83c203"); a.j8("eb", "crest")
    a.label("crested"); a.b("0a5a02")
    a.label("side")
    a.b("bd" + word(names[LOGO_LEFT]) + "84db"); a.j8("79", "logo")
    a.b("bd" + word(names[LOGO_RIGHT]))
    a.label("logo")
    _find(a, "done", "logo_at")
    a.b("56" "89f9"); a.call(SHOW_TEXTURE)
    a.b("84db"); a.j32("0f89", "done")
    # the captain's C makes room: his shape is hidden again and the same picture goes on the upper one
    a.b("bd" + word(names[CAPTAIN]))
    _find(a, "done", "captain_at")
    a.b("c1e007" "034720" "f6400801"); a.j32("0f85", "done")    # no captain
    a.b("8b7030" "83480801")
    a.b("bd" + word(names[C_RIGHT]) + f"f6c3{C_ABOVE:02x}"); a.j8("74", "c_place")
    a.b("bd" + word(names[C_LEFT]))
    a.label("c_place")
    _find(a, "done", "c_at")
    a.b("56" "89f9"); a.call(SHOW_TEXTURE)
    a.label("done")
    a.b("619d" + HOOK_RETAIL.hex()); a.jmp_abs(RESUME_VA)
    code = a.assemble()
    require(len(code) <= tables_at, f"the Super Bowl patch code is {len(code)} bytes")
    return bytes(code).ljust(tables_at, b"\xcc") + tables + bytes(blob).ljust(NAMES_SIZE, b"\xcc")


def _find(a, missing: str, tag: str) -> None:
    """eax = the number of the material whose name is at ebp, in the instance at edi (as ``parts.emit_find_material``,
    with the name in a register)."""
    a.b("8b571c")
    a.label(f"{tag}_next")
    a.b("4a"); a.j32("0f88", missing)
    a.b("89d0" "c1e007" "034720" "8b00" "85c0"); a.j8("74", f"{tag}_next")
    a.b("55")
    a.label(f"{tag}_char")
    a.b("668b08" "663b4d00"); a.j8("75", f"{tag}_differs")
    a.b("83c002" "83c502" "6685c9"); a.j8("75", f"{tag}_char")
    a.b("5d" "89d0"); a.j8("eb", f"{tag}_found")
    a.label(f"{tag}_differs")
    a.b("5d"); a.j8("eb", f"{tag}_next")
    a.label(f"{tag}_found")


def sites(code_va: int) -> list[tuple[str, int, bytes, bytes]]:
    return [("Super Bowl patch after the captain's C", HOOK_VA, HOOK_RETAIL,
             b"\xe9" + struct.pack("<i", code_va - HOOK_VA - 5))]


def _space():
    from . import nfl2k5_xbe_space as space
    return space


def allocation(xbe: bytes) -> dict | None:
    space = _space()
    if space.status(xbe) != "applied":
        return None
    rows = [r for r in space.layout(xbe)["allocations"] if r["owner"] == OWNER]
    if not rows:
        return None
    require(len(rows) == 1 and (rows[0]["kind"], rows[0]["size"]) == ("code", CODE_SIZE), "foreign Super Bowl patch allocation")
    return rows[0]


def _state(xbe: bytes) -> tuple[str, dict | None]:
    from . import nfl2k5_rdata_sites as rdata
    from .nfl2k5_cave_oracle import XbeImage
    require(_space().status(xbe) != "foreign", "foreign executable layout")
    found = allocation(xbe)
    if found is None or (code := XbeImage(xbe).read(found["va"], CODE_SIZE)) == b"\xcc" * CODE_SIZE:
        require(rdata.status(xbe, sites(0x14DA000)) == "retail", "the place after the captain's C is already changed")
        return "retail", found
    require(code == code_for(found["va"]), "foreign Super Bowl patch code")
    require(rdata.status(xbe, sites(found["va"])) == "applied", "mixed Super Bowl patch hook")
    return "applied", found


def code_status(xbe: bytes) -> str:
    try:
        return _state(xbe)[0]
    except (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError):
        return "foreign"


status = code_status


def reservations(xbe: bytes) -> list[dict]:
    found = allocation(xbe)
    rows = [r for r in _space().reservations(xbe) if r["owner"] == OWNER]
    return rows + [dict(owner=OWNER, start=hex(va), end=hex(va + len(before)), size=len(before),
                        basis="pinned live " + label + "; not a cave")
                   for label, va, before, _after in sites(found["va"] if found else 0x14DA000)]


def install_code(xbe: bytes) -> tuple[bytes, dict[str, Any]]:
    """Install the code and its hook. Repeating it changes nothing."""
    from . import nfl2k5_rdata_sites as rdata
    space = _space()
    state, found = _state(xbe)
    if state == "applied":
        return xbe, {"owner": OWNER, "already_applied": True, "changed_bytes": 0}
    result = xbe
    if found is None:
        result, _ = (space.apply(result, REQUESTS, scaleout=True) if space.status(result) == "retail"
                     else space.extend_scaleout(result, REQUESTS))
        found = allocation(result)
    require(found is not None, "no room was reserved for the Super Bowl patch code")
    result, installed = space.install_code(result, OWNER, code_for(found["va"]))
    result, hook = rdata.apply(result, sites(found["va"]), OWNER)
    require(code_status(result) == "applied", "the Super Bowl patch code did not read back from the executable")
    return result, {"owner": OWNER, "already_applied": False, "code_va": hex(found["va"]), "code_install": installed, **hook}


apply = install_code


def image_status(path: Path | str) -> str:
    """retail / applied / foreign for a disc image: the models and the code together."""
    from . import mod_build
    from .nfl2k5_player_scenes import read_outer3
    payload = read_outer3(path)
    have = {set(PIECES) <= set(parts.added_materials(key, parts.scene(payload, key))) for key in KEYS}
    code = code_status(mod_build._xbe_bytes(Path(path)))
    if have == {True} and code == "applied":
        return "applied"
    return "retail" if have == {False} and code == "retail" else "foreign"
