#!/usr/bin/env python3
"""cw2 (b81): the face pass for the 2026 head coaches, from this season's photos.

12/22: Kyle Shanahan had artifacts on his forehead and Mike McCarthy was far too slim.
The cf1 scan used clean studio headshots, moved the face by at most 0.8 cm and painted the hair as a scalp line plus a
separate sideburn strip, which left dark streaks at the temples with bare skin behind them. This pass keeps cf1's
building blocks (landmarks on the mesh, solved photo camera, texel projection) and changes what goes through them:

* photos of the 2026 season with a closed mouth, his real beard and his age; several of them can fit the shape
* the light of the photo is fitted on the solved head (ambient + one direction, linear light) and divided out of the
  photo before it is sampled, so a sunny side or a cap's shadow does not become skin colour
* the face shape may move ``shape_max`` (2 cm) with the jaw, cheeks and chin, and the whole head has a size
* hair, sideburns and beard are one mask on the 3D head: above the ear, in front of it and behind it without a gap

Writes ``<out>/<club>.npz`` (P: head positions; worn: the move of the body vertices, for what is worn on the head) and
``<out>/<club>_head.png``. ``cw1_coach_wardrobe`` reads both.

  python3 tools/b77/cw2_coach_faces.py --retail RETAIL.iso --mp-python VENV/bin/python --mp-model face_landmarker.task \\
      --photos PHOTO_ROOT --out OUT TEAMS
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "tools" / "b77")]
import cf1_face_scan as cf  # noqa: E402
import cm1_coach_models as cm1  # noqa: E402
import cw1_coach_wardrobe as cw  # noqa: E402
from mod_editor.core import nfl2k5_modern_coaches as mc  # noqa: E402
from mod_editor.core import nfl2k5_modern_metlife as mm  # noqa: E402

RECIPES = Path(__file__).with_name("cw2_faces.json")
HEAD, BODY = "coachHeadGrp1", "coachBodyGrp1"
SCALE = 4
ss = cm1.smoothstep
SRGB = lambda v: np.where(v <= .04045, v / 12.92, ((np.maximum(v, 0) + .055) / 1.055) ** 2.4)  # noqa: E731
GAMMA = lambda v: np.where(v <= .0031308, v * 12.92, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055)  # noqa: E731
LUMA = np.array([.2126, .7152, .0722])


def load(retail, name):
    scene = cm1.Scene(cm1.read_archive(retail, name), name)
    rows = {}
    for tex in scene.rec["embedded_textures"]:
        for material in tex.get("mapped_material_names") or ():
            rows.setdefault(material, tex)
    rgba, _pal = mm.read_p8(bytes(scene.decoded), int(scene.rec["system_bytes"]), rows["headShader1"])
    return scene, dict(scene.shapes[HEAD]), np.asarray(rgba, np.uint8)


def read_photo(path, box, mp, work):
    """The head crop (float RGB, long side 1100 at most) and its 468 landmarks."""
    import cv2
    img = np.asarray(Image.open(path).convert("RGB"))
    if box:
        x0, y0, x1, y1 = box
        img = img[y0:y1, x0:x1]
        path = work / ("crop_" + Path(path).stem + "_" + "_".join(map(str, box)) + ".png")
        if not path.is_file():
            Image.fromarray(img).save(path)
    (l2,) = cf.detect([path], *mp, work)
    if l2 is None:
        raise SystemExit(f"no face found in {path}")
    l2 = l2[:468]
    lo, hi = l2.min(0), l2.max(0)
    size, c = (hi - lo).max(), (lo + hi) / 2
    x0, y0 = int(max(c[0] - 1.1 * size, 0)), int(max(c[1] - 1.2 * size, 0))
    x1, y1 = int(min(c[0] + 1.1 * size, img.shape[1])), int(min(c[1] + size, img.shape[0]))
    crop = img[y0:y1, x0:x1]
    f = min(1100.0 / max(crop.shape[:2]), 3.0)
    crop = cv2.resize(crop, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)
    return crop.astype(float), (l2 - [x0, y0]) * f


def mouth_at_rest(P, P0, lm, amount):
    """A shape fitted to a grin has the corners of the mouth pulled up and out; they go back to where the game's own
    closed mouth has them, moved with the middle of his lips."""
    x, y, z = P0.T
    k = np.exp(-(x / 5.2) ** 4 - ((y - lm["mouth"]) / 2.6) ** 4) * ss(6, 9, z) * amount
    middle = k * np.exp(-(x / 1.4) ** 2)
    move = (P - P0)[:, 1:].T @ middle / middle.sum()
    rest = P0 + np.array([0, move[0], move[1]])
    return P + (rest - P) * k[:, None]


def squinting(P, P0, lm, g, lids):
    """Eyes narrowed under a heavy brow: the lids (``lids``: the points of the skin, never the eyeballs) close by
    ``close`` cm, most of it from above; the brow comes down and forward by ``brow`` cm, so the eyes lie deeper."""
    x, y, z = P0.T
    ax, mid = np.abs(x), lm["eye"] - .1
    wide = ss(1.7, 2.5, ax) * (1 - ss(4.2, 5.0, ax)) * ss(13.0, 14.5, z) * lids
    upper = ss(mid + .1, mid + .4, y) * (1 - ss(lm["brow"] - .6, lm["brow"] + 1.0, y))
    lower = ss(mid - 1.6, mid - .5, y) * (1 - ss(mid - .4, mid - .1, y))
    heavy = np.exp(-((y - lm["brow"] + .2) / 1.1) ** 2) * (1 - ss(4.4, 6.2, ax)) * ss(13.0, 15.0, z) * lids
    down = g.get("close", 0) * wide * (.75 * upper - .25 * lower) + .6 * g.get("brow", 0) * heavy
    return P + np.stack([0 * down, -down, g.get("brow", 0) * heavy], -1)


def field_weight(P, lm):
    """Where a face move may reach: the face and the jaw to the neck, not the scalp, the ears or the throat."""
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    w = ss(lm["ear_front"] - .5, lm["ear_front"] + 2.5, z) * (1 - ss(lm["brow"] + 2.5, lm["brow"] + 5.5, y))
    return w * ss(lm["chin"] - 6.0, lm["chin"] - 1.5, y)


def relight(photo, pose, head, P, lm, beard):
    """The photo with the direction of its light divided out (linear light, one ambient and one directional term
    fitted on his cheeks, nose and forehead over the solved head)."""
    import cv2
    h, w = photo.shape[:2]
    s = 300.0 / max(h, w)
    uv, z = cf.project(pose, P)
    T = head["T"]
    tri, bary, _zb = cf.rasterise(uv * s, z, T, int(w * s), int(h * s))
    N = cm1.vertex_normals(P, T)
    hit = tri >= 0
    tt = T[np.maximum(tri, 0)]
    n = (bary[..., None] * N[tt]).sum(2)
    p = (bary[..., None] * P[tt]).sum(2)
    n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)
    small = cv2.resize(photo, (tri.shape[1], tri.shape[0]), interpolation=cv2.INTER_AREA)
    L = SRGB(small / 255) @ LUMA
    ax, y = np.abs(p[..., 0]), p[..., 1]
    use = (hit & (y < lm["brow"] + (1.0 if beard.get("cap", True) else 5)) & (y > lm["chin"] + 1) & (p[..., 2] > lm["face_z"] - 1)
           & ~((np.abs(y - lm["eye"]) < 1.9) & (ax < 5.4)) & ~((ax < 3.4) & (np.abs(y - lm["mouth"]) < 1.7)))
    if beard.get("full"):
        use &= y > lm["nose_base"] + .4
    A = np.c_[np.ones(use.sum()), n[use]]
    b = L[use]
    wt = np.ones(len(b))
    for _ in range(12):
        k = np.linalg.solve((A * wt[:, None]).T @ A + np.diag([1e-6, 1, 1, 1]) * .004 * len(b), (A * wt[:, None]).T @ b)
        r = b - A @ k
        wt = 1 / (1 + (r / (1.5 * np.median(np.abs(r)) + 1e-6)) ** 2)
    shade = k[0] + n @ k[1:]
    mean = float(np.median(shade[use]))
    gain = np.clip(mean / np.maximum(shade, .25 * mean), .45, 2.4)
    d, (iy, ix) = __import__("scipy.ndimage", fromlist=["x"]).distance_transform_edt(~hit, return_indices=True)
    gain = cv2.GaussianBlur(gain[iy, ix].astype(np.float32), (0, 0), 2.0)
    gain = cv2.resize(gain, (w, h), interpolation=cv2.INTER_LINEAR)[..., None]
    lin = SRGB(photo / 255) * gain
    return np.clip(GAMMA(np.minimum(lin, 1)) * 255, 0, 255), k / mean


def ear_texels(head, P0, W, H):
    """The texels of the ears: their own patches of the head texture (the scalp above an ear is as wide as the ear)."""
    T = np.asarray(head["T"])
    group = np.arange(len(P0))
    for _ in range(200):                                      # spread the lowest vertex number over each patch
        low = group[T].min(1)
        new = group.copy()
        for k in range(3):
            np.minimum.at(new, T[:, k], low)
        if (new == group).all():
            break
        group = new
    ears = np.zeros(len(T), bool)
    for g in np.unique(group[T[:, 0]]):
        t = group[T[:, 0]] == g
        c = P0[T[t]].reshape(-1, 3)
        ears |= t & (np.abs(c[:, 0]).min() > 6.5) & (c[:, 1].min() > 33) & (c[:, 1].max() < 47)
    if not ears.any():
        return np.zeros((H, W), bool)
    return cm1.raster(head["U"], P0, T[ears], W, H)[1] >= 0


def hair_mask(pos, h, lm, ears=None):
    """0..1 hair on the head: the scalp above his hairline, the sideburn, over and behind the ear, one closed shape."""
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    ax = np.abs(x)
    sym = np.stack([ax, y, z], -1)
    n = (cm1.value_noise3(sym, .35, 31) - .5) * .7 + (cm1.value_noise3(sym * [1, .5, 1], .12, 33) - .5) * .5
    a = np.abs(np.arctan2(x, z - 7.5)) / np.pi
    front = h.get("front", 46.6) + h.get("recede", .9) * ss(2.2, 5.6, ax)
    ef = lm["ear_front"]
    # the temple: from the hairline down to the front edge of the sideburn
    edge = ef + h.get("temple", 1.7)
    top = front if np.ndim(front) else np.full(ax.shape, front)
    t = ss(edge - .1, edge + 4.5, z)
    side_top = h.get("temple_top", 43.6)
    line = side_top + (top - side_top) * np.sqrt(np.clip(t, 0, 1))
    scalp = np.where(z > edge, line, h.get("sideburn", 38.5))
    # over the ear and behind it, down to the nape
    behind = z < lm.get("ear_back", 5.2)
    over = (z <= ef - .2) & ~behind
    nape = h.get("back", 34.0)
    scalp = np.where(over, h.get("over_ear", 42.8), scalp)
    scalp = np.where(behind, nape + 2.0 * ss(3.4, 5.0, z), scalp)
    soft = np.where(z > edge, h.get("edge", .5), .35)
    m = ss(-soft, soft, y - scalp + n * h.get("ragged", .5))
    ear = ss(8.55, 8.95, ax) * ss(35.0, 36.0, y) * (1 - ss(44.2, 45.0, y)) * ss(3.8, 4.6, z)     # the ear itself
    if ears is not None:
        ear = ears
    return np.clip(m * (1 - ear), 0, 1)


def combed(pos, h, seed):
    """0..1 locks of hair along the way it is combed: from the forehead up and back over the head, on the sides down and
    back. As wide as the texture can show (about 2 mm across), longer than wide; ``sweep`` leans them to one side."""
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    run = (y - 46) - (z - 18) * ss(46, 52, y)                       # the way from the forehead over the crown
    q = x + h.get("sweep", 0.0) * run
    flat = 0 * run
    top = .55 * cm1.value_noise3(np.stack([q, run * .22, flat], -1), .55, seed) \
        + .45 * cm1.value_noise3(np.stack([q, run * .3, flat], -1), .24, seed + 1)
    way = z + .8 * y
    side = .55 * cm1.value_noise3(np.stack([way, (y - z) * .25, np.sign(x) * 5], -1), .5, seed + 2) \
        + .45 * cm1.value_noise3(np.stack([way, (y - z) * .35, np.sign(x) * 5], -1), .24, seed + 3)
    k = ss(6.0, 7.4, np.abs(x)) * (1 - ss(48.5, 50.5, y))
    return np.clip(.5 + .6 * (top * (1 - k) + side * k), 0, 1)


def short_hair(pos, h, lm, ears):
    """A bare head's short cut (``cut`` of the recipe): how much hair covers the skin, 0..1. The line on the forehead is
    uneven and thin, highest at the corners over the temples; the sides are cut shorter, the skin shows through them."""
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    ax = np.abs(x)
    cut = h["cut"]
    lock = combed(pos, h, 61)
    line = h["front"] + cut.get("corner", 1.4) * ss(cut.get("flat", 1.8), 5.0 + .5 * (cut.get("flat", 1.8) - 1.8), ax) - cut.get("peak", 0.0) * (1 - ss(.4, 2.4, ax))
    edge = lm["ear_front"] + h.get("temple", 1.7)
    t = np.clip((z - edge) / cut.get("temple_run", 4.6), 0, 1)
    low = h.get("temple_top", 43.6)
    line = low + (line - low) * np.sqrt(t)
    over_face = z > edge
    d = y - line + (lock - .5) * cut.get("uneven", 1.4) + (cm1.value_noise3(pos, 1.3, 71) - .5) * min(.8, cut.get("uneven", 1.4) * .6)
    width = cut.get("thin", .9)
    m = np.where(over_face, ss(-.25, width, d), hair_mask(pos, h, lm, ears))
    shorter = 1 - ss(cut.get("fade_low", 43.5), cut.get("fade_high", 49.0), y + (lock - .5) * 1.2)
    m = m * (1 - cut.get("fade", .4) * shorter * ss(4.8, 6.4, ax))
    m = np.where(ears, 0, m)
    return np.clip(m, 0, 1), y - line


def paint_hair(out_, rest, hair, lm, skin, ears):
    """The hair over the painted head: his colour, his grey, combed the way he wears it."""
    cut = hair.get("cut")
    if cut:
        m, d = short_hair(rest, hair, lm, ears)
    else:
        m = hair_mask(rest, hair, lm, ears)
    ax = np.abs(rest[..., 0])
    s = combed(rest, hair, 41) if cut else strands(rest, 41, .11)
    c = np.array(hair["colour"], float)
    g = np.array(hair.get("grey_colour", [176, 172, 168]), float)
    k = np.clip(hair.get("grey", 0) + hair.get("grey_sides", 0) * ss(4.5, 7.0, ax) * (1 - ss(43, 47, rest[..., 1])), 0, 1)
    mixg = ss(.78 - k, 1.05 - k, strands(rest, 47, .12))[..., None] * ss(0, .1, k)[..., None]
    mixg = .5 * mixg + .5 * k[..., None]                 # grey hairs among his own, not white dots
    light = .84 + .30 * s
    if cut:                                                   # locks one can tell apart; dark at the root, light on the crest
        crest = ss(.2, 2.0, d) * (1 - ss(3.5, 7.0, d)) * ss(9, 12, rest[..., 2])
        light = (1 + cut.get("contrast", .9) * (s - .5)) * (.9 + cut.get("crest", .2) * crest)
    col = (c * (1 - mixg) + g * mixg) * light[..., None]
    inner = .82 + .18 * ss(0, 1, m)
    m = (m * skin)[..., None]
    return out_ * (1 - m) + np.clip(col * inner[..., None], 0, 255) * m


def brushed_up(P, P0, lift):
    """The front of the hair stands up from the forehead (``lift`` cm): the points of the scalp there, nothing new."""
    x, y, z = P0.T
    k = lift * ss(47.0, 50.5, y) * ss(8.5, 13.0, z) * (1 - .55 * ss(3.5, 6.5, np.abs(x)))
    D = np.stack([0 * k, k, .35 * k], -1)
    turn, far = np.arctan2(y - 44, z - 8), np.hypot(y - 44, z - 8)
    top = (y > 46.5) & (z > 2)
    beside = top & (np.abs(x) > 1.5) & (np.abs(x) < 4)        # one base model wears a parting, a valley along the middle
    order = np.argsort(turn[beside])
    level = np.interp(turn, turn[beside][order], far[beside][order])
    fill = np.where(top & (np.abs(x) < .5), np.maximum(level - far, 0), 0)
    return P + D + np.stack([0 * k, fill * np.sin(turn), fill * np.cos(turn)], -1)


def beard_mask(pos, b, lm):
    """0..1 per part; density comes with the layer."""
    parts = cm1.facial_parts(pos, dict(landmarks=lm))
    m = np.clip(sum(parts[k] for k in b["parts"]), 0, 1)
    if b.get("droop"):                                        # a walrus moustache hangs over the upper lip and past the corners
        m = np.maximum(m, drooping(pos, lm, b["droop"]))
    if b.get("half"):                                         # a tuft on the chin only: this wide (cm from the middle), narrower under the lip
        half = b["half"] * (.68 + .32 * (1 - ss(lm["chin"], lm["lip_bottom"] - .3, pos[..., 1])))
        m = m * (1 - ss(half - .35, half + .35, np.abs(pos[..., 0])))
    if b.get("line") is not None:                             # a trimmed cheek: from the corner of the mouth up to the ear
        t = np.degrees(np.arctan2(np.abs(pos[..., 0]), pos[..., 2] - 2.0))
        edge = lm["mouth"] + b["line"] + 5.5 * ss(22, 80, t)
        soft = b.get("soft", .5)
        m = m * (1 - ss(edge - soft, edge + soft + .2, pos[..., 1]) * (t > 14))
    return m


def drooping(pos, lm, d):
    """0..1 where a moustache that hangs ``d`` cm over the lip lies: broad under the nose, longest at its ends."""
    ax, y, z = np.abs(pos[..., 0]), pos[..., 1], pos[..., 2]
    half = lm["mouth_half"] + .55
    low = lm["lip_top"] - d * (.75 + .9 * ss(half * .45, half, ax))
    high = lm["nose_base"] - .25 - .9 * ss(half * .3, half, ax)
    return ss(low - .2, low + .2, y) * (1 - ss(high - .25, high + .25, y)) * (1 - ss(half - .3, half + .3, ax)) \
        * ss(lm["face_z"], lm["face_z"] + 2, z)


def spectacles(rgb, rest, lm, g):
    """The frames of his glasses painted on the face, for a club whose game model has no glasses of its own (every such
    coach here is black, and he keeps a black model). ``g``: frame colour, wire (cm), half width and height of a lens."""
    x, y, z = np.abs(rest[..., 0]), rest[..., 1], rest[..., 2]
    cx, cy = g.get("at", 3.25), lm["eye"] + g.get("up", -.15)
    a, b, wire = g.get("half", 2.35), g.get("tall", 1.45), g["wire"]
    front = ss(lm["face_z"], lm["face_z"] + 1.5, z)
    n = g.get("round", 4.0)
    r = (np.abs((x - cx) / a) ** n + np.abs((y - cy) / b) ** n) ** (1 / n)
    d = np.abs(r - 1) * min(a, b)                             # near enough the distance to the rim
    top = 1 + g.get("top", .5) * ss(cy, cy + b, y)            # the upper rim is the heavier one
    rim = (1 - ss(wire * top * .5, wire * top * .5 + .12, d)) * front
    bridge = (1 - ss(wire * .6, wire * .6 + .12, np.abs(y - cy - b * .45 + .12 * x))) * (x < cx - a + .15) * front
    t = ss(0, 1, (x - (cx + a - .2)) / .3)                    # the temple: back to the ear
    arm = (1 - ss(wire * .7, wire * .7 + .12, np.abs(y - cy - b * .55))) * t * ss(lm["ear_front"] - .8, lm["ear_front"], z)
    k = np.clip(np.maximum(np.maximum(rim, bridge), arm), 0, 1)
    shade = (1 - ss(.15, .75, d)) * front * (y < cy) * .22 + (1 - ss(0, .7, np.abs(y - cy - b * .55 + .5))) * t * .15
    rgb = rgb * (1 - shade * (1 - k))[..., None]
    lens = (1 - ss(.92, 1.0, r)) * front * g.get("tint", 0)     # lenses that darken in daylight
    rgb = rgb * (1 - lens * (1 - k))[..., None]
    return rgb * (1 - k[..., None]) + np.array(g["frame"], float) * (.86 + .3 * ss(cy, cy + b, y))[..., None] * k[..., None]


def _stroke(x, y, points, width):
    """0..1 along a line through ``points`` ((x, y, strength), ...): 1 on it, gone at about twice ``width`` (cm)."""
    best = np.zeros(x.shape)
    for (x0, y0, s0), (x1, y1, s1) in zip(points, points[1:]):
        dx, dy = x1 - x0, y1 - y0
        t = np.clip(((x - x0) * dx + (y - y0) * dy) / max(dx * dx + dy * dy, 1e-6), 0, 1)
        d = np.hypot(x - x0 - t * dx, y - y0 - t * dy)
        best = np.maximum(best, np.exp(-(d / width) ** 2) * (s0 + (s1 - s0) * t))
    return best


def weathered(rgb, rest, lm, g):
    """The folds of an older face where his photographs show them, each with its own strength (0..1): ``nose`` (from the
    wing of the nose past the corner of the mouth), ``jowl`` (on down to the jaw), ``cheek`` (the long crease beside it),
    ``bags`` (under the eyes), ``crow`` (beside the eyes), ``frown`` (between the brows), ``forehead``; ``deep`` shades
    the lids under a heavy brow; ``red`` warms
    the cheeks and the nose. A fold is a dark line with a lit edge above it; both sides differ a little."""
    x, y, z = np.abs(rest[..., 0]), rest[..., 1], rest[..., 2]
    side = np.where(rest[..., 0] > 0, 1.0, .82)
    e, n, m, w, b = lm["eye"], lm["nose_base"], lm["mouth"], lm["mouth_half"], lm["brow"]
    front = ss(4.0, 6.5, z)
    lines = [("nose", [(1.75, n + .55, .6), (2.3, n - .2, 1), (w + .3, m + 1.2, .9), (w + .45, m + .25, .35)], .23),
             ("jowl", [(w + .2, m - .8, .4), (w + .45, m - 1.7, 1), (w + .25, m - 2.6, .3)], .24),
             ("cheek", [(4.75, n - .3, .1), (4.8, n - 1.2, 1), (4.55, m - .4, .8), (4.2, m - 1.4, .1)], .26),
             ("bags", [(1.55, e - .75, .6), (2.4, e - 1.35, 1), (3.5, e - 1.45, 1), (4.5, e - .95, .5)], .2),
             ("bags", [(1.7, e - 1.0, .3), (2.7, e - 1.95, .5), (3.9, e - 1.95, .4)], .22),
             ("crow", [(5.0, e + .1, .8), (6.0, e + .5, .3)], .13), ("crow", [(5.0, e - .25, .9), (6.1, e - .35, .3)], .13),
             ("crow", [(4.9, e - .6, .8), (5.8, e - 1.15, .3)], .13),
             ("frown", [(.55, b - .5, .5), (.62, b + .3, 1), (.5, b + 1.0, .3)], .16),
             ("forehead", [(0, b + 1.25, .8), (2.0, b + 1.5, 1), (4.2, b + 1.1, .2)], .16),
             ("forehead", [(0, b + 2.15, 1), (2.2, b + 2.4, .9), (4.4, b + 1.9, .2)], .16),
             ("forehead", [(0, b + 3.0, .8), (2.0, b + 3.2, .7), (3.8, b + 2.8, .1)], .16)]
    dark = np.zeros(x.shape)
    lit = np.zeros(x.shape)
    for name, pts, width in lines:
        if g.get(name):
            k = float(g[name]) * side
            dark = np.maximum(dark, _stroke(x, y, pts, width * g.get("width", 1.0)) * k)
            up = -1 if name == "bags" else 1                  # the skin bulges above a cheek fold and above a bag's lower rim
            lit = np.maximum(lit, _stroke(x, y, [(a + (.38 if name in ("nose", "cheek", "jowl") else 0), c + .3 * up * (-1 if name == "bags" else 1), s)
                                                 for a, c, s in pts], .28) * k)
    if g.get("deep"):                                         # the shadow a heavy brow throws on the lid
        k = np.exp(-((x - 3.1) / 1.7) ** 2) * ss(e + .35, e + .7, y) * (1 - ss(b - .7, b, y))
        dark = np.maximum(dark, k * g["deep"])
    dark, lit = dark * front, lit * front * (1 - np.clip(dark, 0, 1))
    out = rgb * (1 - np.clip(dark, 0, 1)[..., None] * np.array([.36, .45, .45])) * (1 + lit[..., None] * .07)
    if g.get("red"):
        k = np.exp(-((x - 3.9) / 1.9) ** 2 - ((y - n - .9) / 1.7) ** 2) + np.exp(-(x / 1.3) ** 2 - ((y - n - .9) / 1.1) ** 2)
        out = out * (1 - (np.clip(k, 0, 1) * front * g["red"])[..., None] * np.array([-.02, .13, .10]))
    return np.clip(out, 0, 255)


def brows(rgb, rest, lm, g):
    """His brows as dark and as heavy as in the photographs: ``colour``, ``amount``, ``tall`` (cm)."""
    x, y = np.abs(rest[..., 0]), rest[..., 1]
    c = lm["brow"] + g.get("up", 0) + .28 * (1 - ((x - 3.5) / 2.2) ** 2)
    half = g.get("tall", .42) * (1.1 - .45 * ss(3.2, 5.6, x))
    k = (1 - ss(half * .6, half * 1.25, np.abs(y - c))) * ss(1.0, 1.5, x) * (1 - ss(5.0, 5.8, x)) * ss(4.0, 6.5, rest[..., 2])
    d = np.clip(k * g.get("amount", .7) * (.65 + .6 * strands(rest, 61)), 0, 1)[..., None]
    return rgb * (1 - d) + np.array(g["colour"], float) * d


def strands(pos, seed, size=.09):
    ax = np.abs(pos[..., 0])
    return cm1.value_noise3(np.stack([pos[..., 0] + 40, pos[..., 1] * .4, pos[..., 2]], -1), size, seed) * .65 \
        + .35 * cm1.value_noise3(np.stack([ax, pos[..., 1], pos[..., 2]], -1), .5, seed + 1)


def iris(rgba, head, target):
    """His eye colour on every texel of the ring round the pupil; the pupil, the two glints and the white stay."""
    T, is_skin = cf.skin_tris(head)
    eye = [t for t, sk in zip(T, is_skin) if not sk and float(np.mean(head["P"][t][:, 2])) > 13.0]
    if not eye:
        return rgba
    U = head["U"][np.unique(np.array(eye))]
    U = np.where((U < 0) | (U > 1), U % 1.0, U)
    H, W = rgba.shape[:2]
    x0, y0 = np.floor(U.min(0) * [W, H]).astype(int)
    x1, y1 = np.ceil(U.max(0) * [W, H]).astype(int)
    out = rgba.copy()
    box = out[y0:y1, x0:x1, :3].astype(float)
    lum = box @ [0.299, 0.587, 0.114]
    pupil = ndimage.label(lum < 40)[0]
    if not pupil.any():
        return rgba
    n = 1 + int(np.argmax(np.bincount(pupil.ravel())[1:]))
    cy, cx = np.argwhere(pupil == n).mean(0)
    yy, xx = np.mgrid[:box.shape[0], :box.shape[1]]
    far = np.hypot(yy - cy, xx - cx)
    ring = (far > 3.2) & (far < 5.5)
    mid = float(np.median(lum[ring]))
    on = (far < 8.6) & (lum > 40) & (lum < 1.42 * mid)
    new = np.asarray(target, float) * np.clip(lum / mid, .62, 1.4)[..., None]
    out[y0:y1, x0:x1, :3] = np.clip(np.rint(np.where(on[..., None], new, box)), 0, 255).astype(np.uint8)
    return out


def scan(team, retail, photo_root, out, mp):
    import cv2
    r = json.loads(RECIPES.read_text(encoding="utf-8"))[team]
    club = cw.recipe(team)
    row = next(x for x in json.loads(mc.PINS_PATH.read_text(encoding="utf-8"))["teams"] if x["team"] == team)
    name = club.get("donor") or row["archive"]
    work = Path(out) / "work" / team
    work.mkdir(parents=True, exist_ok=True)
    scene, head, tex = load(retail, name)
    lm = dict(cm1._lm({}))
    P0 = head["P"].copy()
    # his head size first: a scale about the base of the skull; the cap and the headset take it too
    size = np.array(r.get("head", [1, 1, 1]), float)
    pivot = np.array([0, 34.0, 5.0])
    up = lambda Q: ss(24.0, 33.0, Q[:, 1])[:, None]  # noqa: E731
    grown = lambda Q: Q + (Q - pivot) * (size - 1) * up(Q)  # noqa: E731
    L3, _ok, _l = cf.mesh_landmarks(head, tex, work, name.split(".")[0], *mp)
    L3 = L3[:468]
    pairs = cf.mirror_pairs(L3)
    pts = [i for i in cf.SHAPE_POINTS if i not in set(cf.FOREHEAD) | {10, 338, 297, 332, 284, 109, 67, 103, 54}] \
        + [0, 17, 13, 14, 37, 267, 84, 314]
    photos = []
    for q in r["photos"]:
        path = Path(q["file"]) if q["file"].startswith("/") else Path(photo_root) / q["file"]
        img, L2 = read_photo(path, q.get("box"), mp, work)
        photos.append(dict(q, img=img, L2=L2))
    wf, wl = field_weight(P0, lm), field_weight(L3, lm)
    total, Lw, cap = np.zeros_like(P0), L3.copy(), float(r.get("shape_max", 2.0))
    fit = [q for q in photos if q.get("shape", True)]
    for it in range(6):
        D = np.zeros_like(L3)
        tot = 0.0
        for q in fit:
            pose = cf.solve_pose(Lw, q["L2"], cf.POSE_POINTS, q["img"].shape[1::-1])
            k = float(q.get("weight", 1.0))
            D += k * cf.shape_offsets(Lw, q["L2"], pose, pairs, pts)
            tot += k
        D *= .7 / tot
        total += cf.shape_field(P0, L3, D, pts, wf, sigma=1.25, cap=cap)
        n = np.linalg.norm(total, axis=1, keepdims=True)
        total *= np.minimum(1, cap / np.maximum(n, 1e-9))
        Lw = Lw + cf.shape_field(L3, L3, D, pts, wl, sigma=1.25, cap=cap)
    q = fit[0]
    pose = cf.solve_pose(Lw, q["L2"], cf.POSE_POINTS, q["img"].shape[1::-1])
    err = np.linalg.norm(q["L2"][pts] - cf.project(pose, Lw)[0][pts], axis=1)
    face_px = np.linalg.norm(q["L2"][10] - q["L2"][152])
    P = P0 + total
    if r.get("jowl"):                                         # flesh below the cheekbone and under the chin
        x, y, z = P0.T
        k = np.exp(-((y - lm["chin"] - 1.2) / 3.4) ** 2) * ss(5, 9, z) * r["jowl"]
        P[:, 0] += np.sign(x) * k * ss(1, 6, np.abs(x))
        under = np.exp(-((y - lm["chin"] + 1.6) / 2.2) ** 2) * ss(6, 12, z) * (1 - ss(17, 20, z) * .5)
        P[:, 1] -= under * r["jowl"] * 1.1
        P[:, 2] += under * r["jowl"] * .5
    if r.get("narrow"):                                       # leaner cheeks and jaw than the wide base head (cm a side)
        x, y, z = P0.T
        k = ss(lm["chin"] - 2.5, lm["chin"] + 1.0, y) * (1 - ss(lm["eye"] - 1.5, lm["eye"] + 1.5, y)) * ss(6.0, 9.5, z)
        P[:, 0] -= np.sign(x) * r["narrow"] * k * ss(2.2, 5.5, np.abs(x))
    if r.get("nose_slim"):                                    # a narrower nose: this share of its width off
        x, y, z = P0.T
        k = ss(lm["nose_base"] - 1.0, lm["nose_base"], y) * (1 - ss(lm["eye"] - 1.2, lm["eye"] + .4, y)) * ss(15.5, 17.5, z) * (1 - ss(1.9, 3.0, np.abs(x)))
        P[:, 0] -= P[:, 0] * r["nose_slim"] * k
    if r.get("chin_drop"):                                    # a longer jaw (cm)
        y, z = P0[:, 1], P0[:, 2]
        P[:, 1] -= r["chin_drop"] * (1 - ss(lm["chin"] + .8, lm["lip_bottom"] - .2, y)) * ss(lm["chin"] - 4.5, lm["chin"] - 1.2, y) * ss(6.0, 11.0, z)
    if r.get("mouth_rest") and any(q.get("texture", True) is False for q in photos):    # the painted photo is not the grin
        P = mouth_at_rest(P, P0, lm, r["mouth_rest"])
    beard = r.get("beard")
    if beard and beard.get("volume"):                         # a full beard stands off the jaw
        n0 = cm1.vertex_normals(P, head["T"])
        P = P + n0 * (beard_mask(P0, dict(parts=["chin", "cheeks", "corners"]), lm) * beard["volume"])[:, None]
    if r.get("walrus"):                                       # thick enough to throw a shadow on the mouth
        g = r["walrus"]
        k = drooping(P0, lm, g["droop"]) * g["volume"]
        P = P + np.stack([0 * k, -.25 * k, k], -1)
    print(f"{team}: yaw {cf.yaw_of(pose):+.0f}, fit {np.median(err) / face_px * 100:.1f}% of the face height,"
          f" largest move {np.linalg.norm(P - P0, axis=1).max():.2f} cm", flush=True)
    # --- texture
    W, H = 256 * SCALE, 128 * SCALE
    pos, tn, cov, skin, alt, _tri, _T = cf.texel_field(dict(head, P=P), P, W, H)
    rest, _tr, _al = cm1.raster(head["U"], P0, head["T"], W, H)         # the same texel on the unmoved head (masks)
    acc, wsum = np.zeros((H, W, 3)), np.zeros((H, W))
    low_ = lm["chin"] + r.get("photo_low", -2.0)
    front = ss(5.5, 8.0, rest[..., 2]) * ss(low_ - 2, low_, rest[..., 1])
    region = {"all": np.ones((H, W)), "upper": ss(lm["brow"] + .2, lm["brow"] + 1.6, rest[..., 1]),
              "lower": 1 - ss(lm["brow"] + .5, lm["brow"] + 1.3, rest[..., 1]),
              "eyes": ss(37.4, 38.2, rest[..., 1]) * (1 - ss(43.2, 44.2, rest[..., 1]))}      # his glasses, from the photo
    if r.get("hair"):                                         # the photo's own hairline never lies on the bare forehead
        top_ = float(r.get("photo_top", r["hair"].get("front", 46.6) - 1.0))
        front = front * (1 - ss(top_ - 1.6, top_ - .2, rest[..., 1]))
    else:                                                     # a bald head: the photo fades out towards the crown
        front = front * (1 - ss(44.0, 47.5, rest[..., 1]))
    # the upper temple: a photo is at its darkest there, so his own skin takes over
    front = front * (1 - r.get("temple_fade", 1.0) * ss(4.0, 5.8, np.abs(rest[..., 0])) * ss(lm["brow"] - .6, lm["brow"] + .8, rest[..., 1]))
    ref_tone = None
    cf.photo_face_mask_saved = getattr(cf, "photo_face_mask_saved", cf.photo_face_mask)
    for q in photos:
        if q.get("texture", True) is False:
            continue
        pose = cf.solve_pose(Lw, q["L2"], cf.POSE_POINTS, q["img"].shape[1::-1])
        lit, k = relight(q["img"], pose, head, P, lm, r.get("light", {}))
        Image.fromarray(lit.astype(np.uint8)).save(work / f"lit_{photos.index(q)}.png")

        def mask(shape, L2, grow=0.0, up=0.4, photo=None, shrink=.05, q=q):   # face oval, no backdrop guess
            m = cf.photo_face_mask_saved(shape, L2, grow=.0, up=q.get("up", .02), photo=None, shrink=q.get("shrink", .02))
            for x0, y0, x1, y1 in q.get("hide", ()):                 # parts of the photo that are not him (fractions)
                m[int(y0 * shape[0]):int(y1 * shape[0]), int(x0 * shape[1]):int(x1 * shape[1])] = 0
            return cv2.GaussianBlur(m, (0, 0), 6)
        cf.photo_face_mask = mask
        col, w, _uv = cf.project_photo(lit, pose, head, P, Lw, q["L2"], pos, tn, skin, list(range(468)))
        if q.get("mouth", "close") == "close":                    # a smile's teeth: the lips meet instead
            hh, ww = lit.shape[:2]
            inner = cf.poly_mask((hh, ww), q["L2"][cf.INNER_LIPS]).astype(np.float32)
            gapx = np.linalg.norm(q["L2"][13] - q["L2"][14]) / max(np.linalg.norm(q["L2"][78] - q["L2"][308]), 1)
            if gapx > .06:
                lipm = cf.poly_mask((hh, ww), q["L2"][cf.OUTER_LIPS]) & (inner < .5)
                tone_l = np.median(lit[lipm], axis=0)
                at_ = cv2.remap(cv2.GaussianBlur(cv2.dilate(inner, np.ones((5, 5))), (0, 0), 2.5), _uv[..., 0].astype(np.float32),
                                _uv[..., 1].astype(np.float32), cv2.INTER_LINEAR)
                midl = (q["L2"][13, 1] + q["L2"][14, 1]) / 2
                line = np.exp(-((_uv[..., 1] - midl) / (.012 * hh)) ** 2)[..., None]
                col = col * (1 - at_[..., None]) + tone_l * (1 - .45 * line) * at_[..., None]
        w = w * front * region[q.get("region", "all")] * float(q.get("weight", 1.0))
        on = (w > .5) & (np.abs(rest[..., 0]) > 2.5) & (np.abs(rest[..., 0]) < 6) & (rest[..., 1] > 35.5) & (rest[..., 1] < 38.5)
        tone = np.median(SRGB(col[on] / 255), axis=0) if on.sum() > 50 else None
        if ref_tone is None:
            ref_tone = tone
        elif tone is not None:
            col = np.clip(GAMMA(np.minimum(SRGB(col / 255) * (ref_tone / tone), 1)) * 255, 0, 255)
        acc += col * w[..., None]
        wsum += w
    cf.photo_face_mask = cf.photo_face_mask_saved
    proj, wp = acc / np.maximum(wsum, 1e-6)[..., None], np.clip(wsum, 0, 1)
    mi, md = cf.mirror_index(pos, skin)
    wm = wp[mi[..., 0], mi[..., 1]] * (md < .7)
    use = ss(.05, .45, wm - wp)[..., None]
    proj = proj * (1 - use) + proj[mi[..., 0], mi[..., 1]] * use
    wp = np.maximum(wp, wm)
    lips = np.exp(-(rest[..., 0] / 5.0) ** 4 - ((rest[..., 1] - lm["mouth"]) / 3.4) ** 4)
    if r.get("mouth_even"):                                   # a one-sided smile: both halves of the mouth meet
        k = (lips * r["mouth_even"] * .5 * ((wm > .3) & (md < .7)))[..., None]
        proj = proj * (1 - k) + proj[mi[..., 0], mi[..., 1]] * k
    lab = cf.to_lab(proj)
    valid = (wp > .3) & skin
    for ch, amount in ((0, r.get("even", .85)), (1, .7), (2, .7)):      # what is left of the light: broad, one-sided
        low = cf.smooth3d(lab[..., ch], valid, pos, sigma=1.5)
        lab[..., ch] += (.5 * (low + low[mi[..., 0], mi[..., 1]]) - low) * amount
        near = cf.smooth3d(lab[..., ch], valid, pos, sigma=.55, voxel=.2)       # blotches: between the broad tone
        now = cf.smooth3d(lab[..., ch], valid, pos, sigma=1.5)                  # and the fine lines
        feature = np.clip(np.exp(-((np.abs(rest[..., 0]) - 3.2) / 2.2) ** 2 - ((rest[..., 1] - lm["eye"] - .5) / 1.6) ** 2)
                          + np.exp(-(rest[..., 0] / 3.0) ** 2 - ((rest[..., 1] - lm["mouth"]) / 1.5) ** 2)
                          + (np.abs(rest[..., 0]) < 1.6) * (np.abs(rest[..., 1] - lm["nose_base"]) < 1.2), 0, 1)
        if beard and beard.get("volume"):
            feature = np.maximum(feature, beard_mask(rest, beard, lm))
        calm = r.get("calm", .7 if ch == 0 else .92) * (1 - feature * (1 if ch == 0 else .6))
        lab[..., ch] -= (near - now) * calm
        if ch:
            lab[..., ch] -= (lab[..., ch] - near) * .8
        else:
            lab[..., 0] -= (lab[..., 0] - near) * (1 - feature) * r.get("smooth", .5)       # pores and sun spots
            lab[..., 0] -= np.clip(lab[..., 0] - (now + 5), 0, None) * .6
    if r.get("brow_gain"):                                    # heavier brows: what the photo has there, stronger
        k = np.exp(-((np.abs(rest[..., 0]) - 3.3) / 2.3) ** 4 - ((rest[..., 1] - lm["brow"]) / 1.5) ** 4) * r["brow_gain"]
        broad = cf.smooth3d(lab[..., 0], valid, pos, sigma=1.5)
        lab[..., 0] -= np.clip(broad - lab[..., 0], 0, 28) * k
    if r.get("mouth_calm"):                                   # a headshot's grin: its folds and dark corners step back
        for ch in range(3):
            soft = cf.smooth3d(lab[..., ch], valid, pos, sigma=1.5)
            lab[..., ch] += (soft - lab[..., ch]) * lips * r["mouth_calm"]
    for x0, x1, y0, y1, amount in r.get("soften") or ():       # deep folds or the rims of his real glasses, given as |x| and height
        ax_ = np.abs(rest[..., 0])
        k = ss(x0 - .4, x0 + .4, ax_) * (1 - ss(x1 - .4, x1 + .4, ax_)) * ss(y0 - .4, y0 + .4, rest[..., 1]) * (1 - ss(y1 - .4, y1 + .4, rest[..., 1]))
        for ch in range(3):
            soft = cf.smooth3d(lab[..., ch], valid, pos, sigma=1.0)
            lab[..., ch] += (soft - lab[..., ch]) * k * amount
    mid = [np.median(lab[..., ch][valid]) for ch in range(3)]
    for ch, keep in ((0, r.get("contrast", .88)), (1, r.get("colour_keep", .6)), (2, r.get("colour_keep", .6))):
        lab[..., ch] = mid[ch] + (lab[..., ch] - mid[ch]) * keep
    proj = cf.from_lab(lab)
    # his skin at the club's tone, by per-channel gains in linear light
    cheek = valid & (np.abs(rest[..., 0]) > 2.2) & (np.abs(rest[..., 0]) < 6) & (rest[..., 1] > 35.8) & (rest[..., 1] < 38.6)
    tone = np.median(SRGB(proj[cheek] / 255), axis=0)
    target = SRGB(np.array(club["skin"], float) / 255)
    proj = np.clip(GAMMA(np.minimum(SRGB(proj / 255) * (target / tone), 1)) * 255, 0, 255)
    skin_rgb = np.array(club["skin"], float)
    meas = cf.measure(photos[0]["img"], photos[0]["L2"])
    base_recipe = dict(skin=tuple(skin_rgb), warm=tuple(np.clip(skin_rgb * [1.0, .9, .88], 0, 255)), neck=.10, mottling=.04,
                       lips=tuple(meas["lips"]), brows=tuple(meas["brows"]), detail=0.0, form=.6)
    base, small_base = cf.paint_base(dict(head, P=P0), tex, base_recipe, SCALE)
    w = ss(.1, .7, wp) * skin
    strong = skin & (w > .6)
    bald = np.ones((H, W), bool)
    grow = beard_mask(rest, beard, lm) if beard else np.zeros((H, W))
    grow = np.minimum(grow, ndimage.gaussian_filter(grow, 9.0) * 1.15)              # a beard has no ruled edge
    if beard:                                                 # in front of the ear it thins out upwards, into the sideburn
        side = ss(5.0, 6.6, np.abs(rest[..., 0]))
        wide = ndimage.gaussian_filter(grow, 20.0) * (.45 + .55 * (1 - ss(lm["mouth"], lm["mouth"] + 4.5, rest[..., 1])))
        grow = grow * (1 - side) + np.minimum(grow, wide) * side
    # the bare skin round the photo takes the photo's broad tone there, but not the beard's
    bare = strong & (grow < .1)
    tint = np.ones_like(base)
    for ch in range(3):
        local, dens = cf.smooth3d(proj[..., ch], bare, pos, sigma=2.0, return_density=True)
        tint[..., ch] = 1 + (np.clip(local / skin_rgb[ch], .8, 1.2) - 1) * np.clip(dens * 4, 0, 1)
    base = np.where(skin[..., None], np.clip(base * tint, 0, 255), base)
    if beard:
        c = np.array(beard["colour"], float)
        s = strands(rest, 21)
        dark = np.array(beard.get("dark", c * .62), float)
        col = dark + (c - dark) * np.clip(.25 + 1.1 * s, 0, 1)[..., None]
        d = np.clip(grow * beard.get("density", .9) * (.72 + .5 * s), 0, 1)[..., None]
        base = np.where(skin[..., None], base * (1 - d) + col * d, base)
    out_ = proj * w[..., None] + base * (1 - w[..., None])
    layers = r.get("over") or []                              # his moustache and beard as thick as on game day
    for k, over in enumerate(layers if isinstance(layers, list) else [layers]):
        g = beard_mask(rest, over, lm)
        lip = (np.abs(rest[..., 0]) < lm["mouth_half"]) & (rest[..., 1] < lm["lip_top"] - 1.5 * over.get("droop", 0)) & (rest[..., 1] > lm["lip_bottom"] - .2)
        light = np.broadcast_to(np.array(over["colour"], float), rest.shape)
        if over.get("tip"):                                   # greyest on the chin, as beards go
            low = 1 - ss(lm["chin"] + 1.5, lm["mouth"] + .5, rest[..., 1])[..., None]
            light = light * (1 - low) + np.array(over["tip"], float) * low
        shade = light * (.8 + .4 * strands(rest, 25 + 6 * k))[..., None]
        if over.get("dark"):                                  # grey over darker roots, as his is
            t_ = np.clip(1.5 * strands(rest, 29 + 6 * k, .13) - .15 + (.35 * low[..., 0] if over.get("tip") else 0), 0, 1)[..., None]
            shade = np.array(over["dark"], float) * (1 - t_) + shade * t_
        g = ndimage.gaussian_filter(g * ~lip, 2.0) * over["density"] * (.7 + .6 * strands(rest, 23 + 6 * k))
        d = (np.clip(g, 0, 1) * skin)[..., None]
        out_ = out_ * (1 - d) + shade * d
    hair = r.get("hair")
    if hair:
        out_ = paint_hair(out_, rest, hair, lm, skin, ear_texels(head, P0, W, H))
    if r.get("lines"):
        out_ = np.where(skin[..., None], weathered(out_, rest, lm, r["lines"]), out_)
    if r.get("brows"):
        out_ = np.where(skin[..., None], brows(out_, rest, lm, r["brows"]), out_)
    if r.get("spectacles"):
        out_ = np.where(skin[..., None], spectacles(out_, rest, lm, r["spectacles"]), out_)
    _d, (iy, ix) = ndimage.distance_transform_edt(~skin, return_indices=True)
    out_ = np.where((cov & ~skin)[..., None], base, out_[iy, ix])
    small = out_.reshape(128, SCALE, 256, SCALE, 3).mean((1, 3))
    # a touch of sharpening for what the four-to-one reduction takes away
    soft = cv2.GaussianBlur(small.astype(np.float32), (0, 0), .8)
    sk = (cov & ~skin).reshape(128, SCALE, 256, SCALE).mean((1, 3))
    small = np.where(sk[..., None] > 0, small, small + .25 * (small - soft))
    small = np.where((sk > .5)[..., None], small_base[..., :3].astype(float), small)
    rgba = np.concatenate([np.clip(np.rint(small), 0, 255), np.full((128, 256, 1), 255.0)], -1).astype(np.uint8)
    if r.get("eyes"):
        rgba = iris(rgba, dict(head, P=P0), r["eyes"])
    Image.fromarray(rgba).save(Path(out) / f"{team}_head.png")
    # --- what the body mesh carries on the head
    b = scene.shapes[BODY]
    offset = scene.joints[BODY + ":thorax"] - scene.joints[HEAD + ":thorax"]
    if r.get("capped"):                                       # the scalp stays inside the cap, whatever the face did
        k = ss(lm["brow"] + .9, lm["brow"] + 2.4, P0[:, 1])[:, None]
        P = P * (1 - k) + (P0 + (np.array([0, 40.0, 6.0]) - P0) * [.08, .02, .08]) * k
    if r.get("mouth_rest") and not any(q.get("texture", True) is False for q in photos):
        P = mouth_at_rest(P, P0, lm, r["mouth_rest"])         # painted while it still matched the photo
    if r.get("squint"):
        lids = np.zeros(len(P0), bool)
        T_, on_skin = cf.skin_tris(head)
        lids[np.unique(np.asarray(T_)[on_skin])] = True
        P = squinting(P, P0, lm, r["squint"], lids)
    if r.get("tuft"):                                         # the hair on the chin stands off it
        k = r["tuft"] * np.exp(-(P0[:, 0] / 1.7) ** 2 - ((P0[:, 1] - lm["chin"] - .2) / 1.4) ** 2) * ss(10.0, 14.0, P0[:, 2])
        P = P + np.stack([0 * k, -.6 * k, .8 * k], -1)
    if hair and hair.get("cut", {}).get("lift"):
        P = brushed_up(P, P0, hair["cut"]["lift"])
    final = grown(P)
    worn = np.zeros_like(b["P"])
    ids = np.unique(np.concatenate([cm1.tris_of(b, k).ravel() for k, _n in b["mats"]
                                    if k not in ("jacketShader1", "pantsShader1", "armsShader1", "handsShader1", "shoesShader1")]))
    ids = ids[(b["P"][ids, 1] > 57) & (np.abs(b["P"][ids, 0]) < 15)]
    on_shirt = np.unique(cm1.tris_of(b, "shirtShader1"))
    ids = np.array([i for i in ids if i not in set(on_shirt[b["P"][on_shirt, 1] < 70].tolist())])
    B = b["P"][ids] - offset
    ride = cm1.carry_field(P0, P - P0, B, 5.0, 2.0)
    ride[:, 1] = 0
    ride *= (1 - ss(38.0, 43.0, B[:, 1]))[:, None]            # the microphone clears the jaw, the band stays on the cap
    hat = {int(i) for k in ("hatShader1", "hatLogoShader1") if k in dict(b["mats"]) for i in np.unique(cm1.tris_of(b, k))}
    ride[[n for n, i in enumerate(ids) if int(i) in hat]] = 0       # the cap keeps its own shape
    worn[ids] = grown(B + ride) - B
    np.savez_compressed(Path(out) / f"{team}.npz", P=final, worn=worn)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--retail", required=True)
    p.add_argument("--photos", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--mp-python", required=True)
    p.add_argument("--mp-model", required=True)
    p.add_argument("teams")
    a = p.parse_args(argv)
    for team in a.teams.split(","):
        scan(team, a.retail, a.photos, Path(a.out).resolve(), (a.mp_python, a.mp_model))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
