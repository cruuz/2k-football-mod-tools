"""b81 stadium light: a field shadow that is bigger than the bundle's old slot takes the rest from the stadium scene."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import numpy as np  # noqa: E402

from mod_editor.core import nfl2k5_scne_builder as sb  # noqa: E402
from mod_editor.core import nfl2k5_stadium_light as sl  # noqa: E402
from mod_editor.core import nfl2k5_stadium_shadow as shadow  # noqa: E402


class ShadowSlot(unittest.TestCase):
    """A made-up bundle (no game data): stadium scene, another chunk, a small shadow, a last chunk."""

    def setUp(self):
        self.ml = sl._ml()
        self.tx = self.ml._tools()[0]
        rng = np.random.default_rng(81)
        self.scene = rng.integers(0, 4, 24000, np.uint8).tobytes()
        self.other = self.packed(b"Fldd", bytes(rng.integers(0, 9, 640, np.uint8)), 800)
        self.last = self.packed(b"Fldd", bytes(rng.integers(0, 7, 640, np.uint8)), 800)
        flat = np.zeros((256, 256), np.uint8)
        self.data = self.packed(b"SCNE", self.scene, 24000) + self.other + sl.make_shadow_chunk(flat) + self.last
        patch = mock.patch.object(self.ml, "bundle_scenes", lambda d: {"stadium": self.chunks(d)[0]})
        patch.start()
        self.addCleanup(patch.stop)

    def chunks(self, data):
        return list(self.tx.parse_chunks(data, allow_trailing=True))

    def packed(self, kind, body, stored):
        tag = 1
        template = self.tx.HEADER.pack(kind, stored, len(body), 0, 0xFEEDBEEF, 16, 0, 0)
        template += tag.to_bytes(4, "little") * 2 + bytes([12]) + bytes(stored - 9)
        return sb.fixed_span_chunk(kind.decode(), body, len(body), 0, template)[0]

    def test_a_bigger_shadow_enlarges_its_slot_and_moves_nothing_else(self):
        alpha = np.zeros((256, 256), np.uint8)
        alpha[60:200, 90:170] = np.random.default_rng(5).integers(0, 8, (140, 80)) * 20
        slot = shadow.shadow_chunk(self.data)[0].stored_size
        self.assertGreater(len(sl.make_shadow_chunk(alpha)), 32 + slot)
        out, row = sl.put_shadow(self.data, alpha)
        self.assertEqual((len(out), row["state"]), (len(self.data), "in place, enlarged"))
        self.assertTrue((shadow.read_alpha(out) == alpha).all())
        got = self.chunks(out)
        self.assertEqual([c.kind for c in got], ["SCNE", "Fldd", "TXTR", "Fldd"])
        self.assertEqual(self.tx.decode_chunk(out, got[0])[0], self.scene)
        self.assertIn(self.other, out)
        self.assertTrue(out.endswith(self.last))
        again, row = sl.put_shadow(out, alpha)
        self.assertEqual((again, row["state"]), (out, "in place"))

    def test_a_shadow_that_fits_stays_in_its_slot(self):
        alpha = np.zeros((256, 256), np.uint8)
        out, row = sl.put_shadow(self.data, alpha)
        self.assertEqual((out, row["state"]), (self.data, "in place"))

    def lit(self, data, name, small):
        """light_bundle with the stadium's own light left out: only the field shadow is at stake."""
        alpha = np.zeros((sl.TURF_ROWS, sl.TURF_COLUMNS), np.uint8)
        alpha[40:90, 20:60] = 120
        lights = mock.Mock(spec=["get", "turf"], get=lambda _n, scene: True if scene == "stadium" else None,
                           turf=lambda _n: (dict(), alpha.tobytes()))
        span = lambda d, c, *_a, **_k: (bytes(d[c.offset:c.offset + 32 + c.stored_size]), dict(scene="stadium", state="applied", steps=99))  # noqa: E731
        with mock.patch.object(sl, "light_scene", span), mock.patch.object(sl, "left_unshaded", lambda: frozenset({"s03dd", "s03nd", "s03ad"})):
            return sl.light_bundle(data, name, lights, small=small)

    def test_the_64_mb_edition_adds_no_shadow_where_the_room_is_short(self):
        bare = self.packed(b"SCNE", self.scene, 60000) + self.other + self.last
        full, row = self.lit(bare, "s03dd.iff", False)
        self.assertEqual("behind the stadium", row["shadow"]["state"])
        self.assertIsNotNone(shadow.shadow_chunk(full))
        for name in ("s03dd.iff", "s03nd.iff"):
            out, row = self.lit(bare, name, True)
            self.assertEqual((bare, None), (out, row.get("shadow")))
        self.assertEqual(full, self.lit(bare, "s02dd.iff", True)[0])                       # a home with room
        had, row = self.lit(self.data, "s03ad.iff", True)                                  # a shadow it always had keeps its place
        self.assertTrue(row["shadow"]["state"].startswith("in place"))
        self.assertEqual(had, self.lit(self.data, "s03ad.iff", False)[0])

    def test_the_list_names_stadiums_with_a_light(self):
        lit = {n[:3] for n in sl.Lights().bundles()}
        self.assertLessEqual({n + ".iff" for n in sl.left_unshaded()}, set(sl.Lights().bundles()))
        self.assertEqual({"d"}, {n[4] for n in sl.left_unshaded()})                      # only dry files carry the picture
        self.assertLessEqual(set(sl.original_light()), lit)
        self.assertFalse({n[:3] for n in sl.left_unshaded()} & set(sl.original_light()))

    def test_only_a_program_without_the_128_mb_start_is_small(self):
        from mod_editor.core import nfl2k5_k128 as memory
        for state, small in (("retail", True), ("applied", False), ("previous", False), ("foreign", False)):
            with mock.patch.object(memory, "read_settings", lambda _x, state=state: dict(status=state)):
                self.assertEqual(small, sl.small_memory(b""))


