"""Per-player NFL Captain patches (b81 W2): chest decal geometry + outer-3 TXTRs + 0x8F5E6 XBE hook.

How it works:
* Retail NFL 2K5 shares a single ``jersey00`` texture across all 11 players on a team and has no per-player chest
  patch slot. Painting a ``C`` onto ``jersey00`` would put a captain patch on every player.
* Following the proven outer-3 scene-growth architecture of ``nfl2k5_hair_styles`` and ``nfl2k5_helmet_side_numbers``:
  1. Both torso player scenes — ``o3c114`` (``hi_body``, close-ups / pregame / replays / sidelines / Team Select)
     and ``o3c113`` (``lo_body``, broadcast gameplay view) — are grown by ONE hidden-by-default material
     ``CAPTAIN_patch`` and ONE 5x5 curved chest submesh (25 vertices, 4 triangle strips) placed on the player's
     upper-right chest (above ``NUMBER_L``, below the collar/shoulder seam), skinned to the exact chest bone
     selectors of ``UNIF_jersey``. Every self-relative pointer relocated by retail's scene loader ``0x45BC0`` is
     shifted with its target, and ``strip_scene`` restores the pre-growth scene byte-for-byte.
  2. Ten 64x64 P8 ``TXTR`` resources with four mip levels (``captain_c_1`` .. ``captain_c_5`` for the home side,
     ``captain_a_1`` .. ``captain_a_5`` for the away side: 1-4 stars, and the 5+ season patch) are appended to outer 3
     (``global.iff``) using the retail ``dread`` chunk layout (~66 KB total, 128 MB standard edition only).  Their
     pixels are not colours but mixes of cloth, letter and stars (``patch_layers.json``, straightened from a photo of a
     real 2026 patch); the palette is filled in while a player is dressed, from the club and the kit his side wears
     (``colours_2026.json``, read off 2026 photos).
  3. Fixed page ``0x1545000`` (``s47art_captain_patch`` in ``nfl2k5_xbe_space.POST_SPAN_PAGES``) hooks the player
     builder at ``0x8F5E6`` (6 bytes, immediately after ``nfl2k5_hair_styles``'s ``0x8F5B9..0x8F5E5`` block, zero
     overlap). On ``lo_body`` (row 0) and ``hi_body`` (row 1) instances that have a material named ``L"CAPT..."``
     (hair, equipment and helmet pieces may follow it), it checks:
     - First, an explicit per-player roster override in ROST ``[ebx + 0x0D]`` bits 4..7 (``1..5`` = force 1..5 year
       captain patch, ``15`` = force off, ``0`` = use the built-in 2026 captains table);
     - Otherwise, computes a case-insensitive 32-bit FNV-1a hash of the live UTF-16LE ``first_name + "|" +
       last_name`` pointers (``[ebx + 0x10]`` / ``[ebx + 0x14]``), folds the record's birth-date bits (``[ebx + 0x18]``
       masked with ``BIRTH_MASK``) into it as one more FNV step, and binary-searches the read-only sorted captain
       table in ``0x1545000`` (the 2026 captains of the 26 clubs that name season captains, plus former captains whose years are kept).  The birth date is what tells two
       players of the same name apart (review of 12/3: a Browns linebacker named Justin Jefferson must not get the
       Vikings star's patch, and a free agent named Lamar Jackson must not get the Ravens star's gold C).
     - On a match, it looks up the side's texture for that tier via ``0x449E0``, writes its 63 palette colours for the
       kit named at ``0xB30710 + side * 0x20`` (L"19h7.iff": club, home or road kit, style) and unhides/binds ``CAPTAIN_patch`` via retail's
       ``0x8E3F0``. Non-captains stay hidden because ``0x8F8EC -> 0x2E120`` resets every instance from the hidden
       template before each player build.
* The XBE page ``0x1545000`` is strictly read-only at runtime (zero writes to its own 4 KiB code page; it writes only
  the stack and the palettes of its own ten textures) and uses only unsigned pointer/index comparisons (safe on Xbox ``0xD00xxxxx`` console stacks).
"""
from __future__ import annotations

import base64
import hashlib
import json
import struct
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from . import nfl2k5_hair_styles as hair
from . import nfl2k5_models as models
from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage
from .nfl2k5_draft_ai import _Asm

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_captain_patch"
GEOMETRY_PATH = DATA_DIR / "geometry.json"
POINTERS_PATH = DATA_DIR / "pointer_fields.json"
CAPTAINS_PATH = DATA_DIR / "captains_2026.json"
ART_DIR = DATA_DIR / "art"
LAYERS_PATH = DATA_DIR / "patch_layers.json"             # its pixels are the picture beside it, patch_layers.png
COLOURS_PATH = DATA_DIR / "colours_2026.json"

SCHEMA = "nfl2k5_captain_patch/v1"
GEOMETRY_SCHEMA = "nfl2k5_captain_patch/geometry/v1"
POINTERS_SCHEMA = "nfl2k5_captain_patch/pointer_fields/v1"
CAPTAINS_SCHEMA = "nfl2k5_captain_patch/captains/v3"
LAYERS_SCHEMA = "nfl2k5_captain_patch/layers/v2"
COLOURS_SCHEMA = "nfl2k5_captain_patch/colours/v1"

OWNER = "s47art_captain_patch"
BUILD_CAPTION = "Per-player NFL captain patches"
HELP_TEXT = (
    "Adds authentic 1-4 star and 5+ year gold NFL Captain 'C' patches to the upper-right chest of real 2026 NFL "
    "team captains (and any player with the roster captain nibble set in +0x0D bits 4..7) in both close-up and "
    "gameplay views. Non-captains never show a patch. 128 MB edition only."
)

OUTER = 3
HI_BODY, LO_BODY = "o3c114", "o3c113"
KEYS = (HI_BODY, LO_BODY)
MATERIAL_NAME = "CAPTAIN_patch"
TEXTURE_TIERS = (1, 2, 3, 4, 5)
SIDE_LETTERS = ("c", "a")                      # home side, away side: each has its own palettes
TEXTURE_NAMES = tuple(f"captain_{s}_{t}" for s in SIDE_LETTERS for t in TEXTURE_TIERS)
MIP_SIZES = (64, 32, 16, 8)
LAYERS_SHEET = (4 * MIP_SIZES[0], sum(MIP_SIZES))    # patch_layers.png
PIXEL_BYTES = sum(m * m for m in MIP_SIZES)    # 5440; the palette follows (a multiple of 64)
DEFAULT_SCHEME = "black"
DREAD_CHUNK = hair.DREAD_CHUNK
INSERT_ALIGN = hair.INSERT_ALIGN

RETAIL_HI_BODY = dict(materials=175, submeshes=86, vertices=7396, streams=3)

# Fixed RWX page claimed in PAGES_AND_SEEDS.md (read-only at runtime: zero writes into 0x1545000!)
PAGE_VA = 0x1545000
CODE_SIZE = 0x1000
REQUESTS = ((OWNER, "code", CODE_SIZE, CODE_SIZE),)

# Hook at 0x8F5E6 (immediately after nfl2k5_hair_styles's 0x8F5B9..0x8F5E5 block):
#   0x8F5E6: 8b 4d 10   mov ecx, [ebp+0x10]
#   0x8F5E9: 8b 43 1c   mov eax, [ebx+0x1c]
HOOK_VA = 0x8F5E6
HOOK_RETAIL = bytes.fromhex("8b4d108b431c")
RESUME_VA = HOOK_VA + len(HOOK_RETAIL)  # 0x8F5EC

SET_TEXTURE_VA = 0x8E3F0  # (eax = mat_idx, ecx = inst, [esp+4] = TXTR*) ret 4
FIND_RESOURCE_VA = 0x449E0  # (ecx = 0, edx = 'TXTR', [esp+4] = utf16_name) ret 4
TXTR_TAG = 0x52545854

# Page layout (all strictly read-only after build)
KIT_NAME_VA = 0xB30710      # UTF-16 kit file of the home side, L"19h7.iff"; the away side's at +0x20
KIT_NAME_STRIDE = 0x20
CODE_LIMIT = 0x3A0          # code, then the tables in the order of ``tables``
NAME_STRIDE = 24            # L"captain_c_1" and its terminator

# Which roster record is the captain: the key hash folds the player's birth date (month, day, year bits of the record
# at +0x19..+0x1B) into the name hash.  A record carries no team field, and years_pro / position / jersey change during
# a franchise; the birth date never does.  Two namesakes (a Browns linebacker and the Vikings star both named Justin
# Jefferson) therefore never share a key.
BIRTH_OFFSET = 0x18         # dword at record +0x18; only the birth bits of it are used
BIRTH_MASK = 0x0FFFF000     # +0x19 high nibble (month), +0x1A (day + year bits 0-2), +0x1B low nibble (year bits 3-6)
FNV_PRIME = 0x01000193
MAX_CAPTAINS = 460          # names in the table; ``code_for`` checks the page itself

GUARDS = (
    (0x8F5E6, 0x38, "a02c1dd083081b6174f0e21f1ac55ed2ae70f7c5074179a9ef39e6aa8ccaae19"),
    (0x8E3F0, 0x36, "3f783edfd78f38bcba46417b6864a7bc701b48c634fd83bda859152ce9ffe686"),
)


