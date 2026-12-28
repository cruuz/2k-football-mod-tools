"""Super Bowl field marks on the 30s and 25s (sb1): the event logo, the period NFL shield or the two clubs' marks,
placed where the real game painted them, on the dedicated Anniversary fields.

Why a new step. The Anniversary fields are built from the retail period field (``s25``), whose overlay shape has two
square quads on each 30-yard line, ``AFC_shield`` and ``NFC_shield`` (128 x 128 textures). The executable hides
both (material flag bit 0, 0x9C6E1..0x9C7CD) unless FUN_00133a70 reports a conference title week, and hides
``playoff_logo`` (the sideline strips) unless the game mode word 0xE5FF80 is 6. In the Anniversary mode (8) every
mark the field carried away from midfield was therefore invisible, which is why the Super Bowl XLII moment showed
no XLII logo.

What this step does, on the Super Bowl rows only (the 17 rows in ``data/nfl2k5_super_bowl_fields/manifest.json``):

* renames the two materials to names the executable never looks up (``AFC_shield`` -> ``era_flankA``,
  ``NFC_shield`` -> ``era_flankN``, equal UTF-16 length, so every offset stays), which leaves them visible (the file
  flag word 0x80000000 has bit 0 clear);
* paints their 128 x 128 textures with the game's flank marks;
* moves their eight vertices each (positions only; UVs, triangles and descriptors keep their bytes) so each mark sits
  centred across the field on the real yard line at its real size, measured on the reference diagrams. A flank kind
  of ``event`` or ``shield`` shows the same mark on both sides (``era_flankA``; ``era_flankN`` keeps its retail name
  and stays hidden). A ``team`` or ``helmet`` flank shows each club on the side of its own end zone: ``era_flankA`` on the south
  (+z) 30, ``era_flankN`` on the north (-z) 30, and the other quad of each material collapses to a point.

Sources of the marks. ``event``: the bundled real ``super_bowl/<NUMERALS>.png`` (sb3) or a file from the plan's
logo folder; without a file the build stops. ``shield``: the season's NFL shield (the period shield read from the
user's retail disc before 2008, the mod's official 2008 shield after). ``team``: the bundled or user's
``teams/<CODE>_<SEASON>.png`` or ``teams/<CODE>.png``, else the mod's own team logo where it is the season's.
``helmet``: the club's helmet of that season (XXXII, XXXIV and XXXVI had helmets, not logos, on the 30s).

North and south. Every mark on a 2K5 field is upright from the main camera, and from there the north (-z) end zone is
the one on the RIGHT. ``N`` in the rows and in the end-zone art is therefore the right-hand end of the broadcast.

Regular venue resources and every other material, texture and vertex keep their bytes. EXPERIMENTAL and UNWITNESSED in
game unless a report says otherwise.
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "data/nfl2k5_super_bowl_fields"
SCHEMA = "nfl2k5_super_bowl_fields/v1"
YARD_M = 0.9144
#: equal-length names the executable never looks up (it hides AFC_shield / NFC_shield outside a title week)
RENAMES = {"AFC_shield": "era_flankA", "NFC_shield": "era_flankN"}
FLANK_KINDS = ("event", "shield", "team", "helmet")
OVERLAY_SHAPE = "D_graphic_overlays"
#: the yard lines that can be coloured, as yards from midfield (south is +z)
LINE_YARDS = {"S20": 30, "S25": 25, "S30": 20, "50": 0, "N30": -20, "N25": -25, "N20": -30}
#: transparent texels kept round a mark so the mip chain never bleeds its edge
MARGIN = 3
TEXTURE = 128
#: a real flank mark is never larger than this (yards along x across); the box keeps a user's odd image sane
MAX_BOX_YD = (18.0, 18.0)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


_MANIFEST = None


def manifest():
    global _MANIFEST
    if _MANIFEST is None:
        raw = (ART / "manifest.json").read_bytes()
        require(len(raw) < 256 * 1024, "Super Bowl field manifest is too large")
        doc = json.loads(raw)
        require(doc.get("schema") == SCHEMA, "foreign Super Bowl field manifest")
        rows = [r["row"] for r in doc["rows"]]
        require(len(rows) == len(set(rows)) and all(1 <= r <= 51 for r in rows), "Super Bowl field rows")
        for r in doc["rows"]:
            f = r["flank"]
            require(f["kind"] in FLANK_KINDS, f"row {r['row']}: flank kind")
            require(0 < f["from_mid_yd"] < 45, f"row {r['row']}: flank yard line")
            along, across = f["box_yd"]
            require(0 < along <= MAX_BOX_YD[0] and 0 < across <= MAX_BOX_YD[1], f"row {r['row']}: flank box")
            if "midfield_yd" in r:
                along, across = r["midfield_yd"]
                require(0 < along <= MAX_BOX_YD[0] and 0 < across <= MAX_BOX_YD[1], f"row {r['row']}: midfield box")
                require(all(.5 <= g <= 1.5 for g in r.get("turf_gain", ())), f"row {r['row']}: turf gain")
            _check_lines(r)
            if f["kind"] in ("team", "helmet"):
                require(set(f["teams"]) == {"N", "S"}, f"row {r['row']}: team flank sides")
        moments = doc.get("moments", [])
        rows += [r["row"] for r in moments]
        require(len(rows) == len(set(rows)) and all(1 <= r <= 51 for r in rows), "moment field rows")
        for r in moments:
            _check_lines(r)
            if "midfield_yd" in r:
                along, across = r["midfield_yd"]
                require(0 < along <= MAX_BOX_YD[0] and 0 < across <= MAX_BOX_YD[1], f"row {r['row']}: midfield box")
            require(all(abs(v) < 6 for v in r.get("midfield_at", ())), f"row {r['row']}: midfield place")
            require(all(.5 <= g <= 1.5 for g in r.get("turf_gain", ())), f"row {r['row']}: turf gain")
            require(len(r.get("spots", ())) <= len(RENAMES), f"row {r['row']}: more marks than the field has room for")
            for spot in r.get("spots", ()):
                along, across = spot["box_yd"]
                require(0 < along <= MAX_BOX_YD[0] and 0 < across <= MAX_BOX_YD[1], f"row {r['row']}: mark box")
                require(spot["at"] and set(spot["at"]) <= {"N", "S"}, f"row {r['row']}: mark sides")
                require(all(0 <= z < 58 and abs(x) < 26 for z, x in spot["at"].values()), f"row {r['row']}: mark place")
        _MANIFEST = doc
    return _MANIFEST


def _check_lines(r):
    require(all(len(pair) == 2 and re.fullmatch("[0-9A-F]{6}", c) for pair in r["lines"].values() for c in pair)
            and set(r["lines"]) <= set(LINE_YARDS) and len(r["lines"]) <= 3,
            f"row {r['row']}: yard line colours")


def entry(row):
    found = [r for r in manifest()["rows"] if r["row"] == row]
    return found[0] if found else None


def moment(row):
    """The layout of a moment that was no Super Bowl, or None."""
    found = [r for r in manifest().get("moments", ()) if r["row"] == row]
    return found[0] if found else None


def keeps_retail_field(row):
    """True for a moment that plays on its venue's own original field (repainted by nobody)."""
    layout = moment(row)
    return bool(layout and layout.get("keeps_retail_field"))


