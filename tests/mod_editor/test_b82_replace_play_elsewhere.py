"""Create a Play, last page: a play that takes an old one's place stands in every formation that listed the old one.

An own formation starts with the list of the formation it is made from, so "Replace" always touched that one too. From
there a Gun play's quarterback, under center, threw without dropping back, and a second back's run went to a man who was
split wide. Now the page adds the play as new while there is room, offers only old plays the new one can stand in for
everywhere, and names the other formations. Two added plays or formations also keep their own lists."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_play_library as lib
from mod_editor.core import nfl2k5_playbook_inspector as insp
from mod_editor.core.nfl2k5_formation_play_writer import (
    FormationCreateRequest, FormationLinkRequest, PlayCreateRequest, compile_formation_play_creations)
from mod_editor.gui import create_play_wizard_qt as wizard
from mod_editor.studio.session import StudioSession

YD = lib.YD
DISC = Path(os.environ.get("NFL2K5_RETAIL_XISO", ""))
XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE") or ROOT / "extracted/ESPN NFL 2K5 (USA)/default.xbe")


def line_up(name="Pistol Ace", **moved) -> wizard.LineUp:
    """A template's men, slot by slot; moved = slot number (s10) to a place in yards."""
    men = sorted(enumerate(lib.FORMATION_TEMPLATES[name][1]), key=lambda row: (row[1].kind != lib.QB, row[0]))
    kinds = [man.kind for _n, man in men]
    spots = [(man.x * YD, man.z * YD) for _n, man in men]
    for slot, (x, z) in moved.items():
        spots[int(slot[1:])] = (x * YD, z * YD)
    return wizard.LineUp(name, kinds, spots, set())


def slot_of(up: wizard.LineUp, kind: int) -> int:
    return up.kinds.index(kind)


def chains(qb, **men) -> list:
    rows = [[lib.start(4)] for _ in range(11)]
    rows[0] = [lib.start(4), *qb]
    for slot, nodes in men.items():
        rows[int(slot[1:])] = [lib.start(4), *nodes]
    return rows


GUN_DROP = [(0x04, [0, 0.0, -1.0 * YD, 0]), (0x06, [0, 1, 4, 2, 3, 0.0])]
CENTER_DROP = [(0x04, [0, 0.0, -5.0 * YD, 0]), (0x06, [0, 1, 4, 2, 3, 0.0])]
RUN = [(0x15, [0, 0.0, 5.0 * YD, 2, 15, 0, 0])]


