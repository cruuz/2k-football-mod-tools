"""Full-size stadium scenes (b81): sizes the disc may have, status readers, receipts, the build order, the memory table,
and the whole step on real bundles in a small synthetic archive."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build  # noqa: E402
from mod_editor.core import nfl2k5_memory_budget as budget  # noqa: E402
from mod_editor.core import nfl2k5_stadium_room as room  # noqa: E402

RETAIL = b"R" * 100
FULL = b"R" * 60 + b"F" * 90 + b"C" * 10       # stretch from 60: the scene grew by 60 bytes
PIN = dict(name="s03dd.iff", size=100, full_size=160, offset=60, length=100, model_sha256=room.sha(FULL[60:]))


class _Archive:
    """One bundle at outer 0, read the way the status readers read a disc."""

    def __init__(self, data, name_id=7):
        self.data, self.entries = data, [SimpleNamespace(name_id=name_id, size=len(data), virtual_offset=0)]

    def read(self, offset, size):
        return self.data[offset:offset + size]


class Pinned(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(room, "pins", lambda: {"s03": {"s03dd.iff": PIN}})
        patcher.start()
        self.addCleanup(patcher.stop)


class SizeTests(Pinned):
    def test_only_the_retail_size_and_the_pinned_full_size_are_known(self):
        self.assertTrue(room.known_size("s03dd.iff", 100, 100))
        self.assertTrue(room.known_size("s03dd.iff", 160, 100))
        for size in (99, 101, 159, 161):
            self.assertFalse(room.known_size("s03dd.iff", size, 100), size)
        self.assertFalse(room.known_size("s03dr.iff", 160, 100))    # a bundle without a pin
        self.assertFalse(room.known_size("s04dd.iff", 160, 100))    # another stadium

    def test_the_state_follows_the_pinned_stretch(self):
        archive = _Archive(FULL)
        self.assertEqual(room.bundle_state(archive, archive.entries[0], "s03dd.iff"), "applied")
        archive = _Archive(FULL[:-1] + b"x")
        self.assertEqual(room.bundle_state(archive, archive.entries[0], "s03dd.iff"), "foreign")
        archive = _Archive(RETAIL)
        self.assertIsNone(room.bundle_state(archive, archive.entries[0], "s03dd.iff"))

    def test_a_scene_recoloured_after_the_option_is_not_its_own_model(self):
        """What December's finished disc showed: the greens had changed the grass, so the step must not replace it."""
        entry = SimpleNamespace(size=len(FULL), virtual_offset=0)
        self.assertEqual(room.bundle_state(_Archive(FULL[:70] + b"g" + FULL[71:]), entry, "s03dd.iff"), "foreign")

    def test_fan_art_is_accepted_only_through_its_receipt(self):
        painted = FULL[:70] + b"fan" + FULL[73:]
        archive = _Archive(painted)
        receipt = dict(schema="nfl2k5_model_fan_art/v1", offset=60, length=100, before_sha256=PIN["model_sha256"],
                       after_sha256=room.sha(painted[60:]))
        entry = archive.entries[0]
        self.assertEqual(room.bundle_state(archive, entry, "s03dd.iff"), "foreign")
        self.assertEqual(room.bundle_state(archive, entry, "s03dd.iff", fan_receipt=receipt), "applied")
        self.assertEqual(room.bundle_state(archive, entry, "s03dd.iff", fan_receipt=dict(receipt, length=40)), "foreign")


class StatusReaderTests(Pinned):
    """The three status readers that compare a stadium bundle's size take the full size, and nothing else."""

    def test_highmark(self):
        from mod_editor.core import nfl2k5_highmark_model as highmark
        small = dict(name="s03dd.iff", size=100, offset=60, length=40, model_sha256="m", retail_sha256="r")
        with patch.object(highmark, "_pin", lambda name: small), \
                patch.object(highmark, "_venue_pins", lambda: {"s03dd.iff": dict(name="s03dd.iff", outer=0, name_id=7,
                                                                                 size=100)}):
            self.assertEqual(highmark.bundle_state(_Archive(FULL), "s03dd.iff"), "applied")
            self.assertEqual(highmark.bundle_state(_Archive(FULL[:-1] + b"x"), "s03dd.iff"), "foreign")
            with self.assertRaises(ValueError):    # a size nobody pinned
                highmark.bundle_state(_Archive(FULL + b"x"), "s03dd.iff")

    def test_venue_art(self):
        from mod_editor.core import nfl2k5_modern_venues_2026 as mv
        pin = dict(name="s03dd.iff", outer=0, name_id=7, size=100)
        self.assertIsNotNone(mv._entry(_Archive(FULL), pin))
        self.assertIsNone(mv._entry(_Archive(FULL + b"x"), pin))
        self.assertIsNone(mv._entry(_Archive(FULL, name_id=8), pin))

    def test_colour(self):
        from mod_editor.core import nfl2k5_modern_color as colour
        site = dict(kind="field", offset=0, size=10, retail="r")
        pin = dict(name="s03dd.iff", outer=0, name_id=7, size=100, retail_sha256="r", sites=[site])
        row = dict(retail_sha256="r", size=100, outer=0, applied_sha256=colour.sha(FULL),
                   sites=[dict(site, applied=colour.sha(FULL[:10]))])
        receipt = dict(bundle_pins={"s03dd.iff": row}, settings=colour.DEFAULT_SETTINGS
                       if hasattr(colour, "DEFAULT_SETTINGS") else {})
        with patch.object(colour, "is_custom", lambda settings: False):
            self.assertEqual(colour._receipt_bundle_state(_Archive(FULL), pin, receipt), "applied")
            self.assertEqual(colour._receipt_bundle_state(_Archive(FULL[:-1] + b"x"), pin, receipt), "foreign")
            with self.assertRaises(ValueError):
                colour._receipt_bundle_state(_Archive(FULL + b"x"), pin, receipt)


