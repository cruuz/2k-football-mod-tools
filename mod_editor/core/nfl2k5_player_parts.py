"""Shared way to add pieces to the three player scenes (b81): one growth, one place that moves the pointers.

The player scenes are ``lo_body`` (outer 3 chunk 113), ``hi_body`` (114) and ``hi_head`` (115). Three owners already
write them, in this fixed order:

1. the retail scene, with Modern helmets written in place (``nfl2k5_modern_helmets``);
2. hair and helmet number set E (``nfl2k5_hair_styles``), always directly after retail, so its material numbers never
   move;
3. the captain patch (``nfl2k5_captain_patch``);
4. **the pieces of this module**, all in one step: hair first (its cave counts on that), then equipment, then helmets, then the
   Super Bowl patches (``OWNERS``).

A piece is a new material (hidden until a code cave shows it) and one submesh with its own vertices, appended after
everything that is there. Nothing existing is replaced. The growth writes its own list of insertions at the very end of
the scene, so ``strip_pieces`` gives back the exact earlier bytes without any owner's data files. Every reader of
steps 1 to 3 strips the pieces first.

With the pieces go the straight number decals of the two bodies (b82, ``nfl2k5_number_kerning.straight_decals``: texture
coordinates only, same size): they are written last and taken off first, so steps 1 to 3 always see the game's own points.

A code cave must find its material BY NAME (``emit_find_material``): never by a total count, and never by being last.
``0xFF`` is the game's "no material" value, so a scene may not grow past ``MAX_MATERIALS``.
"""
from __future__ import annotations

import json
import struct
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from . import nfl2k5_hair_styles as hair
from . import nfl2k5_models as models
from . import nfl2k5_number_kerning as numbers

ROOT = Path(__file__).resolve().parents[2]
CENSUS_PATH = ROOT / "data" / "nfl2k5_player_parts" / "census.json"
CENSUS_SCHEMA = "nfl2k5_player_parts/census/v1"

LO_BODY, HI_BODY, HI_HEAD = "o3c113", "o3c114", "o3c115"
KEYS = (LO_BODY, HI_BODY, HI_HEAD)
#: fixed order of the owners inside step 4
OWNERS = ("hair", "equipment", "helmets", "super_bowl")
MAX_MATERIALS = 0xFF                 # material numbers 0..0xFE; 0xFF means "none" in the game's tables
MAX_VERTICES = 0xFFFE
MATERIAL_SIZE = SUBMESH_SIZE = 0x80
NAME_FIELD, FLAGS_FIELD, LINK_FIELD = 0x00, 0x08, 0x1C       # material record: name, flags (bit 0 = hidden), next pass
COMMAND_FIELD, WORDS_FIELD = 0x78, 0x7C                      # submesh record: push words, their count
MAGIC = b"2K5PARTS"
FOOTER = struct.Struct("<8sII")      # magic, version, bytes of the whole list (padded, footer included)
VERSION = 1


class PlayerPartsError(ValueError):
    pass


def require(condition: object, message: str) -> None:
    if not condition:
        raise PlayerPartsError(message)


@dataclass(frozen=True)
class Piece:
    """One added material and (when ``strips`` is not empty) one submesh that draws it.

    ``records``: the vertices, interleaved in stream order (10 + 6 bytes in hi_head, 10 + 6 + 8 in the bodies).
    ``strips``: triangle strips of indices local to the piece; each becomes its own batch.
    ``like``: the material whose record is copied; ``like_submesh`` the one whose submesh record (skin palette) is
    copied (default: the same). ``palette``: extra (slot, palette entry, [[joint, weight], ...]) rows, checked against
    the scene. ``link``: the name of the material drawn as the next pass (an added or an existing one). ``words``:
    32-bit values written into the material record ({offset: value}). ``hidden``: start hidden (the normal case).
    ``shape``: how the piece's points move with a body shape ({``jersey_gut_big``: 10 bytes per point}); a piece that
    lies on cloth needs it, or the cloth of a heavy player grows over it."""
    owner: str
    material: str
    like: str
    records: bytes = b""
    strips: tuple[tuple[int, ...], ...] = ()
    like_submesh: str | None = None
    palette: tuple = ()
    link: str | None = None
    words: Mapping[int, int] = field(default_factory=dict)
    hidden: bool = True
    shape: Mapping[str, bytes] = field(default_factory=dict)


