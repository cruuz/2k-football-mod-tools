"""The people beside the field stand free of every stadium's walls, and the hung cloths hang in front of them.

Built from the user's own disc (NFL2K5_RETAIL_XISO), the dry file of each time of day; dry, rain and snow share the places."""
import copy
import importlib
import importlib.util
import os
import struct
import unittest
from functools import lru_cache
from pathlib import Path
from unittest import mock

import numpy as np

from mod_editor.core import nfl2k5_board_kit as kit
from mod_editor.core import nfl2k5_scne_builder as sb
from mod_editor.core import nfl2k5_stadium_places as places

ROOT = Path(__file__).resolve().parents[2]
RETAIL = os.environ.get("NFL2K5_RETAIL_XISO", "")
_spec = importlib.util.spec_from_file_location("nfl2k5_stadium_places_tool", ROOT / "tools" / "nfl2k5_stadium_places.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)



def marks_ready():
    """the rebuilt stadiums draw official marks: they build only with the pack this tree names"""
    from mod_editor.core import nfl2k5_official_marks as marks
    try:
        return all(marks.asset_path(name) for name in marks.ASSETS)
    except ValueError:
        return False


MODELS = {"s00": "state_farm", "s01": "mercedes_benz", "s03": "highmark", "s07": "att", "s10": "lambeau", "s11": "lucas_oil",
          "s12": "everbank", "s14": "hard_rock", "s15": "usbank", "s16": "gillette", "s18": "metlife", "s19": "metlife",
          "s20": "allegiant", "s23": "sofi", "s24": "sofi", "s25": "levis"}
BORDER_X, BORDER_Z = 26.3, 56.8                          # the outer edge of the white border


class TableTests(unittest.TestCase):
    def test_nobody_is_put_on_the_border_the_goal_or_in_the_air(self):
        for venue, row in places.table().items():
            for name, p in row.get("people", {}).items():
                x, y, z = p["now"]
                self.assertTrue(abs(x) > BORDER_X + 1 or abs(z) > BORDER_Z + 0.5, (venue, name))
                self.assertFalse(abs(x) < 4.4 and abs(z) > 54, (venue, name))
                self.assertEqual(y, 0.0, (venue, name))

    def test_a_stadium_without_a_row_is_not_touched(self):
        scene = mock.Mock(markers=[])
        self.assertNotIn("s13d", places.table())          # Kansas City's people stay; its box got its edge back
        self.assertEqual(places.place(scene, "s13dd.iff"), dict(people=0, cloths=0))
        scene.shape.assert_not_called()

    def test_a_marker_that_is_elsewhere_stops_the_build(self):
        rec = bytearray(0x40)
        scene = mock.Mock(markers=[sb.Marker(rec, name, None) for name in places.table()["s24d"]["people"]])
        with self.assertRaises(sb.ScneBuildError):
            places.place(scene, "s24dd.iff")
        self.assertEqual(bytes(rec), bytes(0x40))


@unittest.skipUnless(RETAIL and Path(RETAIL).is_file(), "needs NFL2K5_RETAIL_XISO")
class EveryStadiumTests(unittest.TestCase):
    @staticmethod
    @lru_cache(maxsize=3)
    def bundle(row):
        """the original's dry file of one stadium and time of day (``s12n``)"""
        from mod_editor.core import nfl2k5_modern_metlife as ml
        with ml._outer_image()(RETAIL) as archive:
            e = next(x for x in archive.entries if x.index == tool.entries()[f"{row}d.iff"]["outer"])
            return archive.read(e.virtual_offset, e.size)

    def scene(self, row):
        name, data = f"{row}d.iff", self.bundle(row)
        if row[:3] not in MODELS:
            return kit.build_scene(data, name)[0]
        m = importlib.import_module(f"mod_editor.core.nfl2k5_{MODELS[row[:3]]}_model")
        extra = {} if row[:3] in ("s18", "s19") else dict(dry_bundle=data)
        return m.build_scene(data, name, m.build(venue=row[:3]), **extra)

    def check(self, row, scene):
        original = tool.stadium_scene(self.bundle(row))
        new = set(tool.faults(scene)) - set(tool.faults(original))
        self.assertEqual(new, set(), f"{row}: people in or behind a wall that stand free on the original disc")
        # what hung in a wall in 2004 already may stay as it is, but no deeper
        old = {} if places.table().get(row, {}).get("cloths") else tool.cloth_faults(original)
        cloths = {k: v for k, v in tool.cloth_faults(scene).items() if v > old.get(k, 0)}
        self.assertEqual(cloths, {}, f"{row}: cloths in a wall")

    def test_kit_stadiums(self):
        for venue in sorted(set(kit.venues()) - set(MODELS)):
            with self.subTest(venue=venue):
                self.check(venue + "d", self.scene(venue + "d"))

    @unittest.skipUnless(marks_ready(), "needs this tree's official marks pack (NFL2K5_MARKS_PACK)")
    def test_rebuilt_stadiums_and_only_the_places_change(self):
        for row in (venue + time for venue in MODELS for time in "dan"):
            with self.subTest(row=row):
                with mock.patch.object(places, "place", lambda *a: None):
                    without = self.scene(row)
                scene = copy.deepcopy(without)
                done = places.place(scene, f"{row}d.iff")
                self.assertEqual(done["people"], len(places.table().get(row, {}).get("people", {})))
                self.check(row, scene)
                self.only_places(row, without, scene)
                self.room_round_everybody(row, scene)

    def only_places(self, venue, a, b):
        """both scenes byte for byte: only x, y, z of the named markers and the points of the named cloths differ"""
        row = places.table().get(venue, {})
        old, new = sb.serialize(a), sb.serialize(b)
        self.assertEqual(old[1:], new[1:])
        self.assertEqual(len(old[0]), len(new[0]))
        moved = 0
        for x, y in zip(a.markers, b.markers):
            self.assertEqual(x.name, y.name)
            if bytes(x.record) != bytes(y.record):
                self.assertIn(x.name, row["people"])
                self.assertEqual(x.record[:0x10], y.record[:0x10])
                self.assertEqual(x.record[0x1C:], y.record[0x1C:])
                moved += 1
        self.assertEqual(moved, len(row.get("people", {})))
        for x, y in zip(a.shapes, b.shapes):
            if x.name in row.get("cloths", {}):
                self.assertEqual(x.streams[1:], y.streams[1:])
                self.assertEqual([s.words for s in x.submeshes], [s.words for s in y.submeshes])
                p, q = np.array(sb.shape_positions(x)), np.array(sb.shape_positions(y))
                listed = {int(first) + k for first, cloth in row["cloths"][x.name].items() for k in range(4) if cloth["was"][k] != cloth["now"][k]}
                self.assertEqual(set(np.flatnonzero(np.any(p != q, axis=1)).tolist()), listed, (venue, x.name))
                self.assertTrue((p[:, 1] == q[:, 1]).all(), (venue, x.name))
                for first, cloth in row["cloths"][x.name].items():
                    here = q[int(first):int(first) + 4][:, [0, 2]] / 100
                    self.assertLess(np.abs(here - np.array(cloth["now"])).max(), 0.001, (venue, x.name, first))
            else:
                self.assertEqual((bytes(x.record), x.streams), (bytes(y.record), y.streams), (venue, x.name))
        if not row:
            self.assertEqual(old[0], new[0], venue)
        else:
            apart = np.flatnonzero(np.frombuffer(old[0], np.uint8) != np.frombuffer(new[0], np.uint8))
            room = 12 * moved + sum(12 * sb_shape.vertex_count + 16 for sb_shape in b.shapes if sb_shape.name in row.get("cloths", {}))
            self.assertLessEqual(len(apart), room, venue)

    def room_round_everybody(self, row, scene):
        here = tool.people(scene)
        faces, _names = tool.triangles(scene, low=0.15, high=2.2)
        for name in places.table().get(row, {}).get("people", {}):
            x, _y, z = here[name]
            near = min(np.hypot(p[0] - x, p[2] - z) for k, p in here.items() if k != name)
            self.assertGreaterEqual(near, 1.09, (row, name))
            self.assertGreaterEqual(min(tool.distance(faces, np.array([x, h, z])) for h in (.3, .7, 1.1, 1.5)), 0.44, (row, name))


@unittest.skipUnless(RETAIL and Path(RETAIL).is_file(), "needs NFL2K5_RETAIL_XISO")
@unittest.skipUnless(marks_ready(), "needs this tree's official marks pack (NFL2K5_MARKS_PACK)")
class PlayClockTests(unittest.TestCase):
    """Las Vegas (north end) and Dallas (both ends), 12/26/2026: a rail ran through the play clock"""

    def test_no_rail_stands_in_front_of_the_clocks(self):
        for row, box, ends in (("s20", "ag_tunnels", (-1,)), ("s07", "att_board", (-1, 1))):
            for time in "dan":
                scene = EveryStadiumTests.scene(EveryStadiumTests(), row + time)
                rail, digits, front = [], [], np.array(sb.shape_positions(scene.shape(box))) / 100
                for shape in scene.shapes:
                    at = np.array(sb.shape_positions(shape)) / 100
                    for part in shape.submeshes:
                        name = scene.materials[part.material].name
                        k = sorted({i for _mode, ix in sb.decode_words(part.words) for i in ix})
                        if name.endswith("_rail"):
                            rail.append(at[k])
                        elif name.startswith("digit_playclock"):
                            digits.append(at[k])
                rail, digits = np.concatenate(rail), np.concatenate(digits)
                for end in ends:
                    d = digits[digits[:, 2] * end > 0]
                    # the rail's points at the clock's height, before the first row of seats
                    r = rail[(rail[:, 2] * end > 0) & (rail[:, 1] > 2) & (rail[:, 1] < 3.5) & (np.abs(rail[:, 0]) < 18)]
                    f = front[(np.abs(np.abs(front[:, 0]) - d[:, 0].max()) < 0.4) & (front[:, 2] * end > 0) & (front[:, 1] > 1.7) & (front[:, 1] < 4.3)]
                    near = min(abs(f[:, 2]))
                    self.assertGreater(min(abs(r[:, 2])) - near, 0.05, (row + time, end, "the box ends behind the rail"))
                    self.assertGreater(near - max(abs(d[:, 2])), 0.05, (row + time, end, "the digits stand in the box"))


@unittest.skipUnless(RETAIL and Path(RETAIL).is_file(), "needs NFL2K5_RETAIL_XISO")
class KansasCityBoxTests(unittest.TestCase):
    def test_the_low_box_has_the_gold_stripe_at_its_own_edge(self):
        """chiefs.com, warm-ups before week 11 of 2026: a stripe along the box's edge, as on the wall behind"""
        from PIL import Image
        with Image.open(kit.DATA_DIR / "art" / "s13_wallcorner.png") as im:
            art = np.asarray(im.convert("RGB")).astype(int)
        scene = kit.build_scene(EveryStadiumTests.bundle("s13d"), "s13dd.iff")[0]
        seen = 0
        for s in scene.shapes:
            if s.name not in ("bk_wall_n", "bk_wall_s"):
                continue
            uv = [struct.unpack_from("<2h", s.streams[1], i * s.stride(1) + 4) for i in range(s.vertex_count)]
            top = max(v for (_u, v), p in zip(uv, sb.shape_positions(s)) if abs(p[1]) < 1) or 1
            for (_u, v), (_x, y, z) in zip(uv, sb.shape_positions(s)):
                if 122 < y < 124 and abs(abs(z) - 5920) < 5:
                    row = art[min(len(art) - 1, round(v / top * (len(art) - 1))), 4]
                    self.assertGreater(row[1], 180)       # gold, not red
                    seen += 1
        self.assertGreaterEqual(seen, 4)                  # both ends of both front faces


if __name__ == "__main__":
    unittest.main()
