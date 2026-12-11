"""b81 RC reviews 2 and 3 (12/10): every position row of every club holds a healthy player of its own.

The Titans opened beta 81 with four free safeties and no strong safety on the 53 (v0.9: one SS, three FS), so their SS
depth row was empty. The 11/25 chart lists Tony Adams and Terrell Burgess at SS (ranks 1 and 2); the refresh keeps an
existing record's own position and both are coded FS. The writer now fills a row the 53 leaves empty with the players
the dated chart lists at that slot (nfl2k5_roster_refresh._fill_empty_rows); fullback is exempt (a club may carry none,
economy revision 15).
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests/mod_editor")]

from mod_editor.core import nfl2k5_roster_refresh as refresh  # noqa: E402

FS, SS, CB = 5, 6, 4


class Record:
    def __init__(self, position, rank, side):
        self.values = {"position": position, "depth_rank": rank, "depth_side": side}

    def get(self, key):
        return self.values[key]

    def set(self, key, value):
        self.values[key] = value


class Player:
    def __init__(self, position, rank, side):
        self.record = Record(position, rank, side)


def row(index, abb, rank):
    return {"index": index, "depth_source": {"pos_abb": abb, "pos_rank": str(rank)}}


class FillEmptyRows(unittest.TestCase):
    def titans(self):
        # four FS-coded safeties: Adams (chart SS1), Winston (FS1), Burgess (SS2), Oliver (FS2); a corner
        by = {1: Player(FS, 0, 2), 2: Player(FS, 1, 0), 3: Player(FS, 2, 1), 4: Player(FS, 3, 3), 5: Player(CB, 0, 2)}
        rows = [row(1, "SS", 1), row(2, "FS", 1), row(3, "SS", 2), row(4, "FS", 2), row(5, "LCB", 1)]
        return by, rows, [{"team": "TEN", "active": [1, 2, 3, 4, 5]}]

    def test_the_chart_strong_safeties_fill_the_empty_row_and_both_chains_close(self):
        by, rows, teams = self.titans()
        recoded = refresh._fill_empty_rows(by, rows, teams)
        self.assertEqual(recoded, [("TEN", 1, FS, SS), ("TEN", 3, FS, SS)])
        seat = {i: (p.record.get("position"), p.record.get("depth_rank"), p.record.get("depth_side")) for i, p in by.items()}
        self.assertEqual(seat[1], (SS,) + refresh.native_depth_pair(0))       # Adams SS1
        self.assertEqual(seat[3], (SS,) + refresh.native_depth_pair(1))       # Burgess SS2
        self.assertEqual(seat[2], (FS,) + refresh.native_depth_pair(0))       # Winston FS1
        self.assertEqual(seat[4], (FS,) + refresh.native_depth_pair(1))       # Oliver FS2
        self.assertEqual(refresh._fill_empty_rows(by, rows, teams), [])       # a replay changes nothing

    def test_a_position_is_never_emptied_to_fill_another(self):
        by = {1: Player(FS, 0, 2), 2: Player(CB, 0, 2)}
        rows = [row(1, "SS", 1), row(2, "LCB", 1)]
        self.assertEqual(refresh._fill_empty_rows(by, rows, [{"team": "T", "active": [1, 2]}]), [])
        self.assertEqual(by[1].record.get("position"), FS)

    def test_fullback_is_exempt(self):
        by = {1: Player(7, 0, 2), 2: Player(7, 1, 0), 3: Player(7, 2, 1), 4: Player(7, 3, 3)}
        rows = [row(1, "FB", 1), row(2, "RB", 1), row(3, "RB", 2), row(4, "RB", 3)]
        self.assertEqual(refresh._fill_empty_rows(by, rows, [{"team": "T", "active": [1, 2, 3, 4]}]), [])


class FillOrder(unittest.TestCase):
    """Gemini review of fix/b81-roster-1210, defect 3: a filled row is ordered by the dated chart, not by the rows the
    players held at their old position, and a recoded player from the overflow row is seated too."""

    def test_the_chart_order_wins_over_the_old_rows(self):
        # chart SS1 held FS row 3, chart SS2 held FS row 1; two more FS keep FS at its minimum
        by = {1: Player(FS, 3, 3), 2: Player(FS, 1, 0), 3: Player(FS, 0, 2), 4: Player(FS, 2, 1)}
        rows = [row(1, "SS", 1), row(2, "SS", 2), row(3, "FS", 1), row(4, "FS", 2)]
        refresh._fill_empty_rows(by, rows, [{"team": "T", "active": [1, 2, 3, 4]}])
        seat = lambda i: (by[i].record.get("position"), by[i].record.get("depth_rank"), by[i].record.get("depth_side"))  # noqa: E731
        self.assertEqual(seat(1), (SS,) + refresh.native_depth_pair(0))
        self.assertEqual(seat(2), (SS,) + refresh.native_depth_pair(1))
        self.assertEqual(seat(3), (FS,) + refresh.native_depth_pair(0))
        self.assertEqual(seat(4), (FS,) + refresh.native_depth_pair(1))

    def test_a_recoded_player_from_the_overflow_row_takes_the_first_row(self):
        by = {i: Player(FS, *refresh.native_depth_pair(i - 1)) for i in range(1, 9)}    # the 8th sits at (7, 7)
        rows = [row(8, "SS", 1)] + [row(i, "FS", i) for i in range(1, 8)]
        self.assertEqual(refresh._fill_empty_rows(by, rows, [{"team": "T", "active": list(range(1, 9))}]),
                         [("T", 8, FS, SS)])
        self.assertEqual((by[8].record.get("depth_rank"), by[8].record.get("depth_side")), refresh.native_depth_pair(0))


class FillThenCut(unittest.TestCase):
    """Gemini review of fix/b81-roster-1210, defect 2: the room rule (_rejoin_injured / _make_room) used to read a
    player's position from his refresh row, after _fill_empty_rows had recoded the record, so a recoded strong safety
    counted as a free safety and could be the one released for an injured player, emptying the row again."""

    def test_a_recoded_strong_safety_is_not_released_for_room(self):
        import copy
        from test_b780_b4_economy import _sample
        from mod_editor.core import nfl2k5_roster_records as rr
        body, plan = _sample()
        plan = copy.deepcopy(plan)
        extra = plan["free_agents"][:11]
        for index in extra:
            plan["free_agents"].remove(index)
        team = plan["teams"][0]
        team["active"] += extra                                   # 53, all WR
        injured = plan["free_agents"][0]
        plan["free_agents"].remove(injured)
        rows = {r["index"]: r for r in plan["players"]}
        rows[injured].update(status="RES", team="T0")
        safety, fs1, fs2 = team["active"][:3]
        for index in team["active"]:
            rows[index]["depth_source"] = {"pos_abb": "WR", "pos_rank": "1"}
        rows[safety]["depth_source"] = {"pos_abb": "SS", "pos_rank": "2"}       # the only one not a chart starter
        rows[fs1]["depth_source"] = {"pos_abb": "FS", "pos_rank": "1"}
        rows[fs2]["depth_source"] = {"pos_abb": "FS", "pos_rank": "1"}
        for index in (safety, fs1, fs2):
            rows[index]["fields"] = {"position": FS}
        out, receipt = refresh.apply_body(body, plan)
        self.assertEqual(receipt["positions_recoded"][:1], [f"T0 {rr.RosterDocument(out, scheme='one_pool', reference_year=2026).by_pool('primary')[safety].display} FS -> SS"])
        doc = rr.RosterDocument(out, scheme="one_pool", reference_year=2026)
        primary = doc.by_pool("primary")
        self.assertEqual(doc.club_of(primary[safety]), 0)
        self.assertEqual(primary[safety].record.get("position"), SS)
        self.assertEqual(receipt["injured_reserve"]["released_for_room"], 1)
        self.assertEqual(refresh.apply_body(out, plan)[0], out)


ROSTER_EDITS = os.environ.get("NFL2K5_B81_ROSTER_EDITS", "")
RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", "/nonexistent"))


@unittest.skipUnless(ROSTER_EDITS and Path(ROSTER_EDITS).is_file() and RETAIL.is_file(),
                     "NFL2K5_B81_ROSTER_EDITS (the staged 128 MB roster edits) or the retail disc absent")
class ReleaseRosterRows(unittest.TestCase):
    def test_every_club_row_but_fullback_has_a_healthy_player(self):
        import json
        from mod_editor.core import nfl2k5_roster_records as rr
        from tools.franchise_economy import release_contracts as rc
        doc = json.loads(Path(ROSTER_EDITS).read_text(encoding="utf-8"))
        view = rr.RosterDocument(rc.written_body(doc, 128), scheme="one_pool", reference_year=2026, modern_ir=True)
        empty = []
        for team in view.teams[:32]:
            injured = view.projected_ir_players(team.index)
            codes = {p.record.values["position"] for p in view.team_players(team.index) if p.offset not in injured}
            empty += [(team.abbreviation, rr.position_name(c, "one_pool")) for c in range(17)
                      if c not in refresh.ROW_EXEMPT and c not in codes]
        self.assertEqual(empty, [])


if __name__ == "__main__":
    unittest.main()
