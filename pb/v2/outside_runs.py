#!/usr/bin/env python3
"""Outside runs that lost yards get a blocker for the first man, on the shipped offense packs (b81-playbooks).

Outside runs need room to gain.  About half of the sweeps and pin pulls ended without a gain, because the first defender
outside the tackle was nobody's job.  Three repairs, each applied on its own:

* ``pin-pull``    Pin Pull Sweep: the play side tackle and the back side guard reach (Block Leg type 8), centre and play side
                  guard pull as before.  Full games, four clubs, without the heavy formations: 253 runs with 1.4 yards, 52%
                  without a gain; after it 254 runs with 4.2 yards, 33%.  Same 56 moments replayed: 50% before, 23% after.
* ``off-tackle``  HB Off Tackle where nobody stands outside the tackle: the tackle takes the end, the guard stays and takes his
                  man.  Full games: 62% before (42 runs), 31% after (35).  Same moments replayed: 28% (53) and 9% (54).
* ``sweep``       HB Sweep: line, handoff point and path of the generator's own Outside Zone; the guard no longer pulls.
                  Full games, five clubs: 180 runs with 0.0 yards, 61% without a gain; after it 174 runs with 2.7 yards, 39%.
                  Same 60 moments replayed (one club, one formation): 57% before, 23% after.

* ``stretch`` and ``lead-stretch``  line, handoff point and path as ``sweep``.  Same calls in full games,
                  two clubs: HB Stretch 40 runs with 0.8 yards, 52% without a gain; after it 38 with 2.3, 26%.  Lead Stretch
                  37 with 1.7, 62%; after it 35 with 2.0, 26%.

Only line, giver and carrier change; receivers, names, menus and lanes stay.  ``HEAVY`` formations keep the old play where it is
the better one (``KEEP_HEAVY``).

    python3 pb/v2/outside_runs.py --repair pin-pull --check     # 0 when every play has the repair
    python3 pb/v2/outside_runs.py --repair pin-pull --apply     # rewrite data/playbooks in place, then refresh the manifests
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from mod_editor.core import nfl2k5_offense_concepts as oc  # noqa: E402
from mod_editor.core import nfl2k5_offense_modern as om  # noqa: E402
from mod_editor.core import nfl2k5_play_codec as codec  # noqa: E402
from mod_editor.core import nfl2k5_playbook_pack as packs  # noqa: E402
from pb.v2.gun_run_side import context, lane  # noqa: E402
from pb.v2.toss_side import _json_chains, books, is_shipped_folder  # noqa: E402

YD = codec.YD_CM
REPAIRS = {"pin-pull": "Pin Pull Sweep", "off-tackle": "HB Off Tackle", "sweep": "HB Sweep",
           "stretch": "HB Stretch", "lead-stretch": "Lead Stretch"}
HEAVY = re.compile(r"Goal|Jumbo|Full House|Wing T|Heavy")
#: Repairs whose old play stays in goal line and jumbo formations, because it does better there
KEEP_HEAVY: frozenset = frozenset({"pin-pull"})


def run_side(play: dict):
    """(carrier, +1 or -1) of a handoff run."""
    for slot, chain in enumerate(play["assignments"]):
        take = next((n[1] for n in chain if n[0] == 0x16), None)
        if take is not None:
            path = next((n[1] for n in chain if n[0] == 0x15), None)
            at = codec.HANDOFF_HOLE_CM[int(take[2])]
            return slot, (1 if at > 1 else -1 if at < -1 else 1 if path is None or path[1] >= 0 else -1)
    return None


def outside_man(form: dict, side: int, carrier: int) -> bool:
    """Does somebody other than the tackle stand on the play side edge (up to 8.6 yards out, not in the backfield)?"""
    return any(3.9 * YD < x * side < 8.6 * YD and z > -1.6 * YD and s not in (0, carrier) and form["position_codes"][s] & 31 not in (5, 6, 7)
               for s, (x, z) in enumerate(form["slot_positions"]))


def repaired(repair: str, play: dict, forms: list) -> list | None:
    """The play's jobs with the repair, or None when it does not apply."""
    run = run_side(play)
    if play["concept"] != REPAIRS[repair] or run is None or not forms:
        return None
    if repair in KEEP_HEAVY and all(HEAVY.search(f["custom_name"]) for f in forms):
        return None
    carrier, side = run
    role = om._role_slots(context(forms[0]), side)
    out = [list(c) for c in play["assignments"]]

    def job(slot, *legs):
        head = 2 if slot == role["C"] else 1                  # the centre snaps first
        out[slot] = out[slot][:head] + _json_chains([[om._leg_from(leg, side) for leg in legs]])[0]
    if repair == "pin-pull":
        for r in ("PT", "BG"):
            job(role[r], (8, 0.0, 1, 0, "bs", 3, 3, 2))
    elif repair == "off-tackle":
        if any(outside_man(f, side, carrier) for f in forms):
            return None
        job(role["PT"], (0, 0.0, 1, 0, "bs", 1, 3, 0))
        job(role["PG"], (0, 0.0, 1, 0, "st", 0, 3, 0))
    else:
        zone = om.RUN_TEMPLATES["Outside Zone"]
        for r, slot in role.items():
            job(slot, *zone["ol"][r])
        a, t, lateral = zone["take"]
        mode, dx, dy, pa, _follow, c = zone["path"]
        hole = next(int(n[1][2]) for n in play["assignments"][carrier] if n[0] == 0x16)
        if hole not in range(3, 7):                             # handoff_point.py sets the near points
            hole = oc.hole_toward(side, lateral)
        out[carrier] = _json_chains([[oc.start(3), oc.take(hole, a, t),
                                      oc.path(mode, side * dx, dy, a=pa, follow=0, c=c)]])[0]
        out[0] = [[n[0], [carrier, zone["handoff"]]] if n[0] == 0x13 else n for n in out[0]]
    return out


