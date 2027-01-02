"""b82 numbers: two-digit jersey numbers centred as one unit (nfl2k5_number_kerning's centre routine), emulated with Unicorn.

Synthetic digit pictures with known ink stand for a kit's digits; record_fields packs their measurements the way the Studio
writes them behind each digit record; the centre routine is run for every number, family and slot, and the cells it shows
are laid out with the measured cell geometry of the body (GEOMETRY): the two digits must stand centred on the body's
centre line with the club's gap, and a digit that crosses the centre line (where L and R end) must be on M too, at the same
place as on its own cell. The routine's arithmetic is also checked against ``layout`` (the same float32 sums). That no patch
cuts a digit is test_b82_numbers_whole's.
"""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import numpy as np  # noqa: E402

from mod_editor.core import nfl2k5_number_kerning as nk  # noqa: E402

try:
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
    from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDI,
                                   UC_X86_REG_EDX, UC_X86_REG_ESI, UC_X86_REG_ESP, UC_X86_REG_FPSW)
except ImportError:  # pragma: no cover - the suite's emulator is optional on lean hosts
    Uc = None

GAP = nk.number_gaps()[0]                             # the clubs' ordinary gap (data/nfl2k5_number_gaps.json)
SCENE, MATS, STACK, RET = 0x200000, 0x210000, 0x300000, 0x0FFFF0
L_IDX, M_IDX, R_IDX, N_MATS = 2, 3, 4, 8


def texture(family, digit, slot):
    return 0x700000 + ((family * 10 + digit) * 3 + slot) * 0x80


def glyph(width, left=None, size=64, top=1, bottom=63):
    """A digit picture: ``width`` ink columns (outline included), centred unless ``left`` is given."""
    a = np.zeros((size, size, 4), np.uint8)
    left = (size - width) // 2 if left is None else left
    a[top:bottom, left:left + width] = (255, 255, 255, 255)
    return a


#: a narrow, footed 1 and wide digits of slightly different widths (like the 2026 Titans and Ravens sets)
WIDTHS = {0: 38, 1: 22, 2: 36, 3: 37, 4: 40, 5: 34, 6: 38, 7: 39, 8: 38, 9: 38}


def bind(block, number, family=0xC, slot=0, fields=None, missing=False, row=0):
    """{L, M, R: (texture, u scale, v scale, u offset, shown)}, callee-saved registers + esp, FPU top after the return."""
    mu = Uc(UC_ARCH_X86, UC_MODE_32)
    mu.mem_map(0x8E000, 0x2000)
    mu.mem_write(nk.BLOCK_VA, block)
    mu.mem_map(0xA86000, 0x1000)
    mu.mem_map(0x700000, 0x4000)
    for fam in range(3):
        for digit in range(10):
            for s in range(3):
                mu.mem_write(nk.TEXTURES + 4 * (3 * (fam * 10 + digit) + s), struct.pack("<I", 0 if missing else texture(fam, digit, s)))
                data = (fields or {}).get((fam, s), {}).get(digit, bytes(nk.FIELDS_END - 0x1C))
                mu.mem_write(texture(fam, digit, s) + 0x18, struct.pack("<I", 0x1FFFF) + data)
    for line in range(14):
        for lod in range(4):
            mu.mem_write(nk.MATS_L + line * 16 + lod * 3, bytes([L_IDX, M_IDX, R_IDX]))
    mu.mem_map(SCENE, 0x1000)
    mu.mem_write(SCENE + 0x1C, struct.pack("<II", N_MATS, MATS))
    mu.mem_map(MATS, 0x1000)
    for i in range(N_MATS):   # the model files' values: flags 1 (hidden), scale 1, 1, offset 0, 0
        mu.mem_write(MATS + i * 0x80 + 8, struct.pack("<I", 1))
        mu.mem_write(MATS + i * 0x80 + 0x20, struct.pack("<4f", 1, 1, 0, 0))
    mu.mem_map(STACK - 0x10000, 0x20000)
    mu.mem_map(0x0FF000, 0x1000)
    sp = STACK - 0x100
    mu.mem_write(sp, struct.pack("<IIIII", RET, SCENE, 0, 0, slot))
    mu.reg_write(UC_X86_REG_ESP, sp)
    mu.reg_write(UC_X86_REG_EAX, number & 0xFFFFFFFF)
    mu.reg_write(UC_X86_REG_ECX, row)
    mu.reg_write(UC_X86_REG_EDX, family)
    for reg, value in ((UC_X86_REG_EBX, 0x11), (UC_X86_REG_ESI, 0x22), (UC_X86_REG_EDI, 0x33), (UC_X86_REG_EBP, 0x44)):
        mu.reg_write(reg, value)
    top = (mu.reg_read(UC_X86_REG_FPSW) >> 11) & 7
    mu.emu_start(nk.SELECTOR_VA, RET, count=2000)
    cells = {}
    for name, index in (("L", L_IDX), ("M", M_IDX), ("R", R_IDX)):
        raw = bytes(mu.mem_read(MATS + index * 0x80, 0x80))
        su, sv, ou, _ov = struct.unpack_from("<4f", raw, 0x20)
        cells[name] = (struct.unpack_from("<I", raw, 0x30)[0], su, sv, ou, not struct.unpack_from("<I", raw, 8)[0] & 1)
    saved = tuple(mu.reg_read(r) for r in (UC_X86_REG_EBX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP))
    return cells, saved, ((mu.reg_read(UC_X86_REG_FPSW) >> 11) & 7) == top


