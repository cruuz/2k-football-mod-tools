"""b81 (12/22): every build must get through all its executable steps in the real order, and so must the address-table generator.

The builds run the real engine without the picture-only options (tools/nfl2k5_dry_build.py): minutes each, about 15 GB of
scratch space. Set NFL2K5_DRY_BUILD_DIR to a scratch folder and NFL2K5_RETAIL_ISO to the retail disc; NFL2K5_DRY_RECIPES may
name build recipes (os.pathsep between them), for the recommended 128 MB build and the 64 MB build."""
import importlib.util
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]
spec = importlib.util.spec_from_file_location("nfl2k5_dry_build", ROOT / "tools/nfl2k5_dry_build.py")
dry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dry)
SCRATCH, RETAIL = os.environ.get("NFL2K5_DRY_BUILD_DIR", ""), os.environ.get("NFL2K5_RETAIL_ISO", "")


class Options(unittest.TestCase):
    def test_the_picture_options_are_plan_fields_and_the_executable_owners_stay_on(self):
        import dataclasses
        names = {f.name for f in dataclasses.fields(dry.mod_build.BuildPlan)}
        self.assertEqual(set(dry.PICTURE_OPTIONS) - names, set())
        full = dry.mod_build.PRESETS["softdrink_experimental"]
        left = dry.without_pictures(full)
        self.assertEqual(set(left), set(full))
        self.assertTrue(left["majestic13"] and left["sim_realism"] and left["hair_styles"])

    def test_the_classic_teams_accept_their_missing_kits_only_after_this_tool_left_them_out(self):
        from unittest import mock
        from mod_editor.core import nfl2k5_classic_teams as classic
        with mock.patch.object(classic, "authored_kits_status", lambda path, retail=None: path):
            with dry.only_code():
                self.assertEqual(classic.authored_kits_status("retail"), "retail")     # nothing left out so far
                for path in ("retail", "foreign"):
                    classic.install_authored_kits(path)
                self.assertEqual(classic.authored_kits_status("retail"), "applied")
                self.assertEqual(classic.authored_kits_status("foreign"), "foreign")   # somebody else's kits still stop it


@unittest.skipUnless(SCRATCH and Path(SCRATCH).is_dir() and Path(RETAIL).is_file(),
                     "needs a scratch folder (NFL2K5_DRY_BUILD_DIR) and the retail disc (NFL2K5_RETAIL_ISO)")
class DryBuilds(unittest.TestCase):
    def check(self, job):
        result = dry.dry_build(Path(RETAIL), Path(SCRATCH), job, progress=lambda *a: None)
        self.assertEqual(result["space"], "applied")
        self.assertEqual(result["light_tables"], "applied" if result["majestic13"] else "retail")

    def test_basic(self):
        self.check("basic")

    def test_advanced(self):
        self.check("advanced")

    def test_experimental(self):
        self.check("experimental")

    def test_recipes(self):
        for recipe in filter(None, os.environ.get("NFL2K5_DRY_RECIPES", "").split(os.pathsep)):
            with self.subTest(recipe=recipe):
                self.check(recipe)

    def test_address_table(self):
        table = dry.dry_table(Path(RETAIL), Path(SCRATCH), dry.mod_build._xbe_bytes(Path(RETAIL)), progress=lambda *a: None)
        self.assertTrue(table["complete"] and table["spans"])


if __name__ == "__main__":
    unittest.main()
