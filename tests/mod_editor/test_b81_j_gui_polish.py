"""b81 triage J (12/11): three Build page rows that read wrong on a disc the Studio built itself.

1. ``depth_chart_rows``: the rows box was re-badged "Not recognized" whenever the depth roles read foreign (every
   SOFTDRINK disc: the custom playbooks), even when the rows themselves read "applied"; they now keep "Already installed".
   The Game Fixes page carried the same override and takes the same guard.
2. ``hires_pack``: the box stayed tickable when the pack's first check refuses the disc (the always-on presentation
   allocation guard rewrites the memory consumer window on every Studio build), so a ticked build failed at its start.
   (b81 L: the pack now compares that guard, installed exactly, as retail, so Studio discs no longer read the memory
   refusal; the rule stays for a disc whose common or memory window is truly changed.)
3. ``team_names_2026``: the byte-exact reader cannot read a grown 128 MB roster arena, so the Studio said "foreign" for
   installed 2026 names; the inspection helper now reads the clubs' identity strings there (only there).

Failing first at 9a0f7fb2f. Display and enablement only: no plan or disc byte changes.
"""
from __future__ import annotations

import contextlib
import io
import os
import unittest
from pathlib import Path
from unittest import mock

from mod_editor.core import mod_build, studio_inspection

CANDIDATE = Path(os.environ.get(
    "NFL2K5_B81_CANDIDATE_DISC",
    "/media/noah/Storage/2K5-project/beta81-integ/cand-builds/full-20261210-190517/full.xiso.iso"))
BASIC = Path(os.environ.get(
    "NFL2K5_BASIC_DISC",
    "/home/noah/2k-worktrees/.b77-scratch/b81/integ/smoke-1210/runs/basic-b80-1210-2250/out.xiso.iso"))
MEMORY_REFUSAL = "Foreign memory consumer at 0x00048640"


class _PanelCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def panel(self, **values):
        from mod_editor.gui.build_panel_qt import BuildPanel
        available = {**mod_build.availability(), "hires_pack": True}
        panel = BuildPanel(available=available)
        self.addCleanup(panel.deleteLater)
        state = {key: "retail" for key in panel._boxes()}
        state.update({"path": "synthetic.xiso.iso", "container": "xiso", "throw": None, "speed_threshold": "retail",
                      **values})
        panel.apply_state(state)
        self.app.processEvents()
        return panel


class DepthChartRows(_PanelCase):
    def test_installed_rows_keep_already_installed_beside_foreign_depth_roles(self):
        panel = self.panel(depth_roles="foreign", depth_chart_rows="applied", position_pools="applied",
                           scheme_labels="applied")
        self.assertFalse(panel.depth_chart_rows_check.isEnabled())
        self.assertEqual(panel._badges["depth_chart_rows"].text(), "Already installed")
        self.assertEqual(panel.depth_chart_rows_check.toolTip(), "Already installed on this source.")

    def test_rows_not_installed_still_say_why_they_cannot_be_added(self):
        from mod_editor.gui.build_panel_qt import NOT_RECOGNIZED_BADGE, NOT_RECOGNIZED_ROWS_TIP
        for dependency in ("depth_roles", "position_pools", "scheme_labels"):
            with self.subTest(dependency):
                panel = self.panel(**{dependency: "foreign"})
                self.assertFalse(panel.depth_chart_rows_check.isEnabled())
                self.assertEqual(panel._badges["depth_chart_rows"].text(), NOT_RECOGNIZED_BADGE)
                self.assertEqual(panel.depth_chart_rows_check.toolTip(), NOT_RECOGNIZED_ROWS_TIP)


