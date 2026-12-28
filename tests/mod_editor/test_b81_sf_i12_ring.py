"""b81 stream-franchise I12: the Transactions ledger keeps the league year's trades.

Retail's ledger writer (0x2BFDF0) overwrites the oldest of 600 rows, so at beta 81's volume the season's early trades
were gone by the end of the season. The Front Office owner's ledger cave (docs/mod_editor/nfl2k5_front_office_ledger.S)
moves this year's trades past the oldest non-trade row instead, and older years' trades go as retail.

FIX-FIRST review (qwen4-max, I12): the first version hooked 0x2BFE56 from the injured reserve owner, inside the writer
the SportsCenter news owner pins (0x2BFDF0..0x2BFE62), so sc._guards refused the combined executable; and it only moved
row 0 at the wrap, so the trade was overwritten again one write later. These tests fail on that version (and on retail).
"""
from __future__ import annotations

import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_front_office_delegation as fo
from mod_editor.core import nfl2k5_sportscenter_news as sc
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_supersim_draft_fixture import Machine, retail_bytes

try:
    import unicorn  # noqa: F401
    HAVE_UC = True
except ImportError:
    HAVE_UC = False

WRITER = 0x2BFDF0
CURSOR, ROWS, WINDOWS = 0xE3F06C, 0xE3F070, (0xE3F064, 0xE3F068)
YEAR = 0xE576B8
COUNT, TRADE, CUT = 600, 7, 8


def word(kind, tag):
    return kind | (tag & 0xFFFF) << 5


class StaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        if cls.retail is None:
            raise unittest.SkipTest("private USA retail XBE is absent")
        cls.applied, _ = fo.apply(cls.retail)

    def test_checked_in_assembly_reproduces_the_embedded_cave(self):
        source = ROOT / "docs/mod_editor/nfl2k5_front_office_ledger.S"
        with tempfile.TemporaryDirectory() as d:
            try:
                subprocess.run(["as", "--32", "-o", f"{d}/l.o", str(source)], check=True, capture_output=True)
                subprocess.run(["objcopy", "-O", "binary", "-j", ".text", f"{d}/l.o", f"{d}/l.bin"], check=True)
            except (OSError, subprocess.CalledProcessError) as exc:
                self.skipTest(f"GNU as/objcopy unavailable: {exc}")
            self.assertEqual(Path(d, "l.bin").read_bytes(), fo.LEDGER_CAVE)
            depth = ROOT / "docs/mod_editor/nfl2k5_front_office_depth.S"     # b81 I07, the same owner
            subprocess.run(["as", "--32", "-o", f"{d}/p.o", str(depth)], check=True, capture_output=True)
            subprocess.run(["objcopy", "-O", "binary", "-j", ".text", f"{d}/p.o", f"{d}/p.bin"], check=True)
            self.assertEqual(Path(d, "p.bin").read_bytes(), fo.DEPTH_CAVE)

    def test_the_sportscenter_guard_accepts_the_combined_executable(self):
        # Fails on the first version: its 0x2BFE56 hook made sc._guards raise "foreign ... prerequisite at 0x2bfdf0".
        sc._guards(self.retail)
        sc._guards(self.applied)
        self.assertEqual(fo.status(self.applied), "applied")
        self.assertEqual(fo.ledger_site(self.retail), None)
        va, retail, installed = fo.ledger_site(self.applied)
        self.assertEqual((va, retail, XbeImage(self.applied).read(va, 5)), (WRITER, bytes.fromhex("a16cf0e300"), installed))

    def test_any_other_edit_of_the_writer_is_still_refused(self):
        for patch in (bytes.fromhex("e900000000"), bytes.fromhex("a16cf0e301")):
            buf = bytearray(self.applied)
            off = XbeImage(self.applied).offset(WRITER, 5)
            buf[off:off + 5] = patch
            with self.assertRaises(sc.SportsCenterNewsError):
                sc._guards(bytes(buf))
            self.assertEqual(fo.status(bytes(buf)), "foreign")

    def test_the_sportscenter_owner_reads_applied_beside_the_ledger_jump(self):
        try:
            with_news, _ = sc.apply(self.retail)
        except (ValueError, KeyError, IndexError) as exc:
            self.skipTest(f"SportsCenter news needs companions on a bare retail executable: {exc}")
        both, _ = fo.apply(with_news)
        self.assertEqual(sc.status(both), sc.status(with_news))
        self.assertEqual(fo.status(both), "applied")


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class LedgerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        if cls.retail is None:
            raise unittest.SkipTest("private USA retail XBE is absent")
        cls.applied, _ = fo.apply(cls.retail)
        cls.data = fo.allocations(cls.applied)["data"]["va"]

    def machine(self, payload, kinds, cursor, *, year=0, windows=(0, 0)):
        m = Machine(payload, trace_writes=False)
        for i, kind in enumerate(kinds):
            m.uc.mem_write(ROWS + 12 * i, struct.pack("<III", word(kind, i), 0x100 + i, 0x200 + i))
        m.put(CURSOR, cursor)
        m.put(YEAR, year)
        for at, value in zip(WINDOWS, windows):
            m.put(at, value)
        return m

    def write(self, m, kind=CUT, tag=0x777):
        m.call(WRITER, ecx=kind, edx=0x5000 + tag, args=(0x6000 + tag, 0, 0, 0))

    def rows(self, m):
        out = []
        for i in range(COUNT):
            w, p, t = struct.unpack("<III", m.uc.mem_read(ROWS + 12 * i, 12))
            out.append((w & 31, (w >> 5) & 0xFFFF, p, t))
        return out

    def ring(self, trades_at, cursor):
        kinds = [CUT] * COUNT
        for i in trades_at:
            kinds[i] = TRADE
        return kinds

    def test_a_trade_at_the_oldest_row_survives_every_later_write(self):
        # Retail (and the 0x2BFE56 version) lose the trade at row 5 on the first write; ours keep it for 600 writes.
        for payload, keeps in ((self.retail, False), (self.applied, True)):
            m = self.machine(payload, self.ring((5,), 5), 5)
            for n in range(COUNT - 1):
                self.write(m, tag=n)
            trades = [r for r in self.rows(m) if r[0] == TRADE]
            self.assertEqual(len(trades), 1 if keeps else 0, payload is self.applied)
            if keeps:
                self.assertEqual(trades[0][1:], (5, 0x105, 0x205))

    def test_the_oldest_non_trade_goes_and_the_order_is_kept(self):
        m = self.machine(self.applied, self.ring((10, 11), 10), 10)
        before = self.rows(m)
        self.write(m, tag=1)
        after = self.rows(m)
        self.assertEqual(m.get(CURSOR), 11)
        self.assertEqual(after[10][0], CUT)                    # the new row, where the cursor was
        self.assertEqual(after[10][2], 0x5001)
        self.assertEqual(after[11:13], before[10:12])          # both trades moved up one, in order
        self.assertEqual(after[13:], before[13:])              # row 12 (the oldest cut) is the one that went
        self.assertEqual(after[:10], before[:10])

    def test_the_wrap_and_a_trade_at_row_599(self):
        m = self.machine(self.applied, self.ring((599,), 599), 599)
        before = self.rows(m)
        self.write(m, tag=2)
        after = self.rows(m)
        self.assertEqual(m.get(CURSOR), 0)
        self.assertEqual(after[599][2], 0x5002)
        self.assertEqual(after[0], before[599])                # the trade moved up across the wrap
        self.assertEqual(after[1:599], before[1:599])

    def test_sportscenter_windows_inside_the_moved_rows_follow_them(self):
        m = self.machine(self.applied, self.ring((20, 21), 20), 20, windows=(21, 40))
        self.write(m)
        self.assertEqual((m.get(WINDOWS[0]), m.get(WINDOWS[1])), (22, 40))

    def test_a_ring_of_trades_loses_its_oldest_as_retail(self):
        m = self.machine(self.applied, [TRADE] * COUNT, 7)
        before = self.rows(m)
        self.write(m, tag=3)
        after = self.rows(m)
        self.assertEqual(after[7][2], 0x5003)
        self.assertEqual(after[:7] + after[8:], before[:7] + before[8:])

    def test_last_years_trades_are_not_kept_after_the_year_turns(self):
        m = self.machine(self.applied, self.ring((30, 31, 300), 30), 29, year=4)
        self.write(m, tag=4)                                    # tracked at year 4: cursor 29 -> 30
        m.put(YEAR, 5)
        self.write(m, tag=5)                                    # first write of year 5: three old trades
        self.assertEqual(m.get(self.data + 8), 2)
        self.assertEqual(self.rows(m)[30][2], 0x5005)          # the old trade at 30 went as retail
        self.write(m, tag=6)
        self.assertEqual(m.get(self.data + 8), 1)
        self.assertEqual(self.rows(m)[31][2], 0x5006)
        self.write(m, kind=TRADE, tag=7)                       # a year-5 trade at row 32
        m.put(CURSOR, 300)
        m.put(self.data + 4, 300)                              # (as if the ring had moved on to the old trade at 300)
        self.write(m, tag=8)
        self.assertEqual(m.get(self.data + 8), 0)
        self.assertEqual(self.rows(m)[300][2], 0x5008)
        m.put(CURSOR, 32)
        m.put(self.data + 4, 32)
        self.write(m, tag=9)                                    # the year-5 trade is kept
        self.assertEqual((self.rows(m)[33][0], self.rows(m)[33][2]), (TRADE, 0x5007))

    def test_a_loaded_save_keeps_the_trades_it_holds(self):
        m = self.machine(self.applied, self.ring((50,), 50), 50, year=3)
        m.put(self.data, 9)
        m.put(self.data + 4, 123)                              # not where the cave left the cursor: a load
        m.put(self.data + 8, 40)
        self.write(m)
        self.assertEqual((m.get(self.data), m.get(self.data + 8)), (3 * 2, 0))   # the period key: year 3, not preseason
        self.assertEqual(self.rows(m)[51][:2], (TRADE, 50))

    def test_registers_and_the_retail_row_format_are_unchanged(self):
        for payload in (self.retail, self.applied):
            m = self.machine(payload, self.ring((), 0), 0)
            self.write(m, kind=1, tag=0x55)
            self.assertEqual(self.rows(m)[0], (1, 0, 0x5055, 0x6055))
            self.assertEqual(m.get(CURSOR), 1)


