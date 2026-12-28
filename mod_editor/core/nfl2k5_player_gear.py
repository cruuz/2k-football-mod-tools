"""The photographed 2026 gear in the main roster of a build (beta 81), and no bare arms where a build cannot draw it.

``data/nfl2k5_player_gear_2026_roster_edits.json`` lists what the players wear in 2026 (visor, sleeves per arm, gloves, wrist and
elbow bands, neck roll), each with the value the roster had before and the photos. The build writes it after every other
roster writer, on the 2026 league roster only:

* a player is found by his place and his name, or, where a smaller roster moved him, by his name if just one player in the
  league has it;
* a field that holds neither the earlier value nor the new one was somebody's own choice and stays; the sleeve fields
  count as one choice;
* sleeves per arm and plain white gloves (record byte +0x0E) need the pieces and code of ``nfl2k5_equipment_pieces``. A
  build without them (64 MB, or hair styles off) gives a man with sleeves on both arms the nearest old sleeve and leaves
  the old Sleeves field of a man with one sleeve as it was. A choice that is already
  in its roster, for example from the Players page, becomes the nearest old sleeve on both arms: never a bare arm.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from . import nfl2k5_roster_records as rr

ROOT = Path(__file__).resolve().parents[2]
EDITS_PATH = ROOT / "data" / "nfl2k5_player_gear_2026_roster_edits.json"
LEAGUE_FLOOR = 0.9            # the main roster must hold at least this share of the listed players by name
ARM_BYTE = 0x0E
ARM_FIELDS = ("left_arm_sleeve", "right_arm_sleeve", "arm_sleeve_colour")
SLEEVE_GROUP = ("sleeves", *ARM_FIELDS)
DRAWN = (*ARM_FIELDS, "white_gloves")          # nothing shows these without the equipment pieces
#: arm_sleeve_colour to the old field (0 none, 1 white, 2 black, 3 team), for a build without the pieces
OLD_SLEEVE = (3, 1, 2, 3, 2, 1, 3, 3)


class PlayerGearError(ValueError):
    """The 2026 gear did not reach the roster of the build."""


def require(condition: object, message: str) -> None:
    if not condition:
        raise PlayerGearError(message)


def load() -> list[dict[str, Any]]:
    return json.loads(EDITS_PATH.read_text(encoding="utf-8"))["edits"]


def _find(document, rows: Sequence[Mapping[str, Any]]) -> list[tuple[Mapping[str, Any], Any]]:
    placed = {(p.pool, p.index): p for p in document.players}
    named: dict[tuple[str, str], list[Any]] = {}
    for p in document.players:
        if p.pool == "primary" and (document.club_of(p) is not None or document.is_free_agent(p)):
            named.setdefault((p.first, p.last), []).append(p)
    out = []
    for row in rows:
        name = (row["first"], row["last"])
        player = placed.get((row["pool"], int(row["index"])))
        if player is None or (player.first, player.last) != name:
            same = named.get(name, [])
            player = same[0] if len(same) == 1 else None
        out.append((row, player))
    return out


def plan(document, pieces: bool, rows: Sequence[Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """What each listed player gets: ``players`` = (player, {field: value}, already there), the rest as counts and names."""
    rows = load() if rows is None else rows
    players, missing, kept, undrawn = [], [], [], 0
    for row, player in _find(document, rows):
        name = f"{row['first']} {row['last']}"
        if player is None:
            missing.append(name)
            continue
        want, was = dict(row["research"]["set"]), row["research"]["was"]
        if not pieces and any(want.get(f) for f in DRAWN):
            undrawn += 1
            if any(want.get(f) for f in ARM_FIELDS):
                both = want.get("left_arm_sleeve") and want.get("right_arm_sleeve")
                colour = want.get("arm_sleeve_colour", 0)
                want = {f: v for f, v in want.items() if f not in SLEEVE_GROUP}       # one arm: his old sleeves stay
                if both:
                    want["sleeves"] = OLD_SLEEVE[colour]
            want.pop("white_gloves", None)
        own = {f for f, value in want.items() if player.record.get(f) not in (value, was.get(f, 0))}
        if own & set(SLEEVE_GROUP):
            own |= set(SLEEVE_GROUP) & set(want)
        kept += [f"{name}: {f}" for f in sorted(own)]
        want = {f: v for f, v in want.items() if f not in own}
        players.append((player, want, all(player.record.get(f) == v for f, v in want.items())))
    found = len(rows) - len(missing)
    return {"players": players, "missing": missing, "kept": kept, "undrawn": undrawn, "listed": len(rows), "matched": found,
            "league": found >= LEAGUE_FLOOR * len(rows)}


def _write(data: bytearray, player, fields: Iterable[tuple[str, int]]) -> None:
    for field, value in fields:
        player.record.set(field, value)
    data[player.offset:player.offset + rr.PLAYER_SIZE] = player.record.encode()


def apply_body(body: bytes, pieces: bool) -> tuple[bytes, dict[str, Any]]:
    """The main roster with the 2026 gear, same length, and what happened."""
    document, data = rr.RosterDocument(body), bytearray(body)
    replaced = []
    if not pieces:
        for player in document.players:
            record = player.record
            if not any(record.get(f) for f in DRAWN):
                continue
            sleeve = OLD_SLEEVE[record.get("arm_sleeve_colour")] if record.get("left_arm_sleeve") or record.get("right_arm_sleeve") else 0
            old = record.get("sleeves")
            _write(data, player, [(f, 0) for f in DRAWN] + [("sleeves", old or sleeve)])
            replaced.append(player.display)
    todo = plan(document, pieces)
    receipt: dict[str, Any] = {
        "pieces": pieces, **{k: todo[k] for k in ("listed", "matched", "missing", "kept", "undrawn", "league")},
        "replaced_by_old_sleeves": replaced}
    if todo["league"]:
        written: Counter = Counter()
        for player, want, _there in todo["players"]:
            changed = [f for f, v in want.items() if player.record.get(f) != v]
            if changed:
                # the old field last: a sleeve per arm sets it to none
                _write(data, player, sorted(want.items(), key=lambda item: item[0] == "sleeves"))
                written.update(changed)
        receipt.update(status="applied", players=len(todo["players"]), fields=sum(len(w) for _p, w, _t in todo["players"]),
                       written=dict(sorted(written.items())))
    else:
        receipt.update(status="skipped", reason="the main roster is not the 2026 league roster this gear was photographed for")
    out = bytes(data)
    after = rr.RosterDocument(out)
    require([p.display for p in after.players if p.record.sleeves_twice] == [], "a player has the old sleeves and a sleeve per arm at once")
    check(after, receipt)
    return out, receipt


def check(document, receipt: Mapping[str, Any]) -> dict[str, int]:
    """Every listed value is in this roster, and nothing the build cannot draw. Raises PlayerGearError naming who lost what."""
    if not receipt["pieces"]:
        bare = [p.display for p in document.players if any(p.record.get(f) for f in DRAWN)]
        require(not bare, "sleeves per arm in a build that cannot draw them: " + ", ".join(bare[:8]))
    if receipt["status"] != "applied":
        return {"players": 0, "fields": 0}
    state = plan(document, receipt["pieces"])
    lost = [f"{p.display}: {f}" for p, want, there in state["players"] if not there for f, v in want.items() if p.record.get(f) != v]
    lost += sorted(set(state["kept"]) - set(receipt["kept"]))
    require(not lost, f"the 2026 gear of {len(lost)} fields is not in the finished roster: " + ", ".join(lost[:8]))
    fields = sum(len(want) for _p, want, _t in state["players"])
    require((len(state["players"]), fields) == (receipt["players"], receipt["fields"]), "players with 2026 gear left the finished roster")
    return {"players": len(state["players"]), "fields": fields}


def _resource(path: Path | str) -> bytes:
    with rr._outer_image()(Path(path), writable=False) as archive:
        entry = rr._entry(archive)
        return archive.read(entry.virtual_offset, entry.size)


def apply_to_image(path: Path | str, pieces: bool) -> dict[str, Any]:
    """Write the gear into the main roster of the disc copy at ``path``. Repeating it changes nothing."""
    with rr._outer_image()(Path(path), writable=True) as archive:
        entry = rr._entry(archive)
        before = archive.read(entry.virtual_offset, entry.size)
        body, receipt = apply_body(before[rr.RESOURCE_HEADER_SIZE:], pieces)
        after = before[:rr.RESOURCE_HEADER_SIZE] + body
        if after != before:
            require(archive.write(entry.virtual_offset, after) == len(after), "short write of the roster")
            require(archive.read(entry.virtual_offset, entry.size) == after, "the roster did not read back")
    return receipt


def verify_final(path: Path | str, receipt: Mapping[str, Any]) -> dict[str, int]:
    """The finished disc still carries what the build step wrote."""
    return check(rr.RosterDocument(_resource(path)[rr.RESOURCE_HEADER_SIZE:]), receipt)
