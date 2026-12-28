"""Real stadium sounds (nfl2k5_stadium_sound): the table, the installer and the runtime on the game's own executable."""
from __future__ import annotations

import hashlib
import os
import struct
import sys
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_stadium_sound as s
from mod_editor.core import nfl2k5_stadium_sound_library as library
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_bump_strength import _sections
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE", ""))
M = {name: i for i, name in enumerate(s.MOMENTS)}
GIANTS, JETS, TEXANS = 18, 19, 37


def clips():
    """Three Giants third downs, one Giants sack, one Jets touchdown, one shared sack and one shared third down."""
    rows = [(GIANTS, "3RD", 3), (GIANTS, "3RD", 5), (GIANTS, "3RD", 7), (GIANTS, "SCK", 11), (GIANTS, "KO", 13),
            (JETS, "TD", 17), (s.TEXANS_ROW, "SCK", 19), (s.SHARED_ROW, "SCK", 23), (s.SHARED_ROW, "3RD", 29)]
    return [s.Clip(row, M[name], bytes([row]) * (blocks * s.BLOCK)) for row, name, blocks in rows]


class TableTests(unittest.TestCase):
    def test_layout_places_clips_back_to_back_and_pads_files(self):
        table, files = s.layout(clips())
        self.assertEqual(set(files), {GIANTS, JETS, s.TEXANS_ROW, s.SHARED_ROW})
        self.assertTrue(all(len(data) % s.SECTOR == 0 for data in files.values()))
        self.assertEqual(s.table_rows(table)[GIANTS],
                         [(M["3RD"], 0, 3), (M["3RD"], 3, 5), (M["3RD"], 8, 7), (M["SCK"], 15, 11), (M["KO"], 26, 13)])
        self.assertEqual(s.appended_files(files)[0][0], "stsnd18.bin")

    def test_layout_refuses_what_does_not_fit(self):
        with self.assertRaises(s.StadiumSoundError):
            s.layout([s.Clip(0, 0, bytes(35))])
        with self.assertRaises(s.StadiumSoundError):
            s.layout([s.Clip(0, 0, bytes(36))] * (s.CLIPS + 1))
        with self.assertRaises(s.StadiumSoundError):
            s.layout([s.Clip(0, 0, bytes(36 * 0x10000))])

    def test_page_keeps_a_reserve(self):
        self.assertGreaterEqual(s.CODE_SIZE - s.TABLE_AT - s.TABLE_BYTES, 200)
        self.assertLessEqual(len(s.runtime.CODE), s.TABLE_AT)

    def test_identities(self):
        self.assertEqual([s.row_for(i) for i in (0, 18, 30, 31, 37, 230)], [0, 18, 30, 32, 31, 32])


