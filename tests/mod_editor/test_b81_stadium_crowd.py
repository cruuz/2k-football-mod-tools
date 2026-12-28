"""b81 light: the crowd's club colours: packing plans, dyes and one real package (skipped without a retail disc)."""
import os
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from mod_editor.core import nfl2k5_modern_metlife as ml
from mod_editor.core import nfl2k5_stadium_crowd as sc

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", ""))


class Plans(unittest.TestCase):
    def test_nothing_of_the_strips_ships(self):
        self.assertEqual([p.name for p in sorted(sc.DATA_DIR.iterdir())], ["colours.json"])

    @staticmethod
    def strip():
        """(header, one class a texel) with short, long, near and far repeats."""
        rng = np.random.default_rng(4)
        kinds = np.concatenate([rng.integers(0, 9, 700), np.zeros(90, int), rng.integers(0, 3, 900), rng.integers(0, 70000, 1200)])
        head = bytes(rng.integers(0, 3, 60).astype(np.uint8)) + bytes(30) + bytes(rng.integers(0, 256, 38).astype(np.uint8))
        return head, np.concatenate([kinds, kinds[200:900], kinds[1700:2100], kinds[:300]])

    @staticmethod
    def as_ids(head, kinds):
        return np.concatenate([np.frombuffer(head, np.uint8).astype(int), 256 + np.stack([kinds * 2, kinds * 2 + 1], 1).reshape(-1)])

    def test_the_parse_reads_back_and_never_overlaps(self):
        head, kinds = self.strip()
        ids = self.as_ids(head, kinds).tolist()
        far, step = sc.parse(head, kinds)
        out, at = [], 0
        while at < len(ids):
            k = step[at]
            if k == 1:
                out.append(ids[at])
            else:
                self.assertTrue(3 <= k <= min(sc.LONGEST, far[at]) and far[at] <= min(at, sc.WINDOW))
                out += out[at - far[at]:at - far[at] + k]
            at += k
        self.assertEqual(out, ids)

    def test_the_search_finds_what_a_search_over_every_byte_finds(self):
        for head, kinds in (self.strip(), (b"", np.arange(5)), (b"ab", np.array([7, 7, 7, 7, 7, 7])), (bytes(40), np.array([3]))):
            ids = self.as_ids(head, kinds)
            far, long = np.zeros(len(ids), int), np.zeros(len(ids), int)
            for d in range(3, min(sc.WINDOW, len(ids) - 1) + 1):              # plainly: every distance, every byte
                run = 0
                same = ids[d:] == ids[:-d]
                for at in range(len(same) - 1, -1, -1):
                    run = run + 1 if same[at] else 0
                    size = min(run, sc.LONGEST, d)
                    if size >= 3 and size > long[at + d]:
                        long[at + d], far[at + d] = size, d
            got_far, got_long = sc.copies_of(np.frombuffer(head, np.uint8), kinds)
            self.assertEqual(got_long.tolist(), long.tolist())
            self.assertEqual(got_far.tolist(), far.tolist())

    def test_a_picture_that_does_not_repeat_is_refused(self):
        plan = sc.layout(np.array([0xFFFF] * 4 + [4 | (0 << 12)], np.uint16))     # four literals, then three bytes again
        span = bytes(32) + (7).to_bytes(4, "little") + b"\1\0\0\0" + bytes([12]) + bytes(20)
        self.assertIsNone(sc.pack(span, b"abcdxyz", plan))
        self.assertEqual(len(sc.pack(span, b"abcdabc", plan)), len(span))

    def test_every_club_has_readable_cloth(self):
        for club, row in sc.colours().items():
            for key in ("first", "second"):
                if row.get(key):
                    self.assertGreaterEqual(sc.cloth(row[key]).max(), 56, f"{club} {key}")


