"""Majestic 13 on a built disc: the stadium row, the nine bundles, the menu picture and the clubs' end zones (beta 81).
EXPERIMENTAL.

Noah's choice (2026-12-10, "go with b"): Majestic 13 does not take over a Super Bowl site. One of the 39 fantasy rows
of the main roster becomes the venue, under an asset code of its own.

The row
-------
Stadium row 48 of the main roster is retail's "Alien Arena" (Roswell, NM): asset code ``s51``, which it shares with
Dragon Dome (row 58) and Firecracker Dome (row 68), stadium number 51 (the u32 at +0x7C), already roofed (+0x18 = 1),
artificial surface (+0x1C = 0) and with a dome's climate (seven temperatures of 70, no wind). No club calls it home:
only USER2, the second created-team slot, points at it. The row becomes:

* name and display name "Majestic 13", location "Outer Space", asset code ``s49``. Every new string has the length of
  the one it replaces ("Alien Arena", "Roswell, NM", "s51"), so each is written in place: no pointer and no other byte
  of the string pool moves. The secondary label ("51") and the stadium number stay;
* +0x04, the capacity: 150,000;
* the roof word, the surface word and the dome climate are written too, so a weather plan that changed them cannot
  leave Majestic 13 outdoors (they are retail's own values on a disc nothing changed).

Why ``s49``: the game builds a venue's bundle names from the row's code (``%s%c%c.iff``, 0x62C82); ``s49`` is free in
retail and in the mod; a code whose second character is ``4`` and whose third is not ``8`` makes the two clubs load
their neutral-site packages (0x62D68), which is what the glass field's end zones are built on; and the Crib's unlock
table (0xA97218) does not list it, so the venue shows in every stadium list. Dragon Dome and Firecracker Dome keep
``s51`` and its nine bundles; nothing of theirs changes.

What the stadium number 51 still decides: the menu picture (``stadium_s51``), Team Create's stadium list (51 is in
it) and two announcer lines recorded for Alien Arena, which nfl2k5_stadium_welcome and nfl2k5_stale_speech skip once
the row shows another name.

Who plays there by default: only a team the user creates in the second created-team slot
----------------------------------------------------------------------------------------
USER2 (team 33, the second created-team slot) keeps row 48 as its home, so it now points at Majestic 13. That was
checked against every way a team can sit in that slot (retail executable and the discs' files; 2026-12-10):

* a team the user CREATES there: Create a Team's new-team path (0x319E30) looks up the slot's current stadium NUMBER
  in its list of 67 numbers (0x3192B0, the list at 0x531B70) and selects the first row with that number (0x3191B0,
  0x3192E0), so Majestic 13 is preselected and the user can step to any other stadium (Dragon Dome is number 61,
  Firecracker Dome 71). This is the one flow that reaches it, and it is the intended one;
* a historic, Anniversary or classic team IMPORTED into the slot (Quick Game's away side, Create a Team's Load
  Historic Team, the Anniversary moments): the importer (0xC1030) calls 0xBFB60, which points the slot at the FIRST
  main-roster row whose asset CODE equals the code of the stadium record in the team's own file, and leaves the
  slot's pointer alone only when no row has that code. Every one-team file carries a club's code or ``s48``: the 75
  retail files s00 to s30, the 225 files of a full SOFTDRINK build s00 to s30 and s48; none carries s51 or s49, and
  every code has a row. So an imported team always goes to its own stadium, never to the slot's default, and the
  re-coding of row 48 moves no imported team (:func:`imported_team_stadiums` reads this off a disc; the tests pin it);
* the Anniversary moments name their venue by row index in the situation record; none uses row 48.

So USER2 is not repointed. If a team file ever carried a code no row has, the importer would leave that slot where
it was (for USER2 on a fresh boot: here), which is why the tests refuse such a file.

The bundles
-----------
Nine new archive entries ``s49dd.iff`` ... ``s49ns.iff``, appended to the archive's last pack like the Anniversary
aliases and the Super Bowl hosts (every existing bundle keeps its bytes). Their bytes are the nine bundles verified in
the game, rebuilt byte for byte by nfl2k5_majestic13_model from the user's own retail ``s44`` bundles and the authored
deltas in data/nfl2k5_majestic13 (pinned inputs and outputs).

The menu picture
----------------
Team Options and Team Select show ``stadium_s%02d`` of the row's stadium number from the STADIUM_SHOTS group:
``stadium_shots.iff`` is the index (count at +0x60, slot size at +0x64, sorted CRC-32 of the UTF-16LE names at +0x68)
and ``stadium_shots.cdf`` holds one fixed slot per picture, an uncompressed 256 x 128 palettised texture whose 0x8400
video bytes (swizzled indices, then a 256-entry B, G, R, A palette) start at slot +0xA0. The ``stadium_s51`` slot takes
the Majestic 13 picture (data/nfl2k5_majestic13/preview.png: an indexed PNG holding exactly the palette and indices
that were checked in the game). Only that slot's video bytes change. Dragon Dome (61) and Firecracker Dome (71) have
pictures of their own.

The clubs' end zones
--------------------
Noah, 2026-12-07: "field art in the end zone, such as the team name, can be opaque, but the surrounding end zone can be
see-through." A neutral site loads the home club's ``XXhds.iff`` (its ``endzone_south_left|middle|right``) and the
visitors' ``XXads.iff`` (``endzone_north_*``); wet games load ``XXhrs.iff`` / ``XXars.iff``. Each picture is P8,
256 x 128, with one palette. The cut is made in each picture's own palette: the entries that make up the top and bottom
rows (the club colour and its turf grain) get alpha 40, entries close to them 147, every other entry keeps 255. No
pixel and no colour changes. Every other neutral site draws its end zones with alpha test only (the field material's
flag byte is 1; measured on s40, s44, s45 and the hosts h41 to h43), so they look as before; Majestic 13's field turns
blending on for its six end-zone materials (flag byte 3), so there the background is glass and the name stays solid.
The cut is applied to the 32 clubs (team numbers 0 to 30 and 37); the all-star, alumni, classic and fantasy teams keep
solid end zones. A letter filled with the background colour (the Lions' outlined LIONS) goes see-through with it.

EXPERIMENTAL. Seen in the game on a test disc (venue record s44); the s49 row was seen on a second test disc.
"""
from __future__ import annotations

