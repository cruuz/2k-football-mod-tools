"""The user's own uniform pictures go on top of the SOFTDRINK league artwork (nfl2k5_own_uniforms).

Without a game disc: how a project is split and merged, what the Build page says and grays out, and that the Hi-res pack is refused
beside the league artwork before anything is read. With NFL2K5_RETAIL_XISO: a jersey, a helmet, a number, sleeves and name letters
written into a uniform's file, in memory."""
import json
import os
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import numpy as np

from mod_editor.core import mod_build, modpack_sources, nfl2k5_own_uniforms as own

RETAIL = os.environ.get("NFL2K5_RETAIL_XISO", "")
PURPOSE = dict(schema="nfl2k5_visual_mod_project/v28", purpose="test")


def torso(png, kit=("12", "H", 0)):
    return dict(kind="torso", asset_code=kit[0], side=kit[1], variant=kit[2], clean_png=png, mud_mode="wet_93", mud_png=None)


def digit(png, family="jersey", number=7):
    return dict(kind="live_number_nameplate", asset_code="12", side="H", variant=0, family=family, digit=number, png=png)


def helmet(png, family="helmet02"):
    return dict(kind="live_helmet", asset_code="12", side="H", variant=0, family=family, png=png)


def card(png, style=0, family="helm"):
    return dict(kind="team_select", asset_code="12", side="home", style=style, family=family, resolution=256, png=png)


def portrait(png, who="0201"):
    return dict(kind="player_portrait", portrait_id=who, png=png)


class SplitAndMerge(unittest.TestCase):
    def test_what_belongs_to_a_uniform_stays_out_of_the_recipe(self):
        edits = [torso("t"), portrait("p"), helmet("h"), card("c"), digit("d"),
                 dict(kind="unif_color", selector="12H0", facemask="#112233", turtleneck="FF445566")]
        kits, others = own.split(dict(PURPOSE, edits=edits))
        self.assertEqual([e["kind"] for e in kits], ["torso", "live_helmet", "live_number_nameplate", "unif_color"])
        self.assertEqual([e["kind"] for e in others], ["player_portrait", "team_select"])

    def test_equipment_and_small_pictures_find_their_uniform(self):
        edits = [dict(kind="uniform_equipment_texture", asset_id="tset:3613:4:0:socks00", png="s"),
                 dict(kind="p8_texture", asset_id="p8:3613:splayer", png="b"), dict(kind="p8_texture", asset_id="p8:1:logo", png="x")]
        kits, others = own.split(dict(PURPOSE, edits=edits))
        self.assertEqual([own._kit_of(e) for e in kits], [("00H0", 4, "socks00"), ("00H0", 51, "splayer")])
        self.assertEqual(others, edits[2:])

    def test_the_users_change_replaces_ours_and_nothing_else(self):
        league = dict(PURPOSE, edits=[torso("ours"), portrait("ours"), portrait("ours", "0202"), card("ours"), card("ours", 1)])
        merged, replaced = own.merge(league, [portrait("mine"), card("mine", 1), dict(kind="stadium_texture", target="x", png="mine")])
        self.assertEqual(replaced, 2)
        self.assertEqual([(e["kind"], e.get("png", e.get("clean_png"))) for e in merged["edits"]],
                         [("torso", "ours"), ("player_portrait", "ours"), ("team_select", "ours"),
                          ("player_portrait", "mine"), ("team_select", "mine"), ("stadium_texture", "mine")])
        self.assertEqual(len(league["edits"]), 5)

    def test_without_own_changes_the_league_recipe_itself_is_built(self):
        with mock.patch.object(modpack_sources, "_build_project", return_value="built") as build:
            self.assertEqual(modpack_sources.build_project("plan", "/x/league.json", None), "built")
        build.assert_called_once_with("plan", "/x/league.json", None, None, None)

    def test_the_pictures_reach_the_step_that_writes_them(self):
        kits, seen = own.Own(), []
        kits["12H0"] = {}
        with mock.patch.object(mod_build, "_build_and_publish", side_effect=lambda *a, **k: seen.append(k["_own_uniforms"])):
            mod_build.build(mod_build.BuildPlan("a.iso", "b.iso"), None, _own_uniforms=kits)
        self.assertIs(seen[0], kits)
        import inspect
        self.assertIn("_own_uniforms=_own_uniforms", inspect.getsource(mod_build._build_and_publish))

    def test_a_merged_recipe_keeps_the_place_of_every_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).absolute()
            full, mine = str(base / "full/c.png"), str(base / "mine/p.png")
            recipe = dict(PURPOSE, edits=[portrait("assets/a.png"), card(full)])
            path, replaced = modpack_sources._with_own_edits(base / "league.json", recipe, [portrait(mine, "0300")], folder)
            made = json.loads(Path(path).read_text(encoding="utf-8"))
        self.assertEqual((replaced, [e["png"] for e in made["edits"]]), (0, [str(base / "assets/a.png"), full, mine]))

    def test_faces_under_a_new_head_are_named(self):
        from mod_editor.core import nfl2k5_player_heads as heads
        edits = [dict(kind="live_face", face_id=i, family="f", png="x") for i in ("0201", "0202", "0300")] + [portrait("p")]
        with mock.patch.object(heads, "players", return_value=[dict(photo=201, name="Some Player"), dict(photo=999, name="Another")]):
            self.assertEqual(own.hidden_faces(edits, "bank"), ["Some Player"])
        self.assertEqual((own.hidden_faces(edits, ""), own.faces_words([])), ([], ""))
        self.assertEqual(own.faces_words(["Some Player"]), "Your own face picture of Some Player will not be seen in the game: this player wears one of our new 3D heads.")

    def test_counts_for_the_page(self):
        found = own.counts([torso("t"), helmet("h", "helmet00"), digit("d"), portrait("p")])
        self.assertEqual((found["own"], found["others"], found["helmets_without_card"], found["helmets_only_a"]), (3, 1, 1, 1))
        found = own.counts([helmet("h"), card("c")])
        self.assertEqual((found["own"], found["others"], found["helmets_without_card"], found["helmets_only_a"]), (1, 1, 0, 0))


