"""b81: the SOFTDRINK 2K28 start screen (pictures, drawing, whole frame) and "any button starts".

Native parts run the pinned USA retail executable in Unicorn; no picture here comes from the running game.
"""
import hashlib
import itertools
import lzma
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from mod_editor.core import build_steps, mod_build, nfl2k5_build_settings, nfl2k5_music_archive
from mod_editor.core import nfl2k5_memory_budget as budget
from mod_editor.core import nfl2k5_start_screen as screen
from mod_editor.core import nfl2k5_start_screen_code as code
from mod_editor.core import nfl2k5_title_any_button as button
from tests.test_b81_title_shield import LEAD, FakeDisc
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, XBE, Machine, retail_bytes

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packaging"))
import check_2k5_mod_studio_release as release  # noqa: E402

RETAIL_DISC = Path(os.environ.get("NFL2K5_RETAIL_XISO", "/nonexistent"))
CONTEXT, PADS = 0x2001000, 0xB37A78
NATIVE = unittest.skipUnless(HAVE_UC and XBE.is_file(), "Unicorn or the pinned USA retail executable is absent")
FULL = (0.0, 0.0, 720.0, 480.0)


def floats(m, address, count):
    return struct.unpack(f"<{count}f", m.uc.mem_read(address, 4 * count))


@NATIVE
class ButtonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.patched = button.apply(cls.retail)[0]

    def frame(self, payload, presses):
        """One pass over the eight controllers; (the calls that open the menu, the machine)."""
        m, calls = Machine(payload), []
        for name, address, pop in (("profile", 0x16EFE0, 0), ("leader", 0xF3590, 0), ("open", 0x6E390, 0),
                                   ("music", 0xF6510, 0), ("text", 0x38650, 24), ("say", 0x89DA0, 0)):
            def action(name=name, pop=pop):
                calls.append((name, m.reg("ECX"), m.reg("EDX")) if name in ("leader", "open") else (name, m.reg("ECX")))
                m.ret(0x77, pop)
            m.leaf(address, action, reason="menu, music and text are outside this check")
        for pad, bits in presses.items():
            m.put(PADS + pad * 0x244, bits)
        m.f32(0xB9E21C, 5.0)
        m.call(0xF5B36, esi=CONTEXT, stop=button.END_VA)
        self.assertEqual(m.reg("ESP"), m.STACK)
        self.assertEqual(m.reg("ESI"), CONTEXT)
        return calls, m

    def test_start_does_what_it_did(self):
        for pad in range(4):
            before, after = (self.frame(p, {pad: 0x10})[0] for p in (self.retail, self.patched))
            self.assertEqual(before, after)
            self.assertIn(("leader", CONTEXT, pad), after)

    def test_every_button_of_every_controller_opens_the_menu_once(self):
        for pad, bit in itertools.product(range(8), range(16)):
            calls, m = self.frame(self.patched, {pad: 1 << bit})
            self.assertEqual([c[0] for c in calls], ["profile", "leader", "open", "music", "text", "say"], (pad, bit))
            self.assertEqual(calls[1][1:], (CONTEXT, pad))
            self.assertEqual(m.call(0x70A10, ecx=pad), 0)             # nothing of it is left for the menu
            self.assertEqual(m.f32(0xB9E21C), 30.0)

    def test_two_controllers_at_once_open_it_once(self):
        calls, _ = self.frame(self.patched, {0: 0x100, 1: 0x10})
        self.assertEqual([c[0] for c in calls].count("open"), 1)

    def test_nothing_and_the_sticks_do_not_open_it(self):
        self.assertEqual(self.frame(self.patched, {})[0], [])
        self.assertEqual(self.frame(self.patched, {})[1].f32(0xB9E21C), 5.0)
        for bit in range(16, 32):
            calls, m = self.frame(self.patched, {0: 1 << bit})
            self.assertEqual(calls, [])
            self.assertEqual(m.f32(0xB9E21C), 30.0)                   # as before: it holds the demo back

    def test_twice_and_foreign(self):
        self.assertEqual(button.apply(self.patched)[0], self.patched)
        broken = bytearray(self.patched)
        broken[button.rdata.offset_of(self.patched, button.LOOP_VA)] ^= 1
        self.assertEqual(button.status(bytes(broken)), "foreign")
        with self.assertRaises(ValueError):
            button.apply(bytes(broken))