def kit_fields(widths=WIDTHS, family="jersey", gap=None):
    return nk.record_fields({d: glyph(w) for d, w in widths.items()}, family, gap)


def ink_on_body(cell, offset, width_px, size=64, geo=nk.GEOMETRY["jersey"], scale=4.0):
    """(left, right) of a centred glyph ``width_px`` wide on the body, in the body's texture widths from the centre line, for a cell bound with
    ``offset`` and U scale ``scale``."""
    lo, hi = (size - width_px) // 2 / size, ((size - width_px) // 2 + width_px) / size
    a = {"L": 0.5 + geo["D"], "M": geo["aM"], "R": 0.5 - geo["D"]}[cell]
    return (lo - offset) / (scale / 4) - a, (hi - offset) / (scale / 4) - a


class FieldTests(unittest.TestCase):
    def test_packing(self):
        fields = kit_fields()
        self.assertEqual(set(fields), set(range(10)))
        self.assertTrue(all(len(b) == nk.FIELDS_END - 0x1C for b in fields.values()))
        one = dict(zip(sorted(nk.FIELDS, key=nk.FIELDS.get), struct.unpack(f"<{len(nk.FIELDS)}f", fields[1])))
        self.assertAlmostEqual(one["P"], -one["NP"], places=6)
        self.assertEqual((one["PM"], one["NPM"]), (one["P"], one["NP"]))
        self.assertEqual({nk._read(b)["US"] for b in kit_fields().values()}, {0})       # true width
        self.assertGreater(one["P"], one["Q"])

    def test_an_empty_or_mixed_size_set_is_not_measured(self):
        pics = {d: glyph(w) for d, w in WIDTHS.items()}
        self.assertIsNone(nk.record_fields({**pics, 3: np.zeros((64, 64, 4), np.uint8)}, "jersey"))
        self.assertIsNone(nk.record_fields({**pics, 3: glyph(18, size=32, bottom=31)}, "jersey"))
        self.assertIsNone(nk.record_fields({d: pics[d] for d in range(9)}, "jersey"))

    def check_layouts(self, widths, family="jersey"):
        """({number: (cells of the tens digit, cells of the ones digit)}, how much narrower than true the kit's digits are drawn)"""
        fields = kit_fields(widths, family); geo = nk.GEOMETRY[family]; scale = nk.u_scale(fields); height = 62 / 64 * geo["vu"] / (scale / 4); shown = {}; reach = 0
        for number in range(10, 100):
            digits = divmod(number, 10); at = []
            for digit, cells, own in zip(digits, nk.layout(fields, number), "LR"):
                places = [ink_on_body(cell, offset, widths[digit], geo=geo, scale=scale) for cell, offset in cells.items()]
                self.assertLess(max(abs(a - b) for p in places for a, b in zip(p, places[0])), 1e-6, number)      # on M where it is on its own cell
                inner = places[0][1] if own == "L" else -places[0][0]; near = inner + GAP * height * 0.45
                self.assertIn(own, cells, number); self.assertEqual("M" in cells, near > 0, (number, near))      # M for what comes near the line or crosses it
                at.append(places[0]); reach = max(reach, places[0][1] if own == "R" else -places[0][0])
            (tl, tr), (ol, or_) = at; shown[number] = tuple("".join(sorted(c)) for c in nk.layout(fields, number))
            self.assertFalse("M" in shown[number][0] and "M" in shown[number][1], number)
            self.assertAlmostEqual((tl + or_) / 2, 0.0, delta=0.003, msg=number)                 # centred as one unit
            self.assertAlmostEqual((ol - tr) / height, GAP, delta=0.003, msg=number)        # the club's gap
        self.assertLess(reach, nk.FIT[family] - 0.0135)                      # a texel of soft edge inside the patches, whatever the widths
        return shown, scale / 4

    def test_every_pair_is_centred_with_the_gap_and_what_crosses_the_middle_is_on_m_too(self):
        for family in ("jersey", "arm"):
            shown, narrower = self.check_layouts(WIDTHS, family)
            self.assertEqual([shown[n] for n in (17, 71, 88, 11)], [("L", "MR"), ("LM", "R"), ("L", "R"), ("L", "R")])
            self.assertEqual(round(narrower, 3), {"jersey": 1.0, "arm": 1.058}[family])              # 44 is a little too wide for a shoulder

    def test_very_wide_digits_are_drawn_just_narrow_enough_for_the_patches(self):
        """a pair that does not fit narrows all the digits of its kit alike: the widest pair then ends a texel inside the patch"""
        self.assertAlmostEqual(self.check_layouts({**WIDTHS, 4: 50, 7: 48})[1], (50 / 64 + 1 / 64) / (0.683 - 1 / 64), places=5)
        self.assertAlmostEqual(self.check_layouts({**WIDTHS, 4: 41, 7: 40}, "arm")[1], (41 / 64 + 1 / 64) / (0.621 - 1 / 64), places=5)


