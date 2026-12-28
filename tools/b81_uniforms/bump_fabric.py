#!/usr/bin/env python3
"""Fabric relief of the 2026 jerseys, levels D and E (beta 81): more life in the light than level B, still a 2026 jersey.

Every new shape here is drawn by this file; nothing is taken from the game's art. The 2004 folds below it are level B's,
unchanged, and the Studio derives them from the user's disc (nfl2k5_relief_2026.py), so only our own drawing ships.

What was added to level B, read from 2026 game photographs:
  * folds where the cloth is pulled: a fan from each armpit, a slack line across the chest under the V, long sagging
    folds between the number and the waist, pulls from the hips, stacked folds in the small of the back and above the
    waist, short puckers above the sleeve hem;
  * clearer seams: a groove with one low cloth edge (the overlapped panel), no stitching rows, no piping;
  * the fine holes a little closer together on the flanks, where the real jersey is more open. No open mesh.
Cut "mesh" (Packers home and road, the only 2026 game jerseys of the old cut): open mesh with a straight shoulder seam at
the foot of the shield, plain shoulders, plain strips under the arms, a ribbed knit collar and a hem seam.

The folds are placed on the body (inches of arc around it and height), not on the texture, so they run on across the
texture's cuts. The number, the name and the player's skin are separate pieces of the model: no fold bends them.

  bump_fabric.py jersey|sleeve LEVEL CUT RETAIL_BUMP TEXTURE MASKS.npz OUT.png
"""
import functools
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bump_true as bt
from bump_nike import UV, S, bevel, decode, dist_to, from_height, reduce, slopes

# fold: steepest slope of a full-strength drawn fold; slack: the irregular small folds; the rest as in bump_true
LEVELS = {
    'D': dict(fold=0.42, slack=0.19, seam=0.28, lap=0.12, pin=0.17, flank=0.17, collar=0.32, vent=0.20, mark=0.14,
              mesh=0.42, rib=0.10, sleeve=0.28),
    'E': dict(fold=0.68, slack=0.31, seam=0.36, lap=0.17, pin=0.20, flank=0.24, collar=0.38, vent=0.24, mark=0.14,
              mesh=0.60, rib=0.15, sleeve=0.42),
}
BASE = bt.LEVELS['B']                 # the 2004 folds below stay level B's (the Studio's base arithmetic is unchanged)
RADIUS = 17.0                         # inches: arc = angle round the body * RADIUS

# side, (arc, height) of start, middle and end, width, strength, where it starts strong (0 = both ends fade)
FRONT = [
    # from the armpits towards the chest
    ((25, 40.5), (18, 44.5), (10, 47.0), 1.05, 1.00, 1), ((-25, 41.5), (-17, 45.8), (-9, 47.6), 1.15, 0.90, 1),
    ((25, 38.0), (18, 39.6), (11.5, 40.0), 0.95, 0.80, 1), ((-25, 38.6), (-18, 41.0), (-11, 42.2), 0.90, 0.85, 1),
    ((25, 35.0), (19, 34.6), (12.5, 33.0), 1.10, 0.75, 1), ((-25, 35.8), (-19, 35.8), (-12, 34.8), 1.05, 0.70, 1),
    ((23.5, 46.0), (19, 49.8), (15.5, 53.5), 1.20, 0.65, 1), ((-23.5, 46.5), (-19.5, 50.5), (-16.5, 54.0), 1.10, 0.70, 1),
    # from the shoulder seams down towards the number
    ((-20.5, 57.0), (-14.5, 54.2), (-8.5, 52.4), 1.00, 0.55, 1), ((20.5, 56.4), (15, 53.2), (9.5, 51.2), 1.05, 0.55, 1),
    # slack across the chest between the pads
    ((-12, 50.6), (0.5, 47.6), (13, 51.0), 1.30, 0.45, 0),
    # below the number to the waist: long, sagging, never quite level
    ((-21, 27.2), (-3, 25.0), (17, 28.4), 1.15, 0.95, 0), ((22, 24.6), (8, 22.0), (-9, 23.2), 0.95, 0.85, 1),
    ((-22, 22.4), (-9, 20.2), (8, 21.0), 1.05, 0.85, 1), ((-16, 17.8), (2, 16.0), (19, 18.6), 1.00, 0.90, 0),
    # pulls from the hips, and the tuck
    ((22, 13.0), (15, 16.8), (6, 19.2), 1.15, 0.80, 1), ((-23, 12.6), (-16, 16.0), (-8, 18.6), 1.10, 0.85, 1),
    ((-12, 13.4), (-1, 12.6), (11, 13.6), 0.85, 0.80, 0),
]
BACK = [
    ((24, 41.0), (18.5, 44.2), (13, 45.0), 1.10, 0.90, 1), ((-24, 41.6), (-19, 45.0), (-13.5, 46.6), 1.05, 0.90, 1),
    ((25, 37.4), (19, 38.4), (13.5, 37.8), 1.00, 0.70, 1), ((-25, 36.8), (-19.5, 37.0), (-13, 35.6), 1.05, 0.75, 1),
    ((16.5, 52.4), (15.2, 47.5), (15.8, 42.0), 1.30, 0.45, 0), ((-16.2, 52.8), (-15.4, 48.0), (-16.2, 42.8), 1.25, 0.45, 0),
    # the small of the back
    ((-20, 28.6), (-2, 25.8), (18, 27.8), 1.20, 0.95, 0), ((21, 24.4), (6, 22.4), (-12, 23.8), 1.05, 0.95, 0),
    ((-21, 21.6), (-5, 19.4), (13, 20.6), 1.00, 0.95, 0), ((-13, 17.6), (3, 16.2), (20, 18.0), 0.95, 0.90, 0),
    ((23, 13.0), (15, 15.8), (7, 16.0), 1.05, 0.75, 1), ((-23, 13.4), (-14, 14.6), (-5, 13.4), 1.05, 0.75, 1),
]


