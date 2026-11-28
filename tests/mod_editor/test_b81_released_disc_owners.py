"""b81 owner pass on the public discs (coordinator 11/28): what the Studio reads on a released SOFTDRINK 2K28 disc.

The released v0.9 disc (default.xbe d78088f9) carries the beta 80 Franchise History screen beside the beta 80 MyCareer.
The v0.9 Studio read the screen "applied"; this release read it "foreign" ("changed by another tool"), because its
dependency check accepted only this release's complete MyCareer before the screen's own revision was looked at. The
screen is the beta 80 revision this module already knows (``nfl2k5_history_screen_code_b780``): it must read
"previous" (rebuild from retail to update it), and anything mixed or damaged must still read foreign.
"""
from __future__ import annotations

import os
import unittest
from pathlib import Path

from mod_editor.core import mod_build, nfl2k5_history_screen as hist
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

V09_DISC = Path(os.environ.get("NFL2K5_V09_RELEASED_DISC",
                               "/media/noah/Storage/2K5 Discs/SOFTDRINK 2K28 v0.9 (2026-11-05).xiso.iso"))
V09_XBE_SHA256 = "d78088f9"


@unittest.skipUnless(V09_DISC.is_file(), "the released SOFTDRINK 2K28 v0.9 disc is absent (NFL2K5_V09_RELEASED_DISC)")
class ReleasedV09HistoryScreen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import hashlib
        cls.xbe = mod_build._xbe_bytes(V09_DISC)
        if not hashlib.sha256(cls.xbe).hexdigest().startswith(V09_XBE_SHA256):
            raise unittest.SkipTest("NFL2K5_V09_RELEASED_DISC is not the released v0.9 disc")

    def test_the_released_screen_reads_previous_with_the_rebuild_sentence(self):
        self.assertEqual(hist.status(self.xbe), "previous")
        self.assertEqual(hist.refusal(self.xbe), hist.PREVIOUS_REFUSAL)

    def test_its_mycareer_is_the_earlier_release_too(self):
        from mod_editor.core import nfl2k5_my_career as career
        self.assertEqual(career.status(self.xbe), "previous")

    def test_a_damaged_screen_beside_the_earlier_mycareer_reads_foreign(self):
        code_va = hist.allocations(self.xbe)["code"]["va"]
        damaged = bytearray(self.xbe)
        damaged[XbeImage(self.xbe).offset(code_va) + 256] ^= 1
        self.assertEqual(hist.status(bytes(damaged)), "foreign")

    def test_this_release_screen_beside_the_earlier_mycareer_reads_foreign(self):
        """A current-revision screen never sits beside an earlier MyCareer (a build writes both from one release)."""
        found = hist.allocations(self.xbe)
        image = XbeImage(self.xbe)
        code_va, data_va, ro_va = (found[k]["va"] for k in ("code", "data", "read_only"))
        import struct
        xtnd = struct.unpack_from("<I", image.read(ro_va, hist.RO_SIZE), hist.RO_HEADER - 12)[0]
        mixed = bytearray(self.xbe)
        at = image.offset(code_va)
        current = hist.code_for(code_va, data_va, ro_va, xtnd)
        mixed[at:at + len(current)] = current
        self.assertEqual(hist.status(bytes(mixed)), "foreign")

    def test_the_install_still_refuses_with_the_rebuild_sentence(self):
        with self.assertRaisesRegex(ValueError, "beta 80"):
            hist.install(self.xbe)


class ReleasedV09Sentence(unittest.TestCase):
    """b81 owner pass F2: the Build page's sentence on a v0.9 disc names every update the v0.9 route offers. CPU team
    building joined V09_UPDATE_CHOICES on 11/25 but not the sentence, so a v0.9 user was never told he could add it."""

    NAMES = {"save_list_type_guard": "boot save-list repair", "modern_injured_reserve": "modern injured reserve",
             "backfield_cards": "starting backfield cards", "gadget_play": "gadget player on gadget plays",
             "team_building": "CPU team building"}

    def test_every_v09_update_choice_is_named(self):
        from mod_editor.gui.build_panel_qt import rebuild_only_reason
        self.assertEqual(set(self.NAMES), set(mod_build.V09_UPDATE_CHOICES))   # a new choice needs its words here too
        sentence = rebuild_only_reason({"v09_standard_update": True})
        self.assertEqual([name for name in self.NAMES.values() if name not in sentence], [])
        self.assertIn("simulated injuries", sentence)


V08_DISC = Path(os.environ.get("NFL2K5_V08_RELEASED_DISC",
                               "/media/noah/Storage/2K5 Discs/SOFTDRINK 2K28 v0.8 (2026-10-31).xiso.iso"))
