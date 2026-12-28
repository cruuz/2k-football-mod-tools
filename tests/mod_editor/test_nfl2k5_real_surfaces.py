"""Real surfaces (b81): the 2026 turf data, the measured response, the lifted detail layer and the image writer's rules."""
import json
import os
import struct
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from mod_editor.core import nfl2k5_modern_surfaces as ms
from mod_editor.core import nfl2k5_real_surfaces as rs

DISC = os.environ.get("NFL2K5_FINISHED_DISC", "")


class RealSurfacesData(unittest.TestCase):
    def test_every_home_venue_has_a_row_and_a_seamless_tile(self):
        rows = rs.venues()
        self.assertEqual(set(rows), set(ms.venues()) | {rs.PRACTICE, rs.SUPER_BOWL})
        for prefix, row in rows.items():
            tile = rs.tile(prefix)
            self.assertEqual(tile.shape, (256, 256, 3), prefix)
            self.assertTrue(np.all(np.abs(tile.mean((0, 1)) - 1) < 0.03), prefix)
            for axis in (0, 1):      # the wrap edge is no bigger a step than the tile's own rows
                roll = np.abs(tile - np.roll(tile, 1, axis)).mean(2)
                lines = roll.mean(1 - axis)
                self.assertLess(lines[0], 2.0 * np.percentile(lines, 95) + 0.01, (prefix, axis))
            self.assertIn(row["half"], (0, 1))
            self.assertTrue(30 < min(row["rgb"]) and max(row["rgb"]) < 170, prefix)
            self.assertGreaterEqual(row["rgb"][1], max(row["rgb"][0], row["rgb"][2]) - 1, prefix)
            self.assertLessEqual(row["exposure"], 1.0)           # never brighter than the broadcast


class Response(unittest.TestCase):
    def test_to_map_inverts_the_display_ramp_and_the_layers(self):
        want = np.array([92.0, 110.0, 60.0])
        for detail in (1.0, 210 / 255):
            tint = np.array([1.0, 0.95, 0.85])
            texture = np.asarray(rs.to_map(want, tint, detail))
            drawn = 1.0812 * texture * tint * detail - 20.69
            np.testing.assert_allclose(drawn, want, atol=0.6)

    def test_the_lifted_layer_keeps_the_grain_and_reaches_the_mean(self):
        for kind in sorted({look["detail"] for look in ms.LOOKS.values()}):
            before, (after, mean) = ms.detail_video(kind, tiled=True), rs._lifted_video(kind)
            self.assertEqual(bytes(before[:-1024]), after[:-1024])
            self.assertAlmostEqual(mean, rs.DETAIL_MEAN, delta=1.0)
            a = np.frombuffer(bytes(before[-1024:]), np.uint8).reshape(256, 4)
            b = np.frombuffer(after[-1024:], np.uint8).reshape(256, 4)
            np.testing.assert_array_equal(a[:, :3], b[:, :3])
            self.assertGreaterEqual(int(b[:, 3].min()), 1)
            idx = np.frombuffer(after[:512 * 256], np.uint8)
            self.assertGreater(b[idx, 3].astype(float).std(), 0.9 * a[idx, 3].astype(float).std())   # still visible blades


class Wear(unittest.TestCase):
    def test_grass_fields_wear_a_little_and_turf_does_not(self):
        points = [(x * 2.5 - 50, y * 2.5 - 25) for x in range(41) for y in range(21)]
        for prefix, venue in ms.venues().items():
            found = rs.wear_factors(prefix, points)
            if venue["surface"] != "grass":
                self.assertIsNone(found, prefix)
                continue
            factors, mean, plain = found
            self.assertLessEqual(float(factors.max()), 1.0, prefix)
            self.assertGreater(float(factors.min()), 0.75, prefix)
            self.assertGreater(float(mean.min()), 0.85, prefix)
            np.testing.assert_allclose(factors[0], plain, atol=0.002)
            goal = factors[:21]                                    # no step at the goal line: the end zone has no wear
            self.assertLess(float((goal.max(0) - goal.min(0)).max()), 0.005, prefix)


