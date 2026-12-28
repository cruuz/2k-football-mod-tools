"""b82: signing bonus shares from the real bonus money (tools/b81/b82_bonus_shares.py). Nothing private is needed, except for
the last test: it reads the staged 128 MB roster document named by NFL2K5_B81_ROSTER_EDITS."""
import collections
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "b81")]

import b82_bonus_shares as bonus  # noqa: E402
from tools.franchise_economy import release_contracts  # noqa: E402
from tools.franchise_economy.contracts import charges, fit_schedule  # noqa: E402

EVEN = {"contract_bonus": 0, "contract_length": 4, "contract_remaining": 4, "contract_type": 2, "contract_value": 3632}
STEEP = {"contract_bonus": 0, "contract_length": 5, "contract_remaining": 5, "contract_type": 6, "contract_value": 4943}
STAGED = Path(os.environ.get("NFL2K5_B81_ROSTER_EDITS", "") or "missing")


def off(fields, way, share):
    """(this season, the worst later season) of a fit against today's pay, in dollars and as a part of it."""
    now, pay = charges(fields), charges({**fields, "contract_type": way[1], "contract_value": way[2], "contract_bonus": share})
    late = max(0 if abs(a - b) * bonus.UNIT <= bonus.LATER_DOLLARS else abs(a - b) / b for a, b in zip(pay[1:], now[1:]))
    return abs(pay[0] - now[0]) * bonus.UNIT, late


class BonusShareTests(unittest.TestCase):
    def test_only_bonus_money_after_this_season_counts(self):
        history = [{"year": "2025", "prorated_bonus": 9}, {"year": "2026", "prorated_bonus": 5}, {"year": "Total", "prorated_bonus": 99},
                   {"year": "2027", "prorated_bonus": 3, "option_bonus": None}, {"year": "2028", "prorated_bonus": 1, "option_bonus": 2}]
        self.assertEqual(bonus.open_bonus(history), 6_000_000)
        self.assertIsNone(bonus.open_bonus(history[:1]))
        self.assertIsNone(bonus.open_bonus(None))
        self.assertEqual(bonus.wanted(EVEN, 0), 0)
        self.assertEqual(bonus.wanted(EVEN, 25_300_000), 2)         # 10.9 million a step with three years left

    def test_an_even_contract_takes_any_share_without_a_change(self):
        for share in range(1, bonus.HIGHEST + 1):
            self.assertEqual(off(EVEN, bonus.fits(EVEN, share)[0], share)[0], 0)

    def test_the_steepest_contract_takes_one_step_and_no_more(self):
        ways = bonus.fits(STEEP, 1)
        self.assertTrue(ways)
        for way in ways.values():
            this, later = off(STEEP, way, 1)
            self.assertLessEqual(this, bonus.MAN)
            self.assertLessEqual(later, bonus.LATER)
        self.assertEqual(bonus.fits(STEEP, 2), {})

    def test_a_club_stays_within_its_limit(self):
        ways = [{4: (0, 6, 1), -2: (50, 6, 2)}] * 9                 # the cheap one alone would add up to 144,000 dollars
        chosen = bonus.club_choice(ways)
        total = sum(4 if way[0] == 0 else -2 for way in chosen)
        self.assertEqual(len(chosen), 9)
        self.assertLessEqual(abs(total) * bonus.UNIT, bonus.CLUB)

    def test_a_share_is_for_one_man_and_one_contract(self):
        fit, man = fit_schedule([36_320_000] * 4, opening_priority=True), SimpleNamespace(first="Sam", last="Arm")
        share = {"first": "Sam", "last": "Arm", "was": fit["fields"], "fields": {**fit["fields"], "contract_bonus": 2}}
        new = release_contracts.with_share(fit, share, man)
        self.assertEqual((new["fields"]["contract_bonus"], new["represented_cap_dollars"]), (2, fit["represented_cap_dollars"]))
        for wrong in ({"last": "Leg"}, {"was": {**fit["fields"], "contract_value": 1}}):
            with self.assertRaisesRegex(ValueError, "another contract"):
                release_contracts.with_share(fit, {**share, **wrong}, man)


@unittest.skipUnless(STAGED.is_file(), "staged roster document (NFL2K5_B81_ROSTER_EDITS) absent")
class StagedShareTests(unittest.TestCase):
    def test_the_staged_shares_keep_the_limits(self):
        document = json.loads(STAGED.read_text(encoding="utf-8"))
        if "bonus_shares" not in document:
            self.skipTest("a roster from before the bonus shares")
        clubs = collections.Counter()
        for e in document["bonus_shares"]["players"]:
            new = e["fields"]
            this, later = off(e["was"], (0, new["contract_type"], new["contract_value"]), new["contract_bonus"])
            self.assertTrue(this <= bonus.MAN and later <= bonus.LATER, e["last"])
            self.assertTrue(1 <= new["contract_bonus"] <= min(bonus.HIGHEST, e["wanted_share"]), e["last"])
            self.assertEqual([new[k] for k in ("contract_length", "contract_remaining")],
                             [e["was"][k] for k in ("contract_length", "contract_remaining")])
            clubs[e["club"]] += (charges(new)[0] - charges(e["was"])[0]) * bonus.UNIT
        self.assertGreater(len(document["bonus_shares"]["players"]), 250)
        self.assertLessEqual(max(map(abs, clubs.values())), bonus.CLUB)


if __name__ == "__main__":
    unittest.main()
