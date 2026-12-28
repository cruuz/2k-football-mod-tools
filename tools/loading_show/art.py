"""Draws the shipped pictures of the loading show: the wall's screen, its lettering, the controller. Author's tool, not part of a build.

wall.png       215 x 201 numbers into the wall's palette: 0-71 light of the club on the left, 72-143 light of the club on the
               right, 144-183 glass and lines. The build adds the wooden frame from the disc's own picture (184-255), the
               running game writes both clubs' colours into 0-143.
lettering.png  512 x 64, from the official NFL Countdown logo (ESPN press room), dark letters turned white.
controller.png 512 x 512, photo by Evan Amos, public domain; drawn 620 wide and 517 high on the page.
"""
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/nfl2k5_loading_show"
W, H = 215, 201                                     # the screen inside the 256 x 256 wall picture, from (23, 16)
HEAD, FOOT = 43.5, 172.5                            # its two cross lines
SLANT = 145, 71                                     # upper and lower end of the line between the helmets
CLUB, GLASS = 72, 40
LIFT = 20                                           # the game shows a picture's value less 20 (measured on its own stills)


def ramp(colour):
    """Black glass up to the club's colour, deep at first. The running game does the same (wall.c)."""
    t = np.linspace(0, 1, CLUB)[:, None]
    return np.array((10, 11, 14)) * (1 - t) + np.array(colour) * t


def grays():
    k = 8 + 232 * (np.arange(GLASS) / (GLASS - 1)) ** 1.9
    return np.stack([k * .98, k * .99, np.minimum(255, k * 1.03)], 1)


def wall():
    n = 4
    y, x = np.mgrid[0:H, 0:W]
    u, v = (x + .5) / W, (y + .5) / H
    noise = np.random.RandomState(3).rand(H, W) - .5
    strong = np.where(y < HEAD, .5, .78) * (1 - .25 * abs(v - .5))
    left = np.clip(1 - u / .40, 0, 1) ** 1.5 * strong
    right = np.clip((u - .60) / .40, 0, 1) ** 1.5 * strong
    gray = 9 + 16 * np.clip(1 - v * 1.1, 0, 1) ** 1.4
    for q0, q1, a in ((.30, .40, 5), (.44, .50, 8), (.54, .70, 6)):
        s = u + .20 * (v - .5)
        gray = gray + a * ((s > q0) & (s < q1))
    middle = np.clip(np.minimum(u - .38, .62 - u) / .10, 0, 1)
    gray = 10 + (gray - 10) * middle * middle * (3 - 2 * middle)
    lines = Image.new("L", (W * n, H * n), 0)
    d = ImageDraw.Draw(lines)
    for q in (HEAD, FOOT):
        d.line((0, q * n, W * n, q * n), fill=205, width=n)
    d.line((SLANT[0] * n, HEAD * n, SLANT[1] * n, FOOT * n), fill=238, width=round(1.5 * n))
    d.rectangle((0, 0, W * n - 1, H * n - 1), outline=120, width=round(.9 * n))
    glow = np.asarray(lines.filter(ImageFilter.GaussianBlur(2.4 * n)).resize((W, H), Image.LANCZOS)).astype(float)
    line = np.asarray(lines.resize((W, H), Image.LANCZOS)).astype(float)
    steps = 8 + 232 * (np.arange(GLASS) / (GLASS - 1)) ** 1.9
    out = 144 + np.clip(np.round(np.interp(np.maximum(gray + glow * .22, line), steps, np.arange(GLASS)) + noise * .9), 0, GLASS - 1)
    a, b = (np.clip(np.round(k * (CLUB - 1) + noise), 0, CLUB - 1) for k in (left, right))
    soft = line <= 70
    out = np.where((a > 1) & soft, a, out)
    out = np.where((b > 1) & soft, 72 + b, out)
    im = Image.fromarray(out.astype(np.uint8), "P")
    im.putpalette((np.vstack([ramp((190, 52, 8)), ramp((168, 8, 12)), grays()]) + LIFT).round().clip(0, 255).astype(np.uint8).tobytes())
    im.save(OUT / "wall.png", optimize=True)


def paletted(im, whites, path):
    """At most 256 colours with soft edges: `whites` steps of white, the rest for the coloured pixels."""
    from scipy.cluster.vq import kmeans2, vq
    a = np.asarray(im.convert("RGBA")).astype(float)
    alpha, flat = a[..., 3], a[..., :3].min(2) > 235
    pal = [np.array([[0, 0, 0, 0]], float)]
    out = np.zeros(alpha.shape, np.uint8)
    if whites:
        pal.append(np.array([[252, 252, 252, 255 * (i + 1) / whites] for i in range(whites)]))
        w = flat & (alpha > 2)
        out[w] = np.clip(np.round(alpha[w] / 255 * whites), 1, whites)
    rest = (alpha > 2) & ~(flat if whites else np.zeros_like(flat))
    np.random.seed(1)
    px = a[rest] * (1, 1, 1, .6)
    some = px[np.random.permutation(len(px))[:24000]]
    c = kmeans2(some, some[np.random.permutation(len(some))[:255 - whites]], iter=8, minit="matrix", missing="warn")[0]
    out[rest] = 1 + whites + vq(px, c)[0]
    p = np.vstack([*pal, c / (1, 1, 1, .6)]).round().clip(0, 255).astype(np.uint8)
    im = Image.fromarray(out, "P")
    im.putpalette(p[:, :3].tobytes())
    im.info["transparency"] = p[:, 3].tobytes()
    im.save(path, optimize=True, transparency=p[:, 3].tobytes())


def lettering(logo, rest=0):
    """rest: how many of the 512 columns the game's own movement has gone when it stands still."""
    sys.path.insert(0, str(Path(logo).parent))
    line = Image.open(logo).convert("RGBA")
    paletted(Image.fromarray(np.roll(np.asarray(line), rest, 1), "RGBA"), 60, OUT / "lettering.png")


def controller(photo):
    paletted(Image.open(photo).convert("RGBA").resize((512, 512), Image.LANCZOS), 0, OUT / "controller.png")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    what = sys.argv[1]
    wall() if what == "wall" else lettering(sys.argv[2], int(sys.argv[3])) if what == "lettering" else controller(sys.argv[2])
