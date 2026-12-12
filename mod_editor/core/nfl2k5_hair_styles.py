"""Hair styles (b775 job hs1): new player hair models in NEW slots, chosen per player by a roster byte.

EXPERIMENTAL / UNWITNESSED until Noah's own games.

Noah 10/15 and 10/17: add hair models, never replace: "find out a way to have more than one hair model option" and
"Hairstyles, you can research and add some new models you create." Retail NFL 2K5 has exactly one optional hair mesh
(``HAIR_dreads``, switched on by roster +0x18 bit 0). This feature keeps it, every Dreads bit and every retail byte of
the two player scenes, and ADDS seven meshes and nine textures:

* the close-up head (``hi_head``, outer 3 chunk 115) and the distant body (``lo_body``, chunk 113) each get seven new
  materials ``HAIR_<mesh>`` (hidden until a player asks for one), seven submeshes copied from the dreads submesh (same
  head/neck skin palette, plus the thorax for long hair), their push words, their vertices at the end of every vertex
  stream, and their names. Each addition is inserted right after the table or stream it extends, and every
  self-relative pointer the game's own scene loader relocates (pinned census in ``pointer_fields.json``, taken by
  running 0x45BC0 under Unicorn) is moved with it. ``strip_scene`` undoes the growth byte for byte;
* nine 64 x 64 P8 hair textures are appended to outer 3 as raw TXTR resources (``hair_locs_dark`` ...), found by
  name at run time exactly as retail finds ``dread`` (0x449E0 with no container: the resident global.iff);
* roster record byte +0x0D, low nibble = hair style (the Studio field ``hair_style``; zero in every retail and
  SOFTDRINK record). 0 = retail (the Dreads bit decides), 1 = the retail dreads, 2..12 = the styles below, 13 = no
  hair model even with the Dreads bit (players who have cut their locs), 14..15 = reserved (behave like 0);
* a code cave replaces the 45-byte dreads block of the player builder (0x8F5B9): style 0 tests the Dreads bit and
  runs the original block, style 1 runs the original block, a new style looks its texture up by name and shows
  ``HAIR_<mesh>`` through the same routine retail uses (0x8E3F0). The cave first checks that the model row is lo_body
  or hi_head and that the instance carries exactly the grown material count, so a scene without the added slots never
  shows anything. Model instances are refilled from the hidden templates before every build (0x8F8EC -> 0x2E120), so
  a style never carries over to the next player.

b776 hr2 (Noah's b775 test, 10/18: Lawrence's hair looked painted on with the jersey showing through it, Cam Ward's
twists went under the collar): ``long_flow`` and ``short_twists`` are rebuilt so they ride the body. Each vertex now
uses the palette entry of the body under it (the neck skin's own thorax/neck/head blends between the rim and the
collar; the thorax on the jersey close up, the jersey's own thorax/shoulder-pad blends at distance), through extra
palette slots of the added submesh (geometry ``palette``: slot, entry and the blend it must be; a scene whose blend
differs is refused). The geometry is fitted offline against the jersey, nameplate and numbers in game poses
(``tools/nfl2k5_hair_styles_generate.py --poses``). The other five meshes, every texture and the cave are unchanged.

b778 hr4 (Noah 10/22, Jaylen Warren PIT #30 on the v0.6.1 disc: "guys who have dreads should never be bald"): every
style hangs from under the helmet's back rim, so with the helmet off the top of the head is whatever the player's skull
texture paints, and some 2026 faces paint bare skin there. hi_head now carries two hair tops (geometry ``tops``): locks
lying back over the whole scalp from the hairline to a gathering point at the back of the head, inside both Riddell
shells, riding the head. "locs" (the rope textures' opaque columns) is drawn by long_locs and short_twists as a second
push-buffer batch after their own (styles 2, 3, 11); "dreads" (the retail dread's opaque top band) is appended to the
retail HAIR_dreads submesh's own words, whose word count grows by it (style 1, and style 0 with the Dreads bit). The
retail dreads cards, every other style, the textures, the cave and lo_body (no skull: distant players always wear the
helmet) are unchanged; the material and submesh counts are unchanged, so the per-player instance cost is too.

Composition: Modern helmets writes the same two scenes in place, before this step; its classifier strips the hair
growth first (``strip_scene``), so the two commute. The Guardian overlay pins absolute spans of outer 3 and is refused
together with hair styles (both grow the player models).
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

from . import nfl2k5_models as models

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_hair_styles"
GEOMETRY_PATH = DATA_DIR / "geometry.json"
POINTERS_PATH = DATA_DIR / "pointer_fields.json"
PINS_PATH = DATA_DIR / "pins.json"
ART_DIR = DATA_DIR / "art"
SCHEMA = "nfl2k5_hair_styles/v1"
GEOMETRY_SCHEMA = "nfl2k5_hair_styles/geometry/v1"
POINTERS_SCHEMA = "nfl2k5_hair_styles/pointer_fields/v1"
LABEL = BUILD_CAPTION = UI_LABEL = "Hair styles (new hair models per player)"
EVIDENCE = "EXPERIMENTAL / UNWITNESSED"
HELP_TEXT = (
    "EXPERIMENTAL / UNWITNESSED. Adds seven hair models (long locs, short twists, long flowing hair, afro puff, braids, "
    "bun, mullet) and their textures to the player models, next to the retail dreads, and the code that shows the one "
    "a player's 'Hair style' roster field asks for. Dreads and locs styles also get hair lying back over the top of the "
    "head, so a player with dreads is never bald with his helmet off. Every Dreads bit stays as it is. Needs a disc "
    "image.")

OUTER = 3
HI, LO = "o3c115", "o3c113"
KEYS = (LO, HI)
DREAD_CHUNK = 186
# the seven added meshes, in slot order (material index = retail count + slot)
MESHES = ("long_locs", "short_twists", "long_flow", "afro_puff", "braids", "bun", "mullet")
K = len(MESHES)
# the nine added textures (TXTR resource names are "hair_" + key)
TEXTURES = ("locs_dark", "locs_light", "twists_dark", "braids_dark", "strands_blond", "strands_brown",
            "strands_black", "curls_dark", "bun_dark")


@dataclass(frozen=True)
class Style:
    index: int
    key: str
    label: str
    mesh: str
    texture: str


STYLES = (
    Style(2, "long_locs", "Long locs", "long_locs", "locs_dark"),
    Style(3, "short_twists", "Short twists", "short_twists", "twists_dark"),
    Style(4, "long_flow_blond", "Long hair, blond", "long_flow", "strands_blond"),
    Style(5, "long_flow_brown", "Long hair, brown", "long_flow", "strands_brown"),
    Style(6, "afro_puff", "Afro puff", "afro_puff", "curls_dark"),
    Style(7, "braids", "Braids", "braids", "braids_dark"),
    Style(8, "bun", "Bun", "bun", "bun_dark"),
    Style(9, "mullet_brown", "Mullet, brown", "mullet", "strands_brown"),
    Style(10, "mullet_blond", "Mullet, blond", "mullet", "strands_blond"),
    Style(11, "long_locs_light", "Long locs, light ends", "long_locs", "locs_light"),
    Style(12, "long_flow_black", "Long hair, black", "long_flow", "strands_black"),
)
MAX_STYLE = 12
#: style 13 draws no hair model at all, even for a player with the Dreads bit (players who have cut their locs)
NONE_STYLE = 13
STYLE_LABELS = (("Retail (Dreads bit)", "Retail dreads") + tuple(s.label for s in STYLES)
                + ("No hair model",) + tuple(f"Reserved {i}" for i in range(NONE_STYLE + 1, 16)))
STYLE_BY_INDEX = {s.index: s for s in STYLES}
STYLE_BY_KEY = {s.key: s for s in STYLES}

# retail shape facts per scene (PROVED on the USA disc; Modern helmets keeps every one of them)
RETAIL = {HI: dict(materials=60, submeshes=65, vertices=11727, streams=2),
          LO: dict(materials=203, submeshes=111, vertices=5065, streams=3)}
#: palette slot -> joint of the added submeshes: the retail dreads' head and neck slots, plus the thorax
PALETTE = {HI: {"head": (14, 2), "neck": (22, 1), "thorax": (21, 0)},
           LO: {"head": (23, 12), "neck": (22, 11), "thorax": (24, 10)}}
INSERT_ALIGN = 128
#: b778 hr4 (Noah 10/22: "guys who have dreads should never be bald"): hair tops lying back over the whole scalp in
#: hi_head (lo_body has no skull: distant players always wear the helmet). "locs" is drawn by long_locs (styles 2, 11)
#: and short_twists (3), "dreads" by the retail HAIR_dreads (style 1, and style 0 with the Dreads bit)
TOP_KEYS = ("locs", "dreads")
LEGACY_TOP_OF_MESH = {"long_locs": "locs", "short_twists": "locs"}
# b81 I35: long_flow (styles 4, 5, 12) and mullet (9, 10) also share the opaque scalp-top mesh so blond/brown/black
# players keep consistent hair colour on the scalp when their helmet is off (strands_* are 100% opaque in TOP_ROPE_COLUMNS).
TOP_OF_MESH = {"long_locs": "locs", "short_twists": "locs", "long_flow": "locs", "mullet": "locs"}
DREADS_TOP = "dreads"
#: b81 helmet-sides (owner 11/22: the Chargers' number on the sides of the helmet, "Scope it for this release"): the
#: growth also adds helmet number set E, three materials after the hair materials (hidden like every number set until
#: a kit's helmet-number route 5 binds them through nfl2k5_helmet_side_numbers), each drawing one digit cell on BOTH
#: sides of the helmet (geometry ``numbers.json``, tools/nfl2k5_helmet_side_numbers_generate.py). Their records copy set
#: D's (same skin selector, same digit window). A scene grown before b81 ("grown_v1": hair only) is recognised and
#: regrown; the hair cave's count check follows the grown count.
NUMBERS_PATH = DATA_DIR / "numbers.json"
NUMBERS_SCHEMA = "nfl2k5_hair_styles/numbers/v1"
NUMBER_CELLS = ("L", "M", "R")
NUMBER_MATERIALS = tuple(f"NUMBER_helmet_E_{c}" for c in NUMBER_CELLS)
NUMBER_TEMPLATES = tuple(f"NUMBER_helmet_D_{c}" for c in NUMBER_CELLS)
N = len(NUMBER_MATERIALS)
#: material word the game raises to 0xFFFF for every number set it registers (rows 0..13); set E's records carry it
NUMBER_DISPLAY_WORD = 0xA


class HairStylesError(ValueError):
    pass


def require(condition: object, message: str) -> None:
    if not condition:
        raise HairStylesError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _tool(name: str):
    return models._tools_module(name)


def align(value: int, to: int = INSERT_ALIGN) -> int:
    return (value + to - 1) // to * to


# ------------------------------------------------------------------------------------------------ data

def _load_json(path: Path, schema: str) -> dict[str, Any]:
    require(path.is_file(), f"hair styles data missing: {path.name}")
    stat = path.stat()
    return _cached_json(str(path), stat.st_size, stat.st_mtime_ns, schema)


@lru_cache(maxsize=8)
def _cached_json(path: str, size: int, mtime_ns: int, schema: str) -> dict[str, Any]:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    require(document.get("schema") == schema, f"{Path(path).name} has another schema")
    return document


def load_geometry(path: Path | None = None) -> dict[str, Any]:
    document = _load_json(GEOMETRY_PATH if path is None else Path(path), GEOMETRY_SCHEMA)
    require(tuple(document["meshes"]) == MESHES, "the geometry's mesh list differs from the catalogue")
    return document


def load_numbers(path: Path | None = None) -> dict[str, Any]:
    """b81 helmet-sides: helmet number set E (records and strips per scene and cell)."""
    document = _load_json(NUMBERS_PATH if path is None else Path(path), NUMBERS_SCHEMA)
    require(tuple(document["materials"]) == NUMBER_MATERIALS and tuple(document["templates"]) == NUMBER_TEMPLATES,
            "the helmet number set differs from the catalogue")
    return document


def _numbers_doc(numbers: Mapping[str, Any] | bool | None) -> Mapping[str, Any] | None:
    """None/True: the shipped set E; False: no set E (the hair-only growth of b775-b80); a mapping: that set."""
    if numbers is None or numbers is True:
        return load_numbers()
    return numbers or None


def load_pointer_fields() -> dict[str, list[int]]:
    document = _load_json(POINTERS_PATH, POINTERS_SCHEMA)
    return {key: [int(v) for v in document["scenes"][key]] for key in KEYS}


def load_pins(path: Path | None = None) -> dict[str, Any]:
    return _load_json(PINS_PATH if path is None else Path(path), SCHEMA)


def available() -> bool:
    """The shipped geometry, art and pointer census agree with the pins (the build step's precondition)."""
    try:
        pins = load_pins()
        load_geometry()
        load_numbers()
        load_pointer_fields()
        return (pins["geometry_sha256"] == sha(GEOMETRY_PATH.read_bytes())
                and pins["numbers_sha256"] == sha(NUMBERS_PATH.read_bytes())
                and pins["pointer_fields_sha256"] == sha(POINTERS_PATH.read_bytes())
                and all(pins["art_sha256"][k] == sha((ART_DIR / f"{k}.png").read_bytes()) for k in TEXTURES))
    except (HairStylesError, OSError, KeyError, ValueError):
        return False


def texture_name(key: str) -> str:
    return "hair_" + key


def art_rgba(key: str) -> bytes:
    from PIL import Image
    path = ART_DIR / f"{key}.png"
    require(path.is_file(), f"hair texture art missing: {path.name}")
    with Image.open(path) as image:
        require(image.size == (64, 64), f"{path.name} must be 64 x 64")
        return image.convert("RGBA").tobytes()


def _part(document: Mapping[str, Any], key: str, mesh: str) -> tuple[bytes, list[int]]:
    item = document["scenes"][key]["parts"][mesh]
    records = base64.b64decode(item["records"])
    raw = base64.b64decode(item["strip"])
    return records, list(struct.unpack(f"<{len(raw) // 2}H", raw))


def _b64_field(value: str | Sequence[str]) -> bytes:
    """A base64 geometry field: one string, or (b778 3d1) a list of lines joined in order. The release check refuses
    any run of more than 4,096 characters without whitespace, so the generator splits the long hair-top records."""
    require(isinstance(value, str) or (isinstance(value, list) and value and all(isinstance(v, str) for v in value)),
            "a geometry field is not base64 text")
    return base64.b64decode(value if isinstance(value, str) else "".join(value), validate=True)


def _top(document: Mapping[str, Any], key: str, name: str) -> tuple[bytes, list[int]] | None:
    """b778 hr4: a hair top of the scene (geometry ``scenes[key]["tops"][name]``), or None (lo_body has none)."""
    item = (document["scenes"][key].get("tops") or {}).get(name)
    if item is None:
        return None
    records = _b64_field(item["records"])
    raw = _b64_field(item["strip"])
    return records, list(struct.unpack(f"<{len(raw) // 2}H", raw))


def _added(document: Mapping[str, Any], key: str, first: int, record_size: int,
           numbers: Mapping[str, Any] | None = None,
           top_map: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Every vertex and push word the growth adds, in order: the K parts' vertices, then the tops' vertices (b778
    hr4), then (b81) set E's cells; each part's words are its own strip followed by its top's strip (a second
    BEGIN/END batch), the retail dreads get the dreads top's batch appended to their own words, and each set E cell
    draws its strips (both sides of the helmet) as consecutive batches. One source for grow_scene and strip_scene."""
    from .nfl2k5_modern_helmets import encode_strip
    blobs: list[bytes] = []
    parts, tops = [], {}
    at = first
    for mesh in MESHES:
        records, strip = _part(document, key, mesh)
        require(len(records) % record_size == 0 and records, f"{key}/{mesh}: vertex records are not whole")
        count = len(records) // record_size
        require(strip and max(strip) < count, f"{key}/{mesh}: strip index out of range")
        parts.append(dict(mesh=mesh, first_vertex=at, vertices=count, strip=strip))
        blobs.append(records)
        at += count
    for name in TOP_KEYS:
        top = _top(document, key, name)
        if top is None:
            continue
        records, strip = top
        require(len(records) % record_size == 0 and records, f"{key}/top {name}: vertex records are not whole")
        count = len(records) // record_size
        require(len(strip) >= 3 and max(strip) < count, f"{key}/top {name}: strip index out of range")
        tops[name] = dict(first_vertex=at, vertices=count, strip=strip)
        blobs.append(records)
        at += count
    cells = []
    if numbers is not None:
        scene = numbers["scenes"][key]
        for cell in NUMBER_CELLS:
            item = scene["cells"][cell]
            records = _b64_field(item["records"])
            strips = []
            for raw in (_b64_field(s) for s in item["strips"]):
                strips.append(list(struct.unpack(f"<{len(raw) // 2}H", raw)))
            require(len(records) % record_size == 0 and records, f"{key}/number {cell}: vertex records are not whole")
            count = len(records) // record_size
            require(strips and all(len(s) >= 3 and max(s) < count for s in strips),
                    f"{key}/number {cell}: strip index out of range")
            words: list[int] = []
            for s in strips:
                words += encode_strip([at + i for i in s])
            cells.append(dict(cell=cell, first_vertex=at, vertices=count, strips=len(strips), mesh_words=words))
            blobs.append(records)
            at += count
    require(at < 0xFFFF, f"{key}: too many vertices")
    active_tops = TOP_OF_MESH if top_map is None else top_map
    for part in parts:
        words = encode_strip([part["first_vertex"] + i for i in part["strip"]])
        top = tops.get(active_tops.get(part["mesh"], ""))
        if top is not None:
            words += encode_strip([top["first_vertex"] + i for i in top["strip"]])
        part["mesh_words"] = words
    dreads = tops.get(DREADS_TOP)
    dreads_words = encode_strip([dreads["first_vertex"] + i for i in dreads["strip"]]) if dreads else []
    return dict(parts=parts, tops=tops, cells=cells, records=b"".join(blobs), added=at - first,
                dreads_words=dreads_words)


def _dreads_row(lay: "Layout") -> dict[str, Any]:
    rows = [r for r in lay.submesh_rows if r["name"] == "HAIR_dreads"]
    require(len(rows) == 1 and rows[0]["command"] is not None, f"{lay.key}: HAIR_dreads is not one submesh")
    return rows[0]


# ------------------------------------------------------------------------------------------------ scene layout

@dataclass
class Layout:
    key: str
    size: int
    descriptor: int
    materials: int              # material table offset
    material_count: int
    shape: int                  # shape record offset
    submeshes: int
    submesh_count: int
    vertex_count: int
    streams: list[tuple[int, int]]   # (offset, stride) in stream order
    command_end: int
    names: dict[int, str]            # material index -> name
    submesh_rows: list[dict[str, Any]]


def _rel(buf: bytes, at: int) -> int | None:
    value = struct.unpack_from("<i", buf, at)[0]
    return None if value == 0 else at + value - 1


def _wide(buf: bytes, at: int) -> str:
    end = at
    while end + 1 < len(buf) and buf[end:end + 2] != b"\0\0":
        end += 2
    return bytes(buf[at:end]).decode("utf-16le", "replace")


def layout(key: str, decoded: bytes) -> Layout:
    """The player scene's tables, read straight from its own pointers (works on retail and grown scenes)."""
    d = bytes(decoded)
    require(len(d) > 0x200 and d[12:16] == b"SCNE", f"{key}: not a scene")
    descriptor = _rel(d, 0x14)
    require(descriptor is not None and 0 < descriptor < len(d), f"{key}: no descriptor")
    material_count = struct.unpack_from("<I", d, descriptor + 0x1C)[0]
    materials = _rel(d, descriptor + 0x20)
    shape_count = struct.unpack_from("<I", d, descriptor + 0x2C)[0]
    shape = _rel(d, descriptor + 0x30)
    require(materials is not None and shape is not None and shape_count == 1, f"{key}: the player scene has one shape")
    vertex_count = struct.unpack_from("<H", d, shape + 0x4C)[0]
    submesh_count = struct.unpack_from("<H", d, shape + 0x54)[0]
    submeshes = _rel(d, shape + 0x70)
    require(submeshes is not None, f"{key}: no submesh table")
    streams = []
    for st in range(8):
        base = _rel(d, shape + 0xD4 + 4 * st)
        if base is None:
            break
        stride = struct.unpack_from("<H", d, shape + 0xC4 + 2 * st)[0]
        require(0 < stride <= 64, f"{key}: stream {st} has no stride")
        streams.append((base, stride))
    names = {}
    for i in range(material_count):
        at = _rel(d, materials + 0x80 * i)
        names[i] = _wide(d, at) if at is not None else ""
    rows = []
    command_end = 0
    for i in range(submesh_count):
        rec = submeshes + 0x80 * i
        material = struct.unpack_from("<H", d, rec)[0]
        command = _rel(d, rec + 0x78)
        words = struct.unpack_from("<H", d, rec + 0x7C)[0]
        rows.append(dict(index=i, record=rec, material=material, name=names.get(material, ""),
                         command=command, words=words))
        if command is not None:
            command_end = max(command_end, command + 4 * words)
    return Layout(key, len(d), descriptor, materials, material_count, shape, submeshes, submesh_count, vertex_count,
                  streams, command_end, names, rows)


def scene_state(key: str, decoded: bytes) -> str:
    """retail | grown | grown_v1 | foreign (the growth only; Modern helmets' in-place writes are not judged here).

    grown = the hair meshes and helmet number set E (b81); grown_v1 = the hair meshes only (discs built before b81),
    which the build step regrows."""
    try:
        lay = layout(key, decoded)
    except (HairStylesError, struct.error, IndexError, KeyError):
        return "foreign"
    base = RETAIL[key]
    if (lay.material_count, lay.submesh_count, lay.vertex_count) == (base["materials"], base["submeshes"],
                                                                      base["vertices"]):
        return "retail" if "HAIR_dreads" in lay.names.values() else "foreign"
    for extra, state in ((K + N, "grown"), (K, "grown_v1")):
        if lay.material_count == base["materials"] + extra and lay.submesh_count == base["submeshes"] + extra:
            added = [lay.names[base["materials"] + k] for k in range(extra)]
            want = [material_name(m) for m in MESHES] + (list(NUMBER_MATERIALS) if extra == K + N else [])
            return state if added == want else "foreign"
    return "foreign"


GROWN_STATES = ("grown", "grown_v1")


def material_name(mesh: str) -> str:
    return "HAIR_" + mesh


# ------------------------------------------------------------------------------------------------ growth

@dataclass
class Plan:
    """Where the growth goes, in the coordinates of the retail-shaped scene."""
    inserts: list[tuple[int, bytes]]        # (offset before which the bytes go, bytes) sorted by offset

    def shift(self, offset: int) -> int:
        return offset + sum(len(data) for at, data in self.inserts if at <= offset)


def _template(lay: Layout, decoded: bytes) -> tuple[bytes, bytes]:
    names = {v: k for k, v in lay.names.items()}
    require("HAIR_dreads" in names, f"{lay.key}: no HAIR_dreads material")
    material = names["HAIR_dreads"]
    rows = [r for r in lay.submesh_rows if r["material"] == material]
    require(len(rows) == 1, f"{lay.key}: HAIR_dreads is not one submesh")
    mat = bytes(decoded[lay.materials + 0x80 * material: lay.materials + 0x80 * (material + 1)])
    sub = bytes(decoded[rows[0]["record"]: rows[0]["record"] + 0x80])
    return mat, sub


def _remap(key: str, template: bytes, extra: Sequence[tuple[int, int]] = ()) -> bytes:
    """The dreads submesh record's palette fields with the thorax slot added, plus a mesh's extra (slot, palette
    entry) pairs (b776 hr2: the blends of the neck skin and the jersey the hair rides on)."""
    rec = bytearray(template)
    slots = [(slot, joint) for _name, (slot, joint) in PALETTE[key].items()] + [(int(s), int(g)) for s, g in extra]
    first, last = struct.unpack_from("<HH", rec, 4)
    for slot, joint in slots:
        require(0 <= slot < models.PALETTE_SLOTS, f"{key}: palette slot {slot} out of range")
        current = struct.unpack_from("<H", rec, 8 + 2 * slot)[0]
        require(current in (0x7F7F, joint), f"{key}: palette slot {slot} is taken")
        struct.pack_into("<H", rec, 8 + 2 * slot, joint)
        first, last = min(first, slot), max(last, slot)
    struct.pack_into("<HH", rec, 4, first, last)
    return bytes(rec)


def palette_entries(lay: Layout, decoded: bytes) -> dict[int, list[tuple[int, float]]]:
    """{palette entry: [(joint, weight)]}: the shape's transforms (weight 1) and its CPU blend records."""
    d = bytes(decoded)
    transforms = struct.unpack_from("<H", d, lay.shape + 0x50)[0]
    blends = struct.unpack_from("<H", d, lay.shape + 0x52)[0]
    table: dict[int, list[tuple[int, float]]] = {j: [(j, 1.0)] for j in range(transforms)}
    start = _rel(d, lay.shape + 0x60) if blends else None
    for i in range(blends):
        at = start + 0x1C * i
        kind = struct.unpack_from("<I", d, at)[0]
        require(kind in (2, 3), f"{lay.key}: blend {i} has {kind} sources")
        table[transforms + i] = [struct.unpack_from("<If", d, at + 4 + 8 * k) for k in range(kind)]
    return table


def _extra_palette(key: str, lay: Layout, decoded: bytes, item: Mapping[str, Any]) -> list[tuple[int, int]]:
    """A part's extra palette slots, each checked against the scene's own transform or blend record (so a disc whose
    blends differ is refused instead of bending the hair to the wrong joints)."""
    extra = item.get("palette") or []
    if not extra:
        return []
    table = palette_entries(lay, decoded)
    out = []
    for slot, entry, parts in extra:
        have = table.get(int(entry))
        require(have is not None and len(have) == len(parts)
                and all(int(j) == int(hj) and abs(float(w) - float(hw)) < 1e-6
                        for (j, w), (hj, hw) in zip(parts, have)),
                f"{key}: palette entry {entry} is not the blend the hair was authored on")
        out.append((int(slot), int(entry)))
    return out


def _number_templates(lay: Layout, decoded: bytes) -> list[tuple[bytes, bytes]]:
    """b81: (material record, submesh record) of set D's cells, the templates of set E (hidden, same palette)."""
    names = {v: k for k, v in lay.names.items()}
    out = []
    for template in NUMBER_TEMPLATES:
        require(template in names, f"{lay.key}: no {template} material")
        material = names[template]
        rows = [r for r in lay.submesh_rows if r["material"] == material]
        require(len(rows) == 1, f"{lay.key}: {template} is not one submesh")
        out.append((bytes(decoded[lay.materials + 0x80 * material: lay.materials + 0x80 * (material + 1)]),
                    bytes(decoded[rows[0]["record"]: rows[0]["record"] + 0x80])))
    return out


def build_plan(key: str, decoded: bytes, document: Mapping[str, Any],
               numbers: Mapping[str, Any] | None = None,
               top_map: Mapping[str, str] | None = None) -> tuple[Plan, dict[str, Any]]:
    """The byte insertions that add the K hair meshes (and, b81, set E's N cells) to a retail-shaped scene
    (pointers are not yet moved)."""
    from .nfl2k5_modern_helmets import encode_strip
    lay = layout(key, decoded)
    base = RETAIL[key]
    require((lay.material_count, lay.submesh_count, lay.vertex_count) == (base["materials"], base["submeshes"],
                                                                        base["vertices"]),
            f"{key}: the scene is not the retail-shaped player scene")
    require(len(lay.streams) == base["streams"], f"{key}: the vertex streams changed")
    expect = document["scenes"][key]
    require(expect["vertex_count"] == lay.vertex_count and expect["strides"] == [s for _o, s in lay.streams],
            f"{key}: the geometry was authored for another vertex layout")
    if numbers is not None:
        ne = numbers["scenes"][key]
        require(ne["vertex_count"] == lay.vertex_count and ne["strides"] == [s for _o, s in lay.streams],
                f"{key}: the helmet number set was authored for another vertex layout")
    extra = K + (N if numbers is not None else 0)
    record_size = sum(s for _o, s in lay.streams)
    mat_t, sub_raw = _template(lay, decoded)
    sub_t = _remap(key, sub_raw)
    number_t = _number_templates(lay, decoded) if numbers is not None else []
    # vertices and push words (the parts, then the hair tops: b778 hr4, then set E: b81)
    plan_added = _added(document, key, lay.vertex_count, record_size, numbers, top_map=top_map)
    records = plan_added["records"]
    per_stream = [bytearray() for _ in lay.streams]
    for v in range(len(records) // record_size):
        at = v * record_size
        for s, (_o, stride) in enumerate(lay.streams):
            per_stream[s] += records[at:at + stride]
            at += stride
    words: list[int] = []
    part_rows = []
    for part in plan_added["parts"]:
        mesh = part["mesh"]
        submesh = _remap(key, sub_raw, _extra_palette(key, lay, decoded, expect["parts"][mesh]))
        part_rows.append(dict(mesh=mesh, first_vertex=part["first_vertex"], vertices=part["vertices"],
                              word_offset=len(words), words=len(part["mesh_words"]), strip=len(part["strip"]),
                              submesh=submesh, material=mat_t))
        words += part["mesh_words"]
    for k, cell in enumerate(plan_added["cells"]):
        # Review 11/22: once a model's rows 0..13 are registered the game stores 0xFFFF in word +0xA of every bound
        # number, jersey and nameplate material (0x90C08..0x90C5E; the renderer sends it / 32768 as a vertex-shader
        # constant, 0x2D123). Set E's row lies outside that walk, so its materials carry the value from the file.
        material = bytearray(number_t[k][0])
        struct.pack_into("<H", material, NUMBER_DISPLAY_WORD, 0xFFFF)
        part_rows.append(dict(mesh=NUMBER_MATERIALS[k], first_vertex=cell["first_vertex"], vertices=cell["vertices"],
                              word_offset=len(words), words=len(cell["mesh_words"]), strip=cell["strips"],
                              submesh=number_t[k][1], material=bytes(material)))
        words += cell["mesh_words"]
    added = plan_added["added"]
    dreads_words = plan_added["dreads_words"]
    # names (UTF-16, appended at the very end of the scene)
    name_blob = bytearray()
    name_at = []
    for name in added_names(numbers is not None):
        name_at.append(len(name_blob))
        name_blob += (name + "\0").encode("utf-16le")
    inserts: list[tuple[int, bytes]] = []
    material_offset = lay.materials + 0x80 * lay.material_count
    submesh_offset = lay.submeshes + 0x80 * lay.submesh_count
    inserts.append((material_offset, b"M" * (0x80 * extra)))      # placeholders, filled after the plan is known
    inserts.append((submesh_offset, b"S" * (0x80 * extra)))
    inserts.append((lay.command_end, struct.pack(f"<{len(words)}I", *words).ljust(align(4 * len(words)), b"\0")))
    dreads = _dreads_row(lay)
    if dreads_words:
        # b778 hr4: the dreads top's batch goes right after the retail dreads' own words (the title copies a submesh's
        # words from +0x78 for the count at +0x7C), padded so everything after keeps its 128-byte phase
        inserts.append((dreads["command"] + 4 * dreads["words"],
                        struct.pack(f"<{len(dreads_words)}I", *dreads_words).ljust(align(4 * len(dreads_words)), b"\0")))
    for s, (offset, stride) in enumerate(lay.streams):
        end = offset + lay.vertex_count * stride
        inserts.append((end, bytes(per_stream[s]).ljust(align(len(per_stream[s])), b"\0")))
    inserts.append((lay.size, bytes(name_blob).ljust(align(len(name_blob)), b"\0")))
    require(len({at for at, _ in inserts}) == len(inserts), f"{key}: two insertions at one offset")
    plan = Plan(sorted(inserts, key=lambda t: t[0]))
    info = dict(material_offset=material_offset, submesh_offset=submesh_offset, command_end=lay.command_end,
                name_at=name_at, parts=part_rows, added_vertices=added, words=len(words), extra=extra,
                material_template=mat_t, submesh_template=sub_t, dreads_record=dreads["record"],
                dreads_words=len(dreads_words), names=added_names(numbers is not None),
                tops={name: {k: v for k, v in top.items() if k != "strip"} for name, top in plan_added["tops"].items()})
    return plan, info


def added_names(numbers: bool = True) -> list[str]:
    """The added materials in order: the K hair meshes, then (b81) set E's cells."""
    return [material_name(m) for m in MESHES] + (list(NUMBER_MATERIALS) if numbers else [])


def grow_scene(key: str, decoded: bytes, document: Mapping[str, Any] | None = None,
               pointer_fields: Sequence[int] | None = None,
               numbers: Mapping[str, Any] | bool | None = None,
               top_map: Mapping[str, str] | None = None) -> tuple[bytes, dict[str, Any]]:
    """The retail-shaped scene with the hair meshes (and, b81, set E) added; every relocated pointer moved with its
    target. ``numbers=False`` gives the hair-only growth of b775-b80 (``grown_v1``)."""
    document = load_geometry() if document is None else document
    numbers = _numbers_doc(numbers)
    fields = load_pointer_fields()[key] if pointer_fields is None else list(pointer_fields)
    d = bytes(decoded)
    lay = layout(key, d)
    plan, info = build_plan(key, d, document, numbers, top_map=top_map)
    extra = info["extra"]
    # every pinned pointer field must resolve inside the scene (refuses a foreign layout)
    targets = {}
    for field in fields:
        target = _rel(d, field)
        require(target is not None and 0 <= target <= len(d), f"{key}: pointer field {field:#x} does not resolve")
        targets[field] = target
    out = bytearray()
    cursor = 0
    for at, data in plan.inserts:
        out += d[cursor:at]
        out += data
        cursor = at
    out += d[cursor:]
    for field, target in targets.items():
        new_field, new_target = plan.shift(field), plan.shift(target)
        struct.pack_into("<i", out, new_field, new_target - new_field + 1)
    # fill the material and submesh records
    material_at = plan.shift(info["material_offset"]) - 0x80 * extra
    submesh_at = plan.shift(info["submesh_offset"]) - 0x80 * extra
    command_at = plan.shift(info["command_end"]) - align(4 * info["words"])
    names_at = len(out) - align(sum(2 * (len(name) + 1) for name in info["names"]))
    for k, part in enumerate(info["parts"]):
        rec = bytearray(part["material"])
        at = material_at + 0x80 * k
        struct.pack_into("<i", rec, 0, names_at + info["name_at"][k] - at + 1)
        out[at:at + 0x80] = rec
        rec = bytearray(part["submesh"])
        at = submesh_at + 0x80 * k
        struct.pack_into("<H", rec, 0, lay.material_count + k)
        word_at = command_at + 4 * part["word_offset"]
        struct.pack_into("<i", rec, 0x78, word_at - (at + 0x78) + 1)
        struct.pack_into("<HH", rec, 0x7C, part["words"], 0)
        out[at:at + 0x80] = rec
    if info["dreads_words"]:            # b778 hr4: the retail dreads draw their top too
        at = plan.shift(info["dreads_record"]) + 0x7C
        struct.pack_into("<H", out, at, struct.unpack_from("<H", out, at)[0] + info["dreads_words"])
    # counts
    struct.pack_into("<I", out, plan.shift(lay.descriptor + 0x1C), lay.material_count + extra)
    shape = plan.shift(lay.shape)
    struct.pack_into("<H", out, shape + 0x54, lay.submesh_count + extra)
    struct.pack_into("<H", out, shape + 0x4C, lay.vertex_count + info["added_vertices"])
    grown = bytes(out)
    want = "grown" if numbers is not None else "grown_v1"
    require(scene_state(key, grown) == want, f"{key}: the grown scene does not read back")
    receipt = {"key": key, "size_before": len(d), "size_after": len(grown), "growth": len(grown) - len(d),
               "added_vertices": info["added_vertices"], "push_words": info["words"],
               "dreads_top_words": info["dreads_words"], "tops": info["tops"], "helmet_number_set_e": numbers is not None,
               "parts": [{k: v for k, v in p.items() if k not in ("submesh", "material")} for p in info["parts"]],
               "inserts": [{"at": at, "bytes": len(data)} for at, data in plan.inserts]}
    return grown, receipt


def strip_scene(key: str, grown: bytes, document: Mapping[str, Any] | None = None,
                pointer_fields: Sequence[int] | None = None,
                numbers: Mapping[str, Any] | None = None,
                top_map: Mapping[str, str] | None = None) -> bytes:
    """The exact retail-shaped scene a grown scene came from (the growth removed, every pointer moved back). Both the
    b81 growth (hair and set E) and the hair-only growth of b775-b80 are recognised by their material counts."""
    document = load_geometry() if document is None else document
    fields = load_pointer_fields()[key] if pointer_fields is None else list(pointer_fields)
    g = bytes(grown)
    state = scene_state(key, g)
    require(state in GROWN_STATES, f"{key}: the scene carries no hair growth")
    numbers = (load_numbers() if numbers is None else numbers) if state == "grown" else None
    extra = K + (N if numbers is not None else 0)
    lay = layout(key, g)
    base = RETAIL[key]
    record_size = sum(s for _o, s in lay.streams)
    # Detect whether this grown scene used TOP_OF_MESH (including long_flow/mullet tops) or LEGACY_TOP_OF_MESH
    if top_map is None:
        flow_row = next((r for r in lay.submesh_rows if r["name"] == material_name("long_flow")), None)
        cur_added = _added(document, key, base["vertices"], record_size, numbers, top_map=TOP_OF_MESH)
        cur_flow_words = len(next(p["mesh_words"] for p in cur_added["parts"] if p["mesh"] == "long_flow"))
        if flow_row is not None and flow_row["words"] == cur_flow_words:
            plan_added = cur_added
        else:
            plan_added = _added(document, key, base["vertices"], record_size, numbers, top_map=LEGACY_TOP_OF_MESH)
    else:
        plan_added = _added(document, key, base["vertices"], record_size, numbers, top_map=top_map)
    added = plan_added["added"]
    words = sum(len(p["mesh_words"]) for p in plan_added["parts"]) + sum(len(c["mesh_words"]) for c in plan_added["cells"])
    dreads_words = len(plan_added["dreads_words"])
    require(lay.vertex_count == base["vertices"] + added, f"{key}: the grown vertex count differs from the geometry")
    name_bytes = align(sum(2 * (len(name) + 1) for name in added_names(numbers is not None)))
    # the insert positions in the grown scene, then in the original
    old_rows = [r for r in lay.submesh_rows[:base["submeshes"]]]
    dreads = _dreads_row(lay)
    retail_dreads_words = dreads["words"] - dreads_words
    require(retail_dreads_words > 0, f"{key}: the dreads submesh is shorter than its top")

    def command_end(r: dict[str, Any]) -> int:
        if r is dreads and dreads_words:
            return r["command"] + 4 * retail_dreads_words + align(4 * dreads_words)
        return r["command"] + 4 * r["words"]
    grown_inserts = [
        (lay.materials + 0x80 * base["materials"], 0x80 * extra),
        (lay.submeshes + 0x80 * base["submeshes"], 0x80 * extra),
        (max(command_end(r) for r in old_rows if r["command"] is not None), align(4 * words)),
    ]
    if dreads_words:                     # b778 hr4: the dreads top's words after the retail dreads' own
        grown_inserts.append((dreads["command"] + 4 * retail_dreads_words, align(4 * dreads_words)))
    for offset, stride in lay.streams:
        grown_inserts.append((offset + base["vertices"] * stride, align(added * stride)))
    grown_inserts.append((len(g) - name_bytes, name_bytes))
    grown_inserts.sort()
    pieces, cursor, removed = [], 0, 0
    original_inserts = []
    for at, size in grown_inserts:
        require(at >= cursor, f"{key}: overlapping growth")
        pieces.append(g[cursor:at])
        original_inserts.append((at - removed, size))
        removed += size
        cursor = at + size
    pieces.append(g[cursor:])
    out = bytearray(b"".join(pieces))
    plan = Plan([(at, b"\0" * size) for at, size in original_inserts])
    for field in fields:
        target_grown = _rel(g, plan.shift(field))
        require(target_grown is not None, f"{key}: pointer field {field:#x} lost")
        struct.pack_into("<i", out, field, _unshift(original_inserts, target_grown) - field + 1)
    descriptor = _rel(out, 0x14)
    struct.pack_into("<I", out, descriptor + 0x1C, base["materials"])
    shape = _rel(out, descriptor + 0x30)
    struct.pack_into("<H", out, shape + 0x54, base["submeshes"])
    struct.pack_into("<H", out, shape + 0x4C, base["vertices"])
    if dreads_words:
        row = _dreads_row(layout(key, bytes(out)))
        struct.pack_into("<H", out, row["record"] + 0x7C, retail_dreads_words)
    return bytes(out)

def _unshift(inserts: Sequence[tuple[int, int]], grown_offset: int) -> int:
    """Original offset of the byte at ``grown_offset`` of the grown scene (never one of the added bytes)."""
    shift = 0
    for at, size in inserts:
        start = at + shift
        if grown_offset < start:
            break
        require(grown_offset >= start + size, "a pointer targets the added bytes")
        shift += size
    return grown_offset - shift


def retail_shaped(key: str, decoded: bytes) -> bytes:
    """The scene with any hair growth (and set E) removed (what Modern helmets and the other player-model writers
    judge)."""
    return strip_scene(key, decoded) if scene_state(key, decoded) in GROWN_STATES else bytes(decoded)


# ------------------------------------------------------------------------------------------------ resources

def _chunks(payload: bytes) -> list:
    return _tool("nfl_txtr").parse_chunks(bytes(payload), allow_trailing=True)


def _chunk_span(payload: bytes, chunk) -> bytes:
    return bytes(payload[chunk.offset:chunk.offset + 32 + chunk.stored_size])


def decode_span(span: bytes) -> bytes:
    tx = _tool("nfl_txtr")
    return tx.decode_chunk(bytes(span), tx.parse_chunks(bytes(span), allow_trailing=True)[0])[0]


def compress_scene(template_span: bytes, decoded: bytes) -> bytes:
    """A compressed SCNE resource for ``decoded`` with the template's VC-LZ stream parameters and a proved in-place
    decode scratch (the title reads the stored body at base + decoded + scratch - stored)."""
    tx = _tool("nfl_txtr")
    chunk = tx.parse_chunks(bytes(template_span), allow_trailing=True)[0]
    require(chunk.kind == "SCNE" and chunk.compressed and chunk.video_bytes == 0, "the scene template is not a compressed scene")
    _decoded, info = tx.decode_chunk(bytes(template_span), chunk)
    encoded, _compression = tx.compress_vc_lz(bytes(decoded), stream_tag=info.stream_tag, offset_bits=info.offset_bits)
    stored = (len(encoded) + 15) & ~15
    minimum = tx.minimum_vc_lz_overlap_scratch(encoded, stored, len(decoded))
    scratch = (max(minimum, stored - len(encoded), stored - len(decoded), 0) + 15) & ~15
    raw = tx.HEADER.pack(b"SCNE", stored, len(decoded), 0, tx.COMPRESSED_SENTINEL, scratch, 0, 0)
    raw += encoded + bytes(stored - len(encoded))
    require(decode_span(raw) == bytes(decoded), "the compressed scene does not read back")
    return raw


def compile_texture(key: str, template_span: bytes, rgba: bytes | None = None) -> bytes:
    """A raw (uncompressed) 64 x 64 P8 TXTR resource named ``hair_<key>``, laid out like retail ``dread``."""
    tx = _tool("nfl_txtr")
    rgba = art_rgba(key) if rgba is None else rgba
    require(len(rgba) == 64 * 64 * 4, "the hair art must be 64 x 64 RGBA")
    chunk = tx.parse_chunks(bytes(template_span), allow_trailing=True)[0]
    decoded, _ = tx.decode_chunk(bytes(template_span), chunk)
    texture = tx.parse_texture(decoded, chunk)
    require(texture.name == "dread" and texture.format_name == "P8" and (texture.width, texture.height) == (64, 64)
            and texture.mip_levels == 1 and texture.pixel_offset == 0 and texture.palette_offset == 4096
            and chunk.system_bytes == 128 and chunk.video_bytes == 5120, "the dread texture layout changed")
    system = bytearray(decoded[:128])
    name = texture_name(key)
    raw_name = (name + "\0").encode("utf-16le")
    descriptor_old = texture.descriptor_offset
    descriptor_size = 20
    descriptor = (32 + len(raw_name) + 3) & ~3
    require(descriptor + descriptor_size <= 128, f"{name}: the name is too long for the texture header")
    head = bytes(decoded[descriptor_old:descriptor_old + descriptor_size])
    system[32:128] = bytes(96)
    system[32:32 + len(raw_name)] = raw_name
    system[descriptor:descriptor + descriptor_size] = head
    struct.pack_into("<i", system, 0x10, 32 - 0x10 + 1)
    struct.pack_into("<i", system, 0x14, descriptor - 0x14 + 1)
    colours = sorted({rgba[i:i + 4] for i in range(0, len(rgba), 4)})
    require(len(colours) <= 256, f"{name}: {len(colours)} colours; a P8 texture holds 256")
    index_of = {c: i for i, c in enumerate(colours)}
    palette = bytearray(1024)
    for i, (r, g, b, a) in enumerate(colours):
        palette[4 * i:4 * i + 4] = bytes((b, g, r, a))
    pixels = bytes(index_of[rgba[i:i + 4]] for i in range(0, len(rgba), 4))
    body = bytes(system) + tx.swizzle_2d(pixels, 64, 64, 1) + bytes(palette)
    raw = struct.pack("<4s7I", b"TXTR", len(body), 128, len(body) - 128, 0, 0, 0, 0) + body
    check = tx.parse_chunks(raw)[0]
    out, _ = tx.decode_chunk(raw, check)
    info = tx.parse_texture(out, check)
    require(info.name == name and info.format_name == "P8" and (info.width, info.height) == (64, 64)
            and tx.texture_to_rgba(out, check, info) == bytes(rgba), f"{name}: the texture does not read back")
    return raw


def _texture_spans(payload: bytes) -> dict[str, tuple[int, bytes]]:
    """{texture key: (chunk index, span)} of the hair textures present in outer 3."""
    tx = _tool("nfl_txtr")
    found = {}
    wanted = {texture_name(k): k for k in TEXTURES}
    for chunk in _chunks(payload):
        if chunk.kind != "TXTR" or chunk.compressed or chunk.system_bytes != 128:
            continue
        span = _chunk_span(payload, chunk)
        try:
            out, _ = tx.decode_chunk(span, tx.parse_chunks(span)[0])
            name = tx.parse_texture(out, tx.parse_chunks(span)[0]).name
        except (ValueError, IndexError, struct.error):
            continue
        if name in wanted:
            require(wanted[name] not in found, f"{name} appears twice")
            found[wanted[name]] = (chunk.index, span)
    return found


#: pre-b81 hair texture span pins recognised as ``previous`` so existing v0.9/preview discs upgrade cleanly in place
LEGACY_TEXTURE_PINS: dict[str, tuple[str, ...]] = {
    "locs_light": ("0fd45c47c07c74dd0815c496d11f60e4ce4b7db65913a05f47f8b416bbb2b1a7",),
}


def _texture_span_state(textures: Mapping[str, tuple[int, bytes]], pins: Mapping[str, Any]) -> str:
    """'textures' when every trailing hair texture matches its current pin, 'previous' when only legacy pins differ."""
    saw_legacy = False
    for key, (_i, span) in textures.items():
        digest = sha(span)
        if digest == pins["textures"][key]:
            continue
        require(digest in LEGACY_TEXTURE_PINS.get(key, ()), "a hair texture differs from its pin")
        saw_legacy = True
    return "previous" if saw_legacy else "textures"


def collection_status(payload: bytes, pins: Mapping[str, Any] | None = None) -> str:
    """retail / applied / previous / foreign for the hair part of outer 3 (Modern helmets' in-place scene writes
    accepted).

    applied = both player scenes carry exactly the pinned growth (their retail-shaped bytes are judged by their own
    owners) and the nine textures are the pinned ones, appended after every other resource. previous = the same with
    the hair-only growth of b775-b80 (no helmet number set E), which ``compile_collection`` regrows."""
    pins = load_pins() if pins is None else pins
    try:
        from . import nfl2k5_captain_patch as cap
        if cap.has_captain_collection(payload):
            payload = cap.strip_collection(payload)
        chunks = _chunks(payload)
        states = set()
        for key in KEYS:
            _outer, index = models.parse_model_key(key)
            decoded = decode_span(_chunk_span(payload, chunks[index]))
            state = scene_state(key, decoded)
            if state in GROWN_STATES:
                base = strip_scene(key, decoded)
                grown_cur, _ = grow_scene(key, base, numbers=state == "grown", top_map=TOP_OF_MESH)
                if grown_cur == decoded:
                    states.add("applied" if state == "grown" else "previous")
                else:
                    grown_leg, _ = grow_scene(key, base, numbers=state == "grown", top_map=LEGACY_TOP_OF_MESH)
                    states.add("previous" if grown_leg == decoded else "foreign")
            else:
                states.add(state)
        textures = _texture_spans(payload)
        if not textures:
            states.add("retail")
        else:
            require(set(textures) == set(TEXTURES), "some hair textures are missing")
            indices = sorted(i for i, _s in textures.values())
            require(indices == list(range(len(chunks) - len(TEXTURES), len(chunks))), "the hair textures moved")
            states.add(_texture_span_state(textures, pins))
    except (HairStylesError, ValueError, IndexError, KeyError, struct.error):
        return "foreign"
    if states == {"applied", "textures"}:
        return "applied"
    if states <= {"applied", "previous", "textures"} and "previous" in states:
        return "previous"
    return states.pop() if len(states) == 1 and states != {"textures"} else "foreign"


def compile_collection(payload: bytes, *, document: Mapping[str, Any] | None = None,
                       pins: Mapping[str, Any] | None = None) -> tuple[bytes, dict[str, Any]]:
    """Outer 3 with both player scenes grown (recompressed in place, the resources after them move up) and the nine
    hair textures appended at the end. Every other resource keeps its bytes and its order."""
    pins = load_pins() if pins is None else pins
    document = load_geometry() if document is None else document
    state = collection_status(payload, pins)
    require(state in ("retail", "applied", "previous"), "the player models and hair textures are not a supported set")
    if state == "applied":
        return bytes(payload), {"status": "already_applied", "growth": 0}
    chunks = _chunks(payload)
    replace: dict[int, bytes] = {}
    receipt: dict[str, Any] = {"scenes": [], "textures": []}
    for key in KEYS:
        _outer, index = models.parse_model_key(key)
        span = _chunk_span(payload, chunks[index])
        decoded = decode_span(span)
        if state == "previous":          # b81: a disc grown before set E: back to retail shape, then the b81 growth
            decoded = strip_scene(key, decoded, document)
        grown, rec = grow_scene(key, decoded, document)
        new = compress_scene(span, grown)
        replace[index] = new
        rec.update(chunk=index, span_before=len(span), span_after=len(new), sha256=sha(new))
        receipt["scenes"].append(rec)
    template = _chunk_span(payload, chunks[DREAD_CHUNK])
    if state == "previous":
        for key, (idx, cur_span) in _texture_spans(payload).items():
            if sha(cur_span) != pins["textures"][key]:
                raw = compile_texture(key, template)
                require(sha(raw) == pins["textures"][key], f"hair_{key}: the texture differs from its pin")
                replace[idx] = raw
                receipt["textures"].append({"name": texture_name(key), "bytes": len(raw), "sha256": sha(raw)})
    out = bytearray()
    cursor = 0
    for chunk in chunks:
        out += payload[cursor:chunk.offset]
        span = _chunk_span(payload, chunk)
        out += replace.get(chunk.index, span)
        cursor = chunk.offset + len(span)
    tail = bytes(payload[cursor:])
    require(not any(tail), "outer 3 has trailing bytes")
    for key in TEXTURES if state == "retail" else ():     # b81: a "previous" collection already ends with them
        raw = compile_texture(key, template)
        require(sha(raw) == pins["textures"][key], f"hair_{key}: the texture differs from its pin")
        out += raw
        receipt["textures"].append({"name": texture_name(key), "bytes": len(raw), "sha256": sha(raw)})
    result = bytes(out)
    require(collection_status(result, pins) == "applied", "the hair read-back failed")
    receipt.update(status="applied" if state == "retail" else "upgraded", size_before=len(payload), size_after=len(result),
                   growth=len(result) - len(payload), memory_growth=sum(r["growth"] for r in receipt["scenes"])
                   + sum(r["bytes"] for r in receipt["textures"]))
    return result, receipt


def strip_collection(payload: bytes) -> bytes:
    """Outer 3 with the hair textures removed and both player scenes put back to retail shape, re-encoded with the
    compressor (for owners that judge decoded scene bytes; span hashes of these two scenes are not restored)."""
    chunks = _chunks(payload)
    keep = {i for i, _s in _texture_spans(payload).values()}
    out = bytearray()
    cursor = 0
    for chunk in chunks:
        out += payload[cursor:chunk.offset]
        span = _chunk_span(payload, chunk)
        cursor = chunk.offset + len(span)
        if chunk.index in keep:
            continue
        key = models.model_key(OUTER, chunk.index)
        if key in KEYS:
            decoded = decode_span(span)
            if scene_state(key, decoded) in GROWN_STATES:
                span = compress_scene(span, strip_scene(key, decoded))
        out += span
    return bytes(out)


def record_pins(outer3: bytes) -> dict[str, Any]:
    """The texture pins from the authored art and the disc's own dread layout (deterministic)."""
    template = _chunk_span(outer3, _chunks(outer3)[DREAD_CHUNK])
    return {"schema": SCHEMA, "textures": {key: sha(compile_texture(key, template)) for key in TEXTURES},
            "art_sha256": {key: sha((ART_DIR / f"{key}.png").read_bytes()) for key in TEXTURES},
            "geometry_sha256": sha(GEOMETRY_PATH.read_bytes()),
            "numbers_sha256": sha(NUMBERS_PATH.read_bytes()),
            "pointer_fields_sha256": sha(POINTERS_PATH.read_bytes())}


# ------------------------------------------------------------------------------------------------ executable

OWNER = "nfl2k5_hair_styles"
CODE_SIZE = 768
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
#: the player builder's dreads block (0x8F5B9..0x8F5E5): test the Dreads bit, bind 'dread' to the dreads material
HOOK_VA, HOOK_END = 0x8F5B9, 0x8F5E6
HOOK_RETAIL = bytes.fromhex(
    "f6431801" "7427" "8b4510" "8d0446" "8d0c40" "8b4508" "6bc03e" "0fb6802d53b600" "c1e107"
    "8b91a455b600" "52" "8bcf" "e80aeeffff")
DREADS_BLOCK = HOOK_RETAIL[6:-5]           # 0x8F5BF..0x8F5E0: the texture-set handle and the cache index
SET_DREADS_TEXTURE = 0x8E3F0                 # (eax = material index, ecx = instance, [esp+4] = texture) ret 4
FIND_RESOURCE = 0x449E0                      # (ecx = container or 0, edx = type, [esp+4] = wide name) ret 4
TXTR = 0x52545854
TABLE_OFFSET = 0x100                         # style table: 8 bytes per style (mesh slot, 3 pad, name pointer)
NAMES_OFFSET = TABLE_OFFSET + 8 * (MAX_STYLE + 1)
#: model rows of the player builder (0x4EEAC0: lo_body, hi_body, hi_head) and their grown material counts
ROWS = {0: RETAIL[LO]["materials"] + K + N, 2: RETAIL[HI]["materials"] + K + N}


def rows_for(extra: int) -> dict[int, int]:
    return {0: RETAIL[LO]["materials"] + extra, 2: RETAIL[HI]["materials"] + extra}


def code_for(code_va: int, extra: int = K + N, *, accept_captain: bool = True) -> bytes:
    """The owned cave (CODE_SIZE bytes, int3-padded): code, the style table and the texture names (UTF-16).

    ``extra`` = the materials the growth adds: K + N since b81 (the hair meshes, then helmet number set E);
    ``accept_captain=True`` (b81 W2) also accepts ``lo_body`` grown by +1 material (``CAPTAIN_patch``) and computes
    the hair material base from the retail scene counts (203 / 60) rather than ``count - extra``."""
    rows = rows_for(extra)
    from .nfl2k5_draft_ai import _Asm
    a = _Asm(code_va)
    table = code_va + TABLE_OFFSET
    a.b("0fb6430d")                  # movzx eax, byte [ebx+0x0D]     (hair style byte of the roster record)
    a.b("83e00f")                    # and eax, 0x0F
    a.j32("0f84", "retail")          # 0: retail (the Dreads bit decides)
    a.b("83f801")                    # cmp eax, 1
    a.j32("0f84", "dreads")          # 1: the retail dreads
    a.b("83f8" + f"{NONE_STYLE:02x}")  # cmp eax, NONE_STYLE
    a.j32("0f84", "done")            # 13: no hair model, whatever the Dreads bit says
    a.b("83f8" + f"{MAX_STYLE:02x}")  # cmp eax, MAX_STYLE
    a.j32("0f87", "retail")          # reserved styles behave like style 0
    a.b("8b4d08")                    # mov ecx, [ebp+8]               (model row)
    a.b("8b571c")                    # mov edx, [edi+0x1C]            (the instance's material count)
    a.b("85c9")                      # test ecx, ecx
    a.j8("75", "row2")
    if accept_captain:
        a.b("81fa" + struct.pack("<I", rows[0]).hex())       # cmp edx, lo_body grown count (213)
        a.j32("0f82", "done")                                # jb done
        a.b("81fa" + struct.pack("<I", rows[0] + 1).hex())   # cmp edx, lo_body + CAPTAIN_patch (214)
        a.j32("0f87", "done")                                # ja done
    else:
        a.b("81fa" + struct.pack("<I", rows[0]).hex())       # cmp edx, lo_body grown count
        a.j32("0f85", "done")
    a.j8("eb", "lookup")
    a.label("row2")
    a.b("83f902")                    # cmp ecx, 2 (hi_head; hi_body has no hair)
    a.j32("0f85", "done")
    a.b("81fa" + struct.pack("<I", rows[2]).hex())   # cmp edx, hi_head grown count
    a.j32("0f85", "done")
    a.label("lookup")
    a.b("50")                        # push eax                       (keep the style)
    a.b("8b14c5" + struct.pack("<I", table + 4).hex())   # mov edx, [eax*8 + table+4]  (texture name)
    a.b("52")                        # push edx
    a.b("ba" + struct.pack("<I", TXTR).hex())            # mov edx, 'TXTR'
    a.b("31c9")                      # xor ecx, ecx                   (every resident container: global.iff)
    a.call(FIND_RESOURCE)            # eax = texture handle (pops the name)
    a.b("59")                        # pop ecx                        (the style)
    a.b("85c0")                      # test eax, eax
    a.j32("0f84", "done")
    a.b("50")                        # push eax                       (texture handle)
    a.b("0fb604cd" + struct.pack("<I", table).hex())     # movzx eax, byte [ecx*8 + table]  (mesh slot)
    if accept_captain:
        a.b("837d0800")              # cmp dword [ebp+8], 0           (row 0 = lo_body -> base 203; row 2 = hi_head -> base 60)
        a.j8("75", "base_hi")
        a.b("b9" + struct.pack("<I", RETAIL[LO]["materials"]).hex())
        a.j8("eb", "bind_mat")
        a.label("base_hi")
        a.b("b9" + struct.pack("<I", RETAIL[HI]["materials"]).hex())
        a.label("bind_mat")
    else:
        a.b("8b4f1c")                # mov ecx, [edi+0x1C]
        a.b("83e9" + f"{extra:02x}") # sub ecx, K + N (the hair materials come first, then set E)
    a.b("01c8")                      # add eax, ecx                   (material index of HAIR_<mesh>)
    a.b("8bcf")                      # mov ecx, edi
    a.call(SET_DREADS_TEXTURE)       # show it with the texture (pops the handle)
    a.j32("e9", "done")
    a.label("retail")
    a.b("f6431801")                  # test byte [ebx+0x18], 1        (the Dreads bit)
    a.j32("0f84", "done")
    a.label("dreads")
    a.items.append(DREADS_BLOCK)     # the retail block, unchanged
    a.call(SET_DREADS_TEXTURE)
    a.label("done")
    a.jmp_abs(HOOK_END)
    code = bytearray(a.assemble())
    require(len(code) <= TABLE_OFFSET, "the hair styles cave outgrew its code budget")
    code += b"\xcc" * (TABLE_OFFSET - len(code))
    names = bytearray()
    pointers = {}
    for key in TEXTURES:
        pointers[key] = code_va + NAMES_OFFSET + len(names)
        names += (texture_name(key) + "\0").encode("utf-16le")
    table_bytes = bytearray(8 * (MAX_STYLE + 1))
    for style in STYLES:
        struct.pack_into("<B3xI", table_bytes, 8 * style.index, MESHES.index(style.mesh), pointers[style.texture])
    code += table_bytes
    require(len(code) == NAMES_OFFSET, "style table misplaced")
    code += names
    require(len(code) <= CODE_SIZE, "the hair styles names outgrew the owner")
    return bytes(code).ljust(CODE_SIZE, b"\xcc")


def sites(code_va: int) -> list[tuple[str, int, bytes, bytes]]:
    after = b"\xe9" + struct.pack("<i", code_va - (HOOK_VA + 5))
    return [("dreads_block", HOOK_VA, HOOK_RETAIL, after.ljust(len(HOOK_RETAIL), b"\x90"))]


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
    require(len(rows) == 1 and rows[0]["kind"] == "code" and rows[0]["size"] == CODE_SIZE, "foreign hair styles allocation")
    return rows[0]


def _xbe_state(payload: bytes) -> tuple[str, dict | None]:
    from . import nfl2k5_rdata_sites as rdata
    from .nfl2k5_cave_oracle import XbeImage
    space = _space()
    require(space.status(payload) != "foreign", "foreign XBE geometry, owner seal or section digest")
    found = allocation(payload)
    if found is None:
        require(rdata.status(payload, sites(0x14DA000)) == "retail", "the dreads block changed without an allocation")
        return "retail", None
    image = XbeImage(payload)
    code = image.read(found["va"], CODE_SIZE)
    if code == b"\xcc" * CODE_SIZE:
        require(rdata.status(payload, sites(found["va"])) == "retail", "the dreads block changed with an empty owner")
        return "retail", found
    if code in (code_for(found["va"], K, accept_captain=False),
                code_for(found["va"], K + N, accept_captain=False)):
        require(rdata.status(payload, sites(found["va"])) == "applied", "mixed hair styles hook")
        return "previous", found
    require(code == code_for(found["va"]), "foreign hair styles code")
    require(rdata.status(payload, sites(found["va"])) == "applied", "mixed hair styles hook")
    return "applied", found


def status(payload: bytes) -> str:
    """retail / applied / previous (the b775-b80 cave, before set E) / foreign for default.xbe."""
    try:
        return _xbe_state(payload)[0]
    except (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError):
        return "foreign"


def reservations(payload: bytes) -> list[dict]:
    rows = [r for r in _space().reservations(payload) if r["owner"] == OWNER]
    found = allocation(payload)
    edits = sites(found["va"] if found else 0x14DA000)
    return rows + [dict(owner=OWNER, start=hex(va), end=hex(va + len(before)), size=len(before),
                        basis="pinned live " + label + "; not a cave") for label, va, before, _after in edits]


def apply(payload: bytes) -> tuple[bytes, Mapping[str, object]]:
    """Install the owner (a late allocator owner, after every other) and the hook. Idempotent."""
    from . import nfl2k5_rdata_sites as rdata
    space = _space()
    state, found = _xbe_state(payload)
    common = {"owner": OWNER, "experimental": True, "owner_bytes": CODE_SIZE, "styles": len(STYLES)}
    if state == "applied":
        return payload, {**common, "already_applied": True, "changed_bytes": 0}
    before = payload
    if found is None:
        if space.status(payload) == "retail":
            payload, _ = space.apply(payload, REQUESTS, scaleout=True)
        else:
            payload, _ = space.extend_scaleout(payload, REQUESTS)
        found = allocation(payload)
    require(found is not None, "reserve the hair styles allocation first")
    previous = None
    if state == "previous":
        from .nfl2k5_cave_oracle import XbeImage
        cur = XbeImage(payload).read(found["va"], CODE_SIZE)
        for cand in (code_for(found["va"], K, accept_captain=False),
                     code_for(found["va"], K + N, accept_captain=False)):
            if cur == cand:
                previous = cand
                break
    installed, code_receipt = space.install_code(payload, OWNER, code_for(found["va"]), previous=previous)
    result, site_receipt = (rdata.apply(installed, sites(found["va"]), OWNER) if state != "previous"
                            else (installed, {"hook": "already in place"}))
    require(status(result) == "applied", "hair styles postcondition failed")
    changed = sum(a != b for a, b in zip(before, result)) + abs(len(result) - len(before))
    return result, {**common, **site_receipt, "already_applied": False, "code_install": code_receipt,
                    "code_va": hex(found["va"]), "changed_bytes": changed,
                    "before_sha256": sha(before), "after_sha256": sha(result)}


# ------------------------------------------------------------------------------------------------ disc image

OUTER_ID = 2397695725


def _archive():
    from . import nfl2k5_music_archive as archive
    return archive


def _outer3(disc) -> tuple[Any, bytes]:
    entry = disc.archive_entries[OUTER]
    require(entry.name_id == OUTER_ID and entry.size <= 8 * 1024 * 1024, "the common player collection changed")
    return entry, disc.read_entry_range(entry, 0, entry.size)


def image_status(path: Path | str) -> str:
    """retail / applied / foreign for the disc's outer 3 and default.xbe together."""
    archive = _archive()
    try:
        with archive.Disc(Path(path), descriptors=()) as disc:
            _entry, collection = _outer3(disc)
            x = disc.entries["default.xbe"]
            require(x.size <= 16 * archive.BLOCK, "oversized XBE")
            resources = collection_status(collection)
            xbe = status(disc.read(x.size, x.byte_offset))
    except (OSError, ValueError, KeyError, IndexError, struct.error):
        return "foreign"
    if resources == xbe:
        return resources
    return "partial" if {resources, xbe} <= {"retail", "applied", "previous"} else "foreign"


def resource_status(path: Path | str) -> str:
    archive = _archive()
    try:
        with archive.Disc(Path(path), descriptors=()) as disc:
            return collection_status(_outer3(disc)[1])
    except (OSError, ValueError, KeyError, IndexError, struct.error):
        return "foreign"


def apply_to_image(path: Path | str, *, progress: Callable[[str, int, int], None] | None = None) -> dict[str, Any]:
    """Build step (resources): grow outer 3 on a disposable output image. Pack 0 is rewritten at the end of the image
    through the shared growth writer (the path the Guardian overlay and the Anniversary packs use); the outer table's
    later entries move by the growth; nothing else changes. The executable hook is the separate owner (``apply``)."""
    from . import nfl2k5_resource_growth as growth
    from . import nfl2k5_depth_chart_storage as storage
    from . import platform_compat as io
    import os
    archive = _archive()
    say = progress or (lambda message, done, total: None)
    path = Path(path).resolve()
    say("Hair styles: player models and hair textures", 0, 1)
    with archive.Disc(path, descriptors=()) as disc:
        identity = archive.identity(path)
        entry, before = _outer3(disc)
        after, receipt = compile_collection(before)
        if receipt.get("status") == "already_applied":
            say("Hair styles: already in place", 1, 1)
            return {"label": LABEL, "status": "already_applied", "evidence": EVIDENCE, "image_growth": 0}
        p = disc.pack_extents["0"]
        read_pack = lambda n, at: disc.read(n, p.byte_offset + at)  # noqa: E731
        plan = growth.plan_pack0(read_pack, p.size, OUTER, OUTER_ID, after, padding_bytes=(0, 0x9F))
        require(plan.start == entry.virtual_offset, "the common collection is not in pack 0")
        old_size = disc.image_size
        node = disc.nodes["0"][0]
        old_node = struct.pack("<II", p.sector, p.size)
        require(archive.identity(path) == identity, "the image changed during the hair styles preflight")
        with path.open("r+b") as writer:
            fd = writer.fileno()
            try:
                offset = archive.align_up(old_size)
                if offset > old_size:
                    require(io.pwrite(fd, bytes(offset - old_size), old_size) == offset - old_size, "short write")
                transport = growth.write_pack0(fd, read_pack, plan, offset)
                new_node = struct.pack("<II", (offset - p.base_offset) // 2048, plan.size_after)
                require(io.pwrite(fd, new_node, node) == 8, "short node write")
                os.fsync(fd)
            except Exception:
                io.pwrite(fd, old_node, node)
                os.ftruncate(fd, old_size)
                os.fsync(fd)
                raise
            image_growth = os.fstat(fd).st_size - old_size
    require(resource_status(path) == "applied", "hair styles: the image read-back is not applied")
    say("Hair styles: done", 1, 1)
    receipt.update(label=LABEL, evidence=EVIDENCE, runtime_witnessed=False, pack_transport=transport,
                   image_growth=image_growth)
    return receipt


# ------------------------------------------------------------------------------------------------ 2026 assignments

ASSIGNMENTS_PATH = ROOT / "data" / "nfl2k5_hair_styles_2026_roster_edits.json"
ASSIGNMENT_FLOOR = 0.9      # the main roster must hold at least this share of the listed players by name


def load_assignments(path: Path | None = None) -> list[dict[str, Any]]:
    document = json.loads((ASSIGNMENTS_PATH if path is None else Path(path)).read_text(encoding="utf-8"))
    require(document.get("schema") == "2k5_mod_studio_roster_edits/v1", "foreign hair assignments")
    rows = document["edits"]
    require(all(set(r["fields"]) == {"hair_style"} and 0 <= int(r["fields"]["hair_style"]) <= 15 for r in rows),
            "a hair assignment sets something other than hair_style")
    return rows


def _surname(text: str) -> str:
    return str(text).replace(".", "").split()[0].casefold() if str(text).strip() else ""


def plan_assignments(document, rows: Sequence[Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """Which listed 2026 players the roster document holds (same pool, index and surname), and the byte each one
    gets. A player whose hair style is already set to something else (the user's own choice) is left alone."""
    rows = load_assignments() if rows is None else rows
    players = {(p.pool, p.index): p for p in document.players}
    writes, missing, kept = [], [], []
    for row in rows:
        player = players.get((row["pool"], int(row["index"])))
        if player is None or _surname(player.last) != _surname(row["last"]):
            missing.append(f"{row['first']} {row['last']}")
            continue
        style = int(row["fields"]["hair_style"])
        current = player.record.get("hair_style")
        if current not in (0, style):
            kept.append(f"{row['first']} {row['last']}")
            continue
        writes.append((player.offset + 0x0D, style, f"{row['first']} {row['last']}"))
    matched = len(writes) + len(kept)
    return {"writes": writes, "missing": missing, "kept": kept, "matched": matched, "listed": len(rows),
            "league": matched >= ASSIGNMENT_FLOOR * len(rows)}


def apply_assignments(path: Path | str) -> dict[str, Any]:
    """Write the 2026 hair styles into the image's main roster (record +0x0D bits 0-3 only), when the roster is the
    2026 league one; any other roster (retail, a user's own league) is left untouched and the receipt says so."""
    from . import nfl2k5_roster_records as rr
    with rr._outer_image()(str(path), writable=True) as archive:
        entry = rr._entry(archive)
        resource = archive.read(entry.virtual_offset, entry.size)
        document = rr.RosterDocument(resource[rr.RESOURCE_HEADER_SIZE:], base=0, source="image",
                                     resource_header=resource[:rr.RESOURCE_HEADER_SIZE])
        plan = plan_assignments(document)
        receipt = {k: plan[k] if not isinstance(plan[k], list) else len(plan[k]) for k in plan if k != "writes"}
        if not plan["league"]:
            receipt.update(status="skipped", reason="the main roster is not the 2026 league roster these players "
                           "were assigned on; hair styles stay 0 (set them in the Players page)")
            return receipt
        base = entry.virtual_offset + rr.RESOURCE_HEADER_SIZE
        written = 0
        for offset, style, _name in plan["writes"]:
            old = resource[rr.RESOURCE_HEADER_SIZE + offset]
            new = (old & 0xF0) | style
            if new != old:
                require(archive.write(base + offset, bytes([new])) == 1, "short hair style write")
                written += 1
        after = archive.read(entry.virtual_offset, entry.size)
        changed = [i for i in range(len(after)) if after[i] != resource[i]]
        require(all((i - rr.RESOURCE_HEADER_SIZE - 0x0D) in {p.offset for p in document.players} for i in changed),
                "a hair style write touched a byte other than record +0x0D")
    receipt.update(status="applied", written=written, writes=len(plan["writes"]))
    return receipt


def main_roster(path: Path | str) -> bytes:
    """Read only: the image's main roster resource (header included)."""
    from . import nfl2k5_roster_records as rr
    with rr._outer_image()(str(path), writable=False) as archive:
        entry = rr._entry(archive)
        return archive.read(entry.virtual_offset, entry.size)


def roster_status(path: Path | str, resource: bytes | None = None) -> dict[str, Any]:
    """Read only: how many of the tracked 2026 assignments the image's main roster carries (record +0x0D bits 0-3)."""
    from . import nfl2k5_roster_records as rr
    resource = main_roster(path) if resource is None else resource
    document = rr.RosterDocument(resource[rr.RESOURCE_HEADER_SIZE:], base=0, source="image",
                                 resource_header=resource[:rr.RESOURCE_HEADER_SIZE])
    plan = plan_assignments(document)
    carried = [name for offset, style, name in plan["writes"]
               if resource[rr.RESOURCE_HEADER_SIZE + offset] & 0x0F == style]
    lost = [name for offset, style, name in plan["writes"]
            if resource[rr.RESOURCE_HEADER_SIZE + offset] & 0x0F != style]
    return {"league": plan["league"], "listed": plan["listed"], "carried": len(carried), "lost": lost}


def verify_final(path: Path | str, roster_receipt: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """b778-hr3 publication gate: the finished image still carries the grown player scenes, the nine hair textures,
    the executable owner and its hook, and (when the build step wrote them) every 2026 hair assignment.

    Raises HairStylesError naming what is missing, so a later step can never drop the hair silently."""
    state = image_status(path)
    require(state == "applied", f"hair styles did not survive the final passes (the image reads {state!r})")
    result: dict[str, Any] = {"status": state}
    if roster_receipt is not None and roster_receipt.get("status") == "applied":
        roster = roster_status(path)
        require(roster["league"] and not roster["lost"],
                "hair styles: the main roster lost the 2026 hair assignments after the hair step "
                f"({len(roster['lost'])} players, e.g. {', '.join(roster['lost'][:3])})")
        result["roster"] = {k: v for k, v in roster.items() if k != "lost"}
    return result


def main(argv: Sequence[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(prog="python3 -m mod_editor.core.nfl2k5_hair_styles", description=LABEL)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="retail / applied / partial / foreign for a disc image").add_argument("image")
    lab = sub.add_parser("apply-lab", help="lab only: add the hair styles to a disposable disc image copy")
    lab.add_argument("image")
    rp = sub.add_parser("record-pins", help="record the texture pins from a retail outer 3")
    rp.add_argument("outer3")
    args = parser.parse_args(argv)
    if args.command == "status":
        print(image_status(args.image))
        return 0
    if args.command == "apply-lab":
        receipt = apply_to_image(args.image, progress=lambda m, d, t: print(f"  {m}", flush=True))
        print(json.dumps({k: v for k, v in receipt.items() if k != "scenes"}, indent=1, default=str))
        return 0
    pins = record_pins(Path(args.outer3).read_bytes())
    PINS_PATH.write_text(json.dumps(pins, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print("PINS_OK", PINS_PATH)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
