"""Which letters and figures of the menu font lose a stroke on the console at a small size?     python3 tools/menu_look/font_sizes.py [SHEET.png]

The font is a picture, the console takes ONE bilinear sample of it a point on its frame of 640 x 480. A stroke thinner than a point is there or not,
depending on where the letter falls. For each size: the letter at 64 places, against the same letter evenly averaged; what counts is the worst place:
how much of the letter's narrowest strokes is lost (0 = nothing, 1 = gone) and whether another letter is then nearer than the right one."""
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[2] / "tools"), str(Path(__file__).resolve().parent)]
import preview  # noqa: E402

WIDE = .78 * 640 / 1706
TALL = 480 / 960
SETS = {"small letters": "abcdefghijklmnopqrstuvwxyz", "capitals": "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "figures": "0123456789"}


def the_font(slot=7):
    from nfl_main_menu_font import rgba_from_font
    font = next(f for f in preview.fonts() if f.slot == slot)
    return font, np.frombuffer(rgba_from_font(font), np.uint8).reshape(font.height, font.width, 4)[:, :, 3] / 255


def cut(sheet, box):
    x0, y0, x1, y1 = (round(v) for v in box)
    return np.pad(sheet[y0:y1, x0:x1], 3)


def fine(part, wide, tall, dx, dy, average=False, n=8):
    """the glyph on the frame's points, once per point or averaged over n x n places inside it"""
    h, w = part.shape
    rows, cols = int(h * tall) + 3, int(w * wide) + 3
    k = (np.arange(n) + .5) / n if average else np.array([.5])
    y = ((np.arange(rows)[:, None] + k[None]).ravel() - dy) / tall - .5
    x = ((np.arange(cols)[:, None] + k[None]).ravel() - dx) / wide - .5

    def at(v, size):
        i = np.floor(v).astype(int)
        return np.clip(i, 0, size - 1), np.clip(i + 1, 0, size - 1), v - i
    (a, b, fy), (c, d, fx) = at(y, h), at(x, w)
    fy = fy[:, None]
    got = (part[a][:, c] * (1 - fx) + part[a][:, d] * fx) * (1 - fy) + (part[b][:, c] * (1 - fx) + part[b][:, d] * fx) * fy
    got[(y < -.5) | (y > h - .5)] = 0
    got[:, (x < -.5) | (x > w - .5)] = 0
    return got.reshape(rows, len(k), cols, len(k)).mean((1, 3))


def pieces(font, sheet):
    out = {}
    for g in font.glyphs:
        (x0, y0), (x1, y1) = (g.positions[0], g.positions[1]), (g.positions[12], g.positions[13])
        u0, v0, u1, v1 = (v * s for v, s in zip(g.uv, (font.width, font.height) * 2))
        out[chr(g.codepoint)] = (cut(sheet, (u0, v0, u1, v1)), min(x0, x1), min(y0, y1), g.advance)
    return out


def worst(all_, letters, h, wide_factor=1.0):
    """[(letter, share of the letter's area on the wrong side at its worst place, what it is nearer to there)]"""
    wide, tall, rows = WIDE * h / 20 * wide_factor, TALL * h / 20, []
    size = max(int(p[0].shape[1] * wide) + 3 for p in all_.values()), max(int(p[0].shape[0] * tall) + 3 for p in all_.values())

    def on(part, dx, dy, average):
        a = fine(part, wide, tall, dx, dy, average)
        return np.pad(a, ((0, size[1] - a.shape[0]), (0, size[0] - a.shape[1])))
    for c in letters:
        bad = (0, "")
        for i in range(8):
            for j in range(4):
                dx, dy = i / 8, j / 4
                got = on(all_[c][0], dx, dy, False)
                off = np.abs(got - on(all_[c][0], dx, dy, True)).sum() / max(1e-6, got.sum())
                near = min((o for o in letters if abs(all_[o][0].shape[0] - all_[c][0].shape[0]) < 9), key=lambda o: np.abs(got - on(all_[o][0], dx, dy, True)).sum())
                if near != c or off > bad[0] and not (bad[1]):
                    bad = (max(off, bad[0]), near if near != c else bad[1])
        rows.append((c, round(bad[0], 2), bad[1]))
    return rows


def sheet_of(all_, lines, sizes, path, scale=3):
    """how lines look on the console's own frame, stretched to 16:9 the way a television shows it"""
    from PIL import Image
    tops = []
    for h in sizes:
        for k, line in enumerate(lines):
            strip = np.zeros((int(h * TALL * 1.9) + 6, 640))
            x = 12 + .37 * k
            for c in line:
                if c == " ":
                    x += 9 * WIDE * h / 20
                    continue
                part, left, top, step = all_[c]
                wide, tall = WIDE * h / 20, TALL * h / 20
                gx, gy = x + (left - 3) * wide, (top - 3) * tall + 1
                got = fine(part, wide, tall, gx % 1, gy % 1)
                r, q = int(gy // 1), int(gx // 1)
                if r < 0:
                    got, r = got[-r:], 0
                got = got[:strip.shape[0] - r, :max(0, 640 - q)]
                strip[r:r + got.shape[0], q:q + got.shape[1]] = np.maximum(strip[r:r + got.shape[0], q:q + got.shape[1]], got)
                x += step * wide
            tops.append(strip)
    im = Image.fromarray((18 + 230 * np.vstack(tops)).clip(0, 255).astype("uint8"))
    im.crop((0, 0, 420, im.height)).resize((420 * scale * 4 // 3, im.height * scale), Image.BILINEAR).save(path)


if __name__ == "__main__":
    P = pieces(*the_font())
    for h in (15, 16, 17, 18, 20, 22, 24, 28):
        for name, letters in SETS.items():
            rows = worst(P, letters, h)
            print(h, name, "read as another:", " ".join(f"{c}>{n}" for c, _o, n in rows if n) or "none", "| weakest", " ".join(f"{c} {o}" for c, o, _n in sorted(rows, key=lambda r: -r[1])[:6]))
    if sys.argv[1:]:
        sheet_of(P, ("THE FIRST LITTLE TITLE 1234567890", "TILE FILE LIFT RIFT 38 86 69 93 368", "the first little title to beal lift"), (15, 16, 17, 18, 20, 22, 24), sys.argv[1])
