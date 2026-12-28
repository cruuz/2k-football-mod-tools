#!/usr/bin/env python3
"""Player gear 2026: turn the checked photo table into a roster edits file (gear fields only).

Input:  data/nfl2k5_player_gear_2026/changes.csv (one field change per row, with the value the disc had and the photos)
Output: data/nfl2k5_player_gear_2026_roster_edits.json, the same format as the hair style and handedness edits.
Rows marked "ready" are used: the gear was seen in at least two different 2026 games. Rows marked "off" too: a neck roll goes away
unless a photo of 2025 or 2026 shows one (12/22: hardly anybody wears one today, and the 2004 roster gave one to 129 players).
Visors have their own rule: one clear 2026 photo is enough for a clear visor or none ("single": a single-photo reading), a dark
one needs two games ("dark").
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_roster_records as records  # noqa: E402

SOURCE = ROOT / "data" / "nfl2k5_player_gear_2026" / "changes.csv"
USED = ("ready", "off", "single", "dark")
OUTPUT = ROOT / "data" / "nfl2k5_player_gear_2026_roster_edits.json"
FIELDS = ("face_shield", "turtleneck", "sleeves", "left_wrist", "right_wrist", "left_elbow", "right_elbow", "left_glove", "right_glove",
          "left_arm_sleeve", "right_arm_sleeve", "arm_sleeve_colour", "white_gloves", "neck_roll")      # the arm three and the gloves: record byte +0x0E, drawn by nfl2k5_equipment_pieces
# The record keeps the left side in two halves and the edits format only knows the halves: a "left_wrist" entry is
# dropped with nothing but a log line. Low half = how many bits, from the field table.
SPLIT = ("left_wrist", "left_elbow", "left_glove")


def record_fields(field: str, value: int) -> dict[str, int]:
    """The record fields one gear choice writes."""
    if field not in SPLIT:
        return {field: value}
    low = records.FIELD_BY_NAME[field + "_low"].width
    return {field + "_low": value & ((1 << low) - 1), field + "_high": value >> low}


def build(source: Path = SOURCE) -> dict:
    players: dict[tuple[str, int], dict] = {}
    with source.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["status"] not in USED:
                continue
            if row["field"] not in FIELDS:
                raise ValueError(f"{row['last']}: {row['field']} is not a gear field")
            if row["status"] == "off":
                if (row["field"], row["new"]) != ("neck_roll", "0"):
                    raise ValueError(f"{row['last']}: only a neck roll goes away without a photo")
            elif row["status"] == "single":
                if row["field"] != "face_shield" or row["new"] not in ("0", "1"):
                    raise ValueError(f"{row['last']}: one photo is enough only for a clear visor or none")
            elif int(row["games_seen"]) < 2:
                raise ValueError(f"{row['last']}: {row['field']} needs at least two games")
            key = (row["pool"], int(row["index"]))
            edit = players.setdefault(key, dict(pool=key[0], index=key[1], first=row["first"], last=row["last"],
                                                team=row["team"], fields={}, research=dict(was={}, why={}, photos=[])))
            if row["field"] in edit["research"]["was"]:
                raise ValueError(f"{row['last']}: {row['field']} is listed twice")
            edit["fields"].update(record_fields(row["field"], int(row["new"])))
            edit["research"].setdefault("set", {})[row["field"]] = int(row["new"])
            edit["research"]["was"][row["field"]] = int(row["old"])
            edit["research"]["why"][row["field"]] = row["reason"]
            edit["research"]["photos"] = sorted(set(edit["research"]["photos"]) | set(row["photos"].split()))
    return dict(schema="2k5_mod_studio_roster_edits/v1", name="b81 player gear (2026 game photos)", author="b81 equipment",
                notes="Gear fields only. A sleeve per arm needs the equipment step of the build. Each change was seen in at least two 2026 games on the official club photo pages; neck rolls are off unless a photo shows one, and a clear visor or none rests on one 2026 photo.",
                edits=[players[key] for key in sorted(players)])


def main() -> int:
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if "--check" in sys.argv[1:]:
        return 0 if OUTPUT.read_text(encoding="utf-8") == text else 1
    OUTPUT.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
