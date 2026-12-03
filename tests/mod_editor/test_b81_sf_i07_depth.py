"""I07: a dated depth-chart lock must not keep a clearly better healthy teammate on the bench."""

import unittest

from mod_editor.core import nfl2k5_roster_refresh as refresh


class Record:
    def __init__(self, position, rank, side, rating, locks=("rank", "side")):
        self.values = {"position": position, "depth_rank": rank, "depth_side": side}
        self.rating = rating
        self.locks = {role: role in locks for role in refresh.LOCK_ROLES}

    def get(self, key):
        return self.values[key]

    def set(self, key, value):
        self.values[key] = value

    @property
    def depth_locks(self):
        return dict(self.locks)

    def set_depth_lock(self, role, enabled=True):
        self.locks[role] = enabled


class Holder:
    def __init__(self, record):
        self.record = record


class PromoteClearStartersTests(unittest.TestCase):
    def promote(self, records, joined=(), ratings=None):
        by = {i: Holder(record) for i, record in enumerate(records)}
        ratings = ratings or {i: record.rating for i, record in enumerate(records)}
        moved = refresh._promote_clear_starters(by, list(range(len(records))), set(joined),
                                                overall=lambda record: ratings[records.index(record)])
        return by, moved

    def test_a_clearly_better_healthy_teammate_takes_a_locked_starters_row(self):
        by, moved = self.promote([Record(13, 0, 0, 55), Record(13, 3, 3, 88)])
        self.assertEqual(moved, [1, 0])
        self.assertEqual(by[1].record.get("depth_rank"), 0)
        self.assertEqual(by[1].record.get("depth_side"), 0)
        self.assertEqual(by[0].record.get("depth_rank"), refresh.OVERFLOW_DEPTH_ROW)
        self.assertFalse(by[0].record.depth_locks["rank"])
        self.assertFalse(by[1].record.depth_locks["rank"])

    def test_a_close_teammate_does_not_take_the_job(self):
        by, moved = self.promote([Record(13, 0, 0, 76), Record(13, 1, 1, 78)])
        self.assertEqual(moved, [])
        self.assertEqual(by[0].record.get("depth_rank"), 0)
        self.assertTrue(by[0].record.depth_locks["rank"])

    def test_an_injured_rejoined_player_is_not_promoted(self):
        by, moved = self.promote([Record(13, 0, 0, 55), Record(13, 3, 3, 88)], joined=(1,))
        self.assertEqual(moved, [])
        self.assertEqual(by[0].record.get("depth_rank"), 0)


if __name__ == "__main__":
    unittest.main()