@unittest.skipUnless(XBE.is_file(), "needs the retail executable")
class InstallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = XBE.read_bytes()
        cls.table, _files = s.layout(clips())
        cls.patched, cls.receipt = s.apply(cls.retail, cls.table)

    def test_install_replay_and_refusals(self):
        self.assertEqual((s.status(self.retail), s.status(self.patched)), ("retail", "applied"))
        again, receipt = s.apply(self.patched, self.table)
        self.assertEqual((again, receipt["status"]), (self.patched, "already_applied"))
        self.assertEqual(s.installed_table(self.patched), self.table)
        with self.assertRaises(s.StadiumSoundError):
            s.apply(self.patched, s.layout(clips()[:1])[0])
        broken = bytearray(self.retail)
        broken[XbeImage(self.retail).offset(0x13CA40, 1)] ^= 1
        self.assertEqual(s.status(bytes(broken)), "foreign")

    def test_writes_only_its_page_its_state_and_its_two_sites(self):
        """On an executable that already has other owners: no other mapped byte changes and no address moves."""
        base, _ = space.apply(self.retail, (space.SIM_INT_TAIL_REQUEST, space.COMP_PICKS_REQUEST,
                                            space.COMP_PICKS_STATE_REQUEST), scaleout=True)
        after, _ = s.apply(base, self.table)
        old, new = ({(r["owner"], r["kind"], r["va"], r["size"]) for r in space.layout(x)["allocations"]}
                    for x in (base, after))
        self.assertFalse(old - new)
        self.assertEqual({r[0] for r in new - old}, {s.OWNER, s.STATE_OWNER})
        state = s.allocations(after)[s.STATE_OWNER]["va"]
        allowed = [(s.CODE_VA, s.CODE_SIZE), (state, s.STATE_SIZE)] + [(va, len(was)) for _n, va, was, _w in s.sites()]
        self.assertEqual(allowed[0], (0x154F000, 0x1000))
        # the allocator's own two directory pages list the new rows; nothing else may change
        directory = next(r for r in space.layout(after)["allocations"] if r["kind"] == "read_only")
        self.assertEqual(directory["owner"], space.DIRECTORY_OWNER)
        allowed += [(directory["va"], space.PAGE), (space.POOL_VA, space.PAGE)]
        stray = []
        for section in _sections(after):
            before = {q.virtual_address: q for q in _sections(base)}.get(section.virtual_address)
            for i in range(section.raw_size):
                byte = after[section.raw_offset + i]
                was = base[before.raw_offset + i] if before is not None and i < before.raw_size else 0
                va = section.virtual_address + i
                if byte != was and not any(start <= va < start + size for start, size in allowed):
                    stray.append(hex(va))
        self.assertEqual(stray, [], f"{len(stray)} stray bytes")

    def test_page_and_state_do_not_share_a_page_with_other_kinds(self):
        rows = s.allocations(self.patched)
        self.assertEqual(rows[s.OWNER]["va"], 0x154F000)
        page = rows[s.STATE_OWNER]["va"] & -space.PAGE
        self.assertFalse([r for r in space.layout(self.patched)["allocations"]
                          if r["kind"] == "code" and r["va"] < page + space.PAGE and r["va"] + r["size"] > page])


