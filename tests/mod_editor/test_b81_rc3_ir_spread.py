"""b81 RC fixes review (Gemini 12/10, the f7ac2dd90 section): the opening-day IR spread's 4-week stay.

DEFAULT_WEEKS_SPREAD holds 4, but no calf, elbow, hand, thumb, wrist or finger type is always Out at 4 weeks (their
Out thresholds are 5 or 7), so ``injury_type('calf', 4, key=...)`` fell through to the first always-Out type of the
table, "pulled lower back muscle": another body part. (14, 22) "broken hand" in the hand families is never always Out,
so it could never be picked. The fix mirrors the real-injury path (opening_ir_injury lengthens a real absence shorter
than every type of the finding): the spread's stay is lengthened to the first week one of the body part's own types is
Out (part_out_weeks), and a known body part never takes another part's type.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_roster_refresh as refresh  # noqa: E402

PARTS = {"calf": 19, "elbow": 13, "hand": 14, "thumb": 14, "finger": 14, "wrist": 12}
KEY = "00-0000001"
BY_PAIR = {row[:2]: row for row in refresh.INJURY_TYPES}


class ShortSpreadStay(unittest.TestCase):
    def test_the_reviews_reproduction_is_not_another_body_part(self):
        self.assertNotEqual(refresh.injury_type("calf", 4, key=KEY), (8, 12, "pulled lower back muscle"))

    def test_no_known_body_part_takes_another_parts_type_at_any_spread_stay(self):
        for part, group in PARTS.items():
            for weeks in sorted(set(refresh.DEFAULT_WEEKS_SPREAD)):
                choice = refresh.injury_type(part, refresh.part_out_weeks(part, weeks), key=KEY)
                with self.subTest(part=part, weeks=weeks):
                    self.assertEqual(choice[0], group, choice)

    def test_the_writer_lengthens_a_4_week_stay_to_the_parts_first_out_week(self):
        key = next(k for k in (f"00-{n:07d}" for n in range(10000)) if refresh.ir_stay(k, refresh.IR_DEFAULT_WEEKS) == 4)
        with mock.patch.object(refresh, "_REAL_INJURIES", {}):
            for part, group in PARTS.items():
                weeks, choice, real = refresh.opening_ir_injury({"gsis_id": key, "ir_injury": part}, key)
                with self.subTest(part=part):
                    self.assertIsNone(real)
                    self.assertEqual(choice[0], group, choice)
                    out_from, career = BY_PAIR[choice[:2]][4:6]
                    self.assertIsNotNone(out_from)
                    self.assertGreaterEqual(weeks, out_from)
                    self.assertEqual(weeks, refresh.part_out_weeks(part, 4))
                    self.assertTrue(career is None or weeks <= career)

    def test_a_stay_already_out_keeps_its_weeks_and_an_unknown_part_keeps_the_spread(self):
        self.assertEqual(refresh.part_out_weeks("knee", 4), 4)
        self.assertEqual(refresh.part_out_weeks(None, 4), 4)
        self.assertEqual(refresh.part_out_weeks("calf", 8), 8)

    def test_every_family_entry_can_be_picked(self):
        for part, family in refresh.BODY_PART_FAMILIES.items():
            for pair in family:
                with self.subTest(part=part, pair=pair):
                    self.assertIsNotNone(BY_PAIR[pair][4], f"{BY_PAIR[pair][2]} is never always Out")


if __name__ == "__main__":
    unittest.main()
