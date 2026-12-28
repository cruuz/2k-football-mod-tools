"""A play is shown again only from its own recording (nfl2k5_play_clips), run under Unicorn on the retail executable.

The game's own code runs: save, open, wait, read and load of the play files with their answers. Only the disk below it, the
recording's length and the walk of its list are stand-ins; the disk answers when the test says so.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_play_clips as clips, nfl2k5_rdata_sites as rdata, nfl2k5_show_block_guard as guard  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import RETAIL_SHA256, XbeImage  # noqa: E402

HAVE_UC = importlib.util.find_spec("unicorn") is not None
SCRATCH, STACK, STOP = 0x03000000, 0x03208000, 0x03300000
LIVE = SCRATCH                    # the recording object in the running game
BLOCK_SIZE = 0x1000
CURRENT = 0xE72A44                # the name of current.tr
OLD = "old"


def _retail() -> bytes | None:
    candidates = []
    if os.environ.get("NFL2K5_RETAIL_XBE"):
        candidates.append(Path(os.environ["NFL2K5_RETAIL_XBE"]))
    if os.environ.get("NFL2K5_RETAIL_EXTRACTION"):
        root = Path(os.environ["NFL2K5_RETAIL_EXTRACTION"])
        candidates += [root / "ESPN NFL 2K5 (USA)" / "default.xbe", root / "default.xbe"]
    for path in candidates:
        if path.is_file() and path.stat().st_size < 16 * 1024 ** 2:
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() == RETAIL_SHA256:
                return data
    return None


class Game:
    """The play files' code with a disk of the test: ``disk[number]`` is the play whose recording the file holds."""

    def __init__(self, payload: bytes, disk=None):
        import unicorn
        from unicorn import x86_const as x86
        self.x86, self.uc = x86, unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        self.uc.mem_map(0, 0x4000000)
        for section in XbeImage(payload).sections:
            self.uc.mem_write(section.start, payload[section.raw:section.raw + section.raw_size])
        self.disk, self.play, self.length, self.error = dict(disk or {}), 0, 1.0, 0
        self.owed, self.walked, self.written = [], [], []
        self.word(clips.OPENED, 0x5A5A5A5A)                            # whatever lay there
        self.word(0xB61628, LIVE), self.word(0xB6162C, BLOCK_SIZE), self.word(0xB61638, LIVE)
        self.word(0xE602EC, SCRATCH + 0x8000)                          # no second play at +0x98
        self.head(LIVE)
        self.stubs = {0x11D0A0: lambda: self.back(1), 0x84CC0: lambda: self.back(BLOCK_SIZE), 0x84D20: lambda: self.back(LIVE),
                      0x56780: self._length, 0xCCFF0: lambda: self.back(self.play), 0xCCFA0: lambda: self.back(self.reg("ECX")),
                      0x4A400: self._name, 0x48F70: self._open, 0x49020: self._write, 0x48FD0: self._close, 0x48EF0: self._find,
                      0x48FF0: self._read, 0x568B0: self._walk, 0x38F50: self._wait}
        self.uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, va, size, data: self.stubs[va]() if va in self.stubs else None)
        self.call(0x11D210)

    # the machine
    def reg(self, name, value=None):
        key = getattr(self.x86, f"UC_X86_REG_{name}")
        return self.uc.reg_read(key) if value is None else self.uc.reg_write(key, value & 0xFFFFFFFF)

    def word(self, va, value=None):
        if value is None:
            return struct.unpack("<I", self.uc.mem_read(va, 4))[0]
        self.uc.mem_write(va, struct.pack("<I", value & 0xFFFFFFFF))

    def arg(self, index):
        return self.word(self.reg("ESP") + 4 + 4 * index)

    def back(self, value, pop=0):
        esp = self.reg("ESP")
        self.reg("EIP", self.word(esp)), self.reg("ESP", esp + 4 + pop), self.reg("EAX", value)

    def call(self, va, ecx=0, edx=0, args=()):
        outer = [self.reg(n) for n in ("ESP", "EIP", "ECX", "EDX", "EAX")] if self.reg("ESP") else None
        esp = STACK if not self.reg("ESP") else self.reg("ESP") - 0x400
        for value in reversed(args):
            esp -= 4
            self.word(esp, value)
        esp -= 4
        self.word(esp, STOP)
        kept = {"EBX": 0x11, "ESI": 0x22, "EDI": 0x33, "EBP": 0x44}
        before = {name: self.reg(name) for name in kept}
        for name, value in {**kept, "ESP": esp, "ECX": ecx, "EDX": edx, "FPTAG": 0xFFFF}.items():
            self.reg(name, value)
        self.uc.emu_start(va, STOP, count=100000)
        assert self.reg("EIP") == STOP and self.reg("ESP") == esp + 4 + 4 * len(args), f"{va:#x}: stack"
        assert {name: self.reg(name) for name in kept} == kept, f"{va:#x}: registers"
        result = self.reg("EAX")
        for name, value in before.items():
            self.reg(name, value)
        if outer:
            for name, value in zip(("ESP", "EIP", "ECX", "EDX", "EAX"), outer):
                self.reg(name, value)
        else:
            self.reg("ESP", 0)
        return result

    def head(self, own):
        """A recording object as 0x574E0 builds it at ``own``, laid where the live one is."""
        self.uc.mem_write(LIVE, struct.pack("<2I", own + 0x84, own + BLOCK_SIZE) + b"\xCC" * 0x7C)

    # the stand-ins
    def _length(self):
        self.uc.mem_write(STOP + 0x100, struct.pack("<f", self.length))
        self.uc.mem_write(STOP + 0x80, b"\xD9\x05" + struct.pack("<I", STOP + 0x100) + b"\xC3")
        self.reg("EIP", STOP + 0x80)

    def _name(self):                                                   # the number stands for the name
        self.word(self.reg("ECX"), self.word(self.arg(0)))
        self.back(0, 4)

    def _number(self, name):
        return "current" if name == CURRENT else self.word(name)

    def _open(self):
        self.file = self._number(self.reg("EDX"))
        self.owed.append((self.arg(1), 0, self.reg("ECX")))
        self.back(1, 12)

    def _write(self):
        self.written.append((self.file, self.play))
        self.disk[self.file] = self.play
        self.owed.append((self.arg(3), self.arg(4), self.reg("ECX")))
        self.back(1, 20)

    def _close(self):
        answer = (self.reg("EDX"), self.arg(0), self.reg("ECX"))
        self.owed.append(answer)
        self.back(1, 4)

    def _find(self):
        self.reading = self._number(self.reg("EDX"))
        self.back(int(self.reading in self.disk))

    def _read(self):
        self.head(LIVE - 0x40000 if self.disk[self.reading] == OLD else LIVE)     # an old game's block lay elsewhere
        self.owed.append((self.arg(3), self.arg(4), self.reg("ECX")))
        self.back(1, 20)

    def _walk(self):
        self.walked.append(self.disk[self.reading])
        self.back(1, 4)

    def _wait(self):
        """The game's wait: one answer of the disk (only a file that is open and unused owes none)."""
        assert self.owed or self.word(clips.STATE) == 2, "waits for a disk that owes nothing"
        esp = self.reg("ESP")
        if self.owed:
            self._answer()
        assert self.reg("ESP") == esp
        self.back(0)

    def _answer(self):
        routine, value, item = self.owed.pop(0)
        self.word(item + 0x20, self.error)
        self.call(routine, edx=item, args=(value,))

    # what the test does
    def answers(self):
        while self.owed:
            self._answer()

    def begins(self):
        self.call(0x11D200)
        self.call(0x11D230)

    def ends(self, play, length=1.0):
        self.play, self.length = play, length
        self.call(0x11D110)

    def whole(self, play, *, late=False, length=1.0, error=0):
        self.begins()
        if not late:
            self.answers()
        self.ends(play, length)
        self.error = error
        self.answers()
        self.error = 0

    def shown(self, play):
        """What the show gets for a play: the play whose recording is walked, or None."""
        self.walked = []
        loaded = self.call(0x11D550, ecx=play)
        assert bool(loaded) == bool(self.walked) and not self.owed
        return self.walked[0] if loaded else None


