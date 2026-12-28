"""The 2026 officials' body: a new ``ref_high`` / ``ref_low`` for the ``referee`` scene of ``gamedata.iff``.

The 2004 referee model wears knickers, long sleeves and a cap whose six panels share one picture, so a texture alone
cannot show today's uniform. The game's head coach model (``cNN.iff``) has the same 25-joint skeleton in the same rest
pose, short sleeves, long trousers, a round cap and a finer head. This module builds the officials from that cut and
keeps the referee's own hands, bones, materials and animations.

What ships is ``model.json``: for every new vertex the name of a vertex on the user's own disc (coach or referee mesh)
and whole-number edits to it, plus the authored texture coordinates, bone groups, draw lists and belt gear. The retail
positions are read from the disc at build time and never ship. All arithmetic is addition, multiplication and
rounding in binary64, so every system builds the same bytes (the caller pins them).

``SOURCE_ARCHIVE`` is a created-team coach that no option of the Studio changes.
"""
from __future__ import annotations

import struct

BLEND = 0x1C
SCHEMA = "nfl2k5_officials_model/v1"
SHAPES = ("ref_high", "ref_low")
COACH_SHAPES = ("coachBodyGrp1", "coachHeadGrp1", "coachLodGrp1")
SOURCES = COACH_SHAPES + SHAPES
UNUSED_SLOT = 0x7F7F
WHOLE_LIST = 55              # up to this many joints and mixes the game sends all matrices at once (0x24511)
IDENTITY = struct.pack("<16f", *(1.0 if i % 5 == 0 else 0.0 for i in range(16)))


class OfficialsModelError(ValueError):
    pass


def require(condition, message: str) -> None:
    if not condition:
        raise OfficialsModelError(message)


def _sb():
    from . import nfl2k5_scne_builder as sb
    return sb


# --- skinned scenes (the shared builder keeps static shapes only) -------------------------------------------------

def _shape_records(buf) -> list[int]:
    sb = _sb()
    desc = sb._rel(buf, 0x14)
    count = struct.unpack_from("<I", buf, desc + 0x2C)[0]
    at = sb._rel(buf, desc + 0x30)
    return [at + i * 0x100 for i in range(count)]


def parse_skinned(decoded: bytes, system: int):
    """The scene plus its blend tables (shape +0x52 count, +0x60 pointer, 0x1C each): (scene, {shape: [records]})."""
    sb = _sb()
    buf = bytearray(decoded)
    tables = []
    for at in _shape_records(buf):
        count = struct.unpack_from("<H", buf, at + 0x52)[0]
        start = sb._rel(buf, at + 0x60) if count else None
        tables.append([bytes(buf[start + i * BLEND:start + (i + 1) * BLEND]) for i in range(count)])
        struct.pack_into("<H", buf, at + 0x52, 0)
    scene = sb.parse(bytes(buf), system)
    return scene, {shape.name: table for shape, table in zip(scene.shapes, tables)}


def serialize_skinned(scene, blends: dict) -> tuple[bytes, int, int]:
    out, system, _video = _sb().serialize(scene, joint_room_follows=True)
    head, video = bytearray(out[:system]), out[system:]
    for at, shape in zip(_shape_records(head), scene.shapes):
        table = blends[shape.name]
        if not table:
            continue
        head += bytes(-len(head) % 16)
        start = len(head)
        head += b"".join(table)
        struct.pack_into("<H", head, at + 0x52, len(table))
        struct.pack_into("<i", head, at + 0x60, start - (at + 0x60) + 1)
    for shape in scene.shapes:
        require_own_bone_lists(shape, len(blends[shape.name]))
    _room_for_matrices(head)
    head += bytes(-len(head) % 128)
    _sb().require_joint_room(head, len(head))
    return bytes(head) + video, len(head), len(video)


def require_own_bone_lists(shape, mixes: int) -> None:
    """Two parts with one number but different bone lists: the second is drawn with the first one's bones, which pulled the
    distant officials into spikes across the field in the first game that loaded (2026-12-22)."""
    if len(shape.transforms) + mixes <= WHOLE_LIST:
        return                                         # the game sends every matrix at once and ignores the lists
    lists = {}
    for sub in shape.submeshes:
        number, words = struct.unpack_from("<H", sub.record, 2)[0], bytes(sub.record[6:0x78])
        require(lists.setdefault(number, words) == words,
                f"{shape.name}: two parts share bone list number {number} but not the list; the game would draw one with the "
                "other's bones")


