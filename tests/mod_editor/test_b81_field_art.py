"""b81 field art: measured midfield sizes, the turf under bare end zones, the NFL shield on the 25s and the postseason marks."""
from __future__ import annotations

import os
from pathlib import Path
import struct
import unittest
from unittest import mock

import numpy as np

from mod_editor.core import nfl2k5_midfield_centre as centre
from mod_editor.core import nfl2k5_modern_metlife as mm
from mod_editor.core import nfl2k5_modern_venues_2026 as mv
from mod_editor.core import nfl2k5_playoff_field_art as pfa
from mod_editor.core import nfl2k5_sofi_model as sofi
from mod_editor.core import nfl2k5_split_endzone_art as split
from mod_editor.core import nfl2k5_super_bowl_fields as sbf
from mod_editor.core import nfl2k5_usbank_model as usbank


def _retail():
    p = os.environ.get("NFL2K5_RETAIL_XISO")
    return Path(p) if p and Path(p).is_file() else None


# The words of the ten homes whose two end zones differ, from the 2026 games: (word at -z with its three pictures,
# word at +z with its three pictures, how the end was told). "building": a landmark of the real end stands at that end of
# our stadium. "TV side": our ends look alike, so the word sits on the same hand as on television, whose main camera
# and the game's (+x) both see the whole field from one sideline. SoFi's two clubs are in the repo's own data (below).
END_ZONE_WORDS = {
    "ARI": (("ARIZONA", ("1a46704c2bfd", "fe71974b0e79", "187889f65f43")), ("CARDINALS", ("8f49ce20267f", "b9088f7a8992", "c5bab5e1bfbd")), "building"),
    "BAL": (("RAVENS", ("59cca32b3e00", "f26e50bc918d", "a9cd1cf39da6")), ("BALTIMORE", ("6c58cbb61612", "cdc2ed52fea5", "ea9ac6fb7a2d")), "building"),
    "CAR": (("PANTHERS", ("23f8fbfc6f9f", "490dd6b1e284", "6e11b2f2d92b")), ("CAROLINA", ("1aa0537a53df", "3ddbd4a4ebf9", "8c6c8991e0a8")), "TV side"),
    "CHI": (("BEARS", ("bfa0ae4a4c45", "c62c3cc90fb2", "90cfaf5fbb28")), ("CHICAGO", ("c485416f723c", "6e6815d4ebf2", "74709df7c5d8")), "TV side"),
    "CLE": (("BROWNS", ("1570d7fbf2e1", "0ae3f027532e", "ae67cdca3bc9")), ("CLEVELAND", ("a7a020e74541", "80a77123c976", "763e112178ba")), "building"),
    "GB": (("GREEN BAY", ("e0832dc24c26", "fbee368448b4", "b8be699e9b1b")), ("PACKERS", ("3f958423654b", "9828a0d79b8b", "ed9d75e42071")), "building"),
    "HOU": (("TEXANS", ("8922de485ae9", "07546c0020c0", "826aae0cb250")), ("HOUSTON", ("54442b90ab8d", "066d4c72adaa", "c4b949f1028b")), "TV side"),
    "IND": (("COLTS", ("d005caac60bf", "0f821e0de349", "00631ce12a39")), ("INDIANAPOLIS", ("285505f8db5a", "be877cee6e58", "de1e93364e41")), "building"),
    "LV": (("LAS VEGAS", ("f7c2b7face12", "d36ecc51d36f", "9e4dc9d86157")), ("RAIDERS", ("af633b1ee4b2", "d03d8120fc2c", "981f67f68524")), "building"),
    "PIT": (("PITTSBURGH", ("6a65e3412c53", "03e0cc14be2e", "c1acc4a820cc")), ("slanted lines", ("c2620381f5bc", "d7bde3ab789a", "d78c7438ccea")), "building"),
}
#: homes with one word at both ends that had two before
SAME_WORD_BOTH_ENDS = ("DEN", "DET")
_END_ART = os.environ.get("NFL2K5_FIELD_ART_TREE")


def _end_zone_pictures(team):
    import json
    manifest = json.loads((Path(_END_ART) / team / "venue" / "manifest.json").read_text(encoding="utf-8"))
    pictures = {i.get("material") or i.get("key"): i for i in manifest["items"]}
    return {end: tuple(pictures[f"endzone_{end}_{part}"]["sha256"][:12] for part in "LMR") for end in "NS"}


