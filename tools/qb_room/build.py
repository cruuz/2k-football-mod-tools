"""Compile the quarterback room page (beta 81 piece 3). Development requires GNU as/ld, gcc and pyelftools.

No game input is needed. entry.S and room.c are linked into one relocatable .text at page offset 0; the settings
record, counters and event ring live at fixed page offsets and are resolved here, so the C code holds no writable
data of its own. `--check` reproduces the checked-in template in mod_editor/core/nfl2k5_qb_room_code.py.
"""
from __future__ import annotations

import argparse
import re
import struct
import subprocess
import tempfile
from pathlib import Path

from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
TARGET = HERE.parents[1] / "mod_editor/core/nfl2k5_qb_room_code.py"
DIVIDER = "# Generated from tools/qb_room by build.py.\n"
GCC_FLAGS = "-m32 -march=i386 -Os -fomit-frame-pointer -fno-builtin -fno-stack-protector -ffreestanding -fno-pic -fno-pie -fno-asynchronous-unwind-tables -Wall -Wextra -Werror".split()
PAGE_SIZE = 0x3000
CODE_LIMIT = 0x2000
ROOM_VA = 0x1529000
TAIL_VA = 0x1541000
TAIL_SIZE = 0x1000
TAIL_OFFSET = TAIL_VA - ROOM_VA
# b81 stream-yards: page 2 (0x152B000) is pure data (no code!). .text.mid, .text.tail, and .tail_rodata live on the
# dedicated executable page QB_ROOM_TAIL_VA (0x1541000).
DATA = {"qb_settings": 0x2000, "qb_link_ir_store": 0x2020, "qb_counters": 0x2040, "qb_ring": 0x2400,
        "qb_ring_cursor": 0x2E00, "qb_menu": 0x2E04,
        # moves.c's plain (non-volatile) names for the same counters and cursor (it is their only writer in a pass).
        "qb_counters_plain": 0x2040, "qb_ring_cursor_plain": 0x2E00, "qb_seen_healthy": 0x2E08}
COUNTERS_LIMIT = 0x21E0
EXPORTED = ("opening_entry", "room_entry", "opening_pass", "room_pass", "emergency_pass", "sign_entry", "sign_after",
            "pregame_entry", "floor_seat", "end_entry", "stage_entry",
            "protected_release")             # C21: the harness snapshots the club at its release call (PR1)


def counter_names():
    source = (HERE / "room.h").read_text(encoding="utf-8")
    block = re.search(r"/\* COUNTERS BEGIN.*?\*/\s*struct counters \{(.*?)\};\s*/\* COUNTERS END \*/", source, re.S)
    if not block:
        raise ValueError("room.h has no counters block")
    fields = [line.strip() for line in block.group(1).splitlines() if line.strip()]
    names = []
    for field in fields:
        match = re.fullmatch(r"u32 (\w+);(\s*/\*.*)?", field)
        if not match and field.startswith("/*"):
            continue
        if not match:
            raise ValueError(f"counters must be plain u32 fields: {field!r}")
        names.append(match.group(1))
    if len(set(names)) != len(names) or DATA["qb_counters"] + 4 * len(names) > COUNTERS_LIMIT:
        raise ValueError("counter names must be unique and fit 0x2040..0x21FF (112 counters)")
    return names


