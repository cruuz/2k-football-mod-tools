"""Beta 81.1 (hf811): a v0.10 disc updates to this release's SportsCenter trades card (D2) and score strip (D5).

The 81.1 Studio read the released v0.10 Full disc's sportscenter_look and league_scores_look as foreign (their code differs
from this release's), so a v0.10 disc kept the old trades card and the GameCast jump-in fault. Both owners now read v0.10's
exact bytes as "previous" and write this release's bytes over them in place: SportsCenter's two pieces fill() and clubs()
(same size and place), the score strip's code in its own place (same entry points and call sites, install_code previous=).

Without the released disc: the strip's v0.10 code put back on a fresh install reads previous and updates to the fresh bytes.
With the released v0.10 Full disc (NFL2K5_V010_RELEASED_DISC): both read previous, read only. With a writable copy of it
(NFL2K5_V010_UPDATE_COPY, which the test changes): the Build page's area step updates both, and only their bytes change."""
from __future__ import annotations

import hashlib
import os
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_game_ticker as ticker
from mod_editor.core import nfl2k5_game_ticker_code_b81 as b81
from mod_editor.core import nfl2k5_sportscenter_look as look
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_supersim_draft_fixture import retail_bytes

V010 = Path(os.environ.get("NFL2K5_V010_RELEASED_DISC", "/media/user/Storage/2K5 Discs/SOFTDRINK 2K28 v0.10 (2026-12-28).xiso.iso"))
V010_XBE = "d6a89dca55845830328c42f65f59e74b17459321a270eb4a352c6c7a49430030"
COPY = os.environ.get("NFL2K5_V010_UPDATE_COPY")


def v010_xbe(path):
    from mod_editor.core import mod_build
    data = mod_build._xbe_bytes(path)
    if hashlib.sha256(data).hexdigest() != V010_XBE:
        raise unittest.SkipTest(f"{path} is not the released v0.10 Full disc")
    return data


