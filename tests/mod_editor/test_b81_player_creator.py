"""b81 MyCareer player creator: position, archetype, level, looks. Runs the shipped code on the retail executable."""
import json
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mod_editor.core import nfl2k5_hair_styles as hair_styles
from mod_editor.core import nfl2k5_my_career_creator as creator
from mod_editor.core import nfl2k5_my_career_home as home
from mod_editor.core import nfl2k5_my_career_mode as mode
from tests.mod_editor.test_nfl2k5_my_career_frontend import retail_roster
from tests.nfl2k5_my_career_fixture import HAVE_UC, XBE
from tests.nfl2k5_my_career_played_fixture import Machine as PlayedMachine
from tests.nfl2k5_supersim_draft_fixture import retail_bytes

A, B, START, X, Y = 0x100, 0x200, 0x10, 0x400, 0x800
UP, DOWN, LEFT, RIGHT = 0x1000000, 0x2000000, 0x4000000, 0x8000000
LONG = 2_000_000_000
LEVELS = (61, 67, 74, 80)


def retail_bytes_at(va, size):
    from mod_editor.core.nfl2k5_cave_oracle import XbeImage
    return bytes(XbeImage(retail_bytes()).read(va, size))


class Machine(PlayedMachine):
    def open(self, roster):
        self.frontend(roster)
        for rng in (0xB12680, 0xE5FCA0):
            self.call(0x48BE0, ecx=rng, edx=12345)
        self.call(0x6E390, ecx=self.manager, edx=0x5015CC)
        self.select(1)
        self.select(1, budget=LONG)
        self.own = home.code_for(home.career_labels(self.payload))[1]
        self.player = self.get(0xCB8B14)

    def page(self):
        names = ('step', 'position', 'type', 'level', 'tab', 'row', 'bare', 'face')
        return dict(zip(names, struct.unpack('<8I', self.uc.mem_read(self.own['home_creator'], 32))))

    def place(self, step, at):
        self.put(self.own['home_creator'] + 4 + 4 * step, at)

    def record(self):
        return bytes(self.uc.mem_read(self.player, 84))


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'Unicorn and the pinned USA XBE/ROST required')
class PlayerCreatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = home.apply(mode.apply(retail_bytes())[0])[0]
        cls.roster = retail_roster()
        cls.data = json.loads((ROOT / 'data/nfl2k5_my_career_archetypes.json').read_text())

    def machine(self):
        m = Machine(self.payload)
        m.payload = self.payload
        self.addCleanup(m.close)
        m.open(self.roster)
        return m

    def test_every_archetype_and_level_has_exactly_its_overall(self):
        m = self.machine()
        self.assertEqual(m.top(), m.own['home_build'])
        fields = m.uc.mem_read(m.own['home_build_fields'], 27)
        table, seen = m.own['home_build_pos'], 0
        for position in range(len(creator.POSITIONS)):
            code, _first, count = m.uc.mem_read(table + 72 * position, 3)
            shapes = set()
            for kind in range(count):
                overall = []
                for level in range(4):
                    m.place(0, position), m.place(1, kind), m.place(2, level)
                    m.call(m.own['build_apply'], budget=LONG)
                    record = m.record()
                    self.assertEqual(record[0x35], code)
                    ratings = [record[f] for f in fields]
                    self.assertTrue(all(5 <= v <= 97 for v in ratings), (position, kind, level, ratings))
                    overall.append(m.call(0x246D90, ecx=m.player, edx=0))
                    seen += 1
                self.assertEqual(overall, list(LEVELS), (position, kind))
                shapes.add(tuple(ratings))
            self.assertEqual(len(shapes), count, 'two archetypes of one position are the same player')
        self.assertEqual(seen, 4 * len(self.data['archetypes']))

    def test_the_pages_lead_to_the_look_and_back(self):
        m = self.machine()
        m.frame(A, budget=LONG)
        m.frame(DOWN, budget=LONG)
        m.frame(A, budget=LONG)
        m.frame(A, budget=LONG)
        self.assertEqual(m.top(), m.own['home_look'])
        self.assertEqual(m.page()['type'], 1)
        m.frame(B, budget=LONG)
        self.assertEqual(m.top(), m.own['home_build'])
        for step in (1, 0):
            m.frame(B, budget=LONG)
            self.assertEqual(m.page()['step'], step)

    def test_start_on_the_look_page_makes_the_player(self):
        m = self.machine()
        for _ in range(3):
            m.frame(A, budget=LONG)
        self.assertEqual(m.top(), m.own['home_look'])
        before = m.record()
        m.frame(START, budget=LONG)
        m.select(0)
        m.select(2)
        m.select(1, budget=LONG)
        self.assertEqual(m.top(), m.labels['apartment'])
        self.assertEqual(m.call('primary'), m.player)
        self.assertEqual(m.record()[0x34:0x52], before[0x34:0x52])     # +0x52 is the native completion's

    def test_his_look_can_be_changed_later_from_career_home(self):
        m = self.machine()
        for _ in range(3):
            m.frame(A, budget=LONG)
        m.frame(START, budget=LONG)
        m.select(0)
        m.select(2)
        m.select(1, budget=LONG)
        m.select(6)
        settings, tier = m.top(), m.get(m.state + 2744)
        for leave in (START, B):
            before = m.record()
            m.select(4, budget=LONG)
            self.assertEqual((m.get(m.state + 24), m.top(), m.get(0xCB8B14), m.get(0xCB8BA0)),
                             (3, m.own['home_look'], m.player, 1))
            m.put(m.own['home_creator'] + 16, 6)              # LEGS, first row
            m.put(m.own['home_creator'] + 20, 0)
            m.frame(RIGHT, budget=LONG)
            m.frame(leave, budget=LONG)
            self.assertEqual(m.top(), settings, 'back in the settings, the native editor closed with it')
            after = m.record()
            self.assertNotEqual(after, before)
            self.assertEqual(after[0x34:0x52], before[0x34:0x52], 'ratings stay')
            self.assertEqual(m.get(m.state + 2744), tier)

    def test_a_new_face_does_not_end_the_career(self):
        """The portrait number is one of the words MyCareer knows its player by: in the running career and in the save."""
        m = self.machine()
        for _ in range(3):
            m.frame(A, budget=LONG)
        m.frame(START, budget=LONG)
        for row in (0, 2):
            m.select(row)
        m.select(1, budget=LONG)
        m.select(6)
        for leave, face in ((START, 9001), (B, 9002)):
            m.select(4, budget=LONG)
            m.uc.mem_write(m.player + 6, struct.pack('<H', face))      # what face_take and the native face row write
            m.frame(0, budget=LONG)
            self.assertEqual((m.call('primary'), m.get(m.state + 24)), (m.player, 3))
            m.frame(leave, budget=LONG)
            self.assertEqual(struct.unpack('<H', m.record()[6:8])[0], face)
            self.assertEqual((m.call('primary'), m.get(m.state + 24)), (m.player, 3))
            self.assertEqual(struct.unpack('<H', m.uc.mem_read(m.state + 102, 2))[0], face, 'the save checks this one')

    def test_his_number_changes_later_and_never_to_one_a_club_mate_wears(self):
        """Settings, Change His Look, NAME, Jersey Number in a running career: the game's own row, past every number a man of
        his club wears; menus read the new one, the career knows him still, and the captain's mark stays."""
        from mod_editor.core import nfl2k5_modern_numbers as numbers
        whole = numbers.apply(self.payload)[0]
        for payload in (self.payload, whole):
            with self.subTest(numbers=payload is whole):
                m = Machine(payload)
                m.payload = payload
                self.addCleanup(m.close)
                m.open(self.roster)
                for _ in range(3):
                    m.frame(A, budget=LONG)
                m.frame(START, budget=LONG)
                for row in (0, 2):
                    m.select(row)
                m.select(1, budget=LONG)
                m.select(6)
                m.select(4, budget=LONG)
                club = m.get(m.state + 2588)
                men = [m.get(club + 4 * i) for i in range(m.uc.mem_read(club + 0x11C, 1)[0])]
                self.assertIn(m.player, men)
                mates = [p for p in men if p != m.player]
                word = lambda p: m.get(p + 0x20) >> 3 & 127  # noqa: E731
                wear = lambda p, n: m.put(p + 0x20, m.get(p + 0x20) & ~0x3F8 | n << 3)  # noqa: E731
                for i, mate in enumerate(mates):              # 30 to 82, and 0 and 00
                    wear(mate, (0, 100)[i] if i < 2 else 28 + i)
                taken = {word(p) for p in mates}
                self.assertEqual(taken, {0, 100} | set(range(30, 28 + len(mates))))
                wear(m.player, 28)
                m.put(m.player + 4, m.get(m.player + 4) & 0xFFFF0000 | 9028)   # the announcer calls him by his number
                m.uc.mem_write(m.player + 13, bytes([m.uc.mem_read(m.player + 13, 1)[0] & 15 | 0x20]))
                m.put(m.own['home_creator'] + 16, 0)          # NAME, third row
                m.put(m.own['home_creator'] + 20, 2)
                before, seen = m.record(), []
                others = [bytes(m.uc.mem_read(p, 84)) for p in mates]
                for key in (RIGHT, RIGHT, LEFT, LEFT):
                    m.frame(key, budget=LONG)
                    seen.append(word(m.player))
                    self.assertEqual(struct.unpack('<H', m.record()[4:6])[0], 9000 + seen[-1])
                top = 28 + len(mates)
                self.assertEqual(seen, [29, top, 29, 28])
                wear(m.player, 99)
                m.frame(RIGHT, budget=LONG)                   # 00 and 0 are taken
                self.assertEqual(word(m.player), 1)
                m.put(mates[1] + 0x20, m.get(mates[1] + 0x20) & ~0x3F8 | 98 << 3)
                m.frame(LEFT, budget=LONG)
                self.assertEqual(word(m.player), 100, '00 is free again')
                m.put(mates[1] + 0x20, m.get(mates[1] + 0x20) & ~0x3F8 | 100 << 3)
                m.frame(LEFT, budget=LONG)
                self.assertEqual(word(m.player), 99)
                self.assertEqual([bytes(m.uc.mem_read(p, 84)) for p in mates], others, 'nobody else changes')
                # the practice squad behind the active list and the injured reserve count as well
                root = m.get(0xB72918)
                free = [p for p in (m.get(root + 4) + 84 * i for i in range(m.get(root))) if p not in men][:2]
                kept = [bytes(m.uc.mem_read(p, 84)) for p in free]
                slot, tail = club + 4 * len(men), bytes(m.uc.mem_read(club + 0x1F2, 2))
                old = m.get(slot)
                index = m.call(0xC4CA0, ecx=club)
                reserve = 0xE421E0 + 20 * index
                was = m.get(reserve)
                wear(free[0], 29)
                wear(free[1], 27)
                m.put(slot, free[0])
                m.uc.mem_write(club + 0x1F2, bytes((1, 0xA5)))
                m.put(reserve, free[1])
                self.assertEqual(m.call(0x246E50, ecx=club), 1)
                self.assertEqual(m.call(0x246EC0, ecx=club, edx=0), free[1])
                wear(m.player, 28)
                m.frame(RIGHT, budget=LONG)
                self.assertEqual(word(m.player), top, '29 is on the practice squad')
                wear(m.player, 28)
                m.frame(LEFT, budget=LONG)
                self.assertEqual(word(m.player), 26, '27 is on injured reserve')
                m.put(slot, old)
                m.uc.mem_write(club + 0x1F2, tail)
                m.put(reserve, was)
                for p, data in zip(free, kept):
                    m.uc.mem_write(p, data)
                m.frame(START, budget=LONG)
                after = m.record()
                same = lambda r: r[:4] + r[6:0x20] + r[0x22:]  # noqa: E731
                self.assertEqual(same(after), same(before), 'only the number and its call')
                self.assertEqual((m.call('primary'), m.get(m.state + 24)), (m.player, 3))
                self.assertEqual(m.get(m.state + 100), m.get(m.player + 4))

    def test_his_new_number_is_in_the_save_and_the_career_goes_on(self):
        from mod_editor.core import nfl2k5_modern_numbers as numbers
        from tests.nfl2k5_my_career_home_fixture import Machine as HomeMachine
        payload = numbers.apply(self.payload)[0]
        own = home.code_for(home.career_labels(payload))[1]
        number = lambda m, p: m.get(p + 0x20) >> 3 & 127  # noqa: E731
        with HomeMachine(payload) as m:
            m.create(self.roster, club=15, preseason=False)
            player = m.call('primary')
            old = number(m, player)
            m.select(6)
            m.select(4, budget=LONG)
            self.assertEqual(m.top(), own['home_look'])
            m.put(own['home_creator'] + 16, 0)
            m.put(own['home_creator'] + 20, 2)
            m.frame(RIGHT, budget=LONG)
            new = number(m, player)
            self.assertNotEqual(new, old)
            club = m.get(m.state + 2588)
            men = [m.get(club + 4 * i) for i in range(m.uc.mem_read(club + 0x11C, 1)[0])]
            self.assertIn(player, men)
            self.assertNotIn(new, [number(m, p) for p in men if p != player])
            m.frame(START, budget=LONG)
            m.frame(B, budget=LONG)
            saved = m.native_save(budget=500000000)
        with HomeMachine(payload) as m:
            m.cold(self.roster, saved)
            player = m.call('primary')
            self.assertTrue(player)
            self.assertEqual((m.get(m.state + 24), number(m, player)), (3, new))

    def hair_disc(self, m, last):
        """The dreads block as a disc without hair styles (None), with them (0) or with the hair pieces up to ``last`` has it."""
        cave, pieces = m.own['home_creator'] + 0x400, m.own['home_creator'] + 0x500     # any readable words
        jump = lambda at, to: b'\xe9' + struct.pack('<i', to - at - 5)
        m.uc.mem_write(0x8F5B9, retail_bytes_at(0x8F5B9, 5) if last is None else jump(0x8F5B9, cave))
        m.uc.mem_write(cave, jump(cave, pieces) if last else b'\x0f\xb6\x43\x0d\x83')
        m.uc.mem_write(pieces, bytes.fromhex('0fb64309' '83e01f' '7408' '83c00f' '83f8') + bytes([last or 0]))

    def hair_row(self, m, row):
        """RIGHT on a row of the open HAIR tab."""
        m.put(m.own['home_creator'] + 16, 2)
        m.put(m.own['home_creator'] + 20, row)
        m.frame(RIGHT, budget=LONG)

    def heads(self, m, plant=False):
        """The page's own entries in the game's list of open files (0xB09578); ``plant`` first adds the two bare heads, as
        0x43F50 leaves them there after a load."""
        C = m.own['home_creator']
        if plant:
            jobs = (C + 72, C + 72 + 44)
            first = m.get(0xB09578)
            page = bytes(m.uc.mem_read(home.VA, C - home.VA))      # the names are the page's own
            for i, (job, name) in enumerate(zip(jobs, ('mcHeadA', 'mcHeadB'))):
                m.uc.mem_write(job, bytes(44))
                m.put(job + 8, home.VA + page.index(name.encode('utf-16le') + b'\0\0'))
                m.put(job, first if i else jobs[1])
                m.put(job + 4, jobs[0] if i else 0)
            if first:
                m.put(first + 4, jobs[1])
            m.put(0xB09578, jobs[0])
            m.put(C + 56, 9001)
        at, mine, seen = m.get(0xB09578), [], 0
        while at and seen < 64:
            if C <= at < C + 0xA4:
                mine.append(at)
            at, seen = m.get(at), seen + 1
        return mine

    def test_no_head_file_stays_open_when_the_page_closes(self):
        """b81 visit 12/24: START in the creator left them open; Change His Look then cleared the page's memory under the
        list and the game stopped at the first face it looked up."""
        m = self.machine()
        for _ in range(3):
            m.frame(A, budget=LONG)
        self.assertEqual(m.top(), m.own['home_look'])
        self.assertEqual(len(self.heads(m, plant=True)), 2)
        for tab in range(8):                                   # B from every page, back to the level
            m.put(m.own['home_creator'] + 16, tab)
            self.heads(m) or self.heads(m, plant=True)
            m.frame(B, budget=LONG)
            self.assertEqual((m.top(), self.heads(m)), (m.own['home_build'], []), tab)
            m.frame(A, budget=LONG)
            self.assertEqual(m.top(), m.own['home_look'])
        self.assertEqual(len(self.heads(m, plant=True)), 2)
        m.frame(START, budget=LONG)
        self.assertEqual(self.heads(m), [], 'START, the player is made')
        for row in (0, 2):
            m.select(row)
        m.select(1, budget=LONG)
        m.select(6)
        settings = m.top()
        for leave in (START, B):
            self.heads(m, plant=True)                          # whatever an earlier visit left
            m.select(4, budget=LONG)
            self.assertEqual((m.top(), self.heads(m)), (m.own['home_look'], []), 'cleared memory is off the list')
            m.frame(leave, budget=LONG)
            for tab in range(8):
                m.select(4, budget=LONG)
                m.put(m.own['home_creator'] + 16, tab)
                self.assertEqual(len(self.heads(m, plant=True)), 2)
                m.frame(leave, budget=LONG)
                self.assertEqual((m.top(), self.heads(m)), (settings, []), tab)

    def look_machine(self):
        m = self.machine()
        for _ in range(3):
            m.frame(A, budget=LONG)
        self.assertEqual(m.top(), m.own['home_look'])
        return m

    def hair_walk(self, m):
        seen = []
        for _ in range(40):
            record = m.record()
            now = (record[13] & 15, record[9] & 31, record[0x18] & 1)
            if now in seen:
                break
            seen.append(now)
            self.hair_row(m, 0)
        self.assertEqual(now, (0, 0, 0))
        return seen

    def test_hair_offers_only_what_the_disc_draws(self):
        m = self.look_machine()
        # every style the hair module draws is on the list, except the do-rag (its own row)
        near = {s.index: s.near for s in hair_styles.PIECE_STYLES if s.near is not None and s.key != 'durag' and s.index > 15}
        old = {(n, 0, 0) for n in range(2, 13)}
        self.hair_disc(m, None)
        self.assertEqual(self.hair_walk(m), [(0, 0, 0), (0, 0, 1)])
        self.hair_disc(m, 0)
        self.assertEqual(set(self.hair_walk(m)), old | {(0, 0, 0), (0, 0, 1)})
        for last in (18, 22, 28, 31):
            self.hair_disc(m, last)
            pieces = {(n, i - 15, 0) for i, n in near.items() if i <= last} | {(14, 0, 0), (15, 0, 0)}
            self.assertEqual(set(self.hair_walk(m)), old | pieces | {(0, 0, 0), (0, 0, 1)}, last)

    def test_helmet_row_offers_the_speedflex_only_on_a_disc_that_has_it(self):
        from mod_editor.core import nfl2k5_helmet_types as helmets
        m = self.look_machine()
        m.put(m.own['home_creator'] + 16, 3)
        m.put(m.own['home_creator'] + 20, 0)
        at = lambda: tuple(m.record()[i] for i in (0x0C, 0x0F))  # noqa: E731
        walk = lambda key, n: [(m.frame(key, budget=LONG), at())[1] for _ in range(n)]  # noqa: E731
        m.uc.mem_write(m.player + 0x0C, b'\x05')
        m.uc.mem_write(m.player + 0x0F, b'\x13')
        self.assertEqual(walk(RIGHT, 3), [(0x45, 0x13), (0x05, 0x13), (0x45, 0x13)], 'the released two')
        self.assertEqual(helmets.HOOK_VA, 0x8F062)
        m.uc.mem_write(helmets.HOOK_VA, b'\xe9')
        standard, older, flex = (0x05, 0x13), (0x45, 0x33), (0x45, 0x13)
        self.assertEqual((helmets.MODERN_OFFSET, helmets.MODERN_BIT, helmets.TYPE_OFFSET, helmets.TYPE_MASK), (0x0C, 0x40, 0x0F, 0xE0))
        self.assertEqual(at(), flex)
        self.assertEqual(walk(RIGHT, 4), [standard, older, flex, standard])
        self.assertEqual(walk(LEFT, 3), [flex, older, standard])

    def test_a_saved_helmet_stays_until_the_row_is_used(self):
        """An older career opens and closes the page: helmet, type and guardian cap are the bytes it had, with and without the
        SpeedFlex on the disc; the row shows what the disc draws for them."""
        from mod_editor.core import nfl2k5_helmet_types as helmets
        m = self.machine()
        for _ in range(3):
            m.frame(A, budget=LONG)
        m.frame(START, budget=LONG)
        for row in (0, 2):
            m.select(row)
        m.select(1, budget=LONG)
        m.select(6)
        for hook in (helmets.HOOK_RETAIL[:1], b'\xe9'):
            m.uc.mem_write(helmets.HOOK_VA, hook)
            for shell, kind in ((0x05, 0x13), (0x45, 0x13), (0x45, 0x33), (0x05, 0x33)):
                m.uc.mem_write(m.player + 0x0C, bytes([shell]))
                m.uc.mem_write(m.player + 0x0F, bytes([kind]))
                before = m.record()
                for leave in (START, B):
                    m.select(4, budget=LONG)
                    for tab in range(8):
                        m.put(m.own['home_creator'] + 16, tab)
                        m.frame(0, budget=LONG)
                    m.frame(leave, budget=LONG)
                    after = m.record()
                    self.assertEqual([after[i] for i in (0x0C, 0x0F, 0x53)], [before[i] for i in (0x0C, 0x0F, 0x53)])

    def test_long_wavy_hair_is_named_by_its_colour(self):
        """Styles 14 and 23 share the model: the lighter strands are the blond ones."""
        from PIL import Image
        bright = {}
        for number, key in ((14, 'strands_ash'), (23, 'strands_ash_blond')):
            style = next(s for s in hair_styles.PIECE_STYLES if s.index == number)
            self.assertIn(key, [getattr(style, f) for f in style.__dataclass_fields__])
            with Image.open(ROOT / 'data/nfl2k5_hair_styles/art' / f'piece_{key}.png') as image:
                rows = [p for p in image.convert('RGBA').resize((64, 64)).getdata() if p[3] > 100]
            bright[number] = sum(sum(p[:3]) for p in rows) / len(rows)
        self.assertGreater(bright[14], bright[23])
        source = (ROOT / 'tools/mycareer_home/creator.c').read_text()
        names = ''.join(part.split('"')[0] for part in source.split('hair_list[]="')[1].split(';')[0].replace('"\n  "', '').split('"')).split('\\0')
        values = source.split('hair_value[]={')[1].split('}')[0].replace('\n', '').split(',')
        named = {int(v, 0): n for v, n in zip(values, names)}
        self.assertEqual((named[14], named[0x80E]), ('LONG WAVY, BLOND', 'LONG WAVY, BROWN'))

    def test_headband_and_dorag_exclude_each_other(self):
        m = self.look_machine()
        self.hair_disc(m, None)
        self.hair_row(m, 1)                        # no such row without the hair pieces
        self.assertEqual(m.record()[9], 0)
        self.hair_disc(m, 28)
        band, rag = 1, 2
        step = lambda row: self.hair_row(m, row)
        bands = []
        for _ in range(3):
            step(band)
            bands.append(m.record()[9] >> 5)
        self.assertEqual(bands, [5, 6, 0])
        step(band), step(rag)
        self.assertEqual((m.record()[9], m.record()[13] & 15), (4, 13))
        step(band)
        self.assertEqual((m.record()[9], m.record()[13] & 15), (5 << 5, 0))
        step(rag), step(rag)
        self.assertEqual((m.record()[9], m.record()[13] & 15), (0, 0))

    def test_random_hair_gives_every_style_an_even_chance(self):
        """X on the HAIR page: every style the disc draws, but for the six older ones that look wrong on a bare head
        (the arrows keep them, test_hair_offers_only_what_the_disc_draws), comes about equally often, a headband on one
        man of five, the do-rag on one of eight."""
        from collections import Counter
        m = self.look_machine()
        for va in (0x70A10, 0x70A50, 0x48BC0):     # the game's own pad word, its "key is used up" and its dice
            m.replace_stub(va, None)
        by_hand = (6, 11, 5, 4, 9, 10)             # AFRO PUFF, LONG LOCS LIGHT ENDS, LONG and MULLET in brown and blond
        for last, styles, presses in ((31, 23, 600), (0, 7, 300)):
            self.hair_disc(m, last)
            hair, bands, rags, both = Counter(), Counter(), 0, 0
            for press in range(presses):
                m.put(m.own['home_creator'] + 16, 2)
                if not press % 5:                   # one of the six stands there, taken with the arrows
                    m.uc.mem_write(m.player + 9, bytes([m.record()[9] & 0xE0]))
                    m.uc.mem_write(m.player + 13, bytes([m.record()[13] & 0xF0 | by_hand[press // 5 % 6]]))
                m.put(0xB37A78, X)
                m.frame(0, budget=LONG)
                self.assertFalse(m.get(0xB37A78) & X)
                record = m.record()
                rag = record[9] & 31 == 4
                rags += rag
                bands[record[9] >> 5] += 1
                both += bool(rag and record[9] >> 5)
                if not rag:
                    hair[record[9] & 31, record[13] & 15, record[0x18] & 1] += 1
            self.assertEqual(both, 0, 'a headband does not go with a do-rag')
            self.assertEqual(len(hair), styles)
            self.assertFalse([h for h in hair if h[0] == 0 and h[1] in by_hand])
            self.assertLess(max(hair.values()), 3.2 * presses / styles)
            self.assertLess(hair[0, 0, 0], presses / 6)
            if not last:                            # no such rows without the hair pieces
                self.assertEqual((rags, set(bands)), (0, {0}))
                continue
            self.assertEqual(set(bands), {0, 5, 6})
            for share, wanted in ((bands[5] + bands[6], 5), (rags, 8)):
                self.assertTrue(presses / wanted / 1.6 < share < presses / wanted * 1.6, (bands, rags))


if __name__ == '__main__':
    unittest.main()
