"""Real Player Card portraits for the created real free agents (job b779-pt1; 2026-10-28).

The free agents had no pictures. They and the coaches get their real ones, and only where the picture is
surely the right man.

Cause
-----
The created real free agents (the dated pool, the 533 depth players, Colin Kaepernick) carry a no-photo selector in
the player record's portrait id (+0x06: 22324.., 21696.. or, for the 90 players the dated refresh creates, 7100).
No portrait slot exists under those names, so the Player Card draws the stock ``nophoto`` silhouette.

What this module ships
----------------------
* ``data/nfl2k5_real_portraits/``: the official NFL.com headshot of every accepted player, cropped to the retail
  portrait framing (eye line at y = 48, eye to mouth 30 px of 128, transparent cutout, soft alpha) and reduced to the
  game's own 128 x 128 P8 format (256 RGBA palette entries).  The pictures are the real photographs, not paintings or
  renders; the original files are never stored (``portraits.json`` keeps each source URL, size and sha256).
* The portraits ride the rookie-faces record: ``Portrai2.iff`` / ``portrai2.cdf`` already hold every retail slot plus
  the rookie bank, and ``nfl2k5_rookie_faces.apply_to_image(extra_faces=...)`` adds more.  This module's faces take the
  ids from ``ID_BASE`` on (30000..31999 reserved; gaps are fine, b81 #64's five sit at 31500), far above every retail,
  coach, alien (1947) and rookie-bank id (1000..21695) and well below 32768 and the 65535 limit of the record's u16.
* After the last roster writer, :func:`apply_assignments` writes each player's id into the main roster (record
  +0x06, two bytes, nothing else), matching him by first name, surname and birth month/day (not by slot, so a
  capacity growth that moves records cannot misdirect a face) and only when his record still holds the no-photo
  selector, so a portrait a user or another option gave him is never replaced.

b780-b9 (D12, the v0.8 known issue "a free agent signed into a different record keeps that record's photo (often NO
PHOTO)"): pt1 listed its targets from the free-agent list and the 90 refresh-created records, so a created real player
who had left that list (signed, or unattached: the 69 orphans among them) stayed on the no-photo selector.  The v0.8
roster holds 49 such real, named players (Andre James, Eric Kendricks, Jake Haener, Marte Mapu, Deuce Vaughn ...);
they now ride the same pipeline (group ``created_player``, ids 30946..30994).  The assignment never looked at
free-agent membership or the record's slot, only at name, birth month/day and a no-photo selector, so the manifest
alone was missing.  Four named real players keep NO PHOTO because no official headshot exists for them (Ron Stone,
D.J. Miller, Kyon Barrs, Tra Fluellen).

b780 rst2 (Q41, Q46): the 119 real players the dated refresh now creates for the 11/03 active rosters, and Brett Thorson
(MIN) and Hezekiah Masses (LV), whose records showed a stock portrait of another man, ride the same pipeline
(tools/b780/rst2_headshots.py: ids 30995..31115, a fifth atlas pair faces_04, group ``roster_player``). The window
grows to 30000..31199 for them; the game's portrait id is a u16 and every other id family sits below 30000 or above 31200.

Without the rookie-faces option the slots are not written and the cards stay on ``nophoto`` exactly as before.
A rejected player (no photo, placeholder, obscured, wrong person) keeps the no-photo card rather than a wrong face.
"""
from __future__ import annotations

import hashlib
import io
import json
import struct
from pathlib import Path
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[2]
OWNER = "nfl2k5_real_portraits"
DATA_DIR = ROOT / "data" / "nfl2k5_real_portraits"
MANIFEST = DATA_DIR / "portraits.json"
SCHEMA = "nfl2k5.real_portraits.v1"
ID_BASE = 30000
ID_LIMIT = 32000                     # reserved window 30000..31999 (b81 RO3: 30000..31199 filled at 31199; u16 + UTF-16LE "%04d" 16-byte stack buffer safe through 31999)
NO_PHOTO_REFRESH = 7100              # the dated refresh's created players
CLASSIC_GROUP = "classic_player"     # b81 #64: a man of a classic team only (the Seamen's 2006 rookies)
NO_PHOTO_FLOOR = 21696               # every free-agent selector (21696..23086 on v0.7)
PHOTO_FIELD = 0x06                   # record +0x06, u16


class RealPortraitsError(ValueError):
    pass


def require(ok: bool, message: str) -> None:
    if not ok:
        raise RealPortraitsError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _key(text: str) -> str:
    from . import nfl2k5_roster_records as rr  # noqa: PLC0415
    return "".join(c for c in rr.commentary_surname(text).lower() if c.isalnum())


