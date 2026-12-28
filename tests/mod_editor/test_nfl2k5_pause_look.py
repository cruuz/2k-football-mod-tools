"""USA Xbox pause CPU fixtures. Native menu tables, FONT layout and vertices."""
import os
from pathlib import Path
import struct
import subprocess
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_pause_look as look
from mod_editor.core import nfl2k5_scorebug_exact as colors
from mod_editor.core import nfl2k5_widescreen as wide
from mod_editor.core import nfl2k5_scorebug_runtime as score
import nfl2k5_scorebug_projection as projection
import nfl_outer

try:
    import unicorn
except ImportError:
    unicorn = None

GAME = Path(os.getenv("NFL2K5_GAME_DIR", ROOT / "extracted/ESPN NFL 2K5 (USA)"))
PACK = GAME / "vc_53450030/0"
XBE = GAME / "default.xbe"
PAUSE, QUIT, PLAN, OPTIONS, END, CHALLENGE, DRILL, DRILL_END = look.MENUS


def outer(index):
    archive = nfl_outer.parse_archive(PACK)
    return nfl_outer.read_entry_bytes(archive, archive.entries[index], max_size=10000000)


def with_score(raw, widescreen=True):
    if widescreen:
        raw = wide.apply(raw)[0]
    planned, _ = look.space.apply(raw, [*look.REQUESTS, *score.REQUESTS], scaleout=True)
    x, _ = score.apply(planned)
    return look.apply(x, enabled=True, widescreen=widescreen)


class Preview(projection.StaticMachine):
    def reg(self, name):
        return self.uc.reg_read(getattr(self.x, "UC_X86_REG_"+name))

    def hook(self, address, action):
        def visit(*_):
            action(self.reg("ECX"), self.reg("EDX"), self.reg("ESP"))
        self.uc.hook_add(unicorn.UC_HOOK_CODE, visit, begin=address, end=address)

    def stub(self, address, pop=0, result=0):
        self.uc.mem_write(address, b"\xb8"+struct.pack("<IBH", result, 0xc2, pop))
        self.uc.ctl_remove_cache(address, address+8)

    def __init__(self, payload, fonts):
        super().__init__(payload)
        self.record = False
        self.base = look._allocation(payload)["va"]
        self.load_fonts(fonts)
        self.menu = self.alloc(0x110)
        self.state = self.alloc(0xb00)
        self.put(self.menu+0x10c, self.state)
        self.identity(home_code="27", away_code="29")
        self.board = self.alloc(0x5000)+256
        self.put(0xa95528, self.board)
        self.put(self.board-160, 0x35525053)
        self.put(self.board-156, 16512)
        self.put(self.board-256+16512, 0x35525053)
        table = self.board+0x3f74+1024
        self.put(self.board+0x3f98, 1024)
        self.put(table, 0x35544e54)
        self.put(table+4, 32)
        self.put(table+8, 16884)
        for i, (key, item) in enumerate(projection.r.TEAM_LOGOS.items()):
            p = self.board-256+16884+i*20
            self.uc.mem_write(p, item["asset_code"].encode("utf-16le"))
            self.put(p+16, colors.plate_argb(key))
        self.put(0xa83a14, 1)
        self.put(0xa83f14, 1)
        self.hook(0x6c080, lambda *_: self.events.append("ordinary"))
        for address in (0x6bfd0, 0xfc360, 0x2ca00, 0x306a0, 0x2ca70, 0x2cbe0,
                        0x2c8810, 0x1287d0, 0x128b20, 0x10ef30, 0x627c0, 0x627e0, 0x129040, 0x3577a0):
            self.stub(address)
        for address in (0x10ecf0, 0x10ef00, 0xce950, 0x849d0, 0x122dd0):
            self.stub(address, result=1)
        self.stub(0x449e0, 4, 0x112233)
        template = bytes(self.uc.mem_read(0x4e60c0,128))
        self.hook(0x306a0, lambda c,d,s: self.uc.mem_write(c,template))
        self.stub(0x2cb50, 12)
        self.stub(0x2cb90, 8)
        self.stub(0x2d2a0, 12)
        self.hook(0x449e0, lambda c,d,s: self.logos.append((self.read_string(c),self.read_string(self.get(s+4)))))
        self.hook(0x6bfd0, lambda *_: self.events.append("backdrop"))
        self.hook(0xfc360, lambda *_: self.events.append(("score", self.get(0xa95524))))
        self.hook(0xf1c70, self.label)
        self.hook(0x2d2a0, self.primitive)
        self.hook(0x2ca70, self.vertex)
        self.hook(0x2cbe0, self.ink)
        self.hook(0x2cb50, self.logo_vertex)
        self.clear()

    def clear(self):
        self.materials, self.logo_colors = [], []
        self.events, self.words, self.boxes, self.crest, self.logos = [], [], [], [], []

    def label(self, c, d, sp):
        self.words.append((self.read_string(d), self.fonts[self.get(c)].slot, self.get(c+32),
                           self.floats(self.get(c+96), 16), []))

    def primitive(self, c, d, sp):
        if self.get(sp+4)==8 and not self.get(sp+12):
            mat = self.get(sp+8)
            # Texture handle and optional shader override (zero uses the HUD default).
            self.materials.append((self.get(mat+48), self.get(mat+16)))
        self.solid = self.get(sp+4) == 6 and not self.get(sp+12)
        if self.solid:
            self.boxes.append([])
        self.matrix = self.floats(self.get(sp+12), 16) if self.get(sp+12) else None

    def logo_vertex(self, c, d, sp):
        self.crest.append(self.floats(sp+4, 3))
        self.logo_colors.append(self.color)

    def ink(self, c, d, sp):
        self.color = c

    def vertex(self, c, d, sp):
        v = self.floats(c, 3)+[1]
        if self.solid:
            self.boxes[-1].append((v[0], v[1], self.color))
        else:
            a = self.matrix
            self.words[-1][-1].append(tuple(sum(v[j]*a[j*4+i] for j in range(4)) for i in range(2)))

    def setup(self, desc=PAUSE, mode=4, pad=0, club=1, focus=0, online=False,
              challenges=2, timeouts=3, situation=0):
        self.clear()
        self.put(self.menu, END if desc == END else PAUSE)
        self.put(self.menu+4, {OPTIONS:8, QUIT:12, PLAN:7, look.AUDIBLES:7, look.DEPTH:7, CHALLENGE:3}.get(desc,0))
        depth = int(desc not in (PAUSE, END))
        self.put(self.menu+0x100, depth)
        self.put(self.menu+8*depth, desc)
        self.put(self.state+0x594, pad)
        self.put(0xb35058, pad)
        self.put(0xe5fe88+28*pad, club)
        stats = self.home if club == 1 else self.away
        self.put(stats+4, timeouts)
        self.put(stats+8, challenges)
        self.put(0xe5ff80, mode)
        self.put(0xe6014c, situation)
        for address in (0x128c60, 0x128c70):
            self.stub(address, result=int(online))
        for address in (0x14d190, 0x122df0, 0x6ef30):
            self.stub(address, result=int(mode > 2 if address != 0x122df0 else mode != 1))
        self.run(0x14ff80, ecx=self.menu)
        if desc == PAUSE:
            self.run(0x6f070, ecx=self.menu)
        if desc == QUIT:
            self.run(0x6ead0, ecx=self.menu)
        if desc == PLAN:
            self.run(0x2c7e90, ecx=self.menu)
        self.put(self.menu+8*depth+4, focus)
        self.rows = [self.state+16+44*i for i in range(self.get(self.state+8))]

    def settings(self, index, focus=0, pad=0):
        # Execute the real 34h-stride walker, filters, allocation sizes,
        # column binding and cursor movement. Supply scratch for the game's
        # existing cell allocations. Skip the old layout width measurement.
        if not hasattr(self, "grid"):
            self.grid = self.state+0x65c
            for address in (0x38fb0, 0x1701a0, 0x1707f0, 0x14d390, 0x2498a0,
                            0xf3970, 0x2c6650, 0x64bf0):
                self.stub(address)
            self.stub(0x64be0, result=1)
            self.uc.mem_write(0x48700, b"\xc3")
            self.hook(0x48700, lambda c,d,s: self.uc.reg_write(self.x.UC_X86_REG_EAX, self.alloc(d)))
            self.hook(0x2c6650, lambda *_: self.events.append("camera preview"))
        self.setup(OPTIONS if index < len(look.SETTINGS) else PLAN, pad=pad, club=pad+1)
        desc = (self.get(look.SETTINGS[index][0]) if index < len(look.SETTINGS)
                else look.AUTO_SUB[index-len(look.SETTINGS)])
        self.put(self.menu+256, 2)
        self.put(self.menu+16, desc)
        self.put(self.menu+20, 0)
        self.put(self.state+0x658, 0)
        self.run(0x27c4d0, ecx=self.menu)
        self.rows = [self.get(self.get(self.get(self.grid+0x3c)+4*i)+40)
                     for i in range(self.get(self.grid+0xa4))]
        for _ in range(focus):
            self.run(0x170420, ecx=self.grid)
        return desc

    def draw(self):
        for event in (7, 8):
            self.run(0x6e4e0, (event,), ecx=self.menu, edx=0, limit=1000000)

    def question(self, message, answers=0x504324, selected=0):
        q = self.alloc(80)
        self.put(q+12, self.string(message))
        self.put(q+16, answers)
        self.put(q+20, selected)
        frame = self.alloc(32)
        self.put(frame+0x1c, self.menu)
        self.run(self.base+look.LABELS["q_draw"], (0,), ecx=q, ebp=frame, limit=1000000)

    def column(self, right=False):
        return [w for w in self.words if w[1]==7 and .49<w[3][5]<.51
                and (w[3][12]>225)==right]

    def selected(self):
        return next(b for b in self.boxes if b[0][2]==0xfffafafa)


    def confirm(self, message, answers, pad, key=0x10, down=True, cancel=1, native=False):
        # Drive the private copy through a draw and a real controller poll.
        # Stub the OS clock, scene, audio, and the superseded layout measure.
        for address in (0x14dd70, 0x14d4c0, 0x89da0, 0x654e0, 0x38f50, 0x70870, 0x1311c0,
                        0x131170, 0x131280, 0x6b7f0, 0x28f70, 0x69180, 0x2ac80,
                        0x1776a0, 0x176dd0, 0x27ca0, 0x14d390):
            self.stub(address)
        for address in (0x74730, 0x177e30, 0x68f80, 0x176dc0, 0xf6420, 0x124050,
                        0x8d250, 0x280c0, 0x12b520):
            self.stub(address, 4)
        self.stub(0x12dc80, 4, 1)
        self.stub(0x38650, 24)
        self.uc.mem_write(0x74680, b"\xd9\xe8\xc3")
        self.uc.mem_write(0x27980, bytes.fromhex("d90574674f00c3"))
        self.uc.mem_write(0x14d3f0, bytes.fromhex("31c031d2c3"))
        self.uc.mem_write(0x6e6e0, bytes.fromhex("6a0731d2e8")+struct.pack("<i", 0x6e4e0-0x6e6e9)+b"\xc3")
        port = 0xb37a70+pad*0x244
        self.put(port, 1)
        self.put(port+8, 0)
        self.put(port+12, 0x2000000 if down else 0)
        self.hook(0x27ca0, lambda *_: (self.put(port+8, key), self.put(port+12, 0)))
        self.run(0x14e440 if native else self.base+look.LABELS["confirm"], (answers, 0, self.menu, cancel, pad, 0),
                 ecx=0xe3c040, edx=message if isinstance(message, int) else self.string(message), limit=1500000)
        return self.reg("EAX")


