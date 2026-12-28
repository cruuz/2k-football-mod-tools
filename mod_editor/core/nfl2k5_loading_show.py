"""What the game shows while a game loads: the studio as today's NFL Countdown, and the two pages of buttons.

Disc (loading.iff): the wall with its frame and running lettering, the room round it (steel, black glass, red light, the look of
SportsCenter's studio), the desk with the show's name, and the controller are new pictures in the places of the old ones, inside
the same bytes. The desk's top shows its picture once instead of a tile of wood. Presenter, shapes, camera and movements stay.
Executable (128 MB, wide): both clubs' light on the wall, the studio over the full width (nfl2k5_widescreen_menus.widen_studio),
LOADING and SKIP in the menus' letters, and the pages of buttons, which look every button up in the game's own table for the
setup the player chose. Source: tools/menu_look (wall.c, controls.c), tools/loading_show.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import struct

from . import nfl2k5_rdata_sites as sites
from . import nfl2k5_widescreen_menus as menus
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_loading_show"
CODE_SIZE, STATE_SIZE = 20480, 512
REQUESTS = ((OWNER, "code", CODE_SIZE, 16), (OWNER, "data", STATE_SIZE, 16))
ART = Path(__file__).resolve().parents[2] / "data/nfl2k5_loading_show"
CALLS = {"show_scene": (0xF4C82, 0x2DE60), "show_word": (0xF4EB5, 0xF1C70),
         "show_helmet": (0xF4821, 0x4A410)}
TABLE = {"show_offense": (0xF4EDC, 0xF4CA2), "show_defense": (0xF4EE0, 0xF4CA9)}


class LoadingShowError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise LoadingShowError(message)


# --- the pictures: loading.iff, outer 7 -----------------------------------------------------------------

OUTER, NAME_ID, SIZE = 7, 4150149064, 1860544
SCENE = 0x20, 0x33800                            # first system byte of the studio scene, its system bytes (the pictures follow)
WALL, WALL_PALETTE = 0, 65536                    # within the scene's pictures
WORDS, WORDS_PALETTE = 144384, 177152
WORDS_COLOUR = 0x14B0 + 24                       # colour of the lettering's material: was half clear
BANDS = ((100384, 32), (97280, 24))              # the old blue streaks and yellow lines, and their mirror on the desk: no area any more
PAGES = 0xC5140, 0x1055E0                         # loading_offensive, loading_defensive: the pictures behind the pages of buttons
PAGE_SYSTEM = 0x20 + 0x80
WALL_COLOUR = 0x10B0 + 24                        # colour of the wall's material: three quarters of the light
ROOM = {"room_back": 1, "room_left": 2, "room_rail": 4, "room_desk": 6, "room_desk_top": 7, "room_paper": 8, "room_floor": 9}   # {file: picture of the scene}
DISC = {"room_rail": ((0, 64, 200, 12, 10),), "room_desk": ((0, 34, 231, 0, 0), (34, 128, 54, 99, 8)), "room_paper": ()}
# Points the file leaves empty come from the same picture of the user's disc: from row to row in grey, with so many 256ths of the lowest
# and the highest of red, green and blue, less a step (wood is dark, steel light); the paper as it is.
MARK = bytes.fromhex("57414cff")                 # last entry of the wall's palette: this wall takes the clubs' light


def _png(name, size):
    from PIL import Image
    im = Image.open(ART / name)
    require(im.mode == "P" and im.size == size, name + ": a picture with numbers into its palette is needed")
    rgb = (im.getpalette() + [0] * 768)[:768]
    clear = im.info.get("transparency", b"")
    clear = (clear if isinstance(clear, bytes) else b"\xff" * clear + b"\0").ljust(256, b"\xff")
    return im.tobytes(), b"".join(bytes((rgb[3 * i + 2], rgb[3 * i + 1], rgb[3 * i], clear[i])) for i in range(256))


def _twiddle(pixels, width, height):
    import sys
    tools = str(ART.parents[1] / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    from nfl_txtr import swizzle_2d
    return swizzle_2d(pixels, width, height, 1)


def _with_disc(name, pixels, palette, old):
    """(numbers, colours) with the file's empty points filled from `old`, the user's own picture (h x w x 4)."""
    import numpy as np
    from .nfl2k5_sharp_helmets import joined
    index = np.frombuffer(pixels, np.uint8).reshape(old.shape[:2])
    colours = np.frombuffer(palette, np.uint8).reshape(256, 4)[:, [2, 1, 0, 3]]
    grey = np.array(old, np.int64)
    for top, end, low, high, less in DISC[name]:
        part = grey[top:end]
        g = np.maximum((part[..., :3].min(-1) * low + part[..., :3].max(-1) * high) // 256 - less, 0)
        part[..., 0], part[..., 1], part[..., 2] = g * 243 // 256, g * 252 // 256, np.minimum(g * 274 // 256, 255)
    grey[..., 3] = 255
    index, colours = joined(index, colours, colours[index][..., 3] == 0, grey.astype(np.uint8))
    return index.tobytes(), colours[:, [2, 1, 0, 3]].tobytes()


def scenes():
    from . import nfl2k5_presentation_scenes
    return nfl2k5_presentation_scenes


def open_scene(span):
    """The studio scene, read only. Its wrapper has another kind than a common scene, what is inside is one."""
    return scenes().open_resource(b"SCNE" + bytes(span[4:]), outer_index=OUTER, chunk_index=0)


def desk_top(x, _y, z):
    """The desk's top, once over its picture: 0 to 1 each way."""
    return (x + 70) / 296, (z + 32) / 178


def _desk_coordinates(span):
    """[(place, four bytes)]: the desk's top shows its picture whole; the wood ran over it several times."""
    from . import nfl2k5_models as models
    from .nfl2k5_sportscenter_studio import _corners
    opened = open_scene(span)
    scene, decoded = opened.scene, opened.decoded
    shape = next(s for s in scene["shapes"] if s["name"] == "e_desk_platform")
    lanes = models._shape_lanes(scene, shape, decoded)
    points = models.read_positions(decoded, shape, lanes)
    corners, _alone = _corners(decoded, scene, shape, "desktop")
    start = models._stream_base(scene, shape, lanes.texcoord[0]) + lanes.texcoord[1]
    out = []
    for corner in corners:
        u, v = (min(.996, max(.004, k)) for k in desk_top(*points[corner]))
        require(models.uv_in_range(u, lanes.uv_scale[0], lanes.uv_offset[0]) and models.uv_in_range(v, lanes.uv_scale[1], lanes.uv_offset[1]),
                "the desk's picture does not fit its coordinates")
        out.append((SCENE[0] + start + corner * lanes.texcoord[2], struct.pack("<2h", *models.uv_from_gltf(u, v, lanes.uv_scale, lanes.uv_offset))))
    return out


def compile_scene(span):
    """The studio scene's bytes with the renewed wall and room; same length."""
    system, pictures = SCENE[0], sum(SCENE)
    out = bytearray(span)

    def put(at, data):
        out[at:at + len(data)] = data
    for at, data in _desk_coordinates(span):
        put(at, data)
    pixels, palette = _png("wall.png", (256, 256))
    put(pictures + WALL, _twiddle(pixels, 256, 256))
    put(pictures + WALL_PALETTE, palette[:-4] + MARK)
    put(system + WALL_COLOUR, b"\xff" * 4)
    pixels, palette = _png("lettering.png", (512, 64))
    put(pictures + WORDS, _twiddle(pixels, 512, 64))
    put(pictures + WORDS_PALETTE, palette)
    put(system + WORDS_COLOUR, b"\xff" * 4)
    scene = open_scene(span)
    for picture in scenes().descriptor_summary(scene):
        name = next((n for n, i in ROOM.items() if i == picture["index"]), None)
        if name:
            size = picture["width"], picture["height"]
            pixels, palette = _png(name + ".png", size)
            if name in DISC:
                import numpy as np
                old = scenes().texture_rgba(scene, picture["index"])[2]
                pixels, palette = _with_disc(name, pixels, palette, np.frombuffer(old, np.uint8).reshape(size[1], size[0], 4))
            put(system + picture["decoded_pixel_offset"], _twiddle(pixels, *size))
            put(system + picture["decoded_palette_offset"], palette)
    for at, count in BANDS:
        put(system + at, span[system + at:system + at + 6] * count)
    require(len(out) == len(span), "the scene changed its size")
    return bytes(out)


def compile_page():
    pixels, palette = _png("controller.png", (512, 512))
    return _twiddle(pixels, 512, 512) + palette


def _places_on_disc():
    scene = sum(SCENE) + 0x8DC00
    return [(0, scene), *((at + PAGE_SYSTEM, 512 * 512 + 1024) for at in PAGES)]


def _outer(target, writable=False):
    from .nfl2k5_espn_wipes_boards import _outer_image
    return _outer_image()(target, writable=True) if writable else _outer_image()(target)


def _read(archive):
    entry = archive.entries[OUTER]
    require(entry.name_id == NAME_ID and entry.size == SIZE, "this disc's loading pictures are not the known ones")
    return entry.virtual_offset, [archive.read(entry.virtual_offset + at, n) for at, n in _places_on_disc()]


def _digests(parts):
    return tuple(hashlib.sha256(p).hexdigest() for p in parts)


def image_status(target):
    with _outer(target) as archive:
        try:
            _at, parts = _read(archive)
        except LoadingShowError:
            return "foreign"
    now = _digests(parts)
    return "retail" if now == RETAIL_ART else "applied" if now == APPLIED_ART else "foreign"


def apply_to_image(target):
    """Writes the three pictures' places on the caller's own copy of the disc."""
    with _outer(target, writable=True) as archive:
        base, before = _read(archive)
        now = _digests(before)
        if now == APPLIED_ART:
            return {"state": "applied", "changed": False}
        require(now == RETAIL_ART, "the loading pictures have other changes")
        page = compile_page()
        after = [compile_scene(before[0]), page, page]
        require(_digests(after) == APPLIED_ART, "the loading pictures came out differently")
        for (at, _n), old, new in zip(_places_on_disc(), before, after):
            archive.write(base + at, new)
            require(archive.read(base + at, len(new)) == new, "the loading pictures did not read back")
    return {"state": "applied", "changed": True, "pictures": 4}


# --- the executable -------------------------------------------------------------------------------------

