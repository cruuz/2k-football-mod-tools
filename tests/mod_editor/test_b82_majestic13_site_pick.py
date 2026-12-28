"""The franchise Super Bowl switch, witnessed offline (beta 81): the game's own site pick (0x1332B0) run in Unicorn.

tools/b82/majestic13_site_pick.py maps the executable and the roster's stadium rows and runs the function once per
franchise season index. Here: on the retail executable and roster, with the Majestic 13 row and executable edits made
in memory. Needs Unicorn, ``NFL2K5_RETAIL_XBE`` and ``NFL2K5_RETAIL_XISO`` (skipped otherwise). This shows which row the
game's code picks; it is not a running franchise.
"""
from __future__ import annotations

import importlib.util
import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RETAIL_XBE = os.environ.get("NFL2K5_RETAIL_XBE", "")
RETAIL_XISO = os.environ.get("NFL2K5_RETAIL_XISO", "")
try:
    import unicorn  # noqa: F401
except Exception:  # noqa: BLE001
    unicorn = None


def _tool():
    spec = importlib.util.spec_from_file_location("majestic13_site_pick", ROOT / "tools" / "b82" / "majestic13_site_pick.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(unicorn is not None and RETAIL_XBE and RETAIL_XISO and Path(RETAIL_XBE).is_file()
                     and Path(RETAIL_XISO).is_file(), "Unicorn, NFL2K5_RETAIL_XBE and NFL2K5_RETAIL_XISO needed")
class SitePick(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_majestic13_venue as venue
        from mod_editor.core import nfl2k5_majestic13_xbe as owner
        from mod_editor.core import nfl2k5_roster_records as rr
        cls.tool = _tool()
        cls.xbe = Path(RETAIL_XBE).read_bytes()
        rost = venue._read_rost(RETAIL_XISO)
        cls.rows = rost[rr.RESOURCE_HEADER_SIZE:]
        cls.venue_rows = venue.rost_row(rost)[0][rr.RESOURCE_HEADER_SIZE:]
        cls.off = owner.apply(cls.xbe)[0]
        cls.on = owner.apply(cls.xbe, franchise_super_bowl=True)[0]

    def picks(self, xbe, rows):
        return [(p["index"], p["asked_code"], p["row"], p["name"]) for p in self.tool.site_pick(xbe, rows)]

    def test_retail_plays_the_six_retail_sites(self):
        self.assertEqual(self.picks(self.xbe, self.rows), [
            (0, "s40", 35, "Super Bowl 2005 Stadium"), (1, "s42", 36, "Super Bowl 2006 Stadium"),
            (2, "s43", 37, "Super Bowl 2007 Stadium"), (3, "s41", 38, "Super Bowl 2008 Stadium"),
            (4, "s44", 39, "Super Bowl Future Stadium"), (5, "s45", 40, "Ulterior Super Bowl Stadium"),
            (6, "s45", 40, "Ulterior Super Bowl Stadium")])

    def test_with_the_venue_and_the_switch_off_the_rotation_is_retail(self):
        self.assertEqual(self.picks(self.off, self.venue_rows), self.picks(self.xbe, self.rows))

    def test_with_the_switch_on_the_fifth_super_bowl_is_at_majestic_13(self):
        retail, switched = self.picks(self.xbe, self.rows), self.picks(self.on, self.venue_rows)
        self.assertEqual(switched[4], (4, "s49", 48, "Majestic 13"))
        self.assertEqual(switched[:4] + switched[5:], retail[:4] + retail[5:])
        pick = self.tool.site_pick(self.on, self.venue_rows, indexes=(4,))[0]
        self.assertEqual((pick["code"], pick["code_read_by_the_game"], pick["number"]), ("s49", "s49", 51))

    def test_the_switch_without_the_row_would_fall_back_to_row_0(self):
        # why the build refuses the switch without the venue and writes the code only together with the venue step:
        # a code no row carries makes the game return the first row
        self.assertEqual(self.picks(self.on, self.rows)[4], (4, "s49", 0, "Arizona Stadium"))

    def test_the_switch_leaves_the_hosts_seasons_alone(self):
        from mod_editor.core import nfl2k5_majestic13_xbe as owner
        from mod_editor.core import nfl2k5_super_bowl_hosts as hosts
        hosted = hosts.apply_xbe(self.xbe, hosts.HOSTS)[0]
        self.assertEqual(owner.verify(owner.apply(hosted)[0], franchise_super_bowl=False)['franchise_super_bowl'], 'retail')
        both = owner.apply(hosted, franchise_super_bowl=True)[0]
        asked = [p["asked_code"] for p in self.tool.site_pick(both, self.venue_rows)]
        self.assertEqual(asked, ["s40", "h42", "h43", "h41", "s49", "s45", "s45"])


if __name__ == "__main__":
    unittest.main()
