"""The small y of MyNFL in the original game's own menus (beta 81, LITE and every build without the new menus). USA retail.

The game turns the headings and rows of its menus into capitals (0x30F20: a to z only) before it draws them, and the small
letters of its three wide menu fonts (font5, font6 and font7 of global.iff) are small capitals. So "MyNFL" stood there as
MYNFL. Those three fonts have the signs 0x21 to 0x7E; the game's own font2 and font8 go one further, to 0x7F, a sign no
keyboard of the game types and no text of the game holds. This step

* gives the three fonts that one more sign: a small y with its tail under the line, drawn here in each font's own weight, in
  free room of the font's picture;
* gives font3 the same sign for its own true small y: the row MyNFL Status of The Front Office is set in that narrow font. The
  seven texts are set in no other font (each of their pages was looked at in the game); font4 and font8 belong to the scorebar;
  each record fits in the unused end of the font's data, so nothing grows and no other letter changes by a byte;
* writes that sign for the y in the seven texts of nfl2k5_modern_naming that the game draws in capitals (ROWS).

Not on a disc with the new menus (nfl2k5_menu_look), which write the names right by themselves, and not on one with MyCareer,
whose labels use 0x7F as a gap between words because the fonts have no such sign (nfl2k5_my_career_mode.GAP). There the seven
texts and the four fonts stay, or become again, as they were.
A disc whose fonts are not the game's own is left as it is, texts included.
"""
from __future__ import annotations

import hashlib
import os
import struct

from . import platform_compat as io

SIGN, SIGN_CODE = "\x7f", 0x7F
GLOBAL, LAST_BEFORE, RECORD = 3, 0x7E, 96
ROWS = {0xE7D5B0: "the row MyNFL of Game Modes", 0xE7DACC: "the heading of MyNFL Options", 0xE7DFE4: "the row MyNFL Options",
        0xE7F954: "the row Save MyNFL", 0xE9ACF4: "the row MyNFL Status", 0xE9CD18: "the heading of MyNFL Settings",
        0xEB98D0: "the heading of MyNFL Status"}
# name: (sha256 of the unpacked font, width and height of its picture, place of the new letter in it, pen). The pen in tenths
# of a point: right edge of the letter, thickness of its strokes measured level, thickness of the tail; its top is row 10, the
# line it stands on 23.4, the end of the tail 28.6 (capitals stand from 6 to 23.4).
FONTS = {
    "font5": ("19710938c6095a92d363880e9b3d5ae89f32abbc0e369c4d5f6fda81596e8a99", 256, 128, (200, 104), (150, 33, 26)),
    "font6": ("c2593f3aae285dbe4b15ae35d987640ba0ef10b146dacbdd5d6464d3797ced3e", 256, 128, (200, 104), (150, 43, 33)),
    "font7": ("17ee70f82c080f6d392b2063a226edc513e2399c3b535a6d6e80d317bcaa313b", 256, 256, (200, 220), (180, 60, 38)),
}
# the font with a true small y: (sha256 of the unpacked font, width and height of its picture)
SAME = {
    "font3": ("330765bb8482457120520cdb9d354a91d6e615f2ae75c9fa93b4542a3882282c", 256, 128),
}
ALL = {**{name: font[:3] for name, font in FONTS.items()}, **SAME}
TOP, LINE, END, TALL = 100, 234, 286, 19               # rows 10 to 29 of the letter's line


class SmallYError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise SmallYError("the small y of MyNFL: " + message)


