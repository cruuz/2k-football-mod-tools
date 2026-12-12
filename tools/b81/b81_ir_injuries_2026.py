#!/usr/bin/env python3
"""b81 ir-injuries: each opening-day injured-reserve player's real 2026 injury and absence, for the roster refresh.

Coordinator (integration round 3, item 4): "I asked for each player's real 2026 injury where our data has it ... map real
injuries to the closest in-game injury type and a realistic length. Use the spread you built only for players with no
real data." The refresh plan (roster_refresh.players, status RES) carries only nflverse's body part (``ir_injury``) and an
8 or 17 week placeholder (``ir_weeks``). This tool writes data/nfl2k5_ir_injuries_2026.json, keyed by gsis id, which
nfl2k5_roster_refresh.apply_body reads: a player listed there gets his real injury mapped to the game's type
(nfl2k5_roster_refresh.REAL_INJURY_TYPES) and the weeks below; a player not listed keeps the stable-hash spread.

Sources (all public; their sha256 go into the data file):
  * nflverse rosters/roster_2026.csv (the plan's 11/25 pull): gsis id -> ESPN id;
  * nflverse weekly_rosters/roster_weekly_2026.csv: the week he went on reserve and the week (if any) he came back;
  * nflverse injuries/injuries_2026.csv: the body part of his reports and the Out/Doubtful weeks before the move;
  * ESPN's per-athlete season injury feed (sports.core.api.espn.com .../seasons/2026/athletes/{id}/injuries): the
    structured injury (type such as "Knee - ACL", detail such as Surgery/Fracture/Sprain, side, expected return date)
    and the news blurb, from which only a sentence naming the player and agreeing with the structured body part may
    refine the diagnosis (e.g. "torn patellar tendon", "fractured his fibula");
  * data/nfl_2026_schedule.json (repo): the week a return date falls in and the last regular-season date.

The weeks (games he is out, 4..17; the game's season is 17 weeks):
  * back on the active roster by the newest weekly roster: the real absence, return week - first missed week;
  * an ESPN expected return inside the regular season: that week - first missed week (never earlier than the week after
    his last week on reserve);
  * an ESPN return after the regular season (season-ending): 17 for a surgery, tear, rupture, fracture or dislocation,
    else the rest of his 2026 season (19 - first missed week);
  * no ESPN entry: on reserve since week 4 or earlier and still there, 17 (the plan's long-term rule); else the time out
    so far.

  python3 tools/b81/b81_ir_injuries_2026.py fetch PLAN.json ROSTER.csv WEEKLY.csv ESPN_DIR
  python3 tools/b81/b81_ir_injuries_2026.py build PLAN.json ROSTER.csv WEEKLY.csv INJURIES.csv ESPN_DIR \\
      [--out data/nfl2k5_ir_injuries_2026.json]
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "nfl2k5_ir_injuries_2026.json"
SCHEDULE = ROOT / "data" / "nfl_2026_schedule.json"
AS_OF = "2026-11-25"
AS_OF_WEEK = 12
ESPN_URL = "https://sports.core.api.espn.com/v2/sports/football/leagues/nfl/seasons/2026/athletes/{id}/injuries?limit=100"
SOURCE_URLS = {
    "roster": "https://github.com/nflverse/nflverse-data/releases/download/rosters/roster_2026.csv",
    "weekly": "https://github.com/nflverse/nflverse-data/releases/download/weekly_rosters/roster_weekly_2026.csv",
    "injuries": "https://github.com/nflverse/nflverse-data/releases/download/injuries/injuries_2026.csv",
}
BACK = ("ACT", "INA")
HURT = ("Out", "Doubtful")
SEASON_WEEKS = 17
MIN_WEEKS = 4

# ESPN's structured type (lower case, before any detail) -> the finding key nfl2k5_roster_refresh.REAL_INJURY_TYPES maps
PART_KEYS = {
    "knee": "knee", "knee - acl": "knee_acl", "knee - mcl": "knee_mcl", "knee - meniscus": "knee_meniscus",
    "knee - acl + mcl": "knee_sprain", "knee - pcl": "knee_sprain", "achilles": "achilles", "ankle": "ankle",
    "lower leg": "leg", "leg": "leg", "calf": "calf", "hamstring": "hamstring", "groin": "groin",
    "quadriceps": "quad", "quadricep": "quad", "quad": "quad", "hip": "hip", "foot": "foot", "heel": "foot",
    "toe": "toe", "neck": "neck", "back": "back", "concussion": "concussion", "head": "concussion",
    "shoulder": "shoulder", "stinger": "stinger", "biceps": "biceps", "bicep": "biceps", "triceps": "triceps",
    "pectoral": "pectoral", "chest": "chest", "ribs": "ribs", "abdomen": "abdomen", "elbow": "elbow",
    "wrist": "wrist", "hand": "hand", "thumb": "hand", "finger": "hand", "illness": "illness", "lung": "illness",
    "undisclosed": "undisclosed",
}
# a refinement from the blurb: (finding, pattern, the parts it may refine)
REFINE = (
    ("knee_acl", r"\bACL\b", ("knee", "knee_surgery")),
    ("knee_patellar", r"patell?ar? tendon|patella\b", ("knee", "knee_surgery")),
    ("knee_meniscus", r"menisc", ("knee", "knee_surgery")),
    ("knee_mcl", r"\bMCL\b", ("knee", "knee_surgery")),
    ("leg_fracture", r"fibula|tibia|broken leg", ("leg", "ankle", "ankle_surgery")),
    ("ankle_dislocation", r"dislocat", ("ankle", "ankle_surgery")),
    ("ankle_sprain", r"high[- ]ankle|ankle sprain|sprained (?:his |her )?(?:left |right )?ankle", ("ankle", "ankle_surgery")),
    ("ankle_fracture", r"fractur|broken|break", ("ankle", "ankle_surgery")),
    ("foot_fracture", r"fractur|broken|Jones|Lisfranc", ("foot",)),
    ("neck_fracture", r"fractur|vertebra|broken", ("neck",)),
    ("back_disc", r"herniat|bulging|\bdisc\b", ("back",)),
    ("hamstring_tear", r"\btorn\b|\btear\b|\btore\b|ruptur", ("hamstring",)),
    ("quad_tear", r"\btorn\b|\btear\b|\btore\b|ruptur", ("quad",)),
    ("pectoral_tear", r"\btorn\b|\btear\b|\btore\b|ruptur", ("pectoral", "chest")),
    ("biceps_tear", r"\btorn\b|\btear\b|\btore\b|ruptur", ("biceps",)),
    ("triceps_tear", r"\btorn\b|\btear\b|\btore\b|ruptur", ("triceps",)),
)
LONG_RECOVERY = re.compile(r"surgery|tear|torn|ruptur|fractur|dislocat|_acl|_mcl|patellar|achilles", re.I)


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rows(path):
    with open(path, newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def ir_players(plan_path):
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))["roster_refresh"]
    return [r for r in plan["players"] if r.get("status") == "RES"]


def espn_ids(players, roster_csv, weekly_csv):
    ids = {}
    for path in (weekly_csv, roster_csv):                   # the 11/25 roster file wins over the weekly one
        for row in rows(path):
            if row.get("espn_id"):
                ids[row["gsis_id"]] = row["espn_id"]
    out = {}
    for p in players:
        e = ids.get(p["gsis_id"]) or (p.get("depth_source") or {}).get("espn_id")
        if e:
            out[p["gsis_id"]] = str(e)
    return out


def fetch(args):
    players = ir_players(args.plan)
    ids = espn_ids(players, args.roster, args.weekly)
    folder = Path(args.espn)
    folder.mkdir(parents=True, exist_ok=True)
    for gsis, espn in sorted(ids.items()):
        target = folder / f"{espn}.json"
        if target.is_file() and target.stat().st_size:
            continue
        request = urllib.request.Request(ESPN_URL.format(id=espn), headers={"User-Agent": "generic-data-client/1.0"})
        with urllib.request.urlopen(request, timeout=30) as response:
            target.write_bytes(response.read())
        time.sleep(0.3)
    print(f"{len(ids)} ESPN ids, cache {folder}")


def schedule_weeks():
    data = json.loads(SCHEDULE.read_text(encoding="utf-8"))
    last = collections.defaultdict(str)
    for game in data["games"]:
        last[game["week"]] = max(last[game["week"]], game["date"])
    return dict(last), data["format"]["final_regular_season_date"]


def week_of(date, last_dates):
    for week in sorted(last_dates):
        if last_dates[week] >= date:
            return week
    return None


def espn_entry(path: Path):
    """The newest season injury entry that still describes the reserve stint: dated on or before the plan (11/25, one day
    of slack for the time zone) or, if newer, still Injured Reserve/Out."""
    if not path.is_file():
        return None
    items = json.loads(path.read_text(encoding="utf-8")).get("items") or []
    items = [i for i in items if i.get("date", "") <= "2026-11-26" or i.get("status") in ("Injured Reserve", "Out")]
    return max(items, key=lambda i: i["date"]) if items else None


def finding_of(entry, part, last_name):
    """(finding key, evidence) from ESPN's structured fields, refined by a blurb sentence naming the player."""
    details = entry.get("details") or {}
    kind = (details.get("type") or "").strip().casefold()
    detail = (details.get("detail") or "").strip()
    key = PART_KEYS.get(kind) or PART_KEYS.get(str(part or "").casefold())
    if key is None:
        return None, None
    if key == "knee_mcl" and detail == "Sprain":
        key = "knee_sprain"
    elif key == "knee" and detail == "Surgery":
        key = "knee_surgery"
    elif key == "knee" and detail in ("Sprain", "Strain"):
        key = "knee_sprain"
    elif key == "ankle" and detail == "Fracture":
        key = "ankle_fracture"
    elif key == "ankle" and detail == "Dislocated":
        key = "ankle_dislocation"
    elif key == "ankle" and detail == "Sprain":
        key = "ankle_sprain"
    elif key == "ankle" and detail == "Surgery":
        key = "ankle_surgery"
    elif key == "leg" and detail in ("Fracture", "Surgery"):
        key = "leg_fracture"
    elif key == "foot" and detail == "Fracture":
        key = "foot_fracture"
    elif key == "neck" and detail == "Fracture":
        key = "neck_fracture"
    elif key in ("hamstring", "quad", "biceps", "triceps", "pectoral") and detail == "Surgery":
        key = f"{key}_tear"
    evidence = None
    text = " ".join((entry.get("longComment") or "", entry.get("shortComment") or ""))
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", text) if last_name and last_name in s]
    for finding, pattern, parts in REFINE:
        if key not in parts:
            continue
        for sentence in sentences:
            match = re.search(pattern, sentence, re.I)
            if match:
                key, evidence = finding, sentence.strip()[:200]
                break
        if evidence:
            break
    return key, evidence


