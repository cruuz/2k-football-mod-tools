"""Hair styles (b775 job hs1): added hair models in new slots, proved offline.

* the catalogue, the shipped geometry, art and pins agree, and the roster field labels match;
* the two player scenes grow by exactly the added materials, submeshes, push words, vertices and names: removing the
  insertions gives back every retail byte except the relocated pointer fields and three counts, ``strip_scene``
  restores the input exactly, and the game's own scene loader (0x45BC0, run under Unicorn) relocates the grown scene
  to the original's result moved by the growth;
* outer 3 keeps every other resource byte for byte and appends the nine hair textures (they read back as the art);
* the executable owner is placed last (no other owner moves), and the patched player builder block (run under
  Unicorn) leaves style 0 exactly retail, forces the dreads for style 1, shows the right added mesh and texture for
  styles 2..12, shows nothing for style 13 and for hi_body or an ungrown scene;
* the 2026 assignments touch only +0x0D and every one carries a source;
* the disc step grows pack 0 on a synthetic image and replays as already applied.

Nothing here is an in-game result. The classes that need the private USA data skip without it.
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "tests")]

from mod_editor.core import nfl2k5_hair_pieces as hp  # noqa: E402
from mod_editor.core import nfl2k5_hair_styles as hs  # noqa: E402
from mod_editor.core import nfl2k5_models as models  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402
from mod_editor.core import nfl2k5_xbe_space as space  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import RETAIL_SHA256  # noqa: E402

EXTRACTION = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", "/media/noah/Storage/for codex 1.0/extracted"))
GAME = EXTRACTION / "ESPN NFL 2K5 (USA)"
PACK0 = GAME / "vc_53450030" / "0"
RETAIL_DISC = Path(os.environ.get("NFL2K5_RETAIL_XISO", "/nonexistent"))
XBE = GAME / "default.xbe"
INVENTORY = ROOT / "reports" / "assets" / "nfl2k5_resource_chunks_v2.json"
HAVE_UC = importlib.util.find_spec("unicorn") is not None
HAVE_CS = importlib.util.find_spec("capstone") is not None
EDITS = ROOT / "data" / "nfl2k5_hair_styles_2026_roster_edits.json"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


_OUTER3 = None


def retail_outer3() -> bytes:
    global _OUTER3
    if _OUTER3 is None:
        if not (PACK0.is_file() and INVENTORY.is_file()):
            raise unittest.SkipTest("private USA pack 0 required")
        from nfl2k5_retail_fixtures import require_nfl_retail_packs
        require_nfl_retail_packs(PACK0.parents[1])
        src = models.ModelSource(PACK0, INVENTORY)
        entry = src.archive.entries[hs.OUTER]
        _OUTER3 = src._outer.read_entry_range(src.archive, entry, 0, entry.size)
    return _OUTER3


def retail_xbe() -> bytes:
    if not XBE.is_file():
        raise unittest.SkipTest("private USA default.xbe required")
    data = XBE.read_bytes()
    if sha(data) != RETAIL_SHA256:
        raise unittest.SkipTest("the USA default.xbe pin differs")
    return data


def scene(key: str) -> bytes:
    outer3 = retail_outer3()
    chunk = hs._chunks(outer3)[models.parse_model_key(key)[1]]
    return hs.decode_span(hs._chunk_span(outer3, chunk))


class CatalogueTests(unittest.TestCase):
    """Runs everywhere."""

    def test_styles_meshes_textures_and_labels(self):
        self.assertEqual([s.index for s in hs.STYLES], list(range(2, hs.MAX_STYLE + 1)))
        self.assertEqual(len({s.key for s in hs.STYLES}), len(hs.STYLES))
        self.assertTrue(all(s.mesh in hs.MESHES and s.texture in hs.TEXTURES for s in hs.STYLES))
        self.assertEqual(set(hs.MESHES), {s.mesh for s in hs.STYLES})
        self.assertEqual(set(hs.TEXTURES), {s.texture for s in hs.STYLES})
        self.assertEqual(hs.STYLE_LABELS, rr.HAIR_STYLES)
        self.assertEqual(len(hs.STYLE_LABELS), 16)
        self.assertEqual(rr.ENUMS["hair_style"], rr.HAIR_STYLES)
        self.assertEqual(hs.NONE_STYLE, hs.MAX_STYLE + 1)

    def test_shipped_data_agrees_with_pins(self):
        self.assertTrue(hs.available())
        pins = hs.load_pins()
        self.assertEqual(set(pins["textures"]), set(hs.TEXTURES))
        document = hs.load_geometry()
        for key in hs.KEYS:
            parts = document["scenes"][key]["parts"]
            self.assertEqual(set(parts), set(hs.MESHES))
            for mesh in hs.MESHES:
                records, strip = hs._part(document, key, mesh)
                stride = sum(document["scenes"][key]["strides"])
                self.assertEqual(len(records) % stride, 0)
                self.assertLess(max(strip), len(records) // stride)
                # polycount in line with the retail dreads (80 close-up, 52 distant vertices): at most 176 / 64
                self.assertLessEqual(len(records) // stride, 176 if key == hs.HI else 64)

    def test_roster_field_is_the_low_nibble_of_0x0d(self):
        record = rr.PlayerRecord.decode(bytes(rr.PLAYER_SIZE))
        record.set("hair_style", 11)
        record.set("unknown_0d_high", 6)
        self.assertEqual(record.encode()[0x0D], 0x6B)
        self.assertEqual(rr.PlayerRecord.decode(record.encode()).get("hair_style"), 11)
        self.assertEqual(rr.field_coverage()[0x0D], 8)

    def test_code_layout_and_table(self):
        code = hs.code_for(0x14EB200)       # what the hair step installs: every style's older model
        self.assertEqual(len(code), hs.CODE_SIZE)
        table = code[hs.TABLE_OFFSET:hs.NAMES_OFFSET]
        for style in hs.STYLES:
            slot, pointer = struct.unpack_from("<B3xI", table, 8 * style.index)
            self.assertEqual(slot, hs.MESHES.index(style.mesh))
            at = pointer - 0x14EB200
            name = code[at:code.index(b"\0\0", at) + 1].decode("utf-16le").rstrip("\0")
            self.assertEqual(name, hs.texture_name(style.texture))
        self.assertEqual(hs.REQUESTS, (("nfl2k5_hair_styles", "code", 768, 16),))
        # b776-ai2, b776-pa2, b776-ns1, b777-ol1 and b777-qb3 code owners follow the hair styles (int7 order; none moves this allocation)
        # merge round 3: + stream-franchise I18's Front Office delegation owner right after force-out
        self.assertEqual(space.LATE_OWNERS[:space.LATE_OWNERS.index("nfl2k5_module_loader") + 1][-27:-5], (hs.OWNER, "nfl2k5_cpu_qb_reads", "nfl2k5_db_ball_play", "nfl2k5_play_art_routes", "nfl2k5_team_number_scale", "nfl2k5_run_blocking", "nfl2k5_qb_accuracy", "nfl2k5_formation_art_spacing", "nfl2k5_force_out", "nfl2k5_front_office_delegation", "nfl2k5_practice_injuries", "nfl2k5_ball_carrier_ai", "nfl2k5_star_retention", "nfl2k5_star_career", "nfl2k5_cpu_money_downs_late", "nfl2k5_cpu_money_downs_late_state", "nfl2k5_draft_clock", "nfl2k5_weekly_progression", "nfl2k5_player_progress_screen", "nfl2k5_contract_college_guard", "nfl2k5_sim_cb_tackles", "nfl2k5_clock_led"))  # b778-fo1 last

    def test_assignments_only_set_hair_style_and_carry_sources(self):
        document = json.loads(EDITS.read_text(encoding="utf-8"))
        rr.read_edits(document)
        keys = set()
        for edit in document["edits"]:
            self.assertEqual(set(edit["fields"]), {"hair_style"})
            self.assertIn(edit["fields"]["hair_style"], range(1, hs.NONE_STYLE + 1))
            self.assertTrue(edit["research"]["sources"])
            self.assertIn(edit["research"]["confidence"], ("high", "medium"))
            key = (edit["pool"], edit["index"])
            self.assertNotIn(key, keys)
            keys.add(key)
        by_name = {(e["first"], e["last"]): e["fields"]["hair_style"] for e in document["edits"]}
        self.assertEqual(by_name[("Trevor", "Lawrence")], 4)
        self.assertEqual(by_name[("Cam", "Ward")], 3)
        self.assertEqual(by_name[("Isaac", "TeSlaa")], 4)


class AssignmentPlanTests(unittest.TestCase):
    """The build step writes the 2026 assignments only into a roster that holds those players (runs everywhere)."""

    class Doc:
        def __init__(self, rows, rename=0, preset=None):
            from types import SimpleNamespace
            self.players = []
            for k, row in enumerate(rows):
                record = rr.PlayerRecord.decode(bytes(rr.PLAYER_SIZE))
                if preset is not None and k == 0:
                    record.set("hair_style", preset)
                last = "Someone" if k < rename else row["last"]
                self.players.append(SimpleNamespace(pool=row["pool"], index=row["index"], last=last,
                                                    offset=0x54 * k, record=record))

    def test_league_roster_gets_every_listed_player(self):
        rows = hs.load_assignments()
        plan = hs.plan_assignments(self.Doc(rows))
        self.assertTrue(plan["league"])
        self.assertEqual(len(plan["writes"]), len(rows))
        self.assertTrue(all(offset % 0x54 == 0x0D for offset, _style, _name in plan["writes"]))

    def test_other_rosters_and_user_choices_are_left_alone(self):
        rows = hs.load_assignments()
        self.assertFalse(hs.plan_assignments(self.Doc(rows, rename=len(rows) // 2))["league"])
        plan = hs.plan_assignments(self.Doc(rows, preset=hs.NONE_STYLE if rows[0]["fields"]["hair_style"] != hs.NONE_STYLE else 2))
        self.assertEqual(len(plan["kept"]), 1)

    def test_styles_that_share_a_model_add_it_once(self):
        """Lawrence's dark blond waves and the light brown ones share one model, the brown and the black high curls too"""
        for names in (hs.FAR_PIECES, hs.NEAR_PIECES):
            self.assertEqual(len(set(names)), len(names))
        self.assertEqual({s.bare for s in hs.PIECE_STYLES} - set(hs.NEAR_PIECES), set())

    def test_every_piece_fits_the_draw_calls(self):
        """Lawrence's hair is longer than one strip may be: it is split, and draws the same triangles"""
        from mod_editor.core import nfl2k5_hair_pieces as hp
        triangles = lambda s: [(s[k + (k & 1)], s[k + 1 - (k & 1)], s[k + 2]) for k in range(len(s) - 2)]  # noqa: E731
        whole = tuple(range(9001))
        parts = hp.split_strip(whole)
        self.assertEqual([t for p in parts for t in triangles(p)], triangles(whole))
        self.assertEqual(hp.split_strip((1, 2, 3)), ((1, 2, 3),))
        for rows in hp.pieces().values():
            self.assertEqual(len({p.material for p in rows}), len(rows))
            self.assertTrue(all(3 <= len(s) <= 4094 for p in rows for s in p.strips))

    def test_piece_textures_are_pictures(self):
        """no texture data inside the document (release gate): one released picture per texture, exact to the texel"""
        import tempfile
        from pathlib import Path
        from mod_editor.core import nfl2k5_hair_pieces as hp
        doc, root = hp.document(), Path(hs.__file__).resolve().parents[2]
        allowed = set((root / "packaging/release-allowlist.txt").read_text(encoding="utf-8").split())
        self.assertEqual(set(doc["textures"]), set(hp.textures()))
        for key, item in doc["textures"].items():
            self.assertEqual(set(item), {"levels", "picture", "picture_sha256"})
            self.assertIn(f"data/nfl2k5_hair_styles/art/{item['picture']}", allowed)
            levels, palette = hp.read_picture(item)                                 # checks the texels and the palette
            self.assertEqual(([[w, h] for w, h, _data in levels], len(palette)), (item["levels"], 1024))
        with tempfile.TemporaryDirectory() as folder:
            sizes, data = [[8, 4], [4, 2]], bytes(range(40))
            for clear in (range(0, 256), [255] * 7 + [0] + [255] * 248, [255] * 256):   # Pillow stores these three ways
                palette = b"".join(bytes((i, 255 - i, 7, a)) for i, a in enumerate(clear))
                hp.write_picture(Path(folder) / "t.png", sizes, data, palette)
                item = {"levels": sizes, "picture": "t.png", "picture_sha256": hp.picture_digest(data, palette)}
                self.assertEqual(hp.read_picture(item, Path(folder)), ([(8, 4, data[:32]), (4, 2, data[32:])], palette))
            with self.assertRaises(hs.HairStylesError):
                hp.read_picture({**item, "picture_sha256": "0" * 64}, Path(folder))

    def test_new_hair_only_together_with_the_new_head(self):
        """b81 rule: new head missing = the player keeps today's hair"""
        base = {(r["pool"], r["index"]): r["fields"]["hair_style"] for r in hs.load_assignments()}
        league = hs.load_league()["rows"]
        styles = lambda rows: {(r["pool"], r["index"]): r["fields"]["hair_style"] for r in rows}  # noqa: E731
        ready = [r for r in league if hs.style_number(r["style"]) is not None]
        photos = {r["photo"] for r in ready}
        none, count = hs.league_rows()
        self.assertEqual((styles(none), count["new"], count["no_new_head"]), (base, 0, len(ready)))
        every, count = hs.league_rows(photos)
        self.assertEqual(count["new"], len(ready))
        extra = {(r["pool"], r["index"]): r.get("extra", 0) for r in every}
        for row in ready:
            key = (row["pool"], row["index"])
            self.assertEqual((styles(every)[key], extra[key] & 0x1F), hs.record_values(hs.style_number(row["style"])))
        # Lawrence and Kittle: new hair with the head, today's without it, and today's without the models
        for index, number in ((669, 23), (1366, 15)):
            row = next(r for r in league if r["index"] == index)
            self.assertEqual(hs.style_number(row["style"]), number)
            self.assertEqual(styles(every)[("primary", index)], hs.record_values(number)[0])
            self.assertEqual(styles(hs.league_rows(photos - {row["photo"]})[0])[("primary", index)], base[("primary", index)])
            self.assertEqual(styles(hs.league_rows(photos, pieces=False)[0])[("primary", index)], base[("primary", index)])
        plan = hs.plan_assignments(self.Doc(every), every)
        self.assertEqual((len(plan["writes"]), plan["missing"], plan["kept"]), (len(every), [], []))

    def test_a_disc_with_the_earlier_style_is_updated(self):
        rows = hs.league_rows({r["photo"] for r in hs.load_league()["rows"]})[0]
        row = next(r for r in rows if r["index"] == 669)
        self.assertEqual(row["earlier"], 4)
        self.assertEqual(hs.plan_assignments(self.Doc([row], preset=4), [row])["writes"], [(0x0D, 14, "Trevor Lawrence")])
        self.assertEqual(hs.plan_assignments(self.Doc([row], preset=9), [row])["writes"], [])       # the user's own choice

    def test_a_number_past_15_and_the_headband_go_into_byte_9(self):
        """bits 0-4 the hair number, bits 5-7 the headband; +0x0D holds the older style, so no disc shows a bald man"""
        for style in hs.PIECE_STYLES:
            near, number = hs.record_values(style.index)
            self.assertTrue(0 < near <= 15 and number == max(0, style.index - 15) < 32, style.key)
        man = {"pool": "primary", "index": 722, "first": "Patrick", "last": "Mahomes", "photo": 214, "today": "none",
               "needs_head": True, "style": "high_curls", "band": 1}
        league = {"rows": [man]}
        rows, _count = hs.league_rows({214}, True, rows=[], league=league)
        self.assertEqual(hs.league_rows({214}, False, rows=[], league=league)[0], [])     # no models: nothing at all
        self.assertEqual(hs.league_rows(set(), True, rows=[], league=league)[0], [])      # no new head: nothing at all
        plan = hs.plan_assignments(self.Doc(rows), rows)
        self.assertEqual((plan["writes"], plan["extra"]), ([(0x0D, 3, "Patrick Mahomes")], [(0x09, 0x27, "Patrick Mahomes")]))
        same = {**league, "rows": [{**league["rows"][0], "style": league["rows"][0]["today"], "band": 2}]}
        only = hs.plan_assignments(self.Doc(rows), hs.league_rows({214}, True, rows=[], league=same)[0])
        self.assertEqual(only["extra"], [(0x09, 0x40, "Patrick Mahomes")])                # the hair stays, the band comes
        for now, left_alone in ((0x27, False), (0x02, True)):                             # the user's own choice stays
            doc = self.Doc(rows)
            doc.players[0].record.set(hs.EXTRA_FIELD, now)
            plan = hs.plan_assignments(doc, rows)
            self.assertEqual((bool(plan["kept"]), not plan["extra"]), (left_alone, left_alone))

    def test_everybody_left_out_is_named(self):
        league, photos = hs.load_league(), {r["photo"] for r in hs.load_league()["rows"]}
        plan = {"missing": ["Patrick Mahomes"], "kept": ["Trevor Lawrence"]}
        found = {r["name"]: r["reason"] for r in hs.left_out(photos - {2677}, True, plan)}
        waiting = {f"{r['first']} {r['last']}": hs.WAITING for r in league["rows"] if r["style"] in league["waiting"]}
        self.assertEqual(found, {**waiting, "Patrick Mahomes": hs.NOT_FOUND, "Trevor Lawrence": hs.OWN_STYLE,
                                 "George Kittle": hs.NO_HEAD})
        nobody = {"missing": [], "kept": []}
        self.assertEqual(len(hs.left_out((), True, nobody)), len(league["rows"]))
        for heads, pieces in ((photos, True), (photos, False), ((), True), (photos - {214}, True)):
            left, count = hs.left_out(heads, pieces, nobody), hs.league_rows(heads, pieces)[1]
            if pieces:                       # the same men as in the count of the assignment
                self.assertEqual(len(left), len(league["rows"]) - count["new"])
            else:
                self.assertIn(hs.NO_MODELS, hs.by_reason(left))

    def build(self, league_heads, on_disc, *, strict=False, pieces=True, bank=True):
        """_assign_hair on a made-up disc that carries the heads ``on_disc``."""
        from types import SimpleNamespace
        from mod_editor.core import build_steps, mod_build, nfl2k5_player_heads as ph
        seen, said = [], []

        def assign(_path, heads, models):
            seen.append((set(heads), models))
            return {"status": "applied", "league_table": hs.league_rows(heads, models)[1],
                    "left_out": hs.left_out(heads, models, {"missing": [], "kept": []})}
        receipt = {"steps": [{"step": "hair_styles"}], "result": {},
                   "player_models": {"added": ["nfl2k5_hair_pieces"] if pieces else []}}
        plan = SimpleNamespace(season_2026=True, player_heads_bank="bank" if bank else "")
        with mock.patch.object(hs, "apply_assignments", side_effect=assign), \
                mock.patch.object(ph, "new_heads", return_value=set(on_disc)), \
                mock.patch.object(ph, "players", return_value=[{"photo": p} for p in league_heads]), \
                mock.patch.object(build_steps, "strict", return_value=strict):
            mod_build._assign_hair(plan, Path("copy.iso"), receipt, lambda text, *_a: said.append(text))
        self.assertEqual(seen, [(set(on_disc), pieces)])
        self.assertIn("roster", receipt["steps"][0])
        return receipt, " ".join(said)

    def test_the_build_gives_hair_to_the_heads_on_the_disc(self):
        photos = {r["photo"] for r in hs.load_league()["rows"]}
        receipt, said = self.build(photos, photos, strict=True)
        self.assertNotIn("keep the hair they had", said)
        receipt, said = self.build(photos, photos - {214, 358})
        self.assertIn("Patrick Mahomes", said)
        self.assertIn("Trevor Lawrence", receipt["user_notes"][0])
        with self.assertRaisesRegex(ValueError, "2 players have a new head but not their hair: .*Mahomes"):
            self.build(photos, photos - {214, 358}, strict=True)
        with self.assertRaisesRegex(ValueError, "models are not on the disc"):
            self.build(photos, photos, strict=True, pieces=False)
        self.build(photos - {214}, photos - {214}, strict=True)          # no head of his in the bank: named, no stop
        self.assertIn(" more", self.build((), (), strict=True, bank=False)[1])

    def test_the_build_assigns_hair_after_the_heads(self):
        """review 12/22: the styles were given out before the heads were on the disc, so nobody got a new one"""
        import ast
        from mod_editor.core import mod_build
        tree = ast.parse(Path(mod_build.__file__).read_text(encoding="utf-8"))
        calls = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "id", getattr(node.func, "attr", ""))
                base = getattr(getattr(node.func, "value", None), "id", "")
                calls.setdefault((base, name), []).append(node.lineno)
        (heads,), (hair,) = calls["", "_apply_player_heads"], calls["", "_assign_hair"]
        self.assertLess(heads, hair)
        self.assertLess(max(calls["real", "apply_assignments"]), hair)   # the photo numbers are final by then
        self.assertEqual(len(calls["hair", "apply_assignments"]), 1)     # only inside _assign_hair

    def test_a_released_build_has_the_new_hair(self):
        """without these files the hair falls back to the older models without a word"""
        root = Path(hs.__file__).resolve().parents[2]
        wanted = [Path(m.__file__) for m in (hs, hp)] + [hp.DATA_PATH, hs.DATA_DIR.parent / "nfl2k5_hair_styles_2026_league.json"]
        for name in ("packaging/release-allowlist.txt", "install-manifest.txt"):
            listed = set((root / name).read_text(encoding="utf-8").splitlines())
            for path in wanted:
                self.assertIn(path.resolve().relative_to(root).as_posix(), listed, name)
        self.assertEqual(hp.OWNER, hs.PIECES_OWNER)

    def test_test_disc_looks_stay_out_of_the_league_table(self):
        """Players who wore somebody else's hair on a test disc keep their own in the league table."""
        rows = {(r["pool"], r["photo"]): r for r in hs.load_league()["rows"]}
        for photo, last, style in ((30999, "Terrell", "medium_locs"), (3172, "McCarthy", "wavy_brown"),
                                   (344, "Dart", "wavy_dirty_blond")):
            row = rows["primary", photo]
            self.assertEqual((row["last"], row["style"]), (last, style))

    def test_league_table_rows(self):
        table = hs.load_league()
        old = {(r["pool"], int(r["index"])): r["fields"]["hair_style"] for r in hs.load_assignments()}
        seen = set()
        for row in table["rows"]:
            # "today" is what earlier discs carry: with another number there his new hair would count as the user's choice
            self.assertEqual(hs.style_number(row["today"]), old.get((row["pool"], row["index"]), 0), row)
            self.assertTrue(row["source"].startswith("https://"), row)
            self.assertTrue(row["needs_head"] and row["photo"] > 0, row)
            self.assertTrue(hs.style_number(row["style"]) is not None or row["style"] in table["waiting"], row)
            self.assertIsNotNone(hs.style_number(row["today"]))
            # each row changes something, or confirms today's hair for the painted scalp (which reads this list)
            self.assertTrue(row["style"] != row["today"] or row.get("band") or row.get("checked"), row)
            club = {"LA": "LAR"}.get(row["team"], row["team"])   # and a headband has its cloth for both jerseys
            cloth = {0: (), 1: (club, club + "w"), 2: (club + "b",), 3: (club + "w",), 5: ("black",), 6: ("white",),
                     7: (club + "b",)}
            for name in cloth[row.get("band", 0)]:
                self.assertIn("band_" + name, hs.BAND_TEXTURES, row)
            seen.add((row["pool"], row["index"]))
        self.assertEqual(len(seen), len(table["rows"]))
        # nobody with locs, braids, twists or long hair in his photo is left without a model
        bare = [r for r in table["rows"] if r["style"] in ("none", "no_model") and r["seen"].split()[0] in
                ("locs", "braids", "straight", "bun") and not r.get("checked")]
        self.assertEqual(bare, [])


