#!/usr/bin/env python3
"""b81 ir-players: the injured-reserve players the 11/03 creation pass never gave a record.

nflverse (roster_2026, 11/25) lists 177 players as RES (injured reserve) who have no record in the game; the refresh plan
carries them in ``roster_refresh.unrepresented`` ("no native disc IR seed"), because tools/b780/rst2_create_players.py only
creates records for players on a club's active list. When their injured-reserve time ends in a franchise nobody comes back.
This tool adds them the way b81_wam_guards.py added Mike Onwenu: a new club row (status RES) on the next vacant create record,
nflverse identity and measurables, r1-ratings-v2.4 ratings, the skin tone measured on the headshot, the update tool's
minimum-contract placeholder (then the #48 OverTheCap import fits the real deal), IR weeks by the update tool's rule, and the
chart entry in ``depth_source`` (an injured-reserve player sits on no depth chain; the writer seats him at the overflow row).

What limits how many fit (measured on the written roster, ``capacity``):
  * import vacancies: every added player takes one vacant create record. The native importer needs
    nfl2k5_spare_capacity.IMPORT_FLOOR (106) of them (a moment or historic game imports two team files); the pipeline keeps
    that floor plus a margin of 10 (``--margin``). The 128 MB roster holds ``vacancies`` of them now;
  * a club's list (53 + practice squad + injured reserve) holds 65: a club past it releases a healthy player for room
    (nfl2k5_roster_refresh._make_room), so a club with no room is skipped, never overfilled.
Priority (starters first): the share of the player's 2026 depth chart rows (every snapshot, specialists excluded) at rank 1,
then the number of rows, then his gsis id. The selection walks that order and takes each player whose club has room until
the record limit is reached.

  python3 tools/b81/b81_ir_players.py [--limit N] [--margin 10]      # 128 MB document from the wam-guards one
  python3 tools/b81/b81_ir_players.py --fit-64 SOURCE_128            # the 64 MB retail fit of it
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "b780"))
sys.path.insert(0, str(ROOT / "tools" / "ratings_v2"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b81_stream_roster_logic as srl  # noqa: E402
import b81_wam_guards as wam  # noqa: E402
import roster1_refresh_update as upd  # noqa: E402
import rst2_create_players as create  # noqa: E402
from b81_stream_roster_logic_paths import BASE_128, RELEASE, ROSTER  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402
from mod_editor.core import nfl2k5_spare_capacity as capacity  # noqa: E402
from tools.franchise_economy import release_contracts as rc  # noqa: E402

AS_OF = "2026-11-25"
LIST_LIMIT = 65            # nfl2k5_roster_refresh.IR_LIST_LIMIT: 53 + practice squad + injured reserve per club
DEFAULT_MARGIN = 10


def candidates(doc: dict) -> list[dict]:
    """Every RES player of ``unrepresented`` with his nflverse row, chart entries and starter share."""
    plan = doc["roster_refresh"]
    fresh = upd.latest_roster(ROSTER)
    by_team, _newest, _history = upd.latest_charts(srl.CHARTS)
    chart = collections.defaultdict(list)
    for entries in by_team.values():
        for entry in entries:
            chart[entry["gsis_id"]].append(entry)
    want = {u["gsis_id"] for u in plan["unrepresented"] if u["status"] == "RES"}
    total, first = collections.Counter(), collections.Counter()
    with open(srl.CHARTS, newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            gsis = row["gsis_id"]
            if gsis in want and row["pos_grp"] != "Special Teams":
                total[gsis] += 1
                if row["pos_rank"] == "1":
                    first[gsis] += 1
    slots = create.Slots(plan["players"])
    out = []
    for gsis in sorted(want):
        node = fresh[gsis]
        item = {"gsis": gsis, "name": node["full_name"], "team": upd.club(node["team"]), "node": node,
                "entries": chart.get(gsis, []), "rows": total[gsis],
                "share": round(first[gsis] / total[gsis], 4) if total[gsis] else 0.0, "skip": None}
        if not node.get("birth_date") or not node.get("height"):
            # seven 11/25 RES rows (Jacob Roberts, Dominic Richardson, Chase Roberts, Malik Spencer, Sincere Brown,
            # Connor Hulstein, Xavier Williams) have neither: age, retirement and body type cannot be built from nothing
            item["position"], item["skip"] = None, "no birth date or height in the source"
            out.append(item)
            continue
        try:
            item["position"] = slots.position(node, item["entries"], int(float(node["weight"] or 0)))
        except (ValueError, KeyError) as exc:
            if node["depth_chart_position"] in ("S", "DB") or node["position"] == "DB":
                # a safety nflverse files as S/DB: his chart slots say which, else free safety
                item["position"] = "SS" if any(e["pos_abb"] == "SS" for e in item["entries"]) else "FS"
            else:
                item["position"], item["skip"] = None, f"no position rule: {exc}"
        out.append(item)
    out.sort(key=lambda c: (-c["share"], -c["rows"], c["gsis"]))
    return out


def club_room(doc: dict) -> dict[str, int]:
    """Places a club's list still has: 65 - practice squad - active - injured reserve (the writer's 'ir' policy)."""
    plan = doc["roster_refresh"]
    injured = collections.Counter(r["team"] for r in plan["players"] if r["status"] == "RES" and r["team"])
    return {t["team"]: LIST_LIMIT - len(t["reserves"]) - len(t["active"]) - injured[t["team"]] for t in plan["teams"]}


def vacancies(doc: dict) -> int:
    return capacity.import_vacancies(rc.written_body(doc, 128))


def select(doc: dict, limit: int, displace_share: float = 1.1) -> tuple[list[dict], list[dict]]:
    """(chosen, left out with a reason) in priority order. A club with no list room takes only a player whose starter
    share is at least ``displace_share`` (default: never); the writer then releases that club's lowest-ranked
    non-starter for the room, exactly as it already does for eight clubs (``displaces`` is set on him)."""
    room = club_room(doc)
    chosen, left = [], []
    for c in candidates(doc):
        if c["skip"]:
            left.append(c)
        elif len(chosen) >= limit:
            c["skip"] = "record limit"
            left.append(c)
        elif room.get(c["team"], 0) <= 0 and c["share"] < displace_share:
            c["skip"] = "club list full (65)"
            left.append(c)
        else:
            c["displaces"] = room.get(c["team"], 0) <= 0
            room[c["team"]] -= 1
            chosen.append(c)
    return chosen, left


def headshot_tone(node: dict, work: Path, framing) -> dict:
    """{skin, ita, source}: the pipeline's own tone (ITA patches on the headshot) or tone 0 with the reason."""
    from PIL import Image
    work.mkdir(parents=True, exist_ok=True)
    path = work / f"{node['gsis_id']}.png"
    try:
        if not path.exists():
            request = urllib.request.Request(node["headshot_url"], headers={"User-Agent": "Mozilla/5.0"})
            path.write_bytes(urllib.request.urlopen(request, timeout=60).read())
        got = framing.tone(Image.open(path))
    except Exception as exc:                                 # no picture, no network, no face
        return {"skin": 0, "ita": None, "source": f"none ({type(exc).__name__}): default tone 0"}
    if not got:
        return {"skin": 0, "ita": None, "source": "no face found: default tone 0"}
    from rst2_headshots import tone_from_ita
    return {"skin": tone_from_ita(got["ita"]), "ita": got["ita"], "source": "headshot"}


