"""beta-81 stream-ui-text lane, second pass: badge-width labels, Commanders header width, Injuries bar title.

Fail-first: every test below failed on 0a4ed1c5d (the base of this pass).
"""
from __future__ import annotations

import os
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# integrator round 3: the release gate refuses a private host path in any shipped text file; the retail tree comes from
# NFL2K5_RETAIL_EXTRACTION (env.sh) or the repo's extracted link, as the other retail-reading tests do
RETAIL_ROOT = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", ROOT / "extracted")) / "ESPN NFL 2K5 (USA)"
RETAIL_XBE = RETAIL_ROOT / "default.xbe"
RETAIL_PACK0 = RETAIL_ROOT / "vc_53450030/0"

ENUM_TABLE, GROUP16_TABLE = 0x4F2710, 0x4F26C8       # entry 16 (DE) of the two badge tables
HUD_TABLE, DEPTH_TABLE, FRANCHISE_TABLE = 0x4F6928, 0xAAB800, 0xAC2698


def _text(payload: bytes, va: int) -> str:
    from mod_editor.core import nfl2k5_edge_rename as edge
    off = edge._offset(payload, va)
    end = off
    while payload[end:end + 2] != b"\0\0":
        end += 2
    return payload[off:end].decode("utf-16le")


def _pointer_text(payload: bytes, table_va: int) -> str:
    from mod_editor.core import nfl2k5_edge_rename as edge
    return _text(payload, struct.unpack_from("<I", payload, edge._offset(payload, table_va))[0])


@unittest.skipUnless(RETAIL_XBE.is_file(), "retail default.xbe not available")
class EdgeBadgeTests(unittest.TestCase):
    """I24: EDGE is four characters and the player-card badge fits two (stream: 'DG', 'EDG', '95EDGE')."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_edge_rename as edge
        cls.edge = edge
        cls.patched, cls.receipt = edge.apply(RETAIL_XBE.read_bytes())

    def test_the_two_badge_tables_use_a_label_that_fits_a_two_character_badge(self):
        for table in (ENUM_TABLE, GROUP16_TABLE):
            label = _pointer_text(self.patched, table)
            self.assertLessEqual(len(label), 2, f"badge table 0x{table:X} reads {label!r}")
            self.assertEqual(label, self.edge.BADGE_LABEL)

    def test_the_wide_tables_and_slot_labels_keep_edge(self):
        for table in (HUD_TABLE, DEPTH_TABLE, FRANCHISE_TABLE):
            self.assertEqual(_pointer_text(self.patched, table), "EDGE")
        self.assertEqual(_text(self.patched, self.edge.LEGEND_VA), "|CIRCLE|SWAP EDGE")

    def test_the_long_names_still_say_edge_rusher(self):
        self.assertNotIn("Defensive End".encode("utf-16le"), self.patched)
        self.assertIn("Edge Rusher".encode("utf-16le"), self.patched)

    def test_status_round_trips_and_the_receipt_counts_the_changed_sites(self):
        self.assertEqual(self.edge.status(self.patched), "applied")
        labels = {row["label"] for row in self.receipt["edits"]}
        self.assertNotIn("abbrev_enum_table", labels)
        self.assertNotIn("abbrev_group16_table", labels)
        again, receipt = self.edge.apply(self.patched)
        self.assertEqual(again, self.patched)
        self.assertTrue(receipt["already_applied"])


@unittest.skipUnless(RETAIL_PACK0.is_file(), "retail pack 0 not available")
class SportsCenterHeaderWidthTests(unittest.TestCase):
    """I24: 'COMMANDE...' in the box-score team header (FRANCHISE_SHOW widgets 0x265971CE and 0xD2BED25F)."""

    def test_the_two_team_header_widgets_are_wider_than_commanders_needs(self):
        from mod_editor.core import nfl2k5_b81_text_fit as fit
        with open(RETAIL_PACK0, "rb") as handle:
            pack = handle.read(0xB00000)
        for label, key_at, width_at in fit.SCENE_WIDTH_SITES:
            self.assertEqual(struct.unpack_from("<I", pack, key_at)[0], int(label.split("_")[-1], 16))
        patched, receipt = fit.apply_scene(pack)
        for _label, _key, width_at in fit.SCENE_WIDTH_SITES:
            self.assertEqual(struct.unpack_from("<f", pack, width_at)[0], 190.0)
            self.assertGreaterEqual(struct.unpack_from("<f", patched, width_at)[0], 215.0)
            # the 190-wide header ends at x = -63.8; the record box starts near -28, so the cap stays inside it
            self.assertLessEqual(struct.unpack_from("<f", patched, width_at)[0], 225.0)
        self.assertEqual(receipt["changed_bytes"], len(fit.SCENE_WIDTH_SITES))
        self.assertEqual(fit.apply_scene(patched)[1]["changed_bytes"], 0)

    def test_every_other_header_widget_keeps_its_retail_width(self):
        from mod_editor.core import nfl2k5_b81_text_fit as fit
        with open(RETAIL_PACK0, "rb") as handle:
            pack = handle.read(0xB00000)
        patched, _ = fit.apply_scene(pack)
        changed = [i for i, (a, b) in enumerate(zip(pack, patched)) if a != b]
        self.assertEqual(len(changed), len(fit.SCENE_WIDTH_SITES))


@unittest.skipUnless(RETAIL_XBE.is_file(), "retail default.xbe not available")
class InjuriesBarTests(unittest.TestCase):
    """I24: the Injuries list's sort bar read 'TEAM NAME' (the Team column's long title)."""

    def test_the_injuries_team_column_names_the_screen_not_a_column(self):
        from mod_editor.core import nfl2k5_b81_text_fit as fit
        payload = RETAIL_XBE.read_bytes()
        self.assertEqual(_text(payload, struct.unpack_from("<I", payload, fit._xbe_offset(payload, fit.INJURIES_TITLE_POINTER))[0]),
                         "Team Name")
        patched, receipt = fit.apply(payload)
        title = _text(patched, struct.unpack_from("<I", patched, fit._xbe_offset(patched, fit.INJURIES_TITLE_POINTER))[0])
        self.assertEqual(title, "Injury Report")
        # the short column title stays TEAM and the League Leaders Team column keeps its own text
        self.assertEqual(_text(patched, struct.unpack_from("<I", patched, fit._xbe_offset(patched, 0x540AB8))[0]), "TEAM")
        self.assertEqual(_text(patched, struct.unpack_from("<I", patched, fit._xbe_offset(patched, 0x543A60))[0]), "Team Name")
        self.assertEqual(fit.status(patched), "applied")
        self.assertEqual(fit.apply(patched)[1]["changed_bytes"], 0)


if __name__ == "__main__":
    unittest.main()
