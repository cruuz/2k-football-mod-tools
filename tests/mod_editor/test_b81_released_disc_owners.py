"""b81 owner pass on the public discs: what the Studio reads on a released SOFTDRINK 2K28 disc.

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
                               "/media/user/Storage/2K5 Discs/SOFTDRINK 2K28 v0.9 (2026-11-05).xiso.iso"))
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


@unittest.skipUnless(V09_DISC.is_file(), "the released SOFTDRINK 2K28 v0.9 disc is absent (NFL2K5_V09_RELEASED_DISC)")
class ReleasedV09RosterArena(unittest.TestCase):
    """Test fix 12/10 (class audit): the roster arena growth owner reads the released v0.9's pre-squads runtime as
    "previous", and its ROST overflow matches it, but the image pairing accepted only "applied" and said foreign.
    Failing first at d916e8a11 ("foreign")."""

    def test_the_released_arena_pair_reads_previous(self):
        from mod_editor.core import nfl2k5_roster_arena_growth as growth, nfl2k5_roster_arena_image as image
        self.assertEqual(growth.read_settings(mod_build._xbe_bytes(V09_DISC))["status"], "previous")
        self.assertEqual(image.image_status(V09_DISC), "previous")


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
        self.assertIn("Simulated injuries", sentence)   # the option's own label (integ/v09-update/truth/WORDING.md)


V08_DISC = Path(os.environ.get("NFL2K5_V08_RELEASED_DISC",
                               "/media/user/Storage/2K5 Discs/SOFTDRINK 2K28 v0.8 (2026-10-31).xiso.iso"))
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
NEUTRAL_SUMMARY = ("Not recognized by this Studio (kept as they are on this disc; rebuild from your retail disc to "
                   "change them): ")
from mod_editor.gui.ux_text import RELEASED_DISC_FIXED_PARTS  # noqa: E402
NEUTRAL_TIP = "Not recognized by this Studio. Kept as it is on this disc; rebuild from your retail disc to change it."
NEUTRAL_BADGE = "Not recognized by this Studio"
V09_UPDATED_DISC = os.environ.get("NFL2K5_V09_UPDATED_DISC")            # a disc the Studio's v0.9 update produced
ONE_MEMBER_COPY = os.environ.get("NFL2K5_RELEASE_ONE_MEMBER_COPY")       # a same-size v0.9 copy with one member changed


def _sparse_same_size(folder: str, size: int) -> Path:
    path = Path(folder) / "same-size.xiso.iso"
    with open(path, "wb") as handle:
        handle.truncate(size)
    return path


class ReleaseLabel(unittest.TestCase):
    """b81 owner pass W1: a disc is named a release only when the whole image is that
    release, not when its size and default.xbe match. The answer is cached by path, size and modification time."""

    def test_the_released_discs_are_named(self):
        for disc, name in ((V09_DISC, "SOFTDRINK 2K28 v0.9"), (V08_DISC, "SOFTDRINK 2K28 v0.8")):
            with self.subTest(name):
                if not disc.is_file():
                    self.skipTest(f"{disc.name} is absent")
                self.assertEqual(mod_build.released_disc_name(disc), name)

    def test_a_same_size_image_with_the_release_executable_is_not_named(self):
        """The review's case: a 6,338,576,384-byte sparse file handed v0.9's executable."""
        import tempfile
        if not V09_DISC.is_file():
            self.skipTest("the released v0.9 disc is absent")
        executable = mod_build._xbe_bytes(V09_DISC)
        with tempfile.TemporaryDirectory() as folder:
            same = _sparse_same_size(folder, V09_DISC.stat().st_size)
            self.assertIsNone(mod_build.released_disc_name(same, executable))

    @unittest.skipUnless(ONE_MEMBER_COPY and Path(ONE_MEMBER_COPY).is_file(),
                         "set NFL2K5_RELEASE_ONE_MEMBER_COPY to a same-size v0.9 copy with one member changed")
    def test_a_copy_with_one_member_changed_is_not_named(self):
        from mod_editor.core import nfl2k5_disc_check as check
        result = check.check(ONE_MEMBER_COPY)
        # the fixture: exactly one member differs, one byte inside dashupdate.xbe (the Xbox dashboard updater; same
        # size). b81 ED1 review re-check R1: only a missing or resized updater is optional; changed bytes are a
        # difference (the game's Xbox Live code can restart the console into that file). The release label below
        # still needs the whole image.
        self.assertEqual((result["release"], [d["file"] for d in result["differing"]], result["missing"],
                          result["extra"], result["optional"]),
                         ("SOFTDRINK 2K28 v0.9", ["dashupdate.xbe"], [], [], []))
        self.assertEqual(Path(ONE_MEMBER_COPY).stat().st_size, V09_DISC.stat().st_size if V09_DISC.is_file() else 6338576384)
        self.assertEqual(mod_build._xbe_bytes(ONE_MEMBER_COPY)[:4], b"XBEH")
        self.assertIsNone(mod_build.released_disc_name(ONE_MEMBER_COPY))

    def test_a_rewrite_that_keeps_the_size_and_timestamp_is_not_named(self):
        """Review W1 re-check (b): no cache. A same-size rewrite in place with the modification time put back (NTFS keeps
        100 ns, FAT32 2 s, exFAT 10 ms; some tools keep timestamps) must not keep the old name."""
        import hashlib, tempfile
        from unittest import mock
        executable = b"XBEH" + bytes(60)
        with tempfile.TemporaryDirectory() as folder:
            disc = Path(folder) / "fake.xiso.iso"
            disc.write_bytes(b"R" * 4096)
            release = dict(name="SOFTDRINK 2K28 fake", image_size=4096,
                           image_sha256=hashlib.sha256(b"R" * 4096).hexdigest(),
                           files={"default.xbe": dict(sha256=hashlib.sha256(executable).hexdigest())})
            with mock.patch("mod_editor.core.nfl2k5_disc_check.load_releases", return_value=[release]):
                self.assertEqual(mod_build.released_disc_name(disc, executable), "SOFTDRINK 2K28 fake")
                stat = disc.stat()
                with open(disc, "r+b") as handle:
                    handle.write(b"M")                                  # one byte changed, same size
                os.utime(disc, ns=(stat.st_atime_ns, stat.st_mtime_ns))  # the timestamp put back
                self.assertIsNone(mod_build.released_disc_name(disc, executable))

    def test_the_release_list_names_only_published_releases(self):
        """Review W1 re-check: the list held a "SOFTDRINK 2K28 v0.10" entry from an 11/18 build, so a disc matching it would
        read "This is the released SOFTDRINK 2K28 v0.10 disc." before v0.10 is released. The v0.10 release step adds the
        final release's entry (and this list)."""
        from mod_editor.core import nfl2k5_disc_check as check
        self.assertEqual(sorted(entry["name"] for entry in check.load_releases()),
                         ["SOFTDRINK 2K28 v0.10", "SOFTDRINK 2K28 v0.10 LITE", "SOFTDRINK 2K28 v0.10.1",
                          "SOFTDRINK 2K28 v0.10.1 LITE", "SOFTDRINK 2K28 v0.10.1 Redskins", "SOFTDRINK 2K28 v0.10.1 Redskins LITE",
                          "SOFTDRINK 2K28 v0.8", "SOFTDRINK 2K28 v0.9", "SOFTDRINK 2K28 v0.9 (64 MB experimental)"])


