"""Easier running for a person on called runs of a team on which a person controls a man (b81).

The hooked places are executed from the pinned USA retail default.xbe (skipped when absent) with supplied players; no game boot.
"""
from pathlib import Path
import struct
import sys
import unittest
import unittest.mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build, nfl2k5_carrier_burst as burst, nfl2k5_cpu_passer_rules as passer
from mod_editor.core import nfl2k5_momentum as momentum, nfl2k5_xbe_space as space
from mod_editor.core import nfl2k5_pass_protection as protection, nfl2k5_person_runs as runs, nfl2k5_run_blocking as blocking
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe
from tests.mod_editor.test_nfl2k5_qb_spy_unicorn import Machine as SpyMachine, uc, x86

CONTEST, RANDOM, SLIDERS, RATING, AVERAGE = 0x2D4250, 0x48B90, 0xAAB8C0, 0x17B010, 0x17B940


@unittest.skipUnless(uc is not None, "Unicorn is required for bounded instruction replay")
class BlockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.new, cls.old = (SpyMachine(p, patched=False) for p in (runs.apply(retail_xbe())[0], retail_xbe()))

    def situation(self, m, *, person=None, kind=4, offense=True):
        """Eleven men a side; ``person`` is the place of the controlled man in the list of the offense (or of the defense)."""
        base = 0x3080000
        teams = (base, base + 0x40)
        for t, team in enumerate(teams):
            men = [base + 0x100 + 0x40 * (11 * t + i) for i in range(11)]
            m.u32(team + 4, men[0])
            for i, man in enumerate(men):
                control = base + 0x1000 + 0x10 * (11 * t + i)
                m.u32(man + 0x30, men[i + 1] if i < 10 else 0); m.u32(man + 0x0C, control)
                m.u32(control, 0 if (i == person and t == (0 if offense else 1)) else 0xFFFFFFFF)
        m.u32(0xE60280, teams[0]); m.u32(0xE602BC, kind)

    OTHERS = (dict(), dict(person=3, kind=5), dict(person=0, kind=1), dict(person=5, offense=False))     # computer, pass, kick, defender

    def contest(self, m, marks, charged, charge, luck, *, ball=None, rating=0.0, asked=0x3091000, **state):
        """0x2D4250 for a blocker (first) and a defender: marks of the two teams, who has the charged move ready, how far the
        two are charged, the random number. ``ball``: which of the two teams has it, ``rating``: the answer of the rating getter,
        ``asked``: the return address (a block or a tackle)."""
        self.situation(m, **state)
        base = 0x3098000
        for t in (0, 1):
            team, man, body = base + 0x40 * t, base + 0x100 + 0x40 * t, base + 0x200 + 0x200 * t
            m.u32(team + 0x30, marks[t]); m.u32(man + 0x38, team); m.u32(man + 0x10, body)
            m.u32(body + 0x90, int(charged[t])); m.f32(body + 0x1B0, charge[t])
        if ball is not None:                    # his man is the last of the eleven, the controlled man before him stays
            team, man = base + 0x40 * ball, base + 0x100 + 0x40 * ball
            first = struct.unpack("<I", m.uc.mem_read(0x3080004, 4))[0]
            m.u32(team + 4, first); m.u32(first + 0x40 * 9 + 0x30, man); m.u32(man + 0x30, 0); m.u32(0xE60280, team)
            m.u32(man + 0x0C, 0x3098F00); m.u32(0x3098F00, 0xFFFFFFFF); m.u32(man + 0x3C, 0x3098E00 + ball)
        m.f32(0x3090000, luck); m.f32(0x3090004, rating)
        getter = bytes(m.uc.mem_read(RATING, 28))
        m.uc.mem_write(RATING, bytes.fromhex("890d0800090389150c000903d90504000903c20400"))     # keep ECX and EDX, fld rating, ret 4
        saved = bytes(m.uc.mem_read(RANDOM, 7))
        m.uc.mem_write(RANDOM, bytes.fromhex("d90500000903c3"))              # fld [0x3090000]; ret
        esp = m.STACK - 0x100
        behind = bytes(m.uc.mem_read(asked, 6))
        m.uc.mem_write(esp, struct.pack("<I", asked)); m.uc.mem_write(asked, bytes.fromhex("d91d10000903"))   # store it
        for name, value in dict(ESP=esp, ECX=base + 0x100, EDX=base + 0x140, EBX=1, EBP=2, ESI=3, EDI=4).items():
            m.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
        try:
            m.uc.emu_start(CONTEST, asked + 6, timeout=20_000_000, count=600)
        finally:
            m.uc.mem_write(RANDOM, saved); m.uc.mem_write(asked, behind); m.uc.mem_write(RATING, getter)
        self.assertEqual([m.uc.reg_read(getattr(x86, "UC_X86_REG_" + r)) - esp * (r == "ESP") for r in ("ESP", "EBX", "EBP", "ESI", "EDI")],
                         [4, 1, 2, 3, 4])
        return struct.unpack("<f", m.uc.mem_read(0x3090010, 4))[0]

    def test_a_contest_counts_as_between_two_computer_teams(self):
        cases = [(ready, (0.0, charge), luck) for ready in ((0, 0), (1, 0), (0, 1), (1, 1)) for charge in (0.0, 1.0) for luck in (.1, .9)]
        for ready, charge, luck in cases:
            even = self.contest(self.old, (0, 0), ready, charge, luck)
            self.assertEqual(even, ready[0] - ready[1])
            self.assertEqual(self.contest(self.new, (1, 0), ready, charge, luck, person=6), even)
            for state in self.OTHERS:
                for marks in ((1, 0), (0, 1), (0, 0), (1, 1)):
                    self.assertEqual(self.contest(self.new, marks, ready, charge, luck, **state),
                                     self.contest(self.old, marks, ready, charge, luck, **state), (marks, state))
        # the original: a charged man of the computer wins at random, whatever the person's blocker does
        self.assertEqual(self.contest(self.old, (1, 0), (0, 0), (0.0, 1.0), .1, person=6), -1.0)

    def test_the_persons_man_rolls_his_own_charged_move_by_his_rating(self):
        with unittest.mock.patch.multiple(runs, HOLD_SHARE=.5, BREAK_SHARE=.25):
            m = SpyMachine(runs.apply(retail_xbe())[0], patched=False)
        for asked, share, which in ((0x2303D9, .5, 0xF), (0x232D37, .5, 0xF), (0x14E0000, .5, 0xF),
                                    (0x1D9E57, .25, 0xC), (0x1DBCC2, .25, 0xC), (0x1DFE4A, .25, 0xC), (0x284608, .25, 0xC)):
            for ball in (0, 1):
                marks = (1 - ball, ball)
                for rating in (.2, 1.0):
                    for luck in (share * rating - .01, share * rating + .01):
                        for ready in ((0, 0), (1, 0), (0, 1), (1, 1)):
                            mine = list(ready); mine[ball] = int(ready[ball] or luck < share * rating)
                            m.u32(0x3090008, 0); m.u32(0x309000C, 0)
                            got = self.contest(m, marks, ready, (1.0, 1.0), luck, ball=ball, rating=rating, asked=asked, person=3)
                            self.assertEqual(got, mine[0] - mine[1], (hex(asked), ball, rating, luck, ready))
                            self.assertEqual(struct.unpack("<2I", m.uc.mem_read(0x3090008, 8)), (0x3098E00 + ball, which))
        for state in self.OTHERS:                                                   # nobody else rolls
            for ready in ((0, 0), (1, 0), (0, 1), (1, 1)):
                self.assertEqual(self.contest(m, (0, 0), ready, (1.0, 1.0), 0.0, rating=1.0, **state), ready[0] - ready[1], state)

    def average(self, m, which, column, **state):
        """0x17B940, the average of the sliders in the mask ECX."""
        self.situation(m, **state)
        esp = m.STACK - 0x100
        m.uc.mem_write(esp, struct.pack("<2I", 0x3091000, 1)); m.uc.mem_write(0x3091000, bytes.fromhex("d91d10000903"))
        for name, value in dict(ESP=esp, ECX=which, EDX=column, EBX=1, EBP=2, ESI=3, EDI=4).items():
            m.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
        m.uc.emu_start(AVERAGE, 0x3091006, timeout=20_000_000, count=600)
        self.assertEqual([m.uc.reg_read(getattr(x86, "UC_X86_REG_" + r)) - esp * (r == "ESP") for r in ("ESP", "EBX", "EBP", "ESI", "EDI")],
                         [8, 1, 2, 3, 4])
        return struct.unpack("<f", m.uc.mem_read(0x3090010, 4))[0]

    def test_the_average_behind_the_ratings_has_a_floor_only_on_a_persons_run(self):
        for low in (0.0, .25, .5, 1.0):
            for m in (self.new, self.old):
                for index in range(20):
                    m.f32(SLIDERS + 4 * index, (low if index >= 10 else .5) + index % 10 / 64)
            for which in (0x23F & 0x1E1, 0x23F, 0x1C0, 0x21E, 1):
                for column in (0, 1):
                    kept = self.average(self.old, which, column)
                    self.assertEqual(self.average(self.new, which, column, person=2), max(kept, runs.RATING_FLOOR) if column else kept)
                    for state in self.OTHERS:
                        self.assertEqual(self.average(self.new, which, column, **state), kept, state)

    def slider(self, m, site, column, **state):
        self.situation(m, **state)
        m.uc.reg_write(x86.UC_X86_REG_ESP, m.STACK - 0x100)
        m.uc.reg_write(x86.UC_X86_REG_ECX, 2 if site < 0x1E0000 else 1); m.uc.reg_write(x86.UC_X86_REG_EDX, column)
        behind = bytes(m.uc.mem_read(site + 5, 6))
        m.uc.mem_write(site + 5, bytes.fromhex("d91d10000903"))              # fstp [0x3090010]
        try:
            m.uc.emu_start(site, site + 11, timeout=20_000_000, count=400)
        finally:
            m.uc.mem_write(site + 5, behind)
        self.assertEqual(m.uc.reg_read(x86.UC_X86_REG_ESP), m.STACK - 0x100)
        return struct.unpack("<f", m.uc.mem_read(0x3090010, 4))[0]

    def test_the_two_sliders_have_a_floor_only_on_a_persons_run(self):
        for site, index, floor in ((0x231877, 1, runs.BLOCKING_FLOOR), (0x232263, 1, runs.BLOCKING_FLOOR), (0x1D91C5, 2, runs.RUNNING_FLOOR),
                                   (0x1D9EF2, 2, runs.RUNNING_FLOOR)):
            for column in (0, 1):
                for value in (0.0, .25, .75, 1.0, 2.5):
                    for m in (self.new, self.old):
                        for other in range(20):
                            m.f32(SLIDERS + 4 * other, 9.0)
                        m.f32(SLIDERS + 40 * column + 4 * index, value)
                    self.assertEqual(self.slider(self.new, site, column, person=1), max(value, floor))
                    for state in self.OTHERS:
                        self.assertEqual(self.slider(self.new, site, column, **state), value, state)

    def turn(self, m, marked, **state):
        """How far a defender has to turn away before he may free himself (0x230A00)."""
        self.situation(m, **state)
        for index in range(20):
            m.f32(SLIDERS + 4 * index, .75)
        blocker, defender, teams = 0x3098100, 0x3098140, (0x3098000, 0x3098040)
        m.u32(blocker + 0x38, teams[0]); m.u32(defender + 0x38, teams[1]); m.u32(teams[0] + 0x30, 0); m.u32(teams[1] + 0x30, marked)
        esp = m.STACK - 0x100
        m.uc.mem_write(esp, struct.pack("<3I", 0x3091000, blocker, defender))
        m.uc.reg_write(x86.UC_X86_REG_ESP, esp)
        m.uc.emu_start(0x230A00, 0x3091000, timeout=20_000_000, count=600)
        self.assertEqual(m.uc.reg_read(x86.UC_X86_REG_ESP), esp + 12)
        return m.uc.reg_read(x86.UC_X86_REG_EAX)

    def test_a_defender_has_to_turn_away_as_far_as_a_persons_own(self):
        far = self.turn(self.old, 1)
        self.assertEqual(far, 0x5555)
        self.assertLess(self.turn(self.old, 0, person=3), 0x4100)
        self.assertEqual(self.turn(self.new, 0, person=3), far)
        for state in self.OTHERS:
            for marked in (0, 1):
                self.assertEqual(self.turn(self.new, marked, **state), self.turn(self.old, marked, **state), state)


