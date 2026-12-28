"""The sharp helmets in the menus' shared pictures: the list, the pictures, the slots of the original, what stays. No console."""
from contextlib import contextmanager
from pathlib import Path
from unittest import mock
import types
import unittest

import numpy as np

from mod_editor.core import nfl2k5_historic_styles as hs
from mod_editor.core import nfl2k5_menu_areas as areas
from mod_editor.core import nfl2k5_menu_helmet_w2026 as cards
from mod_editor.core import nfl2k5_sharp_helmets as sharp

RETAIL = Path("/media/user/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/vc_53450030")
CLUBS = [f"{i:02d}" for i in range(31)] + ["37"]
thumbs = lambda row: [np.frombuffer(bytes.fromhex(w), np.uint8) for w in row["was"]]


class Pictures(unittest.TestCase):
    def test_every_club_has_both_directions_in_both_sizes(self):
        have = {(r["aggregate"], r["member"], r["size"]) for r in sharp.pins()}
        want = {(a, f"helm_{side}{c}_0", n) for a, n in (("logos", 256), ("logos128", 128)) for side in "ha" for c in CLUBS}
        self.assertEqual(set(), want - have)
        self.assertEqual({r["file"] for r in sharp.pins()} | {"pins.json"}, {p.name for p in sharp.ART.iterdir()})
        kits = {}
        for r in sharp.pins():
            kits.setdefault((r["file"][6:].rsplit("_", 1)[0]), set()).add((r["file"][5], r["size"]))
        self.assertEqual({4}, {len(v) for v in kits.values()}, "a set with one direction only")

    def test_the_pictures(self):
        for row in sharp.pins():
            with self.subTest(row["file"]):
                index, palette = sharp._picture(row)
                rgba, n = palette[index], row["size"]
                top = rgba[:156 * n // 256]
                self.assertGreater((top[..., 3] > 250).mean(), .5)
                self.assertFalse(rgba[sharp.CUT * n // 256:].any())              # nothing of the disc in the file
                self.assertFalse(index[sharp.CUT * n // 256:].any())
                self.assertLessEqual(int(index.max()), 191)
                # the mask looks out to the left at home and to the right with the visitors: less of the picture is covered there
                left, right = ((top[60 * n // 256:, part, 3] > 250).mean() for part in (slice(0, n // 8), slice(n - n // 8, n)))
                self.assertEqual(row["member"][5] == "h", left < right)

    def test_joined(self):
        """The drawn colours keep their numbers, the disc's share the rest; done again on its own result nothing changes."""
        rows = np.arange(64 * 64).reshape(64, 64)
        disc = np.stack([rows % 251, rows // 17 % 256, rows % 13 * 9, np.full_like(rows, 255)], -1).astype(np.uint8)
        index, palette, theirs = (rows % 200).astype(np.uint8), np.zeros((256, 4), np.uint8), rows >= 2048
        palette[:200] = np.arange(800).reshape(200, 4) % 256
        out, colours = sharp.joined(index, palette, theirs, disc)
        self.assertTrue((out[~theirs] == index[~theirs]).all() and (colours[:200] == palette[:200]).all() and (out[theirs] >= 200).all())
        self.assertLess(np.abs(colours[out][theirs].astype(int) - disc[theirs]).mean(), 24)
        again = sharp.joined(index, palette, theirs, colours[out])
        self.assertTrue((again[0] == out).all() and (again[1] == colours).all())

    def test_the_small_copies_tell_the_helmets_apart(self):
        """Another club's picture is never taken for the one a new picture stands for."""
        for size in (256, 128):
            for side in "ha":
                rows = [r for r in sharp.pins() if r["size"] == size and r["member"][5] == side]
                for i, a in enumerate(rows):
                    for b in rows[i + 1:]:
                        if a["member"] == b["member"] or a["member"][6:8] != b["member"][6:8]:
                            self.assertGreater(min(sharp.distance(v, w) for v in thumbs(a) for w in thumbs(b)), 1.5 * sharp.NEAR, (a["file"], b["file"]))

    def test_only_with_the_options_that_show_them(self):
        self.assertEqual({"loading_show", "sportscenter_look"}, set(areas.HELMETS))
        self.assertLessEqual(set(areas.HELMETS), set(areas.KEYS))


class Memory:
    """logos.cdf and logos128.cdf of the original with their lists, in memory"""
    def __init__(self, archive):
        by_id = {e.name_id: e for e in archive.entries}
        self.entries, self.data = [], bytearray()
        for name in ("logos", "logos128"):
            for key in cards.AGGREGATES[name].values():
                e = by_id[key]
                self.entries.append(types.SimpleNamespace(name_id=key, virtual_offset=len(self.data), size=e.size))
                self.data += archive.read(e.virtual_offset, e.size)

    def read(self, at, size):
        return bytes(self.data[at:at + size])

    def write(self, at, data):
        self.data[at:at + len(data)] = data
        return len(data)


@unittest.skipUnless(RETAIL.is_dir(), "the game's own files are absent")
class Slots(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with sharp._archive(RETAIL) as archive:
            cls.first = Memory(archive)

    @contextmanager
    def disc(self, pins=None):
        memory = types.SimpleNamespace(entries=self.first.entries, data=bytearray(self.first.data))
        memory.read, memory.write = (lambda f: lambda *a: f(memory, *a))(Memory.read), (lambda f: lambda *a: f(memory, *a))(Memory.write)

        @contextmanager
        def opened(_target, writable=False):
            yield memory
        with mock.patch.object(sharp, "_archive", opened), mock.patch.object(sharp, "pins", lambda rows=pins or sharp.pins(): rows):
            yield memory

    def test_the_originals_helmets_stay(self):
        """The 2004 helmets are not the ones the new pictures stand for; only Washington with its other name may take its own."""
        with self.disc() as disc:
            before = bytes(disc.data)
            got = sharp.apply_to_image(None)
            changed = {i for i in range(0, len(before), 4096) if before[i:i + 4096] != disc.data[i:i + 4096]}
            self.assertEqual({k for k in got["kept"] if "29_" not in k}, {f"{r['aggregate']}/{r['member']}" for r in sharp.pins() if "29_" not in r["member"]})
            self.assertLessEqual(len(changed) * 4096, got["written"] * (66816 + 8192))

    def test_a_slot_keeps_its_name_format_and_size(self):
        rows = [dict(r) for r in sharp.pins() if not r["file"].split("_")[2].endswith("r")]
        with self.disc(rows) as disc:
            for row in rows:
                _at, span = cards.locate(disc, row["aggregate"], row["member"])
                index, palette, _ = cards.read_slot(span)
                row["was"] = [np.round(sharp.small(palette[index])).astype(np.uint8).tobytes().hex()]
            before = bytes(disc.data)
            self.assertEqual("retail", sharp.image_status(None))
            got = sharp.apply_to_image(None)
            self.assertEqual((len(rows), 0, []), (got["written"], got["already"], got["kept"]))
            self.assertEqual("applied", sharp.image_status(None))
            again = bytes(disc.data)
            self.assertEqual((0, len(rows)), tuple(sharp.apply_to_image(None)[k] for k in ("written", "already")))
            self.assertEqual(again, bytes(disc.data))
            self.assertEqual(len(before), len(again))
            for row in rows:
                at, span = cards.locate(disc, row["aggregate"], row["member"])
                index, palette, base = cards.read_slot(span)
                want, colours = sharp._picture(row)
                cut = sharp.CUT * row["size"] // 256
                self.assertTrue((palette[index][:cut] == colours[want][:cut]).all(), row["file"])
                was = cards.read_slot(before[at:at + len(span)])
                step = np.abs(palette[index][cut:].astype(int) - was[1][was[0]][cut:]).max(-1)
                self.assertLess(step.mean(), 1.5, row["file"])                    # below: the disc's own strip
                self.assertLessEqual(step.max(), 40, row["file"])
                self.assertEqual(before[at:at + 128], span[:128])
                self.assertEqual(hs.slot_name(span), row["member"])


if __name__ == "__main__":
    unittest.main()
