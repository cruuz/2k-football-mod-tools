"""Hotfix 81.2: two delays of game that were not the offense's fault.

Reported on 81.1: a defensive tackle who is sent to the other side of the offensive line as the huddle breaks hangs there and the
computer never snaps (GitHub issue 3); and in computer against computer the full-screen list of injured players eats the play
clock. Both are in the 2004 game as well.

Unicorn: the game's own per-frame step at 0x158F14, its "is this team in place" (0x1580F0) and "may the play become ready"
(0x158C90), and the quarterback's own look at the defense (0x1FFEF3), before and after the change."""
from __future__ import annotations

import struct
import unittest

from mod_editor.core import nfl2k5_run_lane as lane
from mod_editor.core import nfl2k5_rdata_sites as sites
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, retail_bytes

HUDDLE, LINE, LIVE, AFTER, PAGE = 12, 13, 14, 18, 11
KICKOFF, TRY, SCRIMMAGE = 2, 3, 4
SET, WAIT = 2, 0                                    # bit 1 of the call's flags: the whole team is in its place


class Bytes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.after = lane.apply(cls.retail)[0]

    def test_the_form_of_the_last_release_gets_it_in_place(self):
        older = self.retail
        for group in (lane.LANE_SITES, lane.TOSS_SITES):
            older = sites.apply(older, group, lane.OWNER)[0]
        self.assertEqual((lane.status(older), lane.delay_status(older)), ("older", "retail"))
        self.assertEqual(lane.apply(older)[0], self.after)
        with_motion = sites.apply(older, lane.MOTION_SITES, lane.OWNER)[0]
        self.assertEqual((lane.status(with_motion), lane.apply(with_motion)[0]), ("older", self.after))
        self.assertEqual((lane.status(self.after), lane.delay_status(self.after)), ("applied", "applied"))
        alone = sites.apply(self.retail, lane.DELAY_SITES, lane.OWNER)[0]
        self.assertEqual(lane.status(alone), "foreign")

    def test_foreign_bytes_are_refused(self):
        for va in (lane.DELAY_VA, lane.DELAY_VA + 127, lane.DELAY_HOOK_VA + 5):
            payload = bytearray(self.retail)
            payload[XbeImage(self.retail).offset(va)] ^= 1
            self.assertEqual(lane.status(bytes(payload)), "foreign")
            with self.assertRaises(ValueError):
                lane.apply(bytes(payload))

    def test_nothing_else_uses_the_place(self):
        """No call, jump or pointer of the original leads into the function the new lines live in."""
        image = XbeImage(self.retail)
        text = next(s for s in image.sections if s.name == ".text")
        raw = image.read(text.start, text.raw_size)
        inside = range(lane.DELAY_VA, lane.DELAY_VA + len(lane.DELAY_RETAIL))
        found = [text.start + i for i in range(len(raw) - 5) if raw[i] in (0xE8, 0xE9)
                 and text.start + i + 5 + struct.unpack_from("<i", raw, i + 1)[0] in inside]
        found += [va for va in inside if self.retail.count(struct.pack("<I", va))]
        self.assertEqual(found, [])
        self.assertEqual(image.read(lane.DELAY_VA - 5, 5)[0], 0xC3)         # behind the end of the function before it
        self.assertEqual(image.read(0x4E6D50, 4), struct.pack("<f", 7.0))    # the game's own limit for a late defense


