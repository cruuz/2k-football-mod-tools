"""Draw the ticker without a console (tools/menu_look/preview.py): real code, real roster, real 2026 results.
The moves, injuries and season totals are written in here, they are made up. python3 ticker_preview.py OUT.png"""
import os
from pathlib import Path
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
MENU = Path(os.getenv("MENU_LOOK", HERE.parent / "menu_look"))
sys.path.insert(0, str(MENU))
import build
import preview as menu

TICKER_STATE = menu.STATE + 0x400
HAMSTRING = 18 | 20 << 5


def code(base, state, sources=("core", "schedule"), ratings=(0xC4830, 0xC4860, 0xC48A0)):
    """build.code with the ticker's file beside the core's."""
    run = subprocess.run

    def with_ticker(cmd, **k):
        cmd = list(cmd)
        if cmd[0] == "gcc" and Path(cmd[-3]).name == "ticker.c":
            cmd[-3] = HERE / "ticker.c"
            cmd.append(f"-I{MENU}")
        if cmd[0] == "ld":
            cmd.insert(1, f"--defsym=ticker_state={TICKER_STATE:#x}")
        return run(cmd, **k)
    build.subprocess.run = with_ticker
    try:
        return build.code(base, state, (*sources, "ticker"), ratings)
    finally:
        build.subprocess.run = run


class Desk(menu.Page):
    def __init__(self):
        menu.build = type("B", (), {"code": staticmethod(code)})
        super().__init__(sources=("core", "schedule"))
        self.rows = 0

    def man(self, first, last):
        for c in range(32):
            t = self.team(c)
            for i in range(self.uc.mem_read(t + 0x11c, 1)[0]):
                p = self.get(t + 4 * i)
                if (self.text_at(self.get(p + 0x10)), self.text_at(self.get(p + 0x14))) == (first, last):
                    return p
        raise KeyError((first, last))

    def move(self, kind, who, club, value=0, last=True):
        p = who if isinstance(who, int) else self.man(*who)
        self.uc.mem_write(0xE3F070 + 12 * self.rows, struct.pack("<3I", kind | value << 5 | last << 31, p, self.team(club)))
        self.rows += 1
        self.put(0xE3F06C, self.rows)
        return p

    def spot(self, name):
        return self.labels[name]

    def go(self, x, times=2):
        """Entry at the left stands at x; no time passes."""
        for _ in range(times):
            self.put(TICKER_STATE + 16, 0)
            self.uc.mem_write(TICKER_STATE + 76, struct.pack("<f", x))
            self.draw("schedule" if times > 1 else "page_end")


WEEK, CLUB = 12, "MIN"                            # counted from 0: the thirteenth week's results; the person's club