@unittest.skipUnless(PACK0.is_file(), "private USA pack 0 required")
class SceneTests(unittest.TestCase):
    def test_growth_keeps_every_retail_byte_and_round_trips(self):
        fields = hs.load_pointer_fields()
        for key in hs.KEYS:
            with self.subTest(key=key):
                original = scene(key)
                self.assertEqual(hs.scene_state(key, original), "retail")
                grown, receipt = hs.grow_scene(key, original)
                self.assertEqual(hs.scene_state(key, grown), "grown")
                self.assertEqual(hs.strip_scene(key, grown), original)
                self.assertEqual(hs.retail_shaped(key, grown), original)
                # remove the insertions: only pointer fields and the three counts may differ from retail
                pieces, cursor, shift = [], 0, 0
                for row in receipt["inserts"]:
                    pieces.append(grown[cursor:row["at"] + shift])
                    cursor = row["at"] + shift + row["bytes"]
                    shift += row["bytes"]
                pieces.append(grown[cursor:])
                folded = b"".join(pieces)
                self.assertEqual(len(folded), len(original))
                lay = hs.layout(key, original)
                allowed = set(fields[key]) | {lay.descriptor + 0x1C, lay.shape + 0x4C, lay.shape + 0x54}
                if receipt["dreads_top_words"]:      # b778 hr4: the retail dreads' word count grows by their top
                    allowed.add(hs._dreads_row(lay)["record"] + 0x7C)
                changed = {o - o % 4 for o in range(len(original)) if folded[o] != original[o]}
                self.assertTrue(changed <= allowed, sorted(changed - allowed)[:8])
                # the retail dreads keep their material, submesh and vertices
                names = hs.layout(key, grown).names
                self.assertIn("HAIR_dreads", names.values())
                self.assertEqual([names[hs.RETAIL[key]["materials"] + k] for k in range(hs.K)],
                                 [hs.material_name(m) for m in hs.MESHES])

    def test_grown_scene_parses_with_every_index_in_bounds(self):
        inventory = models._tools_module("nfl_scne_inventory")
        probe = models._tools_module("nfl_scene_probe")
        for key in hs.KEYS:
            grown, receipt = hs.grow_scene(key, scene(key))
            outer, chunk = models.parse_model_key(key)
            record = probe.ResourceRecord(outer, "resource-bytes", 0, chunk, 0, "SCNE", 0, len(grown), 0, 0xFEEDBEEF, 0,
                                          source="resource-bytes")
            parsed = inventory.parse_scene(outer * 100_000 + chunk, record, grown, {})[0]
            added = [s for s in parsed["submeshes"] if s["material_name"] in {hs.material_name(m) for m in hs.MESHES}]
            self.assertEqual(len(added), hs.K)
            self.assertTrue(all(s["all_vertex_references_in_bounds"] for s in parsed["submeshes"]))
            self.assertEqual(parsed["shapes"][0]["vertex_count"], hs.RETAIL[key]["vertices"] + receipt["added_vertices"])

    @unittest.skipUnless(HAVE_UC and XBE.is_file(), "unicorn and the USA default.xbe required")
    def test_game_loader_relocates_the_grown_scene_like_the_original(self):
        loader = Loader(retail_xbe())
        for key in hs.KEYS:
            original = scene(key)
            grown, receipt = hs.grow_scene(key, original)
            a, base_a = loader.relocate(original)
            b, base_b = loader.relocate(grown)
            inserts = [(r["at"], r["bytes"]) for r in receipt["inserts"]]
            shift = lambda o: o + sum(n for at, n in inserts if at <= o)  # noqa: E731
            lay = hs.layout(key, original)
            counts = {lay.descriptor + 0x1C, lay.shape + 0x4C, lay.shape + 0x54, lay.shape + 0x58,
                      hs._dreads_row(lay)["record"] + 0x7C}     # b778 hr4: the dreads' word count (their top)
            straddle = {at - at % 4 for at, _n in inserts if at % 4}
            moved = mismatched = 0
            for o in range(0, len(original) - 3, 4):
                if o in counts or o in straddle:
                    continue
                va = struct.unpack_from("<I", a, o)[0]
                vb = struct.unpack_from("<I", b, shift(o))[0]
                if base_a <= va <= base_a + len(original) and va != struct.unpack_from("<I", original, o)[0]:
                    want = base_b + shift(va - base_a)
                    moved += 1
                else:
                    want = va
                mismatched += vb != want
            self.assertEqual(mismatched, 0, key)
            self.assertEqual(moved, len(hs.load_pointer_fields()[key]) + 2, key)   # + the two node links the loader computes


