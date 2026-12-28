"""A real MyNFL save in the offline previews: the game's own two functions put it back (0xC5800 season, 0x2D0CE0 front office).

The save is a SAVEGAME.DAT of a league on our disc; MYNFL_SAVE names it. Nothing in it is made up by the preview.
"""
import os
from pathlib import Path
import struct
import tempfile

SAVE = Path(os.getenv("MYNFL_SAVE", "/media/user/Storage/2K5-project/b81-mynfl-pages/run/save/visit_league_0.dat"))
SEASON_SIZE = 0x83DC


def body(disc, save=SAVE):
    """The roster of the save as the disc would carry it, for menus.Page. The arena keeps its own relative pointers."""
    data = Path(save).read_bytes()
    arena, = struct.unpack_from("<I", data, 0x2E4)
    f = tempfile.NamedTemporaryFile(prefix="mynfl_roster_", delete=False)
    f.write(Path(disc).read_bytes()[:0x40] + data[0x320:0x300 + arena])
    f.close()
    return Path(f.name)


def restore(page, save=SAVE):
    data = Path(save).read_bytes()
    arena, = struct.unpack_from("<I", data, 0x2E4)
    at = page.alloc(len(data) - 0x300 - arena)
    page.uc.mem_write(at, data[0x300 + arena:])
    page.uc.mem_write(0xE5FF80, data[:0x2E0])
    page.call(0xC5800, ecx=at, budget=60_000_000)
    page.call(0x2D0CE0, ecx=at + SEASON_SIZE, budget=60_000_000)
    clubs = [page.team(i) for i in range(32)]
    mine = [i for i in range(32) if page.get(0xE5775C + 4 * i)]
    return clubs, mine


def league(page, menus, save=SAVE, club=None):
    """Put the save back and open it as the desk does: the person's club, this week, the schedule tables' own week."""
    clubs, mine = restore(page, save)
    names = [t.abbreviation for t in page.doc.teams[:32]]
    me = names.index(club) if club else mine[0]
    if club:
        for i in range(32):
            page.put(0xE5775C + 4 * i, int(i == me))
    page.logos = {page.text_at(page.get(clubs[i] + 0x10C)): menus.F / f"espn/x/cdn/dark/{dict(LAR='lar', WAS='wsh').get(a, a.lower())}.png"
                  for i, a in enumerate(names)}
    week, weeks = page.get(0xE576B4), page.get(0xE576B0)
    for va, v in {0xE576C0: week, 0xE576CC: clubs[me], 0xE3C0A0: clubs[me], 0xC177EC: 1, 0xC178F8: 1, 0xC177F0 + 0xA4: weeks,
                  0xC177F0 + 0xBC: week}.items():
        page.put(va, v)
    return clubs[me]