import hashlib
import struct
import zlib
from pathlib import Path

from . import nfl2k5_majestic13_model as model

OWNER = "nfl2k5_majestic13_venue"
SCHEMA = "nfl2k5_majestic13_venue/v1"
LABEL = "EXPERIMENTAL"
NAME = model.NAME
BUILD_CAPTION = "Majestic 13: a stadium in space (experimental)"
HELP_TEXT = (
    "Adds Majestic 13, a stadium station in space: a see-through glass field, turning rings under it, the Earth, the "
    "Moon and a galaxy sky, by day, at dusk and at night. It takes the place of Alien Arena in every stadium list and "
    "for the second created team; Dragon Dome and Firecracker Dome, which use Alien Arena's building, stay as they "
    "are. At this stadium the 32 clubs' end zones are see-through around the team name and logos. Its weather never "
    "changes. The two announcer lines recorded for Alien Arena are skipped there. Seen in the game on a test disc; "
    "building it this way is new. Played so far only with the 128 MB memory option on; untested without it and at "
    "64 MB."
)
SUPER_BOWL_CAPTION = "Fifth franchise Super Bowl at Majestic 13 (experimental)"
SUPER_BOWL_HELP_TEXT = (
    "Plays the fifth Super Bowl of a franchise (Super Bowl LXV with the 2026 season) at Majestic 13 instead of the "
    "game's own future Super Bowl stadium. Needs Majestic 13. Checked by running the game's own stadium pick outside "
    "the game; not yet seen in a running franchise."
)
ROW_INDEX = 48
NUMBER = 51
CODE = "s49"
RETAIL_STRINGS = {"name": "Alien Arena", "location": "Roswell, NM", "asset_code": "s51",
                  "display_name": "Alien Arena", "secondary_label": "51"}
VENUE_STRINGS = {"name": NAME, "location": "Outer Space", "asset_code": CODE,
                 "display_name": NAME, "secondary_label": "51"}
RETAIL_CAPACITY, CAPACITY = 67_248, 150_000
#: +0x04 capacity, +0x18 roofed, +0x1C surface (0: artificial), +0x7C the stadium number
CAPACITY_AT, ROOF_AT, SURFACE_AT, CLIMATE_AT, NUMBER_AT = 0x04, 0x18, 0x1C, 0x28, 0x7C
#: a dome's climate: seven temperatures of 70 degrees, then no chance of rain or snow and no wind
DOME_CLIMATE = struct.pack("<21f", *([70.0] * 7 + [0.0] * 14))
ALIGNMENT_MEMBER = "majestic13_alignment.bin"
BUNDLE_NAMES = model.bundle_names(CODE)

# --- the menu picture ---
PICTURE = f"stadium_s{NUMBER:02d}"
PICTURE_FILE = model.DATA_DIR / model.MENU_PICTURE
PICTURE_W, PICTURE_H, VIDEO_AT, VIDEO = 256, 128, 0xA0, 0x8400
PICTURE_SHA256 = "4e745e2862aee0e2bf5a4c1a13e40f90624b7709c2dde2226f0d6fc6dbcc9c20"
RETAIL_PICTURE_SHA256 = "0339f9eb9e6543cb6377cdd2378bfb91c8c09dc4904b6508c23d7f30b6e33a84"
SHOTS_INDEX, SHOTS_DATA = "stadium_shots.iff", "stadium_shots.cdf"