class Tables(unittest.TestCase):
    def test_measured_sizes_and_sides_belong_to_home_venues(self):
        for prefix, (along, across) in centre.MIDFIELD_YARDS.items():
            self.assertIn(prefix, pfa.VENUES)
            self.assertTrue(6 <= along <= 26 and 5 <= across <= 26, prefix)
        self.assertEqual(centre.MIDFIELD_TOP, -1)       # upright from +x, the game's own sideline camera, at every home
        self.assertLessEqual(split.LOAN_VENUES, split.VENUES)
        self.assertTrue(mv.FIELD_TURF_VENUES <= set(pfa.VENUES))

    def test_each_home_gives_up_only_the_other_conference_shield(self):
        self.assertEqual(len(pfa.NFC_VENUES), 16)
        self.assertEqual(pfa.spare_shield("s21"), "AFC_shield")     # the Eagles never host the AFC title game
        self.assertEqual(pfa.spare_shield("s22"), "NFC_shield")
        self.assertEqual(len(pfa.FIELD_SHIELD), len("AFC_shield"))

    def test_the_conference_table_is_the_nfl_s(self):
        nfc = "ARI ATL CAR CHI DAL DET GB MIN NO NYG PHI LAR SF SEA TB WAS".split()
        slots = dict(ARI=0, ATL=1, CAR=4, CHI=5, DAL=7, DET=9, GB=10, MIN=15, NO=17, NYG=18, PHI=21, LAR=23, SF=25, SEA=26, TB=27, WAS=29)
        self.assertEqual(pfa.NFC_VENUES, {f"s{slots[t]:02d}" for t in nfc})


class Turf(unittest.TestCase):
    def test_calm_turf_keeps_the_colour_and_drops_the_grain(self):
        rng = np.random.default_rng(1)
        turf = np.full((64, 128, 4), 255, np.uint8)
        turf[..., :3] = np.clip(rng.normal((90, 130, 60), 9, (64, 128, 3)), 0, 255)
        self.assertIs(mv.calm_turf(turf, 0), turf)
        for level, tones in ((1, 3), (2, 1)):
            calm = mv.calm_turf(turf, level)
            self.assertLessEqual(len(np.unique(calm.reshape(-1, 4), axis=0)), tones)
            self.assertLess(np.abs(calm[..., :3].reshape(-1, 3).mean(0) - turf[..., :3].reshape(-1, 3).mean(0)).max(), 1.5)


class SoFiEndZoneWords(unittest.TestCase):
    def test_the_club_word_stays_at_minus_z_and_los_angeles_at_plus_z(self):
        # RAMS and CHARGERS fill the upper half of their pictures, LOS ANGELES the lower half
        self.assertEqual(sofi.ENDZONE_V, {"N": (0.0, 0.5), "S": (0.5, 1.0)})


@unittest.skipUnless(_END_ART, "needs NFL2K5_FIELD_ART_TREE")
class EndZoneWords(unittest.TestCase):
    def test_each_word_stays_at_its_end_of_the_building(self):
        for team, (minus_z, plus_z, _proof) in END_ZONE_WORDS.items():
            ends = _end_zone_pictures(team)
            self.assertEqual(ends["N"], minus_z[1], f"{team}: {minus_z[0]} belongs at -z")
            self.assertEqual(ends["S"], plus_z[1], f"{team}: {plus_z[0]} belongs at +z")

    def test_homes_with_one_word_paint_it_at_both_ends(self):
        for team in SAME_WORD_BOTH_ENDS:
            ends = _end_zone_pictures(team)
            self.assertEqual(ends["N"], ends["S"], team)


