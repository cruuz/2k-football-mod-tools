"""The SOFTDRINK 2K28 start screen and boot page (USA Xbox). EXPERIMENTAL / UNWITNESSED.

``TITLEPAGE.IFF`` holds three pictures: ``legalpage`` (first screen, 5 seconds; ours thanks the
helpers and stands 7), ``segalogo`` (2 seconds, stays) and ``title``. Each is a 512x512 picture with 256 colours in 263,328 bytes. The new boot page and start screen are DXT1
pictures of 1024x512 in the same bytes: no memory, no other file moves, 64 MB and 128 MB alike. Rows 0..479 are the
picture, one row a line of the 720x480 frame; rows 480..511 repeat picture rows 432..463 with PRESS ANY BUTTON in them.
The art comes in a 16:9 and a 4:3 version; the widescreen option of the build picks one.

The routine that draws them is nfl2k5_start_screen_code.

Off keeps the disc's pictures. The option replaces ``title_shield_2026`` (today's shield in the old pictures).
"""
from __future__ import annotations

import hashlib
import json
import lzma
import os
import struct
import zlib
from pathlib import Path

from .nfl2k5_start_screen_code import OWNER, SITES, apply, aspect, is_wide, status, verify  # noqa: F401  one module for the build

BUILD_KEY = "start_screen_2028"
BUILD_CAPTION = "SOFTDRINK 2K28 start screen"
HELP_TEXT = ("Replaces the 2004 start screen and the first legal page with the SOFTDRINK 2K28 ones, over the whole screen, with "
             "PRESS ANY BUTTON, and turns that option on. The boot page also thanks the mod's helpers and stays up 7 seconds instead of 5. The SEGA logo screen stays. No extra memory. Experimental: not yet seen in the game by "
             "the SOFTDRINK tester.")
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/nfl2k5_start_screen"
SCHEMA = "nfl2k5_start_screen/v1"
LITE = {"legalpage": "legalpage64"}                    # the boot page of a 64 MB build: no rookie caps there, so it does not name them
ARCHIVE = "TITLEPAGE.IFF"
PICTURES = {"legalpage": 0, "title": 2}                 # name in the file: place in the file
HEAD, SIZE = 160, 263_328
PIXELS = 1024 * 512 // 2
RETAIL_FORMAT = struct.pack("<II", 0x40000, 0x09910B29)  # colours after the pixels; 512x512, 256 colours
NEW_FORMAT = struct.pack("<II", 0, 0x09A10C29)           # no colours; 1024x512 DXT1, as the retail "controller" picture

# --- the two pictures ---------------------------------------------------------------------------
def require(ok, message):
    if not ok:
        raise ValueError(f"Start screen: {message}")


def sha(data) -> str:
    return hashlib.sha256(data).hexdigest()


def pins(folder=None) -> dict:
    d = json.loads((Path(folder or DATA) / "pins.json").read_text(encoding="utf-8"))
    require(d.get("schema") == SCHEMA and set(d["art"]) == set(SITES) and all(set(v) == {*PICTURES, *LITE.values()} for v in d["art"].values()),
            "the pins are not readable")
    return d


def art(name: str, version: str, folder=None) -> bytes:
    row = pins(folder)["art"][version][name]
    raw = lzma.decompress((Path(folder or DATA) / row["file"]).read_bytes())
    require(len(raw) == PIXELS and sha(raw) == row["sha256"], f"{row['file']} is not the reviewed picture")
    return raw


def available() -> bool:
    try:
        for version in SITES:
            for name in (*PICTURES, *LITE.values()):
                art(name, version)
        return True
    except (OSError, ValueError, KeyError, lzma.LZMAError):
        return False


def package(old: bytes, name: str, pixels: bytes) -> bytes:
    """One picture of the file: the disc's own header with the new kind and size, then the new pixels."""
    head = old[:HEAD]
    require(len(old) == SIZE and head[:4] == b"HITX" and name.encode("utf-16le") + b"\0\0" in head, f"{name} is not where it belongs")
    if NEW_FORMAT not in head:
        require(head.count(RETAIL_FORMAT) == 1, f"{name} has an unknown kind of picture")
        head = head.replace(RETAIL_FORMAT, NEW_FORMAT)
    return head + pixels + bytes(SIZE - HEAD - PIXELS)


def _find(disc):
    want = zlib.crc32(ARCHIVE.encode("utf-16le")) & 0xFFFFFFFF
    hits = [e for e in disc.archive_entries if e.name_id == want]
    require(len(hits) == 1 and hits[0].size == 3 * SIZE, "this disc has no title file of the expected size")
    return hits[0]


def _states(data: bytes, document: dict) -> dict:
    """Each picture: old (2004, or with today's shield), 16:9, 4:3 or other (someone's own)."""
    out = {}
    for name, place in PICTURES.items():
        part = data[place * SIZE:(place + 1) * SIZE]
        now = sha(part[HEAD:HEAD + PIXELS]) if NEW_FORMAT in part[:HEAD] else None
        out[name] = ("old" if sha(part) in document["old"][name] else
                     next((v for v, rows in document["art"].items()
                           if now in (rows[name]["sha256"], rows[LITE.get(name, name)]["sha256"])), "other"))
    return out


def image_status(image) -> str:
    """retail (the 2004 pictures, with or without today's shield), applied, or foreign (someone's own picture)."""
    from . import nfl2k5_music_archive as A
    document = pins()
    with A.Disc(image, descriptors=()) as disc:
        entry = _find(disc)
        states = set(_states(disc.read_entry_range(entry, 0, entry.size), document).values())
    return "foreign" if "other" in states else "applied" if states in ({"16:9"}, {"4:3"}) else "retail"


def apply_to_image(image, *, wide: bool, memory: int = 128, folder=None, progress=lambda *a: None) -> dict:
    """Write the two pictures in place. Everything is worked out and checked before the first byte is written."""
    from . import build_steps, nfl2k5_music_archive as A
    from . import platform_compat          # Windows has no positional read and write of its own
    from .nfl2k5_uniform_art_2026 import _spans
    document, version = pins(folder), "16:9" if wide else "4:3"
    with A.Disc(image, descriptors=()) as disc, build_steps.resource(ARCHIVE):
        entry = _find(disc)
        old = disc.read_entry_range(entry, 0, entry.size)
        states, new = _states(old, document), bytearray(old)
        foreign = sorted(k for k, v in states.items() if v == "other")
        require(not foreign, "not the retail picture: " + ", ".join(foreign))
        for name, place in PICTURES.items():
            new[place * SIZE:(place + 1) * SIZE] = package(old[place * SIZE:(place + 1) * SIZE], name,
                                                              art(LITE.get(name, name) if memory == 64 else name, version, folder))
        spans, index = _spans(disc, entry), entry.table_index
    new = bytes(new)
    if new != old:
        progress(BUILD_CAPTION, 0, 0)
        fd = os.open(image, os.O_RDWR | getattr(os, "O_BINARY", 0))
        try:
            for at, lo, hi in spans:
                require(platform_compat.pread(fd, hi - lo, at) == old[lo:hi], "the disc changed underneath")
            for at, lo, hi in spans:
                part, done = memoryview(new)[lo:hi], 0
                while done < len(part):
                    done += platform_compat.pwrite(fd, part[done:], at + done)
            os.fsync(fd)
        finally:
            os.close(fd)
        with A.Disc(image, descriptors=()) as disc:
            require(disc.read_entry_range(disc.archive_entries[index], 0, len(new)) == new, "read-back differs")
    return dict(state="applied", aspect=version, pictures_written=sum(states[n] != version for n in PICTURES), before=states)
