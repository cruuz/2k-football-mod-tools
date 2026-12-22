"""b81 (12/22): Majestic 13's light tables are the last allocation of a build. The address-table regeneration of 75957ed93
stopped at "During CPU kicker range: appending the owner would move an existing allocation": the venue's step had placed
them before the kicker range, the fourth-down field goal and the simulated-outcomes owners."""
import inspect
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]
from mod_editor.core import mod_build, nfl2k5_majestic13_rig as rig, nfl2k5_majestic13_venue as venue
from mod_editor.core import nfl2k5_majestic13_xbe as sites, nfl2k5_xbe_space as space

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XBE") or "/nonexistent")


class Order(unittest.TestCase):
    def test_no_executable_owner_is_installed_after_the_light_tables(self):
        source = inspect.getsource(mod_build._build)
        at = source.index("_apply_majestic13_rig_in_place(target")
        self.assertEqual(source.count("_apply_majestic13_rig_in_place("), 1)
        self.assertLess(source.index('_optional(receipt, target, progress, "majestic13")'), at)
        self.assertIn("light_rig=False", source[:at])
        self.assertLess(at, source.index("_compact_build_disc(target", at))
        later = [word for word in source[at + 10:].split() if word.startswith("_apply_") and "(" in word]
        self.assertEqual(later, [], "an install step runs after Majestic 13's light tables")
        self.assertNotIn("_write_xbe_bytes(", source[at:])


@unittest.skipUnless(RETAIL.is_file(), "needs the retail default.xbe: set NFL2K5_RETAIL_XBE")
class Placement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_cpu_kick_range as kick_range
        cls.late = kick_range.REQUESTS
        cls.base = space.apply(RETAIL.read_bytes(), (), scaleout=True)[0]

    def test_the_old_order_is_refused_and_the_new_one_moves_nothing(self):
        early = rig.apply(sites.apply(self.base)[0])[0]
        with self.assertRaisesRegex(ValueError, "would move an existing allocation"):
            space.extend_scaleout(early, self.late)
        full = space.extend_scaleout(self.base, self.late)[0]
        before = [r for r in space.layout(full)["allocations"] if r["owner"] != space.DIRECTORY_OWNER]
        done = rig.apply(sites.apply(full)[0])[0]
        self.assertTrue(all(r in space.layout(done)["allocations"] for r in before))

    def test_the_venue_step_leaves_the_tables_for_later(self):
        executable, receipt = venue.executable_edits(self.base, light_rig=False)
        self.assertEqual((receipt["light_rig"]["state"], rig.status(executable), sites.status(executable)),
                         ("later", "retail", "applied"))
        disc = {"xbe": executable}
        log = {"steps": [{"step": "majestic13", "xbe": dict(receipt)}]}
        with mock.patch.object(mod_build, "_xbe_bytes", side_effect=lambda target: disc["xbe"]), \
                mock.patch.object(mod_build, "_write_xbe_bytes", side_effect=lambda target, data: disc.update(xbe=data)):
            mod_build._apply_majestic13_rig_in_place("disc", log, lambda *a: None)
        self.assertEqual(rig.status(disc["xbe"]), "applied")
        self.assertEqual(log["steps"][0]["xbe"]["light_rig"]["state"], "applied")
        self.assertEqual(disc["xbe"], venue.executable_edits(self.base)[0])


if __name__ == "__main__":
    unittest.main()