@unittest.skipUnless(RETAIL.is_file(), "no retail disc")
class Packages(unittest.TestCase):
    def test_two_clubs_read_back_as_painted(self):
        with ml._outer_image()(str(RETAIL)) as archive:
            ids = {e.name_id: e for e in archive.entries}

            def read(name):
                e = ids[ml.name_id(name)]
                return archive.read(e.virtual_offset, e.size)
            masters, labels = sc.masters_from(read), sc.labels_from(read)     # checked against their SHA-256 inside
            names = ("15hdn.iff", "19hrn.iff")
            told = []
            with mock.patch("mod_editor.core.nfl2k5_late_steps.StepCache.open", return_value=None):
                plans = sc.plans_for([(name, read(name)) for name in names], masters, labels, progress=lambda *row: told.append(row))
            self.assertTrue(told and all(0 <= done < total for _m, done, total in told))
            self.assertRegex(told[0][0], r"^Preparing the crowds, 1 of \d+")
            for (strip, stored), (steps, plan) in plans.items():
                with self.subTest(strip=strip, stored=stored):
                    self.assertIn(steps, sc.SHADES)
                    self.assertLessEqual(plan["total"], stored)
                    self.assertTrue((plan["distance"] >= plan["length"]).all())   # the game copies backwards
                    self.assertTrue((plan["distance"] <= plan["start"]).all())
                    self.assertEqual(len(plan["of"]) + int(plan["length"].sum()), plan["decoded"])
            for name in names:
                before = read(name)
                after, _receipt = sc.crowd_bundle(before, name, masters, labels, plans)
                self.assertEqual(len(after), len(before))
                for person, (chunk, _decoded, _at, texels) in sc.strips(after).items():
                    steps, _plan = plans[name[3] + person, chunk.stored_size]
                    want = sc.paint(masters[name[3]][person], labels[name[3] + person], name[:2], person, steps)
                    self.assertEqual(texels.tobytes(), want.tobytes(), f"{name} {person}")
                again, _receipt = sc.crowd_bundle(after, name, masters, labels, plans)
                self.assertEqual(again, after)

    def test_empty_seats_have_the_colour_of_todays_stands(self):
        """Eight clubs' empty seats had another colour than their stands; they take another club's, nothing else moves."""
        with ml._outer_image()(str(RETAIL)) as archive:
            ids = {e.name_id: e for e in archive.entries}

            def read(name):
                e = ids[ml.name_id(name)]
                return archive.read(e.virtual_offset, e.size)

            def colour(data):
                _chunk, decoded, at = sc.seat_of(data)
                v = np.frombuffer(decoded, "<u2", offset=at)
                return np.median(sc.rgb_of(v[v >= 0x8000]), 0)
            seats = sc.seats_from(read)
            for club in sc.SEATS_FROM:
                for kind in ("hdn", "hrn", "hds", "hrs"):
                    name = f"{club}{kind}.iff"
                    with self.subTest(name=name):
                        before = read(name)
                        after, state = sc.reseat(before, name, seats)
                        self.assertEqual((state, len(after)), ("applied", len(before)))
                        self.assertEqual(sc.reseat(after, name, seats), (after, "applied"))
                        chunk = sc.seat_of(before)[0]
                        end = chunk.offset + 32 + chunk.stored_size
                        self.assertEqual((after[:chunk.offset], after[end:]), (before[:chunk.offset], before[end:]))
                        red, green, blue = colour(after)
                        if club == "01":
                            self.assertGreater(red, 1.6 * max(green, blue))
                        elif club == "14":
                            self.assertGreater(min(green, blue), 1.6 * red)
                        elif club == "26":
                            self.assertGreater(blue, 1.4 * max(red, green))
                        else:
                            self.assertLess(max(red, green, blue) - min(red, green, blue), 14)
            for name in ("00hdn.iff", "01ads.iff"):                               # right already; a visitors' package
                data = read(name)
                self.assertEqual(sc.reseat(data, name, seats), (data, "not needed"))

    def test_no_club_is_busier_than_the_original(self):
        """Light spread, steps between neighbouring texels and colour strength of all 32 crowds, in warm clothes and in
        coats, from the close picture down to the copy the far stands show, against the same club on the user's disc."""
        with ml._outer_image()(str(RETAIL)) as archive:
            ids = {e.name_id: e for e in archive.entries}

            def read(name):
                e = ids[ml.name_id(name)]
                return archive.read(e.virtual_offset, e.size)
            masters, labels = sc.masters_from(read), sc.labels_from(read)
            self.assertEqual(len(sc.colours()), 32)
            for club in sorted(sc.colours()):
                for weather, strips in masters.items():
                    name = f"{club}h{weather}n.iff"
                    original = sc.busyness({person: row[3] for person, row in sc.strips(read(name)).items()})
                    ours = sc.busyness({person: sc.paint(strip, labels[weather + person], club, person)
                                        for person, strip in strips.items()})
                    self.assertEqual(sc.too_busy(ours, original), [], name)

    def test_seats_behind_the_people_stay_quiet(self):
        """A loud seat picture comes down to the original's range; pixels, sizes and everything else stay."""
        from mod_editor.core import nfl2k5_stadium_light as light
        with ml._outer_image()(str(RETAIL)) as archive:
            e = {e.name_id: e for e in archive.entries}[ml.name_id("s15dd.iff")]
            data = archive.read(e.virtual_offset, e.size)
        chunk = ml.bundle_scenes(data)["stadium"]
        rec, decoded = ml._scene(data, chunk)
        at = next(rec["embedded_textures"][m["texture_index"]] for m in rec["materials"] if m["name"] == "seat01")
        at = rec["system_bytes"] + at["palette_offset"]
        loud = np.frombuffer(bytes(decoded), np.uint8).copy()
        colours = loud[at:at + 1024].reshape(256, 4)
        colours[:, :3] = np.clip(colours[:, :3] * np.array([.9, 1.4, 2.4]), 0, 255)
        quiet = light.quiet_seats(rec, loud.tobytes())
        changed = np.flatnonzero(np.frombuffer(quiet, np.uint8) != loud)
        self.assertTrue(len(changed) and changed.min() >= at and changed.max() < at + 1024)
        for _names, mean, spread, strength in light.seat_pictures(rec, quiet):
            self.assertLessEqual(mean, light.SEAT_MEAN + 1)
            self.assertLessEqual(spread, light.SEAT_SPREAD + 1)
            self.assertLessEqual(strength, light.SEAT_COLOUR + 1)
        self.assertEqual(light.quiet_seats(rec, quiet), quiet)                       # a second pass does nothing

    def test_stands_light_stays_in_the_originals_range(self):
        """Every home's stands by day, in the afternoon and at night: whatever light is stored, people and the seats behind
        them come out no brighter than the original's, people at night no darker, and nobody is tinted by a painted wall."""
        from mod_editor.core import nfl2k5_stadium_light as light
        homes, rng = 0, np.random.default_rng(3)
        with ml._outer_image()(str(RETAIL)) as archive:
            ids = {e.name_id: e for e in archive.entries}
            for venue, row in sorted(light.venues()["venues"].items()):
                for time in "dan":
                    e = ids.get(ml.name_id(f"{venue}{time}d.iff"))
                    if e is None:
                        continue
                    data = archive.read(e.virtual_offset, e.size)
                    chunk = ml.bundle_scenes(data)["stadium"]
                    rec, decoded = ml._scene(data, chunk)
                    parts = light.stands(chunk, rec, light.quiet_seats(rec, decoded))
                    people, seats, steps, _cloth = parts
                    if not people.any():
                        continue
                    homes += time == "d"
                    for level in (70, 250):                              # far too dark, far too bright, a third of it in red light
                        rgb = np.full((len(people), 3), level, np.uint8)
                        rgb[rng.random(len(rgb)) < .3] = level, level * .6, level * .7
                        out = light.settle(rgb, parts, time, row["roof"] == "open" and time != "n")
                        lit, seat = light.stand_light(out, parts)
                        self.assertLessEqual(lit, light.PEOPLE_LIGHT[time][1] + 1, venue + time)
                        self.assertGreaterEqual(lit, light.PEOPLE_LIGHT[time][0] - 1, venue + time)
                        self.assertLessEqual(seat or 0, light.SEAT_LIGHT[time] + 1, venue + time)
                        some = out[people].astype(float)
                        tone = some / (some @ np.array([.3, .59, .11]))[:, None]
                        self.assertLess(np.abs(tone - np.median(tone, 0)).max(), light.STAND_TINT + .03, venue + time)
                        if row["roof"] == "open" and time == "d":              # sun and shade as measured in the running game
                            two = np.full((len(people), 3), 255, np.uint8)
                            two[np.flatnonzero(people)[::3]] = 177
                            two = light.settle(two, parts, time, True)[people]
                            self.assertEqual((two.min(), two.max()), (191, 230), venue)
                        rest = ~(people | seats | steps)
                        self.assertTrue((out[rest] == rgb[rest]).all())
        self.assertGreaterEqual(homes, 30)

    def test_no_green_cloth_where_the_club_wears_none(self):
        with ml._outer_image()(str(RETAIL)) as archive:
            ids = {e.name_id: e for e in archive.entries}

            def read(name):
                e = ids[ml.name_id(name)]
                return archive.read(e.virtual_offset, e.size)
            masters, labels = sc.masters_from(read), sc.labels_from(read)
        for club in sorted(set(sc.colours()) - {"10", "19", "21", "26"}):          # Green Bay, Jets, Philadelphia, Seattle
            for person, strip in masters["d"].items():
                label = labels["d" + person]
                r, g, b = np.clip(sc.rgb_of(sc.paint(strip, label, club, person)) * 1.081 - 20.7, 0, 255).T    # as on screen
                green = (label != sc.KEEP) & (g > r + 4) & (g > b + 12) & (g > 40)
                self.assertFalse(green.any(), f"{club} {person}")

    def test_only_the_mustard_sky_changes(self):
        import numpy as np
        from mod_editor.core import nfl2k5_stadium_light as light
        with ml._outer_image()(str(RETAIL)) as archive:
            ids = {e.name_id: e for e in archive.entries}

            def read(name):
                e = ids[ml.name_id(name)]
                return archive.read(e.virtual_offset, e.size)
            green_bay = read("s10ad.iff")
            after, state = light.calm_bundle_sky(green_bay)
            self.assertEqual((state, len(after)), ("calmed", len(green_bay)))
            self.assertEqual(light.calm_bundle_sky(after), (after, "kept"))          # a second pass does nothing
            for name in ("s03ad.iff", "s10dd.iff"):
                self.assertEqual(light.calm_bundle_sky(read(name)), (read(name), "kept"))
        blue = np.array([[97., 138, 188]])
        self.assertTrue((abs(light.calm_sky(blue) - blue) < 1).all())
        r, _g, b = light.calm_sky(np.array([[190., 137, 30]]))[0]
        self.assertTrue(.15 < (r - b) / r < .33)                                     # today .84: a quarter to a third of it


if __name__ == "__main__":
    unittest.main()
