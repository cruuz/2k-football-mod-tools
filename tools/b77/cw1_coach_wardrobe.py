#!/usr/bin/env python3
"""cw1 (beta 81): the 2026 sideline wardrobe of the 32 head coaches, from ``cw1_wardrobe.json``.

12/22: another pass for realism: skin tones, clothes, equipment and body size. Until now every coach wore the 2004 polo (short sleeves, bare arms, a buckled belt
over pleated khakis) in 2026 colours. Per club this tool authors, from photos of this season:

* ``shirt.png`` (128x128, shirtShader1): the hoodie, quarter-zip, crew or vest he coaches in, with its drawstrings or
  zip, pocket, hem and the club's word mark; the cap patch (hatShader1) in the cap colour. The same art goes into the
  club's shared clothes texture (``sideline``), which is what the game draws on the sideline;
* ``jacket.png`` (128x128, jacketShader1): the cold and wet weather jacket, plain, with a thin zip (the 2004 piping and
  chest pockets are gone);
* ``arms.png`` (128x128, armsShader1): the long sleeves of that top with the cuff (no bare 2004 arms);
* ``logo.png`` keeps the club logo; the quad that shows it moves to his left chest (geometry). A word mark across the chest is
  printed on the shirt and that club's ``logo.png`` is clear;
* the wardrobe geometry: sleeves a little fuller than the bare arm, the top worn over the belt, the polo collar shaped
  into a hood, a stand collar or a crew neck, one logo on the jacket instead of two.

The cloth folds are the shading of the game's plain shirt and jacket (c07). Everything is painted at 4x at each texel's
own point on the body (centimetres), so every coach model gets the same garment.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools", ROOT / "tools" / "b77"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import cm1_coach_models as cm1  # noqa: E402
import co1_coach_art as co1  # noqa: E402

RECIPES = Path(__file__).resolve().with_name("cw1_wardrobe.json")
BODY = "coachBodyGrp1"
LOD = "coachLodGrp1"
BASE = "c07.iff"
N = 512                      # the 4x master of a 128 texture
MARKS = Path(os.environ.get("CW_MARKS", ROOT / "work/coach_marks"))          # the clubs' official artwork; --marks


def ss(a, b, x):
    return cm1.smoothstep(a, b, x)


def blur(a, s):
    from scipy import ndimage
    return ndimage.gaussian_filter(a, s, mode="nearest")


def rgb(c):
    return co1.hexrgb(c) if isinstance(c, str) else np.array(c, float)


def pos_map(scene, material):
    b = scene.shapes[BODY]
    p, tri, _alt = cm1.raster(b["U"], b["P"], cm1.tris_of(b, material), N, N)
    from scipy import ndimage
    idx = ndimage.distance_transform_edt(tri < 0, return_distances=False, return_indices=True)
    return p[idx[0], idx[1]], tri >= 0


def shade_of(rgba, holes=()):
    """The fold shading of a retail garment as a ratio around 1, with trims and hardware (``holes``: boxes in native
    texels, or a luminance test) painted out."""
    import cv2
    m = co1.up(rgba)[..., :3]
    lum = co1.luma(m)
    med = np.median(lum)
    bad = np.zeros(lum.shape, np.uint8)
    for x0, y0, x1, y1 in holes:
        bad[y0 * 4:y1 * 4, x0 * 4:x1 * 4] = 1
    # pixels whose colour is not the cloth's: piping, zip, buttons
    ch = m / (lum[..., None] + 1)
    ref = np.median(ch.reshape(-1, 3), axis=0)
    off = np.abs(ch - ref).max(-1) > .28
    bad |= cv2.dilate(off.astype(np.uint8), np.ones((9, 9), np.uint8))
    out = cv2.inpaint(np.uint8(np.clip(lum * 3, 0, 255)), bad, 9, cv2.INPAINT_TELEA).astype(float) / 3
    return np.clip(out / med, .5, 1.6)


DARK_LIFT = 120.0


class Cloth:
    """A garment canvas: a colour per texel with the fold shading applied at the end."""

    def __init__(self, shade, colour, gain=1.0, lift=1.0):
        self.shade = 1 + (shade - 1) * gain
        self.lift = lift                                    # smooth cloth without folds needs less of it
        self.c = np.zeros((N, N, 3)) + rgb(colour)
        self.dark = np.ones((N, N))

    def over(self, alpha, colour):
        a = np.clip(alpha, 0, 1)[..., None]
        self.c = self.c * (1 - a) + rgb(colour) * a

    def image(self, image, x, y, box, mask):
        """Lay RGBA ``image`` over the box (x0, y0, x1, y1 in cm, y up) of the surface coordinates x, y."""
        x0, y0, x1, y1 = box
        h, w = image.shape[:2]
        u, v = (x - x0) / (x1 - x0), (y1 - y) / (y1 - y0)
        hit = (u >= 0) & (u < 1) & (v >= 0) & (v < 1) & mask
        import cv2
        s = cv2.remap(image.astype(np.float32), (u * w - .5).astype(np.float32), (v * h - .5).astype(np.float32),
                      cv2.INTER_AREA if False else cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        a = np.where(hit, s[..., 3] / 255, 0)[..., None]
        self.c = self.c * (1 - a) + s[..., :3] * a

    def line(self, d, half, strength):
        self.dark *= 1 - strength * np.clip(1 - np.abs(d) / half, 0, 1)

    def done(self):
        lum = co1.luma(self.c)[..., None]
        r = (self.shade * self.dark)[..., None]
        # black and navy cloth is not ink: the game's lights take dark cloth down to a flat black (seen in the running
        # game, 12/23), so it is lifted and its folds are drawn stronger
        lift = np.clip((70 - lum) / 70, 0, 1) * DARK_LIFT * self.lift
        hue = 1 + (self.c / np.maximum(lum, 8) - 1) * .35
        out = self.c * r + hue * lift * (.55 + (r - 1) * 1.5)
        a = np.full((N, N, 1), 255.0)
        return np.uint8(np.clip(np.rint(np.concatenate([out, a], -1)), 0, 255))


def artwork(r):
    """The club's official artwork (``marks/<file>``, fetched from the club, ESPN or sportslogos.net; never drawn here),
    cut out, as float RGBA. ``tint`` prints the same official shape in one ink, as the team hoodies do."""
    spec = r["mark"]
    with Image.open(MARKS / spec["file"]) as im:
        a = np.asarray(im.convert("RGBA"), float)
    if spec.get("crop"):
        x0, y0, x1, y1 = spec["crop"]
        h, w = a.shape[:2]
        a = a[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
    if spec.get("cut") or a[..., 3].min() > 250:                                  # a flat background: cut it out by its colour
        bg = np.median(np.concatenate([a[:3, :3, :3].reshape(-1, 3), a[-3:, -3:, :3].reshape(-1, 3)]), axis=0) \
            if not spec.get("bg") else rgb(spec["bg"])
        d = np.abs(a[..., :3] - bg).max(-1)
        far = spec.get("far") or np.percentile(d, 99)
        k = np.clip(d / far, 0, 1)
        a[..., 3] = k * 255
        a[..., :3] = np.where(k[..., None] > .05, np.clip((a[..., :3] - bg * (1 - k[..., None])) / np.maximum(k[..., None], .05), 0, 255), a[..., :3])
    if spec.get("tint"):
        a[..., :3] = rgb(spec["tint"])
    hit = a[..., 3] > 20
    ys, xs = np.nonzero(hit)
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def lettering(r, c, x, y, front):
    """A mark across the chest is printed on the shirt itself, where it bends with the cloth. The game's own chest panel is
    flat, hangs on the shoulder and went into the shirt with every move of the arm (running game, 12/23: "Steelers" read
    "elers"); its texture is clear for these clubs."""
    a = artwork(r)
    width, (cx, cy) = r["mark"].get("width", 28.0), r["mark"].get("xy", [0.0, 34.5])
    pre = a.copy()
    pre[..., :3] *= a[..., 3:] / 255
    size = (256, max(1, round(256 * a.shape[0] / a.shape[1])))
    im = np.stack([np.asarray(Image.fromarray(pre[..., k].astype(np.float32)).resize(size, Image.BOX if a.shape[1] > 256 else Image.LANCZOS))
                   for k in range(4)], -1)
    im[..., :3] = np.where(im[..., 3:] > 1, im[..., :3] * 255 / np.maximum(im[..., 3:], 1), rgb(r["mark"].get("tint", r["top"])))
    high = width * size[1] / size[0]
    k = min(1.0, 13.5 / high)
    c.image(np.clip(im, 0, 255), x, y, (cx - width * k / 2, cy - high * k / 2, cx + width * k / 2, cy + high * k / 2), front > 0)


def mark(r):
    """logo.png (64x64): the club's mark where the chest panel samples (u 0-1, v 0.46-1.04, clamped); clear where it is
    printed on the shirt (``lettering``)."""
    if r["mark"]["at"] == "chest":
        return np.zeros((64, 64, 4), np.uint8)
    a = artwork(r)
    W, H = 60 * 4, 29 * 4                                     # the last row stays clear: the game holds the edge texel
    s = min(W / a.shape[1], H / a.shape[0])
    lw, lh = max(1, round(a.shape[1] * s)), max(1, round(a.shape[0] * s))
    pre = a.copy(); pre[..., :3] *= a[..., 3:] / 255
    im = np.stack([np.asarray(Image.fromarray(pre[..., c].astype(np.float32)).resize((lw, lh), Image.BOX if s < 1 else Image.LANCZOS))
                   for c in range(4)], -1)
    canvas = np.zeros((256, 256, 4))
    y0, x0 = 48 * 4 - lh // 2, 128 - lw // 2                  # centred on v = 0.75
    canvas[y0:y0 + lh, x0:x0 + lw] = im
    small = canvas.reshape(64, 4, 64, 4, 4).mean((1, 3))
    al = small[..., 3:]
    col = np.where(al > 1, small[..., :3] * 255 / np.maximum(al, 1), 0)
    # the colour carries on under the clear edge, so filtering never pulls a dark fringe into the mark
    from scipy import ndimage
    idx = ndimage.distance_transform_edt(al[..., 0] <= 40, return_distances=False, return_indices=True)
    col = col[idx[0], idx[1]]
    return np.uint8(np.clip(np.rint(np.concatenate([col, al], -1)), 0, 255))


_MAPS: dict = {}


def maps(retail):
    if not _MAPS:
        scene = cm1.Scene(cm1.read_archive(retail, BASE), BASE)
        rows = {}
        from mod_editor.core import nfl2k5_modern_metlife as mm
        for t in scene.rec["embedded_textures"]:
            a, _ = mm.read_p8(bytes(scene.decoded), int(scene.rec["system_bytes"]), t)
            for m in t.get("mapped_material_names") or ():
                rows.setdefault(m, np.asarray(a, np.uint8))
        _MAPS.update(scene=scene, tex=rows, shirt=pos_map(scene, "shirtShader1"), jacket=pos_map(scene, "jacketShader1"),
                     arms=pos_map(scene, "armsShader1"), hat=pos_map(scene, "hatShader1"))
        _MAPS["s_shirt"] = shade_of(rows["shirtShader1"], [(26, 46, 41, 80), (0, 0, 14, 46), (102, 0, 128, 26)])
        _MAPS["s_jacket"] = shade_of(rows["jacketShader1"], [(20, 68, 88, 92), (47, 52, 56, 128), (0, 42, 128, 49),
                                                            (8, 5, 96, 12), (96, 12, 128, 34)])
        _MAPS["u"] = np.meshgrid((np.arange(N) + .5) / N, (np.arange(N) + .5) / N)
    return _MAPS


def strings(c, x, y, front, colour, top=53.0, low=(27.0, 31.0), gap=3.2):
    for side, end in ((-1, low[0]), (1, low[1])):
        xc = side * (gap + .035 * (top - y) + .35 * np.sin((top - y) * .22 + side))
        a = np.clip(1.6 - np.abs(x - xc) / .55, 0, 1) * ss(end, end + .4, y) * (1 - ss(top, top + .4, y)) * front
        c.line(np.where(front > 0, x - xc - .8, 99), .8, .25)
        c.over(a, colour)
        tip = np.clip(1.4 - np.hypot(x - xc, (y - end) * .6) / .7, 0, 1) * front
        c.over(tip, colour)


def shirt(r, retail):
    m = maps(retail)
    p, _hit = m["shirt"]
    U, V = m["u"]
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    torso = V > .365
    front = (torso & (U < .5)).astype(float)
    back = torso & (U >= .5)
    sleeve = (V <= .365) & (U > .115) & (U < .5)
    collar = (V <= .365) & (U <= .115)
    style = r["style"]
    far = ss(27, 33, np.abs(x)) * (V <= .37)
    fold = m["s_shirt"] * (1 - far) + (1 + (blur(m["s_shirt"], 22) - 1) * .6) * far
    c = Cloth(fold, r["top"])
    if "sleeve" in r:
        c.over((sleeve | (collar & (np.abs(x) > 30))).astype(float), r["sleeve"])
    if style in ("hoodie", "crew", "qzip", "fullzip", "vest"):
        hem = 9.0
        c.line(np.where(torso, y - hem - (.22 * np.abs(x)) * 0 - 2.0, 99), .7, .35)
        if style == "hoodie":
            rib = (np.sin(np.arctan2(x, z + 3) * 70) * .5 + .5) * ((y < hem + 2) & torso)
            c.dark *= 1 - .16 * rib
    if style == "hoodie" and r.get("pocket", True):
        ax = np.abs(x)
        c.line(np.where(front > 0, np.where((ax < 8.5), y - 25.5, 99), 99), .55, .32)
        edge = np.where((y > 12) & (y < 25.5), ax - (8.5 + (25.5 - y) * .36), 99)
        c.line(np.where(front > 0, edge, 99), .55, .42)
    if style in ("qzip", "fullzip", "vest"):
        low = 33.0 if style == "qzip" else 0.0
        zc = r.get("zip", "#2a2a2c")
        on = front * ss(low, low + .4, y)
        c.line(np.where(on > 0, np.abs(x) - 1.3, 99), .7, .3)
        c.over(np.clip(1.15 - np.abs(x) / .5, 0, 1) * on, zc)
    if style == "hoodie":
        # the hood: its opening in shadow, the thick edge lit
        neck = collar & (np.abs(x) < 30)
        c.dark[neck] *= .80
        c.dark *= np.where(torso, 1 - .22 * ss(46, 53, y) * (1 - ss(7, 15, np.abs(x))), 1)
        if r.get("strings"):
            strings(c, x, y, front, r["strings"], low=(38.5, 40.5) if r["mark"]["at"] == "chest" else (29.0, 32.0))
    if style == "crew":
        neck = collar & (np.abs(x) < 30)
        c.dark[neck] *= .95
    if r["mark"]["at"] == "chest":
        lettering(r, c, x, y, front)
    out = c.done()
    x0, y0, x1, y1 = (v * 4 for v in co1.CAP_BOX)
    p, hit = m["hat"]
    ax, y, z = np.abs(p[..., 0]), p[..., 1], p[..., 2]
    cap = Cloth(np.ones((N, N)), r["cap"], lift=.65)
    yy = np.linspace(0, 1, y1 - y0)[:, None]
    cap.dark[y0:y1, x0:x1] *= 1.06 - .12 * yy
    way = np.degrees(np.arctan2(ax, z - 3))
    crown = hit & (y > 76.5) & ~((z > 14.6) & (y < 79))
    for seam in (55.0, 118.0):                               # the panels of the crown
        cap.dark *= np.where(crown, 1 - .22 * np.exp(-((way - seam) / 5.0) ** 2), 1)
    if r.get("cap_pattern"):                                  # a tone-on-tone digital print
        rng = np.random.default_rng(81)
        cells = np.kron(rng.random((N // 8, N // 8)), np.ones((8, 8))) * .55 + np.kron(rng.random((N // 4, N // 4)), np.ones((4, 4))) * .45
        cap.over(np.where(cells > .55, .75, 0) * (blur(np.ones((N, N)), 1)), r["cap_pattern"])
    if r.get("brim_edge"):
        cap.over((hit & (ax < 8.2) & (V * 128 > 17.9) & (V * 128 < 18.6) & (U * 128 > 121)).astype(float), r["brim_edge"])
    out[y0:y1, x0:x1] = cap.done()[y0:y1, x0:x1]
    if r.get("brim"):
        peak = hit & (z > 14.6) & (y < 79)
        peak[int(17.0 * 4):y1, x0:x1] = True
        peak[:, :x0] = peak[:, x1:] = False
        out[peak] = cap_brim(r["brim"], N, N)[peak]
    return out


def cap_brim(colour, h, w):
    b = Cloth(np.ones((N, N)), colour)
    return b.done()[:h, :w]


def arms(r, retail):
    m = maps(retail)
    p, _hit = m["arms"]
    J = m["scene"].joints
    E, W = J[BODY + ":lelbow"], J[BODY + ":lhand"]
    q = p.copy(); q[..., 0] = np.abs(q[..., 0])
    t = ((q - E) @ (W - E)) / ((W - E) @ (W - E))             # 0 elbow, 1 hand joint
    noise = cm1.fbm3(q * [1.0, .5, .5], 6.0, 3, 5) if True else 0
    crease = np.sin(t * 17 + noise * 5) * .5 + .5
    c = Cloth(1 + .22 * (noise - noise.mean()) / (noise.std() + 1e-6) * .35 - .05 * crease ** 3, r.get("sleeve", r["top"]), lift=.75)
    cuff = r.get("cuff_at", .70)
    c.line(t - cuff, .02, .45)
    if r.get("cuff"):
        c.over(ss(cuff, cuff + .02, t), r["cuff"])
    ang = np.arctan2(q[..., 1] - 48, q[..., 2] - 20)
    if r["style"] in ("hoodie", "crew"):
        c.dark *= 1 - .14 * (np.sin(ang * 26) * .5 + .5) * (t > cuff)
    c.dark *= np.where(q[..., 1] < 47, .90, 1.0)
    if sum(rgb(r.get("cuff") or r.get("sleeve", r["top"]))) < 200:      # the hem of a dark cuff catches the light
        c.over(np.clip(1.3 - np.abs(t - .97) / .035, 0, 1) * .30, "#8a8a90")
    return c.done()


def jacket(r, retail):
    m = maps(retail)
    p, _hit = m["jacket"]
    U, V = m["u"]
    x, y = p[..., 0], p[..., 1]
    j = dict(r.get("cold") or {})
    c = Cloth(m["s_jacket"], j.get("top", r["top"]))
    torso = V > .365
    front = (torso & (U > .1)).astype(float) * (p[..., 2] > 2)
    if j.get("yoke"):
        c.over(((y > 40) & torso).astype(float), j["yoke"])
    c.line(np.where(torso, y + 2.5, 99), .6, .3)
    on = front
    c.line(np.where(on > 0, np.abs(x) - 1.2, 99), .7, .28)
    c.over(np.clip(1.15 - np.abs(x) / .45, 0, 1) * on, j.get("zip", r.get("zip", "#2a2a2c")))
    ax = np.abs(x)
    c.line(np.where((front > 0) & (y > 6) & (y < 21), ax - (12.5 + (21 - y) * .22), 99), .5, .45)
    return c.done()


# --- the man under the clothes --------------------------------------------------------------------------------------
#
# Half widths, front and back depths (cm, from the spine axis z = 1) of his top at five heights of the bind pose, read
# against the season's photographs; ``leg``/``arm``/``neck`` scale those round their bones. The game has no body-type
# field for a coach (his record only names the model), so the build is the mesh itself: the shirt, the jacket, the
# trousers, the sleeves and the neck all take the same man. 2004's heaviest coach (c21, Reid) is 23/25 at the waist.
HEIGHTS = (45, 35, 25, 15, 5)
BUILDS = {
    "lean": dict(w=(21.5, 18.4, 17.6, 17.4, 17.4), f=(12.6, 14.0, 14.4, 14.4, 14.2), b=(13.2, 12.4, 12.2, 12.6, 13.4),
                 leg=.92, arm=.90, neck=.96, slope=3.6, sink=.6),
    "regular": dict(w=(22.6, 20.2, 19.6, 19.6, 19.6), f=(13.4, 15.2, 16.2, 16.6, 16.4), b=(13.6, 13.0, 13.0, 13.6, 14.4),
                    leg=1.0, arm=1.0, neck=1.04, slope=3.0, sink=1.0),
    "athletic": dict(w=(24.6, 22.4, 20.6, 19.8, 19.8), f=(15.2, 16.4, 15.8, 15.6, 15.4), b=(15.2, 14.6, 13.6, 13.6, 14.4),
                     leg=1.06, arm=1.16, neck=1.16, slope=2.6, sink=1.0),
    "big": dict(w=(25.2, 23.6, 22.8, 22.6, 22.4), f=(16.0, 18.6, 20.0, 20.6, 19.8), b=(15.2, 15.0, 15.0, 15.6, 16.2),
                leg=1.10, arm=1.18, neck=1.20, slope=2.8, sink=1.5),
    # the arms hang from joints that cannot move, so a big belly goes forward more than sideways
    "heavy": dict(w=(27.6, 27.0, 27.2, 27.4, 26.6), f=(18.6, 24.8, 29.8, 32.6, 31.0), b=(16.6, 17.2, 17.8, 18.6, 18.8),
                  leg=1.22, arm=1.30, neck=1.36, slope=2.4, sink=2.2),
}


def build_of(r):
    b = r.get("build", "regular")
    return dict(BUILDS[b]) if isinstance(b, str) else dict(BUILDS[b.get("like", "regular")], **b)


def limb(J, sides, names):
    """Bone segments of a limb for the left side (x > 0), as points."""
    return [J[n] for n in names]


def round_bone(P, J, names, factor, wt=None):
    """Points moved away from (or toward) the polyline ``names`` by ``factor`` (a number or one per bone knot)."""
    s = np.where(P[:, 0] < 0, -1.0, 1.0)[:, None] * [1, 0, 0] + [0, 1, 1]
    a = P * s
    pts = [J[n] for n in names]
    best_d, best_c, best_t = np.full(len(P), np.inf), np.zeros_like(P), np.zeros(len(P))
    for k in range(len(pts) - 1):
        o, e = pts[k], pts[k + 1]
        t = np.clip(((a - o) @ (e - o)) / ((e - o) @ (e - o)), 0, 1)
        c = o + t[:, None] * (e - o)
        d = np.linalg.norm(a - c, axis=1)
        w = d < best_d
        best_d = np.where(w, d, best_d)
        best_c = np.where(w[:, None], c, best_c)
        best_t = np.where(w, k + t, best_t)
    f = np.interp(best_t, np.arange(len(factor)), factor) if np.ndim(factor) else factor
    f = 1 + (np.asarray(f) - 1) * (1 if wt is None else wt)
    return (best_c + (a - best_c) * np.reshape(f, (-1, 1))) * s


AXIS = 1.0


def physique(scene, P, r):
    """The body (bind pose, cm) in the coach's own build: one man under the shirt, the jacket and the trousers."""
    b, m = scene.shapes[BODY], build_of(r)
    J = {k.split(":")[1]: v for k, v in scene.joints.items() if k.startswith(BODY)}
    Q = P.copy()
    idx = {k: np.unique(cm1.tris_of(b, k)) for k, _n in b["mats"]}
    Y = np.array(HEIGHTS[::-1], float)
    want = {k: np.array(m[k][::-1], float) for k in "wfb"}

    def measure(v):
        out = {k: [] for k in "wfb"}
        for y in Y:
            q = P[v[(np.abs(P[v, 1] - y) < 5) & (np.abs(P[v, 0]) < (24 if y > 40 else 27))]]
            out["w"].append(np.abs(q[:, 0]).max()); out["f"].append(q[:, 2].max() - AXIS); out["b"].append(AXIS - q[:, 2].min())
        out["b"][0] = max(out["b"][0], out["b"][1])          # the shirt's own hem is tucked in at the back
        return {k: np.array(v) for k, v in out.items()}

    def fill(v, have, extra):
        y = P[v, 1]
        k = {n: np.interp(y, Y, (want[n] + extra[n]) / have[n]) for n in "wfb"}
        fade = 1 - ss(44, 55, y)                                # the shoulders and the arms keep their bones
        side = 1 - ss(21, 30, np.abs(P[v, 0])) * ss(30, 42, y)
        for n in k:
            k[n] = 1 + (k[n] - 1) * fade * side
        z = P[v, 2] - AXIS
        Q[v, 0] = P[v, 0] * k["w"]
        front = ss(-3, 3, z)
        Q[v, 2] = AXIS + z * (k["f"] * front + k["b"] * (1 - front))
    zero = dict(w=0.0, f=0.0, b=0.0)
    sh, ja, pa = idx["shirtShader1"], idx["jacketShader1"], idx["pantsShader1"]
    hs = measure(sh)
    fill(sh, hs, zero)
    fill(ja, measure(ja), dict(w=2.6, f=2.6, b=3.0))
    # trousers: the waist under the top, then each leg round its own bone
    y = P[pa, 1]
    legs = round_bone(P[pa], J, ("lfemur", "ltibia", "lfoot"), [m["leg"], 1 + (m["leg"] - 1) * .7, 1.0])
    hip = P[pa].copy()
    kw = np.interp(y, [-25, -5, 5, 15], [m["leg"], *(np.array([want["w"][0], want["w"][0], want["w"][1]]) - 1.2)
                                          / np.array([21.2, 17.8, 14.5])])
    kf = np.interp(y, [-25, -5, 5, 15], [m["leg"], (want["f"][0] - 4) / 14.5, (want["f"][0] - 3) / 14.3, (want["f"][0] - 3) / 14.3])
    kb = np.interp(y, [-25, -5, 5, 15], [m["leg"], (want["b"][0] + .5) / 15.8, (want["b"][0] - 1.0) / 15.5, 1.0])
    z = hip[:, 2] - AXIS
    front = ss(-3, 3, z)
    hip[:, 0] *= np.minimum(kw, 1.30)
    hip[:, 2] = AXIS + z * (np.minimum(kf, 1.75) * front + kb * (1 - front))
    w = ss(-26, -6, y)[:, None]
    Q[pa] = legs * (1 - w) + hip * w
    # arms and sleeves
    arm = [1 + (m["arm"] - 1) * .55, m["arm"], 1 + (m["arm"] - 1) * .85, 1 + (m["arm"] - 1) * .35, 1.0]
    for name in ("armsShader1", "shirtShader1", "jacketShader1"):
        v = idx[name]
        v = v[np.abs(P[v, 0]) > 20]
        wt = ss(20, 32, np.abs(P[v, 0])) * (1 if name != "shirtShader1" else 1)
        up = P[v, 1] > 38
        Q[v] = np.where(up[:, None], round_bone(Q[v], J, ("lhumerus", "ltwist", "lelbow", "lwrist", "lhand"), arm, wt), Q[v])
    # the shoulders slope from the neck to the joint and round off over it (the 2004 body ended in a flat shelf)
    top = np.concatenate([sh, ja])
    top = np.unique(top)
    k = ss(9, 20, np.abs(P[top, 0])) * (1 - ss(26, 44, np.abs(P[top, 0]))) * ss(44, 54, P[top, 1])
    Q[top, 1] -= m["slope"] * k
    return Q