class GameFixesDepthChartRows(unittest.TestCase):
    """Coordinator follow-up: the Game Fixes page carried the same rows override as the Build page."""

    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def panel(self, **values):
        from mod_editor.gui.gameplay_patches_panel_qt import GameplayPatchesPanel
        panel = GameplayPatchesPanel()
        self.addCleanup(panel.deleteLater)
        state = {key: "retail" for key in panel.checks}
        state.update({"path": "disc.xiso.iso", "container": "xiso", "throw": None, **values})
        panel.apply_state(state)
        self.app.processEvents()
        return panel

    def test_installed_rows_keep_already_installed_beside_foreign_depth_roles(self):
        panel = self.panel(depth_roles="foreign", depth_chart_rows="applied", position_pools="applied",
                           scheme_labels="applied")
        self.assertFalse(panel.checks["depth_chart_rows"].isEnabled())
        self.assertEqual(panel.badges["depth_chart_rows"].text(), "Already installed")
        self.assertEqual(panel.checks["depth_chart_rows"].toolTip(), "Already installed on this source.")

    def test_rows_not_installed_still_say_why_they_cannot_be_added(self):
        from mod_editor.gui.build_panel_qt import NOT_RECOGNIZED_BADGE, NOT_RECOGNIZED_ROWS_TIP
        for dependency in ("depth_roles", "position_pools", "scheme_labels"):
            with self.subTest(dependency):
                panel = self.panel(**{dependency: "foreign"})
                self.assertFalse(panel.checks["depth_chart_rows"].isEnabled())
                self.assertEqual(panel.badges["depth_chart_rows"].text(), NOT_RECOGNIZED_BADGE)
                self.assertEqual(panel.checks["depth_chart_rows"].toolTip(), NOT_RECOGNIZED_ROWS_TIP)


class HiresPack(_PanelCase):
    def test_a_disc_the_pack_refuses_at_its_first_check_is_not_tickable(self):
        from mod_editor.gui.build_panel_qt import NOT_RECOGNIZED_BADGE, NOT_RECOGNIZED_TIP
        for reason in (MEMORY_REFUSAL, "Foreign common consumer at 0x0001a2b0"):
            with self.subTest(reason):
                panel = self.panel(hires_pack="foreign", hires_pack_details={"status": "foreign", "reason": reason})
                self.assertFalse(panel.hires_pack_check.isEnabled())
                self.assertFalse(panel.hires_pack_check.isChecked())
                self.assertEqual(panel._badges["hires_pack"].text(), NOT_RECOGNIZED_BADGE)
                self.assertEqual(panel.hires_pack_check.toolTip(), NOT_RECOGNIZED_TIP)
                self.assertFalse(panel.hires_folder_field.isEnabled())

    def test_other_readings_keep_the_box_as_before(self):
        """A family consumer or a pilot texture that reads foreign can still take a pack of other families."""
        for state, details in (("retail", None), ("authored-unverified", None), ("mixed", None),
                               ("foreign", {"status": "foreign", "reason": "Foreign helmets consumer at 0x00123450"}),
                               ("foreign", None)):
            with self.subTest(state=state, details=details):
                values = {"hires_pack": state}
                if details is not None:
                    values["hires_pack_details"] = details
                panel = self.panel(**values)
                self.assertTrue(panel.hires_pack_check.isEnabled())

    def test_a_refused_disc_then_a_retail_disc_leaves_no_stale_words(self):
        """J review (Gemini 12/11): the refused disc's "Not recognized" tooltip stayed after a retail disc was opened in
        the same session. The same panel reads both states in turn."""
        from mod_editor.gui.build_panel_qt import BuildPanel, NOT_RECOGNIZED_TIP
        panel = BuildPanel(available={**mod_build.availability(), "hires_pack": True})
        self.addCleanup(panel.deleteLater)
        base = {key: "retail" for key in panel._boxes()}
        base.update({"path": "synthetic.xiso.iso", "container": "xiso", "throw": None, "speed_threshold": "retail"})
        own_words = panel.hires_pack_check.accessibleDescription()
        panel.apply_state({**base, "hires_pack": "foreign",
                           "hires_pack_details": {"status": "foreign", "reason": MEMORY_REFUSAL}})
        self.app.processEvents()
        self.assertEqual(panel.hires_pack_check.toolTip(), NOT_RECOGNIZED_TIP)
        panel.apply_state({**base, "path": "retail.xiso.iso", "hires_pack": "retail"})
        self.app.processEvents()
        self.assertTrue(panel.hires_pack_check.isEnabled())
        self.assertEqual(panel.hires_pack_check.toolTip(), own_words)
        self.assertEqual(panel._badges["hires_pack"].text(), "retail")      # the page's raw-state badge, as before J
        self.assertFalse(panel.hires_folder_field.isEnabled())               # follows the (unticked) box
        panel.hires_pack_check.setChecked(True)
        self.app.processEvents()
        for widget in (panel.hires_folder_field, panel.hires_folder_button, *panel._hires_family_checks.values()):
            self.assertTrue(widget.isEnabled())

    def test_a_bare_executable_is_unchanged(self):
        panel = self.panel(container="xbe", hires_pack="requires image")
        self.assertFalse(panel.hires_pack_check.isEnabled())


