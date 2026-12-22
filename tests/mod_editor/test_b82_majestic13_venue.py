"""Majestic 13 venue step (beta 81, route B): stadium row 48, the menu picture and the clubs' end zones.

The row, picture and end-zone functions are pure and are run here on the retail disc's own bytes
(``NFL2K5_RETAIL_XISO``; skipped when it is not set). The comparison with the test disc that was checked in the game
needs ``B82_MAJESTIC13_COMBO`` (that disc) and ``B82_MAJESTIC13_COMBO_BASE`` (the build it was made from).
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_majestic13_model as model
from mod_editor.core import nfl2k5_majestic13_venue as venue
from mod_editor.core import nfl2k5_modern_metlife as ml
from mod_editor.core import nfl2k5_roster_records as rr

RETAIL = os.environ.get("NFL2K5_RETAIL_XISO", "")
COMBO = os.environ.get("B82_MAJESTIC13_COMBO", "")
COMBO_BASE = os.environ.get("B82_MAJESTIC13_COMBO_BASE", "")
HEADER = rr.RESOURCE_HEADER_SIZE


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def _package(path, name):
    with ml._outer_image()(str(path)) as archive:
        by_id = {e.name_id: e for e in archive.entries}
        e = by_id[ml.name_id(name)]
        return archive.read(e.virtual_offset, e.size)


def _end_zone_pictures(package):
    """{name: (palette indices, palette B G R A)} of the end-zone pictures of one package, decoded."""
    tx = ml._tools()[0]
    out = {}
    for c in tx.parse_chunks(package, allow_trailing=True):
        if c.kind != "TXTR":
            continue
        decoded, _ = tx.decode_chunk(package, c)
        t = tx.parse_texture(decoded, c)
        if (t.name or "").startswith("endzone_"):
            base = c.system_bytes
            pixels = bytes(decoded[base + t.pixel_offset:base + t.pixel_offset + t.width * t.height])
            palette = bytes(decoded[base + t.palette_offset:base + t.palette_offset + 1024])
            out[t.name] = (pixels, palette)
    return out


class Constants(unittest.TestCase):
    def test_the_new_strings_have_the_retail_lengths(self):
        for key, text in venue.RETAIL_STRINGS.items():
            self.assertEqual(len(venue.VENUE_STRINGS[key]), len(text), key)
        self.assertEqual(venue.VENUE_STRINGS["name"], "Majestic 13")
        self.assertEqual(venue.VENUE_STRINGS["display_name"], "Majestic 13")
        self.assertEqual(venue.VENUE_STRINGS["secondary_label"], venue.RETAIL_STRINGS["secondary_label"])

    def test_the_code_loads_the_neutral_site_packages_and_is_never_a_crib_unlock(self):
        # 0x62D68: second character '4', third not '8'; the Crib's unlock table lists these nine codes
        self.assertEqual((venue.CODE[1], venue.CODE[2] != "8"), ("4", True))
        self.assertNotIn(venue.CODE, ("s39", "s48", "s40", "s41", "s42", "s43", "s44", "s45", "s36"))
        self.assertEqual(venue.BUNDLE_NAMES, tuple(f"s49{t}{w}.iff" for t in "dan" for w in "drs"))

    def test_the_end_zone_cut_names_the_32_clubs(self):
        names = venue.end_zone_names()
        self.assertEqual(len(names), 128)
        self.assertEqual(len(set(names)), 128)
        self.assertIn("37hds.iff", names)            # Houston is team 37
        self.assertIn("30ars.iff", names)
        self.assertNotIn("31hds.iff", names)         # 31 is not a club
        self.assertEqual(venue.CLUBS, tuple(range(31)) + (37,))

    def test_the_dome_climate(self):
        self.assertEqual(struct.unpack("<21f", venue.DOME_CLIMATE), (70.0,) * 7 + (0.0,) * 14)
        self.assertEqual(venue.NUMBER_AT - venue.CLIMATE_AT, len(venue.DOME_CLIMATE))


class Picture(unittest.TestCase):
    def test_the_picture_in_the_repo_encodes_to_the_verified_bytes(self):
        video = venue.picture_bytes()
        self.assertEqual(len(video), venue.VIDEO)
        self.assertEqual(sha(video), venue.PICTURE_SHA256)
        palette = video[venue.PICTURE_W * venue.PICTURE_H:]
        self.assertEqual(len(palette), 1024)
        self.assertEqual(set(palette[3::4]), {255})

    def test_the_picture_is_listed_with_its_source(self):
        sources = json.loads((model.DATA_DIR / "SOURCES.json").read_text(encoding="utf-8"))
        rows = [row for row in sources["sources"] if row.get("file") == venue.PICTURE_FILE.name]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["video_sha256"], venue.PICTURE_SHA256)


@unittest.skipUnless(RETAIL and Path(RETAIL).is_file(), "NFL2K5_RETAIL_XISO not set")
class RetailRow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rost = venue._read_rost(RETAIL)
        cls.body = cls.rost[HEADER:]
        cls.after, cls.receipt = venue.rost_row(cls.rost)

    def test_retail_row_48_is_alien_arena(self):
        facts = venue.row_facts(self.body)
        self.assertEqual(facts["strings"], venue.RETAIL_STRINGS)
        self.assertEqual((facts["capacity"], facts["roof"], facts["surface"], facts["number"], facts["dome_climate"]),
                         (venue.RETAIL_CAPACITY, 1, 0, venue.NUMBER, True))
        self.assertEqual(venue.row_state(self.body), "retail")

    def test_the_row_becomes_majestic_13(self):
        body = self.after[HEADER:]
        facts = venue.row_facts(body)
        self.assertEqual(facts["strings"], venue.VENUE_STRINGS)
        self.assertEqual((facts["capacity"], facts["roof"], facts["surface"], facts["number"], facts["dome_climate"]),
                         (150_000, 1, 0, 51, True))
        self.assertEqual(venue.row_state(body), "applied")
        self.assertEqual(self.receipt["state"], "applied")

    def test_only_the_row_and_its_own_strings_change(self):
        self.assertEqual(len(self.after), len(self.rost))
        changed = [i - HEADER for i, (a, b) in enumerate(zip(self.rost, self.after)) if a != b]
        offset = venue.row_facts(self.body)["offset"]
        start, end = self.receipt["block"]
        self.assertTrue(changed)
        for i in changed:
            self.assertTrue(offset <= i < offset + 0x80 or start <= i < end, hex(i))
        # in the record itself only the capacity word changes: no pointer moves
        self.assertEqual({i - offset for i in changed if offset <= i < offset + 0x80} - {4, 5, 6, 7}, set())
        self.assertEqual(self.receipt["changed_bytes"], len(changed))

    def test_every_other_row_keeps_its_strings_and_the_dome_rows_keep_s51(self):
        before, after = ml._stadium_records(self.body), ml._stadium_records(self.after[HEADER:])
        self.assertEqual(len(before), 82)
        self.assertEqual(len(after), 82)
        for index, ((o1, f1), (o2, f2)) in enumerate(zip(before, after)):
            self.assertEqual(o1, o2)
            if index != venue.ROW_INDEX:
                self.assertEqual(f1, f2, index)
                self.assertEqual(self.body[o1:o1 + 0x80], self.after[HEADER + o1:HEADER + o1 + 0x80], index)
        self.assertEqual([(after[i][1]["name"][1], after[i][1]["asset_code"][1]) for i in (58, 68)],
                         [("Dragon Dome", "s51"), ("Firecracker Dome", "s51")])
        codes = [f["asset_code"][1] for _o, f in after]
        self.assertEqual(codes.count("s49"), 1)
        self.assertEqual(codes.count("s51"), 2)
        self.assertEqual(codes.count("s44"), 1)       # the fifth franchise Super Bowl site is not taken over

    def test_a_second_pass_changes_nothing(self):
        again, receipt = venue.rost_row(self.after)
        self.assertEqual(again, self.after)
        self.assertEqual(receipt["state"], "already_applied")

    def test_a_weather_plan_that_opened_the_roof_is_put_back(self):
        body = bytearray(self.body)
        offset = venue.row_facts(body)["offset"]
        struct.pack_into("<I", body, offset + venue.ROOF_AT, 0)
        struct.pack_into("<I", body, offset + venue.SURFACE_AT, 1)
        struct.pack_into("<f", body, offset + venue.CLIMATE_AT + 0x1C, 35.0)      # a chance of rain
        self.assertEqual(venue.row_state(body), "retail")
        after, _receipt = venue.rost_row(self.rost[:HEADER] + bytes(body))
        self.assertEqual(after, self.after)

    def test_a_foreign_row_is_refused(self):
        body = bytearray(self.body)
        target = ml._stadium_records(bytes(body))[venue.ROW_INDEX][1]["name"][0]
        body[target:target + 2] = "X".encode("utf-16le")                           # "Xlien Arena"
        self.assertEqual(venue.row_state(body), "foreign")
        with self.assertRaises(venue.Majestic13VenueError):
            venue.rost_row(self.rost[:HEADER] + bytes(body))
        other = bytearray(self.body)
        struct.pack_into("<I", other, venue.row_facts(other)["offset"] + venue.NUMBER_AT, 52)
        self.assertEqual(venue.row_state(other), "foreign")

    def test_a_disc_that_already_has_the_code_is_refused(self):
        body = bytearray(self.body)
        target = ml._stadium_records(bytes(body))[58][1]["asset_code"][0]           # Dragon Dome's code
        body[target:target + 6] = "s49".encode("utf-16le")
        with self.assertRaises(venue.Majestic13VenueError):
            venue.rost_row(self.rost[:HEADER] + bytes(body))

    def test_the_retail_disc_reads_retail(self):
        self.assertEqual(venue.picture_state(RETAIL), "retail")
        self.assertEqual(venue.bundles_present(RETAIL), 0)
        self.assertEqual(venue.status(RETAIL), "retail")


@unittest.skipUnless(RETAIL and Path(RETAIL).is_file(), "NFL2K5_RETAIL_XISO not set")
class RetailEndZones(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = _package(RETAIL, "09hds.iff")                                # the Lions at a neutral site
        cls.cut, cls.report = venue.cut_end_zones(cls.package)

    def test_three_pictures_are_cut_and_the_package_keeps_its_size(self):
        self.assertEqual(len(self.cut), len(self.package))
        self.assertNotEqual(self.cut, self.package)
        self.assertEqual(sorted(row["texture"] for row in self.report),
                         ["endzone_south_left", "endzone_south_middle", "endzone_south_right"])
        self.assertEqual({row["state"] for row in self.report}, {"cut"})
        for row in self.report:
            self.assertTrue(0.2 < row["background_share"] < 0.98, row)

    def test_only_palette_alpha_changes(self):
        before, after = _end_zone_pictures(self.package), _end_zone_pictures(self.cut)
        self.assertEqual(sorted(before), sorted(after))
        for name in before:
            self.assertEqual(before[name][0], after[name][0], name)                # every pixel
            old, new = before[name][1], after[name][1]
            self.assertEqual([old[i] for i in range(1024) if i % 4 != 3], [new[i] for i in range(1024) if i % 4 != 3])
            alphas = set(new[3::4])
            self.assertTrue(alphas <= {venue.BACKGROUND_ALPHA, (venue.BACKGROUND_ALPHA + 255) // 2, 255} | set(old[3::4]))
            self.assertIn(venue.BACKGROUND_ALPHA, alphas)
            self.assertIn(255, alphas)

    def test_everything_else_in_the_package_keeps_its_bytes(self):
        tx = ml._tools()[0]
        names = set()
        for c, d in zip(tx.parse_chunks(self.package, allow_trailing=True), tx.parse_chunks(self.cut, allow_trailing=True)):
            self.assertEqual((c.kind, c.offset, c.stored_size), (d.kind, d.offset, d.stored_size))
            if self.package[c.offset:c.end_offset] != self.cut[d.offset:d.end_offset]:
                decoded, _ = tx.decode_chunk(self.cut, d)
                names.add(tx.parse_texture(decoded, d).name)
        self.assertEqual(names, {"endzone_south_left", "endzone_south_middle", "endzone_south_right"})

    def test_a_second_cut_changes_nothing(self):
        again, report = venue.cut_end_zones(self.cut)
        self.assertEqual(again, self.cut)
        self.assertEqual({row["state"] for row in report}, {"already_cut"})

    def test_a_package_without_end_zones_is_left_alone(self):
        bundle = _package(RETAIL, "s51dd.iff")
        again, report = venue.cut_end_zones(bundle)
        self.assertEqual(again, bundle)
        self.assertEqual(report, [])


@unittest.skipUnless(COMBO and COMBO_BASE and Path(COMBO).is_file() and Path(COMBO_BASE).is_file(),
                     "B82_MAJESTIC13_COMBO and B82_MAJESTIC13_COMBO_BASE not set")
class VerifiedTestDisc(unittest.TestCase):
    """The same bytes as the test disc that was checked in the game (venue record s44 there, s49 here)."""

    def test_the_end_zone_cut_gives_the_test_disc_packages(self):
        for name in ("00hds.iff", "09ads.iff", "16hrs.iff", "30ars.iff"):
            cut, _report = venue.cut_end_zones(_package(COMBO_BASE, name))
            self.assertEqual(sha(cut), sha(_package(COMBO, name)), name)

    def test_the_picture_is_the_test_disc_picture(self):
        import zlib
        with ml._outer_image()(COMBO) as archive:
            by_id = {e.name_id: e for e in archive.entries}
            index_entry = by_id[ml.name_id(venue.SHOTS_INDEX)]
            index = archive.read(index_entry.virtual_offset, index_entry.size)
            count, slot = struct.unpack_from("<II", index, 0x60)
            hashes = list(struct.unpack_from(f"<{count}I", index, 0x68))
            at = by_id[ml.name_id(venue.SHOTS_DATA)].virtual_offset + slot * hashes.index(
                zlib.crc32("stadium_s44".encode("utf-16le")) & 0xFFFFFFFF)
            self.assertEqual(archive.read(at + venue.VIDEO_AT, venue.VIDEO), venue.picture_bytes())

    def test_the_nine_bundles_are_the_test_disc_bundles(self):
        pinned = model.pins()["variants"]
        for variant in model.VARIANTS:
            self.assertEqual(sha(_package(COMBO, f"s44{variant}.iff")), pinned[variant]["output_sha256"], variant)

    def test_the_row_words_are_the_test_disc_row_words(self):
        after, _receipt = venue.rost_row(venue._read_rost(COMBO_BASE))
        mine = venue.row_facts(after[HEADER:])
        records = {f["asset_code"][1]: (o, f) for o, f in ml._stadium_records(venue._read_rost(COMBO)[HEADER:])}
        offset, fields = records["s44"]
        body = venue._read_rost(COMBO)[HEADER:]
        self.assertEqual((fields["name"][1], fields["display_name"][1], fields["location"][1]),
                         (mine["strings"]["name"], mine["strings"]["display_name"], mine["strings"]["location"]))
        for at in (venue.CAPACITY_AT, venue.ROOF_AT, venue.SURFACE_AT):
            self.assertEqual(struct.unpack_from("<I", body, offset + at)[0],
                             struct.unpack_from("<I", after, HEADER + mine["offset"] + at)[0], hex(at))
        self.assertEqual(body[offset + venue.CLIMATE_AT:offset + venue.NUMBER_AT], venue.DOME_CLIMATE)


if __name__ == "__main__":
    unittest.main()