# ------------------------------------------------------------------------------------------------ pointer census

@lru_cache(maxsize=2)
def _census(path: str = str(CENSUS_PATH)) -> dict[str, Any]:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    require(document.get("schema") == CENSUS_SCHEMA, "the player scene census has another schema")
    return document["scenes"]


def pointer_fields(key: str, decoded: bytes, lay: hair.Layout | None = None) -> list[int]:
    """Every self-relative pointer the game's scene loader relocates, for a scene of any growth.

    The loader's fields (pinned by running it, see the hair and captain owners) are the material names and next
    passes, the submesh commands, and a fixed set outside those two tables. The tables are read from the scene itself;
    the fixed set moves with the table growth before it, and the last region (after the vertices) with the shape's own
    pointer into it."""
    d = bytes(decoded)
    lay = hair.layout(key, d) if lay is None else lay
    c = _census()[key]
    grown_m = MATERIAL_SIZE * (lay.material_count - c["material_count"])
    require(grown_m >= 0 and lay.submesh_count >= c["submesh_count"], f"{key}: the scene has fewer parts than retail")
    require(lay.materials == c["materials"] and lay.submeshes == c["submeshes"] + grown_m,
            f"{key}: the player scene's tables are not where the retail order puts them")
    grown_s = grown_m + SUBMESH_SIZE * (lay.submesh_count - c["submesh_count"])
    tail_at = hair._rel(d, lay.shape + c["tail_pointer"])
    require(tail_at is not None, f"{key}: no tail table")
    shifts = {"head": 0, "middle": grown_m, "after_submeshes": grown_s, "tail": tail_at - c["tail_target"]}
    out = [f + shifts[region] for region, fields in c["fields"].items() for f in fields]
    for i in range(lay.material_count):
        at = lay.materials + MATERIAL_SIZE * i
        for sub in (NAME_FIELD, LINK_FIELD):
            if struct.unpack_from("<I", d, at + sub)[0]:
                out.append(at + sub)
    for i in range(lay.submesh_count):
        out.append(lay.submeshes + SUBMESH_SIZE * i + COMMAND_FIELD)
    for f in out:
        t = hair._rel(d, f)
        require(t is not None and 0 <= t <= len(d), f"{key}: pointer field {f:#x} does not resolve")
    require(len(set(out)) == len(out), f"{key}: a pointer field appears twice")
    return sorted(out)


# ------------------------------------------------------------------------------------------------ the list in the scene

def _read_list(decoded: bytes) -> dict[str, Any] | None:
    d = bytes(decoded)
    if len(d) < FOOTER.size or d[-FOOTER.size:-FOOTER.size + 8] != MAGIC:
        return None
    _magic, version, size = FOOTER.unpack_from(d, len(d) - FOOTER.size)
    require(version == VERSION and FOOTER.size < size <= len(d) and size % hair.INSERT_ALIGN == 0,
            "the list of added player pieces is damaged")
    start = len(d) - size
    count, materials, submeshes, vertices, textures, base_size = struct.unpack_from("<6I", d, start)
    require(24 + 8 * count + FOOTER.size <= size, "the list of added player pieces is damaged")
    rows = [struct.unpack_from("<II", d, start + 24 + 8 * i) for i in range(count)]
    return dict(size=size, materials=materials, submeshes=submeshes, vertices=vertices, textures=textures,
                base_size=base_size, inserts=rows)


def has_pieces(decoded: bytes) -> bool:
    return _read_list(decoded) is not None


def added_materials(key: str, decoded: bytes) -> list[str]:
    """The names of the pieces a scene carries, in order."""
    listing = _read_list(decoded)
    if listing is None:
        return []
    lay = hair.layout(key, decoded)
    return [lay.names[i] for i in range(listing["materials"], lay.material_count)]


# ------------------------------------------------------------------------------------------------ growth

def _by_name(lay: hair.Layout, name: str) -> int:
    """A material by name. Several can share one (a base and its extra passes): the one a submesh draws is meant,
    and ``NAME#2`` is the third of them in table order."""
    base, _hash, nth = name.partition("#")
    found = [i for i, n in lay.names.items() if n == base]
    if nth:
        require(nth.isdigit() and int(nth) < len(found), f"{lay.key}: there is no {name}")
        return found[int(nth)]
    if len(found) > 1:
        drawn = {r["material"] for r in lay.submesh_rows}
        found = [i for i in found if i in drawn]
    require(len(found) == 1, f"{lay.key}: {name} is not one material")
    return found[0]


