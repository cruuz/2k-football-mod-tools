"""b81 starters: the 2026-12-22 refresh (tools/b81/b81_starters_refresh.py).

The unit tests need nothing private. The document tests read the staged 128 MB roster document named by
NFL2K5_B81_STARTERS_ROSTER (a release source, never in the repository)."""
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "b81")]

import b81_starters_refresh as starters  # noqa: E402

PAGE = """<table><caption><span>Practice Squad</span></caption><tr><td>Jos\u00e9 Back Jr.</td><td>7</td><td>QB</td></tr>
</table><table><caption>Active</caption><tr><td>Sam Arm</td><td>12</td><td>QB</td></tr></table>"""


def row(gsis, first, last, team, status, number, week="15"):
    return {"gsis_id": gsis, "first_name": first, "football_name": first, "last_name": last,
            "full_name": f"{first} {last}", "team": team, "status": status, "jersey_number": number,
            "position": "QB", "week": week}


class ClubPageTests(unittest.TestCase):
    def test_a_club_page_wins_for_club_section_and_number(self):
        rows = [row("1", "Jose", "Back", "BUF", "ACT", "9"), row("2", "Sam", "Arm", "LA", "INA", "3")]
        changes, unmatched = starters.official_rows(rows, {"LAR": starters.club_page(PAGE)})
        self.assertEqual(unmatched, [])
        self.assertEqual((rows[0]["team"], rows[0]["status"], rows[0]["jersey_number"]), ("LAR", "DEV", "7"))
        # a game-day inactive stays inactive (he is on the 53), and the nflverse club code is kept
        self.assertEqual((rows[1]["team"], rows[1]["status"], rows[1]["jersey_number"]), ("LA", "INA", "12"))
        self.assertEqual(len(changes), 2)

    def test_a_pin_overrides_the_page_section(self):
        rows = [row("1", "Jose", "Back", "LA", "ACT", "9")]
        starters.official_rows(rows, {"LAR": starters.club_page(PAGE)}, {("LAR", "Jos\u00e9 Back Jr."): "ACT"})
        self.assertEqual(rows[0]["status"], "ACT")


STAGED = Path(os.environ.get("NFL2K5_B81_STARTERS_ROSTER", "") or "missing")
# (club, the quarterbacks in the order the depth chart holds them)
QUARTERBACKS = {
    "CLE": ["Shedeur Sanders"], "MIA": ["Kyle McCord", "Brady Cook"],                 # 12/31: Malik Willis on injured reserve
    "ATL": ["Daniel Jones", "Andy Dalton", "Jack Strand"], "NO": ["Spencer Rattler", "Zach Wilson"],   # Shough on IR 12/30
    # 12/31: Drew Allar named the week 17 starter after Will Howard was benched; Rudolph is out (hamstring)
    "PIT": ["Drew Allar", "Will Howard"], "JAX": ["Trevor Lawrence", "Quinn Ewers"],
    "ARI": ["Carson Beck"], "MIN": ["Kirk Cousins", "Kyler Murray"],                  # Carson Wentz waived 12/31
    "BAL": ["Jacoby Brissett"],                                                        # Lamar Jackson on IR (thumb surgery)
}


