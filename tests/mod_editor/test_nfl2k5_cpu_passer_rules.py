"""CPU passing rules of the CPU passer owner (b81): interception share, hands, pass misses and the hot read.

Each routine of the installed owner is executed from the pinned USA retail default.xbe (skipped when absent) with supplied
players; no game boot, rendered play or thrown ball. The played-game evidence is the full CPU against CPU panel recorded
in the module docstring.
"""
from pathlib import Path
import shutil
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_cpu_passer_rules as passer, nfl2k5_cpu_passer_rules_code as assembly
from mod_editor.core import nfl2k5_catch_snap_limit as snap_limit, nfl2k5_qb_accuracy as accuracy, nfl2k5_xbe_space as space
from tests.mod_editor._gnu_elf32_as import gnu_elf32_as
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe
from tests.mod_editor.test_nfl2k5_qb_spy_unicorn import Machine as SpyMachine, uc, x86
from tests.nfl2k5_cpu_ai_native import seed_rng


@unittest.skipUnless(uc is not None, "Unicorn is required for bounded instruction replay")
class HandsTests(unittest.TestCase):
    """The hands routine called as the contact pass 0x1C78D0 calls it: EAX the body parts of the player EBX that touch
    the ball, ESI the receiver-first flag; it answers in EDI."""

    HANDS = 0x420000

    @classmethod
    def setUpClass(cls):
        cls.payload, _ = passer.apply(retail_xbe())
        cls.code = passer.allocations(cls.payload)["code"]["va"] + assembly.LABELS["hands"]
        cls.pick = passer.allocations(cls.payload)["code"]["va"] + assembly.LABELS["pick"]
        cls.number = passer.allocations(cls.payload)["data"]["va"] + 0x0C
        cls.m = SpyMachine(cls.payload, patched=False)

    def touch(self, parts=HANDS, *, coverage=50, player=3, number=0x1234567, depth=500.0, kind=4, defense=True, cpu=True,
              human_offense=False, flag=0, club=None):
        """human_offense: a person threw this pass (bit 0 of its number); CLUB marks the passer's club, which must not matter."""
        m = self.m
        base = m.P + 0x800
        team, ball_, state, ratings, control = (base + 0x100 * i for i in range(5))
        m.u32(0xE60280, team); m.u32(0xE60284, team + 0x40 if defense else team + 0x80)
        m.u32(team + 0x30, int(not human_offense if club is None else club))
        m.u32(0xE602C0, kind)
        m.u32(self.number, number & ~1 | human_offense)
        m.u32(0xE602EC, ball_); m.f32(ball_ + 0x18, 1000.0); m.u32(m.P + 0x18, state); m.f32(state + 0x38, 1000.0 - depth)
        m.u32(m.P + 0x38, team + 0x40); m.u32(m.P + 0x3C, ratings); m.u32(m.P + 0x0C, control)
        m.u32(control, 0xFFFFFFFF if cpu else 0)
        m.uc.mem_write(m.P + 0x2E, bytes([player])); m.uc.mem_write(ratings + 0x3E, bytes([coverage]))
        for name, value in (("ESP", m.STACK - 0x100), ("EAX", parts), ("EBX", m.P), ("ECX", 0x1111), ("EDX", 0x2222),
                            ("ESI", flag), ("EDI", 0x4444), ("EBP", 0x6789)):
            m.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
        m.u32(m.STACK - 0x100, m.SOURCE)
        m.uc.emu_start(self.code, m.SOURCE, timeout=20_000_000, count=200)
        for name, value in (("ESP", m.STACK - 0xFC), ("EBX", m.P), ("ECX", 0x1111), ("EDX", 0x2222), ("ESI", flag),
                            ("EBP", 0x6789)):
            self.assertEqual(m.uc.reg_read(getattr(x86, "UC_X86_REG_" + name)), value, name)
        return m.uc.reg_read(x86.UC_X86_REG_EDI)

    def catching(self, parts, *, left=0.1, action=5, hands=2, one_hand=False, offense=True, kind=4, flag=0, person=False):
        """The contact mask of an offensive player whose planned catch is LEFT seconds away."""
        m = self.m
        base = m.P + 0x800
        team, anim, clip, action_, control = (base + 0x200 * i for i in range(5))
        m.u32(0xE60280, team if offense else team + 0x80); m.u32(0xE60284, team + 0x40); m.u32(0xE602C0, kind)
        m.u32(m.P + 0x38, team); m.u32(m.P + 0x10, anim); m.u32(anim + 4, action_); m.u32(action_, action << 24)
        m.u32(m.P + 0x0C, control); m.u32(control, 0 if person else 0xFFFFFFFF); m.u32(team + 0x30, int(person))
        m.u32(anim + 0xD0, clip); m.u32(clip + 4, hands << 10 | (0x400000 if one_hand else 0)); m.f32(clip + 0x4C, 0.2)
        m.f32(anim + 0xE4, 0.4); m.f32(anim + 8, 0.6 - left)
        esp = m.STACK - 0x200
        m.u32(esp, m.SOURCE)
        for name, value in (("ESP", esp), ("EBX", m.P), ("EAX", parts), ("ESI", flag), ("EDI", 0x99), ("ECX", 0x1111),
                            ("EDX", 0x2222)):
            m.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
        m.uc.emu_start(self.code, m.SOURCE, timeout=20_000_000, count=300)
        for name, value in (("ESP", esp + 4), ("EBX", m.P), ("ESI", flag), ("ECX", 0x1111), ("EDX", 0x2222)):
            self.assertEqual(m.uc.reg_read(getattr(x86, "UC_X86_REG_" + name)), value, name)
        return m.uc.reg_read(x86.UC_X86_REG_EDI)

    HEAD, BODY = 0x1000, 0x601

    def test_a_ball_on_his_arms_or_chest_counts_like_in_his_hands(self):
        """Inside the catch window; before it, and on his legs, the ball goes on."""
        for person in (False, True):
            for action in (5, 6, 7):
                full = self.catching(0x7BC000, action=action, person=person)
                self.assertTrue(full & self.HANDS)
                for parts in (self.HEAD, self.BODY, 0x200, 0x4000):
                    self.assertIn(self.catching(parts, action=action, person=person), (full, parts & full), hex(parts))
                    self.assertTrue(self.catching(parts, action=action, person=person), hex(parts))
                    self.assertEqual(self.catching(parts, left=0.3, action=action, person=person), 0)
                self.assertEqual(self.catching(0x21, action=action, person=person), 0)
                self.assertEqual(self.catching(self.HANDS | self.BODY, action=action, person=person), self.HANDS)

    def test_a_receivers_hands_count_inside_the_native_window_only(self):
        self.assertEqual(self.catching(self.HANDS, left=0.14), self.HANDS)
        self.assertEqual(self.catching(self.HANDS, left=-0.14), self.HANDS)
        self.assertEqual(self.catching(self.HANDS, left=0.16), 0)                    # early: the ball goes on
        self.assertEqual(self.catching(0x400000, hands=0), 0x3C000)                 # his other arm counts like the catching one
        self.assertEqual(self.catching(0x20000, hands=0, one_hand=True), 0x20000)
        for parts in (self.HANDS, self.HEAD, self.BODY):
            self.assertEqual(self.catching(parts, left=-0.16), parts)                # over: retail

    def test_receivers_without_a_catch_motion_and_other_balls_are_retail(self):
        for case in (dict(action=1), dict(action=8), dict(kind=3), dict(offense=False)):
            for parts in (self.HEAD, self.BODY, 0):
                self.assertEqual(self.catching(parts, left=0.3, **case), parts, case)
        self.assertEqual(self.catching(0x85400, action=1, flag=1), 0x400)

    def caught(self, chance, *, roll=0.5, slider=0.5, number=0x1234567, player=3, **case):
        """The compare after the catch roll: True where the native code goes on to the catch."""
        self.touch(number=number, player=player, **case)                                         # sets up the players
        m = self.m
        esp = m.STACK - 0x200
        m.f32(0xE6020C, slider)
        m.f32(m.SOURCE + 0x40, roll)
        m.uc.mem_write(m.SOURCE + 0x100, bytes.fromhex("d905") + struct.pack("<I", m.SOURCE + 0x40) + b"\xf4")
        m.uc.emu_start(m.SOURCE + 0x100, m.SOURCE + 0x106, count=10)                             # ST0 = the scaled roll
        top = (m.uc.reg_read(x86.UC_X86_REG_FPSW) >> 11) & 7
        m.u32(esp, m.SOURCE); m.f32(esp + 4 + 0x14, chance)
        for name, value in (("ESP", esp), ("EBX", m.P), ("ECX", 0x1111), ("EDX", 0x2222)):
            m.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
        m.uc.emu_start(self.pick, m.SOURCE, timeout=20_000_000, count=200)
        self.assertEqual((m.uc.reg_read(x86.UC_X86_REG_FPSW) >> 11) & 7, (top + 1) & 7)          # the roll is popped
        for name, value in (("ESP", esp + 4), ("EBX", m.P), ("ECX", 0x1111), ("EDX", 0x2222)):
            self.assertEqual(m.uc.reg_read(getattr(x86, "UC_X86_REG_" + name)), value, name)
        ah = (m.uc.reg_read(x86.UC_X86_REG_EAX) >> 8) & 5
        return bin(ah).count("1") % 2 == 1                                                       # native: jp = no catch

    NUMBERS = [(i * 0x2F0B1C35 + 77) & 0xFFFFFFFF for i in range(60)]

    def share(self, chance, **case):
        return sum(self.caught(chance, number=n, player=p, **case) for n in self.NUMBERS for p in range(11)) / 660

    def test_interception_chance_is_the_same_however_often_it_is_asked(self):
        for human, factor in ((False, passer.PICK_CPU), (True, passer.PICK_PERSON)):
            for chance in (0.1, 0.3):
                self.assertAlmostEqual(self.share(chance, human_offense=human), chance * 0.5 * factor, delta=0.06)
        for number in self.NUMBERS[:12]:                                    # the native roll no longer matters
            self.assertEqual(len({self.caught(0.2, number=number, roll=x) for x in (0.01, 0.4, 2.0)}), 1)

    def test_interception_slider(self):
        self.assertEqual(self.share(0.5, slider=0.0), 0)
        self.assertAlmostEqual(self.share(0.1, slider=1.0), 0.1 * passer.PICK_CPU, delta=0.06)

    def test_receivers_and_loose_balls_keep_the_native_roll(self):
        for case in (dict(defense=False), dict(kind=3)):
            self.assertTrue(self.caught(0.1, roll=0.09, **case), case)
            self.assertFalse(self.caught(0.1, roll=0.11, **case), case)

    def through(self, coverage=50, **case):
        return sum(self.touch(coverage=coverage, player=p, number=n, **case) == 0
                   for n in self.NUMBERS for p in range(11)) / 660

    def test_chance_follows_coverage(self):
        for coverage in (30, 60, 95):
            self.assertAlmostEqual(self.through(coverage), (260 - coverage) / 256, delta=0.06)

    def test_both_arms_from_the_shoulder_down_and_the_helmet(self):
        for part in (0x1000, 0x4000, 0x8000, 0x10000, 0x20000, 0x80000, 0x100000, 0x200000, 0x400000):
            self.assertAlmostEqual(self.through(50, parts=part), 210 / 256, delta=0.06, msg=hex(part))

    def test_a_persons_pass_only_at_the_line(self):
        self.assertAlmostEqual(self.through(human_offense=True, depth=200.0), 160 / 256, delta=0.06)
        self.assertAlmostEqual(self.through(human_offense=True, depth=-200.0), 160 / 256, delta=0.06)
        self.assertEqual(self.through(human_offense=True, depth=300.0), 0)

    def test_everything_else_is_retail(self):
        for case in (dict(defense=False), dict(cpu=False), dict(human_offense=True), dict(kind=3), dict(parts=0x600)):
            parts = case.get("parts", self.HANDS)
            self.assertEqual({self.touch(number=n, **case) for n in self.NUMBERS}, {parts}, case)
        self.assertEqual({self.touch(self.HANDS | 0x400, coverage=0, number=n) for n in self.NUMBERS}
                         - {self.HANDS | 0x400}, {0x400})                   # his body still stops it
        self.assertEqual(self.touch(0x85400, flag=1), 0x400)                # the replaced native mask


