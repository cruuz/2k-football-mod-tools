#!/usr/bin/env python3
"""Counters out of the shotgun and the pistol are a plain handoff across, on the shipped offense packs (b81-playbooks).

A counter from the shotgun carried a back who stood on the left across, and then the handoff turned him round the other way.
Counters are good runs, so they are now closer to the way the original game made them.

The original's counters are nearly all from under centre: the back has the ball 1.0 seconds after the snap.  The game has only two
counter movements for a passer who stands back, and both are long: 1.5 and 1.9 seconds from the shotgun, 1.4 from the pistol.
With the back on the side he runs to, and to one side from the pistol, the movement even carries him the wrong way first.

* Every counter that a shotgun or pistol formation calls is given as a plain handoff 2.5 yards out (giver's kind 0): 1.1 seconds.
  Line, pullers, receivers, the back's path, the name and the place in the menu stay.
* A shotgun counter to the back's own side goes across instead, as in the original (all eight of its own), where no formation that
  carries it has that run already (all but one, Cleveland's Counter GT); its name follows the side ("Wk").
* Counters under centre stay as they are.  A record that both kinds of formation use is split: the plain one takes the record of a run
  the book holds twice, letter for letter, and the formations of that twin list the other copy.  Where a book has no such twin, the
  shotgun or pistol formation lists another run of the book, drawn exactly as the generator draws it there (``instead``): one with a
  side before one up the middle, and first the side the menu lacks.  A plain handoff in place of the counter under centre lost yards
  (72 moments played twice: 5.7 yards before, 3.1 after).  Where no other run fits (Cleveland's Counter GT), or a pistol formation
  would keep only runs up the middle (Tennessee's), the formations under centre take one.

Run it after run_swap.py and handoff_point.py, which bring counters in, and before audible_plays.py.

    python3 pb/v2/gun_counters.py --check     # 0 when no shotgun or pistol formation has the long counter
    python3 pb/v2/gun_counters.py --apply     # rewrite data/playbooks and the catalogs in place, then refresh the manifests
"""
from __future__ import annotations

import argparse
import copy
import itertools
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from mod_editor.core import nfl2k5_offense_concepts as oc  # noqa: E402
from mod_editor.core import nfl2k5_offense_modern as om  # noqa: E402
from mod_editor.core import nfl2k5_playbook_pack as packs  # noqa: E402
from pb.v2 import run_order  # noqa: E402
from pb.v2.gun_run_side import context, design, lane  # noqa: E402
from pb.v2.outside_runs import run_side  # noqa: E402
from pb.v2.toss_side import _norm, books, is_shipped_folder, new_name  # noqa: E402

YD = 91.44
PLAIN, COUNTER = 0, 5                                 # the giver's handoff kinds
NEAR = 3                                              # the meeting point 2.5 yards out, on the +x side; 9 - NEAR on the other
SWAPPED = ("custom_name", "concept", "play_type", "play_flags", "donor", "assignments")


def back_deep(form: dict) -> bool:
    """The passer stands in the shotgun or pistol."""
    return form["slot_positions"][0][1] < -3 * YD


def is_counter(play: dict) -> bool:
    return any(n[0] == 0x13 and int(n[1][1]) == COUNTER for n in play["assignments"][0])


def hosts(doc: dict, pid: str) -> list:
    return [f for f in doc["formations"] if pid in doc["menus"].get(f["id"], [])]


def long_counters(doc: dict) -> list:
    return [p for p in doc["plays"] if is_counter(p) and any(back_deep(f) for f in hosts(doc, p["id"]))]


def make_plain(play: dict) -> None:
    """The passer hands off 2.5 yards out, without the counter's movement."""
    carrier, side = run_side(play)
    next(n for n in play["assignments"][0] if n[0] == 0x13)[1][1] = PLAIN
    take = next(n for n in play["assignments"][carrier] if n[0] == 0x16)
    take[1][1:3] = [0.0, NEAR if side > 0 else 9 - NEAR]


