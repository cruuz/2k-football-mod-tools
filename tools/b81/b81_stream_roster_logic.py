#!/usr/bin/env python3
"""Apply the b81 stream-roster-logic lane edits to the 11/25 roster-refresh document.

The tool writes a staged JSON under ``B81/stream-roster-logic/release`` for the
integrator.  It does not publish or push.

Covered: I21 (college None), I42 (unrated donors, backup QB ratings,
Sanders/Henderson/Harvey, young-QB development inputs), I43 (real fullbacks and
depth_step), W6 (Cam Newton free agent), W9 (Mendoza ratings/potential), I44
(modern RB numbers).  I22 and the native W7 WR-package hook are reported, not
guessed at.

W7 and I35 were reverted in the continuation (2026-12-03): the Bowman hair edit
(and its sheet) was the wrong player - the stream issue is Zion Bowman, a
generated 2027 rookie that is not in these roster files and moved to the faces
lane - and Travis Hunter stays WR primary because a CB-only record with no
proven WR package hook would remove his receiving role while adding no snaps.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import copy
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "b780"))
sys.path.insert(0, str(ROOT / "tools" / "ratings_v2"))

from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402
from tools.franchise_economy import release_contracts as rc
from b81_stream_roster_logic_paths import (  # noqa: E402
    BASE_128, BASE_BODY, CONTRACTS, MODEL_INPUTS, NFLVERSE, RELEASE, ROSTER, XBE)

DEPTH_KEY = "fa3_priority"                             # nfl2k5_roster_retail_fit.DEPTH_KEY (a dated depth free agent)

OUT_DIR = RELEASE
CHARTS = ROSTER.with_name("depth_charts_2026.csv")
AS_OF = dt.date(2026, 11, 25)

CODE_POS = {0: "QB", 1: "K", 2: "P", 3: "WR", 4: "CB", 5: "FS", 6: "SS", 7: "HB",
            8: "FB", 9: "TE", 10: "OLB", 11: "LB", 12: "C", 13: "G", 14: "T",
            15: "DT", 16: "EDGE"}

SKILL = set("""pass_accuracy pass_arm_strength pass_read_coverage catch run_route
break_tackle hold_onto_ball run_blocking pass_blocking pass_rush run_coverage
coverage tackle kick_power kick_accuracy speed agility strength jumping stamina
durability composure consistency leadership scramble aggressiveness""".split())

QB_FIX = {
    615: ({"pass_accuracy": 78, "pass_read_coverage": 76, "composure": 74,
           "consistency": 70, "leadership": 74, "pass_arm_strength": 78, "speed": 80,
           "agility": 80, "scramble": 65, "strength": 70, "unknown_24_high": 5},
          "Daniel Jones: 90 OVR was an A-grade backup; 80 OVR bridge starter and slow growth"),
    35: ({"pass_accuracy": 75, "pass_read_coverage": 76, "composure": 72,
          "consistency": 72, "leadership": 74, "pass_arm_strength": 76, "speed": 76,
          "agility": 78, "scramble": 55, "strength": 72, "unknown_24_high": 5},
         "Jacoby Brissett: 84 OVR; 79 OVR steady backup and slow growth"),
    88: ({"pass_accuracy": 75, "pass_read_coverage": 76, "composure": 68,
          "consistency": 58, "leadership": 72, "pass_arm_strength": 80, "speed": 80,
          "agility": 82, "scramble": 68, "unknown_24_high": 2},
         "Michael Penix Jr.: 78 OVR, draft capital, injury/consistency discount, top growth"),
    1519: ({"pass_accuracy": 78, "pass_read_coverage": 76, "composure": 62,
            "consistency": 55, "leadership": 70, "pass_arm_strength": 85, "speed": 85,
            "agility": 84, "scramble": 78, "unknown_24_high": 2},
           "Cam Ward: 80 OVR, first overall and above Trubisky at 70, top growth"),
    1625: ({"pass_accuracy": 70, "pass_read_coverage": 68, "composure": 64,
            "consistency": 62, "leadership": 64, "pass_arm_strength": 66, "speed": 80,
            "agility": 80, "scramble": 68, "unknown_24_high": 2},
           "Shedeur Sanders: 47 OVR donor to 66, young backup with starter growth inputs"),
    1094: ({"pass_accuracy": 82, "pass_read_coverage": 78, "composure": 72,
            "consistency": 62, "leadership": 68, "pass_arm_strength": 84, "speed": 82,
            "agility": 80, "scramble": 70, "unknown_24_high": 2, "skin_low": 0},
           "Fernando Mendoza: 72 OVR and sub-5 bottom archetype to 82, top growth; skin tone 0 (skin_high 8, "
           "skin_low 0 = the fair-skin key the stream-faces f1782/h1782/n1782 triplet is built for)"),
    299: ({"unknown_24_high": 2},
          "I42/W9 audit: Caleb Williams inherited the (prof 0, sub 4) archetype (consistency -4); the top QB growth "
          "archetype (sub 2, yr0-6 +34, consistency +26) instead"),
    987: ({"unknown_24_high": 2},
          "I42/W9 audit: Jaxson Dart inherited the (prof 0, sub 5) bottom archetype (the one Mendoza was rescued from); "
          "sub 2 instead"),
    722: ({"sleeves": 2, "face_mask": 14, "helmet": 1},
          "I23 Patrick Mahomes: black arm sleeves and the existing 0214 face triplet"),
    1907: ({"pass_accuracy": 70, "pass_read_coverage": 60, "composure": 52,
            "consistency": 50, "leadership": 65, "pass_arm_strength": 75, "speed": 78,
            "agility": 78, "unknown_24_high": 1},
           "Dekkers: UDFA backup, 66 OVR and normal growth"),
}

RB_FIX = {
    862: ({"consistency": 62, "composure": 68, "break_tackle": 70, "catch": 66},
          "TreVeyon Henderson: consistency/composure from the scouting report"),
    445: ({"consistency": 58, "composure": 62, "break_tackle": 72, "catch": 60},
          "RJ Harvey: consistency/composure/break tackle"),
}

FB_RECODE = {
    2765: ("Jakob Johnson", {"position": 8, "run_blocking": 75, "pass_blocking": 65,
                             "catch": 55, "break_tackle": 60, "speed": 78, "jersey": 43}),
    2914: ("Giovanni Ricci", {"position": 8, "run_blocking": 68, "pass_blocking": 62,
                              "catch": 58, "break_tackle": 58, "speed": 72, "jersey": 88}),
    3077: ("Troy Hairston", {"position": 8, "run_blocking": 62, "pass_blocking": 55,
                             "catch": 52, "break_tackle": 60, "speed": 78, "jersey": 34}),
    3417: ("Hunter Kampmoyer", {"position": 8, "run_blocking": 66, "pass_blocking": 58,
                               "catch": 60, "break_tackle": 55, "speed": 74, "jersey": 87}),
}

NEW_FREE_AGENTS_NAMES = ("Cam Newton", "Zander Horvath", "Clint Ratkovich")

NEW_FREE_AGENTS = [
    ("00-0027939", "Cam", "Newton", 0, "Auburn", "1989-05-11", 77, 245, 1, 15,
     {"kind": "owner_named_default_free_agent", "last_nfl_season": 2021, "last_club": "CAR"}),
    # I43: the two real fullbacks are their own evidence kind, not the RO8 long-tail set (which stays at 170 men with
    # 2023+ snaps; these are 2022-23 H-backs the lane signs because the 2026 class has none on a club)
    ("00-0037331", "Zander", "Horvath", 8, "Purdue", "1998-12-10", 75, 230, 34, 4,
     {"kind": "b81_i43_fullback", "last_nfl_season": 2023, "last_club": "LAC"}),
    ("00-0038156", "Clint", "Ratkovich", 8, "Northern Illinois", "1997-09-16", 73, 220, 32, 2,
     {"kind": "b81_i43_fullback", "last_nfl_season": 2022, "last_club": "SF"}),
]

FREE_SLOT_NAMES = {"Assumption", "Charleston", "Fayetteville State", "Stony Brook",
                   "Grand Valley", "Missouri State", "East Central"}

COLLEGE_FALLBACK = {
    "Alberta (Canada)": "Manitoba (Canada)",
    "Baldwin Wallace College": "Ohio Northern",
    "Berry College": "Georgia State",
    "Bowie State": "Morgan State",
    "Bucknell": "Pennsylvania",
    "Campbell University": "North Carolina",
    "Central Missouri": "Missouri Western",
    "Elon": "North Carolina",
    "Fordham": "Columbia",
    "Greenville": "Illinois State",
    "Lindenwood": "Missouri Western",
    "Missouri-Rolla": "Missouri Western",
    "NW Missouri State University": "Missouri Western",
    "Norfolk State": "Virginia Union",
    "Ouachita Baptist University": "Arkansas State",
    "Prairie View A&M": "Texas Southern",
    "Regina": "Manitoba (Canada)",
    "Southern Arkansas": "Arkansas State",
    "University of Arkansas at Pine Bluff": "Arkansas-Pine Bluff",
    "University of Lock Haven": "Indiana, PA",
    "Wayne State": "Michigan State",
    "Western State": "Colorado State",
    "Assumption": "Massachusetts",
    "Charleston": "West Virginia",
    "East Central": "Oklahoma",
    "Fayetteville State University": "North Carolina",
    "Grand Valley": "Michigan State",
    "Missouri State": "Missouri Western",
    "Samford": "Alabama-Birmingham",
    "Samford; Arkansas State": "Arkansas State",
    "Stony Brook": "Hofstra",
    "Houston Christian University; Cornell": "Cornell",
    "Iowa Western CC; Iowa State": "Iowa State",
    "Lafayette College; Texas A&M": "Texas A&M",
    "Monmouth; William & Mary": "William & Mary",
    "Prairie View A&M; Hinds CC; Alcorn State": "Alcorn State",
    "Southern Arkansas; Memphis": "Memphis",
    "Wofford; Western Kentucky": "Western Kentucky",
}

# College labels the ROST screens cannot draw whole (stream 12/03: SportsCenter Top Picks cut "University of British
# Columbia" to "University of British"). The widest label retail itself ships is 20 characters ("Missouri Southern St",
# "Mt. San Antonio J.C."), so 20 is the ceiling; every label the earlier refresh workers added past it takes the short
# form the game's own table uses for its other schools (state/place name, no "University"). The long strings stay as
# source synonyms so nflverse's own text still resolves to the short label.
COLLEGE_MAX = 20
COLLEGE_SHORT = {
    "University of British Columbia": "British Columbia",
    "Virginia Commonwealth Univ.": "Va. Commonwealth",
    "Cal Poly (San Luis Obispo)": "Cal Poly",
    "Sacred Heart University": "Sacred Heart",
    "Delta State University": "Delta State",
    "Minot State University": "Minot State",
    "Texas State-San Marcos": "Texas State",
    "Florida International": "FIU",
}

COLLEGE_SYNONYM = {
    "lsu": "Louisiana State", "miami": "Miami, FL", "n c state": "North Carolina St",
    "troy": "Troy State", "southern mississippi": "Southern Miss",
    "tennessee chattanooga": "Chattanooga", "middle tennessee state": "Middle Tennessee St",
    "umass amherst": "Massachusetts", "southern utah state": "Southern Utah",
    "south carolina state": "South Carolina St", "jackson state university": "Jackson State",
    "ucf": "Central Florida", "texas el paso": "UTEP",
    "stephen f austin state": "Stephen F. Austin", "penn": "Pennsylvania",
    "miami oh": "Miami, OH", "miami ohio": "Miami, OH", "uab": "Alabama-Birmingham",
    "san diego": "San Diego State", "southeast missouri state": "SE Missouri State",
    "saginaw valley state": "Saginaw Valley", "valdosta state": "Georgia Southern",
    "tennessee martin": "Tennessee State", "indiana pa": "Indiana, PA",
    "wisconsin whitewater": "WI-Whitewater", "tarleton state": "Tarleton State, TX",
    "fort valley state": "Fort Valley St, GA", "northwest missouri state": "Missouri Western",
    "arkansas pine bluff": "Arkansas-Pine Bluff", "colorado state pueblo": "Colorado State",
    "west florida": "West Florida", "southeastern louisiana": "SE Missouri State",
    "south florida": "South Florida", "pitt": "Pittsburgh", "cal": "California",
}


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def upsert_edit(doc: dict, index: int, first: str, last: str, fields: dict, reason: str) -> None:
    doc["edits"].append({"fields": fields, "first": first, "index": index,
                         "last": last, "names": {"first": first, "last": last},
                         "pool": "primary", "reason": reason})


def _norm_school(text: str) -> str:
    s = text.lower().replace("&", " and ").replace(".", " ")
    s = re.sub(r"\buniversity of\b|\buniversity\b|\bcollege\b", " ", s)
    s = re.sub(r"\bst\b", "state", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def _canon(name: str, table: list[str], index: dict[str, str], synonyms: dict[str, str]) -> str | None:
    first = (name or "").split(";")[0].strip()
    key = _norm_school(first)
    return synonyms.get(key) or index.get(key)


def shorten_colleges(doc: dict) -> dict:
    """Rename every over-width college label to its short form in the doc's aliases, updates and rows (the long
    string is kept as a source synonym by college_pass, so nflverse's own text still resolves)."""
    count = Counter()
    for alias in doc.get("college_aliases", ()):
        if alias["name"] in COLLEGE_SHORT:
            count[alias["name"]] += 1
            alias["name"] = COLLEGE_SHORT[alias["name"]]
    for item in doc.get("college_updates", ()):
        if item.get("college") in COLLEGE_SHORT:
            count[item["college"]] += 1
            item["college"] = COLLEGE_SHORT[item["college"]]
    for row in doc["roster_refresh"]["players"]:
        if row.get("college") in COLLEGE_SHORT:
            count[row["college"]] += 1
            row["college"] = COLLEGE_SHORT[row["college"]]
    return dict(sorted(count.items()))


