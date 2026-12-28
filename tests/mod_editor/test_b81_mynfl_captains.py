"""MyNFL captains: the popup row, the limit, the years at each season, club changes and the computer's choices.

The installed machine code runs under Unicorn on the patched retail executable, entered through the game's own
instructions at each of the five sites.  Only the game's rating, popup, notice and reserve routines are stood in for."""
from __future__ import annotations

import collections
import hashlib
import json
import os
import struct
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_captain_patch as cap
from mod_editor.core import nfl2k5_hair_styles as hair
from mod_editor.core import nfl2k5_modern_numbers as numbers
from mod_editor.core import nfl2k5_music_archive as archive
from mod_editor.core import nfl2k5_mynfl_captains as mynfl
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_bump_strength import _sections
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

try:
    import unicorn  # noqa: F401
    HAVE_UC = True
except ImportError:
    HAVE_UC = False
RETAIL_XISO = Path(os.environ.get("NFL2K5_RETAIL_XISO", ""))
HAVE_RETAIL = RETAIL_XISO.is_file()

ROOT, PLAYERS, CLUBS, TEXT, STACK = 0x03000000, 0x03010000, 0x03100000, 0x03200000, 0xD0080000
STOP = 0x03300000
QB, K, WR, CB, LB, C, T, DT = 0, 1, 3, 4, 11, 12, 14, 15
REGULAR, PLAYOFFS, PRESEASON = 8, 9, 7


def _retail_xbe() -> bytes:
    with archive.Disc(RETAIL_XISO, descriptors=()) as disc:
        entry = disc.entries["default.xbe"]
        return disc.read(entry.size, entry.byte_offset)