def noise(shape, sigma, seed):
    """smooth noise of our own, unit variance"""
    n = ndi.gaussian_filter(np.random.RandomState(seed).normal(size=shape), sigma, mode='wrap')
    return n / n.std()


def stroke(s, y, a, m, b, width, strength, lead):
    """One fold: rounded on its upper side, tighter on its lower one, with the shallow trough below it that cloth makes.
    Unit height is chosen so that its steepest slope is ``strength``."""
    t = np.linspace(0, 1, 49)[:, None]
    a, m, b = (np.array(p, float) for p in (a, m, b))
    m = 2 * m - (a + b) / 2                                            # the curve passes through the middle point
    p = (1 - t) ** 2 * a + 2 * t * (1 - t) * m + t ** 2 * b
    up = 1.0 if abs(b[0] - a[0]) < 2.0 else np.sign(b[0] - a[0])        # one upper side for the whole fold
    out = np.zeros(s.shape)
    pad = 5 * width
    lo, hi = p.min(0) - pad, p.max(0) + pad
    near = (s > lo[0]) & (s < hi[0]) & (y > lo[1]) & (y < hi[1])
    q = np.stack([s[near], y[near]], -1)
    best = np.full(len(q), 1e9); side = np.zeros(len(q)); along = np.zeros(len(q))
    for i in range(48):
        e = p[i + 1] - p[i]; L2 = float(e @ e)
        u = np.clip(((q - p[i]) @ e) / L2, 0, 1)
        v = q - p[i] - u[:, None] * e
        d2 = (v ** 2).sum(-1); take = d2 < best
        best[take] = d2[take]; along[take] = (i + u[take]) / 48
        side[take] = up * (e[0] * v[take, 1] - e[1] * v[take, 0])          # above the line: positive
    d = np.sqrt(best) * np.sign(side)
    w = width * np.where(lead, 0.75 + 0.6 * along, 0.7 + 0.5 * np.sin(np.pi * along))   # it opens out as it runs
    ridge = np.exp(-np.where(d > 0, d / (1.55 * w), d / (0.80 * w)) ** 2)
    trough = 0.42 * np.exp(-((d + 1.9 * w) / (0.95 * w)) ** 2)
    ends = np.clip(along / 0.10, 0, 1) * (1 - along) ** 0.8 * 1.15 if lead else np.sin(np.pi * np.clip(along, 0, 1)) ** 0.75
    out[near] = (ridge - trough) * ends * strength * (0.80 * w) / 0.86
    return out


@functools.lru_cache(maxsize=None)
def body():
    d = np.load(UV / 'uvpos_UNIF_jersey.npz')
    on = d['mask']
    idx = ndi.distance_transform_edt(~on, return_distances=False, return_indices=True)   # the body runs on past the cut
    pos = d['pos'].astype(np.float64)[tuple(idx)]
    nrm = d['nrm'].astype(np.float64); nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True) + 1e-9
    nrm = nrm[tuple(idx)]
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    th = np.arctan2(x, z - 1.0)
    front = th * RADIUS
    back = (np.mod(th, 2 * np.pi) - np.pi) * RADIUS
    # native texels per inch, from the texture's own scale at each place (median over the body)
    gx = np.linalg.norm(np.gradient(d['pos'].astype(np.float64), axis=1), axis=-1)
    scale = 1.0 / (np.median(gx[ndi.binary_erosion(on, iterations=6)]) * S)
    return dict(on=on, x=x, y=y, z=z, nrm=nrm, front=front, back=back, scale=scale, d0=d['pos'][..., 0])


