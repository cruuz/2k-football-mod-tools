"""b81-uniform-detail: the players at the bench wear the finished 2026 uniform.

The bench is one model of its own (``sideline_player``, five steps by distance) with one small picture per kit, chunk 51
``splayer`` (256x128); its numbers are the kit's own jersey digits. Players on the field never use it: they are ``lo_body`` or
``hi_body`` with the full pictures (tables 0x4EEAC0 and 0xA97F3C, loader 0x11A0A0). So the small picture is composed here from
the kit's finished torso, pants, sleeve and socks, and nobody has to paint it.

``far_map.png`` says for each texel which picture it shows and where: the nearest point on the field body (o3c114) of each point of
the bench body (o346c116); the pants use the crop measured in b81-uniforms R54. It holds coordinates only, no colour. The folds are the
ones painted in the atlas on the user's own disc (kit fixes ``_sideline_folds``). Kept as they are: the shoes, the hands, the cap (that
corner is a cap with a brim, not a helmet) and the neck hole, where the field jersey only has a grey placeholder.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np

from . import nfl2k5_kit_fixes_2026 as kf

MAP = Path(__file__).resolve().parents[2] / "data/nfl2k5_uniform_art_2026/far_map.png"
CHUNK, NAME = 51, "splayer"
SOURCES = {1: (1, "jersey00"), 2: (2, "pants00"), 3: (3, "sleeve00"), 4: (4, "socks00")}      # map number -> (chunk, picture)
FOLD_DEPTH, WHITE_CLOTH = 1.5, (0.885, 0.9, 0.925)
FOLDS = ((128, 0, 256, 100), (0, 0, 128, 90), (127, 100, 191, 128))                            # torso with sleeves, pants, socks


@lru_cache(1)
def load_map():
    from PIL import Image
    a = np.asarray(Image.open(MAP)); kf.require(a.shape == (128, 256, 4), "the bench map has a wrong size"); a = a.astype(np.uint32)
    w = a[..., 0] << 24 | a[..., 1] << 16 | a[..., 2] << 8 | a[..., 3]
    return (w >> 26).astype(np.int64), (w >> 13 & 8191).astype(np.int64), (w & 8191).astype(np.int64)


def _step(part, value, axis):
    """How far the map moves from one texel to the next, 0 across a seam or another part."""
    d = np.zeros_like(value); same = np.zeros(value.shape, bool); a, b = [slice(None)] * 2, [slice(None)] * 2; a[axis], b[axis] = slice(1, None), slice(None, -1); a, b = tuple(a), tuple(b)
    d[b] = value[a] - value[b]; same[b] = part[a] == part[b]
    return np.where(same & (np.abs(d) < 330), d, 0)


def shaded(rgb, ratio):
    """The colours under the folds. The bench has no relief map, so its folds must be in the picture: a little deeper than measured, and
    white cloth starts below full white (as in the game's own bench pictures), or it would glow."""
    c = rgb.astype(np.float32) / 255.0; white = np.clip((c.min(axis=2, keepdims=True) - 0.7) / 0.25, 0.0, 1.0)
    k = np.clip(1.0 + (ratio[..., None] - 1.0) * FOLD_DEPTH, 0.6, 1.05)       # not much brighter than the cloth, or an old side panel shines through
    return np.round(np.clip(c * (1.0 - white * (1.0 - np.asarray(WHITE_CLOTH, np.float32))) * k, 0.0, 1.0) * 255).astype(np.uint8)


def compose(atlas, pictures):
    """The atlas (RGBA) with the kit's pictures {map number: RGBA} laid in, lit by the atlas' own folds."""
    part, u, v = load_map(); out = atlas.copy(); total = np.zeros((128, 256, 3), np.int64); hole = np.zeros((128, 256), bool)
    ux, uy, vx, vy = _step(part, u, 1), _step(part, u, 0), _step(part, v, 1), _step(part, v, 0)
    for k, picture in pictures.items():
        h, w = picture.shape[:2]; m = part == k; rgb = picture[..., :3].astype(np.int64); size = 16
        for j in range(4):
            for i in range(4):                                   # 16 samples a texel, whole numbers only
                a, b = 2 * i - 3, 2 * j - 3; x = (8 * u[m] + ux[m] * a + uy[m] * b) * w // 65536; y = (8 * v[m] + vx[m] * a + vy[m] * b) * h // 65536
                got = rgb[np.clip(y, 0, h - 1), np.clip(x, 0, w - 1)]; total[m] += got
                if k == 1: hole[m] |= np.abs(got - np.asarray(kf.SIDELINE_NECK_GREY)).max(-1) <= 12
        total[m] = (total[m] + size // 2) // size
    ratio = np.ones((128, 256), np.float32)
    for box in FOLDS: ratio[box[1]:box[3], box[0]:box[2]] = kf._sideline_folds(atlas, box)
    lit = shaded(total, ratio)
    use = np.isin(part, list(pictures)) & ~hole; out[use, :3] = lit[use]
    return out