# What this release reads "foreign" on each released disc (integ/OWNER_PASS_V09.txt): parts the release composed
# (venues, art, books, plans) or an earlier revision this release has no reader for.
V09_FOREIGN = ("depth_roles", "espn25_plan", "espn25_rosters", "espn_marks_2026", "flatter_deep_ball", "guardian_cap",
               "hires_pack", "historic_rosters_2026", "kick_meter_2026", "modern_allegiant", "modern_arrowhead",
               "modern_att", "modern_everbank", "modern_everbank_construction", "modern_gillette", "modern_hard_rock",
               "modern_highmark", "modern_lambeau", "modern_levis", "modern_lucas_oil", "modern_mercedes_benz",
               "modern_metlife", "modern_metlife_model", "modern_practice_field", "modern_sofi", "modern_state_farm",
               "modern_usbank", "modern_venues_2026", "player_tags", "prospect_names", "scorebug", "team_history",
               "team_names_2026", "uniform_choice", "weather_plan")
V08_FOREIGN = V09_FOREIGN + ("historic_stock_books", "history_screen", "playbook_pair", "practice_squad_screen",
                             "screen_timing")
KEPT_SUMMARY = ("Kept as released (this Studio reads these only on discs it builds now; rebuild from your retail disc "
                "to change them): ")


class ReleasedDiscWording(unittest.TestCase):
    """b81 owner pass W1 (coordinator 11/28): on a recognised SOFTDRINK release disc a part that reads foreign is one
    that release composed, not "changed by another tool". The summary and each box say it is kept as released and
    that a rebuild from the retail disc changes it. A disc that is not a recognised release keeps the old words."""

    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def panel(self, source: Path, foreign, **flags):
        from mod_editor.gui.build_panel_qt import BuildPanel
        panel = BuildPanel()
        self.addCleanup(panel.deleteLater)
        state = {key: "retail" for key in panel._boxes()}
        state.update(path=str(source), container="xiso", throw=None, speed_threshold="retail",
                     modern_practice_field_team_logo="applied", **dict.fromkeys(foreign, "foreign"), **flags)
        panel.apply_state(state)
        self.app.processEvents()
        return panel

    def check_kept(self, disc: Path, name: str, foreign, **flags):
        if not disc.is_file():
            self.skipTest(f"{disc.name} is absent")
        self.assertEqual(mod_build.released_disc_name(disc), name)
        panel = self.panel(disc, foreign, softdrink_release=name, **flags)
        summary = panel.source_status.text()
        self.assertIn(KEPT_SUMMARY, summary)
        self.assertNotIn("changed by another tool", summary)
        badges = {key: panel._badges[key].text() for key in foreign if key in panel._badges}
        self.assertEqual({key: text for key, text in badges.items() if text != "Kept as released"}, {})
        for key in ("uniform_choice", "flatter_deep_ball", "modern_lambeau", "depth_roles", "guardian_cap"):
            self.assertIn("Rebuild from your retail disc to change it.", panel._boxes()[key].toolTip(), key)
            self.assertFalse(panel._boxes()[key].isEnabled(), key)
        self.assertEqual(panel._badges["depth_chart_rows"].text(), "Kept as released")
        self.assertNotIn("\u2014", summary + "".join(badges.values()) + panel._boxes()["uniform_choice"].toolTip())

    def test_the_released_v09_disc_says_kept_as_released(self):
        self.check_kept(V09_DISC, "SOFTDRINK 2K28 v0.9", V09_FOREIGN, v09_standard_update=True)

    def test_the_released_v08_disc_says_kept_as_released(self):
        self.check_kept(V08_DISC, "SOFTDRINK 2K28 v0.8", V08_FOREIGN)

    def test_a_disc_that_is_not_a_release_keeps_the_foreign_wording(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp) / "modded.xiso.iso"
            other.write_bytes(b"x" * 4096)
            self.assertIsNone(mod_build.released_disc_name(other))
            panel = self.panel(other, V08_FOREIGN, softdrink_release=None)
            summary = panel.source_status.text()
            self.assertIn("Not recognized (changed by another tool): ", summary)
            self.assertNotIn("Kept as released", summary)
            for key in ("uniform_choice", "flatter_deep_ball", "depth_roles", "guardian_cap"):
                self.assertEqual(panel._badges[key].text(), "Unrecognized source data", key)
                self.assertIn("changed by another tool", panel._boxes()[key].toolTip(), key)
            self.assertNotIn("Kept as released", "".join(badge.text() for badge in panel._badges.values()))


if __name__ == "__main__":
    unittest.main()
