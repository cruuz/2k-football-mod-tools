"""Per-player NFL Captain patches (b81 W2): chest decal geometry + outer-3 TXTRs + 0x8F5E6 XBE hook.

How it works:
* Retail NFL 2K5 shares a single ``jersey00`` texture across all 11 players on a team and has no per-player chest
  patch slot. Painting a ``C`` onto ``jersey00`` would put a captain patch on every player.
* Following the proven outer-3 scene-growth architecture of ``nfl2k5_hair_styles`` and ``nfl2k5_helmet_side_numbers``:
  1. Both torso player scenes — ``o3c114`` (``hi_body``, close-ups / pregame / replays / sidelines / Team Select)
     and ``o3c113`` (``lo_body``, broadcast gameplay view) — are grown by ONE hidden-by-default material
     ``CAPTAIN_patch`` and ONE 3x3 curved chest submesh (9 vertices, 2 triangle strips) placed on the player's
     upper-right chest (above ``NUMBER_L``, below the collar/shoulder seam), skinned to the exact chest bone
     selectors of ``UNIF_jersey``. Every self-relative pointer relocated by retail's scene loader ``0x45BC0`` is
     shifted with its target, and ``strip_scene`` restores the pre-growth scene byte-for-byte.
  2. Five 64x64 P8 ``TXTR`` resources (``captain_c_1`` .. ``captain_c_5``: 1-4 gold stars with silver-white 'C',
     plus the 5+ year all-gold 'C' + 4 gold stars) are appended to outer 3 (``global.iff``) using the retail
     ``dread`` chunk layout (~26 KB total, 128 MB standard edition only).
  3. Fixed page ``0x1545000`` (``s47art_captain_patch`` in ``nfl2k5_xbe_space.POST_SPAN_PAGES``) hooks the player
     builder at ``0x8F5E6`` (6 bytes, immediately after ``nfl2k5_hair_styles``'s ``0x8F5B9..0x8F5E5`` block, zero
     overlap). On ``lo_body`` (row 0) and ``hi_body`` (row 1) instances whose last material starts with ``L"CAPT"``,
     it checks:
     - First, an explicit per-player roster override in ROST ``[ebx + 0x0D]`` bits 4..7 (``1..5`` = force 1..5 year
       captain patch, ``15`` = force off, ``0`` = use the built-in 2026 captains table);
     - Otherwise, computes a case-insensitive 32-bit FNV-1a hash of the live UTF-16LE ``first_name + "|" +
       last_name`` pointers (``[ebx + 0x10]`` / ``[ebx + 0x14]``), folds the record's birth-date bits (``[ebx + 0x18]``
       masked with ``BIRTH_MASK``) into it as one more FNV step, and binary-searches the read-only sorted captain
       table in ``0x1545000`` (238 real 2026 NFL captains across all 32 teams).  The birth date is what tells two
       players of the same name apart (review of 12/3: a Browns linebacker named Justin Jefferson must not get the
       Vikings star's patch, and a free agent named Lamar Jackson must not get the Ravens star's gold C).
     - On a match, it looks up ``captain_c_<tier>`` via ``0x449E0`` and unhides/binds ``CAPTAIN_patch`` via retail's
       ``0x8E3F0``. Non-captains stay hidden because ``0x8F8EC -> 0x2E120`` resets every instance from the hidden
       template before each player build.
* The XBE page ``0x1545000`` is strictly read-only at runtime (zero writes to its own 4 KiB code page; all locals live
  on the stack) and uses only unsigned pointer/index comparisons (safe on Xbox ``0xD00xxxxx`` console stacks).
"""
from __future__ import annotations

import base64
import hashlib
import json
import struct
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