def twin(doc: dict, keep: set):
    """(record to free, its copy) of a run the book holds twice with one name, no menu holding both; the fewest links move.
    Never a screen: their records are pinned (nfl2k5_screen_authored_pins)."""
    rows = [(p, {f["id"] for f in hosts(doc, p["id"])}) for p in doc["plays"]
            if p["id"] not in keep and p["play_type"] in ("run", "keeper")]
    best = None
    for (a, ha), (b, hb) in itertools.combinations([r for r in rows if r[1]], 2):
        if (a["custom_name"], a["concept"], a["play_flags"]) != (b["custom_name"], b["concept"], b["play_flags"]) or ha & hb:
            continue
        if [_norm(c) for c in a["assignments"]] != [_norm(c) for c in b["assignments"]]:
            continue
        free, copy_ = (a, b) if len(ha) < len(hb) else (b, a)
        rank = (min(len(ha), len(hb)), int(free["id"][1:]))
        if best is None or rank < best[0]:
            best = (rank, free, copy_)
    return None if best is None else best[1:]


def relink(doc: dict, old: str, new: str, forms: list) -> None:
    ids = {f["id"] for f in forms}
    for fid in ids:
        doc["menus"][fid] = [new if p == old else p for p in doc["menus"][fid]]
    for pair in doc.get("no_huddle") or ():
        if isinstance(pair, list) and pair[0] in ids and pair[1] == old:
            pair[1] = new


def split(doc: dict) -> list:
    """Give the shotgun and pistol formations a record of their own.  Returns (free record, copy, formations, counter)."""
    done, wanted = [], long_counters(doc)
    keep = {p["id"] for p in wanted}
    for play in wanted:
        deep = [f for f in hosts(doc, play["id"]) if back_deep(f)]
        if len(deep) == len(hosts(doc, play["id"])):
            continue
        same = [p for p in doc["plays"] if p["id"] != play["id"] and p["custom_name"] == play["custom_name"]
                and [_norm(c) for c in p["assignments"]] == [_norm(c) for c in play["assignments"]]
                and not {f["id"] for f in hosts(doc, p["id"])} & {f["id"] for f in hosts(doc, play["id"])}]
        if same and not any(back_deep(f) for f in hosts(doc, same[0]["id"])):          # its own twin takes the places under centre
            relink(doc, play["id"], same[0]["id"], [f for f in hosts(doc, play["id"]) if not back_deep(f)])
            done.append(dict(play=play["id"], copy=same[0]["id"]))
            continue
        hit = twin(doc, keep)
        if hit is None:
            continue
        free, other = hit
        relink(doc, free["id"], other["id"], hosts(doc, free["id"]))
        for key in SWAPPED:
            free[key] = copy.deepcopy(play[key])
        relink(doc, play["id"], free["id"], deep)
        keep.add(free["id"])
        done.append(dict(play=play["id"], record=free["id"], copy=other["id"], twin=other["custom_name"]))
    return done


def own_side(doc: dict, play: dict) -> list:
    """The shotgun formations whose back stands on the side the play runs to."""
    carrier, side = run_side(play)
    return [f for f in hosts(doc, play["id"])
            if back_deep(f) and side * (f["slot_positions"][carrier][0] - f["slot_positions"][0][0]) > 1.2 * YD]


def across(doc: dict, play: dict):
    """The same counter to the other side, when a shotgun back would run to his own; None when a menu has that run already."""
    forms, (carrier, side) = hosts(doc, play["id"]), run_side(play)
    if len(own_side(doc, play)) < len(forms):
        return None
    plays = {p["id"]: p for p in doc["plays"]}
    name = new_name(play["custom_name"])
    for form in forms:
        for pid in doc["menus"][form["id"]]:
            if pid != play["id"] and (plays[pid]["custom_name"] == name
                                      or plays[pid]["concept"] == play["concept"] and run_side(plays[pid])[1] == -side):
                return None
    try:
        made = [design(f, play["concept"], -side, carrier) for f in forms]
    except (oc.ConceptUnavailable, StopIteration):
        return None
    if len({json.dumps([_norm(m[s]) for s in (0, 1, 2, 3, 4, 5, carrier)]) for m in made}) != 1:
        return None
    return name, made[0]