# --- the end zones ---
#: team numbers of the 32 clubs (37: Houston), as in their package names
CLUBS = tuple(range(31)) + (37,)
BACKGROUND_ALPHA = 40
BORDER_ROWS = 3


class Majestic13VenueError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise Majestic13VenueError(message)


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def _ml():
    from . import nfl2k5_modern_metlife as ml
    return ml


# ------------------------------------------------------------------------------------------------ the row

def _row(body):
    """(record offset, {field: (target, text)}) of stadium row 48."""
    records = _ml()._stadium_records(bytes(body))
    require(len(records) > ROW_INDEX, f"the main roster has {len(records)} stadium rows, not the retail 82")
    return records[ROW_INDEX]


def _u32(body, at):
    return struct.unpack_from("<I", body, at)[0]


def row_facts(body):
    """What row 48 holds: its strings, capacity, roof and surface words, stadium number and whether its climate is a
    dome's."""
    offset, fields = _row(body)
    return dict(offset=offset, strings={k: v[1] for k, v in fields.items()},
                capacity=_u32(body, offset + CAPACITY_AT), roof=_u32(body, offset + ROOF_AT),
                surface=_u32(body, offset + SURFACE_AT), number=_u32(body, offset + NUMBER_AT),
                dome_climate=bytes(body[offset + CLIMATE_AT:offset + NUMBER_AT]) == DOME_CLIMATE)


def row_state(body):
    """'retail' (Alien Arena as retail has it), 'applied' (Majestic 13) or 'foreign'. A weather plan may have changed
    the roof word, the surface word or the climate of a retail row; that still reads 'retail' (the step writes them)."""
    try:
        facts = row_facts(body)
    except Exception:  # noqa: BLE001 - a roster this reader cannot parse
        return "foreign"
    if facts["number"] != NUMBER:
        return "foreign"
    if facts["strings"] == RETAIL_STRINGS and facts["capacity"] == RETAIL_CAPACITY:
        return "retail"
    if (facts["strings"] == VENUE_STRINGS and facts["capacity"] == CAPACITY and facts["roof"] == 1
            and facts["surface"] == 0 and facts["dome_climate"]):
        return "applied"
    return "foreign"


def rost_row(resource):
    """(ROST resource, receipt) with row 48 turned into Majestic 13. Same size; only the row's own four strings (each
    in place, at its own length), its capacity word, its roof and surface words and its 21 climate floats are written.
    Refuses a row that is neither retail's Alien Arena nor already Majestic 13."""
    from . import nfl2k5_roster_records as rr
    ml = _ml()
    header = rr.RESOURCE_HEADER_SIZE
    require(resource[:4] == b"ROST", "outer 5 is not a ROST resource")
    body = bytearray(resource[header:])
    state = row_state(body)
    require(state != "foreign", f"stadium row {ROW_INDEX} is neither retail's Alien Arena nor Majestic 13: "
                                f"{row_facts(body) if len(body) else 'unreadable'}")
    if state == "applied":
        return bytes(resource), dict(row=ROW_INDEX, code=CODE, state="already_applied", changed_bytes=0)
    offset, fields = _row(body)
    before = row_facts(body)
    codes = [f["asset_code"][1] for _o, f in ml._stadium_records(bytes(body))]
    require(CODE not in codes, f"another stadium row already uses the asset code {CODE}")
    block = ml._string_block(fields)
    require(block is not None, f"row {ROW_INDEX}: the stadium strings are not one contiguous block")
    start, end = block
    records = ml._stadium_records(bytes(body))
    text_spans = [(t, t + 2 * len(txt) + 2) for _o, fs in records for t, txt in fs.values()]
    pointer_fields = {offset + field for field, _name in ml.ROST_STRING_FIELDS}
    stray = ml._pointers_into(bytes(body), start, end, pointer_fields, text_spans)
    require(not stray, f"row {ROW_INDEX}: other pointers reach the stadium strings at {stray[:4]}")
    written = []
    for key, (target, text) in sorted(fields.items(), key=lambda item: item[1][0]):
        new = VENUE_STRINGS[key]
        require(len(new) == len(text), f"row {ROW_INDEX}: {new!r} is not the length of {text!r}")
        if new != text:
            body[target:target + 2 * len(new)] = new.encode("utf-16le")
            written.append(dict(field=key, body_offset=target, before=text, after=new))
    struct.pack_into("<I", body, offset + CAPACITY_AT, CAPACITY)
    struct.pack_into("<I", body, offset + ROOF_AT, 1)
    struct.pack_into("<I", body, offset + SURFACE_AT, 0)
    body[offset + CLIMATE_AT:offset + NUMBER_AT] = DOME_CLIMATE
    require(row_state(body) == "applied", f"row {ROW_INDEX} reads back differently")
    after = bytes(resource[:header]) + bytes(body)
    require(len(after) == len(resource), "the row edit changed the roster size")
    changed = [i for i, (a, b) in enumerate(zip(resource, after)) if a != b]
    low, high = header + offset, header + offset + ml.ROST_STADIUM_SIZE
    require(all(low <= i < high or header + start <= i < header + end for i in changed),
            f"row {ROW_INDEX}: a byte outside the row and its strings changed")
    return after, dict(row=ROW_INDEX, code=CODE, state="applied", record_offset=offset, block=[start, end],
                       strings=written, before={k: v for k, v in before.items() if k != "offset"},
                       after={k: v for k, v in row_facts(body).items() if k != "offset"}, changed_bytes=len(changed))


