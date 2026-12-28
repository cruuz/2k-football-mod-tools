#!/usr/bin/env python3
"""Handoffs the back never got: quarterback and back meet 2.5 yards beside the quarterback, not 4.2 or 5.8 (b81-playbooks).

On the outside runs quarterback and back were told to meet 5.8 yards to the side.  When the back stands on that side already, or has
to run around the quarterback, the two often miss each other: the quarterback runs on with the ball and is tackled
behind the line.  In 108 full games that was 30 of 56 Pin Pull Sweeps and 30 of 162 Stretch Weaks of one club, and 29 of 327
Counters of another.  Every kind of handoff of the 32 books was then called in the game's own engine: 27 of 170 far handoffs were
missed, 3 of 75 near ones.

* every plain handoff (giver's kind 0) with a far point: the outside runs, Power G and Power;
* the outside runs that still came late get the point 0.8 yards out (``closest``): out of the shotgun with the back on the play side
  (2.0 seconds after the snap, 22 of 331 missed; at 0.8 yards 1.6 seconds, 3 of 91, the same yards), and Pin Pull Sweep from
  under centre (12 of 118 missed; at 0.8 yards 1 of 35).  Everywhere else 2.5 yards gained more;
* a counter (kind 5) out of the shotgun when the back stands on the side he runs to;

Only the meeting point (the last operand of the back's Take Handoff) changes; blocks, path, names and menus stay.  The game's
own table reads a run by that point as an inside run; ``nfl2k5_vip.outside_aim`` keeps an outside run an outside run for the
call lists.

Two kinds cannot be cured that way and leave the book: a receiver sweep whose runner lines up on the play side (``DROP``, 7 of 9
missed), and the toss of the two sneak formations, where the back stands a yard to the other side (``REPLACE``, 17 of 42 missed in
full games).

    python3 pb/v2/handoff_point.py --check     # 0 when no far handoff of these kinds is left
    python3 pb/v2/handoff_point.py --apply     # rewrite data/playbooks in place, then refresh the manifests
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from mod_editor.core import nfl2k5_playbook_pack as packs  # noqa: E402
from pb.v2 import run_order  # noqa: E402
from pb.v2.toss_side import books, is_shipped_folder  # noqa: E402

YD = 91.44
HANDOFF, COUNTER = 0, 5
#: far hole -> near hole on the same side (nfl2k5_play_codec.HANDOFF_HOLE_CM: 5.8, 4.2 and 2.5 yards)
NEAR = {1: 3, 2: 3, 7: 6, 8: 6}
#: the outside runs (the back's path goes around the end)
AROUND = frozenset({"Outside Zone", "HB Stretch", "HB Sweep", "Lead Stretch", "Pin Pull Sweep"})
#: (club, formation, play that leaves it, run of the book that takes the place)
DROP = (("CAR", "Singleback Ace", "WB Sweep Wk", "HB Counter"),)
#: (club, formation, toss): (club, the same formation's run that takes the record)
REPLACE = {("NYG", "Full House Sneak", "Zone Toss"): ("GB", "Outside Zone Wk"),
           ("NO", "Full House Sneak", "Zone Toss"): ("GB", "Outside Zone Wk"),
           ("GB", "Goal Line Sneak", "Zone Toss Wk"): ("NO", "RB Off Tackle"),
           ("NE", "Goal Line Sneak", "RB Toss Wk"): ("NO", "Outside Zone Wk")}


def take_node(play: dict):
    """(giver's kind, carrier, the Take Handoff node) of a handoff by the quarterback, else None."""
    give = next((n[1] for n in play["assignments"][0] if n[0] == 0x13), None)
    if give is None:
        return None
    node = next((n for n in play["assignments"][int(give[0])] if n[0] == 0x16), None)
    return None if node is None else (int(give[1]), int(give[0]), node)


def far(play: dict, forms: list):
    """The Take Handoff node that must move, else None.  ``forms``: the formations that carry the play."""
    hit = take_node(play)
    if hit is None or not forms or int(hit[2][1][2]) not in NEAR:
        return None
    kind, carrier, node = hit
    side = 1 if int(node[1][2]) <= 4 else -1

    def stand(form):
        """(shotgun or pistol?, yards of the back beside the quarterback, play side positive)"""
        (qx, qz), (x, _z) = form["slot_positions"][0], form["slot_positions"][carrier]
        return qz < -3 * YD, side * (x - qx) / YD
    spots = [stand(f) for f in forms]
    return node if kind == HANDOFF or (kind == COUNTER and all(gun and dx > 1.2 for gun, dx in spots)) else None


def closest(play: dict, forms: list):
    """The Take Handoff node of an outside run that needs the point 0.8 yards out and has another one, else None."""
    hit = take_node(play)
    path = hit and next((n[1] for n in play["assignments"][hit[1]] if n[0] == 0x15), None)
    if not path or hit[0] != HANDOFF or play.get("concept") not in AROUND or int(hit[2][1][2]) in (4, 5) or not forms:
        return None
    side = 1 if int(hit[2][1][2]) <= 4 else -1
    gun_own = under = 0
    for form in forms:
        (qx, qz), (x, _z) = form["slot_positions"][0], form["slot_positions"][hit[1]]
        gun_own += qz < -3 * YD and side * (x - qx) / YD > 1.2
        under += qz >= -3 * YD
    return hit[2] if 2 * gun_own >= len(forms) or (play["concept"] == "Pin Pull Sweep" and under) else None


def fix_doc(doc: dict) -> list:
    """Move the meeting points of a pack document in place.  Returns the ids of the plays changed."""
    forms, changed = {f["id"]: f for f in doc["formations"]}, []
    for play in doc["plays"]:
        hosts, before = [forms[f] for f, menu in doc["menus"].items() if play["id"] in menu], json.dumps(play["assignments"])
        node = far(play, hosts)
        if node is not None:
            node[1][2] = NEAR[int(node[1][2])]
        node = closest(play, hosts)
        if node is not None:
            node[1][2] = 4 if int(node[1][2]) <= 4 else 5
        if json.dumps(play["assignments"]) != before:
            changed.append(play["id"])
    return changed


def drop(doc: dict, cat: dict | None) -> list:
    """Take the runs of ``DROP`` off their formation, in the book and in the team catalog."""
    done = []
    for club, formation, old, concept in DROP:
        if doc["book"]["team"] != club:
            continue
        names = {p["id"]: p["custom_name"] for p in doc["plays"]}
        form = next(f for f in doc["formations"] if f["custom_name"] == formation)
        menu = doc["menus"][form["id"]]
        gone = next((p for p in menu if names[p] == old), None)
        if gone is None:
            continue
        # the same quarterback, line and back: a run that an under centre formation with the back behind him carries
        new = next(p for p in doc["plays"] if p["concept"] == concept and p["id"] not in menu
                   and any(p["id"] in doc["menus"][f["id"]] and f["custom_name"] == "Singleback Doubles" for f in doc["formations"]))
        menu[menu.index(gone)] = new["id"]
        if cat is not None:
            row = next(r for r in cat["formations"] if r["formation"] == formation)
            row["menu"] = [new["custom_name"] if entry == old else entry for entry in row["menu"]]
            for r in cat["plays"]:
                if r["play"] == gone:
                    r["formations"] = [f for f in r["formations"] if f != formation]
                elif r["play"] == new["id"]:
                    r["formations"] = [*r["formations"], formation]
        done.append((formation, old, new["custom_name"]))
    return done


def in_menu(doc: dict, formation: str, name: str):
    form = next(f for f in doc["formations"] if f["custom_name"] == formation)
    return form, next((p for p in doc["plays"] if p["custom_name"] == name and p["id"] in doc["menus"][form["id"]]), None)


def replace(doc: dict, cat: dict | None, read) -> list:
    """Put the donor's design into the toss's record (same place in the book and the menu).  ``read``: (pack, catalog) of a club."""
    done = []
    for (club, formation, old), (giver, new) in REPLACE.items():
        if doc["book"]["team"] != club:
            continue
        form, play = in_menu(doc, formation, old)
        if play is None:
            continue
        theirs, their_cat = read(giver)
        their_form, source = in_menu(theirs, formation, new)
        if (their_form["slot_positions"], their_form["position_codes"]) != (form["slot_positions"], form["position_codes"]):
            raise SystemExit(f"{club} and {giver}: {formation} is not the same formation")
        if [m for m in doc["menus"].values() if play["id"] in m] != [doc["menus"][form["id"]]]:
            raise SystemExit(f"{club}: {old} is used outside {formation}")
        for key in ("custom_name", "concept", "play_type", "assignments"):
            play[key] = source[key]
        play["play_flags"] = int(source["play_flags"]) & ~run_order.WEAK_FLAG        # a toss has a flag of its own
        if cat is not None:
            row = next(r for r in their_cat["plays"] if r["play"] == source["id"])
            next(r for r in cat["plays"] if r["play"] == play["id"]).update(
                {key: row[key] for key in ("name", "concept", "family", "header", "play_type", "lane")})
            menu = next(r for r in cat["formations"] if r["formation"] == formation)["menu"]
            menu[:] = [new if entry == old else entry for entry in menu]
        done.append((formation, old, new))
    return done


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packs", type=Path, default=ROOT / "data/playbooks")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if not books(a.packs):
        print(f"handoff_point: no softdrink_*_modern.2k5book packs in {a.packs}", file=sys.stderr)
        return 2
    total, touched, shipped = Counter(), set(), is_shipped_folder(a.packs)
    packed = {json.loads(p.read_text(encoding="utf-8"))["book"]["team"]: p for p in books(a.packs)}

    def read(club):
        doc = json.loads(packed[club].read_text(encoding="utf-8"))
        fix_doc(doc)
        return doc, json.loads((ROOT / "pb/v2/catalogs" / f"{club}.json").read_text(encoding="utf-8"))

    for path in packed.values():
        doc = json.loads(path.read_text(encoding="utf-8"))
        team = doc["book"]["team"]
        catp = ROOT / "pb/v2/catalogs" / f"{team}.json"
        cat = json.loads(catp.read_text(encoding="utf-8")) if shipped and catp.is_file() else None
        changed, dropped = fix_doc(doc), drop(doc, cat) + replace(doc, cat, read)
        if dropped:
            run_order.fix_doc(doc)
        total["plays"] += len(changed)
        total["dropped"] += len(dropped)
        if a.apply and (changed or dropped):
            packs.save_pack(packs.pack_from_json(doc), path)
            touched.add(team)
            if dropped and cat is not None:
                print(team, dropped)
                catp.write_text(json.dumps(cat, indent=1) + "\n", encoding="utf-8", newline="\n")
    if touched and shipped:
        from pb.v2 import tush_push_spacing as tp
        tp.refresh_manifests(touched)
    print("handoff_point", dict(total))
    return 1 if a.check and (total["plays"] or total["dropped"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
