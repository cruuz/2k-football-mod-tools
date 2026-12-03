#!/usr/bin/env python3
"""summarize.py ARM GS.jsonl [...] : aggregate CPU-vs-CPU played-game numbers from drv op `gs` polls.

Input is what ``route_measure.py`` writes: one JSON object per poll of the play-log ring (0xE53874, 20-byte records,
count at 0xE53804) plus the score, down, LOS and game clock. Record layout (b780 rg7 / gstats.py): u32 header bits 0-3
kind (1 rush, 2 completion, 3 incompletion, 4 interception, 6 sack, 7 punt, 8 kickoff, 9 PAT/FG), bits 4-6 down, bits
7-11 drive, bit 28 scoring; byte 4 signed yards; bytes 12/13 player codes (code = 2*slot + side + 2, even = home,
odd = away).

Prints one JSON object for the arm: per-run rows, per-side totals, and the per-dropback rates the lane measures
(pass attempts include sacks, so ``sack_rate`` is sacks per dropback and ``pct``/``ypa`` are the usual ones).

Runs are wall-clock capped by the harness (the emulator keeps the game's own clock, ~1.1 plays per minute), so every
run is a *truncated* game: points are the score at the cutoff, not a final score. ``seconds`` is the polled wall time.
"""
from __future__ import annotations

import json
import struct
import sys
from collections import defaultdict

KINDS = {1: "rush", 2: "comp", 3: "inc", 4: "int", 6: "sack", 7: "punt", 8: "kickoff", 9: "pat_fg", 10: "pen", 11: "pen"}
PLAY_KINDS = (1, 2, 3, 4, 6)


def decode(hex_record: str) -> dict:
    raw = bytes.fromhex(hex_record)
    header = struct.unpack_from("<I", raw, 0)[0]
    return {"kind": header & 15, "scoring": bool(header >> 28 & 1), "yds": struct.unpack_from("<b", raw, 4)[0],
            "p1": raw[12], "p2": raw[13]}


def read_run(path: str) -> dict:
    records: dict[str, str] = {}
    seconds = 0.0
    clock = None
    score = {}
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line.startswith("{"):
            continue
        poll = json.loads(line)
        seconds = max(seconds, float(poll.get("t") or 0.0))
        for key, value in poll.get("recs") or ():
            records.setdefault(key, value)
        if poll.get("home") and poll.get("away"):
            score = {"home": poll["home"][0], "away": poll["away"][0]}
            clock = poll.get("clock")
    sides = {side: dict(plays=0, rush=0, rush_yds=0, comp=0, inc=0, int=0, sack=0, pass_yds=0)
             for side in ("home", "away")}
    kinds = defaultdict(int)
    for key in sorted(records):
        rec = decode(records[key])
        kinds[KINDS.get(rec["kind"], str(rec["kind"]))] += 1
        if rec["kind"] not in PLAY_KINDS:
            continue
        side = "home" if rec["p1"] % 2 == 0 else "away"
        row = sides[side]
        row["plays"] += 1
        if rec["kind"] == 1:
            row["rush"] += 1
            row["rush_yds"] += rec["yds"]
        elif rec["kind"] == 2:
            row["comp"] += 1
            row["pass_yds"] += rec["yds"]
        else:
            row[KINDS[rec["kind"]]] += 1
    for row in sides.values():
        row["att"] = row["comp"] + row["inc"] + row["int"] + row["sack"]
        row["points"] = score.get("home" if row is sides["home"] else "away")
    return {"file": path.rsplit("/", 1)[-1], "records": len(records), "seconds": round(seconds, 1),
            "last_clock": clock, "score": score, "kinds": dict(kinds), "sides": sides}


def summarize(arm: str, paths: list[str]) -> dict:
    runs = [read_run(path) for path in paths]
    totals = {side: dict(plays=0, rush=0, rush_yds=0, comp=0, inc=0, int=0, sack=0, pass_yds=0, att=0)
              for side in ("home", "away")}
    kinds = defaultdict(int)
    for run in runs:
        for kind, count in run["kinds"].items():
            kinds[kind] += count
        for side in ("home", "away"):
            for field in ("plays", "rush", "rush_yds", "comp", "inc", "int", "sack", "pass_yds", "att"):
                totals[side][field] += run["sides"][side][field]
    for row in totals.values():
        row["pct"] = round(100.0 * row["comp"] / row["att"], 1) if row["att"] else None
        row["ypa"] = round(row["pass_yds"] / row["att"], 2) if row["att"] else None
        row["sack_rate"] = round(100.0 * row["sack"] / row["att"], 1) if row["att"] else None
        row["yards_per_rush"] = round(row["rush_yds"] / row["rush"], 2) if row["rush"] else None
    return {"arm": arm, "runs": runs, "kinds": dict(kinds),
            "both_sides": {field: totals["home"][field] + totals["away"][field]
                           for field in ("plays", "rush", "comp", "inc", "int", "sack", "pass_yds", "att")},
            "totals": totals}


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit("usage: summarize.py ARM GS.jsonl [GS.jsonl ...]")
    result = summarize(sys.argv[1], sys.argv[2:])
    both = result["both_sides"]
    result["both_sides"]["pct"] = round(100.0 * both["comp"] / both["att"], 1) if both["att"] else None
    result["both_sides"]["ypa"] = round(both["pass_yds"] / both["att"], 2) if both["att"] else None
    result["both_sides"]["sack_rate"] = round(100.0 * both["sack"] / both["att"], 1) if both["att"] else None
    print(json.dumps(result, indent=1))
