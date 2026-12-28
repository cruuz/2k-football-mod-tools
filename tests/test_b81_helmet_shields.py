"""Helmets of today carry the current NFL shield (2008 and later); the old one stays on historic kits only.

The second part reads a finished disc: B81_DISC=/path/to/disc.iso python3 -m pytest tests/test_b81_helmet_shields.py"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import unittest
import zlib

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
TABLE = json.loads((ROOT / "tests/fixtures/helmet_shields/table.json").read_text())
CELLS = np.asarray(Image.open(ROOT / "tests/fixtures/helmet_shields/cells.png").convert("RGBA")).astype(float)
SHAPES = ("00", "02")
CLUBS = [f"{n:02d}" for n in range(31)] + ["37"]


def distance(picture, shape, which):
    """Mean colour distance to the small shield on the back, at the best of its four places."""
    best = 999.0
    for name, (cx, cy, x, y) in TABLE["cells"].items():
        if not name.startswith(f"{shape}/{which}/"):
            continue
        cell = CELLS[cy:cy + 16, cx:cx + 16]
        mask = cell[..., 3] > 128
        part = picture[y:y + 16, x:x + 16, :3].astype(float)
        best = min(best, float(np.abs(part[mask[:part.shape[0], :part.shape[1]]] - cell[mask][:, :3]).mean()))
    return best


class Document(unittest.TestCase):
    def test_every_home_and_road_kit_of_today_is_in_the_table(self):
        for club in CLUBS:
            if club == "37" and "37H0" not in TABLE["kits"]:
                continue
            for side in "HA":
                row = TABLE["kits"][f"{club}{side}0"]
                self.assertEqual("today", row["era"])
                self.assertTrue(all(row.get(s) for s in SHAPES))

    def test_the_packed_helmets_are_the_checked_ones(self):
        kits = json.loads((ROOT / "data/nfl2k5_uniform_art_2026.json").read_text())["kits"]
        wrong = [f"{kit}/{shape}" for kit, row in TABLE["kits"].items() if row["era"] == "today" for shape in SHAPES
                 if kits.get(kit, {}).get(f"helmet_helmet{shape}", {}).get("after") != row[shape]]
        self.assertEqual([], wrong, "helmets of today that are not packed as checked")

    def test_the_comparison_tells_the_two_shields_apart(self):
        for shape in SHAPES:
            for which, other in (("old", "new"), ("new", "old")):
                cx, cy, x, y = TABLE["cells"][f"{shape}/{which}/std"]
                picture = np.zeros((256, 256, 4))
                cell = CELLS[cy:cy + 16, cx:cx + 16]
                picture[y:y + 16, x:x + 16] = cell
                self.assertLess(distance(picture, shape, which), 1)
                self.assertGreater(distance(picture, shape, other), 14)


@unittest.skipUnless(os.environ.get("B81_DISC"), "needs a finished disc in B81_DISC")
class Disc(unittest.TestCase):
    def test_no_helmet_of_today_on_the_disc_carries_the_old_shield(self):
        from mod_editor.core import nfl2k5_music_archive as archive, nfl2k5_uniform_art_2026 as art
        old, missing = [], []
        with archive.Disc(os.environ["B81_DISC"], descriptors=()) as disc:
            entries = {e.name_id: e for e in disc.archive_entries}
            for kit, row in TABLE["kits"].items():
                if row["era"] != "today":
                    continue
                entry = entries[zlib.crc32((kit + ".IFF").encode("utf-16le")) & 0xFFFFFFFF]
                package = disc.read_entry_range(entry, 0, entry.size)
                chunks = art.T.parse_chunks(package, allow_trailing=True)
                for shape in SHAPES:
                    chunk = chunks[11 if shape == "00" else 12]
                    picture = np.asarray(art.picture(art.T.decode_chunk(package, chunk)[0], chunk, f"helmet{shape}"))
                    if hashlib.sha256(picture.astype("uint8").tobytes()).hexdigest() == row[shape]:
                        continue      # the checked picture itself; the created teams wear the shield large, not in the four places
                    was, now = distance(picture, shape, "old"), distance(picture, shape, "new")
                    (old if was < now and was < 20 else missing if now >= 20 else []).append(f"{kit}/{shape}")
        self.assertEqual([], old, "old shield")
        self.assertEqual([], missing, "no shield found")


if __name__ == "__main__":
    unittest.main()
