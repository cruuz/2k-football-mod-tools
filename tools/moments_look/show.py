"""Draw the NFL MOMENTS pages without a console: the compiled code with the game's own text routines. Stands in: the file of the
moments, the marks for won moments, photos and logos (files). Not a picture of the running game."""
import json, os, struct, sys, datetime
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT / "tools"), str(HERE.parent / "menu_look")]
import make                                                # before preview: its folder has a make.py too
import preview as P
WORK = Path(os.getenv("MOMENTS_WORK", ROOT.parent))

class Moments(P.Page):
    def __init__(self):
        real = P.build.code
        P.build.code = lambda base, state, *_: make.code(base, state)
        super().__init__()
        P.build.code = real
        self.rows = json.loads((WORK / "work/moments.json").read_text())
        self.recs = []
        for m in self.rows:
            a = self.alloc(0x6c); t = m["text"]
            for o, s in ((0, t["title"]), (4, t["description"]), (8, t["objective"]), (12, t["date"]), (0x14, make.NAMES[m["away"]](m)), (0x18, make.NAMES[m["home"]](m))): self.put(a + o, self.string(s))
            side = lambda k: int(m[k] == "home")
            mins, sec = map(int, m["clock"].split(":")); sp = m["spot"].split()
            yard = 0 if sp[0] == "MID" else (50 - int(sp[1])) * (1 if sp[0] == m["away"] else -1)
            for o, v in ((0x24, side("user")), (0x28, side("ball")), (0x2c, m["score"][0]), (0x30, m["final"][0]), (0x34, m["score"][1]), (0x38, m["final"][1]), (0x3c, m["quarter"] - 1), (0x48, m["down"]), (0x50, m["to"][0]), (0x54, m["to"][1])): self.put(a + o, v)
            for o, v in ((0x40, yard), (0x44, m["dist"] * (1 if side("ball") else -1)), (0x4c, mins * 60 + sec)): self.uc.mem_write(a + o, struct.pack("<f", v))
            self.recs.append(a)
        self.table = self.alloc(0x108); self.put(self.table + 0xa4, len(self.rows))
        self.put(P.STATE + make.ARCHIVES, 1)                         # the archives are open
        self.won = set(); self.put(0xe5ff84, 3)
        self.trap(0x2cfd40, lambda: self.recs[self.reg("ECX")])
        self.trap(0x20c340, lambda: len(self.rows))
        self.trap(0xf31b0, lambda: self.table)
        self.trap(0x20c390, lambda: int(make.ORDER[self.reg("ECX")] in self.won))
        self.uc.hook_add(self.u.UC_HOOK_CODE, lambda *_: self.reg("EAX", int(make.ORDER[self.reg("ECX")] in self.won)), begin=0x20c390, end=0x20c390)
    # The game tests depth: what is drawn later and farther away stays behind what is there. This drawing does not, so it
    # refuses such a page (the photo once covered its fades and the list in the running game, and here nobody saw it).
    def vertex(self):
        super().vertex()
        self.log[-1][3:] = [self.matrix[14] if self.matrix else self.f(self.reg("ECX"), 3)[2]]
    def corner(self):
        super().corner()
        self.log[-1][3:] = [self.f(self.reg("ESP") + 4, 3)[2]]
    def draw(self, *a, **k):
        r, seen = super().draw(*a, **k), []
        for item in self.log:
            if item[0] not in ("shape", "glyphs") or len(item) < 4: continue
            xs, ys = [p[0] for p in item[2]], [p[1] for p in item[2]]
            box = min(xs), min(ys), max(xs), max(ys)
            for b, z, name in seen:
                if item[3] > z + .01 and min(b[2], box[2]) - max(b[0], box[0]) > 1 and min(b[3], box[3]) - max(b[1], box[1]) > 1:
                    raise SystemExit(f"hidden in the game: depth {item[3]} over {z}, {name}, {[round(v) for v in box]}")
            seen.append((box, item.pop(), item[0] if item[0] == "glyphs" else item[1]))
        return r
    def picture(self):
        name = self.text_at(self.get(self.reg("ESP") + 4)); self.asked.append(name); kind, n = name.split("_")
        path = WORK / (f"photos/cards/{n}.png" if kind == "photo" else f"logos/cards/{n}.png")
        if not path.exists(): return 0
        key = 0x7000000 + (int(n) + (500 if kind == "photo" else 0)) * 64; self.pictures[key] = path
        return key
    @staticmethod
    def stamp(im, sheet, q, kx, ky, tint, whole):
        """The photo has a slanted edge: paint it through its own outline."""
        if len({round(p[0]) for p in q}) < 3 or sheet.width != 1024:
            return P.Page.stamp(im, sheet, q, kx, ky, tint, whole)
        from PIL import Image, ImageDraw
        w, h = round(1030 / 1706 * im.width), round(1030 * 9 / 16 / 960 * im.height)
        over, mask = Image.new("RGBA", im.size), Image.new("L", im.size)
        over.paste(sheet.resize((w, h), Image.LANCZOS), (im.width - w, 0))
        ImageDraw.Draw(mask).polygon([(p[0] * kx, p[1] * ky) for p in q], fill=255)
        im.paste(over, (0, 0), mask)
    def at(self, row): self.put(self.table + 0xbc, make.ORDER.index(row - 1)); self.put(0xbf1858, row - 1)

if __name__ == "__main__":
    page, row, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    m = Moments(); m.prompts(s7="to select" if page == "moments_list" else "to play", s10="for Game Modes"); m.won = {0, 8, 10}; m.at(row)
    if len(sys.argv) > 4:                                  # away home: the page after the moment
        m.put(P.STATE + make.ARCHIVES + 80, 1); m.put(P.STATE + make.ARCHIVES + 84, int(sys.argv[4])); m.put(P.STATE + make.ARCHIVES + 88, int(sys.argv[5])); m.prompts(s7="to continue")
    m.draw(page); print("instructions", m.steps, "bytes", m.size, "asked", len(m.asked)); m.paint(out)
