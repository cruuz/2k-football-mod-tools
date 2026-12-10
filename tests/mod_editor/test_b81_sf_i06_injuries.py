"""b81 stream-franchise I06: opening-day injured reserve players get a real injury diagnosis.

Noah's 12/2 stream (Injuries screen, 20-53s): Malik Willis, De'Von Achane and every other opening-day IR player showed
Injury "Being looked at by the training staff", a blank Duration and Status "Healthy". Three retail checks explain it:
+0x20 bit 30 (diagnosed) was clear, and +0x28 bits 0..9 held (0,0) because the roster refresh only matched full 2K5
diagnosis names while nflverse's ``ir_injury`` is a body part. These tests fail before the fix.
"""
from __future__ import annotations

import unittest

from mod_editor.core import nfl2k5_roster_refresh as refresh


class LongInjuryWordsTests(unittest.TestCase):
    def test_diagnosed_bit_is_set_with_the_injured_bit(self):
        word20, word24 = refresh.long_injury_words(0, 0, 8)
        self.assertTrue(word20 & refresh.INJURED_BIT)
        self.assertTrue(word20 & refresh.DIAGNOSED_BIT, "0xE66F0 shows 'Being looked at by the training staff' without bit 30")
        self.assertEqual((word20 >> refresh.WEEKS_SHIFT) & 0xFF, 8)
        self.assertEqual(word24 & refresh.STATUS_MASK, refresh.STATUS_OUT)

    def test_existing_weeks_and_status_are_replaced(self):
        word20, word24 = refresh.long_injury_words(0x00FF0000, 0x10000000, 17)
        self.assertEqual((word20 >> refresh.WEEKS_SHIFT) & 0xFF, 17)
        self.assertEqual(word24 & refresh.STATUS_MASK, refresh.STATUS_OUT)


class InjuryTypeTests(unittest.TestCase):
    BODY_PARTS = ("Knee", "Ankle", "Hamstring", "Groin", "Calf", "Shoulder", "Back", "Quadricep", "Concussion",
                  "Thumb", "Neck", "Foot", "Ribs", "Pectoral", "Achilles", "Triceps", "Elbow", "Abdomen",
                  "Biceps", "Toe", "Heel", "Illness", "Stinger", "Finger", "Chest", "Wrist")

    def assert_out_type(self, choice, weeks):
        self.assertIsNotNone(choice)
        group, index, name = choice
        self.assertTrue(0 <= group < 32 and 0 <= index < 32)
        row = next(row for row in refresh.INJURY_TYPES if (row[0], row[1], row[2]) == choice)
        _group, _index, _name, _normal, out_from, career_above = row
        self.assertIsNotNone(out_from, f"{name} is not always Out")
        self.assertLessEqual(out_from, weeks, f"{name} is not Out at {weeks} weeks")
        self.assertTrue(career_above is None or weeks <= career_above, f"{name} ends a career at {weeks} weeks")

    def test_every_nflverse_body_part_gets_an_out_diagnosis(self):
        for part in self.BODY_PARTS:
            for weeks in (8, 17):
                with self.subTest(part=part, weeks=weeks):
                    self.assert_out_type(refresh.injury_type(part, weeks), weeks)

    def test_unknown_body_part_still_gets_a_diagnosis(self):
        self.assert_out_type(refresh.injury_type("Spleen", 8), 8)

    def test_full_diagnosis_keeps_the_exact_match(self):
        self.assertEqual(refresh.injury_type(None, 8, "torn ACL")[:3], (18, 19, "torn ACL"))
        self.assertEqual(refresh.injury_type(None, 8, "torn acl")[:3], (18, 19, "torn ACL"))

    def test_body_part_does_not_override_a_full_diagnosis(self):
        self.assertEqual(refresh.injury_type("Knee", 8, "torn ACL")[:2], (18, 19))

    def test_with_injury_type_keeps_depth_bits(self):
        self.assertEqual(refresh.with_injury_type(0xFC00, 18, 20), 0xFC00 | 18 | (20 << 5))


