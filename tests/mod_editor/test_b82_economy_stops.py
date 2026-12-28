"""b82, economy revision 18: three stops from the league review of 12/26.

1. The computer clubs' signing search doubles its budget until it passes the club's room. With a salary cap a save editor can
   write (2,100,000,000) the doubled number turned negative, then 0, and the week never ended.
6. A club under 50 men with no room releases one well paid man to sign cheaper ones. With nobody on the market it only lost him.
7. A full camp without a healthy kicker or punter cuts a backup to sign one. With none on the market it only lost the backup."""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from mod_editor.core import nfl2k5_franchise_economy as economy
from tests.mod_editor import test_b81_economy_r10 as r10
from tests.mod_editor import test_b81_kp_cover as kp
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC

CAP, WR, TE = 0xE3C278, 3, 9


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class Upkeep(kp.CoverMachine, unittest.TestCase):
    """The weekly upkeep of one computer club in the season (0x3A5F90 runs it for every computer club; the others are a
    person's here)."""

    def club(self, market=True):
        """Club 0 with 49 men on one year deals, a receiver at 500 units, no tight end."""
        m, team = self.league(kicker="ok", size=53)
        for p in self.at(m, team, TE):
            m.call(0x2BD900, ecx=team, edx=p, args=(1, 0))
        while self.count(m, team) > 49:
            m.call(0x2BD900, ecx=team, edx=max((p for p in self.members(m, team) if m.uc.mem_read(p + 0x35, 1)[0] >= 10),
                                               key=lambda p: len(self.at(m, team, m.uc.mem_read(p + 0x35, 1)[0]))), args=(1, 0))
        for p in self.members(m, team):
            raw = bytearray(m.uc.mem_read(p, 84))
            raw[0x24], raw[0x27] = (raw[0x24] & 0xF0) | 1, (raw[0x27] & 0xF0) | 1
            raw[0x26] &= 0x0F                                          # no bonus
            struct.pack_into("<H", raw, 10, 60)
            m.uc.mem_write(p, bytes(raw))
        dear = min(self.at(m, team, WR), key=lambda p: self.rating(m, p))
        m.uc.mem_write(dear + 10, struct.pack("<H", 500))
        for t in range(1, 34):
            m.put(0xE5775C + 4 * t, 1)
        if not market:
            m.put(m.root + 0x38, 0)
        m.call(0xC3F00, ecx=team)
        return m, team

    def week(self, m, room):
        m.put(CAP, room if room > 1 << 30 else m.get(m.team_base + 0x124) + room)
        m.call(economy.SYMBOLS["economy_cover_all"], ecx=m.ARENA + 0x1A0000, budget=400_000_000)

    def test_the_search_ends_at_any_salary_cap(self):
        for cap in ((1 << 30) + 200_000, 2_013_265_921 + 200_000, 2_100_000_000, 0x7FFFFFFF):
            with self.subTest(cap=cap):
                m, team = self.club(market=False)
                before = self.members(m, team)
                self.week(m, cap)                                      # raises when the call does not return
                self.assertEqual(self.members(m, team), before)

    def test_no_man_is_cut_for_an_empty_market(self):
        m, team = self.club(market=False)
        before = self.members(m, team)
        self.assertEqual(len(before), 49)
        self.week(m, 100)
        self.assertEqual(self.members(m, team), before)

    def test_with_a_market_one_man_still_pays_for_two(self):
        m, team = self.club()
        before = self.members(m, team)
        self.week(m, 5)
        after = self.members(m, team)
        self.assertEqual((len(after), sum(p not in after for p in before)), (50, 1))


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class Camp(unittest.TestCase):
    no_punter_camp = r10.ReviewFixTests.no_punter_camp

    def test_no_backup_is_cut_when_no_punter_can_be_signed(self):
        m, team, before = self.no_punter_camp(full=True)
        fas = [m.get(m.get(m.root + 0x3C) + 4 * i) for i in range(m.get(m.root + 0x38))]
        for q in fas:
            if m.uc.mem_read(q + 0x35, 1)[0] == 2:
                m.uc.mem_write(q + 0x23, bytes([m.uc.mem_read(q + 0x23, 1)[0] | 0x80]))             # hurt
        m.call(economy.SYMBOLS["economy_camp"], ecx=team, edx=m.ARENA + 0x1A0000, budget=1_500_000_000)
        self.assertEqual([m.get(team + 4 * i) for i in range(m.uc.mem_read(team + 0x11C, 1)[0])], before)


if __name__ == "__main__":
    unittest.main()