def _names_state(**values):
    return {"team_names_2026": "foreign", "team_names_2026_xbe": "applied", **values}


class _Archive:
    def __init__(self, entries):
        self.entries = entries

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class TeamNamesIdentityFallback(unittest.TestCase):
    """studio_inspection._team_names_identity, with the core readers stubbed (they are called, never edited)."""

    def run_fallback(self, state, *, grown=True, readable=False, identity="applied"):
        from mod_editor.core import nfl2k5_roster_arena as arena, nfl2k5_roster_records as rr
        from mod_editor.core import nfl2k5_team_names_2026 as names

        def inspection_resource(_archive, _index):
            if readable:
                return b"ROST"
            raise arena.ArenaError("a retained free agent selects a removed capacity record")

        calls = []
        with mock.patch.object(rr, "_outer_image", return_value=lambda _path: _Archive([None] * 6)), \
                mock.patch.object(arena, "grown_outer", return_value=grown), \
                mock.patch.object(arena, "inspection_resource", side_effect=inspection_resource), \
                mock.patch.object(names, "image_identity_status",
                                  side_effect=lambda *a, **k: calls.append((a, k)) or identity):
            studio_inspection._team_names_identity(state, Path("disc.xiso.iso"))
        return state, calls

    def test_grown_roster_with_the_names_installed_reads_applied(self):
        state, calls = self.run_fallback(_names_state())
        self.assertEqual(state["team_names_2026"], "applied")
        self.assertEqual(calls, [((Path("disc.xiso.iso"),), {})])      # the Commanders form, not the kept one

    def test_identity_that_is_not_the_2026_names_stays_foreign(self):
        for identity in ("foreign", "retail"):
            with self.subTest(identity):
                state, _calls = self.run_fallback(_names_state(), identity=identity)
                self.assertEqual(state["team_names_2026"], "foreign")

    def test_a_verdict_of_the_exact_reader_stands(self):
        for grown, readable in ((False, False), (True, True)):
            with self.subTest(grown=grown, readable=readable):
                state, calls = self.run_fallback(_names_state(), grown=grown, readable=readable)
                self.assertEqual(state["team_names_2026"], "foreign")
                self.assertEqual(calls, [])

    def test_only_a_foreign_row_beside_the_installed_executable_half_is_looked_at(self):
        for values in (dict(team_names_2026_xbe="retail"), dict(team_names_2026_xbe="foreign"),
                       dict(team_names_2026="retail", team_names_2026_xbe="retail"),
                       dict(team_names_2026="applied", team_names_2026_xbe="applied"),
                       dict(team_names_2026="n/a", team_names_2026_xbe=None)):
            with self.subTest(values):
                state = _names_state(**values)
                before = dict(state)
                state, calls = self.run_fallback(state)
                self.assertEqual(state, before)
                self.assertEqual(calls, [])

    def test_the_child_inspection_applies_it(self):
        inspected = {"throw": {}, **_names_state(), "keep_washington_redskins": "foreign"}
        with mock.patch.object(mod_build, "inspect", return_value=dict(inspected)), \
                mock.patch.object(studio_inspection, "_team_names_identity",
                                  side_effect=lambda state, source: state.update(team_names_2026="applied")) as fallback, \
                mock.patch("mod_editor.core.studio_inspection.asdict", side_effect=lambda value: value), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            studio_inspection._main("disc.xiso.iso")
        fallback.assert_called_once()
        self.assertIn('"team_names_2026": "applied"', out.getvalue())
        self.assertIn('"keep_washington_redskins": "foreign"', out.getvalue())   # the Keep Redskins row is untouched


