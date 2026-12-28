"""A back who stands in the middle (Pistol, I, Singleback): the page draws his route to the side the game sends him to.

Seen in the game on 12/27: an own play's back ran to the slot's side, normal and flipped, while the page had drawn the
other side; and a route drawn by hand to the right would have been written so that he runs left. The game's own code
(0x225070 settles the side, 0x229ae0 builds the route) is run here when the original program is on the computer."""
from __future__ import annotations

import os
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_play_codec as codec
from mod_editor.core import nfl2k5_play_library as lib
from mod_editor.gui import create_play_wizard_qt as wizard
from mod_editor.gui.play_designer_qt import game_play_art, game_side

YD = codec.YD_CM
XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE") or ROOT / "extracted/ESPN NFL 2K5 (USA)/default.xbe")
SPOTS = (0.0, 0.15, -0.15, 3.0, -3.0)          # yards from the ball


def sides(xs) -> list[int]:
    """Where each leg goes: -1 left, 0 straight, 1 right, in playbook coordinates."""
    return [0 if abs(b - a) < 0.2 * YD else (1 if b > a else -1) for a, b in zip(xs, xs[1:])]


def drawn_sides(chain, x_yd: float) -> list[int]:
    start = (x_yd * YD, -7 * YD)
    art = game_play_art(codec.encode_chain(chain), start)
    return sides([start[0], *(segment.points[-1][0] for segment in art)])


def hand_drawn(points_yd, play_type: str = "pass") -> list:
    """The chain the Create a Play page keeps for a line drawn from the back, who carries the ball in a run."""
    page = SimpleNamespace(wiz=SimpleNamespace(current=SimpleNamespace(positions=[points_yd[0]])), _raw={},
                           spec=SimpleNamespace(kinds=[lib.HB], play_type=play_type, carrier_slot=0, assignments={}, direct_snap=False),
                           _refresh=lambda: None)
    page.wiz.current.positions = [(points_yd[0][0] * YD, points_yd[0][1] * YD)]
    wizard.AssignPage._drawn(page, 0, [(x * YD, z * YD) for x, z in points_yd])
    return page.spec.assignments[0].custom


LINES = [(x, to, [(x, -7), (x, -4), (x + to, z)]) for x in SPOTS for to in (8, -8) for z in (-4, 4)]


class MiddleBack(unittest.TestCase):
    def test_a_man_within_half_a_foot_counts_as_left(self):
        self.assertEqual([game_side(x) for x in (0, 15.24, -15.24, 15.3, -15.3, 300, -300)], [-1, -1, -1, 1, -1, 1, -1])

    def test_every_route_of_the_page_is_drawn_as_for_a_man_on_the_left(self):
        for route in lib.ROUTE_LIBRARY:
            with self.subTest(route=route.name):
                chain = lib.route_chain(route.name, None, 1)
                self.assertEqual(drawn_sides(chain, 0.0), drawn_sides(chain, -3.0))

    def test_the_drawing_starts_at_the_man_and_others_are_drawn_as_before(self):
        nodes = codec.encode_chain(lib.route_chain("Flat", 6, 1))
        self.assertEqual(game_play_art(nodes, (5.0, -640.0))[0].points[0], (5.0, -640.0))
        self.assertAlmostEqual(game_play_art(nodes, (5.0, -640.0))[0].points[-1][0], 5.0 - 6 * YD)
        for x in (300.0, -300.0):
            self.assertEqual(game_play_art(nodes, (x, -640.0)), codec.play_art(nodes, (x, -640.0)))

    def test_a_line_drawn_by_hand_is_drawn_back_to_its_own_side(self):
        for x, to, line in LINES:
            with self.subTest(x=x, to=to, line=line):
                self.assertEqual(drawn_sides(hand_drawn(line), x), [0, 1 if to > 0 else -1])

    def test_a_run_drawn_by_hand_goes_through_its_hole_and_on_to_the_same_side(self):
        for x in SPOTS:
            for to in (6, -6):
                with self.subTest(x=x, to=to):
                    chain = hand_drawn([(x, -7), (to, 0), (x + 2 * to, 8)], "run")
                    take, path = chain[1][1], chain[2][1]
                    self.assertEqual(codec.HANDOFF_HOLE_CM[take[2]] > 0, to > 0)
                    self.assertAlmostEqual(path[1], 2 * to * YD)
                    self.assertEqual(game_play_art(codec.encode_chain(chain), (x * YD, -7 * YD))[-1].points[-1][0],
                                     game_play_art(codec.encode_chain(chain), (x * YD, -7 * YD))[-1].points[0][0] + path[1])

    def test_blocks_are_drawn_to_the_side_they_name(self):
        for x in (-3.0, 3.0):
            pull = game_play_art(codec.encode_chain(lib.blocker_chain("pull-right", 1, True)), (x * YD, 0.0))
            self.assertGreater(pull[-1].points[-1][0], x * YD)

    def test_a_flat_behind_the_quarterback_starts_at_45_degrees(self):
        def page(back_x: float, quarterback_z: float, play_type: str = "pass"):
            spots = [(0.0, quarterback_z * YD), (3 * YD, 0.0), (-3 * YD, 0.0), (0.0, 0.0), (1.7 * YD, 0.0), (-1.7 * YD, 0.0),
                     (5 * YD, 0.0), (-8 * YD, 0.0), (15 * YD, -YD), (-15 * YD, -YD), (back_x * YD, -7 * YD)]
            kinds = [lib.QB, lib.T, lib.T, lib.C, lib.G, lib.G, lib.TE, lib.WR, lib.WR, lib.WR, lib.HB]
            spec = lib.PlaySpec(name="", play_type=play_type, positions=spots, kinds=kinds, assignments={})
            lib.default_assignments(spec, concept="Smash")
            plain = lib.build_chains(spec)
            return plain[10], wizard.AssignPage._past_the_quarterback(SimpleNamespace(spec=spec), list(plain))

        plain, chains = page(0, -4)
        self.assertEqual([node[1][0] for node in plain[1:]], [0, 5])
        self.assertEqual([node[1][0] for node in chains[10][1:]], [6, 5])
        self.assertAlmostEqual(chains[10][1][1][2] * 0.5 ** 0.5, plain[1][1][2], places=3)      # the same depth
        self.assertIs(chains[10][2], plain[2])
        for beside in (page(3, -4), page(-3, -4)):
            self.assertIs(beside[1][10], beside[0])


