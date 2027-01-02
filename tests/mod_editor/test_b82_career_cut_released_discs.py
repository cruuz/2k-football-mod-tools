"""An update of a released disc brings the cure for MyPlayer's cut too (b82): exactly its 19 places, nothing else.

SOFTDRINK 2K28 v0.8 and v0.9 have MyCareer, and the Studio brings their economy up to this release's when it updates them. With it
comes the weekly cover of the kickers, which let a created kicker or punter behind a better one go. Compared here: the executable
the update ends on, with and without the cure. The older MyCareer itself stays as it was released; its word for MyPlayer's record
lies where this release's does.
"""
import os
from pathlib import Path
import struct
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mod_editor.core import mod_build
from mod_editor.core import nfl2k5_franchise_economy as economy
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core import nfl2k5_practice_squad as squad
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor import test_b81_v09_update_catch_up as update

RELEASED = {name: Path(os.environ.get(key, '') or 'missing')
            for name, key in (('v0.8', 'NFL2K5_V08_XBE'), ('v0.9', 'NFL2K5_V09_RELEASED_XBE'))}
HEADERS = 0x1000                                                     # the sections' checksums follow every change


def without_the_cure():
    return mock.patch.object(economy, 'with_career_pick', side_effect=lambda payload: payload)


class ReleasedDiscs(unittest.TestCase):
    def same_but_the_places(self, plain, cured):
        """`cured` is `plain` with the 19 places as the cure writes them for this disc's MyCareer."""
        state = mode.legacy.allocations(cured)[1]['va']
        places = economy.career_pick_sites(state)
        self.assertEqual((len(places), len(plain)), (19, len(cured)))
        image, expected = XbeImage(plain), bytearray(plain)
        for va, before, after in places:
            self.assertEqual(image.read(va, len(before)), before, hex(va))
            at = image.offset(va, len(after))
            expected[at:at + len(after)] = after
        self.assertEqual(bytes(expected[HEADERS:]), cured[HEADERS:])
        self.assertEqual(economy.without_career_pick(cured), plain)       # the checksums too
        self.assertEqual([economy.status(p) for p in (plain, cured)], ['applied'] * 2)
        self.assertEqual([economy.career_pick_status(p) for p in (plain, cured)], ['absent', 'applied'])
        self.assertEqual(mode.status(cured, context=False), mode.status(plain, context=False))
        self.assertEqual(squad.status(cured), squad.status(plain))

    def test_the_economy_of_a_released_executable(self):
        for name, path in RELEASED.items():
            with self.subTest(release=name):
                if not path.is_file():
                    self.skipTest(f'the released {name} default.xbe is absent')
                released = path.read_bytes()
                self.assertEqual((economy.status(released), economy.career_pick_status(released)), ('legacy', 'absent'))
                self.assertTrue(mode.previous_revision(released))
                with without_the_cure():
                    plain = economy.apply(released)[0]
                cured, receipt = economy.apply(released)
                self.same_but_the_places(plain, cured)
                self.assertEqual(len(receipt['beside_mycareer']), 19)
                self.assertEqual(mode.previous_revision(cured), mode.previous_revision(released))
                self.assertEqual(economy.apply(cured)[0], cured)

    def test_the_older_mycareer_keeps_him_in_the_same_word(self):
        code, data = 0x14F8000, 0x1600000
        word, uses = struct.pack('<I', data + economy.CAREER_PLAYER), []
        for revision in (False, 'beta-80', 'beta-79'):
            blob, labels = mode.code_for(code, data, previous=revision)
            start = labels['primary'] - code
            uses.append((blob.count(word), bytes(blob[start:start + 64]).count(word)))
        # b81.2 wrote the save's loader shorter (one direct reference fewer there); who he is, primary reads from the same word
        self.assertEqual([in_primary for _all, in_primary in uses], [1] * 3)
        self.assertEqual(uses[1:], [(5, 1)] * 2)
        self.assertGreater(uses[0][0], 0)

    @unittest.skipUnless(update.V09_DISC.is_file(), 'the released v0.9 disc is absent (NFL2K5_V09_RELEASED_DISC)')
    def test_the_whole_update_of_v09(self):
        mixes = {name: update.MIXES[name] for name in ('one_box', 'all_boxes_realistic')}
        with mock.patch.object(update, 'MIXES', mixes):
            cured = update.updated_executables()[1]
            with without_the_cure():
                plain = update.updated_executables()[1]
        for name in mixes:
            with self.subTest(mix=name):
                self.same_but_the_places(plain[name][1], cured[name][1])


if __name__ == '__main__':
    unittest.main()
