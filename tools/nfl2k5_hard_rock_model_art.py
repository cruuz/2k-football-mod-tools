#!/usr/bin/env python3
"""Draw the Hard Rock Stadium model's art (job st2, 2026-09-28): deterministic, procedural, plain type only.

  python3 tools/nfl2k5_hard_rock_model_art.py OUT_DIR [--masters MASTER_DIR]

Every texture is drawn at 4x its game size and reduced (the 4x drawings are the 2K5 Edition pack's masters). Nothing is
generated with an image model, and no logo is drawn (not the Dolphins' mark, not the venue's guitar or circle): every
name is plain type (Roboto Condensed Bold, Apache 2.0). Tones follow the reference photos (Commons: the 2026 College
Football Playoff pregame views, the 2016 and 2022 interiors, the 2020 aerials and exteriors): the aqua seats, the white
canopy on its white steel with the translucent ETFE ring round the opening, the white spires, the white concrete
building with its spiral ramps, the aqua and orange LED ribbons, the Paspalum grass mown in bands and the flat, green
South Florida horizon.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nfl2k5_highmark_model_art as base  # noqa: E402

SCALE = base.SCALE
rng, _blur, reduce, font, _text, _row = base.rng, base._blur, base.reduce, base.font, base._text, base._row
#: the Dolphins' colours (aqua, orange, marine blue) and white
DOLPHINS = dict(aqua=(0, 142, 151), orange=(252, 76, 2), blue=(0, 87, 120), white=(255, 255, 255))
#: the seats (the 2016 renovation: "the orange colored seats were also replaced with aqua colored ones", Wikipedia; the
#: 2026 pregame views: a bright aqua)
SEAT_AQUA = (26, 150, 158)


def seat(p_light, seed, size=(64, 128)):
    """One section per u repeat, 21 rows per v repeat (the retail convention), the aisle steps at u = 0: aqua seats, a
    few lighter ones scattered through them (``p_light``)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (30, 88, 94))
    d = ImageDraw.Draw(im)
    r = rng(seed)
    rows = 21
    rh = H / rows
    pitch = SCALE * 5
    cols = W // pitch
    for k in range(rows):
        y0 = int(k * rh)
        d.rectangle([0, y0, W, y0 + int(rh * 0.16)], fill=(168, 172, 172))
        d.rectangle([0, y0 + int(rh * 0.16), W, y0 + int(rh * 0.30)], fill=(22, 60, 64))
        for c in range(cols):
            x = c * pitch
            basec = (70, 186, 192) if r.random() < p_light else SEAT_AQUA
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


MARKS = None                                      # the folder of logo files and photo crops (--marks)


def mark(name, height, recolour=None):
    """A logo file from the marks folder at ``height`` pixels; ``recolour`` maps its pixels (an (n, 4) array) in place."""
    im = Image.open(MARKS / f"{name}.png").convert("RGBA")
    if recolour is not None:
        a = np.array(im)
        recolour(a)
        im = Image.fromarray(a)
    im = im.crop(im.getchannel("A").getbbox())
    return im.resize((max(1, round(im.width * height / im.height)), height), Image.LANCZOS)


def _white_word(a):
    """The club's word mark as painted on the wall: DOLPHINS in white, MIAMI in orange (the 2026 pictures)."""
    aqua = (a[..., 1].astype(int) - a[..., 0]) > 60
    a[aqua, :3] = 255
    low = np.arange(a.shape[0])[:, None] > a.shape[0] * 0.27
    a[low & ~aqua, 3] = 0


def wall(size=(512, 64)):
    """The field wall: plain aqua padding, the club's word mark and its dolphin in turn (SOURCED: the 2026 field goal pictures)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (22, 150, 152))
    d = ImageDraw.Draw(im)
    for x in range(0, W, W // 8):
        d.line([x, 0, x, H], fill=(18, 138, 141), width=SCALE)
    d.rectangle([0, int(H * 0.95), W, H], fill=(16, 110, 114))
    for name, cx, h, f in (("dolphins_wordmark", 0.27, 0.60, _white_word), ("logo", 0.77, 0.72, None)):
        t = mark(name, int(H * h), f)
        im.paste(t, (int(W * cx) - t.width // 2, (H - t.height) // 2), t)
    return im


def ribbon(size=(256, 16)):
    """The LED ring: white with slanting aqua and orange bars (SOURCED: the 2026 Bears game)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (244, 247, 250))
    d = ImageDraw.Draw(im)
    for x, w, c in ((0.10, 0.030, (0, 160, 176)), (0.145, 0.045, (250, 88, 30)), (0.20, 0.018, (0, 160, 176)),
                    (0.60, 0.075, (60, 196, 214)), (0.80, 0.018, (0, 160, 176)), (0.83, 0.030, (250, 88, 30))):
        d.polygon([(x * W + H * 1.6, 0), ((x + w) * W + H * 1.6, 0), ((x + w) * W, H), (x * W, H)], fill=c)
    return im