def _read_rost(path):
    ml = _ml()
    with ml._outer_image()(str(path)) as image:
        e = image.entries[ml.ROST_OUTER_INDEX]
        return image.read(e.virtual_offset, e.size)


def _write_rost(path, before, after):
    ml = _ml()
    with ml._outer_image()(str(path), writable=True) as image:
        e = image.entries[ml.ROST_OUTER_INDEX]
        require(image.read(e.virtual_offset, e.size) == before, "the main roster changed while preparing")
        image.write(e.virtual_offset, after)
        require(image.read(e.virtual_offset, e.size) == after, "the stadium row read back differently")


# ------------------------------------------------------------------------------------------------ the picture

def picture_bytes():
    """The 0x8400 video bytes of the menu picture (swizzled palette indices, then the B, G, R, A palette), from the
    indexed PNG in the repo; checked against the pinned SHA-256 of the picture that was seen in the game."""
    from PIL import Image
    tx = _ml()._tools()[0]
    require(PICTURE_FILE.is_file(), f"the Majestic 13 menu picture is missing from this build ({PICTURE_FILE.name})")
    with Image.open(PICTURE_FILE) as picture:
        require(picture.mode == "P" and picture.size == (PICTURE_W, PICTURE_H),
                "the Majestic 13 menu picture is not a 256 x 128 indexed PNG")
        indices = picture.tobytes()
        palette = bytes(picture.getpalette("RGB"))
    require(len(indices) == PICTURE_W * PICTURE_H and len(palette) % 3 == 0 and len(palette) <= 768,
            "the Majestic 13 menu picture has an unexpected shape")
    palette += bytes(768 - len(palette))
    bgra = b"".join(bytes((palette[i + 2], palette[i + 1], palette[i], 255)) for i in range(0, 768, 3))
    video = bytes(tx.swizzle_2d(indices, PICTURE_W, PICTURE_H, 1)) + bgra
    require(len(video) == VIDEO and sha(video) == PICTURE_SHA256,
            "the Majestic 13 menu picture does not encode to the verified bytes")
    return video


def _picture_slot(archive):
    """Archive offset of the stadium_s51 slot's video bytes, after checking the index and the slot."""
    ml = _ml()
    by_id = {e.name_id: e for e in archive.entries}
    index_entry, data_entry = by_id.get(ml.name_id(SHOTS_INDEX)), by_id.get(ml.name_id(SHOTS_DATA))
    require(index_entry is not None and data_entry is not None, "the stadium pictures are missing from this disc")
    index = archive.read(index_entry.virtual_offset, index_entry.size)
    require(len(index) >= 0x68, "the stadium picture index is too short")
    count, slot = struct.unpack_from("<II", index, 0x60)
    require(0 < count <= 1024 and 0x68 + 4 * count <= len(index) and slot >= VIDEO_AT + VIDEO
            and count * slot == data_entry.size, "the stadium picture index is not as expected")
    hashes = list(struct.unpack_from(f"<{count}I", index, 0x68))
    require(hashes == sorted(hashes), "the stadium picture index is not sorted")
    want = zlib.crc32(PICTURE.encode("utf-16le")) & 0xFFFFFFFF
    require(want in hashes, f"{PICTURE} is not in the stadium picture index")
    at = data_entry.virtual_offset + hashes.index(want) * slot
    head = archive.read(at, VIDEO_AT)
    require(head[:4] == b"TXTR" and struct.unpack_from("<III", head, 4) == (VIDEO + 0x80, 0x80, VIDEO)
            and PICTURE.encode("utf-16le") + b"\0\0" in head, f"the {PICTURE} slot is not that picture")
    return at + VIDEO_AT, hashes.index(want)


