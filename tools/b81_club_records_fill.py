#!/usr/bin/env python3
"""Club records that only the club's own media guide lists (job b81-history): ``data/nfl2k5_club_records_guides_2026.json``.

``tools/b780_franchise_leaders_build.py`` ships a club record only when the club's 2026 media guide and a second source agree, so
many cells of Team History > RECORDS stayed empty.  This file fills those cells, and only those, with the guide's own figure (the
club's official list, page number kept).  A row is left out when another source contradicts it, when a nflverse season or game since
1999 beats it, or when the guide prints no list.  Completions are not in the guides: they come from the nflverse season totals
1999-2025, or from ``COMPLETIONS_BEFORE_1999`` where a passer of the club had more in an earlier season.

The same holds for the career top threes (Team History > LEADERS): a list that is not complete with two sources is the club's own
printed one.  ``SOURCED`` has the few cells no guide prints (the Ravens' guide has no record section) and ``PLAYOFFS`` the league's
playoff game records, each with its source, read on 2026-12-22.  What has no source stays empty, and the page leaves the category out.

  python3 tools/b81_club_records_fill.py build [--nflverse DIR]    write the file (without DIR the completions are kept as they are)
  python3 tools/b81_club_records_fill.py check                     the shipped guide rows are what the evidence file gives
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/nfl2k5_club_records_guides_2026.json"
EVIDENCE = ROOT / "data/nfl2k5_franchise_leaders_evidence_2026.json"
LEADERS = ROOT / "data/nfl2k5_franchise_leaders_2026.json"
SCHEMA = "nfl2k5_club_records_guides/v1"
CLUB_TODAY = {"STL": "LAR", "SD": "LAC", "OAK": "LV", "LA": "LAR"}
# a club's most completions in a season before 1999, where the season since then with the most does not beat it, and the most of
# any other club's passer then: statmuse.com lists 345 (25th) and more, and names the Browns' and the Panthers' best seasons
COMPLETIONS_BEFORE_1999 = {"TEN": ("Warren Moon", 1991, 404), "CLE": ("Brian Sipe", 1980, 337)}
COMPLETIONS_KNOWN = {"CAR"}
COMPLETIONS_OTHERS = 345
COMPLETIONS_HIGH = {"NE": 400, "MIA": 385, "MIN": 377, "GB": 363, "LAC": 360, "JAX": 353, "DEN": 348, "SF": 347, "DET": 346, "NO": 346, "KC": 346}
NFLVERSE, WIKI = "nflverse player totals 1999-2025", "Wikipedia player article"
SOURCED = [  # club, kind, category, name, value (sacks in half sacks), season, position, other holders, source
    ("BAL", "season", "sacks_half", "Elvis Dumervil", 34, 2014, "OLB", 0, NFLVERSE),
    ("BAL", "season", "interceptions", "Ed Reed", 9, 2008, "FS", 1, NFLVERSE),
    ("BAL", "game", "passing_td", "Lamar Jackson", 5, 2024, "QB", None, NFLVERSE),
    ("BAL", "game", "rushing_yards", "Jamal Lewis", 295, 2003, "HB", 0, NFLVERSE),
    ("BAL", "game", "rushing_td", "Derrick Henry", 4, 2025, "HB", 0, NFLVERSE),
    ("BAL", "game", "receptions", "Steve Smith", 13, 2015, "WR", 0, NFLVERSE),
    ("BAL", "game", "receiving_yards", "Qadry Ismail", 258, 1999, "WR", 0, NFLVERSE),
    ("BAL", "game", "receiving_td", "Marcus Robinson", 4, 2003, "WR", 0, NFLVERSE),
    ("BAL", "game", "sacks_half", "Peter Boulware", 8, 2001, "OLB", 0, NFLVERSE),
    ("HOU", "game", "sacks_half", "Connor Barwin", 8, 2011, "OLB", 0, NFLVERSE),
    ("TEN", "season", "sacks_half", "Elvin Bethea", 34, 1973, "DE", 0, "club media guide (counts the years before 1982)"),
    ("WAS", "game", "interceptions", "DeAngelo Hall", 4, 2010, "CB", 2, WIKI + " (ties the NFL record: Baugh 1943, Sandifer 1948)"),
    ("WAS", "game", "rushing_td", "Larry Brown", 4, 1973, "HB", 0, WIKI + " (four is also the club's touchdown record, Dick James 1961)"),
]
SOURCED_CAREER = {
    ("BAL", "passing_yards"): (NFLVERSE, ("Joe Flacco", 38245, "QB"), ("Lamar Jackson", 22608, "QB"), ("Kyle Boller", 7846, "QB")),
    ("BAL", "passing_td"): (NFLVERSE + "; statmuse.com for 1996-97", ("Joe Flacco", 212, "QB"), ("Lamar Jackson", 187, "QB"),
                            ("Vinny Testaverde", 51, "QB")),
    ("BAL", "rushing_yards"): (NFLVERSE + "; statmuse.com", ("Jamal Lewis", 7801, "HB"), ("Lamar Jackson", 6522, "QB"),
                               ("Ray Rice", 6180, "HB")),
    ("BAL", "rushing_td"): (NFLVERSE, ("Jamal Lewis", 45, "HB"), ("Ray Rice", 37, "HB"), ("Lamar Jackson", 35, "QB")),
    ("BAL", "receptions"): (NFLVERSE, ("Mark Andrews", 484, "TE"), ("Derrick Mason", 471, "WR"), ("Todd Heap", 467, "TE")),
    ("BAL", "receiving_yards"): (NFLVERSE, ("Mark Andrews", 5952, "TE"), ("Derrick Mason", 5777, "WR"), ("Todd Heap", 5492, "TE")),
    ("BAL", "receiving_td"): (NFLVERSE, ("Mark Andrews", 56, "TE"), ("Todd Heap", 41, "TE"), ("Torrey Smith", 30, "WR")),
    ("BAL", "sacks_half"): (WIKI, ("Terrell Suggs", 265, "OLB"), ("Peter Boulware", 140, "OLB"), ("Michael McCrary", 102, "DE")),
    ("LAR", "sacks_half"): ("cbssports.com 2021-10-08, therams.com; official since 1982", ("Aaron Donald", 222, "DT"),
                            ("Leonard Little", 175, "DE"), ("Kevin Greene", 145, "OLB")),
    ("WAS", "interceptions"): (WIKI + "; eatdrinkandsleepfootball.com", ("Darrell Green", 54, "CB"), ("Brig Owens", 36, "SS"),
                               ("Sammy Baugh", 31, "QB")),
}
PLAYOFFS = [  # category, value, source, holders (name, season, club, position)
    ("passing_yards", 505, NFLVERSE, ("Tom Brady", 2017, "NE", "QB")),
    ("passing_td", 6, NFLVERSE + "; " + WIKI, ("Daryle Lamonica", 1969, "LV", "QB"), ("Steve Young", 1994, "SF", "QB"),
     ("Tom Brady", 2011, "NE", "QB")),
    ("completions", 47, NFLVERSE, ("Ben Roethlisberger", 2020, "PIT", "QB")),
    ("rushing_yards", 248, WIKI, ("Eric Dickerson", 1985, "LAR", "HB")),
    ("rushing_td", 5, WIKI, ("Ricky Watters", 1993, "SF", "HB")),
    ("receptions", 15, NFLVERSE, ("Darren Sproles", 2011, "NO", "HB"), ("James White", 2018, "NE", "HB")),
    ("receiving_yards", 240, "pro-football-reference.com playoff game leaders", ("Eric Moulds", 1998, "BUF", "WR")),
    ("receiving_td", 4, NFLVERSE, ("Gabe Davis", 2021, "BUF", "WR")),
    ("sacks_half", 9, NFLVERSE + "; pro-football-reference.com", ("Willie McGinest", 2005, "NE", "OLB")),
    ("interceptions", 4, WIKI, ("Vernon Perry", 1979, "TEN", "SS")),
]
# tackles were never an official figure: a club's own count above the league record shown beside it stays out
TACKLES_AT_MOST = {"game": 24, "season": 214}
NAMES = {"Gradishar": "Randy Gradishar", "Dick (Night Train) Lane": "Dick Lane"}
# the evidence file's position is wrong or of a later namesake
POSITIONS = {"Kellen Winslow": "TE", "Terry Kinard": "FS", "Kenny Easley": "SS", "Andre Tippett": "OLB", "Billy Kilmer": "QB",
             "Mike Reinfeldt": "FS", "Bill Bradley": "FS", "Jimmy Patton": "FS", "Goose Gonsoulin": "FS", "Mike Prior": "FS"}


def guide_rows(evidence: dict, leaders: dict) -> tuple[list[dict], list[dict]]:
    """(rows for the empty cells, the number of equal holders of every shown cell that is shared)."""

    rows, shared = [], []
    first, bars = {}, {}
    for c in evidence["candidates"]:
        if c["scope"] in ("season", "game") and c["rank"] == 1:
            first.setdefault((c["club"], c["scope"], c["category"]), []).append(c)
    for g in evidence["guards"]:
        key = g["club"], g["scope"], g["category"]
        bars[key] = max(bars.get(key, 0), g.get("other_value") or 0)
    for key, found in sorted(first.items()):
        club, scope, category = key
        found = [c for c in found if c["variant"] == found[0]["variant"]]
        best = max(c["value"] for c in found)
        equal = [c for c in found if c["value"] == best and c.get("season")]
        if not equal:
            continue
        if (leaders["clubs"][club].get(scope) or {}).get(category):
            if len(equal) > 1:
                shared.append({"club": club, "kind": scope, "category": category, "shared": len(equal) - 1})
            continue
        reasons = [e["detail"].split("/")[0] for e in evidence["excluded"]
                   if (e["club"], e["scope"], e["category"]) == key and e["rank"] == 1 and e["guide"] == best]
        if best < bars.get(key, 0) or any(r in ("differ", "conflict") for r in reasons):
            continue
        if category == "tackles" and best > TACKLES_AT_MOST[scope]:
            continue
        newest = max(equal, key=lambda c: c["season"])
        name = NAMES.get(newest["name"], newest["name"])
        rows.append({"club": club, "kind": scope, "category": category, "name": name, "value": best,
                     "season": newest["season"], "position": POSITIONS.get(name, newest.get("position")), "shared": len(equal) - 1,
                     "source": "club media guide", "page": newest["guide"]["page"], "line": newest["guide"]["raw"]})
    return rows, shared


def career_rows(evidence: dict, leaders: dict) -> list[dict]:
    """The club's printed top three for every career list that two sources do not complete, and ``SOURCED_CAREER``."""

    found: dict[tuple, dict] = {}
    for c in evidence["candidates"]:
        if c["scope"] == "career":
            found.setdefault((c["club"], c["category"]), {}).setdefault(c["variant"], []).append(c)
    rows = []
    for key in sorted(set(found) | set(SOURCED_CAREER)):
        club, category = key
        if len((leaders["clubs"][club].get("career") or {}).get(category) or ()) >= 3:
            continue
        if key in SOURCED_CAREER:
            source, *people = SOURCED_CAREER[key]
            rows += [{"club": club, "category": category, "rank": i, "name": name, "value": value, "position": position,
                      "source": source} for i, (name, value, position) in enumerate(people, 1)]
            continue
        printed = sorted(found[key][min(found[key])], key=lambda c: (-c["value"], c["order"]))[:3]
        if len(printed) < 3:
            continue
        for i, c in enumerate(printed, 1):
            name = NAMES.get(c["name"], c["name"])
            rows.append({"club": club, "category": category, "rank": i, "name": name, "value": c["value"],
                         "position": POSITIONS.get(name, c.get("position")), "source": "club media guide",
                         "page": c["guide"]["page"], "line": c["guide"]["raw"]})
    return rows


