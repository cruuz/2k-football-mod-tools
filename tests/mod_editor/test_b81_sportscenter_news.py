"""b81 sportscenter: SportsCenter news for the mod's injuries (nfl2k5_sim_rb_injuries news row, nfl2k5_sportscenter_news).

Owner: static recognition, states and idempotence on real executables (retail, the released v0.8 and v0.9, and the
beta 81 standard candidate), the page and the sites.

Franchise image (Unicorn): a kept stage-8 franchise image (week-10 kickoff, 2026) on the executable it was made with,
then the same image with this branch's owners applied to that executable (the owners' bytes written over the image's
copy of the original executable). The game's own weekly tick 0x133C50 and the injury segment's begin 0x21E2E0 run
natively; the test reads the news ledger at 0xE3F070 and the segment's lists.
  * the halfback roll posts one kind-10 row per halfback it hurts, with his club (fails before: no row at all);
  * the Injured Reserve page holds only season-ending placements (the game's own duration class 0x21DA50 >= 2), and
    every other injured man is listed with his own club (fails before: every placement of the week on the IR page,
    an IR player off his club filed under the last club walked).
Loader (Unicorn): the front-office loader's span at 0x2D0EE3 restores both saved window starts (fails before: they
stay where they were, 0 after a cold load).

Fixtures come only from the environment (copyrighted game data, never in the repository):
  NFL2K5_RETAIL_XBE                 the retail default.xbe
  NFL2K5_B81_SC_XBE                 the beta 81 standard candidate p2-candidate-9edd1353.xbe
  NFL2K5_B81_SC_IMAGE               its kept image no-qb-2505-2026-w10-kickoff.b81mem.gz
  NFL2K5_V08_XBE, NFL2K5_V09_RELEASED_XBE   the released v0.8 and v0.9 executables (previous revisions)
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import struct
import unittest

from mod_editor.core import nfl2k5_sim_rb_injuries as rb
from mod_editor.core import nfl2k5_sportscenter_news as sc
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

CANDIDATE_SHA = "9edd1353bedfbca6b4ce35faa2acc3cb68b8a74521d3313e3b1873e6b12c7c3d"
IMAGE_SHA = "1f725ff50fe01e920bd5043892b597901c8ce0665de8f56ab839522d1bef1b4e"
LEDGER, CURSOR, THIS_WINDOW, LAST_WINDOW = 0xE3F070, 0xE3F06C, 0xE3F064, 0xE3F068
LEAGUE_TYPE = 0xE576A0     # read by 0xC4B80: 2 = franchise
IR_PAGE, MAJOR, NFC, AFC, NFL = 0xC13C90, 0xC13CCC, 0xC13CD8, 0xC13D14, 0xC13D50


def _fixture(name, digest=None):
    value = os.environ.get(name, "")
    path = Path(value) if value else None
    if path is None or not path.is_file():
        raise unittest.SkipTest(f"{name} is not set to an existing file")
    data = path.read_bytes()
    if digest is not None and hashlib.sha256(data).hexdigest() != digest:
        raise unittest.SkipTest(f"{name} is not the pinned file")
    return path, data


def _have_unicorn():
    try:
        import unicorn  # noqa: F401
    except ImportError:
        return False
    return True


def _section_diffs(original: bytes, new: bytes):
    """(va, bytes) runs where the executable ``new`` differs from ``original`` (grown sections: their new tails)."""
    a, b = XbeImage(original), XbeImage(new)
    out = []
    for s in b.sections:
        if not s.raw_size:
            continue
        nb = b.read(s.start, s.raw_size)
        old = next((t for t in a.sections if t.start == s.start), None)
        if old is None:
            out.append((s.start, nb))
            continue
        ob = a.read(s.start, min(old.raw_size, s.raw_size))
        if len(ob) < len(nb):
            out.append((s.start + len(ob), nb[len(ob):]))
            nb = nb[:len(ob)]
        i = 0
        while i < len(nb):
            if nb[i] == ob[i]:
                i += 1
                continue
            j = i
            while j < len(nb) and nb[j] != ob[j]:
                j += 1
            out.append((s.start + i, nb[i:j]))
            i = j
    return out


class _Franchise:
    """The kept image on ``xbe``: the image's RAM, then ``xbe``'s own changes over the image's copy of the original."""

    def __init__(self, xbe: bytes, original: bytes, regions):
        from tests.nfl2k5_supersim_draft_fixture import Machine
        self.m = m = Machine(xbe, trace_writes=False)
        for lo, data in regions:
            if lo < 0x3000000:
                m.uc.mem_write(lo, data)
        for va, blob in _section_diffs(original, xbe):
            m.uc.mem_write(va, blob)
        m.uc.ctl_flush_tb()

    def u8(self, at):
        return self.m.uc.mem_read(at, 1)[0]

    def get(self, at):
        return self.m.get(at)

    def clubs(self):
        count = self.m.call(0xC6430)
        return [self.m.call(0xC4C50, ecx=i) for i in range(min(count, 32))]

    def roster(self, club):
        return [self.get(club + 4 * k) for k in range(self.u8(club + 0x11C))]

    def health(self, player):
        return self.get(player + 0x20), self.get(player + 0x24)

    def rows(self, start, end):
        out = []
        i = start
        while i != end:
            at = LEDGER + 12 * i
            out.append((self.get(at) & 31, self.get(at + 4), self.get(at + 8)))
            i = (i + 1) % 600
        return out

    def raw_rows(self, start, end):
        """(dword0, player, club) per row: dword0 = kind | a16 << 5 | (b10 & 0x3FF) << 21 | last << 31 (0x2BFDF0)."""
        out = []
        i = start
        while i != end:
            at = LEDGER + 12 * i
            out.append((self.get(at), self.get(at + 4), self.get(at + 8)))
            i = (i + 1) % 600
        return out

    def entries(self, base, count):
        return [(self.get(base + 12 * k), self.get(base + 12 * k + 4)) for k in range(count) if self.get(base + 12 * k)]

    def duration_class(self, player):
        return self.m.call(0x21DA50, args=(player,), budget=2_000_000)


