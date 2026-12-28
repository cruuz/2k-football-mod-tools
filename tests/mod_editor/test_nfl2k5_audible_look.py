"""Run the actual installed at-line loop, scene setup, transforms and FONT measurements."""
import os
import re
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_audible_look as look
import nfl2k5_scorebug_projection as projection
import nfl_outer

try:
    import unicorn
except ImportError:
    unicorn = None

GAME = Path(os.environ.get("NFL2K5_GAME_DIR", ROOT / "extracted" / "ESPN NFL 2K5 (USA)"))
PACK = GAME / "vc_53450030" / "0"
XBE = GAME / "default.xbe"
REC = 0xba3178
TEAMS = (0xe5fc20, 0xe5fc60)
TAGS = (((342, 25, 14), "BLITZ"), ((342, 25, 21), "MAN"), ((342, 26, 21), "ZONE"), ((342, 25, 8), "BLITZ"))     # real plays
BUTTONS = ("|SQUARE|", "|CROSS|", "|CIRCLE|", "|M_PREVPAGE|", "|M_NEXTPAGE|")


def outer(index):
    archive = nfl_outer.parse_archive(PACK)
    return nfl_outer.read_entry_bytes(archive, archive.entries[index], max_size=10000000)


class Preview(projection.StaticMachine):
    """GPU commands, book lookup and personnel are fixture boundaries."""

    def reg(self, name):
        return self.uc.reg_read(getattr(self.x, "UC_X86_REG_"+name))

    def stub(self, address, pop=0, result=None, action=None):
        code = b"" if result is None else b"\xb8"+struct.pack("<I", result)
        self.uc.mem_write(address, code+struct.pack("<BH", 0xc2, pop))

        if action:
            def visit(*_):
                action(self.reg("ECX"), self.reg("EDX"), self.reg("ESP"))
            self.uc.hook_add(unicorn.UC_HOOK_CODE, visit, begin=address, end=address)

    def __init__(self, payload, data, fonts, *, real=False):
        super().__init__(payload)
        self.record = False
        self.base = look._allocation(payload)["va"]
        self.load_fonts(fonts)
        self.scene = self.alloc(len(data))
        self.uc.mem_write(self.scene, data)
        self.run(0x2f140, ecx=self.scene+256)
        self.run(0x43e30, (0,), ecx=self.scene, edx=0, limit=500000)
        self.stub(0x449e0, 4, self.scene+256)
        self.stub(0x6a910, 4)
        self.run(self.base+look.LABELS["init"])
        self.run(0x2f010, (0x3f800000,), ecx=self.scene+256)
        self.player = self.alloc(128)
        self.put(self.player+20, self.string("Irving"))
        self.put(self.player+32, 7 << 3)
        self.men = [self.player]*11
        self.ball = self.alloc(128)
        self.put(0xe602ec, self.ball)
        self.put(self.ball+4, 3)
        self.float(self.ball+40, 457.2)
        self.plays = []
        self.triples = []
        self.clubs = []
        for side, team in enumerate(TEAMS):
            self.put(0xe60280+4*side, team)
            context = self.alloc(512)
            self.put(team+12, context)
            self.put(team+8, context)
            self.put(context+12, self.ball)
            club = self.alloc(512)
            self.put(team+28, club)
            self.clubs.append(club)
            self.put(club+0x10c, self.string(("27", "29")[side]))
            play = self.alloc(128)
            self.plays.append(play)
            triple = self.alloc(12)
            self.triples.append(triple)
            self.put(triple, play)
            self.put(triple+4, play)
            self.put(context+4, play)
            self.put(triple+8, self.alloc(256))
        self.stub(0xfefa0, action=self.resolve)
        self.stub(0x18a5d0, 24, action=lambda c, d, sp: self.uc.mem_write(
            self.get(sp+8), struct.pack("<11I", *self.men)))
        if not real:
            self.stub(0x1a8de0, result=0)
            self.stub(0x163c00, 8, 0)
        self.stub(0x165760)
        # The mark of a club: material and club as the panel hands them over.
        self.stub(0x1c0f20, 4, action=lambda c, d, sp: self.marks.append((self.get(sp+4), self.get(c+20), self.get(c+64), d)))
        self.stub(0x21860, action=lambda c, d, sp: self.nodes.append(c))
        # Run F1C70 and the FONT glyph walk. Stop at GPU submission.
        self.uc.hook_add(unicorn.UC_HOOK_CODE, lambda *_: self.text(
            self.reg("ECX"), self.reg("EDX"), self.reg("ESP")), begin=0xf1c70, end=0xf1c70)
        self.stub(0x2cb90, 8)
        self.stub(0x2ca70, action=self.glyph)
        self.stub(0x2d2a0, 12, action=self.primitive)
        self.stub(0x6bbe0, 20, action=lambda c, d, sp: self.boxes.append((c, *self.floats(sp+4, 5))))
        self.stub(0x2ad80, action=self.camera)
        if real:
            # Native camera setup, projection and primary/flip lookups.
            self.put(0xbe4e20, 0x521078)
            self.put(0xa6a9d0, 720)
            self.put(0xa6a9d4, 480)
            self.float(self.ball+28, 1)
            for va in (0x28110, 0x627c0, 0x37290):
                self.stub(va, result=0)
            self.uc.hook_add(unicorn.UC_HOOK_CODE, lambda *_: self.views.append(
                self.floats(self.reg("EDX"), 8)), begin=0x2bb00, end=0x2bb00)
        else:
            self.stub(0x2bb00, action=lambda c, d, sp: self.views.append(self.floats(d, 8)))
            self.stub(0x2ac80)
            self.stub(0x144360, 20)
        for addr, pop in ((0x66950, 0), (0x306a0, 0), (0x2ca00, 0), (0x182700, 32), (0x181010, 24)):
            self.stub(addr, pop)
        self.stub(0x2cbe0, action=self.ink)
        self.stub(0x2cb50, 12, action=self.point)
        self.select(0, 0, 3, 0x400240e, "90 H Speed Out")
        self.select(1, 1, 5, 0x890645, "All Blitz 0")

    def linked(self, side, entry, fi, li, slot=0):
        """Load the authored formation, category and eleven relocation chains."""
        from mod_editor.core import nfl2k5_play_library as lib, nfl2k5_playbook_inspector as books
        raw = outer(entry)
        book = books.parse_playbook_resource(raw)
        form = book.formations[fi]
        pi = next(link.play_index for link in form.play_links if link.link_index == li)
        body = raw[32:]
        fo = lib.FORMATION_BASE + fi*lib.FORMATION_SIZE
        co = lib.CATEGORY_BASE + lib.formation_category(body, fi)*lib.CATEGORY_SIZE
        dest = self.get(self.triples[side]+8)
        self.uc.mem_write(dest, body[fo:fo+lib.FORMATION_SIZE])
        self.put(dest, self.string(form.name))
        cat = self.alloc(lib.CATEGORY_SIZE)
        self.uc.mem_write(cat, body[co:co+lib.CATEGORY_SIZE])
        self.put(cat, self.string(form.name))
        self.put(self.get(TEAMS[side]+12)+4, cat)
        flags, chains = lib.play_chains(body, pi)
        self.select(side, slot, 5 if side else 3, flags, book.plays[pi].name)
        for i, (desc, nodes) in enumerate(chains):
            addr = self.alloc(len(nodes)*8+8)
            self.uc.mem_write(addr, b"".join(nodes))
            self.put(self.plays[side]+8+i*8, desc)
            self.put(self.plays[side]+12+i*8, addr)
        return pi

    def ink(self, c, d, sp):
        self.color = c
        if self.quad and not self.art:
            self.stripes.append(c)

    def point(self, c, d, sp):
        v = self.floats(sp+4, 3)
        if self.art:
            self.batch.append((*v, self.color))
        else:
            self.vertices.append(v)

    def primitive(self, c, d, sp):
        self.quad = self.get(sp+4) == 8
        self.art = self.quad
        if self.quad:
            # Three batches of our own: rim with tag, field, play.
            labels, caller = look.LABELS, self.get(sp+16)-self.base
            if labels["picture_begin"] <= caller < labels["picture_begin"]+64:
                self.frames.append([])
                self.batch = self.frames[-1]
            elif labels["field"] <= self.get(sp)-self.base < labels["field"]+128:
                self.art = False
                self.cameras.append(self.floats(0xbd7120, 16))
            else:
                self.draws.append([])
                self.batch = self.draws[-1]
        matrix = self.get(sp+12)
        self.transform = self.floats(matrix, 16) if matrix else None

    def glyph(self, c, d, sp):
        v = self.floats(c, 3)+[1]
        if self.transform:
            v = [sum(v[j]*self.transform[j*4+i] for j in range(4)) for i in range(2)]
        self.bounds[-1].append(v[:2])

    def camera(self, c, d, sp):
        for i, value in enumerate((0, 0, 0, 1, 640, 480, 1, 1)):
            self.float(c+0x250+4*i, value)

    def resolve(self, team, slot, sp):
        self.calls.append((team, slot))
        self.uc.reg_write(self.x.UC_X86_REG_EAX, self.triples[TEAMS.index(team)])

    def text(self, c, d, sp):
        matrix = self.floats(self.get(c+96), 16)
        self.bounds.append([])
        self.words.append((self.read_string(d), self.fonts[self.get(c)].slot, self.get(c+32),
                           self.get(c+100), matrix[12], matrix[13], matrix[0], matrix[5]))

    def select(self, side, slot, count, flags, name, mode=0):
        at = REC+76*side
        self.put(at, 1)
        self.uc.mem_write(at+4, bytes((255, slot, count)))
        self.put(at+8, mode)
        self.put(at+12, 0)
        self.put(self.plays[side], self.string(name))
        self.put(self.plays[side]+4, flags)

    def draw(self):
        self.cameras, self.draws, self.frames, self.marks = [], [], [], []
        self.bounds = []
        self.calls, self.words, self.boxes, self.views = [], [], [], []
        self.nodes, self.stripes, self.vertices = [], [], []
        self.run(self.base+look.LABELS["loop_start"], limit=1800000, ebx=44, edi=55, esi=66, ebp=77)
        assert [self.reg(r) for r in ("EBX", "EDI", "ESI", "EBP")] == [44, 55, 66, 77]


