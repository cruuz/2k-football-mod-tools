"""b81: the painted colour edges of Arizona's and Indianapolis's 20 yard lines and Minnesota's 25s."""
from __future__ import annotations

import os
import struct
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from mod_editor.core import nfl2k5_field_line_stripes as stripes
from mod_editor.core import nfl2k5_modern_metlife as mm
from mod_editor.core import nfl2k5_playoff_field_art as pfa
from mod_editor.core import nfl2k5_scne_builder as sb
from mod_editor.core import nfl2k5_super_bowl_hosts as hosts
from tests.mod_editor.test_b81_field_art import _retail


class Picture(unittest.TestCase):
    def test_four_inches_each_with_a_clear_margin_in_the_paint_s_colour(self):
        art = stripes.picture((1, 2, 3), (4, 5, 6))
        inches = 2 * stripes.HALF_SPAN_CM / stripes.INCH_CM / stripes.TEXELS
        self.assertEqual(4 / inches, 8)
        row = art[0]
        self.assertEqual([tuple(row[i, :3]) for i in (0, 11, 12, 19, 20, 31)],
                         [(1, 2, 3), (1, 2, 3), stripes.WHITE, stripes.WHITE, (4, 5, 6), (4, 5, 6)])
        self.assertEqual(np.flatnonzero(row[:, 3]).tolist(), list(range(4, 28)))

    def test_the_goal_side_s_colour_faces_the_goal_at_both_ends(self):
        for prefix, rule in stripes.LINES.items():
            lines = [q for q in stripes.quads(rule) if q[4] != q[5]]
            self.assertEqual(len(lines), 2, prefix)
            for _x0, _x1, z_goal, z_mid, u0, u1 in lines:
                self.assertEqual((u0, u1), (0.0, 1.0))
                self.assertGreater(abs(z_goal), abs(z_mid))
                self.assertAlmostEqual(abs(z_goal + z_mid) / 2, (50 - rule["yard"]) * 91.44)


