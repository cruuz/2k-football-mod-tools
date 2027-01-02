"""One graphics package for the ESPN pop-ups, in the look of the scorebar (beta 81).

Every pop-up is one closed shape of the scorebar's own parts: near-black glass, almost square corners, an edge line that is
brightest above, the club's colour glowing over the outer fifth, the scorebar's heavy wide letters (font 7).  Nothing hangs
outside the shape, no empty field, no table lines.

* What stands beside the scorebar (penalty, coin toss, the drive strip) has its edges and one gap to it, or sits right on it.
* What has a score or fills the lower third takes the scorebar's place; the game's own table of pop-ups hides the bar then.
* ``whole_scene``: every pop-up is a new scene on the still skeleton of the coin toss, written over the old one, wrapper and
  length kept.  One animation track brings it in and out within a quarter of a second.
* ``program``: the functions that fill the pop-ups, each inside its own length, unused entries of the game's tables, and the
  text sources in the function that used to draw a question's rows (tools/espn_popups/texts.s).

All inside bytes the game already has: no new code space, no growth.
"""
from __future__ import annotations

import math
import struct
import zlib
from dataclasses import dataclass

from . import build_choices

EXPLAINS = build_choices.COIN_CARD_2026                    # the coin toss card with what an answer means in a text of its own
MASK = 0xFFFFFFFF
WHITE = 0xFFFFFFFF
# scene units; 4:3 pixels of a 1280 x 720 still are 639.5 + 1.3767 x and 384 - 1.375 y
EDGES = {True: (-207.8, 208.9), False: (-233.8, 234.9)}      # the scorebar's edges on a 16:9 and on a 4:3 disc
BAR_TOP, BAR_FOOT = -167.0, -214.0
GAP = 3.6                                                    # between the scorebar and whatever stands above it
WIDE = 287.0                                                 # half the width of the cards that take the scorebar's place
FULL_X, FULL_Y = 404.0, 236.0                                # beyond the edges of a 16:9 picture (398 x 224; 320 x 224 on 4:3)


class EspnCardError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise EspnCardError(message)


# ---- geometry -------------------------------------------------------------------------------------------------------------
def contour(x0, y0, x1, y1, radius, steps=1):
    """Corners of a rounded box, clockwise from the lower end of the upper left bend."""
    points = []
    for cx, cy, start in ((x0 + radius, y1 - radius, 180), (x1 - radius, y1 - radius, 90),
                          (x1 - radius, y0 + radius, 0), (x0 + radius, y0 + radius, -90)):
        for step in range(steps + 1):
            angle = math.radians(start - 90 * step / steps)
            points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return points


def rounded(x0, y0, x1, y1, radius, steps=1):
    """Pairs (left, right) from top to bottom: a rounded box as one strip."""
    levels = []
    for step in range(steps, -1, -1):
        angle = math.radians(90 * step / steps)
        levels.append((radius - radius * math.cos(angle), y1 - radius + radius * math.sin(angle)))
    levels += [(inset, y0 + y1 - y) for inset, y in reversed(levels)]
    return [point for inset, y in levels for point in ((x0 + inset, y), (x1 - inset, y))]


class Mesh:
    """Corners, and one index strip per layer."""

    def __init__(self):
        self.corners, self.strips = [], {}
        self.boxes = []                  # (layer, x0, y0, x1, y1) of every plate, for the overlap test

    def corner(self, x, y, z, colour=(255, 255, 255), alpha=1.0, uv=(0.0, 0.0)):
        self.corners.append((x, y, z, tuple(round(c) for c in colour), alpha, uv))
        return len(self.corners) - 1

    def strip(self, layer, indices):
        """Joined to the layer's strip so that every triangle faces the viewer; the game leaves out the others."""
        old, indices = self.strips.setdefault(layer, []), list(indices)
        joint = [old[-1], indices[0]] if old else []
        area = 0.0
        for index, (a, b, c) in enumerate(zip(indices, indices[1:], indices[2:]), len(old) + len(joint)):
            (ax, ay), (bx, by), (cx, cy) = (self.corners[i][:2] for i in (a, b, c))
            area += ((bx - ax) * (cy - ay) - (cx - ax) * (by - ay)) * (-1) ** index
        old += joint + (indices[:1] if area < 0 else []) + indices

    def quad(self, layer, x0, y0, x1, y1, z, colour=(255, 255, 255), alpha=1.0, uv=None, below=None):
        """``below``: the colour of the lower edge."""
        u0, v0, u1, v1 = uv or (0, 0, 0, 0)
        low = below or colour
        self.strip(layer, [self.corner(x0, y0, z, low, alpha, (u0, v1)), self.corner(x1, y0, z, low, alpha, (u1, v1)),
                           self.corner(x0, y1, z, colour, alpha, (u0, v0)), self.corner(x1, y1, z, colour, alpha, (u1, v0))])

    def shade(self, layer, x0, y0, x1, y1, z, *looks):
        """A quad with its own colour and strength in every corner: upper left, upper right, lower left, lower right."""
        ul, ur, ll, lr = (self.corner(x, y, z, look[:3], look[3]) for (x, y), look in zip(((x0, y1), (x1, y1), (x0, y0), (x1, y0)), looks))
        self.strip(layer, [ll, lr, ul, ur])

    # ---- the scorebar's parts
    def box(self, layer, x0, y0, x1, y1, z, colour, radius=1.6, steps=1, alpha=1.0, below=None):
        middle, low = (y0 + y1) / 2, below or colour
        self.strip(layer, [self.corner(x, y, z, colour if y > middle else low, alpha) for x, y in rounded(x0, y0, x1, y1, radius, steps)])

    def plate(self, x0, y0, x1, y1, radius=2.0, layer="base"):
        """Black glass, a little lighter above, with a thin dark rim."""
        self.boxes.append((layer, x0 - .7, y0 - .7, x1 + .7, y1 + .7))
        self.box(layer, x0 - .7, y0 - .7, x1 + .7, y1 + .7, -1.2, (70, 70, 70), radius + .5)
        self.box(layer, x0, y0, x1, y1, -1.0, (20, 20, 20), radius, below=(6, 6, 6))

    def edge(self, x0, y0, x1, y1, layer="light", width=.8, colour=(225, 228, 232), alpha=.8, radius=2.0, top=1.0, side=.62, low=.5):
        """One line around the shape, brightest above."""
        outer, inner = contour(x0, y0, x1, y1, radius), contour(x0 + width, y0 + width, x1 - width, y1 - width, max(.1, radius - width))
        ring = []
        for index, pair in enumerate(zip(outer, inner)):
            shine = (side, top, top, side, side * .8, low, low, side * .8)[index]
            ring += [self.corner(x, y, .5, colour, alpha * shine) for x, y in pair]
        self.strip(layer, ring + ring[:2])

    def glow(self, layer, x0, y0, x1, y1, side="left", reach=.2, alpha=1.0):
        """The club's colour from one end: strong along the top, gone after about a third."""
        way = (x1 - x0) * (1 if side == "left" else -1)
        start, middle = x0 if side == "left" else x1, y1 - .45 * (y1 - y0)
        rows = [[self.corner(start + way * part, y, -.5, (255,) * 3, alpha * shine) for part, shine in zip((0, reach * .35, reach, reach * 1.7), shines)]
                for y, shines in ((y1, (1, .75, .25, 0)), (middle, (.75, .35, .12, 0)), (y0, (.75, .30, 0, 0)))]
        for upper, lower in zip(rows, rows[1:]):
            self.strip(layer, [corner for pair in zip(upper, lower) for corner in pair])

    def mark(self, layer, cx, cy, height):
        self.quad(layer, cx - height / 2, cy - height / 2, cx + height / 2, cy + height / 2, 3.0, uv=(0, 0, 1, 1))      # square pictures


def command(indices):
    """One triangle strip as the console's push words."""
    indices = list(indices)
    indices += [indices[-1]] * (len(indices) % 2)
    count = len(indices) // 2
    return (struct.pack("<3I", 0x000417FC, 6, 0x40000000 | count << 18 | 0x1800) + struct.pack(f"<{2 * count}H", *indices)
            + struct.pack("<2I", 0x000417FC, 0))


# ---- texts ------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Text:
    """A text by its place: x is the left edge, the right edge or the middle (align), top the capitals' top, height theirs."""
    source: int | str                    # a text source of the game, or fixed words
    x: float
    top: float
    height: float
    align: str = "left"
    colour: tuple = (253, 253, 253)
    room: float = 0.0                    # a longer text gets narrower until it fits; 0 for fixed words
    lines: bool = False                  # a long one goes on in the next line instead
    wide: float = .78                    # the scorebar's letters are this narrow
    capitals: bool = True


FONT, CAPITAL = 7, 20.0                  # the heavy wide letters; height of a capital at full size
ALIGN = {"left": 1, "right": 2, "middle": 3}
INK, QUIET, LIGHT, YELLOW = (16, 16, 16), (212, 216, 222), (247, 247, 247), (255, 237, 0)
NARROWER, FIXED, LINES = 0x40, 0x10, 0x20


def text_record(template, text, anchor):
    """144 bytes; ``anchor`` is the scene position of the text's joint; the foot of the capitals stands on its place."""
    raw, size = bytearray(template), text.height / CAPITAL
    struct.pack_into("<f", raw, 0, size * text.wide)
    struct.pack_into("<f", raw, 20, size)
    struct.pack_into("<3f", raw, 64, text.x - anchor[0], text.top - text.height - anchor[1], 5.0)
    struct.pack_into("<2f", raw, 88, text.room / (size * text.wide), 1.0)             # its room in letters' units; opaque
    struct.pack_into("<3f", raw, 96, *map(float, text.colour))
    fixed = isinstance(text.source, str)
    flags = (FIXED if fixed else 0) | bool(text.capitals) | ((LINES if text.lines else NARROWER) if text.room else 0)
    struct.pack_into("<3I", raw, 112, FONT, flags, ALIGN[text.align])
    struct.pack_into("<2I", raw, 128, zlib.crc32(text.source.encode("utf-16le")) if fixed else text.source, 0)
    return raw


# ---- motion -----------------------------------------------------------------------------------------------------------------
QUICK, LEAVES = .25, 60.0                                    # seconds in and out; the game jumps to 60 when a pop-up is over
TICKS = 300


def motion(kind, amount, leaves=True):
    """(channel flags, 68 bytes of keys) of one track: ``slide`` comes up from ``amount`` units below, ``open`` grows upward.
    leaves False: once there it stays, for a scene that is no pop-up. The game stops a pop-up's clock at LEAVES until its time
    is over (0x8A8CD); a scene drawn by the halftime show itself has a clock nobody stops."""
    still, gone, flag = (0.0, -float(amount), 1 << 1) if kind == "slide" else (1.0, .02, 1 << 4)
    span, reach = round(QUICK * TICKS), still - gone
    times = (0, span, round(LEAVES * TICKS), round(LEAVES * TICKS) + span)
    pieces = ((reach / span ** 3, -3 * reach / span ** 2, 3 * reach / span, gone), (0.0, 0.0, 0.0, still),
              (-reach / span ** 3 if leaves else 0.0, 0.0, 0.0, still))         # quick at first, then settling; the same way out, gathering speed
    return 0x01000000 | flag, struct.pack("<3I", 3, 0x39, 5) + b"".join(struct.pack("<4f", *piece) for piece in pieces) + struct.pack("<4H", *times)


# ---- a scene ----------------------------------------------------------------------------------------------------------------
JOINT_NAMES = ("model", "root", "spreadsheet_lower_left", "spreadsheet_upper_left", "spreadsheet_upper_right", "end")
POSES = 2864                                                 # the joints' matrices, made anew for every picture
# Between these the coin toss holds its texts, layers, corners, names and the exporter's own notes (at 368 and 6864), which no
# pointer of the scene or of its loader reaches
FREE = ((80, 512), (596, 796), (896, 1920), (2176, 2856), (4000, 7936))


def _relative(data, at):
    value = struct.unpack_from("<i", data, at)[0]
    return at + value - 1 if value else 0


def _point(data, at, target):
    struct.pack_into("<i", data, at, target - at + 1)


SIZED_AT = 0xEA8                                             # tools/message_cards: a mark's corners stand this far before its layer's record


def _sized(layers, mesh, name, materials, places_at):
    """The program makes the club's mark as large as its picture allows, and it finds the mark's four corners by their distance
    from the record of the layer ``name`` (MARK_AT).  So the record and the corners stand where that is right.
    Returns the record of every layer and the mesh with its corners in that order; nothing else changes."""
    mine = next(index for index, (material, _strip) in enumerate(layers) if material == name)
    corners = sorted(set(mesh.strips[layers[mine][1]]))
    require(len(corners) == 4 and corners[3] - corners[0] == 3, f"{name}: a mark has four corners")
    others = [index for index in range(len(mesh.corners)) if index not in corners]
    for slot in sorted(range(len(layers)), key=lambda slot: slot != mine):       # where it is, if it can stay
        first, rest = divmod(materials + 128 * slot - SIZED_AT - places_at, 6)
        if rest or not 0 <= first <= len(others):
            continue
        order = others[:first] + corners + others[first:]
        moved = Mesh()
        moved.corners, moved.boxes = [mesh.corners[index] for index in order], mesh.boxes
        moved.strips = {layer: [order.index(index) for index in strip] for layer, strip in mesh.strips.items()}
        records = list(range(len(layers)))
        records[mine], records[slot] = slot, mine
        return records, moved
    require(False, f"{name}: no place where the program finds its corners")