class CaptainPatchError(ValueError):
    pass


def require(ok: object, message: str) -> None:
    if not ok:
        raise CaptainPatchError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def birth_bits(record: bytes) -> int:
    """The birth-date bits the cave folds into a captain's key, from the 0x54 raw ROST record."""
    require(len(record) >= BIRTH_OFFSET + 4, "roster record too short for the birth bits")
    return struct.unpack_from("<I", record, BIRTH_OFFSET)[0] & BIRTH_MASK


def name_hash(first: str, last: str, birth: int | None = None) -> int:
    """Case-insensitive 32-bit FNV-1a over ASCII-low-byte UTF-16LE ``first + '|' + last`` (max 32 chars each).

    With ``birth`` (``birth_bits`` of the record) the result is the captain KEY the cave looks up: one more FNV-1a step
    over the whole masked birth dword.  Without it, the plain name hash (used only for display and tests)."""
    h = 0x811C9DC5
    for part, sep in ((first, True), (last, False)):
        for ch in part[:32]:
            b = ord(ch) & 0xFF
            if 0x41 <= b <= 0x5A:
                b |= 0x20
            h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
        if sep:
            h = ((h ^ 0x7C) * 0x01000193) & 0xFFFFFFFF
    if birth is not None:
        h = ((h ^ (birth & BIRTH_MASK)) * FNV_PRIME) & 0xFFFFFFFF
    return h


# ------------------------------------------------------------------------------------------------ data loaders

def _load_json(path: Path, schema: str) -> dict[str, Any]:
    require(path.is_file(), f"captain patch data missing: {path.name}")
    st = path.stat()
    return _cached_json(str(path), st.st_size, st.st_mtime_ns, schema)


@lru_cache(maxsize=8)
def _cached_json(path: str, size: int, mtime_ns: int, schema: str) -> dict[str, Any]:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    require(doc.get("schema") == schema, f"{Path(path).name} has unexpected schema")
    return doc


def load_geometry(path: Path | None = None) -> dict[str, Any]:
    return _load_json(GEOMETRY_PATH if path is None else Path(path), GEOMETRY_SCHEMA)


def load_pointer_fields(path: Path | None = None) -> dict[str, list[int]]:
    doc = _load_json(POINTERS_PATH if path is None else Path(path), POINTERS_SCHEMA)
    return {k: [int(v) for v in vs] for k, vs in doc["scenes"].items()}


# What the four captain bits (player record +0x0D, bits 4 to 7) and the table's code column mean.  "Seasons" are seasons as a
# captain, the way the NFL counts the stars: added up over a career, not required to be in a row, at any club.
#   0        nothing stored: the built-in table decides
#   1 to 5   captain now, with that many seasons counting this one (5 = five or more: the gold C)
#   6 to 9   not a captain now, with 1 to 4 (4 = four or more) earlier seasons
#   10 to 14 was a captain earlier THIS season with 1 to 5 seasons counting this one; no patch any more
#   15       not a captain and never was one
CODE_NEVER = 15
MAX_SEASONS = 5


def captain_code(seasons: int) -> int:
    require(1 <= seasons <= MAX_SEASONS, f"invalid captain seasons {seasons}")
    return seasons


def former_code(seasons: int) -> int:
    require(1 <= seasons <= MAX_SEASONS, f"invalid captain seasons {seasons}")
    return 5 + min(seasons, 4)


def left_club_code(seasons: int) -> int:
    require(1 <= seasons <= MAX_SEASONS, f"invalid captain seasons {seasons}")
    return 9 + seasons


def load_captains(path: Path | None = None) -> list[tuple[int, int]]:
    """Sorted list of ``(key_hash, code)`` pairs for the XBE lookup table (key = name + birth date).

    Codes 1 to 5 wear the patch; 6 to 14 (a former captain, or one who left his club this season) wear none."""
    doc = _load_json(CAPTAINS_PATH if path is None else Path(path), CAPTAINS_SCHEMA)
    rows = []
    for item in doc["captains"]:
        birth = int(str(item["birth"]), 0)
        require(birth & ~BIRTH_MASK == 0 and birth != 0, f"invalid birth bits for captain {item}")
        h = name_hash(item["first"], item["last"], birth)
        code, seasons = int(item["code"]), int(item["seasons"])
        make = {"captain": captain_code, "left_club_this_season": left_club_code, "former": former_code}.get(item["status"])
        require(make is not None and code == make(seasons), f"invalid captain code {code} for {item}")
        rows.append((h, code))
    rows.sort(key=lambda r: r[0])
    require(len(rows) <= MAX_CAPTAINS, f"too many captains ({len(rows)} > {MAX_CAPTAINS})")
    require(len({h for h, _t in rows}) == len(rows), "duplicate captain name hash")
    return rows


def load_layers(path: Path | None = None) -> dict[str, Any]:
    """The patch as mixes: ``weights`` = (cloth, letter, stars) in 1/128 for palette entries 1.., and per star count the
    entry numbers of every pixel of every mip level."""
    from PIL import Image

    path = LAYERS_PATH if path is None else Path(path)
    doc = _load_json(path, LAYERS_SCHEMA)
    weights = [tuple(int(v) for v in w) for w in doc["weights"]]
    require(0 < len(weights) <= 255 and all(len(w) == 3 and all(0 <= v <= 255 for v in w) for w in weights),
            "bad patch layer weights")
    require(tuple(doc["mips"]) == MIP_SIZES and list(doc["star_counts"]) == [1, 2, 3, 4], "bad patch layer sizes")
    # one grey picture, a pixel's grey = its palette entry: a column per star count, the mip levels one under the other
    with Image.open(path.with_suffix(".png")) as image:
        require(image.mode == "L" and image.size == LAYERS_SHEET, "bad patch layer picture")
        sheet = image.copy()
    pixels = {}
    for column, stars in enumerate(doc["star_counts"]):
        raw, top = b"", 0
        for size in MIP_SIZES:
            raw += sheet.crop((column * MIP_SIZES[0], top, column * MIP_SIZES[0] + size, top + size)).tobytes()
            top += size
        require(len(raw) == PIXEL_BYTES and max(raw) <= len(weights), "bad patch layer pixels")
        pixels[stars] = raw
    require(hashlib.sha256(b"".join(pixels.values())).hexdigest() == doc["picture_sha256"], "patch layer picture changed")
    return {"weights": weights, "pixels": pixels}


def load_colours(path: Path | None = None) -> dict[str, Any]:
    """Colours, schemes (cloth, letter, stars, letter and stars from the fifth season) and the club and kit rules."""
    doc = _load_json(COLOURS_PATH if path is None else Path(path), COLOURS_SCHEMA)
    names, schemes = list(doc["colours"]), list(doc["schemes"])
    require(all(len(c) == 3 and all(0 <= v <= 255 for v in c) for c in doc["colours"].values()), "bad patch colour")
    require(all(len(v) == 5 and all(c in doc["colours"] for c in v) for v in doc["schemes"].values()), "bad patch scheme")
    require(DEFAULT_SCHEME in schemes and len(names) < 255 and len(schemes) < 255, "bad patch schemes")
    rules = [(*kit_rule(team, kit), schemes.index(name)) for team, kit, name, _seen in doc["rules"]]
    require(rules and rules[-1][:2] == (0xFF, 0xFF) and all(r[0] != 0xFF for r in rules[:-1]),
            "the last patch colour rule must be the only one for every club")
    return {"names": names, "colours": [tuple(c) for c in doc["colours"].values()], "schemes": schemes,
            "rows": [tuple(names.index(c) for c in v) for v in doc["schemes"].values()], "rules": rules}


def kit_rule(team: str, kit: str) -> tuple[int, int]:
    """Rule bytes: club code (0xFF = every club) and kit (style, +0x10 for the road kit; 0x80 / 0x90 = every home /
    road style; 0xFF = every kit)."""
    club = 0xFF if team == "*" else int(team)
    if kit == "*":
        return club, 0xFF
    require(kit[:1] in "ha" and (not kit[1:] or 0 <= int(kit[1:]) <= 14) and club != 0xFF, f"bad kit rule {team} {kit}")
    side = 0x10 if kit[0] == "a" else 0
    return club, (side | int(kit[1:])) if kit[1:] else 0x80 | side


def scheme_for_kit(name: str) -> str:
    """The scheme the cave picks for a kit file such as ``19h7.iff`` (the same first-match search)."""
    doc = load_colours()
    found = doc["rules"][-1][2]
    stem = name.lower().split(".")[0]
    if len(stem) in (4, 5) and stem[:2].isdigit() and stem[2] in "ha" and stem[3:].isdigit() and int(stem[3:]) <= 15:
        side = 0x10 if stem[2] == "a" else 0
        keys = {0xFF, 0x80 | side, side | int(stem[3:])}
        found = next(r[2] for r in doc["rules"] if r[0] == 0xFF or (r[0] == int(stem[:2]) and r[1] in keys))
    return doc["schemes"][found]


