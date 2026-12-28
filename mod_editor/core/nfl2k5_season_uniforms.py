"""The historic teams' own uniform and its years on Team Select (beta 82).

A historic team is a file with its own list of uniforms: a pair of years for each (team record +0x15A) and the uniform it
starts in (+0x192). Team Select writes the pair below the picture. The original disc's pairs are narrower than the years a
design was worn ("1974 - 1982 UNIFORM" below the Bears of 1985), and its uniform of 2004, which the older half of the teams
since 1994 wears, reads "2004 UNIFORM". Each of these teams was compared with the drawings of its season
(gridiron-uniforms.com, both jerseys), and where the design is the season's, the team's own uniform reads the season, the
same rule as for the classic teams the project adds. Three teams start in another uniform of their club, because the road
jersey of the old one is not the season's: Broncos 1977 (white pants), Vikings 1969 (stripes on the shoulders, white pants),
Giants 2010 (red stripes, its years are named in the club's list already).

Not changed, no uniform on the disc is right: Lions 1953 (no stripes, blue helmet), Steelers 1995 (square numbers, no badge),
Lions 2015 (the lion and the blue of 2009).

The change is made only where the file still holds the pair and the uniform named here. With the season rosters Quick Game
opens a copy of the file ("HTS-"), which gets the same. NFL Moments choose their uniforms by number and are not touched.
"""
from __future__ import annotations

from pathlib import Path
import struct

from . import nfl2k5_historic_styles as hs

SCHEMA = "nfl2k5_season_uniforms/v1"
COPY = "HTS-"
RETAIL_2004 = (2004, 2004)
#: team file -> (uniform it starts in, its years on the disc, uniform it starts in now, its years now)
TEAMS: dict[str, tuple[int, tuple[int, int], int, tuple[int, int]]] = {
    "h-08-1977-broncos-2": (2, (1969, 1973), 1, (1977, 1977)),
    "h-15-1969-vikings-4": (4, (1961, 1962), 3, (1969, 1969)),
    "h-18-2010-giants-9": (8, RETAIL_2004, 9, (2007, 2011)),
}
#: team file -> (uniform, its years on the disc); it reads the season of the file
SEASON: dict[str, tuple[int, tuple[int, int]]] = {
    "h-00-1975-cardinals-3": (3, (1971, 1972)),
    "h-01-1980-falcons-6": (6, (1978, 1979)),
    "h-05-1985-bears-1": (1, (1974, 1982)),
    "h-07-1971-cowboys-4": (5, (1964, 1966)),
    "h-10-1996-packers-2": (2, (1983, 1984)),
    "h-13-1969-chiefs-4": (3, (1970, 1971)),
    "h-14-1984-dolphins-3": (3, (1979, 1980)),
    "h-20-1976-raiders-0": (1, (1966, 1967)),
    "h-20-1983-raiders-0": (1, (1966, 1967)),
    "h-21-1960-eagles-8": (8, (1958, 1959)),
    "h-22-1978-steelers-1": (1, (1968, 1976)),
    "h-24-1980-chargers-4": (4, (1978, 1979)),
    "h-28-1979-oilers-2": (2, (1974, 1975)),
    # the uniform of 2004
    "h-01-2016-falcons-9": (14, RETAIL_2004),
    "h-02-2000-ravens-0": (4, RETAIL_2004),
    "h-04-2003-panthers-0": (3, RETAIL_2004),
    "h-04-2003-panthers-9": (3, RETAIL_2004),
    "h-08-1998-broncos-0": (7, RETAIL_2004),
    "h-15-1998-vikings-0": (7, RETAIL_2004),
    "h-15-1998-vikings-9": (7, RETAIL_2004),
    "h-16-2001-patriots-0": (12, RETAIL_2004),
    "h-16-2001-patriots-9": (12, RETAIL_2004),
    "h-16-2003-patriots-0": (12, RETAIL_2004),
    "h-16-2003-patriots-9": (12, RETAIL_2004),
    "h-16-2007-patriots-9": (12, RETAIL_2004),
    "h-16-2011-patriots-9": (12, RETAIL_2004),
    "h-16-2014-patriots-9": (12, RETAIL_2004),
    "h-16-2016-patriots-9": (12, RETAIL_2004),
    "h-16-2017-patriots-9": (12, RETAIL_2004),
    "h-18-2003-giants-0": (8, RETAIL_2004),
    "h-19-1998-jets-0": (8, RETAIL_2004),
    "h-20-2001-raiders-9": (5, RETAIL_2004),
    "h-22-2008-steelers-9": (6, RETAIL_2004),
    "h-24-1994-chargers-0": (12, RETAIL_2004),
    "h-25-2003-49ers-0": (8, RETAIL_2004),
    "h-27-1999-buccaneers-0": (8, RETAIL_2004),
    "h-27-2002-buccaneers-0": (8, RETAIL_2004),
    "h-28-1999-titans-0": (9, RETAIL_2004),
    "h-28-1999-titans-9": (9, RETAIL_2004),
    # the Eagles have no free number, so theirs stands on 9 and kept that one's words, "2000 Alternate 1"
    "h-21-2004-eagles-0": (9, (2000, 1)),
    "h-21-2010-eagles-9": (9, (2000, 1)),
    "h-21-2017-eagles-9": (9, (2000, 1)),
}
TEAMS.update({name: (style, pair, style, (int(name[5:9]),) * 2) for name, (style, pair) in SEASON.items()})


