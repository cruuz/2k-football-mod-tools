"""Beta 81 scoring2 (simulated scoring revision 2): execute the new fourth-down, completion, goal-line and long-run code
and the code it replaces on synthetic state.

Each test runs the shipped bytes and asserts the new behaviour against a Python reference of the rule, and runs the
revision 1 (or retail) bytes on the same state to show they behave differently, so the tests fail on the old code.
Fourth-down states also run with the stack at 0xD0xxxxxx (the console's stack range). No game files are needed except
in the dead-code proof, which reads the private retail executable (skipped without it).
"""
from __future__ import annotations

import math
import struct
import unittest

from mod_editor.core import nfl2k5_sim_scoring as scoring
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC

PAGE = 0x1000
STOPS = {"go": scoring.GO_PLAY, "ramp": scoring.RAMP_VA, "resume": scoring.FOURTH_RESUME}
U_WORD = 0x00A97300        # the uniform draw the stub of 0x48B90 returns
P_WORD = 0x00A97304        # the chance the stub of 0x102030 last received
RATING_WORD = 0x00A97308   # the receiver trait the stub of 0x246A80 returns


def f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


HOME_SIDE, AWAY_SIDE = 0x00A96B68, 0x00A96E80
# the breakaway chance the block pushes for the test receiver (trait 0.75) x BREAKAWAY_CHANCE_SCALE (b81 scoring2: 0.05)
TRAIT_CHANCE = struct.unpack("<f", struct.pack("<f", struct.unpack("<f", struct.pack("<f", 0.75))[0] * struct.unpack("<f", struct.pack("<f", scoring.BREAKAWAY_CHANCE_SCALE))[0]))[0]


class _Machine:
    def __init__(self, stack, outcomes=True, **levers):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
        from unicorn import x86_const as x
        self.x = x
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.mapped = set()
        self.stack = stack
        self.map(stack - 0x4000, 0x8000)
        self.map(0x00A97000, 0x1000)
        for name, va, _, enabled in scoring.edits(**levers):
            self.put(va, enabled)
        # b81 scoring2: the simulated outcomes page (revision 4 carries the red-zone completion model the completion
        # block's gate enters). outcomes=False leaves 0x1534000 genuinely unmapped and 0x106480 at its retail byte
        # (matching an executable with sim_scoring installed without sim_outcomes); outcomes="empty" maps an empty
        # page with the commit hook present (matching an older r1-r3 outcomes page without "UT4\0").
        from mod_editor.core import nfl2k5_sim_outcomes as outcomes_page
        commit_hook = dict((name, after) for name, _, _, after in outcomes_page.sites(outcomes_page.PLACEHOLDER_VA))["commit_entry"]
        if outcomes is True:
            self.put(outcomes_page.COMMIT_SITE, commit_hook)
            self.put(outcomes_page.PLACEHOLDER_VA, outcomes_page.code_for(outcomes_page.PLACEHOLDER_VA))
        elif outcomes == "empty":
            self.put(outcomes_page.COMMIT_SITE, commit_hook)
            self.put(outcomes_page.PLACEHOLDER_VA, b"\xcc" * outcomes_page.CODE_SIZE)
        else:
            self.put(outcomes_page.COMMIT_SITE, outcomes_page.COMMIT_RETAIL)
        if outcomes:
            # b81 stream-yards (revision 5): the page's state lives on its own data page, zero on the disc
            self.put(outcomes_page.STATE_VA, bytes(0x1000))
        self.u32(scoring.OFFENSE, HOME_SIDE)
        self.u32(scoring.DEFENSE, AWAY_SIDE)
        self.f(HOME_SIDE + 0xAC, 0.70)
        self.f(AWAY_SIDE + 0xAC, 0.70)
        # leaves: 0x48B90 uniform (st0 = [U_WORD]; ret), 0x102030 chance (eax = [U_WORD] < p; ret 4), 0x246A80 rating
        self.put(scoring.FN_UNIFORM, b"\xd9\x05" + struct.pack("<I", U_WORD) + b"\xc3")
        self.put(scoring.FN_CHANCE, b"\x8b\x44\x24\x04\xa3" + struct.pack("<I", P_WORD) + b"\xd9\x05"
                 + struct.pack("<I", U_WORD) + bytes.fromhex("d85c2404dfe0f6c4057a08b801000000c2040033c0c20400"))
        self.put(scoring.FN_RATING, b"\xd9\x05" + struct.pack("<I", RATING_WORD) + b"\xc2\x04\x00")
        for at, value in ((scoring.BREAKAWAY_SCALE, 0.10), (scoring.ONE, 1.0), (scoring.TWENTY, 20.0),
                          (0x004E41A8, 10.0), (0x004E4180, 0.0), (0x004E41A0, 0.01)):
            self.f(at, value)
        self.uc.reg_write(x.UC_X86_REG_ESP, stack)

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
        for at in stops:
            self.map(at, 1)
        hooks = [self.uc.hook_add(UC_HOOK_CODE, stop, begin=at, end=at) for at in stops]
        self.uc.emu_start(start, 0xFFFFFFFF, count=5000)
        for hook in hooks:
            self.uc.hook_del(hook)
        assert landed, "the code did not reach any stop address"
        return landed[0]


