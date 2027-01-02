"""Hotfix 81.2: the linebackers shift before the snap again (left trigger held, right stick).

Reported on beta 81 and 81.1 by three people: the line and the secondary move, the linebackers don't. The game calls a
defender a linebacker for that shift when the second or third spot of his formation record lies a yard or more from the first
(0x1917D0). The 136 fronts of the 2026 books repeated the first spot, so nobody counted and nobody moved.

Offline: the rules against the 2004 fronts, and the build step that fills the books. Unicorn: the game's own test on real
records before and after."""
from __future__ import annotations

import struct
import unittest

from mod_editor.core import nfl2k5_coach_ai as coach_ai
from mod_editor.core import nfl2k5_play_calling as calling
from mod_editor.core import nfl2k5_play_codec as codec
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, retail_bytes

END, TACKLE, OUTSIDE, INSIDE, SAFETY, CORNER = 12, 13, 14, 15, 16, 18
DB = [(SAFETY, (640, 1188)), (SAFETY + 1, (-640, 1097)), (CORNER, (1371, 365)), (CORNER, (-1371, 365))]
FOUR = [(END, (365, 0)), (END, (-365, 0)), (TACKLE, (150, 0)), (TACKLE, (-150, 0))]
# (front, {slot: (spot away from the ball, spot toward it)} as the 2004 game has them)
RETAIL = {
    "4-3": (FOUR + [(INSIDE, (402, 365)), (OUTSIDE, (0, 457)), (INSIDE, (-402, 365))] + DB,
            {4: ((596, 0), (283, 409)), 5: ((-204, 461), (-4, 457)), 6: ((-600, -8), (-274, 404))}),
    "Nickel": (FOUR + [(INSIDE, (244, 457)), (OUTSIDE, (-244, 457)), (SAFETY, (-914, 548))] + DB,
               {4: ((592, 322), (52, 448)), 5: ((-592, 339), (-47, 452))}),
    "Dime": (FOUR + [(SAFETY, (822, 457)), (OUTSIDE, (0, 457)), (SAFETY, (-914, 548))] + DB, {5: ((-235, 452), (0, 457))}),
}
# fronts of the 2026 books, each with the people who move
OURS = {
    "4-3 Under": [(END, (430, 0)), (END, (-365, 0)), (TACKLE, (200, 0)), (TACKLE, (-50, 0)),
                  (OUTSIDE, (300, 503)), (OUTSIDE, (40, 457)), (OUTSIDE, (-470, 320))] + DB,
    "Bear 46": [(END, (365, 0)), (END, (-365, 0)), (TACKLE, (0, 0)), (TACKLE, (-200, 0)),
                (OUTSIDE, (330, 274)), (OUTSIDE, (0, 411)), (OUTSIDE, (-430, 274))] + DB,
    "3-4 Okie": [(END, (255, 0)), (END, (-365, 0)), (TACKLE, (0, 0)), (TACKLE, (520, 91)), (TACKLE, (-580, 91)),
                 (OUTSIDE, (183, 457)), (OUTSIDE, (-183, 457))] + DB,
    "Nickel Mug": [(END, (560, 0)), (END, (-515, 0)), (TACKLE, (255, 0)), (TACKLE, (-255, 0)),
                   (OUTSIDE, (80, 100)), (OUTSIDE, (-80, 100)), (SAFETY, (-914, 548))] + DB,
}


def front(rows, flags=0x80500, name=0):
    slots = [codec.FormationSlot(0, codec.NO_MIRROR, 1, [x] * 3, [z] * 3) for _, (x, z) in rows]
    return codec.FormationRecord(name, flags, bytes(5), bytes(11), 0, slots)


def spots(rows):
    return codec.shift_spots([at for _, at in rows], [kind for kind, _ in rows])


class Rules(unittest.TestCase):
    def test_they_follow_the_2004_fronts(self):
        for name, (rows, retail) in RETAIL.items():
            found = spots(rows)
            self.assertEqual({s for s, v in enumerate(found) if v}, set(retail), name)
            for s, pair in retail.items():
                for mine, theirs in zip(found[s], pair):
                    self.assertLessEqual(max(abs(mine[0] - theirs[0]), abs(mine[1] - theirs[1])), 12, (name, s, mine, theirs))

    def test_our_fronts(self):
        for name, rows in OURS.items():
            found = spots(rows)
            self.assertEqual({s for s, v in enumerate(found) if v}, {s for s, (k, _) in enumerate(rows) if k == OUTSIDE}, name)
            for s, pair in enumerate(found):
                if not pair:
                    continue
                x, z = rows[s][1]
                (ax, az), (bx, bz) = pair
                self.assertGreater((ax - x) ** 2 + (az - z) ** 2, codec.SHIFT_LEAST_CM ** 2, (name, s))
                self.assertTrue(0 <= az <= 503 and 0 <= bz <= 503 and abs(ax) <= 800, (name, s, pair))      # never offside
                for t, (kind, (lx, lz)) in enumerate(rows):                                      # never in a lineman
                    if kind in (END, TACKLE):
                        for px, pz in pair:
                            self.assertTrue(abs(px - lx) >= 100 or abs(pz - lz) >= 100, (name, s, t, pair))

    def test_offense_and_kicks_stay(self):
        for flags in (0x80100, 0x80800):
            record = front(OURS["Bear 46"], flags)
            before = record.to_bytes()
            record.set_shift_spots([k for k, _ in OURS["Bear 46"]])
            self.assertEqual(record.to_bytes(), before)


