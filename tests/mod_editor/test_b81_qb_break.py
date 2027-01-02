"""A person's quarterback who runs past the line can break one tackle (b81, 12/28).

The routine runs from the pinned USA retail default.xbe (skipped when absent) with supplied players; the random number is the
test's. No game boot.
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build, nfl2k5_open_catch as catch, nfl2k5_qb_break as qb_break
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe
from tests.mod_editor.test_nfl2k5_qb_spy_unicorn import Machine as SpyMachine, uc, x86

YARD, SITE, TACKLED, BROKEN = 91.44, 0x1D9EB8, 0x1D9E34, 0x1DA45C


@unittest.skipUnless(uc is not None, "Unicorn is required for bounded instruction replay")
class RuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload, cls.receipt = qb_break.apply(retail_xbe())
        cls.m = m = SpyMachine(cls.payload, patched=False)
        cls.state = int(cls.receipt["data_va"], 0)
        cls.answer = m.P + 0x1C00
        m.uc.mem_write(0x48B90, b"\xd9\x05" + struct.pack("<I", cls.answer) + b"\xc3")      # the random number is the test's

    def setUp(self):
        self.m.uc.mem_write(self.state, bytes(16))

    def goes_free(self, chance=0.0, *, pad=0, action=0x16, runner=(84, 84, 52), tackler=67, behind=.8, side=0.0, second=None,
                  line=1000.0, seconds=3.0, take=True, absent=False):
        """Run from the last jump of the rule; take = its condition (past the line) holds."""
        m = self.m
        block = [m.P + 0x800 + 0x100 * i for i in range(16)]
        man, other, third, control, state, motion, rows, foe_rows, body, foe_body, third_body, defense, play, clock = block[:14]
        m.u32(man + 0xC, control); m.u32(control, pad & 0xFFFFFFFF); m.u32(man + 0x10, state); m.u32(state + 4, motion)
        m.uc.mem_write(motion + 3, bytes([action])); m.u32(man + 0x3C, rows); m.u32(other + 0x3C, foe_rows)
        speed, agility, power = runner
        m.uc.mem_write(rows + 0x36, bytes([speed, agility])); m.uc.mem_write(rows + 0x41, bytes([power])); m.uc.mem_write(foe_rows + 0x36, bytes([tackler]))
        for person, place, (dx, dz) in ((man, body, (0, 0)), (other, foe_body, (side, -behind)), (third, third_body, second or (30, 30))):
            m.u32(person + 0x18, place)
            m.uc.mem_write(place + 0x30, struct.pack("<8f", 500 + dx * YARD, 90, 2000 + dz * YARD, 1, 0, 0, 900, 0))
        m.u32(other + 0x38, defense); m.u32(defense + 4, third); m.u32(third + 0x34, other); m.u32(other + 0x34, 0)
        m.u32(third + 0x48, int(absent)); m.u32(other + 0x48, 0)
        if absent:
            m.u32(third + 0x18, 0)                 # a man who isn't on the field has no body
        m.u32(0xE602EC, play); m.u32(0xE6029C, clock)
        m.uc.mem_write(play + 0x18, struct.pack("<f", line)); m.uc.mem_write(clock + 0x10, struct.pack("<f", seconds))
        m.uc.mem_write(self.answer, struct.pack("<f", chance))
        stack = m.STACK - 0x200
        for name, value in dict(ESI=man, EBX=other, EBP=0x4444, ESP=stack, EFLAGS=0x42 if take else 2).items():
            m.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
        top = m.uc.reg_read(x86.UC_X86_REG_FPSW) >> 11 & 7
        ends = []
        hook = m.uc.hook_add(uc.UC_HOOK_CODE, lambda u, va, size, _: (ends.append(va), u.emu_stop()) if va in (TACKLED, BROKEN, SITE + 6) else None)
        try:
            m.uc.emu_start(SITE, 0, timeout=20_000_000, count=600)
        finally:
            m.uc.hook_del(hook)
        self.assertEqual(len(ends), 1)
        read = lambda name: m.uc.reg_read(getattr(x86, "UC_X86_REG_" + name))
        self.assertEqual((read("ESI"), read("EBX"), read("EBP"), read("ESP")), (man, other, 0x4444, stack))
        self.assertEqual(m.uc.reg_read(x86.UC_X86_REG_FPSW) >> 11 & 7, top)          # nothing left on the x87 stack
        return {TACKLED: False, BROKEN: True, SITE + 6: None}[ends[0]]

    def share(self, **state):
        """How many of 1000 even random numbers let him go."""
        lo, hi = 0, 1000
        while lo < hi:
            mid = (lo + hi) // 2
            self.m.uc.mem_write(self.state, bytes(16))
            lo, hi = (mid + 1, hi) if self.goes_free(mid / 1000, **state) else (lo, mid)
        return lo / 1000

    def test_the_chance_grows_with_the_gap_and_the_man(self):
        for runner, tackler, chance in (((84, 84, 52), 67, .28), ((84, 84, 52), 78, .10), ((63, 65, 25), 46, .085), ((63, 65, 25), 60, .015),
                                        ((88, 88, 68), 60, .35), ((55, 40, 20), 45, 0)):
            self.assertAlmostEqual(self.share(runner=runner, tackler=tackler), chance, delta=.003, msg=(runner, tackler))

    def test_as_in_the_original(self):
        for state in (dict(pad=-1), dict(tackler=84), dict(tackler=95), dict(behind=-.8), dict(behind=0, side=.8), dict(behind=.1, side=.8),
                      dict(second=(0, 1.2)), dict(second=(-1.0, -1.0)), *(dict(action=a) for a in range(0x60) if a not in (1, 0x16))):      # a slide, a throw, a stumble
            self.assertIs(self.goes_free(**state), False, state)
        self.assertIs(self.goes_free(second=(0, 1.6)), True)
        self.assertIs(self.goes_free(action=1, line=1200.0), True)
        self.assertIs(self.goes_free(line=1300.0, absent=True), True)

    def test_the_roll_behind_the_line_stays_the_originals(self):
        self.assertIsNone(self.goes_free(take=False))

    def test_once_in_a_play(self):
        self.assertTrue(self.goes_free(seconds=3.0))
        self.assertFalse(self.goes_free(seconds=3.0))
        self.assertFalse(self.goes_free(seconds=6.5))
        self.assertTrue(self.goes_free(seconds=2.0))                  # an earlier second: another play from the same line
        self.assertTrue(self.goes_free(seconds=4.0, line=1100.0))     # another line
        self.assertFalse(self.goes_free(seconds=4.5, line=1100.0))

    def test_the_first_play_from_midfield(self):
        for line in (0.0, -0.0):                                      # the state is still empty
            self.setUp()
            self.assertTrue(self.goes_free(line=line))
            self.assertFalse(self.goes_free(line=line, seconds=5.0))


class ImageTests(unittest.TestCase):
    def test_replay_and_refusals(self):
        retail = retail_xbe()
        self.assertEqual(qb_break.status(retail), "retail")
        done, receipt = qb_break.apply(retail)
        self.assertEqual((qb_break.status(done), space.status(done)), ("applied", "applied"))
        self.assertEqual(qb_break.apply(done)[0], done)
        image = XbeImage(done)
        for va in (SITE, SITE + 5, 0x1D9E99, TACKLED, BROKEN, int(receipt["code_va"], 0) + 9, int(receipt["data_va"], 0)):
            bad = bytearray(done); bad[image.offset(va, 1)] ^= 1
            self.assertEqual(qb_break.status(bytes(bad)), "foreign", hex(va))
            with self.assertRaises(ValueError):
                qb_break.apply(bytes(bad))

    def test_with_its_neighbours_in_the_tackle(self):
        from mod_editor.core import nfl2k5_momentum as momentum, nfl2k5_person_runs as runs
        modules = (momentum, runs, catch, qb_break)
        payload, _ = space.apply(retail_xbe(), tuple(r for module in modules for r in module.REQUESTS), scaleout=True)
        payload = runs.apply(payload)[0]
        payload = momentum.apply(payload, momentum=50, momentum_contact=True)[0]      # with the room reserved, before the site is written
        self.assertEqual(momentum.status(payload), "applied")
        for module in (catch, qb_break):
            payload = module.apply(payload)[0]
        for module in modules:
            self.assertEqual(module.status(payload), "applied", module.__name__)

    def test_it_is_the_last_owner_and_moves_nobody(self):
        # hotfix 81.1: the overturn routines (its code and its kept word) are appended behind it; qb_break stays the last of beta 81
        # and, in hotfix 81.2, the suggested call and the career starter
        from mod_editor.core import nfl2k5_career_starter as starter, nfl2k5_fantasy_pool as fantasy, nfl2k5_overturn_log as overturn_log, nfl2k5_suggested_call as suggested
        self.assertEqual(space.LATE_OWNERS[-5:], (qb_break.OWNER, overturn_log.OWNER, suggested.OWNER, starter.OWNER, fantasy.OWNER))
        union = space.dormant_union()
        hotfixes = overturn_log.REQUESTS + suggested.REQUESTS + starter.REQUESTS + fantasy.REQUESTS
        self.assertEqual(union[-len(hotfixes):], hotfixes)
        union = union[:-len(hotfixes)]
        self.assertEqual(union[-2:], qb_break.REQUESTS)
        key = lambda a: (a["owner"], a["kind"], a["va"] if a["owner"] == space.DIRECTORY_OWNER else a.get("owner_offset", 0))
        without = {key(a): a["va"] for a in space._scale_allocations(union[:-2])}
        whole = {key(a): a["va"] for a in space._scale_allocations(union)}
        self.assertEqual({k: v for k, v in whole.items() if k[0] != qb_break.OWNER}, without)

    def test_the_build_installs_it_last(self):
        text = Path(mod_build.__file__).read_text(encoding="utf-8")
        calls = [text.rindex(call) for call in ("    _apply_open_catch(plan, target, receipt, progress)", "    _apply_qb_break(plan, target, receipt, progress)",
                                               "    _apply_small_y(target, receipt, progress)", '    _step("final_checks")')]
        self.assertEqual(calls, sorted(calls))


if __name__ == "__main__":
    unittest.main()
