#!/usr/bin/env python3
"""Draw the Levi's Stadium model's art (job st2, 2026-09-25): deterministic, procedural, plain type only.

  python3 tools/nfl2k5_levis_model_art.py OUT_DIR --marks MARKS_DIR [--masters MASTER_DIR]

Every texture is drawn at 4x its game size and reduced (the 4x drawings are the 2K5 Edition pack's masters). Nothing is
generated with an image model, and no logo is drawn by hand: b81, the names and logos come from ``--marks``, the companies'
own files and straightened photo crops of the real signs (listed in the stadium's notes); the only plain type is the LED
ribbon's slogan (Roboto Condensed Bold, Apache 2.0).
Tones are measured from the reference photos (Commons: "Levi's Stadium interior 1" and "2" (2014-08-12), "Levi's
Stadium panorama" (2014), "Levis stadium panorama" (2019-11-07), "Super Bowl LX first quarter crowd view" (2026-02-08),
"Levi's Stadium 2026 FIFA World Cup Australia v. Paraguay" (2026-06-25), "View of Levi's Stadium from parking lot"
(2014), the 2016 satellite view): the 49ers-red seats on every level, the red field wall, the suite tower's glass and
white slabs, the teal press level, the solar roof, the white steel light trusses and frames, the grey precast west
facade, the natural grass mown in bands, the dry golden ground and the brown hills of the Diablo Range.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nfl2k5_highmark_model_art as base  # noqa: E402

SCALE = base.SCALE
rng, _blur, reduce, font, _text, _row = base.rng, base._blur, base.reduce, base.font, base._text, base._row
RED = (152, 20, 38)                               # the stadium's painted red on the 2020 pictures, out of the haze
MARKS = None                                      # the folder of logo files and photo crops (--marks)


def mark(name, height, recolour=None):
    """A logo file from the marks folder at ``height`` pixels; ``recolour`` maps its pixels (an (h, w, 4) array) in place."""
    im = Image.open(MARKS / f"{name}.png").convert("RGBA")
    if recolour is not None:
        a = np.array(im)
        recolour(a)
        im = Image.fromarray(a)
    im = im.crop(im.getchannel("A").getbbox())
    return im.resize((max(1, round(im.width * height / im.height)), height), Image.LANCZOS)


def all_white(a):
    a[..., :3] = 255


def united_white(a):
    """The airline's mark in white: the globe's white lines let the ground through."""
    a[a[..., :3].min(axis=2) > 200, 3] = 0
    a[..., :3] = 255


def painted(name, size, ground=RED, ink=(226, 224, 220), lo=0.35, hi=0.75):
    """A straightened photo strip of white letters on red as two clean paints: the letters are the photo's own shapes."""
    a = np.asarray(Image.open(MARKS / f"{name}.png").convert("RGB")).astype(np.float32)
    g = a[..., 1]
    base_, top = np.median(g, axis=0, keepdims=True), np.percentile(g, 99)
    base_ = np.minimum(base_, np.percentile(g, 60))
    t = np.clip(((g - base_) / np.maximum(top - base_, 1.0) - lo) / (hi - lo), 0, 1)
    t[:max(1, len(t) // 10)] = 0
    t[-max(1, len(t) // 10):] = 0
    t[:, :24] = 0
    t[:, -40:] = 0
    out = np.array(ground, np.float32) + (np.array(ink, np.float32) - np.array(ground, np.float32)) * t[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).resize((size[0] * SCALE, size[1] * SCALE), Image.LANCZOS), t


NINERS = dict(red=(170, 0, 0), gold=(173, 153, 93), white=(255, 255, 255), black=(16, 16, 18))


def seat(p_grey, seed, size=(64, 128)):
    """One section per u repeat, 21 rows per v repeat (the retail convention), the aisle steps at u = 0. The seats are
    49ers red on every level (the 2014 and 2019 photos), with a few faded or dark seats scattered through them
    (``p_grey``), a little more toward the back of each tier."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (70, 64, 64))
    d = ImageDraw.Draw(im)
    r = rng(seed)
    rows = 21
    rh = H / rows
    pitch = SCALE * 5
    cols = W // pitch
    for k in range(rows):
        y0 = int(k * rh)
        d.rectangle([0, y0, W, y0 + int(rh * 0.16)], fill=(168, 166, 162))
        d.rectangle([0, y0 + int(rh * 0.16), W, y0 + int(rh * 0.30)], fill=(62, 50, 50))
        for c in range(cols):
            x = c * pitch
            basec = (120, 40, 44) if r.random() < p_grey else (178, 22, 30)
            tone = int(r.integers(-10, 11))
            fill = tuple(int(np.clip(v + tone, 0, 255)) for v in basec)
            d.rectangle([x + SCALE, y0 + int(rh * 0.30), x + pitch - SCALE, y0 + int(rh * 0.94)], fill=fill)
    aisle = int(round(W * 0.16 / 2))
    for x0, x1 in ((0, aisle), (W - aisle, W)):
        d.rectangle([x0, 0, x1, H], fill=(176, 174, 170))
    for k in range(rows * 2):
        y = int(k * rh / 2)
        for x0, x1 in ((0, aisle), (W - aisle, W)):
            d.line([x0, y, x1, y], fill=(126, 124, 120), width=SCALE)
    return im


def wall_word(name):
    """The mask of one of the field wall's two inscriptions out of its straightened photo strip."""
    a = np.asarray(Image.open(MARKS / f"{name}.png").convert("RGB")).astype(np.float32)
    lo, hi = np.percentile(a[..., 1], (12, 96))
    word = Image.fromarray((np.clip(((a[..., 1] - lo) / (hi - lo) - 0.35) / 0.35, 0, 1) * 255).astype(np.uint8))
    if name == "faithful_raw":                               # a camera hangs in front of the first A: BAY's own A stands in
        word.paste(word.crop((880, 0, 946, word.height)).resize((76, word.height), Image.LANCZOS), (70, 0))
    return word


def wall(size=(512, 32)):
    """The field wall as in the 2026 season (SOURCED: the television pictures): black cloth, dark red bands, the club's words in red;
    the letters' shapes are the 2020 wall's (FAITHFUL TO THE BAY, HOME OF THE FAITHFUL), straightened from the photos."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (30, 30, 33))
    d = ImageDraw.Draw(im)
    for k, name in enumerate(("faithful_raw", "home_raw")):
        word = wall_word(name)
        w = int(W * 0.30)
        h = int(H * 0.52)
        word = word.resize((w, h), Image.LANCZOS)
        x = int(W * (0.10 + 0.5 * k))
        im.paste(Image.new("RGB", (w, h), (156, 22, 40)), (x, int(H * 0.20)), word)
        for y in (0.26, 0.42, 0.58):
            x0, x1 = (x + w + SCALE * 6) % W, int(W * (0.10 + 0.5 * (k + 1))) - SCALE * 6
            for a0, a1 in (((x0, x1),) if x1 <= W else ((x0, W), (0, x1 - W))):
                d.rectangle([a0, int(H * y), a1, int(H * (y + 0.08))], fill=(140, 20, 36))
    d.rectangle([0, int(H * 0.86), W, H], fill=(22, 22, 24))
    return im


def ribbon(size=(512, 16)):
    """The LED ribbons as in the 2026 season (SOURCED: the television pictures): United's name and its slogan on light blue."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (20, 118, 196))
    for k in range(2):
        u = mark("united", int(H * 0.56), united_white)
        x = int(W * (0.5 * k + 0.04))
        im.paste(u, (x, (H - u.height) // 2), u)
        t = _row([_text("GOOD LEADS THE WAY", (255, 255, 255))], int(W * 0.30), H, 0, 0.62)
        im.paste(t, (int(W * (0.5 * k + 0.17)), 0), t)
    return im


def band(name, size):
    """One of the tower's red bands: the champions' years and the retired numbers, or HOME OF THE FAITHFUL and the names,
    straightened from the photo and put in clean paint."""
    im, _t = painted(name, size)
    return im


def tunnel_sign(size=(256, 128)):
    """The players' ways' red roof with the white Levi's mark, LEVI'S STADIUM on its front edge (SOURCED: the 2026 pictures)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (150, 28, 48))
    d = ImageDraw.Draw(im)
    w = mark("levis", int(H * 0.46), all_white).resize((int(W * 0.62), int(H * 0.36)), Image.LANCZOS)
    im.paste(w, ((W - w.width) // 2, int(H * 0.18)), w)
    d.rectangle([0, int(H * 0.75), W, H], fill=(132, 20, 40))
    t = stadium_words(int(H * 0.15))
    im.paste(t, ((W - t.width) // 2, int(H * 0.80)), t)
    return im


def _stadium_mask():
    """STADIUM as the sign over the board writes it: its warm white letters off the grey sky (the 2020 photo)."""
    a = np.asarray(Image.open(MARKS / "sign_raw.png").convert("RGB")).astype(np.float32)
    k = a.shape[1] / 1050.0
    a = a[int(88 * k):int(176 * k), int(512 * k):int(982 * k)]
    t = np.clip((a[..., 0] - a[..., 2] + 9.0) / 10.0, 0, 1) * np.clip((a[..., 1] - 165) / 25, 0, 1)
    m = Image.fromarray((t * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(7)).resize((t.shape[1] * 4, t.shape[0] * 4), Image.BICUBIC)
    return m.filter(ImageFilter.GaussianBlur(5)).point(lambda v: max(0, min(255, (v - 96) * 4)))


def stadium_words(height):
    """LEVI'S STADIUM in white: the word out of the company's own mark, STADIUM from the real sign."""
    lev = Image.open(MARKS / "levis.png").convert("RGBA").getchannel("A")
    a = np.asarray(lev)
    h, w = a.shape
    word = 255 - a[int(h * 0.24):int(h * 0.64), int(w * 0.10):int(w * 0.90)]
    lev = Image.fromarray(word)
    lev = lev.crop(lev.point(lambda v: 255 if v > 128 else 0).getbbox())
    st = _stadium_mask()
    st = st.crop(st.point(lambda v: 255 if v > 128 else 0).getbbox())
    lev = lev.resize((round(lev.width * height / lev.height), height), Image.LANCZOS)
    h2 = int(height * 0.92)
    st = st.resize((round(st.width * h2 / st.height), h2), Image.LANCZOS)
    m = Image.new("L", (lev.width + st.width + height // 3, height), 0)
    m.paste(lev, (0, 0))
    m.paste(st, (lev.width + height // 3, height - h2))
    out = Image.new("RGBA", m.size, (240, 240, 238, 0))
    out.putalpha(m)
    return out


def end_signs(size=(256, 64)):
    """The fixed signs under the lower ribbon behind the goals (SOURCED: the 2026 pictures), white on black: Delta Dental and
    Verizon, U.S. Bank and NetApp."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (38, 38, 42))
    h = H // 2

    def dd(a):
        white_ = (a[..., 0] > 200) & (a[..., 2] > 200)
        a[..., 3] = np.where(white_, 255, 0)
        a[..., :3] = 255

    def usb(a):
        a[a[..., 2].astype(int) > a[..., 0].astype(int) + 20, :3] = 255

    def put(t, cx, row, ww, hh):
        t = t.copy()
        t.thumbnail((int(W * ww), int(h * hh)), Image.LANCZOS)
        im.paste(t, (int(W * cx) - t.width // 2, row * h + (h - t.height) // 2), t)
    put(mark("delta_dental_white", h, dd), 0.27, 0, 0.48, 0.62)
    put(mark("verizon", h, all_white), 0.76, 0, 0.38, 0.62)
    put(mark("us_bank", h, usb), 0.24, 1, 0.42, 0.66)
    n = np.array(Image.open(MARKS / "netapp.png").convert("RGBA"))
    cut_ = int(n.shape[0] * 0.72)
    sym, word = n[:cut_], n[cut_:]
    sym[..., :3] = (226, 170, 60)
    word[..., :3] = 255
    word[:, int(word.shape[1] * 0.93):, 3] = 0
    for a, cx, ww, hh in ((sym, 0.56, 0.08, 0.50), (word, 0.78, 0.32, 0.50)):
        t = Image.fromarray(a)
        put(t.crop(t.getchannel("A").getbbox()), cx, 1, ww, hh)
    return im


def partners(size=(512, 32)):
    """The partners' panel under the east truss, cut from the photo of the real one (2020), the sky behind it let through."""
    a = np.asarray(Image.open(MARKS / "partners_raw.png").convert("RGB")).astype(np.float32)
    a = a[18:88]
    sky = np.median(a.reshape(-1, 3), axis=0)
    d = np.abs(a - sky).max(axis=2)
    alpha = np.clip((d - 24) / 24, 0, 1)
    warm = (a.min(axis=2) > 205)                             # the white posts and rails behind the net are not part of the signs
    alpha[warm] = 0
    im = Image.fromarray(np.dstack([a, alpha * 255]).clip(0, 255).astype(np.uint8), "RGBA")
    return im.resize((size[0] * SCALE, size[1] * SCALE), Image.LANCZOS)


def loge_glass(size=(128, 32)):
    """The suites between the 200 level and the loge rows: open boxes under a dark ceiling with warm lights (the 2026 pictures)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (30, 30, 34))
    d = ImageDraw.Draw(im)
    r = rng(83)
    for k in range(8):
        x = W * k // 8
        d.rectangle([x, 0, x + SCALE, H], fill=(96, 96, 98))
        d.polygon([(x + SCALE * 3, int(H * 0.10)), (x + SCALE * 13, int(H * 0.10)), (x + SCALE * 11, int(H * 0.34)), (x + SCALE * 5, int(H * 0.34))],
                  fill=(214, 166, 84))
        for _ in range(4):
            q = x + int(r.integers(2, 14)) * SCALE
            d.rectangle([q, int(H * 0.60), q + SCALE, H], fill=(150, 30, 40) if r.random() < 0.6 else (150, 140, 130))
    d.rectangle([0, int(H * 0.86), W, H], fill=(120, 122, 124))
    return im


def flat(colour, size=16, spread=5, seed=71):
    S = size * SCALE
    a = np.array(colour, np.float32) + rng(seed).normal(0, spread, (S // 8, S // 8, 1))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).resize((S, S), Image.BICUBIC)


def club(size=(256, 64)):
    """The club's glass wall behind the west 200 level: white and red wall parts, dark doors, blue-lit glass (the 2020 photo)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (44, 52, 60))
    d = ImageDraw.Draw(im)
    r = rng(77)
    x = 0
    while x < W:
        w = int(SCALE * r.integers(18, 40))
        d.rectangle([x, 0, x + w, H], fill=[(44, 52, 60), (60, 74, 86), (186, 188, 188), (108, 22, 36), (36, 40, 46)][int(r.integers(0, 5))])
        for q in range(x, x + w, SCALE * 7):
            d.rectangle([q, 0, q + SCALE, H], fill=(110, 116, 122))
        x += w
    d.rectangle([0, 0, W, int(H * 0.10)], fill=(70, 72, 76))
    d.rectangle([0, int(H * 0.72), W, int(H * 0.76)], fill=(170, 174, 178))
    return im


def round_sign(size=(64, 64), back=False):
    """The round sign beside the north board: the club's mark on red in a white ring; its back is a plain grey disc."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([0, 0, W - 1, H - 1], fill=(150, 152, 154, 255) if back else (236, 238, 240, 255))
    if not back:
        k = int(W * 0.06)
        d.ellipse([k, k, W - k, H - k], fill=(170, 0, 0, 255))
        t = mark("SF_logo_nfl", int(H * 0.44))
        t.thumbnail((int(W * 0.78), H), Image.LANCZOS)
        im.paste(t, ((W - t.width) // 2, (H - t.height) // 2), t)
    return im


def suites(size=(128, 64)):
    """The suite levels' glass behind the balconies: dark tinted glass with warm lights and people inside, a white slab
    edge along the top (the 2014 tower photo)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (30, 36, 44))
    d = ImageDraw.Draw(im)
    r = rng(51)
    for y in range(int(H * 0.12), H):
        t = (y - H * 0.12) / (H * 0.88)
        c = tuple(int(a + (b - a) * t) for a, b in zip((52, 60, 70), (24, 28, 34)))
        d.line([0, y, W, y], fill=c)
    d.rectangle([0, 0, W, int(H * 0.12)], fill=(222, 222, 218))
    for x in range(SCALE * 2, W, SCALE * 10):
        d.rectangle([x, int(H * 0.16), x + SCALE * 4, int(H * 0.16) + SCALE * 2], fill=(255, 230, 186))
    for x in range(0, W, SCALE * 16):
        d.rectangle([x, int(H * 0.12), x + SCALE, H], fill=(84, 88, 94))
    for _ in range(18):
        x = int(r.integers(0, W - SCALE * 3))
        hh = int(SCALE * r.integers(5, 9))
        c = NINERS["red"] if r.random() < 0.5 else (int(r.integers(50, 90)),) * 3
        d.rectangle([x, H - hh - SCALE * 2, x + SCALE * 2, H - SCALE * 2], fill=c)
    return im


def press(size=(128, 32)):
    """The press level at the tower's top: a band of teal-tinted glass (the 2014 photos), mullions every few metres."""
    W, H = size[0] * SCALE, size[1] * SCALE
    a = np.zeros((H, W, 3), np.float32)
    g = np.linspace(0.0, 1.0, H)[:, None]
    for k, (lo, hi) in enumerate(zip((70, 118, 124), (40, 84, 92))):
        a[..., k] = lo + (hi - lo) * g
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for x in range(0, W, SCALE * 6):
        d.rectangle([x, 0, x + SCALE // 2, H], fill=(150, 170, 172))
    d.rectangle([0, 0, W, SCALE * 2], fill=(200, 204, 206))
    return im


def balcony(size=(64, 16)):
    """A suite balcony's railing: glass (alpha) with a white top rail and posts."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (170, 184, 196, 96))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, int(H * 0.18)], fill=(236, 236, 234, 255))
    for x in range(0, W, W // 4):
        d.rectangle([x, 0, x + SCALE, H], fill=(210, 212, 214, 255))
    return im


def white(size=32):
    """White painted steel and slab edges (the tower's floors, the frames)."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (226, 226, 222))
    d = ImageDraw.Draw(im)
    d.line([0, S - SCALE, S, S - SCALE], fill=(190, 190, 186), width=SCALE)
    return im


def solar(size=64):
    """The tower roof's photovoltaic panels from above: dark blue cells in rows with light seams (the 2016 satellite
    view: a long dark striped roof on the west side)."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (34, 44, 70))
    d = ImageDraw.Draw(im)
    for y in range(0, S, SCALE * 8):
        d.rectangle([0, y, S, y + SCALE], fill=(150, 156, 166))
    for x in range(0, S, SCALE * 4):
        d.line([x, 0, x, S], fill=(46, 58, 88), width=max(1, SCALE // 2))
    return im


def green(size=64):
    """The green roof beside the solar panels (27,000 sq ft; the Faithful Farm since 2016)."""
    S = size * SCALE
    r = rng(61)
    n = _blur(r.random((S, S)), 3)
    n = (n - n.min()) / max(1e-6, n.max() - n.min())
    a = np.dstack([96 + 40 * n, 124 + 40 * n, 64 + 20 * n])
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for y in range(0, S, S // 6):
        d.line([0, y, S, y], fill=(150, 140, 110), width=SCALE)
    return im


def roof_under(size=64):
    """The tower roof's underside over the press level: white panels with dark joints."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (206, 208, 210))
    d = ImageDraw.Draw(im)
    for k in range(0, S, S // 4):
        d.line([k, 0, k, S], fill=(150, 152, 156), width=SCALE)
    return im


def truss(size=(64, 32)):
    """The light trusses on the east rim and the tower roof: white steel lattice (chords and X bracing) with the sky
    through it (alpha; the 2014 interior photos)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = (232, 232, 230, 255)
    t = SCALE * 3
    d.rectangle([0, 0, W, t], fill=c); d.rectangle([0, H - t, W, H], fill=c)
    for x in range(0, W + 1, W // 2):
        d.rectangle([x - t // 2, 0, x + t // 2, H], fill=c)
    for x0 in range(0, W, W // 2):
        d.line([x0, 0, x0 + W // 2, H], fill=c, width=t // 2)
        d.line([x0, H, x0 + W // 2, 0], fill=c, width=t // 2)
    return im


def frame(size=(64, 64)):
    """The thin tubes between the outer posts (the June 2026 picture from the east): crossed braces and one rail, all else open
    (alpha); one floor high, two bays wide."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (214, 216, 216, 0))
    d = ImageDraw.Draw(im)
    c = (226, 228, 228, 255)
    d.line([0, H, W // 2, 0], fill=c, width=SCALE * 2)
    d.line([W // 2, 0, W, H], fill=c, width=SCALE * 2)
    d.rectangle([0, int(H * 0.80), W, int(H * 0.80) + SCALE], fill=c)
    return im


def lamps(size=(64, 32)):
    """The LED floodlights on the trusses: bright lamps in a dark frame."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (30, 32, 36))
    d = ImageDraw.Draw(im)
    for x in range(SCALE * 2, W, SCALE * 8):
        d.rectangle([x, int(H * 0.25), x + SCALE * 5, int(H * 0.75)], fill=(255, 252, 244))
    return im


def black(size=32):
    """The boards' housings: near black with faint panel seams."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (14, 15, 17))
    d = ImageDraw.Draw(im)
    for k in range(0, S, S // 4):
        d.line([k, 0, k, S], fill=(26, 27, 30), width=SCALE // 2)
        d.line([0, k, S, k], fill=(26, 27, 30), width=SCALE // 2)
    return im


def steel(size=32):
    S = size * SCALE
    return Image.new("RGB", (S, S), (200, 202, 204))


def board_panels(size=(64, 128)):
    """The boards' side panels: red, a black window with the score, the club's mark below it."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (164, 4, 16))
    d = ImageDraw.Draw(im)
    d.rectangle([int(W * 0.05), int(H * 0.10), int(W * 0.95), int(H * 0.40)], fill=(8, 8, 10))
    t = mark("SF_logo_nfl", int(H * 0.40))
    t.thumbnail((int(W * 0.86), int(H * 0.40)), Image.LANCZOS)
    im.paste(t, ((W - t.width) // 2, int(H * 0.70) - t.height // 2), t)
    return im


def sign(size=(256, 64), back=False):
    """The sign over the boards and on the west face: the company's own red mark, STADIUM in white as on the real one; its back is
    the same outline in grey."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    lev = mark("levis", H)
    if lev.width > W * 0.46:
        lev = lev.resize((int(W * 0.46), H), Image.LANCZOS)
    body = Image.new("L", lev.size, 0)                         # the mark's cut-out letters are white on the sign
    a = np.asarray(lev.getchannel("A"))
    for y in range(a.shape[0]):
        x = np.flatnonzero(a[y] > 128)
        if len(x):
            ImageDraw.Draw(body).line([int(x[0]), y, int(x[-1]), y], fill=255)
    edge = np.asarray(body).copy()
    foot = int(H * 0.80)
    edge[foot:] = a[foot:]
    im.paste(Image.new("RGBA", lev.size, (240, 240, 238, 255)), (0, 0), Image.fromarray(edge))
    red_ = np.asarray(lev).copy()
    red_[..., :3] = (198, 16, 46)
    red_ = Image.fromarray(red_)
    im.paste(red_, (0, 0), red_)
    st = _stadium_mask()
    st = st.crop(st.point(lambda v: 255 if v > 128 else 0).getbbox()).resize((int(W * 0.49), int(H * 0.42)), Image.LANCZOS)
    edge = Image.new("L", (st.width + SCALE * 4, st.height + SCALE * 4), 0)      # the letters' dark red sides (the 2026 pictures)
    edge.paste(st, (SCALE * 2, SCALE * 2))
    edge = edge.filter(ImageFilter.MaxFilter(SCALE * 2 + 1))
    im.paste(Image.new("RGBA", edge.size, (96, 20, 32, 255)), (int(W * 0.49) - SCALE * 2, int(H * 0.27) - SCALE * 2), edge)
    im.paste(Image.new("RGBA", st.size, (240, 240, 238, 255)), (int(W * 0.49), int(H * 0.27)), st)
    if back:
        # from behind: one plain dark steel tray, a little inside the letters' outline, so no mirrored words show
        al = np.asarray(im.getchannel("A")) > 128
        solid = np.zeros_like(al)
        for x in range(al.shape[1]):
            y = np.flatnonzero(al[:, max(0, x - SCALE * 5):x + SCALE * 5 + 1].any(axis=1))
            if len(y):
                solid[y[0] + SCALE:max(y[0] + SCALE, y[-1] - SCALE + 1), x] = True
        im = Image.merge("RGBA", [Image.new("L", im.size, v) for v in (70, 72, 78)] + [Image.fromarray((solid * 255).astype(np.uint8))])
    return im


def facade(size=128):
    """The suite tower outside, three cells side by side (the 2014 and 2019 pictures from the west lots): the light louvred panels
    between white battens with the slot windows at their end (u 0 to 0.5), an open stair with its floors (0.5 to 0.75), the dark
    glass of the tower's ends (0.75 to 1)."""
    S = size * SCALE
    r = rng(71)
    im = Image.new("RGB", (S, S), (190, 192, 192))
    d = ImageDraw.Draw(im)
    for k in range(5):
        x0, x1 = S // 2 * k // 5, S // 2 * (k + 1) // 5
        tone = int(r.integers(-6, 7))
        d.rectangle([x0, 0, x1, S], fill=(216 + tone, 214 + tone, 206 + tone))
        for y in range(0, S, SCALE * 2):
            d.line([x0, y, x1, y], fill=(198 + tone, 196 + tone, 190 + tone), width=SCALE // 2)
        for y in range(S // 7, S, S // 7):
            d.line([x0, y, x1, y], fill=(156, 158, 160), width=SCALE // 2)
        d.rectangle([x0, 0, x0 + SCALE * 1.5, S], fill=(246, 246, 242))
    x0 = S // 2 * 4 // 5
    for y in range(int(S * 0.10), S, S // 14):
        d.rectangle([x0 + SCALE * 4, y, x0 + SCALE * 9, y + SCALE * 2], fill=(70, 74, 80))
    x0, x1 = S // 2, S * 3 // 4
    d.rectangle([x0, 0, x1, S], fill=(96, 98, 100))
    fl = S / 6
    for k in range(6):
        y = int(k * fl)
        d.rectangle([x0, y, x1, y + int(fl * 0.30)], fill=(74, 76, 80))
        d.line([x0, y + int(fl * 0.92), x1, y + int(fl * 0.40)] if k % 2 else [x0, y + int(fl * 0.40), x1, y + int(fl * 0.92)], fill=(150, 152, 152), width=SCALE * 2)
        d.rectangle([x0, y + int(fl * 0.86), x1, y + int(fl)], fill=(178, 180, 180))
    return im


def endglass(size=(32, 16)):
    """The suite tower's ends towards the field: black glass between slim white fins (the June 2026 picture from Gate A)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (28, 30, 35))
    d = ImageDraw.Draw(im)
    for k in range(4):
        d.rectangle([W * k // 4, 0, W * k // 4 + SCALE * 1.5, H], fill=(214, 216, 216))
    d.rectangle([0, 0, W, SCALE], fill=(48, 50, 56))
    return im


def floors(size=(64, 64)):
    """The end stands' open west sides (the June 2026 picture from Gate A): white slab edges and rails, dark concourses with the red
    walls and lamps behind; two floors high."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (48, 48, 54))
    d = ImageDraw.Draw(im)
    r = rng(77)
    for k in range(2):
        y = H * k // 2
        d.rectangle([int(W * 0.74), y, W, y + H // 2], fill=(104, 26, 34))
        d.rectangle([0, y, W, y + int(H * 0.08)], fill=(236, 236, 234))
        d.rectangle([0, y + int(H * 0.08), W, y + int(H * 0.13)], fill=(34, 36, 42))
        for _ in range(3):
            x = int(r.integers(0, W - SCALE * 6))
            d.rectangle([x, y + int(H * 0.15), x + SCALE * 5, y + int(H * 0.18)], fill=(228, 214, 180))
        d.rectangle([0, y + int(H * 0.38), W, y + int(H * 0.40)], fill=(214, 214, 212))
    d.rectangle([0, 0, SCALE * 4, H], fill=(236, 236, 234))
    return im


def curtain(size=128):
    """The glass curtain in the middle of the tower's west face (the 2014 and 2017 photos from the west lots): dark
    grey-blue glass on a grid of light mullions, a floor line every storey, the concourse's lights faint behind it."""
    S = size * SCALE
    r = rng(73)
    a = np.zeros((S, S, 3), np.float32)
    g = np.linspace(0.0, 1.0, S)[:, None]
    for k, (lo, hi) in enumerate(zip((132, 156, 160), (96, 122, 130))):
        a[..., k] = lo + (hi - lo) * g
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for y in range(0, S, S // 6):
        d.rectangle([0, y, S, y + SCALE * 2], fill=(176, 180, 184))
        for x in range(SCALE * 4, S, SCALE * 14):
            if r.random() < 0.4:
                d.rectangle([x, y + SCALE * 6, x + SCALE * 5, y + SCALE * 8], fill=(214, 200, 170))
    for x in range(0, S, S // 10):
        d.rectangle([x, 0, x + SCALE, S], fill=(160, 164, 170))
    return im


def banner(size=(128, 64)):
    """The two club banners on the west face (SOURCED: the 2023 picture): Levi's mark over FAITHFUL TO THE BAY, and over 49ERS. The
    words are the field wall's own (a straightened photograph), 49ERS the club's official wordmark."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (98, 30, 42))
    word = wall_word("faithful_raw")
    lines = (word.crop((0, 0, int(word.width * 0.505), word.height)), word.crop((int(word.width * 0.575), 0, word.width, word.height)))
    for k in range(2):
        x = W // 2 * k
        lv = mark("levis", int(H * 0.15), all_white)
        im.paste(lv, (x + (W // 2 - lv.width) // 2, int(H * 0.05)), lv)
        if k == 0:
            for j, ln in enumerate(lines):
                w = int(W * 0.44)
                ln = ln.resize((w, int(H * 0.24)), Image.LANCZOS)
                im.paste(Image.new("RGB", ln.size, (226, 214, 206)), (x + (W // 2 - w) // 2, int(H * (0.31 + 0.37 * j))), ln)
            to = word.crop((int(word.width * 0.518), 0, int(word.width * 0.575), word.height)).resize((int(W * 0.06), int(H * 0.13)), Image.LANCZOS)
            im.paste(Image.new("RGB", to.size, (226, 214, 206)), (x + (W // 2 - to.width) // 2, int(H * 0.55)), to)
        else:
            nm = mark("wordmark49", int(H * 0.30), all_white)
            w = min(nm.width, int(W * 0.44))
            nm = nm.resize((w, int(nm.height * w / nm.width)), Image.LANCZOS)
            im.paste(nm, (x + (W // 2 - w) // 2, int(H * 0.44)), nm)
    return im


def base_band(size=(128, 64)):
    """The podium outside (the June 2026 picture from Gate A): a black canopy edge, white columns, dark doors and glass behind."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (58, 60, 66))
    d = ImageDraw.Draw(im)
    r = rng(79)
    for x in range(0, W, SCALE * 16):
        d.rectangle([x + SCALE * 5, int(H * 0.46), x + SCALE * 14, H], fill=(74, 78, 86) if r.random() < 0.7 else (112, 28, 36))
        d.rectangle([x + SCALE * 6, int(H * 0.28), x + SCALE * 13, int(H * 0.34)], fill=(236, 222, 190))
        d.rectangle([x, int(H * 0.20), x + SCALE * 3, H], fill=(230, 230, 228))
    d.rectangle([0, 0, W, int(H * 0.05)], fill=(228, 228, 226))
    d.rectangle([0, int(H * 0.05), W, int(H * 0.22)], fill=(26, 26, 30))
    return im


def soffit(size=(32, 32)):
    """The upper stand's raked underside (the June 2026 picture from the east): grey sheet between pale raker beams."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (92, 94, 98))
    d = ImageDraw.Draw(im)
    for y in range(0, H, SCALE * 4):
        d.rectangle([0, y, W, y + SCALE], fill=(74, 76, 80))
    d.rectangle([0, 0, SCALE * 4, H], fill=(176, 178, 180))
    return im


def water(size=32):
    S = size * SCALE
    r = rng(81)
    n = _blur(r.random((S, S)), 2)
    a = np.dstack([74 + 20 * n, 96 + 20 * n, 88 + 16 * n])
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def ground(size=128):
    """The site's dry ground and lawns: golden-brown with green patches (the 2016 satellite view and the aerials)."""
    S = size * SCALE
    r = rng(93)
    n = _blur(r.random((S // 4, S // 4)), 2)
    n = np.kron((n - n.min()) / max(1e-6, n.max() - n.min()), np.ones((4, 4)))
    a = np.dstack([150 + 30 * n, 140 + 26 * n, 96 + 14 * n])
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


#: the field: natural grass (Bermuda and rye, Wikipedia; OSM: West Coast Turf "Ready Play Grass") mown in 5-yard bands
#: (the 2019 and 2026 photos)
GRASS_LIGHT, GRASS_DARK = (86, 140, 62), (64, 116, 48)


def field_grass(size=(128, 64), bands=20):
    W, H = size[0] * SCALE, size[1] * SCALE
    r = rng(97)
    n = _blur(r.random((H // 4, W // 4)), 1)
    n = np.kron((n - n.min()) / max(1e-6, n.max() - n.min()), np.ones((4, 4)))[:H, :W]
    a = np.zeros((H, W, 3), np.float32)
    for x in range(W):
        band = int(x * bands / W)
        a[:, x] = np.array(GRASS_LIGHT if band % 2 == 0 else GRASS_DARK, np.float32)
    a *= (0.95 + 0.08 * n)[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def field_outside(size=128):
    """The grass outside the field of play (to the walls): the same green, unstriped."""
    S = size * SCALE
    return Image.new("RGB", (S, S), (72, 124, 54))


def drawings():
    return {
        "lv_seat_front": (seat(0.03, 11), (64, 128)), "lv_seat_mid": (seat(0.08, 12), (64, 128)),
        "lv_seat_back": (seat(0.14, 13), (64, 128)),
        "lv_concrete": (base.concrete(), (64, 64)), "lv_wall": (wall(), (512, 32)),
        "LIGHT_lv_ribbon": (ribbon(), (512, 16)), "LIGHT_lv_glass": (loge_glass(), (128, 32)),
        "LIGHT_lv_concourse": (base.concourse(), (128, 64)), "lv_portal": (base.vomitory(), (32, 32)),
        "lv_dark": (base.dark(), (32, 32)), "lv_black": (black(), (32, 32)),
        "LIGHT_lv_suites": (suites(), (128, 64)), "LIGHT_lv_press": (press(), (128, 32)),
        "lv_balcony": (balcony(), (64, 16)), "lv_white": (white(), (32, 32)),
        "lv_solar": (solar(), (64, 64)), "lv_green": (green(), (64, 64)), "lv_roof_under": (roof_under(), (64, 64)),
        "lv_truss": (truss(), (64, 32)), "lv_frame": (frame(), (64, 64)), "lv_steel": (steel(), (32, 32)),
        "LIGHT_lv_lights": (lamps(), (64, 32)), "LIGHT_lv_board_panel": (board_panels(), (64, 128)),
        "LIGHT_lv_sign": (sign(), (256, 64)), "lv_sign_back": (sign(back=True), (64, 16)),
        "lv_band1": (band("band1_raw", (1024, 32)), (1024, 32)), "lv_band2": (band("band2_raw", (1024, 16)), (1024, 16)),
        "lv_tunnel_sign": (tunnel_sign(), (256, 128)), "LIGHT_lv_end_signs": (end_signs(), (256, 64)),
        "lv_partners": (partners(), (512, 32)), "LIGHT_lv_club": (club(), (256, 64)),
        "LIGHT_lv_round": (round_sign(), (64, 64)), "lv_round_back": (round_sign((16, 16), back=True), (16, 16)),
        "lv_red": (flat(RED), (16, 16)), "lv_gold": (flat((176, 140, 74)), (16, 16)), "lv_soffit": (soffit(), (32, 32)),
        "lv_facade": (facade(), (128, 128)), "lv_endglass": (endglass(), (32, 16)),
        "LIGHT_lv_curtain": (curtain(), (128, 128)), "lv_banner": (banner(), (128, 64)), "LIGHT_lv_floors": (floors(), (64, 64)),
        "LIGHT_lv_base": (base_band(), (128, 64)),
        "lv_plaza": (base.plaza(), (32, 32)), "lv_ground": (ground(), (32, 32)),
        "lv_asphalt": (base.asphalt(), (32, 32)), "lv_road": (base.road(), (32, 32)),
        "lv_building": (base.building(), (32, 32)), "lv_water": (water(), (32, 32)),
        "field/lv_grass": (field_grass(), (128, 64)), "field/lv_grass_outside": (field_outside(), (128, 128)),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--masters")
    ap.add_argument("--marks", required=True, help="the folder of logo files and photo crops")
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
    (out / "art.json").write_text(json.dumps(dict(schema="nfl2k5_levis_model_art/v1", art=manifest), indent=1) + "\n")
    print("LEVIS_ART_OK", len(manifest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
