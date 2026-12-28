"""marks.py PACKAGES FINAL OK.json KIT...: marks (swoosh, club logo, shield, wordmark, patch) of the last release that a kit no longer has.

A mark is a small patch of colour that stands alone on the cloth of the body or the sleeve. For each one in the last release's picture there has to be a patch of similar
size near the same place in the new one. Marks removed on purpose are listed in OK.json as {kit: {"torso 160,95": reason}} (kit "*" for all), place in 512x256 (body) or 128x128 (sleeve) pixels.
Exit 1 when a mark is missing without a reason."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = Path(__file__).resolve()
sys.path[:0] = [str(HERE.parents[2]), str(HERE.parents[1])]
SIZE = {'torso': (256, 512), 'sleeve': (128, 128)}
#: a mark covers at least this many pixels and at most this box; it may move by REACH pixels
LEAST, BOX, REACH = {'torso': 14, 'sleeve': 14}, {'torso': (40, 90), 'sleeve': (36, 44)}, {'torso': 26, 'sleeve': 26}
NEAR = 12


def patches(rgb, part):
    """[(area, row, column, height, width)] of everything that stands alone on the cloth. The cloth is the most frequent colour within the neighbourhood of a patch, so a
    mark on a stripe counts too."""
    h, w = SIZE[part]
    a = np.asarray(Image.fromarray(rgb).resize((w, h), Image.BOX)).astype(int)
    out = []
    keys, n = np.unique((a // 16).reshape(-1, 3), axis=0, return_counts=True)
    for key in keys[np.argsort(-n)][:4]:                                   # cloth and the large areas on it
        if n.max() and (a // 16 == key).all(2).sum() < .04 * h * w:
            continue
        base = np.median(a[(a // 16 == key).all(2)], axis=0)
        on = np.abs(a - base).max(2) > 38
        lab = ndimage.label(ndimage.binary_dilation(on, np.ones((1, 5))), np.ones((3, 3)))[0] * on if part == 'torso' else None   # letters of a word are one mark
        if part == 'sleeve':                                               # upper half: one arm, lower half: the other; they only meet in the picture
            low, more = ndimage.label(on[h // 2:], np.ones((3, 3)))
            lab = np.vstack([ndimage.label(on[:h // 2], np.ones((3, 3)))[0], np.where(low, low + h * w, 0)])
            lab = np.unique(lab, return_inverse=True)[1].reshape(h, w)
        for i, box in enumerate(ndimage.find_objects(lab), 1):
            if box is None:
                continue
            area = int((lab[box] == i).sum())
            bh, bw = box[0].stop - box[0].start, box[1].stop - box[1].start
            if area >= LEAST[part] and bh <= BOX[part][0] and bw <= BOX[part][1]:
                row, col = (box[0].start + box[0].stop) / 2, (box[1].start + box[1].stop) / 2
                if not any(abs(row - q[1]) < 3 and abs(col - q[2]) < 3 for q in out):
                    out.append((area, row, col, bh, bw))
    return out


def missing(old, new, part):
    """Patches of the old picture without a counterpart of similar size nearby in the new one."""
    have = patches(new, part)
    return [q for q in patches(old, part)
            if not any(.35 < r[0] / q[0] < 5 and np.hypot(r[1] - q[1], r[2] - q[2]) <= REACH[part] for r in have)]


def pictures(packages, final, kit):
    import nfl_txtr as T
    from mod_editor.core import nfl2k5_uniform_art_2026 as U
    data = (Path(packages) / f'{kit}.IFF').read_bytes()
    chunks = T.parse_chunks(data)
    for part in SIZE:
        i, name = U.PARTS[part]
        old = U.picture(T.decode_chunk(data, chunks[i])[0], chunks[i], name)[..., :3]
        files = [Path(final) / kit / f'{n}.png' for n in ((part, 'sleeve256') if part == 'sleeve' else (part,))]
        for f in files:
            if f.is_file():
                yield part, f.stem, np.ascontiguousarray(old), np.asarray(Image.open(f).convert('RGB'))


def main(argv):
    packages, final, ok, *kits = argv
    ok = json.loads(Path(ok).read_text()) if Path(ok).is_file() else {}
    bad = 0
    for kit in kits:
        for part, name, old, new in pictures(packages, final, kit):
            for area, row, col, h, w in missing(old, new, part):
                why = next((v for k, v in {**ok.get('*', {}), **ok.get(kit, {})}.items() if k.split()[0] == part and
                            np.hypot(*(np.array(k.split()[1].split(','), float) - (col, row))) <= NEAR), None)
                bad += why is None
                print(kit, name, f'{col:.0f},{row:.0f}', f'{w}x{h}', 'removed on purpose: ' + why if why else 'MARK MISSING')
    print(len(kits), 'kits,', bad, 'marks missing without a reason')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
