"""Compile the MyNFL pages together with the menus' shared pieces. Needs gcc and binutils (32 bit).

code(base, state, old_draw) -> (bytes, labels). `state` holds STATE_SIZE bytes, zeroed at the start.
Run it to write mod_editor/core/nfl2k5_mynfl_pages_code.py: the same code with the list of places that depend on
the three addresses, so a build needs no compiler. --check only compares.
"""
from base64 import b85encode
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
CORE = HERE.parent / "menu_look"
spec = importlib.util.spec_from_file_location("menu_look_build", CORE / "build.py")
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)

TICKER, TABLES = 512, 512             # the ticker's own words, at the end, and the player tables' before them
STATE_SIZE = 4300                     # everything writable: core, phone, hub, moment, boards; tables; ticker
SOURCES = (HERE / "phone.c", HERE / "boards.c", HERE / "moment.c", HERE / "hub.c", HERE / "standings.c", HERE / "status.c", HERE / "contract.c", HERE / "cap.c", HERE / "week.c", HERE / "inbox.c", HERE / "clip.c", CORE / "shown.c", CORE / "player_box.c", HERE.parent / "roster_table/roster.c", HERE / "season.c", HERE.parent / "league_ticker/ticker.c")
LABELS = ("phone_draw", "roster_page", "by_column", "column", "sort_column", "old_strip", "hub_page", "standings_page", "ranking_page", "status_page", "contract_page", "contract_tick", "cap_page", "week_page", "inbox_page", "picks_count", "picks_man", "clip_page", "healthy_column")
TARGET = HERE.parents[1] / "mod_editor/core/nfl2k5_mynfl_pages_code.py"
ROOM = 0x28000
VIEW_CODE, VIEW_STATE = 0x4100000, 0x4180000      # where the pictures without a console put them
BASE, STATE, OLD = 0x4000000, 0x4100000, 0x326250


def code(base, state, old_draw=OLD, sources=SOURCES, keep=()):
    with tempfile.TemporaryDirectory() as tmp:
        run = lambda *a: subprocess.run(a, cwd=tmp, check=True)
        run("as", "--32", CORE / "look.s", "-o", "look.o")
        for path in (CORE / "core.c", *sources):
            run("gcc", *core.FLAGS, "-DDRAFT_NAV", "-ffunction-sections", "-fdata-sections", "-I", CORE, path, "-o", path.stem + ".o")
        Path(tmp, "code.ld").write_text(core.LAYOUT % (base, ROOM, state, STATE_SIZE - TICKER - TABLES))
        run("ld", "-melf_i386", "--no-warn-rwx-segments", "-T", "code.ld", "--gc-sections", "-z", "noexecstack", *(f"-u{n}" for n in (*LABELS, *keep)), f"--defsym=ticker_state={state + STATE_SIZE - TICKER:#x}", f"--defsym=roster={state + STATE_SIZE - TICKER - TABLES:#x}",
            f"--defsym=old_draw={old_draw:#x}", "-e", f"{base:#x}", "look.o", "core.o",
            *(s.stem + ".o" for s in sources), "-o", "all.elf")
        run("objcopy", "-O", "binary", "-j", ".text", "all.elf", "body")
        rows = subprocess.check_output(["nm", "--defined-only", "all.elf"], cwd=tmp, text=True)
        labels = {k: int(v, 16) for v, t, k in map(str.split, rows.splitlines())}
        return Path(tmp, "body").read_bytes(), labels


def moved(a, b, step):
    """Offsets of the 32 bit words that differ by exactly `step` between two bodies."""
    assert len(a) == len(b)
    places, i = [], 0
    while i < len(a):
        if a[i] == b[i]:
            i += 1
            continue
        for at in range(max(0, i - 3), i + 1):
            if (int.from_bytes(b[at:at + 4], "little") - int.from_bytes(a[at:at + 4], "little") - step) % 2**32 == 0:
                break
        else:
            raise SystemExit(f"byte {i:#x} moves in a way this list cannot hold")
        places.append(at)
        i = at + 4
    return places


def module():
    # Steps that change every byte of an address, so no place is found one byte late.
    step = 0x01010140          # a multiple of 32: the linker aligns our tables
    body, labels = code(BASE, STATE, OLD)
    # The game's own functions are called relative to us: they move against the base, our own words with it.
    far, near = [], []
    other = code(BASE + step, STATE, OLD)[0]
    i = 0
    while i < len(body):
        if body[i] == other[i]:
            i += 1
            continue
        for at in range(max(0, i - 3), i + 1):
            d = (int.from_bytes(other[at:at + 4], "little") - int.from_bytes(body[at:at + 4], "little")) % 2**32
            if d in (step, 2**32 - step):
                (near if d == step else far).append(at)
                break
        else:
            raise SystemExit(f"byte {i:#x} moves in a way this list cannot hold")
        i = at + 4
    state = moved(body, code(BASE, STATE + step, OLD)[0], step)
    old = moved(body, code(BASE, STATE, OLD + step)[0], step)
    pack = lambda rows: " ".join(f"{b - a:x}" for a, b in zip([0] + rows, rows))
    blob = b85encode(zlib.compress(body, 9)).decode()
    out = ['"""Written by tools/mynfl_pages/build.py from its sources, ../menu_look and ../league_ticker. Do not edit."""',
           f"SIZE = {len(body)}", f"STATE_SIZE = {STATE_SIZE}", f"BASE, STATE, OLD_DRAW = {BASE:#x}, {STATE:#x}, {OLD:#x}",
           "LABELS = {" + ", ".join(f"'{k}': {labels[k] - BASE:#x}" for k in LABELS) + "}"]
    for name, rows in (("WITH_BASE", near), ("AGAINST_BASE", far), ("WITH_STATE", state), ("WITH_OLD_DRAW", old)):
        text = pack(rows)
        out.append(f"{name} = (")
        out += [f'    "{text[i:i + 110]}"' for i in range(0, len(text), 110)] + [")"]
    out.append("BODY = (")
    out += [f'    "{blob[i:i + 110]}"' for i in range(0, len(blob), 110)] + [")"]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    text = module()
    if "--check" in sys.argv:
        raise SystemExit(0 if TARGET.read_text() == text else f"{TARGET} is not what the sources give")
    TARGET.write_text(text)
    print(TARGET, len(text), "bytes,", text.split("\n")[1])
