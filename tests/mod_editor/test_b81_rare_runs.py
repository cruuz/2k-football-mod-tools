"""b81-playbooks: runs that lose yards stay in the book, but the CPU's call lists hold only a few of them."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_vip as vip  # noqa: E402

NAMES = ("NYG RB Toss", "NYG RB Toss Wk", "NYG Crack Toss", "NYG Zone Toss", "NYG End Around", "NYG RB Sweep", "NYG RB Sweep Wk",
         "NYG Pin Pull Sweep", "NYG Outside Zone", "NYG Inside Zone", "NYG Stretch", "NYG Counter GT", "NYG RB Dive", "NYG Power G",
         "NYG RB Draw", "NYG Trap", "NYG RB Iso", "NYG Lead Stretch", "NYG Slam", "NYG WB Sweep", "NYG RB Stretch")


def book():
    """Every run in three shotgun and three other formations, plus passes."""
    out = []
    for f in range(6):
        for i, name in enumerate(NAMES):
            side = ("left", "right")[i % 2]
            out.append(vip.Choice(f, i, False, f < 3, f"Form {f}", name, run_location=side, run_lane=f"{side}_end",
                                  concept=vip.diversity.play_family(name)))
        out += [vip.Choice(f, 100 + i, True, f < 3, f"Form {f}", f"NYG Pass {i}", False, False, False, target=f"WR{i}")
                for i in range(8)]
    return tuple(out)


def group(choices):
    return [sum(vip._rare_run_group(c) == g for c in choices) for g in range(len(vip.RARE_RUNS))]


class RareRunTests(unittest.TestCase):
    def pools(self, choices, runs):
        """Twenty rings: five of ``runs`` (by formation in turn) and three passes each."""
        out = []
        for index in range(20):
            f = index % 6
            of = {c.play_name: c for c in choices if c.formation == f}
            ring = [of[runs[(index + k) % len(runs)]] for k in range(5)] + [of[f"NYG Pass {k}"] for k in range(3)]
            out.append(dict(index=index, choices=[vars(c) for c in ring]))
        return out

    def test_the_names(self):
        rare = {n: vip._rare_run_group(vip.Choice(0, 0, False, True, "F", n)) for n in NAMES}
        self.assertEqual({n for n, g in rare.items() if g == 0}, {"NYG RB Toss", "NYG RB Toss Wk", "NYG Crack Toss"})
        self.assertEqual({n for n, g in rare.items() if g == 1}, {"NYG Zone Toss"})
        self.assertEqual({n for n, g in rare.items() if g == 2}, {"NYG End Around"})
        self.assertEqual({n for n, g in rare.items() if g == 3}, {"NYG RB Stretch"})
        self.assertEqual({n for n, g in rare.items() if g == 4}, {"NYG RB Sweep", "NYG RB Sweep Wk"})     # not Pin Pull, not WB
        self.assertIsNone(vip._rare_run_group(vip.Choice(0, 0, True, True, "F", "NYG Fake RB Toss")))     # a pass

    def test_the_limits_hold_and_nothing_else_moves(self):
        choices = book()
        pools = self.pools(choices, NAMES[:7] + NAMES[-1:])
        before = [[vip.Choice(**c) for c in p["choices"]] for p in pools]
        changes = vip.limit_rare_runs(pools, choices)
        after = [[vip.Choice(**c) for c in p["choices"]] for p in pools]
        self.assertGreater(len(changes), 80)
        self.assertEqual(group([c for r in after for c in r]), [limit for _, limit in vip.RARE_RUNS])
        for was, now in zip(before, after):
            self.assertEqual(sorted(c.category for c in was), sorted(c.category for c in now))
            self.assertEqual(sorted(c.play for c in was if c.passed), sorted(c.play for c in now if c.passed))
            self.assertEqual(len({(c.formation, c.play) for c in now}), 8)
        self.assertEqual(vip.limit_rare_runs(pools, choices), [])

    def test_a_play_no_list_holds_yet_comes_first(self):
        choices = book()
        pools = self.pools(choices, NAMES[:7] + NAMES[-1:])
        before = {(c["play"]) for p in pools for c in p["choices"]}
        vip.limit_rare_runs(pools, choices)
        after = {(c["play"]) for p in pools for c in p["choices"]}
        self.assertFalse({i for i, n in enumerate(NAMES) if n in ("NYG Zone Toss", "NYG End Around")} & after)
        self.assertGreater(len(after), len(before))

    def test_a_list_within_the_limits_is_left_alone(self):
        choices = book()
        pools = self.pools(choices, NAMES[7:14])
        same = [dict(p, choices=list(p["choices"])) for p in pools]
        self.assertEqual(vip.limit_rare_runs(pools, choices), [])
        self.assertEqual(pools, same)

    def test_a_book_without_another_run_keeps_its_entries(self):
        choices = tuple(c for c in book() if c.passed or "Toss" in c.play_name)
        pools = self.pools(choices, NAMES[:4] + NAMES[:1])
        self.assertEqual(vip.limit_rare_runs(pools, choices), [])


if __name__ == "__main__":
    unittest.main()
