"""SportsCenter's trades name the draft a pick belongs to (b82). They said "2026 pick" for the draft of April 2027, in every season.

A pick in the trade records is a round and a number: 0 the draft at the end of this season, 1 the one after it. The game's card added that
to the first season's year. Native (Unicorn, pinned USA XBE): the original card's line before and after, and SportsCenter's new page.
No save, trade or display is touched."""
from pathlib import Path
import importlib.util
import itertools
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mod_editor.core import nfl2k5_b81_text_fit as fit
from mod_editor.core import nfl2k5_rdata_sites as rdata
from mod_editor.core import nfl2k5_season_length as season
from mod_editor.core import nfl2k5_sportscenter_look as look
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, XBE, retail_bytes

LINE, PRINTED, FIRST_YEAR = 0x21B6AE, 0x21B78A, 0x21B6FE        # one line of the card; its text is ready; the first season's year
SIDES, SIDE, ITEM, SEASONS = 0xC12F70, 48, 12, 0xE576B8
STACK, MAN = 0x4008000, 0x4010000
(_part, ((_label, PLACE, OLD, NEW),)), = [row for row in fit.XBE_WORDS_SITES if row[0] == 'trade pick']


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'pinned USA XBE and Unicorn required')
class TradePickYearTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.new = fit.apply(retail_bytes())[0]
        old = bytearray(cls.new)                                      # the same program without this one repair
        at = rdata.offset_of(cls.new, PLACE)
        old[at:at + len(OLD)] = OLD
        cls.old = bytes(old)
        cls.machines = {name: cls.machine(data) for name, data in (('old', cls.old), ('new', cls.new))}

    @staticmethod
    def machine(data):
        import unicorn as u
        uc, image = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32), XbeImage(data)
        uc.mem_map(0x10000, 0x1600000)
        uc.mem_map(0x4000000, 0x20000)
        for section in image.sections:
            if section.raw_size:
                uc.mem_write(section.start, image.read(section.start, section.raw_size))
        uc.mem_write(FIRST_YEAR, struct.pack('<I', 2026))             # nfl2k5_season_length's
        for at, text in ((0x100, 'Joe'), (0x140, 'Smith')):
            uc.mem_write(MAN + at, text.encode('utf-16-le') + b'\0\0')
        uc.mem_write(MAN + 0x10, struct.pack('<2I', MAN + 0x100, MAN + 0x140))
        return uc

    def line(self, which, *, side=0, row=0, man=0, what=1, draft=0, seasons=0):
        import unicorn.x86_const as x
        uc = self.machines[which]
        uc.mem_write(SIDES, b'\x77' * 2 * SIDE)
        uc.mem_write(SIDES + side * SIDE + 8 + row * ITEM, struct.pack('<3I', man, MAN if man else what, draft))
        uc.mem_write(SEASONS, struct.pack('<I', seasons))
        uc.mem_write(STACK, bytes(0x200))
        uc.reg_write(x.UC_X86_REG_ESP, STACK)
        uc.reg_write(x.UC_X86_REG_EAX, side * SIDE + row * ITEM)
        saved = (x.UC_X86_REG_EBX, x.UC_X86_REG_ESI, x.UC_X86_REG_EDI, x.UC_X86_REG_EBP)
        for i, reg in enumerate(saved):
            uc.reg_write(reg, 0x1111 * (i + 1))
        uc.emu_start(LINE, PRINTED, count=100000)
        self.assertEqual((uc.reg_read(x.UC_X86_REG_EIP), uc.reg_read(x.UC_X86_REG_ESP)), (PRINTED, STACK))
        self.assertEqual([uc.reg_read(reg) for reg in saved], [0x1111 * (i + 1) for i in range(4)])
        return bytes(uc.mem_read(STACK + 0x60, 160)).decode('utf-16-le', 'replace').split('\0')[0]

    def test_a_pick_of_the_coming_draft_in_the_first_season(self):
        self.assertEqual(self.line('old'), '2026 pick in round 1')
        self.assertEqual(self.line('new'), '2027 pick in round 1')

    def test_every_draft_season_round_and_line(self):
        for draft, seasons, what in itertools.product((0, 1), (0, 1, 2, 9, 30), range(1, 8)):
            for side, row in ((0, 0), (0, 2), (1, 1)):
                with self.subTest(draft=draft, seasons=seasons, what=what, side=side, row=row):
                    self.assertEqual(self.line('new', side=side, row=row, what=what, draft=draft, seasons=seasons),
                                     f'{2027 + seasons + draft} pick in round {what}')
        self.assertEqual(self.line('old', seasons=9), '2026 pick in round 1')          # the original never counted the seasons

    def test_a_man_reads_as_before(self):
        for side, row in itertools.product((0, 1), range(3)):
            said = self.line('new', side=side, row=row, man=1)
            self.assertIn('Smith', said)
            self.assertEqual(said, self.line('old', side=side, row=row, man=1))

    def test_the_place_beside_the_seasons_year_and_nothing_else(self):
        self.assertEqual((len(OLD), PLACE, PLACE + len(OLD)), (len(NEW), FIRST_YEAR + 4, 0x21B71F))
        self.assertIn(FIRST_YEAR, [site.va for group in season.GROUPS for site in season.group_sites(group)])
        at = rdata.offset_of(self.new, PLACE)
        digests = {i for s in fit._sections(self.new) for i in range(s.header_offset + 36, s.header_offset + 56)}
        changed = {i for i, (a, b) in enumerate(zip(self.old, self.new)) if a != b} - digests
        self.assertTrue(changed and all(at <= i < at + len(OLD) for i in changed))

    def test_an_executable_fitted_before_is_completed(self):
        self.assertEqual((fit.status(self.old), fit.status(self.new)), ('partial', 'applied'))
        self.assertEqual(XbeImage(fit.apply(self.old)[0]).read(PLACE, len(NEW)), NEW)

    def test_the_new_page_says_the_same_year(self):
        spec = importlib.util.spec_from_file_location('sportscenter_look_pages', ROOT / 'tests/test_nfl2k5_sportscenter_look.py')
        pages = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pages)
        if not pages.XBE.exists():
            self.skipTest('needs the original program (NFL2K5_RETAIL_EXTRACTION)')
        for draft, seasons, what in itertools.product((0, 1), (0, 1, 30), (1, 7)):
            side = struct.pack('<2I9II', MAN, 0, 0, what, draft, *(0,) * 6, 1)
            club = 0x70110000
            put = [(FIRST_YEAR, struct.pack('<I', 2026)), (SEASONS, struct.pack('<I', seasons)),
                   (SIDES, struct.pack('<I', club) + side[4:]), (club, bytes(0x400)),
                   (club + 0x104, struct.pack('<I', club + 0x300)), (club + 0x300, 'Jets'.encode('utf-16-le') + b'\0\0'),
                   (club + 0x100, struct.pack('<I', club + 0x300)), (club + 0x138, struct.pack('<I', club + 0x300))]
            # hf811: a half shows what its club gave under the club that gets it, so the trade needs its second club
            other = club + 0x1000
            put += [(SIDES + SIDE, struct.pack('<I', other) + bytes(SIDE - 4)), (other, bytes(0x400)),
                    (other + 0x104, struct.pack('<I', other + 0x300)), (other + 0x300, 'Bills'.encode('utf-16-le') + b'\0\0')]
            with self.subTest(draft=draft, seasons=seasons, what=what):
                self.assertIn(f'{2027 + seasons + draft} round {what} pick', pages.CodeTests.draw('trades', put))

    def test_the_new_page_goes_over_the_original_and_over_the_repaired_card(self):
        start, body = 0x21B702, look._program()['code 0x21b702'][2]
        for data in (retail_bytes(), self.old, self.new):
            span = XbeImage(data).read(start, len(body))
            self.assertIn(look.sha(span), (look.RETAIL_PROGRAM['code 0x21b702'], look.BENEATH_PROGRAM['code 0x21b702']))
        self.assertEqual(look.sha(XbeImage(self.new).read(start, len(body))), look.BENEATH_PROGRAM['code 0x21b702'])
        beneath = bytearray(self.new)                                 # with the page over it the text fit has nothing to do there
        at = rdata.offset_of(self.new, start)
        beneath[at:at + len(body)] = body
        self.assertEqual((fit.status(bytes(beneath)), fit.apply(bytes(beneath))[0]), ('applied', bytes(beneath)))


if __name__ == '__main__':
    unittest.main()
