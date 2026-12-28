"""Real surfaces (beta 81): every home field takes its own 2026 broadcast turf, drawn through the measured response.

Runs after Modern surfaces and Broadcast greens, on the finished field bundles, one venue at a time. A venue without a
row in ``data/nfl2k5_real_surfaces/venues.json`` keeps its bytes.

What the game does (measured live in xemu, 2026-12-22, beta 81 helper reports, F/turf/STATUS.md):

* the last step of every frame is a display ramp the game loads itself: out = 1.0812 x in - 20.69, clipped at 0;
* the playing field and all paint on it draw as texture x vertex colour x detail alpha / 255. The late afternoon's warm
  tint (255, 242, 218) is in the vertex colours. The same tint in the Fldd chunk does nothing to the grass: changing it in
  the running game changed no pixel (Cleveland, 2026-12-23);
* ground without the detail layer (outside grass, bench ground) draws as texture x vertex colour.

What this step writes in one bundle:

* ``detail_normal``: the palette ALPHA scaled so its mean is DETAIL_MEAN (indices, RGB and grain spread kept). At the
  older 143 (grass) and 163/168 (turf) the layer took white lines, numbers, logos and end zones down to about 56 to 66
  percent; white drew (134, 134, 134).
* ``color_premipped``: a 10 x 10 yard repeating picture quilted from the venue's own rectified 2026 broadcast frames
  (players, lines and paint masked), so bands, streaks and colour are the real ones. Every field, also the one-quad turf
  fields, repeats it (material word +0x50 = 0x111 and the 10-yard UV constant).
* the outside grass follows the field; the grass-coloured entries of the end zones and the divots follow it too. Paint
  entries, lines, numbers and logos keep their bytes.

The NFL Moments (b82) play on files of their own, ``a00`` to ``a50``: the 2004 grass under period paint. Each has a row
in the same table's ``moments`` list that names the home whose colour, picture and wear it takes (``like``). Only the grass changes there too: the period paint passes the same check as the homes' paint.

Field spans keep their stored size and the retail loader scratch word.
"""
from __future__ import annotations

from functools import lru_cache
import hashlib
import json
from pathlib import Path
import struct

from . import nfl2k5_modern_surfaces as ms

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "nfl2k5_real_surfaces"
REVISION = "b81-rs1"
SCHEMA = "nfl2k5_real_surfaces/v1"
RAMP_GAIN, RAMP_OFFSET = 1.0812, 20.69
DETAIL_MEAN = 210.0
#: repeat in both directions (0x133 clamps the one-quad fields at the picture's edge)
WRAP_WORD = 0x111
CM_PER_YARD = 91.44
#: the practice field and the Super Bowl's SoFi: no home venue, so their rows name their own surface, detail art and tile
PRACTICE, SUPER_BOWL = "s32", "s40"
#: the period fields of the NFL Moments; their end-zone pictures carry names of their own (nfl2k5_espn25_fields renames
#: them, so that the game does not put today's team art over the period paint)
MOMENT_PREFIXES = tuple(f"a{i:02d}" for i in range(51))
END_ZONE_MATERIALS = tuple(ms.END_ZONE_MATERIALS) + tuple(f"era_end_{end}_{part}" for end in "NS" for part in "LMR")
#: (picture size, its colours, colours of a real outside-grass picture or 0 = the present one recoloured), tried in
#: order until the field span holds it. A venue row's ``rung`` starts lower (measured once, so a build packs once).
LADDER = (((256, 128), 128, 32), ((256, 128), 64, 32), ((256, 128), 64, 0), ((256, 128), 40, 0), ((128, 128), 64, 0),
          ((128, 64), 64, 0), ((128, 64), 32, 0), ((128, 64), 20, 0))
#: the light classes a venue row may set a target for; the others derive from the day (outdoors) or the dome value
#: Night: four open stadiums on 2026 night broadcasts (BAL, GB, TB, WAS) against their day games: as bright, less blue.
DERIVED = dict(afternoon=(1.02, 1.0, 0.95), night=(1.0, 1.0, 0.83), rain=ms.RAIN_GAIN)
OUTSIDE_SHADE = 0.97
#: corners of the outside ground this near the middle of the field lie beside its lines (yards across, along)
BESIDE = (33.0, 60.0)
#: midfield logo: the shorter side of the smallest reduced picture that stays
LOGO_MATERIAL, LOGO_SMALLEST = "center_logo", 64
#: uneven growth on a grass field: soft lighter and darker spots of 2 to 5 yards, this much each way (one standard
#: deviation). They lie in the vertex colours, so they do not repeat with the 10 yard picture.
MOTTLE = 0.02
#: The snow lying on every field is one picture of the game (``snow_layer`` in gamedata.iff): a depth of 0 to 15 at each
#: spot, white, each step 17 more opaque, drawn over the field. At kickoff about a third of white covered the grass, so
#: the snow stayed green (181, 190, 171) where broadcasts of Buffalo show (217..224, 214..224, 227..239). The new colours
#: lean against the green below while the cover is thin; bare lanes, lines and numbers keep the field's own colour.
#: the light step's shadow pictures: their darkest opacity, and how much of the grass detail they darken a second time
#: (nfl2k5_stadium_light: DETAIL, measured in the running game)
LIT_ALPHA_MAX, LIT_DETAIL = 140, 0.58
SHADE_BALANCE = 0.55
GAME_DATA, SNOW_NAME = 0x00B6926C, "snow_layer"
SNOW_THIN, SNOW_DEEP = (236, 226, 249), (243, 242, 248)
SNOW_OPACITY = (0, 29, 58, 87, 115, 132, 146, 162, 178, 192, 206, 219, 228, 237, 246, 255)
SNOW_DECODED = "0a05f89cf0ec992217503e09fbaeea935e7b60f5d5e68f65083d226f07dbe705"


class RealSurfacesError(ValueError):
    """A plain refusal; the caller keeps the bundle as it was."""


class PaintChanged(RealSurfacesError):
    """A logo, number, line or end-zone lettering would come out different: that field keeps its older surface."""


#: The words of the log line and the receipt for a field this step left alone. A user's build goes on; the release check
#: treats the line (or a "kept" list in the receipt that is not empty) as a failure.
KEPT_WORDS = "keeps its older surface, its paint is unchanged"


