"""2026 NFL officials (beta 77 rf1, the new body b81): the pins and the shipped art, the Build wiring, and, when a retail USA image is
present, the real compile of the referee scene, the caps, the hands, the faces and the number textures against their pins.

The always-on tests read only the repository. The retail checks read the user's own disc image and skip without it
(point NFL2K5_RETAIL_XISO at the retail USA .xiso.iso).
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
for _extra in (ROOT, ROOT / "tools", ROOT / "tests"):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from mod_editor.core import mod_build  # noqa: E402
from mod_editor.core import nfl2k5_build_settings as build_settings  # noqa: E402
from mod_editor.core import nfl2k5_modern_officials as mo  # noqa: E402
from mod_editor.core import nfl2k5_officials_faces as of  # noqa: E402
from mod_editor.core import nfl2k5_officials_model as om  # noqa: E402

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", str(ROOT / "ESPN NFL 2K5 (USA).xiso.iso")))
HAVE_RETAIL = RETAIL.is_file()
PARTS = {"scene:referee", "tset:rhat", "tset:rhand", "row:faces_numbers"}


def _rgba(name):
    import numpy as np
    from PIL import Image
    with Image.open(mo.art_path(name)) as image:
        return np.asarray(image.convert("RGBA")).astype(int)


class PinsAndArt(unittest.TestCase):
    def test_pins_name_every_part(self):
        pins = mo.pins()
        self.assertEqual(pins["archive"], "gamedata.iff")
        self.assertEqual({p["part"] for p in pins["parts"]}, PARTS)
        for p in pins["parts"]:
            self.assertNotEqual(p["retail_sha256"], p["applied_sha256"])
            fits = list(p["fit"].values()) if p["kind"] == "ROW" else [p["fit"]]
            for fit in fits:
                self.assertLessEqual(fit["scratch_needed"], fit.get("scratch_retail", fit.get("scratch")))
            self.assertEqual(sum(fit["stored_size"] + 0x20 for fit in fits), p["span_size"])
            self.assertEqual(p["outer_id"], f"0x{mo.name_id('gamedata.iff'):08x}")
            self.assertNotIn(p["applied_sha256"], p["superseded_sha256"])
        scene = [p for p in pins["parts"] if p["kind"] == "SCNE"][0]
        self.assertEqual((scene["chunk_index"], scene["span_size"]), (109, 0x20 + 166416))
        # an image built by the version before stays a valid source
        self.assertEqual({p["part"] for p in pins["parts"] if p["superseded_sha256"]},
                         {"scene:referee", "tset:rhat", "row:faces_numbers"})
        row = [p for p in pins["parts"] if p["kind"] == "ROW"][0]
        self.assertEqual([p["name"] for p in row["pieces"]], list(mo.REGION))
        self.assertTrue(all(p["stored"] % 16 == 0 for p in row["pieces"]))
        self.assertGreaterEqual(min(p["palette_max"] for p in row["pieces"]), 96)

    def test_the_whole_crew_costs_little_memory(self):
        """The decoded sizes the loader allocates: the finer body is paid for by the smaller number pictures."""
        grown = {p["part"]: p["decoded_bytes"][1] - p["decoded_bytes"][0] for p in mo.pins()["parts"]}
        self.assertLessEqual(sum(grown.values()), 84 * 1024)          # 82,752 bytes since the shoes have soles
        self.assertTrue(all(v <= 0 for k, v in grown.items() if k != "scene:referee"), grown)

    def test_the_model_is_whole_numbers_within_the_engine_limits(self):
        document, arrays = om.unpack_model(mo.model_document())
        self.assertEqual(set(document["shapes"]), set(om.SHAPES))
        total = sum(document["source_vertices"].values())
        for name, row in document["shapes"].items():
            count = len(arrays[name + ".source"])
            self.assertLess(int(arrays[name + ".source"].max()), total)
            for lane in ("move", "turn", "uv", "slot"):
                self.assertEqual(len(arrays[f"{name}.{lane}"]), count, f"{name}.{lane}")
            used = set()
            for index, part in enumerate(row["parts"]):
                self.assertLessEqual(len(part["bones"]), 56)
                self.assertLess(max(part["bones"]), 25 + len(row["mixes"]))
                strip = arrays[f"{name}.strip{index}"]
                self.assertLess(int(strip.max()), count)
                self.assertLess(int(arrays[name + ".slot"][strip].max()), len(part["bones"]))
                used |= set(strip.tolist())
            self.assertEqual(used, set(range(count)), name)
            for mix in row["mixes"]:
                self.assertEqual(sum(w for _j, w in mix), 1000)
                self.assertTrue(all(0 <= j < 25 and w > 0 for j, w in mix))
        self.assertLess(len(arrays["ref_low.source"]) * 5, len(arrays["ref_high.source"]))

    def test_the_crew_is_a_real_one(self):
        crew = json.loads((mo.DATA_DIR / "crew.json").read_text(encoding="utf-8"))
        self.assertEqual(set(crew["officials"]), set(mo.NUMBERS))
        self.assertEqual({k: v["letters"] for k, v in crew["officials"].items()},
                         {"ref_R": "R", "ref_U": "U", "ref_HL": "DJ", "ref_LJ": "LJ", "ref_FJ": "FJ", "ref_SJ": "SJ", "ref_BJ": "BJ"})
        self.assertTrue(all(v["name"] and 0 < v["number"] < 200 for v in crew["officials"].values()))
        self.assertTrue(crew["source"].startswith("https://"))
        # seven men, seven faces, each the man whose number he wears
        self.assertEqual(set(crew["faces"]), set(mo.FACES))
        for face, who in crew["faces"].items():
            number = "ref_R" if face == "rface_00" else "r" + face
            self.assertEqual(crew["officials"][number]["name"], who)
        self.assertEqual(len(set(crew["faces"].values())), 7)
        self.assertEqual(len({mo.pins()["art"][f"faces/{n}"] for n in mo.FACES}), 7)

    def test_the_shipped_art_matches_its_pins_and_sizes(self):
        self.assertTrue(mo.available())
        from PIL import Image
        for name, digest in mo.pins()["art"].items():
            path = mo.art_path(name)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
            with Image.open(path) as image:
                self.assertEqual(image.size, mo.ART_SIZES[name], name)

    def test_only_authored_textures_ship(self):
        shipped = {p.relative_to(mo.DATA_DIR).as_posix() for p in mo.DATA_DIR.rglob("*") if p.is_file()}
        self.assertEqual(shipped, {"pins.json", "README.md", "crew.json", "model.json"} | {f"{name}.png" for name in mo.ART})

    def test_the_number_textures_hold_the_digits_left_and_the_letters_right(self):
        for name in mo.NUMBERS:
            rgba = _rgba(f"numbers/{name}")
            ink = rgba[..., 3] > 128
            self.assertGreater(int(ink[:, :64].sum()), 150, name)
            self.assertGreater(int(ink[:, 72:].sum()), 60, name)
            self.assertLess(int(rgba[ink][:, :3].max()), 60, name)            # black letters and numbers
            self.assertLess(int(rgba[rgba[..., 3] == 0][:, :3].max()), 60)    # clear texels carry no light fringe

    def test_the_caps_share_one_structure(self):
        white, black = _rgba("hat_white"), _rgba("hat_black")
        self.assertEqual(white.shape, black.shape)
        # one shared index image (at most 256 colour pairs) draws both caps close to the authored pictures
        import numpy as np
        index, pal_white, pal_black = mo.joint_quantize([white.astype(np.uint8).tobytes()], [black.astype(np.uint8).tobytes()])
        at = np.frombuffer(index[0], np.uint8).reshape(64, 64)
        for picture, palette in ((white, pal_white), (black, pal_black)):
            self.assertLess(float(np.abs(palette[at] - picture)[..., :3].mean()), 3.0)
        self.assertGreater(float(np.median(white[..., :3])), 200)            # a white cap
        self.assertLess(float(np.median(black[..., :3])), 60)                # a black cap with light piping
        self.assertGreater(int(black[..., :3].min(-1).max()), 180)

    def test_joint_quantize_keeps_identical_structure(self):
        import numpy as np
        a = np.zeros((8, 8, 4), np.uint8)
        a[...] = (240, 240, 238, 255)
        b = np.zeros((8, 8, 4), np.uint8)
        b[...] = (22, 22, 24, 255)
        a[2:4, :] = (224, 224, 222, 255)
        b[2:4, :] = (230, 230, 228, 255)
        idx, pa, pb = mo.joint_quantize([a.tobytes()], [b.tobytes()])
        index = np.frombuffer(idx[0], np.uint8).reshape(8, 8)
        self.assertEqual(len(pa), 2)
        self.assertTrue((pa[index] == a).all() and (pb[index] == b).all())

    def test_malformed_pins_are_refused(self):
        with self.assertRaises(mo.ModernOfficialsError):
            mo._check_pins({"schema": "other"})
        good = json.loads(mo.PINS_PATH.read_text(encoding="utf-8"))
        with self.assertRaises(mo.ModernOfficialsError):
            mo._check_pins(dict(good, parts=good["parts"][1:]))
        with self.assertRaises(mo.ModernOfficialsError):
            mo._check_pins(dict(good, archive="other.iff"))
        with self.assertRaises(mo.ModernOfficialsError):
            mo._check_pins(dict(good, hands={}))
        broken = json.loads(json.dumps(good))
        [p for p in broken["parts"] if p["kind"] == "ROW"][0]["pieces"][0]["stored"] += 16
        with self.assertRaises(mo.ModernOfficialsError):
            mo._check_pins(broken)
        with self.assertRaises(om.OfficialsModelError):
            om.unpack_model({"schema": "other"})


class OwnFaces(unittest.TestCase):
    """The one code change: each man's face by his own name instead of the draw of lots."""

    def test_the_code_is_what_the_listing_says(self):
        self.assertEqual((of.START, of.START + of.SIZE, len(of.PATCHED)), (0x96883, 0x96900, of.SIZE))
        code = of.CODE
        calls = {}
        for at, target in ((0, 0x48B90), (0x19, 0x449E0), (0x2C, 0x96510), (0x4B, 0x96510)):
            self.assertEqual(code[at], 0xE8)
            calls[at] = of.START + at + 5 + struct.unpack_from("<i", code, at + 1)[0]
            self.assertEqual(calls[at], target)
        self.assertEqual(code[-2], 0xEB)
        self.assertEqual(of.START + len(code) + code[-1], 0x96900)
        self.assertEqual(code[5:7], b"\xdd\xd8")                                       # the drawn number is dropped
        self.assertEqual(code[7:17], bytes.fromhex("8b14bd4cff4e0083c202"))            # name[slot], first letter skipped
        self.assertIn(bytes([0x6A, of.DARK_HANDS, 0x58, 0x0F, 0xA3, 0xF8]), code)      # the hands' mask, by slot
        self.assertEqual(set(of.PATCHED[len(code):]), {0x90})

    def test_the_mask_names_the_two_dark_skinned_men(self):
        slots = ("ref_R", "ref_HL", "ref_LJ", "ref_FJ", "ref_U", "ref_BJ", "ref_SJ")
        dark = {n for i, n in enumerate(slots) if of.DARK_HANDS >> i & 1}
        import numpy as np
        tone = {}
        for face in mo.FACES:
            rgba = _rgba(f"faces/{face}")
            tone["ref_R" if face == "rface_00" else "r" + face] = float(np.median(rgba[:, rgba.shape[1] * 7 // 8:, :3]))
        self.assertLess(max(tone[n] for n in dark), min(v for n, v in tone.items() if n not in dark))

    def test_the_reservation_generator_knows_the_loader_change(self):
        """The generator observes the module, applies it to the union and names its owner; the shipped file holds the range."""
        import inspect
        from mod_editor.core import nfl2k5_cave_manifest as cave
        source = inspect.getsource(cave.build_manifest)
        self.assertIn("final, _ = officials_faces.apply(final)", source)
        self.assertIn("officials_faces.OWNER", source)
        observed = next(line for line in source.splitlines() if "modules.update(" in line and "number_kerning" in line)
        self.assertIn(" officials_faces,", observed)
        spans = json.loads((ROOT / "data/nfl2k5_cave_reservations.json").read_text(encoding="utf-8"))["spans"]
        declared = of.reservations()[0]
        self.assertIn({k: declared[k] for k in ("start", "end", "size", "owner", "basis")}, spans)

    def test_a_foreign_program_is_refused(self):
        self.assertEqual(of.status(b""), "foreign")
        with self.assertRaises(of.OfficialsFacesError):
            of.apply(bytes(4096))

    def test_the_face_set_points_at_its_own_names_and_descriptors(self):
        records = {n: struct.pack("<8I", 0, 0x100 * i, 0x100 * i + 0x80, 0x06750B29, 0, 0x80000000, 0x1FFFF, 0)
                   for i, n in enumerate(list(mo.FACES[1:]) + [mo.FACE_SET])}
        head = mo.face_set_head(records)
        self.assertEqual(len(head) % 128, 0)
        refs = mo.tset_refs(head)
        self.assertEqual([r["name"] for r in refs], list(records))
        self.assertEqual([r["pixel_offset"] for r in refs], [0x100 * i for i in range(len(records))])
        self.assertEqual({(r["width"], r["height"], r["mip_levels"], r["format_code"]) for r in refs}, {(128, 64, 5, 11)})
        for i in range(len(records)):
            field = 0x18 + i * 0x24 + 0x14
            self.assertEqual(field + struct.unpack_from("<i", head, field)[0] - 1, 0)


class BuildWiring(unittest.TestCase):
    def test_plan_presets_availability_and_settings(self):
        plan = mod_build.BuildPlan("s", "t")
        self.assertIs(plan.modern_officials, False)
        self.assertIn("modern_officials", plan.to_recipe())
        for name, values in mod_build.PRESETS.items():
            with self.subTest(preset=name):
                self.assertIs(values["modern_officials"], name != "softdrink_basic")   # b81: Advanced has them too
                small = mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=64), name)
                self.assertIs(small.modern_officials, False)   # 81 KB: 128 MB builds only
        self.assertTrue(mod_build.availability()["modern_officials"])
        self.assertIn("modern_officials", build_settings.FEATURE_KEYS)
        saved = build_settings.build_settings({"modern_officials": True})
        self.assertIs(build_settings.to_plan(saved, "s", "t").modern_officials, True)
        self.assertEqual((mo.DEFAULT_ENABLED, mo.CAVES, mo.REQUESTS, mo.RUNTIME_GLOBALS, mo.LABEL),
                         (False, (), (), (), "EXPERIMENTAL / UNWITNESSED"))

    def test_refusals_before_any_copy(self):
        from nfl2k5_throw_tuning_test import _build_synthetic_xbe
        with tempfile.TemporaryDirectory(prefix="officials-plan-") as raw:
            root = Path(raw)
            xbe = root / "default.xbe"
            xbe.write_bytes(_build_synthetic_xbe())
            with self.assertRaisesRegex(ValueError, "needs? a disc image"):
                mod_build.build(mod_build.BuildPlan(str(xbe), str(root / "out.xbe"), modern_officials=True))
            with self.assertRaisesRegex(ValueError, "must be Off or On"):
                mod_build.build(mod_build.BuildPlan(str(xbe), str(root / "out2.xbe"), modern_officials=1))
            self.assertEqual(mod_build.inspect(xbe)["modern_officials"], "needs_image")
            self.assertFalse((root / "out.xbe").exists())

    def test_the_build_step_and_panel_name_the_option(self):
        source = (ROOT / "mod_editor/core/mod_build.py").read_text(encoding="utf-8")
        for needle in ("officials.apply_to_image(target, progress=progress)", '"step": "modern_officials"',
                       "officials.image_status(source)"):
            self.assertIn(needle, source)
        self.assertLess(source.index('"step": "modern_fans"'), source.index('"step": "modern_officials"'))
        panel = (ROOT / "mod_editor/gui/build_panel_qt.py").read_text(encoding="utf-8")
        for needle in ('"modern_officials": self.modern_officials_check',
                       "modern_officials=self._modern_officials_changed()", "def _modern_officials_changed(self)"):
            self.assertIn(needle, panel)


@unittest.skipUnless(HAVE_RETAIL, "retail USA image not present (NFL2K5_RETAIL_XISO)")
class RetailCompile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with mo._outer_image()(RETAIL) as archive:
            _entry, cls.raw = mo._archive_bytes(archive)
            cls.source = mo.source_span(archive)
        cls.spans = {}
        for row in mo.pins()["parts"]:
            chunk = mo._find_chunk(cls.raw, row)
            cls.spans[row["part"]] = (row, chunk, cls.raw[chunk.offset:chunk.offset + row["span_size"]])

    def test_retail_image_reads_retail(self):
        self.assertEqual(mo.image_status(RETAIL), "retail")
        self.assertEqual(mo.resource_states(RETAIL)[mo.CODE_PART], "retail")

    def test_every_part_compiles_to_its_pin_in_its_stored_span(self):
        tx, _fill = mo._tools()
        self.assertEqual(mo.sha(self.source), mo.pins()["source"]["sha256"])
        for part, (row, _chunk, span) in self.spans.items():
            with self.subTest(part=part):
                self.assertEqual(mo.sha(span), row["retail_sha256"])
                after, _detail = mo.compile_part(row, span, self.source)
                self.assertEqual(mo.sha(after), row["applied_sha256"])
                self.assertEqual((len(after), after[:4]), (len(span), span[:4]))
                chunks = tx.parse_chunks(after, allow_trailing=True)
                self.assertEqual(sum(c.system_bytes + c.video_bytes for c in chunks), row["decoded_bytes"][1])
                if part in ("tset:rhat", "tset:rhand"):
                    self.assertEqual(after[:0x20], span[:0x20])

    def test_the_row_holds_every_name_the_game_asks_for(self):
        row, _chunk, span = self.spans["row:faces_numbers"]
        after, _detail = mo.compile_part(row, span, self.source)
        tx, _fill = mo._tools()
        names = {}
        for c in tx.parse_chunks(after, allow_trailing=True):
            decoded, _i = tx.decode_chunk(after, c)
            if c.kind == "TSET":
                names.update({r["name"]: (r["width"], r["height"]) for r in mo.tset_refs(decoded)})
            else:
                t = tx.parse_texture(decoded, c)
                names[t.name] = (t.width, t.height)
        self.assertEqual(set(names), set(mo.NUMBERS) | set(mo.FACES) | {"rface_02"})
        self.assertEqual({n for n, size in names.items() if size == (256, 128)}, {"rface_00"})

    def test_the_loader_change_on_the_real_program(self):
        _at, xbe = mo._read_xbe(RETAIL)
        self.assertEqual(of.status(xbe), "retail")
        patched, receipt = of.apply(xbe)
        self.assertEqual((of.status(patched), len(patched)), ("applied", len(xbe)))
        changed = [i for i, (a, b) in enumerate(zip(xbe, patched)) if a != b]
        self.assertEqual(len(changed), receipt["changed_bytes"])
        site = receipt["edits"][0]
        at = int(site["file_offset"], 16)
        self.assertLessEqual(sum(1 for i in changed if not at <= i < at + of.SIZE), 20)       # only the section digest
        self.assertEqual(of.apply(patched)[1]["changed_bytes"], 0)
        broken = bytearray(xbe)
        broken[at] ^= 1
        with self.assertRaises(of.OfficialsFacesError):
            of.apply(bytes(broken))

    def test_the_reservation_generator_records_the_loader_change(self):
        """A regenerated data/nfl2k5_cave_reservations.json must keep the range without anyone entering it by hand."""
        from mod_editor.core.nfl2k5_cave_manifest import Recorder
        _at, xbe = mo._read_xbe(RETAIL)
        recorder = Recorder(xbe)
        patched, _receipt = recorder.wrapper(of, "apply")(xbe)
        recorder.finish(patched)                                      # refuses any changed byte without an owner
        mine = [s for s in recorder.spans if s["owner"] == of.OWNER]
        declared = of.reservations(patched)[0]
        self.assertIn({k: declared[k] for k in ("start", "end", "size", "owner", "basis")}, mine)
        self.assertTrue(any(s["basis"] == "observed byte diff" for s in mine))

    def test_a_changed_coach_model_is_refused(self):
        _row, _chunk, span = self.spans["scene:referee"]
        with self.assertRaises(mo.ModernOfficialsError):
            mo.compile_scene(span, span)       # the referee is not the coach

    def test_the_scene_keeps_the_skeleton_the_materials_and_the_hands(self):
        """The animations drive the same joints, and the run-time pictures bind to the same material names."""
        import numpy as np
        row, _chunk, span = self.spans["scene:referee"]
        after, _detail = mo.compile_part(row, span, self.source)
        (c0, d0), (c1, d1) = mo._decode(span), mo._decode(after)
        old, _b0 = om.parse_skinned(d0, c0.system_bytes)
        new, blends = om.parse_skinned(d1, c1.system_bytes)
        self.assertEqual([m.name for m in old.materials], [m.name for m in new.materials])
        for name in om.SHAPES:
            a, b = old.shape(name), new.shape(name)
            # +0x60 is the relative pointer to the joint's name, which moves with the scene's size
            joints = [[(t.bone, bytes(t.record[:0x60]), bytes(t.record[0x64:])) for t in x.transforms] for x in (a, b)]
            self.assertEqual(*joints)
            self.assertEqual(len(a.transforms), 25)
            self.assertLessEqual({new.materials[s.material].name for s in b.submeshes}, {old.materials[s.material].name for s in a.submeshes})
            for rec in blends[name]:
                kind = struct.unpack_from("<I", rec)[0]
                self.assertIn(kind, (2, 3))
                self.assertAlmostEqual(sum(struct.unpack_from("<f", rec, 8 + 8 * k)[0] for k in range(kind)), 1.0, places=5)
            # every hand vertex stands where the retail referee's stands
            def cloud(scene, shape):
                q, scale, offset, _n = om.shape_lanes(shape)
                world = q * scale / 32767.0 + np.array(offset)
                from mod_editor.core import nfl2k5_scne_builder as sb
                ids = set()
                for sub in shape.submeshes:
                    if scene.materials[sub.material].name == "hand":
                        ids |= {i for _mode, strip in sb.decode_words(sub.words) for i in strip}
                return world[sorted(ids)]
            before, now = cloud(old, a), cloud(new, b)
            far = max(float(np.sqrt(((before - p) ** 2).sum(1)).min()) for p in now)
            self.assertLess(far, 0.02, name)

    def test_the_game_has_room_for_every_joint_matrix(self):
        """The first real run died here: room for one matrix per node, 25 written, the joint table overwritten."""
        from mod_editor.core import nfl2k5_scne_builder as sb
        row, _chunk, span = self.spans["scene:referee"]
        chunk, retail = mo._decode(span)
        sb.require_joint_room(retail, chunk.system_bytes)                                # the disc's own file has it
        after, _detail = mo.compile_part(row, span, self.source)
        new, decoded = mo._decode(after)
        rooms = sb.node_rooms(decoded, new.system_bytes)
        self.assertEqual([r["joints"] for r in rooms], [25, 25])
        for r in rooms:
            self.assertGreaterEqual(r["room"], 25 * 64)
            self.assertEqual(decoded[r["start"]:r["start"] + 25 * 64], om.IDENTITY * 25)
        scene, blends = om.parse_skinned(retail, chunk.system_bytes)
        with self.assertRaisesRegex(sb.ScneBuildError, "25 joints and room for"):     # the shared builder stops
            sb.serialize(scene)
        with mock.patch.object(om, "_room_for_matrices", lambda head: None):             # the layout that crashed
            with self.assertRaisesRegex(sb.ScneBuildError, "crash"):
                om.serialize_skinned(scene, blends)

    def test_every_part_has_its_own_bone_list_number(self):
        """The first game that loaded drew the distant officials as spikes: all their parts carried number 1."""
        row, _chunk, span = self.spans["scene:referee"]
        after, _detail = mo.compile_part(row, span, self.source)
        chunk, decoded = mo._decode(after)
        scene, blends = om.parse_skinned(decoded, chunk.system_bytes)
        for shape in scene.shapes:
            numbers = [struct.unpack_from("<H", s.record, 2)[0] for s in shape.submeshes]
            self.assertEqual(len(set(numbers)), len(numbers), shape.name)
        low = scene.shape("ref_low")
        self.assertGreater(len(low.transforms) + len(blends["ref_low"]), om.WHOLE_LIST)
        for sub in low.submeshes[1:]:
            struct.pack_into("<H", sub.record, 2, 1)                                     # the file that drew the spikes
        with self.assertRaisesRegex(om.OfficialsModelError, "bone list number 1"):
            om.serialize_skinned(scene, blends)

    def test_the_shoes_and_trouser_legs_are_closed_from_below(self):
        """The coach's shoes have no sole; the game draws no back faces, so a lifted foot was a hole (seen 2026-12-22)."""
        import numpy as np
        row, _chunk, span = self.spans["scene:referee"]
        after, _detail = mo.compile_part(row, span, self.source)
        chunk, decoded = mo._decode(after)
        scene, _blends = om.parse_skinned(decoded, chunk.system_bytes)
        _document, arrays = om.unpack_model(json.loads(mo.MODEL_PATH.read_text(encoding="utf-8")))
        for name in om.SHAPES:
            q, scale, offset, _words = om.shape_lanes(scene.shape(name))
            points = q * scale / 32767.0 + np.array(offset)
            strips = [arrays[k].astype(int) for k in sorted(arrays) if k.startswith(name + ".strip")]
            tris = np.concatenate([np.stack([s[:-2], s[1:-1], s[2:]], 1) for s in strips])
            corner = points[tris]
            face = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
            flat = np.abs(face[:, 1]) > 0.98 * np.maximum(np.linalg.norm(face, axis=1), 1e-9)
            ground = points[:, 1].min()
            sole = flat & (np.linalg.norm(face, axis=1) > 1e-6) & (corner[:, :, 1].max(1) < ground + 0.5)
            for side in (-1, 1):
                foot = sole & (corner[:, :, 0].mean(1) * side > 0)
                area = np.abs(face[foot][:, 1]).sum() / 2
                self.assertGreater(area, 200, (name, side))                                  # about 11 by 35 units

    def test_the_editor_reads_the_new_body_back(self):
        from mod_editor.core import nfl2k5_models as models
        row, chunk, span = self.spans["scene:referee"]
        after, _detail = mo.compile_part(row, span, self.source)
        key = models.model_key(346, chunk.index)
        with tempfile.TemporaryDirectory(prefix="officials-gltf-") as raw:
            out = Path(raw) / "referee.gltf"
            models.export_model(models.ModelSpanSource({key: after}), key, out)
            document = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual({m["name"] for m in document["meshes"]}, set(om.SHAPES))
            names = {document["materials"][p["material"]]["name"] for m in document["meshes"] for p in m["primitives"]}
            self.assertEqual(names, {"face", "shirt", "pants", "numbers", "hand", "hat"})


if __name__ == "__main__":
    unittest.main()
