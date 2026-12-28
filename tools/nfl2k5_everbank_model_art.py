#!/usr/bin/env python3
"""Draw the EverBank Stadium model's art (job st2, 2026-09-28): deterministic, procedural, plain type only.

  python3 tools/nfl2k5_everbank_model_art.py OUT_DIR [--masters MASTER_DIR]

Every texture is drawn at 4x its game size and reduced (the 4x drawings are the 2K5 Edition pack's masters). Nothing is
generated with an image model, and no logo is drawn (not the Jaguars' mark, not the venue's or the bank's): every name is
plain type (Roboto Condensed Bold, Apache 2.0). Tones follow the reference photos (the 2025 Esri orthophoto, reference
only; Commons): the teal seats, the black and teal field wall, the concrete and teal panels of the building, the white
fabric of Daily's Place; for the 2026 construction the bare concrete risers, the white canopy trusses, the yellow tower
cranes, the black safety netting and the site fencing, drawn as lattices and meshes the game shows through.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nfl2k5_highmark_model_art as base  # noqa: E402
import nfl2k5_hard_rock_model_art as hr_art  # noqa: E402

SCALE = base.SCALE
rng, _blur, reduce, font, _text, _row = base.rng, base._blur, base.reduce, base.font, base._text, base._row
#: the Jaguars' colours (teal #006778, gold #D7A22A, black #101820) and white
JAGS = dict(teal=(0, 103, 120), gold=(215, 162, 42), black=(16, 24, 32), white=(255, 255, 255))
#: the seats (a sharp 2026 picture of the empty rows before a game: a light blue)
SEAT_TEAL = (92, 158, 186)


def seat(p_dark, seed, size=(64, 128)):
    """One section per u repeat, 21 rows per v repeat (the retail convention), the aisle steps at u = 0: teal chairbacks,
    a few darker ones scattered through them (``p_dark``)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (40, 52, 58))
    d = ImageDraw.Draw(im)
    r = rng(seed)
    rows = 21
    rh = H / rows
    pitch = SCALE * 5
    cols = W // pitch
    for k in range(rows):
        y0 = int(k * rh)
        d.rectangle([0, y0, W, y0 + int(rh * 0.16)], fill=(168, 168, 164))
        d.rectangle([0, y0 + int(rh * 0.16), W, y0 + int(rh * 0.30)], fill=(28, 34, 40))
        for c in range(cols):
            x = c * pitch
            basec = (62, 122, 148) if r.random() < p_dark else SEAT_TEAL
            tone = int(r.integers(-8, 9))
            fill = tuple(int(np.clip(v + tone, 0, 255)) for v in basec)
            d.rectangle([x + SCALE, y0 + int(rh * 0.30), x + pitch - SCALE, y0 + int(rh * 0.94)], fill=fill)
    aisle = int(round(W * 0.16 / 2))
    for x0, x1 in ((0, aisle), (W - aisle, W)):
        d.rectangle([x0, 0, x1, H], fill=(170, 170, 166))
    for k in range(rows * 2):
        y = int(k * rh / 2)
        for x0, x1 in ((0, aisle), (W - aisle, W)):
            d.line([x0, y, x1, y], fill=(128, 128, 124), width=SCALE)
    return im


MARKS = None


def _mark(name, tint=None):
    """An official file or a cut from a sharp game picture, from the ``--marks`` folder; ``tint`` repaints it in one colour."""
    im = Image.open(MARKS / f"{name}.png").convert("RGBA")
    a = np.asarray(im).copy()
    if a[..., 3].min() > 250:                      # drawn on white: the paper becomes clear
        a[..., 3] = 255 - a[..., :3].min(axis=2)
    if tint is not None:
        a[..., :3] = tint
    im = Image.fromarray(a)
    return im.crop(im.getchannel("A").getbbox())