def neck_size(P, k, y0=47.0, y1=55.0):
    """The neck and everything that lies on it (collar, hood) scaled round the neck's axis."""
    w = ss(y0, y1, P[:, 1]) * (1 - ss(13, 21, np.abs(P[:, 0])))
    f = 1 + (k - 1) * w
    c = np.array([0, 0, -1.0])
    out = P.copy()
    out[:, 0] = P[:, 0] * f
    out[:, 2] = c[2] + (P[:, 2] - c[2]) * f
    return out


# --- geometry ---------------------------------------------------------------------------------------------------------

def reshape(scene, P, r, neck):
    """New body positions (bind pose, cm) for the wardrobe of recipe ``r``: sleeves, hem, collar and logo quads."""
    b = scene.shapes[BODY]
    J = {k.split(":")[1]: v for k, v in scene.joints.items() if k.startswith(BODY)}
    Q = P.copy()
    idx = {k: np.unique(cm1.tris_of(b, k)) for k, _n in b["mats"]}
    E, W, H = J["lelbow"], J["lhand"], J["lhumerus"]
    U = b["U"]

    def bone(q):
        s = np.where(q[:, 0] < 0, -1.0, 1.0)[:, None] * [1, 0, 0] + [0, 1, 1]
        a = q * s
        best = None
        for k, (o, e) in enumerate(((H, E), (E, W))):
            t = np.clip(((a - o) @ (e - o)) / ((e - o) @ (e - o)), -.5 if k == 0 else 0, 1 if k == 0 else 1.4)
            d = a - (o + t[:, None] * (e - o))
            n = np.linalg.norm(d, axis=1)
            if best is None:
                best = (t.copy(), d.copy(), n.copy(), (o + t[:, None] * (e - o)))
            else:
                w = n < best[2]
                best = (np.where(w, k + t, best[0]), np.where(w[:, None], d, best[1]), np.where(w, n, best[2]),
                        np.where(w[:, None], o + t[:, None] * (e - o), best[3]))
        return best, s
    fit = {"hoodie": 1.0, "vest": .8, "fullzip": .9, "qzip": .7, "crew": .5}[r["style"]]
    v = idx["armsShader1"]
    (t, d, n, c), s = bone(P[v])
    big = build_of(r)["arm"]
    want = (np.interp(t, [.8, 1.2, 1.6, 1.8, 2.0], [6.9, 6.7, 5.9, 5.0, 4.4]) - (1 - fit) * .8) \
        * np.interp(t, [.8, 1.6, 2.0], [big, 1 + (big - 1) * .8, 1 + (big - 1) * .3])
    grow = np.maximum(want / np.maximum(n, 1e-6), 1.0)
    Q[v] = (c + d * grow[:, None]) * s
    # the polo sleeve's hem closes onto the sleeve below it
    v = idx["shirtShader1"]
    v = v[np.abs(P[v, 0]) > 34]
    (t, d, n, c), s = bone(P[v])
    k = ss(.6, .9, t)
    lim = (np.interp(t, [.6, .9, 1.0], [7.5, 7.05, 6.95]) - (1 - fit) * .8) * big
    n2 = np.where(n > lim, n * (1 - k) + lim * k, n)
    Q[v] = (c + d * (n2 / np.maximum(n, 1e-6))[:, None]) * s
    style = r["style"]
    sh = idx["shirtShader1"]
    # worn over the belt: the hem drops and hangs clear of the trousers all round
    v = sh[(np.abs(P[sh, 0]) < 30) & (P[sh, 1] < 16)]
    k = 1 - ss(5, 14, P[v, 1])
    drop = {"crew": 8.0}.get(style, 7.0)
    centre = np.array([0, 0, AXIS])
    flat = lambda a: (a - centre) * [1, 0, 1]  # noqa: E731
    rad = flat(P[v])
    out = rad / np.maximum(np.linalg.norm(rad, axis=1, keepdims=True), 1e-6)
    q = P[v] + k[:, None] * out * (1.2 + .8 * fit) - np.c_[0 * k, k * drop, 0 * k]
    pv = P[idx["pantsShader1"]]
    pr = flat(pv)
    pn = np.linalg.norm(pr, axis=1)
    for i in range(len(v)):
        near = (np.abs(pv[:, 1] - q[i, 1]) < 5) & ((pr @ out[i]) > .93 * pn)
        if near.any():
            want = pn[near].max() + 1.1
            have = np.linalg.norm(flat(q[i][None])[0])
            q[i] += out[i] * max(0.0, want - have)
    Q[v] = q
    bib, smooth = neckline(P, Q, U, cm1.tris_of(b, "shirtShader1"), style, neck)
    v = idx["jacketShader1"]
    Q[v] = neck_size(Q[v], build_of(r)["neck"])
    return Q, bib, smooth