@unittest.skipUnless(uc is not None, "Unicorn is required for bounded instruction replay")
class ReachTests(unittest.TestCase):
    """Both reach sites run from the native null-team test to the first instruction after the constant."""

    SITES = ((0x1E5CA8, 0x1E5CC3, "EAX", 0x2C), (0x1E690F, 0x1E6924, "ESI", 8))

    @classmethod
    def setUpClass(cls):
        cls.retail = SpyMachine(retail_xbe(), patched=False)
        payload = passer.apply(retail_xbe())[0]
        cls.number = passer.allocations(payload)["data"]["va"] + 0x0C
        cls.m = SpyMachine(payload, patched=False)

    def reach(self, m, site, *, person, offense=True, kind=4, null=False, speed=(0.0, 0.0), threw=False):
        start, end, register, slot = site
        team, esp = m.P + 0x800, m.STACK - 0x200
        if m is self.m:
            m.u32(self.number, 0x1234560 | threw)
        m.u32(team + 0x30, 1 if person else 0); m.u32(0xE60280, team if offense else team + 0x80); m.u32(0xE602C0, kind)
        spot, frame = m.P + 0x900, m.STACK - 0x80
        m.u32(m.P + 0x18, spot); m.f32(spot + 0x40, speed[0]); m.f32(spot + 0x48, speed[1])
        m.u32(esp + 0x10, m.P); m.u32(frame + 8, m.P); m.uc.reg_write(x86.UC_X86_REG_EBP, frame)
        m.uc.reg_write(x86.UC_X86_REG_EBX, 0); m.uc.reg_write(x86.UC_X86_REG_EDX, 0x2222)
        m.uc.reg_write(getattr(x86, "UC_X86_REG_" + register), 0 if null else team)
        m.uc.reg_write(x86.UC_X86_REG_ESP, esp); m.f32(esp + slot, -1.0)
        m.uc.emu_start(start, end, timeout=20_000_000, count=60)
        self.assertEqual((m.uc.reg_read(x86.UC_X86_REG_ESP), m.uc.reg_read(x86.UC_X86_REG_EDX)), (esp, 0x2222))
        return struct.unpack("<f", m.uc.mem_read(esp + slot, 4))[0]

    def test_an_offense_reaches_for_its_own_pass(self):
        for site in self.SITES:
            for club in (False, True):                                      # who threw it counts, not whose club it is
                self.assertAlmostEqual(self.reach(self.m, site, person=club), passer.CATCH_REACH, places=3)
                self.assertAlmostEqual(self.reach(self.m, site, person=club, threw=True), passer.CATCH_REACH_PERSON, places=3)

    def test_everybody_else_is_retail(self):
        for site in self.SITES:
            for case in (dict(offense=False), dict(kind=3), dict(null=True)):
                for person in (False, True):
                    self.assertEqual(self.reach(self.m, site, person=person, **case),
                                     self.reach(self.retail, site, person=person, **case), (site, case, person))