@NATIVE
class DrawTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.patched = {wide: screen.apply(cls.retail, wide=wide)[0] for wide in (True, False)}

    def draw(self, payload, kind, text):
        """The strips one call draws: [(texture, [(u, v, x, y) x 4])]; the cameras set before and after."""
        m, strips, cameras = Machine(payload), [], []
        picture = m.ARENA + 0x100
        m.put(picture + 0xC, 0x09A10C29 if kind == "new" else 0x09910B29)
        for at, value in enumerate((0.0, 0.0, 0.95, 1.0, 640.0, 448.0, 0.25, 1.0)):
            m.f32(0xB9E1D0 + 4 * at, value)                           # what the game's set-up leaves there

        def stack(n):
            return m.get(m.reg("ESP") + 4 * n)

        def fl(n):
            return struct.unpack("<f", struct.pack("<I", stack(n)))[0]

        def clobber(value=0, pop=0):
            m.ret(value, pop)
            m.reg("ECX", 0xDEAD0001)
            m.reg("EDX", 0xDEAD0002)

        def active():
            m.put(m.reg("ECX"), 0xCA3E7A)
            clobber()

        def camera():
            cameras.append(m.reg("ECX") if m.reg("ECX") == code.CAMERA else m.get(m.reg("ECX")))
            clobber()

        def begin():
            self.assertEqual((stack(1), stack(3)), (6, 0))
            strips.append((m.get(stack(2) + 0x30), []))
            clobber(pop=12)

        def uv():
            m.pending = (fl(1), fl(2))
            clobber(pop=8)

        def corner():
            self.assertEqual(fl(3), 0.25)
            strips[-1][1].append(m.pending + (fl(1), fl(2)))
            clobber(pop=12)
        for address, action in ((0x2AD80, active), (0x2AC80, camera), (0x306A0, clobber), (0x2D2A0, begin),
                                (0x2CB90, uv), (0x2CB50, corner), (0x2CA00, clobber)):
            m.leaf(address, action, reason="graphics hardware")
        m.call(code.DRAW_VA, eax=picture if kind else 0, edi=text, esi=0x1234, ebx=0x5678)
        self.assertEqual((m.reg("ESI"), m.reg("EBX"), m.reg("EDI"), m.reg("EBP")), (0x1234, 0x5678, text, 0x44444444))
        self.assertEqual(m.reg("ESP"), m.STACK + 4)
        self.assertEqual(cameras, [code.CAMERA, 0xCA3E7A])
        self.assertTrue(all(t == picture for t, _ in strips))
        return [c for _, c in strips]

    def test_the_retail_picture_is_the_model(self):
        """The game's own strip: same corner order and the same 640 x 448 field, here read from the retail routine."""
        retail = self.draw(self.retail, "old", 0)
        self.assertEqual(self.draw(self.patched[False], "old", 0), retail)

    def test_the_new_picture_and_its_prompt(self):
        for wide in (True, False):
            (main,) = self.draw(self.patched[wide], "new", 0)         # the prompt blinks off
            self.assertEqual(main, [(0, 0, 0, 0), (1, 0, 640, 0), (0, .9375, 0, 448), (1, .9375, 640, 448)])
            main2, prompt = self.draw(self.patched[wide], "new", 0x2000000)
            self.assertEqual(main2, main)
            for (u, v, x, y), right, row in zip(prompt, (0, 1, 0, 1), (434, 434, 462, 462)):
                self.assertEqual((u, x), (right, 640 * right))
                self.assertAlmostEqual(v * 512, row + 48, places=3)   # row r of the picture is repeated 48 rows below
                self.assertAlmostEqual(y * 480 / 448, row, places=3)

    def test_the_sega_picture_keeps_its_shape_on_a_widescreen_build(self):
        (sega,) = self.draw(self.patched[True], "old", 0)
        self.assertEqual([c[2] for c in sega], [80, 560, 80, 560])
        self.assertEqual(self.draw(self.patched[True], None, 0), [])  # no picture loaded

    def corners(self, payload):
        """The camera after the game's own set-up, and where it puts the corners of the field on the frame."""
        m = Machine(payload)
        m.put(0xA6A9D0, 720)
        m.put(0xA6A9D4, 480)
        m.leaf(0x28110, lambda: m.ret(0), reason="graphics hardware")
        m.call(0xF5C70, stop=0xF5D06, budget=2_000_000)
        m.call(0x2AC80, ecx=code.CAMERA)                            # the copy it draws with; the widescreen code changes it
        depth, places, active = m.f32(0xB9E1E8), [], 0xA6AFC0
        for x, y in ((0, 0), (640, 0), (0, 448), (640, 448)):
            m.uc.mem_write(m.ARENA, struct.pack("<3f", x, y, depth))
            m.call(0x2AB40, ecx=active, edx=m.ARENA, args=(m.ARENA + 64,))
            places += [round(v, 2) for v in floats(m, m.ARENA + 64, 2)]
        target = floats(m, active + 0x250, 8)
        return (target[0], target[1], target[4], target[5]), floats(m, 0xB9E1D0, 8), places

    def test_the_camera_covers_the_whole_frame(self):
        from mod_editor.core import nfl2k5_widescreen as widescreen
        before, field, places = self.corners(self.retail)
        self.assertEqual((before, places), ((40, 16, 680, 464), [40, 16, 680, 16, 40, 464, 680, 464]))
        squeezed = self.corners(widescreen.apply(self.retail, "16:9")[0])[2]
        self.assertEqual(squeezed, [90, 16, 630, 16, 90, 464, 630, 464])   # what the option does to the 2004 screen
        for wide in (True, False):
            payload = self.patched[wide]
            self.assertFalse(screen.is_wide(payload))
            if wide:
                payload = widescreen.apply(payload, "16:9")[0]
                self.assertTrue(screen.is_wide(payload))
            after, field2, places = self.corners(payload)
            self.assertEqual((after, places), (FULL, [0, 0, 720, 0, 0, 480, 720, 480]))
            self.assertEqual(field, field2)

    def test_the_boot_page_stands_seven_seconds(self):
        """One number: the SEGA screen keeps its 2 seconds, and the options about the boot movies still know the disc."""
        from mod_editor.core import nfl2k5_intro_videos as movies
        at = code.rdata.offset_of(self.retail, code.PAGE_TIME_VA - 4)
        for payload, seconds in ((self.retail, 5.0), (self.patched[True], 7.0), (self.patched[False], 7.0)):
            self.assertEqual(struct.unpack("<4x f 4x f", payload[at:at + 16]), (seconds, 2.0))
            self.assertEqual(movies.status(payload), "retail")          # needed by "Trim intro videos" and by our own film
            cut = movies.apply(payload)[0]
            self.assertEqual(movies.status(cut), "applied")
            self.assertEqual(screen.status(cut), screen.status(payload))
        other = bytearray(self.retail)
        other[at + 4:at + 8] = struct.pack("<f", 9.0)
        self.assertEqual((movies.status(code.rdata.apply(self.retail, [("x", code.PAGE_TIME_VA, code.RETAIL_SECONDS,
                                                                         struct.pack("<f", 9.0))], "x")[0]),
                          screen.status(bytes(other))), ("foreign", "foreign"))

    def test_versions_and_foreign(self):
        wide, narrow = self.patched[True], self.patched[False]
        self.assertEqual((screen.aspect(self.retail), screen.aspect(wide), screen.aspect(narrow)), (None, "16:9", "4:3"))
        self.assertEqual(screen.apply(wide, wide=False)[0], narrow)
        self.assertEqual(screen.apply(narrow, wide=True)[0], wide)
        self.assertEqual(screen.apply(wide, wide=True)[0], wide)
        broken = bytearray(self.retail)
        broken[code.rdata.offset_of(self.retail, code.DRAW_VA + 7)] ^= 1
        self.assertEqual(screen.status(bytes(broken)), "foreign")
        with self.assertRaises(ValueError):
            screen.apply(bytes(broken), wide=True)