class Contrast(unittest.TestCase):
    def test_every_grass_picture_carries_real_flecks_and_no_seams(self):
        """Two game captures of Kansas City on 2026-12-22 set the limits: without flecks the grass looked like plastic, with
        a spread of 9 percent and flecks a foot wide it looked smeared (9.4 on screen, the broadcast has 5.4)."""
        for prefix, row in rs.venues().items():
            light = rs.tile(prefix) @ np.array([0.299, 0.587, 0.114])
            fine = light / light.mean(0, keepdims=True)              # without the mowing bands
            self.assertGreater(float(fine.std()), 0.035, prefix)
            self.assertLess(float(fine.std()), 0.065, prefix)
            self.assertLess(float(light.mean(1).std()), 0.004, prefix)      # no row of the quilt shows
            wide = fine.reshape(16, 16, 16, 16).mean((1, 3))         # patches of 22 inches
            self.assertLess(float(wide.std()), 0.02, prefix)
            half = light.reshape(128, 2, 128, 2).mean((1, 3))
            self.assertGreater(float(half.std()), 0.6 * float(light.std()), prefix)   # the first smaller level keeps it

    def test_spots_are_soft_and_repeat_nowhere(self):
        points = np.array([(x * 2.5 - 50, y * 2.5 - 25) for x in range(41) for y in range(21)])
        spots = rs._spots(points).reshape(41, 21)
        self.assertLess(abs(float(spots.mean())), 0.2)
        self.assertLessEqual(float(np.abs(spots).max()), 2.0)
        self.assertLess(abs(float(np.corrcoef(spots[:20].ravel(), spots[40:20:-1].ravel())[0, 1])), 0.25)
        self.assertLess(abs(float(np.corrcoef(spots[:36].ravel(), spots[4:40].ravel())[0, 1])), 0.25)     # 10 yards on


class EndZoneGrass(unittest.TestCase):
    """Which end-zone colours take the new grass. The colours are the commonest ones of real end zones (2026-12-22)."""

    @staticmethod
    def chosen(*parts):
        from types import SimpleNamespace as N
        palette, pixels = np.zeros((256, 4), np.uint8), np.zeros(4096, np.uint8)
        at = 0
        for index, (rgb, share) in enumerate(parts):
            palette[index, 2::-1] = rgb
            count = int(round(share * 4096))
            pixels[at:at + count] = index
            at += count
        name = sorted(rs.ms.END_ZONE_MATERIALS)[0]
        scene = N(materials=[N(name=name, texture=0)],
                  textures=[N(palette=palette.tobytes(), pixels=pixels.tobytes(), width=64, height=64)])
        zones, chosen = rs._end_zone_grass(scene)
        return [bool(v) for v in chosen[0][:len(parts)]]

    def test_grass_a_shade_off_the_field_is_grass(self):
        for rgb in ((113, 148, 58), (136, 172, 74), (97, 127, 59), (194, 237, 147), (117, 194, 132), (168, 182, 161), (148, 173, 110),
                    (111, 184, 131)):      # the last one: New England in afternoon rain
            self.assertEqual(self.chosen((rgb, 0.6), ((255, 255, 255), 0.4)), [True, False], rgb)

    def test_painted_team_green_grey_and_white_are_paint(self):
        for rgb in ((20, 89, 66), (98, 134, 115), (141, 166, 152), (79, 123, 106), (126, 155, 142), (88, 107, 97), (80, 93, 79),
                    (137, 152, 140), (240, 242, 240), (24, 48, 40), (90, 123, 103)):      # the last one: the Jets in rain
            self.assertEqual(self.chosen((rgb, 0.7), ((255, 255, 255), 0.3)), [False, False], rgb)

    def test_the_soft_edges_of_letters_are_not_a_field(self):
        self.assertEqual(self.chosen(((98, 134, 115), 0.79), ((255, 255, 255), 0.2), ((102, 137, 70), 0.01)), [False] * 3)