@unittest.skipUnless(_have_unicorn(), "unicorn is not installed")
class FranchiseImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tools import franchise_invariants as fi
        _path, cls.original = _fixture("NFL2K5_B81_SC_XBE", CANDIDATE_SHA)
        image, _ = _fixture("NFL2K5_B81_SC_IMAGE", IMAGE_SHA)
        cls.regions = fi.load_memory(image).regions
        cls.patched = sc.apply(rb.apply(cls.original)[0])[0]

    def _tick(self, xbe, league_type=None):
        f = _Franchise(xbe, self.original, self.regions)
        if league_type is not None:
            f.m.uc.mem_write(LEAGUE_TYPE, struct.pack("<I", league_type))
        backs = {}
        for club in f.clubs():
            for p in f.roster(club):
                if f.u8(p + 0x35) == 7:
                    backs[p] = (club, f.health(p))
        start = f.get(CURSOR)
        f.m.call(0x133C50, budget=50_000_000)
        rolled = {p: club for p, (club, (w20, w24)) in backs.items()
                  if not w20 & 0xBFC00000 and not w24 & 0x70000000
                  and f.get(p + 0x20) >> 31 and (f.get(p + 0x24) >> 28) & 7 == 4}
        self.last_raw = f.raw_rows(start, f.get(CURSOR))
        return f, rolled, f.rows(start, f.get(CURSOR))

    def test_the_halfback_roll_posts_one_injury_row_per_back_it_hurts(self):
        self.assertEqual(rb.status(self.original), "previous")      # the beta-80 / v0.9 cave, no news row
        _f, rolled, rows = self._tick(self.patched)
        self.assertTrue(rolled, "the kept image's next tick rolls no halfback (the image changed?)")
        self.assertEqual(sorted((p, c) for k, p, c in rows if k == 10), sorted(rolled.items()))
        self.assertEqual([k for k, _p, _c in rows], [10] * len(rolled))

    def test_the_news_row_fields_are_the_merge_poster_s(self):
        """0x247160's row, as the end-of-game merge posts it: kind 10, a16 = min((w >> 10) & 7, w >> 13) of the player's
        word +0x28, b10 = 0, last = 1, the club the roll walked."""
        f, rolled, _rows = self._tick(self.patched)
        self.assertTrue(rolled)
        self.assertEqual(len(self.last_raw), len(rolled))
        for dword0, player, club in self.last_raw:
            word = f.get(player + 0x28) & 0xFFFF
            self.assertEqual(dword0 & 31, 10)
            self.assertEqual((dword0 >> 5) & 0xFFFF, min((word >> 10) & 7, word >> 13), f"{player:#x}: a16")
            self.assertEqual((dword0 >> 21) & 0x3FF, 0)
            self.assertEqual(dword0 >> 31, 1)
            self.assertEqual(club, rolled[player])

    def test_outside_franchise_mode_the_roll_posts_no_row(self):
        """The stub posts only when 0xC4B80 (the league type [0xE576A0]) reads 2, franchise: the tick also runs in other
        modes (the retail tick tests 2 itself at 0x133C8C)."""
        f = _Franchise(self.patched, self.original, self.regions)
        self.assertEqual(f.get(LEAGUE_TYPE), 2)
        for league_type in (0, 1):
            with self.subTest(league_type=league_type):
                _f, rolled, rows = self._tick(self.patched, league_type=league_type)
                self.assertTrue(rolled, "the roll itself runs outside franchise mode too")
                self.assertEqual([r for r in rows if r[0] == 10], [])

    def test_a_return_in_the_super_bowl_week_is_not_season_ending(self):
        """Review N3: FUN_0021da50 (the class R2a reads) calls a player back after the Super Bowl from the return week
        weeks played + weeks out >= 22 (17 + 5). With 18 weeks the Super Bowl is week 22, so a return then read "out for
        the season" (class 3). nfl2k5_season_length.repair_injury_season_end moves the boundary to 23 (class 1 then)."""
        from mod_editor.core import nfl2k5_season_length as season
        repaired, receipt = season.repair_injury_season_end(self.patched)
        self.assertEqual((receipt["before"], receipt["return_week"], receipt["already_applied"]), (22, 23, False))
        for xbe, at_22 in ((self.patched, 3), (repaired, 1)):
            f = _Franchise(xbe, self.original, self.regions)
            played = f.m.call(0x15E8D0)
            player = next(p for club in f.clubs() for p in f.roster(club)
                          if not f.get(p + 0x20) & 0xBFC00000 and not f.get(p + 0x24) & 0x70000000)
            for back, expected in ((21, 1), (22, at_22), (23, 3)):
                with self.subTest(boundary=22 if xbe is self.patched else 23, return_week=back):
                    word = (f.get(player + 0x20) & ~0x3FC00000) | 0x80000000 | ((back - played) << 22)
                    f.m.uc.mem_write(player + 0x20, struct.pack("<I", word))
                    self.assertEqual(f.duration_class(player), expected)

    def test_a_preseason_injury_counts_the_four_preseason_weeks(self):
        """Review N8: in the Preseason stage (7) FUN_0021da50 turns preseason weeks played into regular-season weeks
        with lea edi,[eax+esi-5] (retail's 5 preseason weeks). The 2026 preseason is 4 weeks (stage table 0x5151B4),
        so a back hurt for 18 weeks after the last preseason week misses all 18 regular weeks: "rest of the regular
        season" (class 1). With -5 he read 1 week short (class 0)."""
        from mod_editor.core import nfl2k5_season_length as season
        repaired, receipt = season.repair_injury_season_end(self.patched)
        self.assertEqual((receipt["preseason_weeks"], receipt["preseason_before"]), (4, -5))
        for xbe, expected in ((self.patched, 0), (repaired, 1)):
            with self.subTest(offset=-5 if xbe is self.patched else -4):
                f = _Franchise(xbe, self.original, self.regions)
                f.m.uc.mem_write(0xE576A4, struct.pack("<I", 7))           # the Preseason stage
                f.m.uc.mem_write(0xE576B0, struct.pack("<I", 4))           # its row bound (stage table row 7 +4)
                self.assertEqual(f.m.call(0x15E8D0), 4)                     # all four preseason weeks played
                player = next(p for club in f.clubs() for p in f.roster(club)
                              if not f.get(p + 0x20) & 0xBFC00000 and not f.get(p + 0x24) & 0x70000000)
                word = (f.get(player + 0x20) & ~0x3FC00000) | 0x80000000 | (18 << 22)
                f.m.uc.mem_write(player + 0x20, struct.pack("<I", word))
                self.assertEqual(f.duration_class(player), expected)

    def test_before_the_news_row_the_roll_posted_nothing(self):
        _f, rolled, rows = self._tick(self.original)
        self.assertTrue(rolled)
        self.assertEqual(rows, [])                                  # what SportsCenter never saw

    def _segment(self, xbe):
        f = _Franchise(xbe, self.original, self.regions)
        f.m.call(0x21E2E0, ecx=0, budget=200_000_000)
        return f

    def test_the_ir_page_keeps_only_season_ending_placements_and_everyone_else_is_listed_with_his_club(self):
        f = self._segment(self.patched)
        page = f.entries(IR_PAGE, 5)
        for player, _club in page:
            self.assertGreaterEqual(f.duration_class(player), 2, "a short IR stint on the season-ending page")
        on_roster = {p: club for club in f.clubs() for p in f.roster(club)}
        rows = {p: c for k, p, c in f.rows(f.get(LAST_WINDOW), f.get(CURSOR)) if k == 10}
        listed = f.entries(MAJOR, 1) + f.entries(NFC, 5) + f.entries(AFC, 5) + f.entries(NFL, 5)
        self.assertTrue(listed)
        for player, club in listed:
            self.assertNotIn(player, [p for p, _c in page])
            self.assertEqual(club, on_roster.get(player, rows.get(player)), f"{player:#x} under the wrong club")
        # this window's short-stint placements (off their clubs, on modern IR) are now on the lists
        placed = {p: c for k, p, c in f.rows(f.get(THIS_WINDOW), f.get(CURSOR)) if k == 12}
        short = [p for p in placed if p in rows and f.duration_class(p) < 2]
        self.assertTrue(short, "the kept image has no short-stint placement this window")
        names = {p for p, _c in listed}
        self.assertTrue(set(short) & names)

    def test_before_the_fix_short_stints_were_on_the_season_ending_page(self):
        f = self._segment(self.original)
        page = f.entries(IR_PAGE, 5)
        self.assertTrue(any(f.duration_class(p) < 2 for p, _c in page))

    def _wstr(self, f, va):
        raw = bytes(f.m.uc.mem_read(va, 128))
        out = []
        for i in range(0, len(raw), 2):
            ch = struct.unpack_from("<H", raw, i)[0]
            if ch == 0:
                break
            out.append(chr(ch))
        return "".join(out)

    def _row_text(self, f, entry_va):
        buf = f.m.ARENA + 0x5000
        f.m.uc.mem_write(buf, bytes(128))
        f.m.call(0x21DC80, ecx=entry_va, edx=buf, budget=5_000_000)
        return self._wstr(f, buf)

    def _major_card_texts(self, f, entry_va):
        f.m.call(0x21DD10, edi=entry_va, args=(0xE87734,), budget=5_000_000)
        return self._wstr(f, 0xC13F40), self._wstr(f, 0xC13EC0), self._wstr(f, 0xC13FC0)

    def _list_card_texts(self, f, list_va):
        f.m.call(0x21DF40, edi=list_va, eax=5, args=(0xE8776C,), budget=5_000_000)
        return self._wstr(f, 0xC14204), self._wstr(f, 0xC14284)

    def test_sn2_halfback_roll_assigns_real_diagnosis_table_entries(self):
        """SN2: every halfback hurt by the weekly roll gets a real diagnosis table entry matching his length
        (2-3 weeks vs 4-5 weeks), never (0,0) / 'injury' / 'Illness', preserving upper bits of +0x28."""
        f = _Franchise(self.patched, self.original, self.regions)
        # Snapshot upper 6 bits (0xFC00) of +0x28 for all healthy HBs before the tick
        upper_before = {}
        for club in f.clubs():
            for p in f.roster(club):
                if f.u8(p + 0x35) == 7 and not (f.get(p + 0x20) & 0xBFC00000):
                    upper_before[p] = f.get(p + 0x28) & 0xFC00
        f.m.call(0x133C50, budget=50_000_000)
        rolled = [p for p in upper_before
                  if (f.get(p + 0x20) >> 31) and ((f.get(p + 0x24) >> 28) & 7) == 4]
        self.assertTrue(rolled, "no halfback rolled on the kept image")
        short_diags = {0x1D2, 0x252, 0x148, 0x0C2}
        long_diags = {0x191, 0x193, 0x2E5, 0x2F5}
        for p in rolled:
            weeks = (f.get(p + 0x20) >> 22) & 0xFF
            w28 = f.get(p + 0x28) & 0xFFFF
            diag = w28 & 0x3FF
            self.assertNotEqual(diag, 0, f"{p:#x}: diagnosis word is still (0,0)")
            self.assertEqual(w28 & 0xFC00, upper_before[p], f"{p:#x}: upper +0x28 bits corrupted")
            expected_set = long_diags if weeks >= 4 else short_diags
            self.assertIn(diag, expected_set, f"{p:#x}: weeks={weeks} diag={diag:#x} not in expected bucket")
            # Real game lookup & card rendering: never 'injury' / 'Illness'
            entry_va = f.m.ARENA + 0x6000
            f.m.uc.mem_write(entry_va, struct.pack("<III", p, 0, 0x42C80000))
            diag_name, part_line, _dur = self._major_card_texts(f, entry_va)
            self.assertNotEqual(diag_name.lower(), "injury")
            self.assertNotIn("Illness", part_line)
            self.assertEqual(f.m.call(0x13E190, ecx=p, budget=2_000_000), 4)
            self.assertEqual(f.m.call(0x13E3A0, ecx=p, budget=2_000_000), 0)

    def _ir_store_entries(self, f, store_va):
        """Return [(club_idx, slot, player, base, flags, returns), ...] from the IR store."""
        out = []
        for c in range(32):
            cb = store_va + 0x40 + c * 0xA4
            n = f.u8(cb)
            ret = f.u8(cb + 1)
            for i in range(min(n, 20)):
                eb = cb + 4 + i * 8
                p = f.get(eb)
                base = struct.unpack("<h", bytes(f.m.uc.mem_read(eb + 4, 2)))[0]
                flags = f.u8(eb + 6)
                out.append((c, i, p, base, flags, ret))
        return out

    def _played_games(self, f, club_idx):
        if f.m.call(0xC4BB0, budget=500_000) < 8:
            return 0
        n = 0
        grid = bytes(f.m.uc.mem_read(0xE57C40, 374 * 8))
        for i in range(374):
            off = i * 8
            if grid[off] == 3 and (grid[off + 1] == club_idx or grid[off + 2] == club_idx):
                n += 1
        return n

    def test_sn5_modern_ir_no_returns_left_is_season_ending_and_on_ir_page(self):
        """SN5a: a modern-IR player with a short weeks-out count whose club has 0 returns left (returns >= 8) OR
        whose IR entry has F_SEASON set stays out all season: duration class 3, on the IR page, off regular lists,
        row 'season', cards 'Out for Season', Wingo var 50 == 1."""
        from mod_editor.core import nfl2k5_injured_reserve as ir
        store_va = ir.store_va(self.patched)
        self.assertIsNotNone(store_va)
        for mode in ("returns_exhausted", "f_season"):
            with self.subTest(mode=mode):
                f = _Franchise(self.patched, self.original, self.regions)
                # Find a short-stint kind-12 placement in THIS_WINDOW whose player is in the IR store
                placed = [p for k, p, _c in f.rows(f.get(THIS_WINDOW), f.get(CURSOR)) if k == 12]
                by_p = {p: (c, i, base, flags, ret) for c, i, p, base, flags, ret in self._ir_store_entries(f, store_va)}
                target = next((p for p in placed if p in by_p
                               and ((f.get(p + 0x20) >> 22) & 0xFF) <= 6
                               and ((f.get(p + 0x24) >> 28) & 7) == 4), None)
                self.assertIsNotNone(target, "no short-stint Out IR placement found in THIS_WINDOW")
                c, i, _base, _flags, _ret = by_p[target]
                cb = store_va + 0x40 + c * 0xA4
                eb = cb + 4 + i * 8
                # Give him a clearly short 4-week injury so retail 0x21DA50 returns 0
                w20 = (f.get(target + 0x20) & ~0x3FC00000) | 0x80000000 | (4 << 22)
                f.m.uc.mem_write(target + 0x20, struct.pack("<I", w20))
                if mode == "returns_exhausted":
                    f.m.uc.mem_write(cb + 1, bytes([8]))    # club used all 8 returns
                    f.m.uc.mem_write(eb + 6, bytes([0]))    # F_SEASON not even set yet
                else:
                    f.m.uc.mem_write(cb + 1, bytes([5]))    # returns < 8
                    f.m.uc.mem_write(eb + 6, bytes([1]))    # F_SEASON set
                # Duration class must be 3 (Out for Season)
                self.assertEqual(f.duration_class(target), 3)
                # Run injury segment begin: must land on IR page and NOT on AFC/NFC/NFL/Major lists
                f.m.call(0x21E2E0, ecx=0, budget=200_000_000)
                ir_players = [p for p, _club in f.entries(IR_PAGE, 5)]
                self.assertIn(target, ir_players, f"{mode}: player missing from IR page")
                listed = [p for p, _c in f.entries(MAJOR, 1) + f.entries(NFC, 5) + f.entries(AFC, 5) + f.entries(NFL, 5)]
                self.assertNotIn(target, listed, f"{mode}: player still on regular injury lists")
                # Rendered text on row, single/major card, list card, and Wingo var 50
                entry_va = f.m.ARENA + 0x6000
                f.m.uc.mem_write(entry_va, struct.pack("<III", target, 0, 0x42C80000))
                self.assertEqual(self._row_text(f, entry_va), "season")
                self.assertEqual(self._major_card_texts(f, entry_va)[2], "Out for Season")
                self.assertEqual(self._list_card_texts(f, entry_va)[1], "Out for Season")
                # Featured player on IR page (page 4 = IR_PAGE) -> Wingo var 50 (out for season) == 1
                f.m.uc.mem_write(IR_PAGE, struct.pack("<III", target, 0, 0x42C80000))
                f.m.put(0xC13DA4, 4)
                f.m.put(0xC13DA8, 0)
                self.assertEqual(f.m.call(0x21ED20, budget=2_000_000), 1)

    def test_sn5_modern_ir_four_game_minimum_floors_displayed_weeks_and_class(self):
        """SN5b: a player on modern IR with fewer than 4 weeks out must reflect the 4-game IR minimum
        (4 - games_missed) in row text, cards ('Out 4 weeks', never 'Out 1 week' or 'Out 4 week'), Wingo var 49,
        and duration class (including Week 16 + 4 >= 18 -> class 1); rollover CARRY (-100) and non-IR players stay raw."""
        from mod_editor.core import nfl2k5_injured_reserve as ir
        store_va = ir.store_va(self.patched)
        self.assertIsNotNone(store_va)
        f = _Franchise(self.patched, self.original, self.regions)
        entries = self._ir_store_entries(f, store_va)
        self.assertTrue(entries, "no players in IR store")
        c, i, player, _base, _flags, _ret = entries[0]
        cb = store_va + 0x40 + c * 0xA4
        eb = cb + 4 + i * 8
        now = self._played_games(f, c)
        f.m.uc.mem_write(cb + 1, bytes([2]))  # returns < 8
        f.m.uc.mem_write(eb + 6, bytes([0]))  # F_SEASON clear
        entry_va = f.m.ARENA + 0x6000
        f.m.uc.mem_write(entry_va, struct.pack("<III", player, 0, 0x42C80000))
        f.m.uc.mem_write(NFC, struct.pack("<III", player, 0, 0x42C80000))
        f.m.put(0xC13DA4, 3)  # NFC page
        f.m.put(0xC13DA8, 0)

        cases = [
            # (raw_weeks, base, exp_row, exp_card, exp_voice)
            (2, now, "4", "Out 4 weeks", 4),         # just placed with 2w -> 4-game min
            (1, now, "4", "Out 4 weeks", 4),         # just placed with 1w -> plural 'Out 4 weeks', not 'Out 4 week'
            (1, now - 1, "3", "Out 3 weeks", 3),     # 1 game served -> 3 games remaining
            (5, now, "5", "Out 5 weeks", 5),         # >4w injury stays 5w
            (2, -100, "2", "Out 2 weeks", 2),        # CARRY rollover -> eligible at once, stays raw 2w
        ]
        for raw_w, base, exp_row, exp_card, exp_voice in cases:
            with self.subTest(raw_w=raw_w, base=base):
                w20 = (f.get(player + 0x20) & ~0x3FC00000) | 0x80000000 | (raw_w << 22)
                f.m.uc.mem_write(player + 0x20, struct.pack("<I", w20))
                f.m.uc.mem_write(eb + 4, struct.pack("<h", base))
                self.assertEqual(self._row_text(f, entry_va), exp_row)
                self.assertEqual(self._major_card_texts(f, entry_va)[2], exp_card)
                self.assertEqual(self._list_card_texts(f, entry_va)[1], exp_card)
                self.assertEqual(f.m.call(0x21ECF0, budget=2_000_000), exp_voice)

        # Non-IR player with 2 weeks out stays raw 'Out 2 weeks' / '2'
        non_ir = next(p for club in f.clubs() for p in f.roster(club)
                      if not (f.get(p + 0x20) & 0xBFC00000))
        w20 = (f.get(non_ir + 0x20) & ~0x3FC00000) | 0x80000000 | (2 << 22)
        f.m.uc.mem_write(non_ir + 0x20, struct.pack("<I", w20))
        f.m.uc.mem_write(entry_va, struct.pack("<III", non_ir, 0, 0x42C80000))
        f.m.uc.mem_write(NFC, struct.pack("<III", non_ir, 0, 0x42C80000))
        self.assertEqual(self._row_text(f, entry_va), "2")
        self.assertEqual(self._major_card_texts(f, entry_va)[2], "Out 2 weeks")
        self.assertEqual(f.m.call(0x21ECF0, budget=2_000_000), 2)

        # Week 15 of 18 (15 weeks played): raw 2w gives 15 + 2 = 17 < 18 (class 0 'Out 2 weeks'), while 4-game IR
        # minimum gives 15 + 4 = 19 >= 18 => class 1 ("Out for Reg. Season")
        from mod_editor.core import nfl2k5_season_length as season
        repaired_xbe, _ = season.repair_injury_season_end(self.patched)
        f15 = _Franchise(repaired_xbe, self.original, self.regions)
        # Stub 0x15E8D0 (weeks played) to return 15
        f15.m.uc.mem_protect(0x15E000, 0x1000, f15.m.u.UC_PROT_READ | f15.m.u.UC_PROT_WRITE | f15.m.u.UC_PROT_EXEC)
        f15.m.uc.mem_write(0x15E8D0, b"\xb8\x0f\x00\x00\x00\xc3")
        f15.m.uc.ctl_flush_tb()
        w20 = (f15.get(player + 0x20) & ~0x3FC00000) | 0x80000000 | (2 << 22)
        f15.m.uc.mem_write(player + 0x20, struct.pack("<I", w20))
        f15.m.uc.mem_write(eb + 4, struct.pack("<h", now))
        f15.m.uc.mem_write(cb + 1, bytes([2]))
        f15.m.uc.mem_write(eb + 6, bytes([0]))
        self.assertEqual(f15.duration_class(player), 1)
        f15.m.uc.mem_write(entry_va, struct.pack("<III", player, 0, 0x42C80000))
        self.assertEqual(self._major_card_texts(f15, entry_va)[2], "Out for Reg. Season")

        # Console stack (0xD00xxxxx, negative signed 32-bit) test: duration_class must work identically
        from unicorn.x86_const import UC_X86_REG_EAX
        w20 = (f.get(player + 0x20) & ~0x3FC00000) | 0x80000000 | (2 << 22)
        f.m.uc.mem_write(player + 0x20, struct.pack("<I", w20))
        f.m.uc.mem_write(eb + 4, struct.pack("<h", now))
        f.m.uc.mem_write(cb + 1, bytes([8]))  # returns exhausted
        hi_stack = 0xD0080000
        f.m.uc.mem_map(hi_stack, 0x4000)
        sp = hi_stack + 0x3F00
        f.m.uc.mem_write(sp, struct.pack("<II", f.m.STOP, player))
        f.m.reg("ESP", sp)
        f.m.uc.emu_start(0x21DA50, f.m.STOP, count=2_000_000)
        self.assertEqual(f.m.uc.reg_read(UC_X86_REG_EAX), 3)