class WithoutTheLeagueArtwork(unittest.TestCase):
    """"Include SOFTDRINK league artwork" is off: the project is built as it always was, and what a later step of ours painted over
    comes back at the end."""

    def test_the_project_is_built_whole_and_its_pictures_reach_the_last_step(self):
        import tempfile
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder:
            png = str(Path(folder) / "t.png"); Image.new("RGBA", (512, 256), (1, 2, 3, 255)).save(png); seen = {}
            edits = [torso(png), portrait("p")]
            service = mock.Mock(); service.preflight_project.return_value = dict(PURPOSE, edits=edits)
            session = mock.Mock(spec=[])
            def build(plan, progress, _project_builder=None, require_change=False, _own_uniforms=None):
                seen["kits"] = _own_uniforms; _project_builder("stage"); return {"steps": []}
            with mock.patch.object(mod_build, "build", side_effect=build), mock.patch.object(own, "as_built", return_value={"12H0": {"1 jersey00": "x"}}), \
                    mock.patch("mod_editor.core.nfl2k5_model_project.plan_rows", return_value=[]), mock.patch("mod_editor.core.nfl2k5_model_project.validate_build_plan"), \
                    mock.patch.object(mod_build, "_edit_survival_snapshot", return_value=None), mock.patch.object(mod_build, "preflight_project_options"):
                mod_build._build_with_project(mod_build.BuildPlan("a.iso", "b.iso"), service, None, session)
        service.build.assert_called_once()
        self.assertEqual(seen["kits"].built, {"12H0": {"1 jersey00": "x"}})
        (kit, chunks), = seen["kits"].items(); value = chunks[1]["jersey00"]
        self.assertIsInstance(value, bytes); self.assertEqual(own._pixels(value).shape, (256, 512, 4))

    def test_only_a_picture_that_was_changed_is_written_again(self):
        files = {"D": b"old"}; kits = own.Own(); kits["12H0"] = {1: {"jersey00": "a"}, 12: {"helmet02": "b"}}
        kits.built = {"12H0": {"1 jersey00": "s1", "12 helmet02": "s2"}}; wrote, asked = [], []
        def run(now):
            wrote.clear(); asked.clear()
            disc = mock.MagicMock()
            with mock.patch("mod_editor.core.nfl2k5_music_archive.Disc", return_value=disc), mock.patch.object(own, "_entries", return_value={}), \
                    mock.patch.object(own, "_entry", return_value=object()), mock.patch.object(own.art, "_spans", return_value=[]), \
                    mock.patch.object(own.art, "_read_spans", return_value=files["D"]), mock.patch.object(own, "_now", return_value=now), \
                    mock.patch.object(own.art, "_write_spans", side_effect=lambda *a: wrote.append(a[3])), \
                    mock.patch.object(own, "rebuild", side_effect=lambda k, p, pictures, g: (asked.append(pictures), (b"new", dict(written=[(12, "helmet02")], left_out=[], pictures={"12 helmet02": "s3"})))[1]):
                return own.apply_to_image("disc.iso", kits)
        same = run({"1 jersey00": "s1", "12 helmet02": "s2"})
        self.assertEqual((wrote, asked, same["written"], same["user_notes"], same["state"]), ([], [], 0, [], "applied"))
        self.assertEqual(same["kits"]["12H0"]["kept"], {"1 jersey00": "s1", "12 helmet02": "s2"})
        one = run({"1 jersey00": "s1", "12 helmet02": "ours"})
        self.assertEqual((wrote, asked), ([b"new"], [{12: {"helmet02": "b"}}]))
        self.assertEqual(one["kits"]["12H0"]["kept"], {"1 jersey00": "s1"})
        self.assertEqual(one["user_notes"], ["Your own uniform pictures: 1 of 2 had been changed by a later step and is as you made it again."])

    def test_the_end_check_reads_kept_and_written_pictures(self):
        receipt = dict(kits={"12H0": dict(written=[(12, "helmet02")], kept={"1 jersey00": "s1"}, pictures={"12 helmet02": "s3"})})
        with mock.patch("mod_editor.core.nfl2k5_music_archive.Disc", return_value=mock.MagicMock()), mock.patch.object(own, "_entries", return_value={}), \
                mock.patch.object(own, "_entry", return_value=mock.Mock(size=1)):
            with mock.patch.object(own, "_now", return_value={"1 jersey00": "s1", "12 helmet02": "s3"}): self.assertEqual(own.check_image("d", receipt), [])
            with mock.patch.object(own, "_now", return_value={"1 jersey00": "no", "12 helmet02": "s3"}):
                self.assertEqual(len(own.check_image("d", receipt)), 1)

    def test_a_kit_read_picture_by_picture_leaves_the_file_comparison(self):
        from mod_editor.core import nfl2k5_edit_survival as survival
        snap = dict(stage=dict(kits={"12H0": ["a"], "01H0": ["b"]}))
        survival.leave_out_kits(snap, {"12H0": {}}); survival.leave_out_kits(None, {"12H0": {}})
        self.assertEqual(snap["stage"]["kits"], {"01H0": ["b"]})