class Machine:
    """The patched executable in Unicorn. The inner stream calls are recorded instead of run."""
    STOP, STACK = 0x3000000, 0x2800000
    OWN, OFF, READY, PLAYING, CHANNEL = 0xB9C160, 0xBB7F4C, 0xBBEF40, 0xC17A50, 0xC17A5C
    TEAM, SIDE, OFFENSE, DEFENSE = 0x2900000, 0xE5FC20, 0xE60280, 0xE60284
    DRIVE, CLOCK = 0x2901000, 0x2902000
    MODE, STADIUM, PLACE = 0xE5FF80, 0xE5FE64, 0x2904000
    HALL = 0xFFFFFFFF                                                               # its seats, from nfl2k5_practice_places

    def __init__(self, payload):
        import unicorn
        from unicorn import x86_const as x
        self.x, self.u = x, unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        self.u.mem_map(0, 0x3001000)
        for section in _sections(payload):
            self.u.mem_write(section.virtual_address,
                             payload[section.raw_offset:section.raw_offset + section.raw_size])
        self.state = s.allocations(payload)[s.STATE_OWNER]["va"]
        self.calls, self.plays, self.game_type, self.lines = [], [], 0, []
        # name: bytes the callee pops
        self.stubs = {0x254E20: 0, 0x245460: 0, 0x245480: 4, 0x245550: 4, 0xCF0F0: 0, 0xCF1B0: 0, 0xCF150: 0,
                      0xCEFD0: 0, 0x13C880: 0, 0x65D30: 0, 0x13CA40: 0, 0x1C4010: 0,
                      0x13BD20: 0, 0x13BD10: 0, 0xC3540: 12, 0x13BB40: 16, 0x13BD40: 0, 0x13BE70: 0,
                      0x67120: 0}
        self.speaks, self.line = 1, 3                                              # loudspeakers on; frames a line lasts
        self.u.hook_add(unicorn.UC_HOOK_CODE, self._code)
        for address, value in ((self.READY, 1), (self.CHANNEL, 0x2903000), (0xE5FE68, self.TEAM), (0xE602EC, self.DRIVE),
                               (0xE6028C, self.CLOCK), (0xE602B4, 4), (0xE602C4, 1), (0xE602B0, 0x44610000),
                               (self.CLOCK + 0x10, 0x43000000), (self.DEFENSE, self.SIDE), (self.OFFENSE, 0xE5FC60),
                               (self.MODE, 4), (self.STADIUM, self.PLACE), (self.PLACE + 4, 65000)):
            self.put(address, value)
        self.team(GIANTS)

    def put(self, address, value):
        self.u.mem_write(address, struct.pack("<I", value))

    def get(self, address):
        return struct.unpack("<I", self.u.mem_read(address, 4))[0]

    def team(self, identity):
        self.u.mem_write(self.TEAM + 0x118, struct.pack("<H", identity))

    def _code(self, u, address, _size, _data):
        if address not in self.stubs:
            return
        x, esp = self.x, u.reg_read(self.x.UC_X86_REG_ESP)
        ecx, edx = u.reg_read(x.UC_X86_REG_ECX), u.reg_read(x.UC_X86_REG_EDX)
        self.calls.append((address, ecx, edx))
        result = {0x65D30: self.game_type, 0x13CA40: 0x77, 0x13BE70: self.speaks,
                  0x67120: 1}.get(address, 0)
        if address == 0x13BE70:
            self.put(0xBBEF44, self.speaks)
        if address == 0xC3540:                                                     # key, take, set (0 short, 1 long)
            self.lines.append(struct.unpack("<3I", u.mem_read(esp + 4, 12)))
        if address == 0x245480:
            bank, start, end = struct.unpack("<3I", u.mem_read(edx, 12))
            name = bytes(u.mem_read(bank, 0x40)).decode("utf-16le").split("\0")[0]
            self.plays.append((name, start, end, struct.unpack("<5I", u.mem_read(bank + 0x40, 20))))
        back = struct.unpack("<I", u.mem_read(esp, 4))[0]
        # retail callees keep none of these
        for register in (x.UC_X86_REG_ECX, x.UC_X86_REG_EDX):
            u.reg_write(register, 0xDEADBEEF)
        u.reg_write(x.UC_X86_REG_EAX, result)
        u.reg_write(x.UC_X86_REG_ESP, esp + 4 + self.stubs[address])
        u.reg_write(x.UC_X86_REG_EIP, back)

    def call(self, address, ecx=0):
        x, u = self.x, self.u
        keep = {x.UC_X86_REG_EBX: 0x11, x.UC_X86_REG_ESI: 0x22, x.UC_X86_REG_EDI: 0x33, x.UC_X86_REG_EBP: 0x44}
        for register, value in keep.items():
            u.reg_write(register, value)
        u.mem_write(self.STACK, struct.pack("<I", self.STOP))
        u.reg_write(x.UC_X86_REG_ESP, self.STACK)
        u.reg_write(x.UC_X86_REG_ECX, ecx)
        u.emu_start(address, self.STOP, count=200000)
        assert u.reg_read(x.UC_X86_REG_EIP) == self.STOP and u.reg_read(x.UC_X86_REG_ESP) == self.STACK + 4
        assert all(u.reg_read(register) == value for register, value in keep.items())
        return u.reg_read(x.UC_X86_REG_EAX)

    def moment(self, name):
        """Through the script action table, as the game's interpreter does."""
        self.plays.clear(); self.calls.clear()
        result, self.frames = self.call(self.get(s.ACTION_ROW), M[name]), 0
        while result == 1:                                                         # asked every frame until it has ended
            assert not self.plays, "the clip started over the announcer"
            self.frames += 1
            if self.frames == self.line:
                self.put(0xBBEF44, 0)
            result = self.call(self.get(s.POLL_ROW), M[name])
        self.put(self.PLAYING, 0)
        return result, list(self.plays)

    def down(self, number, kind=4):
        # 0xE602B4 on a down is 4, as read in the running game at this hook (12/22) and in nfl2k5_kick_rules; 3 is a try
        """The retail new-down routine's tail."""
        self.plays.clear(); self.calls.clear()
        self.put(self.DRIVE + 4, number); self.put(0xE602B4, kind)
        self.call(s.NEW_DOWN_SITE)
        assert self.calls[-1][0] == 0x1C4010
        self.put(self.PLAYING, 0)
        return list(self.plays)


