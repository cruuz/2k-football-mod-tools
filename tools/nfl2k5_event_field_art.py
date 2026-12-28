"""Lay the real event logos out on the neutral Super Bowl and Pro Bowl fields.

``event_fields.json`` names the logo file of every texture; nothing is drawn or typed here. A quad on the field is not
exactly square in metres, so each row carries its texels per metre and the logo keeps its true proportions on the grass.
Masters are 4x; the native PNGs feed the existing exact-size P8 venue-art writer.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from nfl2k5_residual_sponsor_art import sha, dump

DATA = ROOT / "data/nfl2k5_stadium_shared_art"
MARGIN = 6      # clear texels round the logo at native size


def draw(size, logo, density):
    width, height = (n * 4 for n in size)
    with Image.open(logo) as im:
        mark = im.convert("RGBA")
    mark = mark.crop(mark.getchannel("A").point(lambda v: 255 * (v > 4)).getbbox())
    w, h = mark.width * density[0], mark.height * density[1]
    scale = min((width - 8 * MARGIN) / w, (height - 8 * MARGIN) / h)
    # reduce with premultiplied colour, so no edge picks up the colour of clear pixels
    mark = mark.convert("RGBa").resize((round(w * scale), round(h * scale)), Image.Resampling.LANCZOS).convert("RGBA")
    master = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    master.paste(mark, ((width - mark.width) // 2, (height - mark.height) // 2))
    return master.convert("RGBa").resize(tuple(size), Image.Resampling.LANCZOS).convert("RGBA"), master


def main():
    design = json.loads((DATA / "event_fields.json").read_text())
    fresh = {}
    for row in design["textures"]:
        folder = DATA / "venues" / row["venue"]
        native, master = draw(row["size"], ROOT / row["logo"], row["texels_per_metre"])
        name = "field_" + row["material"]
        file, mfile = folder / (name + ".png"), folder / (name + "_4x.png")
        native.save(file, optimize=True)
        master.save(mfile, optimize=True)
        fresh.setdefault(row["venue"], []).append(
            dict(scene="field", kind="field-logo", material=row["material"], size=row["size"], format="P8",
                 layer="full", file=file.name, master=mfile.name, sha256=sha(file.read_bytes()),
                 master_sha256=sha(mfile.read_bytes()), rects=[[0, 0, *row["size"]]],
                 source_rgba_sha256=row["source_rgba_sha256"]))
    for venue, items in fresh.items():
        path = DATA / "venues" / venue / "manifest.json"
        doc = json.loads(path.read_text())
        doc["items"] = [i for i in doc["items"] if i.get("kind") != "field-logo"] + items
        dump(path, doc)


if __name__ == "__main__":
    main()