class Loader:
    """The game's scene loader (0x45BC0 -> 0x2F140 and its record relocators) under Unicorn."""

    SCENE = 0x03000000

    def __init__(self, xbe: bytes):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
        self.xbe = xbe
        self.Uc, self.arch, self.mode = Uc, UC_ARCH_X86, UC_MODE_32

    def relocate(self, decoded: bytes) -> tuple[bytes, int]:
        from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_ESP
        mu = self.Uc(self.arch, self.mode)
        map_xbe(mu, self.xbe)
        block = struct.pack("<4s7I", b"SCNE", 0, len(decoded), 0, 0, 0, 0, 0) + decoded
        mu.mem_map(self.SCENE, (len(block) + 0xFFFF) & ~0xFFFF)
        mu.mem_write(self.SCENE, block)
        mu.mem_map(0x02E00000, 0x1000)
        mu.mem_map(0x02EF0000, 0x20000)
        mu.mem_write(0x02F00000 - 4, struct.pack("<I", 0x02E00000))
        mu.reg_write(UC_X86_REG_ESP, 0x02F00000 - 4)
        mu.reg_write(UC_X86_REG_ECX, self.SCENE)
        mu.emu_start(0x45BC0, 0x02E00000, count=50_000_000)
        return bytes(mu.mem_read(self.SCENE + 32, len(decoded))), self.SCENE + 32


def map_xbe(mu, data: bytes) -> None:
    base = struct.unpack_from("<I", data, 0x104)[0]
    count = struct.unpack_from("<I", data, 0x11C)[0]
    table = struct.unpack_from("<I", data, 0x120)[0] - base
    headers = struct.unpack_from("<I", data, 0x108)[0]
    pages = set(range(base >> 12, (base + headers + 0xFFF) >> 12))
    sections = []
    for i in range(count):
        _flags, va, vsize, raw, rsize = struct.unpack_from("<IIIII", data, table + 56 * i)
        pages |= set(range(va >> 12, (va + max(vsize, rsize) + 0xFFF) >> 12))
        sections.append((va, raw, min(rsize, vsize)))
    runs = []
    for page in sorted(pages):
        if runs and runs[-1][1] == page:
            runs[-1][1] = page + 1
        else:
            runs.append([page, page + 1])
    for lo, hi in runs:
        mu.mem_map(lo << 12, (hi - lo) << 12)
    mu.mem_write(base, data[:headers])
    for va, raw, size in sections:
        mu.mem_write(va, data[raw:raw + size])


