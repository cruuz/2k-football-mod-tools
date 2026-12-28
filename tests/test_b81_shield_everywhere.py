"""Today's NFL shield in the places that still showed the one of 2004 (nfl2k5_shield_everywhere)."""
import hashlib
import os
import re
import struct
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_modern_venues_2026 as venues  # noqa: E402
from mod_editor.core import nfl2k5_shield_everywhere as shield  # noqa: E402
from mod_editor.core.nfl2k5_historic_styles import name_id  # noqa: E402

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", ROOT / "ESPN NFL 2K5 (USA).xiso.iso"))


class Table(unittest.TestCase):
    def test_the_table_and_the_picture_agree(self):
        self.assertTrue(shield.available())
        document = shield.table()
        planes = shield.art(document)
        self.assertEqual(set(planes), set(document["pictures"]))
        for key, p in document["pictures"].items():
            numbers, written = planes[key]
            self.assertEqual(len(numbers), sum(w * h for w, h in shield.levels(p)), key)
            self.assertTrue(written.any(), key)
            self.assertNotEqual(p["old"], p["new"], key)
        for places in document["files"].values():
            for keys in places.values():
                self.assertTrue(set(keys) <= set(planes))

    def test_the_sideline_gear_of_every_home_is_in_the_table(self):
        """Coolers, barrels, cups, towels and headset stands of all 32 homes in all nine files; this gear only in stadium files."""
        document = shield.table()
        gear = {k: p for k, p in document["pictures"].items() if k.startswith("gear_") and not k.startswith("gear_cut")}
        self.assertEqual(len(gear), 97)
        # Tampa in the snow, and h49, the Super Bowl there
        self.assertEqual(sum("gear_snowbox27_1" in keys for places in document["files"].values() for keys in places.values()), 6)
        self.assertEqual({p["format"] for p in gear.values()}, {shield.P8})
        self.assertTrue(all(len(p["colours"]) == 2 and p["colours"][0] != p["colours"][1] for p in gear.values()))
        for places in document["files"].values():                    # two of one resource are never the same by colour
            for keys in places.values():
                known = [gear[k]["colours"][0] for k in keys if k in gear]
                self.assertEqual(len(known), len(set(known)))
        homes = [f"s{n:02d}" for n in (*range(31), 37)]
        names = {str(name_id(f"{l}{n:02d}{t}{w}.iff")) for l in "sh" for n in range(60) for t in "dan" for w in "drs"}
        for home in homes:
            for code in venues.CODES:
                keys = {k.split("_")[1] for keys in document["files"][str(name_id(f"{home}{code}.iff"))].values() for k in keys if k in gear}
                self.assertTrue(keys & {"towels", "towels2"}, home + code)
                if home != "s25":                                    # Levi's Stadium has no drinks at its benches
                    self.assertTrue(keys & {"cooler", "jug"}, home + code)
        for name, places in document["files"].items():
            if any(k in gear for keys in places.values() for k in keys):
                self.assertIn(name, names)
        # the stadiums of the coming Super Bowls are copies of homes with files of their own
        hosts = [document["files"][str(name_id(f"h{n}{t}{w}.iff"))] for n in (*range(40, 48), 49) for t in "dan" for w in "drs"]
        self.assertEqual(sum(k in gear for places in hosts for keys in places.values() for k in keys), 420)

    def test_the_drinks_gear_of_the_close_up_scenes_is_in_the_table(self):
        """The scenes at the bench bring their own box, barrel and towel, in files of no stadium (seen in New Orleans, 12/24)."""
        document = shield.table()
        cut = {k: p for k, p in document["pictures"].items() if k.startswith("gear_cut")}
        # 12/24: the drinking cups beside the barrel, the headsets' case, the bike, Tampa's sign, the winner's Lombardi trophy,
        # the Reference Guide's cover and the headset of the two free coach models as well; 12/25: and of Belichick (c76) and
        # Reid (c81) in the historic moments, who also coach in games after MOTOROLA left the headsets. The 32 coaches' headsets, the
        # fans' cups and the player card belong to their own steps (their files are pinned there)
        self.assertEqual(sorted(cut), ["gear_cutbike_1", "gear_cutbook_1", "gear_cutbox64_1", "gear_cutbox_1", "gear_cutcase_1",
                                       "gear_cutcooler_1", "gear_cutcooler_2", "gear_cutcooler_3", "gear_cutcup_1",
                                       "gear_cuthead_1", "gear_cutjug_1", "gear_cutjug_2", "gear_cutsigns_1", "gear_cuttowel_1",
                                       "gear_cuttowel_2", "gear_cuttrophy_1"])
        self.assertTrue(all(len(p["colours"]) == 2 and p["colours"][0] != p["colours"][1] for p in cut.values()))
        stadiums = {str(name_id(f"{l}{n:02d}{t}{w}.iff")) for l in "sa" for n in range(100) for t in "dan" for w in "drs"}
        found = [(name, k) for name, places in document["files"].items() for keys in places.values() for k in keys if k in cut]
        self.assertEqual((len(found), len({name for name, _k in found})), (682, 208))
        self.assertFalse({name for name, _k in found} & stadiums)

    def test_the_new_goal_post_pads_are_in_every_time_and_weather(self):
        document = shield.table()
        for code, group in (("s45", "pad_superbowl"), ("s23", "pad_rams"), ("s24", "pad_chargers")):
            for t in "dan":
                for w, weather in (("d", "dry"), ("r", "rain"), ("s", "snow")):
                    places = document["files"][str(name_id(f"{code}{t}{w}.iff"))].values()
                    pads = [k for keys in places for k in keys if k.startswith("pad_")]
                    self.assertEqual(set(pads), {f"{group}_{weather}"}, code + t + w)
                    self.assertGreaterEqual(len(pads), 2)                                    # both ends

    def test_the_sofi_pads_stay_out_of_a_disc_with_the_old_buildings(self):
        from types import SimpleNamespace
        from mod_editor.core import nfl2k5_modern_metlife as mm
        document = shield.table()
        entries = [SimpleNamespace(name_id=name_id(n + ".iff"), size=8, table_index=i) for i, n in enumerate(("s23dd", "s24nr", "s45dd"))]
        entries.append(SimpleNamespace(name_id=1, size=64, table_index=mm.ROST_OUTER_INDEX))
        disc = SimpleNamespace(archive_entries=entries, read_entry_range=lambda *_a: bytes(64))

        def pads(rams, chargers):
            records = [(0, {"asset_code": (0, "s23"), "name": (0, rams)}), (1, {"asset_code": (0, "s24"), "name": (0, chargers)})]
            with mock.patch.object(mm, "_stadium_records", lambda _body: records):
                rows = shield._rows(disc, document)
            self.assertEqual(len(rows), 3)                                                   # the rest of the files stays
            return {k for _e, places in rows for _c, keys in places for k in keys if k.startswith("pad_")}

        self.assertEqual(pads("SoFi Stadium", "SoFi Stadium"), {"pad_rams_dry", "pad_chargers_rain", "pad_superbowl_dry"})
        self.assertEqual(pads("Edward Jones Dome", "Qualcomm Stadium"), {"pad_superbowl_dry"})
        self.assertEqual(pads("SoFi Stadium", "Qualcomm Stadium"), {"pad_rams_dry", "pad_superbowl_dry"})

    def test_games_of_the_seasons_up_to_2007_are_not_in_the_table(self):
        files = shield.table()["files"]
        for index in (*range(27), 31, 32, 33):
            for time in "dan":
                for weather in "drs":
                    self.assertNotIn(str(venues.name_id(f"a{index:02d}{time}{weather}.iff")), files)

    def test_a_picture_is_found_by_what_it_shows_and_a_painted_one_stays(self):
        import hashlib
        import numpy as np
        w, h, system = 16, 8, 64
        rng = np.random.default_rng(3)
        pixels, colours = rng.integers(0, 256, w * h, np.uint8), rng.integers(0, 256, 1024, np.uint8)
        head = bytearray(system)
        struct.pack_into("<4I", head, 20, 32, 32 + w * h, 0x29 | shield.P8 << 8 | 1 << 16 | 4 << 20 | 3 << 24, 0)
        body = bytes(head) + bytes(32) + pixels.tobytes() + colours.tobytes()
        p = dict(format=shield.P8, w=w, h=h, levels=1, slots={"7": [1, 2, 3, 4]},
                 old=hashlib.sha256(pixels.tobytes() + colours.tobytes()).hexdigest())
        numbers, written = np.full(w * h, 7, np.uint8), np.zeros(w * h, bool)
        written[5:9] = True
        after, palette = pixels.copy(), colours.copy()
        after[written[shield.order(w, h)]] = 7
        palette[28:32] = 1, 2, 3, 4
        p["new"] = hashlib.sha256(after.tobytes() + palette.tobytes()).hexdigest()
        state, places = shield.find(body, system, ["x"], {"x": p})["x"]
        self.assertEqual((state, places), ("retail", [(96, 96 + w * h)]))
        new = bytearray(body)
        shield.paint(new, p, numbers, written, *places[0])
        self.assertEqual(bytes(new[96:96 + w * h]), after.tobytes())
        self.assertEqual(shield.find(bytes(new), system, ["x"], {"x": p})["x"][0], "applied")
        new[100] ^= 1
        self.assertEqual(shield.find(bytes(new), system, ["x"], {"x": p})["x"][0], "other")
        # The sideline gear is known by its 256 colours too: single moved pixels do not keep the old mark (12/24).
        p["colours"] = [hashlib.sha256(c.tobytes()).hexdigest()[:16] for c in (colours, palette)]
        self.assertEqual(shield.find(bytes(new), system, ["x"], {"x": p})["x"][0], "applied")
        moved = bytearray(body)
        moved[100] ^= 1
        self.assertEqual(shield.find(bytes(moved), system, ["x"], {"x": p})["x"], ("retail", places))
        painted = bytearray(moved)
        shield.paint(painted, p, numbers, written, *places[0])
        self.assertEqual(painted, new)                               # the mark is written, the moved pixel stays moved
        moved[96 + w * h + 40] ^= 1
        self.assertEqual(shield.find(bytes(moved), system, ["x"], {"x": p})["x"][0], "other")

    def test_a_stream_that_ends_short_is_packed_again_without_changing_a_pixel(self):
        """h49ns (12/24): no spare byte in the packed stream, and it ended a byte short; a strict build stops there."""
        import numpy as np
        from mod_editor.core import nfl2k5_modern_fans as fans
        tx, _fill = fans._tools()
        body = bytes(64) + np.random.default_rng(5).integers(0, 9, 6000, np.uint8).tobytes()
        packed = tx.compress_vc_lz(body, stream_tag=1, offset_bits=12, max_encoded_size=len(body), verify_roundtrip=True)[0]
        def span(room):
            stored = len(packed) + room
            return shield.WRAPPER.pack(b"SCNE", stored, 64, 6000, shield.COMPRESSED, 0, 0, 0) + packed + bytes(room)
        new, short = shield._second_try(span(200), body)
        self.assertIn(short, shield.SHORT)
        self.assertEqual((len(new), new[:32], shield._body(new)), (len(span(200)), span(200)[:32], body))
        self.assertEqual(shield._second_try(span(0), body), (None, 0))                       # no room to fill at all
        with mock.patch.object(fans, "_refit", side_effect=fans.ModernFansError("padding 2, needs 0")):
            _n, new, note = shield.compile_span(("x", span(200), []))
            self.assertEqual((shield._body(new), note), (body, f"second try: packed in two steps, first {short} bytes short"))
            self.assertEqual(shield.compile_span(("x", span(0), []))[1:], (None, "padding 2, needs 0"))
        with mock.patch.object(fans, "_refit", lambda s, b: (s, {})), \
                mock.patch.object(shield, "_second_try", side_effect=AssertionError("not needed")):
            self.assertEqual(shield.compile_span(("x", span(200), []))[1:], (span(200), ""))  # fits at once: nothing else runs

    def test_the_receipt_names_second_tries_and_only_a_must_have_stops_a_strict_build(self):
        from contextlib import nullcontext
        from types import SimpleNamespace
        from mod_editor.core import build_steps, nfl2k5_late_steps as late, nfl2k5_music_archive as A
        from mod_editor.core import nfl2k5_title_shield as title, nfl2k5_uniform_art_2026 as uniforms
        self.assertTrue(shield.must_have(name_id("s27ns.iff"), ["gear_jug_1"]))
        self.assertTrue(shield.must_have(12345, ["gear_jug_1", "41"]))                      # a league shield is always a must
        self.assertFalse(shield.must_have(name_id("h49ns.iff"), ["gear_jug_1"]))
        entries = {n: SimpleNamespace(name_id=name_id(n + ".iff"), size=8, table_index=i) for i, n in enumerate(("s27ns", "h49ns", "h40dd"))}

        class Disc:
            def __init__(self, *_a, **_k): pass
            def __enter__(self): return self
            def __exit__(self, *_a): return False
            def read_entry_range(self, entry, _at, _size): return b"%08d" % entry.table_index

        def run(full, strict):
            """``full``: the files with no room at all; h40dd always needs its second try."""
            wrote = {}
            def compiled(task):
                index = int(task[1])
                name = list(entries)[index]
                return task[0], None if name in full else b"new%05d" % index, "no room" if name in full else "second" if index == 2 else ""
            rows = [(entries[n], [(6, ["k"])]) for n in entries]
            with mock.patch.object(shield, "table", lambda _f=None: dict(pictures={"gear_k": {}})), \
                    mock.patch.object(shield, "art", lambda *_a: {"gear_k": (None, None)}), mock.patch.object(A, "Disc", Disc), \
                    mock.patch.object(shield, "_rows", lambda *_a: rows), mock.patch.object(shield, "compile_span", compiled), \
                    mock.patch.object(shield, "_look", lambda data, *_a: [(0, len(data), {"gear_k": "retail"})]), \
                    mock.patch.object(late, "ordered_map", lambda f, jobs, _n: map(f, jobs)), \
                    mock.patch.object(uniforms, "_spans", lambda *_a: None), mock.patch.object(build_steps, "resource", lambda *_a: nullcontext()), \
                    mock.patch.object(build_steps, "strict", lambda: strict), mock.patch.object(shield, "_side_file_bundles", lambda _i: {}), \
                    mock.patch.object(title, "_write", lambda _i, _s, index, _old, new: wrote.update({list(entries)[index]: new})):
                return shield.apply_to_image("disc"), wrote

        made, wrote = run((), True)
        self.assertEqual((made["state"], made["no_room"], [r["note"] for r in made["second_try"]]), ("applied", [], ["second"]))
        self.assertEqual(sorted(wrote), sorted(entries))
        made, wrote = run(("h49ns",), True)                                                  # stays old, is named, no stop
        self.assertEqual([(r["file"], r["must_have"], r["reason"]) for r in made["no_room"]],
                         [(f"0x{entries['h49ns'].name_id:08x}", False, "no room")])
        self.assertEqual((made["state"], made["pictures_written"], sorted(wrote)), ("mixed", 2, ["h40dd", "s27ns"]))
        with self.assertRaisesRegex(ValueError, "no room for the new picture"):
            run(("s27ns",), True)
        self.assertEqual(run(("s27ns",), False)[0]["no_room"][0]["must_have"], True)

    def test_the_step_runs_behind_the_painters_and_before_the_end_zone_cut(self):
        text = (ROOT / "mod_editor/core/mod_build.py").read_text()
        at = text.index('_optional(receipt, target, progress, "shield_everywhere")')
        for before in ("stadium_light", "broadcast_greens", "real_surfaces", "super_bowl_hosts", "champion_props"):
            self.assertLess(text.index(f'_optional(receipt, target, progress, "{before}")'), at, before)
        self.assertLess(at, text.index('_optional(receipt, target, progress, "majestic13")'))
        self.assertEqual(len(re.findall(r'progress, "shield_everywhere"\)', text)), 1)

    def test_the_anniversary_receipt_follows_the_shield(self):
        """The build's last check holds every Anniversary file against this receipt (a rehearsal build stopped there)."""
        sha = lambda data: hashlib.sha256(data).hexdigest()  # noqa: E731
        rows = [dict(alias="a30ad.iff", after=sha(b"old")), dict(alias="a31ad.iff", after=sha(b"other"))]
        receipt = dict(fields=dict(assets=rows))
        shield._note_anniversary(receipt, name_id("a30ad.iff"), b"old", b"new")
        self.assertEqual(rows, [dict(alias="a30ad.iff", after=sha(b"new"), before_shield=sha(b"old")),
                                dict(alias="a31ad.iff", after=sha(b"other"))])
        shield._note_anniversary(receipt, name_id("s00dd.iff"), b"old", b"new")            # a stadium has no row there
        shield._note_anniversary(None, name_id("a31ad.iff"), b"old", b"new")
        with self.assertRaisesRegex(ValueError, "a31ad.iff: changed after the Anniversary fields"):
            shield._note_anniversary(receipt, name_id("a31ad.iff"), b"old", b"new")
        text = (ROOT / "mod_editor/core/mod_build.py").read_text(encoding="utf-8")
        self.assertRegex(text, r"everywhere\.apply_to_image\(\s*target, progress=progress, anniversary_receipt=field_receipt")
        table = shield.table()["files"]
        self.assertGreaterEqual(sum(str(name_id(f"a{n}{t}.iff")) in table for n in range(27, 52) for t in ("ad", "nd", "dd")), 7)