class FarPictures(unittest.TestCase):
    """The smaller stored pictures of an end zone, which the game shows from the kickoff camera."""

    @staticmethod
    def _word():
        big = np.zeros((128, 256, 4), np.uint8)
        for x in range(16, 236, 32):          # letters straddle the cells of the small pictures
            big[30:98, x:x + 16] = (60, 60, 60, 255)            # outline
            big[34:94, x + 4:x + 12] = (223, 200, 85, 255)      # letter
        return big, [(256, 128), (128, 64), (64, 32), (32, 16), (16, 8)]

    def test_the_full_picture_is_untouched_and_no_new_colour_appears(self):
        big, dims = self._word()
        made = pfa.far_pictures(big, dims)
        self.assertEqual([p.shape[:2][::-1] for p in made], dims)
        np.testing.assert_array_equal(made[0], big)
        for p in made[1:]:
            seen = p[p[..., 3] > 0][:, :3].astype(int)
            self.assertTrue((seen.min(0) >= (59, 59, 59)).all() and (seen.max(0) <= (224, 201, 86)).all())
            self.assertFalse(p[0].any(), "bare grass stays bare")

    def test_letters_keep_more_strength_than_plain_halving(self):
        big, dims = self._word()
        full = np.concatenate([big[..., :3] * (big[..., 3:] / 255.0), big[..., 3:]], -1)
        plain = full.reshape(16, 8, 32, 8, 4).mean((1, 3))[8, :, 0]
        far = pfa.far_pictures(big, dims)[3].astype(float)
        far = (far[..., 0] * far[..., 3] / 255.0)[8]
        self.assertGreater(far.max() - far[3:29].min(), (plain.max() - plain[3:29].min()) * 1.1)


    def test_only_the_smaller_pictures_change(self):
        big, dims = self._word()
        _tx, _inv, _record, _header, stw = mm._tools()
        size = sum(w * h for w, h in dims)
        row = dict(width=256, height=128, mip_levels=5, pixel_offset=0, palette_offset=size, mapped_material_names=["endzone_N_M"])
        other = dict(row, pixel_offset=size + 1024, palette_offset=2 * size + 1024)
        plain = bytearray(2 * (size + 1024))
        for r in (row, other):
            mm.write_p8(plain, 0, r, big)
        made = bytearray(plain)
        with mock.patch.object(mm, "texture_rows", return_value={"endzone_N_M": row, "numbers": other}):
            self.assertEqual(pfa.strengthen_far_pictures(made, dict(system_bytes=0)), ["endzone_N_M"])
        self.assertEqual(made[:256 * 128], plain[:256 * 128])
        self.assertNotEqual(made[256 * 128:size], plain[256 * 128:size])
        self.assertEqual(made[size:], plain[size:], "palette and every other texture stay")