def palette_for(scheme: str, tier: int) -> bytes:
    """The palette (BGRA, 256 entries) the cave writes for a scheme and tier; entry 0 is clear."""
    require(tier in TEXTURE_TIERS, f"invalid captain patch tier {tier}")
    doc = load_colours()
    row = doc["rows"][doc["schemes"].index(scheme)]
    cloth, letter, stars = (doc["colours"][i] for i in (row[0], *(row[3:5] if tier == 5 else row[1:3])))
    out = bytearray(1024)
    for i, (a, b, c) in enumerate(load_layers()["weights"], 1):
        rgb = [min(255, (a * cloth[k] + b * letter[k] + c * stars[k]) >> 7) for k in range(3)]
        out[4 * i:4 * i + 4] = bytes((rgb[2], rgb[1], rgb[0], 255))
    return bytes(out)


def patch_rgba(scheme: str, tier: int, mip: int = 0) -> bytes:
    """One mip level as RGBA, exactly as the game shows it."""
    palette = palette_for(scheme, tier)
    start = sum(m * m for m in MIP_SIZES[:mip])
    pixels = load_layers()["pixels"][min(tier, 4)][start:start + MIP_SIZES[mip] ** 2]
    return b"".join(bytes((palette[4 * i + 2], palette[4 * i + 1], palette[4 * i], palette[4 * i + 3])) for i in pixels)


def art_rgba(tier: int) -> bytes:
    from PIL import Image
    require(tier in TEXTURE_TIERS, f"invalid captain patch tier {tier}")
    p = ART_DIR / f"captain_c_{tier}.png"
    require(p.is_file(), f"captain patch art missing: {p.name}")
    with Image.open(p) as im:
        require(im.size == (64, 64), f"{p.name} must be 64x64")
        return im.convert("RGBA").tobytes()


def available() -> bool:
    try:
        load_geometry()
        load_pointer_fields()
        load_captains()
        load_layers()
        load_colours()
        return all((ART_DIR / f"captain_c_{t}.png").is_file() for t in TEXTURE_TIERS)
    except (CaptainPatchError, OSError, KeyError, ValueError):
        return False


# ------------------------------------------------------------------------------------------------ scene growth

def _pointer_fields_for(key: str, decoded: bytes) -> list[int]:
    """Exact self-relative pointer fields of ``decoded`` (supports retail o3c114, retail o3c113, and hair-grown o3c113)."""
    if key == HI_BODY:
        return load_pointer_fields()[HI_BODY]
    require(key == LO_BODY, f"unsupported captain patch scene {key}")
    hstate = hair.scene_state(LO_BODY, decoded)
    retail_fields = hair.load_pointer_fields()[LO_BODY]
    if hstate == "retail":
        return list(retail_fields)
    require(hstate in hair.GROWN_STATES, f"o3c113 has unsupported hair state {hstate!r}")
    base = hair.strip_scene(LO_BODY, decoded)
    hplan, hinfo = hair.build_plan(LO_BODY, base, hair.load_geometry(),
                                   hair._numbers_doc(hstate == "grown"), top_map=hair.TOP_OF_MESH)
    shifted = [hplan.shift(f) for f in retail_fields]
    # Add the self-relative pointers created inside hair_styles's added materials (+0) and submeshes (+0x78)
    extra = hinfo["extra"]
    mat_at = hplan.shift(hinfo["material_offset"]) - 0x80 * extra
    sub_at = hplan.shift(hinfo["submesh_offset"]) - 0x80 * extra
    for k in range(extra):
        shifted.append(mat_at + 0x80 * k)
        shifted.append(sub_at + 0x80 * k + 0x78)
    return sorted(shifted)


def _patch_push_words(first_vertex: int, strips: Sequence[Sequence[int]]) -> list[int]:
    from .nfl2k5_modern_helmets import encode_strip
    words: list[int] = []
    for strip in strips:
        words += encode_strip([first_vertex + int(i) for i in strip])
    return words


def _templates(lay: hair.Layout, decoded: bytes) -> tuple[bytes, bytes]:
    """Material template from NUMBER_L (alpha-blended chest decal, set hidden+bright) and submesh template from UNIF_jersey."""
    num_rows = [r for r in lay.submesh_rows if r["name"] == "NUMBER_L"]
    j_rows = [r for r in lay.submesh_rows if r["name"] == "UNIF_jersey"]
    require(len(num_rows) == 1 and len(j_rows) == 1, f"{lay.key}: expected single NUMBER_L and UNIF_jersey submeshes")
    num_mat = num_rows[0]["material"]
    mat = bytearray(decoded[lay.materials + 0x80 * num_mat:lay.materials + 0x80 * (num_mat + 1)])
    # Full brightness in +0xA (like set E / registered numbers) and hidden by default (bit 0 of flags at +0x8)
    struct.pack_into("<H", mat, hair.NUMBER_DISPLAY_WORD, 0xFFFF)
    flags = struct.unpack_from("<I", mat, 8)[0]
    struct.pack_into("<I", mat, 8, flags | 1)
    sub = bytes(decoded[j_rows[0]["record"]:j_rows[0]["record"] + 0x80])
    return bytes(mat), sub


def has_patch_material(key: str, decoded: bytes) -> bool:
    lay = hair.layout(key, decoded)
    return lay.material_count > 0 and lay.names.get(lay.material_count - 1) == MATERIAL_NAME


def scene_state(key: str, decoded: bytes) -> str:
    """'base' (ready to grow), 'applied' (has CAPTAIN_patch), or 'foreign'."""
    try:
        lay = hair.layout(key, decoded)
        if has_patch_material(key, decoded):
            return "applied"
        if key == HI_BODY:
            ok = ((lay.material_count, lay.submesh_count, lay.vertex_count, len(lay.streams))
                  == (RETAIL_HI_BODY["materials"], RETAIL_HI_BODY["submeshes"],
                      RETAIL_HI_BODY["vertices"], RETAIL_HI_BODY["streams"]))
            return "base" if ok else "foreign"
        if key == LO_BODY:
            hstate = hair.scene_state(LO_BODY, decoded)
            return "base" if hstate in ("retail", *hair.GROWN_STATES) else "foreign"
        return "foreign"
    except (CaptainPatchError, hair.HairStylesError, ValueError, IndexError, KeyError, struct.error):
        return "foreign"


@dataclass(frozen=True)
class ShapeList:
    """One body shape of a player scene (``jersey_gut_big`` ...): runs of points and how far each of them moves."""
    record: int        # its row in the table: name pointer, number of runs, offset of the first run from ``base``
    name: str
    base: int
    runs: int
    start: int
    end: int
    last: tuple[int, int, int]      # the last run: where it starts, how many points, first point


def shape_lists(key: str, decoded: bytes, lay: hair.Layout | None = None) -> list[ShapeList]:
    """The scene's body shapes, in the order of the game.  A run is ``u16 points, u16 first point`` and then, per point,
    3 x int16 movement and a packed normal, laid out like vertex stream 0."""
    lay = hair.layout(key, decoded) if lay is None else lay
    stride = lay.streams[0][1]
    table, base = hair._rel(decoded, lay.shape + 0x74), hair._rel(decoded, lay.shape + 0x78)
    require(table is not None and base is not None, f"{key}: no body shapes")
    out = []
    for i in range(struct.unpack_from("<H", decoded, lay.shape + 0x4E)[0]):
        record = table + 12 * i
        runs, offset = struct.unpack_from("<2I", decoded, record + 4)
        name_at = hair._rel(decoded, record)
        require(name_at is not None, f"{key}: a body shape has no name")
        at, last = base + offset, (0, 0, 0)
        for _ in range(runs):
            points, first = struct.unpack_from("<2H", decoded, at)
            last = (at, points, first)
            at += 4 + points * stride
            require(at <= len(decoded), f"{key}: a body shape runs over the end of the scene")
        out.append(ShapeList(record, hair._wide(decoded, name_at), base, runs, base + offset, at, last))
    return out


def _shape_inserts(key: str, decoded: bytes, lay: hair.Layout, spec: Mapping[str, Any]) -> list[tuple[int, bytes]]:
    """The patch's own run for the end of every body shape that moves the cloth under it.  Without them the cloth of a
    heavy player (body type Extra Large) grows over the patch."""
    lists = {s.name: s for s in shape_lists(key, decoded, lay)}
    nverts, stride = int(spec["vertices"]), lay.streams[0][1]
    out = []
    for name, text in spec["shape"].items():
        moves = base64.b64decode(text)
        require(name in lists and len(moves) == nverts * stride, f"{key}: body shape {name} does not fit the patch")
        out.append((lists[name].end, struct.pack("<2H", nverts, lay.vertex_count) + moves))
    out.sort(key=lambda t: t[0])
    total = sum(len(b) for _at, b in out)
    if out:                                    # what follows keeps its alignment
        out[-1] = (out[-1][0], out[-1][1] + bytes(hair.align(total) - total))
    return out


