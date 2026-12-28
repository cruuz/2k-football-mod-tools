#!/usr/bin/env python3
"""Draw the board cells of the Anniversary games that are no Super Bowls (author time only).

The 2004 game plays its classic games in the stadiums of 2004, so Pittsburgh 1972 stands under HEINZ FIELD and the
St. Louis Cardinals of 1987 play between Raiders signs. Each cell listed here loses the wrong words: the board stays, plain, in
its own colour. No sign is guessed: a name of the day would need a photo of that sign. The one flag is Missouri's own
(public domain, commons.wikimedia.org/wiki/File:Flag_of_Missouri.svg), the fans' cloths of St. Louis carry the home club's
name. The result goes into the "moments" list of data/nfl2k5_super_bowl_walls/manifest.json; the build paints the
listed boxes and keeps every other texel of the disc.

    python3 tools/nfl2k5_moment_signs_art.py --missouri FLAG.png [--rows 13,4]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import nfl2k5_super_bowl_walls_art as art  # noqa: E402

OUT = ROOT / "data/nfl2k5_super_bowl_walls"
RED, WHITE = (152, 24, 48), (240, 240, 242)     # the Cardinals' red
FLAGS = {}


def plain(*colour):
    """The board without words: its own colour, a little darker towards the lower edge."""
    def draw(w, h):
        shade = np.linspace(1.03, 0.97, h)[:, None, None]
        return np.clip(np.broadcast_to(np.asarray(colour, float), (h, w, 3)) * shade, 0, 255)
    return draw


def lattice(w, h):
    """The glazed arch over the Coliseum's scoreboard without the sponsor's name: panes, frame and the base with its lamps."""
    out = plain(91, 88, 117)(w, h).copy()
    out[:, 7::16] = out[12::14, :] = (112, 110, 140)
    out[h - 13:h - 11] = (134, 132, 158)
    out[h - 11:] = (84, 82, 106)
    for x in range(12, w, 26):
        out[h - 8:h - 5, x:x + 3] = (206, 206, 216)
    return out


def ribbed(colour, period, depth):
    """Corrugated sheet: the plain wall the letters stood on."""
    def draw(w, h):
        x = np.arange(w)
        rib = np.where(x % period < (period + 1) // 2, depth, -depth)[None, :, None]
        return np.clip(np.broadcast_to(np.asarray(colour, float), (h, w, 3)) + rib, 0, 255)
    return draw


def cloth(text, colour, letters):
    """A fan's cloth with the home club's name."""
    def draw(w, h):
        s = art.SCALE
        im = art.cloth(w * s, h * s, colour, seed=len(text), folds=3)
        art.paste_c(im, art.fit(art.solid(art.text_mask(text, 300, art.COND, 0.04), letters), w * s * 0.80, h * s * 0.50),
                    w * s / 2, h * s / 2)
        return np.asarray(im.resize((w, h), Image.LANCZOS).convert("RGB"), float)
    return draw


def missouri(w, h):
    return np.asarray(FLAGS["missouri"].resize((w, h), Image.LANCZOS).convert("RGB"), float)


def oakland(raiders):
    """Three signs named the Coliseum after a sponsor of 1998; the maker's own board is plain too."""
    cells = [((0, 30, 128, 36), plain(248, 248, 251)), ((66, 38, 127, 50), plain(232, 224, 226))]
    if not raiders:
        cells.insert(0, ((1, 12, 127, 28), plain(230, 229, 237)))
    return {"ad_bb03": ((128, 64), "source", [((0, 0, 128, 64), lattice)]),
            "banner02": ((128, 128), "opaque", cells)}


