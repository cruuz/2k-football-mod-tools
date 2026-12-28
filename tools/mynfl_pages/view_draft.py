"""The draft phone without a console: our code and the game's own draft logic on the real roster, drawn to a picture.

Not a picture of the running game. See ../menu_look/preview.py for what stands in for the console. The league is a real save
(saved.py), its next class with it: the 450 men the game made. Made up: that the draft is on, the clock, the order, who is scouted.
"""
import importlib.util
import json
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
OLD_DRAW = 0x41F0000


class Draft(menus.Page):
    folder = tempfile.TemporaryDirectory(prefix="view_draft_")      # face files cut from the bank, gone at the end
    temp = folder.name
    def __init__(self, club=None, save=saved.SAVE, **k):
        super().__init__(sources=("core",), roster=saved.body(menus.ROSTER, save), **k)
        body, self.labels = build.code(build.VIEW_CODE, build.VIEW_STATE, OLD_DRAW)
        assert len(body) < OLD_DRAW - build.VIEW_CODE
        self.size = len(body)
        self.uc.mem_write(build.VIEW_CODE, body)
        self.uc.hook_add(self.u.UC_HOOK_CODE, self.own_label, begin=self.labels["write_label"], end=self.labels["write_label"])
        self.trap(OLD_DRAW, lambda: self.log.append(("old", 0)))
        self.trap(0x174C70, lambda: None)
        mine = saved.league(self, menus, save, club)
        self.put(0xE576A4, 5)
        self.put(0xC94488, self.menu)
        self.abbr = [t.abbreviation for t in self.doc.teams[:32]]
        self.me = [self.team(i) for i in range(32)].index(mine)
        self.home = self.abbr[self.me]
        bank = json.loads((HERE.parents[1] / "data/nfl2k5_rookie_faces/bank.json").read_text())
        self.rookies = {f["id"]: f for f in bank["faces"] if f.get("atlas") and f["look"] != "ugly"}
        table = self.get(0xB72918)
        self.class_of = [p for p in (self.get(table + 4) + 0x54 * i for i in range(self.get(table))) if self.uc.mem_read(p + 8, 1)[0] & 0x10]
        order = [i for i in range(32) if i != self.me]
        order.insert(13, self.me)
        for r in range(7):
            self.uc.mem_write(0xE3C0B4 + 32 * r, bytes(order))
        print("class", len(self.class_of), "of", self.home)

    def users(self, *clubs):
        """The persons' clubs, in the game's own table (0xC4D50)."""
        for i, a in enumerate(self.abbr):
            self.put(0xE5775C + 4 * i, int(a in clubs))

    def at(self, round_, pick, clock=161.0, cursor=0, view=4):
        for va, v in {0xE3C0A8: round_ - 1, 0xE3C0A4: pick - 1, 0xC90A50: view, 0xC94040 + 0xBC: cursor}.items():
            self.put(va, v)
        self.uc.mem_write(0xE3C0AC, struct.pack("<f", clock))

    def scout(self, man, level=3):
        at = self.call(0x31CE40, ecx=man)
        if not at:
            club = self.call(0x13EC70)
            row = 0xE3CC40 + (club * 0x24) * 8
            while self.get(row):
                row += 8
            self.uc.mem_write(row, struct.pack("<IHH", man, level, 1))

    def portrait(self):
        man = self.reg("EDX")
        face = self.rookies.get(struct.unpack("<H", self.uc.mem_read(man + 6, 2))[0])
        if not face:
            return super().portrait()
        from PIL import Image
        data = HERE.parents[1] / "data/nfl2k5_rookie_faces"
        path = Path(self.temp) / f"{face['id']}.png"
        if not path.exists():
            c, r = face["cell"]
            q = Image.open(data / face["atlas"]).crop((c * 128, r * 128, c * 128 + 128, r * 128 + 128))
            row = Image.open(data / face["atlas"].replace(".png", "_pal.png")).convert("RGBA").crop((0, r * 16 + c, 256, r * 16 + c + 1)).tobytes()
            Image.frombytes("RGBA", q.size, b"".join(row[4 * v:4 * v + 4] for v in q.tobytes())).save(path)
        key = 0x7100000 + (man & 0xffffff)
        self.pictures[key] = path
        return key

    def show(self, path, frames=14):
        for _ in range(frames):
            self.draw("phone_draw", 60_000_000)
        print(path.name, "instructions", self.steps, "code bytes", self.size)
        self.paint(path)


    def room(self):
        """The room's lists as the game builds them (0x326AD0): five menus with a table each, the prospects' one with our sheets."""
        from mod_editor.core import nfl2k5_mynfl_pages as pages
        for va, value in pages._draft_list(Path(menus.XBE).read_bytes(), build.VIEW_CODE).items():
            self.put(va, value)
        self.put(0x5603EC, self.labels["roster_page"])
        for i in range(8):
            self.put(0x55E088 + 0xB8 * i + 0x30, self.labels["picks_count"])
            self.put(0x55E088 + 0xB8 * i + 0x48, self.labels["picks_man"])
        self.trap(0x48700, lambda: self.alloc(self.reg("EDX")))
        self.trap(0x48870, lambda: None)
        self.trap(0x14D390, lambda: None)
        self.trap(0x2498A0, lambda: 0)
        self.trap(0x6E2D0, lambda: self.get(self.reg("ECX") + 0x10C))
        self.trap(0x709B0, lambda: 0)
        self.trap(0x14D310, lambda: None)
        self.put(0xE3C0A0, self.team(self.me))
        self.uc.mem_write(self.labels["roster"], bytes(512))
        self.put(self.labels["roster"] + 8, 5)
        for view in (0, 2, 3):
            menu, live, page = 0xC90A64 + 0x110 * view, 0xC90FB4 + 0xA8C * view, self.get(0xAE36E8 + 0x14 * view)
            self.uc.mem_write(live, bytes(0xA8C))
            for va, v in ((menu, page), (menu + 0x100, 0), (menu + 0x10C, live), (live + 0x654, view), (live + 0x658, 1)):
                self.put(va, v)
            self.put(0xCC0D44, 17)
            self.put(0xCC0D40, 0x17C)                # as the game does (0x35FCA5): 380 of them
            self.call(0x35F400 if view == 3 else 0x35F140, budget=400_000_000)
            first = self.get(page + 20)
            f = [self.get(first + 4 * i) for i in (3, 4, 1, 2)]
            self.call(0x1749D0, ecx=live + 0x65C, edx=self.get(first), args=(menu, *f), budget=400_000_000)
            print("list", view, self.get(live + 0x700), "rows")

    def summary(self, round_=None):
        """The list's second page, the draft so far, as white or black opens it (0x560168); round_ None = all rounds."""
        menu, live, page = 0xC90A64, 0xC90FB4, 0x560168
        self.uc.mem_write(live, bytes(0xA8C))
        for va, v in ((menu, page), (menu + 0x100, 0), (menu + 0x10C, live), (live + 0x658, 1)):
            self.put(va, v)
        first = self.get(page + 20)
        f = [self.get(first + 4 * i) for i in (3, 4, 1, 2)]
        self.call(0x1749D0, ecx=live + 0x65C, edx=self.get(first), args=(menu, *f), budget=400_000_000)
        self.position(0, 7 if round_ is None else round_ - 1)
        return self.get(live + 0x700)

    def position(self, view, code):
        t = 0xC90FB4 + 0xA8C * view + 0x65C
        while self.get(self.get(self.get(t + 0x5C)) + 32) != code:
            self.call(0x174CB0, ecx=t, budget=400_000_000)

    def picked(self, round_, pick, man, club=None):
        """The game's own note of a pick, as the newest of its list."""
        n = self.get(0xE3F06C)
        at = 0xE3F070 + 12 * n
        self.put(at, 4 | (round_ - 1) << 5 | (pick - 1) << 21)
        self.put(at + 4, man)
        self.put(at + 8, self.team(self.me if club is None else club))
        self.put(0xE3F06C, n + 1)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    m = Draft()
    if "moment" in sys.argv[2:]:
        m.at(1, 13, view=0)
        m.picked(1, 12, m.class_of[5], 0)
        m.draw("phone_draw", 60_000_000)
        m.picked(1, 14, m.class_of[7])
        m.show(out / "p_moment.png", 20)
        sys.exit()
    if "last" in sys.argv[2:]:                       # no pick of ours to come: none made at all, then our class
        m.put(0xE3C0A0, m.team(m.me))
        m.at(7, 20)
        m.show(out / "p_last_none.png")
        m.picked(7, 14, m.class_of[200])             # last year's
        for r in range(7):
            m.picked(r + 1, 14, m.class_of[9 * r])
            m.picked(r + 1, 16, m.class_of[9 * r + 1], 3)
        m.at(7, 21)
        m.show(out / "p_last.png")
        for k in range(3):
            m.picked(7, 22 + k, m.class_of[70 + 9 * k])
        m.picked(7, 25, m.class_of[99], 3)
        m.at(7, 26)
        m.show(out / "p_last_ten.png")
        for k in range(5):
            m.picked(7, 26 + k, m.class_of[100 + 9 * k])
        m.picked(7, 31, m.class_of[98], 3)
        m.at(7, 32)
        m.show(out / "p_last_many.png")
        sys.exit()
    if "summary" in sys.argv[2:]:
        m.put(0xE3C0A0, m.team(m.me))
        m.room()
        for k in range(45):
            m.picked(k // 32 + 1, k % 32 + 1, m.class_of[100 + k], m.uc.mem_read(0xE3C0B4 + k % 32, 1)[0])
        m.at(2, 14, view=0)
        m.draw("phone_draw", 200_000_000)
        for round_, cursor, name in ((None, 0, "s_all"), (None, 44, "s_all_end"), (2, 3, "s_second"), (3, 0, "s_none")):
            print(name, m.summary(round_), "rows")
            m.put(0xC90FB4 + 0x65C + 0xBC, cursor)
            m.show(out / f"{name}.png", 3)
        sys.exit()
    if "room" in sys.argv[2:]:
        m.put(0xE3C0A0, m.team(m.me))
        for i, man in enumerate(m.class_of[:40:3]):
            m.scout(man, i % 4)
        m.put(m.get(0xB72918) + 0x18, 32)
        for k in range(13):
            m.picked(1, k + 1, m.class_of[100 + k], m.uc.mem_read(0xE3C0B4 + k, 1)[0])
        m.at(1, 14, view=0)
        m.room()
        m.draw("phone_draw", 200_000_000)
        for view, name in ((0, "r_list"), (1, "r_board"), (2, "r_needs"), (3, "r_scouted")):
            m.at(1, 14, view=view)
            if view == 3:
                m.put(0xC90FB4 + 0xA8C * 3 + 0x65C + 0xBC, 3)
            m.show(out / f"{name}.png", 3)
            if view == 3:
                m.put(0xC90FB4 + 0xA8C * 3 + 0x65C + 0xBC, 2)
                m.show(out / "r_scouted_2.png", 3)
        sys.exit()
    m.at(1, 14)
    m.draw("phone_draw", 60_000_000)
    first = m.get(m.labels["phone"] + 36)
    m.scout(first)
    m.show(out / "p_own_pick.png")
    m.at(1, 11, 31)
    m.show(out / "p_waiting.png")
    m.users(m.home, "CHI")
    m.at(1, 2, 44, cursor=1)
    m.show(out / "p_two_persons.png")
    m.users(m.home)
    for man in m.class_of[3:]:
        m.uc.mem_write(man + 8, bytes([m.uc.mem_read(man + 8, 1)[0] & ~0x10]))
    for man, first, last in zip(m.class_of, ("CHRISTOPHER", "JEREMIAH", "BARTHOLOMEW"), ("FEATHERSTONHAUGH", "OWUSU-KORAMOAH", "MONTGOMERY")):
        m.put(man + 0x10, m.string(first.title()))
        m.put(man + 0x14, m.string(last.title()))
    m.at(7, 14, 20, cursor=2)
    m.show(out / "p_late.png")
    for man in m.class_of:
        m.uc.mem_write(man + 8, bytes([m.uc.mem_read(man + 8, 1)[0] & ~0x10]))
    m.at(7, 13, 5)
    m.show(out / "p_nobody.png")