@unittest.skipUnless(uc is not None, "Unicorn is required for bounded instruction replay")
class MissTests(unittest.TestCase):
    """The miss routine called as the accuracy routine 0x2D9700 calls it, with the native random numbers."""

    @classmethod
    def setUpClass(cls):
        cls.payload, _ = passer.apply(retail_xbe())
        cls.code = passer.allocations(cls.payload)["code"]["va"] + assembly.LABELS["miss"]
        cls.m = SpyMachine(cls.payload, patched=False)

    def throws(self, rating, yards, *, native=0.0, cpu=True, rushed=True, count=200, depth=20, cover=1):
        m, out = self.m, []
        b = m.P + 0x900
        control, qpos, team, rush, rpos, target, line, man, mpos = (b + 0xC0 * i for i in range(9))
        frame, esp = m.STACK - 0x80, m.STACK - 0x200
        seed_rng(m, 5)
        m.uc.mem_write(b, bytes(0x800))
        m.u32(m.P + 0x0C, control); m.u32(control, 0xFFFFFFFF if cpu else 0); m.u32(m.P + 0x18, qpos)
        m.u32(0xE60280, 0xE5FC60); m.u32(0xE60284, team); m.u32(team + 4, rush); m.u32(rush + 0x18, rpos)
        m.f32(rpos + 0x38, 200.0 if rushed else 2000.0); m.f32(rpos + 0x48, -400.0)
        for _ in range(count):
            m.f32(target + 4, 150.0); m.f32(target + 8, 300.0 + 91.44 * depth); m.u32(frame + 0x14, target)
            m.u32(0xE602EC, line); m.f32(line + 0x18, 300.0); m.u32(frame + 8, man); m.u32(man + 0x18, mpos)
            m.f32(mpos + 0x30, 91.44 * cover); m.f32(mpos + 0x38, 200.0 if rushed else 2000.0)
            m.u32(esp, m.SOURCE); m.f32(esp + 4 + 0x14, native); m.f32(esp + 4 + 0x30, rating)
            m.u32(esp + 4 + 0x54, 0x1234); m.f32(frame + 0xC, yards * 91.44)
            for name, value in (("ESP", esp), ("EDI", m.P), ("ESI", 0x777), ("EBP", frame), ("EBX", 0x5555)):
                m.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
            m.uc.emu_start(self.code, m.SOURCE, timeout=20_000_000, count=600)
            for name, value in (("ESP", esp + 4), ("EDI", m.P), ("EBP", frame), ("EBX", 0x5555), ("EAX", 0xE5FC60)):
                self.assertEqual(m.uc.reg_read(getattr(x86, "UC_X86_REG_" + name)), value, name)
            f = lambda a: struct.unpack("<f", m.uc.mem_read(a, 4))[0]
            out.append((f(esp + 4 + 0x14), m.uc.reg_read(x86.UC_X86_REG_ESI) & 0xFFFF,
                        struct.unpack("<I", m.uc.mem_read(esp + 4 + 0x54, 4))[0], round(f(target + 4) - 150.0, 1)))
        return out

    @staticmethod
    def widest(rating, yards):
        share = passer.MISS_TYPICAL + passer.MISS_SLOPE * (passer.TYPICAL_ACCURACY - rating)
        return 91.44 * yards * min(passer.MISS_LIMIT, max(0.0, share))

    def test_misses_grow_with_distance_and_shrink_with_the_rating(self):
        for rating in (0.55, 0.75, 0.8, 0.94, 0.98):
            for yards in (10, 30):
                for rushed in (True, False):
                    widest = self.widest(rating, yards if rushed else max(0, yards - passer.MISS_FREE))
                    misses = [t[0] for t in self.throws(rating, yards, rushed=rushed)]
                    self.assertLessEqual(max(misses), widest * 1.0001)
                    self.assertAlmostEqual(sum(misses) / len(misses), widest / 2, delta=widest * 0.1)

    def test_a_lapse_is_a_poor_throw_and_not_a_wild_one(self):
        """A failed Consistency roll (0x17AB6F) takes 0.5 off his accuracy for the play: he misses like the weakest starters."""
        for rating in (0.46, 0.32):
            misses = [t[0] for t in self.throws(rating, 20)]
            self.assertLessEqual(max(misses), 91.44 * 20 * passer.MISS_LIMIT * 1.0001)
        self.assertEqual(max(t[0] for t in self.throws(1.0, 30)), 0.0)

    def test_an_open_man_underneath_is_hit_by_everyone_with_time(self):
        self.assertEqual({t[0] for t in self.throws(0.5, 12, rushed=False)}, {0.0})

    def test_nobody_misses_an_open_man_near_the_line_with_time(self):
        for depth in (-14.9, 3, 14.9):
            self.assertEqual({t[0] for t in self.throws(0.5, 28, rushed=False, depth=depth, cover=3.01)}, {0.0})
        for case in (dict(depth=15.1, cover=9), dict(depth=5, cover=2.99), dict(depth=5, cover=9, rushed=True)):
            self.assertGreater(max(t[0] for t in self.throws(0.5, 28, **{"rushed": False, **case})), 100, case)

    def test_half_long_and_high_half_short_or_behind(self):
        out = self.throws(0.7, 25)
        long = [t for t in out if t[1] == 0x777]
        self.assertTrue(70 < len(long) < 130)
        for miss, turn, clamp, high in out:
            self.assertEqual((turn, clamp), (0x777, 0) if high else (0x8777, 0))
            if high:
                self.assertAlmostEqual(high, miss * passer.MISS_HIGH, delta=0.1)

    def test_a_wider_native_miss_and_a_person_stay_retail(self):
        self.assertEqual(set(self.throws(0.8, 10, native=5000.0)), {(5000.0, 0x777, 0x1234, 0.0)})
        self.assertEqual(set(self.throws(0.5, 30, cpu=False)), {(0.0, 0x777, 0x1234, 0.0)})

    def test_the_pass_remembers_who_threw_it(self):
        number = passer.allocations(self.payload)["data"]["va"] + 0x0C
        for cpu in (True, False):
            for count in range(1, 9):
                self.throws(0.8, 10, cpu=cpu, count=count)
                self.assertEqual(struct.unpack("<I", self.m.uc.mem_read(number, 4))[0] & 1, int(not cpu))


