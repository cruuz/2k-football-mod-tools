"""The one disc step for all player model parts: parts as data, missing parts, one write, growth checks.

NFL2K5_B81_CANDIDATE_DISC (a beta 81 standard build, read only) is needed for the disc tests; nothing is written to it."""
from __future__ import annotations

import os
import sys
import types
import unittest
from functools import lru_cache
from pathlib import Path
from unittest import mock

from mod_editor.core import mod_build
from mod_editor.core import nfl2k5_captain_patch as captain
from mod_editor.core import nfl2k5_guardian_cap_nxt as cap
from mod_editor.core import nfl2k5_hair_styles as hair
from mod_editor.core import nfl2k5_memory_budget as budget
from mod_editor.core import nfl2k5_player_parts as parts
from mod_editor.core import nfl2k5_player_scenes as scenes

DISC = Path(os.environ.get("NFL2K5_B81_CANDIDATE_DISC", ""))


@lru_cache(maxsize=1)
def outer3() -> bytes:
    """The disc's player models with today's hair (a disc from before a change of the hair points is brought up to date)."""
    payload = scenes.read_outer3(DISC)
    return payload if hair.collection_status(payload) == "applied" else scenes.compose(payload)[0]


def stand_in(material="TEST_piece", from_disc=False):
    """Another owner's part: the cap's far shell again, under its own name, without a texture."""
    row = cap.pieces()[parts.LO_BODY][0]
    piece = parts.Piece(owner="equipment", material=material, like="SHOE_tapes", records=row.records, strips=row.strips)
    common = dict(available=lambda: True, resources=lambda payload: [], RESOURCE_MEMORY=0)
    if from_disc:
        def pieces_for(payload):
            assert not parts.has_collection(payload) and captain.collection_status(payload) == "applied"
            return {parts.LO_BODY: [piece]}
        return types.SimpleNamespace(pieces_for=pieces_for, PIECE_MEMORY=40_000, **common)
    return types.SimpleNamespace(pieces=lambda: {parts.LO_BODY: [piece]}, **common)


class RegistryTests(unittest.TestCase):
    def test_a_missing_or_unavailable_part_is_left_out_and_named(self):
        found, missing = scenes.owners([("nfl2k5_no_such_part", "nothing"), ("nfl2k5_guardian_cap_nxt", "guardian cap")])
        self.assertEqual((found, missing), ([cap], ["nothing"]))
        with mock.patch.object(cap, "available", lambda: False):
            self.assertEqual(scenes.owners([("nfl2k5_guardian_cap_nxt", "guardian cap")]), ([], ["guardian cap"]))

    def test_a_damaged_part_stops_the_build(self):
        name = "mod_editor.core.nfl2k5_test_damaged_part"

        class Finder:
            @staticmethod
            def find_spec(full, _path=None, _target=None):
                if full == name:
                    raise ModuleNotFoundError("No module named 'something_else'", name="something_else")
        sys.meta_path.insert(0, Finder)
        self.addCleanup(sys.meta_path.remove, Finder)
        with self.assertRaises(ModuleNotFoundError):
            scenes.owners([("nfl2k5_test_damaged_part", "damaged")])

    def test_a_64_mb_build_gets_no_added_parts(self):
        plan = types.SimpleNamespace(console_memory=64)
        found, missing = mod_build._player_scene_owners(plan)
        self.assertEqual((found, len(missing)), ([], len(scenes.OWNER_MODULES)))
        on = {"hair_styles": True, "guardian_caps_2026": True}
        self.assertFalse(budget._player_pieces(on, 64))
        self.assertTrue(budget._player_pieces(on, 128))
        self.assertFalse(budget._player_pieces({"hair_styles": False}, 128))
        self.assertNotIn("guardian_cap_nxt", budget.owners({**on, "guardian_caps_2026": False}, 128))
        self.assertIn("guardian_cap_nxt", budget.owners(on, 128))

    def test_the_cap_goes_in_only_with_its_option_and_is_never_dropped_silently(self):
        off, on = (types.SimpleNamespace(console_memory=128, guardian_caps_2026=v) for v in (False, True))
        self.assertNotIn(cap, mod_build._player_scene_owners(off)[0])
        self.assertIn(cap, mod_build._player_scene_owners(on)[0])
        with mock.patch.object(cap, "available", return_value=False):
            mod_build._player_scene_owners(off)
            with self.assertRaisesRegex(ValueError, "files are missing"):
                mod_build._player_scene_owners(on)
        plan = mod_build.apply_preset(mod_build.BuildPlan("s", "t"), "softdrink_experimental")
        self.assertTrue(plan.guardian_caps_2026 and plan.hair_styles)
        self.assertEqual(cap.BUILD_KEY, scenes.OPTIONS["nfl2k5_guardian_cap_nxt"])
        self.assertIn("NEEDS HAIR STYLES", cap.HELP_TEXT)

    def test_the_owners_code_comes_last_and_in_the_pool_order(self):
        from mod_editor.core import nfl2k5_xbe_space as space
        self.assertEqual([m.OWNER for m in scenes.with_code(scenes.owners()[0])],
                         [o for o in space.LATE_OWNERS if o in {m.OWNER for m in scenes.owners()[0] if hasattr(m, "OWNER")}])
        self.assertGreater(space.LATE_OWNERS.index(cap.OWNER), space.LATE_OWNERS.index(space.SIM_INT_TAIL_OWNER))

    def test_the_guardian_code_goes_in_only_with_its_models(self):
        for receipt in ({}, {"player_models": {"added": []}}):
            mod_build._apply_player_parts_code(types.SimpleNamespace(), None, receipt, None)   # touches no disc
            self.assertNotIn("steps", receipt)