class Fields(unittest.TestCase):
    def setUp(self):
        if _retail() is None:
            self.skipTest("the original disc is not set")

    def _bundle(self, name):
        with mm._outer_image()(_retail()) as archive:
            entry = next(e for e in archive.entries if e.name_id == mm.name_id(name))
            return archive.read(entry.virtual_offset, entry.size)

    def _scene(self, data):
        rec, decoded = mm._scene(data, mm.bundle_scenes(data)["field"])
        return sb.parse(bytes(decoded), int(rec["system_bytes"]), secondary=True)

    def test_other_homes_are_left_alone(self):
        self.assertEqual(stripes.apply_bundle(b"anything", "s01"), (b"anything", None))

    def test_stripes_are_the_turf_s_last_quads_and_nothing_else_changes(self):
        for prefix, rule in stripes.LINES.items():
            with self.subTest(prefix=prefix):
                data = self._bundle(prefix + "dd.iff")
                after, receipt = stripes.apply_bundle(data, prefix)
                self.assertEqual((len(after), receipt["state"]), (len(data), "applied"))
                self.assertEqual(stripes.apply_bundle(after, prefix)[0], after)
                old, new = self._scene(data), self._scene(after)
                self.assertEqual([(t.pixels, t.palette) for t in new.textures[:-1]],
                                 [(t.pixels, t.palette) for t in old.textures])
                self.assertEqual([m.name for m in new.materials], [m.name for m in old.materials] + [stripes.MATERIAL])
                a, b = old.shape(stripes.TURF_SHAPE), new.shape(stripes.TURF_SHAPE)
                self.assertEqual(new.materials[b.submeshes[-1].material].name, stripes.MATERIAL)
                self.assertEqual([s.words for s in b.submeshes[:-1]], [s.words for s in a.submeshes])
                for k in (0, 1):
                    self.assertTrue(b.streams[k].startswith(a.streams[k]))
                added = np.frombuffer(b.streams[0][len(a.streams[0]):], "<f4").reshape(-1, 3)
                self.assertEqual(len(added), 4 * len(stripes.quads(rule)))
                self.assertLessEqual(np.abs(added[:, 0]).max(), 2418.1)
                su, sv, ou, ov = struct.unpack_from("<4f", b.record, 0x30)
                looks = np.frombuffer(b.streams[1][len(a.streams[1]):], "<i2").reshape(-1, 5)[:, 2:4] / 32767 * (su, sv) + (ou, ov)
                np.testing.assert_allclose([looks.min(0), looks.max(0)], [[0, 0], [1, 1]], atol=0.001)   # it does not repeat
                faces = [f for f in sb.decode_words(b.submeshes[-1].words)]
                for mode, idx in faces:
                    p = [np.array(struct.unpack_from("<3f", b.streams[0], 12 * i)) for i in idx[:3]]
                    self.assertGreater(np.cross(p[1] - p[0], p[2] - p[0])[1], 0)

    def test_the_marks_step_brings_them(self):
        data = self._bundle("s11dd.iff")
        after, receipt = pfa.apply_bundle(data, prefix="s11")
        self.assertEqual(receipt["line_stripes"]["state"], "applied")
        self.assertIn(stripes.MATERIAL, [m.name for m in self._scene(after).materials])

    def test_the_2004_lines_go_and_nothing_else(self):
        data = self._bundle("s22dd.iff")
        rec, decoded = mm._scene(data, mm.bundle_scenes(data)["field"])
        self.assertEqual([abs(y) for y, _c in stripes.lines_2004(decoded)], [30.11, 29.89, 29.89, 30.11, 0.11, 0.11])
        cleared = bytearray(decoded)
        self.assertEqual(stripes.clear_2004_lines(cleared), 6)
        self.assertEqual(stripes.lines_2004(cleared), [])
        self.assertEqual(sum(a != b for a, b in zip(decoded, cleared)), 1)      # the count, 6 to 0
        self.assertEqual(stripes.clear_2004_lines(cleared), 0)
        after, receipt = pfa.apply_bundle(data, prefix="s22")
        self.assertEqual(receipt["lines_2004_removed"], 6)
        self.assertEqual(stripes.lines_2004(mm._scene(after, mm.bundle_scenes(after)["field"])[1]), [])

    def test_the_named_homes_are_the_ones_with_2004_lines(self):
        found = {v for v in pfa.VENUES if _field_lines(self._bundle(v + "dd.iff"))[0]}
        self.assertEqual(_field_lines(self._bundle("s14nd.iff"))[0], 6)      # Miami: by day none, dusk and night six
        found.add("s14")
        self.assertEqual(found, set(stripes.HOMES_WITH_2004_LINES))


def _field_lines(data):
    """(strips drawn by the program, whether the painted lines are there)"""
    rec, decoded = mm._scene(data, mm.bundle_scenes(data)["field"])
    return len(stripes.lines_2004(decoded)), any(m["name"] == stripes.MATERIAL for m in rec["materials"])


def _finished(job):
    disc, name = job
    with mm._outer_image()(disc) as archive:
        entry = next((e for e in archive.entries if e.name_id == mm.name_id(name)), None)
        return name, None if entry is None else _field_lines(archive.read(entry.virtual_offset, entry.size))


@unittest.skipUnless(os.environ.get("NFL2K5_B81_REVIEWED_TEST_DISC"), "needs the finished disc")
class FinishedDisc(unittest.TestCase):
    """All 32 homes in every time of day and weather, and the later Super Bowls' copies."""

    def test_coloured_yard_lines_only_in_arizona_indianapolis_and_minnesota(self):
        disc = os.environ["NFL2K5_B81_REVIEWED_TEST_DISC"]
        homes = [f"{v}{t}{w}.iff" for v in pfa.VENUES for t in "dan" for w in "drs"]
        copies = [f"{h['code']}{t}{w}.iff" for h in hosts.HOSTS for t in "dan" for w in "drs"]
        with ProcessPoolExecutor(4) as pool:
            seen = dict(pool.map(_finished, [(disc, n) for n in homes + copies], chunksize=4))
        self.assertEqual([n for n in homes if seen[n] is None], [])
        old = sorted(n for n, r in seen.items() if r and r[0])
        self.assertEqual(old, [], "the 2004 lines are still in these files")
        painted = {n[:3] for n in homes if seen[n][1]}
        self.assertEqual(painted, set(stripes.LINES))
        self.assertEqual([n for n in homes if n[:3] in stripes.LINES and not seen[n][1]], [])


if __name__ == "__main__":
    unittest.main()
