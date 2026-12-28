#!/usr/bin/env python3
"""b81 starters: bring the dated roster refresh to a
newer day, step (a): clubs, numbers and depth charts. Injuries and new records are separate steps.

The method is tools/b780/roster1_refresh_update.py on a newer nflverse pull. The clubs' own roster pages (saved HTML,
<CLUB>.html) are read first and win over nflverse for club, section (active, practice squad, reserve) and number.

  b81_starters_refresh.py official roster_2026.csv CLUB_PAGES_DIR OUT.csv [--pin CLUB "Name" STATUS] [--report R.json]
  b81_starters_refresh.py apply BASE.json OUT.csv depth_charts.csv injuries.csv BASE_BODY CONTRACTS.json OUT.json
                          --as-of DATE [--order CLUB "First QB,Second QB"] [--summary S.json]

BASE_BODY is the roster body built from BASE.json; CONTRACTS.json is the contract snapshot BASE.json was imported from
(tools/franchise_economy/release_contracts.py), which is run again on the result.
"""
from __future__ import annotations

import argparse
import collections
import csv
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "b780")]

NFLVERSE_CLUB = {"LA": "LAR"}


def norm(name):
    name = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    return re.sub(r"[^a-z]", "", re.sub(r"\b(jr|sr|ii|iii|iv|v)\.?$", "", name.strip().lower()).strip())


def section_status(section):
    """A club page's table caption as an nflverse roster status (None: not on the club)."""
    for prefix, status in (("Practice", "DEV"), ("Active", "ACT"), ("Reserve", "RES")):
        if section.startswith(prefix):
            return status
    return None


def club_page(text):
    """[(section, name, number, position)] of one club roster page."""
    rows = []
    for table in re.findall(r"<table.*?</table>", text, re.S):
        caption = re.search(r"<caption[^>]*>(.*?)</caption>", table, re.S)
        section = re.sub(r"<[^>]+>|\s+", " ", caption.group(1) if caption else "").strip()
        for tr in re.findall(r"<tr.*?</tr>", table, re.S):
            cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<td.*?</td>", tr, re.S)]
            if len(cells) >= 3:
                rows.append((section, re.sub(r"\s+", " ", cells[0]), cells[1], cells[2]))
    return rows


def official_rows(rows, pages, pins=None):
    """Rewrite nflverse roster rows (in place) to the club pages; returns (changes, unmatched page rows).

    ``pins`` {(club, page name): status} overrides a page's section where other sources agree it is out of date."""
    pins = pins or {}

    def club_of(row):
        return NFLVERSE_CLUB.get(row["team"], row["team"])

    by_club, by_name = collections.defaultdict(list), collections.defaultdict(list)
    for row in rows:
        for name in {row["full_name"], f"{row['football_name']} {row['last_name']}",
                     f"{row['first_name']} {row['last_name']}"}:
            by_club[club_of(row), norm(name)].append(row)
            by_name[norm(name)].append(row)

    def unique(found):
        return list({r["gsis_id"]: r for r in found}.values())

    listed, unmatched = {}, []
    for club, page in pages.items():
        for section, name, number, position in page:
            status = pins.get((club, name.strip()), section_status(section))
            if not status:
                continue
            name = name.strip()
            found = unique(by_club.get((club, norm(name)), []))
            if not found:
                last, first = norm(name.split(" ", 1)[-1]), name[:1].lower()
                found = unique([r for r in rows if club_of(r) == club and norm(r["last_name"]) == last
                                and r["first_name"][:1].lower() == first])
            if not found:
                found = unique(by_name.get(norm(name), []))
            if len(found) > 1:
                found = ([r for r in found if r["jersey_number"] == number]
                         or [r for r in found if r["position"] == position] or found)
            if len(found) != 1:
                unmatched.append((club, name, number, position, status, len(found)))
                continue
            listed.setdefault(found[0]["gsis_id"], (club, status, number))
    week = collections.defaultdict(int)
    for row in rows:
        if row["status"] in ("ACT", "INA"):
            week[club_of(row)] = max(week[club_of(row)], int(row["week"] or 0))
    changes = []
    for row in rows:
        if row["gsis_id"] not in listed:
            continue
        club, status, number = listed[row["gsis_id"]]
        old = (club_of(row), row["status"], row["jersey_number"])
        keep = status == "ACT" and row["status"] == "INA"          # a game-day inactive is on the 53
        if not keep:
            row["status"] = status
        row["team"] = "LA" if club == "LAR" and row["team"] == "LA" else club
        row["week"] = str(max(int(row["week"] or 0), week[club]))
        if number.isdigit():
            row["jersey_number"] = number
        new = (club, row["status"], row["jersey_number"])
        if new != old:
            changes.append({"name": row["full_name"], "was": old, "now": new})
    return changes, unmatched


