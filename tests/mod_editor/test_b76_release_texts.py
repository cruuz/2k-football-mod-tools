"""What nobody has seen in the game keeps its label; what was seen has none."""
import json
import os
from pathlib import Path
import sys
import unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from PyQt5.QtWidgets import QApplication
from mod_editor.gui.build_panel_qt import BuildPanel
from mod_editor.gui import option_texts

class ReleaseTexts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def test_seen_options_have_no_label_and_unseen_ones_keep_it_after_a_disc_is_read(self):
        panel=BuildPanel()
        try:
            panel.apply_state(dict(path='source.iso',container='xiso',
                                   **{k:'retail' for k in panel._boxes()}))
            for key in ('widescreen','camera','classic_teams','team_names_2026','two_minute_drill'):
                with self.subTest(key=key):
                    self.assertIn(key,option_texts.seen_keys())
                    self.assertNotIn(option_texts.NOT_SEEN,panel._badges[key].text())
            for key in ('espn25_era_rules','qb_spy','screen_hooks','historic_stock_books'):
                with self.subTest(key=key):
                    self.assertNotIn(key,option_texts.seen_keys())
                    self.assertEqual(panel._static_badges[key],option_texts.NOT_SEEN)
            self.assertIn('team-color star',panel.player_star_check.text())
            self.assertNotIn('gold star',panel._helpers['player_star'].text())
            self.assertIn('Night games were not looked at yet',panel._detail_labels['player_star'].text())
            self.assertIn('A whole franchise was not tried',panel._detail_labels['reserves_16'].text())
        finally:panel.deleteLater();self.app.processEvents()

    def test_houston_name_and_unwitnessed_era_and_marks_scopes(self):
        self.assertEqual(json.loads((ROOT/'data/nfl2k5_board_kit/s37.json').read_text())['name'],'Reliant Stadium')
        caps={c['id']:c for c in json.loads((ROOT/'mod_editor/capabilities/registry.v1.json').read_text())['capabilities']}
        for key in ('nfl2k5.scorebug_presentation.espn_marks_2026','nfl2k5.scorebug_presentation.espn_wipes_boards_2026'):
            self.assertEqual(caps[key]['runtime']['status'],'not-tested')
        self.assertIn('102 lineups',caps['nfl2k5_xbox.position_pool_filters']['runtime']['scope'])

if __name__=='__main__':unittest.main()
