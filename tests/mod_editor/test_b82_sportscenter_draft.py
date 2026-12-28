"""The show's news cards in the offseason: prospects without a club, the draft's lists, contracts.

    python3 -m pytest -q tests/mod_editor/test_b82_sportscenter_draft.py

Seen in the running game on 12/26: an empty box where a club's logo stands, "Years in the NFL 1" for a man who has not played, his college
twice.  Read in the code: "Round Penn State" over "1" in the draft's lists, "Projected round 2" for the second pick, "Round 4 years" for a
contract, because every list with a heading was taken for one of the draft.
"""
import importlib.util
from pathlib import Path
import struct
import sys
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tools")) if p not in sys.path]

from mod_editor.core import nfl2k5_sportscenter_look as look
from tests import test_nfl2k5_sportscenter_look as show

HAVE = bool(importlib.util.find_spec("unicorn")) and show.XBE.is_file()
STAGE, SEASONS = 0xE576A4, 0xE576B8
COLLEGE, ROUND, NUMBER, POSITION = 0x219B40, 0x219B50, 0x15EE10, 0x15EDD0      # the game's own columns
CARDS = {"one man": (0x15EF00, 0x15F2E0), "list": (0x15EFF0, 0x15F790), "man and list": (0x15F020, 0x15FB20)}
AT, STACK, END = 0x70000000, 0x701F0000, 0x701F8000
CARD, SCENE, TEXTS, MATERIALS, NAMES, PAGE, MEN, CLUB, POOL, SAID = (AT + n for n in (
    0, 0x100, 0x1000, 0x3000, 0x8000, 0x10000, 0x20000, 0x30000, 0x40000, 0x50000))
wide = lambda text, room=0: (text.encode("utf-16le") + bytes(2)).ljust(2 * room, b"\0")


