"""b82 numbers: the gap between the two digits of a jersey number comes from data/nfl2k5_number_gaps.json, a club at a time.

A missing or damaged file is an error that stops the build, never another gap in silence. No game file needed."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_REPO_ROOT / "tools"), str(_REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mod_editor.core import nfl2k5_number_kerning as nk  # noqa: E402
from mod_editor.core import nfl2k5_uniform_art_2026 as uniforms  # noqa: E402
from mod_editor.core import nfl2k5_uniform_slots as slots  # noqa: E402

DEFAULT, CLUBS = 0.03, {"28": 0.071}                   # every Titans kit as measured; a kit without a value of its own gets the default
# This season's jerseys, as measured on this season's photos (at least four front views a club). Kits with other digits (old jerseys) aren't
# measured and keep the default; so do the Chargers, whose slanted digits really stand that close.
MEASURED = {"ARI": 0.07, "ATL": 0.095, "BAL": 0.105, "BUF": 0.065, "CAR": 0.085, "CHI": 0.06, "CIN": 0.075, "DAL": 0.055, "DEN": 0.07,
            "DET": 0.065, "GB": 0.08, "IND": 0.065, "JAX": 0.12, "KC": 0.07, "MIA": 0.07, "MIN": 0.115, "NE": 0.055, "NO": 0.06,
            "NYG": 0.075, "NYJ": 0.075, "LV": 0.12, "PHI": 0.08, "PIT": 0.1, "LAR": 0.075, "SF": 0.05, "SEA": 0.07, "TB": 0.065,
            "WAS": 0.065, "CLE": 0.065, "HOU": 0.085}


class NumberGaps(unittest.TestCase):
    def file(self, text):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "gaps.json"; path.write_text(text, encoding="utf-8")
        return path

    def test_the_released_values(self):
        default, clubs, own = nk.number_gaps()
        self.assertEqual((default, clubs), (DEFAULT, CLUBS))
        kits = uniforms.document()["kits"]
        self.assertGreater(len(kits), 600)
        for kit in kits:
            self.assertEqual(nk.gap_of(kit), MEASURED[slots.FRANCHISES[kit[:2]]] if kit in own else CLUBS.get(kit[:2], DEFAULT), kit)
        self.assertTrue({code + side + "0" for code, club in slots.FRANCHISES.items() if club in MEASURED for side in "HA"} <= set(own) <= set(kits))
        self.assertTrue(set(CLUBS) <= {kit[:2] for kit in kits})            # no value for a club that isn't there

    def test_every_value_is_at_the_club_it_names(self):
        """a kit's first two characters are its club's code, and not all of them are in the clubs' order: the Texans are 37, and 31 is the NFL's
        all-star team. So every row names its club, as the build's own list (nfl2k5_uniform_slots.FRANCHISES) has it, and no club is left out."""
        data = json.loads(nk.GAPS_FILE.read_text(encoding="utf-8")); rows = {**data["clubs"], **data["kits"]}
        self.assertEqual({key: (row["club"], slots.FRANCHISES.get(key[:2])) for key, row in rows.items() if row["club"] != slots.FRANCHISES.get(key[:2])}, {})
        self.assertEqual({slots.FRANCHISES[key[:2]] for key in rows}, set(slots.FRANCHISES.values()) - {"LAC"})

    def test_a_single_kit_can_have_its_own(self):
        good = json.loads(nk.GAPS_FILE.read_text(encoding="utf-8")); good["kits"]["28A14"] = {"club": "Oilers", "gap": 0.02}
        keep = nk.GAPS_FILE; self.addCleanup(nk.number_gaps.cache_clear); self.addCleanup(setattr, nk, "GAPS_FILE", keep)
        nk.GAPS_FILE = self.file(json.dumps(good)); nk.number_gaps.cache_clear()
        self.assertEqual([nk.gap_of(k) for k in ("28A14", "28A1", "28H0", "13H0", "13H1")], [0.02, 0.071, 0.071, 0.07, DEFAULT])

    def test_a_missing_file_stops(self):
        with tempfile.TemporaryDirectory() as folder, self.assertRaisesRegex(ValueError, "jersey number gaps.*can't be read"):
            nk.number_gaps(Path(folder) / "gaps.json")

    def test_a_damaged_file_stops(self):
        good = json.loads(nk.GAPS_FILE.read_text(encoding="utf-8"))
        self.assertEqual(nk.number_gaps(self.file(json.dumps(good))), nk.number_gaps())
        for text in ("", "{", json.dumps(good)[:-5]):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "can't be read"):
                nk.number_gaps(self.file(text))
        row = {"club": "Titans", "gap": 0.071}
        for change in ({"schema": "other"}, {"default": None}, {"default": "0.03"}, {"default": -0.01}, {"default": 0.3}, {"default": True}, {"more": 1},
                       {"clubs": []}, {"clubs": {"28": 0.071}}, {"clubs": {"28H0": row}}, {"clubs": {"T8": row}}, {"clubs": {"28": {"gap": 0.071}}},
                       {"clubs": {"28": {**row, "gap": 0.71}}}, {"clubs": {"28": {**row, "gap": float("nan")}}},
                       {"kits": []}, {"kits": {"28": row}}, {"kits": {"28X0": row}}, {"kits": {"28H0": 0.071}}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "are damaged"):
                nk.number_gaps(self.file(json.dumps({**good, **change})))
        for gone in good:
            with self.subTest(gone=gone), self.assertRaisesRegex(ValueError, "are damaged"):
                nk.number_gaps(self.file(json.dumps({k: v for k, v in good.items() if k != gone})))
        with self.assertRaisesRegex(ValueError, "are damaged"):
            nk.number_gaps(self.file("[]"))

    def test_the_build_asks_the_file(self):
        """The error reaches whoever builds: the finished uniforms ask for every kit's gap before a picture is written."""
        keep = nk.GAPS_FILE; self.addCleanup(nk.number_gaps.cache_clear); self.addCleanup(setattr, nk, "GAPS_FILE", keep)
        nk.GAPS_FILE = keep.with_name("nfl2k5_number_gaps_not_there.json"); nk.number_gaps.cache_clear()
        for ask in (lambda: nk.gap_of("28H0"), lambda: nk.gap_of("15H0"), lambda: nk.fields_from_boxes({d: (10, 40, 1, 63) for d in range(10)}, 64, "jersey")):
            with self.assertRaisesRegex(ValueError, "can't be read"):
                ask()


if __name__ == "__main__":
    unittest.main()
