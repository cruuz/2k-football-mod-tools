#!/usr/bin/env python3
"""Retail-Unicorn witness for the stream-roster-logic lane.

Prints the source hashes and the game's own OVERALL (FUN_00246d80 under
Unicorn on the retail USA default.xbe) for the rows this lane changed.  The
output is captured as B81/stream-roster-logic/witness/WITNESS.txt.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools/ratings_v2"))

import importlib.util

spec = importlib.util.spec_from_file_location("lane_check", ROOT / "tools/b81/b81_stream_roster_logic_check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

NAMES = {615: "Daniel Jones", 35: "Jacoby Brissett", 88: "Michael Penix Jr.", 1519: "Cam Ward",
         1625: "Shedeur Sanders", 1094: "Fernando Mendoza", 1907: "Hunter Dekkers", 862: "TreVeyon Henderson",
         445: "RJ Harvey", 680: "Travis Hunter", 3432: "Cam Newton"}


HB_NAMED = {862: "TreVeyon Henderson", 445: "RJ Harvey"}
HB_FIELDS = ("consistency", "composure", "break_tackle", "catch")


def compare(labelled: list[str]) -> None:
    """Named halfbacks' ratings and the game's overall in earlier documents against the staged one (review N3)."""
    docs = [(label, check.doc(path=Path(path))) for label, _, path in (item.partition("=") for item in labelled)]
    docs.append(("staged", check.doc()))
    print()
    print("halfback before/after (game OVR from OvrEmu; ratings from the document's final row)")
    print(f"{'idx':>5}  {'player':<20} {'document':<10} " + " ".join(f"{f[:12]:>12}" for f in HB_FIELDS) + "  OVR")
    for idx, name in HB_NAMED.items():
        for label, d in docs:
            vals = check.final_fields(d, idx)
            print(f"{idx:>5}  {name:<20} {label:<10} " + " ".join(f"{vals.get(f, -1):>12}" for f in HB_FIELDS)
                  + f"  {check.ovr(idx, d):>3}")
    report = check.report()["hb_consistency"]
    print()
    print(f"the 40 best club halfbacks (map band): consistency and OVR, {docs[0][0]} -> staged")
    print(f"{'idx':>5}  {'player':<22} {'cons':>9} {'OVR':>9}")
    before, after = docs[0][1], docs[-1][1]
    for m in report["members"]:
        i = m["index"]
        cb, ca = check.final_fields(before, i).get("consistency"), check.final_fields(after, i).get("consistency")
        ob, oa = check.ovr(i, before), check.ovr(i, after)
        print(f"{i:>5}  {m['name']:<22} {cb:>3}->{ca:<4} {ob:>4}->{oa:<4}")


def main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--before", action="append", default=[], metavar="LABEL=PATH",
                        help="an earlier document to print the named halfbacks and the map band against (repeatable)")
    args = parser.parse_args(argv)
    src = check.SRC_128
    print("b81 stream-roster-logic retail witness")
    print("source:", src)
    print("source sha256:", hashlib.sha256(src.read_bytes()).hexdigest())
    print("source bytes:", src.stat().st_size)
    print("64 sha256:", hashlib.sha256(check.SRC_64.read_bytes()).hexdigest())
    print("emulator: OvrEmu (Unicorn, retail default.xbe FUN_00246d80 / FUN_00246d90)")
    print()
    print(f"{'idx':>5}  {'player':<22} {'pos':>3} {'OVR':>4} {'growth':>6}")
    for idx, name in NAMES.items():
        vals = check.final_fields(check.doc(), idx)
        print(f"{idx:>5}  {name:<22} {vals.get('position', -1):>3} {check.ovr(idx):>4} "
              f"{vals.get('unknown_24_high', -1):>6}")
    print()
    print("notes: W7 reverted, Hunter is WR primary (3) again; the CB record was not shipped. "
          "Cam Newton is a new 128-only free agent (not in the 64 MB base).")
    if args.before:
        compare(args.before)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
