#!/usr/bin/env python3
"""b81-uniform-detail: does the last release's number fit the new jersey? For clubs whose font is not proven in time.

  old_numbers.py PACKAGES FINAL [KIT...]

Old against new number of each kit: same tile, same rows (within two), the same layers of colour (fill, outlines) from inside to outside, and the
outermost colour readable on the new cloth. One line per kit; "fits" or what is different.
"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools'), str(ROOT / 'tools/b81_uniforms')]
import numpy as np
import nfl_txtr as T
from scipy import ndimage as ndi
import font_proof as F
from mod_editor.core import nfl2k5_uniform_art_2026 as U

NEAR = 40           # largest difference of a channel that still counts as the same colour
CONTRAST = 90       # outermost colour against the cloth


def layers(a):
    """Colours of a number from its middle to its edge, as (r, g, b); blends of two layers are left out."""
    solid = a[a[..., 3] > 240][:, :3]; c, n = np.unique(solid, axis=0, return_counts=True); found = []
    for i in n.argsort()[::-1]:
        if n[i] < max(6, .04 * len(solid)): break
        if all(np.abs(c[i].astype(int) - f).max() > NEAR for f in found): found.append(c[i].astype(int))
    deep = ndi.distance_transform_edt(np.pad(a[..., 3] > 127, 1))[1:-1, 1:-1]; mean = lambda f: deep[(np.abs(a[..., :3].astype(int) - f).max(-1) <= NEAR) & (a[..., 3] > 240)].mean()
    found.sort(key=mean, reverse=True); out = []
    for i, f in enumerate(found):
        if 0 < i < len(found) - 1:
            p, q = found[i - 1], found[i + 1]; d = q - p; t = ((f - p) @ d) / max(1, d @ d)
            if .15 < t < .85 and np.abs(p + t * d - f).max() < 25: continue
        out.append(tuple(int(v) for v in f))
    return out


def rows(a):
    y = np.nonzero(a[..., 3].max(1) > 127)[0]; return (int(y.min()), int(y.max()) + 1) if len(y) else None


def compare(old, new, cloth):
    """[] or what does not fit, for one digit; ``cloth`` is the new jersey's main colour."""
    if old.shape != new.shape: return [f'tile {old.shape[1]} instead of {new.shape[1]}']
    a, b = rows(old), rows(new)
    if a is None or b is None: return [] if a == b else ['only one of them has a number']
    bad = [] if max(abs(a[0] - b[0]), abs(a[1] - b[1])) <= 2 else [f'rows {a} instead of {b}']; p, q = layers(old), layers(new); hexa = lambda l: ' '.join('%02x%02x%02x' % c for c in l)
    if len(p) != len(q): bad.append(f'layers {hexa(p)} instead of {hexa(q)}')
    elif any(max(abs(x - y) for x, y in zip(c, d)) > NEAR for c, d in zip(p, q)): bad.append(f'colours {hexa(p)} instead of {hexa(q)}')
    if max(max(abs(x - y) for x, y in zip(c, cloth)) for c in p) < CONTRAST: bad.append(f'{hexa(p)} hard to read on {hexa([cloth])}')
    return bad


def cloth_colour(torso):
    c, n = np.unique(torso.reshape(-1, torso.shape[-1])[:, :3], axis=0, return_counts=True); return tuple(int(v) for v in c[n.argmax()])


def check(package, folder):
    """{set: what does not fit} for one kit."""
    old = F.game_pictures(package); cs = T.parse_chunks(package); i, name = U.PARTS['torso']; f = Path(folder) / 'torso.png'
    cloth = cloth_colour(F.rgba(f) if f.is_file() else U.picture(T.decode_chunk(package, cs[i])[0], cs[i], name)); out = {}
    for s in F.digit_sets(folder):
        if s == 'digit_helmet': continue
        for n in range(10):
            f = Path(folder) / f'{s}_{n}.png'
            for w in compare(old[f'{s}_{n}'], F.rgba(f), cloth) if f.is_file() else (): out.setdefault(s, {}).setdefault(w, []).append(n)
    return out


if __name__ == '__main__':
    U.kf.require(len(sys.argv) >= 3, __doc__)
    for kit in sys.argv[3:] or sorted(p.name for p in Path(sys.argv[2]).iterdir()):
        r = check((Path(sys.argv[1]) / f'{kit}.IFF').read_bytes(), Path(sys.argv[2]) / kit)
        print(kit, '; '.join(f"{s[6:]} {w} ({''.join(map(str, n))})" for s, d in r.items() for w, n in d.items()) or 'fits')
