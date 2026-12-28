#!/usr/bin/env python3
"""Write data/nfl2k5_stadium_crowd/colours.json (club colours and checksums, no picture data) from a retail disc.

    python3 tools/nfl2k5_stadium_crowd_labels.py RETAIL.iso

Club cloth is what differs between the 32 clubs' strips (the Bears' orange tells the second colour from the first);
garments every club shares are told by hue (nfl2k5_stadium_crowd.labels_from, in the build). The colours are the 2026 palette of data/nfl2k5_scorebug_sprite.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import numpy as np  # noqa: E402

from mod_editor.core import nfl2k5_modern_metlife as ml  # noqa: E402
from mod_editor.core import nfl2k5_stadium_crowd as sc  # noqa: E402

#: club: first (most of the shirts), second (stripes, sash, an accent). 2026 official colours.
CLUBS = {
    "00": ("#97233F", "#000000"), "01": ("#A71930", "#000000"), "02": ("#24135F", "#000000"),
    "03": ("#00338D", "#C60C30"), "04": ("#0085CF", "#000000"), "05": ("#0B162A", "#E64100"),
    "06": ("#FB4F14", "#000000"), "07": ("#002244", "#869397"), "08": ("#FC4C02", "#0A2343"),
    "09": ("#0076B6", "#B0B7BC"), "10": ("#1C5A3C", "#FFB612"), "11": ("#013369", "#FFFFFF"),
    "12": ("#006778", "#D7A22A"), "13": ("#E31837", "#FFB612"), "14": ("#008E97", "#FC4C02"),
    "15": ("#4F2683", "#E9E6EE"), "16": ("#002244", "#C60C30"), "17": ("#000000", "#D3BC8D"),
    "18": ("#0B2265", "#A71930"), "19": ("#115740", "#FFFFFF"), "20": ("#000000", "#C8C7C7"),
    "21": ("#004851", "#A2AAAD"), "22": ("#000000", "#FFB612"), "23": ("#003594", "#FFD100"),
    "24": ("#0080C6", "#FFC20E"), "25": ("#AA0000", "#B3995D"), "26": ("#002244", "#69BE28"),
    "27": ("#A71930", "#322F2B"), "28": ("#4495D2", "#D50A0A"), "29": ("#5A1414", "#FFB612"),
    "30": ("#311D00", "#FF3C00"), "37": ("#021018", "#EB0028")}


def main(argv=None):
    disc = (argv or sys.argv[1:])[0]
    doc = json.loads(sc.COLOURS_PATH.read_text(encoding="utf-8"))
    codes = sorted(CLUBS)
    mixes = {c: {k: row[k] for k in ("mix", "in_stands") if k in row} for c, row in doc["clubs"].items()}     # measured from 2026 pictures
    doc["clubs"] = {c: dict(zip(("first", "second"), CLUBS[c]), **mixes[c]) for c in codes}
    with ml._outer_image()(disc) as archive:
        ids = {e.name_id: e for e in archive.entries}

        def read(name):
            e = ids[ml.name_id(name)]
            return archive.read(e.virtual_offset, e.size)
        homes = {(c, w): {p: v[3] for p, v in sc.strips(read(f"{c}h{w}n.iff")).items()} for c in codes for w in "dr"}
    doc["master_sha256"] = {w + p: sc.sha(homes[sc.MASTER, w][p].tobytes()) for w in "dr" for p in sc.PEOPLE}
    doc["labels_sha256"] = {}
    for w in "dr":
        chair = sc.chair_of([homes[sc.MASTER, w][p] for p in sc.PEOPLE])
        for p in sc.PEOPLE:
            got = sc.label_of(p, np.stack([homes[c, w][p] for c in codes]), codes, chair)
            doc["labels_sha256"][w + p] = sc.sha(got.tobytes())
    sc.COLOURS_PATH.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print("COLOURSDONE", len(doc["clubs"]), len(doc["labels_sha256"]))


if __name__ == "__main__":
    main()