class SideFiles(unittest.TestCase):
    """A finished disc opened in the Studio: the stadiums of the user's own build are not "not recognized"."""

    def setUp(self):
        import tempfile
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.disc = Path(folder.name) / "disc.xiso.iso"
        self.disc.write_bytes(b"disc")

    def test_the_side_files_follow_what_the_shield_wrote(self):
        from mod_editor.core import nfl2k5_modern_color as colour, nfl2k5_modern_surfaces as surfaces, nfl2k5_modern_venues_2026 as venues
        sha = lambda data: hashlib.sha256(data).hexdigest()  # noqa: E731
        site = dict(offset=1, size=2)
        cr = dict(bundle_pins={"s08dd.iff": dict(applied_sha256=sha(b"old!"), sites=[dict(site, applied=sha(b"ld"))]),
                               "s09dd.iff": dict(applied_sha256=sha(b"else"), sites=[])})
        vr, sr = (dict(bundles={"s08dd.iff": dict(applied_sha256=sha(b"old!"))}) for _ in range(2))
        saved = {}
        with mock.patch.object(colour, "read_image_receipt", lambda _p: cr), mock.patch.object(venues, "read_receipt", lambda _p: vr), \
                mock.patch.object(surfaces, "read_receipt", lambda _p: sr), \
                mock.patch.object(colour, "_save_image_receipt", lambda _p, d: saved.update(c=d)), \
                mock.patch.object(venues, "_save_receipt", lambda _p, d: saved.update(v=d)), \
                mock.patch.object(surfaces, "save_receipt", lambda _p, d: saved.update(s=d)):
            self.assertEqual(sorted(shield._side_file_bundles(self.disc).values()), ["s08dd.iff", "s09dd.iff"])
            self.assertEqual(surfaces.follow_receipts(self.disc, {"s08dd.iff": (b"old!", b"new!"), "s09dd.iff": (b"mine", b"new!")}),
                             ["s08dd.iff"])                    # s09 was not as its row says: someone else's bytes stay without a name
        self.assertEqual(saved["c"]["bundle_pins"]["s08dd.iff"], dict(applied_sha256=sha(b"new!"), sites=[dict(site, applied=sha(b"ew"))]))
        self.assertEqual(saved["c"]["bundle_pins"]["s09dd.iff"]["applied_sha256"], sha(b"else"))
        self.assertEqual([saved[k]["bundles"]["s08dd.iff"]["applied_sha256"] for k in "vs"], [sha(b"new!")] * 2)

    def test_a_build_notes_its_options_and_a_changed_executable_ends_the_note(self):
        from mod_editor.core import nfl2k5_model_fan_art as fans, nfl2k5_modern_venues_2026 as venues
        doc = {}
        with mock.patch.object(venues, "read_receipt", lambda _p: None):
            self.assertFalse(fans.note_build(self.disc, b"XBEH", {"weather_plan"}))
            self.assertIsNone(fans.built_options(self.disc, b"XBEH"))
        with mock.patch.object(venues, "read_receipt", lambda _p: doc), mock.patch.object(venues, "_save_receipt", lambda _p, d: doc.update(d)):
            self.assertIsNone(fans.built_options(self.disc, b"XBEH"))
            self.assertTrue(fans.note_build(self.disc, b"XBEH", {"weather_plan", "team_history"}))
            self.assertEqual(fans.built_options(self.disc, b"XBEH"), ["team_history", "weather_plan"])
            self.assertIsNone(fans.built_options(self.disc, b"XBEH changed"))

    def test_a_scene_changed_after_the_build_is_foreign_again(self):
        from types import SimpleNamespace
        from mod_editor.core import nfl2k5_practice_field_model as practice
        name = practice.VARIANTS[0]
        entry = SimpleNamespace(size=practice._pin(name)["size"], virtual_offset=0)
        archive = SimpleNamespace(read=lambda _at, _size: b"with the new shield")
        with mock.patch.object(practice, "_entry", lambda _a, _p: entry), mock.patch.object(practice, "_venue_pins", lambda: {name: 0}):
            noted = {name: [hashlib.sha256(b"with the new shield").hexdigest()]}
            self.assertEqual([practice.bundle_state(archive, name, f) for f in (noted, None, {name: ["other"]})], ["applied", "foreign", "foreign"])

    def test_the_build_notes_last(self):
        text = (ROOT / "mod_editor/core/mod_build.py").read_text(encoding="utf-8")
        at = text.index("        _note_finished_build(plan, target, receipt)")
        self.assertLess(text.index("model_descent.finish()"), at)
        self.assertLess(at, text.index("    _refresh_readback(receipt, target, readback_taken"))