@unittest.skipUnless(_have_unicorn(), "unicorn is not installed")
class LoaderTests(unittest.TestCase):
    """The loader span 0x2D0EE3..0x2D0EEE alone, on a front-office block in the fixture arena."""

    @classmethod
    def setUpClass(cls):
        _path, cls.original = _fixture("NFL2K5_B81_SC_XBE", CANDIDATE_SHA)
        cls.patched = sc.apply(cls.original)[0]

    def _load(self, xbe, saved):
        from tests.nfl2k5_supersim_draft_fixture import Machine
        m = Machine(xbe, trace_writes=False)
        block = m.ARENA + 0x1000
        m.uc.mem_write(block + 0x3324, struct.pack("<III", *saved))
        for at in (THIS_WINDOW, LAST_WINDOW, CURSOR):
            m.put(at, 0)
        m.reg("EBP", block)
        m.reg("ESP", m.STACK)
        m.uc.emu_start(0x2D0EE3, 0x2D0EEE, count=10_000)
        return m.get(THIS_WINDOW), m.get(LAST_WINDOW), m.get(CURSOR)

    def test_both_window_starts_come_back_from_the_save(self):
        self.assertEqual(self._load(self.patched, (367, 332, 408)), (367, 332, 408))
        self.assertEqual(self._load(self.patched, (590, 20, 31)), (590, 20, 31))   # across the wrap

    def test_a_value_that_is_no_ring_slot_keeps_retail_behaviour(self):
        self.assertEqual(self._load(self.patched, (600, 332, 408)), (0, 0, 408))
        self.assertEqual(self._load(self.patched, (367, 0xFFFFFFFF, 408)), (0, 0, 408))

    def test_before_the_fix_only_the_cursor_came_back(self):
        self.assertEqual(self._load(self.original, (367, 332, 408)), (0, 0, 408))


