"""Keep Washington Redskins in its modern form (128 MB, 2026 season): today's uniforms, field, boards, crowd and coach
with the club's old name and logo. The first form (everything as the retail disc has it) stays for the other builds,
and a build without the option takes none of these pictures."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
for _extra in (ROOT, ROOT / "tools"):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from mod_editor.core import mod_build, nfl2k5_board_kit as boards, nfl2k5_keep_redskins as keep  # noqa: E402
from mod_editor.core import nfl2k5_modern_coaches as coaches, nfl2k5_modern_fans as fans  # noqa: E402
from mod_editor.core import nfl2k5_modern_venues_2026 as venues, nfl2k5_stadium_sound_library as sounds  # noqa: E402
from mod_editor.core import nfl2k5_uniform_art_2026 as uniforms  # noqa: E402

KITS = {"29H0", "29A0", "29H9", "29A9"}
sha = lambda data: hashlib.sha256(data).hexdigest()


def plan(**values):
    return SimpleNamespace(**dict(dict(keep_washington_redskins=True, season_2026=True, console_memory=128), **values))


class FormTests(unittest.TestCase):
    def test_which_builds_take_the_modern_form(self):
        for values, modern, retail in (({}, True, False), (dict(console_memory=64), False, True),
                                       (dict(season_2026=False), False, True), (dict(keep_washington_redskins=False), False, False)):
            self.assertIs(mod_build._washington_redskins_art(plan(**values)), modern, values)
            self.assertIs(mod_build._washington_left_retail(plan(**values)), retail, values)

    def test_the_project_filter_leaves_the_uniform_base_and_drops_the_menu_marks(self):
        kit = {"kind": "torso", "asset_code": "29"}
        colour = {"kind": "unif_color", "selector": "29H0"}
        menu = [{"kind": "team_select", "asset_code": "29"}, {"kind": "p8_texture", "asset_id": "p8:53:pdalogo"},
                {"kind": "p8_texture", "asset_id": "p8:3103:mini_h29_0"}]
        modern, retail = keep.plan_edit_filter(plan()), keep.plan_edit_filter(plan(console_memory=64))
        self.assertIsNone(keep.plan_edit_filter(plan(keep_washington_redskins=False)))
        for edit in menu:
            self.assertTrue(modern(edit) and retail(edit), edit)
        for edit in (kit, colour):
            self.assertFalse(modern(edit), edit)
            self.assertTrue(retail(edit), edit)
        self.assertFalse(modern({"kind": "team_select", "asset_code": "28"}))


class PictureTests(unittest.TestCase):
    def test_every_picture_is_listed_with_its_checksum(self):
        found = {p.relative_to(keep.DATA_DIR).as_posix() for p in keep.DATA_DIR.rglob("*") if p.is_file()} - {"manifest.json"}
        self.assertEqual(found, set(keep.manifest()["files"]))
        for name in found:
            keep.picture_bytes(name)

    def test_the_kits_differ_from_todays_only_where_the_club_shows_its_name(self):
        own, main = uniforms.document(uniforms.REDSKINS / "uniforms.json"), uniforms.document()
        result = lambda row: row["after"] if "after" in row else {size: row[size]["after"] for size in ("big", "small")}
        self.assertEqual(set(own["kits"]), KITS)
        for kit, parts in own["kits"].items():
            today = main["kits"][kit]
            self.assertEqual(set(parts) - set(today), {"flipchip", "logo"}, kit)
            self.assertEqual(set(today) - set(parts), set(), kit)
            self.assertEqual({part for part in today if result(parts[part]) != result(today[part])},
                             {"helmet_helmet00", "helmet_helmet02", "torso", "splayer"}, kit)
            for part in set(today) - {"splayer"}:
                self.assertEqual(parts[part]["before"], today[part]["before"], (kit, part))

    def test_a_wet_picture_of_another_dry_one_has_a_checksum_of_its_own(self):
        """The Commanders' checksum on the Redskins jersey stopped every build with the option at 29A0."""
        own, main = uniforms.document(uniforms.REDSKINS / "uniforms.json"), uniforms.document()
        both = uniforms.with_redskins(main, own)
        for kit in KITS:
            changed = {name for name, row in both["wet"][kit].items() if row != main["wet"][kit][name]}
            self.assertEqual(changed, {"jersey00"}, kit)
            self.assertEqual(both["wet"][kit]["jersey00"], [main["wet"][kit]["jersey00"][0], own["wet_own"][kit]["jersey00"]], kit)
        self.assertEqual({kit: rows for kit, rows in both["wet"].items() if kit not in KITS},
                         {kit: rows for kit, rows in main["wet"].items() if kit not in KITS})
        self.assertEqual(main, uniforms.document())         # a build without the option keeps today's
        for bad in ({}, dict(own["wet_own"], **{"29A0": {}}), dict(own["wet_own"], **{"29A0": dict(own["wet_own"]["29A0"], pants00="0" * 64)})):
            with self.assertRaisesRegex(ValueError, "checksum of their own"):
                uniforms.with_redskins(main, dict(own, wet_own=bad))

    @unittest.skipUnless((Path(os.environ.get("B81_KIT_PACKAGES", "none")) / "29A0.IFF").is_file(), "needs the kit packages before the art step, folder in B81_KIT_PACKAGES")
    def test_the_four_kits_go_through_the_builds_own_step_with_their_mud(self):
        """As the build does it, and strict: every pin holds, and the mud on the jersey has as many shades as on today's."""
        import numpy as np
        folder = Path(os.environ["B81_KIT_PACKAGES"]); own, main = uniforms.document(uniforms.REDSKINS / "uniforms.json"), uniforms.document()
        d = uniforms.with_redskins(main, own); muds = uniforms.mud_maps(lambda kit: (folder / f"{kit}.IFF").read_bytes(), d["mud"], True)
        with mock.patch.dict(os.environ, {"NFL2K5_BUILD_STRICT": "1"}):
            for kit in sorted(KITS):
                file = folder / f"{kit}.IFF"; wet = d["wet"][kit]; mud = {uniforms.MUDDY[n]: muds[uniforms.MUDDY[n]] for n, row in wet.items() if row[0] in uniforms.DISC}
                for big in (True, False):
                    job = (kit, str(file), [(0, 0, file.stat().st_size)], d["kits"][kit], d["sheets"][kit], str(uniforms.REDSKINS / "uniforms"), big, d["widths"].get(kit), d["number_place"].get(kit), None, wet, mud)
                    new, note, _ = uniforms._kit_job(job)
                    self.assertFalse(note["kept"] or note.get("wet_left") or note.get("no_mud"), (kit, big, note))
                    chunk = uniforms.T.parse_chunks(new)[1]; decoded = uniforms.T.decode_chunk(new, chunk)[0]
                    dry, dirty = (uniforms.picture(decoded, chunk, name) for name in ("jersey00", "jersey00_mud"))
                    self.assertEqual(uniforms.sha_rgba(dirty), own["wet_own"][kit]["jersey00"], (kit, big))
                    wanted = uniforms.second_picture(dry, dirty, dry, wet["jersey00"][0], mud["jersey00"])
                    self.assertLess((np.abs(dirty[..., :3].astype(int) - wanted[..., :3]).max(2) > uniforms.WET_OFF).mean(), .01, (kit, big))

    def test_the_venue_is_washingtons_and_its_art_loads(self):
        art = venues.load_art(venues.REDSKINS_DIR)
        self.assertEqual(set(art["venues"]), {"s29"})
        self.assertEqual(art["skipped"], [])
        names = {item["material"] for item in json.loads((venues.REDSKINS_DIR / "WAS/venue/manifest.json").read_text())["items"]}
        self.assertTrue({"center_logo", "banner_home_team"} <= names)
        # one lettering on the end walls: the boards' wall picture carries it, the 2004 letters in front of it are empty
        letters = [item for item in art["venues"]["s29"]["items"] if item["key"] == "banner04"]
        self.assertEqual([int(item["rgba"][..., 3].max()) for item in letters], [0])