class SharpLogo(unittest.TestCase):
    """From the kickoff camera the midfield logo was a blur: the game took one of its smallest reduced pictures."""

    def _scene(self, w, h, levels, name="center_logo"):
        from types import SimpleNamespace as N
        size = sum((w >> k) * (h >> k) for k in range(levels))
        word = 0x29 | 0x0B << 8 | levels << 16 | (w.bit_length() - 1) << 20 | (h.bit_length() - 1) << 24
        record = bytearray(0x20)
        struct.pack_into("<I", record, 0x0C, word)
        texture = N(record=record, width=w, height=h, pixels=bytes(i % 251 for i in range(size)), palette=bytes(1024))
        return N(materials=[N(name=name, texture=0)], textures=[texture]), texture, word

    def test_the_smallest_levels_go_and_the_picture_stays(self):
        for w, h in ((256, 256), (512, 256)):
            scene, texture, word = self._scene(w, h, 6)
            before = texture.pixels
            self.assertEqual(rs._sharp_logo(scene), 3)
            size = w * h + w * h // 4 + w * h // 16
            self.assertEqual(texture.pixels, before[:size])
            self.assertEqual(struct.unpack_from("<I", texture.record, 0x0C)[0], word & ~0xF0000 | 3 << 16)

    def test_a_small_logo_and_other_pictures_are_left_alone(self):
        for args in ((64, 64, 1), (256, 256, 3), (256, 256, 6, "numbers")):
            scene, texture, _word = self._scene(*args)
            before = bytes(texture.record), texture.pixels
            self.assertIsNone(rs._sharp_logo(scene))
            self.assertEqual((bytes(texture.record), texture.pixels), before)


class Paint(unittest.TestCase):
    def test_only_end_zone_grass_entries_may_change(self):
        palette = bytes(range(256)) * 4
        grass = np.zeros(256, bool)
        grass[3] = True
        state = {1: (b"r", b"p", palette), 2: (b"r", b"p", palette)}
        ok = bytearray(palette)
        ok[12:15] = b"\x00\x00\x00"
        rs.check_paint(state, {**state, 1: (b"r", b"p", bytes(ok))}, [1], {1: grass})
        bad = bytearray(palette)
        bad[40:43] = b"\x00\x00\x00"
        for changed in ({1: (b"r", b"p", bytes(bad))}, {2: (b"r", b"p", bytes(ok))}, {2: (b"r", b"q", palette)}):
            with self.assertRaises(rs.PaintChanged):
                rs.check_paint(state, {**state, **changed}, [1], {1: grass})


