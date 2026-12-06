"""b81 stream-franchise I42: a 40-year-old free-agent QB is the wish only
when no younger option is close.

Kaepernick stays in the game (Noah asked for him), but a club must not prefer
him to a healthy younger quarterback within eight points whose ask fits the
club's room.  The C rule is `tb_qb_age` in tools/team_building/runtime.c; the
Python mirror is nfl2k5_team_building.qb_age and is what the panel measures.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_team_building as tb
from mod_editor.core.nfl2k5_team_building import Man


def man(pos, points, pro=5, present=True, ref=0):
    return Man(ref, pos, points, 0, pro, present)


class QbAgeChoiceTests(unittest.TestCase):
    def test_an_old_qb_is_replaced_by_a_close_younger_man(self):
        old = man(0, 85, pro=13)
        young = man(0, 78, pro=6)               # within QB_SLACK
        self.assertIs(tb.qb_age(old, [young], room=20, value=lambda _o: 5), young)

    def test_the_old_qb_stays_when_every_younger_man_is_worse_than_the_slack(self):
        old = man(0, 85, pro=13)
        worse = man(0, 76, pro=6)               # 9 points worse
        self.assertIs(tb.qb_age(old, [worse], room=20, value=lambda _o: 5), old)

    def test_hurt_unaffordable_and_other_positions_do_not_count(self):
        old = man(0, 85, pro=13)
        hurt = man(0, 84, pro=6, present=False)
        pricey = man(0, 84, pro=6)
        lineman = man(1, 90, pro=6)              # K, not QB
        self.assertIs(tb.qb_age(old, [hurt, pricey, lineman], room=1,
                                value=lambda o: 9 if o is pricey else 1), old)
        self.assertIs(tb.qb_age(old, [pricey], room=20, value=lambda _o: 9), pricey)

    def test_a_man_under_thirteen_years_pro_is_already_young(self):
        old = man(0, 85, pro=13)
        young = man(0, 80, pro=12)
        self.assertIs(tb.qb_age(old, [young], room=20, value=lambda _o: 5), young)

    def test_a_forty_year_old_qb_is_not_signed_when_a_younger_comparable_exists(self):
        # A 40-year-old entered the league around 2008: 18 years pro, not a 13-year threshold edge.
        old = man(0, 80, pro=18)
        younger = man(0, 75, pro=8)
        self.assertIs(tb.qb_age(old, [old, younger], room=20, value=lambda _o: 5), younger)

    def test_a_forty_year_old_qb_is_signed_when_no_younger_comparable_exists(self):
        old = man(0, 80, pro=18)
        worse = man(0, 70, pro=8)
        self.assertIs(tb.qb_age(old, [old, worse], room=20, value=lambda _o: 5), old)

    def test_kaepernick_stays_in_the_free_agent_pool_when_replaced(self):
        kaepernick = man(0, 82, pro=16)
        younger = man(0, 78, pro=5)
        pool = [kaepernick, younger]
        chosen = tb.qb_age(kaepernick, pool, room=20, value=lambda _o: 5)
        self.assertIs(chosen, younger)
        self.assertIn(kaepernick, pool)

    def test_kaepernick_case_keeps_him_when_no_younger_qb_is_available(self):
        kaepernick = man(0, 82, pro=13)
        self.assertIs(tb.qb_age(kaepernick, [], room=20, value=lambda _o: 5), kaepernick)

    def test_runtime_constants_and_call_site_match_the_mirror(self):
        source = (ROOT / "tools/team_building/runtime.c").read_text()
        self.assertIn("#define QB_OLD_YEARS 13u", source)
        self.assertIn("#define QB_SLACK 8u", source)
        self.assertIn("if (!p) best = tb_qb_age(best, room);", source)


if __name__ == "__main__":
    unittest.main()