@functools.lru_cache(maxsize=None)
def drawn_folds():
    """(the drawn folds, the irregular slack) as heights in inches at strength 1, before a level scales them"""
    b = body(); y = b['y']
    H, W = y.shape
    folds = np.zeros((H, W)); slack = np.zeros((H, W))
    for arcs, strokes, seed in ((b['front'], FRONT, 11), (b['back'], BACK, 23)):
        use = (np.abs(arcs) < RADIUS * np.pi / 2 + 3) & (y < 60)
        gain = np.clip((RADIUS * np.pi / 2 + 1.5 - np.abs(arcs)) / 3.0, 0, 1)          # the two halves hand over at the side
        grid = (np.arange(600), np.arange(1200))
        wob = [ndi.map_coordinates(noise((600, 1200), 40, seed + i), [y * 8, (arcs + 60) * 10], order=1, mode='nearest')
               for i in (1, 2)]
        s2, y2 = arcs + 0.9 * wob[0], y + 0.55 * wob[1]
        h = np.zeros((H, W))
        for a, m, e, w, k, lead in strokes:
            h += np.where(use, stroke(s2, y2, a, m, e, w, k, lead), 0)
        folds += h * gain
        # slack: small folds lying along the pull (level at the waist, rising to the armpit at the flank)
        tilt = np.where(np.abs(arcs) > 12, 0.35 * np.sign(arcs) * np.clip((y - 28) / 10, 0, 1), 0)
        n = noise((900, 1200), (9, 62), seed + 7)
        u = ndi.map_coordinates(n, [np.clip((y2 - tilt * np.abs(arcs) + 20) * 10, 0, 899), (s2 + 60) * 10], order=1)
        waist = np.clip((30 - y) / 9, 0, 1) * np.clip((y - 10.2) / 1.5, 0, 1)
        pit = np.exp(-((np.abs(arcs) - 22) / 6.5) ** 2) * np.exp(-((y - 38) / 8) ** 2)
        slack += u * np.clip(waist + 0.7 * pit, 0, 1) * gain * 0.9
    return folds, slack


def groove(d, depth, lap, side):
    """A seam: a hairline groove, and one panel lying a hair higher that eases down into the cloth."""
    t = d / S
    return -depth * np.exp(-(t / 0.8) ** 2) + np.where((side > 0) & (t < 4.5), lap * np.exp(-(t / 1.9) ** 2) * (t > 0.6), 0)


def holes(rows, cols, pitch, radius, depth):
    P = pitch * S
    v = rows / (P * 0.866); u = cols / P + 0.5 * (np.floor(v) % 2)
    r = np.hypot((u - np.floor(u) - 0.5) * P, (v - np.floor(v) - 0.5) * P * 0.866) / S
    return -depth * np.clip(1.0 - (r / radius) ** 2, 0, 1)


def inside(region, start, over):
    return np.where(region, np.clip((ndi.distance_transform_edt(region) / S - start) / over, 0, 1), 0)