class TeamNamesBuildPage(_PanelCase):
    def test_installed_names_read_already_installed_and_the_plan_is_unchanged(self):
        from mod_editor.gui.build_panel_qt import NOT_RECOGNIZED_BADGE
        installed = self.panel(team_names_2026="applied", team_names_2026_xbe="applied",
                               keep_washington_redskins="foreign")
        unknown = self.panel(team_names_2026="foreign", team_names_2026_xbe="applied",
                             keep_washington_redskins="foreign")
        self.assertEqual(installed._badges["team_names_2026"].text(), "Already installed")
        self.assertEqual(unknown._badges["team_names_2026"].text(), NOT_RECOGNIZED_BADGE)
        for panel in (installed, unknown):
            self.assertFalse(panel.team_names_2026_check.isEnabled())
            self.assertFalse(panel.team_names_2026_check.isChecked())
            self.assertFalse(panel.keep_washington_redskins_check.isEnabled())
        self.assertEqual(installed.plan(), unknown.plan())
        self.assertEqual(installed._plan_for_build(), unknown._plan_for_build())
        self.assertNotIn("team names 2026", installed.source_status.text())
        self.assertIn("team names 2026", unknown.source_status.text())


SCOREBUG_REFUSAL = "Foreign scorebug consumer at 0x00a95c60"


@unittest.skipUnless(CANDIDATE.is_file(), "the 12/10 beta 81 candidate disc is absent (NFL2K5_B81_CANDIDATE_DISC)")
class CandidateDisc(_PanelCase):
    def test_the_candidate_reads_its_2026_names_as_installed(self):
        from mod_editor.core import nfl2k5_team_names_2026 as names
        xbe = mod_build._xbe_bytes(CANDIDATE)
        state = {"team_names_2026": "foreign" if names.image_status(CANDIDATE) != "applied" else "applied",
                 "team_names_2026_xbe": names.xbe_status(xbe)}
        self.assertEqual(state, _names_state())                 # what mod_build.inspect reports on it
        studio_inspection._team_names_identity(state, CANDIDATE)
        self.assertEqual(state["team_names_2026"], "applied")

    def test_the_candidate_hires_reading_is_a_family_refusal_so_the_box_stays_tickable(self):
        # b81 L: the load guard reads accepted; the first refusal is now the scorebug family (the scorebug runtime
        # rewrites its table). Packs of other families still pass, so J's rule keeps the box tickable.
        from mod_editor.core import nfl2k5_hires_pack as hires
        with self.assertRaises(ValueError) as caught:
            hires.inspect_image(CANDIDATE)
        self.assertEqual(str(caught.exception), SCOREBUG_REFUSAL)
        consumers = hires.validate_consumer_xbe(mod_build._xbe_bytes(CANDIDATE), ("helmet",))
        self.assertTrue(consumers["load_guard_accepted"] and consumers["k128_hook_accepted"])
        panel = self.panel(hires_pack="foreign", hires_pack_details={"status": "foreign", "reason": SCOREBUG_REFUSAL})
        self.assertTrue(panel.hires_pack_check.isEnabled())


@unittest.skipUnless(BASIC.is_file(), "a Basic disc is absent (NFL2K5_BASIC_DISC)")
class BasicDisc(_PanelCase):
    def test_a_basic_disc_keeps_its_retail_names_and_the_pack_reads_retail(self):
        # b81 L: the always-on load guard is accepted, so a Basic disc reads "retail" and the box is tickable
        from mod_editor.core import nfl2k5_hires_pack as hires
        state = {"team_names_2026": "retail", "team_names_2026_xbe": "retail"}
        studio_inspection._team_names_identity(state, BASIC)
        self.assertEqual(state["team_names_2026"], "retail")
        details = hires.inspect_image(BASIC)
        self.assertEqual(details["status"], "retail")
        self.assertTrue(details["consumer_xbe"]["load_guard_accepted"])
        self.assertFalse(details["consumer_xbe"]["k128_hook_accepted"])
        panel = self.panel(hires_pack="retail", hires_pack_details=details)
        self.assertTrue(panel.hires_pack_check.isEnabled())


if __name__ == "__main__":
    unittest.main()