def _picture_state(video):
    digest = sha(video)
    return "applied" if digest == PICTURE_SHA256 else "retail" if digest == RETAIL_PICTURE_SHA256 else "foreign"


def picture_state(path):
    """'retail' (Alien Arena's picture), 'applied' or 'foreign'."""
    with _ml()._outer_image()(str(path)) as archive:
        at, _slot = _picture_slot(archive)
        return _picture_state(archive.read(at, VIDEO))


def write_picture(path):
    """Write the Majestic 13 picture over the stadium_s51 slot's video bytes (in place, read back)."""
    video = picture_bytes()
    with _ml()._outer_image()(str(path), writable=True) as archive:
        at, slot = _picture_slot(archive)
        before = archive.read(at, VIDEO)
        state = _picture_state(before)
        require(state != "foreign", f"the {PICTURE} picture is neither retail's nor Majestic 13's")
        if state == "retail":
            archive.write(at, video)
            require(archive.read(at, VIDEO) == video, f"the {PICTURE} picture read back differently")
    return dict(picture=PICTURE, slot=slot, state="already_applied" if state == "applied" else "applied",
                before_sha256=sha(before), after_sha256=PICTURE_SHA256, size=VIDEO)


# ------------------------------------------------------------------------------------------------ the end zones

def end_zone_names(clubs=CLUBS):
    """The neutral-site packages of the clubs: home and away, dry and wet."""
    return tuple(f"{club:02d}{side}{wet}s.iff" for club in clubs for side in "ha" for wet in "dr")


def _background_entries(np, indices, palette_bgra):
    """(background entries, fringe entries, tolerance, median colour) of one end-zone picture: the palette entries
    its top and bottom rows are made of (the club colour and its turf grain), and the entries just outside them."""
    rgb = palette_bgra[:, [2, 1, 0]].astype(np.float64)
    border = np.concatenate([indices[:BORDER_ROWS].ravel(), indices[-BORDER_ROWS:].ravel()])
    colours = rgb[border]
    median = np.median(colours, axis=0)
    tolerance = float(np.percentile(np.sqrt(((colours - median) ** 2).sum(1)), 95)) + 6.0
    distance = np.sqrt(((rgb - median) ** 2).sum(1))
    used = np.bincount(indices.ravel(), minlength=256) > 0
    background = used & (distance <= tolerance)
    fringe = used & ~background & (distance <= tolerance * 1.6)
    return background, fringe, tolerance, median


def cut_end_zones(package):
    """(package bytes, report): the package with every ``endzone_*`` picture's background made see-through in its
    palette (alpha only). Same size: each changed chunk is encoded again into its own stored span. A package that is
    already cut comes back unchanged (the cut reads colours, never alpha)."""
    import numpy as np
    from . import nfl2k5_scne_builder as sb
    tx = _ml()._tools()[0]
    data = bytes(package)
    out = bytearray(data)
    report = []
    chunks = tx.parse_chunks(data, allow_trailing=True)
    for c in chunks:
        if c.kind != "TXTR":
            continue
        decoded, _ = tx.decode_chunk(data, c)
        texture = tx.parse_texture(decoded, c)
        if not (texture.name or "").startswith("endzone_"):
            continue
        require(texture.format_name == "P8", f"{texture.name} is not a palettised picture")
        base, w, h = c.system_bytes, texture.width, texture.height
        pixels = bytes(decoded[base + texture.pixel_offset:base + texture.pixel_offset + w * h])
        indices = np.frombuffer(tx.unswizzle_2d(pixels, w, h, 1), np.uint8).reshape(h, w)
        at = base + texture.palette_offset
        palette = np.frombuffer(bytes(decoded[at:at + 1024]), np.uint8).reshape(256, 4).copy()
        background, fringe, tolerance, median = _background_entries(np, indices, palette)
        cut = palette.copy()
        cut[background, 3] = BACKGROUND_ALPHA
        cut[fringe, 3] = (BACKGROUND_ALPHA + 255) // 2
        row = dict(texture=texture.name, background_share=round(float(background[indices].mean()), 3),
                   background_entries=int(background.sum()), fringe_entries=int(fringe.sum()),
                   tolerance=round(tolerance, 1), background_rgb=[int(v) for v in median])
        if cut.tobytes() == palette.tobytes():
            report.append(dict(row, state="already_cut"))
            continue
        new = bytearray(decoded)
        new[at:at + 1024] = cut.tobytes()
        span = data[c.offset:c.offset + 32 + c.stored_size]
        chunk, info = sb.fixed_span_chunk("TXTR", bytes(new), c.system_bytes, c.video_bytes, span)
        require(len(chunk) == len(span), f"{texture.name}: the chunk changed size")
        out[c.offset:c.offset + len(span)] = chunk
        report.append(dict(row, state="cut", encoded=info.get("encoded")))
    result = bytes(out)
    require(len(result) == len(data) and len(tx.parse_chunks(result, allow_trailing=True)) == len(chunks),
            "the package's chunk list changed")
    return result, report


