"""Hotfix 81.2: a finished v0.10 disc says that it can't be updated, before anything is chosen.

A finished LITE disc offered 149 boxes on the Build page and 46 on Game Fixes. Each was tried alone on the real v0.10.1 disc:
none could be built ("Choose the original source to restore retail mode names", "4:3 menus in widescreen is installed; rebuild
from a verified base to turn it off"). Everything here is synthetic: no disc is read.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
for path in (ROOT, ROOT / "tools"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication  # noqa: E402

from mod_editor.core import mod_build, sources  # noqa: E402
from mod_editor.gui.build_panel_qt import BuildPanel, rebuild_only_reason  # noqa: E402
from mod_editor.gui.gameplay_patches_panel_qt import GameplayPatchesPanel  # noqa: E402
from mod_editor.gui.ux_text import FINISHED_RELEASE_DISC, RELEASED_DISC_FIXED_PARTS  # noqa: E402

FULL = ("SOFTDRINK 2K28 v0.10", "SOFTDRINK 2K28 v0.10.1", "SOFTDRINK 2K28 v0.10.1 Redskins")
LITE = ("SOFTDRINK 2K28 v0.10 LITE", "SOFTDRINK 2K28 v0.10.1 LITE", "SOFTDRINK 2K28 v0.10.1 Redskins LITE")
ENGINE = ("verified base", "GAD row", "SPECIAL depth", "does not recognise", "can still be changed here")


class FinishedDisc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.disc = Path(folder.name) / "finished.iso"
        self.disc.write_bytes(bytes(4096))

    def state(self, release, full):
        """As the released discs read: Full with the practice field's logo and the 128 MB settings, LITE without both."""
        probe = BuildPanel()
        self.addCleanup(probe.deleteLater)
        state = {key: "retail" for key in probe._boxes()}
        state.update(path=str(self.disc), container="xiso", throw=None, speed_threshold="retail", softdrink_release=release,
                     own_build_parts=None, uniform_choice="foreign", sim_realism="applied", sim_qb_injuries="applied",
                     sim_qb_injury_settings={"status": "applied", "mode": "realistic", "custom_rate": .310, "revision": 1})
        if full:
            state.update(modern_practice_field="foreign", modern_practice_field_team_logo="applied", k128_memory="applied",
                         k128_early="applied", k128_roster_heap="applied", modern_injured_reserve="applied",
                         practice_squad="applied", depth_locks="applied", depth_chart_rows="applied",
                         k128_settings={"status": "applied", "require_128": True, "early": True, "roster_heap": True})
        return state

    def build(self, state):
        panel = BuildPanel()
        self.addCleanup(panel.deleteLater)
        panel.begin_reading(self.disc)
        panel.apply_state(state)
        panel.target_field.setText(str(self.disc.with_name("new.iso")))
        self.app.processEvents()
        return panel

    def test_build_says_it_first_and_starts_nothing(self):
        for release in FULL + LITE:
            with self.subTest(release):
                state = self.state(release, release in FULL)
                panel = self.build(state)
                text = panel.source_status.text()
                self.assertEqual(text.count(FINISHED_RELEASE_DISC), 1, text)
                self.assertNotIn(RELEASED_DISC_FIXED_PARTS, text)
                box = panel.kick_laces_check
                self.assertTrue(box.isEnabled())
                box.click()
                self.assertTrue(panel.blocker().startswith(FINISHED_RELEASE_DISC), panel.blocker())
                self.assertFalse(panel.build_button.isEnabled())
                panel.apply_preset("softdrink_experimental")
                self.assertTrue(panel.blocker().startswith(FINISHED_RELEASE_DISC), panel.blocker())
                for words in ENGINE:
                    self.assertNotIn(words, text + panel.blocker())

    def test_the_injuries_copy_of_a_full_disc_still_runs(self):
        for release in FULL:
            with self.subTest(release):
                panel = self.build(self.state(release, True))
                self.assertIn("You can still change only Simulated injuries", panel.blocker())
                mode = panel.qb_injury_mode
                mode.setCurrentIndex(mode.findData("custom"))
                panel.qb_injury_rate.setValue(.5)
                self.assertEqual(panel.blocker(), "")
                self.assertTrue(panel.build_button.isEnabled())
                self.assertIs(type(panel._plan_for_build()), mod_build._InstalledSimQbEdit)

    def test_game_fixes_says_the_same(self):
        for release in FULL + LITE:
            with self.subTest(release):
                panel = GameplayPatchesPanel()
                self.addCleanup(panel.deleteLater)
                panel.apply_state(self.state(release, release in FULL))
                panel.source_field.setText(str(self.disc))
                panel.target_field.setText(str(self.disc.with_name("new.iso")))
                self.assertTrue(panel.source_status.text().startswith(FINISHED_RELEASE_DISC), panel.source_status.text())
                box = next(box for box in panel.checks.values() if box.isEnabled() and not box.isChecked())
                box.click()
                self.assertFalse(panel.write_button.isEnabled())
                self.assertEqual(panel.write_button.toolTip(), FINISHED_RELEASE_DISC)

    def test_other_discs_keep_their_own_words(self):
        state = self.state("SOFTDRINK 2K28 v0.9", True)
        self.assertIn("v0.9 standard disc", rebuild_only_reason(dict(state, v09_standard_update=True)))
        for release in (None, "SOFTDRINK 2K28 v0.8", "SOFTDRINK 2K28 v0.9", "SOFTDRINK 2K28 v0.9 (64 MB experimental)"):
            self.assertNotEqual(rebuild_only_reason(dict(state, softdrink_release=release)), FINISHED_RELEASE_DISC)
        retail = BuildPanel()
        self.addCleanup(retail.deleteLater)
        self.assertEqual(rebuild_only_reason({key: "retail" for key in retail._boxes()}), "")

    def test_home_asks_for_the_original(self):
        from mod_editor.core import nfl2k5_disc_identity as identity
        facts = sources._DiscFacts(size=10, needed=10, listed=True)
        found = identity.DiscIdentity(kind=identity.KIND_STUDIO_BUILT, headline="h", detail="d", partition_base=0, files={})
        with mock.patch.object(identity, "identify", return_value=found), mock.patch.object(sources, "_disc_facts", return_value=facts):
            text = sources.refused_disc(self.disc, original=True)[0]
        self.assertIn("already made with the 2K5 Mod Studio. It can't be updated here.", text)
        self.assertIn("your original ESPN NFL 2K5 (USA) game file", text)


if __name__ == "__main__":
    unittest.main()
