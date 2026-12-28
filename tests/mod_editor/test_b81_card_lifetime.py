"""A pop-up never outlives the file it is drawn from (beta 81, the halftime stop of 2026-12-24).

Chiefs at Bills, computer against computer, nobody pressing a button at halftime: at the third quarter's kickoff the game
stopped at 0x1BC7DD.  The halftime board had been told to go, the halftime show held its clock back every frame, and the
show's file was unloaded while the board was still drawn.  The game's own functions run here: the pop-up manager's update,
close and draw, the show's two clock holds and every way out of the show.
"""
from __future__ import annotations

import os
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
for _extra in (ROOT, ROOT / "tools", ROOT / "tests", Path(__file__).resolve().parent):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from mod_editor.core import nfl2k5_espn_cards as cards, nfl2k5_show_block_guard as guard  # noqa: E402
import test_b81_ot_show_block as show_tests  # noqa: E402

SLOTS, SLOT = 0xB61B50, 0xF20
ACTIVE, LIFE, CLOSING, ROW, STATE, SCENE, CLOCK = 4, 8, 0xC, 0x48, 0x48 + 0x190, 0x48 + 0x194, 0xF00
UPDATE, DRAW, CLOSE_ALL, END_ALL, TABLE = 0x8A840, 0x8A9A0, 0x8A430, 0x8A480, 0xBE5214
SCENE_AT, FREED = 0x01200000, 0x86868686
FRAME = 1 / 30
# the halftime show's two clock holds: from, to, what they skip to afterwards needs EDI only
HOLDS = ((0xD9DBB, 0xD9DD3), (0xD9DE9, 0xD9E01))
# every way out of the halftime or postgame show: over, skipped or simulated; the end of the game; quitting; a further period
WAYS_OUT = {"halftime over, skipped or simulated": (0x9F8C0, 0), "the game is over": (0x6E8D0, 4), "quit": (0xDAD00, 0),
            "a further overtime period": (0x9F940, 0)}
UNLOAD, RELEASE_NAMES = 0x432F0, {"HALFTIME", "PREGAME", "OVERLAY", "GAMEDATA"}


class Machine(show_tests.Machine):
    STUBS = {**show_tests.Machine.STUBS,
             0x2AD80: ("view_kept", 0), 0x2AC80: ("view_set", 0), 0x12D610: ("sound", 4), 0x1BC9B0: ("layers", 4), 0x1BD660: ("question", 4),
             0x84240: ("pregame_zone", 0), 0x116F40: ("e1", 0), 0x764B0: ("e2", 0), 0x1CEE90: ("e3", 0), 0xB88C0: ("e4", 0),
             0x1D3100: ("e5", 0), 0xF3580: ("e6", 0), 0x12D310: ("e7", 0)}
    del STUBS[0x9F8C0]                                       # here the subject itself

    def __init__(self, xbe):
        super().__init__(xbe)
        self.put(TABLE, cards.POPUPS)
        self.uc.mem_write(SCENE_AT, bytes(0x2000))

    def card(self, slot, row, *, clock=10.0, closing=0, state=5):
        at = SLOTS + SLOT * slot
        self.uc.mem_write(at, bytes(SLOT))
        for offset, value in ((0, slot), (ACTIVE, 1), (CLOSING, closing), (ROW, row), (STATE, state), (SCENE, SCENE_AT), (0xF10, 1)):
            self.put(at + offset, value)
        self.uc.mem_write(at + LIFE, struct.pack("<f", 100.0))
        self.uc.mem_write(at + CLOCK, struct.pack("<f", clock))

    def up(self):
        return [self.word(SLOTS + SLOT * slot + ACTIVE) for slot in (0, 1)]

    def run(self, start, end):
        from unicorn.x86_const import UC_X86_REG_EDI, UC_X86_REG_EIP, UC_X86_REG_ESP
        self.uc.reg_write(UC_X86_REG_ESP, 0x03008000)
        self.uc.reg_write(UC_X86_REG_EDI, 0x33333333)
        self.uc.emu_start(start, end, count=10_000)
        assert self.uc.reg_read(UC_X86_REG_EIP) == end and self.uc.reg_read(UC_X86_REG_ESP) == 0x03008000
        assert self.uc.reg_read(UC_X86_REG_EDI) == 0x33333333

    def leave(self, va, pop=0):
        """A function with ``pop`` bytes of arguments, called as the game calls it."""
        from unicorn.x86_const import UC_X86_REG_ESP
        self.uc.mem_write(0x03008000, struct.pack("<2I", show_tests.STOP, 0))
        self.uc.reg_write(UC_X86_REG_ESP, 0x03008000)
        self.uc.emu_start(va, show_tests.STOP, count=1_000_000)
        assert self.uc.reg_read(UC_X86_REG_ESP) == 0x03008004 + pop, hex(va)

    def frame(self, hold=None):
        if hold:
            self.run(*hold)
        self.uc.mem_write(0x03008004, struct.pack("<f", FRAME))
        from unicorn.x86_const import UC_X86_REG_ESP
        self.uc.mem_write(0x03008000, struct.pack("<I", show_tests.STOP))
        self.uc.reg_write(UC_X86_REG_ESP, 0x03008000)
        self.uc.emu_start(UPDATE, show_tests.STOP, count=1_000_000)
        assert self.uc.reg_read(UC_X86_REG_ESP) == 0x03008008


