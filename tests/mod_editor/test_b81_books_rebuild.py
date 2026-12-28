"""The 32 shipped offense books are the earlier books plus the repairs, byte for byte (pb/v2/rebuild_shipped.py)."""
import json
import unittest
from pathlib import Path

from pb.v2 import rebuild_shipped

ROOT = Path(__file__).resolve().parents[2]


class ShippedBooks(unittest.TestCase):
    def test_every_book_is_what_the_command_makes(self):
        """A book edited by hand, a repair changed later or a step left out shows here.  Needs no game files, about a minute."""
        manifest = json.loads((ROOT / "pb/v2/manifest.json").read_text(encoding="utf-8"))
        self.assertIn("pb/v2/rebuild_shipped.py", manifest["command"])
        books = rebuild_shipped.rebuild()
        self.assertEqual(len(manifest["teams"]), 32)
        self.assertEqual(set(books), {Path(row["pack"]).name for row in manifest["teams"]})
        for row in manifest["teams"]:
            with self.subTest(team=row["team"]):
                self.assertTrue(books[Path(row["pack"]).name] == (ROOT / row["pack"]).read_bytes(), "not the shipped book")


if __name__ == "__main__":
    unittest.main()
