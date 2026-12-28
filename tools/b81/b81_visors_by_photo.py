#!/usr/bin/env python3
"""Put the visors read from photos of this season into the 2026 gear: the readings of b81_face_masks_by_photo_20261224.json go into
the gear table (data/nfl2k5_player_gear_2026/changes.csv), and from it into the edits file the build writes, with its checksum.

    python3 tools/b81/b81_visors_by_photo.py ROSTER_128.body ROSTER_64.body [--check]

Run it after the face masks, on the final roster, as often as that changes: its own rows are made anew each time, a man is found by
name and birthday, and every gear row of the table gets the place its man has now.
Only certain readings of photos from August 2026 on count. A visor the table already has from another photo stays (differences are
printed). The list says that a man wears a visor, not how dark it is: a dark one needs two games and is never taken from here, and one
the roster has stays when the photo shows a visor. The rosters themselves are only read.
--check changes nothing and ends with 1 when something would change."""
import csv
import hashlib
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_player_gear as step  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402
from tools import nfl2k5_player_gear_2026 as gear  # noqa: E402

PHOTOS = ROOT / "tools/b81/b81_face_masks_by_photo_20261224.json"
PIN = ROOT / "packaging/nfl2k5_modern_art_pngs.json"
PIN_LINE = re.compile(r'("data/nfl2k5_player_gear_2026_roster_edits.json": ")[0-9a-f]{64}')
SEASON = "2026-08"
MARK = "visor list, one photo of "
WORDS = {"none": (0, "no visor"), "clear": (1, "clear visor")}
VISOR = "face_shield"


def person(p):
    return (p.first, p.last, p.record.birth_year, p.record.values["birth_month"], p.record.values["birth_day"])


def move_rows(rows, document):
    """Every row at the place its man has in this roster; how many moved."""
    moved = 0
    for row, player in step._find(document, rows):
        if player is not None and (player.pool, player.index) != (row["pool"], int(row["index"])):
            row["pool"], row["index"] = player.pool, str(player.index)
            moved += 1
    return moved


def visor_rows(rows, players, men):
    """New table rows for the readings that change a visor: (rows, notes)."""
    here, listed = {}, {(r["pool"], int(r["index"])): r for r in rows if r["field"] == VISOR and r["status"] in gear.USED}
    for p in players:
        here.setdefault(person(p), []).append(p)
    new, notes = [], []
    for man in men:
        name = f'{man["club"]} {man["first"]} {man["last"]}'
        if not man["sure"] or man["date"] < SEASON or man["visor"] not in WORDS:
            continue
        found = here.get((man["first"], man["last"], *man["born"]), [])
        if len(found) != 1:
            notes.append(f"{name}: {len(found)} records")
            continue
        p, (value, words) = found[0], WORDS[man["visor"]]
        other = listed.get((p.pool, p.index))
        if other is not None:
            if int(other["new"]) != value:
                notes.append(f'{name}: {words} on {man["date"]}, but the table has "{other["reason"]}", which stays')
        elif value and p.record.get(VISOR):
            if p.record.get(VISOR) != value:
                notes.append(f'{name}: has a dark visor, the photo of {man["date"]} shows a visor, it stays dark')
        elif p.record.get(VISOR) != value:
            photo = man["photo"].split("?")[0].rstrip("/").rsplit("/", 1)[-1].rsplit(".", 1)[0].replace(" ", "_")
            new.append(dict(team=man["club"], jersey=str(p.record.get("jersey")), pool=p.pool, index=str(p.index), first=p.first,
                            last=p.last, field=VISOR, old=str(p.record.get(VISOR)), new=str(value), games_seen="1",
                            status="single", reason=f'{words}, {MARK}{man["date"]}', photos=photo))
    return new, notes


def misses(body, pieces, new, men):
    """What the build's gear step does not do right on this roster with the edits file on disk. Empty is good."""
    before, out = rr.RosterDocument(body), step.apply_body(body, pieces)
    after = {(p.pool, p.index): p for p in rr.RosterDocument(out[0]).players}
    birthday = {(m["first"], m["last"]): tuple(m["born"]) for m in men}
    want = {(r["first"], r["last"], *birthday[r["first"], r["last"]]): int(r["new"]) for r in new}
    bad, reached = [], 0
    for p in before.players:
        now = after[p.pool, p.index].record
        if person(p) in want:
            reached += now.get(VISOR) == want[person(p)]
            if now.get(VISOR) != want[person(p)]:
                bad.append(f"{p.display}: visor {now.get(VISOR)}")
        if now.values["face_mask"] != p.record.values["face_mask"]:
            bad.append(f"{p.display}: his face mask changed")
    return bad, reached, out[1]


def main(argv):
    check = "--check" in argv
    bodies = [Path(a).read_bytes() for a in argv if a != "--check"]
    if len(bodies) != 2:
        raise SystemExit(__doc__)
    men = json.loads(PHOTOS.read_text(encoding="utf-8"))["men"]
    document = rr.RosterDocument(bodies[0])
    with gear.SOURCE.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields, rows = reader.fieldnames, [r for r in reader if MARK not in r["reason"]]
    moved = move_rows(rows, document)
    new, notes = visor_rows(rows, document.players, men)
    table = io.StringIO(newline="")
    writer = csv.DictWriter(table, fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows + sorted(new, key=lambda r: (r["pool"], int(r["index"]))))
    files = {gear.SOURCE: table.getvalue()}
    old = {path: path.read_text(encoding="utf-8") for path in (gear.SOURCE, gear.OUTPUT, PIN)}
    scratch = gear.SOURCE.with_suffix(".new")
    try:
        scratch.write_text(files[gear.SOURCE], encoding="utf-8", newline="")
        files[gear.OUTPUT] = json.dumps(gear.build(scratch), indent=1, ensure_ascii=False) + "\n"
    finally:
        scratch.unlink(missing_ok=True)
    digest = hashlib.sha256(files[gear.OUTPUT].encode()).hexdigest()
    files[PIN], count = PIN_LINE.subn(lambda m: m[1] + digest, old[PIN])
    assert count == 1, count
    stale = [path for path in files if files[path] != old[path]]
    print("readings", len(men), "new visor rows", len(new), {f'{r["old"]} to {r["new"]}': sum((q["old"], q["new"]) == (r["old"], r["new"]) for q in new) for r in new},
          "table rows moved", moved)
    for note in notes:
        print("  ", note)
    if not check:
        for path in stale:
            path.write_text(files[path], encoding="utf-8", newline="")
    print("files to change" if check else "files changed", [str(path.relative_to(ROOT)) for path in stale])
    if check and stale:
        return 1
    failed = 0
    for edition, body in zip(("128", "64"), bodies):
        bad, reached, receipt = misses(body, edition == "128", new, men)
        print(edition, "gear step", receipt["status"], "visors reached", reached, "of", len(new), "kept as somebody's choice", receipt["kept"],
              "misses", len(bad), bad[:10])
        failed += bool(bad) or receipt["status"] != "applied" or edition == "128" and (reached != len(new) or bool(receipt["kept"]))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