class OtherClubsTests(unittest.TestCase):
    def test_the_crowd_document_changes_washington_alone(self):
        own, main = fans.redskins_document(), fans.pins()
        rest = lambda doc: [part for part in doc["parts"] if part["team"] != "WAS"]
        self.assertEqual(rest(own), rest(main))
        self.assertEqual(len(own["parts"]), len(main["parts"]))
        self.assertNotIn("WAS", {scene.get("team") for scene in own["scenes"]})   # the superfans stay as on the retail disc

    def test_the_coach_document_changes_washington_alone(self):
        own, main = coaches.redskins_document(), coaches.pins()
        changed = [a["team"] for a, b in zip(own["teams"], main["teams"]) if a != b]
        self.assertEqual(changed, ["WAS"])
        normal = coaches.art_path("WAS", "shirt")
        with coaches.redskins_clothes():
            self.assertNotEqual(coaches.art_path("WAS", "shirt"), normal)
            self.assertEqual(coaches.art_path("DAL", "shirt").parent.name, "DAL")
        self.assertEqual(coaches.art_path("WAS", "shirt"), normal)

    def test_the_boards_take_the_old_marks_only_in_such_a_build(self):
        name = "s29_wall.png"
        normal = boards._art(name).tobytes()
        try:
            boards._REDSKINS = True
            self.assertNotEqual(boards._art(name).tobytes(), normal)
        finally:
            boards._REDSKINS = False
        self.assertEqual(boards._art(name).tobytes(), normal)

    def test_only_washingtons_song_changes(self):
        normal, own = sounds.clips(), sounds.clips(redskins=True)
        song = next(c for c in sounds.manifest()["clips"] if c["id"] == sounds.COMMANDERS_SONG)
        self.assertEqual(song["row"], 29)
        self.assertEqual([c for c in own if c.row != 29], [c for c in normal if c.row != 29])
        self.assertNotIn(song["sha256"], {sha(c.data) for c in own})
        self.assertEqual({sha(c.data) for c in normal if c.row == 29} - {song["sha256"]} - {sha(c.data) for c in own}, set())
        self.assertEqual([(c.row, c.moment, c.lead) for c in own], [(c.row, c.moment, c.lead) for c in normal])
        changed = [c for c, d in zip(own, normal) if c.data != d.data]
        self.assertEqual([sha(c.data) for c in changed], [keep.manifest()["files"][keep.manifest()["song"]["file"]]])
        self.assertEqual(len(sounds.clips(songs=False, redskins=True)), len(sounds.clips(songs=False)))


