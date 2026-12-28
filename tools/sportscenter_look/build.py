"""Compile the show's pages into the places of the old cards' own code.  python3 build.py writes the pieces into
mod_editor/core/nfl2k5_sportscenter_code.py; needs gcc and binutils (32 bit)."""
from pathlib import Path
import random
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
FLAGS = ("-m32 -Oz -fno-caller-saves -fno-tree-sra -fno-ipa-sra -ffreestanding -march=pentium3 -mno-sse -mno-mmx -mfpmath=387 "
         "-fno-pic -fno-stack-protector -ffast-math -fno-asynchronous-unwind-tables -mpreferred-stack-boundary=2 -fno-jump-tables "
         "-fshort-wchar -fno-merge-constants -ffunction-sections -fdata-sections -Wall -Wextra -c").split()
SOURCES = ("shared", "bands", "box", "players", "playoff", "awards", "news", "trades", "bowl", "end", "wipe", "step")                 # and "man" with LIVE_MAN (awards.c)
# Code of the old cards that nothing else calls (from, to).  Between some of them lie bytes that the playoff rules change
# (nfl2k5_playoff_picture: 0x264233, 0x220D83, 0x220DD6, 0x220E8E) or the length of a season (0x21B6FE); they stay where they are.
ROOMS = [(0x263E90, 0x263FC0), (0x264130, 0x264233), (0x264234, 0x264780), (0x2CE1B0, 0x2CE2C0), (0x2CE300, 0x2CE6FC), (0x220AC0, 0x220AE0),
         (0x220B30, 0x220D83), (0x220D86, 0x220DD6), (0x220DD8, 0x220E8E), (0x220E8F, 0x220F2C),
         (0x21F060, 0x21F170), (0x21F250, 0x21F5F0),
         (0x15EF00, 0x15F010), (0x15F020, 0x15F080), (0x15F2E0, 0x15F77C), (0x15F790, 0x15FB12), (0x15FB20, 0x16028F), (0x21B0E0, 0x21B1F0), (0x21B450, 0x21B6FC),
         (0x21B702, 0x21B910), (0x2CD930, 0x2CDA00), (0x2CDAD0, 0x2CDC60), (0x2CDD20, 0x2CE018), (0x2CF9A0, 0x2CFA90),
         (0x2CE780, 0x2CE7D0), (0x2CE8B0, 0x2CEA00), (0x15EC40, 0x15EDD0), (0x160780, 0x160840), (0x160850, 0x160930), (0x2208A0, 0x2208F0), (0x1514C0, 0x151520), (0x15F0E0, 0x15F120), (0x151400, 0x151440),
         (0x28F650, 0x28F743), (0x28F750, 0x28F76D),                                                  # the running order
         (0x15BF41, 0x15BF50), (0x15BF65, 0x15BF70), (0x15BF85, 0x15BF90)]          # idle bytes behind three small functions
# What the game itself calls, by address; everything else goes where there is room.
FIXED = {"update": 0x264130, "draw": 0x2641C0, "players_update": 0x2CE300, "players_draw": 0x2CE4A0, "playoff_update": 0x220B30, "playoff_draw": 0x220C50,
         "awards_update": 0x21F250, "awards_draw": 0x21F330,
         "one_update": 0x15EF00, "list_update": 0x15EFF0, "focus_update": 0x15F020, "one_draw": 0x15F2E0, "list_draw": 0x15F790, "focus_draw": 0x15FB20,
         "trades_update": 0x21B450, "trades_draw": 0x21B5F0, "bowl_update": 0x2CDAD0, "bowl_draw": 0x2CDD20, "end_update": 0x2CF9A0, "end_draw": 0x2CF9F0,
         "wipe_begin": 0x2CE8B0, "wipe_update": 0x2CE920, "wipe_draw": 0x2CE9D0, "step": 0x28F650, "step_draw": 0x28F750}
# In the box score's 1024 bytes for the text being made: the text itself (512), then the live player.
NAMES = {"words": 0xC39AC8, "live": 0xC39CC8}            # "live" only with man.c, in the place of what is kept (pages.h)


def small_colours():
    """The clubs' light and holder colours of the menus (tools/menu_look/bar_colors.h), three bytes each: 0-30 and 37 the league, 51-85 the created teams."""
    text = (HERE.parent / "menu_look" / "bar_colors.h").read_text()
    rows = {int(m[1]): [int(value, 0) for value in m[2].split(",") if value.strip()] for m in re.finditer(r"^ *\[ ?(\d+)\] = \{([^}]*)\}", text, re.M)}
    near = re.search(r"static const unsigned bar_near\[32\] = \{[^}]*\};", text)[0]
    parts = lambda value: ", ".join(str(value >> shift & 255) for shift in (16, 8, 0))
    line = lambda values: "{" + ", ".join("{" + parts(value) + "}" for value in values) + "}"
    return (f"static const B bar_colors[32][4][3] = {{{', '.join(line(rows[at]) for at in (*range(31), 37))}}};\n"
            f"static const B created_colors[35][2][3] = {{{', '.join(line(rows.get(at, [0, 0])[:2]) for at in range(51, 86))}}};\n"
            f"{near}\n")


