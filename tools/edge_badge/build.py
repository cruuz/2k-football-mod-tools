#!/usr/bin/env python3
"""Assemble tools/edge_badge/chip_condense.S at VA 0x6C245 and compare it with nfl2k5_edge_badge.CHIP_BLOCK.

python3 tools/edge_badge/build.py           # print the block as hex
python3 tools/edge_badge/build.py --check   # exit 1 unless the module constant is the assembled block
Needs GNU as and ld (binutils) for i386; the shipped module carries the bytes, so the Studio never assembles.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).with_name("chip_condense.S")
ORIGIN = 0x6C245


def assemble() -> bytes:
    with tempfile.TemporaryDirectory(prefix="edge-badge-") as temp:
        obj, out = Path(temp, "chip.o"), Path(temp, "chip.bin")
        subprocess.run(["as", "--32", "-o", str(obj), str(SOURCE)], check=True)
        subprocess.run(["ld", "-m", "elf_i386", "-Ttext", hex(ORIGIN), "--oformat", "binary", "-e", "_start",
                        "-o", str(out), str(obj)], check=True)
        return out.read_bytes()


def main(argv: list[str]) -> int:
    block = assemble()
    if "--check" in argv:
        sys.path.insert(0, str(ROOT))
        from mod_editor.core import nfl2k5_edge_badge as badge
        ok = block == badge.CHIP_BLOCK
        print("chip block matches" if ok else "chip block DIFFERS from nfl2k5_edge_badge.CHIP_BLOCK")
        return 0 if ok else 1
    print(block.hex())
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