def jersey(level, cut, retail, torso, opening, shield, marks, band=None):
    """``band``: the printed collar band of a jersey whose collar is wider than the usual narrow one (cut 'nike' only)."""
    k = LEVELS[level]; b = body(); on = b['on']; H, W = on.shape
    y, ax, nz, arc = b['y'], np.abs(b['x']), b['nrm'][..., 2], np.abs(b['front'])
    cols = np.arange(W)[None, :].repeat(H, 0); rows = np.arange(H)[:, None].repeat(W, 1)
    front = cols < W * 0.535; back = ~front
    r = decode(retail, (W, H))
    sculpt, hole, dhole = bt.clean_sculpt(r, torso, on, (H, W), bt.hole2x(opening))
    base = bt.blur2(sculpt, BASE['blur']) * BASE['fold']
    folds, slack = drawn_folds()
    calm = np.clip((dhole - 5) / 6, 0, 1)                                 # collar and shield stay as they are
    if band is not None:                                                  # the whole printed band is one flat raised collar
        wide = hole | bt.to2x(band)
        within = ndi.distance_transform_edt(wide) / S
        beyond = ndi.distance_transform_edt(~wide) / S
        calm = np.clip((beyond - 0.6) / 6, 0, 1)
    cloth = (folds * k['fold'] + ndi.gaussian_filter(slack, 0.6) * k['slack']) * b['scale'] * calm
    h = np.zeros((H, W))
    fh = hole & front
    vtip = rows[fh].max(); utip = cols[fh & (rows == vtip)].mean()
    du = np.abs(cols - utip) / S; dv = (rows - vtip) / S
    painted = bt.to2x(shield) & ~hole
    foot = int((np.nonzero(shield)[0].max() + 1) * S) if shield.any() else int(vtip + 6 * S)
    if band is not None:                                                  # the chest seam stays clear of the band's tip
        foot = max(foot, int(rows[wide & front].max() + 1 + 2 * S))
    c0 = int(round(utip))
    at = lambda row: float(np.median(y[row - 1:row + 2, c0 - 2:c0 + 3]))
    yoke = y - 54.2
    caps = bt.to2x(marks) if marks.any() else None
    if cut == 'nike':
        chev = y - (at(foot + 5 * S) + 0.22 * ax)
        h += groove(dist_to(chev, on & front & (nz > 0.25) & (ax < 23.0) & (y > at(foot + 5 * S) - 2) & (y < 63.0)), k['seam'], k['lap'], chev)
        below = chev < -0.3
        fl = ax - (9.4 + 0.045 * (y - 10))
        h += groove(dist_to(fl, on & front & (nz > 0.25) & below & (ax < 16) & (ax > 5)), k['seam'], k['lap'], -fl)
        h += groove(dist_to(yoke, on & back & (nz < -0.25) & (ax < 23.0) & (y > 50) & (y < 58)), k['seam'], k['lap'], yoke)
        bl = ax - (11.2 + 0.03 * (y - 10))
        h += groove(dist_to(bl, on & back & (nz < -0.25) & (y < 54.0) & (ax < 17) & (ax > 6)), k['seam'], k['lap'], -bl)
        edge = 4.4 - dhole if band is None else within
        h += np.where(on, k['collar'] * np.clip(edge / 1.2, 0, 1) * np.clip(dhole / 0.8, 0, 1), 0)
        vent = on & front & (dhole > 4.6) & (du > 4.2) & (du < 13.0) & (dv > -8.5 + 0.55 * du) & (dv < 3.5 - 0.15 * du)
        vent &= ~ndi.binary_dilation(painted, iterations=S)
        if band is not None:
            vent &= beyond > 0.2
        slit = np.sin((cols * np.sign(cols - utip) + rows * 0.8) * np.pi / (1.25 * S))
        h += np.where(vent, -k['vent'] * np.clip(slit, 0, 1) * np.clip(ndi.distance_transform_edt(vent) / S / 1.2, 0, 1), 0)
        open_ = on & ((front & (chev < -1.2)) | (back & (yoke < -1.2))) & (y > 11.5) & (dhole > 6)
        if caps is not None:
            open_ &= ~ndi.binary_dilation(caps, iterations=2 * S)
        flank = open_ & (np.abs(arc - RADIUS * np.pi / 2) < 9.5) & (y < 41) & (y > 16)
        h += holes(rows, cols, 7.0, 0.8, k['pin']) * inside(open_ & ~flank, 1.5, 2.0)
        h += holes(rows, cols, 4.6, 0.85, k['flank']) * inside(flank, 1.5, 5.0)
    else:
        line = y - (at(foot - 2 * S) + 0.03 * ax)                          # the straight shoulder seam at the shield's foot
        h += groove(dist_to(line, on & front & (nz > 0.1) & (ax < 25.0) & (np.abs(line) < 3) & (dhole > 4.5)), k['seam'], k['lap'] * 1.3, line)
        h += groove(dist_to(yoke, on & back & (nz < -0.1) & (ax < 25.0) & (y > 50) & (y < 58)), k['seam'], k['lap'] * 1.3, yoke)
        gus = np.abs(arc - RADIUS * np.pi / 2) - 0.22 * np.clip(y - 27, 0, 20)      # the plain strip under the arm
        strip = on & (gus < 0) & (y > 28) & (y < 50)
        h += groove(dist_to(gus, on & (y > 28) & (y < 47)), k['seam'] * 0.8, k['lap'], -gus)
        hem = y - 13.6
        h += groove(dist_to(hem, on & (y > 12) & (y < 15.5)), k['seam'] * 0.8, k['lap'], hem)
        band = on & (dhole > 0) & (dhole <= 5.2)                            # knit collar: a flat band with fine ribs
        h += np.where(on, k['collar'] * np.clip((5.2 - dhole) / 1.2, 0, 1) * np.clip(dhole / 0.8, 0, 1), 0)
        gy, gx = np.gradient(ndi.gaussian_filter(dhole, 2.0))
        ang = np.unwrap(np.arctan2(gy, gx), axis=1)
        run = np.where(np.abs(gx) > np.abs(gy), rows, cols)                 # ribs across the band
        h += np.where(band, k['rib'] * np.sin(run * np.pi / (1.25 * S)) * np.clip((5.2 - dhole) / 1.5, 0, 1), 0)
        open_ = on & ~strip & ((front & (line < 0)) | (back & (yoke < 0))) & (dhole > 5.4) & (np.abs(hem) > 0.5)
        open_ &= ~ndi.binary_dilation(painted, iterations=2 * S)
        if caps is not None:
            open_ &= ~ndi.binary_dilation(caps, iterations=2 * S)
        h += holes(rows, cols, 4.0, 1.30, k['mesh']) * inside(open_, 1.0, 1.0)
    h += bevel(painted, k['mark'], 1.0)
    if caps is not None:
        h += bevel(caps, k['mark'], 1.0)
    total = base + from_height(ndi.gaussian_filter(h, 0.5)) + from_height(cloth)
    total[~ndi.binary_dilation(on, iterations=3 * S)] = 0
    return reduce(total)


