"""Beta 81 game outcomes: execute the simulated-outcomes page (home field and form, two-point chart, tie roll) on
synthetic simulator state, and install it on a real standard executable.

Native classes run the shipped page and assert the new behaviour; each also runs the retail bytes on the same state and
asserts they behave differently, so the tests fail on the old code.  The executable checks use
``NFL2K5_B81_SIM_OUTCOMES_XBE`` (a built beta 81 standard default.xbe; the combined calibration's frozen candidate) or,
failing that, ``B81_HISTORY_POOL_FULL_XBE`` (the same file in the b81 environment), and ``NFL2K5_RETAIL_XBE``.
"""
from __future__ import annotations

import math
import os
import struct
from unittest import mock
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_sim_outcomes as so
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC

ROOT = Path(__file__).resolve().parents[2]
PAGE = 0x1000
PAGE_VA = 0x1534000
STACK = 0x00200000
RETURN = 0x00300000          # a fake caller of 0x106480 / 0x103260
COMMIT_RESUME = so.COMMIT_RESUME
TIES_ROLL, TIES_SKIP = so.TIES_SITE + 5, so.TIES_SKIP
# 0x100F00 (retail): cvttss2si eax, [esp+4] ; ret 4
FLOAT_TO_INT = bytes.fromhex("f30f2c442404c20400")
# The retail two-point chooser 0x103260..0x1032EF (144 bytes, its jump tables and padding included), for the failing-first comparison.
RETAIL_TRY = bytes.fromhex(
    "51a19c71a900e895efffffd95c2400a1a071a900e887efffffd86c240051d91c24e87adcffff83c00983f80e771e0fb680dc32"
    "1000ff2485d03210008b0df071a90033c083f9030f94c059c3b9a0fce500e8da58f4ffd81d40fe4e00dfe0f6c4057a07b80100"
    "000059c333c059c38bff9c321000ca321000ac3210000002020200010200010200020200009090909090")


def f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def mix32(h):
    h &= 0xFFFFFFFF
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & 0xFFFFFFFF
    h ^= h >> 16
    return h


def model_factors(season, week, home, away, w0, w1, edge=so.HOME_EDGE, sigma=so.FORM_SIGMA):
    """The page's fixture rule in Python (DESIGN.txt, simulated outcomes): (home factor, away factor)."""
    key = mix32((season * so.GOLDEN) & 0xFFFFFFFF ^ week)
    key = mix32(key ^ home)
    key = mix32(key ^ away)
    seed = mix32(mix32(key ^ w0) ^ w1)
    out = []
    for tag, scale in ((so.HOME_TAG, 1 + edge), (so.AWAY_TAG, 1 - edge)):
        h = mix32(seed ^ tag)
        z = (sum((h >> s) & 0xFF for s in (0, 8, 16, 24)) - so.IRWIN_HALL_MEAN) * f32(sigma / so.IRWIN_HALL_SD)
        m = f32(f32(1.0 + z) * f32(scale))
        out.append(min(max(m, f32(so.M_LOW)), f32(so.M_HIGH)))
    return out


class _Machine:
    def __init__(self, page):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
        from unicorn import x86_const as x
        self.x = x
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.mapped = set()
        self.put(PAGE_VA, page)
        self.map(so.STATE_VA, PAGE)
        self.map(STACK - 0x4000, 0x8000)
        self.map(RETURN, 16)
        self.map(0x00A96000, 0x2000)
        self.map(0x00E57000, 0x1000)
        self.map(0x00E5F000, 0x1000)
        self.put(0x00100F00, FLOAT_TO_INT)
        # 0x102200 stand-in: eax = side summary -> st0 = that side's score (floats at 0xA97300 / 0xA97304)
        stub = (bytes.fromhex("3d") + struct.pack("<I", so.HOME_SIDE) + bytes.fromhex("7507")
                + bytes.fromhex("d905") + struct.pack("<I", 0xA97300) + b"\xc3"
                + bytes.fromhex("d905") + struct.pack("<I", 0xA97304) + b"\xc3")
        self.put(0x00102200, stub)
        self.put(so.KR_TOUCHBACK_SITE, b"\xd8")     # revision 3's gate: the kick rules' spots are not installed
        self.put(so.DK_LAUNCH_SITE, b"\x83")
        for at in (COMMIT_RESUME, TIES_ROLL, TIES_SKIP):
            self.map(at, 1)
        self.reg("ESP", STACK)

    def map(self, at, size):
        for page in range(at & ~(PAGE - 1), at + size, PAGE):
            if page not in self.mapped:
                self.uc.mem_map(page, PAGE)
                self.mapped.add(page)

    def put(self, at, raw):
        self.map(at, len(raw))
        self.uc.mem_write(at, bytes(raw))

    def u32(self, at, value):
        self.put(at, struct.pack("<I", value & 0xFFFFFFFF))

    def f(self, at, value):
        self.put(at, struct.pack("<f", value))

    def get_f(self, at):
        return struct.unpack("<f", bytes(self.uc.mem_read(at, 4)))[0]

    def get_u32(self, at):
        return struct.unpack("<I", bytes(self.uc.mem_read(at, 4)))[0]

    def reg(self, name, value=None):
        register = getattr(self.x, "UC_X86_REG_" + name)
        if value is None:
            return self.uc.reg_read(register)
        self.uc.reg_write(register, value & 0xFFFFFFFF)

    def run(self, start, stops):
        from unicorn import UC_HOOK_CODE
        landed = []

        def stop(uc, address, size, user):
            landed.append(address)
            uc.emu_stop()
        hooks = [self.uc.hook_add(UC_HOOK_CODE, stop, begin=at, end=at) for at in stops]
        self.uc.emu_start(start, 0xFFFFFFFF, count=5000)
        for hook in hooks:
            self.uc.hook_del(hook)
        assert landed, "the routine did not reach any stop address"
        return landed[0]


def _fixture(m, season=2, week=5, home=0x00B10000, away=0x00B10200, w0=0x12345678, w1=0x9ABCDEF0):
    m.u32(so.SEASON, season)
    m.u32(so.WEEK, week)
    m.u32(so.HOME_SIDE, home)
    m.u32(so.AWAY_SIDE, away)
    m.u32(so.MATCH_WORDS[0], w0)
    m.u32(so.MATCH_WORDS[1], w1)
    m.u32(so.SIM_RECORD, 0x00E53800)
    return model_factors(season, week, home, away, w0, w1)


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the page")
class CommitHook(unittest.TestCase):
    """0x106480's entry: the offense's positive gain short of the goal line times its game factor."""

    def commit(self, m, gain, *, side=0, kind=0, line=50.0):
        m.u32(so.SIM_KIND, kind)
        m.u32(so.SIM_OFFENSE, so.HOME_SIDE if side == 0 else so.AWAY_SIDE)
        m.f(so.SIM_LINE_TO_GOAL, line)
        m.reg("ESP", STACK - 8)
        m.u32(STACK - 8, RETURN)
        m.f(STACK - 4, gain)
        landed = m.run(PAGE_VA + so.labels()["commit"], [COMMIT_RESUME, RETURN])
        self.assertEqual(landed, COMMIT_RESUME)
        self.assertEqual(m.reg("ECX"), 0x00E53800, "the replayed first instruction")
        self.assertEqual(m.reg("ESP"), STACK - 8, "the stack is as the caller left it")
        return m.get_f(STACK - 4)

    def test_home_and_away_factors_follow_the_rule(self):
        m = _Machine(so.code_for(PAGE_VA))
        home, away = _fixture(m)
        self.assertAlmostEqual(self.commit(m, 10.0, side=0), f32(10.0 * home), places=4)
        self.assertAlmostEqual(self.commit(m, 10.0, side=1), f32(10.0 * away), places=4)
        self.assertEqual(m.get_u32(so.STATE_VA + so.S_FIXTURES), 1, "one fixture seen")

    def test_home_edge_without_form_is_exactly_one_plus_minus_edge(self):
        m = _Machine(so.code_for(PAGE_VA, home_edge=0.05, form_sigma=0.0))
        _fixture(m)
        self.assertAlmostEqual(self.commit(m, 8.0, side=0), 8.0 * 1.05, places=4)
        self.assertAlmostEqual(self.commit(m, 8.0, side=1), 8.0 * 0.95, places=4)

    def test_touchdowns_losses_and_tries_are_unchanged(self):
        m = _Machine(so.code_for(PAGE_VA, home_edge=0.1, form_sigma=0.0))
        _fixture(m)
        self.assertEqual(self.commit(m, 50.0, line=50.0), 50.0)       # reaches the goal line: a touchdown stays
        self.assertEqual(self.commit(m, 61.0, line=50.0), 61.0)       # a promoted breakaway (distance + 1)
        self.assertEqual(self.commit(m, -3.0), -3.0)
        self.assertEqual(self.commit(m, 0.0), 0.0)
        self.assertEqual(self.commit(m, 1.5, kind=4, line=2.0), 1.5)  # a two-point try
        self.assertEqual(self.commit(m, 9.0, kind=1), 9.0)            # a kickoff
        self.assertEqual(m.get_u32(so.STATE_VA + so.S_SCALED), 0)

    def test_factor_is_kept_for_the_fixture_and_redrawn_for_the_next(self):
        m = _Machine(so.code_for(PAGE_VA))
        home, _ = _fixture(m)
        first = self.commit(m, 10.0)
        m.u32(so.MATCH_WORDS[0], 0x0BADF00D)       # the generator moves during a game: the factor must not
        self.assertEqual(self.commit(m, 10.0), first)
        home2, _ = _fixture(m, week=6, w0=0x0BADF00D)
        self.assertAlmostEqual(self.commit(m, 10.0), f32(10.0 * home2), places=4)
        self.assertEqual(m.get_u32(so.STATE_VA + so.S_FIXTURES), 2)

    def test_the_match_generator_is_only_read(self):
        m = _Machine(so.code_for(PAGE_VA))
        _fixture(m)
        before = bytes(m.uc.mem_read(0x00E5FCA0, 0x200))
        self.commit(m, 10.0)
        self.assertEqual(bytes(m.uc.mem_read(0x00E5FCA0, 0x200)), before)

    def test_form_spread_and_clamp(self):
        """Over 4,000 synthetic fixtures the factors have the declared spread around 1 +/- edge, inside the clamp."""
        homes, aways = [], []
        for i in range(4000):
            h, a = model_factors(i % 20, i // 20, 0x00B10000 + 500 * (i % 32), 0x00B10000 + 500 * ((i * 7 + 3) % 32),
                                 mix32(i), mix32(i + 99))
            homes.append(h)
            aways.append(a)
        mean = sum(homes) / len(homes)
        sd = (sum((x - mean) ** 2 for x in homes) / len(homes)) ** 0.5
        self.assertAlmostEqual(mean, 1 + so.HOME_EDGE, delta=0.01)
        self.assertAlmostEqual(sum(aways) / len(aways), 1 - so.HOME_EDGE, delta=0.01)
        self.assertAlmostEqual(sd, so.FORM_SIGMA * (1 + so.HOME_EDGE), delta=0.01)
        self.assertTrue(all(f32(so.M_LOW) <= x <= f32(so.M_HIGH) for x in homes + aways))   # the clamp's float32 bounds

    def test_retail_entry_leaves_the_gain_alone(self):
        """Failing first: the retail first instruction of 0x106480 does not touch the gain (no home edge)."""
        m = _Machine(so.code_for(PAGE_VA))
        _fixture(m)
        m.put(so.COMMIT_SITE, so.COMMIT_RETAIL)
        m.reg("ESP", STACK - 8)
        m.u32(STACK - 8, RETURN)
        m.f(STACK - 4, 10.0)
        m.u32(so.SIM_KIND, 0)
        m.u32(so.SIM_OFFENSE, so.HOME_SIDE)
        m.run(so.COMMIT_SITE, [COMMIT_RESUME])
        self.assertEqual(m.get_f(STACK - 4), 10.0)
        self.assertNotEqual(self.commit(m, 10.0), 10.0)


def chart_reference(margin, period, fraction):
    """Modern 2 (nfl2k5_cpu_money_downs.two_point_decision) on the simulator's clock: True = go for two. Game time left
    in units of 10 s is (3 - period + fraction) x 90, as the page computes it (exact for these values in both)."""
    if period >= 4:
        return margin in (-2, -1)
    if not -16 <= margin <= 16:
        return False
    thr = so.two_point_thresholds()[margin + 16]
    return thr == 255 or (thr > 0 and (3 - period + f32(fraction)) * 90.0 <= thr)


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the page")
def stopped_gain(draw, line):
    """Revision 4's model of a stopped goal-line run: the low byte of the keep draw's hash picks a gain from the row of
    ``miss_thresholds`` for the snap distance, lowered a yard at a time until it is short of the line."""
    bucket = next(i for i, bound in enumerate(so.GOAL_LINE_BOUNDS) if line <= bound)
    row = so.miss_thresholds()[8 * bucket:8 * bucket + 8]
    g = so.GOAL_LINE_MISS_FIRST + next(i for i, t in enumerate(row) if (draw & 0xFF) <= t)
    while not line > g:
        g -= 1
    return float(g)


