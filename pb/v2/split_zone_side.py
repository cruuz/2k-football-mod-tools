#!/usr/bin/env python3
"""The split zone's crossing blocker has to stand on the play side, on the shipped offense packs (b81-playbooks).

In Inside Zone Split a tight end, wing or fullback comes from the play side, crosses behind the line and blocks the back side
end.  The game counts a block's sideways distance from the man himself (Block Leg type 4), and a play's jobs are shared by
every formation that uses it.  In ten places the crossing man already stands on the back side: he runs away from the play,
4 to 12 yards out, and nobody blocks the end.  On film that run failed in 31% of 55 tries.

* a formation that shares the play takes another inside run of the book that fits it (``takes``), as gun_run_side.py does;
* the same goes for the one Reverse whose runner starts on the side he runs to (Browns, Singleback Bunch X Nasty);
* a play with only one formation keeps its line and runner, and the man steps in on the end instead.

The original books turn jobs round in the same way in 375 places, almost all of them two yard steps; ours has about 90 of those
(receivers, a fullback's step), and they are left alone.

    python3 pb/v2/split_zone_side.py --check          # 0 when no split zone blocker runs away
    python3 pb/v2/split_zone_side.py --apply          # rewrite data/playbooks in place, then refresh the manifests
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
from mod_editor.core import nfl2k5_offense_modern as om  # noqa: E402
from mod_editor.core import nfl2k5_play_codec as codec  # noqa: E402
from mod_editor.core import nfl2k5_playbook_pack as packs  # noqa: E402
from pb.v2.gun_run_side import INSIDE_HOLES, HANDOFF, context, fix_catalog  # noqa: E402
from pb.v2.toss_side import _json_chains, _norm, books, is_shipped_folder  # noqa: E402

FT, YD = codec.FT_CM, codec.YD_CM
SPLIT = "Inside Zone Split"
#: Runs a formation may take instead, best first
INSTEAD = ("Inside Zone Split", "Inside Zone", "HB Dive", "01 Trap", "Inside Trap", "Power G", "HB Iso", "HB Slam")
END_X, PAST_END = 4.7 * YD, 7.0 * YD                    # where the back side end lines up; a target out here has run past him
END_LOOK = 2.0 * YD                                     # shortest sideways job to look at


def handoff(play: dict):
    """(carrier, play side) of an inside handoff: +1 toward +x, holes 0 to 4 lie there."""
    ch = play["assignments"]
    take = next(((s, int(n[1][2])) for s in range(11) for n in ch[s] if n[0] == 0x16), None)
    give = next((int(n[1][1]) for n in ch[0] if n[0] == 0x13), None)
    if take is None or give != HANDOFF or take[1] not in INSIDE_HOLES:
        return None
    return take[0], 1 if take[1] <= 4 else -1


def lead(chain) -> float | None:
    """The sideways distance of a man whose only job is one lead block (Block Leg type 4), in cm."""
    legs = [n[1] for n in chain if n[0] == 0x11]
    return float(legs[0][5]) if len(legs) == 1 and int(legs[0][0]) == 4 else None


def runaways(doc: dict) -> list:
    """[(formation id, play id, slot)]: split zone men on the back side who are sent further away from the play, and a reverse's
    runner who already stands on the side he runs to."""
    forms, plays, out = {f["id"]: f for f in doc["formations"]}, {p["id"]: p for p in doc["plays"]}, []
    for fid, menu in doc["menus"].items():
        for pid in menu:
            if plays[pid]["concept"] == "Reverse":
                out += [(fid, pid, s) for s in range(6, 11) for n in plays[pid]["assignments"][s] if n[0] == 0x15 and n[1][0] == 0
                        and abs(forms[fid]["slot_positions"][s][0]) > 4 * YD and forms[fid]["slot_positions"][s][0] * n[1][1] > 0]
                continue
            hit = handoff(plays[pid]) if plays[pid]["concept"] == SPLIT else None
            if hit is None:
                continue
            for s in range(1, 11):
                dx = lead(plays[pid]["assignments"][s])
                x = float(forms[fid]["slot_positions"][s][0]) * hit[1]
                if s != hit[0] and dx is not None and x < -1.2 * YD and x + dx * hit[1] < -PAST_END:
                    out.append((fid, pid, s))
    return out


def fits(form: dict, play: dict, carrier: int, exact: bool) -> bool:
    """The generator would draw the same quarterback, line and carrier here.  ``exact``: and the same job for every other man;
    otherwise each of them has a job and none is sent sideways off the back side."""
    hit = handoff(play)
    if play["concept"] not in INSTEAD or hit is None or hit[0] != carrier:
        return False
    ctx = context(form)
    label = next((lab for lab in ("B", "B2") if ctx.slot(lab) == carrier), None)
    try:
        d = om.run_design(ctx, play["concept"], direction=hit[1], carrier=label, codes=form["position_codes"])
    except oc.ConceptUnavailable:
        return False
    oc.fill_unassigned(ctx, d)
    want, have = [_norm(c) for c in _json_chains(d.chains)], [_norm(c) for c in play["assignments"]]
    if exact:
        return want == have
    if any(want[s] != have[s] for s in (0, 1, 2, 3, 4, 5, carrier)) or not all(have):
        return False
    for s in range(6, 11):
        x = float(form["slot_positions"][s][0]) * hit[1]
        dx = sum(float(n[1][5]) for n in have[s] if n[0] == 0x11 and int(n[1][0]) not in (7, 8, 9)) * hit[1]
        if s != carrier and x < -1.2 * YD and dx <= -END_LOOK:
            return False
    return True


def fix_doc(doc: dict) -> list:
    """Repair every runaway of one pack document in place.  Returns one row per change."""
    log, plays = [], {p["id"]: p for p in doc["plays"]}
    forms = {f["id"]: f for f in doc["formations"]}
    for fid, pid, slot in runaways(doc):
        play, form, menu = plays[pid], forms[fid], doc["menus"][fid]
        row = dict(play=pid, formations=[form["custom_name"]], was=play["custom_name"])
        carrier, side = handoff(play) or (next(s for s, c in enumerate(form["position_codes"]) if c & 31 == 10), 1)
        have = {(plays[p]["concept"], handoff(plays[p])) for p in menu if p != pid}
        for exact in (True, False):
            found = [(INSTEAD.index(q["concept"]), handoff(q)[1] != side, int(q["id"][1:]), q) for q in doc["plays"]
                     if q["id"] not in menu and fits(form, q, carrier, exact) and (q["concept"], handoff(q)) not in have]
            if found:
                break
        if sum(pid in m for m in doc["menus"].values()) > 1 and found:
            new = min(found, key=lambda t: t[:3])[3]
            menu[menu.index(pid)] = new["id"]
            for pair in doc.get("no_huddle") or ():
                if list(pair) == [fid, pid]:
                    pair[1] = new["id"]
            row.update(borrowed=new["id"], name=new["custom_name"])
        elif sum(pid in m for m in doc["menus"].values()) == 1:
            x = float(form["slot_positions"][slot][0])
            step = round((abs(x) - END_X) / FT) * FT * (1 if x < 0 else -1)
            leg = next(n[1] for n in play["assignments"][slot] if n[0] == 0x11)
            leg[5] = round(step, 4)
            row.update(slot=slot, step_yards=round(step / YD, 1))
        else:
            row.update(left=True)
        log.append(row)
    return log


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packs", type=Path, default=ROOT / "data/playbooks")
    ap.add_argument("--catalogs", type=Path, default=ROOT / "pb/v2/catalogs")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if not books(a.packs):
        print(f"split_zone_side: no softdrink_*_modern.2k5book packs in {a.packs}", file=sys.stderr)
        return 2
    total, touched = Counter(), set()
    team_of = {Path(r["pack"]).name: r["team"]
               for r in json.loads((ROOT / "pb/v2/manifest.json").read_text(encoding="utf-8"))["teams"]}
    for path in books(a.packs):
        doc = json.loads(path.read_text(encoding="utf-8"))
        log = fix_doc(doc)
        for row in log:
            total["places"] += 1
            total["borrowed" if "borrowed" in row else "left" if "left" in row else "stepped in"] += 1
            print(team_of[path.name], json.dumps(row))
        if a.apply and log:
            team = team_of[path.name]
            packs.save_pack(packs.pack_from_json(doc), path)
            touched.add(team)
            catp = a.catalogs / f"{team}.json"
            if catp.is_file():
                cat = json.loads(catp.read_text(encoding="utf-8"))
                fix_catalog(cat, log)
                catp.write_text(json.dumps(cat, indent=1) + "\n", encoding="utf-8", newline="\n")
    if touched and is_shipped_folder(a.packs):
        from pb.v2 import tush_push_spacing as tp
        tp.refresh_manifests(touched)
    print(dict(total))
    return 1 if a.check and total["places"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
