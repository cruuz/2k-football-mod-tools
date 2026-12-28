"""b81-playbooks: Return Left, Middle and Right are three plays (lanes in nfl2k5_kickoff_returns, run by nfl2k5_play_calling)."""
from __future__ import annotations

import struct
import unittest

from mod_editor.core import nfl2k5_ball_carrier_ai as carriers
from mod_editor.core import nfl2k5_cpu_money_downs as money_downs
from mod_editor.core import nfl2k5_coach_ai as coach_ai
from mod_editor.core import nfl2k5_kickoff_returns as returns
from mod_editor.core import nfl2k5_play_calling as calling
from mod_editor.core import nfl2k5_play_library as lib
from mod_editor.core import nfl2k5_runner_vision as vision
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.mod_build import BuildPlan, _return_lanes_wanted, apply_preset
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from mod_editor.core.nfl2k5_playbook_inspector import RESOURCE_HEADER_SIZE, parse_playbook_resource
from tests.mod_editor import test_nfl2k5_kickoff_fixes as fixes
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, retail_bytes

YARD, DATA, CODE, STACK, STOP = 91.44, 0x2000000, calling.CODE_VA, 0x20F0000, 0x20FF000
NEW, OLD = "1103000020804080", "1103000023004080"          # the deep man's block in our books and in the original's


class LanesInTheBooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixes.ReturnDataTests.setUpClass()
        cls.books = fixes.ReturnDataTests.books[:3]

    def plays(self, raw):
        body = raw[RESOURCE_HEADER_SIZE:]
        return {p.name: lib.play_chains(body, p.index)[1] for p in parse_playbook_resource(raw).plays if p.name in returns.LANES}

    def test_three_plays_three_lanes(self):
        for name, raw in self.books:
            out, receipt = returns.apply(raw, lanes=True)
            plays = self.plays(out)
            self.assertEqual({n: returns.return_lane(c) for n, c in plays.items()},
                             {"Return Left": -1, "Return Middle": 0, "Return Right": 1}, name)
            self.assertEqual({n: (c[0][1][3][7], c[1][1][3][7]) for n, c in plays.items()},
                             {"Return Left": (0x65, 0x65), "Return Middle": (0x80, 0x80), "Return Right": (0x9B, 0x9B)})
            self.assertTrue(receipt["lanes"] and returns.has_lanes(out) and returns.status(out) == "applied")

    def test_without_the_page_they_stay_alike_and_nothing_pretends(self):
        for _name, raw in self.books:
            out, receipt = returns.apply(raw)
            self.assertEqual({returns.return_lane(c) for c in self.plays(out).values()}, {0})
            self.assertFalse(receipt["lanes"] or returns.has_lanes(out))
            self.assertEqual({returns.return_lane(c) for c in self.plays(raw).values()}, {0})      # the original's too

    def test_an_installed_book_stays_as_it_is(self):
        raw = self.books[0][1]
        for first in (False, True):
            out = returns.apply(raw, lanes=first)[0]
            again, receipt = returns.apply(out, lanes=not first)
            self.assertEqual((again, receipt["status"], receipt["lanes"]), (out, "already_applied", first))

    def test_only_builds_with_the_page_ask_for_lanes(self):
        plan = apply_preset(BuildPlan(source="disc.iso", target="out.iso"), "softdrink_experimental")
        self.assertTrue(_return_lanes_wanted(plan))
        for name, value in (("console_memory", 64), ("coach_ai", False), ("dynamic_kickoff", False)):
            setattr(plan, name, value)
            self.assertFalse(_return_lanes_wanted(plan), name)
            plan = apply_preset(BuildPlan(source="disc.iso", target="out.iso"), "softdrink_experimental")


class Neighbours(unittest.TestCase):
    def test_the_computer_runners_module_accepts_the_page_and_nothing_else_there(self):
        base = space.apply(retail_bytes(), money_downs.REQUESTS + coach_ai.REQUESTS + carriers.REQUESTS, scaleout=True)[0]
        payload = coach_ai.apply(money_downs.apply(carriers.apply(base)[0], level="modern2")[0])[0]
        payload = calling.apply(payload)[0]
        self.assertEqual((carriers.status(payload), calling.status(payload)), ("applied", "applied"))
        self.assertEqual(vision.status(payload), "retail")
        damaged = bytearray(payload)
        damaged[XbeImage(payload).offset(0x2E309C, 1)] ^= 1
        self.assertEqual((carriers.status(bytes(damaged)), vision.status(bytes(damaged))), ("foreign", "foreign"))

    def test_with_the_runners_vision_in_either_order(self):
        base = space.apply(retail_bytes(), money_downs.REQUESTS + coach_ai.REQUESTS + carriers.REQUESTS + vision.REQUESTS, scaleout=True)[0]
        payload = coach_ai.apply(money_downs.apply(carriers.apply(base)[0], level="modern2")[0])[0]
        out = [calling.apply(vision.apply(payload)[0])[0], vision.apply(calling.apply(payload)[0])[0]]
        for one in out:
            self.assertEqual([m.status(one) for m in (carriers, vision, calling)], ["applied"] * 3)


