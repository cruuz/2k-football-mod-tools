"""Old against new, value by value: what the game's own functions give for a profile against the words our pages write.

The game's Stat Book has a function for every number of a VIP (table 0x4FE808: name, function that prints it); the habits come
from the function that filled the old pages (0x34E7B0) and from the counters it reads. Run over many made-up VIPs:

    python3 tools/profile_pages/compare.py [profiles=40]
"""
import struct
import sys

import check
import made_up
import view

BOOK = 0x4FE808


def book(m, slot=0):
    """{name of a statistic: the text the game prints for it}, the first 77 rows of the Stat Book."""
    out = {}
    for i in range(77):
        name, say = struct.unpack("<2I", m.uc.mem_read(BOOK + 8 * i, 8))
        at = m.call(say, ecx=view.U + slot * 0x1278, budget=2_000_000)
        out[m.text_at(name)] = m.text_at(at)
    return out


def tenths(m, v):
    """"%.1f" as the game's printer (0x4A400) writes it: 16.25 becomes 16.2 there, 16.35 becomes 16.3."""
    if not hasattr(m, "scratch"):
        m.scratch = m.alloc(128)
        m.uc.mem_write(m.scratch, "%.1f\0".encode("utf-16le"))
    m.uc.mem_write(m.scratch + 16, struct.pack("<f", v))
    m.call(0x4A400, ecx=m.scratch + 32, edx=m.scratch, args=(m.scratch + 16,), budget=2_000_000)
    return m.text_at(m.scratch + 32)


def shown(m, page):
    m.show(page)
    return [r[1] for r in m.log if r[0] == "word"]


def cut(v):
    return f"{int(v * 100)}%"


def expected(m, b):
    """{page number: words that must stand on it}, all from the game's own numbers."""
    n = lambda name: int(b[name].replace(",", ""))
    f = lambda at: struct.unpack("<f", m.uc.mem_read(at, 4))[0]
    rate = lambda i: f(0xCB9210 + 4 * i)
    games = sum(struct.unpack("<3I", m.uc.mem_read(view.U + 0x1228, 12)))
    each = lambda v: tenths(m, v)
    out = {1: [cut(rate(i)) for i in range(19, 25)]}
    top = [rate(i) for i in range(5)]
    out[2] = [f"{int(100 * v / sum(top) + 1e-4)}%" for v in top if abs(100 * v / sum(top) - round(100 * v / sum(top))) > .01]
    out[4] = [f"{int(100 * v / sum(four) + 1e-4)}%" for four in ([rate(i) for i in range(14, 19)],) for v in four
              if abs(100 * v / sum(four) - round(100 * v / sum(four))) > .01] + [cut((16384 - rate(13)) / 32768)]
    out[2].append(cut(rate(6) / f(0x574F1C)))                                  # tap against charge, offense and defense
    out[3] = [cut((16384 - rate(40)) / 32768), cut(rate(7) / f(0x574F1C))]     # dive against wrap up: the old page's needle
    out[4].append(cut((16384 - rate(12)) / 32768))                             # interception against swat: the needle above
    out[6] = [each(n(a) / games) for a in ("Yards Rushing", "Yards Passing", "Points", "Yards Allowed Rushing", "Yards Allowed Passing", "Points Allowed")]
    out[7] = [b[a] for a in ("Running Plays", "Pass Plays", "Touchdowns Rushing", "Touchdowns Passing")]
    out[7] += [f"{n(a + ' Down Conversions')} OF {n(a + ' Down Conversion Attempts')}" for a in ("3rd", "4th")]
    out[8] = [f"{n('Yards Rushing'):,}", f"{n('Carries'):,} CARRIES", b["Touchdowns Rushing"]]
    out[8] += [each(sum(n("Yards Rushing " + a) for a in part) / games) for part in (("Outside Left",), ("Inside Left", "Inside Right"), ("Outside Right",))]
    out[8] += [each(sum(n("Carries " + a) for a in part) / games) + " CARRIES A GAME"
               for part in (("Outside Left",), ("Inside Left", "Inside Right"), ("Outside Right",))]
    out[9] = [f"{n('Completions')} OF {n('Pass Attempts')} PASSES", f"{n('Yards Passing'):,}", b["Touchdowns Passing"]]
    out[9] += [f"{n(f'Completions {w} {d}')} OF {n(f'Pass Attempts {w} {d}')}" for d in ("Short", "Medium", "Deep") for w in ("Left", "Middle", "Right")
               if n(f"Pass Attempts {w} {d}")]
    out[10] = out[6][:3] + ["116.9", "209.7", "23.0"]
    out[11] = [b["Redzone " + a] for a in ("Possessions", "Field Goals", "Touchdowns", "Stands", "Field Goals Allowed", "Touchdowns Allowed")]
    return out


def places(m, b):
    """Words of the passing chart and the rushing page that do not stand in their own column and row."""
    out, n = [], lambda name: int(b[name].replace(",", ""))
    m.show(view.VIP[8])
    at = check.words(m)
    for row, d in enumerate(("Deep", "Medium", "Short")):
        for col, w in enumerate(("Left", "Middle", "Right")):
            want = f"{n(f'Completions {w} {d}')} OF {n(f'Pass Attempts {w} {d}')}"
            if not any(x[0] == want and (x[1] + x[3]) / 2 > 84 + 119 * col and (x[1] + x[3]) / 2 < 84 + 119 * (col + 1)
                       and 128 + 80 * row < (x[2] + x[4]) / 2 < 128 + 80 * (row + 1) for x in at):
                out.append((want, w, d))
    m.show(view.VIP[7])
    at, games = check.words(m), sum(struct.unpack("<3I", m.uc.mem_read(view.U + 0x1228, 12)))
    for col, part in enumerate((("Outside Left",), ("Inside Left", "Inside Right"), ("Outside Right",))):
        want = tenths(m, sum(n('Carries ' + a) for a in part) / games) + " CARRIES A GAME"
        if not any(x[0] == want and 32 + 137 * col < (x[1] + x[3]) / 2 < 32 + 137 * (col + 1) for x in at):
            out.append((want, col))
    return out


def main():
    opt = dict(a.split("=") for a in sys.argv[1:])
    m, values, bad = view.Profile(), 0, 0
    m.frames = 1
    for seed in range(int(opt.get("profiles", 40))):
        m.profile(made_up.record("CARTER", seed=seed), made_up.history("CARTER", seed=seed))
        b = book(m)
        m.open(view.VIP[0])
        for wrong in places(m, b):
            print("profile", seed, "not in its place:", wrong)
            bad += 1
        m.open(view.VIP[0])
        for page, want in expected(m, b).items():
            have = shown(m, view.VIP[page - 1])
            for w in want:
                values += 1
                if w not in have:
                    print("profile", seed, "page", page, "game", repr(w), "is missing among", [h for h in have if any(c.isdigit() for c in h)][:24])
                    bad += 1
    print("values", values, "missing", bad)
    return bad


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
