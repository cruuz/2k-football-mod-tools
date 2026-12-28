"""The pop-ups' signed sack yards compose with MyCareer (beta 81).

``nfl2k5_espn_cards`` reads a player's sack yards with their sign (0x24EFE8).  The instruction lies in a stretch MyCareer
watches (``nfl2k5_my_career_mode.GUARDS``: 0x24DF60, 0x1A00 bytes): without knowing it, MyCareer read a right program as
"foreign".  It accepts that instruction only beside the pop-ups' complete program.  No retail bytes here.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for entry in (REPO, REPO / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from mod_editor.core import nfl2k5_espn_cards as cards, nfl2k5_espn_panels as panels  # noqa: E402
from mod_editor.core import nfl2k5_my_career_mode as mode  # noqa: E402
from tests.nfl2k5_my_career_fixture import XBE  # noqa: E402


def lay(payload, places):
    """``payload`` with other bytes at some places, every section's digest made anew."""
    from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest
    from mod_editor.core.nfl2k5_cave_oracle import XbeImage
    image, out = XbeImage(payload), bytearray(payload)
    for va, data in places:
        at = image.offset(va, len(data))
        out[at:at + len(data)] = data
    for section in _sections(payload):
        out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    return bytes(out)


class ShapeTests(unittest.TestCase):
    def test_of_the_pop_ups_places_only_the_players_sack_yards_lie_in_a_watched_stretch(self):
        inside = {name for name, (va, _retail, new) in panels.PROGRAM.items()
                  if any(start < va + len(new) and va < start + size for start, size, _digest in mode.GUARDS)}
        self.assertEqual(inside, {"sack_yards"})


@unittest.skipUnless(XBE.is_file(), "the private USA default.xbe is not on this machine")
class CompositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.places = [(va, new) for va, _retail, new in panels.PROGRAM.values()]
        cls.retail = XBE.read_bytes()
        cls.career = mode.apply(cls.retail)[0]
        cls.both = lay(cls.career, cls.places)                        # the build's order: MyCareer, then the pop-ups

    def test_mycareer_is_read_right_before_and_after_the_pop_ups(self):
        self.assertEqual((mode.status(self.career), panels.program_status(self.career)), ("applied", "retail"))
        self.assertEqual((mode.status(self.both), panels.program_status(self.both)), ("applied", "applied"))

    def test_without_mycareer_the_pop_ups_leave_it_retail(self):      # as on a LITE disc
        self.assertEqual(mode.status(lay(self.retail, self.places)), "retail")

    def test_only_the_exact_instruction_beside_the_complete_pop_ups_counts(self):
        va = cards.SACK_YARDS_VA
        alone = lay(self.career, [(va, cards.SACK_YARDS_SIGNED)])
        self.assertEqual((mode.status(alone), panels.program_status(alone)), ("foreign", "mixed"))
        for data in (bytes.fromhex("0fbe4006"), bytes.fromhex("0fbf4004")):
            self.assertEqual(mode.status(lay(self.both, [(va, data)])), "foreign", data.hex())
        self.assertEqual(mode.status(lay(self.both, [(va + 4, b"\x90")])), "foreign")
        # the original instruction beside the other places: nothing of MyCareer's is touched
        self.assertEqual(mode.status(lay(self.both, [(va, cards.SACK_YARDS_RETAIL)])), "applied")


if __name__ == "__main__":
    unittest.main()
