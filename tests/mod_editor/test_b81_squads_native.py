"""b81 squads, PS5: the capacity layout's 16 + 1 reserves in the native arena runtime (Unicorn, the retail executable with
the capacity runtime and the two extra created teams installed by the Studio's owner).

- The worst case on the real SOFTDRINK roster (the v0.9 RC main roster in the 16-reserve capacity layout with the two
  extra created teams): all 32 clubs at 53 active + 17 reserves through the runtime's own demotions and appends, with a
  write trace that proves no byte is written outside the arena's storage (past the block, into the champions history or
  the auxiliary tail, past the arena); then the native save writer and the native load give the same arena back.
- An earlier capacity save or disc (its block with the reserves off) gets them on when it loads (reserves_on); the
  pre-squads runtime (frozen copy) leaves them off (fail-first).
- Every pointer compare runs once with the console's 0xD0 stack (AGENT_COMMON 11/25).
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import struct
import sys
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_roster_arena as arena
from mod_editor.core import nfl2k5_roster_arena_growth as growth
from mod_editor.core import nfl2k5_practice_squad as ps
from mod_editor.core import nfl2k5_save_rost as codec
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor import test_nfl2k5_practice_squad as legacy_tests
from tests.mod_editor.test_b81_squads_layout import V09_BODY, V09_BODY_SHA

XBE = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", "/media/user/Storage/for codex 1.0/extracted")) / "ESPN NFL 2K5 (USA)/default.xbe"
SIZE = arena.CAPACITY_ARENA_SIZE


def _usable():
    return (XBE.is_file() and V09_BODY.is_file() and importlib.util.find_spec("unicorn") is not None
            and hashlib.sha256(V09_BODY.read_bytes()).hexdigest().startswith(V09_BODY_SHA))


@unittest.skipUnless(_usable(), "needs the retail executable, the v0.9 RC main roster and Unicorn")
class CapacityNative(unittest.TestCase):
    BASE, OUT, STACK, STOP = 0x02000000, 0x02400000, 0x03008000, 0x03100000
    word, put, byte, call = (legacy_tests.ExecutionTests.word, legacy_tests.ExecutionTests.put,
                             legacy_tests.ExecutionTests.byte, legacy_tests.ExecutionTests.call)

    @classmethod
    def setUpClass(cls):
        retail = XBE.read_bytes()
        if hashlib.sha256(retail).hexdigest() != ps.RETAIL_SHA256:
            raise AssertionError("retail XBE hash mismatch")
        cls.patched, _ = growth.apply(retail, reserves_16=False, created_teams_extra=2, capacity=True)
        cls.site = growth.allocation(cls.patched)
        cls.symbols = {k: cls.site["va"] + v for k, v in growth.assembly.CAPACITY_LABELS.items()}
        cls.v09 = V09_BODY.read_bytes()
        cls.body = arena.capacity_layout(cls.v09, created_teams_extra=2)[0]

    def setUp(self):
        self._boot(self.patched, self.body)

    def _boot(self, patched, body):
        import unicorn as uni
        self.uc = uni.Uc(uni.UC_ARCH_X86, uni.UC_MODE_32)
        self.uc.mem_map(0x10000, 0x1510000 - 0x10000)
        for section in ps._sections(patched):
            self.uc.mem_write(section.virtual_address, patched[section.raw_offset:section.raw_offset + section.raw_size])
        self.uc.mem_protect(0x11000, 0x410000, uni.UC_PROT_READ | uni.UC_PROT_EXEC)
        for page in space.layout(patched)["regions"]:
            flags = XbeImage(patched).section(page["va"]).flags
            self.uc.mem_protect(page["va"], page["size"], uni.UC_PROT_READ |
                                (uni.UC_PROT_EXEC if flags & 4 else 0) | (uni.UC_PROT_WRITE if flags & 1 else 0))
        for address, size in ((self.BASE, 0x200000), (self.OUT, 0x200000), (0x03000000, 0x10000), (self.STOP, 0x1000),
                              (0xD0000000, 0x20000)):
            self.uc.mem_map(address, size)
        self.uc.mem_write(self.BASE, body)
        self.root = self.BASE + 0x40
        self.put(0xB72918, self.root)
        self.put(0xB72808, SIZE)
        self.put(0xB72804, self.root)
        self.put(0xB7280C, SIZE)
        self.call(0xC0500, ecx=self.root)
        self.teams = self.word(self.root + 0x1C)
        self.pool = self.word(self.root + 4)
        for at, value in ((0xE576A0, 2), (0xE576A4, 7), (0xE576AC, 32)):
            self.put(at, value)
        for i in range(32):
            self.put(0xE5786C + 4 * i, self.teams + 500 * i)
        self.uc.mem_write(0xE5775C, bytes(32 * 4))
        self.uc.mem_write(0xE421E0, bytes(160 * 4))

    @property
    def block(self):
        return self.root + SIZE - 0x400

    def crc_ok(self):
        raw = bytes(self.uc.mem_read(self.block, 352))
        return struct.unpack_from("<I", raw, 20)[0] == zlib.crc32(raw[:20] + bytes(4) + raw[24:])

    def take_fa(self):
        count, table = self.word(self.root + 0x38), self.word(self.root + 0x3C)
        for i in range(count):
            p = self.word(table + 4 * i)
            if self.byte(p + 8) & 0x1C == 4 and self.byte(p + 0x28) != 0xEE:
                rest = bytes(self.uc.mem_read(table + 4 * (i + 1), 4 * (count - i - 1)))
                self.uc.mem_write(table + 4 * i, rest + bytes(4))
                self.put(self.root + 0x38, count - 1)
                return p
        self.fail("no eligible free agent left")

    def count(self, team):
        return self.call(self.symbols["arena_count"], ecx=team)

    def fill_club(self, team, reserves=17):
        """53 active + `reserves` through the runtime: demote actives, then append free agents in their place."""
        while self.byte(team + 0x11C) > 53:
            p = self.word(team + 4 * (self.byte(team + 0x11C) - 1))
            self.assertEqual(self.call("ps_demote", ecx=team, edx=p), 1)
        while self.count(team) < reserves:
            if self.byte(team + 0x11C) == 53:
                p = self.word(team + 4 * 52)
                self.assertEqual(self.call("ps_demote", ecx=team, edx=p), 1, hex(team))
            self.assertEqual(self.call(0xC3EE0, ecx=team, edx=self.take_fa()), 1)
        while self.byte(team + 0x11C) < 53:
            self.assertEqual(self.call(0xC3EE0, ecx=team, edx=self.take_fa()), 1)

    def test_the_runtime_reads_sixteen_plus_the_international_seventeenth(self):
        self.assertTrue(self.crc_ok())
        flags, mask = self.word(self.block + 28), self.word(self.block + 24)
        self.assertEqual((flags & 0x1FF, mask), (0x102, 0xFFFFFFFF))
        self.assertEqual(self.word(self.root + 0x18), 54)                              # the two extra created teams
        self.assertEqual([self.call(self.symbols["arena_created"], ecx=self.teams + 500 * i) for i in (52, 53)], [0, 0])

    def test_the_worst_case_every_club_at_53_plus_17_writes_nothing_outside_the_arena_storage(self):
        import unicorn as uni
        writes = []
        hook = self.uc.hook_add(uni.UC_HOOK_MEM_WRITE, lambda uc, access, address, size, value, _: writes.append((address, size)))
        for c in range(32):
            self.fill_club(self.teams + 500 * c)
        self.uc.hook_del(hook)
        for c in range(32):
            team = self.teams + 500 * c
            self.assertEqual((self.byte(team + 0x11C), self.count(team)), (53, 17), c)
            self.assertEqual(self.byte(team + 0x19B), 2)
            rows = struct.unpack("<5H", bytes(self.uc.mem_read(self.block + 32 + 10 * c, 10)))
            self.assertTrue(all(r != 0xFFFF and r < self.word(self.root) for r in rows), (c, rows))
        self.assertEqual(self.call(self.symbols["integrity"]), 1)
        # an 18th reserve and a 71st player are refused, and change nothing
        team = self.teams
        before = (bytes(self.uc.mem_read(team, 500)), bytes(self.uc.mem_read(self.block, 352)))
        self.assertEqual(self.call("ps_demote", ecx=team, edx=self.word(team + 4 * 52)), 0)     # 18th reserve
        self.assertEqual(self.call(0xC3EE0, ecx=team, edx=self.take_fa()), 0)                   # 71st player
        self.assertEqual((bytes(self.uc.mem_read(team, 500)), bytes(self.uc.mem_read(self.block, 352))), before)
        # no write past the block's 352 bytes (the champions history, a save's auxiliary tail), none past the arena,
        # none into a team record past its 500 bytes beyond the team table
        tail_from, arena_end = self.block + 352, self.root + SIZE
        table_end = self.teams + 500 * self.word(self.root + 0x18)
        stray = [(hex(a), s) for a, s in writes
                 if (tail_from <= a < arena_end) or (self.BASE <= a < self.BASE + 0x200000 and a >= arena_end)
                 or (self.BASE <= a < self.root)]
        self.assertEqual(stray, [])
        # and inside the team table only the 32 clubs' records (never the extra teams or the display teams)
        self.assertEqual([hex(a) for a, s in writes if self.teams + 500 * 32 <= a < table_end], [])

    def test_the_native_save_and_load_give_the_full_arena_back(self):
        for c in range(32):
            self.fill_club(self.teams + 500 * c)
        before = bytes(self.uc.mem_read(self.root, SIZE))
        self.call(0xC1F90, ecx=self.OUT, budget=40_000_000)                               # arena_save: the save writer
        self.assertEqual(self.word(self.OUT + 4), arena.save_declared(SIZE))
        self.assertEqual(self.word(self.OUT + 48), 1)
        saved = bytes(self.uc.mem_read(self.OUT, SIZE + 0x40))
        squads = ps.validate_roster(saved)
        self.assertEqual([len(squads[c]) for c in range(32)], [17] * 32)
        self.assertEqual(len(codec.decode(saved).teams), 54)
        self.uc.mem_write(self.root, b"\xa5" * SIZE)                                         # the arena overwritten
        self.call(0xC2040, ecx=self.OUT, budget=40_000_000)                               # arena_load: the save load
        self.assertEqual(self.call(self.symbols["integrity"]), 1)
        self.assertEqual(bytes(self.uc.mem_read(self.root, SIZE)), before)

    def _load_disc(self, body):
        """The disc roster load path (0xC2180, roster_load -> arena_load) with a version-18 disc body."""
        framed = bytearray(32 + len(body))
        framed[:4] = b"ROST"
        struct.pack_into("<II", framed, 4, len(body), len(body))
        framed[32:] = body
        self.uc.mem_write(self.OUT, bytes(framed))
        self.call(0xC2180, ecx=self.OUT, budget=40_000_000)
        # the loaded roster's own tables (the extra teams' labels move the team table by 16 bytes)
        self.teams = self.word(self.root + 0x1C)
        self.pool = self.word(self.root + 4)
        for i in range(32):
            self.put(0xE5786C + 4 * i, self.teams + 500 * i)

    def test_an_earlier_capacity_roster_gets_its_reserves_on_when_it_loads(self):
        old = self.v09                                                                   # its block: reserves off
        self.assertFalse(codec.decode(old).overflow.reserves_enabled)
        self._load_disc(old)
        self.assertEqual(self.word(self.root + 0x18), 52)
        self.assertTrue(self.crc_ok())
        self.assertEqual((self.word(self.block + 28) & 0x100, self.word(self.block + 24)), (0x100, 0xFFFFFFFF))
        team = self.teams
        self.fill_club(team)                                                             # and they hold 17
        self.assertEqual(self.count(team), 17)
        # once on, a second load of a roster with them on changes nothing in the block
        laid = self.body
        self._load_disc(laid)
        self.assertEqual(bytes(self.uc.mem_read(self.block, 352)), laid[0x40 + SIZE - 0x400:0x40 + SIZE - 0x400 + 352])

    def test_the_pre_squads_runtime_left_them_off(self):
        from unittest import mock
        from mod_editor.core import nfl2k5_roster_arena_code_b81 as frozen
        retail = XBE.read_bytes()
        with mock.patch.object(growth.assembly, "CAPACITY_CODE", frozen.PRE_SQUADS_CAPACITY_CODE), \
                mock.patch.object(growth.assembly, "CAPACITY_RELOCATIONS", frozen.PRE_SQUADS_CAPACITY_RELOCATIONS), \
                mock.patch.object(growth.assembly, "CAPACITY_LABELS", frozen.PRE_SQUADS_CAPACITY_LABELS), \
                mock.patch.object(growth, "CAPACITY_OPTION_OFFSET", (len(frozen.PRE_SQUADS_CAPACITY_CODE) + 3) & ~3), \
                mock.patch.object(growth, "options", lambda r=True, e=0, c=False: (0x100 if r else 0) | e | (0x200 if c else 0)):
            old, _ = growth.apply(retail, reserves_16=False, created_teams_extra=0, capacity=True)
        self._boot(old, self.v09)
        self._load_disc(self.v09)
        self.assertEqual(self.word(self.block + 28) & 0x100, 0)

    def test_overflow_moves_with_a_console_stack(self):
        # the runtime's slot, ordinal and index arithmetic with ESP at 0xD0xxxxxx (negative as a signed value)
        self.STACK = 0xD001F000
        team = self.teams + 500 * 3
        self.fill_club(team)
        self.assertEqual(self.count(team), 17)
        last = self.call(self.symbols["slot"], eax=team, edx=53 + 16)
        self.assertNotEqual(last, 0)
        self.assertEqual(self.call("ps_promote", ecx=team, edx=self.word(team + 4 * 52)), 0)   # an active man: refused
        p = self.word(team + 4 * 52)
        self.call(0xC3EB0, ecx=team, edx=p)                                              # one active spot
        self.assertEqual(self.call("ps_promote", ecx=team, edx=last), 1)                  # the 17th, from row 5
        self.assertEqual(self.count(team), 16)
        self.assertEqual(self.word(team + 4 * 52), last)
        self.assertEqual(self.call(self.symbols["integrity"]), 1)

    def _offer(self, a, out_a, b, out_b):
        buf = bytearray(60)
        struct.pack_into("<I", buf, 8, a)
        for i, p in enumerate(out_a):
            struct.pack_into("<I", buf, 12 + 4 * i, p)
        struct.pack_into("<I", buf, 32, b)
        for i, p in enumerate(out_b):
            struct.pack_into("<I", buf, 36 + 4 * i, p)
        self.uc.mem_write(self.OUT, bytes(buf))
        return self.OUT

    def _reserves(self, team):
        a, n = self.byte(team + 0x11C), self.count(team)
        return [self.call(self.symbols["slot"], eax=team, edx=a + i) for i in range(n)]

    def _actives(self, team):
        return [self.word(team + 4 * i) for i in range(self.byte(team + 0x11C))]

    def test_trade_insert_on_a_club_with_sixteen_reserves_keeps_every_player(self):
        # pilot2 G3 root cause: 0x2BC74B/0x2BC79A call ps.SYMBOLS["trade_insert"] (0x295320). Without a bridge into the
        # overflow-aware arena runtime it ran the 65-slot practice-squad insert, which returned 0 whenever active +
        # reserves >= 65; retail 0x2BC670 had already removed the man from the seller and ignores the return, dropping him.
        self.put(0xE576A4, 8)
        seller, buyer = self.teams, self.teams + 500
        self.fill_club(seller, reserves=16)
        self.fill_club(buyer, reserves=16)
        # Drop buyer to 52 active + 16 reserves (68 occupied, 3 in overflow rows) for a 1-for-pick trade.
        dropped = self.word(buyer + 4 * 51)
        self.assertEqual(self.call(0xC3EB0, ecx=buyer, edx=dropped), 1)
        self.assertEqual((self.byte(buyer + 0x11C), self.count(buyer)), (52, 16))
        buyer_reserves = self._reserves(buyer)
        p_out = self.word(seller + 4 * 52)
        offer = self._offer(seller, (p_out,), buyer, ())
        self.assertEqual(self.call(ps.SYMBOLS["ps_trade_room"], ecx=offer), 1)
        self.assertEqual(self.call(0xC3EB0, ecx=seller, edx=p_out), 1)
        self.assertEqual(self.call(ps.SYMBOLS["trade_insert"], ecx=buyer, edx=p_out), 1)
        self.assertEqual((self.byte(seller + 0x11C), self.count(seller)), (52, 16))
        self.assertEqual((self.byte(buyer + 0x11C), self.count(buyer)), (53, 16))
        self.assertIn(p_out, self._actives(buyer))
        self.assertNotIn(p_out, self._actives(seller))
        self.assertEqual(self._reserves(buyer), buyer_reserves)
        self.assertEqual(self.call(self.symbols["integrity"]), 1)

    def test_one_for_one_trade_between_two_full_53_plus_16_clubs_with_console_stack(self):
        # b778-tr2 parity in the overflow-aware runtime: 53+16 vs 53+16 transiently holds 54+16=70 on club B before B's
        # outgoing player is removed; 53+17 (70/70) has no 71st slot and must be refused; 52+17 (69/70) fits 1-for-0.
        self.STACK = 0xD001F000
        self.put(0xE576A4, 8)
        club_a, club_b = self.teams + 500 * 2, self.teams + 500 * 3
        self.fill_club(club_a, reserves=16)
        self.fill_club(club_b, reserves=16)
        res_a, res_b = self._reserves(club_a), self._reserves(club_b)
        p_a, p_b = self.word(club_a + 4 * 52), self.word(club_b + 4 * 52)
        offer = self._offer(club_a, (p_a,), club_b, (p_b,))
        self.assertEqual(self.call(ps.SYMBOLS["ps_trade_room"], ecx=offer), 1)
        self.assertEqual(self.call(0xC3EB0, ecx=club_a, edx=p_a), 1)
        self.assertEqual(self.call(ps.SYMBOLS["trade_insert"], ecx=club_b, edx=p_a), 1)
        self.assertEqual((self.byte(club_b + 0x11C), self.count(club_b)), (54, 16))
        self.assertEqual(self.call(0xC3EB0, ecx=club_b, edx=p_b), 1)
        self.assertEqual(self.call(ps.SYMBOLS["trade_insert"], ecx=club_a, edx=p_b), 1)
        self.assertEqual((self.byte(club_a + 0x11C), self.count(club_a)), (53, 16))
        self.assertEqual((self.byte(club_b + 0x11C), self.count(club_b)), (53, 16))
        self.assertIn(p_a, self._actives(club_b))
        self.assertIn(p_b, self._actives(club_a))
        self.assertEqual(self._reserves(club_a), res_a)
        self.assertEqual(self._reserves(club_b), res_b)
        self.assertEqual(self.call(self.symbols["integrity"]), 1)
        # 2-for-1 into a 53+16 club would finish at 54 active -> refused.
        two_for_one = self._offer(club_a, (self.word(club_a + 4 * 50), self.word(club_a + 4 * 51)),
                                  club_b, (self.word(club_b + 4 * 50),))
        self.assertEqual(self.call(ps.SYMBOLS["ps_trade_room"], ecx=two_for_one), 0)
        # 53+17 (70/70) cannot hold a transient 54th active -> 1-for-1 refused; 52+17 (69/70) accepts 1-for-0.
        club_c = self.teams + 500 * 4
        self.fill_club(club_c, reserves=17)
        full_70 = self._offer(club_a, (self.word(club_a + 4 * 50),), club_c, (self.word(club_c + 4 * 50),))
        self.assertEqual(self.call(ps.SYMBOLS["ps_trade_room"], ecx=full_70), 0)
        self.assertEqual(self.call(0xC3EB0, ecx=club_c, edx=self.word(club_c + 4 * 52)), 1)
        res_c = self._reserves(club_c)
        p_in = self.word(club_a + 4 * 51)
        fit_70 = self._offer(club_a, (p_in,), club_c, ())
        self.assertEqual(self.call(ps.SYMBOLS["ps_trade_room"], ecx=fit_70), 1)
        self.assertEqual(self.call(0xC3EB0, ecx=club_a, edx=p_in), 1)
        self.assertEqual(self.call(ps.SYMBOLS["trade_insert"], ecx=club_c, edx=p_in), 1)
        self.assertEqual((self.byte(club_c + 0x11C), self.count(club_c)), (53, 17))
        self.assertIn(p_in, self._actives(club_c))
        self.assertEqual(self._reserves(club_c), res_c)
        self.assertEqual(self.call(self.symbols["integrity"]), 1)
        # Offseason 65+0 club cannot take a transient 66th physical active -> 1-for-1 refused.
        self.put(0xE576A4, 6)
        club_d = self.teams + 500 * 5
        while self.count(club_d) > 0:
            self.call(0xC3EB0, ecx=club_d, edx=self.word(club_d))
            self.assertEqual(self.call("ps_promote", ecx=club_d,
                                       edx=self.call(self.symbols["slot"], eax=club_d, edx=self.byte(club_d + 0x11C))), 1)
        while self.byte(club_d + 0x11C) < 65:
            self.assertEqual(self.call(0xC3EE0, ecx=club_d, edx=self.take_fa()), 1)
        self.assertEqual((self.byte(club_d + 0x11C), self.count(club_d)), (65, 0))
        off_65 = self._offer(club_a, (self.word(club_a + 4 * 50),), club_d, (self.word(club_d + 4 * 64),))
        self.assertEqual(self.call(ps.SYMBOLS["ps_trade_room"], ecx=off_65), 0)

    def test_pre_squads_in_place_upgrade_installs_trade_insert_bridge(self):
        from unittest import mock
        from mod_editor.core import nfl2k5_roster_arena_code_b81 as frozen
        retail = XBE.read_bytes()
        with mock.patch.object(growth.assembly, "CAPACITY_CODE", frozen.PRE_SQUADS_CAPACITY_CODE), \
                mock.patch.object(growth.assembly, "CAPACITY_RELOCATIONS", frozen.PRE_SQUADS_CAPACITY_RELOCATIONS), \
                mock.patch.object(growth.assembly, "CAPACITY_LABELS", frozen.PRE_SQUADS_CAPACITY_LABELS), \
                mock.patch.object(growth, "CAPACITY_OPTION_OFFSET", (len(frozen.PRE_SQUADS_CAPACITY_CODE) + 3) & ~3), \
                mock.patch.object(growth, "BRIDGES", {k: v for k, v in growth.BRIDGES.items() if k != "trade_insert"}), \
                mock.patch.object(growth, "options", lambda r=True, e=0, c=False: (0x100 if r else 0) | e | (0x200 if c else 0)):
            old, _ = growth.apply(retail, reserves_16=False, created_teams_extra=0, capacity=True)
        self.assertEqual(growth.status(old), "previous")
        self.assertTrue(growth.read_settings(old)["pre_squads"])
        ti_va = ps.SYMBOLS["trade_insert"]
        self.assertNotEqual(XbeImage(old).read(ti_va, 1), b"\xe9")
        upgraded, receipt = growth.apply(old, reserves_16=True, created_teams_extra=0, capacity=True)
        self.assertTrue(receipt["upgraded"])
        self.assertEqual(growth.status(upgraded), "applied")
        self.assertEqual(ps.status(upgraded), "applied")
        site = growth.allocation(upgraded)
        want = b"\xe9" + struct.pack("<i", site["va"] + growth.assembly.CAPACITY_LABELS["trade_insert"] - ti_va - 5)
        self.assertEqual(XbeImage(upgraded).read(ti_va, 5), want)

    def test_the_previews_runtime_is_recognised_and_upgraded_in_place(self):
        """The beta 81 previews carry the 16 reserves without Practice's cap on a damaged club count. That runtime once read
        "foreign", and with it the economy and every in-place update of such a disc was refused."""
        from unittest import mock
        from mod_editor.core import nfl2k5_roster_arena_code_b81 as frozen
        retail = XBE.read_bytes()
        with mock.patch.object(growth.assembly, "CAPACITY_CODE", frozen.PREVIEW_CAPACITY_CODE), \
                mock.patch.object(growth.assembly, "CAPACITY_RELOCATIONS", frozen.PREVIEW_CAPACITY_RELOCATIONS), \
                mock.patch.object(growth.assembly, "CAPACITY_LABELS", frozen.PREVIEW_CAPACITY_LABELS), \
                mock.patch.object(growth, "CAPACITY_OPTION_OFFSET", (len(frozen.PREVIEW_CAPACITY_CODE) + 3) & ~3):
            old, _ = growth.apply(retail, reserves_16=True, created_teams_extra=2, capacity=True)
        self.assertEqual(growth.status(old), "previous")
        settings = growth.read_settings(old)
        self.assertEqual((settings["pre_squads"], settings["reserves_16"], settings["created_teams_extra"]), (True, True, 2))
        self.assertEqual(ps.status(old), "applied")
        upgraded, receipt = growth.apply(old, reserves_16=True, created_teams_extra=2, capacity=True)
        self.assertTrue(receipt["upgraded"])
        self.assertEqual((growth.status(upgraded), ps.status(upgraded)), ("applied", "applied"))
        fresh, _ = growth.apply(retail, reserves_16=True, created_teams_extra=2, capacity=True)
        self.assertEqual(upgraded, fresh)


if __name__ == "__main__":
    unittest.main()
