"""Own formations and the X / Z / SLOT playbook roles in one build: such rows go in as a playbook pack, exactly as made.

The role pass knows only the original places of the receivers, so an own formation used to stop the build after the whole
artwork stage. What a pack does not have to carry stays in the project, and a build without own plays is untouched."""
from __future__ import annotations

from dataclasses import replace
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(Path(__file__).resolve().parent)]

from mod_editor.core import mod_build
from mod_editor.core import nfl2k5_complete_offense as complete
from mod_editor.core import nfl2k5_depth_roles as roles
from mod_editor.core import nfl2k5_play_library as lib
from mod_editor.core import nfl2k5_playbook_inspector as inspector
from mod_editor.core import nfl2k5_playbook_pack as packs
from mod_editor.core import nfl2k5_project_check as check

RECODE = packs._outer_image()
RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", ""))


def asset(team):
    return f"nfl2k5.resource.o{RECODE.BOOK_ENTRIES[team]:04d}.c0000.k504c4159"


class Books:
    """The playbooks of the original disc in memory, with the three members the installers use of a disc."""
    dallas = RECODE.BOOK_ENTRIES["DAL"]

    def __init__(self, only=None):
        if only is not None:
            self.books = {self.dallas: bytearray(only)}
        else:
            with RECODE.OuterImage(RETAIL) as archive:
                self.books = {index: bytearray(archive.read_entry(index)) for index in RECODE.BOOK_ENTRIES.values()}
        self.entries = [SimpleNamespace(index=index, size=len(self.books.get(index, b"")), virtual_offset=index << 20)
                        for index in range(max(self.books) + 1)]

    def __enter__(self): return self
    def __exit__(self, *_error): return None
    def read_entry(self, index): return bytes(self.books[index])
    def read(self, offset, size): return bytes(self.books[offset >> 20][offset & 0xFFFFF:][:size])
    def image_offset(self, offset): return offset
    def entries_with_head(self, _head): return [self.entries[index] for index in self.books]

    def write(self, offset, data):
        at = offset & 0xFFFFF
        self.books[offset >> 20][at:at + len(data)] = data
        return len(data)

    def book(self): return inspector.parse_playbook_resource(self.read_entry(self.dallas))
    def chains(self, play): return lib.play_chains(self.read_entry(self.dallas)[32:], play)


class ServiceTests(unittest.TestCase):
    """The build service of a project whose own formations go in as packs."""

    def test_only_the_carried_rows_are_left_out(self):
        carried, other = dict(kind="play_create", asset_id="a", n=(1, 2)), dict(kind="uniform", asset_id="b")
        seen = {}

        class Service:
            def preflight_project(self, _project): return dict(schema=1, edits=[dict(carried, n=[1, 2]), other])
            def build(self, *args, edit_filter=None, **kwargs):
                seen.update(args=args, kwargs=kwargs, left=[e for e in (carried, other) if not edit_filter(e)])
                return "built"

        own = check.OwnBooks(rows={check._row_key(carried)})
        service = check.OwnBooksService(Service(), own)
        self.assertEqual(service.preflight_project("p"), dict(schema=1, edits=[other]))
        self.assertEqual(service.build("cache", "p", "out", note=1), "built")
        self.assertEqual((seen["args"], seen["kwargs"], seen["left"]), (("cache", "p", "out"), dict(note=1), [other]))
        service.build("cache", "p", "out", edit_filter=lambda edit: edit["kind"] == "uniform")     # Keep Washington Redskins
        self.assertEqual(seen["left"], [])

    def test_a_row_that_stays_in_the_project_stops_the_build(self):
        # Its play would go in twice: with the project and with the pack.
        other = dict(kind="play_create", asset_id="a", n=1)
        service = check.OwnBooksService(SimpleNamespace(
            preflight_project=lambda _project: dict(edits=[other]),
            build=lambda *_args, edit_filter: edit_filter(other)), check.OwnBooks(rows={check._row_key(dict(other, n=2))}))
        for way in (lambda: service.preflight_project("p"), lambda: service.build("cache", "p", "out")):
            with self.assertRaisesRegex(ValueError, "so that no play goes in twice: 1 of your own"):
                way()


