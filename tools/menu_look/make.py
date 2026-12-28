"""Compile the menu pieces and write them into mod_editor/core/nfl2k5_menu_look.py (between the two marks).

Every word that depends on where the program lies comes from the linker's own relocations, not from guessing.
Run without arguments; --check only compares."""
import base64
from pathlib import Path
import re
import struct
import sys
import textwrap
import zlib

import build

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "mod_editor/core/nfl2k5_menu_look.py"
SOURCES = build.SOURCES
LABELS = ("desk", "print_1", "print_2", "menu_step", "options_step", "table_step", "question", "old_line", "first_pass", "last_pass", "wallpaper", "sim_text", "sim_bar", "sim_line", "week_question", "week_letter", "chips", "old_bar", "rating_calls", "nothing", "history_calls", "history_step", "main_page", "ticker_draw", "ring_for", "play_pages", "play_box")
BASE, STATE = 0x4000000, 0x5000000


def parts():
    """(program at address 0, fixes, labels, bytes of state in use); a fix = (place, 0 own word, 1 word of the state, 2 distance to the game)."""
    body, labels, places = build.code(BASE, STATE, SOURCES, (0, 0, 0), relocations=True, entries=LABELS)
    out, fixes = bytearray(body), []
    for at, relative in places:
        i = at - BASE
        value = struct.unpack_from("<I", out, i)[0]
        target = (value + at + 4) & 0xffffffff if relative else value
        own, state = BASE <= target <= BASE + len(out), STATE <= target < STATE + build.STATE_SIZE
        if relative:
            assert not state
            if not own:
                fixes.append((i, 2))
                struct.pack_into("<I", out, i, (target - i - 4) & 0xffffffff)
        elif own or state:
            fixes.append((i, int(state)))
            struct.pack_into("<I", out, i, target - (STATE if state else BASE))
    return bytes(out), fixes, {k: labels[k] - BASE for k in LABELS}, labels["state_end"] - STATE


def text():
    body, fixes, labels, state = parts()
    pack = lambda b: "\n".join(f'    "{line}"' for line in textwrap.wrap(base64.b85encode(zlib.compress(b, 9)).decode(), 112))
    table = b"".join(struct.pack("<I", at << 2 | kind) for at, kind in sorted(fixes))
    names = textwrap.fill(repr(labels), 112, initial_indent="    ", subsequent_indent="    ")
    return (f"PROGRAM_SIZE = {len(body)}\nSTATE_USED = {state}\nLABELS = (\n{names}\n)\n"
            f"BODY = (\n{pack(body)}\n)\nFIXES = (\n{pack(table)}\n)\n")


if __name__ == "__main__":
    old = TARGET.read_text()
    a, b = old.index("# <made by tools/menu_look/make.py>\n") + len("# <made by tools/menu_look/make.py>\n"), old.index("# </made>")
    new = old[:a] + text() + old[b:]
    if "--check" in sys.argv:
        sys.exit("nfl2k5_menu_look.py is not what the sources give" if new != old else 0)
    TARGET.write_text(new)
    print(re.search(r"PROGRAM_SIZE = \d+", new)[0])