def require(ok, message):
    if not ok:
        raise RealSurfacesError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=1)
def venues():
    doc = json.loads((DATA / "venues.json").read_text(encoding="utf-8"))
    require(doc.get("schema") == SCHEMA, "unsupported Real surfaces table")
    rows = {r["prefix"]: r for r in doc["venues"]}
    for prefix, row in rows.items():
        require(prefix in (*ms.HOME_PREFIXES, PRACTICE, SUPER_BOWL) and len(row["rgb"]) == 3 and row.get("source"), f"{prefix}: bad venue row")
    return rows


@lru_cache(maxsize=1)
def moments():
    """{prefix: row} of the period fields: the row of the home named in ``like`` (its colour, lights, picture and wear, and
    through it grass or turf) with the Moment's own roof."""
    doc = json.loads((DATA / "venues.json").read_text(encoding="utf-8"))
    out = {}
    for own in doc.get("moments", ()):
        prefix, like = own["prefix"], own["like"]
        require(prefix in MOMENT_PREFIXES and prefix not in out and like in ms.HOME_PREFIXES and own.get("source")
                and isinstance(own.get("indoor"), bool) and own.get("outside", "keep") == "keep"
                and own.get("end_zones", "paint") == "paint", f"{prefix}: bad Moment row")
        out[prefix] = {**{k: v for k, v in venues()[like].items() if k not in ("team", "broadcasts", "rung")}, **own}
    return out


def _like(prefix):
    """The home a Moment's field takes its grass from; any other field is its own."""
    return moments()[prefix]["like"] if prefix in MOMENT_PREFIXES else prefix


def _surface(prefix):
    prefix = _like(prefix)
    return venues()[prefix]["surface"] if prefix in (PRACTICE, SUPER_BOWL) else ms.venues()[prefix]["surface"]


def _detail_kind(prefix):
    prefix = _like(prefix)
    return venues()[prefix]["detail"] if prefix in (PRACTICE, SUPER_BOWL) else ms.LOOKS[ms.venue_look(prefix)]["detail"]


@lru_cache(maxsize=None)
def tile(prefix):
    """(256, 256, 3) relative colour, mean 1.0: u along the field from a 10-yard line, v across, both 10 yards."""
    import numpy as np
    from PIL import Image
    home = _like(prefix)
    with Image.open(DATA / f"tile_{venues()[home].get('tile', home)}.png") as img:
        require(img.mode == "RGB" and img.size == (256, 256), f"{prefix}: a tile is a 256 x 256 RGB PNG")
        a = np.asarray(img, dtype=np.float64) / 128.0
    return a / a.reshape(-1, 3).mean(0)


def _resized(rel, size):
    import numpy as np
    h, w = rel.shape[:2]
    fx, fy = w // size[0], h // size[1]
    return rel.reshape(size[1], fy, size[0], fx, 3).mean((1, 3)) if (fx, fy) != (1, 1) else np.array(rel)


def screen_target(row, cls):
    """The fully lit colour on screen for one light class."""
    given = (row.get("light") or {}).get(cls)
    if given:
        return tuple(float(v) for v in given)
    base = tuple(float(v) * float(row.get("exposure", 1.0)) for v in row["rgb"])
    if cls == "snow":
        return tuple(b * (1 - ms.SNOW_COVER) + s * ms.SNOW_COVER for b, s in zip(base, ms.SNOW_RGB))
    return tuple(b * k for b, k in zip(base, DERIVED.get(cls, (1.0, 1.0, 1.0))))


def to_map(rgb, tint, detail=1.0):
    """Texture values (array or tuple) that draw ``rgb`` on screen under a combined 0..1 tint and detail factor."""
    import numpy as np
    return (np.asarray(rgb, float) + RAMP_OFFSET) / RAMP_GAIN / (np.asarray(tint, float) * detail)


def _raw_span(span, chunk, decoded):
    """The same resource as an uncompressed chunk with zero scratch (the form the reviewed allocation loan packs)."""
    tx, header = ms._tools()
    head = list(header.unpack_from(span, 0))
    head[1], head[4], head[5] = len(decoded), 0, 0
    return header.pack(*head) + bytes(decoded)


def lifted_detail(span, kind):
    """(new detail_normal span, old mean alpha, new mean alpha): this kind's tiled art with its alpha scaled to
    DETAIL_MEAN, packed by the reviewed zero-scratch packer (nfl2k5_midfield_art.compress_detail_normal). It is shorter
    than the raw layer; the field picture takes the room."""
    import numpy as np
    tx, _header = ms._tools()
    chunk = tx.parse_chunks(span, allow_trailing=True)[0]
    out, _ = tx.decode_chunk(span, chunk)
    info = tx.parse_texture(out, chunk)
    require(info.name == ms.NORMAL_NAME and info.format_name == "P8" and info.pixel_offset == 0, "detail_normal expected")
    at = chunk.system_bytes + info.palette_offset
    alpha = np.frombuffer(out[at:at + 1024], np.uint8).reshape(256, 4)[:, 3]
    old = float(alpha[np.frombuffer(out[chunk.system_bytes:chunk.system_bytes + 512 * 256], np.uint8)].mean())
    require(old > 60, "the detail layer has no usable alpha")
    video, new = _lifted_video(kind)
    require(chunk.system_bytes + len(video) == len(out), "detail_normal size differs")
    return _packed_normal(_raw_span(span, chunk, out[:chunk.system_bytes] + video)), old, new


@lru_cache(maxsize=None)
def _lifted_video(kind):
    import numpy as np
    video = bytearray(ms.detail_video(kind, tiled=True))
    pal = np.frombuffer(bytes(video[-1024:]), np.uint8).reshape(256, 4).copy()
    idx = np.frombuffer(bytes(video[:512 * 256]), np.uint8)
    pal[:, 3] = np.clip(np.rint(pal[:, 3] * (DETAIL_MEAN / float(pal[:, 3][idx].mean()))), 1, 255).astype(np.uint8)
    video[-1024:] = pal.tobytes()
    return bytes(video), float(pal[:, 3][idx].mean())