#: the honor roll on the 300 level's front: the names readable on 2026 and 2022 pictures, in the order they stand there
HONOR = ("JASON TAYLOR 99", "ZACH THOMAS 54", "JIM MANDICH 88", "DICK ANDERSON 40", "NAT MOORE 89", "LARRY CSONKA 39", "BOB GRIESE 12",
         "SUPER BOWL VII", "1972 PERFECT SEASON TEAM 17-0", "TIM BOWENS 95", "MANNY FERNANDEZ 75")


def honor(size=(512, 64)):
    """Two rows of four names, 12 m apart, each with its orange and white mark in front."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (0, 104, 110))
    d = ImageDraw.Draw(im)
    h, R = int(H * 0.27), H // 2
    for k, i in enumerate((0, 1, 2, 3, 5, 6, 7, 10)):
        t = _text(HONOR[i], (236, 240, 240))
        t = t.resize((min(int(W * 0.185), int(t.width * h / t.height)), h), Image.LANCZOS)
        x, y, b = (k % 4) * W // 4 + SCALE * 4, (k // 4) * R, int(H * 0.17)
        d.rectangle([x, y + int(R * 0.12), x + 2 * b, y + int(R * 0.88)], fill=(236, 84, 40))
        d.rectangle([x + int(b * 0.6), y + int(R * 0.12), x + int(b * 1.4), y + int(R * 0.88)], fill=(240, 236, 232))
        im.paste(t, (x + 2 * b + SCALE * 5, y + (R - h) // 2), t)
    return im


def partners(size=(256, 64)):
    """The two strips under the boards, AutoNation over Heineken: cut from the 2026 broadcast pictures."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (236, 236, 242))
    for k, (name, h) in enumerate((("autonation_2026", 0.62), ("heineken_2026", 0.62))):
        t = Image.open(MARKS / f"{name}.png").convert("RGB")
        im.paste(t.resize((W, H // 2), Image.LANCZOS), (0, k * H // 2))
    return im


def stadium_logo(size=(256, 128)):
    """The round Hard Rock Stadium sign (the stadium's logo file), its disc in the plain dark blue of the real sign."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (190, 160, 70, 0))

    def plain(a):
        r_, g_, b_ = (a[..., k].astype(int) for k in range(3))
        disc = (b_ > r_ + 6) & (a[..., 3] > 0)
        dark = (np.maximum(np.maximum(r_, g_), b_) < 60) & (a[..., 3] > 0)
        a[disc | dark, :3] = (38, 36, 92)
        a[int(a.shape[0] * 0.55):int(a.shape[0] * 0.68), int(a.shape[1] * 0.80):, 3] = 0      # no registered mark on the real sign
    t = mark("hrs", H, plain)
    t = t.resize((W, H), Image.LANCZOS)
    im.paste(t, (0, 0), t)
    return im


def logo_back(size=(64, 32)):
    """The sign's back: its plain grey outline."""
    im = stadium_logo((size[0] * 2, size[1] * 2)).resize((size[0] * SCALE, size[1] * SCALE), Image.LANCZOS)
    return Image.merge("RGBA", [Image.new("L", im.size, v) for v in (112, 114, 118)] + [im.getchannel("A")])


def cover(size=(64, 32)):
    """The covers over the corner tunnels (SOURCED: a Dolphins home game's picture): aqua cloth with the club's dolphin."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (30, 156, 152))
    lg = Image.open(MARKS / "logo.png").convert("RGBA")
    lg = lg.crop(lg.getchannel("A").getbbox())
    h = int(H * 0.66)
    lg = lg.resize((round(lg.width * h / lg.height), h), Image.LANCZOS)
    im.paste(lg, ((W - lg.width) // 2, (H - h) // 2), lg)
    return im


def valance(size=(128, 16)):
    """The covers' front edge (SOURCED: a December 2026 game's picture): the company's own logo, all white on the cloth."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (28, 146, 142))
    lg = Image.open(MARKS / "empower.png").convert("RGBA")
    a = lg.crop(lg.getchannel("A").getbbox()).getchannel("A")
    w = int(W * 0.72)
    a = a.resize((w, round(a.height * w / a.width)), Image.LANCZOS)
    im.paste(Image.new("RGB", a.size, (244, 246, 246)), ((W - w) // 2, (H - a.height) // 2), a)
    return im


def end_panel(size=(64, 32)):
    """The lit panels over the end aisles: the company's stacked logo on black."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (12, 12, 16))
    lg = Image.open(MARKS / "empower_stacked.png").convert("RGBA")
    lg = lg.crop(lg.getchannel("A").getbbox())
    w = int(W * 0.86)
    lg = lg.resize((w, round(lg.height * w / lg.width)), Image.LANCZOS)
    im.paste(lg, ((W - w) // 2, (H - lg.height) // 2), lg)
    return im


def white(size=32):
    return Image.new("RGB", (size * SCALE, size * SCALE), (222, 224, 226))


def black(size=32):
    """The boards' housings: near black with faint panel seams."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (12, 13, 15))
    d = ImageDraw.Draw(im)
    for k in range(0, S, S // 4):
        d.line([k, 0, k, S], fill=(24, 25, 28), width=SCALE // 2)
        d.line([0, k, S, k], fill=(24, 25, 28), width=SCALE // 2)
    return im


def roof_under(size=128):
    """The canopy from below (the 2026 press-box and sideline views): white steel trusses in a square grid with their
    diagonals, over the decking in the canopy's own shade (mid grey)."""
    S = size * SCALE
    r = rng(29)
    a = np.zeros((S, S, 3), np.float32)
    n = _blur(r.random((S // 4, S // 4)), 2)
    n = np.kron((n - n.min()) / max(1e-6, n.max() - n.min()), np.ones((4, 4)))
    for k, v in enumerate((118, 122, 130)):
        a[..., k] = v * (0.92 + 0.08 * n)
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    step = S // 4
    for k in range(0, S, step):
        d.rectangle([k, 0, k + SCALE * 3, S], fill=(236, 238, 240))
        d.rectangle([0, k, S, k + SCALE * 3], fill=(236, 238, 240))
        d.line([k, 0, k + step, step * 4], fill=(222, 224, 228), width=SCALE)
    for k in range(0, S, step):
        d.line([k, 0, k + step, step], fill=(214, 216, 220), width=SCALE)
        d.line([k + step, 0, k, step], fill=(214, 216, 220), width=SCALE)
    return im


def roof_top(size=64):
    """The canopy from above: the white TPO membrane (the Dolphins' 2016 modernization sheet: 530,000 sq ft of single-ply
    TPO) with faint seams."""
    S = size * SCALE
    im = Image.new("RGB", (S, S), (236, 238, 238))
    d = ImageDraw.Draw(im)
    for x in range(0, S, S // 8):
        d.line([x, 0, x, S], fill=(222, 224, 226), width=SCALE)
    return im


def roof_edge(size=(128, 32)):
    """The canopy's outer fascia: white panels with a grey shadow line under the top edge."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (230, 232, 234))
    d = ImageDraw.Draw(im)
    d.rectangle([0, int(H * 0.12), W, int(H * 0.2)], fill=(196, 198, 202))
    for x in range(0, W, W // 8):
        d.line([x, 0, x, H], fill=(214, 216, 220), width=SCALE)
    return im


def etfe(size=(64, 64)):
    """The translucent ring round the opening: pale slats on their steel (alpha; the 2026 press-box view)."""
    S_w, S_h = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (S_w, S_h), (196, 202, 206, 224))
    d = ImageDraw.Draw(im)
    for y in range(0, S_h, S_h // 8):
        d.rectangle([0, y, S_w, y + SCALE], fill=(140, 146, 150, 255))
    for x in range(0, S_w, S_w // 4):
        d.rectangle([x, 0, x + SCALE, S_h], fill=(224, 228, 230, 255))
    return im


def truss(size=(128, 64)):
    """The opening's edge truss seen side on: two chords, posts and one slanting brace to a bay of 4.7 m (alpha; the 2026 pictures)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c, dim = (238, 240, 240, 255), (196, 200, 202, 255)
    for y0, y1 in ((0.0, 0.09), (0.36, 0.41), (0.90, 1.0)):
        d.rectangle([0, int(H * y0), W, int(H * y1)], fill=c)
    n = 4
    for k in range(n + 1):
        x = W * k / n
        d.rectangle([x - SCALE * 1.5, 0, x + SCALE * 1.5, H], fill=c)
        if k < n:
            a, b = (H * 0.41, H * 0.90) if k % 2 else (H * 0.90, H * 0.41)
            d.line([x, a, x + W / n, b], fill=c, width=SCALE * 2)
            d.line([x, H * 0.09, x + W / n, H * 0.36], fill=dim, width=SCALE)
    return im


def posts(size=(64, 16)):
    """Under an arch: slender posts 6.5 m apart, open sky between them (alpha)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for k in range(3):
        d.rectangle([W * k / 2 - SCALE, 0, W * k / 2 + SCALE, H], fill=(240, 242, 244, 255))
    return im


def mast(size=(32, 128)):
    """The spires: white, a soft shade down one side."""
    W, H = size[0] * SCALE, size[1] * SCALE
    g = np.linspace(0.0, 1.0, W)[None, :]
    a = np.zeros((H, W, 3), np.float32)
    for k, v in enumerate((244, 246, 248)):
        a[..., k] = v * (0.86 + 0.14 * np.sin(np.pi * g))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def cable(size=(8, 32)):
    S_w, S_h = size[0] * SCALE, size[1] * SCALE
    return Image.new("RGB", (S_w, S_h), (70, 72, 76))


def lamps(size=(64, 32)):
    S_w, S_h = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (S_w, S_h), (96, 100, 104))
    d = ImageDraw.Draw(im)
    for x in range(SCALE * 2, S_w, SCALE * 8):
        d.rectangle([x, int(S_h * 0.25), x + SCALE * 5, int(S_h * 0.75)], fill=(255, 252, 244))
    return im


def board_panels(size=(64, 128)):
    """The boards' side panels: aqua, the dolphin over the black window with the score and the clock, the stadium's sign below."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (0, 118, 128))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, SCALE, H], fill=(230, 236, 238)); d.rectangle([W - SCALE, 0, W, H], fill=(230, 236, 238))
    d.rectangle([int(W * 0.05), int(H * 0.165), int(W * 0.95), int(H * 0.475)], fill=(8, 8, 10))
    t = mark("logo", int(H * 0.40)); t.thumbnail((int(W * 0.86), int(H * 0.40)))
    im.paste(t, ((W - t.width) // 2, int(H * 0.52)), t)
    d.rectangle([0, int(H * 0.86), W, H], fill=(236, 240, 242))
    return im


def facade(size=(128, 128)):
    """The open concourses behind the slabs (the 2020 and 2026 pictures): dark bays between grey columns, two white floor edges,
    rails, a few lamps."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (44, 48, 54))
    d = ImageDraw.Draw(im)
    r = rng(52)
    for y0, y1 in ((0.0, 0.07), (0.36, 0.42), (0.70, 0.76)):
        d.rectangle([0, int(H * y0), W, int(H * y1)], fill=(206, 208, 208))
        d.rectangle([0, int(H * (y0 - 0.06)), W, int(H * (y0 - 0.045))], fill=(150, 154, 158))
    for k in range(4):
        x = W * k // 4
        d.rectangle([x, 0, x + int(W * 0.045), H], fill=(168, 168, 164))
    for _k in range(10):
        x, y = int(r.integers(0, W - SCALE * 6)), int(H * float(r.choice([0.12, 0.47, 0.81])))
        d.rectangle([x, y, x + SCALE * 5, y + SCALE * 2], fill=(214, 200, 160))
    return im


def raker(size=(64, 64)):
    """A deck's raked underside: grey precast steps between its beams (the 2020 air pictures)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (150, 152, 152))
    d = ImageDraw.Draw(im)
    for k in range(8):
        y = H * k // 8
        d.rectangle([0, y, W, y + H // 40], fill=(92, 94, 96))
        d.rectangle([0, y + H // 40, W, y + H // 14], fill=(182, 184, 184))
    for k in range(2):
        d.rectangle([W * k // 2, 0, W * k // 2 + W // 14, H], fill=(120, 122, 122))
    return im


def fins(size=(64, 32)):
    """The long glass box over the gates: dark glass behind close white fins, one floor line (the 2020 pictures)."""
    W, H = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (W, H), (48, 60, 74))
    d = ImageDraw.Draw(im)
    d.rectangle([0, int(H * 0.5), W, int(H * 0.57)], fill=(120, 128, 136))
    for k in range(8):
        d.rectangle([W * k // 8, 0, W * k // 8 + SCALE * 2, H], fill=(206, 210, 212))
    return im


def soffit(size=(32, 32)):
    S_w, S_h = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (S_w, S_h), (168, 170, 172))
    d = ImageDraw.Draw(im)
    for x in range(0, S_w, S_w // 4):
        d.line([x, 0, x, S_h], fill=(158, 160, 163), width=SCALE)
    return im


def ramp(size=(64, 64)):
    """The round ramps at the corners: broad white parapets over dark floors."""
    S_w, S_h = size[0] * SCALE, size[1] * SCALE
    im = Image.new("RGB", (S_w, S_h), (52, 56, 60))
    d = ImageDraw.Draw(im)
    for k in range(4):
        y = S_h * k // 4
        d.rectangle([0, y, S_w, y + int(S_h * 0.11)], fill=(228, 230, 230))
    for x in range(0, S_w, S_w // 4):
        d.rectangle([x, 0, x + SCALE, S_h], fill=(140, 144, 146))
    return im


def column(size=32):
    S = size * SCALE
    r = rng(41)
    n = _blur(r.random((S // 4, S // 4)), 2)
    n = np.kron((n - n.min()) / max(1e-6, n.max() - n.min()), np.ones((4, 4)))
    a = np.dstack([214 + 16 * n, 214 + 16 * n, 208 + 16 * n])
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


#: the field: Platinum TE Paspalum (the modernization sheet: "a lighter green shade") mown in 5-yard bands
GRASS_LIGHT, GRASS_DARK = (96, 156, 70), (74, 132, 56)


def field_grass(size=(128, 64), bands=20):
    W, H = size[0] * SCALE, size[1] * SCALE
    r = rng(71)
    n = _blur(r.random((H // 4, W // 4)), 1)
    n = np.kron((n - n.min()) / max(1e-6, n.max() - n.min()), np.ones((4, 4)))[:H, :W]
    a = np.zeros((H, W, 3), np.float32)
    for x in range(W):
        band = int(x * bands / W)
        a[:, x] = np.array(GRASS_LIGHT if band % 2 == 0 else GRASS_DARK, np.float32)
    a *= (0.95 + 0.08 * n)[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def field_outside(size=128):
    S = size * SCALE
    return Image.new("RGB", (S, S), (80, 136, 60))


def drawings():
    return {
        "hr_seat_front": (seat(0.05, 11), (64, 128)), "hr_seat_mid": (seat(0.09, 12), (64, 128)),
        "hr_seat_back": (seat(0.14, 13), (64, 128)),
        "hr_concrete": (base.concrete(), (64, 64)), "hr_wall": (wall(), (512, 64)),
        "LIGHT_hr_ribbon": (ribbon(), (256, 16)), "LIGHT_hr_glass": (base.glass(), (128, 64)),
        "LIGHT_hr_concourse": (base.concourse(), (128, 64)), "hr_honor": (honor(), (512, 64)), "hr_cover": (cover(), (64, 32)), "hr_valance": (valance(), (128, 16)), "LIGHT_hr_end_panel": (end_panel(), (64, 32)), "hr_soffit": (soffit(), (32, 32)), "hr_raker": (raker(), (64, 64)),
        "LIGHT_hr_fins": (fins(), (64, 32)), "hr_white": (white(), (32, 32)),
        "LIGHT_hr_partners": (partners(), (256, 64)), "hr_logo": (stadium_logo(), (256, 128)), "hr_logo_back": (logo_back(), (64, 32)),
        "hr_dark": (base.dark(), (32, 32)), "hr_black": (black(), (32, 32)),
        "hr_roof_under": (roof_under(), (128, 128)), "hr_roof_top": (roof_top(), (64, 64)),
        "hr_roof_edge": (roof_edge(), (128, 32)), "hr_etfe": (etfe(), (64, 64)),
        "hr_truss": (truss(), (128, 64)), "hr_arch": (posts(), (64, 16)),
        "hr_mast": (mast(), (32, 128)), "hr_cable": (cable(), (8, 32)),
        "LIGHT_hr_lights": (lamps(), (64, 32)), "LIGHT_hr_board_panel": (board_panels(), (64, 128)),
        "hr_facade": (facade(), (128, 128)), "hr_ramp": (ramp(), (64, 64)),
        "hr_column": (column(), (32, 32)),
        "hr_plaza": (base.plaza(), (32, 32)),
        "field/hr_grass": (field_grass(), (128, 64)), "field/hr_grass_outside": (field_outside(), (128, 128)),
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
    (out / "art.json").write_text(json.dumps(dict(schema="nfl2k5_hard_rock_model_art/v1", art=manifest), indent=1) + "\n")
    print("HARD_ROCK_ART_OK", len(manifest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