def go_reference(to_go, line, quarter, clock, diff, u):
    """The fourth-down rule in Python: None (no go), 'run' or 'pass'."""
    bucket = scoring.GO_TO_GO[min(10, int(to_go))]
    zone = scoring.GO_ZONE[int(line) // 10]
    base = round(scoring.GO_BASE[bucket][zone] * 255)
    group = 0 if quarter < 3 else 2 if quarter > 3 else 1 if clock > f32(scoring.LATE) else 2
    lead, trail = scoring.GO_GROUPS[group]
    state = group * 3 + (0 if diff >= lead else 1 if diff > trail else 2)
    m, d = scoring.GO_STATE[state]
    p = min(1.0, base * round(m * 256) / (255 * 256))
    p = p + (1 - p) * round(d * 32767) / 32767
    if quarter > 3 and diff < 0:
        p = 1.0                          # SC5c: trailing in overtime, a punt would end the game: always go
    if not u < p:
        return None
    return "run" if u < p * round(scoring.GO_RUN[bucket] * 32767) / 32767 else "pass"


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the scoring code")
class FourthDown(unittest.TestCase):
    def decide(self, to_go, line, quarter, clock, diff, u, *, stack=0x00200000, retail=False, mode=3):
        m = _Machine(stack)
        if retail:
            m.put(scoring.FOURTH_VA, scoring.RETAIL_FOURTH)
        esp = stack - 0x100
        m.reg("ESP", esp)
        m.u32(esp + 0x18, diff)
        m.f(esp + 0x10, 12.5)
        m.f(scoring.TO_GO, to_go)
        m.f(scoring.LINE_TO_GOAL, line)
        m.f(scoring.CLOCK, clock)
        m.f(U_WORD, u)
        for name, value in (("EBX", 3), ("EBP", quarter), ("ECX", mode), ("ESI", HOME_SIDE), ("EDI", 0x77)):
            m.reg(name, value)
        landed = m.run(scoring.FOURTH_VA, tuple(STOPS.values()))
        self.assertEqual(m.reg("ESP"), esp)                           # the stack is as the selector left it
        self.assertEqual((m.reg("EBX"), m.reg("EBP")), (3, quarter))
        if landed == scoring.GO_PLAY:
            self.assertEqual(m.reg("ESI"), HOME_SIDE)
            draw = m.get_f(esp + 0x10)
            self.assertIn(draw, (f32(1e9), f32(-1e9)))
            return "run" if draw > 0 else "pass"
        self.assertEqual(m.reg("ECX"), mode)                          # the play-call mode survives for retail
        self.assertEqual(m.get_f(esp + 0x10), 12.5)
        self.assertEqual(landed, scoring.RAMP_VA if quarter < 3 else scoring.FOURTH_RESUME)
        return None

    def test_every_state_follows_the_rule_and_the_retail_branch_never_goes(self):
        grid = [(to_go, line, quarter, clock, diff)
                for to_go in (0.4, 1.0, 1.9, 2.5, 3.2, 4.0, 5.9, 7.0, 10.0, 17.0)
                for line in (1.0, 4.5, 12.0, 25.0, 34.0, 45.0, 55.0, 68.0, 75.0, 88.0, 99.5)
                for quarter, clock, diff in ((0, 0.5, 0), (1, 0.9, -10), (2, 0.1, 12), (3, 0.8, 3), (3, 0.8, -4),
                                              (3, 0.4, -14), (3, 0.2, 7), (3, 0.3, 0), (3, 0.05, -2), (4, 0.5, -3))]
        draws = (0.001, 0.2, 0.55, 0.97)
        gone = 0
        for to_go, line, quarter, clock, diff in grid[::3]:
            for u in draws:
                want = go_reference(to_go, line, quarter, clock, diff, u)
                with self.subTest(state=(to_go, line, quarter, clock, diff, u)):
                    self.assertEqual(self.decide(to_go, line, quarter, clock, diff, u), want)
                    gone += want is not None
        self.assertGreater(gone, 50)
        for to_go, line, quarter in ((1.0, 45.0, 1), (1.0, 3.0, 0), (2.0, 38.0, 2)):
            with self.subTest(retail=(to_go, line, quarter)):
                self.assertEqual(go_reference(to_go, line, quarter, 0.5, 0, 0.001), "run")
                self.assertIsNone(self.decide(to_go, line, quarter, 0.5, 0, 0.001, retail=True))

    def test_the_console_stack_range_gives_the_same_decisions(self):
        for args in ((1.0, 45.0, 1, 0.5, 0, 0.1), (3.0, 38.0, 2, 0.5, -10, 0.3), (8.0, 70.0, 3, 0.1, -20, 0.2),
                     (1.0, 60.0, 3, 0.9, 5, 0.95), (12.0, 30.0, 4, 0.5, -3, 0.0)):
            with self.subTest(args=args):
                self.assertEqual(self.decide(*args, stack=0xD0040000), self.decide(*args))

    def test_overtime_uses_the_late_states_and_long_deep_fourth_downs_never_go(self):
        # SC5c (b81 scoring2, failing first: the late trailing state went 30-40% from deep): a club that trails in
        # overtime always goes for it (its punt would end the game, and retail's did, on a punt the merge never credits);
        # a tied or leading one uses the late states (retail always kicked or punted)
        for to_go, line in ((8.0, 70.0), (15.0, 85.0), (1.0, 40.0)):
            with self.subTest(to_go=to_go, line=line):
                self.assertEqual(sum(self.decide(to_go, line, 4, 0.5, -3, (k + 0.5) / 40) is not None for k in range(40)), 40)
        trail = sum(self.decide(8.0, 70.0, 4, 0.5, -3, (k + 0.5) / 40) is not None for k in range(40))
        tied = sum(self.decide(8.0, 70.0, 4, 0.5, 0, (k + 0.5) / 40) is not None for k in range(40))
        self.assertGreater(trail, tied)
        self.assertIsNone(self.decide(8.0, 70.0, 4, 0.5, -3, 0.0, retail=True))
        self.assertIsNone(self.decide(25.0, 99.0, 1, 0.5, 0, 0.0, mode=4))       # 4th and long deep: never

    def test_short_yardage_attempts_are_mostly_runs_and_long_ones_passes(self):
        runs = sum(self.decide(1.0, 45.0, 1, 0.5, 0, (k + 0.5) / 60) == "run" for k in range(60))
        passes = sum(self.decide(2.0, 45.0, 1, 0.5, 0, (k + 0.5) / 60) == "pass" for k in range(60))
        self.assertGreater(runs, 30)
        self.assertGreater(passes, 30)


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the scoring code")
class Completion(unittest.TestCase):
    END = scoring.BREAKAWAY_VA + scoring.BREAKAWAY_SIZE    # 0x10949F

    def complete(self, gain, line, u, *, positive=1.0, trait=0.75, code=None, overall=(0.70, 0.70), outcomes=True,
                 stack=0x00200000, **levers):
        m = _Machine(stack, outcomes=outcomes, **levers)
        m.f(HOME_SIDE + 0xAC, overall[0])
        m.f(AWAY_SIDE + 0xAC, overall[1])
        if code is not None:
            m.put(scoring.BREAKAWAY_VA, code)
        m.f(RATING_WORD, trait)
        m.f(U_WORD, u)
        m.f(P_WORD, -1.0)
        m.f(scoring.LINE_TO_GOAL, line)
        esp = stack - 0x100
        m.reg("ESP", esp)
        m.f(esp + 0x10, gain)
        m.f(esp + 0x18, positive)
        m.reg("ESI", 0x00300000)
        self.assertEqual(m.run(scoring.BREAKAWAY_VA, (self.END,)), self.END)
        self.assertEqual(m.reg("ESP"), esp)
        return m.get_f(esp + 0x10), m.get_f(P_WORD)

    def test_red_zone_completions_follow_the_nfl_by_distance_through_the_outcomes_page(self):
        """b81 scoring2 (coordinator ruling Mon 11/30): every completion snapped inside the 20, whatever its catch (short,
        reaching the line, or not positive), takes the NFL 2025 touchdown rate per completion for its distance band
        (1-5, 6-10, 11-20) from the simulated outcomes page (revision 4): a touchdown commits line + 20 (credited as the
        distance), otherwise u x (line - 0.5), which the commit's rounding credits short of the line. Failing first on
        the earlier block: 11-20 drew RED_ZONE_CHANCE only for short catches and 1-10 the receiver trait."""
        from mod_editor.core import nfl2k5_sim_outcomes as outcomes_page
        for line, band in ((1.0, 0), (5.5, 0), (5.6, 1), (10.5, 1), (10.6, 2), (14.0, 2), (20.0, 2)):
            p = f32(outcomes_page.RZ_TD_PER_COMPLETION[band])
            for gain, positive in ((4.0, 1.0), (line + 3.0, 1.0), (-2.0, 0.0)):
                with self.subTest(line=line, gain=gain):
                    self.assertEqual(self.complete(gain, line, p - 0.01), (f32(line + 20.0), p))
                    got, chance = self.complete(gain, line, p + 0.01, positive=positive)
                    self.assertEqual(chance, p)
                    self.assertAlmostEqual(got, f32(f32(line - 0.5) * f32(p + 0.01)), places=4)
                    self.assertLess(math.floor(got + 0.5), line)              # credited short of the line
        # outside the 20 the page answers nothing and the block goes on (a stopped breakaway here)
        self.assertEqual(self.complete(9.0, 60.0, 0.03), (f32(60.0 - scoring.REVISION_2_STOP_AT), TRAIT_CHANCE))

    def test_without_the_revision_4_page_the_block_goes_on_as_before(self):
        # an unmapped outcomes page (0x106480 retail, 0x1534000 absent) AND an older outcomes page (0x106480 hooked,
        # page mapped without "UT4\0"): both rz_gate (inside the 20) and catch_gate (outside the 20) must return
        # cleanly without faulting on 0x1534EC4, on both the Unicorn stack and the 0xD0 console stack.
        for outcomes in (False, "empty"):
            for stack in (0x00200000, 0xD0040000):
                with self.subTest(outcomes=outcomes, stack=hex(stack)):
                    got, chance = self.complete(4.0, 14.0, 0.5, outcomes=outcomes, stack=stack)
                    self.assertEqual((got, chance), (f32(4.0), TRAIT_CHANCE))
                    got2, chance2 = self.complete(6.0, 60.0, 0.15, outcomes=outcomes, stack=stack)
                    self.assertEqual((got2, chance2), (f32(6.0), TRAIT_CHANCE))

    def test_breakaways_use_the_receiver_trait_score_inside_the_threshold_and_stop_beyond_it(self):
        stop, at = scoring.BREAKAWAY_STOP_BEYOND, scoring.REVISION_2_STOP_AT
        cases = ((9.0, 32.0, f32(33.0)), (9.0, stop, f32(stop + 1.0)),          # (inside the 20: the page's model)
                 (9.0, stop + 0.5, f32(stop + 0.5 - at)), (9.0, 75.0, f32(75.0 - at)))
        for gain, line, want in cases:              # (the page's catch extension is off here: outcomes=False)
            with self.subTest(line=line):
                self.assertEqual(self.complete(gain, line, 0.03, outcomes=False), (want, TRAIT_CHANCE))
                self.assertEqual(self.complete(gain, line, 0.05, outcomes=False), (f32(gain), TRAIT_CHANCE))
        # revision 1 scored from up to 68 yards
        self.assertEqual(self.complete(9.0, 60.0, 0.07, code=scoring.breakaway_bytes(68.0), outcomes=False)[0], f32(61.0))   # (revision 1: 0.10)
        self.assertEqual(self.complete(9.0, 60.0, 0.03)[0], f32(60.0 - scoring.REVISION_2_STOP_AT))

    def test_a_stopped_breakaway_ends_at_the_30_read_from_the_code_windows(self):
        # b81 scoring2: the stop is a constant in the code windows (no retail 30.0 is a referenced constant). Pilots c3-c5
        # stopped at the 15, which put 0.8 drives a club-game inside the 20 (red-zone passes 3.6 a club-game vs the NFL's
        # 2.67) and made 4% of completions 40+ yards (NFL 2%); at the 30 (with the page's catch extension) 2.2% offline.
        self.assertEqual(scoring.REVISION_2_STOP_AT, 30.0)
        labels = scoring._program({})[1]
        code = dict((name, enabled) for name, _, _, enabled in scoring.edits())["simulated breakaway stop"]
        self.assertIn(b"\xd8\x25" + struct.pack("<I", labels["k_stop_at"]), code)       # fsub dword [k_stop_at]
        windows = dict((va, enabled) for name, va, _, enabled in scoring.edits() if name.startswith("simulated scoring window"))
        base = max(va for va in windows if va <= labels["k_stop_at"])
        self.assertEqual(windows[base][labels["k_stop_at"] - base:labels["k_stop_at"] - base + 4], struct.pack("<f", 30.0))
        self.assertEqual(self.complete(9.0, 60.0, 0.03)[0], f32(30.0))
        self.assertEqual(self.complete(9.0, 75.0, 0.03)[0], f32(45.0))
        for stop_at in (0.5, 40.5, 48.0):
            with self.subTest(stop_at=stop_at), self.assertRaises(scoring.SimScoringError):
                scoring.completion_bytes(48.0, stop_at)

    def test_kept_catches_outside_the_20_get_the_pages_catch_extension(self):
        """The coordinator's (3) (b81 scoring2): a catch the block keeps (its breakaway roll fails) gains E = EXT_MIN + u x
        EXT_SPAN / EXT_CHANCE more yards when u < EXT_CHANCE, unless that would reach the goal line; then the matchup scale. Failing first:
        the earlier block called the matchup scale directly. (The test machine's draws all read one word, u.)"""
        from mod_editor.core import nfl2k5_sim_outcomes as outcomes_page
        p, lo, span = outcomes_page.EXT_CHANCE, outcomes_page.EXT_MIN, outcomes_page.EXT_SPAN
        for u in (0.08, 0.15):                       # the roll (trait x scale) fails; the extension draws u < EXT_CHANCE
            want = f32(f32(f32(f32(u) * f32(span / p)) + f32(lo)) + f32(6.0))
            with self.subTest(u=u):
                self.assertAlmostEqual(self.complete(6.0, 60.0, u)[0], want, places=4)
                self.assertEqual(self.complete(6.0, 60.0, u, outcomes=False)[0], f32(6.0))
        self.assertEqual(self.complete(6.0, 60.0, 0.5)[0], f32(6.0))              # no extension (u >= EXT_CHANCE)
        self.assertEqual(self.complete(6.0, 22.0, 0.15)[0], f32(6.0))             # 6 + 23.1 would reach: none
        self.assertEqual(self.complete(6.0, 60.0, 0.03)[0], f32(30.0))            # a breakaway: stopped at the 30

    def test_eligibility_is_unchanged(self):
        # (outside the 20: inside it every completion goes to the outcomes page's red-zone model)
        for gain, line, positive in ((34.0, 34.0, 1.0), (50.0, 32.0, 1.0), (5.0, 35.0, 0.0), (5.0, 35.0, -1.0),
                                     (-2.0, 40.0, 0.0)):
            with self.subTest(gain=gain, line=line, positive=positive):
                self.assertEqual(self.complete(gain, line, 0.0, positive=positive), (f32(gain), -1.0))

    def test_the_gate_names_the_outcomes_pages_mark_and_red_zone_entry(self):
        from mod_editor.core import nfl2k5_sim_outcomes as outcomes_page
        self.assertEqual(scoring.OUTCOMES_COMMIT_SITE, outcomes_page.COMMIT_SITE)
        self.assertNotEqual(outcomes_page.COMMIT_RETAIL[0], 0xE9)
        commit_hook = dict((name, after) for name, _, _, after in outcomes_page.sites(outcomes_page.PLACEHOLDER_VA))["commit_entry"]
        self.assertEqual(commit_hook[0], 0xE9)
        self.assertEqual(scoring.OUTCOMES_MARK, outcomes_page.PLACEHOLDER_VA + outcomes_page.DATA_OFF)
        self.assertEqual(scoring.OUTCOMES_RZ, outcomes_page.PLACEHOLDER_VA + outcomes_page.labels()["rz_model"])
        page = outcomes_page.code_for(outcomes_page.PLACEHOLDER_VA)
        self.assertEqual(page[outcomes_page.DATA_OFF:outcomes_page.DATA_OFF + 8], b"SIMOUT4\0")

    def test_the_season_harness_layout_contract_holds(self):
        from capstone import Cs, CS_ARCH_X86, CS_MODE_32
        code = dict((name, enabled) for name, _, _, enabled in scoring.edits())["simulated breakaway stop"]
        ins = list(Cs(CS_ARCH_X86, CS_MODE_32).disasm(code, scoring.BREAKAWAY_VA))
        self.assertEqual(sum(1 for i in ins), len(ins))
        rolls = [i.address + i.size for i in ins if i.mnemonic == "call" and i.op_str == hex(scoring.FN_CHANCE)]
        self.assertEqual(rolls, [0x109476])                         # one roll, returning where revision 1's did
        cmp = [i for i in ins if bytes(i.bytes[:2]) == b"\x81\x3d"]
        self.assertEqual(struct.unpack_from("<f", bytes(cmp[0].bytes), 6)[0], scoring.BREAKAWAY_STOP_BEYOND)
        self.assertTrue(any(bytes(i.bytes[:2]) == b"\xd8\x25" and i.address > cmp[0].address for i in ins))
        self.assertEqual(sum(i.size for i in ins), scoring.BREAKAWAY_SIZE)


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the scoring code")
class LongRuns(unittest.TestCase):
    END = scoring.RUN_DONE

    def run_play(self, gain, line, u, *, kind=0, code=None, clock=0.5, overall=(0.70, 0.70), **levers):
        m = _Machine(0x00200000, **levers)
        m.f(HOME_SIDE + 0xAC, overall[0])
        m.f(AWAY_SIDE + 0xAC, overall[1])
        if code is not None:
            m.put(scoring.RUN_VA, code)
        m.f(U_WORD, u)
        m.f(scoring.LINE_TO_GOAL, line)
        m.u32(scoring.PAT_FLAG, kind)
        m.f(0x00A97204, 0.0315)
        m.f(scoring.CLOCK, clock)
        esp = 0x00200000 - 0x100
        m.reg("ESP", esp)
        m.f(esp + 0x10, gain)
        m.reg("EBP", 4)
        self.assertEqual(m.run(scoring.RUN_VA, (self.END,)), self.END)
        self.assertEqual(m.reg("ESP"), esp)
        self.assertEqual(m.get_u32(0x00A971B8), 2)
        return m.get_f(esp + 0x10), m.get_f(scoring.CLOCK)

    def test_a_break_adds_exponential_yards_and_the_runoff_follows_the_new_gain(self):
        chance = f32(scoring.RUN_BREAK_CHANCE)
        for gain, line, u in ((4.0, 60.0, 0.01), (2.0, 30.0, 0.01), (6.0, 12.0, 0.02)):
            with self.subTest(gain=gain, line=line):
                got, clock = self.run_play(gain, line, u)
                extra = -f32(scoring.RUN_BREAK_MEAN) * math.log(1.0 - u)
                self.assertAlmostEqual(got, gain + extra, places=3)
                self.assertAlmostEqual(clock, 0.5 - 0.0315 * got * 0.01, places=6)
                kept, old_clock = self.run_play(gain, line, u, code=scoring.RETAIL_RUN)
                self.assertEqual(kept, f32(gain))
                self.assertAlmostEqual(old_clock, 0.5 - 0.0315 * gain * 0.01, places=6)
        self.assertEqual(self.run_play(4.0, 60.0, chance + 0.001)[0], f32(4.0))      # no break above the chance

    def test_goal_line_runs_tries_lost_yards_and_touchdowns_are_untouched(self):
        for gain, line, kind in ((1.0, 4.0, 0), (-3.0, 40.0, 0), (0.0, 40.0, 0), (45.0, 40.0, 0), (1.0, 2.0, 4)):
            with self.subTest(gain=gain, line=line, kind=kind):
                got, clock = self.run_play(gain, line, 0.0, kind=kind)
                self.assertEqual(got, f32(gain))
                want = 0.5 if gain <= 0 or kind == 4 else 0.5 - 0.0315 * gain * 0.01
                self.assertAlmostEqual(clock, want, places=6)


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the scoring code")
class MatchupScale(unittest.TestCase):
    def test_runs_and_completions_short_of_the_goal_scale_with_the_overall_difference(self):
        scale = 2.5
        for overall in ((0.74, 0.68), (0.66, 0.72), (0.70, 0.70)):
            factor = f32(f32(1.0) + f32(f32(f32(overall[0]) - f32(overall[1])) * f32(scale)))
            with self.subTest(overall=overall):
                got, _ = Completion().complete(6.0, 60.0, 0.99, overall=overall, matchup_scale=scale)
                self.assertAlmostEqual(got, 6.0 * factor, places=4)
                run, _ = LongRuns().run_play(4.0, 60.0, 0.99, overall=overall, matchup_scale=scale)
                self.assertAlmostEqual(run, 4.0 * factor, places=4)
        # the shipped scale, and anything not short of the goal line (or inside the 5 for runs), is left alone
        self.assertEqual(Completion().complete(6.0, 60.0, 0.99, overall=(0.74, 0.68))[0],
                         f32(6.0 * (1 + scoring.MATCHUP_SCALE * f32(f32(0.74) - f32(0.68)))) if scoring.MATCHUP_SCALE
                         else f32(6.0))
        self.assertEqual(LongRuns().run_play(2.0, 4.0, 0.99, overall=(0.74, 0.68), matchup_scale=scale)[0], f32(2.0))
        self.assertEqual(Completion().complete(40.0, 32.0, 0.99, overall=(0.74, 0.68), matchup_scale=scale)[0], f32(40.0))


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the scoring code")
class GoalLineCalls(unittest.TestCase):
    def test_the_selector_adds_read_the_new_constants(self):
        edits = {name: (va, before, after) for name, va, before, after in scoring.edits()}
        windows = dict((va, after) for _, va, _, after in scoring.edits() if va in scoring.WINDOWS)
        for name, value, old in (("simulated goal-line play calls (inside the 2)", scoring.GOAL_LINE_ONE, 0x004E693C),
                                 ("simulated goal-line play calls (2 to 5)", scoring.GOAL_LINE_FIVE, 0x004E41A8)):
            va, before, after = edits[name]
            self.assertEqual(struct.unpack("<I", before)[0], old)
            at = struct.unpack("<I", after)[0]
            window = max(w for w in windows if w <= at)
            self.assertEqual(struct.unpack_from("<f", windows[window], at - window)[0], f32(value))
            self.assertNotEqual(f32(value), {0x004E693C: 30.0, 0x004E41A8: 10.0}[old])


class Layout(unittest.TestCase):
    def test_sites_do_not_overlap_and_windows_hold_their_code(self):
        spans = sorted((va, va + len(before)) for _, va, before, _ in scoring.edits())
        for (a0, a1), (b0, _) in zip(spans, spans[1:]):
            self.assertLessEqual(a1, b0)
        for _, va, before, after in scoring.edits():
            self.assertEqual(len(before), len(after))
            if va in scoring.WINDOWS:
                self.assertEqual(len(after), scoring.WINDOWS[va][0])
                import hashlib
                self.assertEqual(hashlib.sha256(before).hexdigest(), scoring.WINDOWS[va][1])

    def test_revision_1_edits_are_still_produced_for_restoring_an_older_install(self):
        old = scoring.edits(revision=1)
        self.assertEqual([va for _, va, _, _ in old], [scoring.ACCURACY_VA, scoring.RAMP_VA, scoring.BREAKAWAY_VA])
        self.assertEqual(old[2][3], scoring.breakaway_bytes(68.0))

    def test_levers_are_checked(self):
        with self.assertRaises(scoring.SimScoringError):
            scoring.edits(run_break_chance=1.5)
        with self.assertRaises(scoring.SimScoringError):
            scoring.edits(red_zone_chance=0.2)            # retired with the page's red-zone model (b81 scoring2)
        with self.assertRaises(scoring.SimScoringError):
            scoring.edits(revision=1, run_break_chance=0.2)
        with self.assertRaises(scoring.SimScoringError):
            scoring.completion_bytes(19.0)


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the scoring code")
class PostgameWalkers(unittest.TestCase):
    """SC5c: the postgame punt walker 0x1EB7E0 (stdcall: mode, accumulate, first record, end; mode 2, the merge's, credits
    the punts of the player in ecx on his club's side; modes 0 and 1 credit every punt of side 0 or 1) on constructed play
    logs, retail and with revision 2's walker sites. A drive whose end (the next drive's first
    record) is not past its own record -- the retail onside-kick recovery: the kick's record tagged with a drive that the
    recovering club's drive also starts on -- stopped the retail walker for good, so the club's later punts were never
    credited. Both shapes in which a final punt went uncredited are built: a game-ending overtime punt (its drive is the
    open one) and a late punt followed by no logged play (the receiving club's drive opened, empty)."""

    LOG = 0x00E53800
    WALKER = 0x001EB7E0

    def walk(self, records, drives, fixed):
        from tests.nfl2k5_supersim_draft_fixture import Machine, retail_bytes
        m = Machine(retail_bytes(), trace_writes=False)
        if fixed:
            for name, va, before, after in scoring.edits():
                if "walker" in name:
                    self.assertEqual(bytes(m.uc.mem_read(va - 2, 6)), b"\x0f\x8e" + before, name)
                    m.uc.mem_write(va, after)
            m.uc.ctl_flush_tb()
        m.uc.mem_write(self.LOG, struct.pack("<II", len(drives) - 1, len(records)))   # the open drive, the records
        for i, (kind, down, drive, yards) in enumerate(records):
            m.uc.mem_write(self.LOG + 0x74 + 20 * i, struct.pack("<IIIIi", kind | down << 4 | drive << 7, 0, 0, 0, yards))
        for d, (first, side) in enumerate(drives):
            m.uc.mem_write(self.LOG + 0x3C74 + 4 * d, struct.pack("<I", first << 8 | side << 21))
        block = m.STACK + 0x400
        m.uc.mem_write(block, b"\xee" * 16)
        m.call(self.WALKER, ecx=0, edx=block, args=(0, 0, 0, len(records)), budget=2_000_000)   # side 0, every punt
        out = bytes(m.uc.mem_read(block, 16))
        return out[8], struct.unpack_from("<h", out, 4)[0], out

    @staticmethod
    def game(fault, shape):
        """Side 0 is the club merged. Records (type, down, drive, punt yards); drives (first record, side)."""
        records = [(1, 1, 0, 0), (7, 4, 0, 41)]                    # side 0: a run, an early punt (41)
        drives = [(0, 0)]
        if fault:   # an onside kick side 1 recovered: its record tagged drive 1, the recovery's drive 2 starting on it
            records += [(8, 7, 1, 0), (1, 1, 2, 0), (1, 2, 2, 0)]
            drives += [(2, 1), (2, 1)]
        else:       # the same plays with the kick inside the drive it names (what outcomes revision 2 does)
            records += [(8, 7, 1, 0), (1, 1, 1, 0), (1, 2, 1, 0)]
            drives += [(2, 1)]
        records += [(1, 1, len(drives), 0), (7, 4, len(drives), 47)]    # side 0's last drive: a run, the final punt (47)
        drives += [(len(records) - 2, 0)]
        if shape == "late punt, no play after it":
            drives += [(len(records), 1)]                              # the receiving club's drive, opened and empty
        return records, drives

    SHAPES = ("game-ending overtime punt", "late punt, no play after it")

    def test_retail_credits_a_final_punt_on_a_consistent_log(self):
        for shape in self.SHAPES:
            with self.subTest(shape=shape):
                self.assertEqual(self.walk(*self.game(False, shape), fixed=False)[:2], (2, 88))

    def test_the_final_punt_after_an_empty_drive_is_credited(self):
        for shape in self.SHAPES:
            with self.subTest(shape=shape):
                self.assertEqual(self.walk(*self.game(True, shape), fixed=False)[:2], (1, 41))   # retail: the walk stops
                self.assertEqual(self.walk(*self.game(True, shape), fixed=True)[:2], (2, 88))

    def test_nothing_else_changes(self):
        """The revised walker gives the retail block byte for byte on the consistent logs, and on the faulty log the
        block retail gives once the kick is retagged at the source."""
        for shape in self.SHAPES:
            with self.subTest(shape=shape):
                consistent = self.walk(*self.game(False, shape), fixed=False)[2]
                self.assertEqual(self.walk(*self.game(False, shape), fixed=True)[2], consistent)
                self.assertEqual(self.walk(*self.game(True, shape), fixed=True)[2], consistent)

    def test_the_47e_overtime_punt(self):
        """#47e root 76003 2027 week 10 (its own executable, outcomes revision 1): club 18's game-ending punt (record 181)
        after club 4's onside recovery at record 158. From the image taken at the punt, played to the end, then club 18's
        and club 4's native merges (0x134DD0): every stat field of every rostered player. The revised walkers give club
        18 exactly what retail gives once the kick record is retagged (outcomes revision 2's source fix): one more punt,
        59 punt yards, the runs after the kick; club 4's merge is unchanged."""
        import hashlib
        import os
        from pathlib import Path
        from tests.nfl2k5_supersim_draft_fixture import Machine
        from tools import franchise_invariants as fi
        folder = Path(os.environ.get("NFL2K5_B81_SCORING2_STATES", "") or "/nonexistent")
        pins = {"punt-76003-2027-w10.b81mem.gz": "757c20442a218c3a54aabf7015c803dfd399ac5518336175f8038638f6b87acd", "default-e4ea109f3.xbe": "fdd462acd81a7f917512642a4ef492e14162becfbfab6540993ab0010acaeb69"}
        for name, digest in pins.items():
            path = folder / name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                self.skipTest(f"NFL2K5_B81_SCORING2_STATES: {name} is absent or differs")
        image = (folder / "default-e4ea109f3.xbe").read_bytes()
        regions = [(lo, data) for lo, data in fi.load_memory(folder / "punt-76003-2027-w10.b81mem.gz").regions if lo < 0x3000000]

        def merged(team, side, arm):
            m = Machine(image, trace_writes=False)
            for lo, data in regions:
                m.uc.mem_write(lo, data)
            if arm == "retagged":
                at = self.LOG + 0x74 + 20 * 158
                m.uc.mem_write(at, struct.pack("<I", (m.get(at) & 0xFFFFC07F) | 19 << 7))
            if arm == "revised":
                for name, va, before, after in scoring.edits():
                    if "walker" in name:
                        self.assertEqual(bytes(m.uc.mem_read(va, 4)), before)
                        m.uc.mem_write(va, after)
            m.uc.ctl_flush_tb()
            m.call(0x10B250, budget=400_000_000)                        # the punt, the game's last play
            root = m.get(0xB72918)
            club = m.get(root + 0x1C) + 500 * team
            players = [p for p in (m.get(club + 4 * k) for k in range(m.uc.mem_read(club + 0x11C, 1)[0])) if p]

            def read():
                m.uc.mem_write(0xBD7F98, b"\0\0\0\0")
                return {(p, f): m.call(0x14EE40, ecx=p, edx=f, budget=5_000_000) & 0xFFFF for p in players for f in range(64)}
            before = read()
            m.call(0x134DD0, eax=club, ecx=team, args=(side, 0), budget=2_000_000_000)
            after = read()
            return {k: (after[k] - before[k]) & 0xFFFF for k in after if after[k] != before[k]}

        played, retagged, revised = (merged(18, 0, arm) for arm in ("played", "retagged", "revised"))
        punts = lambda d: sum(v for (p, f), v in d.items() if f == 32)
        self.assertEqual((punts(played), punts(retagged), punts(revised)), (3, 4, 4))
        self.assertEqual(revised, retagged)
        self.assertEqual(merged(4, 1, "revised"), merged(4, 1, "played"))


class UnclassedDriveCredit(unittest.TestCase):
    """Defects A and B (b81 scoring2): a defensive touchdown scored on a drive the game left unclassed (class 0 in the
    drive word 0xE57474 + 4*drive) credits nothing, so the strict totals read one touchdown short.

    Constructed state: 47002 2026 week 11 (club 18 21, club 1 28) kept just before the postgame merge.  Its merge credits
    club 1's returner player 0x2010e88 one defensive touchdown from drive 6 (class 1, word 0x24402535).  Clearing that
    drive's class bits reproduces the defect on the same state: with the shipped revision 2 bytes the credit vanishes
    (the failing case), with the revision 3 gate it comes back on the same player, and with the class intact the
    revision 3 gate changes no field of any player (no widening).
    """

    STATE = "merge-47002-2026-w11-club18.b81mem.gz"
    XBE = "default-34458703f.xbe"
    MATCH = 0x00134DD0
    FIELD = 0x0014EE40
    ROOTS = 0xB72918
    LOG = 0x00E53800
    DRIVE_WORD = 0x00E57474 + 4 * 6          # drive 6's word: class 1, code 1 (0x24402535)
    UNCLASSED = bytes.fromhex("35254020")     # the same word with class 0
    GATE_VA = 0x001EC019                      # `jne` of `cmp eax,1` in the walker's defensive-touchdown credit
    RETAIL_GATE, ENABLED_GATE = b"\x75", b"\x77"

    def machine(self):
        import hashlib
        import os
        from pathlib import Path
        from tests.nfl2k5_supersim_draft_fixture import Machine
        from tools import franchise_invariants as fi
        folder = Path(os.environ.get("NFL2K5_B81_SCORING2_STATES", "") or "/nonexistent")
        pins = {self.STATE: "0a5d656e16afd000ab82504f0a49b993321d486fa517084cb30174652336c646",
                self.XBE: "4563ae59351c5295d92f48dfd5d81d04ea3922d6c0a11862bc38cdd2d2da04b8"}
        for name, digest in pins.items():
            path = folder / name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                self.skipTest(f"NFL2K5_B81_SCORING2_STATES: {name} is absent or differs")
        m = Machine((folder / self.XBE).read_bytes(), trace_writes=False)
        for lo, data in fi.load_memory(folder / self.STATE).regions:
            if lo < 0x3000000:
                m.uc.mem_write(lo, data)
        return m

    @staticmethod
    def players(m, club):
        return [p for p in (m.get(club + 4 * k) for k in range(m.uc.mem_read(club + 0x11C, 1)[0])) if p]

    def gate(self):
        """(retail, enabled) bytes of the module's postgame unclassed-drive edit; a list without it has no fix at all."""
        for name, va, retail, enabled in scoring.edits():
            if va == self.GATE_VA:
                return retail, enabled
        return self.RETAIL_GATE, self.RETAIL_GATE        # the shipped revision 2 list: no such site, so the old bytes stay

    def merge(self, *, unclassed: bool, gate: bytes):
        """(the credit each player of club 1 took in field 23, their other fields before and after)."""
        m = self.machine()
        club = m.get(m.get(self.ROOTS) + 0x1C) + 500           # club 1
        folk = self.players(m, club)
        if unclassed:
            m.uc.mem_write(self.DRIVE_WORD, self.UNCLASSED)
        self.assertEqual(bytes(m.uc.mem_read(self.GATE_VA, 1)), self.RETAIL_GATE)
        m.uc.mem_write(self.GATE_VA, gate)
        m.uc.ctl_flush_tb()
        read = lambda fields: {(p, f): m.call(self.FIELD, ecx=p, edx=f, budget=5_000_000) & 0xFFFF   # noqa: E731
                               for p in folk for f in fields}
        before = read(range(64))
        m.call(self.MATCH, eax=club, ecx=1, args=(0, 0), budget=2_000_000_000)
        after = read(range(64))
        return {p: after[(p, 23)] - before[(p, 23)] for p in folk}, before, after

    def test_the_module_ships_the_unclassed_drive_credit(self):
        retail, enabled = self.gate()
        self.assertEqual((retail, enabled), (self.RETAIL_GATE, self.ENABLED_GATE))    # fails on the revision 2 list: no fix

    def test_the_defect_state_credits_nothing_with_the_shipped_bytes(self):
        credit, _, _ = self.merge(unclassed=True, gate=self.RETAIL_GATE)
        self.assertEqual({p: v for p, v in credit.items() if v}, {})    # the failing case: a touchdown credited to nobody

    def test_the_revision_3_gate_credits_the_returner(self):
        intact, _, _ = self.merge(unclassed=False, gate=self.RETAIL_GATE)
        self.assertEqual({p: v for p, v in intact.items() if v}, {0x2010E88: 1})
        credit, _, _ = self.merge(unclassed=True, gate=self.gate()[1])
        self.assertEqual({p: v for p, v in credit.items() if v}, {0x2010E88: 1})

    def test_the_revision_3_gate_changes_no_other_field(self):
        _, base_before, base_after = self.merge(unclassed=False, gate=self.RETAIL_GATE)
        _, new_before, new_after = self.merge(unclassed=False, gate=self.gate()[1])
        self.assertEqual(base_before, new_before)
        self.assertEqual({k: v for k, v in base_after.items() if v != base_before[k]},
                         {k: v for k, v in new_after.items() if v != new_before[k]})


class DeadCodeProof(unittest.TestCase):
    def test_the_windows_are_unreferenced_retail_functions(self):
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        from tools.sim_scoring import dead_code
        report = dead_code.verify(retail_bytes())
        self.assertEqual((report["references"], report["loop_references"], report["overlaps"]), (0, 0, 0))
        self.assertEqual(set(report["windows"]), {hex(va) for va in scoring.WINDOWS})


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the scoring code")
class KeptStateSelector(unittest.TestCase):
    """The real play selector 0x106A30 from a kept mid-game state (strict totals' 47002 2027 week 9 image, its own
    executable, the outcomes revision 2 page as cb688cea9 ships it): forced fourth downs go for it through the selector's
    own tail (run 4 / pass 5, the club's fourth-down attempt counter counts each one) with revision 2, never with
    revision 1; the goal-line calls pass more."""

    STATE = "kickoff-47002-2027-w9.b81mem.gz"

    def machine(self, revision):
        import hashlib
        import os
        from pathlib import Path
        from tests.nfl2k5_supersim_draft_fixture import Machine
        from tools import franchise_invariants as fi
        from mod_editor.core import nfl2k5_sim_outcomes as so
        states = Path(os.environ.get("NFL2K5_B81_STRICT_STATES", "") or "/nonexistent")
        pins = {self.STATE: "feb78ad0bf29e04c489ac8e21755e1da7d6107b37c9e3d82939882b152a925af",
                "default-7f13bf3f5.xbe": "a34e418368001aed0499b61a60152bfd61a4f3aaf6a0c6ef2499429ff651260a"}
        for name, digest in pins.items():
            path = states / name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                self.skipTest(f"NFL2K5_B81_STRICT_STATES: {name} is absent or differs")
        m = Machine((states / "default-7f13bf3f5.xbe").read_bytes(), trace_writes=False)
        for lo, data in fi.load_memory(states / self.STATE).regions:
            if lo < 0x3000000:
                m.uc.mem_write(lo, data)
        page = 0x1534000
        m.uc.mem_write(page, bytes(so.code_for(page)[:so.STATE_OFF]))
        for _, va, _, after in so.sites(page):
            m.uc.mem_write(va, after)
        for _, va, retail, _ in scoring.edits(revision=1):
            m.uc.mem_write(va, retail)
        for _, va, retail, after in scoring.edits(revision=revision):
            self.assertEqual(bytes(m.uc.mem_read(va, len(retail))), retail)
            m.uc.mem_write(va, after)
        m.uc.ctl_flush_tb()
        return m

    def choices(self, m, down, to_go, line, n=120):
        out = []
        offense = m.get(m.get(scoring.OFFENSE) + 0x314)
        before = m.get(offense + 0x220)
        for _ in range(n):
            for va, value in ((0xA971E8, down), (scoring.PAT_FLAG, 0), (0xA971F0, 1)):
                m.uc.mem_write(va, struct.pack("<I", value))
            for va, value in ((scoring.TO_GO, to_go), (scoring.LINE_TO_GOAL, line), (scoring.CLOCK, 0.5)):
                m.uc.mem_write(va, struct.pack("<f", value))
            out.append(m.call(0x106A30, budget=5_000_000))
        return [c for c in out if c != 12], m.get(offense + 0x220) - before

    def test_fourth_and_one_at_midfield_goes_through_the_selector_tail(self):
        new, counted = self.choices(self.machine(2), 3, 1.0, 45.0)
        goes = sum(c in (4, 5) for c in new)
        self.assertGreater(goes, len(new) // 2)
        self.assertEqual(counted, goes)
        self.assertGreater(sum(c == 4 for c in new), sum(c == 5 for c in new))     # mostly runs at 4th and 1
        self.assertTrue(set(new) <= {4, 5, 9})
        old, counted_old = self.choices(self.machine(1), 3, 1.0, 45.0)
        self.assertEqual((sum(c in (4, 5) for c in old), counted_old), (0, 0))

    def test_goal_line_calls_pass_more(self):
        # third and goal at the 1.5 (on first and goal at the 1.5 the selector's own pass threshold is at its floor)
        new = self.choices(self.machine(2), 2, 1.5, 1.5, n=160)[0]
        old = self.choices(self.machine(1), 2, 1.5, 1.5, n=160)[0]
        share = lambda calls: sum(c == 5 for c in calls) / len(calls)  # noqa: E731
        self.assertGreater(share(new), share(old) + 0.08)


@unittest.skipUnless(HAVE_UC, "Unicorn is required to execute the scoring code")
class LastPlayStatCredit(unittest.TestCase):
    """SC5b: the record update 0x102F00 (called only from 0x10617B) runs only for a record of the entry's type."""

    LOG = 0x00E53800

    def call(self, entry_type, record_type, code=None):
        m = _Machine(0x00200000)
        if code is not None:
            m.put(scoring.GUARD_VA, code)
        marker = 0x00A97320
        # the retail update stands in as `mov dword [marker], 1 ; ret 4`
        m.put(scoring.FN_RECORD_UPDATE, b"\xc7\x05" + struct.pack("<I", marker) + struct.pack("<I", 1) + b"\xc2\x04\x00")
        m.u32(marker, 0)
        m.u32(scoring.PLAY_LOG_HEAD, self.LOG)
        entry = 0x00A96F80
        m.u32(entry, entry_type)
        m.u32(entry + 0x18, 167)
        m.u32(self.LOG + 0x74 + 20 * 167, 0x1383CB10 | record_type)
        esp = 0x00200000 - 0x100
        m.reg("ESP", esp)
        m.u32(esp, 0x00A96E80)                            # the pushed side
        m.reg("EBX", entry)
        self.assertEqual(m.run(scoring.GUARD_VA, (scoring.GUARD_VA + 5,)), scoring.GUARD_VA + 5)
        self.assertEqual(m.reg("ESP"), esp + 4)            # the argument popped either way (0x102F00 returns with ret 4)
        return "updated" if m.get_u32(marker) else "left alone"

    def test_only_a_record_of_the_entrys_type_is_updated(self):
        for entry_type, record_type, want in ((7, 7, "updated"), (1, 1, "updated"), (2, 2, "updated"),
                                              (1, 9, "left alone"), (14, 2, "left alone"), (1, 7, "left alone")):
            with self.subTest(entry=entry_type, record=record_type):
                self.assertEqual(self.call(entry_type, record_type), want)
                self.assertEqual(self.call(entry_type, record_type, code=scoring.RETAIL_GUARD), "updated")

    def test_the_walk_off_field_goal_keeps_its_distance(self):
        """#47f root 47002 2026 week 1: club 22's 22-yard walk-off was credited natively as a 30-39 make because the side's
        stale run entry rewrote the kick record's distance (to 33, the club's earlier kick) at the following state step.
        From the image taken just before the kick (its own executable), played to the end: retail 33, guarded 22."""
        import hashlib
        import os
        from pathlib import Path
        from tests.nfl2k5_supersim_draft_fixture import Machine
        from tools import franchise_invariants as fi
        folder = Path(os.environ.get("NFL2K5_B81_SCORING2_STATES", "") or "/nonexistent")
        pins = {"fg-47002-2026-w1.b81mem.gz": "508c91808056e5af7fb1e6f4e2f486e62085c059b628a3a5acec29659d115e53",
                "default-edbe923fb.xbe": "fdd462acd81a7f917512642a4ef492e14162becfbfab6540993ab0010acaeb69"}
        for name, digest in pins.items():
            path = folder / name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                self.skipTest(f"NFL2K5_B81_SCORING2_STATES: {name} is absent or differs")
        found = {}
        for guarded in (False, True):
            m = Machine((folder / "default-edbe923fb.xbe").read_bytes(), trace_writes=False)
            for lo, data in fi.load_memory(folder / "fg-47002-2026-w1.b81mem.gz").regions:
                if lo < 0x3000000:
                    m.uc.mem_write(lo, data)
            if guarded:
                for name, va, before, after in scoring.edits():
                    if va in (scoring.GUARD_VA, 0x309E20):
                        self.assertEqual(bytes(m.uc.mem_read(va, len(before))), before)
                        m.uc.mem_write(va, after)
            m.uc.ctl_flush_tb()
            self.assertEqual(m.get(self.LOG + 4), 167)       # the walk-off is the next record
            for _ in range(30):
                if m.call(0x10B250, budget=400_000_000) == 5 or m.get(0xA971B8) == 18:
                    break
            word = m.get(self.LOG + 0x74 + 20 * 167 + 0xC)
            found[guarded] = ((word >> 14) & 255, (word >> 22) & 3)
        self.assertEqual(found, {False: (33, 2), True: (22, 2)})