if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------------------------------------------------------------
# Review D3 (qwen4-max round 2): the IR owner's load-time diagnosis rewrote saved player records (a signed franchise
# round trip must keep every player byte, test_b81_ir_load_ownership). The load no longer writes; a franchise saved on
# a beta 81 preview keeps its undiagnosed opening-day IR men, and the Front Office owner's Injuries screen readers
# (docs/mod_editor/nfl2k5_front_office_injuries.S) show them as diagnosed instead, writing nothing. These run the
# retail screen functions (0xE66F0 injury line, 0x13E4C0 status, 0x13E550 duration) in Unicorn on the retail executable
# with and without the owner; retail's own IR lookup 0x247110 reads the legacy IR table, where the man is put.
import struct as _struct
from pathlib import Path as _Path
import subprocess as _subprocess
import tempfile as _tempfile

try:
    import unicorn as _unicorn  # noqa: F401
    _HAVE_UC = True
except ImportError:
    _HAVE_UC = False

_BEING_LOOKED_AT, _HEALTHY, _INJURED_RESERVE, _BLANK = 0xE6A2F8, 0xE7A92C, 0xE7A94C, 0xE7A9B4
_INJURED, _EVALUATED = 0x80000000, 0x40000000


class InjuriesCaveSourceTests(unittest.TestCase):
    def test_the_embedded_bytes_are_the_source(self):
        from mod_editor.core import nfl2k5_front_office_delegation as fo
        source = _Path(__file__).resolve().parents[2] / "docs/mod_editor/nfl2k5_front_office_injuries.S"
        with _tempfile.TemporaryDirectory() as d:
            try:
                _subprocess.run(["as", "--32", "-o", f"{d}/i.o", str(source)], check=True, capture_output=True)
                _subprocess.run(["objcopy", "-O", "binary", "-j", ".text", f"{d}/i.o", f"{d}/i.bin"], check=True)
            except (OSError, _subprocess.CalledProcessError) as exc:
                self.skipTest(f"GNU as/objcopy unavailable: {exc}")
            self.assertEqual(_Path(d, "i.bin").read_bytes(), fo.INJURY_CAVE)


@unittest.skipUnless(_HAVE_UC, "unicorn is needed")
class InjuriesScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        from mod_editor.core import nfl2k5_front_office_delegation as fo
        retail = retail_bytes()
        if retail is None:
            raise unittest.SkipTest("private USA retail XBE is absent")
        cls.without = retail
        cls.with_fo = fo.apply(retail)[0]
        assert fo.status(cls.with_fo) == "applied"

    def screen(self, payload, word20, injury_type=0, *, on_reserve):
        from tests.nfl2k5_supersim_draft_fixture import Machine
        m = Machine(payload, trace_writes=False)
        p = m.ARENA + 0x1000
        raw = bytearray(84)
        _struct.pack_into("<I", raw, 0x20, word20)
        _struct.pack_into("<H", raw, 0x28, 0xFC00 & 0x2400 | injury_type)     # depth rows (bits 10..15) kept apart
        m.uc.mem_write(p, bytes(raw))
        m.uc.mem_write(0xE421E0, bytes(0xE42460 - 0xE421E0))                  # retail's IR table: nobody ...
        if on_reserve:
            m.put(0xE421E0, p)                                                # ... but him
        line = m.call(0xE66F0, ecx=p, budget=200_000)
        status = m.call(0x13E4C0, ecx=p, budget=200_000)
        duration = m.call(0x13E550, ecx=p, edx=0, budget=2_000_000)
        entry = m.call(0x13E270, ecx=18, edx=20, budget=200_000)
        generic = m.get(entry + 4) if entry else None
        self.assertEqual(bytes(m.uc.mem_read(p, 84)), bytes(raw), "the screen never writes the record")
        return line, status, duration, generic

    def test_an_undiagnosed_ir_man_from_an_older_save_reads_his_injury(self):
        # Willis / Achane on a preview save: injured, 8 weeks, no bit 30, no type, on injured reserve.
        word = _INJURED | 8 << 22
        line, status, duration, generic = self.screen(self.with_fo, word, on_reserve=True)
        self.assertIsNotNone(generic)
        self.assertEqual(line, generic, "the generic always-Out injury's name, not 'Being looked at'")
        self.assertEqual(status, _INJURED_RESERVE, "Injured Res., not Healthy")
        self.assertNotEqual(duration, _BLANK, "a duration, not blank")
        # the defect, retail's reading of the same record
        self.assertEqual(self.screen(self.without, word, on_reserve=True)[:3], (_BEING_LOOKED_AT, _HEALTHY, _BLANK))
        # with bit 30 but still no type (a record half-written by an older refresh): name, status and duration too
        line, status, duration, _ = self.screen(self.with_fo, word | _EVALUATED, on_reserve=True)
        self.assertEqual((line, status), (generic, _INJURED_RESERVE))
        self.assertNotEqual(duration, _BLANK)

    def test_everyone_else_reads_exactly_as_retail(self):
        cases = (
            ("hurt in today's game, not on IR", _INJURED | 2 << 22, 0, False),
            ("long injury, not on IR", _INJURED | 12 << 22, 0, False),
            ("healthy", _EVALUATED, 0, False),
            ("healthy, listed on IR", _EVALUATED, 0, True),
            ("diagnosed IR man", _INJURED | _EVALUATED | 8 << 22, 18 | 19 << 5, True),
            ("diagnosed, not evaluated, on IR", _INJURED | 8 << 22, 23 | 13 << 5, True),
            ("an unknown type on IR", _INJURED | _EVALUATED | 8 << 22, 31 | 31 << 5, True),
        )
        for name, word, injury_type, on_reserve in cases:
            with self.subTest(name):
                got = self.screen(self.with_fo, word, injury_type, on_reserve=on_reserve)[:3]
                want = self.screen(self.without, word, injury_type, on_reserve=on_reserve)[:3]
                if name == "diagnosed, not evaluated, on IR":
                    # an IR man is evaluated: his diagnosis's name, as retail shows once bit 30 is set
                    want = (self.screen(self.without, word | _EVALUATED, injury_type, on_reserve=True)[0],) + want[1:]
                self.assertEqual(got, want)


