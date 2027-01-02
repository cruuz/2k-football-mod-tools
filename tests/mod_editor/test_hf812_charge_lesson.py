"""Hotfix 81.2: the tutorial's lesson on charging can be passed (reported by three people on beta 81 and 81.1).

The lesson asks for a charged move, and its runner is no star: the star rule of the release cleared his charge. In the tutorial
(game mode 3) everybody charges as in the original now. Everywhere else the rule is the one of beta 81.1, answer for answer.
Native (Unicorn) on the pinned USA retail executable, with the machine of the 81.1 test; the 81.1 owner comes from the same
generator (``_hop_locked``)."""
from __future__ import annotations

import itertools
import unittest

from mod_editor.core import nfl2k5_abilities_runtime as patch
from mod_editor.core import nfl2k5_human_tap_burst as human
from tests.mod_editor import test_hf811_human_charge_meter as base
from tests.mod_editor.test_hf811_human_charge_meter import GENERATE, INSTANT, NON_STAR, SETTINGS, STAR, USE

TUTORIAL, MODE = 3, 0xE5FF80


def with_v811_owner(payload):
    a = patch.allocation(payload)
    content, _ = patch.code_for(a["va"], **{**patch._inspect(payload)[1]}, _hop_locked=True)
    buf = bytearray(payload)
    buf[a["raw"]:a["raw"] + a["size"]] = content
    human._seal_upgrade(payload, buf)
    return bytes(buf)


@unittest.skipUnless(base.Machine is not None and base.RETAIL.is_file(), "Unicorn and the pinned USA retail XBE are required")
class ChargeLesson(unittest.TestCase):
    machine, state, hold = (getattr(base.HumanChargeMeterTests, name) for name in ("machine", "state", "hold"))

    @classmethod
    def setUpClass(cls):
        base.HumanChargeMeterTests.setUpClass.__func__(cls)
        cls.v811 = with_v811_owner(cls.new)

    def at(self, payload, mode, **more):
        m = self.machine(payload, **more)
        m.u32(MODE, mode)
        return m

    def use(self, m, start):
        """A charged move asks for the charge: (allowed by the rule, the state after it)."""
        m.u32(m.S + 0x90, 0xA5A50000 | start[0])
        m.f32(m.S + 0x44, start[1])
        m.run(USE, stop=0x2DC808, return_address=0x2DC808)
        return self.state(m)

    def test_the_81_1_owner_is_known_and_gets_it_in_place(self):
        self.assertEqual((patch.revision(self.v811), patch.status(self.v811)), ("hop-lock-v811", "applied"))
        upgraded, _ = patch.apply_shared(self.v811, **SETTINGS)
        self.assertEqual(upgraded, self.new)
        self.assertEqual(patch.revision(self.new), "universal-sprint")

    def test_in_the_tutorial_a_runner_without_the_star_charges_fully(self):
        for controller in (0, 1, 2, 3):
            with self.subTest(controller=controller):
                m = self.at(self.new, TUTORIAL, controller=controller, word=NON_STAR)
                self.assertEqual(max(self.hold(m, 240)), 1.0)
                self.assertEqual((self.state(m), m.rumbles), ((3, 1.0), 1))
                old = self.at(self.v811, TUTORIAL, controller=controller, word=NON_STAR)
                self.assertLess(max(self.hold(old, 240)), 1.0)              # 81.1: the ring stops short, no charge

    def test_in_the_tutorial_he_can_use_it_like_a_star(self):
        for start in ((2, .5), (3, 1.0)):
            star = self.use(self.at(self.v811, 0, controller=0, word=STAR), start)
            self.assertEqual(self.use(self.at(self.new, TUTORIAL, controller=0, word=NON_STAR), start), star)
            self.assertEqual(self.use(self.at(self.v811, TUTORIAL, controller=0, word=NON_STAR), start), (0, 0.0))
        m = self.at(self.new, TUTORIAL, controller=0, word=NON_STAR)
        m.run(INSTANT)
        self.assertEqual(self.state(m), (3, 1.0))

    def test_everywhere_else_every_answer_is_the_one_of_81_1(self):
        starts = ((0, 0.0), (2, .5), (2, .76), (2, .99), (3, 1.0))
        for controller, word in itertools.product((0, 3, -1), (NON_STAR, STAR)):
            pair = [self.machine(payload, controller=controller, word=word) for payload in (self.new, self.v811)]
            for mode, held, start, phase in itertools.product((0, 1, 2, 4, 5, 6, 7, 8), (True, False), starts, (14, 7)):
                with self.subTest(controller=controller, word=hex(word), mode=mode, held=held, start=start, phase=phase):
                    rows = []
                    for m in pair:
                        m.rumbles = 0
                        m.u32(MODE, mode)
                        m.u32(0xE602B8, phase)
                        m.u32(m.T + 0x18, 0x20004 if held else 0x20000)
                        m.u32(m.S + 0x90, 0xA5A50000 | start[0])
                        m.f32(m.S + 0x44, start[1])
                        m.f32(m.S + 0x48, -1.0)
                        m.f32(0xB71D0C, .05)
                        row = []
                        for _ in range(3):
                            m.run(GENERATE)
                            row.append((self.state(m), m.read(m.T + 0x18), m.rumbles))
                        m.run("filter", regs={"EBX": m.P})
                        row.append((self.state(m), m.read(m.T + 0x18)))
                        m.run(INSTANT)
                        row += [self.state(m), self.use(m, start)]
                        rows.append(row)
                    self.assertEqual(rows[0], rows[1])


if __name__ == "__main__":
    unittest.main()