class Moments(unittest.TestCase):
    """The period fields of the NFL Moments take a home's grass. Their own files (a00 to a50) had kept the 2004 one."""

    def test_every_moment_has_a_row_with_its_own_kind_of_surface(self):
        rows, data = rs.moments(), Path(rs.DATA).parent
        self.assertEqual(tuple(sorted(rows)), rs.MOMENT_PREFIXES)
        selections = json.loads((data / "nfl2k5_moment_venue_selections.json").read_text(encoding="utf-8"))["selections"]
        for chosen in selections:
            prefix = f"a{chosen['row'] - 1:02d}"
            self.assertEqual(rs._surface(prefix), "grass" if chosen["expected_grass"] else "synthetic", prefix)
            self.assertEqual(rows[prefix]["indoor"], bool(chosen["expected_indoor"]), prefix)
            home = rs.venues()[rows[prefix]["like"]]
            for key in ("rgb", "exposure", "half", "light"):       # measured values only, none made up for a Moment
                self.assertEqual(rows[prefix].get(key), home.get(key), (prefix, key))
            np.testing.assert_array_equal(rs.tile(prefix), rs.tile(rows[prefix]["like"]))

    def test_only_three_moments_keep_more_of_their_old_field(self):
        kept = {prefix for prefix, row in rs.moments().items() if "outside" in row}
        self.assertEqual(kept, {"a00", "a32"})                  # the Ice Bowl and the Tuck Rule Game
        painted = {prefix for prefix, row in rs.moments().items() if "end_zones" in row}
        self.assertEqual(painted, {"a20"})                      # the Packers' green in Super Bowl XXXII
        self.assertFalse(any({"outside", "end_zones"} & set(row) for row in rs.venues().values()))

    def test_the_homes_are_untouched_by_the_moments(self):
        self.assertFalse(set(rs.venues()) & set(rs.MOMENT_PREFIXES))
        for prefix in rs.venues():
            self.assertEqual(rs._like(prefix), prefix)

    def test_a_table_without_moments_surfaces_the_homes_only(self):
        doc = json.loads((rs.DATA / "venues.json").read_text(encoding="utf-8"))
        doc.pop("moments", None)
        rs.moments.cache_clear()
        try:
            with mock.patch.object(rs.json, "loads", return_value=doc):
                self.assertEqual(rs.moments(), {})
        finally:
            rs.moments.cache_clear()

    def test_the_record_of_the_moment_fields_follows_the_new_grass(self):
        """The build's last check, and the shield step, compare every Moment file with that record."""
        import tempfile
        from contextlib import nullcontext
        from types import SimpleNamespace as N
        from mod_editor.core import nfl2k5_broadcast_greens as greens
        from mod_editor.core import nfl2k5_late_steps as late
        from mod_editor.core import nfl2k5_modern_color as colour
        from mod_editor.core import nfl2k5_modern_venues_2026 as modern_venues
        names = ("a08dd.iff", "s13dd.iff", "s39dd.iff")
        disc = bytearray(b"".join(n[:4].encode() for n in names))
        old = bytes(disc)
        entries = {n: N(virtual_offset=4 * i, size=4) for i, n in enumerate(names)}

        def write(at, data):
            disc[at:at + len(data)] = data
            return len(data)

        archive = N(read=lambda at, size: bytes(disc[at:at + size]), write=write)

        def task(job):
            name, _row, before = job
            return name, before.upper(), dict(before=rs.sha(before), after=rs.sha(before.upper()), scope_size=4)

        record = {"fields": {"assets": [dict(alias="a08dd.iff", after=rs.sha(old[:4])), dict(alias="a09dd.iff", after="x")]}}
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(ms, "_outer_image", return_value=lambda *_a, **_k: nullcontext(archive)), \
                mock.patch.object(greens, "entries", return_value=entries), mock.patch.object(rs, "_task", task), \
                mock.patch.object(rs, "moments", return_value={"a08": {}}), \
                mock.patch.object(late.StepCache, "open", return_value=None), \
                mock.patch.object(colour, "read_image_receipt", return_value=None), \
                mock.patch.object(modern_venues, "read_receipt", return_value=None), \
                mock.patch.object(ms, "read_receipt", return_value=None), \
                mock.patch.object(rs, "_snow_site", side_effect=rs.RealSurfacesError("no snow here")):
            target = Path(folder) / "disc.iso"
            greens.receipt_path(target).write_text(json.dumps({"bundles": {"a08dd.iff": {"after": "old"}}}), encoding="utf-8")
            done = rs.apply_to_image(target, workers=1, anniversary_receipt=record)
            saved = json.loads(greens.receipt_path(target).read_text(encoding="utf-8"))
        self.assertEqual(bytes(disc), old[:8].upper() + old[8:])               # a field without a row keeps its bytes
        self.assertEqual((done["bundles"], done["venues"], done["moments"]), (2, 1, 1))
        first, other = record["fields"]["assets"]
        self.assertEqual((first["before_surfaces"], first["after"]), (rs.sha(old[:4]), rs.sha(old[:4].upper())))
        self.assertEqual(other, dict(alias="a09dd.iff", after="x"))
        self.assertEqual(saved["bundles"]["a08dd.iff"]["after"], rs.sha(old[:4].upper()))

    def test_grass_round_period_lettering_is_found_under_its_own_name(self):
        from types import SimpleNamespace as N
        palette = np.zeros((256, 4), np.uint8)
        palette[0, 2::-1], palette[1, 2::-1] = (100, 125, 69), (255, 255, 255)
        texture = N(palette=palette.tobytes(), pixels=bytes(3000) + b"\x01" * 1096, width=64, height=64)
        scene = N(materials=[N(name="era_end_N_L", texture=0)], textures=[texture])
        zones, chosen = rs._end_zone_grass(scene)
        self.assertEqual((zones, list(chosen[0][:2])), ([0], [True, False]))