@unittest.skipUnless(uc is not None, "Unicorn is required for bounded instruction replay")
class HotReadTests(unittest.TestCase):
    """The hot read called from the QB tick site 0x19BF19: one rusher, five receivers in the read grid."""

    GRID, OPEN = 0xBE4820, 1.0

    @classmethod
    def setUpClass(cls):
        cls.payload, _ = passer.apply(retail_xbe())
        cls.code = passer.allocations(cls.payload)["code"]["va"] + assembly.LABELS["read_hot"]
        cls.m = SpyMachine(cls.payload, patched=False)

    def read(self, receivers, *, target=0, rusher=(200.0, -400.0), cpu=True, left=0.5, on_field=True):
        """receivers: (score, ready, looked at, window from now); returns (index of his target, state score, time left)."""
        m = self.m
        b = m.P + 0x1000
        qb, qpos, steer, state, team, rush, rpos = (b + 0x100 * i for i in range(7))
        men = [b + 0x800 + 0x40 * i for i in range(5)]
        flags = b + 0xC00                                          # ready receivers; flags + 0x800 the others
        m.uc.mem_write(b, bytes(0x2000))
        m.uc.mem_write(self.GRID, bytes(5 * 0xA0))
        m.u32(qb + 0x0C, steer); m.u32(qb + 0x18, qpos); m.u32(steer, 0xFFFFFFFF if cpu else 0)
        m.u32(0xE602EC, b + 0x700); m.u32(0xE6029C, b + 0x740); m.f32(b + 0x750, 10.0)   # past the time he holds the ball
        m.u32(0xE60284, team); m.u32(team + 4, rush)
        m.u32(rush + 0x18, rpos); m.u32(rush + 0x48, 0 if on_field else 1)
        m.f32(rpos + 0x38, rusher[0]); m.f32(rpos + 0x48, rusher[1])
        for ready_ in (0, 1):
            m.u32(flags + 0x800 * (1 - ready_) + 0x420, 0x20000 * ready_)
        for i, (score, ready_, seen, window) in enumerate(receivers):
            row = self.GRID + 0xA0 * i
            m.u32(men[i] + 0x20, flags + 0x800 * (1 - ready_))
            m.u32(row, men[i]); m.u32(row + 8, seen); m.u32(row + 0x10, 1)
            for k in range(4):
                m.f32(row + 0x20 + 0x20 * k + 0x10, 0.8 + (window if k == 1 else 9.0))
                m.f32(row + 0x20 + 0x20 * k + 0x14, score if k == 1 else score + 1)
                m.f32(row + 0x20 + 0x20 * k, 100.0 * i + k)
        m.u32(state + 0x40, men[target]); m.f32(state + 0x44, 1.0); m.f32(state + 0x60, left)
        esp = m.STACK - 0x200
        m.u32(esp, m.SOURCE); m.u32(esp + 4 + 0x18, men[target]); m.u32(esp + 4 + 0x28, state)
        for name, value in (("ESP", esp), ("EDI", qb), ("EBX", 0x5555), ("EBP", 0x6789), ("ESI", 0)):
            m.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
        stub = m.SOURCE + 0x200                                    # the ball flight 0x1995A0 answers 0.8 s here
        m.f32(stub + 0x20, 0.8)
        m.uc.mem_write(stub, bytes.fromhex("d905") + struct.pack("<I", stub + 0x20) + bytes.fromhex("c20400"))
        hook = m.uc.hook_add(uc.UC_HOOK_CODE, lambda u, *_: u.reg_write(x86.UC_X86_REG_EIP, stub), begin=0x1995A0, end=0x1995A0)
        try:
            m.uc.emu_start(self.code, m.SOURCE, timeout=20_000_000, count=4000)
        finally:
            m.uc.hook_del(hook)
        for name, value in (("ESP", esp + 4), ("EDI", qb), ("EBX", 0x5555), ("EBP", 0x6789)):
            self.assertEqual(m.uc.reg_read(getattr(x86, "UC_X86_REG_" + name)), value, name)
        now = struct.unpack("<I", m.uc.mem_read(state + 0x40, 4))[0]
        self.assertEqual(m.uc.reg_read(x86.UC_X86_REG_ESI), now)
        return men.index(now), *(round(struct.unpack("<f", m.uc.mem_read(state + o, 4))[0], 3) for o in (0x44, 0x60, 0x20))

    WAIT = (1.2, 0, 1, 0.0)                                        # the receiver he waits for: not ready

    def test_takes_the_best_ready_receiver_he_has_looked_at(self):
        men = [self.WAIT, (0.8, 1, 1, 0.1), (1.0, 1, 1, -0.2), (1.1, 1, 0, 0.0), (1.1, 1, 1, 2.0)]
        self.assertEqual(self.read(men), (2, 1.0, -0.01, 201.0))

    def test_retail_without_a_close_rusher_or_a_good_receiver_and_for_a_person(self):
        men = [self.WAIT, (1.0, 1, 1, 0.0), self.WAIT, self.WAIT, self.WAIT]
        same = (0, 1.0, 0.5, 0.0)
        self.assertEqual(self.read(men)[0], 1)
        for case in (dict(rusher=(600.0, -900.0)), dict(rusher=(300.0, -100.0)), dict(rusher=(300.0, 500.0)), dict(cpu=False),
                     dict(on_field=False)):
            self.assertEqual(self.read(men, **case), same, case)
        self.assertEqual(self.read([self.WAIT, (0.7, 1, 1, 0.0)] + [self.WAIT] * 3), same)

    def test_his_own_ready_receiver_keeps_the_native_throw(self):
        men = [(0.9, 1, 1, 0.0), (1.2, 1, 1, 0.0), self.WAIT, self.WAIT, self.WAIT]
        self.assertEqual(self.read(men, left=-0.01), (0, 1.0, -0.01, 0.0))


