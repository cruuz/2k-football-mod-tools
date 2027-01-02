"""hf812: the Rosters page and a club of the 2026 rosters.

The page refused every signing above 54 men, with "Max players reached" and no way out. The 2026 rosters carry up to 65 men
a club before the season, as the game itself allows (the Giants of one report had 59). And after some releases nothing could
be written: several men hold the same place on the league's own squad, the released one dropped out, and the page took the
rest for a conflict the edit had made ("NFL NFL: conflicting depth locks").
"""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests/mod_editor")]

import test_nfl2k5_roster_records as fixture  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402
from mod_editor.core.nfl2k5_depth_locks import LOCK_BITS  # noqa: E402


class SigningAboveFiftyFour(unittest.TestCase):
    def document(self, men):
        document = rr.load_body(fixture.league_body(men))
        return document, [p for p in document.players if document.is_free_agent(p)]

    def test_a_club_with_59_men_can_sign(self):
        document, free = self.document(59)
        self.assertEqual(document.active_limit(0), 65)
        document.sign(free[0], 0)
        self.assertEqual(len(document.teams[0].slots), 60)

    def test_a_trade_to_such_a_club_works_too(self):
        document, _free = self.document(59)
        document.transfer(document.team_players(1)[3], 0)
        self.assertEqual((len(document.teams[0].slots), len(document.teams[1].slots)), (60, 58))

    def test_a_full_club_says_how_many_must_go(self):
        document, free = self.document(65)
        with self.assertRaises(rr.MembershipRefused) as stop:
            document.sign(free[0], 0)
        self.assertIn("has 65 active players, and the limit now is 65. Release 1 of them first.", str(stop.exception))
        document.release(document.team_players(0)[30])
        document.sign(free[0], 0)                       # and that is indeed enough
        self.assertEqual(len(document.teams[0].slots), 65)

    def test_in_the_regular_season_it_counts_to_53(self):
        document, free = self.document(59)
        with patch.object(rr.RosterDocument, "membership_limit", lambda self, team: 53):    # a franchise save from week 1 on
            with self.assertRaises(rr.MembershipRefused) as stop:
                document.sign(free[0], 0)
        self.assertIn("has 59 active players, and the limit in the regular season is 53. Release 7 of them first.",
                      str(stop.exception))

    def test_an_original_roster_keeps_the_limit_of_54(self):
        document, free = self.document(54)
        self.assertEqual(document.active_limit(0), rr.TEAM_MAX_PLAYERS)
        with self.assertRaises(rr.MembershipRefused) as stop:
            document.sign(free[0], 0)
        self.assertIn("the limit now is 54. Release 1 of them first.", str(stop.exception))
        document, free = self.document(53)
        document.sign(free[0], 0)


class ReleasedManOnTheLeagueSquad(unittest.TestCase):
    """33 teams: two clubs with men, and the league's squad (the 33rd). It lists a man of each club, a free agent and one
    more, all at one position. The first three hold the same place there with a lock, as some men of the 2026 rosters do."""

    def setUp(self):
        names = ("IND", "ATL", *(f"T{n:02d}" for n in range(2, 32)), "NFL")
        with patch.object(fixture, "TEAM_ABBRS", names):
            body = bytearray(fixture.league_body(59))
        squad = fixture.TEAMS_OFF + 32 * rr.TEAM_SIZE
        loaded = rr.load_body(bytes(body))
        at = lambda men: [p for p in men if p.record.position_code == 4]
        self.men = [at(loaded.team_players(0))[0], at(loaded.team_players(1))[0],
                    at(p for p in loaded.players if loaded.is_free_agent(p))[0], at(loaded.team_players(0))[1]]
        for man in self.men:
            man.record.values["depth_rank"] = 2
            man.record.values["unknown_52"] = LOCK_BITS["rank"] if man is not self.men[3] else 0
            body[man.offset:man.offset + rr.PLAYER_SIZE] = man.record.encode()
        body[squad + rr.TEAM_PLAYER_COUNT] = len(self.men)
        for slot, man in enumerate(self.men):
            struct.pack_into("<i", body, squad + slot * 4, man.offset - (squad + slot * 4) + 1)
        self.document = rr.load_body(bytes(body))
        self.man = [self.document.by_offset[man.offset] for man in self.men]

    def test_a_release_can_be_written(self):
        self.document.check_depth_locks()               # all three: the loaded roster has it, so nobody is stopped
        self.document.release(self.man[0], 0)
        self.assertEqual([c["players"] for c in self.document.depth_lock_conflicts(32)],
                         [[self.man[1].offset, self.man[2].offset]])
        self.document.check_depth_locks()               # before: "conflicting depth locks; unlock or assign distinct rows"

    def test_a_man_an_edit_adds_to_it_is_still_refused(self):
        self.man[3].record.set_depth_lock("rank")
        with self.assertRaisesRegex(rr.RosterRecordError, "conflicting depth locks"):
            self.document.check_depth_locks()

    def test_a_conflict_inside_a_club_is_still_refused(self):
        self.document.release(self.man[0], 0)
        self.man[3].record.set_depth_lock("rank")
        other = [p for p in self.document.team_players(0) if p.record.position_code == 4 and p is not self.man[3]][0]
        other.record.values["depth_rank"] = 2
        other.record.set_depth_lock("rank")
        with self.assertRaisesRegex(rr.RosterRecordError, "Team0: conflicting depth locks"):
            self.document.check_depth_locks()


if __name__ == "__main__":
    unittest.main()