# One closed ring round the coach's own neck, in place of the 2004 polo collar: height of its top edge (front, side,
# back), how far it stands off the neck, how far out and down its outer edge lies (front, back), depth of the lining.
COLLAR = {
    "crew": dict(top=(54.8, 58.2, 60.2), gap=(.7, .05), out=(1.4, 1.1), drop=(1.5, 1.4), lift=(.8, .55), rim=1.4),
    "hoodie": dict(top=(56.6, 61.2, 63.2), gap=(1.7, 2.4), out=(3.6, 5.2), drop=(4.4, 9.5), lift=(1.5, 2.6), rim=3.0),
    "stand": dict(top=(57.6, 61.0, 63.4), gap=(.9, .8), out=(1.0, .9), drop=(3.4, 3.0), lift=(.5, .5), rim=3.2)}
RING_Z = .4


def ring_angle(p):
    """Way round the neck, 0 = front, pi = back (left side positive)."""
    return np.arctan2(p[..., 0], p[..., 2] - RING_Z)


def neckline(P, Q, U, T, style, neck):
    """The polo collar becomes a crew band, a hood or a stand collar. The mesh keeps its rows (outer edge u < 0.03,
    fold 0.06-0.09, lining 0.12 of the collar strip of the shirt texture) and each goes on one smooth curve round
    ``neck`` (the points of the coach's own neck); the open placket and the shirt's neck hole close onto that curve."""
    c = COLLAR.get(style, COLLAR["stand"])
    v = np.unique(T)
    # the connected parts: the body of the shirt, the collar (outer edge and fold), its lining, two scraps of placket
    part = {int(i): int(i) for i in v}

    def root(x):
        while part[x] != x:
            part[x] = part[part[x]]
            x = part[x]
        return x
    for t in T:
        for i in t[1:]:
            part[root(int(t[0]))] = root(int(i))
    label = np.array([root(int(i)) for i in v])
    parts = {int(q): v[label == q] for q in np.unique(label)}
    middle = [q for q in parts.values() if np.abs(P[q, 0]).max() < 14 and P[q, 1].min() > 46]
    collar = max(middle, key=len)
    lining = max((q for q in middle if q is not collar), key=len)
    tips = np.concatenate([q for q in middle if q is not collar and q is not lining] or [np.zeros(0, int)])
    torso = max((q for q in parts.values() if np.abs(P[q, 0]).max() < 26), key=len)
    na, nr = ring_angle(neck), np.hypot(neck[:, 0], neck[:, 2] - RING_Z)

    def height(t):
        return np.interp(np.abs(t), [0, .5, 1.0, np.pi / 2, 2.3, np.pi],
                         [c["top"][0], c["top"][0] + .12 * (c["top"][1] - c["top"][0]),
                          c["top"][0] + .5 * (c["top"][1] - c["top"][0]), c["top"][1],
                          c["top"][1] + .75 * (c["top"][2] - c["top"][1]), c["top"][2]])

    def radius(t):
        """The neck's own radius that way, where the ring runs."""
        d = np.abs(np.angle(np.exp(1j * (na - t))))
        w = np.exp(-(d / .28) ** 2 - ((neck[:, 1] - (height(t) - 1.0)) / 1.8) ** 2) + 1e-12
        return float(((w * nr ** 6).sum() / w.sum()) ** (1 / 6))
    grid = np.linspace(0, np.pi, 41)
    prof = np.array([(radius(t) + radius(-t)) / 2 for t in grid])
    prof = np.convolve(np.pad(prof, 3, mode="reflect"), np.ones(7) / 7, "valid")

    def at(t, off, down):
        k = float(ss(.9, 2.6, abs(t)))
        mix = lambda q: q[0] * (1 - k) + q[1] * k  # noqa: E731
        r = np.interp(abs(t), grid, prof) + mix(c["gap"]) + off * mix(c["out"])
        return np.array([r * np.sin(t), height(t) - down * mix(c["drop"]), RING_Z + r * np.cos(t)])
    # each row keeps its columns, spread from the middle of the chest (the 2004 collar stood open there)
    WAY = {"edge": ([0, 54, 65, 79, 99, 114, 142, 180], [0, 0, 50, 72, 94, 114, 143, 180]),
           "fold": ([0, 44, 47, 54, 72, 94, 114, 143, 180], [0, 0, 48, 52, 72, 94, 114, 143, 180]),
           "lining": ([0, 32, 48, 76, 92, 108, 134, 180], [0, 0, 50, 72, 94, 114, 143, 180])}

    def way(i, row):
        t = float(ring_angle(P[i]))
        return np.radians(np.interp(abs(np.degrees(t)), *WAY[row])) * (1 if t >= 0 else -1)
    smooth = None
    # no placket on what he wears: its two flaps join the curve of the chest beside them
    def chest(sel):
        return np.c_[np.ones(len(sel)), Q[sel, 0] ** 2, Q[sel, 1], Q[sel, 1] ** 2, np.abs(Q[sel, 0])]
    f0 = torso[(Q[torso, 2] > 5) & (np.abs(P[torso, 0]) < 13) & (P[torso, 1] > 26) & (P[torso, 1] < 53)]
    flap = f0[np.abs(P[f0, 0]) < 4.6]
    side = f0[np.abs(P[f0, 0]) >= 4.6]
    if len(side) > 8 and len(flap):
        # the points beside the flaps may all stand at one width: the curve across is then a chest's own (a held prior)
        prior = np.array([[0, 60.0, 0, 0, 0, 60.0 * -.024], [0, 0, 0, 0, 12.0, 0.0]])
        fit = np.linalg.lstsq(np.r_[chest(side), prior[:, :5]], np.r_[Q[side, 2], prior[:, 5]], rcond=None)[0]
        k = ss(26, 32, P[flap, 1]) * (1 - ss(50.5, 53, P[flap, 1]))
        Q[flap, 2] += (chest(flap) @ fit + .15 - Q[flap, 2]) * k
        x, y = Q[flap, 0], Q[flap, 1]
        nn = np.c_[-(2 * fit[1] * x + fit[4] * np.clip(x / 2.0, -1, 1)), -(fit[2] + 2 * fit[3] * y), np.ones(len(flap))]
        smooth = (flap, nn / np.linalg.norm(nn, axis=1, keepdims=True), k)
    # the shirt stays under the collar that lies on it
    edge = np.array([i for i in collar if U[i, 0] <= .03])
    ea, er, ey = ring_angle(Q[edge]), np.hypot(Q[edge, 0], Q[edge, 2] - RING_Z), Q[edge, 1]
    o = np.argsort(ea)
    for i in torso:
        t, q = float(ring_angle(Q[i])), float(np.hypot(Q[i, 0], Q[i, 2] - RING_Z))
        r1, y1 = (float(np.interp(t, ea[o], a[o], period=2 * np.pi)) for a in (er, ey))
        r0 = float(np.hypot(*(at(t, 0, 0) - [0, 0, RING_Z])[[0, 2]]))
        if Q[i, 1] > 44 and q < r1 * 1.06:
            k = np.clip((q - r0) / max(r1 - r0, .1), 0, 1)
            Q[i, 1] = min(Q[i, 1], float(height(t)) * (1 - k) + y1 * k - .55)
    for i in lining:
        if U[i, 0] < .1 and P[i, 1] > 54:
            Q[i] = at(way(i, "fold"), 0, 0)
        else:
            t = way(i, "lining")
            Q[i] = at(t, 0, 0) - np.array([np.sin(t), 0, np.cos(t)]) * (c["gap"][0] + .8) - [0, 3.0, 0]
    for i in tips:                                            # the button tab goes away under the band
        Q[i] = at(0.0, .2, 0) - [0, c["rim"] + .5, 0]
    # the shirt's neck hole: its rim goes under the band, what is near follows
    from collections import Counter
    weld = {}
    w = {i: weld.setdefault(tuple(np.round(P[i], 2)), len(weld)) for i in torso}
    TT = [t for t in T if np.isin(t, torso).all()]
    edges = Counter(tuple(sorted((w[t[k]], w[t[(k + 1) % 3]]))) for t in TT for k in range(3))
    rim = {n for e, m in edges.items() if m == 1 for n in e}
    rim = np.array([i for i in torso if w[i] in rim and P[i, 1] > 48 and np.hypot(P[i, 0], P[i, 2]) < 14.5])
    rest = np.array([i for i in torso if i not in set(rim.tolist())])
    goal = np.array([at(float(ring_angle(P[i])) if abs(P[i, 0]) > 4 or P[i, 2] < 4 else P[i, 0] * .11, .55, 0) for i in rim])
    goal[:, 1] -= c["rim"]
    front = (np.abs(P[rim, 0]) < 4) & (P[rim, 2] > 6)        # the two lips of the placket meet in the middle
    goal[front, 0] = 0
    move = goal - Q[rim]
    d = np.linalg.norm(P[rest][:, None] - P[rim][None], axis=2)
    k = np.exp(-(d / 3.0) ** 2) + 1e-9
    f = (1 - ss(1.0, 9.0, d.min(1)))[:, None]
    Q[rest] += (k[..., None] * move[None]).sum(1) / k.sum(1)[:, None] * f
    Q[rim] = goal
    solid = [Q[t] for t in TT if P[t, 1].min() > 40]

    def top(x, z):
        """Height of the shirt over the point (x, z), None beside it."""
        best = None
        for a, e, d in solid:
            det = (e[0] - a[0]) * (d[2] - a[2]) - (d[0] - a[0]) * (e[2] - a[2])
            if abs(det) < 1e-9:
                continue
            g = ((x - a[0]) * (d[2] - a[2]) - (d[0] - a[0]) * (z - a[2])) / det
            f_ = ((e[0] - a[0]) * (z - a[2]) - (x - a[0]) * (e[2] - a[2])) / det
            if g >= -.02 and f_ >= -.02 and g + f_ <= 1.02:
                y = a[1] + g * (e[1] - a[1]) + f_ * (d[1] - a[1])
                best = y if best is None else max(best, y)
        return best

    def draped(t, under):
        """The outer edge: out from the ring and down onto the shirt, with the thickness of the cloth under it."""
        k = float(ss(.9, 2.6, abs(t)))
        q = at(t, 1.0 + .03 * under, 1.0)
        lift = c["lift"][0] * (1 - k) + c["lift"][1] * k
        y = top(q[0], q[2])
        ring = float(height(t))
        q[1] = q[1] if y is None else min(max(y + lift, q[1]), ring - .5)
        if under:                                            # the cloth closes onto the shirt: no slot under its edge
            q = at(t, .96, 1.0) * [1, 0, 1] + [0, q[1], 0]
            y = top(q[0], q[2])
            q[1] = q[1] - .35 if y is None else max(min(q[1] - .35, y - .3), q[1] - lift * 1.3 - .3)
        return q
    for i in collar:
        Q[i] = at(way(i, "fold"), 0, 0) if U[i, 0] > .03 else draped(way(i, "edge"), U[i, 0] < .0055)
    band = Q[np.array([t for t in T if np.isin(t, collar).all()])]
    near = np.array([t for t in TT if P[t, 1].max() > 48 and Q[t, 2].max() > 2])
    Q[:] = behind(band, near, Q, .1)[0]
    solid[:] = [Q[t] for t in TT if P[t, 1].min() > 40]      # and the band's edge closes onto it where it now is
    for i in collar:
        if U[i, 0] < .0055:
            Q[i] = draped(way(i, "edge"), True)

    def bib(H, rim):
        """The chest skin of the head model kept behind the shirt that now closes over it. The skin at the sides and the
        back of the neck ends above a 2026 collar: ``rim``, its open edge, goes on down inside the ring, so nobody looks
        past the neck into the shirt."""
        t = ring_angle(H)
        r = np.hypot(H[:, 0], H[:, 2] - RING_Z)
        under = height(t) - H[:, 1]
        lim = np.interp(np.abs(t), grid, prof) - .5 + .5 * np.maximum(under - 1.0, 0)
        g = np.where(under > 0, np.minimum(1, lim / np.maximum(r, 1e-6)), 1.0)
        out = np.c_[H[:, 0] * g, H[:, 1], RING_Z + (H[:, 2] - RING_Z) * g]
        for i in rim:
            if abs(t[i]) > .9 and -3 < -under[i] < 7:
                rad = float(np.interp(abs(t[i]), grid, prof)) - .15
                out[i] = [rad * np.sin(t[i]), min(H[i, 1], float(height(t[i])) - 1.6), RING_Z + rad * np.cos(t[i])]
        return out
    return bib, smooth