class Task(unittest.TestCase):
    def test_a_field_whose_paint_would_change_keeps_its_bytes_and_says_so(self):
        from unittest import mock
        with mock.patch.object(rs, "surface_bundle", side_effect=rs.PaintChanged("field texture 4: the picture changed")):
            _name, after, receipt = rs._task(("s13dd.iff", {}, b"abc"))
        self.assertEqual((after, receipt["kept"]), (b"abc", "field texture 4: the picture changed"))
        self.assertEqual(rs.KEPT_WORDS, "keeps its older surface, its paint is unchanged")   # the release check looks for it

    def test_a_field_that_misses_its_span_keeps_its_bytes(self):
        from unittest import mock
        with mock.patch.object(rs, "surface_bundle", side_effect=rs.RealSurfacesError("no room")):
            name, after, receipt = rs._task(("s13dd.iff", {}, b"abc"))
        self.assertEqual((name, after, receipt["kept"], receipt["scope_size"]), ("s13dd.iff", b"abc", "no room", 0))


@unittest.skipUnless(DISC and Path(DISC).is_file(), "NFL2K5_FINISHED_DISC (a finished build) not set")
class FinishedBundles(unittest.TestCase):
    """One raw layer, one compressed layer, one loan venue, on a finished disc's bundles."""

    def test_only_field_and_layer_change_and_the_scene_reads_back(self):
        from mod_editor.core import nfl2k5_broadcast_greens as greens
        tx, header = ms._tools()
        with ms._outer_image()(DISC) as archive:
            entries = greens.entries(archive)
            for name in ("s13dd.iff", "s15nd.iff", "s22dd.iff", "s03ds.iff"):
                e = entries[name]
                before = archive.read(e.virtual_offset, e.size)
                after, receipt = rs.surface_bundle(before, name, indoor=bool(rs.venues()[name[:3]].get("indoor")))
                self.assertEqual(len(before), len(after))
                old, new = ms.bundle_sites(before), ms.bundle_sites(after)
                end = old["normal"][0] + old["normal"][1]
                self.assertEqual(end, new["normal"][0] + new["normal"][1])
                if "divots" not in old:
                    self.assertEqual(before[end:], after[end:])
                self.assertAlmostEqual(receipt["detail_alpha"][1], rs.DETAIL_MEAN, delta=1)
                for site in ("field", "normal"):
                    at, size = new[site]
                    span = after[at:at + size]
                    chunk = tx.parse_chunks(span, allow_trailing=True)[0]
                    decoded, _ = tx.decode_chunk(span, chunk)
                    self.assertEqual(len(decoded), chunk.system_bytes + chunk.video_bytes)
                    if chunk.compressed:
                        tx.check_vc_lz_native(span[header.size:], chunk.stored_size, chunk.overlap_scratch_bytes, decoded)

    def test_a_period_field_keeps_its_paint_and_size(self):
        from mod_editor.core import nfl2k5_broadcast_greens as greens
        with ms._outer_image()(DISC) as archive:
            entries = greens.entries(archive)
            for name in ("a08dd.iff", "a28nd.iff", "a32ns.iff"):
                if name not in entries:
                    self.skipTest("this edition has no period fields")
                before = archive.read(entries[name].virtual_offset, entries[name].size)
                _name, after, receipt = rs._task((name, rs.moments()[name[:3]], before))
                self.assertNotIn("kept", receipt)
                self.assertEqual((len(after), receipt["rung"]), (len(before), 0))
                end = sum(ms.bundle_sites(before)["normal"])
                if "divots" not in ms.bundle_sites(before):
                    self.assertEqual(before[end:], after[end:])

    def test_a_custom_field_with_very_detailed_art_that_does_not_fit_keeps_every_byte(self):
        """Someone's own art: flat grass, and logos and end zones full of fine detail up to the last bytes of the span."""
        from mod_editor.core import nfl2k5_broadcast_greens as greens
        from mod_editor.core import nfl2k5_scne_builder as sb
        tx, header = ms._tools()
        with ms._outer_image()(DISC) as archive:
            e = greens.entries(archive)["s13dd.iff"]
            data, _receipt = rs.surface_bundle(archive.read(e.virtual_offset, e.size), "s13dd.iff", indoor=False)
        at, size = ms.bundle_sites(data)["field"]
        span = data[at:at + size]
        chunk = tx.parse_chunks(span, allow_trailing=True)[0]
        decoded, _ = tx.decode_chunk(span, chunk)
        noise = np.random.default_rng(1).integers(0, 256, 1 << 20, dtype=np.uint8).tobytes()

        def custom(amount):
            scene = sb.parse(decoded, chunk.system_bytes, secondary=True)
            grass = scene.materials[scene.material_index(ms.COLOUR_MATERIAL)].texture
            for index, texture in enumerate(scene.textures):
                if index == grass:
                    flat = np.dstack([np.full((64, 128, 3), (90, 110, 60)), np.full((64, 128), 255)]).astype(np.uint8)
                    scene.textures[index] = sb.p8_texture(texture, flat, palette_cap=16)
                    continue
                take = min(amount, len(texture.pixels))
                texture.pixels = noise[amount - take:amount] + bytes(texture.pixels[take:])
                amount -= take
            return sb.serialize(scene)

        low, high, packed = 0, 400_000, None
        while high - low > 200:
            middle = (low + high) // 2
            try:
                packed, low = rs._fit(*custom(middle), span, False)[0], middle
            except ValueError:
                high = middle
        self.assertIsNotNone(packed)
        self.assertGreater(low, 50_000)
        full = bytes(data[:at]) + packed + bytes(data[at + size:])
        name, after, receipt = rs._task(("s13dd.iff", rs.venues()["s13"], full))
        self.assertEqual(after, full)
        self.assertIn("does not fit its span", receipt["kept"])
        self.assertEqual((receipt["before"], receipt["after"], receipt["scope_size"]), (rs.sha(full), rs.sha(full), 0))

    def test_the_step_runs_only_declared_code_and_data(self):
        """The cache key covers what a bundle really reads: an undeclared file would give a stale field."""
        import sys
        tools = str(Path(__file__).resolve().parents[2] / "tools" / "b77")
        if tools not in sys.path:
            sys.path.insert(0, tools)
        import late_step_trace
        from mod_editor.core import nfl2k5_broadcast_greens as greens
        from mod_editor.core import nfl2k5_late_steps as late
        with ms._outer_image()(DISC) as archive:
            e = greens.entries(archive)["s22dd.iff"]
            before = archive.read(e.virtual_offset, e.size)
        for cached in (rs.venues, rs.tile, rs._wear_rows, rs._lifted_video, rs._packed_normal):
            cached.cache_clear()
        (_name, _after, receipt), traced = late_step_trace.trace(rs._task, ("s22dd.iff", rs.venues()["s22"], before))
        self.assertNotIn("kept", receipt)
        declared = late.STEP_CODE["real-surfaces"]
        self.assertEqual(sorted(set(traced["code"]) - set(declared["code"])), [])
        self.assertEqual(sorted(set(traced["data"]) - set(declared["data"])), [])