def sibling(name):
    # The clean job base predates the two look branches. Use the installed
    # module after integration, or read the named job ref without checkout.
    from importlib import import_module
    module = "mod_editor.core.nfl2k5_"+name+"_look"
    if (ROOT / (module.replace(".", "/")+".py")).exists():
        return import_module(module)
    ref = "job/b81-"+name+"-look:"+module.replace(".", "/")+".py"
    result = subprocess.run(["git", "show", ref], cwd=ROOT, capture_output=True)
    if result.returncode:
        raise unittest.SkipTest("missing "+ref)
    mod = types.ModuleType(module)
    mod.__package__ = "mod_editor.core"
    exec(compile(result.stdout, ref, "exec"), mod.__dict__)
    return mod


@unittest.skipUnless(XBE.exists() and PACK.exists() and unicorn, "USA Xbox files and Unicorn required")
class Pause(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = XBE.read_bytes()
        cls.fonts = projection.read_fonts(PACK)
        cls.game = outer(346)
        cls.standard = look.apply(cls.raw, enabled=True, widescreen=False)
        cls.wide = with_score(cls.raw)
        cls.narrow = with_score(cls.raw, False)

    def test_composition(self):
        audible, playcall = sibling("audible"), sibling("playcall")
        owners = [audible.REQUEST, playcall.REQUEST, look.REQUEST, *score.REQUESTS]
        planned, _ = look.space.apply(self.raw, owners, scaleout=True)
        results = []
        for order in ((look, audible, playcall), (playcall, audible, look)):
            x, data = planned, self.game
            if order[0] == look:
                x, data = look.apply(x, data, enabled=True)
                self.assertIs(data, self.game)
            x, _ = score.apply(x)
            for owner in order:
                x, data = owner.apply(x, data, enabled=True)
            for owner in order:
                self.assertTrue(owner.verify(x, data))
            self.assertEqual(score.status(x), "applied")
            results.append((x, data))
        self.assertEqual(results[0], results[1])

    def test_off_foreign_and_exact_edit_boundary(self):
        self.assertEqual(look.status(self.raw), "retail")
        self.assertIs(look.apply(self.raw), self.raw)
        self.assertIs(look.apply(self.standard, enabled=True, widescreen=False), self.standard)
        self.assertTrue(look.verify(self.wide, widescreen=True))
        self.assertEqual(look.status(self.standard, widescreen=True), "foreign")
        with self.assertRaises(ValueError):
            look.apply(self.standard, enabled=True)
        row = look._allocation(self.standard)
        damaged = bytearray(self.standard)
        damaged[row["raw"]+33] ^= 8
        with self.assertRaises(ValueError):
            look.verify(bytes(damaged))
        planned, _ = look.space.apply(self.raw, look.REQUESTS, scaleout=True)
        self.assertEqual([(r["owner"], r["kind"]) for r in look.space.layout(planned)["allocations"] if r["owner"] == look.OWNER],
                         [(look.OWNER, "code")])
        # Independently enumerate the only allowed non-allocator bytes.
        # Compare every other byte of every section, including all FE
        # descriptors and the complete shared N, O, S and Q implementations.
        patches = {a:4 for a in (0x4e9080, 0x4e8d78, 0x503f64, 0x5038d0, 0x4e89e4,
                                  0x503730, 0x503764, 0x503798, 0x5037cc, 0x5036c8,
                                  0x503694, 0x503a5c, 0x503be4, 0x5181b8, 0x532ef4, 0x4e9364,
                                  0x52dc28, 0x50984c, 0x509a0c)}
        patches.update({a:5 for a in (0x6ec4a, 0x6ecb4, 0x6f004, 0x14f579, 0x14d02c,
                                      0x14d155, 0x6ec06, 0x10e644)})
        img = look.XbeImage(planned)
        actual = bytearray(self.standard)
        for va, size in patches.items():
            start = img.offset(va, size)
            actual[start:start+size] = img.read(va, size)
        actual[row["raw"]:row["raw"]+row["size"]] = b"\xcc"*row["size"]
        # The allocator also replaces the 32-byte code seal.
        at = look.space.SCALE_DIRECTORY + 12
        actual[at:at+32] = planned[at:at+32]
        self.assertTrue(actual[4096:] == planned[4096:])
        self.assertIs(look.apply(self.raw, self.game, enabled=True)[1], self.game)

    def test_career(self):
        from mod_editor.core import nfl2k5_my_career_mode as career
        planned, _ = look.space.apply(self.raw, [*look.REQUESTS, *career.REQUESTS], scaleout=True)
        x, _ = career.apply(planned)
        x = look.apply(x, enabled=True)
        other, _ = career.apply(look.apply(planned, enabled=True))
        self.assertEqual(career.status(x), "applied")
        self.assertTrue(look.verify(other))
        self.assertTrue(x == other)
        m = Preview(x, self.fonts)
        self.addCleanup(m.close)
        for desc in (PAUSE, QUIT, PLAN, OPTIONS):
            m.setup(desc, mode=5)
            m.draw()
            labels = [w for w in m.column(desc!=PAUSE) if w[3][12]<300
                      and (desc!=PAUSE or w[3][12]<100)]
            self.assertEqual(len(labels), sum(not m.get(r+8) for r in m.rows))
            self.assertLess(max(y*2+32 for box in m.boxes for x,y,c in box),815)

        speed = career.legacy.allocations(x)[1]["va"]+2716
        m.setup(QUIT, mode=5)
        m.put(speed, 1)
        self.assertEqual(m.confirm(m.read_string(0xe62778), 0x504324, 0), 2)
        self.assertEqual(m.get(speed), 0)

    def test_end_of_game(self):
        """After the whistle the same list opens as "End Of Game": our frame, its own rows, the statistics beside it."""
        for payload in (self.narrow, self.wide):
            m = Preview(payload, self.fonts)
            self.addCleanup(m.close)
            home, away = m.alloc(0x300), m.alloc(0x300)
            m.run(0xca7b0, (0xb30a58, away), ecx=0xb30864, edx=home)
            m.put(0xe53800, -1)
            m.setup(END)
            before = m.uc.mem_read(m.state, 0xb00)
            m.draw()
            self.assertEqual(m.uc.mem_read(m.state, 0xb00), before)
            self.assertNotIn("ordinary", m.events)
            names = [m.read_string(m.get(r+40)).upper() for r in m.rows if not m.get(r+8)]
            self.assertIn("GAMECAST STATS", names)
            self.assertEqual([w[0] for w in m.column()], names)
            self.assertIn("END OF GAME", [w[0].upper() for w in m.words])
            self.assertIn("TOTAL YARDS", [w[0] for w in m.words])
            self.assertNotIn("RESUME", [w[0] for w in m.words])

    def test_final_score(self):
        """The first line after the whistle is the final score, also when the rest was simulated."""
        for payload in (self.narrow, self.wide):
            m = Preview(payload, self.fonts)
            self.addCleanup(m.close)
            home, away = m.alloc(0x300), m.alloc(0x300)
            m.run(0xca7b0, (0xb30a58, away), ecx=0xb30864, edx=home)
            m.put(0xe53800, -1)
            live = m.get(0xe5fc28), m.get(0xe5fc68)

            def page(home_points, away_points, simulated, desc=END):
                for record, points in ((home, home_points), (away, away_points)):
                    m.uc.mem_write(record+0x254, struct.pack("<5I", *points))
                for word, points in zip(live, (home_points, away_points)):
                    m.put(word, 0 if simulated else sum(points))
                m.put(0xa83a20, int(simulated))
                m.setup(desc)
                before = bytes(m.uc.mem_read(m.state, 0xb00))
                m.draw()
                self.assertEqual(bytes(m.uc.mem_read(m.state, 0xb00)), before)
                self.assertNotIn("ordinary", m.events)
                self.assertIn("backdrop", m.events)
                return [w[0] for w in m.words], any(e[0] == "score" for e in m.events if isinstance(e, tuple))

            def head(words):
                at = words.index("TOTAL YARDS")
                return words[at-3:at]

            # Every whole number of the head, away on the left like its logo.
            for simulated in (False, True):
                words, bar = page((7, 7, 0, 0, 0), (10, 7, 21, 3, 0), simulated)
                self.assertEqual(head(words), ["41", "14", "FINAL"])
                self.assertNotIn("TEAM STATS", words)
                # The bar's live score stops where play stopped: shown for a played game only.
                self.assertEqual(bar, not simulated)
                self.assertEqual([side for side, _ in m.logos[-2:]], ["AWAY", "HOME"])
                numbers = [w for w in m.words if w[0] in ("41", "14")]
                self.assertLess(numbers[0][3][12], numbers[1][3][12])
                self.assertGreater(numbers[0][3][5], 1.1)
                self.assertEqual(head(page((3, 0, 7, 0, 6), (0, 3, 0, 7, 0), simulated)[0]), ["10", "16", "FINAL/OT"])
                self.assertEqual(head(page((3, 0, 7, 0, 0), (0, 3, 0, 7, 0), simulated)[0]), ["10", "10", "FINAL/OT"])
                self.assertEqual(head(page((0, 0, 0, 0, 0), (35, 30, 35, 7, 0), simulated)[0]), ["107", "0", "FINAL"])
            # The pause page of a running game keeps its heading and its bar.
            words, bar = page((7, 0, 0, 0, 0), (3, 0, 0, 0, 0), False, PAUSE)
            self.assertIn("TEAM STATS", words)
            self.assertNotIn("FINAL", words)
            self.assertTrue(bar)

    def test_challenge_reasons(self):
        """The seven reasons stand in full beside the pause list, one of them chosen; nothing is cut or squeezed."""
        reasons = ["BALL SPOT ERROR", "STEPPED OUT OF BOUNDS", "CATCH IN/OUT OF BOUNDS", "INCOMPLETE PASS NOT FUMBLE",
                   "LEGAL/ILLEGAL FORWARD PASS", "HIT WHILE ARM WAS MOVING FORWARD", "BALL PASSED BACKWARDS"]
        for payload in (self.narrow, self.wide):
            m = Preview(payload, self.fonts)
            self.addCleanup(m.close)
            for focus in range(7):
                m.setup(CHALLENGE, focus=focus, challenges=2)
                before = m.uc.mem_read(m.state, 0xb00)
                m.draw()
                self.assertEqual(m.uc.mem_read(m.state, 0xb00), before)
                self.assertEqual(m.events, ["backdrop", ("score", 1)])
                self.assertEqual(m.words[0][0], "CHALLENGE")
                self.assertEqual(m.logos, [("HOME", "logo")])
                right = m.column(True)
                self.assertEqual([w[0] for w in right], reasons)
                self.assertEqual([w[2] for w in right], [0xff0e0e10 if i == focus else 0xfffcfcfc for i in range(7)])
                for w in right:
                    self.assertAlmostEqual(w[3][0]/w[3][5], .78, places=5, msg=w[0])      # full width of the letters
                self.assertIn("CHALLENGE", [w[0] for w in m.column() if w[2] == 0xfffcfcfc])
                foot = m.words[-4:]
                self.assertEqual([w[0] for w in foot], ["|CROSS|", "CHALLENGE", "|CIRCLE|", "BACK"])
                spans = [(min(x for x, y in w[4]), max(x for x, y in w[4])) for w in foot]
                self.assertTrue(all(a[1]+2 < b[0] for a, b in zip(spans, spans[1:])), spans)
                self.assertEqual(m.selected()[0][1], 142.5+21*focus)

    def test_basic_training(self):
        """Basic Training pauses on its own page, on top of the pause list or in its place. No back row there."""
        for payload in (self.narrow, self.wide):
            m = Preview(payload, self.fonts)
            self.addCleanup(m.close)
            for desc, names, under in ((DRILL, ["RESUME", "RESTART", "TUTORIAL MENU", "QUIT"], True),
                                       (DRILL_END, ["TUTORIAL MENU", "QUIT"], True),
                                       (DRILL_END, ["TUTORIAL MENU", "QUIT"], False)):
                for focus in range(len(names)):
                    m.setup(desc, mode=3, focus=focus)
                    if not under:
                        m.put(m.menu, 0x4e7ec0)
                    before = m.uc.mem_read(m.state, 0xb00)
                    m.run(m.get(desc+8), ecx=m.menu, edx=7, limit=1000000)
                    m.run(m.get(desc+8), ecx=m.menu, edx=8, limit=1000000)
                    self.assertEqual(m.uc.mem_read(m.state, 0xb00), before)
                    self.assertNotIn("ordinary", m.events)
                    self.assertEqual(m.words[0][0], "BASIC TRAINING")
                    self.assertGreater(m.words[0][3][0]/m.words[0][3][5], .6)
                    self.assertEqual([w[0] for w in m.column()], names)
                    self.assertEqual([w[0] for w in m.words[-2:]], ["|CROSS|", "SELECT"])
                    self.assertEqual(m.selected()[0][1], 142.5+21*focus)
                    self.assertNotIn("TEAM STATS", [w[0] for w in m.words])
                    left = 10 if payload is self.wide else 44
                    self.assertEqual(max(x for x, y, c in m.boxes[0]), left+206.5)
                    for word, *_, vertices in m.words:
                        self.assertTrue(all(left <= x <= left+206.5 for x, y in vertices), word)

    def test_native_rows(self):
        for payload in (self.narrow, self.wide):
            m = Preview(payload, self.fonts)
            self.addCleanup(m.close)
            cases = [(PAUSE, mode, online) for mode in range(9) for online in (False, True)]
            cases += [(QUIT, mode, online) for mode in (4, 5, 6, 7, 8) for online in (False, True)]
            cases += [(d, 4, online) for d in (PLAN, OPTIONS) for online in (False, True)]
            seen = set()
            for i, (desc, mode, online) in enumerate(cases):
                pad = i % 2
                m.setup(desc, mode, pad, pad+1, online=online, challenges=i%3,
                        timeouts=i%4, situation=int(mode==8 and online))
                visible = [(j, r) for j, r in enumerate(m.rows) if not m.get(r+8)]
                seen.update(m.read_string(m.get(r+40)) for j,r in visible)
                focus = next(j for j,r in reversed(visible) if not m.get(r+12))
                m.put(m.menu+8*m.get(m.menu+256)+4, focus)
                before = m.uc.mem_read(m.state, 0xb00)
                m.draw()
                self.assertEqual(m.uc.mem_read(m.state, 0xb00), before)
                self.assertEqual([w[0] for w in m.words if w[0].startswith("PLAYER") and "/" not in w[0]],
                                 ["PLAYER 2"] if pad else [])
                self.assertEqual(m.logos, [("AWAY" if pad else "HOME", "logo")])
                self.assertEqual([r[0] for r in m.words[-4:]],
                                 ["|CROSS|","SELECT","|CIRCLE|","RESUME" if desc==PAUSE else "BACK"])
                self.assertAlmostEqual(m.words[0][3][0]/m.words[0][3][5], .78, places=6)
                if desc==PAUSE and mode<=2:
                    visible=[(j,r) for j,r in visible if j not in (2,3,4,5) or not m.get(r+12)]
                words=m.column(desc!=PAUSE)
                labels=[w for w in words if w[3][12]<(300 if desc!=PAUSE else 100)]
                # The last enabled item is focused, so long menus show the tail.
                visible = visible[-10:]
                self.assertEqual(len(labels), len(visible))
                top=min(y for x,y,c in m.boxes[0])
                for idx, ((j,r), (word,font,color,matrix,vertices)) in enumerate(zip(visible,labels)):
                    label = m.read_string(m.get(r+40)).upper()
                    if label=="CAMERA SELECTION": label="CAMERA"
                    self.assertEqual(word, "CHALLENGE" if "CHALLENGE" in label else label)
                    self.assertEqual(color, 0xff7a7f87 if m.get(r+12) else 0xff0e0e10 if j==focus else 0xfffcfcfc)
                    center = 152+21*idx
                    # FONT 7's Q descends about 3.2 font units below the cap line.
                    ink = 18.6 if word=="QUIT" else 17
                    self.assertAlmostEqual(matrix[13]+ink*matrix[5],center,places=4)
                left = 10 if payload is self.wide else 44
                right = left+206.5 if desc==PAUSE and mode<=2 else 640-left
                parent_rows = sum(w[3][12]<100 for w in m.column())
                bottom = 707 + 42*(max(8, parent_rows, len(visible))-8)
                self.assertEqual(max(y*2+32 for box in m.boxes for x,y,c in box),bottom)
                for word,*_,vertices in m.words:
                    self.assertTrue(vertices,word)
                    self.assertTrue(all(left <= x <= right and top <= y and 2*y+32 <= bottom for x,y in vertices),word)
                self.assertFalse(any(v[2]==0xffffed00 for b in m.boxes for v in b))
                self.assertEqual(m.selected()[0][1],142.5+21*[j for j,r in visible].index(focus))
                self.assertEqual(m.events, ["backdrop", ("score", 1)])
                if desc == PAUSE:
                    self.assertEqual(m.get(0xa95524), 0)
                    self.assertEqual([w[0] for w in words if w[3][12]>100],
                                     [str(i%4 if j==2 else i%3) for j,r in visible
                                      if j in (2,3,4,5) and not m.get(r+12)])
                else:
                    self.assertTrue(any(b[0][2]==0xff3a3e45 for b in m.boxes))
                    if desc==OPTIONS:
                        for word in ("STANDARD","ROOKIE"):
                            self.assertIn(word,[w[0] for w in words])
            self.assertTrue({"Situation", "Scrimmage", "ESPN Messaging", "Online Options",
                             "Players/Friends", "Simulate To End", "Sign Out", "Rematch"} <= seen, seen)

    def test_title_stays_fixed_across_pause_pages(self):
        for payload in (self.narrow, self.wide):
            m = Preview(payload, self.fonts)
            self.addCleanup(m.close)
            m.stub(0x10ecf0)  # Hide Crib Tally for the eight-row Options page.
            for desc, mode, title in ((PAUSE, 4, "PAUSED"), (OPTIONS, 4, "OPTIONS"),
                                      (QUIT, 4, "QUIT GAME"), (PAUSE, 1, "PAUSED")):
                with self.subTest(wide=payload is self.wide, title=title, mode=mode):
                    m.setup(desc, mode)
                    if desc == QUIT:
                        m.confirm(0xe62778, 0x504324, 0, down=False, cancel=0)
                    else:
                        m.draw()
                    self.assertEqual(m.words[0][0], title)
                    frame = [2*y+32 for x,y,c in m.boxes[0]]
                    self.assertEqual((min(frame), max(frame)), (254, 707))
                    matrix = m.words[0][3]
                    self.assertAlmostEqual(2*(matrix[13]+17*matrix[5])+32, 280, places=4)
                    self.assertIn(("score", 1), m.events)

    def test_controller_navigation_and_disabled_rows(self):
        m = Preview(self.wide, self.fonts)
        self.addCleanup(m.close)
        m.stub(0x2498a0)
        m.stub(0xf3970)  # LAYT resource refresh after navigation
        m.stub(0x14d390)
        m.put(0xc8e1d0, 1)
        sounds = []
        m.hook(0x14d390, lambda c,*_: sounds.append(c))
        for pad in (0,1):
            m.setup(PAUSE, mode=1, pad=pad, club=1+pad)
            m.put(m.state+0x590, 0x6edb0)
            port = 0xb37a70+pad*0x244
            m.put(port, 1)
            m.put(port+12, 0x2000000)
            def update():
                m.run(m.get(PAUSE+8), ecx=m.menu, edx=6)
            # Replay remains focusable, but A cannot open it.
            update()
            self.assertEqual(m.get(m.menu+4), 1)
            m.put(port+12, 0)
            m.put(port+8, 0x100)
            update()
            self.assertEqual(m.get(m.menu+4), 1)
            m.draw()
            self.assertEqual(m.column()[1][2], 0xff7a7f87)
            self.assertFalse({"TIMEOUT","CHALLENGE"} & {w[0] for w in m.column()})
            m.put(port+8, 0)
            m.put(port+12, 0x2000000)
            update()
            self.assertEqual(m.get(m.menu+4), 7)
        self.assertEqual(sounds, [0xe7fd3c]*4)

    def test_question_loop(self):
        for payload in (self.narrow, self.wide):
            for pad in (0,1):
                m = Preview(payload, self.fonts)
                self.addCleanup(m.close)
                for answers, text, key, down, expected in (
                    (0x504324, m.read_string(0xe62778), 0x10, False, 3),
                    (0x504324, m.read_string(0xe62870), 0x10, True, 2),
                    (0x504324, m.read_string(0xe62988), 0x10, True, 2),
                    (0x5090e8, "Tampa Bay Call Timeout? 3 Remaining", 0x10, True, 11),
                    (0x5090e8, "Call Timeout?", 0x20, False, 0xffffffff),
                    (0x5042e4, "Challenge the previous play?", 0x10, False, 10),
                    (0x5042d4, m.read_string(0xe7f398), 0x10, False, 12),
                ):
                    m.setup(PAUSE, pad=pad, club=1+pad)
                    self.assertEqual(m.confirm(text,answers,pad,key,down), expected)
                    self.assertFalse(m.get(m.state+0xa88))
                    self.assertEqual("PLAYER 2" in [w[0] for w in m.words],bool(pad))
                    self.assertEqual("".join(w[0] for w in m.words if w[2]==0xffced3da and w[0]!="PLAYER 2").replace(" ",""),
                                     "".join(text.split()))
                    self.assertLess(max(y*2+32 for box in m.boxes for x,y,c in box),815)

    def test_non_pause_routes(self):
        m = Preview(self.wide, self.fonts)
        self.addCleanup(m.close)
        m.setup(PLAN)
        m.put(m.menu, 0x4e7ec0)
        m.stub(0xf3e90, result=123)
        m.stub(0x14e440, 24, 456)
        m.run(m.get(PLAN+8), ecx=m.menu, edx=7)
        self.assertEqual(m.reg("EAX"), 123)
        m.run(m.base+look.LABELS["confirm"], (0,0,m.menu,0,0,0), ecx=0xe3c040)
        self.assertEqual(m.reg("EAX"), 456)
        self.assertFalse(m.words)
        m.setup()
        m.put(0xa95528, 0)
        m.stub(0x6b5b0, result=0xff123456)
        m.draw()
        self.assertEqual(m.events, ["ordinary", "backdrop"])

    def test_round_frame_and_new_practice_row(self):
        self.assertLessEqual(len(look.BODY), look.REQUEST[2])
        self.assertLessEqual(look.REQUEST[2], 16*1024)
        for payload in (self.narrow, self.wide):
            m = Preview(payload, self.fonts)
            self.addCleanup(m.close)
            m.setup(PAUSE, mode=1)
            # Extend the source list in fixture memory, before the game
            # walks it. No index or sentinel count is supplied to the patch.
            src = m.get(PAUSE+16)
            n = len(m.rows)
            extended = m.alloc((n+2)*52)
            m.uc.mem_write(extended, bytes(m.uc.mem_read(src, (n+1)*52)))
            m.uc.mem_write(extended+(n+1)*52, bytes(m.uc.mem_read(src+n*52, 52)))
            m.uc.mem_write(extended+n*52, bytes(m.uc.mem_read(src, 52)))
            m.put(extended+n*52+4, m.string("2-Minute Drill"))
            m.put(PAUSE+16, extended)
            m.setup(PAUSE, mode=1, focus=n)
            self.assertEqual(len(m.rows), n+1)
            m.draw()
            self.assertEqual(m.words[-5][0], "2-MINUTE DRILL")
            for q in (m.words[-4], m.words[-2]):
                self.assertAlmostEqual(q[3][0], q[3][5])
                width = q[-1][1][0]-q[-1][0][0]
                self.assertAlmostEqual(width*2*21/32, 26, delta=.25)
            self.assertLess(max(y*2+32 for box in m.boxes for x,y,c in box),815)
            self.assertFalse([b for b in m.boxes if len(b)==4 and b[1][0]-b[0][0]==9])
            for modal in (False, True):
                if modal:
                    m.clear()
                    m.question("Continue?")
                rim = next(b for b in m.boxes if len(b)==42)
                self.assertEqual(len(rim),42)
                self.assertAlmostEqual(rim[9][0]-rim[1][0], 3.5)
                self.assertAlmostEqual(rim[1][1]-rim[9][1], 3.5)
                self.assertGreater(rim[1][2]&255, rim[21][2]&255)

    def test_retail_question_selection_and_subjects(self):
        m = Preview(self.wide, self.fonts)
        self.addCleanup(m.close)
        # Capture the answer actually passed to the unmodified retail draw.
        retail = []
        m.stub(0x14dc40, 4)
        m.hook(0x14dc40, lambda c,d,s: retail.append(m.get(c+20)))
        for text, answers, title in (
            (0xe62778, 0x504324, "QUIT GAME"), (0xe62870, 0x504324, "REMATCH"),
            (0xe62988, 0x504324, "SIMULATE TO END"), (0xe71568, 0x504324, "CHEATS"),
            ("Call timeout?", 0x5090e8, "TIMEOUT"), ("Challenge?", 0x5042e4, "CHALLENGE"),
            ("Keep playing?", 0x504324, "CONFIRM"),
        ):
            for down in (False, True):
                m.setup(QUIT)
                expected = m.confirm(text, answers, 0, down=down, native=True)
                m.setup(QUIT)
                actual = m.confirm(text, answers, 0, down=down)
                self.assertEqual(actual, expected)
                self.assertEqual(m.words[0][0], title)
                lines = [w[0] for w in m.words if w[2]==0xffced3da]
                self.assertTrue(all(len(line)<=44 for line in lines))
                chosen = m.selected()
                answer = m.column(True)[retail[-1]]
                expected_name=m.read_string(m.get(answers+8*retail[-1])).upper()
                if text==0xe62778:
                    expected_name=["NO, KEEP PLAYING","YES, QUIT"][retail[-1]]
                self.assertEqual(answer[0],expected_name)
                self.assertAlmostEqual(answer[3][13]+17*answer[3][5],chosen[0][1]+9.5,places=4)

    def test_option_viewports_and_original_routes(self):
        for payload in (self.narrow, self.wide):
            m = Preview(payload, self.fonts)
            self.addCleanup(m.close)
            m.put(0xe6008c,1)
            m.put(0xe5fff0,5)
            for i, count in enumerate((6,22,15,20,7,8,4,4)):
                desc = m.settings(i, pad=i%2)
                self.assertEqual(len(m.rows), count)
                if i < len(look.SETTINGS):
                    original = look.SETTINGS[i][1]
                    self.assertEqual(m.get(original+8), 0xf3fc0)
                    self.assertEqual(m.uc.mem_read(original,8),m.uc.mem_read(desc,8))
                    self.assertEqual(m.uc.mem_read(original+12,32),m.uc.mem_read(desc+12,32))
                seen = set()
                for focus in range(count):
                    m.clear()
                    if focus:
                        m.run(0x170420,ecx=m.grid)
                    before = m.uc.mem_read(m.state,0xb00)
                    m.draw()
                    self.assertEqual(m.uc.mem_read(m.state,0xb00),before)
                    self.assertIn(("score",1),m.events)
                    self.assertEqual("camera preview" in m.events, i==4)
                    self.assertEqual(min(y*2+32 for x,y,c in m.boxes[0]),254)
                    self.assertEqual(max(y*2+32 for b in m.boxes for x,y,c in b),
                                     707 + 42*(min(10,max(8,count))-8))
                    self.assertTrue(all(0<=x<=640 for word in m.words for x,y in word[-1]))
                    labels = [w for w in m.column(True) if w[3][12]<300]
                    self.assertEqual(len(labels),min(count,10))
                    seen.update(w[0] for w in labels)
                    word = next(w for w in labels if w[2]==0xff0e0e10)
                    self.assertEqual(word[0],m.read_string(m.get(m.rows[focus]+40)).upper())
                    self.assertAlmostEqual(word[3][13]+17*word[3][5],m.selected()[0][1]+9.5,places=4)
                    if count>10 and focus in (0,count-1):
                        thumb=next(b for b in m.boxes if b[0][2]==0xffced3da)
                        self.assertAlmostEqual((max if focus else min)(y for x,y,c in thumb),
                                               351.5 if focus else 141.5,places=3)
                self.assertEqual(seen,{m.read_string(m.get(r+40)).upper() for r in m.rows})
            m.setup(look.AUDIBLES)
            m.draw()
            self.assertEqual(len(m.column(True)),3)
            desc = m.settings(0)
            m.stub(0xf3fc0,result=123)
            m.put(m.menu,0x4e7ec0)
            m.draw()
            self.assertFalse(m.words or m.boxes)
            m.put(m.menu,PAUSE)
            m.put(m.grid+0xa0,3)
            m.draw()
            self.assertFalse(m.words or m.boxes)

    def test_option_changes_and_filters(self):
        m = Preview(self.wide, self.fonts)
        self.addCleanup(m.close)
        for i in (0,1):
            desc = m.settings(i)
            m.put(m.state+0x590,0)
            m.put(0xb37a70,1)
            def press(bits):
                m.put(0xb37a7c,bits)
                m.run(m.get(desc+8),ecx=m.menu,edx=6)
            press(0x2000000)
            self.assertEqual(m.get(m.grid+0xbc),1)
            press(0x8000000)
            m.draw()
            self.assertEqual([w for w in m.words if w[3][12]>225][3][0],"NORMAL" if not i else "3%")
            self.assertAlmostEqual(m.floats(0xe600d4,1)[0] if i else m.get(0xe5ffa8),.025 if i else 1)
            press(0x4000000)
            m.put(m.rows[1]+12,1)
            press(0x8000000)
            self.assertEqual(m.get(0xe600d4 if i else 0xe5ffa8),0)
            m.clear()
            m.draw()
            self.assertEqual(m.column(True)[2][2],0xff7a7f87)
            self.assertEqual(m.column(True)[3][0],"CHALLENGES" if not i else "HUMAN PASSING")
        for i, callback, address, states in ((3,0x14c880,0xe6008c,((0,1),(1,20))),
                                              (4,0x2c6630,0xe5fff0,((0,4),(5,7)))):
            m.settings(i)
            for value, n in states:
                m.clear()
                m.put(0xc8dee0,1)
                m.put(address,value)
                m.run(callback,ecx=m.menu,limit=1000000)
                m.draw()
                self.assertEqual(m.get(m.grid+0xa4),n)
                self.assertEqual(len([w for w in m.words if w[3][12]>225 and w[3][13]<350]),2*min(n,10))

    def test_pause_depth_categories(self):
        m = Preview(self.wide, self.fonts)
        self.addCleanup(m.close)
        self.assertEqual(m.get(0x532d14+8),0xf3e90)
        team = m.alloc(0x180)
        m.put(0xc1749c,team)
        for scheme, defense in enumerate(("DEFENSE","3-4 DEFENSE")):
            m.setup(look.DEPTH)
            m.put(team+0x150,scheme)
            m.run(0x243cf0,ecx=m.menu)
            m.draw()
            self.assertEqual([w[0] for w in m.column(True)],["OFFENSE",defense,"SPECIAL TEAMS"])
            self.assertEqual(m.events,["backdrop",("score",1)])

    def test_live_team_stats_against_box_score(self):
        # Feed the native binder split yard counters, turnovers and an open
        # drive. Run the actual box-score screen formatter for each side.
        for payload in (self.narrow, self.wide):
            m = Preview(payload, self.fonts)
            self.addCleanup(m.close)
            home, away = m.alloc(0x300), m.alloc(0x300)
            m.run(0xca7b0, (0xb30a58, away), ecx=0xb30864, edx=home)
            m.put(0xe53800, -1)
            m.setup()
            m.draw()
            self.assertEqual([w[0] for w in m.words[-7:-4]], ["POSSESSION","0:00","0:00"])
            self.assertEqual(sum(w[0]=="0-0" for w in m.words), 2)
            # The only open play belongs to home, ten seconds since its
            # recorded elapsed time (900 - 790 - 100). Visitor stays at 59.
            m.put(0xe53800, 0)
            m.put(0xe53804, 1)
            m.put(0xe53874, 100<<14)
            m.put(0xe57474, 0)
            m.put(0xe6000c, 15)
            for p, passing, rushing, downs, made, tries, top, lost, picks in (
                (home,(900,145,-22),(50,3,40,2),21,7,11,357,1,2),
                (away,(-15,2,1),(1,0,2,0),1,0,2,59,0,1),
            ):
                m.uc.mem_write(p+0xe4, struct.pack("<3h", *passing))
                m.uc.mem_write(p+0x110, struct.pack("<4h", *rushing))
                for off, value in ((0x214,downs),(0x218,tries),(0x21c,made),(0x274,top)):
                    m.put(p+off,value)
                m.uc.mem_write(p+0x1b6,bytes([lost]))
                m.uc.mem_write(p+0x101,bytes([picks]))
            m.setup(pad=1, club=2)
            m.draw()
            self.assertEqual([s for s,t in m.logos],["AWAY","AWAY","HOME"])
            entries = [w[0] for w in m.words]
            entries = entries[entries.index("TEAM STATS")+1:-4]
            self.assertEqual(entries[::3],["TOTAL YARDS","PASSING","RUSHING","FIRST DOWNS",
                                           "3RD DOWN","TURNOVERS","POSSESSION"])
            for col,team in enumerate((0xb30a58,0xb30864)):
                actual = entries[1+col::3]
                expected = []
                for index in (1,2,4,0,10,9,35,37):
                    m.run(0x3636b0,ecx=team,edx=index)
                    expected.append(m.read_string(m.reg("EAX")))
                hours, minutes, seconds = map(int,expected[-1].split(":"))
                expected[-1] = f"{hours*60+minutes}:{seconds:02d}"
                expected[4:6] = ["-".join(expected[4:6])]
                self.assertEqual(actual,expected)
                self.assertEqual(actual, (["-9","-12","3","1","0-2","1","0:59"],
                                          ["1118","1023","95","21","7-11","3","6:07"])[col])
            m.put(0xe6028c,0)
            m.put(away+0x21c,3)
            m.clear()
            m.draw()
            self.assertEqual([w[0] for w in m.words if w[2]==0xffced3da and w[0]!="PLAYER 2"],
                             ["TEAM STATS","TOTAL YARDS","PASSING","RUSHING","FIRST DOWNS","TURNOVERS"])
            m.put(0xb72a58,0)
            m.clear()
            m.draw()
            self.assertNotIn("TEAM STATS", [w[0] for w in m.words])

    def test_possession_before_the_first_play_of_a_late_start(self):
        """The 2-Minute Drill, a situation and a Moment start in a later quarter. Paused before the first snap the page showed the
        three quarters that nobody played as the offense's possession: 26:00 with quarters of seven minutes."""
        for payload in (self.narrow, self.wide):
            m = Preview(payload, self.fonts)
            self.addCleanup(m.close)
            home, away, clock = m.alloc(0x300), m.alloc(0x300), m.alloc(0x40)
            m.run(0xca7b0, (0xb30a58, away), ecx=0xb30864, edx=home)

            def page(mode, situation, logged=0, left=120.0, began=0, books=(0, 0)):
                for at, value in ((0xe53800, logged), (0xe53804, logged), (0xe57474, 0), (0xe53874, began << 14), (0xe6000c, 7),
                                  (0xe602c4, 4), (0xe6028c, clock), (clock+0x10, struct.unpack("<I", struct.pack("<f", left))[0]),
                                  (away+0x274, books[0]), (home+0x274, books[1])):
                    m.put(at, value)
                m.setup(mode=mode, situation=situation)
                m.draw()
                words = [w[0] for w in m.words]
                at = words.index("POSSESSION")
                return words[at+1:at+3]
            for situation in (2, 1):                                     # the drill, the user's own situation
                self.assertEqual(page(8, situation), ["0:00", "0:00"])
            self.assertEqual(page(8, 0, books=(754, 801)), ["12:34", "13:21"])     # a Moment brings both teams' time
            # From the first logged play on, and in every other match, the game's own count stands.
            self.assertEqual(page(8, 2, logged=1, left=95.0, began=1560), ["0:00", "0:25"])
            self.assertEqual(page(4, 0), ["0:00", "26:00"])

    def test_club_contrast(self):
        def luminance(argb):
            def linear(v):
                c = (v & 255)/255
                return c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4
            return sum(linear(argb>>shift)*weight for shift,weight in
                       ((16,.2126),(8,.7152),(0,.0722)))
        m = Preview(self.wide, self.fonts)
        self.addCleanup(m.close)
        clubs = list(projection.r.TEAM_LOGOS.items())
        self.assertEqual(len(clubs),32)
        for i,(key,item) in enumerate(clubs):
            code = item["asset_code"]
            m.identity(home_code=code if i%2==0 else "29",away_code=code if i%2 else "27")
            m.setup(pad=i%2,club=1+i%2)
            m.draw()
            # Sample both ends of each vertical gradient and the fully
            # opaque end of the horizontal club fade. White words are #fcfcfc.
            header,fade,footer = m.boxes[1:4]
            tint = fade[0][2]
            self.assertEqual(tint,footer[0][2])
            for _,_,c in header+fade[::2]+footer:
                ratio=(luminance(0xfffcfcfc)+.05)/(luminance(c)+.05)
                self.assertGreaterEqual(ratio,4.5,(key,hex(c)))
            self.assertEqual(m.words[0][2],0xfffcfcfc)
            self.assertEqual(m.words[-1][2],0xfffcfcfc)

        # Non-NFL teams still use the original fallback.
        m.identity(home_code="31")
        m.put(0xa95528,0)
        for color in (0xff000000,0xffffd700):
            m.stub(0x6b5b0,result=color)
            m.setup()
            m.draw()
            tint = m.boxes[3][0][2]
            self.assertNotEqual(tint,color)
            self.assertEqual(tint,m.boxes[2][0][2])
            self.assertGreaterEqual((luminance(0xfffcfcfc)+.05)/(luminance(tint)+.05),4.5)

    def test_playcall_club_bands(self):
        # Independent snapshot of BAND_COLORS.json in drawing order.
        expected = {
            "ARI":0x97233f, "ATL":0xa71930, "BAL":0x3e288c, "BUF":0x0040a8,
            "CAR":0x00669e, "CHI":0x122852, "CIN":0xbc3c0c, "CLE":0xbe3408,
            "DAL":0x0a3a84, "DEN":0xbc3e08, "DET":0x0066a0, "GB":0x1e523c,
            "HOU":0xb0142a, "IND":0x003e84, "JAX":0x006778, "KC":0xc4162e,
            "LV":0x404246, "LAC":0x0066a4, "LAR":0x003a96, "MIA":0x007278,
            "MIN":0x522a88, "NE":0x0e3060, "NO":0x4a402c, "NYG":0x083084,
            "NYJ":0x125c42, "PHI":0x004c54, "PIT":0x2c2e32, "SEA":0x102e56,
            "SF":0xa8080c, "TB":0xc4182e, "TEN":0x245e94, "WAS":0x6c1c24,
        }
        self.assertEqual(set(expected), set(projection.r.TEAM_LOGOS))
        for payload,kind in ((self.wide,0), (self.narrow,4)):
            m = Preview(payload,self.fonts)
            self.addCleanup(m.close)
            # Deliberately disagree with every NFL color.
            for i in range(32):
                m.put(m.board-256+16884+i*20+16,0xff123456)
            for key,rgb in expected.items():
                with self.subTest(team=key,kind=kind):
                    code = projection.r.TEAM_LOGOS[key]["asset_code"]
                    m.identity(home_code=code,away_code=code,home_kind=kind,away_kind=kind)
                    m.setup(club=1 if kind==0 else 2)
                    m.draw()
                    for strip in m.boxes[2:4]:
                        self.assertEqual(strip[0][2],0xff000000|rgb)
                    self.assertEqual({c for _,_,c in m.boxes[3]}, {0xff000000|rgb})
                    self.assertEqual({c for _,_,c in m.boxes[2][::2]}, {0xff000000|rgb})
                    self.assertEqual({c for _,_,c in m.boxes[2][1::2]}, {rgb})

    def test_original_logo_colors(self):
        m = Preview(self.wide,self.fonts)
        self.addCleanup(m.close)

        def check_logos(*sides):
            self.assertEqual(m.logos, [(side, "logo") for side in sides])
            self.assertEqual(m.materials, [(0x112233, 0)] * len(sides))
            self.assertEqual(m.logo_colors, [0xffffffff] * (4 * len(sides)))

        for key,item in projection.r.TEAM_LOGOS.items():
            for side,kind in ((1,0),(2,4)):
                with self.subTest(team=key,side=side):
                    code = item["asset_code"]
                    m.identity(home_code=code if side==1 else "18", home_kind=kind,
                               away_code=code if side==2 else "19", away_kind=kind)
                    m.setup(club=side,mode=1)
                    m.draw()
                    check_logos("HOME" if side == 1 else "AWAY")
        m.identity(home_code="27",away_code="29")
        home,away = m.alloc(0x300),m.alloc(0x300)
        m.run(0xca7b0,(0xb30a58,away),ecx=0xb30864,edx=home)
        m.put(0xe53800,-1)
        m.setup()
        m.draw()
        check_logos("HOME", "AWAY", "HOME")

    def test_band_table_limits_and_fallback_logo(self):
        self.assertEqual(look.REQUEST[2],12288)
        self.assertLessEqual(len(look.BODY),look.REQUEST[2])
        m = Preview(self.narrow,self.fonts)
        self.addCleanup(m.close)
        m.stub(0x6b5b0,result=0xff315273)
        m.put(0xa95528,0)
        for code,kind in [(str(i),0) for i in range(31,37)]+[("19",1),("99",4),("0/",0)]:
            m.identity(away_code=code,away_kind=kind)
            m.setup(club=2)
            m.draw()
            self.assertEqual({c for _,_,c in m.boxes[3]}, {0xff315273})
            self.assertEqual(m.materials, [(0x112233, 0)])

    def test_other_club_band_sources(self):
        m = Preview(self.wide,self.fonts)
        self.addCleanup(m.close)
        m.stub(0x6b5b0,result=0xff315273)
        # First scorebar entry represents an extra club, then a non-NFL
        # team sharing Tampa's two-digit code. Neither may use the table.
        p = m.board-256+16884
        for code,kind in (("31",0),("36",4),("27",1),("1:",0),("38",0)):
            m.identity(home_code=code,home_kind=kind)
            m.uc.mem_write(p,code.encode("utf-16le"))
            m.put(p+4,0 if kind==4 else kind)
            m.put(p+16,0xff123456)
            for scene,expected in ((m.board,0xff123456),(0,0xff315273)):
                m.put(0xa95528,scene)
                m.setup()
                m.draw()
                self.assertEqual(m.boxes[2][0][2],expected)
                self.assertEqual(m.boxes[3][0][2],expected)

    def test_parent_survives_child_and_practice_expands(self):
        m = Preview(self.wide, self.fonts)
        self.addCleanup(m.close)
        for mode in (1,4):
            m.setup(PAUSE, mode=mode, focus=8)
            m.draw()
            expected = [w[0] for w in m.column()]
            self.assertEqual(max(x for x,y,c in m.boxes[0]),216.5 if mode==1 else 630)
            m.setup(OPTIONS, mode=mode, focus=5)
            m.put(0xe5fff0,0)
            m.put(0xe5ff84,4)
            m.put(0xa9c220,0x123456)
            m.uc.mem_write(0x122dd0,bytes.fromhex("890d20c2a900c3"))
            m.uc.ctl_remove_cache(0x122dd0,0x122dd8)
            m.draw()
            self.assertEqual(m.get(0xa9c220),0x123456)
            self.assertEqual(max(x for x,y,c in m.boxes[0]),630)
            self.assertEqual([w[0] for w in m.column()],expected)
            self.assertEqual([w[0] for w in m.column() if w[2]==0xfffcfcfc],["OPTIONS"])
            self.assertIn("STANDARD",[w[0] for w in m.column(True)])
            self.assertEqual([w[0] for w in m.column(True) if w[2]==0xff0e0e10],
                             ["DIFFICULTY","CUSTOM"])


if __name__ == "__main__":
    unittest.main()
