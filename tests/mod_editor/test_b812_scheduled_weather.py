"""A MyCareer game takes its kickoff hour and weather from the schedule (hotfix 81.2, N23; nfl2k5_coach_career_fix revision 4).

Reports: every MyCareer game is sunny and by day. 0xC79F0 starts the game of a week and a slot for the Tournament page and for
MyCareer's Play Next Game, and told 0xC73B0 not to read the schedule's hour and climate; a franchise's Schedule page and Play
Next Game (0xC84A0) tell it to. Now MyCareer does too, and a Tournament keeps the menu's weather. The running game (a night
game and one in rain from MyCareer, a Schedule page game on Full and LITE) is in hotfix-812/CAREERCAM.md.
"""
import os
import struct
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_coach_career_fix as fix
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core import nfl2k5_rdata_sites as rdata
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_my_career_fixture import HAVE_UC, XBE

START, END, GAME, STAGE, WEATHER, LEAGUE = 0xC79F0, 0xC7A20, 0xC73B0, 0xC4BD0, 0x134040, 0xE576A0
TOURNAMENT, FRANCHISE = 1, 2                      # [0xE576A0]; MyCareer runs in a franchise
#: the executables of released discs (private): NFL2K5_RELEASED_XBES = paths, separated like PATH
RELEASED = [Path(p) for p in os.environ.get("NFL2K5_RELEASED_XBES", "").split(os.pathsep) if p]

OUT = "the schedule's weather is out of this release (build_choices.CAREER_WEATHER)"


def start(payload, week, slot, person, stage=0, league=FRANCHISE):
    """0xC79F0 as it stands in this program: what 0xC73B0 is told, and the week and slot it finds."""
    from unicorn import Uc, UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32, x86_const as x
    image = XbeImage(payload); uc = Uc(UC_ARCH_X86, UC_MODE_32); seen = []
    for base in (0xC4000, 0xC7000, 0xE57000, 0x2000000, 0x3000000):
        uc.mem_map(base, 0x1000)
    uc.mem_write(START, image.read(START, END - START))
    uc.mem_write(LEAGUE, struct.pack("<I", league))
    uc.mem_write(STAGE, b"\xb8" + struct.pack("<I", stage) + b"\xc3")
    uc.mem_write(GAME, b"\xb8\x07\0\0\0\xc2\x04\0")

    def see(uc, at, size, _):
        if at == GAME:
            sp = uc.reg_read(x.UC_X86_REG_ESP)
            seen.append((struct.unpack("<I", uc.mem_read(sp + 4, 4))[0], *struct.unpack("<I4xI", uc.mem_read(0xE576B4, 12)),
                         uc.reg_read(x.UC_X86_REG_EBX)))
    uc.hook_add(UC_HOOK_CODE, see)
    sp = 0x2000800
    uc.mem_write(sp, struct.pack("<II", 0x3000000, person))
    for reg, value in ((x.UC_X86_REG_ESP, sp), (x.UC_X86_REG_ECX, week), (x.UC_X86_REG_EDX, slot), (x.UC_X86_REG_EBX, 0x55)):
        uc.reg_write(reg, value)
    uc.emu_start(START, 0x3000000, count=100)
    return seen, uc.reg_read(x.UC_X86_REG_EAX), uc.reg_read(x.UC_X86_REG_EBX), uc.reg_read(x.UC_X86_REG_ESP) - sp


