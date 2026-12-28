"""The inbox's injury report and power rankings name the preseason's week before week 1 (b82). They counted the rows of the schedule:
"Week 4 Injury Report" behind the third and last preseason game.

Native (Unicorn, pinned USA XBE): the game's whole routine that puts words in the place of [TOKENS], 0x35FF90, before and after,
for every token, every part of the year and every row. Only [WEEK] in the preseason may read differently. No save or display."""
from pathlib import Path
import itertools
import shutil
import struct
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mod_editor.core import nfl2k5_b81_text_fit as fit
from mod_editor.core import nfl2k5_rdata_sites as rdata
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, XBE, retail_bytes

ROUTINE, TEXT_OF, BUFFER = 0x35FF90, 0x1692D0, 0xCC1414
OWN_CLUB, PLACE_NAME, YEAR_NAME = 0x13EC80, 0xE5FB0, 0x247AC0       # answered by the test, and what they may lose is lost
ROW, PART, FIRST_GAME, NEXT_GAME, INTEGER = 0xE576B4, 0xE576A4, 0xE57C40, 0xE57C48, 0xCC1B3C
TABLE, UNKNOWN = 0xAECC90, 14
STACK, DATA, BACK = 0x4000000, 0x4010000, 0x4020000
PRESEASON, END_OF_ROW = 7, 7
INJURY, RANKINGS = 'Week [WEEK] Injury Report', 'Week [WEEK] Power Rankings'
PLACES = [(va, old, new) for part, sites in fit.XBE_WORDS_SITES if part == 'inbox week' for _label, va, old, new in sites]


