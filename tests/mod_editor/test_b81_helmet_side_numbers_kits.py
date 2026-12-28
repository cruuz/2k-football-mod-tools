"""b81 helmet-sides: the Chargers' home and road kits take helmet-number route 5; no other kit changes route.
b81 art2 (HS3): every 2026 Chargers kit takes it (home, road, the gold-pants combinations, Charger Power, Super Chargers).

The disc checks run on private images named by the environment: a finished disc alone, or as a pair with NFL2K5_B81_BASE_DISC (a standard build
before this change) and NFL2K5_B81_HELMET_SIDES_DISC (the same disc after ``nfl2k5_modpack.py edit-helmet-sides``).
"""
from __future__ import annotations

import os
import re
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from mod_editor.core import nfl2k5_helmet_side_numbers as sides  # noqa: E402

BASE = os.environ.get("NFL2K5_B81_BASE_DISC", "")
STAGED = os.environ.get("NFL2K5_B81_HELMET_SIDES_DISC", "")
KIT_NAME = re.compile(r"^([0-9]{2})([HA])([0-9]{1,2})\.IFF$", re.I)


def all_routes(path: str) -> dict[str, int]:
    """Every kit package's helmet-number route (Unif body +0x3C)."""
    from mod_editor.core import nfl2k5_bump_texture_writer as bump
    out = {}
    with bump._Image.open(Path(path), writable=False) as image:
        index = bump._parsed_index(image)
        for entry in index.entries:
            name = bump.logical_name_for(entry.name_id) or ""
            m = KIT_NAME.match(name)
            if not m:
                continue
            head = image.read_segments(index.sub_extents(entry, 0, 0x70))
            assert head[:4] == b"Unif" and struct.unpack_from("<I", head, 4)[0] == 80, name
            out[m.group(1) + m.group(2).upper() + str(int(m.group(3)))] = struct.unpack_from("<I", head, 0x5C)[0]
    return out


EIGHT = {"24H0": 2, "24A0": 2, "24H9": 2, "24A9": 2, "24H10": 0, "24A10": 0, "24H11": 2, "24A11": 2}


class ConstantsTests(unittest.TestCase):
    def test_every_2026_chargers_kit_moves_from_its_own_route_to_route_5(self):
        # b81 art2 (HS3): home/road, the gold-pants combinations (route 0 before), Charger Power and Super Chargers
        self.assertEqual(sides.KIT_ROUTE_BEFORE, EIGHT)
        self.assertEqual(sides.KITS, tuple(EIGHT))
        self.assertEqual((sides.ROUTE_BEFORE, sides.ROUTE), (2, 5))
        self.assertEqual(sides.PREVIOUS_KITS, ("24H0", "24A0"))
        self.assertTrue(all(k.startswith("24") for k in sides.KITS))   # no other club wears side numbers in 2026
        self.assertEqual(sides.UNIF_CHUNK_HEADER + sides.UNIF_ROUTE_OFFSET, 0x5C)   # payload +0x0C (accessor 0x8E830)

    def test_kit_states(self):
        from unittest import mock
        cases = [
            (dict(EIGHT), "retail"),
            ({k: 5 for k in EIGHT}, "applied"),
            ({k: (5 if k in ("24H0", "24A0") else v) for k, v in EIGHT.items()}, "previous"),   # the first version
            ({**EIGHT, "24H10": 2}, "foreign"),                                                   # not its route before
            ({**{k: 5 for k in EIGHT}, "24A11": 2}, "foreign"),                                   # half done
        ]
        for routes, want in cases:
            with mock.patch.object(sides, "kit_routes", return_value=routes):
                self.assertEqual(sides.kit_status("x.iso"), want, routes)

    def test_a_missing_or_foreign_image_reads_foreign(self):
        self.assertEqual(sides.image_status(ROOT / "no-such-disc.iso"), "foreign")
        self.assertEqual(sides.kit_status(ROOT / "no-such-disc.iso"), "foreign")


@unittest.skipUnless(STAGED and Path(STAGED).is_file(),
                     "NFL2K5_B81_HELMET_SIDES_DISC (a private image with side numbers) required")
class DiscTests(unittest.TestCase):
    def test_only_the_chargers_kits_hold_route_5(self):
        after = all_routes(STAGED)
        self.assertEqual({k for k, v in after.items() if v == 5}, set(EIGHT))
        self.assertLessEqual(set(after.values()), set(range(6)))

    def test_states(self):
        self.assertEqual(sides.image_status(STAGED), "applied")
        self.assertEqual(sides.kit_routes(STAGED), {k: 5 for k in EIGHT})


@unittest.skipUnless(BASE and STAGED and Path(BASE).is_file() and Path(STAGED).is_file(),
                     "NFL2K5_B81_BASE_DISC (the same build before the side numbers step) required")
class PairTests(unittest.TestCase):
    def test_every_other_kit_keeps_its_route(self):
        # the base is a standard build without side numbers, or one of the first version (24H0/24A0 already on 5)
        before, after = all_routes(BASE), all_routes(STAGED)
        self.assertEqual(set(before), set(after))
        for k, v in EIGHT.items():
            self.assertIn(before[k], (v, 5) if k in sides.PREVIOUS_KITS else (v,), k)
        changed = {k: (before[k], after[k]) for k in before if before[k] != after[k]}
        self.assertEqual(changed, {k: (v, 5) for k, v in EIGHT.items() if before[k] != 5})
        self.assertNotIn(5, {v for k, v in after.items() if k not in sides.KITS})

    def test_the_base_is_from_before_the_step(self):
        self.assertIn((sides.image_status(BASE), sides.kit_status(BASE)), (("retail", "retail"), ("partial", "previous")))


if __name__ == "__main__":
    unittest.main()