def order_quarterbacks(plan, orders):
    """Put the named quarterbacks first, in order; anyone else keeps his order behind them."""
    from mod_editor.core import nfl2k5_roster_refresh as refresh
    rows = {r["index"]: r for r in plan["players"]}
    for team in plan["teams"]:
        order = orders.get(team["team"])
        if not order:
            continue
        passers = {f"{rows[i]['first']} {rows[i]['last']}": i for i in team["active"]
                   if i in rows and rows[i]["fields"].get("position") == 0}
        missing = [name for name in order if name not in passers]
        if missing:
            raise ValueError(f"{team['team']}: not an active quarterback: {', '.join(missing)}")
        ranked = [passers[n] for n in order] + sorted((i for n, i in passers.items() if n not in order),
                                                      key=lambda i: rows[i]["fields"]["depth_rank"])
        for k, index in enumerate(ranked):
            rank, side = refresh.native_depth_pair(k)
            rows[index]["fields"].update(depth_rank=rank, depth_side=side)


def keep_named(plan, orders):
    """A named quarterback the update left off a full 53 (a man elevated from the practice squad goes first there) takes
    the place of the club's last inactive player on the deepest chart row, who goes to the practice squad instead."""
    rows = {r["index"]: r for r in plan["players"]}
    swaps = []
    for team in plan["teams"]:
        for name in orders.get(team["team"], ()):
            index = next((i for i in team["reserves"] if i in rows
                          and f"{rows[i]['first']} {rows[i]['last']}" == name), None)
            if index is None:
                continue
            team["reserves"].remove(index)
            if len(team["active"]) >= 53:
                out = max((rows[i] for i in team["active"] if i in rows and rows[i]["fields"].get("position") != 0),
                          key=lambda r: (bool(r.get("club_new")), r["status"] == "INA", r["fields"].get("depth_rank", 7), r["index"]))
                team["active"].remove(out["index"])
                team["reserves"].append(out["index"])
                out["status"] = "DEV"
                swaps.append(f"{team['team']} {name} on the 53, {out['first']} {out['last']} to the practice squad")
            team["active"].append(index)
            rows[index]["status"] = "ACT"
            rows[index]["fields"].setdefault("depth_rank", 7)
            rows[index]["fields"].setdefault("depth_side", 7)
    return swaps