def _first_key(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalnum())


# ------------------------------------------------------------------------------------------------ data
def load_manifest(path: Path | None = None) -> dict[str, Any]:
    doc = json.loads(Path(path or MANIFEST).read_text(encoding="utf-8"))
    require(doc.get("schema") == SCHEMA, "unknown real portraits manifest")
    rows = doc["portraits"]
    ids = [r["id"] for r in rows]
    require(len(ids) == len(set(ids)), "duplicate portrait ids")
    require(all(ID_BASE <= i < ID_LIMIT for i in ids), f"portrait ids must stay in {ID_BASE}..{ID_LIMIT - 1}")
    gsis = [r["gsis_id"] for r in rows]
    require(len(gsis) == len(set(gsis)), "a player has two portraits")
    for row in doc.get("wrong_faces", ()):   # the man may be listed above too: the stock id goes, then his own card lands
        require(0 < row["photo_id"] < ID_BASE and not _selector(row["photo_id"]) and row.get("shows"), "a wrong-face row must name a stock portrait and whose face it is")
    return doc


def portrait_ids(doc: Mapping[str, Any] | None = None) -> list[int]:
    return [r["id"] for r in (doc or load_manifest())["portraits"]]


def faces(doc: Mapping[str, Any] | None = None) -> list[tuple[int, tuple[bytes, bytes]]]:
    """[(portrait id, (128 x 128 palette indices, 1024-byte RGBA palette))] for ``rookie_faces.apply_to_image``'s
    ``extra_faces``: the second element is a tuple, which tells the portrait writer the face is already P8."""
    from PIL import Image  # noqa: PLC0415
    doc = doc or load_manifest()
    files = {}
    for sheet in doc["atlases"]:
        data = (DATA_DIR / sheet["file"]).read_bytes()
        require(sha(data) == sheet["sha256"], f"{sheet['file']} does not match its pin")
        files[sheet["file"]] = Image.open(io.BytesIO(data))
    out = []
    for row in doc["portraits"]:
        index = files[row["atlas"]]
        palette = files[row["atlas"][:-4] + "_pal.png"]
        require(index.mode == "L" and palette.mode == "RGBA", "a portrait atlas has the wrong mode")
        col, line = row["cell"]
        cell = index.crop((col * 128, line * 128, col * 128 + 128, line * 128 + 128)).tobytes()
        pal = palette.crop((0, line * 16 + col, 256, line * 16 + col + 1)).tobytes()
        out.append((row["id"], (cell, pal)))
    return out


# ------------------------------------------------------------------------------------------------ roster
def _selector(photo: int) -> bool:
    return photo == NO_PHOTO_REFRESH or photo >= NO_PHOTO_FLOOR


