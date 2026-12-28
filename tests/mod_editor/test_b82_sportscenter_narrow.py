"""A text wider than its room gets narrower in the show, also on a disc without the ESPN cards.

    python3 -m pytest -q tests/mod_editor/test_b82_sportscenter_narrow.py

The rule came with the ESPN cards only: on a disc with the new SportsCenter and the original cards "20" in a final score stood as three
dots and an injury as "Out for the ..." (running game, 12/26).
"""
import importlib.util
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tools")) if p not in sys.path]

from mod_editor.core import nfl2k5_espn_cards as cards, nfl2k5_scorebug_ingame as ingame, nfl2k5_sportscenter_look as look
from tests import test_nfl2k5_sportscenter_look as show

HAVE = bool(importlib.util.find_spec("unicorn")) and show.XBE.is_file()
SITE, WORDS, MATRIX, TEXT = 0x15116C, 0xAA28F0, 0xAA2830, 0x1500000


def sections(data):
    base, count, table = (struct.unpack_from("<I", data, i)[0] for i in (0x104, 0x11C, 0x120))
    return [struct.unpack_from("<5I", data, table - base + 0x38 * index)[1:] for index in range(count)]


def with_edits(data, edits):
    """The program with a step's edits, and the digests of its sections right."""
    data = bytearray(data)
    for va, _digest, new in edits.values():
        start, _virtual, raw, _length = next(row for row in sections(data) if row[0] <= va and va + len(new) <= row[0] + row[3])
        data[raw + va - start:raw + va - start + len(new)] = new
    base, table = (struct.unpack_from("<I", data, i)[0] for i in (0x104, 0x120))
    for index, (_va, _virtual, raw, length) in enumerate(sections(data)):
        at = table - base + 0x38 * index + 0x24
        data[at:at + 20] = look._Program._digest({"body": bytes(data[raw:raw + length])})
    return bytes(data)


def written(data, words, width, room, flags):
    """(what stands in the game's text buffer, how much narrower) after the game's own test of the width, 0x151154 to 0x151216."""
    import unicorn
    from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_EIP, UC_X86_REG_ESP
    cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
    cpu.mem_map(0x10000, 0x1600000)
    cpu.mem_map(0x4000000, 0x100000)
    for va, _virtual, raw, length in sections(data):
        cpu.mem_write(va, data[raw:raw + length])
    cpu.mem_write(WORDS, words.encode("utf-16le") + bytes(2))
    cpu.mem_write(MATRIX, struct.pack("<16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1))
    cpu.mem_write(TEXT + 0x58, struct.pack("<f", room))
    cpu.mem_write(TEXT + 0x74, struct.pack("<I", flags))
    cpu.mem_write(0x4080018, struct.pack("<f", width))
    cpu.reg_write(UC_X86_REG_ESP, 0x4080000)
    cpu.reg_write(UC_X86_REG_EBX, TEXT)
    text = lambda: bytes(cpu.mem_read(WORDS, 200)).decode("utf-16le").split("\0")[0]

    def measure(cpu, at, _size, _data):                       # 0x150D00 needs the game's font: here a dot is a quarter of a letter
        back, = struct.unpack("<I", cpu.mem_read(cpu.reg_read(UC_X86_REG_ESP), 4))
        cpu.reg_write(UC_X86_REG_EAX, int(width / len(words) * sum(.25 if letter == "." else 1 for letter in text())))
        cpu.reg_write(UC_X86_REG_ESP, cpu.reg_read(UC_X86_REG_ESP) + 4)
        cpu.reg_write(UC_X86_REG_EIP, back)
    cpu.hook_add(unicorn.UC_HOOK_CODE, measure, begin=0x150D00, end=0x150D00)
    cpu.emu_start(0x151154, 0x151216, count=100_000)
    assert cpu.reg_read(UC_X86_REG_EIP) == 0x151216 and cpu.reg_read(UC_X86_REG_ESP) == 0x4080000
    return text(), struct.unpack("<f", cpu.mem_read(MATRIX, 4))[0]


@unittest.skipUnless(HAVE, "needs unicorn and the original program (NFL2K5_RETAIL_EXTRACTION)")
class Narrower(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = show.XBE.read_bytes()
        cls.alone = with_edits(cls.retail, look._program())
        cls.cards = with_edits(cls.retail, cards.program())

    def program(self, data):
        """The step's own view of a disc whose program file is `data`; (program, file)."""
        file = tempfile.TemporaryFile()
        self.addCleanup(file.close)
        file.write(data)
        file.flush()
        with mock.patch.object(ingame.layout.xc, "parse_xdvdfs", return_value=({"default.xbe": SimpleNamespace(byte_offset=0)}, None)):
            return look._Program(file), file

    def test_a_score_keeps_its_digits(self):
        self.assertEqual(written(self.retail, "20", 100.0, 80.0, 0x40), ("...", 1.0))          # the fault
        for name, data in (("without the ESPN cards", self.alone), ("with them", self.cards)):
            text, scale = written(data, "20", 100.0, 80.0, 0x40)
            self.assertEqual((text, round(scale, 4)), ("20", .8), name)
            self.assertEqual(written(data, "20", 100.0, 120.0, 0x40), ("20", 1.0), name)       # it fits: nothing happens
            self.assertTrue(written(data, "A long name", 100.0, 80.0, 0)[0].endswith("..."), name)   # the game's own texts as before

    def test_the_step_brings_the_rule_or_leaves_the_cards_own(self):
        for name, before, there in (("original", self.retail, True), ("with the ESPN cards", self.cards, False)):
            program, file = self.program(before)
            self.assertEqual("narrower" in program.parts, there, name)
            self.assertEqual(set(program.states().values()), {"retail"}, name)
            for part in program.parts:
                program.write(part, program.edits[part][2])
            file.seek(0)
            data = file.read()
            self.assertEqual(data, with_edits(before, {part: program.edits[part] for part in program.parts}), name)
            self.assertEqual(written(data, "20", 100.0, 80.0, 0x40)[0], "20", name)
            again, file = self.program(data)
            self.assertEqual(set(again.states().values()), {"applied"}, name)
            source, _ = self.program(self.retail)
            for part in again.parts:                                                          # and back: the cards keep their rule
                again.write(part, source.bytes_of(part))
            file.seek(0)
            self.assertEqual(file.read(), before, name)


if __name__ == "__main__":
    unittest.main()