# ---------------------------------------------------------------------------------------------------------------
# Review D5 (qwen4-max round 2, project rule concern 1): nfl2k5_cpu_trades reads the WHOLE ring for its ledger limit
# (trades.c post(): groups_in(cursor, 600) -> x->load, LOAD_LIMIT 3) and for "just signed / just traded" (in_ledger).
# Keeping a whole league year's trades turned that into a 3-per-YEAR cap. The keep period is now the preseason, or the
# rest of the league year, so a kept trade is always of the CPU trade owner's current phase. These run the real writer
# (retail's and the Front Office owner's) in lockstep through a season and count the ring exactly as trades.c does.
STAGE, PRESEASON, REGULAR, PLAYOFFS = 0xE576A4, 7, 8, 9
BASE, CLUB = 0x01000000, 500                            # the league's team array and a club's stride (trades.c)
LOAD_LIMIT = 3


def ledger_groups(m, *, start=None, rows=COUNT):
    """trades.c groups_in(start, rows): per club, trade groups (kind 7 rows up to one with bit 31) in ring order."""
    count, mask = [0] * 32, 0
    k = m.get(CURSOR) if start is None else start
    for _ in range(rows):
        w, _p, team = struct.unpack("<III", m.uc.mem_read(ROWS + 12 * k, 12))
        k = (k + 1) % COUNT
        if w & 31 != TRADE:
            mask = 0
            continue
        t = (team - BASE) & 0xFFFFFFFF
        if t % CLUB == 0 and t // CLUB < 32:
            mask |= 1 << t // CLUB
        if w & 0x80000000:
            for c in range(32):
                if mask >> c & 1 and count[c] < 255:
                    count[c] += 1
            mask = 0
    return count