def grow_scene(key: str, decoded: bytes, geom: Mapping[str, Any] | None = None) -> tuple[bytes, dict[str, Any]]:
    """Grow ``o3c114`` (hi_body) or ``o3c113`` (lo_body, retail or hair-grown) by 1 hidden ``CAPTAIN_patch`` material/submesh."""
    geom = load_geometry() if geom is None else geom
    d = bytes(decoded)
    st = scene_state(key, d)
    if st == "applied":
        return d, {"key": key, "status": "already_applied", "growth": 0}
    require(st == "base", f"{key}: unsupported scene state {st!r}")

    lay = hair.layout(key, d)
    spec = geom["scenes"][key]
    strides = [s for _o, s in lay.streams]
    require(spec["strides"] == strides, f"{key}: stream strides changed")
    records = base64.b64decode(spec["records_b64"])
    nverts = int(spec["vertices"])
    record_size = sum(strides)
    require(len(records) == nverts * record_size, f"{key}: patch vertex record size mismatch")

    fields = _pointer_fields_for(key, d)
    targets = {}
    for f in fields:
        t = hair._rel(d, f)
        require(t is not None and 0 <= t <= len(d), f"{key}: pointer field {f:#x} does not resolve")
        targets[f] = t

    per_stream = [bytearray() for _ in lay.streams]
    for v in range(nverts):
        at = v * record_size
        for si, (_o, stride) in enumerate(lay.streams):
            per_stream[si] += records[at:at + stride]
            at += stride

    first_v = lay.vertex_count
    words = _patch_push_words(first_v, spec["strips"])
    mat_t, sub_t = _templates(lay, d)
    name_blob = (MATERIAL_NAME + "\0").encode("utf-16le")

    mat_off = lay.materials + 0x80 * lay.material_count
    sub_off = lay.submeshes + 0x80 * lay.submesh_count
    inserts: list[tuple[int, bytes]] = [
        (mat_off, b"M" * 0x80),
        (sub_off, b"S" * 0x80),
        (lay.command_end, struct.pack(f"<{len(words)}I", *words).ljust(hair.align(4 * len(words)), b"\0")),
    ]
    for si, (offset, stride) in enumerate(lay.streams):
        inserts.append((offset + lay.vertex_count * stride, bytes(per_stream[si]).ljust(hair.align(len(per_stream[si])), b"\0")))
    inserts.append((lay.size, name_blob.ljust(hair.align(len(name_blob)), b"\0")))
    shapes = _shape_inserts(key, d, lay, spec)
    inserts += shapes
    plan = hair.Plan(sorted(inserts, key=lambda t: t[0]))

    out = bytearray()
    cursor = 0
    for at, chunk_bytes in plan.inserts:
        out += d[cursor:at]
        out += chunk_bytes
        cursor = at
    out += d[cursor:]

    for f, t in targets.items():
        nf, nt = plan.shift(f), plan.shift(t)
        struct.pack_into("<i", out, nf, nt - nf + 1)

    mat_at = plan.shift(mat_off) - 0x80
    sub_at = plan.shift(sub_off) - 0x80
    cmd_at = plan.shift(lay.command_end) - hair.align(4 * len(words))
    name_at = len(out) - hair.align(len(name_blob))

    mrec = bytearray(mat_t)
    struct.pack_into("<i", mrec, 0, name_at - mat_at + 1)
    out[mat_at:mat_at + 0x80] = mrec

    srec = bytearray(sub_t)
    struct.pack_into("<H", srec, 0, lay.material_count)
    struct.pack_into("<i", srec, 0x78, cmd_at - (sub_at + 0x78) + 1)
    struct.pack_into("<H", srec, 0x7C, len(words))
    out[sub_at:sub_at + 0x80] = srec

    desc = plan.shift(lay.descriptor)
    shape = plan.shift(lay.shape)
    struct.pack_into("<I", out, desc + 0x1C, lay.material_count + 1)
    struct.pack_into("<H", out, shape + 0x54, lay.submesh_count + 1)
    struct.pack_into("<H", out, shape + 0x4C, lay.vertex_count + nverts)
    longer = {at for at, _b in shapes}
    for s in shape_lists(key, d, lay):
        struct.pack_into("<2I", out, plan.shift(s.record) + 4, s.runs + (s.end in longer),
                         plan.shift(s.start) - plan.shift(s.base))

    result = bytes(out)
    require(strip_scene(key, result, geom) == d, f"{key}: captain patch growth did not round-trip")
    return result, {
        "key": key,
        "status": "applied",
        "material_index": lay.material_count,
        "submesh_index": lay.submesh_count,
        "first_vertex": first_v,
        "vertices": nverts,
        "words": len(words),
        "growth": len(result) - len(d),
        "inserts": [{"at": at, "bytes": len(b)} for at, b in plan.inserts],
    }


def strip_scene(key: str, grown: bytes, geom: Mapping[str, Any] | None = None) -> bytes:
    """Undo ``grow_scene`` byte-for-byte on ``o3c114`` or ``o3c113``."""
    g = bytes(grown)
    if not has_patch_material(key, g):
        return g
    geom = load_geometry() if geom is None else geom
    spec = geom["scenes"][key]
    lay = hair.layout(key, g)
    nverts = int(spec["vertices"])
    base_mats = lay.material_count - 1
    base_subs = lay.submesh_count - 1
    base_verts = lay.vertex_count - nverts
    patch_row = lay.submesh_rows[-1]
    require(patch_row["name"] == MATERIAL_NAME and patch_row["material"] == base_mats,
            f"{key}: last submesh is not {MATERIAL_NAME}")
    words = patch_row["words"]
    name_bytes = hair.align(len((MATERIAL_NAME + "\0").encode("utf-16le")))
    old_rows = lay.submesh_rows[:base_subs]
    cmd_at = patch_row["command"]
    require(cmd_at == max(r["command"] + 4 * r["words"] for r in old_rows if r["command"] is not None),
            f"{key}: {MATERIAL_NAME} commands moved")

    grown_inserts = [
        (lay.materials + 0x80 * base_mats, 0x80),
        (lay.submeshes + 0x80 * base_subs, 0x80),
        (cmd_at, hair.align(4 * words)),
    ]
    for offset, stride in lay.streams:
        grown_inserts.append((offset + base_verts * stride, hair.align(nverts * stride)))
    grown_inserts.append((len(g) - name_bytes, name_bytes))
    # the patch's runs in the body shapes (a scene from before 12/22 has none)
    shapes = shape_lists(key, g, lay)
    own = [s for s in shapes if s.name in spec["shape"] and s.last[1:] == (nverts, base_verts)]
    require(len(own) in (0, len(spec["shape"])), f"{key}: {MATERIAL_NAME} is in some of its body shapes only")
    run_bytes = 4 + nverts * lay.streams[0][1]
    own.sort(key=lambda s: s.start)
    for i, s in enumerate(own):
        pad = hair.align(run_bytes * len(own)) - run_bytes * len(own) if i == len(own) - 1 else 0
        grown_inserts.append((s.last[0], run_bytes + pad))
    grown_inserts.sort()

    pieces, cursor, removed = [], 0, 0
    orig_inserts = []
    for at, size in grown_inserts:
        require(at >= cursor, f"{key}: overlapping captain patch inserts")
        pieces.append(g[cursor:at])
        orig_inserts.append((at - removed, size))
        removed += size
        cursor = at + size
    pieces.append(g[cursor:])
    out = bytearray(b"".join(pieces))
    plan = hair.Plan([(at, b"\0" * size) for at, size in orig_inserts])

    # Unshift counts first so _pointer_fields_for recognizes the base scene cleanly
    desc_g = hair._rel(g, 0x14)
    shape_g = hair._rel(g, desc_g + 0x30)
    desc_o = hair._unshift(orig_inserts, desc_g)
    shape_o = hair._unshift(orig_inserts, shape_g)
    struct.pack_into("<I", out, desc_o + 0x1C, base_mats)
    struct.pack_into("<H", out, shape_o + 0x54, base_subs)
    struct.pack_into("<H", out, shape_o + 0x4C, base_verts)
    for s in shapes:
        struct.pack_into("<2I", out, hair._unshift(orig_inserts, s.record) + 4, s.runs - (s in own),
                         hair._unshift(orig_inserts, s.start) - hair._unshift(orig_inserts, s.base))

    # Compute exact pointer fields of the pre-captain-patch scene directly from g's valid layout
    if key == HI_BODY:
        fields = load_pointer_fields()[HI_BODY]
    else:
        retail_fields = hair.load_pointer_fields()[LO_BODY]
        base_r = hair.RETAIL[LO_BODY]
        if base_mats == base_r["materials"]:
            fields = list(retail_fields)
        else:
            # o3c113 was grown by hair_styles (with or without helmet set E); reconstruct hair_plan from g's layout
            extra = base_mats - base_r["materials"]
            has_numbers = (extra == hair.K + hair.N)
            require(extra in (hair.K, hair.K + hair.N), f"{key}: unexpected hair extra count {extra}")
            h_doc = hair.load_geometry()
            h_nums = hair._numbers_doc(has_numbers)
            rec_size = sum(s for _o, s in lay.streams)
            h_added = hair._added(h_doc, LO_BODY, base_r["vertices"], rec_size, h_nums, top_map=hair.TOP_OF_MESH)
            h_verts = h_added["added"]
            h_words = sum(len(p["mesh_words"]) for p in h_added["parts"]) + sum(len(c["mesh_words"]) for c in h_added["cells"])
            h_names = hair.align(sum(2 * (len(nm) + 1) for nm in hair.added_names(has_numbers)))
            # Pre-captain offsets of materials, submeshes, retail command end, streams, and end of out
            mats_o = hair._unshift(orig_inserts, lay.materials)
            subs_o = hair._unshift(orig_inserts, lay.submeshes)
            old_hair_cmd_end = max(
                hair._unshift(orig_inserts, r["command"]) + 4 * r["words"]
                for r in lay.submesh_rows[:base_r["submeshes"]] if r["command"] is not None
            )
            h_grown_inserts = [
                (mats_o + 0x80 * base_r["materials"], 0x80 * extra),
                (subs_o + 0x80 * base_r["submeshes"], 0x80 * extra),
                (old_hair_cmd_end, hair.align(4 * h_words)),
            ]
            for off_g, stride in lay.streams:
                off_o = hair._unshift(orig_inserts, off_g)
                h_grown_inserts.append((off_o + base_r["vertices"] * stride, hair.align(h_verts * stride)))
            h_grown_inserts.append((len(out) - h_names, h_names))
            h_grown_inserts.sort()
            h_orig_inserts = []
            h_rem = 0
            for at_h, sz_h in h_grown_inserts:
                h_orig_inserts.append((at_h - h_rem, b"\0" * sz_h))
                h_rem += sz_h
            h_plan = hair.Plan(h_orig_inserts)
            fields = [h_plan.shift(f) for f in retail_fields]
            for k in range(base_r["materials"], base_mats):
                fields.append(mats_o + 0x80 * k)
            for k in range(base_r["submeshes"], base_subs):
                fields.append(subs_o + 0x80 * k + 0x78)
            fields.sort()

    for f in fields:
        tg = hair._rel(g, plan.shift(f))
        require(tg is not None, f"{key}: pointer field {f:#x} lost")
        struct.pack_into("<i", out, f, hair._unshift(orig_inserts, tg) - f + 1)
    return bytes(out)


