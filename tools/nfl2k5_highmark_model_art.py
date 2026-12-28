#!/usr/bin/env python3
"""Draw the Highmark Stadium model's art (job st, 2026-09-25): deterministic, procedural, from sourced marks only.

  python3 tools/nfl2k5_highmark_model_art.py OUT_DIR [--masters MASTER_DIR] [--marks-root DIR] [--highmark-logo PNG]

Every texture is drawn at 4x its game size and reduced (the 4x drawings are the 2K5 Edition pack's masters). Nothing is
generated with an image model. Sources:
* the Highmark Stadium logo: en.wikipedia ``File:HighmarkStadium.svg`` (non-free logo, "Credit: Highmark Stadium"; SHA-256
  8e7d8626...a998 as downloaded 2026-09-25), rendered to PNG with Inkscape; only its wordmark part (HIGHMARK with its
  swoosh, STADIUM) is used, never redrawn, recoloured as the building's signs show it (white letters and a blue swoosh
  inside, per the 2026-09-17 home-opener photos; silver letters outside, per the Commons photo "Bills Stadium May26");
* the Bills' charging buffalo and wordmark: job u1's 2026 team folder (BUF/marks; sources recorded there: NFL.com club
  logo SVG, Commons ``Buffalo_Bills_wordmark.svg``); colours from the 2026 Record and Fact Book (royal #00338D, red
  #C60C30, navy #00274D);
* type: Roboto Condensed Bold (Apache 2.0) for plain-type panels only (sponsor names as type, never their logos);
* tones measured from the reference photos (the video-board test drone set, 2026; the Commons scrimmage photo, 2026-08-08):
  the red and royal seat mosaic, the grey perforated facade panels, the light-grey roof, the black canopy fascia with
  its blue LED line and white floodlights.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT = "/usr/share/fonts/truetype/roboto/unhinted/RobotoCondensed-Bold.ttf"
#: b81 (2026-12-22): the partners' own logos as the boards carry them, rendered from their Wikimedia SVGs (reference folder)
PARTNERS = Path(os.environ.get("B81_WORK", ".")) / "beta81-feedback-1222/stadiums/refs_modern/logos"      # B81_WORK: the folder of the inputs
#: the marks folder (<U1>/BUF/marks: the club logo, the Commons wordmark) and the stadium logo rendered from its SVG
U1 = PARTNERS
#: lettering and flattened pieces of the building cut from its own 2026 photos (work_modern/sign.py)
SIGNS = PARTNERS.parent / "highmark" / "signs"
WALL_BLUE = (24, 54, 148)
LOGO = PARTNERS / "highmark.png"
LOGO_SVG_SHA256 = "8e7d862677c9887379af005079823f4751d168d4a0167592229068d08b9ba998"
BILLS = dict(royal=(0, 51, 141), red=(198, 12, 48), navy=(0, 39, 77), white=(255, 255, 255))
HIGHMARK_BLUE = (104, 182, 232)         # the lit swoosh on the signs (both 2026 photos: a light blue)
SCALE = 4


def rng(seed):
    return np.random.default_rng(seed)


def _blur(a, radius):
    a = np.asarray(a, np.float32)
    k = max(1, int(radius))
    for _ in range(3):
        for axis in (0, 1):
            acc = np.zeros_like(a)
            for s in range(-k, k + 1):
                acc += np.roll(a, s, axis=axis)
            a = acc / (2 * k + 1)
    return a


def reduce(master, size):
    return master.resize(size, Image.LANCZOS)


def few(im, colours=24, hue=3.0):
    """At most ``colours`` tones, chosen with the hue weighted over the brightness, so a mostly grey picture (the ground round the
    stadium) keeps its lawns, cars and blue asphalt where a plain palette cut leaves greys."""
    a = np.asarray(im.convert("RGB"))
    x = a.reshape(-1, 3).astype(float)
    grey = x.mean(axis=1, keepdims=True)
    y = np.concatenate([grey, (x - grey) * hue], axis=1)
    c = y[np.random.default_rng(0).choice(len(y), colours, replace=False)]
    for _ in range(25):
        near = ((y[:, None] - c[None]) ** 2).sum(axis=2).argmin(axis=1)
        c = np.array([y[near == k].mean(axis=0) if (near == k).any() else c[k] for k in range(colours)])
    tone = np.array([x[near == k].mean(axis=0) if (near == k).any() else (0, 0, 0) for k in range(colours)])
    return Image.fromarray(np.clip(np.floor(tone[near] + 0.5), 0, 255).astype(np.uint8).reshape(a.shape))


def flat(im, size, colours, passes=2):
    """A photo cut made into clean game art: its grain smoothed away with the edges kept, then ``colours`` plain tones."""
    im = im.convert("RGB").resize((size[0] * 2, size[1] * 2), Image.LANCZOS)
    for _ in range(passes):
        im = im.filter(ImageFilter.MedianFilter(3))
    im = im.resize(size, Image.LANCZOS)
    return im.quantize(colours, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert("RGB")


def font(px):
    return ImageFont.truetype(FONT, px)


def _text(word, colour, px=200):
    f = font(px)
    w = int(ImageDraw.Draw(Image.new("L", (1, 1))).textlength(word, font=f))
    im = Image.new("RGBA", (w + 8, int(px * 1.25)), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((4, 0), word, font=f, fill=colour + (255,))
    return im.crop(im.getbbox())


def _row(items, W, H, pad, hscale=0.62):
    scaled = []
    for im in items:
        h = int(H * im.info.get("hscale", hscale))
        w = max(1, int(im.width * h / im.height))
        scaled.append(im.resize((w, h), Image.LANCZOS))
    total = sum(im.width for im in scaled)
    gap = max(pad, (W - total) / max(1, len(scaled)))
    if total + gap * len(scaled) > W:
        f = (W - pad * len(scaled)) / total
        scaled = [im.resize((max(1, int(im.width * f)), max(1, int(im.height * f))), Image.LANCZOS) for im in scaled]
        gap = (W - sum(im.width for im in scaled)) / len(scaled)
    band = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    x = gap / 2
    for im in scaled:
        band.paste(im, (int(x), (H - im.height) // 2), im)
        x += im.width + gap
    return band


def mark(path, height, colour=None):
    im = Image.open(path).convert("RGBA")
    im = im.crop(im.getbbox())
    w = max(1, int(im.width * height / im.height))
    im = im.resize((w, height), Image.LANCZOS)
    if colour is not None:
        a = np.asarray(im).copy()
        a[..., :3] = colour
        im = Image.fromarray(a)
    return im


# --- the official marks -------------------------------------------------------------------------------------------

def highmark_wordmark(letters, swoosh):
    """The wordmark part of the official Highmark Stadium logo (HIGHMARK with its swoosh, and STADIUM), cut below the
    logo's stadium drawing and recoloured: the swoosh (every pixel left of the H's stem and above the letters' cap line)
    in ``swoosh``, the letters in ``letters``. The logo's own alpha is kept."""
    im = Image.open(LOGO).convert("RGBA")
    a = np.asarray(im).astype(np.float32)
    H, W = a.shape[:2]
    alpha = a[..., 3]
    rows = np.nonzero(alpha.max(axis=1) > 16)[0]
    # the drawing and the wordmark are separated by an empty band: take everything below the first empty band after
    # the drawing
    filled = alpha.max(axis=1) > 16
    top = 0
    for y in range(int(H * 0.2), H):
        if not filled[y]:
            top = y
            break
    while top < H and not filled[top]:
        top += 1
    cut = a[top:].copy()
    ch, cw = cut.shape[:2]
    out = np.zeros_like(cut)
    out[..., 3] = cut[..., 3]
    # the swoosh is the one connected shape that spans the wordmark's width above the letters' cap line
    from scipy import ndimage
    lab, n = ndimage.label(cut[..., 3] > 24)
    sw = np.zeros((ch, cw), bool)
    for k, sl in enumerate(ndimage.find_objects(lab), start=1):
        if sl is None:
            continue
        ys, xs = sl
        if (xs.stop - xs.start) > cw * 0.35 and ys.start < ch * 0.2:
            sw |= lab == k
    sw = ndimage.binary_dilation(sw, iterations=2) & (cut[..., 3] > 0)
    sw[int(ch * 0.165):, int(cw * 0.194):] = False               # the swoosh ends at the H's right stem, which it touches
    for k in range(3):
        out[..., k] = np.where(sw, swoosh[k], letters[k])
    img = Image.fromarray(out.astype(np.uint8), "RGBA")
    return img.crop(img.getbbox())