class BuildPageTests(unittest.TestCase):
    def run_build(self, rows, own):
        from mod_editor.gui import build_panel_qt as page
        plan = mod_build.BuildPlan("s", "t", playbook_packs=("hand.2k5book",))
        panel = SimpleNamespace(_facade=SimpleNamespace(own_play_rows=lambda: rows), _open_project_for=lambda _plan: ("service", "cache", "session"))
        for name in ("_own_books_of", "_run_checked_build"):
            setattr(panel, name, getattr(page.BuildPanel, name).__get__(panel))
        with mock.patch.object(page, "require_original_books"), mock.patch.object(check, "own_books", return_value=own) as made, \
                mock.patch.object(check, "own_books_on_disc", return_value="all 2 read back"), \
                mock.patch.object(page.mod_build, "build_with_project", return_value={}) as build:
            receipt = page.BuildPanel._run_build(panel, plan, lambda *_: None, True, None)
        return plan, made, build.call_args.args, receipt

    def test_without_own_plays_the_build_gets_the_same_plan_and_service(self):
        plan, made, args, receipt = self.run_build((), None)
        made.assert_not_called()
        self.assertIs(args[0], plan)
        self.assertEqual((args[1:4], receipt), (("service", "cache", "session"), {}))
        plan, made, args, receipt = self.run_build((dict(kind="play_create"),), check.OwnBooks())     # nothing for a pack
        made.assert_called_once()
        self.assertIs(args[0], plan)
        self.assertEqual((args[1], receipt), ("service", {}))

    def test_own_packs_go_first_and_the_summary_says_what_is_on_the_disc(self):
        own = check.OwnBooks(packs=["own.2k5book"], rows={"x"})
        plan, _made, args, receipt = self.run_build((dict(kind="play_create"),), own)
        self.assertEqual(args[0].playbook_packs, ("own.2k5book", "hand.2k5book"))
        self.assertEqual(plan.playbook_packs, ("hand.2k5book",))                    # the page keeps its own list
        self.assertIsInstance(args[1], check.OwnBooksService)
        self.assertEqual(receipt["user_notes"], ["all 2 read back"])