def _room_for_matrices(head: bytearray) -> None:
    """One matrix per joint for every node, as in the disc's own file. The shared builder writes one per node, enough for a
    static shape; the game writes all of a skinned shape's while it plays (0x233C0), and with room for one it ran over the
    joint table behind it and died loading the game (found on 2026-12-22 in the first real run)."""
    rows = _sb().node_rooms(head, len(head))
    head += bytes(-len(head) % 32)
    starts = [len(head)]
    for row in rows:
        head += IDENTITY * row["joints"]
        starts.append(len(head))
    head += bytes(32)
    for index, row in enumerate(rows):
        for field, value in ((0x14, starts[index]), (0x1C, starts[index + 1])):      # +0x1C is where the matrices end
            struct.pack_into("<i", head, row["record"] + field, value - (row["record"] + field) + 1)


# --- vertex lanes ------------------------------------------------------------------------------------------------

def shape_lanes(shape):
    """(integer positions, position scale and offset, packed normals) of a skinned shape: stream 0 of ten bytes."""
    import numpy as np
    require(shape.stride(0) == 10, f"{shape.name}: not the skinned vertex layout")
    raw = np.frombuffer(shape.streams[0], dtype=[("p", "<i2", 3), ("n", "<u4")])
    scale = float(struct.unpack_from("<f", shape.record, 0x10)[0])
    offset = [float(v) for v in struct.unpack_from("<3f", shape.record, 0x20)]
    return raw["p"].astype(np.int64), scale, offset, raw["n"].astype(np.int64)


def split_normal(word):
    import numpy as np
    x, y, z = word & 0x7FF, (word >> 11) & 0x7FF, (word >> 22) & 0x3FF
    return np.stack([x - ((x & 0x400) << 1), y - ((y & 0x400) << 1), z - ((z & 0x200) << 1)], -1)


def join_normal(xyz):
    return (xyz[..., 0] & 0x7FF) | ((xyz[..., 1] & 0x7FF) << 11) | ((xyz[..., 2] & 0x3FF) << 22)


def source_table(coach_scene, referee_scene, head_offset):
    """Positions (binary64, the body's coordinates) and integer normals of every source vertex, in SOURCES order."""
    import numpy as np
    points, normals, starts = [], [], [0]
    for name in SOURCES:
        shape = (referee_scene if name in SHAPES else coach_scene).shape(name)
        q, scale, offset, words = shape_lanes(shape)
        value = q.astype(np.float64) * scale / 32767.0 + np.array(offset, np.float64)
        if name == "coachHeadGrp1":
            value = value + np.array(head_offset, np.float64)
        points.append(value)
        normals.append(split_normal(words))
        starts.append(starts[-1] + len(q))
    return np.concatenate(points), np.concatenate(normals), starts


def predict(points, scale: float, offset):
    import numpy as np
    return np.rint((points - np.array(offset, np.float64)) / scale * 32767.0).astype(np.int64)


# --- the shipped edits -------------------------------------------------------------------------------------------

def pack_model(document: dict, arrays: dict) -> dict:
    """The shipped document: every array as its type, shape and plain integers."""
    import numpy as np
    out = {}
    for name in sorted(arrays):
        a = np.ascontiguousarray(arrays[name])
        out[name] = dict(type=a.dtype.str.lstrip("|"), shape=list(a.shape), values=[int(v) for v in a.reshape(-1)])
    return dict(document, schema=SCHEMA, arrays=out)


def unpack_model(document: dict) -> tuple[dict, dict]:
    import numpy as np
    require(document.get("schema") == SCHEMA, "unsupported officials model")
    arrays = {}
    for name, row in document["arrays"].items():
        require(row["type"] in ("<i2", "<u2", "u1"), f"{name}: an unknown number type")
        values = np.array(row["values"], dtype=np.int64)
        a = values.astype(row["type"])
        require(bool((a.astype(np.int64) == values).all()), f"{name}: a value leaves its range")
        arrays[name] = a.reshape(row["shape"])
    return document, arrays


