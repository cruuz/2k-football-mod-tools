"""Compile GameCast Live with the menus' core and write it into mod_editor/core/nfl2k5_gamecast_live.py.

Run without arguments; --check only compares. The work is tools/menu_look/make.py's, with other sources and marks."""
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "menu_look"))
import make

make.SOURCES = ("core", "../gamecast_live/gamecast")
make.LABELS = ("gamecast_event", "gamecast_draw", "play_by_play_event", "play_by_play_old", "gamecast_note")
TARGET = HERE.parents[1] / "mod_editor/core/nfl2k5_gamecast_live.py"
START, END = "# <made by tools/gamecast_live/make.py>\n", "# </made>"

if __name__ == "__main__":
    old = TARGET.read_text()
    a, b = old.index(START) + len(START), old.index(END)
    new = old[:a] + make.text() + old[b:]
    if "--check" in sys.argv:
        sys.exit("nfl2k5_gamecast_live.py is not what the sources give" if new != old else 0)
    TARGET.write_text(new)
    print(re.search(r"PROGRAM_SIZE = \d+", new)[0])
