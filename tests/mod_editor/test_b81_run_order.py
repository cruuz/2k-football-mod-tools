"""b81-playbooks: in every play menu the runs that gain yards stand before the ones that lose yards (pb/v2/run_order.py)."""
import copy
import json
import unittest
from pathlib import Path

from pb.v2 import run_order as order
from pb.v2.toss_side import books

ROOT = Path(__file__).resolve().parents[2]


def book(*concepts):
    plays = [dict(id=f"p{i}", concept=c, custom_name=c, play_flags=0x2202 if c == "Pass" else 0x820E) for i, c in enumerate(concepts)]
    return dict(plays=plays, formations=[dict(id="f", custom_name="F")], menus=dict(f=[p["id"] for p in plays]))


class RunOrder(unittest.TestCase):
    def names(self, doc):
        at = {p["id"]: p["concept"] for p in doc["plays"]}
        return [at[p] for p in doc["menus"]["f"]]

    def test_only_the_runs_trade_places(self):
        doc = book("Crack Toss", "HB Sweep", "Pass", "HB Dive", "Pass", "HB Stretch", "Zone Toss", "Counter GT")
        self.assertEqual(sum("formation" in c for c in order.fix_doc(doc)), 1)
        self.assertEqual(self.names(doc), ["HB Dive", "Counter GT", "Pass", "HB Sweep", "Pass", "HB Stretch", "Crack Toss", "Zone Toss"])
        self.assertEqual({p["concept"] for p in doc["plays"] if p["play_flags"] & order.WEAK_FLAG}, {"Crack Toss", "HB Stretch", "Zone Toss"})
        self.assertEqual(order.fix_doc(doc), [])

    def test_a_menu_without_a_choice_stays(self):
        for concepts in (("Pass", "Zone Toss"), ("HB Dive", "HB Iso", "Pass"), ("Crack Toss", "HB Toss")):
            doc = book(*concepts)
            same = copy.deepcopy(doc["menus"])
            order.fix_doc(doc)
            self.assertEqual(doc["menus"], same)

    def test_every_shipped_menu_is_in_order(self):
        """The runs a person picks from.  Quarterback runs and tricks stand where the audibles left them, and a second run among the
        audibles may be an outside one before the menu's other inside runs (pb/v2/audible_plays.py)."""
        found = books(ROOT / "data/playbooks")
        self.assertEqual(len(found), 32)
        for path in found:
            doc = json.loads(path.read_text(encoding="utf-8"))
            plays = {p["id"]: p for p in doc["plays"]}
            self.assertEqual([p["custom_name"] for p in doc["plays"] if int(p["play_flags"] or 0) & order.RUN
                              and bool(int(p["play_flags"]) & order.WEAK_FLAG) != (p["concept"] in order.WEAK)], [], path.name)
            for form in doc["formations"]:
                runs = [(i, order.rank(plays[p])) for i, p in enumerate(doc["menus"][form["id"]]) if plays[p]["play_type"] == "run"]
                ranks = [r for n, (i, r) in enumerate(runs) if not (n and i < 3)]
                self.assertEqual(ranks, sorted(ranks), (path.name, form["custom_name"]))


if __name__ == "__main__":
    unittest.main()
