"""Hotfix 81.2: "Cover 1 Man" is one deep safety and five men in man coverage, in every club's defense pack.

In v0.10.1 the play of that name in 26 clubs was Washington's "Man Under 3 Deep" from 2004: three deep zones and only four
men in man.  Pure data: a job a pack leaves out is read from the signature of the play it is made from.
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]
sys.dont_write_bytecode = True

from mod_editor.core import nfl2k5_playbook_pack as pk  # noqa: E402

NAME = re.compile(r'Cover 1 (Man( (Press|Off|Lurk|2))?|Hole)$')
DEEP_CM = 15 * 91.44
START, ZONE, MAN = 0x1B, 0x0D, 0x0E


def first_jobs(play) -> list[tuple[int, float | None]]:
    """(opcode, depth in cm or None) of every defender's first job after the snap."""
    donor = play.donor.signature.rsplit(':', 1)[1].split(',')
    out = []
    for own, inherited in zip(play.assignments, donor):
        if own:
            op, args = next((n[0], n[1]) for n in own if n[0] != START)
            out.append((op, args[1] if op == ZONE else None))
        else:
            ops = [int(x, 16) for x in inherited.split('-', 1)[1].split('.')]
            out.append((next((o for o in ops if o != START), 0), None))
    return out


class CoverOneMan(unittest.TestCase):
    def test_one_deep_and_five_in_man(self):
        checked = 0
        for team in pk.TEAM_BOOKS:
            pack = pk.load_pack(ROOT / f'data/playbooks/softdrink_{team.lower()}_defense.2k5book')
            for play in pack.plays:
                if play.component != 'coverage' or not NAME.match(play.custom_name):
                    continue
                with self.subTest(team=team, play=play.custom_name):
                    jobs = first_jobs(play)
                    zones = [depth for op, depth in jobs if op == ZONE]
                    self.assertEqual(sum(op == MAN for op, _ in jobs), 5)
                    self.assertLessEqual(len(zones), 2)
                    self.assertLessEqual(sum(d is not None and d >= DEEP_CM for d in zones), 1)
                    checked += 1
        self.assertEqual(checked, 48)      # 48 plays of 30 clubs have such a name; the 26 wrong ones were among them


if __name__ == '__main__':
    unittest.main()