@unittest.skipUnless(PACK0.is_file(), "private USA pack 0 required")
class CollectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = retail_outer3()
        cls.after, cls.receipt = hs.compile_collection(cls.before)

    def test_states_and_replay(self):
        self.assertEqual(hs.collection_status(self.before), "retail")
        self.assertEqual(hs.collection_status(self.after), "applied")
        self.assertEqual(hs.compile_collection(self.after)[1]["status"], "already_applied")
        self.assertLess(self.receipt["memory_growth"], 96 * 1024)

    def test_every_other_resource_is_byte_identical_and_textures_are_appended(self):
        a, b = hs._chunks(self.before), hs._chunks(self.after)
        self.assertEqual(len(b), len(a) + len(hs.TEXTURES))
        for x, y in zip(a, b):
            if models.model_key(hs.OUTER, x.index) in hs.KEYS:
                self.assertEqual(hs.retail_shaped(models.model_key(hs.OUTER, x.index),
                                                  hs.decode_span(hs._chunk_span(self.after, y))),
                                 hs.decode_span(hs._chunk_span(self.before, x)))
                continue
            self.assertEqual(hs._chunk_span(self.before, x), hs._chunk_span(self.after, y), x.index)
        textures = hs._texture_spans(self.after)
        tx = models._tools_module("nfl_txtr")
        for key, (_index, span) in textures.items():
            chunk = tx.parse_chunks(span)[0]
            out, _ = tx.decode_chunk(span, chunk)
            info = tx.parse_texture(out, chunk)
            self.assertEqual(info.name, hs.texture_name(key))
            self.assertEqual(tx.texture_to_rgba(out, chunk, info), hs.art_rgba(key))

    def test_modern_helmets_still_judges_its_own_bytes(self):
        from mod_editor.core import nfl2k5_modern_helmets as helmets
        self.assertEqual(helmets.collection_status(self.after), helmets.collection_status(self.before))

    def test_strip_collection_gives_back_the_retail_resources(self):
        stripped = hs.strip_collection(self.after)
        self.assertEqual(hs.collection_status(stripped), "retail")
        a, b = hs._chunks(self.before), hs._chunks(stripped)
        self.assertEqual(len(a), len(b))
        for x, y in zip(a, b):
            self.assertEqual(hs.decode_span(hs._chunk_span(self.before, x)), hs.decode_span(hs._chunk_span(stripped, y)))


@unittest.skipUnless(XBE.is_file(), "private USA default.xbe required")
class ExecutableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.patched, cls.receipt = hs.apply(cls.retail)

    def test_states_idempotence_and_hook(self):
        self.assertEqual(hs.status(self.retail), "retail")
        self.assertEqual(hs.status(self.patched), "applied")
        self.assertEqual(hs.apply(self.patched)[0], self.patched)
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        self.assertEqual(XbeImage(self.retail).read(hs.HOOK_VA, len(hs.HOOK_RETAIL)), hs.HOOK_RETAIL)
        va = hs.allocation(self.patched)["va"]
        self.assertEqual(XbeImage(self.patched).read(hs.HOOK_VA, 5), b"\xe9" + struct.pack("<i", va - hs.HOOK_VA - 5))

    def test_late_owner_moves_no_other_owner(self):
        base, _ = space.apply(self.retail, (("nfl2k5_honors", "code", 2560, 16), ("nfl2k5_honors", "data", 16, 16)),
                              scaleout=True)
        grown, _ = hs.apply(base)
        before = {(r["owner"], r["kind"]): r["va"] for r in space.layout(base)["allocations"]}
        after = {(r["owner"], r["kind"]): r["va"] for r in space.layout(grown)["allocations"]}
        self.assertEqual({k: after[k] for k in before}, before)
        self.assertIn((hs.OWNER, "code"), after)

    @unittest.skipUnless(HAVE_UC, "unicorn required")
    def test_patched_builder_block_under_unicorn(self):
        emu = Builder(self.patched)
        retail = Builder(self.retail)
        textures = {hs.texture_name(k): 0x7000 + i for i, k in enumerate(hs.TEXTURES)}
        lo, hi = hs.ROWS[0], hs.ROWS[2]
        for dreads in (0, 1):
            for row, count in ((0, lo), (2, hi), (1, 90)):
                self.assertEqual(emu.run(0, dreads, row, count, textures), retail.run(0, dreads, row, count, textures))
                self.assertEqual(emu.run(1, dreads, row, count, textures), [(25, 0xD7EAD)])
                self.assertEqual(emu.run(hs.NONE_STYLE, dreads, row, count, textures), [])
                for piece in (p for p in hs.PIECE_STYLES if p.index < 16):      # a disc without the pieces: the older hair, never a bald head
                    self.assertEqual(emu.run(piece.index, dreads, row, count, textures),
                                     emu.run(hs.PIECE_FALLBACK[piece.index], dreads, row, count, textures))
                    self.assertEqual(bool(emu.run(piece.index, dreads, row, count, textures)), row != 1)
            for style in hs.STYLES:
                slot = hs.MESHES.index(style.mesh)
                handle = textures[hs.texture_name(style.texture)]
                # b81 helmet-sides: the growth adds K hair materials, then set E's N cells; a hair material is the
                # retail count + its slot, whatever follows it
                self.assertEqual(emu.run(style.index, dreads, 0, lo, textures),
                                 [(hs.RETAIL[hs.LO]["materials"] + slot, handle)])
                self.assertEqual(emu.run(style.index, dreads, 2, hi, textures),
                                 [(hs.RETAIL[hs.HI]["materials"] + slot, handle)])
                self.assertEqual(emu.run(style.index, dreads, 1, 90, textures), [])        # hi_body: no hair
                self.assertEqual(emu.run(style.index, dreads, 0, lo - hs.K - hs.N, textures), [])  # ungrown scene
                self.assertEqual(emu.run(style.index, dreads, 0, lo - hs.N, textures), [])  # b775-b80 growth (no set E)
                self.assertEqual(emu.run(style.index, dreads, 0, lo, {}), [])             # texture missing


    @unittest.skipUnless(HAVE_UC, "unicorn required")
    def test_piece_styles_under_unicorn(self):
        """b81: the pieces' own cave picks the distance, helmet or bare head mesh, also behind the captain patch; the
        close-up pieces are in hi_body (row 1), where [player + 4] says that the helmet is off"""
        self.assertFalse(hs.draws_pieces(self.patched))             # the hair step alone never asks for the pieces
        payload = hs.enable_pieces(self.patched)
        self.assertEqual((hs.status(payload), hs.draws_pieces(payload)), ("applied", True))
        self.assertEqual(hs.enable_pieces(payload), payload)
        self.assertEqual(hs.apply(payload)[0], payload)             # a second hair step does not take them away
        off = hs.enable_pieces(payload, False)
        self.assertEqual((hs.status(off), hs.draws_pieces(off)), ("applied", False))
        self.assertEqual(hs.enable_pieces(off), payload)
        with self.assertRaises(hs.HairStylesError):
            hs.enable_pieces(self.retail)
        emu, old = Builder(payload), Builder(self.patched)
        lo, hi, body = hs.ROWS[0], hs.ROWS[2], hs.BODY_MATERIALS
        far, near = len(hs.FAR_PIECES), len(hs.NEAR_PIECES)
        every = {hs.texture_name(k): 0x7000 + i for i, k in enumerate(hs.TEXTURES)}
        for dreads in (0, 1):
            for row, count in ((0, lo + far), (1, body + near), (2, hi)):       # everything older draws as before
                for style in {0, 1, hs.NONE_STYLE} | {s.index for s in hs.STYLES if s.index != 2}:
                    self.assertEqual(emu.run(style, dreads, row, count, every), old.run(style, dreads, row, count, every))
        for piece in hs.PIECE_STYLES:
            own = {hs.texture_name(piece.texture): 0x7777}
            record = dict(style=piece.index) if piece.index < 16 else dict(style=6, worn=piece.index - 15)
            want = lambda order, name, first: [(first + order.index(name), 0x7777)] if name else []  # noqa: E731
            for captain in (0, 1):
                name = "CAPTAIN_patch" if captain else "HAIR2"
                run = lambda row, count, textures=own, **k: emu.run(  # noqa: E731
                    record["style"], 1, row, count, textures, name=name, worn=record.get("worn", 0), **k)
                self.assertEqual(run(0, lo + captain + far), want(hs.FAR_PIECES, piece.far, lo + captain))
                self.assertEqual(run(1, body + captain + near), want(hs.NEAR_PIECES, piece.helmet, body + captain))
                self.assertEqual(run(1, body + captain + near, bare=True), want(hs.NEAR_PIECES, piece.bare, body + captain))
                self.assertEqual(run(2, hi, bare=True), [])                                   # hi_head: nothing more
                self.assertEqual(run(1, body + captain + near, {}, bare=True), [])            # texture missing
                self.assertEqual(run(1, body, bare=True), [])                                 # a scene without them

    @unittest.skipUnless(HAVE_UC, "unicorn required")
    def test_headband_only_with_the_helmet_off(self):
        """hi_body and helmet off only; the cloth by kind, club and jersey; the black ones are the narrow ones"""
        emu = Builder(hs.enable_pieces(self.patched))
        lo, hi, body = hs.ROWS[0], hs.ROWS[2], hs.BODY_MATERIALS
        near, far = len(hs.NEAR_PIECES), len(hs.FAR_PIECES)
        names = ("KC", "KCw", "KCb", "KCp", "NYG", "NYGw", "NYGb", "NYGp", "white", "black")
        textures = {hs.texture_name("band_" + n): 0x5000 + i for i, n in enumerate(names)}
        textures[hs.texture_name("coils_brown")] = 0x7777
        wide, narrow, large = (hs.NEAR_PIECES.index(n) for n in hs.BANDS)
        cloth = {1: ("", "w"), 2: ("b", "b"), 3: ("w", "w"), 4: ("p", None), 5: (0, 0), 6: (None, None), 7: ("b", "b")}
        for captain in (0, 1):
            name = "CAPTAIN_patch" if captain else "HAIR2"
            for kind, by_jersey in cloth.items():
                for side, club, skin in ((0, "KC", 0), (0, "KC", 1), (1, "NYG", 0), (1, "NYG", 1)):
                    for white in (False, True):
                        run = lambda row, count, style=0, extra=0, **k: emu.run(  # noqa: E731
                            style, 0, row, count, textures, name=name, worn=kind << 5 | extra, side=side,
                            clubs=("KC", "NYG"), white=white, skin=skin, **k)
                        last = by_jersey[white]
                        want = {None: "white", 0: "black"}.get(last, f"{club}{last}")
                        mesh = body + captain + {2: narrow, 5: narrow, 7: large}.get(kind, wide)
                        band = (mesh, textures[hs.texture_name("band_" + want)])
                        self.assertEqual(run(1, body + captain + near, bare=True), [band], (kind, club, white))
                        self.assertEqual(run(1, body + captain + near), [])
                        self.assertEqual(run(1, body, bare=True), [])
                        self.assertEqual(run(0, lo + captain + far, bare=True), [])
                        self.assertEqual(run(2, hi, bare=True), [])
                        both = run(1, body + captain + near, 6, 7, bare=True)
                        curls = (body + captain + hs.NEAR_PIECES.index("HAIR2_curls_bare"), 0x7777)
                        self.assertEqual(both, sorted([curls, band]))
        for captain in (0, 1):          # a club without a band texture, no club letters: no band, no fault
            name = "CAPTAIN_patch" if captain else "HAIR2"
            for worn, clubs in ((0x20, ("DAL", "KC")), (0xE0, ("DAL", "KC")), (0x20, None)):
                self.assertEqual(emu.run(0, 0, 1, body + captain + near, textures, name=name, worn=worn, bare=True,
                                         clubs=clubs), [], (name, worn, clubs))

    @unittest.skipUnless(HAVE_UC, "unicorn required")
    def test_headband_club_comes_from_the_players_own_list(self):
        """Scenes that load one uniform only say nothing about the club: a visitor in white had no band there, because
        the home club's white cloth was looked for (12/22)"""
        emu = Builder(hs.enable_pieces(self.patched))
        body, near, size = hs.BODY_MATERIALS, len(hs.NEAR_PIECES), 0x54
        textures = {hs.texture_name("band_" + n): 0x5000 + i for i, n in enumerate(("KC", "KCw", "NYG", "NYGw"))}
        mesh = body + hs.NEAR_PIECES.index(hs.BANDS[0])
        for club, first in ((0, hs.HOME_PLAYERS), (1, hs.HOME_PLAYERS + hs.CLUB_PLAYERS)):
            for place in (first, first + 30 * size, first + 64 * size):
                for side in (0, 1):
                    for white in (False, True):
                        got = emu.run(0, 0, 1, body + near, textures, name="HAIR2", bare=True, worn=0x20, side=side, white=white,
                                      clubs=("NYG", "KC"), at_record=place)
                        name = hs.texture_name("band_" + ("NYG", "KC")[club] + ("w" if white else ""))
                        self.assertEqual(got, [(mesh, textures[name])], (club, hex(place), side, white))
        for place in (hs.HOME_PLAYERS - size, hs.HOME_PLAYERS + 2 * hs.CLUB_PLAYERS):      # in neither list: the uniform
            for side, club in enumerate(("NYG", "KC")):
                got = emu.run(0, 0, 1, body + near, textures, name="HAIR2", bare=True, worn=0x20, side=side, clubs=("NYG", "KC"),
                              at_record=place)
                self.assertEqual(got, [(mesh, textures[hs.texture_name("band_" + club)])])

    def test_pieces_without_their_data_file(self):
        self.assertTrue(hp.available())
        hp.document.cache_clear()
        try:
            with mock.patch.object(hp, "DATA_PATH", Path("/nonexistent/pieces.json")):
                self.assertFalse(hp.available())
        finally:
            hp.document.cache_clear()
        self.assertEqual(set(hs.PIECE_FALLBACK), {p.index for p in hs.PIECE_STYLES if p.index < 16})  # older hair