def fix_doc(doc: dict, repair: str) -> list:
    """Apply one repair to a pack document in place.  Returns the plays changed."""
    forms, changed = {f["id"]: f for f in doc["formations"]}, []
    for play in doc["plays"]:
        new = repaired(repair, play, [forms[f] for f, menu in doc["menus"].items() if play["id"] in menu])
        if new is not None and new != play["assignments"]:
            before = lane(play)
            play["assignments"] = new
            changed.append(dict(play=play["id"], name=play["custom_name"], lane=(before, lane(play))))
    return changed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repair", choices=sorted(REPAIRS), required=True)
    ap.add_argument("--packs", type=Path, default=ROOT / "data/playbooks")
    ap.add_argument("--catalogs", type=Path, default=ROOT / "pb/v2/catalogs")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if not books(a.packs):
        print(f"outside_runs: no softdrink_*_modern.2k5book packs in {a.packs}", file=sys.stderr)
        return 2
    total, touched = Counter(), set()
    team_of = {Path(r["pack"]).name: r["team"]
               for r in json.loads((ROOT / "pb/v2/manifest.json").read_text(encoding="utf-8"))["teams"]}
    for path in books(a.packs):
        doc = json.loads(path.read_text(encoding="utf-8"))
        changed = fix_doc(doc, a.repair)
        total["plays"] += len(changed)
        total["lanes"] += sum(c["lane"][0] != c["lane"][1] for c in changed)
        if a.apply and changed:
            team = team_of[path.name]
            packs.save_pack(packs.pack_from_json(doc), path)
            touched.add(team)
            catp = a.catalogs / f"{team}.json"
            if catp.is_file():
                cat, lanes = json.loads(catp.read_text(encoding="utf-8")), {c["play"]: c["lane"][1] for c in changed}
                for row in cat["plays"]:
                    if row["play"] in lanes:
                        row["lane"] = lanes[row["play"]]
                catp.write_text(json.dumps(cat, indent=1) + "\n", encoding="utf-8", newline="\n")
    if touched and is_shipped_folder(a.packs):
        from pb.v2 import tush_push_spacing as tp
        tp.refresh_manifests(touched)
    print(a.repair, dict(total))
    return 1 if a.check and total["plays"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