def _submesh_template(lay: hair.Layout, d: bytes, name: str) -> bytes:
    rows = [r for r in lay.submesh_rows if r["name"] == name]
    require(rows, f"{lay.key}: {name} has no submesh to copy")
    return d[rows[0]["record"]:rows[0]["record"] + SUBMESH_SIZE]


def _with_palette(key: str, lay: hair.Layout, d: bytes, template: bytes, rows: Sequence) -> bytes:
    if not rows:
        return template
    rec = bytearray(template)
    first, last = struct.unpack_from("<HH", rec, 4)
    for slot, entry in hair._extra_palette(key, lay, d, {"palette": rows}):
        require(0 <= slot < models.PALETTE_SLOTS, f"{key}: palette slot {slot} out of range")
        current = struct.unpack_from("<H", rec, 8 + 2 * slot)[0]
        require(current in (0x7F7F, entry), f"{key}: palette slot {slot} is taken")
        struct.pack_into("<H", rec, 8 + 2 * slot, entry)
        first, last = min(first, slot), max(last, slot)
    struct.pack_into("<HH", rec, 4, first, last)
    return bytes(rec)


def _bone_list(rec: bytes) -> bytes:
    """What the game uploads for a submesh: the first and last slot and the entries between them."""
    first, last = struct.unpack_from("<HH", rec, 4)
    return bytes(rec[4:8]) + bytes(rec[8 + 2 * first:10 + 2 * last])


class _ListNumbers:
    """The word at +2 of a submesh numbers its bone list. The game does not send a list whose number is the one it
    sent last (0x24731), and uses the number for nothing else. So a list with an added slot needs its own number:
    under the copied one, a piece drawn right after its template would hang on whatever bone was in that slot."""

    def __init__(self, lay: hair.Layout, d: bytes):
        records = [d[r["record"]:r["record"] + SUBMESH_SIZE] for r in lay.submesh_rows]
        self.next = max(struct.unpack_from("<H", rec, 2)[0] for rec in records) + 1
        self.own: dict[bytes, int] = {}

    def apply(self, template: bytes, record: bytes) -> bytes:
        bones = _bone_list(record)
        if bones == _bone_list(template):
            return record
        if bones not in self.own:
            self.own[bones] = self.next
            self.next += 1
        require(self.own[bones] < 0xFFFF, "no free bone list number")
        return record[:2] + struct.pack("<H", self.own[bones]) + record[4:]


def ordered(pieces: Iterable[Piece]) -> list[Piece]:
    """The pieces in the fixed owner order; inside one owner they keep their own order."""
    rows = list(pieces)
    require(all(p.owner in OWNERS for p in rows), "a player piece has an unknown owner")
    names = [p.material for p in rows]
    require(len(set(names)) == len(names), "two player pieces share a name")
    return sorted(rows, key=lambda p: OWNERS.index(p.owner))