@unittest.skipUnless(unicorn and XBE.is_file() and PACK.is_file(), "requires Unicorn and USA extraction")
class AudibleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = XBE.read_bytes(), outer(346)
        cls.patched = look.apply(*cls.source, enabled=True)
        cls.fonts = projection.read_fonts(PACK)
        cls.machine = Preview(cls.patched[0], look._open(look._span(cls.patched[1])[1]).decoded, cls.fonts)

    @classmethod
    def tearDownClass(cls):
        cls.machine.close()

    def setUp(self):
        m = self.machine
        m.select(0, 0, 3, 0x400240e, "90 H Speed Out")
        m.select(1, 1, 5, 0x890645, "All Blitz 0")

    def test_build(self):
        xbe, outer346 = self.source
        self.assertIs(look.apply(*self.source)[0], xbe)
        self.assertIs(look.apply(*self.source)[1], outer346)
        self.assertEqual(look.status(*self.source), "retail")
        self.assertTrue(look.verify(*self.patched))
        self.assertEqual(look.apply(*self.patched, enabled=True), self.patched)
        program, edited = self.patched
        self.assertEqual(look.status(program, outer346), "foreign")
        with self.assertRaises(ValueError):
            look.apply(xbe, edited, enabled=True)
        at, span = look._span(outer346)
        self.assertEqual(outer346[:at]+outer346[at+len(span):], edited[:at]+edited[at+len(span):])
        self.assertEqual(len(edited), len(outer346))
        before, after = map(look.XbeImage, (xbe, program))
        for site, size in ((0xfedb0, 0x8a1), (0x18fbe0, 0x400), (0x144ba0, 0x955)):
            self.assertEqual(before.read(site, size), after.read(site, size))
        for va, length in ((self.machine.base, look.REQUEST[2]), (0x646c4, 5), (0x646c4, 5)):
            bad = bytearray(program)
            bad[after.offset(va, length)] ^= 1
            self.assertEqual(look.status(bytes(bad), edited), "foreign")

    def test_aspects_and_scorebar_lift(self):
        from mod_editor.core import nfl2k5_audible_legend as legend, nfl2k5_widescreen as wide
        # The default (4:3) build above provides its own lift. Also test a
        # preallocated widescreen build where the scorebar already installed it.
        retail, original = self.source
        w, _ = wide.apply(retail)
        w, _ = look.space.apply(w, [look.REQUEST, *legend.REQUESTS], scaleout=True)
        w, _ = legend.apply(w, lift=True, legend=False)
        patched, outer346 = look.apply(w, original, enabled=True)
        self.assertEqual(wide.status(patched), "applied")
        self.assertEqual(legend.status(patched), "applied")
        self.assertEqual(outer346, self.patched[1])
        self.assertTrue(look.verify(patched, outer346))
        self.assertLessEqual(sum(s.size for s in look.XbeImage(self.patched[0]).sections
                                 if s.name.startswith(".ASTRA")), 32768)

    def test_diagram_template_and_foreign_calls(self):
        # Exact Round 4 program() destinations relative to the allocated owner.
        retail, _ = self.source
        plan, _ = look.space.apply(retail, [look.REQUEST, ("playcall_look", "code", 24576, 16)],
                                   scaleout=True)
        base = next(r["va"] for r in look.space.layout(plan)["allocations"]
                    if r["owner"] == "playcall_look")
        redirects = {0x1450a3: 3467, 0x1450fa: 2637, 0x1451a3: 3323, 0x1451e8: 3666}
        def redirect(payload, calls):
            image = look.XbeImage(payload)
            edits = [(hex(va), va, image.read(va, 5), look._call(va, dst)) for va, dst in calls.items()]
            return look.sites.apply(payload, edits, "test diagram")[0]

        hooked = redirect(plan, {va: base+offset for va, offset in redirects.items()})
        original = look.code_for(look.XbeImage(plan), self.machine.base)
        self.assertEqual(look.code_for(look.XbeImage(hooked), self.machine.base), original)
        self.assertEqual(look.status(hooked, self.source[1]), "retail")
        installed = look.apply(hooked, self.source[1], enabled=True)
        self.assertTrue(look.verify(*installed))
        self.assertEqual(look.XbeImage(installed[0]).read(0x144f00, 770),
                         look.XbeImage(hooked).read(0x144f00, 770))
        for site in (*redirects, 0x145112):
            damaged = redirect(hooked, {site: 0x123456})
            self.assertEqual(look.status(damaged, self.source[1]), "foreign")

    def real(self, side, *play, star=(), slot=0):
        """One side's authored play through the native camera and look-ups; ``star`` are the places with a star player."""
        m = Preview(self.patched[0], look._open(look._span(self.patched[1])[1]).decoded, self.fonts, real=True)
        self.addCleanup(m.close)
        for i in range(11):
            m.men[i] = m.alloc(128)
            m.put(m.men[i]+20, m.string("Irving"))
            m.put(m.men[i]+32, (60+i) << 3)
            m.uc.mem_write(m.men[i]+83, bytes([i in star]))
        m.put(REC+76*(1-side), 0)
        m.linked(side, *play, slot=slot)
        return m

    def test_real_play_art(self):
        # Each tip has four silver mid-tone vertices, a rusher two tips. Blocks have none.
        for side, play, tips in ((0, (340, 0, 0), 5), (0, (325, 3, 3), 1), (1, (342, 25, 8), 4*2+7)):
            with self.subTest(play=play):
                m = self.real(side, *play)
                m.draw()
                (vertices,), (view,) = m.draws, m.views[1::2]
                hues = [v[3] for v in vertices]
                self.assertEqual(hues.count(0xffe2e9ef), 4*tips)
                self.assertIn(0x99ff2721 if side else 0x9affd600, hues)
                for zone in (0x60b278ff, 0x604096ff, 0x6048d68c) if side else ():
                    self.assertIn(zone, hues)
                left, top, _, _, right, bottom, *_ = view
                self.assertTrue(all(left <= x <= right and top <= y <= bottom for x, y, _z, _color in vertices))
                # Every point of an arrow and every man stands whole inside the field, not cut at its edge.
                solid = [v for v in vertices if v[3] in (0xffe2e9ef, 0xffffffff, 0xff8c939b, 0xffeef1f4, 0xfffafbfd)]
                self.assertTrue(all(left+1 < x < right-1 and top+.5 < y < bottom-.5 for x, y, _z, _color in solid))

    def test_the_men_and_the_same_side_as_the_call_screen(self):
        """Linemen squares, the others discs, a star player his star with the number. Sides as the call screen has them."""
        from mod_editor.core import nfl2k5_playcall_look as play_call
        source = (ROOT / "tools/audible_look/panel.c").read_text()
        self.assertIn('#include "../playcall_look/diagram.c"', source)      # one source for routes, sides and colours
        self.assertTrue(play_call.BODY)
        m = self.real(0, 340, 0, 0, star=(0, 7))
        m.draw()
        square, disc = 5*20, 4*36
        self.assertEqual([c for *_, c in m.draws[0]].count(0xff8c939b), square)
        self.assertEqual([c for *_, c in m.draws[0]].count(0xffeef1f4), disc)
        self.assertEqual([c for *_, c in m.draws[0]].count(0xfffafbfd), 2*40)
        self.assertEqual([w[0] for w in m.words[-2:]], ["60", "67"])
        line = [v for v in m.draws[0] if v[3] == 0xff8c939b]
        xs = [sum(v[0] for v in line[i:i+20])/20 for i in range(0, square, 20)]
        gaps = sorted(b-a for a, b in zip(sorted(xs), sorted(xs)[1:]))
        self.assertGreater(gaps[0], 11)

    def test_a_flipped_play_is_drawn_flipped(self):
        """Bit 0x1000 turns the formation over (and a pass with it), bit 4 the side a run goes to."""
        def read(play, bit):
            m = self.real(0, *play)
            m.put(m.get(TEAMS[0]+12)+0x24, bit)
            m.draw()
            left, right = m.views[1][0], m.views[1][4]
            yellow, men = ([v[0]-(left+right)/2 for v in m.draws[0] if v[3] == color] for color in (0x9affd600, 0xffeef1f4))
            return sum(yellow)/len(yellow), sorted(sum(men[i:i+36])/36 for i in range(0, len(men), 36))
        plain, line = read((340, 0, 0), 0)
        turned, turned_line = read((340, 0, 0), 0x1000)
        self.assertAlmostEqual(plain, -turned, delta=.1)
        for one, other in zip(line, reversed(turned_line)):
            self.assertAlmostEqual(one, -other, delta=2)
        run, line = read((325, 3, 3), 0)
        away, same_line = read((325, 3, 3), 4)
        self.assertLess(run*away, 0)
        self.assertEqual(line, same_line)

    def test_two_people_at_once_keep_their_own_panel(self):
        """Offense and defense, each with a person: both panels, each its own play, button, club and mark."""
        m = self.machine
        m.stub(0x709a0, result=1)
        for i in range(2):
            m.uc.mem_write(REC+76*i+4, bytes([i]))
        m.draw()
        self.assertEqual([w[0] for w in m.words if w[1] == 0], ["|SQUARE|", "|CROSS|"])
        self.assertEqual([(club, n, place) for _mat, club, n, place in m.marks], [(m.clubs[0], 1, 0), (m.clubs[1], 1, 0)])
        materials = [row[0] for row in m.marks]
        self.assertEqual(len(set(materials)), 2)
        self.assertEqual([m.get(m.get(REC+76*i+0x48)+48) for i in range(2)], [0, 0])
        for (material, *_), tint in zip(m.marks, range(2)):
            self.assertEqual(m.get(material+24), 0xffffffff)

    def test_the_lower_panel_makes_room_for_the_league_strip(self):
        m = self.machine
        m.draw()
        low = m.words[:], m.views[:], m.frames[:]
        joints = bytes(m.uc.mem_read(m.get(m.get(0xba318c)+20), 8*64))
        old_words = m.get(0x14f5d0)
        m.uc.mem_write(0xbd7ff1, bytes([255]))     # the game's own messages: a letter colour, never a height
        m.draw()
        self.assertEqual((low[0], low[1]), (m.words, m.views))
        m.uc.mem_write(0xbd7ff1, bytes([22]))
        m.put(0x14f5d0, 0xde8)                     # the new messages stand here (nfl2k5_caption_look)
        try:
            m.draw()
        finally:
            m.uc.mem_write(0xbd7ff1, b"\0")
            m.put(0x14f5d0, old_words)
        self.assertEqual(bytes(m.uc.mem_read(m.get(m.get(0xba318c)+20), 8*64)), joints)
        for before, after in zip(low[0], m.words):
            self.assertAlmostEqual(before[5]-after[5], 22 if before[5] > 200 else 0, places=3)
        for (_x, y0, *_), (_x1, y1, *_) in zip(low[1], m.views):
            self.assertAlmostEqual(y0-y1, 22 if y0 > 200 else 0, places=3)
        self.assertAlmostEqual(max(v[1] for v in low[2][0])-max(v[1] for v in m.frames[0]), 22, places=3)
        self.assertEqual(low[2][1], m.frames[1])

    def kick_men(self, side, i, link, wide=None):
        """The men the game's own routine 0x181010 hands over at a kick, as parts of the half panel from its middle."""
        m = self.real(side, 340, i, link)
        form = m.get(m.triples[side]+8)
        if wide:                                         # the 2026 line-up: the outer men of a return stand wider
            at = [form+0x1c+14*k for k in range(11)]
            xs = [struct.unpack("<h", bytes(m.uc.mem_read(a, 2)))[0] for a in at]
            for a, x in ((at[xs.index(min(xs))], -wide), (at[xs.index(max(xs))], wide)):
                m.uc.mem_write(a, struct.pack("<h", x))
        men = []
        m.uc.mem_write(0x181010, look.XbeImage(self.source[0]).read(0x181010, 16))
        m.stub(0x164aa0)
        m.stub(0x2cfad0)
        m.stub(0x1650a0, 24, action=lambda c, _d, _sp: men.append(m.floats(c, 3)))
        m.draw()
        a = struct.unpack("<16f", bytes(m.uc.mem_read(0xbd7030+0xf0, 64)))
        left, right = m.views[1][0], m.views[1][4]
        self.assertEqual(len(men), 11)
        return [((x*a[0]+z*a[8]+a[12])/(x*a[3]+z*a[11]+a[15])-(left+right)/2)/((right-left)/2) for x, _y, z in men]

    def test_the_outer_men_of_a_kick_stand_inside_the_panel(self):
        from mod_editor.core import nfl2k5_playbook_inspector as books
        book = books.parse_playbook_resource(outer(340))
        kicks = [i for i, f in enumerate(book.formations) if f.play_links and book.plays[f.play_links[0].play_index].flags_or_id & 0x1180]
        self.assertGreaterEqual(len(kicks), 6)
        for i in kicks:
            formation = book.formations[i]
            for wide in (None, 2000) if formation.name == "Kick Return" else (None,):
                with self.subTest(formation=formation.name, wide=wide):
                    men = self.kick_men(int("Return" in formation.name or "Block" in formation.name), i, formation.play_links[0].link_index, wide)
                    # A man's square is 8 of the 214 to each side of the middle, his dark edge 3 more.
                    self.assertLess(max(map(abs, men))+11/214, 1)

    def test_a_kickoff_has_no_first_down_line(self):
        from mod_editor.core import nfl2k5_playbook_inspector as books
        book = books.parse_playbook_resource(outer(340))
        lines = {}
        for i, formation in enumerate(book.formations):
            if formation.name in ("Kick Return", "Punt Return", "Kickoff", "Punt", "Field Goal", "Ace") and formation.play_links:
                m = self.real(int("Return" in formation.name), 340, i, formation.play_links[0].link_index)
                m.put(m.ball+4, 1)                       # after a score the game stands at first down already
                m.draw()
                lines[formation.name] = 0xebffed00 in m.stripes, 0xeb3a8cff in m.stripes
        self.assertEqual(lines, {"Kick Return": (False, True), "Kickoff": (False, True), "Punt Return": (True, True),
                                 "Punt": (True, True), "Field Goal": (True, True), "Ace": (True, True)})

    def test_human_gate(self):
        m = self.machine
        m.stub(0x709a0, result=1)
        for i in range(2):
            m.uc.mem_write(REC+76*i+4, bytes([i]))
        m.draw()
        self.assertEqual(len(m.nodes), 2)
        m.put(REC, 0)
        m.put(REC+76, 0)
        m.draw()
        self.assertEqual(m.nodes, [])

    def test_both_and_delay(self):
        m = self.machine
        m.draw()
        self.assertEqual(m.calls, list(zip(TEAMS, (0, 1))))
        self.assertEqual([w[0] for w in m.words], [
            "AUDIBLE", "PASS", "IRVING #7", "90 H SPEED OUT", "|SQUARE|",
            "AUDIBLE", "ALL BLITZ 0", "|CROSS|"])
        self.assertEqual([w[1] for w in m.words], [7, 7, 7, 7, 0, 7, 7, 0])
        for pts, (word, slot, *_) in zip(m.bounds, m.words):
            self.assertEqual(len(pts), 4 if slot == 0 else 4*len(word.replace(" ", "")))
        self.assertEqual(m.nodes, [m.scene+480, m.scene+384])
        self.assertEqual([[round(v[i]) for i in (0, 1, 4, 5)] for v in m.views],
                         [[19, 288, 219, 363], [394, 25, 594, 101]])
        self.assertEqual(m.stripes.count(0xeb3a8cff), 2)
        self.assertEqual(m.stripes.count(0xebffed00), 2)
        self.assertEqual(len(m.vertices), 4*len(m.stripes))
        m.put(REC+12, 12)
        m.float(0xb71d0c, 1)
        m.draw()
        self.assertEqual(m.calls, [(TEAMS[1], 1)])
        self.assertEqual(m.get(REC+12), 11)

    def test_a_place_without_a_play_stays_empty(self):
        # Kickoff: FEFA0 asks for groups 0 to 2 of a formation that has only group 3, so the list gives no play.
        m = self.machine
        for side in range(2):
            m.put(REC+76*(1-side), 0)
            m.select(side, 1, 5, 0, "Test")
            kept = bytes(m.uc.mem_read(m.triples[side], 8))
            m.uc.mem_write(m.triples[side], bytes(8))
            m.draw()
            self.assertEqual([w[0] for w in m.words], ["AUDIBLE", "|CROSS|"])
            m.uc.mem_write(m.triples[side], kept)
            m.draw()
            self.assertIn("TEST", [w[0] for w in m.words])

    def test_cycle_and_draw(self):
        m = self.machine
        for side, team in enumerate(TEAMS):
            m.put(REC+76*(1-side), 0)
            at = REC+76*side
            for count in (3, 5):
                for start in range(count):
                    for step in (-1, 1):
                        mode = int(count == 5 and not side)
                        m.select(side, start, count, 0x40 if side else 0, "Test", mode)
                        m.run(0xfef70, ecx=team, edx=step & 0xffffffff)
                        slot = (start+step) % count
                        snapshot = bytes(m.uc.mem_read(at, 16))
                        self.assertEqual(snapshot[5], slot)
                        m.draw()
                        self.assertEqual(snapshot, bytes(m.uc.mem_read(at, 16)))
                        self.assertEqual(m.calls, [(team, slot)])
                        self.assertEqual(m.words[0][0], "NO HUDDLE" if mode else "AUDIBLE")
                        self.assertEqual(m.words[-1][0], BUTTONS[slot])
                        dashes = [r[0] for r in m.boxes if abs(r[4]-5.75) < .01]
                        self.assertEqual(len(dashes), count)
                        self.assertEqual([i for i, color in enumerate(dashes) if color == 0xffffed00], [slot])

    def test_direct_buttons_ignore_preview(self):
        # Native event handler through FEFA0 and FEF30. Fixture the change
        # of play at 18DD10, so an actual game state is not required.
        m = self.machine
        applied = []
        m.stub(0x18dd10, action=lambda c, d, sp: applied.append(c))
        for side, team in enumerate(TEAMS):
            for count in (3, 5):
                for slot in range(count):
                    m.select(side, (slot+1) % count, count, 0, "Test")
                    m.calls = []
                    m.uc.reg_write(m.x.UC_X86_REG_ECX, 0x37+slot)
                    m.uc.reg_write(m.x.UC_X86_REG_ESI, team)
                    m.uc.reg_write(m.x.UC_X86_REG_ESP, m.STACK+0xf000)
                    m.uc.emu_start(0x18fe65, 0x18fe7d, count=500)
                    self.assertEqual(m.reg("ESP"), m.STACK+0xf000)
                    self.assertEqual(m.calls, [(team, slot)])
                    self.assertEqual(applied[-1], m.triples[side])
                    self.assertEqual(m.get(REC+76*side), 0)

    def test_the_tag_says_what_the_call_screen_says(self):
        """Offense RUN or PASS, the pass on the yellow plate; the defense's word is the call screen's own."""
        m = self.machine
        for flags, tag in ((0, "RUN"), (0x2000, "PASS")):
            m.put(REC+76, 0)
            m.select(0, 1, 3, flags, "A name")
            m.draw()
            self.assertEqual([w[0] for w in m.words if w[0] in ("RUN", "PASS")], [tag])
        for play, tag in TAGS:
            with self.subTest(play=play):
                m = self.real(1, *play)
                m.draw()
                self.assertEqual([w[0] for w in m.words if w[0] in ("MAN", "ZONE", "BLITZ")], [tag] if tag else [])

    def test_32_clubs_both_plates(self):
        """The header has the club's band of the call screen, or the game's own colour for a made up club."""
        rows = re.findall(r"\[ *(\d+)\] = (0x[0-9a-f]{8})u, // (\w+)", (ROOT / "tools/ui_look/band_colors.h").read_text())
        self.assertGreaterEqual(len(rows), 32)
        m = self.machine
        for one, other in zip(rows, reversed(rows)):
            for (code, _color, _club), ptr in zip((one, other), m.clubs):
                m.put(ptr+0x10c, m.string(f"{int(code):02d}"))
            m.draw()
            for side, (_code, color, club) in enumerate((one, other)):
                self.assertEqual(m.get(m.get(REC+76*side+0x34)+24), int(color, 16), club)
        for ptr in m.clubs:
            m.put(ptr+0x10c, m.string("90"))
        m.draw()
        for side, ptr in enumerate(m.clubs):
            m.run(0x6b5b0, ecx=ptr)
            self.assertEqual(m.get(m.get(REC+76*side+0x34)+24), m.reg("EAX") | 0xff000000)

    def test_longest_names(self):
        from mod_editor.core import nfl2k5_playbook_inspector as inspector
        from nfl2k5_playbook_position_recode import BOOK_ENTRIES
        m = self.machine
        font = self.fonts[7]
        advances = {chr(g.codepoint): g.advance for g in font.glyphs}

        def width(text):
            return sum(advances.get(c, font.space_advance) for c in text.upper())

        archive = nfl_outer.parse_archive(PACK)
        names = set()
        for i in BOOK_ENTRIES.values():
            book = inspector.parse_playbook_resource(nfl_outer.read_entry_bytes(archive, archive.entries[i]))
            names.update(p.name for p in book.plays)
        longest = max(map(len, names))
        selected = {n for n in names if len(n) == longest} | {max(names, key=width), "W"*80}
        for name in selected:
            for side in range(2):
                m.select(side, 1, 3, 0x2000 if not side else 0x880245, name)
            m.draw()
            words = [w for w in m.words if w[0] == name.upper()]
            self.assertEqual(len(words), 2)
            for (left, right), pts in zip(((46, 213), (421, 588)),
                                           [p for w, p in zip(m.words, m.bounds) if w[0] == name.upper()]):
                self.assertEqual(len(pts), 4*len(name.replace(" ", "")))
                self.assertTrue(all(left-1 <= x <= right+1 for x, _ in pts))
            for word in words:
                self.assertAlmostEqual(word[7], .54, places=5)
                self.assertLessEqual(word[6]*width(name), 167.1)
                self.assertAlmostEqual(word[6], min(.54*.78, 167/width(name)), delta=.002)


if __name__ == "__main__":
    unittest.main()
