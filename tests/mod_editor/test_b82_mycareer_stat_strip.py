"""MyPlayer's line during a game and Supersim's bar in the look of the last play card (tools/mycareer_home/line.c).

The strip runs as x86 with the game's own font 7, its text measure, glyph walk and vertex writes. The graphics chip is a
stand-in, so places, words, colours and state are proven here and the picture in the running game is not.
"""
from __future__ import annotations

import os
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_last_play_look as last_play
from mod_editor.core import nfl2k5_my_career_home as home
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core import nfl2k5_widescreen as wide
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_my_career_fixture import HAVE_UC, XBE
from tests.nfl2k5_my_career_mode4_fixture import Machine
from tests.nfl2k5_supersim_draft_fixture import retail_bytes
from tests.mod_editor.test_nfl2k5_my_career_frontend import retail_roster

LINES = (("F. Last WR: 0 REC  0 YDS  0 TD", ["F. LAST", "WR", "0", "REC", "0", "YDS", "0", "TD"]),
         ("T. St. Brown TE: 11 REC  -6 YDS  2 TD", ["T. ST. BROWN", "TE", "11", "REC", "-6", "YDS", "2", "TD"]),
         ("J. Mcglincheyab QB: CMP/ATT 41/62  458 YDS  5 TD  3 INT",
          ["J. MCGLINCHEYAB", "QB", "CMP/ATT", "41/62", "458", "YDS", "5", "TD", "3", "INT"]),
         ("F. Last K: FG 7/10  XP 3/4", ["F. LAST", "K", "FG", "7/10", "XP", "3/4"]),
         ("F. Last OLB: 9 TKL  1.5 SACK  2 INT", ["F. LAST", "OLB", "9", "TKL", "1.5", "SACK", "2", "INT"]),
         ("F. Last C: ", ["F. LAST", "C"]))
WHITE, GREY = 0xFFFDFDFD, 0xFFCED3DA
MARK, HUD = 0x71CA1, 0xA83F20                    # the last play card's first jump; the camera of the scorebug's space
CARD_RIGHT, MESSAGE_TOP = 832, 125               # the last play card ends here, the upper messages on the field begin here


class Strip(Machine):
    """The HUD test's machine with a record of every strip of vertices, in pixels of the 1706 x 960 picture."""

    def watch(self):
        self.plates, self.words, self.cameras, self.stamps = [], [], [], []
        shape = {}

        def seen(va):
            if va == 0x2D2A0:
                at = self.get(self.reg("ESP") + 12)
                shape["matrix"] = struct.unpack("<16f", self.uc.mem_read(at, 64)) if at else None
                shape["glyph"] = self.get(self.reg("ESP") + 8) - 0x40 in self.font_objects   # drawn with the font's material
                shape["points"], shape["colours"] = [], []
            elif va == 0x2CBE0:
                shape["colours"].append(self.reg("ECX"))
            elif va == 0x2AC80:
                self.cameras.append(self.reg("ECX")), self.stamps.append(self.get(HUD + wide.STAMP_OFFSET))
            elif va == 0x47420:
                at = self.reg("ECX")
                self.words.append((self.string(self.reg("EDX")), self.get(at + 32), self.font_objects[self.get(at)], []))
            elif va == 0x2CA70 and shape.get("matrix"):
                x, y = struct.unpack("<2f", self.uc.mem_read(self.reg("ECX"), 8))
                m = shape["matrix"]
                shape["points"].append((853.3333 + (x * m[0] + m[12] - 320) * 15 / 7, (y * m[5] + m[13]) * 15 / 7))
            elif va == 0x2CA00 and shape.get("matrix"):
                xs, ys = zip(*shape["points"])
                box = min(xs), min(ys), max(xs), max(ys)
                if shape["glyph"]:
                    self.words[-1][3].append(box)
                else:
                    self.plates.append((box, tuple(shape["colours"])))
        for va, pop in ((0x2D2A0, 12), (0x2CB90, 8), (0x2CBE0, 0), (0x2CA70, 0), (0x2CA00, 0), (0x2AC80, 0)):
            self.replace_stub(va, lambda v=va, n=pop: (seen(v), self.ret(pop=n)))
        self.stubs.append(self.uc.hook_add(self.u.UC_HOOK_CODE, lambda *_: seen(0x47420), begin=0x47420, end=0x47420))

    def strip(self, text, header=0):
        at = self.STOP + 0x800
        self.uc.mem_write(at, (text + "\0").encode("utf-16le"))
        self.plates.clear(), self.words.clear(), self.cameras.clear(), self.stamps.clear()
        return self.call(self.home_line, ecx=at, edx=header, budget=6000000)


