"""Compile the pages of NFL MOMENTS with the shared menu pieces; tables by moment come from the data files."""
import json, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MENU = HERE.parent / "menu_look"
ENTRIES = ("moments_list", "moments_page", "list_enter", "list_select", "list_back", "match_over", "match_starts", "page_enter", "page_play", "list_engine", "page_engine")
sys.path[:0] = [str(MENU)]
import build
FIELDS = json.loads((ROOT / "data/nfl2k5_espn25_fields.json").read_text())["moments"]
LOGOS = json.loads((ROOT / "data/nfl2k5_moments_logos.json").read_text())
ORDER = sorted(range(len(FIELDS)), key=lambda i: FIELDS[i]["date"])
plain = lambda n: lambda m: n
NAMES = dict(ARI=plain("cardinals"), ATL=plain("falcons"), BAL=plain("ravens"), BUF=plain("bills"), CAR=plain("panthers"), CIN=plain("bengals"), CLE=plain("browns"), DAL=plain("cowboys"), DEN=plain("broncos"), DET=plain("lions"), GB=plain("packers"), HOU=plain("oilers"), IND=plain("colts"), KC=plain("chiefs"), LA=lambda m: "rams" if m["date"] > "2000" else "raiders", MIA=plain("dolphins"), MIN=plain("vikings"), NE=plain("patriots"), NO=plain("saints"), NYG=plain("giants"), NYJ=plain("jets"), OAK=plain("raiders"), PHI=plain("eagles"), PIT=plain("steelers"), SD=plain("chargers"), SEA=plain("seahawks"), SF=plain("49ers"), STL=lambda m: "cardinals" if m["date"] < "1990" else "rams", TB=plain("buccaneers"), TEN=plain("titans"), WAS=plain("redskins"))


def clubs():
    """logo of a year -> the club's art code"""
    code = dict(cardinals=0, falcons=1, ravens=2, bills=3, panthers=4, bengals=6, cowboys=7, broncos=8, lions=9, packers=10, colts=11, chiefs=13, dolphins=14, vikings=15, patriots=16, saints=17,
                giants=18, jets=19, raiders=20, eagles=21, steelers=22, rams=23, chargers=24, seahawks=26, buccaneers=27, titans=28, commanders=29, browns=30)
    code["49ers"] = 25
    return {n: code[n.split("_")[0]] for n in LOGOS["names"] if n != "nfl_shield" and not n.startswith("sb_")}


def tables():
    names, club = LOGOS["names"], clubs()
    rows = ""
    for f in FIELDS:
        r = LOGOS["rows"][str(f["row"])]
        rows += f"{{{names.index(r['away'])},{names.index(r['home'])},{names.index(r['event']) if 'event' in r else 0}}},"
    places = list(dict.fromkeys(f["venue"] for f in FIELDS))
    text = "".join('"' + v + '\\0"\n' for v in places)
    return ('const unsigned char clubs[] = {' + ",".join(str(club[n]) for n in names[:names.index("nfl_shield")]) + '};\n'
            'typedef struct { unsigned char a, h, e; } Extra;\nconst Extra extras[] = {' + rows + '};\nconst unsigned char order[] = {' + ",".join(map(str, ORDER)) + '};\nconst unsigned char venue_of[] = {' + ",".join(str(places.index(f["venue"])) for f in FIELDS) + '};\nconst unsigned char venues[] =\n' + text + ';\n'
            'unsigned won(unsigned n) { return ((unsigned (__attribute__((fastcall)) *)(unsigned))0x20c390)(n); }\n')


CODE_SIZE, STATE_SIZE, ARCHIVES = 24576, 256, 0        # ARCHIVES: where our own words lie in the state, before the core's
# The whole program is compiled as one, so what a page without the core's title band never uses falls away.
WHOLE = ("-flto", "-fno-inline-functions-called-once", "-fomit-frame-pointer", "-fno-if-conversion", "-fno-tree-loop-im")


def code(base, state):
    """(bytes, labels) at an address; needs gcc and binutils (32 bit). The Studio never compiles, see build_module.py."""
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "tables.c").write_text(tables())
        subprocess.run(["as", "--32", MENU / "look.s", "-o", "look.o"], cwd=tmp, check=True)
        for name, path in (("core", MENU / "core.c"), ("moments", HERE / "moments.c"), ("tables", "tables.c")):
            subprocess.run(["gcc", *build.FLAGS, *WHOLE, path, "-o", f"{name}.o"], cwd=tmp, check=True)
        Path(tmp, "code.ld").write_text(build.LAYOUT % (base, CODE_SIZE, state, STATE_SIZE))
        flags = ["-nostdlib", "-static", "-no-pie", "-T", "code.ld"] + ["-Wl," + o for o in ("--build-id=none", "--gc-sections", "-z,noexecstack", "-e,moments_list")]
        keep = [f"-Wl,--undefined={n}" for n in (*ENTRIES, "write_label")]        # its arguments stay on the stack: the preview reads them there
        subprocess.run(["gcc", *(f for f in build.FLAGS if f != "-c"), *WHOLE, *flags, *keep, "look.o", "core.o", "moments.o", "tables.o", "-o", "all.elf"], cwd=tmp, check=True)
        subprocess.run(["objcopy", "-O", "binary", "-j", ".text", "all.elf", "body"], cwd=tmp, check=True)
        rows = subprocess.check_output(["nm", "--defined-only", "all.elf"], cwd=tmp, text=True)
        labels = {k: int(v, 16) for v, t, k in map(str.split, rows.splitlines())}
        assert labels["archives"] == state + ARCHIVES, hex(labels["archives"] - state)
        return Path(tmp, "body").read_bytes(), labels
