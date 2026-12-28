"""The weekly show's cards are scene files, the menus are drawn by tools/menu_look/core.c. Both have to be one look:
every number of the glass, its rim and glow, the holder and the capsule is read out of the core's source and held against
what the show's functions really put into a scene."""
import os
from pathlib import Path
import re
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_sportscenter_look as look  # noqa: E402

CORE = Path(os.getenv("MENU_LOOK_CORE", ROOT / "tools/menu_look/core.c"))
LEVELS, STRENGTH = 7, .06              # of 255, of 1: not to be told apart by eye


@pytest.fixture(scope="module")
def core():
    if not CORE.exists():
        pytest.skip("the menus' core is not in this tree (MENU_LOOK_CORE)")
    return CORE.read_text()


def part(core, name):
    found = re.search(r"^(?:static )?void %s\([^;{]*\) \{.*?^\}" % name, core, re.M | re.S)
    assert found, name
    return found.group(0)


def argb(word):
    v = int(word, 16)
    return (v >> 16 & 255, v >> 8 & 255, v & 255), (v >> 24) / 255


class Paper:
    """Stands in for a scene and only notes the points: (layer, x, y, colour, strength)."""
    def __init__(self):
        self.points = []

    x = y = staticmethod(lambda v: v)

    def tone(self, _layer, colour):
        return tuple(colour)

    def corner(self, x, y, _z, colour, alpha=1.0):
        return x, y, tuple(colour), alpha

    def strip(self, layer, points):
        self.points += [(layer, *p) for p in points]

    def shade(self, layer, *rest):
        self.points.append((layer, "shade", rest))


def near(got, want):
    (a, s), (b, t) = got, want
    return all(abs(x - y) <= LEVELS for x, y in zip(a, b)) and abs(s - t) <= STRENGTH


def test_glass(core):
    radius, top, bottom = (re.search(r"\bbody\(x0, y0, x1, y1, (\d+),", part(core, "pane"))[1],
                           *re.search(r"^void glass\(.*left, right, (0x\w+), (0x\w+)\);", core, re.M).groups())
    at = Paper()
    look.glass(at, 100, 100, 700, 300)
    points = [p for p in at.points if p[0] == "glass"]
    assert near(points[0][3:], argb(top)) and near(points[-1][3:], argb(bottom))
    assert min(p[1] for p in points if p[2] == 100) == 100 + int(radius)


def test_rim(core):
    top, bottom = re.search(r"U c = q < 2 \? (0x\w+) : (0x\w+)", part(core, "rim")).groups()
    at = Paper()
    look.glass(at, 100, 100, 700, 300)
    points = [p for p in at.points if p[0] == "edges"]
    assert near(next(p for p in points if p[2] == 100)[3:], argb(top)) and near(next(p for p in points if p[2] == 300)[3:], argb(bottom))
    assert {round(abs(a[2] - b[2])) for a, b in zip(points[::2], points[1::2]) if a[1] == b[1]} == {2}


def test_reach_of_the_glow(core):
    source = part(core, "pane")
    high, wide = (float(re.search(p, source).group(1)) for p in (r"\(y1 - y0\) \* ([\d.]+)f", r"w \* ([\d.]+)f"))
    for box in ((100, 100, 700, 300), (100, 100, 1600, 200)):
        at, ends = Paper(), []
        keep = look.glow
        look.glow = lambda _at, _layer, edge, end, *_rest: ends.append((edge, end))
        try:
            look.glass(at, *box, left="glow_l", right="glow_r")
        finally:
            look.glow = keep
        x0, y0, x1, y1 = box
        reach = min((y1 - y0) * high, (x1 - x0) * wide)
        assert ends == [(x0 + 2, pytest.approx(x0 + reach)), (x1 - 2, pytest.approx(x1 - reach))]


def test_strength_of_the_glow(core):
    source = part(core, "glow")
    half, low = (float(v) for v in re.findall(r"\* \.?([\d.]+)f", source.replace("* .", "* 0.")))
    words = [int(v, 16) / 255 for v in re.findall(r"clear\(\w+, (0x\w+)\)", source)[:3]]
    seen = {}
    keep = look.shine
    look.shine = lambda _at, _layer, edge, end, _top, _foot, _z, _colour, a, b, dark: seen.update(end=end, a=a, b=b, dark=dark)
    at = Paper()
    try:
        look.glow(at, "glow_l", 0, 100, 0, 100, 0)
    finally:
        look.shine = keep
    assert seen["end"] == pytest.approx(100 * half) and abs(seen["a"] - words[0]) <= STRENGTH and abs(seen["b"] - words[1]) <= STRENGTH
    dark = 1 - int(re.search(r"mix\(c, 0xff000000, (\d+)\)", source).group(1)) / 256
    assert abs(seen["dark"][0] / 255 - dark) <= STRENGTH
    _layer, _kind, rest = at.points[-1]
    assert rest[1] == pytest.approx(100 * low) and abs(rest[5][3] - words[2]) <= STRENGTH


def test_holder(core):
    shape = [(int(a), int(b) / 100) for a, b in re.findall(r"\{(-?\d+), (\d+)\}", part(core, "holder_in"))]
    assert len(shape) == 6
    at = Paper()
    look.holder(at, "plate", 500, 100, 200, 50)
    edge = [p for p in at.points if p[0] == "edges"]
    assert [(p[1] - 600, pytest.approx((p[2] - 100) / 50)) for p in edge[1::2]] == [(a, pytest.approx(b)) for a, b in shape]
    face = [p for p in at.points if p[0] == "plate"]
    assert [q[1] - p[1] for p, q in zip(face[1::2], edge[1::2])] == [2] * 6


def test_capsule(core):
    rows = re.findall(r"body\(.*?(0x\w+), (0x\w+)\);", part(core, "capsule"))
    at = Paper()
    look.capsule(at, 500, 100, 200, 50)
    assert len(rows) == 2 and len(at.points) == 40
    for k, (top, bottom) in enumerate(rows):
        points = at.points[20 * k:20 * k + 20]
        grow = 2 - 2 * k
        assert near(points[0][3:], argb(top)) and near(points[-1][3:], argb(bottom))
        assert (min(p[1] for p in points), max(p[2] for p in points)) == (pytest.approx(400 - grow), pytest.approx(125 + grow))