@unittest.skipUnless(fix.WEATHER, OUT)
@unittest.skipUnless(XBE.is_file(), "retail extraction required")
class ScheduledWeatherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = XBE.read_bytes(); cls.fixed = fix.apply(cls.retail)[0]

    def test_only_the_end_of_this_function_changed(self):
        (label, va, before, after), = fix.SITES_V4
        self.assertEqual((va, va + len(before), len(after)), (0xC7A02, END, len(before)))
        a, b = (XbeImage(p).read(START, END - START) for p in (self.retail, self.fixed))
        self.assertEqual((a[:0x12], a[0x12:], b[0x12:]), (b[:0x12], before, after))
        self.assertEqual(before[-7:], b"\x90" * 7)                        # room behind the function

    def test_the_leagues_own_way_already_passes_one(self):
        """0xC84A0 calls the same 0xC73B0 behind push 1, and its argument goes to the weather 0x134040 and nowhere else."""
        image = XbeImage(self.retail)
        self.assertEqual(image.read(0xC84C3, 5), b"\xe8" + struct.pack("<i", GAME - 0xC84C8))
        self.assertIn(b"\x6a\x01", image.read(0xC84B0, 0x13))
        self.assertEqual(image.read(0xC743F, 9), bytes.fromhex("8b4c240c") + b"\xe8" + struct.pack("<i", WEATHER - 0xC7448))
        self.assertEqual(image.read(GAME, 0x12B).count(b"\x8b\x4c\x24\x0c"), 1)

    @unittest.skipUnless(HAVE_UC, "Unicorn required")
    def test_the_games_own_code_asks_for_the_schedules_weather(self):
        for week, slot, person in ((0, 0, 0), (16, 12, 1), (21, 3, 0xFFFFFFFF)):
            old, new = (start(p, week, slot, person) for p in (self.retail, self.fixed))
            self.assertEqual(old, ([(0, week, slot, person)], 7, 0x55, 8))
            self.assertEqual(new, ([(1, week, slot, person)], 7, 0x55, 8))
            self.assertEqual(start(self.fixed, week, slot, person, league=TOURNAMENT), old)     # a Tournament: the menu's weather
        for payload in (self.retail, self.fixed):                       # the stage in which no game may start: as before
            self.assertEqual(start(payload, 1, 2, 0, stage=2)[0], [])

    def test_earlier_releases_are_updated_in_place(self):
        earlier = rdata.apply(self.retail, fix.SITES_V1 + fix.SITES_V2 + fix.SITES_V3, "v0.10.1")[0]
        self.assertEqual(fix.status(earlier), "previous")
        after, receipt = fix.apply(earlier)
        self.assertEqual((after, receipt["upgraded_from"]), (self.fixed, 3))
        self.assertEqual(fix.status(rdata.apply(self.retail, fix.SITES_V4, "alone")[0]), "foreign")

    def test_mycareers_guard_knows_the_same_eight_bytes(self):
        """It keeps them as its own words (no import, so no tool that reads MyCareer has to load this fix)."""
        import inspect
        text = inspect.getsource(mode.check_context)
        for word in (f"0x{fix.WEATHER_VA:X}", fix.RETAIL_WEATHER.hex(), fix.PATCHED_WEATHER.hex()):
            self.assertIn(word, text)

    def test_every_preset_and_the_64_mb_profile_have_it(self):
        from mod_editor.core import mod_build
        self.assertEqual({name for name, preset in mod_build.PRESETS.items() if preset["coach_career_fix"] is not True}, set())


@unittest.skipUnless(fix.WEATHER, OUT)
@unittest.skipUnless(RELEASED, "released executables not given (NFL2K5_RELEASED_XBES)")
class ReleasedProgramTests(unittest.TestCase):
    def test_the_update_changes_this_place_only_and_mycareer_accepts_both(self):
        for path in RELEASED:
            with self.subTest(path=path.name):
                before = path.read_bytes(); after = fix.apply(before)[0]
                self.assertEqual((fix.status(before), fix.status(after)), ("previous", "applied"))
                a, b = XbeImage(before), XbeImage(after)
                self.assertEqual((a.read(fix.WEATHER_VA, 30), b.read(fix.WEATHER_VA, 30)), (fix.RETAIL_WEATHER, fix.PATCHED_WEATHER))
                changed = [i for i, (u, v) in enumerate(zip(before, after)) if u != v]
                self.assertLessEqual(len(changed), 30 + 20)                # and its section's digest
                self.assertEqual(mode.status(before), mode.status(after))


if __name__ == "__main__":
    unittest.main()