def add_pieces(key: str, decoded: bytes, pieces: Iterable[Piece], *, textures: int = 0) -> tuple[bytes, dict[str, Any]]:
    """The scene with the pieces added. ``textures`` = how many resources the same step appends to outer 3 (kept in
    the scene's list so ``strip_collection`` can take them off again)."""
    from .nfl2k5_modern_helmets import encode_strip
    require(key in KEYS, f"{key} is not a player scene")
    d = bytes(decoded)
    require(not has_pieces(d), f"{key}: the scene already carries player pieces; strip them first")
    rows = ordered(pieces)
    require(rows, f"{key}: no pieces to add")
    lay = hair.layout(key, d)
    fields = pointer_fields(key, d, lay)
    targets = {f: hair._rel(d, f) for f in fields}
    record_size = sum(stride for _o, stride in lay.streams)
    require(lay.material_count + len(rows) <= MAX_MATERIALS, f"{key}: more than {MAX_MATERIALS} materials")
    require(not {p.material for p in rows} & set(lay.names.values()), f"{key}: a piece reuses an existing name")
    added = {p.material: lay.material_count + i for i, p in enumerate(rows)}

    streams = [bytearray() for _ in lay.streams]
    words: list[int] = []
    names = bytearray()
    plan_rows: list[dict[str, Any]] = []
    vertex = lay.vertex_count
    numbers = _ListNumbers(lay, d)
    runs: dict[str, list[bytes]] = {}
    for i, p in enumerate(rows):
        source = _by_name(lay, p.like)
        material = bytearray(d[lay.materials + MATERIAL_SIZE * source:lay.materials + MATERIAL_SIZE * (source + 1)])
        for at, value in p.words.items():
            require(at % 4 == 0 and 4 <= at < MATERIAL_SIZE and at not in (NAME_FIELD, LINK_FIELD),
                    f"{p.material}: material word {at:#x} cannot be set")
            struct.pack_into("<I", material, at, value & 0xFFFFFFFF)
        flags = struct.unpack_from("<I", material, FLAGS_FIELD)[0]
        struct.pack_into("<I", material, FLAGS_FIELD, flags | 1 if p.hidden else flags & ~1)
        row = dict(material=p.material, owner=p.owner, record=material, name_at=len(names), link=p.link, vertices=0,
                   words=0)
        names += (p.material + "\0").encode("utf-16le")
        if p.link is not None:
            row["link"] = added[p.link] if p.link in added else _by_name(lay, p.link)
        require(bool(p.strips) == bool(p.records), f"{p.material}: a piece needs both vertices and strips, or neither")
        if p.strips:
            require(len(p.records) % record_size == 0, f"{p.material}: vertex records are not whole")
            count = len(p.records) // record_size
            require(all(len(s) >= 3 and 0 <= min(s) and max(s) < count for s in p.strips),
                    f"{p.material}: strip index out of range")
            require(vertex + count <= MAX_VERTICES, f"{key}: too many vertices")
            own: list[int] = []
            for s in p.strips:
                own += encode_strip([vertex + k for k in s])
            require(len(own) <= 0xFFFF, f"{p.material}: too many push words")
            for v in range(count):
                at = v * record_size
                for s, (_o, stride) in enumerate(lay.streams):
                    streams[s] += p.records[at:at + stride]
                    at += stride
            template = _submesh_template(lay, d, p.like_submesh or p.like)
            row.update(submesh=numbers.apply(template, _with_palette(key, lay, d, template, p.palette)),
                       first_vertex=vertex, vertices=count, word_at=4 * len(words), words=len(own))
            for shape_name, moves in p.shape.items():
                require(len(moves) == count * lay.streams[0][1], f"{p.material}: body shape {shape_name} does not fit")
                runs.setdefault(shape_name, []).append(struct.pack("<2H", count, vertex) + moves)
            words += own
            vertex += count
        plan_rows.append(row)
    drawn = [r for r in plan_rows if r["words"]]
    align = hair.align
    material_end = lay.materials + MATERIAL_SIZE * lay.material_count
    submesh_end = lay.submeshes + SUBMESH_SIZE * lay.submesh_count
    inserts: list[tuple[int, bytes]] = [(material_end, bytes(MATERIAL_SIZE * len(rows)))]
    if drawn:
        inserts.append((submesh_end, bytes(SUBMESH_SIZE * len(drawn))))
        inserts.append((lay.command_end, struct.pack(f"<{len(words)}I", *words).ljust(align(4 * len(words)), b"\0")))
        for s, (offset, stride) in enumerate(lay.streams):
            # each earlier growth padded its vertices; new ones must follow the last vertex directly, and the padding
            # stays behind them
            inserts.append((offset + lay.vertex_count * stride, bytes(streams[s]).ljust(align(len(streams[s])), b"\0")))
    shapes = _shape_lists(key, d, lay) if runs else []
    require(set(runs) <= {s.name for s in shapes}, f"{key}: a piece moves with a body shape the scene does not have")
    moving = sorted((s.end, b"".join(runs[s.name])) for s in shapes if s.name in runs)
    if moving:                                 # what follows the last one keeps its alignment
        total = sum(len(data) for _at, data in moving)
        moving[-1] = (moving[-1][0], moving[-1][1] + bytes(align(total) - total))
        inserts += moving
    name_size = align(len(names))
    list_size = align(24 + 8 * (len(inserts) + 1) + FOOTER.size)
    inserts.append((lay.size, bytes(name_size + list_size)))
    inserts.sort(key=lambda t: t[0])
    require(len({at for at, _ in inserts}) == len(inserts), f"{key}: two insertions at one offset")
    plan = hair.Plan(inserts)

    out = bytearray()
    cursor = 0
    for at, data in inserts:
        out += d[cursor:at] + data
        cursor = at
    out += d[cursor:]
    for f, target in targets.items():
        nf, nt = plan.shift(f), plan.shift(target)
        struct.pack_into("<i", out, nf, nt - nf + 1)
    materials_at = plan.shift(lay.materials)
    first_material = materials_at + MATERIAL_SIZE * lay.material_count
    first_submesh = plan.shift(lay.submeshes) + SUBMESH_SIZE * lay.submesh_count
    first_word = plan.shift(lay.command_end) - align(4 * len(words)) if drawn else 0
    names_at = len(out) - list_size - name_size
    out[names_at:names_at + len(names)] = names
    drawn_at = 0
    for i, row in enumerate(plan_rows):
        at = first_material + MATERIAL_SIZE * i
        rec = row["record"]
        struct.pack_into("<i", rec, NAME_FIELD, names_at + row["name_at"] - at + 1)
        if row["link"] is None:
            struct.pack_into("<I", rec, LINK_FIELD, 0)
        else:
            to = materials_at + MATERIAL_SIZE * row["link"]
            struct.pack_into("<i", rec, LINK_FIELD, to - (at + LINK_FIELD) + 1)
        out[at:at + MATERIAL_SIZE] = rec
        if not row["words"]:
            continue
        at = first_submesh + SUBMESH_SIZE * drawn_at
        rec = bytearray(row["submesh"])
        struct.pack_into("<H", rec, 0, lay.material_count + i)
        struct.pack_into("<i", rec, COMMAND_FIELD, first_word + row["word_at"] - (at + COMMAND_FIELD) + 1)
        struct.pack_into("<HH", rec, WORDS_FIELD, row["words"], 0)
        out[at:at + SUBMESH_SIZE] = rec
        drawn_at += 1
    shape = plan.shift(lay.shape)
    struct.pack_into("<I", out, plan.shift(lay.descriptor) + 0x1C, lay.material_count + len(rows))
    struct.pack_into("<H", out, shape + 0x54, lay.submesh_count + len(drawn))
    struct.pack_into("<H", out, shape + 0x4C, vertex)
    for s in shapes:
        struct.pack_into("<2I", out, plan.shift(s.record) + 4, s.runs + len(runs.get(s.name, ())),
                         plan.shift(s.start) - plan.shift(s.base))
    start = len(out) - list_size
    struct.pack_into("<6I", out, start, len(inserts), lay.material_count, lay.submesh_count, lay.vertex_count,
                     textures, len(d))
    for i, (at, data) in enumerate(inserts):
        struct.pack_into("<II", out, start + 24 + 8 * i, at, len(data))
    FOOTER.pack_into(out, len(out) - FOOTER.size, MAGIC, VERSION, list_size)
    grown = bytes(out)
    require(strip_pieces(key, grown) == d, f"{key}: the added pieces do not come off cleanly")
    return grown, {"key": key, "size_before": len(d), "size_after": len(grown), "growth": len(grown) - len(d),
                   "materials": lay.material_count + len(rows), "added_vertices": vertex - lay.vertex_count,
                   "push_words": len(words),
                   "pieces": [{k: r[k] for k in ("material", "owner", "vertices", "words")} for r in plan_rows]}