@unittest.skipUnless(_have_unicorn(), "unicorn is not installed")
class TradeSegmentAndLedgerTests(unittest.TestCase):
    """b81 stream-sc: SportsCenter trade segment (0x21B1F0 / 0x21B5F0 -> 0x6C0B0) and ledger iterator wrap (0x2BFED0 /
    0x2BFF40). Fails on 9ae8a19c9 (SCNEWS2), passes on SCNEWS3."""

    @classmethod
    def setUpClass(cls):
        from tools import franchise_invariants as fi
        _path, cls.original = _fixture("NFL2K5_B81_SC_XBE", CANDIDATE_SHA)
        image, _ = _fixture("NFL2K5_B81_SC_IMAGE", IMAGE_SHA)
        cls.regions = fi.load_memory(image).regions
        cls.patched = sc.apply(rb.apply(cls.original)[0])[0]

    def _machine(self, xbe):
        f = _Franchise(xbe, self.original, self.regions)
        # 0x21B1F0 touches 0x02F00000 in director event dispatch if not mapped
        try:
            f.m.uc.mem_map(0x02F00000, 0x10000)
        except Exception:
            pass
        return f

    def _write_rows(self, f, start, rows, *, last_window=None):
        """Write (d0, player, team) rows starting at ring slot ``start`` and set THIS_WINDOW / LAST_WINDOW / CURSOR."""
        n = len(rows)
        for off, (d0, player, team) in enumerate(rows):
            slot = (start + off) % 600
            f.m.uc.mem_write(LEDGER + 12 * slot, struct.pack("<III", d0, player, team))
        end = (start + n) % 600
        f.m.put(THIS_WINDOW, start)
        f.m.put(LAST_WINDOW, start if last_window is None else last_window)
        f.m.put(CURSOR, end)

    def _clear_ledger(self, f):
        f.m.uc.mem_write(LEDGER, bytes(12 * 600))

    def _setup_badge_renderer(self, f):
        """Wire a minimal non-NULL badge renderer at [0xA84484] and stub its 4 scene-graph calls (0x68FD0, 0x21930,
        0x21970, 0x21900) so 0x6C0B0 executes past its null-renderer early exit into the real badge branches."""
        m = f.m
        obj = m.ARENA + 0x7100
        ctx = m.ARENA + 0x7200
        dummy = m.ARENA + 0x7300
        m.uc.mem_write(obj, bytes(0x80))
        m.uc.mem_write(ctx, bytes(0x80))
        m.uc.mem_write(dummy, bytes(0x80))
        m.put(obj + 0x1C, 0)
        m.put(obj + 0x24, 1)
        m.put(obj + 0x28, ctx)
        m.put(0x00A84484, obj)
        for fn, code in (
            (0x00068FD0, b"\xb8" + struct.pack("<I", dummy) + b"\xc3"),
            (0x00021930, b"\x31\xc0\xc3"),
            (0x00021970, b"\x31\xc0\xc3"),
            (0x00021900, b"\x31\xc0\xc3"),
        ):
            page = fn & ~0xFFF
            m.uc.mem_protect(page, 0x1000, m.u.UC_PROT_READ | m.u.UC_PROT_WRITE | m.u.UC_PROT_EXEC)
            m.uc.mem_write(fn, code)
        m.uc.ctl_flush_tb()

    def _call_badge(self, f, badge_kind, player, team, *, hi_stack=False):
        """Call 0x0006C0B0(__fastcall badge_kind=ecx, player=edx, stack: team, matrix, alpha).
        Returns (reached_body: bool, esp_delta: int)."""
        from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESP
        m = f.m
        self._setup_badge_renderer(f)
        mat = m.ARENA + 0x7000
        m.uc.mem_write(mat, bytes(64))
        if hi_stack:
            hi = 0xD0080000
            try:
                m.uc.mem_map(hi, 0x4000)
            except Exception:
                pass
            sp = hi + 0x3F00
        else:
            sp = m.STACK
        # Stack args for __fastcall ret 0xC: [ret, team, mat, alpha=1.0f]
        m.uc.mem_write(sp, struct.pack("<IIII", m.STOP, team, mat, 0x3F800000))
        m.reg("ESP", sp)
        m.uc.reg_write(UC_X86_REG_ECX, badge_kind)
        m.uc.reg_write(UC_X86_REG_EDX, player)
        if badge_kind == 0 or player != 0:
            # Stop right after the entry guard passes at 0x0006C0B6 (valid draws continue into the game renderer)
            m.uc.emu_start(0x0006C0B0, 0x0006C0B6, count=100_000)
            return m.uc.reg_read(UC_X86_REG_EIP) == 0x0006C0B6, 0
        # For NULL player with badge_kind != 0: run all the way to m.STOP (ret 0xC) or fault at 0x6C367/0x6C241!
        m.uc.emu_start(0x0006C0B0, m.STOP, count=100_000)
        esp_after = m.uc.reg_read(UC_X86_REG_ESP)
        return False, esp_after - (sp + 4)

    def test_player_for_pick_trade_badge_null_player_does_not_crash(self):
        """Primary stream hang (9ae8a19c9): b81 CPU/QB trades are 1-player-for-1-draft-pick, leaving side1.best_player
        (0xC12FA4) = NULL. 0x21B5F0 calls 0x6C0B0 with ecx=1 (jersey) and ecx=2 (position) and edx=0, which dereferences
        NULL at 0x6C367 / 0x6C241 and freezes the game. SCNEWS3 returns cleanly (ret 0xC) for ecx!=0 && edx==0 while
        keeping team logos (ecx=0) and real player badges (edx!=0) untouched."""
        from unicorn import UcError
        from unicorn.x86_const import UC_X86_REG_EIP

        # 1. Fail-first on retail/pre-fix XBE: both ecx=1 and ecx=2 with edx=0 fault at 0x6C367 / 0x6C241
        f_old = self._machine(self.original)
        clubs = f_old.clubs()
        t0, t1 = clubs[0], clubs[1]
        p0 = f_old.roster(t0)[0]
        self._clear_ledger(f_old)
        # Seller sends p0; buyer sends round-4 pick (player=0, a16=4, b10=0, end=1)
        self._write_rows(f_old, 100, [(7, p0, t0), (7 | (4 << 5) | (1 << 31), 0, t1)])
        f_old.m.call(0x21B1F0, ecx=0, budget=20_000_000)
        self.assertEqual(f_old.get(0xC12F68), 1)
        self.assertEqual(f_old.get(0xC12F74), p0)
        self.assertEqual(f_old.get(0xC12FA4), 0)
        for kind, expected_eip in ((1, 0x0006C367), (2, 0x0006C241)):
            with self.subTest(phase="before", badge_kind=kind):
                with self.assertRaises(UcError):
                    self._call_badge(f_old, kind, 0, t0)
                self.assertEqual(f_old.m.uc.reg_read(UC_X86_REG_EIP), expected_eip)

        # 2. On patched XBE: ecx=1 and ecx=2 with edx=0 return cleanly (ret 0xC -> esp_delta == 12),
        # including on Xbox console stack 0xD0080000; team logo (ecx=0) and valid player badges still reach 0x6C0B6
        f = self._machine(self.patched)
        self._clear_ledger(f)
        self._write_rows(f, 100, [(7, p0, t0), (7 | (4 << 5) | (1 << 31), 0, t1)])
        f.m.call(0x21B1F0, ecx=0, budget=20_000_000)
        self.assertEqual(f.get(0xC12F68), 1)
        self.assertEqual((f.get(0xC12F70), f.get(0xC12F74), f.get(0xC12F9C)), (t0, p0, 1))
        self.assertEqual((f.get(0xC12FA0), f.get(0xC12FA4), f.get(0xC12FCC)), (t1, 0, 1))
        for hi_stack in (False, True):
            for kind in (1, 2):
                with self.subTest(phase="after", badge_kind=kind, hi_stack=hi_stack):
                    reached, esp_delta = self._call_badge(f, kind, 0, t0, hi_stack=hi_stack)
                    self.assertFalse(reached)
                    self.assertEqual(esp_delta, 12)
        # Team logo with NULL player (ecx=0, edx=0) still renders; valid player badges (edx=p0) still render
        self.assertTrue(self._call_badge(f, 0, 0, t0)[0])
        self.assertTrue(self._call_badge(f, 0, p0, t1)[0])
        self.assertTrue(self._call_badge(f, 1, p0, t1)[0])
        self.assertTrue(self._call_badge(f, 2, p0, t1)[0])

    def test_all_b81_trade_shapes_render_safely(self):
        """Every trade shape b81 can write (single player-for-pick, pick-for-pick, multi-player + picks, and
        reserve/practice-squad player-for-pick) populates 0xC12F68..0xC12FD0, answers all Wingo voice getters, and
        passes all 6 prism badge calls to 0x6C0B0 without faulting."""
        f = self._machine(self.patched)
        clubs = f.clubs()
        t0, t1 = clubs[0], clubs[1]
        r0, r1 = f.roster(t0), f.roster(t1)
        # Use a reserve/late-roster slot player to mirror practice-squad / tail-roster pointers
        ps_player = r0[-1]
        shapes = {
            "single_player_for_pick": [
                (7, r0[0], t0),
                (7 | (3 << 5) | (1 << 31), 0, t1),
            ],
            "pick_for_pick": [
                (7 | (2 << 5), 0, t0),
                (7 | (5 << 5) | (1 << 21) | (1 << 31), 0, t1),
            ],
            "multi_player_and_picks": [
                (7, r0[0], t0),
                (7, r0[1], t0),
                (7 | (4 << 5), 0, t0),
                (7, r1[0], t1),
                (7 | (2 << 5), 0, t1),
                (7 | (6 << 5) | (1 << 21) | (1 << 31), 0, t1),
            ],
            "practice_squad_player_for_pick": [
                (7, ps_player, t0),
                (7 | (7 << 5) | (1 << 31), 0, t1),
            ],
        }
        for name, rows in shapes.items():
            with self.subTest(shape=name):
                self._clear_ledger(f)
                self._write_rows(f, 200, rows)
                f.m.call(0x21B1F0, ecx=0, budget=20_000_000)
                self.assertEqual(f.get(0xC12F68), 1)
                bp0, bp1 = f.get(0xC12F74), f.get(0xC12FA4)
                # Voice getters (pick count, player count, best player pos, team id) must never fault
                for fn in (0x21B980, 0x21B9A0, 0x21B9C0, 0x21B9E0, 0x21BA00, 0x21BA20, 0x21BE90, 0x21BEB0):
                    f.m.call(fn, budget=2_000_000)
                # All 6 prism badge calls that 0x21B5F0 makes
                for kind, bp, tm in (
                    (0, bp1, t0), (1, bp1, t0), (2, bp1, t0),
                    (0, bp0, t1), (1, bp0, t1), (2, bp0, t1),
                ):
                    reached, esp_delta = self._call_badge(f, kind, bp, tm)
                    if kind == 0 or bp != 0:
                        self.assertTrue(reached)
                    else:
                        self.assertFalse(reached)
                        self.assertEqual(esp_delta, 12)

    def test_ledger_iterators_terminate_when_cursor_is_zero(self):
        """Retail infinite loop: when LEDGER_CURSOR == 0 and THIS_WINDOW != 0, 0x2BFED0 and 0x2BFF40 wrap 600 -> 0
        without checking against CURSOR == 0 and loop forever. SCNEWS3 exits cleanly at CURSOR == 0 while preserving
        normal wrap-around when CURSOR > 0."""
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EIP

        # 1. Fail-first on retail XBE: 0x2BFED0 with THIS_WINDOW=580, CURSOR=0 exhausts budget (infinite loop)
        f_old = self._machine(self.original)
        self._clear_ledger(f_old)
        f_old.m.put(THIS_WINDOW, 580)
        f_old.m.put(LAST_WINDOW, 560)
        f_old.m.put(CURSOR, 0)
        with self.assertRaisesRegex(AssertionError, "instruction budget exhausted"):
            f_old.m.call(0x2BFED0, ecx=7, edx=0, budget=200_000)

        # 2. On patched XBE: empty window at CURSOR == 0 returns NULL cleanly
        f = self._machine(self.patched)
        self._clear_ledger(f)
        f.m.put(THIS_WINDOW, 580)
        f.m.put(LAST_WINDOW, 560)
        f.m.put(CURSOR, 0)
        res = f.m.call(0x2BFED0, ecx=7, edx=0, budget=200_000)
        self.assertEqual(f.m.uc.reg_read(UC_X86_REG_EIP), f.m.STOP)
        self.assertEqual(res, 0)

        # 3. Match at slot 595 and match at slot 599 with CURSOR == 0: 0x2BFED0 finds it, 0x2BFF40 returns NULL
        for match_slot in (595, 599):
            with self.subTest(match_slot=match_slot):
                self._clear_ledger(f)
                f.m.uc.mem_write(LEDGER + 12 * match_slot, struct.pack("<III", 7 | (1 << 31), 0, 0x164457C))
                f.m.put(THIS_WINDOW, 580)
                f.m.put(LAST_WINDOW, 560)
                f.m.put(CURSOR, 0)
                first = f.m.call(0x2BFED0, ecx=7, edx=0, budget=200_000)
                self.assertEqual(first, LEDGER + 12 * match_slot)
                nxt = f.m.call(0x2BFF40, ecx=first, budget=200_000)
                self.assertEqual(f.m.uc.reg_read(UC_X86_REG_EIP), f.m.STOP)
                self.assertEqual(nxt, 0)

        # 4. Normal wrap (THIS_WINDOW=595, CURSOR=5, match at slot 2) still finds slot 2 and stops at 5
        self._clear_ledger(f)
        f.m.uc.mem_write(LEDGER + 12 * 2, struct.pack("<III", 7 | (1 << 31), 0, 0x164457C))
        f.m.put(THIS_WINDOW, 595)
        f.m.put(LAST_WINDOW, 580)
        f.m.put(CURSOR, 5)
        first = f.m.call(0x2BFED0, ecx=7, edx=0, budget=200_000)
        self.assertEqual(first, LEDGER + 12 * 2)
        self.assertEqual(f.m.call(0x2BFF40, ecx=first, budget=200_000), 0)

        # 5. Console stack (0xD0080000) test on 0x2BFED0 with CURSOR == 0
        self._clear_ledger(f)
        f.m.put(THIS_WINDOW, 580)
        f.m.put(CURSOR, 0)
        hi = 0xD0080000
        try:
            f.m.uc.mem_map(hi, 0x4000)
        except Exception:
            pass
        sp = hi + 0x3F00
        f.m.uc.mem_write(sp, struct.pack("<I", f.m.STOP))
        f.m.reg("ESP", sp)
        f.m.reg("ECX", 7)
        f.m.reg("EDX", 0)
        f.m.uc.emu_start(0x2BFED0, f.m.STOP, count=200_000)
        self.assertEqual(f.m.uc.reg_read(UC_X86_REG_EAX), 0)

    def test_multi_trade_week_resets_temp_buffer_after_lower_scored_trade(self):
        """Retail bug at 0x21B3C3 (75 52 -> 75 33): when Trade #2 scores <= Trade #1, retail skips the temp-buffer
        reset at 0x21B3F8, leaving Trade #2's teams in temp[0..1] so Trade #3 (even with a higher score) is dropped.
        SCNEWS3 always resets the temp buffers at trade-group end."""
        f_old = self._machine(self.original)
        clubs = f_old.clubs()
        # Pick 3 players with strictly ordered 0xE6670 scores: low < med < high
        scored = []
        for idx, c in enumerate(clubs[:6]):
            for p in f_old.roster(c)[:5]:
                s = f_old.m.call(0xE6670, ecx=p, budget=2_000_000)
                scored.append((s, p, c, clubs[idx + 6]))
        scored.sort(key=lambda x: x[0])
        # Pick 3 distinct pairs of clubs with low < med < high
        low = scored[0]
        high = next(x for x in reversed(scored) if x[2] not in (low[2], low[3]) and x[3] not in (low[2], low[3]))
        med = next(x for x in scored if low[0] < x[0] < high[0]
                   and x[2] not in (low[2], low[3], high[2], high[3])
                   and x[3] not in (low[2], low[3], high[2], high[3]))
        # Order in ledger: Trade 1 = med, Trade 2 = low (loses to med), Trade 3 = high (must win!)
        rows = [
            (7, med[1], med[2]), (7 | (5 << 5) | (1 << 31), 0, med[3]),
            (7, low[1], low[2]), (7 | (7 << 5) | (1 << 31), 0, low[3]),
            (7, high[1], high[2]), (7 | (1 << 5) | (1 << 31), 0, high[3]),
        ]
        # Before fix: Trade 3 is dropped because Trade 2 skipped temp reset -> med stays selected
        self._clear_ledger(f_old)
        self._write_rows(f_old, 300, rows)
        f_old.m.call(0x21B1F0, ecx=0, budget=20_000_000)
        self.assertEqual(f_old.get(0xC12F74), med[1], "expected retail bug to drop Trade #3")

        # After fix: Trade 3 (highest-rated player) wins cleanly!
        f = self._machine(self.patched)
        self._clear_ledger(f)
        self._write_rows(f, 300, rows)
        f.m.call(0x21B1F0, ecx=0, budget=20_000_000)
        self.assertEqual((f.get(0xC12F70), f.get(0xC12F74), f.get(0xC12FA0), f.get(0xC12FA4)),
                         (high[2], high[1], high[3], 0))

    def test_k02_cold_load_then_sportscenter_trade_segment(self):
        """K02 path (SportsCenter immediately after loading a franchise save):
        Before R3, loading a save left THIS_WINDOW=0 while restoring CURSOR, resurfacing any older player-for-pick
        trade in slots 0..CURSOR; with R3, loading restores THIS_WINDOW from the save, preserving a trade-week's
        player-for-pick trade. In both cases retail 0x6C0B0 crashed at 0x6C367/0x6C241; SCNEWS3 restores THIS_WINDOW
        and renders all 6 badge calls cleanly."""
        from unicorn import UcError
        from unicorn.x86_const import UC_X86_REG_EIP

        # Prepare a franchise with an older trade in slots 10..11 and a current-window trade in slots 100..101
        f_old = self._machine(self.original)
        clubs = f_old.clubs()
        t0, t1, t2, t3 = clubs[0], clubs[1], clubs[2], clubs[3]
        p_old, p_cur = f_old.roster(t0)[0], f_old.roster(t2)[0]
        for xbe, is_patched in ((self.original, False), (self.patched, True)):
            f = self._machine(xbe)
            self._clear_ledger(f)
            f.m.uc.mem_write(LEDGER + 12 * 10, struct.pack("<III", 7, p_old, t0))
            f.m.uc.mem_write(LEDGER + 12 * 11, struct.pack("<III", 7 | (3 << 5) | (1 << 31), 0, t1))
            f.m.uc.mem_write(LEDGER + 12 * 100, struct.pack("<III", 7, p_cur, t2))
            f.m.uc.mem_write(LEDGER + 12 * 101, struct.pack("<III", 7 | (5 << 5) | (1 << 31), 0, t3))
            # Simulate cold load: zero THIS_WINDOW/LAST_WINDOW/CURSOR, run loader 0x2D0EE3..0x2D0EEE
            block = f.m.ARENA + 0x1000
            f.m.uc.mem_write(block + 0x3324, struct.pack("<III", 100, 80, 102))
            for at in (THIS_WINDOW, LAST_WINDOW, CURSOR):
                f.m.put(at, 0)
            f.m.reg("EBP", block)
            f.m.reg("ESP", f.m.STACK)
            f.m.uc.emu_start(0x2D0EE3, 0x2D0EEE, count=10_000)
            # Immediately enter SportsCenter trade segment begin
            f.m.call(0x21B1F0, ecx=0, budget=20_000_000)
            self.assertEqual(f.get(0xC12F68), 1)
            self.assertEqual(f.get(0xC12FA4), 0)
            if not is_patched:
                self.assertEqual(f.get(THIS_WINDOW), 0)
                with self.assertRaises(UcError):
                    self._call_badge(f, 1, 0, f.get(0xC12F70))
                self.assertEqual(f.m.uc.reg_read(UC_X86_REG_EIP), 0x0006C367)
            else:
                self.assertEqual(f.get(THIS_WINDOW), 100)
                self.assertEqual(f.get(0xC12F74), p_cur)
                for kind in (1, 2):
                    reached, esp_delta = self._call_badge(f, kind, 0, f.get(0xC12F70))
                    self.assertFalse(reached)
                    self.assertEqual(esp_delta, 12)