def compile_page(temp):
    entry, logic, moves, obj, script = (temp / name for name in ("entry.o", "room.o", "moves.o", "page.o", "page.ld"))
    # Piece 3 (the two entries, room.c's code and tables) first, exactly as before stage 4a; then moves.c and the
    # 4a stubs (entry.S section .text.sign), so adding 4a does not move a byte of piece 3. One output section: the
    # tail piece (functions marked TAIL in moves.c, then the .tail_rodata tables: floor_min since F1) is placed at
    # page + 0x2E10 in it, so every label and relocation stays page-relative; the bytes between the two pieces are
    # not code and are never copied.
    script.write_text("SECTIONS { .text 0 : { *entry.o(.text) *room.o(.text) *room.o(.rodata*) qb_piece3_end = .; "
                      "*moves.o(.text) *moves.o(.rodata*) "
                      "*entry.o(.text.sign) *entry.o(.text.floor) *(.rodata*) *(.data*) *(COMMON) *(.bss*) "
                      "qb_main_end = .; } "
                      ".tail 0 : { *(.text.mid) *(.text.tail) *(.tail_rodata) qb_tail_end = .; } "
                      "/DISCARD/ : { *(.comment*) *(.note*) *(.eh_frame*) *(.got*) } }")
    subprocess.run(["as", "--32", "-o", entry, HERE / "entry.S"], check=True)
    for source, output in (("room.c", logic), ("moves.c", moves)):
        subprocess.run(["gcc", *GCC_FLAGS, "-c", HERE / source, "-o", output], check=True)
        with output.open("rb") as stream:
            elf = ELFFile(stream)
            for name in (".data", ".bss"):
                section = elf.get_section_by_name(name)
                if section is not None and section.data_size:
                    raise ValueError(f"{source} must keep no writable data in the code region ({name})")
    subprocess.run(["ld", "-r", "-m", "elf_i386", "-T", script, "-o", obj, entry, logic, moves], check=True)
    return obj


def collect(temp):
    body = bytearray(b"\xcc" * CODE_LIMIT + bytes(PAGE_SIZE - CODE_LIMIT))
    tail_body = bytearray(b"\xcc" * TAIL_SIZE)
    labels, relocations, tail_relocations = {}, [], []
    with compile_page(temp).open("rb") as stream:
        elf = ELFFile(stream)
        text = elf.get_section_by_name(".text")
        tail_sec = elf.get_section_by_name(".tail")
        text_idx = elf.get_section_index(".text")
        tail_idx = elf.get_section_index(".tail")
        stray = [sec.name for sec in elf.iter_sections()
                 if sec["sh_flags"] & 2 and sec.name not in (".text", ".tail") and sec.data_size]
        if stray:
            raise ValueError(f"code or data outside .text/.tail: {stray}")
        data = text.data()
        tdata = tail_sec.data()
        syms = elf.get_section_by_name(".symtab")
        ends = {s.name: s["st_value"] for s in syms.iter_symbols()
                if s.name in ("qb_piece3_end", "qb_main_end", "qb_tail_end")}
        main_end, tail_end = ends["qb_main_end"], ends["qb_tail_end"]
        if main_end >= CODE_LIMIT:
            raise ValueError("the code does not fit below the settings record")
        if tail_end > TAIL_SIZE or len(tdata) != tail_end:
            raise ValueError("the tail piece does not fit its 4 KiB page")
        body[:main_end] = data[:main_end]
        tail_body[:tail_end] = tdata[:tail_end]
        for symbol in syms.iter_symbols():
            if symbol.name and symbol["st_info"]["type"] in ("STT_FUNC", "STT_NOTYPE"):
                if symbol["st_shndx"] == text_idx:
                    labels[symbol.name] = symbol["st_value"]
                elif symbol["st_shndx"] == tail_idx:
                    labels[symbol.name] = TAIL_OFFSET + symbol["st_value"]

        def _collect_rel(sec_name, sec_data, sec_end, out_list):
            rel = elf.get_section_by_name(sec_name)
            for fixup in rel.iter_relocations() if rel else ():
                field = fixup["r_offset"]
                if field + 4 > sec_end:
                    raise ValueError(f"relocation outside {sec_name} at {field:#x}")
                symbol = syms.get_symbol(fixup["r_info_sym"])
                section, value = symbol["st_shndx"], symbol["st_value"]
                addend = struct.unpack_from("<i", sec_data, field)[0] + value
                if section == text_idx:
                    family = "page"
                elif section == tail_idx:
                    family = "tail"
                elif section == "SHN_UNDEF" and symbol.name in DATA:
                    family, addend = "page", addend + DATA[symbol.name]
                elif section in ("SHN_UNDEF", "SHN_ABS") and not symbol.name:
                    family = "stock"
                else:
                    raise ValueError(f"Unsupported relocation to {symbol.name or section}")
                kind = fixup["r_info_type"]
                if kind not in (1, 2):
                    raise ValueError(f"Unsupported i386 relocation {kind}")
                out_list.append((field, kind == 2, family, addend & 0xFFFFFFFF))

        _collect_rel(".rel.text", data, main_end, relocations)
        _collect_rel(".rel.tail", tdata, tail_end, tail_relocations)
    return body, tail_body, (main_end, tail_end, ends["qb_piece3_end"]), \
        sorted(relocations), sorted(tail_relocations), \
        {name: labels[name] for name in EXPORTED}