def playoff_rows() -> list[dict]:
    return [{"category": category, "scope": "playoff_game", "value": value, "units": "footer", "source": source,
             "holders": [dict(zip(("name", "season", "club", "position"), h)) for h in holders]}
            for category, value, source, *holders in PLAYOFFS]


def sourced_rows() -> list[dict]:
    fields = ("club", "kind", "category", "name", "value", "season", "position", "shared", "source")
    return [{**dict(zip(fields, row)), "shared": row[7] or 0} for row in SOURCED]


def completions(folder: Path) -> list[dict]:
    best: dict[str, tuple] = {}
    for year in range(1999, 2026):
        with open(folder / f"stats_player_reg_{year}.csv", encoding="utf-8", newline="") as stream:
            for r in csv.DictReader(stream):
                if r["season_type"] == "REG":
                    club = CLUB_TODAY.get(r["recent_team"], r["recent_team"])
                    best[club] = max(best.get(club, (0,)), (int(float(r["completions"] or 0)), year, r["player_display_name"]))
    rows = []
    for club, (value, year, name) in sorted(best.items()):
        source = "nflverse season totals 1999-2025"
        if club in COMPLETIONS_BEFORE_1999:
            name, year, value = COMPLETIONS_BEFORE_1999[club]
            source = "nflverse season totals 1999-2025; statmuse.com before"
        elif not club or value <= COMPLETIONS_HIGH.get(club, COMPLETIONS_OTHERS) and club not in COMPLETIONS_KNOWN:
            print("no completions record for", club, value)
            continue
        rows.append({"club": club, "kind": "season", "category": "completions", "name": name, "value": value, "season": year,
                     "position": "QB", "shared": 0, "source": source})
    return rows


