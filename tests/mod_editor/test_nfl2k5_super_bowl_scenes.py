"""Every stadium the Super Bowl steps paint has the surfaces their art was drawn for.

The Anniversary walls (data/nfl2k5_super_bowl_walls), the Anniversary fields and the franchise hosts
(data/nfl2k5_super_bowl_fields) name materials of the mod's own stadiums. A rebuilt stadium may rename or resize one;
then the whole step stops at the end of a long build. This compiles the stadiums the way the build does, without a disc
image, and compares names and sizes.

    NFL2K5_RETAIL_XISO   the original disc (needed)
    NFL2K5_MARKS_PACK    the official marks pack of this version (needed to compile the stadiums)
    NFL2K5_SCENES_DISC   optional: a finished disc; its stadiums are read instead of compiled, all nine
                         weather and time versions (some minutes)
    NFL2K5_SCENES_ALL    optional: compile all nine versions, not only the dry day
"""
import importlib
import json
import os
import unittest
from unittest import mock
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from mod_editor.core import nfl2k5_espn25_fields as fields
from mod_editor.core import nfl2k5_historic_styles as styles
from mod_editor.core import nfl2k5_super_bowl_fields as sbf
from mod_editor.core import nfl2k5_super_bowl_hosts as hosts
from mod_editor.core import nfl2k5_super_bowl_walls as walls

RETAIL = os.environ.get("NFL2K5_RETAIL_XISO", "")
PACK = os.environ.get("NFL2K5_MARKS_PACK", "")
DISC = os.environ.get("NFL2K5_SCENES_DISC", "")
MODELS = {"s00": "state_farm", "s01": "mercedes_benz", "s07": "att", "s11": "lucas_oil", "s14": "hard_rock",
          "s15": "usbank", "s20": "allegiant", "s23": "sofi"}
FIELD = {"center_logo", *(f"endzone_{end}_{part}" for end in "NS" for part in "LMR")}
ALL_HOSTS = list(hosts.HOSTS) + list(hosts.LATER_HOSTS)


def wanted():
    """{stadium: {material: (size, who wants it)}} from both manifests; two askers must agree on the size."""
    out = {}
    items = [(r["source_prefix"], t["material"], t["size"], f"row {r['row']} (Super Bowl {r['event']})")
             for r in walls.manifest()["rows"] if r["source_kind"] == "built" for t in r["textures"]]
    dressing = sbf.manifest()["host_dressing"]
    items += [(h["source"], m, i["size"], f"{h['code']} (Super Bowl {h['event']})")
              for h in ALL_HOSTS for m, i in dressing[h["code"]].items()]
    for source, material, size, who in items:
        have = out.setdefault(source, {}).setdefault(material, (tuple(size), who))
        assert have[0] == tuple(size), f"{source} {material}: {who} and {have[1]} want different sizes"
    return out


def read_scene(name):
    """(name, {stadium material: size}, field materials) of a stadium as the build delivers it."""
    from mod_editor.core import nfl2k5_modern_venues_2026 as mv
    source = name[:3]
    with styles.Source(Path(DISC or RETAIL)) as image:
        bundle = image.get(name)
    if source in MODELS and not DISC:
        model = importlib.import_module(f"mod_editor.core.nfl2k5_{MODELS[source]}_model")
        bundle = model.model_bundle(bundle, name, dry_bundle=bundle)[0]
    elif source not in MODELS and not DISC:                # the classic stadiums: rebuilt by the board kit
        from mod_editor.core import nfl2k5_board_kit as kit
        if source in kit.pinned_venues():
            bundle = kit.model_bundle(bundle, name)[0]
    _chunk, rec, decoded = walls._stadium_chunk(bundle)
    rows = mv.p8_rows(rec)
    sizes = {m: (int(rows[i]["width"]), int(rows[i]["height"])) for m, i in mv.rows_by_material(rec).items()}
    drawn = hosts.drawn_materials(decoded, rec)
    sizes = {m: "not drawn" if size == hosts.UNDRAWN and m not in drawn else size for m, size in sizes.items()}
    return name, sizes, {m["name"] for m in fields._field_chunk(bundle)[1]["materials"]}


