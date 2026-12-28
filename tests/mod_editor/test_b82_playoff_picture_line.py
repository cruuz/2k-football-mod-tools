"""The line "Click here for the the complete Playoff Picture" has one "the" (b82). The text only, in its own room; Full and LITE.

Read from the pinned USA XBE; no game is started."""
from pathlib import Path
import re
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mod_editor.core import nfl2k5_playoff_picture as picture
from mod_editor.core import nfl2k5_season_length as season
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_my_career_fixture import XBE
from tests.nfl2k5_supersim_draft_fixture import retail_bytes

LINE, POINTER = 0xEB7F10, 0xAED194
OLD = 'Click here for the the complete |LINK|Playoff Picture|LINK| %s'
NEW = 'Click here for the complete |LINK|Playoff Picture|LINK| %s'
TWICE = 'the the'.encode('utf-16le')


@unittest.skipUnless(XBE.is_file(), 'pinned USA XBE required')
class PlayoffPictureLineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.before = season.apply(cls.retail)[0]
        cls.after = picture.apply(cls.before)[0]

    @staticmethod
    def put(payload, label):
        """The program as a build before this text left it: the site as in 2004, the section sealed again."""
        site = next(s for s in picture.sites() if s.label == label)
        out = bytearray(payload)
        at = season._offset(out, site.va)
        out[at:at + site.size] = site.retail
        section = picture._section_for_offset(picture._sections(bytes(out)), at)
        out[section.header_offset + 36:section.header_offset + 56] = picture.section_digest(bytes(out), section)
        return bytes(out)

    def test_the_line_says_the_once_and_keeps_its_link_and_its_value(self):
        room = 2 * (len(OLD) + 1)
        self.assertEqual(XbeImage(self.retail).read(LINE, room), (OLD + '\0').encode('utf-16le'))
        self.assertEqual(XbeImage(self.after).read(LINE, room), NEW.encode('utf-16le').ljust(room, b'\0'))
        self.assertEqual(re.findall(r'\|LINK\||%s', OLD), re.findall(r'\|LINK\||%s', NEW))
        self.assertEqual((self.retail.count(TWICE), self.after.count(TWICE)), (1, 0))

    def test_only_one_table_entry_reads_it_and_what_follows_stands_where_it_was(self):
        for payload in (self.retail, self.after):
            at = [m.start() for m in re.finditer(re.escape(struct.pack('<I', LINE)), payload)]
            self.assertEqual(at, [season._offset(payload, POINTER)])
        behind = LINE + 2 * (len(OLD) + 1)
        self.assertEqual(XbeImage(self.after).read(behind, 64), XbeImage(self.before).read(behind, 64))

    def test_an_install_without_the_later_texts_gets_them_and_any_other_mixture_is_refused(self):
        self.assertEqual(picture.status(self.after), 'applied')
        without_line = self.put(self.after, 'teaser_one_the')                        # the previews of beta 81
        without_both = self.put(without_line, 'bubble_status_label')                # the released v0.9
        for payload in (without_line, without_both):
            self.assertEqual(picture.status(payload), 'previous')
            result, receipt = picture.apply(payload)
            self.assertEqual(result, self.after)
            self.assertEqual(receipt['upgraded_from'], 'previous (before the later texts)')
        self.assertEqual(picture.status(self.put(self.after, 'bubble_status_label')), 'foreign')     # no build ever wrote this


if __name__ == '__main__':
    unittest.main()