@unittest.skipUnless(HAVE_UC and XBE.is_file(), "pinned USA XBE/ROST/FONT and Unicorn required")
class StatStripTests(unittest.TestCase):
    machine_type = Strip

    @classmethod
    def setUpClass(cls):
        from nfl2k5_scorebug_projection import read_fonts
        cls.plain = mode.apply(retail_bytes())[0]
        cls.payload, receipt = home.apply(cls.plain)
        cls.line = int(receipt["labels"]["home_line"], 16)
        cls.roster = retail_roster()
        cls.fonts = read_fonts(XBE.parent / "vc_53450030/0")
        with Machine(cls.payload) as m:
            m.create(cls.roster, preseason=False)
            cls.source = m.native_save(budget=500000000)

    def machine(self, payload=None, *, look=True, widescreen=True):
        m = self.machine_type(payload or self.payload)
        m.cold(self.roster, self.source); m.launch(); m.appearance(); m.fonts(self.fonts)
        m.home_line = self.line
        m.put(0xB616C0, 9); m.put(0xA83A18, 3); m.put(0xA83A14, 0)
        m.put(0xA6AFB4, 0xA6AFC0)
        if look:
            m.uc.mem_write(MARK, b"\xe9")
        if widescreen:
            m.uc.mem_write(wide.CAVE_VA, wide.cave_bytes(full=True))
        m.watch()
        return m

    def test_the_two_signs_are_what_the_owners_write(self):
        """home_line looks at one byte of the last play card and one number of the widescreen step."""
        image = XbeImage(retail_bytes())
        self.assertNotEqual(image.read(MARK, 1), b"\xe9")
        self.assertEqual(last_play.program(0x1500000, True)[MARK][1][:1], b"\xe9")
        self.assertNotEqual(image.read(0x10270, 4), struct.pack("<f", 360))
        for form in ({}, {"v3": True}, {"full": True}):
            self.assertEqual(wide.cave_bytes(**form)[0x1C:0x20], struct.pack("<f", 360))

    def test_words_places_and_colours(self):
        with self.machine() as m:
            for text, words in LINES:
                with self.subTest(text=text):
                    self.assertEqual(m.strip(text), 1)
                    self.assertEqual([w[0] for w in m.words], words)
                    self.assertEqual({w[2] for w in m.words}, {"font8"})
                    for i, (word, colour, _font, _boxes) in enumerate(m.words):
                        number = word[0] in "-0123456789"
                        self.assertEqual(colour, WHITE if number or i == 0 else GREY, word)
                    outer, rim, glass, *rule = [p[0] for p in m.plates]
                    # Flush with the ESPN NFL mark (1619), under it (it ends at 56), above the messages on the field.
                    self.assertEqual([round(v) for v in (outer[1], outer[2], outer[3])], [64, 1619, 104])
                    self.assertLess(outer[3], MESSAGE_TOP)
                    self.assertGreater(outer[0], CARD_RIGHT + 80)
                    self.assertLess(outer[2], 1706 * .95)                     # inside the safe area
                    self.assertEqual([round(v) for v in rim], [round(outer[0]) + 1, 65, 1618, 103])
                    self.assertEqual([round(v) for v in glass], [round(outer[0]) + 3, 67, 1616, 101])
                    self.assertEqual(len(rule), int(len(words) > 2))
                    # No word touches the rim or the word beside it.
                    last = glass[0] + 6
                    for word, _colour, _font, boxes in m.words:
                        self.assertGreaterEqual(min(b[0] for b in boxes), last - 1, word)
                        last = max(b[2] for b in boxes)
                        self.assertTrue(all(b[1] > glass[1] - 6 and b[3] < glass[3] + 6 for b in boxes), word)
                    self.assertLessEqual(last, glass[2] - 6)
                    self.assertEqual(m.cameras[0], HUD)
                    self.assertEqual(len(m.cameras), 2)                      # and the one from before again
                    # The layout's own clip ends at pixel 1538 and cut the strip in the running game (12/25). The widescreen step lifts
                    # it for a camera with this sign (test_nfl2k5_widescreen_polish); nobody after the strip finds the sign.
                    self.assertEqual(m.stamps, [wide.STAMP_PIXELS, 0])

    def test_it_makes_room_for_pop_ups_and_the_penalty_card(self):
        with self.machine() as m:
            for address in (0xB61B54, 0xB62A74):                              # a penalty card is one of these two
                before = m.get(address)
                m.put(address, 1)
                self.assertEqual((m.strip(LINES[0][0]), m.plates, m.words, m.cameras), (1, [], [], []), hex(address))
                m.put(address, before)
            self.assertEqual(m.strip(LINES[0][0]), 1)
            self.assertTrue(m.plates)

    def test_it_comes_back_after_a_penalty_card_that_was_closed_early(self):
        """0x8A480 closes the cards without their own last step, which alone clears the penalty flag: it stays set (seen 12/26)."""
        with self.machine() as m:
            m.put(0xB61B54, 1)                                               # the penalty card is up
            m.put(0xBA7FF4, 1)
            self.assertEqual((m.strip(LINES[0][0]), m.plates), (1, []))
            m.put(0xB61B54, 0)                                               # closed early, the flag stays
            self.assertEqual(m.strip(LINES[0][0]), 1)
            self.assertTrue(m.plates)
            self.assertTrue(m.words)

    def test_the_game_draws_one_line_the_new_or_the_old(self):
        def drawn(m):
            m.plates.clear(), m.words.clear(), m.draws.clear()
            m.call("mode_hud_frame", budget=4000000)
            return len(m.plates), [w[0] for w in m.words], [d["text"] for d in m.draws if d["vertices"]]
        with self.machine() as m:
            plates, words, _ = drawn(m)
            self.assertEqual((plates, words[1:3], words[-2:]), (4, ["QB", "CMP/ATT"], ["0", "INT"]))
            m.passing_event(17)
            self.assertIn("1/1", drawn(m)[1])
            m.put(m.state + 2712, 1)                                         # MyPlayer STAT LINE: OFF
            self.assertEqual(drawn(m), (0, [], []))
        for name, options in (("the old last play card", dict(look=False)), ("4:3", dict(widescreen=False)),
                              ("no MyCareer Hub", dict(payload=self.plain))):
            with self.subTest(name), self.machine(**options) as m:
                plates, _words, texts = drawn(m)
                self.assertEqual((plates, len(texts)), (0, 1))
                self.assertIn("QB: CMP/ATT 0/0  0 YDS  0 TD  0 INT", texts[0])


