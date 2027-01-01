"""64 MB roster: a starter or an 85+ man the capacity fit left out takes the record of an unsigned (cut) player.

The fit (nfl2k5_roster_retail_fit) has room for only a few created players, so it can leave a starter off his club.
Usage: DOC128 BODY128 DOC64 BODY64 OUT64 --xbe XBE [--report FILE]
DOC128/BODY128 are the full roster, DOC64/BODY64 the fitted one; OUT64 is the fitted document with the swaps.
"""
import argparse, copy, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "ratings_v2"))
import ovr  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402
from mod_editor.core import nfl2k5_roster_refresh as writer  # noqa: E402

STARRED = 85
ACTIVE = 53
FEWEST = 42   # healthy men the refresh asks of a list; past 53 with the injured it releases by its own order
FIRST_LINE = {0: 2, 3: 3, 4: 3, 11: 2, 13: 2, 14: 2, 15: 2, 16: 2}   # healthy men who must be there; QB: the next man too


LEAST = {0: 2, 3: 5, 4: 4, 5: 2, 6: 2, 7: 2, 9: 2, 11: 3, 12: 1, 13: 3, 14: 3, 15: 3, 16: 3}   # never fewer at a position

# names people look for on their club: they take the place of an unknown deep backup, whatever their rating
WELL_KNOWN = frozenset((
    "Alvin Kamara", "Austin Ekeler", "Chris Godwin", "James Conner", "Christian Kirk", "Tank Dell", "Ikem Ekwonu",
    "Jeremiah Owusu-Koramoah", "Coby Bryant", "Nate Hobbs",
    "Isiah Pacheco"))   # hotfix 81.1: named on 12/28 as a proven veteran who belongs on his club (the 12/31 fit left him out of the LITE)


def first_line(plan):
    """Record numbers of each club's healthy first men per position in the full roster (the quarterback's next man too)."""
    rows, out = {r["index"]: r for r in plan["players"]}, set()
    for team in plan["teams"]:
        chains = {}
        for i in team["active"]:
            if i in rows and not rows[i].get("injury_now"):
                chains.setdefault(rows[i]["fields"].get("position"), []).append(i)
        for position, members in chains.items():
            members.sort(key=lambda i: (rows[i]["fields"].get("depth_rank", 7), rows[i]["fields"].get("depth_side", 7), i))
            out.update(members[:FIRST_LINE.get(position, 1)])
    return out


def load(path):
    return rr.RosterDocument(Path(path).read_bytes(), scheme="one_pool", reference_year=2026, modern_ir=True)


def born(p):
    return (p.first, p.last, p.record.birth_year, p.record.values["birth_month"], p.record.values["birth_day"])


def clubs(doc):
    return {born(q): doc.teams[t].abbreviation for t in range(32) for q in doc.team_players(t)}


def missing(doc128, body128, body64, emulator):
    """[(game overall, player in the full roster)] for starters and 85+ men who are not on their club at 64 MB."""
    rows = {r["index"]: r for r in doc128["roster_refresh"]["players"]}
    full, small = clubs(body128), clubs(body64)
    first = first_line(doc128["roster_refresh"])
    out = []
    for p in body128.by_pool("primary"):
        key = born(p)
        if key not in full or small.get(key) == full[key]:
            continue
        row = rows.get(p.index, {})
        starter = str((row.get("depth_source") or {}).get("pos_rank")) == "1" or \
            (row.get("fields") or {}).get("depth_rank") == 0
        overall = emulator.display(p.record.encode())
        if starter or overall >= STARRED or p.index in first or \
                f"{p.first} {p.last}" in WELL_KNOWN:
            out.append((overall, p))
    return sorted(out, key=lambda x: (-x[0], x[1].index))


