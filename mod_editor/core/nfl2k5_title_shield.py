"""Today's NFL shield on the two start pictures: the legal page and the title picture (GAPS 67).

Both live in ``TITLEPAGE.IFF`` of the game archive as plain, uncompressed 512x512 pictures with 256 colours (the third
picture in the file, the Sega logo, is not touched). The game showed the league's pre-2008 shield on both. Only the
pixels inside the shield change; the player, the letters, the other marks and the legal text are the disc's own.

``data/nfl2k5_title_shield`` holds one indexed PNG per picture with only the changed pixels (slot 0 = not changed) and
``pins.json`` the colour slots that change and the SHA-256 of each picture before and after. The new shield was reduced
from the league's own artwork. No retail pixel ships. Same place, same size: no memory, no move of any other file, so
it is the same on 64 MB and 128 MB consoles. A picture that is neither the retail one nor the new one stays as it is.

The same step gives the player card its shield (``apply_card``): one 64x64 picture of the ``playercard`` scene in
``GLOBAL.IFF``, ``playercard.png``, packed again into exactly the bytes the old one had. The card's trim and the players'
association mark stay.

EXPERIMENTAL and UNWITNESSED: proved on disc bytes and decoded pictures; the look in the game has not been seen.
"""
from __future__ import annotations

import hashlib
import json
import os
import zlib
from pathlib import Path

BUILD_KEY = "title_shield_2026"
BUILD_CAPTION = "Today's NFL shield everywhere"
HELP_TEXT = (
    "Puts today's NFL shield in place of the 2004 one: legal page, title picture, player card, draft and contract screens, "
    "Crib office, halftime, the crowd's league clothing, and the stadiums and end zones that still showed the old one. Games "
    "of seasons before 2008 keep the shield of their year. No extra memory. Experimental: not yet seen in the game by the SOFTDRINK tester."
)
ARCHIVE = "TITLEPAGE.IFF"
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/nfl2k5_title_shield"
SCHEMA = "nfl2k5_title_shield/v1"
SIDE = 512
HEAD = 160                              # wrapper and picture header before the pixels
PIXELS = SIDE * SIDE
SIZE = HEAD + PIXELS + 1024             # one picture: header, pixels, 256 colours (blue, green, red, alpha)
# the player card: outer file, place, size and scene of the compressed resource; before, after and the shipped picture
CARD = dict(name_id=2397695725, outer_index=3, chunk_index=57, chunk_offset=298288, span_size=11568, scene="playercard",
            texture=1, old_sha256="3c8b3815415e82c9db000593cb258f71d175fd31b6901461cde85b2475f547c3",
            new_sha256="830f7b45785b08dc1fd3fef91d44e1a122ae573fa99d693b55ae20df77cc5c12",
            wipes_sha256="e5ec8898ec0705c6b3bc962b3e313a5f71e12281a81dc345b10aac12447a7eb3",   # espn_wipes_boards_2026
            png="playercard.png", png_sha256="a7b7827e0c060cc5cd05b106bc888e15d6b2a1165c7e9b576964bccd9230d4ce")
KEEP = 0                                # slot of the shipped PNG that means "leave this pixel"


def require(ok, message):
    if not ok:
        raise ValueError(f"Title shield: {message}")


def sha(data) -> str:
    return hashlib.sha256(data).hexdigest()


def _order():
    """For each stored pixel its place in the picture (the console's own pixel order)."""
    import numpy as np
    i = np.arange(PIXELS)
    x, y = np.zeros_like(i), np.zeros_like(i)
    for b in range(9):
        x |= ((i >> (2 * b)) & 1) << b
        y |= ((i >> (2 * b + 1)) & 1) << b
    return y * SIDE + x


def pins(folder=None) -> dict:
    d = json.loads((Path(folder or DATA) / "pins.json").read_text())
    require(d.get("schema") == SCHEMA and d["archive"] == ARCHIVE and len(d["pictures"]) == 2, "the pins are not readable")
    for r in d["pictures"].values():
        require(r["offset"] % SIZE == 0 and r["offset"] + SIZE <= d["size"], "a picture lies outside its file")
    return d