@lru_cache(maxsize=8)
def _packed_normal(raw):
    from . import nfl2k5_midfield_art as midfield
    return midfield.compress_detail_normal(raw)[0]


def _outside_light(decoded, rec, roofed):
    """Corner colour of the outside ground where it meets the lines, which is where it has to match the field: the brightest
    corner outdoors (the sun; a stand's shadow on the others stays a shadow), the middle one under a roof.

    The stadium light step paints the shade of the stands into these corners. Dividing by their mean, or by a percentile of
    all 192, brightened the shade away again: beside Arrowhead's lines the ground drew (138, 175, 108) against a field of
    (108, 130, 80) (2026-12-22)."""
    import numpy as np
    shape = next((s for s in rec["shapes"] if s["name"] == "Outside_grass"), None)
    if shape is None:
        return (255.0, 255.0, 255.0)
    attribute, stream = ms._stream(shape, 3)
    used = sorted(ms._submesh_vertices(rec, decoded, shape, ms.OUTSIDE_MATERIAL)) if attribute["format_name"] == "D3DCOLOR" else []
    if not used:
        return (255.0, 255.0, 255.0)
    at = stream["offset"] + attribute["byte_offset"]
    colours = np.array([tuple(decoded[at + stream["stride"] * i:][:3]) for i in used], float)[:, ::-1]
    place, points = ms._stream(shape, 0)
    at = points["offset"] + place["byte_offset"]
    points = np.array([struct.unpack_from("<3f", decoded, at + points["stride"] * i) for i in used]) / CM_PER_YARD
    beside = (np.abs(points[:, 0]) < BESIDE[0]) & (np.abs(points[:, 2]) < BESIDE[1])
    if beside.any():
        colours = colours[beside]
    return tuple(np.maximum(np.median(colours, 0) if roofed else colours[colours.sum(1).argmax()], 1.0))


def _tints(dec, rec, roofed=False):
    """(field, outside ground) light in the vertex colours, 0..1. The Fldd tint is left out: dividing by it too made every
    late afternoon 16 % too blue and 5 % too green (Buffalo and Cleveland, 2026-12-23)."""
    import numpy as np
    return np.array(ms._grass_vertex_tint(dec, rec)) / 255.0, np.array(_outside_light(dec, rec, roofed)) / 255.0


#: end-zone grass: hue (degrees), saturation and value of grass in the 2004 and in our pictures, any light; the second box is
#: pale grass under snow. Painted team greens lie outside: Jets 144 to 148 degrees, Eagles 153, the Bears' grey green in the
#: rain has a saturation of 0.15 ...
ZONE_BOXES = (((50.0, 0.20, 0.20), (139.0, 0.70, 1.0)), ((50.0, 0.10, 0.65), (110.0, 0.20, 1.0)))
#: ... and this near the commonest such colour of the zones, which must cover this share of them (letter edges on team
#: green stay under 0.005, real end-zone grass is 0.4 and more)
ZONE_SPREAD, ZONE_SHARE = (12.0, 0.15, 0.17), 0.05


def _hsv(rgb):
    """Hue in degrees, saturation, value of an (n, 3) array 0..255."""
    import numpy as np
    rgb = np.asarray(rgb, float).reshape(-1, 3) / 255.0
    hi, lo = rgb.max(1), rgb.min(1)
    span = np.maximum(hi - lo, 1e-9)
    r, g, b = rgb.T
    hue = np.where(hi == r, ((g - b) / span) % 6, np.where(hi == g, (b - r) / span + 2, (r - g) / span + 4)) * 60
    return np.stack([np.where(hi - lo < 1e-9, 0.0, hue), np.where(hi > 0, (hi - lo) / np.maximum(hi, 1e-9), 0.0), hi], 1)


def _end_zone_grass(scene):
    """(indices of the end-zone textures, {index: which palette entries are grass}).

    Modern surfaces' rule asks for the field's exact colour range. Cleveland's end zones are a slightly yellower green than
    its field: that rule saw 20 percent of the pixels as grass by day and 0.4 percent at night, and the rest would have kept
    the 2004 green beside the new field (2026-12-22)."""
    import numpy as np
    zones = sorted({m.texture for m in scene.materials if m.name in END_ZONE_MATERIALS and m.texture is not None})
    if not zones:
        return zones, {}
    colours, counts = [], []
    for index in zones:
        texture = scene.textures[index]
        colours.append(np.frombuffer(bytes(texture.palette), np.uint8).reshape(256, 4)[:, 2::-1])
        counts.append(np.bincount(np.frombuffer(bytes(texture.pixels[:texture.width * texture.height]), np.uint8), minlength=256))
    hsv, counts = _hsv(np.concatenate(colours)), np.concatenate(counts).astype(float)
    near = np.any([((hsv >= low) & (hsv <= high)).all(1) for low, high in ZONE_BOXES], 0)
    chosen = np.zeros(len(hsv), bool)
    if (counts * near).sum() > 0:
        # the entry with the most pixels close to it is the middle of the grass
        middle = max(np.flatnonzero(near & (counts > 0)),
                     key=lambda i: (float(counts[near & (np.abs(hsv - hsv[i]) <= np.array(ZONE_SPREAD) / 2).all(1)].sum()), -int(i)))
        chosen = near & (np.abs(hsv - hsv[middle]) <= ZONE_SPREAD).all(1)
        if (counts * chosen).sum() < ZONE_SHARE * counts.sum():
            chosen[:] = False
    return zones, {index: chosen[k * 256:(k + 1) * 256] for k, index in enumerate(zones)}


