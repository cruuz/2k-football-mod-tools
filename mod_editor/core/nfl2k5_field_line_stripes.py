"""Painted colour edges of single yard lines (b81).

Three homes paint a colour beside one pair of yard lines in every ordinary 2026 home game that was looked at: Arizona's
20s (cardinal on both sides), Indianapolis's 20s (red on the goal side, blue on the midfield side) and Minnesota's 25s
(purple on both sides). The white line is 4 inches wide and so is each colour, measured across the line on straightened
broadcast frames of all three. Arizona and Minnesota also edge the two short cross ticks of that line, 4 inches all round.

The executable draws the field scene in this order: ``A_grass_color`` (turf and end zones), then its own white lines
(half width 5.08 cm, table at 0x4F00C8) and ticks, then ``D_graphic_overlays`` (numbers, shields, midfield). The stripes are
the last quads of ``A_grass_color``, so they lie under the white line and under every number and mark. They bring one 32 x 32
picture of their own; no other picture, palette or vertex changes.

The 2004 lines. The retail field scenes of sixteen homes also carry their own coloured strips: up to six scene markers (0x40 bytes, z at
+0x18, colour at +0x2C) beside the 20s and the 50, which the program draws right across the field (loop at 0x9B461, count
read at 0x9B466). None of those clubs paints them in 2026: the 20s of all sixteen were looked at in 2026 home broadcasts, and
Indianapolis and Minnesota have the painted lines above instead. ``clear_2004_lines`` sets the marker count to 0, as it is
in the other homes. The anniversary games build their fields from the original disc and keep theirs.
"""
from __future__ import annotations

import hashlib
import struct

import numpy as np

from . import nfl2k5_scne_builder as sb

MATERIAL = "line_stripes"
TURF_SHAPE = "A_grass_color"
YARD_CM = 91.44
INCH_CM = 2.54
#: from the executable's own line table: half length across the field, half width, and the tick geometry
LINE_HALF_LENGTH_CM, LINE_HALF_WIDTH_CM = 2418.08, 5.08
TICK_X_CM, TICK_HALF_LENGTH_CM = 281.94, 34.29
STRIPE_CM = 4 * INCH_CM
#: the picture is 16 inches across: 2 clear, 4 colour, 4 white, 4 colour, 2 clear
TEXELS, HALF_SPAN_CM = 32, 8 * INCH_CM
WHITE = (240, 240, 240)
#: prefix: yards from the goal line, colour on the goal side, colour on the midfield side, edged cross ticks. The colours are
#: the paint of the same field: Arizona's and Minnesota's end zone colour, Indianapolis's end zone blue and the league red.
LINES = {
    "s00": dict(yard=20, goal=(151, 35, 63), midfield=(151, 35, 63), ticks=True),
    "s11": dict(yard=20, goal=(213, 10, 10), midfield=(26, 74, 174), ticks=False),
    "s15": dict(yard=25, goal=(79, 38, 131), midfield=(79, 38, 131), ticks=True),
}

#: the homes whose retail field scene has the program's coloured strips (every time of day and weather; Miami only at
#: dusk and at night)
HOMES_WITH_2004_LINES = {
    "s01": "Atlanta", "s02": "Baltimore", "s07": "Dallas", "s08": "Denver", "s11": "Indianapolis", "s12": "Jacksonville",
    "s13": "Kansas City", "s14": "Miami", "s15": "Minnesota", "s16": "New England", "s20": "Las Vegas", "s22": "Pittsburgh",
    "s24": "Los Angeles Chargers", "s25": "San Francisco", "s27": "Tampa Bay", "s30": "Cleveland",
}
#: descriptor offsets of the marker table (count, one-based self-relative pointer) and the record's size
MARKER_COUNT, MARKER_TABLE, MARKER_SIZE = 0x34, 0x38, 0x40


def lines_2004(decoded) -> list[tuple[float, str]]:
    """[(yards from midfield, ARGB)] of the strips the program would draw on this decoded field scene."""
    at = sb._rel(decoded, 0x14)
    count = struct.unpack_from("<i", decoded, at + MARKER_COUNT)[0]
    table = sb._rel(decoded, at + MARKER_TABLE)
    out = []
    for k in range(count):
        record = table + k * MARKER_SIZE
        yards = struct.unpack_from("<f", decoded, record + 0x18)[0] / YARD_CM
        sb.require(min(abs(abs(yards) - 30), abs(yards)) < 0.2, "the field scene has a marker that is not a yard line")
        out.append((round(yards, 2), "%08X" % struct.unpack_from("<I", decoded, record + 0x2C)[0]))
    return out


def clear_2004_lines(decoded: bytearray) -> int:
    """Set the marker count of a home's decoded field scene to 0; returns how many strips it had."""
    found = len(lines_2004(decoded))
    struct.pack_into("<i", decoded, sb._rel(decoded, 0x14) + MARKER_COUNT, 0)
    return found


