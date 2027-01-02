"""b780 b-clock: the game's own clock routines replayed (Unicorn) before and after nfl2k5_cpu_clock2.

Bounded instruction replays of the real USA routines with supplied game state; no game boot. Supplied: the kicker's
field-goal range (50 yards, as in test_b778_ai4_cpu_clock), the team, score, clock and down records, the selector
PLAY slots (Take Knee, Spike Ball, field goal and punt PLAYs with their retail header bits). Everything else, the
time-needed estimate, urgency, hurry, onside, snap delay, timeout poll, kneel, late window and the owner's code, runs
natively. What the replays prove is listed per test; game play itself is the job report's emulator gates.
"""
from pathlib import Path
import itertools
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import build_choices, nfl2k5_cpu_clock2 as clock2  # noqa: E402
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe  # noqa: E402

try:
    from tests.nfl2k5_cpu_money_downs_native import Machine, x86
except ImportError:      # pragma: no cover - Unicorn missing
    Machine = None

STUB, SCRATCH = 0x3200100, 0x3100800
TIMEOUT_FLAGGED = 0x188722          # 0x1885F0's request tail: the CPU will call a timeout
SEL, PLAYS = 0x3017000, 0x3018000
NORMAL, KNEEL, SPIKE, FG, PUNT = (PLAYS + i * 0x100 for i in range(5))
HEADERS = {NORMAL: 0x08000400, KNEEL: 0x08408400, SPIKE: 0x08402400, FG: 0x0804850C, PUNT: 0x0802848A}
OBJ = 0x3016000


def _bits(value):
    return struct.unpack("<I", struct.pack("<f", value))[0]


class Replay:
    """Small wrappers around the money-downs fixture (offense = home team object)."""

    def __init__(self, payload):
        self.m = Machine(payload)
        self.m.supply_fg_range(50)

    def st0(self):
        m = self.m
        m.uc.mem_write(STUB, b"\xd9\x1d" + struct.pack("<I", SCRATCH) + b"\xc3")
        m.run(STUB, count=10)
        return m.readf(SCRATCH)

    def records(self):
        """The home / away score records (the game points 0xE5FC28 / 0xE5FC68 at them at start-up, 0x55E9F); the
        fixture's home-team copy in configure overwrites both, and the overtime window compares the two scores."""
        m = self.m
        m.u32(0xE5FC28, m.OFFMETA)
        m.u32(0xE5FC68, m.DEF + 0x200)

    def estimate(self, team, state):
        m = self.m
        m.configure(**state)
        self.records()
        m.run(0x20A4D0, args=(team,), count=20000)
        return self.st0()

    def prepare(self, state, *, warned=True, mode=7):
        m = self.m
        m.u32(0xE5FF80, mode)
        m.u32(0xE60284, m.DEF)
        m.u32(m.GAME + 0x500 + 0x18, 0)          # default to a running game clock for each independent replay
        # As the native pre-snap store 0x20AC70 does: the offense's estimate is stored before the defense's is made
        # (a tied defense's branch of 0x20A4D0 reads it), so no estimate depends on the previous replay's state.
        offense = self.estimate(m.HOME, state)
        m.f32(0xBF1240, offense)
        defense = self.estimate(m.DEF, state)
        m.configure(**state)
        m.f32(0xBF1240, offense)
        m.f32(0xBF1480, defense)
        m.f32(0xE602AC, 40)
        m.u32(0xE602FC, 0x20 if warned else 0)
        m.u32(0xE5FF80, mode)
        for team, sel in ((m.HOME, m.HOME + 0x100), (m.DEF, m.DEF + 0x300)):
            m.u32(team + 0xC, sel)
            m.u32(sel + 0x24, 0)
        m.u32(m.DEF + 0x30, 0)
        m.u32(m.DEF + 8, m.DEF + 0x200)
        m.u32(m.OFFMETA + 0x14, 1)
        m.u32(m.DEF + 0x200 + 0x14, 1)
        self.records()
        return offense, defense

    def flag(self, va, **registers):
        self.m.run(va, count=50000, **registers)
        return self.m.uc.reg_read(x86.UC_X86_REG_EAX) & 0xFF

    def urgency(self, team, seconds, estimate):
        self.m.run(0x2079B0, ecx=team, args=(_bits(seconds), _bits(estimate)), count=20000)
        return self.st0()

    def timeout(self, team):
        return self.m.run(0x1885F0, ecx=team, stop_at=TIMEOUT_FLAGGED, count=200000) == TIMEOUT_FLAGGED

    def books(self, current):
        m = self.m
        m.u32(m.HOME + 0xC, SEL)
        for play, header in HEADERS.items():
            m.u32(play + 4, header)
        for offset, play in ((0xC, current), (0x30, KNEEL), (0x2C, SPIKE), (0x3C, FG), (0x40, PUNT)):
            m.u32(SEL + offset, play)
        m.u32(SEL + 0x24, 0)

    def snap_delay(self, *, quarter, seconds, margin, play=NORMAL, urgency=0.0, play_clock=30.0):
        m = self.m
        m.configure(down=1, quarter=quarter, seconds=seconds, score_margin=margin, own_yard=40, distance=10, home=True,
                    quarter_seconds=900)
        self.books(play)
        m.f32(SEL + 0xC4, urgency)
        m.u32(OBJ + 0x38, m.HOME)
        m.u32(OBJ + 0xC, OBJ + 0x80)
        m.u32(OBJ + 0x80, 0xFFFFFFFF)            # CPU controller
        m.f32(m.GAME + 0x600 + 0x10, play_clock)
        m.u32(m.GAME + 0x500 + 0x18, 0)          # game clock running
        m.seed(3)
        m.run(0x2D3360, ecx=OBJ, edx=0, count=50000)
        return self.st0()

    def kneel(self, *, quarter, seconds, own_yard, margin, down, defense_timeouts, play_clock=40.0, running=True):
        self.prepare(dict(down=down, quarter=quarter, seconds=seconds, score_margin=margin, own_yard=own_yard,
                          distance=10, home=True, quarter_seconds=900, timeouts=defense_timeouts))
        self.m.f32(self.m.GAME + 0x600 + 0x10, play_clock)
        self.m.u32(self.m.GAME + 0x500 + 0x18, 0 if running else 2)
        return self.flag(0x206F10)

    def runoff(self, *, quarter, seconds, down, defense_timeouts, play=KNEEL, state=18, running=True, warned=True):
        m = self.m
        m.configure(down=down, quarter=quarter, seconds=seconds, score_margin=7, own_yard=40, distance=10, home=True,
                    quarter_seconds=900, timeouts=defense_timeouts)
        self.books(play)
        m.u32(0xE602FC, 0x20 if warned else 0)    # two-minute warning given
        m.u32(0xA83A18, 3)
        m.u32(0xE602B8, state)
        m.f32(0xE602AC, 40)
        m.u32(m.GAME + 0x500 + 0x18, 0 if running else 2)
        m.u32(m.GAME + 0x500, 0)
        m.run(0x189080, stop_at=0x189086, count=5000)
        return m.readf(m.GAME + 0x510), m.get(m.GAME + 0x518) & 6