def open_edge(T, P):
    """The vertices on the open edge of a mesh whose seams hold doubled points."""
    from collections import Counter
    weld = {}
    w = {int(i): weld.setdefault(tuple(np.round(P[i], 2)), len(weld)) for i in np.unique(T)}
    edges = Counter(tuple(sorted((w[int(t[k])], w[int(t[(k + 1) % 3])]))) for t in T for k in range(3))
    rim = {n for e, m in edges.items() if m == 1 and e[0] != e[1] for n in e}
    return np.array([i for i, n in w.items() if n in rim], int)


def behind(S, T, P, clear):
    """``P`` with every triangle of ``T`` on the front of the body pushed back until none comes through the surface
    ``S`` (triangles, n x 3 x 3). The deepest poke left (cm) goes with it."""
    m = 16                                                   # fine enough for a crease of the shirt
    bary = np.array([[i, j, m - i - j] for i in range(m + 1) for j in range(m + 1 - i)]) / m
    a, e, d = S[:, 0], S[:, 1] - S[:, 0], S[:, 2] - S[:, 0]
    det = e[:, 0] * d[:, 1] - d[:, 0] * e[:, 1]
    ok = np.abs(det) > 1e-9
    a, e, d, det = a[ok], e[ok], d[ok], det[ok]
    P, worst = P.copy(), 0.0
    for _ in range(14):
        worst, need = 0.0, np.zeros(len(P))
        for t in T:
            q = bary @ P[t]
            x, y = q[:, 0:1] - a[:, 0], q[:, 1:2] - a[:, 1]
            g, f = (x * d[:, 1] - d[:, 0] * y) / det, (e[:, 0] * y - x * e[:, 1]) / det
            z = np.where((g >= 0) & (f >= 0) & (g + f <= 1), a[:, 2] + g * e[:, 2] + f * d[:, 2], -np.inf).max(1)
            poke = np.where(np.isfinite(z) & (z > 0) & (q[:, 2] > 0), q[:, 2] + clear - z, 0)
            m = float(poke.max())
            if m > 0:
                worst = max(worst, m - clear)
                need[t] = np.maximum(need[t], m)
        if not need.any():
            break
        P[:, 2] -= need
    return P, worst


def tuck(scene, Q, H):
    """The chest of the head model (``H``, in body space) stays behind the shirt that now closes over it."""
    b, head = scene.shapes[BODY], scene.shapes["coachHeadGrp1"]
    S = Q[cm1.tris_of(b, "shirtShader1")]
    T = cm1.tris_of(head, "headShader1")
    return behind(S[(S[..., 1].max(1) > 38) & (S[..., 2].max(1) > 0)],
                  T[(H[T][..., 1].min(1) < 57) & (H[T][..., 2].max(1) > 2)], H, .35)


def surface(scene, Q, material, pts, lift, shape=BODY):
    """``pts`` (x, y) set onto the front of ``material``'s surface at positions ``Q``, ``lift`` cm proud of it."""
    b = scene.shapes[shape]
    T = cm1.tris_of(b, material)
    out = []
    for x, y in pts:
        best = None
        for t in T:
            a, c, d = Q[t]
            m = np.array([[c[0] - a[0], d[0] - a[0]], [c[1] - a[1], d[1] - a[1]]])
            det = np.linalg.det(m)
            if abs(det) < 1e-9:
                continue
            s, r = np.linalg.solve(m, [x - a[0], y - a[1]])
            if s >= -1e-3 and r >= -1e-3 and s + r <= 1.001:
                z = a[2] + s * (c[2] - a[2]) + r * (d[2] - a[2])
                if best is None or z > best:
                    best = z
        out.append([x, y, (best if best is not None else 12) + lift])
    return np.array(out)