# ------------------------------------------------------------------------------------------------ outer 3 resources

def compile_texture(name: str, template_span: bytes) -> bytes:
    """Compile a raw uncompressed 64x64 P8 TXTR with four mip levels from retail's ``dread`` template.  The palette on the
    disc is the default scheme's; the cave replaces it when a captain is dressed."""
    tx = models._tools_module("nfl_txtr")
    require(name in TEXTURE_NAMES, f"unknown captain patch texture {name!r}")
    tier = int(name[-1])
    chunk = tx.parse_chunks(bytes(template_span), allow_trailing=True)[0]
    decoded, _ = tx.decode_chunk(bytes(template_span), chunk)
    tinfo = tx.parse_texture(decoded, chunk)
    require(tinfo.format_name == "P8" and (tinfo.width, tinfo.height) == (64, 64)
            and tinfo.mip_levels == 1 and chunk.system_bytes == 128 and chunk.video_bytes == 5120,
            "captain patch template must be 64x64 single-mip P8")
    raw_name = (name + "\0").encode("utf-16le")
    desc_at = (32 + len(raw_name) + 3) & ~3
    require(desc_at + 20 <= 128, f"{name}: name too long for 128-byte header")
    system = bytearray(decoded[:128])
    head = bytearray(decoded[tinfo.descriptor_offset:tinfo.descriptor_offset + 20])
    fmt = struct.unpack_from("<I", head, 12)[0]
    require(struct.unpack_from("<I", head, 8)[0] == 4096 and (fmt >> 16) & 15 == 1, "foreign captain patch template")
    struct.pack_into("<II", head, 8, PIXEL_BYTES, fmt + ((len(MIP_SIZES) - 1) << 16))    # palette offset, mip levels
    system[32:128] = bytes(96)
    system[32:32 + len(raw_name)] = raw_name
    system[desc_at:desc_at + 20] = head
    struct.pack_into("<i", system, 0x10, 32 - 0x10 + 1)
    struct.pack_into("<i", system, 0x14, desc_at - 0x14 + 1)

    pixels, video, at = load_layers()["pixels"][min(tier, 4)], b"", 0
    for size in MIP_SIZES:
        video += tx.swizzle_2d(pixels[at:at + size * size], size, size, 1)
        at += size * size
    body = bytes(system) + video + palette_for(DEFAULT_SCHEME, tier)
    raw = struct.pack("<4s7I", b"TXTR", len(body), 128, len(body) - 128, 0, 0, 0, 0) + body
    chk = tx.parse_chunks(raw)[0]
    out, _ = tx.decode_chunk(raw, chk)
    info = tx.parse_texture(out, chk)
    require(info.name == name and info.format_name == "P8" and (info.width, info.height) == (64, 64)
            and info.mip_levels == len(MIP_SIZES) and tx.texture_to_rgba(out, chk, info) == art_rgba(tier),
            f"{name}: TXTR read-back failed")
    return raw


def _texture_spans(payload: bytes) -> dict[str, tuple[int, bytes]]:
    tx = models._tools_module("nfl_txtr")
    wanted = set(TEXTURE_NAMES)
    found: dict[str, tuple[int, bytes]] = {}
    for ch in hair._chunks(payload):
        if ch.kind != "TXTR" or ch.compressed or ch.system_bytes != 128:
            continue
        span = hair._chunk_span(payload, ch)
        try:
            c0 = tx.parse_chunks(span)[0]
            dec, _ = tx.decode_chunk(span, c0)
            name = tx.parse_texture(dec, c0).name
        except (ValueError, IndexError, struct.error):
            continue
        if name in wanted:
            require(name not in found, f"{name} appears twice in outer 3")
            found[name] = (ch.index, span)
    return found


def _without_pieces(payload: bytes) -> bytes:
    """Outer 3 without the player pieces (``nfl2k5_player_parts``: hair, equipment, helmets), which come after this owner."""
    try:
        from . import nfl2k5_player_parts as parts
    except ImportError:                        # a tree without that module has no pieces
        return payload
    return parts.strip_collection(payload)


def has_captain_collection(payload: bytes) -> bool:
    """Fast check: does outer 3 carry captain_c_* textures or CAPTAIN_patch on o3c114/o3c113?"""
    try:
        payload = _without_pieces(payload)
        if _texture_spans(payload):
            return True
        chunks = hair._chunks(payload)
        for key in KEYS:
            _o, idx = models.parse_model_key(key)
            if has_patch_material(key, hair.decode_span(hair._chunk_span(payload, chunks[idx]))):
                return True
        return False
    except Exception:
        return False


def strip_collection(payload: bytes) -> bytes:
    """Remove the ten captain TXTRs and strip CAPTAIN_patch from o3c114 & o3c113 (used by hair_styles commutation)."""
    payload = _without_pieces(payload)
    chunks = hair._chunks(payload)
    drop = {i for i, _s in _texture_spans(payload).values()}
    out = bytearray()
    cursor = 0
    for ch in chunks:
        out += payload[cursor:ch.offset]
        span = hair._chunk_span(payload, ch)
        cursor = ch.offset + len(span)
        if ch.index in drop:
            continue
        key = models.model_key(OUTER, ch.index)
        if key in KEYS:
            dec = hair.decode_span(span)
            if has_patch_material(key, dec):
                span = hair.compress_scene(span, strip_scene(key, dec))
        out += span
    return bytes(out)


def collection_status(payload: bytes) -> str:
    """'base' / 'applied' / 'foreign' for outer 3."""
    try:
        payload = _without_pieces(payload)
        chunks = hair._chunks(payload)
        s_states = {
            scene_state(key, hair.decode_span(hair._chunk_span(payload, chunks[models.parse_model_key(key)[1]])))
            for key in KEYS
        }
        tex = _texture_spans(payload)
        if s_states == {"base"} and not tex:
            return "base"
        if s_states == {"applied"} and set(tex) == set(TEXTURE_NAMES):
            # Verify textures match current art
            template = hair._chunk_span(payload, chunks[DREAD_CHUNK])
            for name in TEXTURE_NAMES:
                if tex[name][1] != compile_texture(name, template):
                    return "foreign"
            return "applied"
        return "foreign"
    except Exception:
        return "foreign"


def compile_collection(payload: bytes) -> tuple[bytes, dict[str, Any]]:
    """Grow o3c114 (hi_body) + o3c113 (lo_body) and append the ten captain TXTRs to outer 3."""
    st = collection_status(payload)
    if st == "applied":
        return bytes(payload), {"status": "already_applied", "growth": 0}
    require(st == "base", f"outer 3 captain patch state is {st!r}, not base")
    chunks = hair._chunks(payload)
    replace: dict[int, bytes] = {}
    receipt: dict[str, Any] = {"scenes": [], "textures": []}
    for key in KEYS:
        _o, idx = models.parse_model_key(key)
        span = hair._chunk_span(payload, chunks[idx])
        dec = hair.decode_span(span)
        grown, rec = grow_scene(key, dec)
        new_span = hair.compress_scene(span, grown)
        replace[idx] = new_span
        rec.update(chunk=idx, span_before=len(span), span_after=len(new_span))
        receipt["scenes"].append(rec)

    out = bytearray()
    cursor = 0
    for ch in chunks:
        out += payload[cursor:ch.offset]
        span = hair._chunk_span(payload, ch)
        out += replace.get(ch.index, span)
        cursor = ch.offset + len(span)
    tail = bytes(payload[cursor:])
    require(not any(tail), "outer 3 has non-zero trailing bytes")

    template = hair._chunk_span(payload, chunks[DREAD_CHUNK])
    for name in TEXTURE_NAMES:
        raw = compile_texture(name, template)
        out += raw
        receipt["textures"].append({"name": name, "bytes": len(raw), "sha256": sha(raw)})

    result = bytes(out)
    require(collection_status(result) == "applied", "captain patch outer-3 read-back failed")
    receipt.update(
        status="applied",
        size_before=len(payload),
        size_after=len(result),
        growth=len(result) - len(payload),
    )
    return result, receipt


