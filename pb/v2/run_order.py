#!/usr/bin/env python3
"""Good runs stand first in every play menu, weak ones last and with a mark for Ask Coach (b81-playbooks).

The first two or three plays of a formation are what a person sees first and what the default audibles call.  In many
formations those were a toss or a stretch.  Only the runs of a menu trade places with each other; passes, links, plays, names
and the number of plays stay.  ``WEAK_FLAG`` (bit 29, unused by the game) marks the plays with under three yards: the page
``nfl2k5_play_calling`` does not let Ask Coach suggest them while something else fits.  38 full games, two clubs: HB Stretch 74 runs with -0.6 yards, Zone Toss 38 with 0.0, End Around
16 with -2.4, HB Toss 15 with 1.9, Crack Toss 57 with 2.9 (47% without a gain); inside zone, dive, counter and power 4 to 6.

    python3 pb/v2/run_order.py --check     # 0 when every menu is in order
    python3 pb/v2/run_order.py --apply     # rewrite data/playbooks in place, then refresh the manifests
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
from pb.v2.toss_side import books, is_shipped_folder  # noqa: E402

#: 0 (the default) stands first, 3 last
LAST = frozenset({"Zone Toss", "Crack Toss", "HB Toss", "End Around", "WB Sweep", "Reverse"})
STRETCH = frozenset({"HB Stretch", "Lead Stretch"})     # 2.1 yards after their repair, 26% without a gain
MIDDLE = frozenset({"Inside Zone Split", "HB Sweep", "Pin Pull Sweep", "Outside Zone", "HB Draw", "HB Lead Draw"})
WEAK = LAST | STRETCH | {"Inside Zone Split"}
RUN = 0x8000
WEAK_FLAG = 0x20000000


def rank(play: dict) -> int:
    return 3 if play["concept"] in LAST else 2 if play["concept"] in STRETCH else 1 if play["concept"] in MIDDLE else 0


def ordered(menu: list, plays: dict) -> list:
    """The menu with its runs sorted by ``rank``; equal ones keep their order and every other play its place."""
    at = [i for i, p in enumerate(menu) if int(plays[p]["play_flags"]) & RUN]
    new = list(menu)
    for i, p in zip(at, sorted((menu[i] for i in at), key=lambda p: rank(plays[p]))):
        new[i] = p
    return new


def fix_doc(doc: dict) -> list:
    """Mark the weak runs of a pack document and put every menu in order, in place.  Returns the plays and menus changed."""
    plays, changed = {p["id"]: p for p in doc["plays"]}, []
    for play in doc["plays"]:
        if int(play["play_flags"] or 0) & RUN:
            flags = int(play["play_flags"]) & ~WEAK_FLAG | (WEAK_FLAG if play["concept"] in WEAK else 0)
            if flags != play["play_flags"]:
                play["play_flags"] = flags
                changed.append(dict(play=play["custom_name"]))
    for form in doc["formations"]:
        menu = list(doc["menus"].get(form["id"], []))
        new = ordered(menu, plays)
        if new != menu:
            doc["menus"][form["id"]] = new
            changed.append(dict(formation=form["custom_name"], before=[plays[p]["custom_name"] for p in menu[:3]],
                                after=[plays[p]["custom_name"] for p in new[:3]]))
    return changed


def refresh_catalogs(folder: Path = ROOT / "data/playbooks") -> int:
    """Write the menus of the packs, in their order, into the play catalogs; returns the number of menus that changed."""
    count = 0
    for path in books(folder):
        doc = json.loads(path.read_text(encoding="utf-8"))
        catalog = ROOT / "pb/v2/catalogs" / f"{doc['book']['team']}.json"
        cat = json.loads(catalog.read_text(encoding="utf-8"))
        names = {p["id"]: p["custom_name"] for p in doc["plays"]}
        rows = {r["formation"]: r for r in cat["formations"]}
        changed = 0
        for form in doc["formations"]:
            menu = [names[p] for p in doc["menus"][form["id"]]]
            row = rows[form["custom_name"]]
            changed += row["menu"] != menu
            row["menu"] = menu
        if changed:
            catalog.write_text(json.dumps(cat, indent=1) + "\n", encoding="utf-8", newline="\n")
        count += changed
    return count


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packs", type=Path, default=ROOT / "data/playbooks")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if not books(a.packs):
        print(f"run_order: no softdrink_*_modern.2k5book packs in {a.packs}", file=sys.stderr)
        return 2
    total, touched = Counter(), set()
    team_of = {Path(r["pack"]).name: r["team"]
               for r in json.loads((ROOT / "pb/v2/manifest.json").read_text(encoding="utf-8"))["teams"]}
    for path in books(a.packs):
        doc = json.loads(path.read_text(encoding="utf-8"))
        changed = fix_doc(doc)
        menus = [c for c in changed if "formation" in c]
        total["plays marked"] += len(changed) - len(menus)
        total["menus"] += len(menus)
        total["first three"] += sum(c["before"] != c["after"] for c in menus)
        if a.apply and changed:
            packs.save_pack(packs.pack_from_json(doc), path)
            touched.add(team_of[path.name])
    if touched and is_shipped_folder(a.packs):
        from pb.v2 import tush_push_spacing as tp
        tp.refresh_manifests(touched)
        refresh_catalogs()
    print("run order", dict(total))
    return 1 if a.check and (total["menus"] or total["plays marked"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
