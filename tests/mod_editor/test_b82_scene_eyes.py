"""b82: a scene that looks for the man a controller steers goes on when there is none.

Three MyCareer games stopped for good at the end of the first quarter (2026-12-26): MyPlayer was on the bench, so no man on the
field was steered, and presentation script command 82 (0x89930) read through address 0. The command runs here as x86, on the
game of 2004 (where the fault is shown) and with the repair, with a field of 22 men whose lists the test lays out."""
import struct
import unittest

from mod_editor.core import nfl2k5_show_block_guard as guard
from tests.mod_editor.test_b81_ot_show_block import HAVE_UC, Machine, _retail

COMMAND, FIELD, FIRST = 0x89930, 0xE60268, 0x03001000
SIDES, NOBODY, PAD, PLACES = (0xE5FC20, 0xE5FC60), 0xFFFFFFFF, 0x0300E000, 0x03004000


class Field(Machine):
    STUBS = {**Machine.STUBS, 0x88720: ("shot", 0), 0x5E9C0: ("camera", 0), 0x5E5C0: ("cut", 0), 0x709B0: ("pad_in", 0),
             0x709A0: ("pad_mode", 0), 0x7A230: ("eyes", 0)}
    RESULTS = {**Machine.RESULTS, "pad_in": 1, "pad_mode": 1}

    def __init__(self, xbe, steered=None, out=(), empty=False):
        super().__init__(xbe)
        self.men = [FIRST + 0x100 * i for i in range(22)]
        for at in (FIELD, SIDES[0] + 4, SIDES[1] + 4):
            self.put(at, 0)
        if not empty:
            self.put(FIELD, self.men[0])
            for s, side in enumerate(SIDES):
                self.put(side + 4, self.men[11 * s])
        for i, man in enumerate(self.men):
            self.put(man + 0x30, self.men[i + 1] if i < 21 else 0)
            self.put(man + 0x34, self.men[i + 1] if i % 11 < 10 else 0)
            self.put(man + 0x38, SIDES[i // 11])
            self.put(man + 0x48, int(i in out))
            self.put(man + 0x0C, PAD + 4 * i)
            self.put(PAD + 4 * i, 0 if i == steered else NOBODY)
            self.put(man + 0x18, PLACES + 0x40 * i)                    # where he stands: +0x30, +0x38
            self.put(PLACES + 0x40 * i + 0x30, struct.unpack("<I", struct.pack("<f", 7.0 * (i * 5 % 11)))[0])
            self.put(man + 0x20, PLACES + 0x1000)
        self.put(PLACES + 0x1000 + 0x310, PLACES + 0x2000)             # the point the command measures from: 0, 0

    def eyes(self):
        return [ecx for name, ecx, *_ in self.calls if name == "eyes"]


@unittest.skipUnless(HAVE_UC and _retail() is not None, "Unicorn and the pinned retail USA XBE are required")
class SceneEyes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = _retail()
        cls.fixed = guard.apply(cls.retail)[0]

    def test_nobody_steered(self):
        for empty in (False, True):
            with self.subTest(empty=empty):
                with self.assertRaisesRegex(AssertionError, "faulted at 0x899b4"):
                    Field(self.retail, empty=empty).call(COMMAND)
                m = Field(self.fixed, empty=empty)
                m.call(COMMAND)
                self.assertEqual(m.eyes(), [])
                self.assertEqual([name for name, *_ in m.calls][:3], ["shot", "camera", "cut"])   # the scene's picture as before
                self.assertEqual(m.code_writes, [])

    def test_a_steered_man_as_in_2004(self):
        for steered in (0, 5, 10, 11, 21):
            side = range(11) if steered < 11 else range(11, 22)
            for out in ((), (0, 11), (0, 1, 2, 11, 12), tuple(side), tuple(i for i in side if i != steered)):
                if steered in out:
                    continue
                with self.subTest(steered=steered, out=out):
                    old, new = Field(self.retail, steered, out), Field(self.fixed, steered, out)
                    for m in (old, new):
                        m.call(COMMAND)
                    self.assertEqual(new.calls, old.calls)
                    there = [i for i in side if i not in out]
                    self.assertEqual(new.eyes(), [new.men[max(there, key=lambda i: i * 5 % 11)]] if [i * 5 % 11 for i in there] != [0] else [])

    def test_a_side_whose_men_all_stand_out(self):
        """The first man steered, his side's list all out: the way out is the old one."""
        for xbe in (self.retail, self.fixed):
            m = Field(xbe, 0)
            m.put(SIDES[0] + 4, 0)
            m.call(COMMAND)
            self.assertEqual(m.eyes(), [])


if __name__ == "__main__":
    unittest.main()
