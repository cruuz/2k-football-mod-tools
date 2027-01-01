"""hf811 sign cap (reported 12/31: after a release to make room, the roster still counted as full).

The main game's Roster Management move/sign, FUN_002B8310, checked the club's room at 0x2B8338 with a flat 53 (v0.10)
and only then took the player from the free-agent list and appended him through 0xC3EE0, ignoring the append's answer.
Outside a league a Full club's list still holds its injured reserve men (55 to 65), and in a league's off-season the
IR men are back and the rookies in, so every sign was refused there, also after a release. The check now asks the
practice-squad owner's own ps_room: 53 in a league's regular season (stage 8 on), otherwise the physical room of
65 slots less the practice-squad reserves, which is exactly what the append refuses.

The real 0x2B8310 runs here in Unicorn on the retail executable with the practice squad applied and the retail ROST
loaded by the game's own loader; only its screen calls are stubbed (the list object, the selected row, the message
box, the transaction log, the jersey picker and the screen change). The native team removal, the free-agent list,
the append, the depth compactor and the payroll run as they are.
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tests/mod_editor")]

from mod_editor.core import nfl2k5_practice_squad as ps  # noqa: E402
from tests.mod_editor import test_nfl2k5_practice_squad as base  # noqa: E402

MOVE = 0x2B8310
LIST, ROWS, SCREEN = 0x02500000, 0x02500100, 0x02500200
MESSAGE, LOG, JERSEY, NEXT, LIST_OBJECT, ROW = 0x14E440, 0x3228A0, 0x2BD260, 0x6E400, 0xF31B0, 0x170510
LEAGUE, STAGE = 0xE576A0, 0xE576A4
SOURCE_TEAM, SOURCE_PLAYER = 0xACED5C, 0xACED58


class MoveSiteTests(unittest.TestCase):
    """The bytes, and a v0.10 executable (flat 53) read as the applied owner and upgraded by apply()."""

    def test_the_room_check_bytes(self):
        site = next(s for s in ps.sites() if s.name == "move_team_room")
        self.assertEqual((site.va, site.retail, len(site.patched)), (0x2B8338, ps.MOVE_ROOM_RETAIL, 13))
        code = site.patched
        self.assertEqual(code[:2], bytes.fromhex("8bce"))                                   # mov ecx, esi
        self.assertEqual(code[2], 0xE8)
        self.assertEqual(0x2B8338 + 7 + struct.unpack_from("<i", code, 3)[0], ps.SYMBOLS["ps_room"])
        self.assertEqual(code[7:9], bytes.fromhex("85c0"))                                  # test eax, eax
        self.assertEqual(code[9], 0x75)                                                     # jne the move
        self.assertEqual(0x2B8338 + 11 + struct.unpack_from("<b", code, 10)[0], 0x2B836B)
        self.assertEqual(code[11:], b"\x90\x90")                                           # the refusal follows
        self.assertEqual(ps.MOVE_ROOM_V010, ps.MOVE_ROOM_RETAIL[:10] + b"\x35" + ps.MOVE_ROOM_RETAIL[11:])


@unittest.skipUnless(base.XBE.is_file() and base.uni is not None, "private retail XBE or optional unicorn package absent")
class V010UpgradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = base.XBE.read_bytes()
        if __import__("hashlib").sha256(cls.retail).hexdigest() != ps.RETAIL_SHA256:
            raise unittest.SkipTest("private XBE is not the pinned US retail executable")
        cls.patched, _ = ps.apply(cls.retail)

    def _with(self, payload, va, code):
        sections = ps._sections(payload)
        out = bytearray(payload)
        off = ps._offset(payload, va, sections)
        out[off:off + len(code)] = code
        section = ps._section_for_offset(sections, off)
        at = section.header_offset + 36
        out[at:at + 20] = ps.section_digest(bytes(out), section)
        return bytes(out)

    def test_a_v010_executable_reads_applied_and_apply_brings_the_room_check(self):
        v010 = self._with(self.patched, ps.MOVE_ROOM_VA, ps.MOVE_ROOM_V010)
        self.assertEqual(ps.status(v010), "applied")
        upgraded, receipt = ps.apply(v010)
        self.assertEqual(upgraded, self.patched)
        self.assertGreater(receipt["changed_bytes"], 0)
        self.assertEqual(ps.apply(upgraded)[0], upgraded)                                   # idempotent

    def test_the_old_check_alone_on_retail_is_still_a_partial_patch(self):
        lone = self._with(self.retail, ps.MOVE_ROOM_VA, ps.MOVE_ROOM_V010)
        self.assertEqual(ps.status(lone), "foreign")
        with self.assertRaises(ps.PracticeSquadError):
            ps.apply(lone)
        lone = self._with(self.retail, ps.MOVE_ROOM_VA, next(s for s in ps.sites() if s.name == "move_team_room").patched)
        self.assertEqual(ps.status(lone), "foreign")


RELEASED = [Path(p) for p in __import__("os").environ.get("NFL2K5_HF811_RELEASED_XBES", __import__("os").pathsep.join((
    "/home/user/2k-worktrees/.b77-scratch/b81/fixtures/v09/default.xbe",          # v0.9 as released
    "/home/user/2k-worktrees/.b77-scratch/b81/fixtures/v09rc/default.xbe",        # its RC
    "/home/user/2k-worktrees/.b77-scratch/hf811-repro/v010_default.xbe",          # v0.10 Full as released
    "/home/user/2k-worktrees/.b77-scratch/hf811-repro/lite_default.xbe",          # v0.10 LITE
))).split(__import__("os").pathsep) if p]


class ReleasedExecutableTests(unittest.TestCase):
    """Released SOFTDRINK executables (flat 53 at 0x2B8342) still read as the applied owner, and apply() upgrades only
    the move check in place (its 13 bytes and the section digest). Skips, with the paths, when none is present."""

    def test_status_stays_and_apply_upgrades_the_move_check_only(self):
        found = [path for path in RELEASED if path.is_file()]
        if not found:
            self.skipTest("no released executable present: " + ", ".join(map(str, RELEASED)))
        from mod_editor.core import nfl2k5_roster_arena_growth as growth
        for path in found:
            with self.subTest(xbe=str(path)):
                payload = path.read_bytes()
                sections = ps._sections(payload)
                at = ps._offset(payload, ps.MOVE_ROOM_VA, sections)
                self.assertEqual(payload[at:at + 13], ps.MOVE_ROOM_V010)
                self.assertEqual(ps.status(payload), "applied")
                before = growth.status(payload)
                upgraded, receipt = ps.apply(payload)
                self.assertEqual((ps.status(upgraded), growth.status(upgraded)), ("applied", before))
                self.assertEqual(upgraded[at:at + 13], next(s for s in ps.sites() if s.name == "move_team_room").patched)
                section = ps._section_for_offset(sections, at)
                digest = section.header_offset + 36
                changed = [i for i in range(len(payload)) if payload[i] != upgraded[i]]
                self.assertTrue(all(at <= i < at + 13 or digest <= i < digest + 20 for i in changed), changed[:8])
                self.assertEqual(ps.apply(upgraded)[0], upgraded)


class SignCapExecution(base.ExecutionTests):
    """The real move/sign routine. Inherits the bounded machine of the practice squad's execution tests only."""

    def setUp(self):
        super().setUp()
        self.messages = []
        uc = self.uc
        self.stub(LIST_OBJECT, bytes.fromhex("b8") + struct.pack("<I", LIST) + b"\xc3")    # mov eax, LIST / ret
        self.stub(ROW, bytes.fromhex("33c0c3"))                                            # xor eax, eax / ret
        self.stub(MESSAGE, bytes.fromhex("c21800"))                                        # 6 arguments
        self.stub(LOG, bytes.fromhex("c20800"))
        self.stub(JERSEY, bytes.fromhex("c20400"))
        self.stub(NEXT, b"\xc3")
        uc.hook_add(base.uni.UC_HOOK_CODE, lambda u, address, size, data: self.messages.append(
            u.reg_read(base.UC_X86_REG_EDX)), begin=MESSAGE, end=MESSAGE)
        uc.mem_write(LIST, bytes(0x300))                                 # inside the machine's OUT block
        self.put(LIST + 0xA4, 1)
        self.put(LIST + 0x40, ROWS)
        self.put(ROWS, self.team)
        self.mode(league=0, stage=0)

    def stub(self, address, code):
        self.uc.mem_write(address, code)

    def mode(self, *, league, stage):
        self.put(LEAGUE, league)
        self.put(STAGE, stage)

    def active(self):
        return self.byte(self.team + 0x11C)

    def members(self):
        return [self.word(self.team + 4 * i) for i in range(self.active())]

    def grow_to(self, count):
        """Fill the club from the free agents with the game's own append, outside a league (physical room)."""
        league, stage = self.word(LEAGUE), self.word(STAGE)
        self.mode(league=0, stage=0)
        while self.active() < count:
            self.assertEqual(self.call(0xC3EE0, ecx=self.team, edx=self.take_fa()), 1)
        while self.active() > count:
            self.release(self.members()[-1])
        self.mode(league=league, stage=stage)
        self.assertEqual(self.active(), count)

    def release(self, player):
        """A release: the native team removal, then the free-agent list's own add."""
        self.call(0xC3EB0, ecx=self.team, edx=player)
        self.call(0x242560, ecx=self.root + 0x38, edx=player)
        self.assertNotIn(player, self.members())
        self.assertIn(player, self.fa_members())

    def injure(self, player, weeks):
        """What the Full disc's injured reserve men carry: injury flag 0x200 and weeks out at player +0x20 bits 22..31."""
        value = self.word(player + 0x20) & 0x003FFFFF
        self.put(player + 0x20, value | ((0x200 | weeks) << 22))

    def sign(self):
        """The first free agent through the real 0x2B8310; (signed, the player)."""
        player = self.fa_members()[0]
        self.put(SOURCE_TEAM, 0)
        self.put(SOURCE_PLAYER, player)
        before, free = self.active(), len(self.fa_members())
        self.messages.clear()
        self.call(MOVE, ecx=SCREEN)
        if self.messages:
            # refused before anything moved: the player is still a free agent and the club unchanged
            self.assertEqual((self.active(), len(self.fa_members())), (before, free))
            self.assertIn(player, self.fa_members())
            self.assertNotIn(player, self.members())
            return False, player
        self.assertEqual((self.active(), len(self.fa_members())), (before + 1, free - 1))
        self.assertIn(player, self.members())
        self.assertNotIn(player, self.fa_members())
        return True, player

    # ------------------------------------------------------------------ outside a league (Roster Management)
    def test_roster_mode_at_55_with_3_on_ir_a_release_then_a_sign_succeeds(self):
        self.grow_to(55)
        for player in self.members()[-3:]:
            self.injure(player, 12)
        self.release(self.members()[0])
        self.assertEqual(self.active(), 54)
        self.assertEqual(self.sign()[0], True)
        self.assertEqual(self.active(), 55)
        self.assertEqual(self.sign()[0], True)                       # 52 healthy men: room for more, as the goal says

    def test_roster_mode_before_the_fix_refused_after_a_release(self):
        self.uc.mem_write(ps.MOVE_ROOM_VA, ps.MOVE_ROOM_V010)       # the v0.10 check
        self.grow_to(55)
        self.release(self.members()[0])
        self.assertEqual(self.sign()[0], False)
        self.assertEqual(len(self.messages), 1)

    def test_roster_mode_a_physically_full_club_is_refused_and_keeps_the_player(self):
        self.grow_to(65)
        self.assertEqual(self.sign()[0], False)
        self.release(self.members()[0])
        self.assertEqual(self.sign()[0], True)
        self.assertEqual(self.active(), 65)

    # ------------------------------------------------------------------ in a league
    def test_a_preseason_club_above_53_can_sign(self):
        self.mode(league=2, stage=1)
        self.grow_to(58)
        self.assertEqual(self.sign()[0], True)
        self.assertEqual(self.active(), 59)

    def test_in_season_at_53_is_still_refused(self):
        self.mode(league=2, stage=8)
        self.grow_to(53)
        self.assertEqual(self.sign()[0], False)
        self.assertEqual(len(self.messages), 1)

    def test_in_season_at_52_is_allowed_once(self):
        self.mode(league=2, stage=9)
        self.grow_to(52)
        self.assertEqual(self.sign()[0], True)
        self.assertEqual(self.active(), 53)
        self.assertEqual(self.sign()[0], False)


