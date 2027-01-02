#!/usr/bin/env python3
"""b82 numbers: how wide and high every digit of every finished kit is, for tests/mod_editor/test_b82_numbers_whole.py.

    digit_boxes.py DISC_FOLDER OUT.json          DISC_FOLDER: a finished disc's extracted files (the folder with the packs)

OUT holds one line per different set of ten digits: family, texture width, its kits, and for each digit left, right, top and bottom of its visible
part in 1/255 texels (nfl2k5_number_kerning.ink). ``art`` says which finished pictures the boxes were taken from, so the test notices
when a kit's digits are redrawn without this file."""
import base64
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]


def art_of(rows):
    """A short checksum of a kit's finished digit pictures in the document (nfl2k5_uniform_art_2026)."""
    return hashlib.sha256(json.dumps({p: r["after"] for p, r in sorted(rows.items()) if p.startswith(("digit_jersey", "digit_arm"))}).encode()).hexdigest()[:12]


def packed(boxes):
    """{digit: (left, right, top, bottom)} as 80 bytes"""
    return struct.pack("<40H", *(round(v * 255) for d in range(10) for v in boxes[d]))


def unpacked(raw):
    values = struct.unpack("<40H", raw)
    return {d: tuple(v / 255 for v in values[4 * d:4 * d + 4]) for d in range(10)}


def document(kits):
    """The file's text from {kit: {family: (texture width, {digit: box})}}"""
    from mod_editor.core import nfl2k5_uniform_art_2026 as art
    sets = {}
    for kit in sorted(kits):
        for family, (width, boxes) in sorted(kits[kit].items()):
            sets.setdefault((family, width, packed(boxes)), []).append(kit)
    order = sorted(sets, key=lambda s: (s[0] != "jersey", sets[s]))
    raw = base64.b85encode(zlib.compress(b"".join(s[2] for s in order), 9)).decode()
    rows = art.document()["kits"]
    return json.dumps({"sets": [[f, w, " ".join(sets[f, w, b])] for f, w, b in order], "boxes": raw,
                       "art": {k: art_of(rows[k]) for k in sorted(kits)}}, indent=0) + "\n"


def read(folder):
    """{kit: {family: (width, boxes)}} of every kit the document names on a finished disc; a family with an empty digit is left out."""
    import nfl_txtr as T
    from mod_editor.core import nfl2k5_number_kerning as nk
    from mod_editor.core import nfl2k5_uniform_art_2026 as art
    from nfl2k5_playbook_position_recode import OuterImage
    out = {}
    with OuterImage(folder) as archive:
        entries = {getattr(e, "name_id", getattr(e, "name_crc", None)): e for e in archive.entries}
        for kit in art.document()["kits"]:
            entry = entries[zlib.crc32((kit + ".IFF").encode("utf-16le")) & 0xFFFFFFFF]
            package = archive.read(entry.virtual_offset, entry.size); chunks = T.parse_chunks(package); out[kit] = {}
            for family in ("jersey", "arm"):
                pictures = {}
                for digit in range(10):
                    index, name = art.PARTS[f"digit_{family}_{digit}"]
                    pictures[digit] = art.picture(T.decode_chunk(package, chunks[index])[0], chunks[index], name)
                boxes = {d: nk.ink(p) for d, p in pictures.items()}
                if all(boxes.values()):
                    out[kit][family] = (pictures[0].shape[1], boxes)
    return out


if __name__ == "__main__":
    Path(sys.argv[2]).write_text(document(read(sys.argv[1])), encoding="utf-8")