def title_file():
    """A made-up title file with the headers of the real one, and pins that know it."""
    rng, whole = np.random.default_rng(2028), bytearray()
    for name in ("legalpage", "segalogo", "title"):
        head = bytearray(screen.HEAD)
        head[:4] = b"HITX"
        head[0x30:0x30 + 2 * len(name)] = name.encode("utf-16le")
        head[0x80:0x88] = screen.RETAIL_FORMAT
        whole += head + rng.integers(0, 256, screen.SIZE - screen.HEAD, np.uint8).tobytes()
    document = screen.pins()
    document["old"] = {n: [screen.sha(bytes(whole[p * screen.SIZE:(p + 1) * screen.SIZE]))] for n, p in screen.PICTURES.items()}
    return bytes(whole), document


class PictureTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.image = Path(folder.name) / "disc"
        self.whole, document = title_file()
        self.image.write_bytes(bytes(LEAD) + self.whole)
        for patch in (mock.patch.object(nfl2k5_music_archive, "Disc", FakeDisc),
                      mock.patch.object(screen, "pins", lambda *_a: document)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_shipped_art_agrees_with_its_pins(self):
        self.assertTrue(screen.available())

    def test_both_pictures_change_and_nothing_else(self):
        for wide, version in ((True, "16:9"), (False, "4:3"), (True, "16:9")):      # a later build may pick the other one
            receipt = screen.apply_to_image(self.image, wide=wide)
            self.assertEqual((receipt["state"], receipt["pictures_written"]), ("applied", 2))
            new = self.image.read_bytes()
            self.assertEqual((len(new), new[:LEAD]), (LEAD + len(self.whole), bytes(LEAD)))
            for name, place in {**screen.PICTURES, "segalogo": 1}.items():
                was, now = (d[place * screen.SIZE:(place + 1) * screen.SIZE] for d in (self.whole, new[LEAD:]))
                if name == "segalogo":
                    self.assertEqual(was, now)
                    continue
                self.assertEqual(now[:0x80] + now[0x88:screen.HEAD], was[:0x80] + was[0x88:screen.HEAD])
                self.assertEqual(now[0x80:0x88], screen.NEW_FORMAT)
                self.assertEqual(now[screen.HEAD:screen.HEAD + screen.PIXELS], screen.art(name, version))
            self.assertEqual(screen.image_status(self.image), "applied")
            self.assertEqual(screen.apply_to_image(self.image, wide=wide)["pictures_written"], 0)
            self.assertEqual(self.image.read_bytes(), new)

    def test_a_64_mb_build_gets_the_page_without_the_rookie_caps(self):
        for wide, version in ((True, "16:9"), (False, "4:3")):
            for memory, name in ((64, "legalpage64"), (128, "legalpage"), (64, "legalpage64")):
                screen.apply_to_image(self.image, wide=wide, memory=memory)
                new = self.image.read_bytes()[LEAD:]
                self.assertEqual(new[screen.HEAD:screen.HEAD + screen.PIXELS], screen.art(name, version))
                self.assertEqual(screen.image_status(self.image), "applied")
        plan = mod_build.apply_preset(mod_build.BuildPlan("", "", console_memory=64), "softdrink_experimental")
        self.assertFalse(plan.rookie_caps)                            # the reason; if this changes, the page may name them

    def test_someones_own_picture_is_left_alone(self):
        data = bytearray(self.image.read_bytes())
        data[LEAD + 2 * screen.SIZE + 5000] ^= 1
        self.image.write_bytes(data)
        self.assertEqual(screen.image_status(self.image), "foreign")
        with self.assertRaises(ValueError):
            screen.apply_to_image(self.image, wide=True)
        self.assertEqual(self.image.read_bytes(), bytes(data))


class OptionTests(unittest.TestCase):
    KEYS = ("start_screen_2028", "title_any_button")

    def test_registered_like_the_others(self):
        for key in self.KEYS:
            self.assertIn(key, nfl2k5_build_settings.FEATURE_KEYS)
            self.assertIn(key, mod_build.availability())
            for preset, values in mod_build.PRESETS.items():
                self.assertIs(values[key], preset == "softdrink_experimental", (preset, key))
        self.assertIn("start_screen_2028", mod_build.OPTIONAL_STEPS)

    def test_both_are_on_at_128_and_64_mb(self):
        for memory in (128, 64):
            plan = mod_build.apply_preset(mod_build.BuildPlan("", "", console_memory=memory), "softdrink_experimental")
            self.assertEqual([getattr(plan, key) for key in self.KEYS], [True, True])
        profile = budget.recommended_64_profile()                     # what the 64 MB edition changes in that preset
        self.assertEqual([key for key in self.KEYS if key in profile], [])


class ReleaseFileTests(unittest.TestCase):
    """The packed pictures ship only as exactly the reviewed files."""

    def test_the_release_check_lists_exactly_the_six_files(self):
        files = {p.relative_to(ROOT).as_posix(): (p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest())
                 for p in screen.DATA.iterdir() if p.suffix != ".json"}
        self.assertEqual(release.REVIEWED_START_SCREEN_PICTURES, files)
        self.assertEqual(len(files), 6)
        used = {row["file"] for rows in screen.pins()["art"].values() for row in rows.values()}
        self.assertEqual({Path(relative).name for relative in files}, used)
        for relative in files:
            release._validate_start_screen_picture(ROOT / relative, relative, (ROOT / relative).stat())

    def test_a_changed_renamed_or_additional_file_is_refused(self):
        relative = min(release.REVIEWED_START_SCREEN_PICTURES)
        data = (ROOT / relative).read_bytes()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "picture.xz"
            for changed in (data[:-1], data + b"\0", bytes([data[0] ^ 1]) + data[1:]):
                path.write_bytes(changed)
                with self.subTest(size=len(changed)), self.assertRaisesRegex(release.ReleaseCheckError, "changed"):
                    release._validate_start_screen_picture(path, relative, path.stat())
        for other in ("data/nfl2k5_start_screen/title_43b.dxt1.xz", "data/other/title_43.dxt1.xz",
                      "data/nfl2k5_start_screen/Title_43.dxt1.xz"):
            self.assertNotIn(other, release.REVIEWED_START_SCREEN_PICTURES)
        self.assertNotIn(".xz", release.ALLOWED_SUFFIXES)            # so every other name is an unapproved file type

    @unittest.skipUnless(RETAIL_DISC.is_file(), "NFL2K5_RETAIL_XISO required")
    def test_the_pictures_copy_nothing_of_the_original_title_file(self):
        with nfl2k5_music_archive.Disc(str(RETAIL_DISC), descriptors=()) as disc:
            entry = screen._find(disc)
            original = disc.read_entry_range(entry, 0, entry.size)
        run = 32                                                      # four blocks of a DXT1 picture; one flat colour is no copy
        theirs = {original[at:at + run] for at in range(len(original) - run + 1)}
        for relative in release.REVIEWED_START_SCREEN_PICTURES:
            pixels = lzma.decompress((ROOT / relative).read_bytes())
            shared = [at for at in range(0, len(pixels) - run + 1, 8)
                      if len(set(pixels[at:at + run])) > 4 and pixels[at:at + run] in theirs]
            self.assertEqual(shared, [], relative)


if __name__ == "__main__":
    unittest.main()