class ReceiptTests(unittest.TestCase):
    def test_a_span_behind_the_stadium_scene_or_a_changed_span_is_refused(self):
        row = dict(sites=[dict(offset=0, size=10)], edits=[dict(offset=20, size=10, kind="normal")])
        self.assertIs(room._grown_row(row, RETAIL, FULL, 60, "s03dd.iff"), row)
        with self.assertRaisesRegex(room.StadiumRoomError, "behind the stadium scene"):
            room._grown_row(dict(sites=[dict(offset=55, size=10)]), RETAIL, FULL, 60, "s03dd.iff")
        with self.assertRaisesRegex(room.StadiumRoomError, "span of another option changed"):
            room._grown_row(dict(edits=[dict(offset=0, size=10)]), RETAIL, b"x" + FULL[1:], 60, "s03dd.iff")

    def test_every_receipt_takes_the_new_hash_and_a_row_that_was_already_wrong_stays_wrong(self):
        from mod_editor.core import nfl2k5_modern_color as colour
        from mod_editor.core import nfl2k5_modern_surfaces as surfaces
        from mod_editor.core import nfl2k5_modern_venues_2026 as mv
        old, saved = room.sha(RETAIL), {}
        doc = lambda key, name: {"bundles": {name: {key: old, "edits": []}, "s04dd.iff": {key: "other"}}}  # noqa: E731
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "disc.iso"
            with patch.object(colour, "read_image_receipt", lambda t: {"bundle_pins": doc("applied_sha256", "s03dd.iff")["bundles"]}), \
                    patch.object(colour, "_save_image_receipt", lambda t, d: saved.update(colour=d)), \
                    patch.object(mv, "read_receipt", lambda t: {"bundles": {"s03dd.iff": {"applied_sha256": "already wrong"}}}), \
                    patch.object(mv, "_save_receipt", lambda t, d: saved.update(venues=d)), \
                    patch.object(surfaces, "read_receipt", lambda t: doc("applied_sha256", "s03dd.iff")), \
                    patch.object(surfaces, "_save_json", lambda p, d: saved.update(surfaces=d)):
                updated = room._update_receipts(target, {"s03dd.iff": (RETAIL, FULL)}, {"s03dd.iff": 60})
            self.assertEqual(updated, ["colour", "surfaces"])
            self.assertEqual(saved["colour"]["bundle_pins"]["s03dd.iff"]["applied_sha256"], room.sha(FULL))
            self.assertEqual(saved["surfaces"]["bundles"]["s03dd.iff"]["applied_sha256"], room.sha(FULL))
            self.assertEqual(saved["surfaces"]["bundles"]["s04dd.iff"], {"applied_sha256": "other"})
            self.assertNotIn("venues", saved)