class Checker(unittest.TestCase):
    """tools/b81/b81_old_shield_check.py, the test of a finished disc."""

    def setUp(self):
        sys.path.insert(0, str(ROOT / "tools/b81"))
        import b81_old_shield_check
        self.check = b81_old_shield_check

    def test_only_old_kits_and_old_games_may_keep_the_old_shield(self):
        keep, names = self.check.places()
        kept = {names[i] for i in keep}
        self.assertEqual(len(self.check.KNOWN["pictures"]), 649)
        self.assertFalse(kept & set(self.check.KNOWN["kits_of_today"]))
        # the shield changed in 2008 (the maker's mark in 2012): a kit goes by the year of its game
        self.assertFalse({"01H14", "09A10", "16A12", "17H6", "26H6", "31H0", "60A0"} & kept)
        self.assertTrue({"10H7", "15A7", "16H12", "18A9", "25H8"} <= kept)
        self.assertTrue({"a26nd", "a31ad", "a33nd"} <= kept)
        self.assertFalse({"a27nd", "a30ad", "a34nd", "s00dd", "h45dd"} & kept)

    @unittest.skipUnless(RETAIL.is_file(), "needs the retail disc (NFL2K5_RETAIL_XISO)")
    def test_the_old_shield_is_seen_on_the_retail_disc(self):
        found, broken = self.check.look((RETAIL, [8, 346, 1196]))
        self.assertEqual(broken, [])
        self.assertGreaterEqual(len({file for file, _n, _s in found}), 3)


