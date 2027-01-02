"""A ball that reaches an open receiver gets the catch roll (b81, 12/28).

The two routines run from the pinned USA retail default.xbe (skipped when absent) with supplied players; the original contact
test, the allowed parts, the catch clock and the rest of the timing test are answered by the test. No game boot.
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build, nfl2k5_cpu_passer_rules as passer, nfl2k5_open_catch as catch, nfl2k5_qb_break as qb_break
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe
from tests.mod_editor.test_nfl2k5_qb_spy_unicorn import Machine as SpyMachine, uc, x86

HANDS, SHOULDER, CHEST, ARM, LEG = 0x420000, 0x8000, 0x400, 0x80000, 0x1000000
YARD = catch.CM_PER_YARD


@unittest.skipUnless(uc is not None, "Unicorn is required for bounded instruction replay")
class RuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload, cls.receipt = catch.apply(retail_xbe())
        cls.m = m = SpyMachine(cls.payload, patched=False)
        cls.answers = at = m.P + 0x1400
        word = lambda i: struct.pack("<I", at + 4 * i)
        for va, code in (
                (0x1C6105, b"\x5e\x5b\x81\x7c\x24\x0c" + struct.pack("<f", 8.4895) + b"\xa1" + word(0) + b"\x74\x05\xa1" + word(1) + b"\xc2\x0c\x00"),
                (0x1C6610, b"\xa1" + word(2) + b"\xc3"),              # the parts that may catch on this motion
                (0x1E6310, b"\xd9\x05" + word(3) + b"\xc3"),          # seconds until the planned catch
                (0x1E6365, b"\x5e\x59\xa1" + word(4) + b"\xc3")):     # the original answer about the moment
            m.uc.mem_write(va, code)

    def place(self, *, kind=4, offense=True, touched=0, action=6, left=0.0, defenders=((9.0, 0.0, 0),), near=0, far=0,
              allowed=HANDS, moment=0):
        m = self.m
        block = [m.P + 0x800 + 0x100 * i for i in range(12)]
        player, state, action_block, body, team, other, *rest = block
        m.u32(0xE602C0, kind); m.u32(0xE60280, team); m.u32(0xE60284, other); m.u32(0xE3C020, touched)
        m.u32(player + 0x38, team if offense else other); m.u32(player + 0x10, state); m.u32(state + 4, action_block)
        m.uc.mem_write(action_block + 3, bytes([action])); m.u32(player + 0x18, body)
        m.uc.mem_write(body + 0x30, struct.pack("<4f", 100, 90, 200, 1))
        m.u32(other + 4, rest[0] if defenders else 0)
        for i, (dx, dz, off) in enumerate(defenders):
            d, b = rest[2 * i], rest[2 * i + 1]
            m.u32(d + 0x18, b); m.u32(d + 0x48, off); m.u32(d + 0x34, rest[2 * i + 2] if i + 1 < len(defenders) else 0)
            m.uc.mem_write(b + 0x30, struct.pack("<4f", 100 + dx * YARD, 400, 200 + dz * YARD, 1))
        m.uc.mem_write(self.answers, struct.pack("<IIIfI", near, far, allowed, left, moment))
        return player

    def call(self, va, **registers):
        m, stack = self.m, self.m.STACK - 0x200
        keep = dict(EBX=0x1111, ESI=0x2222, EDI=0x3333, EBP=0x4444)
        keep.update({k: v for k, v in registers.items() if k in keep})
        m.uc.mem_write(stack, struct.pack("<IIIf", self.answers + 0x80, 0xAAAA, 0xBBBB, 8.4895))
        for name, value in dict(registers, ESP=stack, **keep).items():
            m.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
        top = m.uc.reg_read(x86.UC_X86_REG_FPSW) >> 11 & 7
        m.uc.emu_start(va, self.answers + 0x80, timeout=20_000_000, count=400)
        self.assertEqual(m.uc.reg_read(x86.UC_X86_REG_EIP), self.answers + 0x80)
        for name, value in keep.items():
            self.assertEqual(m.uc.reg_read(getattr(x86, "UC_X86_REG_" + name)), value, name)
        self.assertEqual(m.uc.reg_read(x86.UC_X86_REG_FPSW) >> 11 & 7, top)          # nothing left on the x87 stack
        return m.uc.reg_read(x86.UC_X86_REG_EAX), m.uc.reg_read(x86.UC_X86_REG_ESP) - stack

    def parts(self, **state):
        player = self.place(**state)
        value, popped = self.call(0x1C6100, EAX=self.answers + 0x40, EBX=player, ECX=0x6666)
        self.assertEqual(popped, 16)             # the return address and the three arguments
        return value

    def moment(self, **state):
        player = self.place(**state)
        value, popped = self.call(0x1E6360, ECX=player)
        self.assertEqual(popped, 4)
        self.assertEqual(self.m.uc.reg_read(x86.UC_X86_REG_ECX), player)      # as the original leaves it
        return value

    CLOSED = (dict(kind=3), dict(kind=5), dict(offense=False), dict(touched=1), dict(action=4), dict(action=8),
              dict(defenders=((1.9, 0, 0),)), dict(defenders=((9, 0, 0), (0, 1.5, 0))), dict(left=-.31), dict(left=float("nan")))

    def test_an_open_receiver_catches_with_arm_shoulder_and_chest(self):
        for part in (SHOULDER, CHEST, ARM, 1):
            for left in (-.29, -.1, 0, .1, .29, .45):
                self.assertEqual(self.parts(near=part, left=left), HANDS, (hex(part), left))
        self.assertEqual(self.parts(near=HANDS | CHEST), HANDS)
        self.assertEqual(self.parts(near=0x400000, left=.6), HANDS)          # the hands as before, whenever

    def test_off_a_leg_the_ball_goes_on(self):
        self.assertEqual(self.parts(near=LEG), 0)
        self.assertEqual(self.parts(near=0), 0)

    def test_a_ball_just_beside_the_hands(self):
        for left, caught in ((.03, False), (.02, True), (0, True), (-.14, True), (-.16, False)):
            self.assertEqual(self.parts(near=0, far=0x400000, left=left), HANDS if caught else 0, left)
        self.assertEqual(self.parts(near=0, far=CHEST), 0)               # beside the chest is a miss

    def test_everybody_else_keeps_the_original_answer(self):
        for state in self.CLOSED:
            for near in (0, HANDS, CHEST, CHEST | LEG):
                self.assertEqual(self.parts(near=near, far=HANDS, **state), near, state)
            for answer in (0, 1):
                self.assertEqual(self.moment(moment=answer, **state), answer, state)

    def test_the_moment_is_his(self):
        self.assertEqual(self.moment(moment=0), 1)
        self.assertEqual(self.moment(moment=0, defenders=()), 1)
        self.assertEqual(self.moment(moment=0, defenders=((1.0, 0, 1), (2.1, 0, 0))), 1)       # the near one is not on the field


class ImageTests(unittest.TestCase):
    def test_replay_and_refusals(self):
        retail = retail_xbe()
        self.assertEqual(catch.status(retail), "retail")
        done, receipt = catch.apply(retail)
        self.assertEqual((catch.status(done), space.status(done)), ("applied", "applied"))
        self.assertEqual(catch.apply(done)[0], done)
        image = XbeImage(done)
        for va in (0x1C6100, 0x1C6120, 0x1E6361, 0x1E6370, 0x1E6320, 0x1C6618, int(receipt["code_va"], 0) + 9):
            bad = bytearray(done); bad[image.offset(va, 1)] ^= 1
            self.assertEqual(catch.status(bytes(bad)), "foreign", hex(va))
            with self.assertRaises(ValueError):
                catch.apply(bytes(bad))

    def test_with_the_2026_quarterbacks(self):
        first, _ = passer.apply(retail_xbe())
        both, _ = catch.apply(first)
        self.assertEqual(passer.allocations(both), passer.allocations(first))
        self.assertEqual((passer.status(both), catch.status(both)), ("applied", "applied"))

    def test_it_stands_behind_the_menus_and_moves_nobody(self):
        # hotfix 81.1: the overturn routines are appended behind the quarterback's broken tackle
        # and, in hotfix 81.2, the suggested call and the career starter behind them
        from mod_editor.core import nfl2k5_career_starter as starter, nfl2k5_fantasy_pool as fantasy, nfl2k5_overturn_log as overturn_log, nfl2k5_suggested_call as suggested
        self.assertEqual(space.LATE_OWNERS[-6:], (catch.OWNER, qb_break.OWNER, overturn_log.OWNER, suggested.OWNER, starter.OWNER, fantasy.OWNER))
        union = space.dormant_union()[:-len(overturn_log.REQUESTS + suggested.REQUESTS + starter.REQUESTS + fantasy.REQUESTS)]
        self.assertEqual(union[-3:], catch.REQUESTS + qb_break.REQUESTS)
        union = union[:-2]
        key = lambda a: (a["owner"], a["kind"], a["va"] if a["owner"] == space.DIRECTORY_OWNER else a.get("owner_offset", 0))
        without = {key(a): a["va"] for a in space._scale_allocations(union[:-1])}
        whole = {key(a): a["va"] for a in space._scale_allocations(union)}
        self.assertEqual({k: v for k, v in whole.items() if k[0] != catch.OWNER}, without)

    def test_the_build_installs_it_last_with_the_catch_odds(self):
        text = Path(mod_build.__file__).read_text(encoding="utf-8")
        calls = [text.rindex(call) for call in ("    _apply_new_league(plan, target, receipt, progress)", "    _apply_open_catch(plan, target, receipt, progress)",
                                               "    _apply_small_y(target, receipt, progress)", '    _step("final_checks")')]
        self.assertEqual(calls, sorted(calls))


if __name__ == "__main__":
    unittest.main()
