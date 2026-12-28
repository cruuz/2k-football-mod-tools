"""First Person Football: today's helmet from inside (b82). EXPERIMENTAL.

The helmet the player looks out of is one small file, FirstPerson.iff: brow pads (points with brightness, one picture), face
mask bars and visor (points only) and a comic font for the name on the pad. This step takes the file from the person's own
disc and changes it there; no part of it is in this release.

* pads: dark and matte with a seam and a mesh, drawn below by rule; the brow sits a little higher, so more field shows
* bars: the same course, about 40 percent thinner, a light upper edge; the program still gives them the club's mask color.
  The two uprights stand outside the scorebar, the lowest bar lies under the picture's edge
* name: the letters of the game's own font6 from the same disc, light on the dark pad
* visor (only players who wear one): 10 percent for a clear one, 22 for a dark one; it was 44 percent gray for both

File and archive keep their sizes and the pieces need less memory than before (67,584 bytes of pictures instead of 71,680).
In the program four places change in place, all run only while First Person Football is on: 0x7966F, 0x7A352 and 0x7A365 (visor),
0x7C7D6 (name).
The scorebar's clock may look for a font of the same name, but only inside GAMEDATA; it never sees this one.
"""
from __future__ import annotations

import hashlib
import struct
from pathlib import Path

from .nfl2k5_bump_strength import _section_for_offset, _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

SCHEMA = "nfl2k5-first-person-helmet-v1"
OWNER = "first_person_helmet"
BUILD_CAPTION = "Modern helmet in First Person Football"
HELP_TEXT = "The view from inside the helmet has dark pads, thinner bars and a clearer visor, so you see more of the field."
REQUESTS = ()                     # in place: no new code page, data or file growth
FILE, FONTS, FONT_NAME = "FirstPerson.iff", "global.iff", "FirstPersonComic"
FILE_SIZE = 90640
SCENE, CHARGE, FONT = 1, 2, 6     # the three pieces of the file this step changes; the others belong to other steps (the
                                  # scoreboard art of the ESPN boards) and stay at their places
RETAIL_PIECES = {SCENE: "69cbab0ff739b234ebe9898b841da7db570105e15de9a266e16c4aceb80d0b82",
                 CHARGE: "a2d093f7a962e48934f419f49da1beb8f4ddeebe823eb9737b66778187b5529e",
                 FONT: "8d3f99e105e5823fa91cdca9d0d2f0860ab2e161b86357ee976dedd7740b63d6"}
PICTURE = (256, 128)
# The bar of the speed burst: material, its old color, its new one (alpha, red, green, blue): dark glass, thin light rim, red fill.
# The fill's own picture runs from red to yellow; the red color over it leaves one red.
CHARGE_COLORS = (("blueback", 0x7F1B2CFF, 0xA014161A), ("shadow", 0x7F0C1473, 0x7F000000),
                 ("red_yellow_bar", 0xFFFFFFFF, 0xFFE0202E), ("blue_bar", 0xFF1B2CFF, 0xFFC4C8D0))
CHARGE_RIM = .7                   # of the old rim's width
STEP = 2                          # levels of brightness in the picture, so that it packs into the old file's room
CLEAR, DARK = 26.0, 56.0          # of 255


class HelmetError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise HelmetError(message)


# --- the program -----------------------------------------------------------------------------------------------------

VISOR_VA = 0x7966F                # FUN_00079610 fades the helmet's materials; a material with a reflection is the visor
RETAIL_VISOR = bytes.fromhex("0fb651098955fcdb45fcd95dfcd945fcd80d8c5c4e00d81d80414e00d94508dfe0f6c4417516"
                             "d80d10dd4e00a140ebb50051d91c24e827e7ffffeb44")
NAME_VA = 0x7C7D6                 # color of the name: black with the fade's strength
RETAIL_NAME = bytes.fromhex("8b1590f3b500b9d0f2b500e86aa3fcff")


