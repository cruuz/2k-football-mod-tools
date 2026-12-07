#!/usr/bin/env python3
"""b81 wam-guards: THE1WAM's guard overalls and the missing Mike Onwenu, written into the beta 81 roster sources.

Owner ruling 12/6: "ours should be a mix of wam and our own, so wams for the players he lists, ours for the rest".
THE1WAM's 12/6 "Guards OVR's" post lists 22 guards. For each of them the DISPLAYED OVERALL the game computes (FUN_00246d80 /
FUN_00246d90 of the retail executable, run under Unicorn: tools/ratings_v2/ovr.py OvrEmu, mode 0) is moved to his number,
100 becoming 99 because ratings stop at 99. Every other player keeps his ratings.

The rule (written down, applied to every guard the same way):
  * only run_blocking, pass_blocking, strength and agility move (the game's guard composite also reads speed and
    consistency; those stay as they are);
  * all four move by one common whole-point shift k (the same number of points for each, so the gaps between a guard's
    four ratings do not change), then, only where k alone cannot land the displayed overall on the target (one point of
    all four is about 1.5 overall points), the fewest single-point trims (+1 or -1 on individual ratings, so a gap
    changes by at most one point); ratings stay in 1..99;
  * among the (k, trims) whose displayed overall equals the target the choice is: fewest trims, then the unrounded
    overall closest to the target, then the smallest |k|.
The weights are NOT touched (the owner is still deciding THE1WAM's guard weight rule); the overall includes the game's weight bonus, so the
solve is repeatable with ``--solve-only`` after a weight change.

Mike Onwenu (NE, G, nflverse 00-0036198, jersey 71) had no record: the 11/03 creation pass (tools/b780/rst2_create_players.py)
gives records only to players on a club's active list, and nflverse lists him RES (injured reserve) since before the 11/03
pull, so the plan carried him in ``unrepresented`` ("no native disc IR seed"). He is added exactly as that pass creates a
club player (nflverse identity and measurables, r1-ratings-v2.4 ratings, the reviewed headshot tone, the no-photo
selector) with status RES like the eight 11/25 injured joiners, then given WAM's 90 by the rule above.

  python3 tools/b81/b81_wam_guards.py            # 128 MB document from the staged stream-roster-logic one + the 64 MB fit
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "b780"))
sys.path.insert(0, str(ROOT / "tools" / "ratings_v2"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b81_stream_roster_logic as srl  # noqa: E402
import roster1_refresh_update as upd  # noqa: E402
import rst2_create_players as create  # noqa: E402
from b81_stream_roster_logic_paths import BASE_128, RELEASE, ROSTER  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402
from tools.franchise_economy import release_contracts as rc  # noqa: E402

# THE1WAM, 12/6 7:14 PM, "Guards OVR's", as posted (100 is not possible: ratings stop at 99)
WAM = (("Quinn Meinerz", 100), ("Quenton Nelson", 100), ("Joe Thuney", 99), ("Chris Lindstrom", 99), ("Tyler Smith", 96),
       ("Trey Smith", 94), ("Kevin Dotson", 93), ("Landon Dickerson", 91), ("Sam Cosmi", 91), ("Kevin Zeitler", 90),
       ("Mike Onwenu", 90), ("Robert Hunt", 89), ("Damien Lewis", 89), ("Peter Skoronski", 87), ("Isaac Seumalo", 86),
       ("Matthew Bergeron", 85), ("Dominick Puni", 85), ("Steve Avila", 85), ("Alijah Vera-Tucker", 84),
       ("Joe Tippmann", 83), ("Ezra Cleveland", 82), ("John Simpson", 81))
TARGET = {name: min(99, value) for name, value in WAM}
MOVING = ("run_blocking", "pass_blocking", "strength", "agility")
GUARD = 13
ONWENU_GSIS = "00-0036198"
ONWENU_TONE = {"skin": 5, "dreads": 1}   # ITA -30.6 on his NFL.com headshot (YuNet patches, tools/b780/rst2_headshots.py) = tone 5;
                                         # short dreadlocks on the same picture (the reviewed-tone step the other created players had)
AS_OF = "2026-11-25"
RATING_FIELDS = ("run_blocking", "pass_blocking", "strength", "agility", "speed", "consistency")


def load_emu():
    from ovr import OvrEmu
    from b81_stream_roster_logic_paths import XBE
    return OvrEmu(str(XBE))


def written(doc: dict):
    body = rc.written_body(doc, 128)
    document = rr.RosterDocument(body, scheme="one_pool", reference_year=2026)
    return document, {p.index: p for p in document.players if p.pool == "primary"}


def find(players: dict, doc: dict) -> dict[str, int]:
    """The record index of each of the 22 names: a guard (code 13) of that name on a club."""
    rows = {int(r["index"]): r for r in doc["roster_refresh"]["players"]}
    out = {}
    for name in TARGET:
        first, _, last = name.partition(" ")
        if name == "Mike Onwenu":
            out[name] = next(i for i, r in rows.items() if r.get("gsis_id") == ONWENU_GSIS)
            continue
        hits = [i for i, p in players.items() if p.first == first and p.last == last
                and p.record.values["position"] == GUARD and p.teams and i in rows]
        if len(hits) != 1:
            raise SystemExit(f"{name}: {len(hits)} guard records {hits}")
        out[name] = hits[0]
    return out


def shifted(record, k: int, extra=(0, 0, 0, 0)):
    """The record with every moving rating raised by the whole-point shift k, plus a 0/+-1 trim on each (kept in 1..99)."""
    new = record.copy()
    for field, trim in zip(MOVING, extra):
        new.set(field, max(1, min(99, int(record.values[field]) + k + trim)))
    return new


def solve(emu, record, target: int):
    """(new record, k, trims, unrounded overall*100): see the module docstring for the rule."""
    import itertools
    best, seen = None, {}
    for k in range(-45, 46):
        for extra in itertools.product((-1, 0, 1), repeat=4):
            candidate = shifted(record, k, extra)
            key = tuple(candidate.values[f] for f in MOVING)
            if key not in seen:
                blob = candidate.encode()
                seen[key] = (emu.display(blob, 0), emu.overall01(blob, 0) * 100.0)
            shown, exact = seen[key]
            if shown != target:
                continue
            rank = (sum(1 for t in extra if t), round(abs(exact - target), 6), abs(k), extra)
            if best is None or rank < best[0]:
                best = (rank, candidate, k, extra, exact)
    if best is None:
        raise SystemExit(f"no shift reaches {target}")
    return best[1], best[2], best[3], best[4]


def onwenu_row(doc: dict, index: int) -> dict:
    """The new club row for Mike Onwenu, built the way rst2_create_players.create builds one."""
    import csv
    fresh = upd.latest_roster(ROSTER)
    node = fresh[ONWENU_GSIS]
    assert node["status"] == "RES" and upd.club(node["team"]) == "NE", node
    rows = doc["roster_refresh"]["players"]
    charts_csv = srl.CHARTS
    by_team, _newest, _history = upd.latest_charts(charts_csv)
    entries = [e for team_entries in by_team.values() for e in team_entries if e["gsis_id"] == ONWENU_GSIS]
    mapping = upd.slot_positions(rows)
    chosen, _key = upd.best_entry(entries, GUARD, mapping)
    rated, receipt = srl._rate(rows, {ONWENU_GSIS: "G"})
    first, last = create.split_name(node["full_name"])
    year, month, day = (int(x) for x in node["birth_date"].split("-"))
    height, weight = int(float(node["height"])), int(float(node["weight"]))
    jersey = int(node["jersey_number"])
    entry = int(node["entry_year"])
    body_type = create.body_for(height, weight)
    fields = dict(rated[ONWENU_GSIS]["ratings"])
    fields.update(position=GUARD, jersey=jersey, height=height, weight=weight, birth_month=month, birth_day=day,
                  birth_year=year, years_pro=max(1, 2026 - entry + 1), depth_rank=7, depth_side=7,
                  hand=create.handedness().get(ONWENU_GSIS, 1), body=body_type,
                  pbp_id=create.commentary(last, jersey), photo_id=create.NO_PHOTO_REFRESH,
                  skin=ONWENU_TONE["skin"], face=create.face_for(ONWENU_GSIS, body_type), dreads=ONWENU_TONE["dreads"])
    row = dict(birth_date=node["birth_date"], college=node["college"], depth_source=upd.depth_source(chosen), fields=fields,
               first=first, gsis_id=ONWENU_GSIS, index=index, last=last, new=True, club_new=True, source=upd.ROSTER_URL,
               source_as_of=AS_OF, source_name=node["full_name"], source_week=node["week"], status="RES", team="NE")
    # the update tool's injured-reserve marks: roster week 12 (not a week 1 to 4 row) and no 2026 injury report -> 8 weeks
    row["ir_weeks"] = 17 if int(node["week"] or 0) <= 4 else 8
    return row, receipt


def add_onwenu(doc: dict) -> dict:
    rows = doc["roster_refresh"]["players"]
    assert not any(r.get("gsis_id") == ONWENU_GSIS for r in rows)
    index = max(int(r["index"]) for r in rows) + 1
    cap = doc["free_agent_capacity"]
    if index >= int(cap["final_primary"]):
        raise SystemExit(f"slot {index} is past the capacity ({cap['final_primary']})")
    row, receipt = onwenu_row(doc, index)
    rows.append(row)
    # the update tool's contract rule: a player newly on a club (here: on its injured reserve) with no contract gets the
    # one-year minimum placeholder, or the writer frees him (_rejoin_injured); the #48 import then fits his OverTheCap deal
    doc["roster_refresh"]["contract_initializations"].append(
        upd.placeholder(index, f"{row['first']} {row['last']}", row["fields"]["years_pro"], AS_OF))
    doc["roster_refresh"]["unrepresented"] = [u for u in doc["roster_refresh"]["unrepresented"]
                                              if u.get("gsis_id") != ONWENU_GSIS]
    return {"index": index, "ratings_model": receipt.get("model"), "depth_source": row["depth_source"],
            "ir_weeks": row["ir_weeks"]}


def apply_targets(doc: dict, emu, players: dict, indices: dict[str, int]) -> list[dict]:
    rows = {int(r["index"]): r for r in doc["roster_refresh"]["players"]}
    table = []
    for name, target in TARGET.items():
        index = indices[name]
        record = players[index].record
        before = {f: int(record.values[f]) for f in RATING_FIELDS}
        old_shown, old_exact = emu.display(record.encode(), 0), emu.overall01(record.encode(), 0) * 100.0
        new_record, shift, trims, exact = solve(emu, record, target)
        after = {f: int(new_record.values[f]) for f in RATING_FIELDS}
        change = {f: after[f] for f in MOVING if after[f] != before[f]}
        row = rows[index]
        if row.get("new"):
            row["fields"].update({f: after[f] for f in MOVING})
            route = "row fields (record created by the refresh)"
        elif change:
            srl.upsert_edit(doc, index, row["first"], row["last"], {f: after[f] for f in MOVING},
                            f"b81 wam-guards: THE1WAM's guard overall {WAM_VALUE[name]} (game overall {old_shown} -> {target}); "
                            f"all four ratings shifted by {shift:+d}, trims {list(trims)}")
            route = "edit layer"
        else:
            route = "unchanged"
        table.append({"index": index, "name": name, "team": row["team"], "wam": WAM_VALUE[name], "target": target,
                      "before": before, "after": after, "shift": shift, "trims": list(trims), "route": route,
                      "overall_before": old_shown, "overall_before_exact": round(old_exact, 3),
                      "overall_after": emu.display(new_record.encode(), 0), "overall_after_exact": round(exact, 3),
                      "studio_before": record.overall(), "studio_after": new_record.overall()})
    return table


WAM_VALUE = dict(WAM)


def build(args) -> int:
    doc = srl.load(args.base)
    doc = rc.strip(doc)
    report = {"base": str(args.base), "base_sha256": hashlib.sha256(args.base.read_bytes()).hexdigest()}
    if not args.solve_only:
        report["onwenu"] = add_onwenu(doc)
    emu = load_emu()
    _document, players = written(doc)
    indices = find(players, doc)
    report["guards"] = apply_targets(doc, emu, players, indices)
    doc, contract = srl.reimport_contracts(doc, 128)
    report["contracts"] = {"changed": contract["summary"]["changed"], "term_changed": contract["summary"]["term_changed"],
                           "in_season_moves": contract["summary"]["in_season_moves"],
                           "document_before_sha256": doc["b81_contract_refresh"]["document_before_sha256"]}
    out = args.out or (RELEASE / args.base.name)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(rc.dumps(doc), encoding="utf-8")
    report["out"] = str(out)
    report["out_sha256"] = hashlib.sha256(out.read_bytes()).hexdigest()
    report["out_bytes"] = out.stat().st_size
    RELEASE.mkdir(parents=True, exist_ok=True)
    (RELEASE / "wam-guards-report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "guards"}, indent=1))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base", type=Path, default=BASE_128, help="the finished 128 MB document (stream-roster-logic's)")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--solve-only", action="store_true", help="skip the Onwenu row (re-solve after a weight change)")
    parser.add_argument("--fit-64", type=Path, metavar="SOURCE_128", help="write the 64 MB edition from this finished 128 MB document")
    args = parser.parse_args(argv)
    if args.fit_64:
        return srl.fit_64_edition(args.fit_64, args.out)
    return build(args)


if __name__ == "__main__":
    raise SystemExit(main())