@unittest.skipUnless(HAVE, "needs unicorn and the original program (NFL2K5_RETAIL_EXTRACTION)")
class Draft(unittest.TestCase):
    def draw(self, kind, page, stage, said=()):
        """({source of a text: words}, {part of the scene: None if hidden, else its picture}) of one card; five men, the club behind them."""
        import unicorn
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESP
        cpu, data = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32), show.XBE.read_bytes()
        cpu.mem_map(0x10000, 0x1600000)
        cpu.mem_map(AT, 0x200000)
        base, count, table = (struct.unpack_from("<I", data, at)[0] for at in (0x104, 0x11C, 0x120))
        for index in range(count):
            _flags, va, _virtual, raw, size = struct.unpack_from("<5I", data, table - base + 0x38 * index)
            cpu.mem_write(va, data[raw:raw + size])
        for at, _retail, new in look._program().values():
            cpu.mem_write(at, new)
        pool = POOL

        def text(words):
            nonlocal pool
            cpu.mem_write(pool, wide(words))
            pool += 2 * len(words) + 2
            return pool - 2 * len(words) - 2

        for row in range(5):
            man = bytearray(0x54)
            college = text(("Penn State", "Wagner", "Texas A&M", "Ohio State", "UCLA")[row])
            cpu.mem_write(pool, struct.pack("<I", college))
            struct.pack_into("<I", man, 0, pool)
            pool += 4
            struct.pack_into("<H", man, 6, 1200 + row)
            struct.pack_into("<2I", man, 0x10, text(("Mark", "Bennie", "Scott", "Darius", "JJ")[row]), text(("Adams", "Patton", "Bolden", "McCain", "Clayton")[row]))
            man[0x25], man[0x2A], man[0x2B], man[0x35] = 1, 70, 75, 0                        # his first season, 220 pounds, 6'3", quarterback
            cpu.mem_write(MEN + 0x100 * row, bytes(man))
        cpu.mem_write(CLUB + 0x104, struct.pack("<3I", text("Cardinals"), 0, text("00")))
        layout = look.layout(kind)
        sources = [zlib.crc32(t.source.encode("utf-16le")) if isinstance(t.source, str) else t.source for t in layout.texts]
        parts = [name for name, _strip in layout.layers]
        cpu.mem_write(CARD, struct.pack("<3I", SCENE, len(sources), TEXTS))
        cpu.mem_write(SCENE + 28, struct.pack("<2I", len(parts), MATERIALS))
        for row, source in enumerate(sources):
            cpu.mem_write(TEXTS + 144 * row + 128, struct.pack("<I", source))
        for row, name in enumerate(parts):
            cpu.mem_write(NAMES + 64 * row, wide(name))
            cpu.mem_write(MATERIALS + 128 * row, struct.pack("<I", NAMES + 64 * row))
        cpu.mem_write(PAGE, struct.pack("<I", CARD) + page)
        cpu.mem_write(STAGE, struct.pack("<I", stage))
        cpu.mem_write(SEASONS, bytes([1]))
        written, pictures = {}, {}
        read = lambda at: bytes(cpu.mem_read(at, 200)).decode("utf-16le", "replace").split("\0")[0]

        def service(cpu, at, _size, _user):
            if at == SAID:                                                                    # a list's column with words of ours
                row = (struct.unpack("<I", cpu.mem_read(cpu.reg_read(UC_X86_REG_ECX), 4))[0] - MEN) // 0x100
                cpu.mem_write(cpu.reg_read(UC_X86_REG_EDX), wide(said[row] if row < len(said) else ""))
                stack = cpu.reg_read(UC_X86_REG_ESP)
                cpu.reg_write(UC_X86_REG_EIP, struct.unpack("<I", cpu.mem_read(stack, 4))[0])
                cpu.reg_write(UC_X86_REG_ESP, stack + 4)
            if at not in (0x2DE60, 0x1513D0, 0x2F030, 0x42FF0, 0x449E0):                      # scene, text, time; is the picture there, where
                return
            stack, pop = cpu.reg_read(UC_X86_REG_ESP), {0x2F030: 8, 0x42FF0: 8, 0x449E0: 8}.get(at, 4)
            back, name = struct.unpack("<2I", cpu.mem_read(stack, 8))
            if at == 0x1513D0:
                words = read(cpu.reg_read(UC_X86_REG_EDX))
                if words:
                    written[sources[(cpu.reg_read(UC_X86_REG_ECX) - TEXTS) // 144]] = words
            elif at in (0x42FF0, 0x449E0):
                number = 0x1000 + zlib.crc32(read(name).encode()) % 0xFFFFFF
                pictures[number] = read(name)
                cpu.reg_write(UC_X86_REG_EAX, number)
            cpu.reg_write(UC_X86_REG_EIP, back)
            cpu.reg_write(UC_X86_REG_ESP, stack + pop)
        cpu.hook_add(unicorn.UC_HOOK_CODE, service)
        for at in CARDS[kind]:
            cpu.mem_write(STACK, struct.pack("<If", END, .016))
            cpu.reg_write(UC_X86_REG_ESP, STACK)
            cpu.reg_write(UC_X86_REG_ECX, PAGE)
            cpu.emu_start(at, END, count=20_000_000)
            self.assertEqual(cpu.reg_read(UC_X86_REG_EIP), END)
        shown = {}
        for row, name in enumerate(parts):
            material = struct.unpack("<32I", cpu.mem_read(MATERIALS + 128 * row, 128))
            shown[name] = None if material[2] & 1 else pictures.get(material[12], "")
        year, = struct.unpack("<I", cpu.mem_read(0x247AC7, 4))
        return written, shown, year + 1

    @staticmethod
    def rows(count, club=0, first=1.0):
        return b"".join(struct.pack("<2If", MEN + 0x100 * row, club, first + row) for row in range(count))

    def one(self, title, kind="", text="", club=0, stage=5):
        return self.draw("one man", self.rows(1, club) + wide(title, 64) + wide(kind, 64) + wide("", 64) + wide(text, 64) + wide("", 64), stage)

    def listing(self, title, head, value, right, stage=5):
        return self.draw("list", self.rows(5, first=30.0) + wide(title, 64) + wide(head, 64) + struct.pack("<2Ii", value, right, 0), stage)

    def focus(self, title, head, club=0, stage=4):
        columns = b"".join(wide(name, 64) + struct.pack("<I", value) for name, value in ((head, NUMBER), ("", 0), ("", 0), ("", 0), ("COLLEGE", COLLEGE)))
        words = b"".join(wide(text, 64) for text in ("College", "Penn State", "", "", ""))
        return self.draw("man and list", self.rows(5, club) + wide(title, 64) + columns + words + struct.pack("<i", -1), stage)

    def test_the_top_pick_before_the_draft(self):
        words, shown, year = self.one("Top Pick")
        self.assertEqual((words[look.BOARD], words[look.BOARD + 1]), (str(year), "NFL Draft"))
        self.assertEqual((words[0x6E00E797], words[0xD463CEAB]), ("Projected", "Round 1"))
        self.assertEqual([words[look.FACTS + row] for row in range(4)], ["Penn State", "6'3\"", "220", "Rookie"])
        self.assertIsNone(shown["L0"])
        self.assertEqual(shown["P0"], "1200")

    def test_the_first_man_drafted(self):
        words, shown, _year = self.one("Draft Review", "COLLEGE", "Penn State", CLUB, 6)
        self.assertEqual((words[0x6E00E797], words[0xD463CEAB], words[look.FACTS]), ("Drafted", "Pick 1", "Penn State"))
        self.assertNotIn(look.BOARD, words)                                                  # his club's mark stands there
        self.assertEqual(shown["L0"], "logo_00_0")

    def test_other_men_keep_their_news(self):
        words, _shown, _year = self.one("AFC Free Agents", "New Contract", "4 Years", CLUB, 8)
        self.assertEqual((words[0x6E00E797], words[0xD463CEAB]), ("New Contract", "4 Years"))
        words, _shown, _year = self.one("AFC Free Agents", "New Contract", "4 Years", 0, 8)
        self.assertEqual((words[look.BOARD], words[look.BOARD + 1]), ("NFL", "Free Agent"))

    def test_one_year_and_no_bonus(self):
        """The contract's own words, as the game writes them for a card and for a list (0x21C000)."""
        page = lambda text, more: self.rows(1, CLUB) + wide("AFC Free Agents", 64) + wide("New Contract", 64) + wide("", 64) + wide(text, 64) + wide(more, 64)
        for text, more, want in (("1 Years", "3.28m + 0k bonus", ("1 Year", "3.28m")), ("4 Years", "7.84m + 2.35m bonus", ("4 Years", "7.84m + 2.35m bonus")),
                                 ("11 Years", "900k + 80k bonus", ("11 Years", "900k + 80k bonus"))):
            words, _shown, _year = self.draw("one man", page(text, more), 8)
            self.assertEqual((words[0xD463CEAB], words[0xFF4E9D68]), want)
        words = self.draw("list", self.rows(5, CLUB) + wide("AFC Free Agents", 64) + wide("Team", 64) + struct.pack("<2Ii", SAID, COLLEGE, 0), 8,
                          said=("1 years / 3.28m + 0k bonus", "4 years / 7.84m + 2.35m bonus"))[0]
        self.assertEqual([words[at] for at in (0xB4387ADA, 0xF7F99399, 0x9F152919, 0xDCD4C05A)], ["1 year", "3.28m", "4 years", "7.84m + 2.35m bonus"])

    def test_a_man_above_four(self):
        words, shown, _year = self.focus("Top Picks", "PROJ RND")
        self.assertEqual(words[look.NUMBER], "Projected round 2")
        self.assertEqual(words[0xC814419E], "Wagner")
        self.assertEqual([shown[f"F{row}"] for row in range(1, 5)], ["1201", "1202", "1203", "1204"])        # their own faces
        words, shown, _year = self.focus("Draft Review", "PICK", CLUB, 6)
        self.assertEqual([words[look.NUMBER + row] for row in range(4)], ["Pick 2", "Pick 3", "Pick 4", "Pick 5"])
        self.assertEqual({shown[f"F{row}"] for row in range(1, 5)}, {"logo_00_0"})

    def test_the_drafts_lists_and_the_contracts(self):
        first, second = (0xB4387ADA, 0x9F152919, 0x860E1858), (0xF7F99399, 0xDCD4C05A, 0xC5CFF11B)
        words, _shown, _year = self.listing("Top Ten", "RND", COLLEGE, ROUND)
        self.assertEqual([words[at] for at in first], ["Round 1", "Round 1", "Round 2"])                      # the game counts them from 0: 30, 31, 32
        self.assertEqual([words[at] for at in second], ["Penn State", "Wagner", "Texas A&M"])
        words, _shown, _year = self.listing("AFC Free Agents", "Team", NUMBER, COLLEGE, 8)
        self.assertEqual([words[at] for at in first], ["30", "31", "32"])                                     # no "Round" before a contract
        self.assertEqual([words[at] for at in second], ["Penn State", "Wagner", "Texas A&M"])

    def test_no_sleeper_twice(self):
        """The game's own lot for "Sleepers" (0x21A720 to 0x21A7B0) with 300 rows of random numbers, before and after."""
        import random
        import unicorn
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EIP, UC_X86_REG_ESP
        ranked, card = 0xC11E20, 0xC125DC
        men = b"".join(struct.pack("<3I", 1000 + k, 0, k) for k in range(160))
        at, _retail, new = show.look._program()["sleepers"]
        twice = {}
        for fixed in (False, True):
            cpu, data = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32), show.XBE.read_bytes()
            cpu.mem_map(0, 0x1000000)
            base, count, table = (struct.unpack_from("<I", data, q)[0] for q in (0x104, 0x11C, 0x120))
            for k in range(count):
                _f, va, _v, raw, size = struct.unpack_from("<5I", data, table - base + 0x38 * k)
                if va + size <= 0xF00000:
                    cpu.mem_write(va, data[raw:raw + size])
            if fixed:
                cpu.mem_write(at, new)
            lot = random.Random(5)
            cpu.mem_write(0x48B50, b"\xc3")
            cpu.hook_add(unicorn.UC_HOOK_CODE, lambda c, *_: c.reg_write(UC_X86_REG_EAX, lot.getrandbits(31)), None, 0x48B50, 0x48B50)
            twice[fixed] = 0
            for _ in range(300):
                cpu.mem_write(ranked, men)
                cpu.mem_write(card + 60, b"\xa5" * 12)
                cpu.reg_write(UC_X86_REG_ESP, 0xF80000)
                cpu.emu_start(0x21A720, 0x21A7B0, count=20000)
                self.assertEqual(cpu.reg_read(UC_X86_REG_EIP), 0x21A7B0)
                rows = [struct.unpack_from("<3I", cpu.mem_read(card, 60), 12 * k) for k in range(5)]
                self.assertTrue(all(row == (1000 + row[2], 0, row[2]) and 96 <= row[2] < 160 for row in rows), rows)
                self.assertEqual((cpu.mem_read(card + 60, 12), cpu.mem_read(ranked, 12 * 96)), (b"\xa5" * 12, men[:12 * 96]))      # nothing else is touched
                twice[fixed] += len({row[0] for row in rows}) < 5
        self.assertGreater(twice[False], 20)
        self.assertEqual(twice[True], 0)


if __name__ == "__main__":
    unittest.main()