def swap(doc128, doc64, body64, lost, emulator, overall):
    """(new 64 MB document, [(starter, victim)]): the cheapest unsigned cut players give up their records.

    The document's "edits" stay as they are: they build the base the refresh starts from, and the new row then
    writes the whole record."""
    out = copy.deepcopy(doc64)
    plan, full = out["roster_refresh"], doc128["roster_refresh"]
    rows = {r["index"]: r for r in full["players"]}
    teams = {t["team"]: t for t in plan["teams"]}
    signed = {i for t in plan["teams"] for i in (*t["active"], *t["reserves"], *t["specialists"].values())}
    held = {(p.pool, p.index): p for p in body64.players}
    free = [r for r in plan["players"] if r.get("status") == "CUT" and not r.get("new") and not r.get("injury_now")
            and r["index"] not in signed and r["index"] in set(plan["free_agents"])
            # a record that carries career stats cannot be handed on (the stats table allows no orphan)
            and not held["primary", r["index"]].record.values["history_pointer"]]
    free.sort(key=lambda r: (emulator.display(held["primary", r["index"]].record.encode()), r["index"]))
    assert len(free) >= len(lost), f"{len(lost)} men to place, {len(free)} cut records"
    swaps, placed = [], []
    # a man who has his record here and only fell to the limit of 53: his club gives up somebody else (see reseat)
    here = {r.get("gsis_id") for r in plan["players"] if r.get("gsis_id")}
    crowded = {rows[p.index]["team"] for _o, p in lost if rows[p.index].get("gsis_id") in here}
    lost = [x for x in lost if rows[x[1].index].get("gsis_id") not in here]
    for (_overall, player), victim in zip(lost, free):
        row = copy.deepcopy(rows[player.index])
        old, new = row["index"], victim["index"]
        row["index"], row["new"] = new, True
        row["takes"] = [victim["first"], victim["last"]]
        plan["players"][plan["players"].index(victim)] = row
        plan["free_agents"] = [i for i in plan["free_agents"] if i != new]
        plan["identity_guards"] = [g for g in plan["identity_guards"] if g[0] != new]
        plan["contract_initializations"] = [c for c in plan["contract_initializations"] if c["index"] != new]
        # an injured man is on no list: the refresh places him on his row's club
        source = next(t for t in full["teams"] if t["team"] == row["team"])
        team = teams[row["team"]]
        for key in ("active", "reserves"):
            if old in source[key]:
                team[key].append(new)
        for role, holder in source["specialists"].items():
            if holder == old:
                team["specialists"][role] = new
        for extra in full.get("contract_initializations", []):
            if extra["index"] == old:
                plan["contract_initializations"].append(dict(extra, index=new))
        swaps.append((row, victim))
        placed.append((row, victim, old))
    for name in sorted({row["team"] for row, _ in swaps} | crowded):
        reseat(teams[name], plan, rows, {row["index"]: old for row, _, old in placed}, first_line(full), overall)
    return out, swaps


def reseat(team, plan, full_rows, placed, first, overall):
    """Keep the club at 53 (the lowest rated man outside the first line goes, never one of 85 or more, and no position
    loses its last man) and number its depth charts again in the full roster's order."""
    here = {r["index"]: r for r in plan["players"]}
    # the fit gives some men another record, so a man is found by his id, not by his place
    known = {r["gsis_id"]: r for r in full_rows.values() if r.get("gsis_id")}
    full = {i: known.get(here[i].get("gsis_id")) or full_rows.get(placed.get(i, i)) for i in team["active"]}
    full = {i: r for i, r in full.items() if r}

    def depth(i):
        f = full[i]["fields"]
        return (f.get("depth_rank", 7), f.get("depth_side", 7), i)

    kept = set(team["specialists"].values()) | {i for i in team["active"]
                                                if f"{here[i]['first']} {here[i]['last']}" in WELL_KNOWN}
    back = [i for i, r in here.items() if r.get("team") == team["team"] and r.get("status") in writer.INJURED_STATUSES
            and i not in team["active"]]   # they rejoin the 53, healthy
    while len(team["active"]) > max(FEWEST, ACTIVE - len(back)):
        at = [here[i]["fields"].get("position") for i in [*team["active"], *back]]
        spare = [i for i in team["active"] if i not in kept and i not in placed and i in full
                 and full[i]["index"] not in first
                 and depth(i)[0] > 0 and overall[full[i]["index"]] < STARRED
                 and at.count(here[i]["fields"].get("position")) > LEAST.get(here[i]["fields"].get("position"), 1)]
        out = min(spare, key=lambda i: (overall[full[i]["index"]], i))
        team["active"].remove(out)
        plan["free_agents"].append(out)
        for key in ("contract_initializations", "contract_corrections"):   # only a club's man has a contract
            if key in plan:
                plan[key] = [c for c in plan[key] if c["index"] != out]
    # twelve or more on injured reserve do not fit beside 42 healthy men: the lowest rated of them becomes a free agent,
    # else the refresh would release a healthy man who plays
    while len(team["active"]) + len(back) > ACTIVE and back:
        out = min([i for i in back if f"{here[i]['first']} {here[i]['last']}" not in WELL_KNOWN] or back, key=lambda i: (overall.get((known.get(here[i].get("gsis_id")) or {}).get("index"), 0), i))
        back.remove(out)
        here[out]["status"] = "CUT"
        plan["free_agents"].append(out)
        for key in ("contract_initializations", "contract_corrections"):
            if key in plan:
                plan[key] = [c for c in plan[key] if c["index"] != out]
    chains = {}
    for i in team["active"]:
        if i in full:
            chains.setdefault(here[i]["fields"].get("position"), []).append(i)
    for members in chains.values():
        for order, i in enumerate(sorted(members, key=depth)):
            here[i]["fields"]["depth_rank"], here[i]["fields"]["depth_side"] = writer.native_depth_pair(order)


