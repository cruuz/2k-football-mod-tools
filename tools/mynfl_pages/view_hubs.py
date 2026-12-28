"""The desk, the front office and ESPN.com without a console, from the disc's own row lists and a real save. See saved.py.
"""
import importlib.util
from pathlib import Path
import struct
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent), str(HERE.parent / "menu_look")]
import preview as menus          # noqa: E402
import saved                     # noqa: E402

spec = importlib.util.spec_from_file_location("mynfl_build", HERE / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
DESK, OFFICE, ESPN = 0x522190, 0x52533C, 0x525664
STANDINGS, RANKING, STATUS = 0x54CEA0, 0x561448, 0x585548
ENTRY = {STANDINGS: "standings_page", RANKING: "ranking_page", STATUS: "status_page", 0x557B2C: "contract_page", 0x557DBC: "contract_page", 0x584BA8: "cap_page", 0x522A68: "inbox_page"}
WEEK = {"matchup": 0x51F4B0, "primetime": 0x51FBB0, "pass_o": 0x51F630, "pass_d": 0x51F880, "run_o": 0x51F758, "run_d": 0x51F9A8, "coach": 0x52D9F8, "results": 0x520088}
ENTRY |= dict.fromkeys(WEEK.values(), "week_page")
REPORT = 0x51FCE4                # the scouting report of the next opponent


class Hubs(menus.Page):
    def __init__(self, club=None, save=saved.SAVE, **k):
        self.strings = {}
        super().__init__(sources=("core",), roster=saved.body(menus.ROSTER, save), **k)
        body, self.labels = build.code(build.VIEW_CODE, build.VIEW_STATE)
        self.size = len(body)
        self.uc.mem_write(build.VIEW_CODE, body)
        self.old = []
        self.read_words()
        self.trap(0xF3E90, lambda: self.old.append(self.reg("EDX")) or 1)
        self.trap(0x14D310, lambda: None)
        self.club = saved.league(self, menus, save, club)
        for side in range(2):                        # the blocks the standings page lays out when it opens (0x3550F0)
            for k in range(4):
                self.put(0xAE92F0 + side * 0x600 + k * 0x40, k * 4)
                for j in range(4):
                    self.put(0xAE93C0 + side * 0x600 + (k * 4 + j) * 0x50, (4 if side else 0) + (3, 1, 2, 0)[k])
        self.put(0xAE9EE4, 0)

    def read_words(self):                                # what the pages' own program writes (the preview listens only to the core's)
        if getattr(self, "listens", None):
            self.uc.hook_del(self.listens)
        at = self.labels["write_label"]
        self.listens = self.uc.hook_add(self.u.UC_HOOK_CODE, self.own_label, begin=at, end=at)

    # Every word once: 2,600 pages opened in one go had filled the preview's memory up to the pages' own code (12/24).
    def string(self, s):
        if s not in self.strings:
            self.strings[s] = super().string(s)
        return self.strings[s]

    def alloc(self, n):
        at = super().alloc(n)
        assert at + n <= build.VIEW_CODE or at >= build.VIEW_STATE + 0x10000, "the preview's memory has reached the pages' code"
        return at

    def picture(self):                                   # the franchise's own strings (part 65) are asked for the same way as a picture
        if self.reg("EDX") == 0x47525453:
            if not hasattr(self, "letters"):
                data = (menus.F / "mynfl/letters_65_STRG.bin").read_bytes()[0x30:]
                self.letters = self.alloc(len(data))
                self.uc.mem_write(self.letters, data)
            return self.letters
        return super().picture()

    def mail(self, *rows):
        """Letters as the game keeps them: (kind, read, word, club) each; the page's own order is worked out by the game."""
        for i, (kind, read, word, club) in enumerate(rows):
            self.put(0xE40C90 + 12 * i, read | 0x3F << 1 | kind << 7 | club << 20)
            self.put(0xE40C94 + 12 * i, word)
            self.put(0xE40C98 + 12 * i, word)             # a trade's other half
        self.put(0xE41890, len(rows))
        self.call(0x3619B0)
        self.put(0xCC1204, 0)
        self.put(0xCC0FF4 + 0xBC, 0)

    def read_letter(self, i):                            # what A does (0x361DDA), without the game's old table
        self.put(0xCC1210, i)
        self.put(0xE40C90 + 12 * i, self.get(0xE40C90 + 12 * i) | 1)
        more = self.get(0xAECD00 + 0x34 * (self.get(0xE40C90 + 12 * i) >> 7 & 63) + 0x10)
        if more:
            self.call(more, ecx=i, budget=60_000_000)
        self.put(0xCC1204, 1)

    def portrait(self):
        man = self.reg("EDX")
        if man == self.get(self.club + 0x14C) + 0x3A:            # the coach's card asks with his record moved: +6 is his number
            return 0
        return super().portrait()

    def real(self, va):
        return struct.unpack("<f", bytes(self.uc.mem_read(va, 4)))[0]

    def roster(self, club):
        return [self.get(club + 4 * i) for i in range(self.uc.mem_read(club + 0x11C, 1)[0])]

    def open(self, page, cursor=0):
        self.put(self.menu, page)
        self.put(self.menu + 4, cursor)
        self.put(self.menu + 0x100, 0)
        if page == 0x584BA8:                                     # the only page here whose rows are the game's table
            self.put(self.live + 0x658, 1)
            self.put(self.live + 0x65C + 0xBC, cursor)
        rows, n = self.get(page + 0x10), 0
        while page not in ENTRY and self.get(rows + 0x34 * n + 4):
            r, item = rows + 0x34 * n, self.live + 0x10 + 0x2C * n
            self.uc.mem_write(item, bytes(0x2C))
            self.put(item + 4, r)
            self.put(item + 0x28, self.get(r + 4))
            if self.get(r + 0x2C):
                self.call(self.get(r + 0x2C), ecx=self.menu, edx=item)
            n += 1
        self.put(self.live + 8, n)
        if page == 0x51FEE4:                                     # the page's own way to close the days before or after the training
            self.trap(0x14FCD0, lambda: None)
            self.call(0x2ACB40, ecx=self.menu)
        words, table = {f"s{i}": "" for i in range(1, 18)}, self.get(page + 0xC)
        while table and self.get(table):                         # the page's own buttons, and nothing else: a page without a help table has none in the running game either
            words[f"s{self.get(table)}"] = self.text_at(self.get(table + 8))
            table += 12
        self.prompts(**words)

    def offer_box(self):
        """The offer of the trade page instead of these pages. It belongs to tools/roster_table; contract.c has a room_after of its own."""
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "offer.c"
            source.write_text(f'#define room_after offer_room_after\n#include "{HERE}/trade.c"\n')
            body, self.labels = build.code(build.VIEW_CODE, build.VIEW_STATE, sources=(*build.SOURCES, source), keep=("trade_offer",))
        self.uc.mem_write(build.VIEW_CODE, body)
        self.read_words()
        self.uc.mem_write(0xCB8C61, b"\0")

    def clip(self, page, start=0, end=15000, length=129000, playing=None, album="Select", song="Bounce"):
        """Stadium Music, start (0x52FD04) or end (0x52FE64) of a new clip; times in thousandths of a second."""
        words = {0x27F460: album, 0x27F9A0: song}
        for va, word in words.items():
            self.trap(va, lambda at=self.string(word): at)
        self.trap(0x27FF20, lambda: None, 4)
        self.trap(0x255000, lambda: playing or 0)
        for va, v in ((0xAEA100, 0), (0xAEA104, 0), (0xAEA108, start), (0xAEA10C, end), (0xAEA110, start), (0xAEA114, end),
                      (0xAEA118, length), (0xAEA11C, int(playing is not None)), (self.menu, page), (self.menu + 0x100, 0)):
            self.put(va, v)
        self.prompts(s6="to move start point", s7="to advance to selecting end point", s8="to preview clip", s10="to return to selecting track")
        self.log.clear()
        return self.call(self.labels["clip_page"], ecx=self.menu, budget=60_000_000)

    def message(self, msg, budget=60_000_000):
        self.log.clear()
        return self.call(self.labels[ENTRY.get(self.get(self.menu + 8 * self.get(self.menu + 0x100)), "hub_page")], ecx=self.menu, edx=msg, budget=budget)

    def show(self, path, page, cursor=0):
        self.open(page, cursor)
        n = [0]
        h = self.uc.hook_add(self.u.UC_HOOK_BLOCK, lambda u, a, size, d: n.__setitem__(0, n[0] + size // 3))
        for _ in range(17):                          # the 32 clubs are looked up two a picture
            self.message(7)
        n[0] = 0
        self.message(7)
        first, n[0] = n[0], 0
        self.message(7)
        self.uc.hook_del(h)
        print(path.name, "instructions", first, "then", n[0], "code bytes", self.size)
        self.paint(path)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    only = sys.argv[2:]
    m = Hubs(next((a[5:] for a in only if a.startswith('club=')), None))
    only = [a for a in only if '=' not in a]
    if not only or "season" in only:
        m.show(out / "h_desk.png", DESK)
        m.show(out / "h_office.png", OFFICE, 1)
        m.show(out / "h_espn.png", ESPN)
    if not only or "tables" in only:
        m.show(out / "h_standings.png", STANDINGS)
        m.show(out / "h_ranking.png", RANKING)
        for t, q in ((3, 2), (17, 1), (0, 0), (30, 3), (15, 1), (20, 0)):        # clubs that have clinched something
            m.uc.mem_write(m.team(t) + 0x1EA, bytes(int(k <= q) for k in range(4)))
        m.show(out / "h_standings_clinched.png", STANDINGS)
    if not only or "week" in only:
        me = [m.team(t) for t in range(32)].index(m.club)
        plan = [(0, 1), (0, 40), (0, 41), (0, 91), (1, 20), (1, 104), (2, 50), (2, 94), (2, 128), (3, 103), (4, 136)]
        for i, (day, what) in enumerate(plan):
            m.put(0xE42460 + (me * 500 + i) * 4, what | day << 28)
        m.put(0xE51E60 + 4 * me, 0)
        for name, page, cursor in (("home", 0x51FEE4, 1), ("home_after", 0x51FEE4, 6), ("saturday", 0x5203C4, 11), ("day", 0x5203C4, 7), ("coaching", 0x52054C, 0), ("report", 0x51FCE4, 0), ("report1", 0x51FCE4, 1), ("report2", 0x51FCE4, 2), ("report3", 0x51FCE4, 3), ("analysis", 0x51FADC, 2)):
            m.put(0xC8B1F8, 5 if name == "saturday" else 0)
            m.put(0xE51E60 + 4 * me, 2 if name in ("home_after", "saturday") else 0)
            m.open(page, cursor)
            for _ in range(18):                    # the places of the units are worked out over sixteen pictures
                if name in ("report1", "analysis"): m.message(7)
            m.show(out / f"w_{name}.png", page, cursor)
    if not only or "scout" in only:
        for name, page in WEEK.items():
            if name[:2] in ("pa", "ru"):
                m.call({"pass_o": 0x2B1810, "pass_d": 0x2B1820, "run_o": 0x2B1830, "run_d": 0x2B1840}[name], ecx=m.menu, budget=60_000_000)
            if name == "results":
                me = [m.team(t) for t in range(32)].index(m.club)
                for i, (day, what) in enumerate([(0, 1), (0, 40), (0, 41), (0, 91), (1, 20), (1, 104), (2, 50), (2, 94), (2, 128), (3, 103), (4, 136)]):
                    m.put(0xE42460 + (me * 500 + i) * 4, what | day << 28)
                m.call(0x2B1050, ecx=m.menu, budget=2_000_000_000)
                print([(round(m.real(0xC8B254 + 8 * i), 4), round(m.real(0xC8B258 + 8 * i), 4)) for i in range(17)], [round(m.real(0xC8B2DC + 4 * i), 4) for i in range(4)])
            if any(a.startswith("s_") for a in only) and f"s_{name}" not in only: continue
            m.show(out / f"s_{name}.png", page)
    if not only or "contract" in only:
        from contract_cases import cases
        for name, page, row in cases(m):
            m.put(0xCB8C40, row)
            m.show(out / f"c_{name}.png", page)
    if not only or "cap" in only:
        for i, row in enumerate((0, 2, 5)):
            m.show(out / f"h_cap{i}.png", 0x584BA8, row)
        from contract_cases import cases
        for name, page, row in cases(m):               # opened from an offer: what it does to every year
            m.open(0x584BA8, 1)
            m.put(m.menu + 0x100, 1); m.put(m.menu, page); m.put(m.menu + 8, 0x584BA8); m.put(m.menu + 12, 1)
            for _ in range(9): m.message(7)
            m.paint(out / f"h_cap_{name}.png")
    if not only or "status" in only:
        me = [m.team(t) for t in range(32)].index(m.club)
        m.put(0xE42160 + 4 * me, 0x02000000 | 9 << 17 | 1)      # goals: rush offense, rank 9; two years left
        m.put(0xCC2640, 2)
        m.put(0xCC2644, 1)
        m.trap(0x2BA3A0, lambda: 0)
        m.show(out / "h_status.png", STATUS)
    if "trade" in only:                              # built together with tools/roster_table; here alone on black
        m.offer_box()
        rec, them = 0xE3C27C, m.team(14)
        a, b = m.roster(m.club), m.roster(them)
        for i, v in enumerate((m.club, a[3], a[20], 0)):
            m.put(rec + 8 + 4 * i, v)
        for i, v in enumerate((them, b[1], 0, 0)):
            m.put(rec + 0x20 + 4 * i, v)
        m.uc.mem_write(rec + 0x18, struct.pack("<3H", 2, 0x1003, 0))
        m.uc.mem_write(rec + 0x30, struct.pack("<3H", 4, 0, 0))
        area = m.alloc(16)
        m.uc.mem_write(area, struct.pack("<4f", 96, 510, 1610, 806))
        m.log.clear()
        m.call(m.labels["trade_offer"], args=(area, them), budget=60_000_000)
        m.paint(out / "h_trade.png")
    if not only or "off" in only:
        m.put(0xE576A4, 3)
        m.show(out / "h_desk_off.png", DESK, 3)
        m.show(out / "h_office_off.png", OFFICE, 2)
        m.show(out / "h_espn_off.png", ESPN, 1)
