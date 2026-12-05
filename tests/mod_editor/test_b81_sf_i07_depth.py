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


# ---------------------------------------------------------------------------------------------------------------
# FIX-FIRST review (qwen4-max, I07): the weekly sort's root cause. Two rank-locked players never released: the sort
# compares a locked starter only with UNLOCKED teammates. The Front Office owner's pre-pass at the weekly auto-depth
# entry (docs/mod_editor/nfl2k5_front_office_depth.S) frees a locked starter and a locked teammate 3+ points better on
# computer-run clubs; the depth-lock owner's own sort then seats them. These run the whole weekly auto-depth
# (0x2BDCF0: pre-pass, the depth-lock sort, the rank stage and compactor) on the retail executable with the returner
# fix, depth locks and the Front Office owner applied; only the team list, the user-club test and the rating are
# stubbed (as tests/mod_editor/test_nfl2k5_depth_locks.py does). They fail without the Front Office owner.
import struct as _struct

try:
    import unicorn as _unicorn  # noqa: F401
    _HAVE_UC = True
except ImportError:
    _HAVE_UC = False


def _record(position, rank, side, bits, score):
    raw = bytearray(84)
    _struct.pack_into("<H", raw, 0x28, 0x2A5 | rank << 10 | side << 13)
    raw[0x35], raw[0x52], raw[0x53] = position, bits, 0xA1
    _struct.pack_into("<f", raw, 0x36, score)
    return bytes(raw)


def _fields(raw):
    word = _struct.unpack_from("<H", raw, 0x28)[0]
    return word >> 10 & 7, raw[0x52] & 3, word & 0x3FF