def week_order(doc64, doc128):
    """The 64 MB edition marks nobody hurt (modern injured reserve is off there), so a man who is out this week would
    play: he goes behind the healthy men of his position, everyone else keeps his order. Returns the names moved."""
    hurt = {r.get("gsis_id") for r in doc128["roster_refresh"]["players"] if r.get("injury_now") and r.get("gsis_id")}
    plan, moved = doc64["roster_refresh"], []
    rows = {r["index"]: r for r in plan["players"]}
    for team in plan["teams"]:
        chains = {}
        for i in team["active"]:
            if i in rows and "depth_rank" in rows[i]["fields"]:
                chains.setdefault(rows[i]["fields"].get("position"), []).append(rows[i])
        for members in chains.values():
            members.sort(key=lambda r: (r["fields"]["depth_rank"], r["fields"].get("depth_side", 0), r["index"]))
            order = [r for r in members if r.get("gsis_id") not in hurt] + [r for r in members if r.get("gsis_id") in hurt]
            for place, row in enumerate(order):
                row["fields"]["depth_rank"], row["fields"]["depth_side"] = writer.native_depth_pair(place)
            if order[0] is not members[0]:
                moved.append(f"{team['team']} {members[0]['first']} {members[0]['last']} behind {order[0]['first']} {order[0]['last']}")
    return moved


def main():
    ap = argparse.ArgumentParser()
    for name in ("doc128", "body128", "doc64", "body64", "out64"):
        ap.add_argument(name)
    ap.add_argument("--xbe", required=True)
    ap.add_argument("--report")
    a = ap.parse_args()
    doc128, doc64 = (json.loads(Path(p).read_text()) for p in (a.doc128, a.doc64))
    body64 = load(a.body64)
    emulator = ovr.OvrEmu(a.xbe)
    body128 = load(a.body128)
    lost = missing(doc128, body128, body64, emulator)
    overall = {p.index: emulator.display(p.record.encode()) for p in body128.by_pool("primary")}
    out, swaps = swap(doc128, doc64, body64, lost, emulator, overall)
    moved = week_order(out, doc128)
    Path(a.out64).write_text(json.dumps(out, indent=1) + "\n")
    lines = [f"{r['first']} {r['last']} ({r['team']}) takes the record of {v['first']} {v['last']} (cut, unsigned)"
             for r, v in swaps]
    if a.report:
        Path(a.report).write_text("\n".join(lines) + "\n")
    print(f"{len(swaps)} starters or {STARRED}+ men given a record")
    print("\n".join(lines))
    print(f"{len(moved)} first men who are out this week stand behind their stand-ins: " + "; ".join(moved))


if __name__ == "__main__":
    main()
