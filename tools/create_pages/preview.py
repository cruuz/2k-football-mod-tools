"""Draw the creator pages without a console: the compiled drawer, sample contents, and (if given) a cut out picture of the
game's own player at his place. The contents come from our data files; the picture of the man is a stand-in for the live model."""
import importlib.util
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(HERE)]
_b = importlib.util.spec_from_file_location("create_pages_build", HERE / "build.py")     # by its path: other areas have a build.py too
build = importlib.util.module_from_spec(_b)
_b.loader.exec_module(build)
_s = importlib.util.spec_from_file_location("menu_look_preview", HERE.parent / "menu_look/preview.py")
base = importlib.util.module_from_spec(_s)
_s.loader.exec_module(base)
base.build = build


def leaning(v, box, rgba, plain=base.gradient):
    """The core's viewer fills a leaning field as a rectangle; cut it to its real shape (taken over from player_card)."""
    from PIL import ImageChops, ImageDraw
    im = plain(v, box, rgba)
    kx, ky = 2 * 1706 / 640, 2 * 960 / 448
    mask = Image.new("L", im.size)
    ImageDraw.Draw(mask).polygon([(v[i][0] * kx - box[0], v[i][1] * ky - box[1]) for i in (0, 1, 3, 2)], fill=255)
    im.putalpha(ImageChops.multiply(im.getchannel("A"), mask))
    return im


base.gradient = leaning
from PIL import Image


def career_labels():
    """The Career Home section this tree builds, linked to the MyCareer on the preview's disc program."""
    from mod_editor.core import nfl2k5_my_career_home as home, nfl2k5_xbe_space as space
    payload = base.XBE.read_bytes()
    career = home.career_labels(payload)
    content, labels = home.code_for(career)
    return home, content, {**career, **labels, "career_loaded": 0x10000 + space.scale_music_slots(payload)[0] + 0x18}


