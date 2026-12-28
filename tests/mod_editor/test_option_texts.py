"""b81: what the option rows say. Plain words, at most two sentences, one quiet label for what nobody has seen yet."""
import os
from pathlib import Path
import re
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PyQt5.QtWidgets import (QAbstractButton, QApplication, QComboBox, QGroupBox, QLabel, QWidget)  # noqa: E402

from mod_editor.gui import option_texts as texts  # noqa: E402

#: Words that were notes to ourselves, not help for a player.
NOT_FOR_PLAYERS = re.compile(r"EXPERIMENTAL /|unwitness|\bPatch:|\bRetail:|\bHUD\b|\blab\b|interlaced|projected marker"
                             r"|not yet tested|\(experimental|unproved|no Xbox", re.I)
SENTENCE_END = re.compile(r"[.!?](?=\s+[A-Z0-9])")


def sentences(text: str) -> int:
    text = re.sub(r"\bU\.S\. |\bvs\. ", "US ", text.strip())
    return len(SENTENCE_END.findall(text)) + 1 if text else 0


def shown_texts(page: QWidget):
    for widget in page.findChildren(QWidget):
        if isinstance(widget, (QLabel, QAbstractButton)):
            yield widget.text()
        if isinstance(widget, QGroupBox):
            yield widget.title()
        if isinstance(widget, QComboBox):
            yield from (widget.itemText(index) for index in range(widget.count()))
        yield widget.toolTip()
        yield widget.accessibleName()


class Table(unittest.TestCase):
    def test_every_help_is_two_sentences_at_most_and_plain(self):
        for key, (label, badge, help_text, more) in texts._ROWS.items():
            with self.subTest(key=key):
                self.assertLessEqual(sentences(help_text), 2, help_text)
                self.assertTrue(help_text)
                for text in (label, help_text, more):
                    self.assertIsNone(NOT_FOR_PLAYERS.search(text), text)
                    self.assertNotIn("\u2014", text)
                self.assertIn(badge, (texts.SHUFFLE_BADGE,) if key == "music_shuffle" else (texts.SEEN, texts.NOT_SEEN))

    def test_the_quiet_label_has_no_capitals_and_stays_until_somebody_saw_it(self):
        self.assertEqual(texts.NOT_SEEN, "Not seen in the game yet")
        for old in ("EXPERIMENTAL / UNWITNESSED", "ADVANCED / UNWITNESSED", texts.NOT_SEEN):
            self.assertEqual(texts.shown_badge("momentum", old), texts.NOT_SEEN)
            self.assertEqual(texts.shown_badge("widescreen", old), "")
            self.assertEqual(texts.shown_badge("an option without a row", old), texts.NOT_SEEN)
        self.assertEqual(texts.shown_badge("widescreen", "Full supported disc required"), "Full supported disc required")
        self.assertEqual(texts.shown_badge("team_sleeves", "EXPERIMENTAL / UNWITNESSED (needs Hair styles)"), "Needs Hair styles")

    def test_widescreen_says_what_to_set_in_xemu_and_which_menus_keep_their_bars(self):
        row = texts.row_text("widescreen", "Widescreen 16:9 (experimental)", "", "EXPERIMENTAL / UNWITNESSED")
        self.assertEqual((row.label, row.badge), ("Widescreen 16:9", ""))
        self.assertIn("aspect ratio to 16:9", row.help)
        self.assertIn("the new menus fill it too, the original menus (LITE or new menus off) keep black bars", row.help)

    def test_the_options_own_text_loses_its_status_words_only(self):
        self.assertEqual(texts.plain_details("EXPERIMENTAL / UNWITNESSED. Retail: no huddle. Patch: a huddle at 5 yards. "
                                             "No Xbox run was made."),
                         "Original game: no huddle. With this on: a huddle at 5 yards.")


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def check(self, page, helpers):
        try:
            for text in shown_texts(page):
                found = NOT_FOR_PLAYERS.search(text)
                self.assertIsNone(found, found and text[max(0, found.start() - 80):found.end() + 80])
            for key, label in helpers.items():
                with self.subTest(key=key):
                    self.assertLessEqual(sentences(label.text()), 2, label.text())
        finally:
            page.deleteLater()
            self.app.processEvents()

    def test_build_page(self):
        from mod_editor.core import mod_build
        from mod_editor.gui.build_panel_qt import BuildPanel
        page = BuildPanel(available=mod_build.availability())
        page.apply_state(dict(path="source.iso", container="xiso", **{key: "retail" for key in page._boxes()}))
        self.assertEqual(page._badges["widescreen"].text(), "")
        self.assertEqual(page._badges["momentum"].text(), texts.NOT_SEEN)
        self.check(page, page._helpers)

    def test_gameplay_page(self):
        from mod_editor.gui.gameplay_patches_panel_qt import GameplayPatchesPanel
        page = GameplayPatchesPanel()
        self.check(page, page._helpers)


if __name__ == "__main__":
    unittest.main()