def _cut_job(job):
    name, data = job
    return (name, *cut_end_zones(data))


def apply_end_zones(path, *, progress=None, workers=None, clubs=CLUBS):
    """Cut the end-zone backgrounds of the clubs' neutral-site packages on a built disc (in place, same sizes, read
    back). A package the disc does not carry is reported and skipped."""
    ml = _ml()
    names = end_zone_names(clubs)
    with ml._outer_image()(str(path)) as archive:
        by_id = {e.name_id: e for e in archive.entries}
        found = {name: by_id[ml.name_id(name)] for name in names if ml.name_id(name) in by_id}
        packages = {name: archive.read(e.virtual_offset, e.size) for name, e in found.items()}
    jobs = [(name, packages[name]) for name in names if name in packages]
    results = {name: (data, rows) for name, data, rows in
               ml.run_jobs(_cut_job, jobs, workers=workers, progress=progress, label=f"{NAME} end zones")} if jobs else {}
    receipt = []
    with ml._outer_image()(str(path), writable=True) as archive:
        by_id = {e.name_id: e for e in archive.entries}
        for name in names:
            if name not in results:
                continue
            data, rows = results[name]
            e = by_id[ml.name_id(name)]
            before = packages[name]
            require(e.size == len(before) == len(data) and archive.read(e.virtual_offset, e.size) == before,
                    f"{name} changed while preparing")
            if data != before:
                archive.write(e.virtual_offset, data)
                require(archive.read(e.virtual_offset, e.size) == data, f"{name} read back differently")
            receipt.append(dict(name=name, size=len(data), before_sha256=sha(before), after_sha256=sha(data),
                                pictures=len(rows), cut=sum(r["state"] == "cut" for r in rows), textures=rows))
    return dict(packages=receipt, missing=[name for name in names if name not in results],
                written=sum(r["before_sha256"] != r["after_sha256"] for r in receipt),
                pictures=sum(r["pictures"] for r in receipt))


def imported_team_stadiums(path):
    """[{index, code, number, team}] for every one-team roster file of a disc (the historic, Anniversary and classic
    teams the game imports into a spare created-team slot): the asset code and number of the single stadium record
    each file carries. The importer (0xBFB60) sends the team to the first main-roster row with that CODE."""
    from . import nfl2k5_roster_records as rr
    ml = _ml()
    out = []
    with ml._outer_image()(str(path)) as archive:
        for index, e in enumerate(archive.entries):
            if index == ml.ROST_OUTER_INDEX or not 0x200 <= e.size <= 400_000:
                continue
            if archive.read(e.virtual_offset, 4) != b"ROST":
                continue
            raw = archive.read(e.virtual_offset, e.size)
            header = rr.RESOURCE_HEADER_SIZE
            count, relative = struct.unpack_from("<Ii", raw, header + 0x40 + 0x10)
            if count != 1 or not relative:
                continue
            record = header + 0x40 + 0x14 + relative - 1
            field = record + 0x0C
            target = field + struct.unpack_from("<i", raw, field)[0] - 1
            end = target
            while raw[end:end + 2] not in (b"\0\0", b""):
                end += 2
            try:
                teams = rr.RosterDocument(raw[header:]).teams
            except Exception:  # noqa: BLE001 - not a team roster this reader knows
                continue
            if len(teams) != 1:
                continue
            out.append(dict(index=index, code=raw[target:end].decode("utf-16le"),
                            number=_u32(raw, record + NUMBER_AT), team=f"{teams[0].city} {teams[0].nickname}".strip()))
    return out


def end_zone_state(path, clubs=(0, 16, 37)):
    """'applied' when the sampled clubs' home dry packages are already cut, 'retail' when none is, else 'mixed'.
    (A sample: the full check is the build step's own receipt.)"""
    ml = _ml()
    states = set()
    with ml._outer_image()(str(path)) as archive:
        by_id = {e.name_id: e for e in archive.entries}
        for club in clubs:
            e = by_id.get(ml.name_id(f"{club:02d}hds.iff"))
            if e is None:
                continue
            _data, rows = cut_end_zones(archive.read(e.virtual_offset, e.size))
            states.update(r["state"] for r in rows)
    return "applied" if states == {"already_cut"} else "retail" if states == {"cut"} else "mixed" if states else "retail"


# ------------------------------------------------------------------------------------------------ the bundles

