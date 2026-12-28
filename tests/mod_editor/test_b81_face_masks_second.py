"""tools/b81/b81_face_masks_by_photo_second_20261224.json: the second reader's face masks, same rows as the first photo list."""
import json
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / "tools/b81"
FIRST = TOOL / "b81_face_masks_by_photo_20261224.json"
SECOND = TOOL / "b81_face_masks_by_photo_second_20261224.json"


def men(path):
    return json.loads(path.read_text(encoding="utf-8"))["men"]


def key(man):
    return (man["first"], man["last"], *man["born"])


class SecondPhotoListTests(unittest.TestCase):
    def test_each_man_once_with_a_modern_mask_a_dated_photo_and_a_certainty(self):
        rows = men(SECOND)
        self.assertEqual(len(rows), len({key(m) for m in rows}))
        for m in rows:
            self.assertTrue(12 <= m["mask"] <= 26 and m["visor"] in ("none", "clear", "dark") and m["date"] >= "2025", m)
            self.assertTrue(m["photo"].startswith("http") and isinstance(m["sure"], bool), m)

    def test_a_correction_is_sure_seen_in_2026_and_says_why(self):
        fixes = [m for m in men(SECOND) if "why" in m and not m["why"].startswith("Schutt F7")]
        self.assertTrue(fixes)
        for m in fixes:
            self.assertTrue(m["why"] and m["sure"] and m["date"] >= "2026-08", m)

    def test_bent_eye_guards_on_a_schutt_f7_are_always_18(self):
        rows = [m for m in men(SECOND) if m.get("why", "").startswith("Schutt F7")]     # one value for all, no new reading
        self.assertEqual((len(rows), {m["mask"] for m in rows}), (26, {18}))

    def test_the_two_lists_never_disagree_without_a_why(self):
        first = {key(m): m for m in men(FIRST)}
        for m in men(SECOND):
            other = first.get(key(m))
            if other and "why" not in m:
                self.assertEqual(m["mask"], other["mask"], m)


if __name__ == "__main__":
    unittest.main()