class OwnerTests(unittest.TestCase):
    """Recognition and install on real executables."""

    def test_page_and_sites(self):
        # the page claimed in the lanes' page register (0x152E000..0x152FFFF is the CPU trades owner's); its own
        # step-over, the quarterback span untouched
        self.assertEqual((space.SPORTSCENTER_NEWS_VA, space.SPORTSCENTER_NEWS_SIZE), (0x1533000, space.PAGE))
        self.assertEqual(sc.REQUESTS, (space.SPORTSCENTER_NEWS_REQUEST,))
        self.assertIn(space.SPORTSCENTER_NEWS_REQUEST, space.dormant_union())     # review S1: the manifest's union
        self.assertIn(sc.OWNER, space.FIXED_PAGE_OWNERS)
        # b81 integration: CPU trades' two pages extend the span; the news page sits before the quarterback room among
        # the late owners (fixed pages never advance the cursor)
        self.assertEqual(space.FIXED_SPAN_END, space.CPU_TRADES_VA + space.CPU_TRADES_SIZE)
        late = space.LATE_OWNERS
        self.assertEqual(late[late.index(sc.OWNER) + 1:late.index(sc.OWNER) + 4],
                         (space.QB_ROOM_OWNER, space.QB_TRADES_OWNER, space.HELMET_SIDES_OWNER))
        va = space.SPORTSCENTER_NEWS_VA
        always = [sc.RELOAD_VA, sc.BADGE_NULL_VA, sc.LEDGER_FIRST_WRAP_VA, sc.LEDGER_NEXT_WRAP_VA, sc.TRADE_RESET_VA]
        self.assertEqual([s[1] for s in sc.sites(va, 0)], always)
        self.assertEqual([s[1] for s in sc.sites(va, sc.MODE_IR)],
                         always + [sc.IR_PAGE_VA, sc.IR_SKIP_VA, sc.CLUB_VA,
                                   sc.DUR_WEEKS_VA, sc.ROW_WEEKS_VA, sc.MAJOR_WEEKS_VA, sc.CARD_WEEKS_VA,
                                   sc.VOICE_WEEKS_VA])
        for _label, _va, retail, after in sc.sites(va, sc.MODE_IR):
            self.assertEqual(len(retail), len(after))
        for mode in (0, sc.MODE_IR):
            page = sc.code_for(va, mode)
            self.assertEqual(len(page), sc.CODE_SIZE)
            self.assertEqual(page[:8], sc.MARKER)
        self.assertEqual(sc.code_for(va, 0)[sc.OFF_IR_PAGE:sc.OFF_IR_PAGE + 64], b"\xcc" * 64)

    def test_the_page_sits_at_its_address_and_every_other_pool_owner_steps_over_it(self):
        for name, requests in (("alone", [space.SPORTSCENTER_NEWS_REQUEST]),
                               ("dormant union", list(space.dormant_union()))):
            with self.subTest(case=name):
                rows = space.plan(requests)["allocations"]
                row = next(r for r in rows if r["owner"] == sc.OWNER)
                self.assertEqual((row["va"], row["size"], row["align"]), (0x1533000, space.PAGE, space.PAGE))
                for other in rows:
                    if other["owner"] != sc.OWNER:
                        self.assertFalse(other["va"] < 0x1534000 and other["va"] + other["size"] > 0x1533000, other)
        # an owner that would cover the page (whether or not the news page is requested) lands after it
        filler = ("aa_synthetic_filler", "code", 0x1533000 - 0x80 - space.POOL_VA - space.PAGE, space.PAGE)
        straddle = ("ab_synthetic_straddle", "code", 0x20000, 16)
        for requests in ([filler, straddle], [filler, straddle, space.SPORTSCENTER_NEWS_REQUEST]):
            with self.subTest(news=space.SPORTSCENTER_NEWS_REQUEST in requests):
                rows = space.plan(requests)["allocations"]
                for other in rows:
                    if other["owner"] != sc.OWNER:
                        self.assertFalse(other["va"] < 0x1534000 and other["va"] + other["size"] > 0x1533000, other)
        with self.assertRaisesRegex(ValueError, "SportsCenter news has one fixed page"):
            space.plan([(sc.OWNER, "code", 0x2000, space.PAGE)])

    def test_retail_reads_retail(self):
        _path, retail = _fixture("NFL2K5_RETAIL_XBE")
        self.assertEqual(sc.status(retail), "retail")
        self.assertEqual(rb.status(retail), "retail")

    def test_candidate_install_both_modes_idempotence_and_removal(self):
        _path, xbe = _fixture("NFL2K5_B81_SC_XBE", CANDIDATE_SHA)
        self.assertEqual(sc.status(xbe), "retail")
        self.assertEqual(sc.wanted_mode(xbe), sc.MODE_IR)
        out, receipt = sc.apply(xbe)
        self.assertEqual((sc.status(out), sc.read_settings(out)["mode"]), ("applied", sc.MODE_IR))
        self.assertEqual(receipt["code_va"], hex(space.SPORTSCENTER_NEWS_VA))
        again, receipt = sc.apply(out)
        self.assertEqual((again, receipt["already_applied"]), (out, True))
        # an install of the other mode (as if modern injured reserve came or went) is switched in place
        from unittest import mock
        with mock.patch.object(sc, "modern_injured_reserve", return_value=False):
            retail_mode, receipt = sc.apply(xbe)
            self.assertEqual((sc.status(retail_mode), sc.read_settings(retail_mode)["mode"]), ("applied", 0))
            self.assertEqual(XbeImage(retail_mode).read(sc.IR_PAGE_VA, 5), sc.IR_PAGE_RETAIL)
            self.assertEqual(sc.apply(retail_mode)[1]["already_applied"], True)
        switched, receipt = sc.apply(retail_mode)
        self.assertEqual(switched, out)
        self.assertEqual(receipt["switched_from_mode"], 0)
        with mock.patch.object(sc, "modern_injured_reserve", return_value=False):
            self.assertEqual(sc.apply(out)[0], retail_mode)             # and back
        back, _ = sc.remove(out)
        self.assertEqual(sc.status(back), "retail")

    def test_previous_scnews1_and_b81_news_upgrade_in_place_to_current(self):
        """A beta-81 preview executable carrying SCNEWS1 and the b81_news RB cave reads 'previous' for both owners
        and upgrades in place to the exact same bytes as a fresh install."""
        from mod_editor.core import nfl2k5_rdata_sites as rdata
        _path, xbe = _fixture("NFL2K5_B81_SC_XBE", CANDIDATE_SHA)
        # Build a synthetic SCNEWS1 install on xbe and verify previous -> applied equals fresh sc.apply(xbe)
        fresh_sc, _ = sc.apply(xbe)
        with_alloc, _ = space.extend_scaleout(xbe, sc.REQUESTS)
        code_va = sc.allocation(with_alloc)["va"]
        v1_code, _ = space.install_code(with_alloc, sc.OWNER, sc._code_for_v1(code_va, sc.MODE_IR))
        v1_xbe, _ = rdata.apply(v1_code, sc._sites_v1(code_va, sc.MODE_IR), sc.OWNER)
        self.assertEqual(sc.status(v1_xbe), "previous")
        self.assertEqual(sc.read_settings(v1_xbe)["status"], "previous")
        upgraded_sc, receipt = sc.apply(v1_xbe)
        self.assertEqual((sc.status(upgraded_sc), receipt["upgraded_from"]), ("applied", "previous"))
        self.assertEqual(upgraded_sc, fresh_sc)
        # Build a synthetic SCNEWS2 install (preview disc 9ae8a19c9) and verify previous -> applied equals fresh
        from mod_editor.core import nfl2k5_injured_reserve as ir
        store_va = ir.store_va(xbe)
        v2_code, _ = space.install_code(with_alloc, sc.OWNER, sc._code_for_v2(code_va, sc.MODE_IR, store_va=store_va))
        v2_xbe, _ = rdata.apply(v2_code, sc._sites_v2(code_va, sc.MODE_IR), sc.OWNER)
        self.assertEqual(sc.status(v2_xbe), "previous")
        self.assertEqual(sc.read_settings(v2_xbe)["status"], "previous")
        upgraded_v2, receipt_v2 = sc.apply(v2_xbe)
        self.assertEqual((sc.status(upgraded_v2), receipt_v2["upgraded_from"]), ("applied", "previous"))
        self.assertEqual(upgraded_v2, fresh_sc)
        removed_v2, _ = sc.remove(v2_xbe)
        self.assertEqual(sc.status(removed_v2), "retail")
        # Build a synthetic b81_news RB cave on xbe and verify previous('b81_news') -> applied equals fresh rb.apply(xbe)
        fresh_rb, _ = rb.apply(xbe)
        rb_va = rb.allocation(xbe)["va"]
        prior_b780 = dict((n, b) for n, b, _ in rb._previous_revisions(rb_va))["b780"]
        b81_news_xbe, _ = space.install_code(xbe, rb.OWNER, rb._code_for_b81_news(rb_va), previous=prior_b780)
        self.assertEqual((rb.status(b81_news_xbe), rb.previous_revision(b81_news_xbe)), ("previous", "b81_news"))
        upgraded_rb, rb_receipt = rb.apply(b81_news_xbe)
        self.assertEqual((rb.status(upgraded_rb), rb_receipt["previous_revision"]), ("applied", "b81_news"))
        self.assertEqual(upgraded_rb, fresh_rb)

    def test_foreign_code_around_a_site_or_a_mixed_install_is_refused(self):
        _path, xbe = _fixture("NFL2K5_B81_SC_XBE", CANDIDATE_SHA)
        out, _ = sc.apply(xbe)
        image = XbeImage(out)
        for va in (0x21E2E8, sc.CLUB_VA):                           # inside the segment guard; a site of ours
            broken = bytearray(out)
            broken[image.offset(va, 1)] ^= 0xFF
            self.assertEqual(sc.status(bytes(broken)), "foreign")
            with self.assertRaises(sc.SportsCenterNewsError):
                sc.apply(bytes(broken))

    def test_rb_previous_revisions_upgrade_in_place(self):
        for name, revision in (("NFL2K5_V08_XBE", "b779"), ("NFL2K5_V09_RELEASED_XBE", "b780"),
                               ("NFL2K5_B81_SC_XBE", "b780")):
            with self.subTest(name):
                _path, xbe = _fixture(name)
                self.assertEqual((rb.status(xbe), rb.previous_revision(xbe)), ("previous", revision))
                out, receipt = rb.apply(xbe)
                self.assertEqual((rb.status(out), receipt["previous_revision"]), ("applied", revision))
                cave = rb.allocation(out)["va"]
                self.assertEqual(XbeImage(out).read(cave, rb.CODE_SIZE), rb.code_for(cave))
                self.assertEqual(rb.apply(out)[1]["status"], "already_applied")

    def test_the_build_step_needs_the_2026_season_or_modern_injured_reserve(self):
        """Round 2 S5: a 128 MB Custom plan with modern injured reserve and no 2026 season still gets SportsCenter news
        (mode 1, R2 + R3); a plan with neither is left alone (the six minimal-build tests); 64 MB never. The memory
        model counts the page under the same condition."""
        import tempfile
        from mod_editor.core import mod_build
        from mod_editor.core import nfl2k5_memory_budget as budget
        _path, xbe = _fixture("NFL2K5_B81_SC_XBE", CANDIDATE_SHA)
        # every plan here has a scale-out option (modern IR or the halfback roll), as a real 128 MB build reaching this
        # step does; the target is an already scale-out executable
        cases = ((dict(console_memory=128, modern_injured_reserve=True, season_2026=False), "applied"),
                 (dict(console_memory=128, modern_injured_reserve=False, season_2026=True, sim_rb_injuries=True),
                  "applied"),
                 (dict(console_memory=128, modern_injured_reserve=False, season_2026=False, sim_rb_injuries=True),
                  "retail"),
                 (dict(console_memory=64, modern_injured_reserve=True, season_2026=True), "retail"))
        for options, expected in cases:
            with self.subTest(**options), tempfile.TemporaryDirectory() as temp:
                source, target = Path(temp) / "source.xbe", Path(temp) / "target.xbe"
                source.write_bytes(xbe)
                target.write_bytes(xbe)
                plan = mod_build.BuildPlan(str(source), str(target), **options)
                receipt = {"steps": [], "result": {}}
                mod_build._apply_sportscenter_news(plan, target, receipt, lambda *_: None)
                built = target.read_bytes()
                self.assertEqual(sc.status(built), expected)
                if expected == "applied":
                    self.assertEqual(sc._state(built)[1], sc.MODE_IR)
                    self.assertEqual(receipt["result"]["sportscenter_news"], "applied")
                else:
                    self.assertEqual(built, xbe)
                found = budget.owners(budget.options(plan), options["console_memory"])
                self.assertEqual("sportscenter_news" in found, expected == "applied")

    def test_the_calendar_owner_s_injury_boundary_repair(self):
        """Review N3: nfl2k5_season_length.repair_injury_season_end, the calendar owner's in-place upgrade (like its
        repair_awards_timing): 17 weeks keep 22, 18 weeks get 23 (one byte and the section digest), idempotent,
        refused on foreign bytes; the season groups still validate and SportsCenter news accepts either value."""
        from mod_editor.core import nfl2k5_season_length as season
        _path, retail = _fixture("NFL2K5_RETAIL_XBE")
        self.assertEqual(season.repair_injury_season_end(retail), (retail, season.repair_injury_season_end(retail)[1]))
        self.assertTrue(season.repair_injury_season_end(retail)[1]["already_applied"])
        for name in ("NFL2K5_V09_RELEASED_XBE", "NFL2K5_B81_SC_XBE"):
            with self.subTest(name):
                _path, xbe = _fixture(name)
                out, receipt = season.repair_injury_season_end(xbe)
                self.assertEqual((receipt["before"], receipt["return_week"]), (22, 23))
                self.assertEqual((receipt["preseason_before"], receipt["preseason_weeks"]), (-5, 4))   # review N8
                image = XbeImage(out)
                self.assertEqual(image.read(0x21DA97, 5), bytes.fromhex("83ff177d32"))
                self.assertEqual(image.read(0x21DA72, 6), bytes.fromhex("8d7c30fceb09"))
                changed = [i for i, (a, b) in enumerate(zip(xbe, out)) if a != b]
                boundary = XbeImage(xbe).offset(season.INJURY_SEASON_END_VA)
                preseason = XbeImage(xbe).offset(season.INJURY_PRESEASON_OFFSET_VA)
                self.assertIn(boundary, changed)
                self.assertIn(preseason, changed)
                # besides the two bytes, only the section's 20-byte digest in the headers
                others = [i for i in changed if i not in (boundary, preseason)]
                self.assertLessEqual(len(others), 20)
                self.assertTrue(all(i < XbeImage(xbe).headers_size for i in others))
                self.assertEqual(season.repair_injury_season_end(out), (out, season.repair_injury_season_end(out)[1]))
                self.assertEqual(season.group_status(out, "season_length"), "applied")
                self.assertEqual(sc.status(out), sc.status(xbe))
                bad = bytearray(out)
                bad[XbeImage(out).offset(0x21DA9A)] = 0x7C                 # jl instead of jge: no comparison of ours
                with self.assertRaises(ValueError):
                    season.repair_injury_season_end(bytes(bad))
                bad = bytearray(out)
                bad[XbeImage(out).offset(0x21DA75)] = 0xFA                 # -6: no preseason offset of ours
                with self.assertRaises(ValueError):
                    season.repair_injury_season_end(bytes(bad))

    def test_rb_upgrade_keeps_the_weekly_jump_parked_by_simulated_qb_injuries(self):
        """The v0.9 update's order: Simulated QB injuries (current revision) park the weekly jump at 0x133CC9 first,
        then the SportsCenter chain upgrades the halfback roll. Fails before: "RB injury site 0x133cc9 is not the
        b780 hook" (the upgrade judged the raw bytes, the state the physical view)."""
        from mod_editor.core import mod_build
        from mod_editor.core import nfl2k5_sim_qb_injuries as qb
        _path, xbe = _fixture("NFL2K5_B81_SC_XBE", CANDIDATE_SHA)
        parked, _ = qb.apply(xbe, "realistic")
        self.assertEqual(XbeImage(parked).read(rb.WEEKLY_SITE, 5), rb.WEEKLY_BEFORE)      # the game's own tail
        self.assertEqual((rb.status(parked), rb.previous_revision(parked)), ("previous", "b780"))
        out, receipt = rb.apply(parked)
        self.assertEqual(rb.status(out), "applied")
        self.assertEqual(XbeImage(out).read(rb.WEEKLY_SITE, 5), rb.WEEKLY_BEFORE)         # still parked
        self.assertEqual([e.get("parked_by") for e in receipt["edits"]], ["nfl2k5_sim_qb_injuries"])
        cave = rb.allocation(out)["va"]
        self.assertEqual(XbeImage(out).read(cave, rb.CODE_SIZE), rb.code_for(cave))
        self.assertEqual(qb.read_settings(out)["status"], "applied")
        self.assertEqual(qb.read_settings(out)["mode"], "realistic")
        chained, upgrade = mod_build._sportscenter_news_upgrade(parked)
        self.assertEqual(sorted(upgrade), ["injury_season_end", "owner_goal_row", "sim_rb_injuries", "sportscenter_news"])
        self.assertEqual(XbeImage(chained).read(0x21DA99, 1), b"\x17")
        self.assertEqual(XbeImage(chained).read(0x21DA75, 1), b"\xfc")
        self.assertEqual((rb.status(chained), sc.status(chained), qb.read_settings(chained)["status"]),
                         ("applied", "applied", "applied"))


if __name__ == "__main__":
    unittest.main()