def _bundled_marks():
    from . import nfl2k5_super_bowl_walls as walls
    return walls.Marks(None, str(walls.BUNDLED_LOGOS))


def authored(key):
    """RGBA of a club mark shipped with the Studio (the mod's own team logo), pinned by its manifest hash."""
    from PIL import Image
    import numpy as np
    item = manifest()["marks"][key]
    path = (ART / item["file"]).resolve()
    require(path.is_relative_to(ART.resolve()), "mark path escapes its folder")
    raw = path.read_bytes()
    require(len(raw) < 2 * 1024 * 1024 and sha(raw) == item["sha256"], f"{item['file']}: mark hash differs")
    with Image.open(path) as im:
        require(list(im.size) == item["size"], f"{item['file']}: mark dimensions differ")
        return np.asarray(im.convert("RGBA")).copy()


def sources(r, marks):
    """{side or 'both': (RGBA, receipt)} of the row's flank marks (``marks`` is a nfl2k5_super_bowl_walls.Marks)."""
    f = r["flank"]
    marks = marks if marks is not None else _bundled_marks()
    if f["kind"] == "event":
        rgba, origin, note = marks.user("event", r["event"])     # a missing logo raises: nothing is drawn in its place
        if "mark" in f and origin == "bundled_logo":    # the real logo the way it was painted on the grass that day
            rgba = authored(f["mark"])
        return {"both": (rgba, dict(kind="event", key=r["event"], source=origin, note=note))}
    if f["kind"] == "shield":
        rgba, origin = marks.shield(r["season"])
        return {"both": (rgba, dict(kind="shield", key="NFL", source=origin))}
    out = {}
    for side in ("N", "S"):
        code = f["teams"][side]
        rgba, origin, note = marks.user("team", code, r["season"])
        key = f"{code}_{r['season']}"
        if f["kind"] == "helmet" and origin != "user_art":      # the club's helmet of that season, both facing midfield
            out[side] = (authored(key + "_HELMET"), dict(kind="helmet", key=code, side=side, source="bundled_logo"))
        elif rgba is None:
            out[side] = (authored(key), dict(kind="team", key=code, side=side, source="mod_team_logo", note=note))
        else:
            out[side] = (rgba, dict(kind="team", key=code, side=side, source=origin, note=note))
    return out


