"""b81 stream-career: veteran free agents and club veterans whose Player Card showed NO career stats (Josh Johnson,
Blake Bortles, Tim Tebow, Johnny Manziel, Brian Hoyer: 13-19 years pro and an empty card).

Cause: the created-history spec (Oct 28) only names the 763 players the free-agent and refresh passes created then; the
11/25 roster later added hundreds of veterans whose records carry no history stream, and nothing wrote them one.  The
spec now carries a ``backfill`` tier (generated from the finished roster by ``b779_fh1_history_data.py backfill``)."""

import copy
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
for _entry in (_REPO_ROOT, _REPO_ROOT / "tools" / "b77"):
    if str(_entry) not in sys.path:
        sys.path.insert(0, str(_entry))

from mod_editor.core import nfl2k5_career_stats as cs
from mod_editor.core import nfl2k5_created_history as ch
from tests.mod_editor.test_b779_fh1_years_in_league import body_for, native, words_by_year

import b779_fh1_history_data as hd

HISTORY = json.loads((_REPO_ROOT / "mod_editor" / "data" / "nfl2k5_created_history_2026.v1.json").read_text(encoding="utf-8"))
VETS = {"Josh Johnson": ("1986-05-15", 19), "Blake Bortles": ("1992-04-28", 13), "Tim Tebow": ("1987-08-14", 17),
        "Johnny Manziel": ("1992-12-06", 13), "Brian Hoyer": ("1985-10-13", 18)}


def person(name):
    return next(p for p in HISTORY["players"] if f"{p['first']} {p['last']}" == name)


class ShippedBackfillDataTests(unittest.TestCase):
    def test_the_named_veterans_have_sourced_seasons_in_the_spec(self):
        for name, (birth, years) in VETS.items():
            p = person(name)
            self.assertEqual((p["birth_date"], p["years_pro"]), (birth, years), name)
            self.assertGreaterEqual(len(p["seasons"]), 2, name)
            self.assertEqual(p["years_pro"], hd.years_pro_for(p["entry_year"]), name)

    def test_backfill_tier_is_recorded_and_ranked_after_the_original_players(self):
        tier = HISTORY["backfill"]
        self.assertEqual(tier["first_rank"], 763)
        self.assertEqual(len(HISTORY["players"]), 763 + tier["players_added"])
        self.assertGreater(tier["players_added"], 250)
        for pin in tier["sources"].values():
            self.assertRegex(pin["sha256"], "^[0-9a-f]{64}$")

    def test_every_backfill_identity_is_unique_and_representable(self):
        seen = set()
        for p in HISTORY["players"][HISTORY["backfill"]["first_rank"]:]:
            key = (p["birth_date"], p["last"].casefold(), p["first"].casefold())
            self.assertNotIn(key, seen)
            seen.add(key)
            words = ch.season_words(p, p["years_pro"], 2026)            # raises when a season cannot sit in its slot
            self.assertTrue(words, p["last"])
            self.assertTrue(all(p["entry_year"] <= s["year"] <= 2025 for s in p["seasons"]), p["last"])


class VeteranCardTests(unittest.TestCase):
    def apply(self, names, **kwargs):
        players = [person(n) for n in names]
        body = body_for(players, **kwargs)
        spec = copy.deepcopy(HISTORY)
        spec["players"] = [p for p in spec["players"] if f"{p['first']} {p['last']}" in names]
        out, receipt = ch.apply_body(body, spec)
        return cs.decode_body(out), receipt, players

    def test_veterans_with_an_empty_card_get_latest_season_team_and_a_whole_career_total(self):
        names = ["Josh Johnson", "Blake Bortles"]
        doc, receipt, players = self.apply(names)
        self.assertEqual(receipt["players_written"], 2)
        for index, p in enumerate(players):
            rows = words_by_year(doc, ("primary", index), p["years_pro"])
            newest = max(s["year"] for s in p["seasons"])
            latest = next(s for s in p["seasons"] if s["year"] == newest)
            self.assertIn(newest, rows, p["last"])
            self.assertFalse(rows[newest][0].folded)
            self.assertEqual(rows[newest][87].raw & 0xFFFF, latest["team_index"] + 1, p["last"])   # TEAM column
            # every sourced game is on the card: latest row plus the folded older row
            games = sum(cs.Word(w).raw & 0xFFFF for w in doc.history_words[("primary", index)] if cs.Word(w).field == 0)
            self.assertEqual(games, sum(s["stats"]["games"] for s in p["seasons"]), p["last"])
            # passing yards of the career are whole (signed 16-bit words, folded or not)
            yards = sum(cs.Word(w).value(cs.BY_ID[8]) for w in doc.history_words[("primary", index)] if cs.Word(w).field == 8)
            self.assertEqual(yards, sum(s["stats"].get("passing_yards", 0) for s in p["seasons"]), p["last"])

    def test_the_pool_of_the_11_25_roster_has_room_for_every_veteran_at_the_base_level(self):
        """The preview roster used 35,028 dwords before history (41,936 minus the 6,908 history words of the first 763) and the old HEADROOM (8,000) left the whole
        backfill nothing: it must still keep 5,000 free for the first franchise season and give nobody 'none'."""
        items = [(rank, p["years_pro"], ch.season_words(p, p["years_pro"], 2026), bool(p.get("full")))
                 for rank, p in enumerate(HISTORY["players"])]
        free = 50000 - 35028 - ch.HISTORY_RESERVE
        chosen, levels = ch.allocate(items, max(free - ch.HEADROOM, 0), free)
        self.assertEqual(levels["none"], 0)
        self.assertEqual(levels["latest"], 0)
        self.assertGreaterEqual(50000 - 35028 - sum(len(w) for w in chosen), 5000 + ch.HISTORY_RESERVE)
        first = HISTORY["backfill"]["first_rank"]
        for j in range(first, len(items)):
            self.assertTrue(chosen[j], HISTORY["players"][j]["last"])


