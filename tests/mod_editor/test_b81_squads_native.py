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

XBE = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", "/media/noah/Storage/for codex 1.0/extracted")) / "ESPN NFL 2K5 (USA)/default.xbe"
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


if __name__ == "__main__":
    unittest.main()