@unittest.skipUnless(HAVE_UC, "unicorn is not installed")
class Native(unittest.TestCase):
    OFF, DEF, CALLS, CLOCK, SP, BACK = 0x3000000, 0x3000100, 0x3000200, 0x3000400, 0x3008000, 0x3007000

    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.after = lane.apply(cls.retail)[0]

    def machine(self, payload, state, play, offense=SET, defense=WAIT, kind=SCRIMMAGE, clock=0):
        from unicorn import UC_ARCH_X86, UC_MODE_32, Uc
        uc = Uc(UC_ARCH_X86, UC_MODE_32)
        uc.mem_map(0x3000000, 0x10000)
        uc.mem_map(0xE60000, 0x1000)
        image = XbeImage(payload)
        for page in (0x158000, 0x154000, 0x1FF000, 0xAF000):
            uc.mem_map(page, 0x1000)
            uc.mem_write(page, image.read(page, 0x1000))
        uc.mem_write(0xAF260, b"\xc3")                                  # the announcement of the new state
        put = lambda at, *words: uc.mem_write(at, struct.pack(f"<{len(words)}I", *words))
        put(0xE60280, self.OFF, self.DEF)
        put(0xE60294, self.CLOCK)
        put(0xE602B4, kind, state)
        uc.mem_write(self.CLOCK + 0x10, struct.pack("<fII", play, 0, clock))
        for team, call, flags in ((self.OFF, self.CALLS, 0x42018 | offense), (self.DEF, self.CALLS + 0x100, 0x40009 | defense)):
            put(team + 0xC, call)
            put(call + 0x24, flags)
        return uc

    def frame(self, payload, state, play, **more):
        """One frame of 0x158F14 .. 0x158F22: (the state, the play clock, the defense's flags) after it."""
        from unicorn.x86_const import (UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_EDI, UC_X86_REG_ESI, UC_X86_REG_ESP)
        uc = self.machine(payload, state, play, **more)
        keep = {UC_X86_REG_ESI: 14, UC_X86_REG_EDI: 5, UC_X86_REG_EBX: 6, UC_X86_REG_EBP: 7, UC_X86_REG_ESP: self.SP}
        for register, value in keep.items():
            uc.reg_write(register, value)
        uc.emu_start(lane.DELAY_HOOK_VA, lane.DELAY_HOOK_VA + 14, count=1000)
        self.assertEqual({r: uc.reg_read(r) for r in keep}, keep)
        word = lambda at: struct.unpack("<I", uc.mem_read(at, 4))[0]
        return word(0xE602B8), struct.unpack("<f", uc.mem_read(self.CLOCK + 0x10, 4))[0], word(self.CALLS + 0x124)

    def quarterback_waits(self, payload, flags):
        """The end of his own wait (0x1FFEF3): True = he waits for the defense, False = he gets ready."""
        uc = self.machine(payload, HUDDLE, 5.0)
        uc.mem_write(self.CALLS + 0x124, struct.pack("<I", flags))
        from unicorn.x86_const import UC_X86_REG_EIP, UC_X86_REG_ESP
        uc.reg_write(UC_X86_REG_ESP, self.SP)
        uc.emu_start(0x1FFEF3, 0x1FFF02, count=4)
        return uc.reg_read(UC_X86_REG_EIP) == 0x1FFF02

    def test_a_late_defender_no_longer_holds_the_play(self):
        for play in (6.9, 3.0, 0.5):
            self.assertEqual(self.frame(self.retail, HUDDLE, play)[0], HUDDLE)          # the original waits until the flag
            state, clock, flags = self.frame(self.after, HUDDLE, play)
            self.assertEqual((state, round(clock, 1), flags), (LINE, play, 0x4000B))
            self.assertFalse(self.quarterback_waits(self.after, flags))
            self.assertTrue(self.quarterback_waits(self.after, 0x40009))

    def test_the_offense_still_has_to_be_in_place(self):
        for play in (6.9, 0.5):
            self.assertEqual(self.frame(self.after, HUDDLE, play, offense=WAIT)[0], HUDDLE)

    def test_before_the_last_seven_seconds_and_on_a_kickoff_nothing_changes(self):
        for kind, play in ((SCRIMMAGE, 24.0), (SCRIMMAGE, 7.0), (TRY, 7.5), (KICKOFF, 3.0), (KICKOFF, 24.0)):
            for offense in (SET, WAIT):
                for defense in (SET, WAIT):
                    rows = [self.frame(p, HUDDLE, play, kind=kind, offense=offense, defense=defense) for p in (self.retail, self.after)]
                    self.assertEqual(rows[0], rows[1])
                    self.assertEqual(rows[0][0], LINE if offense and defense else HUDDLE)

    def test_the_play_clock_stops_at_twenty_between_plays(self):
        for play, want in ((40.0, 40.0), (25.0, 25.0), (20.0, 20.0), (19.98, 20.0), (11.0, 20.0), (0.0, 20.0)):
            self.assertEqual(self.frame(self.retail, AFTER, play)[:2], (AFTER, struct.unpack("<f", struct.pack("<f", play))[0]))
            self.assertEqual(self.frame(self.after, AFTER, play)[:2], (AFTER, want))

    def test_a_stopped_play_clock_changes_nothing(self):
        """Practice, the lessons, an injury of a person's man: the play clock stands."""
        for clock in (2, 4, 6):
            for state in (HUDDLE, AFTER):
                for play in (0.0, 3.0, 11.0):
                    rows = [self.frame(p, state, play, clock=clock) for p in (self.retail, self.after)]
                    self.assertEqual(rows[0], rows[1])

    def test_no_other_state_is_touched(self):
        for state in (PAGE, LINE, LIVE, 5, 9, 10, 16, 17, 19):
            for play in (40.0, 11.0, 3.0):
                self.assertEqual(self.frame(self.after, state, play), self.frame(self.retail, state, play))


if __name__ == "__main__":
    unittest.main()
