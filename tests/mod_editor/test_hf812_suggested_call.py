"""Hotfix 81.2: the coach's suggested defense opens on its own page, an empty page stays empty (nfl2k5_suggested_call).

The game's own call screen code runs from the pinned USA retail default.xbe (skipped when absent) in Unicorn: the suggested call
(0xAA660), the page stack (0x6E390), the coverage page's fill (0xACED0) and its list (0xABB70), over a book made here: two fronts that
share one personnel group, the first with 4 coverages, the second with 10, as Bear 46 and Nickel Mug share theirs in the
books of beta 81. Only the question "what does the coach suggest" (0x20B820), input, sound and animation are replaced.

Two players' logs (1/1, v0.10 and v0.10.1): access violation at 0x0156CB6B reading 0x12321170, the play being the personnel record.
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_suggested_call as call
from tests.mod_editor.test_hf811_overturn_log import Machine as Base
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe

try:
    from unicorn import x86_const as x86
except ImportError:  # pragma: no cover
    x86 = None

WORK, STACK, STOP = 0x4000000, 0x4070000, 0x4080000
BOOK, TEAM, STATE, ANSWER = WORK, WORK + 0x20000, WORK + 0x21000, WORK + 0x22000
FORM, AUX, PLAY, CAT, NODE = 0x134, 0x245C, 0x33FC, 0x993C, 0x9ADC            # a PLAY body's tables
PAGE, LIST, MENU = 0xB70CA4, 0xB70DB4, 0xB71840                                 # the defense's page stack, its list, its menu
PERSONNEL_PAGE, COVERAGE_PAGE = 0x50FF70, 0x510098
POSITIONS = bytes.fromhex("2c0c2d0d4e0e2e10113212")                              # a 4-3: its last seven bytes are the logs' address
QUIET = {0x38650: 24, 0x89DA0: 0, 0x2F010: 4, 0x14D310: 0, 0x14FCD0: 0, 0xF34C0: 0, 0xF2820: 4, 0xF37E0: 0, 0xF3280: 0, 0xF3290: 0,
         0xF32F0: 0, 0x6B730: 0, 0x68FB0: 0, 0xF2D40: 0, 0x70A50: 4, 0x70AC0: 4, 0x1B2DF0: 0, 0xA9EE0: 0}


def form(i): return BOOK + FORM + 180 * i
def play(i): return BOOK + PLAY + 96 * i
def personnel(i): return BOOK + CAT + 16 * i


def book():
    """Two Nickel-type formations with personnel 0 (coverages 1-4 and 5-14, one front each: 0 and 15), and a third with personnel 1."""
    body = bytearray(0x13390)
    word = lambda at, v: struct.pack_into("<I", body, at, v)
    for at, value in ((0x34, 3), (0x38, 17), (0x3C, 2), (0x40, 1), (0x44, BOOK + FORM), (0x48, BOOK + AUX), (0x60, BOOK + PLAY),
                      (0x64, BOOK + CAT), (0x68, BOOK + NODE)):
        word(at, value)
    for i, (links, group) in enumerate((((0, 1, 2, 3, 4), 0), ((15, *range(5, 15)), 0), ((16,), 1))):
        word(FORM + 180 * i + 4, 5 << 8)
        struct.pack_into("<36H", body, AUX + 80 * i, *(links + (0x1FF,) * (36 - len(links))))
        word(AUX + 80 * i + 0x48, group); word(AUX + 80 * i + 0x4C, 1 << group)
    for i in range(17):
        word(PLAY + 96 * i + 4, 0x40)
        men = range(11) if i in (0, 15, 16) else (8, 9, 10)                      # bit 16: a job of his own; 0x1A8CB0 asks the last men first
        for slot in range(11):
            word(PLAY + 96 * i + 8 + 8 * slot, 0xB00001 | (0x10000 if slot in men else 0)); word(PLAY + 96 * i + 12 + 8 * slot, BOOK + NODE)
    for i in range(2):
        body[CAT + 16 * i + 4] = 0x0D + i; body[CAT + 16 * i + 5:CAT + 16 * i + 16] = POSITIONS
    return bytes(body)


class Machine(Base):
    def __init__(self, payload):
        super().__init__(payload)
        self.uc.mem_map(WORK, 0x90000)
        self.uc.mem_write(BOOK, book())
        for va, pop in QUIET.items():
            self.uc.mem_write(va, b"\x31\xc0" + (b"\xc2" + struct.pack("<H", pop) if pop else b"\xc3"))

    def words(self, va, *values):
        for i, value in enumerate(values):
            self.u32(va + 4 * i, value & 0xFFFFFFFF)

    def run(self, va, args=(), **regs):
        sp = STACK - 4 * (len(args) + 1)
        self.words(sp, STOP, *args)
        for name, value in dict(regs, esp=sp).items():
            self.uc.reg_write(getattr(x86, "UC_X86_REG_" + name.upper()), value)
        self.uc.emu_start(va, STOP, count=2_000_000)
        self.assert_done = self.uc.reg_read(x86.UC_X86_REG_EIP) == STOP
        return self.uc.reg_read(x86.UC_X86_REG_EAX)

    def suggest(self, formation, coverage, front=15):
        """Coach's Pick on the personnel page, whose one entry is the same personnel group; the call suggested is given."""
        self.words(0xE60284, TEAM); self.words(TEAM + 0xC, STATE); self.words(TEAM + 0x20, BOOK)
        self.words(MENU + 0xC, 1); self.words(MENU + 0x20, BOOK)
        self.words(ANSWER, personnel(0), form(formation), play(front), play(coverage))
        # push esi; push edi; mov edi, edx; mov esi, ANSWER; movsd x4; pop edi; pop esi; ret 4
        self.uc.mem_write(0x20B820, b"\x56\x57\x8b\xfa\xbe" + struct.pack("<I", ANSWER) + b"\xa5\xa5\xa5\xa5\x5f\x5e\xc2\x04\x00")
        self.words(PAGE, PERSONNEL_PAGE); self.words(PAGE + 0x100, 0); self.words(PAGE + 0x10C, LIST)
        self.words(LIST + 8, 1); self.words(LIST + 0x10, personnel(0)); self.words(LIST + 0x654, MENU)
        self.run(0xAA660, esi=MENU, ebx=PAGE)
        return [self.u32(LIST + 0x10 + 0x2C * i) for i in range(self.u32(LIST + 8))]


