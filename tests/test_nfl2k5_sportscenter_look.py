"""The weekly show's new pages: their code, their places in the program, their scenes.  No game, no picture, no sound."""
from __future__ import annotations

import importlib.util
import os
import re
import struct
import sys
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_playoff_picture as picture
from mod_editor.core import nfl2k5_playoffs14 as bracket
from mod_editor.core import nfl2k5_season_length as season
from mod_editor.core import nfl2k5_sportscenter_code as code
from mod_editor.core import nfl2k5_sportscenter_look as look

XBE = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION") or ROOT / "extracted") / "ESPN NFL 2K5 (USA)" / "default.xbe"
TOOLS = ROOT / "tools" / "sportscenter_look"
FREEZE_REPAIR = (0x2D0EE3, 0x21E37D, 0x21E3FC, 0x21E47C, 0x21DA5C, 0x21DC9C, 0x21DE04, 0x21E0E4, 0x21ED04, 0x21B3C3)
CARD, DRAW = {"sign-off": 0xC8EDB0, "trades": 0xC12F60, "super bowl": 0xC8EAC0, "primetime players": 0xC8EAD8, "season awards": 0xAC220C}, {
    "sign-off": 0x2CF9F0, "trades": 0x21B5F0, "super bowl": 0x2CDD20, "primetime players": 0x2CE4A0, "season awards": 0x21F330}
LEAGUE = {"box score": (0xC39AC4, 0x2641C0), "playoff picture": (0xC14388, 0x220C50)}          # need a league, see their tests


def pieces():
    return sorted((at, at + len(new), name) for name, (at, _retail, new) in look._program().items())


class PlacesTests(unittest.TestCase):
    def test_our_pieces_do_not_overlap(self):
        rows = pieces()
        for (_a, end, one), (start, _b, two) in zip(rows, rows[1:]):
            self.assertLessEqual(end, start, (one, two))

    def test_no_piece_touches_the_season_the_playoffs_or_the_trade_news_repair(self):
        others = [(s.va, s.va + s.size, s.label) for s in (*picture.sites(), *picture.week_sites(), *bracket.sites())]
        others += [(s.va, s.va + s.size, s.label) for group in season.GROUPS for s in season.group_sites(group)]
        others += [(at, at + 5, "trade news repair") for at in FREEZE_REPAIR]
        for low, high, name in pieces():
            for start, end, label in others:
                self.assertFalse(low < end and start < high, f"{name} covers {label} at {start:#x}")

    def test_the_card_viewer_is_left_to_the_player_card(self):
        self.assertFalse([name for low, high, name in pieces() if low < 0x35BC00 and high > 0x35B490])


