#!/usr/bin/env python3
"""Art for the rebuilt MetLife Stadium (beta 81): plain building textures, drawn to the 2022 to 2026 photos, and the signs, cut
from the clubs' and partners' own logo files. Only the names on the plates of honour are set in a font.

  python3 tools/nfl2k5_metlife_stadium_art.py LOGO_DIR OUT_DIR MARKS_DIR

LOGO_DIR holds the official files as PNG with their sources in SOURCES.txt (Wikimedia Commons: Giants and Jets wordmarks,
MetLife, Moody's 2024, Verizon 2024, HCLTech, American Express 2018; worldvectorlogo: Bud Light) plus ny.png and
jets_logo.png (the clubs' nfl.com files) and nyg_wall_2026.png (the Giants' field wall out of their own photos) and nyj_wall_2026.png (the Jets'). OUT_DIR gets the plain textures, MARKS_DIR the ones that carry real marks.
"""
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT = "/usr/share/fonts/truetype/roboto/unhinted/RobotoCondensed-Bold.ttf"
BLUE, RED, GREEN, WHITE = (17, 52, 168), (167, 25, 48), (18, 87, 64), (240, 242, 243)


def noise(a, rng, s):
    return np.clip(a + rng.normal(0, s, a.shape[:2] + (1,)), 0, 255)


def rgba(a):
    a = np.asarray(a)
    if a.shape[2] == 3:
        a = np.dstack([a, np.full(a.shape[:2], 255.0)])
    return Image.fromarray(np.clip(np.round(a), 0, 255).astype(np.uint8), "RGBA")


# -- plain textures --------------------------------------------------------------------------------------------------------

def seats(rng):
    """One section (13 m) by 16 rows: charcoal seats with the scattered light ones, concrete treads and both half stairs."""
    a = np.zeros((128, 128, 3), float)
    a[:] = (86, 88, 92)
    for r in range(16):
        y = r * 8
        a[y:y + 2] = (128, 129, 128)                                 # the tread in front of the row
        for x in range(0, 128, 4):
            t = rng.random()
            c = (62, 65, 71) if t < 0.55 else ((84, 88, 95) if t < 0.80 else (138, 143, 149))
            a[y + 2:y + 7, x:x + 4] = c
            a[y + 2, x:x + 4] = np.array(c) * 1.18
            a[y + 2:y + 7, x + 3] = np.array(c) * 0.72
        a[y + 7] = (46, 48, 52)
    for r in range(32):
        y = r * 4
        for sl in (slice(0, 6), slice(122, 128)):
            a[y:y + 3, sl] = (178, 178, 173)
            a[y + 3, sl] = (132, 133, 130)
    return rgba(noise(a, rng, 3.0))


