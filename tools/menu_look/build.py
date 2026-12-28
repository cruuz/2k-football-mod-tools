"""Compile the menu pieces. code(base, state) -> (bytes, labels); needs gcc and binutils (32 bit)."""
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
FLAGS = ("-m32 -Oz -fno-caller-saves -fno-tree-sra -fno-ipa-sra -ffreestanding -march=pentium3 -fno-pic "
         "-fno-stack-protector -ffast-math -fno-asynchronous-unwind-tables -mpreferred-stack-boundary=2 "
         "-fshort-wchar -ffunction-sections -fdata-sections -Wall -Wextra -c").split()
# The play drawing, with the switches of the call screen's own program (tools/playcall_look/build.py): the same code, 1.3 KB smaller.
DIAGRAM = ("-mno-sse -mtune=i386 -malign-data=abi -freg-struct-return -fno-tree-tail-merge -fno-tree-loop-im -fno-tree-fre -fno-tree-ch "
           "-fno-cse-follow-jumps -fno-tree-vrp -fno-inline-functions-called-once").split()
# Two rooms with hard ends. The linker lays every piece behind the one before it, so none can run into the next, and it
# refuses to go on when a room is full. Everything writable of every .c file goes into the second one by itself.
LAYOUT = ("MEMORY { code (rx) : ORIGIN = %#x, LENGTH = %d  data (rw) : ORIGIN = %#x, LENGTH = %d } SECTIONS { "
          ".text ORIGIN(code) : SUBALIGN(4) { KEEP(*look.o(.text*)) KEEP(*hooks.o(.text*)) *(.text*) code_end = .; KEEP(*calls.o(.rodata*)) *(.rodata*) } > code .data : { *(.data*) } > code "
          "ASSERT(SIZEOF(.data) == 0, \"a variable with a start value would lie in read-only code\") "
          ".bss ORIGIN(data) (NOLOAD) : SUBALIGN(16) { core.o(.bss*) *(.bss*) *(COMMON) state_end = .; } > data /DISCARD/ : { *(.comment*) *(.note*) *(.eh_frame*) } }")
ROOM, STATE_SIZE = 0x20000, 12288        # the menus' place on the disc, for every area that joins this program
SOURCES = ("core", "schedule", "pages", "history", "../mynfl_pages/tables", "../mynfl_pages/offseason", "shown", "player_box", "ring", "eleven", "play_panel", "../playcall_look/diagram", "../league_ticker/ticker", "../gamecast_live/gamecast",
           "../main_menu/page", "../main_menu/film")     # what the build option holds
# Entries from outside (hooks of the game, other pieces). What nobody reaches from here is left out of the program.
ENTRIES = ("desk", "print_1", "print_2", "menu_step", "options_step", "table_step", "question", "old_line", "first_pass", "last_pass", "wallpaper", "sim_text", "sim_bar", "sim_line", "week_question", "week_letter", "chips", "rating_calls", "nothing", "history_calls", "history_step", "play_box")


def code(base, state, sources=SOURCES, ratings=(0xC4830, 0xC4860, 0xC48A0), room=None, relocations=False, entries=(), history=(0, 0, 0, 0)):
    """room = bytes of the code's allocation; without it the code may go up to the state behind it."""
    room = room or (state - base if state > base else ROOM)
    if max(base, state) < min(base + room, state + STATE_SIZE):
        raise ValueError(f"code {base:#x}+{room:#x} and state {state:#x}+{STATE_SIZE:#x} overlap")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["as", "--32", HERE / "look.s", "-o", "look.o"], cwd=tmp, check=True)
        hooks = ["hooks.o"] if "pages" in sources else []
        if hooks:
            subprocess.run(["as", "--32", HERE / "hooks.s", "-o", "hooks.o"], cwd=tmp, check=True)
        for name in sources:
            subprocess.run(["gcc", *FLAGS, *(["-w"] if name.startswith("..") else []), *(DIAGRAM if name.endswith("/diagram") else ["-DCOMBINE"] if name == "core" and sources is SOURCES else []), "-I", HERE, HERE / f"{name}.c", "-o", f"{Path(name).name}.o"], cwd=tmp, check=True)
        calls = {"rating_calls": ratings, **({"history_calls": history} if "history" in sources else {})}
        Path(tmp, "calls.s").write_text(".section .rodata\n" + "".join(f".globl {k}\n{k}: .long {','.join(map(str, v))}\n" for k, v in calls.items()))
        subprocess.run(["as", "--32", "calls.s", "-o", "calls.o"], cwd=tmp, check=True)
        Path(tmp, "code.ld").write_text(LAYOUT % (base, room, state, STATE_SIZE))
        out = ["-melf_i386", "-T", "code.ld", "-z", "noexecstack", "-e", f"{base:#x}", *(("--gc-sections",) if entries or hooks else ()), *(f"-u{k}" for k in (entries or (ENTRIES if hooks else ()))),
               "look.o", "calls.o", *hooks, *(f"{Path(n).name}.o" for n in sources)]
        subprocess.run(["ld", "-q", *out, "-o", "all.elf"], cwd=tmp, check=True)
        subprocess.run(["objcopy", "-O", "binary", "-j", ".text", "all.elf", "body"], cwd=tmp, check=True)
        rows = subprocess.check_output(["nm", "--defined-only", "all.elf"], cwd=tmp, text=True)
        labels = {k: int(v, 16) for v, t, k in map(str.split, rows.splitlines())}
        body = Path(tmp, "body").read_bytes()
        if not relocations:
            return body, labels
        rows = subprocess.check_output(["readelf", "-rW", "all.elf"], cwd=tmp, text=True)
        kinds = {"R_386_32": 0, "R_386_PC32": 1, "R_386_PLT32": 1}
        rows = [r.split() for r in rows.splitlines() if "R_386_" in r]
        return body, labels, [(int(r[0], 16), kinds[r[2]]) for r in rows]