def trim(rgba):
    import numpy as np
    ys, xs = np.nonzero(rgba[..., 3] > 8)
    require(len(ys) > 0, "the flank mark is empty")
    return np.ascontiguousarray(rgba[ys.min():ys.max() + 1, xs.min():xs.max() + 1])


def fitted_box(mark, box_yd):
    """(along, across) in yards: the mark's aspect fitted inside the row's measured box."""
    h, w = mark.shape[:2]
    along, across = box_yd
    if w * across >= h * along:
        return along, along * h / w
    return across * w / h, across


def texture(mark):
    """The 128 x 128 texture of a trimmed mark: stretched to fill the texture inside a clear margin, so the quad
    (sized to the mark's own aspect) shows it undistorted. Exact integer resampling (the walls' own)."""
    import numpy as np
    from . import nfl2k5_super_bowl_walls as walls
    inner = TEXTURE - 2 * MARGIN
    placed = walls.resample(walls.defringe(mark), inner, inner)
    out = np.zeros((TEXTURE, TEXTURE, 4), np.uint8)
    out[MARGIN:MARGIN + inner, MARGIN:MARGIN + inner] = placed
    out[out[..., 3] == 0, :3] = 0
    return out


def _quads(rec, decoded, shape, material):
    """[[vertex index x4]] of a material's quads on the overlay shape, in vertex order."""
    from . import nfl2k5_scne_builder as sb
    idx = set()
    for sm in rec["submeshes"]:
        if sm["shape_index"] != shape["index"] or sm["material_name"] != material:
            continue
        words = bytes(decoded[sm["command_offset"]:sm["command_offset"] + 4 * sm["primary_command_word_count"]])
        for _mode, ix in sb.decode_words(words):
            idx.update(ix)
    idx = sorted(idx)
    require(len(idx) == 8, f"{material}: expected two quads on the overlay shape, found {len(idx)} vertices")
    return [idx[:4], idx[4:]]


def _stream(shape, index):
    found = [v for v in shape["vertex_streams"] if v["stream_index"] == index]
    require(len(found) == 1, f"overlay shape lacks vertex stream {index}")
    return found[0]


def place_single(out, rec, decoded, material, along, across, centre=None):
    """Resize a material's one quad round its own centre, or round ``centre`` (x, z metres); returns the changed
    byte ranges."""
    shape = [s for s in rec["shapes"] if s["name"] == OVERLAY_SHAPE][0]
    st0, st1 = _stream(shape, 0), _stream(shape, 1)
    su, sv, ou, ov = struct.unpack_from("<4f", decoded, shape["record_offset"] + 0x30)
    from . import nfl2k5_scne_builder as sb
    idx = set()
    for sm in rec["submeshes"]:
        if sm["shape_index"] == shape["index"] and sm["material_name"] == material:
            words = bytes(decoded[sm["command_offset"]:sm["command_offset"] + 4 * sm["primary_command_word_count"]])
            for _mode, ix in sb.decode_words(words):
                idx.update(ix)
    idx = sorted(idx)
    require(len(idx) == 4, f"{material}: expected one quad, found {len(idx)} vertices")
    pts = [struct.unpack_from("<3f", decoded, st0["offset"] + st0["stride"] * i) for i in idx]
    cx, cz = sum(p[0] for p in pts) / 4, sum(p[2] for p in pts) / 4
    if centre is not None:
        cx, cz = centre[0] * 100.0, centre[1] * 100.0
    ranges = []
    for i, (x, y, z) in zip(idx, pts):
        qu, qv = struct.unpack_from("<2h", decoded, st1["offset"] + st1["stride"] * i + 4)
        u, v = round(qu / 32767.0 * su + ou), round(qv / 32767.0 * sv + ov)
        require(u in (0, 1) and v in (0, 1), f"{material}: quad UVs are not a unit square")
        at = st0["offset"] + st0["stride"] * i
        struct.pack_into("<3f", out, at, cx + (v - 0.5) * across * 100.0, y, cz - (u - 0.5) * along * 100.0)
        ranges.append((at, 12))
    return ranges