def college_pass(doc: dict) -> dict:
    """Give every refresh row a real college; use only slots no record points at."""
    from tests.nfl2k5_supersim_draft_fixture import retail_roster
    base = rr.RosterDocument(retail_roster(), modern_ir=True)
    names = list(base.colleges)
    for alias in doc.get("college_aliases", ()):
        names[int(alias["index"])] = alias["name"]
    table = list(names)
    index: dict[str, str] = {}
    for name in table:
        if name.strip() and _norm_school(name) not in index:
            index[_norm_school(name)] = name
    synonyms = {_norm_school(k): v for k, v in COLLEGE_SYNONYM.items()}
    synonyms.update({_norm_school(k): v for k, v in COLLEGE_SHORT.items()})

    rows = doc["roster_refresh"]["players"]
    by_index = {int(row["index"]): row for row in rows}
    players = {p.index: p for p in base.players if p.pool == "primary"}

    # Conservative: a slot is free only when no record points at it after the
    # edits this pass will actually make.  Existing rows keep their donor slot
    # unless they are one of the documented None repairs, so a donor slot they
    # still use is never repurposed.
    existing_updates = {int(item["index"]) for item in doc.get("college_updates", ())}
    used: set[int] = set()
    for item in doc.get("college_updates", ()):
        target = _canon(item.get("college", ""), table, index, synonyms)
        if target and target in table:
            used.add(table.index(target))
    for idx, player in players.items():
        used.add(int(player.college_index))
        row = by_index.get(idx)
        if row and (int(player.college_index) < len(names)
                    and names[int(player.college_index)].strip().casefold() == "none"
                    or idx in existing_updates):
            target = _canon(row.get("college", ""), table, index, synonyms)
            if target and target in table:
                used.add(table.index(target))
    for row in rows:
        if row.get("new"):
            target = _canon(row.get("college", ""), table, index, synonyms)
            if target and target in table:
                used.add(table.index(target))
    free = [i for i in range(len(table)) if i not in used]

    def school_key(text: str) -> str:
        return _norm_school((text or "").split(";")[0])

    unresolved = Counter(row.get("college", "").strip() for row in rows
                         if row.get("college") and not _canon(row["college"], table, index, synonyms))
    wanted = {school_key(name) for name in FREE_SLOT_NAMES}
    added = []
    for school in sorted(unresolved, key=lambda s: (-unresolved[s], s)):
        if school_key(school) not in wanted or not free:
            continue
        slot = free.pop(0)
        added.append({"expected": table[slot], "index": slot, "name": school})
        names[slot] = school
    doc.setdefault("college_aliases", []).extend(added)

    table = list(names)
    index = {}
    for name in table:
        if name.strip() and _norm_school(name) not in index:
            index[_norm_school(name)] = name
    fallbacks = []
    for row in rows:
        school = (row.get("college") or "").strip()
        if not school:
            continue
        target = _canon(school, table, index, synonyms)
        if not target and school in COLLEGE_FALLBACK:
            target = COLLEGE_FALLBACK[school]
            fallbacks.append({"from": school, "to": target})
        if not target:
            target = "None"
            fallbacks.append({"from": school, "to": "None"})
        row["college"] = target

    updates = {int(item["index"]): item for item in doc.get("college_updates", ())}
    repair = {idx for idx in updates}
    for idx, player in players.items():
        current = names[int(player.college_index)] if int(player.college_index) < len(names) else ""
        if current.strip().casefold() == "none":
            repair.add(idx)
    changed = 0
    for idx in repair:
        player = players.get(idx)
        row = by_index.get(idx)
        if not player or not row or row.get("new") or not row.get("college"):
            continue
        current = names[int(player.college_index)] if int(player.college_index) < len(names) else ""
        if row["college"] != current:
            updates[idx] = {"college": row["college"], "first": row["first"], "index": idx,
                            "last": row["last"], "pool": "primary"}
            changed += 1
    doc["college_updates"] = list(updates.values())
    # the whole table the build will carry (retail labels with this document's aliases), plus every string the
    # document points players at
    over = sorted({text for text in list(names) + [a["name"] for a in doc.get("college_aliases", ())]
                   + [u["college"] for u in doc["college_updates"]]
                   + [r.get("college") or "" for r in rows] if len(text.strip()) > COLLEGE_MAX})
    if over:
        raise SystemExit(f"college labels wider than {COLLEGE_MAX} characters: {over}")
    return {"free_slots": len(free), "aliases_added": len(added), "fallbacks": fallbacks,
            "college_updates": len(doc["college_updates"]), "changed": changed,
            "unresolved_before": sum(unresolved.values()), "max_label": COLLEGE_MAX, "over_width": over}


