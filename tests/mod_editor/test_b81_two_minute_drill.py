"""beta 81: the 2-Minute Drill (nfl2k5_two_minute_drill), its restart rules run in Unicorn over the game's own code."""
from __future__ import annotations

import os
import re
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
try:
    import unicorn
    from unicorn import x86_const as x86
except Exception:  # noqa: BLE001
    unicorn = None

RETAIL_XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE", "") or ROOT / "extracted/ESPN NFL 2K5 (USA)/default.xbe")
STACK, HEAP, END = 0x2100000, 0x2000000, 0x2020000
MANAGER, CLOCK, RECORD, SCORES = HEAP, HEAP + 0x1000, HEAP + 0x2000, (HEAP + 0x3000, HEAP + 0x3100)
HOME, AWAY = 0xE5FC20, 0xE5FC60
MODE, OWN_SITUATION = 0xE5FF80, 0xE6014C
LAST, DEFENSE, PERSONS = HEAP + 0x2100, 0xE60284, 0x30       # the record before the play


@unittest.skipUnless(RETAIL_XBE.is_file() and unicorn, "needs the retail default.xbe and unicorn")
class TwoMinuteDrill(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import (nfl2k5_contract_college_guard as small_owner, nfl2k5_two_minute_drill as drill,
                                     nfl2k5_xbe_space as space)
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        cls.drill, cls.Image = drill, XbeImage
        cls.retail = RETAIL_XBE.read_bytes()
        cls.base = space.apply(cls.retail, small_owner.REQUESTS, scaleout=True)[0]
        cls.applied = drill.apply(cls.base)[0]
        cls.va = drill.PAGE.allocation(cls.applied)
        cls.labels = drill.PAGE.page(cls.va)[1]
        cls.armed = cls.labels["armed"]

    def setUp(self):
        image = self.Image(self.applied)
        mu = self.mu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        for lo, size in ((0x50000, 0x4B0000), (0xE5F000, 0x2000), (0xB70000, 0x2000), (HEAP, 0x21000), (STACK, 0x10000),
                         (self.va & ~0xFFF, 0x1000), (self.armed & ~0xFFF, 0x1000)):
            mu.mem_map(lo, size)
        for lo, size in ((0x64000, 0x1000), (0xAB000, 0x1000), (0xAF000, 0x1000), (0xB9000, 0x1000), (0x10B000, 0x2000), (0x11A000, 0x1000), (0x148000, 0x1000), (0x157000, 0x2000),
                         (0x4E4000, 0x4000), (0x4F6000, 0x1000)):
            mu.mem_write(lo, image.read(lo, size))
        mu.mem_write(self.va, image.read(self.va, self.drill.CODE_SIZE))
        self.word(0xE6028C, CLOCK); self.word(HOME + 8, SCORES[0]); self.word(AWAY + 8, SCORES[1])
        self.word(HOME, AWAY); self.word(AWAY, HOME); self.word(0xE602D8, LAST); self.word(DEFENSE, AWAY)
        self.word(AWAY + PERSONS, 0); self.word(HOME + PERSONS, HEAP + 0x4000)
        self.word(MODE, 8); self.word(self.armed, 2)

    def word(self, va, value=None):
        if value is None:
            return struct.unpack("<I", self.mu.mem_read(va, 4))[0]
        self.mu.mem_write(va, struct.pack("<I", value & 0xFFFFFFFF))

    def real(self, va, value=None):
        if value is None:
            return struct.unpack("<f", self.mu.mem_read(va, 4))[0]
        self.mu.mem_write(va, struct.pack("<f", value))

    def run_to(self, start, stops, **regs):
        """Run from ``start``; every address in ``stops`` ends the run. Returns the one that was reached."""
        self.word(STACK + 0x8000, END)
        self.mu.reg_write(x86.UC_X86_REG_ESP, STACK + 0x8000)
        for name, value in regs.items():
            self.mu.reg_write(getattr(x86, "UC_X86_REG_" + name.upper()), value)
        hit = []

        def step(uc, at, _size, _):
            if at in stops or at == END:
                hit.append(at); uc.emu_stop()
        hook = self.mu.hook_add(unicorn.UC_HOOK_CODE, step)
        self.mu.emu_start(start, END, count=2000)
        self.mu.hook_del(hook)
        return hit[0] if hit else self.mu.reg_read(x86.UC_X86_REG_EIP)

    def play(self, *, phase=4, offense=HOME, points=0, down=2, clock=61.5, side=0, spot=300.0):
        """One record as the game leaves it after a play, then the record hook up to the game's own first call."""
        self.mu.mem_write(RECORD, b"\0" * 0xB0)
        for at, v in ((0, phase), (4, 1), (8, down), (0xC, 1), (0x10, HOME), (0x14, offense), (0x74, points)):
            self.word(RECORD + at, v)
        self.real(RECORD + 0x38, spot); self.real(RECORD + 0x48, spot); self.real(CLOCK + 0x10, clock)
        self.mu.mem_write(LAST, bytes(range(1, 0xB1))); self.word(LAST, 4); self.word(LAST + 8, 3); self.word(LAST + 0x74, 0)
        self.word(0xE60158, side); self.word(0xE60288, 0)
        for s in SCORES:
            self.word(s, 0); self.word(s + 4, 1)
        self.assertEqual(self.run_to(0xB90A0, {0xA0520}, esi=RECORD, edi=5, ebx=6), 0xA0520)
        r = lambda n: self.mu.reg_read(getattr(x86, "UC_X86_REG_" + n))   # noqa: E731
        self.assertEqual((r("ESI"), r("ECX"), r("EDI"), r("EBX"), r("ESP")), (RECORD, RECORD, 5, 6, STACK + 0x8000 - 4))
        self.assertEqual(self.word(r("ESP")) - self.labels["apply"], 7)

    def assert_last(self, clock, side=0, board=(0, 0)):
        """The series is over: the situation before the play stands, time and timeouts too, and a new series is due."""
        self.assertEqual(self.mu.mem_read(RECORD, 0xB0), self.mu.mem_read(LAST, 0xB0))
        self.assertEqual((self.word(RECORD + 8), self.word(self.armed)), (3, 3))
        self.assertEqual([(self.word(s), self.word(s + 4)) for s in SCORES], [(n, 1) for n in board])
        left = self.real(CLOCK + 0x10)
        self.assertGreater(left, 0.0)                             # 0:00 here would end the match in the scenes (0xA1330)
        self.assertAlmostEqual(left, max(clock, 0.0), 5)
        self.assertEqual(self.word(0xE60288), HOME if side else AWAY)     # reads as a change of possession: the clock stops

    def huddle(self, state=0xB):
        """The announcement of the match's next state, with the game's own way to a record in between."""
        due = self.word(self.armed) == 3 and state == 0xB
        self.mu.mem_write(0xA0520, b"\xf4")                       # books a play: never for the start of a series
        self.mu.mem_write(0xA0546, b"\xff\x05" + struct.pack("<I", HEAP + 0x5000) + b"\x5e\xc3"); self.word(HEAP + 0x5000, 0)
        self.mu.mem_write(0xB90A7, b"\xc3")
        self.word(0xE602B8, 0x12)
        pages = (0xB70B60, 0xB70B61, 0xB71874, 0xB71875)          # where the play menu opens: the page of the last pick
        for at in pages:
            self.mu.mem_write(at, b"\x0a")
        self.assertEqual(self.run_to(0xAF260, {0xA14C0}, ecx=state, esi=77, edi=5, ebx=6), 0xA14C0)
        r = lambda n: self.mu.reg_read(getattr(x86, "UC_X86_REG_" + n))   # noqa: E731
        self.assertEqual((r("ESI"), r("ECX"), r("EDX"), r("EDI"), r("EBX"), r("ESP")), (state, 0x12, state, 5, 6, STACK + 0x8000 - 8))
        self.assertEqual(self.word(r("ESP") + 4), 77)
        self.assertEqual(self.word(HEAP + 0x5000), int(due))
        self.assertEqual({self.mu.mem_read(at, 1)[0] for at in pages}, {0 if due else 0xA})

    def assert_start(self, side=0, timeouts=(3, 0)):
        self.assertEqual(self.word(self.armed), 2)
        way, own, other = (1, HOME, AWAY) if side == 0 else (-1, AWAY, HOME)
        self.assertEqual([self.word(LAST + o) for o in (0, 4, 8, 0xC, 0x10, 0x14, 0x74, 0x80)],
                         [4, 1, 1, way & 0xFFFFFFFF, own, own, 0, 0])
        for at, yards in ((0x38, -25), (0x48, -25), (0x58, -15)):
            self.assertAlmostEqual(self.real(LAST + at), yards * 91.44 * way, 2)
        self.assertEqual([self.real(LAST + o) for o in (0x3C, 0x4C, 0x5C)], [1.0] * 3)
        self.assertEqual(self.real(CLOCK + 0x10), 120.0)
        self.assertEqual([(self.word(s), self.word(s + 4)) for s in SCORES], [(0, n) for n in timeouts])
        self.assertEqual(self.word(0xE60288), other)              # reads as a change of possession: the clock waits

    def assert_untouched(self, down):
        self.assertEqual((self.word(RECORD + 8), self.word(SCORES[0]), self.word(SCORES[0] + 4), self.word(self.armed)), (down, 0, 1, 2))
        self.assertNotEqual(self.real(CLOCK + 0x10), 120.0)

    def test_the_next_down_and_a_first_down_go_on_as_the_game_has_them(self):
        for down in (1, 2, 3, 4):
            self.play(down=down); self.assert_untouched(down)

    def test_everything_that_ends_a_drive_starts_over_at_the_next_huddle(self):
        for case in (dict(points=1, phase=3), dict(points=2, phase=1), dict(points=4), dict(offense=AWAY), dict(phase=1),
                     dict(phase=2), dict(clock=0.0), dict(clock=-0.02), dict(clock=0.0, points=1, phase=3)):
            with self.subTest(case):
                clock, board = case.get("clock", 61.5), ({1: 6, 2: 3}.get(case.get("points"), 0), 0)
                self.play(**case); self.assert_last(clock, board=board)
                for state in (0x10, 0x12):                        # the scenes: nothing moves on the scorebar
                    self.huddle(state); self.assert_last(clock, board=board)
                self.huddle(); self.assert_start()
                self.huddle(); self.assert_start()                # and once only
        self.play(points=1, phase=3, offense=AWAY); self.assert_last(61.5, board=(0, 6))  # brought back by the defense
        self.huddle(); self.assert_start()

    def test_only_a_person_on_defense_has_timeouts(self):
        """None for the computer's defense, three for the offense and for a person who defends."""
        self.word(HOME + PERSONS, 0)                              # a computer's offense keeps its own
        self.play(points=1, phase=3); self.huddle(); self.assert_start(timeouts=(3, 0))
        self.word(SCORES[0] + 4, 2); self.word(SCORES[1] + 4, 3)
        self.play(); self.word(SCORES[0] + 4, 2); self.word(SCORES[1] + 4, 3); self.huddle(0xC)
        self.assertEqual([self.word(s + 4) for s in SCORES], [2, 3])
        self.huddle()                                             # also in the first huddle after loading, where all have three
        self.assertEqual([self.word(s + 4) for s in SCORES], [2, 0])
        self.word(AWAY + PERSONS, HEAP + 0x4000)
        self.play(points=1, phase=3); self.huddle(); self.assert_start(timeouts=(3, 3))
        for mode, flag in ((4, 2), (8, 1), (0, 2)):
            self.word(AWAY + PERSONS, 0); self.word(MODE, mode); self.word(self.armed, flag); self.word(SCORES[1] + 4, 3)
            self.huddle()
            self.assertEqual(self.word(SCORES[1] + 4), 3)

    def test_the_away_side_attacks_the_other_way(self):
        self.play(side=1, offense=AWAY); self.assert_untouched(2)
        self.word(DEFENSE, HOME)                                  # and a person defends
        self.play(side=1, offense=HOME); self.assert_last(61.5, 1); self.huddle(); self.assert_start(1, (3, 3))

    def test_other_matches_never_start_over(self):
        for mode, flag in ((4, 2), (5, 2), (8, 0), (8, 1), (0, 2)):
            self.word(MODE, mode); self.word(self.armed, flag)
            self.play(points=1, phase=3, clock=0.0)
            self.assertEqual((self.word(RECORD + 0x74), self.word(SCORES[0]), self.word(0xE60288)), (1, 0, 0))
            self.huddle(); self.assertEqual((self.word(SCORES[0] + 4), self.word(SCORES[1] + 4)), (1, 1))

    def test_time_up_between_plays_stops_the_match_not_the_quarter(self):
        """Seen in the running game 12/22: straight to the huddle state the players stay at the old line and the defense is
        offside at the new one; the whistle of a penalty (0xE94D0) needs somebody who fouled. The referee's own stop does it."""
        self.assertEqual(self.Image(self.applied).read(0xA01D7, 5), b"\xe8" + struct.pack("<i", 0x1588B0 - 0xA01DC))   # as at 2:00
        self.assertEqual(self.Image(self.applied).read(0x1588C3, 5), b"\xe8" + struct.pack("<i", 0xAF4F0 - 0x1588C8))
        parts = (0x834F0, 0x8A430, 0xB6EB0, 0xB6E10, 0xE9520, 0x188F40)
        for at in parts:
            self.mu.mem_write(at, b"\xc3")
        for state in (0xB, 0xC, 0xD):
            with self.subTest(state=state):
                self.play(); self.word(self.armed, 2); self.word(0xE602B8, state); self.real(CLOCK + 0x10, 0.0)
                self.word(CLOCK + 0x18, 9); self.word(0xE602C8, 0)
                self.assertEqual(self.run_to(0x157EAE, {0x9FC30, 0xA2970}, ecx=4), 0x9FC30)
                self.assertEqual(self.mu.reg_read(x86.UC_X86_REG_ESP), STACK + 0x8000)
                self.assertEqual((self.word(self.armed), self.word(0xE602C8), self.word(CLOCK + 0x18) & 2), (3, 0x18, 2))
                self.assertTrue(0.0 < self.real(CLOCK + 0x10) < 0.01)
                self.huddle(0x13); self.assertEqual(self.word(self.armed), 3)       # the stop itself changes nothing
                self.huddle(); self.assert_start()
        self.word(self.armed, 1)
        self.assertEqual(self.run_to(0x157EAE, {0x9FC30, 0xA2970}, ecx=4), 0xA2970)
        self.assertEqual(self.mu.reg_read(x86.UC_X86_REG_ECX), 4)

    def load(self, mode, flag):
        self.word(MODE, mode); self.word(self.armed, flag); self.word(0xE60170, 7)
        self.assertEqual(self.run_to(0x645B8, {0x64560}, ecx=99), 0x64560)
        self.assertEqual(self.mu.reg_read(x86.UC_X86_REG_ECX), 99)
        return self.word(MODE), self.word(0xE60170)

    def test_an_armed_practice_becomes_the_situation_behind_the_choice_of_place(self):
        self.assertEqual(self.load(0, 2), (8, -25 & 0xFFFFFFFF))
        self.assertEqual([self.word(a) for a in (0xE60150, 0xE60154, 0xE60158, 0xE6015C, 0xE60160, 0xE60164, 0xE6016C, 0xE60174)],
                         [0, 0, 0, 3, 3, 3, 1, 10])
        self.assertEqual(self.real(0xE60168), 120.0)
        self.assertEqual((self.load(0, 3)[0], self.word(self.armed)), (8, 2))          # left in the scenes of the last one
        for mode, flag in ((0, 1), (0, 0), (2, 1), (3, 2), (4, 2), (8, 1), (8, 2), (6, 3)):
            self.word(OWN_SITUATION, 5)
            self.assertEqual(self.load(mode, flag), (mode, 7))
            self.assertEqual(self.word(OWN_SITUATION), 5)
            self.assertLess(self.word(self.armed), 2)             # a drill that was armed and not played is over as well

    def test_the_guardian_caps_know_the_drill(self):
        """Their code (its own branch until the merge) asks: mode 8 and 0xE6014C at 2 or more. The game itself stores 0 or 1."""
        self.assertGreaterEqual(self.drill.IN_DRILL, 2)
        self.load(0, 2); self.assertEqual((self.word(MODE), self.word(OWN_SITUATION)), (8, 2))
        try:
            from mod_editor.core import nfl2k5_guardian_cap_nxt as cap
        except ImportError:
            return
        self.assertEqual((cap.DRILL_VA, cap.MODE_VA), (OWN_SITUATION, MODE))

    def test_every_check_for_the_users_own_situation_is_known(self):
        """All places of the game that compare 0xE6014C with 1: four count the drill in, two leave it out on purpose."""
        def sites(xbe):
            image, found, word = self.Image(xbe), {}, struct.pack("<I", OWN_SITUATION)
            code = image.read(0x11000, 0x400000)
            at = code.find(word)
            while at >= 0:
                va = 0x11000 + at
                if code[at - 2:at] == b"\x83\x3d" and code[at + 4] == 1:       # cmp dword [word], 1 ; jcc
                    found[va - 2] = code[at + 5]
                elif code[at - 1] == 0xA1 and code[at + 4] != 0xC3:            # mov eax, [word] ; ... cmp eax, 1 (or edi = 1) ; jcc
                    near = re.search(rb"(?:\x83\xf8\x01|\x3b\xc7)(?:\x0f)?([\x72-\x75\x82-\x85])", code[at + 4:at + 0x30])
                    if near and b"\x85\xc0" not in code[at + 4:at + 8]:
                        found[va - 1] = near.group(1)[0]
                at = code.find(word, at + 1)
            return found
        self.assertEqual(sites(self.retail), {0x6F1DB: 0x75, 0x11100C: 0x75, 0x250E03: 0x75, 0xD62FC: 0x75, 0x10C049: 0x85})
        self.assertEqual(sites(self.applied), {0x6F1DB: 0x75, 0x11100C: 0x75, 0x250E03: 0x72, 0xD62FC: 0x72, 0x10C049: 0x82})

    def test_leaving_gives_back_every_word_a_save_would_carry(self):
        """The block every save begins with (0xE5FF80..0xE60260) is the same after the drill as before it was loaded."""
        for mode, over in ((1, False), (0, True)):
            with self.subTest(mode=mode, over=over):
                self.mu.mem_write(MODE, bytes((i * 37 + mode) & 0xFF for i in range(0x2E0)))
                self.word(0xE602FC, 0); self.word(MODE, mode); self.word(0xE60170, 7)
                before = bytes(self.mu.mem_read(MODE, 0x2E0))
                self.assertEqual(self.load(mode, 2), (8, -25 & 0xFFFFFFFF))
                self.assertEqual(self.word(OWN_SITUATION), 2)
                self.assertNotEqual(bytes(self.mu.mem_read(MODE, 0x2E0)), before)
                self.word(self.armed, 3 if over else 2)
                self.mu.mem_write(0x645D0, b"\xc3")               # the game's own teardown
                self.assertEqual(self.run_to(0x64CB3, {0x64CB8}, esi=11, edi=12, ebx=13), 0x64CB8)
                self.assertEqual([self.mu.reg_read(r) for r in (x86.UC_X86_REG_ESI, x86.UC_X86_REG_EDI, x86.UC_X86_REG_EBX)],
                                 [11, 12, 13])
                self.assertEqual(bytes(self.mu.mem_read(MODE, 0x2E0)), before)
                self.assertEqual(self.word(self.armed), 2)        # Team Select behind it still offers the drill
                self.run_to(0x64CB3, {0x64CB8}); self.assertEqual(bytes(self.mu.mem_read(MODE, 0x2E0)), before)
        for mode, flag in ((8, 0), (4, 2), (1, 0)):               # any other match keeps its words
            self.word(MODE, mode); self.word(self.armed, flag); self.word(0xE60170, 9)
            self.run_to(0x64CB3, {0x64CB8}); self.assertEqual((self.word(MODE), self.word(0xE60170)), (mode, 9))

    def test_the_games_own_situation_writer_takes_it(self):
        self.load(0, 2)
        self.assertEqual(self.word(OWN_SITUATION), 2)
        self.assertEqual(self.run_to(0x10C040, {0x10BD80}), 0x10BD80)
        s = self.mu.reg_read(x86.UC_X86_REG_ECX)
        self.assertEqual([self.word(s + o) for o in (0, 4, 8, 0xC, 0x10, 0x14, 0x18, 0x20, 0x24)], [0, 0, 0, 1, 3, 3, 3, 1, 1])
        self.assertEqual(self.real(s + 0x1C), 120.0)
        self.assertAlmostEqual(self.real(s + 0x38), -25 * 91.44, 2); self.assertAlmostEqual(self.real(s + 0x48), -15 * 91.44, 2)

    def test_the_sideline_people_stay_at_home_and_nobody_is_healed_only_in_the_drill(self):
        for site, target in ((0x64840, 0x95D40), (0x648B1, 0x11A0A0), (0x10BFD2, 0xE6680)):
            self.word(self.armed, 2)
            self.assertEqual(self.run_to(site, {target, site + 5}, ecx=99), site + 5)
            self.word(self.armed, 1)
            self.assertEqual(self.run_to(site, {target, site + 5}, ecx=99), target)
            self.assertEqual(self.mu.reg_read(x86.UC_X86_REG_ECX), 0xE729E4 if site == 0x648B1 else 99)

    def test_the_drill_starts_without_a_two_minute_warning(self):
        for flag, rules in ((2, 0x20), (1, 0)):
            self.word(MODE, 8); self.word(self.armed, flag); self.word(0xE602FC, 0)
            self.assertEqual(self.run_to(0x157DE1, {0xA0190, 0x157DE6}), 0x157DE6 if flag == 2 else 0xA0190)
            self.assertEqual(self.word(0xE602FC), rules)

    def test_practice_screens_disarm_and_the_new_row_arms(self):
        self.assertEqual(self.run_to(0x148AE0, {0xE33F0}), 0xE33F0)
        self.assertEqual(self.word(self.armed), 0)
        image, rows = self.Image(self.applied), self.labels["rows"]
        self.assertEqual(struct.unpack("<I", image.read(0x5015DC, 4))[0], rows)
        table = [struct.unpack("<13I", image.read(rows + i * 0x34, 0x34)) for i in range(8)]
        retail = [struct.unpack("<13I", self.Image(self.retail).read(0x501460 + i * 0x34, 0x34)) for i in range(7)]
        self.assertEqual(table[:5] + table[6:], retail)
        kind, name, screen = table[5][:3]
        self.assertEqual((kind, image.read(name, 30).decode("utf-16le")), (0, "2-Minute Drill\0"))
        words = struct.unpack("<12I", image.read(screen, 0x30))
        original = struct.unpack("<12I", self.Image(self.retail).read(0x5275F8, 0x30))
        self.assertEqual(words[:1] + words[2:], original[:1] + original[2:])
        events = [struct.unpack("<2I", image.read(words[1] + i * 8, 8)) for i in range(11)]
        plain = [struct.unpack("<2I", self.Image(self.retail).read(original[1] + i * 8, 8)) for i in range(11)]
        self.assertEqual([e for e in events if e[0] != 1], [e for e in plain if e[0] != 1])
        self.assertEqual(struct.unpack("<2I", image.read(dict(events)[1], 8)), (1, self.labels["enter"]))

    def test_practice_type_has_a_fifth_choice(self):
        TYPE, names = 0xE601D4, {0: 0xE6968C, 1: 0xE696A8, 2: 0xE696C8, 3: 0xE696E4}
        self.mu.mem_write(0x4F2508, self.Image(self.retail).read(0x4F2508, 16))
        self.mu.mem_write(0xE33F0, self.Image(self.retail).read(0xE33F0, 0x54))
        self.mu.mem_write(0x61FE0, self.Image(self.retail).read(0x61FE0, 7))
        self.mu.mem_map(0xB34000, 0x1000)

        def press(at):
            self.assertEqual(self.run_to(at, set()), END)
            self.assertEqual(self.mu.reg_read(x86.UC_X86_REG_EAX), 1)
            self.assertEqual(self.run_to(0x148A70, set()), END)
            name = self.mu.reg_read(x86.UC_X86_REG_EAX)
            return self.word(TYPE), self.word(self.armed) >= 2, self.word(MODE), name
        self.word(TYPE, 0); self.word(self.armed, 0); self.word(MODE, 0)
        drill = self.labels["rows"] + self.drill.NAME_OFFSET
        want = [(1, False, 1, names[1]), (2, False, 2, names[2]), (3, False, 1, names[3]), (1, True, 1, drill), (0, False, 0, names[0])]
        self.assertEqual([press(0x148860) for _ in range(5)], want)
        self.assertEqual([press(0x148890) for _ in range(5)], want[3::-1] + want[4:])

    def test_install_remove_and_beside_the_neighbours(self):
        from mod_editor.core import (nfl2k5_franchise_practice as desk, nfl2k5_practice_club_lock as lock,
                                     nfl2k5_practice_places as places)
        drill = self.drill
        self.assertEqual((drill.status(self.retail), drill.status(self.applied)), ("retail", "applied"))
        self.assertEqual(drill.apply(self.applied)[0], self.applied)
        back = drill.revert(self.applied)[0]
        self.assertEqual((drill.status(back), drill.apply(back)[0] == self.applied), ("retail", True))
        full = drill.apply(lock.apply(places.apply(desk.apply(self.base)[0])[0])[0])[0]
        self.assertEqual([m.status(full) for m in (desk, places, lock, drill)], ["applied"] * 4)

    def test_its_own_words_stand_away_from_all_code(self):
        """Up to 12/23 they stood behind the code, on a page shared with the code of other changes: a write there makes the
        emulator translate the page anew and can spoil a calculation that is running (test_b81_no_code_page_writes)."""
        from mod_editor.core import (nfl2k5_franchise_practice as desk, nfl2k5_practice_club_lock as lock,
                                     nfl2k5_practice_places as places, nfl2k5_xbe_space as space)
        from tests.mod_editor.test_b81_no_code_page_writes import scan_code_region, scan_xbe
        drill = self.drill
        full = drill.apply(lock.apply(places.apply(desk.apply(self.base)[0])[0])[0])[0]
        self.assertEqual({owner: hits for owner, hits in scan_xbe(full).items() if "practice" in owner or "drill" in owner}, {})
        rows = {r["owner"]: r for r in space.layout(full)["allocations"]}
        state = rows[drill.STATE_OWNER]
        self.assertEqual((state["kind"], state["size"]), ("data", drill.STATE_SIZE))
        self.assertGreaterEqual(drill.STATE_SIZE, 8 + 4 * drill.BORROWED)
        # the check itself: with the words behind the code, as they were, it finds the writes
        va = 0x1564000
        old, _labels = drill.code_for(va, va + drill.CODE_SIZE)
        self.assertGreater(len(scan_code_region(old[:drill.DATA], va)), 10)
        self.assertEqual(scan_code_region(drill.code_for(va, va + 0x1000)[0][:drill.DATA], va), [])

    def test_a_disc_with_the_words_behind_the_code_is_refused(self):
        from mod_editor.core import nfl2k5_xbe_space as space
        old = space.extend_scaleout(self.base, ((self.drill.OWNER, "code", 0x6D0, 16),))[0]
        self.assertEqual((self.drill.status(old), self.drill.can_install(old)), ("foreign", False))
        with self.assertRaisesRegex(ValueError, "start from your original disc"):
            self.drill.apply(old)


if __name__ == "__main__":
    unittest.main()