@unittest.skipUnless(uc is not None, "Unicorn is required for bounded instruction replay")
class HoldTests(unittest.TestCase):
    """Whether he passes up his windows, called as the hot read calls it: EDI the QB, EBP his task state."""

    @classmethod
    def setUpClass(cls):
        cls.payload, _ = passer.apply(retail_xbe())
        cls.code = passer.allocations(cls.payload)["code"]["va"] + assembly.LABELS["holds"]
        cls.number = passer.allocations(cls.payload)["data"]["va"] + 0x0C
        cls.m = SpyMachine(cls.payload, patched=False)

    def holds(self, number, clock, *, cpu=True, target=True, depth=900.0, rusher=(2000.0, 0.0), direction=1.0):
        m = self.m
        b = m.P + 0x1000
        qb, qpos, steer, state, defense, rush, rpos, play, offense, side, way = (b + 0x100 * i for i in range(11))
        m.uc.mem_write(b, bytes(0x2000))
        m.u32(qb + 0x0C, steer); m.u32(steer, 0xFFFFFFFF if cpu else 0); m.u32(qb + 0x18, qpos)
        m.u32(state + 0x40, b if target else 0); m.f32(state + 0x28, 1000.0 + depth * direction)
        m.u32(0xE602EC, play); m.f32(play + 0x18, 1000.0); m.u32(self.number, number)
        m.u32(0xE6029C, play + 0x40); m.f32(play + 0x50, clock)
        m.u32(0xE60280, offense); m.u32(offense + 8, side); m.u32(side + 0xC, way); m.f32(way + 4, direction)
        m.u32(0xE60284, defense); m.u32(defense + 4, rush); m.u32(rush + 0x18, rpos)
        m.f32(rpos + 0x38, rusher[0]); m.f32(rpos + 0x48, rusher[1])
        esp = m.STACK - 0x200
        m.u32(esp, m.SOURCE)
        for name, value in (("ESP", esp), ("EDI", qb), ("EBP", state), ("EBX", 0x5555), ("ESI", 0)):
            m.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
        m.uc.emu_start(self.code, m.SOURCE, timeout=20_000_000, count=4000)
        for name, value in (("ESP", esp + 4), ("EDI", qb), ("EBP", state), ("EBX", 0x5555)):
            self.assertEqual(m.uc.reg_read(getattr(x86, "UC_X86_REG_" + name)), value, name)
        return m.uc.reg_read(x86.UC_X86_REG_EAX)

    PLAYS = [i * 0x01234567 & 0xFFFFFFFF for i in range(600)]

    def test_the_share_of_plays_and_the_moment_he_starts_to_throw(self):
        at = {t: sum(self.holds(n, t) for n in self.PLAYS) / len(self.PLAYS) for t in (0.5, 2.3, 3.2, 4.1)}
        self.assertAlmostEqual(at[0.5], passer.HOLD_SHARE, delta=0.04)
        self.assertEqual(at[0.5], at[2.3])
        self.assertAlmostEqual(at[3.2], passer.HOLD_SHARE / 2, delta=0.04)
        self.assertEqual(at[4.1], 0)

    def test_not_for_a_person_a_close_rusher_or_a_throw_behind_the_line(self):
        number = next(n for n in self.PLAYS if self.holds(n, 1.0))
        self.assertEqual(self.holds(number, 1.0, direction=-1.0), 1)
        for case in (dict(cpu=False), dict(target=False), dict(depth=-200.0), dict(depth=-200.0, direction=-1.0),
                     dict(rusher=(200.0, -500.0))):
            self.assertEqual(self.holds(number, 1.0, **case), 0, case)