def build(args):
    players = ir_players(args.plan)
    ids = espn_ids(players, args.roster, args.weekly)
    weekly = collections.defaultdict(dict)
    newest = 0
    for row in rows(args.weekly):
        week = int(row["week"])
        newest = max(newest, week)
        weekly[row["gsis_id"]][week] = row["status"]
    reports = collections.defaultdict(dict)
    parts = {}
    for row in rows(args.injuries):
        week = int(row["week"])
        reports[row["gsis_id"]][week] = row.get("report_status") or ""
        part = (row.get("report_primary_injury") or row.get("practice_primary_injury") or "").strip()
        if part and not part.lower().startswith("not injury related"):
            if row["gsis_id"] not in parts or week >= parts[row["gsis_id"]][0]:
                parts[row["gsis_id"]] = (week, part)
    last_dates, season_end = schedule_weeks()
    folder = Path(args.espn)
    out = {}
    for p in sorted(players, key=lambda r: r["gsis_id"]):
        gsis = p["gsis_id"]
        seen = weekly.get(gsis, {})
        res_weeks = [w for w, s in seen.items() if s == "RES" and w <= newest]
        last_res = max([w for w in res_weeks] + [AS_OF_WEEK])
        back = min((w for w, s in seen.items() if w > last_res and s in BACK), default=None)
        start = last_res
        while start > 1 and seen.get(start - 1, "RES") == "RES":
            start -= 1                                     # a week he is missing from the file continues the stint
        missed_from = start
        while missed_from > 1 and reports.get(gsis, {}).get(missed_from - 1) in HURT:
            missed_from -= 1
        entry = espn_entry(folder / f"{ids[gsis]}.json") if gsis in ids else None
        nfl_part = (parts.get(gsis) or (None, None))[1] or p.get("ir_injury")
        finding = evidence = None
        if entry is not None:
            finding, evidence = finding_of(entry, nfl_part, p.get("last"))
        if finding is None and nfl_part:
            finding = PART_KEYS.get(nfl_part.strip().casefold())
        if finding is None and entry is None:
            continue                                       # no real injury: the stable-hash spread stays
        details = (entry or {}).get("details") or {}
        return_date = (details.get("returnDate") or "")[:10] or None
        # out through the newest week when the files drop him after his last reserve week, else through that week (cut)
        so_far = (last_res if any(w > last_res for w in seen) else newest) + 1 - missed_from
        if back is not None:
            weeks, basis = back - missed_from, f"returned week {back}"
        elif return_date and return_date <= season_end:
            due = max(week_of(return_date, last_dates) or 18, last_res + 1)
            weeks, basis = due - missed_from, f"expected back week {due} (ESPN return {return_date})"
        elif return_date:
            long = LONG_RECOVERY.search(f"{details.get('detail', '')} {finding} {evidence or ''}")
            weeks = SEASON_WEEKS if long else 19 - missed_from
            basis = "season-ending (ESPN return after the regular season)"
        elif missed_from <= 4:
            weeks, basis = SEASON_WEEKS, f"on reserve since week {missed_from}, still out week {newest}"
        else:
            weeks, basis = so_far, f"out since week {missed_from}, still out week {newest} (at least)"
        weeks = max(MIN_WEEKS, min(SEASON_WEEKS, weeks))
        record = {"name": f"{p.get('first', '')} {p.get('last', '')}".strip(), "team": p.get("team"),
                  "finding": finding, "weeks": weeks, "basis": basis, "missed_from_week": missed_from}
        if entry is not None:
            record["espn"] = {k: v for k, v in (("type", details.get("type")), ("detail", details.get("detail")),
                                                ("side", details.get("side")), ("return", return_date),
                                                ("status", entry.get("status")), ("date", entry.get("date", "")[:10]))
                              if v and v != "Not Specified"}
            if evidence:
                record["espn"]["blurb"] = evidence
        if nfl_part:
            record["nflverse_part"] = nfl_part
        out[gsis] = record
    espn_files = sorted(folder.glob("*.json"))
    espn_digest = hashlib.sha256("".join(f"{f.name} {sha256(f)}\n" for f in espn_files).encode()).hexdigest()
    document = {
        "schema": "nfl2k5.ir_injuries.v1",
        "as_of": AS_OF,
        "about": "Real 2026 injuries of the roster refresh's opening-day injured-reserve players (status RES), keyed by "
                 "gsis id; built by tools/b81/b81_ir_injuries_2026.py. nfl2k5_roster_refresh maps 'finding' to the "
                 "game's closest injury type (REAL_INJURY_TYPES) that is Out and not career-ending at 'weeks'.",
        "attribution": "nflverse contributors, CC-BY-4.0; ESPN injury feed",
        "sources": [
            {"name": "plan", "file": Path(args.plan).name, "sha256": sha256(args.plan)},
            {"name": "roster", "url": SOURCE_URLS["roster"], "sha256": sha256(args.roster)},
            {"name": "weekly_rosters", "url": SOURCE_URLS["weekly"], "sha256": sha256(args.weekly),
             "newest_week": newest},
            {"name": "injuries", "url": SOURCE_URLS["injuries"], "sha256": sha256(args.injuries)},
            {"name": "espn_athlete_injuries", "url": ESPN_URL.format(id="{espn_id}"), "files": len(espn_files),
             "sha256_of_file_list": espn_digest},
            {"name": "schedule", "file": "data/nfl_2026_schedule.json", "sha256": sha256(SCHEDULE)},
        ],
        "players": out,
    }
    Path(args.out).write_text(json.dumps(document, indent=1, sort_keys=False, ensure_ascii=False) + "\n", encoding="utf-8")
    with_espn = sum("espn" in r for r in out.values())
    print(f"{len(players)} RES players: {len(out)} with a real injury ({with_espn} ESPN, {len(out) - with_espn} "
          f"nflverse only), {len(players) - len(out)} keep the spread -> {args.out}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch")
    for name in ("plan", "roster", "weekly", "espn"):
        f.add_argument(name)
    b = sub.add_parser("build")
    for name in ("plan", "roster", "weekly", "injuries", "espn"):
        b.add_argument(name)
    b.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)
    (fetch if args.command == "fetch" else build)(args)


if __name__ == "__main__":
    sys.exit(main())
