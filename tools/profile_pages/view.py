"""The profile pages without a console: the game's own functions work out the numbers, our code draws.

    view.py OUT_FOLDER PROFILE_U PROFILE_H [page ...]      PROFILE_*: the two blocks of a real VIP (0x1278 and 0x3E78 bytes)
"""
import os
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent), str(HERE.parent / "menu_look")]
import importlib.util
import preview as menus          # noqa: E402

spec = importlib.util.spec_from_file_location("profile_build", HERE / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
CODE = menus.CODE + 0x100000        # our own place: more code than the menus' preview leaves room for
STATE = CODE + 0x40000
VIP = (0x572A38, 0x572BB0, 0x572D28, 0x572EA0, 0x573018, 0x573190, 0x573308, 0x573480, 0x5735F8, 0x573770, 0x5738E8)
COACH = (0x573AB0, 0x573BD8, 0x573D00, 0x573E28)
PROFILE = 0xF3DA0
ROWS = {0x574BF8: ("Viewer", "Stat Book", "Manage"),
        0x574AF8: ("Set Active", "Edit Name", "Choose Favorite Team", "Choose Favorite Playbook", "Create", "Load", "Save")}
CHOOSE, BOOK, SHEET, ACTIVE = 0x5745F8, 0x5747E0, 0xBD6820, 0xE5FE60
U, H, OPEN, SLOT, MAN = 0xBDFCF0, 0xBC8AE4, 0xBE46D0, 0xCB9208, 0xCB920C


class Profile(menus.Page):
    frames = 2

    def __init__(self, u=bytes(0x1278), h=bytes(0x3E78), **k):
        super().__init__(sources=("core",), **k)
        body, self.labels = build.code(CODE, STATE)
        self.size = len(body)
        self.uc.mem_write(CODE, body)
        at = self.labels["write_label"]       # our own copy of the core's: the preview knows only the one it built itself
        self.uc.hook_add(self.u.UC_HOOK_CODE, self.own_label, begin=at, end=at)
        self.trap(0x14D310, lambda: None)
        self.trap(0xF3DA0, lambda: 1)
        self.trap(0xE71E0, self.coach_photo)
        self.season("SF", 8)
        self.profile(u, h)

    def own_label(self, *_):
        """The word as it is drawn: in capitals unless its style keeps the letters (core.c, Style.keep_case)."""
        super().own_label()
        if not self.get(self.get(self.reg("ESP") + 12) + 24):
            self.log[-1] = ("word", self.log[-1][1].upper())

    def label(self, *_):
        if self.log and self.log[-1] == ("word", self.text_at(self.reg("EDX")).upper()):
            self.log.pop()          # write_label has passed this one on to the game
        super().label()

    def coach_photo(self):
        """Stands in for the disc's own portrait of him."""
        if not getattr(self, "coach_picture", None):
            return 0
        self.pictures[0x7200000] = self.coach_picture
        return 0x7200000

    def profile(self, u, h, slot=0):
        self.uc.mem_write(U + slot * 0x1278, bytes(u))
        self.uc.mem_write(H + slot * 0x3E78, bytes(h))
        self.put(OPEN + 4 * slot, 1)
        self.put(SLOT, slot)
        self.put(MAN, 0)

    def open(self, page):
        self.put(self.menu, page)
        self.put(self.menu + 0x100, 0)
        if page in VIP:
            self.call(0x34E7B0, ecx=self.menu, edx=3)

    def show(self, page):
        self.open(page)
        self.log.clear()
        for _ in range(self.frames):
            self.log.clear()
            n = [0]
            hook = self.uc.hook_add(self.u.UC_HOOK_BLOCK, lambda u, a, size, d: n.__setitem__(0, n[0] + size // 3))
            self.call(self.labels["profile_page"], ecx=self.menu, edx=7, budget=30_000_000)
            self.uc.hook_del(hook)
        self.steps = n[0]


    def way(self, page, cursor=0, sheet=0):
        """VIP, Manage VIP, Select Profile or the Stat Book with the rows the game would give them."""
        self.put(self.menu, page)
        self.put(self.menu + 4, cursor)
        self.put(self.menu + 0x100, 0)
        if not hasattr(self, "list_at"):
            self.list_at = self.alloc(0x1000)
            self.row_words = {w: self.alloc(2 * len(w) + 2) for ws in ROWS.values() for w in ws}
            for w, at in self.row_words.items():
                self.uc.mem_write(at, (w + "\0").encode("utf-16le"))
        self.uc.mem_write(self.list_at, bytes(0x1000))
        self.put(self.menu + 0x10C, self.list_at)
        slot = self.get(SLOT)
        there = slot < 4 and self.get(OPEN + 4 * slot)
        for i, w in enumerate(ROWS.get(page, ())):
            item = self.list_at + 0x10 + 0x2C * i
            self.put(self.list_at + 8, i + 1)
            self.put(item + 0x28, self.row_words[w])
            self.put(item + 0xC, int(page == 0x574AF8 and not there and w not in ("Create", "Load")))
        self.put(SHEET, sheet)
        count = {CHOOSE: sum(self.get(OPEN + 4 * i) for i in range(4)) + 32 + (self.get(0xBA0668) != 0), BOOK: (0x5D, 0x46, 7)[sheet]}
        if page in count:
            self.put(self.list_at + 0x65C + 0xA4, count[page])
            self.put(self.list_at + 0x65C + 0xBC, cursor)
        self.log.clear()
        self.call(self.labels["vip_rows" if page in ROWS else "vip_tables"], ecx=self.menu, edx=7, budget=30_000_000)
        return count.get(page, len(ROWS.get(page, ())))

    def celebrate(self, button=0, cursor=0, dances=False, chosen=(5, 0, 27, 16, 5)):
        """Celebrations: the cursor on a button or in the list of dances. `chosen`: the dance on each button."""
        self.way(0x5755A4)
        self.put(0xCC2EE4, 0)
        for i, d in enumerate(chosen):
            self.put(0xBC8AD0 + 4 * i, d)
        self.put(self.list_at + 0x65C + 0x54, int(not dances))
        self.put(self.list_at + 0x65C + 0xBC, button)
        self.call(0x369A50)
        n = self.reg("EAX")
        self.put(self.list_at + 0x764 + 0xA4, n)
        self.put(self.list_at + 0x764 + 0xBC, cursor)
        self.log.clear()
        self.call(self.labels["vip_tables"], ecx=self.menu, edx=7, budget=30_000_000)
        return n

    def sound(self, mode=1, x=-.2, y=-.3, sample=0, hand=0):
        """Sound Test: output of the console, where the sound is, which one, who moves it."""
        self.put(self.menu, 0x52BFA0)
        self.put(self.menu + 0x100, 0)
        for at, v in ((0xCBD578, mode), (0xCBD5B8, sample), (0xCBD574, hand), (0xCBD570, 1)):
            self.put(at, v)
        for at, v in ((0xCBD5A0, x), (0xCBD5A4, y), (0xCBD5A8, 0.0), (0xCBD5AC, 1.0)):
            self.uc.mem_write(at, struct.pack("<f", v))
        self.log.clear()
        self.call(self.labels["profile_page"], ecx=self.menu, edx=7, budget=30_000_000)

    def room(self, state, done=0, kind=0, at=0, words=True, spot=0, rows=None, **more):
        """The Trophy Room: a part of it as the game's own state asks for it; every `done`th milestone is won."""
        import datetime
        self.put(self.menu, 0x524DD8 if rows else 0x524FA0)
        self.put(self.menu + 0x100, 0)
        vip = self.get(0xAC7454) or U
        self.put(0xAC7454, vip)
        for i in range(16):
            self.put(vip + 0x2C + 4 * i, 0)
        for i in range(254):
            on = done and i % done == 0
            t = 0
            if on:
                d = datetime.datetime(2026, 11, 3) + datetime.timedelta(days=i % 50, minutes=17 * i)
                t = self.call(0x37190, ecx=d.year, edx=d.month - 1, args=(d.day - 1, d.hour, d.minute, 0)) | self.reg("EDX") << 32
            clubs = [self.uc.mem_read(self.team((i + k) % 32) + 0x118, 2) for k in (0, 5)]
            self.uc.mem_write(vip + 0x70 + 16 * i, struct.pack("<QII", t, *(int.from_bytes(c, "little") for c in clubs)))
            if on:
                a = vip + 0x2C + 8 * (i // 32)
                self.put(a, self.get(a) | 1 << i % 32)
        first = (0, 28, 72, 112, 147, 182, 214, 234, 235, 254)
        two = kind < 3
        for va, v in {0xAC7448: state, 0xAC8634: kind, 0xAC863C: first[kind], 0xAC8640: first[kind + 1] - 1, 0xAC8638: first[kind] + at,
                      0xAC8644: 2 if two else 1, 0xAC8648: 4 if two else 10, 0xAC8778: 0x3F800000, 0xAC877C: 1, 0xAC85BC: int(words),
                      0xAC7798: 0, 0xAC8594: more.get("cabinet", 0), 0xAC8598: more.get("shelf", 0), 0xAC859C: more.get("place", 0), 0xAC8514: spot, 0xAC8518: 0}.items():
            self.put(va, v)
        self.uc.mem_write(0x273070, b"\xc3")
        self.uc.mem_write(0x26F6F0, b"\xb8" + struct.pack("<I", int(spot != 0)) + b"\xc3")
        self.uc.mem_write(0x1692D0, b"\xc2\x08\x00")
        self.trap(0x2AD80, lambda: None)
        for va in (0x37240, 0x37270):         # the time zone comes from the console
            self.trap(va, lambda: 0)
        text = self.string(more.get("text", ""))
        self.trap(0x1692D0, lambda: text, 8)
        self.log.clear()
        self.call(self.labels["crib"], edi=self.menu, budget=30_000_000)
        if rows:
            live = self.alloc(0x400)
            self.put(self.menu + 0x10C, live)
            self.put(live + 8, len(rows))
            for i, w in enumerate(rows):
                self.put(live + 0x10 + 0x2C * i + 8, 0)
                self.put(live + 0x10 + 0x2C * i + 0x28, self.string(w))
            self.trap(0x6E630, lambda: live)
            self.put(live + 4, at)
            self.call(self.labels["crib_list"], ecx=self.menu, edx=7, budget=30_000_000)

    def register(self):
        """GET THE MOD, the old Game Registration."""
        self.single(0x5406D8)

    def online(self):
        """ONLINE, the old Xbox Live sign-in."""
        self.single(0x525FCC)

    def credits(self, sheet=0):
        """CREDITS, one sheet of it, opened and turned by the page's own actions."""
        page = self.labels["credits_def"]
        self.put(self.menu, page)
        self.put(self.menu + 0x100, 0)
        pressed = [0]
        self.trap(0x709B0, lambda: int(self.reg("ECX") == 0))
        self.trap(0xF3780, lambda: pressed[0], 4)
        self.trap(0x14D390, lambda: None)
        messages = self.get(page + 4)
        act = {self.get(messages + 8 * i): self.get(self.get(messages + 8 * i + 4) + 4) for i in range(2)}
        self.call(act[1], ecx=self.menu)
        pressed[0] = 0x8000
        for _ in range(sheet):
            self.call(act[6], ecx=self.menu)
        self.single(page)

    def manual(self, file, leaf=0, row=0):
        """GAME MANUAL: the game's own reader (0x371290) splits the file, ours draws one page of it (0 = the chapters)."""
        u, regs = self.u, __import__("unicorn.x86_const", fromlist=["*"])
        if not getattr(self, "manual_at", 0):
            from mod_editor.core import nfl2k5_manual_text as words
            at = self.manual_at = 0x9000000
            self.uc.mem_map(at, 0x100000)
            self.uc.mem_write(at, file)
            chapters = {c.key: at + c.at + 0x4C for c in words.read(file)}
            for va, value in ((0x371489, 0x58D974), (0x371635, 0xCC3CA4)):        # fourteen chapters, as the disc has it
                self.put(va, value)
            names = ("Command Summary", "Play Now", "In-Game Pause Menu", "Trophy Room", "MyNFL", "Off-Season Tasks", "First Person Football|TM|", "NFL Moments",
                     "Practice", "Situation", "Tournament", "Features", "Options", "Extras")          # as the disc's program has them
            for i, words_ in enumerate(names):
                self.uc.mem_write(at + 0x90000 + 80 * i, (words_ + "\0").encode("utf-16le"))
                self.put(0x58D900 + 4 * i, at + 0x90000 + 80 * i)
            self.trap(0x449E0, lambda: chapters.get(self.text_at(self.get(self.reg("ESP") + 4)), 0), 4)
            self.trap(0x437D0, lambda: 0)
            self.trap(0x48700, lambda: at + 0x80000)
            def jump(uc, *_):
                uc.reg_write(regs.UC_X86_REG_EBX, 0)
                uc.reg_write(regs.UC_X86_REG_EIP, 0x371332)
            self.uc.hook_add(u.UC_HOOK_CODE, jump, begin=0x3712A1, end=0x3712A1)
            self.call(0x371290, ecx=self.menu, budget=200_000_000)
        self.put(0xCC3A50, leaf)
        self.put(0xCC3B3C, row)
        self.single(0x5840D8)

    def single(self, page):
        self.put(self.menu, page)
        self.put(self.menu + 0x100, 0)
        self.log.clear()
        self.call(self.labels["profile_page"], ecx=self.menu, edx=7, budget=30_000_000)

    def pop(self, words, part=1.0):
        """The box over whatever page was drawn last. words = the game's own finished text."""
        self.trap(0x2AD80, lambda: None)
        self.uc.mem_write(0xAC5E34, (words + "\0").encode("utf-16le"))
        self.uc.mem_write(0xAC5E20, struct.pack("<2f", 100 * part, 100))
        self.put(0xAC5AE4, 3)
        self.put(0xAC5AE0, 3)
        self.call(self.labels["popup"], budget=10_000_000)


POPS = ("VIP1 entered an NFL Moment! You got 50 more Crib Credits added to your Bankroll.",
        "WWWWWWWWWWWW completed all the NFL Moments! You got 1000 more Crib Credits added to your Bankroll.",
        "CARTER ran an interception back for a touchdown. YOU DA MAN! Crib Credits will be added to your Bankroll.",
        "CARTER has earned 120 Crib Credits\nMILLER has earned 1045 Crib Credits\nWWWWWWWWWWWW has earned 60 Crib Credits",
        # where the Crib is only the Trophy Room (nfl2k5_crib_trophy_room): no credits
        "VIP1 won a Pro Difficulty Game!",
        "CARTER, new trophies: 3\nMILLER, new trophies: 1\nWWWWWWWWWWWW, new trophies: 12")

if __name__ == "__main__":
    out = Path(sys.argv[1])
    m = Profile(Path(sys.argv[2]).read_bytes(), Path(sys.argv[3]).read_bytes())
    m.coach_picture = Path(os.environ["COACH_PICTURE"]) if "COACH_PICTURE" in os.environ else None
    m.frames = int(os.getenv("FRAMES", 2))
    only = [int(a) for a in sys.argv[4:]] or range(15)
    for i in only:
        if i >= 11:
            m.put(SLOT, 0xFFFFFFFF)
            m.put(MAN, m.get(m.team([t.abbreviation for t in m.doc.teams[:32]].index("SF")) + 0x14C))
        m.show((VIP + COACH)[i])
        print(i, "instructions", m.steps, "code", m.size)
        m.paint(out / f"p{i:02}.png")
