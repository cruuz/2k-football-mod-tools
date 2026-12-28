"""Every list page of the original: a column that is a PICTURE (box, arrow, club mark, bar) must have somebody who draws it in the new look.

On 12/24 the new tables showed words only, and eight pages had lost their check boxes, arrows or club marks without anybody noticing. The kind of a
column stands in the page's own records: page + 0x14 -> frames of five words -> frame + 0xF4 -> table -> + 0x9C columns, ending with 0; first byte =
kind; kind 10 has its own drawing function at + 0x5C. So the list is read from the program and a page nobody has judged fails here."""
import os
import re
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402

XBE = Path(os.getenv("MENU_LOOK_XBE", "/media/user/Storage/2K5-project/beta81-feedback-1222/roster6/work/disc/rosterv6_disc.xbe"))
WORDS, BOX, BAR, OWN = {0, 1, 2, 3, 4, 5, 8, 9}, 6, 7, 10
CORE = "tools/menu_look/pages.c"
# page: who draws its picture cells now (a file that must name the page, or the core's table, which must name the cell's function)
DRAWN = {
    0x4FAA90: CORE, 0x509710: CORE, 0x5195F0: CORE, 0x53EDD8: CORE, 0x52F9FC: CORE, 0x52FF34: CORE, 0x52071C: CORE, 0x55373C: CORE,
    0x577888: CORE, 0x577A28: CORE, 0x577BC8: CORE, 0x589D80: CORE, 0x561448: CORE, 0x560DC0: CORE, 0x5623C0: CORE,
    0x53CC1C: "tools/mynfl_pages/tables.c", 0x571E58: "tools/roster_table/roster.c", 0x5755A4: "tools/profile_pages/extras.h",
}
# never opened by a player without Xbox Live, or by nobody at all (no word in the program names the page)
NOT_REACHED = {0x52B588: "players and friends, online", 0x54F9FC: "match finder, online", 0x589558: "schedule of an online season",
               0x537B7C: "no caller", 0x537BD0: "no caller", 0x537C24: "no caller", 0x58D3AC: "no caller", 0x58D400: "no caller",
               0x523C38: "Crib shop, cut with \"only the Trophy Room\" in all three presets (5B2, 12/24)"}
OTHER_AREA = {0x529AE0: "ESPN 25th Anniversary, drawn whole by moments_look"}


def word(image, va):
    try:
        return struct.unpack("<I", image.read(va, 4))[0]
    except Exception:
        return 0


def columns(image, page):
    frame = word(image, page + 0x14)
    while frame and word(image, frame):
        at = word(image, word(image, frame) + 0xF4) + 0x9C
        for _ in range(40):
            record = word(image, at) if at > 0x10000 else 0
            if not record:
                break
            kind = word(image, record) & 0xFF
            yield kind, word(image, record + 0x5C) if kind == OWN else 0
            at += 4
        frame += 20


@pytest.fixture(scope="module")
def pages():
    if not XBE.exists():
        pytest.skip("needs a 128 MB executable (MENU_LOOK_XBE)")
    data = XBE.read_bytes()
    image = XbeImage(data)
    found = {}
    for hit in re.finditer(re.escape(struct.pack("<I", 0xF40F0)), data):          # the engine of the list pages stands at page + 8
        va = image.va_for_offset(hit.start())
        if va and 0x4E0000 < va < 0x5A0000 and va % 4 == 0:
            found[va - 8] = list(columns(image, va - 8))
    return found


def test_the_list_is_whole(pages):
    assert len(pages) > 150 and sum(bool(c) for c in pages.values()) > 150
    assert {k for c in pages.values() for k, _ in c} <= WORDS | {BOX, OWN}         # no list of the game uses a bar (7)


def test_every_picture_cell_has_somebody_who_draws_it(pages):
    core = (ROOT / CORE).read_text().lower()
    open_ = []
    for page, cells in pages.items():
        special = {0x16F8A0 if k == BOX else draw for k, draw in cells if k in (BOX, BAR, OWN)}
        if not special or page in NOT_REACHED or page in OTHER_AREA:
            continue
        who = DRAWN.get(page)
        if who == CORE:
            open_ += [f"{page:#x}: cell {f:#x}" for f in special if f"{f:#x}" not in core]
        elif not who or f"{page:#x}" not in (ROOT / who).read_text().lower():
            open_.append(f"{page:#x}: nobody ({', '.join(map(hex, special))})")
    assert not open_
    assert not set(DRAWN) - {p for p, c in pages.items() if any(k in (BOX, OWN) for k, _ in c)}


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-rs"]))
