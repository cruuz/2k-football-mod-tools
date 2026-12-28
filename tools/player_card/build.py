"""Compile the player card with the shared menu pieces and write it into mod_editor/core/nfl2k5_player_card.py.

Needs gcc and binutils (32 bit). The program is kept with a list of its places, so it can be placed anywhere.
"""
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import textwrap

HERE = Path(__file__).resolve().parent
CORE = HERE.parent / "menu_look"
PIECES = ("c0427e629", "b0fdfc4c7")                       # until the shared pieces are in this branch they are read from these commits
FLAGS = ("-m32 -Oz -fno-caller-saves -fno-tree-sra -fno-ipa-sra -ffreestanding -march=pentium3 -fno-pic "
         "-DNO_LOADING_LOGOS -fno-stack-protector -ffast-math -fno-asynchronous-unwind-tables -mpreferred-stack-boundary=2 "
         "-fshort-wchar -ffunction-sections -fdata-sections -Wall -Wextra -c").split()
LAYOUT = "SECTIONS { .text 0 : SUBALIGN(4) { *(.text*) *(.rodata*) *(.data*) } /DISCARD/ : { *(.comment*) *(.note*) *(.eh_frame*) } }"
ENTRIES = ("card_open", "card_way", "card_handler", "card_page", "card_links", "player_order")
WORDS = {"state": 256, "player_state": 448, "player_pose": 24, "card_state": 2776}


def core(folder):
    """core.c, menu.h, look.s and their pictures, from this tree or from the commits of their owners."""
    for n in ("core.c", "menu.h", "look.s", "espn_mark.h", "bar_colors.h", "shown.c", "shown.h", "positions.h", "week.h", "ring.c"):
        data = (CORE / n).read_bytes() if (CORE / n).exists() else b""
        for commit in PIECES:
            data = data or subprocess.run(["git", "show", f"{commit}:tools/menu_look/{n}"], cwd=HERE, stdout=subprocess.PIPE,
                                          stderr=subprocess.DEVNULL).stdout
        if not data:
            raise FileNotFoundError(f"tools/menu_look/{n}")
        (folder / n).write_bytes(data)


def _compile(tmp):
    t = Path(tmp)
    (t / "menu_look").mkdir()
    (t / "ui_look").symlink_to(HERE.parent / "ui_look")
    core(t / "menu_look")
    sizes = [f"-D{k.upper()}_SIZE={v}" for k, v in WORDS.items()]
    title = ",".join(map(str, "Player Card\0".encode("utf-16le")))
    (t / "words.s").write_text(
        ".section .note.GNU-stack,\"\",@progbits\n.intel_syntax noprefix\n.section .rodata\n.globl card_page,card_links\n.align 4\n"
        "card_page: .long 1f,0,card_handler,0,0,0,0xEA35A0,0,0x02400044,0x018D0052,0x90\n"
        f"card_links: .long 0,0,0\n1: .byte {title}\n"
        ".globl card_way\n.align 4\ncard_way: mov eax, 0xA00000\n cmp dword ptr [0xA83A10], 0\n je 1f\n mov eax, 0x100000\n"
        "1: cmp dword ptr [0xB04EAC], eax\n jb 0x320B90\n mov ecx,[esp+4]\n call card_open\n ret 4\n")
    # instead of 0x320B90, the menu lies on the stack; the old card opens under 10 MB of free memory, in a game (no live player) under 1 MB
    for name, path in (("look", "menu_look/look.s"), ("words", "words.s")):
        subprocess.run(["as", "--32", path, "-o", f"{name}.o"], cwd=tmp, check=True)
    for name, path in (("core", "menu_look/core.c"), ("shown", "menu_look/shown.c"), ("ring", "menu_look/ring.c"), ("card", HERE / "card.c"), ("player", HERE / "player.c")):
        subprocess.run(["gcc", *FLAGS, *sizes, "-I", "menu_look", path, "-o", f"{name}.o"], cwd=tmp, check=True)
    (t / "all.ld").write_text(LAYOUT)
    subprocess.run(["ld", "-melf_i386", "-r", "--gc-sections", *(f"-u{n}" for n in ENTRIES), "-T", "all.ld", *(f"{n}.o" for n in ("look", "words", "core", "shown", "ring", "card", "player")),
                    "-o", "all.o"], cwd=tmp, check=True)
    subprocess.run(["objcopy", "-O", "binary", "-j", ".text", "all.o", "body"], cwd=tmp, check=True)