class _PanelCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def panel(self, state):
        from mod_editor.gui.build_panel_qt import BuildPanel
        panel = BuildPanel()
        self.addCleanup(panel.deleteLater)
        panel.apply_state(state)
        self.app.processEvents()
        return panel

    def state(self, source, foreign, **extra):
        from mod_editor.gui.build_panel_qt import BuildPanel
        probe = BuildPanel()
        self.addCleanup(probe.deleteLater)
        state = {key: "retail" for key in probe._boxes()}
        state.update(path=str(source), container="xiso", throw=None, speed_threshold="retail",
                     modern_practice_field_team_logo="applied", **dict.fromkeys(foreign, "foreign"), **extra)
        return state

    def assert_neutral(self, panel, foreign):
        summary = panel.source_status.text()
        self.assertIn(NEUTRAL_SUMMARY, summary)
        words = summary + "".join(badge.text() + str(badge.toolTip()) for badge in panel._badges.values())
        words += "".join(box.toolTip() for box in panel._boxes().values())
        self.assertNotIn("another tool", words)
        self.assertNotIn("Unrecognized source data", words)
        self.assertNotIn("\u2014", words)
        badges = {key: panel._badges[key].text() for key in foreign if key in panel._badges}
        # a badge that names its own reason stays (the scorebug without docs/scorebug_template: "Not available in this
        # release"; a checkout without the private marks pack: "Official marks pack missing"); every generic one is
        # replaced by the neutral words
        from mod_editor.gui.build_panel_qt import _says_nothing_specific
        self.assertEqual({key: text for key, text in badges.items()
                          if text != NEUTRAL_BADGE and _says_nothing_specific(text)}, {})
        disabled = [key for key in foreign if key in panel._boxes() and not panel._boxes()[key].isEnabled()]
        self.assertIn("uniform_choice", disabled)
        # the tooltip follows the badge: a box whose badge was replaced says the neutral sentence; one that names its own
        # reason (the private marks pack missing in a hosted checkout) keeps its own tooltip too
        self.assertEqual({key: panel._boxes()[key].toolTip() for key in disabled
                          if badges.get(key) == NEUTRAL_BADGE and panel._boxes()[key].toolTip() != NEUTRAL_TIP}, {})
        # triage J 12/11: rows the disc already carries keep "Already installed" beside foreign depth roles
        rows_installed = (panel._state or {}).get("depth_chart_rows") == "applied"
        self.assertEqual(panel._badges["depth_chart_rows"].text(), "Already installed" if rows_installed else NEUTRAL_BADGE)


