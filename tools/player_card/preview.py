"""Draw the player card without a console: the built code, the game's own text and data routines, the real roster (menu_look/preview.py).
Not a picture of the running game; the live player is left out. preview.py OUT.png "First Last" [view 0-5] [club] [fake|-] [figure.png]"""
import importlib.util
import os
from pathlib import Path
import struct
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


CORE = Path(os.getenv("MENU_LOOK", HERE.parent / "menu_look"))
if not CORE.exists():
    CORE = Path("/media/user/Storage/2K5-project/b81-menus/wt/tools/menu_look")
card_build = load("card_build", HERE / "build.py")
sys.path.insert(0, str(CORE))
import preview as base  # noqa: E402


def gradient(v, box, rgba, plain=base.gradient):
    """The core's viewer fills a leaning field as a rectangle; cut it to its real shape."""
    from PIL import Image, ImageChops, ImageDraw
    im = plain(v, box, rgba)
    kx, ky = 2 * 1706 / 640, 2 * 960 / 448
    mask = Image.new("L", im.size)
    ImageDraw.Draw(mask).polygon([(v[i][0] * kx - box[0], v[i][1] * ky - box[1]) for i in (0, 1, 3, 2)], fill=255)
    im.putalpha(ImageChops.multiply(im.getchannel("A"), mask))
    return im


base.gradient = gradient


# The roster of a finished disc. The release .body files lack the careers a later build step adds (created history: Garrett, Parsons).
ROSTER = Path(os.getenv("NFL2K5_B82_ROSTER", base.F / "roster6/work/disc/rosterv6_disc.body"))