def _end_zones(scene, new_mean, factor):
    """Grass-coloured palette entries of the end-zone textures take the new grass, each keeping its own lightness against
    their mean; paint entries keep their bytes.

    Broadcast greens darkens end-zone grass by END_ZONE_MATCH, on the reading that end zones carry no detail layer. They
    do (Pittsburgh, 12/22: end-zone grass drew (84, 96, 56) beside field (87, 105, 60), what one shared response gives),
    so the mean of all end-zone grass is put at the field's here."""
    import numpy as np
    zones, chosen = _end_zone_grass(scene)
    luma, total, count, changed = np.array([0.299, 0.587, 0.114]), np.zeros(3), 0, 0
    for index in zones:
        texture = scene.textures[index]
        old = np.frombuffer(bytes(texture.palette), np.uint8).reshape(256, 4)
        weight = chosen[index] * np.bincount(np.frombuffer(bytes(texture.pixels[:texture.width * texture.height]), np.uint8),
                                             minlength=256)
        total += (old[:, 2::-1] * weight[:, None]).sum(0)
        count += int(weight.sum())
    if not count:
        return 0
    middle = max(float(total / count @ luma), 1.0)
    for index in zones:
        texture = scene.textures[index]
        palette = np.frombuffer(bytes(texture.palette), np.uint8).reshape(256, 4).copy()
        pick = chosen[index]
        light = palette[pick][:, 2::-1] @ luma / middle
        new = np.clip(np.rint(light[:, None] * np.asarray(new_mean, float) * factor), 0, 255).astype(np.uint8)
        changed += int((palette[pick][:, 2::-1] != new).any(1).sum())
        palette[pick, :3] = new[:, ::-1]
        texture.palette = palette.tobytes()
    return changed


def _sharp_logo(scene):
    """Leave out the midfield logo's smallest reduced pictures. Lying flat, the logo is squeezed along the field only; the
    game picks the reduced picture by that squeeze and loses the detail across the field too, so from the kickoff camera the
    logo was a blur (in the 2004 game as well). It sets the sharpness of the whole field itself and overwrites the file's
    value, but it cannot pick a picture that is not there: tried live in Arrowhead on 2026-12-22, 3 of 6 levels read
    clearly, 2 and 1 turned jagged. Art, size and palette stay. Returns the levels kept, or None."""
    index = next((m.texture for m in scene.materials if m.name == LOGO_MATERIAL), None)
    if index is None:
        return None
    texture = scene.textures[index]
    word = struct.unpack_from("<I", texture.record, 0x0C)[0]
    levels, w, h = (word >> 16) & 0xF, texture.width, texture.height
    keep = 1
    while min(w, h) >> keep >= LOGO_SMALLEST:
        keep += 1
    if (word >> 8) & 0xFF != 0x0B or keep >= levels:       # only 8-bit pictures with smaller levels to spare
        return None
    size = sum((w >> k) * (h >> k) for k in range(keep))
    require(len(texture.pixels) >= size, "the midfield logo is shorter than its levels")
    struct.pack_into("<I", texture.record, 0x0C, word & ~0xF0000 | keep << 16)
    texture.pixels = bytes(texture.pixels[:size])
    return keep


def _paint_state(scene, field, outside):
    """Everything on the field that is not grass: per texture its record, pixels and palette."""
    return {i: (bytes(t.record), bytes(t.pixels), bytes(t.palette)) for i, t in enumerate(scene.textures)
            if i not in (field, outside)}


def check_paint(before, after, end_zones, envelope_entries):
    """Stop when paint changed: every texture keeps size and pixels; a palette changes only in the end zones, and there
    only in the grass-coloured entries."""
    import numpy as np
    if set(before) != set(after):
        raise PaintChanged("a painted field texture was added or lost")
    for index, (record, pixels, palette) in before.items():
        new_record, new_pixels, new_palette = after[index]
        if record != new_record or pixels != new_pixels:
            raise PaintChanged(f"field texture {index}: the picture changed")
        if palette == new_palette:
            continue
        moved = (np.frombuffer(palette, np.uint8).reshape(-1, 4) != np.frombuffer(new_palette, np.uint8).reshape(-1, 4)).any(1)
        if index not in end_zones or (moved & ~envelope_entries[index]).any():
            raise PaintChanged(f"field texture {index}: colours of the paint changed")


@lru_cache(maxsize=1)
def _wear_rows():
    path = DATA / "wear.json"
    return json.loads(path.read_text(encoding="utf-8"))["venues"] if path.exists() else {}


def _spots(points):
    """One soft random value per field point (mean about 0, deviation about 1), from whole numbers only: the same on every
    machine, no two places alike."""
    import numpy as np
    ix, iy = (np.rint(points[:, k] / 2.5).astype(np.int64) + 64 for k in (0, 1))

    def noise(i, j, seed):
        h = (i * 73856093 ^ j * 19349663 ^ seed * 83492791) & 0xFFFFFFFF
        h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
        return ((h ^ (h >> 16)) & 0xFFFF) / 32767.5 - 1.0
    wide = sum(noise(ix + i, iy + j, 7) for i in (-1, 0, 1) for j in (-1, 0, 1)) / 3.0
    return np.clip(1.2 * (0.75 * noise(ix, iy, 3) + wide), -2.0, 2.0)


def wear_factors(prefix, points, strength=1.0):
    """(factors 0..1 per point and channel, their mean, the factor of unworn grass) of the real wear, for field points in yards (x along the
    field from midfield, y across): browner between the hash marks and in patches, as the broadcast shows it. The panel
    covers 30 to 50 yards; it is mirrored along the field. None for a venue without a map (turf does not wear)."""
    import numpy as np
    row = _wear_rows().get(_like(prefix))
    if row is None or not strength:
        return None
    r, light = (np.array(row[k], float) / 1000.0 * strength for k in ("r", "l"))
    points = np.asarray(points, float)
    y = np.clip(np.rint((points[:, 1] + 25.0) / 2.5).astype(int), 0, r.shape[0] - 1)
    n = r.shape[1]
    x = np.rint((points[:, 0] + 50.0) / 2.5).astype(int) % (2 * n)
    x = np.where(x < n, x, 2 * n - 1 - x)
    inside = np.clip((25.5 - np.abs(points[:, 1])) / 2.5, 0, 1) * np.clip((50.0 - np.abs(points[:, 0])) / 5.0, 0, 1)
    a, b = r[y, x] * inside, (light[y, x] + MOTTLE * strength * _spots(points)) * inside
    factors = np.exp(np.stack([0.5 * a + b, -0.5 * a + b, -1.0 * a + b], 1))
    top = factors.max(0)
    return factors / top, (factors / top).mean(0), 1.0 / top


