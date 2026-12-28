"""Where the people beside the field stand, and where the cloths hang, in the stadiums that got new walls (EXPERIMENTAL).

The game puts photographers, guards, guests and cheerleaders on named markers of the stadium's own scene. The 2004 places
fit the 2004 walls; some of ours stand elsewhere, so a few people stood in a wall or behind it, and a few cloths, flat
rectangles laid along a curved wall, had their ends inside it. ``data/nfl2k5_stadium_places.json`` holds the new places,
worked out and checked over every stadium by ``tools/nfl2k5_stadium_places.py``: the nearest spot that is clear of every
face, seen whole from the field, off the white border and clear of everyone else.

The day, afternoon and night files
hang their cloths differently, so each has its own row (``s12n``); dry, rain and snow share it. A marker keeps its record, only x, y and z change; a cloth keeps its points and their order. A stadium that is not in the
table is not touched, and one whose markers are not where the table says stops the build.
"""
from __future__ import annotations

import functools
import json
import struct
from pathlib import Path

from . import nfl2k5_scne_builder as sb

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "nfl2k5_stadium_places.json"
SCHEMA = "nfl2k5_stadium_places/v1"
NEAR = 0.02                                              # metres: the table's two decimals


@functools.lru_cache(maxsize=1)
def table():
    doc = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    sb.require(doc.get("schema") == SCHEMA, "unsupported table of stadium places")
    return doc["stadiums"]


def marker_place(marker):
    return tuple(v / 100.0 for v in struct.unpack_from("<3f", marker.record, 0x10))


def place(scene, filename):
    """Move this stadium's people and cloths in the parsed scene; returns how many of each."""
    rows = table().get(filename[:4], {})
    people = rows.get("people", {})
    markers = {m.name: m for m in scene.markers}
    for name, row in people.items():
        sb.require(name in markers, f"{filename}: no place {name}")
        old, was = marker_place(markers[name]), row["was"]
        sb.require(all(abs(a - b) < NEAR for a, b in zip(old, was)), f"{filename}: {name} stands elsewhere than expected")
        struct.pack_into("<3f", markers[name].record, 0x10, *(v * 100.0 for v in row["now"]))
    cloths = rows.get("cloths", {})
    for shape_name, quads in cloths.items():
        shape = scene.shape(shape_name)
        points = [list(p) for p in sb.shape_positions(shape)]
        for first, row in quads.items():
            for k in range(4):
                p, was, now = points[int(first) + k], row["was"][k], row["now"][k]
                sb.require(abs(p[0] / 100.0 - was[0]) < NEAR and abs(p[2] / 100.0 - was[1]) < NEAR,
                           f"{filename}: the cloth {shape_name} {first} hangs elsewhere than expected")
                p[0], p[2] = now[0] * 100.0, now[1] * 100.0
        sb.set_positions(shape, [tuple(p) for p in points], sphere=True)
    return dict(people=len(people), cloths=sum(len(q) for q in cloths.values()))
