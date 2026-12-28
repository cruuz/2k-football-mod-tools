"""The player tables without a console: the game's own table engine and our code on the real roster, drawn to a picture.

Not a picture of the running game. See ../menu_look/preview.py for what stands in for the console. Added here: memory for
the game's table (0x48700), the menu's live block (0x6E2D0), the pad (0x709B0, 0xF3780), no sound.
"""
import atexit
import importlib.util
from pathlib import Path
import struct
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent), str(HERE.parent / "menu_look")]
import preview as menus          # noqa: E402
spec = importlib.util.spec_from_file_location("roster_build", HERE / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
spec = importlib.util.spec_from_file_location("roster_current", HERE / "current.py")
current = importlib.util.module_from_spec(spec)
spec.loader.exec_module(current)
if menus.XBE.exists() and not hasattr(menus, "older_xbe"):        # the shared program is of 12/23; one copy of today's state for a process
    _kept = tempfile.TemporaryDirectory(prefix="roster_table_")
    atexit.register(_kept.cleanup)
    menus.older_xbe, menus.XBE = menus.XBE, Path(_kept.name) / menus.XBE.name
    menus.XBE.write_bytes(current.current(menus.older_xbe.read_bytes()))
PAGES = {"contracts": 0x540650, "rosters": 0x555098, "agents": 0x53EC38, "trade": 0x55A0F0, "block": 0x55A31C,
         "choose": 0x571E58, "needs": 0x582EA0, "needs_draft": 0x583040, "combine": 0x583230, "wire": 0x583470}
QB, HB, WR, CB, ALL = 0, 7, 3, 4, 17
OWN_STATE = menus.CODE + 0x700000              # our words lie behind everything else: the program's place is larger than the 64 KB between the menus' two


class Tables(menus.Page):
    """built=True runs the program exactly as mod_editor/core/nfl2k5_roster_table.py puts it on a disc. scores=True puts the
    menus' program beside it, whose ticker_draw then draws the strip at the foot and ring_for the overall, as in a build with menu_look;
    ring=True alone: only the overall."""
    NEAR, NEAR_STATE = menus.CODE + 0x600000, menus.CODE + 0x640000

    def __init__(self, install, built=False, scores=False, ring=None, **k):
        super().__init__(xbe=menus.XBE, sources=("core", "sample_ticker"), **k)
        if built:
            from mod_editor.core import nfl2k5_roster_table as table
            reserve = self.reserve()
            body, self.labels, changes = table._image(menus.CODE, OWN_STATE, self.get, 2026, reserve=reserve, ticker=self.beside() if scores else 0,
                                                     ring=(self.beside() and self.near["ring_for"]) if (scores if ring is None else ring) else 0)
            for va, _old, new in changes:
                self.put(va, new)
        else:
            body, self.labels = build.code(menus.CODE, OWN_STATE, sources=("sample_ticker",))
        self.size = len(body)
        self.uc.mem_write(menus.CODE, body)
        self.used, self.sizes, self.pad = 0, {}, 0
        self.trap(0x48700, self.take)
        self.trap(0x48870, lambda: None)
        self.trap(0x14D390, lambda: None)
        self.trap(0x6E2D0, lambda: self.live)
        self.trap(0x2498A0, lambda: 0)
        self.trap(0x709B0, lambda: int(self.reg("ECX") == 0))
        self.trap(0xF3780, lambda: self.pad, 4)
        self.trap(0x14D310, lambda: None)
        self.table = self.live + 0x65C
        self.roster = self.labels["roster"]
        self.put(0xE3C278, 75300)                        # the cap of the first season, in 4,000 dollars, and every club's salaries by the game's own sum
        for c in range(32):
            self.call(0xC3F00, ecx=self.team(c), budget=20_000_000)
        self.put(0xE3C0A0, self.team(31))                # the person's club, and that it is a person's
        self.put(0xE5775C + 4 * 31, 1)
        self.uc.mem_write(0xCC1C20, struct.pack("<f", 86400))      # free agency: seconds until the league's next day
        self.put(0xAED65C, 2)                            # pages side by side: the wire is the third of its strip, the combine the second of
        self.put(0xAECC70, 1)                            # its own; a page that isn't the strip's present one is replaced by the game at once
        if not built:
            install(self)

    def beside(self):
        """The menus' program as it is on the disc, at a place of its own with words of its own; the address of its ticker_draw."""
        from mod_editor.core import nfl2k5_menu_look as look
        self.uc.mem_write(self.NEAR, look.program(self.NEAR, self.NEAR_STATE, look.GAME_RATINGS))
        self.near = {name: self.NEAR + at for name, at in look.LABELS.items()}
        return self.near["ticker_draw"]

    def season(self, *a, **k):
        me = super().season(*a, **k)
        self.put(0xE576A0, 2)                            # a MyNFL with 32 teams; empty, the game takes every team of the roster file
        self.put(0xE576AC, 32)
        self.put(0xE576B8, 0)                            # the disc counts from 2026 (0x247AC7); 22 was the count from 2004: everybody 22 years older
        return me

    def reserve(self):
        """What the build reads of the pages INJURED RESERVE and PRACTICE SQUAD, out of the program in front of us."""
        from mod_editor.core import nfl2k5_roster_table as table
        self.disc = Path(menus.XBE).read_bytes()
        return table._reserve(self.disc)

    def reserve_open(self, squad, club, pick=0, top=0, on_roster=0):
        """The page as its module leaves it: which list, whose, the chosen row, the first of its seven rows."""
        at = self.reserve()
        step = at[0][squad][0]
        self.put(self.menu + 0x100, 0)
        self.put(self.menu, step - 8)
        for i, v in enumerate((2 if squad else on_roster, club, pick, top, 0)):
            self.put(at[1] + 4 * i, v)
        self.step = self.labels["reserve_page"]

    def reserve_show(self, path=None, count=False):
        steps = [0]
        h = count and self.uc.hook_add(self.u.UC_HOOK_CODE, lambda *_: steps.__setitem__(0, steps[0] + 1))
        self.log.clear()
        self.call(self.labels["reserve_page"], ecx=self.menu, edx=7, budget=400_000_000)
        if count:
            self.uc.hook_del(h)
        self.steps = steps[0]
        if path:
            self.paint(path)

    def take(self):
        n = self.reg("EDX")
        at = self.alloc(n)
        self.used += n
        return at

    def open(self, page, club, mode=2):
        """What the game does when the page opens, for its one table."""
        self.used = 0
        for va, v in ((0xACECD0, mode), (0xACECD4, club), (0xACED60, 32), (0xACED94, 0)):
            self.put(va, v)
        self.put(self.menu + 0x100, 0)
        self.put(self.menu, page)
        first = self.get(page + 20)
        f = [self.get(first + 4 * i) for i in (3, 4, 1, 2)]
        self.uc.mem_write(self.roster, bytes(28))
        self.put(self.roster, 4)
        self.put(self.roster + 8, 4)
        self.put(self.roster + 20, club)
        self.put(self.live + 0x658, 1)
        self.put(self.live + 0xA80, 0)
        self.uc.mem_write(0xCB8C60, bytes([club]))       # whose men a trade page lists; the game copies it to table + 0x68 itself
        self.call(0x1749D0, ecx=self.table, edx=self.get(first), args=(self.menu, *f), budget=200_000_000)
        if self.get(self.table + 0x68) != club:          # only trade pages write it when they open; the others keep what they had
            self.put(self.table + 0x68, club)

    def message(self, n, pad=0, count=False, budget=400_000_000):
        self.pad = pad
        steps = [0]
        h = count and self.uc.hook_add(self.u.UC_HOOK_CODE, lambda *_: steps.__setitem__(0, steps[0] + 1))
        r = self.call(self.labels["roster_page"], ecx=self.menu, edx=n, budget=budget)
        if count:
            self.uc.hook_del(h)
        self.steps = steps[0]
        return r

    def position(self, code):
        while self.get(self.get(self.get(self.table + 0x5C)) + 32) != code:
            self.call(0x174CB0, ecx=self.table, budget=200_000_000)

    BUTTONS = {"L": 0xF, "R": 0xE, "WHITE": 0x10, "BLACK": 0x11, "Y": 0xD, "COVERED": 5, "BACK": 3}
    PADS = {"LEFT": 4, "RIGHT": 8, "STICK LEFT": 0x4000000, "STICK RIGHT": 0x8000000}

    def press(self, name):
        """One button as the page gets it, then the picture. UP and DOWN move the engine's cursor within the list."""
        n, at = self.get(self.table + 0xA4), self.table + 0xBC
        if name in ("UP", "DOWN", "FOOT"):
            if n:
                self.put(at, n - 1 if name == "FOOT" else (self.get(at) + (1 if name == "DOWN" else n - 1)) % n)
        elif name in self.PADS:
            self.message(6, self.PADS[name])
        elif name == "Y":
            self.call(self.labels["sort_column"], ecx=self.table, budget=200_000_000)
        else:
            self.message(self.BUTTONS[name])
        self.log.clear()
        self.message(7)

    def storm(self, times, seed=1):
        """Every button `times` times in changing order. Returns the order, for a fault to be repeated."""
        import random
        names = [b for b in (*self.BUTTONS, *self.PADS, "UP", "DOWN", "FOOT") if b not in ("COVERED", "BACK")] * times + ["COVERED"] * times
        random.Random(seed).shuffle(names)
        done = []
        for b in names:
            done.append(b)
            try:
                self.press(b)
                if b == "COVERED":                               # another page came and went: only ever as a pair
                    self.press("BACK")
            except Exception as exc:
                raise AssertionError(f"{type(exc).__name__} {exc} at {self.reg('EIP'):#x} after {done[-6:]}") from exc
        return done

    # Places that may be empty in the running game too: the ends of the disc's words and of
    # the game's own "2 yrs" (0xACECD8), the season (0 = the first), the camera's block (kept and put
    # back as a whole), the running number of an offer and of a place on the block, and the free places of the offers
    # (15 records of 60 bytes, the first is the open one). 0x5818F0: Team Needs' first list, position 0 = quarterback.
    MAY_BE_EMPTY = ((0x10000, 0x1000), (0xE60320, 0x5D3A1), (0xA6AF00, 0x400), (0xACECD8, 0x28), (0xE576B8, 4),
                    (0x5818F0, 4), (0xCB8C54, 4), (0xCB8C61, 1), (0xE3C27C, 0x3C * 15))

    # Functions of the game that may find something empty while they work for the page: letter spacing, the building of
    # words, the owner of a draft pick (0 = the first club), which clubs are a person's (only one is), and whether a MyCareer
    # is loaded (0x14E69B0 looks for its mark at 0x14F26B0).
    MAY_FIND_EMPTY = {0x246C41, 0x246C61, 0xEEDC4, 0xEEDCA, 0xEEDD4, 0xEEE08, 0xEFE3C, 0x322BA0, 0xC4D5F, 0x14E69B0}

    def empty(self):
        """Every global that is read and found empty while the page is drawn, with the reader (from our own code: its place
        in it). Not explained above = the preview hides a fault (UI_RULES.md): fill it with what the game has there."""
        code, state, out = menus.CODE, OWN_STATE, {}

        def read(uc, access, at, size, value, data):
            by = self.reg("EIP")
            if any(uc.mem_read(at, size)):
                return
            if not code <= by < code + self.size:
                if 0xA00000 <= at < 0x1500000 and by not in self.MAY_FIND_EMPTY and not any(a <= at < a + n for a, n in self.MAY_BE_EMPTY):
                    out.setdefault(at, by)
                return
            if at == self.table + 0xB0:
                return                                           # how many teams the list goes through: the free agents and the block have none
            if at >= 0x3000000 and not self.table <= at < self.table + 0xBC:
                return                                           # our own words, the stack, pictures; 0xBC: the cursor
            if self.ARENA <= at < self.ARENA + 0x1A0000 or any(a <= at < a + n for a, n in self.MAY_BE_EMPTY):
                return                                           # a man's rating may be 0
            out.setdefault(at, by - code)

        hook = self.uc.hook_add(self.u.UC_HOOK_MEM_READ, read)
        self.uc.ctl_flush_tb()                                   # code translated earlier would not call the new hook
        seen = self.uc.hook_add(self.u.UC_HOOK_MEM_READ, lambda *_: total.__setitem__(0, total[0] + 1), begin=self.table + 0x5C, end=self.table + 0x5F)
        total = [0]
        self.log.clear()
        self.message(7)
        self.uc.hook_del(hook)
        self.uc.hook_del(seen)
        assert total[0], "the watch on reads did not work"
        return out

    def men(self):
        n, at = self.get(self.table + 0xA4), self.get(self.table + 0x40)
        return [self.get(at + 4 * i) for i in range(n)]

    def name(self, p):
        return " ".join(self.text_at(self.get(p + o)) for o in (0x10, 0x14))

    def own(self, i):
        return self.get(self.roster + 4 * i)

    def show(self, path):
        self.log.clear()
        self.message(7)
        self.paint(path)


def install(m):
    from mod_editor.core import nfl2k5_roster_table as table
    title = m.string(table.TITLE)
    m.labels["extra"] = m.alloc(table.EXTRA)
    m.uc.mem_write(m.labels["extra"], table.extra(m.get, m.labels))
    for va, _old, new in table.edits(m.get, m.labels, reserve=(m.reserve() or [()])[0]):
        m.put(va, new)
    m.put(PAGES["contracts"], title)


if __name__ == "__main__":
    out, only = Path(sys.argv[1]), sys.argv[2:]                 # further words: only these pictures, "p6 p9"; p1 = p1 to p5
    want = lambda n: not only or n in only
    out.mkdir(parents=True, exist_ok=True)
    m = Tables(install)
    m.season("MIN", 8)
    m.put(0xE576B8, 0)
    m.prompts(s7="for Options", s10="to return")
    print("code", m.size)
    if want("p1"):
        m.open(PAGES["contracts"], 31)
        m.show(out / "p1_all_positions.png")
        print(len(m.men()), "men, memory", m.used, "first picture", m.steps, "instructions", [m.name(p) for p in m.men()[:4]])
        m.show(out / "p1_all_positions.png")
        m.message(7, count=True)
        print("next pictures", m.steps, "letters", sum(len(i[2]) for i in m.log if i[0] == "glyphs") // 4)
        m.message(6, 4)                                  # one page back: the contract
        m.show(out / "p2_contracts.png")
        m.message(6, 8)
        m.position(QB)
        m.show(out / "p3_quarterbacks.png")
        m.message(0x11)                                  # black: all clubs
        m.show(out / "p4_quarterbacks_all_clubs.png")
        print(len(m.men()), "men, memory", m.used, "picture", m.steps)
        m.message(0x10)
        m.position(WR)
        m.open(PAGES["contracts"], 13)                   # another club, a hurt man, sorted by speed
        m.position(WR)
        m.message(6, 0x8000000)
        m.call(m.labels["sort_column"], ecx=m.table)
        m.show(out / "p5_receivers_by_speed.png")
    names = [t.abbreviation for t in m.doc.teams[:32]]
    for name, page, club, mode in (("p6_trade", "trade", names.index("SF"), 2), ("p7_rosters", "rosters", 22, 0)):
        if not want(name[:2]):
            continue
        m.open(PAGES[page], club, mode)
        m.put(m.table + 0xBC, 1)
        if name == "p6_trade":                       # a made up offer: 49ers and Bears
            men, chicago = m.men(), m.team(names.index("CHI"))
            m.uc.mem_write(0xE3C27C, bytes(60))
            m.put(0xE3C0A0, m.team(club))
            m.put(0xE3C27C + 8, m.team(club))             # as Begin Trade leaves it: one man, no other club yet
            m.put(0xE3C27C + 12, men[0])
            m.show(out / "p6_trade_begun.png")
            for at, v in ((0, 1), (8, m.team(club)), (12, men[2]), (0x18, 2), (0x20, chicago), (0x24, m.get(chicago)), (0x28, m.get(chicago + 12))):
                m.put(0xE3C27C + at, v)
        m.show(out / (name + ".png"))
        print(name, len(m.men()), m.steps)
        if name == "p6_trade":
            m.position(16)                           # the longest position name
            m.show(out / "p8_trade_edge.png")