class GoalLine(unittest.TestCase):
    """Touchdown mix part 1: a run snapped inside the 5 whose gain the commit would credit as reaching the goal line
    (rounded half up, after the home/form factor) scores with the keep chance for its distance; otherwise (revision 4)
    it gains a non-scoring result drawn from the NFL's non-scoring runs at that distance (revisions 1-3 put the ball at
    the 1). Passes, gains credited short of the line, longer runs and kicks are untouched; a two-point run is filtered
    too."""
    RUN, = so.GOAL_LINE_RUN_RETURNS
    PASS = 0x0010921F                     # another 0x106480 call (a completion): never filtered
    OLD_SCRAMBLE = 0x001085C2             # 0x1085BD's return: the quarterback's own run, never filtered

    def commit(self, m, gain, *, line, ret=None, kind=0, side=0):
        m.u32(so.SIM_KIND, kind)
        m.u32(so.SIM_OFFENSE, so.HOME_SIDE if side == 0 else so.AWAY_SIDE)
        m.f(so.SIM_LINE_TO_GOAL, line)
        m.reg("ESP", STACK - 8)
        m.u32(STACK - 8, self.RUN if ret is None else ret)
        m.f(STACK - 4, gain)
        m.reg("EBX", 0x1234)
        landed = m.run(PAGE_VA + so.labels()["commit"], [COMMIT_RESUME, RETURN])
        self.assertEqual(landed, COMMIT_RESUME)
        self.assertEqual((m.reg("ESP"), m.reg("EBX")), (STACK - 8, 0x1234))
        self.assertEqual(m.reg("FPSW") >> 11 & 7, 0, "the x87 stack is left as found")
        return m.get_f(STACK - 4)

    def counters(self, m):
        state = so.STATE_VA
        return m.get_u32(state + so.S_GOAL_SEEN), m.get_u32(state + so.S_GOAL_STOPPED)

    def assertStopped(self, got, line):
        """A stopped run: a whole number of yards, short of the line, among the NFL's non-scoring gains there."""
        bucket = next(i for i, bound in enumerate(so.GOAL_LINE_BOUNDS) if line <= bound)
        top = math.ceil(line) - 1                                  # the largest whole gain short of the line
        allowed = {min(so.GOAL_LINE_MISS_FIRST + i, top) for i, n in enumerate(so.GOAL_LINE_MISS[bucket]) if n}
        self.assertEqual(got, float(int(got)), got)
        self.assertLess(got, line)
        self.assertIn(int(got), allowed, (got, line))

    def test_always_and_never(self):
        m = _Machine(so.code_for(PAGE_VA, home_edge=0.0, form_sigma=0.0, goal_line=(0, 0, 0, 0)))
        _fixture(m)
        for line in (1.0, 2.0, 3.0, 4.0, 5.0):
            with self.subTest(line=line):
                self.assertStopped(self.commit(m, line, line=line), line)
                self.assertStopped(self.commit(m, line + 7.0, line=line), line)
                self.assertEqual(self.commit(m, line, line=line, ret=self.OLD_SCRAMBLE), line)   # not a run call
        self.assertEqual(self.counters(m), (10, 10))
        m = _Machine(so.code_for(PAGE_VA, home_edge=0.0, form_sigma=0.0, goal_line=(1, 1, 1, 1)))
        _fixture(m)
        for line in (1.0, 2.0, 3.0, 5.0):
            self.assertEqual(self.commit(m, line, line=line), line)
        self.assertEqual(self.counters(m), (4, 0))

    def test_only_goal_line_runs_and_tries(self):
        m = _Machine(so.code_for(PAGE_VA, home_edge=0.0, form_sigma=0.0, goal_line=(0, 0, 0, 0)))
        _fixture(m)
        self.assertEqual(self.commit(m, 3.0, line=3.0, ret=self.PASS), 3.0)        # a pass touchdown stands
        self.assertEqual(self.commit(m, 3.0, line=3.0, ret=RETURN), 3.0)
        self.assertEqual(self.commit(m, 2.0, line=3.0), 2.0)                       # short of the line
        self.assertEqual(self.commit(m, 6.0, line=6.0), 6.0)                       # snapped at the 6
        self.assertEqual(self.commit(m, 9.0, line=5.0, kind=1), 9.0)               # a kickoff
        self.assertEqual(self.counters(m), (0, 0))
        self.assertStopped(self.commit(m, 2.0, line=2.0, kind=4), 2.0)             # a two-point run from the 2
        self.assertEqual(self.counters(m), (1, 1))

    def test_the_decision_is_on_the_gain_the_commit_credits(self):
        """Review S1 (the review's Unicorn cases): the commit rounds half up before its line test, and the factor runs
        first. A raw gain just short of the line that rounds onto it is a touchdown candidate and draws; a factor never
        carries a short gain across the line (revision 4: the unscaled gain stands; revisions 1-3: the last yard short),
        at the goal line or farther out."""
        never = (0, 0, 0, 0)
        m = _Machine(so.code_for(PAGE_VA, home_edge=0.0, form_sigma=0.0, goal_line=never))
        _fixture(m)
        self.assertStopped(self.commit(m, 2.7, line=3.0), 3.0)                 # snapped at the 3, 2.7 credits 3: drawn
        self.assertStopped(self.commit(m, 0.6, line=1.0), 1.0)                 # snapped at the 1, 0.6 credits 1: drawn
        self.assertAlmostEqual(self.commit(m, 2.4, line=3.0), 2.4, places=5)   # credits 2: short, no draw
        self.assertEqual(self.counters(m), (2, 2))
        self.assertStopped(self.commit(m, 3.0, line=3.0), 3.0)                 # the control: drawn, stopped
        self.assertEqual(self.counters(m), (3, 3))
        # The reviewer used factors 1.3 and 1.2 (form at its clamp); the installer's home edge stops below 0.2, so the
        # same cases run at home factor 1.15 (form off). 2.4 would become 2.76, credited 3: revision 4 keeps the unscaled
        # 2.4 (revisions 1-3: the last yard short, 2.0, which put the ball at the 1).
        m = _Machine(so.code_for(PAGE_VA, home_edge=0.15, form_sigma=0.0, goal_line=never))
        _fixture(m)
        self.assertAlmostEqual(self.commit(m, 2.4, line=3.0), 2.4, places=5)
        self.assertAlmostEqual(self.commit(m, 18.5, line=20.0), 18.5, places=5)  # from the 20: not moved to the 1 either
        self.assertEqual(self.counters(m), (0, 0))
        # at the 10: 9.0 would become 10.35, credited 10; kept at 9.0 (a factor never makes a touchdown anywhere)
        self.assertAlmostEqual(self.commit(m, 9.0, line=10.0), 9.0, places=5)
        self.assertAlmostEqual(self.commit(m, 7.0, line=10.0), 8.05, places=4)  # well short: scaled as before
        self.assertEqual(self.commit(m, 10.0, line=10.0), 10.0)                # a touchdown already: unscaled

    def test_retail_entry_never_filters(self):
        """Failing first: with the retail first instruction at 0x106480 a goal-line run's touchdown always stands."""
        m = _Machine(so.code_for(PAGE_VA, goal_line=(0, 0, 0, 0)))
        _fixture(m)
        m.put(so.COMMIT_SITE, so.COMMIT_RETAIL)
        m.u32(so.SIM_KIND, 0)
        m.u32(so.SIM_OFFENSE, so.HOME_SIDE)
        m.f(so.SIM_LINE_TO_GOAL, 2.0)
        m.reg("ESP", STACK - 8)
        m.u32(STACK - 8, self.RUN)
        m.f(STACK - 4, 2.0)
        m.run(so.COMMIT_SITE, [COMMIT_RESUME])
        self.assertEqual((m.get_f(STACK - 4), self.counters(m)), (2.0, (0, 0)))
        self.assertStopped(self.commit(m, 2.0, line=2.0), 2.0)                 # the page's entry: drawn, stopped

    def test_draws_follow_the_model_and_the_keep_chances(self):
        keep = (0.69, 0.59, 0.54, 0.55)
        m = _Machine(so.code_for(PAGE_VA, home_edge=0.0, form_sigma=0.0, goal_line=keep))
        stops = [0, 0, 0, 0]
        for fixture in range(40):
            _fixture(m, season=fixture % 7, week=fixture, w0=mix32(fixture), w1=mix32(fixture + 1000))
            self.commit(m, 1.0, line=50.0)                 # an ordinary play: the new fixture's seed is current
            seed = m.get_u32(so.STATE_VA + so.S_SEED)
            for line, bucket in ((1.0, 0), (2.0, 1), (3.0, 2), (5.0, 3)) * 25:
                seen = self.counters(m)[0]
                got = self.commit(m, line, line=line)
                draw = mix32(((seed ^ so.GOAL_TAG) + seen * so.GOLDEN) & 0xFFFFFFFF)
                kept = (draw >> 16) < round(keep[bucket] * 65536)        # revision 4: the high 16 bits (1-3: the low)
                self.assertEqual(got == line, kept, (fixture, line, seen))
                if not kept:
                    self.assertEqual(got, stopped_gain(draw, line), (fixture, line, seen))
                stops[bucket] += got != line
        for bucket, q in enumerate(keep):
            self.assertAlmostEqual(stops[bucket] / 1000, 1 - q, delta=0.05, msg=bucket)

    def test_stopped_runs_follow_the_nfl_non_scoring_runs(self):
        """Revision 4 (scoring2, failing first on revision 3, which put every stopped run at the 1): over 4,000 stopped
        runs per distance the gains follow GOAL_LINE_MISS (NFL 2025 non-scoring runs), and none scores."""
        import collections
        m = _Machine(so.code_for(PAGE_VA, home_edge=0.0, form_sigma=0.0, goal_line=(0, 0, 0, 0)))
        for bucket, line in enumerate((1.0, 2.0, 3.0, 5.0)):
            got = collections.Counter()
            for fixture in range(40):
                _fixture(m, season=fixture % 7, week=fixture, w0=mix32(fixture + 77), w1=mix32(fixture + 1077))
                for _ in range(100):
                    g = self.commit(m, line, line=line)
                    self.assertLess(g, line)
                    got[int(g)] += 1
            row = so.GOAL_LINE_MISS[bucket]
            for i, count in enumerate(row):
                with self.subTest(line=line, gain=so.GOAL_LINE_MISS_FIRST + i):
                    self.assertAlmostEqual(got[so.GOAL_LINE_MISS_FIRST + i] / 4000, count / sum(row), delta=0.03)
            self.assertLess(got[int(line) - 1] / 4000, 0.75, "not a jump to the 1")

    def test_the_nfl_table_reads_back(self):
        """GOAL_LINE_MISS against the nflverse 2025 regular-season play by play (counts by gain, losses of 3 or more
        as -3): from the 1: 117 non-scoring runs; the 2: 74; the 3: 90; the 4-5: 183."""
        self.assertEqual([sum(row) for row in so.GOAL_LINE_MISS], [117, 74, 90, 183])
        t = so.miss_thresholds()
        self.assertEqual((len(t), [t[8 * k + 7] for k in range(4)]), (32, [255] * 4))
        self.assertEqual(so.code_for(PAGE_VA)[so.labels()["gl_miss"]:so.labels()["gl_miss"] + 32], t)

    def test_keep_chances_read_back(self):
        page = so.code_for(PAGE_VA, home_edge=0.05, form_sigma=0.1, goal_line=(0.6, 0.5, 0.45, 0.4))
        self.assertEqual(so._installed_levers(page)["goal_line"], (0.6, 0.5, 0.45, 0.4))
        self.assertEqual(so._installed_levers(so.code_for(PAGE_VA))["goal_line"], tuple(so.GOAL_LINE_KEEP))
        for bad in ((0.5, 0.5, 0.5), (1.2, 0.5, 0.5, 0.5), (-0.1, 0.5, 0.5, 0.5)):
            with self.assertRaises(so.SimOutcomesError):
                so.code_for(PAGE_VA, goal_line=bad)


def third_down_gain(draw, to_go):
    """Revision 4's model of a denied third down: the low byte of the draw picks a column of ``third_down_thresholds``
    for the distance band, the gain is the band's grid value there, lowered a yard at a time until short of the line."""
    band = next((i for i, bound in enumerate(so.THIRD_DOWN_BOUNDS) if to_go <= bound), 4)
    row = so.third_down_thresholds()[8 * band:8 * band + 8]
    first, step = so.THIRD_DOWN_GRID[band]
    g = first + step * next(i for i, t in enumerate(row) if (draw & 0xFF) <= t)
    while not g < to_go:
        g -= 1
    return float(g)


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the outcomes page")
class ThirdDown(unittest.TestCase):
    """Revision 4: a third down's run or completion that the commit would
    credit as reaching the line to gain (its rounded gain at least the distance), short of the goal line, keeps its gain
    with THIRD_DOWN_KEEP for the distance band; otherwise it gains a failed third down's gain for that distance (the NFL
    2025 table), short of the line to gain. Other downs, short gains, losses, touchdowns and returns are untouched."""
    RUN, = so.GOAL_LINE_RUN_RETURNS
    PASS = 0x001094E9                     # the completion's call of 0x106480 (0x1094E4)

    def commit(self, m, gain, *, to_go, down=2, line=60.0, ret=None, kind=0):
        m.u32(so.SIM_KIND, kind)
        m.u32(so.SIM_OFFENSE, so.HOME_SIDE)
        m.u32(so.SIM_DOWN, down)
        m.f(so.SIM_TO_GO, to_go)
        m.f(so.SIM_LINE_TO_GOAL, line)
        m.reg("ESP", STACK - 8)
        m.u32(STACK - 8, self.PASS if ret is None else ret)
        m.f(STACK - 4, gain)
        m.reg("EBX", 0x1234)
        landed = m.run(PAGE_VA + so.labels()["commit"], [COMMIT_RESUME, RETURN])
        self.assertEqual(landed, COMMIT_RESUME)
        self.assertEqual((m.reg("ESP"), m.reg("EBX")), (STACK - 8, 0x1234))
        self.assertEqual(m.reg("FPSW") >> 11 & 7, 0, "the x87 stack is left as found")
        return m.get_f(STACK - 4)

    def counters(self, m):
        state = so.STATE_VA
        return m.get_u32(state + so.S_TD_SEEN), m.get_u32(state + so.S_TD_DENIED)

    def page(self, keep=None):
        from unittest import mock
        with mock.patch.object(so, "THIRD_DOWN_KEEP", so.THIRD_DOWN_KEEP if keep is None else keep):
            return so.code_for(PAGE_VA, home_edge=0.0, form_sigma=0.0)

    NEVER = (1 / 65536,) * 5                # the smallest keep chance: only the draw 0 keeps

    def test_only_third_down_conversions_short_of_the_goal_line_are_drawn(self):
        m = _Machine(self.page(self.NEVER))
        _fixture(m)
        self.assertEqual(self.commit(m, 12.0, to_go=10.0, down=1), 12.0)               # second down
        self.assertEqual(self.commit(m, 12.0, to_go=10.0, down=3), 12.0)               # fourth down
        self.assertEqual(self.commit(m, 9.0, to_go=10.0), 9.0)                         # short of the line to gain
        self.assertAlmostEqual(self.commit(m, 9.4, to_go=10.0), 9.4, places=5)         # credits 9 (the commit's rounding)
        self.assertEqual(self.commit(m, -3.0, to_go=2.0), -3.0)                        # a loss
        self.assertEqual(self.commit(m, 25.0, to_go=10.0, line=25.0), 25.0)            # a touchdown
        self.assertEqual(self.commit(m, 30.0, to_go=10.0, ret=so.RETURN_COMMIT_RETURN), 30.0)   # a return
        self.assertEqual(self.counters(m), (0, 0))
        for ret in (self.PASS, self.RUN):
            got = self.commit(m, 9.6, to_go=10.0, ret=ret)                               # credits 10: converts
            self.assertLess(got, 10.0)
            self.assertEqual(got, float(int(got)))
        self.assertEqual(self.counters(m), (2, 2))

    def test_revision_3_keeps_every_conversion(self):
        """Failing first: revision 3's page (the same state) never draws."""
        from mod_editor.core import nfl2k5_sim_outcomes_b81_r3 as r3
        m = _Machine(r3.code_for(PAGE_VA, home_edge=0.0, form_sigma=0.0))
        _fixture(m)
        m.u32(so.SIM_DOWN, 2)
        m.f(so.SIM_TO_GO, 10.0)
        m.f(so.SIM_LINE_TO_GOAL, 60.0)
        m.u32(so.SIM_KIND, 0)
        m.u32(so.SIM_OFFENSE, so.HOME_SIDE)
        m.reg("ESP", STACK - 8)
        m.u32(STACK - 8, self.PASS)
        m.f(STACK - 4, 14.0)
        self.assertEqual(m.run(PAGE_VA + r3.labels()["commit"], [COMMIT_RESUME, RETURN]), COMMIT_RESUME)
        self.assertEqual(m.get_f(STACK - 4), 14.0)
        m = _Machine(self.page(self.NEVER))
        _fixture(m)
        self.assertLess(self.commit(m, 14.0, to_go=10.0), 10.0)

    def test_draws_follow_the_model_and_the_keep_chances(self):
        m = _Machine(self.page())
        units = so.third_down_keep_units()
        kept = [0] * 5
        seen = [0] * 5
        for fixture in range(40):
            _fixture(m, season=fixture % 7, week=fixture, w0=mix32(fixture + 5), w1=mix32(fixture + 2005))
            self.commit(m, 1.0, to_go=10.0, down=0)               # an ordinary play: the new fixture's seed is current
            seed = m.get_u32(so.STATE_VA + so.S_SEED)
            self.assertEqual(self.counters(m)[0], 0, "the third-down stream starts again with each fixture")
            for band, to_go in ((0, 1.0), (1, 3.0), (2, 5.0), (3, 8.0), (4, 13.0)) * 30:
                n = self.counters(m)[0]
                gain = to_go + 4.0
                got = self.commit(m, gain, to_go=to_go)
                draw = mix32(((seed ^ so.TD_TAG) + n * so.GOLDEN) & 0xFFFFFFFF)
                keep = (draw >> 16) <= units[band]
                self.assertEqual(got == gain, keep, (fixture, to_go, n))
                if not keep:
                    self.assertEqual(got, third_down_gain(draw, to_go), (fixture, to_go, n))
                kept[band] += keep
                seen[band] += 1
        for band, q in enumerate(so.THIRD_DOWN_KEEP):
            self.assertAlmostEqual(kept[band] / seen[band], q, delta=0.04, msg=band)

    def test_denied_gains_follow_the_nfl_failed_third_downs(self):
        import collections
        m = _Machine(self.page(self.NEVER))
        for band, to_go in enumerate((1.0, 3.0, 6.0, 9.0, 15.0)):
            got = collections.Counter()
            for fixture in range(40):
                _fixture(m, season=fixture % 7, week=fixture, w0=mix32(fixture + 91), w1=mix32(fixture + 1091))
                for _ in range(100):
                    g = self.commit(m, to_go + 2.0, to_go=to_go)
                    if g != to_go + 2.0:
                        self.assertLess(g, to_go)
                        got[int(g)] += 1
            first, step = so.THIRD_DOWN_GRID[band]
            row = so.THIRD_DOWN_MISS[band]
            total = sum(got.values())
            self.assertGreater(total, 3990)
            for i, count in enumerate(row):
                with self.subTest(to_go=to_go, gain=first + step * i):
                    self.assertAlmostEqual(got[first + step * i] / total, count / sum(row), delta=0.03)

    def test_the_tables_read_back(self):
        """THIRD_DOWN_MISS against nflverse 2025 (regular season, third-down completions and runs that failed, no penalty,
        sack, turnover or touchdown): 180, 212, 250, 320 and 743 plays by band, counted twice (a gain between two grid
        points counts once at each)."""
        self.assertEqual([sum(row) for row in so.THIRD_DOWN_MISS], [360, 424, 500, 640, 1486])
        page = so.code_for(PAGE_VA)
        lab = so.labels()
        self.assertEqual(page[lab["td_miss"]:lab["td_miss"] + 40], so.third_down_thresholds())
        self.assertEqual(page[lab["td_grid"]:lab["td_grid"] + 10], so.third_down_grid())
        self.assertEqual(struct.unpack_from("<5H", page, lab["td_keep"]), so.third_down_keep_units())
        self.assertEqual(struct.unpack_from("<4f", page, lab["td_bounds"]), so.THIRD_DOWN_BOUNDS)
        self.assertEqual(so.third_down_keep_units()[0], 65535)            # a keep chance of 1: every draw keeps