class Builder:
    """0x8F5B9 -> 0x8F5E6 of the player builder with a fake record, instance and frame; 0x449E0 is stubbed by name."""

    REC, INST, MATS, STACK, FRAME = 0x03000000, 0x03100000, 0x03200000, 0x03400000, 0x033F0000

    def __init__(self, xbe: bytes):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ESP, UC_X86_REG_EIP
        self.mu = mu = Uc(UC_ARCH_X86, UC_MODE_32)
        map_xbe(mu, xbe)
        for at in (self.REC, self.INST, self.MATS):
            mu.mem_map(at, 0x40000)
        mu.mem_map(self.STACK - 0x20000, 0x30000)
        self.textures = {}

        def lookup(uc, _address, _size, _user):
            esp = uc.reg_read(UC_X86_REG_ESP)
            ret, name = struct.unpack("<II", uc.mem_read(esp, 8))
            text = bytes(uc.mem_read(name, 80)).decode("utf-16le").split("\0")[0]
            uc.reg_write(UC_X86_REG_EAX, self.textures.get(text, 0))
            uc.reg_write(UC_X86_REG_ESP, esp + 8)
            uc.reg_write(UC_X86_REG_EIP, ret)
        mu.hook_add(UC_HOOK_CODE, lookup, begin=hs.FIND_RESOURCE, end=hs.FIND_RESOURCE)

    def run(self, style, dreads, row, count, textures, bare=False, name=None, worn=0, side=0, clubs=None, white=False,
            at_record=None, skin=None):
        from unicorn.x86_const import (UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_EDI, UC_X86_REG_EIP, UC_X86_REG_ESI,
                                       UC_X86_REG_ESP)
        mu = self.mu
        self.textures = dict(textures)
        for at in (self.REC, self.INST, self.MATS):
            mu.mem_write(at, bytes(0x40000))
        record = bytearray(0x54)
        record[0x0D], record[0x18], record[0x09] = style, dreads, worn
        mu.mem_write(self.REC, bytes(record))
        if at_record:
            mu.mem_write(at_record, bytes(record))
        mats = bytearray(0x80 * count)
        for i in range(count):
            struct.pack_into("<I", mats, 0x80 * i + 8, 0x80000001)
            struct.pack_into("<I", mats, 0x80 * i + 0x30, 0x1111)
        skull = None
        mu.mem_write(self.FRAME + hs.BUILDER_PLAYER, struct.pack("<I", self.INST + 0x3000))      # the player it builds
        mu.mem_write(self.INST + 0x3004, struct.pack("<I", int(bare)))                           # 1 = helmet off
        if name:
            for at in (hs.ROWS[0], hs.BODY_MATERIALS):
                if at < count:
                    struct.pack_into("<I", mats, 0x80 * at, self.INST + 0x1000)
            mu.mem_write(self.INST + 0x1000, (name + "\0").encode("utf-16le"))
        mu.mem_write(self.MATS, bytes(mats))
        mu.mem_write(self.INST + 0x1C, struct.pack("<II", count, self.MATS))
        mu.mem_write(self.FRAME + 8, struct.pack("<I", row))
        # the side is at -0x14; +0x10 is the skin variant, which must not matter (12/22: it was taken for the side)
        mu.mem_write(self.FRAME - 0x14, struct.pack("<I", side))
        mu.mem_write(self.FRAME + 0x10, struct.pack("<I", 1 - side if skin is None else skin))
        for k in (0, 1):                                   # the two clubs' letters, and each uniform's jersey (16 x 16, P8)
            at = self.INST + 0x4000 + 0x2000 * k
            mu.mem_write(at, ((clubs[k] if clubs else "") + "\0").encode("utf-16le"))
            mu.mem_write(hs.CLUB_NAME + k * hs.CLUB_STRIDE, struct.pack("<I", at if clubs else 0))
            pixels, colours = at + 0x100, at + 0x800
            mu.mem_write(at + 0x40, struct.pack("<4I", 0, pixels, colours, 0x04400B29))
            mu.mem_write(pixels, bytes(256))
            mu.mem_write(colours, struct.pack("<I", 0xFFE0E0E0 if white and k == side else 0xFF101080))
            for variant in (0, 1):                         # the row is side + 2 * variant, 0x180 bytes each
                mu.mem_write(hs.TEAM_TEXTURES + 0x180 * (k + 2 * variant) + 4 * hs.JERSEY_COLUMN,
                             struct.pack("<I", at + 0x40))
        mu.mem_write(0xB6532D, bytes(3 * 0x3E))
        mu.mem_write(0xB6532D + 0x3E * row, bytes([25]))
        for variant in (0, 1):                             # the dreads texture, one per skin variant
            mu.mem_write(0xB655A4 + 0x300 * variant, struct.pack("<I", 0xD7EAD))
        for reg, value in ((UC_X86_REG_EBX, at_record or self.REC), (UC_X86_REG_EDI, self.INST), (UC_X86_REG_EBP, self.FRAME),
                           (UC_X86_REG_ESI, 0), (UC_X86_REG_ESP, self.STACK)):
            mu.reg_write(reg, value)
        mu.emu_start(hs.HOOK_VA, hs.HOOK_END, count=100_000)
        assert mu.reg_read(UC_X86_REG_EIP) == hs.HOOK_END and mu.reg_read(UC_X86_REG_ESP) == self.STACK
        assert (mu.reg_read(UC_X86_REG_EBX), mu.reg_read(UC_X86_REG_EDI), mu.reg_read(UC_X86_REG_EBP)) == \
            (at_record or self.REC, self.INST, self.FRAME)
        after = bytes(mu.mem_read(self.MATS, 0x80 * count))
        shown = []
        for i in range(count):
            flags, texture = struct.unpack_from("<I", after, 0x80 * i + 8)[0], struct.unpack_from("<I", after, 0x80 * i + 0x30)[0]
            if i != skull and (flags, texture) != (0x80000001, 0x1111):
                assert flags == 0x80000000, "a shown material keeps its other flags"
                shown.append((i, texture))
        return shown