class TheMenuPictures(unittest.TestCase):
    """Team Select cards and menu logos: later steps of ours draw on some of them, so the user's slots are put back at the end."""

    def test_which_edits_they_are(self):
        small = dict(card("c", 3), resolution=128, side="away")
        self.assertEqual([own._menu_place(e) for e in (card("c"), small, card("c", 2, "unif"), dict(kind="p8_texture", asset_id="p8:3103:mini_h12_0", png="x"),
                                                       dict(kind="p8_texture", asset_id="p8:49:pdalogo", png="x"), portrait("p"))],
                         [("logos", "helm_h12_0"), ("logos128", "helm_a12_3"), ("logos", "unif_h12_2"), ("mini", "mini_h12_0"), None, None])

    def test_a_slot_across_two_archive_files(self):
        self.assertEqual(own._part([(1000, 0, 50), (9000, 50, 200)], 40, 20), [(1040, 0, 10), (9000, 10, 20)])
        self.assertEqual(own._part([(1000, 0, 50), (9000, 50, 200)], 60, 20), [(9010, 0, 20)])

    @unittest.skipUnless(RETAIL and Path(RETAIL).is_file(), "needs the original disc (NFL2K5_RETAIL_XISO)")
    def test_every_card_and_logo_is_found_by_its_name(self):
        from mod_editor.core import nfl2k5_historic_styles as hs
        found = own.read_menu(RETAIL, [card("c"), dict(card("c"), resolution=128), card("c", 0, "unif"), dict(kind="p8_texture", asset_id="p8:3103:mini_h12_0"),
                                       dict(kind="p8_texture", asset_id="p8:3096:12_flipchip_00_h0"), dict(kind="p8_texture", asset_id="p8:3102:logo_12_0")])
        self.assertEqual(len(found), 6)
        for (name, member), slot in found.items(): self.assertEqual(hs.slot_name(slot), member, name)