class CodeTests(unittest.TestCase):
    def test_the_consoles_processor_has_no_sse2(self):
        capstone = importlib.util.find_spec("capstone")
        if not capstone:
            self.skipTest("capstone is not installed")
        import capstone
        reader = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
        for at, data in code.CODE.items():
            for one in reader.disasm(data, at):
                self.assertNotIn("xmm", one.op_str, hex(one.address))

    def test_fixed_words_never_become_a_page_number(self):
        """12/24, in the running game: the sign-off read outside the memory, because the number of fixed words was taken for a line."""
        if not importlib.util.find_spec("unicorn") or not XBE.exists():
            self.skipTest("needs unicorn and the original program (NFL2K5_RETAIL_EXTRACTION)")
        for name in DRAW:
            with self.subTest(name):
                words = self.draw(name)
                if name == "sign-off":
                    self.assertEqual(words, ["All the latest scores and", "highlights from Week 1", "Injuries", "Primetime Players"])
                elif name in ("trades", "super bowl"):
                    self.assertEqual(words, ["2004 Season"])

    @staticmethod
    def draw(name, put=()):
        import unicorn
        from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESP
        cpu, data = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32), XBE.read_bytes()
        base, count, table = (struct.unpack_from("<I", data, at)[0] for at in (0x104, 0x11C, 0x120))
        cpu.mem_map(0x10000, 0x1600000)
        cpu.mem_map(0x70000000, 0x200000)
        for index in range(count):
            _flags, va, _virtual, raw, size = struct.unpack_from("<5I", data, table - base + 0x38 * index)
            cpu.mem_write(va, data[raw:raw + size])
        for at, _retail, new in look._program().values():
            cpu.mem_write(at, new)
        texts = look.layout(name).texts
        numbers = [zlib.crc32(t.source.encode("utf-16le")) if isinstance(t.source, str) else t.source for t in texts]
        cpu.mem_write(0x70100000, struct.pack("<3I", 0x70100800, len(numbers), 0x70101000))
        cpu.mem_write(0x70101000, b"".join(bytes(128) + struct.pack("<4I", number, 0, 0, 0) for number in numbers))
        card, drawing = LEAGUE[name] if name in LEAGUE else (CARD[name], DRAW[name])
        cpu.mem_write(card, struct.pack("<I", 0x70100000))
        for row, line in enumerate(("All the latest scores and highlights from Week 1", "Injuries", "Primetime Players")):
            cpu.mem_write(0xC8EDB8 + 0x104 * row, line.encode("utf-16le") + b"\0\0")
        for at, value in put:
            cpu.mem_write(at, value)
        written = []

        def service(uc, at, _size, _user):
            if at in (0x2DE60, 0x1513D0):                                                    # the scene, a text
                if at == 0x1513D0:
                    written.append(bytes(uc.mem_read(uc.reg_read(UC_X86_REG_EDX), 400)).decode("utf-16le", "replace").split("\0")[0])
                stack = uc.reg_read(UC_X86_REG_ESP)
                uc.reg_write(UC_X86_REG_EIP, struct.unpack("<I", uc.mem_read(stack, 4))[0])
                uc.reg_write(UC_X86_REG_ESP, stack + 4)
        cpu.hook_add(unicorn.UC_HOOK_CODE, service)
        cpu.mem_write(0x70080000, struct.pack("<I", 0x70180000))
        cpu.reg_write(UC_X86_REG_ESP, 0x70080000)
        cpu.emu_start(drawing, 0x70180000, count=20_000_000)
        if cpu.reg_read(UC_X86_REG_EIP) != 0x70180000:
            raise AssertionError(f"{name}: does not come back")
        return [line for line in written if line]


