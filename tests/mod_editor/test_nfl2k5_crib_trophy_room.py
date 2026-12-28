"""b778-xs1: the Crib keeps only the Trophy Room side (catalog popup skipped, the two shop rows removed)."""
from pathlib import Path
import importlib.util
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_crib_trophy_room as crib
from mod_editor.core import mod_build
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_my_career_fixture import XBE


def label(image, va):
    return image.read(va, 64).decode("utf-16-le", "replace").split("\0")[0]


@unittest.skipUnless(XBE.is_file(), "pinned USA XBE required")
class CribTrophyRoomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = XBE.read_bytes()
        cls.applied, cls.receipt = crib.apply(cls.retail)

    def test_status_edits_and_replay(self):
        self.assertEqual((crib.status(self.retail), crib.status(self.applied)), ("retail", "applied"))
        image = XbeImage(self.applied)
        self.assertEqual(image.read(0x277185, 2), bytes.fromhex("eb0e"))   # entering always goes to the room (state 3)
        self.assertEqual(image.read(0x2771FF, 2), bytes.fromhex("6a03"))   # first visit continues to the room
        self.assertEqual(crib.apply(self.applied)[0], self.applied)
        self.assertEqual(self.receipt["changed_bytes"], sum(a != b for a, b in zip(self.retail, self.applied)))
        from mod_editor.core.nfl2k5_bump_strength import _sections
        digests = [(x.header_offset + 36, x.header_offset + 56) for x in _sections(self.applied)]
        lo = image.offset(crib.OPTIONS, 6 * crib.ROW)
        sites = {image.offset(0x277185), image.offset(0x277185) + 1, image.offset(0x2771FF), image.offset(0x2771FF) + 1}
        sites |= {image.offset(va) + k for va in crib.OWNED_CALLS for k in range(5)}
        sites |= {image.offset(crib.SET_STATE[1]) + k for k in range(6)}
        sites |= {image.offset(crib.GATE_VA) + k for k in range(len(crib.gate_code()))}
        sites |= {image.offset(va) + k for _n, va, o, _w in crib.later_sites() for k in range(len(o))}
        for i, (a, b) in enumerate(zip(self.retail, self.applied)):
            if a != b:
                self.assertTrue(i in sites or lo <= i < lo + 6 * crib.ROW or any(x <= i < y for x, y in digests), hex(i))

    def test_no_place_in_the_room_opens_a_game_or_a_shop_item(self):
        applied, places = XbeImage(self.applied), {}
        word = lambda va: struct.unpack("<I", applied.read(va, 4))[0]
        for n in range(63):
            spot = word(0x51AD40 + 20 * n)
            if n in crib.SPOTS:
                self.assertEqual(spot, crib.SPOTS[n][0])                    # the object stays, the zoom reads its camera
            if spot and word(spot):
                places[n] = label(applied, word(spot + 8))
        self.assertEqual(sorted(places), [17, 18, 19, 21, 22])               # the five trophy cabinets
        self.assertTrue(all("Trophies" in text for text in places.values()), places)

    def test_a_disc_from_before_gets_the_places_too(self):
        earlier = bytearray(self.applied); image = XbeImage(self.retail)
        for _name, va, old, _new in crib.later_sites():
            earlier[image.offset(va):image.offset(va) + len(old)] = old
        self.assertEqual((crib.status(bytes(earlier)), len(crib.missing(bytes(earlier)))), ("applied", len(crib.later_sites())))
        self.assertEqual(crib.apply(bytes(earlier))[0], self.applied)

    def test_crib_owns_nothing_but_the_unlockables_check_is_kept(self):
        retail, applied = XbeImage(self.retail), XbeImage(self.applied)
        for va in crib.OWNED_CALLS:
            self.assertEqual(retail.read(va, 5), crib.owned_call(va))      # call 0x13FBA0 in retail
            self.assertEqual(applied.read(va, 5), bytes.fromhex("83c40431c0"))  # add esp, 4 ; xor eax, eax
            self.assertTrue(0x26C000 <= va < 0x27E000)                       # all inside the Crib module
        self.assertEqual(applied.read(0x10E912, 5), retail.read(0x10E912, 5))  # teams/stadiums/movies unlock check
        self.assertEqual(len(crib.OWNED_CALLS), 16)

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "Unicorn absent")
    def test_state_gate_turns_every_item_screen_into_the_room(self):
        import unicorn as uc
        from unicorn import x86_const as x86
        image = XbeImage(self.applied)
        hook = image.read(crib.SET_STATE[1], 6)
        self.assertEqual(crib.SET_STATE[1] + 5 + struct.unpack_from("<i", hook, 1)[0], crib.GATE_VA)
        body = image.read(crib.GATE_VA, len(crib.gate_code()))
        resume = crib.SET_STATE_RESUME
        for state in range(0, 40):
            m = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
            m.mem_map(0x274000, 0x1000); m.mem_write(crib.GATE_VA, body)
            m.mem_map(0x276000, 0x1000); m.mem_write(resume, b"\xf4")
            m.mem_map(0x3000000, 0x10000)
            esp = 0x3008000
            m.mem_write(esp, struct.pack("<II", 0x11223344, state))     # return address, the requested state
            m.reg_write(x86.UC_X86_REG_ESP, esp)
            m.reg_write(x86.UC_X86_REG_EAX, 0xCAFE0000 + state)
            m.reg_write(x86.UC_X86_REG_ECX, 0x5150)
            m.reg_write(x86.UC_X86_REG_EBP, 0x77)
            try:
                m.emu_start(crib.GATE_VA, resume, count=40)
            except uc.UcError:
                pass
            self.assertEqual(m.reg_read(x86.UC_X86_REG_EIP), resume, state)
            # after the replayed prologue: [ebp] = saved ebp, [ebp+4] = return address, [ebp+8] = the state
            ebp = m.reg_read(x86.UC_X86_REG_EBP)
            got = struct.unpack("<I", bytes(m.mem_read(ebp + 8, 4)))[0]
            self.assertEqual(got, 3 if state in crib.CUT_STATES else state, state)
            self.assertEqual(struct.unpack("<I", bytes(m.mem_read(ebp, 4)))[0], 0x77)
            self.assertEqual((m.reg_read(x86.UC_X86_REG_EAX), m.reg_read(x86.UC_X86_REG_ECX)), (0xCAFE0000 + state, 0x5150))
        self.assertEqual(set(crib.CUT_STATES) & {6, 7, 10, 11, 17}, set())   # trophies, user card, milestones stay

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "Unicorn absent")
    def test_the_lines_after_a_game_count_the_new_trophies(self):
        """The game's own sum over the milestones of this game (0x10F0A0) counts them now; before it added up their credits."""
        import unicorn as uc
        from unicorn import x86_const as x86
        for payload, want in ((self.retail, (0, 110, 50)), (self.applied, (0, 3, 1))):
            image, m = XbeImage(payload), uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
            m.mem_map(0x10000, 0x500000); m.mem_map(0xBA3000, 0x1000); m.mem_map(0x3000000, 0x10000)
            m.mem_write(0x10D000, image.read(0x10D000, 0x4000)); m.mem_write(0x4F8000, image.read(0x4F8000, 0x1000))
            for profile, reached in ((1, (3, 40, 238)), (2, (251,))):
                for i in reached:                                            # the bit "reached in this game"
                    at = 0xBA3A48 + 4 * ((i >> 5) + 24 * profile)
                    m.mem_write(at, struct.pack("<I", struct.unpack("<I", m.mem_read(at, 4))[0] | 1 << i % 32))
            for profile in (0, 1, 2):
                m.mem_write(0x3008000, struct.pack("<I", 0x20000))
                m.reg_write(x86.UC_X86_REG_ESP, 0x3008000); m.reg_write(x86.UC_X86_REG_EDI, profile)
                m.emu_start(0x10F0A0, 0x20000, count=200000)
                self.assertEqual(m.reg_read(x86.UC_X86_REG_EAX), want[profile], profile)
        shown = [w for _n, _va, _o, w in crib.credit_sites() if b"C\0r\0e\0d" in w or b"C\0R\0E\0D" in w]
        self.assertEqual(shown, [])

    def test_every_entry_stands_where_the_game_reads_it(self):
        """Each item number is the original's, at each of its places, and every entry has the original's name."""
        image = XbeImage(self.retail)
        word = lambda va: struct.unpack("<I", image.read(va, 4))[0]
        for name, item, *places in crib.CHEATS:
            for va in places:
                self.assertEqual(image.read(va - 1, 5), b"\xb9" + struct.pack("<I", item), name)            # mov ecx, item
        text = image.read(0xE71350, 0x218)
        for name, *_ in crib.CHEATS:
            self.assertIn(f'"{name}"'.encode("utf-16-le"), text)
        for name, item, va in crib.CELEBRATIONS:
            self.assertEqual((word(va), label(image, word(va + 4))), (item, name))
        for name, number, item, va in crib.TEAMS:
            self.assertEqual((word(va - 4), word(va)), (number, item), name)
        for name, code, item, va in crib.STADIUMS:
            self.assertEqual((label(image, word(va - 4)), word(va)), (code, item), name)
        for i, (item, (name, photo)) in enumerate(crib.HIDDEN_PLAYERS.items()):
            self.assertEqual((word(0x4F87AC + 8 * i), word(0x4F87B0 + 8 * i)), (item, photo), name)

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "Unicorn absent")
    def test_cheats_and_celebrations_are_free_and_nothing_else(self):
        """The game's own question "is item N owned" (0x10E8F0) for a profile that bought nothing."""
        import unicorn as uc
        from unicorn import x86_const as x86
        for payload, free in ((self.retail, False), (self.applied, True)):
            image, m = XbeImage(payload), uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
            m.mem_map(0x10000, 0x600000); m.mem_map(0x3000000, 0x10000); m.mem_map(0xA97000, 0x1000)
            m.mem_map(0xACF000, 0x1000); m.mem_write(0x274000, image.read(0x274000, 0x1000))
            m.mem_write(0x10E000, image.read(0x10E000, 0x1000)); m.mem_write(0x585000, image.read(0x585000, 0xE00))
            m.mem_write(0xA97000, image.read(0xA97000, 0x1000)); m.mem_write(0x77560, b"\x31\xc0\xc3")      # nobody has signed in
            def ask(va, ecx=0):
                m.mem_write(0x3008000, struct.pack("<I", 0x20000)); m.reg_write(x86.UC_X86_REG_ESP, 0x3008000)
                m.reg_write(x86.UC_X86_REG_ECX, ecx); m.emu_start(va, 0x20000, count=5000); return m.reg_read(x86.UC_X86_REG_EAX)
            word = lambda va: struct.unpack("<I", image.read(va, 4))[0]
            for name, _item, first, second in crib.CHEATS:
                self.assertEqual((ask(0x10E8F0, word(first)), ask(0x10E8F0, word(second))), (free, free), name)
            for name, _item, va in crib.CELEBRATIONS:
                self.assertEqual(ask(0x10E8F0, word(va)), free, name)
            for name, number, _item, _va in crib.TEAMS:                       # all nine have been played
                self.assertEqual(ask(0x10E960, number), free, name)
            for name, code, _item, va in crib.STADIUMS:                       # ESPN Stadium is the Seamen's and stays closed
                self.assertEqual(ask(0x10E8F0, word(va)), free and name != "ESPN Stadium", name)
            for item in crib.HIDDEN_PLAYERS:
                self.assertEqual(ask(0x10E8F0, item), 0)

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "Unicorn absent")
    def test_four_teams_leave_the_seamens_stadium(self):
        """Every team in every stadium through the game's own setter, for a list with and without the new home."""
        import unicorn as uc
        from unicorn import x86_const as x86
        regs = [getattr(x86, f"UC_X86_REG_{r}") for r in ("EAX", "ECX", "EDX", "EBX", "ESI", "EDI", "EBP", "ESP")]
        four, base, team = (0x21, 0x5C, 0x5D, 0x5E), 0x3001000, 0x3000100
        for payload in (self.retail, self.applied):
            image, m = XbeImage(payload), uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
            m.mem_map(0x70000, 0x10000); m.mem_map(0x270000, 0x10000); m.mem_map(0xE5F000, 0x1000); m.mem_map(0xB72000, 0x1000)
            m.mem_map(0x3000000, 0x10000)
            m.mem_write(0x77000, image.read(0x77000, 0x1000)); m.mem_write(0x274000, image.read(0x274000, 0x1000))
            def ask(number, record, ids, home=team):
                m.mem_write(0xB72918, struct.pack("<I", 0x3000000)); m.mem_write(0x3000010, struct.pack("<II", len(ids), base))
                for i, x in enumerate(ids):
                    m.mem_write(base + 0x80 * i, bytes(0x7C) + bytes((x, 0, 0, 0)))
                m.mem_write(team + 0x118, struct.pack("<H", number)); m.mem_write(0xE5FE68, struct.pack("<I", home))
                values = [0x11111111, record, 0x22222222, 0x33333333, 0x44444444, 0x55555555, 0x66666666, 0x3008000]
                m.mem_write(0x3008000, struct.pack("<I", 0x78000))
                for r, v in zip(regs, values):
                    m.reg_write(r, v)
                m.emu_start(0x77470, 0x78000, count=2000)
                self.assertEqual([m.reg_read(r) for r in regs], values[:-1] + [0x3008004])       # nothing else is touched
                return struct.unpack("<I", m.mem_read(0xE5FE64, 4))[0]
            ids = list(range(40)) + [40, 45, 36 + 64, 48, 95, 96, 97, 98, 99]
            at = {x: base + 0x80 * i for i, x in enumerate(ids)}
            for number in (*range(0x64), 230, 0xFC):
                for x in (0, 1, 36, 40, 48, 99):
                    moved = payload is self.applied and number in four and x == 48
                    self.assertEqual(ask(number, at[x], ids), at[crib.HOME_OF_THE_FOUR] if moved else at[x], (number, x))
            self.assertEqual(ask(0x5C, base, [48, 1]), base)                       # a list without the new home
            self.assertEqual(ask(0x5C, base, [48], home=0), base)                  # no home team yet
            self.assertEqual(ask(0x5C, 0, ids), 0)                                 # no stadium

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "Unicorn absent")
    def test_celebrity_teams_come_by_choice_never_by_chance(self):
        """The game's own list steps, RANDOM TEAM's spin, the demo's draw and the list of created teams, over all of a roster's types."""
        import unicorn as uc
        from unicorn import x86_const as x86
        # number and type as in the game's roster: 32 clubs, two made teams with players, nine celebrity teams, nine squads
        teams = [(i, 0) for i in range(32)] + [(0x5A, 2), (0x5B, 2)] + [(n, 5) for _x, n, *_y in crib.TEAMS] + [(0x28 + i, 1) for i in range(9)]
        root, table, count = 0x3000000, 0x3001000, len(teams)
        nine = {n for n, kind in teams if kind == 5}
        for payload in (self.retail, self.applied):
            image, m = XbeImage(payload), uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
            m.mem_map(0x10000, 0x600000); m.mem_map(0xA97000, 0x1000); m.mem_map(0xACF000, 0x1000); m.mem_map(0xB72000, 0x1000)
            m.mem_map(0xE5F000, 0x2000); m.mem_map(root, 0x20000)
            for at, size in ((0x48000, 0x1000), (0x77000, 0x1000), (0xBF000, 0x2000), (0xE2000, 0x1000), (0x10E000, 0x1000), (0x274000, 0x1000),
                             (0x2C0000, 0x2000), (0xA97000, 0x1000)):
                m.mem_write(at, image.read(at, size))
            m.mem_write(0x77560, b"\x31\xc0\xc3"); m.mem_write(0x128C70, b"\x31\xc0\xc3")               # nobody signed in, no network
            m.mem_write(0xB72918, struct.pack("<I", root)); m.mem_write(root + 0x18, struct.pack("<II", count, table))
            for i, (n, kind) in enumerate(teams):
                row = bytearray(500); struct.pack_into("<H", row, 0x118, n); row[0x11C] = 53; struct.pack_into("<I", row, 0x128, kind)
                m.mem_write(table + 500 * i, bytes(row))
            number = lambda at: teams[(at - table) // 500][0] if at else None
            word = lambda at, v=None: struct.unpack("<I", m.mem_read(at, 4))[0] if v is None else m.mem_write(at, struct.pack("<I", v))
            def ask(va, ecx=0, edx=0, *stack):
                m.mem_write(0x3018000, struct.pack("<I", 0x20000) + b"".join(struct.pack("<I", v) for v in stack))
                m.reg_write(x86.UC_X86_REG_ESP, 0x3018000); m.reg_write(x86.UC_X86_REG_ECX, ecx); m.reg_write(x86.UC_X86_REG_EDX, edx)
                m.emu_start(va, 0x20000, count=2000000); return m.reg_read(x86.UC_X86_REG_EAX)
            word(0xACF614, 1)                                                      # Play Now
            mask = ask(0x2C0D60); self.assertEqual(mask, 0x5F)
            by_hand, at = set(), table
            for _ in range(count):
                at = ask(0x778C0, at, mask); by_hand.add(number(at))
            self.assertEqual(nine & by_hand, nine if payload is self.applied else set())
            size = ask(0x779E0, mask)
            # the spin: one step of each side for every number the dice can show, from a club and from a celebrity team
            m.mem_write(0x2C1780, b"\x89\x0d" + struct.pack("<I", 0xACF63C) + b"\xc3")
            m.mem_write(0x2C17C0, b"\x89\x0d" + struct.pack("<I", 0xACF640) + b"\xc3")
            for spin, left, side in ((0x2C1AC0, 0xACF680, 0xACF63C), (0x2C1B10, 0xACF684, 0xACF640)):
                drawn = set()
                for start in (0, 36):
                    for dice in range(count):
                        m.mem_write(0x48B50, b"\xb8" + struct.pack("<I", dice) + b"\xc3"); m.ctl_remove_cache(0x48B50, 0x48B60)
                        word(0xACF680, 0); word(0xACF684, 0); word(left, 10); word(side, table + 500 * start)
                        ask(spin, 0, 0, 1); drawn.add(number(word(side)))
                self.assertEqual(drawn & nine, set()); self.assertEqual(drawn, by_hand - nine)
            word(0xACF680, 0); word(0xACF684, 0)
            self.assertEqual(ask(0x779E0, mask), size)                             # the spin leaves nothing behind
            demo = {number(ask(0xC09B0, i)) for i in range(ask(0xC0960))}
            self.assertEqual(demo, set(range(32)) | {0x5A, 0x5B})
            self.assertEqual({number(ask(0xC0010, i, 1)) for i in range(count)}, {0x5A, 0x5B, None})        # Create Team's list

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "Unicorn absent")
    def test_a_league_game_starts_without_cheats(self):
        import unicorn as uc
        from unicorn import x86_const as x86
        image = XbeImage(self.applied)
        for mode in range(10):
            m = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
            m.mem_map(0x100000, 0x200000); m.mem_map(0xE5F000, 0x2000); m.mem_map(0x3000000, 0x10000)
            m.mem_write(0x110000, image.read(0x110000, 0x2000)); m.mem_write(0x274000, image.read(0x274000, 0x1000))
            asked = []
            m.mem_write(0x10DFF0, b"\xc3"); m.hook_add(uc.UC_HOOK_CODE, lambda *a: asked.append(1), begin=0x10DFF0, end=0x10DFF0)
            m.mem_write(0xE5FF80, struct.pack("<I", mode)); m.mem_write(0xE601D4, struct.pack("<10I", *[1] * 10))
            m.reg_write(x86.UC_X86_REG_ESP, 0x3008000)
            m.emu_start(0x110FC0, 0x110FC5, count=100)
            self.assertEqual((asked, m.reg_read(x86.UC_X86_REG_ESP)), ([1], 0x3008000))
            want = [1] + [0 if mode in (6, 7) else 1] * 8 + [1]                 # only the eight switches
            self.assertEqual(list(struct.unpack("<10I", m.mem_read(0xE601D4, 40))), want, mode)

    def test_rebuild_drops_the_four_game_files_only_with_the_cut(self):
        from mod_editor.core import nfl2k5_crib_reclaim as reclaim
        self.assertEqual(set(reclaim._cuts(False)), {i for i, *_ in reclaim.MOVIES})
        cuts = reclaim._cuts(True)
        self.assertEqual(set(cuts) - {i for i, *_ in reclaim.MOVIES}, {4249, 4250, 4264, 4271})
        self.assertTrue(all(cuts[i] == reclaim.GAME_TOMBSTONE for i in (4249, 4250, 4264, 4271)))
        self.assertEqual(sum(size for _i, _n, size, _d in reclaim.GAMES), 7274432)
        self.assertFalse(reclaim._games_wanted(self.retail))
        self.assertTrue(reclaim._games_wanted(self.applied))

    def test_options_keep_user_card_milestones_and_exit(self):
        retail, applied = XbeImage(self.retail), XbeImage(self.applied)
        rows = lambda img: [(struct.unpack_from("<I", img.read(crib.OPTIONS + i * crib.ROW, 4))[0],
                             struct.unpack_from("<I", img.read(crib.OPTIONS + i * crib.ROW + 4, 4))[0]) for i in range(6)]
        self.assertEqual([label(retail, l) for k, l in rows(retail)[:5]],
                         ["User Card", "Catalogs", "Crib Items", "Milestone Info", "Exit"])
        after = rows(applied)
        self.assertEqual([k for k, _ in after[:4]], [0, 0, 9, 3])
        self.assertEqual([label(applied, l) for _, l in after[:3]], ["User Card", "Milestone Info", "Exit"])
        self.assertFalse(any(applied.read(crib.OPTIONS + 4 * crib.ROW, 2 * crib.ROW)))
        # the kept rows are the retail rows byte for byte (submenus and the Exit action unchanged)
        for new, old in ((0, 0), (1, 3), (2, 4)):
            self.assertEqual(applied.read(crib.OPTIONS + new * crib.ROW, crib.ROW), retail.read(crib.OPTIONS + old * crib.ROW, crib.ROW))

    def calls(self, program, waiting=0, wait=1.0, step=2.0):
        """(boxes that came, call waiting, seconds left) after the game's own 0xEA050, once around, for the first profile."""
        import unicorn as u
        from unicorn import x86_const as x
        uc = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
        uc.mem_map(0, 0x2000000)
        for s in XbeImage(program).sections:
            uc.mem_write(s.start, bytes(program[s.raw:s.raw + s.raw_size]))
        boxes = []
        def answer(va, value, drop=0, act=None):
            def hit(*_):
                sp = uc.reg_read(x.UC_X86_REG_ESP)
                if act:
                    act()
                uc.reg_write(x.UC_X86_REG_EAX, value)
                uc.reg_write(x.UC_X86_REG_EIP, struct.unpack("<I", uc.mem_read(sp, 4))[0])
                uc.reg_write(x.UC_X86_REG_ESP, sp + 4 + drop)
            uc.hook_add(u.UC_HOOK_CODE, hit, begin=va, end=va)
        # no film, not in the room, a VIP who has a history (number 0), no other box, the picture and the words of the box
        for va, value, drop in ((0x64BF0, 0, 0), (0x270BA0, 0, 0), (0x77560, 0x1F00000, 0), (0x196DE0, 0, 0), (0x191D20, 0, 0),
                                (0x24AD80, 0, 0), (0x449E0, 0, 4), (0x24AD60, 0, 0), (0x1926A0, 0, 0), (0x4A400, 0, 4)):
            answer(va, value, drop)
        answer(0x24ADB0, 0, 4, lambda: boxes.append(1))
        answer(0xE9FF0, 3, 4)                                                     # who calls: number 3
        uc.mem_write(0xBCAC84, struct.pack("<fII", wait, 0, waiting))
        uc.mem_write(0x1FF0000, struct.pack("<If", 0x1FE0000, step))
        uc.reg_write(x.UC_X86_REG_ESP, 0x1FF0000)
        uc.emu_start(0xEA050, 0x1FE0000, count=20000)
        self.assertEqual((uc.reg_read(x.UC_X86_REG_EIP), uc.reg_read(x.UC_X86_REG_ESP)), (0x1FE0000, 0x1FF0008))
        left, caller, now = struct.unpack("<fII", uc.mem_read(0xBCAC84, 12))
        return len(boxes), caller, now, left

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "needs unicorn")
    def test_nobody_is_called_to_the_cut_room_at_64_mb(self):
        lite, receipt = crib.apply(self.retail, no_call=True)
        self.assertEqual([crib.phone_call(p) for p in (self.retail, self.applied, lite)], ["comes", "comes", "never"])
        self.assertEqual(self.calls(self.applied)[:3], (1, 3, 1))                 # the box comes and a call waits
        self.assertEqual(self.calls(lite), (0, 0, 0, 1.0))                        # no box, no call, nothing written
        self.assertEqual(self.calls(lite, waiting=1), self.calls(self.applied, waiting=1))    # a call an old profile still holds: as before
        # nothing else than the two places and the checksum; again and over a disc made before; without the word nothing changes
        image, other = XbeImage(self.applied), XbeImage(lite)
        self.assertEqual([va for va in range(0xEA000, 0xEA800) if image.read(va, 1) != other.read(va, 1)],
                         [0xEA0A2, 0xEA0A3, 0xEA410, 0xEA411, 0xEA412])
        self.assertEqual((crib.apply(self.applied, no_call=True)[0], crib.apply(lite, no_call=True)[0], crib.apply(lite)[0]), (lite,) * 3)
        self.assertEqual(crib.status(lite), "applied")
        for va, byte in ((0xEA0A2, 0x0F), (0xEA410, 0x56)):
            bad = bytearray(lite)
            bad[image.offset(va)] = byte
            with self.subTest(va=hex(va)), self.assertRaises(ValueError):
                crib.apply(bytes(bad), no_call=True)

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "needs unicorn")
    def test_no_phone_rings_beside_the_trophy_room_at_64_mb(self):
        """A VIP saved with a waiting call or message: the main menu asks 0xEA410 whether to show the red phone."""
        import unicorn as u
        from unicorn import x86_const as x
        lite, _receipt = crib.apply(self.retail, no_call=True)
        def phone(program, number, caller, waiting, message):
            uc = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
            uc.mem_map(0, 0x2000000)
            for s in XbeImage(program).sections:
                uc.mem_write(s.start, bytes(program[s.raw:s.raw + s.raw_size]))
            uc.mem_write(0xBCAC88 + number * 0x3E78, struct.pack("<II", caller, waiting))
            uc.mem_write(0xBCAC98 + number * 0x3E78, struct.pack("<I", message))
            uc.mem_write(0x1FF0000, struct.pack("<I", 0x1FE0000))
            uc.reg_write(x.UC_X86_REG_ESP, 0x1FF0000)
            uc.reg_write(x.UC_X86_REG_ECX, number)
            uc.reg_write(x.UC_X86_REG_ESI, 0x1234)
            uc.emu_start(0xEA410, 0x1FE0000, count=200)
            self.assertEqual((uc.reg_read(x.UC_X86_REG_ESP), uc.reg_read(x.UC_X86_REG_ESI)), (0x1FF0004, 0x1234))
            return uc.reg_read(x.UC_X86_REG_EAX)
        for number in (0, 3):
            for state, before in (((0, 0, 0), 0), ((2, 1, 0), 1), ((0, 0, 1), 1), ((2, 1, 1), 1)):
                with self.subTest(number=number, state=state):
                    self.assertEqual((phone(self.applied, number, *state), phone(lite, number, *state)), (before, 0))

    def test_the_build_ends_the_call_at_64_mb_only(self):
        from types import SimpleNamespace
        from unittest import mock
        for memory, after in ((64, "never"), (128, "comes")):                     # 128 MB: the profile pages do it afterwards
            disc = [self.retail]
            with mock.patch.object(mod_build, "_xbe_bytes", lambda _t: disc[0]), \
                    mock.patch.object(mod_build, "_write_xbe_bytes", lambda _t, p: disc.__setitem__(0, p)):
                mod_build._apply_crib_trophy_room(SimpleNamespace(crib_trophy_room=True, console_memory=memory), Path("x"),
                                                  {"steps": [], "result": {}}, lambda *_: None)
            with self.subTest(memory=memory):
                self.assertEqual((crib.status(disc[0]), crib.phone_call(disc[0])), ("applied", after))
        self.assertEqual(disc[0], self.applied)

    def test_the_128_mb_pages_use_the_same_place(self):
        from mod_editor.core import nfl2k5_profile_pages as pages
        self.assertEqual(crib.PHONE[1:], (pages.CALL, pages.CALL_BEFORE, pages.CALL_NEVER))
        # LITE has no such pages: they read as not there, with the call ended by the cut of the Crib too, and by nothing else
        lite = crib.apply(self.retail, no_call=True)[0]
        self.assertEqual([pages.status(p) for p in (self.retail, self.applied, lite)], ["retail"] * 3)
        alone, at = bytearray(self.retail), XbeImage(self.retail).offset(pages.CALL)
        alone[at:at + 6] = pages.CALL_NEVER
        self.assertEqual(pages.status(bytes(alone)), "foreign")

    def test_foreign_and_mixed_refuse(self):
        image = XbeImage(self.applied)
        for va in (0x277185, 0x2771FF, crib.OPTIONS + 4):
            bad = bytearray(self.applied)
            bad[image.offset(va)] ^= 1
            with self.subTest(va=hex(va)):
                self.assertEqual(crib.status(bytes(bad)), "foreign")
                with self.assertRaises(ValueError):
                    crib.apply(bytes(bad))
        mixed = bytearray(self.retail)
        mixed[XbeImage(self.retail).offset(0x277185)] = 0xEB
        self.assertEqual(crib.status(bytes(mixed)), "foreign")

    def test_build_option_presets(self):
        self.assertFalse(mod_build.BuildPlan.__dataclass_fields__["crib_trophy_room"].default)
        for name in ("softdrink_basic", "softdrink_advanced", "softdrink_experimental"):
            self.assertTrue(mod_build.PRESETS[name]["crib_trophy_room"], name)


if __name__ == "__main__":
    unittest.main()
