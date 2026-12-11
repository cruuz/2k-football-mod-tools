"""b81 RC review 3 (M15): the release-for-room rule of the opening-day injured reserve ("ir" policy).

Reviewer 3 read the 128 MB candidate's roster: 14 healthy 53-man players were released so the opening-day IR players
fit the 65-slot list, while the clubs kept their practice squads (CAR 48 healthy on the 53 with 8 practice-squad
players; LAR 49, ARI/BAL/TEN 50), and the position floors counted the injured, who the franchise start takes off the 53
(the Rams opened with 2 healthy tight ends after Max Klare was cut, the Titans with 4 healthy receivers after Xavier
Restrepo). Quick Game heals every match copy (0x61540, nfl2k5_practice_injuries), so there the injured play and the
practice squad never does (it is not on the active list).

Coordinator's ruling (12/10): the practice squad makes the room first (its lowest-rated player first), the floors count
healthy players only, and Noah's 11/03 chart-rank order (Q43) stays for any active cut.
"""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests/mod_editor")]

from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402
from mod_editor.core import nfl2k5_roster_refresh as refresh  # noqa: E402

TE, WR = 9, 3


def make_room(active, keep, position, ranks, rating, limit, **kw):
    minimums = list(refresh.CUT_MINIMUMS)
    return refresh._make_room("T0", active, keep, position, minimums, ranks, lambda i: False, lambda i: rating[i],
                              limit, **kw)


class FloorsCountHealthyPlayers(unittest.TestCase):
    def test_an_injured_tight_end_does_not_fill_the_tight_end_floor(self):
        # LAR: TEs 1, 2, 3 healthy (the floor is 3), TE 4 the injured man who rejoined; WR 5..10 (six, floor 5).
        # Klare's case: the old count saw 4 tight ends and released the deepest-charted one (2, rank 4).
        position = {1: TE, 2: TE, 3: TE, 4: TE, **{i: WR for i in range(5, 11)}}
        ranks = {1: 1, 2: 4, 3: 2, 5: 1, 6: 2, 7: 3, 8: 4, 9: 5, 10: 3}
        rating = {i: 60 for i in position}
        active = list(position)
        left = make_room(active, {4}, position, ranks, rating, 9, injured=frozenset({4}))
        self.assertEqual(left, [9])                         # the surplus receiver, not a tight end
        self.assertEqual(sum(position[i] == TE and i != 4 for i in active), 3)

    def test_the_release_policy_still_counts_everyone(self):
        # "release" (no modern IR): the rejoined man is healthy, so he fills the floor as before
        position = {1: TE, 2: TE, 3: TE, 4: TE, 5: WR}
        left = make_room([1, 2, 3, 4, 5], {4}, position, {1: 1, 2: 4, 3: 2, 5: 1}, {i: 60 for i in position}, 4)
        self.assertEqual(left, [2])


class PracticeSquadMakesRoomFirst(unittest.TestCase):
    def test_the_lowest_rated_practice_squad_player_goes_before_any_active(self):
        position = {i: WR for i in range(1, 12)}
        active, squad = list(range(1, 9)), [9, 10, 11]
        rating = {**{i: 40 for i in active}, 9: 70, 10: 45, 11: 60}
        left = make_room(active, set(), position, {}, rating, 9, reserves=squad)
        self.assertEqual(left, [10, 11])
        self.assertEqual((active, squad), (list(range(1, 9)), [9]))

    def test_an_active_goes_only_when_the_practice_squad_is_empty(self):
        position = {i: WR for i in range(1, 9)}
        active, squad = list(range(1, 8)), [8]
        left = make_room(active, set(), position, {1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7}, {i: 50 for i in position},
                         6, reserves=squad)
        self.assertEqual(left, [8, 7])                      # then Q43: the deepest chart rank


class ReleaseRosterPlan(unittest.TestCase):
    """The synthetic b4-economy league: a full club, its practice squad and one injured player past the 65 slots."""

    @classmethod
    def setUpClass(cls):
        from test_b780_b4_economy import _sample
        cls.body, cls.plan = _sample()

    def test_a_list_past_65_releases_a_practice_squad_player_not_a_53_man(self):
        plan = copy.deepcopy(self.plan)
        plan["room_policy"] = "ir"
        team = plan["teams"][0]
        team["active"] += [plan["free_agents"].pop(0) for _ in range(53 - len(team["active"]))]
        team["reserves"] = [plan["free_agents"].pop(0) for _ in range(12)]
        injured = plan["free_agents"].pop(0)
        next(r for r in plan["players"] if r["index"] == injured).update(status="RES", team="T0", gsis_id="00-0000042")
        out, receipt = refresh.apply_body(self.body, plan)
        doc = rr.RosterDocument(out, scheme="one_pool", reference_year=2026)
        ir = receipt["injured_reserve"]
        self.assertEqual(ir["released_for_room"], 1)
        self.assertEqual(ir["released_from_practice_squad"], ir["released_players"])
        self.assertEqual(len(doc.teams[0].slots), 54)                         # the 53 and the injured man
        self.assertEqual(len(doc.reserves[0]), 11)
        self.assertEqual({by.index for by in doc.team_players(0)}, set(team["active"]) | {injured})
        self.assertEqual(refresh.apply_body(out, plan)[0], out)

    def test_a_replay_releases_the_same_practice_squad_player_even_with_a_contract_correction(self):
        # the release roster: CAR's Claudin Cherelus (practice squad, OTC correction 20 -> 29) is released for room;
        # a replay on the output found his cleared block and refused ("holds neither contract")
        plan = copy.deepcopy(self.plan)
        plan["room_policy"] = "ir"
        team = plan["teams"][0]
        team["active"] += [plan["free_agents"].pop(0) for _ in range(53 - len(team["active"]))]
        team["reserves"] = [plan["free_agents"].pop(0) for _ in range(12)]
        injured = plan["free_agents"].pop(0)
        next(r for r in plan["players"] if r["index"] == injured).update(status="RES", team="T0", gsis_id="00-0000042")
        first, receipt = refresh.apply_body(self.body, plan)
        gone = receipt["injured_reserve"]["released_from_practice_squad"]
        self.assertEqual(len(gone), 1)
        from test_b780_b4_economy import _set
        kept = {p.index for p in rr.RosterDocument(first, scheme="one_pool", reference_year=2026).reserve_players(0)}
        (index,) = set(team["reserves"]) - kept
        was = dict(contract_value=20, contract_length=1, contract_remaining=1, contract_type=2, contract_bonus=0)
        body = _set(self.body, {index: was})
        plan["contract_corrections"] = [dict(index=index, first="x", last="y", was=was,
                                             fields={**was, "contract_value": 29},
                                             source="https://example.org/otc", rule="test")]
        out, receipt = refresh.apply_body(body, plan)
        self.assertEqual(receipt["injured_reserve"]["released_from_practice_squad"], gone)
        self.assertEqual(refresh.apply_body(out, plan)[0], out)


if __name__ == "__main__":
    unittest.main()
