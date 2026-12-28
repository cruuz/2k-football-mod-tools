#!/usr/bin/env python3
"""Put the real Super Bowl logos on the anniversary fields' midfield.

The four games with their own midfield mark (XXV, XXXII, XXXIV, XXXVI) and LIV (the NFL 100 mark over the shield) fill the
sheet; the build lays them out at the size measured for that game (``midfield_yd``). No Super Bowl had a logo in the
sideline strips, so those are empty. Where the period NFL shield stood at midfield (XXIII, XXXVIII, XLII) the shipped
picture is empty too: the shield is read from the user's own disc, and the build stops without it.

    python3 tools/nfl2k5_espn25_event_art.py      then      python3 tools/nfl2k5_super_bowl_logo_set.py
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]

DATA = ROOT / "data/nfl2k5_espn25_fields"
LOGOS = ROOT / "data/nfl2k5_super_bowl_logos/super_bowl"
MIDFIELD = {15: None, 21: None, 22: None, 23: None, 46: DATA / "source/nfl100_liv.png"}
PERIOD_SHIELD_ROWS = (14, 27, 34)


def full(path):
    """The mark stretched over the 256 x 256 sheet inside a three texel margin."""
    with Image.open(path) as im:
        im = im.convert("RGBA")
    im = im.crop(im.getchannel("A").point(lambda v: 255 * (v > 8)).getbbox())
    out = Image.new("RGBA", (256, 256))
    out.paste(im.convert("RGBa").resize((250, 250), Image.Resampling.LANCZOS).convert("RGBA"), (3, 3))
    return out


def main():
    rows = {r["row"]: r["event"] for r in
            json.loads((ROOT / "data/nfl2k5_super_bowl_fields/manifest.json").read_text())["rows"]}
    path = DATA / "manifest.json"
    doc = json.loads(path.read_text())
    for item in doc["art"]:
        row, key = item["row"], item["key"]
        if row not in rows or key not in ("center_logo", "playoff_logo"):
            continue
        if key == "playoff_logo" or row in PERIOD_SHIELD_ROWS:
            im = Image.new("RGBA", tuple(item["size"]), (0, 0, 0, 0))
        elif row in MIDFIELD:
            im = full(MIDFIELD[row] or LOGOS / f"{rows[row]}.png")
        else:
            continue
        im.save(DATA / item["file"], optimize=True)
        item["sha256"] = hashlib.sha256((DATA / item["file"]).read_bytes()).hexdigest()
    path.write_text(json.dumps(doc, indent=2) + "\n")


if __name__ == "__main__":
    main()
