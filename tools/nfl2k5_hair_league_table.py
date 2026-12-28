"""Author ``data/nfl2k5_hair_styles_2026_league.json``: the hair style every 2026 player should get.

usage: nfl2k5_hair_league_table.py HAIR_BY_PLAYER.csv ROSTER_JOINED.json OUT.json [CHECKED.json]

The csv is the hair list read by eye from every player's league headshot; the roster file joins the 2026 roster rows with
the headshot address. A row holds the style he has today (``today``), the new one (``style``, a key of the catalogue) and
the photo id of his head: the new style is written only when his NEW head is on the disc (``needs_head``), because the
old head may have hair of its own painted or modelled on. CHECKED.json: {"pool:index": [style key, why]} corrections by eye;
"keep" = the style he has today."""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mod_editor.core import nfl2k5_hair_styles as hs  # noqa: E402

SCHEMA = "nfl2k5_hair_styles/league/v1"
KEY = {**{s.index: s.key for s in hs.STYLES}, **{s.index: s.key for s in hs.PIECE_STYLES}, 0: "none", 1: "retail_dreads",
       hs.NONE_STYLE: "no_model"}
#: styles whose meshes are made and accepted, but which need a style number past 15
WAITING = ("medium_locs", "afro", "twists", "durag", "durag_locs")
LIGHT = {"blond", "bleached", "half_blond"}
RED = {"reddish", "red", "reddish_brown", "light_reddish_brown"}
TIPS = {"brown_tips", "light_tips", "blond_tips", "green_tips"}


def long_hair(colour: str, kind: str) -> str:
    if colour in RED:
        return "long_straight_red"
    if colour in LIGHT:
        return "long_flow_blond"
    if colour in ("brown", "light_brown") and kind == "wavy":
        return "long_wavy_brown"
    return "long_flow_black" if colour == "black" else "long_flow_brown"


def style_for(row: dict) -> str:
    kind, length, colour = row["type"], row["length"], row["colour"]
    if row["note"] == "do-rag":
        return "durag"
    if kind == "locs":
        if length in ("top_bun", "high_tied"):
            return "bun"
        if length in ("shoulder", "long"):
            return "long_locs_light" if colour in TIPS | LIGHT else "long_locs"
        return "medium_locs"
    if kind == "twists":
        return "medium_locs" if length == "jaw" else "twists"
    if kind == "afro":
        return "none" if length == "short" else "afro"
    if kind == "braids":
        return "none" if length == "ear" else "long_locs" if length == "long" else "braids"
    if kind == "cornrows":
        return "braids" if length == "neck" else "none"
    if kind == "bun":
        return "bun"
    if kind == "mullet":
        return "none" if length == "ear" else "mullet_blond" if colour in LIGHT else "mullet_brown"
    if kind in ("straight", "wavy", "curly") and length in ("shoulder", "long", "neck", "back_tied"):
        return long_hair(colour, kind)
    return "none"


def main() -> int:
    table, roster, out = sys.argv[1:4]
    checked = json.loads(Path(sys.argv[4]).read_text(encoding="utf-8")) if len(sys.argv) > 4 else {}
    people = json.loads(Path(roster).read_text(encoding="utf-8"))
    by_photo, by_name = defaultdict(list), defaultdict(list)
    for p in people:
        by_photo[int(p["photo"] or 0)].append(p)
        by_name[(p["first"], p["last"], p["pos"])].append(p)
    rows, lost, clashes, shared = [], [], [], []
    for r in csv.DictReader(Path(table).open(encoding="utf-8")):
        found = [p for p in by_photo[int(r["photo"])] if (p["first"], p["last"]) == (r["first"], r["last"])]
        found = found or by_name[(r["first"], r["last"], r["pos"])]
        if len(found) != 1:
            (lost if not found else clashes).append(f"{r['first']} {r['last']}")
            continue
        p = found[0]
        today = int(r["style_now"])
        style, why = checked.pop(f"{p['pool']}:{p['index']}", (style_for(r), ""))
        if style == "keep":
            continue
        if style == "none" and int(r["dreads_now"]):
            style = "no_model"
        if style == KEY[today]:
            continue
        if len(by_photo[int(r["photo"])]) > 1:  # one head for several players: a new head there would be the wrong face
            shared.append(f"{r['first']} {r['last']}")
            continue
        rows.append({**({"checked": why} if why else {}), "pool": p["pool"], "index": p["index"], "first": r["first"], "last": r["last"], "team": r["team"],
                     "pos": r["pos"], "depth": p["depth"], "photo": int(r["photo"]), "needs_head": True,
                     "today": KEY[today], "style": style,
                     "seen": " ".join(x for x in (r["type"], r["length"], r["colour"], r["note"]) if x),
                     "source": p["url"]})
    rows.sort(key=lambda x: (x["pool"], x["index"]))
    if checked:
        raise SystemExit(f"corrections for players who are not in the list: {sorted(checked)}")
    known = set(KEY.values()) | set(WAITING)
    bad = [x for x in rows if x["style"] not in known or not x["source"]]
    if bad:
        raise SystemExit(f"rows without a known style or a source: {[(x['first'], x['last'], x['style']) for x in bad]}")
    Path(out).write_text(json.dumps({"schema": SCHEMA, "waiting": list(WAITING), "rows": rows}, indent=1) + "\n",
                         encoding="utf-8")
    print(len(rows), "changes;", "not in the roster:", lost, "; twice:", clashes, "; left out, head shared with others:", shared)
    for key, n in Counter(x["style"] for x in rows).most_common():
        print(f"  {key:18} {n:4}  from", dict(Counter(x["today"] for x in rows if x["style"] == key)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
