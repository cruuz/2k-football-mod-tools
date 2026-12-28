"""b81 P (12/12): the Hi-res pack option says what its first in-game test showed.

Headless xemu, double-size flat-colour test art: a game with one club using 2x pack jerseys and numbers played; a game
between two such clubs exhausted the main heap and went to a black screen while loading. The option stays available.
Its text drops "unwitnessed", and the Make my disc confirmation warns for 2x detail with jerseys or numbers.

Failing first at fc7a997de. Display only: the plan the page builds is unchanged.
"""
from __future__ import annotations

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mod_editor.core import mod_build  # noqa: E402

NEW_SENTENCE = ("Experimental. Tested once in the game (December 12, 2026): with 2x jerseys and numbers, a game with one "
                "such club played, and a game between two such clubs ran out of memory and went to a black screen while "
                "loading.")
WARNING = ("Hi-res jerseys and numbers at 2x detail use more game memory. In our test a game between two clubs that both "
           "had them went to a black screen while loading; a game with one such club played.")


class _HiresCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def panel(self):
        from mod_editor.gui.build_panel_qt import BuildPanel
        panel = BuildPanel(available={**mod_build.availability(), "hires_pack": True})

        def close():
            panel.shutdown()
            panel.deleteLater()
            self.app.processEvents()

        self.addCleanup(close)
        state = {key: "retail" for key in panel._boxes()}
        state.update({"path": "synthetic.xiso.iso", "container": "xiso", "throw": None, "speed_threshold": "retail"})
        panel.apply_state(state)
        panel.source_field.setText("synthetic.xiso.iso")
        self.app.processEvents()
        return panel

    def configure(self, panel, *, scale, families):
        self.assertTrue(panel.hires_pack_check.isEnabled())
        panel.hires_pack_check.setChecked(True)
        panel.hires_folder_field.setText("/tmp/hires-pack-folder")
        panel.hires_scale_combo.setCurrentIndex(panel.hires_scale_combo.findData(scale))
        for family, box in panel._hires_family_checks.items():
            box.setChecked(family in families)
        self.app.processEvents()
        plan = panel.plan()
        self.assertTrue(plan.hires_pack)
        self.assertEqual(plan.hires_scale, scale)
        self.assertEqual(set(plan.hires_families), set(families))
        return plan


class OptionText(_HiresCase):
    def test_constants_carry_the_exact_sentences(self):
        from mod_editor.gui import build_panel_qt
        self.assertEqual(build_panel_qt.HIRES_GAME_TESTED, NEW_SENTENCE)
        self.assertEqual(build_panel_qt.HIRES_GAME_MEMORY_WARNING, WARNING)
        for text in (NEW_SENTENCE, WARNING):
            self.assertNotIn(chr(0x2014), text)   # em dash
            self.assertNotIn(chr(0x2013), text)   # en dash

    def test_option_says_tested_once_and_no_longer_unwitnessed(self):
        panel = self.panel()
        description = panel.hires_pack_check.accessibleDescription()
        self.assertIn("a game between two teams with such uniforms ran out of memory", description)
        self.assertEqual(panel.hires_pack_check.toolTip(), description)
        self.assertIn(NEW_SENTENCE.replace("Experimental. ", ""), panel._detail_labels["hires_pack"].text())
        self.assertEqual(panel._badges["hires_pack"].text(), "")

    def test_tested_families_drop_unwitnessed(self):
        panel = self.panel()
        for family in ("helmets", "field_logos", "numbers", "jerseys"):
            with self.subTest(family):
                text = panel._hires_family_checks[family].accessibleDescription()
                self.assertIn("Memory may not be enough", text)
                self.assertIn("Tested once in the game (December 12, 2026).", panel._detail_labels["hires_" + family].text())
                self.assertEqual(panel._static_badges["hires_" + family], "")


class ConfirmationWarning(_HiresCase):
    def assert_warns(self, panel, plan, expected):
        for brief in (False, True):
            with self.subTest(brief=brief):
                text = panel.confirmation_text(plan, brief=brief)
                lines = text.split("\n")
                if expected:
                    self.assertIn(WARNING, lines)   # its own line
                    self.assertEqual(lines[lines.index(WARNING) - 1], "")
                else:
                    self.assertNotIn(WARNING, text)

    def test_2x_with_jerseys_warns(self):
        panel = self.panel()
        self.assert_warns(panel, self.configure(panel, scale=2, families=("jerseys",)), True)

    def test_2x_with_numbers_warns(self):
        panel = self.panel()
        self.assert_warns(panel, self.configure(panel, scale=2, families=("numbers",)), True)

    def test_2x_with_every_family_warns(self):
        panel = self.panel()
        families = tuple(panel._hires_family_checks)
        self.assert_warns(panel, self.configure(panel, scale=2, families=families), True)

    def test_original_size_does_not_warn(self):
        panel = self.panel()
        self.assert_warns(panel, self.configure(panel, scale=1, families=("jerseys", "numbers")), False)

    def test_helmets_only_does_not_warn(self):
        panel = self.panel()
        self.assert_warns(panel, self.configure(panel, scale=2, families=("helmets",)), False)

    def test_other_families_do_not_warn(self):
        panel = self.panel()
        self.assert_warns(panel, self.configure(panel, scale=2,
                                                families=("helmets", "field_logos", "stock_fields", "scorebug")), False)

    def test_hires_off_does_not_warn(self):
        panel = self.panel()
        self.configure(panel, scale=2, families=("jerseys", "numbers"))
        panel.hires_pack_check.setChecked(False)
        self.app.processEvents()
        self.assert_warns(panel, panel.plan(), False)

    def test_the_dialog_the_user_confirms_shows_the_warning(self):
        from PyQt5.QtWidgets import QMessageBox
        panel = self.panel()
        plan = self.configure(panel, scale=2, families=("jerseys", "numbers"))
        shown = {}

        def fake_exec(box):
            shown["text"] = box.text()
            return QMessageBox.Ok

        with mock.patch.object(QMessageBox, "exec_", fake_exec):
            self.assertTrue(panel._confirm_make_disc(plan))
        self.assertIn(WARNING, shown["text"].split("\n"))

    def test_the_plan_is_unchanged_by_the_warning(self):
        from mod_editor.gui import build_panel_qt
        panel = self.panel()
        plan = self.configure(panel, scale=2, families=("jerseys", "numbers"))
        before = panel.plan()
        warned = panel.confirmation_text(plan)
        with mock.patch.object(build_panel_qt, "hires_game_memory_warning_applies", return_value=False):
            unwarned = panel.confirmation_text(plan)
            self.assertEqual(panel.plan(), before)
        self.assertEqual(panel.plan(), before)
        self.assertEqual(plan, before)
        self.assertIn(WARNING, warned)
        self.assertNotIn(WARNING, unwarned)
        self.assertEqual(warned.replace("\n\n" + WARNING, ""), unwarned)


if __name__ == "__main__":
    unittest.main()
