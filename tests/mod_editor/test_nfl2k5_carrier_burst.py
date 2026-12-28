"""The computer's ball carrier cannot sprint without a pause (b81).

The routine is executed from the pinned USA retail default.xbe (skipped when absent) with supplied players; no game boot.
The played-game evidence is the replay of the same interceptions and catches recorded in the module docstring.
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build, nfl2k5_carrier_burst as burst, nfl2k5_cpu_passer_rules as passer
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe
from tests.mod_editor.test_nfl2k5_qb_spy_unicorn import Machine as SpyMachine, uc, x86

REFUSED = 0x1ABA84          # "no tap" exit of 0x1AB850


@unittest.skipUnless(uc is not None, "Unicorn is required for bounded instruction replay")
class LimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload, cls.receipt = burst.apply(retail_xbe(), returns=True, catches=True, runs=True)
        cls.m = SpyMachine(cls.payload, patched=False)

    def allowed(self, seconds, *, kind=5, turnover=False, cpu=True, position=3):
        m, base = self.m, self.m.P + 0x800
        team, clock, ratings, control = (base + 0x100 * i for i in range(4))
        m.u32(0xE602BC, kind); m.u32(0xE60288, team); m.u32(0xE60280, team + 0x40 if turnover else team)
        m.u32(0xE6029C, clock); m.f32(clock + 0x10, seconds)
        m.u32(m.P + 0x3C, ratings); m.uc.mem_write(ratings + 0x35, bytes([position]))
        m.u32(m.P + 0x0C, control); m.u32(control, 0xFFFFFFFF if cpu else 0)
        stack = m.STACK - 0x100
        for name, value in (("ESP", stack), ("EBX", 0), ("ECX", 0x1111), ("ESI", m.P), ("EDI", m.P), ("EBP", 0x6789)):
            m.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
        stops = (REFUSED, burst.NEAREST)
        hit = []
        hook = m.uc.hook_add(uc.UC_HOOK_CODE, lambda u, a, *_: (hit.append(a), u.emu_stop()) if a in stops else None)
        try:
            m.uc.emu_start(burst.HOOK_VA, 0, timeout=20_000_000, count=80)
        finally:
            m.uc.hook_del(hook)
        self.assertEqual(len(hit), 1)
        ok = hit[0] == burst.NEAREST
        self.assertEqual(m.uc.reg_read(x86.UC_X86_REG_ESP), stack - 4 if ok else stack)      # the original call, or the exit
        for name, value in (("EBX", 0), ("ECX", 0x1111), ("ESI", m.P), ("EDI", m.P), ("EBP", 0x6789)):
            self.assertEqual(m.uc.reg_read(getattr(x86, "UC_X86_REG_" + name)), value, name)
        return ok

    def share(self, **state):
        n = 200
        return sum(self.allowed(4 + burst.PERIOD_SECONDS * 4 * i / n, **state) for i in range(n)) / n

    def test_he_taps_for_his_part_of_every_period_after_a_catch_on_a_run_and_after_a_turnover(self):
        self.assertAlmostEqual(self.share(), burst.CATCH_SHARE, delta=.02)
        self.assertAlmostEqual(self.share(kind=4), burst.RUN_SHARE, delta=.02)
        self.assertAlmostEqual(self.share(turnover=True), burst.RETURN_SHARE, delta=.02)
        self.assertAlmostEqual(self.share(turnover=True, kind=4), burst.RETURN_SHARE, delta=.02)      # a fumble on a run

    def test_kicks_punts_the_quarterback_and_people_keep_the_original_rule(self):
        for state in (dict(kind=4, cpu=False), dict(kind=4, position=0), dict(kind=1, turnover=True), dict(kind=2, turnover=True), dict(kind=3, turnover=True),
                      dict(kind=6, turnover=True), dict(position=0), dict(cpu=False), dict(cpu=False, turnover=True)):
            self.assertEqual(self.share(**state), 1, state)

    def test_each_choice_leaves_the_other_plays_alone(self):
        for returns, catches, runs in ((True, False, False), (False, True, False), (False, False, True)):
            other = type(self)(self._testMethodName)
            other.m = SpyMachine(burst.apply(retail_xbe(), returns=returns, catches=catches, runs=runs)[0], patched=False)
            self.assertEqual(other.share(turnover=True) < 1, returns)
            self.assertEqual(other.share() < 1, catches)
            self.assertEqual(other.share(kind=4) < 1, runs)


class ImageTests(unittest.TestCase):
    def test_replay_choices_and_refusals(self):
        retail = retail_xbe()
        self.assertEqual((burst.status(retail), burst.choices(retail)), ("retail", (False, False, False)))
        for choice in ((True, False, False), (False, True, False), (False, False, True), (True, True, True)):
            done, receipt = burst.apply(retail, returns=choice[0], catches=choice[1], runs=choice[2])
            self.assertEqual((burst.status(done), burst.choices(done)), ("applied", choice))
            again, second = burst.apply(done, returns=choice[0], catches=choice[1], runs=choice[2])
            self.assertEqual((again, second["status"]), (done, "already_applied"))
        with self.assertRaisesRegex(ValueError, "other carrier burst choices"):
            burst.apply(done, returns=True, catches=False)
        with self.assertRaisesRegex(ValueError, "choose returns"):
            burst.apply(retail, returns=False, catches=False)
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        bad = bytearray(done); bad[XbeImage(done).offset(0x1AB860, 1)] ^= 1
        self.assertEqual(burst.status(bytes(bad)), "foreign")

    def test_it_goes_behind_the_2026_quarterbacks_without_moving_them(self):
        first, _ = passer.apply(retail_xbe())
        both, _ = burst.apply(first)
        self.assertEqual(passer.allocations(both), passer.allocations(first))
        self.assertEqual((passer.status(both), burst.status(both)), ("applied", "applied"))

    def test_presets(self):
        for name, preset in mod_build.PRESETS.items():
            gameplay = name in ("softdrink_advanced", "softdrink_experimental")
            self.assertIs(preset["cpu_return_burst"], gameplay, name)
            self.assertIs(preset["cpu_catch_burst"], False, name)
            self.assertIs(preset["cpu_run_burst"], False, name)


if __name__ == "__main__":
    unittest.main()
