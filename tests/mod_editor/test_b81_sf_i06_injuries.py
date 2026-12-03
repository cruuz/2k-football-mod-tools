"""b81 stream-franchise I06: opening-day injured reserve players get a real injury diagnosis.

Noah's 12/2 stream (Injuries screen, 20-53s): Malik Willis, De'Von Achane and every other opening-day IR player showed
Injury "Being looked at by the training staff", a blank Duration and Status "Healthy". Three retail checks explain it:
+0x20 bit 30 (diagnosed) was clear, and +0x28 bits 0..9 held (0,0) because the roster refresh only matched full 2K5
diagnosis names while nflverse's ``ir_injury`` is a body part. These tests fail before the fix.
"""
from __future__ import annotations

import unittest

from mod_editor.core import nfl2k5_roster_refresh as refresh


class LongInjuryWordsTests(unittest.TestCase):
    def test_diagnosed_bit_is_set_with_the_injured_bit(self):
        word20, word24 = refresh.long_injury_words(0, 0, 8)
        self.assertTrue(word20 & refresh.INJURED_BIT)
        self.assertTrue(word20 & refresh.DIAGNOSED_BIT, "0xE66F0 shows 'Being looked at by the training staff' without bit 30")
        self.assertEqual((word20 >> refresh.WEEKS_SHIFT) & 0xFF, 8)
        self.assertEqual(word24 & refresh.STATUS_MASK, refresh.STATUS_OUT)

    def test_existing_weeks_and_status_are_replaced(self):
        word20, word24 = refresh.long_injury_words(0x00FF0000, 0x10000000, 17)
        self.assertEqual((word20 >> refresh.WEEKS_SHIFT) & 0xFF, 17)
        self.assertEqual(word24 & refresh.STATUS_MASK, refresh.STATUS_OUT)


class InjuryTypeTests(unittest.TestCase):
    BODY_PARTS = ("Knee", "Ankle", "Hamstring", "Groin", "Calf", "Shoulder", "Back", "Quadricep", "Concussion",
                  "Thumb", "Neck", "Foot", "Ribs", "Pectoral", "Achilles", "Triceps", "Elbow", "Abdomen",
                  "Biceps", "Toe", "Heel", "Illness", "Stinger", "Finger", "Chest", "Wrist")

    def assert_out_type(self, choice, weeks):
        self.assertIsNotNone(choice)
        group, index, name = choice
        self.assertTrue(0 <= group < 32 and 0 <= index < 32)
        row = next(row for row in refresh.INJURY_TYPES if (row[0], row[1], row[2]) == choice)
        _group, _index, _name, _normal, out_from, career_above = row
        self.assertIsNotNone(out_from, f"{name} is not always Out")
        self.assertLessEqual(out_from, weeks, f"{name} is not Out at {weeks} weeks")
        self.assertTrue(career_above is None or weeks <= career_above, f"{name} ends a career at {weeks} weeks")

    def test_every_nflverse_body_part_gets_an_out_diagnosis(self):
        for part in self.BODY_PARTS:
            for weeks in (8, 17):
                with self.subTest(part=part, weeks=weeks):
                    self.assert_out_type(refresh.injury_type(part, weeks), weeks)

    def test_unknown_body_part_still_gets_a_diagnosis(self):
        self.assert_out_type(refresh.injury_type("Spleen", 8), 8)

    def test_full_diagnosis_keeps_the_exact_match(self):
        self.assertEqual(refresh.injury_type(None, 8, "torn ACL")[:3], (18, 19, "torn ACL"))
        self.assertEqual(refresh.injury_type(None, 8, "torn acl")[:3], (18, 19, "torn ACL"))

    def test_body_part_does_not_override_a_full_diagnosis(self):
        self.assertEqual(refresh.injury_type("Knee", 8, "torn ACL")[:2], (18, 19))

    def test_with_injury_type_keeps_depth_bits(self):
        self.assertEqual(refresh.with_injury_type(0xFC00, 18, 20), 0xFC00 | 18 | (20 << 5))


if __name__ == "__main__":
    unittest.main()
