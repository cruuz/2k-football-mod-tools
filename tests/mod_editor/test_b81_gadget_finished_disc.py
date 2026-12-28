"""b81 gadget play rule on a FINISHED disc (NFL2K5_FINISHED_DISC, read only): the disc's own executable, roster and 37 books.

test_b81_gadget_play and test_b81_gadget_attract_fatigue pin one private preview disc that no longer exists. These are the
same questions for whatever disc a build just wrote: is the rule on, does its table belong to the disc's own books, does it
come off and go on again byte for byte, does it move only the carrier of a table link, and does a tired receiver still get
the game's own substitute. "Before" is the disc's executable with only this rule taken off; everything else on it stays.
"""
from __future__ import annotations

import os
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_gadget_play as gadget  # noqa: E402
from tests.mod_editor import test_b81_gadget_attract_fatigue as tired  # noqa: E402
from tests.mod_editor import test_b81_gadget_play as play  # noqa: E402

DISC = Path(os.environ.get("NFL2K5_FINISHED_DISC", "") or "missing")
NOT_OFFENSE = (4, 5, 6, 7, 9, 11, 13)       # type codes of kicking and defensive formations


@unittest.skipUnless(DISC.is_file(), "NFL2K5_FINISHED_DISC (a finished build with the gadget play rule) not set")
class FinishedDiscCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.installed, cls.books = play._disc(str(DISC))
        cls.source, _ = gadget.remove(cls.installed)
        cls.again, cls.receipt = gadget.apply(cls.source, cls.books)
        cls.links = {b["asset"]: {(f, p): s for f, p, s in b["eligible_links"]} for b in cls.receipt["books"]}


class OwnerTests(FinishedDiscCase):
    def test_the_rule_is_on_with_the_table_of_this_discs_books(self):
        settings = gadget.read_settings(self.installed, self.books)
        self.assertEqual((settings["status"], settings.get("stale") or []), ("applied", []))
        self.assertEqual(self.receipt["left_out_books"], [])
        self.assertGreater(self.receipt["eligible_links"], 0)

    def test_off_and_on_again_is_the_same_executable(self):
        self.assertEqual(gadget.status(self.source), "retail")
        self.assertEqual(self.again, self.installed)


@unittest.skipUnless(play._have_unicorn(), "Python unicorn")
class LineupTests(FinishedDiscCase):
    setup_book, select, outcome = (getattr(play.NativeLineupTests, n) for n in ("setup_book", "select", "outcome"))
    every_link_of_four_books = play.NativeLineupTests.test_every_link_of_four_books_on_both_controls

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from mod_editor.core import nfl2k5_coach_staff as staff, nfl2k5_roster_records as roster
        with roster._outer_image()(DISC) as image:
            cls.body = image.read_entry(5)[32:]
        cls.gate = int(cls.receipt["native_gate"], 16)
        cls.before, cls.after = play.Native(cls.source, cls.body), play.Native(cls.installed, cls.body)
        cls.clubs = {c.book: c.index for c in staff.clubs()}

    def test_every_link_of_four_books_changes_at_most_the_carrier(self):
        self.every_link_of_four_books()

    def test_every_table_link_of_every_book_home_and_away_cpu_and_user(self):
        reasons = Counter()
        for asset, links in self.links.items():
            for side in (0, 1):
                for human in (False, True):
                    book = self.setup_book(asset, side, human)
                    for (form, number), slot in links.items():
                        with self.subTest(asset=asset, side=side, human=human, formation=form, play=number):
                            self.select(book, form, number, side, human)
                            normal, got, reason = self.outcome(side, slot)
                            self.assertIn([j for j in range(11) if normal[j] != got[j]], ([], [slot]))
                            reasons[reason] += 1
        self.assertEqual(sum(reasons.values()), 4 * self.receipt["eligible_links"])
        self.assertGreater(reasons["changed"], 0, dict(reasons))

    def test_a_tired_receiver_gets_the_games_own_substitute(self):
        """Selections outside the table: a tired slot-9 pick on the bench goes, only his place changes, and the rule makes
        no difference to who comes in."""
        from mod_editor.core import nfl2k5_play_library as lib
        words = tired.boot_fatigue_words(self.source)
        self.assertEqual(words, tired.boot_fatigue_words(self.installed))
        machines = {"before": play.Native(self.source, self.body), "after": play.Native(self.installed, self.body)}
        clubs = (self.clubs["ARZ"], self.clubs["ATL"])
        fatigue = {k: tired.Fatigue(n, words, clubs) for k, n in machines.items()}
        seen = Counter()
        for side, asset in ((0, 307), (1, 308)):
            raw = self.books[str(asset)]
            book = play.ip.parse_playbook_resource(raw, asset_id=str(asset))
            for n in machines.values():
                n.load(raw, side)
                n.club(clubs[side], side, False)
            for form in book.formations:
                if lib.formation_record(raw[32:], form.index).type_code in NOT_OFFENSE:
                    continue
                link = next((i for i in form.play_links if (form.index, i.play_index) not in self.links[asset]), None)
                if link is None:
                    continue
                results = {}
                for label, n in machines.items():
                    n.commit(side, *n.menu(side, form, link))
                    fatigue[label].rest_all()
                    built, rested, _log = tired.snap(n, side)      # the game may swap a rested man itself: that is the base
                    if rested[9] != built[9]:
                        results[label] = (built, rested)
                        seen["swapped_when_rested"] += 1
                        continue
                    fatigue[label].set(built[9], 0.7, False)
                    built_tired, final_tired, log = tired.snap(n, side)
                    self.assertEqual((built_tired, log["available"].get(9)), (built, 0), (asset, form.index))
                    self.assertIn([j for j in range(11) if final_tired[j] != rested[j]], ([], [9]), (asset, form.index))
                    results[label] = (built, final_tired)
                    seen["replaced" if final_tired[9] != built[9] else "nobody_else"] += 1
                self.assertEqual(results["before"], results["after"], (asset, form.index))
        self.assertGreater(seen["replaced"], 20, dict(seen))


if __name__ == "__main__":
    unittest.main()
