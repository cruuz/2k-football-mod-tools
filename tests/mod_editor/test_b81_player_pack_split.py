"""b81: the players' pack without the editable sources. Installing needs one file and misses nothing; the sources file is
only for Customize. Synthetic files, the real exporter, installer, logo store and Share page."""
import json
import os
from pathlib import Path
import sys
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(Path(__file__).parent)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from mod_editor.core import modpack as m, modpack_files as files, modpack_sources as sources, nfl2k5_marks_store as store
from test_nfl2k5_marks_store import StoreFixture


class SplitFixture(StoreFixture):
    """``self.pack`` is the pack with everything inside, ``self.player`` and ``self.bundle`` the same release split."""

    def setUp(self):
        super().setUp()
        folder = self.pack.parent
        recipe = m.load(self.pack).manifest.raw["recipe"]
        self.assets = {"assets/trees/logos/" + p.relative_to(folder / "marks").as_posix(): p
                       for p in (folder / "marks").rglob("*") if p.is_file()}
        big = folder / "sheet.png"
        big.write_bytes(os.urandom(200_000))
        self.assets.update({"assets/documents/project.json": folder / "project.json", "assets/trees/art/sheet.png": big})
        frozen = folder / "frozen.json"
        frozen.write_text(json.dumps(recipe), encoding="utf-8")
        self.bundle = folder / "SOFTDRINK-sources.2k5sources"
        self.recipe, self.kept = sources.split(self.bundle, recipe, self.assets, frozen=frozen)
        self.player = folder / "players-pack.2k5patch"      # not the full pack's name in other letters: one file on Windows
        files.export(folder / "base.iso", folder / "built.iso", self.player, name="SOFTDRINK 2K28", recipe=self.recipe,
                     source_assets=self.kept, require_retail=False)


class SplitTests(SplitFixture, unittest.TestCase):
    def test_the_pack_keeps_what_the_installer_reads_and_the_bundle_has_everything(self):
        self.assertIn("assets/documents/frozen-recipe.json", self.kept)
        self.assertTrue(all(n.startswith("assets/trees/logos/") or n.endswith("frozen-recipe.json") for n in self.kept))
        self.assertGreater(self.bundle.stat().st_size, 200_000)
        self.assertNotIn("assets/trees/art/sheet.png", [a["member"] for a in m.load(self.player).manifest.raw["assets"]])
        out = self.root / "unpacked"
        sources.extract_bundle(self.bundle, out, self.recipe["sources_bundle"])
        for name, path in self.assets.items():
            self.assertEqual((out / name).read_bytes(), path.read_bytes(), name)

    def test_both_packs_install_the_same_disc_and_the_logos_are_saved(self):
        base, discs = self.pack.parent / "base.iso", []
        for number, pack in enumerate((self.pack, self.player)):
            loaded, target = m.load(pack), self.root / f"disc{number}.iso"
            receipt = store.after_install(loaded, m.apply(loaded, base, target))
            self.assertNotIn("official_marks_error", receipt)
            self.assertIsNotNone(receipt.get("official_marks"))
            discs.append(target.read_bytes())
        self.assertEqual(discs[0], discs[1])
        self.assertEqual(discs[0], (self.pack.parent / "built.iso").read_bytes())

    def test_a_marks_tree_that_is_not_among_the_sources_is_refused(self):
        assets = {n: p for n, p in self.assets.items() if "/logos/" not in n}
        with self.assertRaisesRegex(m.ModpackError, "official marks"):
            sources.split(self.root / "x.2k5sources", self.recipe, assets)
        with self.assertRaisesRegex(m.ModpackError, "needs a recipe with sources"):
            sources.split(self.root / "x.2k5sources", self.recipe, {})
        with self.assertRaisesRegex(m.ModpackError, "2k5sources at the end"):
            sources.split(self.root / "x.zip", self.recipe, self.assets)


class SplitPageTests(SplitFixture, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def wait(self, busy):
        until = time.monotonic() + 60
        while busy() and time.monotonic() < until:
            self.app.processEvents()
            time.sleep(.01)
        self.app.processEvents()
        self.assertFalse(busy())

    def panel(self):
        from mod_editor.gui.share_panel_qt import SharePanel
        panel = SharePanel()
        self.notices, self.recipes = [], []
        panel._notify = lambda *args: self.notices.append(args)
        panel.customization_ready.connect(self.recipes.append)
        self.addCleanup(self.app.processEvents)
        self.addCleanup(panel.deleteLater)
        return panel

    def test_one_line_names_the_sources_file_and_the_whole_pack_keeps_its_old_line(self):
        panel = self.panel()
        panel.load_pack(self.player)
        text = panel.pack_summary.text()
        self.assertIn("Installing needs nothing else.", text)
        self.assertIn(self.bundle.name, text)
        self.assertNotIn("Sources:", text)
        panel.load_pack(self.pack)
        self.assertIn("Sources:", panel.pack_summary.text())
        self.assertNotIn("Installing needs nothing else.", panel.pack_summary.text())

    def test_install_without_the_sources_file_reports_a_ready_disc_and_no_error(self):
        self.bundle.unlink()
        panel = self.panel()
        panel.load_pack(self.player)
        panel.source_field.setText(str(self.pack.parent / "base.iso"))
        panel.target_field.setText(str(self.root / "share.iso"))
        panel.start_file_install()
        self.wait(lambda: panel.busy)
        self.assertEqual([n[1] for n in self.notices], ["Disc ready"], self.notices)
        self.assertNotIn("could not", self.notices[0][2])
        self.assertIsNotNone(store.registered_source())

    def test_customize_works_with_the_file_and_says_what_is_missing_without_it(self):
        from mod_editor.gui.share_panel_qt import QFileDialog
        panel = self.panel()
        with mock.patch.object(QFileDialog, "getExistingDirectory", return_value=str(self.root / "custom")), \
                mock.patch.object(QFileDialog, "getOpenFileName", side_effect=[(str(self.player), ""), ("", "")]):
            panel.customize_softdrink()
        self.assertEqual((self.recipes, self.notices), ([], []))
        self.assertIn(self.bundle.name, panel.apply_status.text())
        self.assertIn("Installing works without it", panel.apply_status.text())
        with mock.patch.object(QFileDialog, "getExistingDirectory", return_value=str(self.root / "custom")), \
                mock.patch.object(QFileDialog, "getOpenFileName", side_effect=[(str(self.player), ""), (str(self.bundle), "")]):
            panel.customize_softdrink()
            self.wait(lambda: panel.busy)
        self.assertEqual(len(self.recipes), 1, self.notices)
        self.assertTrue(Path(self.recipes[0]["overrides"]["official_marks_pack"]).is_dir())


if __name__ == "__main__":
    unittest.main()
