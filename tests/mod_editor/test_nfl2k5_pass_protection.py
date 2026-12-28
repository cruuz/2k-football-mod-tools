"""Pass-protection writer: exact bytes, replay, refusal and the build plan. No game boot, no disc build.

The pinned USA retail default.xbe is read from NFL2K5_RETAIL_EXTRACTION (skipped when absent).
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_pass_protection as pp
from mod_editor.core import nfl2k5_pass_protection_code as assembly
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe, repin_edit


class TemplateTests(unittest.TestCase):
    def test_template_constants_and_size(self):
        code = pp.code_for(0x14F0000)
        self.assertEqual(len(code), pp.CODE_SIZE)
        self.assertLessEqual(assembly.LABELS["code_end"], pp.CODE_SIZE)
        for label, value in (("k_base", pp.DELAY_BASE), ("k_slope", pp.DELAY_SLOPE),
                             ("k_min", pp.DELAY_MIN), ("k_max", pp.DELAY_MAX),
                             ("k_floor", 1.0 - pp.DELAY_SPREAD), ("k_scale", 2.0 * pp.DELAY_SPREAD / 65535.0)):
            self.assertAlmostEqual(struct.unpack_from("<f", code, assembly.LABELS[label])[0], value, places=6)
            self.assertAlmostEqual(struct.unpack_from("<f", assembly.CODE, assembly.LABELS[label])[0], value, places=6,
                                   msg=label)
        self.assertLess(pp.DELAY_MIN, pp.DELAY_BASE)
        self.assertLess(pp.DELAY_BASE, pp.DELAY_MAX)

    def test_calls_are_relocated(self):
        va = 0x14F0000
        code = pp.code_for(va)
        for off, kind, symbol, _value in assembly.RELOCATIONS:
            if kind == 2:
                target = va + off + 4 + struct.unpack_from("<i", code, off)[0]
                self.assertEqual(target, pp.SYMBOLS[symbol])

    def test_site_shape(self):
        va = 0x14F0000
        name, at, before, after = pp.sites(va)[0]
        self.assertEqual(name, "pass_delay")
        self.assertEqual(at, 0x233162)
        self.assertEqual(before, bytes.fromhex("c744241800000000"))
        self.assertEqual(after[0], 0xE8)
        self.assertEqual(at + 5 + struct.unpack_from("<i", after, 1)[0], va + assembly.LABELS["pass_delay"])
        self.assertEqual(after[5:], b"\x90" * (len(before) - 5))


class WriterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.final, cls.receipt = pp.apply(cls.retail)

    def test_sites_code_and_receipt(self):
        self.assertEqual(pp.status(self.retail), "retail")
        self.assertEqual(pp.status(self.final), "applied")
        image = XbeImage(self.final)
        code = pp.allocation(self.final)["va"]
        self.assertEqual(image.read(code, pp.CODE_SIZE), pp.code_for(code))
        for _name, at, _before, after in pp.sites(code):
            self.assertEqual(image.read(at, len(after)), after)
        # the pass start roll reads this owner's k_min now (b81 I38); the run shed constant keeps every retail byte
        self.assertEqual(image.read(0x230396, 2), bytes.fromhex("d805"))
        self.assertEqual(struct.unpack("<I", image.read(0x230398, 4))[0], code + assembly.LABELS["k_min"])
        self.assertAlmostEqual(struct.unpack_from("<f", pp.code_for(code), assembly.LABELS["k_min"])[0],
                               pp.START_BONUS, places=6)
        self.assertEqual(image.read(0x23317A, 8), bytes.fromhex("c7442418cdcc4c3d"))
        self.assertEqual(image.read(0x4E696C, 4), struct.pack("<f", 0.25))
        self.assertEqual(self.receipt["runtime_witnessed"], False)
        self.assertEqual({e["label"] for e in self.receipt["edits"]},
                         {"pass_delay", "pass_start_bonus"} | {name for name, *_ in pp.SIM_EDITS}
                         | {name for name, *_ in pp.SIM_HOOKS})
        self.assertEqual(space.status(self.final), "applied")

    def test_only_owned_bytes_change_in_text_and_rdata(self):
        a, b = XbeImage(self.retail), XbeImage(self.final)
        allowed = set()
        for _name, at, before, _after in pp.sites(pp.allocation(self.final)["va"]) + pp.sim_sites(pp.allocation(self.final)["va"]):
            allowed.update(range(at, at + len(before)))
        for name in (".text", ".rdata"):
            section = next(s for s in a.sections if s.name == name)
            x, y = a.read(section.start, section.raw_size), b.read(section.start, section.raw_size)
            changed = [section.start + i for i in range(len(x)) if x[i] != y[i]]
            self.assertLessEqual(set(changed), allowed, name)
            if name == ".rdata":
                expected = set()
                for _n, at, before, after in pp.sim_sites(pp.allocation(self.final)["va"]):
                    if section.start <= at < section.start + section.raw_size:
                        expected.update(at + i for i, (p, q) in enumerate(zip(before, after)) if p != q)
                self.assertEqual(set(changed), expected)
            self.assertTrue(changed, name)

    def test_start_bonus_upgrades_an_older_install(self):
        """b81 I38: an install from before this release (hook + code applied, start operand retail) reads as applied
        and apply() rewrites only that operand."""
        from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest
        image = XbeImage(self.final)
        off = image.offset(0x230398, 4)
        assert image.read(0x230398, 4) != struct.pack("<I", 0x004E696C)
        buf = bytearray(self.final)
        buf[off:off + 4] = struct.pack("<I", 0x004E696C)
        for section in _sections(buf):
            buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
        older = bytes(buf)
        self.assertEqual(pp.status(older), "applied")
        self.assertEqual(pp.start_bonus_state(older), "retail")
        fixed, receipt = pp.apply(older)
        self.assertEqual(receipt["status"], "applied")
        self.assertEqual([e["label"] for e in receipt["edits"]], ["pass_start_bonus"])
        self.assertEqual(receipt["changed_bytes"], 24)
        self.assertEqual(pp.status(fixed), "applied")
        self.assertEqual(pp.start_bonus_state(fixed), "applied")
        self.assertEqual(XbeImage(fixed).read(0x230398, 4), image.read(0x230398, 4))
        self.assertEqual(pp.apply(fixed)[1]["status"], "already_applied")

    def test_replay_and_foreign_refusal_before_mutation(self):
        again, receipt = pp.apply(self.final)
        self.assertEqual(again, self.final)
        self.assertEqual(receipt["status"], "already_applied")
        code = pp.allocation(self.final)["va"]
        for label, (va, content) in {"hook": (0x233163, struct.pack("<i", 0)),
                                     "code": (code + 3, b"\x90"),
                                     "shed decision": (0x2330D6, b"\x90"),
                                     "shed entry": (0x233041, b"\x90"),
                                     "simulated pass block": (0x108430, b"\x90"),
                                     "simulated sacker draw": (0x103800, b"\x90"),
                                     "simulated category weights": (0x514E51, b"\x90"),
                                     # b81 I38: the start roll that holds the pass start operand
                                     "start roll opcode": (0x230396, b"\x90\x90"),
                                     "start roll tail": (0x2303C8, b"\x90")}.items():
            bad = repin_edit(self.final, va, content)
            self.assertEqual(pp.status(bad), "foreign", label)
            with self.assertRaises(pp.PassProtectionError):
                pp.apply(bad)
        half = repin_edit(self.retail, 0x233162, bytes.fromhex("e80000000090909000"))
        self.assertEqual(pp.status(half), "foreign")

    def test_start_roll_is_guarded_on_a_retail_image_too(self):
        # b81 I38 fail-first: before the guard on 0x230320 an overwritten fadd opcode beside the start operand
        # still read "retail", so apply() would have built on a foreign start roll.
        for label, va, content in (("opcode", 0x230396, b"\x90\x90"), ("operand", 0x230398, b"\x00\x00\x00\x00"),
                                   ("next instruction", 0x23039C, b"\x90")):
            bad = repin_edit(self.retail, va, content)
            self.assertEqual(pp.status(bad), "foreign", label)
            with self.assertRaises(pp.PassProtectionError, msg=label):
                pp.apply(bad)

    def test_start_bonus_state_on_retail_and_foreign_images(self):
        # b81 I38 fail-first: the public helper raised "Missing or foreign pass-protection allocation" on retail
        self.assertEqual(pp.start_bonus_state(self.retail), "retail")
        self.assertEqual(pp.start_bonus_state(self.final), "applied")
        self.assertEqual(pp.start_bonus_state(repin_edit(self.retail, 0x230398, b"\x01\x02\x03\x04")), "foreign")
        self.assertEqual(pp.start_bonus_state(repin_edit(self.final, 0x230398, b"\x01\x02\x03\x04")), "foreign")

    def test_shipped_text_names_no_person_or_scratch_path(self):
        # the patterns are split so this file does not name the owner or a host path itself
        banned = ("No" "ah", "/ho" "me/", "/me" "dia/", "/tm" "p/", "B8" "1/")
        for path in (Path(pp.__file__), ROOT / "tools" / "nfl2k5_pass_protection.S"):
            if path.exists():
                text = path.read_text()
                for needle in banned:
                    self.assertNotIn(needle, text, (path.name, needle))


class PlanTests(unittest.TestCase):
    def test_presets_and_validation(self):
        from mod_editor.core import mod_build
        self.assertFalse(mod_build.PRESETS["softdrink_basic"]["pass_protection"])
        self.assertTrue(mod_build.PRESETS["softdrink_advanced"]["pass_protection"])
        self.assertTrue(mod_build.PRESETS["softdrink_experimental"]["pass_protection"])
        self.assertFalse(mod_build.BuildPlan.__dataclass_fields__["pass_protection"].default)

    def test_feature_key_and_studio_option(self):
        from mod_editor.core import nfl2k5_build_settings as settings
        self.assertIn("pass_protection", settings.FEATURE_KEYS)
        text = (ROOT / "mod_editor/gui/build_panel_qt.py").read_text(encoding="utf-8")
        self.assertIn('("pass_protection", _pass_protection.BUILD_CAPTION, _pass_protection.HELP_TEXT)', text)

    def test_late_owner_sits_before_the_module_loader(self):
        # b778-xs1: the module loader must stay the last late owner. Pass protection follows every other
        # b778 owner (pi1's practice injuries included) and comes immediately before the loader.
        self.assertEqual(space.LATE_OWNERS[:space.LATE_OWNERS.index("nfl2k5_module_loader") + 1][-1], "nfl2k5_module_loader")
        self.assertEqual(space.LATE_OWNERS[:space.LATE_OWNERS.index("nfl2k5_module_loader") + 1][-3], pp.OWNER)
        self.assertEqual(space.LATE_OWNERS[:space.LATE_OWNERS.index("nfl2k5_module_loader") + 1][-2], "nfl2k5_pass_rush_stats")  # b779-st1: right after pass protection
        owners = list(space.LATE_OWNERS)
        self.assertLess(owners.index("nfl2k5_practice_injuries"), owners.index(pp.OWNER))
        self.assertLess(owners.index("nfl2k5_run_blocking"), owners.index(pp.OWNER))


if __name__ == "__main__":
    unittest.main()