def whole_scene(toss, span, name, layers, mesh, texts, open_scene, moves=("slide", 110.0), foot=0.0, reach=345.0, window=(), sized=None):
    """A new scene in the place of ``span`` (its wrapper and length stay): the skeleton of the original coin toss ``toss`` with
    new corners, layers and texts.  layers: (material name, the mesh's strip), drawn in this order; the corners carry the colours.
    window: a name and two corners, for a scene that tells the game where on the screen to show something.
    sized: the layer whose corners the program sets to the mark's size."""
    base = toss[32:]
    scene = open_scene(toss).scene
    room = len(span) - 32
    # behind the skeleton's names lies only a table nothing points to, so a scene may be a little shorter than the skeleton
    require(room >= 7344 and len(base) == 7936 and _relative(base, 16) == 7808, f"{name}: no room")
    data = (bytearray(base) + bytearray(max(0, room - len(base))))[:room]
    shape = scene["shapes"][0]
    record, cursor = shape["record_offset"], min(len(base), room)

    # what only the coin toss needed is free: texts, tracks, materials, submeshes, strips, corners and all names
    tables, rows = scene["tables"], scene["submeshes"]
    pieces = [(596, 200), (2176, 680), (tables["materials"]["offset"], 128 * len(scene["materials"])), (rows[0]["record_offset"], 128 * len(rows)),
              (min(row["command_offset"] for row in rows), 4 * sum(row["word_count"] for row in rows)),
              (shape["vertex_streams"][0]["offset"], 6 * shape["vertex_count"]), (shape["vertex_streams"][1]["offset"], 10 * shape["vertex_count"]),
              (_relative(data, 40), 144 * struct.unpack_from("<I", data, 36)[0])]
    require(all(any(low <= at and at + size <= high for low, high in FREE) for at, size in pieces), "unexpected layout")
    tracks = tables["aux_14"]
    require((tracks["count"], tracks["offset"], _relative(base, tracks["offset"] + 16)) == (10, 596, 2176), "unexpected animation tracks")
    holes = [[low, min(high, room)] for low, high in FREE]
    for low, high in holes:
        data[low:high] = bytes(high - low)

    def place(raw, align=16):
        nonlocal cursor
        for hole in sorted(holes, key=lambda hole: hole[1] - hole[0]):            # the smallest one that fits
            at = hole[0] + -hole[0] % align
            if at + len(raw) <= hole[1]:
                data[at:at + len(raw)] = raw
                hole[0] = at + len(raw)
                return at
        cursor += -cursor % align
        require(cursor + len(raw) <= room, f"{name}: does not fit ({cursor + len(raw)} of {room} bytes, a piece of {len(raw)}, left {[high - low for low, high in holes]})")
        data[cursor:cursor + len(raw)] = raw
        cursor += len(raw)
        return cursor - len(raw)

    rows = place(bytes(144 * len(texts)))                    # the largest pieces first
    first = scene["submeshes"][0]["record_offset"]
    table = place(bytes(base[first:first + 128]) * len(layers))
    materials, looks_at, places_at = (place(bytes(size), align) for size, align in
                                      ((128 * len(layers), 16), (10 * len(mesh.corners), 32), (6 * len(mesh.corners), 32)))
    records = list(range(len(layers)))                       # the material of every layer
    if sized:
        records, mesh = _sized(layers, mesh, sized, materials, places_at)
    title = place(name.encode("utf-16le") + b"\0\0", 4)
    for pointer in (16, 512, 800, 804, record + 64):
        require(bytes(base[_relative(base, pointer):]).decode("utf-16le", "replace").split("\0")[0].endswith("coin_toss"), "unexpected scene name")
        _point(data, pointer, title)
    # The skeleton: every joint stands at the foot of the shape, under a name the game does not look for (its own corner
    # joints belong to stat tables, which this scene draws itself).  The second joint carries the motion.
    joints, still = shape["transform_offset"], place("j\0".encode("utf-16le"), 4)
    require(shape["transform_count"] == 6 and joints == 3328 and _relative(base, 820) == POSES, "unexpected skeleton")
    for index in range(6):
        at = joints + 112 * index
        joint = bytes(base[_relative(base, at + 96):]).decode("utf-16le", "replace").split("\0")[0]
        require(joint == JOINT_NAMES[index] and struct.unpack_from("<i", base, at + 100)[0] == index - 1, f"unexpected joint {joint}")
        _point(data, at + 96, still)
        struct.pack_into("<4f", data, at + 64, 0.0, foot if index else 0.0, 0.0, 1.0)
        struct.pack_into("<4f", data, at + 80, 0.0, foot if index == 1 else 0.0, 0.0, 1.0)
    flags, keys = motion(*moves)
    track = place(bytes(20), 4)
    struct.pack_into("<3I", data, track, 0, 0, flags)
    _point(data, track + 12, POSES + 64)
    _point(data, track + 16, place(keys, 4))
    require((struct.unpack_from("<I", base, 524)[0], _relative(base, 528)) == (10, 596), "unexpected layout")
    struct.pack_into("<I", data, 524, 1)
    _point(data, 528, track)

    if window:                                               # two named points, the upper left one with a 1 in its record
        word, *corners = window
        points = b"".join(struct.pack("<20f4I", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, x, y, -3.0, 0.0, 0, 1 - index, word, 0)
                          for index, (x, y) in enumerate(corners))
        require(struct.unpack_from("<I", base, 60)[0] == 0 and len(corners) == 2, "unexpected layout")
        struct.pack_into("<I", data, 60, len(corners))
        _point(data, 64, place(points))

    # materials: every layer its own copy of the plain one
    plain = next(row["record_offset"] for row in scene["materials"] if row["name"] == "black")
    names = {}
    for material, _strip in layers:
        if material not in names:
            names[material] = place(material.encode("utf-16le") + b"\0\0", 4)
    data[materials:materials + 128 * len(layers)] = bytes(base[plain:plain + 128]) * len(layers)
    for index, (material, _strip) in enumerate(layers):
        _point(data, materials + 128 * records[index], names[material])
        struct.pack_into("<I", data, materials + 128 * index + 24, WHITE)
    require((struct.unpack_from("<I", base, 540)[0], _relative(base, 544)) == (8, scene["tables"]["materials"]["offset"]), "unexpected layout")
    struct.pack_into("<I", data, 540, len(layers))
    _point(data, 536, materials)
    _point(data, 544, materials)

    # corners
    count = len(mesh.corners)
    struct.pack_into("<4f", data, record, 0.0, 0.0, 0.0, 1.0)
    struct.pack_into("<4f", data, record + 16, reach, reach, reach, 0.0)                 # the game takes the first for all three
    struct.pack_into("<4f", data, record + 32, 0.0, 0.0, 0.0, 1.0)
    struct.pack_into("<4f", data, record + 48, .5, .5, .5, .5)
    struct.pack_into("<f", data, record + 72, max(math.hypot(x, y) for x, y, *_rest in mesh.corners))
    struct.pack_into("<I", data, record + 76, count)
    places, looks = bytearray(), bytearray()
    for x, y, z, colour, alpha, uv in mesh.corners:
        point = [round(v / reach * 32767) for v in (x, y, z)]
        require(all(abs(v) <= 32767 for v in point), f"{name}: a corner lies outside: {x:.1f} {y:.1f} {z:.1f}")
        places += struct.pack("<3h", *point)
        looks += struct.pack("<4B2hH", *reversed(colour), round(255 * alpha),
                             *(max(-32767, min(32767, round((v - .5) / .5 * 32767))) for v in uv), 9)
    for pointer, at, raw in ((record + 216, looks_at, looks), (record + 212, places_at, places)):
        data[at:at + len(raw)] = raw
        _point(data, pointer, at)
    for index, (_material, strip) in enumerate(layers):
        words, row = command(mesh.strips[strip]), table + 128 * index
        struct.pack_into("<H", data, row, records[index])
        _point(data, row + 0x78, place(words, 4))
        struct.pack_into("<HH", data, row + 0x7C, len(words) // 4, 0)
    struct.pack_into("<I", data, record + 84, len(layers))
    for pointer in (96, 112):
        require(_relative(data, record + pointer) == first, "unexpected layout")
        _point(data, record + pointer, table)

    # texts
    old = _relative(base, 40)
    template, joint = bytes(base[old:old + 144]), old + 80 + struct.unpack_from("<i", base, old + 80)[0] - 1
    require(joint == POSES + 3 * 64, "unexpected joint of the texts")
    for index, text in enumerate(texts):
        at = rows + 144 * index
        data[at:at + 144] = text_record(template, text, (0.0, foot))
        _point(data, at + 80, joint)
        if isinstance(text.source, str):
            _point(data, at + 132, place(text.source.encode("utf-16le") + b"\0\0", 4))
    struct.pack_into("<I", data, 36, len(texts))
    _point(data, 40, rows)
    result = bytes(span[:32]) + bytes(data)
    open_scene(result)
    return result


# ---- what the texts ask for ---------------------------------------------------------------------------------------------------
NICKNAME, CITY, SCORE = (0x459264F6, 0xAEA5DFF5), (0xF9A2B602, 0x12950D01), (0xD49DCC5F, 0xA3031EAF)
CLOCK = 0x8DB027CD                                           # only the quarter's card uses it; the program answers "End of 3rd Qtr"
LABEL, TICKER = 0x1BFA6733, 0x4E33E8D8                       # HALFTIME or FINAL; "Receiving Today" and its fellows
STADIUM, TOWN = 0xF850C307, 0xC5713F2B
FULL_NAME, STAT_LINE = 0xE3ABC31F, 0x1723DA8B
POSITION = 0xD920E0DF                                        # the program answers "WR  #17"
SECOND_NAME, SECOND_POSITION = 0x089C781C, 0xA541C504
CELL_BYTES = 0x88
CELLS = ((0x1BFC9F47, 0xA340F822, 0xB1F557CC, 0x094930A9, 0x949E0810, 0x2C226F75),
         (0x02E7AE06, 0xBA5BC963, 0xA8EE668D, 0x105201E8, 0x8D853951, 0x35395E34),
         (0x29CAFDC5, 0x91769AA0, 0x83C3354E, 0x3B7F522B, 0xA6A86A92, 0x1E140DF7),
         (0x30D1CC84, 0x886DABE1, 0x9AD8040F, 0x2264636A, 0xBFB35BD3, 0x070F3CB6),
         (0x7F905A43, 0xC72C3D26, 0xD59992C8, 0x6D25F5AD, 0xF0F2CD14, 0x484EAA71))


SEVENTH = 0x668B6B02, 0xDE370C67                           # the playoff race's seventh row, see RACE_SEVEN


def cell(row, column):
    """The text source of a stat table's cell; columns 4 and 5 of a table of three show cells 1 and 2 again where they lead."""
    return CELLS[row][column]


# The sources of tools/espn_popups/texts.s: name -> what the function is told.  They have a table of their own.
TITLE_AT, LINE_AT, SECOND_AT = 0x4C, 0xCC, 0x23C             # the pop-up's words
OWN = {
    "heading": 0, "sentence": 1, "numbers 1": 2 | 1 << 8, "numbers 2": 2 | 2 << 8, "club": 9,
    **{f"{what} {column}": op | column << 16 for op, what in ((3, "value"), (4, "unit"), (5, "time")) for column in range(3)},
    "title": 6 | TITLE_AT << 16, "line": 6 | LINE_AT << 16, "second": 6 | SECOND_AT << 16,
    "asks title": 7 | TITLE_AT << 16, "asks line": 7 | LINE_AT << 16,
    **{f"answer {row}{' chosen' * chosen}": 8 | row << 8 | chosen << 16 for row in (0, 1) for chosen in (0, 1)},
}
# What an answer of the coin toss means.  A question has no numbers, so it asks the strip's sources for them.
EXPLAINED = {(row, chosen): f"{('unit', 'value')[chosen]} {row}" for row in (0, 1) for chosen in (0, 1)}
RETAIL_SOURCES = ((FULL_NAME, 0x1C0950, 0), (POSITION, 0x1C0A50, 0), (LABEL, 0x1C0A90, 0), (SECOND_NAME, 0x1C0950, 1))
OWN_ROWS = (1, 3, 5, 6, 14)                                  # the kinds of pop-up that ask this table


def own(name):
    return 1 + tuple(OWN).index(name)


# ---- the shapes ---------------------------------------------------------------------------------------------------------------
BASE, FIRST, SECOND = ("abase", "base"), ("bteam1primary", "glow1"), ("cteam2primary", "glow2")
LINE, MARK1, MARK2 = ("dlight", "light"), ("yteam1logo", "mark1"), ("zteam2logo", "mark2")
BEHIND_LINE = 1.2                                            # the edge line lies this far inside the glass


def panel(mesh, x0, y0, x1, y1, glows=(("glow1", "left"),), reach=.2):
    mesh.plate(x0, y0, x1, y1)
    for layer, side in glows:
        mesh.glow(layer, x0, y0, x1, y1, side, reach)
    mesh.edge(x0 + BEHIND_LINE, y0 + BEHIND_LINE, x1 - BEHIND_LINE, y1 - BEHIND_LINE)


# The ESPN mark, from the outline of the game's own opening title (big_team_matchup, ESPNpolygon); strips of points, height 100
ESPN = (
    ((106.6, 50), (102.9, 22.1), (177.2, 22.1), (177.2, 22.1), (106.6, 50), (106.6, 50), (180.1, 50), (177.2, 22.1), (186.8, 50),
     (191.5, 48.1), (191.5, 48.1), (191.5, 48.1), (191.5, 48.1), (191.5, 48.1), (195, 45.2), (177.2, 22.1), (197.8, 41.4), (200, 35.8),
     (200, 35.8), (200, 35.8), (200, 35.8), (200, 35.8), (200.7, 29.3), (177.2, 22.1), (199.8, 22.1), (199.8, 22.1), (95.6, 22.2),
     (95.6, 22.2), (95.6, 22.2), (96.6, 28.2), (80.3, 22.2), (96.2, 34.2), (95.1, 39), (95.1, 39), (95.1, 39), (95.1, 39), (80.3, 22.2),
     (92.7, 43.8), (88.6, 47.6), (88.6, 47.6), (88.6, 47.6), (88.6, 47.6), (88.6, 47.6), (83.7, 49.9), (80.3, 22.2), (-79.4, 50),
     (-80.1, 22.2), (-85.6, 47.5), (-90.9, 43.9), (-90.9, 43.9), (-99.3, 28.3), (-99.3, 28.3), (-97.8, 34.4), (-80.1, 22.2),
     (-94.8, 39.6), (-90.9, 43.9), (-90.9, 43.9), (-99.3, 28.3), (-99.3, 28.3), (-99.9, 22.2), (-80.1, 22.2), (-80.1, 22.2),
     (-100.8, -1.5), (-100.8, -1.5), (-100.8, -1.5), (-98.9, -5), (-86.8, 11.6), (-96.1, -8), (-92.7, -9.9), (-92.7, -9.9),
     (-100.8, -1.5), (-100.8, -1.5), (-101.7, 2.6), (-86.8, 11.6), (-101.6, 7.1), (-101.1, 11.6), (-101.1, 11.6), (-92.7, -9.9),
     (-92.7, -9.9), (-92.7, -9.9), (-86.8, 11.6), (-88.8, -11.1), (-28, 11.6), (-40.4, -11.1), (-21.9, 11.3), (-16.4, 9.8), (-16.4, 9.8),
     (-16.4, 9.8), (-16.4, 9.8), (-16.4, 9.8), (-13, 7.1), (-40.4, -11.1), (-10.4, 4.4), (-8.5, 1), (-8.5, 1), (-8.5, 1), (-8.5, 1),
     (-8.5, 1), (-7.8, -3.3), (-40.4, -11.1), (-7.5, -11.1), (-8.5, -22.7), (-8.5, -22.7), (-40.4, -11.1), (-40.4, -11.1), (-40.4, -11.1),
     (-8.5, -22.7), (-41.4, -22.7), (-9.3, -29.6), (-9.3, -29.6), (-11, -35.4), (-11, -35.4), (-11, -35.4), (-9.3, -29.6), (-41.4, -22.7),
     (-41.4, -22.7), (-11, -35.4), (-11, -35.4), (-14.3, -40.6), (-41.4, -22.7), (-18.7, -44.8), (-23.9, -48), (-23.9, -48), (-23.9, -48),
     (-23.9, -48), (-23.9, -48), (-30.2, -49.3), (-41.4, -22.7), (-107.1, -49.3), (-103.8, -22.7), (-103.8, -22.7), (-108, 11.3),
     (-108, 11.3), (-193.2, 11.3), (-164.1, -11.7), (-200.7, -50), (-165.5, -22.7), (-115.5, -50), (-112.8, -22.7), (-112.8, -22.7),
     (-164.1, -11.7), (-164.1, -11.7), (-164.1, -11.7), (-111.2, -11.7), (-108, 11.3), (-108, 11.3), (85.7, -9.5), (85.7, -9.5),
     (85.7, -9.5), (89.8, -5.4), (71.4, 11), (92.4, -0.5), (93.9, 4.9), (93.9, 4.9), (71.4, 11), (71.4, 11), (71.4, 11), (93.9, 4.9),
     (94.8, 11), (94.8, 11), (32, -11.3), (32, -11.3), (32, -11.3), (68.7, -11.3), (71.4, 11), (80, -11.3), (85.7, -9.5), (85.7, -9.5),
     (71.4, 11), (71.4, 11), (71.4, 11), (2.4, 11), (32, -11.3), (32, -11.3), (2.4, 11), (2.4, 11), (2.4, 11), (-5.3, -50), (32, -11.3),
     (27.1, -50), (27.1, -50), (156.8, -50), (156.8, -50), (156.8, -50), (165.3, 11.3), (189.9, -50), (198.2, 11.3), (198.2, 11.3),
     (-103.4, 50), (-103.4, 50), (-106.6, 22.2), (-188.8, 50), (-192.1, 22.2), (-192.1, 22.2), (93.3, -50), (93.3, -50), (101.8, 11.3),
     (126.4, -50), (134.7, 11.3)),
)


# ---- penalties, their question, the coin toss: a card of the scorebar's width above it -------------------------------------------
CARD_FOOT, CARD_TOP = BAR_TOP + GAP, BAR_TOP + GAP + 46.0
QUESTION_TOP = CARD_TOP + 25.0                               # the question's heading stands on top of the card
STATES = {"penalty": 1, "toss": 2, "asks": 12}


def state(names, answer=9):
    """The name of a layer that is only there in some states of the card (and for one answer)."""
    return f"best{chr(0x40 + sum(STATES[name] for name in names))}{answer}"


MARK_SIZE = 43.0                                             # of the 46 of the bar


def card_scene(toss, span, open_scene, wide=True):
    left, right = EDGES[wide]
    mesh, tag = Mesh(), (left + 67.0, left + 137.0)
    x = tag[1] + 7.0
    panel(mesh, left, CARD_FOOT, right, CARD_TOP)
    mesh.mark("mark1", left + 33, (CARD_FOOT + CARD_TOP) / 2, MARK_SIZE)
    middle, texts = CARD_TOP - 14.2, []
    mesh.box("tag", tag[0], middle - 7.6, tag[1], middle + 7.6, .6, YELLOW)
    # a question's heading: the same glass goes on upward from behind the card
    mesh.boxes.append(("asks", left - .7, CARD_TOP, right + .7, QUESTION_TOP + .7))
    mesh.box("asks", left - .7, CARD_TOP - 6, right + .7, QUESTION_TOP + .7, -1.4, (70, 70, 70), 2.5)
    mesh.box("asks", left, CARD_TOP - 6, right, QUESTION_TOP, -1.3, (20, 20, 20), 2.0, below=(6, 6, 6))
    heading = (CARD_TOP + QUESTION_TOP) / 2
    mesh.box("asks", tag[0], heading - 7.6, tag[1], heading + 7.6, .6, YELLOW)
    mesh.quad("asks", left + 3, QUESTION_TOP - 2, right - 3, QUESTION_TOP - 1.2, .5, (225, 228, 232), .8)
    for y, kind in ((middle, ""), (heading, "asks ")):
        texts += [Text(own(kind + "title"), sum(tag) / 2, y + 4.6, 9.2, "middle", INK, room=tag[1] - tag[0] - 6),
                  Text(own(kind + "line"), x, y + 6.8, 13.6, room=right - 9 - x)]
    texts.append(Text(own("second"), tag[0], CARD_FOOT + 15.4, 8.6, colour=QUIET, room=right - 9 - tag[0]))
    for row in (0, 1):
        y = CARD_TOP - 13.0 - 20.0 * row
        mesh.box(f"answer{row}", tag[0], y - 8.6, right - 6, y + 8.6, .6, LIGHT)
        texts += [Text(own(f"answer {row}{more}"), tag[0] + 8, y + 4.8, 9.6, colour=colour, room=right - 22 - tag[0])
                  for more, colour in (("", (253,) * 3), (" chosen", INK))]
        if not EXPLAINS:                                     # the released layout: what an answer means stands in the answer's own text
            continue
        # the coin toss: what the answer means, smaller, on the same line
        texts += [Text(own(EXPLAINED[row, chosen]), tag[0] + 78, y - 4.8 + 7.2, 7.2, colour=colour, room=right - 14 - tag[0] - 78)
                  for chosen, colour in enumerate((QUIET, INK))]
    layers = (("A" + state(("asks",)), "asks"), BASE, FIRST, LINE, ("e" + state(("penalty", "toss")), "tag"),
              ("g" + state(("asks",), 0), "answer0"), ("h" + state(("asks",), 1), "answer1"), ("ybestP9", "mark1"))     # its own mark: texts.s
    return whole_scene(toss, span, "coin_toss", layers, mesh, texts, open_scene, ("open", 0), CARD_FOOT,
                       sized="ybestP9" if EXPLAINS else None)


# ---- the strip right on the scorebar: a drive, third downs, a sentence ------------------------------------------------------------
STRIP_FOOT, STRIP_TOP, STRIP_INSET = BAR_TOP + .9, BAR_TOP + 20.4, 4.5
STRIP_HEAD = 152.0


def team_panel(toss, span, open_scene, wide=True):
    x0, y0, x1, y1 = EDGES[wide][0] + STRIP_INSET, STRIP_FOOT, EDGES[wide][1] - STRIP_INSET, STRIP_TOP
    mesh, split, middle = Mesh(), x0 + STRIP_HEAD, (y0 + y1) / 2
    mesh.plate(x0, y0, x1, y1, 1.2)
    mesh.quad("glow1", x0, y0, split, y1, -.5, (255,) * 3, below=(158,) * 3)
    mesh.edge(x0 + .6, y0 + .3, x1 - .6, y1 - .6, width=.6, alpha=.6)
    texts = [Text(own("heading"), (x0 + split) / 2, middle + 4.6, 9.2, "middle", room=STRIP_HEAD - 12)]
    third = (x1 - split) / 3
    for column in range(3):
        left = split + third * column
        if column:
            mesh.quad("glow1", left - .6, y0 + 5.5, left + .6, y1 - 5.5, .4)
        texts += [Text(own(f"value {column}"), left + .36 * third, middle + 4.9, 9.8, "right", room=.32 * third),
                  Text(own(f"unit {column}"), left + .36 * third + 3, middle + 2.5, 7.4, colour=QUIET, room=.60 * third - 3),
                  Text(own(f"time {column}"), left + .5 * third, middle + 4.9, 9.8, "middle", room=.9 * third)]
    # a sentence, or more than three numbers together
    texts += [Text(own(words), (split + x1) / 2, middle + 4.2, 8.4, "middle", room=x1 - split - 12) for words in ("sentence", "numbers 1")]
    return whole_scene(toss, span, "1-t_few-stats", (BASE, FIRST, LINE), mesh, texts, open_scene, ("open", 0), y0)


def reporter_scene(toss, span, open_scene, wide=True):
    """Who speaks from the sideline, in the strip right on the scorebar: ESPN's red field, the name, ESPN's mark."""
    x0, y0, x1, y1 = EDGES[wide][0] + STRIP_INSET, STRIP_FOOT, EDGES[wide][1] - STRIP_INSET, STRIP_TOP
    mesh, split, middle = Mesh(), x0 + STRIP_HEAD, (y0 + y1) / 2
    mesh.plate(x0, y0, x1, y1, 1.2)
    mesh.quad("light", x0, y0, split, y1, -.5, RED, below=tuple(round(part * .62) for part in RED))
    mesh.edge(x0 + .6, y0 + .3, x1 - .6, y1 - .6, width=.6, alpha=.6)
    espn_mark(mesh, x1 - 28, middle, 9.0)
    texts = [Text("Reporting", (x0 + split) / 2, middle + 4.6, 9.2, "middle"),
             Text(WHEN, split + 14, middle + 5.2, 10.4, room=x1 - 56 - split - 14)]
    return whole_scene(toss, span, "voice_of", (BASE, LINE), mesh, texts, open_scene, ("open", 0), y0)


# ---- one player in the scorebar's place ----------------------------------------------------------------------------------------
PLAYER_TOP, RIBBON = BAR_FOOT + 74.0, 15.5
PHOTO = ("xplayer1photo", "photo")


def _player(mesh, x0, y0, x1, y1, photo):
    """Mark, picture, a ribbon in the club's colour at the foot; returns where the words begin."""
    field = x0 + (112.0 if photo else 66.0)
    mesh.plate(x0, y0, x1, y1)
    mesh.glow("glow1", x0, y0, x1, y1, "left", .3)
    mesh.quad("glow1", field, y0 + 1, x1 - 1, y0 + 1 + RIBBON, -.4, (242,) * 3, below=(115,) * 3)
    mesh.quad("light", field, y0 + 1 + RIBBON, field + .8, y1 - 2, .5, (150, 153, 158), .7)
    mesh.edge(x0 + BEHIND_LINE, y0 + BEHIND_LINE, x1 - BEHIND_LINE, y1 - BEHIND_LINE)
    mesh.mark("mark1", x0 + (24 if photo else 33), (y0 + y1) / 2 + (6 if photo else 0), 32.0 if photo else 40.0)
    if photo:
        mesh.quad("photo", field - 66, y0 + 1.6, field - .4, y1 - 2.5, 2.0, uv=(0, 0, 1, 1))
    return field + 8


def player_panel(toss, span, open_scene, wide=True):
    """Position and number, picture, name, his sentence in two lines or three numbers, club and season on the ribbon."""
    mesh, (left, right), y0, y1 = Mesh(), EDGES[wide], BAR_FOOT, PLAYER_TOP
    x = _player(mesh, left, y0, right, y1, True)
    room, foot = right - 12 - x, y0 + 1 + RIBBON / 2 + 3.7
    texts = [Text(own("club"), x, foot, 7.4, room=room - 100), Text(LABEL, right - 9, foot, 7.4, "right", room=92),
             Text(POSITION, left + 24, y0 + 12.4, 7.2, "middle", room=42),
             Text(FULL_NAME, x, y1 - 8, 13.4, room=room),
             Text(own("sentence"), x, y1 - 27.5, 8.8, colour=QUIET, room=room, lines=True),
             Text(own("numbers 1"), x, y1 - 31.0, 9.4, room=room)]                                   # four or five numbers, in one line
    for column in range(3):                                      # as on TV: the number large, what it counts below it
        at = x + column * room / 3
        texts += [Text(own(f"value {column}"), at, y1 - 27.0, 11.6, room=room / 3 - 8),
                  Text(own(f"unit {column}"), at, y1 - 42.5, 7.4, colour=QUIET, room=room / 3 - 8)]
    return whole_scene(toss, span, "1-p_flip-chip_stats-few", (BASE, FIRST, LINE, PHOTO, MARK1), mesh, texts, open_scene)


def player_scene(label):
    """Halftime's heroes and the player of the game."""
    def build(toss, span, open_scene, wide=True):
        mesh, (left, right), y0, y1 = Mesh(), EDGES[wide], BAR_FOOT, BAR_FOOT + 58.0
        x = _player(mesh, left, y0, right, y1, False)
        room = right - 12 - x
        texts = [Text(label, x, y0 + 1 + RIBBON / 2 + 3.7, 7.4), Text(FULL_NAME, x, y1 - 8, 13.4, room=room),
                 Text(STAT_LINE, x, y1 - 27, 8.8, colour=QUIET, room=room)]
        return whole_scene(toss, span, "halftime_player_ticker", (BASE, FIRST, LINE, MARK1), mesh, texts, open_scene)
    return build


# ---- two players: a row for each, in his club's colour ----------------------------------------------------------------------------
ROWS_TOP, ROW_HIGH = BAR_FOOT + 74.0, 27.0


def _two(name, title_at, second):
    def build(toss, span, open_scene, wide=True):
        mesh, (x0, x1), y0, y1 = Mesh(), EDGES[wide], BAR_FOOT, ROWS_TOP
        title_x = x0 + title_at
        glow = ("glow1", "glow2" if second else "glow1")
        mesh.plate(x0, y0, x1, y1)
        texts = [Text(own("heading"), title_x, y1 - 5.6, 8.8, room=x1 - title_x - 10)]
        for row in (0, 1):
            top = y1 - 19.0 - ROW_HIGH * row
            foot = top - ROW_HIGH + 1.0
            mesh.glow(glow[row], x0 + 1, foot, x1 - 1, top, "left", .3)
            begins = x0 + (6 if second or not row else 68)       # one mark for two rows: the line starts beside it
            mesh.quad("light", begins, top + .2, x1 - 6, top + .9, .5, (150, 153, 158), .55)
            if second or not row:
                mesh.mark(("mark1", "mark2")[row], x0 + 33, (top + foot) / 2 if second else y0 + ROW_HIGH, 23.0 if second else 40.0)
            y = (top + foot) / 2
            texts += [Text((FULL_NAME, SECOND_NAME)[row], x0 + 68, y + 5.0, 10.0, room=166),
                      Text(own(f"numbers {row + 1}"), x1 - 11, y + 4.4, 8.8, "right", QUIET, room=164)]
        texts.append(Text(own("sentence"), x0 + 68, y1 - 28, 8.8, colour=QUIET, room=x1 - x0 - 84, lines=True))
        mesh.edge(x0 + BEHIND_LINE, y0 + BEHIND_LINE, x1 - BEHIND_LINE, y1 - BEHIND_LINE)
        layers = (BASE, FIRST) + ((SECOND,) if second else ()) + (LINE, MARK1) + ((MARK2,) if second else ())
        return whole_scene(toss, span, name, layers, mesh, texts, open_scene)
    return build


teammates_panel = _two("2-p_same-t_stats_few", 68, False)
opponents_panel = _two("2-p_oppo-t_stats_few", 9, True)


def split_scene(toss, span, open_scene, wide=True):
    """Two players side by side: position and number on white, the name, one closed shape each."""
    mesh, texts, y0, y1 = Mesh(), [], BAR_FOOT, BAR_FOOT + 34.0
    middle = (y0 + y1) / 2
    for (x0, x1), name, number in (((-WIDE, -8.0), FULL_NAME, POSITION), ((8.0, WIDE), SECOND_NAME, SECOND_POSITION)):
        mesh.plate(x0, y0, x1, y1)
        mesh.edge(x0 + BEHIND_LINE, y0 + BEHIND_LINE, x1 - BEHIND_LINE, y1 - BEHIND_LINE)
        mesh.box("light", x0 + 9, middle - 7.6, x0 + 71, middle + 7.6, .8, LIGHT)
        texts += [Text(number, x0 + 40, middle + 4.2, 8.4, "middle", INK, room=56), Text(name, x0 + 79, middle + 5.4, 10.8, room=x1 - x0 - 90)]
    return whole_scene(toss, span, "splitscreen_intro", (BASE, LINE), mesh, texts, open_scene)


# ---- the score of both clubs: end of a quarter, halftime, after the game ----------------------------------------------------------
QUARTER = (-WIDE, -205.0, WIDE, -135.0)
BOARD = (-WIDE, -205.0, WIDE, -98.0)                         # halftime: the score above, the day's best below
# The show plays the half's highlights between the two points "PHOTO" of this board (0xDADE0, 0x1BC9B0; the key is the CRC of
# the name): in 2004 -320, 240 to 229, -150, the hole in its frame.  Without them the picture shrinks to nothing and the
# screen stays black.  Now the whole screen, with the board over its lower part.
HIGHLIGHTS = (0x6D6644E0, (-320.0, 224.0), (320.0, -224.0))
WING, MIDDLE = 66.0, 14.0                                    # inner end of a club's field, height of the band above it


def espn_mark(mesh, cx, cy, height, layer="light"):
    """The real mark as a shape."""
    for strip in ESPN:
        mesh.strip(layer, [mesh.corner(cx + x * height / 100, cy + y * height / 100, .9, (250,) * 3) for x, y in strip])


def _score(mesh, texts, x0, y0, x1, y1, label):
    """Both clubs with their scores in the box; the clubs' fields are framed in their colours."""
    top = y1 - MIDDLE
    for index, side in enumerate((-1, 1)):
        a, b = (x0 + 5, -WING) if side < 0 else (WING, x1 - 5)
        end, glow, out = (a, "glow1", "left") if side < 0 else (b, "glow2", "right")
        mesh.quad(glow, a, y0 + 5, b, top, -.8, (26,) * 3, below=(133,) * 3)
        mesh.glow(glow, a, y0 + 5, b, top, out, .24)
        mesh.edge(a, y0 + 5, b, top, glow, .8, (255,) * 3, 1.0, 1.5, 1, 1, 1)
        mesh.mark(("mark1", "mark2")[index], end - side * 32, (y0 + 5 + top) / 2, 45.0)
        x, align = end - side * 66, "left" if side < 0 else "right"
        texts += [Text(CITY[index], x, top - 7, 7.6, align, QUIET, room=138), Text(NICKNAME[index], x, top - 19.5, 15.0, align, room=138),
                  Text(SCORE[index], side * 31, top - 4, 21.0, "middle", room=58)]
    mesh.quad("light", -.6, y0 + 27, .6, top - 4, .5, (150, 150, 150))
    espn_mark(mesh, -9.5, y1 - 8.0, 8.4)
    texts.append(Text("NFL", 15.6, y1 - 3.9, 8.2, wide=.72))
    mesh.box("light", -59, y0 + 4, 59, y0 + 19, .8, LIGHT, 7.4, 3)
    texts.append(Text(label, 0, y0 + 15.7, 8.4, "middle", INK, room=106))


def quarter_scene(toss, span, open_scene, wide=True):
    x0, y0, x1, y1 = QUARTER
    mesh, texts = Mesh(), []
    mesh.plate(x0, y0, x1, y1)
    _score(mesh, texts, x0, y0, x1, y1, CLOCK)
    mesh.edge(x0 + BEHIND_LINE, y0 + BEHIND_LINE, x1 - BEHIND_LINE, y1 - BEHIND_LINE)
    return whole_scene(toss, span, "endofqrt", (BASE, FIRST, SECOND, LINE, MARK1, MARK2), mesh, texts, open_scene)


def board_scene(toss, span, open_scene, wide=True):
    x0, y0, x1, y1 = BOARD
    mesh, texts = Mesh(), []
    mesh.plate(x0, y0, x1, y1)
    _score(mesh, texts, x0, y1 - 70.0, x1, y1, LABEL)
    mesh.edge(x0 + BEHIND_LINE, y0 + BEHIND_LINE, x1 - BEHIND_LINE, y1 - BEHIND_LINE)
    return whole_scene(toss, span, "halftime_gametrack", (BASE, FIRST, SECOND, LINE, MARK1, MARK2), mesh, texts, open_scene, window=HIGHLIGHTS)


def ticker_scene(toss, span, open_scene, wide=True):
    """Drawn by the halftime show itself, on the lower half of the board: a title and the three best with their numbers."""
    x0, _low, x1, top = BOARD
    top -= 70.0
    mesh = Mesh()
    mesh.quad("mark", x0 + 137, top - 30, x0 + 138, top - 6, .5, (150, 153, 158))
    texts = [Text(TICKER, x0 + 12, top - 13.5, 9.6, colour=QUIET, room=118)]
    for column in range(3):
        x = x0 + 150 + column * 141
        texts += [Text(cell(2, column), x, top - 6, 9.8, room=134), Text(cell(3, column), x, top - 20.5, 8.4, colour=QUIET, room=134)]
    # the show runs its clock from its first list to its last highlight, a minute and more, and goes round the lists all the while
    return whole_scene(toss, span, "halftime_gametrack_ticker", (("amark", "mark"),), mesh, texts, open_scene, ("slide", 110.0, False))


RED = (204, 0, 0)                                            # ESPN's


def ground_scene(toss, span, open_scene, wide=True):
    """Behind the table and between two highlights: a dark studio wall over the whole picture, light from above, two broad
    beams, the ESPN mark large and quiet, one red line.  The show draws it itself and knows no club: the clubs' colours are
    in the table's own scene."""
    mesh, (x, y) = Mesh(), (FULL_X, FULL_Y)
    mesh.shade("wall", -x, 0, x, y, -40.0, *[(46, 49, 56, 1)] * 2, *[(22, 24, 28, 1)] * 2)
    mesh.shade("wall", -x, -y, x, 0, -40.0, *[(22, 24, 28, 1)] * 2, *[(6, 7, 9, 1)] * 2)
    for left, width, lean, strength in ((-300, 150, 190, .10), (-90, 60, 190, .06), (120, 210, 190, .09)):
        corners = [mesh.corner(px, py, -39.0, (255,) * 3, alpha) for px, py, alpha in
                   ((left - lean, -y, 0), (left - lean + width, -y, 0), (left + lean, y, strength), (left + lean + width, y, strength * .35))]
        mesh.strip("beams", corners)
    for strip in ESPN:
        mesh.strip("beams", [mesh.corner(px * 2.7, 20 + py * 2.7, -38.0, (255,) * 3, .05) for px, py in strip])
    mesh.shade("line", -x, 206.0, 0, 208.4, -37.0, (*RED, 0), (*RED, 1), (*RED, 0), (*RED, 1))
    mesh.shade("line", 0, 206.0, x, 208.4, -37.0, (*RED, 1), (*RED, 0), (*RED, 1), (*RED, 0))
    return whole_scene(toss, span, "halftime_background_a", (("awall", "wall"), ("bbeams", "beams"), ("cline", "line")), mesh, [],
                       open_scene, ("slide", 0.0), reach=640.0)


HERO_FOOT, HERO_TOP = -206.0, -122.0


def hero_scene(title):
    """The title over the pictures of the best player: one band from edge to edge at the foot of the picture, below every helmet."""
    def build(toss, span, open_scene, wide=True):
        mesh, (left, right), (x, y) = Mesh(), EDGES[wide], (FULL_X, FULL_Y)
        y0, y1 = HERO_FOOT, HERO_TOP
        mesh.shade("shade", -x, -y, x, y1 + 70, -3.0, *[(0, 0, 0, 0)] * 2, *[(0, 0, 0, .8)] * 2)
        mesh.shade("base", -x, -y, x, y1, -1.0, *[(26, 27, 30, .97)] * 2, *[(6, 6, 7, .97)] * 2)
        mesh.shade("light", -x, -y, left + 60, y1, -.8, (*RED, .95), (*RED, 0), (120, 0, 0, .85), (120, 0, 0, 0))
        mesh.shade("light", -x, y1, x, y1 + 3.0, -.7, *[(*RED, 1)] * 4)
        espn_mark(mesh, right - 46, (y0 + y1) / 2 - 1, 23.0)
        texts = [Text("Boomer's", left, y1 - 12, 12.0, colour=QUIET), Text(title, left, y1 - 33, 30.0, room=right - 108 - left)]
        return whole_scene(toss, span, "halftime_player_transition", (("ashade", "shade"), BASE, LINE), mesh, texts, open_scene,
                           ("slide", 130.0), reach=410.0)
    return build


TABLE = (-WIDE, -81.0, WIDE, 200.0)
TABLE_TOP, TABLE_STEP, TABLE_NUMBER = 134.0, 41.8, 212.0


def table_scene(toss, span, open_scene, wide=True):
    x0, y0, x1, y1 = TABLE
    mesh, layers = Mesh(), [("hteam1primary", "wing1"), ("iteam2primary", "wing2"), BASE, FIRST, SECOND, LINE]
    # each club's colour lights its half of the picture, from the edge inward and from above
    for wing, side in (("wing1", -1), ("wing2", 1)):
        for low, high, below, above in ((0.0, FULL_Y, .62, .95), (-FULL_Y, 0.0, .12, .62)):
            edge, middle = [(255, 255, 255, above), (255, 255, 255, below)], [(255, 255, 255, 0)] * 2
            upper, lower = (((edge[0], middle[0]), (edge[1], middle[1])) if side < 0 else ((middle[0], edge[0]), (middle[1], edge[1])))
            mesh.shade(wing, *((-FULL_X, low, -20.0, high) if side < 0 else (20.0, low, FULL_X, high)), -30.0, *upper, *lower)
    mesh.plate(x0, y0, x1, y1)
    for glow, side in (("glow1", "left"), ("glow2", "right")):
        mesh.glow(glow, x0, TABLE_TOP, x1, y1, side, .24)
    mesh.edge(x0 + BEHIND_LINE, y0 + BEHIND_LINE, x1 - BEHIND_LINE, y1 - BEHIND_LINE)
    for mark, x in (("mark1", -TABLE_NUMBER), ("mark2", TABLE_NUMBER)):
        mesh.mark(mark, x, (TABLE_TOP + y1) / 2 + 1, 54.0)
    texts = [Text("Team Comparison", 0, (TABLE_TOP + y1) / 2 + 7.5, 13.0, "middle")]
    for row in range(5):
        middle = TABLE_TOP - (row + .5) * TABLE_STEP
        mesh.quad("light", x0 + 12, middle + TABLE_STEP / 2 - .4, x1 - 12, middle + TABLE_STEP / 2 + .4, .5, (150, 153, 158), .5 if row else .8)
        texts.append(Text(cell(row, 0), 0, middle + 5.8, 11.6, "middle", QUIET, room=320))
        for column, side in ((1, -1), (2, 1)):
            x, strip = side * TABLE_NUMBER, f"best{row}{column}"
            mesh.box(strip, x - 37, middle - 14, x + 37, middle + 14, .8, LIGHT, 2.0)
            layers.append(("f" + strip, strip))
            texts += [Text(cell(row, column + 3 * lead), x, middle + 9, 18.0, "middle", colour, room=66)
                      for lead, colour in ((0, (253,) * 3), (1, INK))]
    return whole_scene(toss, span, "halftime_team_stats", (*layers, MARK1, MARK2), mesh, texts, open_scene, ("open", 0), y0, 410.0)


# ---- the game's own large cards between two plays -------------------------------------------------------------------------------
HEADER = 26.0
WHEN = 0xAE7481A6                                            # the first words: "Today", "Last Season", "Browns Possessions", "Browns Injuries"


def _band(mesh, x0, x1, top, layer, colour):
    """A club's colour, fading to black, behind a title; a line under it."""
    mesh.shade(layer, x0 + 1, top - HEADER, (x0 + x1) / 2, top - 1, -.4, *[(*colour, 1), (*colour, .55)] * 2)
    mesh.shade(layer, (x0 + x1) / 2, top - HEADER, x1 - 1, top - 1, -.4, *[(*colour, .55), (*colour, 0)] * 2)
    mesh.quad("light", x0 + 1, top - HEADER - .8, x1 - 1, top - HEADER, .5, (200, 203, 208), .8)


def _headed(mesh, x0, y0, x1, y1, club=True):
    """The card of the call screen: black glass, the club's colour fading to black over the title, its mark, a thin rim.
    A card that belongs to no club has ESPN's red and ESPN's mark."""
    layer, colour = ("glow1", (255,) * 3) if club else ("light", RED)
    mesh.plate(x0, y0, x1, y1)
    _band(mesh, x0, x1, y1, layer, colour)
    mesh.edge(x0 + BEHIND_LINE, y0 + BEHIND_LINE, x1 - BEHIND_LINE, y1 - BEHIND_LINE)
    if club:
        mesh.mark("mark1", x0 + 22, y1 - HEADER / 2, 22.0)
    else:
        espn_mark(mesh, x1 - 34, y1 - HEADER / 2 - .5, 11.5)


def _listing(name, half, foot, top, title, columns, rows, club=True, step=30.5):
    """A titled list over the picture.  columns: (heading, x from the left edge, align, room); the cells are the game's own.
    Without a single heading the first row begins right below the title.  title: a negative place counts from the right edge."""
    headed = any(column[0] for column in columns)
    def build(toss, span, open_scene, wide=True):
        x0, y0, x1, y1 = -half, foot, half, top
        mesh, heads = Mesh(), y1 - HEADER - (18.0 if headed else 1.0)
        _headed(mesh, x0, y0, x1, y1, club)
        texts = [Text(source, x0 + at if at > 0 else x1 + at, y1 - 8.0, 11.0, "left" if at > 0 else "right", room=room) for source, at, room in title]
        for column, (words, x, align, room) in enumerate(columns):
            if words:
                texts.append(Text(words, x0 + x, heads + 10.5, 7.4, align, QUIET))
            texts += [Text(cell(column, row), x0 + x, heads - row * step - (step - 12) / 2, 12.0, align, room=room) for row in range(rows)]
        for row in range(0 if headed else 1, rows):
            mesh.quad("light", x0 + 10, heads - row * step - .35, x1 - 10, heads - row * step + .35, .5, (150, 153, 158), .8 if not row else .4)
        layers = (BASE, FIRST, LINE, MARK1) if club else (BASE, LINE)
        return whole_scene(toss, span, name, layers, mesh, texts, open_scene, ("open", 0), y0)
    return build


HEADLINE, GROUP = 0x3F24528C, 0x1D4D4224                     # the second words, +0xCC; a division's or a conference's name

# a club's drives of the half
possessions_scene = _listing("fullscreen_Possessions", 215.0, -120.0, 120.0, ((WHEN, 42, 370),),
                             (("Time", 22, "left", 100), ("Plays", 152, "middle", 70), ("Yards", 236, "middle", 70), ("Result", 300, "left", 118)), 6)
standings_scene = _listing("divStandings", 175.0, -70.0, 108.0, ((GROUP, 16, 250),),
                           (("Team", 20, "left", 170), ("Ovr", 240, "middle", 70), ("Div", 308, "middle", 60)), 4, club=False, step=32.0)
# who is hurt at one club
HURT = ((None, 20, "left", 52), (None, 84, "left", 200), (None, 300, "left", 206))
injuries_scene = _listing("fullscreen_InjuriesV1", 260.0, -78.0, 84.0, ((WHEN, 42, 400),), HURT, 4, step=33.0)


def injury_list_scene(toss, span, open_scene, wide=True):
    """Who is hurt at both clubs: three men each, the home club first.  The game writes the clubs' names into the first and second words."""
    x0, y0, x1, y1, step = -260.0, -106.0, 260.0, 106.0, 26.4
    mesh = Mesh()
    _headed(mesh, x0, y0, x1, y1)
    second = y1 - HEADER - 3 * step - .8
    _band(mesh, x0, x1, second, "glow2", (255,) * 3)
    mesh.mark("mark2", x0 + 22, second - HEADER / 2, 22.0)
    texts = [Text(WHEN, x0 + 42, y1 - 8.0, 11.0, room=270), Text(HEADLINE, x0 + 42, second - 8.0, 11.0, room=270),
             Text("Injuries", x1 - 18, y1 - 8.0, 11.0, "right")]
    for club, top in enumerate((y1 - HEADER - 1.0, second - HEADER - 1.0)):
        for row in range(3):
            y = top - row * step
            if row:
                mesh.quad("light", x0 + 10, y - .35, x1 - 10, y + .35, .5, (150, 153, 158), .4)
            texts += [Text(cell(column, 3 * club + row), x0 + x, y - (step - 12) / 2, 12.0, align, room=room) for column, (_, x, align, room) in enumerate(HURT)]
    return whole_scene(toss, span, "fullscreen_InjuriesV2", (BASE, FIRST, SECOND, LINE, MARK1, MARK2), mesh, texts, open_scene, ("open", 0), y0)


def clip_scene(toss, span, open_scene, wide=True):
    """One player's plays of the day: the picture belongs to them, his name and four numbers stand at its foot."""
    mesh, x0, x1, y0, y1 = Mesh(), -WIDE, WIDE, -205.0, -121.0
    x = _player(mesh, x0, y0, x1, y1, False)
    foot = y0 + 1 + RIBBON / 2 + 3.7
    texts = [Text(NICKNAME[0], x, foot, 7.4, room=200), Text(LABEL, x1 - 10, foot, 7.4, "right", room=200),
             Text(POSITION, x0 + 33, y0 + 14.0, 7.2, "middle", room=58), Text(FULL_NAME, x, y1 - 8, 13.4, room=x1 - x - 12)]
    room = (x1 - 6 - x) / 4
    for column in range(4):
        at = x + column * room
        texts += [Text(cell(column, 1), at, y1 - 29.0, 14.0, room=room - 10), Text(cell(column, 0), at, y1 - 48.0, 7.4, colour=QUIET, room=room - 10)]
    return whole_scene(toss, span, "1pfullsc_statsfew", (BASE, FIRST, LINE, MARK1), mesh, texts, open_scene, window=HIGHLIGHTS)


PORTRAIT, PORTRAIT_FIELD = (-232.0, -118.0, 232.0, 104.0), 190.0


def _portrait(mesh):
    """The headed card with a large photo on the club's colour; returns the left and the right edge of what stands beside it."""
    x0, y0, x1, y1 = PORTRAIT
    _headed(mesh, x0, y0, x1, y1)
    field, top = x0 + PORTRAIT_FIELD, y1 - HEADER - .8
    mesh.quad("glow1", x0 + 1.6, y0 + 1.6, field, top, -.4, (225,) * 3, below=(70,) * 3)
    side = top - y0 - 5.0                                        # the photos are square
    mesh.quad("photo", (x0 + field - side) / 2 + .8, y0 + 1.8, (x0 + field + side) / 2 + .8, y0 + 1.8 + side, 2.0, uv=(0, 0, 1, 1))
    mesh.quad("light", field, y0 + 1.6, field + .8, top, .5, (150, 153, 158), .7)
    return field + 16, x1 - 14


def _portrait_scene(toss, span, open_scene, name, mesh, texts):
    x0, _y0, x1, y1 = PORTRAIT
    texts += [Text(FULL_NAME, x0 + 42, y1 - 7.2, 12.4, room=x1 - x0 - 128), Text(POSITION, x1 - 14, y1 - 8.6, 9.6, "right", room=66)]
    return whole_scene(toss, span, name, (BASE, FIRST, LINE, PHOTO, MARK1), mesh, texts, open_scene, ("open", 0), PORTRAIT[1])


def photo_scene(toss, span, open_scene, wide=True):
    """A player's day or his last season in four lines."""
    mesh, texts = Mesh(), []
    x0, x1 = _portrait(mesh)
    top, step = PORTRAIT[3] - HEADER - 34.0, 40.0
    texts.append(Text(WHEN, x0, top + 20.5, 9.6, colour=QUIET, room=x1 - x0))
    for row in range(4):
        y = top - step * row
        mesh.quad("light", x0, y - .35, x1, y + .35, .5, (150, 153, 158), .8 if not row else .4)
        texts.append(Text(cell(row, 1), x0, y - (step - 14.0) / 2, 14.0, room=x1 - x0))
    return _portrait_scene(toss, span, open_scene, "fullscreen_PlayerOfTheGame", mesh, texts)


BODY = (("Height", 0x610424C5), ("Weight", 0x1F885648), ("Experience", 0xE44C5961), ("College", 0xA627E050))


def details_scene(toss, span, open_scene, wide=True):
    """Who he is: height, weight, years, college."""
    mesh, texts = Mesh(), []
    x0, x1 = _portrait(mesh)
    step = (PORTRAIT[3] - HEADER - PORTRAIT[1]) / 4
    for row, (words, source) in enumerate(BODY):
        y = PORTRAIT[3] - HEADER - step * row
        if row:
            mesh.quad("light", x0, y - .35, x1, y + .35, .5, (150, 153, 158), .4)
        texts += [Text(words, x0, y - 8.0, 7.4, colour=QUIET), Text(source, x0, y - 20.0, 15.0, room=x1 - x0)]
    return _portrait_scene(toss, span, open_scene, "1-pfullsc_details", mesh, texts)


CONFERENCE = 0xDE478E23                                      # "AFC" or "NFC"
# The game shows it when the club has won its division. It finds a layer by its name without the first letter and looks for "eam1arrow" here
# (0x50D6B0), so these alone have no letter of their own in front.
ARROWS = tuple((f"team{row + 1}arrow", f"arrow{row + 1}") for row in range(6))


def race_scene(toss, span, open_scene, wide=True, seven=False):
    """The playoff race of a conference: four division leaders, two wild cards, a mark at who has won his division already.
    ``seven``: with the 14-team playoffs a third wild card, in rows a little closer (RACE_SEVEN fills it).  It has no mark: only
    a division winner gets one (0x134D79), and who leads no division stands among the wild cards."""
    x0, y0, x1, y1, step = -175.0, -134.0, 175.0, 122.0, 23.5 if seven else 27.0
    mesh = Mesh()
    _headed(mesh, x0, y0, x1, y1, False)
    texts = [Text(CONFERENCE, x0 + 16, y1 - 8.0, 11.0, room=60), Text("Playoff Race", x0 + 62, y1 - 8.0, 11.0, room=190)]
    y = y1 - HEADER
    for words, rows in (("Division Leaders", range(4)), ("Wild Card", range(4, 7 if seven else 6))):
        texts.append(Text(words, x0 + 26, y - 6.6, 7.4, colour=QUIET))
        y -= 18.0
        for row in rows:
            mesh.quad("light", x0 + 10, y - .35, x1 - 10, y + .35, .5, (150, 153, 158), .8 if row in (0, 4) else .4)
            name, record = (cell(0, row), cell(1, row)) if row < 6 else SEVENTH
            texts += [Text(name, x0 + 26, y - (step - 12) / 2, 12.0, room=210), Text(record, x1 - 18, y - (step - 12) / 2, 12.0, "right", room=74)]
            if row < 6:
                mesh.quad(ARROWS[row][1], x0 + 13, y - step / 2 - 3, x0 + 19, y - step / 2 + 3, .6)
            y -= step
    mesh.quad("light", x0 + 10, y - .35, x1 - 10, y + .35, .5, (150, 153, 158), .8)
    mesh.quad("light", x0 + 13, y - 13, x0 + 19, y - 7, .6)
    texts.append(Text("Clinched Division", x0 + 26, y - 6.4, 7.4, colour=QUIET))
    return whole_scene(toss, span, "playoffRace", (BASE, LINE, *ARROWS), mesh, texts, open_scene, ("open", 0), y0)


LAST_NAMES = (0x9765E63B, 0x7DE33B59)
PHOTO2 = ("xplayer2photo", "photo2")


OWN_LINE = (0xE9E9FC55, 0x51559B30)                          # what he did, without his name in front (own_lines)
LINE_VA = 0x113193                                           # behind the charts' number (nfl2k5_espn_panels.CHART_BOX)
# Generated from tools/two_player_card/line.s
LINE_CODE = bytes.fromhex(
    "565751528b7c241481ca000001006a4057e827db0a005a4a598db7800000006a4056e866d80a0089fa66ad6685c07409663b02751e4242ebf066833a"
    "3a7514424266833a2074f8668b02424266ab6685c075f45f5ec20800"
)


def duo_scene(toss, span, open_scene, wide=True):
    """Two players, each in his club's colour with its mark, his name, and below it his numbers.  The game's first line is the title."""
    x0, y0, x1, y1 = -250.0, -92.0, 250.0, 104.0
    mesh = Mesh()
    _headed(mesh, x0, y0, x1, y1, False)
    texts = [Text(cell(0, 1), x0 + 14, y1 - 8.0, 11.0, room=300)]
    top, foot, side = y1 - HEADER - .8, y0 + 50.0, 118.0
    for index, (photo, glow, mark, left) in enumerate((("photo", "glow1", "mark1", x0 + 1.6), ("photo2", "glow2", "mark2", .4))):
        right = left + 248.0
        middle = (left + 4 + side + right) / 2
        mesh.quad(glow, left, foot, right, top, -.4, (225,) * 3, below=(60,) * 3)
        mesh.quad(photo, left + 4, foot, left + 4 + side, foot + side, 2.0, uv=(0, 0, 1, 1))
        mesh.mark(mark, middle, foot + 72, 76.0)
        texts += [Text((POSITION, SECOND_POSITION)[index], middle, foot + 24, 10.0, "middle", colour=QUIET, room=right - left - side - 16),
                  Text(LAST_NAMES[index], left + 10, y0 + 40.0, 13.0, room=228),
                  Text(OWN_LINE[index], left + 10, y0 + 20.0, 10.0, room=228)]
    mesh.quad("light", x0 + 1.6, foot - .4, x1 - 1.6, foot + .4, 2.2, (150, 153, 158), .7)
    mesh.quad("light", -.4, y0 + 1.6, .4, top, 2.2, (150, 153, 158), .7)
    return whole_scene(toss, span, "fullscreen_TwoPlayerDuo", (BASE, FIRST, SECOND, LINE, PHOTO, PHOTO2, MARK1, MARK2), mesh, texts, open_scene, ("open", 0), y0)


def weather_scene(toss, span, open_scene, wide=True):
    """The weather at the stadium in three lines, above the scorebar."""
    x0, y0, x1, y1 = -WIDE, -150.0, -WIDE + 236.0, -44.0
    mesh = Mesh()
    _headed(mesh, x0, y0, x1, y1, False)
    texts = [Text(WHEN, x0 + 14, y1 - 8.0, 11.0, room=150)]
    step = (y1 - HEADER - y0) / 3
    for row in range(3):
        y = y1 - HEADER - step * row
        if row:
            mesh.quad("light", x0 + 10, y - .35, x1 - 10, y + .35, .5, (150, 153, 158), .4)
        texts += [Text(cell(row, 0), x0 + 14, y - (step - 8.0) / 2, 8.0, colour=QUIET, room=120),
                  Text(cell(row, 1), x1 - 14, y - (step - 11.0) / 2, 11.0, "right", room=100)]
    return whole_scene(toss, span, "weather_3row", (BASE, LINE), mesh, texts, open_scene)


def camera_scene(toss, span, open_scene, wide=True):
    """The tag of the camera above the field, in the upper left corner."""
    x0, y0, x1, y1 = -WIDE, 158.0, -WIDE + 118.0, 184.0
    mesh = Mesh()
    mesh.plate(x0, y0, x1, y1)
    mesh.edge(x0 + BEHIND_LINE, y0 + BEHIND_LINE, x1 - BEHIND_LINE, y1 - BEHIND_LINE)
    espn_mark(mesh, x0 + 30, (y0 + y1) / 2, 10.5)
    mesh.quad("light", x0 + 58, y0 + 5, x0 + 58.8, y1 - 5, .5, (150, 153, 158), .7)
    return whole_scene(toss, span, "skycam", (BASE, LINE), mesh, [Text("SkyCam", x0 + 66, y1 - 8.4, 9.6, room=48)], open_scene)


CHART = (30.0, 132.0, 252.0, 198.0)                          # above the field's far end, left of the corner mark
CHART_NAME, CHART_TITLE, CHART_UNITS = 0x2F331928, 0x5C2B6547, 0x77063684


def chart_scene(toss, span, open_scene, wide=True):
    """Whose chart lies on the field: photo, name, "Pass Chart" or "Rush Chart" and what its numbers are."""
    x0, y0, x1, y1 = CHART
    mesh, field = Mesh(), x0 + 66.0
    mesh.plate(x0, y0, x1, y1)
    mesh.quad("glow1", x0 + 1.6, y0 + 1.6, field, y1 - 1.6, -.4, (225,) * 3, below=(70,) * 3)
    mesh.glow("glow1", field, y0 + 1.6, x1 - 1.6, y1 - 1.6, "right", .5, .8)
    mesh.quad("photo", x0 + 3, y0 + 1.8, x0 + 63, y0 + 61.8, 2.0, uv=(0, 0, 1, 1))
    mesh.quad("light", field, y0 + 1.6, field + .8, y1 - 1.6, .5, (150, 153, 158), .7)
    mesh.edge(x0 + BEHIND_LINE, y0 + BEHIND_LINE, x1 - BEHIND_LINE, y1 - BEHIND_LINE)
    mesh.mark("mark1", x1 - 21, (y0 + y1) / 2, 30.0)
    x, room = field + 9, x1 - 40 - field - 9
    texts = [Text(CHART_NAME, x, y1 - 10, 12.4, room=room), Text(CHART_TITLE, x, y1 - 31, 9.6, room=room),
             Text(CHART_UNITS, x, y1 - 47, 7.4, colour=QUIET, room=room)]
    return whole_scene(toss, span, "fullscreen_PassChart_Stats", (BASE, FIRST, LINE, PHOTO, MARK1), mesh, texts, open_scene, ("open", 0), y0)


# ---- the title before the kickoff and after halftime ----------------------------------------------------------------------------
TITLE = (-WIDE, -205.0, WIDE, 5.0)


def title_scene(name):
    """Both marks large, city and club below them, stadium and town in one line at the foot; no stripes, no helmets in boxes."""
    def build(toss, span, open_scene, wide=True):
        x0, y0, x1, y1 = TITLE
        mesh, texts, foot = Mesh(), [], y0 + 38
        mesh.plate(x0, y0, x1, y1)
        for index, (side, glow, out) in enumerate(((-1, "glow1", "left"), (1, "glow2", "right"))):
            a, b = (x0 + 5, -3.0) if side < 0 else (3.0, x1 - 5)
            mesh.quad(glow, a, foot, b, y1 - MIDDLE, -.8, (26,) * 3, below=(125,) * 3)
            mesh.glow(glow, a, foot, b, y1 - MIDDLE, out, .30)
            mesh.edge(a, foot, b, y1 - MIDDLE, glow, .8, (255,) * 3, 1.0, 1.5, 1, 1, 1)
            x = side * 147.0
            mesh.mark(("mark1", "mark2")[index], x, y1 - 62, 88.0)
            texts += [Text(CITY[index], x, foot + 45, 9.6, "middle", QUIET, room=260), Text(NICKNAME[index], x, foot + 29, 20.0, "middle", room=260)]
        mesh.edge(x0 + BEHIND_LINE, y0 + BEHIND_LINE, x1 - BEHIND_LINE, y1 - BEHIND_LINE)
        espn_mark(mesh, -9.5, y1 - 8.0, 8.4)
        mesh.box("light", -15, y1 - 70, 15, y1 - 54, .8, LIGHT, 7.4, 3)
        texts += [Text("NFL", 15.6, y1 - 3.9, 8.2, wide=.72), Text("at", 0, y1 - 57.4, 9.0, "middle", INK),
                  Text(STADIUM, 0, foot - 7, 12.0, "middle", room=540), Text(TOWN, 0, foot - 23, 8.6, "middle", QUIET, room=540)]
        return whole_scene(toss, span, name, (BASE, FIRST, SECOND, LINE, MARK1, MARK2), mesh, texts, open_scene, ("slide", 230.0))
    return build


# ---- the program ----------------------------------------------------------------------------------------------------------
COPY, FORMAT = 0x30AE0, 0x4A410
OPEN, CLOSE, CLUB, DONE, SHOW = 0x8A270, 0x8A3F0, 0x8A2E0, 0x8AC30, 0x8ACF0
PENALTY, TOSS = 0xBA7048, 0xC38268
WORDS = 0xE72244
STRINGS = ("%s  #%d", "accepts", "declines", "Enforced", "by officials", "%s %s, %s at %s", "%s %s, %s", "%s %s, offsetting")
DOUBLE = 0xE72304


def _addresses():
    at, found = WORDS, {}
    for words in STRINGS:
        found[words] = at
        at += 2 * len(words) + 2
    require(at <= DOUBLE, "the card's words do not fit")
    return found


class Code:
    """Machine code for one place, with near calls and short jumps by name."""

    def __init__(self, base):
        self.base, self.out, self.labels, self.jumps = base, bytearray(), {}, []

    def raw(self, text):
        self.out += bytes.fromhex(text)
        return self

    def imm(self, text, *values):
        self.raw(text)
        self.out += b"".join(struct.pack("<I", value & MASK) for value in values)
        return self

    def call(self, target, opcode="e8"):
        self.raw(opcode)
        self.out += struct.pack("<i", target - (self.base + len(self.out) + 4))
        return self

    def jump(self, opcode, label):
        self.raw(opcode + " 00")
        self.jumps.append((len(self.out) - 1, label))
        return self

    def label(self, name):
        self.labels[name] = len(self.out)
        return self

    def finish(self, room):
        for at, label in self.jumps:
            distance = self.labels[label] - at - 1
            require(-128 <= distance < 128, f"{label}: too far")
            self.out[at] = distance & 255
        require(len(self.out) <= room, f"0x{self.base:x}: {len(self.out)} bytes for {room}")
        return bytes(self.out.ljust(room, b"\x90"))


def _open(code, show, variant, seconds=None):
    code.call(CLOSE).imm("b9", show).call(OPEN)
    code.imm("c705", show + 0x48, 14).imm("c705", show + 0xF18, variant)
    if seconds is not None:
        code.imm("c705", show + 8, struct.unpack("<I", struct.pack("<f", seconds))[0])
    return code


def _penalty(words):
    """``0x118353``: EBX the penalty, EDI the play after it, [EBP + 8] not zero when it was declined."""
    code = _open(Code(0x118353), PENALTY, 1, 3.0)
    code.imm("c705", 0xBA7FF4, 1)
    code.raw("8b5348 8b521c").imm("b9", PENALTY).call(CLUB)                # the penalised club
    code.raw("6a40").imm("ba", 0xE72128).imm("b9", PENALTY + 0x4C).call(COPY)
    code.raw("8b4b04 8b4344 85c0").jump("74", "team")                      # the foul, and the player if there is one
    code.raw("8b403c 8b4020 c1e803 83e07f 894c2410 89442414 8d442410 50").imm("68", words["%s  #%d"])
    code.raw("6a40 5a").imm("b9", PENALTY + 0xCC).call(NUMBERED).jump("eb", "second")
    code.label("team").raw("6a40 89ca").imm("b9", PENALTY + 0xCC).call(COPY)
    # second line: who decided, the down, the spot
    code.label("second")
    code.imm("c7442410", words["Enforced"]).imm("c7442414", words["by officials"])
    code.raw("837b1c00").jump("75", "down")
    code.raw("8b4348 8b00 8b401c 8b803c010000 89442410")
    code.imm("c7442414", words["accepts"]).raw("837d0800").jump("74", "down").imm("c7442414", words["declines"])
    code.label("down").raw("89f8").call(0x117C50).imm("be", words["%s %s, %s"])
    code.raw("837f7400").jump("75", "write")                               # points, a try or a kickoff: the words as they are
    code.raw("6683380090").jump("74", "spot")
    code.label("skip").raw("83c002 668378fe20").jump("75", "skip")         # leave out the club in "TB 1st & 10"
    code.imm("be", words["%s %s, %s at %s"])
    code.label("spot").raw("89442418 89f9").call(0x117F30)
    code.raw("83c010 8944241c").imm("81fe", words["%s %s, %s at %s"]).jump("74", "ready")
    code.raw("83e810 89442418").jump("eb", "ready")                        # no down: "Ball on TB 35" alone
    code.label("write").raw("89442418")
    code.label("ready").raw("8d442410 50 56 6a40 5a").imm("b9", PENALTY + 0x23C).call(FORMAT)
    code.imm("ba", 0x1180C0).imm("b9", PENALTY).call(DONE).imm("b9", PENALTY).call(SHOW)
    code.call(0x1185CE, "e9")
    squeeze = code.base + len(code.out)
    # a scene text wider than its limit (EBX the text): with flag 0x40 it gets narrower instead of losing letters
    code.raw("f6437440").jump("75", "narrow").call(0x30A60, "e9").label("narrow").raw("680000803f 680000803f d94358 d8742424 51 d91c24")
    code.imm("b8", 0xAA2830).call(0x150850).raw("31c0 c3")
    quarter = _quarter(code)
    result = code.finish(0x1185CE - 0x118353)
    return result, squeeze, quarter


def _quarter(code):
    """The text source of the end-of-quarter board's label, in the bytes the penalty function no longer needs.
    The board stays up while the game sets the next quarter's number and full clock: it still names the one that ended."""
    start = len(code.out)
    code.raw("a1b802e600 8b0dc402e600").imm("ba", 0xE85A28).raw("83f80a").jump("74", "copy").raw("83f819").jump("74", "copy")   # Final
    code.raw("83f902").jump("7c", "ended").raw("a18c02e600 8178100000803f").jump("7c", "ended").raw("49")      # a second or more
    code.label("ended").imm("ba", 0xE85B20).raw("83f902").jump("74", "copy")                                   # HALFTIME
    code.raw("ba 00000000 83f905").jump("7d", "copy")
    overtime = len(code.out) - 9
    code.raw("6bd11e 81c2 00000000")
    ordinal = len(code.out) - 4
    code.label("copy").raw("8b4c2404 ff742408").call(COPY).raw("c20800")
    struct.pack_into("<I", code.out, ordinal, code.base + len(code.out) - 30)
    for number in ("1st", "2nd", "3rd", "4th"):
        code.out += f"End of {number} Qtr\0".encode("utf-16le")
    struct.pack_into("<I", code.out, overtime, code.base + len(code.out))
    code.out += "Overtime\0".encode("utf-16le")
    return code.base + start


def _double(words, value):
    """``0x1185F0``: ECX and EDX the two penalties, one on each line; RET 4.  Behind it ``better``."""
    code = Code(0x1185F0).raw("53 56 57 83ec10 89d7 89cb")
    _open(code, PENALTY, 1, 3.0)
    code.imm("c705", 0xBA7FF4, 1)
    code.call(0x61C50).raw("89c2").imm("b9", PENALTY).call(CLUB)
    code.raw("6a40").imm("ba", 0xE72128).imm("b9", PENALTY + 0x4C).call(COPY)
    for foul, line, words_at in (("43", 0xCC, DOUBLE), ("47", 0x23C, words["%s %s, offsetting"])):       # EBX, EDI
        code.raw(f"8b{foul}48 8b401c 8b803c010000 890424 8b{foul}04 89442404 89e0 50").imm("68", words_at)
        code.raw("6a40 5a").imm("b9", PENALTY + line).call(FORMAT)
    code.imm("ba", 0x1180C0).imm("b9", PENALTY).call(DONE).imm("b9", PENALTY).call(SHOW)
    code.raw("83c410 5f 5e 5b c20400")
    # better: EAX 1 where the number of a table of three leads its row; ECX the pop-up, EDX the row and (high word) 1 or 2
    better = code.base + len(code.out)
    code.raw("53 56 57 0fb7c2").imm("69c0", 3 * CELL_BYTES).raw("8dbc013c020000 c1ea10").imm("69d2", CELL_BYTES)
    code.raw("52 8d3417").call(value).raw("89c3 5a").imm("8db7", 3 * CELL_BYTES).raw("29d6").call(value)
    code.imm("813f", 0x00750054).jump("75", "more").raw("93")              # "Tu", Turnovers: the smaller number leads
    code.label("more").raw("39c3 0f9fc0 0fb6c0 5f 5e 5b c3")
    return code.finish(0x118724 - 0x1185F0), better


DRIVE = 0x118203                                             # " Drive", for the strip's heading (tools/espn_popups/texts.s)


def _question(words, better):
    """``0x118107`` to ``0x118211``: the same card asks accept or decline; its two rows are drawn by the game below it.
    Behind it two small functions of the halftime table."""
    code = Code(0x118107)
    code.raw("8b4e04 8b4644 85c0").jump("74", "team")
    code.raw("8b403c 8b4020 c1e803 83e07f 894c2414 89442418 8d442414 50").imm("68", words["%s  #%d"])
    code.raw("6a40 5a").imm("b9", 0xBA7F68).call(NUMBERED).jump("eb", "open")
    code.label("team").raw("6a40 89ca").imm("b9", 0xBA7F68).call(COPY)
    code.label("open")
    _open(code, PENALTY, 1).imm("c705", PENALTY + 8, 0x7F7FFFFF)
    code.raw("8b5648 8b521c").imm("b9", PENALTY).call(CLUB)
    code.raw("6a40").imm("ba", 0xE72128).imm("b9", PENALTY + 0x4C).call(COPY)
    code.raw("6a40").imm("ba", 0xBA7F68).imm("b9", PENALTY + 0xCC).call(COPY)
    code.call(0x118211, "e9")
    # the text of columns 4 and 5: in the halftime table (pop-up 27) the leading number once more, in dark; else the game's own
    # cell.  Not the count of columns: three drives of a club are three columns too, and drives 5 and 6 repeated numbers of 2 and 3.
    lead = code.base + len(code.out)
    code.raw(f"837948{MOVING['table']:02x} 909090").jump("75", "cell").imm("81ea", 0x30000).raw("5152").call(better).raw("5a59 85c0").jump("75", "cell")
    code.raw("c20800").label("cell").call(0x1C0CD0, "e9")
    # the white field behind it: materials "best" + row + column (``layer`` in texts.s sends them here)
    field = code.base + len(code.out)
    code.raw("8b442404 8b00 8b500a").imm("81ea", 0x300030).call(better)
    code.raw("83f001 8b4c2404 8b5108 83e2fe 09c2 895108 6a01 58 c20400")
    require(code.base + len(code.out) <= DRIVE, "the penalty question runs into the words behind it")
    return code.finish(DRIVE - 0x118107) + _utf16(" Drive", 0x118211 - DRIVE), lead, field


def _toss():
    """``0x25DFE0``: club, title, line, what follows; EDI the second line or nothing (then the stadium's name stands there)."""
    code = Code(0x25DFE0).raw("56")
    _open(code, TOSS, 2, 5.0)
    code.raw("8b542408").imm("b9", TOSS).call(CLUB)
    code.raw("6a40 8b542410").imm("b9", TOSS + 0x4C).call(COPY)
    code.raw("6a40 8b542414").imm("b9", TOSS + 0xCC).call(COPY)
    code.raw("6a40").imm("be", TOSS + 0x23C).raw("85ff").jump("74", "stadium")
    code.raw("89fa 89f1").call(COPY).jump("eb", "show")
    code.label("stadium").raw("56").call(0x1C0910)
    code.label("show").raw("8b542414").imm("b9", TOSS).call(DONE).imm("b9", TOSS).call(SHOW)
    code.raw("5e c21000")
    # value: EAX the number in the words at ESI, its signs left out (16:21 is 1621), negative after a minus
    value = code.base + len(code.out)
    code.raw("31c0 56").label("next").raw("0fb716 83c602 85d2").jump("74", "end")
    code.raw("83ea30 83fa09").jump("77", "next").raw("8d0480 8d0442").jump("eb", "next")
    code.label("end").raw("5e 66833e2d").jump("75", "done").raw("f7d8").label("done").raw("c3")
    return code.finish(0x25E0B3 - 0x25DFE0), value


def _toss_question():
    """``0x25E0DD`` to ``0x25E159``: the coin toss asks; title and line by the game's own copy, and the white tab."""
    code = Code(0x25E0DD).raw("56")
    code.imm("c705", TOSS + 8, 0x7F7FFFFF).imm("c705", TOSS + 0xF18, 2)
    code.raw("6a40 8b542410").imm("b9", TOSS + 0x4C).call(COPY)
    code.raw("6a40 8b542414").imm("b9", TOSS + 0xCC).call(COPY)
    code.imm("b9", 0xC38490).imm("c705", TOSS + 0x48, 14)
    require(len(code.out) <= WHOLE_PICTURE - 2 - 0x25E0DD, "the coin toss question is too long")
    code.raw("90" * (WHOLE_PICTURE - 2 - 0x25E0DD - len(code.out))).raw(f"eb {0x25E159 - WHOLE_PICTURE:02x}")
    return code.finish(0x25E159 - 0x25E0DD)[:WHOLE_PICTURE - 0x25E0DD] + _whole_picture()


# The wide picture draws every flat scene as wide as on 4:3 and cuts it off there (nfl2k5_widescreen, "pillarbox").  A scene made
# for the whole picture shall only lose the cut: the camera carries a word for that in an unused place (its STAMP_PIXELS, "world
# markers: 4:3 glyphs, full world clip").  On a 4:3 disc nobody reads it.
WHOLE_PICTURE = 0x25E123
OVERLAY_CAMERA, SHOW_CAMERA, SET_CAMERA = 0xB63990, 0xB731A0, 0x2AC80
CAMERA_WORD, UNCUT = 0x24C, 0x45444957 ^ 1
STRETCHED, FLASH_CAMERA = 0x454E4F4E, 0xB73700               # "as in 2004": from edge to edge; for a plain white quad
SHOW_CAMERAS = {"ground_camera": (0xDA260, "ground"),        # the show sets its camera for the ground,
                "best_camera": (0xDA374, "ground"),          # for the day's best on the board,
                "flash_camera": (0xDA058, "flash")}          # for the white flash between two pages (as wide as the one before)
WHOLE_ROWS = {"table": 27, "hero": 28,                       # these pop-ups fill the picture
              # the game's own photo card was cut at the edge of 4:3 in the middle of the wide picture
              "photo_card": 22}
WHOLE_LIST = 0x1C10E4                                        # behind the rule for a club's colour


def _whole_picture():
    """Three ways in: before a pop-up is drawn (called by its list, 0x1BCB00), before the show's own scenes, before its flash."""
    code = Code(WHOLE_PICTURE).imm("b9", OVERLAY_CAMERA)
    code.label("set").imm("c781", CAMERA_WORD, UNCUT)
    code.label("go").raw("51").call(SET_CAMERA).raw("59").imm("83a1", CAMERA_WORD).raw("00 c3")
    code.label("ground").imm("b9", SHOW_CAMERA).jump("eb", "set")
    code.label("flash").imm("b9", FLASH_CAMERA).imm("c781", CAMERA_WORD, STRETCHED).jump("eb", "go")
    return code.finish(0x25E159 - WHOLE_PICTURE)


def _show_camera(at, way):
    camera = {"ground": SHOW_CAMERA, "flash": FLASH_CAMERA}[way]
    return Code(at).call(WHOLE_PICTURE + _whole_picture().index(struct.pack("<BI", 0xB9, camera))).finish(10)


def _whole_list():
    """One entry: a name (any), no point to look for, what to call before the drawing; then the end of the list."""
    return struct.pack("<6I", 0xE86064, 0, 0, WHOLE_PICTURE, 0, 0)


def _position(words):
    """``0x1C0A50``, a player's number: now his position and number, "WR  #17"."""
    code = Code(0x1C0A50).raw("5151 87ca").call(0x1C04D0).raw("85c0").jump("74", "end")
    code.raw("0fb64835 8b4020 c1e803 83e07f 89442404").call(0xE5FA0).raw("890424 54 8b4c2410 8b542414")
    code.imm("68", words["%s  #%d"]).call(FORMAT).label("end").raw("5959 c20800")
    return code.finish(64)


def _club_colour():
    """``0x1C1060``, the rule for a club's helmet, which no scene has any more: now the rule for a club's colour.
    It takes the scorebar's own colour of the club (the table behind its layout, by the club's art code), so both always
    match; without the new scorebar the game's colour.  ECX the pop-up, EDX which club, [ESP + 4] the material."""
    code = Code(0x1C1060).raw("89d0").call(0x1C04A0).raw("85c0").jump("74", "end").raw("56 89c6")
    code.raw("8b15 2855a900 85d2").jump("74", "plain").imm("81ba60ffffff", 0x35525053).jump("75", "plain")
    code.raw("8b8a983f0000 8d8c0a743f0000 8139544e5435").jump("75", "plain")           # the table's note at the layout's end
    code.raw("8b4108 8d940200ffffff 8b4904 8b860c010000 85c0").jump("74", "plain").raw("8b00")
    code.label("next").raw("3902").jump("74", "own").raw("83c214 49").jump("75", "next")
    code.label("plain").raw("89f1").call(0x68D70).jump("eb", "set")
    code.label("own").raw("8b4210")
    code.label("set").raw("8b4c2408 66894114 66894118 c1e810 884116 88411a 5e")
    code.label("end").raw("6a01 58 c20400")
    return code.finish(WHOLE_LIST - 0x1C1060) + _whole_list() + b"\x90" * 4


# tools/espn_popups/texts.s, assembled by build.py: its place, and where in it the text source and the layers' rule begin
TEXT_AT, SOURCE_AT, LAYER_AT = 0x1BDDA0, 3, 634
TEXT_CODE = bytes.fromhex(
    "c214005589e553565752518d99300200008b7d088b450c8d4447f289450c8b73f80fb6c20fb6ce68fbdd1b00ff2485d3"
    "dd1b0044df1b0095df1b00e9de1b0009de1b0009de1b0009de1b00a3df1b009ddf1b0013de1b00f2df1b0031c066ab8d"
    "65f45f5e5b5dc208004e74584624018645f29183fe02754b3b0b7d473b4bfc0f94c03a45f2753c69c9280200008d540b"
    "088bb40b28020000807df008750984db79106a015eeb0b84db79184e81c2880000004e780ee88a01000052e871010000"
    "5aebe9c3e8760000000fb64df201f13b0b7d6b83c6033b337c6480bb18feffff0375225031c0e82601000058813a5400"
    "6900750566837a08000f94c23c050f94c638f2753983e00150e8160100005883f001742ae8f8000000833a3175203b7d"
    "08741b807ffe7375158b47fa24fe3d680065007409c1e8103c7374024f4fc331f66639730c750146c34e751c3b4bfc7d"
    "17e8e9ffffff89f183c60380bb18feffff0377053b337c05c33b337e028b3339f17df53b7d0c73f0e8c7000000570fb6"
    "45f1e89d0000006a205866ab31c0e8910000005a813a310020007505e882ffffff41ebcb8b4dec8d514c813a44007200"
    "750ce8aa000000ba03821100eb734e757080794803756a83b9180f000001756189d18b0141413d4700610074546685c0"
    "75f052baa45ae800e8440000006a205866ab5aeb3c83fe0389da7435c383fe027406c383fe0274490fb755f20355eceb"
    "2089ca0faf53fc01d069c0880000008d54030cc3e8e8ffffff837af80074028b12668b026685c074183b7d0c731366ab"
    "4242ebed3b7d087408b820002000ab66abc3b8a0051c00e80a0000006a205866abb850051c0031d26a40578b4decffd0"
    "66833f0074db4747ebf68b4424048b008b500a80fa40724e80fa500f84b9f8ffff31c083b928020000020f94c001c083"
    "b9180f0000027501400fa3c2b0017315c1ea1083fa39740b83ea303b912c020000750231c08b4c2404836108fe094108"
    "6a0158c20400"
)
if not EXPLAINS:                                             # the released function: texts.s of v0.10.1 (commit 5bcfd967c), with its entries in the same places
    TEXT_CODE = bytes.fromhex(
        "c214005589e553565752518d99300200008b7d088b450c8d4447f289450c8b73f80fb6c20fb6ce68fbdd1b00ff2485d3"
        "dd1b004cdf1b00e5de1b00f1de1b000ade1b000ade1b000ade1b00a3df1b009ddf1b00a9de1b00ecdf1b0066c7070000"
        "8d65f45f5e5b5dc208004e0f858d000000e8890000000fb64df201f13b0b7d7e83c6033b337c7780bb18feffff037527"
        "69d1880000000faf53fc8d54130c813a54006900750566837a08000f94c23c050f94c638f275473c040f95c00fb6c00f"
        "854c010000e84701000069d1880000000faf53fc83bc13940000003175203b7d08741b807ffe7375158b47fa24fe3d68"
        "0065007409c1e8103c7374024f4fc331f66639730c750146c383fe0275fa3b0b7df63b4bfc0f94c03a45f275eb69c928"
        "0200008d540b088bb40b280200004e78d7e80801000052e8ef0000005a81c288000000ebe983fe0389da0f84db000000"
        "c34e751c3b4bfc7d17e8a1ffffff89f183c60380bb18feffff0377053b337c05c33b337e028b3339f17df53b7d0c73f0"
        "e8b9000000570fb645f1e8820000006a205866ab31c0e8760000005a813a310020007505e83affffff41ebcb8b4dec8d"
        "514c813a44007200750ce8a4000000ba03821100eb654e756280794803755c83b9180f000001755389d18b0141413d47"
        "00610074466685c075f052baa45ae800e8360000006a205866ab5aeb2e83fe027406c383fe0274430fb755f20355eceb"
        "1a89ca0faf53fc01d069c0880000008d54030c837af80074028b12668b026685c074183b7d0c731366ab4242ebed3b7d"
        "087408b820002000ab66abc331d26a40578b4dece8a7250000e8120000006a205866ab31d26a40578b4dece840250000"
        "66833f0074d54747ebf68b4424048b008b500a80fa40724e80fa500f84b9f8ffff31c083b928020000020f94c001c083"
        "b9180f0000027501400fa3c2b0017315c1ea1083fa39740b83ea303b912c020000750231c08b4c2404836108fe094108"
        "6a0158c20400"
    )
TEXT_ROOM = 0x1BE1F0 - 0x1BDDA0
NUMBERED_ROOM = 40
NUMBERED = TEXT_AT + TEXT_ROOM - NUMBERED_ROOM


def _texts(field):
    """The function, its jump to ``field`` (the halftime table's rule) and the table of the new text sources behind it."""
    require((TOSS + 0x230) & 0x80 and not (PENALTY + 0x230) & 0x80, "texts.s tells the coin toss from a penalty by this bit")
    code = Code(TEXT_AT)
    code.out += TEXT_CODE
    code.call(field, "e9")
    code.out += bytes(-len(code.out) % 4)
    table = code.base + len(code.out)
    for name, value in OWN.items():
        code.out += struct.pack("<3I", own(name), TEXT_AT + SOURCE_AT, value)
    for row in RETAIL_SOURCES:
        code.out += struct.pack("<3I", *row)
    code.out += bytes(8)
    numbered = _numbered()
    require(len(code.out) <= TEXT_ROOM - len(numbered), f"the texts need {len(code.out)} of {TEXT_ROOM - len(numbered)} bytes")
    return bytes(code.out.ljust(TEXT_ROOM - len(numbered), b"\x90")) + numbered, table


# The playoff race with the 14-team playoffs (b82): the seven of the game's own seeding (0x2A7D60), which nfl2k5_playoffs14 taught the
# seventh place.  The original's 0x25FEC0 sorts the clubs itself; where several are level the comparison can go round in a circle and
# that sort then names another club than the seeding and the Playoff Picture do.  So this one asks the seeding, for the conference in
# EBP, lays the four leaders and the wild cards where the rest of the function looks for them, and gives back the word in which the
# seeding leaves its seventh (0xE57924).  Until the numbers of a record are laid behind the wild cards for printing the third one
# is safe there: those move to words that are free by then.  The pop-up's own list of clubs has room for six and keeps the six; only
# the marks ask it.  No new code space, no room taken.  (address, the original's bytes, the new ones)
def _race_seeds():
    code = Code(0x25FEEE).raw("83674000 ff352479e500 83ec18 8bd4 8bcd").call(0x2A7D60)          # no club yet; six words on the stack
    code.raw("8f44244c 8f44244c 8f44244c 8f44244c 8f442428 8f442428")                             # leaders ESP+0x34, wild cards ESP+0x20
    code.raw("a12479e500 8944242c 8f052479e500").call(0x26003A, "e9")
    return bytes(code.finish(len(code.out)))


RACE_SEVEN = {
    "race_seeds": (0x25FEEE, "33c9894c243433d233f63bee894c2438894c243c89542420897740894c244089542424c7442414ec5651007408c7442414fc5651"
                             "0089742418e80465e6ff85c00f8e", _race_seeds().hex()),
    "race_rows": (0x26006D, "b806000000", "b807000000"),
    **{f"race_leader_{n}": (at, *(code + low for low in lows)) for n, (at, code, *lows) in enumerate((
        (0x2600D1, "896c24", "28", "14"), (0x2600DB, "8d4c24", "28", "14"), (0x2600E0, "894424", "30", "1c"),
        (0x2600EF, "8d4424", "28", "14"), (0x2600F4, "895c24", "34", "20"), (0x2600F8, "895424", "30", "1c")))},
    "race_wild_cards": (0x26012F, "c744241402000000", "c744241403000000"),
    **{f"race_wild_{n}": (at, *(code + low for low in lows)) for n, (at, code, *lows) in enumerate((
        (0x26018A, "896c24", "28", "34"), (0x260194, "8d5424", "28", "34"), (0x260199, "894c24", "30", "3c"),
        (0x2601A8, "8d4c24", "28", "34"), (0x2601AD, "895c24", "34", "40"), (0x2601B1, "894424", "30", "3c")))},
    # two cells of a sixth column, which no card has, show the seventh row's name and record (0x1C0CD0: row, column)
    "race_name": (0x50D268 + 12 * 48 + 8, "05000000", "00000600"),
    "race_record": (0x50D268 + 12 * 54 + 8, "05000100", "01000600"),
}
RACE_SEVEN = {name: (at, bytes.fromhex(old), bytes.fromhex(new)) for name, (at, old, new) in RACE_SEVEN.items()}


def _numbered():
    """The last bytes of the texts' room: a name and a number as ``FORMAT`` writes them, for "%s  #%d" and its two values.
    Number 00 is stored as 100, and the game's own lists write it as 00."""
    code = Code(NUMBERED).raw("8b442408 83780464").jump("75", "plain").imm("c7442404", NUMBERED + NUMBERED_ROOM - 16)
    code.label("plain").call(FORMAT, "e9")
    return code.finish(NUMBERED_ROOM - 16) + _utf16("%s  #00", 16)


def _utf16(words, room):
    raw = words.encode("utf-16le") + b"\0\0"
    require(len(raw) <= room, f"{words}: too long")
    return raw.ljust(room, b"\0")


# SHA-256 of the retail bytes at each place
RETAIL = {
    "standings_begin": "77c45f1db5c73cb78e9fa3b8dc47d5c4086d78244bb6f70190165aad5f318048",
    "standings_weeks": "ae470a3a6def35ce1f7b0412647b598bd69cd42cd0341bc370a99b33270293af",
    "table_line": "e2d5cbddbc6264e4e3906b0763b7f9045850ea9eeda6034a0e68d4030d8ebd0a",
    "card_penalty": "d1932cbfa3ddfae1663e50f80c8e26200ebe2790fe509f65d85cb331106bf28c",
    "card_double": "315d4943b4542e0bb8530e67a8f98ec74acc4b948449ae670c06f5437e77302f",
    "card_spot": "bd20457c6cb1810da9dbdb61ebe03473f74befd3cebc2fa11b6fcf4869243d53",
    "card_question": "e4f4a09386d949a6e11ab30382c627512fdca8ea5e9c2568ead9dfacea6f8acd",
    "card_toss": "bcd175266cd6284336f5f3ae2bddc9c7247079ca37bdccb22b15179eb4ba9384",
    "card_toss_question": "96bb69116fbb9c7e1b579abf65f256b694186d46fd7bd1a8865f12ee60bee2a5",
    "card_words": "3dd3cd56d892b6e4d55a49c1d83ffc14105b1425c3a23767c07b5ea5220482dd",
    "card_heads_or_tails": "8c72403559cfee0f331bb22a221a96ee59526f4f41c0ef22d2b9dae1e793f0e4",
    "card_kick": "90d824a7bdf9a1e84a00c03d40574be7856004b4d3c59f2d2b74ce55070731a2",
    "card_receive": "05f45b41aea6a68d0fdc6155eb333156c83c7029e8f0fa617e65532d83a2c0f4",
    "card_choose_heads": "c8c5ed0bc93df02541ae15bae8d447f1765f7d42e24bbb534d2e8fdb8921c1e0",
    "card_choose_tails": "2837f1be3631c1f34f567ef6e1a2de9aca4dcb2ea34e8ad42b1029f583f055a7",
    "card_call": "838438ee0b92c5f9460cb3e88d1ec6385bcd33d0734fd1ec26ab4350274cc54d",
    "card_defend": "2adaaada6c6f5b8f3a03b84c3bcf4a1a075dda509413115a11ea64fa511da65f",
    "card_north": "47f63462d4018ddb9ee19164165d071f2ad1d6451d91d8d6c4d555a4141be2a9",
    "card_south": "3a708e3e4e3bddfbf4b0ae1dc5b836a9bff86bc87508c384facd1cf51df4f882",
    "texts": "67513c61606f145672605514a49144441354c6119baabf56f835b48521364f9f",
    "club_colour": "ddd9400c2410c2eb85ab038afbcd14ce53eab81f9f722902379334791179ec66",
    "club_colour_rule": "524c60f25a99af2361292ba77bcfb87d6f93e7a158349754ac94770e5c226b44",
    "narrower": "26782d7417aa082661b858beffc0252caa37f31bf7c310cb09f56d108b57f8ba",
    "sources_1": "c78ea37788164ccc6b41203356d82b7fe79d5aa7b45be3d83b5b1c786e8d442b",
    "sources_3": "c78ea37788164ccc6b41203356d82b7fe79d5aa7b45be3d83b5b1c786e8d442b",
    "sources_5": "c78ea37788164ccc6b41203356d82b7fe79d5aa7b45be3d83b5b1c786e8d442b",
    "sources_6": "c78ea37788164ccc6b41203356d82b7fe79d5aa7b45be3d83b5b1c786e8d442b",
    "sources_14": "c78ea37788164ccc6b41203356d82b7fe79d5aa7b45be3d83b5b1c786e8d442b",
    "table_cells": "6d20cbf4d7d2f400836c09a50d05fb8f53e36527b59d260fd3edf6cb65918574",
    "table_field": "8b26c6414a941d1192937c0898c2df168a178505049767911723c171c995dddf",
    "table_word": "ccb34d2042517bcf88d9c233fe50f467c5a64c5bcbfb4256a42c71dca61c6cb4",
    "table_font": "6b3abe7b30d64eef0441e29f68b0eabf17526b476fa2495d67f1a901e3e73ec5",
    "no_table_1": "67abdd721024f0ff4e0b3f4c2fc13bc5bad42d0b7851d456d88d203d15aaa450",
    "no_table_3": "67abdd721024f0ff4e0b3f4c2fc13bc5bad42d0b7851d456d88d203d15aaa450",
    "no_table_5": "67abdd721024f0ff4e0b3f4c2fc13bc5bad42d0b7851d456d88d203d15aaa450",
    "no_table_6": "67abdd721024f0ff4e0b3f4c2fc13bc5bad42d0b7851d456d88d203d15aaa450",
    "no_table_14": "67abdd721024f0ff4e0b3f4c2fc13bc5bad42d0b7851d456d88d203d15aaa450",
    "quarter_source": "b04050f220ce13983c1420033a008ecfd3dd50638ba594ebc32bc07be296e2da",
    "position_number": "ec928da393bbd2f0aa41635940eaf7067a2b707e4e33dd8aca91b84ec002ed00",
    "player_pace": "3490215e3a36333726606ef0303bf8a549f5d4e175497da9a49de20425691cd5",
    "team_pace": "4c1bde30d3d315e3e91dd779effb4c36340a5949c837e13072a8808c843f9133",
    "teammates_pace": "3490215e3a36333726606ef0303bf8a549f5d4e175497da9a49de20425691cd5",
    "opponents_pace": "3490215e3a36333726606ef0303bf8a549f5d4e175497da9a49de20425691cd5",
    "quarter_pace": "e74125e44e9343a83c86395ec81731b98f9aefbe35b61529fe730de3c82a8aab",
    "split_pace": "e74125e44e9343a83c86395ec81731b98f9aefbe35b61529fe730de3c82a8aab",
    "matchup_pace": "e74125e44e9343a83c86395ec81731b98f9aefbe35b61529fe730de3c82a8aab",
    "title_pace": "e74125e44e9343a83c86395ec81731b98f9aefbe35b61529fe730de3c82a8aab",
    "card_pace": "3490215e3a36333726606ef0303bf8a549f5d4e175497da9a49de20425691cd5",
    "board_pace": "e74125e44e9343a83c86395ec81731b98f9aefbe35b61529fe730de3c82a8aab",
    "table_pace": "e74125e44e9343a83c86395ec81731b98f9aefbe35b61529fe730de3c82a8aab",
    "hero_pace": "e74125e44e9343a83c86395ec81731b98f9aefbe35b61529fe730de3c82a8aab",
    "player_line_pace": "e74125e44e9343a83c86395ec81731b98f9aefbe35b61529fe730de3c82a8aab",
    "show_pace": "5374cb397639078d5676da5a40605847ff82fc6cd618e2e66b4e92be96fa1f99",
    "show_pace_again": "ea60fc90ef3887d617e63fce13fae9ba1cce0b382a348c865830df26979e5309",
    "best_not_empty": "173c093d57da014e0a94224d45afe0c3acd2d81942e5370fca1559cbeeece74c",
    "sack_yards": "3d0849b10463217b903db39adf43474cc6a590cd2612b90f98232d5f5afdeb04",
    "club_sack_yards": "2ea9ab6ccf7c93a9575da66f0b0fac8eeb285bec7174af4925fb2648c424ca62",
    "show_end": "9e7b4a6122f4fcc6967a66ddf1a00c9c170f4558b084776634cd7ca99d607c35",
    "ground_camera": "5d08a83344506cd597e16db797d0e54a6b29a2591a9440f261af11ed57eabd82",
    "best_camera": "9a9050f42a9bae70d9b70ce46c55c880403fe0c701e9ba8d3ae238956f7bf954",
    "flash_camera": "553c9e4cbb0829c2590f3bc8450f5cc8c63d50585d036c4cbc7afab4641e8c72",
    "table_whole": "df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119",
    "hero_whole": "df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119",
    "photo_card_whole": "df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119",
    "player_alone": "df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119",
    "teammates_alone": "df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119",
    "opponents_alone": "df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119",
    "details_pace": "e74125e44e9343a83c86395ec81731b98f9aefbe35b61529fe730de3c82a8aab",
    "clip_pace": "e74125e44e9343a83c86395ec81731b98f9aefbe35b61529fe730de3c82a8aab",
    "photo_card_pace": "e74125e44e9343a83c86395ec81731b98f9aefbe35b61529fe730de3c82a8aab",
    "standings_pace": "7ec12c9157b8e373cec87a3386c291e75e5ff9e60e875b685ca1f424968d8833",
    "race_pace": "7ec12c9157b8e373cec87a3386c291e75e5ff9e60e875b685ca1f424968d8833",
    "duo_pace": "e74125e44e9343a83c86395ec81731b98f9aefbe35b61529fe730de3c82a8aab",
    "weather_pace": "e74125e44e9343a83c86395ec81731b98f9aefbe35b61529fe730de3c82a8aab",
    "camera_pace": "e74125e44e9343a83c86395ec81731b98f9aefbe35b61529fe730de3c82a8aab",
    "injuries_pace": "7ec12c9157b8e373cec87a3386c291e75e5ff9e60e875b685ca1f424968d8833",
    "injury_list_pace": "7ec12c9157b8e373cec87a3386c291e75e5ff9e60e875b685ca1f424968d8833",
    "possessions_pace": "7ec12c9157b8e373cec87a3386c291e75e5ff9e60e875b685ca1f424968d8833",
    "chart_pace": "e74125e44e9343a83c86395ec81731b98f9aefbe35b61529fe730de3c82a8aab",
    "quarter_alone": "df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119",
    "split_alone": "df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119",
    "board_alone": "df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119",
    "table_alone": "df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119",
    "player_line_alone": "df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119",
}


POPUPS, POPUP_BYTES = 0xAAD180, 0x6C                         # the game's table of pop-ups
MOVING = {"player": 1, "team": 3, "teammates": 5, "opponents": 6, "quarter": 7, "split": 8, "matchup": 9, "title": 13, "card": 14,
          "board": 15, "table": 27, "hero": 28, "player_line": 29,
          "details": 2, "clip": 12, "photo_card": 22, "possessions": 23, "chart": 26,
          "standings": 17, "injuries": 20, "injury_list": 21, "race": 18, "duo": 25, "weather": 11, "camera": 19}
ALONE = ("player", "teammates", "opponents", "quarter", "split", "board", "table", "player_line")      # the scorebar hides while one of these is up
FIRST_SHOWN = 0x8ABD0                                        # the first pop-up on screen, or 0
END_ALL = 0x8A480                                            # removes every pop-up at once
CLOCK_ROW = 37                                               # of the text source table 0x50D268
FIELD_ROW, FIELD_WORD = 30, 0xE85F24                         # "alpha_trans" of the materials 0x50D650, which no scene has


def _show_pace(at):
    """The halftime show holds the clock of the pop-up on screen at 4 seconds, every frame, in two of its steps
    (``0xD9DBB``, ``0xD9DE9``).  One that is on its way out would never get there: it stayed up to the show's end.
    So only the clock of a pop-up that stays is held.  The game asked twice for the same pop-up; that is the room."""
    code = Code(at).call(FIRST_SHOWN).raw("91").jump("e3", "none").raw("83790c00").jump("75", "none")
    return code.imm("c781000f0000", 0x40800000).label("none").finish(24)


MARK_AT, SHIELD_AT = 0x1BD8EA, 0x25E09B                      # behind the sentence's plate (nfl2k5_espn_panels) and behind the toss


def _mark_code():
    """The layer named with a P, for which the texts have no room: the club's mark as large as its picture allows, or the shield of the booth."""
    def near(op, at, target):
        return op + struct.pack("<i", target - (at + len(op) + 4))
    mark = bytes.fromhex("31c0")                                                                  # the first club, 0 when the booth speaks
    mark += near(b"\xe8", MARK_AT + len(mark), 0x1C04A0)
    # 0xB30864 home, 0xB30A58 away: only the club's first uniform (0xE60210, 0xE60214) has the mark that was measured
    mark += bytes.fromhex("89c2 83e204 f7da 83ba1402e60000 7402 31c0 8b542404")
    mark += near(b"\xe8", MARK_AT + len(mark), 0x117512)                                          # its size (tools/message_cards)
    mark += bytes.fromhex("31d2 83b9180f000003")                                                  # +0xF18 = 3: the booth
    mark += near(b"\x0f\x85", MARK_AT + len(mark), 0x1C0F20)                                      # the game's own for team1logo
    mark += near(b"\xe9", MARK_AT + len(mark), SHIELD_AT)
    shield = bytes.fromhex("8b442404 836008fe ba0c60e800")                                        # nflshield1's name, see nfl2k5_shield_everywhere
    shield += near(b"\xe9", SHIELD_AT + len(shield), 0x1C0E80)                                    # the game's own: finds the picture
    return mark, shield


#: movzx, movsx eax, word [eax + 6]; nfl2k5_my_career_mode knows the place, it lies in one of the stretches that owner watches
SACK_YARDS_VA, SACK_YARDS_RETAIL, SACK_YARDS_SIGNED = 0x24EFE8, bytes.fromhex("0fb74006"), bytes.fromhex("0fbf4006")


def program():
    """name -> (address, SHA-256 of the retail bytes, replacement)."""
    words = _addresses()
    penalty, squeeze, quarter = _penalty(words)
    toss, value = _toss()
    shield = _mark_code()[1]
    free = toss[SHIELD_AT - 0x25DFE0:]
    require(set(free) == {0x90} and len(shield) <= len(free), "the shield has no room behind the toss")
    toss = toss[:SHIELD_AT - 0x25DFE0] + shield.ljust(len(free), b"\x90")
    double, better = _double(words, value)
    question, lead, field = _question(words, better)
    texts, sources = _texts(field)
    # rows 67 to 77 of the text sources: columns 4 and 5 of the first five rows ask ``lead``
    cells = b"".join(struct.pack("<3I", CELLS[row][column] if row < 5 else 0xE9E9FC55, lead if row < 5 else 0x1C0CD0,
                                 row | column << 16) for column in (4, 5) for row in range(6))
    # no table has a sixth group: its last two cells give the two players' lines, see LINE_CODE
    cells = cells[:5 * 12] + struct.pack("<3I", OWN_LINE[0], LINE_VA, 1) + cells[6 * 12:11 * 12]
    table = b"".join(_utf16(text, 2 * len(text) + 2) for text in STRINGS)
    places = {
        "card_penalty": (0x118353, penalty),
        "card_double": (0x1185F0, double),
        "card_question": (0x118107, question),
        # "at PHI 27": the scorebar counts yards in the offense's direction, ceil(yards + 49.9); this line rounded to the
        # nearest yard and could name another one. 0.4 yard (36.576, in the game's own table) makes both the same: the
        # original wrote and read the direction once more here, that room takes the one more instruction.
        "card_spot": (0x117F87, bytes.fromhex("d9442418d84c240cd8054ca15000d95c24186690")),
        "card_toss": (0x25DFE0, toss),
        "card_toss_question": (0x25E0DD, _toss_question()),
        "card_words": (WORDS, table.ljust(DOUBLE - WORDS, b"\0") + _utf16("%s %s", 30)),
        # headlines carry no full stop
        "card_heads_or_tails": (0xE8B604, _utf16("It is %s", 20)),
        "card_kick": (0xE8B618, _utf16("%s will kick", 28)),
        "card_receive": (0xE8B634, _utf16("%s will receive", 34)),
        "card_choose_heads": (0xE8B674, _utf16("%s choose heads", 34)),
        "card_choose_tails": (0xE8B698, _utf16("%s choose tails", 34)),
        "card_call": (0xE8B6BC, _utf16("%s call it", 24)),
        "card_defend": (0xE8B4CC, _utf16("%s will defend", 32)),
        "card_north": (0xE8B3FC, _utf16("%s defend north goal", 60)),
        "card_south": (0xE8B450, _utf16("%s defend south goal", 60)),
        "texts": (TEXT_AT, texts),
        "club_colour": (0x1C1060, _club_colour()),
        "club_colour_rule": (0x1C0DE0, b"\xe9" + struct.pack("<i", 0x1C1060 - 0x1C0DE5)),
        "narrower": (0x15116C, struct.pack("<i", squeeze - 0x151170)),
        **{f"sources_{row}": (POPUPS + POPUP_BYTES * row + 0x30, struct.pack("<I", sources)) for row in OWN_ROWS},
        "table_cells": (0x50D268 + 12 * 67, cells),
        "table_line": (0x50D268 + 12 * 78, struct.pack("<3I", OWN_LINE[1], LINE_VA, 2)),
        "table_field": (0x50D650 + 12 * FIELD_ROW, struct.pack("<3I", FIELD_WORD, TEXT_AT + LAYER_AT, 0)),
        "table_word": (FIELD_WORD, _utf16("best", 24)),
        "table_font": (0x1BEF94, bytes.fromhex("b102")),              # the game's own stat tables: condensed letters; ECX is 0 there
        # the game draws no table of its own over the kinds that show the numbers themselves
        **{f"no_table_{row}": (POPUPS + POPUP_BYTES * row + 0x24, bytes(4)) for row in OWN_ROWS},
        "quarter_source": (0x50D268 + 12 * CLOCK_ROW + 4, struct.pack("<I", quarter)),
        "position_number": (0x1C0A50, _position(words)),
        # when a pop-up comes and goes (start, length, start of its end, length): the pace of its one track
        **{f"{name}_pace": (POPUPS + POPUP_BYTES * row + 0x48, struct.pack("<4f", 0.0, QUICK, LEAVES, QUICK)) for name, row in MOVING.items()},
        "show_pace": (0xD9DBB, _show_pace(0xD9DBB)),
        "show_pace_again": (0xD9DE9, _show_pace(0xD9DE9)),
        # "Field Goals Today" with nobody below it: a kind counts as shown only when somebody stands first in it, else the
        # show goes on to the next one at once, as it does for a kind it has no numbers for (0x25BE60)
        "best_not_empty": (0x25BE22, bytes.fromhex("8b44241c90")),
        # the standings of a division (0x260200) count every finished game of the regular season, this week's too, as the ticker and
        # the playoff race do. The original counted the weeks before the present one, though it sorts the clubs by today's record,
        # and in January the playoff games with them. The season's 17 or 18 weeks stand in one byte; EAX is a small number there.
        "standings_begin": (0x260308, bytes.fromhex("31c0409090")),             # xor eax, eax; inc eax: there is a first week
        "standings_weeks": (0x2603F1, bytes.fromhex("a0c4515100")),             # mov al, [0x5151C4]
        # a quarterback brought down past the line of scrimmage can still be booked as a sack: its yards are below zero then. Every other
        # number of the game's list (0xA8A510) is read with its sign, only these two, a player's and a club's sack yards, were not:
        # "65,535 SACK YDS". The season keeps its yards with a sign and was right.
        "sack_yards": (SACK_YARDS_VA, SACK_YARDS_SIGNED),
        "club_sack_yards": (0xC9471, bytes.fromhex("0fbf817e010000")),          # the same of [ecx + 0x17E]
        # the halftime show ends: its pop-ups go at once, as the title card does (0x125D01), not over a black screen
        "show_end": (0xDA491, Code(0xDA491).call(END_ALL).finish(5)),
        **{name: (at, _show_camera(at, way)) for name, (at, way) in SHOW_CAMERAS.items()},
        **{f"{name}_whole": (POPUPS + POPUP_BYTES * row + 0x3C, struct.pack("<I", WHOLE_LIST)) for name, row in WHOLE_ROWS.items()},
        **{f"{name}_alone": (POPUPS + POPUP_BYTES * MOVING[name] + 0x18, struct.pack("<I", 1)) for name in ALONE},
    }
    return {name: (address, RETAIL[name], new) for name, (address, new) in places.items()}