@unittest.skipUnless(XBE.is_file(), "needs the retail executable")
class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import unicorn  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("needs unicorn")
        cls.payload, _ = s.apply(XBE.read_bytes(), s.layout(clips())[0])

    def setUp(self):
        self.m = Machine(self.payload)

    def test_home_club_clip_plays_and_ends_the_script_entry(self):
        result, plays = self.m.moment("SCK")
        self.assertEqual(result, 2)
        self.assertEqual(plays, [("stsnd18.bin", 15 * 36, 26 * 36, (1, 0, 1, 22050, 0x12000))])
        self.assertEqual(self.m.get(0xBC426C), 1)                                  # the game's own fades act on it

    def test_other_clubs_texans_and_the_shared_set(self):
        for identity, name, start in ((JETS, "stsnd32.bin", 0), (TEXANS, "stsnd31.bin", 0), (230, "stsnd32.bin", 0)):
            self.m.team(identity)
            result, plays = self.m.moment("SCK")
            self.assertEqual((result, plays[0][:2]), (2, (name, start)))

    def heard(self, mode, seats):
        """Every way a clip can start, for four home clubs: how many played, and the answers the script got."""
        played, answers = [], set()
        for club in (GIANTS, JETS, TEXANS, 230):
            m = self.m = Machine(self.payload)
            m.team(club); m.put(m.MODE, mode); m.put(m.PLACE + 4, seats)
            for name in s.MOMENTS:
                result, plays = m.moment(name)
                answers.add(result); played += plays
                self.assertFalse(seats == m.HALL and m.lines, name)                 # nor is a touchdown called for a clip
            m.put(m.CLOCK + 0x10, 0x44610000); played += m.down(1, kind=2)          # the opening kickoff
            m.put(m.CLOCK + 0x10, 0x43000000); m.down(1); played += m.down(3)       # a third down
        return len(played), answers

    def test_nothing_plays_in_the_indoor_practice_hall(self):
        """12/28: only the outdoor field has people around it, so the hall stays without a crowd."""
        for mode in (0, 1, 2, 8):                                                   # practice; the 2-Minute Drill
            self.assertEqual(self.heard(mode, Machine.HALL), (0, {0}))              # the script goes on as in 2004

    def test_outdoor_practice_and_every_game_keep_their_sounds(self):
        game = self.heard(4, 65000)
        self.assertGreater(game[0], 8)
        self.assertEqual(game[1], {0, 2})
        for mode in (0, 1, 2, 3, 5, 8):
            for seats in (12086, 1, 0):
                self.assertEqual(self.heard(mode, seats), game, (mode, seats))

    def test_the_sounds_come_back_after_the_hall(self):
        m = self.m
        m.put(m.PLACE + 4, m.HALL)
        self.assertEqual((m.moment("SCK"), m.down(3)), ((0, []), []))
        m.down(1); m.put(m.PLACE + 4, 12086)                                        # the next practice is outdoors
        self.assertEqual((m.moment("SCK")[0], len(m.down(3))), (2, 1))

    def test_moment_without_a_clip_goes_on_as_retail(self):
        self.assertEqual(self.m.moment("INT"), (0, []))
        self.assertEqual(self.m.moment("TD"), (0, []))                              # the Jets' touchdown is not the Giants'

    def test_own_music_always_wins(self):
        self.m.put(self.m.OWN, 1)
        result, plays = self.m.moment("SCK")
        self.assertEqual((result, plays), (0x77, []))
        self.assertEqual(self.m.calls[-1][:2], (0x13CA40, M["SCK"]))
        self.assertEqual(self.m.down(3), [])
        self.m.put(self.m.OWN, 0); self.m.put(self.m.OFF, 1)
        self.assertEqual(self.m.moment("SCK"), (0, []))

    def test_neutral_site_uses_the_shared_set_and_no_third_down(self):
        for game_type in (8, 9):
            self.m = Machine(self.payload)                                          # two games, each with its own memory
            self.m.game_type = game_type
            self.assertEqual(self.m.moment("SCK")[1][0][0], "stsnd32.bin")
            self.assertEqual(self.m.down(3), [])
            self.m.down(1)

    def test_third_down_once_and_only_for_the_home_defense(self):
        self.assertEqual(self.m.down(1), [])
        self.assertEqual(self.m.down(2), [])
        self.assertEqual(len(self.m.down(3)), 1)
        self.assertEqual(self.m.down(3), [])                                        # penalty or timeout: same third down
        self.m.down(1)
        self.m.put(self.m.DEFENSE, 0xE5FC60)
        self.assertEqual(self.m.down(3), [])                                        # the home club has the ball
        self.m.put(self.m.DEFENSE, self.m.SIDE)
        for kind in (0, 1, 3):                                                      # before the game, a safety kick, a try
            self.assertEqual(self.m.down(3, kind=kind), [])
        self.assertEqual(len(self.m.down(3)), 1)

    def test_third_down_never_repeats_the_clip_played_last(self):
        starts = []
        for _ in range(60):
            self.m.down(1)
            starts.append(self.m.down(3)[0][1])
        self.assertEqual(set(starts), {0, 3 * 36, 8 * 36})
        self.assertFalse([a for a, b in zip(starts, starts[1:]) if a == b])

    def test_a_clubs_only_clip_never_plays_twice_running_at_frequent_moments(self):
        """Giants: one sack clip of their own (start 15), and one shared one (start 0 of the shared file)."""
        heard = [self.m.moment("SCK")[1][0][:2] for _ in range(6)]
        self.assertEqual(heard, [("stsnd18.bin", 15 * 36), ("stsnd32.bin", 0)] * 3)
        self.m.team(230)                                                            # only the shared clip: every other time
        self.m.u.mem_write(self.m.state + 0x60, bytes(20))
        self.assertEqual([len(self.m.moment("SCK")[1]) for _ in range(4)], [1, 0, 1, 0])

    def test_the_touchdown_song_plays_every_time(self):
        self.m.team(JETS)
        self.assertEqual([len(self.m.moment("TD")[1]) for _ in range(3)], [1, 1, 1])

    def test_a_lead_clip_opens_its_moment_in_every_game(self):
        rows = [s.Clip(c.row, c.moment, c.data, c.row == GIANTS and len(c.data) == 5 * s.BLOCK) for c in clips()]
        self.m = Machine(s.apply(XBE.read_bytes(), s.layout(rows)[0])[0])
        later = set()
        for _ in range(8):
            self.m.put(self.m.CLOCK + 0x10, 0x44610000); self.m.down(1, kind=2)      # the opening kickoff
            self.m.put(self.m.CLOCK + 0x10, 0x43000000)
            for third in range(5):
                self.m.down(1)
                start = self.m.down(3)[0][1]
                if third:
                    later.add(start)
                else:
                    self.assertEqual(start, 3 * 36)
        self.assertEqual(later, {0, 3 * 36, 8 * 36})

    def test_the_giants_open_with_the_bell(self):
        self.assertEqual({c["id"] for c in library.manifest()["clips"] if c.get("lead")}, {"nyg-3rd-bell-1", "nyg-3rd-bell-2"})

    def test_the_booth_is_never_touched(self):
        """The commentators have their own player (0xBBDEE0, its state from 0xBBBCC0). No sound of ours reads it, writes it or
        passes it on; outside its state and the stack the runtime writes only the stadium player's fields and its fade flag."""
        import unicorn
        booth, written, seen = range(0xBBBCC0, 0xBBEF40), set(), []
        def access(_u, kind, address, _size, _value, _data):
            if address in booth:
                seen.append(hex(address))
            if kind == unicorn.UC_MEM_WRITE and address < 0x2700000:
                written.add(address)
        self.m.u.hook_add(unicorn.UC_HOOK_MEM_READ | unicorn.UC_HOOK_MEM_WRITE, access)
        calls = []
        for identity in (GIANTS, JETS, TEXANS, 230):
            self.m.team(identity)
            for name in s.MOMENTS:
                self.m.moment(name); calls += self.m.calls
            for kind, clock in ((2, 0x44610000), (4, 0x43000000)):
                self.m.put(self.m.CLOCK + 0x10, clock)
                for number in (1, 2, 3):
                    self.m.down(number, kind=kind); calls += self.m.calls
        ours = range(self.m.state, self.m.state + s.STATE_SIZE)
        self.assertTrue(calls and written)
        self.assertEqual([c for c in calls if c[1] in booth or c[2] in booth], [])
        self.assertEqual(seen, [])
        self.assertEqual(sorted(hex(a) for a in written if a not in ours and a not in (0xC17A50, 0xC17A54, 0xC17A58, 0xBC426C)), [])

    def test_the_announcer_calls_the_touchdown_before_the_clip(self):
        self.m.team(JETS)
        result, plays = self.m.moment("TD")
        self.assertEqual((result, len(plays), self.m.frames), (2, 1, 3))
        order = [(a, c) for a, c, _ in self.m.calls if a in (0x13BD20, 0xC3540, 0x13BB40, 0x13BD40, 0x13BE70, 0x245480)]
        self.assertEqual([a for a, _c in order], [0x13BD20, 0xC3540, 0x13BB40, 0x13BD40, 0x13BE70, 0x245480])
        self.assertEqual(self.m.call(self.m.get(s.POLL_ROW), 0), 0)                 # every other moment: retail's answer

    def test_the_call_is_the_short_line_not_the_long_recording_with_music(self):
        """Clean Giants run of 12/22: retail's own choice at a home touchdown is set 1, the long recording."""
        self.m.team(JETS)
        self.m.moment("TD")
        self.assertEqual(self.m.lines, [(0x24D0, 0xFFFFFFFF, 0)])
        self.m.lines.clear()
        u, x = self.m.u, self.m.x                                                   # the retail routine, home touchdown
        u.mem_write(self.m.STACK - 4, struct.pack("<2I", self.m.STOP, 0))
        u.reg_write(x.UC_X86_REG_ESP, self.m.STACK - 4)
        u.reg_write(x.UC_X86_REG_ECX, 0x24D0); u.reg_write(x.UC_X86_REG_EDX, 0)
        u.emu_start(0x13BD80, self.m.STOP, count=20000)
        self.assertEqual(self.m.lines, [(0x24D0, 0xFFFFFFFF, 1)])

    def test_a_call_that_never_ends_or_cannot_start_does_not_hold_the_clip(self):
        self.m.team(JETS); self.m.line = 0
        result, plays = self.m.moment("TD")
        self.assertEqual((result, len(plays), self.m.frames), (2, 1, 300))
        self.m.speaks = 0
        self.assertEqual(len(self.m.moment("TD")[1]), 1)

    def test_no_call_without_a_clip_and_none_with_the_old_name(self):
        self.assertEqual(self.m.moment("TD"), (0, []))                              # the Giants have no touchdown clip here
        self.assertFalse([c for c in self.m.calls if c[0] == 0xC3540])
        rows = clips() + [s.Clip(29, M["TD"], bytes(36))]
        self.m = Machine(s.apply(XBE.read_bytes(), s.layout(rows)[0])[0]); self.m.team(29)
        self.assertEqual(len(self.m.moment("TD")[1]), 1)
        self.assertFalse([c for c in self.m.calls if c[0] == 0xC3540])

    def test_third_down_does_not_cut_off_a_playing_sound(self):
        self.m.put(self.m.PLAYING, 1)
        self.assertEqual(self.m.down(3), [])

    def test_opening_kickoff_once(self):
        self.assertEqual(self.m.down(1, kind=2), [])                                # the clock has run: not the opening one
        self.m.put(self.m.CLOCK + 0x10, 0x44610000)
        self.assertEqual([p[1] for p in self.m.down(1, kind=2)], [26 * 36])
        self.assertEqual(self.m.down(1, kind=2), [])                                # kicked again after a penalty