def has_side(play: dict) -> bool:
    """The run meets the passer outside holes 4 and 5: the computer's call lists hold it once to each hand."""
    carrier, _side = run_side(play)
    return next((n[1][2] for n in play["assignments"][carrier] if n[0] == 0x16), 1) not in (4, 5)


def instead(doc: dict, play: dict, form: dict):
    """The run of the book that takes the counter's place in one menu, else None.  Never a run the menu has to that side; a run with
    a side before one up the middle, and first the side the menu has no other run to.
    Formations under centre may take the counter movement."""
    plays, menu = {p["id"]: p for p in doc["plays"]}, doc["menus"][form["id"]]
    (carrier, side), at = run_side(play), menu.index(play["id"])
    there = {(plays[p]["concept"], (run_side(plays[p]) or (0, 0))[1]) for p in menu if p != play["id"]}
    sides = {run_side(plays[p])[1] for p in menu if p != play["id"] and plays[p]["play_type"] == "run" and run_side(plays[p])
             and has_side(plays[p])}
    after = min((run_order.rank(plays[p]) for p in menu[at + 1:] if int(plays[p]["play_flags"]) & run_order.RUN), default=3)
    best = None
    for other in doc["plays"]:
        hit = run_side(other) if other["play_type"] == "run" else None
        if (hit is None or hit[0] != carrier or other["id"] in menu or is_counter(other) and back_deep(form) or not hosts(doc, other["id"])
                or other["concept"] not in om.RUN_SCHEMES
                or (other["concept"], hit[1]) in there or run_order.rank(other) > min(after, 1)):
            continue
        if "Counter" in other["concept"] and own_side(dict(doc, menus={form["id"]: [other["id"]]}), other):
            continue                                                # out of the shotgun the back would start the wrong way
        try:
            want = design(form, other["concept"], hit[1], carrier)
        except (oc.ConceptUnavailable, StopIteration):
            continue
        if any(_norm(want[s]) != _norm(other["assignments"][s]) for s in range(1, 11) if s != carrier):
            continue
        order = (not has_side(other), hit[1] in sides, run_order.rank(other),
                 "Counter" not in other["concept"], other["concept"] != "Power G", hit[1] != side, int(other["id"][1:]))
        if best is None or order < best[0]:
            best = (order, other)
    return None if best is None else best[1]


def middle_only(doc: dict, play: dict, form: dict) -> bool:
    """The formation would keep no run with a side if the counter left it."""
    plays, new = {p["id"]: p for p in doc["plays"]}, instead(doc, play, form)
    left = [plays[p] for p in doc["menus"][form["id"]] if plays[p]["play_type"] == "run" and not is_counter(plays[p])]
    return not any(run_side(p) and has_side(p) for p in left + ([new] if new else []))


def fix_doc(doc: dict) -> list:
    """Repair a pack document in place.  Returns one row per change."""
    log = [dict(row, split=True) for row in split(doc)]
    mixed = [p for p in long_counters(doc) if not all(back_deep(f) for f in hosts(doc, p["id"]))]
    mixed.sort(key=lambda p: not any(middle_only(doc, p, f) for f in hosts(doc, p["id"]) if back_deep(f)))     # those turn plain first
    for play in long_counters(doc):
        if play in mixed:
            continue
        was, forms = play["custom_name"], hosts(doc, play["id"])
        turned = across(doc, play)
        if turned is not None:
            play["custom_name"], play["assignments"] = turned
        make_plain(play)
        log.append(dict(play=play["id"], was=was, name=play["custom_name"], turned=turned is not None,
                        formations=[f["custom_name"] for f in forms],
                        own=[f["custom_name"] for f in own_side(doc, play)]))
    for play in mixed:
        forms = hosts(doc, play["id"])
        deep, under = [f for f in forms if back_deep(f)], [f for f in forms if not back_deep(f)]
        first = (under, deep) if any(middle_only(doc, play, f) for f in deep) else (deep, under)
        leave = next((side for side in first if all(instead(doc, play, f) for f in side)), None)
        if leave is None:
            raise SystemExit(f"{doc['book']['team']}: no run fits in place of {play['custom_name']}")
        if leave is under and first[0] is under:                    # a shotgun back would still start the wrong way
            leave = under + [f for f in own_side(doc, play) if instead(doc, play, f)]
        for form in leave:
            other = instead(doc, play, form)
            relink(doc, play["id"], other["id"], [form])
            log.append(dict(play=play["id"], was=play["custom_name"], instead=other["id"], name=other["custom_name"],
                            formations=[form["custom_name"]]))
        if leave is not deep:
            make_plain(play)
    return log                                                  # a counter keeps its rank: no menu needs a new order


