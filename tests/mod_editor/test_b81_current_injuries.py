"""b81 starters: today's injuries (tools/b81/b81_injuries_20261222.json) never end a career, clear in the offseason,
and the writer's types behave in the game's own code."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import struct
import unittest

from mod_editor.core import nfl2k5_roster_records as rr
from mod_editor.core import nfl2k5_roster_refresh as refresh

ROOT = Path(__file__).resolve().parents[2]
TABLE = json.loads((ROOT / "tools" / "b81" / "b81_injuries_20261222.json").read_text(encoding="utf-8"))["players"]
CASES = sorted({(r["finding"] or "", r["weeks"]) for r in TABLE if r["weeks"]})
HAVE_UC = importlib.util.find_spec("unicorn") is not None
XBE = Path(os.environ.get("NFL2K5_V09_XBE", "") or "missing")
BODY = Path(os.environ.get("NFL2K5_V09_ROST_BODY", "") or "missing")


class TableTests(unittest.TestCase):
    def test_every_case_has_a_type_below_its_career_limit_even_with_the_four_added_weeks(self):
        by_key = {t[:2]: t for t in refresh.INJURY_TYPES}
        self.assertGreater(len(CASES), 40)
        for finding, weeks in CASES:
            choice = refresh.current_injury_type(finding or None, weeks, "key")
            self.assertIsNotNone(choice, (finding, weeks))
            limit = by_key[choice[:2]][5]
            self.assertTrue(limit is None or weeks + refresh.IR_LONG_WEEKS < limit, (finding, weeks, choice))

    def test_weeks_are_whole_weeks_within_a_season(self):
        self.assertTrue(all(isinstance(r["weeks"], int) and 0 <= r["weeks"] <= 18 for r in TABLE))
        self.assertEqual(len({r["gsis_id"] for r in TABLE}), len(TABLE))


@unittest.skipUnless(HAVE_UC and XBE.is_file() and BODY.is_file(), "private XBE / roster body absent")
class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.nfl2k5_supersim_draft_fixture import Machine
        from mod_editor.core import nfl2k5_injured_reserve as ir
        payload, _ = ir.apply(XBE.read_bytes())
        body = BODY.read_bytes()
        m = cls.m = Machine(payload, trace_writes=False)
        m.uc.mem_write(m.ARENA + 0x300, body)
        for address in (0xB72804, 0xB72808, 0xB7280C):
            m.put(address, m.ARENA + 0x300 if address == 0xB72804 else len(body) - 0x40)
        m.fixup_roster(m.ARENA + 0x340)
        m.seed(12345)
        for address, value in ((0xE5FF80, 4), (0xE60120, 0), (0xE6000C, 5), (0xE60010, 5)):
            m.put(address, value)
        doc = rr.RosterDocument(body, scheme="one_pool", reference_year=2026)
        cls.players = [m.ARENA + 0x300 + p.offset for p in doc.players[:8]]

    def mark(self, address, weeks, choice):
        m = self.m
        w20, w24 = refresh.injury_words(m.get(address + 0x20), m.get(address + 0x24), weeks)
        m.put(address + 0x20, w20)
        m.put(address + 0x24, w24)
        (half,) = struct.unpack("<H", bytes(m.uc.mem_read(address + 0x28, 2)))
        m.uc.mem_write(address + 0x28, struct.pack("<H", refresh.with_injury_type(half, choice[0], choice[1])))

    def test_no_career_ends_and_the_offseason_heal_clears_every_case(self):
        for finding, weeks in CASES:
            choice = refresh.current_injury_type(finding or None, weeks, "key")
            for added in (0, refresh.IR_LONG_WEEKS):
                for address in self.players:
                    self.mark(address, weeks + added, choice)
                    self.assertEqual(self.m.call(0x13E3A0, ecx=address), 0, (finding, weeks + added, choice))
                    self.m.call(0xE6680, ecx=address)          # the rollover's heal for a non-career injury
                    self.assertEqual(self.m.get(address + 0x20) >> 31, 0, (finding, weeks, choice))

    def test_the_types_that_hold_a_man_out_are_the_executables(self):
        address = self.players[0]
        held = set()
        for row in refresh.INJURY_TYPES:
            self.mark(address, 1, row[:2])
            if self.m.call(0x13E190, ecx=address) >= 2:
                held.add(row[:2])
        self.assertEqual(held, set(refresh.HOLDS_OUT_TYPES))

    def test_each_case_keeps_him_out_at_first_and_counts_down_to_healthy(self):
        address = self.players[0]
        for finding, weeks in CASES:
            self.mark(address, weeks, refresh.current_injury_type(finding or None, weeks, "key"))
            self.assertGreaterEqual(self.m.call(0x13E190, ecx=address), 2, (finding, weeks))
            for week in range(1, weeks + 1):
                self.m.call(0x133BD0, ecx=address)
                word = self.m.get(address + 0x20)
                self.assertEqual((word >> 22) & 0xFF, weeks - week, (finding, weeks, week))
            self.assertEqual(word >> 31, 0, (finding, weeks))


if __name__ == "__main__":
    unittest.main()
