"""Beta 81: what a user reads in the Studio and its start documents: no private names, the current pack, true presets."""
import os
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MOD_STUDIO_NO_UPDATE_CHECK", "1")

from mod_editor.core import mod_build  # noqa: E402

START = ("docs/START_HERE.md", "docs/mod_editor/install_softdrink_2k28.md", "docs/mod_editor/2k5_mod_studio_faq.md")


class StartDocuments(unittest.TestCase):
    def test_the_64_mb_pack_is_not_an_old_version(self):
        for name in START + ("STATUS.md", "mod_editor/gui/studio_qt.py"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"v0\.9 (experimental|`-?64|64 MB pack)|published v0\.9", text), name)

    def test_the_scorebug_answer_agrees_with_the_presets(self):
        on = {name: mod_build.apply_preset(mod_build.BuildPlan("a.iso", "b.iso"), name).scorebug_runtime
              for name in ("softdrink_basic", "softdrink_advanced", "softdrink_experimental")}
        self.assertEqual(on, dict(softdrink_basic=False, softdrink_advanced=False, softdrink_experimental=True))
        self.assertNotIn("off in\nall presets", (ROOT / START[2]).read_text(encoding="utf-8"))


try:
    from PyQt5.QtWidgets import QApplication
except ImportError:
    QApplication = None


@unittest.skipIf(QApplication is None, "PyQt5 is not installed")
class BuildOptions(unittest.TestCase):
    def test_every_option_help_is_free_of_private_names_and_true_about_the_presets(self):
        self.app = QApplication.instance() or QApplication([])
        from mod_editor.gui.build_panel_qt import BuildPanel
        panel = BuildPanel()
        self.addCleanup(panel.deleteLater)
        presets = [mod_build.apply_preset(mod_build.BuildPlan("a.iso", "b.iso"), name) for name in mod_build.PRESETS]
        for key, box in panel._boxes().items():
            helper = panel._helpers.get(key)
            text = " ".join((box.text(), box.toolTip(), helper.text() if hasattr(helper, "text") else ""))
            with self.subTest(key):
                self.assertIsNone(re.search(r"\bNoah\b|/media/|/home/", text), text)
                if re.search(r"off in (every|all|any) preset|all presets are off", text, re.I):
                    self.assertFalse([p for p in presets if getattr(p, key, None) not in (None, False, "", (), "off")], text)


if __name__ == "__main__":
    unittest.main()
