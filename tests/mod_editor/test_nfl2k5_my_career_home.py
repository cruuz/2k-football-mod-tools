"""ui1: MyCareer Career Home (Noah 2026-10-17: "a test MyCareer new menu system/screen to push the limits").

Static: the extra-section install, exact replay, mutual exclusion with the music section, the unchanged
MyCareer bytes when Career Home is off, and the static checker over every descriptor, row and pointer.
Native (Unicorn, pinned USA XBE, retail ROST/FONT/LAYT/MRKS): opening Career Home, every row, the
Settings + Save sub-list, the Classic Apartment, B and quit, port 2, and the panel draw with real text,
glyph and vertex submission. No game boot, display, xemu or controller.
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core import nfl2k5_my_career_home as home
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_my_career_fixture import XBE, HAVE_UC
from tests.nfl2k5_supersim_draft_fixture import retail_bytes

MAIN_MENU, TEAM_SELECT, SAVE_LOAD = 0x515660, 0x51B908, 0x507EC8
HOME_ROWS = ['Play next game', 'Schedule', 'Practice', 'MyPlayer', 'Upgrades', 'Trade + Release',
             'Settings, Save + League']
OPTION_ROWS = ['Settings', 'Save', 'Sim to next appearance', 'Start MyPlayer', 'Change His Look', 'Around the League',
               'Quit to Menu']
CLASSIC_ROWS = ['Play next game', 'Practice', 'MyPlayer', 'Start MyPlayer', 'Upgrades', 'Settings', 'Save']
PANEL = (290, 84, 620, 310)  # x0, y0, x1, y1 in HUD text space


def reseal(buf):
    from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    return bytes(buf)


@unittest.skipUnless(XBE.is_file(), 'pinned USA XBE required')
class CareerHomeStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.career = mode.apply(retail_bytes())[0]
        cls.payload, cls.receipt = home.apply(cls.career)

    def test_section_geometry_status_and_replay(self):
        p = self.payload
        self.assertEqual(struct.unpack_from('<I', p, 0x11C)[0], space.SCALE_COUNT + 1)
        self.assertEqual(len(p), len(self.career))
        self.assertTrue(space.has_home_section(p))
        self.assertFalse(space.has_music(p))
        self.assertEqual((space.status(p), mode.status(p), home.status(p)), ('applied',) * 3)
        section = XbeImage(p).section(home.VA)
        self.assertEqual((section.start, section.raw, section.raw_size, section.flags),
                         (home.VA, home.RAW, home.SIZE, home.FLAGS))
        self.assertTrue(section.writable and section.executable)
        # Outside its own pages the old music gap stays zero; the header slot and names are the music slot's.
        self.assertFalse(any(p[home.RAW + home.SIZE:space.CODE2_RAW]))
        region = [r for r in space.layout(p)['regions'] if r.get('home')]
        self.assertEqual([(r['va'], r['size'], r['flags']) for r in region], [(home.VA, home.SIZE, home.FLAGS)])
        # Every byte that changed is in MyCareer's code allocation, the section, the header metadata or the
        # allocator directory page (its sealed code digest covers MyCareer's re-pointed template).
        code, _ = mode.legacy.allocations(p)
        image = XbeImage(p)
        lo = image.offset(code['va'])
        changed = [i for i, (a, b) in enumerate(zip(self.career, p)) if a != b]
        career = home.career_labels(p)
        first = home.first_sites(career, home.code_for(career)[1])
        outside = [i for i in changed if not (lo <= i < lo + 20480 or home.RAW <= i < home.RAW + home.SIZE
                                              or i < 0x1000 or space.SCALE_DIRECTORY <= i < space.SCALE_DIRECTORY + 0x1000
                                              # b81: the CPU passer's route-plan lookup is handed to home_plan
                                              or 0 <= i - image.offset(home.PLAN_VA) < 48
                                              # b82: First Person Football keeps MyPlayer's eyes (tools/mycareer_home/first.c)
                                              or any(0 <= i - image.offset(va) < len(old) for va, old, _ in first))]
        self.assertEqual(outside, [])
        again, receipt = home.apply(p)
        self.assertEqual((again, receipt['already_applied']), (p, True))
        # A reserve for later changes, no limit of the game (a full section is refused). 64 since First Person Football in a
        # career (tools/mycareer_home/first.c) lives here; the next larger thing gets the section one more page.
        # 32 since the repair of the lost play call: the section is closed for this release,
        # whoever changes it next needs a larger section first.
        self.assertGreater(self.receipt['spare_bytes'], 32)

    def test_off_leaves_mycareer_and_the_image_unchanged(self):
        self.assertEqual(struct.unpack_from('<I', self.career, 0x11C)[0], space.SCALE_COUNT)
        self.assertEqual(home.status(self.career), 'retail')
        code, data = mode.legacy.allocations(self.career)
        self.assertEqual(XbeImage(self.career).read(code['va'], 20480), mode.code_for(code['va'], data['va'])[0])
        self.assertFalse(any(self.career[home.RAW:space.CODE2_RAW]))

    def test_static_checker_covers_every_descriptor_row_and_pointer(self):
        receipt = home.check_static(self.payload)
        self.assertEqual(receipt['descriptors'], {'apartment': 'MyCareer Hub', 'home_classic': 'Apartment',
                                                  'home_options': 'Settings, Save + League', 'home_schedule': 'Season Schedule',
                                                  'home_league': 'Around the League', 'home_moves': 'Trade + Release',
                                                  'home_offers': 'Trade Offers', 'home_clubs': 'Choose Your Team'})
        self.assertEqual(receipt['rows']['home_moves'], ['Request Trade', 'Request Release', 'Back'])
        # mcs: the Schedule list is the image's regular weeks (17 on this retail-length image), then the playoffs.
        self.assertEqual(receipt['rows']['home_schedule'],
                         [f'Week {i}' for i in range(1, 18)] + ['Wild Card', 'Divisional', 'Conference', 'Super Bowl'])
        self.assertEqual(receipt['rows']['apartment'], HOME_ROWS)
        self.assertEqual(receipt['rows']['home_options'], OPTION_ROWS)
        self.assertEqual(receipt['rows']['home_classic'][:7], CLASSIC_ROWS)
        self.assertEqual(receipt['rows']['home_classic'][-3:], ['Quit to main menu', 'Team Rosters', 'League Leaders'])
        self.assertEqual(receipt['rows']['home_league'], ['Team Rosters', 'League Leaders', 'Classic Apartment', 'Back'])
        self.assertGreaterEqual(receipt['mycareer_spare_bytes'], 0)
        labels = home.code_for(home.career_labels(self.payload))[1]
        # Negative controls: a row action, a row label and a descriptor handler pointing anywhere else refuse.
        for name, offset in (('home_rows', 40), ('home_rows', 4), ('home_options', 8)):
            with self.subTest(field=(name, offset)):
                bad = bytearray(self.payload)
                at = home.RAW + labels[name] - home.VA + offset
                bad[at:at + 4] = struct.pack('<I', 0x11000)
                self.assertEqual(home.status(reseal(bad)), 'foreign')
                with self.assertRaises(ValueError):
                    home.check_static(reseal(bad))

    def test_foreign_section_and_template_bytes_refuse(self):
        bad = bytearray(self.payload)
        bad[home.RAW + home.HEADER + 100] ^= 1
        self.assertEqual(home.status(reseal(bad)), 'foreign')
        with self.assertRaises(ValueError):
            home.apply(reseal(bad))
        # A Career Home section without MyCareer's re-pointed Apartment is mixed, and the reverse too.
        mixed = bytearray(self.career)
        mixed[home.RAW:home.RAW + home.SIZE] = self.payload[home.RAW:home.RAW + home.SIZE]
        header = space.scale_music_slots()[0]
        mixed[header:header + 56] = self.payload[header:header + 56]
        mixed[0x11C:0x120] = self.payload[0x11C:0x120]
        self.assertEqual(home.status(bytes(mixed)), 'foreign')
        self.assertEqual(mode.status(bytes(mixed)), 'foreign')

    def test_code_writes_only_stack_buffers_and_the_descriptor_handler_word(self):
        """The memory-writes gate for this section: no absolute store anywhere in the machine code (it keeps all state
        on the stack); register-relative stores are the string builders' caller buffers and the two handler-word
        stores in home_handler (its own RWX descriptors and MyCareer's RW Apartment descriptor)."""
        from mod_editor.core import nfl2k5_my_career_home_code as assembly
        from mod_editor.core.nfl2k5_cave_oracle import absolute_writes
        end = assembly.LABELS['home_rodata']
        findings = absolute_writes(self.payload, [(home.CODE_VA, home.CODE_VA + end)])
        self.assertFalse([f for f in findings if f['detail'] == 'undecoded trailing bytes'])
        # b81 moves: the one absolute store target is this section's own run-time block (offers and row tables).
        own = home.code_for(home.career_labels(self.payload))[1]
        from mod_editor.core import nfl2k5_my_career_creator as creator
        blocks = [(own[name], own[name] + size) for name, size in (*home.MOVE_RAM, home.CALL_RAM, *creator.RAM)]
        # b81: native words the player creator and the call for the ball set as the native code does: the editor's "looks
        # changed" word, preview clock and position template words, MyCareer's prospect tier, the passer's read index.
        state = mode.legacy.allocations(self.payload)[1]['va']
        native = {0xCB8820, 0xCB882C, 0xCB8B98, 0xCB8B9C, 0xBE4810, state + 2744}
        # Change His Look keeps the five words MyCareer knows its player by (names, college, portrait) on the same man.
        native |= {state + word for word in (84, 88, 92, 100, 120)}
        # Practice for a backup: MyCareer's three words of his place (start_player sets them, practice_over puts them back)
        # and the action words of the old Apartment's Play and Practice rows (its first two, 52 bytes a row).
        native |= {state + word for word in (180, 184, 2748)}
        # "Waits for his snaps": nobody does on the Hub (home_frame). The Supersim setting beside it is written by a register.
        native.add(state + 2708)
        native |= {home.career_labels(self.payload)['hub_rows'] + 52 * row + 40 for row in (0, 1)}
        # His line during a game: the clip word of the 2D picture's camera (0xA83F20 + 0x24C). home_line writes the widescreen
        # step's own sign for "whole picture" there and puts back the 0 the game builds that camera with, in the same call.
        native.add(0xA8416C)
        # First Person Football in a career: the game's own "normal view" word, 2 while MyPlayer is on the bench (home_eyes).
        native.add(0xB5F484)
        # And MyCareer's own phase word: a career that was left keeps it at 3, home_eyes clears it outside a career.
        native.add(state + 24)
        # 0 for the length of home_eyes' own view change while a play call window is open, then its old value again: 0xA5B20 asks
        # it before it makes those windows anew.
        native.add(0xB665E0)
        fixed = [int(f['target'], 16) if isinstance(f['target'], str) else f['target'] for f in findings
                 if f['target'] is not None]
        self.assertTrue(fixed)
        self.assertEqual([hex(t) for t in fixed if t not in native and not any(lo <= t < hi for lo, hi in blocks)], [])
        starts = sorted((v, k) for k, v in assembly.LABELS.items() if v < end)
        def owner(va):
            offset = va - home.CODE_VA
            return [k for v, k in starts if v <= offset][-1]
        other = {owner(int(f['instruction'], 16)) for f in findings
                 if 'esp' not in f['detail'] and 'ebp' not in f['detail']}
        self.assertLessEqual(other, {'home_handler', 'put', 'ascii', 'number', 'stat_line', 'home_panel',
                                     'schedule_draw', 'home_schedule_open',
                                     # b81 moves: text buffers, the offer record and row tables (`row`, `fill_record`,
                                     # `search`, `build`), the pushed screen's native cursor word, MyPlayer's own price
                                     # (`fit_cap`) and his saved record put back after a refusal (`copy`).
                                     'man_name', 'club_name', 'header', 'ahead', 'row', 'fill_record', 'search', 'build',
                                     'home_trade_open', 'home_offer_take', 'home_release_open', 'home_club_take',
                                     'fit_cap', 'copy.constprop.0',
                                     # b81 passing: his row of the passer's target grid and the passer's commit block
                                     'home_plan', 'home_target',
                                     # and, a pass to him in the air, his control block (the flag that lets the game run him)
                                     'home_flight',
                                     # at the line, his own call: the side's play word (pinned below) and the passer's wait
                                     'his_call',
                                     # b81 player creator: the new player's record, the creator's own block and the
                                     # native editor's preview camera
                                     'accept', 'build_apply', 'build_draw', 'build_input', 'capitals.isra.0', 'creator_handler',
                                     'creator_open', 'customize', 'face_take', 'faces_open', 'finish', 'head_ready',
                                     'hair_take',
                                     'heads_close', 'home_look_open', 'look_frame', 'look_input', 'look_player', 'look_tab', 'row_step',
                                     'same_man',
                                     # practice for a backup: the depth bytes noted before and after (80 men at most), then
                                     # put back in the men's records (+41, his +82) while the club's list is unchanged
                                     'home_practice_open', 'depth_bytes', 'practice_over', 'home_frame',
                                     # the player's own Supersim setting, kept in the first and third of the practice's words (pinned below)
                                     'home_play_open',
                                     # his line during a game: the matrix of a plate or a word, on its caller's stack
                                     'line_place',
                                     # and the word's own print record, on line_put's stack
                                     'line_put',
                                     # and the camera's clip word, set and put back (pinned below)
                                     'home_line',
                                     # First Person Football: the game's normal view word (pinned above)
                                     'home_eyes',
                                     # MyPlayer's own depth byte: his empty second place (test_a_lost_place_counts...)
                                     'waits'})
        play = [f['detail'] for f in findings if owner(int(f['instruction'], 16)) == 'home_play_open' and 'esp' not in f['detail']]
        self.assertEqual(len(play), 2, play)
        self.assertRegex(' '.join(sorted(play)), r'^mov dword ptr \[(e\w\w) \+ 8\], e\w\w mov dword ptr \[\1\], e\w\w$')
        strip = [f['detail'] for f in findings if owner(int(f['instruction'], 16)) == 'home_line' and 'esp' not in f['detail']]
        self.assertEqual(['dword ptr [0xa8416c]'] * 2, [d.split(' ', 1)[1].split(',')[0] for d in strip], strip)
        # mcs: the Schedule opener's one store is the native cursor word of the screen it just pushed
        # (manager + 8 * depth + 4, the word the native list and the test harness's select() use).
        opener = [f['detail'] for f in findings if owner(int(f['instruction'], 16)) == 'home_schedule_open']
        self.assertEqual(len(opener), 1)
        self.assertRegex(opener[0], r'^mov dword ptr \[e[a-d]x\], e[a-d]x$')
        called = [f['detail'] for f in findings if owner(int(f['instruction'], 16)) == 'his_call' and 'esp' not in f['detail']]
        self.assertEqual(len(called), 1, called)      # the finder does not list fstp: the wait is held by test_b81_career_moves
        self.assertRegex(called[0], r'^or dword ptr \[e\w\w \+ 0x24\], 0x400$')
        handler = [f['detail'] for f in findings if owner(int(f['instruction'], 16)) == 'home_handler']
        labels = home.code_for(home.career_labels(self.payload))[1]
        self.assertEqual(handler, [f'mov dword ptr [eax + 8], {home.career_labels(self.payload)["mode_handler"]:#x}',
                                   f'mov dword ptr [eax + 8], {labels["home_handler"]:#x}'])

    def test_music_section_and_career_home_are_exclusive(self):
        from mod_editor.core import nfl2k5_music_storage as music
        with_music, _ = music.install(self.career, b'synthetic music records')
        self.assertTrue(space.has_music(with_music))
        self.assertEqual(home.status(with_music), 'retail')
        with self.assertRaises(ValueError):
            home.apply(with_music)
        with self.assertRaises(ValueError):
            music.install(self.payload, b'synthetic music records')


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'pinned USA XBE, ROST, FONT and Unicorn required')
class CareerHomeNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.nfl2k5_my_career_navigation_fixture import resources
        from tests.mod_editor.test_nfl2k5_my_career_frontend import retail_roster
        from nfl2k5_scorebug_projection import read_fonts
        cls.payload = home.apply(mode.apply(retail_bytes())[0])[0]
        cls.labels = home.code_for(home.career_labels(cls.payload))[1]
        cls.roster, cls.evidence = retail_roster(), resources()
        try:
            cls.fonts = read_fonts(XBE.parent / 'vc_53450030/0')
        except (OSError, ValueError) as exc:
            raise unittest.SkipTest(f'pinned retail FONT evidence unavailable: {exc}') from exc

    def machine(self, *, club=15, position=0, textures=True):
        from tests.nfl2k5_my_career_home_fixture import Machine
        m = Machine(self.payload)
        player = m.create(self.roster, club=club, position=position)
        m.capture(self.fonts, self.evidence, textures=textures)
        return m, player

    def dialogs(self, m):
        texts = []

        def ask():
            raw = bytes(m.uc.mem_read(m.reg('EDX'), 200))
            end = next(i for i in range(0, len(raw), 2) if raw[i:i + 2] == b'\0\0')
            texts.append(raw[:end].decode('utf-16le').replace('\x7f', ' '))
            m.ret(m.dialog_answer, pop=24)
        m.replace_stub(0x14E440, ask)
        return texts

    def inside(self, shot):
        x0, y0, x1, y1 = PANEL
        for strip in shot['quads'] + shot['glyphs']:
            for x, y, *_ in strip['verts']:
                self.assertTrue(x0 <= x <= x1 and y0 <= y <= y1, (x, y))

    def test_opening_career_home_draws_rows_tint_and_the_live_panel(self):
        m, player = self.machine()
        with m:
            self.assertEqual(m.top(), m.labels['apartment'])
            m.season_stats({4: 187, 35: 289, 76: 2214, 64: 17, 22: 6})
            m.put(m.manager + 8 * m.depth() + 4, 0)
            m.put(0xA84494, 0)          # b81: as the native load leaves the menu team (the profile's club would show)
            shot = m.screen()
            self.assertEqual(m.get(0xA84494), m.get(m.state + 2588))
            # Six sections and Quit, all inside the native seven-row window, the cursor tinted by MyCareer's hook.
            self.assertEqual(shot['rows'], HOME_ROWS)
            self.assertEqual(shot['selected'], ['Play next game'])
            self.assertEqual(m.get(m.labels['apartment'] + 8), self.labels['home_handler'])
            texts = [t['text'] for t in shot['texts']]
            team = m.get(m.root + 0x1C) + 15 * 500
            self.assertEqual(texts[1], 'QB  New York Giants')
            self.assertEqual(texts[2], str(m.call(0x246D90, ecx=player, edx=0)))
            self.assertEqual(texts[3:8], ['OVERALL', '0', 'XP', 'QB1', 'STARTER'])
            self.assertEqual(texts[8], 'NEXT GAME')
            slot = m.call('mode_next_fixture')
            row = bytes(m.uc.mem_read(0xE57C40 + 8 * slot, 8))
            nick = lambda i: m.string(m.get(m.get(0xE5786C + 4 * i) + 0x104))
            self.assertEqual(texts[9], f'{nick(row[2])} at {nick(row[1])}')
            self.assertTrue(texts[10].startswith(f'Week {slot // 17 + 1}. {row[3]}/{row[4]}/'))
            self.assertEqual(texts[11:], ['THIS SEASON', '187/289  2214 YDS  17 TD  6 INT'])
            self.inside(shot)
            # Club colours come from the retail accessors; every owned quad keeps the font's registered draw key.
            primary, secondary = m.call(0x68D70, ecx=team), m.call(0x68DC0, ecx=team)
            header = shot['quads'][0]
            self.assertEqual([v[4] & 0xFFFFFF for v in header['verts']],
                             [primary & 0xFFFFFF, secondary & 0xFFFFFF] * 2)
            key = m.get(m.get(0xA90ECC) + 0x44)
            self.assertTrue(all(q['key'] == key and q['primitive'] == 6 and q['vertex_mode'] == 0
                                and q['matrix'] == 0 and len(q['verts']) == 4 for q in shot['quads']))
            # Full-colour art: resident front-end textures found by name; nothing else is loaded.
            self.assertEqual(set(m.lookups), {'ghostlogo_h', 'position_photos_qb'})
            textured = {q['texture'] for q in shot['quads'] if q['texture']}
            self.assertEqual(textured, set(m.lookups.values()))
            photo = next(q for q in shot['quads'] if q['texture'] == m.lookups['position_photos_qb'])
            self.assertEqual([(v[5], v[6]) for v in photo['verts']], [(0, 0), (1, 0), (0, 1), (1, 1)])

    def test_every_career_home_row(self):
        m, player = self.machine()
        with m:
            pushed, cards = [], []
            m.select(0)
            self.assertEqual(m.top(), TEAM_SELECT)
        m, player = self.machine()
        with m:
            m.select(1)  # mcs: Schedule, then B back
            self.assertEqual(m.top(), self.labels['home_schedule'])
            m.frame(0x200)
            self.assertEqual(m.top(), m.labels['apartment'])
            m.replace_stub(0x6E390, lambda: (pushed.append(m.reg('EDX')), m.ret()))
            m.select(2)
            self.assertEqual(pushed, [m.labels['practice_menu']])
            m.replace_stub(0x6E390, None)
            m.replace_stub(0x320E90, lambda: (cards.append(m.reg('EDX')), m.ret(pop=4)))
            m.select(3)
            self.assertEqual(cards, [player])
            m.select(4)
            self.assertEqual(m.top(), m.labels['m3_upgrade_menu'])
            m.frame(0x200)  # B: native back (with Career Home, Upgrades has the back flag)
            self.assertEqual(m.top(), m.labels['apartment'])
            m.select(5)
            self.assertEqual(m.top(), self.labels['home_moves'])
            m.frame(0x200)
            self.assertEqual(m.top(), m.labels['apartment'])
            m.select(6)
            self.assertEqual(m.top(), self.labels['home_options'])
            self.assertEqual(m.screen()['rows'], OPTION_ROWS)
            texts = self.dialogs(m)
            m.dialog_answer = 3  # No
            m.select(6)
            self.assertEqual((m.top(), len(texts)), (self.labels['home_options'], 1))
            m.dialog_answer = 2  # Yes
            m.select(6)
            self.assertEqual((m.depth(), m.top()), (0, MAIN_MENU))
            self.assertEqual(m.get(m.state + 2672), 0)

    def test_settings_save_sub_list_and_classic_apartment(self):
        m, player = self.machine()
        with m:
            m.select(6)
            m.select(0)
            self.assertEqual(m.top(), m.labels['m3_settings_menu'])
            m.frame(0x200)
            self.assertEqual(m.top(), self.labels['home_options'])
            pushed = []
            m.replace_stub(0x6E390, lambda: (pushed.append(m.reg('EDX')), m.ret()))
            m.select(1)
            self.assertEqual(pushed, [SAVE_LOAD])
            m.replace_stub(0x6E390, None)
            started = []
            m.replace_stub(m.labels['start_player'], lambda: (started.append(1), m.ret()))
            m.select(3)
            self.assertEqual(started, [1])
            m.replace_stub(m.labels['start_player'], None)
            edited = []
            m.replace_stub(0x346730, lambda: (edited.append((m.reg('ECX') != 0, m.reg('EDX'))), m.ret()))
            m.replace_stub(0x6E390, lambda: (pushed.append(m.reg('EDX')), m.ret()))
            m.select(4)                             # the native Edit Player opens on him, the look pages on top of it
            self.assertEqual((edited, pushed[-1]), ([(True, player)], self.labels['home_look']))
            m.replace_stub(0x6E390, None)
            m.select(5)
            m.select(2)
            self.assertEqual(m.top(), self.labels['home_classic'])
            shot = m.screen()
            self.assertEqual(shot['rows'], CLASSIC_ROWS)  # the old nine-row Apartment, seven visible
            texts = [t['text'] for t in shot['texts']]
            self.assertEqual(len(texts), 2)
            self.assertIn('Off field: CPU plays', texts[0])
            self.assertTrue(texts[1].startswith('Week '))
            self.assertEqual(shot['quads'], [])
            m.frame(0x200)  # B from the Classic Apartment returns to Around the League, then to the sub-list
            self.assertEqual(m.top(), self.labels['home_league'])
            m.frame(0x200)
            self.assertEqual(m.top(), self.labels['home_options'])
            m.frame(0x200)
            self.assertEqual(m.top(), m.labels['apartment'])
            m.select(6)
            m.frame(0x200)  # B from the sub-list returns to Career Home
            self.assertEqual(m.top(), m.labels['apartment'])
            m.select(6)
            m.select(2)  # Sim to next appearance
            self.assertEqual(m.top(), TEAM_SELECT)
            self.assertEqual((m.get(m.state + 2696), m.get(m.state + 2708)), (2, 1))

    def test_b_on_career_home_asks_then_quits(self):
        m, _ = self.machine()
        with m:
            texts = self.dialogs(m)
            m.dialog_answer = 3
            m.frame(0x200)
            self.assertEqual(m.top(), m.labels['apartment'])
            m.dialog_answer = 2
            m.frame(0x200)
            self.assertEqual((m.depth(), m.top()), (0, MAIN_MENU))
            # The native quit question both times, then the game's own default-roster restore notice.
            self.assertEqual(texts[0], texts[1])
            self.assertIn('Quit now?', texts[0])

    def test_career_quarter_controls_save_independently_and_drive_the_next_match_clock(self):
        from mod_editor.core import nfl2k5_save_writer as writer
        from tests.nfl2k5_my_career_home_fixture import Machine

        m, _ = self.machine()
        with m:
            m.ui_heap()
            m.put(0xE6000C, 7)
            m.put(0xE60010, 15)
            m.select(6)   # Settings, Save + League
            m.select(0)   # Settings
            self.assertIn('Quarter Lengths', m.screen()['rows'])
            m.select(5)
            self.assertEqual(m.top(), m.labels['quarter_menu'])
            for _ in range(8):
                m.frame(0x08000000)   # right: played 7 to 15
            self.assertEqual((m.get(0xE6000C), m.get(0xE60010)), (15, 15))
            m.frame(0x02000000)       # down: simulated quarters
            m.frame(0x08000000)       # wrap 15 to 3
            m.frame(0x08000000)
            self.assertEqual((m.get(0xE6000C), m.get(0xE60010)), (15, 4))
            for _ in range(3):
                m.frame(0x200)
            self.assertEqual(m.top(), m.labels['apartment'])
            saved = m.native_save(budget=500000000)
            self.assertEqual(struct.unpack_from('<2I', saved, 0x8C), (15, 4))
            key = writer.derive_sig_key(self.payload)
            self.assertTrue(writer.verify_extra(key, saved, writer.sign_save(key, saved)))
        with Machine(self.payload) as cold:
            cold.cold(self.roster, saved)
            self.assertEqual((cold.get(0xE6000C), cold.get(0xE60010)), (15, 4))
            self.assertEqual(cold.top(), cold.labels['apartment'])
            cold.call(0x55F05, stop=0x55F61)
            self.assertEqual(struct.unpack('<f', cold.uc.mem_read(0xE602B0, 4))[0], 900)

    def test_loaded_career_roster_and_league_leaders_use_real_rows_and_return(self):
        from tests.nfl2k5_my_career_home_fixture import Machine

        with Machine(self.payload) as created:
            created.create(self.roster, club=15, preseason=False)
            source = created.native_save(budget=500000000)
        with Machine(self.payload) as league:
            league.cold(self.roster, source)
            # Play a real week-one CPU fixture to establish the season's first passing leaders.
            league.call(0xC7A20, ecx=0, edx=0, args=(league.manager,), budget=300000000)
            source = league.native_save(budget=500000000)
        with Machine(self.payload) as m:
            m.cold(self.roster, source)
            m.capture(self.fonts, self.evidence)
            m.ui_heap()
            for va in (0x27C820, 0x27CDF0, 0x27C830):
                m.replace_stub(va, None)  # real spreadsheet construct, populate and close
            m.select(6)
            m.select(5)
            self.assertEqual(m.screen()['rows'], ['Team Rosters', 'League Leaders', 'Classic Apartment', 'Back'])
            for row, dest in enumerate((mode.TEAM_ROSTERS, mode.LEAGUE_LEADERS)):
                m.select(row, budget=10000000)
                self.assertEqual(m.top(), dest)
                sheet = m.call(0xF31B0, ecx=m.manager)
                self.assertGreater(m.get(sheet + 0xA4), 0)
                self.assertTrue(m.get(sheet + 0x40))
                if row == 0:
                    self.assertEqual(m.get(0xACECD4), 15)
                m.frame(0x200, budget=5000000)
                self.assertEqual(m.top(), self.labels['home_league'])
            m.frame(0x200)
            m.frame(0x200)
            self.assertEqual(m.top(), m.labels['apartment'])
            self.assertEqual(m.get(m.state + 56), 15)

    def test_a_pad_in_port_2_drives_career_home_and_owns_myplayer(self):
        m, _ = self.machine()
        with m:
            port = 1  # Noah's pad: port 2; port 1 stays connected but idle
            m.replace_stub(0x709B0, lambda: m.ret(int(m.reg('ECX') in (0, port))))
            for va in (0xF3750, 0xF3780, 0xF3720):
                m.replace_stub(va, lambda: m.ret(m.inputs if m.reg('EDX') == port else 0, pop=4))
            for va in (0x70A10, 0x70A30, 0x709F0):
                m.replace_stub(va, lambda: m.ret(m.inputs if m.reg('ECX') == port else 0))
            m.select(6)
            self.assertEqual(m.top(), self.labels['home_options'])
            m.frame(0x200)
            self.assertEqual(m.top(), m.labels['apartment'])
            m.select(0)
            self.assertEqual(m.top(), TEAM_SELECT)
            self.assertEqual(m.get(m.state + 32), port)

    def test_backup_depth_long_name_and_other_positions_fit_the_panel(self):
        for club, position, stats, last in ((0, 0, {}, 'Abcdefghijklmnop'), (19, 3, {46: 64, 79: 911, 62: 7}, None),
                                            (28, 11, {50: 188, 47: 19, 23: 12}, None), (4, 13, {99: 17}, None)):
            with self.subTest(club=club, position=position):
                m, player = self.machine(club=club, position=position)
                with m:
                    m.season_stats(stats)
                    if last:
                        name = m.get(player + 20)
                        m.uc.mem_write(name, (last + '\0').encode('utf-16le'))
                    if position == 0:
                        m.put(m.state + 2744, 1)
                        m.put(m.state + 184, 1)
                        m.uc.mem_write(player + 41, bytes(((m.uc.mem_read(player + 41, 1)[0] & 3) | 0x24,)))
                    shot = m.screen()
                    self.assertEqual(shot['rows'], HOME_ROWS)
                    self.inside(shot)
                    texts = [t['text'] for t in shot['texts']]
                    if position == 0:
                        self.assertEqual(texts[6:8], ['QB2', 'BACKUP'])
                        self.assertEqual(texts[0], 'F. ' + last)
                    if position == 13:  # linemen have no position photo
                        self.assertNotIn('position_photos', ' '.join(m.lookups))
                    if position == 11:
                        self.assertEqual(texts[-1], '188 TKL  9.5 SACK  12 INT')

    def test_missing_art_or_font_skips_without_faulting(self):
        m, _ = self.machine(textures=False)
        with m:
            shot = m.screen()
            self.assertEqual(shot['rows'], HOME_ROWS)
            self.assertFalse(any(q['texture'] for q in shot['quads']))
            self.assertTrue(shot['quads'])
            m.put(0xA90ECC, 0)  # the panel's material source (font slot 0) absent: no quads, text still drawn
            shot = m.screen()
            self.assertEqual(shot['quads'], [])
            self.assertTrue(shot['texts'])
            self.assertEqual(m.get(m.labels['apartment'] + 8), self.labels['home_handler'])




@unittest.skipUnless(XBE.is_file(), 'pinned USA XBE required')
class CareerHomeUnionTests(unittest.TestCase):
    def test_every_allocator_owner_then_career_home_composes_and_replays(self):
        """The full-union gate stack without the music library (which takes the same section slot), then Career
        Home last as the Studio applies it: every owner stays applied and replays without a byte."""
        from unittest import mock
        import tests.nfl2k5_allocator_stack as stack
        calls = tuple(c for c in stack.owner_calls() if c[0] is not stack.music)
        with mock.patch.object(stack, 'owner_calls', lambda **_: calls):
            union, _ = stack.compose(retail_bytes(), scaleout=True)
        result, receipt = home.apply(union)
        self.assertEqual(home.status(result), 'applied')
        self.assertEqual([m.OWNER for m, kwargs in calls
                          if m.status(result) != 'applied' or m.apply(result, **kwargs)[0] != result], [])
        self.assertGreaterEqual(home.check_static(result)['mycareer_spare_bytes'], 0)
        self.assertEqual(home.apply(result)[0], result)


if __name__ == '__main__':
    unittest.main()
