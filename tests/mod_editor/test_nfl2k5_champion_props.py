"""The Super Bowl winner's scenes: today's clubs on the newspaper, the light board and in the tunnel (b81).

The art tests need nothing; ``NFL2K5_RETAIL_XISO`` adds the real pictures (read only, no disc is written)."""
import os
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_champion_props as props  # noqa: E402

RETAIL_XISO = os.environ.get("NFL2K5_RETAIL_XISO", "")


class ArtTests(unittest.TestCase):
    def test_every_club_has_its_pictures(self):
        doc = props.manifest()
        self.assertEqual(len(doc["clubs"]), 32)
        self.assertEqual(sorted(c["set"] for c in doc["clubs"].values()), [*range(31), 36])
        for code, club in doc["clubs"].items():
            art = props.picture(doc, f"{code}.png")
            self.assertEqual(art.shape, (256, 128, 4), code)
            self.assertGreater(int((art[0:52, 43:, 3] > 128).sum()), 300, code)      # the lettering
            for y0, y1 in ((78, 168), (168, 256)):                                    # both logos
                self.assertGreater(int((art[y0:y1, :52, 3] > 128).sum()), 250, code)
            outside = art.copy()
            for x0, y0, x1, y1 in props.CELLS:
                outside[y0:y1, x0 - 128:x1 - 128] = 0
            self.assertFalse(outside[..., 3].any(), code)

    def test_every_source_is_named(self):
        named = {line.split()[0] for line in (props.ART / "SOURCES.txt").read_text().splitlines()
                 if line.strip() and not line.startswith("#")}
        self.assertEqual(named, {f"wordmarks/{code}.png" for code in props.manifest()["clubs"]})

    def test_a_changed_picture_stops_the_build(self):
        doc = props.manifest()
        doc["files"]["LAR.png"] = "0" * 64
        with self.assertRaises(props.ChampionPropsError):
            props.picture(doc, "LAR.png")


@unittest.skipUnless(RETAIL_XISO, "NFL2K5_RETAIL_XISO is not set")
class DiscTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tools.nfl2k5_playbook_position_recode import OuterImage
        cls.manager = OuterImage(Path(RETAIL_XISO))
        cls.archive = cls.manager.__enter__()
        cls.addClassCleanup(cls.manager.__exit__, None, None, None)
        cls.doc = props.manifest()

    def pictures(self, entry):
        from tools import nfl_txtr as tx
        out = {}
        for chunk in tx.parse_chunks(entry, allow_trailing=True):
            _decoded, texture, rgba = props._decode(entry, chunk)
            out[texture.name] = rgba
        return out

    def test_the_clubs_that_changed_most(self):
        for code in ("WAS", "LAR", "PIT", "HOU"):
            club = self.doc["clubs"][code]
            entry, before, after, notes = props.club_entry(self.archive, code, club, self.doc)
            self.assertEqual(len(after), len(before), code)
            self.assertEqual({n["state"] for n in notes}, {"applied"}, code)
            old, new = self.pictures(before), self.pictures(after)
            for name, (x0, y0, x1, y1) in props.PHOTOS.items():
                self.assertGreater(np.abs(new[name][y0:y1, x0:x1].astype(int) - old[name][y0:y1, x0:x1]).mean(), 8, (code, name))
                edge = np.abs(new[name][130 if name == "superbowlpaper" else 125:, :40].astype(int)
                              - old[name][130 if name == "superbowlpaper" else 125:, :40])
                self.assertLess(edge.mean(), 6, (code, name))                          # the rest of the page stays
            art = props.picture(self.doc, f"{code}.png")
            shown = new["superbowltunnel"][78:256, 128:180]
            self.assertLess(np.abs(shown[..., 3].astype(int) - art[78:256, :52, 3]).mean(), 12, code)
            again = props.club_entry(_Patched(self.archive, entry, after), code, club, self.doc)
            self.assertEqual(again[1], again[2], code)                                 # a second run changes nothing

    def test_only_washington_changes_its_words(self):
        with_words = [c for c, club in self.doc["clubs"].items() if club.get("sign") or club.get("headline")]
        self.assertEqual(with_words, ["WAS"])

    def test_the_draft_logo(self):
        _at, before, after = props.draft_logo(self.archive, self.doc)
        self.assertEqual(len(before), len(after))
        self.assertNotEqual(before, after)


class _Patched:
    """The archive with one entry already changed."""

    def __init__(self, archive, entry, data):
        self.archive, self.entry, self.data, self.entries = archive, entry, data, archive.entries

    def read(self, at, size):
        if (at, size) == (self.entry.virtual_offset, self.entry.size):
            return self.data
        return self.archive.read(at, size)


if __name__ == "__main__":
    unittest.main()
