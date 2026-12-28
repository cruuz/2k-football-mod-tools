"""Player Progress and Preparation Results without a console: the game's own table on a real save, the menus' program over it.

view_progress.py OUT [club] [sheet] [--ours]: --ours puts our Player Progress (weekly changes) on the program first.
"""
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent), str(HERE.parent / "menu_look")]
import preview as menus          # noqa: E402
import saved                     # noqa: E402

PROGRESS, PREPARED, DRILL = 0x551800, 0x551A40, 0x520D7C


class Progress(menus.Page):
    def __init__(self, club=None, save=saved.SAVE, **k):
        super().__init__(sources=("core", "pages", "../mynfl_pages/tables", "shown", "player_box", "ring", "eleven", "play_panel", "../playcall_look/diagram", "sample_ticker"),
                         roster=saved.body(menus.ROSTER, save), **k)
        self.club = saved.league(self, menus, save, club)
        for va, action in ((0x48700, self.take), (0x48870, lambda: None), (0x14D390, lambda: None), (0x6E2D0, lambda: self.live),
                           (0x709B0, lambda: int(self.reg("ECX") == 0)), (0x14D310, lambda: None)):
            self.trap(va, action)
        for va, name in ((0xF1C70, "print_1"), (0xF1C80, "print_2")):      # as on the disc: a cell's words come to the menus' letters
            self.uc.mem_write(va, b"\xe9" + struct.pack("<i", self.labels[name] - va - 5))
        self.table = self.live + 0x65C

    def picture(self):                                   # the franchise's own words (part 65) are asked for the same way as a picture
        if self.reg("EDX") == 0x47525453:
            if not hasattr(self, "letters"):
                data = (menus.F / "mynfl/letters_65_STRG.bin").read_bytes()[0x30:]
                self.letters = self.alloc(len(data))
                self.uc.mem_write(self.letters, data)
            return self.letters
        return super().picture()

    def stand(self, page):                               # one page above the desk, as in MyNFL: B goes back
        for at, v in ((0, 0x522190), (8, page), (12, 0), (0x100, 1)):
            self.put(self.menu + at, v)

    def drill(self, i, group=0, cursor=0, opening=False):
        """Define Exercise on one of the game's 173 drills (records 0x51D358): its kind, its group of settings, the drill itself.
        opening: the page's own first step 0x2B04F0 too (the words of its buttons, the two meters over the whole team)."""
        kind, choice = self.get(0x51D35C + 32 * i), self.get(0x51D360 + 32 * i)
        words = [self.alloc(64) for _ in range(6)]
        for at in words:
            self.put(at, i | group << 9)
        for va, v in ((0xC8B22C, kind), (0xC8B230, choice), (0xC8B228, 0), (0xC8B250, group), (0xC8B234, words[5]),
                      *((0xC8B238 + 4 * k, words[k]) for k in range(5)), ):
            self.put(va, v)
        self.stand(DRILL)
        if opening:
            self.call(0x2B04F0, ecx=self.menu, budget=2_000_000_000)
        self.put(self.live + 0x59C, self.get(0x4F2760 + 4 * group) if group < 17 else 0)
        self.call(0x27C4D0, ecx=self.menu, budget=60_000_000)
        self.put(self.table + 0xBC, cursor)
        self.draw("options_step", budget=60_000_000)
        return kind

    def take(self):
        return self.alloc(self.reg("EDX"))

    def open(self, page, sheet=0, cursor=0):
        me = [self.team(i) for i in range(32)].index(self.club)
        for va, v in ((0xACECD4, me), (0xCC2388, int(page == PREPARED))):
            self.put(va, v)
        self.call(0x2B9960)                              # the page's own first step: MyNFL, and how many clubs there are to turn to
        self.stand(page)
        for k in range(20):
            self.put(self.live + 0x5AC + 4 * k, 0)       # no button words of a page before
        first = self.get(page + 20)
        f = [self.get(first + 4 * i) for i in (3, 4, 1, 2)]
        self.put(self.live + 0x658, 1)
        self.put(self.live + 0xA80, 0)
        self.call(0x1749D0, ecx=self.table, edx=self.get(first), args=(self.menu, *f), budget=200_000_000)
        for _ in range(sheet):
            self.call(0x174CB0, ecx=self.table, budget=200_000_000)
        self.put(self.table + 0xBC, cursor)

    def look(self, pictures=12):
        """As many pictures as the page needs to have asked for every man."""
        self.put(0xCC23FC, 0)
        for _ in range(pictures):
            self.draw("table_step", budget=60_000_000)
            self.put(0xCC23FC, 1)                        # the old page's own note of the last man, set behind our picture

    def men(self):
        rows = self.get(self.table + 0x40)
        return [self.get(rows + 4 * i) for i in range(self.get(self.table + 0xA4))]


if __name__ == "__main__":
    out, *more = [a for a in sys.argv[1:] if not a.startswith("--")]
    p = Progress(more[0] if more else None)
    p.open(PROGRESS, int(more[1]) if len(more) > 1 else 0)
    p.look()
    print(p.steps, "instructions", p.size, "bytes")
    p.paint(out)
