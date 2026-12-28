"""APF Studio: Team Independence is offered only where its plan is part of the program (beta 82)."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication

from mod_editor.apf_studio import gui, uniform_independence


class TeamIndependenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_team_independence_is_shown_only_when_its_plan_is_there(self):
        page = gui.UniformStudioPage(gui.ApfStudioFacade(), lambda *_: None)
        self.addCleanup(page.deleteLater)
        names = [page.tabs.tabText(index) for index in range(page.tabs.count())]
        self.assertEqual("Team Independence" in names, uniform_independence.plan_available())
        with patch.object(uniform_independence, "plan_available", return_value=True):
            whole = gui.UniformStudioPage(gui.ApfStudioFacade(), lambda *_: None)
        self.addCleanup(whole.deleteLater)
        self.assertEqual(whole.tabs.tabText(2), "Team Independence")


if __name__ == "__main__":
    unittest.main()
