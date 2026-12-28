#!/usr/bin/env python3
"""Author's step of nfl2k5_sharp_helmets: the drawn helmets become the pictures and pins.json in data/nfl2k5_sharp_helmets.

  helmets.py DRAWN OLD RETAIL ART    DRAWN: <club><H or A><set>.png, 1024 square, the whole helmet on clear ground (tools/b81_art/bljob.py, view
                                     helm_card); a name ending in r is Washington with its other name. OLD: files with the slots of a finished disc
                                     (index, name, length, bytes); RETAIL: the original's folder vc_53450030, for the r pictures.
                                     ART: the project's own cards <club><H or A><set>.png and .._128.png, which a newer disc may carry already."""
import hashlib, io, json, struct, sys
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_historic_styles as hs, nfl2k5_menu_helmet_w2026 as slots, nfl2k5_sharp_helmets as sharp

CUT = sharp.CUT                                 # from this row on the file is empty: the build takes the end of the helmet and the bar from the disc
FULL = 1.2                                      # colour strength of the cards since beta 80 (tools/b77/u1_cards.py)


def saturate(a):
    grey = (a[..., :3] @ np.array([.299, .587, .114]))[..., None]
    return np.concatenate([np.clip(grey + (a[..., :3] - grey) * FULL, 0, 255), a[..., 3:]], -1)


def reduce(a, k):
    n = a.shape[0] // k
    q = np.concatenate([a[..., :3] * a[..., 3:], a[..., 3:]], 2).reshape(n, k, n, k, 4).mean((1, 3))
    q[..., :3] /= np.maximum(q[..., 3:], 1e-6)
    return q


def colours(a, most=192):
    """`most` colours, the other 64 are for the disc's bar: 36 for the soft edge, the rest for the helmet, the remainder passed on to the neighbours"""
    from scipy.cluster.vq import kmeans2, vq
    alpha = a[..., 3]
    hard, soft, out = alpha >= 250, (alpha > 4) & (alpha < 250), np.zeros_like(a)

    def pick(px, n):
        u = np.unique(np.round(px), axis=0)
        return u if len(u) <= n else np.round(kmeans2(px, n, iter=14, minit="++", seed=1)[0]).clip(0, 255)
    ps = pick(a[soft], 36)
    pr = pick(a[hard][:, :3], most - 1 - len(ps))
    out[soft] = ps[vq(a[soft], ps)[0]]
    e = np.zeros((a.shape[0] + 2, a.shape[1] + 3, 3))
    for y, x in zip(*np.nonzero(hard)):
        v = a[y, x, :3] + e[y, x + 1] * .8
        c = pr[((pr - v) ** 2).sum(1).argmin()]
        out[y, x] = *c, 255
        r = np.clip(v - c, -12, 12)
        e[y, x + 2] += r * 7 / 16; e[y + 1, x] += r * 3 / 16; e[y + 1, x + 1] += r * 5 / 16; e[y + 1, x + 2] += r / 16
    return out.astype(np.uint8)


def write(rgba, path):
    u, number = np.unique(rgba.reshape(-1, 4), axis=0, return_inverse=True)
    assert len(u) <= 256, (path.name, len(u))
    image = Image.fromarray(number.reshape(rgba.shape[:2]).astype(np.uint8), "P")
    image.putpalette(u[:, :3].astype(np.uint8).tobytes())
    data = io.BytesIO()
    image.save(data, "PNG", optimize=True, transparency=u[:, 3].astype(np.uint8).tobytes())
    path.write_bytes(data.getvalue())
    return hashlib.sha256(data.getvalue()).hexdigest()


def dump(files):
    out = {}
    for f in files:
        b, at = Path(f).read_bytes(), 0
        while at < len(b):
            _i, name, size = struct.unpack_from("<III", b, at)
            out[name] = b[at + 12:at + 12 + size]
            at += 12 + size
    return out


def reader(get):
    def card(aggregate, member):
        ids = slots.AGGREGATES[aggregate]
        _n, size, hashes = hs.parse_record(get(ids["record"]))
        i = hashes.index(hs.member_hash(member))
        indices, palette, _ = slots.read_slot(get(ids["cdf"])[i * size:(i + 1) * size])
        return palette[indices].astype(np.uint8)
    return card


def one(job):
    path, name, old, art = job
    a = np.asarray(Image.open(path).convert("RGBA")).astype(float)
    assert a.shape == (1024, 1024, 4), path
    big = reduce(saturate(a), 4)
    rows = []
    for aggregate, size in (("logos", 256), ("logos128", 128)):
        o, new = old[aggregate].astype(float), big if size == 256 else reduce(big, 2)
        cut = CUT * size // 256
        new[cut:] = 0
        file = f"{name}_{size}.png"
        member = name.rstrip("r")
        newer = Path(art) / f"{path.stem}{'' if size == 256 else '_128'}.png"
        was = [o] + ([np.asarray(Image.open(newer).convert("RGBA"))] if newer.is_file() else [])
        rows.append(dict(aggregate=aggregate, member=member, size=size, file=file, sha256=write(colours(new), sharp.ART / file),
                         was=[np.round(sharp.small(w)).astype(np.uint8).tobytes().hex() for w in was]))
    return rows


def main(drawn, olds, retail, art):
    from concurrent.futures import ProcessPoolExecutor
    data, jobs = dump(olds), []
    disc = reader(data.__getitem__)
    with sharp._archive(retail) as archive:
        e = {x.name_id: x for x in archive.entries}
        keep = {i: archive.read(e[i].virtual_offset, e[i].size) for k in ("logos", "logos128") for i in slots.AGGREGATES[k].values()}
    first = reader(keep.__getitem__)
    from mod_editor.core import nfl2k5_keep_redskins_cards as redskins
    for path in sorted(Path(drawn).glob("[0-9][0-9][HA]*.png")):
        kit, other = path.stem.rstrip("r"), path.stem.endswith("r")
        name = f"helm_{kit[2].lower()}{kit[:2]}_{kit[3:]}"
        old = {k: (first if other else disc)(k, name) for k in ("logos", "logos128")}
        if other and kit[3:] == "9":
            old = {k: np.asarray(redskins.black_helmet(v, faces_right=kit[2] == "A")).clip(0, 255).astype(np.uint8) for k, v in old.items()}
        jobs.append((path, name + "r" * other, old, art))
    sharp.ART.mkdir(exist_ok=True)
    with ProcessPoolExecutor(2) as pool:
        rows = [row for part in pool.map(one, jobs) for row in part]
    (sharp.ART / "pins.json").write_text(json.dumps(dict(schema=sharp.SCHEMA, cards=rows), indent=1) + "\n")
    print(len(jobs), "helmets", len(rows), "pictures", sum((sharp.ART / r["file"]).stat().st_size for r in rows), "bytes")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2].split(","), sys.argv[3], sys.argv[4])