def _baseline(pos: int) -> dict:
    """Position floor for a source row the model cannot read (two rows have no birth date)."""
    base = {key: 10 for key in sorted(SKILL)}   # sorted: a set's order follows PYTHONHASHSEED and moved the staged bytes
    base.update({"speed": 70, "agility": 68, "strength": 65, "jumping": 65, "stamina": 72,
                 "durability": 70, "composure": 55, "consistency": 55, "leadership": 45,
                 "aggressiveness": 55, "tackle": 40, "catch": 30, "run_route": 20,
                 "break_tackle": 30, "hold_onto_ball": 40, "run_blocking": 35,
                 "pass_blocking": 30, "pass_rush": 30, "run_coverage": 30, "coverage": 30,
                 "kick_power": 10, "kick_accuracy": 10})
    if pos in (4, 5, 6):
        base.update({"speed": 84, "agility": 80, "coverage": 68, "run_coverage": 64,
                     "tackle": 60, "catch": 55, "jumping": 74, "aggressiveness": 60})
    elif pos in (10, 11, 15, 16):
        base.update({"speed": 72, "agility": 68, "strength": 74, "pass_rush": 64,
                     "run_coverage": 55, "tackle": 64, "aggressiveness": 64})
    elif pos in (3, 9):
        base.update({"speed": 80, "agility": 78, "catch": 66, "run_route": 62,
                     "break_tackle": 45, "jumping": 72})
    elif pos == 0:
        base.update({"pass_accuracy": 58, "pass_arm_strength": 68, "pass_read_coverage": 52,
                     "composure": 58, "leadership": 55, "scramble": 45})
    elif pos in (7, 8):
        base.update({"speed": 80, "agility": 76, "break_tackle": 62, "catch": 50})
    return base


