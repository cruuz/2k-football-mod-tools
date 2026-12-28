#!/usr/bin/env python3
"""b81 stream-stadium: bring the Mercedes-Benz Stadium art and pins into the release catalog and the capability registry.

The U.S. Bank seal (tools/b77/st2_seal.py) on the Mercedes-Benz Stadium's own folder, row and pins: idempotent and
order-independent, so integration can re-run it on the merged tree after any other job reseals the same catalog. It
upserts exactly the PNG rows under ``data/nfl2k5_mercedes_benz_model/art`` (size, SHA-256, PNG width and height read
from the files), drops rows for Mercedes-Benz PNGs that no longer exist, writes the catalog in its canonical form,
moves the one ``SCOREBUG_TEMPLATE_PNG_CATALOG_SHA256`` pin in ``packaging/check_2k5_mod_studio_release.py``, lists
every Mercedes-Benz PNG in ``packaging/release-allowlist.txt``, and in the capability registry's Mercedes-Benz row
sets the authored PNG count (the tree's PNGs and the official marks' externalized star) and the hash pins (the first
and last bundles' retail and model stretch SHA-256 from ``data/nfl2k5_mercedes_benz_model/pins.json``). It never
removes or relaxes another row.

    python3 tools/b81/mb_seal.py [--check]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "b77"))
import st2_seal as seal  # noqa: E402

seal.PINS = seal.ROOT / "data" / "nfl2k5_mercedes_benz_model" / "pins.json"
seal.ART = "data/nfl2k5_mercedes_benz_model/art/"
seal.ROW_ID = "nfl2k5.stadiums_fields.modern_mercedes_benz"
#: the drawing that carries an official mark: externalized to the official marks pack (the star)
seal.OFFICIAL = ("mb_star",)
#: the checker's pin line now carries a trailing comment (st2_seal's pattern wants the line to end at the digest)
seal.PIN = re.compile(r'(?m)^SCOREBUG_TEMPLATE_PNG_CATALOG_SHA256 = "[0-9a-f]{64}"(?=[ \t]*(?:#.*)?$)')
seal.COUNT = re.compile(r"\d+ authored PNGs in " + re.escape(seal.ART.rstrip("/")) + r" ")
seal.HASH_PINS = re.compile(r'("id": "' + re.escape(seal.ROW_ID) + r'".*?"hash_pins": \[)([^\]]*)(\])', re.S)


def _hash_pins() -> list:
    import json
    bundles = {b["name"]: b for b in json.loads(seal.PINS.read_text(encoding="utf-8"))["bundles"]}
    first, last = bundles["s01dd.iff"], bundles["s01ns.iff"]
    return [first["retail_sha256"], first["model_sha256"], last["retail_sha256"], last["model_sha256"]]


seal.hash_pins = _hash_pins

if __name__ == "__main__":
    raise SystemExit(seal.main())
