"""b82: on a disc that has the new kick meter (it came with the marks at the players) the older 2026 kick meter is refused in
plain words: what is on the disc and the two ways on. The Build page says the same at its box. No disc is written; the build
test needs the retail disc (``NFL2K5_RETAIL_XISO``), whose reading is replaced by that of such a disc.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt5.QtWidgets import QApplication  # noqa: E402

from mod_editor.core import mod_build, nfl2k5_broadcast_look as look, nfl2k5_kick_meter_2026 as kick  # noqa: E402
from mod_editor.gui.build_panel_qt import BuildPanel  # noqa: E402

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", ROOT / "ESPN NFL 2K5 (USA).xiso.iso"))


class TheBuild(unittest.TestCase):
    def refusal(self, marks):
        real = look.status
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(kick, "image_status", return_value="foreign"), \
                mock.patch.object(look, "status", side_effect=lambda piece, *a, **k: marks if piece == "player_marker_look" else real(piece, *a, **k)):
            target = Path(folder) / "never.iso"
            with self.assertRaises(ValueError) as caught:
                mod_build.preflight_plan(mod_build.BuildPlan(str(RETAIL), str(target), kick_meter_2026=True))
            self.assertFalse(target.exists())
        return str(caught.exception)

    @unittest.skipUnless(RETAIL.is_file(), "A retail USA disc image is required")
    def test_the_refusal_says_what_is_on_the_disc_and_what_to_do(self):
        words = self.refusal("applied")
        self.assertTrue(words.startswith("This disc already has the new kick meter"))
        for part in ("No disc was made", f"Turn \"{kick.BUILD_CAPTION}\" off to keep the new meter",
                     "build again from your unmodified retail disc", look.CAPTIONS["player_marker_look"]):
            self.assertIn(part, words)
        self.assertNotIn("GAMEDATA", words)

    @unittest.skipUnless(RETAIL.is_file(), "A retail USA disc image is required")
    def test_any_other_change_keeps_its_own_words(self):
        self.assertIn("rebuild from a supported USA source", self.refusal("retail"))


class ThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_the_box_is_closed_and_says_why(self):
        panel = BuildPanel(available=mod_build.availability())
        self.addCleanup(panel.deleteLater)
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "finished.iso"
            source.write_bytes(b"x" * 4096)
            for marks, word in (("applied", "new kick meter"), ("retail", "Not recognized by this Studio")):
                with self.subTest(marks):
                    panel.apply_state({**{key: "retail" for key in panel._boxes()}, "path": str(source), "container": "xiso", "throw": None,
                                       "speed_threshold": "retail", "kick_meter_2026": "foreign", "player_marker_look": marks})
                    self.assertFalse(panel.kick_meter_check.isEnabled())
                    self.assertIn(word, panel._badges["kick_meter_2026"].text())


if __name__ == "__main__":
    unittest.main()
