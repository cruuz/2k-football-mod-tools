"""Every club, every part of the year, every list page on a real save: no fault, no empty word, no word over another or off the picture.

    python3 tools/mynfl_pages/sweep.py [pages=hub|contract|tables|week|cap|mail] [clubs=0,1,2] [phases=1,8]
"""
import random
import struct
import sys
import view_hubs as v
from contract_cases import OFFER, SIGN, free_agents, open_offer
from collections import Counter

PAGES = {"hub": (0x522190, 0x52533C, 0x525664, 0x51FEE4, 0x5203C4, 0x52054C, 0x51FCE4, 0x51FADC), "tables": (v.STANDINGS, v.RANKING, v.STATUS), "week": tuple(v.WEEK.values()), "cap": (0x584BA8,)}
OPENS = {0x51F630: 0x2B1810, 0x51F880: 0x2B1820, 0x51F758: 0x2B1830, 0x51F9A8: 0x2B1840}       # what the game works out when it opens


def boxes(m):
    """(word, x0, y0, x1, y1), in the 640 wide picture, of everything written with the menu's fonts, moving ticker left out."""
    out = []
    for e in m.log:
        if e[0] == "glyphs" and e[2] and e[1] != "icons":
            xs, ys = [p[0] for p in e[2]], [p[1] for p in e[2]]
            out.append([e[1], min(xs), min(ys), max(xs), max(ys)])
    words, i = [], -1
    for e in m.log:                                       # a word's glyphs follow it
        if e[0] == "word":
            words.append([e[1], None])
        elif e[0] == "glyphs" and e[2] and words and e[1] != "icons":
            xs, ys = [p[0] for p in e[2]], [p[1] for p in e[2]]
            b = [min(xs), min(ys), max(xs), max(ys)]
            a = words[-1][1]
            words[-1][1] = b if a is None else [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
    return [(w, *b) for w, b in words if b]


def faults(m, foot=395, near=-3.75):                     # near: ten pixels of the measure sheet between two words of a line
    out = []
    bs = [b for b in boxes(m) if b[2] < foot]
    for i, a in enumerate(bs):
        if not a[0].strip():
            out.append("empty word")
        if a[1] < 30 or a[3] > 610:
            out.append(f"off the picture: {a[0]!r} {a[1]:.0f}..{a[3]:.0f}")
        for b in bs[i + 1:]:
            x, y = min(a[3], b[3]) - max(a[1], b[1]), min(a[4], b[4]) - max(a[2], b[2])
            if x > .4 and y > 3 and a[0] != b[0]:
                out.append(f"{a[0]!r} over {b[0]!r} by {x:.0f}")
            elif near < x <= .4 and y > 3 and a[0] != b[0]:
                out.append(f"{a[0]!r} touches {b[0]!r}, {-x * 2.667:.0f} pixels between")
    return out


if __name__ == "__main__":
    opt = dict(a.split("=") for a in sys.argv[1:])
    m, rnd, seen, n = v.Hubs(), random.Random(2), Counter(), 0
    clubs = [int(c) for c in opt["clubs"].split(",")] if "clubs" in opt else range(32)
    phases = [int(p) for p in opt["phases"].split(",")] if "phases" in opt else (1, 2, 3, 4, 5, 6, 7, 8, 9)
    m.trap(0x2BA3A0, lambda: 0)
    if "big" in opt:                                # the longest numbers a season can bring, and shares of 0 and 100
        big = m.alloc(16)
        m.uc.mem_write(big, struct.pack("<f", 5477.0) + b"\xd9\x05" + struct.pack("<I", big) + b"\xc2\x04\x00")
        m.uc.mem_write(0xCB240, b"\xe9" + struct.pack("<i", big + 4 - 0xCB245))
    for page in PAGES["hub"] if opt.get("pages") != "week" else ():      # the 32 clubs' units are looked up two a picture
        for _ in range(18):
            m.open(page)
            m.message(7)
    for t in clubs:
        m.club = m.team(t)
        for i in range(32):
            m.put(0xE5775C + 4 * i, int(i == t))
        for va in (0xE576CC, 0xE3C0A0):
            m.put(va, m.club)
        for phase in phases:
            m.put(0xE576A4, phase)
            if opt.get("pages") == "contract":
                mine = m.roster(m.club)
                men = [(p, 1, 0, SIGN) for p in mine if m.get(p + 0x24) & 15 == 1] + [(p, 4, 1, OFFER) for p in rnd.sample(free_agents(m), 25)]
                for man, kind, flag, page in men:
                    for i in range(100):
                        m.uc.mem_write(0xE3C600 + 16 * i, bytes(16))
                    if not open_offer(m, man, kind, flag):
                        continue
                    for other in range(rnd.randrange(4) if kind == 4 else 0):
                        m.call(0x323140, ecx=man, edx=m.team((t + 7 + other * 5) % 32), args=(1, 4, 0, 0, 0), budget=20_000_000)
                    for step in range(3):
                        for _ in range(step * 9):
                            m.call(0x3479A0, ecx=rnd.randrange(4), edx=1)
                        m.put(0xCB8C40, rnd.randrange(4))
                        m.uc.mem_write(0xCB8C48, struct.pack("<f", rnd.randrange(-5, 120) / 30))
                        m.open(page)
                        m.message(7)
                        n += 1
                        for f in faults(m):
                            if f not in seen:
                                print(m.doc.teams[t].abbreviation, phase, m.text_at(m.get(man + 0x14)), f, flush=True)
                            seen[f] += 1
                continue
            if opt.get("pages") == "mail":           # every kind of letter, in the list and opened, among nine others
                for kind in range(45):
                    man, other = rnd.choice(m.roster(m.team((t + 5) % 32))), (t + 5) % 32
                    rows = [(k, rnd.randrange(2), other if k == 23 else man, other) for k in rnd.sample(range(45), 9)]     # 23 keeps a club's number, not a man
                    rows.insert(rnd.randrange(10), (kind, 0, other if kind == 23 else man, other))
                    at = next(i for i, r in enumerate(rows) if r[0] == kind)
                    m.open(0x522A68)
                    m.mail(*rows)
                    for opened in (0, 1):
                        if opened:
                            m.read_letter(at)
                        else:
                            m.put(0xCC0FF4 + 0xBC, next(i for i in range(10) if struct.unpack("<H", m.uc.mem_read(0xCC1214 + 2 * i, 2))[0] == at))
                        try:
                            m.message(7)
                        except Exception as exc:
                            print("FAULT", t, phase, "letters", [r[0] for r in rows], "at", kind, opened, exc, hex(m.reg("EIP")), flush=True)
                            seen["stopped"] += 1
                            continue
                        n += 1
                        for f in faults(m):
                            if f not in seen:
                                print(m.doc.teams[t].abbreviation, "phase", phase, "letter", kind, "open" if opened else "list", f, flush=True)
                            seen[f] += 1
                continue
            for page in PAGES[opt.get("pages", "hub")]:
                m.put(0xC8B1F8, rnd.randrange(7))
                if page in OPENS:
                    m.call(OPENS[page], ecx=m.menu, budget=60_000_000)
                if "big" in opt:
                    for i in range(4):
                        m.put(0xC8B20C + 4 * i, rnd.choice((0, 0, 100, 7)))
                m.open(page)
                rows = range(6) if page == 0x584BA8 else [0] if page in v.ENTRY else [i for i in range(m.get(m.live + 8)) if not m.get(m.live + 0x18 + 0x2C * i)] or [0]
                for cursor in rows:
                    where = f"club {m.doc.teams[t].abbreviation} phase {phase} page {page:x} row {cursor}"
                    m.put(m.menu + 4, cursor)
                    if page == 0x584BA8:
                        m.put(m.live + 0x65C + 0xBC, cursor)
                    try:
                        for _ in range(17 if opt.get("pages") == "week" and phase > 6 and page not in (0x520088, 0x52D9F8) else 1):
                            m.message(7)
                    except Exception as exc:
                        print("FAULT", where, type(exc).__name__, exc, flush=True)
                        continue
                    n += 1
                    for f in faults(m):
                        if f not in seen:
                            print(where, f, flush=True)
                        seen[f] += 1
    print("pictures", n, "kinds of fault", len(seen))