def ledger_players(m):
    """trades.c in_ledger: the players a signing (kind 1) or trade (kind 7) row names."""
    out = set()
    for i in range(COUNT):
        w, p, _t = struct.unpack("<III", m.uc.mem_read(ROWS + 12 * i, 12))
        if w & 31 in (1, TRADE):
            out.add(p)
    return out


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class CpuTradesLedgerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        if cls.retail is None:
            raise unittest.SkipTest("private USA retail XBE is absent")
        cls.applied, _ = fo.apply(cls.retail)

    def league(self, payload):
        m = Machine(payload, trace_writes=False)
        m.uc.mem_write(ROWS, bytes(12 * COUNT))
        m.put(CURSOR, 0)
        m.put(YEAR, 2)
        m.put(STAGE, PRESEASON)
        return m

    @staticmethod
    def write(machines, kind, player, team=0, end=0):
        for m in machines:
            m.call(WRITER, ecx=kind, edx=player, args=(team, 0, 0, end))

    def trade(self, machines, club, player):
        self.write(machines, TRADE, player, BASE + CLUB * club, 1)

    def test_three_preseason_trades_do_not_shut_a_club_out_of_the_regular_season(self):
        # The review's case: a club with 3 trade groups in the preseason. Once retail's ring has dropped them (600 rows
        # into the regular season) its ledger count is 0 again; on e65f672d0 the owner kept them all year (count 3: the
        # club stayed out for the whole regular season).
        retail, ours = self.league(self.retail), self.league(self.applied)
        both = (retail, ours)
        for n in range(3):
            self.trade(both, 5, 0x9000 + n)
            for _ in range(20):
                self.write(both, CUT, 0x100)
        self.assertEqual(ledger_groups(ours)[5], 3)
        self.assertEqual(ledger_groups(retail)[5], 3)
        for m in both:
            m.put(STAGE, REGULAR)
        for n in range(COUNT):
            self.write(both, CUT, 0x200 + n)
        self.assertEqual(ledger_groups(retail)[5], 0)
        self.assertEqual(ledger_groups(ours)[5], 0)
        self.assertEqual(ledger_players(ours) & {0x9000, 0x9001, 0x9002}, set())   # "just traded" ends as retail's

    def test_a_season_counts_as_retail_and_keeps_every_regular_season_trade(self):
        # A deterministic season (stage 7, then 8, then the playoffs): trades of several clubs between bursts of cuts,
        # signings and IR moves. At every step of the preseason and the regular season each club's ledger decision
        # (ledger count or phase count at 3) is retail's, and the ledger count is retail's whenever nothing is kept.
        retail, ours = self.league(self.retail), self.league(self.applied)
        both = (retail, ours)
        seed, phase, player = 12345, {PRESEASON: [0] * 32, REGULAR: [0] * 32}, 0x10000
        regular_trades = set()

        def rnd(n):
            nonlocal seed
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            return seed % n

        def check(stage):
            r, o = ledger_groups(retail), ledger_groups(ours)
            kept = len([1 for i in range(COUNT) if ours.uc.mem_read(ROWS + 12 * i, 1)[0] & 31 == TRADE]) - \
                len([1 for i in range(COUNT) if retail.uc.mem_read(ROWS + 12 * i, 1)[0] & 31 == TRADE])
            for c in range(32):
                p = phase[stage][c]
                self.assertEqual(o[c] >= LOAD_LIMIT or p >= LOAD_LIMIT, r[c] >= LOAD_LIMIT or p >= LOAD_LIMIT,
                                 (stage, c, o[c], r[c], p))
                if not kept:
                    self.assertEqual(o[c], r[c], (stage, c))
                else:
                    self.assertEqual(o[c], p, (stage, c))   # a kept trade: the ring holds this phase's rows only
            extra = ledger_players(ours) - ledger_players(retail)
            self.assertTrue(all(p in seen[stage] for p in extra))   # "just traded" extends only within the phase

        seen = {PRESEASON: set(), REGULAR: set()}
        for stage, steps in ((PRESEASON, 900), (REGULAR, 2400)):
            for m in both:
                m.put(STAGE, stage)
            for step in range(steps):
                if rnd(100) < 4:
                    club = (3, 5, 9, 14, 21)[rnd(5)]
                    player += 1
                    self.trade(both, club, player)
                    phase[stage][club] += 1
                    seen[stage].add(player)
                    if stage == REGULAR:
                        regular_trades.add(player)
                else:
                    self.write(both, (CUT, 1, 0xC)[rnd(3)], 0x500 + rnd(200))
                if step % 30 == 29:
                    check(stage)
        self.assertGreater(max(phase[REGULAR]), LOAD_LIMIT)       # the season reached the limit at least once
        held = {struct.unpack_from("<I", ours.uc.mem_read(ROWS + 12 * i + 4, 4))[0] for i in range(COUNT)
                if ours.uc.mem_read(ROWS + 12 * i, 1)[0] & 31 == TRADE}
        self.assertEqual(regular_trades - held, set())             # I12: every regular-season trade is still listed
        for m in both:
            m.put(STAGE, PLAYOFFS)
        for n in range(COUNT):
            self.write(both, CUT, 0x300)
        held = {struct.unpack_from("<I", ours.uc.mem_read(ROWS + 12 * i + 4, 4))[0] for i in range(COUNT)
                if ours.uc.mem_read(ROWS + 12 * i, 1)[0] & 31 == TRADE}
        self.assertEqual(regular_trades - held, set())             # ... through the playoffs
        self.assertEqual(ledger_players(retail) & regular_trades, set())


if __name__ == "__main__":
    unittest.main()