def build_shape(scene, name: str, row: dict, arrays: dict, points, normals):
    """One new shape in the place of ``name``: (shape, blend records)."""
    import copy
    import numpy as np
    from .nfl2k5_modern_helmets import encode_strip
    sb = _sb()
    old = scene.shape(name)
    source = arrays[name + ".source"].astype(np.int64)
    count = len(source)
    require(0 < count < 0xFFFF and int(source.max()) < len(points), f"{name}: the model names a missing vertex")
    scale, offset = struct.unpack("<f", bytes.fromhex(row["scale"]))[0], struct.unpack("<3f", bytes.fromhex(row["offset"]))
    position = predict(points[source], scale, offset) + arrays[name + ".move"].astype(np.int64)
    normal = normals[source] + arrays[name + ".turn"].astype(np.int64)
    require(int(np.abs(position).max()) <= 32767, f"{name}: a position leaves its range")
    require(int(np.abs(normal[:, :2]).max()) <= 1024 and int(np.abs(normal[:, 2]).max()) <= 512, f"{name}: a normal leaves its range")
    first = np.zeros(count, dtype=[("p", "<i2", 3), ("n", "<u4")])
    first["p"], first["n"] = position, join_normal(normal)
    second = np.zeros(count, dtype=[("u", "<i2", 2), ("s", "<i2")])
    second["u"], second["s"] = arrays[name + ".uv"], arrays[name + ".slot"].astype(np.int64) * 3
    record = bytearray(old.record)
    struct.pack_into("<3f", record, 0x10, scale, scale, scale)
    struct.pack_into("<3f", record, 0x20, *offset)
    record[0x30:0x40] = bytes.fromhex(row["uv"])
    struct.pack_into("<H", record, 0x4C, count)
    struct.pack_into("<H", record, 0x54, len(row["parts"]))
    record[0x00:0x10] = bytes.fromhex(row["sphere"])[:16]
    record[0x48:0x4C] = bytes.fromhex(row["sphere"])[16:20]
    shape = sb.Shape(record, name, copy.deepcopy(old.transforms), [], [first.tobytes(), second.tobytes()] + [None] * 6,
                     old.extra_78, old.extra_7c)
    templates = {scene.materials[s.material].name: s for s in old.submeshes}
    for index, part in enumerate(row["parts"]):
        strip = [int(v) for v in arrays[f"{name}.strip{index}"]]
        require(max(strip) < count, f"{name}: a draw list names a missing vertex")
        sub = bytearray(templates[part["material"]].record)
        palette = list(part["bones"])
        require(0 < len(palette) <= 56, f"{name}: too many bone groups")
        # +0x02 numbers the bone list: above 55 joints and mixes the game (0x24731) sends a part's list to the graphics chip
        # only when this number differs from the last one, so every part has its own
        struct.pack_into("<HHHH", sub, 0, scene.material_index(part["material"]), index + 1, 0, len(palette) - 1)
        struct.pack_into("<56H", sub, 8, *(palette + [UNUSED_SLOT] * (56 - len(palette))))
        words = encode_strip(strip)
        struct.pack_into("<HH", sub, 0x7C, len(words), 0)
        shape.submeshes.append(sb.Submesh(sub, struct.pack(f"<{len(words)}I", *words)))
    blends = []
    for mix in row["mixes"]:
        require(2 <= len(mix) <= 3, f"{name}: a bone mix of {len(mix)}")
        rec = struct.pack("<I", len(mix)) + b"".join(struct.pack("<If", int(j), int(w) / 1000.0) for j, w in mix)
        blends.append(rec + bytes(BLEND - len(rec)))
    return shape, blends


def compose(referee: bytes, referee_system: int, coach: bytes, coach_system: int, model: dict, shirt, pants):
    """(decoded scene, system bytes, video bytes) of the officials: the disc's referee scene with the new shapes and
    the two pictures (RGBA arrays)."""
    document, arrays = unpack_model(model)
    scene, blends = parse_skinned(referee, referee_system)
    donor, _tables = parse_skinned(coach, coach_system)
    counts = {n: (scene if n in SHAPES else donor).shape(n).vertex_count for n in SOURCES}
    require(counts == document["source_vertices"], "the disc's coach or referee mesh is not the retail one")
    points, normals, _starts = source_table(donor, scene, struct.unpack("<3d", bytes.fromhex(document["head_offset"])))
    fresh = {n: build_shape(scene, n, document["shapes"][n], arrays, points, normals) for n in SHAPES}
    for index, shape in enumerate(scene.shapes):
        scene.shapes[index], blends[shape.name] = fresh[shape.name]
    for material, picture in (("shirt", shirt), ("pants", pants)):
        slot = scene.texture_of(material)
        scene.textures[slot] = _sb().p8_texture(scene.textures[slot], picture)
    return serialize_skinned(scene, blends)