class RunsRightFrom(unittest.TestCase):
    def setUp(self):
        self.gun = line_up()
        self.back = slot_of(self.gun, lib.HB)
        self.center = line_up(s0=(0, -2))

    def test_a_gun_drop_is_no_drop_under_center(self):
        self.assertFalse(wizard.runs_right_from(chains(GUN_DROP), self.gun, self.center))
        self.assertTrue(wizard.runs_right_from(chains(GUN_DROP), self.gun, line_up(s0=(0, -5))))
        self.assertTrue(wizard.runs_right_from(chains(CENTER_DROP), self.center, self.gun))

    def test_a_runner_must_be_in_the_backfield_there(self):
        play = chains([(0x13, [self.back, 0])], **{f"s{self.back}": RUN})
        self.assertTrue(wizard.runs_right_from(play, self.gun, self.center))
        self.assertTrue(wizard.runs_right_from(play, self.gun, line_up(**{f"s{self.back}": (2, -5)})))
        self.assertFalse(wizard.runs_right_from(play, self.gun, line_up(**{f"s{self.back}": (15, 0)})))

    def test_a_keeper_needs_the_same_place(self):
        self.assertFalse(wizard.runs_right_from(chains(RUN), self.gun, self.center))
        self.assertTrue(wizard.runs_right_from(chains(RUN), self.gun, line_up(s0=(0, -5))))

    def test_a_direct_snap_stays_in_the_gun(self):
        play = chains([], s3=[(0x02, [self.back])], **{f"s{self.back}": RUN})
        self.assertFalse(wizard.runs_right_from(play, self.gun, self.center), "the center would snap past him")
        self.assertTrue(wizard.runs_right_from(play, self.gun, line_up(s0=(0, -5))))
        self.assertTrue(wizard.runs_right_from(chains(CENTER_DROP, s3=[(0x02, [0])]), self.gun, self.center), "an ordinary snap")

    def test_a_screen_keeps_its_receiver_on_the_blockers_side(self):
        for screen, kind in (("WR Screen", lib.WR), ("TE Screen", lib.TE), ("HB Screen", lib.HB)):
            with self.subTest(screen=screen):
                spec = lib.PlaySpec("", "pass", [tuple(int(v) for v in spot) for spot in self.gun.positions], list(self.gun.kinds), {})
                spec.screen = lib.ScreenPreset(lib.SCREEN_CONCEPTS[screen], next(
                    s for s in range(6, 11) if self.gun.kinds[s] == kind or kind == lib.WR and s in (7, 8)))
                lib.default_assignments(spec, concept=screen)
                play, slot = lib.build_chains(spec), spec.screen.receiver_slot
                x, z = (v / YD for v in self.gun.positions[slot])
                self.assertTrue(wizard.runs_right_from(play, self.gun, line_up()))
                self.assertFalse(wizard.runs_right_from(play, self.gun, line_up(**{f"s{slot}": (-x or 4, z)})))

    def test_a_back_keeps_his_side_and_a_receiver_may_stand_anywhere(self):
        route = lib.route_chain("Flat", 6, 1)[1:]
        play = chains(GUN_DROP, **{f"s{self.back}": route})
        self.assertTrue(wizard.runs_right_from(play, self.gun, line_up(**{f"s{self.back}": (-3, -5)})))
        self.assertFalse(wizard.runs_right_from(play, self.gun, line_up(**{f"s{self.back}": (3, -5)})))
        wide = slot_of(self.gun, lib.WR)
        x, z = (v / YD for v in self.gun.positions[wide])
        self.assertTrue(wizard.runs_right_from(chains(GUN_DROP, **{f"s{wide}": route}), self.gun, line_up(**{f"s{wide}": (-x, z)})))
        self.assertFalse(wizard.runs_right_from(chains(GUN_DROP, **{f"s{wide}": [(0x18, [0, 0.0])]}), self.gun,
                                                line_up(**{f"s{wide}": (-x, z)})), "a man in motion")

    def test_names_in_words(self):
        self.assertEqual([wizard.names_in_words(list(n)) for n in ("A", "AB", "ABC", "ABCDE")],
                         ["A", "A and B", "A, B and C", "A, B, C and 2 more"])


