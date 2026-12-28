"""The studio wall and the pages of buttons while a game loads: pictures, places in the program, the stored code. No console."""
from pathlib import Path
import os
import struct
import subprocess
import sys
import unittest

import numpy as np
from PIL import Image

try:
    import unicorn
    from unicorn import x86_const as x86
except ImportError:
    unicorn = None

from tests.mod_editor._elf32 import needs_elf32

from mod_editor.core import nfl2k5_loading_show as show
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

ROOT = Path(__file__).resolve().parents[2]
RETAIL = Path("/media/user/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)")


def pictures(project, count=5, read=None):
    """Draws the wall count times; project = the bytes of the game's sum at 0x2AB40. Values left on the x87 stack after each."""
    base, stack, scene = 0x2000000, 0x3300000, 0x3000000
    machine = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
    machine.mem_map(0, 0x4000000)
    word = lambda va, value: machine.mem_write(va, struct.pack("<I", value))
    if read:
        read(machine)
    machine.mem_write(base, show._program(base, 0x2010000, 0))
    if project:
        machine.mem_write(0x2AB40, project)
    machine.mem_write(0x449E0, bytes.fromhex("b899090000c20400"))         # the stand-in's picture
    machine.mem_write(0x2DE60, b"\xc3")                                    # the scene's own drawing
    for va, value in ((scene + 0x20, scene + 0x1000), (scene + 0x1030, scene + 0x2000), (scene + 0x2008, scene + 0x3000), (scene + 0x33FC, 0xFF4C4157),
                      (0xE5FE68, scene + 0x100000), (0xE5FE6C, scene + 0x1001F4), (0xA94AE4, 0x111), (0xA94AE0, 0x222)):
        word(va, value)
    left = []
    for _ in range(count):
        word(stack, stack + 0x1000)
        machine.reg_write(x86.UC_X86_REG_ESP, stack)
        machine.reg_write(x86.UC_X86_REG_ECX, scene)
        machine.emu_start(base + show.LABELS["show_scene"], stack + 0x1000, count=3000000)
        left.append(-(machine.reg_read(x86.UC_X86_REG_FPSW) >> 11) & 7)
    drawn = struct.unpack("<I", machine.mem_read(scene + 0x3000, 4))[0]
    return left, drawn


class Module(unittest.TestCase):
    @unittest.skipUnless(unicorn, "Unicorn required")
    def test_the_wall_leaves_nothing_on_the_x87_stack(self):
        # The game's 0x2AB40 returns a float. Thrown away as void it filled the eight places in four pictures, and the
        # presenter lost his suit on a real processor (12/27).
        left, drawn = pictures(bytes.fromhex("d9e8c20400"))                # fld1; ret 4
        self.assertEqual([0] * 5, left)
        self.assertEqual(0xFF, drawn >> 24)                               # the wall was reached

    def test_off_is_the_same_file(self):
        self.assertEqual((b"anything", {"state": "off", "changed": False}), show.apply(b"anything"))

    def test_last_owner_and_room(self):
        self.assertIn(show.OWNER, space.LATE_OWNERS)
        self.assertLessEqual(len(show.BODY), show.CODE_SIZE)

    def test_named_places_are_filled_in(self):
        base, state, career = 0x1577000, 0x14FF000, 0x14F2000
        code = show._program(base, state, career)
        self.assertEqual(show.CODE_SIZE, len(code))
        spot = {name: at for at, _kind, name in show.FIXES if isinstance(name, str)}
        self.assertEqual({"state", "career"}, set(spot))
        self.assertEqual(career, struct.unpack_from("<I", code, spot["career"])[0])
        self.assertEqual(0, struct.unpack_from("<I", show._program(base, state, 0), spot["career"])[0])

    @needs_elf32
    def test_stored_program_is_the_source(self):
        run = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import make\n"
                              "from mod_editor.core import nfl2k5_loading_show as p\n"
                              "b, l, f = make.program(); assert (b, l, tuple(f)) == (p.BODY, p.LABELS, tuple(map(tuple, p.FIXES)))",
                              str(ROOT / "tools/loading_show")],
                             cwd=ROOT, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(ROOT)})
        self.assertEqual(0, run.returncode, run.stderr[-600:])

    def test_the_files_leave_the_discs_part_empty(self):
        drawn = {"room_rail": (64, 128, 0, 128), "room_desk": (48, 108, 87, 205), "room_paper": (2, 12, 33, 94)}
        self.assertEqual(set(drawn), set(show.DISC))
        for name, (top, end, left, right) in drawn.items():
            with Image.open(show.ART / (name + ".png")) as im:
                rgba = np.asarray(im.convert("RGBA")).copy()
            self.assertTrue((rgba[top:end, left:right, 3] == 255).all(), name)
            rgba[top:end, left:right] = 0
            self.assertFalse(rgba.any(), name)