def _program(base, state, career):
    out, named = bytearray(BODY), {"state": state, "career": career}
    for at, kind, name in FIXES:
        value = named[name] if isinstance(name, str) else base + name if kind < 2 else 0
        value += struct.unpack_from("<I", out, at)[0] - (base + at if kind else 0)
        struct.pack_into("<I", out, at, value & 0xFFFFFFFF)
    require(len(out) <= CODE_SIZE, "the loading show has outgrown its place")
    return bytes(out).ljust(CODE_SIZE, b"\xcc")


def _where(payload):
    if space.status(payload) != "applied":
        return None
    rows = {row["kind"]: row for row in space.layout(payload)["allocations"] if row["owner"] == OWNER}
    if not rows:
        return None
    require({k: rows[k]["size"] for k in rows} == {"code": CODE_SIZE, "data": STATE_SIZE}, "wrong place for the loading show")
    return rows["code"]["va"], rows["data"]["va"], _career(payload)


def _career(payload):
    """MyCareer's own words in memory; 0 on a disc without it."""
    from .nfl2k5_my_career import OWNER as career
    return next((row["va"] for row in space.layout(payload)["allocations"] if (row["owner"], row["kind"]) == (career, "data")), 0)


def edits(base):
    """[(name, address, the game's bytes, ours)]; base None: only the game's side counts."""
    call = lambda va, to: b"\xe8" + struct.pack("<i", to - va - 5)
    out = [(k, va, call(va, old), call(va, (base or 0) + LABELS[k])) for k, (va, old) in CALLS.items()]
    return out + [(k, va, struct.pack("<I", old), struct.pack("<I", (base or 0) + LABELS[k])) for k, (va, old) in TABLE.items()]


def status(payload):
    """retail, applied or foreign."""
    try:
        image, where, camera = XbeImage(payload), _where(payload), menus.studio(payload)
        rows = edits(where and where[0])
        if all(image.read(va, len(old)) == old for _k, va, old, _new in rows):
            return "retail" if camera != "wide" else "foreign"
        good = where and camera != "narrow" and image.read(where[0], CODE_SIZE) == _program(*where) and all(image.read(va, len(new)) == new for _k, va, _old, new in rows)
        return "applied" if good else "foreign"
    except (ValueError, KeyError, IndexError, struct.error):
        return "foreign"


def apply(payload, *, enabled=False):
    """(executable, receipt). Off by default; 64 MB and 4:3 builds keep the game's own words and pages."""
    from . import nfl2k5_widescreen as widescreen
    if not enabled:
        return payload, {"state": "off", "changed": False}
    state = status(payload)
    if state == "applied":
        return payload, {"state": state, "changed": False}
    require(state == "retail", "the loading show has other changes")
    require(space.is_scaleout(payload), "the loading show needs the 128 MB build's space")
    require(widescreen.status(payload) == "applied", "the loading show needs the wide picture")
    if menus.studio(payload) == "narrow":
        payload = menus.widen_studio(payload)
    if _where(payload) is None:
        payload, _ = space.extend_scaleout(payload, REQUESTS)
    where = _where(payload)
    payload, _ = space.install_code(payload, OWNER, _program(*where))
    payload, _ = sites.apply(payload, edits(where[0]), OWNER)
    require(status(payload) == "applied", "the loading show did not read back")
    return payload, {"state": "applied", "changed": True, "code": where[0]}


RETAIL_ART = (
    "91bcc9dedc3dd786f7e4b4afa7045442f65d79b6aa2d0d29605a04d739747b19",
    "96c6677e34db2642db9053f54ad63d077eb6f44e53c354029b10b90801460b29",
    "ea8eb8cd54f4e77cf12bd6e04a7f55a7d1ba8b8df1bde003c27e2264f986a4c5",
)
APPLIED_ART = (
    "656a1d7e4eb5edb90ffa64ca52a8de6d1fb64068f29916e81e98f19dc9e5b6a2",
    "cfc38bec1cc6859e058919a02b6d78ad5805f7f09cc2dbcc09088b3feb6488e1",
    "cfc38bec1cc6859e058919a02b6d78ad5805f7f09cc2dbcc09088b3feb6488e1",
)


