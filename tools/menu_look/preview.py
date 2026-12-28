"""Draw a menu page without a console: the installed code, the game's own text and data routines, the real roster.

Not a picture of the running game. What stands in for the console: the drawing calls are recorded and painted here,
pictures (logos) come from files, the season is written into the game's own tables from a schedule list.
"""
import csv
import datetime
import os
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(Path(__file__).resolve().parent)]
from PIL import Image, ImageDraw
import build
from tools.b77.tr1_probe import Ratings

F = Path(os.getenv("MENU_FEEDBACK", "/media/user/Storage/2K5-project/beta81-feedback-1222"))
FONTS = Path(os.getenv("LOADING_FONT_ENTRY", "/media/user/Storage/2K5-project/b81-playcall/out/fonts"))
ROSTER = F / "roster6/release/b81_v6_128.body"
XBE = F / "roster6/work/disc/rosterv6_disc.xbe"
GAMES = F / "roster6/sources/games.csv"
SHIELD = F / "referees/refs/nfl_shield_master_2048.png"
CODE, STATE, HEAP = 0x4000000, 0x4030000, 0x4040000      # code: more than the 0x20000 of the disc, a viewer joins other areas
ALIAS = {"LA": "LAR", "JAC": "JAX", "WSH": "WAS"}


def fonts():
    from nfl_main_menu_font import FONT_NAMES, parse_font
    from nfl_scene_probe import ResourceRecord
    from nfl_txtr import decode_chunk, parse_chunks
    import hashlib
    data = FONTS.read_bytes()
    chunks = parse_chunks(data, allow_trailing=True)
    for slot in (0, 1, 4, 7):
        c = chunks[slot]
        d = decode_chunk(data, c)[0]
        record = ResourceRecord(3, "entry3", len(data), slot, c.offset, c.kind, c.stored_size, c.system_bytes,
                                c.video_bytes, c.compression_magic, c.overlap_scratch_bytes)
        yield parse_font(slot, FONT_NAMES[slot], record, d, hashlib.sha256(d).hexdigest())