def apply_injuries(plan, table, charts, snaps=None):
    """Today's injuries (a reviewed table, see its "about") onto the plan: 4 weeks or more goes on the reserve list,
    less stays on the 53, hurt. A hurt man under four weeks who was first at his slot since October goes back in front
    of the man now listed there (the real number one first, with his injury). Returns what moved."""
    from mod_editor.core import nfl2k5_roster_refresh as refresh
    rows = {r["index"]: r for r in plan["players"]}
    by_gsis = {r["gsis_id"]: r for r in plan["players"] if r.get("gsis_id")}
    teams = {t["team"]: t for t in plan["teams"]}

    def club_of(row):
        return NFLVERSE_CLUB.get(row["team"], row["team"])

    first, newest = {}, {}
    for r in charts:
        club = club_of(r)
        newest[club] = max(newest.get(club, ""), r["dt"])
        if r["pos_rank"] == "1" and r["pos_grp"] != "Special Teams" and r["dt"] >= "2026-10-01":
            key = club, r["gsis_id"]
            if r["dt"] >= first.get(key, ("", ""))[0]:
                first[key] = r["dt"], r["pos_abb"]
    now_first = {(club_of(r), r["pos_abb"]): r["gsis_id"] for r in charts
                 if r["pos_rank"] == "1" and r["pos_grp"] != "Special Teams" and r["dt"] == newest[club_of(r)]}
    report = {"to_reserve": [], "to_active": [], "starters_first": [], "healthy_to_fill_a_position": [], "stays_on_reserve_no_room": [],
              "to_practice_squad_for_a_starter": [], "not_in_plan": []}
    hurt, touched = [], set()          # touched: (club, position) charts to number again
    waiting = set()                    # came off the reserve list, hurt
    healed = {}                        # came off the reserve list, healthy: {record: his injury}

    def group_of(team, position):
        group = [rows[i] for i in team["active"] if i in rows and rows[i]["fields"].get("position") == position]
        return sorted(group, key=lambda r: (r["fields"].get("depth_rank", 99), r["fields"].get("depth_side", 99)))

    def number(group):
        for k, r in enumerate(group):
            rank, side = refresh.native_depth_pair(k)
            r["fields"].update(depth_rank=rank, depth_side=side)

    for item in table["players"]:
        row = by_gsis.get(item["gsis_id"])
        if row is None or row.get("team") not in teams or row["status"] not in ("ACT", "INA", "RES") or (
                row["status"] != "RES" and row["index"] not in teams[row["team"]]["active"]):
            report["not_in_plan"].append(f"{item['team']} {item['name']}")
            continue
        team, index, weeks = teams[row["team"]], row["index"], item["weeks"]
        name = f"{team['team']} {item['name']}"
        for key in ("ir_weeks", "ir_injury", "ir_diagnosis", "injury_now"):
            row.pop(key, None)
        if weeks:
            row["injury_now"] = {"weeks": weeks, "finding": item["finding"], "basis": item["basis"]}
        if weeks >= refresh.IR_LONG_WEEKS:
            if index in team["active"]:
                team["active"].remove(index)
                for key, value in team["specialists"].items():
                    if value == index:
                        team["specialists"][key] = None
                row["status"] = "RES"
                touched.add((team["team"], row["fields"].get("position")))
                report["to_reserve"].append(name)
        else:
            if row["status"] == "RES":
                team["active"].append(index)
                row["status"] = "ACT"
                row["fields"].pop("depth_rank", None)          # he goes to the back of his chart
                row["fields"].pop("depth_side", None)
                touched.add((team["team"], row["fields"].get("position")))
                report["to_active"].append(name)
                if not weeks:
                    healed[index] = item["finding"]
                else:
                    waiting.add(f"{team['team']} {row['first']} {row['last']}")
            if weeks:
                hurt.append((team, row))
    # a position may not open with nobody healthy: its man with the fewest weeks left plays
    for team in plan["teams"]:
        by_position = collections.defaultdict(list)
        for i in team["active"]:
            if i in rows:
                by_position[rows[i]["fields"].get("position")].append(rows[i])
        for group in by_position.values():
            if all(r.get("injury_now") for r in group):
                row = min(group, key=lambda r: (r["injury_now"]["weeks"], r["fields"].get("depth_rank", 7)))
                row.pop("injury_now")
                hurt.remove((team, row))
                report["healthy_to_fill_a_position"].append(f"{team['team']} {row['first']} {row['last']}")
    # a chart with a man added or removed is numbered again in its own order (two men may not hold one locked row)
    for club, position in touched:
        number(group_of(teams[club], position))
    for team, row in hurt:
        club = team["team"]
        held = first.get((club, row["gsis_id"]))
        stand_in = by_gsis.get(now_first.get((club, held[1])) if held else None)
        if stand_in is None or stand_in is row or stand_in["index"] not in team["active"]:
            continue
        group = group_of(team, row["fields"].get("position"))
        if stand_in not in group or group.index(row) < group.index(stand_in):
            continue
        there = group.index(stand_in)
        group.remove(row)
        group.insert(there, row)
        number(group)
        report["starters_first"].append(f"{club} {row['first']} {row['last']} ahead of "
                                        f"{stand_in['first']} {stand_in['last']}")
    # no room on the 53 for a man back within three weeks: he stays on injured reserve (four weeks), the men lowest on
    # their charts first and a starter last
    for team in plan["teams"]:
        while len(team["active"]) > 53:
            back = [r for t, r in hurt if t is team and f"{t['team']} {r['first']} {r['last']}" in waiting]
            back = back or [rows[i] for i in team["active"] if i in healed]     # really on injured reserve, back at practice
            if not back:
                break
            row = max(back, key=lambda r: ((team["team"], r["gsis_id"]) not in first,
                                           r["fields"].get("depth_rank", 7), r["index"]))
            if (team["team"], row["gsis_id"]) in first and row["index"] not in healed and len(team["reserves"]) < 12:
                # the club's own number one keeps his place, hurt: a healthy backup goes to the practice squad, the
                # one with the fewest snaps of the season (``snaps``: a man not in it stays), of those the deepest
                deep = [rows[i] for i in team["active"] if i in rows and rows[i]["fields"].get("position") not in (0, 1, 2)
                        and not rows[i].get("injury_now") and (team["team"], rows[i]["gsis_id"]) not in first
                        and i not in team["specialists"].values() and (snaps is None or rows[i]["gsis_id"] in snaps)]
                out = min(deep, key=lambda r: ((snaps or {}).get(r["gsis_id"], 0), -r["fields"].get("depth_rank", 7), -r["index"]))
                team["active"].remove(out["index"])
                team["reserves"].append(out["index"])
                out["status"] = "DEV"
                report["to_practice_squad_for_a_starter"].append(
                    f"{team['team']} {out['first']} {out['last']} for {row['first']} {row['last']}")
                number(group_of(team, out["fields"].get("position")))
                continue
            team["active"].remove(row["index"])
            row["status"] = "RES"
            finding = row.get("injury_now", {}).get("finding") or healed.pop(row["index"], None)
            if finding:
                row["injury_now"] = {"weeks": refresh.IR_LONG_WEEKS, "finding": finding,
                                     "basis": "no room on the 53, stays on injured reserve"}
            else:                          # an illness: no injury of the game fits, the writer picks one by its own rule
                row["ir_weeks"] = refresh.IR_LONG_WEEKS
            hurt[:] = [h for h in hurt if h[1] is not row]
            report["stays_on_reserve_no_room"].append(f"{team['team']} {row['first']} {row['last']}")
            number(group_of(team, row["fields"].get("position")))
    for team in plan["teams"]:
        if len(team["active"]) > 53:
            raise ValueError(f"{team['team']}: {len(team['active'])} active players")
    return report