class RevisionPins(unittest.TestCase):
    """An installed page and its sites are recognised by rebuilding their bytes. These pins make any change to the page's
    code or constants (here or in a module it reads) a deliberate new revision: freeze this one first so discs built with
    it read "previous" and are upgraded in place, then re-pin (project rule, 2026-11-25, after the fb-targets review S1)."""
    # Revision 4 (b81 scoring2: stopped goal-line runs keep a non-scoring result from their snap spot; the factor never
    # piles gains up at the 1; the red-zone completion block and the catch extension at 0xE00, data and state moved up
    # 0xC0). Revisions 1 (0a81b94d4), 2 (cb688cea9, b81 strict totals) and 3 (bd3e4c28d, b81 sim
    # kickoff) are frozen in nfl2k5_sim_outcomes_b81_r1 / _r2 / _r3 with their own pins. Revision 4 adds no site; since the
    # third-down block (packed page) its jumps into the page land on the new offsets, so the site bytes are re-pinned.
    # b81 W^X (revision 5): all mutable state moved to STATE_VA (0x153D000) and kr_line/form/ko_draw use stack slots.
    PAGE = {(0.045, 0.08): "9f223e6a4a38012f329cbd9bb989d29a1cc7327d30c88e737c8b83b48fefbbeb",
            (0.07, 0.12): "092d0171a33c443b5e1fcdcc57917ea1fb77a2dd9377e0515873d9892b278e05"}       # beta 81
    NEW = {(0.045, 0.08): "a183afcc05be6121ca241f8736f62290e3740ad25a0b0c9908f4b25f3de9db68",
           (0.07, 0.12): "19bb45e31ac8da746349db681d20e0f1dbc03274ff0b8f13096f6faffcb49af1"}        # fitted on 2026's ratings
    SITES = "d7ac7d69c9370ce34a244707d97ce3754ad12608fbd4b3e03da53a4370ca83f0"
    NAMES = ["commit_entry", "two_point_chooser", "tie_roll_gate", "regulation_end", "state_step",
             "try_kickoff_107f8a", "try_kickoff_109011", "try_kickoff_109788", "blocked_punt", "blocked_punt_return",
             "onside_recovery_drive", "punt_fair_catch_end_zone", "return_held_in_end_zone",
             "kickoff_spot", "kickoff_outcome", "kickoff_result", "kickoff_touchback", "onside_spot", "pat_distance"]

    def test_page_bytes_up_to_the_state_block(self):
        import hashlib
        for (home_edge, form_sigma), digest in self.PAGE.items():
            page = so.code_for(PAGE_VA, home_edge=home_edge, form_sigma=form_sigma)
            self.assertEqual(hashlib.sha256(page[:so.STATE_OFF]).hexdigest(), self.NEW[home_edge, form_sigma])
            # beta 81's page: the same but for four fitted settings, so its discs stay readable
            page = so._with_chances(so.code_for(PAGE_VA, home_edge=home_edge, form_sigma=form_sigma,
                                                goal_line=(0.69, 0.59, 0.54, 0.55)), *so.PREVIOUS_CHANCES["beta 81"])
            self.assertEqual(hashlib.sha256(page[:so.STATE_OFF]).hexdigest(), digest, (home_edge, form_sigma))

    def test_site_bytes(self):
        import hashlib
        rows = so.sites(PAGE_VA)
        self.assertEqual([row[0] for row in rows], self.NAMES)
        joined = b"".join(name.encode() + va.to_bytes(4, "little") + retail + after for name, va, retail, after in rows)
        self.assertEqual(hashlib.sha256(joined).hexdigest(), self.SITES)

    def test_frozen_two_point_chart_is_still_the_played_games(self):
        """Failing means the played game's Modern 2 chart changed: the simulator's copy is frozen with this revision, so
        decide whether the simulator follows (a new page revision that keeps this one readable) or not."""
        from mod_editor.core import nfl2k5_cpu_money_downs as downs
        self.assertEqual(so.TWO_POINT_THRESHOLDS, bytes(downs.m2_tables()[2]))
        self.assertIs(so.two_point_thresholds(), so.TWO_POINT_THRESHOLDS)


class FrozenRevision1(unittest.TestCase):
    """Revision 1's page and sites, byte for byte as 0a81b94d4 wrote them (the pins revision 1 itself carried)."""
    PAGE = {(0.045, 0.08): "7dc6cac7e46e593b6799df24559fc1d7b17b32e11ddd7e2d9cc8e1ac64399a88",
            (0.07, 0.12): "63ff30935667c2606c8b572b0c169d42a7b463cf90a4a4e7ec8ae1db7e66ef5e"}
    SITES = "3d2f1051f096612c2deb0563164eb9f4a2d863e23d5e2cc264bb67cd339859ed"

    def test_pins(self):
        import hashlib
        from mod_editor.core import nfl2k5_sim_outcomes_b81_r1 as r1
        for (home_edge, form_sigma), digest in self.PAGE.items():
            page = r1.code_for(PAGE_VA, home_edge=home_edge, form_sigma=form_sigma)
            self.assertEqual(hashlib.sha256(page[:r1.STATE_OFF]).hexdigest(), digest, (home_edge, form_sigma))
        joined = b"".join(name.encode() + va.to_bytes(4, "little") + retail + after
                          for name, va, retail, after in r1.sites(PAGE_VA))
        self.assertEqual(hashlib.sha256(joined).hexdigest(), self.SITES)

    def test_revision_2_keeps_revision_1s_sites_and_adds_eight(self):
        from mod_editor.core import nfl2k5_sim_outcomes_b81_r1 as r1
        from mod_editor.core import nfl2k5_sim_outcomes_b81_r2 as r2
        old = {va: (label, retail) for label, va, retail, _a in r1.sites(PAGE_VA)}
        new = {va: (label, retail) for label, va, retail, _a in r2.sites(PAGE_VA)}
        self.assertEqual({va: new[va] for va in old}, old)
        self.assertEqual(sorted(set(new) - set(old)),
                         sorted((*so.TRY_KICKOFF_SITES, so.BLOCK_SITE, so.BLOCK_GAIN_SITE, so.ONSIDE_SETUP_SITE,
                                 so.FAIR_CATCH_SITE, so.END_ZONE_SITE)))
        page1, page2 = r1.code_for(PAGE_VA), r2.code_for(PAGE_VA)
        self.assertEqual((page1[r1.DATA_OFF:r1.DATA_OFF + 8], page2[r2.DATA_OFF:r2.DATA_OFF + 8]),
                         (b"SIMOUT1\0", b"SIMOUT2\0"))


class FrozenRevision2(unittest.TestCase):
    """Revision 2's page and sites, byte for byte as cb688cea9 wrote them (the pins revision 2 itself carried)."""
    PAGE = {(0.045, 0.08): "b29c1e2948bcd4250d563a52dcfc2b5e7ecf95d041fd8948699e8fa340450557",
            (0.07, 0.12): "ac99d2bad57657993cc69d2178661bfd1a86ae9083299e58f00b02c7a774f4a5"}
    SITES = "e5979335299693dc15060283d2aa42087f5ae4b14e2f08a28bbda13f18da2fba"

    def test_pins(self):
        import hashlib
        from mod_editor.core import nfl2k5_sim_outcomes_b81_r2 as r2
        for (home_edge, form_sigma), digest in self.PAGE.items():
            page = r2.code_for(PAGE_VA, home_edge=home_edge, form_sigma=form_sigma)
            self.assertEqual(hashlib.sha256(page[:r2.STATE_OFF]).hexdigest(), digest, (home_edge, form_sigma))
        joined = b"".join(name.encode() + va.to_bytes(4, "little") + retail + after
                          for name, va, retail, after in r2.sites(PAGE_VA))
        self.assertEqual(hashlib.sha256(joined).hexdigest(), self.SITES)

    def test_the_frozen_file_is_the_merged_revision(self):
        """Below its two header lines the frozen module is cb688cea9's nfl2k5_sim_outcomes.py (git blob 98d61512)."""
        import hashlib
        body = (ROOT / "mod_editor/core/nfl2k5_sim_outcomes_b81_r2.py").read_bytes().split(b"\n", 2)[2]
        blob = hashlib.sha1(b"blob %d\0" % len(body) + body).hexdigest()
        self.assertEqual(blob, "98d615128a60c05f16df34455a31f68b31e7fd81")

    def test_revision_3_keeps_revision_2s_sites_and_adds_six(self):
        from mod_editor.core import nfl2k5_sim_outcomes_b81_r2 as r2
        from mod_editor.core import nfl2k5_sim_outcomes_b81_r3 as r3     # frozen since revision 4 (scoring2)
        old = {va: (label, retail, after) for label, va, retail, after in r2.sites(PAGE_VA)}
        new = {va: (label, retail, after) for label, va, retail, after in r3.sites(PAGE_VA)}
        self.assertEqual({va: new[va] for va in old}, old, "revision 2's sites, byte for byte")
        self.assertEqual(sorted(set(new) - set(old)),
                         sorted((so.KICKOFF_ENTRY_SITE, so.KICKOFF_DISTANCE_SITE, so.POST_KICK_SITE,
                                 so.KICKOFF_TOUCHBACK_CALL, so.ONSIDE_ENTRY_SITE, so.PAT_DISTANCE_SITE)))
        self.assertEqual(r3.code_for(PAGE_VA)[r3.DATA_OFF:r3.DATA_OFF + 8], b"SIMOUT3\0")


class FrozenRevision3(unittest.TestCase):
    """Revision 3's page and sites, byte for byte as bd3e4c28d wrote them (the pins revision 3 itself carried)."""
    PAGE = {(0.045, 0.08): "4ee99b5a56f5ae5d3cb0ee4c4cb691655c52657504dd42993e56eb8e3fe7f800",
            (0.07, 0.12): "4f5500290ff153d02cf371d7539483651aacfbd59f9126e05b62b90d535ce11a"}
    SITES = "5d3eea3c3c8f366a2bea4ba979594eb8058ad0ecf92ff3126d0d9597dcead4ee"

    def test_pins(self):
        import hashlib
        from mod_editor.core import nfl2k5_sim_outcomes_b81_r3 as r3
        for (home_edge, form_sigma), digest in self.PAGE.items():
            page = r3.code_for(PAGE_VA, home_edge=home_edge, form_sigma=form_sigma)
            self.assertEqual(hashlib.sha256(page[:r3.STATE_OFF]).hexdigest(), digest, (home_edge, form_sigma))
        joined = b"".join(name.encode() + va.to_bytes(4, "little") + retail + after
                          for name, va, retail, after in r3.sites(PAGE_VA))
        self.assertEqual(hashlib.sha256(joined).hexdigest(), self.SITES)

    def test_the_frozen_file_is_the_sim_kickoff_revision(self):
        """Below its two header lines the frozen module is revision 3 of nfl2k5_sim_outcomes.py, with plain comments (git blob 47d59051)."""
        import hashlib
        body = (ROOT / "mod_editor/core/nfl2k5_sim_outcomes_b81_r3.py").read_bytes().split(b"\n", 2)[2]
        blob = hashlib.sha1(b"blob %d\0" % len(body) + body).hexdigest()
        self.assertEqual(blob, "47d590510f3c8e7f60e008f7f036bc3e3bb3442c")

    def test_revision_4_keeps_revision_3s_sites_and_adds_none(self):
        from mod_editor.core import nfl2k5_sim_outcomes_b81_r3 as r3
        old = [(label, va, retail, len(after)) for label, va, retail, after in r3.sites(PAGE_VA)]
        cur = [(label, va, retail, len(after)) for label, va, retail, after in so.sites(PAGE_VA)]
        self.assertEqual(cur, old, "revision 4 keeps revision 3's 19 sites (same labels, VAs, retail bytes and lengths; jumps re-pointed into the packed page)")
        self.assertEqual((r3.code_for(PAGE_VA)[r3.DATA_OFF:r3.DATA_OFF + 8], so.code_for(PAGE_VA)[so.DATA_OFF:so.DATA_OFF + 8]),
                         (b"SIMOUT3\0", b"SIMOUT4\0"))


class TwoPointChart(unittest.TestCase):
    def decide(self, code_va, code, margin, period, fraction, offense_home=True):
        m = _Machine(so.code_for(PAGE_VA))
        if code_va != PAGE_VA:
            m.put(code_va, code)
        m.f(0xA97300, 20.0 + margin if offense_home else 20.0)
        m.f(0xA97304, 20.0 if offense_home else 20.0 + margin)
        m.u32(so.SIM_OFFENSE, so.HOME_SIDE if offense_home else so.AWAY_SIDE)
        m.u32(so.SIM_DEFENSE, so.AWAY_SIDE if offense_home else so.HOME_SIDE)
        m.u32(so.SIM_PERIOD_INDEX, period)
        m.f(so.SIM_CLOCK_FRACTION, fraction)
        m.reg("ESP", STACK - 4)
        m.u32(STACK - 4, RETURN)
        start = PAGE_VA + so.labels()["try"] if code_va == PAGE_VA else code_va
        self.assertEqual(m.run(start, [RETURN]), RETURN)
        self.assertEqual(m.reg("ESP"), STACK, "the chooser returns with its own stack popped")
        return m.reg("EAX")

    def test_page_equals_the_played_games_chart(self):
        for margin in range(-20, 21):
            for period in range(5):
                for fraction in (1.0, 0.8, 0.5, 0.25, 0.05, 0.0):
                    for home in (True, False):
                        want = chart_reference(margin, period, fraction)
                        self.assertEqual(bool(self.decide(PAGE_VA, None, margin, period, fraction, home)), want,
                                         (margin, period, fraction, home))

    def test_reference_matches_cpu_money_downs(self):
        """The simulator clock reading agrees with the played game's own function in regulation."""
        from mod_editor.core import nfl2k5_cpu_money_downs as downs
        for margin in range(-16, 17):
            for quarter in range(1, 5):
                for left in (899.0, 605.0, 455.0, 305.0, 125.0, 25.0, 19.0, 5.0):   # off the 10 s grid of the chart
                    played = downs.two_point_decision(margin=margin, quarter=quarter, seconds=left,
                                                      quarter_seconds=900.0)   # the quarter clock, as 205F80 reads it
                    self.assertEqual(chart_reference(margin, quarter - 1, left / 900.0), played,
                                     (margin, quarter, left))

    def test_retail_chooser_differs(self):
        """Failing first: retail goes for two only in the fourth quarter (and never at -1); the chart goes earlier."""
        retail_va = so.TRY_SITE
        self.assertFalse(self.decide(retail_va, RETAIL_TRY, -2, 2, 0.5))    # retail: -2 in the 3rd quarter, kick
        self.assertTrue(self.decide(PAGE_VA, None, -2, 2, 0.5))             # Modern 2: always at -2
        self.assertFalse(self.decide(retail_va, RETAIL_TRY, -1, 3, 0.01))   # retail never goes at -1
        self.assertTrue(self.decide(PAGE_VA, None, -1, 3, 0.01))            # Modern 2: -1 inside the last 20 s


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the page")
class TieRoll(unittest.TestCase):
    FRAME = STACK - 0x100

    def gate(self, code_va, code, *, allowed, mode, stage):
        m = _Machine(so.code_for(PAGE_VA))
        m.put(code_va, code)
        m.reg("EBP", self.FRAME)
        m.reg("EBX", 0)
        m.u32(self.FRAME + 0x10, allowed)
        m.u32(so.MODE, mode)
        m.u32(so.STAGE, stage)
        m.reg("ESP", STACK - 0x200)
        landed = m.run(code_va, [TIES_ROLL, TIES_SKIP])
        self.assertEqual(m.reg("ESP"), STACK - 0x200, "the gate leaves the stack as it found it")
        return landed

    def site(self):
        return next(after for label, _va, _retail, after in so.sites(PAGE_VA) if label == "tie_roll_gate")

    def test_regular_season_rolls_whatever_the_stale_flag(self):
        self.assertEqual(self.gate(so.TIES_SITE, self.site(), allowed=0, mode=2, stage=8), TIES_ROLL)
        self.assertEqual(self.gate(so.TIES_SITE, self.site(), allowed=1, mode=2, stage=9), TIES_ROLL)

    def test_postseason_preseason_and_other_modes_keep_retail(self):
        for mode, stage in ((2, 9), (2, 7), (1, 8), (3, 8)):
            self.assertEqual(self.gate(so.TIES_SITE, self.site(), allowed=0, mode=mode, stage=stage), TIES_SKIP)

    def test_retail_skips_the_roll_after_season_one(self):
        """Failing first: retail rolls only on the caller's flag, which is 0 from a franchise's second season."""
        self.assertEqual(self.gate(so.TIES_SITE, so.TIES_RETAIL, allowed=0, mode=2, stage=8), TIES_SKIP)