def bones(raw):
    """{shape: (joint index per point x4, weights, joint names, parents)} of the two bodies, from the exporter."""
    import tempfile
    import nfl_txtr as tx
    from mod_editor.core import nfl2k5_models as models
    ch, key = tx.parse_chunks(raw)[0], models.model_key(0, 0)
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "s.gltf"
        models.export_model(models.ModelSpanSource({key: raw[:0x20 + ch.stored_size]}), key, p)
        g, blob = json.loads(p.read_text(encoding="utf-8")), p.with_suffix(".bin").read_bytes()

    def acc(i):
        a = g["accessors"][i]
        bv = g["bufferViews"][a["bufferView"]]
        n = {"SCALAR": 1, "VEC4": 4}[a["type"]]
        kind = {5126: np.float32, 5123: np.uint16, 5125: np.uint32, 5121: np.uint8}[a["componentType"]]
        return np.frombuffer(blob, kind, count=a["count"] * n, offset=bv.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, n)
    parent = {c: i for i, node in enumerate(g["nodes"]) for c in node.get("children", [])}
    out = {}
    for k, mesh in enumerate(g["meshes"]):
        if mesh["name"] not in (BODY, LOD):
            continue
        js = g["skins"][next(n["skin"] for n in g["nodes"] if n.get("mesh") == k)]["joints"]
        count = mesh["extras"]["nfl2k5_vertex_count"]
        J, W = np.zeros((count, 4), int), np.zeros((count, 4))
        for pr in mesh["primitives"]:
            vi, w = acc(pr["attributes"]["_NFL_VERTEX_INDEX"])[:, 0].astype(int), acc(pr["attributes"]["WEIGHTS_0"]).astype(float)
            J[vi], W[vi] = acc(pr["attributes"]["JOINTS_0"]), w / np.maximum(w.sum(1, keepdims=True), 1e-9)
        out[mesh["name"]] = (J, W, [g["nodes"][j]["name"].split(":")[1] for j in js],
                             [js.index(parent[j]) if parent.get(j) in js else -1 for j in js])
    return out


# how far shoulders, chest and waist turn on the sideline (joint, axis, degrees): hands on the hips, arms crossed, a lean
SWAY = [[("rcollar", 0, 20)], [("rcollar", 1, 20)], [("rcollar", 1, -20)], [("rcollar", 2, 20)], [("rcollar", 2, -20)],
        [("lcollar", 0, -20)], [("lcollar", 1, 20)], [("lcollar", 1, -20)], [("lcollar", 2, 20)], [("thorax", 0, 12)],
        [("waist", 0, 15)], [("waist", 0, -15)]]
# the far model's mark hangs on the upper arm as well: the arms are down there and swing from that
DOWN = [("rhumerus", 2, 62), ("lhumerus", 2, -62)]
SWAY_FAR = [m + DOWN for m in SWAY] + [
    [(side + "humerus", axis, d)] + DOWN for side in "rl" for axis, d in ((0, 40), (0, -40), (1, 30), (1, -30), (2, 20), (2, -20))] + [
    [("rcollar", 0, 15), ("rhumerus", 0, d), ("rhumerus", 1, e)] + DOWN for d in (25, -25) for e in (15, -15)] + [
    [("rcollar", 1, c), ("rhumerus", 0, d)] + DOWN for c in (15, -15) for d in (25, -25)]


def sway(scene, shape, P, moves):
    """One of the two bodies in a pose: the joints of ``moves`` turned (the first one last), the game's own weights."""
    J, W, names, parents = scene.bones[shape]
    turn = {}
    for name, axis, degrees in moves:
        a, b = [(1, 2), (2, 0), (0, 1)][axis]
        c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
        R = np.eye(3)
        R[a, a] = R[b, b] = c
        R[a, b], R[b, a] = -s, s
        turn[name] = turn.get(name, np.eye(3)) @ R
    whole = {}

    def matrix(i):
        if i < 0:
            return np.eye(4)
        if i not in whole:
            M = np.eye(4)
            if names[i] in turn:
                at = np.asarray(scene.joints[f"{shape}:{names[i]}"], float)
                M[:3, :3], M[:3, 3] = turn[names[i]], at - turn[names[i]] @ at
            whole[i] = matrix(parents[i]) @ M
        return whole[i]
    A = np.array([matrix(i) for i in range(len(names))])
    H = np.c_[P, np.ones(len(P))]
    return sum(W[:, k:k + 1] * np.einsum("nij,nj->ni", A[J[:, k], :3], H) for k in range(4))


def front_of(tris, pts):
    """The front (largest z) of the triangles at the points (x, y); -99 beside them."""
    a, c, d = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    det = c[:, 0] * d[:, 1] - c[:, 1] * d[:, 0]
    ok = np.abs(det) > 1e-9
    a, c, d, det = a[ok], c[ok], d[ok], det[ok]
    x, y = pts[:, :1] - a[:, 0], pts[:, 1:2] - a[:, 1]
    s, r = (x * d[:, 1] - y * d[:, 0]) / det, (y * c[:, 0] - x * c[:, 1]) / det
    hit = (s >= -1e-3) & (r >= -1e-3) & (s + r <= 1.001)
    return np.where(hit, a[:, 2] + s * c[:, 2] + r * d[:, 2], -99.0).max(1)


def inked(r):
    """Where the chest panel shows a mark (64x64): the club's own, or for a clear panel a round one a new club may put there."""
    if r["mark"]["at"] != "chest":
        return mark(r)[..., 3] > 60
    y, x = np.mgrid[:64, :64]
    return np.hypot(x - 31.5, (y - 47.5) * 2) < 28


def ride(scene, Q, v, ink, shape=BODY, poses=SWAY, clear=.12):
    """The chest panel hangs on the shoulder with one edge and the shirt under it does not (see ``lettering``). Its points
    come forward until the cloth stays under it (where the mark has ``ink``) in every one of ``poses``."""
    b, Q = scene.shapes[shape], Q.copy()
    T, cloth = cm1.tris_of(b, "shirtLogoShader1"), cm1.tris_of(b, "shirtShader1")
    bary = np.array([[i, j, 8 - i - j] for i in range(9) for j in range(9 - i)]) / 8
    for _ in range(12):
        worst = np.zeros(len(Q))
        for pose in poses:
            X = sway(scene, shape, Q, pose)
            for t in T:
                uv = bary @ b["U"][t]
                px = np.floor(uv * 64).astype(int)
                on = (px >= 0).all(1) & (px < 64).all(1)
                on[on] = ink[px[on, 1], px[on, 0]]
                if not on.any():
                    continue
                s = bary[on] @ X[t]
                deep = front_of(X[cloth], s[:, :2]) + clear - s[:, 2]
                for d, w in zip(deep, bary[on]):
                    if d > 0:
                        worst[t] = np.maximum(worst[t], d * w / (w @ w))
        if worst.max() < .02:
            break
        Q[v, 2] += worst[v]
    return Q


def panel(r):
    """(width, centre) of the chest panel: on the left breast, also where the club's mark is printed on the shirt (its panel
    is clear, but a club's coach can move to a club whose mark is on it)."""
    own = r["mark"] if r["mark"]["at"] != "chest" else {}
    return own.get("width", 15.0), own.get("xy", [10.5, 41.5])


def logos(scene, P, Q, r):
    """One club logo, on his left chest: the shirt quad moves across, the jacket's two marks become one."""
    b = scene.shapes[BODY]
    Q = Q.copy()
    width, (cx, cy) = panel(r)
    v = np.unique(cm1.tris_of(b, "shirtLogoShader1"))
    # the retail quad: three columns by two rows. New positions follow the texture (64 px across = ``width`` cm)
    u, w = b["U"][v, 0], b["U"][v, 1]
    q = np.c_[cx - (u - .5) * -width, cy - (w - .75) * width]
    Q[v] = surface(scene, Q, "shirtShader1", q, .45)
    T = cm1.tris_of(b, "shirtLogoShader1")
    for _ in range(6):                                       # the chest must not poke through the flat of the quad
        need = 0.0
        for t in T:
            bary = np.array([[i, j, 6 - i - j] for i in range(7) for j in range(7 - i)]) / 6
            s0 = bary @ Q[t]
            under = surface(scene, Q, "shirtShader1", s0[:, :2], .2)[:, 2]
            need = max(need, float((under - s0[:, 2]).max()))
        if need <= 0:
            break
        Q[v, 2] += need
    Q = ride(scene, Q, v, inked(r))
    if "hatLogoShader1" in dict(b["mats"]):                 # the mark on the cap at the size caps carry it in 2026
        v = np.unique(cm1.tris_of(b, "hatLogoShader1"))
        c = np.array([0.0, 81.8])
        Q[v] = surface(scene, Q, "hatShader1", c + (P[v, :2] - [0.0, 82.6]) * [1.34, 1.24], .22)
    v = np.unique(cm1.tris_of(b, "jacketLogoShader1"))
    Q[v] = Q[v].mean(0) - [0, 0, 6]                       # folded away inside the jacket
    v = np.unique(cm1.tris_of(b, "teamLogoShader1"))
    c = np.array([13.5, 32.0])
    q = (P[v, :2] - c) * .85 + [10.5, 40.0]
    Q[v] = surface(scene, Q, "jacketShader1", q, .4)
    return Q


def follow(src, move, dst, radius=8.0, sigma=2.5):
    """Points of the distance model move with the same part of the close-up model (near points weighted, else the nearest)."""
    out = np.zeros_like(dst)
    for i, q in enumerate(dst):
        d2 = ((src - q) ** 2).sum(1)
        w = np.where(d2 < radius * radius, np.exp(-d2 / (sigma * sigma)), 0)
        w = w if w.sum() > 1e-6 else (d2 == d2.min()).astype(float)
        out[i] = w @ move / w.sum()
    return out


def same_outline(Tn, Q, Tf, L, legs=False):
    """The far garment (``L``, changed in place) takes the outline of the near one: every point of it goes out or in, seen
    from the middle of the body (below the crotch: of the leg), to where the near cloth is at that height and angle. Above
    the belly the sleeves begin; there it stays as it is."""
    w = np.array([[i, j, 6 - i - j] for i in range(7) for j in range(7 - i)]) / 6
    near = (w @ Q[Tn]).reshape(-1, 3)
    for i in np.unique(Tf):
        x, y, z = L[i]
        leg = legs and y < -14
        q = near[np.abs(near[:, 1] - y) < 1.5]
        if leg:
            q = q[q[:, 0] * x > 0]
        k = ss(-45, -30, y) if legs else (1 - ss(30, 38, y)) * (np.abs(x) < 32)
        if k <= 0 or len(q) < 12:
            continue
        cx = (q[:, 0].min() + q[:, 0].max()) / 2 if leg else 0.0
        cz = (q[:, 2].min() + q[:, 2].max()) / 2
        a = np.arctan2(x - cx, z - cz)
        turn = np.abs((np.arctan2(q[:, 0] - cx, q[:, 2] - cz) - a + np.pi) % (2 * np.pi) - np.pi)
        r = np.hypot(q[:, 0] - cx, q[:, 2] - cz)[turn < np.radians(9)]
        if len(r) < 4:
            continue
        r = np.percentile(r, 90) * 1.02
        L[i] = [x + k * (cx + r * np.sin(a) - x), y, z + k * (cz + r * np.cos(a) - z)]


def same_silhouette(Tn, Q, Tf, L, legs=False):
    """Few corners cut the round of a heavy man short: the points of the far garment (``L``, changed in place) go out or in
    until it reaches as far as the near one in every direction round the body (below the crotch: round each leg)."""
    w = np.array([[i, j, 6 - i - j] for i in range(7) for j in range(7 - i)]) / 6
    turn = np.radians(np.arange(0, 360, 15))
    U = np.stack([np.sin(turn), np.cos(turn)])
    near, v = (w @ Q[Tn]).reshape(-1, 3), np.unique(Tf)
    v = v[(L[v, 1] < 38) & (L[v, 1] > (-45 if legs else -99)) & (np.abs(L[v, 0]) < 32)]
    for _ in range(6):
        far, step = (w @ L[Tf]).reshape(-1, 3), {}
        for i in v:
            x, y, z = L[i]
            leg = legs and y < -14
            n, f = (q[(np.abs(q[:, 1] - y) < 2.5) & (np.abs(q[:, 0]) < 32) & ((q[:, 0] * x > 0) | (not leg))] for q in (near, far))
            if len(n) < 12 or len(f) < 12:
                continue
            c = (n.min(0) + n.max(0))[[0, 2]] / 2 * [leg, 1]
            hn, hf = ((q[:, [0, 2]] @ U).max(0) for q in (n, f))
            a = np.arctan2(x - c[0], z - c[1])
            k = np.maximum(np.cos(turn - a) - .75, 0)
            if ([x, z] @ U)[k.argmax()] < hf[k.argmax()] - 4:  # not on the outline
                continue
            d = (k * (hn - hf)).sum() / k.sum() * (ss(-45, -30, y) if legs else 1 - ss(30, 38, y))
            step[i] = np.clip(.8 * d, -1.5, 1.5) * np.array([np.sin(a), 0, np.cos(a)])
        for i, d in step.items():
            L[i] += d