def release_from_reserve(plan, names):
    """A club's list holds 65. Where even an empty practice squad is not room enough, the named reserve player (the
    lowest rated) becomes a free agent instead of a healthy man off the 53."""
    for club, name in names:
        row, = [r for r in plan["players"] if r.get("team") == club and r["status"] == "RES"
                and f"{r['first']} {r['last']}" == name]
        _to_free_agents(plan, row)


def _to_free_agents(plan, row):
    row["status"] = "CUT"
    row.pop("injury_now", None)
    plan["free_agents"].append(row["index"])
    for key in ("contract_initializations", "contract_corrections"):
        plan[key] = [c for c in plan.get(key, ()) if c["index"] != row["index"]]


def mark_regulars(plan, regulars):
    """``starts_healthy`` on every injured reserve man of ``regulars`` (gsis ids), and on nobody else. Returns the count."""
    count = 0
    for row in plan["players"]:
        row.pop("starts_healthy", None)
        if row["status"] == "RES" and row.get("gsis_id") in regulars:
            row["starts_healthy"] = True
            count += 1
    return count


CLUB_LIST = 65          # the game's list of a club: the 53, injured reserve and the practice squad together


def trim_full_clubs(plan, snaps, moved_down=()):
    """A club with more than 65 men gives up practice squad men, those with the fewest snaps of the season first (the
    writer would take the lowest rated, who may have played). With no squad left a healthy backup of the 53 goes,
    chosen the same way. ``snaps``: {gsis id: [snaps, overall]}, with equal
    snaps the lower rated goes; a man not in it stays. ``moved_down``: "CLUB First Last" of the
    men apply_injuries took off the 53; they leave after the rest of their squad. Returns who left."""
    rows, gone = {r["index"]: r for r in plan["players"]}, []

    def order(index):
        row = rows[index]
        return (f"{row['team']} {row['first']} {row['last']}" in moved_down, snaps[row["gsis_id"]],
                -row["fields"].get("depth_rank", 7), -index)

    for team in plan["teams"]:
        reserve = sum(1 for r in plan["players"] if r["team"] == team["team"] and r["status"] == "RES")
        while len(team["active"]) + reserve + len(team["reserves"]) > CLUB_LIST:
            held = set(team["specialists"].values())
            squad = [i for i in team["reserves"] if i in rows and rows[i].get("gsis_id") in snaps]
            backups = [i for i in team["active"] if i in rows and rows[i].get("gsis_id") in snaps and i not in held
                       and not rows[i].get("injury_now") and rows[i]["fields"].get("depth_rank", 7) >= 2]
            if not squad and not backups:
                raise ValueError(f"{team['team']}: nobody can make room")
            out = min(squad or backups, key=order)
            (team["reserves"] if squad else team["active"]).remove(out)
            _to_free_agents(plan, rows[out])
            gone.append(f"{team['team']} {rows[out]['first']} {rows[out]['last']}, {snaps[rows[out]['gsis_id']][0]} snaps, "
                        + ("practice squad" if squad else "the 53"))
    return gone