def strip_pieces(key: str, decoded: bytes) -> bytes:
    """The exact scene from before ``add_pieces`` (a scene without pieces is returned as it is), with the game's number decals."""
    g = numbers.game_decals(key, decoded)
    listing = _read_list(g)
    if listing is None:
        return g
    lay = hair.layout(key, g)
    inserts = listing["inserts"]
    require(all(a[0] < b[0] for a, b in zip(inserts, inserts[1:]))
            and listing["base_size"] + sum(size for _at, size in inserts) == len(g),
            f"{key}: the list of added player pieces does not fit the scene")
    out = bytearray()
    cursor = shift = 0
    for at, size in inserts:
        out += g[cursor:at + shift]
        cursor = at + shift + size
        shift += size
    out += g[cursor:]
    require(len(out) == listing["base_size"], f"{key}: the stripped scene has another size")
    added = {(lay.materials, MATERIAL_SIZE, listing["materials"], lay.material_count),
             (lay.submeshes, SUBMESH_SIZE, listing["submeshes"], lay.submesh_count)}
    for f in pointer_fields(key, g, lay):
        if any(base + size * low <= f < base + size * high for base, size, low, high in added):
            continue
        at = hair._unshift(inserts, f)
        struct.pack_into("<i", out, at, hair._unshift(inserts, hair._rel(g, f)) - at + 1)
    shape = hair._unshift(inserts, lay.shape)
    struct.pack_into("<I", out, hair._unshift(inserts, lay.descriptor) + 0x1C, listing["materials"])
    struct.pack_into("<H", out, shape + 0x54, listing["submeshes"])
    struct.pack_into("<H", out, shape + 0x4C, listing["vertices"])
    for s in _shape_lists(key, g, lay) if key != HI_HEAD else ():
        at, own = s.start, 0
        for _ in range(s.runs):
            count, first = struct.unpack_from("<2H", g, at)
            own += first >= listing["vertices"]
            at += 4 + count * lay.streams[0][1]
        struct.pack_into("<2I", out, hair._unshift(inserts, s.record) + 4, s.runs - own,
                         hair._unshift(inserts, s.start) - hair._unshift(inserts, s.base))
    return bytes(out)