@unittest.skipUnless(HAVE_UC, "unicorn is not installed")
class LanesOnTheField(unittest.TestCase):
    """The page's own code over a small field. Places in yards: to the returner's right, and up the field from his own goal.
    A man who runs toward plus z has minus x on his right hand, as seen in the running game."""

    def setUp(self):
        import unicorn
        from unicorn import x86_const as r
        self.r, self.m = r, unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        for base, size in ((0xE50000, 0x20000), (DATA, 0x100000), (CODE, 0x1000), (0x23B000, 0x1000), (0x2E1000, 0x1000)):
            self.m.mem_map(base, size)
        self.m.mem_write(CODE, calling.code_for((0, 0), DATA + 0xE0000))
        # the game's own answer: the point is where the runner counts to be, so a test sees it
        self.m.mem_write(0x23BE60, bytes.fromhex("a1") + struct.pack("<I", 0xE5FC00) + bytes.fromhex("8b008b40188b40308906c20800"))
        self.at = DATA + 0x100
        self.controller = self.new(16)
        self.put(self.controller, 0xFFFFFFFF)

    def new(self, size):
        at, self.at = self.at, self.at + (size + 15 & -16)
        return at

    def put(self, at, *words):
        self.m.mem_write(at, struct.pack(f"<{len(words)}I", *(w & 0xFFFFFFFF for w in words)))

    def putf(self, at, value):
        self.m.mem_write(at, struct.pack("<f", value))

    def get(self, at):
        return struct.unpack("<I", self.m.mem_read(at, 4))[0]

    def getf(self, at):
        return struct.unpack("<f", self.m.mem_read(at, 4))[0]

    def field(self, lane_byte, way=1, node=NEW):
        self.way = way
        self.teams = [self.new(64), self.new(64)]
        self.last = [None, None]
        play, chain, call, info, side = self.new(0x60), self.new(32), self.new(0x40), self.new(16), self.new(16)
        self.m.mem_write(chain + 24, bytes.fromhex(node[:14]) + bytes((lane_byte,)))
        self.put(play + 8, 4, chain)
        self.put(call + 12, play)
        self.put(info + 12, side)
        self.putf(side + 4, 5486.4 * way)
        self.put(self.teams[0], self.teams[1])
        self.put(self.teams[0] + 8, info, call)
        ball = self.new(16)
        self.put(0xE5FC00, ball)
        self.put(0xE602B4, 2)
        self.ball = ball

    def man(self, team, slot, right, up, speed=0.0):
        p, place, task, extra, state = self.new(0x60), self.new(0x60), self.new(0xC0), self.new(0x320), self.new(0x40)
        self.putf(place + 0x30, -right * YARD * self.way)
        self.putf(place + 0x38, (up - 50) * YARD * self.way)
        self.putf(place + 0x48, speed * YARD * self.way)
        self.put(p + 0xC, self.controller)
        self.put(p + 0x18, place, 1, extra, state)
        self.put(extra + 0x310, task)
        self.put(p + 0x38, self.teams[team])
        self.m.mem_write(p + 0x2E, bytes((slot,)))
        self.put(self.last[team] + 0x34 if self.last[team] else self.teams[team] + 4, p)
        self.last[team] = p
        return p

    def call(self, name, ecx, edx, *stack):
        self.m.mem_write(STACK, struct.pack(f"<{1 + len(stack)}I", STOP, *stack))
        for reg, value in ((self.r.UC_X86_REG_ESP, STACK), (self.r.UC_X86_REG_ECX, ecx), (self.r.UC_X86_REG_EDX, edx)):
            self.m.reg_write(reg, value)
        self.m.emu_start(CODE + calling.labels()[name], STOP, count=100_000)
        self.assertEqual(self.m.reg_read(self.r.UC_X86_REG_EIP), STOP)
        self.assertEqual(self.m.reg_read(self.r.UC_X86_REG_ESP), STACK + 4 + 4 * len(stack))
        return self.m.reg_read(self.r.UC_X86_REG_EAX)

    def pull(self, runner):
        push = self.new(16)
        self.putf(push, 0.0)
        self.call("lean", runner, push)
        return -self.getf(push) * self.way                     # above 0: to the returner's right

    def test_a_computer_returner_leans_into_the_lane_whichever_way_he_runs(self):
        for way in (1, -1):
            for byte, sign in ((0x62, -1), (0x80, 0), (0x9E, 1)):
                self.field(byte, way)
                runner = self.man(0, 0, 0, 10)
                self.put(self.ball, runner)
                pull = self.pull(runner)
                self.assertEqual((pull > 0) - (pull < 0), sign, (way, byte))
                if sign:
                    self.assertAlmostEqual(abs(pull), 2.4, places=3)

    def test_who_is_left_alone(self):
        self.field(0x9E)
        runner = self.man(0, 0, 0, 10)
        self.put(self.ball, runner)
        self.put(self.controller, 0)                           # a person with the ball runs where he likes
        self.assertEqual(self.pull(runner), 0)
        self.put(self.controller, 0xFFFFFFFF)
        past = self.man(0, 1, 0, 40)
        self.put(self.ball, past)
        self.assertEqual(self.pull(past), 0)                   # past the coverage
        self.put(0xE602B4, 4)
        self.put(self.ball, runner)
        self.assertEqual(self.pull(runner), 0)                 # not a kick
        self.put(0xE602B4, 2)
        self.assertNotEqual(self.pull(runner), 0)
        self.put(self.ball, 0)
        self.assertEqual(self.pull(runner), 0)                 # nobody has the ball yet

    def test_the_25th_anniversary_returns_are_the_originals(self):
        self.field(0x9E, node=OLD)
        runner, blocker = self.man(0, 0, 0, 10), self.man(0, 5, 0, 35)
        near, wide = self.man(1, 1, 0, 38, -8), self.man(1, 2, 3, 38, -8)
        self.put(self.ball, runner)
        self.assertEqual(self.pull(runner), 0)
        out = self.new(16)
        self.assertEqual(self.call("seal", blocker, wide, out), wide)
        self.assertEqual(self.getf(out), 0)
        self.assertNotEqual(near, wide)

    def test_a_blocker_takes_the_man_on_the_far_side_from_the_lane(self):
        for way in (1, -1):
            for byte, side in ((0x62, 1), (0x9E, -1)):
                self.field(byte, way)
                runner, blocker = self.man(0, 0, 0, 10), self.man(0, 5, 0, 35)
                men = {s: self.man(1, 2 + s, s * 1.0, 40, -8) for s in (-1, 1)}
                gone = self.man(1, 7, 0, 36, 8)                # nearest of all, but he runs away
                self.put(self.ball, runner)
                out, before = self.new(16), self.getf(self.get(runner + 0x18) + 0x30)
                self.assertEqual(self.call("seal", blocker, gone, out), men[side], (way, byte))
                self.assertEqual(self.get(self.get(self.get(blocker + 0x20) + 0x310) + 0x40), men[side])
                self.assertLess(-self.getf(out) * way * side, -10 * YARD)       # he meets him from the lane's side
                self.assertEqual(self.getf(self.get(runner + 0x18) + 0x30), before)      # and the runner was not moved

    def test_the_second_deep_man_goes_for_the_first_man_in_the_lane(self):
        self.field(0x62)
        runner, leader = self.man(0, 0, 0, 10), self.man(0, 1, 4, 12)
        in_lane, near = self.man(1, 2, -9, 30, -8), self.man(1, 3, 4, 25, -8)
        self.put(self.ball, runner)
        self.assertEqual(self.call("seal", leader, near, self.new(16)), in_lane)

    def test_an_engaged_blocker_and_a_man_without_a_target_ahead_keep_theirs(self):
        self.field(0x62)
        runner, blocker = self.man(0, 0, 0, 10), self.man(0, 5, 0, 35)
        his, other = self.man(1, 2, -5, 40, -8), self.man(1, 3, 1, 38, -8)
        self.put(self.ball, runner)
        self.put(self.get(blocker + 0x24) + 0x38, 2)
        self.assertEqual(self.call("seal", blocker, his, self.new(16)), his)
        self.put(self.get(blocker + 0x24) + 0x38, 0)
        self.assertEqual(self.call("seal", blocker, his, self.new(16)), other)
        for man in (his, other):
            self.putf(self.get(man + 0x18) + 0x38, (20 - 50) * YARD)               # both are past him
        self.assertEqual(self.call("seal", blocker, his, self.new(16)), his)


if __name__ == "__main__":
    unittest.main()
