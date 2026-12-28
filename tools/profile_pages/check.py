"""The profile pages offline: every kind of profile on every page, then random presses. No fault, no word over another or off the
picture, no empty word, nothing written outside our own state.

    python3 tools/profile_pages/check.py [steps=300] [seed=1] [out=FOLDER]      FOLDER: a picture of every page and kind
"""
import hashlib
from pathlib import Path
import random
import sys

import made_up
import view

KINDS = {"played": ("CARTER", made_up.PLAYED, 1), "empty": ("NEW GUY", made_up.NONE, 1), "longest": (made_up.LONGEST, made_up.MOST, 2)}


def words(m):
    """(word, x0, y0, x1, y1) in the 640 wide picture; a word's letters follow it in the log."""
    out = []
    for e in m.log:
        if e[0] == "word":
            out.append([e[1], None])
        elif e[0] == "glyphs" and e[2] and out and e[1] != "icons":
            xs, ys = [p[0] for p in e[2]], [p[1] for p in e[2]]
            a, b = out[-1][1], [min(xs), min(ys), max(xs), max(ys)]
            out[-1][1] = b if a is None else [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
    return [(w, *b) for w, b in out if b]


def faults(m, foot=395):
    out, bs = [], [b for b in words(m) if b[2] < foot]
    out += [f"empty word {e!r}" for e in (r[1] for r in m.log if r[0] == "word") if not e.strip() and e]
    for i, a in enumerate(bs):
        if a[1] < 27 or a[3] > 613:
            out.append(f"off the picture: {a[0]!r} {a[1]:.0f}..{a[3]:.0f}")
        for b in bs[i + 1:]:
            x, y = min(a[3], b[3]) - max(a[1], b[1]), min(a[4], b[4]) - max(a[2], b[2])
            if x > .4 and y > 3:
                out.append(f"{a[0]!r} over {b[0]!r} by {x:.0f}")
    return out


def dress(m, kind, slot=0):
    name, state, seed = KINDS[kind]
    m.profile(made_up.record(name, state, seed), made_up.history(name, state, seed), slot)


def guest(m, kind="played"):
    name, state, seed = KINDS[kind]
    m.uc.mem_write(0xBA066C, made_up.history(name, state, seed))
    m.put(0xBA0668, 1)
    m.put(view.SLOT, 0xFFFFFFFF)
    m.put(view.MAN, 0)


def two(m, kind):
    """Two VIPs of a kind, the first one active, one with a favorite team and its own book, one without."""
    dress(m, kind, 1)
    dress(m, kind, 0)
    for slot, team, book in ((0, 15, 0xFFFFFFFF), (1, 26, 26)):
        m.put(view.U + slot * 0x1278 + 0x1270, team)
        m.put(view.U + slot * 0x1278 + 0x1274, book)
    m.put(view.ACTIVE, view.U)


def spelled(s):
    """A row's name in the Stat Book as our page spells it."""
    for a, b in (("Redzone", "RED ZONE"), ("2pt", "2-POINT"), ("PATs", "EXTRA POINTS"), ("TD", "TOUCHDOWN")):
        s = " ".join(b if w == a else w for w in s.split(" "))
    return s


def stat_book(m, sheet):
    """[what is missing] of one book, old against new: every row's name and value from the game's own two functions."""
    out, count = [], (0x5D, 0x46, 7)[sheet]
    pages = (count + 31) // 32 if count > 14 else 1
    per = -(-count // pages)
    for cursor in range(0, count, per):
        m.way(view.BOOK, cursor, sheet)
        have = [r[1] for r in m.log if r[0] == "word"]
        for row in range(cursor, min(cursor + per, count)):
            m.call(0x1422F0, ecx=row)
            name = spelled(m.text_at(m.reg("EAX"))).upper()
            m.call(0x142320, ecx=row)
            value = m.text_at(m.reg("EAX")).upper()
            if name not in have or have[have.index(name) - 1] != value:
                out.append(f"book {sheet} row {row} {name!r} {value!r}")
    return out


def coach(m, team):
    m.put(view.SLOT, 0xFFFFFFFF)
    m.put(view.MAN, m.get(m.team(team) + 0x14C))


def main():
    opt = dict(a.split("=") for a in sys.argv[1:])
    out = Path(opt["out"]) if "out" in opt else None
    m, bad, seen = view.Profile(), 0, set()
    m.frames = 1

    def look(where, page):
        nonlocal bad
        try:
            m.show(page)
        except Exception as exc:
            print("FAULT", where, type(exc).__name__, exc, flush=True)
            bad += 1
            return
        for f in faults(m):
            if f not in seen:
                print(where, f, flush=True)
            seen.add(f)

    for kind in KINDS:
        for who in ("vip", "guest"):
            dress(m, kind) if who == "vip" else guest(m, kind)
            for i, page in enumerate(view.VIP if who == "vip" else view.VIP[:5]):
                look(f"{who} {kind} page {i + 1}", page)
                if out:
                    m.paint(out / f"{who}_{kind}_{i + 1:02}.png")
    for kind in KINDS:
        two(m, kind)
        for page in (*view.ROWS, view.CHOOSE, view.BOOK):
            for sheet in range(3 if page == view.BOOK else 1):
                cursor, end = 0, 1
                while cursor < end:
                    where = f"{kind} {page:x} row {cursor} sheet {sheet}"
                    try:
                        end = m.way(page, cursor, sheet)
                    except Exception as exc:
                        print("FAULT", where, type(exc).__name__, exc, flush=True)
                        bad += 1
                    for f in faults(m):
                        if f not in seen:
                            print(where, f, flush=True)
                        seen.add(f)
                    cursor += 1 if page != view.BOOK else 13
        for sheet in range(3):
            for f in stat_book(m, sheet):
                print("MISSING", kind, f, flush=True)
                bad += 1
    m.put(view.SLOT, 3)                                      # a free place
    m.put(view.OPEN + 12, 0)
    m.way(0x574AF8, 4)
    seen.update(faults(m))
    for team in range(32):
        coach(m, team)
        for i, page in enumerate(view.COACH):
            look(f"coach of club {team} page {i + 1}", page)
    rnd, edge = random.Random(int(opt.get("seed", 1))), view.STATE + view.build.STATE_SIZE
    m.uc.mem_write(edge, b"\x5a" * 256)
    game = lambda: hashlib.sha256(m.uc.mem_read(view.U, 0x1278 * 4) + m.uc.mem_read(view.H, 0x3E78 * 4) + m.uc.mem_read(m.team(0), 32 * 0x1F4)
                                  + m.uc.mem_read(view.OPEN, 16)).digest()
    book, at, before = view.VIP, 0, game()
    for step in range(int(opt.get("steps", 300))):
        press = rnd.choice(("next", "next", "back", "other", "wait"))
        if press == "other":
            kind = rnd.choice(tuple(KINDS))
            pick = rnd.choice(("vip", "guest", "coach"))
            {"vip": lambda: dress(m, kind, rnd.randrange(4)), "guest": lambda: guest(m, kind), "coach": lambda: coach(m, rnd.randrange(32))}[pick]()
            book, at, before = {"vip": view.VIP, "guest": view.VIP[:5], "coach": view.COACH}[pick], 0, game()
        at = (at + {"next": 1, "back": -1}.get(press, 0)) % len(book)
        look(f"step {step} {press} page {book[at]:x}", book[at])
        if game() != before or bytes(m.uc.mem_read(edge, 256)) != b"\x5a" * 256:
            print("WRITTEN where we may not, step", step, press, flush=True)
            bad += 1
            before = game()
    print("faults", bad, "kinds of word trouble", len(seen))
    return bad + len(seen)


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
