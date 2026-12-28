"""The NFL Moments pages: pointers, code, the calls of the game around them, and the two picture archives."""
import dataclasses
import inspect
import os
import struct
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_build_settings as settings
from mod_editor.core import nfl2k5_console_memory as memory
from mod_editor.core import nfl2k5_historic_styles as hs
from mod_editor.core import nfl2k5_memory_budget as budget
from mod_editor.core import nfl2k5_moments_look as look
from mod_editor.core import nfl2k5_project_check as check
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XBE", "retail/default.xbe"))


class Pictures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pictures = look.pictures()
        cls.files = dict(look.archives(cls.pictures))

    def test_a_photo_of_every_moment_and_every_logo(self):
        self.assertEqual(sorted(self.pictures["photo"]), [f"photo_{i:02d}" for i in range(1, 52)])
        import json
        names = json.loads((look.DATA / "nfl2k5_moments_logos.json").read_text(encoding="utf-8"))["names"]
        self.assertEqual(sorted(self.pictures["logo"]), [f"logo_{i:02d}" for i in range(len(names))])

    def test_the_records_name_their_archive_and_find_every_picture(self):
        for kind, (record_name, name) in look.FILES.items():
            record, body, room = self.files[record_name], self.files[name], look.KINDS[kind][3]
            self.assertEqual(record[:4], b"CACR")
            self.assertEqual(record[0x20:0x60].decode("utf-16le").split("\0")[0], name)
            count, size = struct.unpack_from("<II", record, 0x60)
            self.assertEqual((count, size, len(body)), (len(self.pictures[kind]), room, count * room))
            hashes = struct.unpack_from(f"<{count}I", record, 0x68)
            self.assertEqual(list(hashes), sorted(hashes))
            for member, blocks in self.pictures[kind].items():
                at = hashes.index(hs.member_hash(member)) * room
                self.assertEqual(hs.slot_name(body[at:at + room]), member)
                self.assertEqual(body[at + 32 + 128:at + 32 + 128 + len(blocks)], blocks)