def correct_skins(document, corrections, body):
    """Skin tones checked against official photos (the heads are built in them): only the low three bits of the skin
    byte change, and only on a man whose tone still is the one that was compared."""
    from mod_editor.core import nfl2k5_roster_records as rr
    records = {p.index: p for p in rr.RosterDocument(body, scheme="one_pool", reference_year=2026).by_pool("primary")}
    for item in corrections:
        player = records[item["index"]]
        raw = player.record.skin
        if (player.first, player.last) != (item["first"], item["last"]) or raw & 7 != item["was"]:
            raise ValueError(f"skin: {item['first']} {item['last']} is not the player or tone that was compared")
        document["edits"].append({"index": item["index"], "first": item["first"], "last": item["last"],
                                  "pool": "primary", "fields": {"skin_low": item["skin"] & 1, "skin_high": (raw & ~7 | item["skin"]) >> 1}})


def set_guardian_caps(document, names, body):
    """The men seen wearing a Guardian Cap in a 2026 game: set +0x53 bit 5 (unknown_53_high 0x10), keep the rest."""
    from mod_editor.core import nfl2k5_roster_records as rr
    records = {p.index: p for p in rr.RosterDocument(body, scheme="one_pool", reference_year=2026).by_pool("primary")}
    for item in names:
        player = records[item["index"]]
        new = next((row for row in document["roster_refresh"]["players"]
                    if row["index"] == item["index"] and row.get("new")), None)
        if new is not None:
            # a record the refresh creates: an edit would be written over, the bit goes in the row
            if (new["first"], new["last"]) != (item["first"], item["last"]):
                raise ValueError(f"guardian cap: {item['first']} {item['last']} is not the new row {item['index']}")
            new["fields"]["unknown_53_high"] = new["fields"].get("unknown_53_high", 0) | 0x10
            continue
        if (player.first, player.last) != (item["first"], item["last"]):
            raise ValueError(f"guardian cap: {item['first']} {item['last']} is not record {item['index']}")
        value = player.record.values["unknown_53_high"]
        for edit in document["edits"]:
            if edit["index"] == item["index"]:
                value = edit["fields"].get("unknown_53_high", value)
        document["edits"].append({"index": item["index"], "first": item["first"], "last": item["last"],
                                  "pool": "primary", "fields": {"unknown_53_high": value | 0x10}})


def free_clashing_numbers(plan):
    """Two men of one active list on one number: the later record takes the first free number of his position's range
    (a club page that lists a new man with no number leaves him on an old club's). Returns what moved."""
    from mod_editor.core import nfl2k5_roster_records as rr
    rows = {r["index"]: r for r in plan["players"]}
    moved = []
    for team in plan["teams"]:
        worn = {}
        for index in sorted(team["active"]):
            if index not in rows or "jersey" not in rows[index]["fields"]:
                continue
            number = rows[index]["fields"]["jersey"]
            if number not in worn:
                worn[number] = index
                continue
            taken = {rows[i]["fields"].get("jersey") for i in team["active"] if i in rows}
            ranges = rr.jersey_ranges(rows[index]["fields"]["position"], 2026, "one_pool")
            new = next(n for low, high in ranges for n in range(low, high + 1) if n not in taken and n > 0)
            rows[index]["fields"]["jersey"] = new
            moved.append(f"{team['team']} {rows[index]['first']} {rows[index]['last']}: #{number} -> #{new}")
    return moved


