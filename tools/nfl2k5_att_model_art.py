#!/usr/bin/env python3
"""Draw the AT&T Stadium model's art (job st2, 2026-09-25): deterministic, procedural, plain type only.

  python3 tools/nfl2k5_att_model_art.py OUT_DIR [--masters MASTER_DIR]

Every texture is drawn at 4x its game size and reduced (the 4x drawings are the 2K5 Edition pack's masters). Nothing is
generated with an image model, and no logo is drawn: the marks come from official files or a straight photo cut, given at
author time in ``--marks`` (b81), and the Ring of Honor's names are plain type (Roboto Condensed Bold, Apache 2.0). Tones are measured from the reference photos (Commons: "AT&T Stadium Inside (Dec
2025)", "AT&T Stadium 2022-08-24", "AT&T Stadium roof closed 2022-08-24", "ATT Stadium Roof Open", "Cowboys Stadium April
10 2010", "Cowboys stadium outside view"; the Cowboys' 2026 week 2 and preseason galleries): the navy and charcoal
seats, the navy field wall with its white stars, the translucent roof on its steel trusses, the black board, the blue
glass curtain wall and the white dome.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nfl2k5_highmark_model_art as base  # noqa: E402

SCALE = base.SCALE
rng, _blur, reduce, font, _text, _row = base.rng, base._blur, base.reduce, base.font, base._text, base._row
COWBOYS = dict(navy=(0, 34, 68), royal=(0, 53, 148), silver=(134, 147, 151), white=(255, 255, 255))


#: author-time folder with the official files and photo cuts (see the job's notes for each source); never in the repository
MARK_DIR = Path("marks_att")


def mark(name, height, colour=None):
    return base.mark(MARK_DIR / f"{name}.png", height, colour)


def put(im, m, box, frac=0.8):
    """Paste a mark centred in a box (left, top, right, bottom), at most ``frac`` of the box in both directions."""
    x0, y0, x1, y1 = box
    k = min((x1 - x0) * frac / m.width, (y1 - y0) * frac / m.height)
    m = m.resize((max(1, int(m.width * k)), max(1, int(m.height * k))), Image.LANCZOS)
    im.paste(m, (int((x0 + x1 - m.width) / 2), int((y0 + y1 - m.height) / 2)), m)


def wall_star(height):
    """The star as the walls carry it: the official file with its navy centre white (a white star in a navy line in a
    white outline; the 2026 broadcast frames)."""
    from scipy import ndimage
    a = np.asarray(base.mark(MARK_DIR / "star.png", height)).copy()
    dark = (a[..., 3] > 128) & (a[..., :3].astype(int).sum(-1) < 380)
    lab, _n = ndimage.label(dark)
    core = lab == lab[int(a.shape[0] * 0.55), a.shape[1] // 2]
    a[ndimage.binary_dilation(core, iterations=max(1, height // 130)), :3] = 236
    return Image.fromarray(a)


def outlined(m, px):
    """A mark with a white line round it, as it stands on a coloured board."""
    from PIL import ImageFilter
    o = Image.new("RGBA", (m.width + 2 * px, m.height + 2 * px), (0, 0, 0, 0))
    o.paste(m, (px, px), m)
    a = o.getchannel("A").filter(ImageFilter.MaxFilter(2 * px + 1))
    back = Image.new("RGBA", o.size, (255, 255, 255, 0))
    back.putalpha(a)
    back.alpha_composite(o)
    return back


def star(size, colour, border=None):
    """A plain five-point star (not a mark): points at radius 1, notches at 0.382."""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pts = []
    for k in range(10):
        r = (size / 2 - 1) * (1.0 if k % 2 == 0 else 0.382)
        a = -math.pi / 2 + k * math.pi / 5
        pts.append((size / 2 + r * math.cos(a), size / 2 + r * math.sin(a)))
    d.polygon(pts, fill=colour + (255,))
    return im


def seat(p_char, seed, size=(64, 128)):
    """One section per u repeat, 21 rows per v repeat (the retail convention), the aisle steps at u = 0. The seats are navy
    with charcoal scattered through them, more charcoal toward the back of each tier (the Dec 2025 and 2022 interiors)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (40, 42, 48))
    d = ImageDraw.Draw(im)
    r = rng(seed)
    rows = 21
    rh = H / rows
    pitch = SCALE * 5
    cols = W // pitch
    for k in range(rows):
        y0 = int(k * rh)
        d.rectangle([0, y0, W, y0 + int(rh * 0.16)], fill=(150, 150, 148))
        d.rectangle([0, y0 + int(rh * 0.16), W, y0 + int(rh * 0.30)], fill=(46, 48, 52))
        for c in range(cols):
            x = c * pitch
            basec = (54, 58, 66) if r.random() < p_char else (24, 40, 76)
            tone = int(r.integers(-6, 7))
            fill = tuple(int(np.clip(v + tone, 0, 255)) for v in basec)
            d.rectangle([x + SCALE, y0 + int(rh * 0.30), x + pitch - SCALE, y0 + int(rh * 0.94)], fill=fill)
    aisle = int(round(W * 0.16 / 2))
    for x0, x1 in ((0, aisle), (W - aisle, W)):
        d.rectangle([x0, 0, x1, H], fill=(160, 160, 158))
    for k in range(rows * 2):
        y = int(k * rh / 2)
        for x0, x1 in ((0, aisle), (W - aisle, W)):
            d.line([x0, y, x1, y], fill=(112, 112, 110), width=SCALE)
    return im


