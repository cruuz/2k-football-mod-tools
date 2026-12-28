#!/usr/bin/env python3
"""Write data/nfl2k5_modern_helmets/reused_masks.json: the mask values that carry a new shape, who wears it (by photo),
and the value that keeps every other player's look in the rosters made before the change.

    python3 tools/nfl2k5_reused_masks_build.py --confirmed CSV --retail DISC [--roster NAME=ROST_BODY ...]

CSV columns: pool,index,last,value,class (class "typical": no photo, the usual mask of the position). ROST_BODY is a main roster without its 32-byte resource header."""
import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mod_editor.core import nfl2k5_modern_helmets as helmets  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402

SMALL = {0, 1, 2, 3, 4, 5, 6, 7}        # QB K P WR CB FS SS HB: one bar; everybody else: two bars
STAND_IN = {13: (12, 14), 16: (15, 15), 18: (17, 17), 20: (19, 19), 21: (14, 14)}     # value: (small positions, the others)


def rows(document, slots, confirmed):
    out = []
    for p in document.players:
        value = p.record.get("face_mask")
        key = helmets._name_key(p.last)
        if value in slots and (p.pool, p.index, key, value) not in confirmed:
            out.append([p.pool, p.index, key, value, STAND_IN[value][p.record.get("position") not in SMALL]])
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--slots", default="13,16,18,20,21")
    parser.add_argument("--confirmed", required=True)
    parser.add_argument("--retail", required=True)
    parser.add_argument("--roster", action="append", default=[])
    parser.add_argument("--out", default=str(helmets.REUSED_PATH))
    args = parser.parse_args(argv)
    slots = sorted(int(v) for v in args.slots.split(","))
    with open(args.confirmed, encoding="utf-8", newline="") as handle:
        listed = [(r.get("class") == "typical", [r["pool"], int(r["index"]), r["last"], int(r["value"])])
                  for r in csv.DictReader(handle)]
    confirmed, typical = ([row for kind, row in listed if kind is want] for want in (False, True))
    keys = {(pool, index, helmets._name_key(last), value) for pool, index, last, value in confirmed + typical}
    with rr._outer_image()(args.retail) as archive:
        entry = rr._entry(archive)
        retail = archive.read(entry.virtual_offset, entry.size)[rr.RESOURCE_HEADER_SIZE:]
    stock = [{"name": "retail", "rows": rows(rr.RosterDocument(retail), slots, keys)}]
    for item in args.roster:
        name, path = item.split("=", 1)
        stock.append({"name": name, "rows": rows(rr.RosterDocument(Path(path).read_bytes()), slots, keys)})
    lines = ['{', f' "schema": "{helmets.REUSED_SCHEMA}",', f' "slots": {json.dumps(slots)},',
             ' "confirmed": [' + ",".join("\n  " + json.dumps(r) for r in sorted(confirmed)) + "\n ],",
             ' "typical": [' + ",".join("\n  " + json.dumps(r) for r in sorted(typical)) + "\n ],", ' "stock": [']
    lines.append(",\n".join('  {"name": ' + json.dumps(s["name"]) + ', "rows": ' + json.dumps(s["rows"])
                            + "}" for s in stock))
    lines += [" ]", "}"]
    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    helmets.load_reused(Path(args.out))
    print("REUSED_MASKS_OK", {s["name"]: len(s["rows"]) for s in stock}, "confirmed", len(confirmed), "typical", len(typical))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
