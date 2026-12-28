"""python3 pictures.py PHOTO_CARDS LOGO_CARDS: PNG cards -> data/nfl2k5_moments_pictures.bin and .json (compressed blocks, deflated).

Photos: NN.png 1024 x 512 (NN = the moment's number from 1), a 16:9 picture stored twice as wide as high. Logos: NN.png 128 x 128 with
transparency, NN = place in data/nfl2k5_moments_logos.json. Whole numbers only, so every machine writes the same bytes."""
import hashlib
import json
import sys
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_moments_look as look  # noqa: E402
from mod_editor.core import nfl2k5_player_heads as heads  # noqa: E402


def dxt1(rgb):
    """The square encoder, on square pieces side by side."""
    h, w = rgb.shape[:2]
    parts = [np.frombuffer(heads.dxt1_encode(rgb[:, x:x + h]), np.uint8).reshape(h // 4, h // 4, 8) for x in range(0, w, h)]
    return np.concatenate(parts, 1).tobytes()


def dxt5(rgba):
    n = rgba.shape[0] // 4
    rgb, a = rgba[..., :3].astype(np.int64), rgba[..., 3].astype(np.int64)
    known = a > 0                                                   # colour runs on under the clear part, so no dark fringe
    for _ in range(8):
        total, count = np.zeros_like(rgb), np.zeros_like(a)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            total += np.roll(rgb * known[..., None], (dy, dx), (0, 1))
            count += np.roll(known, (dy, dx), (0, 1))
        new = ~known & (count > 0)
        rgb[new] = total[new] // count[new][:, None]
        known = known | new
    colour = np.frombuffer(heads.dxt1_encode(rgb.astype(np.uint8)), np.uint8).reshape(-1, 8)
    px = a.reshape(n, 4, n, 4).swapaxes(1, 2).reshape(-1, 16)
    hi, lo = px.max(1), px.min(1)
    steps = np.stack([hi, lo] + [((7 - i) * hi + i * lo) // 7 for i in range(1, 7)], 1)
    index = np.abs(px[:, :, None] - steps[:, None, :]).argmin(-1).astype(np.uint64)
    bits = np.zeros(len(px), np.uint64)
    for i in range(16):
        bits |= index[:, i] << np.uint64(3 * i)
    alpha = np.empty((len(px), 8), np.uint8)
    alpha[:, 0], alpha[:, 1] = hi, lo
    for i in range(6):
        alpha[:, 2 + i] = (bits >> np.uint64(8 * i)) & np.uint64(255)
    return np.concatenate([alpha, colour], 1).tobytes()


def main(photos, logos):
    members, raw = {}, bytearray()
    count = len(json.loads((ROOT / "data/nfl2k5_moments_logos.json").read_text(encoding="utf-8"))["names"])
    work = [(f"photo_{i:02d}", Path(photos, f"{i:02d}.png")) for i in range(1, 52)] + [(f"logo_{i:02d}", Path(logos, f"{i:02d}.png")) for i in range(count)]
    for name, path in work:
        if not path.is_file():
            print("missing", name)
            continue
        kind = name.split("_")[0]
        image = Image.open(path).convert("RGB" if kind == "photo" else "RGBA")
        assert image.size == look.KINDS[kind][:2], (name, image.size)
        blocks = (dxt1 if kind == "photo" else dxt5)(np.asarray(image))
        packed = zlib.compress(blocks, 9)
        members[name] = dict(offset=len(raw), size=len(packed), sha256=hashlib.sha256(blocks).hexdigest())
        raw += packed
    look.PICTURES.write_bytes(raw)
    look.CATALOG.write_text(json.dumps(dict(schema=look.SCHEMA, members=members), indent=1) + "\n", encoding="utf-8", newline="\n")
    print(len(members), "pictures,", len(raw), "bytes")


if __name__ == "__main__":
    main(*sys.argv[1:])