def stand_clear(scene, L, logo, cloth, start):
    """The cloth must not poke through the flat of a logo, where the texture shows it (u, v from ``start`` to 1)."""
    lod = scene.shapes[LOD]
    T, U = cm1.tris_of(lod, logo), lod["U"]
    bary = np.array([[i, j, 12 - i - j] for i in range(13) for j in range(13 - i)]) / 12
    seen = [bary[((bary @ U[t] > start) & (bary @ U[t] < 1)).all(1)] for t in T]
    v = np.unique(T)
    for _ in range(6):
        need = 0.0
        for t, w in zip(T, seen):
            if len(w):
                s0 = w @ L[t]
                need = max(need, float((surface(scene, L, cloth, s0[:, :2], .3, LOD)[:, 2] - s0[:, 2]).max()))
        if need <= 0:
            return
        L[v, 2] += need


# two points of the far model's shirt mark hang partly on the upper arm: {which of its nine: weight of the bone rhumerus}
ON_ARM = {4: .5, 7: .3}


def arm_down(scene, L, degrees=62.0):
    """The scene's coach holds his arms out, in the game they hang: the mark's points that swing with the arm start where
    the lowered arm brings them to their place (else the mark leans over)."""
    a = np.radians(degrees)
    turn = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]]) - np.eye(3)
    c = np.asarray(scene.joints[LOD + ":rhumerus"], float)
    v = np.unique(cm1.tris_of(scene.shapes[LOD], "shirtLogoShader1"))
    for k, w in ON_ARM.items():
        i = v[k]
        L[i] = np.linalg.solve(np.eye(3) + w * turn, L[i] + w * turn @ c)


def distance_normals(scene, L, H, offset):
    """The light on the far head is that of the close-up head (its own nose and cheeks look down and darken the face)."""
    lod, head = scene.shapes[LOD], scene.shapes["coachHeadGrp1"]
    n, _moved = cm1.carried_normals(lod["words"], lod["P"], L, cm1.tris_of(lod))
    nh, _moved = cm1.carried_normals(head["words"], head["P"], H, cm1.tris_of(head))
    v, s = np.unique(cm1.tris_of(lod, "headShader1")), np.unique(cm1.tris_of(head, "headShader1"))
    m = follow(H[s] + offset, nh[s], L[v], 3.0, 1.5)
    n[v] = m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)
    return n


def distance_model(scene, Q, H, offset, r):
    """The 684 points the game draws a coach with from afar: body, clothes, cap and face as on the close-up model, part
    by part, so he keeps his size; then the marks. Its shirt mark is a panel far larger than the logo, whose texture
    places it: the panel is laid out so that the logo lies where, and as large as, it is close up."""
    b, head, lod = (scene.shapes[n] for n in (BODY, "coachHeadGrp1", LOD))
    P, L = lod["P"], lod["P"].copy()
    have = {m for m, _n in b["mats"]}
    for m in dict.fromkeys(k for k, _n in lod["mats"]):
        v = np.unique(cm1.tris_of(lod, m))
        if m == "headShader1":
            s = np.unique(cm1.tris_of(head, m))
            L[v] += follow(head["P"][s] + offset, (H - head["P"])[s], P[v], 4.0, 1.2)
        elif m in have:
            s = np.unique(cm1.tris_of(b, m))
            L[v] += follow(b["P"][s], (Q - b["P"])[s], P[v])
    for m in ("shirtShader1", "jacketShader1", "pantsShader1"):
        same_outline(cm1.tris_of(b, m), Q, cm1.tris_of(lod, m), L, m == "pantsShader1")
        same_silhouette(cm1.tris_of(b, m), Q, cm1.tris_of(lod, m), L, m == "pantsShader1")
    if "hatShader1" in have:                                # few points: the skull must not come through the cap
        v = np.unique(cm1.tris_of(lod, "headShader1"))
        k = .1 * ss(74.5, 77.5, P[v, 1:2])
        L[v] = np.c_[L[v, 0:1] * (1 - k), L[v, 1:2] - 6 * k, L[v, 2:3] - (L[v, 2:3] - 4) * k]
    v = np.unique(cm1.tris_of(lod, "headShader1"))          # the skin below the throat came through beside the collar
    L[v[(P[v, 1] < 54) & (P[v, 2] > 4)]] -= [0, .8, 3.0]
    width, (cx, cy) = panel(r)
    T = cm1.tris_of(lod, "shirtLogoShader1")
    v, U = np.unique(T), lod["U"]
    q = np.c_[cx + (U[v, 0] - .5) * width, cy - (U[v, 1] - .75) * width]
    shirt = L[np.unique(cm1.tris_of(lod, "shirtShader1"))]
    inside = np.c_[np.clip(q[:, 0], -14, 14), np.clip(q[:, 1], shirt[:, 1].min() + 3, 50)]
    L[v] = np.c_[q, surface(scene, L, "shirtShader1", inside, .5, LOD)[:, 2]]
    stand_clear(scene, L, "shirtLogoShader1", "shirtShader1", [0, .5])
    arm_down(scene, L)
    L = ride(scene, L, v, inked(r), LOD, SWAY_FAR, .3)
    if "hatShader1" in have and not r.get("cap_back"):
        v = np.unique(cm1.tris_of(lod, "hatLogoShader1"))   # the original lays it on the six front points of the crown
        hat = np.unique(cm1.tris_of(lod, "hatShader1"))
        front = L[hat[((P[v][:, None] - P[hat][None]) ** 2).sum(-1).argmin(1)]]
        L[v] = front.mean(0) + (front - front.mean(0)) * 1.15 + [0, .6, .5]
    v = np.unique(cm1.tris_of(lod, "jacketLogoShader1"))
    L[v] = L[v].mean(0) - [0, 0, 6]
    v = np.unique(cm1.tris_of(lod, "teamLogoShader1"))
    L[v] = surface(scene, L, "jacketShader1", (P[v, :2] - [13.5, 32.0]) * .85 + [10.5, 40.0], .5, LOD)
    return L


PLANES = Path(__file__).with_name("cw1_breast_planes.json")
LIFT = .12       # cm between the close-up panel and the cloth
INWARD = (0, 40, 80)       # degrees both arms are turned in: a coach stands with his arms down, crossed or in his pocket


def mark_plane(scene, name, P):
    """(3 x 2) x, y, 1 -> u, v of the breast mark, from the panel's points with the arms down (cm)."""
    b, X = scene.shapes[name], sway(scene, name, P, DOWN)
    k = np.unique(cm1.tris_of(b, "shirtLogoShader1"))
    if name == LOD:
        k = k[b["U"][k, 0] > .4]
    return np.linalg.lstsq(np.c_[X[k][:, :2], np.ones(len(k))], b["U"][k], rcond=None)[0]


def panel_place(scene, name, P, n, bounds=(0, 1), plane=None):
    """(n x n x 2) u, v of the breast mark over each texel of the shirt's front, NaN beside it: the plane of the mark's
    panel with the arms down (of the distant model's panel the half that hangs on the chest, the other hangs on the right
    upper arm), over the cloth in the middle of the poses of ``INWARD``."""
    b = scene.shapes[name]
    C = np.mean([sway(scene, name, P, [("rhumerus", 1, a), ("lhumerus", 1, -a)] + DOWN) for a in INWARD], 0)
    p, tri, _alt = cm1.raster(b["U"], C, cm1.tris_of(b, "shirtShader1"), n, n)
    v, u = np.mgrid[:n, :n]
    hit = (tri >= 0) & (v > .365 * n) & (u < .5 * n)
    fit = mark_plane(scene, name, P) if plane is None else np.asarray(plane)
    at = np.stack([p[..., 0], p[..., 1], np.ones((n, n))], -1) @ fit
    at[~hit | (at < bounds[0]).any(-1) | (at > bounds[1]).any(-1)] = np.nan
    return at


def breast_print(team, scene, L, dry, fine=4, plane=None):
    """``dry`` (256x256 RGBA, the clothes the game draws on the sideline) with the club's breast mark printed on the cloth
    where the distant model's panel had it (``L``: its points, cm; ``plane``: ``mark_plane`` of the points before
    ``fold_panel``, kept in cw1_breast_planes.json). That panel hangs on the right
    upper arm with one half, which sank into the shirt when the hands were in the pocket (half of the Chiefs' arrowhead
    was gone in the running game) and swung away when the arm went out; a print bends with the cloth, as the word marks
    across the chest do. On the close-up model the panel covers it (``seat_print``)."""
    from scipy import ndimage
    logo = np.asarray(Image.open(ROOT / "data/nfl2k5_modern_coaches" / team / "logo.png").convert("RGBA"), float)
    if not (logo[..., 3] > 60).any():
        return dry
    at = panel_place(scene, LOD, L, 256 * fine, plane=plane)
    on = np.isfinite(at[..., 0])
    x, y = at[on, 0] * 64 - .5, at[on, 1] * 64 - .5
    pre = np.dstack([logo[..., :3] * logo[..., 3:] / 255, logo[..., 3]])
    ink = np.zeros((*on.shape, 4))
    ink[on] = np.stack([ndimage.map_coordinates(pre[..., k], [y, x], order=1, mode="constant") for k in range(4)], -1)
    ink = ink.reshape(256, fine, 256, fine, 4).mean((1, 3))
    # few texels for a whole mark: a little sharper, so its outline and letters stay
    ink = ink + .7 * (ink - np.stack([ndimage.gaussian_filter(ink[..., k], .8) for k in range(4)], -1))
    ink[..., 3] = np.clip(ink[..., 3], 0, 255)
    ink[..., :3] = np.clip(ink[..., :3], 0, ink[..., 3:])
    out, cloth = dry.astype(float), dry[..., :3].astype(float)
    out[..., :3] = cloth * (1 - ink[..., 3:] / 255) + ink[..., :3]
    return np.uint8(np.clip(np.rint(out), 0, 255))


def distant(team, retail, model):
    """(scene, points in cm) of the shipped distant model, for ``breast_print``."""
    from mod_editor.core import nfl2k5_models as models
    raw = cm1.read_archive(retail, model)
    scene = cm1.Scene(raw, model)
    scene.bones = bones(raw)
    lanes, L = scene.shapes[LOD]["lanes"], scene.shapes[LOD]["P"].copy()
    path = ROOT / "data/nfl2k5_modern_coaches" / team / "geometry.json"
    for shape in json.loads(path.read_text(encoding="utf-8"))["shapes"] if path.is_file() else ():
        if shape["name"] == LOD:
            for i, *q in shape["positions"]:
                L[i] = [models.normshort(k) * lanes.scale + o for k, o in zip(q, lanes.offset)]
    return scene, L


def skin(scene, name, P, v, pose):
    """(turn, shift) of every panel point in a pose: place = turn @ point + shift."""
    at = []
    for unit in np.r_[np.zeros((1, 3)), np.eye(3)]:
        Y = P.copy()
        Y[v] = unit
        at.append(sway(scene, name, Y, pose)[v])
    return np.stack([a - at[0] for a in at[1:]], -1), at[0]


