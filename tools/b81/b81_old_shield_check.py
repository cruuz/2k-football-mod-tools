#!/usr/bin/env python3
"""Is the NFL shield of before 2008 still on a finished disc, outside the places that keep it?

    python3 tools/b81/b81_old_shield_check.py DISC [--workers 4]

``b81_old_shields.json`` holds the checksum of each of the 649 retail pictures that carry the old shield. They may stay
in the kits of old seasons (the shield changed in 2008; a kit goes by the year of its game) and in the
Anniversary games of the seasons up to 2007; anywhere else is a find. Exit 1 on any find. Read only.
It knows the retail pictures only: a new picture somebody draws with an old shield is not seen.
"""
import argparse
import collections
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
KNOWN = json.loads(Path(__file__).with_name("b81_old_shields.json").read_text())
SHAPES = {tuple(v) for v in KNOWN["pictures"].values()}


@lru_cache(None)
def _back(w, h):
    import numpy as np
    from mod_editor.core import nfl2k5_shield_everywhere as shield
    o = shield.order(w, h)
    out = np.empty_like(o)
    out[o] = np.arange(w * h)
    return out


def _dxt1(raw, w, h):
    import numpy as np
    b = np.frombuffer(raw, np.uint8, w * h // 2).reshape(-1, 8).astype(np.int32)
    c = [b[:, 0] | b[:, 1] << 8, b[:, 2] | b[:, 3] << 8]
    e = [np.stack([(v >> 11) * 255 // 31, (v >> 5 & 63) * 255 // 63, (v & 31) * 255 // 31], -1) for v in c]
    four = (c[0] > c[1])[:, None]
    p = np.stack([e[0], e[1], np.where(four, (2 * e[0] + e[1]) // 3, (e[0] + e[1]) // 2),
                  np.where(four, (e[0] + 2 * e[1]) // 3, 0)], 1)
    ix = b[:, 4] | b[:, 5] << 8 | b[:, 6] << 16 | b[:, 7].astype(np.int64) << 24
    k = (ix[:, None] >> (2 * np.arange(16))) & 3
    o = p[np.arange(len(b))[:, None], k].astype(np.uint8).reshape(h // 4, w // 4, 4, 4, 3)
    return o.transpose(0, 2, 1, 3, 4).reshape(h, w, 3)


def pictures(body, system):
    """The checksum of every picture of a known size and format in one resource."""
    import numpy as np
    from mod_editor.core import nfl2k5_shield_everywhere as shield
    for fmt, w, h, at, colours in set(shield.headers(body, system)):
        if (fmt, w, h) not in SHAPES:
            continue
        if fmt == shield.P8:
            if at + w * h > len(body) or colours + 1024 > len(body):
                continue
            palette = np.frombuffer(body, np.uint8, 1024, colours).reshape(256, 4)[:, [2, 1, 0]]
            rgb = palette[np.frombuffer(body, np.uint8, w * h, at)[_back(w, h)]]
        elif at + w * h // 2 <= len(body):
            rgb = _dxt1(body[at:at + w * h // 2], w, h)
        else:
            continue
        yield hashlib.sha1(rgb.tobytes() + bytes([w & 255])).hexdigest()[:16]


def look(task):
    """[(file, resource, picture)] of a few files, and the files that could not be read."""
    from mod_editor.core import nfl2k5_music_archive as A, nfl2k5_shield_everywhere as shield
    image, indices = task
    out, broken = [], []
    with A.Disc(image, descriptors=()) as disc:
        for i in indices:
            entry = disc.archive_entries[i]
            data = disc.read_entry_range(entry, 0, entry.size)
            for n, (start, end) in enumerate(shield.chunks(data)):
                span = data[start:end]
                try:
                    body = shield._body(span)
                except Exception as error:  # noqa: BLE001 - said below, never skipped in silence
                    broken.append((entry.name_id, n, str(error)[:60]))
                    continue
                system = min(shield.WRAPPER.unpack_from(span)[2], len(body))
                out += [(entry.name_id, n, s) for s in pictures(body, system) if s in KNOWN["pictures"]]
    return out, broken


def places():
    """{file: why it may keep the old shield} and {file: name}."""
    import zlib
    name = lambda text: zlib.crc32(text.upper().encode("utf-16le")) & 0xFFFFFFFF
    names = {name(f"{c:02d}{s}{n}.IFF"): f"{c:02d}{s}{n}" for c in range(100) for s in "HA" for n in range(16)}
    keep = {i: "kit of an old season" for i, k in names.items() if k not in KNOWN["kits_of_today"]}
    for prefix, count in (("s", 60), ("a", 51), ("h", 60)):
        for n in range(count):
            for t in "dan":
                for w in "drs":
                    names[name(f"{prefix}{n:02d}{t}{w}.iff")] = f"{prefix}{n:02d}{t}{w}"
                    if prefix == "a" and n in KNOWN["games_up_to_2007"]:
                        keep[name(f"a{n:02d}{t}{w}.iff")] = "Anniversary game of a season up to 2007"
    return keep, names


def check(image, workers=4):
    from mod_editor.core import nfl2k5_music_archive as A
    with A.Disc(image, descriptors=()) as disc:
        count = len(disc.archive_entries)
    tasks = [(str(image), list(range(i, min(count, i + 24)))) for i in range(0, count, 24)]
    keep, names = places()
    finds, kept, broken = collections.defaultdict(set), collections.Counter(), []
    with ProcessPoolExecutor(workers) as pool:
        for found, bad in pool.map(look, tasks):
            broken += bad
            for file, n, s in found:
                if file in keep:
                    kept[keep[file]] += 1
                else:
                    finds[names.get(file, f"0x{file:08x}")].add((n, s))
    return dict(files=count, finds={k: sorted(v) for k, v in sorted(finds.items())}, kept=dict(kept), not_readable=broken)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("disc", type=Path)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    r = check(a.disc, a.workers)
    print(f"{r['files']} files; kept on purpose: {r['kept']}; not readable: {len(r['not_readable'])} {r['not_readable'][:5]}")
    for name, rows in r["finds"].items():
        print("OLD SHIELD", name, ", ".join(f"resource {n} picture {s}" for n, s in rows))
    print("clean" if not r["finds"] else f"{len(r['finds'])} files still show the old shield")
    return 1 if r["finds"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
