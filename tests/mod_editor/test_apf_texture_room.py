"""Textures of any normal format import, and packages that outgrow their span still build."""
from __future__ import annotations

from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
for folder in (ROOT, ROOT / "tools"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import apf_outer
import apf_room
from mod_editor.apf_studio import build, texture_import
from mod_editor.apf_studio.session import ApfSession, SessionError

SOURCE = ROOT / "extracted/All-Pro Football 2K8 (USA)"
RED, GREEN, BLACK = (255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 0, 255)


def mask(size=64):
    image = Image.new("RGBA", (size, size), BLACK)
    image.paste(RED, (size // 8, size // 8, size // 2, size - size // 8))
    image.paste(GREEN, (size * 5 // 8, size // 4, size * 7 // 8, size // 2))
    return image


class MoveTests(unittest.TestCase):
    UNIT = 2048

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.index = Path(temp.name) / "0A"
        sizes = {0x10: 2, 0x20: 1, 0x30: 3}
        self.data = {name: bytes([name]) * (blocks * self.UNIT) for name, blocks in sizes.items()}
        head = struct.pack(">6I", apf_outer.MAGIC, self.UNIT, 2, 0, len(sizes), 0)
        first = 1 + sizes[0x10] + sizes[0x20]
        head += b"".join(struct.pack(">II8s", blocks, 0, name.encode("utf-16be").ljust(8, b"\0"))
                         for name, blocks in (("0A", first), ("1B", sizes[0x30])))
        position = 1
        for name, blocks in sizes.items():
            head += struct.pack(">III", name, position, blocks)
            position += blocks
        self.index.write_bytes(head.ljust(self.UNIT, b"\0") + self.data[0x10] + self.data[0x20])
        self.last = self.index.with_name("1B")
        self.last.write_bytes(self.data[0x30])

    def contents(self):
        archive, result = apf_outer.parse_archive(self.index), {}
        for entry in archive.entries:
            result[entry.name_id] = b"".join(
                (self.index.parent / part.pack_name).read_bytes()[part.pack_offset:part.pack_offset + part.size]
                for part in entry.segments)
        return result

    def test_moved_packages_read_back_and_nothing_else_changes(self):
        self.assertEqual(self.contents(), self.data)
        before = self.index.read_bytes(), self.last.read_bytes()
        grown = {0x20: b"N" * (2 * self.UNIT), 0x10: b"M" * (5 * self.UNIT)}
        receipt = apf_room.move_entries(self.index, grown, raw=frozenset(grown))
        self.assertEqual(self.contents(), {**self.data, **grown})
        self.assertEqual({row["name_id"] for row in receipt["moved"]}, set(grown))
        self.assertEqual(self.last.read_bytes()[:len(before[1])], before[1])
        self.assertEqual(self.index.read_bytes()[self.UNIT:], before[0][self.UNIT:])

    def test_bad_requests_change_nothing(self):
        before = self.index.read_bytes(), self.last.read_bytes()
        for packages in ({0x99: bytes(4 * self.UNIT)}, {0x20: bytes(self.UNIT)}, {0x20: bytes(3 * self.UNIT + 1)}):
            with self.subTest(packages={key: len(value) for key, value in packages.items()}):
                with self.assertRaises(apf_room.RoomError):
                    apf_room.move_entries(self.index, packages, raw=frozenset(packages))
                self.assertEqual((self.index.read_bytes(), self.last.read_bytes()), before)

    def test_growth_is_opt_in(self):
        entry = apf_outer.parse_archive(self.index).entries[1]
        active = b"x" * (self.UNIT + 5)
        self.assertIsNone(apf_room.place(active, entry))
        self.assertFalse(apf_room.valid_size(2 * self.UNIT, self.UNIT))
        with apf_room.moving():
            padded, larger = apf_room.place(active, entry)
            self.assertTrue(apf_room.valid_size(len(padded), self.UNIT))
            self.assertFalse(apf_room.valid_size(len(active), self.UNIT))
        self.assertEqual((len(padded), larger.size, larger.name_id), (2 * self.UNIT, 2 * self.UNIT, entry.name_id))
        self.assertFalse(apf_room.allowed())


class ImportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.session = ApfSession.__new__(ApfSession)
        self.session._import_notes = []

    def prepare(self, image, name="art.png", contract="shoulder", size=64):
        path = self.root / name
        image.save(path)
        ready, notes = texture_import.prepare(path, size, size, contract, self.root)
        with Image.open(ready) as result:
            self.assertEqual((result.format, result.mode, result.size), ("PNG", "RGBA", (size, size)))
            return path, ready, notes, result.copy()

    def test_an_exact_png_is_not_rewritten(self):
        path, ready, notes, _image = self.prepare(mask())
        self.assertEqual((ready, notes), (path, ()))

    def test_common_formats_keep_their_exact_colors(self):
        for mode, name in (("RGB", "a.png"), ("P", "b.png"), ("RGB", "c.bmp"), ("RGB", "d.tga")):
            with self.subTest(mode=mode, name=name):
                _path, _ready, notes, image = self.prepare(mask().convert(mode), name)
                self.assertEqual(image.tobytes(), mask().tobytes())
                self.assertTrue(notes)

    def test_resizing_a_flat_mask_adds_no_colors(self):
        for before in (32, 100, 128, 2048):
            with self.subTest(before=before):
                _path, _ready, notes, image = self.prepare(mask(before))
                self.assertEqual({color for _count, color in image.getcolors()}, {RED, GREEN, BLACK})
                self.assertIn("resized", notes[0])
        _path, _ready, notes, image = self.prepare(mask(64).resize((64, 32), Image.Resampling.NEAREST))
        self.assertIn("borders", notes[0])
        self.assertEqual(image.getpixel((0, 0)), (0, 0, 0, 0))

    def test_every_fit_mode_keeps_a_flat_mask_pure(self):
        source, target = self.root / "wide.png", self.root / "fit.png"
        mask(64).resize((90, 50), Image.Resampling.NEAREST).save(source)
        for mode in ("contain", "cover", "stretch"):
            with self.subTest(mode=mode):
                self.assertTrue(texture_import.fit_flat_mask(source, 64, 64, target, mode))
                with Image.open(target) as result:
                    self.assertEqual(result.size, (64, 64))
                    colors = {color for _count, color in result.getcolors()}
                self.assertLessEqual(colors, {RED, GREEN, BLACK, (0, 0, 0, 0)})
        target.unlink()
        Image.linear_gradient("L").save(source)
        self.assertFalse(texture_import.fit_flat_mask(source, 64, 64, target, "contain"))
        self.assertFalse(target.exists())

    def test_transparent_background_becomes_black_only_where_needed(self):
        art = mask()
        art.putpixel((0, 0), (255, 255, 255, 0))
        _path, _ready, notes, image = self.prepare(art, contract="pants")
        self.assertEqual(image.getpixel((0, 0)), BLACK)
        self.assertIn("black", notes[0])
        path, ready, notes, _image = self.prepare(art, contract="shoulder")
        self.assertEqual((ready, notes), (path, ()))
        blue = Image.new("RGBA", (64, 64), (255, 0, 255, 255))
        _path, _ready, notes, image = self.prepare(blue, contract="helmet")
        self.assertEqual(image.getpixel((5, 5)), RED)
        self.assertIn("blue removed", notes[0])

    def test_session_converts_reports_once_and_keeps_its_strict_check(self):
        path = self.root / "small.png"
        mask(32).convert("P").save(path)
        data, _digest = self.session._import_png(path, width=64, height=64, contract="pants")
        self.assertTrue(data.startswith(b"\x89PNG"))
        self.assertIn("small.png: resized from 32×32 to 64×64", self.session.take_import_notes())
        self.assertEqual(self.session.take_import_notes(), ())
        with self.assertRaisesRegex(SessionError, "Expected an exact"):
            ApfSession._validated_png(path, width=64, height=64, contract="pants")
        broken = self.root / "broken.png"
        broken.write_bytes(b"not a picture")
        with self.assertRaisesRegex(SessionError, "Could not read broken.png as a picture"):
            self.session._import_png(broken, width=64, height=64, contract="pants")


@unittest.skipUnless((SOURCE / "0A").is_file(), "needs the owner's own APF 2K8 files")
class DriveCheckTests(unittest.TestCase):
    """A drive that cannot publish a build is refused before any work, not after it."""

    def test_good_drive_passes_and_nothing_is_left_behind(self):
        with tempfile.TemporaryDirectory() as folder:
            build._require_safe_publish(Path(folder))
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_unsafe_drive_is_refused_with_a_plain_message(self):
        missing = build.platform_compat.NoReplacePublishUnavailable("none")
        with tempfile.TemporaryDirectory() as folder, patch.object(
            build.platform_compat, "publish_no_replace", side_effect=missing
        ):
            with self.assertRaisesRegex(build.BuildError, "nothing was built.*Choose an output folder on another drive"):
                build._require_safe_publish(Path(folder))
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_the_check_comes_before_the_game_is_read(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "game").mkdir()
            source = type("Source", (), {"game_root": root / "game", "index_0a": root / "game/0A"})()
            with patch.object(build, "_require_build_space"), \
                    patch.object(build, "_require_safe_publish", side_effect=build.BuildError("drive")), \
                    patch.object(build, "sha256_file") as read:
                with self.assertRaisesRegex(build.BuildError, "drive"):
                    build.ApfBuildService(source).build((), root / "out")
            read.assert_not_called()


@unittest.skipUnless((SOURCE / "0A").is_file(), "needs the owner's own APF 2K8 files")
class RetailPackageTests(unittest.TestCase):
    def test_a_busy_pants_mask_names_its_slot_or_moves_and_keeps_every_pixel(self):
        import apf_pants_color_transport as pants
        import apf_texture_patch
        from mod_editor.apf_studio import uniform_targets
        yy, xx = np.mgrid[:512, :512]
        art = np.zeros((512, 512, 4), np.uint8)
        art[..., 3] = 255
        blocks = np.random.default_rng(2).integers(0, 3, (128, 128))
        art[..., 0] = np.where(blocks[yy // 4, xx // 4] == 1, 255, 0)
        art[..., 1] = np.where(blocks[yy // 4, xx // 4] == 2, 255, 0)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "pants.png"
            Image.fromarray(art, "RGBA").save(path)
            with self.assertRaisesRegex(apf_texture_patch.AllocationOverflowError, r"^Pants slot 12 \(outer "):
                uniform_targets.compile_uniform_patch(SOURCE / "0A", path, "pants", 12)
            with apf_room.moving():
                result = uniform_targets.compile_uniform_patch(SOURCE / "0A", path, "pants", 12)
        span = result.manifest["family_target"]["fixed_allocation"]
        self.assertGreater(len(result.entry_bytes), span)
        self.assertEqual(len(result.entry_bytes) % 2048, 0)
        self.assertIsNotNone(pants)


if __name__ == "__main__":
    unittest.main()