def main(argv: list[str]) -> int:
    evidence = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    leaders = json.loads(LEADERS.read_text(encoding="utf-8"))
    rows, shared = guide_rows(evidence, leaders)
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.is_file() else {"records": []}
    have = {(r["club"], r["kind"], r["category"]) for r in rows}
    rows += [r for r in sourced_rows() if (r["club"], r["kind"], r["category"]) not in have]
    career, playoffs = career_rows(evidence, leaders), playoff_rows()
    kept = [r for r in old["records"] if r["category"] == "completions"]
    if argv[:1] == ["check"]:
        good = [r for r in old["records"] if r["category"] != "completions"] == rows and old.get("shared") == shared and \
            old.get("career") == career and old.get("playoffs") == playoffs
        print("ok" if good else "the shipped file differs from the evidence")
        return 0 if good else 1
    if argv[:1] != ["build"]:
        print(__doc__)
        return 2
    if "--nflverse" in argv:
        kept = completions(Path(argv[argv.index("--nflverse") + 1]))
    lines = lambda name, items: f' "{name}": [\n' + ",\n".join("  " + json.dumps(r, ensure_ascii=False) for r in items) + "\n ]"
    head = json.dumps({"schema": SCHEMA, "through_season": 2025})[:-1]
    OUT.write_text(head + ",\n" + lines("records", rows + kept) + ",\n" + lines("career", career) + ",\n" + lines("playoffs", playoffs) + ",\n"
                   + lines("shared", shared) + "\n}\n", encoding="utf-8")
    print(len(rows), "guide rows,", len(kept), "others,", len(shared), "shared cells,", len(career), "career rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
