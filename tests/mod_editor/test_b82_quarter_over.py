"""b82, LIST 1616: a quarter ends once.

The event 0x16, "quarter over" ([0xE602C8]), is sent by the limit of 100.2 game seconds that 0xB8A00 sets and by the referee
scene's script (0x1F7DF0, command 2). In the second game of a MyCareer session, watched at 8x, the limit was over before the
scene: the second quarter began, the scene's own event came after it, and the game of 2004 started the halftime show in the
middle of the play call. The field stayed empty for good. Both orders run here on the real clock tick (0x55BD0), for every
period, on the game of 2004 (where the fault is shown) and with the repair; then MyCareer's Supersim, which now runs at normal
speed while such a limit runs and until the first play of a period is called."""
import struct
import unittest

from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core import nfl2k5_overtime as overtime
from mod_editor.core import nfl2k5_show_block_guard as guard
from tests.mod_editor.test_b81_ot_show_block import HAVE_UC, Machine, _retail

EVENT, LIMIT, STATE, KIND, PERIOD, STEP = 0xE602C8, 0xE602CC, 0xE602B8, 0xE602B4, 0xE602C4, 0xB71D0C
SCORES = {0xE5FC28: 0x03009000, 0xE5FC68: 0x03009100}
WAITS, PLAY_CALL, HALFTIME = 0x15, 0xB, 9


class Clock(Machine):
    """The clock tick and what it calls; the period start, halftime and the overtime toss are recorded, with what they set."""
    STUBS = {**Machine.STUBS, 0xAF260: ("state_change", 0), 0x9F8F0: ("halftime", 0), 0x9F780: ("toss", 0), 0x9F940: ("period", 0)}

    def __init__(self, xbe, period, scores=(7, 3)):
        self.STUBS = dict(self.STUBS)
        super().__init__(xbe)
        for (at, record), score in zip(SCORES.items(), scores):
            self.put(at, record)
            self.put(record, score)
        self.put(PERIOD, period)
        self.put(KIND, 4)
        self.put(STEP, struct.unpack("<I", struct.pack("<f", 1.0))[0])
        self.over(period)

    def over(self, period):
        self.call(0xB8A00, ecx=period)                         # the game's own way into "quarter over"

    def tick(self, n=1):
        for _ in range(n):
            before = len(self.calls)
            self.call(0x55BD0)
            for name, ecx, *_ in self.calls[before:]:
                if name == "period":                           # what 0x9F940 leaves: the next period, waiting for a play call
                    self.put(PERIOD, ecx)
                    self.put(STATE, PLAY_CALL)
                    self.put(EVENT, 0)

    def scene(self):
        self.call(0x1F7DF0, ecx=2)

    def did(self):
        return [(name, ecx) if name == "period" else name for name, ecx, *_ in self.calls if name in ("period", "halftime", "toss")]