def apply(args):
    import roster1_refresh_update as update
    from tools.franchise_economy import release_contracts as contracts

    base = contracts.strip(json.loads(Path(args.base).read_text(encoding="utf-8")))
    document, summary = update.update(base, args.roster, args.charts, args.as_of, Path(args.body).read_bytes(),
                                      args.injuries, str(ROOT / "data" / "nfl_2026_schedule.json"))
    orders = {c: n.split(",") for c, n in args.order}
    snaps = json.loads(Path(args.snaps).read_text(encoding="utf-8")) if args.snaps else None
    summary["kept_on_the_53"] = keep_named(document["roster_refresh"], orders)
    if args.injuries_now:
        with open(args.charts, encoding="utf-8", newline="") as handle:
            charts = list(csv.DictReader(handle))
        table = json.loads(Path(args.injuries_now).read_text(encoding="utf-8"))
        summary["current_injuries"] = apply_injuries(document["roster_refresh"], table, charts, snaps)
    release_from_reserve(document["roster_refresh"], args.release_reserve)
    if snaps is not None:
        summary["off_a_full_club"] = trim_full_clubs(
            document["roster_refresh"], snaps, {m.split(" for ")[0] for m in summary.get("current_injuries", {}).get(
                "to_practice_squad_for_a_starter", ())})
    if args.regulars:
        summary["start_when_healthy"] = mark_regulars(
            document["roster_refresh"], set(json.loads(Path(args.regulars).read_text(encoding="utf-8"))))
    order_quarterbacks(document["roster_refresh"], orders)
    summary["numbers_moved_off_a_clash"] = free_clashing_numbers(document["roster_refresh"])
    if args.photo_ids:
        # each new record with no portrait gets its own id (his head and hair are chosen by it); the card still
        # shows "no photo" until a portrait is listed under it
        ids = json.loads(Path(args.photo_ids).read_text(encoding="utf-8"))
        for row in document["roster_refresh"]["players"]:
            if row.get("new") and row.get("gsis_id") in ids:
                row["fields"]["photo_id"] = ids[row["gsis_id"]]["photo_id"]
    if args.guardian_caps:
        set_guardian_caps(document, json.loads(Path(args.guardian_caps).read_text(encoding="utf-8")),
                          Path(args.body).read_bytes())
    if args.skins:
        correct_skins(document, json.loads(Path(args.skins).read_text(encoding="utf-8")), Path(args.body).read_bytes())
    meta, rows = contracts.load_contracts(Path(args.contracts))
    economy = json.loads((ROOT / "data" / "nfl2k5_franchise_economy.json").read_text(encoding="utf-8"))
    document, _result = contracts.apply(document, 128, meta, rows, economy)
    Path(args.out).write_text(contracts.dumps(document), encoding="utf-8")
    if args.summary:
        Path(args.summary).write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary["numbers_moved_off_a_clash"]))


def official(args):
    with open(args.roster, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    pages = {p.stem: club_page(p.read_text(encoding="utf-8")) for p in sorted(Path(args.pages).glob("*.html"))}
    if len(pages) != 32 or not all(pages.values()):
        raise SystemExit(f"need 32 non-empty club pages, have {sum(bool(v) for v in pages.values())}")
    changes, unmatched = official_rows(rows, pages, {(c, n): s for c, n, s in args.pin})
    with open(args.out, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    if args.report:
        Path(args.report).write_text(json.dumps({"changes": changes, "unmatched": unmatched}, indent=1) + "\n",
                                     encoding="utf-8")
    print(f"{len(changes)} rows changed, {len(unmatched)} page rows without one nflverse row")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    a = sub.add_parser("official")
    for name in ("roster", "pages", "out"):
        a.add_argument(name)
    a.add_argument("--pin", nargs=3, action="append", default=[], metavar=("CLUB", "NAME", "STATUS"))
    a.add_argument("--report")
    a.set_defaults(run=official)
    b = sub.add_parser("apply")
    for name in ("base", "roster", "charts", "injuries", "body", "contracts", "out"):
        b.add_argument(name)
    b.add_argument("--as-of", required=True)
    b.add_argument("--order", nargs=2, action="append", default=[], metavar=("CLUB", "NAMES"))
    b.add_argument("--injuries-now", help="today's reviewed injury table (b81_injuries_<date>.json)")
    b.add_argument("--photo-ids", help="{gsis id: {photo_id}} for new records with no portrait")
    b.add_argument("--release-reserve", nargs=2, action="append", default=[], metavar=("CLUB", "NAME"))
    b.add_argument("--skins", help="reviewed skin tone corrections")
    b.add_argument("--guardian-caps", help="players who wear a Guardian Cap in 2026 game frames")
    b.add_argument("--snaps", help="{gsis id: [snaps of the season, overall]}: who goes first where a club is full; a man not listed stays")
    b.add_argument("--regulars", help="[gsis id]: who starts when healthy; marked where he is on injured reserve")
    b.add_argument("--summary")
    b.set_defaults(run=apply)
    args = ap.parse_args(argv)
    args.run(args)


if __name__ == "__main__":
    main()
