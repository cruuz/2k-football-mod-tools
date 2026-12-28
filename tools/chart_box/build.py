"""Print the code of box.c, linked at its place, as the CHART_BOX of mod_editor/core/nfl2k5_espn_panels.py."""
from pathlib import Path
import subprocess
import tempfile
import textwrap

here = Path(__file__).resolve().parent
AT, ROOM = 0x112F00, 0x2F8
FLAGS = ("-m32 -Oz -ffreestanding -march=pentium3 -mno-sse -fno-pic -fno-stack-protector -fno-asynchronous-unwind-tables "
         "-mpreferred-stack-boundary=2 -fno-toplevel-reorder -Wall -Werror -c")


def build():
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(["gcc", *FLAGS.split(), here / "box.c", "-o", "box.o"], cwd=folder, check=True)
        Path(folder, "at.ld").write_text(f"SECTIONS {{ . = {AT:#x}; .text : SUBALIGN(1) {{ *(.text*) *(.rodata*) }} /DISCARD/ : {{ *(.comment*) *(.note*) }} }}")
        subprocess.run(["ld", "-melf_i386", "-T", "at.ld", "-e", "box", "--oformat", "binary", "box.o", "-o", "body"], cwd=folder, check=True)
        names = subprocess.check_output(["nm", "box.o"], cwd=folder, text=True).split()
        if names[names.index("box") - 2] != "00000000":
            raise SystemExit(f"the entry is not at the start: {names}")
        body = Path(folder, "body").read_bytes()
    if len(body) > ROOM:
        raise SystemExit(f"{len(body)} bytes, room for {ROOM}")
    return body.ljust(ROOM, b"\xcc")


if __name__ == "__main__":
    print("\n".join(f'    "{line}"' for line in textwrap.wrap(build().hex(), 120)))
