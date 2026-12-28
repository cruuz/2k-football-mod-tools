"""b81: the smooth helmet cards of Team Select. tools/b81_art/smooth_cards.py puts them into the league project of a source
folder; data/nfl2k5_b81_art_cards.json lists them (``smooth``). With a source folder that has them
(NFL2K5_B81_STANDARD_SOURCES) the later card cleanup leaves every one alone; with a finished disc (NFL2K5_B81_FINAL_BUILD)
the cards on it are compared with the list."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
SPEC = importlib.util.spec_from_file_location("smooth_cards", ROOT / "tools/b81_art/smooth_cards.py")
cards = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(cards)
SOURCES = Path(os.environ.get("NFL2K5_B81_STANDARD_SOURCES") or "/nonexistent")
DISC = os.environ.get("NFL2K5_B81_FINAL_BUILD", "")


def project_cards(folder):
    doc = json.loads((folder / cards.PROJECTS[0]).read_text(encoding="utf-8"))
    return {f"helm_{'h' if e['side'] == 'home' else 'a'}{e['asset_code']}_{int(e['style'])}_{int(e['resolution'])}": Path(e["png"])
            for e in doc["edits"] if e.get("kind") == "team_select" and e["family"] == "helm"}


class List(unittest.TestCase):
    def test_helmet_cards_of_the_32_clubs_in_both_sizes(self):
        rows = cards.smooth_rows()
        self.assertGreater(len(rows), 200)
        for name, row in rows.items():
            family, code, style, size = name.split("_")
            self.assertEqual(family, "helm", name)
            self.assertIn(f"helm_{code}_{style}_{'128' if size == '256' else '256'}", rows, "one size is missing")
            self.assertIn(code[1:], [f"{i:02d}" for i in range(31)] + ["37"], name)
            self.assertNotEqual(row["source_rgba_sha256"], row["new_rgba_sha256"], name)


class Install(unittest.TestCase):
    """The replacement on a small made-up folder: only the known picture, all or nothing, hard links kept apart."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup); self.dir = Path(temp.name)
        for sub in ("art", "older", "src/assets/files"):
            (self.dir / sub).mkdir(parents=True)
        self.src, self.art = self.dir / "src", self.dir / "art"
        rng, rows, edits = np.random.default_rng(1), {}, []
        for side, letter in (("home", "H"), ("away", "A")):
            old, new = (rng.integers(0, 255, (256, 256, 4), np.uint8) for _ in range(2)); name = f"helm_{letter.lower()}00_0_256"
            Image.fromarray(old).save(self.dir / f"older/{name}.png"); os.link(self.dir / f"older/{name}.png", self.src / f"assets/files/{name}.png")
            Image.fromarray(new).save(self.art / f"00{letter}0.png")
            rows[name] = dict(source_rgba_sha256=cards.pixels(old), new_rgba_sha256=cards.pixels(new), smooth=True)
            edits.append(dict(kind="team_select", family="helm", resolution=256, asset_code="00", side=side, style=0, png=str(self.src / f"assets/files/{name}.png")))
        self.rows = rows
        (self.src / cards.PROJECTS[0]).write_text(json.dumps(dict(edits=edits)))
        patch = mock.patch.object(cards, "smooth_rows", lambda doc=None: self.rows); patch.start(); self.addCleanup(patch.stop)

    def state(self, folder):
        return [cards.picture(p) for p in sorted((self.dir / folder).glob("*.png"))]

    def test_the_known_pictures_are_replaced_once_and_the_older_folder_keeps_its_own(self):
        before = self.state("older")
        self.assertEqual(cards.install(self.src, self.art), (2, []))
        self.assertEqual(self.state("src/assets/files"), [self.rows[n]["new_rgba_sha256"] for n in sorted(self.rows)])
        self.assertEqual(self.state("older"), before)
        self.assertEqual(cards.install(self.src, self.art), (0, []))

    def test_an_earlier_card_of_the_list_is_replaced_too(self):
        for row in self.rows.values():
            row.update(earlier=[row["source_rgba_sha256"]], source_rgba_sha256="0" * 64)
        self.assertEqual(cards.install(self.src, self.art), (2, []))

    def test_a_foreign_picture_stops_everything(self):
        name = "helm_h00_0_256"; file = self.src / f"assets/files/{name}.png"
        file.unlink(); Image.new("RGBA", (256, 256), (9, 9, 9, 255)).save(file); before = self.state("src/assets/files")
        count, problems = cards.install(self.src, self.art)
        self.assertEqual((count, len(problems)), (1, 1)); self.assertIn(name, problems[0])
        self.assertEqual(self.state("src/assets/files"), before)

    def test_a_picture_that_is_not_the_approved_one_is_refused(self):
        Image.new("RGBA", (256, 256), (9, 9, 9, 255)).save(self.art / "00H0.png")
        self.assertEqual(len(cards.install(self.src, self.art)[1]), 1)


@unittest.skipUnless((SOURCES / cards.PROJECTS[0]).is_file(), "set NFL2K5_B81_STANDARD_SOURCES to the 128 MB source folder")
class SourceFolder(unittest.TestCase):
    def test_every_card_is_in_place_and_survives_import_and_cleanup(self):
        import nfl_tset_png_import as palette
        from mod_editor.core import nfl2k5_menu_helmet_fixes as fixes
        have = project_cards(SOURCES)
        for name, row in cards.smooth_rows().items():
            with self.subTest(card=name):
                with Image.open(have[name]) as image:
                    rgba = np.asarray(image.convert("RGBA"), dtype=np.uint8)
                self.assertEqual(cards.pixels(rgba), row["new_rgba_sha256"])
                colours, levels, _ = palette.quantize_levels([palette.MipLevel(0, rgba.shape[1], rgba.shape[0], rgba.tobytes())])
                self.assertEqual(palette.rgba_from_indices(levels[0], colours), rgba.tobytes(), "the import changes the picture")
                if name.split("_")[2] == "0":
                    self.assertFalse(fixes.needs_cleanup(name[6:8], rgba), "the card cleanup would change the picture")


@unittest.skipUnless(DISC, "set NFL2K5_B81_FINAL_BUILD to a finished disc")
class FinishedDisc(unittest.TestCase):
    def test_the_cards_on_the_disc_are_the_listed_ones(self):
        self.assertEqual(cards.disc_misses(DISC), [])


if __name__ == "__main__":
    unittest.main()