class GameCode(unittest.TestCase):
    """The original program's code against the page."""

    @classmethod
    def setUpClass(cls):
        try:
            import unicorn  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("unicorn is not installed")
        if not XBE.is_file():
            raise unittest.SkipTest("the original program is not on this computer")
        from tools.nfl2k5_back_throws_replay import NativeMachine
        cls.machine = NativeMachine(XBE.read_bytes())

    def game_sides(self, chain, x_yd: float, flip: bool, direction: int) -> list[int]:
        """Where each leg of the game's own route goes, in playbook coordinates (a flipped play is turned back)."""
        m, nodes = self.machine, codec.encode_chain(chain)
        first = next(i for i, node in enumerate(nodes) if node.op == 0x12)
        state, descriptor, stored = m.P + 0x600, m.P + 0x1900, m.P + 0x1910
        m.call(0x1A8BC0, ecx=0x521078)
        m.uc.mem_write(state, bytes(0x600))
        m.uc.mem_write(m.TEAM + 0x300, bytes(0x100))
        m.put(descriptor, 0)
        m.put(descriptor + 4, stored)
        m.uc.mem_write(stored, b"".join(node.to_bytes() for node in nodes))
        m.put(state + 0x41C, descriptor)
        m.uc.mem_write(state + 0x450, bytes([first]))
        m.put(state + 0x300, state + 0x240)
        m.put(state + 0x310, state - 0xB0)
        m.put(m.P + 0x24, m.P + 0x1A00)
        m.put(m.TEAM + 0xC, m.TEAM + 0x300)
        for index, value in enumerate(codec.Node.from_bytes(nodes[first].to_bytes(), flip).operands):
            m.f(state + 0x430 + index * 4, float(value))
        m.put(state + 0x420, (0x20000 if nodes[first].flags & 2 else 0) | (0x100 if flip else 0))
        m.put(0xE602B8, 14)
        m.put(0xE602B4, 4)
        m.uc.mem_write(m.P + 0x2E, bytes([10]))
        m.uc.mem_write(0xBDFCD0 + 20, b"\0")
        m.uc.mem_write(m.P + 0x2C, b"\1")
        m.uc.mem_write(m.P + 0x1035, b"\1")
        m.f(m.TEAM + 0x204, direction)
        turned = -1 if flip else 1
        m.vec(m.P + 0x530, (x_yd * YD * turned * direction, 0.0, -7 * YD * direction, 1.0))
        m.vec(m.P + 0x540, (0.0,) * 4)
        m.vec(m.CTX + 0x10, (0.0, 0.0, 0.0, 1.0))
        m.uc.mem_write(0xC16590, bytes(0x98))
        m.put(0xE5FC00, 0)
        m.f(m.CLOCK + 0x10, 1.0)
        m.call(0x225070, ecx=m.P, count=100000)
        m.call(0x229AE0, ecx=m.P, count=100000)
        table = bytes(m.uc.mem_read(0xC16590, 0x98))
        points = [struct.unpack_from("<3f", table, at) for at in range(12, 12 + 8 * 16, 16)]
        return sides([x * direction * turned for when, x, _z in points if when > 0])

    def test_the_page_draws_what_the_game_runs(self):
        for route in lib.ROUTE_LIBRARY:
            for x in SPOTS:
                chain = lib.route_chain(route.name, None, 1 if x >= 0 else -1)
                if any(op == 0x12 and vals[0] == 10 for op, vals in chain):       # a block, not a leg of a route
                    continue
                # These two block a man first, who isn't here: only where he goes in the end.
                seen = (lambda way: [v for v in way if v][-1:]) if route.name in ("Screen", "Block (stay in)") else list
                for flip in (False, True):
                    for direction in (1, -1):
                        with self.subTest(route=route.name, x=x, flip=flip, direction=direction):
                            self.assertEqual(seen(self.game_sides(chain, x, flip, direction)), seen(drawn_sides(chain, x)))

    def test_a_line_drawn_by_hand_runs_where_it_was_drawn(self):
        for x, to, line in LINES:
            for flip in (False, True):
                with self.subTest(x=x, to=to, line=line, flip=flip):
                    self.assertEqual(self.game_sides(hand_drawn(line), x, flip, 1), [0, 1 if to > 0 else -1])


if __name__ == "__main__":
    unittest.main()
