"""b81-playbooks: the repaired outside runs give the first man outside the tackle a blocker (pb/v2/outside_runs.py)."""
import json
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_offense_modern as om
from pb.v2 import outside_runs as runs
from pb.v2.gun_run_side import context
from pb.v2.toss_side import books

ROOT = Path(__file__).resolve().parents[2]


def legs(play, slot):
    return [int(n[1][0]) for n in play["assignments"][slot] if n[0] == 0x11]


class ShippedBooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = {p.name: json.loads(p.read_text(encoding="utf-8")) for p in books(ROOT / "data/playbooks")}

    def rows(self, repair):
        for name, doc in self.docs.items():
            forms = {f["id"]: f for f in doc["formations"]}
            for play in doc["plays"]:
                hosts = [forms[f] for f, menu in doc["menus"].items() if play["id"] in menu]
                if play["concept"] == runs.REPAIRS[repair] and hosts and runs.repaired(repair, play, hosts) is not None:
                    yield name, play, hosts, om._role_slots(context(hosts[0]), runs.run_side(play)[1])

    def check(self, repair, least):
        self.assertEqual(len(self.docs), 32)
        found = list(self.rows(repair))
        self.assertGreaterEqual(len(found), least)
        for name, play, hosts, _role in found:
            self.assertEqual(runs.repaired(repair, play, hosts), play["assignments"], (name, play["custom_name"]))
        return found

    def test_pin_pull(self):
        for name, play, _hosts, role in self.check("pin-pull", 20):
            self.assertEqual([legs(play, role[r]) for r in ("PT", "BG", "PG", "C")], [[8], [8], [2], [2]], name)

    def test_off_tackle(self):
        for name, play, _hosts, role in self.check("off-tackle", 1):
            self.assertEqual([legs(play, role[r]) for r in ("PT", "PG")], [[0], [0]], name)

    def test_sweep(self):
        # the play call picture is drawn from these jobs, so no man may still be sent to pull
        for name, play, _hosts, role in self.check("sweep", 30):
            self.assertEqual({tuple(legs(play, s)) for s in role.values()}, {(8,)}, name)

    def test_stretch(self):
        # Lead Stretch stands only in the 13 places with a lead blocker (pb/v2/run_swap.py)
        for repair, least in (("stretch", 20), ("lead-stretch", 13)):
            for name, play, _hosts, role in self.check(repair, least):
                self.assertEqual({tuple(legs(play, s)) for s in role.values()}, {(8,)}, name)


class Repair(unittest.TestCase):
    def test_a_play_of_another_kind_is_left_alone(self):
        play = dict(concept="HB Dive", assignments=[[] for _ in range(11)])
        self.assertIsNone(runs.repaired("sweep", play, [{}]))


if __name__ == "__main__":
    unittest.main()
