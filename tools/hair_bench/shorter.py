"""Long wavy hair under the helmet a sixth shorter, near and far, so the name on the jersey stays readable

usage: shorter.py MESHES.npz OUT.npz       every card keeps its root and its texture, only the free end moves up"""
import sys
from collections import defaultdict

import numpy as np

KEEP = .84


def shorter(mesh, keep=KEEP):
    pos, tri, nor, uv = (np.asarray(a) for a in mesh)
    link = list(range(len(pos)))

    def root(a):
        while link[a] != a:
            link[a] = link[link[a]]; a = link[a]
        return a
    for a, b, c in tri:
        link[root(a)] = root(b); link[root(b)] = root(c)
    cards = defaultdict(list)
    for i in range(len(pos)):
        cards[root(i)].append(i)
    out, bent = pos.astype(float).copy(), nor.astype(float).copy()
    for card in cards.values():
        assert len(card) % 2 == 0 and card == list(range(card[0], card[0] + len(card)))
        for side in (0, 1):
            k = np.array(card[side::2])
            run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pos[k], axis=0), axis=1))])
            at = run * keep if pos[k][0, 1] > pos[k][-1, 1] else run[-1] - (run[-1] - run) * keep
            out[k] = np.stack([np.interp(at, run, pos[k][:, c]) for c in range(3)], 1)
            bent[k] = np.stack([np.interp(at, run, nor[k][:, c]) for c in range(3)], 1)
    bent /= np.linalg.norm(bent, axis=1, keepdims=True)
    return out.astype(pos.dtype), tri, bent.astype(nor.dtype), uv


if __name__ == "__main__":
    z = np.load(sys.argv[1]); new = {}
    for name in ("lawrence_on", "lawrence_far"):
        old = [z[f"{name}_{i}"] for i in range(4)]
        for i, a in enumerate(shorter(old)):
            new[f"{name}_{i}"] = a
        print(name, len(old[0]), "points, lowest", round(float(old[0][:, 1].min()), 1), "->", round(float(new[f"{name}_0"][:, 1].min()), 1))
    np.savez_compressed(sys.argv[2], **new)
