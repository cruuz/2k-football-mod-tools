"""The owner's goal at the end of a season reads the schedule's own rows only (12/28: a league's fourth season stopped after the Super Bowl)."""
import itertools
import os
from pathlib import Path
import struct
import unittest

from mod_editor.core import nfl2k5_season_length as season
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

try:
    import unicorn as uc
    import unicorn.x86_const as x86
except ImportError:
    uc = None

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XBE", Path(__file__).resolve().parents[2] / "extracted/ESPN NFL 2K5 (USA)/default.xbe"))
MET, REVIEW, GRID, SCORES, CLUBS = 0x2BA230, 0x2BA620, 0xE57C40, 0xE587F0, 0xE5786C
STACK, STOP, CLUB = 0x3010000, 0x3000000, 0x3020000            # CLUB: 32 clubs of 0x200 bytes


@unittest.skipUnless(RETAIL.is_file(), "needs the original default.xbe")
class Bytes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = RETAIL.read_bytes()
        cls.old = season.apply(cls.retail)[0]
        cls.new, cls.receipt = season.repair_owner_goal_row(cls.old)

    def test_five_bytes_and_the_digest(self):
        at = XbeImage(self.old).offset(0x2BA25F)
        changed = [i for i, (a, b) in enumerate(zip(self.old, self.new)) if a != b]
        self.assertEqual([i for i in changed if i >= XbeImage(self.old).headers_size], [at + k for k in range(5)])
        self.assertEqual((self.old[at:at + 5].hex(), self.new[at:at + 5].hex()), ("e83cd3e0ff", "31c0909090"))
        self.assertFalse(self.receipt["already_applied"])
        self.assertEqual(season.simple_status(self.old), season.simple_status(self.new))      # an older disc still reads as installed
        for section in season._sections(self.new):
            d = section.header_offset + 36
            self.assertEqual(self.new[d:d + 20], season.section_digest(self.new, section))

    def test_twice_is_once_and_the_original_calendar_keeps_its_call(self):
        for payload in (self.new, self.retail):
            again, receipt = season.repair_owner_goal_row(payload)
            self.assertTrue(receipt["already_applied"])
            self.assertEqual(again, payload)

    def test_foreign_bytes_are_refused(self):
        for payload, va in itertools.product((self.old, self.new, self.retail), (0x2BA257, 0x2BA258, 0x2BA259, 0x2BA25D, 0x2BA25F, 0x2BA263, 0x2BA265)):
            bad = bytearray(payload)
            bad[XbeImage(payload).offset(va)] ^= 0x40
            with self.assertRaises(season.SeasonLengthError, msg=hex(va)):
                season.repair_owner_goal_row(bytes(bad))

    def test_no_reader_of_the_schedule_is_given_a_row_behind_it(self):
        """Every call of a reader that does not check its row, with the row written right before it."""
        readers = (0xC4E00, 0xC4E20, 0xC4F10, 0xC4F20, 0xC4F90, 0xC4FB0, 0xC4FD0, 0xC5110, 0xC5150, 0xC51C0, 0xC75A0)      # 0xC6920 stops at 22 itself
        found = {}
        for name, payload in (("old", self.old), ("new", self.new)):
            text = XbeImage(payload).read(0x11000, 0x3C0000)
            for i in range(24, len(text) - 5):
                if text[i] == 0xE8 and (0x11000 + i + 5 + struct.unpack_from("<i", text, i + 1)[0]) & 0xFFFFFFFF in readers:
                    for k in range(5, 16):                          # mov ecx/edx, row
                        if text[i - k] in (0xB9, 0xBA) and season.GRID_ROWS <= struct.unpack_from("<I", text, i - k + 1)[0] < 40:
                            found.setdefault(name, []).append(hex(0x11000 + i))
        self.assertEqual(found, {"old": ["0x2ba25f"]})