class NeutralWording(_PanelCase):
    """b81 owner pass W1 (review ruling 1): the Studio cannot know who changed a part it does not recognise, so on
    every disc it says only what is always true: not recognized by this Studio, kept as it is on this disc, and a
    rebuild from the retail disc changes it. A released disc adds its label line and nothing else."""

    def test_a_disc_that_is_not_a_release_gets_the_neutral_words(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            other = Path(folder) / "modded.xiso.iso"
            other.write_bytes(b"x" * 4096)
            panel = self.panel(self.state(other, V08_FOREIGN, softdrink_release=mod_build.released_disc_name(other)))
            self.assert_neutral(panel, V08_FOREIGN)
            self.assertNotIn("This is the released", panel.source_status.text())

    def test_a_same_size_copy_gets_no_label_and_the_neutral_words(self):
        import tempfile
        if not V09_DISC.is_file():
            self.skipTest("the released v0.9 disc is absent")
        with tempfile.TemporaryDirectory() as folder:
            same = _sparse_same_size(folder, V09_DISC.stat().st_size)
            label = mod_build.released_disc_name(same, mod_build._xbe_bytes(V09_DISC))
            panel = self.panel(self.state(same, V09_FOREIGN, softdrink_release=label, v09_standard_update=True))
            self.assert_neutral(panel, V09_FOREIGN)
            self.assertNotIn("This is the released", panel.source_status.text())

    def test_each_released_disc_gets_its_label_and_no_box_changes(self):
        for disc, foreign, extra in ((V09_DISC, V09_FOREIGN, dict(v09_standard_update=True)), (V08_DISC, V08_FOREIGN, {})):
            with self.subTest(disc.name):
                if not disc.is_file():
                    self.skipTest(f"{disc.name} is absent")
                label = mod_build.released_disc_name(disc)
                self.assertIsNotNone(label)
                labelled = self.panel(self.state(disc, foreign, softdrink_release=label, **extra))
                plain = self.panel(self.state(disc, foreign, softdrink_release=None, **extra))
                self.assertIn(f"This is the released {label} disc.", labelled.source_status.text())
                # project rule 12/10: a whole-image released disc says one true sentence, not the list of names
                self.assertIn(RELEASED_DISC_FIXED_PARTS, labelled.source_status.text())
                self.assertNotIn(NEUTRAL_SUMMARY, labelled.source_status.text())
                self.assertNotIn("depth roles", labelled.source_status.text())
                self.assert_neutral(plain, foreign)
                look = lambda p: {key: (box.isEnabled(), box.isChecked(), p._badges[key].text() if key in p._badges else None)
                                  for key, box in p._boxes().items()}
                self.assertEqual(look(labelled), look(plain))
                self.assertEqual(labelled.source_status.text().replace(f"This is the released {label} disc. ", "")
                                 .replace(RELEASED_DISC_FIXED_PARTS, NEUTRAL_SUMMARY + ", ".join(
                                     key.replace("_", " ") for key in mod_build.BuildPlan.__dataclass_fields__
                                     if key in foreign) + "."),
                                 plain.source_status.text())

    def test_a_released_label_in_the_state_replaces_the_list_with_one_sentence(self):
        """No disc file needed: the page reads the label the inspection puts in the state (softdrink_release, set only
        when the whole image matches a release). Fails on the earlier page, which listed every unrecognized option."""
        for label in ("SOFTDRINK 2K28 v0.9", "SOFTDRINK 2K28 v0.8"):
            with self.subTest(label):
                panel = self.panel(self.state("synthetic.xiso.iso", V09_FOREIGN, softdrink_release=label))
                text = panel.source_status.text()
                self.assertIn(f"This is the released {label} disc.", text)
                self.assertIn(RELEASED_DISC_FIXED_PARTS, text)
                self.assertNotIn("Not recognized", text)
                self.assertNotIn("modern gillette", text)

    def test_a_disc_of_the_users_own_build_names_no_part_of_it_as_unknown(self):
        """b81 (12/24): his own finished disc listed the stadiums, weather and team names it was built with."""
        from mod_editor.gui.ux_text import OWN_BUILD_BADGE, OWN_BUILD_FIXED_PARTS, OWN_BUILD_TIP
        state = self.state("synthetic.xiso.iso", V09_FOREIGN, softdrink_release=None)
        own, plain = self.panel(dict(state, own_build_parts=["depth_roles", "uniform_choice"])), self.panel(state)
        self.assertIn(OWN_BUILD_FIXED_PARTS, own.source_status.text())
        self.assertNotIn("You can still change", own.source_status.text())            # nothing is open on this one
        # without the practice field's team logo a build on top is possible: the open boxes, six by name
        more = self.panel(dict(state, own_build_parts=["depth_roles"], modern_practice_field_team_logo="retail"))
        self.assertRegex(more.source_status.text(), r"You can still change on this disc: [^.]+ and \d+ more\.$")
        self.assertNotIn("Not recognized", own.source_status.text())
        self.assertEqual(own._badges["uniform_choice"].text(), OWN_BUILD_BADGE)
        self.assertEqual(own._boxes()["uniform_choice"].toolTip(), OWN_BUILD_TIP)
        for key, box in own._boxes().items():                          # words only: every box as before
            other = plain._boxes()[key]
            self.assertEqual((box.isEnabled(), box.isChecked()), (other.isEnabled(), other.isChecked()), key)

    def test_a_disc_with_another_versions_mycareer_says_build_again_in_one_sentence(self):
        """b82: a beta 81 disc's MyCareer reads "foreign" here; the build ended at "MyCareer is foreign; refusing"."""
        from mod_editor.gui.build_panel_qt import rebuild_only_reason
        from mod_editor.gui.ux_text import OTHER_VERSION_DISC, OWN_BUILD_FIXED_PARTS
        state = dict(self.state("synthetic.xiso.iso", ("my_career", "my_career_home"), softdrink_release=None),
                     modern_practice_field="retail", modern_practice_field_team_logo="retail", own_build_parts=None)
        self.assertEqual(rebuild_only_reason(state), OTHER_VERSION_DISC)
        self.assertEqual(OTHER_VERSION_DISC.count("."), 1)
        self.assertNotIn("foreign", OTHER_VERSION_DISC)
        for career in ("retail", "applied", "previous"):
            self.assertEqual(rebuild_only_reason(dict(state, my_career=career)), "")
        own = dict(state, modern_practice_field="applied", modern_practice_field_team_logo="applied",
                   own_build_parts=["my_career"])                       # as final1224 (beta 81) reads here
        self.assertEqual(rebuild_only_reason(own), OTHER_VERSION_DISC)
        self.assertIn(OTHER_VERSION_DISC, self.panel(own).source_status.text())
        self.assertEqual(rebuild_only_reason(dict(own, my_career="applied")), OWN_BUILD_FIXED_PARTS)
        from mod_editor.core import build_choices
        if not build_choices.CAREER_CAMERA:
            return                       # the camera is out of this release: v0.10.1's MyCareer is this release's own
        # b81.2: this version reads the MyCareer of v0.10 and v0.10.1 ("previous": the camera before it kept him in the picture)
        older = dict(own, my_career="previous", my_career_home="previous")
        self.assertEqual(rebuild_only_reason(older), OTHER_VERSION_DISC)
        text = self.panel(dict(older, own_build_parts=["my_career", "my_career_home"])).source_status.text()
        self.assertIn(OTHER_VERSION_DISC, text)
        self.assertNotIn("beta 79", text.lower())

    def test_an_own_standard_disc_offers_no_build_on_top_and_calls_nothing_older(self):
        """b81 (12/24): the practice field of such a disc reads "applied" now; the engine still refuses a build on top."""
        from mod_editor.gui.build_panel_qt import rebuild_only_reason
        from mod_editor.gui.ux_text import OWN_BUILD_BADGE, OWN_BUILD_FIXED_PARTS, OWN_BUILD_TIP
        state = dict(self.state("synthetic.xiso.iso", V09_FOREIGN, softdrink_release=None), modern_practice_field="applied",
                     modern_practice_field_team_logo="applied", k128_memory="previous", own_build_parts=["k128_memory"])
        self.assertEqual(rebuild_only_reason(state), OWN_BUILD_FIXED_PARTS)
        self.assertEqual(rebuild_only_reason(dict(state, own_build_parts=None)), "")
        panel = self.panel(state)
        self.assertNotIn("older revision", panel.source_status.text())
        self.assertEqual(panel._badges["k128_memory"].text(), OWN_BUILD_BADGE)
        self.assertEqual(panel._boxes()["k128_memory"].toolTip(), OWN_BUILD_TIP)
        text = panel.source_status.text()
        self.assertEqual("You can still change on this disc: Simulated injuries." in text, panel._sim_qb_in_place_possible())
        self.assertLessEqual(text.count("You can still change"), 1)

    def test_a_disc_without_the_release_label_keeps_the_list(self):
        panel = self.panel(self.state("synthetic.xiso.iso", V09_FOREIGN, softdrink_release=None))
        text = panel.source_status.text()
        self.assertIn(NEUTRAL_SUMMARY, text)
        self.assertNotIn(RELEASED_DISC_FIXED_PARTS, text)
        self.assertIn("depth roles", text)


class GameFixesHalfInstalled(unittest.TestCase):
    """Review W1 re-check: Game Fixes badged a half-installed change "Unrecognized source data" while its tooltip says
    only one half is on the source. The badge says "Half installed"."""

    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_the_badge_matches_the_tooltip(self):
        from mod_editor.gui.gameplay_patches_panel_qt import GameplayPatchesPanel
        panel = GameplayPatchesPanel()
        self.addCleanup(panel.deleteLater)
        state = {key: "retail" for key in panel.checks}
        state.update(path="disc.xiso.iso", container="xiso", throw=None, prospect_names="partial")
        panel.apply_state(state)
        self.assertEqual(panel.badges["prospect_names"].text(), "Half installed")
        self.assertIn("Only one half of this change is on the source", panel.checks["prospect_names"].toolTip())


class OneSpelling(unittest.TestCase):
    """Review W1 re-check: the new words use one spelling, "recognized"."""

    def test_the_owner_pass_strings_say_recognized(self):
        from mod_editor.core import nfl2k5_board_kit as kit
        root = Path(mod_build.__file__).resolve().parents[2]
        studio = (root / "mod_editor/gui/studio_qt.py").read_text(encoding="utf-8")
        line = next(text for text in studio.splitlines() if "game disc first;" in text)
        board = (root / "mod_editor/core/nfl2k5_board_kit.py").read_text(encoding="utf-8")
        self.assertNotRegex(line + board[board.index("A stadium the boards cannot be built on (Kansas City when"):][:200],
                            "recognis")


@unittest.skipUnless(V09_UPDATED_DISC and Path(V09_UPDATED_DISC).is_file(),
                     "set NFL2K5_V09_UPDATED_DISC to a disc the Studio's v0.9 update produced")
class V09UpdateOutput(_PanelCase):
    """b81 owner pass W1 (review ruling 3): a disc the Studio's own v0.9 update produced is no longer the release (its
    executable changed), so it gets no label and the neutral words, and its states are the update's: the owners it
    upgrades read applied, and every part it keeps reads as it did on v0.9."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.inspected = mod_build.inspect(V09_UPDATED_DISC)

    def test_it_is_not_named_a_release(self):
        self.assertIsNone(self.inspected.get("softdrink_release"))
        self.assertIsNone(mod_build.released_disc_name(V09_UPDATED_DISC))
        self.assertFalse(self.inspected.get("v09_standard_update"))

    def test_its_states_are_the_update(self):
        """The owners the update wrote read as this Studio's revision, or as an earlier one it recognizes when a later
        merge moved that owner on (the fixture was made by the 0a81b94d4 Studio; #49 moves the economy and the QB room
        to new revisions): never retail and never foreign."""
        upgraded = ("franchise_economy", "modern_injured_reserve", "sim_qb_injuries", "sim_realism", "qb_room",
                    "cpu_trades", "history_pool", "overtime", "rookie_faces", "progression", "cpu_kick_aim")
        self.assertEqual({key: self.inspected.get(key) for key in upgraded
                          if self.inspected.get(key) not in ("applied", "previous", "legacy")}, {})
        self.assertEqual({key: self.inspected.get(key) for key in V09_FOREIGN if self.inspected.get(key) != "foreign"}, {})
        self.assertEqual((self.inspected.get("history_screen"), self.inspected.get("my_career")), ("previous", "previous"))

    def test_its_page_uses_the_neutral_words(self):
        panel = self.panel(dict(self.inspected))
        self.assert_neutral(panel, V09_FOREIGN)
        self.assertNotIn("This is the released", panel.source_status.text())

class ReleaseNamesUseTheWholeImage(unittest.TestCase):
    """Project rule 11/28 (follow-up to W1): every user-facing place that names a release uses the whole-image rule, or,
    where only the executable is known, says only that the game file matches."""

    def test_the_disc_identity_says_only_that_the_game_file_matches(self):
        from mod_editor.core import nfl2k5_disc_identity as identity
        self.assertEqual(identity.released_headline("SOFTDRINK 2K28 v0.9"),
                         "disc built with 2K5 Mod Studio; its game file (default.xbe) matches the released SOFTDRINK 2K28 v0.9")
        self.assertNotIn("(a released disc)", identity.released_headline("SOFTDRINK 2K28 v0.9"))

    def test_the_team_building_refusal_names_only_the_game_file(self):
        self.assertNotIn("This is the released", mod_build.TEAM_BUILDING_V09_USE_UPDATE)
        self.assertIn("game file (default.xbe) is the released SOFTDRINK 2K28 v0.9's", mod_build.TEAM_BUILDING_V09_USE_UPDATE)

    @unittest.skipUnless(ONE_MEMBER_COPY and Path(ONE_MEMBER_COPY).is_file() and V09_DISC.is_file(),
                         "needs the released v0.9 disc and NFL2K5_RELEASE_ONE_MEMBER_COPY")
    def test_the_v09_update_is_offered_only_on_the_whole_released_image(self):
        """The Build page's "On this v0.9 standard disc ..." and its update route follow v09_standard_update. A same-size
        copy with one member changed keeps v0.9's executable, so the size + default.xbe match used to offer it (the update
        then refused at its image check)."""
        self.assertFalse(mod_build.inspect(ONE_MEMBER_COPY)["v09_standard_update"])
        self.assertTrue(mod_build.inspect(V09_DISC)["v09_standard_update"])


@unittest.skipUnless(V09_DISC.is_file(), "the released v0.9 disc is absent (NFL2K5_V09_RELEASED_DISC)")
class CurrentV09Update(unittest.TestCase):
    """Project rule 11/28: the v0.9 update of THIS code, run on the released v0.9 disc with every choice on (preflight:
    nothing is written; the 6 GB image hash is taken as the release's, as test_b81_ot_show_block does), leaves every
    owner it writes "applied" and moves no other owner."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        from unittest import mock
        executable = mod_build._xbe_bytes(V09_DISC)
        release = mod_build._v09_reference(V09_DISC, executable)
        steps = []
        # b81 sim kickoff (review G-1): the executable the route ends on is the one after its LAST expected step, the
        # played kickoff's CPU settings (after the CPU kicker range); it was taken after the SportsCenter step before.
        real = mod_build._dynamic_kickoff_cpu_current

        def last(payload):
            out = real(payload)
            steps.append(out[0])
            return out
        plan = mod_build.v09_disc_update(V09_DISC, Path(tempfile.gettempdir()) / "never-written-v09.iso",
                                         save_list_type_guard=True, modern_injured_reserve=True, backfield_cards=True,
                                         gadget_play=True, team_building=True, sim_qb_injuries="realistic")
        with mock.patch("mod_editor.core.modpack.hash_file", return_value=release["image_sha256"]), \
                mock.patch.object(mod_build, "_dynamic_kickoff_cpu_current", side_effect=last):
            cls.receipt = mod_build._update_v09_disc(plan, lambda *_: None, preflight=True, project=False)
        cls.folder = tempfile.TemporaryDirectory()
        cls.before_xbe, cls.after_xbe = executable, steps[-1]
        before, after = Path(cls.folder.name) / "v09.xbe", Path(cls.folder.name) / "updated.xbe"
        before.write_bytes(executable)
        after.write_bytes(steps[-1])
        cls.before, cls.after = mod_build.inspect(before), mod_build.inspect(after)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_every_owner_it_changes_reads_applied(self):
        changed = {key: self.after[key] for key in self.after
                   if key != "path" and isinstance(self.after[key], str) and self.after[key] != self.before.get(key)}
        # a revision report key (sim_realism_revision, #49) reads "current" for this release's revision
        self.assertEqual({key: state for key, state in changed.items() if state not in ("applied", "current")}, {})
        written = ("save_list_type_guard", "modern_injured_reserve", "backfield_cards", "gadget_play", "team_building",
                   "franchise_economy", "sim_qb_injuries", "sim_realism", "qb_room", "cpu_trades", "history_pool",
                   "overtime", "show_block_guard", "rookie_faces", "cpu_kick_aim", "sim_outcomes", "sim_outcomes_r3",
                   "progression", "cpu_kick_range", "cpu_long_fg")   # b81 sim kickoff (SC3 + SC3b + R3-1..R3-3)
        self.assertEqual({key: self.after.get(key) for key in written if self.after.get(key) != "applied"}, {})

    def test_the_news_and_the_edge_badge_both_read_applied_beside_the_earlier_mycareer(self):
        """Integration round 3: the EDGE badge's chip block sits inside the renderer the news guard pins; the news read
        foreign there, and MyCareer, Auto Save and eleven owners that validate through it read foreign with it."""
        from mod_editor.core import nfl2k5_edge_badge as badge, nfl2k5_sportscenter_news as news
        self.assertEqual((badge.status(self.after_xbe), news.status(self.after_xbe)), ("applied", "applied"))
        self.assertEqual((badge.status(self.before_xbe), news.status(self.before_xbe)), ("retail", "retail"))
        self.assertEqual((self.before["my_career"], self.after["my_career"]), ("previous", "previous"))
        for key in ("franchise_practice", "franchise_edit_player", "practice_squad_screen", "practice_reserves",
                    "music_shuffle", "module_loader", "player_star", "my_career_home", "history_screen"):
            self.assertNotEqual(self.after.get(key), "foreign", key)

    def test_its_playoff_picture_reads_previous_and_gets_the_bubble_status_label(self):
        """Test fix 12/10 (class audit): I24 (59ccc3602) added the bubble status label site, so the released v0.9's own
        seven-seed presentation read foreign. It reads "previous" (every other site applied, the label retail) and every
        v0.9 update writes the label, as a full build has it. Failing first at d916e8a11: before read "foreign" and the
        receipt had no playoff_picture."""
        from mod_editor.core import nfl2k5_playoff_picture as picture
        self.assertEqual((self.before["playoff_picture"], self.after["playoff_picture"]), ("previous", "applied"))
        self.assertEqual((picture.status(self.before_xbe), picture.status(self.after_xbe)), ("previous", "applied"))
        self.assertIn("playoff_picture", self.receipt["v09_update"])
        upgraded, receipt = picture.apply(self.before_xbe)
        changed = [i for i, (a, b) in enumerate(zip(self.before_xbe, upgraded)) if a != b]
        self.assertEqual(receipt["upgraded_from"], "previous (before the later texts)")
        # b82: the line with one "the" too many came later still; the two cells and the digest of their section
        cells = [s for s in picture.sites() if s.label in ("bubble_status_label", "teaser_one_the")]
        self.assertLessEqual(len(changed), sum(s.size for s in cells) + 20)
        for s in cells:
            self.assertEqual(XbeImage(upgraded).read(s.va, s.size), s.patched)

    def test_its_returned_tries_stay_recognised_and_nothing_beside_them_reads_foreign(self):
        """12/22: the coaches' reaction (#65) and the play description changed this owner's code, and v0.9's read foreign;
        MyCareer, the cornerback tackles and the pass rush statistics check it and read foreign with it. It reads
        "previous" now and stays as it is: the era rules on the disc call its addresses."""
        from mod_editor.core import nfl2k5_defensive_try as tries, nfl2k5_era_rules as era, nfl2k5_my_career_mode as career
        from mod_editor.core import nfl2k5_pass_rush_stats as rush, nfl2k5_sim_cb_tackles as tackles
        for payload in (self.before_xbe, self.after_xbe):
            self.assertEqual(tries.status(payload), "previous")
            self.assertTrue(tries.installed(payload))
            for owner in (era, career, rush, tackles):
                self.assertNotIn(owner.status(payload), ("foreign", "unknown"), owner.__name__)
        with self.assertRaisesRegex(ValueError, "build from your original game disc"):
            tries.apply(self.before_xbe)
        code = tries._sites(self.before_xbe)[0]
        for at in (0, 700, 1299, 1440 - 1):        # any other byte in the code is still foreign
            broken = bytearray(self.before_xbe)
            broken[code["raw"] + at] ^= 1
            self.assertEqual(tries.status(bytes(broken)), "foreign", at)
        self.assertNotIn("defensive_try", self.receipt["v09_update"])

    def test_its_auto_save_keeps_its_earlier_code_and_gets_the_new_notices(self):
        """Project rule, integration round 3: the update keeps the earlier Auto Save code (reads "previous", never foreign;
        the new Auto Save comes only with a build from retail) and rewrites its three notices, which are data."""
        from mod_editor.core import nfl2k5_franchise_autosave as autosave
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage

        self.assertIn("autosave_notices", self.receipt["v09_update"])
        self.assertEqual((self.before["franchise_autosave"], self.after["franchise_autosave"]), ("previous", "previous"))
        self.assertTrue(autosave.notices_are_previous(self.before_xbe))
        self.assertFalse(autosave.notices_are_previous(self.after_xbe))
        old, new = XbeImage(self.before_xbe), XbeImage(self.after_xbe)
        owned = autosave.allocations(self.after_xbe)
        self.assertEqual(owned, autosave.allocations(self.before_xbe))
        for kind in ("code", "data"):
            self.assertEqual(new.read(owned[kind]["va"], owned[kind]["size"]),
                             old.read(owned[kind]["va"], owned[kind]["size"]), kind)
        self.assertIs(autosave.installed_revision(self.after_xbe), autosave.previous_assembly)
        self.assertEqual(new.read(owned["read_only"]["va"], owned["read_only"]["size"]), autosave.read_only_bytes())

    def test_it_brings_the_clipped_text_fixes_to_the_executable_and_the_disc(self):
        """Project rule, round 2 (A): a v0.9 user who updates in place gets the text fixes a full build has. The executable
        half is in the update's chain (retail on the released v0.9, applied after); the five pack 0 sites are written in
        place (nfl2k5_b81_text_fit.apply_disc, proved on the released disc's own pack in test_b81_integ_r3_open)."""
        from mod_editor.core import nfl2k5_b81_text_fit as fit
        self.assertEqual(fit.status(self.before_xbe), "retail")
        self.assertEqual(fit.status(self.after_xbe), "applied")
        self.assertIn("text_fit_xbe", self.receipt["v09_update"])
        self.assertIn("text_fit_pack", self.receipt["v09_update"])

    def test_its_draft_clock_reads_previous_before_and_is_the_i28_cave_after(self):
        """Project rule, round 3: the released v0.9 draft clock reads "previous" (not foreign) and the update rewrites it in
        place to stream-ui-text's I28 cave."""
        from mod_editor.core import nfl2k5_draft_clock as clock
        self.assertEqual(clock.status(self.before_xbe), "previous")
        self.assertEqual(clock.status(self.after_xbe), "applied")
        self.assertEqual((self.before["franchise_draft_clock"], self.after["franchise_draft_clock"]), ("previous", "applied"))
        self.assertIn("draft_clock", self.receipt["v09_update"])

    def test_the_played_kickoff_gets_this_releases_cpu_settings(self):
        # b81 sim kickoff: the released disc's dynamic kickoff carries 90/90; the update brings it to 72/65
        from mod_editor.core import nfl2k5_dynamic_kickoff as kickoff
        keys = ("cpu_landing_probability", "cpu_touchback_probability")
        self.assertEqual(tuple(self.before["dynamic_kickoff_settings"][k] for k in keys), (90, 90))
        self.assertEqual(tuple(self.after["dynamic_kickoff_settings"][k] for k in keys),
                         (kickoff.CPU_LANDING_PROBABILITY, kickoff.CPU_TOUCHBACK_PROBABILITY))
        self.assertEqual(self.before["cpu_kick_range"], "retail")
        self.assertEqual(self.before["cpu_long_fg"], "retail")

    def test_it_moves_no_other_owner(self):
        unchanged = [key for key in self.before if key != "path" and isinstance(self.before[key], str)
                     and self.after.get(key) == self.before[key]]
        self.assertGreater(len(unchanged), 150)
        self.assertEqual({key: (self.before[key], self.after.get(key)) for key in V09_FOREIGN
                          if self.after.get(key) != self.before.get(key)}, {})


if __name__ == "__main__":
    unittest.main()
