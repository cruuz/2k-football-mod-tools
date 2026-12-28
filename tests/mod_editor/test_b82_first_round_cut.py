"""b82, economy revision 18: at the August cut to 53 a first year man on a first round deal goes last.

The original game's cut-down 0x2BF9A0 and the economy's smart cut (revisions 4 to 17) looked at position and rating only, so a
first round pick could be released a few weeks after the draft (kept 2027 preseason: 3 of the 32 dearest). cut_pick now asks
economy_cut_rating: in stage 7 such a man counts 1.0 more than his rating. A preference and never a ban: the tiers, the
positions' numbers and the count of men released stay as they were."""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from mod_editor.core import nfl2k5_franchise_economy as economy
from tests.mod_editor import test_b81_kp_cover as kp
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC

CUT, STAGE, CAP, WR = 0x2BF9A0, 0xE576A4, 0xE3C278, 3
BASE_CAP = 75300
LAST_FIRST, THIRTY_FOURTH, START_ROSTER_LAST = 361, 346, 350    # table values: picks 32 and 34; the real 2026 class's pick 32


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class FirstRoundCut(kp.CoverMachine, unittest.TestCase):
    KEEP, club_with = kp.SmartCut.KEEP, kp.SmartCut.club_with

    def club(self, men=9, stage=7):
        m, team = self.club_with(WR, men)
        m.put(STAGE, stage)
        for p in self.members(m, team):                                # nobody else in his first year
            self.deal(m, p, year=5, value=60)
        return m, team, sorted(self.at(m, team, WR), key=lambda p: self.rating(m, p))

    def deal(self, m, p, year, value):
        raw = bytearray(m.uc.mem_read(p, 84))
        raw[0x25] = (raw[0x25] & 0xE0) | year
        struct.pack_into("<H", raw, 10, value)
        m.uc.mem_write(p, bytes(raw))

    def scaled(self, m, table):
        return (table * m.get(CAP) + BASE_CAP // 2) // BASE_CAP

    def cut(self, m, team, men):
        count = self.count(m, team)
        m.call(CUT, ecx=team, edx=count - men, budget=400_000_000)
        self.assertEqual(self.count(m, team), count - men)             # always exactly the number asked for
        return self.members(m, team)

    def test_the_first_round_pick_stays_while_another_may_go(self):
        for table in (1442, LAST_FIRST, START_ROSTER_LAST):
            with self.subTest(table=table):
                m, team, wr = self.club()
                self.deal(m, wr[0], 1, self.scaled(m, table))
                left = self.cut(m, team, 3)
                self.assertIn(wr[0], left)
                self.assertEqual([p in left for p in wr[1:]], [False] * 3 + [True] * 5)      # the next three go instead

    def test_nobody_else_is_kept_back(self):
        """A later pick, a second year man, or the same man in season: the lowest rated goes, as before."""
        for name, stage, year, table in (("pick 34", 7, 1, THIRTY_FOURTH), ("second year", 7, 2, 1442), ("rookie of year 0", 7, 0, 1442),
                                         ("in season", 8, 1, 1442), ("playoffs", 9, 1, 1442)):
            with self.subTest(name):
                m, team, wr = self.club(stage=stage)
                self.deal(m, wr[0], year, self.scaled(m, table))
                left = self.cut(m, team, 3)
                self.assertEqual([p in left for p in wr], [False] * 3 + [True] * 6)

    def test_it_is_a_preference_and_never_a_ban(self):
        """With only first round deals at the one position that may give, the lowest rated of them goes; the count is exact."""
        m, team, wr = self.club()
        for p in wr:
            self.deal(m, p, 1, self.scaled(m, 900))
        left = self.cut(m, team, 3)
        self.assertEqual([p in left for p in wr], [False] * 3 + [True] * 6)

    def test_the_size_in_every_cap(self):
        """The machine's own words: 0xE3C278 set to a small, the first and a large cap; pick 32 stays, pick 34 goes."""
        for cap in (75300, 81000, 120000, 160000):
            for table, stays in ((LAST_FIRST, True), (START_ROSTER_LAST, True), (THIRTY_FOURTH, False)):
                with self.subTest(cap=cap, table=table):
                    m, team, wr = self.club()
                    m.put(CAP, cap)
                    self.deal(m, wr[0], 1, self.scaled(m, table))
                    self.assertEqual(wr[0] in self.cut(m, team, 1), stays)


class Bytes(unittest.TestCase):
    def test_only_the_smart_cut_asks_for_it(self):
        target, calls = economy.SYMBOLS["economy_cut_rating"], []
        for va, code in economy.WINDOWS.items():
            calls += [va for i in range(len(code) - 4) if code[i] in (0xE8, 0xE9)
                      and (va + i + 5 + struct.unpack_from("<i", code, i + 1)[0]) & 0xFFFFFFFF == target]
        self.assertEqual(calls, [0x3E9740])


if __name__ == "__main__":
    unittest.main()
