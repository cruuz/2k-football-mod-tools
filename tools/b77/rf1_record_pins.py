#!/usr/bin/env python3
"""rf1: write data/nfl2k5_modern_officials/pins.json from a retail USA image and the shipped officials art (read only).

  python3 tools/b77/rf1_record_pins.py --retail "ESPN NFL 2K5 (USA).xiso.iso"
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_modern_officials as mo  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--retail", type=Path, required=True)
    ap.add_argument("--earlier", type=Path, help="pins of the released version before (default: the present pins.json)")
    ap.add_argument("--earlier-image", type=Path, help="a disc built by that version (its row of faces and numbers)")
    a = ap.parse_args(argv)
    earlier = json.loads((a.earlier or mo.PINS_PATH).read_text(encoding="utf-8"))
    tones = json.loads((mo.DATA_DIR / "crew.json").read_text(encoding="utf-8"))["hand_tones"]
    document = mo.record_pins(a.retail, tones, earlier, a.earlier_image)
    mo.PINS_PATH.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8", newline="\n")
    for row in document["parts"]:
        print(f"{row['part']:>14} chunk {row['chunk_index']:3d} span {row['span_size']:7d} "
              f"decoded {row['decoded_bytes'][0]} -> {row['decoded_bytes'][1]} {row['applied_sha256'][:16]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
