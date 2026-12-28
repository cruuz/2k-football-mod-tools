"""b81-playbooks: Coach's Pick for a person (nfl2k5_coach_pick).

Static: install after the play calling page without moving anybody, removal, damage, build wiring. Unicorn: the assembled code on a
small synthetic book, with the game's own selector replaced by a list of answers."""
from __future__ import annotations

import hashlib
import struct
import unittest
from pathlib import Path

from mod_editor.core import build_steps, mod_build
from mod_editor.core import nfl2k5_coach_pick as pick
from mod_editor.core import nfl2k5_memory_budget as budget
from mod_editor.core import nfl2k5_play_calling as calling
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor import test_b81_play_calling as bench
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC

ROOT = Path(__file__).resolve().parents[2]
CODE, STATE, TEAM, OTHER = 0x1700000, 0x1702000, 0xE5FC20, 0xE5FC60
RUN, PASS, SPECIAL, WEAK, ACTION = 0x8000, 0x2000, 0x8000000, 0x20000000, 0x200000


class StaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bench.StaticTests.setUpClass()
        cls.before = bench.StaticTests.payload
        cls.payload, cls.receipt = pick.apply(cls.before)

    def test_install_replay_and_removal(self):
        self.assertEqual([pick.status(p) for p in (self.before, self.payload)], ["retail", "applied"])
        self.assertEqual(calling.status(self.payload), "applied")
        self.assertEqual(pick.apply(self.payload)[1]["status"], "already_applied")
        gone = pick.remove(self.payload)[0]
        self.assertEqual(pick.status(gone), "retail")
        self.assertEqual(pick.apply(gone)[0], self.payload)

    def test_it_moves_no_other_owner(self):
        rows = lambda p: {(r["owner"], r["kind"]): r["va"] for r in space.layout(p)["allocations"]}
        before, after = rows(self.before), rows(self.payload)
        self.assertEqual({k: v for k, v in after.items() if k in before}, before)
        self.assertEqual({k[0] for k in set(after) - set(before)}, {pick.OWNER, pick.STATE_OWNER})

    def test_only_a_persons_button_is_changed(self):
        """The computer calls the game's selector itself; only the two calls of the button's routine move."""
        old, new = XbeImage(self.before), XbeImage(self.payload)
        self.assertEqual([h[1] for h in pick.HOOKS], [0xAA67E, 0xAA7CA])
        for va in (0x20B670, 0x20B820):
            self.assertEqual(old.read(va, 0x60), new.read(va, 0x60))

    def test_a_damaged_site_is_refused(self):
        damaged = bytearray(self.payload)
        damaged[XbeImage(self.payload).offset(0xAA7CA, 5)] ^= 1
        self.assertEqual(pick.status(bytes(damaged)), "foreign")
        with self.assertRaises(pick.CoachPickError):
            pick.apply(bytes(damaged))

    def test_the_build_knows_it(self):
        self.assertIn("coach_pick", mod_build.OPTIONAL_STEPS)
        self.assertIn("coach_pick", build_steps.STEP_LABELS)
        plan = mod_build.apply_preset(mod_build.BuildPlan(source="disc.iso", target="out.iso"), "softdrink_experimental")
        self.assertIn("coach_pick", budget.owners(budget.options(plan), 128))
        self.assertNotIn("coach_pick", budget.owners(budget.options(plan), 64))
        self.assertEqual(mod_build._coach_pick_with_calling(bench.StaticTests.coaches), (bench.StaticTests.coaches, None))
        self.assertEqual(mod_build._coach_pick_with_calling(self.before)[0], self.payload)
        # written by the full build and by the v0.9 update, which compares the disc with this step in it
        source = Path(mod_build.__file__).read_text(encoding="utf-8")
        self.assertEqual(source.count("_apply_coach_pick_in_place(plan, target, receipt, progress)"), 3)

    def test_the_isolated_bundle_has_both_modules(self):
        from mod_editor.core import providers
        text = Path(providers.__file__).read_text(encoding="utf-8")
        for name in ("nfl2k5_coach_pick", "nfl2k5_coach_pick_code"):
            digest = hashlib.sha256((ROOT / f"mod_editor/core/{name}.py").read_bytes()).hexdigest()
            self.assertIn(f'"mod_editor/core/{name}.py": "{digest}"', text)