class FieldShade(unittest.TestCase):
    """The light step lays a shade picture over the field; under a roof the turf is set to be right with it."""

    def shade(self, alpha):
        with mock.patch("mod_editor.core.nfl2k5_stadium_shadow.read_alpha", return_value=alpha):
            return rs.field_shade(b"")

    def test_no_picture_or_the_old_one_changes_nothing(self):
        self.assertEqual(self.shade(None), 1.0)
        self.assertEqual(self.shade(np.full((256, 256), 254, np.uint8)), 1.0)
        self.assertEqual(self.shade(np.zeros((256, 256), np.uint8)), 1.0)

    def test_an_even_shade_as_measured_in_the_game(self):
        for alpha, left in ((40, 0.77), (80, 0.56), (106, 0.44), (140, 0.31)):
            self.assertAlmostEqual(1 - (1 - self.shade(np.full((256, 256), alpha, np.uint8))) / rs.SHADE_BALANCE, left,
                                   delta=0.02)

    def test_minnesota_by_day_is_within_8_percent_near_and_far(self):
        """Measured in the game on 12/22 with a factor of 0.905 in the turf's colour; calculated for the factor used now."""
        real = np.array(rs.venues()["s15"]["rgb"])
        factor = 1 - rs.SHADE_BALANCE * (1 - 0.915)          # 0.915: the mean of Minnesota's shade between the goal lines
        for seen in ((119, 131, 93), (108, 119, 85), (104, 113, 81)):
            now = (np.array(seen) + rs.RAMP_OFFSET) * 0.905 / factor - rs.RAMP_OFFSET
            self.assertLess(np.abs(now / real - 1).max(), 0.08, seen)

    def test_only_the_turf_between_the_goal_lines_counts(self):
        alpha = np.full((256, 256), 100, np.uint8)
        alpha[128 - 62:128 + 62, 128 - 33:128 + 33] = 0      # the end zones are paint
        self.assertEqual(self.shade(alpha), 1.0)