def _rate(rows: list[dict], candidates: dict[str, str]) -> tuple[dict, dict]:
    from rst2_rate import rate
    return rate(ROSTER, CHARTS, rows, candidates, AS_OF,
                model_inputs=MODEL_INPUTS, nflverse=NFLVERSE)


def _fresh_rows() -> dict[str, dict]:
    with ROSTER.open(newline="", encoding="utf-8") as stream:
        return {row["gsis_id"]: row for row in csv.DictReader(stream) if row["gsis_id"]}


def rating_pass(doc: dict) -> dict:
    rows = doc["roster_refresh"]["players"]
    fresh = _fresh_rows()
    edit_fields: dict[int, dict] = {}
    for edit in doc["edits"]:
        edit_fields.setdefault(int(edit["index"]), {}).update(edit.get("fields") or {})
    unrated = []
    for row in rows:
        idx = int(row["index"])
        fields = dict(row.get("fields") or {})
        fields.update(edit_fields.get(idx, {}))
        if row.get("first") and not (SKILL & set(fields)):
            unrated.append(row)
    candidates = {}
    missing = []
    for row in unrated:
        fields = row.get("fields") or {}
        pos = CODE_POS.get(fields.get("position"), "")
        if not pos:
            continue
        source = fresh.get(row["gsis_id"])
        if source is None or not source.get("birth_date"):
            missing.append(row["gsis_id"])
        else:
            candidates[row["gsis_id"]] = pos
    ratings, receipt = _rate(rows, candidates) if candidates else ({}, {})
    done, floored = 0, []
    for row in unrated:
        got = ratings.get(row["gsis_id"])
        fields = got["ratings"] if got else _baseline((row.get("fields") or {}).get("position", 11))
        if not got:
            floored.append(f"{row['first']} {row['last']}")
        upsert_edit(doc, int(row["index"]), row["first"], row["last"], dict(fields),
                    "I42 unrated 2004-donor body: " + ("r1-ratings-v2.4" if got else "position floor"))
        done += 1
    return {"unrated": len(unrated), "rated": done, "missing_from_roster": missing,
            "floored": floored, "model": receipt.get("model"),
            "population": receipt.get("comparison_population")}