def route(yards):
    return bytes([0x12, 0, 0, 0, 0, 0, 0, 64 + 3 * yards])


def give(hole):
    return bytes([0x16, 0, 0, 0, hole << 1, 0, 0, 0])


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class CodeTests(unittest.TestCase):
    BOOK, NODES, ANSWERS, OUT = bench.CodeTests.BOOK, bench.CodeTests.NODES, 0x4006000, 0x4007800
    i, put, get, book = staticmethod(bench.CodeTests.i), bench.CodeTests.put, bench.CodeTests.get, bench.CodeTests.book
    situation, form, play = bench.CodeTests.situation, bench.CodeTests.form, bench.CodeTests.play

    def setUp(self):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
        self.uc = uc = Uc(UC_ARCH_X86, UC_MODE_32)
        for va, size in ((0, 0x2000000), (self.BOOK, 0x20000), (0x4000000, 0x10000)):
            uc.mem_map(va, size)
        uc.mem_write(CODE, pick.code_for(STATE, CODE))
        self.at = pick.labels()
        count = STATE + 0x880                            # the game's selectors: the next answer of the list, for ever the last one
        body = (b"\x56\x57\x8b\x35" + self.i(count) + b"\xff\x05" + self.i(count) + b"\x3b\x35" + self.i(count + 4)
                + b"\x72\x07\x8b\x35" + self.i(count + 4) + b"\x4e" + b"\xc1\xe6\x04\x81\xc6" + self.i(self.ANSWERS)
                + b"\x8b\xfa\xb9\x04\x00\x00\x00\xf3\xa5\x5f\x5e")
        self.count = count
        uc.mem_write(pick.SYMBOLS["native_offense"], body + b"\xc3")
        uc.mem_write(pick.SYMBOLS["native_defense"], body + b"\xc2\x04\x00")
        self.body = body
        uc.mem_write(pick.SYMBOLS["native_personnel"], b"\x31\xc0\xc3")                     # no set known: nothing to weigh
        uc.mem_write(pick.SYMBOLS["native_coverage"],                                        # the coverage of the next answer
                     b"\x56\x8b\x35" + self.i(count) + b"\xff\x05" + self.i(count) + b"\x3b\x35" + self.i(count + 4)
                     + b"\x72\x07\x8b\x35" + self.i(count + 4) + b"\x4e" + b"\xc1\xe6\x04\x8b\x86" + self.i(self.ANSWERS + 12)
                     + b"\x5e\xc2\x0c\x00")
        uc.mem_write(pick.SYMBOLS["category_of"], b"\xb8\x07\x00\x00\x00\xc3")
        uc.mem_write(pick.SYMBOLS["random_float"], b"\xd9\xe8\xc3")
        seed = STATE + 0x890
        uc.mem_write(pick.SYMBOLS["random_native"], b"\xa1" + self.i(seed) + b"\x69\xc0" + self.i(1103515245) + b"\x05"
                     + self.i(12345) + b"\xa3" + self.i(seed) + b"\xc1\xe8\x08\xc3")
        for team, call in ((TEAM, 0x4003000), (OTHER, 0x4003100)):
            self.put(team + 0x20, self.BOOK)
            self.put(team + 0xC, call)
            self.put(call + 0x24, 0x55)
        self.put(0xBF1244, 0x3E800000)

    def press(self, answers, defense=False, sheet=True, **now):
        """One press; answers: [(formation, play[, coverage])] the game's own selector would give, one after the other."""
        from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESP
        self.situation(**now)
        self.put(OTHER + 8, (self.get(OTHER + 8) or self.get(TEAM + 8)) if sheet else 0)
        for k, (f, p, *rest) in enumerate(answers):
            cover = self.BOOK + 0x33FC + 0x60 * rest[0] if rest else 0
            self.put(self.ANSWERS + 16 * k, 3, self.BOOK + 0x134 + 0xB4 * f, self.BOOK + 0x33FC + 0x60 * p, cover)
        self.put(self.count, 0, len(answers))
        sp = 0x4008000
        self.put(sp, 0x4009000, 0)
        self.uc.reg_write(UC_X86_REG_ESP, sp)
        self.uc.reg_write(UC_X86_REG_ECX, OTHER if defense else TEAM)
        self.uc.reg_write(UC_X86_REG_EDX, self.OUT)
        self.uc.emu_start(CODE + self.at["pick_defense" if defense else "pick_offense"], 0x4009000, count=30000000)
        self.assertEqual(self.uc.reg_read(UC_X86_REG_ESP), sp + (8 if defense else 4))
        self.assertEqual(self.get(0xBF1244), 0x3E800000)                      # the down's personnel roll is as before
        return self.form(self.get(self.OUT + 4)), self.play(self.get(self.OUT + 8))

    def offense_book(self):
        """0 to 7: passes of 4 to 32 yards; 8 to 11: runs, 11 marked weak; 12: a kneel-down; 13: play action, 14 yards."""
        line = [None] * 11
        throws = [(PASS, line[:7] + [route(4 * k + 4)] + line[8:]) for k in range(8)]
        runs = [(RUN | (WEAK if k == 3 else 0), line[:6] + [give(3 + k)] + line[7:]) for k in range(4)]
        plays = throws + runs + [(SPECIAL, line), (PASS | ACTION, line[:7] + [route(14)] + line[8:])]
        self.book([(0x100, 0, list(range(14))), (0x100, 1, [0, 8]), (0x500, 13, [])], plays)

    def test_eight_presses_offer_eight_plays(self):
        self.offense_book()
        got = [self.press([(0, 0)])[1] for _ in range(8)]
        self.assertEqual(len(set(got)), 8, got)
        self.assertFalse({11, 12} & set(got), got)

    def test_third_and_long_gets_a_route_to_the_sticks(self):
        self.offense_book()
        got = [self.press([(0, 0)], down=3, togo=15)[1] for _ in range(4)]
        self.assertTrue(set(got) <= {3, 4, 5, 6, 7}, got)

    def test_a_long_way_to_go_does_not_bring_the_goal_line_set(self):
        self.offense_book()
        line = [None] * 11
        throws = [(PASS, line[:7] + [route(4 * k + 4)] + line[8:]) for k in range(8)]
        for heavy in (0, 1, 2):                                               # at most one wide receiver
            self.book([(0x100, 5, [0, 1]), (0x100, heavy, [7]), (0x100, 6, [6])], throws)
            got = [self.press([(0, 0)], down=3, togo=16) for _ in range(4)]
            self.assertNotIn((1, 7), got)
            self.assertIn((2, 6), got)

    def test_a_missing_score_sheet_of_the_opponent_does_no_harm(self):
        self.offense_book()
        self.uc.mem_unmap(0, 0x1000)                                          # as on the console: nothing at address 0
        for defense in (False, True):
            self.press([(0, 0, 0)], defense=defense, sheet=False)

    def test_a_weak_run_waits_until_nothing_else_can_work(self):
        self.offense_book()
        got = [self.press([(0, 11)])[1] for _ in range(3)]
        self.assertTrue(set(got) <= {8, 9, 10}, got)                          # the game wanted a run: a run, but not this one

    def test_a_late_lead_keeps_the_clock_running(self):
        self.offense_book()
        got = [self.press([(0, 0)], lead=4, quarter=4, clock=110)[1] for _ in range(8)]
        self.assertTrue(set(got) <= {8, 9, 10, 11}, got)

    def test_no_time_left_means_a_deep_pass(self):
        self.offense_book()
        got = [self.press([(0, 8)], lead=-5, quarter=4, clock=12, goal=50)[1] for _ in range(3)]
        self.assertTrue(set(got) <= {4, 5, 6, 7}, got)

    def test_the_games_kneel_down_stands(self):
        self.offense_book()
        self.assertEqual(self.press([(0, 12)], lead=4, quarter=4, clock=20), (0, 12))

    def test_a_defense_is_not_offered_twice_while_others_are_there(self):
        rush, deep, flat = bytes([0x0B] + [0] * 7), bytes([0x0D, 0, 0, 0, 0, 0, 115, 0]), bytes([0x0D, 0, 0, 0, 0, 0, 70, 0])
        front = (0x100, [rush] * 4 + [None] * 7)
        covers = [(0x200, [None] * 4 + [flat] * (6 - k) + [deep] * (k + 1)) for k in range(4)]
        self.book([(0x400, 13, [0, 1, 2, 3, 4])], [front] + covers)
        got = [self.uc and self.press([(0, 0, c) for c in order], defense=True) and self.play(self.get(self.OUT + 12))
               for order in ((1, 2, 3, 4), (1, 2, 3, 4), (2, 1, 3, 4), (1, 1, 1, 2))]
        self.assertEqual(len(set(got[:3])), 3, got)

    def test_the_games_long_search_runs_once_for_a_defense(self):
        """0x20B820 costs up to eight million instructions, a coverage behind the same front less than one."""
        deep = bytes([0x0D, 0, 0, 0, 0, 0, 70, 0])
        self.book([(0x400, 13, [0, 1])], [(0x100, [deep] * 11), (0x200, [deep] * 11)])
        calls, note = STATE + 0x898, STATE + 0x89C
        self.uc.mem_write(pick.SYMBOLS["native_defense"], b"\xff\x05" + self.i(calls) + b"\xa1" + self.i(0xBF1484) + b"\xa3" + self.i(note)
                          + self.body + b"\xc2\x04\x00")
        self.put(calls, 0)
        for n in range(1, 4):
            self.press([(0, 0, 1)], defense=True, down=3, togo=18)
            self.assertEqual(self.get(calls), n)

    def test_the_set_suits_the_down_before_the_game_searches(self):
        deep = bytes([0x0D, 0, 0, 0, 0, 0, 115, 0])
        self.book([(0x400, 13, [0, 1])], [(0x100, [deep] * 11), (0x200, [deep] * 11)])
        note, heavy, base = STATE + 0x89C, self.BOOK + 0x993C + 16 * 40, self.BOOK + 0x993C + 16 * 41
        self.put(heavy + 4, 11), self.put(base + 4, 13)
        # the roll of the down gives the goal line set, a fresh one (1.0 here) the base set
        self.uc.mem_write(pick.SYMBOLS["native_personnel"], b"\xb8" + self.i(heavy) + b"\x81\x3d" + self.i(0xBF1484) + self.i(0x3F800000)
                          + b"\x75\x05\xb8" + self.i(base) + b"\xc3")
        self.uc.mem_write(pick.SYMBOLS["native_defense"], b"\xa1" + self.i(0xBF1484) + b"\xa3" + self.i(note) + self.body + b"\xc2\x04\x00")
        self.put(0xBF1484, 0x3E800000)
        for togo, roll in ((10, 0x3F800000), (1, 0x3E800000)):
            self.put(STATE, 0, 0), self.put(0xE53804, self.get(0xE53804) + 1)
            self.press([(0, 0, 1)], defense=True, down=2, togo=togo)
            self.assertEqual((self.get(note), self.get(0xBF1484)), (roll, 0x3E800000), togo)


if __name__ == "__main__":
    unittest.main()