def _plane(name, row, folder=None):
    import numpy as np
    from PIL import Image
    raw = (Path(folder or DATA) / f"{name}.png").read_bytes()
    require(sha(raw) == row["png_sha256"], f"{name}.png is not the reviewed picture")
    with Image.open(Path(folder or DATA) / f"{name}.png") as im:
        require(im.mode == "P" and im.size == (SIDE, SIDE), f"{name}.png has the wrong kind or size")
        return np.asarray(im, np.uint8).copy()


def available() -> bool:
    try:
        for name, row in pins()["pictures"].items():
            _plane(name, row)
        return sha((DATA / CARD["png"]).read_bytes()) == CARD["png_sha256"]
    except (ImportError, OSError, ValueError, KeyError):
        return False


def paint(old: bytes, name: str, row: dict, folder=None) -> bytes:
    """The new picture from the retail one."""
    require(len(old) == SIZE and sha(old) == row["old_sha256"], f"{name} is not the retail picture")
    import numpy as np
    out = np.frombuffer(old, np.uint8).copy()
    art = _plane(name, row, folder).reshape(-1)[_order()]
    pixels = out[HEAD:HEAD + PIXELS]
    pixels[art != KEEP] = art[art != KEEP]
    colours = out[HEAD + PIXELS:].reshape(256, 4)
    for slot, value in row["colours"].items():
        colours[int(slot)] = value
    new = out.tobytes()
    require(sha(new) == row["new_sha256"], f"{name} did not come out as reviewed")
    return new


def _find(disc, document):
    want = zlib.crc32(ARCHIVE.encode("utf-16le")) & 0xFFFFFFFF
    hits = [e for e in disc.archive_entries if e.name_id == want]
    require(len(hits) == 1 and hits[0].size == document["size"], "this disc has no title file of the expected size")
    return hits[0]


def _states(data, document) -> dict:
    out = {}
    for name, r in document["pictures"].items():
        s = sha(data[r["offset"]:r["offset"] + SIZE])
        out[name] = "retail" if s == r["old_sha256"] else "applied" if s == r["new_sha256"] else "other"
    return out


def image_status(image) -> str:
    """retail (both pictures as in 2004), applied, mixed (one of them still to do) or other (nothing here to change)."""
    from . import nfl2k5_music_archive as A
    document = pins()
    with A.Disc(image, descriptors=()) as disc:
        entry = _find(disc, document)
        states = set(_states(disc.read_entry_range(entry, 0, entry.size), document).values())
    return states.pop() if len(states) == 1 else "mixed" if "retail" in states else "other"


def _write(image, spans, index, old: bytes, new: bytes) -> None:
    """Write one file's new bytes in place, only the parts that differ; everything is compared before the first byte."""
    from . import nfl2k5_music_archive as A
    from . import platform_compat          # Windows has no positional read and write of its own
    fd = os.open(image, os.O_RDWR | getattr(os, "O_BINARY", 0))
    try:
        for at, lo, hi in spans:
            require(platform_compat.pread(fd, hi - lo, at) == old[lo:hi], "the disc changed underneath")
        for at, lo, hi in spans:
            if new[lo:hi] == old[lo:hi]:
                continue
            part, done = memoryview(new)[lo:hi], 0
            while done < len(part):
                done += platform_compat.pwrite(fd, part[done:], at + done)
        os.fsync(fd)
    finally:
        os.close(fd)
    with A.Disc(image, descriptors=()) as disc:
        require(disc.read_entry_range(disc.archive_entries[index], 0, len(new)) == new, "read-back differs")