# ------------------------------------------------------------------------------------------------ executable cave

def _imm(v: int) -> str:
    return struct.pack("<I", v & 0xFFFFFFFF).hex()


def tables(rows: Sequence[tuple[int, int]]) -> list[tuple[str, bytes]]:
    """The page's read-only tables in order: captain keys and tiers, texture names, palette mixes, colours (BGR),
    schemes and kit rules (the last rule is for every club)."""
    doc = load_colours()
    names = b"".join((n + "\0").encode("utf-16le").ljust(NAME_STRIDE, b"\0") for n in TEXTURE_NAMES)
    require(len(names) == NAME_STRIDE * len(TEXTURE_NAMES), "captain texture name too long")
    return [("hashes", b"".join(struct.pack("<I", h & 0xFFFFFFFF) for h, _t in rows)),
            ("tiers", bytes(t for _h, t in rows)),
            ("names", names),
            ("recipe", b"".join(bytes(w) for w in load_layers()["weights"])),
            ("colours", b"".join(bytes((b, g, r)) for r, g, b in doc["colours"])),
            ("schemes", b"".join(bytes(r) for r in doc["rows"])),
            ("rules", b"".join(bytes(r) for r in doc["rules"]))]


def code_for(code_va: int = PAGE_VA, captains: Sequence[tuple[int, int]] | None = None) -> bytes:
    """Assemble the 4 KB page at ``0x1545000``: strictly read-only at runtime (ZERO self-writes),
    unsigned pointer/hash comparisons (Xbox 0xD00xxxxx stack safe)."""
    require(code_va % CODE_SIZE == 0, "captain patch page must be page-aligned")
    rows = load_captains() if captains is None else sorted(captains, key=lambda r: r[0])
    require(len(rows) <= MAX_CAPTAINS, "too many captains for fixed page")
    require(len({h for h, _t in rows}) == len(rows), "duplicate captain hash")

    blobs = tables(rows)
    places, at = {}, CODE_LIMIT
    for key, blob in blobs:
        places[key], at = code_va + at, at + len(blob)
    require(at <= CODE_SIZE, f"captain tables end at {at:#x}, past the 4 KB page")
    hashes_va, tiers_va, names_va, recipe_va = (places[k] for k in ("hashes", "tiers", "names", "recipe"))
    colours_va, schemes_va, rules_va = (places[k] for k in ("colours", "schemes", "rules"))
    recipe_end_va = colours_va
    default_va = rules_va + len(blobs[-1][1]) - 3

    a = _Asm(code_va)
    a.b("9c60")                                    # pushfd; pushad
    # Guard ebx (ROST player ptr) and edi (SCNE instance ptr)
    a.b("85db")                                    # test ebx, ebx
    a.j32("0f84", "done")
    a.b("85ff")                                    # test edi, edi
    a.j32("0f84", "done")
    # Model row [ebp+8]: only 0 (lo_body) or 1 (hi_body) carry jerseys
    a.b("8b4508")                                  # mov eax, [ebp+8]
    a.b("83f801")                                  # cmp eax, 1
    a.j32("0f87", "done")                          # ja done (unsigned)
    # b81 player parts: later steps add materials after this one, so find CAPTAIN_patch from the last one down
    a.b("8b7720")                                  # mov esi, [edi+0x20] (materials ptr)
    a.b("85f6")                                    # test esi, esi
    a.j32("0f84", "done")
    a.b("8b4f1c")                                  # mov ecx, [edi+0x1c] (material_count)
    a.label("next_material")
    a.b("49")                                      # dec ecx
    a.j32("0f88", "done")                          # js done (the scene has no captain patch)
    a.b("89c8")                                    # mov eax, ecx
    a.b("c1e007")                                  # shl eax, 7 (0x80 stride)
    a.b("8b0430")                                  # mov eax, [eax + esi] (UTF-16 name ptr)
    a.b("85c0")                                    # test eax, eax
    a.j8("74", "next_material")
    a.b("813843004100")                            # cmp dword [eax], 0x00410043 (L"CA")
    a.j8("75", "next_material")
    a.b("81780450005400")                          # cmp dword [eax+4], 0x00540050 (L"PT")
    a.j8("75", "next_material")
    a.b("89ce")                                    # mov esi, ecx (the material number)

    # Check explicit roster override nibble [ebx + 0x0D] >> 4:
    #   0 -> lookup built-in 2026 captains table by name hash
    #   1..5 -> force tier 1..5
    #   15 -> force OFF (even if listed in table)
    #   6..14 -> reserved (off)
    a.b("0fb6430d")                                # movzx eax, byte [ebx+0x0d]
    a.b("c1e804")                                  # shr eax, 4
    a.b("83f80f")                                  # cmp eax, 15
    a.j32("0f84", "done")
    a.b("85c0")                                    # test eax, eax
    a.j8("74", "lookup_name")
    a.b("83f805")                                  # cmp eax, 5
    a.j32("0f87", "done")
    a.j32("e9", "have_tier")

    # Compute case-insensitive 32-bit FNV-1a over UTF-16LE first_name + '|' + last_name
    a.label("lookup_name")
    a.b("8b5310")                                  # mov edx, [ebx+0x10] (first_name_pointer)
    a.b("81fa00000100")                            # cmp edx, 0x10000 (unsigned)
    a.j32("0f82", "done")
    a.b("8b4314")                                  # mov eax, [ebx+0x14] (last_name_pointer)
    a.b("3d00000100")                              # cmp eax, 0x10000 (unsigned)
    a.j32("0f82", "done")
    a.b("8b4b18")                                  # mov ecx, [ebx+0x18] (birth month/day/year bits live in +0x19..+0x1B)
    a.b("81e1" + _imm(BIRTH_MASK))                 # and ecx, BIRTH_MASK
    a.b("51")                                      # push birth bits on stack
    a.b("50")                                      # push last_name_pointer on stack
    a.b("b8" + _imm(0x811C9DC5))                   # mov eax, 0x811C9DC5 (FNV-1a offset basis)
    a.b("b920000000")                              # mov ecx, 32 (max chars)
    a.label("fn_loop")
    a.b("0fb71a")                                  # movzx ebx, word [edx]
    a.b("85db")                                    # test ebx, ebx
    a.j8("74", "fn_sep")
    a.b("81e3ff000000")                            # and ebx, 0xFF
    a.b("83fb41")                                  # cmp ebx, 'A'
    a.j8("72", "fn_nolo")
    a.b("83fb5a")                                  # cmp ebx, 'Z'
    a.j8("77", "fn_nolo")
    a.b("83cb20")                                  # or ebx, 0x20
    a.label("fn_nolo")
    a.b("31d8")                                    # xor eax, ebx
    a.b("69c0" + _imm(0x01000193))                 # imul eax, eax, 0x01000193
    a.b("83c202")                                  # add edx, 2
    a.b("49")                                      # dec ecx
    a.j8("75", "fn_loop")
    a.label("fn_sep")
    a.b("83f07c")                                  # xor eax, '|' (0x7C)
    a.b("69c0" + _imm(0x01000193))                 # imul eax, eax, 0x01000193
    a.b("5a")                                      # pop edx (last_name_pointer)
    a.b("b920000000")                              # mov ecx, 32
    a.label("ln_loop")
    a.b("0fb71a")                                  # movzx ebx, word [edx]
    a.b("85db")
    a.j8("74", "ln_done")
    a.b("81e3ff000000")                            # and ebx, 0xFF
    a.b("83fb41")
    a.j8("72", "ln_nolo")
    a.b("83fb5a")
    a.j8("77", "ln_nolo")
    a.b("83cb20")
    a.label("ln_nolo")
    a.b("31d8")
    a.b("69c0" + _imm(0x01000193))
    a.b("83c202")
    a.b("49")
    a.j8("75", "ln_loop")
    a.label("ln_done")
    a.b("5a")                                      # pop edx (birth bits)
    a.b("31d0")                                    # xor eax, edx
    a.b("69c0" + _imm(FNV_PRIME))                  # imul eax, eax, 0x01000193  (key = name hash + birth date)

    # Unsigned binary search over sorted (hash, tier) table at table_va, count at [count_va]
    a.b("31c9")                                    # xor ecx, ecx (lo = 0)
    a.b("ba" + _imm(len(rows)))                    # mov edx, count (hi = count)
    a.label("bs_loop")
    a.b("39d1")                                    # cmp ecx, edx
    a.j32("0f83", "done")                             # jae done (unsigned lo >= hi -> not a captain)
    a.b("8d1c11")                                  # lea ebx, [ecx + edx]
    a.b("d1eb")                                    # shr ebx, 1 (mid)
    a.b("3b049d" + _imm(hashes_va))                # cmp eax, [ebx*4 + hashes]
    a.j8("74", "bs_hit")
    a.j8("72", "bs_lo")                            # jb bs_lo (unsigned target < table[mid])
    a.b("8d4b01")                                  # lea ecx, [ebx + 1]
    a.j8("eb", "bs_loop")
    a.label("bs_lo")
    a.b("89da")                                    # mov edx, ebx
    a.j8("eb", "bs_loop")
    a.label("bs_hit")
    a.b("0fb683" + _imm(tiers_va))                 # movzx eax, byte [ebx + tiers] (tier 1..5)
    a.b("85c0")
    a.j32("0f84", "done")
    a.b("83f805")
    a.j32("0f87", "done")

    # The side's texture for this tier, its palette for the kit the side wears, then bind it to CAPTAIN_patch
    # (material index in esi, SCNE instance in edi).  ebp is free from here on: popad restores it.
    a.label("have_tier")
    a.b("50")                                      # push eax  (the tier, 1..5)
    a.b("8b5dec")                                  # mov ebx, [ebp-0x14]  (side: 0 home, 1 away; from the pool kind at
                                                   # record +0x34.  [ebp+0x10] is the skin variant, record +0x18 bit 28)
    a.b("83e301")                                  # and ebx, 1
    a.b("8d149b")                                  # lea edx, [ebx+ebx*4]
    a.b("8d5402ff")                                # lea edx, [edx+eax-1]  (five home textures, then five away textures)
    a.b("8d1452")                                  # lea edx, [edx+edx*2]
    a.b("8d14d5" + _imm(names_va))                 # lea edx, [edx*8+@names]
    a.b("52")                                      # push edx
    a.b("ba54585452")                              # mov edx, 0x52545854  ('TXTR')
    a.b("31c9")                                    # xor ecx, ecx
    a.call(FIND_RESOURCE_VA)                       # call FIND_RESOURCE_VA
    a.b("85c0")                                    # test eax, eax
    a.j32("0f84", "unbound")                       # jz unbound
    a.b("56")                                      # push esi
    a.b("57")                                      # push edi
    a.b("50")                                      # push eax  (the texture's descriptor)
    a.b("8b7808")                                  # mov edi, [eax+8]  (its palette: the lookup returns the descriptor itself)
    a.b("85ff")                                    # test edi, edi
    a.j32("0f84", "tinted")                        # jz tinted
    a.b("89d9")                                    # mov ecx, ebx
    a.b("c1e105")                                  # shl ecx, 5
    a.b("81c11007b300")                            # add ecx, 0xB30710  (the kit file this side wears, L"19h7.iff")
    a.b("0fb701")                                  # movzx eax, word ptr [ecx]
    a.b("83e830")                                  # sub eax, 0x30
    a.b("83f809")                                  # cmp eax, 9
    a.j32("0f87", "unknown")                       # ja unknown
    a.b("6bc00a")                                  # imul eax, eax, 10
    a.b("0fb75102")                                # movzx edx, word ptr [ecx+2]
    a.b("83ea30")                                  # sub edx, 0x30
    a.b("83fa09")                                  # cmp edx, 9
    a.j32("0f87", "unknown")                       # ja unknown
    a.b("01d0")                                    # add eax, edx  (al = club code)
    a.b("0fb75104")                                # movzx edx, word ptr [ecx+4]
    a.b("83ca20")                                  # or edx, 0x20
    a.b("83ea61")                                  # sub edx, 0x61  ('a' -> 0, 'h' -> 7)
    a.j32("0f84", "away")                          # jz away
    a.b("83fa07")                                  # cmp edx, 7
    a.j32("0f85", "unknown")                       # jne unknown
    a.b("31d2")                                    # xor edx, edx
    a.j32("e9", "style")                           # jmp style
    a.label("away")
    a.b("b210")                                    # mov dl, 0x10
    a.label("style")
    a.b("0fb77106")                                # movzx esi, word ptr [ecx+6]
    a.b("83ee30")                                  # sub esi, 0x30
    a.b("83fe09")                                  # cmp esi, 9
    a.j32("0f87", "unknown")                       # ja unknown
    a.b("0fb74908")                                # movzx ecx, word ptr [ecx+8]
    a.b("83e930")                                  # sub ecx, 0x30
    a.b("83f909")                                  # cmp ecx, 9
    a.j32("0f87", "one_digit")                     # ja one_digit
    a.b("6bf60a")                                  # imul esi, esi, 10
    a.b("01ce")                                    # add esi, ecx
    a.label("one_digit")
    a.b("83fe0f")                                  # cmp esi, 15
    a.j32("0f87", "unknown")                       # ja unknown
    a.b("09f2")                                    # or edx, esi
    a.b("88d4")                                    # mov ah, dl  (ah = kit key: style, +0x10 for the road kit)
    a.b("80e210")                                  # and dl, 0x10
    a.b("80ca80")                                  # or dl, 0x80  (dl = any style of this side)
    a.b("b9" + _imm(rules_va))                     # mov ecx, @rules
    a.label("rule")
    a.b("8039ff")                                  # cmp byte ptr [ecx], 0xFF
    a.j32("0f84", "found")                         # je found
    a.b("3801")                                    # cmp [ecx], al
    a.j32("0f85", "next_rule")                     # jne next_rule
    a.b("8a7101")                                  # mov dh, [ecx+1]
    a.b("80feff")                                  # cmp dh, 0xFF
    a.j32("0f84", "found")                         # je found
    a.b("38e6")                                    # cmp dh, ah
    a.j32("0f84", "found")                         # je found
    a.b("38d6")                                    # cmp dh, dl
    a.j32("0f84", "found")                         # je found
    a.label("next_rule")
    a.b("83c103")                                  # add ecx, 3
    a.j32("e9", "rule")                            # jmp rule
    a.label("unknown")
    a.b("b9" + _imm(default_va))                   # mov ecx, @default
    a.label("found")
    a.b("0fb64102")                                # movzx eax, byte ptr [ecx+2]  (scheme)
    a.b("8d0480")                                  # lea eax, [eax+eax*4]
    a.b("05" + _imm(schemes_va))                   # add eax, @schemes
    a.b("0fb618")                                  # movzx ebx, byte ptr [eax]  (cloth)
    a.b("0fb67001")                                # movzx esi, byte ptr [eax+1]  (letter)
    a.b("0fb66802")                                # movzx ebp, byte ptr [eax+2]  (stars)
    a.b("807c240c05")                              # cmp byte ptr [esp+12], 5
    a.j32("0f85", "colours")                       # jne colours
    a.b("0fb67003")                                # movzx esi, byte ptr [eax+3]  (letter from the fifth season on)
    a.b("0fb66804")                                # movzx ebp, byte ptr [eax+4]
    a.label("colours")
    a.b("8d9c5b" + _imm(colours_va))               # lea ebx, [ebx+ebx*2+@colours]
    a.b("8db476" + _imm(colours_va))               # lea esi, [esi+esi*2+@colours]
    a.b("8dac6d" + _imm(colours_va))               # lea ebp, [ebp+ebp*2+@colours]
    a.b("b9" + _imm(recipe_va))                    # mov ecx, @recipe
    a.b("83c704")                                  # add edi, 4  (entry 0 stays clear)
    a.b("fc")                                      # cld
    a.label("entry")
    a.b("0fb603")                                  # movzx eax, byte ptr [ebx+0]
    a.b("0fb611")                                  # movzx edx, byte ptr [ecx]
    a.b("0fafc2")                                  # imul eax, edx
    a.b("50")                                      # push eax
    a.b("0fb606")                                  # movzx eax, byte ptr [esi+0]
    a.b("0fb65101")                                # movzx edx, byte ptr [ecx+1]
    a.b("0fafc2")                                  # imul eax, edx
    a.b("010424")                                  # add [esp], eax
    a.b("0fb64500")                                # movzx eax, byte ptr [ebp+0]
    a.b("0fb65102")                                # movzx edx, byte ptr [ecx+2]
    a.b("0fafc2")                                  # imul eax, edx
    a.b("5a")                                      # pop edx
    a.b("01d0")                                    # add eax, edx
    a.b("c1e807")                                  # shr eax, 7
    a.b("3dff000000")                              # cmp eax, 0xFF
    a.j32("0f86", "in_range_0")                    # jbe in_range_0
    a.b("b0ff")                                    # mov al, 0xFF
    a.label("in_range_0")
    a.b("aa")                                      # stosb
    a.b("0fb64301")                                # movzx eax, byte ptr [ebx+1]
    a.b("0fb611")                                  # movzx edx, byte ptr [ecx]
    a.b("0fafc2")                                  # imul eax, edx
    a.b("50")                                      # push eax
    a.b("0fb64601")                                # movzx eax, byte ptr [esi+1]
    a.b("0fb65101")                                # movzx edx, byte ptr [ecx+1]
    a.b("0fafc2")                                  # imul eax, edx
    a.b("010424")                                  # add [esp], eax
    a.b("0fb64501")                                # movzx eax, byte ptr [ebp+1]
    a.b("0fb65102")                                # movzx edx, byte ptr [ecx+2]
    a.b("0fafc2")                                  # imul eax, edx
    a.b("5a")                                      # pop edx
    a.b("01d0")                                    # add eax, edx
    a.b("c1e807")                                  # shr eax, 7
    a.b("3dff000000")                              # cmp eax, 0xFF
    a.j32("0f86", "in_range_1")                    # jbe in_range_1
    a.b("b0ff")                                    # mov al, 0xFF
    a.label("in_range_1")
    a.b("aa")                                      # stosb
    a.b("0fb64302")                                # movzx eax, byte ptr [ebx+2]
    a.b("0fb611")                                  # movzx edx, byte ptr [ecx]
    a.b("0fafc2")                                  # imul eax, edx
    a.b("50")                                      # push eax
    a.b("0fb64602")                                # movzx eax, byte ptr [esi+2]
    a.b("0fb65101")                                # movzx edx, byte ptr [ecx+1]
    a.b("0fafc2")                                  # imul eax, edx
    a.b("010424")                                  # add [esp], eax
    a.b("0fb64502")                                # movzx eax, byte ptr [ebp+2]
    a.b("0fb65102")                                # movzx edx, byte ptr [ecx+2]
    a.b("0fafc2")                                  # imul eax, edx
    a.b("5a")                                      # pop edx
    a.b("01d0")                                    # add eax, edx
    a.b("c1e807")                                  # shr eax, 7
    a.b("3dff000000")                              # cmp eax, 0xFF
    a.j32("0f86", "in_range_2")                    # jbe in_range_2
    a.b("b0ff")                                    # mov al, 0xFF
    a.label("in_range_2")
    a.b("aa")                                      # stosb
    a.b("b0ff")                                    # mov al, 0xFF
    a.b("aa")                                      # stosb
    a.b("83c103")                                  # add ecx, 3
    a.b("81f9" + _imm(recipe_end_va))              # cmp ecx, @recipe_end
    a.j32("0f82", "entry")                         # jb entry
    a.label("tinted")
    a.b("58")                                      # pop eax
    a.b("5f")                                      # pop edi
    a.b("5e")                                      # pop esi
    a.b("50")                                      # push eax
    a.b("89f0")                                    # mov eax, esi  (material index)
    a.b("89f9")                                    # mov ecx, edi  (SCNE instance)
    a.call(SET_TEXTURE_VA)                         # call SET_TEXTURE_VA
    a.label("unbound")
    a.b("58")                                      # pop eax

    a.label("done")
    a.b("619d")                                    # popad; popfd
    a.b(HOOK_RETAIL.hex())                         # displaced: mov ecx, [ebp+0x10]; mov eax, [ebx+0x1c]
    a.jmp_abs(RESUME_VA)

    body = a.assemble()
    require(len(body) <= CODE_LIMIT, f"captain patch cave {len(body)} B > {CODE_LIMIT}")
    page = bytearray(b"\xcc" * CODE_SIZE)
    page[0:len(body)] = body
    page[CODE_LIMIT:at] = b"".join(blob for _key, blob in blobs)
    return bytes(page)


