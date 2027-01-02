#!/usr/bin/env python3
"""b82 numbers: the Titans' 2026 numerals 0 1 2 4 6 7 8 9 (28H0 home, 28A0 road), drawn by code from their measured shapes.

    titans_digits.py BEFORE_ART_PACKAGES OUT_FOLDER    the game's textures, OUT_FOLDER/<kit>/digit_jersey_<n>.png and digit_arm_<n>.png
                                                       (the shoulder numbers), for tools/b81_uniforms/pack_final.py --replace
    titans_digits.py --vector OUT_FOLDER               the exact shapes: titans_<n>_<road|home>.svg and a 1024 px .png of each

No font file of the 2026 Titans numerals exists (custom, trademarked lettering, not released). The shapes were solved on
01/01/2027 from flat shop pictures (method, sources and proofs: hotfix-1230/NUMBERS.md sections 5 and 8, numbers/titans_final/); approved
on 01/02/2027. NFL Shop shows No. 77, Nike No. 14, 20, 98 and 1 on one picture of a shirt, and the club publishes the flat 2 and 6
(tennesseetitans.com/brand/wallpaper), so the bend of the shirt is known and was taken out; every digit then fits its picture to 0.2 px of
580 and falls on one grid: a stroke, a terminal, a cut corner and a border for all. The 6 is the 9 turned round. This season's field photos
show the same 7 and the same border. No flat picture of a 3 or a 5 was found: those two stay as they are in the kit.

A shape is the coloured inside in the units of the club's flat numerals (height 662.2, stroke 119.7). The red border runs round it with one
thickness and sharp, mitred corners: BORDER of the whole height. Widths with it, in heights: 1 0.421, 4 0.620, 7 0.623, the others 0.597.

The textures: the real proportions at the kit's rows, with its fill and border colours, its soft edge and the border thickness of its
digits (KIT_BORDER: a little more than the real one).
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

HEIGHT, STROKE, TERMINAL = 662.2, 119.7, 175.0      # the inside's height, a stroke, how far a terminal hangs
WIDE, CUT = 380.0, 85.3                             # the round digits' width, a cut corner
FOOT_TOP = HEIGHT - STROKE
BAR_TOP, BAR_BOTTOM = FOOT_TOP / 2, FOOT_TOP / 2 + STROKE      # the middle bar
IN, OUT = STROKE, WIDE - STROKE                     # the counters' sides
NOTCH = 42.6                                        # the 8's side notches: as deep as half as high


def _turned(shape):
    return tuple(tuple((WIDE - x, HEIGHT - y) for x, y in part) for part in shape)


_COUNTER = lambda top, bottom: ((IN, bottom), (OUT, bottom), (OUT, top), (IN, top))
_NINE = (((CUT, 0), (WIDE - CUT, 0), (WIDE, CUT), (WIDE, HEIGHT - CUT), (WIDE - CUT, HEIGHT), (CUT, HEIGHT), (0, HEIGHT - CUT), (0, HEIGHT - TERMINAL),
          (IN, HEIGHT - TERMINAL), (IN, FOOT_TOP), (OUT, FOOT_TOP), (OUT, BAR_BOTTOM), (CUT, BAR_BOTTOM), (0, BAR_BOTTOM - CUT), (0, CUT)), _COUNTER(STROKE, BAR_TOP))
#: digit -> its contours: the outside clockwise from the top left, then the holes the other way round
SHAPES = {
    0: (((CUT, 0), (WIDE - CUT, 0), (WIDE, CUT), (WIDE, HEIGHT - CUT), (WIDE - CUT, HEIGHT), (CUT, HEIGHT), (0, HEIGHT - CUT), (0, CUT)), _COUNTER(STROKE, FOOT_TOP)),
    1: (((69.5, 0), (188.4, 0), (188.4, FOOT_TOP), (257.5, FOOT_TOP), (257.5, HEIGHT), (0, HEIGHT), (0, FOOT_TOP), (69.5, FOOT_TOP), (69.5, 167.0), (0, 167.0), (0, 85.3)),),
    2: (((CUT, 0), (WIDE - CUT, 0), (WIDE, CUT), (WIDE, BAR_BOTTOM - CUT), (WIDE - CUT, BAR_BOTTOM), (IN, BAR_BOTTOM), (IN, FOOT_TOP), (OUT, FOOT_TOP),
         (OUT, HEIGHT - TERMINAL + 2.6), (WIDE, HEIGHT - TERMINAL + 2.6), (WIDE, HEIGHT), (0, HEIGHT), (0, BAR_TOP + CUT), (CUT, BAR_TOP), (OUT, BAR_TOP),
         (OUT, STROKE), (IN, STROKE), (IN, TERMINAL), (0, TERMINAL), (0, CUT)),),
    4: (((225.4, 0), (345.9, 0), (345.9, 356.6), (396.7, 356.6), (396.7, 465.5), (345.9, 465.5), (345.9, FOOT_TOP), (396.7, FOOT_TOP), (396.7, HEIGHT),
         (176.5, HEIGHT), (176.5, FOOT_TOP), (233.2, FOOT_TOP), (233.2, 465.5), (0, 465.5), (0, 332.5)), ((115.5, 355.2), (233.2, 355.2), (233.2, 176.0))),
    6: _turned(_NINE),
    7: (((0, 0), (398.4, 0), (398.4, 189.5), (206.4, FOOT_TOP), (270.0, FOOT_TOP), (270.0, HEIGHT), (24.5, HEIGHT), (24.5, FOOT_TOP), (78.2, FOOT_TOP),
         (398.4 - STROKE, TERMINAL), (398.4 - STROKE, STROKE), (STROKE, STROKE), (STROKE, TERMINAL), (0, TERMINAL)),),
    8: (((CUT, 0), (WIDE - CUT, 0), (WIDE, CUT), (WIDE, HEIGHT / 2 - NOTCH), (WIDE - NOTCH, HEIGHT / 2), (WIDE, HEIGHT / 2 + NOTCH), (WIDE, HEIGHT - CUT),
         (WIDE - CUT, HEIGHT), (CUT, HEIGHT), (0, HEIGHT - CUT), (0, HEIGHT / 2 + NOTCH), (NOTCH, HEIGHT / 2), (0, HEIGHT / 2 - NOTCH), (0, CUT)),
        _COUNTER(STROKE, BAR_TOP), _COUNTER(BAR_BOTTOM, FOOT_TOP)),
    9: _NINE,
}
BORDER = 0.0264                                     # the red border over the whole height, shop and field
KIT_BORDER = {64: 1.85, 32: 1.25}                   # texels: the border of the kit's digits (28A0 and 28H0, straight sides, mean)
COLOURS = {"road": ((68, 149, 210), (213, 10, 10)), "home": ((255, 255, 255), (213, 10, 10))}     # the kits' own (fill, border)


def move(points, by):
    """A contour (y down; the outside clockwise, a hole the other way) with every side moved away from the inside by ``by``, corners mitred."""
    p = np.asarray(points, float); q = np.roll(p, -1, 0); d = (q - p) / np.linalg.norm(q - p, axis=1)[:, None]
    n = np.c_[d[:, 1], -d[:, 0]]
    return np.array([np.linalg.solve(np.array([n[i - 1], n[i]]), [n[i - 1] @ p[i] + by, n[i] @ p[i] + by]) for i in range(len(p))])


def outline(digit, border=BORDER):
    """([outer edges], [inner edges]) of a digit with a height of 1, the outer top left corner of its box at 0, 0: one pair a contour."""
    b = border * HEIGHT / (1 - 2 * border); full = HEIGHT + 2 * b
    return [(move(c, b) + b) / full for c in SHAPES[digit]], [(np.asarray(c, float) + b) / full for c in SHAPES[digit]]


def colours(zero):
    """(fill, border) RGB of a kit's 0: the most used opaque colour, and the border's (most used one far from it)."""
    a = zero[zero[..., 3] == 255][:, :3].astype(int)
    c, n = np.unique(a, axis=0, return_counts=True); fill = c[n.argmax()]
    far = [(cc, nn) for cc, nn in zip(c, n) if np.abs(cc - fill).max() > 80]
    return tuple(int(v) for v in fill), tuple(int(v) for v in max(far, key=lambda t: t[1])[0])


def cover(contours, size, sub):
    """The share of every texel of a ``size`` square inside the contours (holes left out): exact along each of ``sub`` lines a row."""
    out = np.zeros((size, size)); left = np.arange(size); ends = [(a, b) for points in contours for a, b in zip(points, np.roll(points, -1, 0))]
    for k in range(size * sub):
        y = (k + 0.5) / sub
        xs = sorted(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in ends if (a[1] <= y) != (b[1] <= y))
        for x0, x1 in zip(xs[::2], xs[1::2]):
            out[k // sub] += np.clip(x1 - left, 0, 1) - np.clip(x0 - left, 0, 1)
    return out / sub


def draw(digit, size, top, bottom, fill, border, thickness=None, sub=64):
    """A digit in a ``size`` square, rows ``top`` to ``bottom`` - 1, centred; its outer edge at the real proportions."""
    h = bottom - top; outer = [c * h for c in outline(digit)[0]]; shift = np.array([(size - outer[0][:, 0].max()) / 2, top])
    outer = [c + shift for c in outer]; inner = [move(c, -(KIT_BORDER[size] if thickness is None else thickness)) for c in outer]
    cov, fin = cover(outer, size, sub), cover(inner, size, sub)
    t = np.minimum(fin / np.maximum(cov, 1e-9), 1)[..., None]
    rgb = t * np.array(fill) + (1 - t) * np.array(border)
    out = np.zeros((size, size, 4), np.uint8)
    out[..., :3] = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(cov * 255 + 0.5, 0, 255).astype(np.uint8)
    out[:top, :, 3] = 0; out[bottom:, :, 3] = 0               # the rows outside the kit's digit height stay clear
    out[out[..., 3] == 0, :3] = border                      # the kit's transparent texels carry the border colour
    return out


def svg(digit, fill, border, note):
    """The exact shape, 1000 units high: the border as the outer outline, the inside on top, sharp corners, holes by the even-odd rule."""
    outer, inner = ([c * 1000 for c in edges] for edges in outline(digit))
    path = lambda cs: " ".join("M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in c) + " Z" for c in cs)
    hexed = lambda c: "#%02x%02x%02x" % tuple(c)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {outer[0][:, 0].max():.2f} 1000">\n  <title>Tennessee Titans 2026 numeral {digit}, {note}</title>\n'
            f'  <path id="border" fill-rule="evenodd" fill="{hexed(border)}" d="{path(outer)}"/>\n  <path id="inside" fill-rule="evenodd" fill="{hexed(fill)}" d="{path(inner)}"/>\n</svg>\n')


def vector(out):
    """The SVGs and the 1024 px pictures (the 64 texel texture's layout times 16, the real border), road and home."""
    out.mkdir(parents=True, exist_ok=True)
    for name, (fill, border) in COLOURS.items():
        for digit in SHAPES:
            (out / f"titans_{digit}_{name}.svg").write_text(svg(digit, fill, border, f"{name} jersey"), encoding="utf-8")
            Image.fromarray(draw(digit, 1024, 16, 1008, fill, border, BORDER * 992, 8), "RGBA").save(out / f"titans_{digit}_{name}_1024.png")
        print(name, "fill", fill, "border", border)


def textures(packages, out):
    import nfl_txtr as T
    from mod_editor.core import nfl2k5_uniform_art_2026 as U
    for kit in ("28H0", "28A0"):
        pkg = (packages / f"{kit}.IFF").read_bytes(); cs = T.parse_chunks(pkg)
        d = U.document(); sheet = U.load_sheet(kit, d["sheets"].get(kit)); (out / kit).mkdir(parents=True, exist_ok=True)
        for part in ("digit_jersey", "digit_arm"):                # chest and back, and the shoulder (TV) numbers: the same numerals
            # the kit's 5 (not redrawn) tells the colours and the rows
            i, name = U.PARTS[f"{part}_5"]; row = d["kits"][kit][f"{part}_5"]; old = U.picture(T.decode_chunk(pkg, cs[i])[0], cs[i], name)
            five = U.unpack_picture(old, row.get("recolour"), U._paint(sheet, row, old.shape)); rows = np.nonzero((five[..., 3] >= 128).any(1))[0]
            fill, border = colours(five)
            for digit in SHAPES:
                Image.fromarray(draw(digit, five.shape[1], int(rows.min()), int(rows.max()) + 1, fill, border), "RGBA").save(out / kit / f"{part}_{digit}.png")
            print(kit, part, five.shape, "fill", fill, "border", border, "rows", rows.min(), rows.max())


if __name__ == "__main__":
    if sys.argv[1] == "--vector": vector(Path(sys.argv[2]))
    else: textures(Path(sys.argv[1]), Path(sys.argv[2]))