# Retail 0x106400..0x106459, the period-advance routine 0x1061F0 after the period index is stored (eax): end of
# regulation (cmp eax,4 ; jle 0x106423), an expired overtime (0x106405: cmp edi,ebx ; jne 0x106427 ; the tie roll at
# 0x106409 ; jne 0x106427 ; another overtime period), the end of regulation (0x106423: cmp edi,ebx ; je 0x106450 ;
# 0x106427 game over ; tail returns 5) and the overtime kickoff 0x106450. Read from the retail executable
# (test_the_tail_is_retail checks it where the private retail image is present).
PERIOD_TAIL = 0x00106400
PERIOD_TAIL_RETAIL = bytes.fromhex(
    "83f8047e1e3bfb751ea1d471a90085c07515c705f071a900040000005f5e33c05b59c33bfb7429c705b871a900120000008b06a90000c00375"
    "0c25ffff7ffe0d0000400289065f5eb8050000005b59c3c705b871a90001000000")


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the page")
class RegulationEnd(unittest.TestCase):
    """R8: a regulation end reached from a play's commit is decided on the scores after the play. The routine runs inside
    the real retail tail of 0x1061F0 with the site installed; 0x106427 (game over) stays retail because the expired
    overtime branches jump there."""
    PENDING = so.STATE_VA + so.S_PENDING
    RETURN_OF_ROUTINE = 0x00106A40       # a stand-in for 0x1061F0's own return (the ret instructions land here)
    TAIL_END = (0x0010641C + 6, 0x0010644F, 0x00106450 + 10)   # ret 0 (period goes on), ret 5 (over), the kickoff

    def machine(self, site=None):
        m = _Machine(so.code_for(PAGE_VA))
        tail = bytearray(PERIOD_TAIL_RETAIL)
        site = site if site is not None else dict((l, a) for l, _va, _r, a in [(r[0], r[1], r[2], r[3])
                                                                                for r in so.sites(PAGE_VA)])["regulation_end"]
        tail[0:len(site)] = site
        m.put(PERIOD_TAIL, bytes(tail))
        m.map(self.RETURN_OF_ROUTINE, 1)
        m.map(so.FN_DISPATCH, 1)
        return m

    def advance(self, m, *, period, caller, home, away, tie_allowed=0):
        """0x1061F0 after it stored the new period index: edi/ebx the two scores, its four pushes and return on the stack."""
        m.u32(so.SIM_STATE, 2)
        m.u32(so.SIM_PERIOD_INDEX, period)
        m.u32(0x00A971D4, tie_allowed)
        m.reg("EAX", period)
        m.reg("EDI", home)
        m.reg("EBX", away)
        m.reg("ESI", 0x00A96000)              # the tail's [esi] flags word (mapped scratch)
        frame = STACK - 0x40
        for i, value in enumerate((0x11, 0x22, 0x33, 0x44)):   # pushed edi, esi, ebx, ecx
            m.u32(frame + 4 * i, value)
        m.u32(frame + 0x10, caller)           # 0x1061F0's return address
        m.reg("ESP", frame)
        stops = [0x00106422, 0x0010644F, so.REG_OVERTIME, so.REG_GAME_OVER + 10]
        return m.run(PERIOD_TAIL, stops)

    def step(self, m, home, away):
        m.f(0xA97300, home)
        m.f(0xA97304, away)
        m.reg("ESP", STACK - 8)
        m.u32(STACK - 8, 0x0010B256)
        return m.run(PAGE_VA + so.labels()["step"], [so.FN_DISPATCH])

    def test_mid_play_end_is_tentative_and_keeps_the_fourth_quarter(self):
        m = self.machine()
        landed = self.advance(m, period=4, caller=so.COMMIT_CLOCK_RETURN, home=20, away=23)
        self.assertEqual(landed, so.REG_GAME_OVER + 10)              # retail's game over ran, then its tail
        self.assertEqual(m.get_u32(so.SIM_STATE), 0x12)
        self.assertEqual(m.get_u32(so.SIM_PERIOD_INDEX), 3)
        self.assertEqual(bytes(m.uc.mem_read(self.PENDING, 1)), b"\x01")

    def test_pre_play_end_keeps_retail(self):
        m = self.machine()
        self.assertEqual(self.advance(m, period=4, caller=0x0010798B, home=20, away=23), so.REG_GAME_OVER + 10)
        self.assertEqual((m.get_u32(so.SIM_STATE), m.get_u32(so.SIM_PERIOD_INDEX)), (0x12, 4))
        self.assertEqual(bytes(m.uc.mem_read(self.PENDING, 1)), b"\x00")
        m = self.machine()
        self.assertEqual(self.advance(m, period=4, caller=0x0010798B, home=17, away=17), so.REG_OVERTIME)

    def test_an_expired_overtime_reaches_retails_game_over(self):
        """The round-1 emulation error: an overtime that expires level with ties allowed (or not level) jumps to
        0x106427 from 0x106410 (0x106407). With the site at 0x106400 that is still retail's mov [state], 0x12."""
        for home, away, allowed in ((17, 17, 1), (24, 17, 0)):
            with self.subTest(home=home, away=away, tie_allowed=allowed):
                m = self.machine()
                landed = self.advance(m, period=5, caller=so.COMMIT_CLOCK_RETURN, home=home, away=away,
                                      tie_allowed=allowed)
                self.assertEqual(landed, so.REG_GAME_OVER + 10)
                self.assertEqual((m.get_u32(so.SIM_STATE), m.get_u32(so.SIM_PERIOD_INDEX)), (0x12, 5))
                self.assertEqual(bytes(m.uc.mem_read(self.PENDING, 1)), b"\x00")
        m = self.machine()        # level, no tie: another overtime period (period back to 4), the routine returns 0
        self.assertEqual(self.advance(m, period=5, caller=0x0010798B, home=17, away=17), 0x00106422)
        self.assertEqual(m.get_u32(so.SIM_PERIOD_INDEX), 4)

    def test_the_first_sites_layout_broke_the_expired_overtime(self):
        """Failing first: the first version replaced 0x106423..0x106430 (a call and nine nops); the expired-overtime jump
        to 0x106427 then lands inside the call's displacement."""
        from unicorn import UcError
        first = bytearray(PERIOD_TAIL_RETAIL[:5])                    # cmp eax,4 ; jle kept
        m = self.machine(site=bytes(first))
        old = b"\xe8" + struct.pack("<i", PAGE_VA + so.labels()["regulation"] - (0x106423 + 5)) + b"\x90" * 9
        m.put(0x106423, old)
        try:
            landed = self.advance(m, period=5, caller=0x0010798B, home=17, away=17, tie_allowed=1)
        except UcError:
            landed = None
        self.assertNotEqual(landed, so.REG_GAME_OVER + 10)
        self.assertNotEqual(m.get_u32(so.SIM_STATE), 0x12)

    def test_the_site_replaces_only_the_period_test(self):
        label, va, retail, after = next(r for r in so.sites(PAGE_VA) if r[0] == "regulation_end")
        self.assertEqual((va, retail, len(after)), (0x106400, PERIOD_TAIL_RETAIL[:5], 5))
        self.assertFalse(va <= so.REG_GAME_OVER < va + len(after))

    def test_the_tail_is_retail(self):
        path = Path(os.environ.get("NFL2K5_RETAIL_XBE") or "/nonexistent")
        if not path.is_file():
            self.skipTest("the private retail default.xbe is absent")
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        self.assertEqual(XbeImage(path.read_bytes()).read(PERIOD_TAIL, len(PERIOD_TAIL_RETAIL)), PERIOD_TAIL_RETAIL)

    def test_next_handler_decides_on_the_scores_after_the_play(self):
        m = self.machine()
        self.advance(m, period=4, caller=so.COMMIT_CLOCK_RETURN, home=20, away=23)
        # The handler went on: an interception on the last play sets state 0xB. Known limit (review N1): the decision
        # runs before the next handler, so that interception is never returned.
        m.u32(so.SIM_STATE, 0xB)
        self.assertEqual(self.step(m, 20.0, 23.0), so.FN_DISPATCH)
        # Review M1: the game is over with the period index at 4, as retail leaves every regulation game (0x1063D5);
        # the pause menu's "simulate the rest" copies it into the played game (0x10B9A7 -> [0xE602C4]).
        self.assertEqual((m.get_u32(so.SIM_STATE), m.get_u32(so.SIM_PERIOD_INDEX)), (0x12, 4))
        m = self.machine()
        self.advance(m, period=4, caller=so.COMMIT_CLOCK_RETURN, home=20, away=23)
        m.u32(so.SIM_STATE, 7)                                # the play's last kick tied the game
        self.step(m, 23.0, 23.0)
        self.assertEqual((m.get_u32(so.SIM_STATE), m.get_u32(so.SIM_PERIOD_INDEX)), (1, 4), "overtime kickoff")
        self.assertEqual(bytes(m.uc.mem_read(self.PENDING, 1)), b"\x00")

    def test_step_without_a_pending_end_changes_nothing(self):
        m = self.machine()
        m.u32(so.SIM_STATE, 5)
        m.u32(so.SIM_PERIOD_INDEX, 2)
        self.step(m, 3.0, 10.0)
        self.assertEqual((m.get_u32(so.SIM_STATE), m.get_u32(so.SIM_PERIOD_INDEX)), (5, 2))

    def test_new_game_clears_the_flag(self):
        m = self.machine()
        self.advance(m, period=4, caller=so.COMMIT_CLOCK_RETURN, home=20, away=23)
        frame = STACK - 0x100
        m.reg("EBP", frame)
        m.u32(frame + 0x10, 0)
        m.u32(so.MODE, 2)
        m.u32(so.STAGE, 9)
        m.reg("ESP", STACK - 0x200)
        m.run(PAGE_VA + so.labels()["ties"], [TIES_ROLL, TIES_SKIP])
        self.assertEqual(bytes(m.uc.mem_read(self.PENDING, 1)), b"\x00")

    def test_retail_step_keeps_the_phantom_overtime(self):
        """Failing first (review N2): with retail's 0x10B251 (call 0x105020 straight away) a play that went on after
        retail ended regulation on the pre-play scores keeps its later state, the phantom overtime; the page's step
        ends the game on the scores after the play."""
        for site, expected in ((so.STEP_RETAIL, 0xB), (None, 0x12)):
            with self.subTest(step="retail" if site else "page"):
                m = self.machine(site=PERIOD_TAIL_RETAIL[:5] if site else None)
                self.advance(m, period=4, caller=so.COMMIT_CLOCK_RETURN, home=20, away=23)
                self.assertEqual(m.get_u32(so.SIM_STATE), 0x12)                # both: game over at the clock
                m.u32(so.SIM_STATE, 0xB)                                       # 0x108AC0's interception write
                after = site if site else dict((r[0], r[3]) for r in so.sites(PAGE_VA))["state_step"]
                m.put(so.STEP_SITE, after)
                m.f(0xA97300, 20.0)
                m.f(0xA97304, 23.0)
                m.reg("ESP", STACK - 8)
                m.u32(STACK - 8, 0x0010B256)
                self.assertEqual(m.run(so.STEP_SITE, [so.FN_DISPATCH]), so.FN_DISPATCH)
                self.assertEqual(m.get_u32(so.SIM_STATE), expected)


LOG = 0x00E53800             # a play log for the synthetic machine ([0xA97210])
SIDE_HOME_COLUMNS, SIDE_AWAY_COLUMNS = 0x00E5F400, 0x00E5F600


