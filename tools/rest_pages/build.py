"""Compile the remaining menu pages with the menus' shared pieces (tools/menu_look). Needs gcc and binutils (32 bit)."""
import importlib.util
import os
from pathlib import Path
import re
import tempfile

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("menu_look_build", HERE.parent / "menu_look/build.py")
core = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(core)

core.FLAGS = [*core.FLAGS, "-DTWO_CLUBS", "-DPERSON_RING"]      # the wall of a page before a game has two ends; a player's overall is the ring
CODE_SIZE, STATE_SIZE = 147456, 1024                    # room on the disc
TICKER = 512                                            # the ticker's own words, at the end of the state
SOURCES = ("core", "shown", "player_box", "ring", "../rest_pages/rest", "../rest_pages/playoffs", "../rest_pages/awards", "../rest_pages/league", "../rest_pages/setup", "../rest_pages/lineup", "../rest_pages/rookie", "../rest_pages/versus", "../rest_pages/way_in", "../rest_pages/bracket", "../rest_pages/chart", "../rest_pages/book", "../rest_pages/credits", "../rest_pages/typing", "../rest_pages/coach", "schedule", "../league_ticker/ticker", "../rest_pages/career")
ENTRIES = ("rating_calls", "rest_page", "nothing", "versus_early", "versus_scene", "tree_actions", "tree_row", "book_pad", "typing_behind", "first_person_show", "coach_page", "career_look", "menu_picture")
LOOK = ("first_person", "versus", "versus_colours", "sides")            # for the tests and drawings only


# MyCareer's own addresses, known only on the finished disc: the program asks for them by name (mc_...). While it is compiled
# each one stands at a place of its own that nothing else can lie on.
CAREER = tuple(sorted(set(re.findall(r"\bmc_(\w+)", (HERE / "career.c").read_text()))))
CAREER_BASE, CAREER_STEP = 0x6000000, 0x2000


def code(base, state, sources=SOURCES, relocations=False, career=None):
    """career: {name: address} of an installed MyCareer; without it the stand-ins."""
    where = {n: career[n] if career else CAREER_BASE + CAREER_STEP * i for i, n in enumerate(CAREER)}
    was, core.STATE_SIZE = core.STATE_SIZE, STATE_SIZE - TICKER
    try:
        with tempfile.TemporaryDirectory() as tmp:
            text = "".join(f".globl mc_{n}\\n.set mc_{n}, {va:#x}\\n" for n, va in where.items())
            text += f".globl ticker_state\\n.set ticker_state, {state + STATE_SIZE - TICKER:#x}\\n"
            Path(tmp, "career_names.c").write_text(f'__asm__("{text}");\n')
            return core.code(base, state, (*sources, f"{tmp}/career_names"), room=CODE_SIZE, relocations=relocations, entries=ENTRIES + LOOK)
    finally:
        core.STATE_SIZE = was


if __name__ == "__main__":
    body, labels = code(0x4000000, 0x4010000)
    print(len(body), {k: hex(labels[k]) for k in ENTRIES})