SCHEMA = "nfl2k5_captain_patch/v1"
GEOMETRY_SCHEMA = "nfl2k5_captain_patch/geometry/v1"
POINTERS_SCHEMA = "nfl2k5_captain_patch/pointer_fields/v1"
CAPTAINS_SCHEMA = "nfl2k5_captain_patch/captains/v2"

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
TEXTURE_NAMES = tuple(f"captain_c_{t}" for t in TEXTURE_TIERS)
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
NAME_PTRS_OFFSET = 0x1A0    # 5 dwords (20 B): pointers to UTF-16LE L"captain_c_1" .. L"captain_c_5"
NAMES_OFFSET = 0x1C0        # 5 * 24 B = 120 B (0x1C0..0x238)
COUNT_OFFSET = 0x240        # uint32 count of sorted captain key records
TABLE_OFFSET = 0x248        # count * 8 B: (uint32 key hash, uint32 tier) sorted ascending by key hash
# Which roster record is the captain: the key hash folds the player's birth date (month, day, year bits of the record
# at +0x19..+0x1B) into the name hash.  A record carries no team field, and years_pro / position / jersey change during
# a franchise; the birth date never does.  Two namesakes (a Browns linebacker and the Vikings star both named Justin
# Jefferson) therefore never share a key.
BIRTH_OFFSET = 0x18         # dword at record +0x18; only the birth bits of it are used
BIRTH_MASK = 0x0FFFF000     # +0x19 high nibble (month), +0x1A (day + year bits 0-2), +0x1B low nibble (year bits 3-6)
FNV_PRIME = 0x01000193
MAX_CAPTAINS = (CODE_SIZE - TABLE_OFFSET) // 8  # 439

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


def load_captains(path: Path | None = None) -> list[tuple[int, int]]:
    """Sorted list of ``(key_hash, tier)`` pairs for the XBE lookup table (key = name + birth date)."""
    doc = _load_json(CAPTAINS_PATH if path is None else Path(path), CAPTAINS_SCHEMA)
    rows = []
    for item in doc["captains"]:
        birth = int(str(item["birth"]), 0)
        require(birth & ~BIRTH_MASK == 0 and birth != 0, f"invalid birth bits for captain {item}")
        h = name_hash(item["first"], item["last"], birth)
        tier = int(item["tier"])
        require(1 <= tier <= 5, f"invalid captain tier {tier} for {item}")
        rows.append((h, tier))
    rows.sort(key=lambda r: r[0])
    require(len(rows) <= MAX_CAPTAINS, f"too many captains ({len(rows)} > {MAX_CAPTAINS})")
    require(len({h for h, _t in rows}) == len(rows), "duplicate captain name hash")
    return rows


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

def compile_texture(tier: int, template_span: bytes, rgba: bytes | None = None) -> bytes:
    """Compile a raw uncompressed 64x64 P8 TXTR resource named ``captain_c_<tier>`` from retail's ``dread`` template."""
    tx = models._tools_module("nfl_txtr")
    rgba = art_rgba(tier) if rgba is None else rgba
    require(len(rgba) == 64 * 64 * 4, "captain patch art must be 64x64 RGBA")
    chunk = tx.parse_chunks(bytes(template_span), allow_trailing=True)[0]
    decoded, _ = tx.decode_chunk(bytes(template_span), chunk)
    tinfo = tx.parse_texture(decoded, chunk)
    require(tinfo.format_name == "P8" and (tinfo.width, tinfo.height) == (64, 64)
            and tinfo.mip_levels == 1 and chunk.system_bytes == 128 and chunk.video_bytes == 5120,
            "captain patch template must be 64x64 single-mip P8")
    name = f"captain_c_{tier}"
    raw_name = (name + "\0").encode("utf-16le")
    desc_at = (32 + len(raw_name) + 3) & ~3
    require(desc_at + 20 <= 128, f"{name}: name too long for 128-byte header")
    system = bytearray(decoded[:128])
    head = bytes(decoded[tinfo.descriptor_offset:tinfo.descriptor_offset + 20])
    system[32:128] = bytes(96)
    system[32:32 + len(raw_name)] = raw_name
    system[desc_at:desc_at + 20] = head
    struct.pack_into("<i", system, 0x10, 32 - 0x10 + 1)
    struct.pack_into("<i", system, 0x14, desc_at - 0x14 + 1)

    colours = sorted({rgba[i:i + 4] for i in range(0, len(rgba), 4)})
    require(len(colours) <= 256, f"{name}: {len(colours)} colours > 256")
    idx_of = {c: i for i, c in enumerate(colours)}
    palette = bytearray(1024)
    for i, (r, g, b, a) in enumerate(colours):
        palette[4 * i:4 * i + 4] = bytes((b, g, r, a))
    pixels = bytes(idx_of[rgba[i:i + 4]] for i in range(0, len(rgba), 4))
    body = bytes(system) + tx.swizzle_2d(pixels, 64, 64, 1) + bytes(palette)
    raw = struct.pack("<4s7I", b"TXTR", len(body), 128, len(body) - 128, 0, 0, 0, 0) + body
    chk = tx.parse_chunks(raw)[0]
    out, _ = tx.decode_chunk(raw, chk)
    info = tx.parse_texture(out, chk)
    require(info.name == name and info.format_name == "P8" and (info.width, info.height) == (64, 64)
            and tx.texture_to_rgba(out, chk, info) == bytes(rgba), f"{name}: TXTR read-back failed")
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