class ImageTests(unittest.TestCase):
    def test_replay_and_refusals(self):
        retail = retail_xbe()
        self.assertEqual(runs.status(retail), "retail")
        done, _ = runs.apply(retail)
        self.assertEqual(runs.status(done), "applied")
        again, second = runs.apply(done)
        self.assertEqual((again, second["status"]), (done, "already_applied"))
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        for va in (0x2316B0, 0x232210, 0x1D9EE0, 0x2D42F0, 0x1D91A0, 0x230A04, 0x17B8F4, 0x17B950, runs.allocation(done)["va"] + 3):
            bad = bytearray(done); bad[XbeImage(done).offset(va, 1)] ^= 1
            self.assertEqual(runs.status(bytes(bad)), "foreign", hex(va))

    def test_it_shares_the_block_code_with_the_two_blocking_options(self):
        first, _ = blocking.apply(retail_xbe())
        first, _ = protection.apply(first)
        first, _ = passer.apply(first)
        first, _ = burst.apply(first)
        done, _ = runs.apply(first)
        for module in (runs, blocking, protection, passer, burst):
            self.assertEqual(module.status(done), "applied", module.OWNER)
        self.assertEqual(blocking.apply(done)[1]["status"], "already_applied")
        self.assertEqual(protection.apply(done)[0], done)

    def test_it_shares_the_tackle_code_with_momentum(self):
        first, _ = space.apply(retail_xbe(), momentum.REQUESTS, scaleout=True)          # as in a 128 MB build
        first, _ = momentum.apply(first, momentum=50, momentum_contact=True)
        done, _ = runs.apply(first)
        self.assertEqual((momentum.status(done), runs.status(done)), ("applied", "applied"))
        self.assertEqual(momentum.apply(done)[0], done)
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        bad = bytearray(done); bad[XbeImage(done).offset(0x1D9EF3, 1)] ^= 1
        self.assertEqual(momentum.status(bytes(bad)), "foreign")

    def test_presets(self):
        for name, preset in mod_build.PRESETS.items():
            self.assertIs(preset["easier_running"], name == "softdrink_experimental", name)


if __name__ == "__main__":
    unittest.main()