SENTENCES = ("Waiting for the next play", "Kickoff returned by Zavion Thomas (CHI) for 26 yards (Graham)",
             "Caleb Williams (CHI) ran up middle for loss of 2 yards",
             "Fumble by Zavion Thomas (CHI) forced by Myles Harden (CLE) recovered by Daniel Thomas (CLE) and carried for 24 yards. "
             "TOUCHDOWN!",
             # The longest names of the league in the longest sentence of the game's own list (0xE68068..0xE686B8).
             "Fumble by Equanimeous St. Brown (CHI) forced by Jeremiah Owusu-Koramoah (CLE) recovered by Jeremiah Owusu-Koramoah (CLE) "
             "and carried for 100 yards. TOUCHDOWN!")
HEADER = "12 - 7   Q2 0:47   8x   B: Cancel"
BAR = (414, 772, 1300, 832)                      # as wide as the scorebug, which begins at 840
WORDS_LEFT, WORDS_RIGHT = 542, 1162
BUG_GATES = (0xA95520, 0xA95524)


class Bar(Strip):
    def string(self, pointer, limit=640):
        return super().string(pointer, limit)

    def watch(self):
        super().watch()
        self.signs = []
        self.stubs.append(self.uc.hook_add(self.u.UC_HOOK_CODE, lambda *_: self.signs.append(self.string(self.reg("EDX"))),
                                           begin=0xF1C77, end=0xF1C77))
        for gate in BUG_GATES:
            self.put(gate, 1)

    def bar(self, text, header=HEADER):
        at = self.STOP + 0x400
        self.uc.mem_write(at, (header + "\0").encode("utf-16le"))
        return self.strip(text, at)

    def said(self):
        """The sentence as it stands there: every word right of the tag and left of the button, line by line."""
        rows = [w for w in self.words if w[3] and w[3][0][1] > 700 and WORDS_LEFT - 1 <= min(b[0] for b in w[3]) < WORDS_RIGHT]
        return [w for w in sorted(rows, key=lambda w: w[3][0][1])]


