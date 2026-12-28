"""Compile the player tables together with the menus' shared pieces. Needs gcc and binutils (32 bit).

code(base, state) -> (bytes, labels), by the shared build (tools/menu_look/build.py) with its two hard rooms.
"""
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("menu_look_build", HERE.parent / "menu_look/build.py")      # both files are called build.py
core = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(core)

STATE_SIZE = 2048             # nfl2k5_roster_table.STATE_SIZE
SOURCES = ("core", "shown", "player_box", "../roster_table/wide", "../roster_table/season", "../mynfl_pages/trade", "../roster_table/needs", "../roster_table/reorder", "../roster_table/reserve_facts")
ENTRIES = ("roster_page", "depth_page", "depth_go", "depth_ask", "sort_value", "column", "by_column",
           "row_count", "row_man", "sort_column", "options", "season_base", "career_state", "ticker_place", "ring_place", "block_box", "reserve_page", "reserve_men", "reserve_now", "reserve_row", "reserve_line", "reserve_state", "reserve_store", "shown_overall", "overall_now", "room_after", "task_start", "pick_signs", "full_clock", "full_own", "leave_step", "step_stays", "cap_cut", "draft_over")


def code(base, state, sources=(), relocations=False):
    was, core.STATE_SIZE = core.STATE_SIZE, STATE_SIZE
    flags, core.FLAGS = core.FLAGS, [*core.FLAGS, "-DTICKER_ELSEWHERE", "-DRING_ELSEWHERE", "-DPERSON_RING"]
    try:
        return core.code(base, state, (*SOURCES, *sources), relocations=relocations, entries=ENTRIES)
    finally:
        core.STATE_SIZE, core.FLAGS = was, flags


if __name__ == "__main__":
    body, labels = code(0x4000000, 0x4010000)
    print(len(body), {k: hex(labels[k]) for k in ENTRIES})