def sites(code_va: int = PAGE_VA) -> list[tuple[str, int, bytes, bytes]]:
    jmp = (b"\xe9" + struct.pack("<i", code_va - HOOK_VA - 5)).ljust(len(HOOK_RETAIL), b"\x90")
    return [("s47art_captain_patch_hook", HOOK_VA, HOOK_RETAIL, jmp)]


def allocation(payload: bytes) -> dict | None:
    if space.status(payload) != "applied":
        return None
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    if not rows:
        return None
    require(len(rows) == 1 and rows[0]["va"] == PAGE_VA and rows[0]["size"] == CODE_SIZE,
            "foreign captain patch allocation geometry")
    return rows[0]


def _recognize(payload: bytes, captains: Sequence[tuple[int, int]] | None = None) -> str:
    image = XbeImage(payload)
    owned = allocation(payload)
    edits = sites(owned["va"] if owned else PAGE_VA)
    site_states = set()
    for _name, va, before, after in edits:
        raw = image.read(va, len(before))
        site_states.add("retail" if raw == before else "applied" if owned and raw == after else "foreign")
    if owned is not None:
        raw = image.read(owned["va"], CODE_SIZE)
        code_state = ("retail" if raw == b"\xcc" * CODE_SIZE
                      else "applied" if raw == code_for(owned["va"], captains)
                      else "foreign")
    else:
        code_state = "retail"
    if site_states == {"retail"} and code_state == "retail":
        state = "retail"
    elif site_states == {"applied"} and code_state == "applied":
        state = "applied"
    else:
        raise CaptainPatchError("foreign or mixed captain patch site/code")
    from . import nfl2k5_super_bowl_patch as super_bowl      # its hook follows this one inside the guarded code
    after_c = super_bowl.HOOK_VA if super_bowl.code_status(payload) == "applied" else None
    for va, size, digest in GUARDS:
        blob = bytearray(image.read(va, size))
        if after_c is not None and va <= after_c < va + size:
            blob[after_c - va:after_c - va + len(super_bowl.HOOK_RETAIL)] = super_bowl.HOOK_RETAIL
        for _name, at, before, _after in edits:
            if va <= at and at + len(before) <= va + size:
                blob[at - va:at - va + len(before)] = before
        require(sha(bytes(blob)) == digest, f"foreign captain patch prerequisite at {va:#x}")
    return state