def final_records(doc: dict) -> dict:
    """{index: PlayerRecord} as the build writes each refresh row: the authoring base record, then the row's fields,
    then every edit layer in file order (the same order the checker's final_record reads)."""
    base = rr.RosterDocument(BASE_BODY.read_bytes(), scheme="one_pool", reference_year=2026)
    by = {p.index: p for p in base.players}
    layers: dict[int, list[dict]] = {}
    for edit in doc["edits"]:
        layers.setdefault(int(edit["index"]), []).append(edit["fields"])
    out = {}
    for row in doc["roster_refresh"]["players"]:
        idx = int(row["index"])
        player = by.get(idx)
        record = player.record.copy() if player is not None else rr.PlayerRecord.decode(
            bytes(0x54), scheme="one_pool", reference_year=2026)
        for fields in [row.get("fields") or {}] + layers.get(idx, []):
            for name, value in fields.items():
                try:
                    record.set(name, value)
                except Exception:
                    pass
        out[idx] = record
    return out


def hb_consistency_pass(doc: dict) -> dict:
    """Apply the reviewed halfback consistency rescale to the document (b81 review N3).

    tools/ratings_v2/build.py maps the 40 best club halfbacks' consistency onto the retail top-40 mean and spread, but
    only when it regenerates the whole ratings layer; the 11/25 document this lane starts from was built with the
    earlier linear map, which pushed a rookie far below the band (TreVeyon Henderson came out at 2), and rate_all in
    this generator never applies the map. So the shipped halfbacks kept the old values. This pass re-applies the
    corrected rank map (nfl2k5_ratings_model.reviewed_hb_consistency_map) to the document itself:

    * the 40 are the halfbacks on a club (a refresh row with a team that is not on the free-agent list), best first by
      the game's own overall with consistency held at the retail top-40 mean, so the very rating being re-mapped does
      not decide who is in the band (a collapsed rookie would otherwise have fallen out of it);
    * the map is the one build.py uses, fed their current consistency (the old map kept the model's order, and equal
      values stay equal, as the function documents), so the retail spread is spent on that order;
    * the result is an edit layer per halfback whose value moves (the row's own fields for a record this refresh
      appended, which the retail fit would refuse an edit layer on). The lane's named overrides (RB_FIX, applied after
      this pass) still win for the scouted rookie Henderson; Harvey is not in the band, his fix is RB_FIX alone.
    """
    from mod_editor.core.nfl2k5_ratings_model import REVIEWED_HB_CONSISTENCY, reviewed_hb_consistency_map
    from ovr import OvrEmu
    records = final_records(doc)
    rows = {int(r["index"]): r for r in doc["roster_refresh"]["players"]}
    on_free_agent_list = {int(i) for i in doc["roster_refresh"]["free_agents"]}
    emu = OvrEmu(str(XBE))
    neutral_value = round(REVIEWED_HB_CONSISTENCY["mean"])
    band = []
    for idx, record in records.items():
        row = rows[idx]
        if record.values.get("position") != 7 or not row.get("team") or idx in on_free_agent_list:
            continue
        current = int(record.values["consistency"])
        probe = record.copy()
        probe.set("consistency", neutral_value)
        band.append({"index": idx, "name": f"{row['first']} {row['last']}", "team": row["team"],
                     "before": current, "neutral_ovr": int(emu.display(probe.encode(), 0))})
    band.sort(key=lambda m: (-m["neutral_ovr"], m["index"]))
    members = band[:REVIEWED_HB_CONSISTENCY["players"]]
    mapped = reviewed_hb_consistency_map([m["before"] for m in members])
    for m, value in zip(members, mapped):
        m["after"] = value
    moved = 0
    for m in sorted(members, key=lambda m: m["index"]):
        if m["after"] != m["before"]:
            row = rows[m["index"]]
            if row.get("new"):
                # a record this refresh appended carries its ratings in the row (an edit layer on an appended record
                # pins it, which the retail fit refuses; same route as the F5 fullback recodes)
                row["fields"]["consistency"] = m["after"]
                m["route"] = "row fields (appended record)"
            else:
                upsert_edit(doc, m["index"], row["first"], row["last"], {"consistency": m["after"]},
                            f"b81 review N3: reviewed HB consistency rank map ({m['before']} -> {m['after']})")
                m["route"] = "edit layer"
            moved += 1
    return {"halfbacks_on_clubs": len(band), "band": len(members), "moved": moved,
            "rule": "reviewed_hb_consistency_map (retail top-40 mean 59.2, sd 20.8) over the 40 best club halfbacks by neutral overall",
            "members": sorted(members, key=lambda m: m["index"])}


