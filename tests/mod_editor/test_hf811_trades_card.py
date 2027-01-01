"""Beta 81.1 (hf811 D2): SportsCenter's TRADES card names the club that GETS what is shown under it.

Cause. Each row of the game's news ledger for a trade (kind 7) names the club the man or pick LEAVES: the native trade
executor 0x2BC670 posts the rows of the trade record's first side ([+0x0C] men, [+0x18] picks) with the first club
[+0x08], and those of its second side with the second club [+0x20] (0x2BC818 to 0x2BC8B3), after it moved them to the
other club. The week's biggest trade (0x21B200) files each row under its club: side k = a club and what it GAVE.
The league ticker reads the rows that way ("JETS GET ... FROM BROWNS", tools/league_ticker/ticker.c trade()); the card
(tools/sportscenter_look/trades.c) wrote "<side k's club> get" over side k's own men and picks, so every trade read the
wrong way round ("EAGLES GET Landon Dickerson", the Eagles' own guard; streams 12/28 0:49:48 and 12/30 2:17:09).
The game's own card (still in LITE, which has no new look) was right: its scene show_trade_details (outer 18) stands
side 1's title "%s get:" (0xA1EFE3F2, y 69) over side 0's three lines (y 33, 3, -27) and side 0's title (0xBA4BA5FC,
y -84) over side 1's lines; only beta 81's new page paired each title with its own side.

Cure. Each half keeps its men, picks and portrait; its title, logo, colour and the big logo where no man has a photo
take the other club (the one that gets them), and a pick says "from the <club that gave it>". The pieces keep their
sizes, so every other page of the show keeps its place. Native (Unicorn) on the pinned USA executable."""
from __future__ import annotations

import importlib.util
import os
import struct
import sys
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_sportscenter_look as look

XBE = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION") or ROOT / "extracted") / "ESPN NFL 2K5 (USA)" / "default.xbe"
SIDES, SIDE, CARD, DRAW, CAST, PICTURED = 0xC12F70, 48, 0xC12F60, 0x21B5F0, 0x15F068, 0x21B6CA
FIRST_YEAR, SEASONS = 0x21B6FE, 0xE576B8
EAGLES, BENGALS, MAN = 0x70110000, 0x70112000, 0x70114000


def side(club, items=(), best=0):
    """club, best man, three (man, what, year) items, count"""
    rows = list(items) + [(0, 0, 0)] * (3 - len(items))
    return struct.pack("<2I", club, best) + b"".join(struct.pack("<3I", *row) for row in rows) + struct.pack("<I", len(items))


def club(at, name):
    return [(at, bytes(0x400)), (at + 0x104, struct.pack("<I", at + 0x300)), (at + 0x300, name.encode("utf-16le") + b"\0\0"),
            (at + 0x100, struct.pack("<I", at + 0x300)), (at + 0x138, struct.pack("<I", at + 0x300))]


@unittest.skipUnless(importlib.util.find_spec("unicorn") and XBE.is_file(),
                     "needs unicorn and the original program (NFL2K5_RETAIL_EXTRACTION)")
