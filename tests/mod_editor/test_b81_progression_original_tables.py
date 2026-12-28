"""Player development reads the two original tables from the user's own disc; the module keeps only their hashes."""
from __future__ import annotations

import base64
import hashlib
import os
import sys
import unittest
from functools import lru_cache
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build  # noqa: E402
from mod_editor.core import nfl2k5_progression as pg  # noqa: E402

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", "/nonexistent"))
BETA_80 = Path(os.environ.get("NFL2K5_V09_XISO", "/nonexistent"))
PREVIEW = Path(os.environ.get("NFL2K5_B81_PREVIEW_DISC", "/nonexistent"))
#: SHA-256 of what the module wrote on an untouched disc while it still carried the tables itself (12/22, before the change)
PLACES = {
    "b81": ("a3c418f689e81242be5e07fceb011e61419bddc392b6ed9a67b36e00441847d5",
             "591170bf6bcc034f8593c70f2c1bb739444cdaff3e78b371b61d6c9e604cce62",
             "d36596c92c6ff4fd0de1d9f9b014f926dae60b497ea9bb37bdaa192fec7387fc"),
    "b780": ("d77f77556ab1aea5f9c5764c7fcbd2ce2a70533ad1d10513860aa98bc72aaa7a",
             "6dbf97035ae3e3a4e6fed4806b893c7d886cd117a6e9bef20f32805f299eebd4",
             "cf3720c90fc20c4ab7019f7d4a20cbb78242b2e730f84f49616c0614a953cb8f")}
WHOLE_FILE = "cf54503822119c683ba4a49cb1cfbf821a2bc2430940c9d200665fca83318c39"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=4)
def program(path: Path) -> bytes:
    return mod_build._xbe_bytes(path)


def tables(payload: bytes) -> tuple[bytes, bytes]:
    curves, weights = pg._offset(payload, pg.CURVES_VA), pg._offset(payload, pg.WEIGHTS_VA)
    return payload[curves:curves + pg.CURVES_SIZE], payload[weights:weights + pg.WEIGHTS_SIZE]


def changed(payload: bytes, va: int) -> bytes:
    data = bytearray(payload)
    data[pg._offset(payload, va)] ^= 1
    return bytes(data)


class ModuleTests(unittest.TestCase):
    def test_the_module_holds_no_table(self):
        self.assertFalse(hasattr(pg, "_RETAIL_CURVES_Z") or hasattr(pg, "_RETAIL_WEIGHTS_Z"))
        held = sum(len(base64.b64decode(part)) for notes in pg.ROUNDING_NOTES.values() for part in notes)
        self.assertLess(held, 2_000)             # the two tables are 8,176 bytes

    def test_the_notes_give_nothing_without_a_disc(self):
        with self.assertRaisesRegex(pg.ProgressionError, "Start from your original game disc"):
            pg._original_curves(bytes(pg.CURVES_SIZE))
        with self.assertRaisesRegex(pg.ProgressionError, "Start from your original game disc"):
            pg._original_weights(bytes(pg.WEIGHTS_SIZE))


@unittest.skipUnless(RETAIL.is_file(), "NFL2K5_RETAIL_XISO required")
class RetailTests(unittest.TestCase):
    def test_an_untouched_disc_gives_exactly_the_same_result_in_both_places(self):
        payload = program(RETAIL)
        self.assertEqual(pg.original_tables(payload), tables(payload))
        for version, (curves, weights, layout) in PLACES.items():
            with self.subTest(version=version):
                sites = {label: after for label, _va, _before, after in pg._data_sites(payload, version)}
                self.assertEqual((sha(sites["aging_curves"]), sha(sites["archetype_weights"])), (curves, weights))
                self.assertEqual(sha(pg.career_layout(payload, version)[0]), layout)
        self.assertEqual(sha(pg.apply(payload)[0]), WHOLE_FILE)

    def test_the_notes_are_the_ones_the_original_tables_give(self):
        payload = program(RETAIL)
        for revision, notes in pg.ROUNDING_NOTES.items():
            self.assertEqual(pg.rounding_notes(*tables(payload), pg._profiles(payload), revision), notes, revision)

    def test_our_own_change_is_taken_back_exactly(self):
        original = tables(program(RETAIL))
        current = pg.apply(program(RETAIL))[0]
        self.assertNotEqual(tables(current), original)
        self.assertEqual(pg.original_tables(current), original)
        self.assertEqual(pg.status(current), "applied")
        self.assertEqual(pg.career_layout(current), pg.career_layout(program(RETAIL)))
        with self.assertRaisesRegex(pg.ProgressionError, "applied, not retail"):
            pg.apply(current)

    def test_tables_changed_by_somebody_else_stop_with_a_plain_sentence(self):
        for name, payload in (("original", program(RETAIL)), ("ours", pg.apply(program(RETAIL))[0])):
            for va in (pg.CURVES_VA + 30, pg.WEIGHTS_VA + 6):
                with self.subTest(disc=name, va=hex(va)):
                    other = changed(payload, va)
                    self.assertEqual(pg.status(other), "foreign")
                    for step in (pg.apply, pg.original_tables, pg.career_layout):
                        with self.assertRaisesRegex(pg.ProgressionError, "Start from your original game disc"):
                            step(other)

    def test_wrong_notes_never_pass(self):
        current = pg.apply(program(RETAIL))[0]
        curves, weights = pg.ROUNDING_NOTES["b81"]
        wrong = {"b81": ("B" + curves[1:] if curves[0] != "B" else "C" + curves[1:], weights)}
        pg._original_curves.cache_clear()
        self.addCleanup(pg._original_curves.cache_clear)
        with mock.patch.object(pg, "ROUNDING_NOTES", wrong), self.assertRaises(pg.ProgressionError):
            pg.original_tables(current)

    def test_discs_built_with_beta_80_and_the_preview_are_brought_up_to_date(self):
        original = tables(program(RETAIL))
        fresh = tables(pg.apply(program(RETAIL))[0])
        for name, path in (("beta 80", BETA_80), ("12/2 preview", PREVIEW)):
            with self.subTest(disc=name):
                if not path.is_file():
                    self.skipTest(f"the {name} disc is not here")
                payload = program(path)
                self.assertEqual(pg.status(payload), "legacy")
                self.assertEqual(pg.original_tables(payload), original)
                patched, receipt = pg.apply(payload)
                self.assertTrue(receipt["upgraded_from_legacy"])
                self.assertEqual((pg.status(patched), tables(patched)), ("applied", fresh))


if __name__ == "__main__":
    unittest.main()
