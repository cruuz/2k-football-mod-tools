"""SportsCenter's new look goes onto a FINISHED build: earlier steps change two scenes of its file (the header widths of the text fit, the helmets of the
replay wipes), and they recognise the new look afterwards."""
from __future__ import annotations

import struct
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_b81_text_fit as fit, nfl2k5_espn_wipes_boards as wipes, nfl2k5_sportscenter_look as show

RETAIL = Path("/media/user/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso")


@unittest.skipUnless(RETAIL.is_file(), "needs the original disc")
class Beneath(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with show._image(RETAIL) as archive:
            cls.cards = show._states(archive)["cards"][2]
        cls.new = show.compile_region(cls.cards, show._toss(RETAIL))
        cls.helmets = next(row for row in wipes._pins()["resources"] if row["name"] == "helmetbumper")

    def test_the_file_as_a_finished_build_leaves_it(self):
        wide = bytearray(self.cards)
        for _label, record, width in fit.SCENE_WIDTH_SITES:
            self.assertEqual(struct.unpack_from("<f", wide, width - fit.SCENE_PACK_BASE)[0], 190.0)
            struct.pack_into("<f", wide, width - fit.SCENE_PACK_BASE, fit.SCENE_WIDTH_NEW)
        self.assertEqual(show.sha(bytes(wide)), show.BENEATH[0])
        self.assertEqual((self.helmets["outer_index"], self.helmets["chunk_offset"], self.helmets["span_size"]), (show.OUTER, show.HELMETS_AT, show.HELMETS_SIZE))
        self.assertEqual(len(set(show.BENEATH) | set(show.PINS)), 6)

    def test_the_replay_wipes_take_the_shows_helmets_for_applied(self):
        span = self.new[show.HELMETS_AT:show.HELMETS_AT + show.HELMETS_SIZE]
        self.assertEqual(show.sha(span), show.HELMETS_PINS[0])
        self.assertEqual(wipes._state(span, self.helmets), "applied")
        self.assertEqual(wipes._state(bytes(len(span)), self.helmets), "foreign")

    def test_the_text_fit_takes_the_new_cards_for_applied(self):
        scenes = [(label, record, width) for label, record, width in fit.SCENE_WIDTH_SITES]
        for cards, state in ((self.cards, "retail"), (self.new, "applied"), (bytes(len(self.cards)), "foreign")):
            read = lambda _pack, at, size, cards=cards: cards[at - fit.SCENE_PACK_BASE:at - fit.SCENE_PACK_BASE + size]
            self.assertEqual(set(fit._site_states(read, [], scenes)), {state})


if __name__ == "__main__":
    unittest.main()
