"""b81 GAPS 67: today's NFL shield on the legal page and the title picture."""
import os
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import build_steps, mod_build, nfl2k5_build_settings, nfl2k5_music_archive, nfl2k5_title_shield as T  # noqa: E402

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", ROOT / "ESPN NFL 2K5 (USA).xiso.iso"))
KEY = T.BUILD_KEY
LEAD = 4096                             # bytes before the file in the little stand-in disc


def stand_in(folder):
    """A made-up title file, the pins and pictures for it: the same code path without any game data."""
    from PIL import Image
    rng = np.random.default_rng(67)
    whole = bytearray(rng.integers(0, 256, 3 * T.SIZE, np.uint8).tobytes())
    rows = {}
    for name, at, colour in (("legalpage", 0, 5), ("title", 2 * T.SIZE, 9)):
        art = np.zeros((T.SIDE, T.SIDE), np.uint8)
        art[40:90, 100:180] = colour
        im = Image.fromarray(art, "P")
        im.putpalette(bytes(768))
        im.save(folder / f"{name}.png")
        old = bytes(whole[at:at + T.SIZE])
        new = bytearray(old)
        for y in range(40, 90):
            for x in range(100, 180):
                n = sum(((x >> b) & 1) << (2 * b) | ((y >> b) & 1) << (2 * b + 1) for b in range(9))
                new[T.HEAD + n] = colour
        slot = T.HEAD + T.PIXELS + 4 * colour
        new[slot:slot + 4] = bytes((1, 2, 3, 255))
        rows[name] = dict(offset=at, old_sha256=T.sha(old), new_sha256=T.sha(bytes(new)),
                          png_sha256=T.sha((folder / f"{name}.png").read_bytes()), colours={str(colour): [1, 2, 3, 255]})
    d = dict(schema=T.SCHEMA, archive=T.ARCHIVE, size=len(whole), pictures=rows)
    return bytes(whole), d


class FakeDisc:
    """Just what the module asks of a disc; the file lies across two archive files."""
    def __init__(self, path, descriptors=()):
        self.path = path
        self.size = os.path.getsize(path) - LEAD
        name = T.zlib.crc32(T.ARCHIVE.encode("utf-16le")) & 0xFFFFFFFF
        self.archive_entries = [SimpleNamespace(name_id=name, size=self.size, table_index=0, virtual_offset=0)]
        cut = 300000
        self.packs = [SimpleNamespace(name="a", virtual_start=0, size=cut), SimpleNamespace(name="b", virtual_start=cut, size=self.size - cut)]
        self.pack_extents = {"a": SimpleNamespace(byte_offset=LEAD), "b": SimpleNamespace(byte_offset=LEAD + cut)}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read_entry_range(self, entry, start, length):
        with open(self.path, "rb") as f:
            f.seek(LEAD + start)
            return f.read(length)


@contextmanager
def little_disc():
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        whole, document = stand_in(folder)
        image = folder / "disc"
        image.write_bytes(bytes(LEAD) + whole)
        with mock.patch.object(nfl2k5_music_archive, "Disc", FakeDisc), mock.patch.object(T, "pins", lambda *_a: document):
            yield image, whole, document, folder


class Data(unittest.TestCase):
    def test_the_shipped_art_and_pins_agree(self):
        self.assertTrue(T.available())
        for name, row in T.pins()["pictures"].items():
            art = T._plane(name, row)
            y, x = np.nonzero(art != T.KEEP)
            x0, y0, x1, y1 = row["box"]
            self.assertEqual(int((art != T.KEEP).sum()), row["pixels"])
            self.assertTrue(x.min() >= x0 - 4 and x.max() < x1 + 4 and y.min() >= y0 - 4 and y.max() < y1 + 4, name)
            self.assertLess(row["pixels"], 0.07 * T.PIXELS)          # a shield, not a copy of the picture

    def test_a_changed_picture_file_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            name, row = next(iter(T.pins()["pictures"].items()))
            (Path(folder) / f"{name}.png").write_bytes((T.DATA / f"{name}.png").read_bytes() + b"x")
            with self.assertRaisesRegex(ValueError, "not the reviewed picture"):
                T._plane(name, row, folder)