def _wear(scene, rec, prefix, strength):
    """Write the wear into the vertex colours of the field's own 2.5 yard grid and return (mean factor, factor of unworn grass), or None. The
    game draws the same triangles as before."""
    import numpy as np
    from . import nfl2k5_scne_builder as sb
    if _surface(prefix) != "grass" or not strength:
        return None
    shape = scene.shape(ms.COLOUR_SHAPE)
    attribute, _stream = ms._stream(ms._shape(rec, ms.COLOUR_SHAPE), 3)
    parts = [m for m in shape.submeshes if scene.materials[m.material].name == ms.COLOUR_MATERIAL]
    if attribute["format_name"] != "D3DCOLOR" or not parts:
        return None
    used = sorted({i for m in parts for _mode, ix in sb.decode_words(m.words) for i in ix})
    positions = np.array(sb.shape_positions(shape))[used] / CM_PER_YARD
    if len(used) < 200:      # one large quad: no grid to hold the wear
        return None
    found = wear_factors(prefix, positions[:, [2, 0]], strength)
    if found is None:
        return None
    factors, mean, plain = found
    slot, offset = attribute["stream_index"], attribute["byte_offset"]
    stride, data = shape.stride(slot), bytearray(shape.streams[slot])
    for i, factor in zip(used, factors):
        at = i * stride + offset
        for channel in range(3):      # stored B, G, R
            data[at + channel] = int(round(data[at + channel] * factor[2 - channel]))
    shape.streams[slot] = bytes(data)
    return mean, plain


def paint_field(data, span, row, prefix, cls, detail, size, colours, outside_colours, shade=1.0):
    """(decoded scene, system bytes, video bytes, receipt) of the field with this venue's surface."""
    import numpy as np
    from . import nfl2k5_scne_builder as sb
    ml = ms._ml()
    tx, header = ms._tools()
    chunk = tx.parse_chunks(span, allow_trailing=True)[0]
    rec, dec = ml._scene(span, chunk)
    require(rec["name"] == ms.FIELD_SCENE, "the first bundle scene is not the field")
    tint, outside_tint = _tints(dec, rec, bool(row.get("indoor")))
    samples, old_mean = ms._current_turf(dec, rec, chunk.system_bytes)
    target = np.array(screen_target(row, cls))
    if row.get("half", 0):
        base = np.roll(tile(prefix), 128, axis=1)
    else:
        base = tile(prefix)
    contrast = float(row.get("contrast", 1.0)) * (0.5 if cls == "snow" else 1.0)
    rel = 1.0 + (_resized(base, size) - 1.0) * contrast
    scene = sb.parse(dec, chunk.system_bytes, secondary=True)
    # the mean of the venue's own field shadow picture (before the ramp): the broadcast colour is the field's average, so
    # sunlit grass comes out that much brighter
    worn = _wear(scene, rec, prefix, 0.0 if cls == "snow" else float(row.get("wear", 1.0)))
    unworn = np.ones(3)
    if worn is not None:
        worn, unworn = worn
        tint = tint * worn
    want = to_map(target * rel, tint, detail * shade)
    clipped = float((want > 255).mean())
    want = np.clip(np.rint(want), 0, 255)
    material = scene.materials[scene.material_index(ms.COLOUR_MATERIAL)]
    require(material.texture is not None, "the field colour material has no picture")
    outside = scene.materials[scene.material_index(ms.OUTSIDE_MATERIAL)]
    paint = _paint_state(scene, material.texture, outside.texture)
    zones, chosen = _end_zone_grass(scene)
    rgba = np.dstack([want, np.full(want.shape[:2], 255.0)]).astype(np.uint8)
    scene.textures[material.texture] = sb.p8_texture(scene.textures[material.texture], rgba, palette_cap=colours)
    struct.pack_into("<I", material.record, 0x50, WRAP_WORD)
    # a roofed venue's mean shade: only while the light step has not painted it into the outside ground's own corners
    out_mean = np.clip(to_map(target * OUTSIDE_SHADE, outside_tint, shade if outside_tint.mean() > 0.95 else 1.0), 0, 255)
    if row.get("outside") == "keep":      # the white snow round the field in the snow Moments
        pass
    elif outside.texture is None or outside.texture == material.texture:
        r, g, b = (int(round(v)) for v in out_mean)
        struct.pack_into("<I", outside.record, 0x18, 0xFF000000 | (r << 16) | (g << 8) | b)
    elif not outside_colours:
        texture = scene.textures[outside.texture]
        pal = np.frombuffer(bytes(texture.palette), np.uint8).reshape(256, 4).astype(float).copy()
        w, h = texture.width, texture.height
        now = pal[np.frombuffer(bytes(texture.pixels[:w * h]), np.uint8)][:, 2::-1].mean(0)
        pal[:, 2::-1] = np.clip(np.rint(pal[:, 2::-1] * (out_mean / np.maximum(now, 1.0))), 0, 255)
        texture.palette = pal.astype(np.uint8).tobytes()
    else:
        texture = scene.textures[outside.texture]
        flat = base / base.mean(0, keepdims=True)
        w, h = texture.width, texture.height
        pic = np.clip(np.rint(out_mean * _resized(flat, (w, h))), 0, 255)
        scene.textures[outside.texture] = sb.p8_texture(
            texture, np.dstack([pic, np.full(pic.shape[:2], 255.0)]).astype(np.uint8), palette_cap=outside_colours)
    new_mean = want.reshape(-1, 3).mean(0)
    # "paint": a painted green that the colour rule would take for grass (the Packers' end zone of Super Bowl XXXII)
    entries = 0 if row.get("end_zones") == "paint" else _end_zones(scene, tuple(new_mean * unworn), float(row.get("end_zone", 1.0)))
    check_paint(paint, _paint_state(scene, material.texture, outside.texture), zones, chosen)
    logo_levels = _sharp_logo(scene)
    decoded, system, video = sb.serialize(scene)
    raw = header.pack(b"SCNE", len(decoded), system, video, 0, 0, 0, 0) + bytes(decoded)
    rec2, _ = ml._scene(raw, tx.parse_chunks(raw, allow_trailing=True)[0])
    out = bytearray(decoded)
    ms.remap_uvs(out, rec2, layout="grid", size=size)
    return bytes(out), system, video, dict(light=cls, target=[round(float(v), 1) for v in target], picture=list(size),
                                           colours=colours, map_mean=[round(float(v), 1) for v in new_mean],
                                           clipped=round(clipped, 4), end_zone_entries=entries, logo_levels=logo_levels,
                                           old_mean=[round(float(v), 1) for v in old_mean],
                                           wear=None if worn is None else [round(float(v), 3) for v in worn])


