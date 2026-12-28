"""Stadium light: sun, shade, sky, bounce and floodlights in the vertex colours of every stadium (EXPERIMENTAL).

The game has no light of its own on a stadium: what a wall, a seat row or the crowd shows is its texture times the
colour stored in each vertex. This module writes those colours from a ray-traced bake of the stadium the bundle carries
(``tools/nfl2k5_stadium_light_bake.py``): the sun at the real building's bearing for a 1 pm (day bundles) or 4 pm
(afternoon bundles) kickoff, the shade under decks and roofs, light bounced off the turf and the stands, overcast light
for rain and snow, and floodlights at night. The field's grass, painted numbers and logos take the same shade from
the game's own field shadow texture, which retail has in the afternoon bundles only and every bundle gets here.

The bake is offline (it needs numba) and ships as data, one pair per stadium in ``data/nfl2k5_stadium_light``:
``sNN.png``, a grey PNG that is no picture but one byte per vertex (an index into a small table of light colours) and the
field's shade, and ``sNN.json`` with the tables, the place of each layer and the key of the scene it belongs to.
Everything stored is calculated by the bake: sun, shade, sky, bounce, floodlights. What the 2004 artists painted into the
vertices (dark doorways, dirt, the ground's own tone) is never stored: the step reads it off the retail disc the user
chose and multiplies it in here (``times``). The step only looks a scene up and writes the bytes, in whole numbers, so
the result is the same on every platform, no scene gets another building's light (a changed model has another key and
keeps its colours until it is baked again) and no size changes: the scene is refit in its fixed span, on fewer light
steps when the span is tight.
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
from pathlib import Path

OWNER = "nfl2k5_stadium_light"
LABEL = "EXPERIMENTAL / UNWITNESSED"
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_stadium_light"
VENUES_PATH = DATA_DIR / "venues.json"
SCHEMA = "nfl2k5_stadium_light/v2"
FILES = re.compile(r"(s\d\d)(_full)?\.json")
SHEET_WIDTH = 512                               # of the PNG sheets: layers lie one behind the other, row by row
UNIT = 64                                       # a stored light that is still to be multiplied counts in 1/64 of a step
SEAT = re.compile(r"seat|crowd|^chair", re.I)
KEEP = 0                                        # palette index 0: this vertex keeps the colour it has
SCENES = ("stadium", "field")
#: a stadium may ship in two shapes: the one in retail's span, and the full-size scene of nfl2k5_stadium_room (Highmark
#: Stadium; small builds keep the other). The light of the second is stored under this ending, with its own key.
FULL = "+full"


class StadiumLightError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise StadiumLightError("stadium light: " + message)


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def _ml():
    from . import nfl2k5_modern_metlife as ml
    return ml


def venues():
    return json.loads(VENUES_PATH.read_text(encoding="utf-8"))


def left_unshaded():
    """The files (s03dd) that take no added field shadow on a disc without the 128 MB memory: venues.json's
    ``no_added_shadow_at_64_mb``. The picture is 65,536 pixels and their colours in the game's memory; there the
    pregame pictures need that room."""
    return frozenset((venues().get("no_added_shadow_at_64_mb") or {}).get("files") or ())


def original_light():
    """{stadium: why} of the stadiums that keep their original boards at 64 MB, and so the game's own light: venues.json's
    ``original_light_at_64_mb``."""
    row = venues().get("original_light_at_64_mb") or {}
    return {venue: row.get("why") or "no reason given" for venue in row.get("stadiums") or ()}


def small_memory(xbe):
    """True for a program without the 128 MB start-up: the 64 MB edition. Anything the check does not know counts as big."""
    from . import nfl2k5_k128 as memory
    return memory.read_settings(xbe)["status"] == "retail"


def enabled():
    """False only when venues.json says so ("enabled": false): a release without the new light is a decision that stands in
    the receipt. A missing light file is not a decision; mod_build stops a release build on it."""
    return venues().get("enabled", True) is not False


# --- where the colours live --------------------------------------------------------------------------------------

def colour_slots(rec):
    """[(shape name, vertex count, position (offset, stride), colour (offset, stride))] in the scene's shape order."""
    out = []
    for shape in rec["shapes"]:
        colour = next((a for a in shape["attribute_descriptors"] if a["format_name"] == "D3DCOLOR"), None)
        if colour is None:
            continue
        s, p = shape["vertex_streams"][colour["stream_index"]], shape["vertex_streams"][0]
        out.append((shape["name"], shape["vertex_count"], (p["offset"], p["stride"]),
                    (s["offset"] + colour["byte_offset"], s["stride"])))
    return out


def geometry_key(rec, decoded, first=None):
    """SHA-256 over every lit shape's name, vertex count and positions: the building, not its paint. ``first``: only the
    first so many shapes."""
    h = hashlib.sha256()
    for name, n, (at, stride), _c in colour_slots(rec)[:first]:
        h.update(f"{name}:{n}:{stride};".encode())
        h.update(bytes(decoded[at:at + n * stride]))
    return h.hexdigest()


#: the points of the ``field`` scene that get light: the ground outside the lines and the white border's eight corners, which
#: come first among the painted graphics. Turf, numbers and logos are darkened by the shadow texture, so field art may add,
#: move or drop any of them.
FIELD_POINTS = {"Outside_grass": None, "D_graphic_overlays": 8}


def field_points(rec, decoded):
    """(mask of those points over all points of the scene, SHA-256 of their positions)."""
    import numpy as np
    h, mask = hashlib.sha256(), []
    for name, n, (at, stride), _c in colour_slots(rec):
        take = min(n, FIELD_POINTS[name] or n) if name in FIELD_POINTS else 0
        mask.append(np.arange(n) < take)
        if take:
            h.update(f"{name}:{take}:{stride};".encode())
            h.update(bytes(decoded[at:at + take * stride]))
    return np.concatenate(mask), h.hexdigest()


LATE_SIGN = "late_sign"
#: late pieces that close a gap in a floor or a ledge: they take the light of the nearest point of the same material
COVER = LATE_SIGN + "_cover"


def on_scene(light, rec, decoded, scene):
    """The stored light for every point of this very scene, or None when it was made for another shape."""
    import numpy as np
    head, palette, indices = light
    if scene != "field":
        if head["key"] == geometry_key(rec, decoded):
            return light
        # Signs put up after the light was made: shapes behind the ones it knows, which keep their own colours. Only by
        # name: any other new shape means the building was changed, and its light has to be made again.
        slots = colour_slots(rec)
        total = np.cumsum([n for _name, n, _p, _c in slots])
        known = np.flatnonzero(total == len(indices))
        if not len(known) or not all(name.startswith(LATE_SIGN) for name, *_ in slots[int(known[0]) + 1:]) \
                or head["key"] != geometry_key(rec, decoded, int(known[0]) + 1):
            return None
        return head, palette, np.concatenate([indices, np.full(int(total[-1]) - len(indices), KEEP, np.uint8)])
    mask, key = field_points(rec, decoded)
    if key != head["key"]:
        return None
    require(int(mask.sum()) == len(indices), "the light has another vertex count")
    out = np.full(len(mask), KEEP, np.uint8)
    out[mask] = indices
    return head, palette, out


def read_colours(rec, decoded):
    """(n, 4) uint8 BGRA of all vertices in slot order."""
    import numpy as np
    parts = []
    for _name, n, _p, (at, stride) in colour_slots(rec):
        a = np.frombuffer(bytes(decoded[at:at + (n - 1) * stride + 4]), np.uint8)
        parts.append(a[np.arange(n)[:, None] * stride + np.arange(4)])
    return np.concatenate(parts)


def write_colours(rec, decoded, bgr, mask):
    import numpy as np
    out = np.frombuffer(bytes(decoded), np.uint8).copy()
    k = 0
    for _name, n, _p, (at, stride) in colour_slots(rec):
        m = np.flatnonzero(mask[k:k + n])
        out[at + m[:, None] * stride + np.arange(3)] = bgr[k:k + n][m]
        k += n
    require(k == len(mask), "the light has another vertex count")
    return out.tobytes()


# --- the baked data ----------------------------------------------------------------------------------------------