@unittest.skipUnless(HAVE_UC and XBE.is_file(), "pinned USA XBE/ROST/FONT and Unicorn required")
class SupersimBarTests(unittest.TestCase):
    """Supersim's sentence and its B button: one bar right above the scorebug instead of plain words over the players."""

    machine_type = Bar
    setUpClass = classmethod(StatStripTests.setUpClass.__func__)
    machine = StatStripTests.machine

    def test_every_sentence_is_whole_in_at_most_two_lines(self):
        with self.machine() as m:
            for text in SENTENCES:
                with self.subTest(text=text):
                    m.signs.clear()
                    self.assertEqual(m.bar(text), 1)
                    outer = m.plates[0][0]
                    self.assertEqual(tuple(round(v) for v in outer), BAR)
                    self.assertEqual([w[0] for w in m.words[:2]], ["SUPERSIM", "8X"])
                    self.assertIn("CANCEL", [w[0] for w in m.words])
                    self.assertEqual(m.signs, ["|M_BACK|"])
                    said = m.said()
                    self.assertEqual(" ".join(w[0] for w in said), text.upper())
                    self.assertLessEqual(len(said), 2)
                    for _word, colour, font, boxes in m.words:
                        if boxes:
                            self.assertEqual(font, "font8")
                            self.assertEqual(colour, WHITE)
                            self.assertTrue(all(b[1] > outer[1] and b[3] < outer[3] for b in boxes))
                    for word in said:
                        self.assertLessEqual(max(b[2] for b in word[3]), WORDS_RIGHT - 3)      # a gap before the button
                    self.assertFalse([w for w in m.words if "12" in w[0] or "Q2" in w[0]])    # the scorebug tells it
                    self.assertEqual((m.cameras[0], len(m.cameras), m.stamps), (HUD, 2, [wide.STAMP_PIXELS, 0]))

    def test_it_tells_the_score_when_the_scorebug_is_away(self):
        with self.machine() as m:
            for gate in BUG_GATES:
                m.put(gate, 0)
                self.assertEqual(m.bar(SENTENCES[1]), 1)
                self.assertEqual(" ".join(w[0] for w in m.said()), "12 - 7   Q2 0:47   " + SENTENCES[1].upper())
                m.put(gate, 1)

    def test_it_rises_with_the_scorebug_over_the_league_ticker(self):
        with self.machine() as m:
            m.put(0x14F5D0, 0xDE8)                                            # the messages' new program
            for lift in (0, 11, 22):
                m.uc.mem_write(0xBD7FF1, bytes([lift]))
                self.assertEqual(m.bar(SENTENCES[0]), 1)
                self.assertEqual([round(m.plates[0][0][i]) for i in (1, 3)], [BAR[1] - 2 * lift, BAR[3] - 2 * lift])
            m.put(0x14F5D0, 0)                                                # the old one keeps something else there
            self.assertEqual(m.bar(SENTENCES[0]), 1)
            self.assertEqual(round(m.plates[0][0][1]), BAR[1])

    def test_it_waits_while_the_call_screen_is_open(self):
        """The punt's call screen reaches down to the scorebug; its last row stands where the bar does (seen 12/27)."""
        with self.machine() as m:
            for first, second in ((0, 0), (0, 1), (1, 0), (1, 1)):
                with self.subTest(first=first, second=second):
                    m.put(0xB641B4, first), m.put(0xB641B0, second)
                    self.assertEqual(m.bar(SENTENCES[0]), 1)                  # 1: the plain words stay away as well
                    if first and second:
                        self.assertEqual((m.plates, m.words, m.cameras), ([], [], []))
                    else:
                        self.assertEqual(tuple(round(v) for v in m.plates[0][0]), BAR)
                    self.assertEqual(m.strip(LINES[0][0]), 1)                 # MyPlayer's line stands above it and stays
                    self.assertTrue(m.plates)
            m.put(0xB641B4, 0), m.put(0xB641B0, 0)
            self.assertEqual(m.bar(SENTENCES[0]), 1)
            self.assertTrue(m.plates)

    def test_an_empty_sentence_never_leaves_an_empty_bar(self):
        with self.machine() as m:
            self.assertEqual(m.bar(""), 1)
            self.assertEqual([w[0] for w in m.said()], [SENTENCES[0].upper()])

    def test_the_game_draws_the_bar_or_the_old_words_never_both(self):
        def ready(m):
            out = m.STOP + 0x600
            for at, value in ((0xE6028C, out), (out + 16, 0x42F18000), (0xE5FC28, out + 32), (out + 32, 21), (0xE5FC68, out + 48),
                              (out + 48, 17), (0xE602C4, 2), (m.state + 2716, 1), (0xE53804, 1)):
                m.put(at, value)
        def drawn(m):
            m.plates.clear(), m.words.clear(), m.draws.clear()
            m.call("mode_hud_frame", budget=6000000)
            return [d["text"] for d in m.draws if d["vertices"]]
        old = "17 - 21   Q2 2:01   8x   B: Cancel"
        with self.machine() as m:
            ready(m)
            for kind in range(1, 14):
                event = bytearray((0x10 | kind, 0, 0, 0, 5, 0, 0, 10, 0, 0, 0, 0, 2, 2, 2, 0, 0, 0, 0, 0))
                if kind in (10, 11):
                    event[14] = 0
                m.uc.mem_write(0xE53874, bytes(event))
                target = m.heap_next
                m.call(0x150620, ecx=target, edx=0, budget=1000000)
                sentence = m.string(target) or SENTENCES[0]
                with self.subTest(kind=kind, sentence=sentence):
                    texts = drawn(m)
                    self.assertNotIn(old, texts)
                    self.assertEqual(" ".join(w[0] for w in m.said()), sentence.upper())
            m.put(0xE53804, 0)
            drawn(m)
            self.assertEqual([w[0] for w in m.said()], ["WAITING FOR THE NEXT PLAY"])
            m.put(m.state + 2712, 1)                                         # MyPlayer STAT LINE: OFF, the bar stays
            self.assertNotIn(old, drawn(m))
            button = m.plates[-1][0]                                         # the bar, its tag and the picture of the button
            self.assertEqual(len(m.plates), 5)
            self.assertTrue(WORDS_RIGHT < button[0] < button[2] < BAR[2] and BAR[1] < button[1] < button[3] < BAR[3], button)
            wide_, high = button[2] - button[0], button[3] - button[1]           # round and as high as half the bar, never of no size
            self.assertTrue(28 < high < 34 and abs(wide_ - high) < 1, button)
            self.assertLess(button[2], min(b[0] for w in m.words if w[0] == "CANCEL" for b in w[3]))
            m.put(0xB61B54, 1)                                               # a pop-up or the penalty card: nothing at all
            self.assertEqual((drawn(m), m.plates, m.words), ([], [], []))
            m.put(0xB61B54, 0)
            m.put(m.state + 2716, 0)                                         # Supersim is over
            self.assertEqual((drawn(m), m.plates), ([], []))
            m.put(m.state + 2712, 0)
            drawn(m)
            self.assertEqual([round(v) for v in m.plates[0][0][1:]], [64, 1619, 104])    # the stat strip alone
        for name, options in (("the old last play card", dict(look=False)), ("4:3", dict(widescreen=False)),
                              ("no MyCareer Hub", dict(payload=self.plain))):
            with self.subTest(name), self.machine(**options) as m:
                ready(m)
                m.put(0xE53804, 0)
                m.put(m.state + 2712, 1)
                self.assertEqual((drawn(m), m.plates), ([old, SENTENCES[0]], []))
                self.assertEqual([d["position"][:2] for d in m.draws if d["vertices"]], [(168.0, 271.0), (206.5, 295.0)])    # as ever


if __name__ == "__main__":
    unittest.main()
