"""title_shield_pins.py RETAIL_TITLEPAGE NEW_TITLEPAGE: write data/nfl2k5_title_shield from the painter's finished file.

Ships only the changed pixels and colour slots; refuses any change outside the shield box, the header or a third picture."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from mod_editor.core import nfl2k5_title_shield as T  # noqa: E402

BOXES = {"legalpage": (0, (89, 34, 202, 226)), "title": (526656, (345, 194, 427, 340))}      # left, top, right, bottom


def main(retail, painted):
    a, b = Path(retail).read_bytes(), Path(painted).read_bytes()
    T.require(len(a) == len(b), "the two files differ in size")
    order, rows, rest = T._order(), {}, bytearray(b)
    T.DATA.mkdir(parents=True, exist_ok=True)
    for name, (at, (x0, y0, x1, y1)) in BOXES.items():
        old, new = (np.frombuffer(f[at:at + T.SIZE], np.uint8) for f in (a, b))
        rest[at:at + T.SIZE] = a[at:at + T.SIZE]
        T.require((old[:T.HEAD] == new[:T.HEAD]).all(), f"{name}: the header changed")
        io, jn = (v[T.HEAD:T.HEAD + T.PIXELS] for v in (old, new))
        po, pn = (v[T.HEAD + T.PIXELS:].reshape(256, 4) for v in (old, new))
        moved = io != jn
        T.require(not (jn[moved] == T.KEEP).any(), f"{name}: slot 0 is in use")
        seen = np.zeros(T.PIXELS, bool)
        seen[order[(po[io] != pn[jn]).any(1)]] = True
        seen = seen.reshape(T.SIDE, T.SIDE)
        inside = np.zeros_like(seen)
        inside[y0:y1, x0:x1] = True
        T.require(not (seen & ~inside).any(), f"{name}: pixels outside the shield changed")
        flat = np.zeros(T.PIXELS, np.uint8)
        flat[order[moved]] = jn[moved]
        im = Image.fromarray(flat.reshape(T.SIDE, T.SIDE), "P")
        used = np.zeros((256, 3), np.uint8)
        slots = np.unique(jn[moved])
        used[slots] = pn[slots][:, [2, 1, 0]]
        im.putpalette(used.tobytes())
        im.save(T.DATA / f"{name}.png", transparency=T.KEEP, optimize=True)
        rows[name] = dict(offset=at, old_sha256=T.sha(old.tobytes()), new_sha256=T.sha(new.tobytes()),
                          png_sha256=T.sha((T.DATA / f"{name}.png").read_bytes()), pixels=int(moved.sum()),
                          box=[x0, y0, x1, y1], colours={int(s): pn[s].tolist() for s in np.flatnonzero((po != pn).any(1))})
    T.require(bytes(rest) == a, "something outside the two pictures changed")
    d = dict(schema=T.SCHEMA, archive=T.ARCHIVE, size=len(a), source="the league's own shield artwork, reduced", pictures=rows)
    text = json.dumps(d, indent=1)
    (T.DATA / "pins.json").write_text(text + "\n")
    for name, r in rows.items():
        T.paint(a[r["offset"]:r["offset"] + T.SIZE], name, r)
    print({n: (r["pixels"], len(r["colours"])) for n, r in rows.items()}, "reproduced exactly")


if __name__ == "__main__":
    main(*sys.argv[1:3])
