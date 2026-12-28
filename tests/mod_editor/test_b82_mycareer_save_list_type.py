"""The save list's column TYPE says "MyCareer" for a career (b82). It said "MyNFL", because a career is a file of the league's kind.

Native (Unicorn, pinned USA XBE): the list's whole routine 0x16B1C0 before and after, for every kind of file, every length a list
admits and every row, with the question "is the file damaged" once answered by the test and once by the installed program itself.
The table of words, which also names new files and fills the messages, isn't touched. No save, match or display."""
from pathlib import Path
import itertools
import struct
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mod_editor.core import nfl2k5_franchise_extension as extension
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_my_career_fixture import HAVE_UC, XBE
from tests.nfl2k5_supersim_draft_fixture import retail_bytes

ROUTINE, DAMAGED, WORDS = mode.SAVE_TYPE, 0x16AB70, 0xAA33D0
PAGE, PAGES, FILES = 0xBDBDB8, 0xBDBDBC, 0xBDC1CC            # the open page, the pages' rows (0x34 each), the files (24 each)
STACK, BACK, ROWS = 0x4000000, 0x4001000, 0x4002000
LEAGUE_KIND, LEAGUE = 9, 'Franchise'                          # the word of 2004; the module that renames the mode makes it MyNFL
SIZES = {(native, career, footer): native + career + footer for native in extension.NATIVE_SIZES
         for career in extension.CAREER_SIZES for footer in extension.FOOTER_SIZES}


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'pinned USA XBE and Unicorn required')
class SaveListTypeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = mode.space.apply(retail_bytes(), mode.REQUESTS, scaleout=True)[0]
        cls.new = mode.apply(base)[0]
        real = mode.sites                                           # the same program without this one place
        with mock.patch.object(mode, 'sites', lambda *a, **k: [r for r in real(*a, **k) if r[0] != 'save_list_type']):
            cls.old = mode.apply(base)[0]
        cls.programs = {'old': XbeImage(cls.old), 'new': XbeImage(cls.new)}
        cls.machines = {(name, asked): cls.machine(image, asked) for name, image in cls.programs.items() for asked in (False, True)}

    @classmethod
    def machine(cls, image, asked):
        import unicorn as u
        uc = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
        uc.mem_map(0x10000, 0x1600000)
        uc.mem_map(STACK, 0x10000)
        for section in image.sections:
            if section.raw_size:
                uc.mem_write(section.start, image.read(section.start, section.raw_size))
        if asked:
            uc.mem_write(DAMAGED, b'\xa1' + struct.pack('<I', STACK) + b'\x31\xc9\x31\xd2\xc3')      # answers STACK; ECX, EDX lost
        return uc

    def word(self, which, *, kind=LEAGUE_KIND, length=0, row=0, count=6, page=0, page_kind=1, damaged=None):
        import unicorn.x86_const as x
        uc = self.machines[which, damaged is not None]
        put = lambda va, value: uc.mem_write(va, struct.pack('<I', value & 0xFFFFFFFF))
        put(STACK, damaged or 0)
        put(PAGE, page)
        put(PAGES, ROWS)
        for i in range(3):
            put(ROWS + 0x34 * i + 8, page_kind if i == page else 77)
            put(ROWS + 0x34 * i + 0x1C, count if i == page else 0)
        for i in range(8):                                          # the rows beside it hold the other kind of save
            put(FILES + 24 * i, length if i == row else length ^ 0x80)
            put(FILES + 24 * i + 8, kind if i == row else LEAGUE_KIND)
        saved = (x.UC_X86_REG_EBX, x.UC_X86_REG_ESI, x.UC_X86_REG_EDI, x.UC_X86_REG_EBP)
        for i, reg in enumerate(saved):
            uc.reg_write(reg, 0x1111 * (i + 1))
        put(STACK + 0x8000, BACK)
        uc.reg_write(x.UC_X86_REG_ESP, STACK + 0x8000)
        uc.reg_write(x.UC_X86_REG_ECX, row & 0xFFFFFFFF)
        uc.emu_start(ROUTINE, BACK, count=2000)
        self.assertEqual((uc.reg_read(x.UC_X86_REG_EIP), uc.reg_read(x.UC_X86_REG_ESP)), (BACK, STACK + 0x8004))
        self.assertEqual([uc.reg_read(reg) for reg in saved], [0x1111 * (i + 1) for i in range(4)])
        at, text = uc.reg_read(x.UC_X86_REG_EAX), bytearray()
        while (unit := bytes(uc.mem_read(at, 2))) != b'\0\0':
            text += unit
            at += 2
        return text.decode('utf-16le')

    def test_every_career_reads_mycareer_and_every_league_as_before(self):
        self.assertEqual((len(SIZES), len(set(SIZES.values()))), (32, 32))
        for (native, career, footer), length in SIZES.items():
            with self.subTest(native=native, career=career, footer=footer):
                self.assertEqual(self.word('old', length=length, damaged=0), LEAGUE)
                self.assertEqual(self.word('new', length=length, damaged=0), 'MyCareer' if career else LEAGUE)

    def test_the_installed_program_judges_the_file_itself(self):
        league = extension.RETAIL_SAVE_SIZE
        for length, old, new in ((league, LEAGUE, LEAGUE), (league + extension.CAREER_SIZE, LEAGUE, 'MyCareer'),
                                 (league + 4, 'Damaged', 'Damaged'), (league + extension.CAREER_SIZE + 4, 'Damaged', 'Damaged'), (0, 'Damaged', 'Damaged')):
            self.assertEqual((self.word('old', length=length), self.word('new', length=length)), (old, new), length)

    def test_everything_else_reads_as_in_2004(self):
        seen = set()
        for kind, length, damaged, page_kind, (row, count), page in itertools.product(
                range(12), (SIZES[extension.RETAIL_SAVE_SIZE, 0, 0], SIZES[extension.RETAIL_SAVE_SIZE, extension.CAREER_SIZE, 0]), (0, 1),
                (0, 1, 2, 3, 4, -1), ((0, 0), (0, 1), (5, 6), (6, 6), (7, 6)), (0, 2)):
            case = dict(kind=kind, length=length, damaged=damaged, page_kind=page_kind, row=row, count=count, page=page)
            old, new = self.word('old', **case), self.word('new', **case)
            career = kind == LEAGUE_KIND and not length & 0x80 and not damaged and page_kind in (1, 2, 3) and row < count
            self.assertEqual(new, 'MyCareer' if career else old, case)
            seen.add(old)
        self.assertLessEqual({'', 'Damaged', 'Roster', 'VIP File', 'Tournament', LEAGUE}, seen)

    def test_only_this_routine_changes(self):
        """File names, messages and the reading and writing of saves: every other byte is the same as without it."""
        self.assertEqual((mode.status(self.new), len(self.new)), ('applied', len(self.old)))
        site, = (r for r in mode.installed_sites(self.new) if r[0] == 'save_list_type')
        _, va, before, after = site
        at = self.programs['new'].offset(va, len(after))
        self.assertEqual((va, len(before), len(after)), (0x16B1C0, 80, 80))
        self.assertEqual((self.old[at:at + 80], self.new[at:at + 80]), (before, after))
        from mod_editor.core.nfl2k5_bump_strength import _sections
        digests = {i for s in _sections(self.old) for i in range(s.header_offset + 36, s.header_offset + 56)}
        self.assertEqual([i for i, (a, b) in enumerate(zip(self.old, self.new)) if a != b and not at <= i < at + 80 and i not in digests], [])
        words = struct.unpack('<12I', self.programs['new'].read(WORDS, 48))
        self.assertEqual(self.programs['new'].read(words[LEAGUE_KIND], 12), (LEAGUE + '\0').encode('utf-16le')[:12])    # names new leagues too
        foreign = bytearray(self.new)
        foreign[at + 40] ^= 1
        self.assertEqual(mode.status(bytes(foreign)), 'foreign')

    def test_nobody_enters_the_routine_in_its_middle(self):
        image = self.programs['old']
        code = image.section(0x20000)
        raw = image.read(code.start, code.raw_size)
        inside = []
        for i in range(len(raw) - 6):
            k = 1 if raw[i] in (0xE8, 0xE9) else 2 if raw[i] == 0x0F and 0x80 <= raw[i + 1] < 0x90 else 0
            if k and ROUTINE < code.start + i + k + 4 + struct.unpack_from('<i', raw, i + k)[0] < mode.SAVE_TYPE_END:
                inside.append(hex(code.start + i))
        self.assertEqual(inside, [])
        self.assertEqual(image.read(mode.SAVE_TYPE_NONE, 6), bytes.fromhex('b89c1ee800c3'))     # its neighbour's "" and return


if __name__ == '__main__':
    unittest.main()