class LateAfternoonTint(unittest.TestCase):
    """The warm light of the late afternoon is in the vertex colours; the Fldd tint does not reach the grass."""

    def test_cleveland_in_the_afternoon_rain_as_seen_in_the_game(self):
        """2026-12-23: the picture made for (72.2, 99.4, 55.8) with the tint counted twice drew (73, 106, 68)."""
        tint = np.array((255, 242, 218)) / 255.0
        target, seen = np.array((72.2, 99.4, 55.8)), np.array((73, 106, 68))
        drawn = rs.to_map(target, tint * tint) * tint * rs.RAMP_GAIN - rs.RAMP_OFFSET
        self.assertLess(np.abs(drawn - seen).max(), 1.5)
        now = rs.to_map(target, tint) * tint * rs.RAMP_GAIN - rs.RAMP_OFFSET
        self.assertLess(np.abs(now - target).max(), 0.01)

    def test_only_the_vertex_colours_count(self):
        with mock.patch.object(ms, "_grass_vertex_tint", return_value=(255, 242, 218)), \
                mock.patch.object(rs, "_outside_light", return_value=(204, 204, 204)), \
                mock.patch.object(ms, "field_tint", side_effect=AssertionError("the Fldd tint does nothing")):
            field, outside = rs._tints(b"", {})
        self.assertAlmostEqual(field[2], 218 / 255.0)
        self.assertAlmostEqual(outside[0], 0.8)


