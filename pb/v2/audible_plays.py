#!/usr/bin/env python3
"""The audibles are normal runs and normal passes (b81, 12/28).

A bubble screen is hard to time, so it is never an audible: the choices at the line are plays that work against every look, a mix of
normal runs and normal passes.

The first three plays of a formation's menu are its audibles at the line (link groups 0 to 2, which the game reads for a person's
panel and for the computer's own changes alike).  A screen, a quarterback run or sneak, a direct snap, a reverse or a flea flicker
there trades places with a normal play of the same menu: a run for a run and a pass for a pass, first the kind the other
audibles lack (inside run, outside run, short pass, longer pass).  The play itself stays in the menu and on the call screen.  A
formation with too few normal plays keeps a quarterback run or sneak, never a screen: seven menus of three plays, whose screen or End
Around had no normal play to trade with, get one more page (``MORE``).  The five plays of the No Huddle panel are picked again
afterwards (``hurry_b778.pick_no_huddle``: two runs, two short passes and a shot, no screen).

    python3 pb/v2/audible_plays.py --check     # 0 when every formation's audibles are the best its menu has
    python3 pb/v2/audible_plays.py --apply     # rewrite data/playbooks in place, then refresh the manifests and catalogs
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_playbook_pack as packs  # noqa: E402
from pb.v2 import generator, hurry_b778 as hurry, run_order, run_pass_floor, sanity_b778 as sanity  # noqa: E402
from pb.v2.toss_side import books, is_shipped_folder  # noqa: E402

AUDIBLES = 3
OUTSIDE = frozenset({"Outside Zone", "HB Stretch", "Lead Stretch", "HB Sweep", "Pin Pull Sweep", "HB Off Tackle", "HB Toss",
                     "Crack Toss", "Zone Toss", "WB Sweep"})
RUNS, PASSES = ("inside", "outside"), ("short", "long")
#: what may stand in when a menu has no normal play left, best first
SPARE = ("sneak", "keeper", "direct_snap", "reverse", "flea")
#: (club, formation): three more plays of the same book for that menu, from formations with the same eleven men.  Found with
#: ``run_pass_floor.gather`` (its sharing rules, the lint and the game's own route start against collisions)
MORE = {
    ("ATL", "Empty Trey"): ("X Stick Return", "Spacing", "Y Stick Out Whip"),
    ("BAL", "Gun Empty Trey"): ("X Snag Return", "BAL Curl Flat", "Slot Skinny Shot"),
    ("BAL", "Weak I"): ("RB Off Tackle", "Inside Zone", "Z Curl Flat Post"),
    ("CLE", "Pistol Strong Y Off Close"): ("Y Whip Return", "RB Sweep Wk", "Y Seam Shot Bang"),
    ("SF", "Empty Trey"): ("Z Hitch Seam", "Slot Stick Nod", "Double Slants"),
    ("TB", "Empty Trey"): ("Y China Out Slants", "RB Cross Dig", "RB Return Flood"),
    ("WAS", "Pistol Weak"): ("01 Trap Wk", "Z Hitch Seam", "RB Draw"),
}


def is_screen(play: dict) -> bool:
    words = f"{play['concept']} {play['custom_name']}".lower()
    return play["play_type"] in ("pass", "pa_pass") and ("screen" in words or "bubble" in words)


def is_normal(play: dict) -> bool:
    return play["play_type"] in ("run", "pass", "pa_pass") and not is_screen(play)


def kind(play: dict, form: dict) -> str | None:
    """"inside" / "outside" run, "short" / "long" pass, None for anything that is no audible."""
    if not is_normal(play):
        return None
    if play["play_type"] == "run":
        return "outside" if play["concept"] in OUTSIDE else "inside"
    if play["play_type"] == "pa_pass":
        return "long"
    end = hurry.route_ends(play, form).get(hurry.primary_slot(play), 99.0)
    return "short" if end <= hurry.QUICK_MAX_YD else "long"


def fix_menu(menu: list, plays: dict, form: dict) -> list:
    """The menu with its first three plays normal ones where it can be; sets that are fine come back as they are."""
    kinds = {p: kind(plays[p], form) for p in menu}
    new = list(menu)
    for slot in range(min(AUDIBLES, len(new))):
        bad = new[slot]
        if kinds[bad]:
            continue
        have = [kinds[p] for p in new[:AUDIBLES] if kinds[p]]
        concepts = {plays[p]["concept"] for p in new[:AUDIBLES]}
        want = PASSES if is_screen(plays[bad]) else RUNS
        if not set(have) & set(RUNS):
            want = RUNS
        elif not set(have) & set(PASSES):
            want = PASSES

        def key(pid):
            play, k = plays[pid], kinds[pid]
            if k is None:
                return (9, is_screen(play), SPARE.index(play["play_type"]) if play["play_type"] in SPARE else 9, 0, 0, 0)
            weak = run_order.rank(play) if k in RUNS else 0          # 2 and 3 gain little in the games: only where no other run is
            rolls = k in PASSES and any(w in play["custom_name"].split() for w in ("Boot", "Sprint", "Max"))
            return (weak > 1 and bool(set(have) & set(RUNS)), k not in want, have.count(k), rolls or play["concept"] in concepts,
                    weak, (RUNS + PASSES).index(k))
        best = min(new[AUDIBLES:], key=key, default=bad)             # equal ones: the earlier in the menu
        if key(best) < key(bad):
            at = new.index(best)
            new[slot], new[at] = best, bad
    return new


def fix_doc(doc: dict) -> list:
    """Every menu of a pack document, in place.  Returns the changed formations with their audibles before and after."""
    plays, changed = {p["id"]: p for p in doc["plays"]}, []
    for form in doc["formations"]:
        menu = doc["menus"][form["id"]]
        more = MORE.get((doc["book"]["team"], form["custom_name"]), ())
        if set(more) <= {plays[p]["custom_name"] for p in menu}:
            more = ()
        new = fix_menu(menu + [next(p["id"] for p in doc["plays"] if p["custom_name"] == name) for name in more], plays, form)
        if new != menu:
            doc["menus"][form["id"]] = new
            changed.append(dict(formation=form["custom_name"], before=[plays[p]["custom_name"] for p in menu[:AUDIBLES]],
                                after=[plays[p]["custom_name"] for p in new[:AUDIBLES]]))
    return changed


def leftovers(doc: dict) -> list:
    """[(formation, play, normal plays in the menu)] of the audibles that are no normal run or pass."""
    plays = {p["id"]: p for p in doc["plays"]}
    return [(f["custom_name"], plays[p]["custom_name"], sum(is_normal(plays[q]) for q in doc["menus"][f["id"]]))
            for f in doc["formations"] for p in doc["menus"][f["id"]][:AUDIBLES] if not is_normal(plays[p])]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packs", type=Path, default=ROOT / "data/playbooks")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", action="store_true", help="name every formation that changes")
    a = ap.parse_args(argv)
    if not books(a.packs):
        print(f"audible_plays: no softdrink_*_modern.2k5book packs in {a.packs}", file=sys.stderr)
        return 2
    total, touched = Counter(), False
    shipped = is_shipped_folder(a.packs)
    manifest = json.loads((ROOT / "pb/v2/manifest.json").read_text(encoding="utf-8"))
    rows = {row["team"]: row for row in manifest["teams"]}
    for path in books(a.packs):
        doc = json.loads(path.read_text(encoding="utf-8"))
        team = doc["book"]["team"]
        catalog = ROOT / "pb/v2/catalogs" / f"{team}.json"
        cat = json.loads(catalog.read_text(encoding="utf-8"))
        changed = fix_doc(doc)
        picked = hurry.fix_no_huddle(doc, cat)
        total["no huddle"] += bool(picked)
        total["formations"] += len(changed)
        total["left"] += len(leftovers(doc))
        if a.list:
            for c in changed:
                print(team, c["formation"], c["before"], "->", c["after"])
            for row in picked:
                print(team, "no huddle:", row["role"], "/", row["formation"], "/", row["play"])
            for row in leftovers(doc):
                print(team, "stays:", *row)
        if a.apply and (changed or picked):
            pack = packs.pack_from_json(doc)
            packs.save_pack(pack, path)
            if shipped:
                sanity._update_catalog(cat, doc)
                if picked:
                    cat.setdefault("hurry_b778", {})["no_huddle"] = picked
                catalog.write_text(json.dumps(cat, indent=1) + "\n", encoding="utf-8", newline="\n")
                rows[team].update(links=sum(len(menu) for _f, menu in pack.menus),
                                  semantic_sha256=generator.semantic_digest(packs.loads_pack(pack.dumps())))
                touched = True
    if touched:
        run_pass_floor.write_manifests(manifest)
    print("audible plays", dict(total))
    return 1 if a.check and (total["formations"] or total["no huddle"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
