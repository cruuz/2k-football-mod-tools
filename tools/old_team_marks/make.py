#!/usr/bin/env python3
"""make.py SOURCES: the marks of earlier years for data/nfl2k5_old_team_marks, from the published files named in sources.json.

Nothing is drawn: the file is cut to its outline, brought to 256 x 256 and, where its edge is dark, gets the thin white line the
marks on the disc have. The Giants' mark is a print in one colour, so its darkness becomes the opacity."""
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve()
OUT = HERE.parents[2] / "data/nfl2k5_old_team_marks"


def cut(picture):
    """The white paper around the mark becomes clear, white inside it stays."""
    k = Image.new("RGB", (picture.width + 2, picture.height + 2), (255, 255, 255))
    k.paste(picture.convert("RGB"), (1, 1))
    ImageDraw.floodfill(k, (0, 0), (255, 0, 255), thresh=40)
    paper = (np.asarray(k)[1:-1, 1:-1] == (255, 0, 255)).all(-1)
    out = np.dstack([np.asarray(picture.convert("RGB")), np.where(paper, 0, 255).astype(np.uint8)])
    return Image.fromarray(out)


def flat(picture, colours):
    """The grain of a GIF back to the colours of the print: every point takes the nearest of them."""
    a = np.asarray(picture).copy()
    c = np.array(colours)
    a[..., :3] = c[((a[..., None, :3].astype(int) - c) ** 2).sum(-1).argmin(-1)]
    return Image.fromarray(a)


def ink(picture, colour):
    dark = 255 - np.asarray(picture.convert("RGB")).astype(float)[..., 0]
    alpha = (dark / np.percentile(dark, 92) * 255).clip(0, 255).astype(np.uint8)
    return Image.fromarray(np.dstack([np.full((*alpha.shape, 3), colour, np.uint8), alpha]))


def scaled(picture, size):
    a = np.asarray(picture).astype(np.float32) / 255
    a[..., :3] *= a[..., 3:]
    bands = [np.asarray(Image.fromarray(a[..., i]).resize(size, Image.LANCZOS)) for i in range(4)]
    b = np.dstack(bands)
    b[..., :3] /= np.maximum(b[..., 3:], 1e-4)
    return Image.fromarray((b.clip(0, 1) * 255 + .5).astype(np.uint8))


def make(row, source):
    with Image.open(source) as opened:
        picture = opened.convert("RGBA")
    picture = {"paper": cut, "ink": lambda p: ink(p, row["ink"]), "clear": lambda p: p}[row["ground"]](picture)
    if "colours" in row:
        picture = flat(picture, row["colours"])
    picture = picture.crop(Image.fromarray((np.asarray(picture)[..., 3] > 20)).getbbox())
    rim, k = row["rim"], 4
    room = 244 - 2 * rim
    scale = min(room / max(picture.size), 196 / (picture.width * picture.height) ** .5) * k      # as large as the marks on the disc
    picture = scaled(picture, (round(picture.width * scale), round(picture.height * scale)))
    big = Image.new("RGBA", (256 * k, 256 * k))
    big.paste(picture, ((big.width - picture.width) // 2, (big.height - picture.height) // 2))
    if rim:
        solid = big.getchannel("A").point(lambda v: 255 if v > 110 else 0)
        grown = solid.filter(ImageFilter.GaussianBlur(rim * k * .75)).point(lambda v: 255 if v > 26 else 0)
        under = Image.new("RGBA", big.size, (255, 255, 255, 0))
        under.putalpha(grown.filter(ImageFilter.GaussianBlur(1.5)))
        under.alpha_composite(big)
        big = under
    return scaled(big, (256, 256))


if __name__ == "__main__":
    for name, row in json.loads((HERE.parent / "sources.json").read_text())["marks"].items():
        found = [p for folder in sys.argv[1:] for p in Path(folder).glob(name + ".*")]
        make(row, found[0]).save(OUT / f"{name}.png", optimize=True)
        print(name, found[0])