def _shape_lists(key: str, decoded: bytes, lay: hair.Layout) -> list:
    from .nfl2k5_captain_patch import shape_lists
    return shape_lists(key, decoded, lay)


# ------------------------------------------------------------------------------------------------ outer 3

def _index(key: str) -> int:
    return models.parse_model_key(key)[1]


def _scenes(payload: bytes, chunks: Sequence) -> dict[str, tuple[int, bytes]]:
    """{key: (chunk number, decoded scene)}, decoding only what is asked for by the callers below."""
    return {key: (_index(key), hair.decode_span(hair._chunk_span(payload, chunks[_index(key)]))) for key in KEYS}


def has_collection(payload: bytes) -> bool:
    chunks = hair._chunks(payload)
    return any(has_pieces(d) for _i, d in _scenes(payload, chunks).values())


def _rebuild(payload: bytes, chunks: Sequence, replace: Mapping[int, bytes], keep: int, extra: Sequence[bytes]) -> bytes:
    out = bytearray()
    cursor = 0
    for chunk in chunks[:keep]:
        out += payload[cursor:chunk.offset]
        span = hair._chunk_span(payload, chunk)
        cursor = chunk.offset + len(span)
        out += replace.get(chunk.index, span)
    if keep == len(chunks):
        require(not any(payload[cursor:]), "outer 3 has trailing bytes")
    for span in extra:
        out += span
    return bytes(out)


def strip_collection(payload: bytes) -> bytes:
    """Outer 3 from before step 4: the pieces and the resources that came with them taken off. The scenes' decoded
    bytes are the exact earlier ones; their compressed form is written again. Without pieces: the same bytes."""
    chunks = hair._chunks(payload)
    replace, textures = {}, set()
    for key, (index, decoded) in _scenes(payload, chunks).items():
        listing = _read_list(decoded)
        if listing is None and numbers.decal_state(key, decoded) != "straight":
            continue
        if listing is not None:
            textures.add(listing["textures"])
        replace[index] = hair.compress_scene(hair._chunk_span(payload, chunks[index]), strip_pieces(key, decoded))
    if not replace:
        return bytes(payload)
    require(len(textures) <= 1, "the player scenes disagree about the resources that came with the pieces")
    keep = len(chunks) - (textures.pop() if textures else 0)
    require(keep > max(replace), "the player pieces' resources are missing")
    return _rebuild(payload, chunks, replace, keep, ())


def straight_collection(payload: bytes) -> bytes:
    """Outer 3 with the straight number decals on both bodies (for a build that adds nothing else to them)."""
    chunks, replace = hair._chunks(payload), {}
    for key, (index, decoded) in _scenes(payload, chunks).items():
        if numbers.decal_state(key, decoded) == "game":
            replace[index] = hair.compress_scene(hair._chunk_span(payload, chunks[index]), numbers.straight_decals(key, decoded))
    return _rebuild(payload, chunks, replace, len(chunks), ()) if replace else bytes(payload)


