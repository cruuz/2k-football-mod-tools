"""b81 prospect heads: the label word of every bank face (tone, build, beard, hair, age, colour)."""
from __future__ import annotations

import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_rookie_faces as rf  # noqa: E402


class ProspectLooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = rf.load_bank()
        cls.first, raw = rf.look_table(cls.bank)
        cls.words = struct.unpack(f"<{len(raw) // 2}H", raw)

    def test_fields_do_not_overlap_and_fill_the_word(self):
        seen = 0
        for at, bits, names in rf.LOOK_FIELDS.values():
            mask = ((1 << bits) - 1) << at
            self.assertFalse(seen & mask)
            self.assertLessEqual(len(names), 1 << bits)
            seen |= mask
        self.assertEqual(seen, 0xFFFF)

    def test_one_word_per_drawn_face_with_the_banks_tone_and_build(self):
        self.assertEqual(self.first, min(rf.bank_ids(self.bank)))
        self.assertEqual(len(self.words), len(rf.bank_ids(self.bank)))
        faces = [f for f in self.bank["faces"] if f.get("id") is not None]
        self.assertGreater(len(faces), 4000)
        for f in faces:
            look = rf.unpack_look(self.words[f["id"] - self.first])
            self.assertEqual((look["tone"], look["build"]), (f["tone"], f["build"]), f["face"])

    def test_faces_with_hanging_hair_are_never_labelled_short_or_bald(self):
        short = {0, 1, 2, 14}
        wrong = [f["face"] for f in self.bank["faces"] if f.get("id") is not None and f["hanging"]
                 and rf.unpack_look(self.words[f["id"] - self.first])["hair"] in short]
        self.assertEqual(wrong, [])

    def test_a_table_for_another_bank_or_a_bad_word_is_refused(self):
        doc = json.loads(rf.LOOKS_JSON.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "looks.json"
            for change in ({"first": doc["first"] + 1}, {"looks": doc["looks"][:-1]}, {"looks": [7] + doc["looks"][1:]}):
                path.write_text(json.dumps({**doc, **change}), encoding="utf-8")
                with self.assertRaises(ValueError):
                    rf.look_table(self.bank, path)


if __name__ == "__main__":
    unittest.main()