OLD_DISK = {number: OLD for number in range(40)}


@unittest.skipUnless(_retail() is not None and HAVE_UC, "the pinned retail USA XBE and Unicorn are required")
class PlayClipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = _retail()
        cls.patched = clips.apply(cls.retail)[0]

    def game(self, payload=None):
        return Game(payload or self.patched, OLD_DISK)

    def all_shown(self, game, plays):
        return [game.shown(play) for play in plays]

    def test_every_play_of_a_healthy_disk_is_kept(self):
        for payload in (self.retail, self.patched):
            game = self.game(payload)
            for play in range(100, 112):
                game.whole(play)
            self.assertEqual(self.all_shown(game, range(100, 112)), list(range(100, 112)))
            self.assertEqual(game.written, [(play - 100, play) for play in range(100, 112)])

    def test_a_play_that_ends_before_its_file_is_open(self):
        def run(payload):
            game = self.game(payload)
            for play in range(100, 108):
                game.whole(play, late=play == 103)
            return self.all_shown(game, range(100, 108)), game
        shown, _game = run(self.retail)                                # the game of 2004: foreign and old recordings
        self.assertEqual(shown, [100, 101, 102, 104, OLD, 105, 106, 107])
        shown, game = run(self.patched)
        self.assertEqual(shown, [100, 101, 102, None, None, 105, 106, 107])
        self.assertNotIn((3, 104), game.written)

    def test_three_such_plays_in_a_row(self):
        game = self.game()
        for play in range(100, 110):
            game.whole(play, late=play in (103, 104, 105))
        shown = self.all_shown(game, range(100, 110))
        self.assertTrue(all(got in (play, None) for play, got in zip(range(100, 110), shown)), shown)
        self.assertEqual(shown[:3] + shown[7:], [100, 101, 102, 107, 108, 109])

    def test_a_file_that_stays_closed_over_three_plays(self):
        game = self.game()
        game.whole(100)
        game.begins()                                                  # no answer for three plays
        for play in (101, 102, 103):
            game.ends(play)
            game.begins()
        game.answers()
        for play in (104, 105, 106):
            game.ends(play)
            game.answers()
            game.begins()
            game.answers()
        self.assertEqual(self.all_shown(game, range(100, 107)), [100, None, None, None, None, 105, 106])

    def test_an_empty_recording_keeps_nothing_of_an_earlier_game(self):
        for payload, wanted in ((self.retail, [100, 101, OLD, 102 + 1, 104]), (self.patched, [100, 101, None, None, 104])):
            game = self.game(payload)
            for play in range(100, 105):
                game.whole(play)
            game.call(0x11D210)                                        # the next game of the same evening
            game.disk = dict(OLD_DISK)
            for play in range(100, 105):
                game.whole(play, length=0.0 if play == 102 else 1.0)
            shown = self.all_shown(game, range(100, 105))
            if payload is self.patched:
                self.assertEqual(shown, wanted)
            else:
                self.assertTrue(any(got not in (play, None) for play, got in zip(range(100, 105), shown)), shown)

    def test_a_write_that_fails_is_not_shown(self):
        game = self.game()
        for play in range(100, 104):
            game.whole(play, error=5 if play == 101 else 0)
        self.assertEqual(self.all_shown(game, range(100, 104)), [100, None, 102, 103])

    def test_a_write_still_running_when_the_next_play_begins_is_not_shown(self):
        for payload, wanted in ((self.retail, 1), (self.patched, 0)):
            game = self.game(payload)
            game.begins()
            game.answers()
            game.ends(100)
            game.begins()                                              # play 101 records over the memory being written
            game.ends(101)
            game.answers()
            self.assertEqual(game.word(clips.WRITTEN), wanted)
        self.assertEqual(self.all_shown(game, (100, 101)), [None, None])

    def test_the_wait_for_the_disk_marks_no_play(self):
        for payload, wanted in ((self.retail, 1), (self.patched, 0)):
            game = self.game(payload)
            game.whole(100, late=True)                                 # number 0 has no file of its own
            game.answers()
            game.word(clips.GOOD, 1)
            game.word(clips.STATE, 2)                                  # a file is open and nobody wrote it
            game.call(0x11D2A0)
            self.assertEqual((game.word(clips.STATE), game.word(clips.WRITTEN)), (0, wanted))

    def test_the_wait_ends_whatever_the_disk_is_doing(self):
        game = self.game()
        game.begins()
        game.call(0x11D2A0)                                            # opening
        self.assertEqual(game.word(clips.STATE), 0)
        game.begins()
        game.answers()
        game.ends(100)
        game.call(0x11D2A0)                                            # writing: the play is kept
        self.assertEqual((game.word(clips.STATE), game.shown(100)), (0, 100))
        game.begins()
        game.ends(101)
        game.answers()
        game.begins()
        game.ends(102)                                                 # closing the file of number 1
        self.assertEqual(game.word(clips.STATE), 4)
        game.call(0x11D2A0)
        self.assertEqual((game.word(clips.STATE), game.shown(101), game.shown(102)), (0, None, None))

    def test_a_recording_from_another_place_is_not_walked(self):
        for payload, wanted in ((self.retail, OLD), (self.patched, None)):
            game = self.game(payload)
            game.whole(100)
            game.disk[0] = OLD                                         # marked good, but another game's
            self.assertEqual(game.shown(100), wanted)
        self.assertEqual((game.word(LIVE), game.word(LIVE + 4)), (LIVE + 0x84, LIVE + BLOCK_SIZE))    # empty and whole again
        self.assertEqual((game.word(LIVE + 0x20), game.word(LIVE + 0x24)), (LIVE + 0x20, LIVE + 0x20))
        game.whole(101)
        self.assertEqual(game.shown(101), 101)

    def test_a_read_that_fails_leaves_a_whole_recording(self):
        game = self.game()
        game.whole(100)
        game.disk[0] = OLD
        game.error = 5
        self.assertIsNone(game.shown(100))
        self.assertEqual((game.word(LIVE), game.word(LIVE + 4)), (LIVE + 0x84, LIVE + BLOCK_SIZE))

    def test_a_play_without_a_file_leaves_the_memory_alone(self):
        game = self.game()
        game.whole(100, late=True)
        before = bytes(game.uc.mem_read(LIVE, 0x84)), game.word(0xBB6B00)
        self.assertIsNone(game.shown(100))
        self.assertEqual((bytes(game.uc.mem_read(LIVE, 0x84)), game.word(0xBB6B00)), before)

    def test_the_count_stops_at_the_lists_end(self):
        game = self.game()
        game.word(clips.COUNT, 0x3FE)
        for play in (100, 101, 102):
            game.whole(play)
        self.assertEqual((game.word(clips.COUNT), game.word(clips.WRITTEN + 0x1000), game.shown(100)), (0x3FF, 0, 100))

    def test_only_the_sites_change(self):
        extents = [(rdata.offset_of(self.retail, va), len(before)) for _, va, before, _ in clips.SITES]
        outside = [i for i, (a, b) in enumerate(zip(self.retail, self.patched))
                   if a != b and i >= 0x1000 and not any(o <= i < o + n for o, n in extents)]
        self.assertEqual((outside, len(self.retail)), ([], len(self.patched)))
        self.assertEqual((clips.status(self.retail), clips.status(self.patched)), ("retail", "applied"))
        self.assertEqual(clips.apply(self.patched)[0], self.patched)
        broken = bytearray(self.retail)
        broken[rdata.offset_of(self.retail, 0x11D021)] ^= 1
        self.assertEqual(clips.status(bytes(broken)), "foreign")

    def test_the_show_block_guards_step_installs_it(self):
        from types import SimpleNamespace
        from mod_editor.core import mod_build
        files = {"xbe": self.retail}
        with mock.patch.object(mod_build, "_xbe_bytes", lambda target: files["xbe"]), \
                mock.patch.object(mod_build, "_write_xbe_bytes", lambda target, payload: files.update(xbe=payload)):
            receipt = {"steps": [], "result": {}}
            mod_build._apply_show_block_guard(SimpleNamespace(show_block_guard=False), Path("x"), receipt, lambda *a: None)
            self.assertEqual(files["xbe"], self.retail)
            mod_build._apply_show_block_guard(SimpleNamespace(show_block_guard=True), Path("x"), receipt, lambda *a: None)
        self.assertEqual((guard.status(files["xbe"]), clips.status(files["xbe"])), ("applied", "applied"))
        self.assertEqual(receipt["steps"][0]["play_clips"]["status"], "applied")
        # the v0.9 update writes the guard itself, never this
        self.assertEqual(clips.status(guard.apply(self.retail)[0]), "retail")