def picture(goal, midfield) -> np.ndarray:
    """RGBA; column 0 lies on the goal side. The clear margin keeps the paint's colour, so the edge never darkens."""
    art = np.zeros((TEXELS, TEXELS, 4), np.uint8)
    art[:, :TEXELS // 2, :3], art[:, TEXELS // 2:, :3] = goal, midfield
    art[:, 12:20, :3] = WHITE
    art[:, 4:28, 3] = 255
    return art


def quads(rule):
    """[(x0, x1, z at u=0, z at u=1, u0, u1)] in cm: both lines, and the boxes of their cross ticks."""
    out = []
    colour_u = 8.0 / TEXELS                              # the middle of the goal side's stripe
    for side in (-1.0, 1.0):
        z = side * (50 - rule["yard"]) * YARD_CM
        if rule["ticks"]:
            hz, hx = TICK_HALF_LENGTH_CM + STRIPE_CM, LINE_HALF_WIDTH_CM + STRIPE_CM
            out += [(x - hx, x + hx, z + side * hz, z - side * hz, colour_u, colour_u) for x in (-TICK_X_CM, TICK_X_CM)]
        out.append((-LINE_HALF_LENGTH_CM, LINE_HALF_LENGTH_CM, z + side * HALF_SPAN_CM, z - side * HALF_SPAN_CM, 0.0, 1.0))
    return out


def add_stripes(decoded: bytes, system_bytes: int, rule: dict):
    """(decoded, system, video) of the field scene with the stripes at the end of the turf shape."""
    sc = sb.parse(decoded, system_bytes, secondary=True)
    sb.require(all(m.name != MATERIAL for m in sc.materials), "the field already has line stripes")
    # the overlays' blended decal; its picture does not repeat, so u and v stay within 0 to 1
    template = sc.materials[sc.material_index("numbers")]
    sc.textures.append(sb.p8_texture(sc.textures[template.texture], picture(rule["goal"], rule["midfield"]), palette_cap=16))
    sc.materials.append(sb.Material(bytearray(template.record), MATERIAL, len(sc.textures) - 1, None))
    turf = sc.shape(TURF_SHAPE)
    sb.require([turf.stride(k) for k in (0, 1)] == [12, 10], "the turf's vertex format is not the retail one")
    su, sv, ou, ov = struct.unpack_from("<4f", turf.record, 0x30)
    points, looks, words, n = bytearray(turf.streams[0]), bytearray(turf.streams[1]), b"", turf.vertex_count
    for x0, x1, z0, z1, u0, u1 in quads(rule):
        for x, z, u, v in ((x0, z0, u0, 0.0), (x0, z1, u1, 0.0), (x1, z0, u0, 1.0), (x1, z1, u1, 1.0)):
            q = [round((c - o) / s * 32767.0) for c, o, s in ((u, ou, su), (v, ov, sv))]
            sb.require(all(-32769 <= c <= 32769 for c in q), "the turf's UV constant cannot hold the stripes")
            q = [max(-32767, min(32767, c)) for c in q]      # one retail constant stops 0.00002 short of 0 and 1
            points += struct.pack("<3f", x, 0.0, z)
            looks += struct.pack("<4B2hh", 255, 255, 255, 255, *q, 0)
        order = [n, n + 1, n + 2, n + 3]
        # all quads are one strip run each, wound like the turf (seen from above)
        words += sb.encode_words(sb.TRIANGLE_STRIP, order if _faces_up(points, order) else [n + 1, n, n + 3, n + 2])
        n += 4
    turf.streams[0], turf.streams[1] = bytes(points), bytes(looks)
    struct.pack_into("<H", turf.record, 0x4C, n)
    record = bytearray(next(s for s in turf.submeshes if sc.materials[s.material].name.startswith("endzone_")).record)
    struct.pack_into("<H", record, 0x00, len(sc.materials) - 1)
    struct.pack_into("<HH", record, 0x7C, len(words) // 4, 0)
    turf.submeshes.append(sb.Submesh(record, words))
    struct.pack_into("<H", turf.record, 0x54, len(turf.submeshes))
    return sb.serialize(sc)


def _faces_up(points, order):
    a, b, c = (struct.unpack_from("<3f", points, 12 * i) for i in order[:3])
    u, v = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
    return u[2] * v[0] - u[0] * v[2] > 0


def apply_bundle(data: bytes, prefix: str) -> tuple[bytes, dict | None]:
    """The bundle with its home's stripes; the same bytes and None for every other home. The size never changes."""
    rule = LINES.get(prefix)
    if rule is None:
        return data, None
    from . import nfl2k5_modern_metlife as mm
    from . import nfl2k5_usbank_model as um
    chunk = mm.bundle_scenes(data)["field"]
    rec, decoded = mm._scene(data, chunk)
    if any(m["name"] == MATERIAL for m in rec["materials"]):
        return data, dict(state="already_applied")
    new, system, video = add_stripes(bytes(decoded), int(rec["system_bytes"]), rule)
    span, fit = um.fit_keep_scratch(new, system, video, mm.scene_span(data, chunk))
    out = data[:chunk.offset] + span + data[chunk.end_offset:]
    sb.require(len(out) == len(data), "the line stripes changed the bundle size")
    return out, dict(state="applied", yard=rule["yard"], quads=len(quads(rule)), added_bytes=len(new) - len(decoded), fit=fit,
                     after_sha256=hashlib.sha256(out).hexdigest())