class TheHiResPackIsRefusedFirst(unittest.TestCase):
    def test_before_anything_is_read(self):
        plan = mod_build.BuildPlan("missing.iso", "out.iso", hires_pack=True, hires_folder="x")
        for call in (lambda: modpack_sources.build_project(plan, "missing.json", None), lambda: mod_build.build_with_league(plan, "missing.json", None)):
            with self.assertRaises(ValueError) as caught: call()
            self.assertIn(mod_build.HIRES_LEAGUE_ARTWORK, str(caught.exception))


class TheBuildPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from mod_editor.gui.build_panel_qt import BuildPanel
        self.panel = BuildPanel(available={})
        self.addCleanup(self.close)

    def close(self):
        """The page goes at once, not "later": its Hi-res space check waits on a timer and would start when the tests are over."""
        from PyQt5 import sip
        self.panel._pool.waitForDone(60_000); sip.delete(self.panel)

    def project(self, *edits):
        session = types.SimpleNamespace(iter_project_png_edits=lambda: iter([types.SimpleNamespace(asset_id=str(i)) for i in range(len(edits))]),
                                        canonical_document=lambda: dict(PURPOSE, edits=list(edits)))
        self.panel._facade = types.SimpleNamespace(_session=session, modified_count=len(edits))

    def test_it_says_how_many_own_pictures_go_on_top(self):
        self.project(torso("t"), helmet("h"), digit("d"))
        self.assertEqual(self.panel.own_art_text(), "")                       # our art is off: the project is built as always
        self.panel.softdrink_project_check.setChecked(True)
        self.assertEqual(self.panel.own_art_label.text(), "Your 3 own uniform pictures go on top of the SOFTDRINK art. Team Select keeps showing "
                         "the SOFTDRINK helmet unless you change the helmet cards of that uniform too.")
        self.assertFalse(self.panel.own_art_label.isHidden())
        self.project(torso("t")); self.panel._refresh()
        self.assertEqual(self.panel.own_art_label.text(), "Your 1 own uniform picture goes on top of the SOFTDRINK art.")
        self.panel.softdrink_project_check.setChecked(False)
        self.assertTrue(self.panel.own_art_label.isHidden())

    def test_an_open_project_no_longer_blocks_the_league_artwork(self):
        self.project(torso("t"))
        self.panel.softdrink_project_check.setChecked(True)
        self.panel.softdrink_project_field.setText(__file__)
        self.assertNotIn("clean session", self.panel.blocker() or "")

    def test_the_hi_res_box_is_gray_beside_the_league_artwork(self):
        hires, league = self.panel.hires_pack_check, self.panel.softdrink_project_check
        hires.setEnabled(True); self.panel._hires_disc_allows = True
        league.setChecked(True)
        self.assertFalse(hires.isEnabled()); self.assertFalse(self.panel.hires_league_label.isHidden())
        self.assertEqual(hires.toolTip(), mod_build.HIRES_LEAGUE_ARTWORK)
        league.setChecked(False)
        self.assertTrue(hires.isEnabled()); self.assertTrue(self.panel.hires_league_label.isHidden())
        hires.setChecked(True); self.panel._refresh()
        self.assertFalse(league.isEnabled())
        hires.setChecked(False); self.panel._refresh()
        self.assertTrue(league.isEnabled())

    def test_both_boxes_of_an_older_project_are_refused_on_the_page(self):
        self.panel.softdrink_project_field.setText(__file__)
        self.panel.hires_pack_check.setChecked(True); self.panel.softdrink_project_check.setChecked(True)
        self.assertEqual(self.panel.blocker(), mod_build.HIRES_LEAGUE_ARTWORK)
        self.assertTrue(self.panel.hires_pack_check.isEnabled())               # so that either one can be switched off

    def test_make_my_disc_hands_the_open_project_to_the_build(self):
        plan = mod_build.BuildPlan(__file__, "out.iso")
        import threading
        self.project(torso("t")); f = self.panel._facade
        f._lock, f._cache, f.build_service, f.source_path, f.source_ready = threading.RLock(), "cache", "service", Path(__file__), False
        with mock.patch.object(mod_build, "build_with_league", return_value={}) as build:
            self.panel._run_build(plan, None, True, "league.json")
        build.assert_called_once_with(plan, "league.json", None, own=("service", "cache", f._session))