@unittest.skipUnless(RETAIL.is_file(), "needs the retail default.xbe: set NFL2K5_RETAIL_XBE")
class Program(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = RETAIL.read_bytes()
        cls.grown, _ = space.apply(cls.retail, look.REQUESTS, scaleout=True)
        cls.built = look.apply(cls.grown, enabled=True)
        cls.code, cls.state = look._places(cls.built)

    def test_off_changes_nothing_and_a_second_time_neither(self):
        self.assertIs(look.apply(self.retail), self.retail)
        self.assertEqual(look.status(self.retail), "retail")
        self.assertEqual(look.apply(self.built, enabled=True), self.built)
        self.assertEqual(look.apply(self.retail, enabled=True), self.built)

    def test_only_the_pointers_and_one_call_of_the_game_change(self):
        before, after = XbeImage(self.grown), XbeImage(self.built)
        allowed = {at + i for at, *_ in look.POINTERS for i in range(4)} | {at + i for at, *_ in look.CALLS for i in range(5)} \
            | {at + i for at, before, _after in look.IN_PLACE for i in range(len(before))}
        changed = set()
        for start, size in ((0x11000, 0x4D0000), (0x4E1000, 0x100000)):
            for at in range(start, start + size, 0x1000):
                try:
                    a, b = before.read(at, 0x1000), after.read(at, 0x1000)
                except (ValueError, struct.error):
                    continue
                if a != b:
                    changed |= {at + i for i in range(0x1000) if a[i] != b[i]}
        self.assertTrue(changed)
        self.assertLessEqual(changed, allowed)

    def test_other_changes_in_its_places_are_refused(self):
        for at, *_ in (*look.POINTERS, *((at + 1,) for at, *_ in look.CALLS), (look.IN_PLACE[0][0],), (look.IN_PLACE[1][0],)):
            bad = bytearray(self.built)
            bad[XbeImage(self.built).offset(at, 4)] ^= 4
            self.assertEqual(look.status(bytes(bad)), "foreign")
            with self.assertRaises(look.MomentsLookError):
                look.apply(bytes(bad), enabled=True)

    def run_entry(self, entry, event, opened, over=0, first=0x3004000, game=(), points=(24, 17)):
        """Runs one entry; every call into the game is noted and answered. (calls, [open], returned value)"""
        try:
            from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32, Uc
            from unicorn import x86_const as x
        except ImportError:
            self.skipTest("needs unicorn")
        mu = Uc(UC_ARCH_X86, UC_MODE_32)
        mu.mem_map(0x10000, 0xF00000)                        # the game: every place it is called at only returns
        mu.mem_map(self.code & ~0xFFF, 0x40000)
        mu.mem_map(0x3000000, 0x10000)
        if self.state & ~0xFFFF not in range(self.code & ~0xFFF, (self.code & ~0xFFF) + 0x40000):
            mu.mem_map(self.state & ~0xFFF, 0x2000)
        mu.mem_write(self.code, look.code_for(self.code, self.state))
        mu.mem_write(self.state, struct.pack("<I", opened))
        mu.mem_write(self.state + 80, struct.pack("<3I", over, *points))
        for at, value in game:
            mu.mem_write(at, struct.pack("<I", value))
        pops, calls = {0x441B0: 16}, []

        def hook(uc, at, _size, _user):
            if at >= 0x610000:
                return
            esp = uc.reg_read(x.UC_X86_REG_ESP)
            back, = struct.unpack("<I", uc.mem_read(esp, 4))
            if back != 0x3000000 or at != 0x3000000:
                text = ""
                if at in (0x441B0, 0x432F0):
                    text = bytes(uc.mem_read(uc.reg_read(x.UC_X86_REG_ECX), 32)).decode("utf-16le", "replace").split("\0")[0]
                calls.append((at, text, uc.reg_read(x.UC_X86_REG_EDX) if not text else 0))
            uc.reg_write(x.UC_X86_REG_ESP, esp + 4 + pops.get(at, 0))
            uc.reg_write(x.UC_X86_REG_EAX, 0x3005000 if at == 0x6E2D0 else 0x77)
            uc.reg_write(x.UC_X86_REG_EIP, back)

        mu.hook_add(UC_HOOK_CODE, hook, begin=0x10000, end=0x60FFFF)
        stack = 0x3008000
        mu.mem_write(stack, struct.pack("<I", 0x3000000))
        mu.reg_write(x.UC_X86_REG_ESP, stack)
        mu.reg_write(x.UC_X86_REG_ECX, first)
        mu.reg_write(x.UC_X86_REG_EDX, event)
        mu.emu_start(self.code + look.LABELS[entry], 0x3000000, count=20000)
        self.assertEqual(mu.reg_read(x.UC_X86_REG_ESP), stack + 4)
        self.result = struct.unpack("<3I", mu.mem_read(self.state + 80, 12))
        self.seen = [struct.unpack("<I", mu.mem_read(at, 4))[0] for at in getattr(self, "watch", ())]
        self.stays = struct.unpack("<I", mu.mem_read(0x3005000 + 0xA84, 4))[0]
        return calls, struct.unpack("<I", mu.mem_read(self.state, 4))[0], mu.reg_read(x.UC_X86_REG_EAX)

    def test_the_pictures_open_after_the_games_own_work_and_only_once(self):
        for entry, own in (("list_enter", 0x20C250), ("page_enter", 0x20C400)):
            calls, opened, _ = self.run_entry(entry, 3, 0)
            self.assertEqual(calls[0][:1] + calls[0][2:], (own, 3))
            self.assertEqual([(at, text) for at, text, _ in calls if at == 0x441B0], [(0x441B0, "MOMENTS"), (0x441B0, "MOMLOGOS")])
            self.assertEqual(opened, 1)
            calls, opened, _ = self.run_entry(entry, 3, 1)
            self.assertNotIn(0x441B0, [at for at, *_ in calls])
            self.assertEqual(opened, 1)

    def test_they_close_before_the_game_starts_and_when_the_list_is_left(self):
        for entry, own in (("list_back", 0x20C320), ("page_play", 0x20C5C0)):
            calls, opened, _ = self.run_entry(entry, 0xB, 1)
            self.assertEqual([(at, text) for at, text, _ in calls], [(0x432F0, "MOMENTS"), (0x432F0, "MOMLOGOS"), (own, "")])
            self.assertEqual((calls[-1][2], opened), (0xB, 0))
            self.assertEqual([at for at, *_ in self.run_entry(entry, 0xB, 0)[0]], [own])

    def test_the_page_engine_keeps_everything_but_its_drawing(self):
        for entry, own in (("list_engine", 0xF40F0), ("page_engine", 0xF3DA0)):
            for event in range(0, 32):
                calls, _, answer = self.run_entry(entry, event, 1)
                self.assertEqual(([(at, edx) for at, _t, edx in calls], answer), ([], 1) if event in (7, 8) else ([(own, event)], 0x77))

    def test_the_end_of_a_moment_keeps_the_score_and_marks_it_as_the_game_does(self):
        for game, kept in ((((0xE5FF80, 8), (0xE6014C, 0)), (1, 17, 24)), (((0xE5FF80, 8), (0xE6014C, 1)), (0, 0, 0)), (((0xE5FF80, 0),), (0, 0, 0))):
            calls, _, _ = self.run_entry("match_over", 17, 0, first=24, game=game)      # ecx = home, edx = away
            self.assertEqual(calls, [(0x20C670, "", 17)])
            self.assertEqual(self.result, kept if kept[0] else (0, 24, 17))

    def test_a_match_that_begins_ends_the_result_before(self):
        calls, opened, answer = self.run_entry("match_starts", 0x1234, 0, over=1, first=0x5678)
        self.assertEqual((calls, answer, self.result), ([], 0xBF185C, (0, 24, 17)))      # all the game's own 0x20C6E0 gives
        body = look.code_for(self.code, self.state)[look.LABELS["match_starts"]:][:16]
        self.assertEqual((body[:2], body[6:13]), (b"\x83\x25", b"\0\xb8" + struct.pack("<I", 0xBF185C) + b"\xc3"))

    def test_the_marks_of_the_later_moments_live_in_the_profile(self):
        profile, session, flag = 0x3006000, 0x3007000, 0x3006000 + 0x1254
        flag_and = ((0xE5FE60, profile), (0x20C3A0, 0xA1000000), (0x20C3A4, session))
        self.watch = (flag, session)
        self.run_entry("match_over", 17, 0, first=24, game=(*flag_and, (0xE5FF80, 8), (flag, 1), (session, 0x40001)))
        self.assertEqual(self.seen, [0x80003, 0x40001])                       # the old flag stays, two marks more
        self.run_entry("list_enter", 3, 1, game=(*flag_and, (flag, 0x80003), (session, 0)))
        self.assertEqual(self.seen, [0x80003, 0x40001])                       # after a restart
        self.run_entry("list_enter", 3, 1, game=(*flag_and, (flag, 1), (session, 5)))
        self.assertEqual(self.seen, [1, 0])                                   # another profile brings its own marks
        self.run_entry("list_enter", 3, 1, game=((0xE5FE60, profile), (flag, 0x80003), (session, 5)))
        self.assertEqual(self.seen, [0x80003, 5])                             # a disc without the 26 new moments
        self.run_entry("match_over", 17, 0, first=24, game=((0x20C3A0, 0xA1000000), (0x20C3A4, session), (session, 5)))
        self.assertEqual(self.seen, [0, 5])                                   # no profile

    def test_the_page_before_the_game_is_the_result_page_after_it(self):
        self.run_entry("page_enter", 3, 0, over=1)
        self.assertEqual(self.result, (1, 24, 17))                             # the game comes back to this page: the result stays
        # points are away, home; 0xBF1880 says which club is yours. Won: A goes back to the list. Lost or tied: once more.
        for home, points, again in ((0, (24, 17), False), (1, (24, 17), True), (0, (17, 24), True), (1, (17, 24), False), (0, (20, 20), True), (1, (20, 20), True)):
            calls, opened, _ = self.run_entry("page_play", 0xB, 1, over=1, points=points, first=0x3004000, game=((0xBF1880, home),))
            self.assertEqual(([at for at, *_ in calls], opened), ([0x432F0, 0x432F0, 0x20C5C0], 0) if again else ([0x6E400], 1))
        self.run_entry("list_select", 0xB, 1, over=1)
        self.assertEqual(self.result[0], 0)                                   # another moment chosen: its page has no result


if __name__ == "__main__":
    unittest.main()