@unittest.skipUnless((RETAIL / "default.xbe").exists(), "the game's own files are absent")
class Game(unittest.TestCase):
    @unittest.skipUnless(unicorn, "Unicorn required")
    def test_the_games_own_sum_leaves_nothing_either(self):
        payload = (RETAIL / "default.xbe").read_bytes()
        base, count, table = struct.unpack_from("<I", payload, 0x104)[0], *struct.unpack_from("<II", payload, 0x11C)

        def read(machine):
            for k in range(count):
                va, size, at, raw = struct.unpack_from("<4I", payload, table - base + k * 56 + 4)
                machine.mem_write(va, payload[at:at + min(size, raw)])
        self.assertEqual([0] * 5, pictures(None, read=read)[0])

    def test_the_games_places(self):
        payload = (RETAIL / "default.xbe").read_bytes()
        image = XbeImage(payload)
        for name, va, old, new in show.edits(None):
            self.assertEqual(old, image.read(va, len(old)), name)
            self.assertEqual(len(old), len(new))
        self.assertEqual("retail", show.status(payload))
        with self.assertRaisesRegex(ValueError, "128 MB"):
            show.apply(payload, enabled=True)

    def test_the_switch_takes_the_camera_along(self):
        from mod_editor.core import nfl2k5_widescreen as widescreen
        from mod_editor.core import nfl2k5_widescreen_menus as menus
        payload, _ = widescreen.apply((RETAIL / "default.xbe").read_bytes(), widescreen.DEFAULT_ASPECT)
        payload, _ = space.apply(payload, menus.REQUESTS + show.REQUESTS, scaleout=True)
        off, _ = menus.apply(payload)
        self.assertEqual("narrow", menus.studio(off))
        self.assertEqual(off, show.apply(off)[0])
        on, _ = show.apply(off, enabled=True)
        self.assertEqual(("wide", "applied", "applied"), (menus.studio(on), menus.status(on), show.status(on)))
        self.assertEqual(on, show.apply(on, enabled=True)[0])
        # the camera alone is nobody's build
        half = menus.widen_studio(off)
        self.assertEqual("foreign", show.status(half))
        with self.assertRaisesRegex(ValueError, "other changes"):
            show.apply(half, enabled=True)

    def test_the_pictures(self):
        folder = RETAIL / "vc_53450030"
        self.assertEqual("retail", show.image_status(folder))
        with show._outer(folder) as archive:
            _at, old = show._read(archive)
            entry = archive.entries[show.OUTER]
            for at, name in zip(show.PAGES, ("offensive", "defensive")):
                head = archive.read(entry.virtual_offset + at, 0x80)
                self.assertIn(("loading_" + name + "\0").encode("utf-16le"), head)
        page = show.compile_page()
        new = [show.compile_scene(old[0]), page, page]
        self.assertEqual(show.APPLIED_ART, show._digests(new))
        self.assertEqual([len(p) for p in old], [len(p) for p in new])
        # pictures: the wall, its lettering and the seven of the room; the presenter's five and the old bands' picture stay
        before, after = (show.scenes().descriptor_summary(show.open_scene(part)) for part in (old[0], new[0]))
        changed = set()
        for one, two in zip(before, after):
            self.assertEqual(one, two)
            at, size = 0x20 + one["decoded_pixel_offset"], one["index_chain_bytes"]
            if old[0][at:at + size + 1024] != new[0][at:at + size + 1024]:
                changed.add(one["index"])
        self.assertEqual({0, 5, *show.ROOM.values()}, changed)
        # no file holds the disc's points: at most one in a hundred is equal by chance
        for name, number in {**show.ROOM, "wall": 0}.items():
            width, height, data = show.scenes().texture_rgba(show.open_scene(old[0]), number)
            theirs = np.frombuffer(data, np.uint8).reshape(height, width, 4)[..., :3]
            with Image.open(show.ART / (name + ".png")) as im:
                ours = np.asarray(im.convert("RGBA"))
            same = (ours[..., :3] == theirs).all(-1) & (ours[..., 3] > 0)
            self.assertLess(same.mean(), .01, name)
        # the scene itself: the bands' corners, two materials' light, the desk's picture coordinates; no point, no order of drawing
        allowed = set()
        for start, count in show.BANDS:
            allowed |= set(range(0x20 + start, 0x20 + start + 6 * count))
        for start in (show.WORDS_COLOUR, show.WALL_COLOUR):
            allowed |= set(range(0x20 + start, 0x20 + start + 4))
        for start, data in show._desk_coordinates(old[0]):
            allowed |= set(range(start, start + len(data)))
        self.assertLessEqual({i for i in range(sum(show.SCENE)) if old[0][i] != new[0][i]}, allowed)
        from mod_editor.core import nfl2k5_models as models
        for part in ("shapes", "submeshes", "nodes"):
            self.assertEqual(len(show.open_scene(old[0]).scene[part]), len(show.open_scene(new[0]).scene[part]))
        for x, y in zip(show.open_scene(old[0]).scene["shapes"], show.open_scene(new[0]).scene["shapes"]):
            if x["name"] not in ("c_monitor_colors", "a2_monitor_colors_reflect"):
                points = [models.read_positions(o.decoded, k, models._shape_lanes(o.scene, k, o.decoded)) for o, k in ((show.open_scene(old[0]), x), (show.open_scene(new[0]), y))]
                self.assertEqual(points[0], points[1], x["name"])
        self.assertEqual(b"WAL", new[0][sum(show.SCENE) + show.WALL_PALETTE + 1020:][:3])


if __name__ == "__main__":
    unittest.main()