def status(payload: bytes, captains: Sequence[tuple[int, int]] | None = None) -> str:
    try:
        return _recognize(payload, captains)
    except Exception:
        return "foreign"


def apply_xbe(payload: bytes, captains: Sequence[tuple[int, int]] | None = None) -> tuple[bytes, dict]:
    state = _recognize(payload, captains)
    if state == "applied":
        return payload, dict(owner=OWNER, status="already_applied", changed_bytes=0, va=hex(PAGE_VA))
    before = payload
    if allocation(payload) is None:
        if space.status(payload) == "retail":
            payload, _ = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "captain patch hook needs the scale-out allocator")
            payload, _ = space.extend_scaleout(payload, REQUESTS)
    code_va = allocation(payload)["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va, captains))
    edits = sites(code_va)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"captain patch hook {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(status(result, captains) == "applied", "captain patch XBE read-back failed")
    return result, dict(
        owner=OWNER,
        status="applied",
        va=hex(code_va),
        changed_bytes=sum(a != b for a, b in zip(before, result)) + abs(len(result) - len(before)),
        captains=len(load_captains() if captains is None else captains),
    )


def apply_to_image(
    target: Path | str,
    *,
    read_xbe: Callable[[Path], bytes] | None = None,
    write_xbe: Callable[[Path, bytes], None] | None = None,
    progress: Callable[[str, int, int], None] | None = None,
) -> dict[str, Any]:
    """Install W2 captain patches on a disc image (outer 3 scenes/TXTRs + default.xbe hook)."""
    from . import nfl2k5_historic_styles as hs
    from . import nfl2k5_music_archive as archive

    path = Path(target)
    if progress is not None:
        progress("Captain patches: executable hook", 0, 2)

    # 1. Patch default.xbe (and ensure hair_styles XBE cave is upgraded if present and legacy)
    if read_xbe is not None and write_xbe is not None:
        xbe_raw = read_xbe(path)
        if hair.status(xbe_raw) == "previous":
            xbe_raw, _ = hair.apply(xbe_raw)
        xbe_after, xbe_rec = apply_xbe(xbe_raw)
        if xbe_after != read_xbe(path):
            write_xbe(path, xbe_after)
        require(status(read_xbe(path)) == "applied", "captain patch XBE did not read back as applied")
    elif path.is_dir():
        xbe_path = path / "default.xbe"
        xbe_raw = xbe_path.read_bytes()
        if hair.status(xbe_raw) == "previous":
            xbe_raw, _ = hair.apply(xbe_raw)
        xbe_after, xbe_rec = apply_xbe(xbe_raw)
        if xbe_after != xbe_path.read_bytes():
            xbe_path.write_bytes(xbe_after)
        return dict(schema=SCHEMA, status="applied", xbe=xbe_rec, collection={"status": "skipped_dir"})
    else:
        with archive.Disc(path, descriptors=()) as disc:
            ent = disc.entries["default.xbe"]
            xbe_raw = disc.read(ent.size, ent.byte_offset)
        orig_xbe = xbe_raw
        if hair.status(xbe_raw) == "previous":
            xbe_raw, _ = hair.apply(xbe_raw)
        xbe_after, xbe_rec = apply_xbe(xbe_raw)
        if xbe_after != orig_xbe:
            require(len(xbe_after) == len(orig_xbe),
                    "XBE grew; pass read_xbe/write_xbe callbacks or reserve s47art_captain_patch first")
            with path.open("r+b") as fh:
                fh.seek(ent.byte_offset)
                fh.write(xbe_after)

    # 2. Grow outer 3 (o3c114 + o3c113 + captain_c_1..5 TXTRs)
    if progress is not None:
        progress("Captain patches: player models & textures (outer 3)", 1, 2)
    from tools.nfl2k5_playbook_position_recode import OuterImage
    with OuterImage(path, writable=False) as oi:
        e3 = oi.entries[OUTER]
        o3_before = oi.read(e3.virtual_offset, e3.size)
    o3_after, col_rec = compile_collection(o3_before)
    if o3_after != o3_before:
        hs.rewrite_archive(path, {OUTER: o3_after}, ())
    if progress is not None:
        progress("Captain patches: verified", 2, 2)
    return dict(schema=SCHEMA, status="applied", xbe=xbe_rec, collection=col_rec)