def _block_machine(threshold=None):
    """The revision 2 page on the synthetic machine with a punt-routine frame for block_exit: [esp] our return address
    (RETURN), [esp+4] the routine's saved ebx; ebx the recovering defender; the punting club on offense."""
    page = bytearray(so.code_for(PAGE_VA))
    if threshold is not None:
        page[so.DATA_OFF + so.D_BLOCK_TD:so.DATA_OFF + so.D_BLOCK_TD + 4] = struct.pack("<I", threshold)
    m = _Machine(bytes(page))
    _fixture(m)
    m.map(LOG, 0x4000)
    m.u32(so.SIM_RECORD, LOG)
    m.u32(LOG, 40)                      # plays
    m.u32(LOG + 4, 61)                  # records
    m.u32(so.SIM_OFFENSE, so.HOME_SIDE)
    m.u32(so.SIM_DEFENSE, so.AWAY_SIDE)
    m.u32(so.HOME_SIDE + 0x314, SIDE_HOME_COLUMNS)
    m.u32(so.AWAY_SIDE + 0x314, SIDE_AWAY_COLUMNS)
    m.u32(so.AWAY_SIDE + 8, 0x00B30500)  # the defending side's first listed player
    m.u32(so.SIM_PERIOD_INDEX, 1)
    m.u32(SIDE_AWAY_COLUMNS + 0x254 + 4, 7)
    m.u32(so.SIM_STATE, 0)
    m.put(so.FN_POSSESSION, b"\xc3")    # stand-in: the state-3 handler is the executable's (KeptStates runs it)
    m.reg("ESP", STACK - 8)
    m.u32(STACK - 8, RETURN)
    m.u32(STACK - 4, 0x12345678)        # the routine's saved ebx
    m.reg("EBX", 0x00B30900)            # the recovering defender
    return m


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the page")
class TryKickoff(unittest.TestCase):
    """b81 strict totals (revision 2): after a two-point try the kickoff is set up as after a PAT kick (the ball at the
    kickoff spot, down, to-go and [0xA971CC] cleared) before 0x105800 picks a regular or an onside kick. Revision 1 called
    0x105800 straight from the try paths, so the kickoff left from the try spot (KeptStates shows the phantom it made)."""

    def test_the_stub_sets_the_kickoff_spot_then_picks_the_kick(self):
        m = _Machine(so.code_for(PAGE_VA))
        m.map(so.FN_KICKOFF_CHOICE, 1)
        for at, value in ((so.SIM_DOWN, 3), (so.SIM_KICK_CLEAR, 9)):
            m.u32(at, value)
        m.f(so.SIM_TO_GO, 2.0)
        m.f(so.SIM_LINE_TO_GOAL, 2.0)    # the try spot
        self.assertEqual(m.run(PAGE_VA + so.labels()["try_kickoff"], [so.FN_KICKOFF_CHOICE]), so.FN_KICKOFF_CHOICE)
        self.assertEqual((m.get_f(so.SIM_LINE_TO_GOAL), m.get_u32(so.SIM_DOWN), m.get_f(so.SIM_TO_GO),
                          m.get_u32(so.SIM_KICK_CLEAR)), (70.0, 0, 0.0, 0))
        self.assertEqual(m.get_u32(so.STATE_VA + so.S_TRY_KICKOFFS), 1)

    def test_the_three_try_paths_call_it(self):
        rows = {va: (retail, after) for _l, va, retail, after in so.sites(PAGE_VA)}
        for va in so.TRY_KICKOFF_SITES:
            retail, after = rows[va]
            self.assertEqual(retail, b"\xe8" + struct.pack("<i", so.FN_KICKOFF_CHOICE - va - 5), hex(va))
            self.assertEqual(after, b"\xe8" + struct.pack("<i", PAGE_VA + so.labels()["try_kickoff"] - va - 5), hex(va))


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the page")
class OnsideSetup(unittest.TestCase):
    """b81 strict totals (revision 2, the re-check's option (c)): the setup after an onside kick (0x1074D4) always makes
    the original call of 0x102120 (eax = records - 1), so the drive table is the original game's; when the open drive is
    the one the recovery opened (its first record is the record count) it first retags the kick's record (esi; word0
    bits 7-13) with that drive."""

    KICK = 0x00E53800 + 0x74 + 20 * 158

    def _run(self, first, records, word=0x0B600A78):
        m = _Machine(so.code_for(PAGE_VA))
        m.map(so.FN_DRIVE_START, 1)
        m.map(LOG, 0x4000)
        m.u32(so.SIM_RECORD, LOG)
        m.u32(LOG, 21)
        m.u32(LOG + 4, records)
        m.u32(LOG + 0x3C74 + 4 * 21, 0x00200039 | (first << 8))
        m.u32(self.KICK, word)                              # the kick's record, written in drive 20
        m.reg("ESI", self.KICK)
        m.reg("ESP", STACK - 4)
        m.u32(STACK - 4, RETURN)
        m.reg("EAX", records - 1)
        return m, m.run(PAGE_VA + so.labels()["onside_setup"], [RETURN, so.FN_DRIVE_START])

    def test_the_recovery_retags_the_kick_and_makes_the_call(self):
        m, landed = self._run(first=159, records=159)
        self.assertEqual((landed, m.reg("ESP"), m.reg("EAX"), m.reg("ESI")), (so.FN_DRIVE_START, STACK - 4, 158, self.KICK))
        self.assertEqual(m.get_u32(self.KICK), (0x0B600A78 & 0xFFFFC07F) | (21 << 7))
        self.assertEqual(m.get_u32(LOG + 0x3C74 + 4 * 21) >> 8 & 0x1FFF, 159)     # 0x102120 then moves it to 158
        self.assertEqual(m.get_u32(so.STATE_VA + so.S_ONSIDE_KEPT), 1)

    def test_any_other_drive_only_gets_the_call(self):
        m, landed = self._run(first=158, records=159)
        self.assertEqual((landed, m.reg("ESP"), m.reg("EAX")), (so.FN_DRIVE_START, STACK - 4, 158))
        self.assertEqual(m.get_u32(STACK - 4), RETURN)
        self.assertEqual(m.get_u32(self.KICK), 0x0B600A78)
        self.assertEqual(m.get_u32(so.STATE_VA + so.S_ONSIDE_KEPT), 0)


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the page")
class EndZoneTouchbacks(unittest.TestCase):
    """b81 strict totals (revision 2, review F3): a punt or kick that ends dead in the receiving end zone is a touchback.
    fair_catch (0x10778D): a fair catch behind the goal line goes to the retail touchback block (0x107657); in front of
    it, retail. end_zone (0x1068D0): a return (states 13-16) that starts and ends behind the goal line puts the ball at
    the 20 (line 80) with no gain credited; any other play keeps retail's ball at the 1 (line 99)."""

    def test_the_fair_catch(self):
        for line, landed in ((106.7, so.PUNT_TOUCHBACK), (100.0, so.FAIR_CATCH_RESUME), (63.5, so.FAIR_CATCH_RESUME)):
            with self.subTest(line=line):
                m = _Machine(so.code_for(PAGE_VA))
                m.map(so.PUNT_TOUCHBACK, 1)
                m.map(so.FAIR_CATCH_RESUME, 1)
                m.f(so.SIM_LINE_TO_GOAL, line)
                self.assertEqual(m.run(PAGE_VA + so.labels()["fair_catch"], [so.PUNT_TOUCHBACK, so.FAIR_CATCH_RESUME]),
                                 landed)
                if landed == so.FAIR_CATCH_RESUME:
                    self.assertEqual(m.reg("ECX"), struct.unpack("<I", struct.pack("<f", line))[0])
                self.assertEqual(m.get_u32(so.STATE_VA + so.S_PUNT_TOUCHBACKS), int(line > 100))

    OUT = STACK + 0x200

    def _commit_frame(self, m, gain):
        # the commit's frame at 0x1068D0: edi, esi, ebx pushed over 8 bytes of locals, the return address, the gain;
        # the "caller" at RETURN stores the commit's st0 result (fstp dword [OUT]) and stops at RETURN + 6
        m.reg("ESP", STACK - 0x18)
        for at, value in ((0x00, 0x7777), (0x04, 0x6666), (0x08, 0x5555), (0x14, RETURN)):
            m.u32(STACK - 0x18 + at, value)
        m.f(STACK - 0x18 + 0x18, gain)
        m.put(RETURN, bytes.fromhex("d91d") + struct.pack("<I", self.OUT))

    def test_a_return_held_in_the_end_zone(self):
        """A kick (13) or punt (14) return: the touchback at the 20 with no gain, and (re-check R1) no return booked: the
        kick or punt record (the current one) gets the touchback flag, the team-line return count the return case adds
        next (+0x80 kicks, +0x83 punts) is taken back, a punt's record gets its net distance to the receiving 20, and the
        record is handed to the next state step (S_TB_RECORD) to clear the returner. A turnover return (16) only moves."""
        team = 0x00E5F800
        for family, gain, line, start, word, distance, count_off in (
                (13, -1.0, 103.0, 102.0, 0x00000008, 56, 0x80), (14, -0.6, 107.7, 106.7, 0x00000047, 49, 0x83),
                (14, -0.4, 106.6, 106.2, 0x00000047, 46, 0x83),         # a .8 fraction: 19.8 truncates to 19
                (16, 0.0, 101.0, 101.0, 0x00000001, 0, None)):
            with self.subTest(family=family):
                m = _Machine(so.code_for(PAGE_VA))
                self._commit_frame(m, gain)
                m.f(STACK - 0x18 + 0x10, start)                 # the commit's [esp+0x10]: the play's starting line
                m.map(LOG, 0x4000)
                m.u32(so.SIM_RECORD, LOG)
                m.u32(LOG + 4, 61)
                record = LOG + 0x74 + 20 * 60
                m.u32(record, word)
                m.put(record + 4, bytes([distance]))
                m.u32(so.SIM_OFFENSE, so.HOME_SIDE)
                m.u32(so.HOME_SIDE + 0x314, team)
                m.put(team + 0x80, bytes([3, 0, 0, 2]))         # +0x80 kick returns 3, +0x83 punt returns 2
                m.f(so.SIM_LINE_TO_GOAL, line)
                m.reg("ECX", family)
                self.assertEqual(m.run(PAGE_VA + so.labels()["end_zone"], [RETURN + 6]), RETURN + 6)
                self.assertEqual((m.reg("EDI"), m.reg("ESI"), m.reg("EBX"), m.reg("ESP")), (0x7777, 0x6666, 0x5555, STACK + 4))
                self.assertEqual((m.get_f(so.SIM_LINE_TO_GOAL), m.get_f(self.OUT)), (80.0, 0.0))
                st = so.STATE_VA
                self.assertEqual(m.get_u32(st + so.S_RETURN_TOUCHBACKS), 1)
                counts = list(bytes(m.uc.mem_read(team + 0x80, 4)))
                if count_off is None:
                    self.assertEqual((m.get_u32(record), m.get_u32(st + so.S_TB_RECORD), counts), (word, 0, [3, 0, 0, 2]))
                    continue
                self.assertEqual(m.get_u32(record), word | 0x08000000)
                self.assertEqual(m.get_u32(st + so.S_TB_RECORD), record)
                self.assertEqual(counts, [2, 0, 0, 2] if family == 13 else [3, 0, 0, 1])
                net = int(struct.unpack("<f", struct.pack("<f", f32(80.0 - f32(start)) + distance))[0]) if family == 14 \
                    else distance                                   # truncated, as 0x107657 (re-check 2, L1)
                self.assertEqual(bytes(m.uc.mem_read(record + 4, 1))[0], net)

    def test_a_new_game_starts_with_no_held_record(self):
        """Re-check 2: a new fixture (fx_new) zeroes the held-record pointer with the draw counters."""
        m = _Machine(so.code_for(PAGE_VA))
        _fixture(m)
        st = so.STATE_VA
        for off, value in ((so.S_TB_RECORD, 0x00E5F900), (so.S_GOAL_SEEN, 7), (so.S_BLOCK_SEEN, 3), (so.S_KEY, 0x12345)):
            m.u32(st + off, value)
        m.reg("ESP", STACK - 4)
        m.u32(STACK - 4, RETURN)
        self.assertEqual(m.run(PAGE_VA + so.labels()["fixture"], [RETURN]), RETURN)
        self.assertEqual([m.get_u32(st + off) for off in (so.S_TB_RECORD, so.S_GOAL_SEEN, so.S_BLOCK_SEEN)], [0, 0, 0])
        self.assertNotEqual(m.get_u32(st + so.S_KEY), 0x12345)

    def test_the_next_state_step_clears_the_held_returns_returner(self):
        m = _Machine(so.code_for(PAGE_VA))
        record = 0x00E5F900
        m.u32(record + 0xC, 0x3FC0AB07)                       # return bits 22-29 set, +0xD a returner
        m.u32(so.STATE_VA + so.S_TB_RECORD, record)
        m.map(so.FN_DISPATCH, 1)
        m.reg("ESP", STACK - 4)
        m.u32(STACK - 4, RETURN)
        self.assertEqual(m.run(PAGE_VA + so.labels()["step"], [so.FN_DISPATCH, RETURN]), so.FN_DISPATCH)
        self.assertEqual(m.get_u32(record + 0xC), 0x00000007)
        self.assertEqual(m.get_u32(so.STATE_VA + so.S_TB_RECORD), 0)

    def test_any_other_play_keeps_retail(self):
        m = _Machine(so.code_for(PAGE_VA))
        self._commit_frame(m, 2.0)
        m.f(so.SIM_LINE_TO_GOAL, 103.0)
        m.f(0x004F6B8C, 99.0)
        m.reg("ECX", 5)                                     # a pass play
        self.assertEqual(m.run(PAGE_VA + so.labels()["end_zone"], [RETURN + 6]), RETURN + 6)
        self.assertEqual((m.reg("EDI"), m.reg("ESI"), m.reg("EBX"), m.reg("ESP")), (0x7777, 0x6666, 0x5555, STACK + 4))
        self.assertEqual(m.get_f(so.SIM_LINE_TO_GOAL), 99.0)
        self.assertEqual(m.get_f(self.OUT), (103.0 - 99.0) + 2.0)       # retail: line - [0x4F6B8C] + gain
        self.assertEqual(m.get_u32(so.STATE_VA + so.S_RETURN_TOUCHBACKS), 0)


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the page")
class BlockedPunt(unittest.TestCase):
    """b81 strict totals (revision 2): a blocked punt that leaves the ball behind the punter's goal line (his line to
    goal above 100) is a safety or a touchdown for the blocking club, by a private draw, at the NFL's rate; any other
    block keeps retail's exit (next state 3)."""

    def test_the_nfl_rate(self):
        self.assertEqual((so.BLOCKED_PUNT_TDS, so.BLOCKED_PUNT_SAFETIES), (22, 17))
        page = so.code_for(PAGE_VA)
        threshold = struct.unpack_from("<I", page, so.DATA_OFF + so.D_BLOCK_TD)[0]
        self.assertEqual(threshold, round(22 / 39 * 65536))

    def test_a_block_short_of_the_goal_line_keeps_retail(self):
        m = _block_machine()
        m.f(so.SIM_LINE_TO_GOAL, 99.0)
        self.assertEqual(m.run(PAGE_VA + so.labels()["block_exit"], [RETURN]), RETURN)
        self.assertEqual((m.get_u32(so.SIM_STATE), m.reg("EBX"), m.reg("ESP")), (3, 0x12345678, STACK))
        self.assertEqual(m.get_u32(so.STATE_VA + so.S_BLOCK_SEEN), 0)

    def test_the_safety(self):
        """The commit's safety writes, with the punt's record (records - 2, type 7) flagged as the scoring play and the
        block's own record (type 0xC, the last) left alone: the postgame defensive walker would credit its player a
        touchdown (review F1). A record before the block that is not a punt is not flagged either."""
        for punt_word, flagged in ((0x00000047, 0x10000047), (0x00000041, 0x00000041)):
            with self.subTest(punt_word=hex(punt_word)):
                m = _block_machine(threshold=0)
                m.f(so.SIM_LINE_TO_GOAL, 101.31)
                m.u32(LOG + 0x74 + 20 * 59, punt_word)              # the punt's record (records - 2 = 59)
                m.u32(LOG + 0x74 + 20 * 60, 0x0000000C)             # the block's record (records - 1 = 60)
                m.u32(LOG + 0x3C74 + 4 * 40, 0x01400000)            # the drive's summary word (plays mod 128 = 40)
                self.assertEqual(m.run(PAGE_VA + so.labels()["block_exit"], [RETURN]), RETURN)
                self.assertEqual((m.reg("EBX"), m.reg("ESP")), (0x12345678, STACK))
                self.assertEqual(m.get_u32(SIDE_AWAY_COLUMNS + 0x254 + 4), 9)       # 2 points to the blocking club
                self.assertEqual((m.get_f(so.SIM_LINE_TO_GOAL), m.get_u32(so.SIM_STATE), m.get_u32(so.SIM_KIND),
                                  m.get_u32(so.SIM_DOWN), m.get_f(so.SIM_TO_GO)), (80.0, 7, 1, 0, 0.0))
                self.assertEqual((m.get_u32(LOG + 0x74 + 20 * 59), m.get_u32(LOG + 0x74 + 20 * 60)),
                                 (flagged, 0x0000000C))
                self.assertEqual(m.get_u32(LOG + 0x3C74 + 4 * 40), (0x01400000 & 0xFEBFFFFF) | 0x1E800000)
                self.assertEqual(m.get_u32(so.STATE_VA + so.S_BLOCK_SAFETIES), 1)

    def test_the_touchdown(self):
        """The return from the goal line (line 0: no return yards, review F4) by the recovering defender, and the
        team-line punt return and punt-return touchdown the return handler will book taken back first (review F2; the
        possession stand-in here leaves the offense as it is, so the offense's line is the one checked)."""
        m = _block_machine(threshold=65536)
        m.f(so.SIM_LINE_TO_GOAL, 101.31)
        for off, value in ((0x83, 5), (0x1AC, 1), (0x85, 1)):
            m.put(SIDE_HOME_COLUMNS + off, bytes([value]))
        self.assertEqual(m.run(PAGE_VA + so.labels()["block_exit"], [RETURN]), RETURN)
        st = so.STATE_VA
        self.assertEqual((m.get_u32(so.SIM_RETURNER), m.get_u32(so.SIM_TACKLER), m.get_f(so.SIM_PUNT_DISTANCE),
                          m.get_u32(so.SIM_STATE), m.get_u32(st + so.S_BLOCK_PENDING), m.get_u32(st + so.S_BLOCK_TDS)),
                         (0x00B30900, 0x00B30500, 0.0, so.PUNT_RETURN_STATE, 1, 1))
        self.assertEqual(m.get_f(so.SIM_LINE_TO_GOAL), 0.0)
        self.assertEqual([bytes(m.uc.mem_read(SIDE_HOME_COLUMNS + off, 1))[0] for off in (0x83, 0x1AC, 0x85)], [4, 0, 0])
        self.assertEqual((m.reg("EBX"), m.reg("ESP")), (0x12345678, STACK))

    def test_the_draw_is_the_page_hash_of_the_fixture_seed_and_a_counter(self):
        page = so.code_for(PAGE_VA)
        threshold = struct.unpack_from("<I", page, so.DATA_OFF + so.D_BLOCK_TD)[0]
        tds = 0
        for n in range(24):
            m = _block_machine()
            seed = 0x2468ACE1 + 977 * n
            m.u32(so.STATE_VA + so.S_SEED, seed)
            m.u32(so.STATE_VA + so.S_BLOCK_SEEN, n)
            m.f(so.SIM_LINE_TO_GOAL, 103.0)
            m.run(PAGE_VA + so.labels()["block_exit"], [RETURN])
            expect_td = (mix32(((seed ^ so.BLOCK_TAG) + n * so.GOLDEN) & 0xFFFFFFFF) & 0xFFFF) < threshold
            self.assertEqual(m.get_u32(so.SIM_STATE), so.PUNT_RETURN_STATE if expect_td else 7, n)
            tds += expect_td
        self.assertTrue(0 < tds < 24)

    def test_the_block_return_gains_nothing(self):
        """A block return (pending) gains exactly 0 (the ball is on the goal line; no return yards): st0 and the
        commit's argument. Any other return keeps its gain."""
        for pending, gain, expected in ((1, -2.5, 0.0), (1, 3.25, 0.0), (0, -2.5, -2.5), (0, 3.25, 3.25)):
            with self.subTest(pending=pending, gain=gain):
                m = _Machine(so.code_for(PAGE_VA))
                m.u32(so.STATE_VA + so.S_BLOCK_PENDING, pending)
                out = STACK + 0x100
                stub = (bytes.fromhex("83ec20") + bytes.fromhex("c7442410") + struct.pack("<f", gain)
                        + bytes.fromhex("d9442410") + b"\xe8" + struct.pack("<i", 0)        # call patched below
                        + bytes.fromhex("d91d") + struct.pack("<I", out)
                        + bytes.fromhex("8b442410a3") + struct.pack("<I", out + 4)
                        + bytes.fromhex("83c420") + b"\xe9" + struct.pack("<i", 0))
                at = 0x00A96800
                call_at = at + 3 + 8 + 4
                stub = bytearray(stub)
                stub[call_at - at + 1:call_at - at + 5] = struct.pack("<i", PAGE_VA + so.labels()["block_gain"] - call_at - 5)
                jmp_at = at + len(stub) - 5
                stub[-4:] = struct.pack("<i", RETURN - jmp_at - 5)
                m.put(at, bytes(stub))
                self.assertEqual(m.run(at, [RETURN]), RETURN)
                self.assertEqual((m.get_f(out), m.get_f(out + 4), m.get_u32(so.SIM_STATE)), (expected, expected, 2))
                self.assertEqual(m.get_u32(so.STATE_VA + so.S_BLOCK_PENDING), 0)


# b81 strict totals: kept mid-game states of root 76003's 2026 season on the 47b candidate a34e4183 (its outcomes page is
# revision 1), from a deterministic replay (b81/strict-totals/trace): before the week-6 two-point try that led to the
# phantom onside recovery (club 11), and before the week-2 punt that was blocked behind the punter's goal line (club 11
# punting from its 7, club 24 blocking); and on the 47c candidate a6ad0589 (revision 1), the same root's week 11 before
# club 25's late touchdown, two-point try and onside kick, which club 25 recovers (club 7 then punts and runs: in the
# 47c panel those plays are missing from club 7's stats, the record's group 3). NFL2K5_B81_STRICT_STATES names the
# folder (the three images and the two executables). And the 47b panel's root 47002, 2027 week 9 (its second season),
# before club 3's late touchdown: club 30 returns the kickoff for a touchdown, kicks the PAT and recovers its onside
# kick; club 3's last touchdown run is missing from its stats in the panel (rush TDs 21 played, 20 credited). And
# 76003 2026 week 2 on 47b before club 22's punt that comes down 6.7 yards deep in club 26's end zone (review F3).
STATES = Path(os.environ.get("NFL2K5_B81_STRICT_STATES", "") or "/nonexistent")
# b81 scoring2: the kept-state tests of revisions 2-3 run revision 3's frozen page (its state block at 0xE80; revision 4
# moved data and state up 0x80 for the red-zone block)
R3_STATE_OFF = 0xE80
STATE_FILES = {"default-7f13bf3f5.xbe": "a34e418368001aed0499b61a60152bfd61a4f3aaf6a0c6ef2499429ff651260a",
               "default-841dddeb0.xbe": "a6ad0589351269010f8adba3319c97ac4230f1b9ca4e2f1f622a0bf090413dda",
               "onsidedrive-76003-2026-w11.b81mem.gz": "3f0bd7dfd4cc30df605e979799e8515ed9b1ba45546656232cb90717ea0c89f7",
               "kickoff-47002-2027-w9.b81mem.gz": "feb78ad0bf29e04c489ac8e21755e1da7d6107b37c9e3d82939882b152a925af",
               "endzone-punt-76003-2026-w2-6649.b81mem.gz":
                   "8feb15c60b9ce790eb5777b78c6c241edf57039ccabda9ef3406c6b0e66052f2",
               "onside-76003-2026-w6.b81mem.gz": "9700f421cf2ca19cf901adf48b91863f904adef7780c17d5eeb6d2eafba804ec",
               "block-76003-2026-w2.b81mem.gz": "4de258b129b5316c0a737cac8f4b9c0ba0c89aacff89db392f5dc6c9961f1396"}


