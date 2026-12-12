"""Roster refresh diagnoses and their behavior on the upgraded game executable."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import struct
import unittest

from mod_editor.core import nfl2k5_roster_records as rr
from mod_editor.core import nfl2k5_roster_refresh as refresh

HAVE_UC = importlib.util.find_spec("unicorn") is not None
XBE = Path(os.environ.get("NFL2K5_V09_XBE", "") or "missing")
BODY = Path(os.environ.get("NFL2K5_V09_ROST_BODY", "") or "missing")
TABLE_VA, TABLE_ROWS = 0x4F2D00, 0x41      # the first 0x41 sixteen-byte rows hold the 65 types


class TypeChoiceTests(unittest.TestCase):
    def test_the_table_has_65_distinct_types_in_the_game_order(self):
        keys = [(g, i) for g, i, *_ in refresh.INJURY_TYPES]
        self.assertEqual(len(keys), 65)
        self.assertEqual(len(set(keys)), 65)
        self.assertTrue(all(0 <= g < 32 and 0 < i < 32 for g, i in keys))

    def test_a_documented_diagnosis_is_out_and_ends_no_career(self):
        by_key = {row[:2]: row for row in refresh.INJURY_TYPES}
        for part in {row[2] for row in refresh.INJURY_TYPES}:
            for weeks in range(4, 80):
                choice = refresh.injury_type(part, weeks)
                if choice is None:
                    continue
                _, _, name, duration, out_from, career_above = by_key[choice[:2]]
                self.assertIsNotNone(out_from, (part, weeks, name))
                self.assertGreaterEqual(weeks, out_from, (part, weeks, name))
                self.assertTrue(career_above is None or weeks <= career_above, (part, weeks, name))

    # b81 stream-franchise I06 (the 12/2 stream: every opening-day IR player read "Being looked at by the training
    # staff", a blank duration and "Healthy"): an untyped IR record is the defect, so b780's "a body part does not
    # supply a diagnosis" rule is replaced. A body part now gets its part's always-Out type, a part the game has no type
    # for gets the generic Out type, and a full diagnosis still wins when the game can use it at that duration.
    def test_a_body_part_supplies_its_parts_out_type_and_a_full_diagnosis_wins(self):
        by_key = {row[:2]: row for row in refresh.INJURY_TYPES}
        for part, name in (("Ankle", "broken ankle"), ("Achilles", "ruptured achilles"), ("Knee", "torn MCL"),
                           ("Hamstring", "torn hamstring"), ("Foot", "broken foot"), ("Biceps", "torn bicep")):
            choice = refresh.injury_type(part, 17)
            self.assertEqual(choice[2], name, part)
            self.assertIsNotNone(by_key[choice[:2]][4], part)                  # Out at 17 weeks
        self.assertEqual(refresh.injury_type("Knee", 17, "ACL tear")[2], "torn ACL")
        self.assertEqual(refresh.injury_type("torn hamstring", 8)[2], "torn hamstring")
        # torn Achilles ends a career past 16 weeks, so at 17 the row's body part decides (not the generic type)
        self.assertEqual(refresh.injury_type("Achilles", 17, "torn Achilles")[2], "ruptured achilles")

    def test_a_part_the_game_has_no_type_for_gets_an_out_type(self):
        by_key = {row[:2]: row for row in refresh.INJURY_TYPES}
        for part in ("Concussion", "Neck", "Illness", "Chest", "Pectoral", "Groin", "Abdomen", "Stinger", "", None,
                     "Not injury related - resting player"):
            choice = refresh.injury_type(part, 8)
            self.assertIsNotNone(choice, part)
            _g, _i, _name, _normal, out_from, career_above = by_key[choice[:2]]
            self.assertTrue(out_from is not None and out_from <= 8 and (career_above is None or 8 <= career_above), part)

    def test_the_type_bits_leave_the_depth_rank_and_side_alone(self):
        half = refresh.with_injury_type(0b101_110_0000000000, 20, 23)
        self.assertEqual(half & 0x3FF, 20 | (23 << 5))
        self.assertEqual(half >> 10, 0b101_110)


@unittest.skipUnless(HAVE_UC and XBE.is_file() and BODY.is_file(), "private v0.9 XBE / roster body absent")
class InjuryTypeNativeTests(unittest.TestCase):
    """The writer's table against the executable, and the Injury Report, the weekly advance and the career check on typed
    records."""

    @classmethod
    def setUpClass(cls):
        from tests.nfl2k5_supersim_draft_fixture import Machine
        from mod_editor.core import nfl2k5_injured_reserve as ir
        cls.payload, _ = ir.apply(XBE.read_bytes())
        cls.body = BODY.read_bytes()
        m = cls.m = Machine(cls.payload, trace_writes=False)
        size = len(cls.body) - 0x40
        m.uc.mem_write(m.ARENA + 0x300, cls.body)
        m.put(0xB72804, m.ARENA + 0x300)
        m.put(0xB72808, size)
        m.put(0xB7280C, size)
        m.fixup_roster(m.ARENA + 0x340)
        m.seed(12345)
        for address, value in ((0xE5FF80, 4), (0xE60120, 0), (0xE6000C, 5), (0xE60010, 5)):
            m.put(address, value)
        doc = rr.RosterDocument(cls.body, scheme="one_pool", reference_year=2026)
        cls.players = [m.ARENA + 0x300 + p.offset for p in doc.players[:60]]

    def text(self, pointer):
        out = bytearray()
        while True:
            unit = bytes(self.m.uc.mem_read(pointer, 2))
            if unit == b"\0\0" or len(out) > 200:
                return out.decode("utf-16-le")
            out += unit
            pointer += 2

    def mark(self, address, weeks, choice=None, injured=True):
        m = self.m
        word20, word24 = m.get(address + 0x20), m.get(address + 0x24)
        (half,) = struct.unpack("<H", bytes(m.uc.mem_read(address + 0x28, 2)))
        w20, w24 = refresh.long_injury_words(word20 & ~0x40000000, word24, weeks)
        m.put(address + 0x20, w20)
        m.put(address + 0x24, w24)
        half = refresh.with_injury_type(half, choice[0], choice[1]) if choice else half & 0xFC00
        m.uc.mem_write(address + 0x28, struct.pack("<H", half))

    def test_the_writer_table_is_the_executables_table(self):
        data = self.payload
        base, sections = 0x10000, None
        for row in range(TABLE_ROWS):
            word, name_va, *_ = struct.unpack_from("<IIff", data, TABLE_VA + 16 * row)
            if not (0xE60320 <= name_va < 0xE60320 + 381857):
                continue
            start = 11464704 + name_va - 15074080
            end = start
            while data[end:end + 2] != b"\0\0":
                end += 2
            name = data[start:end].decode("utf-16-le")
            group, index, duration = word & 31, (word >> 5) & 31, (word >> 19) & 63
            limit = word >> 26 if (word >> 17) & 1 else None
            got = next(r for r in refresh.INJURY_TYPES if r[:2] == (group, index))
            self.assertEqual((got[2], got[3], got[5]), (name, duration, limit), (group, index))

    def test_the_injury_report_names_the_type_and_the_weeks_run_down_the_same(self):
        address = self.players[3]
        self.mark(address, 8)
        self.assertEqual(self.text(self.m.call(0x21DC30, eax=address, ecx=address)), "injury")       # untyped: the old report
        typed = refresh.injury_type("torn hamstring", 8)
        self.mark(address, 8, typed)
        self.assertEqual(self.text(self.m.call(0x21DC30, eax=address, ecx=address)), "torn hamstring")
        self.assertEqual((self.m.get(address + 0x20) >> 22) & 0xFF, 8)

    def test_the_weekly_advance_keeps_a_documented_or_unspecified_injury_out_until_healed(self):
        for part, weeks in (("broken ankle", 8), ("torn ACL", 17), ("torn calf muscle", 8), ("broken foot", 17)):
            choice = refresh.injury_type(part, weeks)
            untyped, typed = self.players[10], self.players[11]
            self.mark(untyped, weeks)
            self.mark(typed, weeks, choice)
            for week in range(1, weeks + 1):
                self.m.call(0x133BD0, ecx=untyped)
                self.m.call(0x133BD0, ecx=typed)
                self.assertEqual(self.m.get(untyped + 0x20) >> 22, self.m.get(typed + 0x20) >> 22, (part, week))
                self.assertEqual((self.m.get(typed + 0x20) >> 22) & 0xFF, weeks - week, (part, week))
                if week < weeks:
                    self.assertEqual((self.m.get(typed + 0x24) >> 28) & 7, 4, (part, week))          # still Out
                    self.assertEqual((self.m.get(untyped + 0x24) >> 28) & 7, 4, (part, week))
            self.assertEqual(self.m.get(typed + 0x20) >> 31, 0)                                     # healthy after the weeks

    def test_a_typed_player_is_out_for_the_weeks_and_never_a_career_ending_injury(self):
        for part in {row[2] for row in refresh.INJURY_TYPES}:
            for weeks in (8, 17):
                choice = refresh.injury_type(part, weeks)
                if choice is None:
                    continue
                for address in self.players[:16]:
                    self.mark(address, weeks, choice)
                    self.assertEqual(self.m.call(0x13E3A0, ecx=address), 0, (part, weeks, choice))   # not career ending
                    self.assertEqual(self.m.call(0x13E190, ecx=address), 4, (part, weeks, choice))   # status Out


if __name__ == "__main__":
    unittest.main()