def bundles_present(path):
    """How many of the nine s49 bundles the disc's archive lists (0, 9, or a mixed count)."""
    ml = _ml()
    with ml._outer_image()(str(path)) as archive:
        ids = {e.name_id for e in archive.entries}
    return sum(ml.name_id(name) in ids for name in BUNDLE_NAMES)


def append_bundles(path, bundles):
    """Append the nine bundles (``{variant: bytes}``) as s49dd.iff ... s49ns.iff: pack 0 directory rows and pack F
    payloads with rollback, as the Super Bowl hosts are appended; then read each back by name."""
    from . import nfl2k5_anniversary_pack as ap
    from . import nfl2k5_historic_styles as styles
    from . import nfl2k5_super_bowl_hosts as hosts
    pinned = model.pins()["variants"]
    resources = {}
    for variant, name in zip(model.VARIANTS, BUNDLE_NAMES):
        require(sha(bundles[variant]) == pinned[variant]["output_sha256"], f"{name} is not the verified bundle")
        resources[name] = bytes(bundles[variant])
    marker = b"Majestic 13 resource alignment; generated by 2K5 Mod Studio.\n"
    resources[ALIGNMENT_MEMBER] = (marker * (2048 // len(marker) + 1))[:2048]
    receipt = hosts._append(path, resources, ap.update_packs)
    with styles.Source(path) as built:
        for variant, name in zip(model.VARIANTS, BUNDLE_NAMES):
            require(sha(built.get(name)) == pinned[variant]["output_sha256"], f"{name}: the appended bundle reads back differently")
    return dict(status=receipt["status"], image_growth=receipt.get("image_growth", 0),
                count_before=receipt.get("count_before"), count_after=receipt.get("count_after"),
                bundles=[dict(name=name, size=len(resources[name]), sha256=pinned[variant]["output_sha256"])
                         for variant, name in zip(model.VARIANTS, BUNDLE_NAMES)])


# ------------------------------------------------------------------------------------------------ the image

def _pool(workers, tasks):
    """The caller's worker count, else the build's own rule (NFL2K5_BUILD_WORKERS, else cores - 1 within memory)."""
    if workers is not None:
        return max(1, int(workers))
    from . import nfl2k5_late_steps as late
    return late.worker_count(tasks, per_worker_mb=400)


def executable_edits(xbe, *, franchise_super_bowl=False, light_rig=True):
    """The venue's executable edits on ``xbe`` (the build's executable at this step): nfl2k5_majestic13_xbe's sites,
    then the venue's own light rig (nfl2k5_majestic13_rig, HANDOFF_B82 7c: the release recipe's day, afternoon and
    night tables whether Modern colour is on or off). The rig is a late allocator owner: on an executable without the
    scale-out allocator it is left out and the receipt's ``log`` says so. The build never gets here without it: the
    plan is refused (mod_build.MAJESTIC13_NEEDS_SCALEOUT) and the build's step asks the executable first (12/12; the
    Basic preset does build the scale-out, at 128 and at 64 MB).
    ``light_rig=False``: the sites only. The build does that and installs the rig after its last allocator owner
    (mod_build._apply_majestic13_rig_in_place): the rig's page goes behind everything already placed, so an owner
    that the pool places before it could no longer be appended (regeneration of 75957ed93, 12/22).
    Returns (executable, receipt). The one path the build and the tests share."""
    from . import nfl2k5_majestic13_xbe as owner, nfl2k5_majestic13_rig as rig
    executable, receipt = (owner.apply(xbe, franchise_super_bowl=True) if franchise_super_bowl else owner.apply(xbe))
    receipt = dict(receipt)
    if not light_rig:
        receipt["light_rig"] = dict(owner=rig.OWNER, state="later")
    elif rig.status(executable) == "applied" or rig.can_install(executable):
        executable, rig_receipt = rig.apply(executable)
        receipt["light_rig"] = {k: v for k, v in rig_receipt.items() if k != "reservations"}
    else:
        receipt["light_rig"] = dict(owner=rig.OWNER, state="not installed", reason="no scale-out allocator")
        receipt["log"] = [f"{NAME}: its own light rig needs the extended executable space this build does not use; "
                          "the venue is lit like the stadiums it shares the open-roof rule with"]
    return executable, receipt


def apply_to_image(path, *, retail_source, progress=None, workers=None, xbe=None, franchise_super_bowl=False,
                   light_rig=True):
    """Install Majestic 13 on a built disc copy, after every field, colour and team-package pass.

    ``retail_source`` is the user's own retail disc (its nine s44 bundles are the composer's input). ``xbe`` is the
    image's executable: when given, the venue's executable edits (nfl2k5_majestic13_xbe: the slow animation clock and
    the open-roof light rule's third name) are applied to it and the caller writes back the returned ``executable`` (None
    when nothing changed). ``franchise_super_bowl``: the fifth franchise Super Bowl (season index 4, retail's s44
    "Super Bowl Future") is also played here. Order: everything is prepared and checked first; the row is written last,
    so it never names bundles that are not on the disc."""
    say = progress or (lambda *a: None)
    rost = _read_rost(path)
    from . import nfl2k5_roster_records as rr
    state = row_state(rost[rr.RESOURCE_HEADER_SIZE:])
    require(state != "foreign", f"stadium row {ROW_INDEX} is neither retail's Alien Arena nor Majestic 13")
    present = bundles_present(path)
    require(present in (0, len(BUNDLE_NAMES)), f"the disc lists {present} of the nine {CODE} bundles")
    require(picture_state(path) != "foreign", f"the {PICTURE} picture is neither retail's nor Majestic 13's")
    executable, xbe_receipt = None, None
    if xbe is not None:
        executable, xbe_receipt = executable_edits(xbe, franchise_super_bowl=franchise_super_bowl,
                                                   light_rig=light_rig)
        if executable == xbe:
            executable = None
    say(f"{NAME}: composing the nine bundles from the retail disc", 0, 0)
    bundles = model.compose_all(retail_source, workers=_pool(workers, len(BUNDLE_NAMES)), progress=progress)
    say(f"{NAME}: the clubs' end zones", 0, 0)
    end_zones = apply_end_zones(path, progress=progress, workers=_pool(workers, len(end_zone_names())))
    say(f"{NAME}: nine new bundles", 0, 0)
    packs = append_bundles(path, bundles)
    picture = write_picture(path)
    after, row = rost_row(rost)
    if after != rost:
        _write_rost(path, rost, after)
    log = [f"{NAME}: stadium row {ROW_INDEX} ({RETAIL_STRINGS['name']} -> {NAME}, {CODE}), nine bundles, its menu "
           f"picture and {end_zones['written']} club end-zone packages"]
    if end_zones["missing"]:
        log.append(f"{NAME}: {len(end_zones['missing'])} club packages are not on this disc and were skipped")
    if xbe_receipt is not None:
        log += xbe_receipt.pop("log", [])      # b82 7c: the light rig left out (no scale-out allocator)
    # the build receipt keeps one line per package; the per-picture rows stay with apply_end_zones' own callers
    end_zones = dict(end_zones, packages=[{k: v for k, v in row.items() if k != "textures"}
                                          for row in end_zones["packages"]])
    return dict(owner=OWNER, schema=SCHEMA, state="applied", label=LABEL, name=NAME, code=CODE, row=row, packs=packs,
                picture=picture, end_zones=end_zones, xbe=xbe_receipt, executable=executable,
                franchise_super_bowl=bool(franchise_super_bowl), log=log)


def status(path):
    """'applied' (row, bundles and picture are Majestic 13's), 'retail' (none is), or 'mixed'."""
    from . import nfl2k5_roster_records as rr
    row = row_state(_read_rost(path)[rr.RESOURCE_HEADER_SIZE:])
    present = bundles_present(path)
    picture = picture_state(path)
    if row == "applied" and present == len(BUNDLE_NAMES) and picture == "applied":
        return "applied"
    if row == "retail" and present == 0 and picture == "retail":
        return "retail"
    return "mixed"


def verify(path):
    """Read the finished disc again: the row, the nine bundles by SHA-256 and the picture. Raises when one differs."""
    from . import nfl2k5_historic_styles as styles
    from . import nfl2k5_roster_records as rr
    require(row_state(_read_rost(path)[rr.RESOURCE_HEADER_SIZE:]) == "applied", f"{NAME}: the stadium row is not in place")
    pinned = model.pins()["variants"]
    with styles.Source(path) as built:
        for variant, name in zip(model.VARIANTS, BUNDLE_NAMES):
            require(built.has(name) and sha(built.get(name)) == pinned[variant]["output_sha256"],
                    f"{NAME}: {name} is not the verified bundle")
    require(picture_state(path) == "applied", f"{NAME}: the menu picture is not in place")
    return dict(state="applied", bundles=len(BUNDLE_NAMES), row=ROW_INDEX, picture=PICTURE)


__all__ = ["BUNDLE_NAMES", "CAPACITY", "CLUBS", "CODE", "LABEL", "Majestic13VenueError", "NAME", "NUMBER", "OWNER",
           "ROW_INDEX", "append_bundles", "apply_end_zones", "apply_to_image", "cut_end_zones", "end_zone_names",
           "end_zone_state", "imported_team_stadiums", "picture_bytes", "picture_state", "rost_row", "row_facts", "row_state", "status", "verify",
           "write_picture"]