def settle(scene, name, P, v, q):
    """The panel's points ``v`` (at ``q``) moved towards or away from the viewer until the mark lies on the cloth."""
    from scipy import sparse
    from scipy.optimize import linprog
    U, T, C = scene.shapes[name]["U"][v], cm1.tris_of(scene.shapes[name], "shirtLogoShader1"), cm1.tris_of(scene.shapes[name], "shirtShader1")
    # as close as it goes in the common poses, so no edge of the print shows from the side; where another pose takes it
    # under the cloth the print shows in its place
    out = np.linalg.inv(skin(scene, name, P, v, DOWN)[0])[:, :, 2]                       # towards the viewer with the arms down
    k = np.array([[a, b, 6 - a - b] for a in range(7) for b in range(7 - a)]) / 6
    A = np.zeros((len(T) * len(k), len(v)))
    for r, t in enumerate(np.searchsorted(v, T)):
        A[r * len(k):(r + 1) * len(k), t] = k
    uv = A @ U
    A = A[(uv > [.02, .5]).all(1) & (uv < [.98, 1.0]).all(1)]
    poses = [DOWN] + [[("rhumerus", 1, a), ("lhumerus", 1, -a)] + DOWN for a in INWARD[1:]]
    for _again in range(4):
        rows_, least = [], []
        for pose in poses:
            turn, shift = skin(scene, name, P, v, pose)
            X, V = sway(scene, name, P, pose), np.einsum("nij,nj->ni", turn, q) + shift
            front = front_of(X[C], (A @ V)[:, :2])
            on = np.isfinite(front) & (front > -1e3)
            rows_.append(A[on] * np.einsum("nij,nj->ni", turn, out)[:, 2])
            least.append(front[on] - (A @ V)[on, 2] + LIFT)
        G, need = np.concatenate(rows_), np.concatenate(least)
        keep = need < 6                                               # beyond that the body itself is in the way
        G, need = G[keep], need[keep]
        # each point that stays under the cloth costs ten times what standing off it costs
        step = linprog(np.r_[A.mean(0), np.full(len(G), 10 * len(poses) / len(G))],
                       A_ub=-sparse.hstack([sparse.csr_matrix(G), sparse.identity(len(G))], format="csr"), b_ub=-need, bounds=[(-8, 8)] * len(v) + [(0, None)] * len(G))
        assert step.success, step.message
        q = q + step.x[:len(v), None] * out
    return q


def fold_panel(scene, doc, L):
    """The distant model's breast panel put away inside the chest (``doc``: changed in place): its mark is the print of
    ``breast_print``. What hangs on the arm goes where it stays nearest to the middle of the chest in all its turns."""
    from mod_editor.core import nfl2k5_models as models
    b = scene.shapes[LOD]
    v, shirt = np.unique(cm1.tris_of(b, "shirtLogoShader1")), L[np.unique(cm1.tris_of(b, "shirtShader1"))]
    ring = shirt[(np.abs(shirt[:, 1] - 40) < 8) & (np.abs(shirt[:, 0]) < 20)]
    middle = np.array([0.0, 40.0, (ring[:, 2].min() + ring[:, 2].max()) / 2])
    lhs, rhs = np.zeros((len(v), 3, 3)), np.zeros((len(v), 3))
    for pose in SWAY_FAR + [[("rhumerus", 1, a), ("rhumerus", 0, c)] + DOWN for a in (-60, -30, 0, 30, 60, 90) for c in (-35, 0, 35)]:
        turn, shift = skin(scene, LOD, L, v, pose)
        lhs += turn.transpose(0, 2, 1) @ turn
        rhs += np.einsum("nji,nj->ni", turn, middle - shift)
    lanes, item = b["lanes"], next(s for s in doc["shapes"] if s["name"] == LOD)
    rows = {r[0]: r for r in item["positions"]}
    for i, q in zip(v, np.linalg.solve(lhs, rhs[..., None])[..., 0]):
        rows[int(i)] = [int(i), *(int(models.encode_normshort((k - o) / lanes.scale)) for k, o in zip(q, lanes.offset))]
    item["positions"] = [rows[i] for i in sorted(rows)]


def seat_print(scene, doc, P, L):
    """The close-up model's chest slid along its own surface until the print of ``breast_print`` lies there where the mark's
    panel is (the two models' shirt maps differ by one to three cm), and that panel as close to the cloth as it goes, so it
    covers the print from every side (``doc``: changed in place; ``P``, ``L``: his close-up and distant points)."""
    from mod_editor.core import nfl2k5_models as models
    body, n = scene.shapes[BODY], 512
    U, C = body["U"], cm1.tris_of(body, "shirtShader1")
    v, panel = np.unique(C), np.unique(cm1.tris_of(body, "shirtLogoShader1"))
    far = panel_place(scene, LOD, L, n, bounds=(-.9, 1.9))
    seen = np.isfinite(far[..., 0])
    y, x = np.nonzero(seen)
    from scipy.spatial import cKDTree
    away, near = cKDTree(np.c_[x + .5, y + .5] / n).query(U[v])
    mark = far[y[near], x[near]]                                                   # the mark's u, v at each shirt point
    plane = np.linalg.lstsq(np.c_[U[panel], np.ones(len(panel))], P[panel][:, :2], rcond=None)[0]
    goal = np.c_[mark, np.ones(len(v))] @ plane
    out = np.maximum(np.maximum(-mark[:, 0], mark[:, 0] - 1), np.maximum(.45 - mark[:, 1], mark[:, 1] - 1.05))
    share = 1 - ss(.03, .4, out)
    share[away > 2 / n] = 0
    # points other parts of the body or another piece of the map share stay where they are
    other = np.unique(np.concatenate([cm1.tris_of(body, m).ravel() for m, _ in body["mats"] if m not in ("shirtShader1", "shirtLogoShader1")]))
    if len(other):
        share[cKDTree(P[other]).query(P[v])[0] < .05] = 0
    twins = cKDTree(P[v]).query_pairs(.01)
    for a, b in twins:
        if np.abs(U[v[a]] - U[v[b]]).max() > .01:
            share[[a, b]] = 0
    share[P[v][:, 2] < 0] = 0
    Q = P.copy()
    Q[v, :2] += share[:, None] * (goal - P[v][:, :2])
    moved = v[share > .01]
    top = front_of(P[C], Q[moved][:, :2])
    ok = np.isfinite(top) & (np.abs(top - P[moved][:, 2]) < 8)
    Q[moved[ok], 2] = top[ok]
    Q[moved[~ok]] = P[moved[~ok]]
    Q[panel] = settle(scene, BODY, Q, panel, P[panel])
    lanes, item = body["lanes"], next(s for s in doc["shapes"] if s["name"] == BODY)
    rows = {r[0]: r for r in item["positions"]}
    for i in np.r_[moved, panel]:
        rows[int(i)] = [int(i), *(int(models.encode_normshort((k - o) / lanes.scale)) for k, o in zip(Q[i], lanes.offset))]
    item["positions"] = [rows[i] for i in sorted(rows)]
    return Q, float(np.linalg.norm(Q[moved] - P[moved], axis=1).max())


def recipe(team):
    doc = json.loads(RECIPES.read_text(encoding="utf-8"))
    return dict(doc["clubs"][team], team=team)


def textures(team, retail, r=None):
    r = r or recipe(team)
    return {"shirt": shirt(r, retail), "jacket": jacket(r, retail), "arms": arms(r, retail), "logo": mark(r)}


# (colours, smoothing, block) for the clothes texture on the sideline, finest first; the retail spans differ in size per
# club. Fewer than 32 colours show as steps in the cloth, so the cloth gives up fine detail before it gives up colours
SMOOTHER = ((64, 0, 0), (64, .6, 3), (64, .6, 5), (56, .8, 5), (48, .8, 5), (48, 1, 8), (40, 1, 8), (38, 1, 8), (36, 1.2, 8),
            (32, 1.3, 10))


def smooth(art, soft, block):
    """``art`` (256x256x3) as RGBA; the cloth softened by ``soft`` texels, hard edges (strings, seams, cap) kept; then
    the four texels of a 2x2 block that differ by at most ``block`` become one (the art's own archive has 128x128)."""
    from scipy import ndimage
    if soft:
        flat = np.stack([ndimage.gaussian_filter(art[..., c], soft, mode="nearest") for c in range(3)], -1)
        edge = np.clip((ndimage.maximum_filter(np.abs(art - flat).max(-1), 3) - 10) / 14, 0, 1)[..., None]
        art = art * edge + flat * (1 - edge)
    if block:
        quads = art.reshape(128, 2, 128, 2, 3)
        mean = quads.mean((1, 3), keepdims=True)
        art = np.where(np.abs(quads - mean).max((1, 3, 4), keepdims=True) <= block, mean, quads).reshape(256, 256, 3)
    return np.uint8(np.clip(np.rint(np.dstack([art, np.full(art.shape[:2], 255.0)])), 0, 255))


def sideline(team, retail, model):
    """{design: 256x256x3} of the club's shared clothes texture, which the game draws the head coach with: his shirt with
    the cap patch, and for rain his jacket. A model with a cap reads the same patch there (the 2004 Redskins' jacket
    carries it too), else it is the back of the jacket's collar."""
    r = recipe(team)
    half = lambda m: m[..., :3].reshape(256, 2, 256, 2, 3).astype(float).mean((1, 3))  # noqa: E731
    dry, rain = half(shirt(r, retail)), half(jacket(r, retail))
    if "hatShader1" in dict(cm1.Scene(cm1.read_archive(retail, model), model).shapes[BODY]["mats"]):
        x0, y0, x1, y1 = (int(v * 2) for v in co1.CAP_BOX)
        rain[y0:y1, x0:x1] = dry[y0:y1, x0:x1]
    return {"sideline_dry": dry, "sideline_rain": rain}


def tints(r, rec, composed):
    """``disc_tints`` of a pin row: the trousers' cloth colour and the hands' gain to the coach's own cheeks, measured
    on his composed scene (the painted head)."""
    from mod_editor.core import nfl2k5_modern_metlife as mm
    system, tex = int(rec["system_bytes"]), {}
    for t in rec["embedded_textures"]:
        for m in t.get("mapped_material_names") or ():
            tex.setdefault("hands" if m.startswith("hand") else m, t)
    read = lambda n: np.asarray(mm.read_p8(bytes(composed), system, tex[n])[0], float)[..., :3]  # noqa: E731
    luma = lambda a: (77 * a[..., 0] + 150 * a[..., 1] + 29 * a[..., 2]) / 256  # noqa: E731
    cloth = rgb(r.get("trousers", "#26262a"))
    cloth = cloth + max(0.0, 70 - float(luma(np.asarray(cloth, float)))) / 70 * DARK_LIFT * .27      # as the dark tops
    out = {"trousers": {"cloth": [int(v) for v in cloth],
                        "luma": int(round(float(np.median(luma(read("pantsShader1"))))))}}
    cheek = face_tone(rec, composed, read("headShader1"))
    hands = np.median(read("hands").reshape(-1, 3), axis=0)
    out["hands"] = {"gain": [int(np.clip(round(256 * c * r.get("hand", .97) / h), 40, 640)) for c, h in zip(cheek, hands)]}
    return out


def face_tone(rec, composed, head):
    """The median colour of the coach's cheeks on his head texture (front of the face, beside the nose)."""
    from mod_editor.core import nfl2k5_models as models
    name = "coachHeadGrp1"
    P, U, T = head_mesh(rec, composed)
    h, w = head.shape[:2]
    p, tri, _a = cm1.raster(U, P, T, w, h)
    hit = tri >= 0
    y0, y1 = P[:, 1].min(), P[:, 1].max()
    f = (p[..., 1] - y0) / (y1 - y0)
    front = p[..., 2] > np.percentile(P[:, 2], 70)
    on = hit & front & (np.abs(p[..., 0]) > 2.5) & (np.abs(p[..., 0]) < 6.0) & (f > .45) & (f < .60)
    return np.median(head[on], axis=0)


def even_skin(head, tone, target):
    """The painted head in the coach's own skin tone (``target``: the cheeks of his official 2026 headshot). The broad
    light and colour patches the photo left on the skin are evened out; pores, lines, hair, beard and eyes keep theirs."""
    h = head[..., :3].astype(float)
    lum = lambda a: a @ np.array([.299, .587, .114])  # noqa: E731
    rel = lum(h) / lum(np.asarray(tone, float))
    warm = h[..., 0] / np.maximum(h[..., 2], 1)
    ref = tone[0] / tone[2]
    w = ss(.48, .70, rel) * ss(1 + (ref - 1) * .30, 1 + (ref - 1) * .62, warm)
    k = blur(w, 8)[..., None]
    low = np.stack([blur(h[..., c] * w, 8) for c in range(3)], -1) / np.maximum(k, 1e-3)
    low = np.where(k > .08, low, tone)
    ll = lum(low)[..., None]
    lt, tgt = lum(np.asarray(tone, float)), np.asarray(target, float)
    light = (lt / ll) ** .55 * (lum(tgt) / lt)
    colour = ((tgt / lum(tgt)) / (low / ll)) ** .85
    g = np.clip(light * colour, .6, 1.9)
    out = h * (1 + (g - 1) * blur(w, .7)[..., None])
    return np.uint8(np.clip(np.rint(np.concatenate([out, head[..., 3:].astype(float)], -1)), 0, 255))