@unittest.skipUnless(RETAIL and Path(RETAIL).is_file(), "needs the original disc (NFL2K5_RETAIL_XISO)")
class IntoTheUniformsFile(unittest.TestCase):
    KIT = "12H0"

    @classmethod
    def setUpClass(cls):
        import nfl_txtr
        from mod_editor.core import nfl2k5_music_archive as archive
        cls.T = nfl_txtr
        with archive.Disc(RETAIL, descriptors=()) as disc:
            entry = own._entry(own._entries(disc), cls.KIT); cls.package = disc.read_entry_range(entry, 0, entry.size)
        cls.chunks = nfl_txtr.parse_chunks(cls.package)

    def now(self, package, index, name):
        chunk = self.T.parse_chunks(package)[index]
        return own.art.picture(self.T.decode_chunk(package, chunk)[0], chunk, name)

    def drawn(self, index, name, noise=False):
        out = self.now(self.package, index, name).copy(); h, w = out.shape[:2]; y, x = np.mgrid[:h, :w]
        out[..., 0], out[..., 1], out[..., 2] = x * 255 // w, y * 255 // h, ((x // 16 + y // 16) & 1) * 200
        if noise: out[..., :3] = np.random.default_rng(index).integers(0, 256, (h, w, 3))
        return out

    def test_a_jersey_a_helmet_and_a_number(self):
        pictures = {1: {"jersey00": self.drawn(1, "jersey00")}, 12: {"helmet02": self.drawn(12, "helmet02")}, 20: {"55": self.drawn(20, "55")}}
        new, note = own.rebuild(self.KIT, self.package, pictures, self.package)
        self.assertEqual((note["written"], note["left_out"], note["fewer_colours"]), ([(1, "jersey00"), (12, "helmet02"), (20, "55")], [], []))
        self.assertEqual(len(new), len(self.package))
        for index, name in note["written"]:
            want, got = pictures[index][name], self.now(new, index, name); seen = want[..., 3] > 0
            self.assertEqual(got.shape, want.shape); self.assertTrue((got[..., 3][~seen] == 0).all() if index == 20 else True)
            self.assertLess(np.abs(got[..., :3].astype(int) - want[..., :3])[seen].mean(), 8, name)
        moved = {1, 2, 12, 20, own.SMALL["splayer"]}                            # the pants keep their picture, only their packing may change
        for i, (a, b) in enumerate(zip(self.chunks, self.T.parse_chunks(new))):
            if i not in moved: self.assertEqual(self.package[a.offset:a.end_offset], new[b.offset:b.end_offset], i)
        np.testing.assert_array_equal(self.now(new, 2, "pants00"), self.now(self.package, 2, "pants00"))
        self.assertFalse(np.array_equal(self.now(new, 1, "jersey00_mud"), self.now(self.package, 1, "jersey00_mud")))
        self.assertEqual(own.shas(new, note["written"]), note["pictures"])
        again, second = own.rebuild(self.KIT, new, pictures, self.package)
        self.assertEqual(own.shas(again, second["written"]), note["pictures"])

    def test_a_number_of_another_size_stays_the_users_size(self):
        big = np.repeat(np.repeat(self.drawn(20, "55"), 2, 0), 2, 1)
        first, _ = own.rebuild(self.KIT, self.package, {20: {"55": big}}, self.package)
        self.assertEqual(self.now(first, 20, "55").shape, big.shape)
        back, _ = own.rebuild(self.KIT, first, {20: {"55": self.drawn(20, "55")}}, self.package)
        self.assertEqual(self.now(back, 20, "55").shape, self.now(self.package, 20, "55").shape)

    def test_a_wrong_size_is_named_and_the_rest_is_written(self):
        pictures = {1: {"jersey00": self.drawn(1, "jersey00")[::2, ::2]}, 20: {"55": self.drawn(20, "55")}, 99: {"x": self.drawn(20, "55")}}
        new, note = own.rebuild(self.KIT, self.package, pictures, self.package)
        self.assertEqual(note["written"], [(20, "55")])
        said = own.result({self.KIT: note}, 3)["user_notes"][1]
        self.assertIn("(12H0): jersey (torso), because it is 256x128, the game's is 512x256", said)

    def test_one_picture_that_cannot_be_made_does_not_take_the_others_with_it(self):
        rng = np.random.default_rng(1); full = rng.integers(0, 256, (128, 128, 4), np.uint8); full[..., 3] = 255
        letters = self.now(self.package, 43, "names").copy(); letters[..., :3] = rng.integers(0, 256, (*letters.shape[:2], 3))
        pictures = {1: {"jersey00": self.drawn(1, "jersey00")}, 20: {"55": full}, 43: {"names": letters}}
        new, note = own.rebuild(self.KIT, self.package, pictures, self.package)
        self.assertIn((1, "jersey00"), note["written"])
        why = {i: w for i, _, w in note["left_out"]}
        self.assertEqual(why.get(20), "a number needs a clear background, and this picture has none")
        if 43 in why: self.assertEqual(why[43], "the letters have too many colours")
        for i, _ in [(k, 0) for k in why]:
            a, b = self.chunks[i], self.T.parse_chunks(new)[i]
            self.assertEqual(self.package[a.offset:a.end_offset], new[b.offset:b.end_offset])

    def test_an_own_muddy_sock_beside_an_own_clean_one(self):
        clean, muddy = self.drawn(4, "socks00"), self.now(self.package, 4, "socks00_mud").copy(); muddy[..., :3] = (90, 60, 30)
        new, note = own.rebuild(self.KIT, self.package, {4: {"socks00": clean, "socks00_mud": muddy}}, self.package)
        self.assertEqual(note["written"], [(4, "socks00"), (4, "socks00_mud")])
        self.assertLess(np.abs(self.now(new, 4, "socks00_mud")[..., :3].astype(int) - muddy[..., :3]).mean(), 4)
        self.assertLess(np.abs(self.now(new, 4, "socks00")[..., :3].astype(int) - clean[..., :3]).mean(), 10)

    def test_the_facemask_colour(self):
        new, note = own.rebuild(self.KIT, self.package, {own.UNIF: {"colours": [0xFF112233, 0xFF445566]}}, self.package)
        self.assertEqual(note["written"], [(0, "colours")])
        self.assertEqual(new[:own.COLOUR_AT] + self.package[own.COLOUR_AT:own.COLOUR_AT + 8] + new[own.COLOUR_AT + 8:], self.package)
        self.assertEqual(new[own.COLOUR_AT:own.COLOUR_AT + 8], bytes.fromhex("332211ff665544ff"))


if __name__ == "__main__":
    unittest.main()