def example():
    """The Vikings' desk after week 13. Results and records are real. MADE UP: every move, injury, big play and season total."""
    m = Desk()
    m.season(CLUB, WEEK + 1)
    m.put(0xE576A4, 8)                            # the season, not the preseason
    codes = [m.text_at(m.get(m.team(i) + 0x10c)) for i in range(32)]
    for d in range(8):                            # the game's own table of divisions
        for k in range(4):
            code = m.text_at(m.get(0xACEE38 + 0x30 * d + 12 * k))
            m.put(0xE576D4 + 4 * codes.index(code), d)
    m.put(0xE576C0, WEEK)                         # the finals and their big plays belong to the running week
    m.prompts(s15="for Weekly Schedule", s7="to play or simulate", s12="for Team", s10="for Franchise Menu")
    club = {t.abbreviation: i for i, t in enumerate(m.doc.teams[:32])}
    pick = lambda c, pos, n=0: [p for p in (m.get(m.team(club[c]) + 4 * i) for i in range(53)) if m.uc.mem_read(p + 0x35, 1)[0] == pos][n]
    for w in range(WEEK + 1):                     # a week that isn't played yet in reality gets made up scores
        for g in range(17):
            at = w * 17 + g
            if m.uc.mem_read(0xE57C40 + at * 8, 1)[0] == 0:
                m.uc.mem_write(0xE57C40 + at * 8, b"\3")
                m.uc.mem_write(0xE587F0 + at * 10, bytes([7, 3 * (g % 3), 7 * (g % 2), 3, 0, 0, 7, 3 * (g % 4), 7 * (g % 3 == 1), 0]))
    for g in range(17):
        d = bytes(m.uc.mem_read(0xE57C40 + (WEEK * 17 + g) * 8, 8))
        if d[0] == 3:
            s = m.uc.mem_read(0xE587F0 + (WEEK * 17 + g) * 10, 10)
            won = d[1] if sum(s[:5]) >= sum(s[5:]) else d[2]
            qb = [m.get(m.team(won) + 4 * i) for i in range(53)]
            qb = next(p for p in qb if m.uc.mem_read(p + 0x35, 1)[0] == 0)
            m.uc.mem_write(0xE5968C + (g * 5 + 3) * 28, struct.pack("<3I4f", 13, qb, qb, 212 + 17 * g, 2, 0, 0))
    m.put(0xE5775C + 4 * club[CLUB], 1)            # the person's club
    m.move(1, pick("LV", 7, -1), club["LV"])
    m.move(3, pick(CLUB, 4, -1), club[CLUB])
    m.move(5, pick("DAL", 3, -1), club["DAL"])
    m.move(3, pick("NYG", 4, -1), club["NYG"])
    m.move(7, pick("CLE", 16), club["CLE"], last=False)
    m.move(7, 0, club["NYJ"], value=1, last=True)
    m.uc.mem_write(0xE3F070 + 12 * (m.rows - 1) + 4, bytes(4))
    m.move(8, pick("TEN", 4, -1), club["TEN"])
    for c, pos, kind, weeks in (("BUF", 9, 10, 3), ("DET", 4, 12, 7), (CLUB, 3, 0, 2)):
        p = pick(c, pos)
        m.put(p + 0x20, m.get(p + 0x20) & ~(255 << 22) | 1 << 31 | 1 << 30 | weeks << 22)
        m.put(p + 0x28, m.get(p + 0x28) & ~0x3FF | HAMSTRING)
        if kind:
            m.move(kind, p, club[c])
    stats = {8: ("QB", 0, 2611, "BUF KC CIN"), 2: ("RB", 7, 904, "PHI ATL DET"), 13: ("WR", 3, 861, "CIN MIN DAL"), 19: ("DE", 16, 19, "CLE DAL PIT"),
             20: ("CB", 4, 5, "DEN NYJ SEA")}
    m.totals = {(pick(c, pos), f): top - 37 * i if top > 99 else top - i for f, (_, pos, top, cs) in stats.items() for i, c in enumerate(cs.split())}
    m.trap(0x14EE40, lambda: m.totals.get((m.reg("ECX"), m.reg("EDX")), 0))
    return m, club, pick


if __name__ == "__main__":
    out = sys.argv[1]
    m, club, pick = example()
    for _ in range(33):
        m.draw("schedule")
    T = lambda i: m.get(TICKER_STATE + 12 + 4 * i)
    from PIL import Image
    m.put(0xE576C0, WEEK + 1)                            # the page as it is before the next week, the scores without their big plays
    m.go(520)
    m.paint(out.replace(".png", "_page.png"))
    m.put(0xE576C0, WEEK)
    m.draw("schedule")
    for _ in range(33):
        m.draw("schedule")
    strips, last = [], None
    for step in range(600):
        kind, at, shown = T(2), T(5), T(4)
        if (kind, shown > 0) != last and kind < 9 and not (kind and shown):
            if kind == 0 and last and last[0] == 8:
                break
            last = (kind, shown > 0)
            m.go(470)
            m.paint(out.replace(".png", f"_{len(strips)}.png"))
            strips.append(Image.open(out.replace(".png", f"_{len(strips)}.png")).crop((0, 840, 1706, 960)))
            print(kind, at, " ".join(w[1] for w in m.log if w[0] == "word")[-300:], m.steps, "pieces", len(m.log), flush=True)
        m.go(m.f(TICKER_STATE + 76)[0] - 450, 1)
    page = Image.new("RGB", (1706, 124 * len(strips)), (90, 90, 90))
    for i, s in enumerate(strips):
        page.paste(s, (0, 124 * i))
    page.save(out.replace(".png", "_all.png"))
    m.put(0xE576A4, 5)                            # the draft: made up picks
    for i, c in enumerate(("LV", "NYJ", "MIN", "TEN")):
        m.uc.mem_write(0xE3F070 + 12 * m.rows, struct.pack("<3I", 4 | 0 << 5 | i << 21 | 1 << 31, pick(c, 3, 1), m.team(club[c])))
        m.rows += 1
        m.put(0xE3F06C, m.rows)
        if i < 3:
            m.draw("schedule")
    m.draw("schedule")
    m.go(520)
    m.paint(out.replace(".png", "_draft.png"))
    print("draft", T(2), [w[1] for w in m.log if w[0] == "word"][-24:])
