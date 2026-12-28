"""b772: the reviewed modern-art PNG catalog admits exactly the authored 2026 coach, fan and officials art."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "modern_art_release_check", ROOT / "packaging/check_2k5_mod_studio_release.py"
)
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)
TOOL_SPEC = importlib.util.spec_from_file_location("modern_art_catalog_tool", ROOT / "tools/b77/modern_art_png_catalog.py")
tool = importlib.util.module_from_spec(TOOL_SPEC)
TOOL_SPEC.loader.exec_module(tool)
FOLDERS = ("data/nfl2k5_practice_hall", "data/nfl2k5_modern_coaches", "data/nfl2k5_modern_fans", "data/nfl2k5_modern_officials",
           "data/nfl2k5_super_bowl_walls", "data/nfl2k5_era_ball", "data/nfl2k5_modern_venues_2026/numbers",
           "data/nfl2k5_super_bowl_fields", "data/nfl2k5_champion_props",
           "data/nfl2k5_hair_styles/art",  # b775-hs1
           "data/nfl2k5_title_shield", "data/nfl2k5_real_surfaces", "data/nfl2k5_stadium_light",  # b81
           "data/nfl2k5_classic_teams",  # b778-ss1/ss2
           "data/nfl2k5_rookie_faces",  # b778-rh1/rh2/rh3
           "data/nfl2k5_real_portraits",  # b779-pt1
           "data/nfl2k5_alien_prospect",  # b778-ee1
           "data/nfl2k5_player_faces_b81",  # b81 stream-faces
           "data/nfl2k5_majestic13",  # the Majestic 13 menu picture
           "data/trophy_room_logo",  # b778-pg2
           "data/nfl2k5_glyph_fixes_2026",  # b776-fn2 (int2)
           "data/nfl2k5_relief_2026_b81u",  # b81-retail-free-art: relief differences and layout masks
           "data/nfl2k5_relief_2026_e",  # b81-jersey-fabric: the same for level E
           "data/nfl2k5_glyph_fixes_2026_b81u",  # b81-retail-free-art: the b81u glyph pictures that ship
           "data/nfl2k5_uniform_art_2026",  # b81-uniform-detail: the finished 2026 uniforms as differences, one sheet a kit
           "data/nfl2k5_title_shield",  # b81-uniform-detail: the league shield on the title screen
           "data/nfl2k5_kit_rule_fill",  # b81-retail-free-art round 3: pictures the helmet rule reads (SOURCES.json)
           "data/nfl2k5_keep_redskins_2026", "data/nfl2k5_old_team_marks",  # b81: Keep Washington Redskins in the modern form
           "data/nfl2k5_sharp_helmets", "data/nfl2k5_main_menu", "data/nfl2k5_loading_show", "data/nfl2k5_sportscenter_studio",  # b82
           "data/nfl2k5_scorebug_digit_glyphs.png",  # b780: one file, not a folder
           # b81 integration (12/10, 36a363435): the two scorebug team logos the build reads and the release ships (one file each)
           "data/nfl2k5_scorebug_assets/logos/jax.png", "data/nfl2k5_scorebug_assets/logos/no.png")


class ModernArtReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "stage"
        self.catalog = json.loads((ROOT / release.MODERN_ART_PNG_CATALOG).read_text(encoding="utf-8"))
        self.files = [release.MODERN_ART_PNG_CATALOG, *self.catalog["files"]]
        # b81-retail-free-art round 3: a picture beside a SOURCES record ships with the record, and a third-party one
        # with its NOTICE.md attribution (the release check refuses it otherwise)
        self.files += [r for r in (*release.THIRD_PARTY_SOURCES, "NOTICE.md")
                       if any(f.startswith(release.THIRD_PARTY_SOURCES[0].rsplit("/", 1)[0] + "/") for f in self.files)]
        for relative in self.files:
            destination = self.root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, destination)
        self.allowlist = Path(self.temporary.name) / "allowlist.txt"
        self.allow()

    def allow(self):
        self.allowlist.write_text("\n".join(self.files) + "\n", encoding="utf-8")

    def test_catalog_digest_is_pinned_and_every_reviewed_png_passes(self):
        data = (ROOT / release.MODERN_ART_PNG_CATALOG).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), release.MODERN_ART_PNG_CATALOG_SHA256)
        result = release.audit_release(self.root, self.allowlist)
        self.assertEqual(result["reviewed_modern_art_png_count"], len(self.catalog["files"]))
        self.assertFalse(result["retail_payloads_included"])
        self.assertEqual(result["reviewed_anniversary_field_png_count"], 0)

    def test_the_tool_regenerates_the_committed_catalog_byte_for_byte(self):
        document, refused = tool.build(ROOT)
        self.assertEqual(tool.render(document), (ROOT / release.MODERN_ART_PNG_CATALOG).read_bytes())
        on_disk = {path.relative_to(ROOT).as_posix() for folder in FOLDERS
                   for path in ((ROOT / folder).rglob("*.png") if (ROOT / folder).is_dir() else [ROOT / folder])}
        self.assertEqual(set(document["files"]) | set(refused), on_disk)
        self.assertFalse(set(document["files"]) & set(refused))

    def test_every_modern_png_is_authored_and_catalogued(self):
        """pr2 leaves 595 coach, fan and official PNGs; me1 adds 122 event walls and one ball; sb2 adds 101 authored
        ``.marks.png`` slot layers to the walls (223 wall PNGs in all); fn1 adds the block yard numerals atlas (820 files);
        sb1 adds 23 authored Super Bowl field marks and 19 franchise host surfaces (862 files); hs1 adds nine hair textures (871).

        Portrait photos remain external and shoe/clipboard pixels come from the user's disc.
        """
        document, refused = tool.build(ROOT)
        self.assertEqual(refused, {})
        # b81-retail-free-art: the only refused reviews are the withdrawn retail-derived b81u glyph pictures, none shipped
        self.assertEqual(tool.NOT_AUTHORED_BY_NAME, {})
        self.assertTrue(all(p.startswith("data/nfl2k5_glyph_fixes_2026_b81u/") for p in tool.NOT_AUTHORED))
        self.assertFalse(set(tool.NOT_AUTHORED) & set(document["files"]))
        # b81 art2/gfix (12/01): +8 authored name-strip PNGs (GB_10H5, MIA_14A0/H0/H10, SF_25A0/H0, WAS_29A0/H0): 1373 + 8.
        # b81 uniform fold-in (queue #19): fix1 returns 13 primaries' numbers to the released v0.9 fonts (181 digit
        # PNGs withdrawn), the pass2 fold-in withdraws 18 relief PNGs, and pass2 adds 70 (Bengals and Dolphins
        # numerals, the Seattle 26A4 digits, new relief differences): 1491 - 199 + 70.
        self.assertEqual(len(document["files"]), 2857)   # 12/26: + the empty 2004 letter sheet of the Redskins stadium and its master, + five logos of historic teams; 12/24: - 6 empty logo layers of mirrored stadium walls; b81: + the 43 pictures of Keep Washington Redskins (data/nfl2k5_keep_redskins_2026); was 2602; 12/24: + league and playoff logos for the NFL Moments fields; was 2593; 12/24: + pictures of the historic Super Bowl fields; was 2585; 12/24: final uniform pack, its menu cards; was 2585; 12/24: + the 9 seat pictures of the fan close-ups (data/nfl2k5_modern_fans/*/chair.png, nine clubs); was 2576; b81 history kits: + 18 menu cards of the Anniversary and classic kits that showed another uniform; was 2558; + the 9 menu cards of the 2005-2022 Cardinals (data/nfl2k5_classic_teams/cards/arizona_2005_*); was 2549; 12/23: + 20 Super Bowl pictures for the rebuilt Nashville, New Orleans, Tampa and Houston (data/nfl2k5_super_bowl_fields/hosts); was 2529; b81-coaches: + the 32 coach sleeves (arms.png); 12/22: was 1391; + the Majestic 13 menu picture (data/nfl2k5_majestic13/preview.png); 12/11: was 1389; 36a363435 catalogs the two scorebug logos the build reads (data/nfl2k5_scorebug_assets/logos/jax.png, no.png); was 1383; b81 stream-faces +6 Mendoza (1782) and Mahomes (0214) face textures in data/nfl2k5_player_faces_b81/; was 1373; b81 art2/gfix +8 authored name-strip PNGs; b81-roster-portraits RO3/RO8 +2 (faces_05 and faces_05_pal for 142 long-tail free agents). Prior: 1491. b81-seamen: + the 11 classic crowd pictures (data/nfl2k5_classic_teams/crowd); b81-retail-free-art round 3: + the helmet rule's three pictures (data/nfl2k5_kit_rule_fill: the league project's Ravens and 49ers logo files and the CC BY 4.0 Ravens mark); R2-G: + round 2 Broncos one face and Jets 2 pictures (data/nfl2k5_glyph_fixes_2026_b81u); b81-retail-free-art: + 146 relief difference layers (review round 3: no layout mask ships) (data/nfl2k5_relief_2026_b81u), + 387 b81u glyph pictures (data/nfl2k5_glyph_fixes_2026_b81u); b780 pillowfont: + the scorebug digit glyph layer; b780-int (rst2 dc437e4b2): + the real portrait atlas faces_04 and its palette for the 119 players the 11/03 refresh creates; b779-int1: rf3 + pt1; b779-pt1: + 8 real free-agent portrait atlases; b779-rf3: + new rookie face atlases (faces_14..16); b778 cf4: KC head.png in place of head_mask + head_overlay; b778 int2: + classic teams, 28 rookie face atlases, alien, Trophy Room; keeps fn2 four Titans 7 digits and hs1 nine hair textures
        for relative in ("data/nfl2k5_modern_coaches/portraits/7031.png",
                         "data/nfl2k5_modern_coaches/portraits/7034.png",
                         "data/nfl2k5_modern_coaches/DAL/headset.png"):
            if "/portraits/" in relative:
                self.assertNotIn(relative, document["files"])
            else:
                self.assertIn(relative, document["files"])
        self.assertFalse([r for r in document["files"] if r.endswith("/accessories.png")])
        digests = {row["sha256"] for row in document["files"].values()}
        for refused_before in ("0d89e8d437cfbf490469b77d26e514bba82aae7817951dde8bf7fa31d48d9fa0",
                               "9b97f9b96bc056b14f8408e982c7d39391cd426a265e2cb1e3b764b002fe5a83",
                               "abfbc3def998feaeae9d1704afae45b1c68a5e16629b218da32fe386ef44a2d3"):
            self.assertNotIn(refused_before, digests)

    def test_catalog_matches_the_owning_modules_pins(self):
        coaches = json.loads((ROOT / "data/nfl2k5_modern_coaches/pins.json").read_text(encoding="utf-8"))
        pinned = {}
        for row in coaches["teams"]:
            for name, digest in row["art"].items():
                pinned[f"data/nfl2k5_modern_coaches/{row['team']}/{name}.png"] = digest
        for relative, contract in self.catalog["files"].items():
            if relative in pinned:
                self.assertEqual(contract["sha256"], pinned[relative], relative)
        for relative, contract in self.catalog["files"].items():
            data = (ROOT / relative).read_bytes()
            self.assertEqual(contract["size"], len(data))
            self.assertEqual(contract["sha256"], hashlib.sha256(data).hexdigest())

    def test_changed_bytes_at_a_reviewed_path_are_refused(self):
        relative = next(iter(sorted(self.catalog["files"])))
        path = self.root / relative
        data = bytearray(path.read_bytes())
        data[-8] ^= 1
        path.write_bytes(data)
        with self.assertRaisesRegex(release.ReleaseCheckError, "modern-art PNG identity changed"):
            release.audit_release(self.root, self.allowlist)

    def test_changed_size_at_a_reviewed_path_is_refused(self):
        relative = next(iter(sorted(self.catalog["files"])))
        path = self.root / relative
        path.write_bytes(path.read_bytes() + b"x")
        with self.assertRaisesRegex(release.ReleaseCheckError, "modern-art PNG size changed"):
            release.audit_release(self.root, self.allowlist)

    def test_reviewed_bytes_at_a_foreign_path_remain_forbidden(self):
        relative = next(iter(sorted(self.catalog["files"])))
        foreign = relative.rsplit("/", 1)[0] + "/extra.png"
        shutil.copyfile(ROOT / relative, self.root / foreign)
        self.files.append(foreign)
        self.allow()
        with self.assertRaisesRegex(release.ReleaseCheckError, "suffix is forbidden"):
            release.audit_release(self.root, self.allowlist)

    def test_a_changed_catalog_is_refused(self):
        catalog = self.root / release.MODERN_ART_PNG_CATALOG
        catalog.write_bytes(catalog.read_bytes().replace(b'"schema"', b' "schema"', 1))
        with self.assertRaisesRegex(release.ReleaseCheckError, "modern-art PNG catalog hash changed"):
            release.audit_release(self.root, self.allowlist)


if __name__ == "__main__":
    unittest.main()
