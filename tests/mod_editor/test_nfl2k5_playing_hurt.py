"""hf812: a man who may play hurt loses a few points, not ten to twenty (mod_editor/core/nfl2k5_playing_hurt.py).
Unicorn, the game's own code on the retail program."""
from __future__ import annotations

import random
import struct
import unittest

from mod_editor.core import mod_build
from mod_editor.core import nfl2k5_injured_reserve as reserve
from mod_editor.core import nfl2k5_playing_hurt as owner
from mod_editor.core.nfl2k5_roster_records import RosterDocument
from tests.mod_editor.test_b81_injured_reserve_screen import HAVE_UC
from tests.nfl2k5_supersim_draft_fixture import Machine, retail_bytes, retail_roster

MAN, RESULT = 0x3000400, 0x3000480
PROBABLE, QUESTIONABLE, DOUBTFUL, OUT = 1, 2, 3, 4


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class SiteTests(unittest.TestCase):
    def test_states(self):
        retail = retail_bytes()
        self.assertEqual(owner.status(retail), "retail")
        done, receipt = owner.apply(retail)
        self.assertEqual((owner.status(done), len(receipt["sites"]), len(done)), ("applied", 2, len(retail)))
        self.assertEqual(owner.apply(done)[0], done)
        at = owner.rdata.offset_of(done, owner.FACTOR + 3)
        broken = done[:at] + b"\xcc" + done[at + 1:]
        self.assertEqual(owner.status(broken), "foreign")
        with self.assertRaises(owner.PlayingHurtError):
            owner.apply(broken)

    def test_it_rides_with_the_injured_reserve_repair(self):
        retail = retail_bytes()
        self.assertEqual(mod_build._playing_hurt_with_ir(retail), (retail, None))
        guard = reserve.apply(retail, "guard", standard_guard=True)[0]
        done, receipt = mod_build._playing_hurt_with_ir(guard)
        self.assertEqual((receipt["status"], owner.status(done), reserve.status(done)), ("applied", "applied", reserve.status(guard)))
        self.assertEqual(mod_build._playing_hurt_with_ir(done), (done, None))


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class FactorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        retail = retail_bytes()
        cls.old, cls.new = (Machine(payload) for payload in (retail, owner.apply(retail)[0]))
        for m in (cls.old, cls.new):                                # call 0x246D80 / fstp [RESULT] / ret
            stub = m.STOP + 0x100
            m.uc.mem_write(stub, b"\xe8" + struct.pack("<i", 0x246D80 - stub - 5) + b"\xd9\x1d" + struct.pack("<I", RESULT) + b"\xc3")

    def man(self, m, record, kind, part, weeks=1):
        raw = bytearray(record)
        flags, injury = struct.unpack_from("<I", raw, 0x20)[0], struct.unpack_from("<H", raw, 0x28)[0]
        struct.pack_into("<I", raw, 0x20, flags & 0x3FFFFF | 0xC0000000 | weeks << 22)
        struct.pack_into("<H", raw, 0x28, injury & 0xFC00 | part << 5 | kind)
        raw[0x27] &= 0x8F
        m.uc.mem_write(MAN, bytes(raw))
        m.call(0x13E400, ecx=MAN)                                   # the game writes the status
        return m.uc.mem_read(MAN + 0x27, 1)[0] >> 4 & 7

    def overall(self, m, hurt):
        m.call(m.STOP + 0x100, ecx=MAN, edx=hurt)
        return 100 * m.f32(RESULT)

    def test_probable_and_questionable_lose_a_few_points_and_nobody_changes_his_status(self):
        rng, seen = random.Random(81), {n: [] for n in range(5)}
        body = retail_roster()
        men = [bytes(body[p.offset:p.offset + 0x54]) for p in RosterDocument(body).players]
        for record in rng.sample(men, 400):
            kind, part = rng.randrange(23), rng.randrange(1, 20)
            states = [self.man(m, record, kind, part) for m in (self.old, self.new)]
            self.assertEqual(*states)
            healthy, before = self.overall(self.old, 0), self.overall(self.old, 1)
            self.assertAlmostEqual(self.overall(self.new, 0), healthy, 3)
            now = self.overall(self.new, 1)
            self.assertEqual(self.new.uc.mem_read(MAN + 0x36, 28), record[0x36:0x52])      # the record's ratings stay
            self.assertEqual(self.new.call(0x13E190, ecx=MAN), states[0])                  # and the answer is the same again
            self.assertEqual(self.new.uc.mem_read(MAN + 0x27, 1)[0] >> 4 & 7, states[0])
            seen[states[0]].append((healthy - before, healthy - now))
        for state in (PROBABLE, QUESTIONABLE):
            self.assertTrue(seen[state])
            for before, now in seen[state]:
                self.assertGreater(now, 0)
                self.assertLess(now, .36 * before)
        self.assertLess(max(now for _before, now in seen[PROBABLE]), 4)
        self.assertLess(max(now for _before, now in seen[QUESTIONABLE]), 7)
        self.assertGreater(min(before for before, _now in seen[QUESTIONABLE]), 8)
        for state in (0, DOUBTFUL, OUT):
            for before, now in seen[state]:
                self.assertAlmostEqual(before, now, 2)


if __name__ == "__main__":
    unittest.main()