class MenuCardTests(unittest.TestCase):
    DISC = Path(os.environ.get("NFL2K5_RETAIL_ISO", ""))

    def test_ten_cards_each_with_a_retail_and_a_written_checksum(self):
        """The four uniform cards, and the black helmet's large, middle and small cards. The burgundy helmet's cards stay
        the retail disc's: they show that very helmet already."""
        cards = keep.manifest()["cards"]
        slots = [(c["aggregate"], c["member"]) for c in cards]
        self.assertEqual(len(slots), len(set(slots)))
        self.assertEqual(set(slots), {("logos", f"unif_{side}29_{style}") for side in "ha" for style in (0, 9)}
                         | {(size, f"helm_{side}29_9") for size in ("logos", "logos128") for side in "ha"}
                         | {("mini", f"mini_{side}29_9") for side in "ha"})
        self.assertTrue(all(c["retail_sha256"] != c["applied_sha256"] for c in cards))
        # retail pixels never ship: the black helmet's large and middle cards are made from the user's own card
        self.assertEqual({c["member"] for c in cards if "file" not in c}, {"helm_h29_9", "helm_a29_9"})
        self.assertTrue(all(c["made_from_disc"] == "black_helmet" for c in cards if "file" not in c))

    def test_the_black_helmet_step_leaves_the_mark_and_the_bar_alone(self):
        import numpy as np
        from mod_editor.core import nfl2k5_keep_redskins_cards as cards
        card = np.zeros((256, 256, 4), np.uint8)
        card[:] = (100, 0, 12, 255)                   # shell
        card[20:90, 140:215] = (110, 40, 34, 255)     # the face on the mark
        card[120:125, 20:100] = (229, 174, 25, 255)   # the mask
        card[175:182] = (255, 182, 0, 255)            # the bar
        for right in (False, True):
            given = np.ascontiguousarray(card[:, ::-1] if right else card)
            made = cards.black_helmet(given, faces_right=right)
            made = made[:, ::-1] if right else made
            self.assertTrue((made[160:] == card[160:]).all())
            self.assertTrue((made[30:80, 150:205] == card[30:80, 150:205]).all())
            self.assertLess(int(made[140, 200, :3].max()), 40)
            self.assertLess(int(made[122, 60, :3].max()), 90)
            self.assertTrue((made[..., 3] == 255).all())

    @unittest.skipUnless(DISC.is_file(), "needs the retail disc image (NFL2K5_RETAIL_ISO)")
    def test_the_cards_compile_from_the_retail_disc_to_their_pins(self):
        from mod_editor.core import nfl2k5_keep_redskins_cards as cards
        from tools.nfl2k5_playbook_position_recode import OuterImage
        with OuterImage(self.DISC) as archive:
            planned, rows = cards.plan_archive(archive)
        self.assertEqual(len(planned), len(rows))
        self.assertEqual(len(rows), len(keep.manifest().get("cards", [])))


if __name__ == "__main__":
    unittest.main()
