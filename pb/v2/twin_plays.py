#!/usr/bin/env python3
"""No menu lists one play under two names (b81-playbooks).

The repair of the stretch gave Jacksonville's Lead Stretch the blocks and the path of its RB Sweep, on all six formations that
list both.  Lead Stretch becomes the Counter GT that Green Bay runs from the same sets (same positions, same spots of
quarterback and back), a run Jacksonville had only from the shotgun.

    python3 pb/v2/twin_plays.py --check     # 0 when no menu has twins
    python3 pb/v2/twin_plays.py --apply     # rewrite data/playbooks and the catalogs in place, then refresh the manifests
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from mod_editor.core import nfl2k5_playbook_pack as packs  # noqa: E402
from pb.v2 import hurry_b778 as hurry, run_order  # noqa: E402
from pb.v2.toss_side import books, is_shipped_folder  # noqa: E402

#: (club, twin to replace): (club, play that takes the record)
REPLACE = {("JAX", "Lead Stretch"): ("GB", "Counter GT")}


def twins(doc: dict) -> list:
    """[(formation, [names])] of plays in one menu with the same assignments for all eleven men."""
    plays, out = {p["id"]: p for p in doc["plays"]}, []
    for form in doc["formations"]:
        same = defaultdict(set)
        for pid in doc["menus"].get(form["id"], []):
            if plays[pid].get("play_type") != "special":
                same[json.dumps(plays[pid]["assignments"])].add(plays[pid]["custom_name"])
        out += [(form["custom_name"], sorted(names)) for names in same.values() if len(names) > 1]
    return out


def fix_doc(doc: dict, cat: dict, donors) -> list:
    """Put the donor's design into the twin's record (same place in the book, same menus).  Returns the plays changed."""
    team, changed = doc["book"]["team"], []
    for (club, name), (giver, new) in REPLACE.items():
        play = next((p for p in doc["plays"] if p["custom_name"] == name), None)
        if club != team or play is None:
            continue
        source, row = donors(giver, new)
        for key in ("custom_name", "concept", "play_type", "assignments"):
            play[key] = source[key]
        play["play_flags"] = int(play["play_flags"]) & ~run_order.WEAK_FLAG
        mine = next(r for r in cat["plays"] if r["play"] == play["id"])
        mine.update({key: row[key] for key in ("name", "concept", "family", "header", "play_type", "lane")})
        changed.append((name, new))
    if changed:
        run_order.fix_doc(doc)
        doc["no_huddle"] = hurry.pick_no_huddle(doc, cat)
    return changed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packs", type=Path, default=ROOT / "data/playbooks")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    catalog = lambda team: ROOT / "pb/v2/catalogs" / f"{team}.json"
    read = lambda path: json.loads(path.read_text(encoding="utf-8"))
    docs = {read(p)["book"]["team"]: p for p in books(a.packs)}
    if not docs:
        print(f"twin_plays: no softdrink_*_modern.2k5book packs in {a.packs}", file=sys.stderr)
        return 2

    def donors(team, name):
        play = next(p for p in read(docs[team])["plays"] if p["custom_name"] == name)
        return play, next(r for r in read(catalog(team))["plays"] if r["play"] == play["id"])

    left, touched = [], set()
    for team, path in docs.items():
        doc, cat = read(path), read(catalog(team))
        changed = fix_doc(doc, cat, donors) if a.apply else []
        if changed:
            print(team, changed)
            packs.save_pack(packs.pack_from_json(doc), path)
            if is_shipped_folder(a.packs):
                catalog(team).write_text(json.dumps(cat, indent=1) + "\n", encoding="utf-8", newline="\n")
            touched.add(team)
        left += [(team, *row) for row in twins(doc)]
    if touched and is_shipped_folder(a.packs):
        from pb.v2 import tush_push_spacing as tp
        tp.refresh_manifests(touched)
    for row in left:
        print("one play under two names:", *row)
    return 1 if a.check and left else 0


if __name__ == "__main__":
    raise SystemExit(main())