def render():
    with tempfile.TemporaryDirectory(prefix="2k5-qb-room-") as folder:
        raw, tail_raw, (code_bytes, tail_bytes, piece3), fixes, tail_fixes, labels = collect(Path(folder))
    lines = [DIVIDER.rstrip(), f"CODE_BYTES = {code_bytes:#x}",
             f"PIECE3_BYTES = {piece3:#x}             # piece 3's main part (the entries, room.c's code and tables)",
             "CODE_TAIL = (0, 0)                      # moved off data page 0x152B000 onto QB_ROOM_TAIL_VA (0x1541000)",
             "CODE_MID = (0, 0)                       # moved off data page 0x152B000 onto QB_ROOM_TAIL_VA (0x1541000)",
             "CODE_RESERVED = (0x21e0, 0x2400)        # unused gap on data page 0x152B000",
             f"TAIL_BYTES = {tail_bytes:#x}",
             "", "_TEMPLATE = b''.join(("]

    def _emit_blob(buf):
        pos = 0
        def literal(chunk):
            for start in range(0, len(chunk), 40):
                lines.append(f"    bytes.fromhex('{chunk[start:start + 40].hex()}'),")
        for match in re.finditer(rb"\x00{12,}|\xcc{12,}", bytes(buf)):
            literal(buf[pos:match.start()])
            length = match.end() - match.start()
            lines.append(f"    bytes({length})," if buf[match.start()] == 0 else f"    b'\\xcc' * {length},")
            pos = match.end()
        literal(buf[pos:])

    _emit_blob(raw)
    lines += ["))", "", "_TAIL_TEMPLATE = b''.join(("]
    _emit_blob(tail_raw)
    lines += ["))", "", "# (field offset, PC-relative, address family, offset including ELF addend)", "_RELOCATIONS = ("]
    for offset, relative, family, value in fixes:
        lines.append(f"    ({offset:#06x}, {relative}, {family!r}, {value:#x}),")
    lines += [")", "", "_TAIL_RELOCATIONS = ("]
    for offset, relative, family, value in tail_fixes:
        lines.append(f"    ({offset:#06x}, {relative}, {family!r}, {value:#x}),")
    lines += [")", "", "LABELS = {"]
    lines.extend(f"    {name!r}: {offset:#x}," for name, offset in sorted(labels.items()))
    lines += ["}", "", "# Counter name -> page offset, in the order of struct counters in tools/qb_room/room.c.",
              "COUNTERS = {"]
    lines.extend(f"    {name!r}: {DATA['qb_counters'] + 4 * n:#x}," for n, name in enumerate(counter_names()))
    return "\n".join([*lines, "}", ""])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    old = TARGET.read_text(encoding="utf-8")
    prefix, marker, _ = old.partition(DIVIDER)
    if not marker:
        raise ValueError("Missing generated table marker")
    new = prefix + render()
    if args.check:
        if old != new:
            raise SystemExit("The quarterback room native template is stale")
    else:
        TARGET.write_text(new, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
