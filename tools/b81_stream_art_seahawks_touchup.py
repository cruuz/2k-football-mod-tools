#!/usr/bin/env python3
"""b81 stream-art (Noah 12/5: "seahawks helmet, perhaps use my custom software to paint it, the top of the seahawk logo
above the eye has a stray line"): write the Seahawks logo touch-up pictures from the SOFTDRINK Design Lab design.

The stray stroke rises off the top of the Seahawks head above the eye on both logos of the 2026 helmet (helmet02 of
26H0/26A0 and 26H4/26A4, a 2004-logo piece left beside the 2026 logo; the kits' own helmet00 copy of the logo is clean)
and on every Team Select helmet card rendered from it (helm_h26_0/helm_a26_0/helm_h26_4/helm_a26_4 at 256 and 128).
It was painted out in the Design Lab (kits 26H0, 26H4, 26A0, 26A4: helmet_helmet02.png and card_helm_*.png, saved with
ops.json; the cards as the build holds them when the touch-up runs, the style-0 cards after the I33 cleanup).

For every changed region this tool crops the design's picture to the region's box and writes it to
data/nfl2k5_menu_helmet_fixes/seahawks_2026/<name>.png, and writes the module table
(``nfl2k5_menu_helmet_fixes.SEAHAWKS_TOUCHUPS``, between its BEGIN/END lines): box origin, SHA-256 of the region's RGBA before and after.

  python3 tools/b81_stream_art_seahawks_touchup.py --design DESIGNS/uniforms/SEA --originals EXPORT/uniforms [--check]

``--check`` writes nothing and fails when a written picture or the module table differs from the design.
"""
from __future__ import annotations

import argparse
import hashlib
import io
from pathlib import Path
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "nfl2k5_menu_helmet_fixes" / "seahawks_2026"
BEGIN = "# BEGIN SEAHAWKS_TOUCHUPS (tools/b81_stream_art_seahawks_touchup.py)"
END = "# END SEAHAWKS_TOUCHUPS"

#: (kit folder, file in the design, target kind, aggregate or kit list, member or texture, picture name stem)
SOURCES = (
    ("26H0", "card_helm_h26_0_256.png", "card", "logos", "helm_h26_0"),
    ("26H0", "card_helm_h26_0_128.png", "card", "logos128", "helm_h26_0"),
    ("26A0", "card_helm_a26_0_256.png", "card", "logos", "helm_a26_0"),
    ("26A0", "card_helm_a26_0_128.png", "card", "logos128", "helm_a26_0"),
    ("26H4", "card_helm_h26_4_256.png", "card", "logos", "helm_h26_4"),
    ("26H4", "card_helm_h26_4_128.png", "card", "logos128", "helm_h26_4"),
    ("26A4", "card_helm_a26_4_256.png", "card", "logos", "helm_a26_4"),
    ("26A4", "card_helm_a26_4_128.png", "card", "logos128", "helm_a26_4"),
    ("26H0", "helmet_helmet02.png", "kit", ("26H0", "26A0"), "helmet02"),
    ("26H4", "helmet_helmet02.png", "kit", ("26H4", "26A4"), "helmet02"),
)


def rgba(path: Path) -> np.ndarray:
    with Image.open(path) as image:
        return np.asarray(image.convert("RGBA"), dtype=np.uint8)


def sha(array: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(array, dtype=np.uint8).tobytes()).hexdigest()


def regions(changed: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Boxes (x0, y0, x1, y1 exclusive) of the changed texels: one per band of rows separated by unchanged rows."""
    rows = np.where(changed.any(axis=1))[0]
    bands, start = [], rows[0]
    for a, b in zip(rows, rows[1:]):
        if b != a + 1:
            bands.append((start, a))
            start = b
    bands.append((start, rows[-1]))
    out = []
    for y0, y1 in bands:
        cols = np.where(changed[y0:y1 + 1].any(axis=0))[0]
        out.append((int(cols[0]), int(y0), int(cols[-1]) + 1, int(y1) + 1))
    return out


def png_bytes(array: np.ndarray) -> bytes:
    stream = io.BytesIO()
    Image.fromarray(array, "RGBA").save(stream, format="PNG", optimize=True)
    return stream.getvalue()


def build(design: Path, originals: Path) -> tuple[dict[str, bytes], list[dict]]:
    files: dict[str, bytes] = {}
    table: list[dict] = []
    for kit, name, kind, where, what in SOURCES:
        before, after = rgba(originals / kit / name), rgba(design / kit / name)
        changed = (before != after).any(axis=2)
        if not changed.any():
            raise SystemExit(f"{kit}/{name}: the design changes nothing")
        boxes = regions(changed)
        for part, (x0, y0, x1, y1) in enumerate(boxes):
            stem = (f"card_{where}_{what}" if kind == "card"
                    else f"{what}_{where[0]}" + ("" if len(boxes) == 1 else ("_top", "_bottom")[part]))
            crop_before, crop_after = before[y0:y1, x0:x1], after[y0:y1, x0:x1]
            files[f"{stem}.png"] = png_bytes(crop_after)
            row = dict(kind=kind, png=f"{stem}.png", box=(x0, y0), before=sha(crop_before), after=sha(crop_after),
                       texels=int(changed[y0:y1, x0:x1].sum()))
            row.update(aggregate=where, member=what) if kind == "card" else row.update(kits=where, texture=what)
            table.append(row)
    return files, table


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--design", type=Path, required=True, help="the Design Lab's saved uniforms/SEA folder")
    ap.add_argument("--originals", type=Path, required=True, help="the lab data tag's export/uniforms folder")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    files, table = build(args.design, args.originals)
    sys.path.insert(0, str(ROOT))
    from mod_editor.core import nfl2k5_menu_helmet_fixes as hf
    current = [dict(row) for row in hf.SEAHAWKS_TOUCHUPS]
    if args.check:
        bad = [name for name, data in files.items() if not (OUT / name).is_file()
               or not np.array_equal(rgba(OUT / name), rgba(io.BytesIO(data)))]
        if bad or current != table:
            print("seahawks touch-up differs from the design:", bad or "module table")
            return 1
        print(f"seahawks touch-up matches the design: {len(files)} pictures, {sum(r['texels'] for r in table)} texels")
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        if not (OUT / name).is_file() or not np.array_equal(rgba(OUT / name), rgba(io.BytesIO(data))):
            (OUT / name).write_bytes(data)
    module = Path(hf.__file__)
    text = module.read_text(encoding="utf-8")
    begin = text.index(BEGIN)
    end = text.index(END)
    block = "SEAHAWKS_TOUCHUPS: tuple[dict, ...] = (\n" + "".join(f"    {row!r},\n" for row in table) + ")\n"
    module.write_text(text[:begin] + BEGIN + "\n" + block + text[end:], encoding="utf-8")
    print(f"wrote {len(files)} pictures and {len(table)} table rows ({sum(r['texels'] for r in table)} texels)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