class Card(base.Page):
    @staticmethod
    def stamp(im, sheet, q, kx, ky, tint, whole):
        """A picture takes the colour of its corners, like in the game."""
        from PIL import Image
        if tint is None and q[0][2] & 0xffffff != 0xffffff:
            c = [q[0][2] >> n & 255 for n in (16, 8, 0)]
            r = sheet.split()
            sheet = Image.merge("RGBA", [*(b.point(lambda k, m=m: k * m // 255) for b, m in zip(r, c)), r[3]])
        base.Page.stamp(im, sheet, q, kx, ky, tint, whole)

    FOOTER, PROGRESS = base.CODE + 0x7F0000, base.CODE + 0x7F0100

    def __init__(self):
        kept = base.build.code
        base.build.code = lambda at, state, *_: card_build.code(at, state, self.FOOTER, self.PROGRESS)[:2]
        try:
            super().__init__(roster=ROSTER)
        finally:
            base.build.code = kept
        self.seen = []
        self.trap(0x43f50, lambda: self.seen.append(("kit", self.text_at(self.reg("ECX")), self.text_at(self.reg("EDX")))) or 1, 16)
        self.trap(0xece80, lambda: 1)
        self.trap(0x91930, lambda: self.seen.append(("again",)))
        self.trap(0x432c0, lambda: 1)
        self.trap(0x42ff0, lambda: int(not self.get(0xa83a10)), 4)          # the small marks are on hand, as in MyNFL; not in a game
        self.trap(0x91900, lambda: self.seen.append(("lights",)))
        self.trap(0x35b700, lambda: None)
        self.trap(0x35b9c0, lambda: self.seen.append(("man", self.f(0xcbfd90 + 0xf0, 16), self.get(0xcbfd80), self.get(0xb652d0), self.get(0xb65274))))
        self.trap(0x950b0, lambda: 0)
        self.trap(0x911e0, lambda: self.seen.append(("free",)))
        for va in (0x35b690, 0x91320, 0x91a40, 0xfd970, 0x432f0, 0x14d390, 0xf26f0, 0xf33c0):
            self.trap(va, lambda: None)
        self.hit = 0
        self.trap(0xf3da0, self.own_step)
        self.trap(0x709b0, lambda: int(bool(self.hit) and self.reg("ECX") == 0))
        self.trap(0x70a30, lambda: self.hit)
        self.trap(0xf31b0, lambda: self.list)
        self.trap(0x6e390, lambda: self.seen.append(("page", self.reg("EDX"))))
        self.put(self.menu + 0x104, struct.unpack("<I", struct.pack("<f", 1 / 30))[0])
        self.list = 0

    def own_step(self):
        """The game's step of a page: at message 6 it uses X up for its line of help (0xF3CB5)."""
        if self.reg("EDX") == 6:
            self.hit &= ~0x400

    def man(self, first, last):
        for i in range(32):
            t = self.team(i)
            for k in range(self.uc.mem_read(t + 0x11c, 1)[0]):
                p = self.get(t + 4 * k)
                if (self.text_at(self.get(p + 0x10)), self.text_at(self.get(p + 0x14))) == (first, last):
                    return t, k, p
        raise KeyError(first + " " + last)

    def honours(self, p, who):
        """The preview's roster has no award history; add his from the file the build uses, the way nfl2k5_honors_history does."""
        import json
        fields = dict(mvp=96, opoy=97, dpoy=98, oroy=99, droy=100, super_bowl=101, super_bowl_mvp=102, pro_bowl=103, all_pro=104, rushing_title=105)
        rows = json.loads((HERE.parents[1] / "data/nfl2k5_honors_2026.json").read_text())["players"]
        mine = [h for q in rows if (q["first"], q["last"]) == who for h in q["honors"]]
        if not mine:
            return
        years, old = self.get(p + 0x24) >> 8 & 31, []
        at = self.get(p + 0x2c)
        while at and not (old and old[-1] >> 31):
            old.append(self.get(at + 4 * len(old)))
        new = [fields[h["honor"]] << 16 | years - 2026 + h["season"] << 23 | 1 for h in mine]
        if not old:
            new[-1] |= 1 << 31
        at = self.alloc(4 * len(new + old))
        self.uc.mem_write(at, struct.pack(f"<{len(new + old)}I", *new, *old))
        self.put(p + 0x2c, at)

    def open(self, first, last, made_up=False, honours=True):
        t, k, p = self.man(first, last)
        if honours:
            self.honours(p, (first, last))
        if made_up:
            self.made_up_season(t, p)
        n = self.uc.mem_read(t + 0x11c, 1)[0]
        self.list = self.alloc(0x100)
        for off, v in ((0x40, t), (0xa4, n), (0xbc, k)):
            self.put(self.list + off, v)
        self.put(0xc90248, p)
        self.call(self.labels["card_open"], ecx=self.menu, budget=60_000_000)
        return t, p

    def portrait(self):
        """The headshot at the size the disc has: 128 x 128. The viewer's own file is far sharper than the game."""
        from PIL import Image
        key = super().portrait()
        if key and "/hs/" in str(self.pictures[key]):
            path = Path(tempfile.gettempdir()) / f"player_card_128_{self.pictures[key].stem}.png"
            pic = Image.open(self.pictures[key]).convert("RGBA")
            n = min(pic.size)
            pic = pic.crop(((pic.width - n) // 2, pic.height - n, (pic.width + n) // 2, pic.height)).resize((128, 128), Image.LANCZOS)
            mine = path.with_suffix(f".{os.getpid()}.png")           # two previews at once: never half a picture
            pic.resize((1024, 1024), Image.BILINEAR).save(mine)
            os.replace(mine, path)
            self.pictures[key] = path
        return key

    def game(self, first, last, tackles, half_sacks=0, ours=()):
        """A game is running and he has made this many tackles in it: his club's copy at the home side, with a statistics record."""
        t, k, p = self.man(first, last)
        live, stats, plays, code = 0xb30c4c + 84 * k, self.alloc(0x200), self.alloc(0x80), self.alloc(16)
        self.uc.mem_write(live, bytes(self.uc.mem_read(p, 84)))
        self.uc.mem_write(live + 0x34, b"\1")
        self.put(live + 0x30, stats)
        self.put(stats, 1)
        for at, n in ((0x24, half_sacks), (0x2c, tackles)):
            self.uc.mem_write(stats + at, struct.pack("<fI", 1, plays + at))
            self.uc.mem_write(plays + at + 4, bytes([n]))
        self.uc.mem_write(code, b"\xb8" + struct.pack("<I", stats) + b"\xc3")
        self.put(0xb72a60, code), self.put(0xe5fe68, t), self.put(0xa83a10, 1), self.put(0xa83a14, 1)
        counts = self.alloc(5 * 136)                      # nfl2k5_pass_rush_stats: pressures, QB hits, three of the linemen
        self.uc.mem_write(counts + 5 * (self.call(0xbbaa0, ecx=live) & 255), bytes(ours).ljust(5, b"\0"))
        self.put(self.labels["card_links"] + 8, counts)
        return live

    def game_over(self):
        for a in (0xb72a60, 0xe5fe68, 0xa83a10, 0xa83a14, self.labels["card_links"] + 8):
            self.put(a, 0)

    def made_up_season(self, t, p):
        """INVENTED numbers, only to look at the SEASON and PROGRESS views: nothing of this is real."""
        years, slot = self.get(p + 0x24) >> 8 & 31, self.get(p + 0x36) & 0
        at, old = self.get(p + 0x2c), []
        while at and not (old and old[-1] >> 31):
            old.append(self.get(at + 4 * len(old)))
        new = [f << 16 | years << 23 | v for f, v in ((0, 9), (6, 311), (7, 209), (8, 2388), (9, 17), (10, 5), (1, 33), (2, 164), (3, 1))]
        at = self.alloc(4 * len(new + old))
        self.uc.mem_write(at, struct.pack(f"<{len(new + old)}I", *new, *old))
        self.put(p + 0x2c, at)
        root = self.get(0xb72918)
        link = (p - self.get(root + 4)) // 0x54
        blk = bytearray(16 + 512 * 24)
        struct.pack_into("<HB", blk, 0, 2026, 9)
        for g in range(9):
            e = 16 + 512 * g
            away = g & 1
            blk[e:e + 9] = bytes([g, 0, (g * 5 + 3) % 32 if away else 13, 13 if away else (g * 5 + 3) % 32, 17 + g, 24 + 2 * (g % 3), away, 1, 1])
            struct.pack_into("<HBB6h", blk, e + 144, link, 0, 1, 19 + g, 31 + g, 210 + 17 * g, g % 4, g % 2, 0)
        body = bytearray(0x200) + blk
        body[:8] = b"2K5XTND1"
        struct.pack_into("<HHI", body, 8, 1, 64, len(body))
        struct.pack_into("<HBBII", body, 0x40 + 16 * 5, 6, 1, 1, 0x200, len(blk))
        a = self.alloc(len(body))
        self.uc.mem_write(a, bytes(body))
        self.put(self.FOOTER, a)
        rec = bytearray(34287)
        struct.pack_into("<4sBBHBBBB", rec, 0, b"PPG3", 1, 3, 0, 13, 8, 9, 9)     # the season and the last week count from 0
        now = bytes(self.uc.mem_read(p + 0x36, 28))
        start = bytearray(now)
        for i, d in ((0, 1), (6, -1), (12, -3), (13, -2), (24, -2), (25, 2), (26, -1)):
            start[i] = max(0, start[i] + d)
        rec[32:32 + 34] = bytes(self.uc.mem_read(p + 4, 2)) + bytes([self.uc.mem_read(p + 0x35, 1)[0], self.get(p + 0x20) >> 3 & 127, 3, 88]) + start
        for w in range(9):
            rec[32 + 34 + 29 * w:32 + 34 + 29 * w + 29] = bytes(start if w < 4 else now) + bytes([40 if w == 5 else 90])    # after the sixth game he was hurt: the module writes the lowered overall
        self.uc.mem_write(self.PROGRESS, bytes(rec))
        self.put(0xe576a0, 2)
        self.put(0xe576cc, t)

    def event(self, n):
        try:
            return self.call(self.labels["card_handler"], ecx=self.menu, edx=n, budget=60_000_000)
        except self.u.UcError as e:
            at = self.reg("EIP")
            near = max((v, k) for k, v in self.labels.items() if v <= at)
            regs = {r: hex(self.reg(r)) for r in ("EAX", "ECX", "EDX", "ESI", "EDI", "EBP", "ESP")}
            raise RuntimeError(f"{e} at {at:#x} ({near[1]}+{at - near[0]:#x}) {regs}") from None

    def picture(self):
        name = self.text_at(self.get(self.reg("ESP") + 4))
        if self.get(0xa83a10):                            # a game has only both clubs' own files open
            side = {"HOME": 0xe5fe68, "AWAY": 0xe5fe6c}.get(self.text_at(self.reg("ECX")))
            club = side and self.get(side)
            if name != "logo" or not club:
                return 0
            self.put(self.reg("ESP") + 4, self.string("logo_s" + self.text_at(self.get(club + 0x10c)) + "_0"))
        elif not name.startswith("logo_s") and name.startswith("logo_"):
            at = self.string("logo_s" + name[5:])
            self.put(self.reg("ESP") + 4, at)
        return super().picture()

    def press(self, buttons):
        self.hit = buttons
        self.event(6)
        self.hit = 0

    def view(self, n):
        self.put(self.labels["card_state"] + 8, n)

    def stand_in(self, path, figure):
        """Puts a picture of the game's model where the live player will stand (his place in card.c). NOT the running game."""
        from PIL import Image, ImageDraw
        page = Image.open(path).convert("RGB")
        k, foot = page.width / 1706, struct.unpack("<f", self.uc.mem_read(self.labels["card_state"] + 40, 4))[0]
        man = Image.open(figure).convert("RGBA")
        man = man.crop(man.getbbox())
        high = foot - 26 - 30
        man = man.resize((round(man.width * high / man.height * k), round(high * k)), Image.LANCZOS)
        layer = Image.new("RGBA", page.size)
        layer.paste(man, (round(1338 * k - man.width / 2), round((foot - 26) * k) - man.height))
        field = Image.new("L", page.size)
        ImageDraw.Draw(field).polygon([(x * k, y * k) for x, y in ((990, 0), (1706, 0), (1706, foot), (990, foot))], 255)
        page.paste(layer, (0, 0), Image.composite(layer.getchannel("A"), Image.new("L", page.size), field))
        page.save(path)

    def picture_of(self, path):
        self.log.clear()
        self.uc.mem_write(self.labels["card_state"] + 44, struct.pack("<f", 1))      # he has arrived
        steps = [0]
        h = self.uc.hook_add(self.u.UC_HOOK_BLOCK, lambda u, a, size, d: steps.__setitem__(0, steps[0] + size // 3))
        self.event(7), self.event(8)
        self.uc.hook_del(h)
        self.steps = steps[0]
        self.paint(path)


if __name__ == "__main__":
    out, who = sys.argv[1], sys.argv[2].split(" ", 1)
    c = Card()
    c.season(sys.argv[4] if len(sys.argv) > 4 else "MIN", 8)
    c.put(0xe576b8, 0)
    c.open(*who, made_up="fake" in sys.argv[5:])
    c.view(int(sys.argv[3]) if len(sys.argv) > 3 else 0)
    for _ in range(3):
        c.event(6)
    c.picture_of(out)
    c.picture_of(out)                              # the bar knows of more rows from the picture before
    if len(sys.argv) > 6:
        c.stand_in(out, sys.argv[6])
    print("instructions", c.steps, "code", c.size, c.seen[:4], c.seen[-1][0])