def place(out, rec, decoded, material, placements):
    """Move a material's two quads: ``placements`` is [(centre z metres or None to collapse, along m, across m)]
    or [(centre yards, along m, across m, x yards)]; the side of each quad is read from its own z. Returns the
    changed byte ranges."""
    shape = [s for s in rec["shapes"] if s["name"] == OVERLAY_SHAPE]
    require(len(shape) == 1, "the field has no single overlay shape")
    shape = shape[0]
    st0, st1 = _stream(shape, 0), _stream(shape, 1)
    require(st0["stride"] >= 12 and st1["stride"] >= 8, "overlay vertex strides")
    su, sv, ou, ov = struct.unpack_from("<4f", decoded, shape["record_offset"] + 0x30)
    ranges = []
    quads = _quads(rec, decoded, shape, material)
    by_side = {}
    for quad in quads:
        z = sum(struct.unpack_from("<3f", decoded, st0["offset"] + st0["stride"] * i)[2] for i in quad) / 4
        require(abs(z) > 100, f"{material}: a quad sits on midfield")
        by_side["S" if z > 0 else "N"] = quad
    require(set(by_side) == {"N", "S"}, f"{material}: quads are not one per side")
    for side, (centre_yd, along, across, *offset) in placements.items():
        for i in by_side[side]:
            at = st0["offset"] + st0["stride"] * i
            x, y, z = struct.unpack_from("<3f", decoded, at)
            if centre_yd is None:
                cz = struct.unpack_from("<3f", decoded, st0["offset"] + st0["stride"] * by_side[side][0])[2]
                nx, nz = 0.0, cz
            else:
                qu, qv = struct.unpack_from("<2h", decoded, st1["offset"] + st1["stride"] * i + 4)
                u = round(qu / 32767.0 * su + ou)
                v = round(qv / 32767.0 * sv + ov)
                require(u in (0, 1) and v in (0, 1), f"{material}: overlay quad UVs are not a unit square")
                cz = (1 if side == "S" else -1) * centre_yd * YARD_M * 100.0
                nx = (v - 0.5) * across * 100.0 + (offset[0] * YARD_M * 100.0 if offset else 0.0)
                nz = cz - (u - 0.5) * along * 100.0
            struct.pack_into("<3f", out, at, nx, y, nz)
            ranges.append((at, 12))
    return ranges


def rename(out, rec, names, table=None):
    """Rename materials in place (equal UTF-16 length); returns the changed byte ranges."""
    by_name = {m["name"]: m for m in rec["materials"]}
    ranges = []
    for before in names:
        after = (table or RENAMES)[before]
        require(before in by_name, f"the field lacks {before}")
        start = by_name[before]["name_target"]
        source, target = (before + "\0").encode("utf-16le"), (after + "\0").encode("utf-16le")
        require(len(source) == len(target) and bytes(out[start:start + len(source)]) == source,
                f"unexpected {before} material string")
        out[start:start + len(target)] = target
        ranges.append((start, len(target)))
    return ranges


def filled(mark, size):
    """A trimmed mark stretched over a size x size texture inside the clear margin (its quad restores the shape)."""
    import numpy as np
    from . import nfl2k5_super_bowl_walls as walls
    inner = size - 2 * MARGIN
    out = np.zeros((size, size, 4), np.uint8)
    out[MARGIN:MARGIN + inner, MARGIN:MARGIN + inner] = walls.resample(walls.defringe(mark), inner, inner)
    out[out[..., 3] == 0, :3] = 0
    return out


def yard_numbers(style):
    """The plain block yard numbers (LII), the same atlas the home fields use."""
    from PIL import Image
    import numpy as np
    require(style == "block", "unknown yard-number style")
    path = ROOT / "data/nfl2k5_modern_venues_2026/numbers/block.png"
    with Image.open(path) as im:
        require(im.size == (256, 256), "yard-number atlas dimensions differ")
        return np.asarray(im.convert("RGBA")).copy()