@unittest.skipUnless(DISC.is_file(), "needs the original disc")
class OnTheOriginalBooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        from mod_editor.core import mod_build
        cls.app = QApplication.instance() or QApplication([])
        cls.books = {}
        for raw in mod_build._gadget_resources(DISC).values():
            book = insp.parse_playbook_resource(bytes(raw), asset_id="book")
            if len(lib.offense_formations(book, bytes(raw)[32:])) >= 5:
                cls.books[book.book_name] = (bytes(raw), book)

    def page(self, raw, book, template="Pistol Ace", concept="Smash", count=1, staged=((), ())):
        """The last page with one own formation and its plays, as the steps before leave it."""
        body = raw[32:]
        fit = lib.fit_template(book, body, lib.FORMATION_TEMPLATES[template][1], set())
        spots = [tuple(int(round(v)) for v in spot) for spot in fit.slot_positions]
        own = wizard.DesignedFormation(template, fit.category_index, fit.donor_formation_index, spots, list(fit.slot_kinds),
                                       list(fit.labels), codes=list(fit.codes), category_positions=fit.category_positions)
        for n in range(count):
            spec = lib.PlaySpec("", "pass", spots, list(fit.slot_kinds), {})
            lib.default_assignments(spec, concept=concept)
            donor, flags = lib.reference_play_for(book, body, "pass", None)
            own.plays.append(wizard.DesignedPlay(f"Own {n}", "pass", concept, lib.build_chains(spec), donor, play_flags=flags))
        host = SimpleNamespace(playbook_raw_body=lambda _a: body, staged_replace_targets=lambda _a: (set(), set()),
                               staged_own_creates=lambda _a: staged)
        w = wizard.CreatePlayWizard(host)
        self.addCleanup(w.close)
        w.book, w.body, w.designed, w.current = book, body, [own], own
        w.page_finalize.initializePage()
        return w.page_finalize, own

    @staticmethod
    def choose(page, row, target):
        combo = page._choices[row][1]
        combo.setCurrentIndex(next(k for k in range(combo.count()) if combo.itemData(k)[1] == target))

    def full_and_not_full(self):
        full = next(v for v in self.books.values() if len(v[1].plays) == insp.PLAY_CAPACITY)
        return full, next(v for v in self.books.values() if insp.PLAY_CAPACITY - len(v[1].plays) == 1)

    def test_added_as_new_while_there_is_room(self):
        _full, (raw, book) = self.full_and_not_full()
        page, _own = self.page(raw, book, count=2)
        (_f, _fc), (_p, first), (_q, second) = page._choices
        self.assertIn("“Add to project”", page.subTitle())       # not the short disc without SOFTDRINK 2K28's artwork
        self.assertNotIn("Make disc from project", page.subTitle())
        self.assertEqual(first.currentText(), "Add as a new play")
        self.assertEqual(page.table.item(1, 3).text(), "Only in your formation. Every old play stays.")
        self.assertFalse(any(second.itemData(k)[1] is None for k in range(second.count())), "only one place was free")
        staged = PlayCreateRequest("book", 0, "Earlier")
        page, _own = self.page(raw, book, staged=((), (staged,)))
        self.assertFalse(any(page._choices[1][1].itemData(k)[1] is None for k in range(page._choices[1][1].count())))

    def test_two_plays_never_take_the_same_place(self):
        (raw, book), _room = self.full_and_not_full()
        page, _own = self.page(raw, book, count=2)
        first, second = page._choices[1][1], page._choices[2][1]
        wanted = second.currentData()[1]
        self.assertNotEqual(first.currentData()[1], wanted)
        self.choose(page, 1, wanted)
        self.assertEqual(first.currentData()[1], wanted, "the user's own choice stays")
        self.assertNotEqual(second.currentData()[1], wanted)
        self.assertEqual(page.table.item(2, 3).text(), second.currentData()[2])

    def test_an_old_play_the_user_listed_elsewhere_is_named(self):
        (raw, book), _room = self.full_and_not_full()
        page, own = self.page(raw, book)
        target = next(data[1] for k in range(page._choices[1][1].count())
                      if (data := page._choices[1][1].itemData(k))[2].endswith("Only listed in this formation."))
        ups = page._line_ups()
        fitting = [f for f, up in ups.items() if isinstance(f, int) and wizard.runs_right_from(own.plays[0].chains, ups[id(own)], up)]
        other = next(f for f, up in ups.items() if isinstance(f, int) and f not in fitting)
        for f in (other, *fitting[:1]):
            page, _own = self.page(raw, book, staged=((), (), (FormationLinkRequest("book", f, target),)))
            why = {page._choices[1][1].itemData(k)[1]: page._choices[1][1].itemData(k)[2] for k in range(page._choices[1][1].count())}
            if f == other:
                self.assertNotIn(target, why)
            elif target in why:
                self.assertIn(book.formations[f].name, why[target])

    def test_every_offer_runs_right_where_it_stands_and_names_it(self):
        named = 0
        for name, (raw, book) in self.books.items():
            for template in ("Pistol Ace", "Gun Bunch Right", "I-Form Pro"):
                with self.subTest(book=name, template=template):
                    page, own = self.page(raw, book, template)
                    for choice in range(min(2, page._choices[0][1].count())):
                        page._choices[0][1].setCurrentIndex(choice)
                        ups = page._line_ups()
                        combo = page._choices[1][1]
                        for k in range(combo.count()):
                            _kind, target, why = combo.itemData(k)
                            if target is None:
                                continue
                            others = [up for key, up in ups.items() if key != id(own) and target in up.plays]
                            self.assertTrue(all(wizard.runs_right_from(own.plays[0].chains, ups[id(own)], up) for up in others))
                            if others:
                                named += 1
                                self.assertIn("This play is also in " + wizard.names_in_words([up.name for up in others])
                                              + ". It is replaced there too.", why)
                            else:
                                self.assertIn("Only listed in this formation.", why)
                        if combo.count():
                            self.assertEqual(page.table.item(1, 3).text(), combo.currentData()[2])
                        else:
                            self.assertFalse(page.apply.isEnabled())
                            self.assertIn("This playbook is full", page.table.item(1, 3).text())
        self.assertGreater(named, 100)

    def test_a_full_book_always_has_a_way(self):
        for name, (raw, book) in self.books.items():
            if len(book.plays) < insp.PLAY_CAPACITY:
                continue
            for template in (name for name in lib.FORMATION_TEMPLATES if "(2K28)" not in name):
                with self.subTest(book=name, template=template):
                    page, _own = self.page(raw, book, template)
                    formation, play = page._choices[0][1], page._choices[1][1]
                    ways = 0
                    for k in range(formation.count()):
                        formation.setCurrentIndex(k)
                        ways += bool(play.count())
                    self.assertGreater(ways, 0)

    @unittest.skipUnless(XBE.is_file(), "needs the original program")
    def test_the_games_own_drop_agrees(self):
        try:
            from tools.b765.d2b_route_probe import NativeMachine, native_qb_drop
        except ImportError as exc:
            self.skipTest(str(exc))
        machine = NativeMachine(XBE.read_bytes())
        (raw, book), _room = self.full_and_not_full()
        page, own = self.page(raw, book)
        self.choose(page, 0, None)
        play, target = own.plays[0], page._choices[1][1].currentData()[1]
        donor = own.donor_formation_index
        old = lib.suggest_plays_to_replace(book, donor)[0][0]
        def drop(replaced, formation):
            built = compile_formation_play_creations(raw, play_requests=[PlayCreateRequest(
                "book", play.donor_play_index, "Own", assignments=play.chains, replace_index=replaced, play_flags=play.play_flags)])
            resource = built.replacement if hasattr(built, "replacement") else built.resource
            z = lib.formation_record(resource[32:], formation).slots[0].z[0]
            return z, native_qb_drop(machine, resource, formation, replaced)["z"]
        stands, ends = drop(old, donor)
        self.assertGreater(stands, -250, "the old first suggestion: he stands under center")
        self.assertAlmostEqual(stands, ends, delta=5, msg="and doesn't drop")
        for f in lib.offense_formations(book, raw[32:]):
            if any(link.play_index == target for link in book.formations[f].play_links):
                self.assertLess(drop(target, f)[1], -250)