import os  # noqa: E402

os.environ.setdefault("NFL2K5_RETAIL_EXTRACTION", str(base.XBE.parents[1]))
os.environ.setdefault("NFL2K5_V09_ROST_BODY", "/home/user/2k-worktrees/.b77-scratch/b81/fixtures/v09rc/rost_body.bin")
from tests.mod_editor import test_b81_squads_native as capacity  # noqa: E402


class SignCapCapacity(capacity.CapacityNative):
    """The 128 MB edition: the arena growth owner's capacity runtime answers ps_room through the squad's bridge."""

    def setUp(self):
        super().setUp()
        self.messages = []
        self.team = self.teams
        for address, code in ((LIST_OBJECT, bytes.fromhex("b8") + struct.pack("<I", LIST) + b"\xc3"),
                              (ROW, bytes.fromhex("33c0c3")), (MESSAGE, bytes.fromhex("c21800")),
                              (LOG, bytes.fromhex("c20800")), (JERSEY, bytes.fromhex("c20400")), (NEXT, b"\xc3")):
            self.uc.mem_write(address, code)
        import unicorn as uni
        from unicorn.x86_const import UC_X86_REG_EDX
        self.uc.hook_add(uni.UC_HOOK_CODE, lambda u, address, size, data: self.messages.append(
            u.reg_read(UC_X86_REG_EDX)), begin=MESSAGE, end=MESSAGE)
        self.uc.mem_write(LIST, bytes(0x300))
        self.put(LIST + 0xA4, 1)
        self.put(LIST + 0x40, ROWS)
        self.put(ROWS, self.team)
        self.mode(league=0, stage=0)

    mode, active, members = SignCapExecution.mode, SignCapExecution.active, SignCapExecution.members

    def fa_members(self):
        table = self.word(self.root + 0x3C)
        return [self.word(table + 4 * i) for i in range(self.word(self.root + 0x38))]

    def eligible_fa(self):
        for p in self.fa_members():
            if self.byte(p + 8) & 0x1C == 4 and self.byte(p + 0x28) != 0xEE:
                return p
        self.fail("no eligible free agent left")

    def grow_to(self, count):
        league, stage = self.word(LEAGUE), self.word(STAGE)
        self.mode(league=0, stage=0)
        while self.active() < count:
            self.assertEqual(self.call(0xC3EE0, ecx=self.team, edx=self.take_fa()), 1)
        while self.active() > count:
            p = self.members()[-1]
            self.call(0xC3EB0, ecx=self.team, edx=p)
            self.call(0x242560, ecx=self.root + 0x38, edx=p)
        self.mode(league=league, stage=stage)
        self.assertEqual(self.active(), count)

    def sign(self):
        player = self.eligible_fa()
        self.put(SOURCE_TEAM, 0)
        self.put(SOURCE_PLAYER, player)
        before = self.active()
        self.messages.clear()
        self.call(MOVE, ecx=SCREEN)
        if self.messages:
            self.assertEqual(self.active(), before)
            self.assertIn(player, self.fa_members())
            return False
        self.assertEqual(self.active(), before + 1)
        self.assertIn(player, self.members())
        self.assertNotIn(player, self.fa_members())
        return True

    def test_roster_mode_above_53_signs_and_a_release_frees_a_slot(self):
        self.grow_to(56)
        self.assertTrue(self.sign())
        p = self.members()[0]
        self.call(0xC3EB0, ecx=self.team, edx=p)
        self.call(0x242560, ecx=self.root + 0x38, edx=p)
        self.assertTrue(self.sign())
        self.assertTrue(self.crc_ok())

    def test_in_season_53_refused_52_allowed(self):
        self.mode(league=2, stage=8)
        self.grow_to(53)
        self.assertFalse(self.sign())
        self.grow_to(52)
        self.assertTrue(self.sign())
        self.assertFalse(self.sign())


for _cls, _base in ((SignCapExecution, base.ExecutionTests), (SignCapCapacity, capacity.CapacityNative)):
    for _name in dir(_base):
        if _name.startswith("test") and _name not in vars(_cls):
            setattr(_cls, _name, None)                # the inherited tests run in their own module, not twice
del _cls, _base, _name                                # module names a collector would take for test classes


if __name__ == "__main__":
    unittest.main()
