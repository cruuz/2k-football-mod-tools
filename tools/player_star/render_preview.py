#!/usr/bin/env python3
"""Draw the exact vertices the installed star submits (from the emulated retail draw path), without a GPU or a game.

Left: straight down, as the design is drawn. Right: a broadcast-like camera, two teams, at the game's 640x480 and
enlarged. Quads are split and composited in submission order with interpolated vertex colours, as the console does.
Needs the private retail executable and Unicorn (tools/player_star/emulate.py)."""
from __future__ import annotations

import argparse
import math
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'tools'))
from mod_editor.core import nfl2k5_player_star as ps  # noqa: E402

TURF = (74, 112, 58)


def draws(clubs, tags=(1, 1), away=(1,)):
    """(centres, vertices in submission order) of one frame."""
    from tools.player_star.audit import RETAIL
    from tools.player_star.emulate import Machine
    vm = Machine(ps.apply(RETAIL.read_bytes())[0])
    vm.entities(tags, away=away, clubs=[(code, 0) for code in clubs])
    vm.frame()
    return vm.centers, [v for draw in vm.strips for v in draw['vertices']]


def raster(image, vertices, project):
    """Composite the quad list over ``image`` (float RGB, H x W x 3); ``project``: world point -> (x, y, depth)."""
    height, width, _ = image.shape
    for q in range(0, len(vertices), 4):
        corners = [(*project(v[:3]), v[3]) for v in vertices[q:q+4]]
        for tri in ((corners[0], corners[1], corners[2]), (corners[0], corners[2], corners[3])):
            (x0, y0, w0, _), (x1, y1, w1, _), (x2, y2, w2, _) = tri
            area = (x1-x0)*(y2-y0) - (x2-x0)*(y1-y0)
            if abs(area) < 1e-9:
                continue
            left, right = max(0, int(min(x0, x1, x2))), min(width, int(max(x0, x1, x2))+2)
            top, bottom = max(0, int(min(y0, y1, y2))), min(height, int(max(y0, y1, y2))+2)
            if left >= right or top >= bottom:
                continue
            y, x = np.mgrid[top:bottom, left:right] + .5
            b1 = ((x-x0)*(y2-y0) - (x2-x0)*(y-y0)) / area
            b2 = ((x1-x0)*(y-y0) - (x-x0)*(y1-y0)) / area
            b0 = 1 - b1 - b2
            # the shared edge belongs to one triangle only
            inside = (b0 > 0) & (b1 >= 0) & (b2 >= 0) | (b0 >= 0) & (b1 > 0) & (b2 > 0)
            weights = np.stack([b0/w0, b1/w1, b2/w2], -1)
            weights /= weights.sum(-1, keepdims=True)
            argb = np.array([[c[3] >> s & 255 for s in (16, 8, 0, 24)] for c in tri], float)
            colour = weights @ argb
            alpha = (colour[..., 3:] / 255) * inside[..., None]
            image[top:bottom, left:right] = image[top:bottom, left:right]*(1-alpha) + colour[..., :3]*alpha
    return image


def overhead(vertices, centre, size, supersample=3):
    n = size*supersample
    scale = n / 220                            # cm across the picture
    image = np.full((n, n, 3), TURF, float)
    raster(image, vertices, lambda p: (n/2+(p[0]-centre[0])*scale, n/2+(p[2]-centre[1])*scale, 1.0))
    return image.reshape(size, supersample, size, supersample, 3).mean((1, 3))


def broadcast(vertices, focus, width=640, height=480, up=700, back=1700, fov=24, supersample=1):
    """The side of the field the game's camera looks from: behind and above, looking down the field (-z)."""
    w, h = width*supersample, height*supersample
    pitch, f = math.atan2(up, back), h/2/math.tan(math.radians(fov/2))

    def project(p):
        x, y, z = p[0]-focus[0], p[1]-up, focus[1]+back-p[2]
        depth = z*math.cos(pitch) - y*math.sin(pitch)
        return w/2 + f*x/depth, h/2 - f*(y*math.cos(pitch) + z*math.sin(pitch))/depth, depth
    image = np.full((h, w, 3), TURF, float)
    raster(image, vertices, project)
    return image.reshape(height, supersample, width, supersample, 3).mean((1, 3))


def render(output: Path, clubs=('25', '05'), design: Path | None = None) -> None:
    from PIL import Image, ImageDraw
    centres, vertices = draws(clubs)
    pick = lambda a: Image.fromarray(np.clip(a+.5, 0, 255).astype('uint8'))  # noqa: E731
    focus = tuple(sum(c[i] for c in centres[:2])/2 for i in (0, 1))
    far = pick(broadcast(vertices, focus))
    box = (200, 165, 440, 315)
    tiles = [('emitted vertices, home club', pick(overhead(vertices, centres[0], 450))),
             ('emitted vertices, away club', pick(overhead(vertices, centres[1], 450))),
             ('broadcast camera, 640x480 pixels enlarged 3x', far.crop(box).resize((720, 450), Image.Resampling.NEAREST)),
             ('broadcast camera, 4x sampling', pick(broadcast(vertices, focus, supersample=4)).crop(box).resize((720, 450), Image.Resampling.LANCZOS))]
    if design:
        tiles.insert(0, ('the picked design', Image.open(design).convert('RGB').resize((450, 450), Image.Resampling.LANCZOS)))
    rows = [tiles[:-2], tiles[-2:]]
    canvas = Image.new('RGB', (max(sum(t.width+10 for _, t in row) for row in rows)+10, 2*490+10), '#15181d')
    draw = ImageDraw.Draw(canvas)
    for r, row in enumerate(rows):
        x = 10
        for label, tile in row:
            draw.text((x, 10+r*490), label, fill='white')
            canvas.paste(tile, (x, 30+r*490))
            x += tile.width+10
    canvas.save(output)
    print(f'Wrote {output}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--clubs', nargs=2, default=('25', '05'), metavar=('HOME', 'AWAY'), help='two-digit art codes')
    parser.add_argument('--design', type=Path, help='the design picture to put beside it')
    args = parser.parse_args()
    render(args.output, args.clubs, args.design)