def bills_logo(colour=None):
    return mark(U1 / "BUF" / "marks" / "buf_logo_full.png", 400, colour)


def bills_word(colour=None):
    return mark(U1 / "BUF" / "marks" / "bills_wordmark.png", 300, colour)


# --- the bowl -----------------------------------------------------------------------------------------------------

#: shirts of the 2026 home crowd: mostly royal and navy, white jerseys, some red, dark coats
CROWD_SHIRTS = [(26, 48, 128)] * 4 + [(20, 28, 66)] * 3 + [(196, 198, 204)] * 3 + [(150, 24, 40)] * 2 + [(38, 38, 44)] * 3 + [(104, 106, 114)]


def seat(p_red, seed, size=(64, 128)):
    """One section per u repeat and 21 rows per v repeat (the retail convention), the aisle steps centred on u = 0. The
    new stadium's seats fade by tier from red at the front rows to royal at the back (the 2026 construction and
    video-board photos: every section of every level runs red at the bottom, a scattered mix, then royal at the top), so
    the model lays three of these (``p_red`` 0.85, 0.5 and 0.12) over each tier's front, middle and back rows."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (70, 72, 78))
    d = ImageDraw.Draw(im)
    r = rng(seed)
    rows = 21
    rh = H / rows
    pitch = SCALE * 5
    cols = W // pitch
    for k in range(rows):
        y0 = int(k * rh)
        d.rectangle([0, y0, W, y0 + int(rh * 0.16)], fill=(160, 160, 156))
        d.rectangle([0, y0 + int(rh * 0.16), W, y0 + int(rh * 0.30)], fill=(58, 60, 64))
        for c in range(cols):
            x = c * pitch
            base = BILLS["red"] if r.random() < p_red else BILLS["royal"]
            tone = int(r.integers(-8, 9))
            fill = tuple(int(np.clip(v * 0.84 + tone, 0, 255)) for v in base)
            d.rectangle([x + SCALE, y0 + int(rh * 0.30), x + pitch - SCALE, y0 + int(rh * 0.94)], fill=fill)
            if r.random() < 0.78:                                 # a full house: most seats hold somebody (HighmarkDay)
                shirt = CROWD_SHIRTS[int(r.integers(len(CROWD_SHIRTS)))]
                f = 0.8 + 0.3 * float(r.random())
                d.rectangle([x, y0 + int(rh * 0.18), x + pitch - SCALE // 2, y0 + int(rh * 0.98)], fill=tuple(int(min(255, v * f)) for v in shirt))
                head = ((172, 136, 114), (96, 68, 52), (40, 34, 34), (28, 40, 92), (188, 188, 190))[int(r.integers(5))]
                d.ellipse([x + SCALE, y0 + int(rh * 0.02), x + pitch - SCALE - 2, y0 + int(rh * 0.42)], fill=head)
    aisle = int(round(W * 0.16 / 2))
    for x0, x1 in ((0, aisle), (W - aisle, W)):
        d.rectangle([x0, 0, x1, H], fill=(170, 170, 166))
    for k in range(rows * 2):
        y = int(k * rh / 2)
        for x0, x1 in ((0, aisle), (W - aisle, W)):
            d.line([x0, y, x1, y], fill=(120, 120, 116), width=SCALE)
    d.rectangle([0, 0, SCALE // 2, H], fill=(214, 214, 210))
    d.rectangle([W - SCALE // 2, 0, W, H], fill=(214, 214, 210))
    return im


def _tone(im, seed, amount=0.05, radius=2):
    """Soft tone variation, so a plain surface does not read as a flat fill."""
    a = np.asarray(im).astype(np.float32)
    h, w = a.shape[:2]
    n = _blur(rng(seed).random((h // SCALE, w // SCALE)), radius)
    n = (n - n.mean()) / max(1e-6, n.std())
    n = np.kron(n, np.ones((SCALE, SCALE)))
    a[..., :3] *= (1 + amount * np.clip(n, -2, 2))[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), im.mode)


def concrete(size=64):
    S = size * SCALE
    im = Image.new("RGB", (S, S), (186, 185, 180))
    d = ImageDraw.Draw(im)
    d.line([0, S // 2, S, S // 2], fill=(150, 149, 144), width=SCALE)
    d.line([S // 2, 0, S // 2, S], fill=(158, 157, 152), width=SCALE)
    return _tone(im, 101, 0.035)


def soffit(size=64):
    """The underside of a tier: dark precast with its beams (the 2026 photos: near black under every overhang)."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (82, 83, 87))
    d = ImageDraw.Draw(im)
    for x in range(0, S, S // 2):
        d.rectangle([x, 0, x + SCALE * 5, S], fill=(60, 61, 65))
    return _tone(im, 102, 0.06)


def partner(name, height, colour=None):
    im = Image.open(PARTNERS / f"{name}.png").convert("RGBA")
    a = np.asarray(im)
    if a[..., 3].min() > 250:                                  # a logo on a white card: the white becomes clear
        a = a.copy()
        a[..., 3] = np.clip((255 - a[..., :3].min(axis=2)).astype(int) * 3, 0, 255)
        im = Image.fromarray(a)
    im = im.crop(im.getbbox())
    im = im.resize((max(1, int(im.width * height / im.height)), height), Image.LANCZOS)
    if colour is not None:
        a = np.asarray(im).copy(); a[..., :3] = colour
        im = Image.fromarray(a)
    return im


def _centre(im, item, box, fill=0.8):
    x0, y0, x1, y1 = box
    k = min((x1 - x0) * fill / item.width, (y1 - y0) * fill / item.height)
    it = item.resize((max(1, int(item.width * k)), max(1, int(item.height * k))), Image.LANCZOS)
    im.paste(it, (int((x0 + x1 - it.width) / 2), int((y0 + y1 - it.height) / 2)), it)


def sign(name):
    """Lettering cut from the building's own signs in the full-size 2026 photo (HighmarkDay, Commons), white on clear."""
    return Image.open(SIGNS / f"{name}.png").convert("RGBA")


WALL_H = 2.15


def wall(size=(512, 128)):
    """The field wall's cells (``WALL_CELLS``): royal pads with the charging buffalo, WELCOME TO BUFFALO and HOME OF THE BILLS (the
    lettering is the wall's own, flattened from the photo; BILLS is the official wordmark), the south wall behind the posts, a plain
    stretch and the low windows."""
    W, H = size[0] * SCALE, size[1] * SCALE
    q = H // 4
    im = Image.new("RGB", (W, H), WALL_BLUE)
    d = ImageDraw.Draw(im)
    for k in range(4):
        d.rectangle([0, k * q, W, k * q + SCALE], fill=(44, 74, 168))
        d.rectangle([0, (k + 1) * q - SCALE, W, (k + 1) * q], fill=(14, 36, 108))
        for x in range(0, W, W // 8):
            d.line([x, k * q, x, (k + 1) * q], fill=(18, 44, 126), width=SCALE // 2)
    half = W // 2
    # a cell is 7.0 x 2.15 m for half the width by a quarter of the height: marks are widened to keep their true shape
    k = (half / 7.0) / (q / WALL_H)

    def put(item, box, fill, k=k):
        x0, y0, x1, y1 = box
        s = min((x1 - x0) * fill / (item.width * k), (y1 - y0) * fill / item.height)
        it = item.resize((max(1, int(item.width * k * s)), max(1, int(item.height * s))), Image.LANCZOS)
        im.paste(it, (int((x0 + x1 - it.width) / 2), int((y0 + y1 - it.height) / 2)), it)
    put(outlined(bills_logo(), 14), (0, 0, half, q), 0.97, (half / 7.0) / (q / 2.75))    # its board is 2.75 m high
    put(sign("welcome"), (half, 0, W, q), 0.96)
    put(sign("hometop"), (0, q, half, int(q * 1.36)), 0.80)
    put(bills_word(BILLS["white"]), (0, int(q * 1.32), half, 2 * q), 0.88)
    put(bills_word(BILLS["white"]), (half, q, W, 2 * q), 0.80)
    m = W / 14.0                                                 # the south cell: 14 m across, west (+x) on the right
    at = lambda x: W / 2 + x * m  # noqa: E731
    put(mark(U1 / "NFL_shield.png", 400), (at(-5.6), 2 * q, at(-3.6), 3 * q), 0.90)
    put(outlined(bills_logo(), 14), (at(-1.4), 2 * q, at(3.2), 3 * q), 1.04)
    put(mark(U1 / "AFC.png", 400), (at(3.9), 2 * q, at(5.6), 3 * q), 0.86)
    for x in range(4):                                           # the low windows of the rooms behind the wall
        x0 = half + int(half * (0.30 + x * 0.105))
        d.rectangle([x0, int(q * 3.30), x0 + int(half * 0.085), int(q * 3.66)], fill=(46, 50, 58), outline=(150, 160, 170), width=SCALE)
    return im


def outlined(item, px, colour=(255, 255, 255)):
    """A mark with the thin white keyline the club puts round it on royal."""
    from PIL import ImageFilter
    big = Image.new("RGBA", (item.width + 4 * px, item.height + 4 * px), (0, 0, 0, 0))
    big.paste(item, (2 * px, 2 * px), item)
    a = big.getchannel("A").filter(ImageFilter.MaxFilter(2 * (px // 2) + 1))
    out = Image.new("RGBA", big.size, colour + (0,))
    out.putalpha(a)
    out.alpha_composite(big)
    return out


def gobills(size=(512, 32)):
    """The north wall as built (drone flight and HighmarkDay, 2026): blue ends, white swooshes, the red middle with GO BILLS (the wall's
    own lettering, flattened from the photo). 42 m across, +x (west) on the left."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (200, 32, 44))
    d = ImageDraw.Draw(im)
    at = lambda x: (21.0 - x) * W / 42.0  # noqa: E731
    d.polygon([(0, 0), (at(12.9), 0), (at(14.6), H), (0, H)], fill=WALL_BLUE)
    d.polygon([(at(12.9), 0), (at(11.3), 0), (at(13.4), H), (at(14.6), H)], fill=(240, 240, 242))
    d.polygon([(at(-13.4), 0)] + [(at(-12.0 - 1.4 * abs(2 * t - 1) ** 1.6), H * t) for t in np.linspace(0, 1, 9)] + [(at(-14.4), H)]
              + [(at(-13.2 - 1.6 * abs(2 * t - 1) ** 1.6), H * t) for t in np.linspace(1, 0, 9)], fill=(240, 240, 242))
    d.polygon([(at(-14.9), 0)] + [(at(-13.2 - 1.6 * abs(2 * t - 1) ** 1.6), H * t) for t in np.linspace(0, 1, 9)] + [(W, H), (W, 0)], fill=WALL_BLUE)
    d.rectangle([0, 0, W, SCALE], fill=(226, 224, 222))
    it = sign("go")
    it = it.crop(it.getbbox()).resize((int(at(-3.4) - at(3.4)), int(H * 0.66)), Image.LANCZOS)
    im.paste(it, (int(at(3.4)), int(H * 0.18)), it)
    return im


def ribbon(size=(512, 32)):
    """The LED ribbon by day (HighmarkDay, 2026-10-04): solid royal, the Kaleida Health mark every 25 m with the
    charging buffalo between (the photo has October's campaign marks there)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (64, 66, 214))
    for x in (0.0, 0.5):
        _centre(im, partner("kaleida", 260, (244, 244, 250)), (W * (x + 0.04), 0, W * (x + 0.28), H), 0.62)
        _centre(im, outlined(bills_logo(), 14), (W * (x + 0.33), 0, W * (x + 0.45), H), 0.72)
    return im


def ribbon_night(size=(512, 32)):
    """The LED ribbon at the 2026-08-08 night (HighmarkFieldLevel): partner marks on white between royal stretches with the buffalo."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (236, 238, 244))
    d = ImageDraw.Draw(im)
    for x in (0.0, 0.5):
        d.rectangle([W * x, 0, W * (x + 0.14), H], fill=(24, 52, 176))
        _centre(im, outlined(bills_logo(), 14), (W * x, 0, W * (x + 0.14), H), 0.80)
    for name, x, w in (("wegmans", 0.15, 0.10), ("mt", 0.26, 0.13), ("pepsi", 0.41, 0.07), ("ticketmaster", 0.65, 0.15), ("toyota", 0.82, 0.07), ("verizon", 0.90, 0.10)):
        _centre(im, partner(name, 200, (2, 108, 223) if name == "ticketmaster" else (30, 30, 34) if name == "wegmans" else None), (W * x, 0, W * (x + w), H), 0.72)
    return im


def glass(size=(128, 64)):
    """The suite fronts behind the loge seats: dark glass, a few dim lit rooms and ceiling lamps (HighmarkDay, HighmarkFieldLevel)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (20, 22, 26))
    d = ImageDraw.Draw(im)
    r = rng(3)
    y0, y1 = int(H * 0.10), int(H * 0.94)
    step = W // 8
    for k in range(8):
        x = k * step
        lum = float(r.choice([0.16, 0.24, 0.34, 0.5]))
        for y in range(y0, y1):
            f = (y - y0) / (y1 - y0)
            d.line([x + SCALE, y, x + step - SCALE, y], fill=tuple(int(v * (1 - 0.6 * f) * lum) + 10 for v in (150, 138, 118)))
        for _ in range(2):
            px = x + int(r.integers(SCALE * 2, step - SCALE * 4))
            d.rectangle([px, int(H * 0.18), px + SCALE * 2, int(H * 0.18) + SCALE], fill=(214, 206, 188))
        if r.random() < 0.4:
            sx = x + int(step * 0.3)
            d.rectangle([sx, int(H * 0.34), sx + int(step * 0.34), int(H * 0.50)], fill=(66, 88, 96))
        d.rectangle([x, y0, x + SCALE, y1], fill=(52, 55, 62))
    d.rectangle([0, 0, W, y0], fill=(34, 35, 39))
    d.rectangle([0, y1, W, H], fill=(84, 85, 87))
    return im


def concourse(size=(128, 64)):
    """The open concourse behind a tier: dark, with column lines, ceiling lamps and a few standing fans."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (30, 31, 35))
    d = ImageDraw.Draw(im)
    r = rng(8)
    for y in range(H):
        f = y / H
        d.line([0, y, W, y], fill=tuple(int(v * (1.1 - 0.4 * f)) for v in (36, 37, 41)))
    for x in range(SCALE * 3, W, SCALE * 20):
        d.rectangle([x, int(H * 0.12), x + SCALE * 4, int(H * 0.12) + SCALE], fill=(228, 220, 200))
    for x in (int(W * 0.30), int(W * 0.80)):
        d.rectangle([x, 0, x + SCALE * 4, int(H * 0.86)], fill=(78, 79, 81))
    for _ in range(20):
        x = int(r.integers(0, W - SCALE * 3))
        h = int(SCALE * r.integers(9, 14))
        c = ((0, 40, 110), (140, 24, 40), (50, 50, 56), (150, 150, 154))[int(r.integers(4))]
        d.rectangle([x, int(H * 0.90) - h, x + SCALE * 2, int(H * 0.90)], fill=c)
        d.rectangle([x, int(H * 0.90) - h - SCALE * 2, x + SCALE * 2, int(H * 0.90) - h], fill=(150, 118, 98))
    d.rectangle([0, int(H * 0.90), W, H], fill=(120, 120, 118))
    return im


def press(size=(512, 128)):
    """The press level is the photograph itself (HighmarkDay, 3840 px, flattened over the level's own face through the solved camera): the
    Wall of Fame's names, the glass with the people behind it and the dark equipment level. Four rows of 35 m, south to north; each row
    holds the names' band, the glass and the dark top (``PRESS_ROWS`` in the model)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    src = Image.open(SIGNS / "raw_press.png").convert("RGB")     # 24 px a metre, heights 49.5 to 38.5
    n = 4
    row = H // n
    im = Image.new("RGB", (W, H), (30, 31, 38))
    y = lambda v: int(round((49.5 - v) * 24))  # noqa: E731
    for k in range(n):
        x0, x1 = int(src.width * k / n), int(src.width * (k + 1) / n)
        yy = k * row
        for (hi, lo), (a, b) in (((48.9, 45.6), (0.0, 0.18)), ((45.6, 42.3), (0.18, 0.62)), ((41.55, 40.15), (0.62, 1.0))):
            part = src.crop((x0, y(hi), x1, y(lo))).resize((W, int(row * b) - int(row * a)), Image.LANCZOS)
            if lo < 41:                                          # the painted names, a little clearer
                p = np.asarray(part).astype(np.float32)
                part = Image.fromarray(np.clip((p - 34) * 1.5 + 30, 0, 255).astype(np.uint8))
            im.paste(part, (0, yy + int(row * a)))
    return im


def lattice(size=(128, 64)):
    """The steel between the top rows and the canopy: dark frames and pipes, daylight through the panels low down (HighmarkDay, flattened)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    src = Image.open(SIGNS / "lat0.png").convert("RGB").crop((462, 40, 706, 165))
    return src.resize((W, H), Image.LANCZOS)


def names_boards(size=(204, 128)):
    """The two LED name boards at the south corners: ticketmaster (upper half) and Verizon (lower half), white on their colours as the
    2026-08-08 photo shows them."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (40, 39, 40))
    d = ImageDraw.Draw(im)
    d.rectangle([0, H // 2, W, H], fill=(16, 16, 18))
    _centre(im, partner("ticketmaster", 200, (250, 250, 252)), (0, 0, W, H / 2), 0.80)
    _centre(im, partner("verizon", 200), (0, H / 2, W, H), 0.76)
    return im


def field_strips(size=(188, 32)):
    """The LED strip over a field suite (left half: royal with the BILLS wordmark) and the red Wegmans sign over a tunnel (right half)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (24, 52, 176))
    h = W // 2
    word = bills_word(BILLS["white"])
    _centre(im, word, (0, 0, h, H / 2), 0.72)
    ImageDraw.Draw(im).rectangle([h, 0, W, H], fill=(206, 24, 38))
    weg = partner("wegmans", 200, (250, 250, 250))                # the tunnel sign is 5.2 x 2.4 m, the strip 9.4 x 1.6: widened to match
    weg = weg.resize((int(weg.width * 2.7), weg.height), Image.LANCZOS)
    _centre(im, weg, (h, 0, W, H / 2), 0.86)
    im.paste(im.crop((0, 0, W, H // 2)), (0, H // 2))
    ImageDraw.Draw(im).rectangle([0, H // 2, h - 1, H], fill=(24, 52, 176))      # the east suite's screen: the buffalo on royal
    logo = outlined(bills_logo(), 14)
    logo = logo.resize((int(logo.width * (h / 9.4) / (H / 2 / 1.6)), logo.height), Image.LANCZOS)
    _centre(im, logo, (0, H // 2, h, H), 0.92)
    return im


def highmark_strip(size=(512, 64)):
    """The navy sign over the field club and the north tunnels: HIGHMARK from the official logo file, the cross, the shield and
    Because Life. from the full-size photo HighmarkDay (no file of that lockup is public)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.open(SIGNS / "because_flat.png").convert("RGB").crop((6, 5, 1139, 108)).resize((W, H), Image.LANCZOS)
    navy = (34, 48, 92)
    g = np.asarray(im).astype(float)
    k = np.clip((g.mean(-1, keepdims=True) - 92.0) / 95.0, 0, 1)                     # the letters off the photo's noisy ground
    im = Image.fromarray((np.array(navy) * (1 - k) + np.maximum(g, 0) * k).clip(0, 255).astype(np.uint8))
    ImageDraw.Draw(im).rectangle([0, 0, int(W * 0.488), H], fill=navy)
    w = highmark_wordmark((246, 247, 250), (150, 196, 236))
    alpha = np.asarray(w)[..., 3].max(axis=1) > 16
    gap = [y for y in range(int(w.height * 0.5), w.height) if not alpha[y]]          # the clear band above STADIUM
    w = w.crop((0, 0, w.width, gap[0])) if gap else w
    h = int(H * 0.74)
    w = w.resize((int(W * 0.435), h), Image.LANCZOS)
    im.paste(w, (int(W * 0.038), int(H * 0.08)), w)
    return im


def pale(size=(64, 64)):
    """The pale precast of the slab edges, stair walls and parapets."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (196, 194, 188))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, SCALE * 2], fill=(214, 212, 206))
    for x in range(0, W, W // 2):
        d.rectangle([x, 0, x + SCALE // 2, H], fill=(160, 158, 153))
    return _tone(im, 131, 0.03)


def rail(size=(32, 32)):
    """The white guard rail over a deck's front: posts, four thin rails, open between."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (214, 214, 212, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, SCALE * 3], fill=(226, 226, 224, 255))
    for y in (9, 15, 21, 27):
        d.rectangle([0, SCALE * y, W, SCALE * y + SCALE], fill=(200, 200, 198, 200))
    d.rectangle([0, 0, SCALE * 2, H], fill=(210, 210, 208, 255))
    return im


def club(size=(128, 64)):
    """The north field club under its slanted LED sign (the drone flight, 2026, flattened), with the open floor in front of it."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.open(SIGNS / "bar.png").convert("RGB")
    im = im.crop((0, int(im.height * 0.16), im.width, im.height)).resize((W, H), Image.LANCZOS)
    # during a game the slanted LED sign glows red from end to end (HighmarkDay, October 2026), white only on the tour flight
    g = np.asarray(im).astype(np.float32)
    lum = g.mean(-1)
    k = np.clip((lum - 120.0) / 50.0, 0, 1)
    k[: int(H * 0.05)] = 0
    k[:, int(W * 0.885):] = 0
    k = k * (np.arange(H)[:, None] > H * (0.20 - 0.14 * np.arange(W)[None, :] / W))
    red = np.array([228.0, 66.0, 58.0], np.float32) * (0.72 + 0.28 * np.clip((lum - 150.0) / 90.0, 0, 1))[..., None]
    return Image.fromarray(np.clip(g * (1 - k[..., None]) + red * k[..., None], 0, 255).astype(np.uint8))


def led_panels(size=(512, 128)):
    """The two LED panels beside the south board's picture: the charging buffalo on royal with the red and white bars."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (18, 52, 170))
    d = ImageDraw.Draw(im)
    w = W // 2
    for x0, item in ((0, bills_logo()), (w, bills_word(BILLS["white"]))):
        d.polygon([(x0, H), (x0, H * 0.84), (x0 + w, H * 0.70), (x0 + w, H)], fill=(196, 22, 46))
        d.polygon([(x0, H * 0.84), (x0, H * 0.80), (x0 + w, H * 0.66), (x0 + w, H * 0.70)], fill=(240, 240, 244))
        _centre(im, item, (x0, 0, x0 + w, H * 0.80), 0.74)
    return im


def partner_boxes(size=(192, 128)):
    """The partner signs either side of the south board (HighmarkFieldLevel, 2026-08-08), on panels 9 m wide from 17 to 26.4 m up: M&T Bank over
    Toyota (the white mark on its red square beside the name) and Pepsi over Seneca (its lettering flattened from the photo)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (20, 21, 24))
    d = ImageDraw.Draw(im)
    h = W // 2
    y = lambda m: int(H * (26.4 - m) / 9.4)  # noqa: E731
    x = lambda m, side=0: int(side * h + h * m / 9.0)  # noqa: E731
    d.rectangle([0, y(22.7), h, y(22.3)], fill=(64, 66, 70))
    _centre(im, partner("mt", 300, (244, 244, 244)), (x(1.5), y(25.8), x(7.3), y(24.1)), 1.0)
    full = partner("toyota", 600)
    cut = int(full.height * 0.62)                                # the mark over the name in the official file
    emblem, word = full.crop((0, 0, full.width, cut)), full.crop((0, cut, full.width, full.height))
    white = lambda im_: Image.merge("RGBA", (*[Image.new("L", im_.size, 250)] * 3, im_.getchannel("A")))  # noqa: E731
    d.rectangle([x(1.2), y(21.1), x(2.9), y(19.4)], fill=(222, 26, 40))
    _centre(im, white(emblem.crop(emblem.getbbox())), (x(1.2), y(21.1), x(2.9), y(19.4)), 0.80)
    _centre(im, white(word.crop(word.getbbox())), (x(3.2), y(21.0), x(7.7), y(19.5)), 0.98)
    _centre(im, partner("pepsi", 500), (x(3.05, 1), y(25.95), x(6.65, 1), y(22.4)), 1.0)
    _centre(im, sign("seneca"), (x(2.0, 1), y(21.8), x(7.6, 1), y(19.6)), 1.0)
    return im


def vomitory(size=32):
    S = size * SCALE
    return Image.new("RGB", (S, S), (16, 16, 18))


def dark(size=32):
    S = size * SCALE
    return Image.new("RGB", (S, S), (14, 15, 17))


# --- the canopy ---------------------------------------------------------------------------------------------------

def roof_top(size=128):
    """The canopy's top: light-grey standing-seam metal (the drone photos: a pale, even grey with fine seams running
    from the inner edge to the outside), with a few darker service strips."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (150, 154, 158))
    d = ImageDraw.Draw(im)
    r = rng(21)
    for x in range(0, S, SCALE * 4):
        tone = int(r.integers(-6, 7))
        d.rectangle([x, 0, x + SCALE * 4, S], fill=(196 + tone, 200 + tone, 206 + tone))
        d.line([x, 0, x, S], fill=(178, 182, 188), width=max(1, SCALE // 2))
    for y in (int(S * 0.33), int(S * 0.8)):
        d.rectangle([0, y, S, y + SCALE], fill=(180, 184, 190))
    return im


def roof_under(size=128, wash=0.12, gain=3.55):
    """One bay of the canopy's underside (u across the bay, v from the inner edge to the facade): the dark steel deck,
    its purlins, the braces between the trusses, and the blue light washes beside them (HighmarkDay, HighmarkPractice and
    HighmarkFieldLevel, 2026)."""
    S = size * SCALE
    a = np.zeros((S, S, 3), np.float32)
    v = np.linspace(0, 1, S)[:, None]
    u = np.linspace(0, 1, S)[None, :]
    a[...] = np.array([40.0, 41.0, 48.0]) * (1.12 - 0.35 * v)[..., None]
    glow = np.exp(-((u - 0.62) / 0.10) ** 2) * np.exp(-((v - 0.30) / 0.16) ** 2) + 0.6 * np.exp(-((u - 0.36) / 0.08) ** 2) * np.exp(-((v - 0.46) / 0.10) ** 2)
    a += wash * glow[..., None] * np.array([26.0, 30.0, 190.0])
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for k in range(11):
        y = int(S * (k + 0.5) / 11)
        d.rectangle([0, y, S, y + SCALE], fill=(62, 64, 72))
        d.rectangle([0, y + SCALE, S, y + SCALE * 2], fill=(26, 27, 32))
    for y0, y1 in ((0.10, 0.34), (0.50, 0.74)):
        # the arched braces between two trusses: up, level across the middle, down
        d.line([0, int(S * y1), int(S * 0.36), int(S * y0), int(S * 0.64), int(S * y0), S, int(S * y1)], fill=(80, 83, 92), width=SCALE)
    for x in (int(S * 0.24), int(S * 0.76)):
        d.rectangle([x, 0, x + SCALE, S], fill=(40, 42, 48))
    # The game's last picture step takes about 21 of 255 off every pixel after the shade is multiplied in, so steel drawn
    # at its photo brightness goes black on the screen. Drawn this much lighter it lands on the photo's 41 of 255.
    return im.point(lambda value: min(255, int(value * gain)))


def truss(size=(64, 16)):
    """A truss's web (alpha): top and bottom chords with the diagonals between."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = (178, 184, 200, 255)
    for k in range(4):
        x = k * W // 4
        d.line([x, H, x + W // 8, 0], fill=c, width=SCALE * 2)
        d.line([x + W // 8, 0, x + W // 4, H], fill=c, width=SCALE * 2)
    d.rectangle([0, 0, W, SCALE * 2], fill=(140, 146, 162, 255))
    d.rectangle([0, H - SCALE * 3, W, H], fill=(214, 220, 236, 255))
    return im


def edge(size=(32, 16)):
    """The canopy's inner edge: a pale metal cap over the dark steel (HighmarkDay)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (40, 42, 48))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, int(H * 0.36)], fill=(142, 146, 152))
    return im


def led(size=(64, 16)):
    """The LED line under the canopy's inner edge: blue points on black (lit in Bills blue by day and at night in every
    2026 photo)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (8, 10, 18))
    d = ImageDraw.Draw(im)
    for x in range(SCALE * 2, W, SCALE * 8):
        d.ellipse([x, int(H * 0.3), x + SCALE * 4, int(H * 0.3) + SCALE * 4], fill=(40, 90, 255))
    d.rectangle([0, int(H * 0.72), W, H], fill=(20, 40, 150))
    return im


def fin_light(size=(16, 16)):
    """A fin's lit edge: a warm white LED line with a pale metal border (the week 2 night photo, 2026-09-17: a lit line
    down each fin between the plinth and the top band; by day the fin's bright metal edge, the Commons west photo)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (218, 220, 222))
    d = ImageDraw.Draw(im)
    d.rectangle([W // 4, 0, W - W // 4 - 1, H], fill=(252, 247, 232))
    return im


def floodlights(size=(64, 32)):
    """A lamp cluster (alpha): two rows of six round lamps on their dark brackets (HighmarkDay at full size)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (70, 72, 78, 0))
    d = ImageDraw.Draw(im)
    for y in (0.22, 0.78):
        d.rectangle([0, int(H * (y - 0.05)), W, int(H * (y + 0.05))], fill=(54, 56, 62, 255))
        for k in range(6):                                       # 5.3 x 1.85 m: a disc 0.82 m across, 0.9 m apart
            cx, cy, rx, ry = W * (0.4 + 0.9 * k) / 5.3, H * y, W * 0.41 / 5.3, H * 0.41 / 1.85
            d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(255, 253, 244, 255))
    return im


# --- the outside --------------------------------------------------------------------------------------------------

def facade(size=(128, 128)):
    """Two bays of the facade (the September 2026 flight at full size): left a flat panel, right one with a darker field of holes near
    the top and a kicked-out foot that catches the sky; fine vertical ribs, thin joints."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (172, 173, 172))
    d = ImageDraw.Draw(im)
    half = W // 2
    d.rectangle([half, 0, W, H], fill=(166, 167, 167))
    d.rectangle([half, int(H * 0.13), W, int(H * 0.27)], fill=(146, 147, 147))
    for x in range(0, W, SCALE * 3):
        d.line([x, 0, x, H], fill=(158, 159, 159), width=max(1, SCALE // 2))
    for v in (0.13, 0.27, 0.45, 0.63, 0.80):
        d.line([0, int(H * v), W, int(H * v)], fill=(150, 151, 151), width=max(1, SCALE // 2))
    d.rectangle([half, int(H * 0.925), W, H], fill=(206, 210, 214))
    return im


def base_band(size=(128, 64)):
    """Four bays of the lower wall (the same pictures): slate cladding above, brown iron-spot brick below; one bay in four opens
    into lit glass doors, one has a long slot window."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (62, 66, 76))
    d = ImageDraw.Draw(im)
    b = int(H * 0.47)
    d.rectangle([0, b, W, H], fill=(94, 74, 69))
    for y in range(b, H, SCALE * 2):
        d.line([0, y, W, y], fill=(86, 67, 63), width=1)
    for x in range(0, W, SCALE * 8):
        d.line([x, 0, x, b], fill=(54, 58, 68), width=max(1, SCALE // 2))
    d.line([0, b, W, b], fill=(40, 40, 46), width=SCALE)
    q = W // 4
    d.rectangle([q + SCALE * 3, b + SCALE * 7, 2 * q - SCALE * 3, b + SCALE * 10], fill=(28, 28, 32))
    x0, x1 = 3 * q + SCALE * 2, W - SCALE * 2
    d.rectangle([x0, b + SCALE * 2, x1, H], fill=(58, 74, 84))
    for x in range(x0, x1, SCALE * 5):
        d.rectangle([x, b + SCALE * 2, x + SCALE - 1, H], fill=(26, 28, 32))
    d.rectangle([x0, b + SCALE * 13, x1, b + SCALE * 14], fill=(26, 28, 32))
    d.rectangle([x0, H - SCALE * 9, x1, H - SCALE * 8], fill=(214, 190, 140))
    return im


def portal(size=(64, 64)):
    """The black cladding of the main entrance portal at the north end (the ribbon-cutting photos, 2026-06-23)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (22, 23, 26))
    d = ImageDraw.Draw(im)
    for x in range(0, W, SCALE * 8):
        d.line([x, 0, x, H], fill=(34, 35, 40), width=SCALE)
    return im


def brick(size=64):
    """The base: dark grey iron-spot brick (Wikipedia; Dezeen)."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (62, 60, 62))
    d = ImageDraw.Draw(im)
    r = rng(41)
    bh, bw = SCALE * 4, SCALE * 12
    for row, y in enumerate(range(0, S, bh)):
        off = (row % 2) * bw // 2
        for x in range(-bw, S, bw):
            t = int(r.integers(-8, 9))
            d.rectangle([x + off + 1, y + 1, x + off + bw - 2, y + bh - 2], fill=(70 + t, 67 + t, 68 + t))
            if r.random() < 0.25:
                d.point((x + off + int(r.integers(2, bw - 2)), y + bh // 2), fill=(40, 36, 34))
    return im


def entry(size=(64, 128)):
    """One bay of the black glass entrances: near-black glass in four lights, the lit doors at the foot."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (20, 23, 29))
    d = ImageDraw.Draw(im)
    for y in range(0, int(H * 0.8)):
        t = y / (H * 0.8)
        d.line([0, y, W, y], fill=(int(17 + 15 * t), int(20 + 19 * t), int(26 + 23 * t)))
    for v in (0.24, 0.5, 0.78):
        d.rectangle([0, int(H * v), W, int(H * v) + SCALE], fill=(9, 10, 12))
    d.rectangle([0, int(H * 0.8), W, H], fill=(66, 80, 86))
    d.rectangle([0, int(H * 0.8), W, int(H * 0.82)], fill=(226, 206, 160))
    for x in range(0, W, SCALE * 8):
        d.rectangle([x, int(H * 0.78), x + SCALE, H], fill=(16, 17, 20))
    for x in (0, W // 2):
        d.rectangle([x, 0, x + SCALE, H], fill=(9, 10, 12))
    return im


def base_night(size=(128, 64)):
    """The lower wall after dark (the week 1 aerial and the summer night flight): black cladding, warm rooms behind the glass bays,
    an uplight at the foot of each fin."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (15, 15, 19))
    d = ImageDraw.Draw(im)
    b = int(H * 0.47)
    d.rectangle([0, b, W, H], fill=(27, 20, 17))
    q = W // 4
    for i, y0 in ((1, int(H * 0.2)), (3, b)):
        x0, x1 = i * q + SCALE * 2, (i + 1) * q - SCALE * 2
        for y in range(y0, H):
            v = (y - y0) / max(1, H - y0)
            d.line([x0, y, x1, y], fill=(int(120 + 115 * v), int(88 + 92 * v), int(46 + 62 * v)))
        for x in range(x0, x1 + 1, SCALE * 5):
            d.rectangle([x, y0, x + SCALE - 1, H], fill=(24, 20, 18))
        for y in range(y0, H, SCALE * 9):
            d.rectangle([x0, y, x1, y + SCALE - 1], fill=(36, 29, 24))
    a = np.asarray(im).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    for i in range(5):
        dx = np.abs(xx - i * q) / (SCALE * 3.0 + (H - yy) * 0.10)
        a += (np.clip(1 - dx, 0, 1) * np.clip(1 - (H - yy) / (H * 0.6), 0, 1))[..., None] * np.array([235, 176, 104])
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))


def entry_night(size=(64, 128)):
    """An entrance bay after dark: dim warm floors behind the black glass, the bright doors."""
    a = np.asarray(entry(size)).astype(np.float32)
    H = a.shape[0]
    v = np.linspace(0, 1, H)[:, None, None]
    lit = np.where(v < 0.8, 0.15 + 0.55 * v, 1.0)
    glass = a.max(axis=-1, keepdims=True) > 24
    a = a * 0.6 + np.where(glass, lit, 0.0) * np.array([205, 150, 86])
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))


def gate_night(size=(256, 128)):
    a = np.asarray(gate(size)).astype(np.float32)
    H = a.shape[0]
    v = np.where(np.arange(H) < H // 2, 0.12, 0.34)[:, None, None]
    return Image.fromarray((a * np.array([1.5, 1.2, 0.85]) + v * np.array([225, 165, 95])).clip(0, 255).astype(np.uint8))


def ground_night(size=(512, 512)):
    """The flight's ground after dark: sodium light over the lots and walks, bright round the foot of the building."""
    from scipy import ndimage
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    from mod_editor.core import nfl2k5_highmark_model as hm
    g = np.asarray(picture("site_ground", size).resize(size, Image.LANCZOS)).astype(np.float32)
    n = g.shape[0]
    half = hm.GROUND_HALF
    px = [((x + half) / (2 * half) * n, (half - z) / (2 * half) * n) for x, z in hm.outline()]
    m = Image.new("L", (n, n), 255)
    ImageDraw.Draw(m).polygon(px, fill=0)
    away = ndimage.distance_transform_edt(np.asarray(m) > 0) * (2 * half / n)       # metres from the wall
    pool = 0.95 * np.exp(-away / 7.0) + 0.16
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    grass = g[..., 1] > g[..., 0] * 1.10
    core = np.zeros((n, n), np.float32)
    step = 34.0
    for j in range(int(2 * half / step)):
        for i in range(int(2 * half / step)):
            u, v = ((i + 0.5 + 0.25 * (j % 2)) * step) / (2 * half) * n, ((j + 0.5) * step) / (2 * half) * n
            iu, iv = min(n - 1, int(u)), min(n - 1, int(v))
            if away[iv, iu] < 12.0 or grass[iv, iu]:
                continue
            q = ((xx - u) * (xx - u) + (yy - v) * (yy - v)) * math.pow(2 * half / n, 2)
            pool += 0.46 * np.exp(-q / 130.0)
            core += np.exp(-q / 3.2)
    lum = g.mean(axis=-1, keepdims=True) * 0.6 + g * 0.4
    a = lum * pool[..., None] * np.array([1.30, 0.86, 0.50]) + core[..., None] * np.array([255, 214, 150]) + lum * np.array([0.03, 0.04, 0.06])
    return Image.fromarray(a.clip(0, 255).astype(np.uint8)).resize((size[0] * SCALE, size[1] * SCALE), Image.LANCZOS)


def band(size=(32, 64)):
    """The roof's rounded rim: horizontal ribs of pale metal, bright where the curve faces the sky, darker under it."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    for y in range(H):
        t = y / H
        g = float(np.interp(t, (0.0, 0.22, 0.4, 0.7, 1.0), (198, 212, 178, 142, 122)))
        g -= 9 if (y // max(1, SCALE)) % 3 == 0 else 0
        d.line([0, y, W, y], fill=(int(g), int(g + 1), int(g + 4)))
    return im


def picture(name, size):
    """A cut of the drone flight kept beside the logo files: the ground laid flat, the small field, the north entrance."""
    return Image.open(PARTNERS / f"{name}.png").convert("RGB").resize((size[0] * SCALE, size[1] * SCALE), Image.LANCZOS)


def gate(size=(256, 128)):
    """The north entrance: the open window above (upper half) and the glass lobby (lower half), from the 2026 flight."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H))
    for y, name in ((0, "portal_top"), (H // 2, "portal_lobby")):
        im.paste(picture(name, (size[0], size[1] // 2)).point(lambda v: min(255, int(v * 1.25 + 6))), (0, y))
    return im


def letters(inside=True, size=(256, 64), white=False):
    """The Highmark Stadium sign: the official wordmark (white letters and a blue swoosh inside; silver outside) on a
    clear background."""
    W, H = size[0] * SCALE, size[1] * SCALE
    ink = (250, 250, 250) if inside or white else (52, 56, 62)
    mark_ = highmark_wordmark(ink, HIGHMARK_BLUE if inside else ink)     # outside the whole sign is one colour (the 2026 flight)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    h = int(H * 0.92)
    w = int(mark_.width * h / mark_.height)
    if w > W:
        w = W
        h = int(mark_.height * w / mark_.width)
    m = mark_.resize((w, h), Image.LANCZOS)
    im.paste(m, ((W - w) // 2, (H - h) // 2), m)
    return im


def bills_logo_sign(size=(128, 64)):
    """The charging buffalo on the west facade under the wordmark (Commons "Bills Stadium May26"; u1's club mark)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    lg = bills_logo()
    h = int(H * 0.92); w = int(lg.width * h / lg.height)
    if w > W:
        w = W; h = int(lg.height * w / lg.width)
    lg = lg.resize((w, h), Image.LANCZOS)
    im.paste(lg, ((W - w) // 2, (H - h) // 2), lg)
    return im


def letters_back(size=(64, 16)):
    S = (size[0] * SCALE, size[1] * SCALE)
    return Image.new("RGB", S, (30, 30, 32))


def flags(size=(64, 64)):
    """The flags on the north board's posts (the drone flight, 2026): the United States (left half) and Canada (right half), upright, from
    the official flag files."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (17, 18, 21))
    for x, name in ((0, "flag_us"), (W // 2, "flag_ca")):
        f = Image.open(PARTNERS / f"{name}.png").convert("RGB")
        im.paste(f.resize((H, W // 2), Image.LANCZOS).transpose(Image.Transpose.ROTATE_270 if name == "flag_us" else Image.Transpose.ROTATE_90)
                 .transpose(Image.Transpose.FLIP_LEFT_RIGHT if name == "flag_us" else Image.Transpose.ROTATE_180), (x, 0))
    return im


def plaza(size=128):
    S = size * SCALE
    im = Image.new("RGB", (S, S), (176, 174, 168))
    d = ImageDraw.Draw(im)
    for k in range(0, S, SCALE * 16):
        d.line([k, 0, k, S], fill=(150, 148, 142), width=SCALE)
        d.line([0, k, S, k], fill=(150, 148, 142), width=SCALE)
    return im


def ground(size=128):
    """Grass and young trees round the site (the 2026 aerials: mown lawns, new plantings, woods beyond)."""
    S = size * SCALE
    r = rng(51)
    base = np.zeros((S, S, 3), np.float32)
    n = _blur(r.random((S, S)), SCALE * 3)
    n = (n - n.min()) / max(1e-6, n.max() - n.min())
    for k, (a, b) in enumerate(zip((70, 96, 50), (104, 128, 66))):
        base[..., k] = a + (b - a) * n
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))


def asphalt(size=128):
    """Parking: asphalt with white bay lines (u runs along the aisles)."""
    S = size * SCALE
    r = rng(61)
    a = (86 + 10 * _blur(r.random((S, S)), 2)).astype(np.uint8)
    im = Image.fromarray(np.dstack([a, a, a + 2]))
    d = ImageDraw.Draw(im)
    for x in range(0, S, SCALE * 3):
        d.line([x, int(S * 0.05), x, int(S * 0.45)], fill=(214, 214, 210), width=max(1, SCALE // 2))
        d.line([x, int(S * 0.55), x, int(S * 0.95)], fill=(214, 214, 210), width=max(1, SCALE // 2))
    return im


def dirt(size=64):
    """The old stadium's site across Abbott Road, structurally demolished by 2026-08-05 and being cleared: graded earth
    and crushed concrete (Wikipedia, "Ralph Wilson Stadium", Demolition)."""
    S = size * SCALE
    r = rng(71)
    n = _blur(r.random((S, S)), SCALE)
    n = (n - n.min()) / max(1e-6, n.max() - n.min())
    base = np.zeros((S, S, 3), np.float32)
    for k, (a, b) in enumerate(zip((120, 108, 92), (168, 160, 148))):
        base[..., k] = a + (b - a) * n
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))


def road(size=(64, 64)):
    """A road: asphalt with a yellow centre line and white edge lines (u across the road, v along it)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (70, 70, 72))
    d = ImageDraw.Draw(im)
    d.rectangle([int(W * 0.49), 0, int(W * 0.51), H], fill=(214, 180, 40))
    for x in (int(W * 0.04), int(W * 0.95)):
        d.rectangle([x, 0, x + SCALE, H], fill=(220, 220, 216))
    for y in range(0, H, SCALE * 16):
        for x in (int(W * 0.27), int(W * 0.73)):
            d.rectangle([x, y, x + SCALE, y + SCALE * 8], fill=(220, 220, 216))
    return im


def building(size=(64, 64)):
    """Low college and commercial buildings round the site (ECC South Campus, the Bills' fieldhouse): pale walls with
    window bands."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (178, 168, 150))
    d = ImageDraw.Draw(im)
    for y in range(int(H * 0.2), H, int(H * 0.35)):
        d.rectangle([0, y, W, y + int(H * 0.12)], fill=(60, 70, 82))
    return im


def trees(size=(64, 64)):
    """A band of woods (alpha): the tree line round Orchard Park in every 2026 aerial."""
    W, H = size[0] * SCALE, size[1] * SCALE
    r = rng(81)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for _ in range(90):
        x = int(r.integers(0, W)); rr = int(SCALE * r.integers(4, 9))
        top = int(r.integers(int(H * 0.05), int(H * 0.45)))
        g = int(r.integers(60, 100))
        d.ellipse([x - rr, top, x + rr, top + rr * 2], fill=(g // 2, g, g // 3, 255))
        d.rectangle([x - rr, top + rr, x + rr, H], fill=(g // 2 - 6, g - 10, g // 3, 255))
    return im


# --- the field ------------------------------------------------------------------------------------------------

#: the natural grass (Kentucky bluegrass; Wikipedia "Highmark Stadium") mown in 5-yard bands across the field, a darker
#: green than the retail turf (the 2026 preseason and home-opener photos: light and dark bands every 5 yards)
GRASS_LIGHT, GRASS_DARK = (78, 118, 54), (54, 90, 40)


def field_grass(size=(128, 64), bands=20):
    """The field colour map between the goal lines: u along the field (the model remaps the retail turf quad's UVs so u
    runs 0 to 1 from the north goal line to the south), v across it; 20 mown bands of 5 yards, with a fine grain."""
    W, H = size[0] * SCALE, size[1] * SCALE
    a = np.zeros((H, W, 3), np.float32)
    for x in range(W):
        band = int(x * bands / W)
        a[:, x] = np.array(GRASS_LIGHT if band % 2 == 0 else GRASS_DARK, np.float32)
    # flat bands (the field span is the retail turf's: the grain lives in the detail layer, not in the colour map)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def field_outside(size=128):
    """The grass outside the field of play (to the walls): the same bluegrass, unstriped, a little darker and worn."""
    S = size * SCALE
    r = rng(92)
    n = _blur(r.random((S // 8, S // 8)), 2)
    n = (n - n.min()) / max(1e-6, n.max() - n.min())
    n = np.round(n * 3) / 3.0                                     # four soft tones: wear patches, not pixel noise
    n = np.kron(n, np.ones((8, 8)))
    base = np.zeros((S, S, 3), np.float32)
    for k, (lo, hi) in enumerate(zip((50, 82, 38), (62, 98, 46))):
        base[..., k] = lo + (hi - lo) * n
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))


# --- driver -------------------------------------------------------------------------------------------------------

def drawings():
    return {
        "hm_seat_front": (seat(0.85, 11), (64, 128)), "hm_seat_mid": (seat(0.5, 12), (64, 128)),
        "hm_seat_back": (seat(0.12, 13), (64, 128)), "hm_concrete": (concrete(), (64, 64)), "hm_shade": (concrete().point(lambda v: int(v * 0.5)), (64, 64)),
        "hm_wall": (wall(), (512, 128)), "LIGHT_hm_ribbon": (ribbon(), (512, 32)), "LIGHT_hm_ribbon_night": (ribbon_night(), (512, 32)),
        "hm_soffit": (soffit(), (64, 64)), "hm_gobills": (gobills(), (512, 32)),
        "LIGHT_hm_press": (flat(press(), (512, 128), 32), (512, 128)), "LIGHT_hm_lattice": (flat(lattice(), (128, 64), 24, 1), (128, 64)),
        "LIGHT_hm_names": (names_boards(), (128, 64)), "LIGHT_hm_strip": (field_strips(), (128, 32)), "LIGHT_hm_highmark": (highmark_strip(), (512, 64)),
        "hm_pale": (pale(), (64, 64)), "hm_rail": (rail(), (32, 32)), "LIGHT_hm_flags": (flags(), (64, 64)),
        "LIGHT_hm_club": (flat(club(), (128, 64), 32), (128, 64)), "LIGHT_hm_ledpanel": (led_panels(), (128, 64)),
        "LIGHT_hm_partners": (partner_boxes(), (128, 128)), "hm_truss": (truss(), (64, 16)), "hm_edge": (edge(), (32, 16)),
        "LIGHT_hm_glass": (glass(), (128, 64)), "LIGHT_hm_concourse": (concourse(), (128, 64)),
        "hm_portal": (vomitory(), (32, 32)), "hm_dark": (dark(), (32, 32)), "hm_black": (portal(), (64, 64)),
        "LIGHT_hm_base": (base_band(), (128, 64)),
        "hm_roof_top": (roof_top(), (64, 64)), "hm_roof_under": (roof_under(), (64, 128)), "hm_roof_under_night": (roof_under(wash=1.0), (64, 128)),
        "LIGHT_hm_lights": (floodlights(), (64, 32)),
        "LIGHT_hm_finline": (fin_light(), (16, 16)),
        "hm_facade": (facade(), (128, 128)), "LIGHT_hm_entry": (entry(), (64, 128)),
        "hm_letters": (letters(True), (256, 64)), "hm_letters_out": (letters(False), (256, 64)),
        "hm_logo": (bills_logo_sign(), (128, 64)),
        "LIGHT_hm_base_night": (base_night(), (128, 64)), "LIGHT_hm_entry_night": (entry_night(), (64, 128)), "LIGHT_hm_gate_night": (flat(gate_night(), (128, 64), 24), (128, 64)),
        "hm_ground_night": (few(flat(ground_night(), (256, 256), 32)), (256, 256)),
        "hm_letters_white": (letters(False, white=True), (256, 64)), "hm_band": (band(), (32, 64)), "LIGHT_hm_gate": (flat(gate(), (128, 64), 24), (128, 64)),
        "hm_ground": (few(flat(picture("site_ground", (512, 512)), (256, 256), 32)), (256, 256)), "hm_minifield": (flat(picture("mini_field", (256, 128)), (128, 64), 16, 1), (128, 64)),
        "hm_dirt": (dirt(), (64, 64)),
        "field/hm_grass": (field_grass(), (128, 64)), "field/hm_grass_outside": (field_outside(), (128, 128)),
    }


def main(argv=None):
    global U1, LOGO
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--masters")
    ap.add_argument("--marks-root", default=str(U1), help="the 2026 team folders (<root>/BUF/marks)")
    ap.add_argument("--highmark-logo", default=str(LOGO), help="the Highmark Stadium logo rendered from the official SVG")
    a = ap.parse_args(argv)
    U1, LOGO = Path(a.marks_root), Path(a.highmark_logo)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    masters = Path(a.masters) if a.masters else None
    if masters:
        masters.mkdir(parents=True, exist_ok=True)
    manifest = {}
    (out / "field").mkdir(exist_ok=True)
    for name, (master, size) in drawings().items():
        native = reduce(master, size)
        path = out / f"{name}.png"
        native.save(path, optimize=True)
        manifest[name] = dict(size=list(size), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        if masters:
            (masters / "field").mkdir(exist_ok=True)
            master.save(masters / f"{name}.png", optimize=True)
    (out / "art.json").write_text(json.dumps(dict(schema="nfl2k5_highmark_model_art/v1", art=manifest), indent=1) + "\n")
    print("HIGHMARK_ART_OK", len(manifest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