class OpeningDayIrSpreadTests(unittest.TestCase):
    """integrator round 3 (Noah's witness flag, 12/10: most opening-day IR rows read "torn hamstring, 8 weeks"): with a
    player key the diagnosis comes from a believable family per body part (or the common IR injuries when the part is
    unknown) and the default 8-week stay is spread over 4..12 weeks; the pick is stable per player. Without a key every
    call is unchanged (InjuryTypeTests above)."""

    KEYS = [f"00-00{n:05d}" for n in range(400)]

    def test_unknown_parts_are_spread_and_always_out(self):
        names = {}
        for key in self.KEYS:
            weeks = max(refresh.IR_LONG_WEEKS, refresh.ir_stay(key, refresh.IR_DEFAULT_WEEKS))
            group, index, name = refresh.injury_type(None, weeks, key=key)
            row = next(t for t in refresh.INJURY_TYPES if t[:2] == (group, index))
            self.assertIsNotNone(row[4], name)
            self.assertGreaterEqual(weeks, row[4], name)            # always Out at that stay
            self.assertTrue(row[5] is None or weeks <= row[5], name)  # never career-ending
            names[name] = names.get(name, 0) + 1
        self.assertGreaterEqual(len(names), 8)
        self.assertLess(max(names.values()) / len(self.KEYS), 0.25, names)   # no generic repeat

    def test_default_stay_is_spread_and_at_least_four_weeks(self):
        stays = {refresh.ir_stay(key, refresh.IR_DEFAULT_WEEKS) for key in self.KEYS}
        self.assertEqual(stays, set(refresh.DEFAULT_WEEKS_SPREAD))
        self.assertGreaterEqual(min(stays), refresh.IR_LONG_WEEKS)
        self.assertEqual(refresh.ir_stay("00-0012345", 17), 17)          # a long-term stay is kept
        self.assertEqual(refresh.ir_stay(None, refresh.IR_DEFAULT_WEEKS), refresh.IR_DEFAULT_WEEKS)

    def test_pick_is_stable_and_follows_the_body_part(self):
        for key in self.KEYS[:50]:
            self.assertEqual(refresh.injury_type("Knee", 8, key=key), refresh.injury_type("Knee", 8, key=key))
            self.assertIn(refresh.injury_type("Knee", 8, key=key)[2],
                          {"torn MCL", "torn ACL", "broken kneecap", "twisted knee"})
            self.assertIn(refresh.injury_type("Groin", 8, key=key)[2], {"torn hamstring", "pulled hamstring"})
        # an exact diagnosis still wins over the spread
        self.assertEqual(refresh.injury_type("Knee", 8, "torn ACL", key="00-0000001")[2], "torn ACL")