class TradesCardTests(unittest.TestCase):
    def machine(self, sides):
        import unicorn
        cpu, data = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32), XBE.read_bytes()
        base, count, table = (struct.unpack_from("<I", data, at)[0] for at in (0x104, 0x11C, 0x120))
        cpu.mem_map(0x10000, 0x1600000)
        cpu.mem_map(0x70000000, 0x200000)
        for index in range(count):
            _flags, va, _virtual, raw, size = struct.unpack_from("<5I", data, table - base + 0x38 * index)
            cpu.mem_write(va, data[raw:raw + size])
        for at, _retail, new in look._program().values():
            cpu.mem_write(at, new)
        for at, value in [(FIRST_YEAR, struct.pack("<I", 2026)), (SEASONS, struct.pack("<I", 0)),
                          (SIDES, b"".join(sides)), *club(EAGLES, "Eagles"), *club(BENGALS, "Bengals")]:
            cpu.mem_write(at, value)
        return cpu

    def call(self, cpu, at, ecx, photo=()):
        """A FAST function of the page: ECX in, EAX out; pictured(man) answers from ``photo``."""
        import unicorn
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EIP, UC_X86_REG_ESP

        def service(uc, address, _size, _user):
            if address == PICTURED:
                stack = uc.reg_read(UC_X86_REG_ESP)
                uc.reg_write(UC_X86_REG_EAX, int(uc.reg_read(UC_X86_REG_ECX) in photo))
                uc.reg_write(UC_X86_REG_EIP, struct.unpack("<I", uc.mem_read(stack, 4))[0])
                uc.reg_write(UC_X86_REG_ESP, stack + 4)
        hook = cpu.hook_add(unicorn.UC_HOOK_CODE, service, begin=PICTURED, end=PICTURED)
        cpu.mem_write(0x70080000, struct.pack("<I", 0x70180000))
        cpu.reg_write(UC_X86_REG_ESP, 0x70080000)
        cpu.reg_write(UC_X86_REG_ECX, ecx)
        cpu.emu_start(at, 0x70180000, count=1_000_000)
        cpu.hook_del(hook)
        return cpu.reg_read(UC_X86_REG_EAX)

    def draw(self, sides):
        """The card's words in the order of its scene: half 0 (title, three lines and the small line under each), half 1."""
        spec = importlib.util.spec_from_file_location("sportscenter_look_pages", ROOT / "tests/test_nfl2k5_sportscenter_look.py")
        pages = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pages)
        put = [(FIRST_YEAR, struct.pack("<I", 2026)), (SEASONS, struct.pack("<I", 0)), (SIDES, b"".join(sides)),
               *club(EAGLES, "Eagles"), *club(BENGALS, "Bengals")]
        return pages.CodeTests.draw("trades", put)

    def test_each_club_gets_what_the_other_gave(self):
        # Eagles give a first round pick, Bengals a seventh: the ledger files each under the club that gave it
        words = self.draw([side(EAGLES, [(0, 1, 0)]), side(BENGALS, [(0, 7, 0)])])
        self.assertEqual(words[:6], ["Bengals get", "2027 round 1 pick", "from the Eagles",
                                     "Eagles get", "2027 round 7 pick", "from the Bengals"])

    def test_the_logos_colours_and_portraits_follow_the_title(self):
        cpu = self.machine([side(EAGLES, [(1, MAN, 0)], best=MAN), side(BENGALS, [(0, 7, 0)])])
        clubs, men = struct.unpack("<2I", cpu.mem_read(CAST, 8))
        self.assertEqual([self.call(cpu, clubs, at) for at in (0, 1)], [BENGALS, EAGLES])          # title logo and colour
        self.assertEqual([self.call(cpu, men, at) for at in (0, 1)], [MAN, 0])                      # each half keeps its man
        # the big logo in a half without a man's photo: the club that gets what is shown there
        self.assertEqual([self.call(cpu, clubs, at, photo=(MAN,)) for at in (2, 3)], [0, EAGLES])
        self.assertEqual([self.call(cpu, clubs, at) for at in (2, 3)], [BENGALS, EAGLES])

    def test_a_trade_with_one_club_only_draws_nothing_wrong(self):
        words = self.draw([side(EAGLES, [(0, 1, 0)]), side(0)])
        self.assertEqual([w for w in words if " get" in w or "pick" in w or w.startswith("from")], [])   # nobody named who got it
        cpu = self.machine([side(EAGLES, [(0, 1, 0)]), side(0)])
        clubs, _men = struct.unpack("<2I", cpu.mem_read(CAST, 8))
        self.assertEqual([self.call(cpu, clubs, at) for at in (0, 1)], [0, EAGLES])

    def test_the_page_functions_keep_their_places(self):
        """The two pieces kept their sizes: the show's other pages and the cast stand where they stood in beta 81."""
        self.assertEqual(struct.unpack("<2I", self.machine([side(0), side(0)]).mem_read(CAST, 8)), (0x2CE965, 0x15BF85))
        from mod_editor.core import nfl2k5_sportscenter_code as code
        self.assertEqual((code.CAMERA, code.WIDE, code.DRESS, code.ROUND_OF), (0x2CF9E1, 0x264221, 0x15F7AE, 0x2646F6))

if __name__ == "__main__":
    unittest.main()
