"""A club's record never counts a playoff game: SportsCenter, Coach Matchup, MyCareer Hub, MyCareer's trade and release pages.

    python3 -m pytest -q tests/mod_editor/test_b82_season_record.py

The game's own sums for the year (0xC7720 wins, 0xC7750 losses, 0xC7780 ties) go over all 22 weeks: a 13-4 team that lost in January
stood as 13-5 beside the 13-4 of the schedule (running game, 12/25).
"""
import importlib.util
from pathlib import Path
import re
import struct
import sys
import unittest

from tests.mod_editor._elf32 import needs_elf32

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tools")) if p not in sys.path]

from tests import test_nfl2k5_sportscenter_look as show

HAVE = bool(importlib.util.find_spec("unicorn")) and show.XBE.is_file()
YEAR = 0xC7720, 0xC7750, 0xC7780
SOURCES = sorted([*(ROOT / "tools/sportscenter_look").glob("*.[ch]"), *(ROOT / "tools/rest_pages").glob("*.[ch]"), ROOT / "tools/mycareer_home/moves.c"])
GRID, SCORES, TEAMS, LENGTH, SHELF = 0xE57C40, 0xE587F0, 0xE5786C, 0x5151C4, 0x1500000
SHARKS, BEARS, OTHERS = SHELF + 0x1000, SHELF + 0x2000, SHELF + 0x3000
SEASON, WITH_JANUARY = {SHARKS: (13, 4, 0), BEARS: (11, 5, 1)}, {SHARKS: (15, 5, 0), BEARS: (13, 6, 1)}


def league(length):
    """(address, bytes): the season of SEASON in `length` weeks, the last one free if there are 18; then two wins and a loss each in January."""
    out = [(LENGTH, bytes([length])), (0xE576A0, struct.pack("<2I", 1, 9)), (GRID, bytes([7, 0, 0, 0, 0, 0, 0, 0]) * (17 * 22)), (TEAMS, struct.pack("<I", OTHERS) * 32)]
    for number, (club, name) in enumerate(((SHARKS, "Sharks"), (BEARS, "Bears"), (OTHERS, "Others"))):
        words = SHELF + 0x100 * number
        out += [(TEAMS + 4 * number, struct.pack("<I", club)), (words, name.encode("utf-16le") + bytes(2)), (words + 0x40, f"0{number}".encode("utf-16le") + bytes(2)),
                (club + 0x104, struct.pack("<3I", words, words, words + 0x40))]
        if club in SEASON:
            results = [*("WLT"[k] for k in range(3) for _ in range(SEASON[club][k])), *[None] * (length - 17), *"WWL"]
            for week, result in enumerate(results):
                if result:
                    at = 17 * week + number
                    out += [(GRID + 8 * at, bytes([3, number, 2, 0, 0, 0, 0, 0])), (SCORES + 10 * at, bytes([{"W": 21, "L": 3, "T": 14}[result], 0, 0, 0, 0, 14, 0, 0, 0, 0]))]
    return out


def count(program, at, club, *what, length=17, eax=0, hook=None):
    """What the function `at` returns for the club, with the game's own program and the league beside it. program = (address, bytes) or None."""
    import unicorn
    from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESP
    cpu, data = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32), show.XBE.read_bytes()
    base, sections, table = (struct.unpack_from("<I", data, i)[0] for i in (0x104, 0x11C, 0x120))
    cpu.mem_map(0x10000, 0x1600000)
    cpu.mem_map(0x4000000, 0x100000)
    for index in range(sections):
        _flags, va, _virtual, raw, size = struct.unpack_from("<5I", data, table - base + 0x38 * index)
        cpu.mem_write(va, data[raw:raw + size])
    for place, value in [*league(length), *([program] if program else [])]:
        cpu.mem_write(place, value)
    cpu.mem_write(0x40F0000, struct.pack("<I", 0x40FF000))
    for register, value in ((UC_X86_REG_ESP, 0x40F0000), (UC_X86_REG_ECX, club), (UC_X86_REG_EAX, eax), (UC_X86_REG_EDX, what[0] if what else 0)):
        cpu.reg_write(register, value)
    if hook:
        cpu.hook_add(unicorn.UC_HOOK_CODE, hook)
    cpu.emu_start(at, 0x40FF000, count=1_000_000)
    assert cpu.reg_read(UC_X86_REG_EIP) == 0x40FF000, "does not come back"
    return cpu.reg_read(UC_X86_REG_EAX)