def edit(raw: bytes, name: str) -> tuple[int, bytes, bytes] | str:
    """(offset in the file, before, after) of the uniform list and the start uniform; "done" or "other" when there is nothing to do."""
    style, pair, new_style, new_pair = TEAMS[name]
    records = hs.team_records(raw)
    hs.require(len(records) == 1 and records[0][1] == name[2:4], f"{name}: not one team of its club")
    start, length = 32 + records[0][0] + hs.TABLE, hs.STYLE - hs.TABLE + 1
    before = raw[start:start + length]
    pairs = [struct.unpack_from("<HH", before, 4 * k) for k in range(hs.MAX_STYLE)]
    if (before[-1], pairs[new_style - 1]) == (new_style, new_pair):
        return "done"
    if (before[-1], pairs[style - 1]) != (style, pair):
        return "other"
    after = bytearray(before)
    struct.pack_into("<HH", after, 4 * (new_style - 1), *new_pair)
    after[-1] = new_style
    return start, before, bytes(after)


def plan(archive) -> tuple[list[tuple[int, bytes, bytes, str]], list[str], list[str]]:
    """([(offset, before, after, file)], files that have it already, files with another list, left alone)."""
    entries = {e.name_id: e for e in archive.entries}
    rows, done, other = [], [], []
    for name, (_style, _pair, new_style, _new_pair) in TEAMS.items():
        kits = all(hs.name_id(f"{name[2:4]}{side}{new_style}.iff") in entries for side in "ha")
        for prefix in ("", COPY):
            entry = entries.get(hs.name_id(f"{prefix}{name}.iff"))
            if entry is None:
                continue
            found = edit(archive.read(entry.virtual_offset, entry.size), name) if kits else "other"
            if isinstance(found, str):
                (done if found == "done" else other).append(prefix + name)
            else:
                rows.append((entry.virtual_offset + found[0], *found[1:], prefix + name))
    return rows, done, other


def apply_to_image(image: Path | str) -> dict:
    """Writes the lists; every place is read back, and a fault puts all of them back."""
    from tools.nfl2k5_playbook_position_recode import OuterImage
    try:
        opened = OuterImage(Path(image), writable=True)
        archive = opened.__enter__()
    except (ValueError, OSError):
        return dict(schema=SCHEMA, state="other_image", written=[], other=[])
    written = []
    try:
        rows, done, other = plan(archive)
        try:
            for at, before, after, name in rows:
                written.append((at, before))
                hs.require(archive.write(at, after) == len(after) and archive.read(at, len(after)) == after, f"{name}: read-back differs")
        except BaseException:
            for at, before in reversed(written):
                archive.write(at, before)
            raise
    finally:
        opened.__exit__(None, None, None)
    return dict(schema=SCHEMA, state="applied", written=[row[3] for row in rows], already=done, other=other)


__all__ = ["SCHEMA", "SEASON", "TEAMS", "apply_to_image", "edit", "plan"]
