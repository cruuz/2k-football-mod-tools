#!/usr/bin/env python3
"""State Farm Stadium model art (job st3): the textures the model draws, deterministic, at 4x masters reduced to their
native sizes.

The Cardinals' red bowl, the red field wall with the club's name and head and the charcoal front behind it, the suites' edges with
the partners' own logos, the ring of honour's names, the South end's REDZONE front, the boards' side panels, the picture wall at the
closed end, the dark roof on its white steel, the silver drum. Every logo is the owner's own file or is cut from a straightened photo
of the real sign (``--marks`` holds both; see STATUS and the marks pack's manifest); names and club words are plain type.

    python3 tools/nfl2k5_state_farm_model_art.py OUT_DIR --marks DIR [--masters DIR]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nfl2k5_highmark_model_art as base  # noqa: E402
import nfl2k5_usbank_model_art as usb  # noqa: E402

SCALE = base.SCALE
rng, _blur, reduce, _text, _row = base.rng, base._blur, base.reduce, base._text, base._row
_fit = usb._fit
#: the Cardinals' colours (NFL Record and Fact Book: Cardinal red #97233F, black, white, yellow #FFB612)
CARDS = dict(red=(151, 35, 63), black=(0, 0, 0), white=(255, 255, 255), gold=(255, 182, 18))
#: the seats as the photos show them under the sun (f008, f009, f032: a bright brick red)
SEAT = (158, 34, 42)
SILVER = (178, 184, 190)
MARKS = None
FONTS = Path.home() / ".local/share/fonts/Montserrat"


def mark(name, height=None, white=False):
    im = Image.open(MARKS / f"{name}.png").convert("RGBA")
    im = im.crop(im.getchannel("A").getbbox())
    if white:
        im = Image.merge("RGBA", [Image.new("L", im.size, 244)] * 3 + [im.getchannel("A")])
    return im if height is None else im.resize((max(1, round(im.width * height / im.height)), int(height)), Image.LANCZOS)


def words(text, height, colour=(240, 240, 240), weight="Bold", stretch=1.0):
    f = ImageFont.truetype(str(FONTS / f"Montserrat-{weight}.ttf"), 200)
    im = Image.new("RGBA", (int(ImageDraw.Draw(Image.new("L", (1, 1))).textlength(text, font=f)) + 40, 300), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((20, 20), text, font=f, fill=tuple(colour) + (255,))
    im = im.crop(im.getbbox())
    return im.resize((max(1, round(im.width * height / im.height * stretch)), int(height)), Image.LANCZOS)


def put(im, item, cx, cy):
    im.paste(item, (int(cx - item.width / 2), int(cy - item.height / 2)), item)


def strip(items, size, bg, h=0.6):
    """Items spread evenly on a band."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), bg)
    items = [it.resize((max(1, round(it.width * H * h / it.height)), int(H * h)), Image.LANCZOS) for it in items]
    gap = (W - sum(it.width for it in items)) / len(items)
    if gap < 0:
        raise ValueError("the band is too full")
    x = gap / 2
    for it in items:
        im.paste(it, (int(x), int((H - it.height) / 2)), it)
        x += it.width + gap
    return im