class Step(unittest.TestCase):
    def book(self, records, codes):
        out = bytearray(32 + coach_ai.BODY_SIZE)
        out[32 + 12:32 + 16] = b"PLAY"
        struct.pack_into("<I", out, 32 + 0x34, len(records))
        out[32 + 0x993C + 5:32 + 0x993C + 16] = bytes(codes)
        for index, record in enumerate(records):
            at = 32 + 0x134 + 0xB4 * index
            out[at:at + 0xB4] = record.to_bytes()
        name = 32 + 0x134 + 0xB4 * len(records)
        out[name:name + 12] = "*Drill".encode("utf-16le")
        return bytes(out), name

    def test_it_fills_ours_and_leaves_the_rest(self):
        rows = OURS["Bear 46"]
        ours, own, drill = front(rows), front(rows), front(rows)
        own.slots[4].x[1] += 200                                        # a front that already shifts, as those of 2004
        drill.name_field = 0xB4 + 1                                     # the third record: its name follows the records
        book, _ = self.book([ours, own, drill], [k for k, _ in rows])
        after, count = calling.with_motion(book)
        read = lambda blob, i: codec.FormationRecord.from_bytes(blob[32 + 0x134 + 0xB4 * i:32 + 0x134 + 0xB4 * (i + 1)])
        self.assertEqual((count, [read(after, i).shifts() for i in range(3)]), (1, [True, True, False]))
        self.assertEqual(read(book, 0).shifts(), False)
        for i in (1, 2):
            self.assertEqual(read(after, i), read(book, i))
        line_up = lambda r: [(s.x[0], s.z[0], s.stance, s.mirror_partner) for s in r.slots]
        self.assertEqual(line_up(read(after, 0)), line_up(read(book, 0)))           # where they line up is the same
        self.assertEqual(calling.with_motion(after), (after, 0))


@unittest.skipUnless(HAVE_UC, "unicorn is not installed")
class Native(unittest.TestCase):
    """0x1917D0, the game's own question who is a linebacker, with all of its code."""
    TEAM, CALL, FORM, MAN, SIDE, GOAL, STATE = (0x3000000 + 0x200 * i for i in range(7))
    SP, BACK = 0x3008000, 0x3007000

    def movers(self, record):
        from unicorn import UC_ARCH_X86, UC_MODE_32, Uc
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_ESP
        uc, image = Uc(UC_ARCH_X86, UC_MODE_32), XbeImage(retail_bytes())
        uc.mem_map(0x3000000, 0x10000)
        for page in (0x190000, 0x191000, 0x4E4000, 0x4E5000, 0x4EE000, 0x509000, 0x50A000):
            uc.mem_map(page, 0x1000)
            uc.mem_write(page, image.read(page, 0x1000))
        uc.mem_map(0xE60000, 0x1000)
        put = lambda at, *words: uc.mem_write(at, struct.pack(f"<{len(words)}I", *words))
        put(0xE60280, self.TEAM, self.TEAM)
        put(0xE602EC, self.STATE)
        put(self.TEAM + 8, self.SIDE, self.CALL)
        put(self.SIDE + 0xC, self.GOAL)
        uc.mem_write(self.GOAL + 4, struct.pack("<f", 4572.0))
        put(self.CALL + 8, self.FORM)
        uc.mem_write(self.FORM, record.to_bytes())
        put(self.MAN + 0x38, self.TEAM)
        found = set()
        for slot in range(11):
            uc.mem_write(self.MAN + 0x2E, bytes([slot]))
            put(self.SP, self.BACK)
            uc.reg_write(UC_X86_REG_ESP, self.SP)
            uc.reg_write(UC_X86_REG_ECX, self.MAN)
            uc.emu_start(0x1917D0, self.BACK, count=5000)
            if uc.reg_read(UC_X86_REG_EAX):
                found.add(slot)
        return found

    def test_who_moves(self):
        for name, rows in OURS.items():
            record = front(rows)
            self.assertEqual(self.movers(record), set(), name)                      # beta 81 and 81.1: nobody
            record.set_shift_spots([k for k, _ in rows])
            self.assertEqual(self.movers(record), {s for s, (k, _) in enumerate(rows) if k == OUTSIDE}, name)


if __name__ == "__main__":
    unittest.main()