@unittest.skipUnless(uc is not None, "Unicorn is required for bounded instruction replay")
class StayInPlaceTests(unittest.TestCase):
    """The end of the tick without a receiver, 0x19B9B1 to 0x19B9C8, with the native pocket movement 0x198860 in it."""

    @classmethod
    def setUpClass(cls):
        cls.retail = SpyMachine(retail_xbe(), patched=False)
        cls.ours = SpyMachine(passer.apply(retail_xbe())[0], patched=False)

    @staticmethod
    def moves(m, danger):
        """(the new pocket pressure, his stick) after one tick with this danger from his left."""
        b = m.P + 0x1000
        qb, anim, qpos, steer, play, offense, side, way = (b + 0x800 * i for i in range(8))
        m.uc.mem_write(b, bytes(0x4000))
        m.u32(qb + 0x20, anim); m.u32(qb + 0x18, qpos); m.u32(qb + 0x0C, steer); m.u32(steer, 0xFFFFFFFF)
        m.f32(qpos + 0x38, 700.0); m.u32(0xE602EC, play); m.f32(play + 0x18, 1000.0)
        m.u32(0xE6029C, play + 0x40); m.f32(play + 0x50, 1.5); m.f32(0xBE47C0, 0.0)
        m.u32(0xE60280, offense); m.u32(offense + 8, side); m.u32(side + 0xC, way); m.f32(way + 4, 1.0)
        ebp = m.STACK - 0x200
        m.u32(ebp - 0x18, 0x4000); m.f32(ebp - 0x14, danger); m.u32(ebp - 0x10, 0)
        for name, value in (("ESP", ebp - 0x100), ("EBP", ebp), ("ESI", qb), ("EDI", 0x4444), ("EBX", 0x5555)):
            m.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
        m.uc.emu_start(0x19B9B1, 0x19B9CE, timeout=20_000_000, count=2000)
        for name, value in (("ESP", ebp - 0x100), ("EBP", ebp), ("ESI", qb), ("EDI", 0x4444), ("EBX", 0x5555)):
            assert m.uc.reg_read(getattr(x86, "UC_X86_REG_" + name)) == value, name
        return tuple(struct.unpack("<f", bytes(m.uc.mem_read(at, 4)))[0] for at in (0xBE47C0, steer + 0x10))

    def test_without_a_receiver_he_leaves_his_spot_only_from_a_real_danger(self):
        for danger in (0.75, 0.9):
            self.assertAlmostEqual(self.moves(self.retail, danger)[1], danger, places=5)
            self.assertEqual(self.moves(self.ours, danger), (0.0, 0.0))
        for danger in (0.95, 1.0):
            self.assertEqual(self.moves(self.ours, danger), self.moves(self.retail, danger))
            self.assertAlmostEqual(self.moves(self.ours, danger)[1], danger, places=5)
        self.assertEqual(self.moves(self.ours, 0.3), self.moves(self.retail, 0.3))