def sleeve(level, cut, retail, marks):
    """Level B's sleeve with short puckers above the hem and two soft pulls; calm under the maker's mark."""
    k = LEVELS[level]; H = W = 128 * S
    r = decode(retail, (W, H)); sl = bt.blur2(slopes(r[..., :2]), max(BASE['blur'], 1.6)) * BASE['fold']
    rows = np.arange(H)[:, None].repeat(W, 1); cols = np.arange(W)[None, :].repeat(H, 0)
    h = np.zeros((H, W)); cloth = np.zeros((H, W))
    for i, top in enumerate((0, 64 * S)):
        t = (rows - top) / S; c = cols / S; isl = (t >= 0) & (t < 64)
        sl = sl * np.clip((59.0 - t) / 3.0, 0, 1)[..., None] * isl[..., None] + sl * (~isl)[..., None]
        h += np.where(isl, -k['seam'] * np.exp(-((t - 58.0) / 0.8) ** 2) + k['lap'] * np.exp(-((t - 60.2) / 1.5) ** 2) * (t > 58.6), 0)
        n = noise((H, W), (30, 5.0), 41 + i)
        hemz = np.clip((t - 40) / 14, 0, 1) * np.clip((58.4 - t) / 1.5, 0, 1)
        c0 = np.where(c < 64, c, 128 - c)
        pull = np.exp(-((t - 44 + 0.55 * c0) / 3.4) ** 2) * np.clip((44 - c0) / 14, 0, 1) - 0.4 * np.exp(-((t - 51 + 0.55 * c0) / 3.4) ** 2) * np.clip((44 - c0) / 14, 0, 1)
        pull2 = np.exp(-((t - 57 + 0.30 * c0) / 2.6) ** 2) * np.clip((40 - c0) / 14, 0, 1)
        cloth += np.where(isl, (n * hemz * 2.0 + pull * 3.4 + pull2 * 1.8) * k['sleeve'], 0)
    if marks.any():
        big = bt.to2x(marks); cloth *= np.clip(ndi.distance_transform_edt(~ndi.binary_fill_holes(big)) / S / 5.0, 0.15, 1)
        cloth = ndi.gaussian_filter(cloth, 1.0)
        h += bevel(big, k['mark'], 1.0)
    return reduce(sl + from_height(ndi.gaussian_filter(h, 0.5)) + from_height(cloth))


if __name__ == '__main__':
    from PIL import Image
    part, level, cut, retail, tex, masks, out = sys.argv[1:8]
    import json, relief_rollout as rr
    p = Path(masks); sel = p.stem
    k_ = rr.kit_masks(p.parents[1], sel, json.loads((p.parents[1] / 'marks.json').read_text())[sel])
    im = jersey(level, cut, retail, tex, k_['opening'], k_['shield'], k_['torso']) if part == 'jersey' else sleeve(level, cut, retail, k_['sleeve'])
    Image.fromarray(im).save(out)