class StripPreviousForm(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.room = space.apply(retail_bytes(), (("nfl2k5_k128", "code", 64, 16),), scaleout=True)[0]
        cls.fresh = ticker.apply(cls.room, enabled=True)
        code, words = ticker._places(cls.fresh)
        cls.va, cls.state_va = code["va"], words["va"]
        cls.v010 = space.install_code(cls.fresh, ticker.OWNER, ticker.previous_code_for(cls.va, cls.state_va),
                                      previous=ticker.code_for(cls.va, cls.state_va))[0]

    def test_the_v010_code_is_the_shipped_one_with_this_releases_entry_points(self):
        self.assertEqual(b81.LABELS, ticker.LABELS)
        self.assertEqual(len(b81.BODY) + 40, len(ticker.BODY))       # same_minute grew by 40 bytes
        self.assertNotEqual(ticker.previous_code_for(self.va, self.state_va), ticker.code_for(self.va, self.state_va))

    def test_a_fresh_build_is_as_before(self):
        self.assertEqual((ticker.status(self.room), ticker.status(self.fresh)), ("retail", "applied"))
        self.assertEqual(XbeImage(self.fresh).read(self.va, ticker.REQUEST[2]), ticker.code_for(self.va, self.state_va))
        self.assertEqual(ticker.apply(self.fresh, enabled=True), self.fresh)

    def test_the_v010_code_reads_previous_and_updates_to_the_fresh_bytes(self):
        self.assertEqual(ticker.status(self.v010), "previous")
        self.assertEqual(ticker.apply(self.v010, enabled=True), self.fresh)
        self.assertEqual(ticker.reservations(self.v010), [])

    def test_one_other_byte_is_foreign_and_refused(self):
        code = bytearray(ticker.previous_code_for(self.va, self.state_va))
        code[0x100] ^= 1
        bad = space.install_code(self.fresh, ticker.OWNER, bytes(code), previous=ticker.code_for(self.va, self.state_va))[0]
        self.assertEqual(ticker.status(bad), "foreign")
        with self.assertRaises(ticker.GameTickerError):
            ticker.apply(bad, enabled=True)


class SportsCenterPreviousPieces(unittest.TestCase):
    def test_exactly_the_two_pieces_of_the_trades_card(self):
        program = look._program()
        self.assertEqual(set(look.PREVIOUS_PROGRAM), {"code 0x264234", "code 0x2ce8b0"})
        for name, digest in look.PREVIOUS_PROGRAM.items():
            self.assertNotEqual(look.sha(program[name][2]), digest)           # not this release's
            self.assertNotEqual(look.RETAIL_PROGRAM[name], digest)            # not the original's


@unittest.skipUnless(V010.is_file(), "the released v0.10 Full disc is absent (NFL2K5_V010_RELEASED_DISC)")
class ReleasedV010(unittest.TestCase):
    def test_both_read_previous(self):
        from mod_editor.core import nfl2k5_menu_areas as areas
        xbe = v010_xbe(V010)
        self.assertEqual(ticker.status(xbe), "previous")
        with open(V010, "rb") as stream:
            states = look._Program(stream).states()
        self.assertEqual({name for name, state in states.items() if state != "applied"}, set(look.PREVIOUS_PROGRAM))
        self.assertEqual({states[name] for name in look.PREVIOUS_PROGRAM}, {"previous"})
        self.assertEqual(look.image_status(V010), "previous")
        self.assertEqual((areas.status("sportscenter_look", V010, xbe), areas.status("league_scores_look", V010, xbe)),
                         ("previous", "previous"))

    def test_the_strip_update_changes_only_its_code_and_seals(self):
        xbe = v010_xbe(V010)
        out = ticker.apply(xbe, enabled=True)
        code, words = ticker._places(xbe)
        image = XbeImage(xbe)
        lo, hi = image.offset(code["va"]), image.offset(code["va"]) + code["size"]
        outside = [i for i, (a, b) in enumerate(zip(xbe, out)) if a != b and not lo <= i < hi]
        self.assertEqual(ticker.status(out), "applied")
        self.assertEqual(XbeImage(out).read(code["va"], code["size"]), ticker.code_for(code["va"], words["va"]))
        self.assertLessEqual(len(outside), 2 * 20 + 2 * 32, outside)          # section digests and the two seals


@unittest.skipUnless(COPY and Path(COPY or "-").is_file(), "no writable copy of the v0.10 Full disc (NFL2K5_V010_UPDATE_COPY)")
class UpdateAV010Copy(unittest.TestCase):
    def test_the_build_steps_update_both_areas_in_place(self):
        from mod_editor.core import mod_build, nfl2k5_menu_areas as areas
        before = mod_build._xbe_bytes(COPY)
        if hashlib.sha256(before).hexdigest() != V010_XBE:
            self.skipTest("the copy is not an untouched v0.10 Full disc")
        for key in ("league_scores_look", "sportscenter_look"):
            self.assertEqual(areas.status(key, COPY, mod_build._xbe_bytes(COPY)), "previous")
            areas.apply(key, COPY, mod_build._xbe_bytes(COPY), lambda data: mod_build._write_xbe_bytes(Path(COPY), data),
                        source=COPY, widescreen=True, memory_mb=128)
            self.assertEqual(areas.status(key, COPY, mod_build._xbe_bytes(COPY)), "applied")
        after = mod_build._xbe_bytes(COPY)
        image, code = XbeImage(before), ticker._places(before)[0]
        allowed = set(range(image.offset(code["va"]), image.offset(code["va"]) + code["size"]))
        for name in look.PREVIOUS_PROGRAM:
            at, _retail, new = look._program()[name]
            allowed |= set(range(image.offset(at), image.offset(at) + len(new)))
            self.assertEqual(XbeImage(after).read(at, len(new)), new)
        outside = [i for i, (a, b) in enumerate(zip(before, after)) if a != b and i not in allowed]
        self.assertLessEqual(len(outside), 3 * 20 + 2 * 32, outside)


if __name__ == "__main__":
    unittest.main()