class BuildOrderTests(unittest.TestCase):
    def test_the_step_follows_every_in_place_stadium_writer_and_precedes_the_copies(self):
        source = (ROOT / "mod_editor" / "core" / "mod_build.py").read_text(encoding="utf-8")
        order = [m.group(1) for m in re.finditer(r'with _optional\(receipt, target, progress, "([a-z0-9_]+)"\)', source)]
        at = order.index("full_size_stadiums")
        for name in ("modern_color_bundles", "modern_venues_2026", *(option for option, _m in room.STADIUMS.values()),
                     "stadium_shadows", "modern_surfaces", "missing_midfield", "espn25_fields"):
            self.assertLess(order.index(name), at, name)
        for name in ("broadcast_greens", "super_bowl_hosts", "majestic13"):
            self.assertGreater(order.index(name), at, name)
        self.assertLess(source.index("_apply_playoff_field_art(plan, target, receipt, progress)"),
                        source.index('"full_size_stadiums")'))
        self.assertLess(source.index('"full_size_stadiums")'), source.rindex("_compact_build_disc(target,"))

    def test_the_light_follows_the_full_size_scene_and_precedes_the_greens(self):
        source = (ROOT / "mod_editor" / "core" / "mod_build.py").read_text(encoding="utf-8")
        order = [m.group(1) for m in re.finditer(r'with _optional\(receipt, target, progress, "([a-z0-9_]+)"\)', source)]
        self.assertEqual(order.count("stadium_light"), 1)
        for name in ("modern_color_bundles", "stadium_shadows", "modern_surfaces", "missing_midfield", "full_size_stadiums"):
            self.assertLess(order.index(name), order.index("stadium_light"), name)
        for name in ("broadcast_greens", "real_surfaces", "super_bowl_hosts", "majestic13"):
            self.assertGreater(order.index(name), order.index("stadium_light"), name)

    def test_off_is_a_decision_and_missing_is_not(self):
        import tempfile
        from mod_editor.core import build_steps, mod_build, nfl2k5_stadium_light as light
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "pins.json"
            with patch.object(room, "PINS_PATH", path):
                self.assertFalse(room.switched_off())
                path.write_text(json.dumps(dict(schema=room.PINS_SCHEMA, stadiums={})), encoding="utf-8")
                self.assertTrue(room.switched_off())
            venues = Path(folder) / "venues.json"
            with patch.object(light, "VENUES_PATH", venues):
                for doc, on in (({}, True), ({"enabled": True}, True), ({"enabled": False}, False)):
                    venues.write_text(json.dumps(doc), encoding="utf-8")
                    self.assertIs(light.enabled(), on)
        receipt = {}
        with patch.object(build_steps, "strict", lambda: False):
            mod_build._shipped_step_missing(receipt, lambda *_: None, "The new stadium light and shadows")
        self.assertEqual(len(receipt["user_notes"]), 1)
        with patch.object(build_steps, "strict", lambda: True), self.assertRaises(ValueError):
            mod_build._shipped_step_missing({}, lambda *_: None, "The new stadium light and shadows")

    def test_a_build_without_pins_has_no_full_size_step(self):
        with patch.object(room, "PINS_PATH", ROOT / "data" / "nfl2k5_stadium_room" / "absent.json"):
            self.assertEqual(room.pins(), {})
            self.assertFalse(room.available("s03"))
            self.assertTrue(room.known_size("s03dd.iff", 5, 5))
            self.assertFalse(room.known_size("s03dd.iff", 6, 5))

    def test_only_the_accepted_stadium_has_a_full_size_scene(self):
        self.assertEqual(room.STADIUMS, {"s03": ("modern_highmark", "nfl2k5_highmark_model")})
        for option, _module in room.STADIUMS.values():
            self.assertIn(option, {f.name for f in mod_build.dataclass_fields(mod_build.BuildPlan)}
                          if hasattr(mod_build, "dataclass_fields") else mod_build.BuildPlan.__dataclass_fields__)


class MadeFromTests(unittest.TestCase):
    """The full-size pins are compiled from the same model as the option's own pins. On 12/24 the Highmark model moved its
    clocks, its own pins were renewed and these were not: every build would have stopped, after four and a half hours."""

    #: venue: (sha256 of the model's own pins, sha256 of the full-size rows compiled from that same model)
    MADE_FROM = {"s03": ("15c32ed2e6de5827580860b1662e59cd01674fd656a037d573e0bf2bdcad1aa7",
                         "fa7608cc074d037d01afcb0ddc8e8a34d6859395d683d7578a167cd317fe9f09")}

    def test_the_full_size_pins_belong_to_the_model_as_it_is_now(self):
        import importlib
        doc = json.loads(room.PINS_PATH.read_text(encoding="utf-8"))["stadiums"]
        self.assertEqual(set(doc), set(self.MADE_FROM))
        for prefix, rows in doc.items():
            module = importlib.import_module(f"mod_editor.core.{room.STADIUMS[prefix][1]}")
            have = tuple(room.sha(json.dumps(part, sort_keys=True).encode()) for part in (module.model_pins()["bundles"], rows))
            self.assertEqual(have, self.MADE_FROM[prefix],
                             f"{prefix}: the model's pins or the full-size pins changed alone. Run "
                             f"nfl2k5_stadium_room.record_pins(retail disc, '{prefix}') with the logo pack, bake or check the "
                             "stored light of the full-size scene, then put both new values here together.")