def line_strips(lines):
    """[(yards from midfield, ARGB)] of a row's coloured yard lines, south (+z) first. The 20s, 25s and 30s hold the
    colour on the goal side and the one on the midfield side, ``50`` the south and the north one."""
    out = []
    for key, yards in LINE_YARDS.items():
        if key in lines:
            near, far = lines[key] if yards >= 0 else lines[key][::-1]
            out += [(yards + 0.11, near), (yards - 0.11, far)]
    return [(yards, 0xFF000000 | int(rgb, 16)) for yards, rgb in out]


def has_lines(decoded):
    from . import nfl2k5_field_line_stripes as stripes
    return bool(stripes.lines_2004(decoded))


def colour_lines(out, decoded, lines):
    """The program draws up to six coloured strips across the field from the scene's own records (see
    nfl2k5_field_line_stripes). The anniversary fields start from San Francisco's 2004 field, whose red 20s and red and
    blue 50 were on none of these games: the records get the day's colours, or none. Returns the changed ranges."""
    from . import nfl2k5_field_line_stripes as stripes
    from . import nfl2k5_scne_builder as sb
    at = sb._rel(decoded, 0x14)
    table = sb._rel(decoded, at + stripes.MARKER_TABLE)
    strips = line_strips(lines)
    require(len(stripes.lines_2004(decoded)) == 6 and len(strips) <= 6, "the field scene does not have its six line records")
    ranges = [(at + stripes.MARKER_COUNT, 4)]
    struct.pack_into("<i", out, at + stripes.MARKER_COUNT, len(strips))
    for k, (yards, argb) in enumerate(strips):
        record = table + k * stripes.MARKER_SIZE
        struct.pack_into("<f", out, record + 0x18, yards * stripes.YARD_CM)
        struct.pack_into("<I", out, record + 0x2C, argb)
        ranges += [(record + 0x18, 4), (record + 0x2C, 4)]
    return ranges


def dress_field(out, rec, decoded, row, midfield):
    """The parts of the day's field that are not flank marks: the midfield mark at its measured size, the turf's own
    green, the coloured yard lines, and the yard numbers where they were not the usual ones. ``midfield`` is the row's midfield picture.
    Returns (texture indices written, changed vertex ranges, receipt)."""
    import numpy as np
    from . import nfl2k5_modern_metlife as mm
    from . import nfl2k5_modern_venues_2026 as mv
    r = entry(row) or moment(row)
    if r is None or "lines" not in r:
        return [], [], None
    rows, materials = mv.p8_rows(rec), mv.rows_by_material(rec)
    textures = []

    def paint(material, rgba):
        mm.write_p8(out, rec["system_bytes"], rows[materials[material]], rgba, 256)
        textures.append(materials[material])

    ranges = []
    if "midfield_yd" in r:
        size = int(rows[materials["center_logo"]]["width"])
        require(size == int(rows[materials["center_logo"]]["height"]), "the midfield texture is not square")
        paint("center_logo", filled(trim(midfield), size))
        along, across = (v * YARD_M * size / (size - 2 * MARGIN) for v in r["midfield_yd"])
        z, x = r.get("midfield_at", (0.0, 0.0))     # yards from the middle of the field: a flame or a tail pulls a mark off it
        ranges += place_single(out, rec, decoded, "center_logo", along, across, centre=(x * YARD_M, z * YARD_M))
    ranges += colour_lines(out, decoded, r["lines"])
    for material, spot in zip(RENAMES, r.get("spots", ())):
        mark = trim(authored(spot["mark"]))
        along, across = (v * YARD_M * TEXTURE / (TEXTURE - 2 * MARGIN) for v in fitted_box(mark, spot["box_yd"]))
        paint(material, texture(mark))
        ranges += place(out, rec, decoded, material, {
            side: (spot["at"][side][0], along, across, spot["at"][side][1]) if side in spot["at"] else (None, 0.0, 0.0)
            for side in "NS"})
        ranges += rename(out, rec, [material])
    if "turf_gain" in r:
        for material in ("color_premipped", "grass_outside_premipped"):
            turf = mv.read_texture(decoded, rec, rows[materials[material]]).astype(np.float64)
            turf[..., :3] = np.clip(np.round(turf[..., :3] * np.asarray(r["turf_gain"])), 0, 255)
            paint(material, turf.astype(np.uint8))
    if "numbers" in r:
        paint("numbers", yard_numbers(r["numbers"]))
    return textures, ranges, dict(midfield_yd=r.get("midfield_yd"), turf_gain=r.get("turf_gain"), numbers=r.get("numbers"),
                                  lines=r["lines"])