@unittest.skipUnless(HAVE_UC and _retail() is not None, "Unicorn and the pinned retail USA XBE are required")
class AQuarterEndsOnce(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = _retail()
        cls.fixed = guard.apply(cls.retail)[0]
        cls.modern = overtime.apply(cls.fixed)[0]

    def test_the_limit_first_and_the_scene_late(self):
        for period, scores, old in ((1, (7, 3), ["halftime"]), (1, (0, 0), ["halftime"]), (3, (7, 7), ["toss"]), (3, (7, 3), [])):
            for name, xbe, late in (("2004", self.retail, old), ("repaired", self.fixed, []), ("overtime", self.modern, [])):
                with self.subTest(period=period, scores=scores, program=name):
                    m = Clock(xbe, period, scores)
                    self.assertEqual((m.word(STATE), m.word(EVENT)), (WAITS, 0x16))
                    m.tick(100)
                    self.assertEqual(m.did(), [])
                    m.tick()
                    self.assertEqual(m.did(), [("period", period + 1)])
                    m.tick(6)
                    m.scene()                                  # six game seconds later, as in the stopped game
                    m.tick(3)
                    self.assertEqual(m.did(), [("period", period + 1)] + late)
                    self.assertEqual((m.word(EVENT), m.word(PERIOD), m.word(STATE)), (0, period + 1, PLAY_CALL))

    def test_a_late_scene_in_overtime(self):
        """After regulation the toss (0x9F780) has begun overtime, or a tied overtime period the next one: a late event took the
        game of 2004 one period on while the scores were equal; now it does nothing."""
        for period in (5, 6, 7):
            for scores, old in (((10, 10), [("period", period + 1)]), ((13, 10), [])):
                for name, xbe, late in (("2004", self.retail, old), ("repaired", self.fixed, []), ("overtime", self.modern, [])):
                    for state in (PLAY_CALL, 0xD, 0xE):
                        with self.subTest(period=period, scores=scores, program=name, state=state):
                            m = Clock(xbe, period, scores)
                            m.put(STATE, state)
                            m.put(EVENT, 0)
                            m.scene()
                            m.call(0x55BD0) if state != 0xE else m.call(0xB8B30)      # in play the tick goes on into the play
                            self.assertEqual(m.did(), late)

    def test_the_scene_first(self):
        for period in (1, 3):
            for name, xbe in (("2004", self.retail), ("repaired", self.fixed), ("overtime", self.modern)):
                with self.subTest(period=period, program=name):
                    m = Clock(xbe, period)
                    m.tick(9)
                    m.scene()
                    m.tick(200)
                    self.assertEqual(m.did(), [("period", period + 1)])

    def test_every_other_end_of_a_period_is_the_one_of_2004(self):
        for period in range(1, 8):
            for scores in ((7, 3), (3, 7), (10, 10)):
                for mode in (0, 2, 5, 6, 7):
                    for first in ("scene", "limit"):
                        seen = []
                        for xbe in (self.retail, self.fixed):
                            m = Clock(xbe, period, scores)
                            m.put(0xE5FF80, mode)
                            if first == "scene":
                                m.scene()
                            m.tick(1 if first == "scene" else 101)
                            seen.append((m.did(), m.word(EVENT), m.word(STATE), m.word(PERIOD), m.word(KIND)))
                        with self.subTest(period=period, scores=scores, mode=mode, first=first):
                            self.assertEqual(seen[1], seen[0])

    def test_the_half_waits_in_its_own_state(self):
        for xbe in (self.retail, self.fixed):
            m = Clock(xbe, 2)
            self.assertEqual((m.word(STATE), m.word(EVENT)), (HALFTIME, 0x17))
            m.scene()
            m.tick(3)
            self.assertEqual((m.did(), m.word(STATE), m.word(EVENT)), ([], HALFTIME, 0))


class Whole(Clock):
    """The same, begun by the game's own check at 0:00 (0x157D40, every tick) instead of by hand."""
    STUBS = {**Clock.STUBS, 0xA2970: ("end", 0), 0xFC6E0: ("horn", 0), 0x9F8E0: ("zero", 0), 0xA0190: ("two_minutes", 0), 0xAF4F0: ("stop", 0),
             0x1587B0: ("s1", 0), 0x1587C0: ("s2", 0), 0x1587D0: ("s3", 0), 0x1587E0: ("s4", 0)}
    CLOCK, FLAGS = 0x03009400, 0xE602FC

    def over(self, period):
        self.put(0xE6028C, self.CLOCK)
        self.put(self.CLOCK + 0x10, 0)
        self.put(self.CLOCK + 0x18, 0)
        self.put(EVENT, 0)

    def check(self):
        """One look at the clock; True: the period is over and what comes now is set (0xB8A60, the only caller of 0xB8A00)."""
        before = len(self.calls)
        self.call(0x157D40)
        for name, ecx, *_ in self.calls[before:]:
            if name == "end":
                self.call(0xB8A60, ecx=ecx)
                return True
        return False


@unittest.skipUnless(HAVE_UC and _retail() is not None, "Unicorn and the pinned retail USA XBE are required")
class EveryRealEndGetsThrough(unittest.TestCase):
    """The other way round: a real end that is refused would stop the game for good. From 0:00 in every state, period, kind of
    play, score, mode and with an untimed down due: the repaired game ends the same periods in the same way as that of 2004."""
    @classmethod
    def setUpClass(cls):
        cls.programs = _retail(), guard.apply(_retail())[0]
        cls.modern = overtime.apply(cls.programs[1])[0]

    def test_from_every_state(self):
        ended = {}
        for period in range(1, 8):
            for scores in ((7, 3), (10, 10)):
                for kind in range(5):
                    for flags in (0, 0x80):
                        for state in range(0x16):
                            seen = []
                            for m in self.machines(period, scores):
                                m.put(KIND, kind)
                                m.put(m.FLAGS, flags)
                                m.put(STATE, state)
                                over = m.check()
                                waits = m.word(STATE), m.word(EVENT)
                                if m.word(EVENT) == 0x16:
                                    self.assertEqual(m.word(STATE), WAITS)
                                m.scene() if over and waits == (WAITS, 0x16) else None
                                m.tick()
                                seen.append((over, waits, m.did(), m.word(STATE), m.word(PERIOD), m.word(EVENT)))
                            self.assertEqual(seen[1], seen[0], (period, scores, kind, flags, state))
                            if seen[1][0]:
                                ended.setdefault((period, scores[0] == scores[1]), set()).add((seen[1][1], tuple(seen[1][2])))
        on = lambda p: {((WAITS, 0x16), (("period", p),))}
        self.assertEqual({k: v for k, v in ended.items() if k[0] in (1, 3)}, {(1, False): on(2), (1, True): on(2), (3, False): on(4), (3, True): on(4)})
        self.assertEqual((ended[2, False], ended[2, True]), ({((HALFTIME, 0x17), ())},) * 2)
        self.assertEqual(ended[4, True], {((WAITS, 0x16), ("toss",))})
        for period in (5, 6, 7):
            self.assertEqual(ended[period, True], on(period + 1))
        for period in (4, 5, 6, 7):                            # decided: the end of the game has its own event
            self.assertLessEqual({w for w, _ in ended[period, False]}, {(WAITS, 0x19)})

    def machines(self, period, scores):
        return [self.fresh(i, period, scores) for i in range(2)]

    def fresh(self, i, period, scores):
        cache = self.__dict__.setdefault("cache", {})
        m = cache.get(i) or cache.setdefault(i, Whole(self.programs[i], period, scores))
        m.calls.clear()
        for (at, record), score in zip(SCORES.items(), scores):
            m.put(record, score)
        m.put(PERIOD, period)
        m.put(LIMIT, 0)
        m.over(period)
        return m

    def test_an_interrupted_wait_begins_again(self):
        """Should anything take the game out of the waiting state (a time out's 0x13, a play call), the clock still stands at 0:00
        and the next look at it ends the quarter again: no quarter hangs on one event."""
        for xbe in (self.programs[1], self.modern):
            for state in (0xB, 0xC, 0xD, 0xF, 0x13):
                m = Whole(xbe, 1)
                m.put(STATE, 0xC)
                self.assertTrue(m.check())
                m.tick(5)
                self.assertFalse(m.check())                    # it waits, once
                m.put(STATE, state)
                m.put(EVENT, 0)
                m.scene()                                      # the scene's event finds no waiting state
                m.tick()
                self.assertEqual(m.did(), [])
                self.assertTrue(m.check())
                m.tick(101)
                self.assertEqual(m.did(), [("period", 2)])


@unittest.skipUnless(HAVE_UC and _retail() is not None, "Unicorn and the pinned retail USA XBE are required")
class SupersimWaitsForTheScene(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = mode.apply(_retail())[0]

    def machine(self):
        from tests.nfl2k5_supersim_scheduler import Machine as SchedulerMachine
        return SchedulerMachine(self.payload)

    def updates(self, m):
        before = m.counts["updates"]
        m.presented_frame()
        return m.counts["updates"] - before

    def test_no_haste_while_a_limit_runs(self):
        with self.machine() as m:
            m.setup()
            m.absent()
            for state in (14, 15, 18, 19, 20):
                m.put(STATE, state)
                for event in (0x16, 0x17, 0x18, 0x19):
                    m.put(EVENT, event)
                    with self.subTest(state=state, event=event):
                        self.assertEqual(self.updates(m), 1)
                m.put(EVENT, 0)
                self.assertEqual(self.updates(m), 8)
            m.put(STATE, WAITS)                                # and never in "quarter over" itself
            self.assertEqual(self.updates(m), 1)

    def test_the_first_play_of_a_period_is_called_at_normal_speed(self):
        with self.machine() as m:
            m.setup()
            m.absent()
            clock, whole = m.get(0xE6028C) + 16, m.get(0xE602B0)
            for state, left, frames in ((11, whole, 1), (12, whole, 8), (13, whole, 8), (14, whole, 8), (11, whole - 1, 8)):
                m.put(STATE, state)
                m.put(clock, left)
                with self.subTest(state=state, left=left):
                    self.assertEqual(self.updates(m), frames)


if __name__ == "__main__":
    unittest.main()
