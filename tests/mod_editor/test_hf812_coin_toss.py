"""Hotfix 81.2: each team kicks off exactly one half, and every card of the coin toss says what an answer gives.

The rule is played through the game's own code (Unicorn): who won, who plays, every answer, every mode, both kickoffs.
Three programs: with the computer's deferral and the words (Full), the words alone (LITE), the deferral alone (an option set
that leaves the words out); each of them with the ESPN card's own question too."""
from pathlib import Path
import base64
import importlib.util
import itertools
import os
import struct
import sys
import unittest
from unittest import mock
import zlib

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe
from tests.nfl2k5_b69_rules_native import Machine, uc
import nfl2k5_playbook_position_recode as recode
from mod_editor import core
from mod_editor.core import build_choices
from mod_editor.core import nfl2k5_coin_defer as coin
from mod_editor.core import nfl2k5_coin_toss as toss
from mod_editor.core import nfl2k5_espn_cards as cards
from mod_editor.core import nfl2k5_espn_cards_b811 as released
from mod_editor.core import nfl2k5_espn_panels as panels
from mod_editor.core import nfl2k5_rdata_sites as rdata
from mod_editor.core import nfl2k5_rules_patch as common
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

GAME = Path(os.environ.get("NFL2K5_GAME_DIR", str(ROOT / "extracted" / "ESPN NFL 2K5 (USA)")))
POPUP, MODE, PERIOD, PHASE, POSSESSION, FLAGS = 0xC38268, 0xE5FF80, 0xE602C4, 0xE602B4, 0xE60280, 0xE602FC
TITLE, LINE, SECOND, AFTER = POPUP + 0x4C, POPUP + 0xCC, POPUP + 0x23C, 0xC3917C
SHOW = 0x8ACF0                                # hands the pop-up to the screen, which draws its own copy
DEFERS, RECEIVES = 0, 16                      # the computer's draw: 0 to 14 of 17 defer
DEFER_ROWS = [["Defer", "You kick off now. Your ball after halftime."], ["Receive", "Your ball first. Theirs after halftime."]]


def with_card(payload):
    rows = [(name, va, XbeImage(payload).read(va, len(new)), new) for name, (va, _digest, new) in cards.program().items()
            if 0x25DFE0 <= va < 0x25E1C0]
    return rdata.apply(payload, rows, "nfl2k5_espn_cards")[0]


class Toss(Machine):
    """One game's toss, played to the kickoff. ``shown``: each pop-up as the screen got it."""
    def __init__(self, payload, people=(1,), outcome=0, draw=DEFERS, mode=4, period=0):
        super().__init__(payload)
        self.people, self.shown, self.asked = people, [], []
        self.uc.hook_add(uc.UC_HOOK_CODE, lambda *_: self.shown.append(self.card()), begin=SHOW, end=SHOW)
        self.put(MODE, mode)
        self.toss(outcome=outcome, draw=draw, human_side=people[0] if people else 0, other_controllers=people[1:], period=period)

    def rows(self):
        return [[self.text(self.MENU + 0x10 + 0x228 * row + 0x88 * cell)
                 for cell in range(self.get(self.MENU + 0x230 + 0x228 * row))] for row in range(self.get(self.MENU + 8))]

    def card(self):
        question = self.get(self.MENU) == 2 and self.get(self.MENU + 8) == 2
        return dict(title=self.text(TITLE), line=self.text(LINE), rows=self.rows() if question else None,
                    # the ESPN card's own line; without the card a menu of one row
                    second=None if question else self.text(self.MENU + 0x10 if self.get(self.MENU) else SECOND))

    def play(self, *answers):
        """A person's answers in order (1 after the last); the computer takes the row its menu starts on."""
        answers = list(answers)
        for _ in range(8):
            if self.get(PHASE) == 2:
                return self
            if self.get(self.MENU) == 2 and self.get(self.MENU + 8) == 2:
                side = self.get(self.MENU + 0x45C)
                person = side in self.people
                self.asked += [(side, self.card())] if person else []
                self.choose_row((answers.pop(0) if answers else 1) if person else self.get(self.MENU + 0x460))
            else:
                self.run(self.get(AFTER), count=200000)
        raise AssertionError("no kickoff")

    def kicks(self):
        return self.get(POSSESSION)