def has_captain_collection(payload: bytes) -> bool:
    """Fast check: does outer 3 carry captain_c_* textures or CAPTAIN_patch on o3c114/o3c113?"""
    try:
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
    """Remove captain_c_1..5 TXTRs and strip CAPTAIN_patch from o3c114 & o3c113 (used by hair_styles commutation)."""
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
            for tier in TEXTURE_TIERS:
                if tex[f"captain_c_{tier}"][1] != compile_texture(tier, template):
                    return "foreign"
            return "applied"
        return "foreign"
    except Exception:
        return "foreign"


def compile_collection(payload: bytes) -> tuple[bytes, dict[str, Any]]:
    """Grow o3c114 (hi_body) + o3c113 (lo_body) and append captain_c_1..5 TXTRs to outer 3."""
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
    for tier in TEXTURE_TIERS:
        raw = compile_texture(tier, template)
        out += raw
        receipt["textures"].append({"name": f"captain_c_{tier}", "bytes": len(raw), "sha256": sha(raw)})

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


def code_for(code_va: int = PAGE_VA, captains: Sequence[tuple[int, int]] | None = None) -> bytes:
    """Assemble the 4 KB page at ``0x1545000``: strictly read-only at runtime (ZERO self-writes),
    unsigned pointer/hash comparisons (Xbox 0xD00xxxxx stack safe)."""
    require(code_va % CODE_SIZE == 0, "captain patch page must be page-aligned")
    rows = load_captains() if captains is None else sorted(captains, key=lambda r: r[0])
    require(len(rows) <= MAX_CAPTAINS, "too many captains for fixed page")
    require(len({h for h, _t in rows}) == len(rows), "duplicate captain hash")

    names_blob = bytearray()
    name_ptrs = []
    for tname in TEXTURE_NAMES:
        name_ptrs.append(code_va + NAMES_OFFSET + len(names_blob))
        names_blob += (tname + "\0").encode("utf-16le")
        if len(names_blob) % 4:
            names_blob += bytes(4 - (len(names_blob) % 4))
    ptr_blob = struct.pack(f"<{len(name_ptrs)}I", *name_ptrs)
    count_blob = struct.pack("<I", len(rows))
    table_blob = b"".join(struct.pack("<II", h & 0xFFFFFFFF, t & 0xFFFFFFFF) for h, t in rows)

    name_ptrs_va = code_va + NAME_PTRS_OFFSET
    count_va = code_va + COUNT_OFFSET
    table_va = code_va + TABLE_OFFSET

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
    # Verify last material of instance edi is CAPTAIN_patch (name starts with L"CAPT")
    a.b("8b4f1c")                                  # mov ecx, [edi+0x1c] (material_count)
    a.b("85c9")                                    # test ecx, ecx
    a.j32("0f84", "done")
    a.b("49")                                      # dec ecx (last_mat_idx)
    a.b("8b5720")                                  # mov edx, [edi+0x20] (materials ptr)
    a.b("85d2")                                    # test edx, edx
    a.j32("0f84", "done")
    a.b("89c8")                                    # mov eax, ecx
    a.b("c1e007")                                  # shl eax, 7 (0x80 stride)
    a.b("01d0")                                    # add eax, edx
    a.b("8b00")                                    # mov eax, [eax] (UTF-16 name ptr)
    a.b("85c0")                                    # test eax, eax
    a.j32("0f84", "done")
    a.b("813843004100")                            # cmp dword [eax], 0x00410043 (L"CA")
    a.j32("0f85", "done")
    a.b("81780450005400")                          # cmp dword [eax+4], 0x00540050 (L"PT")
    a.j32("0f85", "done")
    a.b("89ce")                                    # mov esi, ecx (save last_mat_idx in esi)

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
    a.b("8b15" + _imm(count_va))                   # mov edx, [count_va] (hi = count)
    a.label("bs_loop")
    a.b("39d1")                                    # cmp ecx, edx
    a.j8("73", "done")                             # jae done (unsigned lo >= hi -> not a captain)
    a.b("8d1c11")                                  # lea ebx, [ecx + edx]
    a.b("d1eb")                                    # shr ebx, 1 (mid)
    a.b("3b04dd" + _imm(table_va))                 # cmp eax, [ebx*8 + table_va]
    a.j8("74", "bs_hit")
    a.j8("72", "bs_lo")                            # jb bs_lo (unsigned target < table[mid])
    a.b("8d4b01")                                  # lea ecx, [ebx + 1]
    a.j8("eb", "bs_loop")
    a.label("bs_lo")
    a.b("89da")                                    # mov edx, ebx
    a.j8("eb", "bs_loop")
    a.label("bs_hit")
    a.b("8b04dd" + _imm(table_va + 4))             # mov eax, [ebx*8 + table_va + 4] (tier 1..5)
    a.b("85c0")
    a.j8("74", "done")
    a.b("83f805")
    a.j8("77", "done")

    # Bind captain_c_<tier> TXTR to CAPTAIN_patch material (index in esi, SCNE inst in edi)
    a.label("have_tier")
    a.b("48")                                      # dec eax (0..4)
    a.b("8b1485" + _imm(name_ptrs_va))             # mov edx, [eax*4 + name_ptrs_va]
    a.b("52")                                      # push utf16 texture name
    a.b("ba" + _imm(TXTR_TAG))                     # mov edx, 'TXTR'
    a.b("31c9")                                    # xor ecx, ecx
    a.call(FIND_RESOURCE_VA)                       # eax = TXTR* or 0 (callee cleans 4 B)
    a.b("85c0")
    a.j8("74", "done")
    a.b("50")                                      # push TXTR*
    a.b("89f0")                                    # mov eax, esi (last_mat_idx)
    a.b("89f9")                                    # mov ecx, edi (SCNE inst)
    a.call(SET_TEXTURE_VA)                         # unhide & bind texture (callee cleans 4 B)

    a.label("done")
    a.b("619d")                                    # popad; popfd
    a.b(HOOK_RETAIL.hex())                         # displaced: mov ecx, [ebp+0x10]; mov eax, [ebx+0x1c]
    a.jmp_abs(RESUME_VA)

    body = a.assemble()
    require(len(body) <= NAME_PTRS_OFFSET, f"captain patch cave {len(body)} B > {NAME_PTRS_OFFSET}")
    require(NAME_PTRS_OFFSET + len(ptr_blob) <= NAMES_OFFSET, "name ptrs overflow names offset")
    require(NAMES_OFFSET + len(names_blob) <= COUNT_OFFSET, "names overflow count offset")
    require(TABLE_OFFSET + len(table_blob) <= CODE_SIZE, "captain table overflows 4 KB page")

    page = bytearray(b"\xcc" * CODE_SIZE)
    page[0:len(body)] = body
    page[NAME_PTRS_OFFSET:NAME_PTRS_OFFSET + len(ptr_blob)] = ptr_blob
    page[NAMES_OFFSET:NAMES_OFFSET + len(names_blob)] = names_blob
    page[COUNT_OFFSET:COUNT_OFFSET + 4] = count_blob
    page[TABLE_OFFSET:TABLE_OFFSET + len(table_blob)] = table_blob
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
    for va, size, digest in GUARDS:
        blob = bytearray(image.read(va, size))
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