#: zero bytes added after the last picture when the stream's end is too dense: the game unpacks in place, so the last
#: part of the stream must not take more room than what is still to be written (a run of zeros packs to a few bytes)
TAILS = (0, 512, 2048)


def _fit(decoded, system, video, span, optimal):
    for tail in TAILS:
        try:
            return _fit_once(bytes(decoded) + bytes(tail), system, video + tail, span, optimal)
        except RealSurfacesError as exc:
            if "needs" not in str(exc) or tail == TAILS[-1]:
                raise


def _fit_once(decoded, system, video, span, optimal):
    """A scene of a new decoded size in the field span's stored size with the retail loader scratch word kept (the
    2026-09-03 rule: raising +0x14 hangs the loader)."""
    from . import nfl2k5_modern_color as colour
    tx, header = ms._tools()
    import nfl_vc_lz_fill as fill  # noqa: E402  (on sys.path through ms._tools())
    kind, stored, _s, _v, magic, scratch, word6, word7 = header.unpack_from(span, 0)
    require(magic == 0xFEEDBEEF and len(span) == header.size + stored, "not a compressed fixed span")
    tag = struct.unpack_from("<I", span, header.size + 4)[0]
    bits = span[header.size + 8]
    try:
        encoded = (fill.compress_optimal(decoded, stream_tag=tag, offset_bits=bits) if optimal else
                   tx.compress_vc_lz(decoded, stream_tag=tag, offset_bits=bits, max_encoded_size=stored,
                                     verify_roundtrip=False)[0])
    except tx.TxtrError as exc:
        raise RealSurfacesError(str(exc)) from exc
    require(len(encoded) <= stored, f"{len(encoded)} bytes exceed {stored}")
    notes = []

    def candidates():
        if stored - len(encoded) <= scratch:
            yield lambda: encoded
        else:
            yield lambda: fill.fill_stream(encoded, decoded, stored, slack=min(scratch, 16))[0]
            yield lambda: colour._early_fill(encoded, decoded, stored)
        # a stream that ends on a full flag group at the last byte would make the decoder read past the slot
        for _label, stream in colour._rescue_streams(encoded, decoded, stored, scratch):
            yield lambda stream=stream: stream

    for candidate in candidates():
        try:
            filled = candidate()
            padding = stored - len(filled)
            alias = tx.minimum_vc_lz_overlap_scratch(filled, stored, len(decoded))
            if padding > scratch or alias > scratch:
                notes.append(f"padding {padding}, needs {alias}, retail {scratch}")
                continue
            body = filled + bytes(padding)
            tx.check_vc_lz_native(body, stored, scratch, decoded)
        except tx.TxtrError as exc:
            notes.append(str(exc)[:80])
            continue
        back, info = tx.decompress_vc_lz(body, len(decoded))
        require(back == decoded and info.consumed_bytes == len(filled), "rebuilt stream failed its decode check")
        return header.pack(kind, stored, system, video, magic, scratch, word6, word7) + body, dict(encoded=len(encoded), stored=stored)
    raise RealSurfacesError("; ".join(notes))


def _divots(span, ratio):
    """The visible green divots follow the darker grass picture (they lie under the detail layer too)."""
    from . import nfl2k5_broadcast_greens as greens
    tx, _header = ms._tools()
    chunk = tx.parse_chunks(span, allow_trailing=True)[0]
    out, _ = tx.decode_chunk(span, chunk)
    info = tx.parse_texture(out, chunk)
    at = chunk.system_bytes + info.palette_offset
    pal = bytearray(out[at:at + 1024])
    for i in range(256):
        if pal[i * 4 + 3]:
            for k, c in enumerate((2, 1, 0)):
                pal[i * 4 + k] = min(255, max(0, round(pal[i * 4 + k] * ratio[c])))
    edited = bytes(out[:at]) + bytes(pal) + bytes(out[at + 1024:])
    return bytes(span) if edited == bytes(out) else greens.fit_span(bytes(span), edited)[0]


def surface_bundle(data, name, *, indoor, row=None):
    """(new bundle of the same size, receipt) for one finished field bundle."""
    prefix = name[:3]
    ms.bundle_parts(ms.HOME_PREFIXES[0] + name[3:])      # the version letters
    row = row or venues().get(prefix) or moments().get(prefix)
    if row is None:
        return bytes(data), None
    cls = ms.light_class(ms.HOME_PREFIXES[0] + name[3:], indoor)
    sites = ms.bundle_sites(data)
    at, size = sites["normal"]
    old_normal = bytes(data[at:at + size])
    normal, old_alpha, new_alpha = lifted_detail(old_normal, _detail_kind(prefix))
    room, end = size - len(normal), at + size
    field_at, field_size = sites["field"]
    require(field_at == 0, "unexpected bundle layout")
    span, misses = bytes(data[:field_size]), []
    if room:   # the field takes what the detail layer gave up; everything after the layer keeps its offset
        header = ms._tools()[1]
        head = list(header.unpack_from(span, 0))
        head[1] += room
        # (the present stream only has to decode: the refit writes a new one)
        painter_span = header.pack(*head) + (span[header.size:] + bytes(max(0, room)))[:head[1]]
    else:
        painter_span = span
    start = int((row.get("rung") or {}).get(name[3:5], 0))
    shade = field_shade(data) if indoor else 1.0
    field = None
    for optimal in (False, True) if not row.get("greedy_only") else (False,):
        # the slow, closest packing is worth one try, with the smallest grass picture
        for rung, (picture, colours, outside_colours) in list(enumerate(LADDER))[-1 if optimal else start:]:
            decoded, system, video, receipt = paint_field(data, span, row, prefix, cls, new_alpha / 255.0, picture, colours,
                                                          outside_colours, shade)
            try:
                field, fit = _fit(decoded, system, video, painter_span, optimal)
                break
            except ValueError as exc:
                misses.append(f"{picture} {colours}: {str(exc)[:160]}")
        if field is not None:
            break
    require(field is not None, f"{name}: the field does not fit its span: " + " | ".join(misses))
    receipt["rung"] = rung
    if rung:
        (width, height), colours, outside_colours = LADDER[rung]
        receipt["simplified"] = (f"grass picture {width} x {height} with {colours} colours instead of "
                                 f"{LADDER[0][0][0]} x {LADDER[0][0][1]} with {LADDER[0][1]}"
                                 + ("" if outside_colours else ", ground outside the lines only recoloured"))
    require(len(field) == field_size + room, "field span size changed")
    out = bytearray(field + bytes(data[field_size:at]) + normal + bytes(data[end:]))
    require(len(out) == len(data) and out[end:] == data[end:], "the loan left its field and detail layers")
    receipt["loan"], receipt["scope_size"] = room, len(data)
    if "divots" in sites and _surface(prefix) == "grass":
        ratio = [n / max(1.0, o) for n, o in zip(receipt["map_mean"], receipt["old_mean"])]
        at, size = sites["divots"]
        try:
            out[at:at + size] = _divots(bytes(data[at:at + size]), ratio)
        except ValueError:
            receipt["divots"] = "kept"
    require(len(out) == len(data), "bundle size changed")
    return bytes(out), dict(receipt, name=name, field_shade=round(shade, 3), before=sha(data), after=sha(out), detail_alpha=[round(old_alpha, 1), round(new_alpha, 1)],
                            misses=len(misses), fit={k: v for k, v in fit.items() if isinstance(v, (int, str))})