def _place(im, mark, box, fill=0.9):
    """The mark centred in ``box`` (x0, y0, x1, y1 in the master's pixels) at ``fill`` of it, its own proportions kept."""
    x0, y0, x1, y1 = box
    k = min((x1 - x0) * fill / mark.width, (y1 - y0) * fill / mark.height)
    m = mark.resize((max(1, int(mark.width * k)), max(1, int(mark.height * k))), Image.LANCZOS)
    im.paste(m, (int((x0 + x1 - m.width) / 2), int((y0 + y1 - m.height) / 2)), m)


def wall(size=(32, 64)):
    """The field wall's two cloths (the 2026 game pictures): plain black along the sides (upper half), plain teal behind the
    end zones (lower half), a seam every 8 m."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (27, 28, 34))
    d = ImageDraw.Draw(im)
    d.rectangle([0, H // 2, W, H], fill=(0, 108, 124))
    d.line([0, 0, 0, H // 2], fill=(18, 19, 24), width=SCALE)
    d.line([0, H // 2, 0, H], fill=(0, 92, 106), width=SCALE)
    d.rectangle([0, 0, W, SCALE], fill=(44, 46, 52))
    d.rectangle([0, H // 2, W, H // 2 + SCALE], fill=(20, 124, 140))
    return im


def wall_names(size=(256, 128)):
    """The painted names and marks on the wall: DUUUVAL, JACKSONVILLE and JAGUARS cut from the sharp 2026 broadcast picture,
    the club's own head, the white and gold stripes (their widths from the same picture)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    q = H // 4
    _place(im, _mark("duuuval"), (0, 0, W // 2, q), 0.97)
    _place(im, _mark("head"), (W // 2, 0, W * 3 // 4, q), 0.98)
    _place(im, _mark("jacksonville"), (0, q, W * 3 // 4, 2 * q), 0.97)
    _place(im, _mark("jaguars"), (0, 2 * q, W // 2, 3 * q), 0.97)
    ev = _mark("everbank", (240, 240, 244))
    _place(im, ev, (W // 2, 2 * q, W, 3 * q), 0.97)
    d = ImageDraw.Draw(im)
    for x0, w in ((W * 3 // 4, W // 8), (W * 7 // 8, W // 8)):
        for a, b, c in ((0.08, 0.27, (240, 240, 240)), (0.38, 0.62, (176, 136, 44)), (0.73, 0.92, (240, 240, 240))):
            d.rectangle([x0 + int(w * a), 0, x0 + int(w * b), q - SCALE], fill=c + (255,))
    return im


def ribbon(size=(512, 32)):
    """The LED ribbon as it ran in the 2026 game pictures: ticketmaster in white on blue, CSX in white on purple. Drawn in
    the upper half's place of the old picture, the whole height used."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(im)
    n = 8
    csx = _mark("csx", (255, 255, 255))
    csx = csx.crop((int(csx.width * 0.19), int(csx.height * 0.13), int(csx.width * 0.80), int(csx.height * 0.69)))
    tm = _mark("ticketmaster", (255, 255, 255))
    for i in range(n):
        x0, x1 = W * i // n, W * (i + 1) // n
        blue = i < n // 2
        for x in range(x0, x1, SCALE):
            t = 0.5 - 0.5 * np.cos(2 * np.pi * (x - x0) / (x1 - x0))
            a, b = ((30, 62, 226), (62, 104, 250)) if blue else ((92, 62, 190), (128, 96, 226))
            d.rectangle([x, 0, x + SCALE, H], fill=tuple(int(u + (v - u) * t) for u, v in zip(a, b)))
        _place(im, tm if blue else csx, (x0, 0, x1, H), 0.70)
    return im


def steel(size=32):
    """Painted steel (the boards' legs, the light masts, the crane's weights): mid grey."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (150, 154, 158))
    d = ImageDraw.Draw(im)
    for k in range(0, S, S // 4):
        d.line([k, 0, k, S], fill=(126, 130, 134), width=SCALE)
    return im


#: the modern LED-board face (Chakra Petch Bold, OFL); the authored PNG ships, so a machine without the face falls
#: back to the venue's plain Roboto Condensed Bold when the art is regenerated
CHAKRA_FONT = "/home/noah/.local/share/fonts/Chakra Petch/ChakraPetch-Bold.ttf"


def board_font(px):
    try:
        return ImageFont.truetype(CHAKRA_FONT, px)
    except OSError:
        return font(px)


def _board_text(word, colour, px):
    f = board_font(px)
    w = int(ImageDraw.Draw(Image.new("L", (1, 1))).textlength(word, font=f))
    im = Image.new("RGBA", (w + 8, int(px * 1.3)), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((4, 0), word, font=f, fill=colour + (255,))
    return im.crop(im.getbbox())


def _board_fit(im, max_w, max_h):
    s = min(max_w / im.width, max_h / im.height)
    return im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)


def _board_spaced(word, colour, px, gap):
    f = board_font(px)
    parts = []
    for ch in word:
        w = int(ImageDraw.Draw(Image.new("L", (1, 1))).textlength(ch, font=f))
        im = Image.new("RGBA", (w + 8, int(px * 1.3)), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((4, 0), ch, font=f, fill=colour + (255,))
        parts.append(im.crop(im.getbbox()))
    total = sum(p.width for p in parts) + gap * (len(parts) - 1)
    h = max(p.height for p in parts)
    out = Image.new("RGBA", (total, h), (0, 0, 0, 0))
    x = 0
    for p in parts:
        out.paste(p, (x, 0), p)
        x += p.width + gap
    return out


def board_panels(size=(256, 256)):
    """The end boards' four side panels (the 2026 game pictures): left column the two dark slate stat panels (left panel
    above, right panel below) with the club's head and name and the black window ``adjust_digits`` fills with the game's own
    score and clock, right column the partner panels: EverBank over Coca-Cola, and the club's teal over Bud Light."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(im)
    h, w = H // 2, W // 2
    for k in range(2):
        y = k * h
        for r in range(0, h, SCALE):
            t = r / h
            d.rectangle([0, y + r, w - 1, y + r + SCALE], fill=tuple(int(a + (b - a) * t) for a, b in zip((62, 66, 80), (44, 47, 58))))
        d.rectangle([int(w * 0.05), y + int(h * 0.20), int(w * 0.95), y + int(h * 0.48)], fill=(5, 6, 9))
        d.rectangle([int(w * 0.05), y + int(h * 0.05), int(w * 0.95), y + int(h * 0.17)], fill=(0, 116, 132) if k else (24, 26, 33))
        _place(im, _mark("jaguars"), (int(w * 0.05), y + int(h * 0.05), int(w * 0.95), y + int(h * 0.17)), 0.80)
        _place(im, _mark("head"), (int(w * 0.10), y + int(h * 0.52), int(w * 0.90), y + int(h * 0.97)), 0.96)
    cuts = h // 3
    d.rectangle([w, 0, W, cuts], fill=(244, 244, 246))
    _place(im, _mark("everbank"), (w, 0, W, cuts), 0.86)
    d.rectangle([w, cuts, W, h - 1], fill=(228, 20, 34))
    _place(im, _mark("cocacola"), (w, cuts, W, h), 0.84)
    d.rectangle([w, h, W, h + h // 2], fill=(0, 150, 164))
    _place(im, _mark("head"), (w, h, W, h + h // 2), 0.86)
    d.rectangle([w, h + h // 2, W, H], fill=(22, 24, 44))
    _place(im, _mark("budlight", (255, 255, 255)), (w, h + h // 2, W, H), 0.84)
    return im


def letters(size=(256, 32)):
    """The venue's own sign over the boards: the bank's mark and name (its official file, white) and Stadium after it in the
    same thin face, as on the 2026 pictures."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    m = _mark("everbank", (236, 240, 246))
    h = int(H * 0.74)
    m = m.resize((int(m.width * h / m.height), h), Image.LANCZOS)
    f = ImageFont.truetype("/usr/share/fonts/Lato-Light.ttf", int(h * 1.12))
    d = ImageDraw.Draw(im)
    tw = int(d.textlength("Stadium", font=f))
    k = min(1.0, W * 0.98 / (m.width + h * 0.45 + tw))
    line = Image.new("RGBA", (int(m.width + h * 0.45 + tw) + 4, H), (0, 0, 0, 0))
    line.paste(m, (0, (H - h) // 2), m)
    ImageDraw.Draw(line).text((int(m.width + h * 0.45), H // 2), "Stadium", font=f, fill=(236, 240, 246, 255), anchor="lm")
    line = line.resize((int(line.width * k), int(H * k)), Image.LANCZOS)
    im.paste(line, ((W - line.width) // 2, (H - line.height) // 2), line)
    return im


def cloth(size=(64, 64)):
    """The big charcoal cloths over the stripped upper deck. Their sponsor names cannot be read sharply on any picture, so
    none is drawn."""
    S = size[0] * SCALE
    im = Image.new("RGB", (S, S), (76, 74, 84))
    d = ImageDraw.Draw(im)
    for k in range(1, 4):
        d.line([S * k // 4, 0, S * k // 4, S], fill=(66, 64, 74), width=SCALE)
    d.rectangle([0, 0, S, SCALE], fill=(104, 102, 110))
    d.rectangle([0, S - SCALE, S, S], fill=(104, 102, 110))
    return im


def flat(rgb, size=16, dark=0.9):
    """One painted steel tone, a darker lower edge."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), rgb)
    ImageDraw.Draw(im).rectangle([0, S * 3 // 4, S, S], fill=tuple(int(v * dark) for v in rgb))
    return im


def windows(size=(128, 128)):
    """The club levels under the upper fascias (the 2026 game pictures). Upper half, the west side: the press level's windows,
    a grey strip and the lower row of openings; lower half, the east side: one row of dark openings between concrete posts
    under a deep dark soffit."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (28, 30, 34))
    d = ImageDraw.Draw(im)
    h = H // 2
    r = rng(29)
    for x in range(0, W, W // 8):
        for y0, y1, base_ in ((0.04, 0.36, (52, 58, 66)), (0.56, 0.94, (36, 39, 44))):
            t = int(r.integers(-10, 16))
            d.rectangle([x + SCALE, int(h * y0), x + W // 8 - SCALE, int(h * y1)], fill=tuple(int(v + t) for v in base_))
    d.rectangle([0, int(h * 0.38), W, int(h * 0.54)], fill=(96, 98, 104))
    d.rectangle([0, int(h * 0.94), W, h], fill=(150, 150, 148))
    d.rectangle([0, h, W, H], fill=(24, 25, 29))
    d.rectangle([0, h, W, h + int(h * 0.30)], fill=(52, 54, 58))
    for x in range(0, W, W // 4):
        d.rectangle([x, h + int(h * 0.30), x + SCALE * 2, H], fill=(118, 118, 116))
    d.rectangle([0, h + int(h * 0.90), W, H], fill=(150, 150, 148))
    return im


def facade(size=128):
    """The building (the orthophoto and the 2010 to 2020 exteriors): pale grey concrete levels, the ramps' dark bands and
    the concourses' openings."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (206, 204, 198))
    d = ImageDraw.Draw(im)
    for k in range(3):
        y = int(S * (0.1 + 0.28 * k))
        d.rectangle([0, y, S, y + int(S * 0.1)], fill=(44, 56, 64))
    for x in range(0, S, S // 4):
        d.rectangle([x, int(S * 0.22), x + int(S * 0.12), int(S * 0.36)], fill=(74, 84, 90))
    for x in range(0, S, S // 8):
        d.line([x, 0, x, S], fill=(186, 184, 178), width=max(1, SCALE // 2))
    return im


def board_back(size=64):
    """The boards' housings behind the screens: dark grey metal panels with their seams."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (54, 58, 62))
    d = ImageDraw.Draw(im)
    for x in range(0, S, S // 4):
        d.line([x, 0, x, S], fill=(44, 48, 52), width=SCALE)
    for y in range(0, S, S // 2):
        d.line([0, y, S, y], fill=(46, 50, 54), width=max(1, SCALE // 2))
    return im


def riser(size=64):
    """The stripped 400 level (2026): bare concrete treads and risers, the seats' anchor holes in rows, stained."""
    S = size * SCALE
    r = rng(81)
    n = _blur(r.random((S // 4, S // 4)), 2)
    n = np.kron((n - n.min()) / max(1e-6, n.max() - n.min()), np.ones((4, 4)))
    a = np.dstack([166 + 22 * n, 164 + 22 * n, 158 + 20 * n])
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for k in range(4):
        y = int(S * k / 4)
        d.rectangle([0, y, S, y + int(S * 0.07)], fill=(120, 118, 112))
        for x in range(SCALE * 3, S, SCALE * 8):
            d.rectangle([x, y + int(S * 0.12), x + SCALE, y + int(S * 0.12) + SCALE], fill=(96, 94, 90))
    return im


def deck(size=32):
    """The north pool deck: light concrete pavers."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (210, 206, 196))
    d = ImageDraw.Draw(im)
    for k in range(0, S, S // 4):
        d.line([k, 0, k, S], fill=(190, 186, 176), width=max(1, SCALE // 2))
        d.line([0, k, S, k], fill=(190, 186, 176), width=max(1, SCALE // 2))
    return im


def water(size=32):
    """The pools' water (the 2025 orthophoto: light blue)."""
    S = size * SCALE
    r = rng(83)
    n = _blur(r.random((S // 2, S // 2)), 1)
    n = np.kron((n - n.min()) / max(1e-6, n.max() - n.min()), np.ones((2, 2)))
    a = np.dstack([70 + 30 * n, 168 + 30 * n, 206 + 24 * n])
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def drained(size=32):
    """The drained pools (2026): pale grey plaster with a dark drain line."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (178, 184, 186))
    d = ImageDraw.Draw(im)
    d.line([0, S // 2, S, S // 2], fill=(110, 116, 118), width=SCALE)
    return im


def _mesh(size, colour, cell, width, alpha=255, frame=None):
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for k in range(-H, W + H, cell * SCALE):
        d.line([k, H, k + H, 0], fill=colour + (alpha,), width=width * SCALE)
        d.line([k, 0, k + H, H], fill=colour + (alpha,), width=width * SCALE)
    if frame:
        d.rectangle([0, 0, W - 1, H - 1], outline=frame + (255,), width=SCALE * 2)
    return im


def fence(size=(64, 32)):
    """Site fencing round the closed pool deck: a dark mesh on posts with a teal screen along its middle."""
    im = _mesh(size, (40, 44, 48), 3, 1, 230)
    d = ImageDraw.Draw(im)
    W, H = im.size
    d.rectangle([0, int(H * 0.35), W, int(H * 0.65)], fill=(0, 92, 108, 235))
    for x in range(0, W, W // 4):
        d.rectangle([x, 0, x + SCALE * 2, H], fill=(70, 74, 78, 255))
    return im


def fabric(size=64):
    """Daily's Place's roof: white fabric panels with their seams."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (236, 236, 232))
    d = ImageDraw.Draw(im)
    for k in range(0, S, S // 4):
        d.line([k, 0, k, S], fill=(214, 214, 210), width=SCALE)
    return im


def truss(size=(32, 32)):
    """The canopy's steel trusses (2026): white-grey chords and a diagonal lattice the sky shows through."""
    im = _mesh(size, (214, 216, 218), 16, 2, 255, frame=(222, 224, 226))
    return im


def crane(size=(32, 32)):
    """The tower cranes' lattice (2026): yellow chords and bracing the sky shows through."""
    im = _mesh(size, (222, 168, 40), 16, 2, 255, frame=(240, 196, 30))
    return im


def cab(size=32):
    """A crane's cab: white with a dark window band."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (236, 234, 226))
    d = ImageDraw.Draw(im)
    d.rectangle([0, int(S * 0.2), S, int(S * 0.55)], fill=(40, 52, 64))
    return im


def roof(size=64):
    """The building's roofs round the bowl (the 2015 aerial and the orthophoto: white membrane with grey seams and the
    odd rooftop unit)."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (222, 222, 218))
    d = ImageDraw.Draw(im)
    for x in range(0, S, S // 8):
        d.line([x, 0, x, S], fill=(204, 204, 200), width=max(1, SCALE // 2))
    r = rng(73)
    for _k in range(3):
        x, y = int(r.integers(0, S - SCALE * 10)), int(r.integers(0, S - SCALE * 8))
        d.rectangle([x, y, x + SCALE * 9, y + SCALE * 6], fill=(168, 170, 172))
    return im


def drawings():
    return {
        "jx_seat_front": (seat(0.04, 11), (64, 128)), "jx_seat_mid": (seat(0.07, 12), (64, 128)),
        "jx_seat_back": (seat(0.10, 13), (64, 128)),
        "jx_concrete": (base.concrete(), (64, 64)), "jx_wall": (wall(), (32, 64)),
        "jx_wall_names": (wall_names(), (256, 128)), "jx_cloth": (cloth(), (64, 64)),
        "jx_pipe": (flat((238, 240, 244)), (16, 16)), "jx_beam": (flat((190, 190, 194), dark=0.74), (16, 16)),
        "jx_roof_edge": (flat((96, 98, 104)), (16, 16)),
        "LIGHT_jx_ribbon": (ribbon(), (512, 32)), "LIGHT_jx_glass": (windows(), (128, 128)),
        "LIGHT_jx_concourse": (base.concourse(), (128, 64)), "jx_portal": (base.vomitory(), (32, 32)),
        "jx_dark": (base.dark(), (32, 32)), "jx_black": (hr_art.black(), (32, 32)), "jx_steel": (steel(), (32, 32)),
        "LIGHT_jx_lights": (hr_art.lamps(), (64, 32)), "LIGHT_jx_board_panel": (board_panels(), (256, 256)),
        "jx_letters": (letters(), (256, 32)), "jx_facade": (facade(), (128, 128)), "jx_board_back": (board_back(), (64, 64)),
        "jx_roof": (roof(), (64, 64)), "jx_riser": (riser(), (64, 64)), "jx_deck": (deck(), (32, 32)),
        "jx_water": (water(), (32, 32)), "jx_drained": (drained(), (32, 32)), "jx_fence": (fence(), (64, 32)),
        "jx_fabric": (fabric(), (64, 64)), "jx_truss": (truss(), (32, 32)), "jx_crane": (crane(), (32, 32)),
        "jx_cab": (cab(), (32, 32)),         "jx_plaza": (base.plaza(), (32, 32)),
        "field/jx_grass": (hr_art.field_grass(), (128, 64)), "field/jx_grass_outside": (hr_art.field_outside(), (128, 128)),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--masters")
    ap.add_argument("--marks", required=True, help="the folder of official marks and picture cuts")
    a = ap.parse_args(argv)
    global MARKS
    MARKS = Path(a.marks)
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
    (out / "art.json").write_text(json.dumps(dict(schema="nfl2k5_everbank_model_art/v1", art=manifest), indent=1) + "\n")
    print("EVERBANK_ART_OK", len(manifest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