def extra_ratings() -> dict[str, dict]:
    import common
    from model import Data, rate_all
    from rst2_rate import FORTY_SOURCES, model_player
    common.CFG.update(work=str(MODEL_INPUTS), nflverse=str(NFLVERSE))
    wanted = {fa[0] for fa in NEW_FREE_AGENTS}
    rows = {}
    with gzip.open(NFLVERSE / "players.csv.gz", "rt", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            if row["gsis_id"] in wanted:
                rows[row["gsis_id"]] = row
    players = []
    for n, fa in enumerate(NEW_FREE_AGENTS):
        gsis, _first, _last, pos, *_rest = fa
        row = dict(rows[gsis])
        row["full_name"] = row["display_name"]
        row["entry_year"] = row.get("draft_year") or ""
        players.append(model_player(row, CODE_POS[pos], 100000 + n, "", "backup", AS_OF))
    for player in players:
        player["current"] = {}
    data = Data([str(FORTY_SOURCES)])
    rate_all(data, players, {p["gsis"]: None for p in players})
    return {p["gsis"]: {"ratings": {k: int(v) for k, v in p["ratings"].items()},
                        "age": p["age"], "years": p["years"]} for p in players}


def append_new_free_agents(doc: dict, extras: dict) -> list[dict]:
    rows = doc["roster_refresh"]["players"]
    have = {int(row["index"]) for row in rows}
    start = max(have) + 1
    cap = doc["free_agent_capacity"]
    need = cap["final_primary"] - start
    if need < len(NEW_FREE_AGENTS):
        raise SystemExit(f"only {need} vacant primary slots, need {len(NEW_FREE_AGENTS)}")
    priority = max((int(row[DEPTH_KEY]) for row in rows if DEPTH_KEY in row), default=0)
    made = []
    for offset, fa in enumerate(NEW_FREE_AGENTS):
        gsis, first, last, pos, college, birth, height, weight, jersey, years, evidence = fa
        idx = start + offset
        if idx in have:
            raise SystemExit(f"slot {idx} already used")
        got = extras[gsis]
        fields = dict(got["ratings"])
        born = dt.date.fromisoformat(birth)
        fields.update({"position": pos, "jersey": jersey, "height": height, "weight": weight,
                       "birth_month": born.month, "birth_day": born.day, "birth_year": born.year,
                       "years_pro": years, "depth_rank": 7, "depth_side": 7, "hand": 1,
                       "body": 2, "pbp_id": 9000 + jersey, "photo_id": 7100})
        if pos == 0:
            fields.update({"pass_accuracy": max(fields.get("pass_accuracy", 60), 68),
                           "pass_read_coverage": max(fields.get("pass_read_coverage", 55), 64),
                           "composure": max(fields.get("composure", 60), 68),
                           "consistency": max(fields.get("consistency", 55), 62),
                           "leadership": max(fields.get("leadership", 55), 70),
                           "scramble": max(fields.get("scramble", 45), 55)})
        else:
            fields.update({"run_blocking": 68 if last == "Horvath" else 66,
                           "pass_blocking": 62 if last == "Horvath" else 60,
                           "catch": 55 if last == "Horvath" else 52,
                           "strength": 66 if last == "Horvath" else 62,
                           "composure": 55 if last == "Horvath" else 48,
                           "consistency": 55 if last == "Horvath" else 45,
                           "leadership": 50 if last == "Horvath" else 45})
        row = {"birth_date": birth, "college": college, "depth_source": None, "fields": fields,
               "first": first, "gsis_id": gsis, "index": idx, "last": last, "new": True,
               "source": "https://github.com/nflverse/nflverse-data/releases/download/"
                         "players/players.csv.gz",
               "source_as_of": AS_OF.isoformat(), "source_name": f"{first} {last}",
               "status": "UFA", "team": "",
               "evidence": {**evidence, "checked_as_of": AS_OF.isoformat()},
               "rating_basis": {"model": "r1-ratings-v2.4", "tier": "backup",
                                "age": got["age"], "years": got["years"]},
               # I43 (b81 review F5): a dated depth free agent, priorities 1..n like the 712 the 11/25 base carries, so
               # the retail fit may leave him out and follows him with a new index instead of pinning an appended record
               DEPTH_KEY: priority + offset + 1}
        rows.append(row)
        doc["roster_refresh"]["free_agents"].append(idx)
        have.add(idx)
        made.append({"index": idx, "name": f"{first} {last}"})
    cap["free_agents"] = int(cap["free_agents"]) + len(NEW_FREE_AGENTS)
    cap["final_primary"] = max(int(cap["final_primary"]), max(have) + 1)
    doc["owner_named_free_agents"]["added"].extend(f"{fa[1]} {fa[2]}" for fa in NEW_FREE_AGENTS)
    return made


def apply_fixed_edits(doc: dict) -> dict:
    rows = {int(row["index"]): row for row in doc["roster_refresh"]["players"]}
    counts = Counter()
    for idx, (fields, reason) in {**QB_FIX, **RB_FIX}.items():
        row = rows[idx]
        upsert_edit(doc, idx, row["first"], row["last"], fields, reason)
        counts["qb" if idx in QB_FIX else "rb"] += 1
    for idx, (name, fields) in FB_RECODE.items():
        row = rows.get(idx)
        if row is None:
            continue
        if row.get("new"):
            # I43 (b81 review F5): the row this refresh created carries its own full field set, so the recode belongs in
            # it. An edit layer on an appended record pins that record (nfl2k5_roster_retail_fit.pinned_depth refuses it),
            # which is what broke the 128 MB source's retail fit.
            row["fields"].update(fields)
        else:
            upsert_edit(doc, idx, row["first"], row["last"], fields,
                        f"I43 {name}: recode H-back/tight end body to fullback")
        counts["fb"] += 1
    return dict(counts)


def missing_fb_recodes(doc: dict) -> list[str]:
    """FB recodes the 64 MB retail-capacity base cannot hold (its record is absent)."""
    have = {int(row["index"]) for row in doc["roster_refresh"]["players"]}
    return [f"{name} ({idx})" for idx, (name, _fields) in FB_RECODE.items() if idx not in have]


def trim_for_retail(doc: dict, max_index: int = 2572) -> dict:
    """Drop records and edits the 64 MB retail-capacity edition cannot hold.

    The 11/25 64 MB document keeps only primary indices through 2572; owner
    named free agents and the H-back recodes live in appended capacity slots.
    The 64 MB edition therefore ships without Cam Newton/Horvath/Ratkovich and
    without the FB record recodes (reported in REPORT.md).
    """
    import copy
    out = copy.deepcopy(doc)
    drop_players = {2765, 2914, 3077, 3417, 3432, 3433, 3434}
    out["roster_refresh"]["players"] = [row for row in out["roster_refresh"]["players"]
                                        if int(row["index"]) not in drop_players
                                        and int(row["index"]) <= max_index]
    out["roster_refresh"]["free_agents"] = [int(i) for i in out["roster_refresh"]["free_agents"]
                                            if int(i) <= max_index and int(i) not in drop_players]
    out["edits"] = [e for e in out["edits"]
                    if int(e["index"]) <= max_index and int(e["index"]) not in drop_players
                    or set(e) == {"fields", "first", "index", "last", "pool"}]
    out.pop("free_agent_capacity", None)
    out["owner_named_free_agents"]["added"] = [n for n in out["owner_named_free_agents"]["added"]
                                               if n not in ("Cam Newton", "Zander Horvath", "Clint Ratkovich")]
    from tools.franchise_economy import release_contracts as rc
    out = rc.strip(out)   # the trimmed source is not a shipped edition: it carries no contract import
    return out


def reimport_contracts(doc: dict, edition: int) -> tuple[dict, dict]:
    """Re-run the #48 OverTheCap contract import on the edited document (b81 review F4).

    The receipt records the hashes of the written roster body (written_body_before_sha256 / written_body_sha256) and of
    the document it ran on; this lane's college, ratings and roster edits change all three, so moving the receipt's
    hashes by hand leaves a layer the retail fit's check_after_fit rejects (it re-runs the import and compares). apply()
    strips the old layer first, so the run replaces the import instead of stacking it.
    """
    from tools.franchise_economy import release_contracts as rc
    meta, rows = rc.load_contracts(CONTRACTS)
    data = json.loads((ROOT / "data/nfl2k5_franchise_economy.json").read_text(encoding="utf-8"))
    return rc.apply(doc, edition, meta, rows, data)


def fit_64_edition(source_path: Path, out_path: Path | None) -> int:
    """The 64 MB edition is the retail fit of the finished 128 MB document (b81 review F5).

    The release gate's validate fits the 128 document and compares the variant with the shipped 64 one (every other
    refresh row the source's, the capacity route's clubs, the import floor plus margin), so the 64 cannot be built from
    the older 64 base: it must be the fit's own output. The fit leaves the contract import out; run it here afterwards
    for edition 64, which is what check_after_fit re-runs.
    """
    from tools import nfl2k5_roster_retail_fit as fit
    doc = rc.strip(load(source_path))
    raw = rc.dumps(doc).encode("utf-8")
    # Fit on the base the release gate validates on: the body the build makes from this source before the dated refresh
    # (release_contracts.users_dump_base), not the authoring stand-in the 128 MB document records. The two differ by
    # exactly one import vacancy, and the fit's count is a cliff (one fewer row puts a pinned club player, Jordan Mason,
    # past the count and drop_club_players releases him), so the base must be the gate's. The variant's own receipt then
    # names that base; the source's pin is dropped for this run only (the pin is the 128's, and a pin that disagrees
    # with the base is refused).
    base = rc.users_dump_base(doc)
    doc = copy.deepcopy(doc)
    for key in ("fa3_free_agent_depth", "free_agent_capacity"):
        if isinstance(doc.get(key), dict):
            doc[key] = {k: v for k, v in doc[key].items() if k != "base_sha256"}
    # the 64 MB edition is retail capacity: the XBE scale-out tables (draft-pick ownership, H-back roles) are not part
    # of it, exactly as the release gate validates (drop_xbe_sections)
    variant, receipt = fit.retail_variant(doc, base, drop_xbe_sections=True,
                                          source_sha256=__import__("hashlib").sha256(raw).hexdigest())
    variant, contract = reimport_contracts(variant, 64)
    report = {"fit": "retail capacity from " + str(source_path), "source_sha256_raw": __import__("hashlib").sha256(
        raw).hexdigest(), "fit_receipt": receipt,
        "contracts": {"changed": contract["summary"]["changed"],
                      "term_changed": contract["summary"]["term_changed"],
                      "in_season_moves": contract["summary"]["in_season_moves"],
                      "document_before_sha256": variant["b81_contract_refresh"]["document_before_sha256"]}}
    rows = {int(r["index"]): r for r in variant["roster_refresh"]["players"]}
    kept = {r.get("source_name") for r in rows.values()}
    report["new_free_agents"] = [{"name": name} for name in NEW_FREE_AGENTS_NAMES if name in kept]
    report["retail_capacity_omits"] = [name for name in NEW_FREE_AGENTS_NAMES if name not in kept]
    report["retail_capacity_omits_records"] = missing_fb_recodes(variant)
    report["counts"] = {"edits": len(variant["edits"]), "players": len(rows),
                        "free_agents": len(variant["roster_refresh"]["free_agents"]),
                        "capacity_free_agents": None, "final_primary": None}
    out = out_path or (OUT_DIR / "roster-edits-b81-refresh-20261125-retail-capacity-64mb.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(rc.dumps(variant), encoding="utf-8")
    report["out"] = str(out)
    report["out_sha256"] = __import__("hashlib").sha256(out.read_bytes()).hexdigest()
    report["out_bytes"] = out.stat().st_size
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "generator-report-64.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "fit_receipt"}, indent=2))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base", type=Path, default=BASE_128)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--no-ratings", action="store_true", help="skip the 202-row model pass")
    parser.add_argument("--retail-source", type=Path,
                        help="also write a 64 MB retail-capacity source (drops appended-only rows)")
    parser.add_argument("--retail-capacity", action="store_true",
                        help="the base is the existing 64 MB document: no new records, FB recode only where present")
    parser.add_argument("--fit-64", type=Path, metavar="SOURCE_128",
                        help="write the 64 MB edition as the retail fit of this finished 128 MB document "
                             "(tools/nfl2k5_roster_retail_fit.py) and run the contract import on it")
    args = parser.parse_args(argv)
    if args.fit_64:
        return fit_64_edition(args.fit_64, args.out)
    doc = load(args.base)
    # The base carries the release's #48 contract import. Take it off before this lane appends anything (the receipt
    # counts the edits at the tail of the list) and re-run it on the finished document at the end (F4).
    had_receipt = "b81_contract_refresh" in doc
    doc = rc.strip(doc)
    report = {"base": str(args.base), "base_sha256": __import__("hashlib").sha256(
        args.base.read_bytes()).hexdigest(), "base_contract_receipt_stripped": had_receipt}
    shortened = shorten_colleges(doc)
    report["colleges"] = college_pass(doc)
    report["colleges"]["shortened"] = shortened
    report["ratings"] = {"unrated": 0, "rated": 0, "skipped": True} if args.no_ratings else rating_pass(doc)
    report["hb_consistency"] = hb_consistency_pass(doc)
    if args.retail_capacity:
        report["new_free_agents"] = []
        report["retail_capacity_omits"] = ["Cam Newton", "Zander Horvath", "Clint Ratkovich"]
    else:
        extras = extra_ratings()
        report["new_free_agents"] = append_new_free_agents(doc, extras)
    report["edits"] = apply_fixed_edits(doc)
    if args.retail_capacity:
        report["retail_capacity_omits_records"] = missing_fb_recodes(doc)
    doc, contract = reimport_contracts(doc, 64 if args.retail_capacity else 128)
    report["contracts"] = {"changed": contract["summary"]["changed"],
                           "term_changed": contract["summary"]["term_changed"],
                           "in_season_moves": contract["summary"]["in_season_moves"],
                           "document_before_sha256": doc["b81_contract_refresh"]["document_before_sha256"]}
    capacity = doc.get("free_agent_capacity") or {}
    report["counts"] = {"edits": len(doc["edits"]), "players": len(doc["roster_refresh"]["players"]),
                        "free_agents": len(doc["roster_refresh"]["free_agents"]),
                        "capacity_free_agents": capacity.get("free_agents"),
                        "final_primary": capacity.get("final_primary")}
    out = args.out or (OUT_DIR / args.base.name)
    out.parent.mkdir(parents=True, exist_ok=True)
    # rc.dumps (indent 1, insertion order): the receipt's document_before_sha256 is this serialization of the
    # document the import ran on, so the staged file must round-trip to the same bytes (F4; a sorted/compact write
    # reorders the keys and no longer reproduces the pin).
    out.write_text(rc.dumps(doc), encoding="utf-8")
    if args.retail_source:
        trimmed = trim_for_retail(doc)
        args.retail_source.parent.mkdir(parents=True, exist_ok=True)
        args.retail_source.write_text(rc.dumps(trimmed), encoding="utf-8")
        report["retail_source"] = str(args.retail_source)
        report["retail_source_sha256"] = __import__("hashlib").sha256(
            args.retail_source.read_bytes()).hexdigest()
    report["out"] = str(out)
    report["out_sha256"] = __import__("hashlib").sha256(out.read_bytes()).hexdigest()
    report["out_bytes"] = out.stat().st_size
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report_name = "generator-report-64.json" if args.retail_capacity else "generator-report.json"
    (OUT_DIR / report_name).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