# Generated by tools/loading_show/make.py
LABELS = (
    {'show_defense': 640, 'show_helmet': 673, 'show_offense': 647, 'show_scene': 608, 'show_word': 621}
)
FIXES = (
    [(78, 2, 0), (85, 2, 0), (93, 2, 0), (102, 2, 0), (127, 2, 0), (336, 2, 0), (388, 2, 0), (396, 2, 0), (427, 2, 0),
    (452, 2, 0), (462, 2, 0), (500, 2, 0), (539, 2, 0), (563, 2, 0), (573, 2, 0), (582, 2, 0), (594, 2, 0), (610, 1,
    10408), (624, 1, 11220), (655, 2, 0), (663, 1, 11840), (963, 0, 'state'), (1021, 0, 0), (1042, 1, 0), (1056, 0,
    0), (1075, 0, 0), (1082, 1, 0), (1294, 0, 0), (1418, 0, 0), (1433, 0, 'state'), (1445, 0, 0), (1458, 0, 0), (1466,
    1, 1348), (1517, 1, 480), (1529, 1, 0), (1541, 1, 0), (1553, 1, 0), (1567, 1, 0), (1575, 1, 0), (1634, 0, 0),
    (1652, 0, 0), (1666, 1, 0), (1711, 1, 0), (1755, 1, 0), (1778, 1, 0), (1819, 1, 480), (1844, 0, 0), (1850, 0, 0),
    (1898, 0, 0), (1972, 0, 0), (2022, 1, 0), (2052, 1, 0), (2082, 1, 0), (2116, 1, 0), (2183, 0, 0), (2191, 0, 0),
    (2208, 1, 0), (2217, 0, 0), (2230, 0, 0), (2236, 0, 0), (2242, 0, 0), (2263, 0, 0), (2269, 0, 0), (2291, 0, 0),
    (2301, 0, 0), (2335, 1, 0), (2369, 1, 0), (2382, 0, 0), (2478, 0, 0), (2522, 0, 0), (2528, 0, 0), (2539, 0, 0),
    (2580, 0, 0), (2596, 0, 0), (2636, 0, 0), (2799, 0, 0), (2817, 1, 0), (2833, 1, 0), (2849, 1, 0), (2865, 1, 0),
    (2951, 0, 0), (2963, 0, 0), (2999, 1, 0), (3012, 0, 0), (3059, 1, 0), (3072, 0, 0), (3119, 1, 0), (3134, 1, 480),
    (3150, 0, 0), (3170, 0, 0), (3204, 0, 0), (3332, 0, 0), (3449, 1, 0), (3463, 0, 0), (3505, 1, 0), (3511, 0, 0),
    (3554, 1, 0), (3581, 1, 0), (3810, 1, 0), (3840, 1, 0), (3905, 1, 0), (4539, 1, 0), (4622, 1, 0), (4646, 1, 545),
    (4677, 0, 'state'), (4692, 0, 0), (4737, 1, 319), (4764, 1, 0), (4776, 0, 'state'), (4785, 1, 0), (4799, 0, 0),
    (4842, 1, 0), (4873, 1, 4748), (4910, 1, 0), (4948, 0, 0), (4959, 1, 480), (4983, 1, 0), (5007, 1, 0), (5021, 1,
    0), (5035, 1, 0), (5043, 1, 0), (5075, 1, 4924), (5102, 0, 0), (5123, 1, 4748), (5150, 0, 0), (5165, 0, 0), (5191,
    1, 4748), (5218, 1, 480), (5227, 0, 0), (5249, 0, 0), (5276, 0, 0), (5288, 1, 0), (5303, 1, 0), (5322, 1, 0),
    (5351, 1, 0), (5396, 0, 0), (5407, 0, 'state'), (5419, 0, 0), (5432, 0, 0), (5441, 0, 0), (5465, 0, 0), (5479, 1,
    1348), (5500, 0, 0), (5522, 0, 0), (5538, 0, 0), (5548, 0, 0), (5565, 1, 3596), (5574, 0, 0), (5653, 0, 0), (5669,
    0, 0), (5679, 0, 0), (5685, 0, 0), (5697, 1, 5596), (5704, 1, 5596), (5709, 0, 0), (5715, 1, 5596), (5723, 0, 0),
    (5730, 0, 0), (5757, 0, 0), (5777, 0, 0), (5807, 0, 0), (5831, 1, 4676), (5884, 1, 0), (5942, 0, 0), (5949, 0, 0),
    (5954, 0, 0), (5979, 0, 0), (5994, 0, 0), (6024, 0, 0), (6048, 1, 4676), (6140, 1, 0), (6172, 1, 4576), (6178, 0,
    0), (6267, 1, 6196), (6286, 0, 0), (6311, 1, 6196), (6331, 0, 0), (6358, 1, 6304), (6397, 1, 6260), (6509, 0, 0),
    (6540, 0, 0), (6546, 0, 0), (6614, 0, 0), (6622, 0, 0), (6693, 1, 6196), (6713, 1, 6196), (6735, 1, 6456), (6759,
    0, 0), (6774, 0, 0), (6794, 1, 480), (6847, 0, 0), (6872, 0, 0), (6952, 1, 0), (6979, 1, 0), (7013, 1, 0), (7050,
    1, 0), (7078, 1, 0), (7095, 1, 0), (7123, 0, 0), (7142, 0, 0), (7157, 1, 5356), (7214, 1, 6196), (7229, 0, 0),
    (7247, 0, 'state'), (7307, 1, 6740), (7315, 0, 0), (7321, 1, 0), (7357, 1, 0), (7405, 0, 0), (7417, 0, 0), (7524,
    1, 5356), (7538, 0, 0), (7675, 0, 'state'), (7680, 0, 'state'), (7696, 0, 'state'), (7707, 0, 'state'), (7720, 0,
    'state'), (7735, 0, 'state'), (7741, 1, 7560), (7778, 1, 6348), (7794, 1, 0), (7825, 0, 'state'), (7831, 0, 0),
    (7858, 0, 0), (7870, 0, 'state'), (7946, 0, 0), (7968, 0, 0), (8010, 0, 0), (8037, 0, 0), (8071, 0, 0), (8085, 0,
    0), (8135, 1, 473), (8163, 1, 0), (8192, 1, 0), (8201, 0, 0), (8241, 0, 0), (8263, 0, 0), (8292, 1, 0), (8322, 0,
    0), (8354, 1, 0), (8373, 0, 0), (8405, 1, 0), (8440, 1, 0), (8445, 1, 0), (8498, 1, 0), (8546, 1, 0), (8588, 1,
    4748), (8609, 1, 0), (8626, 1, 0), (8648, 1, 0), (8658, 1, 0), (8695, 1, 7328), (8704, 0, 0), (8719, 1, 0), (8748,
    1, 7312), (8758, 0, 0), (8763, 0, 0), (8778, 0, 0), (8791, 0, 0), (8801, 0, 0), (8823, 0, 'state'), (8830, 0, 0),
    (8864, 1, 5200), (8873, 0, 0), (8920, 1, 5356), (8935, 0, 0), (8984, 1, 5356), (8999, 0, 0), (9053, 1, 5356),
    (9131, 0, 0), (9164, 0, 0), (9172, 1, 5052), (9185, 0, 0), (9233, 1, 5356), (9259, 0, 0), (9280, 0, 0), (9292, 0,
    0), (9301, 0, 0), (9346, 0, 0), (9374, 0, 0), (9409, 0, 0), (9428, 0, 0), (9438, 0, 0), (9456, 0, 0), (9470, 0,
    0), (9514, 0, 'state'), (9528, 0, 0), (9537, 0, 0), (9545, 0, 0), (9554, 0, 0), (9585, 1, 4748), (9593, 1, 0),
    (9598, 0, 'state'), (9614, 0, 0), (9623, 0, 0), (9642, 0, 0), (9656, 0, 0), (9665, 0, 0), (9684, 0, 0), (9702, 1,
    0), (9722, 0, 0), (9736, 0, 0), (9747, 0, 0), (9759, 1, 6064), (9793, 0, 0), (9815, 0, 'state'), (9822, 0, 0),
    (9833, 0, 0), (9842, 0, 0), (9854, 0, 0), (9884, 1, 0), (9905, 0, 0), (9926, 1, 7364), (9948, 0, 0), (9958, 0, 0),
    (9966, 0, 0), (9997, 1, 5356), (10039, 0, 0), (10066, 1, 4748), (10101, 1, 4748), (10118, 0, 'state'), (10130, 0,
    'state'), (10136, 0, 'state'), (10160, 1, 5200), (10169, 0, 'state'), (10181, 1, 7636), (10191, 0, 0), (10218, 1,
    5084), (10231, 0, 0), (10266, 1, 5356), (10289, 1, 6260), (10381, 1, 6348), (10404, 1, 0), (10567, 0, 0), (10609,
    0, 14488), (10658, 0, 0), (10682, 0, 0), (10694, 0, 0), (10712, 0, 0), (10732, 0, 0), (10748, 0, 0), (10799, 0,
    0), (10813, 0, 'state'), (10825, 0, 0), (10831, 0, 'state'), (10845, 0, 0), (10869, 0, 'state'), (10877, 1, 6672),
    (10903, 1, 6304), (11000, 1, 0), (11063, 0, 0), (11258, 1, 7560), (11264, 0, 'state'), (11273, 0, 'state'),
    (11284, 0, 'state'), (11299, 0, 0), (11316, 1, 11184), (11329, 0, 0), (11342, 0, 0), (11359, 1, 7364), (11374, 0,
    0), (11386, 0, 0), (11395, 0, 0), (11410, 1, 5356), (11425, 0, 0), (11444, 0, 0), (11455, 1, 5356), (11465, 1,
    7636), (11547, 0, 0), (11588, 1, 5312), (11621, 1, 0), (11639, 0, 0), (11664, 1, 0), (11684, 1, 0), (11714, 0, 0),
    (11725, 1, 5356), (11750, 0, 0), (11762, 1, 0), (11795, 0, 0), (11807, 0, 0), (11819, 1, 5356), (11925, 0, 0),
    (11939, 0, 0), (11965, 0, 0), (11979, 1, 7656), (11988, 0, 13368), (11995, 0, 0), (12037, 0, 0), (12154, 0, 0),
    (12201, 0, 0), (12216, 1, 5356), (12226, 0, 0), (12235, 0, 0), (12268, 1, 5356), (12294, 1, 5132), (12303, 0, 0),
    (12318, 0, 0), (12384, 1, 0), (12420, 1, 5356), (12462, 0, 0), (12470, 1, 5356), (12516, 1, 9504), (12521, 1,
    7560), (12541, 1, 5200), (12571, 1, 5052), (12579, 1, 11184), (12609, 1, 7364), (12628, 0, 0), (12643, 1, 5356),
    (12665, 0, 0), (12682, 1, 10396), (12691, 1, 10396), (12701, 0, 0), (12722, 1, 5328), (12740, 0, 0), (12766, 1,
    7176), (12782, 0, 0), (12797, 1, 5328), (12805, 0, 0), (12814, 0, 0), (12823, 0, 0), (12841, 0, 0), (12865, 1,
    10188), (12910, 0, 0), (12921, 0, 0), (12927, 0, 14488), (12933, 0, 0), (12943, 0, 0), (12969, 0, 0), (12980, 0,
    0), (13008, 1, 4676), (13044, 0, 0), (13052, 0, 0), (13069, 0, 0), (13085, 0, 0), (13119, 1, 6064), (13125, 0, 0),
    (13146, 0, 0), (13160, 0, 0), (13185, 0, 0), (13209, 1, 0), (13232, 0, 0), (13247, 1, 5356), (13261, 0, 0),
    (13298, 0, 0), (13313, 1, 5356), (13352, 1, 7636), (13368, 0, 'career'), (13800, 0, 0), (13804, 0, 0), (13808, 0,
    0), (14188, 0, 0), (14192, 0, 0), (14200, 0, 0), (14204, 0, 0), (14212, 0, 0), (14216, 0, 0), (14224, 0, 0),
    (14228, 0, 0), (14236, 0, 0), (14240, 0, 0), (14248, 0, 0), (14252, 0, 0), (14260, 0, 0), (14264, 0, 0), (14272,
    0, 0), (14276, 0, 0), (14284, 0, 0), (14288, 0, 0), (14296, 0, 0), (14300, 0, 0), (14308, 0, 0), (14312, 0, 0),
    (14320, 0, 0), (14324, 0, 0), (14332, 0, 0), (14336, 0, 0), (14344, 0, 0), (14348, 0, 0), (14356, 0, 0), (14360,
    0, 0), (14368, 0, 0), (14372, 0, 0), (14380, 0, 0), (14384, 0, 0), (14392, 0, 0), (14396, 0, 0), (14404, 0, 0),
    (14408, 0, 0), (14416, 0, 0), (14420, 0, 0), (14428, 0, 0), (14432, 0, 0), (14440, 0, 0), (14444, 0, 0), (18328,
    0, 0), (18332, 0, 0), (18336, 0, 0), (18340, 0, 0), (18352, 0, 0), (18364, 0, 0), (18376, 0, 0), (18388, 0, 0),
    (18400, 0, 0), (18412, 0, 0), (18424, 0, 0), (18428, 0, 0), (18436, 0, 0), (18440, 0, 0), (18448, 0, 0), (18460,
    0, 0), (18472, 0, 0), (18484, 0, 0), (18496, 0, 0), (18500, 0, 0), (18508, 0, 0), (18512, 0, 0), (18520, 0, 0),
    (18524, 0, 0), (18532, 0, 0), (18544, 0, 0), (18548, 0, 0), (18556, 0, 0), (18568, 0, 0), (18580, 0, 0), (18584,
    0, 0), (18592, 0, 0), (18596, 0, 0), (18604, 0, 0), (18608, 0, 0), (18612, 0, 0), (18616, 0, 0), (18620, 0, 0),
    (18624, 0, 0), (18628, 0, 0), (18632, 0, 0), (18636, 0, 0), (18640, 0, 0)]
)
BODY = bytes.fromhex(
    "8b4c24048b5424088b44240c5589e553565783e4f081ece002000089ce89c38dbc24e0000000b9ff000000668b026685c0740766"
    "ab83c202e2f131c066ab8dbc24e0000000837b1800750789f9e81c0f030089e1e81c6904008b4b10e84cf80e0089c289e1e8ac69"
    "04008b4308894424208b430c8944246489fa89e16a00e88c1c0f00d99c24c0000000f30f108424c0000000f30f100bf30f10d1f3"
    "0f595314f30f10d8f30f59da0f2f5b04760df30f105b04f30f10d3f30f5ed0f30f119c24c00000008d842480000000894424600f"
    "57c00f29000f2940100f2940200f294030f30f1110f30f114814c740280000803fc7403c0000803ff30f1006f30f114030f30f10"
    "4604f30f594b1cf30f5cc1f30f1140348b560889503889fa89e1e80f000000d98424c00000008d65f45f5e5b5dc36a0068d0000f"
    "0068771c0f00c35589e5565783e4f081ec9000000089e1e89c0603008b450889442430834c247002c74424740203030381642478"
    "0680ffff814c24780680000089e06a00506a0831c931d2e89cd202008b4d1ce8dccb02008d750cbf0001030289f883e002ff7446"
    "1c89f883e001ff748614e88ccb020089f883e002ff7624ff74460889f883e001ff3486e84ccb0200c1ef0875cbe8fcc902008d65"
    "f85f5e5dc3b808000000eb05b80600000056508b74240c83c60f83e6f089f1e89c060300834e7002c74674020303038166780680"
    "ffff814e7806800000586a00565031c931d2e89cd202005ec35589e553565783e4f081ec9000000089e1e81c690400b907000000"
    "e84cf80e0089c289e1e8ac6904008b550889e16a00e88c1c0f008d65f45f5e5b5dc3669051e8fcffffff596860de0200c35152e8"
    "fcffffff5a5985c0750568701c0f00c3b801000000eb0231c0508d4c2414e87cad02005a31c9e8fcffffff681f4e0f00c38b4424"
    "088378040074128b008138320032007508c7442404a4bde6006810a40400c390b800ca0200ffe0905589e557565351918b790492"
    "31d2897df03955f074228b59088d1cd30fb73339f072120fb77b0239c7720a29f06bc060034304eb0542ebd931c05a5b5e5f5dc3"
    "5589e55789d756be00010000539389d829cec1e80881e3ff00ff00c1ef0881e2ff00ff000fafde25ff00ff000fafd181e7ff00ff"
    "000fafc60faff901d3c1eb0801f881e3ff00ff002500ff00ff09d85b5e5f5dc35589e5565389d331c98a140b84d2741f0fb73448"
    "80ca200fbed283ce2039d6750341ebe566833800740a83c002ebd86a0158eb0231c05b5e5dc366905589e5575689d65389c383ec"
    "0885c074138b800c01000031db85c074078b9c90ac0500008b04b53000000085c0740966833800e9ac00000085db0f84ac000000"
    "0fb7038945f083f820750583c302ebf031c0837df0000f84900000008365ec00bf683700000fb60784c0740439f0751a8b570489"
    "d8e85c03000085c0740c6b45ec0c8b8070370000eb62ff45ec83c70c837dec1675cfba3c34000089d8e85c030000928b45f083c8"
    "2085d2740b83f866750683c30893eb1d83f87475f80fb7430283c82083f86f75ec66837b042075e583c306ebe00fb71083fa2075"
    "0583c002ebf385d2ba000000000f44c25a595b5e5f5dc39031d285c0750ac383c92083f96e740b420fb70c5085c975efeb350fb7"
    "4c500283c92083f96675e80fb74c500483c92083f96c75db85d2740866837c50fe2075cf668b4c500681e1dfff000075c2eb0331"
    "c0c36a0158c3669089c10fb70083c82083f86d75410fb7410231d283c82083f879753d5589e557565331db8b149de835000031f6"
    "8a043284c0741f0fb73c710c20460fbec083cf2039c774e84383fb0375d931d2eb0431d2eb065b925e5f5dc392c366905589e58b"
    "55085d89d00fb6ce25ff00ff0081e2000000ff69c0ed00000069c9ed000000c1e80825ff00ff0081e100ff000009c80513131300"
    "09d0c390559289e583ec1052d90530420000d84d08c745fc0000803fa17c00000083e003d95df0d90534420000d84d0cd95df4d9"
    "048588380000d95df8e8fcffffff5a91b8e0cb0200ffd08d4df0b870ca0200ffd0c9c3905589e557975689d65389cb8d8554ffff"
    "ff81eca000000050e8fcffffffff750cff750897e87c050000ff750cff751096e87c050000ff7514ff750893e87c0500008b4518"
    "ff7514ff7510e87c05000083c424e8c00200008d65f45b5e5f5dc39055ba000000ff89e557565389c383ec0881e3ffffff00d945"
    "0c89de89dfd8650881ce000000a081cf000000e0d80d38420000d84508d95df0d94514d86510d80d3c420000d84510d95dec6a6e"
    "59e808030000d94508d9450c25ffffff0089c10d000000d0dff1762b5191ff751497ff75f0ff75105289dad91c24e8d005000089"
    "d989da53ff75ecff750c96ff7510ff7508eb2addd85089faff751489d8ff7508ff7510ff75f0e8d005000089d989f253ff75ecff"
    "750893ff7510ff750ce8d005000083c4288d65f45b5e5f5dc36690905589e55789d75696538d8554ffffff81ecb800000050e8fc"
    "ffffff31c0d94514d8650cd99d3cffffff5b31db660fbe9070380000d90540420000d9c06689954cffffffde8d4cffffffd9e8dc"
    "e1d9c9d84d18d99d48ffffffd9c96a045a29c283fb04660fbe82703800006689854cffffffde8d4cffffffdee9d84d18d94514d8"
    "e1d99d4cffffff7f0bd8450cd99d4cffffffeb02ddd8d9854cffffff89fa43d8650cd9bd52ffffffd9853cffffffd83d44420000"
    "668b8552ffffff80cc0c66898550ffffff89f0dec9d9ad50ffffffdfbd40ffffffd9ad52ffffff8b8d40ffffffe808030000d985"
    "48ffffff898540ffffffffb54cffffffd8450852d91c24e87c050000ffb54cffffffd98548ffffffd86d10518b8540ffffffd91c"
    "24e87c05000083c41083fb0a741583fb0489d80f8ef7feffff6a095829d8e9edfeffffe8c00200008d65f45b5e5f5dc35589e553"
    "9383ec1c92d94508d95df4d9450cd955e8d94304dce9d86b08d97dfadef9668b55fa80ce0c668955f8ba000000ffd955ecd90548"
    "420000dec9d8054c420000d96df8df7de0d96dfa8b4de0e808030000d945f4d90550420000dff1761fd945ecd80d54420000d82d"
    "58420000d9055c420000decad9e8dee2dec9eb3addd8d945f4d82560420000d80d64420000d9eed9c9dbf1ddd9763ad97dfad945"
    "ecd80d68420000668b55fad82d6c42000080ce0c668955f8dec98b13d96df8df7decd96dfa81ca000000ff8b4dece808030000eb"
    "02ddd8f30f1045e8f30f104df4f30f11450cf30f114d0883c41c5b5de97c0500006690905589e55756be4434000053938d7de483"
    "ec306a0459f3a58d7de4d94508d907dbf1dac1ddd9d95de0d9450cd94704dbf1dbd1ddd931f6d955dcd945e0dff1ddd80f83c701"
    "0000d94510d95dd8d945d8d94514dff1ddd80f86a7010000d94308d94304d8e9d80d70420000d845d8d94514d9c9dbf1dbd1ddd9"
    "31c0d95dd489c2d945dcd1fad945e001f2a801dbc9ddd9deac1210360000d80d74420000d8c1d945d8d80578420000d9c9dbf1dd"
    "d9760ed945d4dbf1dbd1ddd9d95dd4eb02ddd84083f80475b8d945d8d8e9d9057c420000dcc9d9cad865d4decadf843610360000"
    "d9c0d8c2d945e0d9c9dbf1ddd9720dd945dcd9c9dbf1dbd1ddd9eb05ddd8d945e0df843612360000dcc3d945e0d9ccdbf4dddc72"
    "14d945dcd9ccdbf4dbd4dddcd9cbd95dc4d9c9eb12dddbd9c9d9cad9caf30f1045e0f30f1145c4d8c3d945e0d9c9dbf1ddd97212"
    "d945dcd9c9dbf1dbd1ddd9d95dccd9caeb0eddd8d9caf30f104de0f30f114dccdec1d945e0d9c9dbf1ddd97210d945dcd9c9dbf1"
    "dbd1ddd9d95dc8eb0cddd8f30f1055e0f30f1155c8d945c4dff1770cd945ccd945c8dff1ddd8764e8b04b5f43500008945d0ff75"
    "d85292d91c2489d8e84c0800008b55d089d8ff75d8ff75c4e84c0800008b55d089d8ff75d4ff75c8e84c0800008b55d089d8ff75"
    "d4ff75cce84c08000083c420eb02ddd8f30f105dd4f30f115dd8e949feffff4683fe070f8539feffff8d45f083c70439f80f85ff"
    "fdffff8d65f45b5e5f5dc3905589e55789d75696539181ecb4000000d94510d865088b5518d80d3c420000d94514d8650cd80d80"
    "420000d9c9dbf1dbd1ddd9d99d50ffffff6800000041ff7514ff7510ff750cff7508e80007000083c41485f67438d90588420000"
    "83ec1089f0d94514d8e1d95c240cd9450cd8c1d95c2408d98550ffffffd84508d95c2404d84508d91c24e83006000083c41085ff"
    "7438d9058842000083ec1089f8d94514d8e1d95c240cd9450cd8c1d95c2408d98550ffffffd86d10d95c2404d86d10d91c24e830"
    "06000083c4108d8554ffffff50e8fcffffff5983a544ffffff006a05d905404200008b8544ffffffd9c05999f7f9660fbe8a7038"
    "000066898d50ffffffde8d50ffffffd99550ffffffd9c96a045929d1660fbe917038000089c183e1036689954cffffffde8d4cff"
    "ffffd9954cffffff7512d9e0d99d4cffffffd9e0d99d50ffffffeb4cddd8ddd883f901742583f902743ef30f10854cffffffd985"
    "50ffffffd9e0f30f118550ffffffd99d4cffffffeb1ef30f108d50ffffffd9854cffffffd9e0f30f118d4cffffffd99d50ffffff"
    "6a09d905844200005ad3ea83e20189d1740dd94508d8c1d99d48ffffffeb0bd94510d8e1d99d48ffffff83e002927510d8450cbb"
    "e2dcd88cd99d40ffffffeb0ed86d14bbbab4b040d99d40ffffff85c989f00f44c785c0742c6aff83fa0119db83e35081c3a00000"
    "0083fa015a19c9c1e31883e14683c128e80803000025ffffff0009d893d90584420000d98550ffffffd8c9d88540ffffff505089"
    "d8d95c2404d88d4cffffffd88548ffffffd91c24e87c050000d9058c420000d98550ffffff93d8c9d88540ffffff5252d95c2404"
    "d9854cffffffdec9d88548ffffffd91c24e87c05000083c410ff8544ffffff83bd44ffffff150f854efeffffe8c00200008d65f4"
    "5b5e5f5dc36690905589e557565381ec380200008b45088b5d108985d4fdffff8b450c8985d8fdffff8b43108d90b3432a0083f8"
    "0b8b34950000000089b5d0fdffff777d85f6747931ff31f683a5e0fdffff00eb3383bddcfdffff7c746383bddcfdffff200f85c5"
    "0000008b85e0fdffff83a485f4fdffff008b85d0fdffff03780cff85e0fdffff8b85d8fdffff8b8de0fdffff0fb704488985ccfd"
    "ffff85c00f84b70000008b85ccfdffff837b18008985dcfdffff742a83bde0fdffff7f7594895d108b85d8fdffff89450c8b85d4"
    "fdffff8945088d65f45b5e5f5de9fcffffff85f67405803e00751a8b85e0fdffff8b8dd8fdffff01c001c8e8e40400009685f674"
    "0c0fbe06468985dcfdffffeba78b85ccfdffff83e86183f81977998b85ccfdffff83e8208985dcfdffffeb888b95dcfdffff8b85"
    "d0fdffffe8c80200008b95e0fdffff898495f4fdffff85c00f846bffffff0338e925ffffffd9ee85c90f845602000085ff0f8452"
    "02000089bdccfdffffd903d995d8fdffffd94314dec9d995dcfdffffdb85ccfdffffdcc9d9c9d995c0fdffffd94304d9c9dff176"
    "12dcf1d9c9d99ddcfdffffd99dc0fdffffeb04ddd8ddd88b430c83f802750b6bc7fe8985ccfdffffeb1483a5ccfdffff0083f803"
    "7508f7df89bdccfdffffd985d8fdffff31d231c9d84b1cc785f0fdffff0000803f8b85d4fdffffd86804d99dc8fdffffd995e4fd"
    "ffffd99de8fdffffd94008d99decfdffff6a008b85d0fdffff83c04050b8a0d202006a08ffd08b4b08b8e0cb0200ffd083a5bcfd"
    "ffff008b85bcfdffff8b9c85f4fdffff85db75168b85d0fdffff8b400c01c00185ccfdffffe9380100006a02bf90cb02008b85cc"
    "fdffffbe70ca020059d985dcfdffff99f7f931d231c98985c4fdffff8b85d4fdffffda8dc4fdffffd8008b0301c0d99dc4fdffff"
    "d985dcfdffffd84b100185ccfdffffd885c4fdffffd99de4fdffffd985d8fdffffd84b14d885c8fdffffd99de8fdffffff7354ff"
    "7350ffd78d8de4fdffffffd631d231c9d985dcfdffffd84b20d885c4fdffffd99de4fdffffd985d8fdffffd84b24d885c8fdffff"
    "d99de8fdffffff7354ff7358ffd78d8de4fdffffffd631d231c9d985dcfdffffd84b40d885c4fdffffd99de4fdffffd985d8fdff"
    "ffd84b44d885c8fdffffd99de8fdffffff735cff7358ffd78d8de4fdffffffd631c931d2d985dcfdffffd84b30d885c4fdffffd9"
    "9de4fdffffd985d8fdffffd84b34d885c8fdffffd99de8fdffffff735cff7350ffd78d8de4fdffffffd6ff85bcfdffff8bb5bcfd"
    "ffff39b5e0fdffff0f8f89feffffe8c0020000eb10ddd8eb02ddd8c785c0fdffff00000000d985c0fdffff8d65f45b5e5f5dc390"
    "5589e5575653518b7d088b35e80ea9008365f00089fb85f6743f0fb71385d2743883fa20742883fa7c740d89f0e8c802000085c0"
    "7514eb0583fa207411897d085a5b5e5f5de9fcffffff8b00eb038b460c0145f083c302ebbddb45f0585b5e5f5dc36690a17c0000"
    "00d9e85589e583e003ff34857838000083ec10d954240cd9eed9542408d9c9d95c2404d91c24ff751cff7518ff7514ff7510ff75"
    "0cff7508e8fcffffff83c42cc9c366905589e58b4d1c8b4518894d185d89c2e9d00500005589e553506a64a10c000000596aff5a"
    "e80803000068d2ccc860d94508d8058842000025ffffff005293bad2ccc86081cb000000f089d989d8d955f8d91c246800002f44"
    "ff75086a00e8d005000068d2ccc86068d2ccc860ff75f86800c0a044ff75086800002f44e8fcffffff83c42c89da53b9d2ccc860"
    "ff75f8b8d2ccc860680040d544ff75086800c0a044e8d00500008b5dfc83c414c9c366905589e581eca4000000d945148d8560ff"
    "ffffd8651050d80d7c420000d99d5cffffffe8fcffffffff7510d9855cffffffd84508508b4518d91c24e87c0500008b451cff75"
    "10d9855cffffffd8450c52d91c24e87c0500008b4520ff7514ff7508e87c0500008b4524ff7514ff750ce87c05000083c424e8c0"
    "020000c9c36690905589e58b451850505050ff7514ff7510ff750cff7508e8fcffffff83c420c9c35589e5680000ccffd9450868"
    "0000ccffd90594420000ff7510d8c150d91c24ff750c52d91c24e8fcffffff83c418c9c35589e5680000ccffd94510680000ccff"
    "d90588420000d8c183ec10d95c240cd90584420000d9450cd8e1d95c2408d9c9d95c2404d84508d91c24e8fcffffff83c418c9c3"
    "5589e5538d855cffffff81eca400000050e8fcffffff5b31dbd905a0420000d84d10d99d58ffffffd98558ffffffde0c9d7e3e00"
    "005050b8fafafaffd86d0cd95c2404d98558ffffffde0c9d7c3e000043d84508d91c24e87c05000081fbc70000005a5975c2e8c0"
    "0200008b5dfcc9c35589e58b451c5d89c2e900070000669055b9232120f489e58b4518c745180b0a0af48b551c5de9680b000090"
    "5589e5565383ec2c8b7510d945188b451cd9ee85f60f84c50000000fb71e85db0f84be000000d90530420000d94508d8c98b157c"
    "00000083e203d95dccd90534420000d84d0cd95dd0d9049578380000d95dd4d905b8420000d84d14d95dd8d8cad9cadff1ddd875"
    "08ddd8d905a4420000d95ddc83fb7c740750e8fcffffff5a8945e08b452083fb7cba00000000d905ac4200008945e46a07580f44"
    "c28945e87508ddd8d905a8420000d95dec8365f00083fb7cd905b44200007508ddd8d905b04200008d45d8d95df450568d45cc50"
    "e8fcffffff83c40cd80dbc420000eb06ddd9eb02ddd98d65f85b5e5dc36690905531d289e58b45088b4d0c0fb70c1185c9740966"
    "890c1083c202ebec01d0668320005dc35589e557565383ec3485c08955c00f84bc000000b97e34000096ba54585452b8f02f0400"
    "6898340000ffd08d7dc4ba6434000093b87234000085db0f45c25057e8fcffffff5650e8fcffffff68ae34000050e8fcffffff83"
    "c418b87e34000085dbb98c3400000f45c8ba5458545257b8e0490400ffd09385db7457d90578420000d84d10ff75c0d9450c83ec"
    "10d8c1d90534420000dcc9d9c9d95c240cd9450cd8e2dec9d95c2408d94508d8c1d90530420000dcc9d9c9d95c2404d9c9d86d08"
    "dec9d91c2453e8fcffffff83c418eb0231db8d65f4935b5e5f5dc39085c00f84ca0000005589e55689d653938b830c010000ff75"
    "10ff750cff7508e8fc15000083c40c85c00f859c000000b890912700ffd039c3741fa168fee50039c37416b8b0912700ffd039c3"
    "7412a16cfee50039c37574eb07b9b4340000eb05b9be34000068c8340000ba54585452b8e0490400ffd085c07451d94510d80d78"
    "4200005683ec10d9450cd8c1d90534420000dcc9d9c9d95c240cd9450cd8e2dec9d95c2408d94508d8c1d90530420000dcc9d9c9"
    "d95c2404d9c9d86d08dec9d91c2450e8fcffffff83c4188d65f85b5e5dc3c3905531c089e5565383c4808b4d080fb714418db578"
    "ffffff85d2740c83f83f74076689144640ebe66683a44578ffffff0089f1b8200f030031dbffd06683bc5d78ffffff0074248d04"
    "1b01f0e8e404000085c0741329d8660fbe141884d274dc436689545efeebef43ebd156e8fcffffffd905c0420000d84d0c8d65f8"
    "5b5edec95dc366905589e5538b45086aff5a85c0742e8b880c01000085c974248b880c0100000fb70183e83083f80977130fb749"
    "028d59d083fb0977076bc00a8d5401d05b925dc35589e5ff7508e8fcffffff925883fa25b8775740ff77108b04959841000085c0"
    "7505b8775740ffc9c36690905589e5ff7508e8fcffffff5aba806b5aff83f8557712c1e0048b901c39000085d27505ba806b5aff"
    "c992c3905589e556538b5d0853e8fcffffff5e89c20fb6c489d1c1e91080f9df76463d80000000773f83c0100fb6ca39c1723553"
    "e8fcffffffba000000ff31c9935889d8beff000000d3e80fb6c069c022010000c1e80839f00f47c6d3e083c10809c283f91875da"
    "8d65f8925b5e5dc35589e557565383ec088b55088b4d0c8955ec83fa25894df00f849c00000083f92575036a1f596a0289cb5809"
    "d383fb1f77108b04959c380000d3e8f7d083e00101c031c98b548dec83fa55771e89d3c1e3048dbb1c3900008b9b1c39000085db"
    "751a31f6bb806b5affeb1b31db31f6bf806b5aff83faff0f45dfeb0a6a0139c85e75038b5f088b7d1085f6891c8fbb775740ff74"
    "15c1e20439c875088b9a28390000eb068b9a203900008b751085c9895c8e0875196a0159eb8a6a1f83f9255a0f8560ffffff6a1f"
    "59e964ffffff585a5b5e5f5dc36690905589e55756538b450c8b75088b7d1085c0740a50e8fcffffff5993eb036aff5b6aff85f6"
    "58740756e8fcffffff5a897d10895d0c8945088d65f45b5e5f5de9fcffffff905589e5575631f65381ecc0000000d94510d80d78"
    "420000d99d40ffffffd94514d80d40420000d99d38ffffff8d8554ffffff31db50e8fcffffff8d0436898550ffffffdb8550ffff"
    "ffd99550ffffffd94508d8e1d99d3cffffffd94508dec1d99d34ffffff58660fbe841b0835000083fb05d98540ffffff6689854c"
    "ffffff660fbe841b09350000de854cffffff66898544ffffff88854bffffffd99d4cffffffd98538ffffffde8d44ffffffd8450c"
    "d9eed98550ffffffdbc9ddd985f6dee9d99d44ffffff742e6a5aba000000ff8b451859e808030000970fbe854bffffff6a6459c1"
    "e00899f7f98b55189197e80803000097eb266a7883fb015919ff83e78081c7c00000006aff8b4518c1e7185ae80803000025ffff"
    "ff0009c7ffb544ffffff89f843d98534ffffffd8a54cffffff51d91c24e87c050000ffb544ffffffd9854cffffffd8853cffffff"
    "5097d91c24e87c05000083c41083fb060f8504ffffffe8c002000085f675086a015ee9b9feffff6a0368fcfcfcffd94510d825c4"
    "42000050d91c24ff7520ff751cd94514d80d78420000d8450c52d91c24ff7508e8fcffffffddd883c41c8d65f45b5e5f5dc36690"
    "5589e556538b5d188b751cf30f104508f30f104d0cf30f105510f30f105d14f30f10652053e8fcffffff5a83f855770dc1e0048b"
    "802039000085c0752085dbb8775740ff7517a12000000083e00483f80119c025654a90ff2deef24f00f30f116520f30f115d14f3"
    "0f115510f30f114d0cf30f11450889751c8945188d65f85b5e5de9fcffffff906affb8d43400005ae9fc1500006690905589e56a"
    "ffd9450cd94510d945145ad95d108b4508d95d0cd95d085de9d81600006690905589e557565331db83ec308b45088d50ff83fa10"
    "770c0568d913008b1c8500000000d9451485dbd80dcc420000d95dc8d94514d80d78420000d95dc4747c66833b0074768d75cc31"
    "c089d989c70fb7118d5b024066895446fe0fb7510285d2741e83fa7c740a83f81275de6a115feb0485d2740b66895445cc8d5904"
    "8d470266836445cc00d945c46a0368fcfcfcff6a00ff75c856ff7510d8450c50d91c24e8fcffffffddd883c41cd94514d8058842"
    "0000d8450cd95d0ceb848d65f45b5e5f5dc3669055b88091060089e5538d9d4bfdffff81ecc0020000ffd083e3f031d28b0c1089"
    "0c1383c20481fab002000075efc7834c0200004e4f4e4589d9b880ac0200ffd081c4c00200005b5dc366909055b88091060089e5"
    "ffd05d91b880ac0200ffe0905589e557565381ecd00000008b450c8b5d10a308000000b8100000006a08975989de31c0f3a5c705"
    "000000000100000083248530000000004083f81375f2ff0504000000b80000000085c07507832520000000fde8fcffffff8b7310"
    "bff07b2ffff7c640000000753f8b430485c07412f7c604000000750a50e8fcffffff9758eb268b03bf0000ccffe88c04000085c0"
    "741689f083e00483f80119ff81e7f07b63ff81ef00003400a120000000d905d8420000d99d44ffffff89c283e201a802899538ff"
    "ffff740cd905e4420000d99d44ffffff893d0c000000f7c6480000000f859b020000b80000000085c074168b450c8b4d0c8b8000"
    "0100008d04c18b00a300000000d9ee89f0250001000083bd38ffffff00898534ffffff7427c1ee05d9056c42000083f601d99d40"
    "ffffff83e60185c07536d905ec420000d99d40ffffffeb2883bd34ffffff000f85c3050000d9431831f6d99540ffffffdff1750c"
    "d905e8420000d99d40ffffffd9431cd99d3cffffffd98544ffffffd82508430000d99524ffffffd9853cffffffdbf2dddadbc9dd"
    "d985f6d99d3cffffffd905e8420000d99d28ffffff740cd905f0420000d99d28fffffff30f108544ffffff89bd48ffffff8d8554"
    "ffffffc7854cffffff0000c442f30f118550ffffff50e8fcffffff8d8548ffffff680000ec42680000c442680040d5446a00e844"
    "0900008d8548ffffffffb544ffffff680000ec42680000a0426a00e84409000083c424d90584420000d98540ffffffd8e1d99530"
    "ffffffd9c9d88528ffffffd9952cffffffd9c0dff2763ed9050c430000d98540ffffffffb544ffffffdff1ddd8d90558420000db"
    "d2ddda680000ec425050d95c2404d91c248d8548ffffffe84409000083c410eb04ddd8ddd883bd34ffffff00752fd9853cffffff"
    "d82584420000ffb544ffffff50d91c24ffb530ffffff8d8548ffffff680000a042e84409000083c41085f6742fd98544ffffffd8"
    "2510430000ffb544ffffff50d91c24680040cb44ffb52cffffff8d8548ffffffe84409000083c410ffb544ffffff8d8548ffffff"
    "680000ec42680040d544680040cb44e844090000e8c002000083c41083bd34ffffff00752c680b0a0affb922201fffffb53cffff"
    "ff31d231c0ffb540ffffff680000dc426800009042e8680b000083c41485f6742c680b0a0affb922201fffffb524ffffff31d231"
    "c0680040cc44680000dc42ffb528ffffffe8680b000083c414f64310400f85af020000680b0a0aff68272524ff680000c4426800"
    "40d5446a006a00e8fcffffff89f8680000c0426a0068000057446a00e83006000083c428ba121110ff6a605997e8080300006800"
    "00c0426a006800c0a044680040d544e830060000680000c042e89c1200008b430483c41485c0742cf64310047526680000a84268"
    "00004442680000064350e8fcffffff83c410d905f4420000d99d3cffffffeb698b03e88c04000085c07454680000ac42bef02f04"
    "0068000044426800000643e8fcffffffba54585452b97e3400006898340000ffd683c40c85c0740ed905f8420000d99d3cffffff"
    "eb1f68dc340000ba54585452b98c340000ffd685c075ddc7853cffffff0000c042f6052000000002d905fc420000d99d40ffffff"
    "7529837b08007523680000c0416800004842680080c344e8fcffffff83c40cd90500430000d99d40ffffff8b430885c074396a02"
    "68fcfcfcff680000d243680000c041506800004842ffb540ffffffe8fcffffff83c41cd98540ffffffd8251c430000dee1d99d40"
    "ffffff8b430c85c074396a0268c7bfb9ff680000d243680000b041506800004842ffb540ffffffe8fcffffff83c41cd98540ffff"
    "ffd8251c430000dee1d99d40ffffff6a01d98540ffffffd8a53cffffff68fcfcfcff56d91c246800001042ff336800004842ffb5"
    "3cffffffe8fcffffff8b431483c41c85c00f84ad0000008b1385d274280fb73085f674150fb70a31f181e1dfff0000750883c002"
    "83c202ebe4668b006639020f8483000000d8853cffffffd9953cffffffd80528430000680000ccff6800009442680000d0415050"
    "d95c2404d9853cffffffd8054c420000d91c24e8fcffffff6a0168fcfcfcffd9052c430000d98540ffffffd8e1d8a53cffffff52"
    "d91c24680000c041d9853cffffffff7314dec16800004c4251d91c24e8fcffffffddd883c430eb06ddd8eb02ddd883bd38ffffff"
    "00d905ec4200007513ddd8d94318d9eedff17508ddd8d905e8420000d98544ffffffd825084300008b4508d90514430000c70000"
    "009042d95004d9cad95008d9431cd9eedff1daca83bd38ffffff00d9500cd9c17408ddd8d905f04200008b450883bd38ffffff00"
    "d95810d9cbd958147408ddd8d905e84200008b450883bd38ffffff00c740200000c042d95818d9501cd95024d9582cd905044300"
    "00751bddd8d94318d9eedff17408d825c8420000eb08ddd8d905fc4200008b4508f6431010d958287421d82530430000d95024d9"
    "580ceb15d9056c42000031f6d99d40ffffffe945faffffddd88b45088d65f45b5e5f5dc2040066905589e557565383ec30a12000"
    "000083e0028945c47411d905e4420000d95de0d90534430000eb0fd905d8420000d95de0d905d0420000680e0d0dff31db682725"
    "24ff50d91c24680040d544ff75e06a00e8fcffffffff75e0e89c120000a10800000083c41c8365dc008945c8d90538430000d95d"
    "e0d90520430000d95dd483fb0174137e236a010fb68b0335000058d3e00945dceb12d90524430000d95de0d90510430000d95dd4"
    "c745d80000000031f60fb6bef03400008b4ddc0fa3f972538b45c889fae89803000085c0744583ff0c741e83ff0f7419d9054043"
    "000083ff09d95dd07514d90518430000d95dd0eb09d9053c430000d95dd0ff75d450e8fcffffffd945d8d845e0d845d0dec1d95d"
    "d8595f4683fe117598d945d8d865e0d90550430000dff1ddd8730a4383fb050f8549fffffff6052000000002d90548430000d95d"
    "d07409d90544430000d95dd0d905dc42000031dbd95dcc0fb6b3f034000089f08845d88b45dc8b55d80fa3d00f82870000008b45"
    "c889f2e8980300009785ff7478807dd809d9ee7508ddd8d9054c430000680000f041ff75d0d845cc52d91c2456e8fcffffff83c4"
    "1083fe0c741a83fe0f741583fe09d905404300007510ddd8d90518430000eb06d9053c430000d845ccd955d86a0168c7bfb9ff6a"
    "00ff75d457ff75d050d91c24e8fcffffff83c41cd845e0d845d8d95dcc4383fb110f8554ffffff837dc4000f848c000000680807"
    "06ffbe5434000068080706ff6800007044680040d54468000061446a00e8fcffffff8d7de4689e9a9630689e9a96306800406144"
    "680040d54468000061446a00e8fcffffff8d45e46a0459f3a583c430ff350400000050e8fcffffff8b1d7c000000c7057c000000"
    "02000000680000b04168000068446800000c43e8fcffffff83c414891d7c0000008d65f45b5e5f5de9fcffffff66909055d9059c"
    "42000089e550d94510d8c150d95c2404d86d10d91c24ff7508e8fcffffff6a0168c7bfb9ffd9051043000052d9450cd8e1d86508"
    "d91c24680000a041ff7514d84508ff751051d91c24e8fcffffffddd883c428c9c36690905589e5565389c350e8fcffffff5989c2"
    "0fb6c483f85f774b89d1c1e90f81e1fe01000039c1733c8d04800fb6cac1e10239c1732fbb000000ff31c989d0beff000000d3e8"
    "0fb6c069c090010000c1e80839f00f47c6d3e083c10809c383f91875daeb0853e8fcffffff93588d65f8935b5e5dc3905589e58b"
    "45085de9242800005589e557565383ec3c8b592085db0f84ec0200008b433085c00f84e10200008b40088945cc85c00f84d30200"
    "008b80fc0300003d57414cff0f85c2020000ba5458545231c9688cbde600b8e0490400ffd08b15e44aa900c78398000000201d1c"
    "ff85d2741139d0740d838b98000000ff8993b00000008b15e04aa900c78318010000201d1cff85d2741139d0740d838b18010000"
    "ff8993300100008d5dd4be8c4300008d7df4eb02ddd85389f2b9c0afa600b840ab0200ffd0ddd883c31083c60cd90510b2a600d9"
    "0500000000d943f0d8e2d9cad82d20b2a600defadcc9d9c9d95bf0d90514b2a600d943f4d8e1d9c9d82d24b2a600def9d80dac43"
    "0000d95bf439df75a3d945d4d945d8d945e8d8e9d905b0430000d9c9dbf1ddd9d905b44300000f97c2dff10f97c084c27437d905"
    "b8430000d9cbdbf37633d9cbd8ecdff37635d905bc430000d9cadbf2ddda762f6a01d905c0430000dff2587732dddad9c9d9caeb"
    "20dddad9c9d9caeb18ddd8dddad9c9d9caeb0edddad9c9d9caeb06dddad9c9d9cad80dc443000031c0eb04dddbd9c9d91dc00100"
    "0085c07508ddd8d905a8430000d91dc401000085c0d9e8740addd8d80dc8430000eb02ddd98b1568fee5008d4dd4a16cfee500d9"
    "1dc8010000515250e8fcffffff8b356cfee50083c40c8365d0008b45d08b7c85d456e8fcffffff8b4dd05a8b5c8dd439c7744f89"
    "d90fb6d7c1e9100fb6c939ca73470fb6c301c039d0733eb800ff000031d2f7f1be000000ff31c989dabfff000000d3ea0fb6d20f"
    "afd0c1ea0839fa0f47d7d3e283c10809d683f91875dd89f3eb0796e824280000938365c8008b45d08b7dccf7d8252001000001f8"
    "8945c48b45c831d231f66a475ff7f7bf000000ff8945c0b8000100008b4dc029c88945bc0fb686a44300008d0cf5000000008b55"
    "bc0fafc289dad3ea0fb6d28945b88b45c00fafd08b45b801d0baff000000c1e80883c01439d00f47c246d3e009c783fe0375bd81"
    "45c8000100008b45c48345c404817dc80048000089387583837dd00174128b3568fee500c745d001000000e9e6feffff8d65f45b"
    "5e5f5dc38b158028a90083fa02751455b8a03c060089e5ffd05d85c00f94c00fb6c0c331c0c36690a18c28a9008d50fb83fa010f"
    "86ed0000008d50ff31c083fa010f87e30000005589e583ec0ce8fcffffffd905c0010000d95df8d905c4010000d95df4d9e8d905"
    "c8010000dbf1dbd1ddd9d95dfcd905cc430000d945fcdbf1dac1ddd9d95dfce8fcffffff85c07461d945fcd80dd043000052d91c"
    "24d945fcd80dd4430000ff75f4d86df851d91c246a07e8fcffffff6a0168fcfcfcff6a00d905d8430000d84dfc50d91c24687043"
    "0000d945fcd80ddc430000ff75f4d86df850d91c24e8fcffffffddd883c42ceb2b6a03d905d8430000d84dfc68fcfcfcff6a0050"
    "d91c24687a430000ff75f4ff75f8e8fcffffffddd883c41ce8fcffffff6a0158c9c36a0158c3c3906bc0155589e55389d301d889"
    "ca6bc06c31c905c09ea90085d274043910740c4183c00483f90b75ef6aff595b915dc3905589e568b4aba4ffd94508d9450c83ec"
    "14d905d4480000d84d10d9542410d9c0d8c2d95c240cd9c0d8c3d95c2408dce9d9c9d95c2404dee9d91c24e8fcffffff83c418c9"
    "c36690905589e55789cf5689d65383ec088945ec0fb64908e8d42c000085c00f88c5000000d9451093d80dd848000083fb0ad845"
    "08d95df074270fb64f0989f28b45ece8d42c000083fb07967519ff7510ff750cff75f0e8042d000083c40ceb066a055e6a045b6a"
    "0368fcfcfcff6a00ff7510ff349dac480000ff750cff75f0e8fcffffffddd883c41c83fe077520ff7510ff750cd94510d80ddc48"
    "0000d8450852d91c24e8042d000083c40ceb0985f679056a0158eb346a0368fcfcfcff6a00ff7510ff34b5ac480000ff750cd945"
    "10d80ddc480000d8450850d91c24e8fcffffffddd883c41cebc931c08d65f45b5e5f5dc35531c089e557565389cb83ec7c8955a0"
    "6bc81c8b9188fee5004a83fa010f86a90500004083f80875e7ba68fee50083658c008b0a83f808894d9074136bc01c31d28b8090"
    "fee5006a0359f7f189558c6a0631c059bae0430000837da0008d7dacf3abb8f0430000c745b4210000000f45c28945a48b45908d"
    "55a4c745b8804400008945a88d45c4525350e8fcffffff8b45a08b3500000000f7d8b8f8470000d945c419ff83c708d95d9cd945"
    "cc837da000d99d7cffffffd945d4d95d98d945dcd95d945aba4c4800000f44c2837da001935919c08945808345800b85f674558b"
    "063d4d435142754a8b46043d303030317540a1a076e50083f80275368b86140a000083f802752b8b461883e80283f80477200fb6"
    "96950000008d42f983f8020f96c083fa030f94c208d00fb6c08d7001eb0231f6837da000d905e8480000d86dd0740c85f674088d"
    "47ff894588eb03897d88db4588def9d95d846a0168b3aaa3ff6a00680000904168924400006800000243680000c042e8fcffffff"
    "ddd883c41cba00440000837da000b81e4400006a0168b3aaa3ff6a000f45c268000090415068000002436800007a43e8fcffffff"
    "ddd86bff0c6800001443ffb57cffffff01dfff759ce8fcffffff83c428d905d8480000d84d84d99d78ffffffd905e0480000d95d"
    "9c85f67414807b0801750ed9459cd86584d95d9ce982000000d98578ffffff89d9d8459cd955886800003042508b5580d91c2468"
    "0000c0428b458ce84c2d000083c40c85c074546a0168fcfcfcff6a00680000f041ff33ff75886800007a43e8fcffffffddd86a02"
    "68b3aaa3ff6a00680000a041ff7304d9e8d845885050d95c2404d9857cffffffd825ec480000d91c24e8fcffffffddd883c438d9"
    "459c83c30cd8458439fbd95d9c0f8552ffffffd94598d94594dff1ddd80f878e000000e8fcffffffe8fcffffff680000c0416800"
    "8067446800000c43e8fcffffff680000ccff6800806c44680080624468000055436800004e43e8fcffffff83c420e8fcffffff85"
    "c00f84b4020000680000004268008067446800006e436a07e8fcffffff6a0168fcfcfcff6a00680000d04168a044000068008067"
    "446800008d43e8fcffffffddd883c42ce9b6020000d94598d84594d80dd8480000d95d88d945e0d95d9cff7590e8fcffffffff75"
    "9093e8fcffffff53d9459cd825f04800005050d91c24ff7594680000dc42ff7598e8fcffffff8b458c83c420680000a041ff3485"
    "98470000ff75906800003042680000af43680000de42ff7588e8fcffffff6a006a00ff759cd9459cd825f4480000ff759450d91c"
    "24ff7598e8fcffffff83c434ba3a440000837da000b85e4400000f45c2d905f8480000d94598d8c1d9559050d9459cd825fc4800"
    "0083ec0cd95c2408d9c9d86d94d95c2404d91c24e8fcffffff83c410ba54585452837da00119c031c983e0dc0570bee60050b8e0"
    "490400ffd085c0746ed9459cd825004900006aff83ec10d80dd8480000d90500000000d90504490000d9c2d8c1d90508490000dc"
    "c9d9c9d95c240cd9cbdee1decad9c9d95c2408d9050c490000d94588d8c1d90510490000dcc9d9c9d8f3d95c2404d94588dee2de"
    "c9def1d91c2450e8fcffffff83c418837da000752831c083fe020f94c00f95c38d4480060fb6db8945a043b8a447000083fe02ba"
    "e04700000f45c2eb0fc745a010000000b8b04700006a045bd945946bf30c97d825144900008d043789fed86598894588d95d98eb"
    "02ddd8680000c04183c60cff76f4e8fcffffffd82d18490000d84598d9559859588b458839c675d9d905e448000083fb02d95d94"
    "760dd9051c490000dec9d95d94eb02ddd86800001842d9459c89f9d8252049000083c70cd9559850d91c248b55a0ff75908b458c"
    "e84c2d00006a0168c7bfb9ff6a00680000c041ff77f4d90524490000d84590ff759852d91c24e8fcffffff8b458883c42839c7d9"
    "0524490000d84594d84590dec1d95d907597e900fdffff6a0168fcfcfcff6a00680000d04168aa44000068008067446800006c43"
    "e8fcffffffddd883c41ceb1b8b9188fee50083fa020f94c20fb6d28d149568fee500e947faffffe8fcffffff6a01588d65f45b5e"
    "5f5dc39000000000666f7220006690900000000000000c4400c0a0440040d54400004e43004061440040d544000070446c006f00"
    "67006f005f00730000006c006f0067006f005f000000460052004d0049004e00490000004c004f0047004f00530000006c006f00"
    "67006f005f007300330031005f00300000005f003000000048004f004d0045000000410057004100590000006c006f0067006f00"
    "0000669033003100000066906c006f0067006f005f00330031005f00300000000701080c0e0d0f111004050b020306090a669090"
    "00060b0b1000050e001e004afd5af5644d794e464c004d79436172656572004d79506c617965720000616476616e6365006f6666"
    "65720066696e616c697a65007369676e2d696e0073636f7574007461726765747300726567756c617220736561736f6e00616464"
    "202f20656469740065646974006d6f6469667900696e6a7572656420726573657276650072656164790064656372656173650073"
    "656c65637400636f6e74696e756500696e637265617365006c65617665202f2064656c6574650064656c657465006f7074696f6e"
    "00706c6179657220636172640068656c70006690143500001a350000233500003c3730ff2b2722ff191714ff141210ff191714ff"
    "322d28ff1e1b18fff1d88c00860130025c033804f6040f274200410043004b00000041004400560041004e004300450000005300"
    "45004e00440020004f0046004600450052000000460049004e0049005300480000005300490047004e00200049004e0000005300"
    "43004f005500540000005400410052004700450054005300000053005400410052005400200053004500410053004f004e000000"
    "41004400440020002f002000450044004900540000004500440049005400000050004c0041004300450020004f004e0020004900"
    "520000005200450041004400590000004c004500530053000000530045004c0045004300540000004d004f005200450000004c00"
    "450041005600450020002f002000440045004c004500540045000000440045004c0045005400450000004f005000540049004f00"
    "4e005300000050004c004100590045005200200043004100520044000000480045004c00500000000a0000002c35000020360000"
    "090000002d3500002a36000009000000353500003a360000090000003b3500005036000009000000443500005e36000009000000"
    "4c3500006e36000009000000523500007a360000090000005a3500008a3600000700000069350000a43600000700000074350000"
    "ba3600000700000079350000ba3600000700000080350000c43600000700000090350000dc3600000700000096350000e8360000"
    "070000009f350000f236000007000000a6350000f236000008000000af3500000037000008000000b83500000a37000008000000"
    "c73500002837000008000000ce3500003637000000000000d53500004637000000000000e13500005e3700000026475c64669090"
    "0000a0410000204100008040000000400000f041000060410000c040000040400040d544622000ea612000ea0888840084098504"
    "00520015432000ca232000ca08098504880a850410510115000028008c01850410420011630000ea1012001104000000880b8404"
    "000050008c098100000420000000020000040800000002008c09050410520014632000e8980b8111632000e210520005032000ca"
    "632000aa6320006a7f56ffff6444caffffffffff787878ff593effff462ccbffd2cac3ff847b74ffff476cffc93352ff19ace0ff"
    "1d6d89ffff6628ffd05413ff5830feff4626c9ffffb323ffcc8916ffd2cac3ff847b74ff3667ffff1b4ce2ffee8c56ffbc6f44ff"
    "376affff2756e9ffffffffff787878ffe47226ffad5d11ff939480ff747565ffe07833ffad6020ff215ce9ff1a49b8ffe29d1eff"
    "b27c17ffd2cac3ff847b74ff5d802eff496524ff12b6ffff1a6b8effe67227ffb55e0bffd2cac3ff847b74ffd6bc28ff978715ff"
    "2ca9e0ff286c8aff613dffff4a29e9ff12b6ffff1a6b8effbbb116ff938b11ff215ce9ff1a49b8ffff59a4ffc6427aff2fc6ffff"
    "266d88ffe47626ffad5d12ff5830feff4626c9ffa4ebffff72a1b6ff72a1b6ff5a7f90ffef5b31ffc54b1eff5f41f6ff4b33c2ff"
    "678f1cff517116ffffffffff787878ffffffffff787878ffd2cac3ff847b74ff837600ff675d00ffd2cac3ff847b74ff4ddaffff"
    "787878ffd2cac3ff847b74ffff6e2fffd45612ff00d1ffff0f6f85ffffae21ffc68615ff0ec2ffff176d8aff342cffff1c13d0ff"
    "74bfe0ff496f80fff78d22ffc26f1bff7eda30ff64ac26ff5f40ffff472bcbffffffffff787878ffd29d56ffa57b43ff2e2effff"
    "2424c9ff4240d6ff322fa9ff12b6ffff1a6b8eff255bffff1d48d2ffffffffff787878ff00000000000000000000000000000000"
    "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "00000000000000000000000000000000000000000000000000000000462fffff3725eeffd7992cffaa7923ff0000000000000000"
    "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000074db33ff42801bff"
    "0000000000000000db9622ff805610ff0000000000000000db5d36ff80331cff0000000000000000dbbca1ff806d5dff00000000"
    "000000005594dbff2f5480ff0000000000000000db5f57ff803530ff000000000000000074db33ff42801bff0000000000000000"
    "2c8cdbff165080ff000000000000000035db7bff1c8046ff0000000000000000583ddbff312180ff0000000000000000db30cbff"
    "801976ff0000000000000000db3d2aff802015ff0000000000000000db8e65ff805138ff0000000000000000223ddbff102080ff"
    "0000000000000000dbd42fff807b18ff0000000000000000dba148ff805d27ff0000000000000000dba432ff805e1aff00000000"
    "000000001f57dbff0e3080ff0000000000000000db6f33ff803f1aff00000000000000002382dbff114a80ff0000000000000000"
    "2c2cdbff161680ff000000000000000000000000000000000000000000000000db5d58ff803431ff0000000000000000412cdbff"
    "231680ff0000000000000000dbc184ff80704bff0000000000000000db7856ff80442fff00000000000000003939dbff1e1e80ff"
    "000000000000000087db44ff4d8025ff0000000000000000db7d51ff80472cff000000000000000059db2cff318017ff00000000"
    "00000000db7a44ff804525ff0000000000000000db9475ff805542ff000000000000000023b7dbff116a80ff0000000000000000"
    "db40d0ff802279ff00000000000000003d84dbff214b80ff00000000000000002a04f4010504dd00ec06dd00ec06dd002a04f401"
    "2a04f4010907f401ec06dd004c07f4017b07e1017b07e1017b07e1017b07e1017b07e1019e07c401ec06dd00ba079e01d0076601"
    "d0076601d0076601d0076601d0076601d7072501ec06dd00ce07dd00ce07dd00bc03de00bc03de00bc03de00c6031a012303de00"
    "c2035601b7038601b7038601b7038601b70386012303de009f03b6017603dc017603dc017603dc017603dc017603dc014503f301"
    "2303de00e6fcf401dffcde00a8fcdb0173fcb70173fcb7011ffc1b011ffc1b012efc5801dffcde004cfc8c0173fcb70173fcb701"
    "1ffc1b011ffc1b0119fcde00dffcde00dffcde0010fcf1ff10fcf1ff10fcf1ff23fcceff9cfc74003ffcb0ff61fc9dff61fc9dff"
    "10fcf1ff10fcf1ff07fc1a009cfc740008fc47000dfc74000dfc740061fc9dff61fc9dff61fc9dff9cfc740088fc91ffe8fe7400"
    "6cfe91ff25ff71005cff62005cff62005cff62005cff62005cff62007eff47006cfe91ff98ff2c00abff0a00abff0a00abff0a00"
    "abff0a00abff0a00b2ffdfff6cfe91ffb5ff91ffabff1dffabff1dff6cfe91ff6cfe91ff6cfe91ffabff1dff62fe1dffa3ffd8fe"
    "a3ffd8fe92ff9efe92ff9efe92ff9efea3ffd8fe62fe1dff62fe1dff92ff9efe92ff9efe71ff6afe62fe1dff45ff40fe11ff20fe"
    "11ff20fe11ff20fe11ff20fe11ff20fed2fe13fe62fe1dffd1fb13fef2fb1dfff2fb1dffc8fb7100c8fb710074f8710097f98bff"
    "29f80cfe89f91dff7dfb0cfe98fb1dff98fb1dff97f98bff97f98bff97f98bffa8fb8bffc8fb7100c8fb71005903a1ff5903a1ff"
    "5903a1ff8203caffca026e009c03fbffab033100ab033100ca026e00ca026e00ca026e00ab033100b4036e00b4036e0040018fff"
    "40018fff40018fffaf028fffca026e0020038fff5903a1ff5903a1ffca026e00ca026e00ca026e0018006e0040018fff40018fff"
    "18006e0018006e0018006e00cbff0cfe40018fff0f010cfe0f010cfe20060cfe20060cfe20060cfe750671006b070cfebe077100"
    "be077100f6fbf401f6fbf401d6fbde00a0f8f4017ff8de007ff8de00a5030cfea5030cfefa037100f0040cfe430571003f2397ff"
    "3019a7ff8c283effa84000ff9e6600ff522812ff0c3cbcff843a0aff083ebcffa06600ff3c521eff843e00ff786700ff2e16c4ff"
    "787200ff882a52ff60300eff2c404aff843008ff425c12ff464240ff544c00ff322e2cff963a00ffa46600ff0c08a8ff562e10ff"
    "2e18c4ff945e24ff241c6cff0834beff0000000000000000000000000000000000000000000000002a14b0ff3513c03eefeeee3e"
    "cdcc0c3f6666e63e0ad7233c00008043000000430000804100000c44000060420000a042a10eea3a00c0a044c1091c3b00005042"
    "000090420000803e866118400000003f3d0ad73ecdcc0c4000000041000000400000c0400040d5440000a0400000e04000003041"
    "6f12833a00007a4570cb4d3f1485203f00004041000088418c25bf3c9a992a4077be1f3d0000a0410000c0419a99593f00007044"
    "00002a4300805e440000c0420000c044008053440040cc443493664434136e440000484300003e430040c9440000b94434936344"
    "000020410000b042000090410000dc4200004842000010420000b0410000d0410000b841000068420000f0410000614400002042"
    "00008c420000184200405a4400c06444000080400040bd4400005041000010410000704200008243000000420000804200005842"
    "53004b004900500000004c004f004100440049004e004700000066907b54acc3000044425ccf92c37b54acc366a645435ccf92c3"
    "0e0b0a90008054440000704400003143cccc77440000c8420000c843000066440000003f4421b93a7b142e3f0000084200007842"
    "000000420000904144004500460045004e005300450000004f004600460045004e00530045000000410046005400450052002000"
    "540048004500200053004e00410050000000570049005400480020005400480045002000420041004c004c000000410047004100"
    "49004e005300540020004100200042004c004f0043004b004500520000004200450046004f005200450020005400480045002000"
    "5400480052004f005700000043004f004e00540052004f004c005300000042005500540054004f004e00000053004b0049005000"
    "00004c004f004100440049004e00470000006690440045004600410055004c005400200043004f004e00540052004f004c000000"
    "41004c005400450052004e00410054004500200043004f004e00540052004f004c0020004100000041004c005400450052004e00"
    "410054004500200043004f004e00540052004f004c00200042000000430041004c004c00200046004f0052002000540048004500"
    "2000420041004c004c0000005300570049004d00000043004c005500420000005300500049004e00000052004900500000005000"
    "55004d0050002000460041004b00450000005400480052004f005700200041005700410059000000530050004500450044002000"
    "42005500520053005400000048004f004c004400200054004f00200043004800410052004700450000005400410043004b004c00"
    "4500000048004900540020004f005200200057005200410050000000530057004900540043004800200050004c00410059004500"
    "5200000044004500460045004e00440020005000410053005300000049004e005400450052004300450050005400000042004c00"
    "4f0043004b00200050004100530053000000530054005200410046004500000048004f004c00440000004a0055004b0045000000"
    "4c0045004600540020004f0052002000520049004700480054000000530054004900460046002000410052004d00000053004800"
    "4f0055004c00440045005200200043004800410052004700450000004400490056004500000048005500520044004c0045000000"
    "43004c00490043004b0000004c00410054004500520041004c00000054004f0047004500540048004500520000007c0043005200"
    "4f00530053007c0000007c0043004900520043004c0045007c0000007c005300510055004100520045007c0000007c0054005200"
    "490041004e0047004c0045007c0000007c004c0031007c0000007c00520031007c0000007c004c0032007c0000007c0052003200"
    "7c0000007c004c0033007c0000007c00520033007c000000bc440000dc440000044500002c450000000000000100000050450000"
    "00000000120000005a45000000000000130000006445000000000000140000006e45000000000000150000007645000000000000"
    "4a0000008a450000000000004d000000a0450000b845000016000000d6450000e445000004000000fc4500000000000001000000"
    "18460000000000005e00000030460000000000005500000044460000000000005f0000005a4600006846000095000000a0450000"
    "b845000016000000724600007c4600002122000064450000000000001b000000984600007c46000018190000ac46000000000000"
    "23000000cc460000000000001f000000d6460000e44600001a000000f0460000004700002d000000124700002247000034470000"
    "464700005c47000066470000704700007a470000844700008e470000f628dc3e0000003ff628dc3f00001a430000704200002043"
    "0000c04100001e43000012430000e0410000e4420000404000008843faeeee3e00009b430000204400006042000048c2abaaaa3e"
    "0000584200004842"
)