class Sources(unittest.TestCase):
    def test_no_page_asks_the_games_sums_for_the_year(self):
        for path in SOURCES:
            text = re.sub(r"//[^\n]*|/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
            self.assertEqual(re.findall(r"0x0*c77[258]0", text, re.I), [], path.relative_to(ROOT))


@unittest.skipUnless(HAVE, "needs unicorn and the original program (NFL2K5_RETAIL_EXTRACTION)")
class Records(unittest.TestCase):
    def test_the_league_of_this_test_has_playoff_games(self):
        for length in (17, 18):
            for club, want in WITH_JANUARY.items():
                self.assertEqual(tuple(count(None, at, club, length=length) for at in YEAR), want)

    def test_mycareers_trade_and_release_pages(self):
        """The strip with the team's name and record, drawn; its last text is the record."""
        from mod_editor.core import nfl2k5_my_career_home_code as home
        from unicorn.x86_const import UC_X86_REG_EAX
        at, body = 0x4000000, bytearray(home.CODE)
        for place, kind, name, value in home.RELOCATIONS:
            if name in ("", "code"):                                                         # the game's address, or a place of this code
                more = struct.unpack_from("<I", body, place)[0] + value + (at if name else 0) - (at + place if kind == 2 else 0)
                struct.pack_into("<I", body, place, more & 0xFFFFFFFF)
        for name in ("quad", "box", "fit_left", "text_left"):
            body[home.LABELS[name]] = 0xC3                                                   # ret: nothing is drawn here
        written = []

        def seen(cpu, place, _size, _user):
            if place == at + home.LABELS["text_left"]:
                written.append(bytes(cpu.mem_read(cpu.reg_read(UC_X86_REG_EAX), 60)).decode("utf-16le", "replace").split("\0")[0])
        for length in (17, 18):
            for club, want in SEASON.items():
                count((at, bytes(body)), at + home.LABELS["header"], club, length=length, eax=club, hook=seen)
                self.assertEqual(written.pop(), "-".join(map(str, want if want[2] else want[:2])))

    @needs_elf32
    def test_coach_matchup_and_mycareer_hub(self):
        spec = importlib.util.spec_from_file_location("rest_build_record", ROOT / "tools/rest_pages/build.py")
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        body, labels = build.code(0x4000000, 0x4080000)
        for length in (17, 18):
            for club, want in SEASON.items():
                self.assertEqual(tuple(count((0x4000000, body), labels["season_count"], club, k, length=length) for k in range(3)), want)

    def card(self, name, *put, length=18):
        return show.CodeTests.draw(name, (*league(length), *put))

    def test_the_box_score_of_a_playoff_week(self):
        for length in (17, 18):
            words = self.card("box score", (0xB72918, struct.pack("<I", SHELF + 0x4000)), (0xC39CC8, struct.pack("<I", length + 1) + bytes(252)), (0xC39ABC, bytes(4)), length=length)
            self.assertIn("13-4", words)
            self.assertNotIn("15-5", words)

    def test_the_preview_of_the_super_bowl(self):
        words = self.card("super bowl", (0xC8EAC8, struct.pack("<2I", SHARKS, BEARS)))
        self.assertIn("13-4", words)
        self.assertIn("11-5-1", words)

    def test_the_playoff_picture(self):
        words = self.card("playoff picture", (0xC146A0, struct.pack("<I", SHELF + 0x800)), (SHELF + 0x800, struct.pack("<2I", SHARKS, BEARS) + bytes(24)))
        self.assertEqual(words[:8], ["Sharks", "13", "4", "0", "Bears", "11", "5", "1"])


if __name__ == "__main__":
    unittest.main()
