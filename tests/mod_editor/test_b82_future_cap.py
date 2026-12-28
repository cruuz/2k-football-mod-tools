"""b82: next year's cap on Cap Management is the cap the game will really have next year.

The game carries a released player's amount a year ahead as it is (0x13ED70) and lets the league's cap grow (0x248606). Its
cap function 0x13ECA0 took the amount off first and let the rest grow, so a team with $40M of dead money in 2027 read $2.6M
too little for that year. Here the game's own turn of the year runs, and its answer afterwards is what 0x13ECA0 must have said before."""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tests.mod_editor import test_b81_kp_cover as kp
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC

CAP, LEDGER, CAP_OF = 0xE3C278, 0x19C, 0x13ECA0
TURN, TURN_END = 0x2485FF, 0x248628                    # "xor ecx, ecx; call 0x13ED70; cap = (int)(cap * growth)"


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class FutureCap(kp.CoverMachine, unittest.TestCase):
    def club(self):
        m = self.league(kicker="ok")[0]
        team = m.team_base
        m.put(0xE5775C, 1)                             # a person's: only his releases are written down
        self.assertTrue(m.call(0x13EC30, ecx=team))
        return m, team

    def test_every_later_year_is_what_the_turn_of_the_year_makes(self):
        m, team = self.club()
        for owed in ((0,) * 7, (0, 10_000, 0, 0, 0, 0, 0), (3_000, 12_000, 7_500, 1, 65_534, 400, 0), (0, 65_535, 0, 0, 0, 0, 0)):
            for cap in (75_300, 80_194):
                with self.subTest(owed=owed, cap=cap):
                    m.put(CAP, cap)
                    m.uc.mem_write(team + LEDGER, struct.pack("<7H", *owed))
                    said = [m.call(CAP_OF, ecx=team, edx=1, args=(year,)) for year in range(6)]
                    whole = [m.call(CAP_OF, ecx=team, edx=0, args=(year,)) for year in range(6)]
                    real, league = [], []
                    for _ in range(6):
                        real.append(m.call(CAP_OF, ecx=team, edx=1, args=(0,)))
                        league.append(m.get(CAP))
                        m.call(TURN, stop=TURN_END)
                    self.assertEqual(said, real)
                    self.assertEqual(whole, league)

    def test_this_year_and_the_far_years_stay(self):
        m, team = self.club()
        m.put(CAP, 75_300)
        m.uc.mem_write(team + LEDGER, struct.pack("<7H", 10_000, 0, 0, 0, 0, 0, 0))
        self.assertEqual(m.call(CAP_OF, ecx=team, edx=1, args=(0,)), 65_300)
        self.assertEqual(m.call(CAP_OF, ecx=team, edx=1, args=(7,)), 0)


if __name__ == "__main__":
    unittest.main()