@unittest.skipIf(Uc is None, "unicorn is not installed")
class EmulatedCentreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jersey = kit_fields()
        cls.arm = kit_fields(family="arm")
        cls.fields = {(0, 1): cls.jersey, (2, 1): cls.arm}      # slot 1 wears a kit with measurements; slot 0 does not

    def test_the_routine_does_what_layout_says(self):
        for family, fields in ((0xC, self.jersey), (0xE, self.arm)):
            for number in range(10, 100):
                cells, saved, fpu = bind(nk.CENTRE_BLOCK, number, family, 1, self.fields)
                want = {cell: (texture(family - 0xC, digit, 1), nk.u_scale(fields), 2.0, offset, True)
                        for digit, on in zip(divmod(number, 10), nk.layout(fields, number)) for cell, offset in on.items()}
                self.assertEqual({c: v for c, v in cells.items() if v[4]}, want, (hex(family), number))
                self.assertEqual(saved, (0x11, 0x22, 0x33, 0x44, STACK - 0x100 + 4 + 16))
                self.assertTrue(fpu)

    def test_single_digits_keep_m_and_offset_zero(self):
        for family in (0xC, 0xD, 0xE):
            for number in range(10):
                cells, saved, fpu = bind(nk.CENTRE_BLOCK, number, family, 1, self.fields)
                self.assertEqual(cells["M"], (texture(family - 0xC, number, 1), 4.0, 2.0, 0.0, True))
                self.assertFalse(cells["L"][4] or cells["R"][4])
                self.assertTrue(fpu)

    def test_the_sleeves_keep_the_games_placing_and_their_neighbours_do_not(self):
        for family, fields, rows in ((0xC, self.jersey, (0, 11)), (0xE, self.arm, (5, 6, 9, 10, 12, 13))):
            for number in (10, 17, 24, 71, 88):
                plain = {"L": (texture(family - 0xC, number // 10, 1), 4.0, 2.0, 0.0, True), "R": (texture(family - 0xC, number % 10, 1), 4.0, 2.0, 0.0, True)}
                for row in nk.SLEEVE_ROWS:
                    cells, saved, fpu = bind(nk.CENTRE_BLOCK, number, family, 1, self.fields, row=row)
                    self.assertEqual({c: v for c, v in cells.items() if v[4]}, plain, (row, number))
                    self.assertEqual(saved, (0x11, 0x22, 0x33, 0x44, STACK - 0x100 + 4 + 16)); self.assertTrue(fpu)
                want = {c: o for on in nk.layout(fields, number) for c, o in on.items()}
                for row in rows:
                    cells, _saved, _fpu = bind(nk.CENTRE_BLOCK, number, family, 1, self.fields, row=row)
                    self.assertEqual({c: v[3] for c, v in cells.items() if v[4]}, want, (row, number))

    def test_kits_without_measurements_and_the_helmet_keep_the_game_placement(self):
        for family, slot in ((0xC, 0), (0xD, 1), (0xE, 0)):
            for number in (10, 11, 17, 19, 71, 81, 88, 100):
                cells, _saved, _fpu = bind(nk.CENTRE_BLOCK, number, family, slot, self.fields)
                tens, ones = divmod(number if number <= 99 else 0, 10)
                self.assertEqual(cells["L"], (texture(family - 0xC, tens, slot), 4.0, 2.0, 0.0, True))
                self.assertEqual(cells["R"], (texture(family - 0xC, ones, slot), 4.0, 2.0, 0.0, True))
                self.assertFalse(cells["M"][4])

    def test_the_older_two_float_shift_of_a_kit_still_works(self):
        old = {d: struct.pack("<2f", -(d + 1) / 64, (d + 2) / 64) + bytes(24) for d in range(10)}
        for number in range(10, 100):
            tens, ones = divmod(number, 10)
            cells, _saved, _fpu = bind(nk.CENTRE_BLOCK, number, 0xC, 1, {(0, 1): old})
            self.assertEqual((cells["L"][3], cells["R"][3]), (struct.unpack("<f", struct.pack("<f", -(tens + 1) / 64))[0],
                                                              struct.unpack("<f", struct.pack("<f", (ones + 2) / 64))[0]))

    def test_missing_pictures(self):
        cells, saved, fpu = bind(nk.CENTRE_BLOCK, 43, 0xC, 1, self.fields, missing=True)
        self.assertEqual((cells["L"], cells["R"]), ((0, 4.0, 2.0, 0.0, True),) * 2)
        self.assertTrue(fpu)


class RealKitTests(unittest.TestCase):
    """The measurements of a real finished kit: the Titans' road digits of a finished disc's 28A0 package (B81_KIT_PACKAGES)."""

    def test_titans(self):
        import os
        path = Path(os.environ.get("B81_KIT_PACKAGES", "none")) / "28A0.IFF"
        if not path.is_file():
            self.skipTest("needs the kit packages, folder in B81_KIT_PACKAGES")
        sys.path.insert(0, str(_REPO_ROOT / "tools"))
        import nfl_txtr as T
        from mod_editor.core import nfl2k5_uniform_art_2026 as U
        package = path.read_bytes(); cs = T.parse_chunks(package)
        pics = {d: U.picture(T.decode_chunk(package, cs[13 + d])[0], cs[13 + d], f"{48 + d}") for d in range(10)}
        fields = nk.record_fields(pics, "jersey")
        self.assertEqual([tuple("".join(sorted(c)) for c in nk.layout(fields, n)) for n in (17, 71, 88)], [("L", "MR"), ("LM", "R"), ("L", "R")])


if __name__ == "__main__":
    unittest.main()
