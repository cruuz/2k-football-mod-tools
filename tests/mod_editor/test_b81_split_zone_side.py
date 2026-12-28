"""b81-playbooks: the split zone's crossing blocker never runs away from the play (pb/v2/split_zone_side.py)."""
import copy
import json
import unittest
from pathlib import Path

from pb.v2 import split_zone_side as split
from pb.v2.toss_side import books

ROOT = Path(__file__).resolve().parents[2]


class ShippedBooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = {p.name: json.loads(p.read_text(encoding="utf-8")) for p in books(ROOT / "data/playbooks")}

    def test_nobody_runs_away(self):
        self.assertEqual(len(self.docs), 32)
        self.assertEqual({n: split.runaways(d) for n, d in self.docs.items() if split.runaways(d)}, {})

    def test_the_crossing_block_is_still_there(self):
        # the repair must not have emptied the concept: most books still send a man across to the back side end
        crossing = 0
        for doc in self.docs.values():
            forms, plays = {f["id"]: f for f in doc["formations"]}, {p["id"]: p for p in doc["plays"]}
            for fid, menu in doc["menus"].items():
                for pid in menu:
                    hit = split.handoff(plays[pid]) if plays[pid]["concept"] == split.SPLIT else None
                    crossing += bool(hit) and any(
                        (split.lead(plays[pid]["assignments"][s]) or 0) * hit[1] < -split.END_LOOK
                        and forms[fid]["slot_positions"][s][0] * hit[1] > 0 for s in range(6, 11) if s != hit[0])
        self.assertGreater(crossing, 60)

    def test_a_mirrored_formation_is_found_and_repaired(self):
        for doc in self.docs.values():
            doc = copy.deepcopy(doc)
            forms, plays = {f["id"]: f for f in doc["formations"]}, {p["id"]: p for p in doc["plays"]}
            for fid, menu in doc["menus"].items():
                for pid in menu:
                    hit = split.handoff(plays[pid]) if plays[pid]["concept"] == split.SPLIT else None
                    hosts = sum(pid in m for m in doc["menus"].values())
                    slot = next((s for s in range(6, 11) if hit and s != hit[0] and hosts == 1
                                 and (split.lead(plays[pid]["assignments"][s]) or 0) * hit[1] < -split.END_LOOK), None)
                    if slot is None:
                        continue
                    forms[fid]["slot_positions"][slot][0] *= -1
                    self.assertIn((fid, pid, slot), split.runaways(doc))
                    split.fix_doc(doc)
                    self.assertNotIn((fid, pid, slot), split.runaways(doc))
                    return
        self.fail("no split zone with a single formation")


if __name__ == "__main__":
    unittest.main()