class Manifests(unittest.TestCase):
    def test_askers_agree_and_models_are_known(self):
        want = wanted()
        self.assertEqual({r["source_prefix"] for r in walls.manifest()["rows"] if r["source_kind"] == "built"}
                         - set(MODELS), set())
        self.assertEqual(set(walls.MODEL_NAMES), set(MODELS))
        for source in MODELS:
            self.assertTrue(walls.model_stands(source, want[source]), source)

    def test_other_anniversary_games_get_boards_and_keep_their_pads(self):
        """The second list: the boards of games that are no Super Bowl. Their goal post pads stay the stadium's own."""
        moment = dict(row=5, event="A GAME OF 1974", season=1974, venue="x", textures=[dict(material="ad_bb03")])
        doc = dict(rows=[dict(row=15, event="XXV", season=1990)], moments=[moment])
        with mock.patch.object(walls, "manifest", return_value=doc):
            self.assertIs(walls.entry(5), moment)
            self.assertEqual(walls.entry(15)["event"], "XXV")
            self.assertIsNone(walls.entry(6))
            self.assertEqual(walls.dress_pads(b"file", moment["event"], 1974, None), (b"file", None))
        with mock.patch.object(walls, "manifest", return_value=dict(rows=doc["rows"])):
            self.assertIsNone(walls.entry(5))

    def test_a_disc_with_the_2004_stadium_is_not_a_fault(self):
        self.assertFalse(walls.model_stands("s00", {"banner_corp", "jumbo_tron", "wall01"}))
        self.assertTrue(walls.model_stands("s00", {"LIGHT_sf_ribbon"}))
        self.assertTrue(walls.model_stands("s28", {"wall05"}))
        lines = walls.skipped_lines([dict(event="XLII", skipped="x"), dict(event="LII", slots=[])])
        self.assertEqual(len(lines), 1)
        self.assertIn("XLII", lines[0])


@unittest.skipUnless(RETAIL and Path(RETAIL).is_file(), "needs NFL2K5_RETAIL_XISO")
class Scenes(unittest.TestCase):
    def test_2004_stadium_keeps_its_walls_and_a_lost_surface_stops(self):
        with styles.Source(Path(RETAIL)) as image:
            old = image.get("s00dd.iff")
        after, receipt = walls.apply(old, 27, marks=walls.Marks(None, None))
        self.assertEqual(after, old)
        self.assertIn("2004 stadium", receipt["skipped"])
        host = next(h for h in ALL_HOSTS if h["source"] == "s00")
        after, receipt = hosts.dress_stadium(old, host)
        self.assertEqual((after, receipt["painted"]), (old, []))
        rows = {"textures": [dict(material="sf_wall_of_another_name", size=[512, 16], alpha="opaque")]}
        _chunk, rec, decoded = walls._stadium_chunk(old)
        with self.assertRaisesRegex(ValueError, "lacks sf_wall_of_another_name"):
            walls.painted(decoded, rec, rows, walls.Marks(None, None))

    def test_a_surface_the_rebuilt_stadium_does_not_draw_is_left_out_and_named(self):
        """12/23: the crowd banners of the 2004 stadium are 8 x 8 stubs in the rebuilt classics; the step stopped on them."""
        from mod_editor.core import nfl2k5_board_kit as kit
        for code, field_walls in (("s28", ["wall05"]), ("s17", ["swall3"]), ("s27", []), ("s37", ["texanswall01"])):
            host = next(h for h in ALL_HOSTS if h["source"] == code)
            with styles.Source(Path(RETAIL)) as image:
                old = image.get(f"{code}dd.iff")
            new = kit.model_bundle(old, f"{code}dd.iff")[0]
            _after, receipt = hosts.dress_stadium(new, host)
            left = sorted(row["material"] for row in receipt["kept"])
            self.assertEqual(left, sorted(["banner_away_team", "banner_home_player", "banner_home_team", *field_walls]), code)
            self.assertTrue(all("does not draw" in row["reason"] for row in receipt["kept"]))
            self.assertEqual(set(receipt["painted"]) & set(left), set())
            self.assertEqual(set(receipt["painted"]) - {hosts.LEAGUE_BANNER[0]}, set(hosts.dressing(host["code"])) - set(left))
            # the board kit's own field wall takes the Super Bowl's: every surface painted is one the building draws
            self.assertLessEqual({"bk_wallart", "bk_wallcorner"}, set(receipt["painted"]), code)
            _chunk, rec, decoded = walls._stadium_chunk(new)
            self.assertEqual(set(receipt["painted"]) - hosts.drawn_materials(decoded, rec), set(), code)
            # a disc that keeps the 2004 building: its own surfaces are dressed, the board kit's are named as absent
            _after, receipt = hosts.dress_stadium(old, host)
            self.assertLessEqual({"banner_home_team", *field_walls}, set(receipt["painted"]), code)
            self.assertEqual({row["material"] for row in receipt["kept"]},
                             {m for m in hosts.dressing(host["code"]) if m.startswith(hosts.KIT_PREFIX)}, code)

    def test_a_stub_that_is_drawn_still_stops(self):
        from unittest import mock
        from mod_editor.core import nfl2k5_board_kit as kit
        host = next(h for h in ALL_HOSTS if h["source"] == "s27")
        with styles.Source(Path(RETAIL)) as image:
            new = kit.model_bundle(image.get("s27dd.iff"), "s27dd.iff")[0]
        with mock.patch.object(hosts, "drawn_materials", return_value={"banner_home_team", "banner_away_team", "banner_home_player"}):
            with self.assertRaisesRegex(ValueError, "the Super Bowl art is"):
                hosts.dress_stadium(new, host)

    @unittest.skipUnless(DISC or (PACK and Path(PACK).is_dir()), "needs NFL2K5_MARKS_PACK or NFL2K5_SCENES_DISC")
    def test_every_named_surface_is_there(self):
        want = wanted()
        variants = hosts.VARIANTS if DISC or os.environ.get("NFL2K5_SCENES_ALL") else ("dd",)
        names = [f"{source}{variant}.iff" for source in sorted(want) for variant in variants]
        # some homes get their midfield logo from a later step of the build
        field_needs = FIELD if DISC else FIELD - {"center_logo"}
        faults = []
        with ProcessPoolExecutor(min(3, os.cpu_count() or 1)) as pool:
            for name, sizes, field in pool.map(read_scene, names):
                for material, (size, who) in want.get(name[:3], {}).items():
                    if sizes.get(material) == "not drawn" and who.startswith("h"):       # the hosts step leaves it out
                        continue
                    if sizes.get(material) != size:
                        faults.append(f"{name} {material}: {who} wants {size}, the stadium has {sizes.get(material)}")
                faults += [f"{name}: the field lacks {m}" for m in sorted(field_needs - field)]
        self.assertEqual(faults, [], "\n" + "\n".join(faults))