@unittest.skipUnless(uc is not None, "Unicorn is required for bounded instruction replay")
class AimLimitTests(unittest.TestCase):
    """The aim limit at the end of the lead solver (0x2DAED8): the target [ESP+0x50], the flight time [ESP+0x28]."""

    YD = 91.44

    @classmethod
    def setUpClass(cls):
        cls.payload, _ = passer.apply(retail_xbe())
        cls.code = passer.allocations(cls.payload)["code"]["va"] + assembly.LABELS["lead"]
        cls.m = SpyMachine(cls.payload, patched=False)

    def aim(self, spot, *, speed=(0.0, 0.0), seconds=1.5, person=False, receiver=True, club=False):
        """yards: the receiver at (10, 20), the planned SPOT relative to him; returns the spot after the limit."""
        m, yd = self.m, self.YD
        b = m.P + 0x1000
        offense, man, body, frame, qb, control = (b + 0x100 * i for i in range(6))
        m.uc.mem_write(b, bytes(0x600))
        m.u32(0xE60280, offense); m.u32(offense + 0x30, int(club))
        m.u32(qb + 0x0C, control); m.u32(control, 0 if person else 0xFFFFFFFF)
        m.u32(frame + 0x34, man if receiver else 0); m.u32(man + 0x18, body)
        for i, value in enumerate((10 * yd, 0.0, 20 * yd, 1.0)):
            m.f32(body + 0x30 + 4 * i, value)
        m.f32(body + 0x40, speed[0] * yd); m.f32(body + 0x48, speed[1] * yd)
        esp = (m.STACK - 0x400) & ~0xF
        for i, value in enumerate(((10 + spot[0]) * yd, 0.0, (20 + spot[1]) * yd, 1.0)):
            m.f32(esp + 4 + 0x50 + 4 * i, value)
        m.f32(esp + 4 + 0x28, seconds)
        m.u32(esp + 4 + 4, qb)                                     # the solver's saved ESI
        m.u32(esp, m.SOURCE)
        keep = (("EBX", 0x5555), ("EBP", frame), ("ESI", 0x77), ("EDI", 0x88))
        for name, value in (("ESP", esp), *keep):
            m.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
        m.uc.emu_start(self.code, m.SOURCE, timeout=20_000_000, count=300)
        for name, value in (("ESP", esp), *keep):                  # the retail push replaces the return address
            self.assertEqual(m.uc.reg_read(getattr(x86, "UC_X86_REG_" + name)), value, name)
        self.assertEqual(bytes(m.uc.mem_read(esp, 4)), struct.pack("<f", 182.88))
        x, _, z = struct.unpack("<3f", m.uc.mem_read(esp + 4 + 0x50, 12))
        return round(x / yd - 10, 2), round(z / yd - 20, 2)

    def reach(self, speed, seconds):
        top = max(passer.RUN_TOP, abs(speed))
        toward = max(speed, 0.0)
        rise = min((top - toward) / passer.RUN_ACC, seconds)
        return toward * rise + passer.RUN_ACC * rise * rise / 2 + top * (seconds - rise)

    def test_a_spot_he_can_reach_is_not_moved(self):
        for spot, speed in (((0.0, 9.0), (0.0, 0.0)), ((6.0, 8.0), (4.0, 5.0)), ((0.0, 13.0), (0.0, 9.0)), ((0.0, 0.0), (0.0, 0.0))):
            self.assertEqual(self.aim(spot, speed=speed), spot)

    def test_a_spot_out_of_reach_moves_back_along_the_same_line(self):
        for spot, speed in (((0.0, 30.0), 0.0), ((0.0, 30.0), 6.0), ((0.0, 30.0), 9.5), ((0.0, -30.0), 0.0)):
            got = self.aim(spot, speed=(0.0, speed))
            self.assertEqual(got[0], 0.0)
            self.assertAlmostEqual(abs(got[1]), self.reach(speed if spot[1] > 0 else -speed, 1.5), delta=0.05)
            self.assertGreater(got[1] * spot[1], 0)
        x, z = self.aim((18.0, 24.0))
        self.assertAlmostEqual(x / z, 0.75, delta=0.01)
        self.assertAlmostEqual(self.aim((0.0, 30.0), seconds=0.3)[1], self.reach(0.0, 0.3), delta=0.05)

    def test_a_computer_passer_of_a_persons_club_aims_like_any_computer(self):
        for spot in ((0.0, 30.0), (18.0, 24.0), (0.0, -30.0)):
            self.assertEqual(self.aim(spot, club=True), self.aim(spot))
            self.assertNotEqual(self.aim(spot, club=True), spot)

    def test_a_persons_pass_and_a_pass_without_a_receiver_are_retail(self):
        for club in (False, True):
            self.assertEqual(self.aim((0.0, 30.0), person=True, club=club), (0.0, 30.0))
        self.assertEqual(self.aim((0.0, 30.0), receiver=False), (0.0, 30.0))