@unittest.skipUnless(RETAIL.is_file(), "needs the retail disc (NFL2K5_RETAIL_XISO)")
class Retail(unittest.TestCase):
    def test_one_file_of_each_kind_takes_the_new_shield_in_its_own_bytes(self):
        from mod_editor.core import nfl2k5_music_archive as A
        document = shield.table()
        planes = shield.art(document)
        done = set()
        with A.Disc(RETAIL, descriptors=()) as disc:
            for entry, places in shield._rows(disc, document):
                family = frozenset(k.split(".")[0] for _c, keys in places for k in keys)
                if entry.size > 3_000_000 or family <= done or len(done) > 24:
                    continue
                done |= family
                data = disc.read_entry_range(entry, 0, entry.size)
                found = shield.chunks(data)
                for index, keys in places:
                    start, end = found[index]
                    span = data[start:end]
                    system = shield.WRAPPER.unpack_from(span)[2]
                    states = shield.find(shield._body(span), system, keys, document["pictures"])
                    todo = [k for k in keys if states[k][0] == "retail"]
                    self.assertTrue(todo)
                    _n, new, reason = shield.compile_span(("x", span, [(k, document["pictures"][k], *planes[k]) for k in todo]))
                    self.assertIsNotNone(new, reason)
                    self.assertEqual(len(new), len(span))
                    self.assertEqual(new[:32], span[:32])
                    after = shield.find(shield._body(new), system, todo, document["pictures"])
                    self.assertEqual({s for s, _p in after.values()}, {"applied"})
        self.assertGreater(len(done), 10)


if __name__ == "__main__":
    unittest.main()