def apply_field(out, rec, decoded, row, marks, *, spec=None):
    """Paint and place the row's flank marks into the decoded field ``out`` (a bytearray copy of ``decoded``).

    ``spec`` replaces the manifest row (a franchise Super Bowl host passes its own). Returns (texture indices
    written, extra changed byte ranges, receipt) or (None, (), None) for a row without flank marks."""
    from . import nfl2k5_modern_metlife as mm
    from . import nfl2k5_modern_venues_2026 as mv
    r = spec if spec is not None else entry(row)
    if r is None:
        return None, (), None
    names = {m["name"] for m in rec["materials"]}
    require(set(RENAMES) <= names and not set(RENAMES.values()) & names, "the field's flank materials differ")
    rows, materials = mv.p8_rows(rec), mv.rows_by_material(rec)
    f = r["flank"]
    marks_by_side = sources(r, marks)
    textures, ranges, slots = [], [], []

    def paint(material, rgba):
        t = rows[materials[material]]
        require((int(t["width"]), int(t["height"])) == (TEXTURE, TEXTURE), f"{material}: texture is not 128 x 128")
        mm.write_p8(out, rec["system_bytes"], t, rgba, 256)
        textures.append(materials[material])

    def size_of(mark):
        along_yd, across_yd = fitted_box(mark, f["box_yd"])
        scale = TEXTURE / (TEXTURE - 2 * MARGIN)
        return along_yd * YARD_M * scale, across_yd * YARD_M * scale, along_yd, across_yd

    if f["kind"] in ("event", "shield"):
        mark, receipt = marks_by_side["both"]
        mark = trim(mark)
        along, across, a_yd, c_yd = size_of(mark)
        paint("AFC_shield", texture(mark))
        ranges += place(out, rec, decoded, "AFC_shield", {s: (f["from_mid_yd"], along, across) for s in "NS"})
        ranges += rename(out, rec, ["AFC_shield"])
        slots.append(dict(receipt, material=RENAMES["AFC_shield"], sides="NS", along_yd=round(a_yd, 2),
                          across_yd=round(c_yd, 2)))
    else:
        for material, side, other in (("AFC_shield", "S", "N"), ("NFC_shield", "N", "S")):
            mark, receipt = marks_by_side[side]
            mark = trim(mark)
            along, across, a_yd, c_yd = size_of(mark)
            paint(material, texture(mark))
            ranges += place(out, rec, decoded, material, {side: (f["from_mid_yd"], along, across),
                                                          other: (None, 0.0, 0.0)})
            slots.append(dict(receipt, material=RENAMES[material], sides=side, along_yd=round(a_yd, 2),
                              across_yd=round(c_yd, 2)))
        ranges += rename(out, rec, ["AFC_shield", "NFC_shield"])
    return textures, ranges, dict(row=row, event=r["event"], flank=f["kind"], from_mid_yd=f["from_mid_yd"],
                                  slots=slots)


def user_art_lines(receipts):
    """Build-log lines: the field flank marks filled from the bundled real logos or the user's folder."""
    filled, bundled = {}, {}
    for rec in receipts:
        for s in rec.get("slots", ()):
            if s["source"] == "user_art":
                filled.setdefault(s.get("note") or s["key"], set()).add(rec["event"])
            elif s["source"] == "bundled_logo":
                bundled.setdefault(s.get("note") or s["key"], set()).add(rec["event"])
    lines = []
    if filled:
        lines.append("Super Bowl fields: flank marks filled from your folder: " + "; ".join(
            f"{name} ({', '.join(sorted(events))})" for name, events in sorted(filled.items())))
    if bundled:
        lines.append("Super Bowl fields: flank marks filled from the bundled real logos: " + "; ".join(
            f"{name} ({', '.join(sorted(events))})" for name, events in sorted(bundled.items())))
    if not lines:
        lines.append("Super Bowl fields: the flank marks use the authored art")
    return lines
