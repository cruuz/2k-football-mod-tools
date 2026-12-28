#!/usr/bin/env python3
"""Author the club cells of the Super Bowl winner's scenes (data/nfl2k5_champion_props).

Every cell is made of real files only: the club's lettering from ``wordmarks/<CLUB>.png`` (SOURCES.txt names each file on
Wikimedia Commons) and the club's current logo from the scorebug's logo set. The tunnel picture is drawn at half its
width (a club's round logo is twice as tall as wide in it), so the cells are squeezed the same way.

    python3 tools/nfl2k5_champion_props_art.py            write the pictures, the manifest and its pin
    python3 tools/nfl2k5_champion_props_art.py --check    fail when a shipped file differs
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "nfl2k5_champion_props"
LOGOS = ROOT / "data" / "nfl2k5_scorebug_assets" / "logos"
MODULE = ROOT / "mod_editor" / "core" / "nfl2k5_champion_props.py"
DRAFT = ROOT / "data" / "nfl2k5_super_bowl_logos" / "events" / "NFL_DRAFT.png"
FONT = Path("/usr/share/fonts/opentype/urw-base35/NimbusSans-Bold.otf")      # only the headline; without it the shipped one stays
CLUBS = ("ARI", "ATL", "BAL", "BUF", "CAR", "CHI", "CIN", "DAL", "DEN", "DET", "GB", "IND", "JAX", "KC", "MIA", "MIN", "NE",
         "NO", "NYG", "NYJ", "LV", "PHI", "PIT", "LAR", "LAC", "SF", "SEA", "TB", "TEN", "WAS", "CLE", "HOU")
LOGO_FILE = {"WAS": "wsh"}
#: true width over drawn width of the two kinds of cells (measured on the retail logos and lettering)
LOGO_SQUEEZE, WORD_SQUEEZE = 2.05, 1.95
WORD_CELL, LOGO_CELLS = (45, 3, 125, 50), ((1, 84, 45, 166), (1, 170, 45, 252))
WHITE = (255, 255, 255)
#: lettering on a painted wall takes the club's light colour, as the retail pictures do
TINT = {"CHI": (200, 56, 3), "KC": (255, 184, 28), "PIT": (255, 182, 18), "NYG": WHITE, "NYJ": WHITE, "MIA": WHITE,
        "GB": (255, 184, 28)}
#: one-colour logos on a wall of the same colour: the clubs' white versions
LOGO_TINT = {"NYG": WHITE, "NYJ": WHITE}
#: the game faces the lower logo the other way; logos with letters in them stay as they are
MIRRORED = ("ARI", "ATL", "BUF", "CAR", "DAL", "DEN", "DET", "HOU", "IND", "JAX", "LAC", "MIA", "MIN", "NE", "PHI", "SEA", "CLE")
#: painted wall rows (y0, y1, colour) and the rail, for the clubs whose colours changed since 2004
WALLS = {
    "BAL": ([[164, 182, [36, 19, 95]]], [36, 19, 95]),
    "LAR": ([[164, 182, [255, 209, 0]], [182, 256, [0, 53, 148]]], [0, 53, 148]),
    "LAC": ([[164, 182, [255, 194, 14]], [182, 200, [0, 128, 198]]], [0, 128, 198]),
    "SEA": ([[164, 182, [105, 190, 40]], [182, 256, [0, 34, 68]]], [0, 34, 68]),
    "NYJ": ([[20, 164, [17, 87, 64]], [182, 200, [17, 87, 64]]], [17, 87, 64]),
    "TEN": ([[164, 182, [68, 149, 210]]], None),
    "WAS": ([[164, 182, [255, 182, 18]], [182, 256, [90, 20, 20]]], [90, 20, 20]),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def png(im):
    buffer = io.BytesIO()
    im.save(buffer, "PNG", optimize=True)
    return buffer.getvalue()


def load(path):
    with Image.open(path) as im:
        im = im.convert("RGBA")
    return im.crop(im.getchannel("A").point(lambda v: 255 * (v > 8)).getbbox())


def place(out, mark, box, squeeze):
    x0, y0, x1, y1 = box
    wide, tall = mark.width / squeeze, mark.height
    k = min((x1 - x0) / wide, (y1 - y0) / tall)
    size = max(1, round(wide * k)), max(1, round(tall * k))
    mark = mark.convert("RGBa").resize(size, Image.Resampling.LANCZOS).convert("RGBA")
    out.alpha_composite(mark, (x0 + (x1 - x0 - size[0]) // 2, y0 + (y1 - y0 - size[1]) // 2))


def tinted(mark, colour):
    if colour is None:
        return mark
    flat = Image.new("RGBA", mark.size, colour + (255,))
    flat.putalpha(mark.getchannel("A"))
    return flat


def club_cells(code):
    out = Image.new("RGBA", (128, 256), (0, 0, 0, 0))
    word = tinted(load(OUT / "wordmarks" / f"{code}.png"), TINT.get(code))
    place(out, word, WORD_CELL, WORD_SQUEEZE)
    logo = load(LOGOS / f"{LOGO_FILE.get(code, code.lower())}.png")
    logo = tinted(logo, LOGO_TINT.get(code))
    for box, turn in zip(LOGO_CELLS, (False, code in MIRRORED)):
        place(out, ImageOps.mirror(logo) if turn else logo, box, LOGO_SQUEEZE)
    return out


def headline(text, size):
    """The headline as a mask, in a heavy grotesque pulled to the retail height and width."""
    font = ImageFont.truetype(str(FONT), 400)
    left, top, right, bottom = font.getbbox(text, stroke_width=14)      # as heavy as the retail headlines
    im = Image.new("L", (right - left, bottom - top), 0)
    ImageDraw.Draw(im).text((-left, -top), text, font=font, fill=255, stroke_width=14)
    out = Image.new("L", size, 0)
    out.paste(im.resize((size[0] - 4, size[1] - 5), Image.Resampling.LANCZOS), (2, 2))
    return out


def build():
    sys.path[:0] = [str(ROOT)]
    from mod_editor.core import nfl2k5_champion_props as props
    files, clubs = {}, {}
    pins = json.loads((OUT / "retail_pins.json").read_text())
    for k, code in enumerate(CLUBS):
        number = 36 if code == "HOU" else k
        files[f"{code}.png"] = png(club_cells(code))
        club = dict(set=number, card="37" if code == "HOU" else f"{k:02d}", retail=pins["clubs"][str(number)])
        if code in WALLS:
            wall, rail = WALLS[code]
            club["wall"] = wall
            if rail:
                club["rail"] = rail
        if code == "WAS":
            club["sign"] = "COMMANDERS"
            club["headline"] = {}
            for name, (x0, y0, x1, y1) in props.HEADLINES.items():
                files[f"WAS_{name}.png"] = (png(headline("COMMANDERS WIN!!!", (x1 - x0, y1 - y0))) if FONT.is_file()
                                            else (OUT / f"WAS_{name}.png").read_bytes())
                club["headline"][name] = f"WAS_{name}.png"
        clubs[code] = club
    draft = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    place(draft, load(DRAFT), (8, 10, 120, 118), 1.0)
    files["draft_logo.png"] = png(draft)
    doc = dict(schema=props.SCHEMA, files={name: sha(raw) for name, raw in sorted(files.items())}, clubs=clubs,
               draft_logo=dict(file="draft_logo.png", retail=pins["draft_logo"]))
    files["manifest.json"] = (json.dumps(doc, indent=1) + "\n").encode()
    return files


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    files = build()
    pin = f'MANIFEST_SHA256 = "{sha(files["manifest.json"])}"'
    code = MODULE.read_text()
    if args.check:
        bad = [n for n, raw in files.items() if not (OUT / n).is_file() or (OUT / n).read_bytes() != raw]
        bad += [] if pin in code else [MODULE.name]
        print(json.dumps(dict(check="differs" if bad else "same", files=bad)))
        return 1 if bad else 0
    for name, raw in files.items():
        (OUT / name).write_bytes(raw)
    MODULE.write_text(re.sub(r'MANIFEST_SHA256 = "[0-9a-f]*"', pin, code))
    print(json.dumps(dict(written=len(files))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