def program(entries=ENTRIES):
    """(bytes, {function: place}, [(place, kind, target)]). kind 0 an address, 1 a distance, 2 a call into the game.
    target: a place in the bytes, or the name of a block of our own data."""
    with tempfile.TemporaryDirectory() as tmp:
        _compile(tmp)
        run = lambda *a: subprocess.check_output(a, cwd=tmp, text=True)
        labels = {}
        # what a piece may lack; read from the pieces, the linker turns some of these marks into a plain "missing"
        weak = {row.split()[-1] for n in ("core", "shown", "card", "player") for row in run("nm", f"{n}.o").splitlines() if row.split()[-2] in "wv"}
        for row in run("nm", "-S", "all.o").splitlines():
            *v, kind, name = row.split()
            if kind in "wvU" and name in weak:
                continue
            if kind in "bBC":                              # a zero block of a piece (the core keeps its `state` there): our data, never code
                if len(v) < 2 or int(v[1], 16) > WORDS.get(name, 0):
                    raise ValueError(f"no room for {name} in our own data")
            elif kind != "U":
                labels[name] = int(v[0], 16)
            elif name not in WORDS:
                raise ValueError(f"{name} is missing")
        fixes = []
        for row in run("objdump", "-r", "all.o").splitlines():
            m = re.match(r"([0-9a-f]{8}) (R_386_\w+)\s+(\S+)", row)
            if not m or m[3] in weak:                       # a piece that is not linked stays zero, the code asks first
                continue
            if m[3] != ".text" and m[3] != "*ABS*" and m[3] not in labels and m[3] not in WORDS:
                raise ValueError(f"{m[3]} has no place")       # a nameless zero block (.bss) for example
            kind = {"R_386_32": 0, "R_386_PC32": 1, "R_386_PLT32": 1}[m[2]]
            if m[3] == "*ABS*":
                fixes.append((int(m[1], 16), 2, 0))
            else:
                fixes.append((int(m[1], 16), kind, 0 if m[3] == ".text" else labels.get(m[3], m[3])))
        return (Path(tmp) / "body").read_bytes(), {k: v for k, v in labels.items() if not entries or k in entries}, sorted(fixes)


def code(base, state, footer_pointer=0, progress_record=0, pressures=0):
    """The program placed at `base` with its data at `state`: (bytes, addresses, size of the data)."""
    body, labels, fixes = program(())                         # every function: the offline viewer looks for the core's own
    out, at = bytearray(body), {}
    for k, v in WORDS.items():
        at[k] = state
        state += v
    for place, kind, target in fixes:
        value = struct.unpack_from("<I", out, place)[0]
        value += at[target] if isinstance(target, str) else base + target if kind < 2 else 0
        struct.pack_into("<I", out, place, (value - (base + place if kind else 0)) & 0xFFFFFFFF)
    struct.pack_into("<3I", out, labels["card_links"], footer_pointer, progress_record, pressures)
    return bytes(out), {**{k: base + v for k, v in labels.items()}, **at}, sum(WORDS.values())


def write(target=HERE.parents[1] / "mod_editor/core/nfl2k5_player_card.py", marker="# Generated by tools/player_card/build.py\n"):
    body, labels, fixes = program()
    wrap = lambda v: "\n".join(textwrap.wrap(repr(v), 118, initial_indent="    ", subsequent_indent="    ", break_long_words=False))
    text = target.read_text().split(marker)[0] + marker
    for name, value in (("STATE", WORDS), ("LABELS", labels), ("FIXES", fixes)):
        text += f"{name} = (\n{wrap(value)}\n)\n"
    lines = "\n".join(f'    "{s}"' for s in textwrap.wrap(body.hex(), 112))
    target.write_text(f"{text}BODY = bytes.fromhex(\n{lines}\n)\n")
    return len(body), len(fixes)


if __name__ == "__main__":
    print("%d bytes of code, %d places, %d bytes of own data" % (*write(), sum(WORDS.values())))