class League:
    """A small franchise in the game's own memory layout."""

    def __init__(self, xbe: bytes, clubs: int = 32):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
        from unicorn import x86_const as x
        self.x, self.mu = x, Uc(UC_ARCH_X86, UC_MODE_32)
        sections = _sections(xbe)
        self.mu.mem_map(0x10000, 0x1600000 - 0x10000)              # the executable, its data and the allocator's pages
        for s in sections:
            self.mu.mem_write(s.virtual_address, xbe[s.raw_offset:s.raw_offset + s.raw_size])
        self.mu.mem_map(ROOT, 0x400000)
        self.mu.mem_map(STACK - 0x20000, 0x30000)
        self.mu.mem_map(0, 0x1000)
        self.count, self.names, self.ratings, self.injured = 0, TEXT, {}, {}
        self.club_count, self.users, self.notices, self.answer, self.rows = clubs, set(), [], -1, []
        self.word(0xB72918, ROOT)
        self.word(ROOT + 4, PLAYERS)
        self.word(ROOT + 0x18, clubs)
        self.word(ROOT + 0x1C, CLUBS)
        for i in range(clubs):
            self.word(0xE5786C + 4 * i, self.club(i))
        self.word(0xE576A0, 2)
        self.stage(REGULAR)
        self.season(0)
        stubs = {0x246D90: (self._rating, 0), 0x14E440: (self._popup, 0x18), 0x14E520: (self._notice, 0),
                 0x246E50: (lambda ecx, _edx, _esp: len(self.injured.get(ecx, ())), 0),
                 0x246EC0: (lambda ecx, edx, _esp: self.injured[ecx][edx], 0),
                 0xC4D50: (lambda ecx, _edx, _esp: ecx in self.users, 0),
                 0xC4BE0: (lambda _ecx, _edx, _esp: self.club_count, 0)}
        self.writes = []

        def stub(uc, address, _size, _user):
            if address not in stubs:
                return
            call, pops = stubs[address]
            esp = uc.reg_read(x.UC_X86_REG_ESP)
            value = int(call(uc.reg_read(x.UC_X86_REG_ECX), uc.reg_read(x.UC_X86_REG_EDX), esp))
            uc.reg_write(x.UC_X86_REG_EAX, value & 0xFFFFFFFF)
            uc.reg_write(x.UC_X86_REG_ECX, 0xDEADBEEF)      # the game's routines keep neither
            uc.reg_write(x.UC_X86_REG_EDX, 0xDEADBEEF)
            uc.reg_write(x.UC_X86_REG_EIP, struct.unpack("<I", uc.mem_read(esp, 4))[0])
            uc.reg_write(x.UC_X86_REG_ESP, esp + 4 + pops)
        for va in stubs:
            self.mu.hook_add(UC_HOOK_CODE, stub, begin=va, end=va)
        self.mu.hook_add(UC_HOOK_MEM_WRITE, lambda _u, _a, at, size, _v, _d: self.writes.append((at, size)))

    # ---- memory
    def word(self, at, value=None):
        if value is None:
            return struct.unpack("<I", self.mu.mem_read(at, 4))[0]
        self.mu.mem_write(at, struct.pack("<I", value & 0xFFFFFFFF))

    def text(self, at):
        return bytes(self.mu.mem_read(at, 640)).decode("utf-16le", "replace").split("\0")[0]

    def stage(self, value):
        self.word(0xE576A4, value)

    def season(self, value):
        self.word(0xE576B8, value)

    def club(self, i):
        return CLUBS + 500 * i

    def roster(self, club):
        return [self.word(club + 4 * i) for i in range(self.mu.mem_read(club + 0x11C, 1)[0])]

    def set_roster(self, club, players):
        for i, p in enumerate(players):
            self.word(club + 4 * i, p)
        self.mu.mem_write(club + 0x11C, bytes([len(players)]))

    def player(self, club=None, code=0, position=LB, rating=80, years=5, first="John", last=None, birth=0):
        at = PLAYERS + 0x54 * self.count
        self.count += 1
        self.word(ROOT, self.count)
        record = bytearray(0x54)
        for off, value in ((0x10, first), (0x14, last or f"Tester {self.count}")):
            raw = (value + "\0").encode("utf-16le")
            self.mu.mem_write(self.names, raw)
            struct.pack_into("<I", record, off, self.names)
            self.names += len(raw) + 2
        struct.pack_into("<I", record, 0x18, birth or (self.count * 0x1000))
        record[0x0D], record[0x25], record[0x35] = code << 4 | 7, years, position
        self.mu.mem_write(at, bytes(record))
        self.ratings[at] = rating
        if club is not None:
            self.set_roster(club, self.roster(club) + [at])
        return at

    def code(self, p):
        value = self.mu.mem_read(p + 0x0D, 1)[0]
        assert value & 15 == 7, "the hair style bits changed"
        return value >> 4

    # ---- the game's routines we stand in for
    def _rating(self, p, edx, _esp):
        assert edx == 0
        return self.ratings[p]

    def _popup(self, _ecx, _edx, esp):
        items = struct.unpack("<I", self.mu.mem_read(esp + 4, 4))[0]
        assert struct.unpack("<5I", self.mu.mem_read(esp + 8, 20)) == (0, 0x11111111, 0, 0xFFFFFFFF, 0)
        self.rows = []
        while self.word(items):
            self.rows.append((self.text(self.word(items)), self.word(items + 4)))
            items += 8
        return self.answer

    def _notice(self, ecx, edx, _esp):
        assert ecx == 0x11111111
        self.notices.append(self.text(edx))
        return 0

    # ---- entering the patched game code
    def run(self, start, stop, esp, **regs):
        self.writes.clear()
        self.mu.reg_write(self.x.UC_X86_REG_ESP, esp)
        for name, value in regs.items():
            self.mu.reg_write(getattr(self.x, f"UC_X86_REG_{name.upper()}"), value)
        self.mu.emu_start(start, stop, count=30_000_000)
        assert self.mu.reg_read(self.x.UC_X86_REG_EIP) == stop, hex(self.mu.reg_read(self.x.UC_X86_REG_EIP))
        for at, size in self.writes:        # our page, the 2026 table and the game's code are never written
            assert not (0x11000 <= at < 0x4E0000 or 0x1545000 <= at < 0x1546000 or 0x154D000 <= at < 0x154F000), hex(at)

    def popup(self, player, club, answer=-1, rows=3, selected=5):
        """0x2B85B9 to the game's test of the answer (0x2B85F5), with ``rows`` rows of the game's own."""
        frame = STACK - 0x1000
        self.mu.mem_write(frame, bytes(0xC0))
        label = STOP + 0x100
        self.mu.mem_write(label, "Native\0".encode("utf-16le"))
        for i in range(rows):
            self.word(frame + 0x5C + 8 * i, label)
            self.word(frame + 0x60 + 8 * i, i)
        self.word(frame + 0x24, rows)
        self.word(frame + 0x10, 0x11111111)
        self.word(frame + 0x14, club)
        self.word(0xACECD4, selected)
        self.word(0xACED60, 99)
        self.answer, self.rows = answer, None
        # the title between the two sites (0x2B85C5 to 0x2B85D8) is the game's own text work: skip it
        self.run(0x2B85B9, 0x2B85BF, frame, ebx=player, esi=0x11111111, edi=0x22222222, ebp=0x33333333)
        assert self.mu.reg_read(self.x.UC_X86_REG_EAX) == self.word(frame + 0x24)
        if self.word(frame + 0x24):
            self.run(0x2B85D9, 0x2B85F5, frame, ebx=player, esi=0x11111111, edi=0x22222222, ebp=0x33333333)
        for name, value in (("EBX", player), ("ESI", 0x11111111), ("EDI", 0x22222222), ("EBP", 0x33333333),
                            ("ESP", frame)):
            assert self.mu.reg_read(getattr(self.x, "UC_X86_REG_" + name)) == value, name
        return self.mu.reg_read(self.x.UC_X86_REG_EAX)

    def toggle(self, player, club):
        assert self.popup(player, club, answer=11) == 0xFFFFFFFF      # the game takes that as "nothing chosen"

    def _keeping(self, start, stop, **more):
        regs = dict(ebx=1, esi=2, edi=3, ebp=4, **more)
        self.run(start, stop, STACK - 0x100, **regs)
        for name, value in regs.items():
            assert self.mu.reg_read(getattr(self.x, f"UC_X86_REG_{name.upper()}")) == value, name

    def rollover(self):
        self._keeping(0x247CFD, 0x247B20, ecx=1)
        self.season(self.word(0xE576B8) + 1)

    def season_begins(self):
        self._keeping(0x2BF8B0, 0x2BF8B5)
        assert self.mu.reg_read(self.x.UC_X86_REG_EAX) == ROOT
        self.stage(REGULAR)

    def join(self, player, club, then=0x2BD266):
        """What every signing and trade does: the jersey routine, then the club's list."""
        self.word(STACK - 0x100, STOP)
        self.word(STACK - 0xFC, 1)
        self.run(0x2BD260, then, STACK - 0x100, ecx=player, edx=club)
        assert self.mu.reg_read(self.x.UC_X86_REG_ECX) == player and self.mu.reg_read(self.x.UC_X86_REG_EDX) == club
        self.set_roster(club, self.roster(club) + [player])

    def leave(self, player, club):
        self.set_roster(club, [p for p in self.roster(club) if p != player])


