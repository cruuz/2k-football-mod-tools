"""Random presses over all pages but draft and contracts, a picture after each: no fault, and nothing of the game's own memory changed.

    python3 tools/mynfl_pages/storm.py [steps=400] [seed=1]
"""
import hashlib
import random
import sys
import view_hubs as v
from sweep import OPENS, PAGES, faults

if __name__ == "__main__":
    opt = dict(a.split("=") for a in sys.argv[1:])
    rnd, m, seen, bad = random.Random(int(opt.get("seed", 1))), v.Hubs(), set(), 0
    m.trap(0x2BA3A0, lambda: 0)
    pages = [p for k in opt.get("pages", "hub,tables,week").split(",") for p in PAGES[k]]      # no weekly preparation in the offseason
    page = pages[0]
    # the season, the rosters, the league's own data; ours lies elsewhere. Around our state a strip nobody may write to.
    league = lambda: hashlib.sha256(m.uc.mem_read(0xE3C000, 0x1C000) + m.uc.mem_read(m.team(0), 32 * 0x1F4)).digest()
    edge = v.build.VIEW_STATE + v.build.STATE_SIZE
    m.uc.mem_write(edge, b"\x5a" * 256)
    m.open(page)
    for step in range(int(opt.get("steps", 400))):
        press = rnd.choice(("page", "page", "row", "row", "row", "club", "phase", "day", "wait"))
        if press == "club":
            m.club = m.team(rnd.randrange(32))
            for i in range(32):
                m.put(0xE5775C + 4 * i, int(m.team(i) == m.club))
            for va in (0xE576CC, 0xE3C0A0):
                m.put(va, m.club)
        if press == "phase":
            m.put(0xE576A4, rnd.randrange(1, 10))
            m.put(0xE51E60 + 4 * rnd.randrange(32), rnd.randrange(3))
        if press == "day":
            m.put(0xC8B1F8, rnd.randrange(7))
        if press == "page":
            page = rnd.choice(pages)
        if press != "wait" and press != "row":
            if page in OPENS:
                m.call(OPENS[page], ecx=m.menu, budget=60_000_000)
            m.open(page)
        rows = [i for i in range(m.get(m.live + 8)) if not m.get(m.live + 0x18 + 0x2C * i)] or [0]
        if press == "row":
            m.put(m.menu + 4, rnd.choice(rows))
        elif m.get(m.menu + 4) not in rows:
            m.put(m.menu + 4, rows[0])
        before = league()
        where = f"step {step} {press} page {page:x} row {m.get(m.menu + 4)}"
        try:
            for _ in range(rnd.choice((1, 1, 2, 5))):
                m.message(7)
        except Exception as exc:
            print("FAULT", where, type(exc).__name__, exc, flush=True)
            bad += 1
            continue
        if league() != before:
            print("CHANGED THE LEAGUE", where, flush=True)
            bad += 1
        if bytes(m.uc.mem_read(edge, 256)) != b"\x5a" * 256:
            print("BEHIND OUR STATE", where, flush=True)
            m.uc.mem_write(edge, b"\x5a" * 256)
            bad += 1
        for f in faults(m):
            if f not in seen:
                print(where, f, flush=True)
            seen.add(f)
    print("steps", step + 1, "faults", bad, "words", len(seen))