ST_LOUIS = dict(oakland(False), **{
    "ad_bb02": ((256, 256), "opaque", [((79, 1, 175, 30), plain(218, 219, 220)), ((126, 33, 176, 67), missouri),
                                       ((66, 130, 178, 216), plain(79, 77, 105))]),
    "LIGHT_banner03": ((128, 128), "opaque", [((0, 27, 128, 42), plain(214, 216, 215)), ((0, 43, 128, 59), plain(214, 216, 215)),
                                              ((0, 60, 128, 76), plain(67, 123, 58)), ((0, 78, 128, 88), plain(87, 141, 156)),
                                              ((0, 90, 128, 104), plain(70, 82, 85))]),
    "banner_home_team": ((128, 128), "source", [((0, 0, 128, 64), cloth("GO CARDINALS!", WHITE, RED)),
                                                ((0, 64, 128, 128), cloth("ST. LOUIS", RED, WHITE))]),
    "banner_home_player": ((256, 128), "source", [((0, 0, 126, 64), cloth("CARDINALS", RED, WHITE)),
                                                  ((126, 0, 256, 64), cloth("ST. LOUIS", WHITE, RED)),
                                                  ((0, 64, 256, 128), cloth("ST. LOUIS CARDINALS", WHITE, RED))]),
    "banner_away_team": ((128, 128), "source", [((0, 0, 128, 64), cloth("CARDINALS", WHITE, RED)),
                                                ((0, 64, 128, 128), cloth("GO CARDINALS!", RED, WHITE))]),
})
DENVER = {"screen": ((128, 128), "opaque", [((0, 5, 104, 28), ribbed((176, 176, 176), 6, 3)),
                                            ((24, 30, 128, 54), ribbed((176, 176, 176), 6, 3)),
                                            ((5, 58, 128, 71), plain(52, 49, 52))])}
RED_CELL = plain(210, 45, 56)
BUFFALO = {"stadium_name": ((64, 64), "opaque", [((32, 2, 63, 14), RED_CELL), ((0, 18, 31, 30), RED_CELL),
                                                 ((32, 18, 63, 30), RED_CELL), ((0, 34, 31, 46), RED_CELL),
                                                 ((32, 34, 63, 46), RED_CELL), ((0, 50, 31, 62), RED_CELL)])}


def lambeau(list_colour, plate, shield=False):
    """``shield``: the league's board on this sheet gets the shield of the game's season here, because the build's step for
    today's shield only repaints a sheet that is still the original one."""
    lists = [((79, 9, 161, 60), plain(*list_colour)), ((171, 9, 255, 60), plain(*list_colour))]
    if shield:
        lists.append((SHIELD_CELL, plain(24, 24, 24)))
    return {"LIGHT_ad_bb01": ((256, 256), "opaque", lists),
            "ad_bb02": ((128, 128), "opaque", [((17, 18, 49, 50), plain(215, 221, 216)), ((65, 1, 128, 19), plain(*plate)),
                                               ((65, 21, 128, 42), plain(*plate))])}


SHIELD_CELL, SHIELD_BOX = (134, 203, 192, 250), [142, 205, 180, 249]

