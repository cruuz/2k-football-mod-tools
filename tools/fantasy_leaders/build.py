"""Compile Fantasy Leaders with the menus' shared pieces (tools/menu_look) and the strip of scores. Needs gcc and binutils (32 bit)."""
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("menu_look_build", HERE.parent / "menu_look/build.py")
core = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(core)

CODE_SIZE, STATE_SIZE = 36864, 4096                      # room on the disc
SOURCES = ("core", "../league_ticker/ticker", "../fantasy_leaders/fantasy")
ENTRIES = ("fantasy_page", "career_state")


def code(base, state, sources=SOURCES, relocations=False):
    was, core.STATE_SIZE = core.STATE_SIZE, STATE_SIZE
    try:
        return core.code(base, state, sources, room=CODE_SIZE, relocations=relocations, entries=ENTRIES)
    finally:
        core.STATE_SIZE = was


if __name__ == "__main__":
    body, labels = code(0x4000000, 0x4010000)
    print(len(body), labels["state_end"] - 0x4010000, {k: hex(labels[k]) for k in ENTRIES})