@unittest.skipUnless(PACK0.is_file() and XBE.is_file(), "private USA pack 0 and default.xbe required")
class DiscTests(unittest.TestCase):
    """A ~10 MiB synthetic XISO: the real outer 3 and default.xbe, synthetic neighbouring packs."""

    def fixture(self, path: Path) -> int:
        from nfl2k5_xiso_fixture import dir_node, xiso
        archive = hs._archive()
        outer3, xbe = retail_outer3(), retail_xbe()
        count = 6
        cursor = archive.align_up(0x9C + count * 12)
        entries = []
        for i in range(count - 1):
            length = len(outer3) if i == hs.OUTER else 32
            entries.append((hs.OUTER_ID if i == hs.OUTER else i + 1, length, cursor // 2048))
            cursor = archive.align_up(cursor + length)
        sizes = [cursor] + [2048] * 14 + [0x10000]
        entries.append((0x5150, sum(sizes[1:]), cursor // 2048))
        table = struct.pack("<3I36I", count, 0, 16, *[s // 2048 for s in sizes], *([0] * 20))
        table += b"".join(struct.pack("<3I", *e) for e in entries)
        sector, sectors = 64, []
        for size in sizes:
            sectors.append(sector)
            sector += size // 2048
        xsector = sector
        neighbour = xsector + (len(xbe) + 2047) // 2048
        sub = dir_node([(s, n, 0x80, name) for s, n, name in zip(sectors, sizes, "0123456789ABCDEF")])
        root = dir_node([(xsector, len(xbe), 0x80, "default.xbe"), (34, len(sub), 0x10, "vc_53450030"),
                         (neighbour, 8, 0x80, "neighbor")])
        with path.open("wb") as f:
            f.seek(0x10000)
            f.write(xiso.XDVDFS_MAGIC + struct.pack("<II", 33, len(root)))
            f.seek(0x107EC)
            f.write(xiso.XDVDFS_MAGIC)
            f.seek(33 * 2048)
            f.write(root)
            f.seek(34 * 2048)
            f.write(sub)
            f.seek(sectors[0] * 2048)
            f.write(table)
            f.seek(sectors[0] * 2048 + entries[hs.OUTER][2] * 2048)
            f.write(outer3)
            f.write(b"\x9f" * (archive.align_up(len(outer3)) - len(outer3)))
            f.seek(xsector * 2048)
            f.write(xbe)
            f.seek(neighbour * 2048)
            f.write(b"KEEPTHIS")
        return neighbour * 2048

    def test_pack0_growth_status_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = (Path(tmp) / "fixture.iso").resolve()
            neighbour = self.fixture(path)
            self.assertEqual(hs.image_status(path), "retail")
            receipt = hs.apply_to_image(path)
            self.assertEqual(receipt["status"], "applied")
            self.assertEqual(hs.resource_status(path), "applied")
            self.assertEqual(hs.image_status(path), "partial")      # the executable owner is the other half
            with path.open("rb") as f:
                f.seek(neighbour)
                self.assertEqual(f.read(8), b"KEEPTHIS")
            archive = hs._archive()
            with archive.Disc(path, descriptors=()) as disc:
                entry = disc.archive_entries[hs.OUTER]
                self.assertEqual(entry.size, len(retail_outer3()) + receipt["growth"])
            self.assertEqual(hs.apply_to_image(path)["status"], "already_applied")


    def test_final_gate_refuses_an_image_that_lost_half_of_the_hair(self):
        """b778-hr3: the build's publication gate re-reads the finished image."""
        with tempfile.TemporaryDirectory() as tmp:
            path = (Path(tmp) / "fixture.iso").resolve()
            self.fixture(path)
            with self.assertRaisesRegex(hs.HairStylesError, "'retail'"):
                hs.verify_final(path)
            hs.apply_to_image(path)
            with self.assertRaisesRegex(hs.HairStylesError, "'partial'"):
                hs.verify_final(path)      # resources without the executable owner


#: b778-hr3: the released v0.6.1 disc (read only; private, the test skips without it)
V061_DISC = Path(os.environ.get("NFL2K5_V061_DISC",
                                "/media/noah/Storage/2K5 Discs/SOFTDRINK 2K28 v0.6.1 (2026-10-20).xiso.iso"))


class FinalGateTests(unittest.TestCase):
    """b778-hr3: verify_final, the publication gate mod_build runs after every step."""

    def test_roster_loss_after_the_hair_step_is_refused(self):
        lost = {"league": True, "listed": 259, "carried": 258, "lost": ["Trevor Lawrence"]}
        with mock.patch.object(hs, "image_status", return_value="applied"), \
                mock.patch.object(hs, "roster_status", return_value=lost):
            with self.assertRaisesRegex(hs.HairStylesError, "lost the 2026 hair assignments.*Trevor Lawrence"):
                hs.verify_final("image.iso", {"status": "applied"})
            # a user's own league roster (the step skipped the assignments) is not judged by the 2026 list
            self.assertEqual(hs.verify_final("image.iso", {"status": "skipped"}), {"status": "applied"})
            self.assertEqual(hs.verify_final("image.iso"), {"status": "applied"})
        photo = next(r["photo"] for r in hs.load_league()["rows"] if r["index"] == 669)
        receipt = {"status": "applied", "new_heads": [photo], "pieces": True}
        fine = {"league": True, "listed": 1, "carried": 1, "lost": []}
        with mock.patch.object(hs, "image_status", return_value="applied"), \
                mock.patch.object(hs, "roster_status", return_value=fine) as status:
            hs.verify_final("image.iso", receipt, heads=[photo])
            self.assertEqual(status.call_args.kwargs, {"heads": [photo], "pieces": True})
            with self.assertRaisesRegex(hs.HairStylesError, "no new head"):
                hs.verify_final("image.iso", receipt, heads=[])

    @unittest.skipUnless(V061_DISC.is_file(), "the released v0.6.1 disc is private")
    def test_released_disc_carries_every_assignment_and_a_cleared_byte_is_seen(self):
        from mod_editor.core import nfl2k5_roster_records as rr
        resource = hs.main_roster(V061_DISC)
        status = hs.roster_status(V061_DISC, resource)
        self.assertEqual((status["league"], status["carried"], status["lost"]), (True, 259, []))
        document = rr.RosterDocument(resource[rr.RESOURCE_HEADER_SIZE:], base=0, source="image",
                                     resource_header=resource[:rr.RESOURCE_HEADER_SIZE])
        lawrence = next(p for p in document.players if (p.pool, p.index) == ("primary", 669))
        self.assertEqual(lawrence.last, "Lawrence")
        cleared = bytearray(resource)
        cleared[rr.RESOURCE_HEADER_SIZE + lawrence.offset + 0x0D] &= 0xF0
        status = hs.roster_status(V061_DISC, bytes(cleared))
        self.assertEqual((status["carried"], status["lost"]), (258, ["Trevor Lawrence"]))


# ------------------------------------------------------------------------------------------------ b776 hr2: riding hair
#: the five meshes hr2 leaves alone, byte for byte as b775 shipped them (records | strip, base64); afro_puff as redrawn
#: in beta 82 (the same strip and number of points)
B775_PARTS = {
    "o3c113": {"long_locs": "aad13afaac2cd953a2548cf825a40a8747d79448c9b6f1b98123ca77dc08382e",
               "afro_puff": "9cd8e6491276e2ab49aeb29fa78a8c849d313440d8618467ded12b4625fab2c5",
               "braids": "6b8020dc93109b1ff3e611230f7269716e8a8a7b91d01cf9664a0a16bae063b0",
               "bun": "f5becfc08637842c99702f806dd75d1bf67ac5e8983a0be32955a05d1f8e3529",
               "mullet": "ede16e2d7bfbd92c61cc8a8c39471d36e2648cea4c50ae7c89d1e1bce5eeb726"},
    "o3c115": {"long_locs": "0f7d171337f05dcbe89951761585ecdec9f8f0723f1268f45a2bf0239bccc50e",  # beta 82: four lock ends no longer fold back
               "afro_puff": "4115e44cd816b43dcb51742ac6779515b00d6065443f9aae1cf04798cfcebd1a",
               "braids": "fd2d2bebb6e5760c80ab4fd083704bd646b4fead84c909b2db69ab902cb27241",
               "bun": "923d93d2004b152432673a13746383fc31e393229975f5b5b6f7d3ba187d525e",
               "mullet": "a4d5980f6615ec8081b583899dfe3793becadc08e2c7dabdb46a7ba26c31d5db"}}
RIDING = ("long_flow", "short_twists")
#: joints a riding entry may use: hi_head thorax/neck/head; lo_body thorax/neck/head and the two shoulder pads
RIDING_JOINTS = {hs.HI: {0, 1, 2}, hs.LO: {10, 11, 12, 23, 24}}
THORAX = {hs.HI: 0, hs.LO: 10}
HEAD = {hs.HI: 2, hs.LO: 12}
JERSEY = ("UNIF_jersey", "UNIF_sleeve", "PLAYERNAME", "PLAYERNAME_long", "NUMBER_L", "NUMBER_M", "NUMBER_R",
          "NUMBER_shoulder_A_L", "NUMBER_shoulder_A_M", "NUMBER_shoulder_A_R", "NUMBER_shoulder_B_L",
          "NUMBER_shoulder_B_M", "NUMBER_shoulder_B_R")
BODY_FROM_HEAD = (0.0, 33.9, -4.6)


def part_entries(document, key, mesh):
    """Per vertex of a part: its palette entry's [(joint, weight)] (base slots or the part's riding slots)."""
    records, _strip = hs._part(document, key, mesh)
    stride = sum(document["scenes"][key]["strides"])
    base = {slot: [(joint, 1.0)] for _name, (slot, joint) in hs.PALETTE[key].items()}
    extra = {int(slot): [(int(j), float(w)) for j, w in parts] for slot, _entry, parts in
             document["scenes"][key]["parts"][mesh].get("palette", [])}
    out = []
    for v in range(len(records) // stride):
        selector = struct.unpack_from("<h", records, v * stride + document["scenes"][key]["strides"][0] + 4)[0]
        slot = selector // 3
        out.append((selector % 3, base.get(slot) or extra.get(slot)))
    return out


class RidingCatalogueTests(unittest.TestCase):
    """b776 hr2. Runs everywhere."""

    def test_the_other_meshes_keep_their_b775_bytes(self):
        document = hs.load_geometry()
        for key, parts in B775_PARTS.items():
            for mesh, digest in parts.items():
                item = document["scenes"][key]["parts"][mesh]
                self.assertEqual(sha((item["records"] + "|" + item["strip"]).encode()), digest, (key, mesh))
                self.assertNotIn("palette", item)

    def test_the_geometry_passes_the_release_text_check(self):
        """b778 3d1: the release check refuses any run of more than 4,096 characters without whitespace (a possible
        embedded blob); hr4's hair-top records are split into lines and joined back by the module."""
        text = hs.GEOMETRY_PATH.read_text(encoding="utf-8")
        self.assertLessEqual(max(len(token) for token in text.split()), 4096)
        tops = hs.load_geometry()["scenes"][hs.HI]["tops"]
        self.assertTrue(any(isinstance(item["records"], list) for item in tops.values()))
        for name in hs.TOP_KEYS:
            records, strip = hs._top(hs.load_geometry(), hs.HI, name)
            self.assertTrue(records and strip)

    def test_riding_palettes_are_well_formed(self):
        document = hs.load_geometry()
        self.assertTrue(all(document["scenes"][key]["parts"][mesh].get("palette") for key, mesh in
                            ((hs.HI, "long_flow"), (hs.LO, "long_flow"), (hs.LO, "short_twists"))))
        for key in hs.KEYS:
            base_slots = {slot for slot, _joint in hs.PALETTE[key].values()}
            for mesh in RIDING:
                with self.subTest(key=key, mesh=mesh):
                    palette = document["scenes"][key]["parts"][mesh].get("palette", [])
                    slots = [int(s) for s, _e, _p in palette]
                    self.assertEqual(len(slots), len(set(slots)))
                    self.assertFalse(set(slots) & base_slots)
                    self.assertTrue(all(0 <= s < models.PALETTE_SLOTS - 1 for s in slots))
                    for _slot, _entry, parts in palette:
                        self.assertTrue({int(j) for j, _w in parts} <= RIDING_JOINTS[key])
                        self.assertAlmostEqual(sum(float(w) for _j, w in parts), 1.0, places=5)
                    for remainder, parts in part_entries(document, key, mesh):
                        self.assertEqual(remainder, 0)
                        self.assertIsNotNone(parts)

    def test_hair_below_the_rim_rides_with_the_thorax(self):
        """Every vertex rides the head (the roots under the helmet) or carries at least a fifth of the thorax, the
        way the lower neck skin and the jersey do; before hr2 the rows on the collar followed the neck alone."""
        document = hs.load_geometry()
        for key in hs.KEYS:
            for mesh in RIDING:
                entries = part_entries(document, key, mesh)
                head = sum(1 for _r, parts in entries if parts == [(HEAD[key], 1.0)])
                thorax = [sum(w for j, w in parts if j == THORAX[key]) for _r, parts in entries]
                self.assertTrue(all(t >= 0.19 or parts == [(HEAD[key], 1.0)]
                                    for t, (_r, parts) in zip(thorax, entries)), (key, mesh))
                self.assertGreater(head, 0)
                self.assertGreater(sum(1 for t in thorax if t >= 0.19), len(entries) // 4, (key, mesh))


@unittest.skipUnless(PACK0.is_file(), "private USA pack 0 required")
class RidingSceneTests(unittest.TestCase):
    """b776 hr2, on the retail scenes."""

    def test_a_scene_whose_blend_differs_is_refused(self):
        original = bytearray(scene(hs.HI))
        lay = hs.layout(hs.HI, original)
        entry = int(hs.load_geometry()["scenes"][hs.HI]["parts"]["long_flow"]["palette"][0][1])
        transforms = struct.unpack_from("<H", original, lay.shape + 0x50)[0]
        at = hs._rel(bytes(original), lay.shape + 0x60) + 0x1C * (entry - transforms)
        struct.pack_into("<f", original, at + 8, 0.75)            # first source weight of that blend
        with self.assertRaises(hs.HairStylesError):
            hs.grow_scene(hs.HI, bytes(original))

    def test_grown_riding_submeshes_carry_their_slots(self):
        document = hs.load_geometry()
        for key in hs.KEYS:
            grown, _receipt = hs.grow_scene(key, scene(key))
            lay = hs.layout(key, grown)
            table = hs.palette_entries(lay, grown)
            for row in lay.submesh_rows:
                mesh = row["name"][len("HAIR_"):]
                if mesh not in RIDING:
                    continue
                mapping = struct.unpack_from("<56H", grown, row["record"] + 8)
                first, last = struct.unpack_from("<HH", grown, row["record"] + 4)
                for slot, entry, parts in document["scenes"][key]["parts"][mesh].get("palette", []):
                    self.assertEqual(mapping[slot], entry)
                    self.assertTrue(first <= slot <= last)
                    self.assertEqual([(int(j), round(w, 5)) for j, w in table[entry]],
                                     [(int(j), round(float(w), 5)) for j, w in parts])

    def test_riding_hair_clears_the_jersey_nameplate_and_numbers_in_the_bind_pose(self):
        """No sample of the two rebuilt meshes lies behind the jersey surface (nameplate and numbers included) in the
        bind pose; b775's long hair passed under the nameplate and dipped into the collar."""
        import numpy as np
        gen = __import__("nfl2k5_hair_styles_generate")
        outer3 = retail_outer3()
        rig = gen.Rig(outer3)
        bodies = {hs.HI: rig.body, hs.LO: rig.lo}
        for key in hs.KEYS:
            grown, receipt = hs.grow_scene(key, scene(key))
            sc = gen.Scene(key, grown)
            body = bodies[key]
            tris = body.tris(list(JERSEY))
            tris = tris[body.pos[tris].mean(axis=1)[:, 1] > 38.0]
            raw = models.read_lane_u32(body.d, body.shape, body.lanes.normal, body.n)
            normals = np.array([models.decode_normpacked3(w) for w in raw])
            corners = body.pos[tris]
            bary = [(1 - i / 6 - j / 6, i / 6, j / 6) for i in range(7) for j in range(7 - i)]
            js = np.concatenate([corners[:, 0] * a + corners[:, 1] * b + corners[:, 2] * c for a, b, c in bary])
            ns = np.concatenate([normals[tris[:, 0]] * a + normals[tris[:, 1]] * b + normals[tris[:, 2]] * c
                                 for a, b, c in bary])
            ns /= np.linalg.norm(ns, axis=1, keepdims=True)
            shift = np.array(BODY_FROM_HEAD) if key == hs.HI else np.zeros(3)     # hi_head is in the thorax frame
            for part in receipt["parts"]:
                if part["mesh"] not in RIDING:
                    continue
                hair_tris = sc.tris([hs.material_name(part["mesh"])])
                hp = sc.pos + shift
                pts = np.concatenate([hp[hair_tris[:, 0]] * a + hp[hair_tris[:, 1]] * b + hp[hair_tris[:, 2]] * c
                                      for a, b, c in bary[::4]])
                worst = 0.0
                for chunk in range(0, len(pts), 512):
                    p = pts[chunk:chunk + 512]
                    d2 = ((p[:, None, :] - js[None, :, :]) ** 2).sum(-1)
                    i = d2.argmin(1)
                    d = np.sqrt(d2[np.arange(len(p)), i])
                    sd = ((p - js[i]) * ns[i]).sum(1)
                    inside = (d < 5.0) & (sd < -0.1) & (np.abs(sd) >= 0.5 * d)
                    if inside.any():
                        worst = max(worst, float(-sd[inside].min()))
                self.assertEqual(worst, 0.0, (key, part["mesh"]))


# ------------------------------------------------------------------------------------------------ b778 hr4: hair tops
#: every part as shipped before b778 hr4 (b775 meshes + b776 hr2's two riding meshes): the tops add, never replace
B778_PARTS = {
    "o3c113": {"short_twists": "093bc4a84e84ddb72d8775bdc8b412accef793fc3df4adea40099793b85caa01",
               "long_flow": "c82ee03760d8d82da27a478c0ecf8337a8db10e983e7ec446bdc4b3d06b4dfc4"},
    "o3c115": {"short_twists": "9161a84f3da248a184013a03fbea9b2c0782ff13d954eb34bcd026e260044cee",
               "long_flow": "a691f2486112d810e81424d8fa7e320645894e3a0d937267c7793e987286cf9f"}}
#: lo_body grown from the retail scene with the pre-hr4 geometry (no top there: distant players wear the helmet)
LO_GROWN_SHA256 = "5b4f4f39326763a50330600ba63d0ed69a8a0a51bc405891de5f0c7d3f91536e"
TOP_TEXTURES = {"locs": ("strands_blond", "strands_brown", "strands_black"),
                "dreads": ("dread", "locs_dark", "locs_light", "twists_dark")}


def top_vertices(document, name):
    records, strip = hs._top(document, hs.HI, name)
    stride = sum(document["scenes"][hs.HI]["strides"])
    return records, strip, stride


class TopsCatalogueTests(unittest.TestCase):
    """b778 hr4 (Noah 10/22: "guys who have dreads should never be bald"). Runs everywhere."""

    def test_tops_only_in_the_close_up_head_and_only_for_the_dreads_styles(self):
        document = hs.load_geometry()
        self.assertEqual(set(document["scenes"][hs.HI]["tops"]), set(hs.TOP_KEYS))
        self.assertNotIn("tops", document["scenes"][hs.LO])
        self.assertEqual(set(hs.TOP_OF_MESH.values()) | {hs.DREADS_TOP}, set(hs.TOP_KEYS))
        styles = {s.index for s in hs.STYLES if s.mesh in hs.TOP_OF_MESH}
        self.assertEqual(styles, {2, 3, 4, 5, 9, 10, 11, 12})  # locs/twists + long_flow/mullet (b81 I35)
        self.assertEqual(
            {s.key for s in hs.STYLES if s.index in styles},
            {"long_locs", "short_twists", "long_locs_light",
             "long_flow_blond", "long_flow_brown", "long_flow_black",
             "mullet_brown", "mullet_blond"},
        )

    def test_every_part_keeps_its_bytes(self):
        document = hs.load_geometry()
        for key in hs.KEYS:
            pins = {**B775_PARTS[key], **B778_PARTS[key]}
            self.assertEqual(set(pins), set(hs.MESHES))
            for mesh, digest in pins.items():
                item = document["scenes"][key]["parts"][mesh]
                self.assertEqual(sha((item["records"] + "|" + item["strip"]).encode()), digest, (key, mesh))
                self.assertNotIn("top", item)

    def test_tops_ride_the_head_within_budget(self):
        document = hs.load_geometry()
        strides = document["scenes"][hs.HI]["strides"]
        head = 3 * hs.PALETTE[hs.HI]["head"][0]
        for name in hs.TOP_KEYS:
            records, strip, stride = top_vertices(document, name)
            count = len(records) // stride
            self.assertEqual(len(records) % stride, 0)
            self.assertLessEqual(count, 260, name)
            self.assertLess(max(strip), count)
            selectors = {struct.unpack_from("<h", records, v * stride + strides[0] + 4)[0] for v in range(count)}
            self.assertEqual(selectors, {head}, name)

    def test_words_add_a_top_batch_to_the_locs_meshes_and_the_retail_dreads(self):
        document = hs.load_geometry()
        gltf = models._tools_module("nfl_scne_gltf")
        from mod_editor.core.nfl2k5_modern_helmets import encode_strip
        stride = sum(document["scenes"][hs.HI]["strides"])
        first = hs.RETAIL[hs.HI]["vertices"]
        added = hs._added(document, hs.HI, first, stride)
        tops = added["tops"]
        self.assertEqual(set(tops), set(hs.TOP_KEYS))
        self.assertEqual(added["added"], sum(p["vertices"] for p in added["parts"]) + sum(t["vertices"] for t in tops.values()))

        def batches(words):
            raw = struct.pack(f"<{len(words)}I", *words)
            return [list(b) for _mode, b in gltf.decode_batches(raw, 0, len(words))]
        for part in added["parts"]:
            own = encode_strip([part["first_vertex"] + i for i in part["strip"]])
            name = hs.TOP_OF_MESH.get(part["mesh"])
            if name is None:
                self.assertEqual(part["mesh_words"], own, part["mesh"])
                continue
            top = tops[name]
            self.assertEqual(part["mesh_words"][:len(own)], own)
            self.assertEqual(batches(part["mesh_words"])[-1], [top["first_vertex"] + i for i in top["strip"]])
        dreads = tops[hs.DREADS_TOP]
        self.assertEqual(batches(added["dreads_words"]), [[dreads["first_vertex"] + i for i in dreads["strip"]]])
        lo = hs._added(document, hs.LO, hs.RETAIL[hs.LO]["vertices"], sum(document["scenes"][hs.LO]["strides"]))
        self.assertEqual((lo["tops"], lo["dreads_words"]), ({}, []))


class TopsSceneTests(unittest.TestCase):
    """b778 hr4 on the retail scenes (private USA data)."""

    def test_retail_dreads_draw_their_own_words_then_their_top(self):
        gltf = models._tools_module("nfl_scne_gltf")
        original = scene(hs.HI)
        grown, receipt = hs.grow_scene(hs.HI, original)
        before, after = hs._dreads_row(hs.layout(hs.HI, original)), hs._dreads_row(hs.layout(hs.HI, grown))
        self.assertEqual(after["words"], before["words"] + receipt["dreads_top_words"])
        self.assertGreater(receipt["dreads_top_words"], 0)
        self.assertEqual(grown[after["command"]:after["command"] + 4 * before["words"]],
                         original[before["command"]:before["command"] + 4 * before["words"]])
        old = [list(b) for _m, b in gltf.decode_batches(original, before["command"], before["words"])]
        new = [list(b) for _m, b in gltf.decode_batches(grown, after["command"], after["words"])]
        top = receipt["tops"][hs.DREADS_TOP]
        self.assertEqual(new[:len(old)], old)
        self.assertEqual(len(new), len(old) + 1)
        self.assertTrue(all(top["first_vertex"] <= v < top["first_vertex"] + top["vertices"] for v in new[-1]))

    def test_lo_body_growth_is_unchanged(self):
        # b81 helmet-sides: the hair-only growth is byte for byte the pinned one (b775-b80 discs carry the same but for
        # the afro puff's points, HI and LO of hs.LEGACY_POINTS); set E
        # is pinned by test_b81_helmet_side_numbers_geometry
        grown, receipt = hs.grow_scene(hs.LO, scene(hs.LO), numbers=False)
        self.assertEqual(sha(grown), LO_GROWN_SHA256)
        self.assertEqual(receipt["dreads_top_words"], 0)

    def test_tops_cover_the_crown_and_the_back_inside_both_shells(self):
        """Every ray from the head centre to the skull's crown (above 47 cm, behind the hairline) and back of the head
        passes through each top; no top sample is under the skin (but behind the ear, which stands out of the hair) or
        within 3 mm of either Riddell shell. Before b778 hr4 nothing covered the crown: a style's hair started under the
        helmet's back rim."""
        import numpy as np
        gen = __import__("nfl2k5_hair_styles_generate")
        rig = gen.Rig(retail_outer3())
        grown, _receipt = hs.grow_scene(hs.HI, scene(hs.HI))
        g = gen.Scene(hs.HI, grown)
        skull = rig.hi.tris(["SKIN_skull"])
        samples = np.einsum("sk,tkd->tsd", gen._bary(3), rig.hi.pos[skull]).reshape(-1, 3)
        crown = samples[(samples[:, 1] > 47) & (samples[:, 2] < 15)]
        back = samples[(samples[:, 2] < 4) & (samples[:, 1] > 38)]
        scalp = gen.Scalp(rig.hi, np.zeros((4, 4)))

        def covered(points, tris):
            rel = points - gen.TOP_CENTRE
            dirs = rel / np.linalg.norm(rel, axis=1)[:, None]
            hit = np.zeros(len(points), bool)
            for a in range(0, len(points), 128):
                t, _u, _v = gen._raycast(gen.TOP_CENTRE, dirs[a:a + 128], tris)
                hit[a:a + 128] = np.isfinite(t).any(axis=1)
            return hit.mean()
        for material in ("HAIR_long_locs", "HAIR_short_twists", "HAIR_dreads"):
            with self.subTest(material=material):
                tris = g.pos[g.tris([material])]
                self.assertEqual(covered(crown, tris), 1.0)
                self.assertGreaterEqual(covered(back, tris), 0.99)
        document = hs.load_geometry()
        for name in hs.TOP_KEYS:
            mesh = gen.Mesh()
            _records, strip, _stride = top_vertices(document, name)
            top = _receipt["tops"][name]
            mesh.P = list(g.pos[top["first_vertex"]:top["first_vertex"] + top["vertices"]])
            mesh.strip = strip
            self.assertGreaterEqual(gen.top_checks(scalp, mesh)["min_inside_shell_cm"], 0.3, name)
            points = np.einsum("sk,tkd->tsd", gen._bary(4), np.array(mesh.P)[mesh.tris()]).reshape(-1, 3)
            rel = points - gen.TOP_CENTRE
            length = np.linalg.norm(rel, axis=1)
            under = points[length <= scalp.cast(rel / length[:, None])[0]]
            ear = (abs(under[:, 0]) > 7) & (under[:, 1] > 36) & (under[:, 1] < 44) & (under[:, 2] > 2) & (under[:, 2] < 11)
            self.assertTrue(ear.all(), (name, under[~ear][:5]))

    @unittest.skipUnless(RETAIL_DISC.is_file(), "NFL2K5_RETAIL_XISO required")
    def test_the_head_s_own_hair_stays_under_the_top_on_every_shared_head(self):
        """Beta 82: the plain heads (9001 ...) have hair of their own in their shape, up to 1.4 cm thick, which came
        through the light hair. Above the ears no sample of the light styles' top is under the skin of any of the 42;
        the lower top of the dark styles may lose a little, dark on dark."""
        import numpy as np
        from mod_editor.core import nfl2k5_alien_prospect as prospect
        from mod_editor.core import nfl2k5_player_heads as heads
        from nfl2k5_playbook_position_recode import OuterImage
        gen = __import__("nfl2k5_hair_styles_generate")
        tx = models._tools_module("nfl_txtr")
        hi = gen.Rig(retail_outer3()).hi
        count = hi.lanes.vertex_count
        region = hi.lanes.record_offset + 0x78
        region += struct.unpack_from("<i", hi.d, region)[0] - 1
        moves = {}
        for channel in models.morph_channels(hi.d, hi.lanes):
            move, at = np.zeros((count, 3)), region + channel["data_offset"]
            for _ in range(channel["record_count"]):
                n, first = struct.unpack_from("<HH", hi.d, at)
                move[first:first + n] += np.frombuffer(hi.d, np.uint8, n * 10, at + 4).reshape(n, 10)[:, :6].copy().view("<i2")
                at += 4 + n * 10
            moves[heads.slider_hash(channel["name"])] = move / 32767 * np.array(hi.lanes.scale)
        names = {prospect.name_id(f"pf{9001 + 100 * tone + face}.iff") for tone in range(6) for face in range(7)}
        shapes = []
        with OuterImage(RETAIL_DISC) as image:
            for entry in image.entries:
                if entry.name_id in names:
                    raw = image.read(entry.virtual_offset, entry.size)
                    c = next(c for c in tx.parse_chunks(raw, allow_trailing=True) if c.kind == "SHAP")
                    shapes.append(heads.shape_entries(raw[c.offset:c.offset + 32 + c.stored_size]))
        self.assertEqual(len(shapes), 42)
        for name in hs.TOP_KEYS:
            records, strip, stride = top_vertices(hs.load_geometry(), name)
            raw = np.frombuffer(records, np.uint8).reshape(-1, stride)[:, :6].copy().view("<i2")
            points = raw / 32767 * np.array(hi.lanes.scale) + np.array(hi.lanes.offset)
            tris = np.array([strip[k:k + 3] for k in range(len(strip) - 2) if len(set(strip[k:k + 3])) == 3])
            rel = np.einsum("sk,tkd->tsd", gen._bary(3), points[tris]).reshape(-1, 3) - gen.TOP_CENTRE
            rel = rel[rel[:, 1] > 5.5]
            length = np.linalg.norm(rel, axis=1)
            for shape in shapes:
                hi_pos, hi.pos = hi.pos, hi.pos.copy()
                try:
                    for key, weight in shape:
                        if key in moves:
                            hi.pos[:count] += moves[key] * weight
                    skin = gen.Scalp(hi, np.zeros((4, 4))).cast(rel / length[:, None])[0]
                finally:
                    hi.pos = hi_pos
                self.assertLess(float((length <= skin).mean()), 0.004 if name == "locs" else 0.06, name)

    def test_a_disc_with_the_earlier_points_is_upgraded_and_any_other_is_refused(self):
        document = json.loads(hs.GEOMETRY_PATH.read_text(encoding="utf-8"))
        part = document["scenes"][hs.HI]["parts"]["afro_puff"]
        points = bytearray(hs._b64_field(part["records"]))
        points[0] ^= 1
        part["records"] = base64.b64encode(points).decode()
        original = scene(hs.HI)
        now, _receipt = hs.grow_scene(hs.HI, original)
        other, _receipt = hs.grow_scene(hs.HI, original, document)
        self.assertFalse(hs._older_points(hs.HI, other, (now,)))
        digest = sha(b"".join(other[a:b] for a, b in hs._hair_points(hs.HI, other)))
        with mock.patch.dict(hs.LEGACY_POINTS, {hs.HI: (digest,)}):
            self.assertTrue(hs._older_points(hs.HI, other, (now,)))
            changed = bytearray(other)
            changed[hs._hair_points(hs.HI, other)[0][0] - 1] ^= 1              # a byte of the game's own model
            self.assertFalse(hs._older_points(hs.HI, bytes(changed), (now,)))
        self.assertEqual(hs.strip_scene(hs.HI, other), original)

    def test_top_texels_are_opaque(self):
        """Every sample of a top's triangles lands on an opaque texel of each texture it is drawn with (alpha test
        would otherwise show the scalp through it). Only the first five rows of the strand pictures, the hairline, are
        ragged on purpose."""
        import numpy as np
        from PIL import Image
        gen = __import__("nfl2k5_hair_styles_generate")
        tx = models._tools_module("nfl_txtr")
        outer3 = retail_outer3()
        c = hs._chunks(outer3)[hs.DREAD_CHUNK]
        span = hs._chunk_span(outer3, c)
        cc = tx.parse_chunks(span)[0]
        d, _ = tx.decode_chunk(span, cc)
        info = tx.parse_texture(d, cc)
        alpha = {"dread": np.frombuffer(tx.texture_to_rgba(d, cc, info), np.uint8).reshape(64, 64, 4)[..., 3]}
        for key in hs.TEXTURES:
            alpha[key] = np.asarray(Image.open(hs.ART_DIR / f"{key}.png").convert("RGBA"))[..., 3]
        grown, receipt = hs.grow_scene(hs.HI, scene(hs.HI))
        g = gen.Scene(hs.HI, grown)
        for name, textures in TOP_TEXTURES.items():
            top = receipt["tops"][name]
            _records, strip, _stride = top_vertices(hs.load_geometry(), name)
            tris = []
            for k in range(len(strip) - 2):
                t = strip[k:k + 3]
                if len(set(t)) == 3:
                    tris.append(t)
            uv = g.uv[top["first_vertex"]:top["first_vertex"] + top["vertices"]]
            samples = np.einsum("sk,tkd->tsd", gen._bary(4), uv[np.array(tris)]).reshape(-1, 2)
            for texture in textures:
                a = alpha[texture]
                xi = np.clip((samples[:, 0] * 64).astype(int), 0, 63)
                yi = np.clip((samples[:, 1] * 64).astype(int), 0, 63)
                inner = yi >= (5 if name == "locs" else 0)
                self.assertTrue((a[yi, xi] >= 128)[inner].all(), (name, texture))


if __name__ == "__main__":
    unittest.main()
