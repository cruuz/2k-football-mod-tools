"""Installing a pack whose finished disc is not byte-identical to the author's says so plainly (coordinator, 12/10).

A file-copy (format 3) install verifies every file the pack writes, and its receipt says matches_author_result False
when the whole image still differs from the author's (another layout or other files). The Share page said only "every
game file verified" and the CLI said nothing. Both now add a plain warning; it is never an error. Failing first at
d916e8a11: no warning in either.
"""
from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
for entry in (ROOT, ROOT / "tools"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))


def receipt(path, matches):
    return {"name": "SOFTDRINK", "format": 3, "mode": "file-copy", "files_verified": 12, "elapsed_seconds": 3,
            "memory_tip": "", "target": {"path": str(path), "matches_author_result": matches,
                                         "all_game_files_verified": True}}


class CliWarning(unittest.TestCase):
    def run_cli(self, matches):
        import nfl2k5_modpack as cli
        args = SimpleNamespace(pack="p.2k5patch", in_place=None, source="in.iso", out="out.iso", overwrite=False,
                               no_hash=False, json=False)
        out = io.StringIO()
        with mock.patch.object(cli.modpack, "load", return_value=object()), \
                mock.patch.object(cli.modpack, "apply", return_value=receipt("out.iso", matches)), \
                mock.patch("mod_editor.core.nfl2k5_marks_store.after_install"), redirect_stdout(out):
            self.assertEqual(cli.cmd_apply(args), 0)
        return out.getvalue()

    def test_the_cli_warns_and_succeeds(self):
        self.assertIn("warning: the finished disc is not byte-identical", self.run_cli(False))
        self.assertNotIn("warning", self.run_cli(True))
        self.assertNotIn("warning", self.run_cli(None))


class PageWarning(unittest.TestCase):
    def test_the_share_page_warns_and_still_says_ready(self):
        from PyQt5.QtWidgets import QApplication, QMessageBox
        from mod_editor.gui.share_panel_qt import SharePanel
        app = QApplication.instance() or QApplication([])
        panel = SharePanel()
        self.addCleanup(lambda: (panel.deleteLater(), app.processEvents()))
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "mod.iso"
            target.write_bytes(b"disc")
            with mock.patch.object(QMessageBox, "exec_", lambda box: 0):
                panel._apply_done(receipt(target, False))
                warned = panel.apply_status.text()
                panel._apply_done(receipt(target, True))
                plain = panel.apply_status.text()
        self.assertTrue(warned.startswith("Disc ready"))
        self.assertIn("not byte-identical to the pack author's disc", warned)
        self.assertNotIn("not byte-identical", plain)


if __name__ == "__main__":
    unittest.main()