@unittest.skipUnless(HAVE_RETAIL and HAVE_UC, "retail XISO and unicorn required")
class MynflCaptainsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base, _ = cap.apply_xbe(hair.apply(_retail_xbe())[0])
        cls.base = base
        cls.xbe, cls.receipt = mynfl.apply(base)

    def league(self, **more):
        game = League(self.xbe, **more)
        game.users = {game.club(1)}
        return game

    # ---- installing
    def test_installs_once_and_refuses_foreign_bytes(self):
        self.assertEqual(mynfl.status(self.base), "retail")
        self.assertEqual(mynfl.status(self.xbe), "applied")
        self.assertEqual(mynfl.apply(self.xbe)[0], self.xbe)
        self.assertEqual(cap.status(self.xbe), "applied")
        image = XbeImage(self.xbe)
        for _name, va, before, after in mynfl.sites():
            self.assertEqual(image.read(va, len(after)), after)
            broken = bytearray(self.base)
            broken[XbeImage(self.base).offset(va, len(before))] ^= 1
            self.assertEqual(mynfl.status(bytes(broken)), "foreign")
        with self.assertRaises(ValueError):
            mynfl.apply(hair.apply(_retail_xbe())[0])          # no captain patches, no table to read

    def test_works_with_modern_jersey_numbers_in_either_order(self):
        first, _ = mynfl.apply(numbers.apply(self.base)[0])
        self.assertEqual((mynfl.status(first), numbers.status(first)), ("applied", "applied"))
        game = League(first)
        p = game.player(game.club(1), code=3)
        game.leave(p, game.club(1))
        game.join(p, game.club(2), then=space.MODERN_NUMBERS_VA)
        self.assertEqual(game.code(p), 12)

    def test_the_number_rules_go_on_and_come_off_a_disc_that_has_the_captains(self):
        later, receipt = numbers.apply(self.xbe)
        self.assertEqual((mynfl.status(later), numbers.status(later), cap.status(later)), ("applied",) * 3)
        self.assertEqual(numbers.apply(later)[0], later)
        off = numbers.remove(later)[0]
        self.assertEqual((mynfl.status(off), numbers.status(off)), ("applied", "retail"))
        self.assertEqual(numbers.remove(self.xbe)[0], self.xbe)
        self.assertEqual(numbers.apply(off)[0], later)
        self.assertEqual((receipt["before_sha256"], receipt["after_sha256"]),
                         tuple(hashlib.sha256(x).hexdigest() for x in (self.xbe, later)))
        for xbe, then in ((later, space.MODERN_NUMBERS_VA), (off, 0x2BD266)):       # and both still see a join
            game = League(xbe)
            p = game.player(game.club(1), code=3)
            game.leave(p, game.club(1))
            game.join(p, game.club(2), then=then)
            self.assertEqual(game.code(p), 12)

    def test_the_club_table_is_in_the_order_of_the_games_own_list(self):
        self.assertEqual(len(mynfl.CLUB_TARGETS), 32)
        self.assertEqual({c for c, n in mynfl.CLUB_TARGETS if not n}, {"CLE", "KC", "LV", "PIT", "SEA"})
        # what each club announced for 2026 (captains/CLUBS.md); the Rams really have eleven
        self.assertEqual({c: n for c, n in mynfl.CLUB_TARGETS if n > mynfl.LIMIT}, {"DEN": 9, "LAC": 10, "LAR": 11, "NO": 9})

    def test_no_club_starts_the_franchise_above_its_limit(self):
        limits = {c: max(n, mynfl.LIMIT) for c, n in mynfl.CLUB_TARGETS}
        have = collections.Counter(row["club"] for row in json.loads(cap.CAPTAINS_PATH.read_text())["captains"] if 1 <= row["code"] <= 5)
        self.assertEqual({c: n for c, n in have.items() if n > limits[c]}, {})
        self.assertEqual((have["DEN"], have["LAC"], have["LAR"]), (9, 10, 11))

    def test_a_club_with_more_captains_in_2026_can_replace_one(self):
        game = self.league()
        at = [c for c, _n in mynfl.CLUB_TARGETS].index("LAR")
        club = game.club(at)
        game.users = {club}
        men = [game.player(club, code=2) for _ in range(11)]
        new = game.player(club)
        game.toggle(new, club)
        self.assertEqual((game.code(new), game.notices[-1]),
                         (0, "You already have 11 captains, counting injured reserve. Remove one first."))
        game.toggle(men[0], club)
        game.toggle(new, club)
        self.assertEqual(game.code(new), 1)

    # ---- the popup
    def test_add_and_remove_rows_and_their_notices(self):
        game = self.league()
        club = game.club(1)
        p = game.player(club, first="Sam", last="Example")
        game.toggle(p, club)
        self.assertEqual(game.rows[-1], ("Add as captain", 11))
        self.assertEqual(game.rows[:-1], [("Native", 0), ("Native", 1), ("Native", 2)])
        self.assertEqual(game.code(p), 1)
        self.assertEqual(game.notices, ["Sam Example is now a captain. This is season 1 for him as a captain."])
        game.toggle(p, club)
        self.assertEqual(game.rows[-1], ("Remove as captain", 11))
        self.assertEqual(game.notices[-1], "Sam Example is no longer a captain.")
        self.assertFalse(1 <= game.code(p) <= 5)

    def test_the_games_own_rows_answer_as_before(self):
        game = self.league()
        p = game.player(game.club(1), code=2)
        for answer in (0, 7, 10, 0xFFFFFFFF):
            self.assertEqual(game.popup(p, game.club(1), answer=answer), answer)
        self.assertEqual((game.code(p), game.notices), (2, []))

    def test_no_row_for_other_clubs_free_agents_other_modes_or_an_empty_popup(self):
        game = self.league()
        mine, other = game.player(game.club(1)), game.player(game.club(2))
        game.popup(other, game.club(2))
        self.assertEqual(len(game.rows), 3)
        game.popup(other, game.club(1))                                     # not on this club's list
        self.assertEqual(len(game.rows), 3)
        game.popup(mine, game.club(1), selected=99)                         # the free agent list
        self.assertEqual(len(game.rows), 3)
        self.assertEqual(game.popup(mine, game.club(1), rows=0), 0)
        game.popup(mine, game.club(1), rows=11)                             # no room: the game's rows stay whole
        self.assertEqual(len(game.rows), 11)
        game.word(0xE576A0, 1)
        game.popup(mine, game.club(1))
        self.assertEqual(len(game.rows), 3)
        self.assertEqual((game.code(mine), game.code(other)), (0, 0))

    def test_eight_captains_at_most_with_injured_reserve(self):
        game = self.league()
        club = game.club(1)
        for _ in range(6):
            game.player(club, code=1)
        game.injured[club] = [game.player(code=4), game.player(code=0)]
        eighth, ninth = game.player(club), game.player(club, code=8)
        game.toggle(eighth, club)
        self.assertEqual(game.code(eighth), 1)
        game.toggle(ninth, club)
        self.assertEqual(game.code(ninth), 8)
        self.assertEqual(game.notices[-1],
                         "You already have 8 captains, counting injured reserve. Remove one first.")
        game.toggle(eighth, club)
        game.toggle(ninth, club)
        self.assertEqual(game.code(ninth), 4)

    def test_a_season_counts_once_however_often_he_is_named_in_it(self):
        for stage in (PRESEASON, REGULAR, PLAYOFFS, 3):
            for start, shown in ((0, 1), (15, 1), (6, 2), (7, 3), (8, 4), (9, 5), (1, 1), (4, 4), (5, 5), (12, 3)):
                game = self.league()
                club = game.club(1)
                game.stage(stage)
                p = game.player(club, code=start)
                if not 1 <= start <= 5:
                    game.toggle(p, club)
                for _ in range(4):
                    self.assertEqual(game.code(p), shown, (stage, start))
                    game.toggle(p, club)
                    self.assertFalse(1 <= game.code(p) <= 5)
                    game.toggle(p, club)
                self.assertEqual(game.code(p), shown, (stage, start))
                game.rollover()
                self.assertEqual(game.code(p), min(shown + 1, 5), (stage, start))

    def test_every_club_of_a_user_who_runs_all_32(self):
        game = self.league()
        game.users = {game.club(i) for i in range(32)}
        for i in range(32):
            p = game.player(game.club(i))
            game.toggle(p, game.club(i))
            self.assertEqual(game.code(p), 1, i)

    # ---- the 2026 table
    def table_man(self, status, seasons=None):
        import json
        rows = json.loads(cap.CAPTAINS_PATH.read_text(encoding="utf-8"))["captains"]
        return next(r for r in rows if r["status"] == status and (seasons is None or r["seasons"] == seasons))

    def test_table_captains_count_on_and_survive_a_new_name(self):
        game = self.league()
        club = game.club(1)
        row = self.table_man("captain", 3)
        man = dict(first=row["first"], last=row["last"], birth=int(row["birth"], 0))
        seen, unseen, namesake = game.player(club, **man), game.player(club, **man), \
            game.player(club, first=row["first"], last=row["last"], birth=0x1000)
        game.popup(seen, club)
        self.assertEqual(game.rows[-1][0], "Remove as captain")
        self.assertEqual(game.code(seen), 3)                    # written down, so a new name keeps it
        game.popup(namesake, club)
        self.assertEqual(game.rows[-1][0], "Add as captain")
        game.rollover()
        self.assertEqual([game.code(p) for p in (seen, unseen, namesake)], [4, 4, 0])
        former = self.table_man("former")
        p = game.player(club, first=former["first"], last=former["last"], birth=int(former["birth"], 0))
        game.toggle(p, club)
        self.assertEqual(game.code(p), min(former["seasons"] + 1, 5))

    # ---- season change
    def test_the_rollover_counts_each_case_once(self):
        game = self.league()
        cases = {}
        for code, after in ((1, 2), (4, 5), (5, 5), (6, 6), (9, 9), (10, 6), (12, 8), (14, 9), (15, 15), (0, 0)):
            cases[game.player(game.club(3), code=code)] = after
        for code, after in ((1, 6), (3, 8), (5, 9)):            # captains when released, still without a club
            cases[game.player(code=code)] = after
        reserve = game.player(code=2)
        game.injured[game.club(3)] = [reserve]
        cases[reserve] = 3
        game.rollover()
        for p, after in cases.items():
            self.assertEqual(game.code(p), after)

    def test_outside_a_franchise_nothing_changes(self):
        game = self.league()
        game.word(0xE576A0, 3)
        p = game.player(game.club(3), code=3)
        q = game.player(code=2)
        game.rollover()
        game.season_begins()
        game.join(q, game.club(4))
        self.assertEqual((game.code(p), game.code(q)), (3, 2))

    # ---- club changes
    def test_a_captain_who_changes_clubs_loses_the_patch_and_keeps_his_years(self):
        for stage, start, moved, over, named in ((REGULAR, 1, 10, 6, 2), (REGULAR, 3, 12, 8, 4), (PLAYOFFS, 5, 14, 9, 5),
                                                 (PRESEASON, 3, 7, 7, 3), (2, 1, 15, 15, 1), (2, 5, 9, 9, 5)):
            game = self.league()
            game.stage(stage)
            p = game.player(game.club(1), code=start)
            game.leave(p, game.club(1))
            game.join(p, game.club(2))
            self.assertEqual(game.code(p), moved, (stage, start))
            game.join(p, game.club(2))                          # already on the list: nothing more happens
            self.assertEqual(game.code(p), moved)
            game.rollover()
            self.assertEqual(game.code(p), over)
            game.users = {game.club(2)}
            game.toggle(p, game.club(2))
            self.assertEqual(game.code(p), named)

    def test_a_number_change_or_return_from_reserve_on_his_own_club_is_no_move(self):
        game = self.league()
        p = game.player(game.club(1), code=4)
        game.word(STACK - 0x100, STOP)
        game.run(0x2BD260, 0x2BD266, STACK - 0x100, ecx=p, edx=game.club(1))
        self.assertEqual(game.code(p), 4)

    def test_a_captain_released_before_the_season_does_not_get_it(self):
        game = self.league()
        game.stage(PRESEASON)
        p, q = game.player(code=3), game.player(code=1)
        game.season_begins()
        self.assertEqual((game.code(p), game.code(q)), (7, 15))

    # ---- the computer's choices
    def fill(self, game, i, captains=()):
        club, men = game.club(i), []
        plan = [QB] * 2 + [K] + [WR] * 5 + [CB] * 5 + [LB] * 6 + [C] * 2 + [T] * 4 + [DT] * 5
        for n, position in enumerate(plan):
            men.append(game.player(club, position=position, rating=70 + (n * 7 + i * 5) % 26, years=(n * 3 + i) % 12))
        for n, code in captains:
            game.mu.mem_write(men[n] + 0x0D, bytes([code << 4 | 7]))
        return men

    def captains_of(self, game, i):
        return [p for p in game.roster(game.club(i)) if 1 <= game.code(p) <= 5]

    def test_the_first_season_keeps_the_real_captains(self):
        game = self.league()
        game.stage(PRESEASON)
        self.fill(game, 0, ((3, 2), (9, 5)))
        self.fill(game, 2)
        game.season_begins()
        self.assertEqual((len(self.captains_of(game, 0)), len(self.captains_of(game, 2))), (2, 0))

    def test_computer_clubs_name_their_captains_and_the_users_club_is_left_alone(self):
        game = self.league()
        game.stage(PRESEASON)
        game.season(1)
        men = {i: self.fill(game, i) for i in range(32)}
        mine = game.roster(game.club(1))[7]
        game.mu.mem_write(mine + 0x0D, bytes([2 << 4 | 7]))
        game.season_begins()
        for i, (name, target) in enumerate(mynfl.CLUB_TARGETS):
            chosen = self.captains_of(game, i)
            if i == 1:
                self.assertEqual(chosen, [mine])
                continue
            self.assertEqual(len(chosen), target, name)
            if target:
                positions = {game.mu.mem_read(p + 0x35, 1)[0] for p in chosen}
                self.assertTrue(positions & {QB, WR, C, T} and positions & {CB, LB, DT}, name)
                self.assertTrue(all(game.code(p) == 1 for p in chosen))
                self.assertTrue(all(game.mu.mem_read(p + 0x25, 1)[0] for p in chosen), "a rookie was named")
        self.assertEqual(len(men), 32)

    def test_a_drafted_rookie_is_no_captain_in_his_first_season(self):
        """The game gives a draft class its first year before the draft, so a rookie has 1 there, not 0."""
        for years, named in ((0, False), (1, False), (2, True)):
            game = self.league()
            game.stage(PRESEASON)
            game.season(1)
            man = self.fill(game, 11)[9]                        # Dallas, four captains
            game.ratings[man] = 110                             # ahead of everybody without the penalty
            game.mu.mem_write(man + 0x25, bytes([years]))
            game.season_begins()
            self.assertEqual(man in self.captains_of(game, 11), named, years)

    def test_a_user_without_any_captain_gets_some_unless_his_club_names_them_weekly(self):
        game = self.league()
        game.stage(PRESEASON)
        game.season(2)
        game.users = {game.club(1), game.club(5)}
        self.fill(game, 1), self.fill(game, 5)
        game.season_begins()
        self.assertEqual((len(self.captains_of(game, 1)), len(self.captains_of(game, 5))), (5, 0))
        p = game.roster(game.club(5))[4]
        game.toggle(p, game.club(5))                            # he may still name one himself
        self.assertEqual(game.code(p), 1)
        game.rollover()
        game.stage(PRESEASON)
        game.season_begins()
        self.assertEqual(self.captains_of(game, 5), [p])
        self.assertEqual(game.code(p), 2)

    def test_captains_mostly_stay_and_reach_the_gold_c(self):
        game = self.league()
        game.stage(PRESEASON)
        game.season(1)
        best = self.fill(game, 0, ((0, 4), (8, 1)))[0]
        game.ratings[best] = 95                                 # the starting quarterback
        game.season_begins()
        before = set(self.captains_of(game, 0))
        kept = []
        for _ in range(4):
            game.rollover()
            game.stage(PRESEASON)
            game.season_begins()
            now = set(self.captains_of(game, 0))
            self.assertEqual(len(now), 8)
            kept.append(len(now & before))
            before = now
        self.assertGreaterEqual(min(kept), 5)
        self.assertEqual(game.code(best), 5)

    def test_a_captain_not_chosen_again_keeps_his_finished_seasons(self):
        game = self.league()
        game.stage(PRESEASON)
        game.season(3)
        men = self.fill(game, 11, ((7, 3),))                    # Dallas, four captains
        game.ratings[men[7]] = 1
        game.season_begins()
        self.assertEqual(game.code(men[7]), 7)

    def test_captains_on_injured_reserve_fill_a_place(self):
        game = self.league()
        game.stage(PRESEASON)
        game.season(1)
        self.fill(game, 11)
        hurt = game.player(code=3)
        game.injured[game.club(11)] = [hurt]
        game.season_begins()
        self.assertEqual((len(self.captains_of(game, 11)), game.code(hurt)), (3, 3))


if __name__ == "__main__":
    unittest.main()