def seat(p_light, seed, size=(64, 128)):
    """One section per u repeat, 21 rows per v repeat (the retail convention), the aisle steps at u = 0; red seats, a few
    lighter ones where the sun catches them (``p_light``)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (120, 26, 30))
    d = ImageDraw.Draw(im)
    r = rng(seed)
    rows = 21
    rh = H / rows
    pitch = SCALE * 5
    cols = W // pitch
    for k in range(rows):
        y0 = int(k * rh)
        d.rectangle([0, y0, W, y0 + int(rh * 0.16)], fill=(156, 150, 146))
        d.rectangle([0, y0 + int(rh * 0.16), W, y0 + int(rh * 0.30)], fill=(56, 14, 16))
        for c in range(cols):
            x = c * pitch
            basec = (196, 60, 60) if r.random() < p_light else SEAT
            tone = int(r.integers(-6, 7))
            fill = tuple(int(np.clip(v + tone, 0, 255)) for v in basec)
            d.rectangle([x + SCALE, y0 + int(rh * 0.30), x + pitch - SCALE, y0 + int(rh * 0.94)], fill=fill)
    aisle = int(round(W * 0.16 / 2))
    for x0, x1 in ((0, aisle), (W - aisle, W)):
        d.rectangle([x0, 0, x1, H], fill=(160, 156, 150))
    for k in range(rows * 2):
        y = int(k * rh / 2)
        for x0, x1 in ((0, aisle), (W - aisle, W)):
            d.line([x0, y, x1, y], fill=(116, 112, 108), width=SCALE)
    return im


def wall(size=(512, 16)):
    """The field wall (the December 2026 game): cardinal red, CARDINALS and ARIZONA in white either side of the club's head."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (150, 28, 52))
    d = ImageDraw.Draw(im)
    for x, t in ((0.20, "CARDINALS"), (0.80, "ARIZONA")):
        put(im, words(t, H * 0.52, (238, 236, 236)), W * x, H * 0.52)
    d.polygon([(W * 0.38, 0), (W * 0.45, 0), (W * 0.49, H), (W * 0.42, H)], fill=(30, 26, 30))
    head = mark("ARI_logo_nfl", H * 1.05)
    put(im, head, W * 0.5, H * 0.5)
    d.rectangle([0, 0, W, SCALE // 2], fill=(214, 210, 208))
    return im


def wall_front(size=(256, 16)):
    """The charcoal front behind the wall's top: ARIZONA CARDINALS (the December 2026 game)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (38, 38, 42))
    for x in (0.25, 0.75):
        put(im, words("ARIZONA CARDINALS", H * 0.40, (206, 206, 208)), W * x, H * 0.5)
    return im


def ribbon(size=(256, 16)):
    """The LED line (the December 2026 game): BRING THE ENERGY between the club's heads on dark red."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (108, 10, 34))
    for k in (0.0, 0.5):
        put(im, words("BRING THE ENERGY", H * 0.40, (250, 246, 246)), W * (k + 0.29), H * 0.5)
        head = mark("ARI_logo_nfl", H * 0.92)
        put(im, head, W * (k + 0.05), H * 0.5)
    return im


def partners(size=(512, 16)):
    """The white edge over the suites (the 2019 and 2021 pictures), the partners' own logos in their order."""
    items = [mark("safeway"), mark("hyundai"), mark("bud_word_blue"), mark("state_farm"), mark("coke"), mark("ford")]
    return strip(items, size, (222, 222, 220), 0.62)


def names(size=(512, 16)):
    """The ring of honour on the upper deck's red edge (the names are the ones read on the 2019, 2021 and 2026 pictures)."""
    L = ["LARRY WILSON", "KURT WARNER", "AENEAS WILLIAMS", "PAT TILLMAN", "ADRIAN WILSON"]
    return strip([words(t, 60, (220, 208, 206), "SemiBold") for t in L], size, (134, 24, 42), 0.40)


def _red_letters(im):
    """Alpha of the pale letters on a red sign, from how far green keeps up with red (a straightened photo)."""
    a = np.asarray(im.convert("RGB")).astype(float)
    k = a[..., 1] / np.maximum(a[..., 0], 1.0)
    lo, hi = np.percentile(k, 25), np.percentile(k, 96)
    return np.clip((k - lo) / max(hi - lo, 1e-6), 0, 1)


def _redzone_mask():
    """REDZONE's letters: the December 2026 picture's, the goal post's two columns filled from the 2021 one, edges smoothed."""
    t = _red_letters(Image.open(MARKS / "cut_redzone.png"))
    g = _red_letters(Image.open(MARKS / "cut_redzone_gb.png"))
    for x in list(range(396, 416)) + list(range(516, 535)):
        xg = int(round(250 + (x - 265) * 508 / 500.0))
        t[4:76, x] = g[6:78, xg]
    t = t[3:78, 255:775]
    big = Image.fromarray((t * 255).astype(np.uint8)).resize((520 * 6, 75 * 6), Image.BICUBIC).filter(ImageFilter.GaussianBlur(5))
    big = big.point(lambda v: int(np.clip((v - 112) * 8, 0, 255)))
    return big.crop(big.point(lambda v: 255 if v > 150 else 0).getbbox())


def redzone(size=(512, 48)):
    """The front under the south board (SOURCED: straightened 2021 and 2026 pictures): red, REDZONE, the club's yellow marks at its ends."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (138, 26, 44))
    m = _redzone_mask()
    m = m.resize((int(W * 0.495), int(H * 0.80)), Image.LANCZOS)
    im.paste(Image.new("RGB", m.size, (218, 212, 216)), (int(W * 0.252), int(H * 0.10)), m)
    side = Image.open(MARKS / "cut_redzone.png").convert("RGB").crop((968, 0, 1024, 62)).resize((int(W * 56 / 1024), int(H * 0.80)), Image.LANCZOS)
    im.paste(side, (W - side.width, 0)); im.paste(side.transpose(Image.FLIP_LEFT_RIGHT), (0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([0, int(H * 0.965), W, H], fill=(90, 16, 28))
    return im


def _bud_word(colour):
    """BUD LIGHT on one line from the two lines of the brewer's own file."""
    a = np.asarray(Image.open(MARKS / "bud_light.png").convert("RGB")).astype(float)
    H, W = a.shape[:2]
    k = np.clip((255 - a[..., 0]) / 200.0, 0, 1)
    box = lambda x0, x1, y0, y1: Image.fromarray((k[int(H * y0):int(H * y1), int(W * x0):int(W * x1)] * 255).astype(np.uint8))  # noqa: E731
    parts = [box(0.12, 0.90, 0.285, 0.495), box(0.05, 0.945, 0.505, 0.705)]
    parts = [p.crop(p.point(lambda v: 255 if v > 90 else 0).getbbox()) for p in parts]
    h = 200
    parts = [p.resize((round(p.width * h / p.height), h), Image.LANCZOS) for p in parts]
    m = Image.new("L", (parts[0].width + parts[1].width + 46, h), 0)
    m.paste(parts[0], (0, 0)); m.paste(parts[1], (parts[0].width + 46, 0))
    return Image.merge("RGBA", [Image.new("L", m.size, v) for v in colour] + [m])


def beer(size=(512, 32)):
    """The bar under the south board: REDZONE, the brewer's sign, REDZONE (the 2021 and 2026 pictures)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (142, 40, 44))
    d = ImageDraw.Draw(im)
    m = _redzone_mask()
    m = m.resize((int(W * 0.19), int(H * 0.44)), Image.LANCZOS)
    for x in (0.06, 0.765):
        im.paste(Image.new("RGB", m.size, (226, 196, 190)), (int(W * x), int(H * 0.26)), m)
    d.rectangle([int(W * 0.29), int(H * 0.07), int(W * 0.735), int(H * 0.93)], outline=(236, 206, 196), width=SCALE)
    b = _bud_word((244, 222, 206))
    put(im, b.resize((int(W * 0.40), int(H * 0.64)), Image.LANCZOS), W * 0.5125, H * 0.5)
    return im


def ramp(size=(256, 64)):
    """The red walls beside the tray's way out: the club's "C" Red (its C cut from the 2021 picture, the word in plain light type)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (146, 28, 46))
    c = Image.open(MARKS / "cut_ramp.png").convert("RGB").crop((430, 70, 590, 160))
    a = np.asarray(c).astype(float)
    k = np.clip((np.minimum(a[..., 1], a[..., 2]) - 118.0) / 50.0, 0, 1)
    m = Image.fromarray((k * 255).astype(np.uint8)).resize((int(W * 0.21), int(H * 0.36)), Image.LANCZOS)
    im.paste(Image.new("RGB", m.size, (226, 224, 224)), (int(W * 0.56), int(H * 0.36)), m)
    put(im, words("Red", H * 0.31, (226, 224, 224), "SemiBold"), W * 0.865, H * 0.53)
    return im


def side_panels(cut, size=(32, 128)):
    """The south board's three partners a side, straightened from the December 2026 picture."""
    im = Image.open(MARKS / f"{cut}.png").convert("RGB")
    a = np.asarray(im).astype(float)
    a = np.clip((a - 24.0) * 1.12, 0, 255)
    return Image.fromarray(a.astype(np.uint8)).resize((size[0] * SCALE, size[1] * SCALE), Image.LANCZOS)


def north_panel(left, size=(64, 64)):
    """The north board's side panels (the 2019 picture shows State Farm and Bud Light on the left, Cox and the club's shop on the right)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (190, 28, 36) if left else (20, 20, 24))
    d = ImageDraw.Draw(im)
    if left:
        lg = mark("state_farm", white=True)
        put(im, lg.resize((int(W * 0.86), int(lg.height * W * 0.86 / lg.width)), Image.LANCZOS), W / 2, H * 0.32)
        d.rectangle([0, int(H * 0.66), W, H], fill=(28, 70, 160))
        b = _bud_word((244, 246, 250))
        put(im, b.resize((int(W * 0.80), int(b.height * W * 0.80 / b.width)), Image.LANCZOS), W / 2, H * 0.83)
    else:
        put(im, mark("ARI_logo_nfl", H * 0.42), W / 2, H * 0.27)
        put(im, words("ARIZONA CARDINALS", H * 0.06, stretch=1.0), W / 2, H * 0.60)
        put(im, words("TEAM SHOP", H * 0.11), W / 2, H * 0.76)
    d.line([0, int(H * 0.655), W, int(H * 0.655)], fill=(12, 12, 14), width=SCALE)
    return im


def board_sign(size=(256, 24)):
    """State Farm STADIUM in white over the south board, one line from the stadium's own mark file."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (16, 16, 18))
    a = mark("sfs", white=True)
    al = np.asarray(a.getchannel("A")) > 128
    rows = np.flatnonzero(~al.any(axis=1))
    cut = int(rows[np.argmin(np.abs(rows - a.height * 0.66))])
    top, bottom = a.crop((0, 0, a.width, cut)), a.crop((0, cut, a.width, a.height))
    top, bottom = top.crop(top.getbbox()), bottom.crop(bottom.getbbox())
    h = int(H * 0.92)
    top = top.resize((round(top.width * h / top.height), h), Image.LANCZOS)
    h2 = int(H * 0.66)
    bottom = bottom.resize((round(bottom.width * h2 / bottom.height), h2), Image.LANCZOS)
    k = min(1.0, W * 0.98 / (top.width + bottom.width + H * 0.3))
    top, bottom = [i.resize((int(i.width * k), int(i.height * k)), Image.LANCZOS) for i in (top, bottom)]
    x = (W - top.width - bottom.width - int(H * 0.3 * k)) // 2
    y = (H - top.height) // 2
    im.paste(top, (x, y), top)
    im.paste(bottom, (x + top.width + int(H * 0.3 * k), y + top.height - bottom.height - int(H * 0.05)), bottom)
    return im


def north_wall(size=(256, 128)):
    """The closed end's picture wall, pennants and flag, straightened from the 28 December 2019 picture."""
    im = Image.open(MARKS / "cut_north.png").convert("RGB")
    a = np.clip(np.asarray(im).astype(float) * 1.18, 0, 255)
    a[-10:] = (30, 30, 34)
    return Image.fromarray(a.astype(np.uint8)).resize((size[0] * SCALE, size[1] * SCALE), Image.LANCZOS)


def flat(colour, size=8):
    return Image.new("RGB", (size * SCALE, size * SCALE), colour)


def red_banner(size=(16, 64)):
    """The lit red cloths on the great columns (the December 2026 game)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    for y in range(H):
        t = abs(y / H - 0.35)
        d.line([0, y, W, y], fill=(int(158 - 84 * t), int(26 - 10 * t), int(42 - 14 * t)))
    return im


def column(size=32):
    S = size * SCALE
    im = Image.new("RGB", (S, S), (112, 108, 106))
    d = ImageDraw.Draw(im)
    for y in range(0, S, S // 4):
        d.line([0, y, S, y], fill=(94, 90, 90), width=SCALE)
    return im


def daywall(size=(32, 32)):
    """The glass between the columns: the bright sky behind thin dark bars (the 2024 and 2026 pictures)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (176, 206, 236))
    d = ImageDraw.Draw(im)
    for k in range(3):
        d.rectangle([W * k // 3, 0, W * k // 3 + SCALE, H], fill=(56, 62, 72))
        d.rectangle([0, H * k // 3, W, H * k // 3 + SCALE], fill=(56, 62, 72))
    return im


def endwall(size=(32, 32)):
    """The dark sheet wall and steel at the ends."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (66, 66, 70))
    d = ImageDraw.Draw(im)
    for k in range(4):
        d.rectangle([W * k // 4, 0, W * k // 4 + SCALE, H], fill=(52, 52, 56))
    d.rectangle([0, 0, W, SCALE * 2], fill=(96, 96, 100))
    return im


def rail(size=(16, 16)):
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for y in (0.02, 0.5):
        d.rectangle([0, int(H * y), W, int(H * y) + SCALE * 2], fill=(170, 172, 176, 255))
    d.rectangle([0, 0, SCALE * 2, H], fill=(170, 172, 176, 255))
    return im


def fabric_under(size=64):
    """The fixed roof from below (the 2019, 2024 and 2026 pictures): dark brown deck, its thin purlins a little paler."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (84, 77, 68))
    d = ImageDraw.Draw(im)
    for k in range(8):
        d.rectangle([0, S * k // 8, S, S * k // 8 + SCALE], fill=(104, 98, 90))
    for k in range(2):
        d.rectangle([S * k // 2, 0, S * k // 2 + SCALE * 2, S], fill=(58, 54, 50))
    return im


def fabric_top(size=64):
    """The fabric roof from above (the orthophotos, f000, f001: white fabric in radial bays, a seam every bay)."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (228, 229, 230))
    d = ImageDraw.Draw(im)
    for x in range(0, S, S // 2):
        d.line([x, 0, x, S], fill=(200, 202, 204), width=SCALE)
    for y in range(0, S, S // 8):
        d.line([0, y, S, y], fill=(222, 224, 224), width=max(1, SCALE // 2))
    return im


def panel_top(size=(128, 64)):
    """The retractable panels from above (f001: bright white fabric on the panel's frame, a dark rib across it every
    bay, the frame's edges grey)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (248, 250, 252))
    d = ImageDraw.Draw(im)
    for x in range(0, W, W // 8):
        d.rectangle([x, 0, x + SCALE * 2, H], fill=(150, 156, 164))
    d.rectangle([0, 0, W, SCALE * 3], fill=(120, 126, 134))
    d.rectangle([0, H - SCALE * 3, W, H], fill=(120, 126, 134))
    return im


def panel_edge(size=32):
    """The panels' frame and fascia, and the rails they ride on (f001: grey steel)."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (118, 124, 132))
    d = ImageDraw.Draw(im)
    for y in range(0, S, S // 4):
        d.line([0, y, S, y], fill=(90, 96, 104), width=SCALE)
    return im


def rib(size=(32, 8)):
    """The roof's wide strips (the overhead photo): the same white fabric, single and brighter, a thin seam at each edge."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (252, 252, 252))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, SCALE // 2], fill=(214, 216, 218)); d.rectangle([0, H - SCALE // 2, W, H], fill=(214, 216, 218))
    return im


def inner(size=(64, 64)):
    """The drum's inside over the stands (the 2019 picture): grey sheet with a tall window every section."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (98, 100, 106))
    d = ImageDraw.Draw(im)
    for x in range(0, W, W // 8):
        d.line([x, 0, x, H], fill=(84, 86, 92), width=SCALE)
    d.rectangle([int(W * 0.42), int(H * 0.03), int(W * 0.60), int(H * 0.30)], fill=(196, 220, 246))
    for y in (0.09, 0.16, 0.23):
        d.rectangle([int(W * 0.42), int(H * y), int(W * 0.60), int(H * y) + SCALE], fill=(80, 84, 92))
    return im


def truss(size=64):
    """The roof's light trusses: chords, uprights and one diagonal a panel, pale steel (alpha)."""
    S = size * SCALE
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c, t = (146, 146, 152, 255), SCALE * 2
    d.rectangle([0, 0, S, t * 3 // 2], fill=c)
    d.rectangle([0, S - t * 3 // 2, S, S], fill=c)
    for x in (0, S // 2, S):
        d.rectangle([x - t // 2, 0, x + t // 2, S], fill=c)
    d.line([0, S, S // 2, 0], fill=c, width=t)
    d.line([S // 2, 0, S, S], fill=c, width=t)
    return im


def brunel(size=64):
    """One bay of a Brunel truss's side: two heavy struts spreading from the lower chord's node, thin rods crossing between (alpha)."""
    S = size * SCALE
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = (166, 166, 174, 255)
    for a, b in ((0.0, 0.26), (1.0, 0.74)):
        d.line([S * a, S, S * b, 0], fill=c, width=int(SCALE * 3.4))
    for a, b in ((0.26, 1.0), (0.74, 0.0)):
        d.line([S * a, 0, S * b, S], fill=(134, 134, 142, 255), width=SCALE)
    return im


def drum(size=(64, 256)):
    """One 10 m bay of a silver shell (the 2022 lot photo, the 2023 air photo): horizontal sheet courses, closer below, a joint two
    thirds up; at the plaza dark openings between pale piers."""
    W, H = size[0] * SCALE, size[1] * SCALE
    r = rng(81)
    im = Image.new("RGB", (W, H), SILVER)
    d = ImageDraw.Draw(im)
    y, k = 0, 0
    while y < H:
        step = SCALE * (7 if y < H * 0.36 else 4)
        tone = int(r.integers(-5, 6))
        d.rectangle([0, y, W, y + step], fill=tuple(int(np.clip(v + tone, 0, 255)) for v in SILVER))
        d.line([0, y, W, y], fill=(158, 164, 174), width=SCALE)
        y += step; k += 1
    d.line([0, int(H * 0.36), W, int(H * 0.36)], fill=(110, 114, 122), width=SCALE * 2)
    d.line([0, 0, 0, H], fill=(172, 178, 188), width=SCALE)
    d.rectangle([0, int(H * 0.90), W, H], fill=(60, 62, 68))
    d.rectangle([0, int(H * 0.90), int(W * 0.18), H], fill=(168, 170, 174))
    return im


def slot_glass(size=(32, 128)):
    """The slot between two shells (same photos): dark glass in a grid of thin bars, the lower half lighter behind a ledge, doors."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (34, 42, 52))
    d = ImageDraw.Draw(im)
    d.rectangle([0, int(H * 0.52), W, H], fill=(78, 98, 110))
    for k in range(5):
        d.rectangle([W * k // 4 - SCALE // 2, 0, W * k // 4 + SCALE // 2, H], fill=(96, 104, 112))
    for k in range(14):
        d.rectangle([0, H * k // 14, W, H * k // 14 + SCALE // 2], fill=(96, 104, 112))
    d.rectangle([0, int(H * 0.50), W, int(H * 0.52)], fill=(176, 180, 186))
    d.rectangle([0, int(H * 0.93), W, H], fill=(206, 210, 212))
    return im


def logo_sign(size=(128, 64)):
    """The stadium's own mark on the drum and the roof, from its file: red State Farm, the word under it (alpha)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), SILVER + (0,))
    m = _fit(mark("sfs"), W, H, 0.92)
    im.alpha_composite(m, ((W - m.width) // 2, (H - m.height) // 2))
    return im


def drawings():
    blue = MARKS / "bud_word_blue.png"
    if not blue.exists():
        _bud_word((40, 70, 170)).save(blue)
    return {
        "sf_seat_front": (seat(0.04, 31), (64, 128)), "sf_seat_mid": (seat(0.08, 32), (64, 128)), "sf_seat_back": (seat(0.12, 33), (64, 128)),
        "sf_concrete": (base.concrete(), (32, 32)), "sf_soffit": (flat((92, 88, 84)), (8, 8)), "sf_wall": (wall(), (512, 16)), "sf_wall_front": (wall_front(), (256, 16)),
        "LIGHT_sf_ribbon": (ribbon(), (256, 16)), "LIGHT_sf_partners": (partners(), (512, 16)), "sf_names": (names(), (512, 16)),
        "LIGHT_sf_glass": (base.glass(), (64, 32)), "LIGHT_sf_boxes": (base.concourse(), (64, 32)), "LIGHT_sf_concourse": (base.concourse(), (64, 32)),
        "sf_dark": (flat((20, 19, 21)), (8, 8)), "sf_black": (flat((14, 14, 16)), (8, 8)), "sf_red": (red_banner(), (16, 64)), "sf_column": (column(), (16, 16)),
        "sf_steel": (flat((158, 158, 166)), (8, 8)), "sf_ramp": (ramp(), (256, 64)), "sf_redzone": (redzone(), (512, 64)), "sf_beer": (beer(), (512, 32)),
        "sf_daywall": (daywall(), (32, 32)), "sf_endwall": (endwall(), (32, 32)), "sf_north_wall": (north_wall(), (256, 128)),
        "LIGHT_sf_north_left": (north_panel(True), (64, 64)), "LIGHT_sf_north_right": (north_panel(False), (64, 64)),
        "LIGHT_sf_south_left": (side_panels("cut_sleft"), (32, 128)), "LIGHT_sf_south_right": (side_panels("cut_sright"), (32, 128)),
        "LIGHT_sf_board_sign": (board_sign(), (256, 32)), "sf_rail": (rail(), (16, 16)),
        "sf_fabric_under": (fabric_under(), (64, 64)), "sf_fabric_top": (fabric_top(), (64, 64)), "sf_panel_top": (panel_top(), (64, 32)),
        "sf_truss": (truss(), (64, 64)), "sf_brunel": (brunel(), (64, 64)), "sf_panel_edge": (panel_edge(), (32, 32)), "sf_rib": (rib(), (32, 8)),
        "sf_inner": (inner(), (64, 64)), "LIGHT_sf_lights": (usb.lamps(), (64, 32)), "sf_drum": (drum(), (64, 256)),
        "LIGHT_sf_facade_glass": (slot_glass(), (32, 128)), "sf_logo": (logo_sign(), (128, 64)), "sf_plaza": (base.plaza(), (32, 32)),
        "sf_asphalt": (base.asphalt(), (32, 32)),
    }


def main(argv=None):
    global MARKS
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--marks", required=True, help="the official files and the straightened cuts (author time only)")
    ap.add_argument("--masters")
    a = ap.parse_args(argv)
    MARKS = Path(a.marks)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    masters = Path(a.masters) if a.masters else None
    if masters:
        masters.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name, (master, size) in drawings().items():
        native = reduce(master, size)
        path = out / f"{name}.png"
        native.save(path, optimize=True)
        manifest[name] = dict(size=list(size), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        if masters:
            master.save(masters / f"{name}.png", optimize=True)
    (out / "art.json").write_text(json.dumps(dict(schema="nfl2k5_state_farm_model_art/v1", art=manifest), indent=1) + "\n")
    print("STATE_FARM_ART_OK", len(manifest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