class Page(Ratings):
    def __init__(self, xbe=XBE, roster=ROSTER, sources=("core", "schedule", "pages", "shown", "player_box", "ring", "eleven", "play_panel", "../playcall_look/diagram", "sample_ticker")):
        super().__init__(Path(xbe).read_bytes(), Path(roster).read_bytes())
        u = self.u
        self.uc.mem_protect(0x10000, 0x1500000, u.UC_PROT_ALL)
        self.uc.mem_map(CODE, 0x800000)
        self.cursor = HEAP
        self.fonts, self.log, self.pictures, self.asked = {}, [], {}, []
        for f in fonts():
            at = self.alloc(len(f.decoded))
            self.uc.mem_write(at, f.decoded)
            obj = at + f.object_offset
            self.put(obj + 8, at + f.range_offset)
            for row in f.ranges:
                self.put(at + row["record_offset"] + 4, at + row["glyph_records_offset"])
            self.put(0xa90ecc + 4 * f.slot, obj)
            self.fonts[obj] = f
        from mod_editor.core import nfl2k5_team_ratings as tr
        body, self.labels = build.code(CODE, STATE, sources, tr.entrypoints(Path(xbe).read_bytes()))
        assert len(body) < STATE - CODE
        self.size = len(body)
        self.uc.mem_write(CODE, body)
        self.menu, self.live = self.alloc(0x120), self.alloc(0xb00)
        self.put(self.menu + 0x10c, self.live)
        template = bytes(self.uc.mem_read(0x4e60c0, 128))
        self.trap(0x306a0, lambda: self.uc.mem_write(self.reg("ECX"), template))
        self.trap(0x2d2a0, self.begin, 12)
        self.trap(0x2ca70, self.vertex)
        self.trap(0x2cbe0, lambda: setattr(self, "ink", self.reg("ECX")))
        self.trap(0x2cb90, self.uv, 8)
        self.trap(0x2cb50, self.corner, 12)
        self.trap(0x2ca00, lambda: None)
        self.trap(0x2ac80, lambda: self.log.append(("camera", self.get(self.reg("ECX") + 0x24c))))
        self.trap(0x69180, lambda: 0xa6afc0)
        self.trap(0x449e0, self.picture, 4)
        self.trap(0x42ff0, lambda: 1, 4)
        self.trap(0xe7170, self.portrait)
        self.uc.hook_add(u.UC_HOOK_CODE, self.label, begin=0xf1c77, end=0xf1c77)
        self.uc.hook_add(u.UC_HOOK_CODE, self.own_label, begin=self.labels["write_label"], end=self.labels["write_label"])
        self.ink, self.st = 0xffffffff, (0, 0)

    def alloc(self, n):
        at = (self.cursor + 127) & -128
        self.cursor = at + n
        return at

    def string(self, s):
        at = self.alloc(2 * len(s) + 2)
        self.uc.mem_write(at, (s + "\0").encode("utf-16le"))
        return at

    def text_at(self, at):
        out = bytearray()
        while (c := bytes(self.uc.mem_read(at + len(out), 2))) != b"\0\0":
            out += c
        return out.decode("utf-16le")

    def trap(self, va, action, pop=0):
        self.uc.mem_write(va, b"\xc2" + struct.pack("<H", pop) + b"\x90")

        def hit(*_):
            r = action()
            if r is not None:
                self.reg("EAX", r)
        self.uc.hook_add(self.u.UC_HOOK_CODE, hit, begin=va, end=va)

    def f(self, at, n=1):
        return struct.unpack(f"<{n}f", self.uc.mem_read(at, 4 * n))

    def begin(self):
        sp = self.reg("ESP")
        mat, matrix = self.get(sp + 8), self.get(sp + 12)
        self.matrix = self.f(matrix, 16) if matrix else None
        icons = matrix and mat == 0xa90840
        self.font = self.fonts.get(mat - 0x40) if not matrix else None      # a whole text of ours in one call (core.c, write_label)
        self.log.append(Call(["glyphs" if matrix or self.font else "shape", "icons" if icons else self.word[1] if matrix else self.font or self.pictures.get(self.get(mat + 48)), []]))
        self.log[-1].kind = self.get(sp + 4)

    def vertex(self):
        x, y, z = self.f(self.reg("ECX"), 3)
        if self.matrix:
            m = self.matrix
            x, y = x * m[0] + y * m[4] + m[12], x * m[1] + y * m[5] + m[13]
        c = self.word[2] if self.matrix else self.ink
        self.log[-1][2].append((x, y, c, self.f(0xb0b2a0, 2) if 0 else self.st))

    def uv(self):
        self.st = self.f(self.reg("ESP") + 4, 2)

    def corner(self):
        self.log[-1][2].append((*self.f(self.reg("ESP") + 4, 2), self.ink, self.st))

    def own_label(self, *_):
        s = self.text_at(self.get(self.reg("ESP") + 8))
        if not self.get(self.get(self.reg("ESP") + 12) + 24):              # Style.keep_case
            s = "".join(c.upper() if "a" <= c <= "z" else c for c in s)
        self.log.append(("word", s))

    def label(self, *_):
        c = self.reg("ECX")
        if self.log and self.log[-1] == ("word", self.text_at(self.reg("EDX"))):
            self.log.pop()                 # write_label has passed this one on to the game
        self.word = (self.text_at(self.reg("EDX")), self.fonts[self.get(c)], self.get(c + 32))
        self.log.append(("word", self.word[0]))

    def portrait(self):
        import json
        if not hasattr(self, "faces"):
            men = json.loads((F / "faces/work/roster_joined.json").read_text())
            self.faces = {(p["first"], p["last"]): F / f"faces/work/hs/{p['gsis']}.png" for p in sorted(men, key=lambda p: p.get("star") or 0) if p.get("gsis")}
        man = self.reg("EDX")
        path = self.faces.get(tuple(self.text_at(self.get(man + k)) for k in (0x10, 0x14)))
        if not path or not path.exists():
            return 0
        key = 0x7100000 + (man & 0xffffff)
        self.pictures[key] = path
        return key

    def picture(self):
        name = self.text_at(self.get(self.reg("ESP") + 4))
        self.asked.append(name)
        code = name.removeprefix("logo_").removeprefix("s").removesuffix("_0")
        path = SHIELD if code == "31" else self.logos.get(code)
        if not path or not path.exists():
            return 0
        key = 0x7000000 + int(code) * 64
        self.pictures[key] = path
        return key

    def season(self, club, week, done=True):
        """The 2026 list in the game's own schedule tables, results up to the week before `week` (from 0)."""
        from mod_editor.core.nfl2k5_roster_records import RosterDocument  # noqa: F401
        abbr = [t.abbreviation for t in self.doc.teams[:32]]
        self.logos = {self.text_at(self.get(self.team(i) + 0x10c)): F / f"espn/x/cdn/dark/{dict(LAR='lar', WAS='wsh').get(a, a.lower())}.png"
                      for i, a in enumerate(abbr)}
        weeks = {}
        for g in csv.DictReader(open(GAMES)):
            if g["season"] == "2026" and g["game_type"] == "REG":
                weeks.setdefault(int(g["week"]) - 1, []).append(g)
        for w in range(22):
            for i in range(17):
                self.uc.mem_write(0xe57c40 + (w * 17 + i) * 8, b"\x07" + bytes(7))
        for w, rows in weeks.items():
            for i, g in enumerate(rows):
                a, h = (abbr.index(ALIAS.get(g[k], g[k])) for k in ("away_team", "home_team"))
                split = lambda n: bytes([(n + 3) // 4, (n + 2) // 4, (n + 1) // 4, n // 4, 0])   # NOT real: the list only has totals
                d = datetime.date.fromisoformat(g["gameday"])
                played = done and w < week and g["home_score"]
                self.uc.mem_write(0xe57c40 + (w * 17 + i) * 8, bytes([3 if played else 0 if i % 5 == 4 else 1, h, a, d.month, d.day, 0, 0, 0]))
                self.uc.mem_write(0xe57954 + (w * 17 + i) * 2, b"\1\1")
                if played:
                    self.uc.mem_write(0xe587f0 + (w * 17 + i) * 10,
                                      split(int(g["home_score"])) + split(int(g["away_score"])))
        me = self.team(abbr.index(club))
        for va, v in {0xe576a0: 0, 0xe576a4: 7, 0xe576b0: len(weeks), 0xe576b4: week, 0xe576c0: week, 0xe576cc: me, 0xe576b8: 0,
                      0xc177ec: 1, 0xc178f8: 1, 0xc177f0 + 0xa4: len(weeks), 0xc177f0 + 0xbc: week}.items():
            self.put(va, v)
        return me

    def prompts(self, **slots):
        for k, s in slots.items():
            self.put(self.live + 0x5ac + 4 * int(k[1:]), self.string(s) if s else 0)

    def draw(self, name, budget=20_000_000):
        self.log.clear()
        n = [0]
        h = self.uc.hook_add(self.u.UC_HOOK_BLOCK, lambda u, a, size, d: n.__setitem__(0, n[0] + size // 3))
        r = self.call(self.labels[name], ecx=self.menu, budget=budget)
        self.uc.hook_del(h)
        self.steps = n[0]
        return r

    def paint(self, path, width=1706):
        from nfl_main_menu_font import rgba_from_font
        Z, sheets = 2, {}
        im = Image.new("RGBA", (width * Z, 960 * Z), (90, 20, 90, 255))
        kx, ky = width * Z / 640, 960 * Z / 448
        def rgba(c): return (c >> 16 & 255, c >> 8 & 255, c & 255, c >> 24)
        for item in self.log:
            if item[0] not in ("shape", "glyphs"):
                continue
            kind, what, v = item
            if kind == "glyphs":
                if what == "icons" and what not in sheets:
                    import nfl_txtr as tx
                    data = FONTS.read_bytes()
                    c = tx.parse_chunks(data, allow_trailing=True)[25]
                    d = tx.decode_chunk(data, c)[0]
                    t = tx.parse_texture(d, c)
                    sheets[what] = Image.frombytes("RGBA", (t.width, t.height), tx.texture_to_rgba(d, c, t))
                elif what != "icons" and what.slot not in sheets:
                    sheets[what.slot] = Image.frombytes("RGBA", (what.width, what.height), rgba_from_font(what))
                sheet = sheets[what if what == "icons" else what.slot]
                for q in (v[i:i + 4] for i in range(0, len(v) - 3, 4)):
                    self.stamp(im, sheet, q, kx, ky, rgba(q[0][2]), what == "icons")
            elif what:
                pic = Image.open(what).convert("RGBA")
                if "/hs/" in str(what):           # stand-in for the disc's own portrait: the middle square of the headshot
                    n = min(pic.size)
                    pic = pic.crop(((pic.width - n) // 2, pic.height - n, (pic.width + n) // 2, pic.height))
                fade = v[0][2] >> 24
                if fade < 255:
                    pic.putalpha(pic.getchannel("A").point(lambda k: k * fade // 255))
                self.stamp(im, pic, v, kx, ky, None, True)
            elif item.kind == 8:
                for q in (v[i:i + 4] for i in range(0, len(v) - 3, 4)):
                    if abs(q[0][1] - q[1][1]) + abs(q[2][1] - q[3][1]) < .01 and q[2][1] > q[0][1]:
                        solid(im, q, kx, ky, rgba)
                        continue
                    xs, ys = [p[0] * kx for p in q], [p[1] * ky for p in q]           # a slanted piece: routes and zones of play_panel.c
                    box = [max(0, int(min(xs))), max(0, int(min(ys))), min(im.width, int(max(xs)) + 2), min(im.height, int(max(ys)) + 2)]
                    if box[2] > box[0] and box[3] > box[1]:
                        im.alpha_composite(band([q[0], q[1], q[3], q[2]], box, kx, ky, rgba), (box[0], box[1]))
            else:
                xs, ys = [p[0] * kx for p in v], [p[1] * ky for p in v]
                box = [max(0, round(min(xs))), max(0, round(min(ys))), min(im.width, round(max(xs))), min(im.height, round(max(ys)))]
                if box[2] <= box[0] or box[3] <= box[1]:
                    continue
                over = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]))
                if len(v) == 4 and len({p[2] for p in v}) > 1:
                    over = gradient(v, box, rgba)
                elif len(v) > 4 and len({p[2] for p in v}) > 1 and len({round(p[1], 2) for p in v}) > len(v) // 3 and len({round(p[0], 2) for p in v}) > len(v) // 3:
                    over = band(v, box, kx, ky, rgba)
                else:
                    d = ImageDraw.Draw(over)
                    flat = all(abs(v[i][1] - v[i + 1][1]) < .01 for i in range(0, len(v) - 1, 2)) and len({p[2] for p in v}) > 1
                    if flat:                       # pairs on one height: colour runs from pair to pair
                        for i in range(0, len(v) - 3, 2):
                            y0, y1 = v[i][1] * ky - box[1], v[i + 2][1] * ky - box[1]
                            for y in range(max(0, round(y0)), min(over.height, round(y1))):
                                q = (y - y0) / max(1e-6, y1 - y0)
                                c = tuple(round(a + (b - a) * q) for a, b in zip(rgba(v[i][2]), rgba(v[i + 2][2])))
                                d.line([(v[i][0] * kx - box[0]) * (1 - q) + (v[i + 2][0] * kx - box[0]) * q, y, (v[i + 1][0] * kx - box[0]) * (1 - q) + (v[i + 3][0] * kx - box[0]) * q, y], fill=c)
                    for i in range(0 if not flat else len(v), len(v) - 2):
                        d.polygon([(v[j][0] * kx - box[0], v[j][1] * ky - box[1]) for j in (i, i + 1, i + 2)], fill=rgba(v[i][2]))
                im.alpha_composite(over, (box[0], box[1]))
        # What reaches the screen: black starts at 19, then 1.08 up (measured in the running game).
        im.convert("RGB").resize((width, 960), Image.LANCZOS).point(lambda k: max(0, min(255, round((k - 19) * 1.08)))).save(path)

    @staticmethod
    def stamp(im, sheet, q, kx, ky, tint, whole):
        xs, ys = [p[0] * kx for p in q], [p[1] * ky for p in q]
        us, vs = [p[3][0] for p in q], [p[3][1] for p in q]
        x0, y0, w, h = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
        if w < .5 or h < .5:
            return
        part = sheet.crop([round(k) for k in (min(us) * sheet.width, min(vs) * sheet.height, max(us) * sheet.width, max(vs) * sheet.height)])
        if not part.width or not part.height:
            return
        part = part.resize((max(1, round(w)), max(1, round(h))), Image.LANCZOS)
        if tint and not whole:
            part = Image.composite(Image.new("RGBA", part.size, tint), Image.new("RGBA", part.size), part.getchannel("A"))
        im.alpha_composite(part, (max(0, round(x0)), max(0, round(y0))))


class Call(list):
    kind = 6                               # 6 strip, 8 every four corners a piece of their own


def solid(im, q, kx, ky, rgba):
    """Four corners round a piece whose upper and lower edge lie level; every corner has its colour."""
    import numpy as np
    (ax, y0, ac, _), (bx, _, bc, _), (cx, y1, cc, _), (dx, _, dc, _) = [(p[0] * kx, p[1] * ky, *p[2:]) for p in q]
    top, low = max(0, round(y0)), min(im.height, round(y1))
    left, right = max(0, round(min(ax, dx))), min(im.width, round(max(bx, cx)))
    if low <= top or right <= left:
        return
    y = np.clip((np.arange(top, low) + .5 - y0) / (y1 - y0), 0, 1)[:, None]
    l, r = ax + (dx - ax) * y, bx + (cx - bx) * y
    at = np.arange(left, right)[None, :] + .5
    x = np.clip((at - l) / np.maximum(r - l, 1e-6), 0, 1)[..., None]
    a, b, c, d = (np.array(rgba(k), float) for k in (ac, bc, cc, dc))
    y = y[..., None]
    out = ((a * (1 - x) + b * x) * (1 - y) + (d * (1 - x) + c * x) * y).round().astype("uint8")
    out[..., 3] = np.where((at >= l) & (at < r), out[..., 3], 0)
    im.alpha_composite(Image.fromarray(out, "RGBA"), (left, top))


def band(v, box, kx, ky, rgba):
    """A bent strip (ring.h): every triangle with the colours of its three corners, as the console paints it."""
    import numpy as np
    w, h = box[2] - box[0], box[3] - box[1]
    out = np.zeros((h, w, 4))
    for i in range(len(v) - 2):
        (ax, ay, ac, _), (bx, by, bc, _), (cx, cy, cc, _) = [(p[0] * kx - box[0], p[1] * ky - box[1], *p[2:]) for p in v[i:i + 3]]
        area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if abs(area) < 1e-3:
            continue
        x0, x1, y0, y1 = max(0, int(min(ax, bx, cx))), min(w, int(max(ax, bx, cx)) + 2), max(0, int(min(ay, by, cy))), min(h, int(max(ay, by, cy)) + 2)
        x, y = np.arange(x0, x1)[None, :] + .5, np.arange(y0, y1)[:, None] + .5
        q = ((x - ax) * (cy - ay) - (cx - ax) * (y - ay)) / area
        r = ((bx - ax) * (y - ay) - (x - ax) * (by - ay)) / area
        inside = (q >= -1e-6) & (r >= -1e-6) & (q + r <= 1 + 1e-6)
        a, b, c = (np.array(rgba(k), float) for k in (ac, bc, cc))
        out[y0:y1, x0:x1][inside] = (a + (b - a) * q[..., None] + (c - a) * r[..., None])[inside]
    return Image.fromarray(out.clip(0, 255).round().astype("uint8"), "RGBA")


def gradient(v, box, rgba):
    import numpy as np
    w, h = box[2] - box[0], box[3] - box[1]
    a, b, c, d = (np.array(rgba(p[2]), float) for p in v)
    x, y = np.linspace(0, 1, w)[None, :, None], np.linspace(0, 1, h)[:, None, None]
    return Image.fromarray(((a * (1 - x) + b * x) * (1 - y) + (c * (1 - x) + d * x) * y).round().astype("uint8"), "RGBA")


if __name__ == "__main__":
    out = sys.argv[1]
    m = Page()
    m.season("MIN", 8)
    if sys.argv[2:3] == ["pairs"]:      # clubs with two dark or two equal colours, home club's page
        abbr = [t.abbreviation for t in m.doc.teams[:32]]
        for home, away in [p.split("-") for p in sys.argv[3:]] or (("LV", "NO"), ("PHI", "NYJ"), ("PIT", "BAL"), ("CAR", "ATL")):
            me = m.season(home, 8)
            for g in range(1, 17):
                at = 0xe57c40 + (8 * 17 + g) * 8
                if set(m.uc.mem_read(at + 1, 2)) & {abbr.index(home), abbr.index(away)}:
                    m.uc.mem_write(at, bytes([7] + [0] * 7))
            m.uc.mem_write(0xe57c40 + 8 * 17 * 8, bytes([1, abbr.index(home), abbr.index(away), 11, 9, 0, 0, 0]))
            m.put(0xc177f0 + 0xbc, 8)
            for i in range(16):
                m.draw("schedule")
            m.paint(out.replace(".png", f"_{home}.png"))
        raise SystemExit
    m.prompts(s15="for Weekly Schedule", s7="to play or simulate", s12="for Team", s10="for Franchise Menu")
    for row, name in ((8, "coming"), (7, "finished"), (11, "elsewhere"), (3, "week"), (2, "weekover"))[:int(sys.argv[2]) if len(sys.argv) > 2 else 1]:
        m.put(0xc177f0 + 0xbc, row)
        if name.startswith("week"):
            m.put(0xc177ec, 0)
            m.put(0xe576c0, 8 if name == "week" else 6)
            m.put(0xc177f0 + 0xa4, sum(m.uc.mem_read(0xe57c40 + ((8 if name == "week" else 6) * 17 + i) * 8, 1)[0] != 7 for i in range(17)))
        for i in range(16):
            r = m.draw("schedule")
        print(name, "drawn", r, "instructions", m.steps, "code bytes", m.size)
        m.paint(out.replace(".png", f"_{name}.png"))