def pack(indices, palette, key, note):
    """One stored light: (head, one byte per vertex). The head's ``palette`` is hex text, 2 or 4 digits a value (index 0:
    unused), ``unit`` how many of its values make one colour step, ``times`` what of the user's own disc the step still
    multiplies in: "marks" (paint_marks), "colour" (the vertex colour itself) or nothing."""
    import numpy as np
    palette, indices = np.asarray(palette, np.int64), np.asarray(indices, np.uint8)
    unit = note.get("unit", 1)
    require(palette.shape[1] == 3 and len(palette) <= 256 and int(indices.max(initial=0)) < len(palette)
            and int(palette.max(initial=0)) < (256 if unit == 1 else 65536), "bad light")
    digits = 2 if unit == 1 else 4
    return dict(note, unit=unit, key=key, vertices=len(indices),
                palette="".join(f"{int(v):0{digits}x}" for v in palette.reshape(-1))), indices.tobytes()


def unpack(head, body):
    import numpy as np
    digits, text = 2 if head["unit"] == 1 else 4, head["palette"]
    require(len(body) == head["vertices"] and len(text) % (3 * digits) == 0, "the light data is cut short")
    palette = np.array([int(text[k:k + digits], 16) for k in range(0, len(text), digits)], np.int64).reshape(-1, 3)
    indices = np.frombuffer(body, np.uint8)
    require(int(indices.max(initial=0)) < len(palette), "the light data names a colour it does not have")
    return head, palette.astype(np.uint8) if digits == 2 else palette, indices


def kept():
    """{stadium: why} of every stadium that keeps the light it had, by decision: ``"light": false`` with a ``why`` in its row."""
    return {venue: row.get("why") or "no reason given" for venue, row in sorted(venues()["venues"].items())
            if row.get("light", True) is False}


def missing(folder=DATA_DIR):
    """The files of the light this Studio should carry and does not, or carries changed. Every stadium of venues.json has
    a pair, and a second one when its row says ``full``; a row with ``light: false`` keeps the game's own on purpose."""
    folder, gone = Path(folder), []
    for venue, row in sorted(venues()["venues"].items()):
        for stem in ([venue] + [f"{venue}_full"] * bool(row.get("full"))) if row.get("light", True) is not False else []:
            try:
                doc = json.loads((folder / f"{stem}.json").read_text(encoding="utf-8"))
                require(doc.get("schema") == SCHEMA and doc.get("stadium") == stem and bool(doc.get("layers")), "another list")
            except (OSError, ValueError, AttributeError):
                gone.append(f"{stem}.json")
                continue
            try:
                require(sha((folder / f"{stem}.png").read_bytes()) == doc.get("sheet_sha256"), "another sheet")
            except (OSError, ValueError):
                gone.append(f"{stem}.png")
    return gone


def available(folder=DATA_DIR):
    """True when no stadium's light is missing or damaged."""
    return not missing(folder)


class Lights:
    """The shipped lights: ``get(bundle name, scene name)`` -> (head, palette, indices) or None."""

    def __init__(self, folder=DATA_DIR):
        self.folder, self.sheets, self.docs = Path(folder), {}, {}
        for f in sorted(self.folder.glob("s*.json")):
            if FILES.fullmatch(f.name) and not (self.folder == DATA_DIR and f.name[:3] in kept()):     # the list beats leftovers
                doc = json.loads(f.read_text(encoding="utf-8"))
                require(doc.get("schema") == SCHEMA, f"unsupported light data: {f.name}")
                self.docs.update({name: (f.stem, doc["sheet_sha256"], row) for name, row in doc["layers"].items()})
        self.names = set(self.docs)

    def sheet(self, stem, digest):
        if stem not in self.sheets:
            import io
            from PIL import Image
            data = (self.folder / f"{stem}.png").read_bytes()
            require(sha(data) == digest, f"{stem}.png is not the sheet its list describes")
            with Image.open(io.BytesIO(data)) as im:
                require(im.mode == "L" and im.width == SHEET_WIDTH, f"{stem}.png is not a light sheet")
                self.sheets = {stem: im.tobytes()}                        # one at a time: bundles come sorted by stadium
        return self.sheets[stem]

    def layer(self, name):
        """(head, bytes) of one layer, or None."""
        if name not in self.names:
            return None
        stem, digest, row = self.docs[name]
        body = self.sheet(stem, digest)[row["at"]:row["at"] + row["size"]]
        require(len(body) == row["size"], f"{name}: the sheet is cut short")
        return row, body

    def get(self, bundle, scene, ending=""):
        row = self.layer(f"{bundle[:5]}{ending}.{scene}")
        return None if row is None else unpack(*row)

    def turf(self, bundle, ending=""):
        row = self.layer(f"{bundle[:5]}{ending}.turf")
        require(row is None or len(row[1]) == TURF_ROWS * TURF_COLUMNS, "unsupported turf light")
        return row

    def ending(self, bundle, data):
        """Which of the bundle's two lights belongs to the stadium in ``data``: ``FULL`` or the plain one."""
        full = self.get(bundle, "stadium", FULL)
        if full is None:
            return ""
        ml = _ml()
        return FULL if full[0]["key"] == geometry_key(*ml._scene(data, ml.bundle_scenes(data)["stadium"])) else ""

    def bundles(self):
        return sorted({n[:5] + ".iff" for n in self.names})


def coarser(palette, indices, keep):
    """The same light on at most ``keep`` colours: neighbours in brightness merge (fewer steps pack smaller)."""
    import numpy as np
    n = len(palette) - 1
    if n <= keep:
        return palette, indices
    luma = palette[1:].astype(np.int64) @ np.array([3, 6, 1])
    order = np.argsort(luma, kind="stable")
    rank = np.empty(n, np.int64)
    rank[order] = np.arange(n)
    group = rank * keep // n
    use = np.bincount(indices, minlength=len(palette))[1:].astype(np.int64) + 1
    out = np.zeros((keep + 1, 3), np.uint8)
    for g in range(keep):
        m = group == g
        out[g + 1] = (palette[1:][m].astype(np.int64) * use[m][:, None]).sum(0) // use[m].sum()
    remap = np.concatenate([[0], group + 1]).astype(np.uint8)
    return out, remap[indices]