def snow_table():
    """The snow picture's 256 colours as the game stores them (blue, green, red, opacity)."""
    out = bytearray(1024)
    for depth, opacity in enumerate(SNOW_OPACITY):
        r, g, b = SNOW_THIN if depth < 8 else SNOW_DEEP
        out[4 * depth:4 * depth + 4] = bytes((b, g, r, opacity))
    return bytes(out)


def _snow_tokens(table):
    """The colour table as literals and repeats of an earlier entry (a repeat never runs past its own start)."""
    n = len(table)
    cost, step = [0] * (n + 1), [None] * n
    for i in range(n - 1, -1, -1):
        cost[i], step[i] = 9 + cost[i + 1], ("L", table[i])
        for distance in (4, 8, 16, 32, 64, 128, 252):
            if distance > i:
                break
            length = 0
            while length < distance and i + length < n and table[i + length] == table[i - distance + length]:
                length += 1
                if length >= 3 and 17 + cost[i + length] < cost[i]:
                    cost[i], step[i] = 17 + cost[i + length], ("M", distance, length)
    out, i = [], 0
    while i < n:
        out.append(step[i])
        i += 1 if step[i][0] == "L" else step[i][2]
    return out


def snow_cover(span):
    """The snow picture's stored resource with the new colours. Its header, size and the depths are the game's own."""
    tx, header = ms._tools()
    import nfl_vc_lz_fill as fill
    chunk = tx.parse_chunks(bytes(span), allow_trailing=True)[0]
    decoded, info = tx.decode_chunk(bytes(span), chunk)
    require(info is not None and sha(decoded) == SNOW_DECODED, "the snow picture is not the game's own")
    size, tag, bits, tokens = fill.parse_tokens(bytes(span[header.size:header.size + info.consumed_bytes]))
    keep, at = [], 0
    for token in tokens:
        if at >= size - 1024:
            break
        keep.append(token)
        at += 1 if token[0] == "L" else token[2]
    require(at == size - 1024, "the snow picture's colours do not start their own token")
    want = decoded[:-1024] + snow_table()
    stream = fill.serialize(size, tag, bits, keep + _snow_tokens(snow_table()))
    pad = chunk.stored_size - len(stream)
    require(0 <= pad <= chunk.overlap_scratch_bytes, "the snow colours do not fit their place")
    out = bytes(span[:header.size]) + stream + bytes(pad)
    tx.check_vc_lz_native(out[header.size:], chunk.stored_size, chunk.overlap_scratch_bytes, want)
    require(tx.decode_chunk(out, chunk)[0] == want and len(out) == header.size + chunk.stored_size, "the snow picture reads back wrong")
    return out


def _snow_site(archive):
    """(offset on the disc, stored resource) of the snow picture, found by name: other options move it in its file."""
    tx, header = ms._tools()
    entry = next((e for e in archive.entries if e.name_id == GAME_DATA), None)
    require(entry is not None, "the disc has no gamedata.iff")
    data = archive.read(entry.virtual_offset, entry.size)
    for chunk in tx.parse_chunks(data, allow_trailing=True):
        if chunk.kind == "TXTR" and (chunk.system_bytes, chunk.video_bytes) == (128, 132096):
            span = data[chunk.offset:chunk.offset + header.size + chunk.stored_size]
            if SNOW_NAME.encode("utf-16le") in tx.decode_chunk(data, chunk)[0][:128]:
                return entry.virtual_offset + chunk.offset, span
    raise RealSurfacesError("the disc has no snow picture")


def field_shade(data):
    """The share of light the turf's colour allows for under the light step's own ``shadow`` picture (1.0: none there).
    A broadcast exposes for the shaded field, so the turf is made lighter by it; by the whole average, though, the lit
    turf in front of the player came out 14 % too light in Minnesota. ``SHADE_BALANCE`` of the loss puts the error
    evenly on the lit and the shaded parts. Only the turf between the goal lines counts, the end zones are paint."""
    from . import nfl2k5_stadium_shadow as shadow
    alpha = shadow.read_alpha(data)
    if alpha is None or alpha.max() > LIT_ALPHA_MAX:        # the 2004 picture, made for the game's own shader
        return 1.0
    k = 1 - alpha[128 - 62:128 + 62, 128 - 33:128 + 33].astype(float) / 255      # 0.7345 m a texel
    return 1 - SHADE_BALANCE * (1 - float((k * (1 - LIT_DETAIL * (1 - k))).mean()))


def _task(job):
    """Worker: one field bundle, a pure function of the job."""
    name, row, before = job
    try:
        after, receipt = surface_bundle(before, name, indoor=bool(row.get("indoor")), row=row)
    except ValueError as exc:   # a field with someone's own large art can miss its span: that one keeps its surface
        after, receipt = before, dict(name=name, before=sha(before), after=sha(before), scope_size=0, kept=str(exc)[:300])
    return name, after, receipt


