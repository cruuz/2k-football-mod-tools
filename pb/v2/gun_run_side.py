#!/usr/bin/env python3
"""Shotgun inside handoffs and draws go to the back's own side, on the shipped offense packs (b81-playbooks).

Handoffs must go to the side the back runs to.  The generator gave an inside run to either side whatever
side the back stood on.  In the game a shotgun back who has to cross the quarterback for an inside hole slides sideways
and steps back before he runs.  Retail does not do it: 57 of its 63 shotgun inside handoffs and 115 of its 118 draws go
to the back's own side, ours only about half.  This tool turns every crossing play for the back's own side, receivers
and blocking included, as ``toss_side.py`` did for tosses:

* the play is rebuilt by the generator's own ``run_design`` in the formation it was authored in; its name follows the side
  (" Wk"), the team catalog keeps the name, the run lane and the formation menus;
* a play that is also used where it does not cross (under centre, behind a pistol quarterback, a back on the other side)
  keeps its original there, and the crossing formations take a run the book already has, to the right side;
* a formation that already has the same run to the same side gets another inside run it does not have yet.

The inside zone's back also ran at the wrong spot: his path aimed two yards away from the play side guard, as the cutback's
does.  Every Inside Zone and Inside Zone Split takes the dive's path behind that guard (``zone_paths``).  In the game engine
the two changes together took the shotgun inside zone from 2.1 to 3.1 yards and from 51% to 13% runs without a gain.

Counters, sweeps, stretches and tosses are not touched (counters and sweeps cross in retail too).

    python3 pb/v2/gun_run_side.py --check          # 0 when no shotgun inside run crosses
    python3 pb/v2/gun_run_side.py --apply          # rewrite data/playbooks in place, then refresh the manifests
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from mod_editor.core import nfl2k5_offense_concepts as oc  # noqa: E402
from mod_editor.core import nfl2k5_offense_modern as om  # noqa: E402
from mod_editor.core import nfl2k5_playbook_pack as packs  # noqa: E402
from pb.v2.toss_side import HOLE_LANES, _json_chains, _norm, books, is_shipped_folder, new_name  # noqa: E402

INSIDE_HOLES = range(3, 7)
HANDOFF, DRAW = 0, 4                                  # the giver's handoff kinds; 1 toss, 5 counter, 8 stretch
SPARES = ("HB Dive", "01 Trap", "Inside Trap", "Inside Zone")      # tried in this order for a formation that has the run already
#: Runs allowed to cross all the same, by concept.  None: the game has no clean movement for it.
EXCEPTIONS: frozenset = frozenset()
#: The plain counters of gun_counters.py, by club and name: they cross on purpose, as all eight shotgun counters of the original do.
PLAIN_COUNTERS = {
    "ARZ": ("Counter GT",), "ATL": ("Counter GT Wk",), "BAL": ("RB Counter",), "BUF": ("RB Counter",),
    "CHI": ("Counter GT", "RB Counter"), "CIN": ("Counter GT Wk",), "CLE": ("RB Counter",), "DAL": ("Counter Wk",),
    "DEN": ("Counter GT Wk", "RB Counter"), "DET": ("Counter GT", "Counter GT Wk", "RB Counter Wk"), "GB": ("RB Counter",),
    "IND": ("Counter GT",), "JAX": ("Counter GT Wk", "RB Counter Wk"), "KC": ("RB Counter Wk",), "MIA": ("RB Counter",),
    "NE": ("Counter GT Wk",), "NO": ("Counter GT", "RB Counter"), "NYG": ("RB Counter",), "OAK": ("Counter GT Wk", "RB Counter Wk"),
    "SF": ("RB Counter Wk",), "TB": ("Counter GT",)}


def context(form: dict) -> oc.FormationContext:
    return oc.FormationContext.build([(float(x), float(z)) for x, z in form["slot_positions"]], form["position_codes"])


def inside_run(ctx, chains):
    """(carrier, side of the hole, the carrier's own side) of a gun inside handoff or draw with an offset back, else None.
    Sides as in ``toss_own_side``: +1 toward +x; holes 0 to 4 lie there."""
    take = next(((s, n[1]) for s in range(11) for n in chains[s] if n[0] == 0x16), None)
    give = next((n[1] for n in chains[0] if n[0] == 0x13), None)
    if take is None or give is None or int(give[1]) not in (HANDOFF, DRAW) or int(take[1][2]) not in INSIDE_HOLES:
        return None
    path = next((n[1] for n in chains[take[0]] if n[0] == 0x15), None)
    if path is not None and int(path[0]) == 0 and abs(path[1]) >= 12 * 30.48:      # around the end, whatever the hole
        return None
    own = oc.toss_own_side(ctx, take[0])
    return None if own is None else (take[0], 1 if int(take[1][2]) <= 4 else -1, own)


def crossings(doc: dict) -> dict:
    """{play id: [formation ids where it crosses]}"""
    forms, plays, out = {f["id"]: f for f in doc["formations"]}, {p["id"]: p for p in doc["plays"]}, defaultdict(list)
    for fid, menu in doc["menus"].items():
        ctx = context(forms[fid])
        for pid in menu:
            hit = inside_run(ctx, plays[pid]["assignments"])
            if (hit and hit[1] != hit[2] and plays[pid].get("concept") not in EXCEPTIONS
                    and plays[pid]["custom_name"] not in PLAIN_COUNTERS.get(doc["book"]["team"], ())):
                out[pid].append(fid)
    return dict(out)


def design(form: dict, scheme: str, side: int, carrier: int) -> list:
    ctx = context(form)
    label = next(lab for lab in ("B", "B2") if ctx.slot(lab) == carrier)
    d = om.run_design(ctx, scheme, direction=side, carrier=label, codes=form["position_codes"])
    oc.fill_unassigned(ctx, d)
    return _json_chains(d.chains)


def side_name(scheme: str, carrier_prefix: str, ctx, side: int) -> str:
    base = om.rb_name(scheme if not carrier_prefix else carrier_prefix + scheme)
    return (base if side == ctx.run_strong else base + " Wk")[:40]


def zone_paths(doc: dict) -> int:
    """Give every inside zone the generator's path (behind the play side guard).  Returns the plays changed."""
    forms, n = {f["id"]: f for f in doc["formations"]}, 0
    for play in doc["plays"]:
        if not is_inside_zone(play):
            continue
        carrier = next(s for s, ch in enumerate(play["assignments"]) if any(x[0] == 0x16 for x in ch))
        side = 1 if int(next(x[1][2] for x in play["assignments"][carrier] if x[0] == 0x16)) <= 4 else -1
        for fid, menu in doc["menus"].items():
            if play["id"] in menu:
                ctx = context(forms[fid])
                label = next(lab for lab in ("B", "B2") if ctx.slot(lab) == carrier)
                want = _json_chains(om.run_design(ctx, "Inside Zone", direction=side, carrier=label, own_side_only=False,
                                                  codes=forms[fid]["position_codes"]).chains)[carrier][-1]
                if path_node(play) != want:
                    play["assignments"][carrier][-1] = want
                    n += 1
                break
    return n


def fix_doc(doc: dict, homes: dict) -> tuple[Counter, list]:
    """Turn every crossing play of one pack document in place.  Returns (stats, one row per change)."""
    stats, log = Counter(zone_paths=zone_paths(doc)), []
    forms = {f["id"]: f for f in doc["formations"]}
    by_name = {f["custom_name"]: f for f in doc["formations"]}
    plays = {p["id"]: p for p in doc["plays"]}
    where = defaultdict(list)
    for fid, menu in doc["menus"].items():
        for pid in menu:
            where[pid].append(fid)

    def runs(fid, skip):
        """(concept, side) of the inside runs a formation has besides ``skip``."""
        ctx, out = context(forms[fid]), set()
        for pid in doc["menus"][fid]:
            hit = pid != skip and inside_run(ctx, plays[pid]["assignments"])
            if hit:
                out.add((plays[pid]["concept"], hit[1]))
        return out

    borrow: list = []                                 # (play, formation) links that take another play of the book
    for pid, fids in crossings(doc).items():
        old = plays[pid]
        groups = defaultdict(list)                    # formations that can share one turned play
        for fid in fids:
            car, _side, own = inside_run(context(forms[fid]), old["assignments"])
            taken = runs(fid, pid)
            scheme = chains = None
            for s in (old["concept"], *SPARES):
                if (s, own) in taken or s not in om.RUN_SCHEMES:
                    continue
                try:
                    scheme, chains = s, design(forms[fid], s, own, car)
                    break
                except oc.ConceptUnavailable:
                    continue
            if chains is None:
                stats["no_run_left"] += 1
                continue
            if scheme != old["concept"]:
                stats["other_run"] += 1
            core = json.dumps([_norm(chains[s]) for s in (0, 1, 2, 3, 4, 5, car)])
            groups[scheme, own, car, core].append(fid)
        # the biggest group turns the play itself when no formation still needs the original; the others borrow
        order = sorted(groups.items(), key=lambda g: -len(g[1]))
        stay = [f for f in where[pid] if f not in fids]
        if order and not stay:
            (scheme, own, car, _core), members = order.pop(0)
            home = by_name.get(homes.get(pid))
            hid = home["id"] if home is not None and home["id"] in members else members[0]
            before, lane0 = old["custom_name"], lane(old)
            old["assignments"] = design(forms[hid], scheme, own, car)
            old["custom_name"] = (new_name(before) if scheme == old["concept"]
                                  else side_name(scheme, "FB " if before.startswith("FB ") else "", context(forms[hid]), own))
            old["concept"] = scheme
            log.append(dict(play=pid, was=before, name=old["custom_name"], lane=(lane0, lane(old)), concept=scheme,
                            formations=[forms[f]["custom_name"] for f in members]))
            stats["turned"] += 1
            stats["links"] += len(members)
        borrow += [(pid, fid) for _k, members in order for fid in members]
    # no book has a free play slot (all hold 270): these formations take a run the book already has, to the right side
    for pid, fid in borrow:
        menu, form = doc["menus"][fid], forms[fid]
        hit = inside_run(context(form), plays[pid]["assignments"])
        if hit is None or hit[1] == hit[2]:
            continue
        taken, best = runs(fid, pid), None
        for other in doc["plays"]:
            exact = fits(form, other, hit[0], hit[2])
            if other["id"] in menu or not (exact or fits(form, other, hit[0], hit[2], receivers=False)):
                continue
            rank = (not exact, (other["concept"], hit[2]) in taken, other["concept"] != plays[pid]["concept"], int(other["id"][1:]))
            if best is None or rank < best[0]:
                best = (rank, other)
        k = menu.index(pid)
        row = dict(play=pid, formations=[form["custom_name"]], was=plays[pid]["custom_name"])
        if best is not None:
            menu[k] = best[1]["id"]
            for pair in doc.get("no_huddle") or ():
                if list(pair) == [fid, pid]:
                    pair[1] = best[1]["id"]
            row.update(borrowed=best[1]["id"], name=best[1]["custom_name"])
            stats["borrowed"] += 1
        else:
            stats["left"] += 1
        log.append(row)
        stats["links"] += best is not None
    return stats, log


def is_inside_zone(play: dict) -> bool:
    return play["concept"] in ("Inside Zone", "Inside Zone Split")


def path_node(play: dict) -> list:
    """The carrier's path: the last node of the chain that takes the ball."""
    return next(ch[-1] for ch in play["assignments"] if any(n[0] == 0x16 for n in ch))


def lane(play: dict):
    for chain in play["assignments"]:
        take = next((n[1] for n in chain if n[0] == 0x16), None)
        if take is not None:
            path, hole = next((n[1] for n in chain if n[0] == 0x15), None), int(take[2])
            around_end = path is not None and int(path[0]) == 0 and abs(path[1]) >= 12 * 30.48
            return (4 if hole <= 4 else 0) if around_end and hole in INSIDE_HOLES else HOLE_LANES[hole]
    return None


def fits(form: dict, play: dict, carrier: int, side: int, receivers: bool = True) -> bool:
    """An existing inside run is right for a formation when the generator would draw the same quarterback, line and carrier
    there, and gives every other man the same kind of job (``receivers`` False: any job of his own)."""
    if play["concept"] not in om.RUN_SCHEMES:
        return False
    hit = inside_run(context(form), play["assignments"])
    if hit is None or hit != (carrier, side, side):
        return False
    try:
        want = design(form, play["concept"], side, carrier)
    except oc.ConceptUnavailable:
        return False
    have = play["assignments"]
    return (all(_norm(have[s]) == _norm(want[s]) for s in (0, 1, 2, 3, 4, 5, carrier))
            and all(bool(have[s]) if not receivers else [n[0] for n in have[s]] == [n[0] for n in want[s]] for s in range(11)))


def fix_catalog(cat: dict, log: list) -> None:
    """Names, concept, run lane and formation menus of the team catalog."""
    rows = {r["play"]: r for r in cat["plays"]}
    for e in log:
        if "borrowed" in e:
            rows[e["play"]]["formations"] = [f for f in rows[e["play"]]["formations"] if f not in e["formations"]]
            rows[e["borrowed"]]["formations"] = [*rows[e["borrowed"]]["formations"], *e["formations"]]
        elif "name" in e:
            rows[e["play"]].update(name=e["name"], concept=e["concept"], lane=e["lane"][1])
        for row in cat["formations"]:
            if "name" in e and row["formation"] in e["formations"]:
                row["menu"] = [e["name"] if m == e["was"] else m for m in row["menu"]]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packs", type=Path, default=ROOT / "data/playbooks")
    ap.add_argument("--catalogs", type=Path, default=ROOT / "pb/v2/catalogs")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--log", type=Path, help="write every change as JSON")
    a = ap.parse_args(argv)
    if not books(a.packs):
        print(f"gun_run_side: no softdrink_*_modern.2k5book packs in {a.packs}", file=sys.stderr)
        return 2
    total, changes, touched = Counter(), {}, set()
    team_of = {Path(r["pack"]).name: r["team"]
               for r in json.loads((ROOT / "pb/v2/manifest.json").read_text(encoding="utf-8"))["teams"]}
    for path in books(a.packs):
        doc = json.loads(path.read_text(encoding="utf-8"))
        team = team_of[path.name]
        total["crossing links"] += sum(map(len, crossings(doc).values()))
        catp = a.catalogs / f"{team}.json"
        cat = json.loads(catp.read_text(encoding="utf-8")) if catp.is_file() else None
        stats, log = fix_doc(doc, {r["play"]: r["home"] for r in cat["plays"]} if cat else {})
        total.update(stats)
        if not log and not stats["zone_paths"]:
            continue
        changes[team] = log
        if a.apply:
            packs.save_pack(packs.pack_from_json(doc), path)
            touched.add(team)
            if cat:
                fix_catalog(cat, log)
                catp.write_text(json.dumps(cat, indent=1) + "\n", encoding="utf-8", newline="\n")
    if a.log:
        a.log.write_text(json.dumps(changes, indent=1) + "\n", encoding="utf-8")
    if touched and is_shipped_folder(a.packs):
        from pb.v2 import tush_push_spacing as tp
        tp.refresh_manifests(touched)
    print(dict(total))
    return 1 if a.check and (total["crossing links"] or total["zone_paths"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