def compile_collection(payload: bytes, pieces: Mapping[str, Sequence[Piece]],
                       resources: Sequence[bytes] = (), *, decals: bool = False) -> tuple[bytes, dict[str, Any]]:
    """Outer 3 with every owner's pieces added in one step and their resources (whole TXTR spans, wrapper included)
    appended at the end. Pieces that are already there are taken off first, so the step can be repeated.
    ``decals``: the two bodies get their straight number decals in the same write."""
    require(set(pieces) <= set(KEYS) and any(pieces.values()), "no player pieces to add")
    tx = models._tools_module("nfl_txtr")
    for span in resources:
        rows = tx.parse_chunks(bytes(span))
        require(len(rows) == 1 and rows[0].kind == "TXTR" and len(span) == 32 + rows[0].stored_size,
                "a resource of the player pieces is not one texture")
    base = strip_collection(payload)
    chunks = hair._chunks(base)
    replace, scenes = {}, []
    for key, (index, decoded) in _scenes(base, chunks).items():
        span = hair._chunk_span(base, chunks[index])
        if not pieces.get(key):
            if decals and numbers.decal_state(key, decoded) == "game":
                replace[index] = hair.compress_scene(span, numbers.straight_decals(key, decoded))
            continue
        grown, receipt = add_pieces(key, decoded, pieces[key], textures=len(resources))
        if decals:
            grown = numbers.straight_decals(key, grown)
        replace[index] = hair.compress_scene(span, grown)
        receipt.update(chunk=index, span_before=len(span), span_after=len(replace[index]))
        scenes.append(receipt)
    result = _rebuild(base, chunks, replace, len(chunks), [bytes(r) for r in resources])
    check = hair._chunks(result)
    require(len(check) == len(chunks) + len(resources) and has_collection(result), "the player pieces did not read back")
    return result, {"status": "applied", "size_before": len(payload), "size_after": len(result), "scenes": scenes,
                    "resources": len(resources),
                    "memory_growth": sum(r["growth"] for r in scenes) + sum(len(r) for r in resources)}


def scene(payload: bytes, key: str) -> bytes:
    """One decoded player scene of an outer 3."""
    return hair.decode_span(hair._chunk_span(payload, hair._chunks(payload)[_index(key)]))


def apply_to_image(path: Path | str, pieces: Mapping[str, Sequence[Piece]], resources: Sequence[bytes] = ()) -> dict[str, Any]:
    """Build step 4 (after the captain patch) on a disposable output image."""
    from . import nfl2k5_historic_styles as historic
    from tools.nfl2k5_playbook_position_recode import OuterImage
    path = Path(path)
    with OuterImage(path, writable=False) as image:
        entry = image.entries[hair.OUTER]
        before = image.read(entry.virtual_offset, entry.size)
    after, receipt = compile_collection(before, pieces, resources)
    if after != before:
        historic.rewrite_archive(path, {hair.OUTER: after}, ())
    with OuterImage(path, writable=False) as image:
        entry = image.entries[hair.OUTER]
        require(image.read(entry.virtual_offset, entry.size) == after, "the player pieces did not read back from the image")
    return receipt


# ------------------------------------------------------------------------------------------------ code caves

def emit_find_material(asm, name_va: int, missing: str, tag: str) -> None:
    """Machine code: eax = the number of the material whose UTF-16 name is at ``name_va``, in the instance at edi;
    jumps to ``missing`` when the scene does not carry it. Changes ecx and edx only (and eax). Searches from the
    last material down, so added pieces are found at once. ``tag`` keeps the labels of several uses apart."""
    a = asm
    a.b("8b571c")                                       # mov edx, [edi+0x1C]     the instance's material count
    a.label(f"{tag}_next")
    a.b("4a")                                           # dec edx
    a.j32("0f88", missing)                              # js missing
    a.b("89d0" "c1e007" "034720")                       # eax = [edi+0x20] + edx * 0x80
    a.b("8b00" "85c0")                                  # mov eax, [eax]; test eax, eax
    a.j8("74", f"{tag}_next")
    a.b("56" "be" + struct.pack("<I", name_va).hex())    # push esi; mov esi, name
    a.label(f"{tag}_char")
    a.b("668b08" "663b0e")                              # mov cx, [eax]; cmp cx, [esi]
    a.j8("75", f"{tag}_differs")
    a.b("83c002" "83c602" "6685c9")                     # both to the next character; the end?
    a.j8("75", f"{tag}_char")
    a.b("5e" "89d0")                                    # pop esi; mov eax, edx
    a.j8("eb", f"{tag}_found")
    a.label(f"{tag}_differs")
    a.b("5e")                                           # pop esi
    a.j8("eb", f"{tag}_next")
    a.label(f"{tag}_found")
