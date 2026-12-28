"""Enter the Draft: the page while the league plays the season before his, its band, and B, which the game doesn't ask for there."""
import importlib.util
from pathlib import Path
import struct
import unittest

from mod_editor.core import nfl2k5_rest_pages as rest
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

RETAIL = Path("/media/user/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/default.xbe")
HAVE_UC = importlib.util.find_spec("unicorn") is not None
WORDS, MENU, BLOCK, CAMERA, STACK, END = 0x1880000, 0x1884000, 0x1886000, 0x1888000, 0x1890000, 0x1898000
PAGE = ["PREPARING THE PRIOR SEASON", "THE YEAR BEFORE YOUR ROOKIE SEASON.", "THIS TAKES A FEW MINUTES."]
# what the pages draw with in the game, and the bytes each takes off the stack
DRAW = {0x2D2A0: 12, 0x2CA70: 0, 0x2CBE0: 0, 0x2CB90: 8, 0x2CB50: 12, 0x2CA00: 0, 0x33660: 0, 0x46A70: 12, 0x2AC80: 0, 0x2AD80: 0, 0x69180: 0,
        0x14D310: 0, 0xF2F70: 0, 0x69E60: 0}


@unittest.skipUnless(RETAIL.exists() and HAVE_UC, "needs the game's own program and unicorn")
class PriorSeason(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_menu_look as look
        from mod_editor.core import nfl2k5_my_career_home as home
        from mod_editor.core import nfl2k5_my_career_mode as mode
        from mod_editor.core import nfl2k5_widescreen as widescreen
        from mod_editor.core import nfl2k5_xbe_space as space
        cls.mode, cls.look = mode, look
        wide, _ = widescreen.apply(RETAIL.read_bytes(), widescreen.DEFAULT_ASPECT)
        room = space.apply(wide, mode.REQUESTS + look.REQUESTS + rest.REQUESTS, scaleout=True)[0]
        cls.career = home.apply(mode.apply(room)[0])[0]
        cls.on = rest.apply(look.apply(cls.career, enabled=True)[0], enabled=True)[0]
        cls.names = rest._career(cls.on)
        cls.m3 = cls.names["m3"]
        cls.picture_of = rest._where(cls.on)[0] + rest.LABELS["menu_picture"]
        cls.page = rest._where(cls.on)[0] + rest.LABELS["career_look"]

    def machine(self, playing=1, stage=8, week=6, year=0):
        import unicorn as u
        import unicorn.x86_const as x
        uc, image = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32), XbeImage(self.on)
        uc.mem_map(0x10000, 0x1900000)
        for s in image.sections:
            uc.mem_write(s.start, image.read(s.start, s.raw_size))
        put = lambda a, *v: uc.mem_write(a, struct.pack(f"<{len(v)}I", *(n & 0xFFFFFFFF for n in v)))
        get = lambda a: struct.unpack("<I", uc.mem_read(a, 4))[0]

        def words(a):
            out = b""
            while a and (two := bytes(uc.mem_read(a, 2))) != b"\0\0":
                out, a = out + two, a + 2
            return out.decode("utf-16le")
        put(0xE576A4, stage)
        put(0xE576B4, week)
        put(0xE576B8, year)
        put(self.m3, playing)
        put(self.names["career_loaded"], 1)
        put(self.m3 + 3600, self.names["m3_sim_screen"])
        seen = {"words": [], "calls": []}

        def leave(pop=0, eax=0):
            sp = uc.reg_read(x.UC_X86_REG_ESP)
            uc.reg_write(x.UC_X86_REG_EIP, get(sp))
            uc.reg_write(x.UC_X86_REG_ESP, sp + 4 + pop)
            uc.reg_write(x.UC_X86_REG_EAX, eax)

        def hook(at, act):
            uc.hook_add(u.UC_HOOK_CODE, lambda *_: act(), begin=at, end=at)
        for at, pop in DRAW.items():
            hook(at, lambda at=at, pop=pop: (seen["calls"].append((at, uc.reg_read(x.UC_X86_REG_ECX))), leave(pop, CAMERA if at == 0x69180 else 0)))

        def label():                        # the letters' place in the game; two of its words lie on the stack already
            seen["words"].append(words(uc.reg_read(x.UC_X86_REG_EDX)))
            uc.reg_write(x.UC_X86_REG_ESP, uc.reg_read(x.UC_X86_REG_ESP) + 8)
            leave()
        hook(0xF1C77, label)

        def native():                       # behind the six bytes of 0x6E6E0 that are ours: its frame stands, nothing else has changed
            frame = uc.reg_read(x.UC_X86_REG_EBP)
            self.assertEqual(0, uc.reg_read(x.UC_X86_REG_ESP) & 15)
            seen["calls"].append((0x6E6E0, uc.reg_read(x.UC_X86_REG_ECX)))
            uc.reg_write(x.UC_X86_REG_EBP, get(frame))
            uc.reg_write(x.UC_X86_REG_ESP, frame + 4)
            leave()
        hook(0x6E6E6, native)

        def call(at, ecx=0, edx=0, stop=None, **regs):
            seen["words"].clear()
            seen["calls"].clear()
            start = {"EBX": 0x11111111, "ESI": 0x22222222, "EDI": 0x33333333, "EBP": STACK - 0x40, "ESP": STACK - 0x100, **regs}
            put(start["ESP"], END)
            for name, value in {**start, "ECX": ecx, "EDX": edx}.items():
                uc.reg_write(getattr(x, f"UC_X86_REG_{name}"), value)
            uc.emu_start(at, stop or END, count=3000000)
            self.assertEqual(stop or END, uc.reg_read(x.UC_X86_REG_EIP))
            for name in ("EBX", "EBP") if stop else ("EBX", "ESI", "EDI", "EBP"):      # 0x177A47 writes ESI itself
                self.assertEqual(start[name], uc.reg_read(getattr(x, f"UC_X86_REG_{name}")), name)
            return list(seen["words"])
        uc.put, uc.get, uc.call, uc.seen, uc.hook, uc.leave, uc.words = put, get, call, seen, hook, leave, words
        uc.flags = lambda n: uc.reg_read(getattr(x, f"UC_X86_REG_{n}"))
        return uc

    def sentence(self, uc, text="Simulating week 7, NYG at LAR"):
        uc.mem_write(WORDS, text.encode("utf-16le") + b"\0\0")
        uc.put(struct.unpack("<I", XbeImage(self.on).read(self.look_label("sim_text") + 2, 4))[0], WORDS)
        return text

    def look_label(self, name):
        return self.look._places(self.on)[0] + self.look.LABELS[name]

    def picture(self, uc, menu, stop=1):
        """0x177990 from the page behind to the band's end."""
        frame = STACK - 0x40
        uc.put(frame, 0, END, stop)
        return uc.call(0x177A34, EBX=menu, EBP=frame, stop=0x177A52)

    def test_only_mycareers_bare_menu_is_ours(self):
        uc = self.machine()
        uc.call(0x6E6E0, MENU)
        self.assertEqual([(0x6E6E0, MENU)], uc.seen["calls"])
        self.assertEqual([], uc.seen["words"])

    def test_the_picture_while_the_season_is_played(self):
        uc = self.machine()
        text = self.sentence(uc)
        self.assertEqual([*PAGE, text.upper()], self.picture(uc, self.m3 + 3600))
        self.assertNotIn(0x6E6E0, [at for at, _ in uc.seen["calls"]])
        # each camera kept (0x2AD80) is put back (0x2AC80), the last one kept first
        kept = [c for at, c in uc.seen["calls"] if at == 0x2AD80]
        back = [c for at, c in uc.seen["calls"] if at == 0x2AC80 and c in kept]
        self.assertEqual((2, kept), (len(kept), back))
        self.assertEqual(text, uc.words(self.m3 + 3936))

    def test_the_picture_between_two_weeks_is_the_same(self):
        uc = self.machine()
        text = self.sentence(uc)
        during = self.picture(uc, self.m3 + 3600)
        shapes = sum(at == 0x2CB50 for at, _ in uc.seen["calls"])
        uc.mem_write(WORDS, b"\xff\xd7" * 40)             # the game's sentence lay on the stack and is gone
        uc.put(MENU, self.names["m3_progress_menu"], 0)
        uc.put(MENU + 0x100, 0, 0, 0, BLOCK)
        uc.call(self.behind_event(), MENU, 7)
        self.assertEqual(during, uc.seen["words"])
        self.assertEqual(text.upper(), uc.seen["words"][-1])
        self.assertEqual(shapes, sum(at == 0x2CB50 for at, _ in uc.seen["calls"]))
        self.assertNotIn(0xF2F70, [at for at, _ in uc.seen["calls"]])

    def test_the_page_stands_behind_a_window_too(self):
        """The champion's window at the season's end (0x14E2F9) draws the menu behind it; the band keeps the last sentence of the simulation."""
        uc = self.machine(stage=9, week=22)
        text = self.sentence(uc)
        self.picture(uc, self.m3 + 3600)
        uc.mem_write(WORDS, b"\xff\xd7" * 40)
        self.assertEqual([*PAGE, text.upper()], uc.call(0x6E6E0, self.m3 + 3600))
        self.assertNotIn(0x6E6E0, [at for at, _ in uc.seen["calls"]])
        kept = [c for at, c in uc.seen["calls"] if at == 0x2AD80]
        self.assertEqual(kept[0], [c for at, c in uc.seen["calls"] if at == 0x2AC80][-1])
        self.assertEqual([], self.machine(playing=0, stage=4, year=1).call(0x6E6E0, self.m3 + 3600))

    def behind_event(self):
        """career_page: the address career_take writes into MyCareer's own pages."""
        uc = self.machine()
        uc.put(self.names["m3_progress_menu"] + 8, self.names["mode_handler"])
        import unicorn.x86_const as x
        uc.reg_write(x.UC_X86_REG_ESP, STACK - 0x100)
        uc.reg_write(x.UC_X86_REG_EAX, 0)
        uc.emu_start(self.page, 0x14D365, count=200000)
        found = uc.get(self.names["m3_progress_menu"] + 8)
        self.assertNotEqual(self.names["mode_handler"], found)
        return found

    def test_mycareer_enters_our_handler_by_number_as_its_own(self):
        """MyCareer jumps to its page's handler word + 5 (creator), + 10 (his pad in a game) and + 15 (his line of numbers in a game).
        career_page stands in that word: without one of them the line's text would arrive in career_event as a menu (a2468, 12/25)."""
        image = XbeImage(self.on)

        def entries(at):
            head = image.read(at, 2)
            self.assertEqual(0xEB, head[0])
            self.assertEqual(0, (head[1] + 2) % 5)
            jumps = [image.read(at + k, 5) for k in range(5, head[1] + 2, 5)]
            self.assertEqual({0xE9}, {j[0] for j in jumps})
            return [at + k + 5 + struct.unpack("<i", j[1:])[0] for k, j in zip(range(5, 999, 5), jumps)]
        own = entries(self.names["home_handler"])
        self.assertEqual([self.names[n] for n in ("creator_open", "home_target", "home_line")], own)
        self.assertEqual(own, entries(self.behind_event()))

    def test_his_unseen_row_answers_no_press(self):
        """While the season is played the menu's own lock (block + 0xA88: 0xF3720 reads no button then) is on for MyCareer's step."""
        page = self.behind_event()
        for playing, event, locked in ((1, 6, 1), (1, 9, 0), (3, 6, 0), (0, 6, 0)):
            for before in (0, 1):
                uc = self.machine(playing)
                uc.put(MENU, self.names["m3_progress_menu"], 0)
                uc.put(MENU + 0x100, 0, 0, 0, BLOCK)
                uc.put(BLOCK + 0xA88, before)
                asked = []
                uc.hook(self.names["mode_handler"], lambda: (asked.append((uc.flags("EDX"), uc.get(BLOCK + 0xA88))), uc.leave()))
                uc.call(page, MENU, event)
                self.assertEqual([(event, locked or before)], asked, (playing, event))
                self.assertEqual(before, uc.get(BLOCK + 0xA88))

    def test_the_leagues_work_outside_the_season_has_wall_and_band_only(self):
        uc = self.machine(playing=0, stage=4, year=1)
        text = self.sentence(uc, "Simulating Free Agency: 12 days left")
        self.assertEqual([text.upper()], self.picture(uc, self.m3 + 3600))

    def test_stop_sim_is_said_only_where_b_stops(self):
        """0xC7BA2: the game asks for B through menu + 0x10C; a menu without that word is never stopped."""
        for block in (0, BLOCK):
            uc = self.machine()
            self.sentence(uc)
            uc.put(MENU + 0x10C, block)
            self.assertEqual(bool(block), "STOP SIM" in self.picture(uc, MENU))
            self.assertNotIn("STOP SIM", self.picture(uc, MENU, stop=0))
            uc.hook(0x709B0, lambda: uc.leave(eax=1))                     # controller there,
            uc.hook(0x709F0, lambda: uc.leave(eax=0x200))                 # B pressed
            uc.hook(0x70A50, lambda: uc.leave(4))
            stack = STACK - 0x300
            uc.put(stack + 0x124, MENU)
            import unicorn.x86_const as x
            uc.reg_write(x.UC_X86_REG_ESP, stack)
            uc.reg_write(x.UC_X86_REG_EBP, 1)
            uc.emu_start(0xC7BA2, 0xC7C06, count=20000)
            self.assertEqual((0xC7C06, int(not block)), (uc.flags("EIP"), uc.flags("EBP")))
        self.assertEqual(0, self.machine().get(self.m3 + 3600 + 0x10C))

    def test_the_sentences_room_is_mycareers_and_empty(self):
        """80 letters behind the bare menu; MyCareer's texts end before that menu, which it clears together with them."""
        self.assertLessEqual(self.mode.POOL2_END, 3600)
        self.assertLessEqual(3600 + 0x110, 3936)
        self.assertEqual(4096, 3936 + 2 * 80)

    def test_only_with_the_career_home(self):
        place, before, _name = rest.MENU_PICTURE
        self.assertEqual(before, XbeImage(self.career).read(place, 6))
        self.assertEqual(b"\xe9" + struct.pack("<i", self.picture_of - place - 5) + b"\x90", XbeImage(self.on).read(place, 6))
        self.assertEqual("applied", rest.status(self.on))
        at = XbeImage(self.on).offset(place)
        self.assertEqual("foreign", rest.status(self.on[:at] + before + self.on[at + 6:]))


if __name__ == "__main__":
    unittest.main()
