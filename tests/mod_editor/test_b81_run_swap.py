"""Lead Stretch only with a lead blocker, no WB Sweep, no late Pin Pull Sweep: the shipped books and the rule itself (b81-playbooks)."""
import json
import unittest
from collections import Counter
from pathlib import Path

from pb.v2 import run_swap
from pb.v2.outside_runs import run_side
from pb.v2.toss_side import books

ROOT = Path(__file__).resolve().parents[2]


class RunSwapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = [json.loads(p.read_text(encoding="utf-8")) for p in books(ROOT / "data/playbooks")]

    def test_books_have_none_of_them(self):
        self.assertEqual(len(self.docs), 32)
        for doc in self.docs:
            self.assertEqual(run_swap.victims(doc), [], doc["book"]["team"])
        kept = [p for d in self.docs for p in d["plays"] if p["concept"] == "Lead Stretch"]
        self.assertEqual(len(kept), 13)
        self.assertTrue(all(run_swap.leads(p) for p in kept))

    def test_no_menu_has_one_run_twice(self):
        for doc in self.docs:
            plays = {p["id"]: p for p in doc["plays"]}
            for fid, menu in doc["menus"].items():
                same = Counter((plays[p]["custom_name"], run_side(plays[p])[1]) for p in menu if run_side(plays[p]))
                self.assertEqual([k for k, n in same.items() if n > 1], [], (doc["book"]["team"], fid))

    def test_catalogs_tell_the_same(self):
        for doc in self.docs:
            rows = {r["play"]: r for r in json.loads((ROOT / "pb/v2/catalogs" / f"{doc['book']['team']}.json")
                                                     .read_text(encoding="utf-8"))["plays"]}
            for play in doc["plays"]:
                if play["id"] in rows:
                    row = rows[play["id"]]
                    self.assertEqual((row["name"].strip(), row["concept"].strip()), (play["custom_name"].strip(), play["concept"].strip()))

    def test_a_led_stretch_stays(self):
        doc = next(d for d in self.docs if any(p["concept"] == "Lead Stretch" for p in d["plays"]))
        self.assertEqual(run_swap.fix_doc(json.loads(json.dumps(doc))), [])


if __name__ == "__main__":
    unittest.main()