class SnowCover(unittest.TestCase):
    """The snow lying on the fields was a third of plain white over green, so it drew green."""

    def on_screen(self, ground, depth):
        colour = np.array(rs.SNOW_THIN if depth < 8 else rs.SNOW_DEEP, float)
        share = rs.SNOW_OPACITY[depth] / 255
        below = (np.array(ground) + rs.RAMP_OFFSET) / rs.RAMP_GAIN
        return (below * (1 - share) + colour * share) * rs.RAMP_GAIN - rs.RAMP_OFFSET

    def test_buffalo_snow_is_neutral_and_not_darker_from_kickoff_to_the_end(self):
        ground = rs.screen_target(rs.venues()["s03"], "snow")
        white = (np.array(ground) + rs.RAMP_OFFSET) / rs.RAMP_GAIN
        for depth in range(4, 13):
            new = self.on_screen(ground, depth)
            old = (white * (1 - depth / 15) + 255 * depth / 15) * rs.RAMP_GAIN - rs.RAMP_OFFSET
            self.assertLess(new.max() - new.min(), 7, depth)
            self.assertGreater(new.mean(), old.mean() - 1, depth)

    def test_every_open_home_is_close_to_neutral(self):
        for prefix, row in rs.venues().items():
            if row.get("indoor") or prefix == rs.PRACTICE:
                continue
            for depth in (5, 6, 11):
                got = self.on_screen(rs.screen_target(row, "snow"), depth)
                self.assertLess(got.max() - got.min(), 10, (prefix, depth))

    def test_bare_ground_shows_the_field(self):
        table = rs.snow_table()
        self.assertEqual((len(table), table[3], table[63]), (1024, 0, 255))
        self.assertEqual(sorted(rs.SNOW_OPACITY), list(rs.SNOW_OPACITY))
        self.assertFalse(any(table[64:]))

    def test_the_tokens_spell_the_table(self):
        table, out = rs.snow_table(), bytearray()
        for token in rs._snow_tokens(table):
            if token[0] == "L":
                out.append(token[1])
            else:
                self.assertLessEqual(token[2], token[1])
                out += out[len(out) - token[1]:][:token[2]]
        self.assertEqual(bytes(out), table)

    @unittest.skipUnless(DISC and Path(DISC).is_file(), "NFL2K5_FINISHED_DISC (a finished build) not set")
    def test_only_the_colours_change(self):
        with rs.ms._outer_image()(DISC) as archive:
            _at, before = rs._snow_site(archive)
        tx, header = rs.ms._tools()
        chunk = tx.parse_chunks(before, allow_trailing=True)[0]
        old = tx.decode_chunk(before, chunk)[0]
        if rs.sha(old) != rs.SNOW_DECODED:
            self.assertEqual(old[-1024:], rs.snow_table())
            return
        after = rs.snow_cover(before)
        new = tx.decode_chunk(after, chunk)[0]
        self.assertEqual((len(after), after[:header.size]), (len(before), before[:header.size]))
        self.assertEqual((new[:-1024], new[-1024:]), (old[:-1024], rs.snow_table()))
        with self.assertRaises(rs.RealSurfacesError):
            rs.snow_cover(after)


class OutsideLight(unittest.TestCase):
    """Beside Arrowhead's lines the ground drew far brighter than the field once the light step had shaded its corners."""

    def _light(self, corners, roofed):
        import struct
        from unittest import mock
        data = b"".join(struct.pack("<3f4B", x * rs.CM_PER_YARD, 0.0, z * rs.CM_PER_YARD, v, v, v, 255) for x, z, v in corners)
        shape = {"name": "Outside_grass"}
        streams = {0: ({"byte_offset": 0, "format_name": "FLOAT3"}, {"offset": 0, "stride": 16}),
                   3: ({"byte_offset": 12, "format_name": "D3DCOLOR"}, {"offset": 0, "stride": 16})}
        with mock.patch.object(rs.ms, "_stream", lambda _s, k: streams[k]), \
                mock.patch.object(rs.ms, "_submesh_vertices", lambda *_a: set(range(len(corners)))):
            return rs._outside_light(data, {"shapes": [shape]}, roofed)

    def test_far_shade_does_not_brighten_the_ground_beside_the_lines(self):
        corners = [(60, 90, 130)] * 180 + [(28, 10, 210), (28, 20, 250), (28, 30, 252)]
        self.assertEqual(self._light(corners, False), (252.0,) * 3)      # outdoors: the sunny corner
        self.assertEqual(self._light(corners, True), (250.0,) * 3)       # under a roof: the middle one

    def test_no_corner_beside_the_lines_uses_all(self):
        self.assertEqual(self._light([(60, 90, 130), (60, 95, 200)], False), (200.0,) * 3)


if __name__ == "__main__":
    unittest.main()
