"""One build plan applies every executable patch to one copy and returns one receipt."""

from __future__ import annotations

import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for entry in (ROOT, ROOT / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from mod_editor.core import mod_build, nfl2k5_throw_tuning as tt  # noqa: E402
from nfl2k5_edge_rename_test import build_edge_synthetic_xbe  # noqa: E402
from nfl2k5_throw_tuning_test import _build_synthetic_xbe  # noqa: E402


class ModBuildTests(unittest.TestCase):
    def test_dated_free_agents_are_selected_for_softdrink_build_inputs(self):
        from mod_editor.core import nfl2k5_roster_records as records
        source = {"fr_free_agents": {"date": "2026-09-29", "selected": 236,
                                     "source": "roster_2026.csv"},
                  "free_agent_pool": [{} for _ in range(239)]}
        for modern, pooled, selected in ((True, True, True), (False, True, False),
                                         (True, False, False)):
            plan = mod_build.BuildPlan("source", "target", roster_edits="edits.json",
                                       season_2026=modern, position_pools=pooled)
            with mock.patch.object(records, "read_edits", return_value=source), \
                 mock.patch.object(records, "apply", return_value={"log": []}) as apply:
                mod_build._apply_roster_history(plan, "target", {"steps": []}, lambda *args: None)
            authored = apply.call_args.args[1]
            self.assertEqual(authored.get("modern_free_agents") == "2026-10-05", selected)
        self.assertNotIn("modern_free_agents", source)

    def test_colour_receipt_is_published_with_the_disc_and_stale_receipts_are_removed(self):
        from mod_editor.core import nfl2k5_modern_color as colour
        settings = colour.default_settings()
        settings["values"]["turf.value_lift"] = 3.1
        colour_receipt = dict(schema=colour.RECEIPT_SCHEMA, settings=settings,
                              settings_sha256=colour.settings_id(settings), bundle_pins={})
        def staged(plan, *_args, **_kwargs):
            Path(plan.target).write_bytes(b"built synthetic image")
            if plan.modern_color:
                colour._save_image_receipt(plan.target, colour_receipt)
            return dict(steps=[], result={}, plan=plan.to_recipe())
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(mod_build, "_build", side_effect=staged):
            source, target = Path(tmp) / "source.iso", Path(tmp) / "output.iso"
            source.write_bytes(b"synthetic source")
            result = mod_build.build(mod_build.BuildPlan(str(source), str(target), modern_color=True,
                                                       modern_color_settings=settings))
            self.assertEqual(colour.read_image_receipt(target), colour_receipt)
            self.assertEqual(result["target"], str(target))
            self.assertEqual(target.read_bytes(), b"built synthetic image")
            mod_build.build(mod_build.BuildPlan(str(source), str(target), overwrite=True))
            self.assertFalse(colour.receipt_path(target).exists())

    def test_colour_preflight_routes_custom_parameters_and_refuses_before_copy(self):
        from mod_editor.core import nfl2k5_modern_color as colour
        from mod_editor.core import build_io
        settings = colour.default_settings()
        settings["values"]["turf.value_lift"] = 3.1
        with tempfile.TemporaryDirectory() as tmp:
            source, target = Path(tmp) / "source.iso", Path(tmp) / "output.iso"
            source.write_bytes(b"synthetic source")
            with mock.patch.object(tt, "is_disc_image", return_value=True), \
                 mock.patch.object(tt, "_naming_source_preflight", return_value=None), \
                 mock.patch.object(tt, "_check_installed_runtime_settings"), \
                 mock.patch.object(mod_build, "_xbe_bytes", return_value=b"synthetic executable"), \
                 mock.patch.object(colour, "xbe_status", return_value="retail"), \
                 mock.patch.object(colour, "check_image_request", side_effect=ValueError("Choose original retail source")) as check, \
                 mock.patch.object(build_io, "copy_image") as copy:
                with self.assertRaisesRegex(ValueError, "original retail"):
                    mod_build.preflight_plan(mod_build.BuildPlan(str(source), str(target), modern_color=True,
                                                                 modern_color_settings=settings))
                check.assert_called_once_with(source, settings, receipt=None)
                copy.assert_not_called()
                self.assertFalse(target.exists())

    def test_plan_applies_all_xbe_patches_in_one_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "default.xbe"
            source.write_bytes(build_edge_synthetic_xbe())     # seeds the throw, cave and EDGE retail sites
            target = Path(tmp) / "built.xbe"
            plan = mod_build.BuildPlan(str(source), str(target), throw=True, max_deep_yards=80.0, realistic_flight=True,
                                       catch_slider=True, accel_ramp=True, draft_ai=True, edge_rename=True,
                                       returner_fix=True, name="test")
            events = []
            receipt = mod_build.build(plan, lambda msg, a, b: events.append(msg))
            self.assertEqual(receipt["steps"][0]["step"], "xbe")
            self.assertEqual(receipt["steps"][0]["catch_slider"], "applied")
            self.assertEqual(receipt["steps"][0]["accel_ramp"], "applied")
            self.assertEqual(receipt["steps"][0]["draft_ai"], "applied")
            self.assertEqual(receipt["steps"][0]["edge_rename"], "applied")
            self.assertEqual(receipt["steps"][0]["returner_fix"], "applied")
            state = mod_build.inspect(target)
            self.assertEqual(state["throw"], tt.TuningSettings(80.0, 0.0, True))
            self.assertEqual(state["draft_ai"], "applied")
            self.assertEqual(state["edge_rename"], "applied")
            self.assertEqual(state["returner_fix"], "applied")
            self.assertEqual(state["progression"], "foreign")      # the EDGE fixture has no aging tables
            self.assertTrue(events)
            self.assertEqual(receipt["plan"]["name"], "test")
            self.assertNotIn("source", receipt["plan"])

    def test_refuses_same_file_and_scorebug_on_bare_xbe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "default.xbe"
            source.write_bytes(_build_synthetic_xbe())
            with self.assertRaises(ValueError):
                mod_build.build(mod_build.BuildPlan(str(source), str(source), throw=True))
            with self.assertRaises(ValueError):
                mod_build.build(mod_build.BuildPlan(str(source), str(Path(tmp) / "x.xbe"), scorebug=True))

    def test_availability_reports_optional_modules(self) -> None:
        avail = mod_build.availability()
        self.assertTrue(avail["throw"] and avail["catch_slider"])
        # The ESPN scorebug used to be gated on two developer-only files, so every install but
        # the maintainer's said "Not available in this build" and the ADVANCED preset skipped
        # it.  Its retail inputs and its derived art now come from the user's own disc image,
        # so availability is true in a release tree too: what it reports is whether this build
        # can DO the work, and the source is judged when the build runs.
        self.assertTrue(avail["scorebug"])
        self.assertIn("edge_rename", avail)
        self.assertIn("commentary", avail)

    def test_scorebug_availability_follows_the_generator_not_local_assets(self) -> None:
        """True without the developer asset folder; false when the generator cannot run."""

        from mod_editor.core import nfl2k5_scorebug_source_art as art

        missing = Path(tempfile.gettempdir()) / "definitely-not-a-scorebug-asset-folder"
        with mock.patch.object(art, "DEVELOPER_ASSETS", missing):
            self.assertTrue(art.available())
            self.assertTrue(mod_build.availability()["scorebug"])
        with mock.patch.object(art, "AUDIT", missing / "audit.json"):
            self.assertTrue(art.available())
        from mod_editor.core import nfl2k5_scorebug_resources as resources
        with mock.patch.object(resources, "PATCHED_SHA256", {}):
            self.assertFalse(art.available())
            self.assertFalse(mod_build.availability()["scorebug"])





class PresetTests(unittest.TestCase):
    """SOFTDRINK presets: basic = the 2004 game + the 2K5 fixes; advanced = everything modern; experimental = + rough edges."""

    def test_basic_keeps_the_game_in_2004(self) -> None:
        plan = mod_build.apply_preset(mod_build.BuildPlan(source="s", target="t"), "softdrink_basic")
        self.assertTrue(plan.throw and plan.realistic_flight and plan.catch_slider and plan.draft_ai
                        and plan.returner_fix and plan.kick_power)
        # nothing that changes the 2004 rules, names or presentation
        self.assertFalse(plan.edge_rename or plan.kick_rules or plan.overtime or plan.accel_ramp or plan.progression
                         or plan.scorebug or plan.arc_by_distance or plan.scheme_labels or plan.camera
                         or plan.position_pools or plan.season_2026 or plan.widescreen or plan.kickoff_alignment or plan.seven_on_seven)
        self.assertEqual(plan.max_deep_yards, 80.0)
        self.assertEqual((plan.source, plan.target), ("s", "t"))
        self.assertIn("basic", plan.name)

    def test_advanced_is_a_superset_of_basic_except_the_kick_split(self) -> None:
        basic = mod_build.PRESETS["softdrink_basic"]
        advanced = mod_build.PRESETS["softdrink_advanced"]
        for key, value in basic.items():
            if value is True and key != "kick_power":
                self.assertTrue(advanced.get(key), key)
        # advanced carries the modern spots (which include the power re-spacing), not the power-only fix
        self.assertTrue(advanced["kick_rules"]); self.assertFalse(advanced["kick_power"])
        plan = mod_build.apply_preset(mod_build.BuildPlan(source="s", target="t"), "softdrink_advanced")
        self.assertTrue(plan.accel_ramp and plan.progression and not plan.scorebug and plan.arc_by_distance and plan.position_pools
                        and plan.season_2026 and plan.edge_rename and plan.overtime and plan.camera and plan.scheme_labels)
        self.assertFalse(plan.widescreen or plan.kickoff_alignment or plan.seven_on_seven)

    def test_experimental_is_advanced_plus_widescreen_and_kickoff_lineup(self) -> None:
        advanced = mod_build.PRESETS["softdrink_advanced"]
        experimental = mod_build.PRESETS["softdrink_experimental"]
        for key, value in advanced.items():
            if value is True:
                self.assertTrue(experimental.get(key), key)
        plan = mod_build.apply_preset(mod_build.BuildPlan(source="s", target="t"), "softdrink_experimental")
        self.assertTrue(plan.widescreen and plan.kickoff_alignment)
        self.assertFalse(plan.seven_on_seven)  # v2 is released as an opt-in; every preset leaves it off
        self.assertIn("experimental", plan.name)

    def test_every_preset_names_every_toggle(self) -> None:
        toggles = {k for k in mod_build.PRESETS["softdrink_experimental"]}
        for name, values in mod_build.PRESETS.items():
            self.assertEqual(set(values), toggles, name)
            self.assertIn(name, mod_build.PRESET_TITLES)

    def test_playbook_packs_are_off_by_default_and_need_a_disc(self) -> None:
        """A community book is a user choice like commentary: never in a preset."""

        plan = mod_build.BuildPlan(source="s", target="t")
        self.assertEqual(plan.playbook_packs, ())
        self.assertIn("playbook_packs", plan.to_recipe())
        for name, values in mod_build.PRESETS.items():
            self.assertNotIn("playbook_packs", values, name)
        self.assertTrue(mod_build.availability()["playbook_packs"])
        self.assertEqual(mod_build.inspect.__doc__ is None, False)
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "default.xbe"
            source.write_bytes(_build_synthetic_xbe())
            with self.assertRaisesRegex(ValueError, "playbook packs need a disc image"):
                mod_build.build(mod_build.BuildPlan(
                    str(source), str(Path(tmp) / "out.xbe"),
                    playbook_packs=(str(ROOT / "data" / "playbooks" / "modern_gun_core.2k5book"),),
                ))

    @mock.patch("mod_editor.core.nfl2k5_disc_extents.validate_image", side_effect=lambda target: {"fixture": True})
    @mock.patch("mod_editor.core.xdvdfs_compact.finish_private",
                side_effect=lambda target, **_: {"output_bytes": Path(target).stat().st_size})
    def test_playbook_pack_step_lands_in_the_receipt(self, _compact, _extents) -> None:
        # ig: sd2's final extent gate reads the image's XDVDFS tree; this fixture has none (real extent checks live in
        # test_nfl2k5_disc_extents and test_xdvdfs_compact_extent_guard).
        # This routing fixture pretends a bare XBE is a disc. Real compact
        # directory and payload checks live in test_xdvdfs_compact.
        from mod_editor.core import nfl2k5_playbook_pack as packs

        seed = ROOT / "data" / "playbooks" / "modern_gun_core.2k5book"
        calls: list[tuple[str, list[str]]] = []

        def fake_apply(target, paths, progress=None, collector=None):
            calls.append((str(target), [Path(p).name for p in paths]))
            if progress:
                progress("Installing “Modern Gun Core” into ATL")
            pack = packs.load_pack(seed)
            return {"status": "applied", "packs": [{
                "pack": seed.name, "name": pack.book.name, "author": pack.book.author,
                "version": pack.book.version, "license": pack.book.license,
                "authored_on": pack.book.team, "book_fingerprint": pack.base.book_fingerprint,
                "formations": len(pack.formations), "plays": len(pack.plays),
                "books": [{"team": "ATL", "outer_index": 308, "retargeted": False,
                           "formations": 39, "plays": 254, "nodes": 2746, "changed_bytes": 2450}],
            }]}

        real_apply = packs.apply_packs_to_image
        real_is_image = mod_build.tt.is_disc_image
        real_inspect = mod_build.inspect
        pretend_image = lambda _path: True   # noqa: E731 - only the plan's image gate

        def for_real(function):
            # reads and writes the real container; only the plan gate is pretending
            def call(*args, **options):
                before, mod_build.tt.is_disc_image = mod_build.tt.is_disc_image, real_is_image
                try:
                    return function(*args, **options)
                finally:
                    mod_build.tt.is_disc_image = before
            return call

        real_check_menus = mod_build._check_playbook_menus
        real_check_scoring = mod_build._check_playbook_scoring
        menu_checks: list[str] = []

        def fake_check_menus(target, progress):
            # The real gate opens the image's PLAY books; this test's target is a synthetic XBE that only
            # pretends to be a disc image, so record the call and answer like a clean one-book image.
            menu_checks.append(str(target))
            return {"books": 1, "problems": 0}

        packs.apply_packs_to_image = fake_apply
        mod_build.tt.is_disc_image = pretend_image
        mod_build.inspect = for_real(real_inspect)
        mod_build._check_playbook_menus = fake_check_menus
        mod_build._check_playbook_scoring = lambda target, progress: {"books": 1, "faults": 0, "status": "applied"}
        try:
            # This synthetic XBE also supplies the new disc-only uniform stage. It holds no stadium files, so nothing follows them.
            with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
                mod_build, "_follow_stadiums", return_value=None,
            ), mock.patch.object(    # steps whose option is off still look whether an earlier build left something to take back
                mod_build, "_xbe_bytes", for_real(mod_build._xbe_bytes),
            ), mock.patch.object(
                mod_build, "_write_xbe_bytes", for_real(mod_build._write_xbe_bytes),
            ), mock.patch.object(    # reads the program of a real disc before and after itself; its own tests are test_b81_uniform_art_2026
                mod_build, "_apply_uniform_art_2026", return_value=None,
            ), mock.patch.object(    # the same; its own tests are test_nfl2k5_moments_name
                mod_build, "_apply_moments_name_in_place",
            ), mock.patch.object(    # counts the places of a real roster; its own tests are test_b81_import_places
                mod_build, "_apply_import_places",
            ), mock.patch.object(    # reads the names in the program of a real disc; its own tests are test_b82_small_y
                mod_build, "_apply_small_y",
            ), mock.patch(
                "mod_editor.core.nfl2k5_unc_bowl_uniforms.apply_to_image",
                return_value={"state": "other_moment_slots", "changed": False},
            ), mock.patch(
                "mod_editor.core.nfl2k5_menu_icon_orientation.apply_to_image",
                return_value={"state": "not_applicable", "written": 0},
            ), mock.patch(
                "mod_editor.core.nfl2k5_menu_icon_uf3.apply_to_image",
                return_value={"state": "not_applicable", "written": 0},
            ), mock.patch(
                "mod_editor.core.nfl2k5_menu_helmet_w2026.apply_to_image",
                return_value={"state": "not_applicable", "written": 0},
            ):
                source = Path(tmp) / "default.xbe"
                source.write_bytes(_build_synthetic_xbe())
                target = Path(tmp) / "out.xbe"
                messages: list[str] = []
                receipt = mod_build.build(
                    mod_build.BuildPlan(str(source), str(target), playbook_packs=(str(seed),)),
                    lambda msg, a, b: messages.append(msg),
                )
        finally:
            packs.apply_packs_to_image = real_apply
            mod_build.tt.is_disc_image = real_is_image
            mod_build.inspect = real_inspect
            mod_build._check_playbook_menus = real_check_menus
            mod_build._check_playbook_scoring = real_check_scoring
        # vb2's play-menu gate runs once, after the last playbook writer, and lands in the receipt.
        self.assertEqual(len(menu_checks), 1)
        self.assertEqual(receipt["playbook_menus"], {"books": 1, "problems": 0})
        self.assertEqual(receipt["playbook_scoring"], {"books": 1, "faults": 0, "status": "applied"})
        step = next(s for s in receipt["steps"] if s["step"] == "playbook_packs")
        self.assertEqual(step["status"], "applied")
        self.assertEqual(len(step["packs"]), 1)
        entry = step["packs"][0]
        self.assertEqual(entry["pack"], "modern_gun_core.2k5book")
        self.assertEqual(entry["name"], "Modern Gun Core")
        self.assertEqual(entry["license"], "CC0-1.0")
        self.assertEqual(entry["authored_on"], "ATL")
        self.assertEqual([b["team"] for b in entry["books"]], ["ATL"])
        self.assertEqual(list(receipt["plan"]["playbook_packs"]), [str(seed)])
        self.assertEqual(calls[0][1], ["modern_gun_core.2k5book"])
        self.assertTrue(any("playbook packs" in m for m in messages))
        self.assertEqual(receipt["result"]["playbook_packs"], "n/a")

    def test_unknown_preset_is_refused_and_names_are_kept(self) -> None:
        with self.assertRaises(KeyError):
            mod_build.apply_preset(mod_build.BuildPlan(source="s", target="t"), "nope")
        plan = mod_build.apply_preset(mod_build.BuildPlan(source="s", target="t", name="mine"), "softdrink_basic")
        self.assertEqual(plan.name, "mine")


if __name__ == "__main__":
    unittest.main()
