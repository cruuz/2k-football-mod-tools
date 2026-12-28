"""b81 stream-franchise I42: no contributor retires before his position's age (Brandon Jones, 8 years pro).

FIX-FIRST review (qwen4-max, I42): commit 64a77fcba moved RETIRE_FLOOR from -1 to 0 with no test that pins it. These
fail on that commit's parent (floor -1: a starter could retire one year before his position's age). The executables
built before it (the 'b81_47k3' tables of 9ae8a19c9 / 61f7f7008) keep floor -1 and read "legacy".
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_progression as progression

POS = progression.POS


def chance(version, position, over, *, club=True, depth_row=0, birth_day=0, overall=0.80):
    age = progression.NFL_RETIRE_BASE[position] + 24 + over
    return progression.retirement_chance(position=position, age=age, overall=overall, year=3, club=club,
                                         depth_row=depth_row, birth_day=birth_day, version=version)


class RetireFloorTests(unittest.TestCase):
    def test_a_starter_never_retires_the_year_before_his_position_age(self):
        self.assertEqual(progression.RETIRE_FLOOR, 0)
        for position in (POS["QB"], POS["CB"], POS["FS"], POS["RB"], POS["WR"]):
            with self.subTest(position=position):
                self.assertEqual(chance("b81", position, -1), 0.0)
                self.assertGreater(chance("b81", position, 0), 0.0)
                # the release before this fix let him go a year early
                self.assertGreater(chance("b81_47k3", position, -1), 0.0)

    def test_a_backup_who_does_not_play_is_unchanged(self):
        for over in (-3, -1, 0, 2):
            self.assertEqual(chance("b81", POS["CB"], over, depth_row=6),
                             chance("b81_47k3", POS["CB"], over, depth_row=6), over)

    def test_unsigned_kickers_keep_the_same_age_limit(self):
        # Their age is counted from SPECIALIST_FREE_AGENT_AGE (29) now and from 30 with floor -1 before: same limit.
        for age in range(26, 40):
            for day in range(4):
                a = progression.retirement_chance(position=POS["K"], age=age, overall=0.6, year=3, club=False,
                                                  birth_day=day, version="b81")
                b = progression.retirement_chance(position=POS["K"], age=age, overall=0.6, year=3, club=False,
                                                  birth_day=day, version="b81_47k3")
                self.assertEqual(a == 0.0, b == 0.0, (age, day))

    def test_the_native_decision_changes_only_for_this_release(self):
        now, _ = progression.retirement_code("b81")
        before, _ = progression.retirement_code("b81_47k3")
        self.assertNotEqual(now, before)
        self.assertEqual(before, progression.retirement_code("b81_47k2")[0])   # every earlier b81 table wrote -1


if __name__ == "__main__":
    unittest.main()
