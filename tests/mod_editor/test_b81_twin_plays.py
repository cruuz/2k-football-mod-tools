"""b81-playbooks: no menu of the 32 clubs lists one play under two names."""
from __future__ import annotations

import json
import sys
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "pb/v2/defense")]

from pb.v2 import twin_plays  # noqa: E402
from pb.v2.toss_side import books  # noqa: E402


class TwinPlays(unittest.TestCase):
    def test_no_offense_menu_has_twins(self):
        docs = [json.loads(p.read_text(encoding="utf-8")) for p in books(ROOT / "data/playbooks")]
        self.assertEqual(len(docs), 32)
        self.assertEqual([(d["book"]["team"], *row) for d in docs for row in twin_plays.twins(d)], [])

    def test_twins_are_seen(self):
        doc = dict(formations=[dict(id="f", custom_name="F")], menus=dict(f=["a", "b"]),
                   plays=[dict(id=i, custom_name=n, play_type="run", assignments=[[1]]) for i, n in (("a", "One"), ("b", "Two"))])
        self.assertEqual(twin_plays.twins(doc), [("F", ["One", "Two"])])

    def test_the_shared_bear_calls_differ_from_every_four_down_front(self):
        import design
        for family in (design.OVER, design.WIDE, design.UNDER, design.WIDE9, design.TITE4):
            lanes = defaultdict(set)
            for call in design.four_down_fronts(family) + design.shared_bear_fronts():
                lanes[json.dumps(call.lanes, sort_keys=True)].add(call.name)
            self.assertEqual([n for n in lanes.values() if len(n) > 1], [], family)


if __name__ == "__main__":
    unittest.main()
