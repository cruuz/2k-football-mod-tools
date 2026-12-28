"""beta-82 Majestic 13 light rig owner (nfl2k5_majestic13_rig): one late allocator owner and three selector hooks.

The behaviour in game terms (which table the selector installs for which row) is in test_b82_majestic13_light_rig.py;
this file covers the owner itself: the frozen values, the page, the hooks, recognition, idempotence, revert, the
allocator append, the Modern colour companion, reservations, and the case without the scale-out allocator.
"""
from __future__ import annotations

import json
import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from capstone import CS_ARCH_X86, CS_MODE_32, Cs
except Exception:  # noqa: BLE001
    Cs = None

RETAIL_XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE", ""))
MANIFEST = ROOT / "data/nfl2k5_cave_reservations.json"
HOOKS = {0x64202: "6810774e00", 0x64256: "b9f0754e00", 0x642BD: "b9d0744e00"}


def _image(payload):
    from mod_editor.core.nfl2k5_cave_oracle import XbeImage
    return XbeImage(payload)


def _poke(payload, va, data):
    out = bytearray(payload)
    at = _image(payload).offset(va, len(data))
    out[at:at + len(data)] = data
    return bytes(out)


@unittest.skipUnless(RETAIL_XBE.is_file(), "needs the retail default.xbe: set NFL2K5_RETAIL_XBE")
class Majestic13RigOwner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import (nfl2k5_contract_college_guard as small_owner, nfl2k5_majestic13_rig as rig,
                                     nfl2k5_majestic13_xbe as sites, nfl2k5_modern_color as colour, nfl2k5_xbe_space as space)
        cls.rig, cls.sites, cls.colour, cls.space = rig, sites, colour, space
        cls.retail = RETAIL_XBE.read_bytes()
        cls.base = sites.apply(space.apply(cls.retail, small_owner.REQUESTS, scaleout=True)[0])[0]
        cls.applied, cls.receipt = rig.apply(cls.base)
        cls.alloc = rig.allocation(cls.applied)

    # --- the frozen values -------------------------------------------------------------------------------------
    def test_the_frozen_tables_are_modern_colours_default_output_byte_for_byte(self):
        image = _image(self.retail)
        for name, va, _off, frame, rig_hex in self.rig.TABLES:
            retail = image.read(va, 0x120)
            self.assertEqual(self.rig.frame_digest(retail), frame, name)
            wanted = self.colour.modern_table(retail, None)       # the release recipe's settings are the defaults
            self.assertEqual(self.rig.compose_table(retail, rig_hex), wanted, name)
            self.assertEqual(self.rig.MODERN_COLOR_NAMES[name],
                             next(n for n, v, _d in self.colour.LIGHT_TABLES if v == va))

    def test_modern_colour_never_changes_a_tables_frame(self):
        custom = self.colour.default_settings()
        custom["values"]["master.strength"] = 1.0
        image = _image(self.retail)
        for name, va, _off, frame, rig_hex in self.rig.TABLES:
            retail = image.read(va, 0x120)
            for settings in (None, custom):
                graded = self.colour.modern_table(retail, settings)
                self.assertEqual(self.rig.frame_digest(graded), frame, name)
                self.assertEqual(self.rig.compose_table(graded, rig_hex), self.rig.compose_table(retail, rig_hex), name)

    def test_the_fields_are_the_ones_modern_colour_writes(self):
        image = _image(self.retail)
        fields = self.rig.rig_fields()
        for _name, va, _off, _frame, _rig in self.rig.TABLES:
            retail = image.read(va, 0x120)
            graded = self.colour.modern_table(retail, None)
            changed = {i for i in range(0x120) if retail[i] != graded[i]}
            covered = {i for off, size in fields for i in range(off, off + size)}
            self.assertLessEqual(changed, covered)

    # --- the page and the hooks -------------------------------------------------------------------------------
    def test_the_page_holds_the_code_the_name_and_three_aligned_tables(self):
        va = self.alloc["va"]
        self.assertEqual((self.alloc["size"], va % 16), (self.rig.CODE_SIZE, 0))
        page = _image(self.applied).read(va, self.rig.CODE_SIZE)
        self.assertEqual(page[self.rig.NAME_OFF:self.rig.NAME_OFF + 24], "Majestic 13".encode("utf-16le") + b"\0\0")
        tables = self.rig.composed_tables(self.base)
        for name, _va, off, _frame, _rig in self.rig.TABLES:
            self.assertEqual((va + off) % 16, 0, name)                    # 0x63E60 copies with movaps
            self.assertEqual(page[off:off + 0x120], tables[name], name)

    def test_the_hooks_call_the_three_stubs(self):
        image = _image(self.applied)
        stubs = {0x64202: self.rig.AFTERNOON_OFF, 0x64256: self.rig.DAY_OFF, 0x642BD: self.rig.NIGHT_OFF}
        for va, retail in HOOKS.items():
            self.assertEqual(_image(self.base).read(va, 5).hex(), retail)
            site = image.read(va, 5)
            self.assertEqual(site[0], 0xE8)
            self.assertEqual(va + 5 + struct.unpack("<i", site[1:])[0], self.alloc["va"] + stubs[va], hex(va))

    @unittest.skipUnless(Cs is not None, "capstone not present")
    def test_the_stub_code_reads(self):
        md = Cs(CS_ARCH_X86, CS_MODE_32)
        va = self.alloc["va"]
        page = _image(self.applied).read(va, self.rig.CODE_SIZE)
        text = lambda off, n: [f"{i.mnemonic} {i.op_str}".strip() for i in md.disasm(page[off:off + n], va + off)]
        self.assertEqual(text(0, 18), ["call 0x77460", "mov ecx, dword ptr [eax]", f"mov edx, {va + 0x80:#x}",
                                       "call 0x30cf0", "ret"])
        self.assertEqual(text(0x20, 24), [f"call {va:#x}", "test eax, eax", "mov eax, 0x4e7710", f"je {va + 0x33:#x}",
                                          f"mov eax, {va + 0x220:#x}", "xchg dword ptr [esp], eax", "jmp eax"])
        for off, retail, table in ((0x40, 0x4E75F0, 0x100), (0x60, 0x4E74D0, 0x340)):
            self.assertEqual(text(off, 20), [f"call {va:#x}", "test eax, eax", f"mov ecx, {retail:#x}",
                                             f"je {va + off + 19:#x}", f"mov ecx, {va + table:#x}", "ret"])

    # --- states -------------------------------------------------------------------------------------------------
    def test_status_retail_applied_and_the_receipt(self):
        self.assertEqual(self.rig.status(self.base), "retail")
        self.assertEqual(self.rig.status(self.applied), "applied")
        self.assertEqual(self.rig.verify(self.applied)["state"], "applied")
        self.assertEqual(self.receipt["code_va"], hex(self.alloc["va"]))
        self.assertEqual([e["va"] for e in self.receipt["edits"]][1:], [hex(va) for va in HOOKS])
        self.assertFalse(self.receipt["runtime_witnessed"])

    def test_apply_is_idempotent_and_revert_then_apply_returns_the_same_bytes(self):
        again, receipt = self.rig.apply(self.applied)
        self.assertEqual(again, self.applied)
        self.assertTrue(receipt["already_applied"])
        reverted, _ = self.rig.revert(self.applied)
        self.assertEqual(self.rig.status(reverted), "retail")
        for va, retail in HOOKS.items():
            self.assertEqual(_image(reverted).read(va, 5).hex(), retail)
        self.assertEqual(self.rig.apply(reverted)[0], self.applied)

    def test_the_append_moves_no_allocation(self):
        before = self.space.layout(self.base)["allocations"]
        after = self.space.layout(self.applied)["allocations"]
        self.assertTrue(all(row in after for row in before))
        self.assertEqual([r["owner"] for r in after if r not in before], [self.rig.OWNER])
        self.assertIn(self.rig.OWNER, self.space.LATE_OWNERS)
        self.assertEqual(self.rig.REQUESTS, ((self.rig.OWNER, "code", self.rig.CODE_SIZE, 16),))

    def test_every_section_digest_verifies(self):
        from mod_editor.core import nfl2k5_bump_strength as strength
        for section in strength._sections(self.applied):
            self.assertEqual(strength.section_digest(self.applied, section), section.stored_digest, section.index)

    def test_refusals(self):
        with self.assertRaises(ValueError):                       # the venue's sites must be in place
            self.rig.apply(self.space.apply(self.retail, (), scaleout=True)[0])
        with self.assertRaises(ValueError):                       # no scale-out allocator
            self.rig.apply(self.sites.apply(self.retail)[0])
        self.assertFalse(self.rig.can_install(self.sites.apply(self.retail)[0]))
        for va in HOOKS:                                          # a foreign hook
            flipped = _poke(self.applied, va + 1, bytes([_image(self.applied).read(va + 1, 1)[0] ^ 1]))
            self.assertEqual(self.rig.status(flipped), "foreign", hex(va))
            self.assertFalse(self.rig.selector_companion(flipped))
            self.assertEqual(self.colour.xbe_status(flipped), "foreign", hex(va))
            with self.assertRaises(ValueError):
                self.rig.apply(flipped)
        page = self.alloc["va"] + 0x110                           # a foreign table byte in the page
        self.assertEqual(self.rig.status(_poke(self.applied, page, b"\x01")), "foreign")
        frame = 0x4E75F0 + 0x14                                   # another owner changed a table's light count
        self.assertEqual(self.rig.status(_poke(self.base, frame, b"\x02")), "foreign")
        selector = 0x641C0 + 0x10                                 # another owner changed the selector
        self.assertEqual(self.rig.status(_poke(self.applied, selector, b"\x90")), "foreign")

    def test_modern_colour_reads_its_own_state_beside_the_rig(self):
        self.assertFalse(self.rig.selector_companion(self.base))      # nothing to accept on a retail selector
        self.assertTrue(self.rig.selector_companion(self.applied))
        self.assertEqual(self.colour.xbe_status(self.applied), "retail")
        coloured, _ = self.colour.apply(self.applied, enabled=True)
        self.assertEqual((self.colour.xbe_status(coloured), self.rig.status(coloured)), ("applied", "applied"))
        plain, _ = self.colour.apply(coloured, enabled=False)
        self.assertEqual(plain, self.applied)

    # --- reservations -------------------------------------------------------------------------------------------
    def test_reservations_are_the_page_and_the_three_hooks(self):
        rows = self.rig.reservations(self.applied)
        self.assertEqual({r["owner"] for r in rows}, {self.rig.OWNER})
        spans = sorted((int(r["start"], 16), r["size"]) for r in rows)
        self.assertIn((self.alloc["va"], self.rig.CODE_SIZE), spans)
        for va in HOOKS:
            self.assertIn((va, 5), spans)
        with self.assertRaises(ValueError):
            self.rig.reservations(self.base)

    def test_the_hook_sites_are_free_in_the_cave_reservation_manifest_or_this_owners(self):
        """Before the inventory is regenerated the three hooks are free; after it they are this owner's. The
        page lies in the allocator's grown pool, which the inventory lists as the allocator's own."""
        spans = json.loads(MANIFEST.read_text(encoding="utf-8"))["spans"]
        self.assertGreater(len(spans), 1000)
        for va in HOOKS:
            hits = [(s["start"], s["owner"]) for s in spans
                    if int(s["start"], 16) < va + 5 and va < int(s["end"], 16) and s["owner"] != self.rig.OWNER]
            if va == 0x64256:      # b81: the stadium light keeps this load in its own branch when both are on (test_b81_light_with_majestic13)
                hits = [row for row in hits if row[1] != "nfl2k5_stadium_sun"]
            self.assertEqual(hits, [], hex(va))

    # --- the venue step without the scale-out allocator ---------------------------------------------------------
    def test_without_the_scale_out_the_venue_keeps_its_sites_and_says_the_rig_is_left_out(self):
        from mod_editor.core import nfl2k5_majestic13_venue as venue
        executable, receipt = venue.executable_edits(self.retail)
        self.assertEqual((self.sites.status(executable), self.rig.status(executable)), ("applied", "retail"))
        self.assertEqual(executable, self.sites.apply(self.retail)[0])
        self.assertEqual(receipt["light_rig"]["state"], "not installed")
        self.assertEqual(len(receipt["log"]), 1)
        self.assertIn("light rig", receipt["log"][0])
        executable, receipt = venue.executable_edits(self.space.apply(self.retail, (), scaleout=True)[0])
        self.assertEqual((receipt["light_rig"]["state"], self.rig.status(executable)), ("applied", "applied"))
        self.assertNotIn("log", receipt)


if __name__ == "__main__":
    unittest.main()