@unittest.skipUnless(_retail(), "needs NFL2K5_RETAIL_XISO")
class RetailFields(unittest.TestCase):
    def _bundle(self, name):
        with mm._outer_image()(_retail()) as archive:
            entry = {e.name_id: e for e in archive.entries}[mm.name_id(name)]
            return archive.read(entry.virtual_offset, entry.size)

    _scenes = {}

    def _dry_day(self, prefix):
        """(system bytes, parsed scene, decoded bytes) of a home's original dry day field; read once for the whole class."""
        if prefix not in self._scenes:
            data = self._bundle(prefix + "dd.iff")
            chunk = mm.bundle_scenes(data)["field"]
            rec, decoded = mm._scene(data, chunk)
            self._scenes[prefix] = (chunk.system_bytes, rec, bytes(decoded))
        return self._scenes[prefix]

    @staticmethod
    def _quads(rec, decoded, material):
        shape = next(s for s in rec["shapes"] if s["name"] == sbf.OVERLAY_SHAPE)
        st = sbf._stream(shape, 0)
        return [[struct.unpack_from("<3f", decoded, st["offset"] + st["stride"] * i) for i in q]
                for q in sbf._quads(rec, decoded, shape, material)]

    def test_shield_on_both_25s_and_the_title_mark_keeps_its_name(self):
        for prefix in ("s21", "s08", "s06"):     # one sideline, both on the 30s, and the crossed pair
            data = self._bundle(prefix + "dd.iff")
            after, receipt = pfa.apply_bundle(data, prefix=prefix)
            self.assertEqual(len(after), len(data))
            rec, decoded = mm._scene(after, mm.bundle_scenes(after)["field"])
            names = {m["name"] for m in rec["materials"]}
            self.assertIn(pfa.FIELD_SHIELD, names)
            self.assertNotIn(pfa.spare_shield(prefix), names)
            self.assertTrue({"playoff_logo", "NFC_shield" if prefix == "s21" else "AFC_shield"} <= names)
            for quad in self._quads(rec, decoded, pfa.FIELD_SHIELD):
                x, z = (sum(p[k] for p in quad) / 4 / 91.44 for k in (0, 2))
                self.assertAlmostEqual(abs(z), 25.0, 2)
                self.assertAlmostEqual(160 / 6 - abs(x), 5.5, 2)
                self.assertGreater(x * z, 0)        # near left and far right, as every 2026 field
            again, _ = pfa.apply_bundle(data, prefix=prefix)
            self.assertEqual(after, again)

    def test_homes_with_the_shield_in_the_end_zone_have_none_on_the_25s(self):
        self.assertEqual(pfa.SHIELD_IN_END_ZONE, {"s03", "s05", "s11", "s22", "s25", "s26", "s27"})
        for prefix in ("s05", "s22"):
            data = self._bundle(prefix + "dd.iff")
            after, receipt = pfa.apply_bundle(data, prefix=prefix)
            rec, _decoded = mm._scene(after, mm.bundle_scenes(after)["field"])
            names = {m["name"] for m in rec["materials"]}
            self.assertIsNone(receipt["field_shields"])
            self.assertNotIn(pfa.FIELD_SHIELD, names)
            self.assertLessEqual({"AFC_shield", "NFC_shield", "playoff_logo"}, names)

    def _reads_upright_from_plus_x(self, corners):
        # (x, z, u, v) of a mark's corners: the top (small v) lies at -x and the left (small u) at +z
        x = {top: sum(c[0] for c in corners if (c[3] < 0.5) == top) for top in (True, False)}
        z = {left: sum(c[1] for c in corners if (c[2] < 0.5) == left) for left in (True, False)}
        return x[True] < x[False] and z[True] > z[False]

    @staticmethod
    def _depths(rec, decoded, material):
        out = []
        for shape in rec["shapes"]:
            if any(m["shape_index"] == shape["index"] and m["material_name"] == material for m in rec["submeshes"]):
                stream = sbf._stream(shape, 0)
                out += [struct.unpack_from("<3f", decoded, stream["offset"] + stream["stride"] * v)[2]
                        for v in sofi._submesh_vertices(rec, decoded, shape, material)]
        return out

    def test_every_home_keeps_only_its_own_conference_title_mark(self):
        # The game draws "AFC_shield" in the first title game and "NFC_shield" in the second (0x9C6E1..0x9C7CD), and
        # playoff_logo in game mode 6 alone (0x9C6C4); all three are hidden in a regular season game. The file holds
        # one title mark per home, so no home can show the other conference's.
        from mod_editor.core import nfl2k5_scne_builder as sb
        for prefix in sorted(pfa.VENUES):
            _system, rec, decoded = self._dry_day(prefix)
            edited = bytearray(decoded)
            pfa.paint_field_shields(edited, rec, bytes(decoded), prefix)
            after = sb.parse(bytes(edited), int(rec["system_bytes"]), secondary=True)
            names = [m.name for m in after.materials]
            own, other = ("NFC_shield", "AFC_shield") if prefix in pfa.NFC_VENUES else ("AFC_shield", "NFC_shield")
            self.assertEqual((names.count(own), names.count(other), names.count(pfa.FIELD_SHIELD)), (1, 0, 1), prefix)

    def test_the_pictures_named_n_lie_at_minus_z_in_every_home(self):
        for prefix in sorted(pfa.VENUES):
            _system, rec, decoded = self._dry_day(prefix)
            for end, sign in (("N", -1), ("S", 1)):
                depths = self._depths(rec, decoded, f"endzone_{end}_M")
                self.assertTrue(depths, (prefix, end))
                self.assertTrue(all(sign * z > 0 for z in depths), (prefix, end))

    def _logo_reads_upright(self, rec, decoded, prefix):
        quad = centre.quad(rec, bytes(decoded))
        self.assertIsNotNone(quad, prefix)
        corners = [(x, z, (u + 1) / 2, (v + 1) / 2) for (x, z), (u, v) in zip(quad["positions"], quad["uvs"])]
        self.assertTrue(self._reads_upright_from_plus_x(corners), prefix)

    def test_every_midfield_logo_reads_upright_from_the_game_camera(self):
        # Five homes have no midfield mark in the original dry day bundle; the build adds one with usbank.add_midfield.
        added = {"s00", "s08", "s14", "s15", "s22"}
        logo = np.zeros((256, 256, 4), np.uint8)
        logo[64:192, 64:192] = (200, 30, 40, 255)
        for prefix in sorted(pfa.VENUES):
            system_bytes, rec, decoded = self._dry_day(prefix)
            if centre.quad(rec, bytes(decoded)) is None:
                self.assertIn(prefix, added)
                scene, system, _video = usbank.add_midfield(decoded, system_bytes, logo)
                after = usbank.sb.parse(scene, system, secondary=True)
                shape = after.shape(centre.SHAPE)
                first = shape.vertex_count - 4
                corners = []
                su, sv, ou, ov = struct.unpack_from("<4f", shape.record, 0x30)
                for k in range(first, shape.vertex_count):
                    x, _y, z = struct.unpack_from("<3f", shape.streams[0], shape.stride(0) * k)
                    u, v = struct.unpack_from("<2h", shape.streams[1], shape.stride(1) * k + 4)
                    corners.append((x, z, u / 32767 * su + ou, v / 32767 * sv + ov))
                self.assertTrue(self._reads_upright_from_plus_x(corners), prefix)
                added.discard(prefix)
                continue
            out = bytearray(decoded)
            _ranges, receipt = centre.place(out, rec, prefix)
            self.assertIn(receipt["state"], ("placed", "no measured size"), prefix)
            self._logo_reads_upright(rec, out, prefix)
        self.assertEqual(added, set())

    def test_the_25_yard_shield_and_title_mark_read_upright_from_the_game_camera(self):
        for prefix in ("s00", "s08", "s14", "s15", "s22", "s06"):       # the five homes with the TV side opposite, and one more
            data = self._bundle(prefix + "dd.iff")
            after, _receipt = pfa.apply_bundle(data, prefix=prefix)
            rec, decoded = mm._scene(after, mm.bundle_scenes(after)["field"])
            shape = next(s for s in rec["shapes"] if s["name"] == sbf.OVERLAY_SHAPE)
            st0, st1 = sbf._stream(shape, 0), sbf._stream(shape, 1)
            su, sv, ou, ov = struct.unpack_from("<4f", decoded, shape["record_offset"] + 0x30)
            own = "NFC_shield" if prefix in pfa.NFC_VENUES else "AFC_shield"
            for material in (() if prefix in pfa.SHIELD_IN_END_ZONE else (pfa.FIELD_SHIELD,)) + (own,):
                for quad in sbf._quads(rec, decoded, shape, material):
                    corners = []
                    for i in quad:
                        x, _y, z = struct.unpack_from("<3f", decoded, st0["offset"] + st0["stride"] * i)
                        u, v = struct.unpack_from("<2h", decoded, st1["offset"] + st1["stride"] * i + 4)
                        corners.append((x, z, u / 32767 * su + ou, v / 32767 * sv + ov))
                    self.assertTrue(self._reads_upright_from_plus_x(corners), (prefix, material))

    def test_created_team_stadiums_take_the_three_pictures_of_2026_and_nothing_else(self):
        self.assertFalse(set(pfa.CREATED_VENUES) & set(pfa.VENUES))
        art = {m: pfa.art_rgba(m) for m in pfa.MATERIALS}
        for prefix in ("s31", "s36", "s59"):        # no playoffs mark, one on each side, the last of the row
            data = self._bundle(prefix + "dd.iff")
            after, receipt = pfa.apply_bundle(data, prefix=prefix)
            self.assertEqual(len(after), len(data))
            self.assertEqual((receipt["field_shields"], receipt["bench_ground"], receipt["line_stripes"]), (None, None, None))
            chunk = mm.bundle_scenes(data)["field"]
            before, old = mm._scene(data, chunk)
            rec, decoded = mm._scene(after, mm.bundle_scenes(after)["field"])
            self.assertEqual([m["name"] for m in rec["materials"]], [m["name"] for m in before["materials"]])
            system, rows = int(rec["system_bytes"]), mm.texture_rows(rec)
            for material in set(art) & set(rows):
                picture, _ = mm.read_p8(decoded, system, rows[material])
                seen = art[material][..., 3] > 128
                self.assertLess(np.abs(picture[seen][:, :3].astype(int) - art[material][seen][:, :3]).mean(), 18, (prefix, material))
            for name, row in mm.texture_rows(before).items():
                if name not in art:
                    np.testing.assert_array_equal(mm.read_p8(old, system, row)[0], mm.read_p8(decoded, system, rows[name])[0])
            for material in ("AFC_shield", "NFC_shield"):       # a created team plays in either conference
                for quad in self._quads(rec, decoded, material):
                    x, z = ([p[k] / 91.44 for p in quad] for k in (0, 2))
                    self.assertAlmostEqual((max(z) - min(z)) / (max(x) - min(x)), 8.0 / 4.82, 2)
            again, _ = pfa.apply_bundle(after, prefix=prefix)
            self.assertEqual(mm._scene(again, mm.bundle_scenes(again)["field"])[1], decoded, prefix)

    def test_a_second_build_leaves_the_playoffs_mark_in_place(self):
        data = self._bundle("s22dd.iff")            # keeps both conference names, so the marks are placed again
        after, _ = pfa.apply_bundle(data, prefix="s22")
        again, _ = pfa.apply_bundle(after, prefix="s22")
        marks = [self._depths(*mm._scene(d, mm.bundle_scenes(d)["field"]), "playoff_logo") for d in (after, again)]
        uv = []
        for d in (after, again):
            rec, decoded = mm._scene(d, mm.bundle_scenes(d)["field"])
            shape = next(s for s in rec["shapes"] if s["name"] == sbf.OVERLAY_SHAPE)
            st = sbf._stream(shape, 1)
            uv.append([struct.unpack_from("<2h", decoded, st["offset"] + st["stride"] * i + 4)
                       for i in sofi._submesh_vertices(rec, decoded, shape, "playoff_logo")])
        self.assertEqual(marks[0], marks[1])
        self.assertEqual(uv[0], uv[1])

    def test_no_original_number_picture_counts_as_a_whole_zero(self):
        # a wrong yes here leaves every 0 on that field cut in half
        for prefix in sorted(pfa.VENUES):
            data = self._bundle(prefix + "dd.iff")
            rec, decoded = mm._scene(data, mm.bundle_scenes(data)["field"])
            atlas, _ = mm.read_p8(decoded, int(rec["system_bytes"]), mm.texture_rows(rec)["numbers"])
            self.assertFalse(pfa.has_whole_zero(atlas, prefix), prefix)

    def test_every_super_bowl_host_takes_its_copy_by_the_source_home(self):
        # the copies (s42, h42 and so on) are no home, so the conference comes from the stadium they are copied from
        from mod_editor.core import nfl2k5_super_bowl_hosts as hosts
        prefixes = []
        with mock.patch.object(pfa, "restore_conference_name", side_effect=lambda o, r, p: prefixes.append(p) or []):
            for host in hosts.HOSTS:
                try:
                    hosts.super_bowl_field(self._bundle(host["source"] + "dd.iff"), host, None)
                except Exception:
                    pass        # no marks given: only the first step is of interest here
        self.assertEqual(prefixes, [h["source"] for h in hosts.HOSTS])
        self.assertTrue(set(prefixes) <= set(pfa.VENUES))

    def test_a_super_bowl_host_gets_its_conference_pair_back(self):
        after, _ = pfa.apply_bundle(self._bundle("s28dd.iff"), prefix="s28")
        rec, decoded = mm._scene(after, mm.bundle_scenes(after)["field"])
        out = bytearray(decoded)
        self.assertTrue(pfa.restore_conference_name(out, rec, "s28"))
        self.assertTrue({"AFC_shield", "NFC_shield"} <= {m["name"] for m in rec["materials"]})
        self.assertEqual(len(self._quads(rec, bytes(out), "NFC_shield")), 2)

    def test_bench_ground_is_turf_or_the_clubs_mat(self):
        """The brown 2004 bench mat is gone: clear at a turf home, the measured colour at a mat home; only its palette and the
        yellow line's colour move."""
        for prefix in ("s12", "s05", "s22"):
            system, rec, decoded = self._dry_day(prefix)
            out = bytearray(decoded)
            pfa.paint_bench_ground(out, rec, prefix)
            row = mm.texture_rows(rec)[pfa.BENCH_MAT]
            at = system + row["palette_offset"]
            line = next(m for m in rec["materials"] if m["name"] == pfa.YELLOW_LINE)["record_offset"] + 0x18
            self.assertEqual(bytes(out[line:line + 4]), bytes(pfa.YELLOW_2026[::-1]) + b"\xff")
            moved = [i for i in range(len(out)) if out[i] != decoded[i]]
            self.assertTrue(all(at <= i < at + 1024 or line <= i < line + 4 for i in moved), prefix)
            seen = mm.read_p8(bytes(out), system, row)[0]
            colour = pfa.BENCH_MATS_2026.get(prefix)
            if colour is None:
                self.assertEqual(int(seen[..., 3].max()), 0)
            else:
                self.assertEqual(int(seen[..., 3].min()), 255)
                self.assertLess(np.abs(seen[..., :3].reshape(-1, 3).mean(0) - colour).max(), 1.0)
            again = bytearray(out)
            pfa.paint_bench_ground(again, rec, prefix)
            self.assertEqual(again, out)


if __name__ == "__main__":
    unittest.main()
