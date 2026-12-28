"""beta-81 stream-ui-text I16: the penalty banner's distance agrees with the scorebug.

Stream 0:29:42: after a five-yard penalty on 2nd & 7 the scorebug read "2nd & 12" and the penalty banner read
"Now ATL 2nd & 11".  Retail has two conventions.  The scorebug (0xFB980), the play-call bar (0x8B960) and the other
two-endpoint converters (0xCB7B0, 0x131C60) turn the ball and the line to gain into yard lines
(ceil(field units * 0.010936 + 49.9)) and subtract; the penalty banner (0x117C50) alone rounds the raw distance to the
nearest yard (0x117AD0).  So the banner is the outlier: 7 + 5 = 12 on the scorebug, 11 on the banner.

The fix is in the banner only (nfl2k5_b81_text_fit.XBE_CODE_SITES): it calls 0xFB980 with its own ball and line.  The
first attempt (beta-81 lane commit 7999377e7) instead changed the shared 49.9 constant and the scorebug's two +1
corrections; that moved five sibling converters that read the same constant and still disagreed with the banner, so it
is gone and these tests keep it gone.

Fail-first: on 49bf36986 XBE_CODE_SITES does not exist, the banner still prints 11, and the scorebug owner still edits
0x4EEAAC.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import re
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_b81_text_fit as text_fit
from mod_editor.core import nfl2k5_scorebug_runtime as scorebug

XBE = ROOT / "extracted/ESPN NFL 2K5 (USA)/default.xbe"
NATIVE = XBE.is_file() and importlib.util.find_spec("unicorn") is not None
YARD = 91.44
#: every `fadd dword [0x4EEAAC]` (49.9) in the retail executable: seven converters share the constant
SHARED_OFFSET_USERS = (0x8B96F, 0x8B9C4, 0x8BA2E, 0xCB7BF, 0xCB814, 0xFB98F, 0xFB9E4, 0xFBA4E, 0x131C6F, 0x131CC4,
                       0x137BFE)
#: two-endpoint converters (ball, line, direction) -> line yard line minus ball yard line
TWO_ENDPOINT = (0xFB980, 0x8B960, 0xCB7B0, 0x131C60)


def _f32(value: float) -> int:
    return struct.unpack("<I", struct.pack("<f", value))[0]


class BannerHarness:
    """Runs the retail penalty-banner formatter 0x117C50 and the converters under Unicorn."""

    OBJ, TEAM, TEAM2, NAME = 0x3080000, 0x3081000, 0x3082000, 0x3083000

    def __init__(self, payload: bytes):
        from tests.mod_editor.test_nfl2k5_qb_spy_unicorn import Machine

        self.m = Machine(payload, patched=False)

    def banner(self, ball: float, line: float, down: int = 2) -> str:
        m = self.m
        for a in range(self.OBJ, self.OBJ + 0x100, 4):
            m.u32(a, 0)
        m.u32(self.OBJ, 4)                    # kind 4: the down-and-distance line
        m.u32(self.OBJ + 8, down)             # index into the down names at 0xA97EFC
        m.u32(self.OBJ + 0x7C, self.TEAM)
        m.f32(self.OBJ + 0x48, ball)
        m.f32(self.OBJ + 0x58, line)
        m.u32(self.TEAM + 0x1C, self.TEAM2)
        m.u32(self.TEAM2 + 0x13C, self.NAME)
        m.uc.mem_write(self.NAME, "ATL".encode("utf-16le") + b"\0\0")
        m.uc.mem_write(0xBA7FF8, b"\0" * 0x80)
        m.run(0x117C50, eax=self.OBJ, count=20000)
        return bytes(m.uc.mem_read(0xBA7FF8, 0x80)).decode("utf-16le").split("\0")[0]

    def convert(self, va: int, ball: float, line: float, direction: float) -> int:
        from unicorn import x86_const as x86

        self.m.run(va, args=(_f32(ball), _f32(line), _f32(direction)), count=2000)
        return struct.unpack("<i", struct.pack("<I", self.m.uc.reg_read(x86.UC_X86_REG_EAX)))[0]


def _distance(text: str):
    value = re.search(r"& (\S+)$", text).group(1)
    return 0 if value == "Inches" else value if value == "Goal" else int(value)


def _grid():
    """(ball, line) yard pairs on four field areas, 0.8-yard steps up to 20 yards apart."""

    for origin in (-40.0, -12.3, 0.0, 17.7):
        for i in range(0, 201, 8):
            for j in range(i + 8, 201, 8):
                yield origin + i / 10, origin + j / 10


class StaticTests(unittest.TestCase):
    def test_the_banner_calls_the_scorebug_converter(self):
        sites = {label: (va, old, new) for label, va, old, new in text_fit.XBE_CODE_SITES}
        va, old, new = sites["penalty_distance_as_scorebug"]
        self.assertEqual((va, len(old), len(new)), (0x117E79, 24, 24))
        self.assertEqual(new[:2], b"\x52\x51", "edx (down index) and ecx (team) must be saved around the call")
        call_at = va + new.index(b"\xe8")
        self.assertEqual(call_at + 5 + struct.unpack_from("<i", new, call_at - va + 1)[0], 0xFB980)
        self.assertEqual(new[-4:], bytes.fromhex("595a8bf0"))
        va, old, new = sites["penalty_distance_reuse"]
        self.assertEqual((va, old, new), (0x117EB9, bytes.fromhex("56e811fcffff"), bytes.fromhex("8bc690909090")))

    def test_the_scorebug_and_the_shared_constant_keep_retail_bytes(self):
        self.assertFalse(hasattr(scorebug, "DISTANCE_ROUND_SITES"),
                         "the scorebug owner must not edit the 49.9 offset shared by seven converters")
        source = (ROOT / "mod_editor/core/nfl2k5_scorebug_runtime.py").read_text()
        for va in ("0x4EEAAC", "0xFB9BE", "0xFBA24"):
            self.assertNotIn(va, source.upper().replace("0X", "0x"))


@unittest.skipUnless(NATIVE, "pinned USA retail XBE and Unicorn required")
class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = XBE.read_bytes()
        cls.fitted, cls.receipt = text_fit.apply(cls.retail)
        cls.r = BannerHarness(cls.retail)
        cls.c = BannerHarness(cls.fitted)

    def test_the_stream_case_reads_2nd_and_12_on_both(self):
        # 2nd & 7 (6.4 yards, ball 2.9 past midfield, line 9.3, driving to +z); a five-yard penalty leaves 11.4
        ball, line = -2.1 * YARD, 9.3 * YARD
        before = self.r.convert(0xFB980, ball + 5 * YARD, line, 1.0)
        self.assertEqual(before, 7, "the scorebug read 2nd & 7 before the flag")
        self.assertEqual(self.r.convert(0xFB980, ball, line, 1.0), 12)
        self.assertEqual(self.r.banner(ball, line), "ATL 2nd & 11", "retail control: the banner rounds to 11")
        self.assertEqual(self.c.banner(ball, line), "ATL 2nd & 12")

    def test_banner_equals_scorebug_on_every_pair_both_directions(self):
        retail_off = 0
        pairs = 0
        for direction in (1.0, -1.0):
            for ball_yd, line_yd in _grid():
                ball, line = direction * ball_yd * YARD, direction * line_yd * YARD
                scorebug_value = max(self.r.convert(0xFB980, ball, line, direction), 0)
                fitted = _distance(self.c.banner(ball, line))
                self.assertEqual(fitted, scorebug_value, (direction, ball_yd, line_yd))
                retail_off += _distance(self.r.banner(ball, line)) != scorebug_value
                pairs += 1
        self.assertEqual(pairs, 2 * 4 * 325)
        self.assertGreater(retail_off, 300, "control: the retail banner disagrees on this grid")

    def test_every_two_endpoint_converter_already_agrees_with_the_scorebug(self):
        for direction in (1.0, -1.0):
            for ball_yd, line_yd in list(_grid())[::7]:
                ball, line = direction * ball_yd * YARD, direction * line_yd * YARD
                values = {va: self.c.convert(va, ball, line, direction) for va in TWO_ENDPOINT}
                self.assertEqual(len(set(values.values())), 1, (direction, ball_yd, line_yd, values))

    def test_goal_inches_and_whole_yards_are_unchanged(self):
        goal_line = 50 * YARD
        for ball_yd in (45.0, 46.3, 49.4):
            self.assertEqual(self.c.banner(ball_yd * YARD, goal_line, 1), "ATL 1st & Goal")
            self.assertEqual(self.r.banner(ball_yd * YARD, goal_line, 1), "ATL 1st & Goal")
        self.assertEqual(self.c.banner(0.4 * YARD, 0.8 * YARD, 3), "ATL 3rd & Inches")
        for start in (-30.0, 0.0, 12.0):
            for yards in (1, 5, 10, 15):
                self.assertEqual(self.c.banner(start * YARD, (start + yards) * YARD, 4), f"ATL 4th & {yards}")

    def test_only_the_two_banner_sites_change_in_code(self):
        from mod_editor.core.nfl2k5_bump_strength import _sections

        text = next(s for s in _sections(self.retail) if s.virtual_address <= 0x117E79 < s.virtual_address + s.raw_size)
        changed = [text.virtual_address + i - text.raw_offset
                   for i in range(text.raw_offset, text.raw_offset + text.raw_size)
                   if self.retail[i] != self.fitted[i]]
        words = [(va, va + len(new)) for _part, sites in text_fit.XBE_WORDS_SITES for _label, va, _old, new in sites]
        changed = [va for va in changed if not any(lo <= va < hi for lo, hi in words)]    # those have their own tests
        self.assertTrue(changed and all(0x117E79 <= va < 0x117E91 or 0x117EB9 <= va < 0x117EBF for va in changed),
                        [hex(v) for v in changed[:8]])
        for va in SHARED_OFFSET_USERS + (0xFB9BE, 0xFBA24):
            at = text.raw_offset + va - text.virtual_address
            self.assertEqual(self.fitted[at:at + 6], self.retail[at:at + 6], hex(va))

    def test_foreign_banner_bytes_refuse_and_an_image_without_the_formatter_skips_it(self):
        site = text_fit._xbe_offset(self.retail, 0x117E79)
        foreign = bytearray(self.retail)
        foreign[site] = 0x90
        self.assertEqual(text_fit.status(bytes(foreign)), "foreign")
        with self.assertRaises(text_fit.TextFitError):
            text_fit.apply(bytes(foreign))
        lo, hi, _digest = text_fit.PENALTY_FORMATTER
        start = text_fit._xbe_offset(self.retail, lo)
        reduced = bytearray(self.retail)
        reduced[start:start + (hi - lo)] = bytes(hi - lo)    # zero fill: no code was ever placed there
        self.assertNotIn("code", text_fit._part_states(bytes(reduced)))
        self.assertEqual(text_fit.status(bytes(reduced)), "retail")

    def test_a_changed_formatter_window_outside_the_sites_fails_closed(self):
        """Round-2 review F1: one byte flipped inside the formatter but outside both sites (VA 0x117E00) used to read as
        "no banner part", so apply() fitted the strings and reported applied without the I16 fix. It must refuse."""
        for payload in (self.retail, self.fitted):
            changed = bytearray(payload)
            at = text_fit._xbe_offset(payload, 0x117E00)
            changed[at] ^= 0x01
            self.assertEqual(text_fit._part_states(bytes(changed)).get("code"), "foreign")
            self.assertEqual(text_fit.status(bytes(changed)), "foreign")
            with self.assertRaises(text_fit.TextFitError):
                text_fit.apply(bytes(changed))
        lo, hi, _digest = text_fit.PENALTY_FORMATTER
        start = text_fit._xbe_offset(self.retail, lo)
        partly = bytearray(self.retail)
        partly[start:start + 4] = bytes(4)                   # a partly zeroed formatter is damage, not a reduced image
        self.assertEqual(text_fit.status(bytes(partly)), "foreign")

    def test_an_executable_fitted_before_the_banner_part_upgrades(self):
        partial = bytearray(self.fitted)
        for _label, va, old, _new in text_fit.XBE_CODE_SITES:
            at = text_fit._xbe_offset(self.fitted, va)
            partial[at:at + len(old)] = old
        self.assertEqual(text_fit.status(bytes(partial)), "partial")
        upgraded, receipt = text_fit.apply(bytes(partial))
        self.assertEqual(receipt["upgraded_from"], "partial")
        self.assertEqual(upgraded, self.fitted)
        self.assertEqual(text_fit.apply(self.fitted)[1]["already_applied"], True)


if __name__ == "__main__":
    unittest.main()