def words(text):
    return text.encode('utf-16-le') + b'\0\0'


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'pinned USA XBE and Unicorn required')
class InboxWeekTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.new = fit.apply(retail_bytes())[0]
        old = bytearray(cls.new)                                      # the same program without this one repair
        for va, before, _after in PLACES:
            at = rdata.offset_of(cls.new, va)
            old[at:at + len(before)] = before
        cls.old = bytes(old)
        cls.machines = {name: cls.machine(XbeImage(data)) for name, data in (('old', cls.old), ('new', cls.new))}
        image = XbeImage(cls.new)
        cls.tokens = []
        for k in range(UNKNOWN):
            name, case = struct.unpack('<2I', image.read(TABLE + 8 * k, 8))
            assert case == k
            cls.tokens.append(image.read(name, 60).decode('utf-16-le', 'replace').split('\0')[0])

    @classmethod
    def machine(cls, image):
        import unicorn as u
        uc = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
        uc.mem_map(0x10000, 0x1600000)
        uc.mem_map(STACK, 0x30000)
        for section in image.sections:
            if section.raw_size:
                uc.mem_write(section.start, image.read(section.start, section.raw_size))
        lose = b'\xb9\x99\x99\x00\x00\xba\x88\x88\x00\x00'            # ECX and EDX are the callee's
        uc.mem_write(TEXT_OF, b'\xb8' + struct.pack('<I', DATA) + lose + b'\xc2\x08\x00')
        uc.mem_write(OWN_CLUB, b'\xb8' + struct.pack('<I', DATA + 0x1000) + lose + b'\xc3')
        uc.mem_write(PLACE_NAME, b'\x8d\x04\x8d' + struct.pack('<I', DATA + 0x4000) + lose + b'\xc3')       # by the place's number
        uc.mem_write(YEAR_NAME, b'\xb8' + struct.pack('<I', DATA + 0x5000) + lose + b'\xc3')
        put = lambda va, value: uc.mem_write(va, struct.pack('<I', value))
        for i, (at, text) in enumerate({0x104: 'Own', 0x138: 'Own City'}.items()):
            uc.mem_write(DATA + 0x2000 + 0x40 * i, words(text))
            put(DATA + 0x1000 + at, DATA + 0x2000 + 0x40 * i)
        put(DATA + 0x1000 + 0x14C, DATA + 0x3000)                     # the coach: first and last name
        for club, base in ((0xCC1ABC, 0x6000), (0xCC1AC0, 0x7000), (0xCC1A18, 0x8000)):
            put(club, DATA + base)
            for at in (0x10, 0x14, 0x104, 0x138):
                put(DATA + base + at, DATA + base + 0x400 + at * 4)
                uc.mem_write(DATA + base + 0x400 + at * 4, words(f'{base:x} {at:x}'))
        for at, text in ((0, 'Andy'), (4, 'Reid')):
            uc.mem_write(DATA + 0x3100 + at * 16, words(text))
            put(DATA + 0x3000 + at, DATA + 0x3100 + at * 16)
        uc.mem_write(DATA + 0x8035, b'\x05')
        uc.mem_write(DATA + 0x4000 + 4 * 5, words('T'))
        uc.mem_write(DATA + 0x5000, words('2026'))
        return uc

    def say(self, which, text, *, part=0, row=0, one_game=True, no_game=False, integer=2):
        import unicorn.x86_const as x
        uc = self.machines[which]
        put = lambda va, value: uc.mem_write(va, struct.pack('<I', value & 0xFFFFFFFF))
        for va, value in ((ROW, row), (PART, part), (INTEGER, integer)):
            put(va, value)
        uc.mem_write(FIRST_GAME, bytes([END_OF_ROW if no_game else 0]))
        uc.mem_write(NEXT_GAME, bytes([END_OF_ROW if one_game else 0]))
        uc.mem_write(DATA, words(text))
        uc.mem_write(BUFFER - 16, b'\xaa' * 16 + bytes(2) + b'\xaa' * 510)      # the routine that asks empties the first letter
        saved = (x.UC_X86_REG_EBX, x.UC_X86_REG_ESI, x.UC_X86_REG_EDI, x.UC_X86_REG_EBP)
        for i, reg in enumerate(saved):
            uc.reg_write(reg, 0x1111 * (i + 1))
        put(STACK + 0x8000, BACK)
        uc.reg_write(x.UC_X86_REG_ESP, STACK + 0x8000)
        uc.emu_start(ROUTINE, BACK, count=200000)
        self.assertEqual((uc.reg_read(x.UC_X86_REG_EIP), uc.reg_read(x.UC_X86_REG_ESP), uc.reg_read(x.UC_X86_REG_EAX)),
                         (BACK, STACK + 0x8004, BUFFER))
        self.assertEqual([uc.reg_read(reg) for reg in saved], [0x1111 * (i + 1) for i in range(4)])
        self.assertEqual(bytes(uc.mem_read(BUFFER - 16, 16)), b'\xaa' * 16)
        return bytes(uc.mem_read(BUFFER, 512)).decode('utf-16-le', 'replace').split('\0')[0]

    def test_the_last_preseason_game_is_week_3(self):
        for text, after in ((INJURY, 'Injury Report'), (RANKINGS, 'Power Rankings')):
            self.assertEqual(self.say('old', text, part=PRESEASON, row=3), f'Week 4 {after}')
            self.assertEqual(self.say('new', text, part=PRESEASON, row=3), f'Preseason Week 3 {after}')

    def test_every_row_of_the_preseason(self):
        for row in range(4):
            named = f'Preseason Week {row}' if row else 'Hall of Fame Week'
            with self.subTest(row=row):
                self.assertEqual(self.say('new', INJURY, part=PRESEASON, row=row), f'{named} Injury Report')
                # no Hall of Fame Game: the first row holds more games, or none; then it is an ordinary first week
                for other in (dict(one_game=False), dict(no_game=True)):
                    self.assertEqual(self.say('new', INJURY, part=PRESEASON, row=row, **other), f'Preseason Week {row + 1} Injury Report')

    def test_the_season_reads_as_before(self):
        for part, row, one in itertools.product((*range(PRESEASON), *range(PRESEASON + 1, 16)), range(23), (False, True)):
            with self.subTest(part=part, row=row, one_game=one):
                said = self.say('new', RANKINGS, part=part, row=row, one_game=one)
                self.assertEqual(said, f'Week {row + 1} Power Rankings')
                self.assertEqual(said, self.say('old', RANKINGS, part=part, row=row, one_game=one))

    def test_every_other_token_gives_the_same_words(self):
        self.assertEqual(self.tokens.index('WEEK'), 10)
        said = set()
        for token, part, integer in itertools.product([t for t in self.tokens if t != 'WEEK'] + ['WEEKS', 'x', ''], (0, PRESEASON), (0, 1, 2, -3, 31)):
            text = f'A [{token}] b, [{token}][{token}].'
            with self.subTest(token=token, part=part, integer=integer):
                before = self.say('old', text, part=part, integer=integer)
                self.assertEqual(self.say('new', text, part=part, integer=integer), before)
                said.add(before)
        self.assertGreaterEqual(len(said), 13 + 4 + 1 + 3 - 2)         # the stand-ins differ, so a swapped token would show
        for text in ('', 'No token', '[', 'Open [WEE', ']', '[]'):
            self.assertEqual(self.say('new', text, part=PRESEASON), self.say('old', text, part=PRESEASON), text)

    def test_the_program_is_changed_only_there(self):
        spans = [(rdata.offset_of(self.new, va), len(before)) for va, before, _after in PLACES]
        digests = {i for s in fit._sections(self.new) for i in range(s.header_offset + 36, s.header_offset + 56)}
        changed = {i for i, (a, b) in enumerate(zip(self.old, self.new)) if a != b} - digests
        self.assertTrue(changed)
        self.assertTrue(all(any(at <= i < at + size for at, size in spans) for i in changed))
        self.assertEqual([va for va, *_rest in PLACES], [0x360044, 0x3601F4])

    def test_an_executable_fitted_before_is_completed_and_a_strange_one_is_left_alone(self):
        self.assertEqual((fit.status(self.old), fit.status(self.new)), ('partial', 'applied'))
        self.assertEqual(rdata_words(fit.apply(self.old)[0]), rdata_words(self.new))
        strange = bytearray(self.new)
        strange[rdata.offset_of(self.new, 0x360044)] ^= 1
        self.assertEqual((fit.status(bytes(strange)), fit.apply(bytes(strange))[0]), ('applied', bytes(strange)))

    @unittest.skipUnless(sys.platform == 'linux' and all(map(shutil.which, ('as', 'ld', 'objcopy', 'nm'))), 'GNU binutils required')
    def test_the_bytes_are_those_of_the_source(self):
        said = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/inbox_week/build.py')], check=True, capture_output=True, text=True).stdout
        self.assertEqual(said.split(), [new.hex() for _va, _old, new in PLACES])


def rdata_words(data):
    return [data[rdata.offset_of(data, va):][:len(before)] for va, before, _after in PLACES]


if __name__ == '__main__':
    unittest.main()