class ByteTests(unittest.TestCase):
    def test_every_site_keeps_its_extent(self):
        self.assertEqual([(va, len(before), len(after)) for _l, va, before, after in clips.SITES],
                         [(0x11D110, 0xF0, 0xF0), (0x11D230, 0x70, 0x70), (0x11D2A0, 0x60, 0x60), (0x11D476, 0x35, 0x35),
                          (0x11D500, 0x50, 0x50)])
        self.assertEqual({va for va, _size, _what in clips.GUARDS}, set(clips.GUARD_SHA256))

    @unittest.skipUnless(shutil.which("as") and shutil.which("ld") and (ROOT / "tools" / "nfl2k5_play_clips").is_dir(),
                         "GNU as and ld and the tools/nfl2k5_play_clips sources are required (a packaged tree has no sources)")
    def test_the_assembly_sources_give_the_installed_bytes(self):
        from tests.i386_toolchain import gnu_as_elf32, gnu_ld_elf_i386
        reason = gnu_as_elf32() or gnu_ld_elf_i386()
        if reason:
            self.skipTest(reason)
        folder = ROOT / "tools" / "nfl2k5_play_clips"
        for (label, va, before, after), name in zip(clips.SITES, ("save", "open", "idle", "check", "load")):
            with self.subTest(site=label), tempfile.TemporaryDirectory() as temp:
                obj, out = Path(temp) / "o.o", Path(temp) / "o.bin"
                subprocess.run(["as", "--32", "-o", str(obj), str(folder / f"{name}.S")], check=True)
                subprocess.run(["ld", "-m", "elf_i386", f"-Ttext={va:#x}", "--oformat", "binary", "-e", "_start",
                                "-o", str(out), str(obj)], check=True)
                code = out.read_bytes()
                self.assertEqual(code + b"\x90" * (len(before) - len(code)), after)


if __name__ == "__main__":
    unittest.main()
