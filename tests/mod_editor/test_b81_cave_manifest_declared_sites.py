"""RC reviewer 2 (12/10): the reservation inventory records every fixed site the release build writes.

The cfdd3c53 release executable changed 370 bytes at 71 sites outside every span of the inventory regenerated for its
source (4c55aa68c): owners the release recipe turns on and the observed preset leaves off (era rules, stock books, venue
names, classic crowd), writers of the observed preset build no wrapper saw (History screen, compensatory picks,
alternate fields, captain patches) and writers that need the league's own data (Super Bowl hosts, forward pass ruling).
The generator now reserves their sites from the owners' own tables, and refuses a preset build with unreserved bytes.
"""
from __future__ import annotations

from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_cave_manifest as cm  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402

# The reviewer's two unattributed sites and one changed run of every other owner (VA, size), from the cfdd3c53 diff.
REVIEW_RUNS = {
    "nfl2k5_moment_venues": ((0x127182, 4), (0x1C08E0, 4), (0x62C96, 5)),
    "nfl2k5_era_rules": ((0xB156C, 5), (0x22DFF0, 7), (0xB9B9A, 10)),
    "nfl2k5_stock_books": ((0x62902, 10), (0x207F99, 6)),
    "nfl2k5_classic_crowd": ((0x62D86, 5), (0x320AA0, 4), (0x6B630, 5)),
    "nfl2k5_history_screen": ((0x115A30, 5), (0x358793, 1), (0x525674, 4)),
    "s47comp_picks": ((0x13EF93, 5), (0x324D82, 8)),
    "s47art_alt_field": ((0x9C6E1, 6),),
    "s47art_captain_patch": ((0x8F5E6, 6),),
    "nfl2k5_super_bowl_hosts": ((0xE79530, 1), (0xE79540, 1)),
    "nfl2k5_throw_tuning": ((0x2368DF, 2),),
}


def _recorder():
    recorder = cm.Recorder.__new__(cm.Recorder)
    recorder.image, recorder.mapping_end, recorder.spans = SimpleNamespace(base=0x10000), 0x2000000, []
    return recorder


class DeclaredSiteTests(unittest.TestCase):
    def test_every_reviewed_run_lies_in_its_owners_declared_site(self):
        rows = cm.declared_owner_sites()
        for owner, runs in REVIEW_RUNS.items():
            for va, size in runs:
                hits = [r for r in rows if r[1] <= va and va + size <= r[1] + r[2]]
                self.assertEqual([r[0] for r in hits], [owner], hex(va))

    def test_declared_rows_are_positive_and_unique(self):
        rows = cm.declared_owner_sites()
        self.assertTrue(all(size > 0 for _o, _va, size, _l in rows))
        self.assertEqual(len({(o, va) for o, va, _s, _l in rows}), len(rows))

    def test_bytes_another_owner_holds_keep_that_owner(self):
        recorder = _recorder()
        recorder.reserve(0xB9BA4, 2, "nfl2k5_defensive_try", "test")
        recorder.reserve(0xB9B9A, 1, "nfl2k5_era_rules", "test")  # its own earlier span is no obstacle
        recorder.reserve_unowned(0xB9B9A, 12, "nfl2k5_era_rules", "declared")
        mine = [(int(s["start"], 0), s["size"]) for s in recorder.spans if s["basis"] == "declared"]
        self.assertEqual(mine, [(0xB9B9A, 10)])
        recorder.reserve(0x15851C, 6, "nfl2k5_kick_rules", "test")
        recorder.reserve_unowned(0x15851C, 6, "nfl2k5_era_rules", "late")   # a site another owner holds whole
        self.assertFalse([s for s in recorder.spans if s["basis"] == "late"])

    def test_a_middle_hole_is_reserved_on_both_sides(self):
        recorder = _recorder()
        recorder.reserve(0x10004, 2, "other", "test")
        recorder.reserve_unowned(0x10000, 10, "mine", "declared")
        mine = [(int(s["start"], 0), s["size"]) for s in recorder.spans if s["owner"] == "mine"]
        self.assertEqual(mine, [(0x10000, 4), (0x10006, 4)])


class UnreservedChangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        cls.retail = retail_bytes()
        cls.image = XbeImage(cls.retail)

    def test_declared_sites_are_mapped_retail_bytes(self):
        for owner, va, size, label in cm.declared_owner_sites():
            self.assertEqual(len(self.image.read(va, size)), size, (owner, label))

    def test_changed_bytes_outside_spans_are_reported(self):
        self.assertEqual(cm.unreserved_changes(self.retail, self.retail, []), [])
        changed = bytearray(self.retail)
        at = self.image.offset(0x127182, 4)
        changed[at:at + 4] = bytes(b ^ 0xFF for b in changed[at:at + 4])
        self.assertEqual(cm.unreserved_changes(self.retail, bytes(changed), []), [(0x127182, 0x127186)])
        span = dict(start=hex(0x127181), end=hex(0x127186), size=5, owner="nfl2k5_moment_venues", basis="test")
        self.assertEqual(cm.unreserved_changes(self.retail, bytes(changed), [span]), [])
        half = dict(span, end=hex(0x127184), size=3)
        self.assertEqual(cm.unreserved_changes(self.retail, bytes(changed), [half]), [(0x127184, 0x127186)])


if __name__ == "__main__":
    unittest.main()