def _outline(pen):
    """The strokes of the y as polygons, in tenths of a point."""
    right, thick, tail = pen
    middle = (right - thick) // 2                       # left edge of both strokes where they meet, on the line
    lean = lambda y: (right - thick) + (middle - (right - thick)) * (y - TOP) // (LINE - TOP)   # left edge of the long stroke
    low = END - tail
    foot = lean(END) - tail - tail // 2
    return [[(0, TOP), (thick, TOP), (middle + thick, LINE), (middle, LINE)],
            [(right - thick, TOP), (right, TOP), (lean(low) + thick, low), (lean(END) + thick - tail, END), (lean(END) - tail // 2, END), (lean(low), low)],
            [(foot, low), (lean(low) + thick, low), (lean(END) + thick - tail, END), (foot, END)]]


def draw(pen):
    """The letter as rows of 0 to 15: each point's share of ink, counted on 16 x 16 places in whole numbers (same everywhere)."""
    shapes = [[(320 // 10 * x, 320 // 10 * (y - TOP)) for x, y in shape] for shape in _outline(pen)]
    wide = -(-pen[0] // 10)

    def inside(shape, x, y):
        odd = False
        for (ax, ay), (bx, by) in zip(shape, shape[1:] + shape[:1]):
            if (ay > y) != (by > y):
                side = (x - ax) * (by - ay) - (bx - ax) * (y - ay)
                odd ^= (side < 0) == (by > ay)
        return odd
    rows = []
    for row in range(TALL):
        line = []
        for column in range(wide):
            ink = sum(any(inside(s, 320 * column + 20 * i + 10, 320 * row + 20 * j + 10) for s in shapes)
                      for i in range(16) for j in range(16))
            line.append((ink * 15 + 128) // 256)
        rows.append(bytes(line))
    return rows


def _tools():
    from . import nfl2k5_modern_metlife as mm
    return mm, mm._tools()[0]


def _places(decoded):
    """(offset of the font's head, of its range of signs, of its first letter)"""
    head = 0x14 + struct.unpack_from("<I", decoded, 0x14)[0] - 1
    ranges = head + 8 + struct.unpack_from("<I", decoded, head + 8)[0] - 1
    return head, ranges, ranges + 4 + struct.unpack_from("<I", decoded, ranges + 4)[0] - 1


def add_letter(decoded, name):
    """The unpacked font with the sign 0x7F; only the game's own font is taken."""
    digest, width, height = ALL[name]
    require(hashlib.sha256(decoded).hexdigest() == digest, f"{name} is not the game's own")
    _mm, tx = _tools()
    out = bytearray(decoded)
    head, ranges, letters = _places(decoded)
    system = len(decoded) - 1024 - width * height
    record, other = letters + (SIGN_CODE - 0x21) * RECORD, letters + (ord("v" if name in FONTS else "y") - 0x21) * RECORD
    require(struct.unpack_from("<HHI", decoded, head)[1:] == (LAST_BEFORE, 1) and record + RECORD <= system
            and set(decoded[record:record + RECORD]) == {0xFF}, f"{name} has no free record")
    out[record:record + RECORD] = decoded[other:other + RECORD]          # the font's own y, or the advance and left edge of its v
    if name in FONTS:
        (left, top), pen = FONTS[name][3:]
        rows = draw(pen)
        wide = len(rows[0])
        picture = bytearray(tx.unswizzle_2d(bytes(decoded[system:system + width * height]), width, height, 1))
        require(not any(any(picture[y * width + left - 2:y * width + left + wide + 2]) for y in range(top - 2, top + TALL + 2)),
                f"{name} has no free room in its picture")
        for i, line in enumerate(rows):
            picture[(top + i) * width + left:(top + i) * width + left + wide] = line
        out[system:system + width * height] = tx.swizzle_2d(bytes(picture), width, height, 1)
        x, y = struct.unpack_from("<2f", decoded, other + 16)
        corners = list(struct.unpack_from("<16f", decoded, other + 16))
        for at in range(0, 16, 4):
            corners[at] = x if corners[at] == x else x + wide
            corners[at + 1] = TOP / 10 if corners[at + 1] == y else TOP / 10 + TALL
        struct.pack_into("<16f4f", out, record + 16, *corners, left / width, top / height, (left + wide) / width, (top + TALL) / height)
    struct.pack_into("<H", out, head + 2, SIGN_CODE)
    struct.pack_into("<H", out, ranges + 2, SIGN_CODE)
    return bytes(out)


def _fonts(outer):
    """{name: (chunk, unpacked)} of the four fonts of global.iff"""
    _mm, tx = _tools()
    found = {}
    for chunk in tx.parse_chunks(outer, allow_trailing=True):
        if chunk.kind == "FONT":
            decoded = tx.decode_chunk(outer, chunk)[0]
            name = bytes(decoded[32:64]).decode("utf-16le", "replace").split("\0")[0]
            if name in ALL and name not in found:
                found[name] = chunk, bytes(decoded)
    return found


def fonts_status(outer):
    """'retail', 'applied' or 'foreign'"""
    found = _fonts(outer)
    if set(found) != set(ALL):
        return "foreign"
    states = set()
    for name, (_chunk, decoded) in found.items():
        own = _without(decoded, name) if _has_sign(decoded, name) else decoded
        if hashlib.sha256(own).hexdigest() != ALL[name][0]:
            return "foreign"
        states.add("retail" if own is decoded else "applied" if add_letter(own, name) == decoded else "foreign")
    return states.pop() if len(states) == 1 else "foreign"


def _has_sign(decoded, name):
    _digest, width, height = ALL[name]
    if len(decoded) <= 1024 + width * height:
        return False
    head, ranges, _letters = _places(decoded)
    return struct.unpack_from("<HHI", decoded, head)[1:] == (SIGN_CODE, 1)


def _without(decoded, name):
    """The game's own font back out of one with the sign."""
    _digest, width, height = ALL[name]
    _mm, tx = _tools()
    out = bytearray(decoded)
    head, ranges, letters = _places(decoded)
    system = len(decoded) - 1024 - width * height
    record = letters + (SIGN_CODE - 0x21) * RECORD
    out[record:record + RECORD] = b"\xff" * RECORD
    struct.pack_into("<H", out, head + 2, LAST_BEFORE)
    struct.pack_into("<H", out, ranges + 2, LAST_BEFORE)
    if name in SAME:
        return bytes(out)
    (left, top), pen = FONTS[name][3:]
    picture = bytearray(tx.unswizzle_2d(bytes(decoded[system:system + width * height]), width, height, 1))
    wide = -(-pen[0] // 10)
    for y in range(top, top + TALL):
        picture[y * width + left:y * width + left + wide] = bytes(wide)
    out[system:system + width * height] = tx.swizzle_2d(bytes(picture), width, height, 1)
    return bytes(out)


def font_changes(outer, sign=True):
    """[(offset in global.iff, before, after)] for the four fonts, with the sign or without it; [] when they are so already."""
    state = fonts_status(outer)
    require(state != "foreign", "the fonts are not the game's own")
    if state == ("applied" if sign else "retail"):
        return []
    mm, tx = _tools()
    out = []
    for name, (chunk, decoded) in _fonts(outer).items():
        new = add_letter(decoded, name) if sign else _without(decoded, name)
        before = mm.scene_span(outer, chunk)
        after = mm.fit_span(before, new)[0]
        require(len(after) == len(before) and bytes(tx.decode_chunk(after, tx.parse_chunks(after, allow_trailing=True)[0])[0]) == new,
                f"{name} does not fit its place on the disc")
        out.append((chunk.offset, bytes(before), bytes(after)))
    return out


# --- the seven texts --------------------------------------------------------------------------------------------------

def signed(name):
    """A name's bytes (UTF-16, fixed length) with the sign in the place of MyNFL's y"""
    return name.replace("MyNFL".encode("utf-16le"), f"M{SIGN}NFL".encode("utf-16le"))


def text_forms(cell):
    """(with the plain y, with the sign) of one of the seven, at its fixed length"""
    from . import nfl2k5_modern_naming as naming
    plain = naming._encoded(cell, True)
    return plain, signed(plain)


def _cells():
    from . import nfl2k5_modern_naming as naming
    cells = [c for c in naming.manifest()["cells"] if c.get("va") in ROWS]
    require(len(cells) == len(ROWS), "the table of names changed")
    return cells


def texts_status(xbe):
    """'plain', 'applied' or 'foreign' (also: not this Studio's names)"""
    from . import nfl2k5_rdata_sites as rdata
    states = set()
    for cell in _cells():
        at = rdata.offset_of(xbe, cell["va"])
        plain, signed = text_forms(cell)
        found = bytes(xbe[at:at + len(plain)])
        if plain != signed:
            states.add("plain" if found == plain else "applied" if found == signed else "foreign")
    return states.pop() if len(states) == 1 else "foreign"


def set_texts(xbe, sign):
    """The program with the seven texts in one form; nothing else changes but their section's own checksum."""
    from . import nfl2k5_modern_naming as naming
    from . import nfl2k5_rdata_sites as rdata
    from .nfl2k5_bump_strength import _sections, section_digest
    require(texts_status(xbe) != "foreign", "the seven names are not this Studio's")
    out = bytearray(xbe)
    for cell in _cells():
        at = rdata.offset_of(xbe, cell["va"])
        new = text_forms(cell)[bool(sign)]
        out[at:at + len(new)] = new
    if out != xbe:
        section = _sections(xbe)[naming.manifest()["xbe_section"]["index"]]
        out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    return bytes(out)


def wanted(xbe):
    """Is this a program that needs the sign? This Studio's names, the game's own menus, no MyCareer."""
    from . import nfl2k5_menu_look as menu_look
    from . import nfl2k5_my_career as my_career
    return texts_status(xbe) != "foreign" and menu_look.status(xbe) == "retail" and my_career.status(xbe) == "retail"


# --- the disc (the build's own copy) ----------------------------------------------------------------------------------

def _read(archive):
    from .nfl2k5_throw_tuning import image_xbe_extent
    entry = archive.entries[GLOBAL]
    offset, size = image_xbe_extent(archive._fd, os.fstat(archive._fd).st_size)
    return entry.virtual_offset, archive.read(entry.virtual_offset, entry.size), offset, io.pread(archive._fd, size, offset)


def image_status(path):
    """'applied' (fonts and texts), 'plain' (texts with the plain y, whatever the fonts) or 'foreign'"""
    from .nfl2k5_roster_records import _outer_image
    try:
        with _outer_image()(path) as archive:
            _at, outer, _offset, xbe = _read(archive)
        texts = texts_status(xbe)
        return "applied" if texts == "applied" and fonts_status(outer) == "applied" else "plain" if texts == "plain" else "foreign"
    except (OSError, ValueError, IndexError, struct.error):
        return "foreign"


def apply_to_image(path):
    """The last word on the seven names and their letter: both, or neither (wanted)."""
    from .nfl2k5_roster_records import _outer_image
    with _outer_image()(path, writable=True) as archive:
        at, outer, offset, xbe = _read(archive)
        texts, fonts = texts_status(xbe), fonts_status(outer)
        sign = fonts != "foreign" and wanted(xbe)
        changes = font_changes(outer, sign) if fonts != "foreign" and texts != "foreign" else []
        new = set_texts(xbe, sign) if texts != "foreign" else xbe
        if not changes and new == xbe:
            return dict(state="applied" if sign else "left", texts=texts, fonts=fonts, changed_spans=0)

        def letters():
            for where, before, after in changes:
                require(archive.read(at + where, len(before)) == before and archive.write(at + where, after) == len(after)
                        and archive.read(at + where, len(after)) == after, "a font was not written")

        def names():
            if new != xbe:
                require(io.pwrite(archive._fd, new, offset) == len(new) and io.pread(archive._fd, len(new), offset) == new, "the names were not written")
        for write in (letters, names) if sign else (names, letters):       # never the sign without its letter
            write()
        os.fsync(archive._fd)
        _at, outer, _offset, xbe = _read(archive)
    require(texts_status(xbe) == ("applied" if sign else "plain") and (fonts == "foreign" or fonts_status(outer) == ("applied" if sign else "retail")),
            "the disc does not read back as written")
    return dict(state="applied" if sign else "plain", changed_spans=len(changes) + (new != xbe or texts != texts_status(xbe)) * len(ROWS))
