#!/usr/bin/env python3
"""Release gate for Player Card pictures on a FINISHED disc (read only). Exit 1 on any gap; there is no skip.

1. Every 12/22 roster card (portrait ids 31342..31410) whose man the disc's main roster holds is on his record and is a
   slot of the disc's portrait record. The 128 MB edition holds all 69 of them (--cards 69).
2. No man on a club is without a picture: no no-photo selector, and no real-portrait id that the disc has no slot for.
   This also catches a later trade or signing of a man who has none.

usage: b81_portrait_gate.py DISC --cards 69      (128 MB)
       b81_portrait_gate.py DISC                 (64 MB, or any other roster)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from mod_editor.core import nfl2k5_real_portraits as rp, nfl2k5_roster_records as rr, nfl2k5_rookie_faces as rf  # noqa: E402

CARDS = range(31342, 31411)
# No official headshot exists for these (NFL, ESPN and the club roster pages checked 12/22).
NO_PICTURE_EXISTS = frozenset({"Cam Newton", "Zander Horvath", "Clint Ratkovich", "Kyon Barrs", "Tra Fluellen"})


def without_picture(document, slots=None):
    """Club men with no picture. ``slots`` is the disc's portrait record hashes; None checks a roster body alone,
    where an id the manifest lists (now or after the build's assignment) counts as having one."""
    listed = set(rp.portrait_ids(rp.load_manifest()))
    assigned = {offset: pid for offset, pid, _name in rp.plan_assignments(document)["writes"]} if slots is None else {}
    out = []
    for club in range(32):
        for player in document.team_players(club):
            pid = assigned.get(player.offset + rp.PHOTO_FIELD, int(player.record.values["photo_id"]))
            name = f"{player.first} {player.last}"
            if pid >= rp.ID_BASE:
                have = pid in listed if slots is None else rf.member_hash(f"{pid:04d}") in slots
            else:
                have = not rp._selector(pid)
            if not have and name not in NO_PICTURE_EXISTS:
                out.append(f"{document.teams[club].abbreviation} {name} (id {pid})")
    return out


def check(disc, cards=None):
    doc = rp.load_manifest()
    with rf._archive_entries(disc) as archive:
        entry = rf._outer(archive, rf.RECORD_NAME)
        if entry is None:
            return [f"{disc}: no {rf.RECORD_NAME} on the disc"]
        slots = set(rf.parse_record(archive.read(entry.virtual_offset, entry.size))[2])
    document = rr.load_image(disc)
    held = {}
    for player in document.players:
        held.setdefault(int(player.record.values["photo_id"]), []).append(f"{player.first} {player.last}")
    missing = set(rp.plan_assignments(document, doc)["missing"])
    problems, shown = [], 0
    for row in doc["portraits"]:
        name, pid = f"{row['first']} {row['last']}", row["id"]
        if pid not in CARDS:
            continue
        if pid in held and rf.member_hash(f"{pid:04d}") in slots:
            shown += 1
        elif pid in held:
            problems.append(f"card {pid} {name}: named by the roster, not on the disc")
        elif name not in missing:
            problems.append(f"card {pid} {name}: on the roster without his card number")
    if cards is not None and shown != cards:
        problems.append(f"{shown} of the 12/22 cards shown, {cards} required")
    problems += [f"no picture: {line}" for line in without_picture(document, slots)]
    print(f"12/22 cards shown: {shown}")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("disc", type=Path)
    parser.add_argument("--cards", type=int)
    args = parser.parse_args(argv)
    if not args.disc.is_file():
        print(f"FAIL: no disc at {args.disc}")
        return 1
    problems = check(args.disc, args.cards)
    for line in problems:
        print("FAIL:", line)
    print("portrait gate:", "FAILED" if problems else "passed")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
