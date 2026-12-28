"""Compile Controller Assign with the menus' shared pieces (tools/menu_look). Needs gcc and binutils (32 bit)."""
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("menu_look_build", HERE.parent / "menu_look/build.py")
core = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(core)

core.FLAGS = [*core.FLAGS, "-DTWO_CLUBS"]                # the wall has two ends: visitors, home club
CODE_SIZE, STATE_SIZE = 24576, 512                       # room on the disc
SOURCES = ("core", "../rest_pages/versus", "../controller_assign/assign")
ENTRIES = ("assign_page", "nothing", "rating_calls")         # the last: which numbers this disc prints


def code(base, state, sources=SOURCES, relocations=False, ratings=(0xC4830, 0xC4860, 0xC48A0)):
    was, core.STATE_SIZE = core.STATE_SIZE, STATE_SIZE
    try:
        return core.code(base, state, sources, ratings, room=CODE_SIZE, relocations=relocations, entries=ENTRIES)
    finally:
        core.STATE_SIZE = was


if __name__ == "__main__":
    body, labels = code(0x4000000, 0x4010000)
    print(len(body), {k: hex(labels[k]) for k in ENTRIES})