@unittest.skipUnless(_HAVE_UC, "unicorn is needed")
class WeeklyLockedRivalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        from mod_editor.core import nfl2k5_depth_locks as locks, nfl2k5_returner_fix as returners
        from mod_editor.core import nfl2k5_front_office_delegation as fo
        retail = retail_bytes()
        if retail is None:
            raise unittest.SkipTest("private USA retail XBE is absent")
        cls.without = locks.apply(returners.apply(retail)[0])[0]
        cls.with_fo = fo.apply(cls.without)[0]
        assert locks.status(cls.with_fo) == "applied" and fo.status(cls.with_fo) == "applied"

    def weekly(self, payload, raw, *, human=False, auto=False):
        from tests.nfl2k5_supersim_draft_fixture import Machine
        m = Machine(payload, trace_writes=False)
        team, players = m.ARENA + 0x1000, m.ARENA + 0x2000
        for i, rec in enumerate(raw):
            m.uc.mem_write(players + 84 * i, rec)
        block = bytearray(500)
        for i in range(len(raw)):
            _struct.pack_into("<I", block, 4 * i, players + 84 * i)
        block[0x11C] = len(raw)
        block[0x194:0x19A] = b"\xff" * 6
        m.uc.mem_write(team, bytes(block))
        m.uc.mem_write(0x246D80, bytes.fromhex("d94136c3"))          # rating: fld [ecx+0x36]; ret
        m.uc.mem_write(0x246A80, bytes.fromhex("d94136c20400"))
        m.leaf(0xC4BE0, lambda: m.ret(1), reason="one club")
        m.leaf(0xC4C50, lambda: m.ret(team), reason="the club")
        m.leaf(0x13EC30, lambda: m.ret(int(human)), reason="user-club test")
        m.leaf(0x14E540, lambda: m.ret(1), reason="confirmation")
        m.put(0xE60140, int(auto))                                     # Auto Update Depth Chart (user clubs)
        m.call(0x2BDCF0, budget=4_000_000)
        return [_fields(bytes(m.uc.mem_read(players + 84 * i, 84))) for i in range(len(raw))]

    def test_the_clearly_better_locked_back_starts_over_a_locked_starter(self):
        # D+ Gordon (rank 0) over B+ Achane (rank 1), D Herman over B+ Larson (FB): all three backs locked.
        for position in (7, 8):
            raw = [_record(position, 0, 0, 3, .55), _record(position, 1, 1, 3, .80), _record(position, 2, 2, 3, .40)]
            got = self.weekly(self.with_fo, raw)
            self.assertEqual(got[1][:2], (0, 0), position)            # Achane / Larson starts, unlocked
            self.assertEqual(got[0][:2], (1, 0), position)            # Gordon / Herman next, unlocked
            # the third stays third; the depth-lock sort's own rule (a lock 3+ points below the best unlocked man,
            # now Achane) frees his lock too, as it already did whenever a better unlocked man was there
            self.assertEqual(got[2][0], 2, position)
            self.assertEqual({g[2] for g in got}, {0x2A5})            # the injury-type bits are untouched
            before = self.weekly(self.without, raw)
            self.assertEqual((before[0][:2], before[1][:2]), ((0, 3), (1, 3)), position)   # the defect

    def test_within_three_points_the_locked_starter_keeps_the_job(self):
        raw = [_record(0, 0, 0, 3, .80), _record(0, 1, 1, 3, .82)]
        self.assertEqual([g[:2] for g in self.weekly(self.with_fo, raw)], [(0, 3), (1, 3)])

    def test_a_benched_preference_with_only_unlocked_teammates_survives(self):
        # The best man locked at row 6 (a bench promotion) and nobody else locked: no locked rival, nothing changes.
        raw = [_record(3, min(i, 7), min(i, 7), 0, (i + 1) / 10) for i in range(8)]
        raw.append(_record(3, 6, 6, 3, .9))
        with_fo, without = self.weekly(self.with_fo, raw), self.weekly(self.without, raw)
        self.assertEqual(with_fo, without)
        self.assertEqual(with_fo[8][:2], (6, 3))

    def test_a_club_a_person_runs_keeps_his_chart(self):
        # Auto Update Depth Chart off (retail's default): his own depth chart choices stay, as retail's weekly pass
        # leaves his club to the compactor.
        raw = [_record(7, 0, 0, 3, .55), _record(7, 1, 1, 3, .80)]
        self.assertEqual(self.weekly(self.with_fo, raw, human=True), self.weekly(self.without, raw, human=True))
        self.assertEqual([g[:2] for g in self.weekly(self.with_fo, raw, human=True)], [(0, 3), (1, 3)])

    def test_his_own_club_with_auto_update_on_starts_the_better_locked_back(self):
        # Review D4: the reported case is Noah's OWN Dolphins with Auto Update Depth Chart on (stream 12/2, 2027 Week 1
        # and again after the 2028 preseason): D+ Gordon over B+ Achane, D Herman over B+ Larson. Retail's weekly pass
        # sorts a user's club when [0xE60140] is on, so the locked-starter pass covers it then. Fails on e65f672d0
        # (the pass skipped every club a person runs).
        for position in (7, 8):
            raw = [_record(position, 0, 0, 3, .55), _record(position, 1, 1, 3, .80), _record(position, 2, 2, 3, .40)]
            got = self.weekly(self.with_fo, raw, human=True, auto=True)
            self.assertEqual(got[1][:2], (0, 0), position)
            self.assertEqual(got[0][:2], (1, 0), position)
            self.assertEqual(got[2][0], 2, position)
            self.assertEqual({g[2] for g in got}, {0x2A5})
            before = self.weekly(self.without, raw, human=True, auto=True)
            self.assertEqual((before[0][:2], before[1][:2]), ((0, 3), (1, 3)), position)   # the defect, his club
            # a computer club sorts the same way whatever the setting says
            self.assertEqual(self.weekly(self.with_fo, raw, auto=True), self.weekly(self.with_fo, raw))

    def test_his_own_club_with_auto_update_on_keeps_a_close_or_lone_lock(self):
        # Neighbours: within 3 points nothing moves, and a lone locked bench choice with unlocked teammates survives,
        # on his club with Auto Update on exactly as on a computer club.
        close = [_record(0, 0, 0, 3, .80), _record(0, 1, 1, 3, .82)]
        self.assertEqual([g[:2] for g in self.weekly(self.with_fo, close, human=True, auto=True)], [(0, 3), (1, 3)])
        lone = [_record(3, min(i, 7), min(i, 7), 0, (i + 1) / 10) for i in range(8)] + [_record(3, 6, 6, 3, .9)]
        self.assertEqual(self.weekly(self.with_fo, lone, human=True, auto=True),
                         self.weekly(self.without, lone, human=True, auto=True))