class FullClubTests(unittest.TestCase):
    """b82: who keeps his place and who goes where a club has no room."""

    def plan(self, squad=2, reserve=1):
        rows, active, reserves = [], [], []
        def man(index, status, position, rank, **more):
            rows.append({"index": index, "gsis_id": f"g{index}", "first": "Man", "last": str(index), "team": "BAL", "status": status,
                         "fields": {"position": position, "depth_rank": rank, "depth_side": rank}, **more})
        for i in range(53):
            man(i, "ACT", 3 + i % 4, i // 4), active.append(i)
        for i in range(53, 53 + squad):
            man(i, "DEV", 3, 7), reserves.append(i)
        for i in range(80, 80 + reserve):
            man(i, "RES", 3, 7)
        team = {"team": "BAL", "index": 0, "active": active, "reserves": reserves, "specialists": {}}
        return {"players": rows, "teams": [team], "free_agents": []}, {r["index"]: r for r in rows}, team

    CHARTS = [{"team": "BAL", "gsis_id": "g80", "pos_rank": "1", "pos_grp": "Base", "pos_abb": "QB", "dt": "2026-10-05"}]

    def table(self, weeks, finding="knee"):
        return {"players": [{"gsis_id": "g80", "team": "BAL", "name": "Man 80", "weeks": weeks, "finding": finding, "basis": "x"}]}

    def test_a_starter_back_within_weeks_stays_and_the_least_used_backup_goes_down(self):
        plan, rows, team = self.plan()
        snaps = {r["gsis_id"]: [100, 60] for r in plan["players"]}
        snaps["g50"] = [3, 90]
        del snaps["g49"]                                        # not listed: he stays
        report = starters.apply_injuries(plan, self.table(1), self.CHARTS, snaps)
        self.assertEqual(report["to_practice_squad_for_a_starter"], ["BAL Man 50 for Man 80"])
        self.assertIn(80, team["active"])
        self.assertEqual((len(team["active"]), rows[80]["status"], rows[80]["injury_now"]["weeks"]), (53, "ACT", 1))
        self.assertIn(50, team["reserves"])

    def test_a_backup_stays_on_injured_reserve(self):
        plan, rows, team = self.plan()
        for weeks in (2, 0):                                    # hurt, and healthy again (an illness has no finding)
            report = starters.apply_injuries(plan, self.table(weeks, None if not weeks else "knee"), [dict(self.CHARTS[0], pos_rank="2")])
            self.assertEqual(report["stays_on_reserve_no_room"], ["BAL Man 80"])
            self.assertEqual((rows[80]["status"], len(team["active"])), ("RES", 53))
        self.assertEqual(rows[80]["ir_weeks"], 4)

    def test_the_mark_for_who_starts_when_healthy_is_only_on_injured_reserve(self):
        plan, rows, _team = self.plan(reserve=2)
        rows[3]["starts_healthy"] = True                        # an old mark goes
        self.assertEqual(starters.mark_regulars(plan, {"g3", "g80", "g54"}), 1)
        self.assertEqual([i for i, r in rows.items() if r.get("starts_healthy")], [80])

    def test_a_full_club_gives_up_the_squad_men_with_the_fewest_snaps(self):
        plan, rows, team = self.plan(squad=6, reserve=9)        # 68 men
        snaps = {r["gsis_id"]: [r["index"], 60] for r in plan["players"]}
        snaps["g57"], snaps["g55"], snaps["g54"] = [0, 60], [5, 80], [5, 79]          # equal snaps: the lower rated first
        gone = starters.trim_full_clubs(plan, snaps, {"BAL Man 53"})
        self.assertEqual(plan["free_agents"], [57, 54, 55])     # 53 has fewer, but he came off the 53 today
        self.assertEqual([rows[i]["status"] for i in plan["free_agents"]], ["CUT"] * 3)
        self.assertEqual((len(gone), len(team["active"]), len(team["reserves"])), (3, 53, 3))

    def test_without_a_squad_a_backup_of_the_53_goes(self):
        plan, _rows, team = self.plan(squad=0, reserve=13)      # 66 men
        snaps = {r["gsis_id"]: [50, 60] for r in plan["players"]}
        snaps["g2"], snaps["g40"] = [0, 60], [1, 60]                        # 2 stands on the first line
        self.assertEqual(starters.trim_full_clubs(plan, snaps), ["BAL Man 40, 1 snaps, the 53"])
        self.assertNotIn(40, team["active"])


@unittest.skipUnless(STAGED.is_file(), "staged roster document (NFL2K5_B81_STARTERS_ROSTER) absent")
class StagedRosterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = json.loads(STAGED.read_text(encoding="utf-8"))["roster_refresh"]
        cls.rows = {r["index"]: r for r in cls.plan["players"]}

    def passers(self, club):
        team, = [t for t in self.plan["teams"] if t["team"] == club]
        found = [self.rows[i] for i in team["active"] if i in self.rows and self.rows[i]["fields"].get("position") == 0
                 and self.rows[i]["status"] != "RES"]
        return [f"{r['first']} {r['last']}" for r in sorted(found, key=lambda r: r["fields"]["depth_rank"])]

    def test_quarterback_order(self):
        for club, order in QUARTERBACKS.items():
            self.assertEqual(self.passers(club)[:len(order)], order, club)

    def test_todays_injuries(self):
        by_name = {f"{r['first']} {r['last']}": r for r in self.plan["players"]}
        for name, weeks in (("Tyler Shough", 8), ("Michael Penix", 2), ("Deshaun Watson", 18), ("Jalen Hurts", 12)):
            self.assertEqual(by_name[name]["injury_now"]["weeks"], weeks, name)
        self.assertEqual(by_name["Tyler Shough"]["status"], "RES")                     # 12/31: on injured reserve since 12/30
        self.assertIn(by_name["Michael Penix"]["status"], ("ACT", "INA"))              # back from it, hurt under four weeks
        self.assertNotIn("injury_now", by_name["Derwin James"])
        for row in self.plan["players"]:
            now = row.get("injury_now")
            if now and row["status"] in ("ACT", "INA", "RES"):
                self.assertEqual(row["status"] == "RES", now["weeks"] >= 4, row["last"])

    def test_the_rams_keep_stoll(self):
        row, = [r for r in self.plan["players"] if (r["first"], r["last"]) == ("Jack", "Stoll")]
        team, = [t for t in self.plan["teams"] if t["team"] == "LAR"]
        reserve = sum(r["status"] == "RES" and r["team"] == "LAR" for r in self.plan["players"])
        self.assertIn(row["index"], team["active"])
        self.assertLessEqual(len(team["active"]) + reserve, 65)

    def test_every_club_fits(self):
        for team in self.plan["teams"]:
            self.assertLessEqual(len(team["reserves"]), 16, team["team"])
            healthy = [i for i in team["active"] if i not in self.rows or self.rows[i]["status"] != "RES"]
            self.assertLessEqual(len(healthy), 53, team["team"])
            numbers = [self.rows[i]["fields"]["jersey"] for i in healthy if i in self.rows]
            self.assertEqual(len(numbers), len(set(numbers)), team["team"])


if __name__ == "__main__":
    unittest.main()
