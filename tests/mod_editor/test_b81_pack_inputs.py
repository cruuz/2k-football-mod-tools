"""b81: a stadium art folder that is old or incomplete stops a release build and is named to everyone else."""
import json
import shutil
import unittest
import unittest.mock
from pathlib import Path
from tempfile import TemporaryDirectory

from mod_editor.core import mod_build, nfl2k5_pack_inputs as inputs


def art(folder, homes=tuple(inputs.HOMES)):
    for code in homes:
        path = Path(folder) / code / "venue" / "manifest.json"
        path.parent.mkdir(parents=True)
        path.write_text(code, encoding="utf-8")
    (Path(folder) / "preview.png").write_bytes(b"not listed")
    return Path(folder)


class PackInputs(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = art(temporary.name)
        self.index = inputs.files_of(self.root)

    def test_the_shipped_list_names_every_home(self):
        rows = inputs.load_index()
        self.assertEqual({name.split("/", 1)[0] for name in rows}, set(inputs.HOMES))
        self.assertTrue(all(len(digest) == 64 for digest in rows.values()))
        self.assertGreater(len(rows), 800)

    def test_a_complete_folder_says_nothing(self):
        result = inputs.compare(self.root, self.index)
        self.assertEqual(result, {"missing": [], "different": [], "homes": []})
        self.assertEqual(inputs.sentence(result), "")
        self.assertNotIn("preview.png", self.index)

    def test_missing_and_changed_files_name_their_homes_in_one_sentence(self):
        shutil.rmtree(self.root / "BUF")
        (self.root / "CLE/venue/manifest.json").write_text("older", encoding="utf-8")
        (self.root / "GB/venue/own.png").write_bytes(b"a user's own extra file")
        result = inputs.compare(self.root, self.index)
        self.assertEqual((result["missing"], result["different"]), (["BUF/venue/manifest.json"], ["CLE/venue/manifest.json"]))
        text = inputs.sentence(result)
        self.assertIn("for Buffalo, Cleveland, so", text)
        self.assertEqual(text.count("."), 1)

    def test_many_homes_are_counted_not_listed(self):
        text = inputs.sentence({"homes": sorted(inputs.HOMES)[:12], "missing": [], "different": []})
        self.assertIn("12 of the 31 homes", text)

    def test_a_release_build_stops_and_another_build_goes_on(self):
        shutil.rmtree(self.root / "_league")
        with unittest.mock.patch.object(inputs, "load_index", return_value=self.index):
            self.assertIn("the league's own marks", inputs.require_complete(self.root, strict=False))
            with self.assertRaisesRegex(ValueError, "missing _league/venue/manifest.json"):
                inputs.require_complete(self.root, strict=True)

    def test_a_list_without_every_home_is_refused(self):
        path = self.root / "index.json"
        rows = {name: digest for name, digest in self.index.items() if not name.startswith("DET/")}
        path.write_text(json.dumps({"schema": inputs.SCHEMA, "venue_art": rows}), encoding="utf-8")
        with self.assertRaises(ValueError):
            inputs.load_index(path)

    def test_a_step_without_its_shipped_files_is_said_or_stops(self):
        said, receipt = [], {}
        with unittest.mock.patch.dict("os.environ", {"NFL2K5_BUILD_STRICT": ""}):
            mod_build._shipped_step_missing(receipt, lambda text, *_: said.append(text), "The captain patches")
        self.assertEqual(receipt["user_notes"], said)
        self.assertIn("The captain patches were left out", said[0])
        with unittest.mock.patch.dict("os.environ", {"NFL2K5_BUILD_STRICT": "1"}), self.assertRaises(ValueError):
            mod_build._shipped_step_missing({}, lambda *_: None, "The captain patches")


if __name__ == "__main__":
    unittest.main()