def compile_all():
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "bar_small.h").write_text(small_colours())
        run = lambda *args: subprocess.run([str(arg) for arg in args], cwd=tmp, check=True, stdout=subprocess.PIPE, text=True).stdout
        sizes = {}
        for name in SOURCES:
            run("gcc", *FLAGS, "-I", HERE, "-I", tmp, HERE / f"{name}.c", "-o", f"{name}.o")
            for row in run("objdump", "-h", "-w", f"{name}.o").splitlines():
                found = re.match(r"\s*\d+ (\.(?:text|rodata|data)\S*)\s+([0-9a-f]{8})", row)
                if found and int(found[2], 16):
                    sizes[f"{name}.o({found[1]})"] = int(found[2], 16)
        free, placed = [], {}
        fixed = {next(key for key in sizes if key.endswith(f"(.text.{name})")): at for name, at in FIXED.items()}
        for low, high in ROOMS:
            for key, at in sorted(fixed.items(), key=lambda row: row[1]):
                if low <= at < high:
                    if at + sizes[key] > high:
                        raise SystemExit(f"{key} does not fit its place")
                    free.append([low, at])
                    placed[key], low = at, at + sizes[key]
            free.append([low, high])
        starts = sorted((at, sizes[key], key) for key, at in fixed.items())
        for (at, size, key), (after, _size, _key) in zip(starts, starts[1:]):
            if at + size > after:
                raise SystemExit(f"{key} runs {at + size - after} bytes into the next page's way in")
        # The rooms are nearly full: every hole, the smallest first, takes the pieces that fill it best; another order until all have a place.
        rest = sorted(((size, key) for key, size in sizes.items() if key not in placed), reverse=True)
        need, have, chance = sum(size for size, _key in rest), sum(high - low for low, high in free), random.Random(1)
        for _turn in range(400):
            left, there = rest[:], {}
            for low, high in sorted(free, key=lambda hole: hole[1] - hole[0]):
                sums = [1]                                   # bit n of sums[i]: the first i pieces can make n bytes
                for size, _key in left:
                    sums.append((sums[-1] | sums[-1] << size) & (1 << high - low + 1) - 1)
                full, keep = sums[-1].bit_length() - 1, []
                for index in range(len(left) - 1, -1, -1):
                    if sums[index] >> full & 1:              # it goes without this one
                        keep.append(left[index])
                    else:
                        full -= left[index][0]
                        there[left[index][1]], low = low, low + left[index][0]
                left = keep
            if not left:
                break
            chance.shuffle(rest)
        else:
            raise SystemExit(f"no room: {need} bytes for {have}; {left} stay outside")
        placed.update(there)
        Path(tmp, "code.ld").write_text("".join(f"{name} = {at:#x};\n" for name, at in NAMES.items()) + "SECTIONS {\n" + "".join(
            f"  .p{index} {at:#x} : SUBALIGN(1) {{ {key} }}\n" for index, (key, at) in enumerate(sorted(placed.items(), key=lambda row: row[1])))
            + "  /DISCARD/ : { *(.comment*) *(.note*) *(.eh_frame*) }\n}\n")
        run("ld", "-melf_i386", "-T", "code.ld", "-z", "noexecstack", "--no-warn-rwx-segments", "-e", FIXED["update"], *(f"{n}.o" for n in SOURCES), "-o", "all.elf")
        out = {low: bytearray(b"\x90" * (high - low)) for low, high in ROOMS}
        for index, (key, at) in enumerate(sorted(placed.items(), key=lambda row: row[1])):
            run("objcopy", "-O", "binary", "-j", f".p{index}", "all.elf", "body")
            body, low = Path(tmp, "body").read_bytes(), max(low for low, _high in ROOMS if low <= at)
            if len(body) != sizes[key]:
                raise SystemExit(f"{key}: {len(body)} bytes instead of {sizes[key]}")
            out[low][at - low:at - low + len(body)] = body
        labels = {name: int(value, 16) for value, _kind, name in map(str.split, run("nm", "--defined-only", "all.elf").splitlines())}
        print("left", {hex(a): b - a for a, b in free if b > a})
        return out, labels


if __name__ == "__main__":
    pieces, labels = compile_all()
    lines = ['"""Written by tools/sportscenter_look/build.py from the sources beside it: address -> code."""', "CODE = {"]
    for at, body in pieces.items():
        lines.append(f"    {at:#x}: bytes.fromhex(")
        lines += [f'        "{body.hex()[k:k + 120]}"' for k in range(0, 2 * len(body), 120)]
        lines.append("    ),")
    lines += ["}", f"CAMERA = {labels['camera']:#x}", f"WIDE = {labels['wide']:#x}", f"WAITING = {labels['waiting']:#x}", f"AWARDS_END = {labels['awards_end']:#x}", f"DRESS = {labels['dress']:#x}", f"THOUSANDS = {labels['thousands']:#x}", f"NARROW = {labels['narrow']:#x}", f"ROUND_OF = {labels['round_of']:#x}", f"STUDIO_WEEK = {labels['studio_week']:#x}", ""]
    (HERE.parents[1] / "mod_editor/core/nfl2k5_sportscenter_code.py").write_text("\n".join(lines))
