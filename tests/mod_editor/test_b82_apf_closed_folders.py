"""APF Studio: a folder this account may not write in is said at once and in words (beta 82).

On Windows Python's tempfile tried 2,147,483,647 names there, so every export, save and build hung; since the tries are bounded
it said only "No usable temporary file name found"."""

import ast
import errno
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mod_editor.apf_studio import build, project, roster_workspace
from mod_editor.core import platform_compat
from tests.mod_editor.test_apf_studio_safety import _source

ROOT = Path(__file__).resolve().parents[2]


class ClosedFolderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()

    def refused(self, work):
        """The refusal as Windows gives it: bounded tempfile, and a probe that may not make a file."""
        def closed(*_args, **_kwargs):
            raise FileExistsError(errno.EEXIST, "No usable temporary file name found")
        words = platform_compat.folder_not_writable(self.folder)
        with patch.object(platform_compat.tempfile, "mkstemp", closed), patch.object(platform_compat.tempfile, "mkdtemp", closed), patch.object(
                platform_compat, "output_folder_problem", return_value=words), self.assertRaises(PermissionError) as caught:
            work()
        self.assertEqual(str(caught.exception), words)

    def test_saving_a_project_or_a_plan_and_building(self):
        self.refused(lambda: project.save_project(self.folder / "a.apf2k8mod", source_sha256="a" * 64, modifications=()))
        self.refused(lambda: roster_workspace.save_reserve_plan(roster_workspace.ReserveRosterPlan.empty(),
                                                                self.folder / f"a{roster_workspace.FILE_EXTENSION}"))
        game = self.folder / "game"
        game.mkdir()
        with patch.object(build, "_require_build_space"):
            self.refused(lambda: build.ApfBuildService(_source(game)).build((), self.folder / "out"))
        self.assertEqual([path.name for path in self.folder.iterdir()], ["game"])

    def test_no_module_calls_tempfile_itself_in_a_chosen_folder(self):
        own = {"replacements_root", "cache_root"}       # the Studio's own private folders
        found = []
        for path in sorted((ROOT / "mod_editor/apf_studio").glob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "tempfile"):
                    place = next((ast.unparse(item.value) for item in node.keywords if item.arg == "dir"), "")
                    if any(word in place for word in ("destination.parent", "output", "out_volume")) and not any(word in place for word in own):
                        found.append(f"{path.name}:{node.lineno} {place}")
        # the thumbnails' destination is inside the private cache
        self.assertEqual([row for row in found if not row.startswith("team_art.py")], [])


if __name__ == "__main__":
    unittest.main()
