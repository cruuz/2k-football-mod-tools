"""The Build page stays responsive on a preset click; the 64 MB notes box rule leaves disc-read states alone
(Gemini review of 113b8583a, 12/10). Failing first at 113b8583a: ~80 validate_plan calls for one preset (each up to
0.6 s with Realistic injuries), and a box the disc read had disabled was unticked and re-enabled by the 128/64 rule.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
for entry in (ROOT, ROOT / "tests" / "mod_editor", ROOT / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from PyQt5.QtWidgets import QApplication  # noqa: E402

from mod_editor.core import mod_build  # noqa: E402
from mod_editor.gui.build_panel_qt import BuildPanel  # noqa: E402


class BulkApply(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name) / "retail.iso"
        self.source.write_bytes(b"\0" * 4096)

    def page(self, **extra):
        panel = BuildPanel()
        self.addCleanup(lambda: (panel.deleteLater(), self.app.processEvents()))
        state = {key: "retail" for key in panel._boxes()}
        state.update(path=str(self.source), container="xiso", throw=None, speed_threshold="retail", **extra)
        panel.apply_state(state)
        panel.target_field.setText(str(Path(self.tmp.name) / "out.iso"))
        return panel

    def test_a_preset_click_runs_validate_plan_at_most_twice(self):
        panel = self.page()
        real = mod_build.validate_plan
        calls = []

        def counted(plan, **kwargs):
            calls.append(1)
            return real(plan, **kwargs)
        with mock.patch.object(mod_build, "validate_plan", side_effect=counted):
            started = time.monotonic()
            panel.apply_preset("softdrink_experimental")
            panel.blocker()
            elapsed = time.monotonic() - started
        self.assertLessEqual(len(calls), 2, len(calls))
        self.assertLess(elapsed, 30)          # the whole preset apply (widgets included) on a loaded test machine

    def test_the_128mb_rule_leaves_a_disc_read_state_alone(self):
        panel = self.page(edition_save_notes="applied")     # the disc already carries the 64 MB messages
        box = panel._boxes()["edition_save_notes"]
        before = (box.isEnabled(), box.isChecked(), box.toolTip())
        panel.set_console_memory(128)
        panel._refresh()
        self.assertEqual((box.isEnabled(), box.isChecked(), box.toolTip()), before)
        panel.set_console_memory(64)
        self.assertEqual((box.isEnabled(), box.isChecked(), box.toolTip()), before)


if __name__ == "__main__":
    unittest.main()