def tones(venue):
    team, team2 = ((14, 44, 150), RED) if venue == "s18" else ((18, 87, 64), WHITE)
    cols = [(232, 233, 232), (201, 191, 168), (163, 163, 158), (50, 52, 56), (127, 140, 152), (13, 14, 17), (62, 64, 68), (118, 121, 124),
            team, team2, (250, 240, 214), (58, 92, 48), (36, 46, 60), (186, 178, 162), (246, 246, 244), (206, 199, 184)]
    a = np.zeros((64, 64, 3))
    for k, c in enumerate(cols):
        a[(k // 4) * 16:(k // 4) * 16 + 16, (k % 4) * 16:(k % 4) * 16 + 16] = c
    return rgba(a)


def suites(rng, night):
    """Top half: the dark open concourse under a deck, its lamps and shop fronts. Bottom half: the suites behind their glass."""
    a = np.zeros((64, 128, 3), float)
    a[:32] = (30, 32, 37)
    a[0:4] = (44, 46, 50)
    for x in range(4, 128, 16):                                       # lamps under the slab
        a[3:5, x:x + 7] = (232, 224, 200)
    for x in range(0, 128, 32):
        a[8:32, x:x + 4] = (92, 92, 90)                               # columns
        a[14:26, x + 10:x + 24] = (86, 78, 66) if x % 64 else (56, 66, 82)
        a[15:18, x + 11:x + 23] = (196, 176, 140)
    b = a[32:]
    b[:] = (30, 38, 42)
    b[0:2] = (92, 94, 92)
    for y in range(3, 26):
        b[y] = np.array((44, 56, 60)) * (1.0 - 0.018 * y)                  # the glass: darker toward the floor
    for k in range(6):
        x0, x1 = round(k * 128 / 6), round((k + 1) * 128 / 6)
        warm = (0.55 + 0.6 * rng.random()) * (1.0 if night else 0.42)
        b[4:12, x0 + 2:x1 - 1] += np.array((112, 92, 62)) * warm            # the room's lit ceiling and back wall
        b[5:7, x0 + 6:x1 - 6] = np.array((246, 232, 198)) * (1.0 if night else 0.62)
        for _ in range(4):                                                 # people at the front
            x = x0 + 2 + int(rng.random() * (x1 - x0 - 6))
            c = ((176, 182, 190), (70, 84, 128), (120, 52, 56), (150, 128, 108))[int(rng.random() * 4)]
            b[19:26, x:x + 3] = c
            b[17:19, x:x + 2] = (168, 132, 108)
        b[2:27, x0:x0 + 1] = (150, 156, 158)
    b[26:32] = (122, 120, 112)
    a = noise(a, rng, 2.0)
    return rgba(a if night else a * np.array([0.80, 0.84, 0.92]))


def louvre(rng, venue=None):
    """32 x 256: 32 m of wall by its whole height, 35 aluminium fins (June 2026 and August 2022 photos). The fins stand out by
    different lengths, so they read wider or narrower in runs that end in steps; between them lies the building's shade,
    with its frames and a little daylight. At night (the Jets' own photo, September 2026) the fins stay dark; the home
    club's colour shows only in the gaps, strongest low on the wall, with warm lit windows behind some of them."""
    k, H, fins = 8, 256, 35
    pitch = H * k / fins
    face, lip, gap = np.array((234., 237., 243.)), np.array((190., 196., 206.)), np.array((116., 122., 134.))
    if venue:
        c = np.array((22, 74, 235) if venue == "s18" else (24, 176, 92), float)
        face, lip, gap = face * 0.10 + c * 0.05, face * 0.13 + c * 0.16, np.array((13., 16., 18.))
    a = np.zeros((H * k, 64, 3), float)
    a[:] = gap
    for x in range(64):
        a[:, x] *= 1.0 + 0.08 * math.sin(2 * math.pi * x / 64 + 0.7)
    if venue:
        t = np.arange(H * k) / (H * k)                                 # 0 at the wall's top; its upper third stays dark
        glow = np.interp(t, (0.0, 0.05, 0.28, 0.45, 1.0), (0.30, 0.08, 0.10, 0.62, 0.92))
        u = np.arange(64) / 64.0                                       # a field of colour, then a bay of lit glass
        field = np.clip((u - 0.34) / 0.10, 0, 1) * np.clip((1.0 - u) / 0.06, 0, 1)
        a += (glow[:, None] * (0.32 + 0.68 * field)[None, :])[..., None] * c
        for f in range(10, 33):                                        # floors behind the glass, some of them lit
            if rng.random() < 0.42:
                continue
            x, end = int(rng.integers(0, 7)), int(rng.integers(12, 23))
            tone = np.array(((236., 214., 170.), (214., 224., 226.))[int(rng.random() < 0.4)]) * float(rng.uniform(0.35, 0.95))
            while x < end:
                n = int(rng.integers(3, 9))
                a[int(f * pitch):int((f + 1) * pitch), x:min(x + n, end)] = tone * float(rng.uniform(0.75, 1.0))
                x += n + int(rng.integers(1, 4))
    for x in range(0, 64, 8):                                          # the frames behind
        a[:, x] *= 0.90
    for f in range(fins):
        base_w = 0.45 + 0.16 * (f / fins) ** 1.5                       # the lower fins are the deeper ones
        if f in (8, 15, 19, 22, 27):
            base_w += 0.12
        x = int(rng.integers(0, 64))
        left = 64
        while left > 0:
            n = min(left, int(rng.integers(12, 34)))
            w = base_w + float(rng.choice((-0.07, -0.03, 0.0, 0.0, 0.04, 0.08)))
            tone = 1.0 + float(rng.normal(0, 0.02))
            y0, y1, y2 = f * pitch + 1, f * pitch + w * pitch, f * pitch + (w + 0.13) * pitch
            for j in range(n):
                a[int(y0):int(y1), (x + j) % 64] = np.clip(face * tone, 0, 255)
                a[int(y1):int(y2), (x + j) % 64] = lip * tone
                a[int(y2):int(y2 + 0.12 * pitch), (x + j) % 64] *= 0.86  # its own shadow
            x += n
            left -= n
    a = a.reshape(H, k, 32, 2, 3).mean((1, 3))
    return rgba(noise(a, rng, 1.5))


def lot(rng):
    """128 x 64 = 43.2 x 38 m (drawn at twice the height): four rows of sixteen stalls and two aisles, on a game day: most stalls taken, no two rows alike."""
    k = 4
    im = Image.new("RGB", (128 * k, 128 * k), (104, 104, 107))
    d = ImageDraw.Draw(im)
    paint = [((226, 228, 230), 24), ((34, 36, 40), 23), ((120, 124, 130), 19), ((184, 188, 192), 15), ((44, 66, 112), 8),
             ((136, 34, 36), 6), ((92, 84, 74), 3), ((58, 76, 66), 2)]
    col, wt = [c for c, _w in paint], np.array([w for _c, w in paint], float)
    s, depth = 8 * k, 17.5 * k
    for r, (y, _up) in enumerate(((0, 0), (46.5 * k, 1), (64 * k, 0), (110.5 * k, 1))):
        for j in range(16):
            x = j * s
            d.line((x, y, x, y + depth), fill=(178, 178, 172), width=2)
            if rng.random() < (0.10, 0.22, 0.16, 0.30)[r]:
                continue
            c = np.array(col[int(rng.choice(len(col), p=wt / wt.sum()))], float)
            w, h = (5.4 + rng.uniform(0, 0.8)) * k, (13.0 + rng.uniform(-0.8, 1.8)) * k
            cx, cy = x + s / 2 + rng.uniform(-2, 2), y + depth / 2 + rng.uniform(-4, 4)
            q = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            d.rounded_rectangle([q[0] + 3, q[1] + 3, q[2] + 4, q[3] + 4], 5, fill=(66, 66, 70))
            d.rounded_rectangle(q, 6, fill=tuple(int(v) for v in c * 0.86))
            d.rounded_rectangle([q[0] + 2, cy - h * 0.24, q[2] - 2, cy + h * 0.30], 4, fill=(40, 46, 54))          # the glass
            d.rounded_rectangle([q[0] + 3, cy - h * 0.13, q[2] - 3, cy + h * 0.19], 3, fill=tuple(int(v) for v in c))    # the roof
    a = np.asarray(im.resize((128, 128), Image.LANCZOS), float)
    return rgba(noise(a, rng, 2.0))


def plaza(rng):
    """64 x 64 = 20 x 20 m of the plaza: warm concrete in 5 m bays with thin joints, a darker paver band and faint wear (June
    2026 and August 2022 drone photos). The game multiplies it with the material's own (196, 192, 184)."""
    n = 64
    f = np.fft.fft2(rng.normal(0, 1, (n, n)))
    k = np.hypot(np.fft.fftfreq(n)[:, None], np.fft.fftfreq(n)[None]) * n
    soft = np.real(np.fft.ifft2(f * np.exp(-(k / 6.0) ** 2)))
    a = np.array((236.0, 227.0, 211.0))[None, None] * (1 + 0.04 * soft / soft.std() + 0.012 * rng.normal(0, 1, (n, n)))[..., None]
    for y in range(4):                                                  # every bay was poured on its own day
        for x in range(4):
            a[y * 16:y * 16 + 16, x * 16:x * 16 + 16] *= 1 + float(rng.uniform(-0.022, 0.022))
    a[:, 33:39] *= 0.90
    a[::16] *= 0.87
    a[:, ::16] *= 0.87
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")


def plant(rng):
    """128 x 32 = 16 x 1.6 m of the roof's plant: silver units with grilles and dark gaps between them, seen from the front in
    the upper half and from above, with their fans, in the lower half."""
    k = 8
    im = Image.new("RGB", (128 * k, 32 * k), (44, 46, 50))
    d = ImageDraw.Draw(im)
    x = 0.0
    while x < 126:
        w = min(float(rng.choice((9, 11, 14, 18))), 128 - x - 1)
        if w < 7:
            break
        g = int(rng.integers(150, 206))
        c = (g, g + 3, g + 7)
        lo, hi = int((x + 0.6) * k), int((x + w) * k)
        top = int(rng.choice((1, 1, 3, 5)) * k)
        d.rectangle([lo, top, hi, 16 * k - 1], fill=c)
        for y in range(top + 3 * k, 13 * k, 2 * k):                         # the grille's slats
            d.rectangle([lo + k, y, hi - k, y + k - 1], fill=tuple(int(v * 0.62) for v in c))
        d.rectangle([lo, 14 * k, hi, 16 * k - 1], fill=(60, 62, 66))        # its feet in shade
        d.rectangle([lo, 17 * k, hi, 31 * k], fill=c)
        n = 2 if w > 12 else 1
        for j in range(n):                                                  # the fans
            cx, r_ = lo + (hi - lo) * (j + 0.5) / n, 0.40 * min((hi - lo) / n, 14 * k)
            d.ellipse([cx - r_, 24 * k - r_, cx + r_, 24 * k + r_], fill=(70, 73, 78))
            d.ellipse([cx - r_ * 0.3, 24 * k - r_ * 0.3, cx + r_ * 0.3, 24 * k + r_ * 0.3], fill=c)
        x += w + float(rng.choice((1.5, 2.5, 6)))
    return im.resize((128, 32), Image.LANCZOS)


def tree(logos):
    """64 x 64: a young street tree cut from Poly Haven's picture of its Small Tree 02 (CC0)."""
    im = Image.open(logos / "tree" / "tree_small_02.png").convert("RGBA")
    im = im.crop(im.getchannel("A").getbbox())
    a = np.asarray(im, float)
    al = a[..., 3:] / 255
    pm = np.dstack([a[..., :3] * al, a[..., 3]])
    q = np.dstack([np.asarray(Image.fromarray(pm[..., i].astype(np.float32), "F").resize((60, 63), Image.BOX)) for i in range(4)])
    out = np.zeros((64, 64, 4), float)
    m = q[..., 3:] / 255
    mean = q[..., :3].sum((0, 1)) / max(1e-6, float(m.sum()))
    rgb = np.where(m > 0.03, q[..., :3] / np.maximum(m, 0.03), mean)
    out[..., :3] = mean
    out[1:64, 2:62, :3] = np.clip(rgb * 1.25, 0, 255)
    out[1:64, 2:62, 3] = np.clip((q[..., 3] - 40) * 1.9, 0, 255)
    return rgba(out)


def base(rng, night):
    """Ground level under the louvres, 12 m a repeat: a limestone pier, dark doors and shop glass, the lit soffit."""
    a = np.zeros((64, 128, 3), float)
    a[:] = (30, 33, 38)
    a[0:4] = (70, 70, 68)
    a[4:7, 28:124] = (226, 214, 182) if night else (120, 118, 110)
    a[4:, 0:26] = (186, 178, 161)
    for y in range(12, 64, 13):
        a[y, 0:26] = (150, 143, 129)
    for x in range(30, 124, 12):
        a[16:60, x:x + 10] = (118, 104, 78) if night else (44, 53, 64)
        a[16:60, x] = (120, 124, 128)
        a[36, x:x + 10] = (120, 124, 128)
    a[60:] = (92, 90, 86)
    return rgba(noise(a, rng, 2.0))


def glass(rng, night):
    """The glass wall in the louvres' openings, 16 m a repeat."""
    a = np.zeros((64, 64, 3), float)
    a[:] = (88, 84, 70) if night else (48, 58, 71)
    for y in range(0, 64, 16):
        a[y:y + 8] *= 1.18
        a[y:y + 2] = (136, 140, 143)
        if night:
            a[y + 3:y + 5, 4:60:1] = (246, 232, 196)
    for x in range(0, 64, 8):
        a[:, x] = (118, 123, 128)
    return rgba(noise(a, rng, 2.0))


def solar(rng):
    """One canopy bay from above: 8 x 4 dark modules in white frames (the 2023 drone frames)."""
    a = np.zeros((64, 128, 3), float)
    a[:] = (98, 109, 115)
    a[1::4] = (110, 122, 127)
    a[:, 2::4] = a[:, 2::4] * 0.8 + 24
    for x in range(0, 128, 16):
        a[:, x] = (176, 184, 190)
    for y in range(0, 64, 16):
        a[y] = (176, 184, 190)
    a[:2], a[-2:], a[:, :2], a[:, -2:] = (198, 203, 207), (198, 203, 207), (198, 203, 207), (198, 203, 207)
    return rgba(noise(a, rng, 2.0))


def under(rng):
    """A canopy bay from below: the steel ladder frame against the modules' pale backs."""
    a = np.zeros((32, 64, 3), float)
    a[:] = (122, 142, 142)
    for x in range(0, 64, 16):
        a[:, x:x + 2] = (62, 72, 83)
    a[:3], a[-3:], a[15:17] = (62, 72, 83), (62, 72, 83), (74, 84, 95)
    return rgba(noise(a, rng, 1.5))


def lights(rng):
    """One canopy bay's inner truss, 14.5 x 4.1 m, open to the sky: the beam, the row of round floodlights on it, the light
    lattice under them with the catwalk's rails, and the boxes hung below (2022 sideline photo)."""
    k = 8
    im = Image.new("RGBA", (128 * k, 64 * k), (84, 104, 121, 0))
    d = ImageDraw.Draw(im)
    steel, thin = (98, 120, 138, 255), (84, 104, 121, 255)
    for i in range(9):                                                    # posts and diagonals of the lattice
        x = i * 16 * k
        d.line([x, 0, x, 51 * k], fill=thin, width=int(1.6 * k))
        d.line([x, 12 * k, x + 8 * k, 40 * k, x + 16 * k, 12 * k], fill=thin, width=int(0.9 * k))
    for y, w in ((13, 1.4), (27, 1.2), (39, 2.6), (49, 1.8)):
        d.rectangle([0, y * k, 128 * k, int((y + w) * k)], fill=steel)
    d.rectangle([0, 0, 128 * k, 10 * k], fill=steel)
    d.rectangle([0, 8 * k, 128 * k, 10 * k], fill=(66, 82, 96, 255))
    for i in range(15):
        x = (i * 8.4 + 5.2) * k
        d.ellipse([x - 3.5 * k, 11 * k, x + 3.5 * k, 21 * k], fill=(74, 88, 100, 255))
        d.ellipse([x - 2.8 * k, 12 * k, x + 2.8 * k, 20 * k], fill=(244, 250, 252, 255))
    for i, h in ((1, 9), (3, 6), (6, 9), (8, 6), (11, 9), (14, 7)):
        x = (i * 8 + 1) * k
        d.rectangle([x, 50 * k, x + 6 * k, (50 + h) * k], fill=(62, 78, 92, 255))
    return im.resize((128, 64), Image.LANCZOS)


# -- marks --------------------------------------------------------------------------------------------------------------------

class Marks:
    def __init__(self, d):
        self.d = Path(d)

    def __call__(self, name, tint=None):
        im = Image.open(self.d / f"{name}.png").convert("RGBA")
        im = im.crop(im.getchannel("A").getbbox())
        if tint is not None:
            a = np.asarray(im).copy()
            a[..., :3] = tint
            im = Image.fromarray(a, "RGBA")
        return im

    def metlife(self, name=(245, 246, 247)):
        """The mark in its colours, the name in ``name`` (white on the building)."""
        a = np.asarray(self("metlife")).copy()
        dark = (a[..., :3].max(2) < 90) & (a[..., 3] > 0)
        cols = np.where(dark.any(0))[0]
        a[:, cols.min() - 4:, :3] = name
        return Image.fromarray(a, "RGBA")

    def metlife_name(self, tint):
        a = np.asarray(self.metlife(tint))
        solid = a[..., 3].max(0) > 8
        x = a.shape[1] // 5
        while solid[x]:
            x += 1
        im = Image.fromarray(a[:, x:].copy(), "RGBA")
        return im.crop(im.getchannel("A").getbbox())

    def budlight(self, tint):
        """BUD LIGHT on one line, as the gate's roof carries it: the two words of the brand's own file side by side."""
        a = np.asarray(Image.open(self.d / "bl/bud-light.png").convert("RGB")).astype(int)
        ink = (a[..., 2] - a[..., 0] > 60)
        lab = components(ink)
        big = [(lab == k) for k, n in lab_sizes(lab) if 1500 < n and not touches_frame(lab == k)]
        rows = {}
        for m in big:
            ys, xs = np.where(m)
            rows.setdefault("top" if ys.mean() < 500 else "low", []).append(m)
        parts = [np.any(rows[k], axis=0) for k in ("top", "low")]
        return one_line(parts, tint, 0.42)

    def amex(self, tint):
        a = np.asarray(Image.open(self.d / "bl/w_American_Express_logo_(2018).png").convert("RGB")).astype(int)
        ink = a[..., 0] < 128
        lab = components(ink)
        sizes = lab_sizes(lab)
        big = max(sizes, key=lambda t: t[1])[0]
        letters = [(lab == k) for k, n in sizes if k != big and n > 60]
        ymid = np.mean([np.where(m)[0].mean() for m in letters])
        parts = [np.any([m for m in letters if (np.where(m)[0].mean() < ymid) == top], axis=0) for top in (True, False)]
        return one_line(parts, tint, 0.55)


def components(mask):
    from scipy import ndimage
    return ndimage.label(mask)[0]


def lab_sizes(lab):
    n = np.bincount(lab.ravel())
    return [(k, int(v)) for k, v in enumerate(n) if k and v]


def touches_frame(m):
    ys, xs = np.where(m)
    return xs.max() - xs.min() > 0.9 * m.shape[1]


def one_line(parts, tint, gap):
    ims = []
    for m in parts:
        ys, xs = np.where(m)
        ims.append(m[ys.min():ys.max() + 1, xs.min():xs.max() + 1])
    h = max(i.shape[0] for i in ims)
    w = sum(i.shape[1] for i in ims) + int(h * gap)
    out = np.zeros((h, w, 4), np.uint8)
    x = 0
    for i in ims:
        out[(h - i.shape[0]) // 2:(h - i.shape[0]) // 2 + i.shape[0], x:x + i.shape[1], 3] = i * 255
        x += i.shape[1] + int(h * gap)
    out[..., :3] = tint
    return Image.fromarray(out, "RGBA")


def put(im, mark, box, *, fill=1.0, align="c", stretch=1.0):
    """The mark at its own proportions inside the box (``stretch``: the texture's pixels are this much narrower than tall)."""
    x0, y0, x1, y1 = box
    k = min((x1 - x0) * fill / (mark.width * stretch), (y1 - y0) * fill / mark.height)
    m = mark.resize((max(1, round(mark.width * k * stretch)), max(1, round(mark.height * k))), Image.LANCZOS)
    x = x0 + (x1 - x0 - m.width) // 2 if align == "c" else x0
    im.alpha_composite(m, (int(x), int(y0 + (y1 - y0 - m.height) // 2)))
    return x, x + m.width


def letters(M, photo=None):
    """512 x 128: METLIFE STADIUM over MetLife's name alone and the mark with its name. The stadium's capitals are the
    building's own letters (``photo``: the rectified cut-out of the broadcast frame) or, without it, the drawn ones."""
    im = Image.new("RGBA", (2048, 512), (0, 0, 0, 0))
    if photo is not None:
        put(im, photo, (12, 12, 2036, 244))
    else:
        d = ImageDraw.Draw(im)
        size = 300
        while True:
            f = ImageFont.truetype(FONT, size)
            l, t, r, b = d.textbbox((0, 0), "METLIFE STADIUM", font=f)
            if r - l <= 2020 and b - t <= 236:
                break
            size -= 2
        d.text((1024 - (l + r) / 2, 128 - (t + b) / 2), "METLIFE STADIUM", font=f, fill=(238, 240, 242, 255))
    put(im, M.metlife_name((238, 240, 242)), (12, 268, 1012, 500))
    put(im, M.metlife(), (1036, 268, 2036, 500))
    return im.resize((512, 128), Image.LANCZOS)


def sponsors(M, venue):
    """256 x 256: six cells of 256 x 32, each partner on its ground colour, as the boards' strips and the gates show them, and
    under them the home club's banner (256 x 64)."""
    im = Image.new("RGBA", (1024, 1024), (10, 12, 16, 255))
    d = ImageDraw.Draw(im)
    w = (246, 247, 248)

    def cell(k, ground):
        d.rectangle([0, k * 128, 1023, k * 128 + 127], fill=ground + (255,))
        return 40, k * 128 + 14, 984, k * 128 + 114
    put(im, M("moodys", w), cell(0, (17, 24, 58)), fill=0.94)
    put(im, M.amex(w), cell(1, (20, 32, 70)), fill=0.94)
    put(im, M("verizon", w), cell(2, (10, 10, 12)), fill=0.94)
    b = cell(3, (74, 62, 150))
    g = np.linspace(0, 1, 1024)[None, :, None]
    grad = np.array((84, 60, 158)) * (1 - g) + np.array((38, 138, 150)) * g
    im.paste(rgba(np.repeat(grad, 128, 0)), (0, 384))
    put(im, M("hcltech", w), b, fill=0.94)
    put(im, M.metlife(w), cell(4, (12, 74, 138)), fill=0.94)
    put(im, M.budlight(w), cell(5, (30, 78, 160)), fill=0.86)
    im.paste(club(M, venue).resize((1024, 256), Image.LANCZOS), (0, 768))
    return im.resize((256, 256), Image.LANCZOS)


def club(M, venue):
    """256 x 64: the home club's banner on the gate openings' glass, in the shade of the opening as the 2026 broadcasts show it."""
    im = Image.new("RGBA", (1024, 256), ((22, 28, 48) if venue == "s18" else (18, 40, 38)) + (255,))
    if venue == "s18":
        put(im, M("giants_word", (152, 158, 168)), (30, 20, 994, 236), fill=0.96)
        return im.resize((256, 64), Image.LANCZOS)
    # the Jets' banner (week 10 of 2026, West VIP gate): the wordmark between two pairs of cut stripes; places measured there; it hangs
    # high, right under the ledge, so the gate's roof does not hide it
    d = ImageDraw.Draw(im)
    grey = (142, 160, 160)
    for y, left, right in ((54, (147, 161), (851, 838)), (120, (182, 194), (815, 801))):
        d.polygon([(8, y), (left[0], y), (left[1], y + 33), (8, y + 33)], fill=grey + (255,))
        d.polygon([(right[0], y), (994, y), (994, y + 33), (right[1], y + 33)], fill=grey + (255,))
    put(im, M("jets_word", grey), (270, 10, 790, 170), fill=0.98)
    return im.resize((256, 64), Image.LANCZOS)


def ribbon(M, venue):
    """512 x 32 = 40 x 1.25 m of the 200 level's LED ribbon (a texel is twice as wide as it is tall)."""
    im = Image.new("RGBA", (2048, 128), (BLUE if venue == "s18" else (16, 100, 70)) + (255,))
    w = (250, 251, 252)
    if venue == "s18":
        for k, (m, f) in enumerate(((M("giants_word", w), 0.80), (M("ny", w), 0.84), (M.metlife(w), 0.62), (M("giants_word", w), 0.80), (M("ny", w), 0.84),
                                    (M("moodys", w), 0.44))):
            put(im, m, (k * 341 + 20, 4, k * 341 + 321, 124), fill=f, stretch=0.5)
    else:
        for k, m in enumerate((M("jets_word", w), M.metlife(w), M("jets_word", w), M("jets_word", w))):
            put(im, m, (k * 512 + 40, 4, k * 512 + 472, 124), fill=0.80 if k != 1 else 0.60, stretch=0.5)
    return im.resize((512, 32), Image.LANCZOS)


def pylon(M, venue):
    """128 x 256: the gate pylons' LED face (80 of the width) and the narrow partner panel."""
    im = Image.new("RGBA", (512, 1024), (8, 9, 12, 255))
    d = ImageDraw.Draw(im)
    team = (12, 34, 112) if venue == "s18" else (14, 84, 58)
    d.rectangle([0, 0, 320, 1023], fill=team + (255,))
    # 5.9 x 16.8 m on 80 x 256 texels: a texel is 1.12 times wider than tall
    w = (246, 247, 249)
    put(im, M("ny" if venue == "s18" else "jets_logo"), (20, 90, 300, 440), fill=0.95, stretch=0.89)
    put(im, M("giants_word" if venue == "s18" else "jets_word", w), (20, 480, 300, 640), fill=0.98, stretch=0.89)
    for y in (700, 740) if venue == "s19" else (712,):
        d.rectangle([30, y, 290, y + 14], fill=(w if venue == "s19" else RED) + (255,))
    put(im, M.metlife(w), (30, 800, 290, 940), fill=0.95, stretch=0.89)
    # the pylons' own side, MetLife's mark over the X and O pattern, straightened from the week 10 broadcast of 2026 (median of
    # fourteen frames, so nothing that stood in front of it is left); before 2026 its rings were blue and its crosses green
    side = Image.open(M.d / "pylon_side_2026.png").convert("RGB")
    im.paste(side, (330, 0))
    return im.resize((128, 256), Image.LANCZOS)


def plates(venue):
    """256 x 256: the Ring of Honor. Jets: two columns of white plates, 128 x 16, the number in its oval on the left as on the
    2026 fascia. Giants: four columns of blue plates, 64 x 19 (week 11 of 2026): the number, the small first name over the
    family name."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from nfl2k5_metlife_model_art import roh_names
    if venue == "s18":
        return plates_giants(roh_names(venue))
    im = Image.new("RGBA", (1024, 1024), (234, 236, 236, 255))
    d = ImageDraw.Draw(im)
    ink, ph = (18, 80, 58), 64
    for i, text in enumerate(roh_names(venue)):
        x0, y0 = (i % 2) * 512, (i // 2) * ph
        size = ph
        left, num = 0, text.split(" ")[0]
        if num.isdigit():
            d.ellipse([x0 + 12, y0 + 8, x0 + 104, y0 + 56], outline=ink, width=5)
            f = ImageFont.truetype(FONT, 40)
            l, t, r, b = d.textbbox((0, 0), num, font=f)
            d.text((x0 + 58 - (l + r) / 2, y0 + 32 - (t + b) / 2), num, font=f, fill=ink + (255,))
            left, text = 104, text[len(num) + 1:]
        while True:
            f = ImageFont.truetype(FONT, size)
            l, t, r, b = d.textbbox((0, 0), text, font=f)
            if r - l <= 488 - left and b - t <= ph * 0.72:
                break
            size -= 1
        d.text((x0 + 256 + left / 2 - (l + r) / 2, y0 + ph / 2 - (t + b) / 2), text, font=f, fill=ink + (255,))
    return im.resize((256, 256), Image.LANCZOS)


def plates_giants(names):
    """Fifty plates of 64 x 19 texels, drawn four times as large."""
    im = Image.new("RGBA", (1024, 1024), (28, 46, 104, 255))
    ink = (226, 230, 238, 255)

    def fit(text, w, h):
        """The word as an ink mask, as large as the box allows; a long one is set a little narrower."""
        f = ImageFont.truetype(FONT, 100)
        l, t, r, b = f.getbbox(text)
        m = Image.new("L", (r - l, b - t), 0)
        ImageDraw.Draw(m).text((-l, -t), text, font=f, fill=255)
        k = h / m.height
        return m.resize((max(1, int(min(w, m.width * k))), h), Image.LANCZOS)
    for i, text in enumerate(names):
        x0, y0 = (i % 4) * 256, (i // 4) * 76
        num, rest = text.split(" ", 1)
        if not num.isdigit():
            num, rest = "", text
        first, last = ("Y. A.", "TITTLE") if rest.startswith("Y. A.") else rest.split(" ", 1)
        if first == "JIM" and last.startswith("LEE "):
            first, last = "JIM LEE", last[4:]
        n = fit(num, 60, 40) if num else None
        gap = 14 if n else 0
        room = 236 - (n.width + gap if n else 0)
        a, b = fit(first, room, 20), fit(last, room, 36)
        w = max(a.width, b.width)
        x = x0 + (256 - (w + gap + (n.width if n else 0))) // 2
        if n:
            im.paste(ink, (x, y0 + 24), n)
            x += n.width + gap
        im.paste(ink, (x + (w - a.width) // 2, y0 + 7), a)
        im.paste(ink, (x + (w - b.width) // 2, y0 + 32), b)
    return im.resize((256, 256), Image.LANCZOS)


def wall_giants(M):
    """512 x 256: the Giants' wrap of 2026: NEW YORK FOOTBALL GIANTS behind the posts, GO BIG BLUE small beside it and large in
    the corners, WORLD CHAMPIONS with the eight years beside the tunnel, the SINCE 1925 seal. All of it is the print itself,
    cut out of the club's game day photos and straightened (nyg_wall_2026.png: red channel = the white print, green channel =
    the red print); nothing is set in a font. The top row carries the club's two logo files."""
    im = Image.new("RGBA", (2048, 1024), (20, 58, 176, 255))
    d = ImageDraw.Draw(im)
    w = (244, 246, 248, 255)
    white, red, _ = Image.open(M.d / "nyg_wall_2026.png").convert("RGB").split()
    im.paste(w, (0, 0), white)
    im.paste((212, 40, 72, 255), (0, 0), red)
    put(im, M("ny"), (150, 22, 420, 226), fill=0.96)
    put(im, M("giants_word", w[:3]), (900, 22, 1660, 226), fill=0.96)
    for y in range(4):                                                    # the red foot of the pads
        d.rectangle([0, y * 256 + 238, 2047, y * 256 + 255], fill=(150, 34, 52, 255))
    return im.resize((512, 256), Image.LANCZOS)


def wall_jets(M):
    """512 x 256 at 64 texels a wall height: the regular green wrap of 2026 (Jets v Broncos in December; the white and the black
    wrap of September and November have the same signs). JETS between two white stripes behind the posts, the wide JETS of the
    sidelines, the jet in its oval and the NY panel beside the tunnels. The wide letters, the oval and NY are the print itself,
    cut out of the club's game day photos and straightened (nyj_wall_2026.png); nothing is set in a font."""
    im = Image.new("RGBA", (2048, 1024), GREEN + (255,))
    d = ImageDraw.Draw(im)
    w = (238, 240, 240)

    def stripes(y0, x0, x1, s0=0.0, s1=0.0):
        """Two stripes from x0 to x1 (at the wall's top); s0, s1: how far their cut ends lean over the wall's height."""
        for a, b in ((0.18, 0.41), (0.61, 0.84)):
            d.polygon([(x0 + s0 * a, y0 + a * 256), (x1 + s1 * a, y0 + a * 256), (x1 + s1 * b, y0 + b * 256), (x0 + s0 * b, y0 + b * 256)],
                      fill=w + (255,))
    stripes(0, 0, 292, 0, 189)
    stripes(0, 1678, 2047, -135, 0)
    put(im, M("jets_word", w), (560, 8, 1488, 248), fill=0.98)
    real = Image.open(M.d / "nyj_wall_2026.png").convert("L")
    im.paste(w + (255,), (0, 256), real.crop((0, 0, 1388, 256)))           # the wide JETS of the sidelines
    im.paste(w + (255,), (784, 512), real.crop((520, 256, 900, 512)))      # the jet in its oval
    im.paste(w + (255,), (1184, 512), real.crop((0, 256, 504, 512)))       # NY under the jet
    stripes(256, 1392, 1548, 0, -138)                                      # the stripes' cut ends beside the wide JETS
    stripes(256, 1873, 2047, -138, 0)
    put(im, M("jets_word", w), (20, 520, 748, 760), fill=0.94)             # the wordmark alone, behind the benches
    return im.resize((512, 256), Image.LANCZOS)


def main():
    logos, out, marks = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    marks.mkdir(parents=True, exist_ok=True)
    rng = lambda k: np.random.default_rng(8100 + k)                                       # noqa: E731
    M = Marks(logos)
    photo = logos / "metlife_stadium_letters.png"
    photo = Image.open(photo).convert("RGBA") if photo.is_file() else None
    plain = {"ml_seat": seats(rng(1)), "LIGHT_ml_suites": suites(rng(2), False), "LIGHT_ml_suites_n": suites(rng(2), True),
             "ml_louvre": louvre(rng(3)), "ml_louvre_n_s18": louvre(rng(3), "s18"), "ml_louvre_n_s19": louvre(rng(3), "s19"),
             "ml_base": base(rng(4), False), "ml_base_n": base(rng(4), True), "LIGHT_ml_glass": glass(rng(5), False),
             "LIGHT_ml_glass_n": glass(rng(5), True), "ml_ring_panel": solar(rng(6)), "ml_ring_under": under(rng(7)),
             "LIGHT_ml_lights": lights(rng(8)), "ml_tones_s18": tones("s18"), "ml_tones_s19": tones("s19"),
             "ml_lot": lot(rng(9)).resize((128, 64), Image.LANCZOS), "ml_tree": tree(logos), "ml_plant": plant(rng(10)), "ml_plaza": plaza(rng(11))}
    real = {"ml_letters": letters(M, photo)}
    for v in ("s18", "s19"):
        real[f"ml_sponsors_{v}"] = sponsors(M, v)
        real[f"LIGHT_ml_ribbon_{v}"] = ribbon(M, v)
        real[f"LIGHT_ml_pylon_{v}"] = pylon(M, v)
        real[f"ml_signs_{v}"] = plates(v)
    real["ml_wall_s19"] = wall_jets(M)
    real["ml_wall_s18"] = wall_giants(M)
    for d, group in ((out, plain), (marks, real)):
        for k, im in group.items():
            im.save(d / f"{k}.png")


if __name__ == "__main__":
    main()
