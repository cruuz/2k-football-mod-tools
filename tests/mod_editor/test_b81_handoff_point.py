"""b81-playbooks: outside handoffs meet 2.5 yards beside the quarterback and still count as outside runs."""
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from mod_editor.core import nfl2k5_vip as vip
from pb.v2 import gun_run_side, handoff_point as hp
from pb.v2.toss_side import books

ROOT = Path(__file__).resolve().parents[2]


def view(hole, mode, dx):
    node = lambda op, *v: SimpleNamespace(op=op, operands=v)
    return SimpleNamespace(chains=[[], [node(0x16, 0, 0.0, hole), node(0x15, mode, dx * 30.48, 0.0, 2, 15, 0, 0)]])


def form(back, qb=(0.0, -457.2)):
    spots = [(0.0, 0.0)] * 11
    spots[0], spots[10] = qb, back
    return dict(slot_positions=spots)


def play(kind, hole):
    jobs = [[] for _ in range(11)]
    jobs[0], jobs[10] = [[0x13, [10, kind]]], [[0x16, [0, 0.0, hole]]]
    return dict(assignments=jobs)


class ShippedBooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = [json.loads(p.read_text(encoding="utf-8")) for p in books(ROOT / "data/playbooks")]

    def test_no_far_handoff_is_left(self):
        self.assertEqual(len(self.docs), 32)
        self.assertEqual([hp.fix_doc(d) for d in self.docs], [[]] * 32)

    def test_the_runs_that_cannot_be_cured_are_gone(self):
        self.assertEqual([hp.drop(d, None) for d in self.docs], [[]] * 32)
        self.assertEqual([hp.replace(d, None, None) for d in self.docs], [[]] * 32)

    def test_the_outside_runs_are_still_outside_runs(self):
        concepts = ("Outside Zone", "HB Stretch", "Lead Stretch", "HB Sweep", "Pin Pull Sweep", "Power G")
        plays = [p for d in self.docs for p in d["plays"] if p["concept"] in concepts]
        self.assertGreaterEqual(len(plays), 300)
        self.assertEqual({int(hp.take_node(p)[2][1][2]) for p in plays}, {3, 4, 5, 6})
        self.assertEqual({gun_run_side.lane(p) for p in plays}, {0, 4})


class Rule(unittest.TestCase):
    def test_which_handoffs_move(self):
        own, across, behind = form((228.6, -457.2)), form((-228.6, -457.2)), form((0.0, -640.0), (0.0, -91.0))
        for kind, hole, forms, moves in ((0, 1, [own], True), (0, 8, [behind], True), (0, 3, [own], False),
                                         (5, 2, [own], True), (5, 2, [across], False), (5, 2, [own, across], False),
                                         (5, 7, [across], True), (1, 1, [own], False), (1, 1, [across], False), (2, 1, [own], False), (0, 1, [], False)):
            self.assertEqual(hp.far(play(kind, hole), forms) is not None, moves, (kind, hole))

    def test_which_outside_runs_get_the_closest_point(self):
        own, across, under = form((228.6, -457.2)), form((-228.6, -457.2)), form((0.0, -640.0), (0.0, -91.0))
        for concept, hole, forms, moves in (("Outside Zone", 3, [own], True), ("Outside Zone", 6, [across], True),
                                            ("Outside Zone", 3, [across], False), ("Outside Zone", 3, [under], False),
                                            ("Outside Zone", 3, [own, under], True), ("Outside Zone", 3, [own, under, under], False),
                                            ("Pin Pull Sweep", 3, [under], True), ("Pin Pull Sweep", 3, [across], False),
                                            ("Outside Zone", 4, [own], False), ("Power G", 3, [own], False)):
            run = dict(play(0, hole), concept=concept)
            run["assignments"][10].append([0x15, [0, 457.2, 0.0, 2, 15, 0, 0]])
            self.assertEqual(hp.closest(run, forms) is not None, moves, (concept, hole, len(forms)))


class Lane(unittest.TestCase):
    def test_a_run_around_the_end_is_an_outside_run(self):
        self.assertEqual(vip.outside_aim(view(3, 0, 15), 1, 3), 1)
        self.assertEqual(vip.outside_aim(view(6, 0, -30), 1, 6), -1)

        self.assertEqual(vip.outside_aim(view(4, 0, 15), 1, 4), 1)
        self.assertEqual(vip.outside_aim(view(5, 0, -15), 1, 5), -1)

    def test_every_other_run_keeps_the_lane_of_the_games_table(self):
        for hole, mode, dx in ((3, 2, 0), (3, 0, 3), (6, 0, 15), (1, 0, 15), (4, 0, -15), (4, 0, 12), (0, 0, 30)):
            self.assertEqual(vip.outside_aim(view(hole, mode, dx), 1, hole), 0, (hole, mode, dx))


if __name__ == "__main__":
    unittest.main()