@unittest.skipUnless(RETAIL.is_file(), "retail XISO missing")
class OwnBooksTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with RECODE.OuterImage(RETAIL) as archive:
            cls.resource = archive.read_entry(RECODE.BOOK_ENTRIES["DAL"])
        cls.book, cls.body = inspector.parse_playbook_resource(cls.resource), cls.resource[32:]
        formations, plays = complete.ordinary_indices(cls.book, cls.body)
        cls.formation, cls.play = min(formations), min(plays)
        cls.places = [[int(s.x[0]), int(s.z[0])] for s in lib.formation_record(cls.body, cls.formation).slots]

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = temporary.name

    def rows(self, *, add=False, move=True, team="DAL"):
        places = [list(at) for at in self.places]
        if move:
            widest = max(range(11), key=lambda slot: places[slot][0])
            places[widest][0] -= 300
        index = len(self.book.formations) if add else self.formation
        made = [dict(kind="play_formation_create", asset_id=asset(team), donor_formation_index=self.formation, custom_name="Own Set",
                     slot_positions=places)]
        if not add:
            made[0]["replace_index"] = self.formation
        donor, flags = lib.reference_play_for(self.book, self.body, "pass")
        from mod_editor.core import nfl2k5_play_codec as codec
        chains = [codec.chain_json(chain) for chain in lib.decoded_chains(self.body, donor)]
        return [*made, dict(kind="play_create", asset_id=asset(team), donor_play_index=donor, custom_name="Own Pass",
                            assignments=chains, play_flags=flags),
                dict(kind="play_formation_link", asset_id=asset(team), formation_index=index, play_index=len(self.book.plays), group=0)]

    def plan(self, **options):
        return mod_build.BuildPlan(str(RETAIL), "", **{"depth_roles": True, **options})

    def test_replaced_and_added_formations_go_in_exactly_as_made(self):
        for add in (False, True):
            with self.subTest(add=add):
                rows = self.rows(add=add)
                wanted = check._compile_rows(self.resource, rows)
                self.assertEqual(roles.book_status(wanted), "foreign")                 # this is what stopped the build
                own = check.own_books(self.plan(), rows, self.folder)
                self.assertTrue(all(own.carries(row) for row in rows))
                pack, = map(packs.load_pack, own.packs)
                used = packs.retarget_pack(pack, "DAL", self.book, self.body)[0]
                from mod_editor.core.nfl2k5_formation_play_writer import compile_formation_play_creations
                self.assertEqual(compile_formation_play_creations(self.resource, *packs.pack_requests(used, "x", self.book)).replacement, wanted)
                at = len(self.book.formations) if add else self.formation
                clubs, places = own.expected[RECODE.BOOK_ENTRIES["DAL"]]
                self.assertEqual((clubs, [place[:3] for place in places]),
                                 ("the Cowboys", [("formation", at, "Own Set"), ("play", len(self.book.plays), "Own Pass")]))

    def test_what_the_roles_accept_stays_in_the_project(self):
        for rows, plan in ((self.rows(move=False), self.plan()), (self.rows(), self.plan(depth_roles=False)),
                           ([dict(kind="play_assignment_route", asset_id=asset("DAL"))], self.plan()), ([], self.plan())):
            own = check.own_books(plan, rows, self.folder)
            self.assertEqual((own.packs, own.rows, own.expected), ([], set(), {}))

    def test_the_same_book_added_by_hand_goes_in_once(self):
        rows = self.rows()
        first = check.own_books(self.plan(), rows, self.folder)
        again = check.own_books(self.plan(playbook_packs=tuple(first.packs)), rows, self.folder)
        self.assertEqual((again.packs, again.rows), ([], first.rows))
        exported = packs.save_pack(check._staged_pack("DAL", self.resource, rows, "Mine", exported=True), Path(self.folder) / "mine")
        again = check.own_books(self.plan(playbook_packs=(str(exported),)), rows, self.folder)
        self.assertEqual((again.packs, again.rows), ([], first.rows))                  # to the letter as Export writes it

    def route(self):
        """One copied route whose old chain is used elsewhere too, as the Studio asks for."""
        from mod_editor.core import nfl2k5_playbook_route_writer as writer
        uses = {}
        for play in self.book.plays:
            for slot in play.assignments:
                uses.setdefault(slot.chain_start_index, []).append((play.index, slot.slot_index))
        shared = [places for places in uses.values() if len(places) > 1]
        for (target, *_), (donor, *_) in zip(shared, shared[1:]):
            row = dict(kind="play_assignment_route", asset_id=asset("DAL"), target_play_index=target[0], target_slot_index=target[1],
                       donor_play_index=donor[0], donor_slot_index=donor[1])
            try:
                check._with_routes(self.resource, [row])
            except ValueError:
                continue
            return row
        self.fail("no route to copy")

    def test_a_copied_route_of_the_same_club_stays_and_the_own_plays_go_in_as_a_pack(self):
        # The project writes a book in one piece: both together were refused ("project target spans overlap").
        for move, roles_on in ((True, True), (False, True), (False, False)):
            with self.subTest(move=move, roles=roles_on):
                route, rows = self.route(), self.rows(move=move)
                own = check.own_books(self.plan(depth_roles=roles_on), [*rows, route], self.folder)
                self.assertEqual((len(own.packs), own.carries(route)), (1, False))
                self.assertTrue(all(own.carries(row) for row in rows))

    def test_an_original_play_listed_once_more_stays_in_the_project(self):
        formations, plays = complete.ordinary_indices(self.book, self.body)
        other = next(at for at in sorted(formations) if at != self.formation and any(p.group == 0 for p in self.book.formations[at].play_links)
                     and len(self.book.formations[at].play_links) < 20)
        listed = {link.play_index for link in self.book.formations[other].play_links}
        link = dict(kind="play_formation_link", asset_id=asset("DAL"), formation_index=other,
                    play_index=next(at for at in sorted(plays) if at not in listed), group=0)
        own = check.own_books(self.plan(), [*self.rows(), link], self.folder)
        self.assertEqual((len(own.packs), own.carries(link)), (1, False))
        with self.assertRaisesRegex(ValueError, "copied routes for the Cowboys cannot go into one build"):
            check.own_books(self.plan(), [*self.rows(), link, self.route()], self.folder)

    def test_the_summary_reads_names_and_routes(self):
        rows, disc = self.rows(), Books(self.resource)
        own = check.own_books(self.plan(), rows, self.folder)
        disc.books[disc.dallas][:] = check._compile_rows(self.resource, rows)
        with mock.patch.object(RECODE, "OuterImage", lambda *_a, **_k: disc):
            self.assertIn("all 2 read back from the finished disc, with their routes", check.own_books_on_disc("disc", own))
            clubs, places = own.expected[disc.dallas]
            own.expected[disc.dallas] = (clubs, [places[0], (*places[1][:3], places[0][3])])     # same name, other routes
            self.assertIn("not drawn as you made them: play Own Pass of the Cowboys", check.own_books_on_disc("disc", own))
            disc.books[disc.dallas][:] = self.resource
            self.assertIn("not found on the finished disc: formation Own Set", check.own_books_on_disc("disc", own))

    def test_a_route_copied_into_the_play_an_own_play_copies_is_read_back_as_made(self):
        """The Bears' own play is a plain copy of play 50, and play 50 gets a copied route: the summary called it "not drawn"."""
        from mod_editor.core.nfl2k5_play_scoring import executable_bytes
        disc = Books()
        bears = RECODE.BOOK_ENTRIES["CHI"]
        play = dict(kind="play_create", asset_id=asset("CHI"), donor_play_index=50, custom_name="Own Copy")
        route = dict(kind="play_assignment_route", asset_id=asset("CHI"), target_play_index=50, target_slot_index=9,
                     donor_play_index=51, donor_slot_index=9)
        own = check.own_books(self.plan(), [play, route], self.folder)
        self.assertEqual((len(own.packs), own.carries(play), own.carries(route)), (1, True, False))
        disc.books[bears][:] = check._with_routes(disc.read_entry(bears), [route])               # as the project build leaves it
        packs.apply_packs_to_archive(disc, [("own", packs.load_pack(own.packs[0]))], xbe=executable_bytes(str(RETAIL)))
        with mock.patch.object(RECODE, "OuterImage", lambda *_a, **_k: disc):
            self.assertIn("all 1 read back from the finished disc, with their routes", check.own_books_on_disc("disc", own))

    def test_beside_the_kickoff_writers_and_a_defense_pack_of_the_same_club(self):
        """The build's own steps in the build's own order, on the 37 books in memory. (7-on-7 is held back in this release.)"""
        from mod_editor.core.nfl2k5_play_scoring import executable_bytes
        from tools import nfl2k5_kickoff_alignment as alignment, nfl2k5_kickoff_returns as returns
        defense = ROOT / "data/playbooks/softdrink_modern_defense.2k5book"
        rows, disc, executable = self.rows(add=True), Books(), executable_bytes(str(RETAIL))
        own = check.own_books(self.plan(playbook_packs=(str(defense),)), rows, self.folder)
        with mock.patch.object(RECODE, "OuterImage", lambda *_a, **_k: disc), \
                mock.patch.object(alignment.recode, "OuterImage", lambda *_a, **_k: disc):
            only_defense = replace(packs.load_pack(defense), book=replace(packs.load_pack(defense).book, targets=("DAL",)))
            packs.apply_packs_to_archive(disc, [("defense", only_defense)], xbe=executable)
            RECODE.apply("disc")
            alignment.apply("disc")
            self.assertEqual(alignment.status("disc")["status"], "applied")
            returns.apply("disc")
            others = lambda: [(play.name, disc.chains(play.index)) for play in disc.book().plays[:len(self.book.plays)]]
            before = others()
            family = {play.index: play.family_id for play in self.book.plays}
            changed = [at for at, (_name, drawn) in enumerate(before) if drawn != lib.play_chains(self.body, at)]
            self.assertGreaterEqual(sum(before[at][0].startswith("Return ") for at in changed), 3)    # the kickoff writers
            self.assertGreaterEqual(sum(family[at] == family[play.replace_index] for at in changed
                                        for play in only_defense.plays[:1]), len(only_defense.plays))  # and the defense pack
            packs.apply_packs_to_archive(disc, [("own", packs.load_pack(own.packs[0]))], xbe=executable)
            roles.apply_to_archive(disc, allow_custom=True)
            self.assertEqual(others(), before)                       # every play that was there is as it was
            self.assertEqual(alignment.status("disc")["status"], "applied")
            self.assertIn("all 2 read back from the finished disc, with their routes", check.own_books_on_disc("disc", own))

    def test_a_broken_row_or_pack_is_named_with_club_and_file(self):
        broken = self.rows()
        broken[1] = {key: value for key, value in broken[1].items() if key != "donor_play_index"}
        link = dict(self.rows()[2]); del link["play_index"]
        for rows in ([*self.rows()[:2], link],):
            report = check.check(self.plan(), document=dict(edits=rows), run_preflight=False)
            found, = [f for f in report.findings if f.code == "playbooks.own_books"]
            self.assertIn("Your own plays for the Cowboys in this project cannot be read", found.title)
        with self.assertRaisesRegex(ValueError, "the Cowboys"):
            check.own_books(self.plan(), broken, self.folder)
        path = packs.save_pack(packs.pack_from_staged_rows(team="DAL", book=self.book, body=self.body, name="A pack",
                                                           play_rows=[self.rows()[1]]), Path(self.folder) / "by hand.2k5book")
        with mock.patch.object(packs, "apply_pack_to_resource", side_effect=IndexError("list index out of range")), \
                self.assertRaisesRegex(ValueError, r"the Cowboys do not fit .*with the pack A pack \(by hand.2k5book\), it names a play"):
            check.own_books(self.plan(depth_roles=False, playbook_packs=(str(path),)), self.rows(), self.folder)

    def test_what_cannot_go_in_is_named_before_the_build_with_the_way_out(self):
        with RECODE.OuterImage(RETAIL) as archive:
            resource = archive.read_entry(RECODE.BOOK_ENTRIES["GEN"])
        at = lib.offense_formations(inspector.parse_playbook_resource(resource), resource[32:])[0]
        at = getattr(at, "index", at)
        places = [[int(s.x[0]), int(s.z[0])] for s in lib.formation_record(resource[32:], at).slots]
        places[max(range(11), key=lambda slot: places[slot][0])][0] -= 300
        row = dict(kind="play_formation_create", asset_id=asset("GEN"), donor_formation_index=at, replace_index=at,
                   custom_name="Own Set", slot_positions=places)
        with self.assertRaises(ValueError) as stopped:
            check.own_books(self.plan(), [row], self.folder)
        for words in ("the GEN playbook", "Untick X / Z / SLWR receivers", "Nothing was written"):
            self.assertIn(words, str(stopped.exception))

    def test_a_book_that_gets_too_full_is_named_too(self):
        more = [dict(kind="play_create", asset_id=asset("DAL"), donor_play_index=self.play, custom_name=f"More {n}") for n in range(2)]
        with self.assertRaisesRegex(ValueError, "for the Cowboys do not fit into this build: .*PLAY capacity is 270"):
            check.own_books(self.plan(depth_roles=False), [*self.rows(), *more], self.folder)
        report = check.check(self.plan(depth_roles=False), document=dict(edits=[*self.rows(), *more]), run_preflight=False)
        found, = [f for f in report.findings if f.code == "playbooks.own_books"]             # Check before building
        self.assertEqual(found.severity, check.STOP)
        self.assertIn("PLAY capacity is 270", found.title + found.detail + found.fix)
        by_hand = packs.pack_from_staged_rows(team="DAL", book=self.book, body=self.body, name="A pack", play_rows=more)
        path = packs.save_pack(by_hand, Path(self.folder) / "by hand.2k5book")
        with self.assertRaisesRegex(ValueError, r"with the pack A pack \(by hand.2k5book\), .*270"):
            check.own_books(self.plan(depth_roles=False, playbook_packs=(str(path),)), self.rows(move=False), self.folder)


if __name__ == "__main__":
    unittest.main()
