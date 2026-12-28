"""digit_colours.py PACKAGES FINAL [RESULT.json]: does every number keep the line colours of the last release? (project rule, 12/22)

For each kit with new digits (jersey, arm, helmet): the old set's flat colours, from solid pixels over all ten digits, and how wide the line is
that each one draws, blended pixels counted in part. A line that is gone, under 75% or over 150% of the old width, or much paler than before, needs a 2026 photo that shows it so; DIGIT_COLOURS_OK.json beside FINAL names those ({kit: {part: {"photo": path, "why": text}}})."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mod_editor.core import nfl2k5_uniform_art_2026 as U  # noqa: E402
import nfl_txtr as T  # noqa: E402

NEAR, SHARE = 60, .03           # same colour within this distance; a line has at least this share of the digit
THIN, WIDER = .75, 1.5          # allowed width of a line against the last release
PALE = .85                     # a line has to reach this part of the old line's full colour (a line blurred over two pixels keeps its width)


def flat_colours(pictures):
    """The flat colours of a set of digits, the most used first; blends between two of them are left out."""
    px = np.concatenate([p[p[..., 3] > 200][:, :3] for p in pictures]).astype(int)
    keys, back, n = np.unique(px // 16, axis=0, return_inverse=True, return_counts=True)
    back = back.reshape(-1)
    seeds = []
    for k in n.argsort()[::-1]:
        c = px[back == k].mean(0)
        if n[k] < .008 * len(px):
            break
        if all(np.linalg.norm(c - q) > NEAR for q in seeds):
            seeds.append(c)
    def blend(c, rest):                             # halfway between two others: their soft edge, not a line of its own
        for i, a in enumerate(rest):
            for b in rest[i + 1:]:
                d, t = b - a, (c - a) @ (b - a) / ((b - a) @ (b - a))
                if .1 < t < .9 and np.linalg.norm(c - a - t * d) < 36:
                    return True
        return False
    for c in seeds[:0:-1]:                          # the least used first; the number's own colour always stays
        rest = [q for q in seeds if q is not c]
        if len(rest) > 1 and blend(c, rest):
            seeds = rest
    return seeds


def widths(pictures, seeds):
    """(width, depth) of each colour's line: pixels along the digit's edge, a blended pixel counts for each of its two colours in part;
    and how much of its full colour the line reaches, 0 to 1."""
    total, length = np.zeros(len(seeds)), 0.
    deep = [[] for _ in seeds]
    for p in pictures:
        a = p[..., 3].astype(float) / 255
        c = p[..., :3].astype(float)
        best, share = np.full(a.shape, 1e18), np.zeros((*a.shape, len(seeds)))
        for i in range(len(seeds)):
            for j in range(i, len(seeds)):
                d = seeds[j] - seeds[i]
                t = np.clip(((c - seeds[i]) @ d) / max(1e-9, d @ d), 0, 1)
                off = np.linalg.norm(c - seeds[i] - t[..., None] * d, axis=2) + (i != j) * 2
                w = np.zeros(share.shape)
                w[..., i] += 1 - t
                w[..., j] += t
                share[off < best] = w[off < best]
                best = np.minimum(best, off)
        share *= a[..., None]
        total += share.sum((0, 1))
        for i in range(len(seeds)):
            on = share[..., i] > .3
            deep[i].append(ndimage.maximum_filter(share[..., i], 3)[on])
        m = np.pad(a > .5, 1)
        length += (m[1:] != m[:-1]).sum() * .5 + (m[:, 1:] != m[:, :-1]).sum() * .5 + (m[1:, 1:] != m[:-1, :-1]).sum() * .25
    return total / length, np.array([np.concatenate(d).mean() if sum(map(len, d)) else 0. for d in deep])


def compare(old, new):
    """[text] for each line colour of the old set that the new one lost, thinned or widened."""
    blank = [not any((np.asarray(p)[..., 3] > 127).any() for p in s) for s in (old, new)]
    if blank[0] or blank[1]:                        # some kits carry empty pictures on purpose (no number on the arm)
        return [] if all(blank) else ['digits where the last release has none'] if blank[0] else ['no digits any more']
    seeds = flat_colours(old)
    a, full = widths(old, seeds)
    mine = flat_colours(new)
    order = np.argsort(-a)
    fill = order[0]                                 # the number itself: its width follows the shape, which has its own check
    out = []
    for i in order[1:]:
        if a[i] < SHARE * a.sum():
            continue
        name = '#%02x%02x%02x' % tuple(int(round(v)) for v in seeds[i])
        # the new set may use a slightly different tone: measure the line with its own tone if there is one
        near = [c for c in mine if np.linalg.norm(c - seeds[i]) < NEAR * 1.5 and min(range(len(seeds)), key=lambda k: np.linalg.norm(c - seeds[k])) == i]
        use = [min(near, key=lambda q: np.linalg.norm(q - seeds[i])) if near and k == i else c for k, c in enumerate(seeds)]
        b = widths(new, use)[0][i] * np.asarray(old[0]).shape[0] / np.asarray(new[0]).shape[0]      # a digit drawn at twice the size has lines twice as wide
        reach = widths(new, seeds)[1][i]            # against the old tone: a tone of its own that lies halfway to its neighbour is the blur itself
        if b < THIN * a[i] or b > WIDER * a[i]:
            out.append(f"{name} {'gone' if b < .25 * a[i] else 'thinner' if b < a[i] else 'wider'}: {b:.1f} pixels, last release {a[i]:.1f}")
        elif reach < PALE * full[i]:
            out.append(f"{name} paler: reaches {100 * reach:.0f}% of its full colour, last release {100 * full[i]:.0f}%")
    return out


def main(packages, final, result=None):
    ok = Path(final).parent / 'DIGIT_COLOURS_OK.json'
    ok = json.loads(ok.read_text()) if ok.is_file() else {}
    out, sets = {}, 0
    for folder in sorted(p for p in Path(final).iterdir() if p.is_dir()):
        data = cs = None
        for part in ('digit_jersey', 'digit_arm', 'digit_helmet'):
            files = sorted(folder.glob(f'{part}_[0-9].png'))
            if not files:
                continue
            if data is None:
                data = (Path(packages) / f'{folder.name}.IFF').read_bytes()
                cs = T.parse_chunks(data)
            new = [np.asarray(Image.open(f).convert('RGBA')) for f in files]
            old = [U.picture(T.decode_chunk(data, cs[U.PARTS[f.stem][0]])[0], cs[U.PARTS[f.stem][0]], U.PARTS[f.stem][1]) for f in files]
            sets += 1
            lost = compare(old, new)
            photo = ok.get(folder.name, {}).get(part)
            if lost:
                out.setdefault(folder.name, {})[part] = dict(lost=lost, photo=photo)
                print(folder.name, part, 'photo shows it' if photo else 'OPEN', '|', '; '.join(lost))
    print(f'{sets} sets of numbers, {sum(1 for k in out.values() for p in k.values() if not p["photo"])} open')
    if result:
        Path(result).write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    main(*sys.argv[1:4])