def groups(values, keep):
    """Which of at most ``keep`` groups of like colours each row of ``values`` (n, 3 whole numbers) falls into. The group
    with the largest squared error is cut at its mean across its widest channel until there are enough; whole numbers
    only, so every platform cuts alike."""
    import numpy as np
    colours, where, count = np.unique(np.asarray(values, np.int64), axis=0, return_inverse=True, return_counts=True)
    where = where.reshape(-1)
    label = np.arange(len(colours))
    if len(colours) <= keep:
        return label[where]

    def error(rows):
        """(squared error, channel, the sum and the number that make its mean) of one group."""
        v, n = colours[rows], count[rows]
        total, number = (v * n[:, None]).sum(0), int(n.sum())
        # number times the squared error, a whole number, then back to the scale of one vertex
        spread = [(number * int((v[:, k] * v[:, k] * n).sum()) - int(total[k]) ** 2) // number for k in range(3)]
        k = max(range(3), key=lambda c: (spread[c], -c))
        return spread[k], k, int(total[k]), number
    boxes = [np.arange(len(colours))]
    errors = [error(boxes[0])]
    while len(boxes) < keep:
        i = max(range(len(boxes)), key=lambda b: (errors[b][0], -b))
        if errors[i][0] <= 0:
            break
        _e, k, total, number = errors[i]
        low = colours[boxes[i], k] * number <= total
        if low.all():                                                       # rounding left no colour above the mean
            errors[i] = (0, *errors[i][1:])
            continue
        rows = boxes[i]
        boxes[i], errors[i] = rows[low], error(rows[low])
        boxes.append(rows[~low])
        errors.append(error(rows[~low]))
    for g, rows in enumerate(boxes):
        label[rows] = g
    return label[where]


def means(values, group):
    """The rounded mean colour of every group."""
    import numpy as np
    v = np.asarray(values, np.int64)
    n = np.bincount(group)
    total = np.zeros((len(n), 3), np.int64)
    np.add.at(total, group, v)
    return (2 * total + n[:, None]) // (2 * n[:, None])


def fewer(rgb, use, keep):
    """The colours of ``use`` on at most ``keep`` colours."""
    out = rgb.copy()
    if use.any():
        group = groups(rgb[use], keep)
        out[use] = means(rgb[use], group)[group]
    return out


# --- what the 2004 disc paints into the vertices: read off the user's own disc, never shipped --------------------------

def originals(rec, decoded, retail_rec, retail_decoded, values):
    """``values`` (one row per vertex of the retail scene) for the vertices of the shapes this scene still has from the
    retail disc (same name, same place in the list of that name, same positions); full (1.0) for every other shape."""
    import numpy as np
    old, k = {}, 0
    for name, n, (at, stride), _c in colour_slots(retail_rec):
        old.setdefault(name, []).append((bytes(retail_decoded[at:at + n * stride]), k, n))
        k += n
    require(k == len(values), "the retail scene has another vertex count")
    parts, seen = [], {}
    for name, n, (at, stride), _c in colour_slots(rec):
        i = seen[name] = seen.get(name, -1) + 1
        rows = old.get(name, [])
        here, first = bytes(decoded[at:at + n * stride]), (FIELD_POINTS.get(name) or 0) * stride
        if i < len(rows) and rows[i][0] == here:
            parts.append(values[rows[i][1]:rows[i][1] + n])
            continue
        parts.append(np.ones((n, *values.shape[1:])))
        if first and i < len(rows) and rows[i][0][:first] == here[:first]:       # field art moved the logos, not the border
            parts[-1][:first // stride] = values[rows[i][1]:rows[i][1] + first // stride]
    return np.concatenate(parts)


def cover_light(chunk, rec, decoded, rgb, use):
    """(rgb, use) with every point of a COVER shape in the light of the nearest lit point of the same material."""
    import numpy as np
    from . import nfl2k5_scne_builder as sb
    slots = colour_slots(rec)
    if not any(name.startswith(COVER) for name, *_rest in slots):
        return rgb, use
    sc = sb.parse(decoded, chunk.system_bytes, secondary=True)
    lit = {name for name, *_rest in slots}
    places, points, k = [], {}, 0
    for shape in (x for x in sc.shapes if x.name in lit):
        places.append(np.array(sb.shape_positions(shape), float).reshape(-1, 3))
        for sub in shape.submeshes:
            v = np.array(_drawn(sub.words, struct.unpack_from("<H", sub.record, 0x7C)[0]), int) + k
            points.setdefault(sub.material, ([], []))[shape.name.startswith(COVER)].append(v)
        k += shape.vertex_count
    require(k == len(rgb), "the light has another vertex count")
    P, rgb, use = np.concatenate(places), rgb.copy(), use.copy()
    for known, new in points.values():
        if not new:
            continue
        known = np.concatenate(known) if known else np.zeros(0, int)
        known = known[use[known]]
        require(len(known), "a cover has no lit neighbour of its material")
        for v in np.concatenate(new):
            rgb[v] = rgb[known[((P[known] - P[v]) ** 2).sum(1).argmin()]]
            use[v] = True
    return rgb, use


def _drawn(words, primary):
    """The vertices a submesh really draws (its strips' zero-area joints do not count)."""
    from . import nfl2k5_scne_builder as sb
    out = set()
    try:
        prims = sb.decode_words(words[:4 * primary])
    except Exception:  # noqa: BLE001 - an unreadable command list draws nothing here, as in the bake
        return []
    for mode, ix in prims:
        if mode == 6:
            tris = [ix[k:k + 3] for k in range(len(ix) - 2)]
        elif mode == 5:
            tris = [ix[k:k + 3] for k in range(0, len(ix) - 2, 3)]
        elif mode == 7:
            tris = [(ix[0], ix[k], ix[k + 1]) for k in range(1, len(ix) - 1)]
        elif mode == 8:
            tris = [t for k in range(0, len(ix) - 3, 4) for t in ((ix[k], ix[k + 1], ix[k + 2]), (ix[k], ix[k + 2], ix[k + 3]))]
        elif mode == 9:
            tris = [t for k in range(0, len(ix) - 3, 2) for t in ((ix[k], ix[k + 1], ix[k + 2]), (ix[k + 1], ix[k + 3], ix[k + 2]))]
        else:
            tris = []
        for a, b, c in tris:
            if a != b and b != c and a != c:
                out.update((a, b, c))
    return sorted(out)


def paint_marks(chunk, rec, decoded):
    """How dark the artists painted a vertex against its material's usual colour (0.45..1), for a retail scene."""
    import numpy as np
    from . import nfl2k5_scne_builder as sb
    luma = read_colours(rec, decoded)[:, :3].astype(float) @ np.array([.11, .59, .3])
    out, k = np.ones(len(luma)), 0
    sc = sb.parse(decoded, chunk.system_bytes, secondary=True)
    for shape in sc.shapes:
        for sub in shape.submeshes:
            v = _drawn(sub.words, struct.unpack_from("<H", sub.record, 0x7C)[0])
            material = sc.materials[sub.material].name or ""
            if v and material != "crowd" and not SEAT.search(material):
                v = np.array(v) + k
                top = np.percentile(luma[v], 80)
                if top > 40:
                    out[v] = np.clip((luma[v] / top) ** .5, .45, 1)
        k += shape.vertex_count
    require(k == len(out), "the retail scene has another vertex count")
    return out


def ground_rules(settings=None):
    """What an earlier step of the build may have made of the ground's vertex colour before the light: nothing, or one of
    Modern colour's two rules under the user's settings (nfl2k5_modern_color.transform_field_span)."""
    from . import nfl2k5_modern_color as colour
    doc = colour.normalize_settings(settings)

    def graded(name, c):
        if c in colour.VERTEX_TINTS:
            return colour.corrected_tint(c, doc)
        red, green, blue, alpha = c
        if name == "Outside_grass" and red == green == blue and red < 255 and alpha == 255:
            keep = 255 - (255 - red) * colour.control_value(doc, "outside.falloff")
            return (round(colour.blend(red, keep, colour.strength(doc))),) * 3 + (255,)
        return c

    def linked(name, c):
        return colour.linked_outside_tint(c, doc) if name == "Outside_grass" else graded(name, c)
    return (lambda name, c: c), graded, linked


def ground_colours(retail_rec, retail_decoded, settings=None):
    """The (n, 3) RGB the ground had before the light, one candidate per rule, each read off the retail disc."""
    import numpy as np
    from . import nfl2k5_modern_color as colour
    old = read_colours(retail_rec, retail_decoded)[:, [2, 1, 0, 3]]
    for rule in ground_rules(settings):
        new, k = old[:, :3].copy(), 0
        for name, n, _p, _c in colour_slots(retail_rec):
            if name in colour.GRASS_SHAPES + colour.OVERLAY_SHAPES:
                kinds, where = np.unique(old[k:k + n], axis=0, return_inverse=True)
                new[k:k + n] = np.array([rule(name, tuple(int(v) for v in c))[:3] for c in kinds], np.uint8)[where.reshape(-1)]
            k += n
        yield new


def scene_colours(rec, decoded, chunk_name, light, retail, keep, ground=None):
    """((n, 3) uint8 RGB, which vertices) one stored light gives this scene, on at most ``keep`` colours. ``retail``:
    the same bundle of the retail disc, needed when the light says ``times``. ``ground``: the colour the ground had
    before the light (ground_colours), when it is not simply the retail one."""
    import numpy as np
    head, palette, indices = light
    if not head.get("times"):
        p, ix = coarser(palette, indices, keep)
        return p[ix], ix != KEEP
    require(retail is not None, "this light needs the original disc beside the copy")
    ml = _ml()
    chunk = ml.bundle_scenes(retail)[chunk_name]
    rrec, rdec = ml._scene(retail, chunk)
    if head["times"] == "marks":
        values = np.round(paint_marks(chunk, rrec, rdec) * 4096) / 4096
    else:
        require(head["times"] == "colour", "unsupported light data")
        values = (read_colours(rrec, rdec)[:, 2::-1] if ground is None else ground) / 255.0
    factor = np.round(originals(rec, decoded, rrec, rdec, values) * 1044480).astype(np.int64)      # 4096 x 255: whole numbers
    if factor.ndim == 1:
        factor = factor[:, None]
    whole = head["unit"] * 1044480
    rgb = np.minimum((palette[indices] * factor * 2 + whole) // (2 * whole), 255).astype(np.uint8)
    use = indices != KEEP
    return fewer(rgb, use, keep), use


# --- the field's shadow texture ---------------------------------------------------------------------------------------
# The game lays a TXTR named ``shadow`` over the field (nfl2k5_stadium_shadow: 0.7345 m a texel, turf, logos and numbers
# alike). Retail carries one in the afternoon bundles only; here every bundle gets one: the sun through roofs, trusses
# and glass by day, the floodlights' pools at night. It goes right behind the stadium scene, which gives up the few
# kilobytes, so no other chunk moves and the bundle keeps its size.

TURF_ROWS, TURF_COLUMNS = 164, 80                # nfl2k5_stadium_shadow's window: rows along z, columns along x


#: An alpha near 255 makes the layer's own alpha 0 and the game drops those pixels, so the turf there comes out BRIGHTER
#: (seen in game, 2026-12-22).
TURF_MAX = 204
#: what a retail shadow texel darkens by in the late afternoon, measured in game (254 -> 0.45 of the light is left)
RETAIL_SHADOW = 0.55
#: With nfl2k5_stadium_sun's shader words the layer darkens twice: the turf under it, and the light part of its own grass
#: detail. Bands of known alpha on Buffalo's field in the running game (12/22) left 0.77, 0.56, 0.44, 0.31 and 0.21 of the
#: turf's light at alpha 40, 80, 106, 140 and 170: k (1 - DETAIL (1 - k)) with k = 1 - alpha/255, within 0.02.
DETAIL = 0.58


def shadow_left(alpha):
    """The share of the turf's light a shadow alpha leaves in the game."""
    k = 1 - alpha / 255
    return k * (1 - DETAIL * (1 - k))


def shadow_alpha(left):
    """The alpha that leaves this share of the turf's light (shadow_left's inverse)."""
    import numpy as np
    c = 1 - DETAIL
    return (1 - (np.sqrt(c * c + 4 * DETAIL * np.clip(left, 0, 1)) - c) / (2 * DETAIL)) * 255


#: a field that lies mostly in the shade is exposed for the shade, as a broadcast does: its mean darkening stays below this
TURF_MEAN = 0.28


def expose_turf(dark, field=None):
    """The darkening (0..1 of the turf's light) with its mean over the field held below TURF_MEAN."""
    import numpy as np
    return dark * min(1.0, TURF_MEAN / max(float(np.mean(dark if field is None else field)), 1e-6))


def _swap_palette(data, chunk, old, palette, change):
    """``data`` with the texture's 256 palette colours at ``palette`` passed through ``change`` ((256, 4) BGRA -> the same).
    The packed stream keeps its tokens, so nothing is compressed again; a copy that no longer fits becomes literals."""
    import numpy as np
    tx = _ml()._tools()[0]
    import nfl_vc_lz_fill as fill                                            # beside nfl_txtr in tools/
    span = bytes(data[chunk.offset:chunk.offset + 32 + chunk.stored_size])
    new = np.frombuffer(old, np.uint8).copy()
    new[palette:palette + 1024] = change(new[palette:palette + 1024].reshape(256, 4).copy()).reshape(-1)
    new = new.tobytes()
    size, tag, bits, tokens = fill.parse_tokens(span[32:])
    at, out = 0, []
    for token in tokens:
        n = 1 if token[0] == "L" else token[2]
        piece = new[at:at + n]
        if token[0] == "L" or any(new[at + k - token[1]] != piece[k] for k in range(n)):
            out.extend(("L", b) for b in piece)
        else:
            out.append(token)
        at += n
    stream = fill.serialize(size, tag, bits, out)
    require(len(stream) <= chunk.stored_size, "the recoloured texture does not fit its room")
    body = span[:32] + stream + bytes(chunk.stored_size - len(stream))
    tx.check_vc_lz_native(body[32:], chunk.stored_size, tx.HEADER.unpack_from(span, 0)[5], new)
    result = bytes(data[:chunk.offset]) + body + bytes(data[chunk.offset + len(body):])
    require(len(result) == len(data), "the bundle changed size")
    return result


def rescale_shadow(data):
    """(bundle of the same size, state): a shadow texture made for the retail shader, scaled to the same look under the
    new one. Only the palette's alpha bytes change."""
    import numpy as np
    from . import nfl2k5_stadium_shadow as shadow
    found = shadow.shadow_chunk(data)
    if found is None:
        return bytes(data), "no_shadow"
    chunk = found[0]
    old = bytes(_ml()._tools()[0].decode_chunk(data, chunk)[0])
    field = shadow.read_alpha(data)[128 - 77:128 + 77, 128 - 33:128 + 33] / 255 * RETAIL_SHADOW

    def change(colours):
        colours[:, 3] = np.round(shadow_alpha(1 - expose_turf(colours[:, 3] / 255 * RETAIL_SHADOW, field))).astype(np.uint8)
        return colours
    result = _swap_palette(data, chunk, old, chunk.system_bytes + shadow_layout()[1], change)
    require(shadow.read_alpha(result).max() <= 140, "the scaled shadow does not read back")
    return result, "scaled"


#: the only stadium whose dry late afternoon sky is mustard from the zenith's edge to the horizon (retail; every other
#: stadium shares the purple sunset, which stays)
MUSTARD_SKY = {"s10ad.iff": "f78218508a69455346cabd3f4cffe5da55779fa4"}


def calm_sky(rgb):
    """Late afternoon instead of mustard: the blue stays, greyish tan goes to blue grey, clouds to a soft light grey, and the deep orange
    at the horizon to a light gold and peach of under a third of its saturation. (n, 3) floats."""
    import numpy as np
    warmth = np.clip((rgb[:, 0] - rgb[:, 2] + 45) / 110, 0, 1)[:, None]         # 0: blue sky, untouched
    deep = np.clip((rgb[:, 0] - rgb[:, 2] - 45) / 95, 0, 1)[:, None]           # 1: the orange band
    grey = (rgb @ np.array([.30, .59, .11]))[:, None]
    light = np.clip((grey - 120) / 100, 0, 1)
    pale = np.array([132., 158., 194.]) * (1 - light) + np.array([214., 211., 206.]) * light
    band = np.array([188., 166., 146.]) * (1 - light) + np.array([232., 210., 178.]) * light
    return np.clip(rgb * (1 - warmth) + (pale * (1 - deep) + band * deep) * warmth, 0, 255)


def calm_bundle_sky(data):
    """(bundle of the same size, state) with the mustard sky recoloured; any other sky is left alone."""
    import numpy as np
    tx = _ml()._tools()[0]
    for chunk in tx.parse_chunks(data, allow_trailing=True):
        if chunk.kind != "TXTR":
            continue
        old = bytes(tx.decode_chunk(data, chunk)[0])
        info = tx.parse_texture(old, chunk)
        if info.name != "sky":
            continue
        rgba = tx.texture_to_rgba(old, chunk, info)
        if hashlib.sha1(rgba).hexdigest() not in MUSTARD_SKY.values():
            return bytes(data), "kept"

        def change(colours):                                                 # stored blue, green, red, alpha
            colours[:, :3] = np.round(calm_sky(colours[:, 2::-1].astype(float))).astype(np.uint8)[:, ::-1]
            return colours
        return _swap_palette(data, chunk, old, _palette_at(old, rgba, chunk, info), change), "calmed"
    return bytes(data), "no_sky"


#: rows of the 256-row sky picture. The game lays it over the whole screen by the camera's tilt (0x9E1A0: 4.8 pictures a
#: full turn, row 248 stands at the horizon) and stretches its last row over all that lies lower: in an outside shot that was
#: a wide gray band. From HAZE_FROM to HAZE_FULL the picture goes over into the haze the far ground ends in; from SKY_FOOT
#: on its own rows are the dark foot and count as the sky above it. Over the rims of the stands (rows up to 219) nothing changes.
HAZE_FROM, SKY_FOOT, HAZE_FULL = 220, 232, 250


def haze_sky(rgb, haze):
    """(256, 256, 3) uint8 sky picture with its foot in ``haze`` (three whole numbers), in whole numbers."""
    import numpy as np

    def ease(k):                                                                 # 0..1024, slow at both ends
        k = np.clip(k, 0, 1024)
        return k * k * (3072 - 2 * k) // (1024 * 1024)
    y = np.arange(256, dtype=np.int64)
    foot = ease((y - SKY_FOOT + 10) * 1024 // 10)[:, None, None]
    pale = ease((y - HAZE_FROM) * 1024 // (HAZE_FULL - HAZE_FROM))[:, None, None]
    part = np.asarray(rgb, np.int64)
    held = part[SKY_FOOT - 14:SKY_FOOT - 6].reshape(-1, 3).sum(0) // (8 * part.shape[1])
    above = part * (1024 - foot) + held * foot
    out = (above * (1024 - pale) + np.array([int(v) for v in haze], np.int64) * 1024 * pale + 524288) // 1048576
    return np.where((y < HAZE_FROM)[:, None, None], part, out).astype(np.uint8)


def _haze_colours(rgb, keep):
    """The picture on at most 256 colours (exact where it can be): (indices, (n, 3) colours). ``keep``: rows whose colours may only
    give way to a near neighbour's."""
    import numpy as np
    low, count = np.unique(rgb[keep:].reshape(-1, 3), axis=0, return_counts=True)
    high = np.unique(rgb[:keep].reshape(-1, 3), axis=0).astype(np.int64)

    def far(a, b):
        return ((a[:, None].astype(np.int64) - b[None]) ** 2).sum(2)
    while len(high) > 228 and len(low) > 256 - len(high):                        # room for the haze: the nearest pair becomes one
        d = far(high, high) + np.eye(len(high), dtype=np.int64) * (1 << 30)
        a, _b = divmod(int(d.argmin()), len(high))
        high = np.delete(high, a, axis=0)
    colours = high
    order = np.argsort(-count, kind="stable")                                    # the even rows of the haze come first
    left = low[order]
    while len(colours) < 256 and len(left):
        gap = far(left, colours).min(1)
        if not gap.any():
            break
        k = int((gap * np.minimum(count[order], 256)).argmax())
        colours = np.concatenate([colours, left[k:k + 1].astype(np.int64)])
    flat, back = np.unique(rgb.reshape(-1, 3), axis=0, return_inverse=True)
    near = far(flat, colours).argmin(1)
    return near[back.reshape(-1)].reshape(rgb.shape[:2]).astype(np.uint8), colours.astype(np.uint8)


def haze_bundle_sky(data, haze):
    """(bundle of the same size, state): the sky picture of a stadium with our far surroundings goes over into their haze."""
    import numpy as np
    tx = _ml()._tools()[0]
    for chunk in tx.parse_chunks(data, allow_trailing=True):
        if chunk.kind != "TXTR":
            continue
        old = bytes(tx.decode_chunk(data, chunk)[0])
        info = tx.parse_texture(old, chunk)
        if info.name != "sky":
            continue
        require((info.width, info.height, len(old) - chunk.system_bytes) == (256, 256, 65536 + 1024), "the sky picture has another size")
        rgba = np.frombuffer(tx.texture_to_rgba(old, chunk, info), np.uint8).reshape(256, 256, 4)
        haze = np.round(np.asarray(haze, float)).astype(np.int64)
        if (np.abs(rgba[HAZE_FULL:, :, :3].astype(np.int64) - haze) <= 3).all():
            return bytes(data), "kept"
        at = _palette_at(old, rgba.tobytes(), chunk, info)
        pixels = chunk.system_bytes if at != chunk.system_bytes else chunk.system_bytes + 1024
        span = bytes(data[chunk.offset:chunk.offset + 32 + chunk.stored_size])
        picture = haze_sky(rgba[..., :3], haze)
        for even in (False, True):                                               # a tight room: the last wisps in the haze go
            if even:
                picture[HAZE_FROM:] = (picture[HAZE_FROM:].astype(np.int64).sum(1, keepdims=True) + 128) // 256
            indices, colours = _haze_colours(picture, HAZE_FROM)
            table = np.zeros((256, 4), np.uint8)
            table[:, 3] = 255
            table[:len(colours), :3] = colours[:, ::-1]
            new = bytearray(old)
            new[pixels:pixels + 65536] = tx.swizzle_2d(indices.tobytes(), 256, 256, 1)
            new[at:at + 1024] = table.tobytes()
            try:
                out = refit(span, chunk, bytes(new))
                break
            except Exception:  # noqa: BLE001 - every fitter's own error type means "does not fit"
                if even:
                    raise
        require(len(out) == len(span), "the sky picture left its room")
        back = tx.decode_chunk(out, tx.parse_chunks(out, allow_trailing=True)[0])[0]
        require(bytes(back) == bytes(new), "the sky picture does not read back")
        return bytes(data[:chunk.offset]) + out + bytes(data[chunk.offset + len(span):]), "hazed"
    return bytes(data), "no_sky"


def _palette_at(old, rgba, chunk, info):
    """Where the 256 colours lie: the picture is one byte a texel, the palette takes the 1,024 bytes left beside it."""
    import numpy as np
    for at in (chunk.system_bytes + info.width * info.height, chunk.system_bytes, len(old) - 1024):
        if not 0 <= at <= len(old) - 1024:
            continue
        colours = np.frombuffer(old, np.uint8, 1024, at).reshape(256, 4)[:, [2, 1, 0, 3]]
        have = {bytes(c) for c in np.unique(np.frombuffer(rgba, np.uint8).reshape(-1, 4), axis=0)}
        if have <= {bytes(c) for c in colours}:
            return at
    require(False, "the sky's palette was not found")


def turf_alpha(head, body):
    """(256, 256) shadow alpha of a stored turf light; its edge goes on outside the window."""
    import numpy as np
    inner = np.minimum(np.frombuffer(body, np.uint8).reshape(TURF_ROWS, TURF_COLUMNS), TURF_MAX)
    return np.pad(inner, ((128 - 82, 256 - 128 - 82), (128 - 40, 256 - 128 - 40)), mode="edge").astype(np.uint8)


def shadow_template():
    """The decoded 256 x 256 P8 TXTR the game's shadows use, rebuilt from its header fields (no retail pixels)."""
    return bytes.fromhex(json.loads((DATA_DIR / "shadow_chunk.json").read_text(encoding="utf-8"))["system_hex"])


def make_shadow_chunk(alpha, stored=None):
    """A packed ``shadow`` TXTR chunk (header included) no longer than it has to be."""
    import numpy as np
    from . import nfl2k5_scne_builder as sb
    from . import nfl2k5_stadium_shadow as shadow
    tx = _ml()._tools()[0]
    system = shadow_template()
    decoded = bytearray(system + bytes(65536 + 1024))
    levels = np.unique(alpha)
    require(len(levels) <= 256, "too many shadow levels")
    lut = np.zeros(256, np.uint8)
    lut[levels] = np.arange(len(levels))
    pixels, palette = shadow_layout()
    decoded[len(system) + pixels:len(system) + pixels + 65536] = tx.swizzle_2d(lut[alpha].tobytes(), 256, 256, 1)
    for i, v in enumerate(levels):
        decoded[len(system) + palette + 4 * i + 3] = int(v)
    meta = json.loads((DATA_DIR / "shadow_chunk.json").read_text(encoding="utf-8"))
    bits, tag = meta["offset_bits"], meta["stream_tag"]
    if stored is None:
        encoded = tx.compress_vc_lz(bytes(decoded), stream_tag=tag, offset_bits=bits, verify_roundtrip=False)[0]
        stored = (len(encoded) + 31) // 16 * 16
    template = tx.HEADER.pack(b"TXTR", stored, len(system), len(decoded) - len(system), 0xFEEDBEEF, 16, 0, 0)
    template += tag.to_bytes(4, "little") * 2 + bytes([bits]) + bytes(stored - 9)
    return sb.fixed_span_chunk("TXTR", bytes(decoded), len(system), len(decoded) - len(system), template)[0]


def shadow_layout():
    meta = json.loads((DATA_DIR / "shadow_chunk.json").read_text(encoding="utf-8"))
    return meta["pixel_offset"], meta["palette_offset"]


# --- one bundle ----------------------------------------------------------------------------------------------------

LADDER = (255, 96, 64, 48, 32, 24, 16, 12)


def refit(span, chunk, decoded):
    from . import nfl2k5_scne_builder as sb
    ml = _ml()
    try:
        return ml.fit_span(span, decoded)[0]
    except Exception:  # noqa: BLE001 - the builder's refit moves the scratch word to the in-place minimum
        return sb.fixed_span_chunk(chunk.kind, decoded, chunk.system_bytes, chunk.video_bytes, span)[0]


def _ground(rec, decoded, chunk_name, light, retail, settings, ladder):
    """The ground colour this scene had before the light: the one rule whose colours the scene still shows, or shows
    under this very light (a second build on a finished disc). None: another tool painted the ground; it is left alone."""
    ml = _ml()
    rrec, rdec = ml._scene(retail, ml.bundle_scenes(retail)[chunk_name])
    use = light[2] != KEEP
    now = read_colours(rec, decoded)[:, 2::-1]
    rules = list(ground_colours(rrec, rdec, settings))
    for ground in rules:
        if ((originals(rec, decoded, rrec, rdec, ground / 255.0) * 255).round().astype("u1")[use] == now[use]).all():
            return ground
    for ground in rules:
        for keep in ladder:
            if (scene_colours(rec, decoded, chunk_name, light, retail, keep, ground)[0][use] == now[use]).all():
                return ground
    return None


#: Seat pictures of our own buildings, kept as quiet as the original game's bowls (mean light 40 to 65, spread 18 to 26 of
#: 255; ours came at 70 to 109 and 31 to 52): mean light, spread and mean colour strength at most. People stand on cards
#: in front of the seats, so bright or striped seats show between them and the rows dissolve into flicker.
SEAT_MEAN, SEAT_SPREAD, SEAT_COLOUR = 66, 19, 10
#: The light the stands get, from the 30 stadiums of the original disc (medians over a bundle; by day, late afternoon and
#: night). People: least and most vertex light. Seats: most light of their picture on screen, the original's upper quarter.
PEOPLE_LIGHT = {"d": (117, 255), "a": (117, 242), "n": (160, 204)}
SEAT_LIGHT = {"d": 40, "a": 31, "n": 20}
#: people in open daylight: their light in full sun, and how much of the difference between sun and shade they keep. In the
#: running game a crowd in full light reads 57 to 60 on the original disc; ours reads 62 in the sun and 48 in the shade
CROWD_SUN, CROWD_SHADE = 230, .5
#: how far the light on people, seats and stairs may lean from the stand's own tone (share of its brightness): the red a
#: painted wall throws back turned faces pink and concrete purple
STAND_TINT = .09


def _seat_palettes(rec, decoded):
    """(material names, where its palette lies, share of the picture per palette colour) of every picture only seats use."""
    import numpy as np
    drawn = {sub["material_name"] for sub in rec["submeshes"]}
    users = {}
    for m in rec["materials"]:
        if m["texture_index"] is not None and m["name"] in drawn:
            users.setdefault(m["texture_index"], set()).add(m["name"])
    for index, names in sorted(users.items()):
        picture = rec["embedded_textures"][index]
        packed = picture["packed_format"]
        if (packed >> 8) & 255 != 0x0B or not all(
                SEAT.search(n) and n != "crowd" and not n.startswith("LIGHT_") for n in names):
            continue
        size = 1 << ((packed >> 20) & 15) + ((packed >> 24) & 15)
        pixels = np.frombuffer(decoded, np.uint8, size, rec["system_bytes"] + picture["pixel_offset"])
        yield sorted(names), rec["system_bytes"] + picture["palette_offset"], np.bincount(pixels, minlength=256) / size


def _seat_figures(colours, share):
    import numpy as np
    grey = colours @ np.array([.11, .59, .3])
    mean = float(share @ grey)
    return grey, mean, float(share @ (grey - mean) ** 2) ** .5, float(share @ (colours.max(1) - colours.min(1)))


def seat_pictures(rec, decoded):
    """[(material names, mean light, spread, mean colour strength)] of the scene's seat pictures."""
    import numpy as np
    return [(names, *_seat_figures(np.frombuffer(decoded, np.uint8, 1024, at).reshape(256, 4)[:, :3].astype(float), share)[1:])
            for names, at, share in _seat_palettes(rec, bytes(decoded))]


def _seat_paint(decoded, at):
    return bytes(decoded[at:at + 1024])


def quiet_seats(rec, decoded, kept=()):
    """The scene with calmer palettes on every picture that only seats use; pixels, shapes and sizes stay. ``kept``: palettes
    of the original's own seat pictures, which stay as they are."""
    import numpy as np
    out = np.frombuffer(bytes(decoded), np.uint8).copy()
    for _names, at, share in _seat_palettes(rec, bytes(decoded)):
        if _seat_paint(decoded, at) in kept:
            continue
        colours = out[at:at + 1024].reshape(256, 4)[:, :3].astype(float)
        grey, mean, spread, strength = _seat_figures(colours, share)
        if strength <= SEAT_COLOUR + 1 and mean <= SEAT_MEAN + 1 and spread <= SEAT_SPREAD + 1:
            continue                                                                          # quiet enough, or done before
        calm = ((grey - mean) * min(1, SEAT_SPREAD / max(spread, 1)) + min(mean, SEAT_MEAN))[:, None]
        stairs = np.clip((grey / max(mean, 1) - 1) / .35, 0, 1)[:, None]                 # the light concrete of the same picture
        calm = calm + (colours - grey[:, None]) * min(1, SEAT_COLOUR / max(strength, 1)) * (1 - stairs)
        out[at:at + 1024].reshape(256, 4)[:, :3] = np.clip(np.round(calm), 0, 255)
    return out.tobytes()


#: concrete one walks on between the seats
STEPS = re.compile(r"stair|step|aisle|concrete|walk|ramp|floor", re.I)


def stands(chunk, rec, decoded):
    """(people, seats, steps, cloth): per lit vertex whether the people's cards, a seat or a stair uses it, and for seats the
    mean light of their picture (0..1)."""
    import numpy as np
    from . import nfl2k5_scne_builder as sb
    sc = sb.parse(decoded, chunk.system_bytes, secondary=True)
    pictures = {name: row[1] / 255 for row in seat_pictures(rec, decoded) for name in row[0]}
    lit = {name for name, *_rest in colour_slots(rec)}
    shapes = [shape for shape in sc.shapes if shape.name in lit]
    total = sum(shape.vertex_count for shape in shapes)
    people, seats, steps, cloth, k = *(np.zeros(total, bool) for _ in range(3)), np.zeros(total), 0
    for shape in shapes:
        for sub in shape.submeshes:
            name = sc.materials[sub.material].name or ""
            kind = people if name == "crowd" else seats if name in pictures else steps if STEPS.search(name) else None
            if kind is None or name.startswith("LIGHT_"):
                continue
            v = np.array(_drawn(sub.words, struct.unpack_from("<H", sub.record, 0x7C)[0]), int) + k
            kind[v] = True
            cloth[v] = pictures.get(name, 0)
        k += shape.vertex_count
    return people, seats & ~people, steps & ~people & ~seats, cloth


def on_screen(light):
    """What the game's last step makes of a pixel's light (0..255)."""
    import numpy as np
    return np.clip(np.asarray(light) * 1.081 - 20.7, 0, 255)


def stand_light(rgb, parts):
    """(people, seats): the median light on the people's cards, and of the seats' picture on screen; None where there are none."""
    import numpy as np
    people, seats, _steps, cloth = parts
    luma = np.asarray(rgb, float) @ np.array([.3, .59, .11])
    return (float(np.median(luma[people])) if people.any() else None,
            float(np.median(on_screen(luma[seats] * cloth[seats]))) if seats.any() else None)


def settle(rgb, parts, time, open_day):
    """The stands' light inside the original's range: people, seats and stairs lean no further than STAND_TINT from the
    stand's own tone, people and seats are as light as PEOPLE_LIGHT and SEAT_LIGHT allow. Everything else stays."""
    import numpy as np
    people, seats, steps, cloth = parts
    if not people.any():
        return rgb
    out, weights, every = np.array(rgb, float), np.array([.3, .59, .11]), people | seats | steps
    luma = np.maximum(out[every] @ weights, 1)[:, None]
    tone = out[every] / luma
    usual = np.median(out[people] / np.maximum(out[people] @ weights, 1)[:, None], axis=0)
    lean = np.abs(tone - usual).max(1, keepdims=True)
    out[every] = (usual + (tone - usual) * np.minimum(1, STAND_TINT / np.maximum(lean, 1e-6))) * luma
    if open_day:
        now = np.maximum(out[people] @ weights, 1)[:, None]
        out[people] *= (CROWD_SUN - CROWD_SHADE * (255 - now)) / now
    now, below = stand_light(out, parts)
    least, most = PEOPLE_LIGHT[time]
    out[people] *= np.clip(1, least / max(now, 1), most / max(now, 1))
    if below is not None and below > SEAT_LIGHT[time]:
        out[seats] *= (SEAT_LIGHT[time] + 20.7) / (below + 20.7)
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def light_scene(data, chunk, light, *, ladder=LADDER, retail=None, name=None, settings=None, time="d", open_day=False):
    """(span bytes, receipt) of one scene chunk under one stored light. ``name``: the scene's name in its bundle; ``time``:
    d, a or n; ``open_day``: daylight without a roof."""
    import numpy as np
    ml = _ml()
    tx = ml._tools()[0]
    rec, decoded = ml._scene(data, chunk)
    span = bytes(data[chunk.offset:chunk.offset + 32 + chunk.stored_size])
    light = on_scene(light, rec, decoded, name or rec["name"])
    if light is None:
        return span, dict(scene=rec["name"], state="other_geometry")
    head = light[0]
    misses, ground = [], None
    if head.get("times") == "colour":
        require(retail is not None, "this light needs the original disc beside the copy")
        ground = _ground(rec, decoded, name or rec["name"], light, retail, settings, ladder)
        if ground is None:
            return span, dict(scene=rec["name"], state="other_colours")
    was, parts = decoded, None
    if (name or rec["name"]) == "stadium":
        kept = ()
        if head.get("times"):                                                       # the original's shape: its own seats stay
            old_rec, old = ml._scene(retail, ml.bundle_scenes(retail)["stadium"])
            kept = {_seat_paint(old, at) for _names, at, _share in _seat_palettes(old_rec, bytes(old))}
        decoded = quiet_seats(rec, decoded, kept)
        parts = stands(chunk, rec, decoded)
    for keep in ladder:
        rgb, use = scene_colours(rec, decoded, name or rec["name"], light, retail, keep, ground)
        if parts is not None:
            rgb = np.where(use[:, None], settle(rgb, tuple(p & use if p.dtype == bool else p for p in parts), time, open_day), rgb)
        rgb, use = cover_light(chunk, rec, decoded, rgb, use)
        steps = len(np.unique(rgb[use], axis=0))
        new = write_colours(rec, decoded, rgb[:, ::-1], use)
        if new == bytes(was):
            return span, dict(scene=rec["name"], state="applied", refit=False, steps=steps)
        try:
            out = refit(span, chunk, new)
        except Exception as exc:  # noqa: BLE001 - every fitter's own error type means "does not fit"
            misses.append(f"{keep}: {str(exc)[:90]}")
            continue
        require(len(out) == len(span), "a refit left its span")
        back, _ = tx.decode_chunk(out, tx.parse_chunks(out, allow_trailing=True)[0])
        require(back == new, "refit read-back differs")
        return out, dict(scene=rec["name"], state="applied", refit=True, steps=steps, offset=chunk.offset,
                         size=len(span), before_sha256=sha(span), after_sha256=sha(out),
                         **({} if parts is None else {"stands": [v and round(v) for v in stand_light(rgb, parts)]}))
    return span, dict(scene=rec["name"], state="no_room", misses=misses)


def put_shadow(data, alpha):
    """(bundle of the same size, receipt): the ``shadow`` texture written in place, or added behind the stadium scene."""
    from . import nfl2k5_scne_builder as sb
    from . import nfl2k5_stadium_shadow as shadow
    tx = _ml()._tools()[0]
    found = shadow.shadow_chunk(data)
    if found is not None:
        chunk = found[0]
        old, new = 32 + chunk.stored_size, make_shadow_chunk(alpha)
        if len(new) <= old:
            new = make_shadow_chunk(alpha, chunk.stored_size)
            out = bytes(data[:chunk.offset]) + new + bytes(data[chunk.offset + old:])
            where = "in place"
        else:                                                     # the old slot is too small: the stadium scene gives the rest
            scene = _ml().bundle_scenes(data)["stadium"]
            end = scene.offset + 32 + scene.stored_size
            require(end <= chunk.offset, "the shadow lies in front of the stadium")
            span = bytes(data[scene.offset:end])
            small = sb.fixed_span_chunk(scene.kind, bytes(tx.decode_chunk(data, scene)[0]), scene.system_bytes,
                                        scene.video_bytes, span, stored=scene.stored_size - (len(new) - old))[0]
            out = (bytes(data[:scene.offset]) + small + bytes(data[end:chunk.offset]) + new
                   + bytes(data[chunk.offset + old:]))
            where = "in place, enlarged"
    else:
        new = make_shadow_chunk(alpha)
        chunk = _ml().bundle_scenes(data)["stadium"]
        span = bytes(data[chunk.offset:chunk.offset + 32 + chunk.stored_size])
        decoded, _ = tx.decode_chunk(data, chunk)
        small = sb.fixed_span_chunk(chunk.kind, bytes(decoded), chunk.system_bytes, chunk.video_bytes, span,
                                    stored=chunk.stored_size - len(new))[0]
        require(len(small) + len(new) == len(span), "the shadow does not fill the room it was given")
        out = bytes(data[:chunk.offset]) + small + new + bytes(data[chunk.offset + len(span):])
        where = "behind the stadium"
    require(len(out) == len(data), "the bundle changed size")
    require((shadow.read_alpha(out) == alpha).all(), "the shadow does not read back")
    return out, dict(state=where, size=len(new))


def turf_levels(alpha, steps, top=TURF_MAX):
    """The same shadow on fewer levels (a smaller chunk)."""
    import numpy as np
    a = np.round(alpha / top * (steps - 1)) * top / (steps - 1)
    return np.round(a).astype(np.uint8)


def light_bundle(data, name, lights, retail=None, settings=None, small=False):
    """(bundle of the same size, receipt): every scene of the bundle that has a stored light for its geometry, and the
    field's shadow when the stadium was lit. ``retail``: the same bundle of the retail
    disc; ``settings``: Modern colour's, when the build used it. ``small``: for the 64 MB edition, where the files of
    left_unshaded() get no shadow picture they did not have before."""
    rows, out = [], bytes(data)
    ending = {"ending": FULL} if hasattr(lights, "ending") and lights.ending(name, data) else {}
    # dry bundles only: in rain and snow the game sets another blend flag on the detail layer (0x9C345..0x9C35F), untested
    turf = getattr(lights, "turf", lambda _n, **_k: None)(name, **ending) if name[4] == "d" else None
    if turf and small and name[:5] in left_unshaded():
        from . import nfl2k5_stadium_shadow
        if nfl2k5_stadium_shadow.shadow_chunk(data) is None:
            turf = None
    stadium_steps = LADDER
    open_day = name[3] != "n" and venues()["venues"].get(name[:3], {}).get("roof", "open") == "open"
    for attempt in range(len(LADDER) if turf else 1):
        out, rows = bytearray(data), []
        for scene, chunk in _ml().bundle_scenes(data).items():
            light = lights.get(name, scene, **ending) if scene in SCENES else None
            if light is None:
                continue
            span, row = light_scene(data, chunk, light, ladder=stadium_steps if scene == "stadium" else LADDER,
                                    retail=retail, name=scene, settings=settings,
                                    time=name[3], open_day=open_day)
            out[chunk.offset:chunk.offset + len(span)] = span
            rows.append(row)
        out = bytes(out)
        lit = {r["scene"]: r for r in rows}.get("stadium", {})
        if turf is None or lit.get("state") != "applied":
            return out, dict(bundle=name, scenes=rows)
        head, body = turf
        misses = []
        for steps in (24, 16, 12, 8):
            try:
                out, shadow = put_shadow(out, turf_levels(turf_alpha(head, body), steps))
                return out, dict(bundle=name, scenes=rows, shadow=dict(shadow, steps=steps))
            except Exception as exc:  # noqa: BLE001 - the encoder's own errors mean "no room"
                misses.append(f"{steps}: {str(exc)[:120]}")
        # the stadium leaves no room: light it on fewer steps, which packs smaller
        stadium_steps = tuple(s for s in LADDER if s < lit["steps"])
        if not stadium_steps:
            break
    return out, dict(bundle=name, scenes=rows, shadow=dict(state="no_room", misses=misses))


# --- the build step ----------------------------------------------------------------------------------------------

class Receipts:
    """The hashes Modern colour and the 2026 venue art keep of the bundles they wrote, moved on when a later step writes
    the same bundles (the rule of nfl2k5_stadium_shadow.apply_to_image)."""

    def __init__(self, target):
        from copy import deepcopy
        from . import nfl2k5_modern_color as colour
        self.target, self.colour, self.art = target, colour, None
        try:
            self.old_colour = colour.read_image_receipt(target)
        except (OSError, ValueError):
            self.old_colour = None
        try:
            from . import nfl2k5_modern_venues_2026 as art
            self.art, self.old_art = art, art.read_receipt(target)
        except (ImportError, OSError, ValueError):
            self.old_art = None
        self.new_colour, self.new_art = deepcopy(self.old_colour) or None, deepcopy(self.old_art) or None

    def wrote(self, name, after):
        def moved(row):
            return dict(row, applied_sha256=sha(after), sites=[
                dict(site, applied=sha(after[site["offset"]:site["offset"] + site["size"]])) for site in row.get("sites", [])])
        if self.new_colour is not None:
            groups = [self.new_colour.get("bundle_pins")]
            groups += [(self.new_colour.get(k) or {}).get("bundles") for k in ("modern_metlife", "modern_arrowhead")]
            for rows in groups:
                if isinstance(rows, dict) and name in rows:
                    rows[name] = moved(rows[name])
        if self.new_art is not None and name in (self.new_art.get("bundles") or {}):
            self.new_art["bundles"][name] = dict(self.new_art["bundles"][name], applied_sha256=sha(after))

    def save(self, owner, names):
        if self.new_colour is not None and self.new_colour != self.old_colour:
            self.new_colour[owner] = dict(bundles=sorted(names))
            self.colour._save_image_receipt(self.target, self.new_colour)
        if self.new_art is not None and self.new_art != self.old_art:
            self.art._save_receipt(self.target, self.new_art)


def field_bundles():
    """Every bundle name that can carry a field shadow: the stadium slots, the Super Bowl's and the moment fields'."""
    return tuple(f"{kind}{k:02d}{t}{w}.iff" for kind in "sha" for k in range(60) for t in "dan" for w in "drs")


def rescale_others(archive, ids, lit, wrote):
    """Every shadow texture this step did not write, scaled to the new shader; {name: state}."""
    ml, out = _ml(), {}
    for name in field_bundles():
        e = ids.get(ml.name_id(name))
        if e is None or name in lit:
            continue
        before = archive.read(e.virtual_offset, e.size)
        after, state = rescale_shadow(before)
        if state == "scaled":
            archive.write(e.virtual_offset, after)
            require(archive.read(e.virtual_offset, e.size) == after, f"{name}: write-back differs")
            wrote(name, after)
            out[name] = state
    return out


_WORKER_LIGHTS: list = []


def haze_skies(archive, ids, wrote):
    """{file: state}: every bundle whose stadium scene carries our far surroundings (the material env_band) gets the sky
    picture that ends in their haze. Any other stadium keeps its picture."""
    from . import nfl2k5_stadium_environment as env
    ml, states = _ml(), {}
    for venue in sorted(v for v in env.STYLE if env.STYLE[v].get("sky_haze")):
        for name in (f"{venue}{time}{weather}.iff" for time in "dan" for weather in "drs"):
            e = ids.get(ml.name_id(name))
            if e is None:
                continue
            before = archive.read(e.virtual_offset, e.size)
            scene = ml.bundle_scenes(before).get("stadium")
            if scene is None or b"env_band" not in bytes(ml._tools()[0].decode_chunk(before, scene)[0]):
                continue
            after, states[name] = haze_bundle_sky(before, env.haze_colour(venue, name[3], name[4]))
            if after != before:
                archive.write(e.virtual_offset, after)
                require(archive.read(e.virtual_offset, e.size) == after, f"{name}: write-back differs")
                wrote(name, after)
    return states


def _use_lights(lights, settings, small=False):
    _WORKER_LIGHTS[:] = [lights, settings, small]


def _light_job(job):
    """(changed, bundle, receipt) of one stadium bundle."""
    before, name, retail = job
    after, row = light_bundle(before, name, _WORKER_LIGHTS[0], retail, *_WORKER_LIGHTS[1:])
    return after != before, after, row


def apply_to_image(target, *, retail_source, lights=None, progress=None):
    """Build step, after every writer of a stadium bundle: each bundle with a stored light for the stadium it carries is
    lit in place. A bundle whose stadium has other geometry, or too little room, stays as it is and is named.
    ``retail_source``: the disc the user chose; the original paint marks are read off it."""
    ml = _ml()
    lights = lights or Lights()
    say = progress or (lambda message, done, total: None)
    receipt, names = dict(label=LABEL, runtime_witnessed=False, bundles={}, left=[], kept=kept()), lights.bundles()
    pins = Receipts(target)
    from . import nfl2k5_late_steps as late
    from . import nfl2k5_modern_goalposts as goalposts
    from . import nfl2k5_stadium_sun as sun
    from . import nfl2k5_music_archive as music
    with music.Disc(Path(target).resolve(), descriptors=()) as disc:
        x = disc.entries["default.xbe"]
        xbe = disc.read(x.size, x.byte_offset)
    fresh = sun.turf_status(xbe) == "retail"                                 # a second pass must not scale a shadow twice
    small = small_memory(xbe)
    sun.apply(xbe)                                     # refuses a foreign executable before any write
    with ml._outer_image()(str(target), writable=True) as archive, ml._outer_image()(str(retail_source)) as original:
        ids = {e.name_id: e for e in archive.entries}
        retail_ids = {e.name_id: e for e in original.entries}
        found = [name for name in names if ml.name_id(name) in ids]

        def jobs():
            for name in found:
                e, old = ids[ml.name_id(name)], retail_ids.get(ml.name_id(name))
                yield (archive.read(e.virtual_offset, e.size), name,
                       None if old is None else original.read(old.virtual_offset, old.size))

        # A bundle is lit from its own bytes and its retail bytes alone; helper processes change the time and no byte.
        results = late.stream_map(_light_job, jobs(), late.worker_count(len(found), per_worker_mb=900),
                                  initializer=_use_lights, initargs=(lights, (pins.old_colour or {}).get("settings"), small))
        for k, name in enumerate(names):
            say(f"Stadium light: {name}", k, len(names))
            e = ids.get(ml.name_id(name))
            if e is None:
                receipt["left"].append(dict(bundle=name, reason="not on this disc"))
                continue
            changed, after, row = next(results)
            states = {r["scene"]: r["state"] for r in row["scenes"]}
            if states.get("stadium") == "other_geometry" and small and name[:3] in original_light():
                receipt["kept"][name[:3]] = original_light()[name[:3]]              # by decision: its original boards
                continue
            if states.get("stadium") != "applied":
                receipt["left"].append(dict(bundle=name, reason=states.get("stadium", "no light")))
                continue
            require(len(after) == e.size, f"{name}: the bundle changed size")
            if changed:
                archive.write(e.virtual_offset, after)
                require(archive.read(e.virtual_offset, e.size) == after, f"{name}: write-back differs")
                pins.wrote(name, after)
            receipt["bundles"][name] = dict(scenes=states, shadow=(row.get("shadow") or {}).get("state"),
                                            after_sha256=sha(after), written=changed)
        shaded = {n for n, r in receipt["bundles"].items() if r["shadow"]}
        if small:                                          # by decision, for the room in memory: named, never a fault
            receipt["no_added_shadow"] = sorted(n for n in receipt["bundles"] if n[:5] in left_unshaded() and n not in shaded)
        receipt["shadows_scaled"] = rescale_others(archive, ids, shaded, pins.wrote) if fresh else {}
        receipt["skies"] = {}
        for name in MUSTARD_SKY:
            e = ids.get(ml.name_id(name))
            if e is not None:
                before = archive.read(e.virtual_offset, e.size)
                after, receipt["skies"][name] = calm_bundle_sky(before)
                if after != before:
                    archive.write(e.virtual_offset, after)
                    require(archive.read(e.virtual_offset, e.size) == after, f"{name}: write-back differs")
                    pins.wrote(name, after)
        receipt["horizons"] = haze_skies(archive, ids, pins.wrote)
    receipt["executable"] = goalposts._write_xbe(target, lambda b: sun.apply(b)[0])
    pins.save("stadium_light", dict(receipt["bundles"], **{n: {} for n in (*receipt["shadows_scaled"], *receipt["skies"], *receipt["horizons"])}))
    say("Stadium light: done", 1, 1)
    receipt["state"] = "applied" if receipt["bundles"] else "none"
    return receipt
