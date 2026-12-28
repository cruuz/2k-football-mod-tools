"""The ESPN card (beta 81): every penalty and coin toss wording, written by the patched program and measured in the game's font.

The five functions run instruction by instruction with the game's own text helpers; only the pop-up manager is stubbed.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import struct
import sys
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[2]
for _extra in (ROOT, ROOT / "tools", ROOT / "tests", Path(__file__).resolve().parent):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from mod_editor.core import nfl2k5_espn_cards as cards, nfl2k5_espn_panels as panels  # noqa: E402
from test_nfl2k5_defensive_try import Machine, XBE, uc  # noqa: E402

try:
    from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDI, UC_X86_REG_EDX,
                                   UC_X86_REG_ESI, UC_X86_REG_ESP)
except ImportError:
    pass

GAME = Path(os.environ.get("NFL2K5_GAME_DIR", str(ROOT / "extracted" / "ESPN NFL 2K5 (USA)")))
HOME, AWAY = 0xE5FC20, 0xE5FC60


class GeometryTests(unittest.TestCase):
    def test_a_strip_command_is_read_back_as_written(self) -> None:
        from nfl_scne_gltf import decode_batches
        words = cards.command([4, 5, 6, 7, 9])
        self.assertEqual(decode_batches(words, 0, len(words) // 4), [(6, [4, 5, 6, 7, 9, 9])])


@unittest.skipUnless(uc is not None and XBE.is_file(), "Unicorn or the private USA retail default.xbe is absent")
class ProgramTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.retail = XBE.read_bytes()
        patched = bytearray(cls.retail)
        cls.spots = {}
        image = Machine(cls.retail).image
        for name, (va, digest, new) in cards.program().items():
            section = next(s for s in image.sections if s.start <= va < s.end)
            at = section.raw + va - section.start
            assert panels.sha(cls.retail[at:at + len(new)]) == digest, name
            patched[at:at + len(new)] = new
        cls.patched = bytes(patched)

    def machine(self, program=None):
        machine = Machine(program or self.patched)
        machine.shown = []
        machine.stub(cards.CLOSE)
        machine.stub(cards.SHOW, action=lambda m: m.shown.append(m.reg(UC_X86_REG_ECX)))
        machine.stub(0x117BF0, 0)
        machine.at = 0x3030000
        for side, team, words in ((HOME, 0x3036000, ("Commanders", "Washington", "WAS")), (AWAY, 0x3036200, ("Buccaneers", "Tampa Bay", "TB"))):
            machine.set(side + 0x1C, team)
            for offset, text in zip((0x104, 0x138, 0x13C), words):
                machine.set(team + offset, self.put(machine, text))
        machine.set(HOME, AWAY)
        machine.set(AWAY, HOME)
        return machine

    @staticmethod
    def put(machine, text):
        at = machine.at
        machine.u.mem_write(at, (text + "\0").encode("utf-16-le"))
        machine.at += 2 * len(text) + 4
        return at

    @staticmethod
    def text(machine, at):
        return bytes(machine.u.mem_read(at, 256)).decode("utf-16-le", "ignore").split("\0")[0]

    def ask(self, machine, show, name):
        """A text the way the scene asks for it, through the pop-ups' own table of text sources."""
        entry, out = machine.get(cards.POPUPS + cards.POPUP_BYTES * 14 + 0x30), 0x3037000
        while machine.get(entry) != (cards.own(name) if isinstance(name, str) else name):
            self.assertTrue(machine.get(entry + 4), name)
            entry += 12
        machine.u.mem_write(out, b"\xff" * 256)
        kept = {UC_X86_REG_EBX: 1, UC_X86_REG_ESI: 2, UC_X86_REG_EDI: 3, UC_X86_REG_EBP: 0x3018000}
        machine.run(machine.get(entry + 4), (out, 0x80), {**kept, UC_X86_REG_ECX: show, UC_X86_REG_EDX: machine.get(entry + 8)})
        self.assertEqual([machine.reg(r) for r in (*kept, UC_X86_REG_ESP)], [1, 2, 3, 0x3018000, Machine.STACK + 12], name)
        return self.text(machine, out)

    def card(self, machine, show):
        self.assertEqual(machine.shown, [show])
        kind = "asks " if machine.get(show + 0x228) == 2 else ""
        self.assertEqual([self.ask(machine, show, name) for name in ("title", "line", "second") if kind] or [""] * 3, [""] * 3)
        self.assertEqual([self.ask(machine, show, name) for name in ("asks title", "asks line") if not kind] or [""] * 2, [""] * 2)
        return (self.ask(machine, show, kind + "title"), self.ask(machine, show, kind + "line"),
                *([] if kind else [self.ask(machine, show, "second").rstrip()]))                   # "%s %s " of the game

    def record(self, machine, side, foul, number=None, officials=0):
        at = 0x3027000
        machine.set(at + 4, self.put(machine, foul))
        machine.set(at + 0x1C, officials)
        machine.set(at + 0x48, side)
        machine.set(at + 0x44, 0)
        if number is not None:
            machine.set(at + 0x44, 0x3027200)
            machine.set(0x3027200 + 0x3C, 0x3027300)
            machine.set(0x3027300 + 0x20, number << 3 | 5)
        return at

    def play(self, machine, down="1st", score=0):
        """The play after the penalty; its two texts come from the game's helpers, stubbed here to what they answer."""
        at = 0x3028000
        machine.set(at + 0x74, score)
        helper = machine.at
        machine.stub(0x117C50, self.put(machine, down))
        self.assertGreater(machine.at, helper)
        machine.stub(0x117F30, self.put(machine, "Ball on TB 30"))
        return at

    def penalty(self, foul="Facemask", number=23, down="WAS 1st & 10", score=0, declined=0, officials=0):
        machine = self.machine()
        record, play = self.record(machine, AWAY, foul, number, officials), self.play(machine, down, score)
        machine.run(0x118310, (declined,), {UC_X86_REG_ECX: record, UC_X86_REG_EDX: play, UC_X86_REG_EBX: 1, UC_X86_REG_ESI: 2,
                                            UC_X86_REG_EDI: 3, UC_X86_REG_EBP: 0x3018000})
        self.assertEqual([machine.reg(r) for r in (UC_X86_REG_EBX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP)],
                         [1, 2, 3, 0x3018000, Machine.STACK + 8])
        show = cards.PENALTY
        self.assertEqual((machine.get(show + 0x40), machine.get(show + 0x10), machine.get(show + 0x14)), (1, 2, 0x3036200))
        self.assertEqual((machine.get(show + 0x48), machine.get(show + 0xF18), machine.get(show + 0x228)), (14, 1, 0))
        self.assertEqual((machine.get(show + 8), machine.get(show + 0xF14), machine.get(0xBA7FF4)), (0x40400000, 0x1180C0, 1))
        return self.card(machine, show)

    def test_every_kind_of_penalty(self) -> None:
        for case, line, small in (
                (dict(), "Facemask  #23", "WAS accepts, 1st & 10 at TB 30"),
                (dict(declined=1), "Facemask  #23", "WAS declines, 1st & 10 at TB 30"),
                (dict(foul="Delay of game", number=None, down="TB 3rd & Goal"), "Delay of game", "WAS accepts, 3rd & Goal at TB 30"),
                (dict(officials=1), "Facemask  #23", "Enforced by officials, 1st & 10 at TB 30"),
                (dict(score=1, down="WAS Touchdown"), "Facemask  #23", "WAS accepts, WAS Touchdown"),
                (dict(score=2, down="WAS Safety", officials=1), "Facemask  #23", "Enforced by officials, WAS Safety"),
                (dict(down=""), "Facemask  #23", "WAS accepts, Ball on TB 30"),
                (dict(number=7, foul="Too many men"), "Too many men  #7", "WAS accepts, 1st & 10 at TB 30"),
                (dict(number=100), "Facemask  #00", "WAS accepts, 1st & 10 at TB 30"),             # 00 is stored as 100
                (dict(number=0), "Facemask  #0", "WAS accepts, 1st & 10 at TB 30")):
            with self.subTest(**case):
                self.assertEqual(self.penalty(**case), ("Penalty", line, small))

    def test_the_yard_line_is_the_scorebars(self) -> None:
        """The line after a penalty said PHI 26 where the scorebar said PHI 27: two rules for rounding the same spot. Both
        are the game's own code here: the scorebar's yards (0xFBA40, ahead in the offense's direction) and the text's."""
        yard = 91.44
        for direction in (1.0, -1.0):
            for tenth in range(-489, 490, 7):
                spot = (tenth / 10 + .03) * yard          # from midfield, along the field
                machine = self.machine()
                machine.run(0xFBA40, struct.unpack("<2I", struct.pack("<2f", spot, direction)), {})
                ahead = machine.reg(UC_X86_REG_EAX)
                play = 0x3028000
                machine.set(play + 0x74, 0)
                machine.set(play + 0x14, HOME)
                for offset, value in ((0x48, spot), (0x58, spot + direction * 10 * yard)):
                    machine.set(play + offset, struct.unpack("<I", struct.pack("<f", value))[0])
                machine.run(0x117F30, (), {UC_X86_REG_ECX: play})
                text = self.text(machine, machine.reg(UC_X86_REG_EAX))
                self.assertEqual(text.split()[-1], str(min(ahead, 100 - ahead)), (direction, tenth, text, ahead))
                if ahead != 50:
                    self.assertIn("WAS" if ahead < 50 else "TB", text, (direction, tenth, ahead))

    def test_a_ball_inside_the_one_stands_at_the_one_on_the_card_too(self) -> None:
        """Half the distance from the 1: the card's text takes 1 for everything up to 1, so it never says "at TB 0". The
        scorebar's yards (0xFBA40) do reach 0 and 100 there; its spot has the same rule since b82 (runtime.c, spot)."""
        yard = 91.44
        for direction in (1.0, -1.0):
            for tenth in (*range(0, 21), *range(25, 976, 25), *range(980, 1001)):       # tenths of a yard, one goal line to the other
                # .03 off the tenth, as above: both rules round at a full tenth, where the float's last bit would decide
                aside = .03 if 0 < tenth < 1000 else 0
                spot = (tenth / 10 + aside - 50) * yard * direction
                machine = self.machine()
                machine.run(0xFBA40, struct.unpack("<2I", struct.pack("<2f", spot, direction)), {})
                ahead = machine.reg(UC_X86_REG_EAX)
                play = 0x3028000
                machine.set(play + 0x74, 0)
                machine.set(play + 0x14, HOME)
                for offset, value in ((0x48, spot), (0x58, spot + direction * 10 * yard)):
                    machine.set(play + offset, struct.unpack("<I", struct.pack("<f", value))[0])
                machine.run(0x117F30, (), {UC_X86_REG_ECX: play})
                text = self.text(machine, machine.reg(UC_X86_REG_EAX))
                self.assertEqual(text.split()[-1], str(max(1, min(ahead, 100 - ahead))), (direction, tenth, text, ahead))
                if tenth in (0, 5, 995, 1000):
                    self.assertEqual(text.split()[-1], "1", (direction, tenth, text))
                if 0 < tenth < 1000 and ahead != 50:
                    self.assertIn("WAS" if ahead < 50 else "TB", text, (direction, tenth, ahead))

    def test_both_teams_at_fault(self) -> None:
        machine = self.machine()
        first = self.record(machine, HOME, "Holding", 71)
        second = 0x3027800
        machine.set(second + 4, self.put(machine, "Facemask"))
        machine.set(second + 0x48, AWAY)
        machine.stub(0x61C50, 0x3036000)
        machine.run(0x1185F0, (0,), {UC_X86_REG_ECX: first, UC_X86_REG_EDX: second, UC_X86_REG_EBX: 1, UC_X86_REG_ESI: 2,
                                     UC_X86_REG_EDI: 3})
        self.assertEqual([machine.reg(r) for r in (UC_X86_REG_EBX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_ESP)],
                         [1, 2, 3, Machine.STACK + 8])
        self.assertEqual(self.card(machine, cards.PENALTY), ("Penalty", "WAS Holding", "TB Facemask, offsetting"))

    def test_the_question_shows_the_card_and_keeps_its_two_rows(self) -> None:
        for number, line in ((23, "Facemask  #23"), (100, "Facemask  #00"), (0, "Facemask  #0"), (None, "Facemask")):
            machine = self.machine()
            record, play = self.record(machine, AWAY, "Facemask", number), self.play(machine, "WAS 1st & 10")
            machine.stub(0x18BA80, 0)
            machine.run(0x1180D0, (play,), {UC_X86_REG_ECX: record, UC_X86_REG_EDX: play})
            self.assertEqual(machine.reg(UC_X86_REG_ESP), Machine.STACK + 8)
            show = cards.PENALTY
            self.assertEqual((machine.get(show + 8), machine.get(show + 0xF18), machine.get(show + 0x228), machine.get(show + 0x230)),
                             (0x7F7FFFFF, 1, 2, 2))
            self.assertEqual(self.card(machine, show), ("Penalty", line))
            for chosen in (0, 1):
                machine.set(show + 0x22C, chosen)
                for row, words in enumerate(("Accept   WAS 1st & 10   Ball on TB 30", "Decline   WAS 1st & 10   Ball on TB 30")):
                    self.assertEqual([self.ask(machine, show, f"answer {row}{more}") for more in ("", " chosen")],
                                     ["", words] if row == chosen else [words, ""])

    def test_the_coin_toss(self) -> None:
        for second in ("Commanders will receive.", None):
            machine = self.machine()
            machine.stub(0x77460, 0x3027000)
            machine.set(0x3027010, self.put(machine, "Raymond James Stadium"))
            args = (0x3036000, self.put(machine, "Coin Toss"), self.put(machine, "It is tails."), 0x25E360)
            machine.run(0x25DFE0, args, {UC_X86_REG_EDI: self.put(machine, second) if second else 0, UC_X86_REG_ESI: 2})
            self.assertEqual((machine.reg(UC_X86_REG_ESP), machine.reg(UC_X86_REG_ESI)), (Machine.STACK + 20, 2))
            show = cards.TOSS
            self.assertEqual((machine.get(show + 8), machine.get(show + 0xF14), machine.get(show + 0xF18), machine.get(show + 0x14)),
                             (0x40A00000, 0x25E360, 2, 0x3036000))
            self.assertEqual(self.card(machine, show), ("Coin Toss", "It is tails.", second or "Raymond James Stadium"))
        machine = self.machine()
        machine.stub(0x12D610, pop=4)
        rows = [value for text in ("Heads", "Tails") for value in (self.put(machine, text), 0)]
        machine.run(0x25E0C0, (0x3036000, self.put(machine, "Coin Toss"), self.put(machine, "Commanders call it."), *rows, 0),
                    {UC_X86_REG_EDI: 1, UC_X86_REG_ESI: 2})
        self.assertEqual((machine.reg(UC_X86_REG_ESP), machine.reg(UC_X86_REG_ESI)), (Machine.STACK + 0x24, 2))
        self.assertEqual(self.card(machine, cards.TOSS), ("Coin Toss", "Commanders call it."))
        self.assertEqual([self.ask(machine, cards.TOSS, name) for name in ("answer 0", "answer 0 chosen", "answer 1")], ["", "Heads", "Tails"])
        self.assertEqual(machine.get(cards.TOSS + 0x230), 2)

    def test_the_board_names_every_end_of_a_period(self) -> None:
        for state, quarter, clock, words in ((0, 1, 0, "End of 1st Qtr"), (0, 2, 0, "HALFTIME"), (0, 3, 0, "End of 3rd Qtr"),
                                             (0, 4, 0, "End of 4th Qtr"), (0, 5, 0, "Overtime"), (0, 6, 0, "Overtime"),
                                             (10, 4, 0, "FINAL"), (0x19, 5, 0, "FINAL"),
                                             # the board is still up when the next period's number and clock are set
                                             (0, 2, 420, "End of 1st Qtr"), (0, 3, 420, "HALFTIME"), (0, 4, 300, "End of 3rd Qtr"),
                                             (0, 5, 600, "End of 4th Qtr"), (0, 6, 600, "Overtime"), (0, 1, 900, "End of 1st Qtr"),
                                             (0, 2, .3, "HALFTIME"), (0, 3, .3, "End of 3rd Qtr")):
            machine, out = self.machine(), 0x3037000
            machine.set(0xE602B8, state)
            machine.set(0xE602C4, quarter)
            machine.set(0xE6028C, 0x3027000)
            machine.float(0x3027010, clock)
            entry = 0x50D268 + 12 * cards.CLOCK_ROW
            self.assertEqual(machine.get(entry), cards.CLOCK)
            machine.run(machine.get(entry + 4), (out, 0x40), {UC_X86_REG_ECX: 0xBA7048, UC_X86_REG_EDX: 0})
            self.assertEqual((self.text(machine, out).upper(), machine.reg(UC_X86_REG_ESP)), (words.upper(), Machine.STACK + 12))

    def test_the_halftime_table_marks_the_leader_of_each_row(self) -> None:
        rows = (("Passing Yards", "184", "121", 1), ("Rushing Yards", "-3", "0", 2), ("Total Yards", "88", "88", 0),
                ("Time of Possession", "9:59", "20:01", 2), ("Turnovers", "0", "1", 1))
        machine = self.machine()
        show, out = 0xB73C44, 0x3037000
        for offset, value in ((0x48, 27), (0x228, 1), (0x22C, 3), (0x230, 5)):
            machine.set(show + offset, value)
        for row, words in enumerate(rows):
            for column in range(3):
                at = show + 0x234 + cards.CELL_BYTES * (3 * row + column)
                machine.set(at, 0)
                machine.u.mem_write(at + 8, (words[column] + "\0").encode("utf-16-le"))
        table = {machine.get(0x50D268 + 12 * i): (machine.get(0x50D268 + 12 * i + 4), machine.get(0x50D268 + 12 * i + 8)) for i in range(83)}
        kept = {UC_X86_REG_EBX: 1, UC_X86_REG_ESI: 2, UC_X86_REG_EDI: 3}

        def ask(row, column):
            machine.u.mem_write(out, bytes(256))
            function, argument = table[cards.cell(row, column)]
            machine.run(function, (out, 0x40), {**kept, UC_X86_REG_ECX: show, UC_X86_REG_EDX: argument})
            self.assertEqual([machine.reg(r) for r in (*kept, UC_X86_REG_ESP)], [1, 2, 3, Machine.STACK + 12])
            return self.text(machine, out)

        entry = 0x50D650 + 12 * cards.FIELD_ROW
        word = self.text(machine, machine.get(entry))
        for row, words in enumerate(rows):
            self.assertEqual([ask(row, column) for column in range(3)], list(words[:3]))
            self.assertEqual([ask(row, column) for column in (4, 5)], [words[c] if words[3] == c else "" for c in (1, 2)])
            for column in (1, 2):                                          # the white field, hidden (bit 0) where nobody leads
                name = f"?best{row}{column}"
                self.assertTrue(name[1:].startswith(word))
                machine.set(0x3027000, self.put(machine, name))
                machine.set(0x3027008, 0x12344 | (words[3] == column))
                machine.run(machine.get(entry + 4), (0x3027000,), {**kept, UC_X86_REG_ECX: show, UC_X86_REG_EDX: 0})
                self.assertEqual((machine.reg(UC_X86_REG_EAX), machine.get(0x3027008)), (1, 0x12344 | (words[3] != column)))
                self.assertEqual([machine.reg(r) for r in (*kept, UC_X86_REG_ESP)], [1, 2, 3, Machine.STACK + 8])
        # any other pop-up keeps its own columns 4 and 5, also one with three columns
        machine.set(show + 0x48, 23)
        self.assertEqual([ask(row, column) for row in range(5) for column in (4, 5)], [""] * 10)

    def test_a_clubs_drives_stand_once_each(self) -> None:
        """Three drives are three columns, as the halftime table's: the fifth line showed the second drive's yards and the sixth the
        third one's time and plays.  Every place of the six lines now says what the original's function says, for 1 to 6 drives."""
        machine, show, out = self.machine(), 0xB73C44, 0x3037000
        table = {machine.get(0x50D268 + 12 * i): (machine.get(0x50D268 + 12 * i + 4), machine.get(0x50D268 + 12 * i + 8)) for i in range(83)}
        drives = (("5:39", "10", "79", "TOUCHDOWN"), ("0:00", "0", "0", "TIME EXPIRED"), ("1:08", "3", "-3", "PUNT"),
                  ("2:10", "6", "31", "FIELD GOAL"), ("0:41", "2", "8", "FUMBLE"), ("3:15", "7", "44", "INTERCEPTION"))
        machine.set(show + 0x48, 23)
        machine.set(show + 0x228, 1)
        machine.set(show + 0x230, 4)
        for count in range(1, 7):
            machine.set(show + 0x22C, count)
            machine.u.mem_write(show + 0x234, bytes(24 * cards.CELL_BYTES))
            for row in range(4):
                for drive in range(count):
                    machine.u.mem_write(show + 0x23C + cards.CELL_BYTES * (count * row + drive), (drives[drive][row] + "\0").encode("utf-16-le"))
            for drive in range(6):
                for row in range(4):
                    said = []
                    for function in (table[cards.cell(row, drive)][0], 0x1C0CD0):
                        machine.u.mem_write(out, bytes(256))
                        machine.run(function, (out, 0x40), {UC_X86_REG_ECX: show, UC_X86_REG_EDX: table[cards.cell(row, drive)][1]})
                        said.append(self.text(machine, out))
                    self.assertEqual(said, [drives[drive][row] if drive < count else ""] * 2, (count, drive, row))

    def test_one_play_for_one_yard(self) -> None:
        """A drive of one play stood in the strip as "1 PLAYS", "1 YARDS".  The large columns and the line of numbers say one the same way,
        and no word loses a letter it needs."""
        machine, words = self.machine(), (("Plays", "Play"), ("Yards", "Yard"), ("Yds", "Yd"), ("TDs", "TD"), ("Runs", "Run"), ("Tackles", "Tackle"),
                                          ("Times", "Time"), ("Receptions", "Reception"), ("INT", "INT"), ("Avg", "Avg"), ("Pass", "Pass"),
                                          ("For Loss", "For Loss"), ("Catches", "Catches"), ("Penalties", "Penalties"), ("Total", "Total"))

        def table(stats, kind):
            show = self.table(machine, stats, kind)
            for index, (_word, number) in enumerate(stats):                                       # the game writes a number into its cell
                machine.set(show + 0x234 + cards.CELL_BYTES * (2 * index + 1), 0)
                machine.u.mem_write(show + 0x23C + cards.CELL_BYTES * (2 * index + 1), (number + "\0").encode("utf-16-le"))
            return show
        for many, one in words:
            for number in ("1", "0", "2", "11", "-1", "1.5", "1:04"):
                with self.subTest(word=many, number=number):
                    want = one if number == "1" else many
                    for kind in (1, 3):
                        show = table(((many, number), ("Rec", "7"), (many, number)), kind)
                        self.assertEqual([self.ask(machine, show, f"{what} {column}") for column in (0, 2) for what in ("unit", "value")], [want, number] * 2)
                    show = table(((many, number), ("Rec", "7"), ("Yds", "1"), (many, number)), 1)
                    self.assertEqual(self.ask(machine, show, "numbers 1"), f"{number} {want}   7 Rec   1 Yd   {number} {want}")

    def test_yards_below_zero_keep_their_sign(self) -> None:
        """Every number of the game's list, a player's and a club's, read and written as a pop-up does it (0x25ED80, 0x25EE30, 0x25EED0),
        with -1, -12 and 0 in all their 16 bit fields.  The original printed 65,535 for one: 0x49, "Sack Yds"."""
        import re
        from unicorn import UcError
        PLAYER, STATS, FIELDS, OUT, ASK = 0x3030000, 0x3031000, 0x3032000, 0x3033000, 0x3034000
        SACK_YARDS = 0x49

        def ready(program):
            machine = self.machine(program)
            machine.set(0xB72A60, 0x3035000)
            machine.stub(0x3035000, STATS)                        # whose numbers: the live game's
            machine.set(0xB72A50, PLAYER)
            machine.set(0xB72A58, FIELDS)                         # a club's lie in one record
            for at in range(0, 0x100, 8):                         # a player's in blocks: how many games, where
                machine.float(STATS + at + 4, 1.0)
                machine.set(STATS + at, FIELDS)
            return machine

        def say(machine, value, reader, number):
            machine.u.mem_write(FIELDS, struct.pack("<h", value) * 0x200)
            machine.u.mem_write(OUT, b"\0" * 64)
            code = b"\x6a\x00\xe8" + struct.pack("<i", reader - ASK - 7) + bytes.fromhex("51d91c24b9") + struct.pack("<I", OUT)
            code += b"\xe8" + struct.pack("<i", 0x25EED0 - ASK - len(code) - 5) + b"\xc3"
            machine.u.mem_write(ASK, code)
            try:
                machine.run(ASK, (), {UC_X86_REG_ECX: PLAYER, UC_X86_REG_EDX: number})
            except (UcError, AssertionError):
                return None                                       # it asks for more than a game's record
            return self.text(machine, OUT)

        retail, patched = ready(self.retail), ready(self.patched)
        for reader in (0xCB240, 0xCB2D0):
            with self.subTest(reader=hex(reader)):
                self.assertEqual([say(retail, value, reader, SACK_YARDS) for value in (-1, -12, 0, 8)], ["65,535", "65,524", "0", "8"])
                self.assertEqual([say(patched, value, reader, SACK_YARDS) for value in (-1, -12, 0, 8)], ["-1", "-12", "0", "8"])
                signed = 0
                for number in range(0xB7):
                    texts = {value: say(patched, value, reader, number) for value in (-1, -12, 0)}
                    for value, text in texts.items():
                        self.assertFalse(re.search(r"6[45],\d\d\d", text or ""), (hex(number), value, text))
                    if number != SACK_YARDS:
                        self.assertEqual(texts[-1], say(retail, -1, reader, number), hex(number))
                    signed += (texts[-1], texts[-12], texts[0]) == ("-1", "-12", "0")
                self.assertEqual(signed, 21)                      # as many plain 16 bit numbers, yards of every kind, have each

    def test_the_days_best_leaves_out_what_nobody_did(self) -> None:
        """"Field Goals Today" stood at halftime with nobody below it: the original moves on only from a kind without numbers."""
        def title(program, scored):
            machine, player = self.machine(), 0x3027000
            if not program:
                machine.u.mem_write(0x25BE22, bytes.fromhex("b801000000"))
            # every number the game asks for is 1; field goals tried (0xC7) as ``scored`` says
            machine.u.mem_write(0xCB240, bytes.fromhex("81fac7000000 7405 d9e8 c20400 d905") + struct.pack("<I", player + 0x80) + bytes.fromhex("c20400"))
            machine.float(player + 0x80, scored)
            for offset in (0x10, 0x14):
                machine.set(player + offset, self.put(machine, "Bass"))
            machine.u.mem_write(player + 0x34, b"\1")
            machine.stub(0x61B80, player)
            machine.stub(0x61B90, 0)
            machine.stub(0x61C50, AWAY)
            machine.stub(0x4A410, pop=8)
            machine.stub(0x25BB60, pop=4)
            machine.stub(0x25BCA0, pop=4)
            machine.set(0xAC69C0, 5)
            machine.run(0x25BE30, (), {UC_X86_REG_EBX: 1, UC_X86_REG_ESI: 2, UC_X86_REG_EDI: 3})
            self.assertEqual([machine.reg(r) for r in (UC_X86_REG_EBX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_ESP)], [1, 2, 3, Machine.STACK + 4])
            return self.text(machine, machine.get(0xAC6CCC)), machine.get(0xAC69C0)

        self.assertEqual(title(False, 0.0), ("Field Goals Today", 6))                 # the original's gap
        self.assertEqual(title(True, 0.0), ("Kick Returns Today", 0))
        self.assertEqual(title(True, 1.0), ("Field Goals Today", 6))

    def test_the_standings_count_the_games_already_over_this_week(self) -> None:
        """Seattle stood 1-0 on the card and 2-0 in the ticker and in the playoff race: the original stopped at the week before."""
        clubs, weeks, schedule, scores = 0x3021000, 0xE576B4, 0xE57C40, 0xE587F3

        def table(program, week, games, season=17):
            """games: week -> [(first club, second club, its points, the other's, over)]; five clubs, the last one of another division"""
            machine = self.machine(program)
            code = lambda at, text: machine.u.mem_write(at, bytes.fromhex(text))
            code(0xC4C50, "69c100020000 05" + struct.pack("<I", clubs).hex() + "c3")                     # club number -> its record
            code(0xC42C0, "8b4120 c3")
            machine.stub(0xC6430, 5)
            machine.stub(0x2A7C00, 0)
            machine.stub(0x8A2E0)
            for club, name in enumerate(("Seattle", "Los Angeles", "San Francisco", "Arizona", "Miami")):
                machine.set(clubs + 0x200 * club + 0x20, club // 4)
                machine.set(clubs + 0x200 * club + 0x138, self.put(machine, name))
            machine.set(weeks, week)
            machine.u.mem_write(schedule, bytes((7, 0, 0, 0, 0, 0, 0, 0)) * 17 * 22)                     # 7: no game stands here
            machine.u.mem_write(0x5151C4, bytes([season]))
            for number, played in games.items():
                for row, (one, other, points, against, over) in enumerate(played):
                    machine.u.mem_write(schedule + 8 * (17 * number + row), bytes((3 if over else 1, one, other)))
                    machine.u.mem_write(scores + 10 * (17 * number + row), bytes((points, 0, 0, 0, 0, against)))
            show = 0x3023000
            machine.set(show + 0x14, clubs)
            machine.run(0x260200, (), {UC_X86_REG_EAX: show, UC_X86_REG_EBX: 1, UC_X86_REG_ESI: 2, UC_X86_REG_EDI: 3})
            self.assertEqual([machine.reg(r) for r in (UC_X86_REG_EBX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_ESP)], [1, 2, 3, Machine.STACK + 4])
            def cell(column, row):
                machine.run(0x1C0CD0, (0x3037000, 0x40), {UC_X86_REG_ECX: show, UC_X86_REG_EDX: column | row << 16})
                return self.text(machine, 0x3037000)
            return {cell(0, row): (cell(1, row), cell(2, row)) for row in range(4)}

        second = {0: [(0, 4, 20, 10, True), (2, 1, 12, 15, True)], 1: [(3, 0, 7, 30, True), (4, 2, 0, 0, False)]}
        self.assertEqual(table(self.retail, 1, second), {"Seattle": ("1-0", "0-0"), "Los Angeles": ("1-0", "1-0"), "San Francisco": ("0-1", "0-1"), "Arizona": ("0-0", "0-0")})
        self.assertEqual(table(None, 1, second), {"Seattle": ("2-0", "1-0"), "Los Angeles": ("1-0", "1-0"), "San Francisco": ("0-1", "0-1"), "Arizona": ("0-1", "0-1")})
        # the very first week: a game that is over counts, the one that is played now does not
        first = {0: [(0, 4, 20, 10, True), (2, 1, 0, 0, False)]}
        self.assertEqual(table(self.retail, 0, first)["Seattle"], ("0-0", "0-0"))
        self.assertEqual(table(None, 0, first), {"Seattle": ("1-0", "0-0"), "Los Angeles": ("0-0", "0-0"), "San Francisco": ("0-0", "0-0"), "Arizona": ("0-0", "0-0")})
        self.assertEqual(table(None, 0, {})["Seattle"], ("0-0", "0-0"))
        # a tie, this week and the week before; within the division it stands in both columns
        tied = {0: [(0, 1, 3, 3, True)], 1: [(4, 2, 17, 17, True), (0, 3, 9, 6, True)]}
        self.assertEqual(table(self.retail, 1, tied), {"Seattle": ("0-0-1", "0-0-1"), "Los Angeles": ("0-0-1", "0-0-1"), "San Francisco": ("0-0", "0-0"), "Arizona": ("0-0", "0-0")})
        self.assertEqual(table(None, 1, tied), {"Seattle": ("1-0-1", "1-0-1"), "Los Angeles": ("0-0-1", "0-0-1"), "San Francisco": ("0-0-1", "0-0"), "Arizona": ("0-1", "0-1")})
        # January: the original counts the playoff games of the rounds before; a record stops with the season, 17 weeks or 18
        for season in (17, 18):
            late = {season - 1: [(0, 1, 20, 10, True)], season: [(0, 2, 30, 0, True)], season + 1: [(0, 3, 24, 7, True)]}
            for week in (season, season + 1, season + 2):
                self.assertEqual(table(None, week, late, season), {"Seattle": ("1-0", "1-0"), "Los Angeles": ("0-1", "0-1"), "San Francisco": ("0-0", "0-0"), "Arizona": ("0-0", "0-0")})
            self.assertEqual(table(self.retail, season + 2, late, season)["Seattle"], ("3-0", "3-0"))
        # the game a person plays right now stands in the table without the mark "over", whatever its score: it does not count
        for score in ((0, 0), (21, 3), (3, 21)):
            self.assertEqual(table(None, 1, {1: [(0, 2, *score, False)]}), dict.fromkeys(("Seattle", "Los Angeles", "San Francisco", "Arizona"), ("0-0", "0-0")))

    def seven(self):
        """The program with the pop-ups and the seven rows of the 14-team playoffs."""
        made = bytearray(self.patched)
        for name, (va, old, new) in cards.RACE_SEVEN.items():
            at = self.raw(va)
            self.assertEqual((self.retail[at:at + len(old)], self.patched[at:at + len(old)], len(new)), (old, old, len(old)), name)     # six rows: the original's bytes
            made[at:at + len(new)] = new
        return bytes(made)

    def test_the_playoff_race_lists_the_seven_of_the_seeding(self) -> None:
        """The seeding is the game's own (0x2A7D60); on saved seasons run/racecmp.py holds the card against it and the Playoff Picture."""
        clubs, last, show = 0x3021000, 0xE57924, 0x3023000
        names = ("Baltimore", "Los Angeles", "Tennessee", "Miami", "Cleveland", "Cincinnati", "Kansas City")
        records = ((9, 1, 0), (8, 2, 0), (7, 2, 1), (5, 5, 0), (8, 1, 1), (7, 3, 0), (10, 0, 0))
        for conference in (0, 1):
            machine = self.machine(self.seven())
            for row, name in enumerate(names):
                machine.set(clubs + 0x200 * row + 0x138, self.put(machine, name))
                machine.u.mem_write(clubs + 0x200 * row + 0x20, bytes(records[row]))
            machine.stub(0xC4250, conference)
            for where, offset in ((0xC7720, 0x20), (0xC7750, 0x21), (0xC7780, 0x22)):
                machine.u.mem_write(where, bytes((0x0F, 0xB6, 0x41, offset, 0xC3)))                       # movzx eax, byte [ecx + offset]; ret
            asked = []

            def seeding(m):
                asked.append(m.reg(UC_X86_REG_ECX))
                for row in range(6):
                    m.set(m.reg(UC_X86_REG_EDX) + 4 * row, clubs + 0x200 * row)
                m.set(last, clubs + 0x200 * 6)
            machine.stub(0x2A7D60, 0, action=seeding)
            machine.set(last, 0x1234)
            machine.u.mem_write(show, b"\xEE" * 0xF20)
            machine.set(show + 0x40, 1)
            machine.set(show + 0x14, clubs)
            machine.run(0x25FEC0, (show,), {UC_X86_REG_EBX: 1, UC_X86_REG_ESI: 2, UC_X86_REG_EDI: 3, UC_X86_REG_EBP: 0x3018000})
            self.assertEqual([machine.reg(r) for r in (UC_X86_REG_EBX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP)], [1, 2, 3, 0x3018000, Machine.STACK + 8])
            self.assertEqual((asked, machine.get(last)), ([conference], 0x1234))                            # the seeding's own word is as before
            self.assertEqual((machine.get(show + 0x40), [machine.get(show + 0x14 + 8 * row) for row in range(6)]), (6, [clubs + 0x200 * row for row in range(6)]))
            self.assertEqual((machine.get(show + 0x228), machine.get(show + 0x22C), machine.get(show + 0x230)), (1, 7, 2))
            code = lambda column, row: cards.cell(column, row) if row < 6 else cards.SEVENTH[column]
            said = [tuple(self.shared(machine, show, code(column, row)) for column in (0, 1)) for row in range(7)]
            self.assertEqual(said, [(name, "-".join(map(str, record[:3 if record[2] else 2]))) for name, record in zip(names, records)])

    def shared(self, machine, show, code):
        """A text through the list of sources that most kinds of pop-up share."""
        entry = next(at for at in range(0x50D268, 0x50D650, 12) if machine.get(at) == code)
        machine.u.mem_write(0x3037000, b"\xff" * 256)
        machine.run(machine.get(entry + 4), (0x3037000, 0x40), {UC_X86_REG_ECX: show, UC_X86_REG_EDX: machine.get(entry + 8)})
        return self.text(machine, 0x3037000)

    def test_a_player_is_named_with_position_and_number(self) -> None:
        machine = self.machine()
        overlay, player = 0x3037400, 0x3027300
        machine.u.mem_write(overlay, bytes(0x100))
        for at, value in ((overlay + 0x40, 1), (overlay + 0x10, 1), (overlay + 0x14, player), (player + 0x20, 17 << 3 | 5)):
            machine.set(at, value)
        for source, position in ((0xD920E0DF, 0), (0xD920E0DF, 4)):
            machine.u.mem_write(player + 0x35, bytes((position,)))
            row = next(i for i in range(83) if machine.get(0x50D268 + 12 * i) == source)
            out = 0x3037000
            machine.run(machine.get(0x50D268 + 12 * row + 4), (out, 0x40), {UC_X86_REG_ECX: overlay, UC_X86_REG_EDX: machine.get(0x50D268 + 12 * row + 8)})
            name = self.text(machine, machine.get(0x4F2688 + 4 * position))
            self.assertRegex(name, "^[A-Z]{1,3}$")
            self.assertEqual((self.text(machine, out), machine.reg(UC_X86_REG_ESP)), (f"{name}  #17", Machine.STACK + 12))
        # no player: nothing is written
        machine.set(overlay + 0x40, 0)
        self.put(machine, "")
        machine.u.mem_write(out, b"\0\0")
        machine.run(0x1C0A50, (out, 0x40), {UC_X86_REG_ECX: overlay, UC_X86_REG_EDX: 0})
        self.assertEqual((self.text(machine, out), machine.reg(UC_X86_REG_ESP)), ("", Machine.STACK + 12))

    # The game raises its pop-ups with a script (files 4 and 1194): 0x82 opens a card, 0x8D says its row, 0x87 its title, 0x8F, 0x90 and 0x91 a
    # number, 0x85 shows it.  Command n is function n - 1 of the table at 0xA8F7C8; here are the letters of its operands.
    SCRIPT = {0x83: "B", 0x84: "B", 0x86: "", 0x87: "H", 0x88: "H", 0x89: "H", 0x8A: "H", 0x8B: "H", 0x8C: "f", 0x8D: "B", 0x8E: "B", 0x8F: "HB",
              0x90: "HHBB", 0x91: "HBB", 0x92: "B", 0x93: "HHHBB", 0x94: "H"}

    @classmethod
    def raised(cls, rows):
        """(file, place, row, commands) of every card the script raises in one of these rows, and the main script's words."""
        import nfl2k5_playbook_position_recode as recode
        found = []
        with recode.OuterImage(GAME) as archive:
            for outer in (4, 1194):
                entry = archive.entries[outer]
                script = archive.read(entry.virtual_offset, entry.size)
                if outer == 4:
                    words = script[478428:].decode("utf-16-le", "ignore").split("\0")[8:]
                for start in range(len(script) - 64):
                    if script[start] != 0x82 or script[start + 1] not in cls.SCRIPT:
                        continue
                    at, commands = start + 1, []
                    while script[at] in cls.SCRIPT and at < len(script) - 16:
                        form = ">" + cls.SCRIPT[script[at]]
                        commands.append((script[at], *struct.unpack_from(form, script, at + 1)))
                        at += 1 + struct.calcsize(form)
                    row = [c[1] for c in commands if c[0] == 0x8D]
                    if script[at] == 0x85 and len(row) == 1 and row[0] in rows:
                        found.append((outer, start, row[0], commands))
        assert words[258] == "Drive Summary"
        return found, words

    def raise_card(self, machine, outer, commands, words, players):
        """The commands one after the other through the game's own functions; only the numbers themselves are made up: <7> is number 7."""
        show, stub, player = 0xB73C44, 0x3038000, 0x3036800
        machine.u.mem_write(show - 4, bytes(0xF20))
        machine.set(show, 1)
        machine.at = 0x3031000
        machine.set(show + 0x40, players or 1)
        for index in range(players or 1):
            entity = player + 0x100 * index if players else 0x3036200
            if players:
                machine.set(entity + 0x10, self.put(machine, "First"))
                machine.set(entity + 0x14, self.put(machine, ("Egbuka", "Hurst")[index]))
            machine.set(show + 0x10 + 8 * index, 1 if players else 2)
            machine.set(show + 0x14 + 8 * index, entity)
        machine.u.mem_write(stub + 0x100, struct.pack("<f", 7))
        for at in (0x25EE30, 0x25ED80):                                                           # a number of a club, of a player: fld, ret
            machine.u.mem_write(at, b"\xd9\x05" + struct.pack("<I", stub + 0x100) + b"\xc3")
        now = [0]

        def write(m, at):
            m.u.mem_write(at, f"<{now[0]}>\0".encode("utf-16-le"))

        def cell(m):
            m.set(m.reg(UC_X86_REG_ECX), 0)
            write(m, m.reg(UC_X86_REG_ECX) + 8)
        machine.stub(stub, 0, 0x14, cell)
        machine.stub(stub + 0x10, 0, 4, lambda m: write(m, m.reg(UC_X86_REG_ECX)))
        machine.stub(0x25F060, stub + 0x10)
        for command, *given in commands:
            if command in (0x83, 0x84, 0x8C, 0x8E, 0x93):                                          # seconds, whom it is about, a plural
                continue
            values, now[0] = list(given), given[0] if given else 0
            text = {0x87: 0, 0x88: 0, 0x89: 0, 0x8A: 0, 0x8B: 0, 0x94: 0, 0x90: 1}.get(command)
            if text is not None:
                values[text] = self.put(machine, words[values[text]] if outer == 4 else f"words {values[text]}")
            if command == 0x8F and given[0] != 10:                                                  # 10 is the player's name, the game's own
                machine.set(0xAE3AA8 + 32 * given[0] + 4, stub)
            values += [0, 0]
            machine.run(machine.get(0xA8F7C8 + 12 * (command - 1)), values[2:], {UC_X86_REG_ECX: values[0], UC_X86_REG_EDX: values[1]})
        return show

    def test_every_card_of_the_script_says_what_the_original_said(self) -> None:
        """Filled by the game's own script: names, order, units and words of the original program's table, none missing, none twice."""
        found, words = self.raised((1, 3, 6))
        self.assertEqual({row: sum(r == row for _o, _at, r, _c in found) for row in (1, 3, 6)}, {1: 295, 3: 30, 6: 20})
        out, many, machine, original = 0x3037000, 0, self.machine(), self.machine(self.retail)
        for outer, at, row, commands in found:
            with self.subTest(file=outer, at=at, row=row):
                players = {1: 1, 3: 0, 6: 2}[row]
                show = self.raise_card(original, outer, commands, words, players)

                def retail(function, argument=0):
                    original.u.mem_write(out, bytes(256))
                    original.run(function, (out, 0x40), {UC_X86_REG_ECX: show, UC_X86_REG_EDX: argument})
                    return self.text(original, out)
                title, label = retail(0x1C0AF0), retail(0x1C0A90)
                kind, wide, groups = (original.get(show + offset) for offset in (0x228, 0x22C, 0x230))
                table = [[retail(0x1C0CD0, group | column << 16) for column in range(wide)] for group in range(groups)] if kind == 1 else []
                if table and row != 1 and not table[0][0]:                                          # the column that names the players
                    self.assertEqual(table.pop(0)[1:], ["Egbuka", "Hurst"] if players else [""])
                self.assertTrue(all(all(group) for group in table))

                self.raise_card(machine, outer, commands, words, players)
                say = lambda name: self.ask(machine, show, name)
                if row == 6:
                    for who in (1, 2):
                        self.assertEqual(say(f"numbers {who}").split("   "), [f"{group[who]} {group[0]}" for group in table])
                    self.assertEqual(say("heading"), title)
                    self.assertLessEqual(len(table), 3)
                    continue
                if row == 1:                                                                       # one player: three places, or all in one line
                    places = [[say(f"{word} {c}") for word in ("unit", "value")] for c in range(3)]
                    if len(table) > 3:
                        many += 1
                        self.assertEqual((say("numbers 1").split("   "), places), ([f"{group[1]} {group[0]}" for group in table], [[""] * 2] * 3))
                        self.assertEqual(say("sentence"), "")
                    elif table:
                        self.assertEqual((say("sentence") + say("numbers 1"), places), ("", [group[:2] for group in table] + [[""] * 2] * (3 - len(table))))
                    continue
                self.assertIn(label, ("", "Season"))
                season = label and table and "Game" not in title
                want = "Buccaneers Drive" if title == "Drive Summary" else f"{label} {title}" if season else title
                self.assertEqual(say("heading"), want)
                places = [[say(f"{word} {c}") for word in ("unit", "value", "time")] for c in range(3)]
                if len(table) > 3:
                    self.assertEqual((say("numbers 1").split("   "), places), ([f"{group[1]} {group[0]}" for group in table], [[""] * 3] * 3))
                    self.assertEqual(say("sentence"), "")
                elif table:
                    shown = [["", "", group[1]] if group[0] == "Time" else [*group[:2], ""] for group in table]
                    self.assertEqual((say("sentence") + say("numbers 1"), places), ("", shown + [[""] * 3] * (3 - len(table))))
                else:
                    self.assertEqual((say("sentence"), places), (self.text(original, show + 0x230), [[""] * 3] * 3))
                    self.assertTrue(say("sentence"))
        self.assertEqual(many, 50, "a player's cards with four or five numbers")

    def test_two_players_side_by_side_say_what_the_original_said(self) -> None:
        """Row 25: the first line is the title, each player's line stands without the name that stands above it, and whole when it is another name."""
        found, words = self.raised((25,))
        self.assertEqual(len(found), 11)
        out, machine, original = 0xBE5228, self.machine(), self.machine(self.retail)
        va, _retail, new = panels.PROGRAM["chart_box"]
        machine.u.mem_write(va, new)
        sources = {}
        for at in range(0x50D268, 0x50D268 + 12 * 82, 12):
            sources[machine.get(at)] = machine.get(at + 4), machine.get(at + 8)

        def say(m, function, argument):
            m.u.mem_write(out, bytes(256))
            kept = {UC_X86_REG_EBX: 1, UC_X86_REG_ESI: 2, UC_X86_REG_EDI: 3, UC_X86_REG_EBP: 0x3018000}
            m.run(function, (out, 0x80), {**kept, UC_X86_REG_ECX: 0xB73C44, UC_X86_REG_EDX: argument})
            self.assertEqual([m.reg(r) for r in (*kept, UC_X86_REG_ESP)], [1, 2, 3, 0x3018000, Machine.STACK + 12])
            return self.text(m, out)
        for outer, at, _row, commands in found:
            with self.subTest(at=at):
                self.raise_card(original, outer, commands, words, 2)
                lines = [say(original, 0x1C0CD0, group | 1 << 16) for group in range(3)]
                self.raise_card(machine, outer, commands, words, 2)
                self.assertEqual(say(machine, *sources[cards.cell(0, 1)]), lines[0])
                self.assertTrue(lines[0])
                for who, name in enumerate(("Egbuka", "Hurst")):
                    self.assertTrue(lines[1 + who].startswith(name + ":  "), lines)
                    self.assertEqual(say(machine, *sources[cards.OWN_LINE[who]]), lines[1 + who][len(name) + 1:].lstrip(" "))
                    self.assertEqual(say(machine, *sources[cards.LAST_NAMES[who]]), name)
        first = machine.get(0xB73C44 + 0x14)
        for other in ("Egbuk", "Egbukas", "Smith", ""):                                             # not the name in the line: nothing is left out
            machine.set(first + 0x14, self.put(machine, other))
            self.assertEqual(say(machine, *sources[cards.OWN_LINE[0]]), lines[1], other)

    def test_big_player_cards_show_every_number_of_the_script(self) -> None:
        """Rows 12 and 22: never more than the four lines the drawings have, and each one filled."""
        found, words = self.raised((12, 22))
        self.assertEqual({row: sum(r == row for _o, _at, r, _c in found) for row in (12, 22)}, {12: 33, 22: 8})
        out, machine = 0xBE5228, self.machine()
        for outer, at, row, commands in found:
            with self.subTest(at=at, row=row):
                show = self.raise_card(machine, outer, commands, words, 1)

                def say(function, argument=0):
                    machine.u.mem_write(out, bytes(256))
                    machine.run(function, (out, 0x80), {UC_X86_REG_ECX: show, UC_X86_REG_EDX: argument})
                    return self.text(machine, out)
                self.assertEqual(machine.get(show + 0x230), 4)
                self.assertTrue(say(0x1C0AF0))
                for line in range(4):
                    self.assertTrue(say(0x1C0CD0, line | 1 << 16))
                    self.assertEqual(bool(say(0x1C0CD0, line)), row == 12)

    def table(self, machine, stats, kind=1):
        """A pop-up with a stat table as the game fills it: a group for every number, its heading and then a value for each player."""
        show = 0xB73C44
        machine.u.mem_write(show, bytes(0xF20))
        for offset, value in ((0x228, 1), (0x22C, len(stats[0])), (0x230, len(stats))):
            machine.set(show + offset, value)
        machine.set(show + 0x48, kind)
        for index, words in enumerate(words for stat in stats for words in stat):
            at = show + 0x234 + cards.CELL_BYTES * index
            if index % 2:                                                                         # a cell may point to its words
                machine.set(at, 1)
                machine.set(at + 8, self.put(machine, words))
            else:
                machine.u.mem_write(at + 8, (words + "\0").encode("utf-16-le"))
        return show

    def test_the_strip_composes_a_drive(self) -> None:
        machine = self.machine()
        show = self.table(machine, (("Plays", "4"), ("Yards", "60"), ("Time", "5:03")), 3)
        machine.u.mem_write(show + 0x4C, "Drive Summary\0".encode("utf-16-le"))
        for offset, value in ((0x40, 1), (0x10, 2), (0x14, 0x3036200)):
            machine.set(show + offset, value)
        ask = lambda *names: [self.ask(machine, show, name) for name in names]
        self.assertEqual(ask("heading", "club", "sentence"), ["Buccaneers Drive", "Tampa Bay Buccaneers", ""])
        self.assertEqual([ask(f"value {c}", f"unit {c}", f"time {c}") for c in range(3)], [["4", "Plays", ""], ["60", "Yards", ""], ["", "", "5:03"]])
        machine.u.mem_write(show + 0x4C, "Third Downs\0".encode("utf-16-le"))
        self.assertEqual(ask("heading"), ["Third Downs"])
        machine.set(show + 0x228, 3)
        machine.u.mem_write(show + 0x230, "Longest field goal this year is a 53-yarder.\0".encode("utf-16-le"))
        self.assertEqual(ask("sentence", "value 0", "unit 2", "numbers 1"), ["Longest field goal this year is a 53-yarder.", "", "", ""])
        machine.u.mem_write(show + 0x230, ("x" * 300 + "\0").encode("utf-16-le"))                 # never beyond the buffer
        self.assertLess(len(ask("sentence")[0]), 0x80)

    def test_layers_belong_to_their_state(self) -> None:
        machine = self.machine()
        entry = 0x50D650 + 12 * cards.FIELD_ROW
        machine.u.mem_write(0x3034000, bytes(0xF20))
        for variant, question, state in ((1, 0, "penalty"), (2, 0, "toss"), (1, 2, "asks"), (2, 2, "asks")):
            for chosen in (0, 1):
                for offset, value in ((0x228, question), (0x22C, chosen), (0xF18, variant)):
                    machine.set(0x3034000 + offset, value)
                for names in (("penalty",), ("toss",), ("asks",)):
                    for answer in (9, 0, 1):
                        machine.set(0x3027000, self.put(machine, "c" + cards.state(names, answer)))
                        machine.set(0x3027008, 0x12345)
                        machine.run(machine.get(entry + 4), (0x3027000,), {UC_X86_REG_ECX: 0x3034000, UC_X86_REG_EDX: 0})
                        there = state in names and answer in (9, chosen)
                        self.assertEqual((machine.reg(UC_X86_REG_EAX), machine.get(0x3027008), machine.reg(UC_X86_REG_ESP)),
                                         (1, 0x12344 | (not there), Machine.STACK + 8), (state, names, answer, chosen))

    def test_a_long_line_gets_narrower_and_other_texts_lose_letters_as_before(self) -> None:
        for flags, narrow in ((0x40, True), (0, False)):
            machine = self.machine()
            machine.u.mem_write(0xAA2830, struct.pack("<16f", 2, 0, 0, 0, 0, 3, 0, 0, 0, 0, 1, 0, 7, 8, 9, 1))
            machine.u.mem_write(0xAA28F0, "words\0".encode("utf-16-le"))
            text = 0x3027000
            machine.set(text + 0x74, flags)
            machine.float(text + 0x58, 150.0)
            machine.stub(0x30A60, 5)
            hook = 0x15116B
            self.assertEqual(self.patched[self.raw(hook)], 0xE8)
            target = hook + 5 + struct.unpack_from("<i", self.patched, self.raw(hook) + 1)[0]
            machine.run(target, (0,) * 5 + (struct.unpack("<I", struct.pack("<f", 200.0))[0],) * 2, {UC_X86_REG_EBX: text, UC_X86_REG_ECX: 0xAA28F0})
            self.assertEqual((machine.reg(UC_X86_REG_EAX), machine.reg(UC_X86_REG_ESP)), (0 if narrow else 5, Machine.STACK + 4))
            self.assertEqual(struct.unpack("<16f", bytes(machine.u.mem_read(0xAA2830, 64))),
                             (1.5 if narrow else 2, 0, 0, 0, 0, 3, 0, 0, 0, 0, 1, 0, 7, 8, 9, 1))

    def test_a_club_wears_the_scorebars_colour(self) -> None:
        for where, colour in (("table", 0xCB1337), ("no such club", 0x322F2B), ("no table", 0x322F2B), ("no scorebar", 0x322F2B)):
            machine = self.machine()
            scene, size = 0x3040100, 0x200
            machine.u.mem_map(0x3040000, 0x10000)
            machine.set(0xA95528, 0 if where == "no scorebar" else scene)
            machine.set(scene - 0xA0, 0x35525053)
            machine.set(scene + 0x3F98, size)
            tail = scene + 16256 + size - 12
            machine.set(tail, 0 if where == "no table" else 0x35544E54)
            machine.set(tail + 4, 3)
            machine.set(tail + 8, 16512 + 0x40)
            for row, code in enumerate(("00", "29" if where == "no such club" else "27", "31")):
                at = scene + 16256 + 0x40 + 20 * row
                machine.u.mem_write(at, code.encode("utf-16-le"))
                machine.set(at + 16, 0xFFCB1337 if code == "27" else 0xFF123456)
            machine.set(0x3036200 + 0x10C, self.put(machine, "27"))
            machine.stub(0x68D70, 0xFF322F2B)
            show, material = 0x3034000, 0x3027000
            for offset, value in ((0x40, 1), (0x10, 2), (0x14, 0x3036200)):
                machine.set(show + offset, value)
            for offset in (0x14, 0x18):
                machine.set(material + offset, 0x7F999999)
            machine.run(0x1C0DE0, (material,), {UC_X86_REG_ECX: show, UC_X86_REG_EDX: 0, UC_X86_REG_ESI: 2, UC_X86_REG_EDI: 3})
            self.assertEqual([machine.reg(r) for r in (UC_X86_REG_EAX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_ESP)], [1, 2, 3, Machine.STACK + 8])
            self.assertEqual((machine.get(material + 0x14), machine.get(material + 0x18)), (0x7F000000 | colour,) * 2, where)

    def raw(self, va):
        section = next(s for s in Machine(self.retail).image.sections if s.start <= va < s.end)
        return section.raw + va - section.start


@unittest.skipUnless((GAME / "vc_53450030" / "0").is_file() and XBE.is_file(), "extracted retail packs absent; set NFL2K5_GAME_DIR")
class SceneTests(unittest.TestCase):
    """The finished scenes, read back from their bytes: shape, order, every wording in its room, nothing over the scorebar."""

    @classmethod
    def setUpClass(cls) -> None:
        import nfl2k5_playbook_position_recode as recode
        from nfl_txtr import parse_chunks
        from mod_editor.core import nfl2k5_b81_text_fit as fit, nfl2k5_scorebug_ingame as ingame
        cls.spans, cls.scenes = {}, {}
        with recode.OuterImage(GAME) as archive:
            entry = archive.entries[3]
            fonts = archive.read(entry.virtual_offset, entry.size)
            for name in ("coin toss", *panels.WHOLE):
                outer, at = panels._place(name)
                cls.spans[name] = archive.read(archive.entries[outer].virtual_offset + at, panels.PINS[name][0])
        for name, span in cls.spans.items():
            for wide in (True, False):
                cls.scenes[name, wide] = panels.compile_scene(name, span, cls.spans["coin toss"], wide)
        cls.scenes[panels.RACE, "seven"] = panels.compile_scene(panels.RACE, cls.spans[panels.RACE], cls.spans["coin toss"], True, True)
        cls.program = fit.apply(XBE.read_bytes())[0]
        cls.fit = fit
        chunk = parse_chunks(fonts, allow_trailing=True)[cards.FONT]
        _head, font, _rest = ingame.decode(fonts[chunk.offset:chunk.end_offset])
        at = struct.unpack_from("<I", font, 20)[0] + 19
        ranges, count = at + 7 + struct.unpack_from("<I", font, at + 8)[0], struct.unpack_from("<I", font, at + 4)[0]
        space, cls.advance = struct.unpack_from("<i", font, at + 12)[0], {}
        for index in range(count):
            first, last, link = struct.unpack_from("<HHI", font, ranges + 8 * index)
            for code in range(first, last + 1):
                cls.advance[chr(code)] = struct.unpack_from("<I", font, ranges + 8 * index + 3 + link + 96 * (code - first))[0]
        cls.advance[" "] = space
        teams = json.loads((ROOT / "data/nfl2k5_team_names_2026.json").read_text(encoding="utf-8"))["teams"]
        cls.clubs = {row[era]["nickname"] for row in teams for era in ("retail", "written") if row.get(era, {}).get("nickname")}
        cls.cities = {row[era]["city"] for row in teams for era in ("retail", "written") if row.get(era, {}).get("city")}

    def read(self, name, wide=True):
        """(rows of corners per layer, texts) in scene units."""
        data = memoryview(self.scenes[name, wide])[32:]
        scene = panels._scene(self.scenes[name, wide], panels._spec(name)["outer"]).scene
        shape, record = scene["shapes"][0], scene["shapes"][0]["record_offset"]
        limits = struct.unpack_from("<2f", data, record + 16)
        at = shape["vertex_streams"][0]["offset"]
        corners = [tuple(v / 32767 * limit for v, limit in zip(struct.unpack_from("<2h", data, at + 6 * i), limits))
                   for i in range(shape["vertex_count"])]
        from nfl_scne_gltf import decode_batches
        layers = []
        for row in scene["submeshes"]:
            used = {i for _mode, run in decode_batches(bytes(data), row["command_offset"], row["word_count"]) for i in run}
            layers.append((scene["materials"][row["material_index"]]["name"], [corners[i] for i in sorted(used)]))
        first, foot = 39 + struct.unpack_from("<I", data, 40)[0], struct.unpack_from("<f", data, shape["transform_offset"] + 112 + 68)[0]
        texts = {}
        for index in range(struct.unpack_from("<I", data, 36)[0]):
            raw = data[first + 144 * index:first + 144 * index + 144]
            scale_x, scale_y = struct.unpack_from("<f", raw, 0)[0], struct.unpack_from("<f", raw, 20)[0]
            x, y = struct.unpack_from("<2f", raw, 64)
            room, alpha = struct.unpack_from("<2f", raw, 88)
            font, flags, align = struct.unpack_from("<3I", raw, 112)
            texts[struct.unpack_from("<I", raw, 128)[0]] = dict(x=x, y=y + foot, scale=scale_x, height=20 * scale_y, room=room * scale_x,
                                                                alpha=alpha, font=font, flags=flags, align=align)
        return layers, texts

    def width(self, text, scale):
        return scale * sum(self.advance[c] for c in text.upper())

    @staticmethod
    def box(corners):
        return tuple(f(v) for f, v in ((min, [x for x, _y in corners]), (min, [y for _x, y in corners]),
                                       (max, [x for x, _y in corners]), (max, [y for _x, y in corners])))

    def test_every_scene_keeps_its_place_and_gets_its_pin(self) -> None:
        for (name, wide), scene in self.scenes.items():
            with self.subTest(name=name, wide=wide):
                size, retail, applied = panels.PINS[name]
                want = panels.PIN_SEVEN if wide == "seven" else applied if wide else panels.PINS_4_3.get(name, applied)
                wrapper = self.spans[name][:32]
                if "room" in panels._spec(name):                 # a scene that may use the empty rest of its slot: only the two sizes change
                    self.assertFalse(any(self.spans[name][struct.unpack_from("<I", wrapper, 4)[0] + 32:]))
                    wrapper = wrapper[:4] + struct.pack("<2I", size - 32, size - 32) + wrapper[12:]
                self.assertEqual((panels.sha(self.spans[name]), panels.sha(scene), len(scene), scene[:32]), (retail, want, size, wrapper))
                parsed = panels._scene(scene, panels._spec(name)["outer"]).scene
                self.assertTrue(all(row["all_vertex_references_in_bounds"] for row in parsed["submeshes"]))
                self.assertNotIn("spreadsheet_".encode("utf-16le"), scene)                         # the game draws no table of its own
                self.assertEqual((struct.unpack_from("<I", scene, 32 + 524)[0], len(parsed["materials"])), (1, len(parsed["submeshes"])))
        self.assertRaises(ValueError, panels.compile_scene, "player", self.spans["player"])

    def test_the_game_finds_every_layer_it_switches_or_colours(self) -> None:
        """It looks a layer up by its name without the first letter.  "yteam1arrow" was not found: all six clubs of the playoff
        race wore the mark of a clinched division in week 2."""
        machine = Machine(XBE.read_bytes())
        word = lambda at: bytes(machine.u.mem_read(at, 64)).decode("utf-16-le", "ignore").split("\0")[0]
        known, entry = set(), 0x50D650
        while machine.get(entry):
            known.add(word(machine.get(entry)))
            entry += 12
        self.assertTrue({"team1logo", "eam1arrow", "eam6arrow", "team2primary", "player1photo"} <= known)
        for (name, _wide), raw in self.scenes.items():
            layers = {row["name"] for row in panels._scene(raw, panels._spec(name)["outer"]).scene["materials"]}
            for layer in layers:
                if any(kind in layer for kind in ("team", "player", "arrow")):
                    self.assertIn(layer[1:], known, (name, layer))
            if name == "playoff race":
                self.assertEqual({layer for layer in layers if "arrow" in layer}, {f"team{row}arrow" for row in range(1, 7)})

    def test_only_the_seven_rows_ask_for_the_two_spare_cells(self) -> None:
        for (name, wide), raw in self.scenes.items():
            for code in cards.SEVENTH:
                self.assertEqual(raw.count(struct.pack("<I", code)), int(wide == "seven"), (name, wide))

    def test_the_mark_of_a_clinched_division_waits_for_it(self) -> None:
        for club, clinched, hidden in ((0x3027000, 1, 0), (0x3027000, 0, 1), (0, 0, 1)):
            machine = Machine(XBE.read_bytes())
            show, layer = 0x3021000, 0x3028000
            machine.set(show + 0x40, 1)
            machine.set(layer + 8, 0x12344 | (not hidden))
            machine.u.mem_write(0x3027000 + 0x1EB, bytes([clinched]))
            machine.stub(0x1C04A0, club)
            machine.run(0x1C11E0, (layer,), {UC_X86_REG_ECX: show, UC_X86_REG_EDX: 0})
            self.assertEqual(machine.get(layer + 8), 0x12344 | hidden)

    def test_every_triangle_faces_the_viewer(self) -> None:
        """The game does not draw a triangle seen from behind."""
        from nfl_scne_gltf import decode_batches
        for (name, wide), raw in self.scenes.items():
            data = bytes(memoryview(raw)[32:])
            scene = panels._scene(raw, panels._spec(name)["outer"]).scene
            at = scene["shapes"][0]["vertex_streams"][0]["offset"]
            place = lambda i: struct.unpack_from("<2h", data, at + 6 * i)
            for row in scene["submeshes"]:
                for _mode, run in decode_batches(data, row["command_offset"], row["word_count"]):
                    for index, corners in enumerate(zip(run, run[1:], run[2:])):
                        (ax, ay), (bx, by), (cx, cy) = map(place, corners)
                        area = ((bx - ax) * (cy - ay) - (cx - ax) * (by - ay)) * (-1) ** index
                        self.assertGreater(area, -20000, (name, wide, row["material_index"], index))      # a sliver from rounding

    def test_one_family_of_letters_and_all_of_them_opaque(self) -> None:
        for name in self.spans:
            for text in self.read(name)[1].values():
                self.assertEqual((text["font"], text["alpha"]), (cards.FONT, 1.0), name)
                self.assertTrue(7.0 <= text["height"] <= (30.0 if name.endswith("player names") else 21.5), (name, text))

    def fouls(self):
        from mod_editor.core import nfl2k5_penalties as penalties
        names = []
        for index in range(1, penalties.RECORD_COUNT):
            pointer = struct.unpack_from("<I", self.program, self.fit._xbe_offset(self.program, penalties.record_va(index, 4)))[0]
            at = self.fit._xbe_offset(self.program, pointer)
            names.append(self.program[at:at + 140].decode("utf-16le", "ignore").split("\0")[0])
        return [name for name in names if name]

    def fits(self, scene, source, words, narrowest=.7):
        """A long line may get narrower, but never so much that it looks squeezed."""
        text = self.read(scene)[1][cards.own(source) if isinstance(source, str) else source]
        self.assertGreater(text["room"], 0, (scene, source))
        for line in words:
            self.assertGreaterEqual(text["room"] / max(1, self.width(line, text["scale"])), narrowest, (scene, source, line))

    def test_the_longest_wordings_stay_readable(self) -> None:
        fouls = self.fouls()
        self.assertGreater(len(fouls), 15)
        self.fits("coin toss", "line", [f"{foul}  #88" for foul in fouls] + [f"WAS {foul}" for foul in fouls]
                  + [f"{club} {words}" for club in self.clubs for words in ("will receive", "choose heads", "defend north goal")])
        self.fits("coin toss", "second", ["Enforced by officials, 4th & Inches at WAS 28"] + [f"WAS {foul}, offsetting" for foul in fouls], .75)
        self.fits("coin toss", "title", ("Penalty", "Coin Toss"), .85)
        self.fits("coin toss", "answer 0", ("Decline   WAS 4th & Inches   Ball on WAS 28",), .95)
        self.fits("team", "heading", [f"{club} Drive" for club in self.clubs], .95)
        self.fits("team", "value 0", ("18", "98"), 1)
        self.fits("team", "unit 1", ("Yards",), .95)
        self.fits("player", cards.FULL_NAME, ("Jeremiah Owusu-Koramoah", "Marquez Valdes-Scantling"), .85)
        self.fits("player", "club", [f"{city} {club}" for city, club in (("Washington", "Commanders"), ("Tampa Bay", "Buccaneers"))], .9)
        self.fits("end of quarter", cards.NICKNAME[0], self.clubs, .85)
        self.fits("end of quarter", cards.CITY[1], self.cities, .85)
        self.fits("end of quarter", cards.CLOCK, ("End of 3rd Qtr", "Halftime", "Overtime"), .95)
        self.fits("title", cards.NICKNAME[1], self.clubs, .9)
        self.fits("split screen", cards.FULL_NAME, ("Jeremiah Owusu-Koramoah",), .8)
        self.fits("two opponents", cards.SECOND_NAME, ("Ja'Marr Chase", "Marquez Valdes-Scantling"), .72)
        self.fits("two opponents", "numbers 2", ("7 Rec   112 Yds   1 TD",), .95)
        self.fits("player", "value 0", ("21/33", "112.4"), .95)
        self.fits("player", "unit 2", ("Yds/Comp", "Interceptions"), .95)

    def test_every_number_stands_with_its_own_label_once(self) -> None:
        """What the texts of every kind with numbers say to the game's own tables: one to five numbers, one or two players."""
        ProgramTests.setUpClass()
        program = ProgramTests()
        machine = program.machine()
        stats = (("Rating", "96.7", "88.1"), ("Yds/Comp", "10.9", "9.4"), ("TD", "41", "12"), ("Int", "7", "5"), ("Long", "82", "64"))
        spans = {"player": (1, 1), "team": (3, 1), "two teammates": (5, 2), "two opponents": (6, 2)}
        own = {cards.own(name): name for name in cards.OWN}
        for scene, (kind, players) in spans.items():
            _layers, texts = self.read(scene)
            asked = [own[source] for source in texts if source in own and own[source].split()[0] in ("value", "unit", "time", "numbers", "sentence")]
            self.assertTrue(asked, scene)
            for count in range(1, 6):
                for shown in ((stats * 2)[count:count + count], (("Plays", "4", "9"), ("Yards", "60", "7"), ("Time", "5:03", "1:12"))):
                    show = program.table(machine, tuple(stat[:1 + players] for stat in shown), kind)
                    said = [words for name in asked for words in program.ask(machine, show, name).split("   ") if words]
                    shown = shown[:3] if players == 2 else shown
                    if scene.startswith("two"):
                        want = [f"{stat[who]} {stat[0]}" for who in (1, 2) for stat in shown]
                    elif len(shown) > 3:                                                            # three places, or all of them together
                        want = [f"{stat[1]} {stat[0]}" for stat in shown]
                    else:
                        want = [words for stat in shown for words in ((stat[1],) if kind == 3 and stat[0] == "Time" else stat[1::-1])]
                    self.assertEqual(sorted(said), sorted(want), (scene, count))
        show = program.table(machine, (("Rec", "1", "4"), ("Yds", "11", "1"), ("TDs", "1", "0")), 5)      # one touchdown is "1 TD"
        self.assertEqual([program.ask(machine, show, f"numbers {n}") for n in (1, 2)], ["1 Rec   11 Yds   1 TD", "4 Rec   1 Yd   0 TDs"])
        for row in cards.OWN_ROWS:                                                                    # and the game's own table stays away
            self.assertEqual(machine.get(cards.POPUPS + cards.POPUP_BYTES * row + 0x24), 0)
        show = program.table(machine, tuple(("Interceptions" * 4, "123456789") for n in range(12)), 5)    # never beyond the buffer
        self.assertLess(len(program.ask(machine, show, "numbers 1")), 0x80)
        self.assertEqual(program.ask(machine, show, "numbers 2"), "")                                    # there is no second player

    def test_words_keep_off_the_edge_of_their_card(self) -> None:
        for name in self.spans:
            for wide in (True, False):
                layers, texts = self.read(name, wide)
                x0, y0, x1, y1 = self.box([corner for _layer, corners in layers for corner in corners])
                if name.endswith(" best"):
                    x0, x1 = -cards.WIDE, cards.WIDE                               # it lies on the board
                    y0, y1 = cards.BOARD[1], cards.BOARD[3] - 70
                for source, text in texts.items():
                    room = text["room"] or 0
                    left = text["x"] - {1: 0, 2: room, 3: room / 2}[text["align"]]
                    self.assertTrue(x0 + 2 <= left and left + room <= x1 - 2, (name, wide, hex(source), left, room))
                    self.assertTrue(y0 + 2 <= text["y"] and text["y"] + text["height"] <= y1 - 2, (name, wide, hex(source), text))

    # ---- how long a scene stays
    def stands(self, scene, seconds, head=512):
        """Where (or how tall) the game's own animation (0x2D7B0) leaves the scene's first moving joint at each of the seconds.
        ``head``: the scene's own clock, flags and tracks; the new scenes all have it at 512."""
        machine, at = Machine(XBE.read_bytes()), 0x3040000
        machine.u.mem_map(at, 0x10000 + (len(scene) & ~0xFFF))
        machine.u.mem_write(at, bytes(scene[32:]))
        head += at
        machine.set(head + 16, head + 16 + machine.get(head + 16) - 1)
        tracks = machine.get(head + 16)
        for index in range(machine.get(head + 12)):
            machine.run(0x252A0, (), {UC_X86_REG_ECX: tracks + 20 * index})
        joint, places = machine.get(tracks + 12), []
        for second in seconds:
            machine.run(0x2D7B0, (struct.unpack("<I", struct.pack("<f", second))[0],), {UC_X86_REG_EDI: head})
            places.append(tuple(round(value, 2) for value in struct.unpack("<16f", machine.u.mem_read(joint, 64))))
        return places

    def test_the_best_of_the_day_stay_as_long_as_the_show(self) -> None:
        """The show goes round the lists for as long as it has highlights, on a clock nobody stops.  Our row slid out after 60
        seconds like a pop-up and left its half of the board empty; the original's stays."""
        for name in ("halftime best", "halftime 2 best"):
            original = self.stands(self.spans[name], (2, 30, 60, 90, 300), 3328)
            self.assertEqual({place[12:15] for place in original}, {(-309.74, -200.52, 0.0)})
            for wide in (True, False):
                first, *rest = self.stands(self.scenes[name, wide], (0, 1, 30, 60, 60.1, 60.25, 61, 90, 300))
                self.assertEqual(first[12:15], (0.0, -110.0, 0.0))                      # it still slides in
                self.assertEqual({place[12:15] for place in rest}, {(0.0, 0.0, 0.0)}, (name, wide))

    def test_only_a_pop_up_leaves_by_itself(self) -> None:
        """A pop-up's clock stops at the second its scene begins to leave, until the game takes it away (0x8A8CD)."""
        machine = Machine(XBE.read_bytes())
        rows = {}
        for row in range(30):
            at = machine.get(cards.POPUPS + cards.POPUP_BYTES * row)
            if at:
                rows[bytes(machine.u.mem_read(at, 80)).decode("utf-16le", "ignore").split("\0")[0]] = row
        leaving = set()
        for name, spec in panels.WHOLE.items():
            stays, late = self.stands(self.scenes[name, True], (30, 300))
            if stays != late:
                leaving.add(name)
                row = rows[spec["scene"]]                                                 # so it is one of the game's pop-ups
                if row not in cards.MOVING.values():                                      # the booth's names: 35 seconds at most
                    self.assertEqual((name, row), ("booth names", 10))
                    self.assertLess(struct.unpack("<f", machine.u.mem_read(cards.POPUPS + cards.POPUP_BYTES * row + 0x40, 4))[0], cards.LEAVES)
        self.assertGreater(len(leaving), 20)
        self.assertEqual({name for name in panels.WHOLE if name.endswith((" best", " ground"))} & leaving, set())

    # ---- what else can be on the screen
    ON_THE_BAR = ("coin toss", "team")                                             # these stand beside the scorebar
    IN_ITS_PLACE = {"player": 1, "two teammates": 5, "two opponents": 6, "end of quarter": 7, "split screen": 8, "title": 13,
                    "halftime board": 15, "halftime 2 board": 15, "halftime table": 27, "halftime 2 table": 27,
                    "halftime player line": 29, "halftime 2 player line": 29, "halftime matchup": 9, "halftime 2 matchup": 9}

    # what reaches from edge to edge of the picture
    BACKGROUND = {**dict.fromkeys(("halftime table", "halftime 2 table"), ("hteam1primary", "iteam2primary")),
                  **dict.fromkeys(("halftime ground", "halftime 2 ground"), ("awall", "bbeams", "cline")),
                  **dict.fromkeys(("halftime player names", "halftime 2 player names"), ("ashade", cards.BASE[0], cards.LINE[0]))}

    def screen(self, box, wide):
        """A box of the scorebar's layout in the pop-ups' units."""
        from mod_editor.core import nfl2k5_scorebug_sprite as sprite
        x0, y0, x1, y1 = sprite.scene_box(box, wide)
        return x0, y0 - 184.7, x1, y1 - 184.7

    def test_nothing_meets_the_scorebar_or_the_corner_mark(self) -> None:
        from mod_editor.core import nfl2k5_scorebug_sprite as sprite
        layout = json.loads((ROOT / "data/nfl2k5_scorebug_sprite/layout.json").read_text(encoding="utf-8"))
        words, xbe = cards.program(), XBE.read_bytes()
        for wide in (True, False):
            body = [self.screen(row["box"], wide) for row in layout["static"]]
            bar = min(b[0] for b in body), min(b[1] for b in body), max(b[2] for b in body), max(b[3] for b in body)
            corner = self.screen(layout["brand"][0]["box"], wide)
            frame = self.screen((0, 0, 1920, 1080) if wide else (240, 0, 1680, 1080), wide)
            for edge, want in zip((bar[0], bar[2], bar[1], bar[3]), (*cards.EDGES[wide], cards.BAR_FOOT, cards.BAR_TOP)):
                self.assertAlmostEqual(edge, want, delta=1.0)
            for name in self.spans:
                layers, _texts = self.read(name, wide)
                x0, y0, x1, y1 = self.box([corner_ for _layer, corners in layers for corner_ in corners])
                with self.subTest(name=name, wide=wide):
                    # nine tenths of the picture's width, and no lower than the scorebar
                    middle, half = (frame[0] + frame[2]) / 2, (frame[2] - frame[0]) * .45
                    if name in self.BACKGROUND:
                        # these fill the picture, to its edges and beyond; the card on them keeps to the rule for all
                        picture = [398, 224]
                        self.assertTrue(x0 <= -picture[0] and x1 >= picture[0] and y0 <= -picture[1], (x0, y0, x1, y1))
                        card = [corner_ for layer, corners in layers if layer not in self.BACKGROUND[name] for corner_ in corners]
                        if not card:
                            continue
                        x0, y0, x1, y1 = self.box(card)
                    self.assertTrue(middle - half <= x0 and x1 <= middle + half, (x0, x1, middle, half))
                    self.assertGreaterEqual(y0, cards.BAR_FOOT - 1)
                    if name in self.ON_THE_BAR:
                        self.assertLess(y1, corner[1], "the ESPN mark in the corner, which hides with the bar")
                        gap = cards.GAP - .7 if name == "coin toss" else 0.0
                        self.assertGreaterEqual(y0, cards.BAR_TOP + gap - .01)
                        self.assertLess(y0, cards.BAR_TOP + gap + 1)
                        # the TIMEOUT tab: the pop-up is drawn later, and what it leaves free of the tab is the gap alone
                        tab = next(row for row in layout["fields"] if row["source"] == "timeout tab")
                        self.assertLessEqual(self.screen(tab["box"], wide)[3], y1)
                    elif name in self.IN_ITS_PLACE:
                        at = cards.POPUPS + cards.POPUP_BYTES * self.IN_ITS_PLACE[name] + 0x18
                        now = next((new for va, _pin, new in words.values() if va == at), None) or xbe[self.at(xbe, at):][:4]
                        self.assertEqual(now, struct.pack("<I", 1), "the scorebar hides")
                    if name in self.ON_THE_BAR or name in ("player", "two teammates", "two opponents", "halftime player line"):
                        self.assertLessEqual(max(abs(x0 - cards.EDGES[wide][0]), abs(x1 - cards.EDGES[wide][1])), 5, "the scorebar's edges")

    def test_the_whole_picture_is_drawn_without_the_cut(self) -> None:
        """The wide picture's camera hook cuts flat scenes at 4:3 unless the camera carries its word for "whole picture"."""
        from mod_editor.core import nfl2k5_widescreen as widescreen
        self.assertEqual((cards.CAMERA_WORD, cards.UNCUT, cards.STRETCHED),
                         (widescreen.STAMP_OFFSET, widescreen.STAMP_PIXELS, widescreen.STAMP_NONE))
        words = cards.program()
        xbe = bytearray(XBE.read_bytes())
        for va, _pin, new in words.values():
            at = self.at(XBE.read_bytes(), va)
            xbe[at:at + len(new)] = new
        xbe = bytes(xbe)
        ways = [(cards.WHOLE_PICTURE, cards.OVERLAY_CAMERA, cards.UNCUT)]
        for name, (at, way) in cards.SHOW_CAMERAS.items():
            call = words[name][2]
            self.assertEqual((call[0], call[5:]), (0xE8, bytes([0x90] * 5)), name)
            ways.append((at + 5 + struct.unpack_from("<i", call, 1)[0],
                         *((cards.FLASH_CAMERA, cards.STRETCHED) if way == "flash" else (cards.SHOW_CAMERA, cards.UNCUT))))
        for start, camera, word in ways:
            machine, seen = Machine(xbe), []
            machine.stub(cards.SET_CAMERA, action=lambda m: seen.append((m.reg(UC_X86_REG_ECX), m.get(m.reg(UC_X86_REG_ECX) + cards.CAMERA_WORD))))
            machine.run(start, (), {UC_X86_REG_ESI: 2, UC_X86_REG_EDI: 3})
            self.assertEqual(seen, [(camera, word)])
            self.assertEqual(machine.get(camera + cards.CAMERA_WORD), 0, "the word stays only for this one scene")
            self.assertEqual([machine.reg(r) for r in (UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_ESP)], [2, 3, Machine.STACK + 4])
        rows = {va: new for va, _pin, new in words.values()}
        for row in range(20, 29):                    # the photo card, the comparison and the title; the other 2004 cards stay as they were
            self.assertEqual(rows.get(cards.POPUPS + cards.POPUP_BYTES * row + 0x3C),
                             struct.pack("<I", cards.WHOLE_LIST) if row in (22, 27, 28) else None)
        at = self.at(xbe, cards.WHOLE_LIST)
        self.assertEqual(struct.unpack_from("<6I", xbe, at)[2:], (0, cards.WHOLE_PICTURE, 0, 0))

    @staticmethod
    def at(xbe, va):
        section = next(s for s in Machine(xbe).image.sections if s.start <= va < s.end)
        return section.raw + va - section.start

    def test_the_halftime_show_has_a_screen_for_its_highlights(self) -> None:
        """The game looks for two points of this name in the board (0x1BC9B0) and plays the highlights between them.  A board
        without them shrank the picture to nothing: minutes of a black screen (12/24)."""
        def points(scene):
            data = scene[32:]
            count, at = struct.unpack_from("<I", data, 60)[0], 64 + struct.unpack_from("<i", data, 64)[0] - 1
            rows = [struct.unpack_from("<20f4I", data, at + 96 * index) for index in range(count)]
            self.assertTrue(at % 16 == 0 and all(row[:16] == (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1) for row in rows))
            return {(row[22], row[21]): row[16:18] for row in rows}

        key = zlib.crc32("PHOTO".encode("utf-16le"))
        for name in ("halftime board", "halftime 2 board"):
            self.assertEqual(points(self.spans[name]), {(key, 1): (-320.0, 240.0), (key, 0): (229.0, -150.0)})
            self.assertEqual(points(self.scenes[name, True]), {(key, 1): (-320.0, 224.0), (key, 0): (320.0, -224.0)})

    def test_the_game_keeps_the_rest_apart(self) -> None:
        """Kept calls of the game's own program: who draws when, and who closes the pop-ups."""
        xbe = bytearray(XBE.read_bytes())
        for _name, (va, _pin, new) in cards.program().items():
            at = self.at(XBE.read_bytes(), va)
            xbe[at:at + len(new)] = new
        xbe = bytes(xbe)

        def calls(start, stop):
            code = xbe[self.at(xbe, start):self.at(xbe, start) + stop - start]
            return [start + i + 5 + struct.unpack_from("<i", code, i + 1)[0] for i in range(len(code) - 4) if code[i] == 0xE8]

        frame = [call for call in calls(0x646B0, 0x6470D) if call in (0xFC360, 0xABE90, 0x8A9A0, 0xBB2C0)]
        # kick meter, scorebar, "are the play call windows up?", and only without them the pop-ups, on top of all three
        self.assertEqual(frame, [0xBB2C0, 0xFC360, 0xABE90, 0x8A9A0])
        for start, stop, what in ((0x72760, 0x72869, "play calling opens"), (0xBAFA0, 0xBAFC4, "a kick is aimed"),
                                  (0x117120, 0x117156, "the next line of numbers")):
            self.assertIn(0x8A430, calls(start, stop), what)
        for start in (0x118353, 0x1185F0, 0x118107, 0x25DFE0):                      # penalties and the coin toss close the others too
            self.assertIn(cards.CLOSE, calls(start, start + 0x60), hex(start))


if __name__ == "__main__":
    unittest.main()