@unittest.skipUnless(uc is not None, "Unicorn required for bounded native rule execution")
class OneKickoffEach(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.lite = toss.apply(cls.retail)[0]
        cls.full = toss.apply(coin.apply(cls.retail)[0])[0]
        cls.programs = {"Full": with_card(cls.full), "Full without the card": cls.full, "LITE": with_card(cls.lite),
                        "the words alone": cls.lite, "the deferral alone": coin.apply(cls.retail)[0], "2004": cls.retail}

    def both_halves(self, game):
        first = game.kicks()
        game.next_half()
        self.assertEqual((game.get(PERIOD), game.get(PHASE)), (3, 2))
        return first, game.kicks()

    def test_each_team_kicks_off_one_half_whoever_plays_wins_or_chooses(self):
        for (name, payload), people, outcome, draw, answer in itertools.product(
                self.programs.items(), ((1,), (2,), (1, 2), ()), (0, 1), (DEFERS, RECEIVES), (0, 1)):
            asked = people and (len(people) == 2 or people[0] == 2 - outcome)
            if answer and not asked or draw and asked:
                continue                                       # nobody gives this answer; the computer draws nothing
            with self.subTest(program=name, people=people, winner="home" if outcome else "away", draw=draw, answer=answer):
                game = Toss(payload, people, outcome, draw).play(answer, outcome, answer)
                self.assertEqual(sorted(self.both_halves(game)), [game.HOME, game.AWAY])

    def test_every_mode_and_a_moment(self):
        for (name, payload), mode, people, outcome, draw, answer in itertools.product(
                [(name, self.programs[name]) for name in ("Full", "LITE")], (5, 6, 7, 8), ((1,), (2,)), (0, 1), (DEFERS, RECEIVES), (0, 1)):
            asked = people[0] == 2 - outcome
            if answer and not asked or draw and asked:
                continue
            with self.subTest(program=name, mode=mode, people=people, winner=outcome, draw=draw, answer=answer):
                game = Toss(payload, people, outcome, draw, mode=mode).play(answer, 0)
                self.assertEqual(sorted(self.both_halves(game)), [game.HOME, game.AWAY])

    def test_a_person_who_defers_has_the_second_half(self):
        for name, side in itertools.product(("Full", "LITE", "the deferral alone"), (1, 2)):
            with self.subTest(program=name, side=side):
                game = Toss(self.programs[name], (side,), outcome=side == 1).play(0, 0)
                mine = game.HOME if side == 1 else game.AWAY
                first, second = self.both_halves(game)
                self.assertEqual((first, second), (mine, game.get(mine)))

    def test_a_computer_that_defers_asks_the_person_nothing_about_the_ball(self):
        for name, side in itertools.product(("Full", "the deferral alone"), (1, 2)):
            with self.subTest(program=name, side=side):
                game = Toss(self.programs[name], (side,), outcome=side == 2, draw=DEFERS).play()
                mine = game.HOME if side == 1 else game.AWAY
                self.assertEqual([rows["rows"] for _side, rows in game.asked if rows["rows"][0][0] in ("Kick", "Defer")], [])
                first, second = self.both_halves(game)
                self.assertEqual((first, second), (game.get(mine), mine))

    def test_the_released_programs_wrong_case_and_its_repair_in_place(self):
        """v0.10.1: the computer defers, asks the person, he answers Kick: he kicks off twice. Eight players reported it."""
        fresh = coin.apply(self.retail)[0]
        places = common.allocations(fresh, coin)
        code, _sites = coin.previous(places)[2]
        before = space.install_code(fresh, coin.OWNER, code, previous=coin.code_for(places))[0]
        self.assertEqual(coin.status(before), "previous")
        for side in (1, 2):
            game = Toss(before, (side,), outcome=side == 2, draw=DEFERS).play(0, 0)
            first, second = self.both_halves(game)
            self.assertEqual(first, second)
        self.assertEqual(coin.apply(before)[0], fresh)

    def test_overtime_gives_the_first_ball_as_chosen(self):
        for name, side, answer in itertools.product(("Full", "LITE", "2004"), (1, 2), (0, 1)):
            with self.subTest(program=name, side=side, answer=answer):
                game = Toss(self.programs[name], (side,), outcome=side == 1, period=4).play(answer, 0)
                mine = game.HOME if side == 1 else game.AWAY
                self.assertEqual(game.kicks(), game.get(mine) if answer else mine)
                self.assertEqual(game.get(FLAGS) >> 31, 0)


@unittest.skipUnless(uc is not None, "Unicorn required for bounded native rule execution")
class WordsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OneKickoffEach.setUpClass.__func__(cls)
        cls.edition = {name: cls.programs[name] for name in ("Full", "Full without the card", "LITE", "the words alone")}

    def test_the_winners_two_answers_say_what_they_give_on_the_screen(self):
        """Read at the call that hands the card to the screen: words added later are in memory but nobody sees them."""
        for (name, payload), side in itertools.product(self.edition.items(), (1, 2)):
            with self.subTest(program=name, side=side):
                game = Toss(payload, (side,), outcome=side == 1)
                self.assertEqual(game.shown[-1], dict(title="Coin Toss", line="You won the toss", rows=DEFER_ROWS, second=None))
                self.assertEqual(game.card(), game.shown[-1])
                self.assertNotIn("Kick", [row[0] for row in game.rows()])

    def test_the_computers_answer_says_what_it_means_for_the_person(self):
        for name, side in itertools.product(("Full", "Full without the card"), (1, 2)):
            club = "Home" if side == 2 else "Away"
            for draw, line, second in ((DEFERS, club + " deferred", "You get the ball first. They get it after halftime."),
                                       (RECEIVES, club + " will receive", "You get the ball after halftime.")):
                with self.subTest(program=name, side=side, draw=draw):
                    game = Toss(self.programs[name], (side,), outcome=side == 2, draw=draw).play()
                    told = [(card["line"], card["second"]) for card in game.shown]
                    self.assertIn((line, second), told)

    def test_two_people_both_read_the_result_with_the_clubs_names(self):
        for name, outcome, answer in itertools.product(self.edition, (0, 1), (0, 1)):
            winner, loser = ("Home", "Away") if outcome else ("Away", "Home")
            with self.subTest(program=name, winner=winner, answer=answer):
                game = Toss(self.programs[name], (1, 2), outcome).play(answer, 0)
                line = winner + (" will receive" if answer else " deferred")
                first, then = (winner, loser) if answer else (loser, winner)
                self.assertIn((line, f"{first} get the ball first, {then} after halftime."),
                              [(card["line"], card["second"]) for card in game.shown])

    def test_the_second_half_starts_as_in_2004_without_a_card(self):
        """The kickoff's play menu is open by then, and a card queued at that moment was never seen."""
        retail = XbeImage(self.retail).read(0xB894B, 5)
        for name, people, outcome, answer in itertools.product(self.edition, ((1,), (2,), (1, 2), ()), (0, 1), (0, 1)):
            with self.subTest(program=name, people=people, winner=outcome, answer=answer):
                self.assertEqual(XbeImage(self.programs[name]).read(0xB894B, 5), retail)
                game = Toss(self.programs[name], people, outcome).play(answer, outcome, answer)
                game.shown.clear()
                game.next_half()
                self.assertEqual((game.get(PERIOD), game.get(PHASE), game.shown), (3, 2, []))

    def test_the_word_of_the_last_game_is_cleared(self):
        game = Toss(self.programs["Full"], (1,), outcome=1).play(0, 0)
        self.assertEqual(game.get(FLAGS) >> 31, 1)
        game.run(0x55DD0, count=5_000_000)                    # the next game's own reset
        self.assertEqual(game.get(FLAGS) >> 31, 0)

    def test_overtime_never_speaks_of_halftime_or_deferring(self):
        for name, side in itertools.product(self.edition, (1, 2)):
            with self.subTest(program=name, side=side):
                game = Toss(self.programs[name], (side,), outcome=side == 1, period=4)
                sudden = XbeImage(self.programs[name]).read(0xA130F, 1) == b"\xa1"
                self.assertEqual(game.shown[-1]["rows"],
                                 [["Kick off", "They get the ball first." + ("" if sudden else " You get it next.")],
                                  ["Receive", "You get the ball first." + ("" if sudden else " They get it next.")]])
                game.play(0, 0)
                for card in game.shown:
                    self.assertNotIn("halftime", str(card))
                    self.assertNotIn("efer", str(card))

    def test_overtime_where_both_teams_get_the_ball(self):
        both = rdata.apply(self.programs["LITE"], [("rule", 0xA130F, b"\xa1", b"\xe9")], "test")[0]
        for mode, more in ((7, True), (6, True), (8, False)):       # a moment plays by its season's rule
            game = Toss(both, (1,), outcome=1, period=4, mode=mode)
            self.assertEqual([row[1] for row in game.shown[-1]["rows"]],
                             ["They get the ball first." + " You get it next." * more, "You get the ball first." + " They get it next." * more])

    def test_the_coins_and_the_goals_questions_keep_their_rows(self):
        game = Toss(self.programs["Full"], (1,), outcome=1).play(0, 0)
        goal = [card for _side, card in game.asked if card["rows"][0][0].startswith("North")]
        self.assertEqual(len(goal), 1)
        self.assertEqual([len(row) for row in goal[0]["rows"]], [1, 1])


class ProgramTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()

    def test_the_sites_are_the_originals_apart_and_reversible(self):
        rows = toss.sites()
        image = XbeImage(self.retail)
        for name, va, before, after in rows:
            self.assertEqual(image.read(va, len(before)), before, name)
            self.assertEqual(len(before), len(after), name)
        spans = sorted((va, va + len(before)) for _name, va, before, _after in rows)
        self.assertTrue(all(left[1] <= right[0] for left, right in zip(spans, spans[1:])))
        done, receipt = toss.apply(self.retail)
        self.assertEqual((toss.status(self.retail), toss.status(done), receipt["reservations"]), ("retail", "applied", []))
        self.assertEqual((len(done), toss.apply(done)[0]), (len(self.retail), done))

    def test_any_order_with_the_deferral_gives_the_same_program(self):
        one, two = toss.apply(coin.apply(self.retail)[0])[0], coin.apply(toss.apply(self.retail)[0])[0]
        self.assertEqual(one, two)
        self.assertEqual((coin.status(one), toss.status(one), coin.verify(one)["status"]), ("applied", "applied", "applied"))
        other = rdata.apply(one, [("other", toss.SHOW_CALL, XbeImage(one).read(toss.SHOW_CALL, 5), b"\x90" * 5)], "test")[0]
        self.assertEqual((coin.status(other), toss.status(other)), ("foreign", "foreign"))

    def test_the_words_fit_what_the_game_copies(self):
        for text in (*(cell for row in DEFER_ROWS for cell in row), "You get the ball first. They get it after halftime.",
                     "Buccaneers get the ball first, Commanders after halftime."):
            self.assertLessEqual(len(text), 63, text)

    def test_the_assembly_is_the_shipped_code(self):
        import importlib.util
        import shutil
        if not shutil.which("as") or not shutil.which("ld"):
            self.skipTest("GNU assembler required")
        spec = importlib.util.spec_from_file_location("coin_toss_build", ROOT / "tools/coin_toss/build.py")
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        self.assertEqual(build.text(), (ROOT / "mod_editor/core/nfl2k5_coin_toss_code.py").read_text())


def card_form(new_layout):
    """The pop-ups' two writers as they are with build_choices.COIN_CARD_2026 on or off, whatever this release has chosen."""
    found = []
    with mock.patch.object(build_choices, "COIN_CARD_2026", new_layout), \
            mock.patch.object(core, "nfl2k5_espn_cards", cards), mock.patch.dict(sys.modules):
        for name in ("nfl2k5_espn_cards", "nfl2k5_espn_panels"):
            spec = importlib.util.spec_from_file_location(f"mod_editor.core.{name}", ROOT / f"mod_editor/core/{name}.py")
            module = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            core.nfl2k5_espn_cards = module if name == "nfl2k5_espn_cards" else core.nfl2k5_espn_cards
            found.append(module)
    return found


@unittest.skipUnless((GAME / "vc_53450030" / "0").is_file(), "private extracted USA archive index is absent")
class ReleasedCardTests(unittest.TestCase):
    """A disc of v0.10 or v0.10.1 has the coin toss card that could not explain its answers; it becomes this version's in place.
    One line (build_choices.COIN_CARD_2026) gives the released card back, byte for byte; the rule and the words stay."""
    @classmethod
    def setUpClass(cls):
        cls.outer, at = panels._place(panels.CARD)
        with recode.OuterImage(GAME) as archive:
            cls.span = archive.read(archive.entries[cls.outer].virtual_offset + at, panels.PINS[panels.CARD][0])

    def scene(self, writer, wide):
        return writer.card_scene(self.span, self.span, lambda data: panels._scene(data, self.outer), wide)

    def test_the_released_card_becomes_this_versions_for_both_shapes(self):
        writer, lists = card_form(True)
        self.assertEqual(len(released.SCENES), 2)
        for (before, (after, mask)), wide in zip(released.SCENES.items(), (True, False)):
            scene = self.scene(writer, wide)
            self.assertEqual(panels.sha(scene), after)
            self.assertEqual(after, lists.PINS[panels.CARD][2] if wide else lists.PINS_4_3[panels.CARD])
            old = bytes(a ^ b for a, b in zip(scene, zlib.decompress(base64.b85decode(mask))))
            self.assertEqual(panels.sha(old), before)
            self.assertEqual(released.renewed(old), scene)

    def test_one_line_gives_the_released_card_back(self):
        (writer, lists), (new, new_lists) = card_form(False), card_form(True)
        for before, wide in zip(released.SCENES, (True, False)):
            self.assertEqual(panels.sha(self.scene(writer, wide)), before)
            self.assertEqual(before, lists.PINS[panels.CARD][2] if wide else lists.PINS_4_3[panels.CARD])
        old, now = writer.program(), new.program()
        self.assertEqual({name: panels.sha(old[name][2]) for name in now if old[name] != now[name]}, released.PROGRAM)
        self.assertEqual({name for name in new_lists.PINS if lists.PINS[name] != new_lists.PINS[name]}, {panels.CARD})
        self.assertEqual({name for name in new_lists.PINS_4_3 if lists.PINS_4_3[name] != new_lists.PINS_4_3[name]}, {panels.CARD})

    def test_this_release_has_one_of_the_two(self):
        writer, lists = card_form(build_choices.COIN_CARD_2026)
        self.assertEqual(panels.PINS, lists.PINS)
        self.assertEqual(panels.PINS_4_3, lists.PINS_4_3)
        self.assertEqual(panels.PROGRAM, lists.PROGRAM)
        for wide in (True, False):
            self.assertEqual(self.scene(cards, wide), self.scene(writer, wide))

    def test_the_program_finds_the_marks_corners_in_the_scene(self):
        """It sets the club's mark to its size at a fixed distance from the layer's record; elsewhere it would write over the scene."""
        code = panels.MESSAGES["ruling_message"]
        at = code.index(bytes.fromhex("8db2"))                # lea esi, [edx - distance]
        distance = -struct.unpack_from("<i", code, at + 2)[0]
        self.assertEqual(distance, cards.SIZED_AT)
        outer, place = panels._place(panels.CARD)
        with recode.OuterImage(GAME) as archive:
            span = archive.read(archive.entries[outer].virtual_offset + place, panels.PINS[panels.CARD][0])
        for wide in (True, False):
            scene = cards.card_scene(span, span, lambda data: panels._scene(data, outer), wide)
            record = next(row["record_offset"] for row in panels._scene(scene, outer).scene["materials"] if row["name"] == "ybestP9")
            corners = [struct.unpack_from("<3h", scene, 32 + record - distance + 6 * index) for index in range(4)]
            (x0, y0, _), (x1, y1, _) = corners[0], corners[3]
            self.assertEqual([corner[:2] for corner in corners], [(x0, y0), (x1, y0), (x0, y1), (x1, y1)])
            side = round(cards.MARK_SIZE / 345 * 32767)
            self.assertLessEqual(abs(x1 - x0 - side), 1)
            self.assertLessEqual(abs(y1 - y0 - side), 1)
            self.assertLessEqual(abs((x0 + x1) / 2 - (cards.EDGES[wide][0] + 33) / 345 * 32767), 1)


if __name__ == "__main__":
    unittest.main()