class Pages(base.Page):
    def __init__(self):
        self.home, content, self.career = career_labels()
        real, build.code = build.code, lambda *a: real(*a, career=self.career)
        try:
            super().__init__(sources=("create", "native", "keyboard", "team"))
        finally:
            build.code = real
        self.uc.mem_write(self.home.CONTENT_VA, content)
        self.trap(0x47FFF00, self.face_picture)
        self.trap(0x330b0, lambda: None, 28)                # clearing the depth
        self.men = []
        self.sheet = None

    def own_label(self, *_):                                    # as the page shows it: capitals unless its style says no
        sp = self.reg("ESP")
        words, style = self.text_at(self.get(sp + 8)), self.get(sp + 12)
        self.log.append(("word", words if self.get(style + 24) else words.upper()))

    # The console tests depth, the painter here doesn't: whatever is drawn later but lies farther away stays unseen there.
    def begin(self):
        super().begin()
        self.deep = getattr(self, "deep", {})
        self.deep[id(self.log[-1])] = []

    def vertex(self):
        super().vertex()
        self.deep[id(self.log[-1])].append(self.f(self.reg("ECX") + 8)[0] if not self.matrix else self.matrix[14] + self.f(self.reg("ECX") + 8)[0] * self.matrix[10])

    def corner(self):
        super().corner()
        self.deep[id(self.log[-1])].append(self.f(self.reg("ESP") + 12)[0])

    def hidden(self):
        """[(what is covered, by what)] over the last picture, in our own pixels."""
        out, seen = [], []
        for item in self.log:
            if item[0] not in ("shape", "glyphs", "squares") or not item[2] or not self.deep.get(id(item)):
                continue
            xs, ys, z = [q[0] * 1706 / 640 for q in item[2]], [q[1] * 960 / 448 for q in item[2]], min(self.deep[id(item)])
            box = min(xs), min(ys), max(xs), max(ys)
            if any(q[2] >> 24 for q in item[2]):
                for old, far, name in seen:
                    w, h = min(box[2], old[2]) - max(box[0], old[0]), min(box[3], old[3]) - max(box[1], old[1])
                    if z > far + .01 and w > 2 and h > 2:
                        out.append((tuple(map(round, box)), round(z, 1), name, tuple(map(round, old)), round(far, 1)))
                seen.append((box, z, item[0] if item[0] == "glyphs" else str(item[1])[-24:]))
        return out

    def face_picture(self):
        n = self.reg("ECX") if 0 else self.get(self.reg("ESP") + 4)
        if n >= len(self.men):
            return 0
        self.pictures[0x7200000 + n * 64] = self.men[n]
        return 0x7200000 + n * 64

    whole_logos = HERE.parents[2] / "design/logos"      # logo_NN_0 of logos.iff, taken out of the original disc

    def picture(self):
        name = self.text_at(self.get(self.reg("ESP") + 4))
        path = self.whole_logos / f"w{name[5:7]}.png"
        if not path.exists() and not hasattr(self, "logos"):
            clubs = [t.abbreviation for t in self.doc.teams[:32]]
            self.logos = {self.text_at(self.get(self.team(i) + 0x10c)): base.F / f"espn/x/cdn/dark/{dict(LAR='lar', WAS='wsh').get(a, a.lower())}.png" for i, a in enumerate(clubs)}
        if name[:6] != "logo_s" and not path.exists():
            code, path = name[5:7], self.logos.get(name[5:7])
            if path:
                self.pictures[0x7400000 + 64 * int(code)] = path
            return 0x7400000 + 64 * int(code) if path else 0
        if name[:6] == "logo_s":
            return super().picture()
        self.pictures[0x7300000 + 64 * int(name[5:7])] = path
        return 0x7300000 + 64 * int(name[5:7])

    def words(self, *v):
        at = self.alloc(4 * len(v))
        self.uc.mem_write(at, b"".join(struct.pack("<f" if isinstance(k, float) else "<i", k) for k in v))
        return at

    def view(self, title, sub, tabs, tab, lines=(), cursor=0, hint="", triggers=0, choose=0, rates=(), overall=0, body="",
             columns=1, filters=(), filter_at=0, faces=0, face=0, team=0):
        s = lambda t: self.string(t) if t else 0
        rows = lambda q: self.words(*(k for l in q for k in (s(l[0]), s(l[1]), s(l[2]) if len(l) > 2 else 0, l[3] if len(l) > 3 else 0))) if q else 0
        return self.words(s(title), s(sub), s(hint), s(body), 0, 0, 0, 0, 0, team, self.words(*map(s, tabs)), len(tabs), tab, triggers, rows(lines), len(lines),
                          cursor, choose, self.words(*(k for n, v, m in rates for k in (s(n), v, m))) if rates else 0, len(rates), overall, 0, 0, 0, 0, 0, 0,
                          columns, rows(filters), len(filters), filter_at, faces, face, 0x47FFF00)

    def creator(self, path, man, step=None, at=(0, 0, 0), tab=0, row=0, buttons=(), pic=None, **more):
        """The MyCareer creator: step 0 to 2 = position, archetype, level; otherwise his looks (tab, row)."""
        c, word = self.career["home_creator"], lambda o, v: self.put(self.career["home_creator"] + o, v)
        self.uc.mem_write(c, bytes(164))
        for o, v in zip((0, 4, 8, 12, 16, 20), (step or 0, *at, tab, row)):
            word(o, v)
        for o, v in more.items():
            word(int(o[1:]), v)
        self.put(0xcb8b14, man)
        self.put(self.menu + 0x100, 0)
        self.put(self.menu, self.career["home_look" if step is None else "home_build"])
        if step:
            self.call(self.career["build_apply"], budget=50_000_000)
        self.show(path, pic, buttons, call=("create_career", 7))

    def native(self, path, page, sheet, man, cursor=0, editing=1, buttons=(), pic=None):
        """One of the game's 43 pages on a real player of the roster: rows, texts and values come from the game's own functions."""
        t = self.live + 0x65c
        self.put(self.menu + 0x100, 0); self.put(self.menu, page)
        self.put(t + 0x5c, self.words(sheet)); self.put(t + 0xbc, cursor)
        self.put(0xcb8b14, man); self.put(0xcb8ba0, editing)
        self.show(path, pic, buttons, call=("create_native", 7))

    def keys(self, path, title, written, longest, at, caps=0, allowed="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz -.'"):
        """The keyboard over the page that is already in path."""
        text = self.alloc(200)
        self.uc.mem_write(text, (written + "\0").encode("utf-16le"))
        for va, v in {0xac5720: at, 0xac5728: 0, 0xac572c: len(written), 0xac5730: text, 0xac5938: longest,
                      0xac5940: self.string(title), 0xac5944: 0, 0xac593c: self.string(allowed) if allowed else 0, 0xac5724: 0, 0xac4e58 + 40 * 29 + 24: 0x4cbebc20 if caps else 0}.items():
            self.put(va, v)
        self.log.clear()
        self.call(self.labels["keyboard"], budget=20_000_000)
        self.paint_over(path)

    def show(self, path, man=None, buttons=(), call=None, **v):
        for k in range(18):
            self.put(self.live + 0x5ac + 4 * k, 0)
        self.prompts(**{f"s{k}": t for k, t in buttons})
        base_bar = 0xff000000 | sum((((0x242527 >> i & 255) * 237 >> 8) + 19) << i for i in (0, 8, 16))
        self.log.clear()
        if call:
            self.call(self.labels[call[0]], ecx=self.menu, edx=call[1], budget=40_000_000)
            cut = max(i for i, k in enumerate(self.log) if k[0] == "camera")
            bar = next(i for i in range(cut, -1, -1) if self.log[i][0] == "shape" and any(abs(q[1] - 890 * 448 / 960) < .1 and q[2] == base_bar for q in self.log[i][2]))
            ground, end = self.log[:bar], self.log[bar:]
        else:
            self.call(self.labels["create_page"], args=(self.menu, self.view(**v)), budget=20_000_000)
            ground = list(self.log)
            self.log.clear()
            self.call(self.labels["page_end"], budget=20_000_000)
            end = list(self.log)
        self.log = ground
        self.paint(path)
        if man:
            im = Image.open(path).convert("RGBA")
            pic, x, y, h = Image.open(man[0]).convert("RGBA"), *man[1:]      # his middle, his soles, his height
            pic = pic.crop(pic.getbbox())
            pic = pic.resize((round(pic.width * h / pic.height), round(h)), Image.LANCZOS)
            box = im.crop((1018, 112, 1632, 878))
            box.paste(pic, (round(x - pic.width / 2 - 1018), round(y - h - 112)), pic)
            im.paste(box, (1018, 112))
            im.convert("RGB").save(path)
        self.log = end
        self.paint_over(path)

    def paint_over(self, path):
        under = Image.open(path).convert("RGBA").resize((3412, 1920), Image.LANCZOS)
        new = Image.new
        Image.new = lambda mode, size, *a: under if size == (3412, 1920) and mode == "RGBA" else new(mode, size, *a)
        try:
            self.paint(path)
        finally:
            Image.new = new
