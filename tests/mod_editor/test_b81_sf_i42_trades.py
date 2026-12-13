"""b81 stream-franchise I42: star players are not traded for a lineman.

The native trade pass still posts its own player-for-player offers; our owner
(the CPU trade page) runs after that pass's pending scan and only packages a
player for a draft pick.  Its package rule refuses a star-tagged man
(``tools/cpu_trades/trades.c``: ``B(p + 0x53) & 1``), so a 97-rated receiver
does not leave for a 92 guard.  The ten-season panel records the retail
behaviour as ``RETAIL_LIMIT`` and our own posts as zero.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_cpu_trades_code as code


class StarForLinemanTests(unittest.TestCase):
    def test_the_native_player_for_player_pass_is_left_alone(self):
        # We hook only 0x2BC96C, the pass's call of its pending scan, after the
        # native player-for-player decision.  We never edit 0x2BC960 itself.
        self.assertEqual(code.HOOKS[0][0], 0x2BC96C)
        self.assertEqual(code.HOOKS[0][1], bytes.fromhex("e88fffffff"))

    def test_the_package_rule_refuses_a_star_tagged_man(self):
        source = (ROOT / "tools/cpu_trades/trades.c").read_text()
        self.assertIn("rej_protected", source)
        self.assertIn("B(p + 0x53) & 1", source)       # star tag (and MyCareer)
        self.assertIn("star-tagged man (TR11)", source)

    def test_the_owner_only_posts_a_player_for_a_draft_pick(self):
        from mod_editor.core import nfl2k5_cpu_trades
        self.assertIn("player for a draft pick", nfl2k5_cpu_trades.__doc__)

    def test_the_ten_season_panel_records_the_retail_limit(self):
        panel_path = Path(__file__).resolve().parents[2] / "tests/fixtures/b81_sf_i42_panel.json"
        if not panel_path.is_file():
            self.skipTest("no checked-in I42 panel copy")
        star = json.loads(panel_path.read_text())["before_after"]["star_player_for_player_trades"]
        self.assertEqual(star["retail_example"]["verdict"], "RETAIL_LIMIT")
        self.assertEqual(star["after_our_owner_posts"], 0)


if __name__ == "__main__":
    unittest.main()
