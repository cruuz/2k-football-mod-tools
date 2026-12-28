"""The marks of seven teams of earlier years (nfl2k5_old_team_marks) on a made-up disc: what is replaced, what is left alone."""
from pathlib import Path
from types import SimpleNamespace
import json
import sys
import unittest
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_old_team_marks as marks  # noqa: E402


def art(seed, size):
    rng = np.random.default_rng(seed)
    small = rng.integers(0, 256, (4, 4, 4), np.uint8)
    return np.repeat(np.repeat(small, size // 4, 0), size // 4, 1)


class OldTeamMarks(unittest.TestCase):
    def disc(self, foreign=()):
        """Every place of the table as (offset, picture bytes); slots and packing are the identity here."""
        self.at, self.store, known = {}, {}, {}
        for n, (club, style) in enumerate([*marks.MARKS, *((c, s) for (c, _), s in marks.MARKS.items() if isinstance(s, int))]):
            for column, (where, size) in enumerate((("logos", 256), ("mini", 64), ("H", 128), ("A", 128))):
                picture = art(n * 10 + min(column, 2) + (500 if (club, style, where) in foreign else 0), size)
                self.at[club, style, where] = len(self.at) * 1000
                self.store[len(self.store) * 1000] = picture.tobytes()
            known[club, style] = tuple(marks.sha(art(n * 10 + c, s)) for c, s in ((0, 256), (1, 64), (2, 128)))
        find = lambda club, style, where: (self.at[club, style, where], self.store[self.at[club, style, where]]) if (club, style, where) in self.at else None
        picture = lambda span: np.frombuffer(span, np.uint8).reshape(int((len(span) // 4) ** .5), -1, 4)
        archive = SimpleNamespace(entries=[], read=lambda at, size: self.store[at], write=lambda at, data: self.store.__setitem__(at, data) or len(data))
        card = lambda _a, aggregate, member: find(member.split("_")[1][-2:], int(member.split("_")[2]), aggregate)
        return archive, mock.patch.multiple(
            marks, KNOWN=known, _card=card, _kit=lambda _a, _e, club, side, style: find(club, style, side), slot_picture=picture, kit_picture=picture,
            kit_span=lambda _before, new: new.tobytes(), slots=SimpleNamespace(read_slot=lambda _s: (0, 0, 0), requantise=lambda _s, new, _b: new.astype(np.uint8).tobytes()))

    def test_every_place_gets_the_mark_and_a_second_run_writes_nothing(self):
        archive, patch = self.disc()
        with patch:
            rows, done, kept = marks.plan(archive)
            self.assertEqual((len(rows), done, kept), (len(marks.MARKS) * 4, [], []))
            for at, before, after, _label in rows:
                self.assertEqual(len(before), len(after))
                archive.write(at, after)
            rows, done, kept = marks.plan(archive)
            self.assertEqual((rows, len(done), kept), ([], len(marks.MARKS) * 4, []))

    def test_a_users_own_picture_stays(self):
        archive, patch = self.disc(foreign=(("06", 1, "logos"), ("21", 5, "H")))
        with patch:
            rows, _done, kept = marks.plan(archive)
        self.assertEqual(kept, ["21H5 mark of 21 uniform 5", "logos mark of 06 uniform 1"])
        self.assertEqual(len(rows), len(marks.MARKS) * 4 - 2)

    def test_a_disc_without_the_uniform_is_no_fault(self):
        archive, patch = self.disc()
        for where in ("logos", "mini", "H", "A"):
            del self.at["30", 5, where]                          # built without 25 more NFL Moments
        with patch:
            rows, _done, _kept = marks.plan(archive)
        self.assertEqual(len(rows), (len(marks.MARKS) - 1) * 4)

    def test_every_file_is_square_has_a_source_and_clear_corners(self):
        sources = json.loads((ROOT / "tools/old_team_marks/sources.json").read_text())["marks"]
        self.assertEqual({v for v in marks.MARKS.values() if isinstance(v, str)}, set(sources))
        self.assertEqual({p.stem for p in marks.DATA.glob("*.png")}, set(sources))
        for name in sources:
            for size in (256, 128, 64):
                picture = marks.drawing(name, size)
                self.assertEqual(picture.shape, (size, size, 4))
                self.assertFalse(picture[[0, 0, -1, -1], [0, -1, 0, -1], 3].any(), name)

    def test_fewer_colours_keep_the_ground_clear_and_the_small_parts_coloured(self):
        lion = marks.drawing("lions_1948", 128)
        few = marks._fewer(lion, 16)
        self.assertLessEqual(len(np.unique(few.reshape(-1, 4), axis=0)), 16)
        self.assertFalse(few[lion[..., 3] == 0].any())
        for channel, others in ((0, (1, 2)), (2, (0,))):         # the red shirt and the blue trousers
            part = (few[..., 3] == 255) & np.all([few[..., channel].astype(int) > few[..., o].astype(int) + 90 for o in others], 0)
            self.assertGreater(part.sum(), 60)

    def test_the_known_pictures_are_named_for_every_uniform(self):
        self.assertEqual(set(marks.KNOWN), set(marks.MARKS))


if __name__ == "__main__":
    unittest.main()