class MemoryTableTests(unittest.TestCase):
    def test_the_memory_table_charges_the_full_size_scene(self):
        """What each full-size bundle takes from the main heap is recorded with its pin; the table holds the largest."""
        for prefix, rows in room.pins().items():
            self.assertEqual(budget.VENUES[prefix][1], max(r["heap_charge"] for r in rows.values()), prefix)
            self.assertEqual(budget.VENUES[prefix][3], room.STADIUMS[prefix][0])
            for row in rows.values():
                self.assertEqual(row["full_size"] - row["size"],
                                 row["length"] - _small_length(prefix, row["name"]), row["name"])


def _small_length(prefix, name):
    import importlib
    module = importlib.import_module(f"mod_editor.core.{room.STADIUMS[prefix][1]}")
    return module._pin(name)["length"]


EXTRACTED = ROOT / "extracted" / "ESPN NFL 2K5 (USA)"


@unittest.skipUnless(EXTRACTED.is_dir(), "needs the hydrated retail archive")
class RealBundleTests(unittest.TestCase):
    """One real late afternoon bundle: the only one of the nine that carries a field shadow."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_highmark_model as highmark
        cls.module = highmark
        cls.retail = highmark.read_retail(EXTRACTED)
        cls.name = "s03ad.iff"
        cls.chunk, cls.info = room.full_chunk(highmark, cls.retail[cls.name], cls.name, None)

    def test_only_the_stadium_scene_changes_and_the_bundle_still_parses(self):
        before = self.retail[self.name]
        after = room.with_chunk(before, self.chunk)
        old, new = room._stadium_chunk(before), room._stadium_chunk(after)
        self.assertEqual(old.offset, new.offset)
        self.assertTrue(before[:old.offset] == after[:new.offset])
        self.assertTrue(before[old.offset + 32 + old.stored_size:] == after[new.offset + 32 + new.stored_size:])
        self.assertEqual(len(after) - len(before), new.stored_size - old.stored_size)
        self.assertEqual((new.system_bytes, new.video_bytes), (self.info["system"], self.info["video"]))
        self.assertGreaterEqual(self.info["stored"] - self.info["tight"], room.SPARE)

    def test_a_fresh_compile_gives_the_pinned_bytes(self):
        """The same sum the build compares before it writes: the option's own bundle with the full-size scene in it."""
        small = self.module.build_all(EXTRACTED, names=[self.name])[self.name][1]
        pin, full = room.pins()["s03"][self.name], room.with_chunk(small, self.chunk)
        self.assertEqual(len(full), pin["full_size"])
        self.assertEqual(room.sha(full[pin["offset"]:pin["offset"] + pin["length"]]), pin["model_sha256"])
        self.assertEqual(room.heap_charge(full), pin["heap_charge"])

    def test_the_shadow_is_cast_from_the_full_size_scene(self):
        from mod_editor.core import nfl2k5_stadium_shadow as shadow
        after = room.with_chunk(self.retail[self.name], self.chunk)
        cast, receipt = shadow.bundle_shadow(after, "s03")
        self.assertIsNotNone(receipt)
        self.assertEqual(len(cast), len(after))
        end = self.module.stretch(after)[1]
        self.assertTrue(cast[:end] == after[:end], "the shadow texture lies behind the scene and the cameras")
        self.assertTrue(cast != after, "the full-size model casts another shadow than the retail stadium")
        self.assertTrue(shadow.bundle_shadow(cast, "s03")[0] == cast, "casting again changes nothing")

    def test_the_greens_recolour_the_grass_inside_the_full_size_scene(self):
        """The step runs before the Broadcast greens: they must reach the grass of the bigger scene and fit its span."""
        from mod_editor.core import nfl2k5_broadcast_greens as greens
        from mod_editor.core import nfl2k5_modern_venues_2026 as mv
        after = room.with_chunk(self.retail[self.name], self.chunk)
        green, receipt = greens.bundle_transform(after, self.name, "grass")
        self.assertEqual(len(green), len(after))
        edit = next(e for e in receipt["edits"] if e["scene"] == "stadium")
        self.assertEqual([p["materials"] for p in edit["palettes"]], [["env_grass"]])
        decoded = [mv._mm()._scene(b, room._stadium_chunk(b))[1] for b in (after, green)]
        changed = {i for i, (a, b) in enumerate(zip(*decoded)) if a != b}
        self.assertTrue(changed, "the grass around the stadium kept its old colour")
        self.assertTrue(all(any(lo <= i < hi for lo, hi in edit["decoded_ranges"]) for i in changed))

    def test_the_heap_measure_reproduces_the_memory_table(self):
        """The retail column of the table, from the nine retail bundles."""
        self.assertEqual(max(room.heap_charge(b) for b in self.retail.values()), budget.VENUES["s03"][2])


if __name__ == "__main__":
    unittest.main()
