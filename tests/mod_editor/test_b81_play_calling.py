"""b81-playbooks: the repeat brake and the pistol handoff (nfl2k5_play_calling).

Static: status, install over the CPU coaches, removal, damage, build wiring, the assembled page. Unicorn: the page's own
code: the brake on a small synthetic book, and the pistol wait by where the two men stand."""
from __future__ import annotations

import hashlib
import struct
import subprocess
import sys
import unittest
from pathlib import Path

from tests.mod_editor._elf32 import needs_elf32

from mod_editor.core import build_steps, mod_build
from mod_editor.core import nfl2k5_coach_ai as coach_ai
from mod_editor.core import nfl2k5_cpu_money_downs as money_downs
from mod_editor.core import nfl2k5_memory_budget as budget
from mod_editor.core import nfl2k5_play_calling as calling
from mod_editor.core import nfl2k5_build_settings as build_settings  # noqa: E402
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, retail_bytes

ROOT = Path(__file__).resolve().parents[2]
CODE, STATE, COACH = calling.CODE_VA, 0x2000000, 0x2010000
YARD = 91.44


class StaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        base = space.apply(cls.retail, money_downs.REQUESTS + coach_ai.REQUESTS, scaleout=True)[0]
        cls.coaches = coach_ai.apply(money_downs.apply(base, level="modern2")[0])[0]
        cls.payload, cls.receipt = calling.apply(cls.coaches)

    def test_install_status_replay_and_removal(self):
        self.assertEqual([calling.status(p) for p in (self.retail, self.coaches, self.payload)],
                         ["retail", "retail", "applied"])
        self.assertEqual(coach_ai.status(self.payload), "applied")
        self.assertFalse(self.receipt["cpu_calls"])
        self.assertEqual(calling.read_settings(self.payload), dict(status="applied", brake=False, motion=False))
        self.assertEqual(calling.apply(self.payload)[1]["status"], "already_applied")
        self.assertEqual(calling.status(calling.remove(self.payload)[0]), "retail")

    def test_the_repeat_brake_is_a_setting(self):
        on, receipt = calling.apply(self.coaches, brake=True)
        self.assertEqual((calling.read_settings(on), receipt["cpu_calls"]), (dict(status="applied", brake=True, motion=False), True))
        self.assertEqual(calling.apply(self.payload, brake=True)[0], on)          # an installed page changes its setting
        self.assertEqual(calling.apply(on)[0], self.payload)
        self.assertEqual(calling.status(calling.remove(on)[0]), "retail")
        self.assertIs(mod_build.BuildPlan.__dataclass_fields__["cpu_play_brake"].default, False)
        self.assertEqual({p.get("cpu_play_brake") for p in mod_build.PRESETS.values()}, {False})
        self.assertIn("cpu_play_brake", build_settings.FEATURE_KEYS)

    def test_it_moves_no_other_owner(self):
        rows = lambda p: {r["owner"]: r["va"] for r in space.layout(p)["allocations"]
                          if not r["owner"].startswith("nfl2k5_play_calling")}
        self.assertEqual(rows(self.payload), rows(self.coaches))

    def test_a_damaged_install_reads_foreign(self):
        for va in [CODE + 0x40] + [va + 1 for _n, va, _o, _w in calling.sites()]:
            data = bytearray(self.payload)
            data[XbeImage(self.payload).offset(va, 1)] ^= 1
            self.assertEqual(calling.status(bytes(data)), "foreign", hex(va))

    def test_build_wiring(self):
        self.assertIn("play_calling", build_steps.STEP_LABELS)
        source = Path(mod_build.__file__).read_text(encoding="utf-8")
        self.assertEqual(source.count("_apply_play_calling_in_place(plan, target, receipt, progress)"), 3)
        for request in calling.REQUESTS:
            self.assertIn(request, space.dormant_union())
        same, receipt = mod_build._play_calling_with_coaches(self.coaches)       # no 128 MB marker: not installed
        self.assertIsNone(receipt)
        self.assertIs(same, self.coaches)
        plan = {"preset": "softdrink_experimental", "overrides": {}}
        self.assertIn("play_calling", budget.owners(budget.options(plan), 128))
        self.assertNotIn("play_calling", budget.owners(budget.options(plan), 64))

    def test_what_is_switched_on(self):
        self.assertEqual([hook[0] for hook in calling.HOOKS],
                         ["offense_draw", "pistol_wait", "shotgun_rows", "offense_publish", "cpu_motion", "return_runner", "return_blocker"])
        image = XbeImage(self.payload)
        for name, va, old, _entry in calling.HOOKS:
            self.assertNotEqual(image.read(va, len(old)), old, name)
        self.assertEqual(calling.read_settings(self.payload), dict(status="applied", brake=False, motion=False))
        moving = calling.apply(self.payload, motion=True)[0]
        self.assertEqual(calling.read_settings(moving), dict(status="applied", brake=False, motion=True))
        # a later pass over a finished disc changes the brake and keeps the motion setting, because the books keep their spots
        self.assertEqual(calling.read_settings(calling.apply(moving, brake=True)[0]), dict(status="applied", brake=True, motion=True))
        self.assertEqual(calling.apply(moving, motion=False)[0], self.payload)

    def test_the_brake_is_refused_without_its_needs(self):
        """It works on the 2026 coaches' calls in a 128 MB build; anything else is refused before the build, not left out."""
        from dataclasses import replace
        from mod_editor.core import mod_build
        good = mod_build.apply_preset(mod_build.BuildPlan(source="disc.iso", target="out.iso"), "softdrink_experimental")
        problem = lambda plan: [p for p in mod_build._option_rule_problems(plan) if calling.BUILD_CAPTION in p]
        self.assertEqual(problem(good), [])
        self.assertEqual(problem(replace(good, cpu_play_brake=True)), [])
        for change in (dict(coach_ai=False), dict(k128_memory=False), dict(console_memory=64)):
            self.assertEqual(len(problem(replace(good, cpu_play_brake=True, **change))), 1, change)
            self.assertEqual(problem(replace(good, **change)), [], change)
        small = mod_build.apply_preset(replace(good, cpu_play_brake=True, console_memory=64), "softdrink_experimental")
        self.assertFalse(small.cpu_play_brake)

    def test_the_isolated_bundle_has_both_modules(self):
        from mod_editor.core import providers
        text = Path(providers.__file__).read_text(encoding="utf-8")
        for name in ("nfl2k5_play_calling", "nfl2k5_play_calling_code"):
            digest = hashlib.sha256((ROOT / f"mod_editor/core/{name}.py").read_bytes()).hexdigest()
            self.assertIn(f'"mod_editor/core/{name}.py": "{digest}"', text)

    @needs_elf32
    def test_the_assembled_page_is_reproducible(self):
        out = subprocess.run([sys.executable, str(ROOT / "tools/nfl2k5_play_calling_assemble.py"), "--check"],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class CodeTests(unittest.TestCase):
    BOOK, NODES, DRAWS = 0x3000000, 0x3009ADC, 0x4006000

    def setUp(self):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
        self.uc = uc = Uc(UC_ARCH_X86, UC_MODE_32)
        for va, size in ((0, 0x2000000), (STATE, 0x20000), (self.BOOK, 0x20000), (0x4000000, 0x10000)):
            uc.mem_map(va, size)
        uc.mem_write(CODE, calling.code_for((COACH, COACH + 0x1000), STATE, brake=True, motion=True))
        self.at = calling.labels()
        # the native draw: takes the list's call from the test's words; the game's generator: a plain counter
        stub = STATE + 0x880
        uc.mem_write(CODE + self.at["offense_draw"], b"\xe9" + struct.pack("<i", stub - CODE - self.at["offense_draw"] - 5))
        # draw n of a call takes words n of the three rows (formation, play, flip), the last one again and again
        uc.mem_write(stub, b"\x56\x8b\x35" + self.i(STATE + 0x818) + b"\xff\x05" + self.i(STATE + 0x818)
                     + b"\x3b\x35" + self.i(STATE + 0x81C) + b"\x72\x07\x8b\x35" + self.i(STATE + 0x81C) + b"\x4e"
                     + b"\x8b\x04\xb5" + self.i(self.DRAWS) + b"\x89\x01\x8b\x04\xb5" + self.i(self.DRAWS + 0x200)
                     + b"\x89\x02\x8b\x04\xb5" + self.i(self.DRAWS + 0x400) + b"\x8b\x74\x24\x0c\x89\x06\x5e\xc2\x0c\x00")
        uc.mem_write(0x48B50, b"\xa1" + self.i(STATE + 0x810) + b"\x69\xc0" + self.i(1103515245) + b"\x05" + self.i(12345)
                     + b"\xa3" + self.i(STATE + 0x810) + b"\xc1\xe8\x08\xc3")
        self.put(0xE60280, 0xE5FC20)
        self.put(0xE60284, 0xE5FC60)
        for team in (0xE5FC20, 0xE5FC60):
            self.put(team + 0x20, self.BOOK)

    @staticmethod
    def i(value):
        return struct.pack("<I", value & 0xFFFFFFFF)

    def put(self, va, *values):
        self.uc.mem_write(va, b"".join(self.i(v) for v in values))

    def get(self, va):
        return struct.unpack("<I", self.uc.mem_read(va, 4))[0]

    # a loaded book: forms = [(flags, category code, [plays])], plays = [(header, [node bytes or None] * 11)]
    def book(self, forms, plays):
        self.put(self.BOOK + 0x34, len(forms), len(plays), len(forms))
        for f, (flags, code, links) in enumerate(forms):
            self.put(self.BOOK + 0x134 + 0xB4 * f + 4, flags)
            row = self.BOOK + 0x245C + 0x50 * f
            self.uc.mem_write(row, struct.pack("<36H", *(links + [511] * (36 - len(links)))))
            self.put(row + 0x48, f)
            self.put(self.BOOK + 0x993C + 16 * f + 4, code)
        node = self.NODES
        for p, (header, jobs) in enumerate(plays):
            at = self.BOOK + 0x33FC + 0x60 * p
            self.put(at, 0x5000000 + p)                  # its name: plays of one name share the pointer
            self.put(at + 4, header | 0x80000000)
            for s, job in enumerate(jobs):
                self.uc.mem_write(node, job or bytes(8))
                self.put(at + 8 + 8 * s, 1 if job else 0xF0, node)
                node += 8

    def form(self, va):
        return (va - self.BOOK - 0x134) // 0xB4

    def play(self, va):
        return (va - self.BOOK - 0x33FC) // 0x60

    def call(self, entry, pool, caller, args):
        from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESP
        for k in range(3):
            self.put(self.DRAWS + 0x200 * k, *[draw[k] for draw in (pool if isinstance(pool, list) else [pool])])
        self.put(STATE + 0x818, 0, len(pool) if isinstance(pool, list) else 1)
        sp = 0x4008000
        self.put(sp, caller, *([STATE + 0x908 + 4 * k for k in range(args)]))
        self.uc.reg_write(UC_X86_REG_ESP, sp)
        self.uc.reg_write(UC_X86_REG_ECX, STATE + 0x900)
        self.uc.reg_write(UC_X86_REG_EDX, STATE + 0x904)
        self.uc.emu_start(CODE + self.at[entry], caller, count=3000000)
        self.assertEqual(self.uc.reg_read(UC_X86_REG_ESP), sp + 4 + 4 * args)
        return self.get(STATE + 0x900), self.get(STATE + 0x904), self.get(STATE + 0x908)

    def lists(self, entries):
        """The coach's call lists in memory: {list: [(formation, play)]}."""
        at = 0x4004000
        self.uc.mem_write(at, b"\xff" * 0x1000)
        self.put(0xBA04B0, at)
        for k, calls in entries.items():
            for i, (f, p, *flip) in enumerate(calls):
                self.uc.mem_write(at + 0x3C + 128 * k + 2 + 14 * (i + 1) + 7, bytes([f, p]))
                self.uc.mem_write(at + 0x3C + 128 * k + 2 + 14 * (i + 1), bytes(flip or [0]))

    def offense(self, pool, caller=COACH + 0x100, **now):
        """pool: the list's call (formation, play[, flip]), or a list of them, one per draw."""
        self.situation(**now)
        draws = [(self.BOOK + 0x134 + 0xB4 * f, self.BOOK + 0x33FC + 0x60 * p, *(flip or [0]))
                 for f, p, *flip in (pool if isinstance(pool, list) else [pool])]
        out = self.call("ring_offense", draws, caller, 3)
        self.flip = self.get(STATE + 0x90C)
        if caller == COACH + 0x100:
            self.publish(out[0], out[1], **now)
        return self.form(out[0]), self.play(out[1])

    def motion(self, men, human=0, clock=30.0):
        """The list of men a quarterback may send in motion: [(man, way)] after the game has filled it."""
        from unicorn.x86_const import UC_X86_REG_ESI, UC_X86_REG_ESP
        native, sp, back = calling.SYMBOLS["native_motion_list"], 0x4008000, 0x4007000
        self.uc.mem_write(native, b"\xc3")
        self.put(0xC8F168, *([0x1000 + k for k in range(men)] + [0] * (5 - men)))
        self.put(0xC8F17C, *([k % 2 + 1 for k in range(men)] + [0] * (5 - men)))
        self.put(0xC8F190, men)
        self.put(0xE60294, 0x4001300)
        self.uc.mem_write(0x4001310, struct.pack("<f", clock))
        self.put(0xE5FC20 + 0x30, human)
        self.put(sp, back)
        self.uc.reg_write(UC_X86_REG_ESP, sp)
        self.uc.reg_write(UC_X86_REG_ESI, 0xE5FC20)
        self.uc.emu_start(CODE + self.at["motion_list"], back, count=100000)
        self.assertEqual((self.uc.reg_read(UC_X86_REG_ESP), self.uc.reg_read(UC_X86_REG_ESI)), (sp + 4, 0xE5FC20))
        return [(self.get(0xC8F168 + 4 * k), self.get(0xC8F17C + 4 * k)) for k in range(self.get(0xC8F190))]

    def test_without_our_motion_spots_the_games_list_stays(self):
        self.uc.mem_write(CODE + self.at["own_motion"], b"\0")
        self.assertEqual([len(self.motion(n)) for n in (0, 1, 2)], [0, 1, 2])

    def test_a_computer_quarterback_sends_at_most_one_man_in_motion(self):
        everybody = [(0x1000 + k, k % 2 + 1) for k in range(5)]
        got = [self.motion(5) for _ in range(400)]
        self.assertTrue(all(len(g) <= 1 and set(g) <= set(everybody) for g in got))
        self.assertEqual([self.motion(5, clock=13.0) for _ in range(40)], [[]] * 40)
        self.assertEqual(self.motion(5, human=1), everybody)
        self.assertEqual(self.motion(0), [])

    def situation(self, down=1, togo=10, goal=60, lead=0, quarter=1, clock=600, human=0):
        ball, info, other, side, timer = 0x4001000, 0x4001100, 0x4001180, 0x4001200, 0x4001280
        self.put(0xE602B4, 4)
        self.put(0xE602C4, quarter)
        self.put(0xE602EC, ball)
        self.put(0xE6028C, timer)
        self.uc.mem_write(timer + 0x10, struct.pack("<f", clock))
        self.put(ball + 4, down)
        self.uc.mem_write(ball + 0x18, struct.pack("<f", (50 - goal) * YARD))
        self.uc.mem_write(ball + 0x28, struct.pack("<f", (50 - goal + togo) * YARD))
        self.put(info, lead + 20, 0, 0, side)
        self.put(other, 20)
        self.uc.mem_write(side + 4, struct.pack("<f", 1.0))
        self.put(0xE5FC20 + 8, info)
        self.put(0xE5FC60 + 8, other)
        self.put(0xE5FC20 + 0x30, human)

    def publish(self, form, play, second=None, **now):
        """An offense call on its way: (chosen once more?, formation, play). second: what the game chooses then."""
        from unicorn.x86_const import (UC_X86_REG_EBX, UC_X86_REG_EDI, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP)
        self.situation(**now)
        sp = 0x4008000
        self.put(sp + 0xC, 0xE5FC20, 0)
        for reg, value in ((UC_X86_REG_ESP, sp), (UC_X86_REG_EBX, 0x1234), (UC_X86_REG_EDI, form), (UC_X86_REG_ESI, play)):
            self.uc.reg_write(reg, value)
        again, on, hit = calling.SYMBOLS["choose_again"], calling.SYMBOLS["publish_continue"], False
        self.uc.mem_write(again, b"\xf4")
        self.uc.emu_start(CODE + self.at["publish_call"], on, count=3000000)
        if again <= self.uc.reg_read(UC_X86_REG_EIP) <= again + 1:
            hit, self.locked = True, self.flags()
            f, p = second or (form, play)
            self.uc.reg_write(UC_X86_REG_EDI, f)
            self.uc.reg_write(UC_X86_REG_ESI, p)
            self.uc.emu_start(CODE + self.at["publish_call"], on, count=3000000)       # never a third time
        self.assertEqual(self.uc.reg_read(UC_X86_REG_EIP), on)
        self.assertEqual((self.uc.reg_read(UC_X86_REG_ESP), self.uc.reg_read(UC_X86_REG_EBX)), (sp, 0x1234))
        return hit, self.form(self.uc.reg_read(UC_X86_REG_EDI)), self.play(self.uc.reg_read(UC_X86_REG_ESI))

    def spots(self, n):
        """n ordinary first downs, each at another place."""
        return [dict(goal=90 - k % 60) for k in range(n)]

    GIVE = [bytes([0x13, 0x16, 0, 0, 10, 0, 0, 0])] + [None] * 10

    def test_a_coachs_call_does_not_repeat(self):
        run, throw = 0x820E, 0x2202
        plays = [(run, self.GIVE) for _ in range(16)] + [(throw, [None] * 11)] * 2 + [(run, [None] * 11), (0x200820E, self.GIVE)]
        self.book([(0x80000, 1, list(range(20))), (0x80000, 0, list(range(20)))], plays)
        # lists 0 to 2 are first and second down; 5 is late in a half, 19 the goal line; formation 1 is goal line personnel
        self.lists({0: [(0, p) for p in range(5)] + [(0, 16), (1, 15)], 1: [(0, p) for p in range(5, 10)] + [(0, 18), (0, 19)],
                    2: [(0, p) for p in range(10, 13)], 5: [(0, 13)], 19: [(1, 14)]})
        calls = [self.offense((0, 0), **now) for now in self.spots(48)]
        plays = [p for _f, p in calls]
        self.assertEqual(set(plays), set(range(13)))                  # no pass, sneak, toss, goal line or late call
        self.assertEqual({f for f, _p in calls}, {0})
        for n in range(1, len(calls)):
            self.assertNotIn(plays[n], plays[max(0, n - 4):n], n)

    def test_the_brake_never_runs_out_of_calls(self):
        self.book([(0x80000, 1, [0, 1])], [(0x820E, self.GIVE)] * 2)
        self.lists({1: [(0, 0)]})
        self.assertEqual({self.offense((0, 0), **now) for now in self.spots(110)}, {(0, 0)})    # longer than the log
        self.assertLessEqual(self.get(STATE + 216) & 0xFF, 96)

    def test_a_borrowed_call_brings_its_own_direction(self):
        """A call from another list of the coach is run the way that list says, not the way of the call it replaces."""
        for drawn, borrowed in ((1, 0), (0, 1)):
            self.uc.mem_write(STATE, bytes(256))
            self.book([(0x80000, 1, [0, 1])], [(0x820E, self.GIVE)] * 2)
            self.lists({0: [(0, 1, borrowed)]})
            first, second = self.spots(2)
            self.assertEqual((self.offense((0, 0, drawn), **first), self.flip), ((0, 0), drawn))
            self.assertEqual((self.offense((0, 0, drawn), **second), self.flip), ((0, 1), borrowed))

    def test_a_pass_stays_a_pass_when_nothing_else_comes(self):
        """The list has one pass, just called, and from then on only draws runs: the pass comes again, never a run."""
        self.book([(0x80000, 1, [0, 1])], [(0x2202, [None] * 11), (0x820E, self.GIVE)])
        self.lists({})
        first, second = self.spots(2)
        self.assertEqual(self.offense((0, 0), **first), (0, 0))
        self.assertEqual((self.offense([(0, 0, 1), (0, 1, 0)], **second), self.flip), ((0, 0), 1))
        # a pass that only comes late in the draws is taken as well, however often it was called
        for now in self.spots(9)[2:]:
            self.assertEqual(self.offense([(0, 0, 0)] + [(0, 1, 0)] * 40 + [(0, 0, 1), (0, 1, 0)], **now), (0, 0))

    def test_plays_numbered_256_and_more(self):
        """A book has room for 270 plays; numbers above 255 rest like the others and do not stand for plays 0 to 13."""
        self.book([(0x80000, 1, [4, 260, 261])], [(0x2202, [None] * 11)] * 270)
        form, at = self.BOOK + 0x134, lambda p: self.BOOK + 0x33FC + 0x60 * p
        now = dict(down=3, togo=6)
        self.assertEqual(self.publish(form, at(260), goal=60, **now), (False, 0, 260))
        self.assertEqual(self.publish(form, at(4), goal=55, **now), (False, 0, 4))
        self.assertEqual(self.publish(form, at(260), goal=50, second=(form, at(261)), **now), (True, 0, 261))
        for goal in range(49, 20, -1):                                # and a full log keeps the numbers whole
            self.publish(form, at(261), goal=goal, second=(form, at(260)), **now)
        self.assertFalse(self.publish(form, at(5), goal=20, **now)[0])
        self.assertFalse(self.publish(form, at(4), goal=19, **now)[0])

    def test_plays_of_one_name_count_as_one(self):
        self.book([(0x80000, 1, [0, 1, 2])], [(0x820E, self.GIVE)] * 3)
        self.put(self.BOOK + 0x33FC + 0x60, 0x5000000)               # play 1 is play 0 from another formation
        self.lists({0: [(0, 1), (0, 2)]})
        self.assertEqual([self.offense((0, 0), **now)[1] for now in self.spots(2)], [0, 2])

    def test_other_callers_and_people_get_the_lists_call(self):
        self.book([(0x80000, 1, [0, 1, 2])], [(0x820E, self.GIVE)] * 3)
        self.lists({0: [(0, 1), (0, 2)]})
        self.assertEqual({self.offense((0, 0), 0x17F000, **now) for now in self.spots(20)}, {(0, 0)})
        self.assertEqual({self.offense((0, 0), human=1, **now) for now in self.spots(20)}, {(0, 0)})

    def test_the_situations_left_alone(self):
        self.book([(0x80000, 1, [0, 1, 2])], [(0x820E, self.GIVE)] * 3)
        self.lists({0: [(0, 1), (0, 2)]})
        for now in (dict(down=2, togo=8, goal=8), dict(down=3, togo=2), dict(down=4, togo=1), dict(quarter=2, clock=100),
                    dict(quarter=4, clock=119)):
            for clock in range(20):
                where = dict(now, goal=now.get("goal", 60 - clock))
                self.assertEqual(self.offense((0, 0), **where), (0, 0), now)
                self.assertFalse(self.publish(self.BOOK + 0x134, self.BOOK + 0x33FC, **where)[0])

    def flags(self):
        n = self.get(self.BOOK + 0x38)
        return [self.get(self.BOOK + 0x33FC + 0x60 * p + 4) >> 28 for p in range(n)]

    def test_the_games_own_choice_is_made_once_more_without_resting_plays(self):
        run, throw = 0x820E, 0x2202
        self.book([(0x80000, 1, [0, 1, 2, 3])], [(run, self.GIVE), (throw, [None] * 11), (throw, [None] * 11), (0x8002602, [None] * 11)])
        form, at = self.BOOK + 0x134, lambda p: self.BOOK + 0x33FC + 0x60 * p
        now = dict(down=3, togo=6)
        self.assertEqual(self.publish(form, at(1), goal=60, **now), (False, 0, 1))
        self.assertEqual(self.publish(form, at(1), goal=50, second=(form, at(2)), **now), (True, 0, 2))
        self.assertEqual(self.locked, [8, 1, 8, 8])                   # play 1 was out of the choice, and only it
        self.assertEqual(self.flags(), [8] * 4)                       # and is back
        # another kind, a special call or nothing at all: the first choice stands
        for second in ((form, at(0)), (form, at(3)), (0, 0)):
            self.assertEqual(self.publish(form, at(1), goal=40, second=second, **now), (True, 0, 1))
            self.assertEqual(self.flags(), [8] * 4)
        self.assertEqual(self.publish(form, at(3), goal=30, **now), (False, 0, 3))      # a special call is never judged

    def test_a_person_is_not_told_to_call_a_weak_run(self):
        weak, good, throw = 0x2000820E, 0x820E, 0x2202
        self.book([(0x80000, 1, [0, 1, 2, 3])], [(weak, self.GIVE), (good, self.GIVE), (throw, [None] * 11), (weak, self.GIVE)])
        form, at = self.BOOK + 0x134, lambda p: self.BOOK + 0x33FC + 0x60 * p
        now = dict(down=1, togo=10, human=1)
        for p in (1, 2):
            self.assertEqual(self.publish(form, at(p), **now), (False, 0, p))
        for other in (1, 2):
            self.assertEqual(self.publish(form, at(0), second=(form, at(other)), **now), (True, 0, other))
            self.assertEqual(self.locked, [3, 8, 8, 3])               # both weak runs were out of the choice
            self.assertEqual(self.flags(), [10, 8, 8, 10])            # and are back
        self.assertEqual(self.publish(form, at(0), second=(0, 0), **now), (True, 0, 0))         # nothing else fits
        self.assertEqual(self.flags(), [10, 8, 8, 10])
        self.assertEqual(self.get(STATE + 216) & 0xFFFF, 0)           # a suggestion is no call of the computer
        self.assertEqual(self.publish(form, at(0), down=1, togo=10), (False, 0, 0))             # the computer's own call

    def test_a_build_without_the_brake(self):
        from mod_editor.core import nfl2k5_play_calling_code as assembly
        at = assembly.LABELS["brake_on"]
        self.assertEqual([calling.code_for((0, 0), STATE, brake=b)[at] for b in (False, True)], [0, 1])
        self.book([(0x80000, 1, [0, 1])], [(0x2202, [None] * 11)] * 2)
        form, play = self.BOOK + 0x134, self.BOOK + 0x33FC
        self.uc.mem_write(CODE + at, b"\0")
        try:
            for goal in range(60, 40, -1):
                self.assertEqual(self.publish(form, play, down=3, togo=6, goal=goal), (False, 0, 0))
        finally:
            self.uc.mem_write(CODE + at, b"\1")

    def test_a_call_nobody_played_is_not_counted(self):
        self.book([(0x80000, 1, [0, 1])], [(0x2202, [None] * 11)] * 2)
        form, at = self.BOOK + 0x134, lambda p: self.BOOK + 0x33FC + 0x60 * p
        for _ in range(5):                                            # the same down, distance and place: one snap
            self.assertEqual(self.publish(form, at(0), down=3, togo=6, goal=60), (False, 0, 0))
        self.assertEqual(self.get(STATE + 216) & 0xFF, 1)
        self.assertTrue(self.publish(form, at(0), down=3, togo=6, goal=50, second=(form, at(1)))[0])
        self.assertEqual(self.get(STATE + 216) & 0xFF, 2)
        self.publish(form, at(0), down=3, togo=6, goal=70, quarter=1)
        self.publish(form, at(0), down=1, togo=10, goal=70, quarter=3)
        self.publish(form, at(0), down=1, togo=10, goal=60, quarter=1)        # a new game: an empty log
        self.assertEqual(self.get(STATE + 216) & 0xFF, 1)

    def wait(self, giver, back, delay=0.0, header=0x820E, kind=0, hole=4):
        """The stored delay for a giver and a back at (x, y) yards behind a ball at (0, 0)."""
        self.book([(0x80000, 1, [0])], [(header, [bytes([0x13, 0x16, 0, 0, kind << 4 | 10, 0, 0, 0])] + [None] * 9
                                         + [bytes([0x16, 0x14, 0, 0, 1, 0, 0, hole << 4])])])
        self.put(0xE5FC20 + 12, 0x4002000)
        self.put(0x4002000 + 12, self.BOOK + 0x33FC)
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EDI, UC_X86_REG_ESP
        ball, task, g, b = 0x4001000, 0x4001100, 0x4001200, 0x4001300
        self.put(0xE602EC, ball)
        self.uc.mem_write(ball + 0x18, struct.pack("<f", 1000.0))
        for man, (x, y) in ((g, giver), (b, back)):
            self.put(man + 0x18, man + 0x80)
            self.uc.mem_write(man + 0x80 + 0x30, struct.pack("<f", x * YARD))
            self.uc.mem_write(man + 0x80 + 0x38, struct.pack("<f", 1000.0 + y * YARD))
        sp = 0x4008000
        self.put(sp + 0x30, g)
        self.uc.mem_write(sp + 0x38, struct.pack("<f", delay))
        for reg, value in ((UC_X86_REG_ESP, sp), (UC_X86_REG_EAX, task), (UC_X86_REG_EDI, b)):
            self.uc.reg_write(reg, value)
        self.uc.emu_start(CODE + self.at["pistol_wait"], calling.SYMBOLS["pistol_continue"], count=5000)
        self.assertEqual((self.uc.reg_read(UC_X86_REG_ESP), self.uc.reg_read(UC_X86_REG_EAX)), (sp, task))
        return struct.unpack("<f", self.uc.mem_read(task + 0x60, 4))[0]

    def test_only_the_back_behind_a_pistol_quarterback_waits(self):
        self.assertEqual(self.wait((0, -4), (0, -7)), 0.5)
        self.assertEqual(self.wait((0, 4), (0, 7)), 0.5)               # the other direction of play
        self.assertEqual(self.wait((0, -4), (0, -7), 0.8), 0.800000011920929)
        self.assertEqual(self.wait((0, -1), (0, -7)), 0.0)             # under centre
        self.assertEqual(self.wait((0, -5.3), (-2.5, -5.3)), 0.0)      # shotgun
        self.assertEqual(self.wait((0, -4), (-2.5, -7)), 0.0)          # offset back

    def test_only_inside_handoffs_wait(self):
        pistol = ((0, -4), (0, -7))
        self.assertEqual([self.wait(*pistol, hole=h) for h in range(9)], [0, 0, 0, .5, .5, .5, .5, 0, 0])
        self.assertEqual([self.wait(*pistol, kind=k) for k in (0, 1, 4, 5, 8)], [.5, 0, 0, 0, 0])    # toss, draw, counter
        self.assertEqual(self.wait(*pistol, header=0x202202), 0.0)     # play action


@unittest.skipUnless(HAVE_UC, "unicorn not installed")
class FormationRowTests(unittest.TestCase):
    """The call screen's own row test (0x164230) with the page's rule, on every offensive formation of the 32 books."""

    @classmethod
    def setUpClass(cls):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
        cls.uc = uc = Uc(UC_ARCH_X86, UC_MODE_32)
        for va, size in ((0, 0x2000000), (0x4000000, 0x10000)):
            uc.mem_map(va, size)
        uc.mem_write(0x163000, XbeImage(retail_bytes()).read(0x163000, 0x2000))
        cls.retail_site = bytes(uc.mem_read(0x1642A4, 5))
        uc.mem_write(CODE, calling.code_for((COACH, COACH + 0x1000), STATE, brake=True, motion=True))
        cls.site = next(new for name, _va, _old, new in calling.sites() if name == "shotgun_rows")

    def same(self, a, b, site=None):
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESP
        uc = self.uc
        uc.mem_write(0x1642A4, site or self.site)
        uc.ctl_remove_cache(0x1642A0, 0x1642B0)
        uc.mem_write(0x4000000, a.ljust(0x100, b"\0") + b)
        uc.mem_write(0x4008000, struct.pack("<I", 0x4001000))
        for reg, value in ((UC_X86_REG_ESP, 0x4008000), (UC_X86_REG_ECX, 0x4000000), (UC_X86_REG_EDX, 0x4000100)):
            uc.reg_write(reg, value)
        uc.emu_start(0x164230, 0x4001000, count=3000)
        self.assertEqual(uc.reg_read(UC_X86_REG_ESP), 0x4008004)
        return uc.reg_read(UC_X86_REG_EAX)

    @staticmethod
    def record(form):
        from mod_editor.core import nfl2k5_play_codec as codec
        slots = [codec.FormationSlot(0, codec.NO_MIRROR, 1, [x] * 3, [z] * 3) for x, z in form["slot_positions"]]
        backs = sum(c & 31 in (10, 11) for c in form["position_codes"])
        rec = codec.FormationRecord(0, backs << 8, bytes(5), bytes(11), 0, slots)
        rec.set_qb_alignment(slots[0].z[0] <= codec.SHOTGUN_DEPTH_THRESHOLD_CM)
        return rec.to_bytes()

    def rows(self, forms, site=None):
        out = []                                     # as 0xAB8D0 builds them: a formation joins every row it matches
        for name, rec in forms:
            hits = [r for r in out if self.same(rec, r[0][1], site)]
            for r in hits:
                r.append((name, rec))
            if not hits:
                out.append([(name, rec)])
        return [[name for name, _rec in r] for r in out]

    def test_pistol_empty_and_shotgun_rows(self):
        import json
        longest = []
        for path in sorted((ROOT / "data/playbooks").glob("softdrink_*_modern.2k5book")):
            forms = [(f["custom_name"], self.record(f)) for f in json.loads(path.read_text(encoding="utf-8"))["formations"]]
            new, old = self.rows(forms), self.rows(forms, self.retail_site)
            gun = [r for r in new if any(n.startswith(("Gun", "Pistol")) for n in r)]
            self.assertTrue(all(n.startswith(("Gun", "Pistol")) for r in gun for n in r))
            self.assertEqual(len([r for r in gun if r[0].startswith("Pistol")]), 1, path.name)
            self.assertTrue(all(len({n.startswith("Pistol") for n in r}) == 1 for r in gun))
            self.assertEqual([sorted(r) for r in gun if any(n.startswith("Gun Empty") for n in r)],
                             [sorted(n for n, _r in forms if n.startswith("Gun Empty"))])
            self.assertEqual([r for r in new if r not in gun],
                             [r for r in old if not r[0].startswith(("Gun", "Pistol"))])      # under centre as before
            self.assertLessEqual(len(new), 25)                                             # the menu's row table
            print(path.stem, [len(r) for r in old], [len(r) for r in new]) if "-v" in sys.argv else None
            longest.append((max(map(len, old)), max(map(len, new)), len(old), len(new)))
        self.assertEqual(len(longest), 32)
        self.assertLessEqual(max(n for _o, n, _a, _b in longest), 12)
        self.assertLess(sum(n for _o, n, _a, _b in longest), sum(o for o, _n, _a, _b in longest) / 1.8)


if __name__ == "__main__":
    unittest.main()
