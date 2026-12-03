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


def main() -> int:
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