@unittest.skipUnless(Machine is not None, "Unicorn is required for bounded instruction replay")
class ClockReplays(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        retail = retail_xbe()
        cls.retail = Replay(retail)
        cls.clock = Replay(clock2.apply(retail)[0])
        cls.overtime = Replay(clock2.apply(retail, overtime=True)[0])

    def both(self, fn, *args, **kwargs):
        return fn(self.retail, *args, **kwargs), fn(self.clock, *args, **kwargs)

    def test_two_scores_down_gets_the_estimate_and_urgency_from_ten_minutes(self):
        """Down 16, two touchdowns and two conversions can tie. Down 17 still takes three possessions."""
        def offense_estimate(r, seconds, margin, quarter_seconds=420):
            return r.prepare(dict(down=1, quarter=4, seconds=seconds, score_margin=margin, own_yard=25, distance=10,
                                  home=True, quarter_seconds=quarter_seconds))[0]
        for margin, native in ((-9, 281.25), (-14, 281.25), (-15, 281.25), (-16, 281.25), (-17, 420.0)):
            for seconds in (600, 420, 330):
                self.assertEqual(self.both(offense_estimate, seconds, margin), (0.0, native), (margin, seconds))
            self.assertEqual(self.both(offense_estimate, 660, margin), (0.0, 0.0), margin)
            self.assertEqual(self.both(offense_estimate, 270, margin), (420.0 if margin == -16 else native, native), margin)
        # 15-minute quarters: the three-score estimate is not capped, and the window still opens at 10:00
        for margin, native in ((-9, 281.25), (-16, 281.25), (-17, 421.875)):
            self.assertEqual(self.both(offense_estimate, 600, margin, 900), (0.0, native), margin)
            self.assertEqual(self.both(offense_estimate, 660, margin, 900), (0.0, 0.0), margin)
            self.assertEqual(self.both(offense_estimate, 270, margin, 900), (421.875 if margin == -16 else native, native), margin)
        for margin in (-8, -3, 0, 7):
            for seconds in (600, 420, 330):
                self.assertEqual(self.both(offense_estimate, seconds, margin), (0.0, 0.0), (margin, seconds))
        u = {}
        for seconds in (420, 390, 330):
            self.clock.prepare(dict(down=1, quarter=4, seconds=seconds, score_margin=-14, own_yard=25, distance=10,
                                    home=True, quarter_seconds=420))
            u[seconds] = self.clock.urgency(self.clock.m.HOME, seconds, 281.25)
        self.assertAlmostEqual(u[390], 1.5 - 390 / 281.25, places=4)
        self.assertAlmostEqual(u[330], 1.5 - 330 / 281.25, places=4)
        self.assertGreater(u[330], u[390])
        self.retail.prepare(dict(down=1, quarter=4, seconds=330, score_margin=-14, own_yard=25, distance=10, home=True,
                                 quarter_seconds=420))
        self.assertEqual(self.retail.urgency(self.retail.m.HOME, 330, 281.25), 0.0)     # retail: not late yet

    def test_hurry_starts_earlier_and_onside_kicks_do_not(self):
        def hurry(r, seconds, margin):
            r.prepare(dict(down=1, quarter=4, seconds=seconds, score_margin=margin, own_yard=25, distance=10,
                           home=True, quarter_seconds=420))
            return r.flag(0x2077C0, ecx=r.m.HOME)

        def onside(r, seconds, margin):
            r.prepare(dict(down=1, quarter=4, seconds=seconds, score_margin=margin, own_yard=35, distance=10,
                           home=True, quarter_seconds=420))
            return r.flag(0x206EB0)
        self.assertEqual(self.both(hurry, 420, -14), (0, 1))
        self.assertEqual(self.both(hurry, 400, -14), (0, 1))
        self.assertEqual(self.both(hurry, 420, -8), (0, 0))
        self.assertEqual(self.both(hurry, 240, -14), (1, 1))
        for seconds, margin in ((360, -14), (330, -14), (500, -17)):
            self.assertEqual(self.both(onside, seconds, margin), (0, 0), (seconds, margin))
        self.assertEqual(self.both(onside, 280, -14), (1, 1))

    def asks(self, r, side, seconds, margin, *, down=1, quarter=4, chance=0, left=3, running=True):
        """Does the CPU club on that side ("D"efense or "O"ffense, behind by -margin) ask for a timeout at this dead ball? ``down``: the
        one to come; ``chance``: the three bits of the clock's fraction that decide how often (0 to 7)."""
        word = (_bits(seconds) & ~0x7FF) | chance << 8
        seconds = struct.unpack("<f", struct.pack("<I", word))[0]
        r.prepare(dict(down=down, quarter=quarter, seconds=seconds, score_margin=margin if side == "O" else -margin, own_yard=40,
                       distance=10, home=True, quarter_seconds=900, timeouts=left), warned=seconds <= 120)
        if not running:
            r.m.u32(r.m.GAME + 0x500 + 0x18, 2)
        return r.timeout(r.m.HOME if side == "O" else r.m.DEF)

    def test_hf812_a_trailing_defense_spreads_its_timeouts_like_real_coaches(self):
        """Up to 81.1: at every dead ball from 2:55 (5:00 when down 9 or more) by any margin, all three gone at 2:30 (player report,
        1/2). Real use 2024 to 2026: from about 2:50, 3:30 or 5:00 by the margin, at a quarter of the dead balls before second down and
        at 50 to 80 of 100 before the others, and none when three scores behind."""
        windows = {-1: 170, -3: 170, -4: 210, -8: 210, -9: 300, -16: 300}
        for margin, first in windows.items():
            for seconds in (126, 140, 155, 170, 171, 185, 210, 211, 250, 300, 301, 360):
                self.assertEqual(self.asks(self.clock, "D", seconds, margin), seconds <= first, (seconds, margin))
                self.assertFalse(self.asks(self.retail, "D", seconds, margin), (seconds, margin))
            for seconds in (121, 123, 125):                     # the two-minute warning is about to come
                self.assertFalse(self.asks(self.clock, "D", seconds, margin), (seconds, margin))
        for seconds in (30, 75, 118, 150, 250):
            for down, share in ((1, 5), (2, 2), (3, 5), (4, 5)):
                for margin in (-9, -16) if seconds > 210 else (-3, -8, -12):
                    self.assertEqual([self.asks(self.clock, "D", seconds, margin, down=down, chance=k) for k in range(8)],
                                     [k < share for k in range(8)], (seconds, down, margin))
        for seconds in (20, 60, 110, 150, 200, 280):
            for margin in (-17, -24):                           # a stop can't help any more
                self.assertFalse(self.asks(self.clock, "D", seconds, margin), (seconds, margin))
        for seconds in (60, 150):
            self.assertFalse(self.asks(self.clock, "D", seconds, -7, left=0))
            self.assertFalse(self.asks(self.clock, "D", seconds, -7, running=False))       # never with the clock stopped
            self.assertEqual(self.both(self.asks, "D", seconds, -7, quarter=2), (False, False))      # first half: the original game
        for margin, seconds in ((-3, 150), (-7, 130), (-7, 200), (-12, 126), (-12, 280)):           # the last one waits for 2:00
            self.assertEqual([self.asks(self.clock, "D", seconds, margin, left=n) for n in (0, 1, 2, 3)], [False, False, True, True])
        for margin in (-3, -7, -12):
            self.assertTrue(self.asks(self.clock, "D", 60, margin, left=1))

    def test_hf812_a_trailing_offense_keeps_its_timeouts_for_the_last_45_seconds(self):
        """The original game's offense, down 4 or more, asks at every dead ball in bounds from 2:00 (real offenses: about none before
        0:45)."""
        for margin in (-4, -7, -8, -12, -16):
            for seconds in (50, 80, 105):
                self.assertEqual(self.both(self.asks, "O", seconds, margin), (True, False), (seconds, margin))
            for seconds in (8, 25, 44):
                self.assertEqual(self.both(self.asks, "O", seconds, margin, chance=7), (True, True), (seconds, margin))
            self.assertEqual(self.both(self.asks, "O", 25, margin, running=False), (False, False))
        for margin in (-3, -1, 0, 3, 10):
            for seconds in (8, 25, 40, 80, 118, 150):
                retail, clock = self.both(self.asks, "O", seconds, margin)
                self.assertEqual(retail, clock, (seconds, margin))
        for seconds in (20, 80):
            self.assertEqual(self.both(self.asks, "O", seconds, -17), (True, False))

    def test_tied_and_leading_defenses_ask_as_before(self):
        for margin in (0, 1, 3, 8):
            for seconds in (45, 58, 90, 118, 150, 250):
                for down in (1, 4):
                    retail, clock = self.both(self.asks, "D", seconds, margin, down=down)
                    self.assertEqual(retail, clock, (seconds, margin, down))

    def test_b780_modes2_no_hopeless_field_goal(self):
        """Q22 (hunt7): the native field-goal test 0x20AF80 said kick on 4th down in Q4 down 9 with 5 s left (retail, v0.8
        and the RC). Now it says no when the offense is down 4 or more with 2:00 or less left in Q4; down 1 to 3, more
        time, other quarters and a lead keep the native answer."""
        def fg(r, seconds, margin, quarter=4, down=4):
            r.prepare(dict(down=down, quarter=quarter, seconds=seconds, score_margin=margin, own_yard=65, distance=10,
                           home=True, quarter_seconds=420, timeouts=0))
            return r.flag(0x20AF80)
        self.assertEqual(self.both(fg, 5, -9), (1, 0))                     # hunt7's case
        for seconds, margin in ((5, -4), (15, -8), (58, -9), (118, -17), (100, -4)):
            retail, clock = self.both(fg, seconds, margin)
            self.assertEqual(clock, 0, (seconds, margin))
            self.assertIn(retail, (0, 1))
        for seconds, margin, quarter in ((5, -3, 4), (15, -1, 4), (100, -3, 4), (125, -9, 4), (330, -4, 4),
                                         (5, -9, 2), (5, 3, 4)):
            self.assertEqual(*self.both(fg, seconds, margin, quarter=quarter), (seconds, margin, quarter))

    def test_b780_modes2_the_fourth_down_chooser_goes_for_it_with_modern2(self):
        """Q22: the in-game fourth-down category (0x20B180) with Modern 2 fourth downs. Modern 2's late rule hands the
        down-9 case back to the native code when the native Hail Mary call takes over, and the native code then asked
        the field-goal test first: category 0x13 (field goal) with 5 s left. With Modern CPU clock management it is a
        play from the offense's book. Modern 2 still recognizes its own guarded routine with this owner's hook in it."""
        from mod_editor.core import nfl2k5_cpu_money_downs as money, nfl2k5_xbe_space as space
        retail = retail_xbe()
        union, _ = space.apply(retail, money.REQUESTS + money.LATE_REQUESTS + clock2.REQUESTS, scaleout=True)
        modern2 = money.apply(union, level="modern2")[0]
        both = clock2.apply(modern2)[0]
        self.assertEqual((money.status(both), clock2.status(both)), ("applied", "applied"))
        def reaches(payload, seconds, margin, stop):
            """Run the chooser to ``stop``: 0x20B2BA is its field-goal branch, 0x20B1B1 the next test after a no."""
            m = Machine(payload)
            m.supply_fg_range(45)
            m.configure(down=4, own_yard=65, distance=10, score_margin=margin, quarter=4, seconds=seconds, timeouts=0)
            m.u32(0xBF16FC, 0)
            m.u32(0xBF1700, 0)
            m.seed(1)
            try:
                return m.run(0x20B180, ecx=m.OFF, stop_at=stop, count=10000) == stop
            except (AssertionError, x86_error):
                return False        # past the kick test the go branch needs the whole book (the fixture has none)
        from unicorn import UcError as x86_error  # noqa: N806
        kick, no_kick = 0x20B2BA, 0x20B1B1
        for seconds in (5, 10):
            self.assertTrue(reaches(modern2, seconds, -9, kick))               # the shipped field goal
            self.assertTrue(reaches(both, seconds, -9, no_kick))               # on to the punt and Hail Mary tests
            self.assertFalse(reaches(both, seconds, -9, kick))
        for payload in (modern2, both):                                       # down 3: Modern 2's tying kick stays
            m = Machine(payload)
            m.supply_fg_range(45)
            self.assertEqual(m.category(down=4, own_yard=65, distance=10, score_margin=-3, quarter=4, seconds=10,
                                        timeouts=0), 0x13)

    def test_b780_modes2_a_leading_defense_keeps_its_timeouts_in_the_last_40_seconds(self):
        """Q22 (hunt7): retail's leading CPU defense calls a timeout when the offense, down 1, is in field goal range,
        with 15 s left too, where it only gives the offense more snaps. Now none with 40 s or less; earlier, retail
        (time for its own answer). A trailing defense and the offense keep their rules."""
        def defense(r, seconds, margin=-1):
            r.prepare(dict(down=1, quarter=4, seconds=seconds, score_margin=margin, own_yard=65, distance=10,
                           home=True, quarter_seconds=420, timeouts=3), warned=True)
            return r.timeout(r.m.DEF)
        for seconds in (15, 30, 40):
            self.assertEqual(self.both(defense, seconds), (True, False), seconds)
        for seconds in (45, 58, 75, 118):
            self.assertEqual(self.both(defense, seconds), (True, True), seconds)
        for seconds in (15, 58):
            retail, clock = self.both(defense, seconds, 3)                  # the defense trails: unchanged here
            self.assertEqual(retail, clock, seconds)

    def test_no_computer_timeout_while_a_settled_clock_runs_out(self):
        """hf812: seen in the running game: down 21, the run-out of 0:53 stopped at 0:15 for a timeout of the computer's."""
        def defense(seconds, speed, margin):
            r = self.clock
            r.prepare(dict(down=1, quarter=4, seconds=seconds, score_margin=margin, own_yard=40, distance=10, home=True,
                           quarter_seconds=420, timeouts=3), warned=True)
            r.m.f32(r.m.GAME + 0x514, speed)
            try:
                return r.timeout(r.m.DEF)
            finally:
                r.m.f32(r.m.GAME + 0x514, 1.0)
        for seconds, margin in ((50, 14), (58, 3), (30, 7)):    # (down 17 or more it calls none at all)
            with self.subTest(seconds=seconds, margin=margin):
                self.assertTrue(defense(seconds, 1.0, margin))
                for speed in (2.0, 10.0, 30.0):
                    self.assertFalse(defense(seconds, speed, margin), speed)

    def snaps(self, replay, draws=150, **state):
        """Seconds left on the play clock (30 when the CPU lines up) at the snap, for that many draws of the game's random numbers."""
        seed, out = replay.m.seed, []
        try:
            for draw in range(draws):
                replay.m.seed = lambda *_, value=draw * 7919 + 11: seed(value)
                out.append(30.0 - replay.snap_delay(**state))
        finally:
            replay.m.seed = seed
        return out

    def test_leading_offense_uses_the_clock_by_lead_and_time(self):
        """hf812. Share of fourth-quarter snaps a leading CPU offense takes late (at most 6 s left), against real teams
        (nflverse 2024 to 2026: share of running-clock snap pairs 41+ s apart, between 41 % in a normal game and 84 % with the clock
        in full use). Up to 81.1 it was every snap from 5:00, 0.8 to 2.2 s left, with any lead, and none before."""
        if not build_choices.LEADING_CLUB_CLOCK:                          # the released rule
            for margin, seconds in itertools.product((2, 6, 12, 21), (750, 360, 290, 210, 100)):
                left = self.snaps(self.clock, 40, quarter=4, seconds=seconds, margin=margin, urgency=-.2)
                self.assertTrue(.79 < min(left) and max(left) < 2.21 if seconds < 300 else min(left) > 10., (margin, seconds))
            return
        real = {(2, 750): .14, (2, 510): .28, (2, 360): .30, (2, 270): 1., (2, 210): .86, (6, 750): .19, (6, 510): .26, (6, 360): .70,
                (6, 270): .91, (6, 210): 1., (12, 750): .35, (12, 510): .67, (12, 360): .95, (12, 270): 1., (12, 210): 1.,
                (21, 750): .56, (21, 510): .88, (21, 360): 1., (21, 270): 1., (21, 210): 1.}
        share = {}
        for (margin, seconds), want in real.items():
            left = self.snaps(self.clock, quarter=4, seconds=seconds, margin=margin, urgency=-.2)
            late = [x for x in left if x <= 6.01]
            share[margin, seconds] = len(late) / len(left)
            self.assertLess(abs(share[margin, seconds] - want), .30, (margin, seconds, share[margin, seconds], want))
            self.assertTrue(all(x >= .99 for x in left), (margin, seconds))
            if share[margin, seconds] == 1.:
                self.assertTrue(min(left) < 1.7 and max(left) > 5.3, (margin, seconds, min(left), max(left)))   # never one same second
        self.assertLess(sum(share[k] - real[k] for k in real) / len(real), .08)
        for seconds in (750, 510, 360, 270):                            # grows with the lead
            row = [share[margin, seconds] for margin in (2, 6, 12, 21)]
            self.assertEqual(row, sorted(row), seconds)

    def test_nobody_else_runs_the_clock_down(self):
        """Tied and trailing offenses at any time, and leading ones outside the fourth quarter, snap exactly as in the 2004 game."""
        for state in (dict(quarter=4, seconds=240, margin=-7, urgency=.5), dict(quarter=4, seconds=100, margin=-3, urgency=.8),
                      dict(quarter=4, seconds=240, margin=0), dict(quarter=4, seconds=100, margin=0), dict(quarter=4, seconds=700, margin=-1),
                      dict(quarter=1, seconds=100, margin=14), dict(quarter=2, seconds=100, margin=7), dict(quarter=3, seconds=100, margin=24)):
            new, retail = self.snaps(self.clock, 25, **state), self.snaps(self.retail, 25, **state)
            self.assertEqual(new, retail, state)
            self.assertGreater(min(new), 10., state)

    def test_kneel_and_kicks_keep_the_native_run_down(self):
        """The kneel, and a punt PLAY in the last 2:00 of a tied game, still go at 0.8 to 2.2 s; a leading punt follows the lead rule."""
        for state in (dict(quarter=4, seconds=200, margin=3, play=KNEEL, urgency=-1.), dict(quarter=4, seconds=100, margin=0, play=PUNT),
                      dict(quarter=2, seconds=100, margin=-3, play=PUNT)):
            new, retail = self.snaps(self.clock, 25, **state), self.snaps(self.retail, 25, **state)
            self.assertEqual(new, retail, state)
            self.assertTrue(.79 < min(new) and max(new) < 2.21, state)
        punt = self.snaps(self.clock, 60, quarter=4, seconds=100, margin=7, play=PUNT, urgency=-.5)
        self.assertTrue(.99 < min(punt) < 2. and 5. < max(punt) < 6.01 if build_choices.LEADING_CLUB_CLOCK else .79 < min(punt) and max(punt) < 2.21)

    def test_two_point_conversions_count_at_every_multiple_of_eight(self):
        """Q4 4:30, own 25, 15-minute quarters: each score is 140.625 s here. A deficit d needs ceil(d / 8) scores
        (two-point conversions included), so 16 and 24 no longer count an extra score; retail counts seven-point
        touchdowns and adds one."""
        def offense_estimate(r, margin):
            return r.prepare(dict(down=1, quarter=4, seconds=270, score_margin=margin, own_yard=25, distance=10,
                                  home=True, quarter_seconds=900))[0]
        cases = {-8: (1, 1), -9: (2, 2), -15: (2, 2), -16: (3, 2), -17: (3, 3), -23: (4, 3), -24: (4, 3), -25: (4, 4),
                 -31: (5, 4), -32: (5, 4), -33: (5, 5)}
        for margin, (retail, modern) in cases.items():
            with self.subTest(margin=margin):
                self.assertEqual(self.both(offense_estimate, margin), (retail * 140.625, modern * 140.625))

    def test_end_of_half_kneel(self):
        """hf812: only in the last 14 s and from its own 40 or deeper (81.1: from 60 s and its own half), and only when actual clock
        cycles can end the half. Real teams on first down there: 79 to 92 % under 10 s, 28 % at 10 to 20 s, 1 % at 30 to 60 s."""
        cases = {(13, 30, 7, 2, 2): (0, 1), (13, 30, 0, 1, 3): (0, 1), (8, 30, -3, 1, 3): (0, 1), (5, 40, 7, 2, 2): (0, 1),
                 (50, 40, 7, 1, 0): (0, 0), (50, 40, -3, 1, 1): (0, 0), (39, 30, 7, 2, 2): (0, 0), (20, 30, 7, 1, 0): (0, 0),
                 (13, 45, 7, 1, 0): (0, 0), (5, 5, 7, 2, 2): (0, 0), (110, 30, 7, 1, 0): (0, 0)}
        for (seconds, own, margin, down, tos), result in cases.items():
            self.assertEqual(self.both(Replay.kneel, quarter=2, seconds=seconds, own_yard=own, margin=margin, down=down,
                                       defense_timeouts=tos), result, (seconds, own, margin, down, tos))
        self.assertEqual(self.both(Replay.kneel, quarter=4, seconds=100, own_yard=30, margin=7, down=1,
                                   defense_timeouts=0), (1, 1))                       # Q4 stays native

    def test_stopped_third_down_respects_the_last_defensive_timeout(self):
        state = dict(quarter=2, seconds=14, own_yard=30, margin=0, down=3, running=False)
        self.assertEqual(self.clock.kneel(**state, defense_timeouts=1), 0)
        self.assertEqual(self.clock.kneel(**state, defense_timeouts=0), 1)
        self.assertEqual(self.clock.kneel(**dict(state, down=4), defense_timeouts=0), 0)

    def test_kneel_runoff(self):
        """After a Take Knee PLAY: the clock goes to 0:00 and stops only when the downs left can kneel it all out."""
        runs_out = ((4, 75, 1, 1), (4, 115, 1, 0), (2, 30, 2, 1), (4, 30, 3, 0))
        keeps = ((4, 75, 1, 2), (4, 125, 1, 0), (4, 30, 4, 0))
        for quarter, seconds, down, tos in runs_out:
            self.assertEqual(self.retail.runoff(quarter=quarter, seconds=seconds, down=down, defense_timeouts=tos),
                             (float(seconds), 0))
            self.assertEqual(self.clock.runoff(quarter=quarter, seconds=seconds, down=down, defense_timeouts=tos),
                             (0.0, 2), (quarter, seconds, down, tos))
        for quarter, seconds, down, tos in keeps:
            self.assertEqual(self.clock.runoff(quarter=quarter, seconds=seconds, down=down, defense_timeouts=tos),
                             (float(seconds), 0), (quarter, seconds, down, tos))
        for kwargs in (dict(play=SPIKE), dict(play=NORMAL), dict(running=False), dict(state=14)):
            result = self.clock.runoff(quarter=4, seconds=30, down=1, defense_timeouts=0, **kwargs)
            self.assertEqual(result[0], 30.0, kwargs)
        self.assertEqual(self.clock.runoff(quarter=3, seconds=30, down=1, defense_timeouts=0), (30.0, 0))
        # a two-minute warning still to come stops the clock once more: no runoff before it
        self.assertEqual(self.clock.runoff(quarter=4, seconds=115, down=1, defense_timeouts=0, warned=False), (115.0, 0))

    def test_kneel_runoff_counts_down_in_plain_sight_with_the_accelerated_clock(self):
        """hf812: with the accelerated clock in the build (its part stands in the call 0x158F87) the clock keeps its time and its
        speed word asks for the run-out, 2.0; that part then counts it down. The player's switch turned Off: nothing at all."""
        m = self.clock.m
        call, switch, speed = m.get(0x158F88), m.get(0xE60038), m.GAME + 0x514
        self.assertEqual(call, 0xFFFFEDB4)
        def ask(*, setting=20, before=1.0, down=1, **kwargs):
            m.u32(0x158F88, 0x1381234)
            m.u32(0xE60038, setting)
            m.f32(speed, before)
            try:
                left = self.clock.runoff(quarter=4, seconds=75, down=down, defense_timeouts=1, **kwargs)
                return left, m.readf(speed)
            finally:
                m.u32(0x158F88, call)
                m.u32(0xE60038, switch)
                m.f32(speed, 1.0)
        self.assertEqual(ask(), ((75.0, 0), 2.0))
        self.assertEqual(ask(setting=1), ((75.0, 0), 2.0))           # an older save: the build's own minimum
        self.assertEqual(ask(before=28.0), ((75.0, 0), 28.0))        # already on its way
        self.assertEqual(ask(setting=0), ((75.0, 0), 1.0))           # Off
        for kwargs in (dict(down=4), dict(play=SPIKE), dict(play=NORMAL), dict(running=False), dict(state=14)):
            self.assertEqual(ask(**kwargs)[1], 1.0, kwargs)

    def test_human_kneel_runoff_needs_a_fourth_quarter_lead(self):
        """b780 hunt7: a human offense that kneels in Q2, or tied or behind in Q4, may still call its own timeout and
        kick (the kneel that sets up a walk-off field goal), so the runoff that ended such a tied game at 1:10 is gone;
        a human kneel with a Q4 lead and every CPU kneel run off as before."""
        def human(r, *, quarter, seconds, margin, offense_timeouts=2, cpu=False):
            m = r.m
            m.configure(down=1, quarter=quarter, seconds=seconds, score_margin=margin, own_yard=75, distance=10,
                        home=True, quarter_seconds=420, timeouts=0, cpu=cpu)
            m.u32(m.OFFMETA + 4, offense_timeouts)      # the kneeling team's own timeouts; the defense has none
            m.u32(m.DEF + 0x204, 0)
            self.assertEqual(m.get(m.HOME + 0x30), 0 if cpu else 1)
            r.books(KNEEL)
            m.u32(0xE602FC, 0x20)
            m.u32(0xA83A18, 3)
            m.u32(0xE602B8, 18)
            m.f32(0xE602AC, 40)
            m.u32(m.GAME + 0x500 + 0x18, 0)
            m.u32(m.GAME + 0x500, 0)
            m.run(0x189080, stop_at=0x189086, count=5000)
            return m.readf(m.GAME + 0x510), m.get(m.GAME + 0x518) & 6
        keeps = ((4, 70, 0), (4, 70, -2), (4, 30, -7), (2, 40, 0), (2, 40, 7), (2, 25, -3))
        for quarter, seconds, margin in keeps:
            self.assertEqual(human(self.retail, quarter=quarter, seconds=seconds, margin=margin), (float(seconds), 0))
            self.assertEqual(human(self.clock, quarter=quarter, seconds=seconds, margin=margin), (float(seconds), 0),
                             (quarter, seconds, margin))
        for quarter, seconds, margin in ((4, 70, 3), (4, 30, 1), (4, 110, 14)):
            self.assertEqual(human(self.clock, quarter=quarter, seconds=seconds, margin=margin), (0.0, 2),
                             (quarter, seconds, margin))
        for quarter, seconds, margin in ((2, 40, 0), (2, 40, -3), (4, 70, 3)):
            self.assertEqual(human(self.clock, quarter=quarter, seconds=seconds, margin=margin, cpu=True), (0.0, 2),
                             (quarter, seconds, margin, "cpu"))

    def test_native_spike_rule_is_kept(self):
        """The retail spike predicate 0x207310 (used by 0x189D10 to run the book's Spike Ball) is unchanged."""
        def spike(r, seconds, own, margin, down, tos):
            r.prepare(dict(down=down, quarter=4, seconds=seconds, score_margin=margin, own_yard=own, distance=10,
                           home=True, quarter_seconds=900))
            r.m.u32(r.m.OFFMETA + 4, tos)
            return r.flag(0x207310)
        cases = {(35, 50, -4, 1, 0): 1, (35, 70, -4, 1, 0): 0, (12, 70, -4, 2, 0): 1, (12, 70, -4, 3, 0): 1,
                 (25, 60, -4, 2, 0): 0, (35, 50, -4, 1, 1): 0, (12, 80, -1, 2, 0): 1, (50, 40, -7, 1, 0): 1,
                 (12, 70, -4, 4, 0): 0}
        for state, result in cases.items():
            self.assertEqual(self.both(spike, *state), (result, result), state)

    def test_native_dead_ball_quick_play_runs_the_spike_ball_play(self):
        """0x189D10 (the CPU offense's dead-ball quick play): with 0:35 left, down 4, 1st down at midfield, no timeouts
        and the clock running, it commits 0x189270 with the book's Spike Ball PLAY (selector +0x2C, stored by 0x204C80)
        and the Clock formation (selector +0x44), before and after the owner."""
        CUR_FORM, CLOCK_FORM, LAST = PLAYS + 0x800, PLAYS + 0x900, PLAYS + 0xA00
        for r in (self.retail, self.clock):
            m = r.m
            r.prepare(dict(down=1, quarter=4, seconds=35, score_margin=-4, own_yard=50, distance=10, home=True,
                           quarter_seconds=900))
            m.u32(m.OFFMETA + 4, 0)                     # no timeouts left
            r.books(NORMAL)
            m.u32(SEL + 8, CUR_FORM)                    # current formation: an ordinary one
            m.u32(CUR_FORM + 4, 0)
            m.u32(SEL + 0x44, CLOCK_FORM)               # the Clock formation (Spike Ball / Take Knee)
            m.u32(SEL + 4, LAST)                        # the last call's record: an ordinary category
            m.u32(LAST + 4, 0)
            m.u32(m.HOME + 0x30, 0)                     # CPU
            m.u32(m.GAME + 0x500 + 0x18, 0)             # clock running
            at = m.run(0x189D10, ecx=m.HOME, stop_at=0x189270, count=200000)
            self.assertEqual(at, 0x189270)
            self.assertEqual(m.uc.reg_read(x86.UC_X86_REG_ECX), SPIKE)
            self.assertEqual(m.uc.reg_read(x86.UC_X86_REG_EDX), CLOCK_FORM)

    def test_overtime_window(self):
        """0x205FE0 itself: overtime counts as late only with the overtime choice, in franchise regular season
        (mode 7, period 5) or while the scores differ outside the playoffs; Q1-Q4 are unchanged."""
        def window(r, quarter, seconds, mode, margin):
            r.prepare(dict(down=1, quarter=quarter, seconds=seconds, score_margin=margin, own_yard=40, distance=10,
                           home=True, quarter_seconds=600), mode=mode)
            return r.flag(0x205FE0)
        cases = {(4, 200, 7, 0): (1, 1), (4, 400, 7, 0): (0, 0), (5, 200, 7, 0): (0, 1), (5, 400, 7, 0): (0, 0),
                 (5, 200, 6, 0): (0, 0), (5, 200, 5, -3): (0, 0), (5, 200, 4, 0): (0, 0), (5, 200, 4, -3): (0, 1),
                 (6, 200, 4, 3): (0, 1), (6, 200, 7, 0): (0, 0), (2, 100, 7, 0): (0, 0), (3, 100, 7, 0): (0, 0)}
        for state, (retail, overtime) in cases.items():
            self.assertEqual(window(self.retail, *state), retail, state)
            self.assertEqual(window(self.clock, *state), retail, state)          # main owner: overtime untouched
            self.assertEqual(window(self.overtime, *state), overtime, state)

    def test_overtime_census_of_the_late_window_callers(self):
        """The decision routines that ask 0x205FE0, replayed on overtime states. Without the overtime choice nothing
        changes; with it, playoffs and tied non-franchise games stay native, and where the end of overtime decides the
        game (franchise regular season, or another non-playoff mode while one team leads) every routine gives exactly
        the retail answer of the same state in the last 5:00 of Q4 (examples pinned below)."""
        def row(r, state, mode):
            out = {}
            offense, defense = r.prepare(state, mode=mode)
            out["estimate"] = (round(offense, 2), round(defense, 2))
            for name, va in (("hail", 0x206DD0), ("kneel", 0x206F10), ("spike", 0x207310), ("punt", 0x209CA0),
                             ("fg", 0x20AF80)):
                r.prepare(state, mode=mode)
                out[name] = r.flag(va)
            r.prepare(state, mode=mode)
            out["hurry"] = r.flag(0x2077C0, ecx=r.m.HOME)
            r.prepare(state, mode=mode)
            out["offense_timeout"] = r.timeout(r.m.HOME)
            r.prepare(state, mode=mode)
            out["defense_timeout"] = r.timeout(r.m.DEF)
            return out
        changed = []
        for mode, seconds, margin, own, down in itertools.product((7, 6, 4), (250, 100, 30, 10), (0, -3, 3, -7),
                                                                   (30, 65), (1, 4)):
            state = dict(down=down, quarter=5, seconds=seconds, score_margin=margin, own_yard=own, distance=4,
                         home=True, quarter_seconds=600, timeouts=2)
            retail, clock, overtime = (row(r, state, mode) for r in (self.retail, self.clock, self.overtime))
            self.assertEqual(clock, retail, (mode, state))
            if mode == 6 or (mode == 4 and margin == 0):
                self.assertEqual(overtime, retail, (mode, state))
            else:
                self.assertEqual(overtime, row(self.retail, dict(state, quarter=4), mode), ("as in Q4", mode, state))
            if overtime != retail:
                changed.append((mode, seconds, margin, own, down, retail, overtime))
        self.assertTrue(changed)
        self.assertEqual({c[0] for c in changed}, {4, 7})
        by_state = {c[:5]: (c[5], c[6]) for c in changed}
        # trailing by 3 on fourth down at 1:40 of franchise overtime: retail punts, the overtime rules go for it
        retail, overtime = by_state[(7, 100, -3, 30, 4)]
        self.assertEqual((retail["punt"], overtime["punt"]), (1, 0))
        # trailing by 7 on fourth down in field-goal range: retail kicks, the overtime rules do not
        retail, overtime = by_state[(7, 100, -7, 65, 4)]
        self.assertEqual((retail["fg"], overtime["fg"]), (1, 0))
        # tied with 1:40 left, 1st down at its own 30: the offense hurries (its estimate 65.62 s is now live), and the
        # defense keeps its timeouts, as in Q4: a tied defense's native estimate asks for the ball back only when the
        # offense will punt or is in field-goal range, so here it is 0 and the predicate 0x207050 (t < E) says no
        retail, overtime = by_state[(7, 100, 0, 30, 1)]
        self.assertEqual((retail["hurry"], overtime["hurry"]), (0, 1))
        self.assertEqual(overtime["estimate"], (65.62, 0.0))
        self.assertEqual((retail["defense_timeout"], overtime["defense_timeout"]), (False, False))
        # tied on 4th down at its own 30 (the offense punts) or 1st down in field-goal range: the defense needs the
        # ball back (E 140.625 + 35 s) and calls its timeouts, as in Q4
        for key in ((7, 100, 0, 30, 4), (7, 100, 0, 65, 1)):
            retail, overtime = by_state[key]
            self.assertEqual(overtime["estimate"][1], 175.62, key)
            self.assertEqual((retail["defense_timeout"], overtime["defense_timeout"]), (False, True), key)


if __name__ == "__main__":
    unittest.main()