@unittest.skipUnless(DISC.is_file(), "NFL2K5_B81_CANDIDATE_DISC required")
class DiscTests(unittest.TestCase):
    def test_all_parts_together_repeat_exactly_and_come_off(self):
        using = [stand_in(), *scenes.owners()[0]]
        grown, receipt = scenes.compose(outer3(), using)
        self.assertEqual((hair.collection_status(grown), captain.collection_status(grown), cap.resource_status(grown)),
                         ("applied", "applied", "applied"))
        self.assertIn("TEST_piece", parts.added_materials(parts.LO_BODY, parts.scene(grown, parts.LO_BODY)))
        self.assertEqual(scenes.compose(grown, using)[0], grown)
        cut = [stand_in(from_disc=True), *using[1:]]                    # the same part, cut from the disc's own bytes
        self.assertEqual(scenes.compose(grown, cut)[0], grown)
        self.assertGreaterEqual(scenes.memory_estimate(cut), receipt["pieces"]["memory_growth"])
        without, _ = scenes.compose(grown, using[1:])
        self.assertEqual(without, scenes.compose(outer3(), using[1:])[0])
        real = receipt["pieces"]["memory_growth"]
        self.assertTrue(real <= scenes.memory_estimate(using, in_game=False) <= real * 1.5 + scenes.DEFAULT_RESOURCE_MEMORY)

    def test_the_cap_fits_its_share_of_the_memory_in_a_running_game(self):
        points = {key: sum(len(p.records) // scenes.COPIES[key][0] for p in rows) for key, rows in cap.pieces().items()}
        copies = sum(scenes.COPIES[key][1] * (10 * points[key] + 128 * len(rows)) for key, rows in cap.pieces().items())
        self.assertEqual(scenes.memory_estimate([cap]) - scenes.memory_estimate([cap], in_game=False), copies)
        self.assertLess(scenes.memory_estimate([cap]), 1_000_000)      # MEMORY_BUDGET.md, 12/22

    def test_without_any_added_part_the_disc_keeps_its_look(self):
        for key in parts.KEYS:
            self.assertEqual(parts.scene(scenes.compose(outer3())[0], key), parts.scene(outer3(), key))

    def test_a_disc_with_older_hair_and_captain_patches_is_brought_up_to_date(self):
        payload = scenes.read_outer3(DISC)
        if hair.collection_status(payload) != "previous" or not captain.has_captain_collection(payload):
            self.skipTest("the disc carries today's hair, or no captain patches")
        now, receipt = scenes.compose(payload)
        self.assertEqual((hair.collection_status(now), captain.collection_status(now)), ("applied", "applied"))
        self.assertEqual(receipt["captain_patches"], "applied")
        self.assertEqual(scenes.compose(now)[0], now)
        self.assertEqual(captain.strip_collection(now), hair.compile_collection(captain.strip_collection(payload))[0])

    def test_the_finished_disc_is_checked(self):
        today = mock.patch.object(scenes, "read_outer3", lambda _path, payload=outer3(): payload)
        today.start()
        self.addCleanup(today.stop)
        self.assertEqual(scenes.verify_final(DISC)["status"], "applied")
        with self.assertRaisesRegex(scenes.PlayerScenesError, "did not survive"):
            scenes.verify_final(DISC, scenes.owners()[0])
        with mock.patch.object(scenes, "unused_bytes", lambda _path: 683_000_000):
            with self.assertRaisesRegex(scenes.PlayerScenesError, "683 MB of unused space"):
                scenes.verify_final(DISC)

    def test_too_much_growth_is_refused_before_anything_is_written(self):
        # One more part than any disc carries, so there is always something to write, whatever disc is given. The step
        # must not get as far as opening the disc for writing: the disc in the variable is a real one.
        before, plain = (DISC.stat().st_size, DISC.stat().st_mtime_ns), Path.open

        def read_only(path, mode="r", *args, **kwargs):
            self.assertNotRegex(mode, r"[wax+]", f"{path} would be written")
            return plain(path, mode, *args, **kwargs)
        with mock.patch.object(scenes, "MAX_DISC_GROWTH", -(1 << 62)), mock.patch.object(Path, "open", read_only):
            with self.assertRaisesRegex(scenes.PlayerScenesError, "larger"):
                scenes.apply_to_image(DISC, [stand_in(), *scenes.owners()[0]])
        self.assertEqual((DISC.stat().st_size, DISC.stat().st_mtime_ns), before)


class CombinedOwnerTests(unittest.TestCase):
    def test_the_code_goes_in_in_the_order_the_space_is_given(self):
        import importlib
        from mod_editor.core import nfl2k5_player_scenes as player_scenes
        mods = [importlib.import_module("mod_editor.core." + n) for n in
                ("nfl2k5_helmet_types", "nfl2k5_hair_pieces", "nfl2k5_equipment_pieces", "nfl2k5_guardian_cap_nxt")]
        self.assertEqual([m.OWNER for m in player_scenes.with_code(mods)],
                         ["nfl2k5_guardian_cap_nxt", "nfl2k5_equipment_pieces", "nfl2k5_hair_pieces",
                          "nfl2k5_helmet_types"])

    def test_the_hair_code_is_counted_without_the_guardian_caps_too(self):
        from mod_editor.core import nfl2k5_equipment_pieces as equipment_pieces, nfl2k5_hair_pieces as hair_pieces
        for caps in (True, False):
            found = budget.owners({"hair_styles": True, "guardian_caps_2026": caps}, 128)
            self.assertEqual("hair_pieces" in found, hair_pieces.available())
            self.assertEqual("equipment_pieces" in found, equipment_pieces.available())
            self.assertEqual("guardian_cap_nxt" in found, caps)

    def test_the_memory_model_counts_every_hair_texture(self):
        from mod_editor.core import nfl2k5_hair_pieces as hair_pieces, nfl2k5_player_scenes as player_scenes
        if not hair_pieces.available():
            self.skipTest("no hair pieces data")
        self.assertGreater(hair_pieces.resource_memory(), player_scenes.DEFAULT_RESOURCE_MEMORY)
        self.assertGreater(player_scenes.memory_estimate([hair_pieces]), hair_pieces.resource_memory())


if __name__ == "__main__":
    unittest.main()