def build_rows(doc: dict, chosen: list[dict], work: Path, model_path: Path) -> tuple[list[dict], dict]:
    from rst2_headshots import Framing
    plan = doc["roster_refresh"]
    rows = plan["players"]
    mapping = upd.slot_positions(rows)
    rated, receipt = srl._rate(rows, {c["gsis"]: c["position"] for c in chosen})
    framing = Framing(str(model_path))
    injuries = ROSTER.with_name("injuries_2026.csv")
    reports = upd.last_injury_reports(injuries) if injuries.is_file() else {}
    parts = upd.last_injury_parts(injuries) if injuries.is_file() else {}
    lefty = create.handedness()
    index = max(int(r["index"]) for r in rows) + 1
    made, tones = [], {}
    for c in chosen:
        node, gsis = c["node"], c["gsis"]
        first, last = create.split_name(node["full_name"])
        for text in (first, last):
            rr.validate_name(text)
        year, month, day = (int(x) for x in node["birth_date"].split("-"))
        height, weight = int(float(node["height"])), int(float(node["weight"]))
        jersey = int(node["jersey_number"])
        entry = int(node["entry_year"]) if str(node.get("entry_year") or "").isdigit() else 2026 - int(float(node["years_exp"] or 0))
        body_type = create.body_for(height, weight)
        tone = headshot_tone(node, work, framing)
        tones[gsis] = tone
        fields = dict(rated[gsis]["ratings"])
        fields.update(position=create.CODES[c["position"]], jersey=jersey, height=height, weight=weight, birth_month=month,
                      birth_day=day, birth_year=year, years_pro=max(1, 2026 - entry + 1), depth_rank=7, depth_side=7,
                      hand=lefty.get(gsis, 1), body=body_type, pbp_id=create.commentary(last, jersey),
                      photo_id=create.NO_PHOTO_REFRESH, skin=tone["skin"], face=create.face_for(gsis, body_type), dreads=0)
        chosen_entry, _key = upd.best_entry(c["entries"], fields["position"], mapping)
        row = dict(birth_date=node["birth_date"], college=node["college"],
                   depth_source=upd.depth_source(chosen_entry) if chosen_entry else None, fields=fields, first=first,
                   gsis_id=gsis, index=index, last=last, new=True, club_new=True, source=upd.ROSTER_URL,
                   source_as_of=AS_OF, source_name=node["full_name"], source_week=node["week"], status="RES", team=c["team"])
        long_term = int(node["week"] or 0) <= 4 or 0 < reports.get(gsis, 0) <= 3     # roster1_refresh_update's IR1 rule
        row["ir_weeks"] = 17 if long_term else 8
        if parts.get(gsis):
            row["ir_injury"] = parts[gsis]
        rows.append(row)
        plan["contract_initializations"].append(
            upd.placeholder(index, f"{first} {last}", fields["years_pro"], AS_OF))
        made.append({"index": index, "gsis": gsis, "name": node["full_name"], "team": c["team"], "position": c["position"],
                     "share": c["share"], "rows": c["rows"], "displaces": c.get("displaces", False), "tone": tone, "ir_weeks": row["ir_weeks"],
                     "ratings_tier": rated[gsis].get("tier")})
        index += 1
    plan["unrepresented"] = [u for u in plan["unrepresented"] if u["gsis_id"] not in {c["gsis"] for c in chosen}]
    return made, receipt


