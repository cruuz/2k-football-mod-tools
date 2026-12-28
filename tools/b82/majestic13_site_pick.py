#!/usr/bin/env python3
"""majestic13_site_pick.py DISC|--xbe DEFAULT.XBE --rost ROST.bin : where a franchise plays each Super Bowl.

An offline witness for the "fifth franchise Super Bowl at Majestic 13" switch (nfl2k5_majestic13_xbe, section C). It
runs the game's OWN site pick, the function at 0x1332B0 of the executable it is given, in the Unicorn CPU emulator,
against the stadium rows of the roster it is given, once per franchise season index, and prints the row each one
returns. Nothing is simulated by hand: the season-index getter (0xC4EB0), the jump table (0x133354), the six venue
codes (0xE79528...) and the string compare (0x30C40) are the bytes of that executable.

What the function reads (disassembly of the retail executable):

* the season index, the dword at 0xE576B8;
* the roster's stadium table through the pointer at 0xB72918: the row count at +0x10 and the address of the first
  0x80-byte row at +0x14; each row's asset code is an absolute pointer at row +0x0C once the game has loaded the
  roster (on the disc it is self-relative: target = field + value - 1).

So the emulator maps the executable's sections at their own addresses, the roster body at a free address with every
row's code pointer made absolute (what the game's loader does), a three-word header for 0xB72918, and a stack. It is
NOT a running franchise: it shows which row the game's code picks, not that the game then loads and plays there (the
venue itself was played from the stadium list).
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SITE_PICK_VA = 0x1332B0
SEASON_INDEX_VA = 0xE576B8
ROSTER_POINTER_VA = 0xB72918
ROW_SIZE, CODE_AT = 0x80, 0x0C
ROST_BASE, HEADER_BASE, STACK_BASE, RETURN_VA = 0x40000000, 0x50000000, 0x60000000, 0x70000000
METHOD = ("the game's own site pick (0x1332B0 of the built executable) run in the Unicorn emulator against the built "
          "roster's stadium rows; not seen in a running franchise")


def _utf16z(body, at):
    end = at
    while body[end:end + 2] not in (b"\0\0", b""):
        end += 2
    return body[at:end].decode("utf-16le")


def stadium_rows(body):
    """[(row offset in the body, {name, code, display}, number)] of the roster body's stadium rows."""
    from mod_editor.core import nfl2k5_modern_metlife as ml
    return [(offset, {k: v[1] for k, v in fields.items()}, struct.unpack_from("<I", body, offset + 0x7C)[0])
            for offset, fields in ml._stadium_records(bytes(body))]


def site_pick(xbe, rost_body, indexes=range(7)):
    """[{index, row, code, name, number}] : the row the executable's 0x1332B0 returns for each season index."""
    from unicorn import UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL, Uc
    from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ESP
    from mod_editor.core import nfl2k5_modern_metlife as ml
    from mod_editor.core.nfl2k5_cave_oracle import XbeImage
    image = XbeImage(xbe)
    rows = stadium_rows(rost_body)
    first = rows[0][0]
    assert all(offset == first + ROW_SIZE * i for i, (offset, _f, _n) in enumerate(rows)), "stadium rows are not contiguous"
    body = bytearray(rost_body)
    for offset, _fields, _number in rows:                      # what the game's loader does with the code pointer
        field = offset + CODE_AT
        value = struct.unpack_from("<i", body, field)[0]
        struct.pack_into("<I", body, field, ROST_BASE + field + value - 1)
    page = lambda n: -(-n // 0x1000) * 0x1000
    out = []
    for index in indexes:
        mu = Uc(UC_ARCH_X86, UC_MODE_32)
        mu.mem_map(image.base, page(image.image_size), UC_PROT_ALL)       # sections share pages: one mapping
        for section in image.sections:
            mu.mem_write(section.start, image.data[section.raw:section.raw + min(section.raw_size, section.size)])
        mu.mem_map(ROST_BASE, page(len(body)), UC_PROT_ALL)
        mu.mem_write(ROST_BASE, bytes(body))
        mu.mem_map(HEADER_BASE, 0x1000, UC_PROT_ALL)
        mu.mem_write(HEADER_BASE + 0x10, struct.pack("<II", len(rows), ROST_BASE + first))
        mu.mem_map(STACK_BASE, 0x10000, UC_PROT_ALL)
        mu.mem_map(RETURN_VA, 0x1000, UC_PROT_ALL)
        mu.mem_write(ROSTER_POINTER_VA, struct.pack("<I", HEADER_BASE))
        mu.mem_write(SEASON_INDEX_VA, struct.pack("<I", index))
        esp = STACK_BASE + 0x8000
        mu.mem_write(esp, struct.pack("<I", RETURN_VA))
        mu.reg_write(UC_X86_REG_ESP, esp)
        mu.emu_start(SITE_PICK_VA, RETURN_VA, count=2_000_000)
        row_va = mu.reg_read(UC_X86_REG_EAX)
        row = (row_va - ROST_BASE - first) // ROW_SIZE
        assert 0 <= row < len(rows) and (row_va - ROST_BASE - first) % ROW_SIZE == 0, hex(row_va)
        _offset, fields, number = rows[row]
        code_va = struct.unpack("<I", bytes(mu.mem_read(row_va + CODE_AT, 4)))[0]
        asked = _utf16z(image.read(0xE79528 + 8 * min(index, 5), 8) + b"\0\0", 0)
        out.append(dict(index=index, asked_code=asked, row=row, code=fields["asset_code"],
                        name=fields["display_name"], number=number,
                        code_read_by_the_game=_utf16z(bytes(mu.mem_read(code_va, 16)) + b"\0\0", 0)))
    return out


def _read_disc(path):
    from mod_editor.core import mod_build, nfl2k5_majestic13_venue as venue, nfl2k5_roster_records as rr
    return mod_build._xbe_bytes(Path(path)), venue._read_rost(path)[rr.RESOURCE_HEADER_SIZE:]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("disc", nargs="?")
    parser.add_argument("--xbe")
    parser.add_argument("--rost", help="a ROST resource file (with its header) for --xbe")
    parser.add_argument("--json")
    args = parser.parse_args(argv)
    if args.disc:
        xbe, body = _read_disc(args.disc)
    else:
        from mod_editor.core import nfl2k5_roster_records as rr
        xbe, body = Path(args.xbe).read_bytes(), Path(args.rost).read_bytes()[rr.RESOURCE_HEADER_SIZE:]
    rows = site_pick(xbe, body)
    for r in rows:
        print(f"season index {r['index']}: asks for {r['asked_code']!r} -> stadium row {r['row']} "
              f"{r['name']!r} (code {r['code']}, number {r['number']})")
    if args.json:
        Path(args.json).write_text(json.dumps(dict(method=METHOD, source=args.disc or args.xbe, picks=rows), indent=1) + "\n",
                                   encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