def applied(target):
    """The receipt of this step on a disc, or None."""
    from . import nfl2k5_broadcast_greens as greens
    path = greens.receipt_path(target)
    doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return doc.get("real_surfaces")


def apply_to_image(target, *, progress=None, workers=None, anniversary_receipt=None):
    """The last field pass on a disposable Studio build, straight after Broadcast greens. Bundles are independent and
    written in name order, so the bytes do not depend on ``workers``. The record joins the Broadcast greens receipt.
    ``anniversary_receipt``: the record of the step that wrote the Moment fields; it takes their new checksums, as it does
    in Broadcast greens, because the build's last check compares every one of those files with it."""
    from . import nfl2k5_broadcast_greens as greens
    from . import nfl2k5_late_steps as late
    from . import nfl2k5_modern_color as colour
    from . import nfl2k5_modern_venues_2026 as modern_venues
    say = progress or (lambda *args: None)
    path = greens.receipt_path(target)
    require(path.exists(), "Real surfaces follow Broadcast greens; its receipt is missing")
    record = json.loads(path.read_text(encoding="utf-8"))
    rows = {**venues(), **moments()}
    with ms._outer_image()(str(target)) as archive:
        names = {n: e for n, e in greens.entries(archive).items() if n[:3] in rows}
        done = record.get("real_surfaces")
        if done is not None:
            require(done.get("schema") == SCHEMA and done.get("revision") == REVISION, "foreign Real surfaces record")
            require(all(sha(archive.read(names[n].virtual_offset, names[n].size)) == r["after"]
                        for n, r in done["bundles"].items()), "a field changed after Real surfaces")
            if done.get("snow", {}).get("after"):
                require(sha(_snow_site(archive)[1]) == done["snow"]["after"], "the snow changed after Real surfaces")
            return dict(state="applied", bundles=len(done["bundles"]), bytes_written=0, already_applied=True)
        jobs = [(n, rows[n[:3]], archive.read(e.virtual_offset, e.size)) for n, e in sorted(names.items())]
    require(jobs, "no home field to surface")
    if workers is None:
        workers = late.worker_count(len(jobs), "NFL2K5_SERIAL_REAL_SURFACES", per_worker_mb=600, legacy=4)
    cache = late.StepCache.open("real-surfaces", **late.step_code("real-surfaces"))
    keys, answers = {}, {}
    if cache is not None:
        for i, (name, row, before) in enumerate(jobs):
            keys[i] = cache.key(name, json.dumps(row, sort_keys=True), late.sha(before))
            hit = cache.get(keys[i])
            if (isinstance(hit, dict) and isinstance(hit.get("after"), bytes) and isinstance(hit.get("rec"), dict)
                    and hit["rec"].get("before") == sha(before) and hit["rec"].get("after") == sha(hit["after"])
                    and len(hit["after"]) == len(before)):
                answers[i] = (name, hit["after"], hit["rec"])
    computed = late.ordered_map(_task, [job for i, job in enumerate(jobs) if i not in answers], workers)
    work = {}
    for i, job in enumerate(jobs):
        if i in answers:
            name, after, rec = answers[i]
        else:
            name, after, rec = next(computed)
            if cache is not None:
                cache.put(keys[i], dict(after=after, rec=rec))
        work[name] = (after, rec)
        say("Real surfaces: " + name, i + 1, len(jobs))
        if rec.get("simplified") or rec.get("kept"):      # never silent
            say(f"Real surfaces: {name}: " + (rec.get("simplified") or f"{KEPT_WORDS}: {rec['kept']}"), i + 1, len(jobs))
    cr, vr, sr = colour.read_image_receipt(target), modern_venues.read_receipt(target), ms.read_receipt(target)
    written = 0
    with ms._outer_image()(str(target), writable=True) as archive:
        for name, (after, rec) in work.items():
            e = names[name]
            before = archive.read(e.virtual_offset, e.size)
            require(sha(before) == rec["before"], "field changed while preparing")
            if after != before:
                end = rec["scope_size"]
                require(after[end:] == before[end:], "Real surfaces left the field resources")
                written += archive.write(e.virtual_offset, after[:end])
                require(archive.read(e.virtual_offset, e.size) == after, "image readback differs")
            if cr is not None:
                ms._update_colour_receipt(cr, name, after)
            for doc in (vr, sr):
                if doc is not None and name in doc.get("bundles", {}):
                    doc["bundles"][name]["applied_sha256"] = sha(after)
            for asset in anniversary_receipt["fields"]["assets"] if anniversary_receipt is not None else ():
                if asset["alias"] == name:
                    require(asset["after"] == rec["before"], f"{name}: changed after the Anniversary fields")
                    asset["before_surfaces"], asset["after"] = asset["after"], sha(after)
            if name in record["bundles"]:
                record["bundles"][name]["after"] = sha(after)
        try:
            at, before = _snow_site(archive)
            after = snow_cover(before)
            written += archive.write(at, after)
            require(archive.read(at, len(after)) == after, "image readback differs")
            snow = dict(before=sha(before), after=sha(after))
        except RealSurfacesError as exc:      # someone's own snow stays; never silent
            snow = dict(kept=str(exc))
            say(f"Real surfaces: snow: {KEPT_WORDS}: {exc}", len(jobs), len(jobs))
    if cr is not None:
        colour._save_image_receipt(target, cr)
    if vr is not None:
        modern_venues._save_receipt(target, vr)
    if sr is not None:
        ms.save_receipt(target, sr)
    record["real_surfaces"] = dict(schema=SCHEMA, revision=REVISION, bundles={n: r for n, (_a, r) in work.items()},
                                   snow=snow)
    greens.save(path, record)
    kept = {n: r["kept"] for n, (_a, r) in sorted(work.items()) if "kept" in r}
    return dict(state="applied", bundles=len(work), venues=len({n[:3] for n in work if n[0] == "s"}),
                moments=len({n[:3] for n in work if n[0] == "a"}), bytes_written=written, kept=kept, snow=snow,
                simplified={n: r["simplified"] for n, (_a, r) in sorted(work.items()) if r.get("simplified")})
