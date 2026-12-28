#!/usr/bin/env python3
"""Three runs that do not hold what they promise leave the books, another run to the same side takes the record (b81-playbooks).

* **Lead Stretch without a lead blocker.**  26 of the 39 stood in sets without a fullback or wing back to lead, so nobody led; the line
  blocked as on Outside Zone.  They become Outside Zone with that play's jobs for tight ends and receivers
  (a counter where the formation has zone runs to both sides).  Formations that
  have a lead blocker keep Lead Stretch.
* **WB Sweep** (sweep by a wing man in motion through the backfield).  About one handoff in eight was missed, with every meeting point
  tried (12 of 76 as built, 12 of 74 and 9 of 80 nearer to the quarterback).  A run of ``INSTEAD`` takes the record.

* **Pin Pull Sweep out of the shotgun with the back on the play side.**  8 of 34 handoffs missed, 4 of 34 at the nearest point: the
  centre pulls, and the man he leaves is there before the ball changes hands.

No menu gets a run it has already to that side, nor a second one with the line of Outside Zone; if need be the run turns to the other side.  Record, menus and places stay.  Afterwards run handoff_point.py (the meeting point of the new runs).

    python3 pb/v2/run_swap.py --check     # 0 when neither is left
    python3 pb/v2/run_swap.py --apply     # rewrite data/playbooks and the catalogs in place, then refresh the manifests
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from mod_editor.core import nfl2k5_offense_concepts as oc  # noqa: E402
from mod_editor.core import nfl2k5_playbook_pack as packs  # noqa: E402
from pb.v2 import hurry_b778 as hurry, run_order  # noqa: E402
from pb.v2.gun_run_side import context, design, lane, side_name  # noqa: E402
from pb.v2.outside_runs import run_side  # noqa: E402
from pb.v2.toss_side import _norm, books, is_shipped_folder  # noqa: E402

YD = 91.44
LEAD = 4                                                        # Block Leg: lead through the hole
RUN_FLAGS = 0x820E                                              # every plain handoff of the books
#: Runs with the line of Outside Zone: two of them to one side of a menu look the same to a player
ZONE = frozenset({"Outside Zone", "HB Stretch", "HB Sweep"})
INSTEAD = ("Outside Zone", "Counter GT", "HB Counter", "Power G")


def leads(play: dict) -> bool:
    return any(n[0] == 0x11 and int(n[1][0]) == LEAD for chain in play["assignments"] for n in chain)


def late(play: dict, forms: list) -> bool:
    """A handoff out of the shotgun, in one of ``forms`` at least, to a back who stands on the side he runs to."""
    carrier, side = run_side(play)
    return any(f["slot_positions"][0][1] < -3 * YD and side * (f["slot_positions"][carrier][0] - f["slot_positions"][0][0]) > 1.2 * YD
               for f in forms)


def victims(doc: dict) -> list:
    out = []
    for play in doc["plays"]:
        hosts = [f for f in doc["formations"] if play["id"] in doc["menus"].get(f["id"], [])]
        if hosts and (play["concept"] == "WB Sweep" or play["concept"] == "Lead Stretch" and not leads(play)
                      or play["concept"] == "Pin Pull Sweep" and late(play, hosts)):
            out.append(play)
    return out


def fix_doc(doc: dict) -> list:
    """Swap the runs of a pack document in place.  Returns one row per play."""
    forms, plays, done = {f["id"]: f for f in doc["formations"]}, {p["id"]: p for p in doc["plays"]}, []
    for play in victims(doc):
        hosts = [f for f, menu in doc["menus"].items() if play["id"] in menu]
        _carrier, side = run_side(play)
        others = {(plays[p]["concept"], run_side(plays[p])[1]) for h in hosts for p in doc["menus"][h]
                  if p != play["id"] and run_side(plays[p])}
        count = Counter(s for h in hosts for p in doc["menus"][h] if p != play["id"] and plays[p]["concept"] in ZONE
                        for s in [run_side(plays[p])[1]])

        def free(scheme, to):
            return (scheme, to) not in others and (scheme != "Outside Zone" or not count[to])
        old = play["concept"]
        options = [(s, to) for to in (side, -side) for s in INSTEAD if free(s, to)]
        if old == "Lead Stretch":                               # the zone run, if need be to the other side, before any other run
            options.sort(key=lambda o: o[0] != "Outside Zone")
        for scheme, to in options:
            try:
                back = [context(forms[h]).slot("B") for h in hosts]
                made = [design(forms[h], scheme, to, b) for h, b in zip(hosts, back)]
            except (oc.ConceptUnavailable, StopIteration):
                continue
            if len(set(back)) == 1 and len({json.dumps([_norm(m[s]) for s in (0, 1, 2, 3, 4, 5, back[0])]) for m in made}) == 1:
                break
        else:
            raise SystemExit(f"{doc['book']['team']}: no run fits in place of {play['custom_name']}")
        name = side_name(scheme, "", context(forms[hosts[0]]), to)
        done.append(dict(play=play["id"], was=play["custom_name"], name=name, concept=scheme, turned=to != side,
                         formations=[forms[h]["custom_name"] for h in hosts]))
        play.update(custom_name=name, concept=scheme, play_type="run", play_flags=RUN_FLAGS, assignments=made[0])
    if done:
        run_order.fix_doc(doc)
    return done


def fix_catalog(doc: dict, cat: dict, done: list) -> None:
    plays = {p["id"]: p for p in doc["plays"]}
    for row in done:
        next(r for r in cat["plays"] if r["play"] == row["play"]).update(
            name=row["name"], concept=row["concept"], family="run", header="run", play_type="run", lane=lane(plays[row["play"]]))
        for menu in (r["menu"] for r in cat["formations"] if r["formation"] in row["formations"]):
            menu[menu.index(row["was"])] = row["name"]
    if {r["play"] for r in done} & {p for entry in doc["no_huddle"] for p in (entry if isinstance(entry, list) else [entry])
                                    if isinstance(p, str)}:
        doc["no_huddle"] = hurry.pick_no_huddle(doc, cat)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packs", type=Path, default=ROOT / "data/playbooks")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if not books(a.packs):
        print(f"run_swap: no softdrink_*_modern.2k5book packs in {a.packs}", file=sys.stderr)
        return 2
    left, touched, shipped = 0, set(), is_shipped_folder(a.packs)
    for path in books(a.packs):
        doc = json.loads(path.read_text(encoding="utf-8"))
        team, done = doc["book"]["team"], fix_doc(doc)
        for row in done:
            print(team, row["play"], row["was"], "->", row["name"], "(other side)" if row["turned"] else "", row["formations"])
        if a.apply and done:
            catp = ROOT / "pb/v2/catalogs" / f"{team}.json"
            if shipped and catp.is_file():
                cat = json.loads(catp.read_text(encoding="utf-8"))
                fix_catalog(doc, cat, done)
                catp.write_text(json.dumps(cat, indent=1) + "\n", encoding="utf-8", newline="\n")
            packs.save_pack(packs.pack_from_json(doc), path)
            touched.add(team)
        elif done:
            left += len(done)
    if touched and shipped:
        from pb.v2 import tush_push_spacing as tp
        tp.refresh_manifests(touched)
    print("run_swap", dict(left=left, clubs=len(touched)))
    return 1 if a.check and left else 0


if __name__ == "__main__":
    raise SystemExit(main())