@unittest.skipUnless(HAVE_UC, "Unicorn is required")
class KeptStates(unittest.TestCase):
    """The simulator's own code from a kept mid-game state (state steps 0x10B250), with the image's revision 1 page and
    with this revision written over it (code and constants; the page's per-fixture state kept). Revision 1 shows each
    phantom (fails first); revision 2 has no snap from at or behind a goal line."""

    @classmethod
    def setUpClass(cls):
        import hashlib
        for name, digest in STATE_FILES.items():
            path = STATES / name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise unittest.SkipTest(f"NFL2K5_B81_STRICT_STATES: {name} is absent or differs")

    def _machine(self, image, revision, threshold=None, xbe="default-7f13bf3f5.xbe", without=(), rules="off"):
        """revision 1: the image's own page; 2 or 3: revision 3's page and sites (frozen in _b81_r3 since revision 4; 2
        kept for the strict-totals tests, which run with the kick rules' gate off: revision 3 then is revision 2); 4: this
        module's page (scoring2: the goal-line runs); "r2": the frozen revision 2. rules (the
        kept executables carry the kick rules and the dynamic kickoff): "off" puts the retail byte back at the kick rules'
        touchback site (revision 3's gate), "advanced" at the dynamic kickoff's launch site only, "dynamic" neither."""
        import unicorn
        from tests.nfl2k5_supersim_draft_fixture import Machine
        from tools import franchise_invariants as fi
        m = Machine((STATES / xbe).read_bytes(), trace_writes=False)
        for lo, data in fi.load_memory(STATES / image).regions:
            if lo < 0x3000000:
                m.uc.mem_write(lo, data)
        module = so
        if revision == "r2":
            from mod_editor.core import nfl2k5_sim_outcomes_b81_r2 as module
        elif revision in (2, 3):
            from mod_editor.core import nfl2k5_sim_outcomes_b81_r3 as module
        if revision in (2, 3, 4, "r2"):
            page = bytearray(module.code_for(PAGE_VA))
            if threshold is not None:
                page[module.DATA_OFF + so.D_BLOCK_TD:module.DATA_OFF + so.D_BLOCK_TD + 4] = struct.pack("<I", threshold)
            m.uc.mem_write(PAGE_VA, bytes(page[:module.STATE_OFF]))
            if revision == 4:
                try:
                    m.uc.mem_map(so.STATE_VA, PAGE)
                except Exception:
                    pass
                m.uc.mem_write(so.STATE_VA, bytes(PAGE))
            prev_after = {}
            if revision == 4:
                from mod_editor.core import nfl2k5_sim_outcomes_b81_r1 as r1
                prev_after = {va: a for _l, va, _r, a in r1.sites(PAGE_VA)}
            for label, va, retail, after in module.sites(PAGE_VA):
                allowed = (retail, after, prev_after[va]) if va in prev_after else (retail, after)
                self.assertIn(bytes(m.uc.mem_read(va, len(retail))), allowed, label)
                m.uc.mem_write(va, retail if label in without else after)
        if rules == "off":
            m.uc.mem_write(so.KR_TOUCHBACK_SITE, b"\xd8")
        elif rules == "advanced":
            m.uc.mem_write(so.DK_LAUNCH_SITE, b"\x83")
        m.uc.ctl_flush_tb()
        snaps, credits = [], []
        root = m.get(0xB72918)
        base = m.get(root + 0x1C)

        def club(side):
            return (m.get(m.get(side)) - base) // 500

        def line():
            return struct.unpack("<f", bytes(m.uc.mem_read(so.SIM_LINE_TO_GOAL, 4)))[0]

        def dispatch(uc, a, n, _):         # every snap (run, pass, kick states): who has the ball, its kind, where
            if m.get(so.SIM_STATE) in (4, 5, 6):
                snaps.append((club(so.SIM_OFFENSE), m.get(so.SIM_KIND), line()))

        def stat(uc, a, n, _):             # a stat read for a player during a return (state 13-16)
            if 13 <= m.get(0xA971BC) <= 16:
                credits.append((m.reg("ECX"), m.reg("EDX")))
        m.uc.hook_add(unicorn.UC_HOOK_CODE, dispatch, begin=0x105020, end=0x105020)
        m.uc.hook_add(unicorn.UC_HOOK_CODE, stat, begin=0xCB240, end=0xCB240)
        m.club, m.line, m.snaps, m.credits = club, line, snaps, credits
        return m

    @staticmethod
    def _score(m, side):
        columns = m.get(side + 0x314)
        return sum(m.get(columns + 0x254 + 4 * q) for q in range(5))

    def _steps(self, m, n):
        for _ in range(n):
            m.call(0x10B250, budget=400_000_000)

    @staticmethod
    def _to_game_end(m):
        for _ in range(400):
            if m.call(0x10B250, budget=400_000_000) == 5 or m.get(so.SIM_STATE) == 18:
                return
        raise AssertionError("the game did not end")

    @staticmethod
    def _records_outside_their_drive(m):
        """The play log 0xE53800: [+0] the drive count (the open drive's index), [+4] the records; the drive summary at
        +0x3C74 (128 words, bits 8-20 the drive's first record); each record (+0x74, 20 bytes) tags its drive in bits
        7-13 of its first word. Returns the records whose tagged drive does not hold them."""
        log = 0xE53800
        drives, records = m.get(log), m.get(log + 4)
        first = lambda d: (m.get(log + 0x3C74 + 4 * (d % 128)) >> 8) & 0x1FFF
        end = lambda d: records if d == drives else first(d + 1)
        out = []
        for i in range(records):
            d = (m.get(log + 0x74 + 20 * (i % 0x300)) >> 7) & 0x7F
            if not first(d) <= i < end(d):
                out.append(i)
        return out

    def test_the_47b_build_reads_previous_and_every_route_upgrades_it(self):
        """The 47b panel's executable (revision 1, written by a Studio build) reads "previous"; the in-place route that
        update-v09 and edit-sim-qb use (mod_build._sim_outcomes_with_realism) upgrades it to revision 3, and so does a
        revision 2 image (revision 2 applied over it)."""
        from mod_editor.core import mod_build
        from mod_editor.core import nfl2k5_sim_realism as realism
        built = (STATES / "default-7f13bf3f5.xbe").read_bytes()
        # b81 scoring2: this build's season realism carries the red-zone pass scale 0.64 ("b81fb", legacy); the in-place
        # routes update realism first (edit-sim-qb and update-v09 do), then the outcomes route runs on the result
        self.assertEqual((realism.status(built), realism.revision(built), so.status(built)), ("legacy", "b81fb", "previous"))
        built, _ = realism.apply(built)
        self.assertEqual((realism.status(built), so.status(built)), ("applied", "previous"))
        up, receipt = mod_build._sim_outcomes_with_realism(built)
        self.assertEqual((so.status(up), so.read_settings(up)["revision"], receipt["upgraded_from"]),
                         ("applied", 5, "revision 1"))
        from mod_editor.core import nfl2k5_sim_outcomes_b81_r2 as r2
        two, _ = r2.apply(built)
        self.assertEqual((so.status(two), so.read_settings(two)["revision"]), ("previous", 2))
        up2, receipt2 = mod_build._sim_outcomes_with_realism(two)
        self.assertEqual((so.status(up2), receipt2["upgraded_from"], up2 == up), ("applied", "revision 2", True))
        from mod_editor.core import nfl2k5_sim_outcomes_b81_r3 as r3                 # revision 4 (scoring2)
        three, _ = r3.apply(built)
        self.assertEqual((r3.status(three), so.status(three), so.read_settings(three)["revision"]), ("applied", "previous", 3))
        up3, receipt3 = mod_build._sim_outcomes_with_realism(three)
        self.assertEqual((so.status(up3), receipt3["upgraded_from"], up3 == up), ("applied", "revision 3", True))
        self.assertEqual(so.status(so.remove(three)[0]), "retail")
        back, _ = so.remove(two)
        self.assertEqual(so.status(back), "retail")
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(up)
        for label, va, _retail, after in so.sites(so.PLACEHOLDER_VA):
            self.assertEqual(image.read(va, len(after)), after, label)

    def test_an_onside_kick_after_a_try_kicks_from_the_kickoff_spot(self):
        """Week 6, club 11 (Q4, behind) tries for two from the 2, then kicks onside. Revision 1: the onside kick leaves
        from the 2 and club 11 recovers at -10.33, a first down inside club 13's end zone, and scores 6 on the next
        snap. Revision 2: it leaves from the 30 (line 70) and club 11 recovers at its 42 (line 57.67)."""
        m = self._machine("onside-76003-2026-w6.b81mem.gz", 1)
        self._steps(m, 3)
        self.assertIn((11, 0, struct.unpack("<f", struct.pack("<f", -10.328666687011719))[0]),
                      [(c, k, struct.unpack("<f", struct.pack("<f", v))[0]) for c, k, v in m.snaps])
        m = self._machine("onside-76003-2026-w6.b81mem.gz", 2)
        self._steps(m, 3)
        scrimmage = [(c, round(v, 2)) for c, k, v in m.snaps if k == 0]
        self.assertEqual(scrimmage[0], (11, 57.67))
        self.assertTrue(all(0 < v < 100 for _c, _k, v in m.snaps), m.snaps)
        self.assertGreaterEqual(m.get(PAGE_VA + R3_STATE_OFF + so.S_TRY_KICKOFFS), 1)

    def test_an_onside_recovery_leaves_every_record_inside_its_drive(self):
        """Week 6's onside kick after the try is recovered by the kicking club (club 11) in both revisions. Revision 1:
        the kick's record (158) is tagged with a drive left empty, the record the stat walker stops at for club 13.
        Revision 2: the kick's record is retagged with the recovering drive that holds it; every record inside its
        drive."""
        m = self._machine("onside-76003-2026-w6.b81mem.gz", 1)
        self._to_game_end(m)
        self.assertEqual(self._records_outside_their_drive(m), [158])
        m = self._machine("onside-76003-2026-w6.b81mem.gz", 2)
        self._to_game_end(m)
        self.assertEqual(self._records_outside_their_drive(m), [])

    @staticmethod
    def _drive_table(m):
        """The play log's drive count and every drive's summary word (the drive table)."""
        log = 0xE53800
        return [m.get(log)] + [m.get(log + 0x3C74 + 4 * d) for d in range(m.get(log) + 1)]

    @staticmethod
    def _merge_against_the_log(m, team, side):
        """Run the native postgame merge 0x134DD0 for one club (eax = the club, ecx = its index, the side pushed) and
        return (rush attempts it credits, run records of that side's drives, punts it credits, punt records, rushing
        touchdowns it credits)."""
        log = 0xE53800
        drives, records = m.get(log), m.get(log + 4)
        word = lambda d: m.get(log + 0x3C74 + 4 * (d % 128))
        runs = punts = 0
        for i in range(records):
            w = m.get(log + 0x74 + 20 * (i % 0x300))
            if (word((w >> 7) & 0x7F) >> 21) & 1 != side:
                continue
            runs += (w & 15) == 1 and 1 <= (w >> 4) & 7 <= 4          # a run from scrimmage (downs 1-4)
            punts += (w & 15) == 7
        root = m.get(0xB72918)
        club = m.get(root + 0x1C) + 500 * team
        players = [p for p in (m.get(club + 4 * k) for k in range(m.uc.mem_read(club + 0x11C, 1)[0])) if p]

        def total(field):
            previous = m.get(0xBD7F98)
            m.put(0xBD7F98, 0)                     # the regular-season class (season_probe.stat_line)
            value = sum(m.call(0x14EE40, ecx=p, edx=field, budget=5_000_000) & 0xFFFF for p in players)
            m.put(0xBD7F98, previous)
            return value
        before = (total(1), total(32), total(3))
        m.call(0x134DD0, eax=club, ecx=team, args=(side, 0), budget=2_000_000_000)
        return total(1) - before[0], runs, total(32) - before[1], punts, total(3) - before[2]

    @staticmethod
    def _merge_player_deltas(m, team, side, fields):
        """Run the native postgame merge for one club; {roster player: {field: change}} for the players that changed."""
        root = m.get(0xB72918)
        club = m.get(root + 0x1C) + 500 * team
        players = [p for p in (m.get(club + 4 * k) for k in range(m.uc.mem_read(club + 0x11C, 1)[0])) if p]

        def read():
            previous = m.get(0xBD7F98)
            m.put(0xBD7F98, 0)
            out = {p: {f: m.call(0x14EE40, ecx=p, edx=f, budget=5_000_000) & 0xFFFF for f in fields} for p in players}
            m.put(0xBD7F98, previous)
            return out
        before = read()
        m.call(0x134DD0, eax=club, ecx=team, args=(side, 0), budget=2_000_000_000)
        after = read()
        return {p: {f: after[p][f] - before[p][f] for f in fields if after[p][f] != before[p][f]}
                for p in players if after[p] != before[p]}

    def test_the_other_club_keeps_its_stats_after_an_onside_recovery(self):
        """47c, root 76003 2026 week 11: club 25 (away) scores late, tries for two and recovers its onside kick; club 7
        (home) later runs and punts. Revision 1: the kick's record is left outside its drive and the merge credits club 7
        29 of its 32 runs and 2 of its 3 punts (the panel's native counters had the same 2). Revision 2 without the
        onside setup site: the same fault (one of 30 runs lost). Revision 2: every record inside its drive and every run
        and punt credited, for both clubs."""
        args = dict(xbe="default-841dddeb0.xbe")
        m = self._machine("onsidedrive-76003-2026-w11.b81mem.gz", 1, **args)
        self._to_game_end(m)
        self.assertEqual(self._records_outside_their_drive(m), [161])
        self.assertEqual(self._merge_against_the_log(m, 7, 0)[:4], (29, 32, 2, 3))
        m = self._machine("onsidedrive-76003-2026-w11.b81mem.gz", 2, without=("onside_recovery_drive",), **args)
        self._to_game_end(m)
        self.assertEqual(self._records_outside_their_drive(m), [161])
        credited, runs, _p, _q, _t = self._merge_against_the_log(m, 7, 0)
        self.assertLess(credited, runs)
        m = self._machine("onsidedrive-76003-2026-w11.b81mem.gz", 2, **args)
        self._to_game_end(m)
        self.assertEqual(self._records_outside_their_drive(m), [])
        self.assertGreaterEqual(m.get(PAGE_VA + R3_STATE_OFF + so.S_ONSIDE_KEPT), 1)
        for team, side in ((7, 0), (25, 1)):
            credited, runs, punted, punts, _t = self._merge_against_the_log(m, team, side)
            self.assertEqual((credited, punted), (runs, punts), team)

    @staticmethod
    def _next_snap_after(m, force, steps=6, at=102.0, hold=True):
        """Step until the first snap (run, pass or kick state) after the forced event; returns (state, kind, line).
        force: "fair" (the post-punt fair-catch decision 0x107704 made a fair catch while the ball is behind the
        receiving goal line), "kick" (the ball of the next kickoff put down at the receiving 2, line 102, at the
        post-play after the kick, under 104 so the simulator returns it, and the return's gain made -1 at the commit:
        held in the end zone) or None (the game as it is, after the next punt)."""
        import unicorn
        done = {"forced": 0, "punted": False}
        seen = []

        def line():
            return struct.unpack("<f", bytes(m.uc.mem_read(so.SIM_LINE_TO_GOAL, 4)))[0]

        def dispatch(uc, a, n, _):
            st = m.get(so.SIM_STATE)
            if st == 9:
                done["punted"] = True
            if force == "kick" and st == 2 and m.get(0xA971B4) == 7 and not done["forced"]:
                m.uc.mem_write(so.SIM_LINE_TO_GOAL, struct.pack("<f", at))
                done["forced"] = 1 if hold else 2
            ready = done["forced"] if force else done["punted"]
            if st in (4, 5, 6, 9) and ready:
                seen.append((st, m.get(so.SIM_KIND), round(line(), 2)))

        def commit(uc, a, n, _):
            if force == "kick" and done["forced"] == 1 and m.get(0xA971BC) == 13:
                m.uc.mem_write(m.reg("ESP") + 4, struct.pack("<f", -1.0))
                done["forced"] = 2

        def fair(uc, a, n, _):
            if force == "fair" and line() > 100 and not done["forced"]:
                m.reg("EAX", 1)
                done["forced"] = 1
        m.uc.hook_add(unicorn.UC_HOOK_CODE, dispatch, begin=0x105020, end=0x105020)
        m.uc.hook_add(unicorn.UC_HOOK_CODE, commit, begin=0x106480, end=0x106480)
        m.uc.hook_add(unicorn.UC_HOOK_CODE, fair, begin=0x107704, end=0x107704)
        for _ in range(steps):
            m.call(0x10B250, budget=400_000_000)
            snaps = [x for x in seen if x[0] != 9]
            if snaps:
                return snaps[0]
        raise AssertionError("no snap after the event")

    def test_a_punt_return_held_in_the_end_zone_is_a_touchback(self):
        """Week 2, club 22 punts from its 39 and the ball comes down 6.7 yards deep in club 26's end zone; the touchback
        draw fails and the return loses a yard (107.7). Revision 1: the commit's rule for a play that starts and ends
        behind the goal line puts club 26's first down at the 1 (line 99). Revision 2: a touchback, first and 10 at the
        20 (line 80)."""
        m = self._machine("endzone-punt-76003-2026-w2-6649.b81mem.gz", 1)
        self.assertEqual(self._next_snap_after(m, None), (4, 0, 99.0))
        m = self._machine("endzone-punt-76003-2026-w2-6649.b81mem.gz", 2)
        receiving = m.get(so.SIM_DEFENSE)
        returns = bytes(m.uc.mem_read(m.get(receiving + 0x314) + 0x83, 1))[0]
        self.assertEqual(self._next_snap_after(m, None)[1:], (0, 80.0))
        self.assertEqual(m.get(PAGE_VA + R3_STATE_OFF + so.S_RETURN_TOUCHBACKS), 1)
        # re-check R1: booked as the native touchback: no team punt return, the punt record flagged as a touchback with
        # no returner and no return yards, its net distance to the 20, and the punter's touchback in the merge
        self.assertEqual(bytes(m.uc.mem_read(m.get(receiving + 0x314) + 0x83, 1))[0], returns)
        self._to_game_end(m)
        log = 0xE53800
        punts = [(m.get(log + 0x74 + 20 * i), bytes(m.uc.mem_read(log + 0x74 + 20 * i, 20))) for i in range(m.get(log + 4))
                 if m.get(log + 0x74 + 20 * i) & 15 == 7]
        held = [r for w, r in punts if w & 0x08000000 and r[0xD] == 0 and (struct.unpack_from("<I", r, 0xC)[0] >> 22) & 0xFF == 0]
        self.assertGreaterEqual(len(held), 1)
        root = m.get(0xB72918)
        punting_team = 22
        side = 0 if (m.get(so.HOME_SIDE) - m.get(root + 0x1C)) // 500 == punting_team else 1
        deltas = self._merge_player_deltas(m, punting_team, side, (71,))
        self.assertIn({71: 1}, list(deltas.values()), "the punter's touchback")

    def test_a_fair_catch_in_the_end_zone_is_a_touchback(self):
        """The same punt with the fair catch chosen (0x107704). Revision 1: club 26's first down inside its own end zone
        (line 106.7). Revision 2: the retail touchback block, at the 20."""
        m = self._machine("endzone-punt-76003-2026-w2-6649.b81mem.gz", 1)
        self.assertEqual(self._next_snap_after(m, "fair")[1:], (0, 106.7))
        m = self._machine("endzone-punt-76003-2026-w2-6649.b81mem.gz", 2)
        self.assertEqual(self._next_snap_after(m, "fair")[1:], (0, 80.0))
        self.assertEqual(m.get(PAGE_VA + R3_STATE_OFF + so.S_PUNT_TOUCHBACKS), 1)

    def test_kickoff_and_free_kick_returns_held_in_the_end_zone_are_touchbacks(self):
        """Week 2's block state, the next kick put down at the receiving 2 and its return held at the 3 behind the goal
        line: revision 1 (its next kickoff, after club 24's field goal from the end zone) gives the receiving club a first
        down at the 1; revision 2 a touchback at the 20, after the block touchdown's kickoff and after the safety's free
        kick from the punting club's 20. An onside kick (8 to 15 yards from the 30) cannot reach an end zone."""
        m = self._machine("block-76003-2026-w2.b81mem.gz", 1)
        self.assertEqual(self._next_snap_after(m, "kick")[1:], (0, 99.0))
        for threshold, what in ((65536, "kickoff after the touchdown"), (0, "free kick after the safety")):
            with self.subTest(what=what):
                m = self._machine("block-76003-2026-w2.b81mem.gz", 2, threshold)
                self.assertEqual(self._next_snap_after(m, "kick")[1:], (0, 80.0))
                self.assertEqual(m.get(PAGE_VA + R3_STATE_OFF + so.S_RETURN_TOUCHBACKS), 1)

    def test_revision_4_keeps_the_accounting_exact_where_the_goal_line_changes_the_game(self):
        """Revision 4 (scoring2): the same kept game played to the end with revision 4's goal-line runs (another flow
        from the first stopped run on): every record lies inside its drive, and the native merge credits every run,
        punt and rushing touchdown of the play log to both clubs (the strict-totals accounting the project rule asked
        to keep exact)."""
        m = self._machine("kickoff-47002-2027-w9.b81mem.gz", 4)
        self._to_game_end(m)
        self.assertEqual(self._records_outside_their_drive(m), [])
        for team, side in ((3, 0), (30, 1)):
            credited, runs, punted, punts, _tds = self._merge_against_the_log(m, team, side)
            with self.subTest(team=team):
                self.assertEqual((credited, punted), (runs, punts))

    def test_the_panel_row_whose_touchdown_was_lost(self):
        """47b, root 47002, 2027 week 9 (the group-2 row "club 3 rush TD 21 vs 20"): club 30 returns club 3's kickoff
        for a touchdown, kicks the PAT and recovers its onside kick; club 3 later scores on a run. The flow is the same in
        both revisions (no try kickoff, no blocked punt). Revision 1: the onside kick's record (163) lies outside its drive
        and the merge credits club 3 two rushing touchdowns, one run short. Revision 2: three, every run."""
        m = self._machine("kickoff-47002-2027-w9.b81mem.gz", 1)
        self._to_game_end(m)
        self.assertEqual(self._records_outside_their_drive(m), [163])
        self.assertEqual(self._merge_against_the_log(m, 3, 0), (25, 26, 4, 4, 2))
        table = self._drive_table(m)
        m = self._machine("kickoff-47002-2027-w9.b81mem.gz", 2)
        self._to_game_end(m)
        self.assertEqual(self._records_outside_their_drive(m), [])
        self.assertEqual(self._drive_table(m), table, "the drive table is the original game's byte for byte")
        self.assertEqual(self._merge_against_the_log(m, 3, 0), (26, 26, 4, 4, 3))
        credited, runs, punted, punts, _t = self._merge_against_the_log(m, 30, 1)
        self.assertEqual((credited, punted), (runs, punts))

    def test_a_punt_blocked_behind_the_goal_line_is_a_safety_or_a_touchdown(self):
        """Week 2, club 11 punts from its 7 (line 93.05) and the block puts the ball behind its goal line (101.31).
        Revision 1: club 24 gets a first down at -1.31 inside club 11's end zone (and kicked a field goal from there).
        Revision 2, the draw forced each way: a safety (club 24 +2, club 11's free kick from its 20) or a touchdown (the
        recovering defender's blocked-punt return touchdown from the goal line, +6, then the try); the draw as installed
        gives this block a touchdown. To the end of the game and through the native merge: the safety credits no
        defensive touchdown (review F1), the touchdown exactly one, to one blocking-side player, with its 6 points, the
        block record carries no return yards (F4) and the team line books no punt return (F2)."""
        m = self._machine("block-76003-2026-w2.b81mem.gz", 1)
        self._steps(m, 1)
        self.assertIn((24, 0, -1.31), [(c, k, round(v, 2)) for c, k, v in m.snaps])
        for threshold, outcome in ((0, "safety"), (65536, "touchdown"), (None, "touchdown")):
            with self.subTest(outcome=outcome, threshold=threshold):
                m = self._machine("block-76003-2026-w2.b81mem.gz", 2, threshold)
                self.assertEqual((m.club(so.SIM_OFFENSE), m.club(so.SIM_DEFENSE)), (11, 24))
                blocking, punting = m.get(so.SIM_DEFENSE), m.get(so.SIM_OFFENSE)
                before, other = self._score(m, blocking), self._score(m, punting)
                team_line = [bytes(m.uc.mem_read(m.get(blocking + 0x314) + off, 1))[0] for off in (0x83, 0x1AC, 0x85)]
                self._steps(m, 1)
                self.assertEqual(self._score(m, punting), other)
                st = PAGE_VA + R3_STATE_OFF
                if outcome == "safety":
                    self.assertEqual(self._score(m, blocking), before + 2)
                    self.assertEqual(m.get(st + so.S_BLOCK_SAFETIES), 1)
                else:
                    self.assertGreaterEqual(self._score(m, blocking), before + 6)
                    defender = m.get(st + so.S_BLOCK_PLAYER)
                    self.assertIn(defender, [m.get(blocking + 8 + 4 * i) for i in range(64)])   # on the blocking side
                    self.assertEqual(m.get(st + so.S_BLOCK_TDS), 1)
                self.assertTrue(all(0 < v < 100 for _c, _k, v in m.snaps), m.snaps)
                line = m.get(blocking + 0x314)
                self.assertEqual([bytes(m.uc.mem_read(line + off, 1))[0] for off in (0x83, 0x1AC, 0x85)], team_line,
                                 "the block return booked a team punt return")
                self._to_game_end(m)                         # and the play log stays whole to the end of the game
                self.assertEqual(self._records_outside_their_drive(m), [])
                self.assertTrue(all(0 < v < 100 for _c, _k, v in m.snaps), m.snaps)
                log = 0xE53800
                blocks = [m.get(log + 0x74 + 20 * i + 12) for i in range(m.get(log + 4))
                          if m.get(log + 0x74 + 20 * i) & 15 == 0xC]
                self.assertEqual([(w >> 22) & 0xFF for w in blocks], [0], "the block record's return yards")
                # the merge (review F1, F2): defensive touchdowns (field 23) and points (69) for the blocking club
                side = 0 if blocking == so.HOME_SIDE else 1
                deltas = self._merge_player_deltas(m, 24, side, (23, 69))
                scorers = {p: d for p, d in deltas.items() if d.get(23)}
                if outcome == "safety":
                    self.assertEqual(scorers, {}, "a defensive touchdown credited for a safety")
                else:
                    self.assertEqual(list(scorers.values()), [{23: 1, 69: 6}])
                other = self._merge_player_deltas(m, 11, 1 - side, (23,))
                self.assertEqual(other, {})