def apply_to_image(image, *, folder=None, progress=lambda *a: None) -> dict:
    """Write the two pictures in place. Everything is worked out and checked before the first byte is written."""
    from . import build_steps, nfl2k5_music_archive as A
    from .nfl2k5_uniform_art_2026 import _spans
    document = pins(folder)
    with A.Disc(image, descriptors=()) as disc, build_steps.resource(ARCHIVE):
        entry = _find(disc, document)
        old = disc.read_entry_range(entry, 0, entry.size)
        states, new = _states(old, document), bytearray(old)
        for name, r in document["pictures"].items():
            if states[name] == "retail":
                new[r["offset"]:r["offset"] + SIZE] = paint(old[r["offset"]:r["offset"] + SIZE], name, r, folder)
        spans, index = _spans(disc, entry), entry.table_index
    kept = sorted(k for k, v in states.items() if v == "other")
    require(not (kept and build_steps.strict()), "not the retail picture: " + ", ".join(kept))
    new, written = bytes(new), 0
    if new != old:
        progress("Today's NFL shield on the title screen", 0, 0)
        _write(image, spans, index, old, new)
        written = sum(v == "retail" for v in states.values())
    return dict(state="other" if len(kept) == len(states) else "applied", pictures_written=written, before=states, kept=kept)


def card_span(old: bytes, folder=None) -> bytes:
    """The player card's resource with today's shield, in exactly the bytes of the retail one."""
    from . import nfl2k5_presentation_scenes as scenes
    require(len(old) == CARD["span_size"] and sha(old) == CARD["old_sha256"], "the player card is not the retail one")
    png = Path(folder or DATA) / CARD["png"]
    require(sha(png.read_bytes()) == CARD["png_sha256"], f"{CARD['png']} is not the reviewed picture")
    scene = scenes.open_resource(old, outer_index=CARD["outer_index"], outer_id=f"0x{CARD['name_id']:08x}",
                                 chunk_index=CARD["chunk_index"], chunk_offset=CARD["chunk_offset"])
    require(scene.scene["name"] == CARD["scene"], "the player card is not where it was")
    new, _detail = scenes.compile_resource(scene, [(CARD["texture"], png)])
    require(len(new) == len(old) and sha(new) == CARD["new_sha256"], "the player card did not come out as reviewed")
    return new


def _card(disc):
    """(file, its place in the table, state) of the player card on this disc."""
    hits = [e for e in disc.archive_entries if e.name_id == CARD["name_id"]]
    at, size = CARD["chunk_offset"], CARD["span_size"]
    if len(hits) != 1 or hits[0].size < at + size:
        return None, "other"
    s = sha(disc.read_entry_range(hits[0], at, size))
    return hits[0], "retail" if s == CARD["old_sha256"] else "applied" if s in (CARD["new_sha256"], CARD["wipes_sha256"]) else "other"


def card_status(image) -> str:
    """retail, applied or other (someone's own card: it stays)."""
    from . import nfl2k5_music_archive as A
    with A.Disc(image, descriptors=()) as disc:
        return _card(disc)[1]


def apply_card(image, *, folder=None, progress=lambda *a: None) -> dict:
    """Today's shield on the player card, in place. A card that is neither the retail nor the new one stays."""
    from . import build_steps, nfl2k5_music_archive as A
    from .nfl2k5_uniform_art_2026 import _spans
    with A.Disc(image, descriptors=()) as disc, build_steps.resource("GLOBAL.IFF"):
        entry, before = _card(disc)
        require(before != "other" or not build_steps.strict(), "the player card is not the retail one")
        if before != "retail":
            return dict(state=before, before=before, written=False)
        old, at = disc.read_entry_range(entry, 0, entry.size), CARD["chunk_offset"]
        new = old[:at] + card_span(old[at:at + CARD["span_size"]], folder) + old[at + CARD["span_size"]:]
        spans, index = _spans(disc, entry), entry.table_index
    progress("Today's NFL shield on the player card", 0, 0)
    _write(image, spans, index, old, new)
    return dict(state="applied", before=before, written=True)
