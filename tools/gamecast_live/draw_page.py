"""GameCast Live drawn without a console: python3 draw_page.py OUT [current|quarter|scoring|final|kickoff|sign|empty] [AWAY HOME]

The installed code runs; what it asks the simulation is answered here by hand (see scenes)."""
import struct
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "menu_look"))
import preview

LOG = 0xE53874


class Live(preview.Page):
    def __init__(self):
        super().__init__(sources=("core", "../gamecast_live/gamecast"))

    def value(self, va, v):
        self.trap(va, (lambda: v() & 0xFFFFFFFF) if callable(v) else (lambda: v & 0xFFFFFFFF))

    def real(self, va, v):
        """A function that answers in st(0); v is a number or a function of ECX."""
        at = self.alloc(4)
        self.uc.mem_write(va, b"\xd9\x05" + struct.pack("<I", at) + b"\xc3")
        self.uc.hook_add(self.u.UC_HOOK_CODE, lambda *_: self.uc.mem_write(at, struct.pack("<f", v(self.reg("ECX")) if callable(v) else v)),
                         begin=va, end=va)

    def scene(self, league=1, away="MIA", home="SF", tab=0, row=4, rows=(), score=(0, 0), clock=341, quarter=0, down=0, go=10., ball=19., plays=(),
              drives=(), man=("Malik", "Willis"), last="3-6 at SF 27. Malik Willis (MIA) ran right side for 8 yards (Warner)",
              numbers=(("2", "ATT"), ("10", "YDS"), ("0", "TD"), ("0", "FUM")), offense=0, kick=0, extra=0, final=0, sign=None):
        abbr = [t.abbreviation for t in self.doc.teams[:32]]
        self.season(home, 1)
        a, h = (self.team(abbr.index(k)) for k in (away, home))
        club = (a, h)
        self.home = h
        self.value(0x61C60, a), self.value(0x61C50, h)
        self.put(0xA96B68, h)
        self.value(0x105470, score[1]), self.value(0x105490, score[0])
        self.value(0x105450, club[offense]), self.value(0x105460, club[1 - offense])
        for va, v in {0x1054B0: clock, 0x1054E0: quarter, 0x1054F0: down, 0x105520: kick, 0x105540: 0, 0x105530: extra, 0xEC210: final}.items():
            self.value(va, v)
        self.real(0x105500, go), self.real(0x105510, ball)
        self.put(0xE576A0, league)
        self.value(0x2791B0, club[0]), self.value(0x279190, club[1]), self.value(0x105550, final), self.value(0x64BF0, 0)
        table = self.alloc(0x100)
        for va, v in {0xB9C270: tab, 0xB9C238: table, table + 0xBC: row, 0xB9C268: bool(sign), 0xB9C260: sign[0] if sign else 0,
                      0xB9C264: club[sign[1]] if sign else 0, 0xB9C278: 0 if man else -1}.items():
            self.put(va, v & 0xFFFFFFFF)
        self.value(0x27A870, len(rows))
        cells = [[self.string(c) for c in r] for r in rows]
        self.value(0x27A910, lambda: cells[self.reg("EDX")][0]), self.value(0x27AA00, lambda: cells[self.reg("EDX")][1])
        self.put(0xE53800, max(0, len(drives) - 1))
        self.value(0xBBDB0, 0), self.value(0xBBDD0, len(plays))
        for i, p in enumerate(plays):
            kind, _, gain = p
            self.uc.mem_write(LOG + 20 * i, struct.pack("<IbbbbIIb3x", kind, gain, 0, 0, 0, 0, 0, gain))
        self.value(0xBCD50, lambda: plays[self.reg("ECX")][1])
        self.value(0x27ABF0, lambda: min(self.reg("EDX"), len(drives) - 1))
        self.value(0xBBD50, 0), self.value(0xBBD80, len(drives) - 1)
        d = lambda k: (lambda: drives[self.reg("ECX")][k])
        self.value(0xBBE30, (lambda: 1 - drives[self.reg("ECX")][0]) if drives else 1 - offense)
        self.value(0xBBEA0, d(3)), self.value(0xBD710, d(4)), self.value(0xBBFB0, d(5))
        self.real(0xBBE50, lambda i: drives[i][1]), self.real(0xBC810, lambda i: drives[i][2])
        player = 0
        if man:
            player = self.find(*man) or 0
        self.value(0x150400, player), self.value(0x150680, club[offense])

        def words():
            self.uc.mem_write(self.reg("ECX"), (last + "\0").encode("utf-16le"))
        self.trap(0x150620, words)

        def number():
            sp = self.reg("ESP")
            head, k = self.get(sp + 4), self.get(sp + 8)
            self.uc.mem_write(self.reg("ECX"), ((numbers[k][head] if k < len(numbers) else "") + "\0").encode("utf-16le"))
        self.trap(0x150490, number, 8)

    def played(self, plays, tab=1, row=1, **kind):
        """Play By Play in a game on the field. plays: (drive, home, clock, quarter, sentence, yards to the goal line, gain, kind).
        Which play a row belongs to is found by the game's own code; only the sentences are given here."""
        quarter = lambda q: [i for i, p in enumerate(plays) if p[3] == q]
        rows, before = [], None
        for i in quarter(tab):
            if plays[i][0] != before:
                before = plays[i][0]
                rows.append(("", "49ERS" if plays[i][1] else "DOLPHINS"))
            rows.append((plays[i][2], plays[i][4]))
        if tab == 6:
            rows = SCORING
            self.trap(0x27A5E0, lambda: 1), self.value(0xBBEE0, len(plays) - 2)
        self.scene(**{"rows": rows, "drives": [(0, 0, 0, 0, 0, 0)] * 32,
                      "plays": [(p[7], p[5], p[6]) for p in plays], **kind})
        self.value(0x64BF0, 1)
        lst = self.alloc(0x100)
        self.value(0xF31B0, lst), self.put(lst + 0x64, tab), self.put(lst + 0xBC, row)
        for i, p in enumerate(plays):
            self.uc.mem_write(LOG + 20 * i, struct.pack("<IbbbbIIb3x", p[0] << 7 | p[7], p[6], 0, 0, 0, 0, 0, p[6]))
        drives = sorted({p[0] for p in plays})
        first = {d: min(i for i, p in enumerate(plays) if p[0] == d) for d in drives}
        end = {d: max(i for i, p in enumerate(plays) if p[0] == d) + 1 for d in drives}
        self.put(0xE53800, drives[-1]), self.put(0xE53804, len(plays))
        self.value(0xBBDB0, lambda: first[self.reg("ECX")]), self.value(0xBBDD0, lambda: end[self.reg("ECX")])
        inside = lambda: quarter(self.reg("ECX")) or [0]
        self.value(0xBBD50, lambda: plays[inside()[0]][0]), self.value(0xBBD80, lambda: plays[inside()[-1]][0])

        def span():
            q, sp = quarter(self.reg("ECX")), self.reg("ESP")
            self.put(self.reg("EDX"), q[0] if q else 0), self.put(self.get(sp + 4), q[-1] + 1 if q else 0)
        self.trap(0x240B20, span, 4)
        self.value(0x27ABF0, lambda: next((plays[i][0] for i in quarter(tab) if row <= self.row_of(plays, quarter(tab), i)), 0xFFFFFFFF))
        self.value(0xBBE30, lambda: 1 - plays[first[self.reg("ECX")]][1])
        self.value(0xBBEA0, 0), self.value(0xBD710, 0)
        self.real(0xBBE50, lambda d: plays[first[d]][5]), self.real(0xBC810, lambda d: sum(p[6] for p in plays if p[0] == d))
        said = {d: f"{end[d] - first[d]} plays, {sum(p[6] for p in plays if p[0] == d)} yards, 3:0{d % 10}" for d in drives}
        self.trap(0xBD850, lambda: self.uc.mem_write(self.reg("EDX"), (said[self.reg("ECX")] + "\0").encode("utf-16le")))
        self.trap(0x150620, lambda: self.uc.mem_write(self.reg("ECX"), (plays[self.reg("EDX")][4] + "\0").encode("utf-16le")))

    @staticmethod
    def row_of(plays, inside, i):
        n, before = -1, None
        for k in inside:
            n += 1 + (plays[k][0] != before)
            before = plays[k][0]
            if k == i:
                return n

    def field_game(self, quarter=2, clock=341., side=1, down=3, to_go=6, goal=19, kind=4, points=(17, 21), over=0):
        """The clock, down and ball of a game on the field, as the scorebar reads them."""
        at, spot, way = self.alloc(32), self.alloc(64), self.alloc(32)
        self.uc.mem_write(at + 16, struct.pack("<f", clock))
        self.put(0xE6028C, 0 if over else at), self.put(0xE602C4, quarter), self.put(0xE602B4, kind)
        team = 0xE5FC20 if side else 0xE5FC60
        self.put(0xE60280, team), self.put(0xE602EC, spot), self.put(spot + 4, down)
        self.uc.mem_write(spot + 0x18, struct.pack("<f", (50.0 - goal) * 91.44)), self.uc.mem_write(spot + 0x28, struct.pack("<f", (50.0 - goal + to_go) * 91.44))
        self.put(team + 8, way), self.put(way + 12, way), self.uc.mem_write(way + 4, struct.pack("<f", 1.0))
        self.put(0xE5FF80, 6)
        self.real(0xCB2D0, lambda club: points[club == self.home])

    def head_moment(self):
        """What the score head shows, as the page's own code reads it (played() of gamecast.c, kept in the program's state)."""
        self.draw("play_by_play")
        at = self.labels["gamecast_moment"]
        v = struct.unpack("<12i", self.uc.mem_read(at, 48))
        return dict(zip(("quarter", "seconds", "down", "go", "inches", "ball", "points", "offense", "kick", "extra", "over"), (*v[:6], v[6:8], *v[8:12])))

    def find(self, first, last):
        """The man's record in the roster, by his names."""
        for i in range(32):
            t = self.team(i)
            for k in range(0x40, 0x100, 4):
                p = self.get(t + k)
                if not 0x10000 < p < 0xFFFFFF0:
                    continue
                try:
                    if self.text_at(self.get(p + 0x10)) == first and self.text_at(self.get(p + 0x14)) == last:
                        return p
                except Exception:
                    continue
        return 0


