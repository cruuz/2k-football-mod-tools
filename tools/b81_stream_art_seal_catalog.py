#!/usr/bin/env python3
"""b81 stream-art (12/3 review fix C): bring the lane's PNGs into the reviewed release PNG catalog and reseal it.

Idempotent and order-independent (the alg_seal_catalog way), so integration can re-run it on the merged tree after any
other job reseals the same catalog: it upserts exactly the rows of the PNGs below (size, SHA-256, PNG width and height
read from the files), writes the catalog in its canonical form (``json.dumps(indent=2, sort_keys=True)`` plus a newline),
moves the one ``SCOREBUG_TEMPLATE_PNG_CATALOG_SHA256`` pin in ``packaging/check_2k5_mod_studio_release.py`` and checks
that each PNG is in ``packaging/release-allowlist.txt``. It never removes or relaxes another row.

* data/nfl2k5_modern_metlife/art/s19/field/center_logo.png: the MetLife default midfield, restored to the green oval (I34),
  so its row moves (it was pinned at the Jets White Out art, 22,258 bytes);
* data/nfl2k5_alt_fields/art/s19_19h7_center_logo.png: that White Out midfield, now the alternate field for 19H7/19A7 (W3);
* data/nfl2k5_playoff_field_art/{playoff_logo,AFC_shield,NFC_shield}.png: the 2026 playoff sideline and conference
  shield art (I34);
* data/nfl2k5_modern_metlife/art/s18/field/endzone_N_*.png and data/nfl2k5_sofi_model/art/field/*: the 2026 end zones of
  the Giants, Jets, Rams and Chargers, the midfield marks of both and the Giants' midfield helmet (12/22);
* data/nfl2k5_captain_patch/art/captain_c_{1..5}.png: the five captain patch textures (W2,
  tools/nfl2k5_captain_patch_generate.py);
* data/nfl2k5_menu_helmet_fixes/seahawks_2026/*.png: the Seahawks helmet logo touch-up (12/5, painted in the Design Lab,
  tools/b81_stream_art_seahawks_touchup.py): 8 Team Select card regions and 4 helmet02 regions.

    python3 tools/b81_stream_art_seal_catalog.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "packaging" / "nfl2k5_scorebug_template_pngs.json"
CHECKER = ROOT / "packaging" / "check_2k5_mod_studio_release.py"
ALLOWLIST = ROOT / "packaging" / "release-allowlist.txt"
PIN = re.compile(r'(?m)^(SCOREBUG_TEMPLATE_PNG_CATALOG_SHA256 = ")[0-9a-f]{64}(")')
PNGS = ("data/nfl2k5_modern_metlife/art/s19/field/center_logo.png",
        "data/nfl2k5_alt_fields/art/s19_19h7_center_logo.png",
        *(f"data/nfl2k5_alt_fields/art/s26_26h1_{name}.png" for name in ("center_logo", "endzone_N_L", "endzone_N_M", "endzone_N_R")),
        *(f"data/nfl2k5_alt_fields/art/s22_22h5_{name}.png" for name in ("endzone_N_L", "endzone_N_M", "endzone_N_R", "endzone_S_L", "endzone_S_M", "endzone_S_R")),
        *(f"data/nfl2k5_alt_fields/art/s37_37h2_{name}.png" for name in ("center_logo", "endzone_N_L", "endzone_N_M", "endzone_N_R", "endzone_S_L", "endzone_S_M", "endzone_S_R")),
        *(f"data/nfl2k5_alt_fields/art/s06_06h5_{name}.png" for name in ("center_logo", "endzone_N_L", "endzone_N_M", "endzone_N_R")),
        *(f"data/nfl2k5_alt_fields/art/s21_21h13_{name}.png" for name in ("center_logo", "endzone_N_L", "endzone_N_M", "endzone_N_R")),
        *(f"data/nfl2k5_alt_fields/art/s21_21h4_{name}.png" for name in ("center_logo", "endzone_N_L", "endzone_N_M", "endzone_N_R")),
        *(f"data/nfl2k5_alt_fields/art/s00_00h7_{name}.png" for name in ("endzone_N_L", "endzone_N_M", "endzone_N_R")),
        *(f"data/nfl2k5_alt_fields/art/s24_24h11_{name}.png" for name in ("endzone_N_L", "endzone_N_M", "endzone_N_R")),
        *(f"data/nfl2k5_alt_fields/art/s19_19h2_{name}.png" for name in ("center_logo", "endzone_N_L", "endzone_N_M", "endzone_N_R")),
        *(f"data/nfl2k5_alt_fields/art/s09_09h2_{name}.png" for name in ("endzone_N_L", "endzone_N_M", "endzone_N_R")),
        *(f"data/nfl2k5_alt_fields/art/s09_09h9_{name}.png" for name in ("endzone_N_L", "endzone_N_M", "endzone_N_R")),
        *(f"data/nfl2k5_alt_fields/art/s28_28h7_{name}.png" for name in ("center_logo", "endzone_N_L", "endzone_N_M", "endzone_N_R")),
        *(f"data/nfl2k5_alt_fields/art/s08_08h2_{name}.png" for name in ("center_logo", "endzone_N_L", "endzone_N_M", "endzone_N_R")),
        *(f"data/nfl2k5_alt_fields/art/s15_15h6_{name}.png" for name in ("center_logo", "endzone_N_L", "endzone_N_M", "endzone_N_R")),
        *(f"data/nfl2k5_alt_fields/art/s03_03h9_{name}.png" for name in ("center_logo", "endzone_N_L", "endzone_N_M", "endzone_N_R")),
        *(f"data/nfl2k5_alt_fields/art/s02_02h3_{name}.png" for name in ("center_logo", "endzone_N_L", "endzone_N_M", "endzone_N_R", "endzone_S_L", "endzone_S_M", "endzone_S_R")),
        *(f"data/nfl2k5_alt_fields/art/s12_12h6_{name}.png" for name in ("center_logo", "endzone_N_L", "endzone_N_M", "endzone_N_R")),
        *(f"data/nfl2k5_alt_fields/art/s01_01h9_{name}.png" for name in ("center_logo", "endzone_N_L", "endzone_N_M", "endzone_N_R")),
        *(f"data/nfl2k5_alt_fields/art/s27_27h2_{name}.png" for name in ("center_logo", "endzone_N_L", "endzone_N_M", "endzone_N_R", "endzone_S_L", "endzone_S_M", "endzone_S_R")),
        "data/nfl2k5_playoff_field_art/playoff_logo.png",
        "data/nfl2k5_playoff_field_art/AFC_shield.png",
        "data/nfl2k5_playoff_field_art/NFC_shield.png",
        "data/nfl2k5_modern_metlife/art/s18/field/center_logo.png",
        *(f"data/nfl2k5_modern_metlife/art/{slot}/field/endzone_N_{part}.png" for slot in ("s18", "s19") for part in "LMR"),
        *(f"data/nfl2k5_sofi_model/art/field/{name}.png" for name in (
            "s23_endzone_L", "s23_endzone_M", "s23_endzone_R_club", "s24_endzone_L", "s24_endzone_M", "s24_endzone_R", "s23_midfield", "s24_midfield")),
        *(f"data/nfl2k5_captain_patch/art/captain_c_{tier}.png" for tier in range(1, 6)),
        *(f"data/nfl2k5_menu_helmet_fixes/seahawks_2026/{name}.png" for name in (
            "card_logos128_helm_a26_0", "card_logos128_helm_a26_4", "card_logos128_helm_h26_0", "card_logos128_helm_h26_4",
            "card_logos_helm_a26_0", "card_logos_helm_a26_4", "card_logos_helm_h26_0", "card_logos_helm_h26_4",
            "helmet02_26H0_bottom", "helmet02_26H0_top", "helmet02_26H4_bottom", "helmet02_26H4_top")))


def row(relative: str) -> dict:
    data = (ROOT / relative).read_bytes()
    if data[:16] != b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR":
        raise SystemExit(f"not a PNG: {relative}")
    width, height = struct.unpack_from(">II", data, 16)
    return dict(height=height, sha256=hashlib.sha256(data).hexdigest(), size=len(data), width=width)


def sealed_texts():
    document = json.loads(CATALOG.read_text(encoding="utf-8"))
    if document.get("schema") != "nfl2k5_scorebug_template_pngs/v1":
        raise SystemExit("unexpected PNG catalog schema")
    document["files"].update({relative: row(relative) for relative in PNGS})
    payload = (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8")
    checker = CHECKER.read_text(encoding="utf-8")
    if len(PIN.findall(checker)) != 1:
        raise SystemExit("the checker pin line is not unique")
    checker = PIN.sub(lambda m: m.group(1) + hashlib.sha256(payload).hexdigest() + m.group(2), checker)
    listed = set(ALLOWLIST.read_text(encoding="utf-8").split("\n"))
    missing = [p for p in PNGS if p not in listed]
    if missing:
        raise SystemExit(f"not in the release allowlist: {missing}")
    return payload, checker


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="report whether the catalog and pin are current")
    args = parser.parse_args()
    payload, checker = sealed_texts()
    current = CATALOG.read_bytes() == payload and CHECKER.read_text(encoding="utf-8") == checker
    if args.check:
        print(json.dumps(dict(sealed=current, pngs=len(PNGS))))
        return 0 if current else 1
    CATALOG.write_bytes(payload)
    CHECKER.write_text(checker, encoding="utf-8", newline="\n")
    print(json.dumps(dict(pngs=len(PNGS), catalog_sha256=hashlib.sha256(payload).hexdigest())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