#: row: (name in the build log, {material: (native size, alpha mode, [(box, painter)])})
MOMENTS = {
    13: ("St. Louis 1987", ST_LOUIS),
    4: ("Pittsburgh 1972", {
        "ad_bb01": ((256, 256), "opaque", [((0, 0, 192, 76), plain(42, 40, 43))]),
        "LIGHT_ad_bb02": ((256, 256), "opaque", [((174, 172, 256, 256), plain(98, 91, 112))])}),
    33: ("Foxborough 2002", {"stadium_name": ((128, 128), "art", None)}),
    11: ("Cleveland 1987", {"lambert39": ((128, 128), "opaque", [((1, 1, 127, 11), plain(66, 63, 64))])}),
    37: ("Seattle 2011", {"lambert69": ((64, 64), "opaque", [((0, 0, 64, 41), plain(11, 11, 11))]),
                          "lambert73": ((128, 128), "opaque", [((0, 92, 128, 127), ribbed((168, 174, 172), 2, 6))])}),
    16: ("Denver, January 1992", DENVER), 17: ("Denver, October 1992", DENVER), 19: ("Denver 1994", DENVER),
    39: ("Denver, January 2013", DENVER),
    18: ("Buffalo, January 1993", BUFFALO), 20: ("Buffalo 1997", BUFFALO), 31: ("Buffalo 2022", BUFFALO),
    10: ("Washington 1983", {"banner01": ((256, 256), "opaque", [((2, 78, 254, 92), plain(116, 51, 71))])}),
    2: ("Oakland 1968", oakland(True)), 5: ("Oakland 1974", oakland(True)),
    3: ("Kansas City 1971", {
        "wall01": ((128, 128), "opaque", [((0, 49, 126, 62), plain(20, 18, 22))]),
        "ad01": ((256, 256), "opaque", [((107, 211, 206, 230), plain(228, 223, 222))])}),
    26: ("Minneapolis, January 1999", {
        "sign02": ((256, 256), "opaque", [((4, 8, 220, 80), plain(0, 0, 0)), ((3, 174, 109, 253), plain(253, 253, 253))]),
        "sign03": ((256, 256), "opaque", [((223, 3, 254, 217), plain(253, 253, 253))])}),
    1: ("Green Bay, December 1967", lambeau((67, 83, 103), (97, 110, 107))),
    41: ("Green Bay, January 2015", lambeau((27, 49, 76), (51, 69, 66), shield=True)),
    8: ("Miami, January 1982", {"midwall01": ((64, 64), "opaque", [((7, 0, 64, 16), plain(87, 117, 141))])}),
}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--missouri", required=True, help="the flag of Missouri as a PNG")
    ap.add_argument("--rows", help="comma-separated rows that belong into the list (default: all)")
    a = ap.parse_args(argv)
    FLAGS["missouri"] = Image.open(a.missouri).convert("RGBA")
    catalog = {m["row"]: m for m in json.loads((ROOT / "data/nfl2k5_espn25_fields.json").read_text())["moments"]}
    only = [int(r) for r in a.rows.split(",")] if a.rows else list(MOMENTS)
    doc = json.loads((OUT / "manifest.json").read_text())
    moments, drawn = [], {}
    for row in sorted(only):
        name, sheets = MOMENTS[row]
        m, textures = catalog[row], []
        for material, (size, alpha, cells) in sheets.items():
            base = np.zeros((size[1], size[0], 4), np.uint8)
            for box, painter in cells or ():
                x0, y0, x1, y1 = box
                base[y0:y1, x0:x1, :3] = np.round(painter(x1 - x0, y1 - y0)).astype(np.uint8)
                base[y0:y1, x0:x1, 3] = 255
            rel = drawn.get(base.tobytes())
            if rel is None:             # the same picture serves every game of a stadium
                rel = drawn[base.tobytes()] = f"row{row:02d}/{material}.png"
                (OUT / rel).parent.mkdir(exist_ok=True)
                Image.fromarray(base, "RGBA").save(OUT / rel, optimize=True)
            entry = dict(material=material, file=rel, size=list(size), alpha=alpha,
                         painter="clear" if cells is None else "plain board" if alpha != "source" or len(cells) == 1 else "fans' cloths",
                         sha256=hashlib.sha256((OUT / rel).read_bytes()).hexdigest())
            if cells and not (len(cells) == 1 and cells[0][0] == (0, 0) + tuple(size)):
                entry["areas"] = [list(box) for box, _ in cells]
            if any(box == SHIELD_CELL for box, _ in cells or ()):
                entry["slots"] = [dict(kind="shield", key="nfl", box=SHIELD_BOX)]
            textures.append(entry)
        moments.append(dict(row=row, event=name, date=m["date"], season=m["season"], venue=m["venue"],
                            source_kind=m["source_kind"], source_prefix=m["source_prefix"], textures=textures))
    doc["moments"] = moments
    (OUT / "manifest.json").write_text(json.dumps(doc, indent=1) + "\n", newline="\n")
    print("MOMENT_SIGNS_ART_OK", len(moments), "games,", len(drawn), "pictures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
