"""Turn a photo of a real captain patch into ``data/nfl2k5_captain_patch/patch_layers.json``.

The photo is Kyren Williams of the Rams before the 49ers game of 2026-12-13, therams.com, "Best photos: Quentin Lake sack
... Week 14" (2400x1600 download, kept privately; pass its path).  The patch is straightened and split into cloth, letter
and stars, so the game can dye each part for the club and kit.  Nothing is drawn: other star counts repeat the stitched
star of the same photo at the spacing real 2026 patches use.  Needs OpenCV (art tool only, not part of the app).

    python3 tools/nfl2k5_captain_patch_layers.py PHOTO [--out FILE]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_captain_patch as cap  # noqa: E402

N = 512
CORNERS = ((759.7, 1178.0), (991.0, 1175.6), (1004.5, 1379.6), (767.2, 1399.1))   # of the patch in the photo
SOURCE = ("Kyren Williams, 49ers at Rams, 2026-12-13, https://www.therams.com/photos/best-photos-quentin-lake-sack-blake-"
          "corum-47-yard-run-best-of-rams-week-14-matchup-against-49ers ; straightened and split into cloth, letter and "
          "stars. The other star counts repeat the stitched star of the same photo at the spacing seen on real patches.")
STAR = (307, 422, 46)                      # the right star of the photo: centre and half size in the straightened patch
STAR_AT = {1: (.5,), 2: (.39, .61), 3: (.28, .5, .72), 4: (.17, .39, .61, .83)}
CORNER_RADIUS, INSET = 58, 3
ENTRIES = 63


def blur(a, sigma):
    return cv2.GaussianBlur(np.asarray(a, np.float32), (0, 0), sigma)


def spread(value, mask):
    """``value`` inside ``mask``, carried outwards over everything else."""
    out, known, weighted = value.copy(), mask.astype(np.float32), value * mask
    mask = mask.astype(np.float32)
    for sigma in (1, 2, 4, 8, 16, 32, 64):
        weight = blur(mask, sigma)
        near = blur(weighted, sigma) / np.maximum(weight, 1e-4)
        hole = (known < .5) & (weight > .02)
        out[hole], known[hole] = near[hole], 1
    return out


def split(photo: np.ndarray) -> dict[int, np.ndarray]:
    """Star count -> 512x512x4 of (cloth, letter, stars, coverage)."""
    home = cv2.getPerspectiveTransform(np.float32(CORNERS), np.float32([(0, 0), (N, 0), (N, N), (0, N)]))
    img = cv2.warpPerspective(photo, home, (N, N), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT).astype(np.float32)
    blue, green, red = img[..., 0], img[..., 1], img[..., 2]
    light = .114 * blue + .587 * green + .299 * red
    yy, xx = np.mgrid[0:N, 0:N]
    # the jersey round the patch: bright, touching the picture's edge
    _n, label = cv2.connectedComponents((red > 95).astype(np.uint8))
    outside = np.isin(label, list(set(np.r_[label[0], label[-1], label[:, 0], label[:, -1]]) - {0}))
    letter_box = (xx > 40) & (xx < 474) & (yy > 28) & (yy < 372)
    outside &= ~letter_box
    inside = blur(~outside, 1.2) > .98
    bright = np.clip((red - 45) / 120, 0, 1)
    star_box = (yy > 374) & (yy < 470) & (xx > 150) & (xx < 360)
    wide_box = (xx > 30) & (xx < 484) & (yy > 22) & (yy < 374)
    letter = np.where(star_box | ~wide_box, 0, bright)
    star = np.where(star_box, np.clip((red - 60) / 80, 0, 1), 0)
    pure_letter, pure_star, pure_cloth = letter > .97, star > .95, (bright < .12) & ~outside & inside
    # keep the stitching, even out the light of the photo
    v = spread(light, pure_letter)
    soft = blur(v, 24)
    letter_light = .88 + (v / soft - 1) * 1.6 + .07 * (soft / soft[pure_letter].max() - 1)
    star_light = spread(light, pure_star)
    star_light = star_light / np.percentile(star_light[pure_star], 92)
    near_star = cv2.dilate((star > .03).astype(np.uint8), np.ones((13, 13))) > 0
    v = spread(light, pure_cloth & ~near_star)
    base = np.median(v[pure_cloth & ~near_star])
    soft = blur(v, 18)
    cloth_light = np.clip(1 + (v / soft - 1) * 1.2 + .2 * (soft / base - 1), .45, 1.35)
    thread = np.where(near_star & (star < .5), np.clip(light / base, .25, 1), 1)          # dark thread round a star
    cx, cy, half = STAR
    cut = (slice(cy - half, cy + half), slice(cx - half, cx + half))
    dx = np.maximum(np.abs(xx - 255.5) - (255.5 - INSET - CORNER_RADIUS), 0)
    dy = np.maximum(np.abs(yy - 255.5) - (255.5 - INSET - CORNER_RADIUS), 0)
    out_of = np.hypot(dx, dy)
    cover = (out_of <= CORNER_RADIUS).astype(np.float32)
    rim = 1 - .30 * np.clip((out_of - (CORNER_RADIUS - 14)) / 14, 0, 1) * cover           # the stitched edge turns away
    planes = {}
    for count, places in STAR_AT.items():
        stars, lit, dark = np.zeros((N, N), np.float32), np.ones((N, N), np.float32), np.ones((N, N), np.float32)
        for place in places:
            x, y = int(place * N), cy + 2
            to = (slice(y - half, y + half), slice(x - half, x + half))
            stars[to] = np.maximum(stars[to], star[cut])
            seen = star[cut] > .02
            lit[to][seen] = star_light[cut][seen]
            dark[to] = np.minimum(dark[to], thread[cut])
        stars = np.clip(stars, 0, 1) * (1 - letter)
        planes[count] = np.dstack([np.clip((1 - letter - stars) * cloth_light * dark * .74, 0, 1) * rim,
                                   np.clip(letter * letter_light, 0, 1), np.clip(stars * lit * .97, 0, 1), cover])
    return planes


def compile_layers(planes: dict[int, np.ndarray]) -> tuple[dict, np.ndarray]:
    """The document and its picture (grey = palette entry; a column per star count, the mip levels under each other)."""
    levels = [cv2.resize(p.astype(np.float32), (m, m), interpolation=cv2.INTER_AREA).reshape(-1, 4)
              for _count, p in sorted(planes.items()) for m in cap.MIP_SIZES]
    pixels = np.concatenate(levels)
    solid = pixels[:, 3] > .5
    mixes = (pixels[solid, :3] * np.float32([128 / .74, 128, 128])).astype(np.float32)     # 128 = the colour itself
    cv2.setRNGSeed(7)
    _err, label, centre = cv2.kmeans(mixes, ENTRIES, None, (3, 200, .01), 6, cv2.KMEANS_PP_CENTERS)
    weights = np.clip(np.rint(centre), 0, 255).astype(int)
    order = np.lexsort(weights.T[::-1])
    index = np.zeros(len(pixels), np.uint8)
    index[solid] = np.argsort(order)[label[:, 0]] + 1
    sheet, at = np.zeros(cap.LAYERS_SHEET[::-1], np.uint8), 0
    for column in range(len(planes)):
        top = 0
        for m in cap.MIP_SIZES:
            sheet[top:top + m, column * cap.MIP_SIZES[0]:column * cap.MIP_SIZES[0] + m] = index[at:at + m * m].reshape(m, m)
            top, at = top + m, at + m * m
    return {"schema": cap.LAYERS_SCHEMA, "source": SOURCE, "mips": list(cap.MIP_SIZES),
            "weights_note": "palette entry i+1 = (cloth, letter, stars) in 1/128; entry 0 is clear",
            "weights": weights[order].tolist(), "star_counts": sorted(planes),
            "picture": "patch_layers.png: grey = palette entry; a column per star count, the mip levels one under the other",
            "picture_sha256": hashlib.sha256(index.tobytes()).hexdigest()}, sheet


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("photo", type=Path)
    ap.add_argument("--out", type=Path, default=cap.LAYERS_PATH)
    args = ap.parse_args()
    photo = cv2.imread(str(args.photo))
    if photo is None or photo.shape[:2] != (1600, 2400):
        raise SystemExit("expected the 2400x1600 photo")
    document, sheet = compile_layers(split(photo))
    args.out.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
    Image.fromarray(sheet).save(args.out.with_suffix(".png"), optimize=True)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