@unittest.skipUnless(show_tests._retail() is not None and show_tests.HAVE_UC, "the pinned retail USA XBE and Unicorn are required")
class LifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = show_tests._retail()
        image = show_tests.XbeImage(cls.retail)

        def patched(names=None):
            out = bytearray(cls.retail)
            for name, (va, _digest, new) in cards.program().items():
                if names is None or names(name):
                    section = next(s for s in image.sections if s.start <= va < s.end)
                    at = section.raw + va - section.start
                    out[at:at + len(new)] = new
            return bytes(out)
        cls.ours = guard.apply(patched())[0]
        cls.before = patched(lambda name: not name.startswith("show_"))            # the pop-ups' fades on the game's own code
        cls.image = image

    def text(self, va, room=64):
        section = next((s for s in self.image.sections if s.start <= va < s.end), None)
        raw = b"" if section is None else self.retail[section.raw + va - section.start:][:room]
        return raw.decode("utf-16-le", "ignore").split("\0")[0]

    def rows(self, xbe):
        """row -> (file, seconds it takes to go; below 0: at once)."""
        section = next(s for s in self.image.sections if s.start <= cards.POPUPS < s.end)
        found = {}
        for row in range(1, 32):
            raw = xbe[section.raw + cards.POPUPS + cards.POPUP_BYTES * row - section.start:][:cards.POPUP_BYTES]
            found[row] = (self.text(struct.unpack_from("<I", raw, 4)[0]), struct.unpack_from("<f", raw, 0x54)[0] if
                          struct.unpack_from("<f", raw, 0x50)[0] >= 0 else -1.0)
        return found

    def test_the_stop_as_it_was(self):
        machine = Machine(self.before)
        machine.block(free=True)
        machine.call(guard.LOADER_VA)
        machine.card(0, cards.MOVING["board"])
        machine.call(CLOSE_ALL)
        for _frame in range(120):
            machine.frame(HOLDS[0])
        self.assertEqual(machine.up(), [1, 0])                                         # told to go four seconds ago
        machine.leave(0x9F8C0)
        machine.uc.mem_write(SCENE_AT, struct.pack("<I", FREED) * 0x400)
        with self.assertRaisesRegex(AssertionError, "faulted at 0x1bc7"):
            machine.call(DRAW)

    def test_a_card_told_to_go_is_gone_in_a_quarter_second_while_the_show_holds_the_clock(self):
        for hold in HOLDS:
            for name in ("board", "table", "player_line", "matchup"):
                with self.subTest(hold=hex(hold[0]), card=name):
                    machine = Machine(self.ours)
                    machine.card(0, cards.MOVING[name])
                    for _frame in range(60):
                        machine.frame(hold)
                    self.assertEqual(machine.up(), [1, 0])
                    self.assertAlmostEqual(struct.unpack("<f", machine.uc.mem_read(SLOTS + CLOCK, 4))[0], 4 + FRAME, 4)      # still held
                    machine.call(CLOSE_ALL)
                    frames = 0
                    while machine.up()[0]:
                        machine.frame(hold)
                        frames += 1
                        self.assertLess(frames, 10)
                    self.assertEqual(frames, 8)

    def test_no_card_is_left_after_any_way_out_of_the_show(self):
        shown = [row for row, (file, _out) in self.rows(self.ours).items() if file == "HALFTIME"]
        self.assertEqual(shown, [9, 15, 27, 28, 29])
        for way, (va, pop) in WAYS_OUT.items():
            for row in shown:
                for closing, state in ((0, 5), (1, 5), (0, 1), (0, 2), (0, 3), (0, 4)):
                    with self.subTest(way=way, row=row, closing=closing, state=state):
                        machine = Machine(self.ours)
                        machine.block(free=True)
                        machine.call(guard.LOADER_VA)
                        machine.card(0, row, closing=closing, state=state)
                        machine.card(1, row, clock=60.1, closing=1)
                        machine.leave(va, pop)
                        self.assertIn("unload_context", [call[0] for call in machine.calls])
                        self.assertEqual(machine.up(), [0, 0])
                        machine.uc.mem_write(SCENE_AT, struct.pack("<I", FREED) * 0x400)
                        machine.call(DRAW)
                        machine.frame()

    def test_the_end_of_the_show_takes_its_cards_with_it(self):
        for xbe, left in ((self.before, [1, 1]), (self.ours, [0, 0])):
            machine = Machine(xbe)
            machine.card(0, cards.MOVING["board"])
            machine.card(1, cards.MOVING["table"])
            machine.run(0xDA491, 0xDA496)
            self.assertEqual(machine.up(), left)

    def test_every_card_lies_in_a_file_that_ends_it(self):
        """The list of all pop-ups: a new one, a new file or a new release has to be looked at here."""
        rows = self.rows(self.ours)
        files = {file: [row for row in rows if rows[row][0] == file] for file in {file for file, _out in rows.values()}}
        self.assertEqual(files, {"HALFTIME": [9, 15, 27, 28, 29], "PREGAME": [13], "GAMEDATA": [14],
                                 "OVERLAY": [row for row in range(1, 32) if row not in (9, 13, 14, 15, 27, 28, 29)]})
        self.assertLessEqual({row for row, (_file, out) in rows.items() if out >= 0} - {4, 17, 18, 20, 21, 23}, set(cards.MOVING.values()))
        original = self.rows(self.retail)
        self.assertEqual([row for row, (file, out) in original.items() if file == "HALFTIME" and out >= 0], [])
        # who unloads them: each name's loads of ECX right before the unload call
        text = next(s for s in self.image.sections if s.name == ".text")
        code = self.retail[text.raw:text.raw + text.raw_size]
        unloads, callers = {}, {}
        for at in range(5, len(code) - 5):
            if code[at] in (0xE8, 0xE9):
                va = text.start + at
                target = va + 5 + struct.unpack_from("<i", code, at + 1)[0]
                callers.setdefault(target, []).append(va)
                if target == UNLOAD and code[at - 5] == 0xB9:
                    name = self.text(struct.unpack_from("<I", code, at - 4)[0])
                    if name in RELEASE_NAMES:
                        unloads.setdefault(name, []).append(va)
        self.assertEqual(unloads, {"HALFTIME": [0xDA5AF], "PREGAME": [0x125C9C, 0x125CDE], "OVERLAY": [0x61A95], "GAMEDATA": [0x619CD]})
        self.assertEqual(callers[guard.RELEASE_VA], [0x6E8D9, 0x9F8C0, 0xDAD09])       # and the guard's own period start
        self.assertEqual(callers[END_ALL], [0xA3029, 0x125D01])                        # the pregame show's release ends them
        # leaving the game: the pregame file goes, then the game is taken down, which ends every pop-up (0x8A810), then the rest goes
        self.assertEqual(callers[0x8A810], [0x649FA])
        self.assertEqual(callers[0x61950], [0x61AF0, 0x645D5, 0x28FD99, 0x28FE97])
        self.assertEqual([va for va in callers[0x125C50]], [0x64B10, 0x64CA9, 0x9F663])

    def test_the_games_own_cards_run_as_before(self):
        ours = self.rows(self.ours)
        still = [row for row, kept in self.rows(self.retail).items() if kept == ours[row] and kept[1] < 0]     # no way out, and not ours
        self.assertIn(24, still)
        for hold in HOLDS:
            clocks = []
            for xbe in (self.retail, self.ours):
                machine = Machine(xbe)
                machine.card(0, 24)                                                    # the game's own, which has no way out
                for _frame in range(5):
                    machine.frame(hold)
                clocks.append(bytes(machine.uc.mem_read(SLOTS, SLOT)))
                machine.call(CLOSE_ALL)
                self.assertEqual(machine.up(), [0, 0])
                machine.run(*hold)                                                     # no pop-up on screen
            self.assertEqual(*clocks)


if __name__ == "__main__":
    unittest.main()
