#!/usr/bin/env python3
"""Draw the indoor practice hall's pictures: deterministic, no marks of a club, the league or a sponsor.

  python3 tools/nfl2k5_practice_hall_art.py [OUT_DIR]

Read from dated pictures of real halls (docs/practice_hall/README.md): white insulated wall panels on steel girts, the
white deck and joists of the roof, open steel trusses, translucent panels, glazed sectional doors, wall pads.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "data/nfl2k5_practice_hall/art"
S = 4


def canvas(w, h, colour, seed, grain=3.0):
    r = np.random.default_rng(seed)
    a = np.zeros((h * S, w * S, 3), np.float32) + np.array(colour, np.float32)
    n = r.normal(0, 1, (h, w, 1)).astype(np.float32)
    n = np.asarray(Image.fromarray(n[..., 0]).resize((w * S, h * S), Image.BICUBIC))[..., None]
    return Image.fromarray(np.clip(a + n * grain, 0, 255).astype(np.uint8), "RGB")


def done(im, w, h):
    return im.resize((w, h), Image.LANCZOS).convert("RGBA")


def bar(d, box, colour, light=22, dark=34):
    """A steel member: lit upper or left edge, shaded lower or right edge."""
    x0, y0, x1, y1 = box
    d.rectangle(box, fill=colour)
    up = tuple(min(255, c + light) for c in colour)
    dn = tuple(max(0, c - dark) for c in colour)
    if x1 - x0 >= y1 - y0:
        d.rectangle((x0, y0, x1, y0 + S - 1), fill=up); d.rectangle((x0, y1 - S + 1, x1, y1 + S), fill=dn)
    else:
        d.rectangle((x0, y0, x0 + S - 1, y1), fill=up); d.rectangle((x1 - S + 1, y0, x1 + S, y1), fill=dn)


def panel():
    """One bay of wall, 9.75 x 7.1 m: insulated panels with their joints, four girts in front."""
    w, h = 128, 128
    im = canvas(w, h, (214, 216, 216), 11, 2.0); d = ImageDraw.Draw(im)
    for k in range(9):
        x = int(k * w * S / 8)
        d.line((x, 0, x, h * S), fill=(188, 191, 193), width=S)
        d.line((x + S, 0, x + S, h * S), fill=(226, 228, 228), width=S)
    for k in range(4):
        y = int((k + .5) * h * S / 4)
        d.rectangle((0, y + 7 * S, w * S, y + 12 * S), fill=(196, 199, 201))        # the girt's soft shadow
        bar(d, (0, y, w * S, y + 6 * S), (206, 209, 211))
    return done(im, w, h)


def deck():
    """The underside of the roof between two trusses, 9.75 m along u and one joist spacing (1.8 m) per eighth of v."""
    w, h = 128, 128
    im = canvas(w, h, (196, 199, 201), 12, 1.6); d = ImageDraw.Draw(im)
    for k in range(64):                                         # the deck's ribs
        x = k * w * S // 64
        d.rectangle((x, 0, x + S, h * S), fill=(182, 185, 188))
    for k in range(4):
        y = int((k + .5) * h * S / 4)
        d.rectangle((0, y + 5 * S, w * S, y + 9 * S), fill=(160, 164, 168))
        bar(d, (0, y, w * S, y + 5 * S), (222, 224, 225))
    return done(im, w, h)


def truss():
    """Two web panels of an open truss with both chords, alpha cut."""
    w, h = 128, 64
    im = Image.new("RGBA", (w * S, h * S), (214, 217, 219, 0)); d = ImageDraw.Draw(im)
    lit, mid, low = (236, 238, 239, 255), (214, 217, 219, 255), (158, 163, 168, 255)

    def member(p, q, t):
        d.line((*p, *q), fill=low, width=t * S)
        d.line((p[0], p[1] - S, q[0], q[1] - S), fill=mid, width=(t - 1) * S)
        d.line((p[0], p[1] - (t - 1) * S // 2, q[0], q[1] - (t - 1) * S // 2), fill=lit, width=S)
    H, W = h * S, w * S
    for k in (0, 1):
        x = k * W // 2
        member((x, H - 4 * S), (x + W // 4, 4 * S), 4)
        member((x + W // 4, 4 * S), (x + W // 2, H - 4 * S), 4)
        for xv in (x, x + W // 4):
            d.rectangle((xv - 1 * S, 0, xv + 2 * S, H), fill=mid); d.rectangle((xv + S, 0, xv + 2 * S, H), fill=low)
    d.rectangle((W - 1 * S, 0, W, H), fill=mid)
    for y in (0, H - 7 * S):
        d.rectangle((0, y, W, y + 7 * S), fill=mid)
        d.rectangle((0, y, W, y + 2 * S), fill=lit); d.rectangle((0, y + 5 * S, W, y + 7 * S), fill=low)
    a = np.asarray(im.resize((w, h), Image.LANCZOS)).copy()
    a[..., 3] = np.where(a[..., 3] >= 110, 255, 0)
    return Image.fromarray(a, "RGBA")


def translucent():
    """Translucent panels in their aluminium grid, daylight behind them: 9.75 m wide, 4 m high."""
    w, h = 128, 64
    im = canvas(w, h, (229, 238, 243), 13, 1.5); a = np.asarray(im).astype(np.float32).copy()
    r = np.random.default_rng(5)
    for i in range(8):
        for j in range(2):
            a[j * h * S // 2:(j + 1) * h * S // 2, i * w * S // 8:(i + 1) * w * S // 8] += r.uniform(-7, 6)
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    for k in range(17):
        x = k * w * S // 16; t = 2 if k % 2 == 0 else 1
        d.rectangle((x - t * S // 2, 0, x + t * S // 2, h * S), fill=(172, 184, 192) if t == 2 else (205, 216, 222))
    for k in range(3):
        y = k * h * S // 2
        d.rectangle((0, y - S, w * S, y + S), fill=(176, 187, 194))
    return done(im, w, h)


def door():
    """A sectional roll-up door: six sections, each with a row of glazed lights, in its steel frame."""
    w, h = 128, 128
    im = canvas(w, h, (150, 156, 161), 14, 1.5); d = ImageDraw.Draw(im); W, H = w * S, h * S
    m = 5 * S
    for j in range(6):
        y0, y1 = m + j * (H - m) // 6, m + (j + 1) * (H - m) // 6
        d.rectangle((m, y0, W - m, y1), fill=(198, 202, 205)); d.rectangle((m, y1 - 2 * S, W - m, y1), fill=(140, 146, 151))
        if j == 5:
            continue
        for i in range(6):
            x0, x1 = m + i * (W - 2 * m) // 6 + 2 * S, m + (i + 1) * (W - 2 * m) // 6 - 2 * S
            d.rectangle((x0, y0 + 3 * S, x1, y1 - 5 * S), fill=(214, 229, 237)); d.rectangle((x0, y0 + 3 * S, x1, y0 + 4 * S), fill=(150, 160, 167))
    return done(im, w, h)


def pad():
    """Wall padding: four 0.6 m panels with a stitched seam, neutral graphite blue."""
    w, h = 64, 64
    im = canvas(w, h, (62, 72, 86), 15, 2.0); a = np.asarray(im).astype(np.float32).copy()
    x = (np.arange(w * S) / (w * S) * 4) % 1
    a *= (0.80 + 0.30 * np.sin(np.pi * np.clip(x, 0, 1)) ** 0.5)[None, :, None]
    y = np.arange(h * S) / (h * S)
    a *= (1.06 - 0.16 * y)[:, None, None]
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    for k in range(5):
        d.line((k * w * S // 4, 0, k * w * S // 4, h * S), fill=(32, 38, 47), width=S)
    d.rectangle((0, 0, w * S, 2 * S), fill=(92, 102, 116)); d.rectangle((0, h * S - 3 * S, w * S, h * S), fill=(30, 34, 40))
    return done(im, w, h)


def duct():
    """A round galvanized duct with a seam ring every 2.4 m."""
    w, h = 32, 32
    y = np.arange(h * S) / (h * S)
    a = np.zeros((h * S, w * S, 3), np.float32) + np.array((172, 179, 184), np.float32)
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 2 * S, h * S), fill=(128, 135, 140)); d.rectangle((2 * S, 0, 3 * S, h * S), fill=(204, 209, 212))
    return done(im, w, h)


def track():
    """The rubber walkway round the turf."""
    w, h = 32, 32
    r = np.random.default_rng(16)
    a = np.zeros((h, w, 3), np.float32) + np.array((74, 77, 81), np.float32) + r.normal(0, 5, (h, w, 1))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


def led():
    """The lens of a high bay light, lit: white with a trace of its strips."""
    w, h = 32, 32
    im = Image.new("RGB", (w * S, h * S), (255, 255, 255)); d = ImageDraw.Draw(im)
    for k in range(5):
        d.rectangle((0, k * h * S // 4 - S, w * S, k * h * S // 4 + S), fill=(238, 243, 248))
    return done(im, w, h)


def _soft(peak, power, core=0.0):
    """White light that fades to nothing at the edge."""
    n = 64
    y, x = (np.mgrid[0:n, 0:n] + 0.5) / n * 2 - 1
    r = np.clip(np.hypot(x, y), 0, 1)
    a = peak * (0.5 + 0.5 * np.cos(np.pi * r)) ** power + core * np.exp(-(r / 0.16) ** 2)
    out = np.full((n, n, 4), 255.0)
    out[..., 3] = np.clip(a, 0, 1) * 255
    out[r >= 0.98, 3] = 0
    return Image.fromarray(np.rint(out).astype(np.uint8), "RGBA")


def glow():
    """The glare round a lit lamp."""
    return _soft(0.42, 2.2, 0.5)


def spot():
    """The soft patch of light on the roof beside a lamp."""
    return _soft(0.62, 1.1)


def mat():
    """Dark rubber matting under the benches, with light flecks and a seam."""
    w, h = 64, 64
    r = np.random.default_rng(18)
    a = np.zeros((h, w, 3), np.float32) + np.array((80, 83, 88), np.float32) + r.normal(0, 3.5, (h, w, 1))
    a[r.random((h, w)) < 0.02] += 22
    a[0] -= 14; a[:, 0] -= 14
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


def office():
    """The glass front of the coaches' balcony: a lit room behind it, no lettering."""
    w, h = 128, 64
    im = canvas(w, h, (96, 108, 118), 17, 2.0); d = ImageDraw.Draw(im); W, H = w * S, h * S
    d.rectangle((0, 0, W, H // 5), fill=(176, 184, 188))                               # the ceiling
    for k in range(4):
        d.rectangle((k * W // 4 + 8 * S, 3 * S, k * W // 4 + 24 * S, 6 * S), fill=(244, 247, 248))
    d.rectangle((0, H // 5, W, H * 6 // 10), fill=(132, 142, 149))
    d.rectangle((0, H * 7 // 10, W, H), fill=(70, 78, 86))                             # a counter
    im = im.filter(ImageFilter.GaussianBlur(3 * S)); d = ImageDraw.Draw(im)
    for k in range(5):
        x = k * W // 4
        d.rectangle((x - S, 0, x + S, H), fill=(206, 210, 212))
    d.rectangle((0, 0, W, 2 * S), fill=(206, 210, 212)); d.rectangle((0, H - 2 * S, W, H), fill=(206, 210, 212))
    return done(im, w, h)


ART_KEYS = dict(LIGHT_hall_office=office, hall_panel=panel, hall_deck=deck, hall_truss=truss, LIGHT_hall_trans=translucent, LIGHT_hall_door=door,
                hall_pad=pad, hall_duct=duct, hall_track=track, LIGHT_hall_led=led, LIGHT_hall_glow=glow,
                LIGHT_hall_spot=spot, hall_mat=mat)


def main(argv=None):
    out = Path((argv or sys.argv[1:] or [ART])[0]); out.mkdir(parents=True, exist_ok=True)
    for name, draw in ART_KEYS.items():
        draw().save(out / f"{name}.png", optimize=True)
    print("HALL_ART_OK", len(ART_KEYS), out)


if __name__ == "__main__":
    main()