class KickRulesInTheSimulator(KeptStates):
    """Revision 3 (b81 sim kickoff). The kept executables carry the played game's kick rules (kickoff from the 35, the
    touchback on a kickoff to the 35, the PAT from the 15) and the dynamic kickoff. Fail first: the frozen revision 2 on
    the same executable kicks from the 30, puts every touchback at the 20, kicks every PAT from the 2 and returns about
    96% of kickoffs to about the own 23. Revision 3 follows the kick rules (Advanced: the dynamic kickoff's gate off) and,
    with the dynamic kickoff, the 2025 outcome model; with the kick rules' gate off it is revision 2."""

    KR = PAGE_VA + R3_STATE_OFF

    def _kickoff_trials(self, m, n):
        """Force n kickoffs (state 7 from the retail spot, line 70) and step to the next snap: [(class, first snap
        line)] where the class is read from revision 3's counters (None for revision 2)."""
        import unicorn
        out = []
        counters = ("S_TB35", "S_TB20", "S_SPOT40", "S_RETURNS")
        snap = getattr(m, "_first_snap", None)
        if snap is None:                 # one hook per machine (the helper may be called once per kick)
            snap = m._first_snap = []

            def dispatch(uc, a, sz, _):  # the first snap after the kick (one step can run the return and the snap):
                st = m.get(so.SIM_STATE)  # run, pass, field goal, punt or the scrimmage play 12 (0x104C60)
                if st in (4, 5, 6, 9, 12) and not snap:
                    snap.append((st, round(m.line(), 2)))
            m.uc.hook_add(unicorn.UC_HOOK_CODE, dispatch, begin=0x105020, end=0x105020)
        for _ in range(n):
            for va, v in ((so.SIM_STATE, 7), (so.SIM_KIND, 1), (so.SIM_DOWN, 0), (so.SIM_TO_GO, 0),
                          (so.SIM_PERIOD_INDEX, 1)):
                m.uc.mem_write(va, struct.pack("<I", v))
            m.uc.mem_write(so.SIM_CLOCK_FRACTION, struct.pack("<f", 0.5))
            m.uc.mem_write(so.SIM_LINE_TO_GOAL, struct.pack("<f", so.KICKOFF_LINE))
            before = [m.get(self.KR + getattr(so, c)) for c in counters]
            snap.clear()
            for _step in range(8):
                m.call(0x10B250, budget=400_000_000)
                if snap:
                    break
            moved = [c for c, b in zip(counters, before) if m.get(self.KR + getattr(so, c)) != b]
            out.append((moved[0] if moved else None, *(snap[0][::-1] if snap else (None, None))))
        return out

    def test_with_the_kick_rules_off_a_game_is_revision_2s(self):
        """The gate: on the same executable with the kick rules' touchback site retail, revision 3 plays the rest of a
        kept game to the same play log, drive table and score as the frozen revision 2, byte for byte."""
        logs = []
        for revision, rules in (("r2", "dynamic"), (3, "off"), (3, "dynamic")):
            m = self._machine("block-76003-2026-w2.b81mem.gz", revision, rules=rules)
            self._to_game_end(m)
            log = bytes(m.uc.mem_read(0xE53800, 0x74 + 20 * 0x300 + 4 * 128))
            logs.append((log, self._score(m, so.HOME_SIDE), self._score(m, so.AWAY_SIDE)))
        self.assertEqual(logs[1], logs[0])
        self.assertNotEqual(logs[2][0], logs[0][0], "the kick rules change the game")

    def test_kickoffs_and_onside_kicks_leave_from_the_35(self):
        """Week 6, club 11 tries for two, then kicks onside (8 to 15 yards). Revision 2 on this executable: from its 30
        (line 70), recovered at its 42 (line 57.67). Revision 3: from the kick rules' 35 (line 65), at its 47 (52.67)."""
        for revision, rules, want in (("r2", "advanced", 57.67), (3, "advanced", 52.67), (3, "dynamic", 52.67)):
            with self.subTest(revision=revision, rules=rules):
                m = self._machine("onside-76003-2026-w6.b81mem.gz", revision, rules=rules)
                self._steps(m, 3)
                self.assertEqual([(c, round(v, 2)) for c, k, v in m.snaps if k == 0][0], (11, want))
                if revision == 3:
                    self.assertEqual(m.get(self.KR + so.S_ONSIDE_KICKS), 1)
                    self.assertEqual((m.get(self.KR + so.S_KO_LINE), m.get(self.KR + so.S_KR_TB),
                                      m.get(self.KR + so.S_PAT_LINE)),
                                     tuple(struct.unpack("<I", struct.pack("<f", v))[0] for v in (65.0, 65.0, 15.0)))

    def test_advanced_kickoff_touchbacks_go_to_the_35_and_free_kicks_to_the_20(self):
        """Advanced (the kick rules without the dynamic kickoff): the retail kick-distance model from the 35, and a
        touchback on a kickoff at the 35. Week 2's block state, the next kick put down 6 yards deep (line 106: retail
        rules a touchback) or at the receiving 2 with its return held 3 yards deep (revision 2's end-zone rule): the
        kickoff after the block touchdown starts at the 35 (line 65; revision 2: 80), the free kick after the safety at
        the 20 (line 80, both)."""
        for force, line in (("deep", 106.0), ("kick", 102.0)):
            for threshold, what, want in ((65536, "kickoff after the touchdown", 65.0),
                                          (0, "free kick after the safety", 80.0)):
                for revision in ("r2", 3):
                    with self.subTest(force=force, what=what, revision=revision):
                        m = self._machine("block-76003-2026-w2.b81mem.gz", revision, threshold, rules="advanced")
                        got = self._next_snap_after(m, "kick", at=line, hold=force == "kick")
                        self.assertEqual(got[1:], (0, want if revision == 3 else 80.0))

    def test_the_dynamic_kickoff_follows_the_2025_outcomes(self):
        """Experimental: 1200 kickoffs forced from three kept states. The classes come out at the 2025 rates (within 4
        standard errors), each starts where the rule says (touchback to the 35: line 65; landing zone then end zone:
        the 20; short or out: the 40), and returns start near the 2025 mean (own 30.15). Revision 2 on the same
        executables: no start at the 35 or the 40, returns to about the own 23.5."""
        rates = {"S_TB35": so.KICKOFFS_2025["touchback_35"] / 2830, "S_TB20": so.KICKOFFS_2025["touchback_20"] / 2830,
                 "S_SPOT40": so.KICKOFFS_2025["the_40"] / 2830,
                 "S_RETURNS": (so.KICKOFFS_2025["returned"] + so.KICKOFFS_2025["end_zone_returned"]) / 2830}
        trials = {}
        for revision in ("r2", 3):
            rows = []
            for name in ("block-76003-2026-w2.b81mem.gz", "kickoff-47002-2027-w9.b81mem.gz",
                         "onsidedrive-76003-2026-w11.b81mem.gz"):
                rows += self._kickoff_trials(self._machine(name, revision, rules="dynamic"), 400)
            trials[revision] = rows
        rows = trials[3]
        n = len(rows)
        for cls, rate in rates.items():
            share = sum(c == cls for c, _l, _s in rows) / n
            self.assertLess(abs(share - rate), 4 * (rate * (1 - rate) / n) ** 0.5, (cls, share, rate))
        self.assertEqual(sum(c is None for c, _l, _s in rows), 0)
        starts = {cls: {line for c, line, st in rows if c == cls} for cls in ("S_TB35", "S_TB20", "S_SPOT40")}
        self.assertEqual(starts, {"S_TB35": {65.0}, "S_TB20": {80.0}, "S_SPOT40": {60.0}})
        returned = [100 - line for c, line, st in rows if c == "S_RETURNS" and st != 6]   # 6: the try after a TD
        mean = sum(returned) / len(returned)
        self.assertLess(abs(mean - 30.15), 1.5, mean)
        self.assertLess(abs(sorted(returned)[len(returned) // 2] - 29.0), 1.5)
        old = [100 - line for _c, line, st in trials["r2"] if st not in (None, 6)]
        self.assertFalse({65.0, 60.0} & {round(100 - v, 2) for v in old})
        self.assertLess(sum(old) / len(old), 25.0)

    def test_kickoff_return_touchdowns_stand_with_the_keep_chance(self):
        """The project's gate (B0: 0.97% of kickoff returns scored against the NFL's 0.32%). Every kickoff return's
        gain forced to a touchdown at the return handler (0x10A670): with the kick rules on (Experimental and Advanced)
        each one stands with chance KR_TD_KEEP (within 4 standard errors over 300 kicks; the try follows), and a stopped
        one starts between the receiving club's own 50 and 80 (line 50..20, to the half yard the commit rounds); revision 2 on the same executable, and
        revision 3 with the kick rules off, keep every one."""
        import unicorn
        for revision, rules in (("r2", "dynamic"), (3, "off"), (3, "dynamic"), (3, "advanced")):
            with self.subTest(revision=revision, rules=rules):
                m = self._machine("block-76003-2026-w2.b81mem.gz", revision, rules=rules)

                forced = []

                def force(uc, a, sz, _, m=m):
                    if m.get(so.PLAY_KIND_STATE) == so.KICK_RETURN_STATE:
                        uc.mem_write(m.reg("ESP") + 0x10, struct.pack("<f", m.line() + 1.0))
                        forced.append(1)
                m.uc.hook_add(unicorn.UC_HOOK_CODE, force, begin=0x10A670, end=0x10A670)
                tries, stopped = 0, []
                for _trial in range(300):
                    before = len(forced)
                    (_c, line, st), = self._kickoff_trials(m, 1)
                    if len(forced) > before:            # a return (touchbacks are not)
                        if st == 6 or line in (2.0, 15.0):  # the try: a PAT, or two from the 2
                            tries += 1
                        else:
                            stopped.append(line)
                if revision == "r2" or rules == "off":
                    self.assertEqual(stopped, [])
                    self.assertGreater(tries, 200)
                    if revision == 3:
                        self.assertEqual((m.get(self.KR + so.S_KR_TD_KEPT), m.get(self.KR + so.S_KR_TD_STOPPED)), (0, 0))
                    continue
                kept, gone = m.get(self.KR + so.S_KR_TD_KEPT), m.get(self.KR + so.S_KR_TD_STOPPED)
                n = kept + gone                     # (a step can run a second kickoff and return after the try)
                self.assertLessEqual(abs(kept - tries) + abs(gone - len(stopped)), 4, (kept, tries, gone, len(stopped)))
                self.assertGreater(n, 150)
                self.assertLess(abs(kept / n - so.KR_TD_KEEP), 4 * (so.KR_TD_KEEP * (1 - so.KR_TD_KEEP) / n) ** 0.5,
                                (kept, n))
                # the commit credits whole yards (0.5 rounding), so the start is within half a yard of 50 + 30 x u
                self.assertTrue(all(19.5 <= line <= 50.5 for line in stopped), sorted(stopped)[:3] + sorted(stopped)[-3:])

    def test_the_pat_is_kicked_from_the_15(self):
        """A forced try (week 2's block state, club 11's touchdown; week 6's state goes for two): revision 2 on this
        executable spots the PAT at the 2; revision 3 at the 15, and the kick routine's rating-adjusted yards are the
        same kick's + 13 - PAT_TERM / 0.015 (the PAT term); with the kick rules off, at the 2 again with revision 2's
        yards."""
        import unicorn
        seen = {}
        for revision, rules in (("r2", "dynamic"), (3, "dynamic"), (3, "off")):
            m = self._machine("block-76003-2026-w2.b81mem.gz", revision, rules=rules)
            rows = []

            def prob(uc, a, sz, _, m=m, rows=rows):
                if m.get(so.SIM_KIND):
                    rows.append((round(m.line(), 2), struct.unpack("<f", bytes(m.uc.mem_read(m.reg("ESP") + 0x28, 4)))[0]))
            m.uc.hook_add(unicorn.UC_HOOK_CODE, prob, begin=0x109BEE, end=0x109BEE)
            for va, v in ((so.SIM_STATE, 2), (0xA971B4, 10), (so.SIM_KIND, 4), (so.SIM_PERIOD_INDEX, 1)):
                m.uc.mem_write(va, struct.pack("<I", v))
            m.uc.mem_write(so.SIM_CLOCK_FRACTION, struct.pack("<f", 0.5))
            m.uc.mem_write(so.SIM_LINE_TO_GOAL, struct.pack("<f", 0.0))     # the touchdown: in the end zone
            for _ in range(3):
                m.call(0x10B250, budget=400_000_000)
                if rows:
                    break
            seen[(revision, rules)] = rows[0]
        self.assertEqual(seen[("r2", "dynamic")][0], 2.0)
        self.assertEqual(seen[(3, "dynamic")][0], 15.0)
        self.assertAlmostEqual(seen[(3, "dynamic")][1] - seen[("r2", "dynamic")][1], 13 - so.PAT_TERM / so.STOCK_SLOPE,
                               places=3)
        self.assertEqual(seen[(3, "off")], seen[("r2", "dynamic")])


class KickRulesConstants(unittest.TestCase):
    def test_the_2025_counts(self):
        k = so.KICKOFFS_2025
        self.assertEqual(sum(k.values()), 2830)
        self.assertAlmostEqual(so.AIM_LANDING_ZONE, (2830 - k["touchback_35"] - k["end_zone_returned"]) / 2830)
        self.assertAlmostEqual(so.TOUCHBACK_CHOICE, k["touchback_35"] / (k["touchback_35"] + k["end_zone_returned"]))
        self.assertAlmostEqual(so.ROLL_INTO_END_ZONE + so.SHORT_OR_OUT, (k["touchback_20"] + k["the_40"]) / 2031)
        for knots in (so.END_ZONE_LANDING, so.FIELD_LANDING):
            self.assertEqual((knots[0][0], knots[-1][0]), (0.0, 1.0))
        for knots in (so.END_ZONE_LANDING, so.FIELD_LANDING, so.START_MAP):
            self.assertTrue(all(a[0] < b[0] and a[1] <= b[1] for a, b in zip(knots, knots[1:])))

    def test_the_return_touchdown_keep_chance(self):
        """KR_TD_KEEP is the NFL 2025 kickoff-return touchdown share over revision 2's (lane pilot B0)."""
        nfl = so.KR_TDS_2025[0] / so.KR_TDS_2025[1]
        sim = so.KR_TDS_B0[0] / so.KR_TDS_B0[1]
        self.assertAlmostEqual(so.KR_TD_KEEP, nfl / sim, places=2)
        self.assertEqual((so.KR_STOP_LOW, so.KR_STOP_SPAN), (50.0, 30.0))

    def test_the_kick_rules_float_layout(self):
        """The gate and the spots read nfl2k5_kick_rules' own layout and the dynamic kickoff's launch hook."""
        from mod_editor.core import nfl2k5_dynamic_kickoff as dk
        from mod_editor.core import nfl2k5_kick_rules as kr
        self.assertEqual((so.KR_TOUCHBACK_SITE, so.KR_FLOAT_KICKOFF, so.KR_FLOAT_TOUCHBACK, so.KR_FLOAT_PAT),
                         (kr.TOUCHBACK_SITE_VA, kr.FLOAT_KICKOFF_POS, kr.FLOAT_TOUCHBACK, kr.FLOAT_PAT_KICK))
        self.assertEqual(kr.RETAIL_FMUL_TOUCHBACK[0], 0xD8)
        self.assertEqual((so.DK_LAUNCH_SITE, dk.HOOKS["launch"][1][0]), (dk.HOOKS["launch"][0], 0x83))


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the page")
class PatSpot(unittest.TestCase):
    def test_the_kick_rules_put_a_pat_kick_at_their_line_and_leave_a_two_point_try(self):
        from mod_editor.core import nfl2k5_kick_rules as kr
        for installed in (False, True):
            for margin, period, fraction, go in ((0, 0, 0.9, False), (-2, 2, 0.5, True)):
                m = _Machine(so.code_for(PAGE_VA))
                if installed:
                    m.put(so.KR_TOUCHBACK_SITE, b"\xe8")
                    m.put(so.KR_FLOATS, kr.float_bytes())
                m.f(so.SIM_LINE_TO_GOAL, 2.0)
                m.f(0xA97300, 20.0 + margin)
                m.f(0xA97304, 20.0)
                m.u32(so.SIM_OFFENSE, so.HOME_SIDE)
                m.u32(so.SIM_DEFENSE, so.AWAY_SIDE)
                m.u32(so.SIM_PERIOD_INDEX, period)
                m.f(so.SIM_CLOCK_FRACTION, fraction)
                m.reg("ESP", STACK - 4)
                m.u32(STACK - 4, RETURN)
                self.assertEqual(m.run(PAGE_VA + so.labels()["try"], [RETURN]), RETURN)
                self.assertEqual(bool(m.reg("EAX")), go)
                self.assertEqual(m.get_f(so.SIM_LINE_TO_GOAL), 15.0 if installed and not go else 2.0,
                                 (installed, margin))


def _built_xbe():
    for name in ("NFL2K5_B81_SIM_OUTCOMES_XBE", "B81_HISTORY_POOL_FULL_XBE"):
        value = os.environ.get(name)
        if value and Path(value).is_file():
            return Path(value)
    return None


BUILT = _built_xbe()
RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XBE", "")) if os.environ.get("NFL2K5_RETAIL_XBE") else None


class PageShape(unittest.TestCase):
    def test_page_and_sites(self):
        page = so.code_for(PAGE_VA)
        self.assertEqual(len(page), so.CODE_SIZE)
        self.assertEqual(page[so.DATA_OFF:so.DATA_OFF + 8], so.MARK)
        self.assertEqual(page[so.DATA_OFF + so.D_THRESHOLDS:so.DATA_OFF + so.D_THRESHOLDS + 33],
                         so.two_point_thresholds())
        for label, va, retail, after in so.sites(PAGE_VA):
            self.assertEqual(len(retail), len(after), label)

    def test_beta_81s_page_differs_in_the_fitted_chances_only(self):
        new, old = so.code_for(PAGE_VA), so.PREVIOUS_CHANCES["beta 81"]
        page = so._with_chances(new, *old)
        keep, ext = so.labels()["td_keep"], so.labels()["ext_k"]
        self.assertEqual({i for i, (a, b) in enumerate(zip(new, page)) if a != b}
                         - {*range(keep, keep + 10), *range(ext, ext + 8)}, set())
        self.assertEqual(struct.unpack_from("<5H", page, keep), (65535, 63241, 65535, 65535, 44039))    # as shipped
        self.assertEqual(page[ext:ext + 12], struct.pack("<3f", 0.16, 14.0 / 0.16, 10.0))
        self.assertIsNone(so._installed_levers(page))
        self.assertEqual(so._older_chances(page), so._installed_levers(new))
        self.assertIsNone(so._older_chances(so._with_chances(new, old[0], 0.15)))

    def test_the_chances_are_the_fitted_ones(self):
        self.assertEqual((so.THIRD_DOWN_KEEP, so.GOAL_LINE_KEEP, so.EXT_CHANCE),
                         ((1.0, 0.84, 0.94, 1.0, 0.61), (0.57, 0.53, 0.45, 0.42), 0.133))

    def test_allocator_places_the_fixed_page(self):
        from mod_editor.core import nfl2k5_xbe_space as space
        self.assertEqual(space.SIM_OUTCOMES_VA, so.PLACEHOLDER_VA)
        rows = space._scale_allocations(list(space._requests([space.SIM_OUTCOMES_REQUEST])))
        self.assertEqual([r["va"] for r in rows if r["owner"] == so.OWNER], [space.SIM_OUTCOMES_VA])
        # any other pool owner steps over the page
        self.assertEqual(space._sim_outcomes_at("other", space.SIM_OUTCOMES_VA - space.POOL_VA - 16, 64, 16),
                         space.SIM_OUTCOMES_VA - space.POOL_VA + space.SIM_OUTCOMES_SIZE)

    @unittest.skipUnless(RETAIL and RETAIL.is_file(), "the retail default.xbe is not available")
    def test_sites_are_retail_bytes(self):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(RETAIL.read_bytes())
        for label, va, retail, _after in so.sites(PAGE_VA):
            self.assertEqual(image.read(va, len(retail)), retail, label)
        self.assertEqual(image.read(so.TRY_SITE, len(RETAIL_TRY)), RETAIL_TRY)
        self.assertEqual(so.status(RETAIL.read_bytes()), "retail")


@unittest.skipUnless(BUILT, "no built beta 81 standard default.xbe in the environment")
class BuiltExecutable(unittest.TestCase):
    def setUp(self):
        self.base = BUILT.read_bytes()

    def test_install_moves_nothing_and_keeps_the_other_simulator_owners(self):
        from mod_editor.core import nfl2k5_overtime as overtime
        from mod_editor.core import nfl2k5_sim_qb_injuries as qb
        from mod_editor.core import nfl2k5_sim_realism as realism
        from mod_editor.core import nfl2k5_sim_scoring as scoring
        from mod_editor.core import nfl2k5_xbe_space as space
        self.assertEqual(so.status(self.base), "retail")
        new, receipt = so.apply(self.base)
        self.assertEqual(so.status(new), "applied")
        self.assertEqual(receipt["page_va"], hex(space.SIM_OUTCOMES_VA))
        before = space.layout(self.base)["allocations"]
        self.assertTrue(all(row in space.layout(new)["allocations"] for row in before), "an allocation moved")
        for module in (overtime, realism, scoring):
            self.assertEqual(module.status(new), module.status(self.base), module.__name__)
        self.assertEqual(qb.read_settings(new), qb.read_settings(self.base))
        self.assertEqual(so.apply(new)[1]["already_applied"], True)
        settings = so.read_settings(new)
        self.assertEqual((settings["home_edge"], settings["form_sigma"]), (so.HOME_EDGE, so.FORM_SIGMA))

    def test_the_run_handler_still_calls_the_commit_directly(self):
        """Review S2: the goal-line filter recognises a run by the return address of 0x107D0D's call. With season realism
        (and every other simulator owner) installed, that call must still be a direct call of 0x106480: a later owner
        that wrapped it would turn the filter off without any other test failing."""
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        from mod_editor.core import nfl2k5_sim_realism as realism
        new, _ = so.apply(realism.apply(self.base)[0])          # the Studio's order: season realism, then the page
        self.assertEqual((realism.status(new), so.status(new)), ("applied", "applied"))
        for payload in (self.base, new):
            call = XbeImage(payload).read(so.RUN_COMMIT_CALL, 5)
            self.assertEqual(call[0], 0xE8)
            self.assertEqual(so.RUN_COMMIT_CALL + 5 + struct.unpack("<i", call[1:])[0], so.COMMIT_SITE)
        self.assertEqual(so.RUN_COMMIT_CALL + 5, so.GOAL_LINE_RUN_RETURNS[0])

    def test_levers_reset_in_place_and_retail_restores_the_sites(self):
        new, _ = so.apply(self.base)
        other, receipt = so.apply(new, home_edge=0.03, form_sigma=0.1)
        self.assertEqual(so.read_settings(other)["home_edge"], 0.03)
        self.assertEqual(len(other), len(new))
        back, _ = so.remove(other)
        self.assertEqual(so.status(back), "retail")
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(back)
        for label, va, retail, _after in so.sites(so.PLACEHOLDER_VA):
            self.assertEqual(image.read(va, len(retail)), retail, label)
        again, _ = so.apply(back)
        self.assertEqual(again, new, "re-applying after Retail gives the same executable")

    def _same_retail(self, back, from_fresh):
        """b81 stream-yards (revision 5): Retail from an earlier revision and Retail from a fresh install restore the same
        sites and the same empty page; the fresh install's Retail also keeps its state page's empty reservation (an
        earlier revision never had one), so the two executables differ only by that row."""
        from mod_editor.core import nfl2k5_xbe_space as space
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        rows = lambda x: [r for r in space.layout(x)["allocations"] if r["owner"] != so.STATE_OWNER]
        self.assertEqual(rows(back), rows(from_fresh))
        a, b = XbeImage(back), XbeImage(from_fresh)
        self.assertEqual(a.read(so.PLACEHOLDER_VA, so.CODE_SIZE), b.read(so.PLACEHOLDER_VA, so.CODE_SIZE))
        for _label, va, retail, _after in so.sites(so.PLACEHOLDER_VA):
            self.assertEqual((a.read(va, len(retail)), b.read(va, len(retail))), (retail, retail), hex(va))
        self.assertEqual(b.read(so.STATE_VA, 0x1000), bytes(0x1000)) if b.section(so.STATE_VA, 1) else None

    def test_revision_1_reads_previous_and_upgrades_in_place(self):
        """A page and sites revision 1 wrote read "previous"; apply() upgrades them to the bytes a fresh install writes
        (the levers kept as asked), and Retail from revision 1 restores every site and empties the page."""
        from mod_editor.core import nfl2k5_sim_outcomes_b81_r1 as r1
        for levers in ({}, {"home_edge": 0.03, "form_sigma": 0.1}):
            with self.subTest(levers=levers):
                old, _ = r1.apply(self.base, **levers)
                self.assertEqual((r1.status(old), so.status(old)), ("applied", "previous"))
                self.assertEqual(so.read_settings(old)["revision"], 1)
                up, receipt = so.apply(old, **levers)
                fresh, _ = so.apply(self.base, **levers)
                self.assertEqual(up, fresh, "the upgrade is the fresh install")
                self.assertEqual((receipt["from"], receipt["upgraded_from"]), ("previous", "revision 1"))
                self.assertEqual(so.read_settings(up)["revision"], 5)
                back, _ = so.remove(old)
                self._same_retail(back, so.remove(fresh)[0])
                self.assertEqual(so.status(back), "retail")

    def test_revision_3_reads_previous_and_upgrades_in_place(self):
        """Revision 4 (scoring2): a page and sites revision 3 wrote read "previous"; apply() rewrites the page and re-points
        revision 3's jumps into it (the packed page moved their targets) to what a fresh install writes, levers kept;
        Retail from revision 3 restores all."""
        from mod_editor.core import nfl2k5_sim_outcomes_b81_r3 as r3
        for levers in ({}, {"home_edge": 0.03, "form_sigma": 0.1}):
            with self.subTest(levers=levers):
                old, _ = r3.apply(self.base, **levers)
                self.assertEqual((r3.status(old), so.status(old), so.read_settings(old)["revision"]),
                                 ("applied", "previous", 3))
                up, receipt = so.apply(old, **levers)
                fresh, _ = so.apply(self.base, **levers)
                self.assertEqual(up, fresh, "the upgrade is the fresh install")
                self.assertEqual((receipt["from"], receipt["upgraded_from"], so.read_settings(up)["revision"]),
                                 ("previous", "revision 3", 5))
                self.assertEqual(r3.status(up), "foreign", "revision 3 does not read revision 4 as its own")
                back, _ = so.remove(old)
                self._same_retail(back, so.remove(fresh)[0])
                self.assertEqual(so.status(back), "retail")

    def test_beta_81s_chances_read_previous_and_upgrade_in_place(self):
        """The page beta 81 shipped (revision 5, its own third-down and goal-line chances) reads "previous", apply() gives
        what a fresh install writes, and Retail takes it off like any other."""
        keep, extension = so.PREVIOUS_CHANCES["beta 81"]
        for levers in ({}, {"home_edge": 0.03, "form_sigma": 0.1}):
            with self.subTest(levers=levers):
                with mock.patch.multiple(so, THIRD_DOWN_KEEP=keep, EXT_CHANCE=extension):
                    old, _ = so.apply(self.base, goal_line=(0.69, 0.59, 0.54, 0.55), **levers)
                    self.assertEqual(so.status(old), "applied")
                self.assertEqual((so.status(old), so.read_settings(old)["revision"]), ("previous", 5))
                up, receipt = so.apply(old, **levers)
                fresh, _ = so.apply(self.base, **levers)
                self.assertEqual(up, fresh, "the upgrade is the fresh install")
                self.assertEqual((receipt["from"], receipt["upgraded_from"]), ("previous", "revision 5"))
                self.assertEqual(so.status(up), "applied")
                back, _ = so.remove(old)
                self._same_retail(back, so.remove(fresh)[0])
                self.assertEqual(so.status(back), "retail")

    def test_a_revision_1_page_with_a_changed_new_site_is_foreign(self):
        from mod_editor.core import nfl2k5_sim_outcomes_b81_r1 as r1
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        old, _ = r1.apply(self.base)
        buf = bytearray(old)
        off = XbeImage(old).offset(so.BLOCK_SITE, 1)
        buf[off] ^= 0xFF
        self.assertEqual(so.status(bytes(buf)), "foreign")
        with self.assertRaises(so.SimOutcomesError):
            so.apply(bytes(buf))

    def test_foreign_page_is_refused(self):
        new, _ = so.apply(self.base)
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        buf = bytearray(new)
        off = XbeImage(new).offset(so.PLACEHOLDER_VA + 0x10, 1)
        buf[off] ^= 0xFF
        self.assertEqual(so.status(bytes(buf)), "foreign")


if __name__ == "__main__":
    unittest.main()