def plan_assignments(document, doc: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Which listed players the main roster holds and the id each gets. A name that matches nobody is ``missing``
    (a later roster growth or a user's own league); two matches are ``ambiguous`` and skipped; a record that already
    holds a real portrait id is ``kept``. A ``classic_player`` never joins the main roster (his classic team's own roster
    names his id), so he is in none of these lists."""
    doc = doc or load_manifest()
    index: dict[tuple[str, str, int, int], list] = {}
    for p in document.players:
        if p.pool != "primary":
            continue
        rec = p.record
        index.setdefault((_first_key(p.first), _key(p.last), int(rec.get("birth_month") or 0),
                          int(rec.get("birth_day") or 0)), []).append(p)
    writes, missing, ambiguous, kept = [], [], [], []
    # b780 roster1: a real player who still holds the stock portrait of the record he took over shows another man's
    # face (Kage Casey, DEN, wears 2661, DaVon Hamilton's headshot; Brett Thorson, MIN, Darren Bennett's 2004
    # portrait). Such a record goes to the no-photo selector, matched by name, birth day AND that exact stock id,
    # so a user's own league or a record a user re-pictured is never touched; a listed real portrait still wins.
    resets = {}
    for row in doc.get("wrong_faces", ()):
        found = index.get((_first_key(row["first"]), _key(row["last"]), row["birth_month"], row["birth_day"]), [])
        if len(found) == 1 and int(found[0].record.values["photo_id"]) == row["photo_id"]:
            resets[found[0].offset] = f"{row['first']} {row['last']}"
    for row in doc["portraits"]:
        if row.get("group") == CLASSIC_GROUP:
            continue
        name = f"{row['first']} {row['last']}"
        found = index.get((_first_key(row["first"]), _key(row["last"]), row["birth_month"], row["birth_day"]), [])
        if not found:
            missing.append(name)
        elif len(found) > 1:
            ambiguous.append(name)
        else:
            player = found[0]
            current = NO_PHOTO_REFRESH if player.offset in resets else int(player.record.values["photo_id"])
            if current == row["id"]:
                kept.append(name)
            elif not _selector(current):
                kept.append(name)
            else:
                resets.pop(player.offset, None)
                writes.append((player.offset + PHOTO_FIELD, row["id"], name))
    writes.extend((offset + PHOTO_FIELD, NO_PHOTO_REFRESH, name) for offset, name in resets.items())
    return {"writes": writes, "missing": missing, "ambiguous": ambiguous, "kept": kept, "listed": len(doc["portraits"]),
            "no_photo": sorted(resets.values())}


def prepare(path: Path | str) -> list[tuple[int, tuple[bytes, bytes]]]:
    """The faces to add (read only): for the players the image's main roster actually holds, so a user's own league that
    lacks them gets no unused slots, and for every listed id a roster on the image already names (b81 #64: the classic
    teams, and a roster that ships with its ids set; before that such a card stayed empty)."""
    from . import nfl2k5_rookie_faces as rookies, nfl2k5_roster_records as rr  # noqa: PLC0415
    doc = load_manifest()
    with rr._outer_image()(str(path), writable=False) as archive:
        entry = rr._entry(archive)
        resource = archive.read(entry.virtual_offset, entry.size)
    document = rr.RosterDocument(resource[rr.RESOURCE_HEADER_SIZE:], base=0, source="image",
                                 resource_header=resource[:rr.RESOURCE_HEADER_SIZE])
    plan = plan_assignments(document, doc)
    wanted = {pid for _off, pid, _name in plan["writes"]} | rookies.roster_photo_ids(path)
    return [(pid, face) for pid, face in faces(doc) if pid in wanted]


def apply_assignments(path: Path | str) -> dict[str, Any]:
    """Write the portrait ids into the image's main roster (record +0x06 only)."""
    from . import nfl2k5_roster_records as rr  # noqa: PLC0415
    with rr._outer_image()(str(path), writable=True) as archive:
        entry = rr._entry(archive)
        resource = archive.read(entry.virtual_offset, entry.size)
        document = rr.RosterDocument(resource[rr.RESOURCE_HEADER_SIZE:], base=0, source="image",
                                     resource_header=resource[:rr.RESOURCE_HEADER_SIZE])
        plan = plan_assignments(document)
        base = entry.virtual_offset + rr.RESOURCE_HEADER_SIZE
        for offset, pid, _name in plan["writes"]:
            require(archive.write(base + offset, struct.pack("<H", pid)) == 2, "short portrait id write")
        after = archive.read(entry.virtual_offset, entry.size)
        allowed = {rr.RESOURCE_HEADER_SIZE + off + k for off, _pid, _n in plan["writes"] for k in (0, 1)}
        changed = [i for i in range(len(after)) if after[i] != resource[i]]
        require(set(changed) <= allowed, "a portrait id write touched a byte other than record +0x06")
    return {"status": "applied", "written": len(plan["writes"]), "listed": plan["listed"],
            "missing": len(plan["missing"]), "ambiguous": len(plan["ambiguous"]), "kept": len(plan["kept"]),
            # b81: the men by name, not only how many: a roster change can leave a listed headshot without its player
            "missing_names": sorted(plan["missing"]), "ambiguous_names": sorted(plan["ambiguous"]),
            "no_photo": plan["no_photo"]}


def _main_roster(archive):
    from . import nfl2k5_roster_records as rr  # noqa: PLC0415
    entry = rr._entry(archive)
    resource = archive.read(entry.virtual_offset, entry.size)
    return entry, rr.RosterDocument(resource[rr.RESOURCE_HEADER_SIZE:], base=0, source="image", resource_header=resource[:rr.RESOURCE_HEADER_SIZE])


def _slots(archive):
    """(reader, place): portrait id -> the bytes of its slot in the disc's own portrait bank (None: it has no such slot), and where it lies."""
    from . import nfl2k5_rookie_faces as rookies  # noqa: PLC0415
    record, bank = rookies._outer(archive, rookies.RETAIL_RECORD_NAME), rookies._outer(archive, rookies.RETAIL_CDF_NAME)
    require(record is not None and bank is not None, "the image has no Portrait.iff / portrait.cdf")
    count, size, hashes = rookies.parse_record(archive.read(record.virtual_offset, record.size))
    require(count * size <= bank.size, "the portrait bank is shorter than its record says")
    place = {value: index for index, value in enumerate(hashes)}

    def read(photo: int) -> bytes | None:
        index = place.get(rookies.member_hash(f"{photo:04d}"))
        return None if index is None else archive.read(bank.virtual_offset + index * size, size)
    return read, lambda photo: bank.virtual_offset + place[rookies.member_hash(f"{photo:04d}")] * size


def _person(player) -> tuple[str, str, int, int]:
    return (_first_key(player.first), _key(player.last), int(player.record.get("birth_month") or 0), int(player.record.get("birth_day") or 0))


def borrowed(document, slots, original, original_slots) -> dict[int, dict]:
    """photo id -> {(first, last, month, day): name} of every man of the main roster whose card would show somebody else: his slot holds
    the picture of the source disc, and there it is not his (many slots belong to nobody of the source's roster; they are men too)."""
    owners: dict[int, set] = {}
    for player in original.players:
        if player.pool == "primary":
            owners.setdefault(int(player.record.values["photo_id"]), set()).add(_person(player))
    out: dict[int, dict] = {}
    for player in document.players:
        photo = int(player.record.values["photo_id"])
        if player.pool == "primary" and not _selector(photo) and _person(player) not in owners.get(photo, ()):
            out.setdefault(photo, {})[_person(player)] = f"{player.first} {player.last}"
    for photo in sorted(out):
        now = slots(photo)
        if now is None or now != original_slots(photo):
            del out[photo]
    return out


def replace_borrowed(path: Path | str, source: Path | str, *, write: bool = True) -> dict[str, Any]:
    """The 2026 roster keeps the stock portrait ids and the league artwork paints the right men into those slots. A disc with the roster
    and without that artwork showed another man's 2004 photo under the name (Dexter Lawrence, SportsCenter, 12/26), and the full disc did
    for two men the artwork has no picture of. Such a slot gets the man's own headshot if this module has one, else the disc's own no-photo
    picture. The id in the record stays: the game finds his face on the field by it too.

    Call it after the league artwork and the last roster writer, before nfl2k5_rookie_faces copies the bank; ``source`` is the disc the
    build started from. A disc that has the copied bank already is left as it is."""
    from . import nfl2k5_modern_coaches as coaches, nfl2k5_roster_records as rr, nfl2k5_rookie_faces as rookies  # noqa: PLC0415
    doc = load_manifest()
    with rr._outer_image()(str(source), writable=False) as before, rr._outer_image()(str(path), writable=write) as archive:
        if rookies._outer(archive, rookies.RECORD_NAME) is not None:
            return {"status": "bank_already_copied", "own_photo": [], "no_photo": 0}
        read, place = _slots(archive)
        men = borrowed(_main_roster(archive)[1], read, _main_roster(before)[1], _slots(before)[0])
        listed = {(_first_key(row["first"]), _key(row["last"]), row["birth_month"], row["birth_day"]): row["id"]
                  for row in doc["portraits"] if row.get("group") != CLASSIC_GROUP}
        ids = {photo: listed[next(iter(people))] for photo, people in men.items() if len(people) == 1 and next(iter(people)) in listed}
        pictures = {pid: face for pid, face in faces(doc) if pid in set(ids.values())} if ids else {}
        for photo in men if write else ():
            slot = read(photo)
            if photo in ids:
                new = rookies.make_slot(slot, f"{photo:04d}", *pictures[ids[photo]])
            else:
                new = coaches.fallback_portrait_span(archive, slot[:rookies.SPAN])
                new += slot[len(new):]
            require(len(new) == len(slot) and archive.write(place(photo), new) == len(new) and read(photo) == new, f"portrait {photo:04d} did not read back")
    own = sorted(name for photo in ids for name in men[photo].values())
    none = sum(len(people) for photo, people in men.items() if photo not in ids)
    out: dict[str, Any] = {"status": "applied" if men else "nothing_to_do", "slots": len(men), "own_photo": own, "no_photo": none}
    if none:
        out["user_notes"] = [f"{none:,} players show no photo, because the SOFTDRINK league artwork with their photos is not on this disc. "
                             "Without this they would show another player's old photo."]
    return out


def roster_status(resource: bytes, doc: Mapping[str, Any] | None = None) -> dict[str, Any]:
    from . import nfl2k5_roster_records as rr  # noqa: PLC0415
    document = rr.RosterDocument(resource[rr.RESOURCE_HEADER_SIZE:], base=0, source="image",
                                 resource_header=resource[:rr.RESOURCE_HEADER_SIZE])
    plan = plan_assignments(document, doc)
    return {"pending": len(plan["writes"]), "missing": len(plan["missing"]), "listed": plan["listed"]}