class PageTests(unittest.TestCase):
    def test_playoffs_stand_over_the_next_games_only_after_the_last_week_and_the_super_bowl(self):
        """mnfull2 said PLAYOFFS in weeks 2, 6, 10 and 14 too (12/25)."""
        if not XBE.is_file():
            self.skipTest("needs the original program")
        empty, clubs = struct.pack("<I", 0x70140000), 0x70120000                              # a small league: two clubs without words, one game a week
        league = [(clubs, empty * 0x400), (0xB72918, struct.pack("<I", 0x70130000)), (0x70130018, struct.pack("<2I", 2, clubs))]
        league += [(0xE57C40 + 8 * (17 * week + game), bytes([7 if game else 3, 0, 1, 0, 0, 0, 0, 0])) for week in range(22) for game in range(17)]
        for last in (17, 16):                                                                # seven clubs of a conference go on, or six
            said = []
            for week in range(last + 5):
                words = CodeTests.draw("box score", (*league, (0x264233, bytes([last])), (0xC39CC8, struct.pack("<I", week + 1) + bytes(252)),
                                                     (0xC39ABC, bytes(4)), (0xE576A4, struct.pack("<I", 8 + (week > last)))))
                self.assertEqual(("Playoffs" in words) + ("NEXT WEEK" in words), 1, words)
                if "Playoffs" in words:
                    said.append(week)
            self.assertEqual(said, [last, last + 4])

    def test_a_number_of_four_digits_gets_its_comma(self):
        """Our own piece on the words it is given: only a number they begin with, a season in them stays."""
        if not importlib.util.find_spec("unicorn"):
            self.skipTest("needs unicorn")
        import unicorn
        from unicorn.x86_const import UC_X86_REG_ESP
        words, stack = 0xC39AC8, 0x70080000
        cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        cpu.mem_map(0x10000, 0x1600000)
        cpu.mem_map(0x70000000, 0x200000)
        for at, _retail, new in look._program().values():
            cpu.mem_write(at, new)
        for given, want in (("3766", "3,766"), ("14920", "14,920"), ("999", "999"), ("109.7", "109.7"), ("", ""), ("17 of 24", "17 of 24"),
                            ("2209 rushing yards allowed", "2,209 rushing yards allowed"), ("(1st in NFL)", "(1st in NFL)"), ("Season 2026", "Season 2026")):
            cpu.mem_write(words, given.encode("utf-16le") + bytes(2) + b"\x55" * 8)
            cpu.mem_write(stack, struct.pack("<I", 0x70180000))
            cpu.reg_write(UC_X86_REG_ESP, stack)
            cpu.emu_start(code.THOUSANDS, 0x70180000, count=2000)
            self.assertEqual(bytes(cpu.mem_read(words, 80)).decode("utf-16le", "replace").split("\0")[0], want)

    def week(self, stage, rows, played, weeks=4, sentence=None):
        """(the week's name on a card, the studio's lines, the sign-off's sentence) with ``rows`` games a week, ``played`` weeks over."""
        import unicorn
        from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_ESP
        stack, stop, room, story = 0x70080000, 0x70180000, 0x70100000, 0xC8EDB8
        cpu, data = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32), XBE.read_bytes()
        base, count, table = (struct.unpack_from("<I", data, at)[0] for at in (0x104, 0x11C, 0x120))
        cpu.mem_map(0x10000, 0x1600000)
        cpu.mem_map(0x70000000, 0x200000)
        for index in range(count):
            _flags, va, _virtual, raw, size = struct.unpack_from("<5I", data, table - base + 0x38 * index)
            cpu.mem_write(va, data[raw:raw + size])
        for at, _retail, new in look._program().values():
            cpu.mem_write(at, new)
        cpu.mem_write(0x5151B4, bytes([weeks]))
        cpu.mem_write(0xE576A4, struct.pack("<I", stage))
        cpu.mem_write(0xE576B0, struct.pack("<I", len(rows)))
        for row in range(22):
            for game in range(17):
                there = row < len(rows) and game < rows[row]
                cpu.mem_write(0xE57C40 + 8 * (row * 17 + game), bytes([(3 if row < played else 0) if there else 7]))

        def run(at, end, first):
            cpu.mem_write(stack, struct.pack("<I", stop))
            cpu.reg_write(UC_X86_REG_ESP, stack)
            cpu.reg_write(UC_X86_REG_ECX, first)
            cpu.emu_start(at, end, count=2_000_000)

        def words(at):
            return bytes(cpu.mem_read(at, 200)).decode("utf-16le", "replace").split("\0")[0]
        run(code.ROUND_OF, stop, played - 1)
        name = words(0xC39AC8)
        cpu.mem_write(stack, bytes(0xC4))
        cpu.mem_write(stack - 0x40, bytes(0x40))
        run(0x2CD44F, 0x2CD66D, 0)                                                           # from the game's own question for the week on
        self.assertEqual(cpu.reg_read(UC_X86_REG_ESP), stack)
        lines = [line for line in map(words, (stack + 8, stack + 0x48, stack + 0x88)) if line]
        cpu.mem_write(0xC8EDB0, bytes(4))
        for row in range(3):
            cpu.mem_write(story + 0x104 * row, (sentence or "").encode("utf-16le") + bytes(2))
        for _picture in range(3):                                                            # the sentence is written once, not again in every picture
            run(0x2CF9F0, stop, 0)
        return name, lines, words(story)

    def test_the_preseason_has_its_own_weeks(self):
        """The Hall of Fame game alone in the first row, then three weeks; after them the season's first week."""
        if not importlib.util.find_spec("unicorn") or not XBE.exists():
            self.skipTest("needs unicorn and the original program (NFL2K5_RETAIL_EXTRACTION)")
        rows, after = (1, 16, 16, 16), "Boomer brings you full coverage of Week %d Action."
        for played, name, lines, ahead in ((1, "Hall of Fame", ["Hall of Fame", "Week"], "Preseason Week 1"),
                                           (2, "Preseason 1", ["Preseason", "Week 1"], "Preseason Week 2"),
                                           (3, "Preseason 2", ["Preseason", "Week 2"], "Preseason Week 3"),
                                           (4, "Preseason 3", ["Preseason", "Week 3"], "Week 1")):
            with self.subTest(played=played):
                self.assertEqual(self.week(7, rows, played, sentence=after % (played + 1)),
                                 (name, lines, after.replace("Week %d", ahead)))
        # five weeks as on the original disc, the first with all its games: its own count, no Hall of Fame week
        self.assertEqual(self.week(7, (16,) * 5, 1, 5, after % 2), ("Preseason 1", ["Preseason", "Week 1"], after.replace("Week %d", "Preseason Week 2")))
        self.assertEqual(self.week(7, (16,) * 5, 5, 5, after % 1)[2], after % 1)
        walks = "Who will walk away with Primetime Player honors?"
        self.assertEqual(self.week(7, rows, 2, sentence=walks)[2], walks)

    def test_the_rounds_after_the_season_have_one_name_everywhere(self):
        """17 weeks as on the original disc: its Pro Bowl is a week of its own; the menus' names are those of tools/menu_look/week.h."""
        if not importlib.util.find_spec("unicorn") or not XBE.exists():
            self.skipTest("needs unicorn and the original program (NFL2K5_RETAIL_EXTRACTION)")
        for k, name in enumerate(("Wild Card", "Divisional", "Championship", "Super Bowl", "Pro Bowl"), 1):
            self.assertEqual(self.week(9, (16,) * 17 + (4, 4, 2, 1, 1), 17 + k)[:2], (name, [name, "Weekend"]))

    def test_the_offence_is_ranked_by_the_yards_it_gained(self):
        """The game added receiving yards to passing yards, the same ones twice, so a passing club stood too high."""
        if not importlib.util.find_spec("unicorn") or not XBE.exists():
            self.skipTest("needs unicorn and the original program (NFL2K5_RETAIL_EXTRACTION)")
        import unicorn
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESP
        clubs, stack, stop, out = {1: (4000, 1000), 2: (3000, 2500), 3: (2000, 1500)}, 0x70080000, 0x70180000, 0x70100000    # passing, rushing
        cpu, data = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32), XBE.read_bytes()
        base, table = (struct.unpack_from("<I", data, at)[0] for at in (0x104, 0x120))
        cpu.mem_map(0x10000, 0x1600000)
        cpu.mem_map(0x70000000, 0x200000)
        _flags, va, _virtual, raw, size = struct.unpack_from("<5I", data, table - base)
        cpu.mem_write(va, data[raw:raw + size])
        for at, _retail, new in look._program().values():
            cpu.mem_write(at, new)
        cpu.mem_write(0xCB2D0, b"\xd9\x05" + struct.pack("<I", out) + b"\xc2\x04\x00")              # fld [out]; ret 4
        cpu.mem_write(0xC6430, b"\xb8\x03\x00\x00\x00\xc3")                                       # three clubs
        cpu.mem_write(0xC4C50, b"\x8d\x41\x01\xc3")                                               # the club's number + 1

        def asked(uc, _at, _size, _user):
            passing, rushing = clubs[uc.reg_read(UC_X86_REG_ECX)]
            uc.mem_write(out, struct.pack("<f", {0xD0: passing + rushing, 0xD1: 2 * passing + rushing}[uc.reg_read(UC_X86_REG_EDX)]))
        cpu.hook_add(unicorn.UC_HOOK_CODE, asked, begin=0xCB2D0, end=0xCB2D0)
        places = {}
        for club in clubs:
            cpu.mem_write(stack, struct.pack("<I", stop))
            cpu.reg_write(UC_X86_REG_ESP, stack)
            cpu.reg_write(UC_X86_REG_ECX, club)
            cpu.emu_start(0x2CDC60, stop, count=10_000)
            self.assertEqual(cpu.reg_read(UC_X86_REG_EIP), stop)
            places[club] = cpu.reg_read(UC_X86_REG_EAX)
        self.assertEqual(places, {2: 1, 1: 2, 3: 3})

    def test_the_season_keeps_its_weeks(self):
        if not importlib.util.find_spec("unicorn") or not XBE.exists():
            self.skipTest("needs unicorn and the original program (NFL2K5_RETAIL_EXTRACTION)")
        for played in (1, 9, 16):
            text = "Berman's Primetime Players for Week %d." % (played + 1)
            self.assertEqual(self.week(8, (16,) * 18, played, sentence=text), (f"WEEK {played}", [f"Week {played}"], text))
        self.assertEqual(self.week(8, (16,) * 17, 17, sentence="Players for Week 18.")[2], "Players for Wild Card Weekend.")

    def test_a_quarterback_who_ran_gets_his_passing_line(self):
        """The game's own loop at 0x15D120 with our bytes in it; the two lookups it makes are replaced by fixed ones."""
        if not importlib.util.find_spec("unicorn") or not XBE.exists():
            self.skipTest("needs unicorn and the original program (NFL2K5_RETAIL_EXTRACTION)")
        import unicorn
        from unicorn.x86_const import UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ESI, UC_X86_REG_ESP
        man, stats, stack, lines, out = 0x700000, 0x710000, 0x728000, 0x740000, 0x750000
        numbers = {0x4C: 221, 4: 19, 0x23: 33, 0x40: 2, 0x50: 91, 3: 7, 0x3F: 1, 0x4F: 80, 0x2E: 6, 0x3E: 1}
        ran, threw = (2, 91, 7, 1), (1, 221, 19, 33)
        for position, attempts, kind, want in ((0, 33, 2, threw), (0, 0, 2, ran), (7, 33, 2, ran), (0, 33, 1, threw), (0, 33, 3, (3, 80, 6, 1))):
            cpu, data = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32), XBE.read_bytes()
            cpu.mem_map(0x10000, 0x7F0000)
            base, count, table = (struct.unpack_from("<I", data, at)[0] for at in (0x104, 0x11C, 0x120))
            for row in range(count):
                _flags, va, _size, raw, length = struct.unpack_from("<5I", data, table - base + 0x38 * row)
                if va + length < 0x600000:
                    cpu.mem_write(va, data[raw:raw + length])
            for name, (at, _retail, new) in look._program().items():
                if name.startswith("passer"):
                    cpu.mem_write(at, new)
            cpu.mem_write(0x73730, b"\xb8" + struct.pack("<I", man) + b"\xc3")
            cpu.mem_write(0xCB240, b"\xd9\x04\x95" + struct.pack("<I", stats) + b"\xc2\x04\x00")
            for field, value in {**numbers, 0x23: attempts}.items():
                cpu.mem_write(stats + 4 * field, struct.pack("<f", value))
            cpu.mem_write(man + 0x35, bytes([position]))
            cpu.mem_write(lines, struct.pack("<4I", 0x1234, 0, kind, kind))
            cpu.mem_write(stack + 0x10, struct.pack("<I", 1))
            for register, value in ((UC_X86_REG_ESP, stack), (UC_X86_REG_EBP, lines), (UC_X86_REG_ESI, out + 10),
                                    (UC_X86_REG_EBX, lines + 8 - out - 10)):
                cpu.reg_write(register, value)
            cpu.emu_start(0x15D120, 0x15D2E4, count=2000)
            who, how, yards, first, second = struct.unpack("<IHHBB", cpu.mem_read(out, 10))
            self.assertEqual((who, how, yards, first, second), (man, *want), (position, attempts, kind))

    def note(self, text, stats, played=17):
        """The three lines of a box score's remark, drawn by the page itself: the visitors' man Kroeger has ``stats``, their club has ``played`` games."""
        import unicorn
        from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESP
        stack, stop, card, numbers, room = 0x70080000, 0x70180000, 0x70100000, 0x70110000, 0x70120000
        cpu, data = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32), XBE.read_bytes()
        base, count, table = (struct.unpack_from("<I", data, at)[0] for at in (0x104, 0x11C, 0x120))
        cpu.mem_map(0x10000, 0x1600000)
        cpu.mem_map(0x70000000, 0x200000)
        for index in range(count):
            _flags, va, _virtual, raw, size = struct.unpack_from("<5I", data, table - base + 0x38 * index)
            cpu.mem_write(va, data[raw:raw + size])
        for at, _retail, new in look._program().values():
            cpu.mem_write(at, new)
        put = lambda at, *values: cpu.mem_write(at, struct.pack(f"<{len(values)}I", *values))
        wide = lambda at, word: cpu.mem_write(at, word.encode("utf-16le") + bytes(2))
        cpu.mem_write(0x5151C4, bytes([18]))
        for at, value in ((0xE576A0, 2), (0xE576A4, 8), (0xE576B0, 18), (0xE576B4, played), (0xC39ABC, 0), (0xC39AC4, card)):
            put(at, value)
        for row in range(22):
            for game in range(17):
                cell = row * 17 + game
                there = row < 18 and not game
                cpu.mem_write(0xE57C40 + 8 * cell, bytes([3 if row < played else 0, 0, 1, 9, 9]) if there else b"\7")
                cpu.mem_write(0xE57954 + 2 * cell, bytes([there, there]))
                cpu.mem_write(0xE587F0 + 10 * cell, bytes([7, 0, 0, 0, 0, 3, 0, 0, 0, 0]) if there and row < played else bytes(10))
        for side, (club, last) in enumerate((("Texans", "Stroud"), ("Ravens", "Kroeger"))):
            at = room + 0x1000 * side
            put(0xE5786C + 4 * side, at)
            put(at, at + 0x400)
            cpu.mem_write(at + 0x11C, b"\1")
            put(at + 0x400 + 0x10, at + 0x800, at + 0x840)
            for offset, word in ((0x800, "First"), (0x840, last), (0x880, club)):
                wide(at + offset, word)
            for field in range(0x100, 0x11C, 4):
                put(at + field, at + 0x880)
        record = 0xE5A2F4
        cpu.mem_write(record, bytes(0x32C))
        put(record + 0x1C, room + 0x400)
        put(record + 0xF4, room + 0x1400)
        wide(record + 0xFC, text)
        cpu.mem_write(0xCB240, b"\xd9\x04\x95" + struct.pack("<I", numbers) + b"\xc2\x04\x00")
        for field, value in stats.items():
            cpu.mem_write(numbers + 4 * field, struct.pack("<f", value))
        ids = (0x3CF7ED06, 0x1C1F7936, 0x37322AF5)
        put(card, card + 0x800, len(ids), card + 0x1000)
        for row, source in enumerate(ids):
            put(card + 0x1000 + 144 * row + 128, source, 0, 0, 0)
        said = {}

        def quiet(_cpu, at, _size, _user):
            if at == 0x1513D0:
                row = (cpu.reg_read(UC_X86_REG_ECX) - card - 0x1000) // 144
                said[row] = bytes(cpu.mem_read(cpu.reg_read(UC_X86_REG_EDX), 200)).decode("utf-16le", "replace").split("\0")[0]
            top = cpu.reg_read(UC_X86_REG_ESP)
            cpu.reg_write(UC_X86_REG_EIP, struct.unpack("<I", cpu.mem_read(top, 4))[0])
            cpu.reg_write(UC_X86_REG_ESP, top + 4)
        for at in (0x2DE60, 0x1513D0, 0x35B9C0):
            cpu.hook_add(unicorn.UC_HOOK_CODE, quiet, begin=at, end=at)
        put(stack, stop)
        cpu.reg_write(UC_X86_REG_ESP, stack)
        cpu.emu_start(0x2641C0, stop, count=3_000_000)
        self.assertEqual(cpu.reg_read(UC_X86_REG_EIP), stop)
        return [said[row] for row in range(3)]

    def test_a_percentage_needs_the_leagues_minimum(self):
        """The game's own choice counts everybody: a punter with four field goals led the league with 100%.  NFL: one field goal, 14 passes a team game."""
        if not importlib.util.find_spec("unicorn") or not XBE.exists():
            self.skipTest("needs unicorn and the original program (NFL2K5_RETAIL_EXTRACTION)")
        goals, passes = "Kroeger:|100% FG percentage|(1st in NFL)", "Kroeger:|QB rating 109.7|(1st in NFL)"
        for made, tried, weeks, fits in ((4, 4, 17, 0), (16, 16, 17, 0), (17, 17, 17, 1), (35, 36, 17, 1), (1, 1, 1, 1), (2, 2, 3, 0)):
            said = self.note(goals, {0xC7: tried, 0xC8: made}, weeks)
            self.assertEqual(said[1:] if fits else said[0], [f"{made} of {tried} field goals", ""] if fits else "First Stroud", (made, tried, weeks, said))
        for tried, weeks, fits in ((237, 17, 0), (238, 17, 1), (14, 1, 1), (27, 2, 0)):
            said = self.note(passes, {0x23: tried, 4: 200}, weeks)
            self.assertEqual(said if fits else said[0], ["First Kroeger", "QB rating 109.7", ""] if fits else "First Stroud", (tried, weeks, said))
        self.assertEqual(self.note("Kroeger:|12 rushing TDs|(1st in NFL)", {}), ["First Kroeger", "12 rushing TDs", "(1st in NFL)"])

    def test_two_clubs_get_the_colours_of_the_menus(self):
        """Every visitor at every home club, and the created teams: what the pages' own code gives a plane against the rule of the menus'
        core (tools/menu_look/core.c, sides_by_code) read from the same file."""
        if not importlib.util.find_spec("unicorn") or not XBE.exists():
            self.skipTest("needs unicorn and the original program (NFL2K5_RETAIL_EXTRACTION)")
        import unicorn
        from unicorn.x86_const import UC_X86_REG_ESP
        text = (ROOT / "tools" / "menu_look" / "bar_colors.h").read_text()
        rows = {int(m[1]): [int(v, 0) for v in m[2].split(",") if v.strip()]
                for m in re.finditer(r"^ *\[ ?(\d+)\] = \{([^}]*)\}", text, re.M)}
        near = [int(v, 0) for v in re.search(r"bar_near\[32\] = \{([^}]*)\}", text)[1].split(",") if v.strip()]
        slot = lambda n: 31 if n == 37 else n
        cpu, data = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32), XBE.read_bytes()
        cpu.mem_map(0x10000, 0x1600000)
        base, count, table = (struct.unpack_from("<I", data, at)[0] for at in (0x104, 0x11C, 0x120))
        for row in range(count):
            _flags, va, _virtual, raw, size = struct.unpack_from("<5I", data, table - base + 0x38 * row)
            cpu.mem_write(va, data[raw:raw + size])
        for at, _retail, new in look._program().values():
            cpu.mem_write(at, new)
        cpu.mem_write(0x2F030, b"\xc2\x04\x00")                                             # the scene's clock stands still
        free, names = 0x1500000, ("V0", "V1", "W0", "W1", "G1", "H1")
        cpu.mem_write(free, struct.pack("<III", free + 0x40, 0, 0) + bytes(0x34) + struct.pack("<7I", *[0] * 7) + struct.pack("<II", len(names), free + 0x100))
        for index, name in enumerate(names):
            cpu.mem_write(free + 0x100 + 128 * index, struct.pack("<I", free + 0x800 + 16 * index))
            cpu.mem_write(free + 0x800 + 16 * index, name.encode("utf-16le") + b"\0\0")
        cpu.mem_write(free + 0x900, b"\x8b\x04\x8d" + struct.pack("<I", free + 0x920) + b"\xc3")    # the clubs: 0 home, 1 visitors
        cpu.mem_write(free + 0x910, struct.pack("<II", free + 0x900, 0))
        for side in (0, 1):
            cpu.mem_write(free + 0x920 + 4 * side, struct.pack("<I", free + 0x1000 + 0x400 * side))
            cpu.mem_write(free + 0x1000 + 0x400 * side + 0x10C, struct.pack("<I", free + 0x940 + 8 * side))
        clubs = [n for n in rows if n < 31 or n == 37]
        created = [n for n in rows if n > 50]
        self.assertEqual((len(clubs), len(created)), (32, 34))
        for away, home in [(a, b) for a in clubs for b in clubs if a != b] + [(n, clubs[0]) for n in created]:
            for side, club in ((0, home), (1, away)):
                cpu.mem_write(free + 0x940 + 8 * side, f"{club:02}".encode("utf-16le") + b"\0\0")
            cpu.mem_write(free + 0x1F000, struct.pack("<IIfI", 0x15FFFF0, free, 0.0, free + 0x910))
            cpu.reg_write(UC_X86_REG_ESP, free + 0x1F000)
            cpu.emu_start(code.DRESS, 0x15FFFF0, count=200000)
            got = [struct.unpack("<I", cpu.mem_read(free + 0x100 + 128 * index + 24, 4))[0] for index in range(len(names))]
            other = 0 if slot(away) < 32 and slot(home) < 32 and near[slot(away)] >> slot(home) & 1 else 2     # 0: the visitors take their second colour
            wing = lambda n, second: (rows[n][2] or 0xFFC3CAD2) if second else rows[n][0]
            hold = lambda n, second: (rows[n][3] or 0xFF747B84) if second else rows[n][1]
            want = [wing(home, other == 1), wing(away, other == 0), hold(home, other == 1), hold(away, other == 0), rows[away][0], rows[away][1]]
            self.assertEqual([hex(v) for v in got], [hex(v) for v in want], (away, home))

    def test_every_text_is_fixed_or_known_to_the_code(self):
        source = "".join(path.read_text() for path in TOOLS.glob("*.c"))
        known = {int(value, 16) for value in re.findall(r"0x[0-9A-Fa-f]{3,8}", source)}
        for name in look.SCENES:
            for text in look.layout(name).texts:
                if not isinstance(text.source, str):
                    self.assertTrue(text.source in known or look.OWN <= text.source < look.OWN + 0x100, f"{name}: {text.source:#x}")

    def test_no_layer_is_longer_than_the_game_draws(self):
        """Seen in the game 12/24: a strip of 1953 corners had a white patch in the first shield, 1569 are whole."""
        for wide in (True, False):
            for name in look.SCENES:
                for layer, strip in look.layout(name, wide).strips.items():
                    self.assertLessEqual(len(strip), 1600, f"{name}: {layer}")

    def test_the_pages_stay_inside_the_picture(self):
        for wide, low, high in ((True, 0, 1706), (False, 167, 1539)):
            for name in look.SCENES:
                at = look.layout(name, wide)
                for text in at.texts:
                    x = (text.x - at.x(0)) / (at.x(1) - at.x(0))
                    self.assertTrue(low <= x <= high, f"{name}, {'16:9' if wide else '4:3'}: a text at {x:.0f}")


if __name__ == "__main__":
    unittest.main()
