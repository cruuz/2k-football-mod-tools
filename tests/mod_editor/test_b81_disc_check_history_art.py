"""b81 I47: Check my SOFTDRINK disc reports the NFL history count and the Anniversary field art.

Only the original 25 games and no field artwork: that is the documented
difference between the 64 MB / Build-preset disc and the 128 MB SOFTDRINK install, not damage. These tests build
small real XDVDFS images and mock the executable recognition, so the two reported facts are read from the image and
named in ``describe`` without guessing at an unrecognized executable."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO), str(REPO / "tools")]

from mod_editor.core import nfl2k5_disc_check as dc  # noqa: E402
from mod_editor.core import nfl2k5_espn25_more_moments as moments  # noqa: E402
from tests.mod_editor.test_xiso_layout_tolerance import build_xdvdfs  # noqa: E402


def image_files() -> dict[str, bytes]:
    return {"default.xbe": b"XBEH" + bytes(4096), "big.bin": bytes(range(256)) * 16}


def field_state(count: int) -> dict:
    return {"count": count, "expected": 51,
            "state": "applied" if count >= 51 else "retail" if count == 0 else "partial"}


class HistoryAndFieldArtTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        self.chunk = mock.patch.object(dc, "CHUNK", 512 << 10)
        self.chunk.start()

    def tearDown(self):
        self.chunk.stop()
        self.dir.cleanup()

    def check(self, fields: int, state: str) -> tuple[dict, str]:
        image = self.root / f"{state}-{fields}.iso"
        image.write_bytes(build_xdvdfs(image_files()))
        release = dc.make_entry("Test release", image)
        with mock.patch("mod_editor.core.nfl2k5_espn25_more_moments.status", return_value=state), \
                mock.patch.object(dc, "_field_art", return_value=field_state(fields)):
            result = dc.check(image, releases=[release])
        return result, dc.describe(result)

    def test_the_extended_history_and_all_51_fields_are_reported(self):
        result, text = self.check(51, "applied")
        self.assertEqual(result["state"], "matches")
        self.assertEqual(result["history_state"], "applied")
        self.assertEqual(result["history_games"], 51)
        self.assertEqual(dc.HISTORY_GAMES["applied"], moments.RETAIL_COUNT + len(moments.Data.load().moments))   # what the build writes
        self.assertEqual(dc.HISTORY_GAMES["retail"], moments.RETAIL_COUNT)
        self.assertEqual(result["field_art"], {"count": 51, "expected": 51, "state": "applied"})
        self.assertIn("NFL history games: 51 (the 26 extra moments are on this disc)", text)
        self.assertIn("NFL Moments field art: present (51 field files)", text)

    def test_the_original_25_games_and_no_field_art_are_named(self):
        result, text = self.check(0, "retail")
        self.assertEqual((result["history_games"], result["history_state"]), (25, "retail"))
        self.assertEqual(result["field_art"]["state"], "retail")
        self.assertIn("NFL history games: 25", text)
        self.assertIn("NFL Moments field art: not present", text)

    def test_partial_field_art_is_named_as_partial(self):
        result, text = self.check(3, "applied")
        self.assertEqual(result["field_art"], {"count": 3, "expected": 51, "state": "partial"})
        self.assertIn("NFL Moments field art: partial (3 of 51 field files)", text)

    def test_an_unrecognized_executable_is_not_called_damaged(self):
        image = self.root / "unknown.iso"
        image.write_bytes(build_xdvdfs(image_files()))
        release = dc.make_entry("Test release", image)
        with mock.patch("mod_editor.core.nfl2k5_espn25_more_moments.status", return_value="foreign"), \
                mock.patch.object(dc, "_field_art", return_value=field_state(0)):
            result = dc.check(image, releases=[release])
        text = dc.describe(result)
        self.assertEqual(result["state"], "matches")
        self.assertIsNone(result["history_games"])
        self.assertEqual(result["history_state"], "foreign")
        self.assertIn("could not be told", text)
        self.assertNotIn("damaged", text)


if __name__ == "__main__":
    unittest.main()
