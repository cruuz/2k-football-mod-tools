"""b81 stream-franchise I42: an AUTO club drafts with the CPU need order,
and a quarterback already taken in this draft is not a hole again.

Retail gives every human club the retail need order, even after the Front
Office takes over with Auto Sign and Cut.  The team-building owner now treats
that delegated club as a CPU club (0xE6013C), whose `tb_key` already returns
255 for a position that has a one-year-pro man on the roster (taken in this
draft).  The result is one QB per draft for the delegated club.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_team_building as tb
from tests.mod_editor.test_b81_team_building import P, RETAIL, club, league, man

DECLINE = [12, 14, 14, 7, 7, 8, 8, 5, 8, 8, 7, 7, 10, 10, 10, 9, 8]


def roster_with_a_drafted_qb():
    """A club with a real WR hole and a rookie QB (one year pro) already taken."""
    men = [m for m in club(0) if m.pos not in (P["WR"], P["QB"])]
    men += [man("WR", 84, 0), man("WR", 72, 1), man("QB", 70, 0, pro=1)]
    return men


class AutoDraftTests(unittest.TestCase):
    def setUp(self):
        self.view = tb.view(league(roster_with_a_drafted_qb()), 0)

    def test_a_drafted_qb_is_not_a_hole(self):
        self.assertEqual(self.view.drafted[P["QB"]], 1)
        self.assertEqual(tb.key(self.view, P["QB"], 0, DECLINE), 255)

    def test_a_person_keeps_the_retail_order(self):
        self.assertEqual(tb.order(RETAIL, self.view, 0, DECLINE, human=True), RETAIL)

    def test_a_delegated_club_uses_the_cpu_order(self):
        cpu = tb.order(RETAIL, self.view, 0, DECLINE)
        auto = tb.order(RETAIL, self.view, 0, DECLINE, human=True, delegated=True)
        self.assertEqual(auto, cpu)
        self.assertEqual(auto[0], P["WR"])                 # the real hole, not QB
        self.assertNotEqual(auto, RETAIL)

    def test_the_runtime_reads_the_front_office_flag(self):
        source = (ROOT / "tools/team_building/runtime.c").read_text()
        self.assertIn("if (n_human(team) && *(volatile u32 *)0xE6013C != 1) return;", source)


if __name__ == "__main__":
    unittest.main()
