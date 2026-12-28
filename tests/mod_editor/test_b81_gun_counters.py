"""Counters out of the shotgun and pistol are a plain handoff, those under centre the original's: the shipped books (b81-playbooks)."""
import json
import unittest
from pathlib import Path

from pb.v2 import gun_counters as gc
from pb.v2.outside_runs import run_side
from pb.v2.toss_side import books

ROOT = Path(__file__).resolve().parents[2]


class GunCountersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = [json.loads(p.read_text(encoding="utf-8")) for p in books(ROOT / "data/playbooks")]

    def test_no_long_counter_from_the_shotgun_or_pistol(self):
        self.assertEqual(len(self.docs), 32)
        plain = 0
        for doc in self.docs:
            self.assertEqual(gc.long_counters(doc), [], doc["book"]["team"])
            for play in doc["plays"]:
                if "Counter" not in play["concept"] or gc.is_counter(play) or not run_side(play):
                    continue
                carrier, side = run_side(play)
                take = next(n for n in play["assignments"][carrier] if n[0] == 0x16)
                self.assertEqual(int(take[1][2]), gc.NEAR if side > 0 else 9 - gc.NEAR, (doc["book"]["team"], play["custom_name"]))
                self.assertTrue(all(gc.back_deep(f) for f in gc.hosts(doc, play["id"])), (doc["book"]["team"], play["custom_name"]))
                plain += 1
        self.assertGreater(plain, 50)

    def test_counters_under_centre_stay(self):
        under = [p for d in self.docs for p in d["plays"] if gc.is_counter(p)]
        self.assertGreater(len(under), 50)

    def test_no_shotgun_counter_to_the_backs_own_side(self):
        """But one: Cleveland's shares its record with a pistol formation that has the run to the other side already."""
        left = []
        for doc in self.docs:
            for play in doc["plays"]:
                if "Counter" in play["concept"] and run_side(play) and gc.hosts(doc, play["id"]):
                    left += [(doc["book"]["team"], f["custom_name"], play["custom_name"]) for f in gc.own_side(doc, play)]
        self.assertEqual(left, [("CLE", "Gun Trips TE", "Counter GT")])

    def test_a_formation_that_gave_a_counter_up_keeps_a_run_with_a_side(self):
        """The computer's call lists hold only those once to each hand.  The two that had runs up the middle alone (12/28)."""
        for team, name in (("CHI", "Pistol Ace"), ("TEN", "Pistol Deuce Close")):
            doc = next(d for d in self.docs if d["book"]["team"] == team)
            plays = {p["id"]: p for p in doc["plays"]}
            menu = doc["menus"][next(f["id"] for f in doc["formations"] if f["custom_name"] == name)]
            runs = [plays[p] for p in menu if plays[p]["play_type"] == "run" and run_side(plays[p])]
            self.assertTrue(any(gc.has_side(p) for p in runs), (team, name, [p["custom_name"] for p in runs]))

    def test_second_pass_changes_nothing(self):
        for doc in self.docs:
            self.assertEqual(gc.fix_doc(json.loads(json.dumps(doc))), [], doc["book"]["team"])


if __name__ == "__main__":
    unittest.main()