def fix_catalog(doc: dict, cat: dict) -> None:
    """Bring the rows of the team catalog in line with the book: records that changed their run, places, menus."""
    by_name = {}
    for row in cat["plays"]:
        by_name.setdefault((row["name"], row["concept"]), row)
    by_concept = {row["concept"]: row for row in cat["plays"]}
    names = {p["id"]: p["custom_name"] for p in doc["plays"]}
    for row in cat["plays"]:
        play = next((p for p in doc["plays"] if p["id"] == row["play"]), None)
        if play is None or play["play_type"] != "run":
            continue
        forms = [f["custom_name"] for f in hosts(doc, play["id"])]
        if row["concept"] != play["concept"]:                       # the record took another run
            source = by_name.get((play["custom_name"], play["concept"])) or by_concept[play["concept"]]
            row.update({k: copy.deepcopy(source[k]) for k in ("family", "header", "play_type", "primary", "screen", "must", "routes", "deep")
                        if k in source})
        if set(row["formations"]) != set(forms):
            row["formations"] = forms
            if row["home"] not in forms and forms:
                row["home"] = forms[0]
                form = next(r for r in cat["formations"] if r["formation"] == forms[0])
                row["personnel"] = form["personnel"]
        row.update(name=play["custom_name"], concept=play["concept"], lane=lane(play))
    for form in doc["formations"]:
        row = next(r for r in cat["formations"] if r["formation"] == form["custom_name"])
        row["menu"] = [names[p] for p in doc["menus"][form["id"]]]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packs", type=Path, default=ROOT / "data/playbooks")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--log", type=Path, help="write every change as JSON")
    a = ap.parse_args(argv)
    if not books(a.packs):
        print(f"gun_counters: no softdrink_*_modern.2k5book packs in {a.packs}", file=sys.stderr)
        return 2
    total, touched, rows, shipped = Counter(), set(), {}, is_shipped_folder(a.packs)
    for path in books(a.packs):
        doc = json.loads(path.read_text(encoding="utf-8"))
        team = doc["book"]["team"]
        total["long counters"] += len(long_counters(doc))
        log = fix_doc(doc)
        if not log:
            continue
        rows[team] = log
        total["split"] += sum("split" in r for r in log)
        total["turned"] += sum(bool(r.get("turned")) for r in log)
        total["other run"] += sum("instead" in r for r in log)
        if a.apply:
            catp = ROOT / "pb/v2/catalogs" / f"{team}.json"
            if shipped and catp.is_file():
                cat = json.loads(catp.read_text(encoding="utf-8"))
                fix_catalog(doc, cat)
                catp.write_text(json.dumps(cat, indent=1) + "\n", encoding="utf-8", newline="\n")
            packs.save_pack(packs.pack_from_json(doc), path)
            touched.add(team)
    if a.log:
        a.log.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    if touched and shipped:
        from pb.v2 import tush_push_spacing as tp
        tp.refresh_manifests(touched)
    print("gun_counters", dict(total), "clubs", len(rows))
    return 1 if a.check and total["long counters"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