@unittest.skipUnless(x86 is not None, "Unicorn is not installed")
class CallScreen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        if cls.retail is None:
            raise unittest.SkipTest("private retail NFL 2K5 default.xbe absent")
        cls.cured, cls.receipt = call.apply(cls.retail)
        cls.code = int(cls.receipt["code_va"], 16)

    def test_the_2004_page_code_shows_the_personnel_record_as_a_play(self):
        m = Machine(self.retail)
        self.assertEqual(m.suggest(1, 13), [personnel(0)] * 3)                    # page 2 of the other front's two pages
        self.assertEqual(m.u32(MENU + 0x50), form(0))
        # ... and a play made of it has a chain of 13 nodes at the address in the players' logs
        self.assertEqual(m.u32(personnel(0) + 8) & 15, 13)
        self.assertEqual(m.u32(personnel(0) + 12) + 8 * 12, 0x12321170)

    def test_every_suggested_coverage_stands_on_its_own_page(self):
        for place in range(10):
            with self.subTest(place=place):
                m = Machine(self.cured)
                shown = m.suggest(1, 5 + place)
                self.assertEqual(m.u32(PAGE + 8 * m.u32(PAGE + 0x100)), COVERAGE_PAGE)
                self.assertIn(play(5 + place), shown)
                self.assertEqual(shown[:3], ([play(5 + i) for i in range(place // 3 * 3, 10)] + [shown[0]] * 2)[:3])
                self.assertEqual((m.u32(MENU + 0x4C), m.u32(MENU + 0x50), m.u32(MENU + 0x58)), (personnel(0), form(1), play(15)))

    def test_the_first_formation_is_as_before(self):
        for payload in (self.retail, self.cured):
            m = Machine(payload)
            self.assertEqual(m.suggest(0, 4, front=0), [play(4)] * 3)               # one left on page 1: copies fill the row
            self.assertEqual(m.u32(MENU + 0x50), form(0))

    def test_a_formation_without_the_personnel_is_not_kept(self):
        for before, want in ((0, form(0)), (form(0), form(0)), (form(1), form(1)), (form(2), form(0))):
            m = Machine(self.cured)
            m.words(MENU + 0x50, before)
            got = m.run(self.code, ecx=BOOK, ebp=BOOK, edx=personnel(0), edi=MENU)
            self.assertEqual(got, want)
            self.assertEqual((m.uc.reg_read(x86.UC_X86_REG_EDI), m.uc.reg_read(x86.UC_X86_REG_EBP)), (MENU, BOOK))

    def test_a_page_without_entries_gets_empty_places(self):
        for payload, want in ((self.retail, [personnel(0)] * 3), (self.cured, [0] * 3)):
            m = Machine(payload)
            m.words(PAGE + 0x10C, LIST); m.words(LIST + 8, 0); m.words(LIST + 0x10, personnel(0))
            m.run(0xABB70, (MENU,), esi=PAGE, eax=3)
            self.assertEqual([m.u32(LIST + 0x10 + 0x2C * i) for i in range(m.u32(LIST + 8))], want)

    def pane(self, *records):
        """What 0x145230 is given when the call screen asks for a pane: personnel, formation, play (and the untouched rest)."""
        m = Machine(self.cured)
        m.uc.mem_write(0x145230, b"\xf4")
        m.words(MENU + 0x20, BOOK); m.words(MENU + 0x50, records[1])             # the menu knows its formation, as on a page of plays
        m.run(0xABDB0, (WORK + 0x23000, records[0], records[2], 1), esi=MENU, eax=records[1], ecx=0)
        sp = m.uc.reg_read(x86.UC_X86_REG_ESP)
        self.assertEqual((m.u32(sp), m.u32(sp + 12), m.uc.reg_read(x86.UC_X86_REG_EDX)), (0xABE67, MENU + 0x14, BOOK))
        return m.u32(sp + 4), m.u32(sp + 8), m.u32(sp + 16)

    def test_only_the_books_own_records_reach_a_pane(self):
        good = personnel(0), form(1), play(7)
        self.assertEqual(self.pane(*good), good)
        last = personnel(25), form(49), play(269)
        self.assertEqual(self.pane(*last), last)
        self.assertEqual(self.pane(personnel(0), form(1), personnel(0)), (personnel(0), form(1), 0))       # the players' crash
        for wild in (personnel(0), form(0), play(270), BOOK, 0x12321110, 0xFFFFFFFF, 4):
            self.assertEqual(self.pane(personnel(1), form(1), wild), (personnel(1), form(1), 0), hex(wild))
        self.assertEqual(self.pane(play(3), personnel(2), play(3)), (0, 0, play(3)))

    def test_install(self):
        self.assertEqual(call.status(self.retail), "retail")
        self.assertEqual(call.status(self.cured), "applied")
        again, receipt = call.apply(self.cured)
        self.assertEqual((again, receipt["status"]), (self.cured, "already_applied"))
        for at in (call.FORM_SITE, 0xABB72, 0xE10D2):
            from mod_editor.core.nfl2k5_cave_oracle import XbeImage
            broken = bytearray(self.cured)
            broken[XbeImage(self.cured).offset(at, 1)] ^= 1
            self.assertEqual(call.status(bytes(broken)), "foreign", hex(at))
            with self.assertRaises(call.SuggestedCallError):
                call.apply(bytes(broken))


if __name__ == "__main__":
    unittest.main()