@unittest.skipUnless(DISC.is_file(), "needs the original disc")
class LinksFollow(unittest.TestCase):
    """The place of an added play or formation depends on the build's order, so a later one can move an earlier one."""

    def setUp(self):
        self.books = {"book": SimpleNamespace(formations=[None] * 40, plays=[None] * 200)}
        self.session = StudioSession.__new__(StudioSession)
        self.session.playbook_inspector = SimpleNamespace(load=self.books.__getitem__)
        self.session._formation_creates, self.session._play_creates, self.session._formation_links = {}, {}, {}

    def add(self, kind, request):
        creates = {"f": dict(self.session._formation_creates), "p": dict(self.session._play_creates)}
        creates[kind][request.selector] = request
        self.session._formation_links = self.session._links_following(creates["f"], creates["p"])
        self.session._formation_creates, self.session._play_creates = creates["f"], creates["p"]

    def link(self, formation, play):
        s = self.session
        link = FormationLinkRequest("book", s.staged_formation_index(formation.selector, 40), s.staged_play_index(play.selector, 200))
        s._formation_links = {**s._formation_links, link.selector: link}

    def listed(self):
        s = self.session
        plays = {s.staged_play_index(k, 200): r.custom_name for k, r in s._play_creates.items()}
        forms = {s.staged_formation_index(k, 40): r.custom_name for k, r in s._formation_creates.items()}
        return sorted((forms.get(l.formation_index), plays.get(l.play_index)) for l in s._formation_links.values())

    def test_each_play_stays_in_its_own_formation(self):
        for order in ("AB", "BA"):
            with self.subTest(order=order):
                self.setUp()
                want = []
                for n, name in enumerate(order):
                    formation = FormationCreateRequest("book", 5 if name == "A" else 3, f"F{name}")
                    play = PlayCreateRequest("book", 9 if name == "A" else 7, f"P{name}")
                    self.add("f", formation), self.add("p", play), self.link(formation, play)
                    want.append((f"F{name}", f"P{name}"))
                    self.assertEqual(self.listed(), sorted(want))

    def test_links_of_a_removed_play_leave_and_the_others_stay(self):
        made = {}
        for name, donor in (("A", 5), ("B", 3)):
            made[name] = FormationCreateRequest("book", donor, f"F{name}"), PlayCreateRequest("book", donor, f"P{name}")
            self.add("f", made[name][0]), self.add("p", made[name][1]), self.link(*made[name])
        s = self.session
        plays = {k: r for k, r in s._play_creates.items() if r is not made["B"][1]}
        s._formation_links, s._play_creates = s._links_following(s._formation_creates, plays), plays
        self.assertEqual(self.listed(), [("FA", "PA")])


if __name__ == "__main__":
    unittest.main()