class Real(Live):
    """A game that was really played: a memory picture (128 MB, physical) of a running console. Its log, its clubs and its men are read
    by the game's own functions; nothing is answered by hand but the open list with the sheet and the row."""

    def __init__(self, image, directory=0xF000):
        super().__init__()
        abbr = [t.abbreviation for t in self.doc.teams[:32]]
        self.logos = {self.text_at(self.get(self.team(i) + 0x10c)): preview.F / f"espn/x/cdn/dark/{dict(LAR='lar', WAS='wsh').get(a, a.lower())}.png"
                      for i, a in enumerate(abbr)}
        ram = memoryview(Path(image).read_bytes())
        word = lambda at: struct.unpack_from("<I", ram, at)[0]

        def page(va):
            e = word(directory + (va >> 22) * 4)
            if not e & 1:
                return None
            if e & 0x80:
                return (e & 0xFFC00000) + (va & 0x3FFFFF)
            e = word((e & 0xFFFFF000) + (va >> 12 & 1023) * 4)
            return e & 0xFFFFF000 if e & 1 else None
        for va in range(0xA6C000, 0xE61000, 0x1000):        # the program's own variables; the letters' page stays this tool's
            if va not in (0xA90000, 0xA91000) and (at := page(va)) is not None and at + 4096 <= len(ram):
                self.uc.mem_write(va, bytes(ram[at:at + (0x320 if va == 0xE60000 else 4096)]))
        have = [(a, b) for a, b, _ in self.uc.mem_regions()]
        for block in range(0x1510000 & -0x10000, 0x8000000, 0x10000):                              # what it had loaded
            pages = [(va, at) for va in range(block, block + 0x10000, 0x1000) if (at := page(va)) is not None and at + 4096 <= len(ram)]
            if pages and not any(a < block + 0x10000 and block <= b for a, b in have):
                self.uc.mem_map(block, 0x10000)
                for va, at in pages:
                    self.uc.mem_write(va, bytes(ram[at:at + 4096]))
        self.list = self.alloc(0x100)
        self.value(0xF31B0, self.list)
        self.put(self.live + 0xa80, self.list + 0xe0), self.put(self.list + 0xe4, 3)      # one of three pages, as the game's list 0xAC9538
        away, home = self.call(0x61C60), self.call(0x61C50)
        self.value(0x2791B0, away), self.value(0x279190, home)      # they ask the page that is open

    def test_clock(self):
        """The test this picture comes from played quarters of another length than the option says (0xE602B0 against 0xE6000C), so the
        log's times (option * quarter - clock) are off by the difference in every quarter. Put them right."""
        option, long = self.get(0xE6000C) * 60, int(self.f(0xE602B0)[0])
        if option == long:
            return
        quarter, before = 1, None
        for i in range(self.get(0xE53804)):
            word = self.get(LOG + 20 * i)
            t = (word >> 14 & 0x1FFF) - (0x2000 if word >> 26 & 1 else 0)
            if before is not None and t < before - 60 and i > 1:
                quarter += 1
            before = t if i else None
            t = t + (long - option) * quarter if i else 0
            self.put(LOG + 20 * i, word & ~(0x1FFF << 14) | (t & 0x1FFF) << 14)
        self.put(0xE6000C, long // 60)

    def at(self, tab, row):
        self.put(self.list + 0x64, tab), self.put(self.list + 0xBC, row)


CURRENT = [("9:12", "Kick by Jake Moody (SF) for 65 yards, touchback"), ("7:12", "1-10 at MIA 32. Ollie Gordon (MIA) ran up the middle for 6 yards (Warner)"),
           ("6:34", "1-10 at MIA 38. Malik Willis (MIA) pass across the middle complete to Caleb Douglas (MIA) for 32 yards (Buckner)"),
           ("6:20", "1-10 at SF 30. Ollie Gordon (MIA) ran left side for 0 yards (Odighizuwa)"),
           ("6:07", "2-10 at SF 30. Malik Willis (MIA) pass across the middle complete to Greg Dulcich (MIA) for 3 yards (Odighizuwa, Warner)"),
           ("5:56", "3-6 at SF 27. Malik Willis (MIA) ran right side for 8 yards")]
PLAYS = [(1, 91, 19), (1, 72, 4), (2, 68, 6), (2, 62, 32), (1, 30, 0), (2, 30, 3), (1, 27, 8)]
DRIVES = [(0, 91, 72, 1, 0, 0), (1, 75, 12, 0, 0, 0), (0, 60, 28, 0, 0, 0), (1, 80, 35, 6, 0, 45), (1, 68, 68, 1, 0, 0), (0, 73, 41, 5, 1, 0)]
QUARTER = [("", "DOLPHINS")] + CURRENT[1:4] + [("", "49ERS")] + [("2:11", "1-10 at SF 25. Brock Purdy (SF) pass across the middle complete to Ricky Pearsall (SF) for 12 yards (Brooks)")]
SCORING = [("", "DOLPHINS"), ("4:40", "4-G at SF 1. Ollie Gordon (MIA) ran up the middle for 1 yard for a TOUCHDOWN Jason Sanders (MIA) extra point is good"),
           ("", "12 plays, 91 yards, 6:32"), ("", ""), ("", "49ERS")]
SCENES = {
    "current": dict(row=5, rows=CURRENT, plays=PLAYS), "quarter": dict(tab=1, row=1, rows=QUARTER, drives=DRIVES),
    "scoring": dict(tab=6, row=1, rows=SCORING, drives=DRIVES[:1] + DRIVES[3:], score=(7, 14)),
    "final": dict(row=5, rows=CURRENT, plays=PLAYS, final=1, score=(27, 24), quarter=4), "kickoff": dict(kick=1, clock=900, man=None, last=""),
    "long": dict(score=(38, 45), row=2, rows=CURRENT[:2] + [("0:07", "3-22 at MIA 41. Penalty MIA (Amon-Ra St. Brown) unsportsmanlike conduct offsetting with SF (Kwamena Odighizuwa) roughing the passer, 15 yard penalty (declined)")] + CURRENT[2:],
                 plays=PLAYS + [(10, 19, -15), (2, 34, -6)], man=("Trevor", "Lawrence"), clock=7, quarter=4, down=3, go=22., ball=59., offense=1,
                 last="3-22 at SF 41. Trevor Lawrence (JAX) pass deep right side intended for Travis Etienne Jr. (JAX) incomplete, broken up by the defense (Odighizuwa)",
                 numbers=(("28", "CMP"), ("41", "ATT"), ("412", "YDS"), ("3", "TD"))),
    "sign": dict(row=5, rows=CURRENT, plays=PLAYS, sign=(4, 0), score=(6, 0), extra=1),
}

GAME = [(0, 1, "15:00", 1, "Kick by Jason Sanders (MIA) for 65 yards, touchback", 65, 0, 1)] + [
    (0, 1, c, 1, w, g, n, k) for c, w, g, n, k in (
        ("14:55", "1-10 at SF 35. Christian McCaffrey (SF) ran up the middle for 4 yards (Seiler)", 65, 4, 1),
        ("14:21", "2-6 at SF 39. Brock Purdy (SF) pass across the middle complete to Ricky Pearsall (SF) for 12 yards (Brooks)", 61, 12, 2),
        ("13:40", "1-10 at MIA 49. Penalty MIA (Bradley Chubb) encroachment, 5 yard penalty (accepted)", 49, 5, 10),
        ("13:22", "1-5 at MIA 44. Christian McCaffrey (SF) ran left side for -3 yards (Phillips, Chubb)", 44, -3, 1))] + [
    (1, 0, c, 1, w, g, n, k) for c, w, g, n, k in (
        ("9:12", "1-10 at MIA 32. Ollie Gordon (MIA) ran up the middle for 6 yards (Warner)", 68, 6, 1),
        ("8:34", "2-4 at MIA 38. Malik Willis (MIA) pass across the middle complete to Caleb Douglas (MIA) for 32 yards (Buckner)", 62, 32, 2),
        ("7:50", "1-10 at SF 30. Malik Willis (MIA) ran right side for 8 yards (Warner)", 30, 8, 1))]
LONG = (1, 0, "0:07", 1, "3-22 at MIA 41. Penalty MIA (Amon-Ra St. Brown) unsportsmanlike conduct offsetting with SF (Kwamena Odighizuwa) "
        "roughing the passer, 15 yard penalty (declined)", 59, -15, 10)
PLAYS_PAGE = {"longest": dict(tab=1, row=10), "scores": dict(tab=6, row=1), "log": dict(tab=1, row=2), "drive": dict(tab=1, row=0), "none": dict(tab=5, row=0)}

if __name__ == "__main__":
    out, name = sys.argv[1], (sys.argv[2:] or ["current"])[0]
    if name == "real":                                     # OUT real IMAGE SHEET ROW [SHEET ROW ...]
        m = Real(sys.argv[3])
        m.test_clock()
        m.prompts(s7="for Box Score", s10="to Exit")
        for k in range(4, len(sys.argv), 2):
            m.at(int(sys.argv[k]), int(sys.argv[k + 1]))
            for _ in range(3):
                r = m.draw("play_by_play")
            print(sys.argv[k:k + 2], "drawn", r, "instructions", m.steps)
            m.paint(out.replace(".png", f"_{sys.argv[k]}_{sys.argv[k + 1]}.png"))
        sys.exit()
    clubs = dict(zip(("away", "home"), sys.argv[3:5]))
    m = Live()
    if name in PLAYS_PAGE:
        m.played(GAME + [LONG], **PLAYS_PAGE[name], man=("Brock", "Purdy"), numbers=(("9", "CMP"), ("14", "ATT"), ("121", "YDS"), ("1", "TD")), offense=1, **clubs)
        m.field_game()
    else:
        m.scene(**{**SCENES[name], **clubs})
    m.prompts(s7="for Box Score", s1="for Box Score", s10="to Exit")
    m.put(m.live + 0x5AC + 28, 0)
    for _ in range(3):
        r = m.draw("play_by_play" if name in PLAYS_PAGE else "gamecast")
    print(name, "drawn", r, "instructions", m.steps, "code bytes", m.size)
    m.paint(out)
