"""Hotfix 81.1: an overturned ruling is booked to the play that was reviewed (nfl2k5_overturn_log).

The overturn's booking call (0x1E8350..0x1E835B: mov edi, [esp+0x14]; mov ecx, edi; call 0xA0520) runs from the pinned USA
retail default.xbe (skipped when absent) in Unicorn, with the game's own 0xA86C0 / 0xA8650 / 0xA7CD0 / 0xA7DA0 / 0xA7940
choosing the play, over a play-event ring and event list laid out as the game keeps them (0xB6E7F0 + 0x4B0 per play,
+0x4A0/+0x4A4 its first and end event, 64-byte events at 0xB667E0 whose first word is the type; 0x23 = booked). 0xA0520 is
replaced by a stop that records which play is current when the real play gets booked.

Seen in the running game (12/31, v0.10): a fourth-down stop challenged at the next call screen, the real record a
touchdown of the club that was stopped: the scoreboard read 1 for the scorer and 6 for the other club (Bardock11's
report). With the routine the same moment books the play to the reviewed play's event and the drive log stays right.
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_overturn_log as overturn
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe

try:
    import unicorn as uc
    from unicorn import x86_const as x86
except ImportError:  # pragma: no cover
    uc = None

RING, EVENTS, CURRENT = 0xB6E7F0, 0xB667E0, 0xB6FF64
BOOKED, REWOUND = 0x23, 0x65          # 0x65: the event the rollback rewinds to (0x1B9DA0 -> 0xA86F0)
START, AFTER = 0x1E8350, 0x1E835B
STACK, RECORD = 0x3100000, 0x3000000


class Machine:
    def __init__(self, payload):
        self.uc = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
        image = XbeImage(payload)
        pages = {}
        for section in image.sections:
            permission = uc.UC_PROT_READ | (uc.UC_PROT_WRITE if section.writable else 0) | (uc.UC_PROT_EXEC if section.flags & 4 else 0)
            for va in range(section.start & -4096, (section.end + 4095) & -4096, 4096):
                pages[va] = pages.get(va, 0) | permission
        ranges = []
        for va, permission in sorted(pages.items()):
            if ranges and ranges[-1][1] == va and ranges[-1][2] == permission:
                ranges[-1][1] += 4096
            else:
                ranges.append([va, va + 4096, permission])
        for start, end, permission in ranges:
            self.uc.mem_map(start, end - start, permission | uc.UC_PROT_WRITE)
        for section in image.sections:
            if section.raw_size:
                self.uc.mem_write(section.start, image.read(section.start, section.raw_size))
        self.uc.mem_map(RECORD, 0x1000)
        self.uc.mem_map(STACK - 0x10000, 0x20000)

    def u32(self, va, value=None):
        if value is None:
            return struct.unpack("<I", self.uc.mem_read(va, 4))[0]
        self.uc.mem_write(va, struct.pack("<I", value & 0xFFFFFFFF))

    def play(self, number, first, types):
        base = RING + (number % 5) * 0x4B0
        self.u32(base, number)
        self.u32(base + 0x4A0, first)
        self.u32(base + 0x4A4, first + len(types))
        for k, kind in enumerate(types):
            self.u32(EVENTS + (first + k) * 64, kind)

    def run(self, start, stop, esp):
        seen = []

        def code(u, address, size, _):
            if address == overturn.BOOK_PLAY:
                seen.append((self.u32(CURRENT), u.reg_read(x86.UC_X86_REG_ECX)))
                sp = u.reg_read(x86.UC_X86_REG_ESP)
                u.reg_write(x86.UC_X86_REG_EIP, self.u32(sp))
                u.reg_write(x86.UC_X86_REG_ESP, sp + 4)
            elif address == stop:
                u.emu_stop()
        self.uc.reg_write(x86.UC_X86_REG_ESP, esp)
        hook = self.uc.hook_add(uc.UC_HOOK_CODE, code)
        try:
            self.uc.emu_start(start, 0, timeout=20_000_000, count=600)
        finally:
            self.uc.hook_del(hook)
        return seen

    def answer(self, site, current):
        """EAX after the call at SITE (one of the three places that ask for the reviewed play)."""
        self.u32(CURRENT, current)
        self.run(site, site + 5, STACK - 0x80)
        return self.uc.reg_read(x86.UC_X86_REG_EAX)

    def overturn(self, current, rewind_to=None):
        """The overturn's two places as the game runs them: its first call of 0xA86C0 (0x1E8157; EAX must come back as the
        2004 call gives it), then, optionally, the rollback's rewind of the current play (0xA86F0: current := REWIND_TO, its
        events cut behind event 0x65, which drops its booked mark), then the booking (0x1E8350..0x1E835B with 0xA0520 stopped).
        Returns (EAX after 0x1E8157, [(current play, ECX) while 0xA0520 runs], current play afterwards, registers)."""
        self.u32(CURRENT, current)
        esp = STACK - 0x80
        self.run(overturn.KEEP_SITE, overturn.KEEP_SITE + 5, esp)
        eax = self.uc.reg_read(x86.UC_X86_REG_EAX)
        if rewind_to is not None:
            base = RING + (rewind_to % 5) * 0x4B0
            first, end = self.u32(base + 0x4A0), self.u32(base + 0x4A4)
            cut = next(i for i in range(first, end) if self.u32(EVENTS + i * 64) == REWOUND) + 1
            self.u32(base + 0x4A4, cut)
            self.u32(CURRENT, rewind_to)
        self.u32(esp + 0x14, RECORD)
        for name, value in (("EBP", 0x5150), ("EBX", 0xB0B0), ("ESI", 0x5151), ("EDI", 0)):
            self.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
        seen = self.run(START, AFTER, esp)
        regs = {name: self.uc.reg_read(getattr(x86, "UC_X86_REG_" + name)) for name in ("ESP", "EBP", "EBX", "ESI", "EDI", "EIP")}
        return eax, seen, self.u32(CURRENT), regs


@unittest.skipUnless(uc is not None, "Unicorn is required for bounded instruction replay")
class BookingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.payload, cls.receipt = overturn.apply(cls.retail)

    def machine(self, payload, *, marked=False, between=False):
        m = Machine(payload)
        m.play(16, 10, (0x5, 0x8, BOOKED))                                  # the play before: booked
        m.play(17, 13, (0x5, REWOUND, 0x6, BOOKED) if marked else (0x5, 0x6, BOOKED))   # the reviewed play, booked at its whistle
        if between:                                                          # an event between it and the review (a timeout,
            m.play(18, 17, (0x7, 0x2A))                                      # the two-minute warning ...), not a play
            m.play(19, 19, (0x7, 0x58))
        else:
            m.play(18, 17, (0x7, 0x58))                                      # the next play's event, opened for its call screen
        return m

    def test_without_a_rewind_the_2004_game_books_the_real_play_into_the_next_plays_event(self):
        eax, seen, after, _ = self.machine(self.retail).overturn(current=18)
        self.assertEqual(eax, 17)
        self.assertEqual(seen, [(18, RECORD)])      # the fault: the next play's event, whose offense is the other club
        self.assertEqual(after, 18)

    def test_without_a_rewind_the_routines_book_it_to_the_reviewed_play_and_put_the_current_play_back(self):
        eax, seen, after, regs = self.machine(self.payload).overturn(current=18)
        self.assertEqual(eax, 17)                   # the overturn's own ESI is what the 2004 call gives
        self.assertEqual(seen, [(17, RECORD)])
        self.assertEqual(after, 18)
        self.assertEqual(regs["ESP"], STACK - 0x80)
        self.assertEqual((regs["EBP"], regs["EBX"], regs["ESI"], regs["EDI"]), (0x5150, 0xB0B0, 0x5151, RECORD))
        self.assertEqual(regs["EIP"], AFTER)

    def test_after_the_games_own_rewind_both_book_the_reviewed_play(self):
        for payload in (self.retail, self.payload):
            eax, seen, after, regs = self.machine(payload, marked=True).overturn(current=18, rewind_to=17)
            self.assertEqual(eax, 17)
            self.assertEqual(seen, [(17, RECORD)])  # 0xA86C0 asked now would say 16 (the cut dropped the booked mark)
            self.assertEqual(after, 17)
            self.assertEqual(regs["ESP"], STACK - 0x80)

    def test_a_review_at_the_whistle_books_exactly_as_the_2004_game(self):
        for payload in (self.retail, self.payload):
            eax, seen, after, regs = self.machine(payload).overturn(current=17)
            self.assertEqual(eax, 17)
            self.assertEqual(seen, [(17, RECORD)])
            self.assertEqual(after, 17)
            self.assertEqual(regs["ESP"], STACK - 0x80)

    def test_with_an_event_between_the_2004_game_names_that_event_and_the_routines_name_the_play(self):
        eax, seen, after, _ = self.machine(self.retail, between=True).overturn(current=19)
        self.assertEqual((eax, seen, after), (18, [(19, RECORD)], 19))       # not a play, and the next play's event
        eax, seen, after, _ = self.machine(self.payload, between=True).overturn(current=19)
        self.assertEqual((eax, seen, after), (17, [(17, RECORD)], 19))

    def test_the_rollback_and_its_rewind_ask_the_kept_play(self):
        for between, current, wanted_2004 in ((False, 18, 17), (True, 19, 18)):
            m = self.machine(self.retail, between=between)
            self.assertEqual(m.answer(overturn.ROLLBACK_SITE, current), wanted_2004)
            self.assertEqual(m.answer(overturn.REWIND_SITE, current), wanted_2004)
            m = self.machine(self.payload, between=between)
            self.assertEqual(m.answer(overturn.KEEP_SITE, current), 17)
            self.assertEqual(m.answer(overturn.ROLLBACK_SITE, current), 17)
            self.assertEqual(m.answer(overturn.REWIND_SITE, current + 7), 17)   # whatever the current play is by then

    def test_with_no_booked_play_in_the_ring_the_2004_answer_stands(self):
        m = Machine(self.payload)
        for number, first in ((20, 30), (21, 32), (22, 34), (23, 36), (24, 38)):
            m.play(number, first, (0x7, 0x58))
        self.assertEqual(m.answer(overturn.KEEP_SITE, 24), 23)

    def test_the_sites_the_routines_and_the_receipt(self):
        image = XbeImage(self.payload)
        code_va, data_va = int(self.receipt["code_va"], 16), int(self.receipt["data_va"], 16)
        self.assertEqual(image.read(overturn.SITE, 5), b"\xe8" + struct.pack("<i", code_va - overturn.SITE - 5))
        self.assertEqual(image.read(overturn.KEEP_SITE, 5), b"\xe8" + struct.pack("<i", code_va + 0x30 - overturn.KEEP_SITE - 5))
        for site in (overturn.ROLLBACK_SITE, overturn.REWIND_SITE):
            self.assertEqual(image.read(site, 5), b"\xe8" + struct.pack("<i", code_va + 0x20 - site - 5))
        self.assertEqual(image.read(code_va, overturn.CODE_SIZE), overturn.code_for(code_va, data_va))
        self.assertEqual(image.read(data_va, overturn.DATA_SIZE), bytes(overturn.DATA_SIZE))
        self.assertEqual([e["va"] for e in self.receipt["edits"]],
                         [hex(overturn.KEEP_SITE), hex(overturn.ROLLBACK_SITE), hex(overturn.REWIND_SITE), hex(overturn.SITE)])
        self.assertEqual(overturn.status(self.retail), "retail")
        self.assertEqual(overturn.status(self.payload), "applied")
        self.assertEqual(overturn.apply(self.payload)[1]["status"], "already_applied")

    def test_a_foreign_site_is_refused(self):
        image = XbeImage(self.retail)
        buf = bytearray(self.retail)
        off = image.offset(overturn.KEEP_SITE, 5)
        buf[off:off + 5] = b"\x90" * 5
        self.assertEqual(overturn.status(bytes(buf)), "foreign")
        with self.assertRaises(overturn.OverturnLogError):
            overturn.apply(bytes(buf))


if __name__ == "__main__":
    unittest.main()
