"""Single clear mistakes in the dated roster, fixed on the finished document.

Usage: DOCUMENT CORRECTIONS.json OUT [TONES.json]
A correction: {index, first, last, why, position (record code), chart_order (0 = starter), ratings {name: 0..99}}.
jersey (a new number) is optional too. A position or chart_order given renumbers the club's two depth charts and keeps everybody else's order.
"""
import json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from mod_editor.core import nfl2k5_roster_refresh as writer  # noqa: E402


def renumber(rows, members):
    for order, i in enumerate(members):
        rows[i]["fields"]["depth_rank"], rows[i]["fields"]["depth_side"] = writer.native_depth_pair(order)


def neutral(node):
    """A shipped document names nobody but players: a dated ruling keeps its words, not who gave it, and a source file keeps its name (its checksum identifies it),
    not this machine's folders."""
    if isinstance(node, dict):
        return {neutral(k): neutral(v) for k, v in node.items()}
    if isinstance(node, list):
        return [neutral(v) for v in node]
    if not isinstance(node, str):
        return node
    if node.startswith(("/home/", "/media/")):
        return Path(node).name
    if node == "Mcleod":   # the league's spelling; the game prints the small c only for "McLeod"
        return "McLeod"
    return re.sub(r"\b[A-Z][a-z]+ (?=12/22: )", "", node)


def apply(document, corrections):
    plan = document["roster_refresh"]
    rows = {r["index"]: r for r in plan["players"]}
    entries = {(e["pool"], e["index"]): e for e in document["final_ratings"]}
    for fix in corrections:
        i = fix["index"]
        row = rows[i]
        assert (row["first"], row["last"]) == (fix["first"], fix["last"]), fix
        new = fix.get("position")
        if new is not None and (row["fields"]["position"] != new or "chart_order" in fix):
            team = next(t for t in plan["teams"] if i in t["active"] + t["reserves"])
            club = [x for x in team["active"] + team["reserves"] if x != i and x in rows]

            def chain(position):
                return sorted((x for x in club if rows[x]["fields"].get("position") == position),
                              key=lambda x: (rows[x]["fields"].get("depth_rank", 7),
                                             rows[x]["fields"].get("depth_side", 7), x))

            left, joined = chain(row["fields"]["position"]), chain(new)
            if row["fields"]["position"] == new:
                left = []
            row["fields"]["position"] = new
            joined.insert(fix.get("chart_order", len(joined)), i)
            renumber(rows, left)
            renumber(rows, joined)
        if fix.get("jersey") is not None:
            row["fields"]["jersey"] = fix["jersey"]
        if fix.get("ratings"):
            entries["primary", i]["values"].update(fix["ratings"])
    return neutral(document)


def set_tones(document, tones):
    """Photo-checked skin tones: named on the man's dated row, which the roster writer applies last."""
    rows = {r["index"]: r for r in document["roster_refresh"]["players"]}
    for tone in tones:
        row = rows.get(tone["index"])
        if row is None:
            document["roster_refresh"].setdefault("photo_tones", []).append(
                {k: tone[k] for k in ("first", "last", "born", "skin")})
            continue
        assert (row["first"], row["last"]) == (tone["first"], tone["last"]), tone
        row["photo_tone"] = tone["skin"]
    return document


def set_face_masks(document, data, edition):
    """Photo face masks for one edition ("128" or "64": their backups are numbered differently)."""
    document["roster_refresh"]["face_masks"] = {"new_shapes": data["new_shapes"], "rows": data[edition]}
    return document


def main():
    source, fixes, out = sys.argv[1:4]
    tones = sys.argv[4:5]
    document = apply(json.loads(Path(source).read_text()), json.loads(Path(fixes).read_text()))
    for path in tones:
        set_tones(document, json.loads(Path(path).read_text()))
    Path(out).write_text(json.dumps(document, indent=1) + "\n")


if __name__ == "__main__":
    main()