class ShippedClipTests(unittest.TestCase):
    def test_every_shipped_clip_is_whole_sourced_and_fits(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "stadium_release_check", library.DATA.parents[1] / "packaging" / "check_2k5_mod_studio_release.py")
        release = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = release
        spec.loader.exec_module(release)
        listing = library.manifest()
        self.assertEqual(hashlib.sha256((library.DATA / "clips.json").read_bytes()).hexdigest(),
                         release.STADIUM_SOUND_LIST_SHA256)
        table, files = s.layout(library.clips())
        self.assertEqual(sum(map(len, s.table_rows(table).values())), sum(not c.get("off") for c in listing["clips"]))
        for row in {c["row"] for c in listing["clips"]}:
            relative = f"data/nfl2k5_stadium_sound/{library.club_file(row)}"
            path = library.DATA.parents[1] / relative
            release._validate_stadium_sound_file(library.DATA.parents[1], path, relative, path.stat())
        self.assertLessEqual(sum(map(len, files.values())), 26_000_000)

    def test_every_home_club_has_a_third_down_and_no_shared_sound_replaces_the_games_own(self):
        for songs in (True, False):
            have = {(c.row, s.MOMENTS[c.moment]) for c in library.clips(songs=songs)}
            self.assertEqual({moment for row, moment in have if row == s.SHARED_ROW}, {"3RD"})
            for row in range(s.SHARED_ROW):
                self.assertTrue((row, "3RD") in have or (s.SHARED_ROW, "3RD") in have, row)

    @unittest.skipUnless(XBE.is_file(), "needs the retail executable")
    def test_every_club_has_a_touchdown_sound(self):
        """Its own clip, or the script goes on to the game's own "Touchdown, <club>!" recording with its music."""
        for songs in (True, False):
            chosen = library.clips(songs=songs)
            m = Machine(s.apply(XBE.read_bytes(), s.layout(chosen)[0])[0])
            own = {c.row for c in chosen if s.MOMENTS[c.moment] == "TD"}
            for row in range(s.SHARED_ROW):
                m.team(TEXANS if row == s.TEXANS_ROW else row)
                result, plays = m.moment("TD")
                self.assertEqual((result, [p[0] for p in plays]), (2, [f"stsnd{row:02d}.bin"]) if row in own else (0, []))

    def test_song_openings_are_one_group(self):
        songs = [c for c in library.manifest()["clips"] if c["kind"] == library.SONG and not c.get("off")]
        self.assertEqual(len(library.clips()) - len(library.clips(songs=False)), len(songs))

    def test_presets(self):
        from mod_editor.core import mod_build
        self.assertEqual({k: v["stadium_sounds"] for k, v in mod_build.PRESETS.items()},
                         {"softdrink_basic": False, "softdrink_advanced": True, "softdrink_experimental": True})


if __name__ == "__main__":
    unittest.main()