@unittest.skipUnless(uc and RETAIL.is_file(), "needs unicorn and the original default.xbe")
class Goal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Bytes.setUpClass()

    def machine(self, payload):
        m = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
        m.mem_map(0x10000, 0x1700000)
        m.mem_map(STOP, 0x40000)
        for s in season._sections(payload):
            m.mem_write(s.virtual_address, payload[s.raw_offset:s.raw_offset + s.raw_size])
        m.mem_write(GRID, bytes((7, 0, 0, 0, 0, 0, 0, 0)) * (22 * 17) + bytes(22 * 17 * 10))
        m.mem_write(0xE576A0, struct.pack("<I", 2))                  # MyNFL
        m.mem_write(0xE576AC, struct.pack("<I", 32))
        for club in range(32):
            m.mem_write(CLUBS + 4 * club, struct.pack("<I", CLUB + 0x200 * club))
        return m

    def met(self, m, goal, club=5):
        """1 when the club has met the goal (0x2BA230), None when the game would stop."""
        m.mem_write(CLUB + 0x200 * club + 0x134, struct.pack("<I", goal))
        m.mem_write(STACK, struct.pack("<I", STOP))
        for reg, value in ((x86.UC_X86_REG_ESP, STACK), (x86.UC_X86_REG_ECX, CLUB + 0x200 * club), (x86.UC_X86_REG_EDI, 77), (x86.UC_X86_REG_ESI, 78)):
            m.reg_write(reg, value)
        try:
            m.emu_start(MET, STOP, count=200_000)
        except uc.UcError:
            return None
        self.assertEqual([m.reg_read(r) for r in (x86.UC_X86_REG_EIP, x86.UC_X86_REG_ESP, x86.UC_X86_REG_EDI, x86.UC_X86_REG_ESI)], [STOP, STACK + 4, 77, 78])
        return m.reg_read(x86.UC_X86_REG_EAX)

    def game(self, m, row, slot, home, away, points):
        m.mem_write(GRID + 8 * (17 * row + slot), bytes((3, home, away, 1, 9, 26, 1, 0)))
        m.mem_write(SCORES + 10 * (17 * row + slot), bytes(points))

    def test_the_first_weeks_quarters(self):
        """The first game's home side in the first quarter and its away side in the fourth are two of the 17 bytes read."""
        old, new = self.machine(Bytes.old), self.machine(Bytes.new)
        stops = {}
        for name, m in (("old", old), ("new", new)):
            for first, fourth in itertools.product((0, 3, 7, 10, 14), repeat=2):
                self.game(m, 0, 0, 7, 20, (first, 0, 7, 3, 0, 0, 7, 3, fourth, 0))
                if self.met(m, 6) != 0:
                    stops.setdefault(name, set()).add((first, fourth))
        self.assertEqual(stops, {"old": {(a, b) for a, b in itertools.product((0, 3, 7, 10, 14), repeat=2) if max(a, b) > 7}})

    def test_every_score_the_missing_row_covered(self):
        """17 bytes, eight apart, over the first week's 16 games: each alone stopped the game."""
        for k in range(17):
            for name, payload, wanted in (("old", Bytes.old, None), ("new", Bytes.new, 0)):
                m = self.machine(payload)
                m.mem_write(SCORES + 8 * k, b"\x0a")
                self.assertEqual(self.met(m, 6), wanted, (name, k))

    def test_scores_never_count_as_a_playoff_win(self):
        """3 points in the quarter read as "played", and the next two bytes as clubs: 5, a club that won nothing there."""
        wins = {}
        for name, payload in (("old", Bytes.old), ("new", Bytes.new)):
            m = self.machine(payload)
            self.game(m, 0, 0, 7, 20, (3, 5, 0, 7, 0, 0, 0, 0, 0, 0))
            m.mem_write(SCORES + 10 * 22 * 17, bytes((9, 0, 0, 0, 0, 0, 0, 0, 0, 0)))       # what stands where that row's points would be
            self.game(m, 18, 0, 5, 9, (7, 0, 0, 0, 0, 0, 0, 0, 0, 0))
            wins[name] = self.met(m, 6)
        self.assertEqual(wins, {"old": 1, "new": 0})                                      # one real win is not two

    def test_the_goals_by_every_playoff_round(self):
        """All nine goals over every run through the playoffs, against the original with its own rows."""
        repaired, original = self.machine(Bytes.new), self.machine(Bytes.retail)
        for m, first in ((repaired, 18), (original, 17)):
            self.game(m, 0, 0, 7, 20, (3, 0, 0, 0, 0, 0, 0, 0, 7, 0))
        for run in itertools.product(range(3), repeat=4):                                   # not there, lost, won
            for m, first in ((repaired, 18), (original, 17)):
                for k, result in enumerate(run):
                    self.game(m, first + k, 0, 5 if result else 6, 9, (7 * (result == 2), 0, 0, 0, 0, 3, 0, 0, 0, 0))
            for goal in range(9):
                self.assertEqual(self.met(repaired, goal), self.met(original, goal), (run, goal))
            self.assertEqual(self.met(repaired, 6), int(run.count(2) >= 2), run)


if __name__ == "__main__":
    unittest.main()