def base_png(team, name):
    import io
    import subprocess
    got = subprocess.run(["git", "-C", str(ROOT), "show", f"{BASE_REF}:data/nfl2k5_modern_coaches/{team}/{name}.png"],
                         capture_output=True, check=True)
    return np.asarray(Image.open(io.BytesIO(got.stdout)).convert("RGBA"), np.uint8)


def head_mesh(rec, composed):
    from mod_editor.core import nfl2k5_models as models
    sh = cm1._shape(rec, "coachHeadGrp1")
    lanes = models._shape_lanes(rec, sh, bytes(composed))
    P = np.array(models.read_positions(bytes(composed), sh, lanes))
    return P, _HEAD["U"], _HEAD["T"]


_HEAD: dict = {}


def base_geometry(team):
    """The club's geometry before cw1 (committed at ``BASE_REF``): body, head and low-detail shapes."""
    import subprocess
    path = f"data/nfl2k5_modern_coaches/{team}/geometry.json"
    got = subprocess.run(["git", "-C", str(ROOT), "show", f"{BASE_REF}:{path}"], capture_output=True)
    return json.loads(got.stdout) if got.returncode == 0 else None


BASE_REF = "ef6088fcf"


FACES = Path(os.environ.get("CW_FACES", ROOT / "work/coach_faces"))          # what cw2_coach_faces wrote; --faces


def geometry_arrays(scene, base):
    """{shape: positions} of the retail scene with an earlier ``geometry.json`` applied."""
    from mod_editor.core import nfl2k5_models as models
    out = {n: scene.shapes[n]["P"].copy() for n in cm1.SHAPES}
    for shape in (base or {"shapes": []})["shapes"]:
        lanes = scene.shapes[shape["name"]]["lanes"]
        for i, *xyz in shape["positions"]:
            out[shape["name"]][i] = [models.normshort(v) * lanes.scale + o for v, o in zip(xyz, lanes.offset)]
    return out


def shirt_normals(b, Q, n, smooth):
    """The shading of the shirt from its new shape: the 2004 normals remember the polo's placket and collar."""
    from scipy.spatial import cKDTree
    T = cm1.tris_of(b, "shirtShader1")
    v = np.unique(T)
    raw = np.zeros_like(Q)
    fn = np.cross(Q[T[:, 1]] - Q[T[:, 0]], Q[T[:, 2]] - Q[T[:, 0]])
    for k in range(3):
        np.add.at(raw, T[:, k], fn)
    if (raw[v] * n[v]).sum() < 0:                             # the winding of the strip tells nothing: his own normals do
        raw = -raw
    unit = raw / np.maximum(np.linalg.norm(raw, axis=1, keepdims=True), 1e-9)
    out = n.copy()
    near = cKDTree(Q[v]).query_ball_point(Q[v], .5)
    for i, js in zip(v, near):
        js = v[js]
        js = js[(unit[js] @ unit[i]) > .2]
        a = raw[js].sum(0)
        if np.linalg.norm(a) > 1e-6:
            out[i] = a / np.linalg.norm(a)
    if smooth is not None:
        flap, nn, k = smooth
        m = out[flap] * (1 - k[:, None]) + nn * k[:, None]
        out[flap] = m / np.linalg.norm(m, axis=1, keepdims=True)
    return out


def undershirt(path, head, P, r):
    """The chest of the head model takes the colour at the neck of his top: under the open coat the game shows it."""
    im = np.asarray(Image.open(path).convert("RGBA")).copy()
    h, w = im.shape[:2]
    T = cm1.tris_of(head, "headShader1")
    pos, tri, _alt = cm1.raster(head["U"], P, T, w, h)
    y = pos[..., 1]
    front = (tri >= 0) & (pos[..., 2] > 2)
    zipped = r["style"] in ("qzip", "fullzip", "polo")        # beside the zip the shirt opens lower than the collar
    lift = 1.6 if zipped else .5
    k = (1 - ss(53.2 + lift, 54.4 + lift, np.nan_to_num(y, nan=99))) * front
    cloth = np.array(rgb(r["top"] if zipped else r.get("tee") or r["top"]), float) * np.clip(1 - (54 - np.nan_to_num(y, nan=54)) * .03, .8, 1)[..., None]
    im[..., :3] = np.clip(im[..., :3] * (1 - k[..., None]) + cloth * k[..., None], 0, 255)
    Image.fromarray(im).save(path)


def on_head(b):
    """The points of the body mesh that ride on the head: headset, cap, glasses."""
    cloth = ("jacketShader1", "pantsShader1", "armsShader1", "handsShader1", "shoesShader1")
    P = b["P"]
    ids = np.unique(np.concatenate([cm1.tris_of(b, k).ravel() for k, _n in b["mats"] if k not in cloth]))
    ids = ids[(P[ids, 1] > 57) & (np.abs(P[ids, 0]) < 15)]
    shirt = np.unique(cm1.tris_of(b, "shirtShader1"))
    return np.setdiff1d(ids, shirt[P[shirt, 1] < 70])


def build(team, retail, out, r=None):
    """Write the club's textures and geometry under ``out/<team>``; returns the pin-row fields that go with them
    (``disc_tints``, ``donor``)."""
    import hashlib
    from mod_editor.core import nfl2k5_modern_coaches as mc
    r = r or recipe(team)
    row = next(x for x in json.loads(mc.PINS_PATH.read_text(encoding="utf-8"))["teams"] if x["team"] == team)
    preview = {k: v for k, v in row.items() if k not in ("disc_tints", "donor", "geometry", "glasses")}
    if r.get("donor"):
        preview.update(donor=r["donor"], hide_glasses=False)      # the donor is chosen with or without glasses
    if r.get("glasses"):
        preview["glasses"] = r["glasses"]
    name = r.get("donor") or row["archive"]
    raw = cm1.read_archive(retail, name)
    scene = cm1.Scene(raw, name)
    scene.bones = bones(raw)
    d = Path(out) / team
    d.mkdir(parents=True, exist_ok=True)
    for art, image in textures(team, retail, r).items():
        Image.fromarray(image if image.shape[0] == 64 else np.asarray(co1.area_down(image))).save(d / f"{art}.png")
    b, head = scene.shapes[BODY], scene.shapes["coachHeadGrp1"]
    face = FACES / f"{team}.npz"
    new_face = bool(r.get("face"))
    start = geometry_arrays(scene, None if (new_face or r.get("donor")) else base_geometry(team))
    P = physique(scene, scene.shapes[BODY]["P"], r)
    offset = scene.joints[BODY + ":thorax"] - scene.joints["coachHeadGrp1:thorax"]
    H = np.load(face)["P"] if new_face else start["coachHeadGrp1"]
    n = build_of(r)["neck"]
    k = (1 + (n - 1) * (1 - ss(54.0, 60.0, head["P"][:, 1] + offset[1])))[:, None]
    zn = -1.0 - offset[2]
    H = np.c_[H[:, 0:1] * k, H[:, 1:2], zn + (H[:, 2:3] - zn) * k]
    H = H - np.c_[0 * k, build_of(r)["sink"] * ss(50.0, 64.0, H[:, 1:2] + offset[1]), 0 * k]      # the head sits on the shoulders
    neck = H + offset
    skin = np.unique(cm1.tris_of(head, "headShader1"))
    neck = neck[skin][(neck[skin][:, 1] > 48) & (neck[skin][:, 1] < 66)]
    Q, bib, smooth = reshape(scene, P, r, neck)
    Q = logos(scene, P, Q, r)
    H, poke = tuck(scene, Q, bib(H + offset, open_edge(cm1.tris_of(head, "headShader1"), head["P"])))
    H = H - offset
    if poke > .1:
        print(f"{team}: the chest skin still comes {poke:.1f} cm through the shirt")
    if new_face:                                            # what hangs on the face follows it (headset, cap, glasses)
        Q += np.load(face)["worn"]
        Q[on_head(b), 1] -= build_of(r)["sink"]
    if r.get("cap_back"):                                   # worn backwards: half a turn about the crown
        ids = np.unique(np.concatenate([cm1.tris_of(b, m).ravel() for m in ("hatShader1", "hatLogoShader1")]))
        hat = np.unique(cm1.tris_of(b, "hatShader1"))
        crown = Q[hat][Q[hat][:, 1] > 80]
        mid = (crown[:, 2].min() + crown[:, 2].max()) / 2
        Q[ids] = np.c_[-Q[ids][:, 0], Q[ids][:, 1], 2 * mid - Q[ids][:, 2]]
        k = ss(mid - 4, mid + 7, Q[ids][:, 2]) * (1 - ss(78.5, 86, Q[ids][:, 1]))      # the strap sits on the forehead,
        Q[ids, 1] += float(r.get("cap_up", 2.2)) * k                                   # not on the brows
    L = distance_model(scene, Q, H, offset, r)
    n, _moved = cm1.carried_normals(b["words"], b["P"], Q, cm1.tris_of(b))
    n = shirt_normals(b, Q, n, smooth)
    doc = cm1.geometry_document(scene, {BODY: Q, "coachHeadGrp1": H, LOD: L},
                                {BODY: n, LOD: distance_normals(scene, L, H, offset)})
    if (np.asarray(Image.open(d / "logo.png").convert("RGBA"))[..., 3] > 60).any():       # not the word marks
        planes = json.loads(PLANES.read_text(encoding="utf-8"))
        planes[team] = mark_plane(scene, LOD, L).tolist()
        PLANES.write_text(json.dumps(planes, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        seat_print(scene, doc, Q, L)
        fold_panel(scene, doc, L)
    payload = json.dumps(doc, separators=(", ", ": ")) + "\n"   # spaced: the release check takes long words for packed data
    (d / "geometry.json").write_text(payload, encoding="utf-8", newline="\n")
    _HEAD.update(U=head["U"], T=cm1.tris_of(head, "headShader1"))
    preview["geometry"] = hashlib.sha256(payload.encode()).hexdigest()
    if new_face:
        Image.open(FACES / f"{team}_head.png").save(d / "head.png")
    elif r.get("skin"):
        old = base_png(team, "head")
        Image.fromarray(old).save(d / "head.png")
        rec, composed, _d = mc.compose_scene(raw, preview)
        tone = face_tone(rec, composed, old[..., :3].astype(float))
        Image.fromarray(even_skin(old, tone, r["skin"])).save(d / "head.png")
    undershirt(d / "head.png", head, head["P"] + offset, r)
    rec, composed, _d = mc.compose_scene(raw, preview)
    fields = {"disc_tints": tints(r, rec, composed)}
    if r.get("donor"):
        fields.update(donor=r["donor"], hide_glasses=False)
    if r.get("glasses"):
        fields["glasses"] = r["glasses"]
    return fields


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--retail", required=True)
    ap.add_argument("--marks", default=str(MARKS))
    ap.add_argument("--faces", default=str(FACES), help="folder cw2_coach_faces.py wrote")
    ap.add_argument("--tints", required=True, help="JSON the pin fields (tints, donors) are merged into (the pin recorder reads them)")
    ap.add_argument("teams", nargs="*")
    a = ap.parse_args(argv)
    globals()["MARKS"], globals()["FACES"] = Path(a.marks), Path(a.faces)
    path = Path(a.tints)
    doc = json.loads(path.read_text()) if path.is_file() else {}
    for team in a.teams or json.loads(RECIPES.read_text())["clubs"]:
        doc[team] = build(team, a.retail, ROOT / "data/nfl2k5_modern_coaches")
        print(team, doc[team], flush=True)
    path.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
