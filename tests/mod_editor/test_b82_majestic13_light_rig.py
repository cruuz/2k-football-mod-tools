"""beta-82 Majestic 13: the venue's light rig must not depend on Modern colour and lighting (HANDOFF_B82 7c).

Majestic 13 takes the open-roof light rule, whose three tables (day 0x4E75F0, afternoon 0x4E7710, night/rain/snow
0x4E74D0) nfl2k5_modern_color rewrites. Every Majestic 13 image seen in game was a release-recipe build (Modern colour
on, default settings), so that is the venue's look. These tests run the game's own light selector (0x641C0, up to the
installer 0xF2360) in Unicorn on executables made through the product path (nfl2k5_majestic13_venue.executable_edits,
the build's call; nfl2k5_modern_color.apply, the colour step that runs before it) and read the table it installs:

- Majestic 13 on, Modern colour off: the venue gets the recipe's rig (fails before the light-rig owner: retail's).
- Both on: the rig is installed once (re-running either step changes nothing), Modern colour still reads applied, and a
  custom colour grade moves Texas/Reliant but not Majestic 13 (fails before: no owner, Majestic follows the grade).
- Modern colour on alone: byte-identical to beta 81 (5f1937ea1's nfl2k5_modern_color.apply on the retail executable).
- Every other venue gets exactly the table it gets without Majestic 13.
"""
from __future__ import annotations

import hashlib
import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    import unicorn  # noqa: F401
except Exception:  # noqa: BLE001
    unicorn = None

RETAIL_XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE", ""))
# nfl2k5_modern_color.apply(retail, enabled=True) with OVERHEAD_CALM (12/23; before it, from 5f1937ea1, 1f41adac7695...)
BETA81_MODERN_COLOR_SHA256 = "15206b93d80b89cca609842eb5d83e4d2ceae5d58387854074fb44c0ae0e2aa8"
RETAIL_TABLE = {"day": 0x4E75F0, "afternoon": 0x4E7710, "night": 0x4E74D0}
MODERN_NAME = {"day": "alt_day", "afternoon": "alt_dynamic", "night": "night_indoor"}
TOD = {"day": 0, "afternoon": 1, "night": 2}
INSTALLED_PTR, BUFFER = 0xB34774, 0xB34650
SUN = (0.25, -0.5, 0.75, 1.0)          # what the stubbed sun-direction call (0x98D20) returns
INSTALLER = 0xF2360


def _image(payload):
    from mod_editor.core.nfl2k5_cave_oracle import XbeImage
    return XbeImage(payload)


def run_selector(payload, name, *, tod=0, roof=1, rain=False, snow=False):
    """Run the light selector for a stadium row named ``name`` until it jumps to the installer. Returns (ecx, the 0x120
    bytes ecx points at, [0xB34774], callee-saved registers kept)."""
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
    from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDI,
                                   UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP)
    from mod_editor.core.nfl2k5_bump_strength import _sections
    mu = Uc(UC_ARCH_X86, UC_MODE_32)
    mu.mem_map(0x10000, 0x1800000 - 0x10000)
    mu.mem_map(0x1800000, 0x100000)
    for s in _sections(payload):
        mu.mem_write(s.virtual_address, payload[s.raw_offset:s.raw_offset + s.raw_size])
    row, text, vector, stack = 0x1800000, 0x1800100, 0x1800200, 0x18F0000
    mu.mem_write(row, struct.pack("<I", text))
    mu.mem_write(row + 0x18, struct.pack("<I", roof))
    mu.mem_write(text, name.encode("utf-16le") + b"\0\0")
    mu.mem_write(vector, struct.pack("<4f", *SUN))
    mu.mem_write(0xE5FE64, struct.pack("<I", row))           # 0x77460 returns [0xE5FE64]
    mu.mem_write(0xE60184, struct.pack("<I", tod))           # 0xE3130 / 0xE3140 read the time of day here
    stubs = {0x61B00: int(rain), 0x61B30: int(snow), 0x77BE0: int(rain), 0x77BB0: int(snow), 0x98D20: vector}

    def hook(uc, address, _size, _data):
        if address in stubs:
            esp = uc.reg_read(UC_X86_REG_ESP)
            uc.reg_write(UC_X86_REG_EAX, stubs[address])
            uc.reg_write(UC_X86_REG_EIP, struct.unpack("<I", uc.mem_read(esp, 4))[0])
            uc.reg_write(UC_X86_REG_ESP, esp + 4)
    for address in stubs:
        mu.hook_add(UC_HOOK_CODE, hook, begin=address, end=address)
    mu.mem_write(stack, struct.pack("<I", 0xDEAD0000))
    mu.reg_write(UC_X86_REG_ESP, stack)
    saved = {UC_X86_REG_EBX: 0x1111, UC_X86_REG_ESI: 0x2222, UC_X86_REG_EDI: 0x3333, UC_X86_REG_EBP: 0x4444}
    for reg, value in saved.items():
        mu.reg_write(reg, value)
    mu.emu_start(0x641C0, INSTALLER, count=200000)
    assert mu.reg_read(UC_X86_REG_EIP) == INSTALLER, hex(mu.reg_read(UC_X86_REG_EIP))
    ecx = mu.reg_read(UC_X86_REG_ECX)
    kept = all(mu.reg_read(reg) == value for reg, value in saved.items()) and mu.reg_read(UC_X86_REG_ESP) == stack
    return ecx, bytes(mu.mem_read(ecx, 0x120)), struct.unpack("<I", mu.mem_read(INSTALLED_PTR, 4))[0], kept


