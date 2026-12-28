"""The off-season list without a console: the installed page over the game's own list, statuses and a real save. See saved.py."""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent), str(HERE.parent / "menu_look"), str(HERE)]
import preview as menus          # noqa: E402
import saved                     # noqa: E402

SOURCES = ("core", "schedule", "../mynfl_pages/offseason", "pages", "shown", "player_box", "ring", "eleven", "play_panel", "../playcall_look/diagram", "sample_ticker")
PHASE, ROW, SIMULATING = 0xE576A4, 0xC177F0 + 0xBC, 0xC177E8
OPTIONS = {2: 0xE60138, 3: 0xE6013C, 5: 0xE60130, 6: 0xE60134}   # MyNFL options: the front office does this step


class OffSeason(menus.Page):
    def __init__(self, club=None, save=saved.SAVE):
        super().__init__(sources=SOURCES, roster=saved.body(menus.ROSTER, save))
        self.club = saved.league(self, menus, save, club)
        for va, v in {0xE576CC: 0, 0xE3C0A0: self.club, 0xC177EC: 2, 0xC178F8: 1, 0xC177F0 + 0xA4: 6, 0xC177F0 + 0xA0: 4, SIMULATING: 0,
                      0xE576B0: 0, 0xE576B4: 0, 0xE576B8: self.get(0xE576B8) + 1, self.live + 0x5AC + 4 * 13: 0xE8AD5C, self.live + 0x5AC + 4 * 11: 0xE8ADD8,
                      0xC95E04: 0xAE3750, 0xC95DEC: self.entry()}.items():
            self.put(va, v)
        self.boxes()

    def entry(self):
        return next(i for i in range(64) if self.get(0xAE3750 + 16 * i + 12) == 0x24C480)

    def boxes(self, mine=(), office=()):
        for step in range(1, 7):
            self.put(0xE5A240 + 4 * step, step in mine)
        for step, va in OPTIONS.items():
            self.put(va, step in office)

    def step(self, phase, row=None, frames=3):
        self.put(PHASE, phase)
        self.put(ROW, phase - 1 if row is None else row)
        for _ in range(frames):
            r = self.draw("desk")
        return r

    def words(self):
        return [w[1] for w in self.log if w[0] == "word"]


if __name__ == "__main__":
    out, m = Path(sys.argv[1]), OffSeason()
    for name, phase, row, mine, office, more in (
            ("first", 1, 0, (1,), (), {}), ("signing", 3, 2, (3, 5), (2, 6), {0xE3C274: 7}), ("draft", 5, 4, (5,), (6,), {0xE3C0A8: 3}),
            ("ahead", 2, 4, (2, 4), (), {}), ("last", 6, 5, (6,), (), {}), ("behind", 6, 1, (6,), (), {})):
        m.boxes(mine, office)
        for va, v in more.items():
            m.put(va, v)
        r = m.step(phase, row)
        print(name, "drawn", r, "instructions", m.steps, "code", m.size, m.words())
        m.paint(out / f"off_{name}.png")
