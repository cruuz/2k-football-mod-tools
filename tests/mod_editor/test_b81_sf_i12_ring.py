"""b81 stream-franchise I12: the transaction ring's wrap preserves a trade.

Retail's ring writer (0x2BFDF0) zeroes the cursor at 0x2BFE56, so after 600 transactions the next row overwrites
row 0 even when row 0 is a trade.  The injured-reserve runtime now takes that site and copies row 0 to the first
non-trade row before clearing the cursor: the ring stays 600 rows, the cursor stays 0, and the trade survives.
"""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_injured_reserve as ir
from mod_editor.core import nfl2k5_injured_reserve_code as code

try:
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
    from unicorn.x86_const import UC_X86_REG_ESP, UC_X86_REG_EIP
except Exception:  # pragma: no cover - unicorn is a test-only dependency
    Uc = None

CODE_VA = 0x1000000
CURSOR = 0xE3F06C
ROWS = 0xE3F070
ROW_BYTES = 12
COUNT = 600
TRADE = 7


def row(kind: int, tag: int) -> bytes:
    return struct.pack("<III", kind | (tag << 5), tag + 0x100, tag + 0x200)


def trade_row(tag: int) -> bytes:
    return row(TRADE, tag)


class RingTests(unittest.TestCase):
    def test_the_install_takes_the_wrap_and_keeps_its_retail_bytes(self):
        sites = {label: (va, before, patched) for label, va, before, patched in ir.sites(CODE_VA)}
        self.assertIn("ring", sites)
        va, before, patched = sites["ring"]
        self.assertEqual(va, 0x2BFE56)
        self.assertEqual(before, bytes.fromhex("c7056cf0e30000000000"))
        self.assertEqual(len(patched), 10)
        self.assertEqual(patched[0], 0xE9)
        self.assertIn("ir_ring_evict", code.LABELS)
        self.assertLessEqual(len(code.CODE), ir.CODE_SIZE)

    def test_the_cave_copies_row_zero_to_the_first_non_trade(self):
        if Uc is None:
            self.skipTest("unicorn is not installed")
        uc = Uc(UC_ARCH_X86, UC_MODE_32)
        uc.mem_map(CODE_VA, 0x4000)
        uc.mem_write(CODE_VA, code.CODE.ljust(0x4000, b"\xcc"))
        uc.mem_map(0xE3F000, 0x2000)
        uc.mem_map(0x300000, 0x2000)
        ring = bytearray(COUNT * ROW_BYTES)
        for i in range(COUNT):
            ring[i * ROW_BYTES:(i + 1) * ROW_BYTES] = trade_row(i)
        ring[5 * ROW_BYTES:6 * ROW_BYTES] = row(3, 0x55)          # the only non-trade row
        uc.mem_write(ROWS, bytes(ring))
        uc.mem_write(CURSOR, struct.pack("<I", 0))
        sentinel = 0x300800
        uc.mem_write(sentinel, struct.pack("<I", 0x300800))
        uc.mem_write(sentinel + 4, b"\x00" * 16)
        uc.reg_write(UC_X86_REG_ESP, sentinel)
        uc.emu_start(CODE_VA + code.LABELS["ir_ring_evict"], sentinel, count=200000)
        self.assertEqual(struct.unpack_from("<I", uc.mem_read(CURSOR, 4))[0], 0)
        moved = bytes(uc.mem_read(ROWS + 5 * ROW_BYTES, ROW_BYTES))
        self.assertEqual(moved, trade_row(0))                       # row 5's non-trade was evicted, row 0's trade kept
        # the next write goes to row 0; the ring now has 599 trades, not 598
        uc.mem_write(ROWS, row(3, 0x77))
        kinds = [struct.unpack_from("<I", uc.mem_read(ROWS + i * ROW_BYTES, 4))[0] & 0x1F for i in range(COUNT)]
        self.assertEqual(kinds.count(TRADE), 599)

    def test_an_all_trade_ring_falls_back_to_zero(self):
        if Uc is None:
            self.skipTest("unicorn is not installed")
        uc = Uc(UC_ARCH_X86, UC_MODE_32)
        uc.mem_map(CODE_VA, 0x4000)
        uc.mem_write(CODE_VA, code.CODE.ljust(0x4000, b"\xcc"))
        uc.mem_map(0xE3F000, 0x2000)
        uc.mem_map(0x300000, 0x2000)
        ring = b"".join(trade_row(i) for i in range(COUNT))
        uc.mem_write(ROWS, ring)
        uc.mem_write(CURSOR, struct.pack("<I", 0))
        sentinel = 0x300800
        uc.mem_write(sentinel, struct.pack("<I", 0x300800))
        uc.mem_write(sentinel + 4, b"\x00" * 16)
        uc.reg_write(UC_X86_REG_ESP, sentinel)
        uc.emu_start(CODE_VA + code.LABELS["ir_ring_evict"], sentinel, count=200000)
        self.assertEqual(struct.unpack_from("<I", uc.mem_read(CURSOR, 4))[0], 0)
        self.assertEqual(bytes(uc.mem_read(ROWS, ROW_BYTES)), trade_row(0))


if __name__ == "__main__":
    unittest.main()
