"""The Super Bowl marks as members of the disc's club logos: data/nfl2k5_super_bowl_logos -> data/nfl2k5_season_marks.bin and .json.

LXI is the league's own logo file, LXII to LXX are our approved designs, SB (no number) stands for every later year. 256 x 256,
whole numbers in the encoder, so every machine writes the same bytes from the same pillow."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import zlib

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
_spec = importlib.util.spec_from_file_location("moments_pictures", ROOT / "tools/moments_look/pictures.py")
encoder = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(encoder)
YEARS = "LXI LXII LXIII LXIV LXV LXVI LXVII LXVIII LXIX LXX".split()

if __name__ == "__main__":
    members, raw = {}, bytearray()
    for name, file in [*((f"logo_{y}_0", y) for y in YEARS), ("logo_SB_0", "SUPER_BOWL")]:
        im = Image.open(ROOT / f"data/nfl2k5_super_bowl_logos/super_bowl/{file}.png").convert("RGBA")
        im = im.crop(im.getbbox())
        k = 252 / max(im.size)
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
        card = Image.new("RGBA", (256, 256))
        card.paste(im, ((256 - im.width) // 2, (256 - im.height) // 2))
        blocks = encoder.dxt5(np.asarray(card))
        packed = zlib.compress(blocks, 9)
        members[name] = dict(offset=len(raw), size=len(packed), sha256=hashlib.sha256(blocks).hexdigest())
        raw += packed
    (ROOT / "data/nfl2k5_season_marks.bin").write_bytes(raw)
    (ROOT / "data/nfl2k5_season_marks.json").write_text(json.dumps(dict(schema="nfl2k5-season-marks/1", members=members), indent=1) + "\n", encoding="utf-8", newline="\n")
    print(len(members), "marks,", len(raw), "bytes")