class NeighborTests(unittest.TestCase):
    def test_with_the_qb_accuracy_owner_in_either_order(self):
        seed, _ = space.apply(retail_xbe(), passer.REQUESTS + accuracy.REQUESTS, scaleout=True)
        one, two = accuracy.apply(passer.apply(seed)[0])[0], passer.apply(accuracy.apply(seed)[0])[0]
        self.assertEqual(one, two)
        self.assertEqual((passer.status(one), accuracy.status(one)), ("applied", "applied"))
        broken = bytearray(one)
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        broken[XbeImage(one).offset(0x2D9F76, 1)] ^= 1
        self.assertEqual((passer.status(bytes(broken)), accuracy.status(bytes(broken))), ("foreign", "foreign"))

    def test_with_the_checkdown_owner_in_either_order_and_its_read_curve_choice(self):
        from mod_editor.core import nfl2k5_cpu_passer_iq as checkdown
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        seed, _ = space.apply(retail_xbe(), checkdown.REQUESTS + passer.REQUESTS, scaleout=True)
        for faster in (True, False):
            one = passer.apply(checkdown.apply(seed, faster_reads=faster)[0])[0]
            self.assertEqual(one, checkdown.apply(passer.apply(seed)[0], faster_reads=faster)[0])
            self.assertEqual((passer.status(one), checkdown.status(one)), ("applied", "applied"))
            self.assertEqual(XbeImage(one).read(checkdown.DWELL_CURVE_VA, 44),
                             checkdown.DWELL_CURVE if faster else checkdown.RETAIL_DWELL_CURVE)
            self.assertEqual(checkdown.apply(one)[1]["status"], "already_applied")
            self.assertEqual("read_dwell_curve" in [e[0] for e in checkdown.normalized_sites(one)], faster)
        broken = bytearray(one)
        broken[XbeImage(one).offset(0x19BF1A, 1)] ^= 1
        self.assertEqual((passer.status(bytes(broken)), checkdown.status(bytes(broken))), ("foreign", "foreign"))

    def test_with_the_quarterback_reads_and_scrambles(self):
        from mod_editor.core import nfl2k5_cpu_qb_reads as reads, nfl2k5_cpu_scrambles as scrambles
        seed, _ = space.apply(retail_xbe(), scrambles.REQUESTS + reads.REQUESTS + passer.REQUESTS, scaleout=True)
        both = scrambles.apply(reads.apply(passer.apply(seed)[0], zone_windows=True, recheck=True, tiers=True)[0])[0]
        self.assertEqual((passer.status(both), reads.status(both), scrambles.status(both)), ("applied",) * 3)

    def test_appended_behind_every_owner_of_an_earlier_disc_it_moves_none(self):
        from mod_editor.core import nfl2k5_cpu_passer_iq as checkdown, nfl2k5_cpu_kick_range as kick_range
        seed, _ = space.apply(retail_xbe(), checkdown.REQUESTS + snap_limit.REQUESTS + kick_range.REQUESTS, scaleout=True)
        rows = lambda p: {(r["owner"], r["kind"]): (r["va"], r["size"]) for r in space.layout(p)["allocations"]}
        before, after = rows(seed), rows(passer.apply(seed)[0])
        self.assertEqual({k: after[k] for k in before}, before)
        self.assertEqual({k[0] for k in set(after) - set(before)}, {passer.OWNER})

    def test_presets_the_64_mb_edition_and_the_reason(self):
        from pathlib import Path as P
        from mod_editor.core import mod_build, nfl2k5_build_settings as settings, nfl2k5_memory_budget as budget
        self.assertIn("cpu_passer_rules", settings.FEATURE_KEYS)
        for name, preset in mod_build.PRESETS.items():
            self.assertIs(preset["cpu_passer_rules"], preset["cpu_passer_iq"], name)
        self.assertIn("beta 80", budget.REQUIRES_128["cpu_passer_rules"])
        self.assertIs(budget.recommended_64_profile(dict(cpu_passer_rules=True, cpu_passer_iq=True))["cpu_passer_rules"], False)
        self.assertNotIn("cpu_passer_iq", budget.recommended_64_profile(dict(cpu_passer_rules=True, cpu_passer_iq=True)))
        self.assertIs(mod_build.BuildPlan(P("a.iso"), P("b.iso")).cpu_passer_rules, False)

    def test_the_64_mb_set_of_every_preset_fits_without_the_2026_rules_and_the_reading_options(self):
        from mod_editor.core import mod_build, nfl2k5_memory_budget as budget
        for name, preset in mod_build.PRESETS.items():
            with self.subTest(name):
                # applied to the preset itself, and after choosing 64 MB has already turned the 128 MB options off
                for before in (preset, {**preset, "cpu_passer_rules": False}):
                    chosen = {**before, "console_memory": 64}
                    chosen.update(budget.recommended_64_profile(chosen))
                    self.assertFalse(chosen["cpu_passer_rules"])
                    self.assertFalse(any(chosen.get(f) for f in ("cpu_qb_zone_windows", "cpu_qb_recheck", "cpu_qb_tiers")))
                    self.assertTrue(budget.predict(chosen, 64)["fits"])

    @unittest.skipUnless(gnu_elf32_as(), "GNU as that writes ELF32 is required to reproduce the byte template")
    def test_assembler_reproduces_shipped_bytes(self):
        from nfl2k5_cpu_ai_assemble import template
        self.assertEqual((ROOT / "mod_editor/core/nfl2k5_cpu_passer_rules_code.py").read_text(encoding="utf-8"),
                         template(passer.OWNER))

    def test_with_the_catch_snap_limit_in_either_order(self):
        seed, _ = space.apply(retail_xbe(), passer.REQUESTS + snap_limit.REQUESTS, scaleout=True)
        for first, second in ((passer, snap_limit), (snap_limit, passer)):
            both = second.apply(first.apply(seed)[0])[0]
            self.assertEqual((passer.status(both), snap_limit.status(both)), ("applied", "applied"))


if __name__ == "__main__":
    unittest.main()