class BackfillBuilderTests(unittest.TestCase):
    """tools/b77/b779_fh1_history_data.py backfill, on a tiny synthetic nflverse directory."""

    def make_dir(self, tmp):
        d = Path(tmp)
        (d / "FETCHED_AT.txt").write_text("2026-12-03T14:21:49Z\n", encoding="utf-8")
        (d / "players.csv").write_text(
            "gsis_id,first_name,common_first_name,football_name,last_name,birth_date,pfr_id\n"
            "00-1,Joshua,Josh,Josh,Johnson,1986-05-15,JohnJo00\n"
            "00-2,Tim,,,Wright,1990-01-01,WrigTi00\n00-3,Tom,,,Wright,1990-01-01,WrigTo00\n", encoding="utf-8")
        for year in range(2000, 2027):
            rows = ["season,team,gsis_id,first_name,last_name,birth_date,week,entry_year\n"]
            if year >= 2008:
                rows.append(f"{year},WAS,00-1,Joshua,Johnson,1986-05-15,18,2008\n")
            (d / f"roster_{year}.csv").write_text("".join(rows), encoding="utf-8")
        for year in range(2000, 2026):
            rows = ["player_id,season_type,games,recent_team,attempts,completions,passing_yards\n"]
            if year in (2009, 2010, 2025):
                rows.append(f"00-1,REG,5,WAS,50,30,300\n")
            (d / f"stats_player_reg_{year}.csv").write_text("".join(rows), encoding="utf-8")
        for year in range(2013, 2026):
            (d / f"snap_counts_{year}.csv").write_text("game_id,game_type,pfr_player_id,offense_snaps,defense_snaps,st_snaps\n", encoding="utf-8")
        return d

    def roster(self):
        def row(first, last, birth, count):
            return dict(first=first, last=last, birth=birth, position=0, count=count, stream=None)
        had = [(3 << 23) | (0 << 16) | 9 | 0x80000000]
        return native([row("Josh", "Johnson", dt.date(1986, 5, 15), 19), row("Tim", "Wright", dt.date(1990, 1, 1), 5), row("Pat", "Wright", dt.date(1990, 1, 1), 5),
                       row("Rook", "Ie", dt.date(2003, 1, 1), 1),
                       dict(first="Has", last="History", birth=dt.date(1991, 1, 1), position=0, count=6, stream=had)])

    def test_only_unambiguous_zero_history_veterans_with_matching_years_pro_are_added(self):
        spec = {"schema": ch.SCHEMA, "players": [], "base_year": 2026, "sources": {}}
        with tempfile.TemporaryDirectory() as tmp:
            out, summary = hd.backfill(self.make_dir(tmp), self.roster(), spec)
        self.assertEqual([f"{p['first']} {p['last']}" for p in out["players"]], ["Josh Johnson"])
        added = out["players"][0]
        self.assertEqual((added["gsis_id"], added["entry_year"], added["years_pro"]), ("00-1", 2008, 19))
        self.assertEqual([s["year"] for s in added["seasons"]], [2009, 2010, 2025])
        self.assertEqual(added["seasons"][-1]["team_index"], 25)
        # two Wrights share a birth date and surname: the first name picks Tim (who has no roster row, so no entry year),
        # nothing picks Pat, so he is reported and not guessed
        self.assertEqual(summary["skipped"], {"no_entry_year": 1, "no_unique_nflverse_identity": 1})
        self.assertEqual(out["backfill"]["players_added"], 1)

    def test_a_veteran_with_a_different_years_pro_is_reported_never_guessed(self):
        spec = {"schema": ch.SCHEMA, "players": [], "base_year": 2026, "sources": {}}
        body = native([dict(first="Josh", last="Johnson", birth=dt.date(1986, 5, 15), position=0, count=14, stream=None)])
        with tempfile.TemporaryDirectory() as tmp:
            out, summary = hd.backfill(self.make_dir(tmp), body, spec)
        self.assertEqual(out["players"], [])
        self.assertEqual(summary["skipped"], {"years_pro_differs": 1})


if __name__ == "__main__":
    unittest.main()
