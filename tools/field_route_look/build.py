"""Rebuild the embedded field art with GCC 13 and GNU binutils (32 bit). Run it from anywhere.

art.c is the drawing, hooks.s the entry points, clubs.inc the club colours of the
call screen (tools/playcall_look/diagram.c), art.ld the fixed split of the code space.
"""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import textwrap

out = Path(__file__).resolve().parent
module = out.parents[1]/"mod_editor/core/nfl2k5_field_route_look.py"
sys.path.insert(0, str(out.parents[1]))


def run(*args):
    return subprocess.check_output(args, text=True)


with tempfile.TemporaryDirectory() as folder:
    asm, c, elf = [Path(folder)/f for f in ("a.o", "c.o", "art")]
    run("as", "--32", "-I", out, out/"hooks.s", "-o", asm)
    run("gcc", "-m32", "-Oz", "-ffreestanding", "-march=pentium3", "-fno-pic",
        "-fno-expensive-optimizations", "-fno-if-conversion", "-mtune=i386",
        "-fno-stack-protector", "-ffast-math", "-fno-tree-loop-im", "-fno-tree-dominator-opts", "-fno-caller-saves", "-fno-inline-functions-called-once", "-fno-asynchronous-unwind-tables",
        "-mno-sse", "-fno-tree-fre", "-fno-forward-propagate", "-mregparm=3", "-mpreferred-stack-boundary=2", "-Wall", "-c", out/"art.c", "-o", c)

    def link(start, ctx):
        run("ld", "-melf_i386", "--emit-relocs", "-T", out/"art.ld", f"--defsym=start={start}",
            f"--defsym=scratch={ctx}", asm, c, "-o", elf)
        binary = elf.with_suffix(".bin")
        run("objcopy", "-O", "binary", elf, binary)
        return binary.read_bytes()

    code = link(0, 0)
    symbols = {name: int(va, 16) for va, _, name in
               (line.split() for line in run("nm", "-n", elf).splitlines())}
    assert [symbols[k] for k in "chain line dash arrow zone turn roll sweep".split()] == [
        0, 0x15, 0x2a, 0x3f, 0x54, 0x69, 0x7e, 0x8f]
    print("size",len(code),symbols)

    split = symbols['split']
    cross = []
    for row in run("objdump", "-r", elf).splitlines():
        if row.startswith("RELOCATION RECORDS"):
            start = split if ".more" in row else 0
        if "R_386_PC32" in row:
            off = int(row.split()[0], 16) + start
            dest = off + 4 + struct.unpack_from("<i",code,off)[0]
            if (off < split) != (dest < split):
                cross.append(off)
    print('cross',cross)
    assert (split,len(code)-split)==(11744,2676) # the space declared since round 7
    def relocs(after):
        # Perturb every address byte. Only the absolute addresses change.
        diff = [i for i, (a, b) in enumerate(zip(code, after, strict=True)) if a != b]
        assert len(diff) % 4 == 0 and all(diff[i]+3 == diff[i+3] for i in range(0, len(diff), 4))
        return tuple(diff[::4])

    cr = relocs(link(0x10101010, 0))
    dr = relocs(link(0, 0x10101010))
    # Compare the loader's fixups to an independent link at actual pool VAs.
    proof = bytearray(code)
    for offsets, address in [(cr, 21865024), (dr, 21962752)]:
        for offset in offsets:
            old, = struct.unpack_from("<I", code, offset)
            struct.pack_into("<I", proof, offset, old + address)
    assert proof == link(21865024, 21962752)

    s = module.read_text()
    s = s[:s.index("POST_OFFSET = ")] + f"POST_OFFSET = {symbols['foreground']}\n" + s[s.index("CODE_SIZE = "):]
    start = s.index("CODE_SIZE = ")
    s = s[:start] + f"CODE_SIZE = 8192\nHELPER_OFFSET = {split}\nTEXT_SIZE = 4096\nTABLE_SIZE = {len(code)-split}\n" + s[s.index("REQUESTS = "):]
    start = s.index("_CODE = bytes.fromhex(")
    end = s.index("\ndef code_bytes", start)
    data = "".join(f'\n    "{v}"' for v in textwrap.wrap(code.hex(), 96))
    refs = textwrap.fill(str(cr), width=96, subsequent_indent="    ")
    result = (s[:start] + "_CODE = bytes.fromhex(" + data +
              f"\n)\n_CODE_REFS = {refs}\n_DATA_REFS = {dr}\n_CROSS_REFS = {tuple(cross)}\n\n" + s[end:])
    if result != module.read_text():
        module.write_text(result)
    # Verify cross-page branch displacements against an independent
    # link with the two sections in *reverse* order at compact VAs.
    from mod_editor.core import nfl2k5_field_route_look as art
    layout = Path(folder) / "compact.ld"
    text_va, aux_va, ctx_va = 21860352, 21734080, 21737472
    layout.write_text((out/"art.ld").read_text().replace(".more . (", f".more {aux_va} ("))
    run("ld", "-melf_i386", "-T", layout, f"--defsym=start={text_va}",
        f"--defsym=scratch={ctx_va}", asm, c, "-o", elf)
    def section(name):
        target = Path(folder) / name
        run("objcopy", "-O", "binary", "-j", name, elf, target)
        return target.read_bytes()
    assert art._linked(text_va, ctx_va, aux_va) == section(".art")+section(".more")
    print("Compact and contiguous links agree with installer")
    print(len(code), "code bytes", len(cr), "code fixups", len(dr), "data fixups")