def _visor_code() -> bytes:
    a = bytearray(b"\x80\x79\x09\x00" + b"\xd9\x45\x08")              # cmp byte [ecx+9],0 ; fld [ebp+8]
    a += b"\x74" + bytes([0x796AB - (VISOR_VA + len(a) + 2)])          # je: no reflection, on to the next question as before
    a += b"\xa1" + struct.pack("<I", 0xB5EB40)                        # mov eax,[visor of this player]: 1 clear, 2 dark
    at = VISOR_VA + 48 - 4                                            # three numbers at the end of the place, index 1 to 3
    a += b"\xd8\x0c\x85" + struct.pack("<I", at)                      # fmul dword [eax*4+at]
    a += b"\x51\xd9\x1c\x24"                                          # push ecx ; fstp [esp]
    a += b"\xe8" + struct.pack("<i", 0x77DD0 - (VISOR_VA + len(a) + 5))
    a += b"\xeb" + bytes([0x796EF - (VISOR_VA + len(a) + 2)])
    return bytes(a.ljust(48, b"\x90")) + struct.pack("<3f", CLEAR, DARK, DARK)


def _name_code() -> bytes:
    return b"\xa1" + struct.pack("<I", 0xB5F390) + b"\x0d\xff\xff\xff\x00" + b"\xa3" + struct.pack("<I", 0xB5F2F0) + b"\x90"


# FUN_0007A230 dresses the helmet for a new pair of eyes and gives the visor its color; between two fades nothing else sets it
VISOR_COLORS = (("visor_dark", 0x7A352, 0x101818, DARK), ("visor_clear", 0x7A365, 0x586060, CLEAR))


def _color(rgb: int, strength: float) -> bytes:
    return b"\xc7\x40\x18" + struct.pack("<I", int(strength) << 24 | rgb)              # mov dword [eax+0x18],color


SITES = (*((label, va, _color(rgb, 112), _color(rgb, strength)) for label, va, rgb, strength in VISOR_COLORS),
         ("visor", VISOR_VA, RETAIL_VISOR, _visor_code()), ("name_color", NAME_VA, RETAIL_NAME, _name_code()))


def status(payload: bytes) -> str:
    """'retail', 'applied' or 'foreign'."""
    try:
        image = XbeImage(payload)
        found = {"retail" if image.read(va, len(old)) == old else "applied" if image.read(va, len(new)) == new else "foreign"
                 for _label, va, old, new in SITES}
        return found.pop() if len(found) == 1 else "foreign"
    except (ValueError, KeyError, IndexError, struct.error):
        return "foreign"


def _write(payload: bytes, wanted: str) -> tuple[bytes, dict]:
    state = status(payload)
    require(state != "foreign", "the First Person routines in this executable are not the ones this option knows; "
                                "rebuild from a supported USA retail source")
    if state == wanted:
        return payload, {"already_applied": True, "changed_bytes": 0, "edits": []}
    image, out, edits, touched = XbeImage(payload), bytearray(payload), [], set()
    for label, va, old, new in SITES:
        before, after = (old, new) if wanted == "applied" else (new, old)
        at = image.offset(va, len(before))
        require(len(before) == len(after) and bytes(out[at:at + len(before)]) == before, f"{label}: unexpected bytes")
        out[at:at + len(after)] = after
        edits.append({"label": label, "va": hex(va), "bytes": len(after)})
        touched.add(_section_for_offset(_sections(payload), at).index)
    for section in _sections(bytes(out)):
        if section.index in touched:
            out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    result = bytes(out)
    require(status(result) == wanted, "the First Person helmet does not read back")
    return result, {"edits": edits, "code_bytes": 0, "writable_bytes": 0, "readonly_bytes": 0,
                    "changed_bytes": sum(a != b for a, b in zip(payload, result))}


def apply(payload: bytes) -> tuple[bytes, dict]:
    return _write(payload, "applied")


def restore(payload: bytes) -> tuple[bytes, dict]:
    return _write(payload, "retail")


# --- the file --------------------------------------------------------------------------------------------------------
# The game sets every piece on the screen by a scale, a half turn, a pitch and a shift, then looks at it flat (FUN_0007C220:
# 0x4EDAE0, 0x4EDAF0, 0x4EDB00, 0x4EDB10). Everything below is laid out in those screen units: x -320..320, y -240..240.
PLACE = {"bar": ((1.9, 1.09, 1.0), 7000, (0, -310, -450)), "pad": ((2.0, 2.2, 1.0), -4000, (0, -560, -1))}
PAD_LIFT, BAR_WIDTH = .88, .58
SPAN_X, LOW_Y, SPAN_Y = 384.0, 134.0, 186.0         # the picture covers |x| 0..384, y 134..320; left and right mirror it
UPRIGHT_TOP, UPRIGHT_FOOT, LOWEST_DROP = 228.0, 190.0, 20.0