class GoalPostPads(unittest.TestCase):
    """Every Super Bowl's goal post pads name the event: no club, and no older game (seen in the game on 12/24: TEXANS at
    Super Bowl LXX; the first franchise season's stadium still had Super Bowl XXXIX)."""

    @staticmethod
    def pads(bundle):
        from mod_editor.core import nfl2k5_modern_metlife as mm
        tx = mm._tools()[0]
        out = {}
        for chunk in tx.parse_chunks(bundle, allow_trailing=True):
            if chunk.kind == "TXTR":
                decoded, _ = tx.decode_chunk(bundle, chunk)
                info = tx.parse_texture(decoded, chunk)
                if info.name in walls.PADS:
                    out[info.name] = (chunk, bytes(tx.texture_to_rgba(decoded, chunk, info)))
        return out

    def test_every_event_has_a_readable_pad(self):
        marks = walls.Marks(walls.modern_shield(), str(walls.BUNDLED_LOGOS))
        events = {(r["event"], r["season"]) for r in walls.manifest()["rows"]}
        events |= {(h["event"], 2026 + h["index"]) for h in ALL_HOSTS} | {(hosts.FIRST[1], 2026)}
        self.assertEqual(len(events), 27)
        self.assertEqual({h["event"] for h in ALL_HOSTS} | {hosts.FIRST[1], "XXV", "XXXII", "XXXVI", "XLIII", "LVIII"},
                         set(walls.PAD_COLOURS))
        for event, season in sorted(events):
            with self.subTest(event=event):
                art = walls.pad_art(event, season, marks).astype(int)
                self.assertEqual(art.shape, (128, 128, 4))
                self.assertTrue((art[..., 3] == 255).all())
                logo, cloth = art[21:67, 46:82, :3], art[21:67, 4:40, :3]   # the same rows beside the logo
                self.assertGreater((abs(logo - cloth).sum(axis=2) > 120).mean(), 0.15)

    @unittest.skipUnless(RETAIL, "the original disc is needed")
    def test_the_pads_change_and_nothing_else(self):
        with styles.Source(Path(RETAIL)) as image:
            marks = walls.Marks(walls.period_shield(image.get(walls.PERIOD_SHIELD_RESOURCE))[0], str(walls.BUNDLED_LOGOS))
            jobs = [(f"{hosts.FIRST[0]}{v}.iff", hosts.FIRST[1], 2026) for v in hosts.VARIANTS]
            jobs += [(f"{h['source']}{v}.iff", h["event"], 2026 + h["index"]) for h in ALL_HOSTS for v in ("dd", "nr", "ds")]
            jobs += [(f"{r['source_prefix']}nd.iff", r["event"], r["season"]) for r in walls.manifest()["rows"]]
            for name, event, season in jobs:
                with self.subTest(name=name, event=event):
                    before = image.get(name)
                    after, receipt = walls.dress_pads(before, event, season, marks)
                    self.assertEqual([p["pad"] for p in receipt["painted"]], list(walls.PADS))
                    self.assertEqual(len(after), len(before))
                    old, new = self.pads(before), self.pads(after)
                    kept = bytearray(after)
                    for pad in walls.PADS:
                        self.assertEqual(old[pad][0].offset, new[pad][0].offset)
                        self.assertNotEqual(old[pad][1], new[pad][1])
                        at, size = old[pad][0].offset, 32 + old[pad][0].stored_size
                        kept[at:at + size] = before[at:at + size]
                    self.assertEqual(bytes(kept), before)
                    self.assertEqual(walls.dress_pads(after, event, season, marks)[0], after)


if __name__ == "__main__":
    unittest.main()
