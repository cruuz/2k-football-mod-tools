"""ESPN 2026 player panel and team line, and the replay coin's player name (beta 81).

The replay name code runs instruction by instruction against the retail program with its four callees stubbed; the two
scenes and the program edits go through a synthetic disc that carries the real outer 3104 and the real program.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import struct
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
for _extra in (ROOT, ROOT / "tools", ROOT / "tests", Path(__file__).resolve().parent):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from mod_editor.core import nfl2k5_espn_panels as panels  # noqa: E402
from test_nfl2k5_defensive_try import Machine, XBE, uc  # noqa: E402

try:
    from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDI, UC_X86_REG_EDX, UC_X86_REG_ESI, UC_X86_REG_ESP
except ImportError:
    pass

GAME = Path(os.environ.get("NFL2K5_GAME_DIR", str(ROOT / "extracted" / "ESPN NFL 2K5 (USA)")))
PLAY_FLAG, STARTED, WANTED, NAMED, CURRENT = 0xB25E10, 0xB25E1C, 0xB25E20, 0xB25E24, 0xB25DD0
LOGO_WIPE, LOGO_COIN, REPLAY_WIPE, OWN = 0xE60E78, 0xE60E58, 0xE60F24, 0xB25DD4
OLD_NAME, CARRIER, PLAY, SCENE = 0xB31000, 0xB32200, 7, 0x3027000


@unittest.skipUnless(uc is not None and XBE.is_file(), "Unicorn or the private USA retail default.xbe is absent")
class ReplayNameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.retail = XBE.read_bytes()
        patched = bytearray(cls.retail)
        at = panels.PROGRAM["replay_name"][0] - 0x10000
        cls.before = bytes(patched[at:at + 128])
        patched[at:at + 128] = panels._replay_name()
        cls.patched = bytes(patched)

    def run_one(self, program, *, flag=0, ecx=0, wanted=0, carrier=CARRIER):
        machine, seen = Machine(program), {}
        for address, value in ((PLAY_FLAG, flag), (WANTED, wanted), (NAMED, OLD_NAME), (STARTED, 0), (CURRENT, 0)):
            machine.set(address, value)
        machine.stub(0x67970, PLAY)
        machine.stub(0xA89F0, carrier, action=lambda m: seen.update(play=m.reg(UC_X86_REG_ECX), role=m.reg(UC_X86_REG_EDX)))
        machine.stub(0x8B3B0, SCENE, action=lambda m: seen.update(wipe=m.reg(UC_X86_REG_ECX), name=m.get(NAMED)))
        machine.stub(0x8B340, 1, action=lambda m: seen.update(preload=True))
        result = machine.run(0x54AC0, registers={UC_X86_REG_ECX: ecx})
        self.assertEqual(machine.reg(UC_X86_REG_ESP), Machine.STACK + 4)
        state = {address: machine.get(address) for address in (WANTED, STARTED, CURRENT, 0xB25DE4, 0xB25DE8)}
        return result, state, seen

    def test_the_scorebug_knows_every_scene_of_this_module_in_its_file(self):
        """The scorebar and the kick meter recognise the restyled scenes without importing this module, so their copy is checked. A scene
        that is missing there stops the disc build at the kick meter after more than an hour (12/25)."""
        from mod_editor.core import nfl2k5_espn_cards_b811 as released
        from mod_editor.core import nfl2k5_espn_panels as module, nfl2k5_scorebug_resources as art, nfl2k5_scorebug_sprite as sprite
        names = sorted((name for name in module.PINS if module._place(name)[0] == art.HUD_OUTER_INDEX), key=lambda name: module._place(name)[1])
        four, card = module.PINS_4_3, module.CARD
        made = {name: (module.PINS[name][2], *((four[name],) if name in four else ())) for name in names}
        (old, (new, _)), (old_4_3, (new_4_3, _)) = released.SCENES.items()                  # the coin toss: the released layout and this one
        self.assertIn(made[card], ((new, new_4_3), (old, old_4_3)))                         # whichever this release has chosen
        made[card] = (new, new_4_3, old, old_4_3)
        self.assertEqual(sprite.POP_UP_SPANS, tuple((name, module._place(name)[1], *module.PINS[name][:2], *made[name]) for name in names))

    def test_the_retail_bytes_are_the_pinned_ones(self) -> None:
        self.assertEqual(panels.sha(self.before), panels.PROGRAM["replay_name"][1])
        self.assertEqual(len(panels._replay_name()), 128)

    def test_a_replay_without_a_wipe_of_its_own_names_the_last_ball_carrier(self) -> None:
        _r, _s, old = self.run_one(self.retail)
        self.assertEqual((old["wipe"], old["name"]), (LOGO_WIPE, OLD_NAME))      # the retail fault
        result, state, seen = self.run_one(self.patched)
        self.assertEqual(seen, {"play": PLAY, "role": 0, "wipe": LOGO_WIPE, "name": CARRIER})
        self.assertEqual((result, state[CURRENT], state[STARTED], state[WANTED]), (SCENE, SCENE, 1, 0))

    def test_a_play_without_a_carrier_never_stores_an_empty_player(self) -> None:
        _r, state, seen = self.run_one(self.patched, carrier=0)
        self.assertEqual((seen["wipe"], seen["name"], state[STARTED]), (LOGO_WIPE, OLD_NAME, 1))

    def test_every_other_path_behaves_as_retail(self) -> None:
        for case in (dict(wanted=REPLAY_WIPE), dict(flag=1, ecx=1), dict(flag=1, ecx=0), dict(flag=1, ecx=0, wanted=REPLAY_WIPE),
                     dict(flag=1, ecx=1, wanted=REPLAY_WIPE)):
            with self.subTest(case=case):
                old, new = self.run_one(self.retail, **case), self.run_one(self.patched, **case)
                old_state, new_state = old[1], new[1]
                if case.get("flag") and case.get("ecx") and case.get("wanted"):
                    # a scripted camera keeps the wipe a script asked for, in both programs
                    self.assertEqual(new_state[WANTED], REPLAY_WIPE)
                self.assertEqual((old[0], old_state, old[2]), (new[0], new_state, new[2]))


    def test_the_sentence_plate_is_near_black_and_the_text_sits_lower(self) -> None:
        patched = bytearray(self.retail)
        for va, _retail, new in panels.PROGRAM.values():
            patched[va - 0x10000:va - 0x10000 + len(new)] = new
        overlay, texts = 0x3027000, {"x" * 42: 13, "x" * 43: 1, "": 13, "y" * 80: 1}
        for text, down in texts.items():
            machine = Machine(bytes(patched))
            for club in (0, 1, 2):
                machine.set(overlay + 0x10, club)
                self.assertEqual(machine.run(0x1BD8C0, registers={UC_X86_REG_ECX: overlay}), 0xF0090B0F)
            machine.u.mem_write(overlay + 0x230, (text + "\0").encode("utf-16-le"))
            machine.u.mem_write(Machine.STACK - 4, struct.pack("<f", 110.8))
            # the real call site: its pushed float, the redirected call, the pushed result
            machine.set(Machine.STACK + 0x100 + 0xC, struct.unpack("<I", struct.pack("<f", 110.8))[0])
            machine.run(0x1BDADB, registers={UC_X86_REG_EBX: overlay, UC_X86_REG_EBP: Machine.STACK + 0x100}, stop=0x1BDAE4)
            self.assertEqual((machine.reg(UC_X86_REG_EAX), machine.reg(UC_X86_REG_ESP)), (110 - down, Machine.STACK))
            self.assertEqual((machine.reg(UC_X86_REG_EBX), machine.reg(UC_X86_REG_EBP)), (overlay, Machine.STACK + 0x100))

    def test_challenge_and_injury_messages_carry_the_club(self) -> None:
        """The game's functions and ours side by side: same card, time, end and marks; ours stand on the penalty's bar with the club
        (or as a message of the booth), a large line and one under it."""
        patched = bytearray(self.retail)
        for name in (name for name in panels.PROGRAM if name in panels.MESSAGES or name.startswith("message_")):
            va, retail, new = panels.PROGRAM[name]
            at = self.place(va)
            self.assertEqual(panels.sha(patched[at:at + len(new)]), retail)
            patched[at:at + len(new)] = new
        club, side, man, body, texts = 0x3027000, 0x3028000, 0x302A000, 0x302B000, 0x302C000

        def run(program, start, ecx, edx=0, group=10):
            machine, seen = Machine(program), []
            text = lambda at: bytes(machine.u.mem_read(at, 0x100)).decode("utf-16-le").split("\0")[0]
            for i, word in enumerate(("Las Vegas", "Raiders", "OLB", "Aidan", "Linebacker")):
                machine.u.mem_write(texts + 0x100 * i, (word + "\0").encode("utf-16-le"))
            machine.set(club + 0x138, texts)
            machine.set(club + 0x104, texts + 0x100)
            machine.set(side + 0x1C, club)
            for at, value in ((man + 0x38, side), (man + 0x3C, body), (body + 0x20, 52 << 3), (body + 0x10, texts + 0x300),
                              (body + 0x14, texts + 0x400), (body + 0x34, group << 8)):
                machine.set(at, value)
            machine.stub(0xE5FC0, texts + 0x200)
            closed = []
            for at, pop in ((0x8A3F0, 0), (0x1BDD20, 0), (0x1BE6B0, 0), (0x1BE1F0, 8)):
                machine.stub(at, 0, pop)
            machine.stub(0x8AC30, 0, 0, lambda m: closed.append((m.reg(UC_X86_REG_ECX), m.reg(UC_X86_REG_EDX))))

            def show(m):
                card = m.reg(UC_X86_REG_ECX)
                seen.append((card, m.get(card + 8), m.get(card + 0x48)))
                seen.append(([text(card + at) for at in (0x4C, 0xCC, 0x23C)], m.get(card + 0xF18), m.get(card + 0x228) == 2,
                             [m.get(card + 0x10 + 4 * i) for i in range(2 * m.get(card + 0x40))]))
            machine.stub(0x8ACF0, 0, 0, show)
            keep = {UC_X86_REG_EBX: 11, UC_X86_REG_ESI: 12, UC_X86_REG_EDI: 13, UC_X86_REG_EBP: 14}
            machine.run(start, registers={UC_X86_REG_ECX: ecx, UC_X86_REG_EDX: edx, **keep})
            self.assertEqual(({r: machine.reg(r) for r in keep}, machine.reg(UC_X86_REG_ESP)), (keep, Machine.STACK + 4))
            return (seen[0], closed, [machine.get(at) for at in (0xBA5D98, 0xBA5D9C, 0xBA6DC0)]), seen[1]

        for start, ecx, edx, words in (
                (0x117310, club, 2, ["Challenge", "Catch Made Out Of Bounds", "Raiders challenge the ruling"]),
                (0x117310, club, 0, ["Challenge", "Ruling on the field", "Raiders challenge the ruling"]),
                (0x117310, 0, 4, ["Review", "Fumble Before Down", "The booth is reviewing the play"]),
                (0x117430, club, 1, ["Challenge", "Ruling overturned", "Raiders are not charged a timeout"]),
                (0x117430, club, 0, ["Challenge", "Ruling stands", "Raiders are charged a timeout"]),
                (0x117430, 0, 1, ["Review", "Ruling overturned", "After replay review"]),
                (0x117430, 0, 0, ["Review", "Ruling stands", "After replay review"]),
                (0x117780, man, 0, ["Injury", "Aidan Linebacker", "Raiders Outside Linebacker, No. 52"])):
            with self.subTest(start=hex(start), club=bool(ecx), edx=edx):
                (old, _), (same, new) = run(self.retail, start, ecx, edx), run(bytes(patched), start, ecx, edx)
                self.assertEqual(same, old)
                self.assertEqual(new, (words, 1 if ecx else 3, False, [2, club] if ecx else []))
        # every position as the game itself names one man: "Safeties" is no word that only loses its last letter
        word = lambda at: self.retail[self.place(at):self.place(at) + 64].decode("utf-16-le", "replace").split("\0")[0].rstrip("\n")
        names = [word(struct.unpack_from("<I", self.retail, self.place(0x4F2718 + 4 * group))[0]) for group in range(17)]
        many = [word(struct.unpack_from("<I", self.retail, self.place(0x4F2760 + 4 * group))[0]) for group in range(17)]
        self.assertEqual(names[5:7] + names[16:] + many[5:7], ["Free Safety", "Strong Safety", "Defensive End", "Free Safeties", "Strong Safeties"])
        self.assertEqual([group for group in range(17) if names[group] != many[group][:-1]], [5, 6])
        for group, name in enumerate(names):
            with self.subTest(position=name):
                self.assertEqual(run(bytes(patched), 0x117780, man, 0, group)[1][0], ["Injury", "Aidan Linebacker", f"Raiders {name}, No. 52"])

    def test_the_mark_is_as_large_as_its_picture_allows(self) -> None:
        """The club's mark or, when the booth speaks, the league's shield, at the size its club needs; its middle stays."""
        cards, patched = panels._cards, bytearray(self.retail)
        for va, _retail, new in panels.PROGRAM.values():
            patched[self.place(va):self.place(va) + len(new)] = new
        card, scene, words = 0x3034000, 0x3027000, 0x302C000
        material, corners, middle = scene + 0x1830, scene + 0x988, (-16602, -13334)
        self.assertEqual(bytes(patched[self.place(0xE8600C):self.place(0xE8600C) + 22]), "nflShield1\0".encode("utf-16le"))
        for kind, club, uniforms, category, code, half in (
                (1, 0xB30864, (0, 3), 1, "30", 203), (1, 0xB30A58, (5, 0), 1, "20", 160), (1, 0xB30A58, (0, 2), 1, "20", 128),
                (2, 0xB30864, (0, 0), 1, "37", 137), (1, 0xB30864, (0, 0), 2, "51", 128), (1, 0xB30864, (4, 0), 4, "10", 128), (3, 0, (0, 0), 1, "00", 128)):
            with self.subTest(kind=kind, code=code, uniforms=uniforms):
                machine, seen = Machine(bytes(patched)), []
                machine.u.mem_write(card, bytes(0xF20))
                machine.set(card + 0xF18, kind)
                if club:
                    for at, value in ((card + 0x40, 1), (card + 0x10, 2), (card + 0x14, club), (club + 0x10C, words + 0x100), (club + 0x128, category)):
                        machine.set(at, value)
                    machine.u.mem_write(words + 0x100, (code + "\0").encode("utf-16-le"))
                for side in (0, 1):
                    machine.set(0xE60210 + 4 * side, uniforms[side])
                machine.u.mem_write(words, "ybestP9\0".encode("utf-16-le"))
                machine.set(material, words)
                machine.set(material + 8, 0x12345)
                for k in range(4):                                       # at another size before
                    machine.u.mem_write(corners + 6 * k, struct.pack("<3h", middle[0] + (900 if k & 1 else -900), middle[1] + (900 if k & 2 else -900), 285))
                for at in (0x1C0F20, 0x1C0E80):
                    machine.stub(at, 1, 4, lambda m, at=at: seen.append((at, m.reg(UC_X86_REG_ECX) if at == 0x1C0F20 else 0, m.reg(UC_X86_REG_EDX))))
                for _ in range(2):                                       # again and again: it never moves
                    machine.run(machine.get(0x50D650 + 12 * cards.FIELD_ROW + 4), (material,), {UC_X86_REG_ECX: card, UC_X86_REG_EDX: 5, UC_X86_REG_EBX: 11})
                    self.assertEqual((machine.reg(UC_X86_REG_ESP), machine.reg(UC_X86_REG_EBX)), (Machine.STACK + 8, 11))
                self.assertEqual(set(seen), {(0x1C0F20, card, 0) if kind != 3 else (0x1C0E80, 0, 0xE8600C)})
                self.assertEqual(machine.get(material + 8), 0x12344 if kind == 3 else 0x12345)
                self.assertEqual([struct.unpack("<3h", bytes(machine.u.mem_read(corners + 6 * k, 6))) for k in range(4)],
                                 [(middle[0] + (16 * half if k & 1 else -16 * half), middle[1] + (16 * half if k & 2 else -16 * half), 285) for k in range(4)])

    def test_the_charts_number_stands_where_retail_put_it(self) -> None:
        """Glass, rim and letters around the point retail used; its opacity, its two callers and every register stay."""
        patched = bytearray(self.retail)
        va, _retail, new = panels.PROGRAM["chart_box"]
        patched[self.place(va):self.place(va) + len(new)] = new
        spot, words, middle = 0x3034000, 0x3027000, (300.0, 200.0)
        for text, touchdowns in (("2/3", ""), ("12/17", ""), ("1/3", "1 TD")):
            boxes = {}
            for name, program in (("retail", self.retail), ("new", bytes(patched))):
                with self.subTest(text=text, touchdowns=touchdowns, program=name):
                    machine, seen, said = Machine(program), [], []
                    machine.u.mem_write(spot, struct.pack("<16f", *(float(k % 5 == 0) for k in range(16))) + bytes(0x40))
                    machine.float(spot + 0x5C, 200.5 / 255)                                    # how far it has faded in
                    for at, value in ((words, text), (words + 0x80, touchdowns)):
                        machine.u.mem_write(at, (value + "\0").encode("utf-16-le"))

                    def stack(m, count):
                        return bytes(m.u.mem_read(m.reg(UC_X86_REG_ESP) + 4, 4 * count))

                    def camera(m):
                        m.u.mem_write(struct.unpack("<I", stack(m, 1))[0], struct.pack("<4f", *middle, 0, 1))

                    def letters(m):
                        if m.reg(UC_X86_REG_EDX) in (words, words + 0x80):
                            said.append((m.reg(UC_X86_REG_EDX) - words, m.reg(UC_X86_REG_ECX) & 15))
                    machine.stub(0x2AB40, 0, 4, camera)
                    machine.stub(0x6BBE0, 0, 20, lambda m: seen.append((m.reg(UC_X86_REG_ECX), *struct.unpack("<5f", stack(m, 5)))))
                    machine.stub(0xEF850, 0x3035000, 0)
                    for at, value, pop, call in ((0x493A0, 18, 0, None), (0x49390, 18, 0, None), (0x493C0, 18, 0, None), (0x46C50, 25, 0, None),
                                                 (0xF1C90, 0, 4, None), (0x47420, 0, 0, letters), (0xF1C70, 0, 0, letters)):
                        machine.stub(at, value, pop, call) if call else machine.stub(at, value, pop)
                    registers = {UC_X86_REG_EAX: spot, UC_X86_REG_EBX: 11, UC_X86_REG_ESI: 12, UC_X86_REG_EDI: 13, UC_X86_REG_EBP: 14}
                    machine.run(va, (words, words + 0x80), registers)
                    self.assertEqual([machine.reg(r) for r in (UC_X86_REG_EBX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP)], [11, 12, 13, 14])
                    self.assertEqual(machine.reg(UC_X86_REG_ESP), Machine.STACK + 12)
                    self.assertEqual({at for at, _ in said}, {0, 0x80} if touchdowns else {0})
                    if name == "retail":
                        self.assertEqual({box[0] >> 24 for box in seen}, {200})
                    else:
                        self.assertEqual({odd for _, odd in said}, {0}, "the matrix and the font are read sixteen bytes at a time")
                        self.assertEqual(len(seen), 6 if touchdowns else 3)
                        self.assertEqual({box[0] >> 24 for box in seen}, {100, 150})               # of the spot's 200
                        self.assertEqual([box[0] & 0xFFFFFF for box in seen].count(0xA00C18), 2 if touchdowns else 0)
                    left, top = min(b[1] for b in seen), min(b[2] for b in seen)
                    boxes[name] = (left + max(b[1] + b[4] for b in seen)) / 2, (top + max(b[2] + b[5] for b in seen)) / 2
            if len(boxes) == 2:
                for old, now in zip(boxes["retail"], boxes["new"]):
                    self.assertAlmostEqual(old, now, delta=1.5)

    def test_each_number_of_a_chart_lies_on_its_own_plate(self) -> None:
        """The game's own text function runs here: it leaves the pen one line lower, and the next text started there."""
        patched = bytearray(self.retail)
        va, _retail, new = panels.PROGRAM["chart_box"]
        patched[self.place(va):self.place(va) + len(new)] = new
        spot, words, middle, one_line = 0x3034000, 0x3027000, (300.0, 200.0), 31
        for text, touchdowns in (("1/1", ""), ("12/17", ""), ("2/2", "1 TD"), ("5/8", "2 TD"), ("12/17", "3 TD"), ("10/10", "10 TD"),
                                 ("4", ""), ("14", "1 TD"), ("7", "2 TD")):
            with self.subTest(text=text, touchdowns=touchdowns):
                machine, plates, lines = Machine(bytes(patched)), [], []
                machine.u.mem_write(spot, struct.pack("<16f", *(float(k % 5 == 0) for k in range(16))) + bytes(0x40))
                machine.float(spot + 0x5C, 1.0)
                for at, value in ((words, text), (words + 0x80, touchdowns)):
                    machine.u.mem_write(at, (value + "\0").encode("utf-16-le"))

                def stack(m, form):
                    return struct.unpack(form, bytes(m.u.mem_read(m.reg(UC_X86_REG_ESP) + 4, struct.calcsize(form))))

                def draw(m):                                                             # one line, already placed
                    font = m.reg(UC_X86_REG_ECX)
                    pen = struct.unpack("<2f", bytes(m.u.mem_read(font + 0x10, 8)))
                    matrix = struct.unpack("<16f", bytes(m.u.mem_read(m.get(font + 0x60), 64)))
                    said = self.words(m, m.reg(UC_X86_REG_EAX))
                    if said:                                                             # the game ends every text with a line break
                        lines.append((said, matrix[13] + matrix[5] * pen[1]))
                machine.stub(0x2AB40, 0, 4, lambda m: m.u.mem_write(stack(m, "<I")[0], struct.pack("<4f", *middle, 0, 1)))
                machine.stub(0x6BBE0, 0, 20, lambda m: plates.append((m.reg(UC_X86_REG_ECX) & 0xFFFFFF, *stack(m, "<5f"))))
                machine.stub(0xEF850, 0x3035000, 0)
                for at, value, pop in ((0x493A0, one_line, 0), (0x49390, one_line, 0), (0x493C0, one_line, 0), (0x493E0, 10, 0), (0x46C50, 25, 0), (0xF1C90, 0, 4)):
                    machine.stub(at, value, pop)
                machine.stub(0x46DF0, 0, 0, draw)
                machine.run(va, (words, words + 0x80), {UC_X86_REG_EAX: spot})
                glass = {color: y + h / 2 for color, _x, y, _z, _w, h in plates if color != 0xD8DCE2}
                want = {text: glass[0x101317]}
                if touchdowns:
                    want[touchdowns] = glass[0xA00C18]
                    self.assertAlmostEqual(glass[0xA00C18] - glass[0x101317], 25, places=3)
                self.assertEqual([said for said, _y in lines], ([touchdowns] if touchdowns else []) + [text])
                for said, y in lines:                                                    # every text at the same height of its own plate
                    self.assertAlmostEqual(y, want[said] - 17 * .60, places=3, msg=said)

    @staticmethod
    def words(machine, at: int) -> str:
        return bytes(machine.u.mem_read(at, 64)).decode("utf-16-le", "replace").split("\0")[0].rstrip("\n")

    def test_the_lists_titles_read_the_words_the_game_writes(self) -> None:
        """"Browns Possessions", "Browns Injuries" and both clubs' names: the field the game's own function fills is the one shown."""
        import nfl2k5_playbook_position_recode as recode
        cards, fields = panels._cards, {}
        for name, va, code, words in (("possessions", 0x25FB9D, "8d484c", cards.WHEN), ("injuries", 0x25FC97, "8d4d4c", cards.WHEN),
                                      ("injury list", 0x25FE63, "8d474c", cards.WHEN), ("injury list", 0x25FE90, "8d87cc000000", cards.HEADLINE)):
            self.assertEqual(self.retail[self.place(va):self.place(va) + len(code) // 2].hex(), code)      # lea: the card's +0x4C or +0xCC
            fields.setdefault(name, set()).add(words)
        with recode.OuterImage(GAME) as archive:
            def read(name):
                outer, at = panels._place(name)
                return archive.read(archive.entries[outer].virtual_offset + at, panels.PINS[name][0])
            for name, words in fields.items():
                made = panels.compile_scene(name, read(name), read("coin toss"))
                made = made[:struct.unpack_from("<I", made, 4)[0] + 32]
                self.assertEqual({source for source in (cards.WHEN, cards.HEADLINE) if struct.pack("<I", source) in made}, words, name)

    def test_the_marks_corners_lie_where_the_program_looks(self) -> None:
        import nfl2k5_playbook_position_recode as recode
        outer, at = panels._place("coin toss")
        with recode.OuterImage(GAME) as archive:
            span = archive.read(archive.entries[outer].virtual_offset + at, panels.PINS["coin toss"][0])
        for wide in (True, False):
            resource = panels._scene(panels.compile_card(span, wide), outer)
            mark, = (row for row in resource.scene["materials"] if row["name"] == "ybestP9")
            corners = mark["record_offset"] - 0xEA8                                         # tools/message_cards/cards.s, the coin toss
            if not panels._cards.EXPLAINS:                                                  # the released layout
                self.assertEqual((resource.scene["materials"][-1], corners), (mark, 0x988))
            (x0, y0, _), (x1, _, _), _, (x3, y3, _) = [struct.unpack_from("<3h", resource.decoded, corners + 6 * k) for k in range(4)]
            self.assertEqual((x1, x3 - x0), (x3, y3 - y0))
            self.assertAlmostEqual(x3 - x0, 2 * 16 * 128, delta=20)

    def place(self, va):
        section = next(s for s in Machine(self.retail).image.sections if s.start <= va < s.end)
        return section.raw + va - section.start

    def test_stat_tables_are_near_black_with_light_text(self) -> None:
        patched = bytearray(self.retail)
        for va, _retail, new in panels.PROGRAM.values():
            patched[va - 0x10000:va - 0x10000 + len(new)] = new
        for row, plate in ((0, 0xF0090B0F), (1, 0xF0090B0F), (5, 0xF0090B0F)):
            machine = Machine(bytes(patched))
            self.assertEqual(machine.run(0x1BEE90, registers={UC_X86_REG_EAX: row}), plate)
        style = Machine.STACK + 0xA0                                                # the table's text style
        for start, stop, colour, shadow in ((0x1BF427, 0x1BF447, 0xDBC2C8CE, 0), (0x1BF453, 0x1BF47C, 0xDBFFFFFF, 1)):
            machine = Machine(bytes(patched))
            machine.set(style + 0x28, 7)
            machine.run(start, registers={UC_X86_REG_EAX: 0xDB, UC_X86_REG_ESP: Machine.STACK}, stop=stop)
            self.assertEqual((machine.get(style + 0x20), machine.get(style + 0x28)), (colour, shadow))
            self.assertEqual(machine.reg(UC_X86_REG_ESP), Machine.STACK)

    def test_every_text_source_a_card_gave_up_is_accounted_for(self) -> None:
        """A redrawn card shows every field the original showed; the few it does not are named here with what stands in their place."""
        import nfl2k5_playbook_position_recode as recode
        cards, functions, at = panels._cards, {}, self.place(0x50D40C)
        for step in (-12, 12):
            place = at if step < 0 else at + 12
            while 0x11000 < struct.unpack_from("<I", self.retail, place + 4)[0] < 0x420000:
                functions.update([struct.unpack_from("<2I", self.retail, place)])
                place += step
        self.assertEqual(len(functions), 82)
        words, second, label = {0x1C0AF0}, {0x1C0B10}, {0x1C0A90}                   # the card's +0x4C, its +0xCC, "Season"
        rank, club = {0x1C0CD0}, {0x1C0550, 0x1C05A0, 0x1C05D0}
        given_up = {
            "team": words | label,                                                 # own "heading" reads +0x4C; the word "Season" has no place yet
            "two teammates": words, "two opponents": words,                        # own "heading"
            "split screen": {0x1C09F0, 0x1C0A20},                                  # first and last name, now the full names
            "end of quarter": {0x1C07B0},                                          # the quarter, now the program "clock"
            "possessions": second, "injuries": second,                             # the game writes no second words for these two
            "player's plays": club, "photo card": club | {0x1C0A20}, "details": club,      # the club stands in its colour and mark
            "playoff race": {0x1C0610},
            "duo": rank,                                                           # its two lines without the name in front, OWN_LINE, asked for below
            "halftime best": rank, "halftime 2 best": rank,                        # "1.", "2.", "3.": fixed words, code at 0x25BF20
            "halftime table": words, "halftime 2 table": words,                    # the halftime script writes no words for this card
        }

        def sources(scene):
            scene = scene[:struct.unpack_from("<I", scene, 4)[0] + 32]
            decoded = bytes(panels._scene(scene, outer).decoded)
            count, first = struct.unpack_from("<2I", decoded, 36)
            start = 40 + first - 1
            return {word for word, in struct.iter_unpack("<I", decoded[start:start + 144 * count]) if word in functions}
        with recode.OuterImage(GAME) as archive:
            def read(name):
                outer, at = panels._place(name)
                return archive.read(archive.entries[outer].virtual_offset + at, panels.PINS[name][0])
            toss = read("coin toss")
            for name in panels.WHOLE:
                with self.subTest(card=name):
                    outer, original = panels._place(name)[0], read(name)
                    lost = {functions[word] for word in sources(original) - sources(panels.compile_scene(name, original, toss))}
                    self.assertLessEqual(lost, given_up.get(name, set()))
                    if name == "duo":
                        self.assertLessEqual({cards.cell(0, 1), *cards.OWN_LINE, *cards.LAST_NAMES}, sources(panels.compile_scene(name, original, toss)))


class SceneTests(unittest.TestCase):
    def test_the_colour_materials_use_the_names_the_game_colours(self) -> None:
        cards = panels._cards
        self.assertEqual([row[0][1:] for row in (cards.FIRST, cards.SECOND, cards.MARK1, cards.MARK2, cards.PHOTO)],
                         ["team1primary", "team2primary", "team1logo", "team2logo", "player1photo"])

    def test_no_placeholder_pin_ships(self) -> None:
        for name, (size, retail, applied) in panels.PINS.items():
            self.assertRegex(retail, r"^[0-9a-f]{64}$", name)
            self.assertRegex(applied, r"^[0-9a-f]{64}$", name)
            self.assertNotEqual(retail, applied)
            if panels._place(name)[0] in (3104, 3114):                      # a scene never leaves its slot
                self.assertLessEqual(size, {3104: panels.SLOT_SIZE, 3114: 124_160}[panels._place(name)[0]])
        self.assertEqual(set(panels.PINS), {*panels.PANELS, *panels.TINTS, *panels.SIGNS, *panels.PACKED, *panels.WHOLE})
        for name, applied in panels.PINS_4_3.items():
            self.assertRegex(applied, r"^[0-9a-f]{64}$", name)
            self.assertNotIn(applied, panels.PINS[name], name)

    def test_orange_and_gold_become_red_and_white_hot(self) -> None:
        self.assertEqual(panels._hot_red(bytes((0, 0, 0, 9))), bytes((0, 0, 0, 9)))
        for blue, green, red in ((0, 68, 180), (0, 110, 255), (4, 170, 255)):      # orange
            b, g, r, a = panels._hot_red(bytes((blue, green, red, 128)))
            self.assertTrue(r > 3 * g and r > 3 * b and a == 128, (b, g, r))
        self.assertGreater(min(panels._hot_red(bytes((120, 255, 255, 255)))), 220)   # the yellow-white core


@unittest.skipUnless(XBE.is_file(), "the private USA retail default.xbe is absent")
class TextFitTests(unittest.TestCase):
    def test_a_disc_with_the_earlier_text_fit_is_completed(self) -> None:
        from mod_editor.core import nfl2k5_b81_text_fit as fit
        self.fit, self.retail = fit, XBE.read_bytes()
        fitted, _receipt = self.fit.apply(self.retail)
        with mock.patch.object(self.fit, "XBE_LATER_SITES", ()):
            earlier, _receipt = self.fit.apply(self.retail)
        self.assertEqual(self.fit.status(earlier), "partial")
        completed, receipt = self.fit.apply(earlier)
        self.assertEqual(completed, fitted)
        self.assertEqual([site["label"] for site in receipt["sites"]], [site[0] for site in self.fit.XBE_LATER_SITES])
        with mock.patch.object(self.fit, "XBE_LATER_SITES", self.fit.XBE_LATER_SITES[:1]):
            last_release, _receipt = self.fit.apply(self.retail)
        self.assertEqual(self.fit.status(last_release), "partial")
        completed, receipt = self.fit.apply(last_release)
        self.assertEqual(completed, fitted)
        self.assertEqual([site["label"] for site in receipt["sites"]], [site[0] for site in self.fit.XBE_LATER_SITES[1:]])
        for _label, old, _new, at in self.fit.XBE_LATER_SITES:
            self.assertEqual((self.retail.count(old.encode("utf-16le")), self.retail.find(old.encode("utf-16le"))), (1, at))

    def test_no_window_of_the_practice_and_the_saves_names_the_game_of_2004(self) -> None:
        from mod_editor.core import nfl2k5_b81_text_fit as fit
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        retail = XBE.read_bytes()
        fitted, _receipt = fit.apply(retail)
        image = XbeImage(fitted)
        # (the instruction that takes the text, the text): the texts stay where the program looks for them
        for user, text in ((0x11EDAC, 0xE73040), (0x11EDF1, 0xE73270), (0x11EFB8, 0xE734AC), (0x16A1A8, 0xE81BF8), (0x16BDB1, 0xE82028)):
            self.assertEqual(int.from_bytes(image.read(user + 1, 4), "little"), text)
            words = image.read(text, 600).decode("utf-16le", "replace").split("\0")[0]
            self.assertGreater(len(words), 7)
            self.assertNotRegex(words, r"2K5|2004|VIDEOGAMES")
        # the line with the button and the title of these windows are their own texts
        for button in (0xE73010, 0xE7347C):
            self.assertEqual(image.read(button, 48).decode("utf-16le").split("\0")[0], "Press|CROSS|To Continue")
        for _label, old, new, at in fit.XBE_LATER_SITES:
            self.assertEqual(re.findall(r"\|[A-Z]+\|", old), re.findall(r"\|[A-Z]+\|", new))
            self.assertEqual(fitted[at + 2 * len(new):at + 2 * len(old) + 2], bytes(2 * (len(old) - len(new)) + 2))


@unittest.skipUnless((GAME / "vc_53450030" / "0").is_file() and XBE.is_file(), "extracted retail packs absent; set NFL2K5_GAME_DIR")
class RetailRoundTripTests(unittest.TestCase):
    def test_the_opening_films_signs_are_red_and_white(self) -> None:
        import numpy as np
        import nfl2k5_playbook_position_recode as recode
        import nfl_txtr as txtr

        def picture(span):
            chunk = txtr.parse_chunks(span, allow_trailing=True)[0]
            data = txtr.decode_chunk(span, chunk)[0]
            return np.frombuffer(txtr.texture_to_rgba(data, chunk, txtr.parse_texture(data, chunk)), np.uint8).reshape(256, 256, 4).astype(int)
        with recode.OuterImage(GAME) as archive:
            for name in panels.SIGNS:
                outer, at = panels._place(name)
                before = archive.read(archive.entries[outer].virtual_offset + at, panels.PINS[name][0])
                after = panels.compile_sign(name, before)
                self.assertEqual((panels.sha(after), after[:32]), (panels.PINS[name][2], before[:32]), name)
                old, new = picture(before), picture(after)
                self.assertGreater((old[..., 1] - old[..., 2] > 60).sum(), 9000)        # gold
                self.assertLess((new[..., 1] - new[..., 2] > 60).sum(), 120)
                self.assertGreater((new[88:169].min(axis=2) > 220).sum(), 5000)                                # the word on the band
                self.assertTrue((old[..., 3] == new[..., 3]).all())

    def test_the_replay_controls_are_one_level_bar(self) -> None:
        """The original's own corners and materials, placed anew: nothing added, nothing beside the bar, every button under its icon."""
        import nfl2k5_playbook_position_recode as recode

        def corners(resource):
            shape, = resource.scene["shapes"]
            place = struct.unpack_from("<8f", resource.decoded, shape["record_offset"])
            at = shape["vertex_streams"][0]["offset"]
            spots = [[place[k] + v * place[4 + k] / 32767 for k, v in enumerate(struct.unpack_from("<3h", resource.decoded, at + 6 * i))]
                     for i in range(shape["vertex_count"])]
            return {part["material_name"]: [spots[i] for i in sorted(set(struct.unpack_from(
                f"<{part['index_element_count']}H", resource.decoded, part["command_offset"] + 12)))] for part in resource.scene["submeshes"]}

        with recode.OuterImage(GAME) as archive:
            for name, buttons in (("replay", 10), ("replay without rewind", 9)):
                outer, at = panels._place(name)
                before = archive.read(archive.entries[outer].virtual_offset + at, panels.PINS[name][0])
                after = panels.compile_scene(name, before)
                self.assertEqual((len(after), panels.sha(after), after[:32]), (len(before), panels.PINS[name][2], before[:32]), name)
                old, new = (panels._scene(span, outer) for span in (before, after))
                rows = lambda scene: [(m["name"], m["record_offset"]) for m in scene.scene["materials"]]
                self.assertEqual((old.scene["name"], rows(old), len(old.decoded)), (new.scene["name"], rows(new), len(new.decoded)))
                shape, = old.scene["shapes"]
                mine = {i for s in shape["vertex_streams"][:2] for i in range(s["offset"], s["offset"] + s["byte_size"])}
                mine |= set(range(shape["record_offset"] + 16, shape["record_offset"] + 28)) | set(range(shape["record_offset"] + 72, shape["record_offset"] + 76))
                changed = {i for i, (a, b) in enumerate(zip(old.decoded, new.decoded)) if a != b}
                self.assertTrue(changed and changed <= mine, name)
                spots = corners(new)
                plate = spots["a_white1"]
                x0, x1, y0, y1 = (f(v[k] for v in plate) for k in (0, 1) for f in (min, max))
                self.assertAlmostEqual((x0 + x1) / 2, panels.PACKED[name]["middle"], delta=.05)
                for material in ("e_whiteCorners1", "h_shadow2", "f_buttons2", "g_buttons1"):
                    self.assertTrue(all(x0 <= x <= x1 and y0 <= y <= y1 for x, y, _z in spots[material]), (name, material))
                middles = [sorted(sum(v[0] for v in spots[m][i:i + 4]) / 4 for i in range(0, 4 * buttons, 4)) for m in ("f_buttons2", "g_buttons1")]
                self.assertEqual([len(row) for row in middles], [buttons] * 2)
                for button, icon in zip(*middles):
                    self.assertAlmostEqual(button, icon, delta=.1)
                for left, right in zip(middles[0], middles[0][1:]):
                    self.assertAlmostEqual(right - left, panels.REPLAY_STEP, delta=.1)

    def test_the_replay_icons_are_white(self) -> None:
        import nfl_txtr as txtr
        import nfl2k5_playbook_position_recode as recode
        with recode.OuterImage(GAME) as archive:
            outer, at = panels._place("replay icons")
            before = archive.read(archive.entries[outer].virtual_offset + at, panels.PINS["replay icons"][0])
        after = panels.compile_scene("replay icons", before)
        self.assertEqual((len(after), panels.sha(after), after[:32]), (len(before), panels.PINS["replay icons"][2], before[:32]))
        old, new = (txtr.decode_chunk(span, txtr.parse_chunks(span, allow_trailing=True)[0])[0] for span in (before, after))
        self.assertEqual(old[:-1024], new[:-1024])                                                       # only its colours
        for i in range(len(old) - 1024, len(old), 4):
            self.assertEqual((new[i], new[i], new[i + 3]), (new[i + 1], new[i + 2], old[i + 3]))

    def test_apply_and_revert_change_only_the_scenes_and_the_program_edits(self) -> None:
        import nfl2k5_playbook_position_recode as recode
        from nfl2k5_xiso_fixture import SyntheticXiso
        from nfl_outer import ALIGNMENT, HEADER_SIZE, align_up
        with recode.OuterImage(GAME) as archive:
            real_files = {}
            for index in {panels._place(name)[0] for name in panels.PINS}:
                entry = archive.entries[index]
                real_files[index] = (entry.name_id, archive.read(entry.virtual_offset, entry.size))
        with tempfile.TemporaryDirectory(prefix="espn-panels-") as raw:
            root = Path(raw)
            entries = [real_files[i] if i in real_files else (0x1000 + i, bytes((i % 251,)) * 16) for i in range(3115)]
            need = align_up(HEADER_SIZE + 12 * len(entries)) + sum(align_up(len(p)) for _n, p in entries)
            disc = SyntheticXiso(root / "disc", entries, pack_sizes=(align_up(need) + ALIGNMENT,), pack_sectors=(64,))
            source, target = root / "source.iso", root / "target.iso"
            shutil.copyfile(disc.path, source)
            install_program(source, XBE.read_bytes())
            shutil.copyfile(source, target)
            before = target.read_bytes()
            self.assertEqual(panels.image_status(target), "retail")
            receipt = panels.apply_to_image(target)
            after = target.read_bytes()
            self.assertEqual((receipt["state"], len(receipt["panels"])), ("applied", len(panels.PINS)))
            self.assertEqual([row["changed"] for row in receipt["program_edits"]], [True] * len(panels.PROGRAM) + [False] * len(panels.SEVEN))      # six rows: the original's
            self.assertEqual(receipt["playoff_race_clubs"], 6)
            self.assertEqual(panels.image_status(target), "applied")
            # The scorebar's own check of gamedata.iff accepts every restyled scene, alone and all together, and nothing else that is new.
            from mod_editor.core import nfl2k5_scorebug_sprite as sprite
            retail, every = bytes(real_files[346][1]), bytearray(real_files[346][1])
            for name, at, size, *_pins in sprite.POP_UP_SPANS:
                made = panels.compile_scene(name, retail[at:at + size], retail[0x56050:0x56050 + 7968])
                hud = bytearray(retail)
                hud[at:at + size] = every[at:at + size] = made
                self.assertEqual(sprite.hud_espn_marks(bytes(hud))[name], "applied", name)
                hud[at + size - 1] ^= 1
                self.assertIsNone(sprite.hud_espn_marks(bytes(hud)), name)
            states = sprite.hud_espn_marks(bytes(every))
            self.assertEqual({"applied"}, {states[row[0]] for row in sprite.POP_UP_SPANS})
            self.assertEqual(len(after), len(before))
            changed = [i for i in range(0, len(before), 4096) if before[i:i + 4096] != after[i:i + 4096]]
            # the small scenes in whole, colours only in the others, a page or two for each part of the program, one header page
            whole = sum(panels.PINS[name][0] // 4096 + 2 for name in (*panels.PANELS, *panels.SIGNS, *panels.PACKED, *panels.WHOLE))
            self.assertLessEqual(len(changed), whole + 4 * len(panels.TINTS) + 2 * len(panels.PROGRAM) + 1)
            again = panels.apply_to_image(target)
            self.assertEqual((again["panels"], [row["changed"] for row in again["program_edits"]]), ([], [False] * len(panels.PROGRAM | panels.SEVEN)))
            self.assertEqual(target.read_bytes(), after)
            # Modern jersey numbers takes the call of the number cell through its own page: still this restyle, and it stays.
            from mod_editor.core import nfl2k5_modern_numbers as numbers, nfl2k5_xbe_space as space
            va = panels.PROGRAM["position_number"][0]
            site, plain, theirs = next(row[1:] for row in numbers.list_sites(space.MODERN_NUMBERS_VA) if va <= row[1] < va + 64)

            def cell(old, new):
                with open(target, "r+b") as stream:
                    program = panels._Program(stream)
                    now = program._raw("position_number")
                    self.assertEqual(now[site - va:site - va + 5], old)
                    section, at, _size = program.parts["position_number"]
                    section["body"][at + site - va:at + site - va + 5] = new
                    os.pwrite(program.fd, new, section["at"] + at + site - va)
                    os.pwrite(program.fd, program._hashed(section), section["digest_at"])

            cell(plain, theirs)
            self.assertEqual(panels.image_status(target), "applied")
            wrapped = target.read_bytes()
            panels.apply_to_image(target)
            self.assertEqual(target.read_bytes(), wrapped)
            panels.revert_image(target, source)
            self.assertEqual(panels.image_status(target), "retail")
            panels.apply_to_image(target)
            self.assertEqual(target.read_bytes(), wrapped)
            for other in (plain[:4] + bytes((plain[4] ^ 1,)), theirs[:1] + bytes((theirs[1] ^ 1,)) + theirs[2:]):
                cell(theirs, other)                                                 # any other call there is foreign
                self.assertEqual(panels.image_status(target), "foreign")
                cell(other, theirs)
            cell(theirs, plain)
            self.assertEqual(target.read_bytes(), after)
            # The 14-team playoffs, which the season's step brings before this one: seven rows, in the drawing and in the program.
            from mod_editor.core import nfl2k5_playoffs14 as playoffs

            def seeding(data):
                with open(target, "r+b") as stream:
                    section, at, size = panels._Program(stream).seeding
                    was = bytes(section["body"][at:at + size])
                    section["body"][at:at + size] = data
                    os.pwrite(stream.fileno(), data, section["at"] + at)
                    os.pwrite(stream.fileno(), panels._Program._hashed(section), section["digest_at"])
                    return was

            panels.revert_image(target, source)
            six = seeding(playoffs.seed_fn_bytes())
            fourteen = target.read_bytes()
            self.assertEqual(panels.image_status(target), "retail")
            for wide in (True, False):
                self.assertEqual(panels.apply_to_image(target, widescreen=wide)["playoff_race_clubs"], 7)
                self.assertEqual(panels.image_status(target), "applied")
                done = target.read_bytes()
                panels.apply_to_image(target, widescreen=wide)
                self.assertEqual(target.read_bytes(), done)
                panels.revert_image(target, source)
                self.assertEqual(target.read_bytes(), fourteen)
            panels.apply_to_image(target)
            with open(target, "r+b") as stream:                                     # the drawing for seven with the original's program
                program = panels._Program(stream)
                for name, (_va, old, _new) in panels._cards.RACE_SEVEN.items():
                    program.write(name, old)
            self.assertEqual(panels.image_status(target), "mixed")
            panels.apply_to_image(target)                                           # is brought up to date
            self.assertEqual(panels.image_status(target), "applied")
            panels.revert_image(target, source)
            seeding(six)
            self.assertEqual(target.read_bytes(), before)
            # pop-ups that were there first keep their six rows when the seeding comes later
            panels.apply_to_image(target)
            seeding(playoffs.seed_fn_bytes())
            self.assertEqual((panels.apply_to_image(target)["playoff_race_clubs"], panels.image_status(target)), (6, "applied"))
            seeding(six)
            self.assertEqual(target.read_bytes(), after)
            # A failure while writing the program puts every byte back.
            panels.revert_image(target, source)
            self.assertEqual(target.read_bytes(), before)
            real = panels._Program.write

            def fail(program, name, data):
                if name == "replay_name" and data == panels._replay_name():
                    raise OSError("disk full")
                return real(program, name, data)
            with mock.patch.object(panels._Program, "write", fail), self.assertRaises(OSError):
                panels.apply_to_image(target)
            self.assertEqual(target.read_bytes(), before)
            # Foreign bytes in either program edit refuse before anything is written.
            with open(target, "rb") as stream:
                section, inside, _size = panels._Program(stream).parts["replay_name"]
            foreign = bytearray(before)
            foreign[section["at"] + inside] ^= 1
            target.write_bytes(foreign)
            self.assertEqual(panels.image_status(target), "foreign")
            with self.assertRaises(panels.EspnPanelError):
                panels.apply_to_image(target)
            self.assertEqual(target.read_bytes(), foreign)


def install_program(path: Path, program: bytes) -> None:
    """Append ``program`` as the disc's default.xbe: point its directory record at new sectors at the end."""
    from mod_editor.core import nfl2k5_scorebug_ingame as ingame
    with open(path, "r+b") as stream:
        entries, _ = ingame.layout.xc.parse_xdvdfs(stream.fileno(), os.fstat(stream.fileno()).st_size)
        entry = entries["default.xbe"]
        data = path.read_bytes()
        record = struct.pack("<II", entry.sector, entry.size)
        at = data.index(record)
        assert data.count(record) == 1
        stream.seek(0, 2)
        end = (stream.tell() + 2047) & ~2047
        stream.truncate(end)
        stream.seek(end)
        stream.write(program.ljust((len(program) + 2047) & ~2047, b"\0"))
        stream.seek(at)
        stream.write(struct.pack("<II", (end - entry.base_offset) // 2048, len(program)))


if __name__ == "__main__":
    unittest.main()