def _np():
    from .runtime_dependencies import require_numpy
    return require_numpy("First Person helmet")


def _tools():
    from . import nfl2k5_scne_builder as scenes
    from . import nfl2k5_jaguars_logo_2026 as art
    return scenes, art._tools()[0]


def _angle(name):
    np = _np()
    turn = PLACE[name][1] / 65536 * 2 * np.pi
    return np.cos(turn), np.sin(turn)


def _points(shape, name):
    np = _np()
    raw = np.frombuffer(shape.streams[0], "<i2").reshape(-1, shape.stride(0) // 2)[:, :3]
    record = struct.unpack("<64f", shape.record)
    scale, _turn, shift = PLACE[name]
    p = (raw / 32767.0 * record[18] + np.array(record[8:11])) * np.array(scale) * np.array([-1, 1, -1])
    c, s = _angle(name)
    return np.stack([p[:, 0], p[:, 1] * c - p[:, 2] * s, p[:, 1] * s + p[:, 2] * c], 1) + np.array(shift), raw


def _set_points(shape, name, q):
    np = _np()
    record, (scale, _turn, shift), (c, s) = struct.unpack("<64f", shape.record), PLACE[name], _angle(name)
    q = q - np.array(shift)
    p = np.stack([-q[:, 0], q[:, 1] * c + q[:, 2] * s, q[:, 1] * s - q[:, 2] * c], 1) / np.array(scale)
    raw = (p - np.array(record[8:11])) / record[18] * 32767
    require(abs(raw).max() < 33000, "a point leaves the shape's box")
    out = np.frombuffer(shape.streams[0], "<i2").reshape(-1, shape.stride(0) // 2).copy()
    out[:, :3] = np.round(np.clip(raw, -32767, 32767))
    shape.streams[0] = out.tobytes()


def _set_look(shape, light, uv=None):
    np = _np()
    out = np.frombuffer(shape.streams[1], np.uint8).reshape(-1, 10).copy()
    out[:, :3] = np.clip(np.round(light), 0, 255)[:, None]
    if uv is not None:
        struct.pack_into("<4f", shape.record, 48, .5, .5, .5, .5)
        out[:, 4:8] = np.round((uv * 2 - 1) * 32767).astype("<i2").view(np.uint8).reshape(-1, 4)
    shape.streams[1] = out.tobytes()


def _pieces(shape, raw):
    """(piece of every point, welded number of every point): triangles that share a place belong together."""
    np = _np()
    scenes, _tx = _tools()
    known: dict = {}
    weld = np.array([known.setdefault(tuple(int(v) for v in row), len(known)) for row in raw])
    parent = list(range(len(known)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for sub in shape.submeshes:
        for mode, index in scenes.decode_words(sub.words):
            require(mode == 6, "the helmet is not made of strips")
            for k in range(len(index) - 2):
                a, b, c = index[k:k + 3]
                if a != b and b != c and a != c:
                    parent[root(weld[a])] = root(weld[b])
                    parent[root(weld[b])] = root(weld[c])
    return np.array([root(i) for i in weld]), weld


def picture():
    """Brightness 0..255, 256 x 128: half the brow pad, two side pads, the dark gaps between them. Drawn at four times the size."""
    np = _np()
    (width, height), k = PICTURE, 4
    yy, xx = np.mgrid[0:height * k, 0:width * k]
    x, y = (xx + .5) / (width * k) * SPAN_X, LOW_Y + SPAN_Y - (yy + .5) / (height * k) * SPAN_Y
    image = 9 + 5 * np.clip((y - LOW_Y) / SPAN_Y, 0, 1)
    for left, right, foot, radius, brow in ((-300, 205, 163, 16, True), (212, 297, 158, 13, False), (304, 378, 158, 13, False)):
        top = 400.0
        dx = np.abs(x - (left + right) / 2) - ((right - left) / 2 - radius)
        dy = np.abs(y - (foot + top) / 2) - ((top - foot) / 2 - radius)
        depth = radius - np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) - np.minimum(np.maximum(dx, dy), 0)
        value = 18 + 38 * np.sqrt(1 - (1 - np.clip(depth / 9, 0, 1)) ** 2) - 7 * np.clip((y - foot - 20) / 90, 0, 1)
        value += 40 * np.exp(-((depth - 3.2) / 1.7) ** 2) * np.clip((foot + 16 - y) / 12, 0, 1)
        value -= 22 * np.exp(-((depth - 13.5) / .9) ** 2)
        along = np.where(np.abs(dy) < np.abs(dx), y, x)
        value += 34 * np.exp(-((depth - 15.6) / .8) ** 2) * (np.mod(along, 7.5) < 4.5)
        row = np.floor((yy + .5) / (4 * k))                     # the mesh repeats every four pixels: that packs well
        a, b = np.mod((xx + .5) / (4 * k) + .5 * np.mod(row, 2), 1) - .5, np.mod((yy + .5) / (4 * k), 1) - .5
        hole = np.clip((.31 - np.hypot(a, b)) / .10, 0, 1) * np.clip((depth - 20) / 2, 0, 1)
        if brow:                                    # the middle stays plain: the name stands there
            hole = hole * np.clip(np.clip((y - 243) / 4, 0, 1) + np.clip((x - 122) / 4, 0, 1) * (y < 246), 0, 1)
        edge = np.clip(depth / 1.2, 0, 1)
        image = np.where(depth > 0, value * (1 - .62 * hole) * edge + 8 * (1 - edge), image)
    return (np.clip(np.round(image.reshape(height, k, width, k).mean((1, 3)) / STEP), 0, 255 // STEP) * STEP).astype(np.uint8)


RIM_BROW = ((57, 171.7), (110, 169.7), (166, 166.8))          # x and height of the brow's rear edge, a little higher than the old one
RIM_SIDE = (165.7, 212, 240, 261, 279, 296, 313, 334, 394.9, 466.5)     # x of the shell's ten edge points, close together where it bends


def _rim(q, piece):
    """The edge between the pads and the field: one curve without the old step beside the brow; it nowhere hides more of the field."""
    np = _np()
    x = np.abs(q[:, 0])
    for name in sorted(set(piece.tolist())):
        v = np.where(piece == name)[0]
        if q[v, 0].min() < 0 < q[v, 0].max():
            for at, height in RIM_BROW:
                edge = v[(np.abs(x[v] - at) < 2) & (q[v, 1] < 175) & (q[v, 2] < -300)]
                require(len(edge), "the brow has no edge where this step expects it")
                q[edge, 1] = height
        elif x[v].max() > 400:
            edge = v[(q[v, 1] < 170) & (x[v] < 500)]
            old = np.unique(np.column_stack([x[edge], q[edge, 1:]]).round(3), axis=0)
            require(len(old) == len(RIM_SIDE), "the shell has other edge points than this step expects")
            line = old.copy()
            line[0, 1] = RIM_BROW[-1][1]
            step = np.diff(line, axis=0) / np.diff(line[:, 0])[:, None]
            slope = np.vstack([step[:1], (step[1:] + step[:-1]) / 2, step[-1:]])
            for j in edge:
                i = int(np.abs(old[:, 0] - x[j]).argmin())
                to = RIM_SIDE[i]
                k = min(max(int(np.searchsorted(line[:, 0], to)) - 1, 0), len(line) - 2)
                wide = line[k + 1, 0] - line[k, 0]
                t = min(max((to - line[k, 0]) / wide, 0), 1)
                new = ((2 * t ** 3 - 3 * t ** 2 + 1) * line[k] + (t ** 3 - 2 * t ** 2 + t) * wide * slope[k]
                       + (3 * t ** 2 - 2 * t ** 3) * line[k + 1] + (t ** 3 - t ** 2) * wide * slope[k + 1])
                q[j] = np.sign(q[j, 0]) * to, new[1], new[2]


def _pads(shape, texture):
    np = _np()
    _scenes, tx = _tools()
    q, raw = _points(shape, "pad")
    piece, _weld = _pieces(shape, raw)
    q[:, 1] = 320 - (320 - q[:, 1]) * PAD_LIFT
    _rim(q, piece)
    uv, light = np.zeros((len(q), 2)), np.full(len(q), 255.0)
    names = sorted(set(piece.tolist()))
    require(len(names) == 9, "the pads are not the nine pieces this step knows")
    for name in names:
        v = np.where(piece == name)[0]
        x, y = np.abs(q[v, 0]), q[v, 1]
        brow = q[v, 0].min() < 0 < q[v, 0].max()
        if not brow and (x.max() > 400 or len(v) < 20):         # the shell behind the pads and the walls of the gaps
            uv[v] = (208.5 / SPAN_X, .52)
            light[v] = np.clip(255 - (y - 90) * .5, 120, 255) if x.max() > 400 else 120
            continue
        left, right, foot = (0, 205, 163) if brow else (212, 297, 158) if x.max() < 320 else (304, 378, 158)
        start = 0 if brow else x.min()
        column = np.round(x / 4)
        low = [min(np.where(column == c)[0], key=lambda j: y[j]) for c in sorted(set(column.tolist()))]
        low = [j for j in low if y[j] < y.min() + 26]
        edge = np.polyval(np.polyfit(x[low], y[low], 2 if len(low) > 3 else 1), x)      # the curve of the pad's lower edge
        across = left + (x - start) / (x.max() - start) * (right - left)
        uv[v, 0] = np.clip(across, left + .8, right - .4) / SPAN_X
        uv[v, 1] = np.clip((LOW_Y + SPAN_Y - (y - edge + foot + .6)) / SPAN_Y, .004, .996)
    _set_points(shape, "pad", q)
    _set_look(shape, light, uv)
    image = picture()
    values = np.unique(image)
    colors = np.zeros((256, 4), np.uint8)
    colors[:, 3] = 255
    for i, value in enumerate(values.tolist()):
        colors[i, :3] = min(255, round(value * 1.05)), value, round(value * .97)        # blue, green, red
    width, height = PICTURE
    form = struct.unpack_from("<I", texture.record, 12)[0] & 0x000FFFFF | 8 << 20 | 7 << 24
    struct.pack_into("<II", texture.record, 8, width * height, form)
    texture.pixels = tx.swizzle_2d(np.searchsorted(values, image).astype(np.uint8).tobytes(), width, height, 1)
    texture.palette = colors.tobytes()


def _bars(shape):
    np = _np()
    q, raw = _points(shape, "bar")
    piece, weld = _pieces(shape, raw)
    away = np.zeros_like(q)
    polynomial = np.polynomial.polynomial
    lying, standing = [], []
    for name in sorted(set(piece.tolist())):
        v = np.where(piece == name)[0]
        (lying if np.ptp(q[v, 0]) > 60 else standing).append(v)
    require(len(lying) == 4 and len(standing) == 5, "the bars are not the nine pieces this step knows")
    curves = []
    for v in lying:                                 # every tube has a middle line; its points move towards it
        x, first = q[v, 0], np.unique(weld[v], return_index=True)[1]
        half = np.abs(x).max()
        fit = [polynomial.polyfit(x[first] / half, q[v][first, axis], 8) for axis in (1, 2)]
        middle = lambda at, fit=fit, half=half: np.stack([polynomial.polyval(at / half, f) for f in fit], -1)
        away[v, 1:] = q[v, 1:] - middle(x)
        curves.append((middle, v))
        q[v, 1:] = middle(x) + away[v, 1:] * BAR_WIDTH
    order = sorted(curves, key=lambda c: -c[0](np.array(0.0))[0])
    upper, second, lowest = order[1], order[2], order[3]                 # order[0] crosses the brow
    q[lowest[1], 1] -= LOWEST_DROP
    for v in standing:
        y = q[v, 1]
        if y.min() > 0:                             # two small ends at the brow
            continue
        first, half, center = np.unique(weld[v], return_index=True)[1], np.ptp(y) / 2, (y.max() + y.min()) / 2
        fit = [polynomial.polyfit((y[first] - center) / half, q[v][first, axis], 1) for axis in (0, 2)]
        line = np.stack([polynomial.polyval((y - center) / half, f) for f in fit], -1)
        away[v, 0], away[v, 2] = q[v, 0] - line[:, 0], q[v, 2] - line[:, 1]
        share = np.where(y > center, 1.0, 0.0)      # head or foot of the upright
        side = np.sign(q[v, 0].mean()) if abs(q[v, 0].mean()) > 40 else 0
        head, foot = side * UPRIGHT_TOP, side * UPRIGHT_FOOT
        a = upper[0](np.array(head))
        b = lowest[0](np.array(foot)) - np.array([LOWEST_DROP, 0]) if side else second[0](np.array(foot))
        b = b + np.array([0, 8.0 if side else -5.0])          # in front of the bar it crosses; the short one ends behind its bar
        q[v, 0] = foot + (head - foot) * share + away[v, 0] * BAR_WIDTH
        q[v, 1] = b[0] + (a[0] - b[0]) * share
        q[v, 2] = b[1] + (a[1] - b[1]) * share + away[v, 2] * BAR_WIDTH
    away /= np.maximum(np.linalg.norm(away, axis=1, keepdims=True), 1e-6)
    up, near = away[:, 1], away[:, 2]
    light = 74 + 50 * np.clip(.5 + .5 * up, 0, 1) + 131 * np.clip(up * .83 + near * .56, 0, 1) ** 3
    for v in standing:                              # an upright takes the light on the side that looks to the middle of the field
        inside = -np.sign(q[v, 0].mean()) if abs(q[v, 0].mean()) > 40 else -1.0
        light[v] = 74 + 25 + 131 * np.clip(away[v, 0] * inside * .75 + near[v] * .66, 0, 1) ** 3
    _set_points(shape, "bar", q)
    _set_look(shape, light)


def _scene(decoded: bytes, system: int):
    scenes, _tx = _tools()
    scene = scenes.parse(decoded, system)
    _pads(scene.shape("pad"), scene.textures[0])
    _bars(scene.shape("bar"))
    return scene


def _charge(decoded: bytes, system: int):
    np = _np()
    scenes, _tx = _tools()
    scene = scenes.parse(decoded, system)
    require([m.name for m in scene.materials] == [name for name, _old, _new in CHARGE_COLORS], "the charge bar has other materials")
    for material, (_name, old, new) in zip(scene.materials, CHARGE_COLORS):
        require(struct.unpack_from("<I", material.record, 24)[0] == old, "the charge bar has other colors")
        struct.pack_into("<I", material.record, 24, new)
    shape = scene.shape("blue_icon")
    scale = struct.unpack_from("<f", shape.record, 72)[0]
    raw = np.frombuffer(shape.streams[0], "<i2").reshape(-1, 3).copy()
    place = np.abs(raw[:, [0, 2]] / 32767 * scale)
    rim = sorted({i for _mode, index in scenes.decode_words(shape.submeshes[0].words) for i in index})
    inner = [i for i in rim if raw[i, 1] > 0 and (max(place[i, 0] - 151.7, 0) / 12.4) ** 2 + (place[i, 1] / 9.98) ** 2 < 1.25]
    rings = [inner, [i for i in rim if raw[i, 1] > 0 and i not in set(inner)], [i for i in rim if raw[i, 1] <= 0]]
    # six places a quarter, from the straight side to the round end; the flat of the rim and its slope move towards its inner edge
    corners = [sorted({tuple(place[i].round(2).tolist()) for i in ring}, key=lambda c: (-c[1], c[0])) for ring in rings]
    require(len(rim) == 192 and [len(c) for c in corners] == [6, 6, 6], "the charge bar has another rim")
    corners = np.array(corners)
    for ring, points in zip(rings[1:], corners[1:]):
        for i in ring:
            k = int(np.abs(points - place[i]).sum(1).argmin())
            raw[i, [0, 2]] = np.round(np.sign(raw[i, [0, 2]]) * (corners[0][k] + (points[k] - corners[0][k]) * CHARGE_RIM) / scale * 32767)
    glass = [i for _mode, index in scenes.decode_words(shape.submeshes[1].words) for i in index]
    raw[glass, 0] = np.round(np.sign(raw[glass, 0]) * 160.5 / scale * 32767)        # its corners would look out behind the thinner rim
    shape.streams[0] = raw.tobytes()
    return scene


LETTER_WIDE, LETTER_TALL = .6, 1.3                  # the game sets the name 1.1 wide and .6 tall; this gives the letters their own shape


def _glyphs(decoded: bytes):
    """(object, [offset of every letter's record], first letter) of a FONT piece with one range of letters."""
    at = 0x14 + struct.unpack_from("<I", decoded, 0x14)[0] - 1
    first_all, _last, ranges = struct.unpack_from("<HHI", decoded, at)
    table = at + 8 + struct.unpack_from("<I", decoded, at + 8)[0] - 1
    first, last, relative = struct.unpack_from("<HHI", decoded, table)
    require(ranges == 1 and first == first_all, "this font has more than one range of letters")
    return at, [table + 4 + relative - 1 + 96 * i for i in range(last - first + 1)], first


def _middle(decoded, letter="E"):
    _at, records, first = _glyphs(decoded)
    corners = struct.unpack_from("<16f", decoded, records[ord(letter) - first] + 16)
    return (min(corners[1::4]) + max(corners[1::4])) / 2


def _font(donor: bytes, system: int, old: bytes) -> tuple[bytes, int]:
    """font6 under the name the helmet asks for, at the height the comic letters had. (decoded, system bytes)"""
    at, _records, _first = _glyphs(donor)
    body = bytearray(donor[:32] + (FONT_NAME + "\0").encode("utf-16le"))
    body += b"\xff" * (-len(body) % 16)
    start = len(body)
    body += donor[at:system]
    body += b"\xff" * (-len(body) % 128)
    struct.pack_into("<I", body, 0x14, start - 0x14 + 1)
    _at, records, _first = _glyphs(bytes(body))
    shift = _middle(old) - _middle(donor) * LETTER_TALL
    for record in records:
        advance = struct.unpack_from("<I", body, record)[0]
        corners = list(struct.unpack_from("<16f", body, record + 16))
        for j in range(4):
            corners[4 * j] *= LETTER_WIDE
            corners[4 * j + 1] = corners[4 * j + 1] * LETTER_TALL + shift
        struct.pack_into("<I", body, record, round(advance * LETTER_WIDE))
        struct.pack_into("<16f", body, record + 16, *corners)
    word = struct.unpack_from("<i", body, start + 12)[0]                # the space between words
    struct.pack_into("<i", body, start + 12, round(word * LETTER_WIDE))
    return bytes(body) + donor[system:], len(body)


def _named_font(data: bytes, name: str):
    _scenes, tx = _tools()
    for chunk in tx.parse_chunks(data, allow_trailing=True):
        if chunk.kind == "FONT":
            decoded = tx.decode_chunk(data, chunk)[0]
            if decoded[32:32 + 2 * len(name) + 2] == (name + "\0").encode("utf-16le"):
                return chunk, decoded
    raise HelmetError(f"the disc has no font {name}")


def _chunks(data: bytes):
    _scenes, tx = _tools()
    chunks = tx.parse_chunks(data, allow_trailing=True)
    require(len(data) == FILE_SIZE and [c.kind for c in chunks] == ["TXTR", *["SCNE"] * 5, "FONT", "AUDO", "AUDO"],
            "FirstPerson.iff does not have its nine pieces")
    return chunks


def file_status(data: bytes) -> str:
    """'retail', 'applied' or 'foreign' for the three pieces of FirstPerson.iff this step owns."""
    try:
        scenes, tx = _tools()
        chunks = _chunks(data)
        if all(hashlib.sha256(data[chunks[i].offset:chunks[i].end_offset]).hexdigest() == value for i, value in RETAIL_PIECES.items()):
            return "retail"
        texture = scenes.parse(tx.decode_chunk(data, chunks[SCENE])[0], chunks[SCENE].system_bytes).textures[0]
        bar = scenes.parse(tx.decode_chunk(data, chunks[CHARGE])[0], chunks[CHARGE].system_bytes)
        if [struct.unpack_from("<I", m.record, 24)[0] for m in bar.materials] != [new for _name, _old, new in CHARGE_COLORS]:
            return "foreign"
        same = (texture.width, texture.height) == PICTURE and tx.unswizzle_2d(texture.pixels, *PICTURE, 1)
        if not same:
            return "foreign"
        np = _np()
        found = np.frombuffer(texture.palette, np.uint8).reshape(-1, 4)[:, 1][np.frombuffer(same, np.uint8)].astype(int)
        return "applied" if abs(found - picture().reshape(-1)).max() <= 2 * STEP else "foreign"  # another computer may round otherwise
    except (ValueError, KeyError, IndexError, struct.error):
        return "foreign"


def build_file(data: bytes, fonts: bytes) -> tuple[bytes, dict]:
    """The new FirstPerson.iff from the disc's own one and its global.iff; same size, every piece at its old place."""
    require(file_status(data) == "retail", "the helmet in FirstPerson.iff is not the original one")
    scenes, tx = _tools()
    chunks = _chunks(data)
    spans = {i: data[chunks[i].offset:chunks[i].end_offset] for i in (SCENE, CHARGE, FONT)}
    decoded, system, video = scenes.serialize(_scene(tx.decode_chunk(data, chunks[SCENE])[0], chunks[SCENE].system_bytes))
    bar, bar_system, bar_video = scenes.serialize(_charge(tx.decode_chunk(data, chunks[CHARGE])[0], chunks[CHARGE].system_bytes))
    donor, letters = _named_font(fonts, "font6")
    font, font_system = _font(letters, donor.system_bytes, tx.decode_chunk(data, chunks[FONT])[0])
    before = sum(chunks[i].system_bytes + chunks[i].video_bytes for i in (SCENE, CHARGE, FONT))
    after = len(decoded) + len(bar) + len(font)
    require(after <= before, "the new helmet would need more memory than the old one")
    result = bytearray(data)
    for i, kind, body, own, rest in ((SCENE, "SCNE", decoded, system, video), (CHARGE, "SCNE", bar, bar_system, bar_video),
                                     (FONT, "FONT", font, font_system, len(font) - font_system)):
        span = scenes.fixed_span_chunk(kind, body, own, rest, spans[i])[0]
        require(len(span) == len(spans[i]), "a piece of FirstPerson.iff changed its size")
        result[chunks[i].offset:chunks[i].end_offset] = span
    result = bytes(result)
    again = _chunks(result)
    require(file_status(result) == "applied" and tx.decode_chunk(result, again[SCENE])[0] == decoded
            and tx.decode_chunk(result, again[CHARGE])[0] == bar and tx.decode_chunk(result, again[FONT])[0] == font, "the new helmet does not unpack to what was drawn")
    return result, dict(memory_before=before, memory_after=after)


def image_status(image, payload: bytes) -> str:
    """'retail', 'applied' or 'foreign' for the disc: the file and the program must say the same."""
    from . import nfl2k5_historic_styles as styles
    with styles.Source(Path(image)) as disc:
        states = {file_status(disc.get(FILE)), status(payload)}
    return states.pop() if len(states) == 1 else "foreign"


def apply_to_image(image) -> dict:
    """FirstPerson.iff on the finished disc, in place and read back; a fault puts the old bytes back."""
    from tools.nfl2k5_playbook_position_recode import OuterImage
    from . import nfl2k5_historic_styles as styles
    with styles.Source(Path(image)) as disc:
        data = disc.get(FILE)
        state = file_status(data)
        if state == "applied":
            return dict(schema=SCHEMA, state="applied", already_applied=True, changed_bytes=0)
        require(state == "retail", "FirstPerson.iff on this disc is neither the original nor this option's; "
                                   "turn the option off or rebuild from a supported USA source")
        new, receipt = build_file(data, disc.get(FONTS))
        at = disc.by_id[styles.name_id(FILE)].virtual_offset
    with OuterImage(Path(image), writable=True) as archive:
        require(archive.read(at, len(data)) == data, "FirstPerson.iff changed after it was read")
        try:
            require(archive.write(at, new) == len(new) and archive.read(at, len(new)) == new, "FirstPerson.iff does not read back")
        except BaseException:
            archive.write(at, data)
            raise
    return dict(schema=SCHEMA, state="applied", changed_bytes=sum(a != b for a, b in zip(data, new)),
                sha256=hashlib.sha256(new).hexdigest(), **receipt)


__all__ = ["BUILD_CAPTION", "FILE", "HELP_TEXT", "HelmetError", "OWNER", "REQUESTS", "SITES", "apply", "apply_to_image", "build_file",
           "file_status", "image_status", "picture", "restore", "status"]