class BuildStep(unittest.TestCase):
    """apply_to_image on a made-up disc: what the 64 MB rules change, and that the 128 MB edition sees nothing of them."""

    def build(self, k128, fits):
        from mod_editor.core import mod_build, nfl2k5_k128, nfl2k5_late_steps, nfl2k5_modern_goalposts, nfl2k5_music_archive, nfl2k5_stadium_sun
        names = ("s02dd.iff", "s03dd.iff", "s10dd.iff", "s16ns.iff")
        store = {n: n.encode() for n in names}

        class Archive:
            entries = [mock.Mock(name_id=n, virtual_offset=n, size=len(n)) for n in names]
            read = staticmethod(lambda offset, _size: store[offset])
            write = staticmethod(lambda offset, data: store.__setitem__(offset, data))
            __enter__ = lambda self: self  # noqa: E731
            __exit__ = lambda *_a: False  # noqa: E731

        def job(work):
            data, name, _retail = work
            small = initial[0][2]
            lit = fits or name[:3] not in ("s10", "s16")
            shade = name[4] == "d" and not (small and name[:3] == "s03")
            return lit, data[::-1] if lit else data, dict(
                scenes=[dict(scene="stadium", state="applied" if lit else "other_geometry")], shadow=dict(state="behind the stadium") if shade and lit else None)

        initial = []
        disc = mock.MagicMock()
        disc.return_value.__enter__.return_value = mock.Mock(entries={"default.xbe": mock.Mock(size=1, byte_offset=0)}, read=lambda *_a: b"x")
        ml = mock.Mock(name_id=lambda n: n, _outer_image=lambda: lambda *_a, **_k: Archive())
        with mock.patch.object(sl, "_ml", lambda: ml), mock.patch.object(sl, "Receipts", mock.MagicMock()), mock.patch.object(sl, "MUSTARD_SKY", ()), \
                mock.patch.object(sl, "rescale_others", lambda *_a: {}), mock.patch.object(sl, "haze_skies", lambda *_a: {}), \
                mock.patch.object(nfl2k5_music_archive, "Disc", disc), \
                mock.patch.object(nfl2k5_stadium_sun, "turf_status", lambda _x: "retail"), mock.patch.object(nfl2k5_stadium_sun, "apply", lambda x: (x, {})), \
                mock.patch.object(nfl2k5_modern_goalposts, "_write_xbe", lambda *_a: {}), \
                mock.patch.object(nfl2k5_k128, "read_settings", lambda _x: dict(status="applied" if k128 else "retail")), \
                mock.patch.object(nfl2k5_late_steps, "stream_map", lambda _f, jobs, _n, initializer, initargs: (initial.append(initargs), map(job, jobs))[1]):
            receipt = sl.apply_to_image("disc.iso", retail_source="retail.iso", lights=mock.Mock(bundles=lambda: list(names)))
        said = dict(user_notes=[])
        with mock.patch.dict("os.environ", {"NFL2K5_BUILD_STRICT": "1"}):
            try:
                mod_build._light_fits(receipt, said, lambda *_a: None)
            except ValueError as exc:
                said["stop"] = str(exc)
        return receipt, said, store

    def test_the_64_mb_edition_names_what_it_leaves_and_does_not_stop(self):
        receipt, said, store = self.build(k128=False, fits=False)
        self.assertEqual(["s03dd.iff"], receipt["no_added_shadow"])
        self.assertEqual({"s02dd.iff", "s03dd.iff"}, set(receipt["bundles"]))
        self.assertLessEqual({"s10", "s16"}, set(receipt["kept"]))
        self.assertEqual(([], dict(user_notes=[])), (receipt["left"], said))
        self.assertEqual((b"s10dd.iff", b"s16ns.iff"), (store["s10dd.iff"], store["s16ns.iff"]))

    def test_the_128_mb_edition_knows_no_exception(self):
        receipt, said, _store = self.build(k128=True, fits=True)
        self.assertNotIn("no_added_shadow", receipt)
        self.assertEqual((4, [], sl.kept()), (len(receipt["bundles"]), receipt["left"], receipt["kept"]))
        self.assertEqual("behind the stadium", receipt["bundles"]["s03dd.iff"]["shadow"])
        receipt, said, _store = self.build(k128=True, fits=False)                         # there a missing fit stops the release build
        self.assertEqual({"s10dd.iff", "s16ns.iff"}, {row["bundle"] for row in receipt["left"]})
        self.assertIn("does not fit", said["stop"])


if __name__ == "__main__":
    unittest.main()