def build(args) -> int:
    doc = rc.strip(srl.load(args.base))
    report = {"base": str(args.base), "base_sha256": hashlib.sha256(args.base.read_bytes()).hexdigest()}
    free = vacancies(doc)
    floor = capacity.IMPORT_FLOOR
    allowed = max(0, free - (floor + args.margin))
    limit = allowed if args.limit is None else min(args.limit, allowed)
    report["capacity"] = {"import_vacancies": free, "import_floor": floor, "margin": args.margin,
                          "hard_limit_at_floor": free - floor, "limit_with_margin": allowed, "limit_used": limit,
                          "club_room": club_room(doc)}
    chosen, left = select(doc, limit, args.displace_share)
    report["left_out"] = [{"name": c["name"], "team": c["team"], "position": c["position"], "share": c["share"],
                           "rows": c["rows"], "why": c["skip"]} for c in left]
    made, receipt = build_rows(doc, chosen, args.work, args.model)
    report["added"] = made
    college = srl.college_pass(doc)
    report["colleges"] = {k: college[k] for k in ("free_slots", "aliases_added", "fallbacks", "max_label")}
    doc, contract = srl.reimport_contracts(doc, 128)
    report["contracts"] = {"changed": contract["summary"]["changed"], "term_changed": contract["summary"]["term_changed"],
                           "document_before_sha256": doc["b81_contract_refresh"]["document_before_sha256"]}
    out = args.out or (RELEASE / args.base.name)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(rc.dumps(doc), encoding="utf-8")
    report["out"], report["out_bytes"] = str(out), out.stat().st_size
    report["out_sha256"] = hashlib.sha256(out.read_bytes()).hexdigest()
    RELEASE.mkdir(parents=True, exist_ok=True)
    carry = args.carry_report or (args.base.parent / "generator-report.json")
    if carry.is_file():
        # the stream-roster-logic tests and checker read generator-report.json beside the documents: carry its sections
        # (colleges, ratings, hb_consistency, ...) and replace what this document changes
        general = json.loads(carry.read_text(encoding="utf-8"))
        general["colleges"] = {**general.get("colleges", {}), **report["colleges"]}
        general.update(base=str(args.base), base_sha256=report["base_sha256"], contracts=report["contracts"], out=report["out"],
                       out_sha256=report["out_sha256"], out_bytes=report["out_bytes"],
                       counts={"edits": len(doc["edits"]), "players": len(doc["roster_refresh"]["players"]),
                               "free_agents": len(doc["roster_refresh"]["free_agents"]),
                               "capacity_free_agents": doc["free_agent_capacity"].get("free_agents"),
                               "final_primary": doc["free_agent_capacity"].get("final_primary")},
                       ir_players={"added": len(report["added"]), "report": "ir-players-report.json"})
        (RELEASE / "generator-report.json").write_text(json.dumps(general, indent=2) + "\n", encoding="utf-8")
    (RELEASE / "ir-players-report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("added", "left_out")}, indent=1))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base", type=Path, default=BASE_128, help="the finished 128 MB document (the wam-guards one)")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--carry-report", type=Path, default=None,
                        help="generator-report.json to carry into the new one (default: the one beside --base, if any)")
    parser.add_argument("--limit", type=int, default=None, help="add at most N (default: as many as the capacity allows)")
    parser.add_argument("--margin", type=int, default=DEFAULT_MARGIN, help="import vacancies kept above the floor")
    parser.add_argument("--displace-share", type=float, default=0.1,
                        help="a club with no list room still takes a player at or above this starter share (the writer "
                             "releases its lowest-ranked non-starter); 1.1 = never")
    parser.add_argument("--work", type=Path, default=Path("headshots"), help="where headshots are cached")
    parser.add_argument("--model", type=Path, default=Path("face_detection_yunet_2023mar.onnx"),
                        help="the YuNet face model the real-portraits pipeline uses")
    parser.add_argument("--fit-64", type=Path, metavar="SOURCE_128")
    args = parser.parse_args(argv)
    if args.fit_64:
        return srl.fit_64_edition(args.fit_64, args.out)
    return build(args)


if __name__ == "__main__":
    raise SystemExit(main())
