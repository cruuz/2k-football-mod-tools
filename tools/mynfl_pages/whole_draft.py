"""A whole draft without a console: the game's own picks (0x325B90, 0x325A50, 0x324ED0), and after every pick random views, rows,
positions and clocks, each drawn. Anything that stops, changes the draft, runs into something or shows the old page is printed.

    python3 tools/mynfl_pages/whole_draft.py [clubs=SF] [seed=1] [looks=4]
"""
import random
import sys
import view_draft as v
from sweep import faults

if __name__ == "__main__":
    opt = dict(a.split("=") for a in sys.argv[1:])
    rnd, m = random.Random(int(opt.get("seed", 1))), v.Draft()
    users = opt.get("clubs", m.home).split(",")
    m.users(*users)
    for r in range(7):                                       # another order every round, two picks for one club now and then
        order = list(range(32))
        rnd.shuffle(order)
        if r % 3 == 1:
            order[rnd.randrange(32)] = m.me
        m.uc.mem_write(0xE3C0B4 + 32 * r, bytes(order))
    m.at(1, 1, view=0)
    m.room()
    seen, pictures, bad, picks = set(), 0, 0, 0

    def say(*words):
        global bad
        bad += 1
        print(f"round {m.get(0xE3C0A8) + 1} pick {m.get(0xE3C0A4) + 1}", *words, flush=True)
    while m.get(0xE3C0A8) < 7:
        for _ in range(int(opt.get("looks", 4))):
            view = rnd.randrange(5)
            m.put(0xC90A50, view)
            m.uc.mem_write(0xE3C0AC, v.struct.pack("<f", rnd.uniform(0, 210)))
            table = 0xC94040 if view == 4 else 0xC90FB4 + 0xA8C * view + 0x65C
            if view in (0, 2, 3) and rnd.random() < .3:
                m.call(0x174CB0, ecx=table, budget=400_000_000)      # the next position
            rows = m.get(0xC95C20) if view == 4 else m.get(table + 0xA4) if view != 1 else 0
            m.put(table + 0xBC, rnd.choice([0, max(rows, 1) - 1, rnd.randrange(max(rows, 1))]))
            before = [m.get(a) for a in (0xE3C0A8, 0xE3C0A4, 0xE3C0AC, 0xE3F06C)]
            flags = bytes(m.uc.mem_read(p + 8, 1)[0] for p in m.class_of)
            try:
                for _ in range(2):
                    m.log.clear()
                    m.draw("phone_draw", 300_000_000)
            except Exception as exc:
                say("view", view, "STOPS", type(exc).__name__, exc)
                continue
            pictures += 1
            if before != [m.get(a) for a in (0xE3C0A8, 0xE3C0A4, 0xE3C0AC, 0xE3F06C)] or flags != bytes(m.uc.mem_read(p + 8, 1)[0] for p in m.class_of):
                say("view", view, "CHANGED THE DRAFT")
            if ("old", 0) in m.log:
                say("view", view, "THE OLD PAGE")
            if view == 4:
                men = [m.get(0xC95C08 + 4 * i) for i in range(m.get(0xC95C20))]
                if len(set(men)) != len(men) or any(not m.uc.mem_read(p + 8, 1)[0] & 0x10 for p in men):
                    say("phone names somebody who is gone", men)
            for f in faults(m) if view < 4 else ():
                if f not in seen:
                    say("view", view, f)
                seen.add(f)
        m.call(0x325B90, ecx=m.menu, budget=400_000_000)
        m.call(0x325A50, ecx=m.menu, budget=400_000_000)
        m.call(0x324ED0, ecx=m.menu, budget=400_000_000)
        picks += 1
        if picks % 32 == 0:
            print("picks", picks, "pictures", pictures, "lines", bad, flush=True)
    print("DRAFT OVER after", picks, "picks,", pictures, "pictures,", bad, "lines")