class Writer(unittest.TestCase):
    def test_writes_only_the_two_pictures_and_a_second_run_nothing(self):
        with little_disc() as (image, whole, d, folder):
            self.assertEqual(T.image_status(image), "retail")
            r = T.apply_to_image(image, folder=folder)
            self.assertEqual((r["state"], r["pictures_written"], r["kept"]), ("applied", 2, []))
            now = image.read_bytes()
            self.assertEqual((now[:LEAD], len(now)), (bytes(LEAD), LEAD + len(whole)))
            now = now[LEAD:]
            self.assertEqual(now[T.SIZE:2 * T.SIZE], whole[T.SIZE:2 * T.SIZE])      # the middle picture
            for row in d["pictures"].values():
                self.assertEqual(T.sha(now[row["offset"]:row["offset"] + T.SIZE]), row["new_sha256"])
            self.assertEqual(T.image_status(image), "applied")
            stamp = image.stat().st_mtime_ns
            self.assertEqual(T.apply_to_image(image, folder=folder)["pictures_written"], 0)
            self.assertEqual(image.stat().st_mtime_ns, stamp)

    def test_another_picture_stays_and_a_release_build_stops(self):
        with little_disc() as (image, whole, d, folder):
            data = bytearray(image.read_bytes())
            data[LEAD + 1000] ^= 1                                    # someone's own legal page
            image.write_bytes(data)
            self.assertEqual(T.image_status(image), "mixed")
            with mock.patch.dict(os.environ, {build_steps.STRICT_ENV: "1"}):
                with self.assertRaisesRegex(ValueError, "not the retail picture: legalpage"):
                    T.apply_to_image(image, folder=folder)
            self.assertEqual(image.read_bytes(), bytes(data))         # nothing written before the stop
            r = T.apply_to_image(image, folder=folder)
            self.assertEqual((r["pictures_written"], r["kept"]), (1, ["legalpage"]))
            self.assertEqual(image.read_bytes()[LEAD:LEAD + T.SIZE], bytes(data[LEAD:LEAD + T.SIZE]))

    @unittest.skipUnless(RETAIL.is_file(), "needs the retail disc (NFL2K5_RETAIL_XISO)")
    def test_the_retail_pictures_become_the_reviewed_ones(self):
        self.assertEqual(T.image_status(RETAIL), "retail")
        d = T.pins()
        with nfl2k5_music_archive.Disc(RETAIL, descriptors=()) as disc:
            entry = T._find(disc, d)
            old = disc.read_entry_range(entry, 0, entry.size)
        for name, row in d["pictures"].items():
            T.paint(old[row["offset"]:row["offset"] + T.SIZE], name, row)      # raises unless it is the reviewed picture


class CardDisc(FakeDisc):
    def __init__(self, path, descriptors=()):
        super().__init__(path)
        self.archive_entries[0].name_id = T.CARD["name_id"]


class PlayerCard(unittest.TestCase):
    def test_only_the_card_changes_and_someone_elses_card_stays(self):
        rng = np.random.default_rng(57)
        whole = rng.integers(0, 256, 400000, np.uint8).tobytes()
        at, size = T.CARD["chunk_offset"], T.CARD["span_size"]
        old, new = whole[at:at + size], bytes(size)
        card = {**T.CARD, "old_sha256": T.sha(old), "new_sha256": T.sha(new)}
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(nfl2k5_music_archive, "Disc", CardDisc), \
                mock.patch.object(T, "CARD", card), mock.patch.object(T, "card_span", lambda *_a: new):
            image = Path(folder) / "disc"
            image.write_bytes(bytes(LEAD) + whole)
            self.assertEqual(T.card_status(image), "retail")
            self.assertEqual(T.apply_card(image), dict(state="applied", before="retail", written=True))
            self.assertEqual(image.read_bytes(), bytes(LEAD) + whole[:at] + new + whole[at + size:])
            self.assertFalse(T.apply_card(image)["written"])
            own = bytearray(image.read_bytes())
            own[LEAD + at + 9] ^= 1
            image.write_bytes(own)
            with mock.patch.dict(os.environ, {build_steps.STRICT_ENV: "1"}):
                with self.assertRaisesRegex(ValueError, "not the retail one"):
                    T.apply_card(image)
            self.assertEqual(T.apply_card(image)["state"], "other")
            self.assertEqual(image.read_bytes(), bytes(own))

    @unittest.skipUnless(RETAIL.is_file(), "needs the retail disc (NFL2K5_RETAIL_XISO)")
    def test_the_retail_card_gets_the_reviewed_shield_and_nothing_else(self):
        from PIL import Image
        from mod_editor.core import nfl2k5_presentation_scenes as scenes
        with nfl2k5_music_archive.Disc(RETAIL, descriptors=()) as disc:
            entry, state = T._card(disc)
            self.assertEqual(state, "retail")
            old = disc.read_entry_range(entry, T.CARD["chunk_offset"], T.CARD["span_size"])
        a, b = (scenes.open_resource(d, outer_index=3, chunk_index=57, chunk_offset=T.CARD["chunk_offset"])
                for d in (old, T.card_span(old)))
        for texture in (0, 2):
            self.assertEqual(scenes.texture_rgba(a, texture), scenes.texture_rgba(b, texture))
        with Image.open(T.DATA / T.CARD["png"]) as im:
            want = np.asarray(im.convert("RGBA"), int).reshape(-1)
        self.assertLessEqual(np.abs(np.frombuffer(scenes.texture_rgba(b, 1)[2], np.uint8) - want).max(), 2)


class Option(unittest.TestCase):
    def test_on_in_the_release_preset_only(self):
        self.assertEqual({k: v[KEY] for k, v in mod_build.PRESETS.items()},
                         {k: k == "softdrink_experimental" for k in mod_build.PRESETS})
        self.assertIs(mod_build.BuildPlan("s", "t").title_shield_2026, False)
        self.assertTrue(mod_build.availability()[KEY])
        self.assertIn(KEY, mod_build.OPTIONAL_STEPS)
        self.assertIn(KEY, nfl2k5_build_settings.FEATURE_KEYS)

    def test_on_at_64_mb_too(self):
        for size in (64, 128):
            saved = nfl2k5_build_settings.build_settings({KEY: True, "console_memory": size})
            self.assertIs(nfl2k5_build_settings.to_plan(saved, "s", "t").title_shield_2026, True)

    def test_only_true_or_false(self):
        with tempfile.TemporaryDirectory() as folder:
            xbe = Path(folder) / "default.xbe"
            xbe.write_bytes(b"XBEH" + bytes(64))
            with self.assertRaises(ValueError):
                mod_build.build(mod_build.BuildPlan(str(xbe), str(Path(folder) / "o.xbe"), title_shield_2026=1))


if __name__ == "__main__":
    unittest.main()