@unittest.skipUnless(RETAIL_XBE.is_file(), "needs the retail default.xbe: set NFL2K5_RETAIL_XBE")
@unittest.skipIf(unicorn is None, "unicorn not present")
class Majestic13LightRig(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_majestic13_venue as venue, nfl2k5_modern_color as colour
        cls.venue, cls.colour = venue, colour
        cls.retail = RETAIL_XBE.read_bytes()
        image = _image(cls.retail)
        cls.retail_tables = {tod: image.read(va, 0x120) for tod, va in RETAIL_TABLE.items()}
        # the release recipe's look: Modern colour's default (Broadcast) settings, the recipe's own
        cls.recipe = {tod: colour.modern_table(table, None) for tod, table in cls.retail_tables.items()}
        cls.custom = colour.default_settings()
        cls.custom["values"]["master.strength"] = 1.0
        # every preset that offers Majestic 13 builds the scale-out allocator before the venue step (one small owner
        # stands in for the build's own); Modern colour runs before the venue step, as in mod_build._build
        from mod_editor.core import nfl2k5_xbe_space as space, nfl2k5_contract_college_guard as small_owner
        cls.base = space.apply(cls.retail, small_owner.REQUESTS, scaleout=True)[0]
        cls.majestic_only = venue.executable_edits(cls.base)[0]
        cls.coloured_base = colour.apply(cls.base, enabled=True)[0]
        cls.coloured = colour.apply(cls.retail, enabled=True)[0]
        cls.both = venue.executable_edits(cls.coloured_base)[0]
        cls.custom_coloured = colour.apply(cls.base, enabled=True, settings=cls.custom)[0]
        cls.custom_both = venue.executable_edits(cls.custom_coloured)[0]

    def assert_table(self, payload, name, tod, wanted, **weather):
        ecx, table, installed, kept = run_selector(payload, name, tod=TOD[tod], **weather)
        self.assertTrue(kept, "ebx, esi, edi, ebp and the stack are kept")
        self.assertEqual(installed, ecx)
        if tod == "afternoon":       # the game copies the table to 0xB34650 and points its key light at the sun
            self.assertEqual(ecx, BUFFER)
            self.assertEqual(table[0x30:0x40], struct.pack("<4f", *(-v for v in SUN)))
            table, wanted = table[:0x30] + table[0x40:], wanted[:0x30] + wanted[0x40:]
        self.assertEqual(table.hex(), wanted.hex(), (name, tod, weather))

    # --- the gap ----------------------------------------------------------------------------------------------------
    def test_majestic_without_modern_colour_gets_the_recipe_rig(self):
        for tod in ("day", "afternoon", "night"):
            with self.subTest(tod=tod):
                self.assert_table(self.majestic_only, "Majestic 13", tod, self.recipe[tod])
        for weather in ({"rain": True}, {"snow": True}):
            with self.subTest(**weather):
                self.assert_table(self.majestic_only, "Majestic 13", "day", self.recipe["night"], **weather)

    def test_majestic_looks_the_same_with_modern_colour_on(self):
        for tod in ("day", "afternoon", "night"):
            with self.subTest(tod=tod):
                self.assert_table(self.both, "Majestic 13", tod, self.recipe[tod])

    def test_a_custom_colour_grade_moves_texas_and_reliant_but_not_majestic(self):
        for tod in ("day", "afternoon", "night"):
            graded = self.colour.modern_table(self.retail_tables[tod], self.custom)
            self.assertNotEqual(graded, self.recipe[tod])
            with self.subTest(tod=tod):
                self.assert_table(self.custom_both, "Majestic 13", tod, self.recipe[tod])
                self.assert_table(self.custom_both, "Reliant Stadium", tod, graded)
                self.assert_table(self.custom_both, "Texas Stadium", tod, graded)

    # --- both on: one install -------------------------------------------------------------------------------------
    def test_both_on_the_rig_is_installed_once(self):
        from mod_editor.core import nfl2k5_xbe_space as space
        rows = [r for r in space.layout(self.both)["allocations"] if r["owner"] == "nfl2k5_majestic13_rig"]
        self.assertEqual(len(rows), 1, "one rig allocation")
        image = _image(self.both)
        for va in (0x64202, 0x64256, 0x642BD):
            site = image.read(va, 5)
            self.assertEqual(site[0], 0xE8, hex(va))
            target = va + 5 + struct.unpack("<i", site[1:])[0]
            self.assertTrue(rows[0]["va"] <= target < rows[0]["va"] + rows[0]["size"], hex(va))
        self.assertEqual(self.venue.executable_edits(self.both)[0], self.both)         # the step again: nothing
        self.assertEqual(self.colour.apply(self.both, enabled=True)[0], self.both)       # the colour step again: nothing
        self.assertEqual(self.colour.xbe_status(self.both), "applied")
        self.assertEqual(self.colour.verify(self.both, enabled=True)["state"], "applied")

    def test_modern_colour_after_the_venue_gives_the_same_executable(self):
        """A source that already carries the venue (an update) is graded with the venue's hooks in place."""
        later = self.colour.apply(self.majestic_only, enabled=True)[0]
        self.assertEqual(self.colour.xbe_status(later), "applied")
        for tod in ("day", "afternoon", "night"):
            with self.subTest(tod=tod):
                self.assert_table(later, "Majestic 13", tod, self.recipe[tod])
                self.assert_table(later, "Reliant Stadium", tod, self.recipe[tod])

    # --- beta 81 does not move ------------------------------------------------------------------------------------
    def test_modern_colour_alone_is_byte_identical_to_beta81(self):
        """Beta 82 moves the snow fog's start and end; with that one row as before, every byte is beta 81's."""
        mc, image, data = self.colour, _image(self.coloured), bytearray(self.coloured)
        at = image.offset(mc.SNOW_FOG[1], mc.FOG_SIZE)
        self.assertEqual(bytes(data[at:at + mc.FOG_SIZE]), mc.modern_fog(rig="snow"))
        data[at:at + mc.FOG_SIZE] = mc.RETAIL_SNOW_FOG
        for s in mc._sections(data):
            if s.header_offset == image.section(mc.SNOW_FOG[1]).header:
                data[s.header_offset + 36:s.header_offset + 56] = mc.section_digest(data, s)
        self.assertEqual(hashlib.sha256(data).hexdigest(), BETA81_MODERN_COLOR_SHA256)

    def test_every_other_venue_gets_the_table_it_gets_without_majestic(self):
        cases = [("Texas Stadium", 1), ("Reliant Stadium", 1), ("AT&T Stadium", 1), ("AT&T Stadium", 0),
                 ("Alien Arena", 1), ("Lambeau Field", 0)]
        for payload, base in ((self.majestic_only, self.base), (self.both, self.coloured_base)):
            for name, roof in cases:
                for tod in ("day", "afternoon", "night"):
                    for weather in ({}, {"rain": True}):
                        with self.subTest(name=name, roof=roof, tod=tod, **weather):
                            got = run_selector(payload, name, tod=TOD[tod], roof=roof, **weather)
                            want = run_selector(base, name, tod=TOD[tod], roof=roof, **weather)
                            self.assertEqual(got, want)


if __name__ == "__main__":
    unittest.main()