def deck(size=(64, 128)):
    """The Party Pass decks' floors: grey concrete with the railing line at each step's front."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (132, 132, 130))
    d = ImageDraw.Draw(im)
    rh = H / 21
    for k in range(21):
        y = int(k * rh)
        d.rectangle([0, y, W, y + SCALE], fill=(60, 62, 66))
    return im


def wall(size=(256, 32)):
    """The field wall and the band over the field suites: Cowboys navy with the white outlined star (2026 frames)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (22, 36, 66))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, int(H * 0.05)], fill=(120, 128, 142))
    m = wall_star(400)
    for k in range(4):
        put(im, m, (k * W // 4, int(H * 0.1), (k + 1) * W // 4, H), 0.62)
        d.line([k * W // 4, 0, k * W // 4, H], fill=(16, 26, 50), width=SCALE)
    return im


def ribbon(size=(512, 64)):
    """The LED lines, two bands a texture. Top, the line under the 200 level: the Blockchain.com sign on black (cut from a
    2026 broadcast frame). Bottom, the two lines over the suites: the star on navy, AT&T on its light blue and Bank of
    America on red (2026 frames; official files)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (22, 22, 26))
    h = H // 2
    for k in range(2):
        put(im, mark("blockchain", 300), (k * W // 2, 0, (k + 1) * W // 2, h), 0.86)
    d = ImageDraw.Draw(im)
    x = 0
    for w, bg, item, frac in ((0.16, (14, 36, 92), wall_star(400), 0.8), (0.34, (0, 158, 219), mark("att", 300, (255, 255, 255)), 0.8),
                              (0.16, (14, 36, 92), wall_star(400), 0.8), (0.34, (226, 26, 48), mark("bankofamerica", 300, (255, 255, 255)), 0.86)):
        x1 = x + int(W * w)
        d.rectangle([x, h, x1, H], fill=bg)
        put(im, item, (x, h, x1, H), frac)
        x = x1
    return im


def red_line(size=(512, 32)):
    """The end decks' red LED line: Bank of America, the star on navy in its middle, the Salvation Army shield (the December
    2025 photo and the 2026 frames; official files)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (214, 30, 44))
    d = ImageDraw.Draw(im)
    put(im, mark("bankofamerica", 300, (255, 255, 255)), (0, 0, int(W * 0.38), H), 0.8)
    d.rectangle([int(W * 0.38), 0, int(W * 0.62), H], fill=(14, 36, 92))
    put(im, wall_star(400), (int(W * 0.38), 0, int(W * 0.62), H), 0.8)
    m = outlined(mark("salvationarmy", 400), 16)
    for f in (0.70, 0.81, 0.92):
        put(im, m, (int(W * (f - 0.05)), 0, int(W * (f + 0.05)), H), 0.9)
    return im


def suite(size=(128, 32)):
    """The suites and clubs behind their open fronts: dark rooms with warm lamps, pale posts and the seat rail (the 2026
    frames)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (34, 31, 30))
    d = ImageDraw.Draw(im)
    r = rng(17)
    for k in range(4):
        x0, x1 = k * W // 4, (k + 1) * W // 4
        d.rectangle([x0 + W // 40, int(H * 0.16), x1 - W // 40, int(H * 0.62)], fill=(58, 48, 40))
        for _ in range(4):
            x = int(r.integers(x0 + W // 30, x1 - W // 20))
            tone = [(120, 122, 130), (196, 196, 200), (52, 70, 116)][int(r.integers(0, 3))]
            d.rectangle([x, int(H * 0.46), x + W // 64, int(H * 0.74)], fill=tone)
        d.rectangle([x0, 0, x0 + W // 50, H], fill=(128, 128, 128))
    d.rectangle([0, int(H * 0.74), W, H], fill=(26, 28, 34))
    d.rectangle([0, int(H * 0.72), W, int(H * 0.76)], fill=(150, 152, 156))
    d.rectangle([0, int(H * 0.08), W, int(H * 0.19)], fill=(250, 232, 190))
    d.rectangle([0, 0, W, int(H * 0.05)], fill=(96, 97, 100))
    return im


#: the ring of honour in reading order, one side each (24 members, none added since Jimmy Johnson in 2023). The first side
#: follows the December 2025 photo (White to Staubach stand there in this order); the second side's order is assumed.
HONOR = (("TEX SCHRAMM", "22 BOB HAYES", "54 RANDY WHITE", "20 MEL RENFRO", "54 CHUCK HOWLEY", "17 DON MEREDITH", "74 BOB LILLY",
          "43 DON PERKINS", "12 ROGER STAUBACH", "55 LEE ROY JORDAN", "TOM LANDRY", "33 TONY DORSETT"),
         ("43 CLIFF HARRIS", "70 RAYFIELD WRIGHT", "8 TROY AIKMAN", "88 MICHAEL IRVIN", "22 EMMITT SMITH", "88 DREW PEARSON",
          "94 CHARLES HALEY", "73 LARRY ALLEN", "28 DARREN WOODSON", "GIL BRANDT", "94 DEMARCUS WARE", "JIMMY JOHNSON"))
#: the rows of the sheet (the model's ATT.HONOR): pieces of (length on the band in metres, side, first name, names, where the
#: first name's middle hangs). A name every 13.57 m, as in the photo (about 14 m), the twelve in the middle of the side.
HONOR_STEP = 13.57
HONOR_ROWS = tuple(row for side in (0, 1) for row in (
    ((68.0, side, 0, 3, 68.0 - 2.5 * HONOR_STEP),), ((25.7, side, 0, 0, 0.0), (40.7, side, 3, 3, HONOR_STEP / 2)),
    ((68.0, side, 9, 3, HONOR_STEP / 2),), ((40.7, side, 6, 3, HONOR_STEP / 2), (25.7, side, 0, 0, 0.0))))


def honor(size=(512, 128)):
    """The ring of honour between the two LED lines: pale stone with every member once, all names in the same letters (the
    December 2025 photo; the years behind the names are too small for the sheet)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (186, 186, 184))
    row_h, cap = H / len(HONOR_ROWS), 0.62 / 1.2           # the band is 1.2 m high, the letters 0.62 m
    ruler = ImageDraw.Draw(im)
    big = font(200)
    box = ruler.textbbox((0, 0), "H", font=big)
    k = row_h * cap / (box[3] - box[1])                    # the same letter height for every name
    for r, pieces in enumerate(HONOR_ROWS):
        total, x = sum(p[0] for p in pieces), 0.0
        across = (W / total) / (row_h / 1.2)               # the sheet's metres are narrower along the band than up
        for length, side, first, n, start in pieces:
            for i in range(n):
                word = HONOR[side][first + i]
                w = ruler.textlength(word, font=big)
                t = Image.new("RGBA", (int(w) + 8, box[3] - box[1] + 8), (44, 46, 52, 0))
                ImageDraw.Draw(t).text((4, 4 - box[1]), word, font=big, fill=(44, 46, 52, 255))
                t = t.resize((max(1, round(t.width * k * across * 1.12)), max(1, round(t.height * k))), Image.LANCZOS)
                cx = (x + start + i * HONOR_STEP) / total * W
                im.paste(t, (round(cx - t.width / 2), round(row_h * (r + 0.5) - t.height / 2)), t)
            x += length
    return im


def canopy(size=(32, 32)):
    """The roof over the field-level suites: grey-blue panels (the photo from the end stand)."""
    im = Image.new("RGB", (size[0] * SCALE, size[1] * SCALE), (92, 98, 112))
    ImageDraw.Draw(im).line([0, 0, 0, size[1] * SCALE], fill=(70, 75, 88), width=SCALE)
    return im


def window(size=(128, 64)):
    """The windows over the upper deck: tall panes of daylight between broad dark piers, a few set darker."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (58, 62, 68))
    d = ImageDraw.Draw(im)
    x0, x1 = int(W * 0.10), W
    n = 9
    for k in range(n):
        a, b = x0 + (x1 - x0) * k // n, x0 + (x1 - x0) * (k + 1) // n
        d.rectangle([a + SCALE, int(H * 0.10), b - SCALE, int(H * 0.86)], fill=(214, 226, 230) if k % 4 else (190, 206, 212))
    d.rectangle([x0, int(H * 0.30), x1, int(H * 0.33)], fill=(120, 128, 134))
    return im


def board_under(size=(256, 64)):
    """The board from below: near-black panels with their seams, a pale frame line along both long edges (2026 frame)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (46, 48, 54))
    d = ImageDraw.Draw(im)
    for k in range(17):
        d.line([k * W // 16, 0, k * W // 16, H], fill=(28, 29, 33), width=SCALE * 2)
    for f in (0.0, 0.33, 0.67, 1.0):
        d.line([0, int(H * f), W, int(H * f)], fill=(28, 29, 33), width=SCALE * 2)
    for f in (0.06, 0.94):
        d.line([0, int(H * f), W, int(H * f)], fill=(96, 100, 108), width=SCALE)
    return im


def sign(name, size, bg=None, frac=0.94):
    """An official mark alone on its sign (clear round it when ``bg`` is None)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0) if bg is None else bg + (255,))
    put(im, mark(name, 500), (0, 0, W, H), frac)
    return im


def stadium_sign(size=(256, 32)):
    """AT&T STADIUM on the board and under the end decks: the lettering of the official stadium logo, in silver."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    put(im, mark("attstadium", 200, (214, 218, 224)), (0, 0, W, H), 0.98)
    return im


def screen(size=(64, 64)):
    """The screens beside the open ends: the star on navy."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (18, 44, 104))
    put(im, wall_star(500), (0, 0, W, H), 0.7)
    return im


def black(size=32):
    """The board's housing: near black with faint panel seams."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (12, 13, 15))
    d = ImageDraw.Draw(im)
    for k in range(0, S, S // 4):
        d.line([k, 0, k, S], fill=(24, 25, 28), width=SCALE // 2)
        d.line([0, k, S, k], fill=(24, 25, 28), width=SCALE // 2)
    return im


def membrane(bright, seed, size=128, grid=8):
    """The roof from below: translucent membrane panels (``bright``) between dark steel trusses on a grid (the roof
    closed and roof open photos, 2022: long white panels framed by black trusses)."""
    S = size * SCALE
    r = rng(seed)
    a = np.zeros((S, S, 3), np.float32)
    n = _blur(r.random((S // 4, S // 4)), 2)
    n = np.kron((n - n.min()) / max(1e-6, n.max() - n.min()), np.ones((4, 4)))
    for k in range(3):
        a[..., k] = bright[k] * (0.92 + 0.08 * n)
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    step = S // grid
    for k in range(0, S, step):
        d.rectangle([k, 0, k + SCALE * 2, S], fill=(38, 40, 44))              # the trusses across
        d.line([0, k, S, k], fill=(70, 72, 76), width=SCALE)                  # the purlins
        for j in range(0, S, step // 2):                                      # the truss's diagonals
            d.line([k, j, k + SCALE * 2, j + step // 2], fill=(58, 60, 64), width=max(1, SCALE // 2))
    return im


def roof_under(size=(128, 128)):
    """The fixed roof from below: dark grey deck on close lattice girders running from the arches down to the eave (the
    December 2025 photo). Drawn lighter than the photo: the game's last picture step takes about 21 of 255 off the shaded
    colour, and the roof should land on the photo's grey, not on black."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (94, 96, 107))
    d = ImageDraw.Draw(im)
    step = W // 4
    for k in range(5):
        x = k * step
        d.rectangle([x - SCALE * 2, 0, x + SCALE * 2, H], fill=(70, 72, 81))
        d.line([x - SCALE * 2, 0, x - SCALE * 2, H], fill=(164, 168, 180), width=SCALE)
        d.line([x + SCALE * 5, 0, x + SCALE * 5, H], fill=(146, 150, 162), width=SCALE)
        for j in range(0, H, H // 8):
            d.line([x - SCALE * 2, j, x + SCALE * 5, j + H // 16], fill=(154, 158, 170), width=max(1, SCALE // 2))
            d.line([x + SCALE * 5, j + H // 16, x - SCALE * 2, j + H // 8], fill=(154, 158, 170), width=max(1, SCALE // 2))
    for y in range(0, H, H // 4):
        d.line([0, y, W, y], fill=(80, 83, 93), width=SCALE)
    return im


def panels(size=128):
    """The operable panels closed, from below: bright translucent membrane between white girders (the Dec 2025 interior,
    the 2010 full view)."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (236, 238, 226))
    d = ImageDraw.Draw(im)
    step = S // 6
    for k in range(0, S, step):
        d.rectangle([k, 0, k + SCALE * 2, S], fill=(150, 154, 156))
        d.line([0, k, S, k], fill=(176, 180, 180), width=SCALE)
    return im


def rail(size=(64, 16)):
    """A Party Pass deck's railing: glass (alpha) with a steel top rail and posts."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (150, 170, 190, 90))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, int(H * 0.16)], fill=(196, 200, 206, 255))
    for x in range(0, W, W // 4):
        d.rectangle([x, 0, x + SCALE, H], fill=(170, 174, 180, 255))
    return im


def roof_top(size=128):
    """The dome from outside: white membrane with faint seams (the 2010 and 2018 photos)."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (230, 232, 234))
    d = ImageDraw.Draw(im)
    for x in range(0, S, SCALE * 8):
        d.line([x, 0, x, S], fill=(210, 212, 216), width=max(1, SCALE // 2))
    return im


def vent(size=(64, 32)):
    """The oval of louvres on each slope of the roof: grey lines on a clear ground (June 2020 photo)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for k in range(6):
        y = (k + 0.5) / 6
        half = 0.5 * math.sqrt(max(0.0, 1.0 - (2 * y - 1) ** 2))
        d.rectangle([int(W * (0.5 - half)), int(H * y - H * 0.03), int(W * (0.5 + half)), int(H * y + H * 0.045)], fill=(104, 108, 114, 255))
    return im


def endglass_out(size=(64, 64)):
    """The end walls from outside by day: grey-green glass in broad bays between white posts (June 2020 photo); two bays
    a texture."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (84, 100, 108))
    d = ImageDraw.Draw(im)
    for k in range(12):
        d.line([k * W // 12, 0, k * W // 12, H], fill=(108, 122, 128), width=SCALE // 2)
    for k in range(8):
        d.line([0, k * H // 8, W, k * H // 8], fill=(108, 122, 128), width=SCALE // 2)
    for k in range(2):
        d.rectangle([k * W // 2 - SCALE, 0, k * W // 2 + SCALE, H], fill=(196, 202, 204))
    return im


def glassband(size=(64, 32)):
    """The strip of glass in the roof's shade over the end walls' beam: near black with its posts (June 2020 photo)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (52, 62, 66))
    d = ImageDraw.Draw(im)
    for k in range(4):
        d.rectangle([k * W // 4, 0, k * W // 4 + SCALE, H], fill=(92, 98, 100))
    d.rectangle([0, H // 2, W, H // 2 + SCALE // 2], fill=(80, 87, 90))
    return im


def truss(size=(64, 32), tone=(138, 142, 150)):
    """The arches' side faces: grey steel lattice (chords and X bracing) with the sky through it (alpha)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = tone + (255,)
    t = SCALE * 2
    d.rectangle([0, 0, W, t], fill=c); d.rectangle([0, H - t, W, H], fill=c)
    for x in range(0, W + 1, W // 2):
        d.rectangle([x - t // 2, 0, x + t // 2, H], fill=c)
    for x0 in range(0, W, W // 2):
        d.line([x0, 0, x0 + W // 2, H], fill=c, width=t // 2)
        d.line([x0, H, x0 + W // 2, 0], fill=c, width=t // 2)
    return im


def steel(size=32):
    S = size * SCALE
    return Image.new("RGB", (S, S), (170, 174, 178))


def lamps(size=(64, 32)):
    """The light fixtures on the roof trusses: bright lamps in a dark frame."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (30, 32, 36))
    d = ImageDraw.Draw(im)
    for x in range(SCALE * 2, W, SCALE * 8):
        d.rectangle([x, int(H * 0.25), x + SCALE * 5, int(H * 0.75)], fill=(255, 252, 240))
    return im


def facade(size=128):
    """The curtain wall: blue-grey glass with its grid of mullions (the 2010 and outside-view photos), a lighter spandrel
    band at each floor."""
    S = size * SCALE
    r = rng(31)
    a = np.zeros((S, S, 3), np.float32)
    g = np.linspace(0.0, 1.0, S)[:, None]
    for k, (lo, hi) in enumerate(zip((74, 90, 97), (112, 130, 135))):
        a[..., k] = lo + (hi - lo) * (0.5 + 0.5 * np.cos(g * math.pi * 2))
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for x in range(0, S, S // 4):
        d.rectangle([x, 0, x + SCALE, S], fill=(46, 54, 64))
    for y in range(0, S, S // 4):
        d.rectangle([0, y, S, y + SCALE * 2], fill=(138, 150, 152))
    for _ in range(40):
        x, y = int(r.integers(0, S)), int(r.integers(0, S))
        d.rectangle([x, y, x + SCALE * 6, y + SCALE * 3], fill=(128, 146, 166))
    return im


def endglass(size=(64, 64)):
    """The glass end walls (the end-zone doors) seen from inside: daylight through a tall grid of glass (bright by day;
    the model's night light darkens it)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    a = np.zeros((H, W, 3), np.float32)
    g = np.linspace(0.0, 1.0, H)[:, None]
    for k, (lo, hi) in enumerate(zip((196, 214, 232), (150, 176, 206))):
        a[..., k] = lo + (hi - lo) * g
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for x in range(0, W, W // 6):
        d.rectangle([x, 0, x + SCALE, H], fill=(70, 76, 84))
    for y in range(0, H, H // 5):
        d.rectangle([0, y, W, y + SCALE], fill=(90, 96, 104))
    return im


def stone(size=64):
    S = size * SCALE
    r = rng(41)
    a = (168 + 12 * _blur(r.random((S, S)), 2)).astype(np.uint8)
    im = Image.fromarray(np.dstack([a, a - 4, a - 12]))
    d = ImageDraw.Draw(im)
    for y in range(0, S, S // 4):
        d.line([0, y, S, y], fill=(120, 116, 108), width=SCALE)
    return im


#: the field: Hellas Matrix turf (Wikipedia) with light and dark 5-yard bands (the 2022, Dec 2025 and 2026 photos)
TURF_LIGHT, TURF_DARK = (82, 138, 64), (62, 114, 50)


def field_turf(size=(128, 64), bands=20):
    W, H = size[0] * SCALE, size[1] * SCALE
    a = np.zeros((H, W, 3), np.float32)
    for x in range(W):
        band = int(x * bands / W)
        a[:, x] = np.array(TURF_LIGHT if band % 2 == 0 else TURF_DARK, np.float32)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def field_outside(size=128):
    """The turf outside the field of play (to the walls): the same green, unstriped."""
    S = size * SCALE
    return Image.new("RGB", (S, S), (68, 120, 54))


def drawings():
    return {
        "att_seat_front": (seat(0.18, 11), (64, 128)), "att_seat_mid": (seat(0.32, 12), (64, 128)),
        "att_seat_back": (seat(0.48, 13), (64, 128)), "att_concrete": (base.concrete(), (64, 64)), "att_wall": (wall(), (256, 32)),
        "LIGHT_att_ribbon": (ribbon(), (512, 64)), "LIGHT_att_red": (red_line(), (512, 32)), "LIGHT_att_suite": (suite(), (128, 32)),
        "att_honor": (honor(), (512, 128)), "att_canopy": (canopy(), (32, 32)), "LIGHT_att_window": (window(), (128, 64)),
        "att_board_under": (board_under(), (128, 32)), "LIGHT_att_globe": (sign("attglobe", (64, 64), (14, 15, 17)), (64, 64)),
        "LIGHT_att_pepsi": (sign("pepsi", (64, 64)), (64, 64)), "LIGHT_att_drpepper": (sign("drpepper", (64, 64)), (64, 64)),
        "LIGHT_att_lite": (sign("millerlite", (128, 64)), (128, 64)), "LIGHT_att_ford": (sign("ford", (128, 64)), (128, 64)),
        "LIGHT_att_stadium": (stadium_sign(), (256, 32)), "LIGHT_att_screen": (screen(), (64, 64)),
        "att_dark": (base.dark(), (32, 32)), "att_black": (black(), (32, 32)),
        "att_roof_under": (roof_under(), (64, 64)),
        "att_panels": (panels(), (128, 128)),
        "att_roof_top": (roof_top(), (64, 64)), "att_leg": (truss(tone=(196, 200, 204)), (64, 32)), "att_endglass_out": (endglass_out(), (64, 64)), "att_vent": (vent(), (64, 32)), "att_glassband": (glassband(), (64, 32)),
        "att_truss": (truss(), (64, 32)), "LIGHT_att_lights": (lamps(), (64, 32)),
        "att_facade": (facade(), (128, 128)), "LIGHT_att_endglass": (endglass(), (64, 64)), "att_stone": (stone(), (64, 64)),
        "att_plaza": (base.plaza(), (32, 32)), "att_ground": (base.ground(), (32, 32)),
        "att_asphalt": (base.asphalt(), (32, 32)), "att_road": (base.road(), (32, 32)),
        "att_building": (base.building(), (32, 32)),
        "field/att_grass": (field_turf(), (128, 64)), "field/att_grass_outside": (field_outside(), (128, 128)),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--masters")
    ap.add_argument("--marks", required=True, help="folder with the official files and photo cuts, by name")
    a = ap.parse_args(argv)
    global MARK_DIR
    MARK_DIR = Path(a.marks)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "field").mkdir(exist_ok=True)
    masters = Path(a.masters) if a.masters else None
    if masters:
        (masters / "field").mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name, (master, size) in drawings().items():
        native = reduce(master, size)
        path = out / f"{name}.png"
        native.save(path, optimize=True)
        manifest[name] = dict(size=list(size), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        if masters:
            master.save(masters / f"{name}.png", optimize=True)
    (out / "art.json").write_text(json.dumps(dict(schema="nfl2k5_att_model_art/v1", art=manifest), indent=1) + "\n")
    print("ATT_ART_OK", len(manifest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
