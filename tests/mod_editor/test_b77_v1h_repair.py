"""Pinned native repair, idempotence, scope and refusal checks."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.b77 import v1h_repair as repair

SOURCE = Path(os.environ.get("NFL2K5_V06_XBE", ".scratch/no-v06-input"))


class RefusalTests(unittest.TestCase):
    def test_unknown_input_refuses_before_allocator_or_owner_write(self):
        with patch.object(repair.space, "_seal_scaleout", side_effect=AssertionError("write")):
            with self.assertRaisesRegex(ValueError, "unrecognized"):
                repair.repair(b"not the supplied executable")

    def test_output_never_replaces_different_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "default.xbe"
            repair.write_new(path, b"first")
            repair.write_new(path, b"first")
            with self.assertRaisesRegex(ValueError, "refusing to replace"):
                repair.write_new(path, b"second")
            self.assertEqual(path.read_bytes(), b"first")


@unittest.skipUnless(SOURCE.is_file(), "NFL2K5_V06_XBE must name the private v0.6 executable")
class NativeTests(unittest.TestCase):
    def test_stack_after_era_and_shotgun_repairs_preserves_both_and_replays(self):
        from tools.b77 import v1c_repair, a4_repair
        from mod_editor.core import nfl2k5_stock_books as stock
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        original = SOURCE.read_bytes()
        stacked, _ = v1c_repair.repair_xbe(original)
        allocation = stock.allocation(stacked)
        _kind, weights = stock._installed_kind(XbeImage(stacked), allocation["va"])
        stacked, _ = a4_repair.repair_xbe(stacked, *weights)
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            repair.repair(stacked)
        result, receipt = repair.repair(stacked, reference=original)
        self.assertTrue(receipt["scope"]["outside_scope_identical"])
        self.assertEqual(v1c_repair.repair_xbe(result)[0], result)
        self.assertEqual(a4_repair.repair_xbe(result, *weights)[0], result)
        again, replay = repair.repair(result, reference=original)
        self.assertEqual(again, result)
        self.assertEqual(replay["scope"]["changed_bytes"], 0)

    def test_stacked_foreign_owner_bytes_refuse_even_after_resealing(self):
        from mod_editor.core import nfl2k5_era_rules as era
        original = SOURCE.read_bytes()
        damaged = bytearray(original)
        code, _state = repair.mode.legacy.allocations(original)
        damaged[code["raw"]] ^= 1
        repair.space._seal_scaleout(damaged, repair.space._read_scale_directory(original))
        damaged = era._seal(damaged)
        with self.assertRaisesRegex(ValueError, "mixed or foreign"):
            repair.repair(damaged, reference=original)
        with self.assertRaisesRegex(ValueError, "reference"):
            repair.repair(original, reference=damaged)

    def test_pinned_repair_preserves_f5_and_all_unrelated_reservations(self):
        original = SOURCE.read_bytes()
        result, receipt = repair.repair(original)
        self.assertEqual(repair.sha(result), repair.REPAIRED_SHA256)
        # b780 int2: the spare before the tag follows the current generated MyCareer runtime (as in test_nfl2k5_my_career_mcs);
        # 87 at the beta-77.1 pin, 41 at this v0.6 allocation with the beta-80 runtime (b8 + j23 + n1 + n2)
        # The integrated beta 81 Settings note occupied 12 additional bytes (31); the beta 81 Upgrades table stores its
        # caps as a 100-byte mask instead of the 425-byte table, net of its new strings and save-label hook: 155.
        # 12/24: the MyCareer owner of the closed release head (7d126fd94) leaves 28, with First Person Football 37;
        # 12/27: his first depth place and Sim to Next Appearance leave 35, his own kick meter 33;
        # 12/28: a drafted player's first preseason leaves 18.
        self.assertEqual(receipt["code_padding"], 18)
        self.assertTrue(receipt["scope"]["outside_scope_identical"])
        honors = [r for r in receipt["preserved_reservations"] if r["owner"] == "nfl2k5_honors"]
        self.assertEqual({r["kind"] for r in honors}, {"code", "data"})
        again, replay = repair.repair(result)
        self.assertEqual(again, result)
        self.assertEqual(replay["status"], "already_applied")
        self.assertEqual(replay["scope"]["changed_bytes"], 0)
        damaged = bytearray(original)
        damaged[receipt["code"]["raw"]] ^= 1
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            repair.repair(bytes(damaged))


class PreviousOutputTests(unittest.TestCase):
    def test_outputs_of_earlier_tool_versions_upgrade_to_the_current_owner(self):
        paths = [Path(p) for p in os.environ.get("NFL2K5_V1H_PREVIOUS_XBES", "").split(os.pathsep) if p]
        if not paths or not all(path.is_file() for path in paths):
            self.skipTest("NFL2K5_V1H_PREVIOUS_XBES must name executables written by earlier versions of this tool")
        for path in paths:
            raw = path.read_bytes()
            with self.subTest(path=path.name):
                self.assertIn(repair.sha(raw), repair.PREVIOUS_V06_REPAIRS)
                fixed, receipt = repair.repair(raw)
                self.assertEqual(repair.sha(fixed), repair.REPAIRED_SHA256)
                self.assertTrue(receipt["scope"]["outside_scope_identical"])

    def test_the_previous_pin_is_kept_as_an_accepted_input(self):
        self.assertNotIn(repair.REPAIRED_SHA256, repair.PREVIOUS_V06_REPAIRS)
        for value in (repair.V06_SHA256, repair.REPAIRED_SHA256, *repair.PREVIOUS_V06_REPAIRS):
            self.assertRegex(value, r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
